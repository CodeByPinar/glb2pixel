"""More buildings for the winter towns, drawn on a make_building.Builder (metres, z = 0, facing -Y):
cottages, shops, a town hall, a chapel, mills, a smithy, harbour buildings, highland houses.
make_building.py lists them with the rest. Everything here comes from code: the output is CC0.
"""
import math

from town_parts import (BRICK, CREAM, DARK_STONE, DARK_WOOD, FLAME, GLOW, GOLD, GREEN, ICE, IRON, LIGHT_TAN, LIGHTS, ORANGE,
                        RED, SLATE, SNOW, STONE, TAN, WHITE, WOOD, rail, stilts, tone)

NAVY = (0.20, 0.36, 0.52)
SILVER = (0.76, 0.80, 0.86)


def _firewood(b, x, y, rows=3, first=4, along_y=True):
    """A small stack of split logs against a wall."""
    for i in range(rows):
        for j in range(first - i):
            d = j * 0.24 + i * 0.12
            a = (x + d, y - 0.2, 0.12 + i * 0.21) if along_y else (x - 0.2, y + d, 0.12 + i * 0.21)
            c = (x + d, y + 0.2, 0.12 + i * 0.21) if along_y else (x + 0.2, y + d, 0.12 + i * 0.21)
            b.rod(a, c, 0.11, LIGHT_TAN if (i + j) % 2 else WOOD, 6)


def _ring(b, x, y, z, r, color, thick=0.06, count=12):
    """A wheel rim standing in the plane x = const."""
    for k in range(count):
        a0, a1 = math.tau * k / count, math.tau * (k + 1) / count
        b.rod((x, y + r * math.cos(a0), z + r * math.sin(a0)), (x, y + r * math.cos(a1), z + r * math.sin(a1)), thick, color, 5)


# ------------------------------------------------------------------ cottages

def _cottage(b, wall, roof, style="plank_h", shutters=None, door=DARK_WOOD):
    b.shutters = shutters
    b.wall((0, 0, 0.2), (3.9, 3.5, 0.4), STONE, "stone")
    b.wall((0, 0, 1.5), (3.6, 3.2, 2.2), wall, style)
    if style != "log":
        b.corners(0, 0, 3.6, 3.2, 0.4, 2.2, WHITE if style.startswith("plank") else tone(wall, 0.78), 0.13)
    b.gable(0, 0, 2.6, 3.6, 3.2, 1.7, roof, "y", overhang=0.32, trim=WHITE)
    b.window(0, -1.62, 3.15, 0.45, 0.5, "front", WHITE, shutters=None)       # attic
    b.window(-0.9, -1.62, 1.6, 0.55, 0.7, "front", WHITE)
    b.flower_box(-0.9, -1.62, 1.1, 0.8)
    b.window(1.82, 0, 1.6, 0.55, 0.7, "right", WHITE)
    b.window(-1.82, 0, 1.6, 0.55, 0.7, "left", WHITE)
    b.window(0, 1.62, 1.6, 0.55, 0.7, "back", WHITE)
    b.door(0.85, -1.6, 0.4, 0.65, 1.3, door)
    b.chimney(-0.9, 0.5, 3.4, 1.2)
    b.garland(-1.7, 1.7, -1.72, 2.52, 3)
    _firewood(b, 2.05, 0.9, 3, 3, along_y=False)


def cottage_red(b):
    _cottage(b, (0.72, 0.17, 0.15), SLATE, "plank_v", None, WHITE)


def cottage_blue(b):
    _cottage(b, (0.36, 0.52, 0.72), (0.34, 0.26, 0.26), "plank_h", (0.92, 0.90, 0.84), (0.60, 0.22, 0.20))


def cottage_log(b):
    _cottage(b, (0.52, 0.34, 0.22), (0.34, 0.26, 0.24), "log", (0.62, 0.20, 0.18), DARK_WOOD)


def cottage_stone(b):
    _cottage(b, (0.80, 0.77, 0.72), (0.52, 0.28, 0.22), "stone", (0.24, 0.42, 0.32), (0.24, 0.42, 0.32))


# ------------------------------------------------------------------ old-town shops and landmarks

def bakery(b):
    wall, roof = (0.93, 0.84, 0.66), (0.58, 0.27, 0.20)
    b.shutters = (0.56, 0.24, 0.20)
    b.wall((0, 0, 0.15), (5.0, 4.4, 0.3), STONE, "stone")
    b.wall((0, 0, 1.5), (4.6, 4.0, 2.4), wall)
    b.wall((0, 0, 3.7), (4.8, 4.2, 2.0), wall)
    b.frame(0, 0, 4.8, 4.2, 2.7, 2.0, 4, 3)
    b.gable(0, 0, 4.7, 4.8, 4.2, 2.0, roof, "x", overhang=0.35, trim=DARK_WOOD)
    b.box((0, -1.6, 5.3), (1.1, 1.2, 0.9), wall)                      # dormer
    b.gable(0, -1.6, 5.75, 1.1, 1.2, 0.6, roof, "y", overhang=0.15, icicles=False)
    b.window(0, -2.2, 5.3, 0.5, 0.5, "front", DARK_WOOD, shutters=None, sill=False)
    b.box((-0.8, -2.03, 1.35), (2.2, 0.06, 1.4), GLOW)                # the shop window
    for dx in (-0.73, 0.0, 0.73):
        b.box((-0.8 + dx, -2.06, 1.35), (0.06, 0.05, 1.4), DARK_WOOD)
    b.box((-0.8, -2.06, 1.7), (2.2, 0.05, 0.06), DARK_WOOD)
    b.box((-0.8, -2.14, 0.6), (2.4, 0.24, 0.1), WOOD)
    for i in range(6):                                                # loaves on the shelf
        b.ball((-1.7 + i * 0.36, -2.16, 0.76), 0.14, (0.84, 0.60, 0.30) if i % 2 else (0.74, 0.48, 0.24), (1.2, 0.8, 0.8))
    for i in range(4):
        b.ball((-1.5 + i * 0.46, -2.1, 1.1), 0.11, (0.90, 0.70, 0.40), (1, 0.6, 1))
    b.awning(-0.8, -2.0, 2.25, 2.6, 0.9, colors=((0.90, 0.48, 0.20), WHITE))
    b.door(1.5, -2.0, 0.3, 0.7, 1.35, (0.46, 0.26, 0.18))
    b.sign(2.12, -2.0, 2.6, color=DARK_WOOD, mark=(0.90, 0.70, 0.40))
    b.windows(0, 0, 4.8, 4.2, 3.75, 3, 2, 0.5, 0.7)
    for x in (-1.6, 0.0, 1.6):
        b.flower_box(x, -2.1, 3.22, 0.7)
    for x, y in ((0.75, -2.45), (0.95, -2.75)):                       # flour sacks by the door
        b.ball((x, y, 0.5), 0.26, (0.90, 0.86, 0.76), (1, 1, 1.1))
    b.chimney(1.5, 1.0, 5.3, 2.0)
    b.chimney(-1.6, 0.6, 5.6, 1.2)
    b.string_lights(-2.3, 2.3, -2.2, 2.66, 11)


