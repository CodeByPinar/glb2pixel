#!/usr/bin/env python3
"""glb2pixel: rigged 3D model -> directional pixel-art sprite sheets -> Godot 4.

    python scripts/glb2pixel.py hero.glb --name hero
    python scripts/glb2pixel.py hero.glb --name hero --view topdown4 --cell 48 --godot path/to/project

Steps (each script also runs on its own):
    1. render_directions.py  (inside Blender)  model -> supersampled frames per direction
    2. pixelize.py                             frames -> palette-locked pixel sprites + atlas
    3. export_godot.py       (with --godot)    atlas -> SpriteFrames + scene

Needs Blender 4.2+ (found via --blender, the BLENDER environment variable or PATH)
and Python with numpy + pillow.
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import export_godot  # noqa: E402
import pixelize  # noqa: E402

BLENDER_GUESSES = [
    r"C:\Program Files\Blender Foundation",
    "/Applications/Blender.app/Contents/MacOS/Blender",
    "/usr/bin/blender",
    "/snap/bin/blender",
]


def find_blender(explicit: str | None) -> str:
    if explicit and not Path(explicit).is_file():
        raise SystemExit(f"--blender {explicit!r} is not a file.")
    for candidate in (explicit, os.environ.get("BLENDER"), shutil.which("blender")):
        if candidate and Path(candidate).is_file():
            return str(candidate)
    for guess in BLENDER_GUESSES:
        path = Path(guess)
        if path.is_file():
            return str(path)
        if path.is_dir():  # Windows: one sub-folder per installed version
            found = sorted(path.glob("*/blender.exe"), reverse=True)
            if found:
                return str(found[0])
    raise SystemExit(
        "Blender was not found. Install Blender 4.2 or newer, then pass --blender <path to blender>, "
        "or set the BLENDER environment variable."
    )


def run_blender(blender: str, args: argparse.Namespace, raw_dir: Path) -> None:
    cmd = [
        blender, "--background", "--python", str(HERE / "render_directions.py"), "--",
        "--input", str(args.input), "--out", str(raw_dir),
        "--view", args.view, "--cell", str(args.cell), "--frames", str(args.frames),
        "--supersample", str(args.supersample), "--margin", str(args.margin),
        "--root-motion", args.root_motion, "--engine", args.engine, "--shading", args.shading,
        "--yaw-offset", str(args.yaw_offset), "--loop", args.loop, "--loop-max", str(args.loop_max),
        "--static-front", str(args.static_front), "--tones", str(args.tones), "--grain", str(args.grain),
    ]
    for flag, value in (("--elevation", args.elevation), ("--foot-y", args.foot_y),
                        ("--units-per-px", args.units_per_px)):
        if value is not None:
            cmd += [flag, str(value)]
    for flag, value in (("--anims", args.anims), ("--rename", args.rename), ("--add-rest-clip", args.add_rest_clip)):
        if value:
            cmd += [flag, value]
    if args.keep_specular:
        cmd.append("--keep-specular")

    tail: list[str] = []
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                            encoding="utf-8", errors="replace")
    assert proc.stdout is not None
    for line in proc.stdout:
        line = line.rstrip()
        tail = (tail + [line])[-40:]
        if line.startswith("[render_directions]") or args.verbose:
            print(line, flush=True)
    if proc.wait() != 0 or not (raw_dir / "render_meta.json").exists():
        print("\n".join(tail), file=sys.stderr)
        raise SystemExit("Blender render failed (last lines of its log are above).")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("input", type=Path, help="Rigged model: .glb / .gltf / .fbx / .blend")
    ap.add_argument("--name", default=None, help="Character name (default: the file name)")
    ap.add_argument("--out", type=Path, default=None, help="Output folder (default: ./pixel_chars/<name>)")
    ap.add_argument("--blender", default=None, help="Path to the Blender executable")

    g = ap.add_argument_group("camera and framing")
    g.add_argument("--view", default="iso8", choices=["iso8", "iso4", "topdown4", "topdown8", "side2"])
    g.add_argument("--elevation", type=float, default=None, help="Camera elevation in degrees")
    g.add_argument("--cell", type=int, default=64, help="Sprite cell size in pixels (0 = fit to --units-per-px)")
    g.add_argument("--static-front", type=float, default=270.0, help="Front turn for models without a rig")
    g.add_argument("--foot-y", type=int, default=None, help="Fixed foot pivot row (default: fitted)")
    g.add_argument("--margin", type=int, default=3)
    g.add_argument("--units-per-px", type=float, default=None, help="Reuse the scale of another character")
    g.add_argument("--yaw-offset", default="auto", help="'auto' (from left/right bone names) or degrees")

    g = ap.add_argument_group("animation")
    g.add_argument("--frames", type=int, default=8, help="Frames per clip")
    g.add_argument("--anims", default="", help="Comma list of clip-name substrings to keep")
    g.add_argument("--rename", default="", help="Comma list of old:new clip names")
    g.add_argument("--add-rest-clip", default="", metavar="NAME",
                   help="Add a one-frame clip of the rest pose under this name if the file has none (e.g. idle)")
    g.add_argument("--root-motion", default="strip", choices=["strip", "keep"])
    g.add_argument("--loop", default="auto", choices=["auto", "full"],
                   help="auto: cut a long clip where the pose returns to its start")
    g.add_argument("--loop-max", type=float, default=4.0, help="How far into a clip to look for a loop, seconds")
    g.add_argument("--fps", type=float, default=None, help="Override playback speed")

    g = ap.add_argument_group("look")
    g.add_argument("--supersample", type=int, default=4)
    g.add_argument("--engine", default="eevee", choices=["eevee", "workbench"])
    g.add_argument("--shading", default="toon", choices=["toon", "lit", "flat"],
                   help="toon: two flat tones with a cool shadow; lit: smooth; flat: no shading")
    g.add_argument("--keep-specular", action="store_true")
    g.add_argument("--tones", type=int, default=2, choices=[2, 3], help="Cel tones; 3 adds a half tone")
    g.add_argument("--grain", type=float, default=0.0,
                   help="Mottle flat colours in small stepped patches, for models without textures (try 0.1)")
    g.add_argument("--colors", type=int, default=24, help="Palette size (2-64)")
    g.add_argument("--palette", type=Path, default=None, help="Fixed palette: .hex, .gpl or an image")
    g.add_argument("--outline", default="outer", choices=["outer", "none"])
    g.add_argument("--outline-color", default="tinted", help="'tinted', 'dark' or a colour like #1a1423")

    g = ap.add_argument_group("godot")
    g.add_argument("--godot", type=Path, default=None, help="Godot project folder to export into")
    g.add_argument("--res-dir", default=None, help="Folder inside the project (default: characters/<name>)")
    g.add_argument("--init-project", action="store_true", help="Create a minimal demo project if none exists")

    ap.add_argument("--keep-raw", action="store_true", help="Keep the supersampled Blender frames")
    ap.add_argument("--verbose", action="store_true", help="Show the full Blender log")
    args = ap.parse_args(argv)

    if not args.input.is_file():
        ap.error(f"Input file not found: {args.input}")
    if not 2 <= args.colors <= 64:
        ap.error("--colors must be between 2 and 64")
    args.input = args.input.resolve()
    name = args.name or args.input.stem.lower().replace(" ", "_")
    out_dir = (args.out or Path("pixel_chars") / name).resolve()
    raw_dir = out_dir / "raw"
    if raw_dir.exists():
        shutil.rmtree(raw_dir)

    blender = find_blender(args.blender)
    print(f"[glb2pixel] 1/3 rendering {args.input.name} with {blender}", flush=True)
    run_blender(blender, args, raw_dir)

    print("[glb2pixel] 2/3 pixelizing", flush=True)
    result = pixelize.run(raw_dir, out_dir, name, colors=args.colors, palette_file=args.palette,
                          outline=args.outline, outline_color=args.outline_color, fps=args.fps)
    for clip_name, clip in result["clips"].items():
        print(f"[glb2pixel]     {clip_name}: {clip['frames']} frames x {len(result['dirs'])} dirs @ {clip['fps']} fps")
    for warning in result["warnings"]:
        print(f"[glb2pixel] WARNING: {warning}")
    if not args.keep_raw:
        shutil.rmtree(raw_dir, ignore_errors=True)

    if args.godot:
        print("[glb2pixel] 3/3 exporting to Godot", flush=True)
        exported = export_godot.export(out_dir / f"{name}.json", args.godot.resolve(), args.res_dir, args.init_project)
        print(f"[glb2pixel]     {exported['scene']} ({len(exported['animations'])} animations)")
    else:
        print("[glb2pixel] 3/3 skipped (pass --godot <project folder> to export SpriteFrames + scene)")

    print(f"[glb2pixel] done -> {out_dir}")
    print(f"[glb2pixel] check the preview GIFs in {out_dir / 'preview'} before using the sheets")
    return 0


if __name__ == "__main__":
    sys.exit(main())
