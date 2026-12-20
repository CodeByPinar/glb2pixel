#!/usr/bin/env python3
"""Turn supersampled 3D renders into game-resolution pixel sprites.

    python scripts/pixelize.py --raw work/hero/raw --out out/hero --name hero

Reads the frames and render_meta.json written by render_directions.py and writes

    <out>/<name>_atlas.png        every clip, one row per (clip, direction)
    <out>/<name>_<clip>.png       one sheet per clip, rows = directions
    <out>/<name>.json             cell size, foot pivot, clip rows, fps, QC report
    <out>/<name>_palette.png/.hex the shared palette
    <out>/<name>_shadow.png       a small ellipse to draw under the feet
    <out>/preview/<name>_<clip>.gif

What makes the result read as pixel art instead of a shrunken render
- One palette is shared by every frame, so colours never flicker between frames.
- Each output pixel takes the colour that covers most of its block (a vote),
  not the average, so there are no in-between "mixel" colours.
- Alpha is binary, lone speckles are cleaned up (eye shines are kept), and a 1px outline is added.
  By default the outline is tinted: a dark tone of whatever colour it touches.

Needs: numpy, pillow.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

# Perceptual-ish channel weights for nearest-colour search.
_WEIGHTS = np.array([2.0, 4.0, 3.0], dtype=np.float32)


# ------------------------------------------------------------------ palette

def nearest_index(pixels: np.ndarray, palette: np.ndarray, chunk: int = 65536) -> np.ndarray:
    """Index of the closest palette colour for every row of `pixels` (N, 3)."""
    pal = palette.astype(np.float32)
    out = np.empty(len(pixels), dtype=np.int32)
    for start in range(0, len(pixels), chunk):
        block = pixels[start:start + chunk].astype(np.float32)
        dist = (((block[:, None, :] - pal[None, :, :]) ** 2) * _WEIGHTS).sum(axis=2)
        out[start:start + chunk] = dist.argmin(axis=1)
    return out


def _luma(colors: np.ndarray) -> np.ndarray:
    return colors.astype(np.float32) @ np.array([0.299, 0.587, 0.114], dtype=np.float32)


def build_palette(pixels: np.ndarray, colors: int, iterations: int = 6) -> np.ndarray:
    """Median-cut start refined by a few k-means steps. Returns (K, 3) uint8, dark to light."""
    if len(pixels) == 0:
        raise ValueError("No opaque pixels to build a palette from.")
    pixels = np.ascontiguousarray(pixels, dtype=np.uint8)
    strip = Image.fromarray(pixels.reshape(-1, 1, 3), "RGB")
    quantized = strip.quantize(colors=colors, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    used = np.unique(np.asarray(quantized))
    flat = np.array(quantized.getpalette(), dtype=np.float32).reshape(-1, 3)
    palette = flat[used]
    for _ in range(iterations):
        index = nearest_index(pixels, palette)
        for c in range(len(palette)):
            members = pixels[index == c]
            if len(members):
                palette[c] = members.mean(axis=0)
    palette = np.unique(np.clip(np.rint(palette), 0, 255).astype(np.uint8), axis=0)
    return palette[np.argsort(_luma(palette), kind="stable")]


def load_palette(path: Path) -> np.ndarray:
    """Palette from a .hex file (one RRGGBB per line), a .gpl file or any image."""
    suffix = path.suffix.lower()
    colors: list[tuple[int, int, int]] = []
    if suffix in (".hex", ".txt"):
        for line in path.read_text(encoding="utf-8").splitlines():
            token = line.strip().lstrip("#")
            if len(token) >= 6:
                colors.append(tuple(int(token[i:i + 2], 16) for i in (0, 2, 4)))
    elif suffix == ".gpl":
        for line in path.read_text(encoding="utf-8").splitlines():
            parts = line.split()
            if len(parts) >= 3 and all(p.isdigit() for p in parts[:3]):
                colors.append(tuple(int(p) for p in parts[:3]))
    else:
        rgba = np.asarray(Image.open(path).convert("RGBA")).reshape(-1, 4)
        colors = [tuple(c) for c in np.unique(rgba[rgba[:, 3] > 127][:, :3], axis=0)]
    if not colors:
        raise ValueError(f"No colours found in palette file {path}")
    if len(colors) > 256:
        raise ValueError(f"{path} has {len(colors)} colours; a palette file may hold at most 256.")
    palette = np.unique(np.array(colors, dtype=np.uint8), axis=0)
    return palette[np.argsort(_luma(palette), kind="stable")]


def parse_hex(text: str) -> tuple[int, int, int]:
    token = text.strip().lstrip("#")
    if len(token) != 6:
        raise ValueError(f"Expected a colour like #1a1423, got {text!r}")
    return tuple(int(token[i:i + 2], 16) for i in (0, 2, 4))


_OUTLINE_INK = np.array([44.0, 28.0, 62.0], dtype=np.float32)   # deep plum the tinted outline leans to


def tint_outline(colors: np.ndarray) -> np.ndarray:
    """Outline tone for each sprite colour: darker, and pulled a little towards plum.

    A hair-coloured outline around hair and a skin-coloured one around skin
    reads softer than one black line around everything.
    """
    c = colors.astype(np.float32)
    return np.clip(np.rint(c * 0.46 * 0.72 + _OUTLINE_INK * 0.28), 0, 255).astype(np.uint8)


def auto_outline_color(palette: np.ndarray) -> tuple[int, int, int]:
    """A cool, near-black tone derived from the darkest palette colour."""
    darkest = palette[np.argmin(_luma(palette))].astype(np.float32)
    tinted = darkest * 0.45 + np.array([8.0, 6.0, 14.0], dtype=np.float32)
    return tuple(int(v) for v in np.clip(np.rint(tinted), 0, 255))


# ------------------------------------------------------------------ per frame

def downsample_vote(index_hi: np.ndarray, opaque_hi: np.ndarray, factor: int, colors: int,
                    alpha_threshold: float = 0.5) -> tuple[np.ndarray, np.ndarray]:
    """Majority vote of palette indices per factor x factor block.

    Returns (index, opaque) at 1/factor resolution. A pixel is opaque when at
    least `alpha_threshold` of its block is covered.
    """
    h, w = index_hi.shape[0] // factor, index_hi.shape[1] // factor
    idx = index_hi[:h * factor, :w * factor].reshape(h, factor, w, factor).transpose(0, 2, 1, 3).reshape(h, w, -1)
    opq = opaque_hi[:h * factor, :w * factor].reshape(h, factor, w, factor).transpose(0, 2, 1, 3).reshape(h, w, -1)
    coverage = opq.mean(axis=2)
    votes = np.zeros((h, w, colors), dtype=np.int32)
    for c in range(colors):
        votes[:, :, c] = ((idx == c) & opq).sum(axis=2)
    return votes.argmax(axis=2).astype(np.int32), coverage >= alpha_threshold


def _neighbours(mask: np.ndarray, diagonal: bool) -> np.ndarray:
    """Number of set neighbours for every pixel (edges count as empty)."""
    padded = np.pad(mask.astype(np.int32), 1)
    h, w = mask.shape
    steps = [(-1, 0), (1, 0), (0, -1), (0, 1)]
    if diagonal:
        steps += [(-1, -1), (-1, 1), (1, -1), (1, 1)]
    total = np.zeros((h, w), dtype=np.int32)
    for dy, dx in steps:
        total += padded[1 + dy:1 + dy + h, 1 + dx:1 + dx + w]
    return total


def remove_orphans(opaque: np.ndarray) -> np.ndarray:
    """Drop opaque pixels that touch no other opaque pixel."""
    return opaque & (_neighbours(opaque, diagonal=True) > 0)


def fill_pinholes(index: np.ndarray, opaque: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Fill transparent pixels fully enclosed by 4 opaque neighbours."""
    holes = (~opaque) & (_neighbours(opaque, diagonal=False) == 4)
    if holes.any():
        index = index.copy()
        left = np.roll(index, 1, axis=1)
        index[holes] = left[holes]
        opaque = opaque | holes
    return index, opaque


