"""Model winter-town buildings and props in code and export them as GLB.

Runs inside Blender:

    blender -b -P scripts/make_building.py -- --out models_town            # every preset that has no GLB yet
    blender -b -P scripts/make_building.py -- --out models_town --only lighthouse,cafe --force

Each preset is built step by step from parts, in metres, standing on z = 0 and facing -Y.
The parts carry the detail that makes a small sprite read as drawn rather than rendered:
walls with boards, logs, bricks or worn plaster; roofs with courses of shingles under a
ragged blanket of snow, lumps on top and icicles at the eaves; windows with glazing bars,
sills and shutters; doors with frames, steps, wreaths and a lantern.

Next to every <id>.glb it writes <id>.json with the real height, which build_town.py
uses for the scale. A generated or hand-made model with the same file name replaces one
cleanly. Everything here comes from code: the output is CC0.

Presets live in three files: the first buildings below, small pieces in town_parts.py,
more houses in town_houses.py.
"""
import argparse
import json
import math
import os
import random
import sys
import zlib

import bmesh
import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from town_parts import (BRICK, CREAM, DARK_GREEN, DARK_STONE, DARK_WOOD, GLOW, GOLD, GREEN, ICE, IRON,  # noqa: E402
                        LIGHT_TAN, LIGHTS, PROP_PRESETS, RED, SLATE, SNOW, SNOW_SHADE, STONE, TAN, WHITE, WOOD,
                        rail, stilts, tone)

SIDES = ("front", "back", "left", "right")       # -y, +y, -x, +x
_OUT = {"front": (0, -1), "back": (0, 1), "left": (-1, 0), "right": (1, 0)}


