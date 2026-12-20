#!/usr/bin/env python3
"""Write a Godot 4 SpriteFrames resource and a ready-to-use scene for a sprite atlas.

    python scripts/export_godot.py --meta out/hero/hero.json --project path/to/godot_project

Creates inside the Godot project (default folder: res://characters/<name>/)

    <name>_atlas.png             copy of the atlas
    <name>_frames.tres           SpriteFrames, one animation per "<clip>_<DIR>"
    <name>_shadow.png            soft shadow drawn under the feet
    <name>.tscn                  CharacterBody2D + shadow + AnimatedSprite2D, foot pivot at the origin
    character_directional.gd     movement / facing script (copied once, never overwritten)

With --init-project it also writes a minimal project.godot, a pastel floor and main.tscn so the
character can be walked around immediately (only if no project.godot exists).

Needs only the Python standard library.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

GODOT_DIR = Path(__file__).resolve().parent.parent / "godot"
TEMPLATE_SCRIPT = GODOT_DIR / "character_directional.gd"
FLOOR_SCRIPT = GODOT_DIR / "demo_floor.gd"


def node_name(name: str) -> str:
    parts = [p for p in "".join(c if c.isalnum() else " " for c in name).split() if p]
    return "".join(p[:1].upper() + p[1:] for p in parts) or "Character"


def build_sprite_frames(meta: dict, atlas_res_path: str) -> str:
    """Text of a Godot 4 SpriteFrames .tres for the atlas described by `meta`."""
    cell, dirs = meta["cell"], meta["dirs"]
    subs: list[str] = []
    animations: list[str] = []
    counter = 0
    for clip_name, clip in meta["clips"].items():
        for d, dir_name in enumerate(dirs):
            frames = []
            for f in range(clip["frames"]):
                sub_id = f"AtlasTexture_{counter}"
                counter += 1
                x, y = f * cell, (clip["row"] + d) * cell
                subs.append(
                    f'[sub_resource type="AtlasTexture" id="{sub_id}"]\n'
                    f'atlas = ExtResource("1")\n'
                    f"region = Rect2({x}, {y}, {cell}, {cell})\n"
                )
                frames.append('{\n"duration": 1.0,\n"texture": SubResource("%s")\n}' % sub_id)
            animations.append(
                "{\n"
                f'"frames": [{", ".join(frames)}],\n'
                f'"loop": {"true" if clip.get("loop", True) else "false"},\n'
                f'"name": &"{clip_name}_{dir_name}",\n'
                f'"speed": {float(clip["fps"])}\n'
                "}"
            )
    header = f'[gd_resource type="SpriteFrames" load_steps={counter + 2} format=3]\n'
    ext = f'[ext_resource type="Texture2D" path="{atlas_res_path}" id="1"]\n'
    body = "[resource]\nanimations = [" + ", ".join(animations) + "]\n"
    return "\n".join([header, ext, *subs, body])


def build_scene(meta: dict, frames_res_path: str, script_res_path: str, shadow_res_path: str | None = None) -> str:
    cell, foot_y = meta["cell"], meta["foot"][1]
    dirs = ", ".join(f'"{d}"' for d in meta["dirs"])
    clips = list(meta["clips"])
    first = "idle" if "idle" in clips else clips[0]
    # AnimatedSprite2D is centred: shift it so the foot pivot sits on the node origin.
    offset_y = cell / 2.0 - foot_y
    lines = [f"[gd_scene load_steps={5 if shadow_res_path else 4} format=3]", ""]
    lines += [f'[ext_resource type="SpriteFrames" path="{frames_res_path}" id="1"]',
              f'[ext_resource type="Script" path="{script_res_path}" id="2"]']
    if shadow_res_path:
        lines.append(f'[ext_resource type="Texture2D" path="{shadow_res_path}" id="3"]')
    lines += ["",
              '[sub_resource type="CircleShape2D" id="foot"]',
              f"radius = {max(cell * 0.07, 3.0):g}",
              "",
              f'[node name="{node_name(meta["name"])}" type="CharacterBody2D"]',
              "y_sort_enabled = true",
              'script = ExtResource("2")',
              f"directions = PackedStringArray({dirs})",
              ""]
    if shadow_res_path:
        # Listed before the sprite, so it is drawn underneath it.
        lines += ['[node name="Shadow" type="Sprite2D" parent="."]',
                  "modulate = Color(0.16, 0.12, 0.27, 0.32)",
                  "texture_filter = 1",
                  'texture = ExtResource("3")',
                  ""]
    # A small circle at the feet: enough to be stopped by walls without snagging on corners.
    lines += ['[node name="Foot" type="CollisionShape2D" parent="."]',
              'shape = SubResource("foot")',
              ""]
    lines += ['[node name="Sprite" type="AnimatedSprite2D" parent="."]',
              "texture_filter = 1",
              'sprite_frames = ExtResource("1")',
              f'animation = &"{first}_{meta["dirs"][0]}"',
              f"offset = Vector2(0, {offset_y:g})",
              ""]
    return "\n".join(lines)


PROJECT_GODOT = """config_version=5