def despeckle(index: np.ndarray, opaque: np.ndarray, palette: np.ndarray, keep_highlight: float = 40.0) -> np.ndarray:
    """Replace lone pixels (no neighbour of the same colour) with the colour around them.

    Textured models leave single-pixel noise after the vote. A lone pixel that is
    clearly brighter than everything around it is kept: that is an eye shine or
    a glint, and removing those makes a face look dead.
    """
    h, w = index.shape
    luma = _luma(palette)[index]
    pad_idx = np.pad(index, 1, constant_values=-1)
    pad_opq = np.pad(opaque, 1)
    pad_luma = np.pad(np.where(opaque, luma, -1.0), 1, constant_values=-1.0)

    same = np.zeros((h, w), dtype=np.int32)
    brightest = np.full((h, w), -1.0, dtype=np.float32)
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            if dy == 0 and dx == 0:
                continue
            n_idx = pad_idx[1 + dy:1 + dy + h, 1 + dx:1 + dx + w]
            n_opq = pad_opq[1 + dy:1 + dy + h, 1 + dx:1 + dx + w]
            same += (n_idx == index) & n_opq
            brightest = np.maximum(brightest, pad_luma[1 + dy:1 + dy + h, 1 + dx:1 + dx + w])
    lone = opaque & (same == 0) & (brightest >= 0) & ~(luma - brightest > keep_highlight)
    if not lone.any():
        return index

    # Most common colour among the 4 touching pixels (first one wins a tie).
    sides = [(pad_idx[1 + dy:1 + dy + h, 1 + dx:1 + dx + w], pad_opq[1 + dy:1 + dy + h, 1 + dx:1 + dx + w])
             for dy, dx in ((1, 0), (-1, 0), (0, -1), (0, 1))]
    best_score = np.full((h, w), -1, dtype=np.int32)
    best_index = index.copy()
    for a_idx, a_opq in sides:
        score = np.zeros((h, w), dtype=np.int32)
        for b_idx, b_opq in sides:
            score += (a_idx == b_idx) & b_opq
        score = np.where(a_opq, score, -1)
        better = score > best_score
        best_index = np.where(better, a_idx, best_index)
        best_score = np.maximum(best_score, score)
    out = index.copy()
    fix = lone & (best_score > 0)
    out[fix] = best_index[fix]
    return out