def toy_shop(b):
    teal, roof = (0.24, 0.60, 0.62), (0.72, 0.24, 0.26)
    b.shutters = (0.95, 0.78, 0.30)
    b.wall((0, 0, 0.15), (4.4, 4.2, 0.3), STONE, "stone")
    b.wall((0, 0, 1.5), (4.0, 3.8, 2.4), teal, "plank_h")
    b.wall((0, 0, 3.6), (4.0, 3.8, 1.8), teal, "plank_h")
    b.corners(0, 0, 4.0, 3.8, 0.3, 4.2, WHITE)
    b.box((0, 0, 2.72), (4.1, 3.9, 0.12), WHITE)
    b.gable(0, 0, 4.5, 4.0, 3.8, 2.2, roof, "y", overhang=0.3, trim=WHITE)
    b.window(0, -1.92, 5.25, 0.6, 0.6, "front", WHITE, shutters=None)
    b.ball((0, -2.0, 6.15), 0.16, GOLD)                               # a star in the gable
    for k in range(5):
        a = math.pi / 2 + math.tau * k / 5
        b.rod((0, -2.0, 6.15), (0.34 * math.cos(a), -2.0, 6.15 + 0.34 * math.sin(a)), 0.09, GOLD, 4, 0.01)
    b.box((-0.7, -2.15, 1.35), (2.0, 0.5, 1.5), WHITE)                # the bay full of toys
    b.box((-0.7, -2.42, 1.4), (1.7, 0.05, 1.1), GLOW)
    for dx in (-0.57, 0.0, 0.57):
        b.box((-0.7 + dx, -2.45, 1.4), (0.05, 0.04, 1.1), WHITE)
    for i in range(6):
        b.box((-1.4 + i * 0.28, -2.46, 1.0 + 0.1 * (i % 2)), (0.2, 0.05, 0.2 + 0.1 * (i % 2)), LIGHTS[i % 4])
    for i in range(3):
        b.ball((-1.2 + i * 0.5, -2.47, 1.55), 0.1, LIGHTS[(i + 1) % 4])
    b.gable(-0.7, -2.15, 2.1, 2.0, 0.5, 0.4, roof, "x", overhang=0.1, icicles=False)
    b.door(1.2, -1.9, 0.3, 0.7, 1.35, RED, lantern=False)
    for x in (0.7, 1.7):                                              # candy-striped posts by the door
        for i in range(6):
            b.box((x, -2.02, 0.42 + i * 0.26), (0.14, 0.14, 0.26), RED if i % 2 == 0 else WHITE)
        b.ball((x, -2.02, 2.05), 0.12, GOLD)
    b.windows(0, 0, 4.0, 3.8, 3.6, 2, 2, 0.55, 0.7, WHITE)
    b.sign(-1.92, -1.9, 2.95, color=RED, mark=GOLD)
    b.box((-1.9, -2.7, 0.3), (0.6, 0.6, 0.6), GREEN)                  # big presents outside
    b.box((-1.9, -2.7, 0.3), (0.62, 0.12, 0.62), GOLD)
    b.box((-1.3, -2.8, 0.2), (0.4, 0.4, 0.4), RED)
    b.box((-1.3, -2.8, 0.2), (0.1, 0.42, 0.42), WHITE)
    b.chimney(1.0, 0.6, 5.4, 1.3)
    b.string_lights(-1.9, 1.9, -2.0, 2.76, 9)
    b.garland(-1.9, 1.9, -2.0, 4.45, 3)


def town_hall(b):
    wall, roof = (0.92, 0.86, 0.72), (0.34, 0.38, 0.50)
    dark = (0.20, 0.18, 0.24)
    b.wall((0, 0, 0.2), (6.8, 5.2, 0.4), DARK_STONE, "stone")
    for i in range(3):                                                # steps
        b.box((0, -2.75 - i * 0.26, 0.32 - i * 0.12), (2.6, 0.3, 0.12), STONE)
        b.snowcap(0, -2.84 - i * 0.26, 0.38 - i * 0.12, 2.5, 0.1, 0.04)
    b.wall((0, 0, 2.0), (6.4, 4.8, 3.2), tone(wall, 0.9), "stone")
    for x in (-2.1, 0.0, 2.1):                                        # an arcade: lit halls, the door in the middle
        inside = WOOD if x == 0 else GLOW
        b.box((x, -2.42, 1.5), (1.2, 0.06, 2.2), inside)
        b.rod((x, -2.38, 2.6), (x, -2.45, 2.6), 0.6, inside, 12)
        b.box((x, -2.45, 1.5), (0.06, 0.04, 2.2), dark if x else tone(WOOD, 0.6))
        for s in (-1, 1):
            b.box((x + s * 0.68, -2.46, 1.5), (0.18, 0.1, 2.2), STONE)
        b.box((x, -2.47, 3.28), (0.3, 0.1, 0.26), STONE)              # keystone
    b.box((0, 0, 3.7), (6.6, 5.0, 0.2), STONE)                        # cornice
    b.wall((0, 0, 5.2), (6.4, 4.8, 2.8), wall)
    b.corners(0, 0, 6.4, 4.8, 0.4, 6.2, tone(wall, 0.76), 0.3)
    b.windows(0, 0, 6.4, 4.8, 5.2, 4, 2, 0.6, 1.2, STONE, shutters=None)
    b.box((0, -2.75, 3.86), (2.4, 0.7, 0.12), STONE)                  # balcony over the door
    rail(b, -1.2, 1.2, -3.05, 3.92, 5, color=STONE)
    for x in (-0.7, 0.7):                                             # banners
        b.box((x, -3.1, 3.3), (0.5, 0.04, 1.0), RED)
        b.box((x, -3.12, 3.3), (0.2, 0.03, 0.3), GOLD)
    b.box((0, 0, 6.7), (6.7, 5.1, 0.22), STONE)
    b.hip(0, 0, 6.8, 6.4, 4.8, 2.2, roof, top=0.3, overhang=0.35)
    b.wall((0, 0, 9.6), (1.5, 1.5, 1.4), wall)                        # clock turret
    b.rod((0, -0.75, 9.7), (0, -0.8, 9.7), 0.5, GOLD, 12)
    b.rod((0, -0.75, 9.7), (0, -0.83, 9.7), 0.42, WHITE, 12)
    b.box((0, -0.86, 9.84), (0.07, 0.04, 0.34), dark)
    b.box((0.12, -0.86, 9.7), (0.26, 0.04, 0.07), dark)
    b.hip(0, 0, 10.3, 1.5, 1.5, 1.5, roof, top=0.0, overhang=0.22, icicles=False)
    b.ball((0, 0, 11.9), 0.13, GOLD)
    b.box((0, 0, 12.3), (0.05, 0.05, 0.8), IRON)
    b.box((0.25, 0, 12.5), (0.5, 0.03, 0.3), RED)
    for x in (-1.1, 1.1):                                             # lamps on posts by the steps
        b.box((x * 1.5, -3.0, 0.9), (0.1, 0.1, 1.8), IRON)
        b.ball((x * 1.5, -3.0, 1.95), 0.2, GLOW)
    b.garland(-3.0, 3.0, -2.52, 3.58, 5)
    b.string_lights(-3.1, 3.1, -2.56, 6.56, 15)
    b.chimney(2.2, 1.2, 8.0, 1.2)


