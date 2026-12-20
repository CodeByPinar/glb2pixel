"""The palette, a few shared helpers and the small things that fill a winter town: fences,
wood piles, lanterns, stalls, a fountain, a sleigh, boats, hives ... Each preset draws on a
make_building.Builder, in metres, standing on z = 0 and facing -Y. make_building.py lists
them next to the buildings, so they are built and exported the same way.

Everything here comes from code: the output is CC0.
"""
import math

SNOW = (0.95, 0.97, 1.00)
GLOW = (1.00, 0.84, 0.36)
STONE = (0.62, 0.61, 0.66)
DARK_STONE = (0.45, 0.45, 0.52)
WOOD = (0.55, 0.36, 0.24)
DARK_WOOD = (0.33, 0.21, 0.16)
CREAM = (0.96, 0.91, 0.80)
WHITE = (0.97, 0.97, 0.95)
SLATE = (0.34, 0.37, 0.46)
LIGHTS = [(0.92, 0.22, 0.22), (1.0, 0.82, 0.25), (0.25, 0.70, 0.40), (0.30, 0.55, 0.95)]
RED = (0.84, 0.20, 0.20)
GOLD = (0.96, 0.78, 0.28)
GREEN = (0.20, 0.50, 0.30)
DARK_GREEN = (0.13, 0.36, 0.25)
ICE = (0.72, 0.87, 0.95)
TAN = (0.70, 0.52, 0.32)
LIGHT_TAN = (0.80, 0.62, 0.40)
BARK = (0.36, 0.26, 0.22)
IRON = (0.20, 0.20, 0.25)
FLAME = (1.00, 0.55, 0.15)
ORANGE = (0.95, 0.50, 0.15)
BLUE = (0.30, 0.55, 0.95)
BRICK = (0.66, 0.34, 0.26)
SNOW_SHADE = (0.80, 0.86, 0.96)


def tone(color, k):
    """The same colour, lighter (k > 1) or darker."""
    return tuple(min(max(c * k, 0.0), 1.0) for c in color)


def stilts(b, xs, ys, h=1.0):
    """Posts under a house that stands over water, with cross braces along the front and back."""
    for x in xs:
        for y in ys:
            b.box((x, y, h / 2.0), (0.2, 0.2, h), DARK_WOOD)
            b.box((x, y, 0.1), (0.28, 0.28, 0.2), tone(DARK_WOOD, 0.7))
    for y in (ys[0], ys[-1]):
        b.rod((xs[0], y, 0.15), (xs[-1], y, h - 0.1), 0.05, DARK_WOOD, 4)
        b.rod((xs[-1], y, 0.15), (xs[0], y, h - 0.1), 0.05, DARK_WOOD, 4)


def rail(b, x0, x1, y, z, posts=5, color=WOOD):
    """A balcony or deck rail along x, with snow on the hand rail."""
    b.box(((x0 + x1) / 2.0, y, z + 0.5), (abs(x1 - x0), 0.08, 0.08), color)
    b.box(((x0 + x1) / 2.0, y, z + 0.27), (abs(x1 - x0), 0.05, 0.05), color)
    b.snowcap((x0 + x1) / 2.0, y, z + 0.54, abs(x1 - x0), 0.1, 0.05)
    for i in range(posts):
        b.box((x0 + (x1 - x0) * i / (posts - 1), y, z + 0.27), (0.08, 0.08, 0.55), color)


# ------------------------------------------------------------------ fences, heaps and street furniture

def fence(b):
    """Two metres of rail fence along x; set them end to end."""
    for x in (-0.9, 0.0, 0.9):
        b.box((x, 0, 0.45), (0.13, 0.13, 0.9), DARK_WOOD)
        b.snowcap(x, 0, 0.9, 0.2, 0.2, 0.08)
    for z in (0.34, 0.68):
        b.box((0, 0, z), (2.0, 0.07, 0.11), WOOD)
    b.snowcap(0, 0, 0.735, 1.9, 0.11, 0.05)


def stone_wall(b):
    """Two metres of low dry stone wall along x."""
    b.box((0, 0, 0.3), (2.0, 0.46, 0.6), STONE)
    for i, x in enumerate((-0.75, -0.25, 0.25, 0.75)):
        b.box((x, 0, 0.63 + 0.03 * (i % 2)), (0.47, 0.5, 0.12), DARK_STONE if i % 2 else STONE)
    for x in (-0.5, 0.0, 0.5):
        b.box((x, -0.235, 0.3), (0.04, 0.02, 0.6), DARK_STONE)
    b.snowcap(0, 0, 0.72, 1.96, 0.44, 0.1)


def rink_fence(b):
    """Two metres of low board fence in bright colours, for a skating rink."""
    b.box((0, 0, 0.3), (2.0, 0.08, 0.5), WHITE)
    b.box((0, -0.045, 0.42), (2.0, 0.02, 0.1), RED)
    for x in (-0.95, 0.95):
        b.box((x, 0, 0.35), (0.1, 0.12, 0.7), (0.22, 0.42, 0.66))
    b.snowcap(0, 0, 0.55, 1.8, 0.1, 0.05)


