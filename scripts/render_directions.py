"""Render a rigged, animated 3D model from fixed game-camera directions.

Runs inside Blender (4.2 or newer):

    blender -b -P scripts/render_directions.py -- --input hero.glb --out work/raw

For every animation clip in the file it writes

    <out>/<clip>/<DIR>/f00.png ... (RGBA, cell * supersample pixels, no anti-aliasing)
    <out>/render_meta.json

pixelize.py turns those frames into game-resolution pixel sprites.

How the framing works
- The model is rotated, the camera and the light stay put, so every direction
  is lit from the same screen-space side.
- One orthographic scale is fitted over ALL clips, frames and directions, so
  the character never changes size between animations.
- The world origin (between the feet) always lands on the same pixel
  (cell / 2, foot_y): that is the pivot the game engine uses.
- Root motion is removed as a linear drift per clip, so in-place loops stay
  untouched and travelling clips stay inside the cell.
"""
import argparse
import json
import math
import os
import re
import sys

import bpy
import numpy as np
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from motion_utils import (  # noqa: E402
    box_alignment, loop_end_index, pick_forward, side_pairs, sides_agreement, squared_yaw, symmetry_axis,
    yaw_from_forward, yaw_from_sides,
)

DIRS8 = ["S", "SE", "E", "NE", "N", "NW", "W", "SW"]
YAW = {d: i * 45.0 for i, d in enumerate(DIRS8)}  # the model faces the camera at S

VIEWS = {
    # 30 degrees gives the exact 2:1 "isometric" used by pixel-art games.
    "iso8": {"dirs": DIRS8, "elevation": 30.0},
    "iso4": {"dirs": ["SE", "NE", "NW", "SW"], "elevation": 30.0},
    "topdown4": {"dirs": ["S", "E", "N", "W"], "elevation": 45.0},
    "topdown8": {"dirs": DIRS8, "elevation": 45.0},
    "side2": {"dirs": ["E", "W"], "elevation": 0.0},
}

ROOT_BONE_HINTS = ("hips", "pelvis", "hip", "root", "cog")


def log(msg):
    print(f"[render_directions] {msg}", flush=True)


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser(prog="render_directions")
    ap.add_argument("--input", required=True, help="Rigged model: .glb / .gltf / .fbx / .blend")
    ap.add_argument("--out", required=True, help="Output folder for raw frames")
    ap.add_argument("--view", default="iso8", choices=sorted(VIEWS))
    ap.add_argument("--elevation", type=float, default=None, help="Camera elevation in degrees (overrides the view)")
    ap.add_argument("--cell", type=int, default=64,
                    help="Final sprite cell size in pixels; 0 = as large as the model needs at --units-per-px")
    ap.add_argument("--static-front", type=float, default=270.0,
                    help="For models without a rig: the turn that brings the generator's front to the camera "
                         "(Tripo: 270). Walls are squared to the nearest quarter turn around it.")
    ap.add_argument("--foot-y", type=int, default=None, help="Pixel row of the foot pivot (default: fitted so the sprite fills the cell)")
    ap.add_argument("--margin", type=int, default=3, help="Pixels kept free on every side (the outline needs 1)")
    ap.add_argument("--supersample", type=int, default=4, help="Render at cell * N; pixelize.py votes it down")
    ap.add_argument("--frames", type=int, default=8, help="Frames sampled per clip")
    ap.add_argument("--anims", default="", help="Comma list of clip-name substrings to keep (default: all)")
    ap.add_argument("--rename", default="", help="Comma list of old:new clip names, matched by substring")
    ap.add_argument("--add-rest-clip", default="", metavar="NAME",
                    help="Add a one-frame clip of the rest pose under this name if the file has no such clip "
                         "(for example 'idle' when a rig only comes with a walk)")
    ap.add_argument("--root-motion", default="strip", choices=["strip", "keep"])
    ap.add_argument("--engine", default="eevee", choices=["eevee", "workbench"])
    ap.add_argument("--shading", default="toon", choices=["toon", "lit", "flat"],
                    help="toon: two flat tones with a cool shadow (EEVEE only); lit: smooth; flat: no shading")
    ap.add_argument("--keep-specular", action="store_true", help="Do not force materials matte")
    ap.add_argument("--tones", type=int, default=2, choices=[2, 3],
                    help="Cel tones: 2 = light and shadow; 3 adds a half tone on surfaces turned away from the light")
    ap.add_argument("--grain", type=float, default=0.0,
                    help="Mottle flat colours in small stepped patches (0 = off, 0.1 is plenty). For models without textures: "
                         "it gives the pixelizer something to turn into pixel clusters.")
    ap.add_argument("--units-per-px", type=float, default=None, help="Reuse the scale of another character")
    ap.add_argument("--yaw-offset", default="auto",
                    help="'auto' (read the facing from left/right bone names) or degrees to turn the model")
    ap.add_argument("--loop", default="auto", choices=["auto", "full"],
                    help="auto: cut a long clip at the first point where the pose returns to its start")
    ap.add_argument("--loop-min", type=float, default=0.4, help="Shortest loop considered, in seconds")
    ap.add_argument("--loop-max", type=float, default=4.0, help="How far into a clip to look for a loop, in seconds")
    return ap.parse_args(argv)