def outline_mask(opaque: np.ndarray) -> np.ndarray:
    """Transparent pixels that touch the sprite on a 4-neighbour side."""
    return (~opaque) & (_neighbours(opaque, diagonal=False) > 0)


def neighbour_colors(rgb: np.ndarray, opaque: np.ndarray, where: np.ndarray) -> np.ndarray:
    """For each pixel in `where`, the colour of a touching sprite pixel (below, above, left, right)."""
    h, w = opaque.shape
    pad_rgb = np.pad(rgb, ((1, 1), (1, 1), (0, 0)))
    pad_opq = np.pad(opaque, 1)
    out = np.zeros((h, w, 3), dtype=np.uint8)
    found = np.zeros((h, w), dtype=bool)
    for dy, dx in ((1, 0), (-1, 0), (0, -1), (0, 1)):
        n_opq = pad_opq[1 + dy:1 + dy + h, 1 + dx:1 + dx + w]
        take = where & n_opq & ~found
        out[take] = pad_rgb[1 + dy:1 + dy + h, 1 + dx:1 + dx + w][take]
        found |= take
    return out[where]


def render_rgba(index: np.ndarray, opaque: np.ndarray, palette: np.ndarray,
                outline: np.ndarray | None, outline_rgb: tuple[int, int, int] | None) -> np.ndarray:
    """`outline_rgb` None means a tinted outline: each pixel takes the tone of the colour it touches."""
    h, w = index.shape
    rgba = np.zeros((h, w, 4), dtype=np.uint8)
    rgba[..., :3][opaque] = palette[index[opaque]]
    rgba[..., 3][opaque] = 255
    if outline is not None:
        if outline_rgb is None:
            rgba[..., :3][outline] = tint_outline(neighbour_colors(rgba[..., :3].copy(), opaque, outline))
        else:
            rgba[..., :3][outline] = outline_rgb
        rgba[..., 3][outline] = 255
    return rgba


