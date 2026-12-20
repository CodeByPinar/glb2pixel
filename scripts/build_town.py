#!/usr/bin/env python3
"""Build a walkable isometric pixel-art town from a layout file and a kit of 3D models.

    python scripts/build_town.py kit   --kit towns/kit.json --models models_town --out towns/kit
    python scripts/build_town.py build --spec towns/alpine.json --kit towns/kit.json --kit-dir towns/kit \\
                                       --out towns/out/alpine --godot town_project --library library

`kit` turns every model of the kit into sprites facing the four grid directions,
all at one scale (one metre of ground is a 64x32 pixel diamond).

`build` paints the ground in code (snow, paths, plazas, docks, bridges, hedge rows, ice,
open water, then footprints, tufts and soft shadows under everything), places the kit
sprites (one by one, in rows, or scattered), checks the layout and writes

    <out>/ground.png, water_mask.png, props/*.png   the layers
    <out>/town.json                                  placements, colliders, lights, spawn, lock hash
    <out>/audit.json                                 structural audit (overlaps, water, reachability)
    <out>/preview.png                                everything composited, for a look before opening an engine

With --godot it also writes a playable Godot 4 scene: depth-sorted props, collision,
animated water, snowfall, night lighting, a player and wandering townsfolk.

The ground is drawn per pixel from world coordinates, so shapes follow the
isometric grid exactly and every town comes from a small JSON layout.

Needs: numpy, pillow (and Blender for `kit`).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import shutil
import subprocess
import sys
from collections import deque
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import export_godot  # noqa: E402

HALF_W, HALF_H = 32, 16            # one metre along a grid axis moves 32 px across and 16 px down
PX_PER_M = HALF_W / math.cos(math.radians(45.0))   # 45.25 px per metre measured across the view
MARGIN_TOP, MARGIN_SIDE, MARGIN_BOTTOM = 400, 72, 56
FACINGS = ["SE", "NE", "NW", "SW"]
GODOT_DIR = HERE.parent / "godot"

SNOW, SHORE, ICE, WATER, PLAZA, PATH, DOCK, BRIDGE, FIELD = range(9)
WALKABLE = {SNOW, SHORE, ICE, PLAZA, PATH, DOCK, BRIDGE, FIELD}
CHUNK_SIZES = (256, 192, 128, 96)   # the ground is cut into tiles so no tile is lit by too many lamps
MAX_LIGHTS_PER_ITEM = 15            # Godot lights a 2D item with 16 lights at most


# ------------------------------------------------------------------ geometry

class Projection:
    """Grid metres <-> canvas pixels for a map of `size` metres."""

    def __init__(self, size):
        self.w, self.h = size
        self.ox = HALF_W * self.h + MARGIN_SIDE
        self.oy = MARGIN_TOP
        self.width = int(HALF_W * (self.w + self.h) + 2 * MARGIN_SIDE)
        self.height = int(HALF_H * (self.w + self.h) + MARGIN_TOP + MARGIN_BOTTOM)

    def to_screen(self, gx, gy):
        return (gx - gy) * HALF_W + self.ox, (gx + gy) * HALF_H + self.oy

    def to_grid(self, sx, sy):
        a = (sx - self.ox) / HALF_W
        b = (sy - self.oy) / HALF_H
        return (a + b) / 2.0, (b - a) / 2.0


def segment_distance(gx, gy, points):
    """Distance from every (gx, gy) to a polyline, in metres."""
    best = np.full(np.shape(gx), np.inf, dtype=np.float64)
    for (x0, y0), (x1, y1) in zip(points[:-1], points[1:]):
        dx, dy = x1 - x0, y1 - y0
        length2 = dx * dx + dy * dy or 1e-9
        t = np.clip(((gx - x0) * dx + (gy - y0) * dy) / length2, 0.0, 1.0)
        best = np.minimum(best, np.hypot(gx - (x0 + t * dx), gy - (y0 + t * dy)))
    return best


def lake_depth(gx, gy, lake):
    """Metres inside a wobbly ellipse (positive inside, negative outside)."""
    cx, cy = lake["center"]
    rx, ry = lake["radius"]
    dx, dy = (gx - cx) / rx, (gy - cy) / ry
    angle = np.arctan2(dy, dx)
    wobble, phase = lake.get("wobble", 0.1), lake.get("phase", 0.0)
    edge = 1.0 + wobble * (0.6 * np.sin(3 * angle + phase) + 0.4 * np.sin(5 * angle + 1.7 * phase + 1.0))
    return (edge - np.hypot(dx, dy)) * min(rx, ry)


def water_depth(gx, gy, spec):
    """Depth of the deepest water body at each point; streams are polylines with a width."""
    depth = np.full(np.shape(gx), -np.inf, dtype=np.float64)
    for lake in spec.get("lakes", []):
        depth = np.maximum(depth, lake_depth(gx, gy, lake))
    for stream in spec.get("streams", []):
        depth = np.maximum(depth, stream["width"] / 2.0 - segment_distance(gx, gy, stream["points"]))
    return depth


def materials(gx, gy, spec):
    """Ground material and water depth for arrays of grid coordinates."""
    gx, gy = np.asarray(gx, dtype=np.float64), np.asarray(gy, dtype=np.float64)
    depth = water_depth(gx, gy, spec)
    ice = spec.get("ice_width", 1.5)          # metres of ice from the shore; a big number freezes everything
    mat = np.full(gx.shape, SNOW, dtype=np.uint8)
    mat[(depth > -0.45) & (depth <= 0.0)] = SHORE
    mat[(depth > 0.0) & (depth <= ice)] = ICE
    mat[depth > ice] = WATER
    plaza_in = np.full(gx.shape, -np.inf)     # metres inside the nearest plaza / path edge
    for plaza in spec.get("plazas", []):
        cx, cy = plaza["center"]
        rx, ry = plaza["radius"]
        plaza_in = np.maximum(plaza_in, (1.0 - np.hypot((gx - cx) / rx, (gy - cy) / ry)) * min(rx, ry))
    path_in = np.full(gx.shape, -np.inf)
    for path in spec.get("paths", []):
        path_in = np.maximum(path_in, path["width"] / 2.0 - segment_distance(gx, gy, path["points"]))
    for field in spec.get("fields", []):      # hedge rows (tea terraces) lying under the snow
        x0, y0, x1, y1 = field["rect"]
        mat[(mat == SNOW) & (gx >= x0) & (gx <= x1) & (gy >= y0) & (gy <= y1)] = FIELD
    mat[plaza_in > 0] = PLAZA
    mat[path_in > 0] = PATH
    mat[(path_in > 0) & (depth > 0.15)] = BRIDGE     # a path that crosses water becomes a bridge
    edge = np.maximum(plaza_in, path_in)      # distance to the edge of the paving we are standing on
    for dock in spec.get("docks", []):
        x0, y0, x1, y1 = dock["rect"]
        mat[(gx >= x0) & (gx <= x1) & (gy >= y0) & (gy <= y1)] = DOCK
    return mat, depth, edge


# ------------------------------------------------------------------ ground painting

_BAYER = np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]], dtype=np.float32) / 16.0


def hash01(ix, iy, seed=0):
    with np.errstate(over="ignore"):
        h = (np.asarray(ix).astype(np.uint32) * np.uint32(374761393)
             + np.asarray(iy).astype(np.uint32) * np.uint32(668265263) + np.uint32(seed * 2246822519 % (2 ** 32)))
        h = (h ^ (h >> np.uint32(13))) * np.uint32(1274126177)
        h = h ^ (h >> np.uint32(16))
    return (h & np.uint32(0xFFFFFF)).astype(np.float32) / float(0x1000000)


def value_noise(x, y, scale, seed):
    xs, ys = x / scale, y / scale
    x0, y0 = np.floor(xs).astype(np.int64), np.floor(ys).astype(np.int64)
    fx, fy = xs - x0, ys - y0
    fx, fy = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy)
    top = hash01(x0, y0, seed) * (1 - fx) + hash01(x0 + 1, y0, seed) * fx
    bottom = hash01(x0, y0 + 1, seed) * (1 - fx) + hash01(x0 + 1, y0 + 1, seed) * fx
    return top * (1 - fy) + bottom * fy


def _pick(tones, t):
    """tones: [(upper_limit, rgb), ...] in rising order; picks one per pixel."""
    out = np.zeros(t.shape + (3,), dtype=np.uint8)
    done = np.zeros(t.shape, dtype=bool)
    for limit, rgb in tones:
        take = (~done) & (t < limit)
        out[take] = rgb
        done |= take
    return out


def _stones(gx, gy, size, seed, gap, tones):
    """Offset rows of stones in world space, so they follow the isometric grid."""
    row = np.floor(gy / size).astype(np.int64)
    u = gx / size + 0.5 * (row % 2)
    col = np.floor(u).astype(np.int64)
    fu, fv = u - col, gy / size - row
    rgb = _pick([(0.34, tones[0]), (0.67, tones[1]), (9.0, tones[2])], hash01(col, row, seed))
    rgb[(fu < 0.10) | (fv < 0.12)] = gap
    return rgb


def paint_ground(spec, proj, placed=None, kit=None):
    """Returns (rgb image array, material array, depth array) for the whole canvas.
    With `placed` and `kit` it also draws what the props leave on the ground:
    soft shadows and the footprints between doors and paths."""
    seed = spec.get("seed", 1)
    sy, sx = np.mgrid[0:proj.height, 0:proj.width]
    gx, gy = proj.to_grid(sx + 0.5, sy + 0.5)
    mat, depth, edge = materials(gx, gy, spec)
    bayer = _BAYER[sy % 4, sx % 4]
    speck = hash01(sx, sy, seed + 11)

    drift = 0.55 * value_noise(gx, gy, 2.2, seed) + 0.45 * value_noise(gx, gy, 0.7, seed + 1)
    drift = drift - 0.13 * np.clip(1.0 + edge / 1.1, 0.0, 1.0)          # snow is trodden down beside paving
    rgb = _pick([(0.27, (214, 225, 244)), (0.47, (228, 236, 250)), (9.0, (241, 246, 253))],
                drift + (bayer - 0.5) * 0.16)
    rgb[speck < 0.003] = (255, 255, 255)

    for field in spec.get("fields", []):
        x0, y0, x1, y1 = field["rect"]
        along_x = field.get("along", "x") == "x"
        pitch = field.get("pitch", 1.1)
        u, v = ((gx, gy) if along_x else (gy, gx))
        row = np.floor(v / pitch).astype(np.int64)
        fv = v / pitch - row
        bush = np.floor(u / 0.8 + 0.37 * (row % 3)).astype(np.int64)
        fu = u / 0.8 + 0.37 * (row % 3) - bush
        luck = hash01(bush, row, seed + 31)
        rows = np.zeros(gx.shape + (3,), dtype=np.uint8)
        rows[:] = (232, 239, 251)
        rows[fv < 0.72] = (200, 214, 240)                               # shadow at the foot of the hedge
        rows[fv < 0.60] = (58, 126, 88)
        rows[(fv < 0.46)] = (244, 248, 254)                             # snow lying on top
        rows[(fv < 0.46) & (luck < 0.22) & (bayer < 0.5)] = (72, 142, 98)
        rows[fv < 0.14] = (36, 92, 70)
        rows[(fu < 0.09) & (fv < 0.60) & (luck < 0.6)] = (36, 92, 70)   # gaps between the bushes
        inside = (mat == FIELD) & (gx >= x0) & (gx <= x1) & (gy >= y0) & (gy <= y1)
        rgb[inside] = rows[inside]

    shore = mat == SHORE
    rgb[shore] = _pick([(0.5, (176, 192, 222)), (9.0, (192, 206, 232))], bayer + (depth + 0.45))[shore]

    ice = mat == ICE
    streak = value_noise(gx + gy * 0.6, (gx - gy) * 3.0, 1.4, seed + 5) + (bayer - 0.5) * 0.15
    rgb[ice] = _pick([(0.34, (180, 212, 233)), (0.78, (198, 226, 240)), (9.0, (222, 240, 249))], streak)[ice]
    dusting = value_noise(gx, gy, 1.9, seed + 21) + (bayer - 0.5) * 0.2
    rgb[ice & (dusting > 0.68)] = (236, 244, 252)                       # snow blown across the ice
    for rink in spec.get("rinks", []):                                  # ice swept clean for skating
        cx, cy = rink["center"]
        rx, ry = rink["radius"]
        inside = (1.0 - np.hypot((gx - cx) / rx, (gy - cy) / ry)) * min(rx, ry)
        swept = ice & (inside > 0)
        rgb[swept] = _pick([(0.5, (203, 231, 246)), (9.0, (214, 238, 249))], bayer)[swept]
        rings = np.hypot(gx - cx + 2.0 * value_noise(gx, gy, 2.6, seed + 23), gy - cy + 2.0 * value_noise(gx, gy, 2.6, seed + 24))
        rgb[swept & (np.abs(rings % 1.3 - 0.65) < 0.035) & (hash01(sx // 9, sy // 5, seed + 25) < 0.6)] = (240, 249, 254)
        bank = ice & (np.abs(inside) < 0.32)
        rgb[bank] = (246, 250, 255)
        rgb[ice & (inside > -0.32) & (inside < -0.2)] = (196, 212, 238)

    water = mat == WATER
    ice_width = spec.get("ice_width", 1.5)
    deep = depth - ice_width + (bayer - 0.5) * 0.7
    rgb[water] = _pick([(0.9, (104, 164, 196)), (2.6, (82, 140, 180)), (9e9, (62, 116, 160))], deep)[water]
    rgb[(depth > 0.0) & (depth < 0.10)] = (92, 118, 160)                 # waterline
    rgb[water & (depth - ice_width < 0.10)] = (226, 242, 250)            # edge of the ice sheet

    dust = (232, 238, 249)
    plaza = mat == PLAZA
    rgb[plaza] = _stones(gx, gy, 0.8, seed + 2, (130, 126, 146),
                         [(176, 172, 186), (188, 184, 196), (200, 196, 207)])[plaza]
    path = mat == PATH
    rgb[path] = _stones(gx, gy, 0.46, seed + 3, (112, 106, 124),
                        [(154, 148, 164), (170, 164, 176), (184, 178, 188)])[path]
    paved = plaza | path
    rgb[paved & (speck < 0.07)] = dust
    rgb[paved & (edge < 0.28) & (hash01(sx, sy, seed + 13) < 0.55)] = dust   # snow creeping in from the sides

    dock = mat == DOCK
    plank = np.floor(gy / 0.4).astype(np.int64)
    board = np.floor(gx / 1.7 + 0.5 * (plank % 2)).astype(np.int64)
    wood = _pick([(0.34, (142, 98, 70)), (0.67, (156, 110, 78)), (9.0, (170, 122, 86))], hash01(board, plank, seed + 4))
    wood[(gy / 0.4 - plank) < 0.12] = (84, 58, 46)
    rgb[dock] = wood[dock]
    rgb[dock & (speck < 0.05)] = dust

    bridge = mat == BRIDGE
    rgb[bridge] = wood[bridge]
    rgb[bridge & (edge < 0.34)] = (84, 58, 46)                          # the kerb beams along both sides
    rgb[bridge & (edge < 0.34) & (edge > 0.22)] = (196, 150, 104)
    rgb[bridge & (edge >= 0.34) & (speck < 0.10)] = dust

    decorate_ground(rgb, mat, spec, proj, placed, kit)
    return rgb, mat, depth


_TUFT = [(0, -3, (150, 154, 114)), (-2, -2, (150, 154, 114)), (0, -2, (120, 128, 100)), (2, -2, (150, 154, 114)),
         (-1, -1, (120, 128, 100)), (0, -1, (150, 154, 114)), (1, -1, (120, 128, 100)),
         (-1, 0, (120, 128, 100)), (0, 0, (92, 100, 92)), (1, 0, (120, 128, 100)), (-1, 1, (200, 214, 240)), (0, 1, (200, 214, 240))]
_PEBBLE = [(0, -1, (204, 204, 216)), (1, -1, (182, 182, 196)), (-1, 0, (150, 150, 166)), (0, 0, (166, 166, 180)),
           (1, 0, (150, 150, 166)), (2, 0, (126, 126, 146)), (0, 1, (126, 126, 146)), (1, 1, (126, 126, 146)), (2, 1, (200, 214, 240))]
_SPARKLE = [(0, 0, (255, 255, 255)), (-1, 0, (255, 255, 255)), (1, 0, (255, 255, 255)), (0, -1, (255, 255, 255)), (0, 1, (255, 255, 255))]
_DOORSTEP = (PATH, PLAZA, DOCK, BRIDGE)


def decorate_ground(rgb, mat, spec, proj, placed=None, kit=None):
    """The small marks that keep wide snow from looking empty: dry tufts, pebbles, glints,
    wandering footprints, trodden tracks from every door, and a soft shadow under every prop."""
    seed = spec.get("seed", 1)
    rng = np.random.default_rng(seed + 101)
    rows, cols = mat.shape
    w, h = spec["size"]
    amount = spec.get("ground_detail", 1.0)

    def pixel(x, y, kinds=(SNOW,), pad=3):
        sx, sy = proj.to_screen(x, y)
        sx, sy = int(sx), int(sy)
        if pad <= sx < cols - pad and pad <= sy < rows - pad and mat[sy, sx] in kinds:
            return sx, sy
        return None

    def stamp(at, pattern):
        for dx, dy, color in pattern:
            if mat[at[1] + dy, at[0] + dx] == SNOW:
                rgb[at[1] + dy, at[0] + dx] = color

    for cy in range(int(h)):
        for cx in range(int(w)):
            luck = rng.random()
            x, y = cx + rng.random(), cy + rng.random()
            if luck > 0.36 * amount:
                continue
            at = pixel(x, y)
            if at:
                stamp(at, _TUFT if luck < 0.09 * amount else _PEBBLE if luck < 0.15 * amount else _SPARKLE)

    def step_print(x, y, heading, side):
        at = pixel(x - math.sin(heading) * 0.11 * side, y + math.cos(heading) * 0.11 * side, (SNOW,), 2)
        if at:
            rgb[at[1], at[0]:at[0] + 2] = (184, 199, 230)
            rgb[at[1] + 1, at[0]:at[0] + 2] = (250, 252, 255)

    for _ in range(int(spec.get("trails", 16) * amount)):               # people wandering over the snow
        x, y, heading = rng.uniform(1, w - 1), rng.uniform(1, h - 1), rng.uniform(0, math.tau)
        for i in range(int(rng.integers(18, 60))):
            if pixel(x, y) is None:
                break
            step_print(x, y, heading, 1 if i % 2 else -1)
            heading += float(rng.normal(0.0, 0.16))
            x, y = x + 0.42 * math.cos(heading), y + 0.42 * math.sin(heading)

    shade = np.zeros(mat.shape, dtype=np.float32)
    for prop in placed or []:
        model = kit[prop["model"]]
        if model["kind"] == "building":                                 # a trodden track from the door to the street
            fx, fy = _FRONT[prop["facing"]]
            x0, y0, x1, y1 = prop["solid"]
            start = (x1 - x0) / 2 if fx else (y1 - y0) / 2
            reach = next((d for d in np.arange(start, start + 9.0, 0.25)
                          if pixel(prop["at"][0] + fx * d, prop["at"][1] + fy * d, _DOORSTEP, 1)), None)
            if reach is not None:
                heading = math.atan2(fy, fx)
                for lane in (-0.3, 0.0, 0.3):
                    for i, d in enumerate(np.arange(start + 0.2, reach, 0.3)):
                        wobble = lane + float(rng.normal(0.0, 0.07))
                        step_print(prop["at"][0] + fx * d - fy * wobble, prop["at"][1] + fy * d + fx * wobble,
                                   heading, 1 if i % 2 else -1)
        if prop.get("afloat") or prop.get("walk_under"):
            continue
        x0, y0, x1, y1 = prop["solid"]
        if solid_fraction(model) < 0.3:                                 # a tree: one round shadow under the crown
            full = prop["full"]
            hx = hy = 0.08
            soft = 0.36 * max(full[2] - full[0], full[3] - full[1])
        else:
            hx, hy = (x1 - x0) / 2, (y1 - y0) / 2
            soft = 0.6 if max(hx, hy) > 1.2 else 0.36
        cx, cy = (x0 + x1) / 2 + 0.16, (y0 + y1) / 2 + 0.05
        reach = soft + 0.1
        corners = [proj.to_screen(cx + a * (hx + reach), cy + b * (hy + reach)) for a in (-1, 1) for b in (-1, 1)]
        left, right = max(int(min(c[0] for c in corners)), 0), min(int(max(c[0] for c in corners)) + 1, cols)
        top, bottom = max(int(min(c[1] for c in corners)), 0), min(int(max(c[1] for c in corners)) + 1, rows)
        if left >= right or top >= bottom:
            continue
        py, px = np.mgrid[top:bottom, left:right]
        gx, gy = proj.to_grid(px + 0.5, py + 0.5)
        away = np.hypot(np.maximum(np.abs(gx - cx) - hx, 0.0), np.maximum(np.abs(gy - cy) - hy, 0.0))
        shade[top:bottom, left:right] = np.maximum(shade[top:bottom, left:right], np.clip(1.0 - away / soft, 0.0, 1.0))
    py, px = np.mgrid[0:rows, 0:cols]
    dark = (shade > 0.14 + 0.72 * _BAYER[py % 4, px % 4]) & (mat != WATER)
    rgb[dark] = (rgb[dark] * np.array([0.86, 0.89, 0.96])).astype(np.uint8)


# ------------------------------------------------------------------ kit

def load_kit(kit_path: Path, kit_dir: Path, models_dir: Path | None = None) -> dict:
    """Model id -> size and sprites (one per facing), read from the pixelized kit folder."""
    kit = json.loads(kit_path.read_text(encoding="utf-8"))
    models = {}
    for model in kit["models"]:
        meta_path = kit_dir / model["id"] / f"{model['id']}.json"
        if not meta_path.exists():
            continue
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        atlas = Image.open(kit_dir / model["id"] / meta["atlas"]).convert("RGBA")
        cell, (foot_x, foot_y) = meta["cell"], meta["foot"]
        sprites = {}
        for row, facing in enumerate(meta["dirs"]):
            tile = atlas.crop((0, row * cell, cell, (row + 1) * cell))
            box = tile.getbbox()
            if box is None:
                continue
            sprites[facing] = {"image": tile.crop(box), "anchor": (foot_x - box[0], foot_y - box[1])}
        width, depth = (meta.get("footprint") or [0.5, 0.5])
        # The sprite scale fixes the real height: one model height is this many pixels at PX_PER_M.
        height_m = 1.0 / (PX_PER_M * meta["units_per_px"])
        models[model["id"]] = {
            **model, "sprites": sprites, "height_m": round(height_m, 2),
            "width_m": width * height_m, "depth_m": depth * height_m,
        }
    return models


def solid_fraction(model: dict) -> float:
    """How much of a model's bounding footprint blocks walking."""
    if "solid" in model:
        return model["solid"]
    if model["kind"] == "building":
        return 0.82
    if "pine" in model["id"] or "tree" in model["id"]:
        return 0.22
    return 0.6