[application]

config/name="glb2pixel demo"
run/main_scene="res://main.tscn"
config/features=PackedStringArray("4.3")

[display]

window/size/viewport_width=320
window/size/viewport_height=180
window/size/window_width_override=1280
window/size/window_height_override=720
window/stretch/mode="viewport"

[rendering]

textures/canvas_textures/default_texture_filter=0
"""


def build_main_scene(scene_res_path: str, name: str, isometric: bool) -> str:
    return (
        "[gd_scene load_steps=3 format=3]\n\n"
        f'[ext_resource type="PackedScene" path="{scene_res_path}" id="1"]\n'
        '[ext_resource type="Script" path="res://demo_floor.gd" id="2"]\n\n'
        '[node name="Main" type="Node2D"]\n'
        "y_sort_enabled = true\n\n"
        '[node name="Floor" type="Node2D" parent="."]\n'
        "z_index = -10\n"
        'script = ExtResource("2")\n'
        f"isometric = {'true' if isometric else 'false'}\n\n"
        f'[node name="{node_name(name)}" parent="." instance=ExtResource("1")]\n'
        "position = Vector2(160, 104)\n"
    )


def export(meta_path: Path, project: Path, res_dir: str | None = None, init_project: bool = False) -> dict:
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    name = meta["name"]
    res_dir = (res_dir or f"characters/{name}").strip("/")
    target = project / res_dir
    target.mkdir(parents=True, exist_ok=True)
    res = f"res://{res_dir}"

    atlas_file = f"{name}_atlas.png"
    shutil.copyfile(meta_path.parent / meta["atlas"], target / atlas_file)
    (target / f"{name}_frames.tres").write_text(
        build_sprite_frames(meta, f"{res}/{atlas_file}"), encoding="utf-8", newline="\n")
    script_target = target / "character_directional.gd"
    if not script_target.exists():
        shutil.copyfile(TEMPLATE_SCRIPT, script_target)
    shadow_res = None
    if meta.get("shadow") and (meta_path.parent / meta["shadow"]).exists():
        shutil.copyfile(meta_path.parent / meta["shadow"], target / f"{name}_shadow.png")
        shadow_res = f"{res}/{name}_shadow.png"
    (target / f"{name}.tscn").write_text(
        build_scene(meta, f"{res}/{name}_frames.tres", f"{res}/character_directional.gd", shadow_res),
        encoding="utf-8", newline="\n")

    created_project = False
    if init_project and not (project / "project.godot").exists():
        (project / "project.godot").write_text(PROJECT_GODOT, encoding="utf-8", newline="\n")
        shutil.copyfile(FLOOR_SCRIPT, project / "demo_floor.gd")
        (project / "main.tscn").write_text(
            build_main_scene(f"{res}/{name}.tscn", name, meta["view"].startswith("iso")),
            encoding="utf-8", newline="\n")
        created_project = True
    return {"scene": f"{res}/{name}.tscn", "frames": f"{res}/{name}_frames.tres", "folder": str(target),
            "animations": [f"{c}_{d}" for c in meta["clips"] for d in meta["dirs"]], "created_project": created_project}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--meta", required=True, type=Path, help="<name>.json written by pixelize.py")
    ap.add_argument("--project", required=True, type=Path, help="Godot project folder (where project.godot lives)")
    ap.add_argument("--res-dir", default=None, help="Folder inside the project (default: characters/<name>)")
    ap.add_argument("--init-project", action="store_true", help="Create a minimal demo project if none exists")
    args = ap.parse_args(argv)
    if not args.init_project and not (args.project / "project.godot").exists():
        ap.error(f"{args.project} has no project.godot (pass --init-project to create a demo project)")
    result = export(args.meta, args.project, args.res_dir, args.init_project)
    print(f"[export_godot] {len(result['animations'])} animations -> {result['folder']}")
    print(f"[export_godot] scene: {result['scene']}")
    if result["created_project"]:
        print("[export_godot] created demo project (project.godot + main.tscn); move with the arrow keys")
    return 0


if __name__ == "__main__":
    sys.exit(main())