def pixelize_frame(rgba_hi: np.ndarray, palette: np.ndarray, factor: int, *, alpha_threshold: float = 0.5,
                   outline: str = "outer", outline_rgb: tuple[int, int, int] | None = None,
                   clean: bool = True) -> np.ndarray:
    """Full pipeline for one frame: (H*f, W*f, 4) uint8 -> (H, W, 4) uint8."""
    opaque_hi = rgba_hi[..., 3] > 127
    index_hi = np.zeros(opaque_hi.shape, dtype=np.int32)
    if opaque_hi.any():
        index_hi[opaque_hi] = nearest_index(rgba_hi[..., :3][opaque_hi], palette)
    index, opaque = downsample_vote(index_hi, opaque_hi, factor, len(palette), alpha_threshold)
    opaque = remove_orphans(opaque)
    index, opaque = fill_pinholes(index, opaque)
    if clean:
        index = despeckle(index, opaque, palette)
    edge = outline_mask(opaque) if outline == "outer" else None
    return render_rgba(index, opaque, palette, edge, outline_rgb)


# ------------------------------------------------------------------ QC

def frame_report(rgba: np.ndarray) -> dict:
    alpha = rgba[..., 3] > 0
    if not alpha.any():
        return {"empty": True, "clipped": False, "bottom": None, "height": 0}
    rows = np.where(alpha.any(axis=1))[0]
    cols = np.where(alpha.any(axis=0))[0]
    h, w = alpha.shape
    clipped = bool(rows[0] == 0 or rows[-1] == h - 1 or cols[0] == 0 or cols[-1] == w - 1)
    return {"empty": False, "clipped": clipped, "bottom": int(rows[-1]), "height": int(rows[-1] - rows[0] + 1)}


# ------------------------------------------------------------------ pipeline

def _load_rgba(path: Path) -> np.ndarray:
    return np.asarray(Image.open(path).convert("RGBA"))