def footprint(model: dict, at, facing: str):
    """(x0, y0, x1, y1) in grid metres: the ground the model covers, and the part that blocks."""
    along_x = model["depth_m"] if facing in ("SE", "NW") else model["width_m"]
    along_y = model["width_m"] if facing in ("SE", "NW") else model["depth_m"]
    full = (at[0] - along_x / 2, at[1] - along_y / 2, at[0] + along_x / 2, at[1] + along_y / 2)
    k = solid_fraction(model)
    sx, sy = max(along_x * k, 0.4) / 2, max(along_y * k, 0.4) / 2
    return full, (at[0] - sx, at[1] - sy, at[0] + sx, at[1] + sy)


def _overlap(a, b, gap=0.0):
    return a[0] < b[2] + gap and b[0] < a[2] + gap and a[1] < b[3] + gap and b[1] < a[3] + gap


def expand_rows(spec: dict) -> list[dict]:
    """`rows` in a layout: one model repeated along a line, e.g. a fence or a row of lamps.
    {"model": "fence", "from": [x, y], "to": [x, y], "spacing": 2.0}
    Pieces that would land on paving, a dock or water are left out, so a fence opens where a path
    crosses it. "ends": true puts a piece on both end points (lamps); without it the pieces sit
    end to end (fences). The facing follows the line unless the row names one."""
    out = []
    for row in spec.get("rows", []):
        (x0, y0), (x1, y1) = row["from"], row["to"]
        length = math.hypot(x1 - x0, y1 - y0)
        count = max(int(round(length / row.get("spacing", 2.0))), 1)
        steps = [i / count for i in range(count + 1)] if row.get("ends") else [(i + 0.5) / count for i in range(count)]
        facing = row.get("facing") or ("SW" if abs(x1 - x0) >= abs(y1 - y0) else "SE")
        for t in steps:
            at = [round(x0 + (x1 - x0) * t, 3), round(y0 + (y1 - y0) * t, 3)]
            mat, _, _ = materials(np.array([at[0]]), np.array([at[1]]), spec)
            allowed = (SNOW, SHORE, FIELD) + ((ICE,) if row.get("on_ice") else ())
            if mat[0] not in allowed and not row.get("anywhere"):
                continue
            out.append({"model": row["model"], "at": at, "facing": facing,
                        **{k: row[k] for k in ("on_ice", "afloat", "walk_under") if k in row}})
    return out


