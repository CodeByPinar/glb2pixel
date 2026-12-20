#!/usr/bin/env python3
"""Collect a folder of glb2pixel characters into one catalog, a poster and a Godot gallery.

    python scripts/build_catalog.py --library library
    python scripts/build_catalog.py --library library --godot gallery_project

Expects one sub-folder per character, as written by glb2pixel.py:

    library/<id>/<id>.json, <id>_atlas.png, <id>_shadow.png, ...

and optionally library/characters.json with titles, kinds and the prompts the
models were generated from. Writes

    library/CATALOG.json     machine-readable index of every character
    library/showcase.png     poster: every character, front view, with its name
    library/showcase.gif     every character walking
    <godot>/gallery.tscn     (with --godot) all characters on one floor; the first follows the arrow keys

Needs: numpy, pillow.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import export_godot  # noqa: E402

BACKGROUND = (150, 205, 160)
TILE_A, TILE_B = (158, 211, 167), (146, 201, 156)
INK = (46, 62, 58)
SHADOW = (40, 30, 70, 80)


def load_characters(library: Path) -> list[dict]:
    spec_path = library / "characters.json"
    spec = json.loads(spec_path.read_text(encoding="utf-8")) if spec_path.exists() else {"characters": []}
    described = {c["id"]: c for c in spec.get("characters", [])}
    order = list(described) + sorted(p.name for p in library.iterdir() if p.is_dir() and p.name not in described)
    characters = []
    for cid in order:
        meta_path = library / cid / f"{cid}.json"
        if not meta_path.exists():
            continue
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        info = described.get(cid, {})
        characters.append({
            "id": cid,
            "title": info.get("title", cid.replace("_", " ").title()),
            "kind": info.get("kind", "character"),
            "topology": info.get("topology"),
            "prompt": info.get("prompt"),
            "negative_prompt": info.get("negative_prompt"),
            "meta": meta,
            "folder": library / cid,
        })
    return characters, {k: v for k, v in spec.items() if k != "characters"}


def catalog_entry(character: dict) -> dict:
    meta, cid = character["meta"], character["id"]
    entry = {
        "id": cid,
        "title": character["title"],
        "kind": character["kind"],
        "topology": character["topology"],
        "view": meta["view"],
        "cell": meta["cell"],
        "foot": meta["foot"],
        "dirs": meta["dirs"],
        "palette_colors": meta["palette_colors"],
        "clips": {name: {"frames": c["frames"], "fps": c["fps"], "loop": c["loop"], "row": c["row"]}
                  for name, c in meta["clips"].items()},
        "files": {
            "atlas": f"{cid}/{meta['atlas']}",
            "meta": f"{cid}/{cid}.json",
            "shadow": f"{cid}/{meta['shadow']}" if meta.get("shadow") else None,
            "palette": f"{cid}/{cid}_palette.hex",
            "sheets": {name: f"{cid}/{c['sheet']}" for name, c in meta["clips"].items()},
        },
        "prompt": character["prompt"],
        "negative_prompt": character["negative_prompt"],
    }
    return {k: v for k, v in entry.items() if v is not None}


def _frame(character: dict, clip: str, direction: str, index: int) -> Image.Image:
    meta = character["meta"]
    clips = meta["clips"]
    clip = clip if clip in clips else next(iter(clips))
    direction = direction if direction in meta["dirs"] else meta["dirs"][0]
    cell = meta["cell"]
    row = clips[clip]["row"] + meta["dirs"].index(direction)
    col = index % clips[clip]["frames"]
    atlas = Image.open(character["folder"] / meta["atlas"]).convert("RGBA")
    return atlas.crop((col * cell, row * cell, (col + 1) * cell, (row + 1) * cell))


def _font(size: int):
    try:
        return ImageFont.load_default(size=size)
    except TypeError:  # Pillow < 10.1
        return ImageFont.load_default()


def _tile(character: dict, clip: str, direction: str, index: int, scale: int, color) -> Image.Image:
    meta = character["meta"]
    cell = meta["cell"]
    tile = Image.new("RGBA", (cell, cell), (*color, 255))
    shadow_path = character["folder"] / meta["shadow"] if meta.get("shadow") else None
    if shadow_path and shadow_path.exists():
        mask = Image.open(shadow_path).convert("RGBA").getchannel("A").point(lambda a: SHADOW[3] if a else 0)
        blob = Image.new("RGBA", mask.size, SHADOW)
        blob.putalpha(mask)
        tile.alpha_composite(blob, (meta["foot"][0] - blob.width // 2, meta["foot"][1] - blob.height // 2))
    tile.alpha_composite(_frame(character, clip, direction, index))
    return tile.resize((cell * scale, cell * scale), Image.Resampling.NEAREST)


def _sheet(characters: list[dict], clip: str, direction: str, index: int, columns: int, scale: int,
           labels: bool, title: str | None) -> Image.Image:
    cell = max(c["meta"]["cell"] for c in characters) * scale
    label_h = 26 if labels else 0
    header = 58 if title else 0
    rows = (len(characters) + columns - 1) // columns
    sheet = Image.new("RGBA", (columns * cell, header + rows * (cell + label_h)), (*BACKGROUND, 255))
    draw = ImageDraw.Draw(sheet)
    if title:
        draw.text((sheet.width // 2, header // 2), title, fill=INK, font=_font(26), anchor="mm")
    for i, character in enumerate(characters):
        col, row = i % columns, i // columns
        x, y = col * cell, header + row * (cell + label_h)
        color = TILE_A if (col + row) % 2 == 0 else TILE_B
        draw.rectangle((x, y, x + cell - 1, y + cell + label_h - 1), fill=color)
        tile = _tile(character, clip, direction, index, scale, color)
        sheet.alpha_composite(tile, (x + (cell - tile.width) // 2, y + (cell - tile.height) // 2))
        if labels:
            draw.text((x + cell // 2, y + cell + label_h // 2 - 2), character["title"], fill=INK,
                      font=_font(15), anchor="mm")
    return sheet


def write_showcase(characters: list[dict], library: Path, columns: int, scale: int, title: str) -> None:
    _sheet(characters, "idle", "S", 0, columns, scale, True, title).convert("RGB").save(library / "showcase.png")
    frames = [_sheet(characters, "walk", "SE", i, columns, scale, False, None).convert("RGB")
              .quantize(colors=255, dither=Image.Dither.NONE) for i in range(8)]
    frames[0].save(library / "showcase.gif", save_all=True, append_images=frames[1:], duration=140, loop=0)


def write_gallery(characters: list[dict], project: Path, columns: int = 7) -> str:
    """Export every character into a Godot project and lay them out on one floor."""
    project.mkdir(parents=True, exist_ok=True)
    width, height = 480, 270
    if not (project / "project.godot").exists():
        text = export_godot.PROJECT_GODOT.replace("viewport_width=320", f"viewport_width={width}")
        text = text.replace("viewport_height=180", f"viewport_height={height}")
        text = text.replace('run/main_scene="res://main.tscn"', 'run/main_scene="res://gallery.tscn"')
        text = text.replace('"glb2pixel demo"', '"glb2pixel gallery"')
        (project / "project.godot").write_text(text, encoding="utf-8", newline="\n")
    shutil.copyfile(export_godot.FLOOR_SCRIPT, project / "demo_floor.gd")

    scenes = [export_godot.export(c["folder"] / f"{c['id']}.json", project)["scene"] for c in characters]
    isometric = characters[0]["meta"]["view"].startswith("iso")
    lines = [f"[gd_scene load_steps={len(scenes) + 2} format=3]", "",
             '[ext_resource type="Script" path="res://demo_floor.gd" id="floor"]']
    lines += [f'[ext_resource type="PackedScene" path="{scene}" id="c{i}"]' for i, scene in enumerate(scenes)]
    lines += ["", '[node name="Gallery" type="Node2D"]', "y_sort_enabled = true", "",
              '[node name="Floor" type="Node2D" parent="."]', "z_index = -10", 'script = ExtResource("floor")',
              f"isometric = {'true' if isometric else 'false'}", f"area = Vector2({width}, {height})", ""]
    rows = (len(characters) + columns - 1) // columns
    step_x, step_y = width / (columns + 1), height / (rows + 1)
    for i, character in enumerate(characters):
        x = round(step_x * (i % columns + 1))
        y = round(step_y * (i // columns + 1) + 22)
        lines += [f'[node name="{export_godot.node_name(character["id"])}" parent="." instance=ExtResource("c{i}")]',
                  f"position = Vector2({x}, {y})"]
        if i > 0:
            lines.append("use_keyboard = false")     # only the first one follows the arrow keys
        lines.append("")
    (project / "gallery.tscn").write_text("\n".join(lines), encoding="utf-8", newline="\n")
    return "res://gallery.tscn"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--library", required=True, type=Path, help="Folder with one sub-folder per character")
    ap.add_argument("--columns", type=int, default=5, help="Characters per row in the poster")
    ap.add_argument("--scale", type=int, default=3, help="Pixel scale of the poster")
    ap.add_argument("--title", default="glb2pixel character library")
    ap.add_argument("--godot", type=Path, default=None, help="Godot project folder for the gallery scene")
    args = ap.parse_args(argv)

    characters, extra = load_characters(args.library)
    if not characters:
        ap.error(f"No characters found in {args.library}")
    catalog = {**extra, "count": len(characters),
               "kinds": {k: sum(c["kind"] == k for c in characters) for k in sorted({c["kind"] for c in characters})},
               "characters": [catalog_entry(c) for c in characters]}
    (args.library / "CATALOG.json").write_text(json.dumps(catalog, indent=2), encoding="utf-8")
    write_showcase(characters, args.library, args.columns, args.scale, args.title)
    print(f"[build_catalog] {len(characters)} characters -> {args.library / 'CATALOG.json'}")
    print(f"[build_catalog] poster: {args.library / 'showcase.png'}, animation: {args.library / 'showcase.gif'}")
    if args.godot:
        scene = write_gallery(characters, args.godot)
        print(f"[build_catalog] Godot gallery: {scene} in {args.godot}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
