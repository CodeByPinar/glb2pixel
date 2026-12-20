#!/usr/bin/env python3
"""Write the four winter-town layouts (towns/<id>.json), step by step.

    python towns/make_layouts.py            # all four
    python towns/make_layouts.py nordic     # one

A layout file is plain JSON and can be written by hand. A full town has a few hundred
pieces, though, so this script lays each one out the way a builder would:

    1. the ground: lake, streams, streets, squares, piers, hedge rows
    2. the buildings, in rows that show their fronts (facing SE or SW)
    3. the set pieces of each square and shore
    4. street furniture: a lamp every few metres, arches and garlands over the streets
    5. the lived-in clutter beside every house, and things sprinkled along the streets
    6. forest around the edge and small things in every gap (scattered by build_town.py)
    7. the people

Each town was first laid out on 40 x 36 m and later grown to the north and west (`grow`),
where a back street and a west street carry two more rows of houses. Coordinates in this
file are still measured from the corner of the first layout, so the new land has negative
ones; `save` shifts everything so that the finished layout file starts at zero.

Every piece goes through `put`, which refuses anything that would leave the map, stand
on the wrong ground, block a street or overlap what is already there. What it refuses is
printed, so a crowded layout is tuned by reading that list instead of by trial and error.
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))

import build_town as bt  # noqa: E402

PI = math.pi
LAND = (bt.SNOW, bt.SHORE, bt.FIELD)
SQUARE = LAND + (bt.PLAZA,)
STREET = SQUARE + (bt.PATH,)
ON_ICE = (bt.ICE,)
ON_WATER = (bt.WATER, bt.ICE, bt.SHORE)
ON_DOCK = (bt.DOCK,)
GROUND_NAMES = ["snow", "shore", "ice", "water", "plaza", "path", "dock", "bridge", "field"]


class Layout:
    def __init__(self, kit: dict, tid: str, title: str, seed: int, player: str, size=(40, 36), grow=(0, 0), **ground):
        """`grow`: metres of land added west (small x) and north (small y) of the first layout."""
        self.kit = kit
        self.w, self.h = size
        self.x0, self.y0 = -float(grow[0]), -float(grow[1])
        self.spec = {"id": tid, "title": title, "size": list(size), "seed": seed, "player": player,
                     "paths": [], **ground, "props": [], "scatter": [], "npcs": []}
        self.rng = np.random.default_rng(seed + 7)
        self.solids: list[tuple] = []
        self.refused: list[str] = []

    # ---- ground

    def ground_at(self, x, y):
        mat, depth, _ = bt.materials(np.array([float(x)]), np.array([float(y)]), self.spec)
        return int(mat[0]), float(depth[0])

    def path(self, points, width=2.2):
        path = {"points": [[round(float(x), 2), round(float(y), 2)] for x, y in points], "width": width}
        self.spec["paths"].append(path)
        return path

    def shore_point(self, lake: dict, angle: float, offset: float):
        """A point `offset` metres outside (or, if negative, inside) the wobbly shore, on the ray at `angle`."""
        cx, cy = lake["center"]
        rx, ry = lake["radius"]
        lo, hi = 0.2, 2.5
        for _ in range(40):
            mid = (lo + hi) / 2
            depth = bt.lake_depth(np.array([cx + mid * rx * math.cos(angle)]), np.array([cy + mid * ry * math.sin(angle)]), lake)[0]
            lo, hi = (mid, hi) if depth > -offset else (lo, mid)
        return cx + lo * rx * math.cos(angle), cy + lo * ry * math.sin(angle)

    def shore_path(self, lake: dict, start: float, end: float, offset: float, count: int):
        points = [self.shore_point(lake, start + (end - start) * i / (count - 1), offset) for i in range(count)]
        return [(min(max(x, self.x0 + 0.5), self.w - 0.5), min(max(y, self.y0 + 0.5), self.h - 0.5)) for x, y in points]

    # ---- placing

    def put(self, model: str, x: float, y: float, facing: str = "SE", on=LAND, gap: float = 0.1, quiet=False, **flags) -> bool:
        """Place one piece if it fits; says why not otherwise."""
        info = self.kit[model]
        full, solid = bt.footprint(info, [x, y], facing)
        passable = flags.get("walk_under") or info.get("walk_under")
        why = None
        if full[0] < self.x0 + 0.05 or full[1] < self.y0 + 0.05 or full[2] > self.w - 0.05 or full[3] > self.h - 0.05:
            why = "leaves the map"
        else:
            xs = np.array([x, solid[0], solid[2], solid[0], solid[2]], dtype=float)
            ys = np.array([y, solid[1], solid[1], solid[3], solid[3]], dtype=float)
            mats, depths, _ = bt.materials(xs, ys, self.spec)
            if mats[0] not in on:
                why = f"stands on {GROUND_NAMES[mats[0]]}"
            elif on == LAND and depths[0] > -0.25:
                why = "stands on the waterline"
            elif not passable and bt.PATH not in on and any(m in (bt.PATH, bt.BRIDGE) for m in mats[1:]):
                why = "blocks a street"
            elif any(bt._overlap(solid, other, gap) for other in self.solids):
                why = "overlaps a neighbour"
        if why:
            if not quiet:
                self.refused.append(f"{model} at ({x:.1f}, {y:.1f}) {facing}: {why}")
            return False
        self.solids.append(solid)
        if info["kind"] == "building" and not flags.get("afloat"):      # nothing may be put down in front of the door
            fx, fy = bt._FRONT[facing]
            dx, dy = x + fx * ((solid[2] - solid[0]) / 2 + 0.7), y + fy * ((solid[3] - solid[1]) / 2 + 0.7)
            self.solids.append((dx - 0.55, dy - 0.55, dx + 0.55, dy + 0.55))
        self.spec["props"].append({"model": model, "at": [round(float(x), 2), round(float(y), 2)], "facing": facing, **flags})
        return True

    def row(self, model: str, start, end, spacing: float = 2.0, facing: str | None = None, on=LAND, **flags) -> int:
        """Pieces end to end along a line (a fence, a wall); gaps open by themselves where a street crosses."""
        (x0, y0), (x1, y1) = start, end
        count = max(int(round(math.hypot(x1 - x0, y1 - y0) / spacing)), 1)
        facing = facing or ("SW" if abs(x1 - x0) >= abs(y1 - y0) else "SE")
        return sum(self.put(model, x0 + (x1 - x0) * (i + 0.5) / count, y0 + (y1 - y0) * (i + 0.5) / count,
                            facing, on=on, gap=-0.05, quiet=True, **flags) for i in range(count))

    def yard(self, rect, model: str = "fence", open_sides: str = ""):
        """A fence round a rectangle; name the sides to leave open with letters from 'nesw' (n = small y)."""
        x0, y0, x1, y1 = rect
        sides = {"n": ((x0, y0), (x1, y0)), "s": ((x0, y1), (x1, y1)), "w": ((x0, y0), (x0, y1)), "e": ((x1, y0), (x1, y1))}
        for name, (a, b) in sides.items():
            if name not in open_sides:
                self.row(model, a, b)

    def street_row(self, models: list[str], front: float, start: float, end: float, facing: str, gap: float = 0.45) -> int:
        """Buildings shoulder to shoulder along a street, their fronts on one line: `front` is the y of that
        line for a row facing SW, the x for a row facing SE; `start` and `end` run along it. Where a piece
        does not fit (a street crosses, something stands there) the row moves on a metre and tries again."""
        at, made = start, 0
        for model in models:
            wide, deep = self.kit[model]["width_m"], self.kit[model]["depth_m"]
            spot = at
            while spot + wide <= end:
                along, across = spot + wide / 2.0, front - deep / 2.0
                x, y = (along, across) if facing == "SW" else (across, along)
                if self.put(model, x, y, facing, quiet=True):
                    at = spot + wide + gap
                    made += 1
                    break
                spot += 1.0                  # no luck here; a piece that fits nowhere leaves the row as it was
        return made

    def quarter(self, north: list[str], west: list[str], street: float = -5.0):
        """The land added behind the town: a back street with a row of houses north of it and a west
        street with a row west of it. Returns the two streets."""
        back = self.path([[self.x0 + 0.5, street], [self.w - 0.5, street]], 2.2)
        side = self.path([[street, street], [street, self.h - 0.5]], 2.2)
        made = self.street_row(north, street - 1.25, self.x0 + 0.3, self.w - 0.3, "SW")
        made += self.street_row(west, street - 1.25, street + 1.6, self.h - 0.3, "SE")
        if made < len(north) + len(west):
            self.refused.append(f"the new quarter took {made} of {len(north) + len(west)} houses")
        return back, side

    def infill(self, models: list[str], count: int, clear=()) -> int:
        """A few more small houses wherever there is still room for one, fronts towards the viewer."""
        made = tries = 0
        while made < count and tries < 600:
            tries += 1
            x, y = self.rng.uniform(self.x0 + 3, self.w - 3), self.rng.uniform(self.y0 + 3, self.h - 3)
            if any(math.hypot(x - c[0], y - c[1]) < c[2] for c in clear):
                continue
            made += self.put(models[made % len(models)], x, y, "SE" if self.rng.random() < 0.5 else "SW", gap=0.5, quiet=True)
        return made

    def along(self, points, step: float, first: float):
        """Points every `step` metres along a polyline, with the direction of travel: (x, y, dx, dy)."""
        target, start = first, 0.0
        for (x0, y0), (x1, y1) in zip(points[:-1], points[1:]):
            length = math.hypot(x1 - x0, y1 - y0)
            if length < 1e-6:
                continue
            dx, dy = (x1 - x0) / length, (y1 - y0) / length
            while target <= start + length:
                yield x0 + dx * (target - start), y0 + dy * (target - start), dx, dy
                target += step
            start += length

    def lamps(self, path: dict, every: float = 5.5, model: str = "street_lamp", on=LAND, inset: float = 0.55):
        """A lamp every few metres, on alternate sides of the street."""
        side = 1
        for x, y, dx, dy in self.along(path["points"], every, every / 2):
            off = path["width"] / 2 + inset
            for s in (side, -side):
                if self.put(model, x - dy * off * s, y + dx * off * s, "SE", on=on, quiet=True):
                    break
            side = -side

    def sprinkle(self, models: list[str], count: int, reach=(0.7, 2.4), on=LAND, paths=None) -> int:
        """Small things at random spots beside the streets."""
        paths = paths or self.spec["paths"]
        made = tries = 0
        while made < count and tries < count * 50:
            tries += 1
            path = paths[int(self.rng.integers(0, len(paths)))]
            points = path["points"]
            i = int(self.rng.integers(0, len(points) - 1))
            (x0, y0), (x1, y1) = points[i], points[i + 1]
            length = math.hypot(x1 - x0, y1 - y0)
            if length < 0.5:
                continue
            t, side = self.rng.random(), 1 if self.rng.random() < 0.5 else -1
            off = path["width"] / 2 + self.rng.uniform(*reach)
            x = x0 + (x1 - x0) * t - (y1 - y0) / length * off * side
            y = y0 + (y1 - y0) * t + (x1 - x0) / length * off * side
            made += self.put(models[made % len(models)], x, y, "SE" if self.rng.random() < 0.5 else "SW", on=on, quiet=True)
        return made

    def clutter(self, models: list[str], per_building: int = 3):
        """The things that pile up beside a house: firewood, barrels, a sled, a bush by the door."""
        buildings = [p for p in self.spec["props"] if self.kit[p["model"]]["kind"] == "building"]
        n = 0
        for prop in buildings:
            (x0, y0, x1, y1), _ = bt.footprint(self.kit[prop["model"]], prop["at"], prop["facing"])
            if prop["facing"] in ("SW", "NE"):      # the front looks down-left; the side we see looks down-right
                spots = [(x0 + 0.8, y1 + 0.7), (x1 - 0.8, y1 + 0.7), (x1 + 0.8, y1 - 1.0), (x1 + 0.8, y0 + 1.2), (x1 + 0.9, (y0 + y1) / 2)]
            else:
                spots = [(x1 + 0.7, y0 + 0.8), (x1 + 0.7, y1 - 0.8), (x1 - 1.0, y1 + 0.8), (x0 + 1.2, y1 + 0.8), ((x0 + x1) / 2, y1 + 0.9)]
            order = self.rng.permutation(len(spots))
            placed = 0
            for index in order:
                if placed >= per_building:
                    break
                x, y = spots[int(index)]
                if self.put(models[n % len(models)], x, y, "SE" if self.rng.random() < 0.5 else "SW", quiet=True):
                    placed += 1
                    n += 1

    def ring(self, models: list[str], centre, radius, angles, on=STREET):
        """Stalls and the like round a square, each turned so that we see its front."""
        for model, angle in zip(models, angles):
            x, y = centre[0] + radius[0] * math.cos(angle), centre[1] + radius[1] * math.sin(angle)
            dx, dy = centre[0] - x, centre[1] - y
            facing = ("SE" if abs(dx) > abs(dy) else "SW") if (dx if abs(dx) > abs(dy) else dy) > 0 else ("SW" if abs(dx) > abs(dy) else "SE")
            self.put(model, x, y, facing, on=on)

    def scatter(self, models, count: int, **options):
        key = {"models": list(models)} if not isinstance(models, str) else {"model": models}
        self.spec["scatter"].append({**key, "count": count, **options})

    def forest(self, edge: int, inside: int, small: int, clear=()):
        """Trees along the edge of the map, a mix inside, and low things in every gap that is left.
        (build_town.py plants the forest beyond the edge by itself.)"""
        self.scatter(["pine_tall", "pine_snowy", "pine_snowy"], edge, band=[0.4, 6.0], min_gap=0.3, paving=0.4, keep_clear=list(clear))
        self.scatter(["pine_snowy", "pine_small", "bare_tree", "pine_small"], inside, min_gap=0.3, paving=0.6, keep_clear=list(clear))
        self.scatter(["bush_snowy", "rock_snowy", "snow_pile", "bush_snowy", "pine_small"], small, min_gap=0.2, paving=0.4, shore=0.3)

    def people(self, *entries):
        for character, x, y, wander in entries:
            self.spec["npcs"].append({"character": character, "at": [x, y], "wander": wander})

    def finished(self) -> dict:
        """The layout as build_town.py reads it: everything shifted so the grown map starts at zero."""
        dx, dy = -self.x0, -self.y0

        def pt(p):
            return [round(p[0] + dx, 2), round(p[1] + dy, 2)]

        def box(r):
            return [round(r[0] + dx, 2), round(r[1] + dy, 2), round(r[2] + dx, 2), round(r[3] + dy, 2)]

        def ring(c):
            return [round(c[0] + dx, 2), round(c[1] + dy, 2), c[2]]

        spec = json.loads(json.dumps(self.spec))
        spec["size"] = [self.w + dx, self.h + dy]
        for key in ("lakes", "plazas", "rinks"):
            for item in spec.get(key, []):
                item["center"] = pt(item["center"])
        for key in ("streams", "paths"):
            for item in spec.get(key, []):
                item["points"] = [pt(p) for p in item["points"]]
        for key in ("docks", "fields"):
            for item in spec.get(key, []):
                item["rect"] = box(item["rect"])
        for prop in spec["props"]:
            prop["at"] = pt(prop["at"])
        for person in spec["npcs"]:
            person["at"] = pt(person["at"])
        spec["spawn"] = pt(spec["spawn"])
        spec["keep_clear"] = [ring(c) for c in spec.get("keep_clear", [])]
        for group in spec["scatter"]:
            if "region" in group:
                group["region"] = box(group["region"])
            if "keep_clear" in group:
                group["keep_clear"] = [ring(c) for c in group["keep_clear"]]
        return spec

    def save(self, folder: Path) -> Path:
        out = folder / f"{self.spec['id']}.json"
        out.write_text(json.dumps(self.finished(), indent=1, ensure_ascii=False), encoding="utf-8")
        buildings = sum(self.kit[p["model"]]["kind"] == "building" for p in self.spec["props"])
        print(f"[make_layouts] {self.spec['id']}: {len(self.spec['props'])} placed ({buildings} buildings), "
              f"{sum(g['count'] for g in self.spec['scatter'])} to scatter, {len(self.spec['npcs'])} townsfolk, "
              f"{len(self.refused)} refused")
        for line in self.refused:
            print(f"    refused: {line}")
        return out


# ------------------------------------------------------------------ 1. Alpine village on a frozen lake

def alpine(kit) -> Layout:
    lake = {"center": [30, 27], "radius": [10, 8], "wobble": 0.1, "phase": 0.6}
    t = Layout(kit, "alpine", "Alp Koyu - Donmus Gol", 11, "student_girl", grow=(13, 14), lakes=[lake], ice_width=99,
               rinks=[{"center": [29.6, 26.8], "radius": [6.0, 4.2]}],
               plazas=[{"center": [17, 15], "radius": [5.2, 4.6]}], spawn=[17, 18.6], trails=22)
    # 1. streets: the main street through the square, a road north, lanes west, a promenade round the ice
    promenade = t.shore_path(lake, 0.97 * PI, 1.74 * PI, 1.5, 10)
    main_w = t.path([[-12.5, 15], [12, 15]], 2.4)
    main_e = t.path([[22, 15], [39.5, 14.6]], 2.4)
    north = t.path([[21.5, -13.5], [21.5, 12.7]], 2.2)
    lake_road = t.path([[17, 19.4], [17.6, 23.0], promenade[1]], 2.2)
    prom = t.path(promenade + [(38.4, 17.6), (38.4, 14.7)], 1.8)
    west_lane = t.path([[9.5, 16.1], [9.5, 28.5]], 2.0)
    lower_lane = t.path([[-5.0, 28.5], [15, 28.5], promenade[0]], 2.0)
    streets = [main_w, main_e, north, lake_road, prom, west_lane, lower_lane]
    # ... and the new quarter behind the village: a back street and a west street with their rows of houses
    streets += t.quarter(["windmill", "cottage_log", "ski_lodge", "cottage_stone", "chalet_a", "cottage_log", "smithy", "chalet_b",
                          "bakery", "cottage_log", "chalet_b", "cottage_stone", "cottage_log"],
                         ["cottage_log", "chalet_b", "cottage_stone", "alpine_barn", "cottage_log", "chalet_b", "cottage_log", "cottage_stone"])

    # 2. buildings: rows north of the streets look south-west, rows west of the lanes look south-east
    for model, x, y, facing in [
            ("alpine_inn", 17, 7.6, "SW"), ("alpine_church", 5.0, 9.0, "SW"), ("chalet_b", 11.0, 9.6, "SW"),
            ("chalet_a", 27.6, 9.4, "SW"), ("chalet_b", 34.6, 9.6, "SW"), ("alpine_barn", 30.0, 3.5, "SW"),
            ("chalet_b", 36.6, 3.8, "SW"), ("chalet_a", 10.2, 3.4, "SW"), ("chalet_b", 5.2, 19.5, "SE"),
            ("chalet_b", 5.2, 24.6, "SE"), ("alpine_barn", 13.3, 24.0, "SW"), ("chalet_a", 5.0, 32.5, "SE"),
            ("chalet_b", 13.2, 32.8, "SE")]:
        t.put(model, x, y, facing)

    # 3. the square: the big tree, the market, the things in front of the inn
    t.put("christmas_tree", 17, 15, on=SQUARE)
    t.ring(["market_stall", "stall_green", "market_stall", "stall_blue", "market_stall", "stall_green"], (17, 15), (3.9, 3.3),
           [0.88 * PI, 1.25 * PI, 1.72 * PI, 0.16 * PI, 0.36 * PI, 0.72 * PI])
    for model, x, y, facing in [("nutcracker", 15.6, 10.95, "SW"), ("nutcracker", 18.4, 10.95, "SW"), ("sleigh", 19.2, 15.0, "SW"),
                                ("gift_pile", 18.6, 14.2, "SE"), ("gift_pile", 15.6, 16.6, "SE"), ("brazier", 15.3, 12.6, "SE"),
                                ("brazier", 18.9, 12.5, "SE"), ("bench", 14.6, 17.9, "SE"), ("bench", 20.6, 16.9, "SW"),
                                ("christmas_tree_small", 13.3, 11.3, "SE"), ("christmas_tree_small", 20.7, 18.9, "SE")]:
        t.put(model, x, y, facing, on=SQUARE)
    # the churchyard and the farm yards
    t.yard((2.4, 5.6, 7.7, 12.9), "stone_wall", open_sides="s")
    t.yard((9.8, 20.4, 16.4, 27.2), "fence", open_sides="s")
    t.yard((2.4, 16.7, 7.9, 27.3), "fence", open_sides="e")
    t.yard((26.4, 0.6, 33.6, 6.6), "fence", open_sides="s")
    for model, x, y in [("haystack", 16.0, 31.0), ("haystack", 18.6, 33.4), ("well", 9.3, 13.0), ("log_pile", 25.0, 4.2),
                        ("igloo", 24.6, 6.0), ("snowman", 36.6, 16.6), ("snowman", 12.0, 19.2), ("ski_rack", 24.2, 17.0),
                        ("stall_blue", 26.8, 12.6), ("signpost", 23.2, 13.3), ("sled", 31.0, 12.6), ("snowman", 20.2, 30.6),
                        ("haystack", 37.4, 12.4), ("igloo", 19.4, 20.9), ("well", 31.6, 12.6)]:
        t.put(model, x, y, "SW")
    # on the ice: fishing huts, a boat frozen in, lanterns round the rink
    for model, x, y, facing in [("ice_hut_red", 36.2, 30.4, "SW"), ("ice_hut_teal", 33.2, 32.6, "SE"), ("rowboat", 24.2, 31.6, "SE"),
                                ("ice_hut_red", 23.6, 28.0, "SE")]:
        t.put(model, x, y, facing, on=ON_ICE, on_ice=True)
    for i in range(10):
        a = math.tau * i / 10 + 0.3
        t.put("lantern", 29.6 + 6.9 * math.cos(a), 26.8 + 5.0 * math.sin(a), on=ON_ICE, on_ice=True)

    # 4. street furniture
    for street in streets:
        t.lamps(street, 6.0 if street is not prom else 5.0, "street_lamp" if street is not prom else "lantern")
    t.put("light_arch", 11.2, 15, "SE", on=STREET)
    t.put("light_arch", 22.9, 15, "SE", on=STREET)
    t.put("light_arch", 21.5, 11.6, "SW", on=STREET)
    for x in (4.5, 28.0, 34.0):
        t.put("garland_poles", x, 15 if x < 20 else 14.8, "SE", on=STREET)
    t.put("garland_poles", 9.5, 22.0, "SW", on=STREET)

    # 5. clutter and things along the streets
    t.clutter(["log_pile", "sled", "barrels", "bush_snowy", "snowman", "crates", "christmas_tree_small", "ski_rack", "snow_pile"])
    t.sprinkle(["bench", "snowman", "lantern", "bush_snowy", "sled", "snow_pile", "bench", "christmas_tree_small"], 26)

    # 6. forest and filler
    t.infill(["cottage_log", "cottage_stone"], 3, clear=[(17, 15, 9), (29.6, 26.8, 12)])
    t.spec["keep_clear"] = [[17, 15, 6.6]]
    t.forest(84, 44, 80)

    # 7. people: shoppers on the square, skaters on the rink, neighbours in the lanes
    t.people(("granny", 14.4, 15.4, 36), ("chef", 13.6, 13.8, 30), ("knight", 20.2, 12.4, 36), ("shiba_dog", 18.8, 19.2, 48),
             ("student_boy", 28.0, 25.6, 70), ("princess", 31.4, 28.2, 70), ("mage_girl", 27.2, 28.6, 60), ("ninja", 32.6, 25.0, 60),
             ("lamb", 7.6, 17.0, 36), ("farmer", 12.4, 28.4, 40), ("explorer", 24.6, 19.6, 40), ("doctor", 30.6, 15.0, 40),
             ("bunny", 9.6, 20.4, 40), ("viking", 21.4, 8.0, 40),
             ("astronaut", 6.0, -5.0, 40), ("pirate", 32.0, -5.0, 40), ("calico_cat", -5.0, 8.0, 40), ("piglet", -5.0, 24.0, 40))
    return t


# ------------------------------------------------------------------ 2. Nordic fishing harbour on open water

def nordic(kit) -> Layout:
    lake = {"center": [36, 30], "radius": [17, 14], "wobble": 0.07, "phase": 1.9}
    t = Layout(kit, "nordic", "Kuzey Limani", 23, "student_boy", grow=(13, 14), lakes=[lake], ice_width=1.2,
               plazas=[{"center": [15, 18], "radius": [3.6, 3.1]}],
               docks=[{"rect": [18.6, 21.8, 30.5, 24.2]}, {"rect": [26.3, 15.6, 28.7, 26.5]}, {"rect": [17.6, 29.4, 25.5, 31.4]}],
               spawn=[17.4, 20.6], trails=18)
    # 1. streets: the quay follows the water; three streets run inland
    quay = t.path(t.shore_path(lake, 0.875 * PI, 1.56 * PI, 2.9, 13), 2.4)
    high = t.path([[-12.5, 18], [11.6, 18]], 2.2)
    link = t.path([[15, 18], t.shore_point(lake, 1.17 * PI, 2.9)], 2.0)
    upper = t.path([[-5.0, 8.6], [26, 8.6], [31.4, 10.4], t.shore_point(lake, 1.46 * PI, 2.9)], 2.2)
    cross = t.path([[15, 15.2], [15, -5.0]], 2.0)
    lower = t.path([[-5.0, 26.6], [12.6, 26.6], t.shore_point(lake, 1.04 * PI, 2.9)], 2.0)
    streets = [quay, high, link, upper, cross, lower]
    streets += t.quarter(["chapel_white", "cottage_red", "rorbu_yellow", "cottage_blue", "harbour_office", "cottage_red", "rorbu_small",
                          "rorbu_yellow", "cottage_red", "boathouse", "cottage_blue", "rorbu_small", "cottage_red"],
                         ["cottage_red", "rorbu_small", "cottage_blue", "smithy", "rorbu_yellow", "cottage_red", "rorbu_small",
                          "cottage_blue", "cottage_red"])

    # 2. buildings: cabins on stilts over the water, yellow houses and sheds behind the quay
    for model, angle, facing in [("rorbu_red", 0.925 * PI, "SE"), ("sjohus", 1.085 * PI, "SE"), ("rorbu_red", 1.25 * PI, "SE"),
                                 ("sjohus", 1.425 * PI, "SW"), ("rorbu_red", 1.51 * PI, "SW")]:
        x, y = t.shore_point(lake, angle, -1.9 if model == "sjohus" else -1.5)
        t.put(model, x, y, facing, on=ON_WATER, afloat=True)
    for model, x, y, facing in [
            ("lighthouse", 35.2, 6.6, "SW"),
            ("rorbu_yellow", 1.6, 4.6, "SW"), ("rorbu_small", 6.2, 5.4, "SW"), ("rorbu_yellow", 10.9, 4.6, "SW"),
            ("rorbu_small", 18.9, 5.4, "SW"), ("boathouse", 24.4, 4.7, "SW"),
            ("rorbu_yellow", 3.4, 13.9, "SW"), ("rorbu_small", 7.5, 14.8, "SW"), ("rorbu_yellow", 11.7, 13.4, "SW"),
            ("fish_hall", 20.0, 12.4, "SW"),
            ("rorbu_small", 3.6, 23.6, "SW"), ("rorbu_yellow", 8.6, 22.7, "SW"), ("rorbu_small", 13.6, 23.6, "SW"),
            ("rorbu_yellow", 3.4, 31.6, "SE"), ("rorbu_small", 30.4, 6.4, "SW")]:
        t.put(model, x, y, facing)

    # 3. the square, the drying racks and the harbour
    t.put("christmas_tree", 15, 18.2, on=STREET)
    t.ring(["market_stall", "stall_blue", "stall_green", "market_stall"], (15, 18), (3.0, 2.6), [0.86 * PI, 1.3 * PI, 1.72 * PI, 0.62 * PI])
    for model, x, y in [("gift_pile", 16.6, 19.6), ("brazier", 13.0, 19.9), ("bench", 17.4, 16.5), ("sleigh", 12.9, 20.4)]:
        t.put(model, x, y, "SW", on=STREET)
    for x, y, facing in [(29.0, 2.2, "SW"), (33.4, 2.4, "SW"), (37.4, 2.6, "SW"), (9.4, 30.4, "SW"), (9.4, 33.4, "SW"), (13.4, 32.0, "SW")]:
        t.put("fish_rack", x, y, facing)
    for model, angle, out, facing in [("fishing_boat", 1.135 * PI, 7.0, "SW"), ("fishing_boat", 1.3 * PI, 9.5, "SE"),
                                      ("fishing_boat", 1.02 * PI, 8.5, "SW"), ("rowboat", 1.2 * PI, 5.0, "SW"),
                                      ("rowboat", 1.37 * PI, 5.5, "SE"), ("rowboat", 1.07 * PI, 5.5, "SE"),
                                      ("rowboat", 1.47 * PI, 6.0, "SW"), ("rowboat", 0.95 * PI, 5.0, "SW")]:
        x, y = t.shore_point(lake, angle, -out)                         # boats lie well out from the stilts
        t.put(model, x, y, facing, on=ON_WATER, afloat=True)
    for model, x, y in [("crates", 21.2, 22.3), ("barrels", 24.4, 23.8), ("buoy_pile", 29.4, 22.3), ("lantern", 30.2, 23.9),
                        ("buoy_pile", 26.8, 25.6), ("crates", 28.2, 19.6), ("lantern", 26.6, 17.0), ("barrels", 20.6, 31.0),
                        ("lantern", 25.2, 29.7), ("lantern", 22.6, 22.1), ("lantern", 28.4, 26.2), ("crates", 23.4, 29.8),
                        ("lantern", 19.0, 23.9), ("lantern", 28.4, 21.0)]:
        t.put(model, x, y, "SE", on=ON_DOCK)
    t.yard((26.6, 0.4, 39.4, 4.4), "fence", open_sides="s")
    t.yard((7.0, 28.6, 15.6, 35.4), "fence", open_sides="n")
    for model, x, y in [("signpost", 18.9, 17.4), ("well", 6.6, 20.9), ("buoy_pile", 21.6, 16.2), ("barrels", 22.6, 10.6),
                        ("crates", 17.0, 10.8), ("snowman", 9.0, 19.8), ("rowboat", 15.0, 24.9), ("buoy_pile", 12.0, 10.4),
                        ("log_pile", 6.8, 10.5), ("rowboat", 36.6, 12.4), ("barrels", 37.6, 9.4), ("crates", 29.6, 9.0),
                        ("igloo", 30.6, 12.6), ("haystack", 2.0, 34.4)]:
        t.put(model, x, y, "SW")
    t.scatter(["rock_snowy", "rock_snowy", "bush_snowy"], 14, region=[30, 4.5, 39.5, 12], min_gap=0.2, paving=0.4, shore=0.3)

    # 4. street furniture
    for street in streets:
        t.lamps(street, 5.6)
    t.put("light_arch", 11.0, 18, "SE", on=STREET)
    t.put("light_arch", 15, 14.6, "SW", on=STREET)
    for x, y, facing in [(5.0, 18, "SE"), (8.0, 8.6, "SE"), (20.0, 8.6, "SE"), (6.0, 26.6, "SE")]:
        t.put("garland_poles", x, y, facing, on=STREET)

    # 5. clutter and things along the streets
    t.clutter(["buoy_pile", "barrels", "crates", "log_pile", "sled", "bush_snowy", "christmas_tree_small", "snow_pile"])
    t.sprinkle(["bench", "crates", "lantern", "barrels", "snowman", "buoy_pile", "bush_snowy", "sled"], 26)

    # 6. forest and filler
    t.infill(["cottage_red", "cottage_blue"], 3, clear=[(15, 18, 7)])
    t.spec["keep_clear"] = [[15, 18, 4.6]]
    t.forest(64, 34, 76)

    # 7. people
    t.people(("pirate", 24.0, 23.0, 36), ("explorer", 27.5, 20.5, 36), ("viking", 14.0, 16.4, 30), ("calico_cat", 13.6, 19.8, 40),
             ("chef", 17.2, 16.6, 30), ("ranger", 31.0, 13.0, 40), ("farmer", 6.0, 18.0, 40), ("granny", 9.0, 8.6, 40),
             ("doctor", 19.0, 8.6, 40), ("student_girl", 6.0, 26.6, 40), ("knight", 34.0, 10.0, 36), ("shiba_dog", 20.6, 23.0, 30),
             ("astronaut", 15.0, 11.0, 30), ("mage_girl", 22.0, 30.3, 24),
             ("princess", 4.0, -5.0, 40), ("ninja", 30.0, -5.0, 40), ("bunny", -5.0, 12.0, 40), ("lamb", -5.0, 30.0, 40))
    return t


# ------------------------------------------------------------------ 3. Old town New Year market by a half-frozen lake

def oldtown(kit) -> Layout:
    lake = {"center": [38, 11], "radius": [10, 9], "wobble": 0.09, "phase": 2.6}
    t = Layout(kit, "oldtown", "Eski Sehir Yilbasi Pazari", 37, "mage_girl", grow=(13, 14), lakes=[lake], ice_width=3.0,
               streams=[{"points": [[30.5, 17.5], [27, 24], [27, 36.5]], "width": 3.0}],
               plazas=[{"center": [15, 17], "radius": [7.6, 6.6]}, {"center": [33.6, 32.4], "radius": [4.6, 3.2]}],
               docks=[{"rect": [28.2, 10.6, 33.4, 12.0]}], spawn=[15, 20.8], trails=14)
    # 1. streets
    west = t.path([[-12.5, 15.8], [8, 16.4]], 2.4)
    south = t.path([[15, 23], [16.2, 28], [39.5, 28]], 2.4)
    gate = t.path([[20, 28], [20, 35.5]], 2.2)
    tower = t.path([[15, 10.5], [15, 12]], 2.2)
    lakeside = t.path([[22.4, 15.4], [26.4, 12.8], [28.4, 11.3]], 2.0)
    canal_walk = t.path([[31.6, 19.6], [29.6, 24.2], [29.6, 26.8]], 1.6)
    streets = [west, south, gate, tower, lakeside, canal_walk]
    streets += t.quarter(["windmill", "townhouse_ochre", "bakery", "townhouse_blue", "town_hall", "townhouse_rose", "toy_shop",
                          "townhouse_green", "timber_house_a", "townhouse_ochre", "smithy", "townhouse_blue", "cottage_blue"],
                         ["townhouse_green", "toy_shop", "townhouse_rose", "bakery", "townhouse_blue", "timber_house_a",
                          "townhouse_ochre", "cottage_blue", "townhouse_green"])

    # 2. buildings: row houses shoulder to shoulder round the square
    for model, x, y, facing in [
            ("clock_tower", 15, 7.6, "SW"),
            ("townhouse_ochre", 6.6, 7.5, "SW"), ("toy_shop", 10.9, 7.9, "SW"),
            ("townhouse_rose", 19.3, 7.5, "SW"), ("townhouse_green", 23.3, 7.5, "SW"),
            ("timber_house_a", 27.3, 7.2, "SW"), ("timber_house_b", 10.6, 2.9, "SW"), ("timber_house_a", 19.4, 2.7, "SW"),
            ("timber_house_a", 24.6, 2.7, "SW"), ("townhouse_rose", 4.4, 2.6, "SW"),
            ("timber_house_b", 4.3, 21.4, "SE"), ("townhouse_rose", 4.4, 26.9, "SE"), ("townhouse_green", 4.4, 30.9, "SE"),
            ("townhouse_blue", 4.4, 12.4, "SE"),
            ("cafe", 25.2, 19.4, "SW"),
            ("townhouse_blue", 34.0, 24.0, "SW"), ("townhouse_ochre", 37.9, 24.0, "SW"),
            ("timber_house_b", 10.2, 32.6, "SW")]:
        t.put(model, x, y, facing, on=SQUARE)

    # 3. the market square, the lake pier and the park
    t.put("christmas_tree", 15, 17, on=SQUARE)
    t.put("carousel", 10.6, 20.4, on=SQUARE)
    t.put("fountain", 19.6, 20.6, on=SQUARE)
    t.ring(["market_stall", "stall_blue", "market_stall", "stall_green", "market_stall", "stall_blue", "market_stall", "stall_green"],
           (15, 17), (5.9, 5.0), [0.9 * PI, 1.12 * PI, 1.33 * PI, 1.66 * PI, 1.86 * PI, 0.06 * PI, 0.45 * PI, 0.62 * PI])
    for model, x, y, facing in [("stall_green", 22.6, 25.0, "SW"), ("market_stall", 19.4, 25.4, "SW"), ("stall_blue", 11.8, 25.6, "SW"),
                                ("market_stall", 8.6, 25.0, "SE")]:
        t.put(model, x, y, facing, on=SQUARE)
    for model, x, y, facing in [("nutcracker", 13.3, 11.2, "SW"), ("nutcracker", 16.7, 11.2, "SW"), ("sleigh", 17.6, 14.4, "SW"),
                                ("gift_pile", 16.8, 18.3, "SE"), ("gift_pile", 13.2, 15.6, "SE"), ("gift_pile", 14.0, 19.0, "SE"),
                                ("brazier", 12.4, 17.6, "SE"), ("brazier", 17.8, 16.6, "SE"), ("brazier", 15.2, 21.4, "SE"),
                                ("bench", 13.4, 13.9, "SW"), ("bench", 17.2, 22.0, "SE"), ("bench", 9.6, 17.6, "SE"),
                                ("table_set", 22.6, 23.0, "SE"), ("table_set", 25.4, 23.6, "SE"), ("table_set", 20.6, 22.9, "SE"),
                                ("christmas_tree_small", 12.2, 13.4, "SE"), ("christmas_tree_small", 18.6, 23.0, "SE"),
                                ("lantern", 12.2, 22.6, "SE"), ("lantern", 21.4, 19.0, "SE")]:
        t.put(model, x, y, facing, on=STREET)
    t.put("garland_poles", 15, 13.4, "SW", on=SQUARE)
    t.put("garland_poles", 11.4, 17.0, "SE", on=SQUARE)
    t.put("fishing_boat", 32.2, 13.6, "SW", on=ON_WATER, afloat=True)
    t.put("rowboat", 31.4, 9.4, "SE", on=ON_WATER, afloat=True)
    t.put("rowboat", 27.0, 31.4, "SE", on=ON_WATER, afloat=True)
    t.put("ice_hut_teal", 32.6, 6.4, "SW", on=ON_ICE, on_ice=True)
    for model, x, y in [("crates", 29.2, 11.3), ("lantern", 33.0, 11.6)]:
        t.put(model, x, y, on=ON_DOCK)
    t.put("gazebo", 33.6, 32.4, on=SQUARE)
    for model, x, y, facing in [("bench", 30.4, 30.6, "SE"), ("bench", 36.6, 34.4, "SW"), ("nutcracker", 30.6, 34.2, "SE"),
                                ("brazier", 36.8, 30.6, "SE"), ("christmas_tree_small", 37.4, 32.6, "SE")]:
        t.put(model, x, y, facing, on=SQUARE)
    for x in (24.9, 29.1):                                             # railings along the canal
        t.row("fence", (x, 29.4), (x, 35.6))
        t.row("fence", (x, 24.6), (x, 26.6))
    for model, x, y in [("well", 8.4, 13.2), ("signpost", 18.6, 26.2), ("snowman", 22.6, 31.4), ("igloo", 22.8, 34.0),
                        ("sled", 24.0, 30.2), ("snowman", 37.0, 20.4), ("bench", 34.2, 20.2), ("log_pile", 15.4, 34.6),
                        ("barrels", 28.6, 14.6), ("crates", 30.2, 3.4), ("snowman", 15.6, 30.6), ("haystack", 17.0, 32.6)]:
        t.put(model, x, y, "SW")

    # 4. street furniture
    for street in streets:
        t.lamps(street, 5.0)
    for i in range(9):                                                  # lamps round the square
        a = math.tau * (i + 0.5) / 9
        t.put("street_lamp", 15 + 7.1 * math.cos(a), 17 + 6.1 * math.sin(a), on=SQUARE, quiet=True)
    t.put("light_arch", 8.2, 16.3, "SE", on=STREET)
    t.put("light_arch", 15.6, 25.2, "SW", on=STREET)
    t.put("light_arch", 20, 30.4, "SW", on=STREET)
    for x in (23.4, 33.6, 37.6):
        t.put("garland_poles", x, 28, "SE", on=STREET)

    # 5. clutter and things along the streets
    t.clutter(["barrels", "crates", "christmas_tree_small", "bush_snowy", "sled", "snowman", "log_pile", "snow_pile"])
    t.sprinkle(["bench", "lantern", "bush_snowy", "snowman", "christmas_tree_small", "barrels", "sled", "snow_pile"], 24)

    # 6. trees and filler: an old town has street trees, not a forest
    t.infill(["cottage_blue", "cottage_stone"], 3, clear=[(15, 17, 11), (33.6, 32.4, 6)])
    t.spec["keep_clear"] = [[15, 17, 8.6]]
    t.scatter(["bare_tree", "pine_snowy", "bare_tree", "pine_small"], 26, region=[28, 13, 39.6, 35.6], min_gap=0.4, paving=0.8)
    t.forest(52, 34, 70)

    # 7. people
    t.people(("princess", 17.6, 15.6, 36), ("doctor", 11.6, 17.4, 36), ("granny", 19.2, 17.4, 36), ("bunny", 16.2, 19.4, 40),
             ("student_girl", 24.5, 28.0, 40), ("knight", 15.0, 11.6, 24), ("astronaut", 20.0, 31.0, 30), ("chef", 13.4, 14.2, 30),
             ("pirate", 30.6, 11.3, 20), ("student_boy", 12.6, 21.8, 36), ("ninja", 8.8, 16.2, 30), ("viking", 33.6, 29.9, 30),
             ("piglet", 36.0, 28.0, 30), ("explorer", 18.2, 19.4, 36), ("farmer", 5.0, 16.0, 30),
             ("ranger", 8.0, -5.0, 40), ("shiba_dog", 28.0, -5.0, 40), ("lamb", -5.0, 6.0, 40), ("calico_cat", -5.0, 28.0, 40))
    return t


# ------------------------------------------------------------------ 4. Black Sea highland village round a mountain lake

def yayla(kit) -> Layout:
    lake = {"center": [21, 19], "radius": [8.5, 6.5], "wobble": 0.13, "phase": 0.2}
    ring = [[round(21 + 11.5 * math.cos(math.tau * i / 12), 2), round(19 + 9.5 * math.sin(math.tau * i / 12), 2)] for i in range(13)]
    t = Layout(kit, "yayla", "Karadeniz Yaylasi", 53, "ranger", grow=(13, 14), lakes=[lake], ice_width=0.8,
               streams=[{"points": [[22.4, -14.5], [21, -0.5], [19.6, 6], [20.6, 13.2]], "width": 2.2},
                        {"points": [[16.5, 24], [12.5, 30], [10.5, 36.5]], "width": 2.4}],
               plazas=[{"center": [31.2, 11.8], "radius": [3.4, 2.5]}],
               docks=[{"rect": [20, 21.6, 22, 26.6]}, {"rect": [12.6, 17.0, 16.4, 18.4]}],
               fields=[{"rect": [1.2, 9.4, 8.2, 14.6], "along": "x"}, {"rect": [35.0, 15.0, 39.2, 17.6], "along": "x"},
                       {"rect": [34.0, 20.4, 39.2, 25.8], "along": "x"}, {"rect": [14.6, 30.6, 21.4, 35.4], "along": "y"},
                       {"rect": [22.6, 1.0, 28.4, 3.6], "along": "x"}],
               spawn=[21, 27.6], trails=20)
    # 1. paths: a ring round the lake, a road east, tracks up to the houses
    loop = t.path(ring, 2.2)
    pier = t.path([[21, 26.3], [21, 28.5]], 1.8)
    east = t.path([[32.5, 19], [39.5, 19]], 2.2)
    tea = t.path([[9.5, 19], [8.4, 19]], 2.0)
    north = t.path([[14.6, 11.2], [13.6, 7.6], [11.6, 6.8]], 1.6)
    mosque = t.path([[31.2, 11.8], [31.4, 9.9]], 2.0)
    south = t.path([[26.75, 27.23], [28.0, 29.6]], 1.6)
    west = t.path([[11.04, 23.75], [8.6, 26.4], [8.6, 30.2]], 1.6)
    north2 = t.path([[11.6, 6.8], [11.5, 2.0], [11.5, -5.0]], 1.6)
    tea2 = t.path([[-5.0, 23.6], [1.4, 23.6]], 1.6)
    streets = [loop, east, north, south, west, north2, tea2]
    t.put("watermill", 25.6, -8.6, "SW")                               # on the stream, where the back street bridges it
    streets += t.quarter(["konak", "cottage_stone", "serender", "yayla_hut", "cottage_log", "yayla_house_b", "cottage_stone",
                          "yayla_hut", "serender", "konak", "cottage_log"],
                         ["yayla_hut", "cottage_stone", "serender", "cottage_log", "yayla_house_b", "yayla_hut", "cottage_stone",
                          "serender"])

    # 2. buildings: stone-and-timber houses facing the lake, granaries on posts, a mosque, a tea house
    for model, x, y, facing in [
            ("village_mosque", 31.4, 6.2, "SW"), ("yayla_house_a", 6.8, 4.3, "SE"), ("yayla_house_b", 15.4, 3.4, "SW"),
            ("yayla_hut", 25.6, 6.4, "SW"), ("serender", 37.0, 9.6, "SW"), ("yayla_hut", 37.0, 3.4, "SW"),
            ("tea_house", 4.9, 19.0, "SE"), ("yayla_house_b", 5.0, 26.6, "SE"), ("serender", 4.4, 32.6, "SE")]:
        t.put(model, x, y, facing)
    for model, x, y, facing in [("yayla_house_b", 24.6, 32.9, "SW"), ("yayla_house_a", 35.6, 30.4, "SW"), ("serender", 29.5, 32.4, "SW"),
                                ("yayla_hut", 2.9, 6.9, "SE")]:
        t.put(model, x, y, facing)

    # 3. the mosque square, the tea garden, the hives and the water
    t.put("christmas_tree_small", 33.4, 11.6, on=SQUARE)
    for model, x, y, facing in [("cesme", 34.4, 9.9, "SW"), ("market_stall", 28.6, 12.2, "SE"), ("stall_green", 32.6, 14.2, "SW"),
                                ("brazier", 30.2, 13.2, "SE"), ("bench", 29.2, 9.9, "SW"), ("gift_pile", 34.0, 12.6, "SE")]:
        t.put(model, x, y, facing, on=STREET)
    for x, y in [(8.9, 16.6), (8.4, 22.4), (2.6, 23.6), (6.2, 23.4)]:      # tables outside the tea house
        t.put("table_set", x, y)
    t.put("brazier", 7.6, 14.9)
    for model, x, y, facing in [("beehives", 3.2, 15.4, "SW"), ("beehives", 36.4, 26.6, "SW"), ("beehives", 17.6, 29.9, "SW"),
                                ("haystack", 8.6, 31.4, "SE"), ("haystack", 38.0, 13.4, "SE"), ("haystack", 22.6, 5.0, "SE"),
                                ("haystack", 2.4, 29.6, "SE"), ("well", 17.2, 8.6, "SE"), ("cesme", 22.6, 29.6, "SW"),
                                ("log_pile", 28.9, 5.2, "SE"), ("signpost", 33.4, 20.9, "SE"), ("snowman", 33.6, 22.6, "SE"),
                                ("snowman", 10.6, 9.6, "SE"), ("sled", 30.6, 26.0, "SW"), ("log_pile", 22.2, 35.0, "SW"),
                                ("igloo", 13.4, 7.9, "SE"), ("haystack", 31.6, 28.2, "SE")]:
        t.put(model, x, y, facing)
    for rect, gaps in [((1.0, 9.2, 8.4, 14.8), ""), ((34.8, 14.8, 39.4, 17.8), "s"), ((33.8, 20.2, 39.4, 26.0), "n"),
                       ((14.4, 30.4, 21.6, 35.6), ""), ((22.4, 0.8, 28.6, 3.8), "")]:
        t.yard(rect, "stone_wall", open_sides=gaps)
    for model, x, y, facing in [("rowboat", 14.3, 21.6, "SE"), ("rowboat", 26.0, 16.4, "SW"), ("rowboat", 22.9, 24.0, "SE"),
                                ("rowboat", 14.6, 19.2, "SW")]:
        t.put(model, x, y, facing, on=ON_WATER, afloat=True)
    for model, x, y in [("lantern", 21.7, 22.2), ("crates", 20.4, 23.6), ("lantern", 13.0, 17.4)]:
        t.put(model, x, y, on=ON_DOCK)

    # 4. lamps and lights
    for street in streets:
        t.lamps(street, 6.5 if street is loop else 5.5, "street_lamp" if street in (loop, east) else "lantern")
    t.put("light_arch", 35.6, 19, "SE", on=STREET)
    t.put("light_arch", 21, 27.4, "SW", on=STREET)
    t.put("garland_poles", 31.3, 10.9, "SW", on=STREET)

    # 5. clutter and things along the paths
    t.clutter(["log_pile", "haystack", "barrels", "bush_snowy", "sled", "crates", "snowman", "snow_pile"])
    t.sprinkle(["bench", "lantern", "bush_snowy", "snowman", "rock_snowy", "sled", "bench", "snow_pile"], 24)

    # 6. the forest: thick spruce all round a highland meadow
    t.infill(["cottage_stone", "cottage_log"], 3, clear=[(21, 19, 13), (31.2, 11.8, 6)])
    t.spec["keep_clear"] = [[21, 19, 10.4], [31.2, 11.8, 4.2]]
    t.forest(96, 44, 84)

    # 7. people
    t.people(("farmer", 23.6, 28.4, 36), ("explorer", 21.0, 24.6, 20), ("lamb", 7.0, 23.9, 30), ("piglet", 30.5, 27.3, 36),
             ("granny", 27.2, 9.6, 30), ("doctor", 33.6, 16.2, 30), ("viking", 12.6, 13.6, 36), ("chef", 8.6, 19.0, 20),
             ("student_girl", 31.2, 11.4, 24), ("knight", 36.6, 19.0, 30), ("shiba_dog", 15.4, 27.4, 40), ("ninja", 9.6, 6.6, 24),
             ("princess", 27.6, 29.2, 24), ("student_boy", 14.4, 17.7, 16), ("calico_cat", 26.8, 27.2, 30),
             ("astronaut", 4.0, -5.0, 40), ("mage_girl", 32.0, -5.0, 40), ("pirate", -5.0, 8.0, 40), ("bunny", -5.0, 30.0, 40))
    return t


TOWNS = {"alpine": alpine, "nordic": nordic, "oldtown": oldtown, "yayla": yayla}


def main(argv: list[str] | None = None) -> int:
    names = (argv if argv is not None else sys.argv[1:]) or list(TOWNS)
    kit = bt.load_kit(HERE / "kit.json", HERE / "kit")
    for name in names:
        if name not in TOWNS:
            raise SystemExit(f"Unknown town {name!r}. Available: {sorted(TOWNS)}")
        TOWNS[name](kit).save(HERE)
    return 0


if __name__ == "__main__":
    sys.exit(main())