def chapel_white(b):
    roof = (0.26, 0.28, 0.34)
    b.wall((0, 0.4, 0.15), (4.2, 5.0, 0.3), STONE, "stone")
    b.wall((0, 0.4, 1.9), (3.8, 4.6, 3.2), WHITE, "plank_h")
    b.corners(0, 0.4, 3.8, 4.6, 0.3, 3.2, tone(WHITE, 0.84))
    b.gable(0, 0.4, 3.5, 3.8, 4.6, 2.2, roof, "y", overhang=0.3, trim=WHITE)
    for y in (-0.6, 0.9, 2.1):                                        # tall side windows
        b.window(1.92, y, 2.0, 0.5, 1.4, "right", SLATE, shutters=None)
        b.window(-1.92, y, 2.0, 0.5, 1.4, "left", SLATE, shutters=None)
    b.window(0, 2.72, 2.4, 0.7, 1.4, "back", SLATE, shutters=None)
    b.wall((0, -2.4, 3.0), (1.9, 1.9, 6.0), WHITE, "plank_h")         # the tower
    b.corners(0, -2.4, 1.9, 1.9, 0.0, 6.0, tone(WHITE, 0.84))
    b.box((0, -2.4, 4.4), (2.0, 2.0, 0.12), tone(WHITE, 0.84))
    b.door(0, -3.36, 0.0, 0.8, 1.6, (0.50, 0.24, 0.18))
    b.rod((0, -3.34, 2.7), (0, -3.4, 2.7), 0.36, GLOW, 12)            # a round window
    b.box((0, -3.42, 2.7), (0.72, 0.03, 0.05), SLATE)
    b.box((0, -3.42, 2.7), (0.05, 0.03, 0.72), SLATE)
    for (nx, ny) in ((0, -1), (0, 1), (-1, 0), (1, 0)):               # belfry louvres
        for k in range(4):
            size = (0.8, 0.05, 0.1) if ny else (0.05, 0.8, 0.1)
            b.box((nx * 0.97, -2.4 + ny * 0.97, 4.9 + k * 0.22), size, SLATE)
    b.hip(0, -2.4, 6.0, 1.9, 1.9, 3.2, roof, top=0.0, overhang=0.2)
    b.ball((0, -2.4, 9.3), 0.13, GOLD)
    b.box((0, -2.4, 9.75), (0.07, 0.07, 0.7), GOLD)
    b.box((0, -2.4, 9.85), (0.4, 0.07, 0.07), GOLD)
    b.garland(-0.9, 0.9, -3.42, 2.05, 2)
    b.string_lights(-1.9, 1.9, -1.95, 3.45, 9)


def windmill(b):
    stone = (0.80, 0.76, 0.70)
    b.cyl(0, 0, 0, 2.1, 2.05, 0.4, DARK_STONE, 12)
    b.cyl(0, 0, 0.4, 2.0, 1.45, 5.2, stone, 12)
    for k in range(34):                                               # stones standing out of the wall
        a, zz = b.rng.uniform(0, math.tau), b.rng.uniform(0.7, 5.3)
        r = 2.0 - (zz - 0.4) / 5.2 * 0.55 - 0.1
        b.box((r * math.cos(a), r * math.sin(a), zz), (0.34, 0.34, 0.2), tone(stone, 0.8 if k % 3 else 1.12))
    for zz in (2.2, 4.0):
        r = 2.0 - (zz - 0.4) / 5.2 * 0.55 + 0.03
        b.cyl(0, 0, zz, r, r - 0.01, 0.1, tone(stone, 0.72), 12)
    b.cyl(0, 0, 5.6, 1.62, 1.62, 0.25, DARK_WOOD, 12)                 # the cap
    b.dome(0, 0, 5.85, 1.6, 1.3, (0.45, 0.25, 0.20), 12, 4)
    b.dome(0, 0, 6.55, 1.05, 0.72, SNOW, 12, 3)
    b.rod((0, -1.2, 5.95), (0, -2.15, 5.95), 0.14, DARK_WOOD, 8)      # the axle and four sails
    for k in range(4):
        a = math.pi / 4 + k * math.pi / 2
        ca, sa = math.cos(a), math.sin(a)
        px, pz = -sa, ca                                             # across the arm
        b.rod((0, -2.05, 5.95), (3.0 * ca, -2.05, 5.95 + 3.0 * sa), 0.06, DARK_WOOD, 5)
        b.quad([(0.7 * ca, -2.08, 5.95 + 0.7 * sa), (3.0 * ca, -2.08, 5.95 + 3.0 * sa),
                (3.0 * ca + 0.7 * px, -2.08, 5.95 + 3.0 * sa + 0.7 * pz), (0.7 * ca + 0.7 * px, -2.08, 5.95 + 0.7 * sa + 0.7 * pz)],
               CREAM, (0, -1, 0))
        for i in range(5):                                            # lattice bars
            d = 0.7 + i * 0.575
            b.rod((d * ca, -2.1, 5.95 + d * sa), (d * ca + 0.7 * px, -2.1, 5.95 + d * sa + 0.7 * pz), 0.03, DARK_WOOD, 4)
        b.rod((0.7 * ca + 0.7 * px, -2.1, 5.95 + 0.7 * sa + 0.7 * pz), (3.0 * ca + 0.7 * px, -2.1, 5.95 + 3.0 * sa + 0.7 * pz), 0.03, DARK_WOOD, 4)
        b.ball((3.0 * ca, -2.1, 5.95 + 3.0 * sa), 0.1, LIGHTS[k])
    b.ball((0, -2.2, 5.95), 0.2, GOLD)
    b.door(0, -1.96, 0.4, 0.8, 1.5, (0.24, 0.42, 0.32))
    b.window(0, -1.7, 3.3, 0.45, 0.6, "front", DARK_WOOD, shutters=(0.24, 0.42, 0.32))
    b.window(1.8, 0, 2.2, 0.45, 0.6, "right", DARK_WOOD, shutters=(0.24, 0.42, 0.32))
    b.window(-1.6, 0, 4.2, 0.4, 0.5, "left", DARK_WOOD, shutters=None)
    for x, y in ((1.3, -2.0), (1.7, -1.7), (1.5, -2.4)):              # sacks of flour
        b.ball((x, y, 0.3), 0.28, (0.90, 0.86, 0.76), (1, 1, 1.15))
    b.garland(-1.0, 1.0, -2.0, 2.2, 2)