def place_props(spec: dict, kit: dict) -> list[dict]:
    """Fixed placements first, then seeded scatter that avoids water, paving and other props."""
    placed = []
    for item in list(spec.get("props", [])) + expand_rows(spec):
        model = kit[item["model"]]
        facing = item.get("facing", "SE")
        full, solid = footprint(model, item["at"], facing)
        placed.append({"model": item["model"], "at": list(item["at"]), "facing": facing, "full": full, "solid": solid,
                       "on_ice": item.get("on_ice", False) or item.get("afloat", False),
                       "afloat": item.get("afloat", False),
                       "walk_under": item.get("walk_under", model.get("walk_under", False))})
    rng = np.random.default_rng(spec.get("seed", 1))
    w, h = spec["size"]
    for group in spec.get("scatter", []):
        names = group.get("models") or [group["model"]]
        x0, y0, x1, y1 = group.get("region", [0, 0, w, h])
        gap = group.get("min_gap", 1.2)
        band = group.get("band")                    # [nearest, farthest] metres from the edge of the map
        shore = group.get("shore", 1.0)             # metres to keep back from the water
        paving = group.get("paving", 0.0)           # metres to keep back from paths and plazas
        made = tries = 0
        while made < group["count"] and tries < group["count"] * 60:
            tries += 1
            name = names[int(rng.integers(0, len(names)))] if len(names) > 1 else names[0]
            model = kit[name]
            at = [float(rng.uniform(x0, x1)), float(rng.uniform(y0, y1))]
            facing = FACINGS[int(rng.integers(0, 4))]
            full, solid = footprint(model, at, facing)
            if full[0] < 0.3 or full[1] < 0.3 or full[2] > w - 0.3 or full[3] > h - 0.3:
                continue
            if band:
                border = min(at[0], at[1], w - at[0], h - at[1])
                if not band[0] <= border <= band[1]:
                    continue
            xs = np.array([at[0], full[0], full[2], full[0], full[2]])
            ys = np.array([at[1], full[1], full[1], full[3], full[3]])
            mat, depth, edge = materials(xs, ys, spec)
            if np.any(mat != SNOW) or np.any(depth > -shore) or np.any(edge > -paving):
                continue
            keep_clear = list(spec.get("keep_clear", [])) + list(group.get("keep_clear", []))
            if any(math.hypot(at[0] - c[0], at[1] - c[1]) < c[2] for c in keep_clear):
                continue
            # Scattered props may crowd each other (tree crowns overlap), but keep off fixed props.
            cx, cy = (full[0] + full[2]) / 2, (full[1] + full[3]) / 2
            hx, hy = (full[2] - full[0]) * 0.24, (full[3] - full[1]) * 0.24
            core = (cx - hx, cy - hy, cx + hx, cy + hy)
            if any(_overlap(core, other.get("core", other["full"]), gap) for other in placed):
                continue
            placed.append({"model": name, "at": at, "facing": facing, "full": full, "solid": solid,
                           "core": core, "on_ice": False, "walk_under": False})
            made += 1
    return placed