def _sample_opaque(frames: list[np.ndarray], limit: int, seed: int = 0) -> np.ndarray:
    rng = np.random.default_rng(seed)
    per_frame = max(limit // max(len(frames), 1), 256)
    picked = []
    for frame in frames:
        rgb = frame[..., :3][frame[..., 3] > 127]
        if len(rgb) > per_frame:
            rgb = rgb[rng.choice(len(rgb), per_frame, replace=False)]
        picked.append(rgb)
    return np.concatenate(picked) if picked else np.zeros((0, 3), dtype=np.uint8)


def shadow_sprite(cell: int, view: str) -> np.ndarray:
    """A small white ellipse (binary alpha) to tint and draw under the feet."""
    width = max(int(round(cell * 0.36)) // 2 * 2, 4)
    height = max(width // (4 if view.startswith("side") else 2), 2)
    ys, xs = np.mgrid[0:height, 0:width]
    inside = ((xs + 0.5 - width / 2) / (width / 2)) ** 2 + ((ys + 0.5 - height / 2) / (height / 2)) ** 2 <= 1.0
    rgba = np.zeros((height, width, 4), dtype=np.uint8)
    rgba[inside] = (255, 255, 255, 255)
    return rgba


SHADOW_TINT = (40, 30, 70, 80)      # RGBA used for the shadow in previews (and suggested in engines)
PREVIEW_BACKGROUND = (150, 205, 160)


def _save_gif(path: Path, rows: list[list[np.ndarray]], cell: int, fps: float, scale: int,
              foot: tuple[int, int], shadow: np.ndarray, background=PREVIEW_BACKGROUND) -> None:
    """rows[direction][frame] -> one animated strip with all directions side by side."""
    count = len(rows[0])
    blob = Image.new("RGBA", (shadow.shape[1], shadow.shape[0]), SHADOW_TINT)
    blob.putalpha(Image.fromarray((shadow[..., 3] // 255 * SHADOW_TINT[3]).astype(np.uint8), "L"))
    images = []
    for f in range(count):
        canvas = Image.new("RGBA", (cell * len(rows), cell), (*background, 255))
        for d, frames in enumerate(rows):
            canvas.alpha_composite(blob, (d * cell + foot[0] - blob.width // 2, foot[1] - blob.height // 2))
            canvas.alpha_composite(Image.fromarray(frames[f], "RGBA"), (d * cell, 0))
        canvas = canvas.resize((canvas.width * scale, canvas.height * scale), Image.Resampling.NEAREST)
        images.append(canvas.convert("RGB").quantize(colors=255, dither=Image.Dither.NONE))
    path.parent.mkdir(parents=True, exist_ok=True)
    images[0].save(path, save_all=True, append_images=images[1:], duration=max(int(round(1000 / fps)), 20), loop=0)


def run(raw_dir: Path, out_dir: Path, name: str, *, colors: int = 24, palette_file: Path | None = None,
        outline: str = "outer", outline_color: str = "tinted", alpha_threshold: float = 0.5,
        fps: float | None = None, gif_scale: int = 4, clean: bool = True) -> dict:
    meta = json.loads((raw_dir / "render_meta.json").read_text(encoding="utf-8"))
    cell, factor, dirs = meta["cell"], meta["supersample"], meta["dirs"]

    raw: dict[str, list[list[np.ndarray]]] = {}
    for clip in meta["clips"]:
        raw[clip["name"]] = [
            [_load_rgba(raw_dir / clip["name"] / d / f"f{i:02d}.png") for i in range(clip["frames"])]
            for d in dirs
        ]
    every_frame = [frame for rows in raw.values() for frames in rows for frame in frames]
    for frame in every_frame:
        if frame.shape[0] != cell * factor or frame.shape[1] != cell * factor:
            raise ValueError(f"Raw frame is {frame.shape[1]}x{frame.shape[0]}, expected {cell * factor} square.")

    palette = load_palette(palette_file) if palette_file else build_palette(_sample_opaque(every_frame, 200_000), colors)
    if outline_color == "tinted":
        outline_rgb = None
    else:
        outline_rgb = auto_outline_color(palette) if outline_color == "dark" else parse_hex(outline_color)
    foot = (cell // 2, meta["foot_y"])
    shadow = shadow_sprite(cell, meta["view"])

    out_dir.mkdir(parents=True, exist_ok=True)
    max_frames = max(c["frames"] for c in meta["clips"])
    atlas = Image.new("RGBA", (cell * max_frames, cell * len(dirs) * len(meta["clips"])), (0, 0, 0, 0))
    clips_out, warnings = {}, []

    for clip_index, clip in enumerate(meta["clips"]):
        cname, count = clip["name"], clip["frames"]
        rows = [[pixelize_frame(f, palette, factor, alpha_threshold=alpha_threshold, outline=outline,
                                outline_rgb=outline_rgb, clean=clean) for f in frames] for frames in raw[cname]]
        sheet = Image.new("RGBA", (cell * count, cell * len(dirs)), (0, 0, 0, 0))
        reports = []
        for d, frames in enumerate(rows):
            for f, frame in enumerate(frames):
                tile = Image.fromarray(frame, "RGBA")
                sheet.paste(tile, (f * cell, d * cell))
                atlas.paste(tile, (f * cell, (clip_index * len(dirs) + d) * cell))
                reports.append(frame_report(frame))
        sheet_name = f"{name}_{cname}.png"
        sheet.save(out_dir / sheet_name)

        clip_fps = fps or (round(count / clip["duration"], 2) if clip["duration"] > 0 else 1.0)
        clip_fps = float(min(max(clip_fps, 1.0), 30.0))
        if count > 1:
            _save_gif(out_dir / "preview" / f"{name}_{cname}.gif", rows, cell, clip_fps, gif_scale, foot, shadow)

        clipped = sum(r["clipped"] for r in reports)
        empty = sum(r["empty"] for r in reports)
        heights = [r["height"] for r in reports if not r["empty"]]
        if clipped:
            warnings.append(f"{cname}: {clipped} frame(s) touch the cell border (raise --margin or --cell).")
        if empty:
            warnings.append(f"{cname}: {empty} empty frame(s).")
        clips_out[cname] = {
            "row": clip_index * len(dirs),
            "frames": count,
            "fps": clip_fps,
            "loop": count > 1,
            "sheet": sheet_name,
            "qc": {"clipped_frames": clipped, "empty_frames": empty,
                   "sprite_height_px": [min(heights), max(heights)] if heights else None},
        }

    atlas_name = f"{name}_atlas.png"
    atlas.save(out_dir / atlas_name)

    shadow_name = f"{name}_shadow.png"
    Image.fromarray(shadow, "RGBA").save(out_dir / shadow_name)

    swatch = np.repeat(np.repeat(palette[None, :, :], 16, axis=0), 16, axis=1)
    Image.fromarray(swatch, "RGB").save(out_dir / f"{name}_palette.png")
    (out_dir / f"{name}_palette.hex").write_text(
        "\n".join("{:02x}{:02x}{:02x}".format(*c) for c in palette) + "\n", encoding="utf-8")

    result = {
        "name": name,
        "source": meta.get("source"),
        "view": meta["view"],
        "dirs": dirs,
        "cell": cell,
        "foot": list(foot),
        "shadow": shadow_name,
        "units_per_px": meta["units_per_px"],
        "footprint": meta.get("footprint"),
        "atlas": atlas_name,
        "palette_colors": int(len(palette)),
        "outline": None if outline == "none" else (
            "tinted" if outline_rgb is None else "#{:02x}{:02x}{:02x}".format(*outline_rgb)),
        "clips": clips_out,
        "warnings": warnings,
    }
    (out_dir / f"{name}.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--raw", required=True, type=Path, help="Folder written by render_directions.py")
    ap.add_argument("--out", required=True, type=Path, help="Output folder")
    ap.add_argument("--name", required=True, help="Character name used in file names")
    ap.add_argument("--colors", type=int, default=24, help="Palette size when no --palette is given (2-64)")
    ap.add_argument("--palette", type=Path, default=None, help="Fixed palette: .hex, .gpl or an image")
    ap.add_argument("--outline", default="outer", choices=["outer", "none"])
    ap.add_argument("--outline-color", default="tinted",
                    help="'tinted' (a dark tone of each colour), 'dark' (one near-black) or a colour like #1a1423")
    ap.add_argument("--alpha-threshold", type=float, default=0.5, help="Block coverage needed for an opaque pixel")
    ap.add_argument("--fps", type=float, default=None, help="Override the playback speed of every clip")
    ap.add_argument("--gif-scale", type=int, default=4)
    ap.add_argument("--no-clean", action="store_true", help="Keep single-pixel speckles (default: remove them)")
    args = ap.parse_args(argv)
    if not 2 <= args.colors <= 64:
        ap.error("--colors must be between 2 and 64")

    result = run(args.raw, args.out, args.name, colors=args.colors, palette_file=args.palette, outline=args.outline,
                 outline_color=args.outline_color, alpha_threshold=args.alpha_threshold, fps=args.fps,
                 gif_scale=args.gif_scale, clean=not args.no_clean)
    print(f"[pixelize] {result['name']}: {len(result['clips'])} clip(s), {len(result['dirs'])} direction(s), "
          f"{result['cell']}px cell, {result['palette_colors']} colours -> {args.out}")
    for cname, clip in result["clips"].items():
        print(f"[pixelize]   {cname}: {clip['frames']} frames @ {clip['fps']} fps, height {clip['qc']['sprite_height_px']} px")
    for warning in result["warnings"]:
        print(f"[pixelize] WARNING: {warning}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