def log_pile(b):
    r = 0.17
    for row, count in enumerate((4, 3, 2)):
        for i in range(count):
            x = (i - (count - 1) / 2.0) * 2 * r
            z = r + row * r * 1.72
            b.rod((x, -0.55, z), (x, 0.55, z), r, WOOD if (i + row) % 2 else DARK_WOOD)
            b.rod((x, -0.58, z), (x, -0.55, z), r * 0.72, LIGHT_TAN)
    for x in (-0.8, 0.8):
        b.box((x, 0, 0.4), (0.09, 0.09, 0.8), DARK_WOOD)
    b.dome(0, 0, 2 * r * 1.72 + r * 1.7, 0.42, 0.16, SNOW, 8, 2)
    b.box((1.15, -0.1, 0.22), (0.34, 0.34, 0.44), DARK_WOOD)        # chopping block and axe
    b.box((1.15, -0.1, 0.62), (0.06, 0.06, 0.5), TAN)
    b.box((1.15, -0.02, 0.84), (0.06, 0.26, 0.14), SLATE)


def barrels(b):
    for x, y, h in ((-0.35, 0.12, 0.82), (0.33, 0.16, 0.82), (0.0, -0.42, 0.72)):
        b.cyl(x, y, 0, 0.25, 0.31, h * 0.5, WOOD, 10)
        b.cyl(x, y, h * 0.5, 0.31, 0.25, h * 0.5, WOOD, 10)
        for zz in (h * 0.2, h * 0.74):
            b.cyl(x, y, zz, 0.315, 0.315, 0.06, IRON, 10)
        b.cyl(x, y, h, 0.25, 0.2, 0.07, SNOW, 10)
    b.box((0.82, -0.3, 0.26), (0.52, 0.52, 0.52), TAN)
    b.snowcap(0.82, -0.3, 0.52, 0.5, 0.5, 0.08)


def crates(b):
    b.box((-0.32, 0.05, 0.31), (0.62, 0.62, 0.62), TAN)
    b.box((0.36, 0.1, 0.26), (0.52, 0.52, 0.52), LIGHT_TAN)
    b.box((-0.25, 0.05, 0.85), (0.46, 0.46, 0.46), LIGHT_TAN)
    for x, z, w in ((-0.32, 0.31, 0.62), (0.36, 0.26, 0.52), (-0.25, 0.85, 0.46)):
        b.box((x, 0.05 - w / 2.0 - 0.01, z), (w, 0.03, 0.07), DARK_WOOD)
    b.snowcap(-0.25, 0.05, 1.08, 0.44, 0.44, 0.08)
    b.snowcap(0.36, 0.1, 0.52, 0.5, 0.5, 0.07)
    b.ball((0.3, -0.5, 0.22), 0.27, (0.82, 0.76, 0.62), (1, 1, 0.9))   # a sack
    b.ball((0.3, -0.5, 0.48), 0.1, (0.82, 0.76, 0.62))
    for i, c in enumerate((RED, ORANGE, RED)):
        b.ball((0.22 + i * 0.14, 0.02 + 0.05 * i, 0.6), 0.09, c)


def sled(b):
    for y in (-0.26, 0.26):
        b.box((0, y, 0.04), (1.3, 0.06, 0.06), DARK_WOOD)
        b.rod((0.65, y, 0.04), (0.9, y, 0.34), 0.035, DARK_WOOD)
        for x in (-0.4, 0.3):
            b.box((x, y, 0.16), (0.06, 0.06, 0.2), DARK_WOOD)
    b.box((-0.05, 0, 0.28), (1.1, 0.62, 0.06), RED)
    b.box((-0.25, 0, 0.47), (0.4, 0.4, 0.32), GREEN)
    b.box((-0.25, 0, 0.47), (0.42, 0.08, 0.34), GOLD)
    b.box((0.22, 0.06, 0.41), (0.3, 0.3, 0.2), BLUE)
    b.box((0.22, 0.06, 0.41), (0.07, 0.32, 0.22), WHITE)
    b.rod((0.9, -0.26, 0.34), (0.9, 0.26, 0.34), 0.03, DARK_WOOD)


def brazier(b):
    for i in range(3):
        a = math.tau * i / 3 + 0.5
        b.rod((0.34 * math.cos(a), 0.34 * math.sin(a), 0), (0.16 * math.cos(a), 0.16 * math.sin(a), 0.62), 0.035, IRON, 6)
    b.cyl(0, 0, 0.58, 0.24, 0.4, 0.3, IRON, 10)
    b.cyl(0, 0, 0.86, 0.36, 0.36, 0.05, (0.45, 0.20, 0.12), 10)
    b.ball((0, 0, 1.0), 0.27, FLAME, (1, 1, 1.15))
    b.ball((0.03, 0, 1.2), 0.16, GLOW, (1, 1, 1.5))
    b.ball((-0.08, 0.05, 1.08), 0.13, (0.95, 0.30, 0.12), (1, 1, 1.3))