def backdrop_props(spec: dict, proj: Projection, kit: dict) -> list[dict]:
    """Forest beyond the edge of the map, so a town does not end in bare snow at the corners of
    the picture. Nobody can walk there: these pieces are drawn but not audited and have no collider.
    Trees in front of the map (beyond its lower edges) stay small so they do not hide the town."""
    names = [n for n in spec.get("backdrop", ["pine_tall", "pine_snowy", "pine_snowy", "pine_small"]) if n in kit]
    low = [n for n in names if kit[n].get("height_m", 9) <= 3.7] or names
    glade = [n for n in spec.get("backdrop_glade", ["bare_tree", "rock_snowy", "bush_snowy", "pine_small"]) if n in kit]
    if not names:
        return []
    seed = spec.get("seed", 1)
    rng = np.random.default_rng(spec.get("seed", 1) + 303)
    w, h = spec["size"]
    pitch = spec.get("backdrop_pitch", 2.4)
    corners = [proj.to_grid(x, y) for x in (0, proj.width) for y in (0, proj.height)]
    gx0, gx1 = min(c[0] for c in corners), max(c[0] for c in corners)
    gy0, gy1 = min(c[1] for c in corners), max(c[1] for c in corners)
    out = []
    for gy in np.arange(gy0, gy1, pitch):
        for gx in np.arange(gx0, gx1, pitch):
            x, y = gx + rng.uniform(-0.9, 0.9), gy + rng.uniform(-0.9, 0.9)
            pick, turn = int(rng.integers(0, 1 << 16)), int(rng.integers(0, 4))
            beyond = max(-x, -y, x - w, y - h)                # metres outside the map
            in_front = max(x - w, y - h)                      # ... on the side nearest the viewer
            if beyond < (2.2 if in_front > 0 else 1.2):
                continue
            sx, sy = proj.to_screen(x, y)
            if not (-30 < sx < proj.width + 30 and 8 < sy < proj.height + 90):
                continue
            mat, depth, _ = materials(np.array([x]), np.array([y]), spec)
            if mat[0] != SNOW or depth[0] > -1.4:
                continue
            pool = low if 0 < in_front < 7.0 else names
            if value_noise(np.array([x]), np.array([y]), 6.5, seed + 41)[0] > 0.64:     # a glade in the forest
                if not glade or pick % 5 > 1:
                    continue
                pool = glade
            out.append({"model": pool[pick % len(pool)], "at": [float(x), float(y)], "facing": FACINGS[turn]})
    return out


