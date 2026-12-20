"""Build "Mina", a small rigged and animated chibi girl, and export her as GLB.

Runs inside Blender:

    blender -b -P scripts/make_test_rig.py -- --out samples/mina.glb

Mina exists so the pipeline can be tried without generating a model first, and
she is shaped the way a character should be for small sprites: a big head,
big eyes, short thick limbs, a few bold colours.

She is deliberately asymmetric (a yellow hair clip on her LEFT, a ponytail and
a backpack on her back) so a wrong facing direction or an accidental mirror is
visible at a glance. The walk clip moves the whole armature forward, to
exercise root-motion stripping in render_directions.py.

Everything here is generated from code: the output is CC0.
"""
import argparse
import math
import os
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector

# sRGB colours.
SKIN = (1.00, 0.86, 0.75)
HAIR = (0.50, 0.30, 0.24)
EYE = (0.20, 0.14, 0.24)
SHINE = (1.00, 1.00, 1.00)
BLUSH = (1.00, 0.60, 0.62)
HOODIE = (0.52, 0.86, 0.78)
SHORTS = (0.30, 0.34, 0.55)
CORAL = (1.00, 0.50, 0.45)
YELLOW = (1.00, 0.84, 0.30)

# kind, bone, colour, centre, radius, scale (x, y, z).  The character faces -Y,
# so her LEFT side is +X.  Units are arbitrary: the renderer normalises height.
PARTS = [
    # head and face
    ("sphere", "head", SKIN,   (0.000,  0.000, 0.745), 0.225, (1.00, 0.95, 0.94)),
    ("hair",   "head", HAIR,   (0.000,  0.018, 0.765), 0.245, (1.03, 1.00, 0.96)),
    ("sphere", "head", YELLOW, (0.180, -0.126, 0.871), 0.043, (1.00, 1.00, 1.00)),
    ("sphere", "eyes", EYE,    (0.090, -0.193, 0.735), 0.052, (0.85, 0.22, 1.30)),
    ("sphere", "eyes", EYE,    (-0.090, -0.193, 0.735), 0.052, (0.85, 0.22, 1.30)),
    ("sphere", "eyes", SHINE,  (0.075, -0.203, 0.767), 0.023, (1.00, 0.40, 1.00)),
    ("sphere", "eyes", SHINE,  (-0.105, -0.203, 0.767), 0.023, (1.00, 0.40, 1.00)),
    ("sphere", "head", BLUSH,  (0.143, -0.151, 0.680), 0.036, (1.00, 0.20, 0.60)),
    ("sphere", "head", BLUSH,  (-0.143, -0.151, 0.680), 0.036, (1.00, 0.20, 0.60)),
    # ponytail: a scrunchie, then hair hanging down the back
    ("sphere", "ponytail", YELLOW, (0.000, 0.262, 0.842), 0.050, (1.00, 1.00, 1.00)),
    ("sphere", "ponytail", HAIR,   (0.000, 0.325, 0.790), 0.072, (1.00, 1.00, 1.00)),
    ("sphere", "ponytail", HAIR,   (0.000, 0.352, 0.700), 0.066, (1.00, 1.00, 1.00)),
    ("sphere", "ponytail", HAIR,   (0.000, 0.350, 0.615), 0.052, (1.00, 1.00, 1.00)),
    ("sphere", "ponytail", HAIR,   (0.000, 0.340, 0.550), 0.036, (1.00, 1.00, 1.00)),
    # body
    ("sphere", "spine", HOODIE, (0.000, 0.000, 0.415), 0.155, (1.00, 0.85, 1.15)),
    ("sphere", "spine", CORAL,  (0.000, 0.150, 0.415), 0.105, (1.05, 0.55, 1.05)),
    ("sphere", "hips",  SHORTS, (0.000, 0.000, 0.285), 0.140, (1.00, 0.85, 0.62)),
    ("sphere", "arm.L", HOODIE, (0.190, 0.000, 0.425), 0.055, (1.00, 1.00, 2.00)),
    ("sphere", "arm.R", HOODIE, (-0.190, 0.000, 0.425), 0.055, (1.00, 1.00, 2.00)),
    ("sphere", "arm.L", SKIN,   (0.196, 0.000, 0.300), 0.050, (1.00, 1.00, 1.00)),
    ("sphere", "arm.R", SKIN,   (-0.196, 0.000, 0.300), 0.050, (1.00, 1.00, 1.00)),
    ("sphere", "leg.L", SKIN,   (0.075, 0.000, 0.165), 0.055, (1.00, 1.00, 2.10)),
    ("sphere", "leg.R", SKIN,   (-0.075, 0.000, 0.165), 0.055, (1.00, 1.00, 2.10)),
    ("sphere", "leg.L", CORAL,  (0.075, -0.028, 0.045), 0.072, (1.00, 1.35, 0.62)),
    ("sphere", "leg.R", CORAL,  (-0.075, -0.028, 0.045), 0.072, (1.00, 1.35, 0.62)),
]