def well(b):
    b.cyl(0, 0, 0, 0.8, 0.8, 0.75, STONE, 12)
    b.cyl(0, 0, 0.75, 0.86, 0.86, 0.1, DARK_STONE, 12)
    b.cyl(0, 0, 0.78, 0.6, 0.6, 0.09, ICE, 12)
    for x in (-0.72, 0.72):
        b.box((x, 0, 1.3), (0.13, 0.13, 1.4), DARK_WOOD)
    b.rod((-0.72, 0, 1.75), (0.72, 0, 1.75), 0.06, WOOD)
    b.rod((0.72, 0, 1.75), (0.95, 0, 1.6), 0.03, IRON, 6)
    b.box((0, 0, 1.45), (0.03, 0.03, 0.6), LIGHT_TAN)
    b.cyl(0, 0, 1.02, 0.12, 0.16, 0.24, WOOD, 8)
    b.gable(0, 0, 1.98, 1.5, 0.9, 0.6, (0.60, 0.26, 0.20), "x", overhang=0.16)


def signpost(b):
    b.box((0, 0, 1.05), (0.12, 0.12, 2.1), DARK_WOOD)
    b.snowcap(0, 0, 2.1, 0.2, 0.2, 0.08)
    for x, z, c, w in ((0.32, 1.78, WOOD, 0.85), (-0.3, 1.44, TAN, 0.8), (0.27, 1.1, (0.56, 0.24, 0.20), 0.7)):
        b.box((x, -0.02, z), (w, 0.06, 0.22), c)
        b.snowcap(x, -0.02, z + 0.11, w - 0.06, 0.09, 0.05)
    b.dome(0, 0, 0, 0.32, 0.14, SNOW, 8, 2)


def lantern(b):
    b.box((0, 0, 0.5), (0.1, 0.1, 1.0), IRON)
    b.box((0, 0, 1.12), (0.26, 0.26, 0.3), GLOW)
    for x, y in ((-0.13, -0.13), (0.13, -0.13), (-0.13, 0.13), (0.13, 0.13)):
        b.box((x, y, 1.12), (0.04, 0.04, 0.3), IRON)
    b.pyramid(0, 0, 1.27, 0.4, 0.4, 0.2, IRON)
    b.snowcap(0, 0, 1.4, 0.2, 0.2, 0.06)
    b.dome(0, 0, 0, 0.24, 0.12, SNOW, 8, 2)


def table_set(b):
    b.cyl(0, 0, 0, 0.09, 0.09, 0.72, DARK_WOOD, 6)
    b.cyl(0, 0, 0.72, 0.58, 0.58, 0.07, WOOD, 10)
    b.box((0, 0, 0.9), (0.16, 0.16, 0.22), GLOW)
    b.box((0, 0, 1.03), (0.2, 0.2, 0.05), IRON)
    for a in (0.6, 2.6, 4.4):
        b.ball((0.3 * math.cos(a), 0.3 * math.sin(a), 0.84), 0.06, (0.80, 0.25, 0.20))
    for a in (0.3, 2.3, 4.2):
        x, y = 0.95 * math.cos(a), 0.95 * math.sin(a)
        b.cyl(x, y, 0, 0.19, 0.19, 0.4, WOOD, 8)
        b.cyl(x, y, 0.4, 0.21, 0.21, 0.08, (0.80, 0.30, 0.25), 8)


def ski_rack(b):
    for x in (-0.9, 0.9):
        b.box((x, 0, 0.6), (0.1, 0.1, 1.2), DARK_WOOD)
    b.box((0, 0, 1.1), (1.9, 0.08, 0.08), WOOD)
    b.box((0, 0, 0.35), (1.9, 0.08, 0.08), WOOD)
    for i, c in enumerate((RED, BLUE, GOLD, (0.25, 0.70, 0.40), WHITE, RED)):
        x = -0.7 + i * 0.28
        b.rod((x, -0.3, 0.02), (x, -0.06, 1.75), 0.045, c, 4)
    for x in (0.55, 0.75):
        b.rod((x, -0.25, 0.02), (x, -0.08, 1.25), 0.018, IRON, 4)
    b.snowcap(0, 0, 1.14, 1.9, 0.1, 0.05)


# ------------------------------------------------------------------ plants, snow and rocks

def bush_snowy(b):
    for x, y, r in ((0, 0, 0.52), (-0.42, 0.1, 0.38), (0.44, -0.04, 0.36)):
        b.dome(x, y, 0, r, r * 1.05, DARK_GREEN, 9, 3)
        b.dome(x, y, r * 0.62, r * 0.8, r * 0.5, SNOW, 9, 3)
    for x, y, z in ((-0.2, -0.46, 0.3), (0.16, -0.5, 0.24), (0.5, -0.36, 0.2), (-0.55, -0.22, 0.2), (0.0, -0.5, 0.42)):
        b.ball((x, y, z), 0.06, RED)


def rock_snowy(b):
    b.dome(0, 0, 0, 0.6, 0.62, STONE, 7, 2)
    b.dome(0.5, 0.2, 0, 0.34, 0.34, DARK_STONE, 6, 2)
    b.dome(-0.38, -0.3, 0, 0.26, 0.22, DARK_STONE, 6, 2)
    b.dome(0, 0.02, 0.42, 0.46, 0.25, SNOW, 7, 2)
    b.dome(0.5, 0.2, 0.24, 0.24, 0.13, SNOW, 6, 2)