# ---------------------------------------------------------------- scene setup

def import_model(path):
    ext = os.path.splitext(path)[1].lower()
    if ext == ".blend":
        bpy.ops.wm.open_mainfile(filepath=path)
        return
    bpy.ops.wm.read_factory_settings(use_empty=True)
    if ext in (".glb", ".gltf"):
        bpy.ops.import_scene.gltf(filepath=path)
    elif ext == ".fbx":
        if hasattr(bpy.ops.wm, "fbx_import"):
            bpy.ops.wm.fbx_import(filepath=path)
        else:
            bpy.ops.import_scene.fbx(filepath=path)
    else:
        raise SystemExit(f"Unsupported model format: {ext}")


def build_hierarchy(scene):
    """pivot (direction yaw) > inplace (root-motion fix) > norm (scale/centre) > model."""
    for obj in list(scene.objects):
        if obj.type in {"CAMERA", "LIGHT"}:
            bpy.data.objects.remove(obj, do_unlink=True)
    bpy.context.view_layer.update()

    empties = []
    for name in ("g2p_pivot", "g2p_inplace", "g2p_norm"):
        empty = bpy.data.objects.new(name, None)
        scene.collection.objects.link(empty)
        empties.append(empty)
    pivot, inplace, norm = empties
    inplace.parent = pivot
    norm.parent = inplace
    for obj in scene.objects:
        if obj.parent is None and obj not in empties:
            obj.parent = norm  # norm is still the identity, so nothing moves
    bpy.context.view_layer.update()
    return pivot, inplace, norm