def smithy(b):
    roof = (0.30, 0.28, 0.30)
    b.wall((0.7, 0.5, 1.3), (3.2, 2.8, 2.6), STONE, "stone")          # the closed room
    for x, y in ((-2.1, -1.7), (-2.1, 1.7), (2.1, -1.7), (0.0, -1.7)):   # posts of the open forge
        b.box((x, y, 1.3), (0.2, 0.2, 2.6), DARK_WOOD)
    b.box((0, -1.7, 2.5), (4.4, 0.16, 0.2), DARK_WOOD)
    b.box((-2.1, 0, 2.5), (0.16, 3.6, 0.2), DARK_WOOD)
    b.gable(0, 0, 2.6, 4.6, 3.8, 1.5, roof, "x", overhang=0.3, trim=DARK_WOOD)
    b.wall((-1.4, 0.8, 0.5), (1.1, 1.1, 1.0), BRICK, "brick")         # the hearth
    b.ball((-1.4, 0.7, 1.08), 0.3, FLAME, (1, 1, 0.8))
    b.ball((-1.35, 0.65, 1.26), 0.17, GLOW, (1, 1, 1.4))
    b.pyramid(-1.4, 0.8, 1.7, 1.3, 1.3, 0.9, IRON, 0.4)
    b.box((-1.3, -0.9, 0.3), (0.36, 0.36, 0.6), DARK_WOOD)            # anvil on a stump
    b.box((-1.3, -0.9, 0.7), (0.6, 0.22, 0.2), IRON)
    b.box((-0.95, -0.9, 0.74), (0.2, 0.12, 0.1), IRON)
    b.cyl(-0.3, -1.2, 0, 0.3, 0.3, 0.7, WOOD, 10)                     # quenching barrel
    b.cyl(-0.3, -1.2, 0.7, 0.26, 0.26, 0.03, ICE, 10)
    for i in range(4):                                                # tools on the wall
        b.rod((-0.7 + i * 0.22, -0.92, 1.2), (-0.7 + i * 0.22, -0.92, 2.0), 0.03, IRON, 4)
    _ring(b, 2.5, -0.6, 0.62, 0.6, DARK_WOOD, 0.05)                   # a cartwheel leaning on the side
    for k in range(4):
        a = math.pi * k / 4
        b.rod((2.5, -0.6 + 0.6 * math.cos(a), 0.62 + 0.6 * math.sin(a)), (2.5, -0.6 - 0.6 * math.cos(a), 0.62 - 0.6 * math.sin(a)), 0.03, DARK_WOOD, 4)
    b.door(1.2, -0.9, 0.0, 0.7, 1.3, DARK_WOOD, wreath=False)
    b.window(2.32, 0.6, 1.5, 0.5, 0.6, "right", DARK_WOOD, shutters=None)
    b.sign(2.0, -1.75, 2.0, color=DARK_WOOD, mark=IRON)
    b.chimney(-1.4, 0.9, 3.2, 1.9)
    _firewood(b, 0.3, 2.2, 3, 5)
    b.string_lights(-2.0, 2.0, -1.8, 2.42, 9)


# ------------------------------------------------------------------ Nordic harbour

def rorbu_small(b):
    red = (0.72, 0.16, 0.14)
    b.wall((0, 0, 0.12), (3.4, 2.9, 0.24), STONE, "stone")
    b.wall((0, 0, 1.24), (3.1, 2.6, 2.0), red, "plank_v")
    b.corners(0, 0, 3.1, 2.6, 0.24, 2.0, WHITE, 0.12)
    b.gable(0, 0, 2.24, 3.1, 2.6, 1.15, SLATE, "y", overhang=0.3, trim=WHITE)
    b.window(0, -1.32, 2.6, 0.4, 0.42, "front", WHITE, shutters=None, sill=False)
    b.window(-0.85, -1.3, 1.4, 0.5, 0.6, "front", WHITE)
    b.window(1.57, 0, 1.4, 0.5, 0.6, "right", WHITE)
    b.window(-1.57, 0, 1.4, 0.5, 0.6, "left", WHITE)
    b.door(0.6, -1.3, 0.24, 0.65, 1.25, WHITE, frame=tone(red, 0.6))
    b.chimney(-0.7, 0.5, 2.7, 0.9)
    b.box((-1.2, -1.55, 0.5), (0.5, 0.4, 0.5), LIGHT_TAN)
    b.ball((-1.2, -1.55, 0.92), 0.17, ORANGE)
    for i in range(4):                                                # fish drying on the wall
        b.box((1.0 + i * 0.16, -1.34, 1.75), (0.07, 0.04, 0.3), (0.84, 0.76, 0.58))
    b.string_lights(-1.5, 1.5, -1.36, 2.2, 7)


def sjohus(b):
    """A tall quayside warehouse on stilts with a hoist in the gable."""
    red = (0.66, 0.15, 0.13)
    stilts(b, (-2.7, -0.9, 0.9, 2.7), (-1.9, 0, 1.9), 1.1)
    b.box((0, 0, 1.17), (6.4, 4.8, 0.14), WOOD)
    for i in range(12):
        b.box((-3.0 + i * 0.55, 0, 1.245), (0.03, 4.8, 0.02), DARK_WOOD)
    b.wall((0, 0.2, 2.39), (5.8, 4.0, 2.3), red, "plank_v")
    b.wall((0, 0.2, 4.69), (5.8, 4.0, 2.3), red, "plank_v")
    b.corners(0, 0.2, 5.8, 4.0, 1.24, 4.6, WHITE)
    b.box((0, 0.2, 3.54), (5.86, 4.06, 0.12), WHITE)
    b.gable(0, 0.2, 5.84, 5.8, 4.0, 2.2, (0.26, 0.26, 0.31), "y", overhang=0.3, trim=WHITE)
    for z in (1.3, 3.7):                                              # loading doors, one above the other
        b.box((0, -1.83, z + 0.85), (1.3, 0.06, 1.6), WOOD)
        b.box((0, -1.86, z + 0.85), (0.07, 0.04, 1.6), DARK_WOOD)
        b.rod((-0.6, -1.87, z + 0.15), (-0.05, -1.87, z + 1.55), 0.035, DARK_WOOD, 4)
        b.rod((0.6, -1.87, z + 0.15), (0.05, -1.87, z + 1.55), 0.035, DARK_WOOD, 4)
        b.box((0, -1.86, z + 1.7), (1.5, 0.05, 0.12), WHITE)
    b.rod((0, -1.6, 6.9), (0, -2.9, 6.9), 0.07, DARK_WOOD, 6)          # hoist beam with a crate on the rope
    b.box((0, -2.8, 6.4), (0.03, 0.03, 1.0), IRON)
    b.box((0, -2.8, 5.75), (0.4, 0.4, 0.4), LIGHT_TAN)
    b.window(0, -1.82, 6.5, 0.5, 0.5, "front", WHITE, sill=False)
    for x in (-1.9, 1.9):
        b.window(x, -1.82, 2.5, 0.55, 0.7, "front", WHITE)
        b.window(x, -1.82, 4.8, 0.55, 0.7, "front", WHITE)
    b.windows(0, 0.2, 5.8, 4.0, 2.5, 3, 2, 0.55, 0.7, WHITE, sides=("back", "left", "right"))
    b.windows(0, 0.2, 5.8, 4.0, 4.8, 3, 2, 0.55, 0.7, WHITE, sides=("back", "left", "right"))
    rail(b, -3.1, 3.1, -2.36, 1.24, 9)
    for x, y in ((2.5, -2.0), (2.75, -1.5)):
        b.cyl(x, y, 1.24, 0.28, 0.28, 0.7, WOOD, 10)
        b.cyl(x, y, 1.5, 0.29, 0.29, 0.06, IRON, 10)
        b.cyl(x, y, 1.94, 0.29, 0.29, 0.06, SNOW, 10)
    for i in range(4):                                                # buoys along the wall
        b.ball((-2.6 + i * 0.36, -1.84, 1.6), 0.15, ORANGE if i % 2 else RED)
    b.string_lights(-2.8, 2.8, -1.9, 5.8, 13)