def bare_tree(b):
    b.cyl(0, 0, 0, 0.24, 0.15, 1.7, BARK, 8)
    b.dome(0, 0, 0, 0.5, 0.16, SNOW, 8, 2)
    limbs = [((0, 0, 1.6), (0.75, 0.1, 2.7), 0.1), ((0, 0, 1.6), (-0.7, -0.15, 2.8), 0.1),
             ((0, 0, 1.6), (0.05, 0.5, 3.1), 0.09), ((0, 0, 1.5), (0.1, -0.55, 2.6), 0.08),
             ((0.75, 0.1, 2.7), (1.25, 0.3, 3.3), 0.06), ((0.75, 0.1, 2.7), (0.7, -0.3, 3.4), 0.06),
             ((-0.7, -0.15, 2.8), (-1.2, 0.15, 3.4), 0.06), ((-0.7, -0.15, 2.8), (-0.6, -0.5, 3.5), 0.06),
             ((0.05, 0.5, 3.1), (0.3, 0.7, 3.8), 0.05), ((0.05, 0.5, 3.1), (-0.35, 0.6, 3.7), 0.05),
             ((0.1, -0.55, 2.6), (0.4, -0.9, 3.1), 0.05), ((0.1, -0.55, 2.6), (-0.3, -0.85, 3.0), 0.05)]
    for start, end, r in limbs:
        b.rod(start, end, r, BARK, 6, r * 0.6)
        b.ball((end[0], end[1], end[2] + 0.03), r * 2.6, SNOW, (1, 1, 0.55))
        mid = [(start[i] + end[i]) / 2.0 for i in range(3)]
        b.ball((mid[0], mid[1], mid[2] + r), r * 1.9, SNOW, (1.2, 1.2, 0.5))


def snow_pile(b):
    b.dome(0, 0, 0, 0.9, 0.5, SNOW, 9, 3)
    b.dome(0.7, 0.3, 0, 0.55, 0.3, SNOW, 8, 2)
    b.dome(-0.6, -0.35, 0, 0.45, 0.24, SNOW, 8, 2)
    b.rod((0.2, -0.3, 0.3), (0.55, -0.75, 1.15), 0.035, DARK_WOOD, 6)   # a shovel left standing in it
    b.box((0.16, -0.25, 0.22), (0.3, 0.06, 0.34), SLATE)


def haystack(b):
    b.cyl(0, 0, 0, 1.15, 1.25, 0.7, (0.84, 0.68, 0.34), 10)
    b.dome(0, 0, 0.7, 1.25, 1.35, (0.76, 0.60, 0.30), 10, 4)
    b.dome(0, 0, 1.35, 0.92, 0.78, SNOW, 10, 3)
    b.box((0, 0, 1.4), (0.1, 0.1, 2.8), DARK_WOOD)
    b.rod((-1.0, -1.0, 0), (-0.5, -0.7, 1.3), 0.035, DARK_WOOD, 6)       # pitchfork
    for dx in (-0.08, 0.0, 0.08):
        b.rod((-0.5 + dx, -0.7, 1.3), (-0.42 + dx, -0.65, 1.55), 0.015, IRON, 4)


def igloo(b):
    b.dome(0, 0, 0, 1.5, 1.3, WHITE, 12, 5)
    for z in (0.3, 0.6, 0.9):                                      # courses of snow blocks
        r = 1.5 * math.sqrt(1.0 - (z / 1.3) ** 2) + 0.02
        b.cyl(0, 0, z, r, r, 0.035, (0.80, 0.88, 0.97), 12)
    b.box((0, -1.45, 0.42), (0.95, 0.7, 0.84), WHITE)
    b.dome(0, -1.45, 0.82, 0.5, 0.2, SNOW, 8, 2)
    b.box((0, -1.82, 0.36), (0.55, 0.05, 0.7), (0.20, 0.22, 0.32))
    b.box((0.0, -1.83, 0.5), (0.3, 0.04, 0.3), GLOW)
    b.ball((0.9, -1.2, 0.14), 0.16, SNOW)
    b.box((-1.3, -1.1, 0.5), (0.06, 0.06, 1.0), DARK_WOOD)          # a little flag
    b.box((-1.12, -1.1, 0.86), (0.34, 0.03, 0.24), RED)


# ------------------------------------------------------------------ New Year decorations