def sample_points(meshes, max_points=20000):
    """World-space vertex positions of the deformed meshes (subsampled)."""
    depsgraph = bpy.context.evaluated_depsgraph_get()
    chunks = []
    for obj in meshes:
        obj_eval = obj.evaluated_get(depsgraph)
        mesh = obj_eval.to_mesh()
        count = len(mesh.vertices)
        if count:
            co = np.empty(count * 3, dtype=np.float32)
            mesh.vertices.foreach_get("co", co)
            co = co.reshape(count, 3)[:: max(1, count // max_points)].astype(np.float64)
            m = np.array(obj_eval.matrix_world, dtype=np.float64)
            chunks.append(co @ m[:3, :3].T + m[:3, 3])
        obj_eval.to_mesh_clear()
    if not chunks:
        raise SystemExit("The model has no mesh geometry to render.")
    return np.concatenate(chunks)


def find_root_bone(armature):
    bones = armature.pose.bones
    for hint in ROOT_BONE_HINTS:
        named = [b for b in bones if hint in b.name.lower()]
        if named:
            return min(named, key=lambda b: len(b.parent_recursive))
    roots = [b for b in bones if b.parent is None]
    return max(roots, key=lambda b: len(b.children_recursive)) if roots else None


def make_matte(keep_specular):
    if keep_specular:
        return
    for mat in bpy.data.materials:
        tree = getattr(mat, "node_tree", None)
        if not tree:
            continue
        for node in tree.nodes:
            if node.type != "BSDF_PRINCIPLED":
                continue
            for socket, value in (("Metallic", 0.0), ("Roughness", 1.0), ("Specular IOR Level", 0.0), ("Specular", 0.0)):
                inp = node.inputs.get(socket)
                if inp is not None:
                    for link in list(inp.links):
                        tree.links.remove(link)
                    inp.default_value = value


# Shadow tone as a multiplier in linear light: darker and shifted towards violet,
# which is what makes cel shading read as "drawn" instead of merely darker.
TOON_SHADOW_TINT = (0.60, 0.53, 0.76)
# Cosine of the angle to the light below which a surface is in shadow.
TOON_THRESHOLD = 0.12


# The half tone of --tones 3, and how much light a surface needs to be fully lit.
TOON_HALF_TINT = (0.84, 0.81, 0.92)
TOON_HALF_BELOW = 0.6
# Size of the --grain patches: noise cycles per model unit. On a building in metres this
# gives patches a few centimetres across, i.e. two to five pixels in a town sprite.
GRAIN_SCALE = 13.0


def make_toon(tones=2, grain=0.0):
    """Give every material flat tones of its own colour (EEVEE only)."""
    for mat in bpy.data.materials:
        tree = getattr(mat, "node_tree", None)
        if not tree:
            continue
        output = next((n for n in tree.nodes if n.type == "OUTPUT_MATERIAL" and n.is_active_output), None)
        bsdf = next((n for n in tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if output is None or bsdf is None:
            continue
        nodes, links = tree.nodes, tree.links
        diffuse = nodes.new("ShaderNodeBsdfDiffuse")
        diffuse.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
        to_rgb = nodes.new("ShaderNodeShaderToRGB")
        ramp = nodes.new("ShaderNodeValToRGB")
        ramp.color_ramp.interpolation = "CONSTANT"
        ramp.color_ramp.elements[0].position = 0.0
        ramp.color_ramp.elements[0].color = (*TOON_SHADOW_TINT, 1.0)
        ramp.color_ramp.elements[1].position = TOON_THRESHOLD
        ramp.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)
        if tones >= 3:
            ramp.color_ramp.elements[1].color = (*TOON_HALF_TINT, 1.0)
            ramp.color_ramp.elements.new(TOON_HALF_BELOW).color = (1.0, 1.0, 1.0, 1.0)
        mix = nodes.new("ShaderNodeMix")
        mix.data_type = "RGBA"
        mix.blend_type = "MULTIPLY"
        mix.inputs[0].default_value = 1.0                      # factor
        base = bsdf.inputs["Base Color"]
        if base.links:
            links.new(base.links[0].from_socket, mix.inputs[6])   # A: the texture
        else:
            mix.inputs[6].default_value = tuple(base.default_value)
        links.new(ramp.outputs["Color"], mix.inputs[7])           # B: the tone
        emission = nodes.new("ShaderNodeEmission")
        links.new(diffuse.outputs[0], to_rgb.inputs[0])
        links.new(to_rgb.outputs["Color"], ramp.inputs["Fac"])
        result = mix.outputs[2]
        if grain > 0.0:
            coord = nodes.new("ShaderNodeTexCoord")
            noise = nodes.new("ShaderNodeTexNoise")
            noise.inputs["Scale"].default_value = GRAIN_SCALE
            noise.inputs["Detail"].default_value = 2.0
            steps = nodes.new("ShaderNodeValToRGB")          # three flat levels, so the patches have hard edges
            steps.color_ramp.interpolation = "CONSTANT"
            low, mid = 1.0 - grain, 1.0 - 0.4 * grain
            steps.color_ramp.elements[0].position = 0.0
            steps.color_ramp.elements[0].color = (low, low, low, 1.0)
            steps.color_ramp.elements[1].position = 0.43
            steps.color_ramp.elements[1].color = (mid, mid, mid, 1.0)
            steps.color_ramp.elements.new(0.56).color = (1.0, 1.0, 1.0, 1.0)
            mottle = nodes.new("ShaderNodeMix")
            mottle.data_type = "RGBA"
            mottle.blend_type = "MULTIPLY"
            mottle.inputs[0].default_value = 1.0
            links.new(coord.outputs["Object"], noise.inputs["Vector"])
            links.new(noise.outputs[0], steps.inputs["Fac"])
            links.new(result, mottle.inputs[6])
            links.new(steps.outputs["Color"], mottle.inputs[7])
            result = mottle.outputs[2]
        links.new(result, emission.inputs["Color"])
        links.new(emission.outputs[0], output.inputs["Surface"])


def setup_render(scene, args, resolution):
    render = scene.render
    if args.engine == "workbench":
        render.engine = "BLENDER_WORKBENCH"
        shading = scene.display.shading
        shading.light = "FLAT" if args.shading == "flat" else "STUDIO"
        shading.color_type = "TEXTURE"
        scene.display.render_aa = "OFF"
    else:
        for engine in ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE"):
            try:
                render.engine = engine
                break
            except TypeError:
                continue
        try:
            scene.eevee.taa_render_samples = 1
        except Exception:
            pass
    render.resolution_x = render.resolution_y = resolution
    render.resolution_percentage = 100
    render.film_transparent = True
    render.filter_size = 0.01  # no pixel filter: hard, binary edges
    render.image_settings.file_format = "PNG"
    render.image_settings.color_mode = "RGBA"
    render.image_settings.color_depth = "8"
    render.use_file_extension = True
    try:
        scene.view_settings.view_transform = "Standard"  # keep texture colours as authored
        scene.view_settings.look = "None"
    except Exception:
        pass

    world = bpy.data.worlds.new("g2p_world")
    scene.world = world
    try:
        world.use_nodes = True
    except Exception:
        pass
    # A sun of strength pi lights a facing white surface to exactly 1.0.
    ambient, sun_strength = {"flat": (1.0, 0.0), "lit": (0.35, math.pi * 0.75), "toon": (0.0, math.pi)}[args.shading]
    background = world.node_tree.nodes.get("Background") if world.node_tree else None
    if background is not None:
        background.inputs[0].default_value = (1.0, 1.0, 1.0, 1.0)
        background.inputs[1].default_value = ambient

    if sun_strength > 0.0:
        light = bpy.data.lights.new("g2p_sun", "SUN")
        light.energy = sun_strength
        try:
            light.use_shadow = False
        except Exception:
            pass
        sun = bpy.data.objects.new("g2p_sun", light)
        scene.collection.objects.link(sun)
        # Travels from the upper left front of the screen towards the scene.
        travel = Vector((0.45, 0.55, -0.70)).normalized()
        sun.rotation_euler = travel.to_track_quat("-Z", "Y").to_euler()


def setup_camera(scene, elevation_deg, cell, foot_y, units_per_px):
    e = math.radians(elevation_deg)
    right = Vector((1.0, 0.0, 0.0))
    up = Vector((0.0, math.sin(e), math.cos(e)))
    forward = Vector((0.0, math.cos(e), -math.sin(e)))
    # The origin must land (foot_y - cell/2) pixels below the image centre.
    target = up * ((foot_y - cell / 2.0) * units_per_px)
    data = bpy.data.cameras.new("g2p_camera")
    data.type = "ORTHO"
    data.ortho_scale = cell * units_per_px
    data.clip_start, data.clip_end = 0.01, 200.0
    camera = bpy.data.objects.new("g2p_camera", data)
    scene.collection.objects.link(camera)
    rotation = Matrix((right, up, -forward)).transposed().to_4x4()
    camera.matrix_world = Matrix.Translation(target - forward * 50.0) @ rotation
    scene.camera = camera
    return camera


# ---------------------------------------------------------------- animation

def clean_name(name):
    name = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")
    return name or "clip"


def collect_clips(args, animated_objects):
    """Returns [(name, action or None, first_frame, last_frame)]."""
    wanted = [s.strip().lower() for s in args.anims.split(",") if s.strip()]
    renames = dict(pair.split(":", 1) for pair in args.rename.split(",") if ":" in pair)
    clips, used = [], set()
    for action in bpy.data.actions:
        first, last = action.frame_range
        if wanted and not any(w in action.name.lower() for w in wanted):
            continue
        # Tripo names preset clips "preset:quadruped:walk": keep the last part.
        name = clean_name(re.sub(r"^preset[:_ ]+[a-z]+[:_ ]+", "", action.name, flags=re.I))
        for old, new in renames.items():
            if old.strip().lower() in action.name.lower():
                name = clean_name(new)
        base, n = name, 2
        while name in used:
            name, n = f"{base}_{n}", n + 1
        used.add(name)
        clips.append((name, action, float(first), float(last)))
    if not clips or not animated_objects:
        if wanted:
            raise SystemExit(f"No clip matches --anims {args.anims!r}. Found: {[a.name for a in bpy.data.actions]}")
        frame = float(bpy.context.scene.frame_current)
        return [("static", None, frame, frame)]
    return clips


_REST = {}  # object name -> transform at import time


def activate_clip(action, animated_objects):
    for obj in animated_objects:
        anim = obj.animation_data
        for track in anim.nla_tracks:
            track.mute = True
        # A clip only stores the channels it animates. Go back to the imported
        # transform first, or values left behind by the previous clip leak in.
        anim.action = None
        obj.matrix_basis = _REST.setdefault(obj.name, obj.matrix_basis.copy())
        if obj.type == "ARMATURE":
            for bone in obj.pose.bones:
                bone.matrix_basis = Matrix.Identity(4)
        anim.action = action
        if action is None or not hasattr(anim, "action_slot"):
            continue
        # Blender 4.4+: an action can hold one slot per animated object.
        slots = list(getattr(anim, "action_suitable_slots", []))
        match = [s for s in slots if s.identifier == "OB" + obj.name]
        if match:
            anim.action_slot = match[0]
        elif anim.action_slot is None and len(slots) == 1:
            anim.action_slot = slots[0]
        elif anim.action_slot is None:
            anim.action = None  # this object is not part of the clip


def detect_yaw(armature, meshes):
    """Degrees to turn the model so it faces the camera in the S row, and how that was found.

    1. Humanoid rigs: the left/right bones of the rest pose agree on one direction.
    2. Otherwise the mesh's mirror plane gives the forward axis, and a tail or head
       bone says which end is the front. Generated animals are often not
       axis-aligned, so this result is not snapped to a quarter turn.
    Returns (None, reason) when nothing can be told.
    """
    bones = armature.data.bones
    world = armature.matrix_world
    offsets = []
    for left_name, right_name in side_pairs([b.name for b in bones]):
        delta = world @ bones[left_name].head_local - world @ bones[right_name].head_local
        offsets.append((delta.x, delta.y))
    total, agreement = sides_agreement(offsets)
    if len(offsets) >= 2 and agreement >= 0.85:
        return yaw_from_sides(total), "left/right bones"

    points = sample_points(meshes)
    axis, score = symmetry_axis(points)
    centre = (points.min(axis=0) + points.max(axis=0)) / 2.0

    def offset_angle(keyword, flip):
        found = [world @ b.head_local for b in bones if keyword in b.name.lower()]
        if not found:
            return None
        x = sum(p.x for p in found) / len(found) - centre[0]
        y = sum(p.y for p in found) / len(found) - centre[1]
        if math.hypot(x, y) < 0.05 * float(np.ptp(points[:, :2], axis=0).max()):
            return None
        return math.degrees(math.atan2(-y, -x) if flip else math.atan2(y, x))

    hint = offset_angle("tail", flip=True)        # the tail is at the back
    source = "tail bone"
    if hint is None:
        hint, source = offset_angle("head", flip=False), "head bone"
    if hint is None and agreement > 0.0:
        hint, source = math.degrees(math.atan2(-total[0], total[1])), "left/right bones"
    if hint is None:
        return None, "no tail, head or side bones to tell front from back"
    return yaw_from_forward(pick_forward(axis, hint)), f"mirror plane ({score:.0%} symmetric) + {source}"


def frame_times(first, last, count):
    if last <= first:
        return [first]
    # A looping clip repeats its first pose on the last frame, so stop one step short.
    return [first + (last - first) * i / count for i in range(count)]


class Stage:
    def __init__(self, scene, pivot, inplace, armature, root_bone, strip_root):
        self.scene, self.pivot, self.inplace = scene, pivot, inplace
        self.armature, self.root_bone = armature, root_bone
        self.strip_root = strip_root and root_bone is not None
        self.anchor = None  # root XY that every clip is pinned to

    def _root_xy(self):
        world = self.armature.matrix_world @ self.root_bone.head
        local = self.pivot.matrix_world.inverted() @ world
        return Vector((local.x, local.y))

    def _set_time(self, time):
        whole = math.floor(time)
        self.scene.frame_set(int(whole), subframe=float(time - whole))
        bpy.context.view_layer.update()

    def measure_root(self, time):
        self.inplace.location = (0.0, 0.0, 0.0)
        self._set_time(time)
        return self._root_xy()

    def _signature(self):
        """Both ends of every bone relative to the root bone: the pose, without where the character is.

        The tails matter: a leaf bone (a hand, a foot, a one-bone leg) rotates
        around its head, so its head alone would not show the swing.
        """
        origin = self.root_bone.head if self.root_bone else Vector()
        bones = self.armature.pose.bones
        return np.array([tuple(b.head - origin) for b in bones] + [tuple(b.tail - origin) for b in bones],
                        dtype=np.float64)

    def find_loop_end(self, first, last, fps, min_seconds, max_seconds):
        """Source frame at which to cut the clip so that it loops, and how it was chosen."""
        span = int(round(last - first))
        lo = max(int(math.ceil(min_seconds * fps)), 2)
        hi = min(span, int(round(max_seconds * fps)))
        if self.armature is None or span < 2 * lo or hi <= lo:
            return last, "full"
        self.inplace.location = (0.0, 0.0, 0.0)
        poses = []
        for f in range(0, min(hi + 1, span) + 1):
            self._set_time(first + f)
            poses.append(self._signature())
        scale = float(np.linalg.norm(poses[0], axis=1).mean()) or 1.0

        def distance(f):  # the pose, and the pose one frame later, against the start
            nxt = min(f + 1, len(poses) - 1)
            return float((np.linalg.norm(poses[f] - poses[0], axis=1).mean()
                          + np.linalg.norm(poses[nxt] - poses[1], axis=1).mean()) / scale)

        index, how = loop_end_index([distance(f) for f in range(len(poses))], lo, hi)
        if how == "full":
            return last, how
        return first + index, how

    def pose(self, time, clip_drift):
        """Go to `time`; clip_drift = (start_xy, end_xy, first, last) or None."""
        self.inplace.location = (0.0, 0.0, 0.0)
        self._set_time(time)
        if self.strip_root and clip_drift is not None:
            start, end, first, last = clip_drift
            u = (time - first) / (last - first) if last > first else 0.0
            expected = start + (end - start) * u
            offset = self.anchor - expected
            self.inplace.location = (offset.x, offset.y, 0.0)
            bpy.context.view_layer.update()


def main():
    args = parse_args()
    view = VIEWS[args.view]
    dirs = view["dirs"]
    elevation = view["elevation"] if args.elevation is None else args.elevation
    cell = args.cell
    foot_y = args.foot_y  # None = computed from the measured extents
    source = os.path.abspath(args.input)
    out_dir = os.path.abspath(args.out)

    import_model(source)
    scene = bpy.context.scene
    pivot, inplace, norm = build_hierarchy(scene)
    # Importers add helper meshes (bone custom shapes) in hidden collections: skip them.
    bone_shapes = {b.custom_shape for o in scene.objects if o.type == "ARMATURE" for b in o.pose.bones if b.custom_shape}
    meshes = [o for o in scene.objects
              if o.type == "MESH" and o not in bone_shapes and not o.hide_render and o.visible_get()]
    armatures = [o for o in scene.objects if o.type == "ARMATURE"]
    animated = [o for o in scene.objects if o.animation_data is not None and o.type != "EMPTY"]
    armature = max(armatures, key=lambda a: len(a.pose.bones)) if armatures else None
    if armature is not None and armature.animation_data is None:
        armature.animation_data_create()
        animated.append(armature)
    root_bone = find_root_bone(armature) if armature else None
    for obj in animated:
        _REST[obj.name] = obj.matrix_basis.copy()
    if args.shading == "toon" and args.engine != "eevee":
        log("toon shading needs EEVEE; using --shading lit with the workbench engine.")
        args.shading = "lit"
    make_matte(args.keep_specular)
    if args.shading == "toon":
        make_toon(args.tones, args.grain)

    clips = collect_clips(args, animated)
    rest_name = clean_name(args.add_rest_clip) if args.add_rest_clip else ""
    if rest_name and rest_name not in [c[0] for c in clips] and clips[0][1] is not None:
        frame = float(scene.frame_current)
        clips.insert(0, (rest_name, None, frame, frame))   # no action = the rest pose
    log(f"clips: {[c[0] for c in clips]} | dirs: {dirs} | root bone: {root_bone.name if root_bone else None}")
    stage = Stage(scene, pivot, inplace, armature, root_bone, args.root_motion == "strip")
    if str(args.yaw_offset).lower() == "auto":
        activate_clip(None, animated)                 # the rest pose
        bpy.context.view_layer.update()
        if armature:
            detected, how = detect_yaw(armature, meshes)
        else:
            detected = squared_yaw(box_alignment(sample_points(meshes)), args.static_front)
            how = f"no rig: walls squared near {args.static_front:g}"
        args.yaw_offset = detected or 0.0
        if detected is None:
            log(f"facing: unknown ({how}); assuming the model faces -Y. Use --yaw-offset if the S row is wrong.")
        else:
            log(f"facing: turned {detected:.1f} degrees ({how})")
    else:
        args.yaw_offset = float(args.yaw_offset)
    pivot.rotation_euler = (0.0, 0.0, math.radians(args.yaw_offset))

    # Normalise: 1 unit tall, standing on the origin, using the first frame of the first clip.
    activate_clip(clips[0][1], animated)
    stage.pose(clips[0][2], None)
    pts = sample_points(meshes)
    lo, hi = pts.min(axis=0), pts.max(axis=0)
    height = max(hi[2] - lo[2], 1e-6)
    scale = 1.0 / height
    centre = np.array([(lo[0] + hi[0]) / 2.0, (lo[1] + hi[1]) / 2.0, lo[2]])
    # `pts` are in world space; undo the pivot yaw to place the model in pivot space.
    inv = np.array(pivot.matrix_world.inverted(), dtype=np.float64)
    centre_local = inv[:3, :3] @ centre + inv[:3, 3]
    footprint = ((hi[0] - lo[0]) * scale, (hi[1] - lo[1]) * scale)
    norm.scale = (scale, scale, scale)
    norm.location = tuple(-scale * centre_local)
    bpy.context.view_layer.update()
    if stage.strip_root:
        stage.anchor = stage.measure_root(clips[0][2])

    # Pass 1: measure the drift of every clip and the extents over everything.
    e = math.radians(elevation)
    plans, max_x, max_up, max_down = [], 1e-6, 1e-6, 1e-6
    fps = scene.render.fps / max(scene.render.fps_base, 1e-6)
    for name, action, first, last in clips:
        activate_clip(action, animated)
        if args.loop == "auto" and last > first:
            cut, how = stage.find_loop_end(first, last, fps, args.loop_min, args.loop_max)
            if how != "full" and cut < last:
                note = "loops cleanly" if how == "auto" else "closest return to the start pose; may pop"
                log(f"{name}: using {(cut - first) / fps:.2f}s of {(last - first) / fps:.2f}s ({note})")
                last = cut
        drift = None
        if stage.strip_root:
            drift = (stage.measure_root(first), stage.measure_root(last), first, last)
        times = frame_times(first, last, args.frames)
        for time in times:
            stage.pose(time, drift)
            p = sample_points(meshes, max_points=6000)
            for d in dirs:
                a = math.radians(YAW[d])  # the pivot yaw_offset is already inside `p`
                x = p[:, 0] * math.cos(a) - p[:, 1] * math.sin(a)
                y = p[:, 0] * math.sin(a) + p[:, 1] * math.cos(a)
                screen_y = y * math.sin(e) + p[:, 2] * math.cos(e)
                max_x = max(max_x, float(np.abs(x).max()))
                max_up = max(max_up, float(screen_y.max()))
                max_down = max(max_down, float(-screen_y.min()))
        plans.append({"name": name, "action": action, "drift": drift, "times": times,
                      "duration": (last - first) / fps if last > first else 0.0})

    m = args.margin
    if cell == 0:
        if not args.units_per_px:
            raise SystemExit("--cell 0 needs --units-per-px (the scale decides the size)")
        needed = max(2.0 * max_x, max_up + max_down) / args.units_per_px + 2 * m
        cell = int(math.ceil(needed / 8.0) * 8)
    usable = max(cell - 2 * m, 1)
    if args.foot_y is None:
        # Fill the cell and let the foot row fall where the content needs it.
        fit = max(2.0 * max_x / usable, (max_up + max_down) / usable)
    else:
        fit = max(
            2.0 * max_x / usable,
            max_up / max(foot_y - m, 1),
            max_down / max(cell - foot_y - m, 1),
        )
    units_per_px = args.units_per_px or fit
    if args.units_per_px and args.units_per_px < fit * 0.999:
        log(f"WARNING: --units-per-px {args.units_per_px:.5f} is tighter than the fit {fit:.5f}; frames may clip.")
    if args.foot_y is None:
        foot_y = cell - m - int(math.ceil(max_down / units_per_px))

    resolution = cell * args.supersample
    setup_render(scene, args, resolution)
    setup_camera(scene, elevation, cell, foot_y, units_per_px)

    # Pass 2: render.
    total = sum(len(p["times"]) for p in plans) * len(dirs)
    done = 0
    for plan in plans:
        activate_clip(plan["action"], animated)
        for d in dirs:
            pivot.rotation_euler = (0.0, 0.0, math.radians(YAW[d] + args.yaw_offset))
            for index, time in enumerate(plan["times"]):
                stage.pose(time, plan["drift"])
                scene.render.filepath = os.path.join(out_dir, plan["name"], d, f"f{index:02d}")
                bpy.ops.render.render(write_still=True)
                done += 1
        log(f"{plan['name']}: {done}/{total} frames")

    meta = {
        "source": os.path.basename(source),
        "view": args.view,
        "elevation": elevation,
        "dirs": dirs,
        "cell": cell,
        "foot_y": foot_y,
        "supersample": args.supersample,
        "units_per_px": units_per_px,
        "character_height_px": round(1.0 * math.cos(e) / units_per_px, 2),
        # Size of the first pose on the ground, in model heights, as seen facing the camera (width, depth).
        "footprint": [round(float(footprint[0]), 4), round(float(footprint[1]), 4)],
        "clips": [{"name": p["name"], "frames": len(p["times"]), "duration": round(p["duration"], 4)} for p in plans],
    }
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "render_meta.json"), "w", encoding="utf-8") as fh:
        json.dump(meta, fh, indent=2)
    log(f"done: {done} frames -> {out_dir} (units_per_px={units_per_px:.5f})")


if __name__ == "__main__":
    main()