class Builder:
    """Collects parts into one mesh; colours become materials."""

    def __init__(self, name):
        self.name = name
        self.bm = bmesh.new()
        self.colors = []
        self.fixed = set()                       # faces whose winding was set by hand
        self.rng = random.Random(zlib.crc32(name.encode("utf-8")))
        self.shutters = None                     # colour of window shutters; None for none

    def _paint(self, faces, color):
        color = tuple(round(c, 4) for c in color)
        if color not in self.colors:
            self.colors.append(color)
        index = self.colors.index(color)
        for face in faces:
            face.material_index = index

    def _faces(self, verts):
        return list({f for v in verts for f in v.link_faces})

    # ---- primitives

    def box(self, centre, size, color):
        matrix = Matrix.Translation(Vector(centre)) @ Matrix.Diagonal((*size, 1.0))
        made = bmesh.ops.create_cube(self.bm, size=1.0, matrix=matrix)
        self._paint(self._faces(made["verts"]), color)

    def cyl(self, x, y, z, r1, r2, h, color, segments=14):
        matrix = Matrix.Translation((x, y, z + h / 2.0))
        made = bmesh.ops.create_cone(self.bm, cap_ends=True, segments=segments, radius1=r1, radius2=max(r2, 0.001),
                                     depth=h, matrix=matrix)
        self._paint(self._faces(made["verts"]), color)

    def ball(self, centre, r, color, scale=(1, 1, 1)):
        matrix = Matrix.Translation(Vector(centre)) @ Matrix.Diagonal((*scale, 1.0))
        made = bmesh.ops.create_uvsphere(self.bm, u_segments=12, v_segments=8, radius=r, matrix=matrix)
        self._paint(self._faces(made["verts"]), color)

    def rod(self, start, end, r, color, segments=8, r2=None):
        """A cylinder between two points: rails, branches, legs, masts."""
        a, c = Vector(start), Vector(end)
        d = c - a
        matrix = Matrix.Translation((a + c) / 2.0) @ d.to_track_quat("Z", "Y").to_matrix().to_4x4()
        made = bmesh.ops.create_cone(self.bm, cap_ends=True, segments=segments, radius1=r,
                                     radius2=max(r if r2 is None else r2, 0.001), depth=d.length, matrix=matrix)
        self._paint(self._faces(made["verts"]), color)

    def dome(self, x, y, z, r, h, color, segments=12, rings=4):
        """Half an ellipsoid standing on z: snow heaps, igloos, haystacks."""
        for i in range(rings):
            a0, a1 = math.pi / 2 * i / rings, math.pi / 2 * (i + 1) / rings
            self.cyl(x, y, z + h * math.sin(a0), r * math.cos(a0), r * math.cos(a1),
                     h * (math.sin(a1) - math.sin(a0)), color, segments)

    def quad(self, points, color, out):
        """One flat face that looks towards `out` (a sheet has no inside, so its facing is given)."""
        face = self.bm.faces.new([self.bm.verts.new(p) for p in points])
        face.normal_update()
        if face.normal.dot(Vector(out)) < 0:
            face.normal_flip()
        self.fixed.add(face)
        self._paint([face], color)

    def prism(self, cx, cy, z, sx, sy, h, color, ridge="x"):
        """A triangular prism with its ridge along x or y."""
        hx, hy = sx / 2.0, sy / 2.0
        if ridge == "x":
            pts = [(-hx, -hy, 0), (hx, -hy, 0), (hx, hy, 0), (-hx, hy, 0), (-hx, 0, h), (hx, 0, h)]
            faces = [(0, 1, 5, 4), (2, 3, 4, 5), (1, 2, 5), (3, 0, 4), (3, 2, 1, 0)]
        else:
            pts = [(-hx, -hy, 0), (hx, -hy, 0), (hx, hy, 0), (-hx, hy, 0), (0, -hy, h), (0, hy, h)]
            faces = [(1, 2, 5, 4), (3, 0, 4, 5), (0, 1, 4), (2, 3, 5), (3, 2, 1, 0)]
        verts = [self.bm.verts.new((cx + x, cy + y, z + zz)) for x, y, zz in pts]
        self._paint([self.bm.faces.new([verts[i] for i in face]) for face in faces], color)

    def pyramid(self, cx, cy, z, sx, sy, h, color, top=0.0):
        """A pyramid, or a frustum when `top` (the size of its top against its base) is above zero."""
        hx, hy, t = sx / 2.0, sy / 2.0, max(top, 0.02)
        base = [(-hx, -hy), (hx, -hy), (hx, hy), (-hx, hy)]
        low = [self.bm.verts.new((cx + x, cy + y, z)) for x, y in base]
        high = [self.bm.verts.new((cx + x * t, cy + y * t, z + h)) for x, y in base]
        faces = [self.bm.faces.new([low[i], low[(i + 1) % 4], high[(i + 1) % 4], high[i]]) for i in range(4)]
        faces += [self.bm.faces.new(high), self.bm.faces.new(low[::-1])]
        self._paint(faces, color)

    def hull(self, length, beam, height, color, z=0.0):
        """A boat hull with a pointed bow towards +x, wider at the deck than at the keel."""
        def ring(scale, zz):
            hl, hb = length / 2.0 * scale, beam / 2.0 * scale
            pts = [(-hl, -hb), (hl * 0.45, -hb), (hl, 0.0), (hl * 0.45, hb), (-hl, hb)]
            return [self.bm.verts.new((px, py, zz)) for px, py in pts]
        low, high = ring(0.78, z), ring(1.0, z + height)
        faces = [self.bm.faces.new([low[i], low[(i + 1) % 5], high[(i + 1) % 5], high[i]]) for i in range(5)]
        faces += [self.bm.faces.new(high), self.bm.faces.new(low[::-1])]
        self._paint(faces, color)

    def snowcap(self, x, y, z, sx, sy, thick=0.09):
        self.box((x, y, z + thick / 2.0), (sx, sy, thick), SNOW)

    # ---- walls

    def decal(self, cx, cy, sx, sy, side, u, z, w, h, color, proud=0.025):
        """A thin slab lying on one side of a box of footprint sx x sy: u metres along that side, z up."""
        nx, ny = _OUT[side]
        if ny:
            self.box((cx + u, cy + ny * (sy / 2.0 + proud / 2.0), z), (w, proud, h), color)
        else:
            self.box((cx + nx * (sx / 2.0 + proud / 2.0), cy + u, z), (proud, w, h), color)

    def wall(self, centre, size, color, style="plaster"):
        """One storey of wall with surface detail on all four sides.
        Styles: plaster (worn, brick showing), plank_h, plank_v, log, brick, stone."""
        cx, cy, cz = centre
        sx, sy, sz = size
        z0 = cz - sz / 2.0
        dark, light = tone(color, 0.8), tone(color, 1.13)
        if style == "log":                                   # round logs with crossed ends at the corners
            self.box(centre, size, tone(color, 0.62))
            count = max(int(round(sz / 0.32)), 2)
            for i in range(count):
                zc, th = z0 + (i + 0.5) * sz / count, sz / count * 0.8
                self.box((cx, cy, zc), (sx + 0.07, sy + 0.07, th), color if i % 2 else light)
                if i % 2:
                    for s in (-1, 1):
                        self.box((cx, cy + s * sy / 2.0, zc), (sx + 0.36, 0.18, th), dark)
                else:
                    for s in (-1, 1):
                        self.box((cx + s * sx / 2.0, cy, zc), (0.18, sy + 0.36, th), dark)
            return
        self.box(centre, size, color)
        if style == "plank_h":                               # clapboard: a shadow line under every board
            count = max(int(sz / 0.3), 2)
            for i in range(1, count):
                self.box((cx, cy, z0 + i * sz / count), (sx + 0.035, sy + 0.035, 0.035), dark)
        elif style == "plank_v":                             # upright boards
            for span, along_x in ((sx, True), (sy, False)):
                count = max(int(span / 0.36), 2)
                for i in range(1, count):
                    at = -span / 2.0 + i * span / count
                    self.box((cx + at, cy, cz) if along_x else (cx, cy + at, cz),
                             (0.035, sy + 0.035, sz) if along_x else (sx + 0.035, 0.035, sz), dark)
        elif style in ("brick", "stone"):
            bw, bh, fill = (0.5, 0.24, 0.34) if style == "brick" else (0.66, 0.36, 0.5)
            for side in SIDES:
                span = sx if side in ("front", "back") else sy
                for row in range(max(int(sz / bh), 1)):
                    u = -span / 2.0 + (bw / 2.0 if row % 2 else 0.0)
                    while u < span / 2.0 - 0.14:
                        w = min(bw * 0.9, span / 2.0 - u - 0.03)
                        if self.rng.random() < fill and w > 0.16:
                            self.decal(cx, cy, sx, sy, side, u + w / 2.0, z0 + (row + 0.5) * bh, w, bh * 0.8,
                                       dark if self.rng.random() < 0.62 else light)
                        u += bw
        else:                                                # plaster: a darker foot and patches of bare brick
            self.box((cx, cy, z0 + 0.13), (sx + 0.035, sy + 0.035, 0.26), dark)
            for side in SIDES:
                span = sx if side in ("front", "back") else sy
                for _ in range(2):
                    u0 = self.rng.uniform(-span / 2.0 + 0.3, max(span / 2.0 - 0.9, -span / 2.0 + 0.31))
                    zc = z0 + self.rng.uniform(0.5, max(sz - 0.4, 0.6))
                    for k in range(self.rng.randint(2, 4)):
                        self.decal(cx, cy, sx, sy, side, u0 + (k % 2) * 0.3 + 0.15, zc + (k // 2) * 0.17, 0.27, 0.13,
                                   BRICK if k % 3 else tone(BRICK, 0.82))

    def corners(self, cx, cy, sx, sy, z, h, color, size=0.14):
        """Corner boards (or quoins) from z up."""
        for x in (-1, 1):
            for y in (-1, 1):
                self.box((cx + x * sx / 2.0, cy + y * sy / 2.0, z + h / 2.0), (size, size, h), color)

    def frame(self, cx, cy, sx, sy, z, h, posts_x=3, posts_y=3, color=DARK_WOOD, braces=True):
        """Half-timbering: posts, beams and a few slanted braces standing a little proud of the walls."""
        for sign in (-1, 1):
            for i in range(posts_x + 1):
                x = cx - sx / 2.0 + sx * i / posts_x
                self.box((x, cy + sign * sy / 2.0, z + h / 2.0), (0.13, 0.08, h), color)
            for i in range(posts_y + 1):
                y = cy - sy / 2.0 + sy * i / posts_y
                self.box((cx + sign * sx / 2.0, y, z + h / 2.0), (0.08, 0.13, h), color)
            for zz in (z + 0.06, z + h - 0.06):
                self.box((cx, cy + sign * sy / 2.0, zz), (sx + 0.1, 0.08, 0.13), color)
                self.box((cx + sign * sx / 2.0, cy, zz), (0.08, sy + 0.1, 0.13), color)
            if braces:
                for end in (-1, 1):                          # a brace in each end bay
                    x0, x1 = cx + end * sx / 2.0, cx + end * (sx / 2.0 - sx / posts_x)
                    y_face = cy + sign * (sy / 2.0 + 0.03)
                    self.rod((x0, y_face, z + h - 0.1), (x1, y_face, z + 0.1), 0.05, color, 4)
                    y0, y1 = cy + end * sy / 2.0, cy + end * (sy / 2.0 - sy / posts_y)
                    x_face = cx + sign * (sx / 2.0 + 0.03)
                    self.rod((x_face, y0, z + h - 0.1), (x_face, y1, z + 0.1), 0.05, color, 4)

    # ---- roofs

    def _dress_eave(self, points, down=0.5):
        """Icicles hanging from a line of eave points."""
        for x, y, z in points:
            if self.rng.random() < 0.6:
                length = self.rng.uniform(0.16, down)
                self.cyl(x, y, z - length, 0.012, 0.05, length, ICE, 5)

    def gable(self, cx, cy, z, sx, sy, h, color, ridge="x", overhang=0.35, snow=True, trim=None, icicles=True):
        """A pitched roof: courses of shingles, a ragged blanket of snow with lumps on it,
        barge boards on the gable ends and icicles along the eaves."""
        fx, fy = sx + 2 * overhang, sy + 2 * overhang
        self.prism(cx, cy, z, fx, fy, h, color, ridge)
        run, half = (fy / 2.0, fx / 2.0) if ridge == "x" else (fx / 2.0, fy / 2.0)
        norm = math.hypot(h, run)

        def at(side, u, t, lift=0.0):
            across = side * (run * (1.0 - t) + lift * h / norm)
            up = z + h * t + lift * run / norm
            return (cx + u, cy + across, up) if ridge == "x" else (cx + across, cy + u, up)

        def axis(v):                                         # a vector along the ridge
            return (v, 0, 0) if ridge == "x" else (0, v, 0)

        rows = max(int(norm / 0.36), 3)
        dark, light = tone(color, 0.74), tone(color, 1.2)
        board = trim or tone(color, 0.6)
        for side in (-1, 1):
            out = Vector(at(side, 0, 0.5, 1.0)) - Vector(at(side, 0, 0.5, 0.0))
            down = Vector(at(side, 0, 0.0)) - Vector(at(side, 0, 1.0))
            for i in range(rows):                            # shingles: a shadow line under each course
                t0, t1 = i / rows, (i + 1) / rows
                if i % 2:
                    self.quad([at(side, -half, t0, 0.015), at(side, half, t0, 0.015), at(side, half, t1, 0.015),
                               at(side, -half, t1, 0.015)], light, out)
                self.quad([at(side, -half, t0, 0.025), at(side, half, t0, 0.025), at(side, half, t0 + 0.22 / rows, 0.025),
                           at(side, -half, t0 + 0.22 / rows, 0.025)], dark, out)
            for end in (-1, 1):                              # barge boards
                u = end * (half + 0.012)
                a, b = at(side, u, 0.0), at(side, u, 1.0)
                self.quad([a, b, (b[0], b[1], b[2] - 0.2), (a[0], a[1], a[2] - 0.2)], board, axis(end))
            if snow:
                count = max(int(2 * half / 0.6), 2)
                thick = 0.15
                for j in range(count):                       # the blanket ends higher here, lower there
                    u0, u1 = -half + 2 * half * j / count, -half + 2 * half * (j + 1) / count
                    edge = self.rng.uniform(0.16, 0.4)
                    self.quad([at(side, u0, edge, thick), at(side, u1, edge, thick), at(side, u1, 1.0, thick),
                               at(side, u0, 1.0, thick)], SNOW, out)
                    self.quad([at(side, u0, edge, thick), at(side, u1, edge, thick), at(side, u1, edge, 0.0),
                               at(side, u0, edge, 0.0)], SNOW_SHADE, down)
                    for u, end in ((u0, -1), (u1, 1)):
                        self.quad([at(side, u, edge, 0.0), at(side, u, edge, thick), at(side, u, 1.0, thick), at(side, u, 1.0, 0.0)],
                                  SNOW if abs(u) > half - 0.01 else SNOW_SHADE, axis(end))
                for _ in range(max(int(half * 1.3), 2)):     # lumps
                    p = at(side, self.rng.uniform(-half * 0.85, half * 0.85), self.rng.uniform(0.45, 0.9), thick)
                    self.ball(p, self.rng.uniform(0.22, 0.4), SNOW, (1.25, 1.25, 0.42))
            if icicles:
                steps = max(int(2 * half / 0.42), 2)
                self._dress_eave([at(side, -half + 2 * half * (k + 0.5) / steps, 0.0) for k in range(steps)])
        if snow:                                             # a rounded ridge of snow
            a, b = at(1, -half, 1.0, 0.1), at(1, half, 1.0, 0.1)
            start = (a[0], cy, a[2]) if ridge == "x" else (cx, a[1], a[2])
            end = (b[0], cy, b[2]) if ridge == "x" else (cx, b[1], b[2])
            self.rod(start, end, 0.2, SNOW, 8)

    def hip(self, cx, cy, z, sx, sy, h, color, top=0.0, overhang=0.4, snow=True, icicles=True):
        """A hipped roof: three courses of shingles at the eaves, then snow up to the top."""
        fx, fy, t = sx + 2 * overhang, sy + 2 * overhang, max(top, 0.02)

        def size(a):                                         # footprint at a part `a` of the height
            k = 1.0 - a * (1.0 - t)
            return fx * k, fy * k

        if not snow:
            self.pyramid(cx, cy, z, fx, fy, h, color, t)
            return
        line = 0.36
        for i in range(3):
            a0, a1 = i * line / 3.0, (i + 1) * line / 3.0
            w0, w1 = size(a0), size(a1)
            self.pyramid(cx, cy, z + h * a0, w0[0], w0[1], h * (a1 - a0), tone(color, (1.0, 1.2, 0.86)[i]), w1[0] / w0[0])
        w0, w1 = size(line), size(1.0)
        self.pyramid(cx, cy, z + h * line, w0[0] + 0.16, w0[1] + 0.16, h * (1.0 - line) + 0.08, SNOW,
                     (w1[0] + 0.12) / (w0[0] + 0.16))
        for _ in range(4):
            a = self.rng.uniform(0.5, 0.85)
            w = size(a)
            dx, dy = self.rng.choice([(1, 0), (-1, 0), (0, 1), (0, -1)])
            self.ball((cx + dx * w[0] / 2.0 * 0.9, cy + dy * w[1] / 2.0 * 0.9, z + h * a + 0.1),
                      self.rng.uniform(0.24, 0.4), SNOW, (1.2, 1.2, 0.45))
        if icicles:
            pts = []
            nx, ny = max(int(fx / 0.45), 2), max(int(fy / 0.45), 2)
            for k in range(nx):
                x = cx - fx / 2.0 + fx * (k + 0.5) / nx
                pts += [(x, cy - fy / 2.0, z), (x, cy + fy / 2.0, z)]
            for k in range(ny):
                y = cy - fy / 2.0 + fy * (k + 0.5) / ny
                pts += [(cx - fx / 2.0, y, z), (cx + fx / 2.0, y, z)]
            self._dress_eave(pts)

    def chimney(self, x, y, z, h=1.0, color=BRICK):
        self.box((x, y, z + h / 2.0), (0.52, 0.52, h), color)
        for i in range(max(int(h / 0.26), 1)):               # mortar lines
            self.box((x, y, z + (i + 0.5) * 0.26), (0.545, 0.545, 0.03), tone(color, 0.72))
        self.box((x, y, z + h + 0.05), (0.68, 0.68, 0.1), DARK_STONE)
        self.box((x, y, z + h + 0.17), (0.6, 0.6, 0.14), SNOW)
        self.box((x, y, z + h + 0.19), (0.26, 0.26, 0.16), tone(color, 0.45))

    # ---- openings

    def window(self, x, y, z, w, h, facing, frame=DARK_WOOD, shutters="auto", sill=True):
        """A lit window on a wall facing front (-y), back, left or right: frame, pane, glazing bars,
        a lintel, a sill with snow on it, and shutters when the builder (or the call) names a colour."""
        nx, ny = _OUT[facing]

        def slab(off, width, height, color, du=0.0, dz=0.0, thick=0.03):
            centre = (x + nx * off + (du if ny else 0.0), y + ny * off + (0.0 if ny else du), z + dz)
            self.box(centre, (width, thick, height) if ny else (thick, width, height), color)

        slab(0.02, w + 0.16, h + 0.16, frame)
        slab(0.04, w, h, GLOW, thick=0.05)
        slab(0.07, 0.05, h, frame)
        slab(0.07, w, 0.05, frame, dz=h * 0.14)
        slab(0.03, w + 0.28, 0.1, tone(frame, 0.78), dz=h / 2.0 + 0.13)
        if sill:
            slab(0.09, w + 0.3, 0.08, tone(frame, 0.85), dz=-(h / 2.0 + 0.12), thick=0.18)
            slab(0.1, w + 0.24, 0.06, SNOW, dz=-(h / 2.0 + 0.05), thick=0.17)
        color = self.shutters if shutters == "auto" else shutters
        if color:
            for s in (-1, 1):
                du = s * (w / 2.0 + w * 0.22 + 0.07)
                slab(0.035, w * 0.44, h + 0.08, color, du=du, thick=0.05)
                for k in (-0.25, 0.0, 0.25):
                    slab(0.065, w * 0.34, 0.035, tone(color, 0.7), du=du, dz=k * h, thick=0.02)

    def windows(self, cx, cy, sx, sy, z, count_x=2, count_y=2, w=0.5, h=0.6, frame=DARK_WOOD, sides=SIDES, shutters="auto"):
        for i in range(count_x):
            x = cx + (i + 0.5) / count_x * sx - sx / 2.0
            if "front" in sides:
                self.window(x, cy - sy / 2.0, z, w, h, "front", frame, shutters)
            if "back" in sides:
                self.window(x, cy + sy / 2.0, z, w, h, "back", frame, shutters)
        for i in range(count_y):
            y = cy + (i + 0.5) / count_y * sy - sy / 2.0
            if "left" in sides:
                self.window(cx - sx / 2.0, y, z, w, h, "left", frame, shutters)
            if "right" in sides:
                self.window(cx + sx / 2.0, y, z, w, h, "right", frame, shutters)

    def flower_box(self, x, y, z, w, facing="front"):
        """A window box of pine sprigs and berries under a sill."""
        nx, ny = _OUT[facing]
        px, py = x + nx * 0.2, y + ny * 0.2
        self.box((px, py, z), (w, 0.2, 0.16) if ny else (0.2, w, 0.16), tone(WOOD, 0.8))
        count = max(int(w / 0.2), 2)
        for k in range(count):
            d = -w / 2.0 + w * (k + 0.5) / count
            self.ball((px + (d if ny else 0), py + (0 if ny else d), z + 0.12), 0.11, GREEN if k % 2 else DARK_GREEN)
            if k % 2 == 0:
                self.ball((px + (d if ny else 0) + nx * 0.08, py + (0 if ny else d) + ny * 0.08, z + 0.14), 0.045, RED)

    def door(self, x, y, z, w=0.7, h=1.25, color=DARK_WOOD, wreath=True, lantern=True, frame=None):
        """A front door (facing -y): frame, two panels, a knob, a snowy step, a wreath and a lantern."""
        frame = frame or tone(color, 0.6)
        self.box((x, y - 0.02, z + h / 2.0 + 0.03), (w + 0.2, 0.05, h + 0.14), frame)
        self.box((x, y - 0.045, z + h / 2.0), (w, 0.06, h), color)
        for dz in (0.3, 0.72):
            self.box((x, y - 0.08, z + h * dz), (w * 0.66, 0.02, h * 0.28), tone(color, 0.78))
        self.ball((x + w * 0.32, y - 0.1, z + h * 0.48), 0.045, GOLD)
        self.box((x, y - 0.26, z + 0.06), (w + 0.36, 0.5, 0.12), STONE)
        self.box((x, y - 0.44, z + 0.14), (w + 0.3, 0.14, 0.05), SNOW)
        if wreath:
            for k in range(8):
                a = math.tau * k / 8
                self.ball((x + 0.15 * math.cos(a), y - 0.1, z + h * 0.74 + 0.15 * math.sin(a)), 0.065, GREEN if k % 2 else DARK_GREEN)
            self.ball((x, y - 0.13, z + h * 0.74 - 0.15), 0.06, RED)
        if lantern:
            lx = x + w / 2.0 + 0.3
            self.box((lx, y - 0.1, z + h * 0.9), (0.05, 0.2, 0.05), IRON)
            self.box((lx, y - 0.2, z + h * 0.78), (0.16, 0.16, 0.2), GLOW)
            self.box((lx, y - 0.2, z + h * 0.78 + 0.12), (0.2, 0.2, 0.05), IRON)

    def awning(self, x, y, z, w, depth=0.9, colors=((0.86, 0.22, 0.22), WHITE)):
        """A striped shop awning sloping out from a front wall, snow on top, a scalloped edge below."""
        stripes = max(int(w / 0.36), 2)
        for i in range(stripes):
            sx = w / stripes
            cx = x - w / 2.0 + sx * (i + 0.5)
            self.quad([(cx - sx / 2, y, z + 0.22), (cx + sx / 2, y, z + 0.22), (cx + sx / 2, y - depth, z - 0.12),
                       (cx - sx / 2, y - depth, z - 0.12)], colors[i % 2], (0, -0.35, 1))
            self.box((cx, y - depth, z - 0.2), (sx * 0.9, 0.03, 0.16), colors[i % 2])
        self.quad([(x - w / 2, y, z + 0.27), (x + w / 2, y, z + 0.27), (x + w / 2, y - depth * 0.55, z + 0.08),
                   (x - w / 2, y - depth * 0.55, z + 0.08)], SNOW, (0, -0.35, 1))
        for s in (-1, 1):
            self.rod((x + s * w / 2.0, y, z - 0.25), (x + s * w / 2.0, y - depth, z - 0.12), 0.025, IRON, 4)

    def sign(self, x, y, z, color=TAN, w=0.9, mark=GOLD):
        """A shop sign hanging from a bracket on a front wall."""
        self.rod((x, y, z + 0.34), (x, y - 0.7, z + 0.34), 0.03, IRON, 4)
        self.box((x, y - 0.42, z), (0.06, w * 0.62, 0.5), color)
        self.box((x, y - 0.42, z), (0.09, w * 0.3, 0.22), mark)
        self.box((x, y - 0.42, z + 0.28), (0.1, w * 0.62, 0.06), SNOW)

    def string_lights(self, x0, x1, y, z, count=9):
        prev = None
        for i in range(count):
            x = x0 + (x1 - x0) * i / (count - 1)
            zz = z - 0.16 * math.sin(math.pi * i / (count - 1))
            if prev:
                self.rod(prev, (x, y, zz + 0.07), 0.015, IRON, 3)
            prev = (x, y, zz + 0.07)
            self.ball((x, y, zz), 0.085, LIGHTS[i % len(LIGHTS)])

    def garland(self, x0, x1, y, z, bows=3):
        """A rope of greenery with red bows along a front wall or eave."""
        count = max(int(abs(x1 - x0) / 0.2), 4)
        for i in range(count + 1):
            t = i / count
            self.ball((x0 + (x1 - x0) * t, y, z - 0.1 * math.sin(math.pi * t * bows) ** 2), 0.1, GREEN if i % 2 else DARK_GREEN)
        for k in range(bows + 1):
            x = x0 + (x1 - x0) * k / bows
            self.box((x, y - 0.06, z + 0.02), (0.26, 0.06, 0.16), RED)
            self.ball((x, y - 0.1, z + 0.02), 0.06, GOLD)

    def finish(self, out_dir):
        bmesh.ops.recalc_face_normals(self.bm, faces=[f for f in self.bm.faces if f not in self.fixed])
        mesh = bpy.data.meshes.new(self.name)
        for color in self.colors:
            mat = bpy.data.materials.new("%s_%02x%02x%02x" % ((self.name,) + tuple(int(c * 255) for c in color)))
            try:
                mat.use_nodes = True
            except Exception:
                pass
            bsdf = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
            if bsdf is not None:
                bsdf.inputs["Base Color"].default_value = (*(c ** 2.2 for c in color), 1.0)   # sRGB -> linear
                bsdf.inputs["Roughness"].default_value = 1.0
            mesh.materials.append(mat)
        self.bm.to_mesh(mesh)
        height = max(v.co.z for v in self.bm.verts)
        self.bm.free()
        obj = bpy.data.objects.new(self.name, mesh)
        bpy.context.scene.collection.objects.link(obj)
        bpy.ops.object.select_all(action="DESELECT")
        obj.select_set(True)
        path = os.path.join(out_dir, self.name + ".glb")
        bpy.ops.export_scene.gltf(filepath=path, export_format="GLB", use_selection=True, export_animations=False)
        with open(os.path.join(out_dir, self.name + ".json"), "w", encoding="utf-8") as fh:
            json.dump({"height_m": round(height, 3), "front": 0.0, "source": "make_building.py"}, fh)
        bpy.data.objects.remove(obj, do_unlink=True)
        return height


# ------------------------------------------------------------------ Nordic harbour

def rorbu_red(b):
    red = (0.72, 0.16, 0.14)
    stilts(b, (-1.9, 0, 1.9), (-1.6, 0, 1.6))
    b.box((0, 0, 1.06), (4.6, 4.0, 0.14), WOOD)                # deck
    for i in range(9):
        b.box((-2.1 + i * 0.52, 0, 1.135), (0.03, 4.0, 0.02), DARK_WOOD)
    b.wall((0, 0.3, 2.13), (3.7, 3.0, 2.0), red, "plank_v")
    b.corners(0, 0.3, 3.7, 3.0, 1.13, 2.0, WHITE, 0.14)
    b.box((0, 0.3, 3.1), (3.76, 3.06, 0.1), WHITE)
    b.gable(0, 0.3, 3.13, 3.7, 3.0, 1.3, SLATE, "x", trim=WHITE)
    b.windows(0, 0.3, 3.7, 3.0, 2.3, 2, 1, 0.55, 0.65, WHITE, sides=("back", "left", "right"))
    b.window(-1.05, -1.2, 2.3, 0.55, 0.65, "front", WHITE)
    b.door(0.75, -1.2, 1.13, 0.7, 1.3, WHITE, frame=tone(red, 0.6))
    for x in (-0.35, 0.35):                                    # ladder down to the water
        b.box((x - 1.6, -2.02, 0.55), (0.08, 0.08, 1.1), WOOD)
    for i in range(5):
        b.box((-1.6, -2.02, 0.15 + i * 0.22), (0.7, 0.06, 0.06), WOOD)
    rail(b, -2.25, 2.25, -1.92, 1.13)
    for i in range(6):                                         # fish drying under the eave
        b.box((-1.5 + i * 0.22, -1.27, 2.92), (0.07, 0.04, 0.32), (0.84, 0.76, 0.58))
    b.cyl(1.75, -1.6, 1.13, 0.24, 0.24, 0.6, WOOD, 10)
    b.cyl(1.75, -1.6, 1.73, 0.25, 0.25, 0.06, SNOW, 10)
    b.ball((-1.95, -1.55, 1.35), 0.2, (0.95, 0.45, 0.15))
    b.chimney(1.0, 0.9, 3.7, 0.9)
    b.string_lights(-1.8, 1.8, -1.28, 3.08)


def rorbu_yellow(b):
    yellow = (0.88, 0.68, 0.22)
    roof = (0.30, 0.30, 0.36)
    b.shutters = (0.20, 0.36, 0.52)
    b.wall((0, 0, 0.2), (4.6, 4.0, 0.4), STONE, "stone")
    b.wall((0, 0, 1.6), (4.2, 3.6, 2.4), yellow, "plank_h")
    b.corners(0, 0, 4.2, 3.6, 0.4, 2.4, WHITE)
    b.box((0, 0, 2.78), (4.26, 3.66, 0.1), WHITE)
    b.gable(0, 0, 2.8, 4.2, 3.6, 2.3, roof, "y", trim=WHITE)
    b.window(0, -1.82, 3.4, 0.55, 0.6, "front", WHITE, shutters=None)   # attic window in the gable
    b.windows(0, 0, 4.2, 3.6, 1.7, 2, 2, 0.55, 0.7, WHITE, sides=("back", "left", "right"))
    b.window(-1.3, -1.8, 1.7, 0.55, 0.7, "front", WHITE)
    b.window(1.3, -1.8, 1.7, 0.55, 0.7, "front", WHITE)
    b.flower_box(-1.3, -1.8, 1.22, 0.8)
    b.flower_box(1.3, -1.8, 1.22, 0.8)
    b.door(0, -1.8, 0.4, 0.75, 1.35, (0.20, 0.36, 0.52), lantern=False)
    for x in (-0.8, 0.8):                                      # porch
        b.box((x, -2.6, 1.15), (0.12, 0.12, 1.5), WHITE)
    b.box((0, -2.6, 1.85), (1.75, 0.1, 0.1), WHITE)
    b.gable(0, -2.3, 1.9, 1.9, 0.9, 0.5, roof, "y", overhang=0.1, icicles=False, trim=WHITE)
    b.box((0, -2.45, 0.2), (1.9, 0.9, 0.4), STONE)
    b.chimney(-1.2, 0.6, 3.5, 1.5)
    b.garland(-2.0, 2.0, -1.9, 2.72, 4)


def lighthouse(b):
    red = (0.82, 0.18, 0.16)
    bands = [(WHITE, 1.55, 1.42), (red, 1.42, 1.30), (WHITE, 1.30, 1.18), (red, 1.18, 1.06), (WHITE, 1.06, 0.95)]
    z = 0.0
    b.cyl(0, 0, 0, 1.85, 1.8, 0.3, STONE)
    for i in range(10):                                        # stones in the base
        a = math.tau * i / 10
        b.box((1.82 * math.cos(a), 1.82 * math.sin(a), 0.15), (0.36, 0.36, 0.2), DARK_STONE)
    z += 0.3
    for color, r1, r2 in bands:
        b.cyl(0, 0, z, r1, r2, 1.25, color)
        b.cyl(0, 0, z, r1 + 0.02, r1 + 0.02, 0.05, tone(color, 0.8))
        z += 1.25
    b.cyl(0, 0, z, 1.4, 1.4, 0.14, SLATE)                      # gallery
    b.cyl(0, 0, z + 0.14, 1.38, 1.38, 0.05, SNOW)
    for i in range(12):
        a, a2 = math.tau * i / 12, math.tau * (i + 1) / 12
        b.box((1.3 * math.cos(a), 1.3 * math.sin(a), z + 0.4), (0.06, 0.06, 0.52), SLATE)
        b.rod((1.3 * math.cos(a), 1.3 * math.sin(a), z + 0.64), (1.3 * math.cos(a2), 1.3 * math.sin(a2), z + 0.64), 0.03, SLATE, 4)
    b.cyl(0, 0, z + 0.14, 0.72, 0.72, 1.0, GLOW, 10)           # lantern room
    for i in range(5):
        a = math.tau * i / 5
        b.box((0.72 * math.cos(a), 0.72 * math.sin(a), z + 0.64), (0.07, 0.07, 1.0), SLATE)
    b.cyl(0, 0, z + 1.14, 0.98, 0.98, 0.08, SLATE, 10)
    b.cyl(0, 0, z + 1.2, 0.95, 0.05, 0.9, red, 10)
    b.cyl(0, 0, z + 1.28, 0.9, 0.12, 0.8, SNOW, 10)
    b.ball((0, 0, z + 2.16), 0.12, GOLD)
    b.box((0, 0, z + 2.4), (0.04, 0.04, 0.4), IRON)
    b.window(0, -1.48, 1.7, 0.45, 0.7, "front", SLATE, shutters=None)
    b.window(0, -1.24, 4.2, 0.4, 0.6, "front", SLATE, shutters=None)
    b.window(1.36, 0, 3.0, 0.4, 0.6, "right", SLATE, shutters=None)
    b.door(-0.2, -1.55, 0.3, 0.6, 1.1, red, lantern=False)
    b.wall((2.3, 0.2, 1.05), (2.6, 2.4, 1.8), WHITE, "plank_h")   # keeper's hut
    b.box((2.3, 0.2, 0.08), (3.0, 2.8, 0.16), STONE)
    b.gable(2.3, 0.2, 1.95, 2.6, 2.4, 1.0, red, "x", overhang=0.25, trim=WHITE)
    b.door(1.9, -1.0, 0.16, 0.65, 1.2, (0.20, 0.36, 0.52), wreath=False)
    b.window(3.0, -1.0, 1.2, 0.45, 0.55, "front", SLATE, shutters=(0.20, 0.36, 0.52))
    b.window(3.6, 0.2, 1.2, 0.45, 0.55, "right", SLATE, shutters=(0.20, 0.36, 0.52))
    b.chimney(2.9, 0.7, 2.3, 0.8)
    b.string_lights(1.1, 3.5, -1.08, 1.92, 7)


def boathouse(b):
    blue = (0.22, 0.42, 0.62)
    roof = (0.28, 0.24, 0.24)
    b.box((0, 0, 0.12), (5.4, 4.6, 0.24), DARK_WOOD)
    b.wall((0, 0.2, 1.44), (5.0, 3.8, 2.4), blue, "plank_v")
    b.corners(0, 0.2, 5.0, 3.8, 0.24, 2.4, WHITE)
    b.gable(0, 0.2, 2.64, 5.0, 3.8, 1.7, roof, "y", trim=WHITE)
    for x in (-0.6, 0.6):                                      # wide double doors with braces
        b.box((x, -1.73, 1.25), (1.15, 0.06, 2.0), WOOD)
        b.box((x, -1.77, 1.25), (0.08, 0.05, 2.0), DARK_WOOD)
        b.rod((x - 0.5, -1.78, 0.35), (x + 0.5, -1.78, 2.15), 0.04, DARK_WOOD, 4)
        b.box((x, -1.77, 0.4), (1.1, 0.04, 0.08), DARK_WOOD)
        b.box((x, -1.77, 2.1), (1.1, 0.04, 0.08), DARK_WOOD)
    b.box((0, -1.74, 2.32), (2.6, 0.08, 0.14), WHITE)
    b.box((0, -1.75, 3.2), (0.8, 0.05, 0.5), WHITE)            # a name board in the gable
    b.box((0, -1.78, 3.2), (0.6, 0.03, 0.14), blue)
    b.windows(0, 0.2, 5.0, 3.8, 1.6, 2, 2, 0.5, 0.6, WHITE, sides=("back", "left", "right"))
    b.window(-1.9, -1.7, 1.6, 0.5, 0.6, "front", WHITE)
    b.window(1.9, -1.7, 1.6, 0.5, 0.6, "front", WHITE)
    for x, y in ((2.1, -2.0), (2.35, -1.55)):                  # barrels
        b.cyl(x, y, 0.24, 0.3, 0.3, 0.7, WOOD, 10)
        b.cyl(x, y, 0.5, 0.31, 0.31, 0.06, IRON, 10)
        b.cyl(x, y, 0.94, 0.31, 0.31, 0.06, SNOW, 10)
    b.box((-2.2, -2.0, 0.5), (0.6, 0.6, 0.5), TAN)             # crates
    b.box((-2.15, -2.0, 1.0), (0.45, 0.45, 0.45), LIGHT_TAN)
    b.snowcap(-2.15, -2.0, 1.22, 0.42, 0.42, 0.07)
    for i, x in enumerate((-2.3, -1.6, 1.45, 2.2)):            # buoys on the wall
        b.ball((x, -1.8, 2.25 - 0.12 * (i % 2)), 0.17, (0.95, 0.45, 0.15) if i % 2 else RED)
    b.rod((-2.6, -1.9, 0.24), (-2.55, -1.76, 2.6), 0.04, WOOD, 5)   # an oar leaning on the wall
    b.box((-2.55, -1.76, 2.75), (0.16, 0.04, 0.4), WOOD)
    b.chimney(1.4, 1.2, 3.0, 1.0)
    b.string_lights(-2.3, 2.3, -1.8, 2.6)


# ------------------------------------------------------------------ old town

def timber_house_a(b):
    roof = (0.60, 0.26, 0.20)
    b.shutters = (0.22, 0.40, 0.30)
    b.wall((0, 0, 1.1), (3.2, 3.4, 2.2), (0.72, 0.66, 0.62), "stone")
    b.wall((0, 0, 3.2), (3.6, 3.8, 2.0), CREAM)                # jettied upper floors
    b.wall((0, 0, 5.1), (3.8, 4.0, 1.8), CREAM)
    b.frame(0, 0, 3.6, 3.8, 2.2, 2.0, 3, 3)
    b.frame(0, 0, 3.8, 4.0, 4.2, 1.8, 3, 3)
    for x in (-1.5, -0.5, 0.5, 1.5):                           # the beam ends carrying the jetty
        b.box((x, -1.85, 2.12), (0.16, 0.3, 0.16), DARK_WOOD)
    b.gable(0, 0, 6.0, 3.8, 4.0, 2.7, roof, "y", overhang=0.3, trim=DARK_WOOD)
    b.window(0, -2.02, 6.9, 0.55, 0.6, "front", DARK_WOOD, shutters=None)
    b.windows(0, 0, 3.6, 3.8, 3.2, 2, 2, 0.5, 0.75)
    b.windows(0, 0, 3.8, 4.0, 5.1, 2, 2, 0.5, 0.7)
    for x in (-0.9, 0.9):
        b.flower_box(x, -1.9, 2.68, 0.7)
    b.box((-0.45, -1.72, 1.2), (1.7, 0.06, 1.3), GLOW)         # shop window with small panes
    for dx in (-0.55, 0.0, 0.55):
        b.box((-0.45 + dx, -1.75, 1.2), (0.06, 0.05, 1.3), DARK_WOOD)
    b.box((-0.45, -1.75, 1.45), (1.7, 0.05, 0.06), DARK_WOOD)
    b.box((-0.45, -1.8, 0.5), (1.8, 0.18, 0.1), tone(WOOD, 0.8))
    b.awning(-0.45, -1.72, 2.02, 2.0, 0.8)
    b.door(1.15, -1.7, 0.0, 0.6, 1.3, (0.22, 0.40, 0.30))
    b.sign(1.72, -1.72, 2.5)
    b.chimney(-1.0, 0.8, 7.0, 1.6)
    b.string_lights(-1.8, 1.8, -1.95, 4.15)


def timber_house_b(b):
    roof = (0.52, 0.30, 0.24)
    b.shutters = (0.50, 0.24, 0.18)
    b.wall((0, 0, 1.2), (6.0, 4.0, 2.4), (0.90, 0.80, 0.62))
    b.wall((0, 0, 3.4), (6.3, 4.3, 2.0), CREAM)
    b.frame(0, 0, 6.3, 4.3, 2.4, 2.0, 5, 3)
    b.gable(0, 0, 4.4, 6.3, 4.3, 2.0, roof, "x", overhang=0.3, trim=DARK_WOOD)
    for i, (w, h) in enumerate(((4.3, 0.7), (2.9, 0.7), (1.5, 0.7))):   # stepped gables at both ends
        for x in (-3.1, 3.1):
            b.box((x, 0, 4.4 + h / 2.0 + i * 0.7), (0.3, w, h), CREAM)
            b.box((x, 0, 4.4 + (i + 1) * 0.7 + 0.05), (0.42, w + 0.1, 0.12), SNOW)
    b.window(3.26, 0, 5.0, 0.5, 0.6, "right", DARK_WOOD, shutters=None)
    b.box((-1.6, -2.35, 1.3), (1.8, 0.7, 1.7), CREAM)          # bay window
    b.box((-1.6, -2.72, 1.4), (1.5, 0.05, 1.1), GLOW)
    for dx in (-0.5, 0.0, 0.5):
        b.box((-1.6 + dx, -2.75, 1.4), (0.06, 0.04, 1.1), DARK_WOOD)
    b.box((-1.6, -2.75, 1.6), (1.5, 0.04, 0.06), DARK_WOOD)
    b.gable(-1.6, -2.35, 2.15, 1.8, 0.7, 0.5, roof, "x", overhang=0.12, icicles=False)
    b.windows(0, 0, 6.3, 4.3, 3.4, 4, 2, 0.5, 0.75)
    for x in (-2.36, -0.79, 0.79, 2.36):
        b.flower_box(x, -2.15, 2.88, 0.7)
    b.window(2.5, -2.0, 1.4, 0.6, 0.8, "front")
    b.awning(1.2, -2.0, 2.2, 1.6, 0.7, colors=((0.20, 0.50, 0.36), WHITE))
    b.door(1.2, -2.0, 0.0, 0.75, 1.35, (0.50, 0.24, 0.18))
    b.sign(-2.9, -2.0, 2.55, mark=RED)
    b.chimney(2.0, 0.9, 5.2, 1.7)
    b.chimney(-2.0, -0.6, 5.3, 1.3)
    b.string_lights(-3.0, 3.0, -2.25, 4.35, 13)


def clock_tower(b):
    copper = (0.30, 0.58, 0.50)
    hand_color = (0.15, 0.13, 0.18)
    b.wall((0, 0, 0.25), (3.8, 3.8, 0.5), DARK_STONE, "stone")
    b.wall((0, 0, 3.75), (3.2, 3.2, 6.5), STONE, "stone")
    for sign in (-1, 1):                                       # the gateway through the base
        b.box((0, sign * 1.6, 1.3), (1.4, 0.1, 2.0), (0.20, 0.18, 0.24))
        b.rod((0, sign * 1.56, 2.3), (0, sign * 1.65, 2.3), 0.7, (0.20, 0.18, 0.24), 12)
        b.box((0, sign * 1.66, 3.12), (1.9, 0.1, 0.2), DARK_STONE)
        for x in (-0.86, 0.86):
            b.box((x, sign * 1.66, 1.5), (0.24, 0.12, 3.0), DARK_STONE)
    b.corners(0, 0, 3.2, 3.2, 0.5, 6.5, DARK_STONE, 0.34)
    for zz in (3.6, 6.7):                                      # string courses
        b.box((0, 0, zz), (3.4, 3.4, 0.16), DARK_STONE)
    b.box((0, 0, 7.5), (3.7, 3.7, 1.0), DARK_STONE)            # belfry
    b.box((0, 0, 8.05), (3.9, 3.9, 0.14), STONE)
    for (nx, ny), side in zip(((0, -1), (0, 1), (-1, 0), (1, 0)), SIDES):   # four clock faces
        b.rod((nx * 1.6, ny * 1.6, 5.3), (nx * 1.7, ny * 1.7, 5.3), 0.86, GOLD, 16)
        b.rod((nx * 1.6, ny * 1.6, 5.3), (nx * 1.74, ny * 1.74, 5.3), 0.74, WHITE, 16)
        b.box((nx * 1.77, ny * 1.77, 5.52), (0.1, 0.05, 0.6) if ny else (0.05, 0.1, 0.6), hand_color)
        b.box((nx * 1.77 + (0.2 if ny else 0), ny * 1.77 + (0 if ny else 0.2), 5.3),
              (0.45, 0.05, 0.1) if ny else (0.05, 0.45, 0.1), hand_color)
        for k in range(4):                                     # hour marks
            du, dz = 0.6 * math.cos(math.tau * k / 4), 0.6 * math.sin(math.tau * k / 4)
            b.box((nx * 1.77 + (du if ny else 0), ny * 1.77 + (0 if ny else du), 5.3 + dz), (0.1, 0.1, 0.1), hand_color)
        b.window(nx * 1.86, ny * 1.86, 7.5, 0.5, 0.6, side, DARK_STONE, shutters=None, sill=False)
        b.window(nx * 1.61, ny * 1.61, 3.9, 0.4, 0.7, side, DARK_STONE, shutters=None)
    b.hip(0, 0, 8.1, 3.3, 3.3, 3.0, copper, top=0.0, overhang=0.4)
    b.ball((0, 0, 11.2), 0.18, GOLD)
    b.box((0, 0, 11.6), (0.05, 0.05, 0.6), IRON)
    b.box((0.2, 0, 11.75), (0.4, 0.03, 0.2), RED)
    b.garland(-1.5, 1.5, -1.7, 3.4, 3)
    b.string_lights(-1.5, 1.5, -1.68, 2.95, 7)


def cafe(b):
    pink = (0.86, 0.50, 0.44)
    b.wall((0, 0, 0.15), (5.6, 5.6, 0.3), STONE, "stone")
    b.wall((0.4, 0.4, 1.9), (4.6, 4.6, 3.2), pink)
    b.cyl(-1.9, -1.9, 0.3, 1.25, 1.25, 3.2, pink, 14)          # rounded corner entrance
    b.box((0.4, 0.4, 3.62), (5.0, 5.0, 0.24), CREAM)           # cornice
    b.cyl(-1.9, -1.9, 3.5, 1.4, 1.4, 0.24, CREAM, 14)
    for k in range(9):                                         # dentils under the cornice
        b.box((-1.4 + k * 0.5, -1.93, 3.42), (0.2, 0.06, 0.14), CREAM)
        b.box((2.73, -1.4 + k * 0.5, 3.42), (0.06, 0.2, 0.14), CREAM)
    b.box((0.4, 0.4, 3.84), (4.7, 4.7, 0.24), SNOW)
    for _ in range(5):
        b.ball((b.rng.uniform(-1.2, 2.4), b.rng.uniform(-1.2, 2.4), 3.98), b.rng.uniform(0.3, 0.5), SNOW, (1.2, 1.2, 0.4))
    b.cyl(-1.9, -1.9, 3.74, 1.3, 0.2, 0.9, (0.30, 0.42, 0.50), 14)
    b.cyl(-1.9, -1.9, 3.82, 1.22, 0.3, 0.8, SNOW, 14)
    b.ball((-1.9, -1.9, 4.7), 0.14, GOLD)
    for x in (0.2, 1.7):                                       # tall arched windows
        b.box((x, -1.93, 1.7), (0.9, 0.06, 1.8), GLOW)
        b.rod((x, -1.9, 2.6), (x, -1.96, 2.6), 0.45, GLOW, 12)
        b.box((x, -1.96, 1.7), (0.06, 0.04, 1.8), CREAM)
        b.box((x, -1.96, 1.9), (0.9, 0.04, 0.06), CREAM)
        b.box((x, -1.98, 0.74), (1.1, 0.16, 0.1), CREAM)
    for y in (0.2, 1.7):
        b.box((2.73, y, 1.7), (0.06, 0.9, 1.8), GLOW)
        b.box((2.76, y, 1.7), (0.04, 0.06, 1.8), CREAM)
        b.box((2.76, y, 1.9), (0.04, 0.9, 0.06), CREAM)
    b.awning(1.0, -1.9, 2.95, 3.0, colors=((0.20, 0.36, 0.52), WHITE))
    b.door(-2.5, -2.75, 0.3, 0.7, 1.35, (0.30, 0.20, 0.16))
    for x, y in ((-0.6, -2.5), (2.6, -2.5)):                   # lanterns on posts
        b.box((x, y, 1.0), (0.1, 0.1, 1.5), SLATE)
        b.ball((x, y, 1.85), 0.18, GLOW)
        b.box((x, y, 2.05), (0.26, 0.26, 0.06), SLATE)
    for x in (0.5, 1.6):                                       # tables outside, under the snow
        b.cyl(x, -3.0, 0.3, 0.3, 0.3, 0.5, WOOD, 8)
        b.cyl(x, -3.0, 0.8, 0.32, 0.32, 0.05, SNOW, 8)
    b.windows(0.4, 0.4, 4.6, 4.6, 2.0, 2, 2, 0.6, 0.9, CREAM, sides=("back",))
    b.sign(2.5, -1.93, 2.2, color=(0.20, 0.36, 0.52), mark=WHITE)
    b.chimney(1.8, 1.8, 3.9, 1.2)
    b.string_lights(-1.2, 2.6, -1.98, 3.4, 9)


def carousel(b):
    red, gold = (0.84, 0.20, 0.20), (0.96, 0.78, 0.28)
    b.cyl(0, 0, 0, 2.3, 2.3, 0.3, red, 16)
    b.cyl(0, 0, 0.3, 2.15, 2.15, 0.08, gold, 16)
    b.cyl(0, 0, 0.3, 0.3, 0.3, 2.6, gold, 10)
    for k in range(6):                                         # mirrors on the centre column
        a = math.tau * k / 6
        b.box((0.3 * math.cos(a), 0.3 * math.sin(a), 1.6), (0.14, 0.14, 0.9), ICE)
    for i in range(6):
        a = math.tau * i / 6
        x, y = 1.6 * math.cos(a), 1.6 * math.sin(a)
        b.cyl(x, y, 0.3, 0.05, 0.05, 2.5, gold, 6)
        horse = (WHITE, (0.60, 0.40, 0.28), (0.30, 0.30, 0.36))[i % 3]
        lift = 0.25 * (i % 2)
        tx, ty = math.cos(a + 1.57), math.sin(a + 1.57)
        b.box((x, y, 1.1 + lift), (0.62 * abs(tx) + 0.26 * abs(ty), 0.62 * abs(ty) + 0.26 * abs(tx), 0.36), horse)
        b.box((x + 0.36 * tx, y + 0.36 * ty, 1.44 + lift), (0.22, 0.22, 0.4), horse)
        b.box((x + 0.44 * tx, y + 0.44 * ty, 1.6 + lift), (0.14, 0.14, 0.12), tone(horse, 0.7))
        for s in (-0.2, 0.2):
            b.box((x + s * tx, y + s * ty, 0.78 + lift), (0.1, 0.1, 0.34), horse)
        b.box((x, y, 1.32 + lift), (0.3, 0.3, 0.08), red)
    b.cyl(0, 0, 2.8, 2.6, 2.6, 0.28, gold, 16)
    for i in range(16):                                        # red and white panels round the canopy
        a = math.tau * (i + 0.5) / 16
        b.box((2.6 * math.cos(a), 2.6 * math.sin(a), 2.94), (0.5, 0.5, 0.26), red if i % 2 else WHITE)
    b.cyl(0, 0, 3.08, 2.6, 0.2, 1.3, red, 16)
    b.cyl(0, 0, 3.32, 2.1, 0.25, 1.12, SNOW, 16)
    b.ball((0, 0, 4.48), 0.2, gold)
    b.box((0, 0, 4.85), (0.04, 0.04, 0.5), IRON)
    b.box((0.18, 0, 4.97), (0.36, 0.03, 0.2), gold)
    for i in range(16):
        a = math.tau * i / 16
        b.ball((2.64 * math.cos(a), 2.64 * math.sin(a), 2.76), 0.09, LIGHTS[i % 4])


# ------------------------------------------------------------------ Black Sea highland

def yayla_house_a(b):
    roof = (0.36, 0.30, 0.30)
    b.shutters = (0.30, 0.42, 0.34)
    b.wall((0, 0, 1.0), (5.5, 4.5, 2.0), STONE, "stone")
    b.corners(0, 0, 5.5, 4.5, 0.0, 2.0, DARK_STONE, 0.4)
    b.wall((0, 0, 3.0), (6.0, 5.0, 2.0), (0.42, 0.27, 0.19), "plank_h")   # timber upper floor
    b.corners(0, 0, 6.0, 5.0, 2.0, 2.0, DARK_WOOD, 0.2)
    b.box((0, -2.95, 2.05), (6.0, 0.9, 0.12), WOOD)            # balcony on brackets
    for x in (-2.6, -0.9, 0.9, 2.6):
        b.rod((x, -2.3, 1.5), (x, -3.3, 2.0), 0.06, DARK_WOOD, 4)
    rail(b, -2.95, 2.95, -3.36, 2.11, 9)
    b.hip(0, 0, 4.0, 6.0, 5.0, 1.9, roof, top=0.22, overhang=0.6)
    b.windows(0, 0, 6.0, 5.0, 3.1, 3, 2, 0.55, 0.75, CREAM)
    b.windows(0, 0, 5.5, 4.5, 1.1, 2, 2, 0.5, 0.55, DARK_WOOD, sides=("back", "left", "right"), shutters=None)
    b.window(-1.8, -2.25, 1.1, 0.5, 0.55, "front", DARK_WOOD, shutters=None)
    b.door(0.4, -2.25, 0.0, 0.8, 1.4, WOOD)
    for i in range(8):                                         # corn and peppers drying on the balcony
        b.box((-2.6 + i * 0.3, -2.56, 3.6), (0.09, 0.07, 0.4), GOLD if i % 3 else (0.80, 0.22, 0.16))
    for i in range(3):                                         # firewood by the wall
        for j in range(5 - i):
            x = 1.6 + j * 0.24 + i * 0.12
            b.rod((x, -2.7, 0.12 + i * 0.21), (x, -2.3, 0.12 + i * 0.21), 0.11, LIGHT_TAN if (i + j) % 2 else WOOD, 6)
    b.chimney(1.6, 0.8, 5.0, 1.5, STONE)
    b.string_lights(-2.9, 2.9, -3.4, 3.86, 13)


def yayla_house_b(b):
    roof = (0.30, 0.26, 0.26)
    green = (0.30, 0.42, 0.34)
    for x in (-1.8, 1.8):                                      # stone corner posts keep the damp out
        for y in (-1.5, 1.5):
            b.wall((x, y, 0.6), (0.6, 0.6, 1.2), STONE, "stone")
    b.box((0, 0, 1.28), (4.4, 3.8, 0.16), WOOD)
    b.wall((0, 0.2, 2.36), (4.0, 3.2, 2.0), (0.50, 0.33, 0.22), "log")
    b.gable(0, 0.2, 3.36, 4.0, 3.2, 1.5, roof, "x", overhang=0.45, trim=DARK_WOOD)
    for i in range(6):                                         # stairs up to the door
        b.box((-1.2, -1.9 - i * 0.22, 1.26 - i * 0.21), (0.9, 0.24, 0.1), WOOD)
        b.snowcap(-1.2, -1.98 - i * 0.22, 1.31 - i * 0.21, 0.84, 0.1, 0.04)
    rail(b, -0.7, 2.0, -1.75, 1.36, 4)
    b.windows(0, 0.2, 4.0, 3.2, 2.5, 2, 1, 0.5, 0.65, CREAM, sides=("back", "left", "right"), shutters=green)
    b.window(1.0, -1.44, 2.5, 0.5, 0.65, "front", CREAM, shutters=green)
    b.door(-1.2, -1.44, 1.36, 0.7, 1.3, DARK_WOOD)
    for i in range(5):                                         # dried corn under the eave
        b.box((0.2 + i * 0.24, -1.52, 3.2), (0.09, 0.07, 0.36), GOLD if i % 2 else (0.80, 0.22, 0.16))
    b.cyl(1.4, -0.9, 0.0, 0.3, 0.3, 0.7, WOOD, 10)             # a barrel and a churn under the house
    b.cyl(0.6, -0.8, 0.0, 0.2, 0.16, 0.8, LIGHT_TAN, 8)
    b.chimney(1.1, 0.9, 4.0, 1.3, STONE)
    b.string_lights(-1.9, 1.9, -1.86, 3.3)


def tea_house(b):
    roof = (0.56, 0.26, 0.20)
    copper = (0.72, 0.45, 0.30)
    b.box((0, 0, 0.18), (5.2, 5.2, 0.36), WOOD)
    for i in range(10):                                        # floorboards
        b.box((-2.34 + i * 0.52, 0, 0.365), (0.03, 5.2, 0.02), DARK_WOOD)
    b.box((0, -2.75, 0.09), (1.4, 0.4, 0.18), WOOD)            # step
    for x in (-2.4, 0, 2.4):
        for y in (-2.4, 0, 2.4):
            if (x, y) != (0, 0):
                b.box((x, y, 1.56), (0.2, 0.2, 2.4), DARK_WOOD)
                for dx, dy in ((0.3, 0), (-0.3, 0), (0, 0.3), (0, -0.3)):   # brackets under the beam
                    if abs(x + dx) <= 2.4 and abs(y + dy) <= 2.4:
                        b.rod((x, y, 2.4), (x + dx, y + dy, 2.74), 0.04, DARK_WOOD, 4)
    for sign in (-1, 1):                                       # low railings, open at the front middle
        b.box((sign * 2.4, 0, 0.95), (0.08, 4.8, 0.1), WOOD)
        b.box((sign * 1.2, 2.4, 0.95), (2.4, 0.08, 0.1), WOOD)
        b.box((sign * 1.5, -2.4, 0.95), (1.8, 0.08, 0.1), WOOD)
        for k in range(8):
            b.box((sign * 2.4, -2.1 + k * 0.6, 0.66), (0.06, 0.06, 0.5), WOOD)
        for k in range(3):
            b.box((sign * (0.9 + k * 0.6), -2.4, 0.66), (0.06, 0.06, 0.5), WOOD)
            b.box((sign * (0.3 + k * 0.8), 2.4, 0.66), (0.06, 0.06, 0.5), WOOD)
    b.box((0, 0, 2.82), (5.4, 5.4, 0.14), DARK_WOOD)
    b.hip(0, 0, 2.89, 5.4, 5.4, 1.6, roof, top=0.12, overhang=0.5)
    for x, y in ((-1.2, 0.9), (1.2, 0.9), (0, -0.8)):          # low tables with stools and tea
        b.cyl(x, y, 0.36, 0.42, 0.42, 0.45, TAN, 10)
        b.ball((x, y, 0.9), 0.1, (0.80, 0.25, 0.20))
        b.cyl(x + 0.18, y + 0.1, 0.81, 0.05, 0.04, 0.1, (0.85, 0.35, 0.2), 6)
        for dx, dy in ((0.7, 0), (-0.7, 0)):
            b.box((x + dx, y + dy, 0.52), (0.3, 0.3, 0.3), (0.80, 0.30, 0.25))
    b.cyl(-1.7, -1.4, 0.36, 0.22, 0.26, 0.6, copper, 10)       # the samovar
    b.cyl(-1.7, -1.4, 0.96, 0.12, 0.08, 0.3, copper, 8)
    b.ball((-1.7, -1.4, 1.3), 0.1, WHITE)
    for x in (-2.7, 2.7):                                      # lanterns at the eaves
        for y in (-2.7, 2.7):
            b.ball((x, y, 2.6), 0.17, GLOW)
            b.box((x, y, 2.8), (0.2, 0.2, 0.05), IRON)
    b.string_lights(-2.6, 2.6, -2.75, 2.8, 11)


def village_mosque(b):
    stone = (0.86, 0.82, 0.74)
    lead = (0.42, 0.48, 0.56)
    b.wall((0, 0, 0.15), (5.2, 5.2, 0.3), DARK_STONE, "stone")
    b.wall((0, 0, 1.9), (4.6, 4.6, 3.2), stone, "stone")
    b.corners(0, 0, 4.6, 4.6, 0.3, 3.2, tone(stone, 0.82), 0.3)
    b.box((0, 0, 3.6), (4.9, 4.9, 0.25), STONE)
    b.box((0, 0, 3.78), (4.8, 4.8, 0.14), SNOW)
    b.cyl(0, 0, 3.72, 2.0, 2.0, 0.6, stone, 12)                # drum, with small lit windows
    for k in range(8):
        a = math.tau * k / 8
        b.box((2.0 * math.cos(a), 2.0 * math.sin(a), 4.02), (0.2, 0.2, 0.36), GLOW)
    b.ball((0, 0, 4.32), 2.0, lead, (1, 1, 0.78))              # dome
    b.ball((0, 0, 5.2), 1.25, SNOW, (1, 1, 0.55))              # snow lying on top of it
    b.cyl(0, 0, 5.84, 0.06, 0.04, 0.5, GOLD, 6)
    b.ball((0, 0, 6.4), 0.11, GOLD)
    for x in (-1.6, 0, 1.6):                                   # porch
        b.box((x, -3.0, 1.3), (0.22, 0.22, 2.0), DARK_WOOD)
    b.box((0, -2.7, 2.38), (4.0, 1.1, 0.14), DARK_WOOD)
    b.gable(0, -2.7, 2.45, 3.6, 0.7, 0.5, (0.50, 0.30, 0.24), "x", overhang=0.2)
    b.door(0.8, -2.3, 0.3, 0.9, 1.6, DARK_WOOD, wreath=False)
    for x in (-1.4, 1.4):                                      # tall arched windows
        b.box((x, -2.33, 2.0), (0.55, 0.06, 1.2), GLOW)
        b.rod((x, -2.3, 2.6), (x, -2.36, 2.6), 0.275, GLOW, 10)
        b.box((x, -2.36, 2.0), (0.05, 0.04, 1.2), STONE)
        b.box((x, -2.36, 1.34), (0.75, 0.14, 0.1), STONE)
    b.windows(0, 0, 4.6, 4.6, 2.1, 2, 2, 0.5, 1.1, STONE, sides=("back", "left", "right"), shutters=None)
    b.cyl(2.9, 1.9, 0, 0.6, 0.52, 0.6, DARK_STONE, 10)         # minaret
    b.cyl(2.9, 1.9, 0.6, 0.38, 0.34, 5.2, stone, 10)
    for zz in (2.0, 3.6):
        b.cyl(2.9, 1.9, zz, 0.4, 0.4, 0.08, STONE, 10)
    b.cyl(2.9, 1.9, 5.0, 0.64, 0.64, 0.14, STONE, 10)
    for i in range(8):
        a = math.tau * i / 8
        b.box((2.9 + 0.58 * math.cos(a), 1.9 + 0.58 * math.sin(a), 5.34), (0.06, 0.06, 0.45), STONE)
    b.cyl(2.9, 1.9, 5.56, 0.62, 0.62, 0.05, STONE, 10)
    b.cyl(2.9, 1.9, 5.8, 0.3, 0.3, 0.9, stone, 10)
    b.cyl(2.9, 1.9, 6.7, 0.42, 0.02, 1.2, lead, 10)
    b.cyl(2.9, 1.9, 6.72, 0.36, 0.1, 0.5, SNOW, 10)
    b.ball((2.9, 1.9, 7.95), 0.08, GOLD)
    b.string_lights(-1.9, 1.9, -3.2, 2.35, 9)


PRESETS = {f.__name__: f for f in (
    rorbu_red, rorbu_yellow, lighthouse, boathouse,
    timber_house_a, timber_house_b, clock_tower, cafe, carousel,
    yayla_house_a, yayla_house_b, tea_house, village_mosque,
)}
PRESETS.update(PROP_PRESETS)


def main():
    from town_houses import HOUSE_PRESETS
    PRESETS.update(HOUSE_PRESETS)
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser(prog="make_building")
    ap.add_argument("--out", default="", help="Folder for <id>.glb and <id>.json")
    ap.add_argument("--only", default="", help="Comma list of presets (default: all)")
    ap.add_argument("--force", action="store_true", help="Rebuild presets whose GLB already exists")
    ap.add_argument("--list", action="store_true", help="Print the preset names and stop")
    args = ap.parse_args(argv)
    if args.list:
        print("\n".join(sorted(PRESETS)))
        return
    if not args.out:
        raise SystemExit("--out is required")
    out = os.path.abspath(args.out)
    os.makedirs(out, exist_ok=True)
    wanted = [n.strip() for n in args.only.split(",") if n.strip()] or list(PRESETS)
    unknown = [n for n in wanted if n not in PRESETS]
    if unknown:
        raise SystemExit(f"Unknown preset(s) {unknown}. Available: {sorted(PRESETS)}")
    bpy.ops.wm.read_factory_settings(use_empty=True)
    for name in wanted:
        if os.path.exists(os.path.join(out, name + ".glb")) and not args.force:
            print(f"[make_building] {name}: kept (a GLB is already there)")
            continue
        builder = Builder(name)
        PRESETS[name](builder)
        print(f"[make_building] {name}: {builder.finish(out):.2f} m tall")


if __name__ == "__main__":
    main()