def light_arch(b):
    """A candy-striped gateway with a garland, lights and a star: stand it across a path."""
    for x in (-1.8, 1.8):
        for i in range(8):
            b.box((x, 0, 0.16 + i * 0.32), (0.22, 0.22, 0.32), RED if i % 2 == 0 else WHITE)
        b.dome(x, 0, 0, 0.4, 0.18, SNOW, 8, 2)
    steps = 12
    pts = [(1.8 * math.cos(math.pi * i / steps), 0.0, 2.56 + 1.5 * math.sin(math.pi * i / steps)) for i in range(steps + 1)]
    for i in range(steps):
        b.rod(pts[i], pts[i + 1], 0.16, GREEN, 6)
        mid = [(pts[i][k] + pts[i + 1][k]) / 2.0 for k in range(3)]
        b.ball((mid[0], -0.17, mid[2] - 0.04), 0.085, LIGHTS[i % 4])
        if 2 <= i <= 9:
            b.ball((mid[0], 0, mid[2] + 0.15), 0.15, SNOW, (1.3, 1.1, 0.5))
    b.ball((0, -0.06, 4.38), 0.2, GOLD)
    for a in range(4):                                             # a simple four-point star
        ang = math.pi / 4 + a * math.pi / 2
        b.rod((0, -0.06, 4.38), (0.42 * math.cos(ang), -0.06, 4.38 + 0.42 * math.sin(ang)), 0.1, GOLD, 4, 0.01)
    for x in (-1.25, 1.25):
        b.ball((x, -0.12, 3.5), 0.2, RED)
        b.box((x, -0.12, 3.25), (0.24, 0.05, 0.3), RED)