# ------------------------------------------------------------------ audit

def walk_grid(spec: dict, placed: list[dict], step: float = 0.5):
    """Boolean grid (rows = gy, cols = gx): True where a character may stand."""
    w, h = spec["size"]
    cols, rows = int(round(w / step)), int(round(h / step))
    gy, gx = np.mgrid[0:rows, 0:cols]
    cx, cy = (gx + 0.5) * step, (gy + 0.5) * step
    mat, _, _ = materials(cx, cy, spec)
    walk = np.isin(mat, list(WALKABLE))
    for prop in placed:
        if prop["walk_under"]:
            continue
        x0, y0, x1, y1 = prop["solid"]
        walk[(cx > x0) & (cx < x1) & (cy > y0) & (cy < y1)] = False
    return walk


def reachable(walk: np.ndarray, start_cell) -> np.ndarray:
    seen = np.zeros_like(walk)
    r0, c0 = start_cell
    if not (0 <= r0 < walk.shape[0] and 0 <= c0 < walk.shape[1]) or not walk[r0, c0]:
        return seen
    queue = deque([(r0, c0)])
    seen[r0, c0] = True
    while queue:
        r, c = queue.popleft()
        for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nr, nc = r + dr, c + dc
            if 0 <= nr < walk.shape[0] and 0 <= nc < walk.shape[1] and walk[nr, nc] and not seen[nr, nc]:
                seen[nr, nc] = True
                queue.append((nr, nc))
    return seen


_FRONT = {"SE": (1, 0), "SW": (0, 1), "NW": (-1, 0), "NE": (0, -1)}


def audit(spec: dict, placed: list[dict], kit: dict, step: float = 0.5) -> dict:
    """The checks worth running before any pixels are drawn."""
    w, h = spec["size"]
    errors, warnings = [], []
    for i, a in enumerate(placed):
        name = f"{a['model']}@{a['at'][0]:.1f},{a['at'][1]:.1f}"
        if a["full"][0] < 0 or a["full"][1] < 0 or a["full"][2] > w or a["full"][3] > h:
            errors.append(f"{name} reaches outside the map")
        mat, _, _ = materials(np.array([a["at"][0]]), np.array([a["at"][1]]), spec)
        if (mat[0] == WATER and not a.get("afloat")) or (mat[0] == ICE and not a["on_ice"]):
            errors.append(f"{name} stands on {'open water' if mat[0] == WATER else 'ice'}")
        if kit[a["model"]]["kind"] == "building" and mat[0] in (PATH, PLAZA):
            warnings.append(f"{name} sits on paving")
        for b in placed[i + 1:]:
            if _overlap(a["solid"], b["solid"]):
                errors.append(f"{name} overlaps {b['model']}@{b['at'][0]:.1f},{b['at'][1]:.1f}")

    walk = walk_grid(spec, placed, step)
    cell = lambda p: (int(p[1] / step), int(p[0] / step))   # noqa: E731
    seen = reachable(walk, cell(spec["spawn"]))
    if not seen.any():
        errors.append("the spawn point is not walkable")
    for npc in spec.get("npcs", []):
        r, c = cell(npc["at"])
        if not (0 <= r < seen.shape[0] and 0 <= c < seen.shape[1] and seen[r, c]):
            errors.append(f"npc {npc['character']} at {npc['at']} cannot be reached from the spawn")
    for prop in placed:
        if kit[prop["model"]]["kind"] != "building" or prop.get("afloat"):      # a house over the water faces the water
            continue
        fx, fy = _FRONT[prop["facing"]]
        x0, y0, x1, y1 = prop["solid"]
        door = (prop["at"][0] + fx * ((x1 - x0) / 2 + 0.8), prop["at"][1] + fy * ((y1 - y0) / 2 + 0.8))
        r, c = cell(door)
        if not (0 <= r < seen.shape[0] and 0 <= c < seen.shape[1] and seen[r, c]):
            warnings.append(f"the front of {prop['model']} at {prop['at']} cannot be reached")
    return {
        "pass": not errors, "errors": errors, "warnings": warnings,
        "props": len(placed), "buildings": sum(kit[p["model"]]["kind"] == "building" for p in placed),
        "walkable_pct": round(float(walk.mean()) * 100, 1),
        "reachable_pct_of_walkable": round(float(seen.sum()) / max(int(walk.sum()), 1) * 100, 1),
    }


def blocked_rects(walk: np.ndarray, step: float) -> list[tuple[float, float, float, float]]:
    """Merge blocked cells into rectangles (x0, y0, x1, y1) in metres, for colliders."""
    blocked = ~walk
    rects, open_runs = [], {}
    for r in range(blocked.shape[0] + 1):
        runs = set()
        if r < blocked.shape[0]:
            c = 0
            while c < blocked.shape[1]:
                if blocked[r, c]:
                    start = c
                    while c < blocked.shape[1] and blocked[r, c]:
                        c += 1
                    runs.add((start, c))
                else:
                    c += 1
        for run in list(open_runs):
            if run not in runs:
                rects.append((run[0] * step, open_runs.pop(run) * step, run[1] * step, r * step))
        for run in runs:
            open_runs.setdefault(run, r)
    return rects


