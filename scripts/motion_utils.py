"""Pose and naming logic used by render_directions.py, kept free of Blender imports so it can be unit-tested."""
import math
import re

import numpy as np

_SIDE_PATTERNS = [
    (re.compile(r"left", re.I), re.compile(r"right", re.I)),
    (re.compile(r"(?:^|(?<=[_.\-: ]))L(?=$|[_.\-: ])"), re.compile(r"(?:^|(?<=[_.\-: ]))R(?=$|[_.\-: ])")),
]


def side_pairs(bone_names):
    """[(left_name, right_name)] for names that differ only by a left/right marker."""
    left, right = {}, {}
    for name in bone_names:
        for left_pattern, right_pattern in _SIDE_PATTERNS:
            if left_pattern.search(name):
                left[left_pattern.sub("#", name, count=1)] = name
                break
            if right_pattern.search(name):
                right[right_pattern.sub("#", name, count=1)] = name
                break
    return [(left[key], right[key]) for key in left if key in right]


def yaw_from_sides(left_minus_right_xy):
    """Degrees to turn a model so it faces -Y, given the summed (left - right) offset of its bones.

    Returns None when the offset is too small to tell. Results within 15 degrees
    of a quarter turn are snapped to it, since models are exported axis-aligned.
    """
    x, y = left_minus_right_xy
    if math.hypot(x, y) < 1e-6:
        return None
    forward = math.degrees(math.atan2(-x, y))        # forward = left x up = (y, -x)
    offset = (-90.0 - forward) % 360.0
    snapped = (round(offset / 90.0) * 90.0) % 360.0
    if abs((offset - snapped + 180.0) % 360.0 - 180.0) <= 15.0:
        offset = snapped
    return offset


def sides_agreement(offsets_xy):
    """Sum of the unit (left - right) offsets and how well they agree (1.0 = all point the same way).

    A humanoid rig gives one clear direction. On other rigs "left" and "right"
    bones are not always mirror images of each other, and the result is noise.
    """
    sx = sy = 0.0
    count = 0
    for x, y in offsets_xy:
        length = math.hypot(x, y)
        if length > 1e-6:
            sx, sy, count = sx + x / length, sy + y / length, count + 1
    if count == 0:
        return (0.0, 0.0), 0.0
    return (sx, sy), math.hypot(sx, sy) / count


def symmetry_axis(points, bins=18):
    """Direction (degrees, 0-180) of the vertical plane that best mirrors a point cloud onto itself.

    Characters are close to mirror-symmetric left to right, so this plane holds
    the forward axis. It cannot tell front from back: use `pick_forward`.
    Returns (angle, score) with score 1.0 for a perfect mirror.
    """
    pts = np.asarray(points, dtype=np.float64)
    centre = (pts.min(axis=0) + pts.max(axis=0)) / 2.0
    xy = pts[:, :2] - centre[:2]
    z = pts[:, 2]
    radius = float(np.abs(xy).max()) * 1.05 + 1e-9
    z_edges = np.linspace(z.min() - 1e-9, z.max() + 1e-9, bins + 1)
    edges = np.linspace(-radius, radius, bins + 1)

    def score(angle):
        a = math.radians(angle)
        along = xy[:, 0] * math.cos(a) + xy[:, 1] * math.sin(a)
        across = -xy[:, 0] * math.sin(a) + xy[:, 1] * math.cos(a)
        grid, _ = np.histogramdd((across, along, z), bins=(edges, edges, z_edges))
        filled = grid > 0
        mirrored = filled[::-1]
        union = (filled | mirrored).sum()
        return float((filled & mirrored).sum()) / union if union else 0.0

    best = max(range(0, 180, 3), key=score)
    fine = max((best + d * 0.5 for d in range(-6, 7)), key=score)
    return fine % 180.0, score(fine)


def pick_forward(axis_angle, hint_angle):
    """Of the two directions along the symmetry axis, the one closer to `hint_angle` (degrees)."""
    def gap(a, b):
        return abs((a - b + 180.0) % 360.0 - 180.0)
    candidates = (axis_angle % 360.0, (axis_angle + 180.0) % 360.0)
    return min(candidates, key=lambda c: gap(c, hint_angle))


def yaw_from_forward(forward_angle):
    """Degrees to turn a model that faces `forward_angle` (0 = +X, 90 = +Y) so that it faces -Y."""
    return (-90.0 - forward_angle) % 360.0


def box_alignment(points_xy, step=1.0):
    """Angle (degrees, 0-90) of the tightest rectangle around a footprint.

    Buildings come out of generators turned by arbitrary amounts; this finds the
    direction of their walls so they can be squared to the map grid.
    """
    xy = np.asarray(points_xy, dtype=np.float64)[:, :2]
    best_angle, best_area = 0.0, float("inf")
    angle = 0.0
    while angle < 90.0:
        a = math.radians(angle)
        u = xy[:, 0] * math.cos(a) + xy[:, 1] * math.sin(a)
        v = -xy[:, 0] * math.sin(a) + xy[:, 1] * math.cos(a)
        area = float((u.max() - u.min()) * (v.max() - v.min()))
        if area < best_area:
            best_angle, best_area = angle, area
        angle += step
    return best_angle


def squared_yaw(box_angle, preferred):
    """The turn closest to `preferred` (degrees) that lines a footprint's walls up with the axes."""
    delta = ((-box_angle - preferred + 45.0) % 90.0) - 45.0
    return (preferred + delta) % 360.0


def loop_end_index(distance, lo, hi):
    """Pick where to cut a clip so it loops.

    distance[f]: how far the pose at source frame f is from the pose at frame 0
    (0 = identical). Returns (index, how) where how is "auto" (a clean loop),
    "nearest" (the closest return inside the window) or "full" (keep everything).
    A cut is accepted only after the clip has gone through most of its motion,
    so a character standing still before a jump is not mistaken for a loop.
    Motion-captured cycles never repeat exactly, so "close" is judged against
    how far the pose travels (the peak), not against zero.
    """
    last = len(distance) - 1
    hi = min(hi, last)
    if hi <= lo:
        return last, "full"
    peak = max(distance[:hi + 1])
    if peak < 1e-4:
        return last, "full"
    tolerance = 0.25 * peak
    dips = [f for f in range(lo, hi + 1)
            if distance[f] <= distance[f - 1] and (f == hi or distance[f] <= distance[f + 1])]
    for f in dips:
        if distance[f] <= tolerance and max(distance[:f + 1]) >= 0.6 * peak:
            return f, "auto"
    if hi == last:
        return last, "full"
    # No clean loop in the window (a long, wandering idle): take the closest
    # return to the start pose, but not one so early that nothing has happened yet.
    late = [f for f in dips if f >= max(lo, hi // 3)]
    return (min(late, key=lambda f: distance[f]) if late else hi), "nearest"