def garland_poles(b):
    """Two poles with a sagging string of lights and pennants between them."""
    for x in (-2.2, 2.2):
        b.box((x, 0, 1.6), (0.13, 0.13, 3.2), DARK_WOOD)
        b.snowcap(x, 0, 3.2, 0.2, 0.2, 0.08)
        b.dome(x, 0, 0, 0.3, 0.14, SNOW, 8, 2)
    count = 15
    prev = None
    for i in range(count):
        t = i / (count - 1)
        x, z = -2.2 + 4.4 * t, 3.1 - 0.7 * math.sin(math.pi * t)
        if prev:
            b.rod(prev, (x, 0, z), 0.02, IRON, 4)
        prev = (x, 0, z)
        if 0 < i < count - 1:
            b.ball((x, 0, z - 0.09), 0.085, LIGHTS[i % 4])
            if i % 2 == 0:
                b.box((x, 0, z - 0.3), (0.2, 0.03, 0.26), LIGHTS[(i // 2) % 4])


def gazebo(b):
    copper = (0.30, 0.58, 0.50)
    b.cyl(0, 0, 0, 2.3, 2.3, 0.36, STONE, 8)
    b.cyl(0, 0, 0.36, 2.2, 2.2, 0.06, WOOD, 8)
    b.box((0, -2.35, 0.12), (1.2, 0.5, 0.24), STONE)
    for i in range(8):
        a = math.tau * (i + 0.5) / 8
        x, y = 2.0 * math.cos(a), 2.0 * math.sin(a)
        b.box((x, y, 1.56), (0.14, 0.14, 2.3), WHITE)
        a2 = math.tau * (i + 1.5) / 8
        x2, y2 = 2.0 * math.cos(a2), 2.0 * math.sin(a2)
        if not (y < -1.0 and y2 < -1.0):                           # the front bay stays open
            b.rod((x, y, 1.0), (x2, y2, 1.0), 0.05, WHITE, 6)
            b.rod((x, y, 0.7), (x2, y2, 0.7), 0.04, WHITE, 6)
        b.ball(((x + x2) * 0.52, (y + y2) * 0.52, 2.62), 0.11, GLOW)
    b.cyl(0, 0, 2.7, 2.7, 2.7, 0.14, WHITE, 8)
    b.cyl(0, 0, 2.84, 2.7, 0.2, 1.4, copper, 8)
    b.cyl(0, 0, 3.2, 2.1, 0.3, 1.2, SNOW, 8)
    b.ball((0, 0, 4.32), 0.2, GOLD)
    for i in range(16):
        a = math.tau * i / 16
        b.ball((2.72 * math.cos(a), 2.72 * math.sin(a), 2.66), 0.08, LIGHTS[i % 4])
    b.cyl(0, 0, 0.42, 0.5, 0.05, 1.5, GREEN, 8)                    # a little tree inside
    b.ball((0, 0, 1.95), 0.1, GOLD)


def fountain(b):
    b.cyl(0, 0, 0, 1.6, 1.6, 0.55, STONE, 12)
    b.cyl(0, 0, 0.55, 1.72, 1.72, 0.1, DARK_STONE, 12)
    b.cyl(0, 0, 0.58, 1.42, 1.42, 0.09, ICE, 12)
    for i in range(6):
        a = math.tau * i / 6
        b.ball((1.57 * math.cos(a), 1.57 * math.sin(a), 0.68), 0.26, SNOW, (1.3, 1.3, 0.4))
    b.cyl(0, 0, 0.55, 0.3, 0.2, 1.1, STONE, 8)
    b.cyl(0, 0, 1.62, 0.55, 0.85, 0.14, DARK_STONE, 10)
    b.cyl(0, 0, 1.76, 0.7, 0.7, 0.06, ICE, 10)
    for i in range(8):
        a = math.tau * i / 8
        b.cyl(0.78 * math.cos(a), 0.78 * math.sin(a), 1.2 + 0.08 * (i % 2), 0.012, 0.055, 0.44 - 0.08 * (i % 2), ICE, 5)
    b.cyl(0, 0, 1.76, 0.14, 0.1, 0.5, STONE, 8)
    b.ball((0, 0, 2.38), 0.2, GOLD)
    b.dome(0, 0, 1.8, 0.42, 0.14, SNOW, 8, 2)


def sleigh(b):
    for y in (-0.5, 0.5):
        b.box((0, y, 0.05), (2.3, 0.07, 0.08), GOLD)
        b.rod((1.15, y, 0.05), (1.5, y, 0.6), 0.04, GOLD, 6)
        b.rod((1.5, y, 0.6), (1.3, y, 0.85), 0.04, GOLD, 6)
        for x in (-0.7, 0.5):
            b.box((x, y, 0.2), (0.07, 0.07, 0.26), GOLD)
    b.box((-0.05, 0, 0.6), (1.9, 1.05, 0.55), RED)
    b.box((-0.95, 0, 1.1), (0.2, 1.05, 0.75), RED)
    b.box((0.9, 0, 0.98), (0.18, 1.05, 0.4), RED)
    b.box((-0.05, -0.535, 0.84), (1.9, 0.03, 0.08), GOLD)
    b.box((-0.05, 0.535, 0.84), (1.9, 0.03, 0.08), GOLD)
    b.snowcap(-0.95, 0, 1.47, 0.24, 1.05, 0.08)
    b.ball((-0.3, 0, 1.15), 0.5, (0.62, 0.42, 0.28), (1, 0.9, 0.9))   # the sack
    b.box((0.4, -0.15, 1.05), (0.4, 0.4, 0.36), GREEN)
    b.box((0.4, -0.15, 1.05), (0.08, 0.42, 0.38), GOLD)
    b.box((0.38, 0.28, 1.0), (0.32, 0.3, 0.26), BLUE)
    b.box((-0.3, -0.25, 1.62), (0.3, 0.3, 0.24), GOLD)
    b.box((-0.3, -0.25, 1.62), (0.32, 0.07, 0.26), RED)


def nutcracker(b):
    skin, black = (0.96, 0.80, 0.68), (0.14, 0.13, 0.17)
    b.box((0, 0, 0.1), (0.9, 0.7, 0.2), DARK_STONE)
    b.snowcap(0, 0, 0.2, 0.86, 0.66, 0.05)
    for x in (-0.16, 0.16):
        b.box((x, 0, 0.36), (0.24, 0.3, 0.24), black)
        b.box((x, 0, 0.78), (0.2, 0.22, 0.6), WHITE)
    b.box((0, 0, 1.42), (0.62, 0.4, 0.72), RED)
    b.box((0, 0, 1.12), (0.64, 0.42, 0.1), black)
    b.box((0, -0.21, 1.12), (0.14, 0.03, 0.14), GOLD)
    for z in (1.34, 1.52, 1.68):
        b.ball((0, -0.21, z), 0.045, GOLD)
    for x in (-0.4, 0.4):
        b.box((x, 0, 1.44), (0.17, 0.2, 0.62), RED)
        b.box((x, 0, 1.08), (0.15, 0.17, 0.12), skin)
        b.box((x, 0, 1.76), (0.24, 0.26, 0.08), GOLD)
    b.box((0, 0, 2.02), (0.46, 0.42, 0.46), skin)
    b.box((0, -0.22, 1.92), (0.3, 0.03, 0.1), WHITE)                # moustache and teeth
    b.box((0, -0.235, 1.83), (0.2, 0.03, 0.08), (0.56, 0.24, 0.20))
    for x in (-0.11, 0.11):
        b.box((x, -0.22, 2.08), (0.07, 0.03, 0.09), black)
    b.box((0, 0.05, 2.02), (0.5, 0.36, 0.5), WHITE)                 # hair
    b.cyl(0, 0, 2.25, 0.27, 0.27, 0.52, black, 10)
    b.cyl(0, 0, 2.27, 0.285, 0.285, 0.1, GOLD, 10)
    b.cyl(0, 0, 2.77, 0.27, 0.2, 0.08, SNOW, 10)
    b.box((0.52, 0, 1.3), (0.06, 0.06, 2.3), GOLD)                  # staff
    b.ball((0.52, 0, 2.5), 0.1, RED)


# ------------------------------------------------------------------ stalls

def _stall(b, stripe, goods):
    for x in (-1.15, 1.15):
        for y in (-0.75, 0.75):
            b.box((x, y, 1.05), (0.12, 0.12, 2.1), DARK_WOOD)
    b.box((0, 0.78, 1.0), (2.3, 0.06, 2.0), WOOD)
    b.box((0, -0.62, 0.92), (2.5, 0.55, 0.1), LIGHT_TAN)
    b.box((0, -0.86, 0.48), (2.4, 0.06, 0.86), TAN)
    for x in (-0.6, 0.0, 0.6):
        b.box((x, -0.9, 0.48), (0.05, 0.03, 0.86), DARK_WOOD)
    stripes = 8
    for i in range(stripes):
        w = 2.7 / stripes
        b.prism(-1.35 + w * (i + 0.5), 0, 2.1, w, 2.1, 0.75, stripe if i % 2 == 0 else WHITE, "x")
    b.prism(0, 0, 2.3, 2.6, 1.1, 0.62, SNOW, "x")
    for i in range(9):
        b.ball((-1.2 + 0.3 * i, -1.06, 2.02 - 0.06 * math.sin(math.pi * i / 8) * 2), 0.07, LIGHTS[i % 4])
    for i, (x, c) in enumerate(goods):
        if i % 2:
            b.cyl(x, -0.62, 0.97, 0.09, 0.09, 0.2, c, 8)
        else:
            for dx, dy, dz in ((0, 0, 0), (0.13, 0.02, 0), (0.06, -0.1, 0), (0.06, -0.03, 0.11)):
                b.ball((x + dx, -0.62 + dy, 1.04 + dz), 0.075, c)
    b.box((0.85, 0.3, 1.75), (0.14, 0.14, 0.2), GLOW)                # lanterns under the roof
    b.box((-0.85, 0.3, 1.75), (0.14, 0.14, 0.2), GLOW)


def stall_blue(b):
    _stall(b, (0.22, 0.42, 0.66), [(-0.95, ORANGE), (-0.5, WHITE), (-0.1, RED), (0.35, (0.50, 0.30, 0.20)),
                                   (0.75, GOLD), (1.0, WHITE)])


def stall_green(b):
    _stall(b, (0.20, 0.52, 0.36), [(-0.95, RED), (-0.5, (0.50, 0.30, 0.20)), (-0.1, GOLD), (0.35, WHITE),
                                   (0.75, ORANGE), (1.0, RED)])


# ------------------------------------------------------------------ on and by the water

def _ice_hut(b, color):
    for y in (-0.6, 0.6):
        b.box((0, y, 0.06), (2.1, 0.1, 0.12), DARK_WOOD)
        b.rod((1.05, y, 0.06), (1.3, y, 0.3), 0.05, DARK_WOOD, 6)
    b.box((0, 0, 1.07), (1.7, 1.5, 1.9), color)
    for x in (-0.85, 0.85):
        for y in (-0.75, 0.75):
            b.box((x, y, 1.07), (0.1, 0.1, 1.9), WHITE)
    b.gable(0, 0, 2.02, 1.7, 1.5, 0.6, IRON, "x", overhang=0.2)
    b.door(0.3, -0.75, 0.12, 0.55, 1.2, DARK_WOOD, wreath=False)
    b.window(-0.45, -0.75, 1.3, 0.4, 0.45, "front", WHITE)
    b.window(0.85, 0, 1.3, 0.4, 0.45, "right", WHITE)
    b.cyl(-0.5, 0.3, 2.2, 0.07, 0.07, 0.75, IRON, 6)
    b.cyl(-0.5, 0.3, 2.92, 0.13, 0.02, 0.12, IRON, 6)
    b.cyl(1.7, -0.6, 0.0, 0.3, 0.3, 0.03, (0.16, 0.30, 0.45), 10)     # the hole in the ice
    b.rod((1.2, -0.3, 0.0), (1.55, -0.5, 0.9), 0.025, TAN, 5)
    b.rod((1.55, -0.5, 0.9), (1.7, -0.6, 0.05), 0.012, WHITE, 3)
    b.cyl(1.2, -1.0, 0, 0.17, 0.17, 0.32, RED, 8)


def ice_hut_red(b):
    _ice_hut(b, (0.74, 0.20, 0.17))


def ice_hut_teal(b):
    _ice_hut(b, (0.22, 0.56, 0.60))


def fish_rack(b):
    """Stockfish drying on an A-frame rack, the way the northern harbours do it."""
    for x in (-1.7, 0.0, 1.7):
        b.rod((x, -0.95, 0), (x, 0, 2.5), 0.06, WOOD, 6)
        b.rod((x, 0.95, 0), (x, 0, 2.5), 0.06, WOOD, 6)
    fish = (0.84, 0.76, 0.58)
    for z, y in ((2.5, 0.0), (1.8, 0.27), (1.8, -0.27), (1.15, 0.52), (1.15, -0.52)):
        b.rod((-1.9, y, z), (1.9, y, z), 0.045, DARK_WOOD, 6)
        for i in range(11):
            x = -1.65 + i * 0.33
            b.box((x, y, z - 0.25), (0.08, 0.05, 0.38), fish if i % 3 else (0.74, 0.66, 0.50))
    b.snowcap(0, 0, 2.54, 3.8, 0.18, 0.07)


def fishing_boat(b):
    navy = (0.16, 0.30, 0.46)
    b.hull(4.6, 1.7, 0.8, navy)
    b.hull(4.66, 1.76, 0.12, WHITE, 0.8)
    b.box((-0.2, 0, 0.9), (3.4, 1.3, 0.08), TAN)
    b.box((-1.0, 0, 1.45), (1.3, 1.0, 1.05), WHITE)
    b.box((-1.0, 0, 2.02), (1.5, 1.2, 0.1), RED)
    b.snowcap(-1.0, 0, 2.07, 1.4, 1.1, 0.08)
    b.window(-1.0, -0.5, 1.55, 0.7, 0.4, "front", navy)
    b.window(-0.35, 0, 1.55, 0.6, 0.4, "right", navy)
    b.box((0.6, 0, 2.2), (0.09, 0.09, 2.5), DARK_WOOD)               # mast
    for i in range(7):
        t = i / 6.0
        b.ball((0.6 + 1.6 * t, 0, 3.4 - 2.3 * t - 0.25 * math.sin(math.pi * t)), 0.075, LIGHTS[i % 4])
        b.ball((0.6 - 1.5 * t, 0, 3.4 - 1.3 * t - 0.2 * math.sin(math.pi * t)), 0.075, LIGHTS[(i + 2) % 4])
    b.box((1.1, 0.2, 1.12), (0.5, 0.5, 0.4), LIGHT_TAN)
    b.box((1.1, -0.35, 1.07), (0.4, 0.4, 0.3), TAN)
    for i, x in enumerate((-1.6, -0.4, 0.8)):
        b.ball((x, -0.9, 0.62), 0.16, ORANGE if i % 2 == 0 else RED)
    b.box((-2.0, 0, 1.25), (0.06, 0.06, 0.7), DARK_WOOD)
    b.box((-1.82, 0, 1.45), (0.3, 0.03, 0.2), RED)


def buoy_pile(b):
    b.box((-0.4, 0.1, 0.28), (0.7, 0.6, 0.56), TAN)
    for x in (-0.74, -0.4, -0.06):
        b.box((x, -0.21, 0.28), (0.04, 0.03, 0.56), DARK_WOOD)
    b.dome(0.45, 0.15, 0, 0.55, 0.3, (0.20, 0.46, 0.42), 9, 2)          # a heap of net
    for x, y, z, c in ((0.3, -0.35, 0.2, ORANGE), (0.7, -0.15, 0.2, RED), (0.52, 0.2, 0.4, ORANGE),
                       (-0.4, 0.1, 0.74, RED), (-0.6, -0.42, 0.18, (0.98, 0.82, 0.25))):
        b.ball((x, y, z), 0.19, c)
        b.cyl(x, y, z + 0.14, 0.04, 0.04, 0.12, WHITE, 5)
    b.rod((-0.9, 0.5, 0), (-0.95, 0.45, 1.5), 0.04, DARK_WOOD, 6)       # an oar
    b.box((-0.95, 0.45, 1.6), (0.18, 0.04, 0.4), WOOD)
    b.snowcap(-0.4, 0.1, 0.56, 0.3, 0.56, 0.06)


# ------------------------------------------------------------------ highland yard

def beehives(b):
    b.box((0, 0, 0.22), (3.3, 0.6, 0.08), WOOD)
    for x in (-1.5, 0.0, 1.5):
        b.box((x, 0, 0.1), (0.1, 0.5, 0.2), DARK_WOOD)
    for i, c in enumerate(((0.95, 0.78, 0.30), (0.36, 0.58, 0.82), WHITE, (0.40, 0.66, 0.46), (0.86, 0.36, 0.30))):
        x = -1.3 + i * 0.65
        b.box((x, 0, 0.56), (0.5, 0.5, 0.6), c)
        b.box((x, -0.26, 0.34), (0.2, 0.03, 0.05), IRON)
        b.box((x, 0, 0.9), (0.58, 0.58, 0.08), DARK_WOOD)
        b.snowcap(x, 0, 0.94, 0.54, 0.54, 0.1)


def cesme(b):
    """A village fountain: a stone slab with a spout over a trough."""
    b.box((0, 0.3, 0.9), (1.9, 0.45, 1.8), STONE)
    b.rod((-0.95, 0.3, 1.8), (0.95, 0.3, 1.8), 0.3, STONE, 8)
    b.box((0, 0.06, 1.2), (0.9, 0.05, 0.9), DARK_STONE)
    b.rod((0, 0.06, 1.65), (0, 0.11, 1.65), 0.45, DARK_STONE, 10)
    b.rod((0, 0.05, 1.05), (0, -0.3, 1.0), 0.05, GOLD, 6)
    b.box((0, -0.3, 0.72), (0.05, 0.05, 0.55), ICE)                  # the frozen trickle
    b.box((0, -0.45, 0.25), (2.1, 0.95, 0.5), DARK_STONE)
    b.box((0, -0.45, 0.48), (1.8, 0.7, 0.06), ICE)
    b.dome(0, 0.3, 2.08, 0.8, 0.16, SNOW, 8, 2)
    b.snowcap(-0.8, -0.45, 0.5, 0.4, 0.9, 0.08)
    b.cyl(1.35, -0.3, 0, 0.2, 0.24, 0.45, (0.72, 0.45, 0.30), 8)       # copper jugs
    b.cyl(1.35, -0.3, 0.45, 0.12, 0.09, 0.2, (0.72, 0.45, 0.30), 8)


PROP_PRESETS = {f.__name__: f for f in (
    fence, stone_wall, rink_fence, log_pile, barrels, crates, sled, brazier, well, signpost, lantern, table_set, ski_rack,
    bush_snowy, rock_snowy, bare_tree, snow_pile, haystack, igloo,
    light_arch, garland_poles, gazebo, fountain, sleigh, nutcracker, stall_blue, stall_green,
    ice_hut_red, ice_hut_teal, fish_rack, fishing_boat, buoy_pile, beehives, cesme,
)}