def fish_hall(b):
    red = (0.80, 0.20, 0.18)
    b.wall((0, 0, 0.2), (6.6, 4.6, 0.4), STONE, "stone")
    b.wall((0, 0.7, 1.8), (6.2, 2.8, 2.8), WHITE, "plank_h")          # the hall behind the open front
    b.corners(0, 0.7, 6.2, 2.8, 0.4, 2.8, tone(WHITE, 0.84))
    for x in (-3.0, -1.0, 1.0, 3.0):
        b.box((x, -1.9, 1.8), (0.18, 0.18, 2.8), WHITE)
        b.rod((x, -1.9, 2.7), (x + (0.5 if x < 3 else -0.5), -1.9, 3.15), 0.04, WHITE, 4)
    b.box((0, -1.9, 3.14), (6.3, 0.16, 0.16), WHITE)
    b.gable(0, 0, 3.2, 6.2, 4.2, 1.6, red, "x", overhang=0.3, trim=WHITE)
    for x in (-2.0, 0.0, 2.0):                                        # counters of fish on ice
        b.box((x, -1.3, 0.85), (1.6, 0.8, 0.9), TAN)
        for dx in (-0.5, 0.0, 0.5):
            b.box((x + dx, -1.71, 0.85), (0.05, 0.03, 0.9), DARK_WOOD)
        b.box((x, -1.3, 1.34), (1.5, 0.7, 0.1), ICE)
        for i in range(5):
            b.box((x - 0.56 + i * 0.28, -1.3 - 0.08 * (i % 2), 1.42), (0.2, 0.42, 0.07), SILVER if i % 3 else (0.92, 0.52, 0.42))
        b.box((x, -0.6, 2.7), (0.2, 0.2, 0.22), GLOW)                 # a lamp over each
        b.box((x, -0.6, 2.84), (0.26, 0.26, 0.05), IRON)
    b.box((0, -2.26, 3.62), (2.6, 0.08, 0.66), WHITE)                 # the sign: a blue fish
    b.box((-0.15, -2.31, 3.62), (1.3, 0.04, 0.3), NAVY)
    b.box((0.72, -2.31, 3.62), (0.3, 0.04, 0.46), NAVY)
    b.snowcap(0, -2.26, 3.95, 2.6, 0.12, 0.07)
    b.windows(0, 0.7, 6.2, 2.8, 2.0, 3, 1, 0.55, 0.7, SLATE, sides=("back", "left", "right"), shutters=NAVY)
    for x, y in ((-2.9, -2.5), (-2.55, -2.2), (2.8, -2.4)):
        b.cyl(x, y, 0.4, 0.26, 0.26, 0.62, WOOD, 10)
        b.cyl(x, y, 1.02, 0.27, 0.27, 0.05, SNOW, 10)
    b.box((3.0, -1.2, 0.68), (0.6, 0.5, 0.56), LIGHT_TAN)
    for i in range(9):                                                # floats strung under the eave
        b.ball((-2.8 + i * 0.7, -2.42, 3.02), 0.12, ORANGE if i % 2 else RED)
    b.chimney(2.0, 1.2, 3.7, 1.2)
    b.string_lights(-3.0, 3.0, -2.0, 3.0, 13)


def harbour_office(b):
    yellow, roof = (0.90, 0.72, 0.26), (0.30, 0.30, 0.36)
    b.shutters = NAVY
    b.wall((0, 0, 0.2), (5.0, 4.2, 0.4), STONE, "stone")
    b.wall((0, 0, 1.6), (4.6, 3.8, 2.4), yellow, "plank_h")
    b.wall((0, 0, 3.9), (4.6, 3.8, 2.2), yellow, "plank_h")
    b.corners(0, 0, 4.6, 3.8, 0.4, 4.6, WHITE)
    b.box((0, 0, 2.82), (4.7, 3.9, 0.12), WHITE)
    b.hip(0, 0, 5.0, 4.6, 3.8, 1.6, roof, top=0.35, overhang=0.35)
    b.wall((0, 0, 7.2), (1.5, 1.5, 1.4), WHITE, "plank_h")            # the lookout
    b.windows(0, 0, 1.5, 1.5, 7.25, 1, 1, 0.75, 0.6, SLATE, shutters=None)
    b.hip(0, 0, 7.9, 1.5, 1.5, 0.9, (0.80, 0.20, 0.18), top=0.0, overhang=0.25, icicles=False)
    b.box((0, 0, 9.5), (0.05, 0.05, 1.5), IRON)
    b.box((0.3, 0, 9.95), (0.6, 0.03, 0.36), RED)
    b.box((0.3, 0, 9.95), (0.6, 0.04, 0.1), WHITE)
    b.door(0, -1.9, 0.4, 0.8, 1.4, NAVY)
    b.box((0, -2.3, 2.1), (1.5, 0.8, 0.1), WHITE)                     # porch roof on posts
    b.snowcap(0, -2.3, 2.15, 1.5, 0.8, 0.1)
    for x in (-0.65, 0.65):
        b.box((x, -2.62, 1.25), (0.1, 0.1, 1.7), WHITE)
    b.rod((0, -1.93, 3.05), (0, -1.98, 3.05), 0.34, WHITE, 12)        # a clock over the door
    b.box((0, -2.0, 3.14), (0.05, 0.03, 0.22), IRON)
    b.box((0.08, -2.0, 3.05), (0.18, 0.03, 0.05), IRON)
    for x in (-1.5, 1.5):
        b.window(x, -1.92, 1.7, 0.55, 0.75, "front", WHITE)
        b.window(x, -1.92, 4.0, 0.55, 0.75, "front", WHITE)
        b.flower_box(x, -1.92, 3.48, 0.8)
    b.window(0, -1.92, 4.0, 0.55, 0.75, "front", WHITE)
    b.windows(0, 0, 4.6, 3.8, 1.7, 2, 2, 0.55, 0.75, WHITE, sides=("back", "left", "right"))
    b.windows(0, 0, 4.6, 3.8, 4.0, 2, 2, 0.55, 0.75, WHITE, sides=("back", "left", "right"))
    for k in range(10):                                               # a lifebelt on the wall
        a = math.tau * k / 10
        b.ball((2.33, -1.0 + 0.26 * math.cos(a), 1.7 + 0.26 * math.sin(a)), 0.09, WHITE if k % 2 else RED)
    b.rod((-2.2, -2.3, 0.4), (-2.05, -1.95, 2.2), 0.05, IRON, 5)       # an anchor against the wall
    b.rod((-2.5, -2.25, 0.7), (-1.9, -2.3, 0.7), 0.05, IRON, 5)
    b.chimney(1.4, 0.8, 5.6, 1.3)
    b.string_lights(-2.2, 2.2, -1.98, 2.72, 9)