# name, parent, head, tail
BONES = [
    ("hips",     None,    (0.000, 0.00, 0.250), (0.000, 0.00, 0.330)),
    ("spine",    "hips",  (0.000, 0.00, 0.330), (0.000, 0.00, 0.540)),
    ("head",     "spine", (0.000, 0.00, 0.540), (0.000, 0.00, 0.970)),
    ("eyes",     "head",  (0.000, -0.17, 0.735), (0.000, -0.17, 0.835)),
    ("ponytail", "head",  (0.000, 0.26, 0.850), (0.000, 0.34, 0.550)),
    ("arm.L",    "spine", (0.178, 0.00, 0.520), (0.196, 0.00, 0.290)),
    ("arm.R",    "spine", (-0.178, 0.00, 0.520), (-0.196, 0.00, 0.290)),
    ("leg.L",    "hips",  (0.075, 0.00, 0.280), (0.075, 0.00, 0.020)),
    ("leg.R",    "hips",  (-0.075, 0.00, 0.280), (-0.075, 0.00, 0.020)),
]


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser(prog="make_test_rig")
    ap.add_argument("--out", required=True, help="Output .glb path")
    return ap.parse_args(argv)


def make_material(rgb, cache={}):
    if rgb in cache:
        return cache[rgb]
    mat = bpy.data.materials.new("mina_%02x%02x%02x" % tuple(int(c * 255) for c in rgb))
    try:
        mat.use_nodes = True
    except Exception:
        pass
    bsdf = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if bsdf is not None:
        # The colours above are sRGB; Blender wants linear values.
        bsdf.inputs["Base Color"].default_value = (*(c ** 2.2 for c in rgb), 1.0)
        bsdf.inputs["Roughness"].default_value = 1.0
    mat.diffuse_color = (*rgb, 1.0)
    cache[rgb] = mat
    return mat


def add_part(bm, kind, centre, radius, scale):
    matrix = Matrix.Translation(Vector(centre)) @ Matrix.Diagonal((*scale, 1.0))
    made = bmesh.ops.create_uvsphere(bm, u_segments=20, v_segments=12, radius=radius, matrix=matrix)
    verts = made["verts"]
    faces = list({f for v in verts for f in v.link_faces})
    if kind == "hair":
        # Open the front of the hair shell so the face shows: a bob cut with a fringe.
        fringe_z = centre[2] + 0.29 * radius
        side_y = centre[1] + 0.06 * radius
        face_hole = [f for f in faces
                     if f.calc_center_median().y < side_y and f.calc_center_median().z < fringe_z]
        bmesh.ops.delete(bm, geom=face_hole, context="FACES")
        verts = [v for v in verts if v.is_valid]
        faces = [f for f in faces if f.is_valid]
    return verts, faces


def build_mesh():
    mesh = bpy.data.meshes.new("Mina")
    obj = bpy.data.objects.new("Mina", mesh)
    bpy.context.scene.collection.objects.link(obj)

    bm = bmesh.new()
    groups, slots = [], {}
    for kind, bone, rgb, centre, radius, scale in PARTS:
        if rgb not in slots:
            slots[rgb] = len(mesh.materials)
            mesh.materials.append(make_material(rgb))
        verts, faces = add_part(bm, kind, centre, radius, scale)
        for face in faces:
            face.material_index = slots[rgb]
            face.smooth = True
        groups.append((bone, verts))
    bm.verts.index_update()
    groups = [(bone, [v.index for v in verts]) for bone, verts in groups]
    bm.to_mesh(mesh)
    bm.free()

    for bone, indices in groups:
        vg = obj.vertex_groups.get(bone) or obj.vertex_groups.new(name=bone)
        vg.add(indices, 1.0, "REPLACE")
    return obj


def build_armature():
    data = bpy.data.armatures.new("MinaRig")
    arm = bpy.data.objects.new("MinaRig", data)
    bpy.context.scene.collection.objects.link(arm)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    for name, parent, head, tail in BONES:
        eb = data.edit_bones.new(name)
        eb.head, eb.tail = Vector(head), Vector(tail)
        eb.roll = 0.0
        if parent:
            eb.parent = data.edit_bones[parent]
    bpy.ops.object.mode_set(mode="OBJECT")
    for pb in arm.pose.bones:
        pb.rotation_mode = "XYZ"
    return arm


