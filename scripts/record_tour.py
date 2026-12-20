#!/usr/bin/env python3
"""Record a camera tour of the towns as an MP4, from the Godot project build_town.py wrote.

    python scripts/record_tour.py --project town_project --towns towns --out towns/showcase/winter_towns_tour.mp4

For every town: a wide view by day with its name, night falling, then two slow passes at
street level. The film is rendered by Godot's movie writer at a fixed frame rate (every
frame is one step of the timeline, however long it takes to draw), a music-box tune is
synthesised in code, and ffmpeg joins the two.

The Godot project is copied to a temporary folder first, so its own settings stay as they are.

Needs: numpy, Godot 4 and ffmpeg (on PATH, or --godot / --ffmpeg; GODOT and FFMPEG work too).
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import build_town as bt  # noqa: E402

FPS = 30
STREET, CLOSE = 2.0, 3.0

# What to show in each town, in grid metres: (title, subtitle, then slow passes at street level:
# over the square, by the water, along the back street). A pass is (from x, y, to x, y, zoom).
# Towns that are not listed get two passes round their spawn point.
TOUR = {
    "alpine": ("Alp Köyü", "donmuş gölde paten",
               (27.0, 30.0, 33.0, 28.0, STREET), (39.0, 39.6, 45.6, 41.6, CLOSE), (16.0, 8.0, 28.0, 8.0, STREET)),
    "nordic": ("Kuzey Limanı", "balıkçı kulübeleri ve deniz feneri",
               (25.0, 32.6, 31.6, 31.4, STREET), (34.0, 38.0, 42.0, 35.6, STREET), (14.0, 8.0, 26.0, 8.0, STREET)),
    "oldtown": ("Eski Şehir", "yılbaşı pazarı",
                (24.6, 32.6, 31.6, 29.8, STREET), (39.0, 42.6, 46.6, 45.4, STREET), (18.0, 8.0, 30.0, 8.0, STREET)),
    "yayla": ("Karadeniz Yaylası", "göl kenarında çay evi",
              (41.4, 26.6, 47.0, 25.2, STREET), (21.6, 33.6, 30.0, 34.6, STREET), (26.0, 8.0, 38.0, 8.0, STREET)),
}
OPENING = ("Dört Kış Kasabası", "glb2pixel")
CLOSING = ("Mutlu Yıllar!", "")


def find_tool(name: str, given: str | None, env: str) -> str:
    for candidate in (given, os.environ.get(env), shutil.which(name)):
        if candidate and (Path(candidate).exists() or shutil.which(candidate)):
            return candidate
    raise SystemExit(f"{name} was not found. Put it on PATH, set {env}, or pass --{name}.")


# ------------------------------------------------------------------ the timeline

def plan_tour(town_ids: list[str], towns_dir: Path, size=(1920, 1080), limit: float | None = None) -> dict:
    """Shots for town_tour.gd: camera positions in scene pixels, seconds on one clock."""
    shots, clock = [], 0.0

    def shot(town, seconds, a, b, night, **more):
        nonlocal clock
        shots.append({"town": town, "scene": f"res://towns/{town}/{town}.tscn", "start": round(clock, 3),
                      "end": round(clock + seconds, 3), "from": a, "to": b, "night": night, **more})
        clock += seconds

    for index, town in enumerate(town_ids):
        spec = json.loads((towns_dir / f"{town}.json").read_text(encoding="utf-8"))
        proj = bt.Projection(spec["size"])
        centre = [proj.width / 2, proj.height / 2]
        sx, sy = spec["spawn"]
        title, sub, *passes = TOUR.get(town, (spec.get("title", town), "", (sx - 3, sy, sx + 3, sy, STREET),
                                              (sx, sy - 3, sx, sy + 3, STREET)))

        def px(x, y, zoom):
            return [round(v, 1) for v in proj.to_screen(x, y)] + [zoom]

        fit = max(size[0] / proj.width, size[1] / proj.height) * 1.04     # the whole map, a little cropped

        def wide(u):                        # the slow push-in over the whole map, as a part 0..1 of its length
            return [centre[0], centre[1] - 30 * u, round(fit + 0.2 * u, 4)]

        opening = 2.6 if index == 0 else 0.0
        day, dusk = 3.2 + opening, 2.0
        if opening:
            shot(town, opening, wide(0), wide(opening / (day + dusk)), False, jump=True, fade_in=0.6,
                 title=OPENING[0], sub=OPENING[1])
        shot(town, day - opening, wide(opening / (day + dusk)), wide(day / (day + dusk)), False, jump=True,
             title=title, sub=sub, fade_in=0.0 if opening else 0.45)
        shot(town, dusk, wide(day / (day + dusk)), wide(1), True)                      # night falls
        last = index == len(town_ids) - 1
        for number, (x0, y0, x1, y1, zoom) in enumerate(passes):
            closing = number == len(passes) - 1 and not last
            shot(town, 4.0, px(x0, y0, zoom), px(x1, y1, zoom), True, jump=True, fade_out=0.45 if closing else 0.0)
        if last:
            shot(town, 3.6, wide(1), wide(0.2), True, jump=True, title=CLOSING[0], sub=CLOSING[1], fade_out=0.9)
    total = clock if limit is None else min(limit, clock)
    return {"fps": FPS, "total": round(total, 3), "size": list(size), "shots": shots}


# ------------------------------------------------------------------ the music

_NOTE = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
# "Jingle Bells" (James Pierpont, 1857; public domain). Notes with their length in beats; "-" is a rest.
_VERSE = ("G4 1 E5 1 D5 1 C5 1 G4 3 G4 .5 G4 .5 G4 1 E5 1 D5 1 C5 1 A4 4 "
          "A4 1 F5 1 E5 1 D5 1 B4 4 G5 1 G5 1 F5 1 D5 1 E5 4 "
          "G4 1 E5 1 D5 1 C5 1 G4 4 G4 1 E5 1 D5 1 C5 1 A4 4 "
          "A4 1 F5 1 E5 1 D5 1 G5 1 G5 1 G5 1 G5 1 A5 1 G5 1 F5 1 D5 1 C5 4")
_CHORUS = ("E5 1 E5 1 E5 2 E5 1 E5 1 E5 2 E5 1 G5 1 C5 1.5 D5 .5 E5 4 "
           "F5 1 F5 1 F5 1.5 F5 .5 F5 1 E5 1 E5 1 E5 .5 E5 .5 E5 1 D5 1 D5 1 E5 1 D5 2 G5 2 "
           "E5 1 E5 1 E5 2 E5 1 E5 1 E5 2 E5 1 G5 1 C5 1.5 D5 .5 E5 4 "
           "F5 1 F5 1 F5 1.5 F5 .5 F5 1 E5 1 E5 1 E5 .5 E5 .5 G5 1 G5 1 F5 1 D5 1 C5 4")
_CHORDS_VERSE = "C C C F F G G C C C C F F G G C".split()
_CHORDS_CHORUS = "C C C C F C D G C C C C F C G C".split()
_TRIAD = {"C": ("C3", "E3", "G3"), "F": ("F3", "A3", "C4"), "G": ("G2", "B2", "D3"), "D": ("D3", "F#3", "A3")}


def _hz(name: str) -> float:
    sharp = "#" in name
    midi = 12 * (int(name[-1]) + 1) + _NOTE[name[0]] + (1 if sharp else 0)
    return 440.0 * 2 ** ((midi - 69) / 12)


def music_box(seconds: float, rate: int = 44100) -> np.ndarray:
    """A verse and a chorus on a music box, stretched to end with the film. Mono floats in -1..1."""
    melody = (_VERSE + " " + _CHORUS).split()
    notes = [(melody[i], float(melody[i + 1])) for i in range(0, len(melody), 2)]
    beats = sum(length for _, length in notes)
    beat = (seconds - 2.2) / beats                      # leave the last chord room to ring out
    out = np.zeros(int(seconds * rate) + rate, dtype=np.float64)

    def strike(name, at, loud, ring):
        f = _hz(name)
        t = np.arange(int(min(ring, seconds - at + 0.9) * rate)) / rate
        if len(t) == 0:
            return
        tone = (np.sin(2 * np.pi * f * t) + 0.42 * np.sin(2 * np.pi * 2 * f * t) * np.exp(-3.0 * t)
                + 0.2 * np.sin(2 * np.pi * 3.01 * f * t) * np.exp(-6.0 * t) + 0.12 * np.sin(2 * np.pi * 5.4 * f * t) * np.exp(-14.0 * t))
        tone *= np.exp(-t * 2.6 / max(ring, 0.3) * 1.6) * np.minimum(t / 0.004, 1.0)
        start = int(at * rate)
        out[start:start + len(tone)] += loud * tone[:len(out) - start]

    at = 0.35
    for name, length in notes:
        if name != "-":
            strike(name, at, 0.30, 1.6)
            strike(name[:-1] + str(int(name[-1]) + 1), at, 0.05, 0.9)          # a shimmer an octave up
        at += length * beat
    chords = _CHORDS_VERSE + _CHORDS_CHORUS
    for bar, chord in enumerate(chords):
        when = 0.35 + bar * 4 * beat
        for i, name in enumerate(_TRIAD[chord]):
            strike(name, when + i * beat * 0.06, 0.16, 2.6)
            strike(name, when + 2 * beat + i * beat * 0.06, 0.09, 1.8)
    echo = np.zeros_like(out)                           # a little room: two soft echoes
    for delay, gain in ((0.19, 0.22), (0.37, 0.12)):
        shift = int(delay * rate)
        echo[shift:] += out[:-shift] * gain
    out = (out + echo)[:int(seconds * rate)]
    out *= np.minimum(np.arange(len(out)) / (0.4 * rate), 1.0) * np.minimum((len(out) - np.arange(len(out))) / (1.2 * rate), 1.0)
    return out / max(np.abs(out).max(), 1e-9) * 0.7


def write_wav(path: Path, samples: np.ndarray, rate: int = 44100) -> None:
    with wave.open(str(path), "wb") as fh:
        fh.setnchannels(1)
        fh.setsampwidth(2)
        fh.setframerate(rate)
        fh.writeframes((np.clip(samples, -1, 1) * 32767).astype("<i2").tobytes())


# ------------------------------------------------------------------ recording

def record(project: Path, towns_dir: Path, town_ids: list[str], out: Path, godot: str, ffmpeg: str,
           size=(1920, 1080), limit: float | None = None, music: bool = True, keep: bool = False) -> dict:
    plan = plan_tour(town_ids, towns_dir, size, limit)
    work = Path(tempfile.mkdtemp(prefix="glb2pixel_tour_"))
    try:
        stage = work / "project"
        # Godot's own cache (.godot) is left behind: it is rebuilt by the import below, and its long
        # file names can pass the Windows path limit when the project sits in a deep folder.
        shutil.copytree(project, stage, ignore=shutil.ignore_patterns(".godot", "*.avi", "*.mp4"))
        shutil.copyfile(HERE.parent / "godot" / "town_tour.gd", stage / "town_tour.gd")
        shutil.copyfile(HERE.parent / "godot" / "town.gd", stage / "towns" / "common" / "town.gd")
        (stage / "tour.json").write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")
        settings = [line for line in (stage / "project.godot").read_text(encoding="utf-8").splitlines()
                    if not line.startswith(("window/size/", "window/stretch/"))]
        at = settings.index("[display]") + 1
        settings[at:at] = ["", f"window/size/viewport_width={size[0]}", f"window/size/viewport_height={size[1]}"]
        settings += ["", "[editor]", "", "movie_writer/mjpeg_quality=0.95", f"movie_writer/fps={FPS}", ""]
        (stage / "project.godot").write_text("\n".join(settings), encoding="utf-8", newline="\n")

        subprocess.run([godot, "--headless", "--path", str(stage), "--import"], capture_output=True, timeout=900)
        film = work / "tour.avi"
        frames = int(round(plan["total"] * FPS))
        print(f"[record_tour] {len(plan['shots'])} shots, {plan['total']:.1f} s, {frames} frames at {size[0]}x{size[1]} ...")
        run = subprocess.run([godot, "--path", str(stage), "--write-movie", str(film), "--fixed-fps", str(FPS),
                              "--resolution", f"{size[0]}x{size[1]}", "--script", "res://town_tour.gd"],
                             capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=3600)
        if not film.exists() or film.stat().st_size < 10000:
            print(run.stdout[-3000:], run.stderr[-3000:], file=sys.stderr)
            raise SystemExit("Godot did not write the film.")
        noise = ("leaked at exit", "still in use at exit", "never freed", "not removed from the atlas")   # engine shutdown
        errors = [line for line in (run.stdout + run.stderr).splitlines()
                  if "ERROR" in line and not any(n in line for n in noise)]
        for line in errors[:12]:
            print(f"[record_tour] godot: {line}")

        out.parent.mkdir(parents=True, exist_ok=True)
        cmd = [ffmpeg, "-y", "-loglevel", "error", "-i", str(film)]
        if music:
            write_wav(work / "music.wav", music_box(plan["total"]))
            cmd += ["-i", str(work / "music.wav"), "-c:a", "aac", "-b:a", "160k", "-shortest"]
        else:
            cmd += ["-an"]
        cmd += ["-map", "0:v:0"] + (["-map", "1:a:0"] if music else [])
        # Falling snow over dithered pixels is costly to compress: cap the rate, or a minute runs to 300 MB.
        cmd += ["-c:v", "libx264", "-preset", "slow", "-crf", "21", "-maxrate", "9M", "-bufsize", "18M",
                "-pix_fmt", "yuv420p", "-r", str(FPS),
                "-movflags", "+faststart", str(out)]
        done = subprocess.run(cmd, capture_output=True, text=True)
        if done.returncode != 0:
            print(done.stderr[-2000:], file=sys.stderr)
            raise SystemExit("ffmpeg failed.")
        print(f"[record_tour] {out} ({out.stat().st_size / 1e6:.1f} MB)")
        return {"plan": plan, "out": out, "godot_errors": errors}
    finally:
        if keep:
            print(f"[record_tour] working files kept in {work}")
        else:
            shutil.rmtree(work, ignore_errors=True)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--project", required=True, type=Path, help="The Godot project build_town.py exported to")
    ap.add_argument("--towns", required=True, type=Path, help="Folder with the layout files (<id>.json)")
    ap.add_argument("--ids", default="alpine,nordic,oldtown,yayla", help="Towns to visit, in order")
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--size", default="1920x1080")
    ap.add_argument("--limit", type=float, default=None, help="Stop after this many seconds (for a quick look)")
    ap.add_argument("--no-music", action="store_true")
    ap.add_argument("--keep", action="store_true", help="Keep the temporary project and the raw film")
    ap.add_argument("--godot", default=None)
    ap.add_argument("--ffmpeg", default=None)
    args = ap.parse_args(argv)
    width, height = (int(v) for v in args.size.lower().split("x"))
    record(args.project, args.towns, args.ids.split(","), args.out, find_tool("godot", args.godot, "GODOT"),
           find_tool("ffmpeg", args.ffmpeg, "FFMPEG"), (width, height), args.limit, not args.no_music, args.keep)
    return 0


if __name__ == "__main__":
    sys.exit(main())