# ------------------------------------------------------------------ alpine

def alpine_barn(b):
    roof = (0.36, 0.26, 0.22)
    b.wall((0, 0, 0.45), (5.0, 4.0, 0.9), STONE, "stone")
    b.wall((0, 0, 2.0), (5.2, 4.2, 2.2), (0.36, 0.23, 0.17), "plank_v")
    b.corners(0, 0, 5.2, 4.2, 0.9, 2.2, WOOD, 0.16)
    b.gable(0, 0, 3.1, 5.2, 4.2, 1.5, roof, "x", overhang=0.6, trim=DARK_WOOD)
    for x in (-0.55, 0.55):                                           # barn doors with cross braces
        b.box((x, -2.14, 1.55), (1.05, 0.06, 1.9), WOOD)
        b.rod((x - 0.45, -2.18, 0.7), (x + 0.45, -2.18, 2.4), 0.04, DARK_WOOD, 4)
        b.rod((x + 0.45, -2.18, 0.7), (x - 0.45, -2.18, 2.4), 0.04, DARK_WOOD, 4)
        b.box((x, -2.18, 0.66), (1.0, 0.04, 0.08), DARK_WOOD)
        b.box((x, -2.18, 2.44), (1.0, 0.04, 0.08), DARK_WOOD)
    b.box((1.9, -2.14, 2.4), (0.7, 0.05, 0.6), (0.84, 0.68, 0.34))    # hay showing in the loft hatch
    b.box((1.9, -2.2, 2.05), (0.9, 0.3, 0.1), (0.76, 0.60, 0.30))
    b.window(-1.9, -2.12, 2.3, 0.5, 0.5, "front", WOOD, shutters=None)
    b.window(2.62, 0, 2.2, 0.5, 0.5, "right", WOOD, shutters=None)
    b.window(-2.62, 0, 2.2, 0.5, 0.5, "left", WOOD, shutters=None)
    _firewood(b, 2.05, -2.4, 4, 3)
    b.box((-2.2, -2.5, 0.3), (0.7, 0.5, 0.6), (0.84, 0.68, 0.34))     # a hay bale and a milk churn
    b.snowcap(-2.2, -2.5, 0.6, 0.66, 0.46, 0.07)
    b.cyl(-1.55, -2.45, 0, 0.16, 0.13, 0.55, SILVER, 8)
    b.garland(-1.3, 1.3, -2.2, 2.75, 2)
    b.string_lights(-2.5, 2.5, -2.74, 3.05, 11)


def ski_lodge(b):
    roof = (0.40, 0.27, 0.22)
    b.shutters = (0.62, 0.20, 0.18)
    b.wall((0, 0, 1.1), (6.0, 4.6, 2.2), STONE, "stone")
    b.wall((0, 0, 3.3), (6.2, 4.8, 2.2), (0.52, 0.34, 0.22), "log")
    b.gable(0, 0, 4.4, 6.2, 4.8, 2.3, roof, "y", overhang=0.7, trim=DARK_WOOD)
    b.box((0, -2.85, 2.25), (6.4, 0.9, 0.12), WOOD)                   # a balcony right across the front
    for x in (-2.8, -0.95, 0.95, 2.8):
        b.rod((x, -2.3, 1.7), (x, -3.2, 2.2), 0.06, DARK_WOOD, 4)
    rail(b, -3.15, 3.15, -3.26, 2.31, 9)
    for x in (-2.0, 0.0, 2.0):
        b.window(x, -2.46, 3.4, 0.6, 0.8, "front", CREAM)
        b.flower_box(x, -2.46, 2.82, 0.9)
    b.window(0, -2.46, 5.2, 0.6, 0.6, "front", CREAM, shutters=None)
    b.rod((0, -2.44, 6.05), (0, -2.5, 6.05), 0.2, RED, 10)            # a painted heart of the house: a red disc
    b.door(0, -2.3, 0.0, 0.9, 1.5, (0.46, 0.26, 0.18))
    for x in (-2.0, 2.0):
        b.window(x, -2.32, 1.2, 0.6, 0.7, "front", DARK_WOOD, shutters=None)
    b.windows(0, 0, 6.2, 4.8, 3.4, 3, 2, 0.55, 0.75, CREAM, sides=("back", "left", "right"))
    b.windows(0, 0, 6.0, 4.6, 1.2, 2, 2, 0.5, 0.6, DARK_WOOD, sides=("back", "left", "right"), shutters=None)
    for i, c in enumerate((RED, (0.30, 0.55, 0.95), GOLD, GREEN)):    # skis against the wall
        b.rod((0.9 + i * 0.2, -2.6, 0.02), (0.9 + i * 0.2, -2.34, 1.8), 0.045, c, 4)
    b.box((-1.3, -2.8, 0.16), (1.1, 0.5, 0.06), RED)                  # a sled
    for y in (-3.0, -2.6):
        b.box((-1.3, y, 0.05), (1.2, 0.06, 0.06), DARK_WOOD)
    b.box((3.3, -2.6, 2.0), (0.07, 0.07, 4.0), DARK_WOOD)             # flagpole
    b.box((3.62, -2.6, 3.7), (0.6, 0.03, 0.4), RED)
    b.box((3.62, -2.62, 3.7), (0.14, 0.03, 0.4), WHITE)
    b.box((3.62, -2.62, 3.7), (0.6, 0.03, 0.1), WHITE)
    b.chimney(1.8, 0.8, 5.4, 1.9, STONE)
    b.garland(-3.0, 3.0, -3.3, 2.95, 5)
    b.string_lights(-3.0, 3.0, -2.5, 4.36, 13)


# ------------------------------------------------------------------ old town row houses