def key_clip(arm, name, frames, keys, travel_y=0.0):
    """keys: {frame: {bone: {"rot": (x, y, z) degrees, "loc": (x, y, z), "scale": (x, y, z)}}}."""
    arm.animation_data_create()
    action = bpy.data.actions.new(name)
    arm.animation_data.action = action
    first, last = frames
    for frame in sorted(keys):
        for pb in arm.pose.bones:
            pose = keys[frame].get(pb.name, {})
            pb.rotation_euler = tuple(math.radians(a) for a in pose.get("rot", (0.0, 0.0, 0.0)))
            pb.location = pose.get("loc", (0.0, 0.0, 0.0))
            pb.scale = pose.get("scale", (1.0, 1.0, 1.0))
            for path in ("rotation_euler", "location", "scale"):
                pb.keyframe_insert(path, frame=frame)
        u = (frame - first) / float(last - first)
        arm.location = (0.0, travel_y * u, 0.0)
        arm.keyframe_insert("location", frame=frame)
    arm.location = (0.0, 0.0, 0.0)
    for pb in arm.pose.bones:
        pb.rotation_euler, pb.location, pb.scale = (0, 0, 0), (0, 0, 0), (1, 1, 1)
    return action


def walk_keys():
    """A bouncy 24-frame cycle: contact at 1 and 13, passing at 7 and 19."""
    keys = {}
    for i in range(9):
        frame = 1 + i * 3
        phase = i / 8.0 * math.tau
        swing = math.cos(phase)            # +1 left leg forward ... -1 right leg forward
        bounce = -math.cos(2.0 * phase)    # low on contact, high on passing
        keys[frame] = {
            "leg.L": {"rot": (38.0 * swing, 0, 0)},
            "leg.R": {"rot": (-38.0 * swing, 0, 0)},
            "arm.L": {"rot": (-38.0 * swing, 0, 0)},
            "arm.R": {"rot": (38.0 * swing, 0, 0)},
            "hips": {"loc": (0, 0.028 * bounce, 0)},
            "head": {"loc": (0, 0.010 * bounce, 0), "rot": (0, 0, 4.0 * swing)},
            "ponytail": {"rot": (8.0 * bounce, 0, 12.0 * swing)},
        }
    return keys


def idle_keys():
    """Breathing, a slow ponytail sway, a small head tilt and one blink."""
    keys = {}
    for i in range(9):
        frame = 1 + i * 3
        phase = i / 8.0 * math.tau
        breath = (1.0 - math.cos(phase)) * 0.5    # 0 -> 1 -> 0
        keys[frame] = {
            "hips": {"loc": (0, -0.010 * breath, 0)},
            "head": {"loc": (0, -0.006 * breath, 0), "rot": (0, 0, 3.0 * math.sin(phase))},
            "arm.L": {"rot": (0, 0, 5.0 * breath)},
            "arm.R": {"rot": (0, 0, -5.0 * breath)},
            "ponytail": {"rot": (0, 0, 8.0 * math.sin(phase))},
            "eyes": {"scale": (1.0, 0.12, 1.0) if frame == 19 else (1.0, 1.0, 1.0)},
        }
    return keys


def main():
    args = parse_args()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    try:
        bpy.context.preferences.edit.keyframe_new_interpolation_type = "LINEAR"
    except Exception:
        pass

    mesh_obj = build_mesh()
    arm = build_armature()
    mesh_obj.parent = arm
    mod = mesh_obj.modifiers.new("Armature", "ARMATURE")
    mod.object = arm

    clips = [
        key_clip(arm, "walk", (1, 25), walk_keys(), travel_y=-0.9),
        key_clip(arm, "idle", (1, 25), idle_keys()),
    ]

    # One NLA track per clip is the layout the glTF exporter turns into
    # separately named animations most reliably.
    arm.animation_data.action = None
    for action in clips:
        track = arm.animation_data.nla_tracks.new()
        track.name = action.name
        track.strips.new(action.name, 1, action)

    out = os.path.abspath(args.out)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=out,
        export_format="GLB",
        export_animations=True,
        export_animation_mode="NLA_TRACKS",
    )
    print(f"[make_test_rig] wrote {out} with clips: {[a.name for a in clips]}")


if __name__ == "__main__":
    main()