# ------------------------------------------------------------------ build

def light_for(model: dict, sprite: dict):
    """Where a prop glows at night: (dx, dy from the anchor, colour, size, energy) or None."""
    height = sprite["image"].height
    name = model["id"]
    if model.get("light"):          # the kit says: [height as a part of the sprite, size, energy, colour]
        part, size, energy = model["light"][:3]
        color = tuple(model["light"][3]) if len(model["light"]) > 3 else (1.0, 0.82, 0.5)
        return (0, -int(height * part), color, size, energy)
    if "lamp" in name:
        return (0, -int(height * 0.82), (1.0, 0.86, 0.55), 1.5, 1.15)
    if name == "christmas_tree":
        return (0, -int(height * 0.5), (1.0, 0.8, 0.5), 2.4, 1.0)
    if name in ("market_stall", "carousel", "tea_house"):
        return (0, -int(height * 0.4), (1.0, 0.78, 0.5), 1.8, 0.9)
    if name == "lighthouse":
        return (0, -int(height * 0.84), (1.0, 0.95, 0.7), 3.2, 1.3)
    if model["kind"] == "building":
        return (0, -int(height * 0.32), (1.0, 0.8, 0.52), 2.6, 0.7)
    return None


def build(spec_path: Path, kit_path: Path, kit_dir: Path, out_dir: Path, library: Path | None = None) -> dict:
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    kit = load_kit(kit_path, kit_dir)
    wanted = {p["model"] for p in spec.get("props", []) + spec.get("rows", []) if "model" in p}
    for group in spec.get("scatter", []):
        wanted |= set(group.get("models") or [group["model"]])
    missing = sorted(wanted - set(kit))
    if missing:
        raise SystemExit(f"These models are not in the kit folder yet: {missing}. Run `build_town.py kit` first.")
    proj = Projection(spec["size"])
    placed = place_props(spec, kit)
    report = audit(spec, placed, kit)

    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "props").mkdir(exist_ok=True)
    rgb, mat, _ = paint_ground(spec, proj, placed, kit)
    ground = Image.fromarray(rgb, "RGB")
    ground.save(out_dir / "ground.png")
    mask = np.zeros(mat.shape, dtype=np.uint8)
    mask[mat == ICE] = 128
    mask[mat == WATER] = 255
    Image.fromarray(np.dstack([mask, mask, mask]), "RGB").save(out_dir / "water_mask.png")

    props_out, lights, used = [], [], {}

    def emit(prop: dict, **extra):
        model = kit[prop["model"]]
        sprite = model["sprites"].get(prop["facing"]) or next(iter(model["sprites"].values()))
        file = f"props/{prop['model']}_{prop['facing']}.png"
        if file not in used:
            sprite["image"].save(out_dir / file)
            used[file] = sprite
        sx, sy = proj.to_screen(prop["at"][0], prop["at"][1])
        sx, sy = int(round(sx)), int(round(sy))
        props_out.append({"model": prop["model"], "facing": prop["facing"], "sprite": file, "x": sx, "y": sy,
                          "anchor": list(sprite["anchor"]), "at": [round(v, 2) for v in prop["at"]], **extra})
        return model, sprite, sx, sy

    backdrop = backdrop_props(spec, proj, kit)
    for prop in backdrop:
        emit(prop, backdrop=True)
    report["backdrop"] = len(backdrop)
    for prop in placed:
        model, sprite, sx, sy = emit(prop)
        glow = light_for(model, sprite)
        if glow:
            lights.append({"x": sx + glow[0], "y": sy + glow[1], "color": list(glow[2]), "scale": glow[3], "energy": glow[4]})
        if sy - sprite["anchor"][1] < 0:
            report["errors"].append(f"{prop['model']} at {prop['at']} is cut off by the top of the canvas")
            report["pass"] = False

    walk = walk_grid(spec, placed)
    colliders = []
    for x0, y0, x1, y1 in blocked_rects(walk, 0.5):
        corners = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
        colliders.append([[round(v, 1) for v in proj.to_screen(x, y)] for x, y in corners])
    w, h = spec["size"]
    bounds = [[round(v, 1) for v in proj.to_screen(x, y)] for x, y in ((0, 0), (w, 0), (w, h), (0, h))]

    def people(entries):
        out = []
        for entry in entries:
            x, y = proj.to_screen(entry["at"][0], entry["at"][1])
            out.append({"character": entry["character"], "x": int(round(x)), "y": int(round(y)),
                        "wander": entry.get("wander", 36)})
        return out

    spawn = proj.to_screen(*spec["spawn"])
    town = {
        "id": spec["id"], "title": spec.get("title", spec["id"]), "size_m": spec["size"],
        "canvas": [proj.width, proj.height], "tile": [HALF_W * 2, HALF_H * 2],
        "ground": "ground.png", "water_mask": "water_mask.png",
        "props": sorted(props_out, key=lambda p: (p["y"], p["x"])),
        "lights": lights, "chunk": chunk_size(lights, proj.width, proj.height),
        "colliders": colliders, "bounds": bounds,
        "player": {"character": spec.get("player", "student_girl"), "x": int(round(spawn[0])), "y": int(round(spawn[1]))},
        "npcs": people(spec.get("npcs", [])),
        "lock": {"ground_sha256": hashlib.sha256((out_dir / "ground.png").read_bytes()).hexdigest()},
    }
    (out_dir / "town.json").write_text(json.dumps(town, indent=1), encoding="utf-8")
    (out_dir / "audit.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    write_preview(town, out_dir, library)
    return {"town": town, "audit": report}


def chunks(width: int, height: int, size: int):
    for y in range(0, height, size):
        for x in range(0, width, size):
            yield x, y, min(size, width - x), min(size, height - y)


def lights_per_chunk(lights: list[dict], width: int, height: int, size: int) -> int:
    """The most lights that reach any one ground tile of this size."""
    worst = 0
    for x, y, w, h in chunks(width, height, size):
        count = 0
        for light in lights:
            radius = 64.0 * light["scale"]
            dx = max(x - light["x"], 0, light["x"] - (x + w))
            dy = max(y - light["y"], 0, light["y"] - (y + h))
            count += dx * dx + dy * dy < radius * radius
        worst = max(worst, count)
    return worst


def chunk_size(lights: list[dict], width: int, height: int) -> int:
    """The largest ground tile on which every tile stays within the engine's light limit."""
    for size in CHUNK_SIZES:
        if lights_per_chunk(lights, width, height, size) <= MAX_LIGHTS_PER_ITEM:
            return size
    return CHUNK_SIZES[-1]


def write_preview(town: dict, out_dir: Path, library: Path | None) -> None:
    canvas = Image.open(out_dir / town["ground"]).convert("RGBA")
    items = [(p["y"], p["x"] - p["anchor"][0], p["y"] - p["anchor"][1], out_dir / p["sprite"], None) for p in town["props"]]
    if library:
        for person in [town["player"]] + town["npcs"]:
            meta_path = library / person["character"] / f"{person['character']}.json"
            if not meta_path.exists():
                continue
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            cell = meta["cell"]
            box = (0, 0, cell, cell)                       # first clip, first direction, first frame
            items.append((person["y"], person["x"] - meta["foot"][0], person["y"] - meta["foot"][1],
                          library / person["character"] / meta["atlas"], box))
    cache = {}
    for _, x, y, path, box in sorted(items, key=lambda item: item[0]):
        if path not in cache:
            cache[path] = Image.open(path).convert("RGBA")
        sprite = cache[path].crop(box) if box else cache[path]
        left, top = max(-x, 0), max(-y, 0)                  # a piece may hang over the edge of the canvas
        right, bottom = min(sprite.width, canvas.width - x), min(sprite.height, canvas.height - y)
        if left < right and top < bottom:
            canvas.alpha_composite(sprite.crop((left, top, right, bottom)), (x + left, y + top))
    canvas.convert("RGB").save(out_dir / "preview.png")


# ------------------------------------------------------------------ Godot

def _poly(points) -> str:
    return "PackedVector2Array(" + ", ".join(f"{x:g}, {y:g}" for x, y in points) + ")"


def export_godot_town(town: dict, out_dir: Path, project: Path, library: Path, all_ids: list[str]) -> str:
    tid = town["id"]
    base = project / "towns" / tid
    (base / "props").mkdir(parents=True, exist_ok=True)
    common = project / "towns" / "common"
    common.mkdir(parents=True, exist_ok=True)
    for name in ("town.gd", "npc_wander.gd", "lake.gdshader"):
        shutil.copyfile(GODOT_DIR / name, common / name)
    for name in ("ground.png", "water_mask.png"):
        shutil.copyfile(out_dir / name, base / name)
    sprites = sorted({p["sprite"] for p in town["props"]})
    for sprite in sprites:
        shutil.copyfile(out_dir / sprite, base / sprite)
    cast = list(dict.fromkeys([town["player"]["character"]] + [n["character"] for n in town["npcs"]]))
    scenes = {c: export_godot.export(library / c / f"{c}.json", project)["scene"] for c in cast}

    res = f"res://towns/{tid}"
    ext = [f'[ext_resource type="Texture2D" path="{res}/ground.png" id="ground"]',
           f'[ext_resource type="Texture2D" path="{res}/water_mask.png" id="mask"]',
           '[ext_resource type="Shader" path="res://towns/common/lake.gdshader" id="lake"]',
           '[ext_resource type="Script" path="res://towns/common/town.gd" id="town"]',
           '[ext_resource type="Script" path="res://towns/common/npc_wander.gd" id="wander"]']
    ext += [f'[ext_resource type="Texture2D" path="{res}/{s}" id="p{i}"]' for i, s in enumerate(sprites)]
    ext += [f'[ext_resource type="PackedScene" path="{scene}" id="c{i}"]' for i, scene in enumerate(scenes.values())]
    sprite_id = {s: f"p{i}" for i, s in enumerate(sprites)}
    scene_id = {c: f"c{i}" for i, c in enumerate(scenes)}
    width, height = town["canvas"]
    others = ", ".join(f'"res://towns/{t}/{t}.tscn"' for t in all_ids)

    lines = [f"[gd_scene load_steps={len(ext) + 4} format=3]", "", *ext, "",
             '[sub_resource type="ShaderMaterial" id="lake_mat"]', 'shader = ExtResource("lake")', "",
             '[sub_resource type="Gradient" id="glow_ramp"]', "offsets = PackedFloat32Array(0, 0.45, 1)",
             "colors = PackedColorArray(1, 1, 1, 1, 1, 1, 1, 0.35, 1, 1, 1, 0)", "",
             '[sub_resource type="GradientTexture2D" id="glow"]', 'gradient = SubResource("glow_ramp")',
             "width = 128", "height = 128", "fill = 1", "fill_from = Vector2(0.5, 0.5)", "fill_to = Vector2(1, 0.5)", "",
             f'[node name="{export_godot.node_name(tid)}" type="Node2D"]', "y_sort_enabled = true",
             'script = ExtResource("town")', f"town_scenes = PackedStringArray({others})", "",
             '[node name="Ground" type="Node2D" parent="."]', "z_index = -100", "",
             '[node name="Water" type="Node2D" parent="."]', "z_index = -99", ""]
    # Tiles, because the engine lights one 2D item with 16 lights at most: a whole-map sprite
    # would lose most of a busy town's lamps.
    mask = np.asarray(Image.open(out_dir / town["water_mask"]).convert("L"))
    size = town.get("chunk", CHUNK_SIZES[0])
    for i, (x, y, w, h) in enumerate(chunks(width, height, size)):
        tile = ["texture_filter = 1", "centered = false", f"position = Vector2({x}, {y})", "region_enabled = true",
                f"region_rect = Rect2({x}, {y}, {w}, {h})", ""]
        lines += [f'[node name="G{i}" type="Sprite2D" parent="Ground"]', 'texture = ExtResource("ground")', *tile]
        if mask[y:y + h, x:x + w].any():
            lines += [f'[node name="W{i}" type="Sprite2D" parent="Water"]', 'material = SubResource("lake_mat")',
                      'texture = ExtResource("mask")', *tile]
    lines += ['[node name="Dusk" type="CanvasModulate" parent="."]', "color = Color(0.46, 0.5, 0.74, 1)", "",
              '[node name="Lights" type="Node2D" parent="."]', "z_index = 50", ""]
    for i, light in enumerate(town["lights"]):
        r, g, b = light["color"]
        lines += [f'[node name="Light{i}" type="PointLight2D" parent="Lights"]',
                  f"position = Vector2({light['x']}, {light['y']})", f"color = Color({r:g}, {g:g}, {b:g}, 1)",
                  f"energy = {light['energy']:g}", 'texture = SubResource("glow")',
                  f"texture_scale = {light['scale']:g}", ""]
    lines += ['[node name="Colliders" type="StaticBody2D" parent="."]', ""]
    for i, polygon in enumerate(town["colliders"]):
        lines += [f'[node name="Block{i}" type="CollisionPolygon2D" parent="Colliders"]', f"polygon = {_poly(polygon)}", ""]
    corners = town["bounds"]
    for i in range(4):          # a thick wall just outside each edge of the map
        a, b = corners[i], corners[(i + 1) % 4]
        cx, cy = sum(p[0] for p in corners) / 4, sum(p[1] for p in corners) / 4
        out = [(a[0] + (a[0] - cx) * 0.2, a[1] + (a[1] - cy) * 0.2), (b[0] + (b[0] - cx) * 0.2, b[1] + (b[1] - cy) * 0.2)]
        lines += [f'[node name="Edge{i}" type="CollisionPolygon2D" parent="Colliders"]',
                  f"polygon = {_poly([a, b, out[1], out[0]])}", ""]
    for i, prop in enumerate(town["props"]):
        lines += [f'[node name="{export_godot.node_name(prop["model"])}{i}" type="Sprite2D" parent="."]',
                  f"position = Vector2({prop['x']}, {prop['y']})", "texture_filter = 1",
                  f'texture = ExtResource("{sprite_id[prop["sprite"]]}")', "centered = false",
                  f"offset = Vector2({-prop['anchor'][0]}, {-prop['anchor'][1]})", ""]
    player = town["player"]
    lines += [f'[node name="Player" parent="." instance=ExtResource("{scene_id[player["character"]]}")]',
              f"position = Vector2({player['x']}, {player['y']})", "speed = 78.0", "",
              '[node name="Camera" type="Camera2D" parent="Player"]', "limit_left = 0", "limit_top = 0",
              f"limit_right = {width}", f"limit_bottom = {height}", "position_smoothing_enabled = true", ""]
    for i, npc in enumerate(town["npcs"]):
        name = f"{export_godot.node_name(npc['character'])}{i}"
        lines += [f'[node name="{name}" parent="." instance=ExtResource("{scene_id[npc["character"]]}")]',
                  f"position = Vector2({npc['x']}, {npc['y']})", "speed = 24.0", "use_keyboard = false", "",
                  f'[node name="Wander" type="Node" parent="{name}"]', 'script = ExtResource("wander")',
                  f"radius = {float(npc['wander']):g}", ""]
    # Snow falls on a layer of its own: on the town's canvas the night tint would darken the flakes away.
    lines += ['[node name="Weather" type="CanvasLayer" parent="."]', "",
              '[node name="Snow" type="CPUParticles2D" parent="Weather"]', "position = Vector2(320, -14)", "amount = 260",
              "lifetime = 9.0", "preprocess = 9.0", "emission_shape = 3", "emission_rect_extents = Vector2(420, 6)",
              "direction = Vector2(0.25, 1)", "spread = 14.0", "gravity = Vector2(0, 0)", "initial_velocity_min = 30.0",
              "initial_velocity_max = 62.0", "scale_amount_min = 1.0", "scale_amount_max = 3.0",
              "color = Color(1, 1, 1, 0.92)", ""]
    (base / f"{tid}.tscn").write_text("\n".join(lines), encoding="utf-8", newline="\n")

    if not (project / "project.godot").exists():
        text = export_godot.PROJECT_GODOT.replace("viewport_width=320", "viewport_width=640")
        text = text.replace("viewport_height=180", "viewport_height=360")
        text = text.replace('run/main_scene="res://main.tscn"', f'run/main_scene="res://towns/{all_ids[0]}/{all_ids[0]}.tscn"')
        text = text.replace('"glb2pixel demo"', '"glb2pixel winter towns"')
        (project / "project.godot").write_text(text, encoding="utf-8", newline="\n")
    return f"{res}/{tid}.tscn"


# ------------------------------------------------------------------ CLI

def _model_info(model: dict, models_dir: Path | None) -> dict:
    """Height and front direction of a kit model. A <id>.json next to the GLB (written by
    make_building.py) wins over the kit file, because it knows the model's real size."""
    info = {"height_m": model["height_m"], "front": model.get("front", 270.0), "tones": 2, "grain": 0.0}
    side = models_dir / f"{model.get('glb', model['id'])}.json" if models_dir else None
    if side and side.exists():
        info.update({k: v for k, v in json.loads(side.read_text(encoding="utf-8")).items() if k in info})
        if "glb" not in model:         # modelled in code, in flat colours: give the pixels something to do
            info.update(tones=3, grain=0.1)
    info.update({k: model[k] for k in ("tones", "grain") if k in model})
    if "glb" in model:                 # another model's GLB at a size of its own
        info["height_m"] = model["height_m"]
    return info


def cmd_kit(args) -> int:
    kit = json.loads(args.kit.read_text(encoding="utf-8"))
    done = skipped = 0
    for model in kit["models"]:
        glb = args.models / f"{model.get('glb', model['id'])}.glb"
        out = args.out / model["id"]
        if not glb.exists():
            skipped += 1
            continue
        if (out / f"{model['id']}.json").exists() and not args.force:
            continue
        info = _model_info(model, args.models)
        units_per_px = 1.0 / (PX_PER_M * info["height_m"])
        cmd = [sys.executable, str(HERE / "glb2pixel.py"), str(glb), "--name", model["id"], "--out", str(out),
               "--view", "iso4", "--cell", "0", "--units-per-px", f"{units_per_px:.8f}", "--frames", "1",
               "--colors", str(model.get("colors", args.colors)), "--static-front", str(info["front"]),
               "--tones", str(info["tones"]), "--grain", str(info["grain"])]
        if args.blender:
            cmd += ["--blender", args.blender]
        result = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if result.returncode != 0:
            print(result.stdout[-1500:], result.stderr[-1500:], file=sys.stderr)
            raise SystemExit(f"glb2pixel failed for {model['id']}")
        facing = next((line for line in result.stdout.splitlines() if "facing:" in line), "")
        print(f"[build_town] kit: {model['id']} ({info['height_m']} m) {facing.split('facing:')[-1].strip()}")
        done += 1
    print(f"[build_town] kit: {done} model(s) converted, {skipped} without a GLB yet")
    return 0


def cmd_build(args) -> int:
    result = build(args.spec, args.kit, args.kit_dir, args.out, args.library)
    town, report = result["town"], result["audit"]
    print(f"[build_town] {town['id']}: {town['canvas'][0]}x{town['canvas'][1]} px, {report['props']} props "
          f"({report['buildings']} buildings) + {report.get('backdrop', 0)} trees beyond the map, "
          f"{len(town['lights'])} lights, {len(town['colliders'])} colliders, "
          f"{len(town['npcs'])} townsfolk")
    worst = lights_per_chunk(town["lights"], *town["canvas"], town["chunk"])
    if worst > MAX_LIGHTS_PER_ITEM:
        print(f"[build_town] warning: {worst} lights reach one ground tile; the engine shows {MAX_LIGHTS_PER_ITEM + 1} at most")
    print(f"[build_town] audit: {'PASS' if report['pass'] else 'FAIL'} - {report['walkable_pct']}% walkable, "
          f"{report['reachable_pct_of_walkable']}% of it reachable from the spawn")
    for line in report["errors"]:
        print(f"[build_town] ERROR: {line}")
    for line in report["warnings"]:
        print(f"[build_town] warning: {line}")
    if args.godot:
        if not args.library:
            raise SystemExit("--godot needs --library (the characters that live in the town)")
        ids = args.towns.split(",") if args.towns else [town["id"]]
        scene = export_godot_town(town, args.out, args.godot, args.library, ids)
        print(f"[build_town] Godot scene: {scene}")
    return 0 if report["pass"] else 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="command", required=True)
    k = sub.add_parser("kit", help="Convert the kit's 3D models into grid-aligned sprites")
    k.add_argument("--kit", required=True, type=Path)
    k.add_argument("--models", required=True, type=Path, help="Folder with <id>.glb files")
    k.add_argument("--out", required=True, type=Path)
    k.add_argument("--colors", type=int, default=28)
    k.add_argument("--blender", default=None)
    k.add_argument("--force", action="store_true", help="Convert again even if the sprites exist")
    k.set_defaults(func=cmd_kit)
    b = sub.add_parser("build", help="Paint the ground, place the kit and audit one town")
    b.add_argument("--spec", required=True, type=Path)
    b.add_argument("--kit", required=True, type=Path)
    b.add_argument("--kit-dir", required=True, type=Path)
    b.add_argument("--out", required=True, type=Path)
    b.add_argument("--library", type=Path, default=None, help="glb2pixel character library, for people and previews")
    b.add_argument("--godot", type=Path, default=None, help="Godot project folder")
    b.add_argument("--towns", default="", help="Comma list of all town ids, for the 1-4 scene switch keys")
    b.set_defaults(func=cmd_build)
    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