def _townhouse(b, wall, roof, floors=3, stepped=False, awning=(RED, WHITE), door=(0.30, 0.20, 0.16), shutters=None):
    """A narrow row house with its gable to the street; put several side by side."""
    w, d = 3.4, 4.4
    b.shutters = shutters
    b.wall((0, 0, 0.12), (w + 0.2, d + 0.2, 0.24), DARK_STONE, "stone")
    b.wall((0, 0, 1.34), (w, d, 2.2), tone(wall, 0.84), "brick")
    top = 2.44
    for _ in range(floors - 1):
        b.wall((0, 0, top + 1.0), (w + 0.12, d + 0.12, 2.0), wall)
        b.box((0, 0, top + 0.05), (w + 0.2, d + 0.2, 0.12), WHITE)
        b.windows(0, 0, w + 0.12, d + 0.12, top + 1.08, 2, 2, 0.5, 0.85, WHITE)
        for x in (-0.88, 0.88):
            b.flower_box(x, -d / 2.0 - 0.08, top + 0.52, 0.7)
        top += 2.0
    b.gable(0, 0, top, w + 0.12, d + 0.12, 2.0, roof, "y", overhang=0.22, trim=WHITE)
    if stepped:
        for i, (ww, hh) in enumerate(((w + 0.2, 0.55), (2.5, 0.55), (1.6, 0.55), (0.7, 0.6))):
            b.box((0, -d / 2.0 - 0.12, top + hh / 2.0 + i * 0.55), (ww, 0.26, hh), wall)
            b.snowcap(0, -d / 2.0 - 0.12, top + (i + 1) * 0.55, ww + 0.06, 0.32, 0.07)
    b.window(0, -d / 2.0 - (0.27 if stepped else 0.1), top + 0.75, 0.45, 0.55, "front", WHITE, shutters=None, sill=False)
    b.box((-0.55, -d / 2.0 - 0.03, 1.3), (1.5, 0.06, 1.3), GLOW)       # shop window
    for dx in (-0.5, 0.0, 0.5):
        b.box((-0.55 + dx, -d / 2.0 - 0.06, 1.3), (0.06, 0.05, 1.3), WHITE)
    b.box((-0.55, -d / 2.0 - 0.06, 1.6), (1.5, 0.05, 0.06), WHITE)
    b.box((-0.55, -d / 2.0 - 0.1, 0.56), (1.7, 0.2, 0.1), tone(wall, 0.7))
    b.awning(-0.55, -d / 2.0, 2.16, 1.9, 0.8, awning)
    b.door(1.05, -d / 2.0, 0.24, 0.65, 1.35, door)
    b.sign(1.62, -d / 2.0, 2.75, color=tone(roof, 1.3), mark=GOLD)
    b.chimney(0.9, 0.9, top + 0.6, 1.5)
    b.string_lights(-w / 2.0, w / 2.0, -d / 2.0 - 0.16, 2.6, 9)


def townhouse_blue(b):
    _townhouse(b, (0.52, 0.66, 0.80), (0.30, 0.32, 0.42), 3, True, ((0.90, 0.75, 0.30), WHITE), shutters=(0.24, 0.34, 0.50))


def townhouse_ochre(b):
    _townhouse(b, (0.92, 0.74, 0.38), (0.58, 0.27, 0.20), 3, False, ((0.20, 0.50, 0.36), WHITE), shutters=(0.24, 0.42, 0.32))


def townhouse_green(b):
    _townhouse(b, (0.58, 0.74, 0.58), (0.40, 0.26, 0.22), 2, True, (RED, WHITE), shutters=(0.50, 0.24, 0.18))


def townhouse_rose(b):
    _townhouse(b, (0.90, 0.62, 0.60), (0.34, 0.30, 0.36), 4, False, ((0.22, 0.42, 0.66), WHITE), shutters=(0.92, 0.90, 0.84))


# ------------------------------------------------------------------ Black Sea highland

def serender(b):
    """A Black Sea granary: a timber box on tall posts with stone discs that keep the mice out."""
    for x in (-1.3, 1.3):
        for y in (-1.0, 1.0):
            b.box((x, y, 0.85), (0.26, 0.26, 1.7), DARK_WOOD)
            b.cyl(x, y, 1.7, 0.42, 0.42, 0.1, STONE, 10)
    b.box((0, 0, 1.9), (3.9, 3.3, 0.16), WOOD)
    b.wall((0, 0.1, 2.83), (3.0, 2.3, 1.7), (0.50, 0.33, 0.22), "plank_h")
    b.corners(0, 0.1, 3.0, 2.3, 1.98, 1.7, DARK_WOOD, 0.14)
    for x in (-1.85, 1.85):                                           # the open gallery
        b.box((x, 0, 2.3), (0.07, 3.2, 0.07), WOOD)
        for y in (-1.5, -0.5, 0.5, 1.5):
            b.box((x, y, 2.14), (0.07, 0.07, 0.4), WOOD)
    b.box((0, -1.55, 2.3), (3.7, 0.07, 0.07), WOOD)
    for i in range(7):
        b.box((-1.8 + i * 0.6, -1.55, 2.14), (0.07, 0.07, 0.4), WOOD)
    for x in (-1.85, 1.85):
        for y in (-1.55, 1.55):
            b.box((x, y, 2.85), (0.12, 0.12, 1.75), DARK_WOOD)
    b.hip(0, 0, 3.72, 3.9, 3.3, 1.5, (0.36, 0.28, 0.26), top=0.18, overhang=0.35)
    b.door(0.5, -1.05, 1.98, 0.6, 1.1, DARK_WOOD, wreath=False, lantern=False)
    b.window(-0.7, -1.07, 2.9, 0.45, 0.5, "front", CREAM, shutters=None, sill=False)
    for i in range(8):                                                # corn cobs and peppers hung to dry
        b.box((-1.7 + i * 0.22, -1.6, 3.2), (0.09, 0.07, 0.42), GOLD if i % 3 else (0.80, 0.22, 0.16))
    for i in range(7):                                                # ladder
        b.box((1.35, -1.9 - i * 0.1, 0.25 + i * 0.26), (0.6, 0.06, 0.06), WOOD)
    for x in (1.05, 1.65):
        b.rod((x, -1.85, 0), (x, -2.6, 1.95), 0.04, WOOD, 4)
    b.box((-0.6, 0, 0.3), (0.8, 0.6, 0.6), (0.84, 0.68, 0.34))        # hay and a basket underneath
    b.cyl(0.4, -0.3, 0, 0.26, 0.3, 0.4, TAN, 8)


def yayla_hut(b):
    b.wall((0, 0, 0.4), (3.6, 3.0, 0.8), STONE, "stone")
    b.wall((0, 0, 1.75), (3.8, 3.2, 1.9), (0.46, 0.30, 0.20), "log")
    b.gable(0, 0, 2.7, 3.8, 3.2, 1.3, (0.30, 0.26, 0.26), "x", overhang=0.5, trim=DARK_WOOD)
    green = (0.30, 0.42, 0.34)
    b.window(-1.0, -1.64, 1.9, 0.5, 0.6, "front", CREAM, shutters=green)
    b.window(1.94, 0, 1.9, 0.5, 0.6, "right", CREAM, shutters=green)
    b.window(-1.94, 0, 1.9, 0.5, 0.6, "left", CREAM, shutters=green)
    b.door(0.7, -1.64, 0.8, 0.7, 1.3, DARK_WOOD)
    for i in range(4):
        b.box((0.7, -1.75 - i * 0.2, 0.7 - i * 0.2), (0.9, 0.22, 0.1), STONE)
    b.chimney(-1.0, 0.7, 3.2, 1.2, STONE)
    _firewood(b, -1.75, -1.85, 3, 4)
    for i in range(5):
        b.box((-1.5 + i * 0.22, -1.7, 2.52), (0.08, 0.06, 0.32), GOLD if i % 2 else (0.80, 0.22, 0.16))
    b.string_lights(-1.8, 1.8, -2.12, 2.66, 9)


def konak(b):
    """A highland mansion: a stone ground floor, white plaster and dark timber above, a bay over the door."""
    roof, white = (0.42, 0.30, 0.28), (0.95, 0.93, 0.88)
    b.wall((0, 0, 1.1), (5.6, 4.6, 2.2), STONE, "stone")
    b.corners(0, 0, 5.6, 4.6, 0.0, 2.2, DARK_STONE, 0.36)
    b.wall((0, 0, 3.4), (6.0, 5.0, 2.4), white)
    b.box((0, 0, 2.26), (6.1, 5.1, 0.14), DARK_WOOD)
    b.box((0, 0, 4.56), (6.1, 5.1, 0.12), DARK_WOOD)
    b.corners(0, 0, 6.0, 5.0, 2.2, 2.4, DARK_WOOD, 0.18)
    for x in (-1.0, 1.0):                                             # brackets under the bay
        b.rod((x, -2.3, 1.9), (x, -3.25, 2.4), 0.07, DARK_WOOD, 4)
    b.box((0, -2.95, 2.42), (2.5, 0.9, 0.12), DARK_WOOD)
    b.wall((0, -2.95, 3.5), (2.4, 0.9, 2.0), white)
    b.corners(0, -2.95, 2.4, 0.9, 2.5, 2.0, DARK_WOOD, 0.12)
    for x in (-0.75, 0.0, 0.75):
        b.window(x, -3.42, 3.6, 0.42, 0.95, "front", DARK_WOOD, shutters=None)
    b.hip(0, -2.95, 4.5, 2.4, 0.9, 0.55, roof, top=0.3, overhang=0.18, icicles=False)
    for x in (-2.2, 2.2):
        b.window(x, -2.52, 3.5, 0.5, 0.95, "front", DARK_WOOD, shutters=(0.30, 0.42, 0.34))
    b.windows(0, 0, 6.0, 5.0, 3.5, 3, 2, 0.5, 0.95, DARK_WOOD, sides=("back", "left", "right"), shutters=(0.30, 0.42, 0.34))
    b.hip(0, 0, 4.62, 6.0, 5.0, 1.8, roof, top=0.2, overhang=0.7)
    b.door(0, -2.3, 0.0, 1.0, 1.6, WOOD)
    for x in (-1.9, 1.9):
        b.window(x, -2.32, 1.3, 0.5, 0.5, "front", DARK_WOOD, shutters=None)
        for k in (-0.15, 0.0, 0.15):                                  # iron bars
            b.box((x + k, -2.42, 1.3), (0.03, 0.03, 0.5), IRON)
    for i in range(9):                                                # peppers and corn under the eaves
        b.box((-2.8 + i * 0.26, -2.6, 4.36), (0.08, 0.06, 0.34), (0.80, 0.22, 0.16) if i % 3 else GOLD)
    b.cyl(2.2, -2.7, 0, 0.24, 0.28, 0.5, (0.72, 0.45, 0.30), 8)       # copper pots by the door
    b.cyl(2.6, -2.5, 0, 0.18, 0.22, 0.36, (0.72, 0.45, 0.30), 8)
    b.chimney(1.8, 0.9, 5.5, 1.5, STONE)
    b.chimney(-1.8, -0.4, 5.6, 1.3, STONE)
    b.string_lights(-2.9, 2.9, -3.2, 4.5, 13)


def watermill(b):
    roof = (0.36, 0.28, 0.26)
    b.wall((0, 0, 1.2), (4.2, 3.6, 2.4), STONE, "stone")
    b.wall((0, 0, 3.0), (4.3, 3.7, 1.2), (0.46, 0.30, 0.20), "plank_v")
    b.gable(0, 0, 3.6, 4.3, 3.7, 1.5, roof, "x", overhang=0.4, trim=DARK_WOOD)
    b.rod((2.1, 0, 1.55), (3.25, 0, 1.55), 0.13, DARK_WOOD, 8)         # the wheel on the side wall
    for x in (2.5, 3.05):
        _ring(b, x, 0, 1.55, 1.4, DARK_WOOD, 0.07, 14)
        for k in range(4):
            a = math.pi * k / 4
            b.rod((x, 1.4 * math.cos(a), 1.55 + 1.4 * math.sin(a)), (x, -1.4 * math.cos(a), 1.55 - 1.4 * math.sin(a)), 0.045, WOOD, 4)
    for k in range(14):                                               # paddles
        a = math.tau * k / 14
        b.box((2.775, 1.3 * math.cos(a), 1.55 + 1.3 * math.sin(a)), (0.5, 0.16, 0.3), WOOD)
    for k in range(5):                                                # ice hanging from the wheel
        a = math.pi * (0.2 + 0.15 * k)
        b.cyl(2.775, 1.4 * math.cos(a), 1.55 + 1.4 * math.sin(a) - 0.5, 0.012, 0.05, 0.5, ICE, 5)
    b.box((2.775, 1.6, 3.05), (0.6, 2.4, 0.1), WOOD)                  # the sluice that feeds it, frozen
    for s in (-1, 1):
        b.box((2.775 + s * 0.3, 1.6, 3.18), (0.06, 2.4, 0.26), WOOD)
    b.box((2.775, 1.6, 3.13), (0.5, 2.4, 0.06), ICE)
    for y in (0.9, 2.6):
        b.box((2.775, y, 1.5), (0.14, 0.14, 3.0), DARK_WOOD)
    b.door(-0.6, -1.8, 0.0, 0.8, 1.45, DARK_WOOD)
    b.window(0.9, -1.82, 1.5, 0.5, 0.6, "front", DARK_WOOD, shutters=(0.30, 0.42, 0.34))
    b.window(-2.12, 0, 1.5, 0.5, 0.6, "left", DARK_WOOD, shutters=(0.30, 0.42, 0.34))
    b.window(0, -1.86, 3.1, 0.5, 0.5, "front", DARK_WOOD, shutters=None, sill=False)
    b.rod((-1.75, -2.0, 0.45), (-1.75, -1.86, 0.45), 0.45, DARK_STONE, 12)   # a millstone against the wall
    for x, y in ((0.4, -2.2), (0.75, -2.4), (0.55, -2.65)):
        b.ball((x, y, 0.28), 0.27, (0.90, 0.86, 0.76), (1, 1, 1.1))
    b.chimney(-1.2, 0.7, 4.2, 1.3, STONE)
    b.string_lights(-2.0, 2.0, -2.24, 3.56, 9)


HOUSE_PRESETS = {f.__name__: f for f in (
    cottage_red, cottage_blue, cottage_log, cottage_stone,
    bakery, toy_shop, town_hall, chapel_white, windmill, smithy,
    rorbu_small, sjohus, fish_hall, harbour_office,
    alpine_barn, ski_lodge,
    townhouse_blue, townhouse_ochre, townhouse_green, townhouse_rose,
    serender, yayla_hut, konak, watermill,
)}
