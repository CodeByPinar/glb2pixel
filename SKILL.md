---
name: glb2pixel
description: >-
  Use this skill to turn a 3D character into directional pixel-art sprite sheets
  for a 2D game: generate or take a rigged, animated 3D model (Tripo AI, Mixamo,
  or any GLB/FBX/.blend), render it in Blender from fixed game-camera directions
  (2:1 isometric 8-dir, top-down 4-dir, side-scroller 2-dir), convert the frames
  to cel-shaded, palette-locked pixel sprites with a tinted 1px outline, and export a Godot 4
  SpriteFrames resource plus a playable scene. Triggers: "pixel sprite from a 3D
  model", "8-direction sprite sheet", "Tripo character to Godot 2D", "3D to pixel art".
---

# glb2pixel — 3D model to directional pixel sprites

**Rigged 3D model → Blender renders every direction → palette-locked pixel sprites → Godot 4.**

Every direction is a real render of the same model, so the character stays the
same in all of them: nothing is mirrored and nothing is redrawn per direction.

`<SKILL_DIR>` below is the folder this file is in.

## 0. Rules before doing anything

1. **Ask first, generate second.** For a broad request ("make me a game character")
   confirm these four things before spending any credits:
   - **View**: `iso8` (2:1 isometric, 8 directions), `iso4`, `topdown4`, `topdown8` or `side2`.
   - **Cell size**: 32, 48, 64 (default) or 128 pixels.
   - **Source**: generate with Tripo AI (costs the user's credits), or an existing rigged GLB/FBX/.blend.
   - **Clips**: which animations (idle, walk, run, jump, attack ...).
2. **Paid steps need a yes.** Tripo generation, rigging and retargeting spend the
   user's credits. State what you are about to submit and wait for approval. Never
   resubmit a task that may already be running; poll it instead.
3. **Pilot before batch.** Run ONE character with ONE clip through the whole
   pipeline and show the preview GIF. Only then add clips or characters.
4. **Never write into `<SKILL_DIR>`.** Work in the user's project, by default
   `./pixel_chars/<name>/`. Read scripts from `<SKILL_DIR>/scripts`.
5. **Look at the result.** Open `preview/<name>_<clip>.gif` and the atlas yourself
   before telling the user it worked. Report warnings the tools print.

## 1. Requirements

- Blender 4.2 or newer. Pass `--blender <path>`, set the `BLENDER` environment
  variable, or have `blender` on `PATH`.
- Python 3.10+ with `numpy` and `pillow`.
- Godot 4.x only for the last step.

## 2. Get a rigged, animated model

A model works if it is one character, standing upright, with an armature and at
least one animation clip. A model with no armature is rendered as a single
static frame per direction (useful for props).

### Path A — Tripo AI (through the Tripo MCP tools)

1. **Model**: `tripo_text_to_model` or `tripo_image_to_model`. Poll `tripo_get_model_task`
   until it succeeds and read `model_ids`.
2. **Rig**: `tripo_rig_model` with the right `topology` (`biped`, `quadruped`, ...).
3. **Animate**: `tripo_list_motion_presets` to find ids, then one `tripo_retarget_model`
   per clip (`motion_source: "preset"`, for example `preset:biped:idle`, `preset:biped:walk`,
   `preset:biped:run`). One task at a time.
4. **Export**: pass the retarget task ids as `animations` to `tripo_export_model` with
   `format: "glb"`, then `tripo_get_model_export` (or `tripo_list_model_exports` for
   several at once) gives the download URL. Save it as `./pixel_chars/<name>/<name>.glb`.

What a run of 20 characters showed:
- The account allows about 10 tasks at once. Submit in groups; a rejected task
  (`concurrency_limit_reached`) can be sent again with the same idempotency key.
- Generation takes about a minute, rigging 10-20 seconds, a retarget a few seconds.
- The preset `idle` is 15 seconds long and `walk` holds two strides. The pipeline
  cuts both to one loop on its own (`--loop auto`).
- `quadruped` rigs only have a `walk` preset. Add `--add-rest-clip idle` when converting.
- Animals are often generated turned by 20-30 degrees, and sometimes standing upright
  even when asked for four legs. Look at the preview image before rigging; an upright
  animal will barely move with the quadruped walk.

Prompting for a model that survives being shrunk to 64 pixels:
- chunky proportions, big head and hands, thick limbs;
- few, bold, flat colour areas with strong contrast between them;
- A-pose or T-pose, arms away from the body, nothing held;
- no thin parts (wires, strands of hair, lace), no transparent parts.

A low face limit is enough: detail below one pixel only adds noise.

### Path B — an existing model

Any rigged GLB / glTF / FBX / .blend: Mixamo, Tripo Studio web export, hand-made.
The model must face glTF +Z (Blender -Y). If it faces another way, use `--yaw-offset`.

### No model yet? Use the bundled character

`<SKILL_DIR>/samples/mina.glb` is a CC0 chibi girl with `idle` and `walk`. She has a
yellow hair clip on her left and a ponytail and backpack on her back, so a wrong
facing direction is obvious. She is also a reference for proportions that work at this size.
Rebuild or adapt it with:

```bash
blender -b -P <SKILL_DIR>/scripts/make_test_rig.py -- --out pixel_chars/mina.glb
```

## 3. Run the pipeline

```bash
python <SKILL_DIR>/scripts/glb2pixel.py pixel_chars/hero/hero.glb --name hero \
  --view iso8 --cell 64 --frames 8 \
  --godot path/to/godot_project
```

Output in `./pixel_chars/hero/`:

| File | What it is |
| :--- | :--- |
| `hero_atlas.png` | Every clip; one row per (clip, direction), one column per frame |
| `hero_<clip>.png` | One sheet per clip, rows = directions |
| `hero.json` | Cell size, foot pivot, clip rows, fps, QC numbers, warnings |
| `hero_palette.png` / `.hex` | The shared palette |
| `hero_shadow.png` | A small ellipse to tint and draw under the feet |
| `preview/hero_<clip>.gif` | All directions side by side, 4x, for checking |

With `--godot` it also writes `res://characters/hero/`: the atlas, `hero_frames.tres`
(animations named `<clip>_<DIR>`, for example `walk_SE`), the shadow, `hero.tscn` and
`character_directional.gd`. Add `--init-project` to create a small demo project
with a pastel floor when the folder has no `project.godot`.

### Options worth knowing

| Option | Use it when |
| :--- | :--- |
| `--view`, `--elevation` | Choosing the camera. `iso8` uses 30 degrees, the exact 2:1 ratio |
| `--cell`, `--frames` | Sprite size and frames per clip |
| `--anims walk,idle` / `--rename a:b` | Keeping or renaming clips (matched by substring) |
| `--colors N` / `--palette file` | Palette size, or a fixed palette (.hex, .gpl, image) shared by a whole game |
| `--outline none`, `--outline-color dark` or `#1a1423` | The default outline is tinted (a dark tone of each colour); use these for none, one near-black, or a fixed colour |
| `--shading lit` / `--shading flat` | The default is `toon` (two flat tones, cool shadow). `lit` is smooth; `flat` is for textures that already contain painted light |
| `--tones 3 --grain 0.1` | For a model in flat colours (no texture): adds a half tone and a fine mottle, so it does not look like vector art |
| `--root-motion keep` | The clip should travel across the cell (rare) |
| `--units-per-px X` | A second character must use the same scale as the first (`units_per_px` in its JSON) |
| `--foot-y N` | Every character in the game must share one pivot row |
| `--yaw-offset D` | The model does not face the camera in the `S` row (facing is detected automatically; this overrides it) |
| `--loop full` | Whole clips are wanted instead of the first clean loop |
| `--add-rest-clip idle` | The rig has no idle clip: adds a one-frame idle from the rest pose |
| `--engine workbench` | EEVEE is unavailable on the machine (no GPU) |

## 4. Check the result

1. `S` row faces the viewer, `N` shows the back, `E` faces screen right.
2. The feet stay on the same row in every frame; the character does not slide.
3. No warning about frames touching the cell border. If there is one, raise `--cell`
   or `--margin`.
4. The face reads at 1x. If it is mush: use a larger cell, fewer colours, or a model
   with a bigger head.
5. Colours do not flicker between frames in the GIF.

## 5. Fixing common problems

| Symptom | Cause and fix |
| :--- | :--- |
| Character is tiny in the cell | One clip swings a limb or a prop far out. Drop that clip with `--anims`, or accept the scale |
| Character slides during the walk | Root bone not detected. The tool looks for `hips`, `pelvis`, `root`; rename the bone, or use an in-place clip |
| Wrong direction in the `S` row | Auto-detection failed (see the `facing:` line in the log): pass `--yaw-offset 90`, `180`, `270` or the exact angle |
| Animation is choppy or very slow | The clip is long and was not cut to a loop: check the `using ...s of ...s` line, raise `--loop-max`, or set `--fps` |
| Dark or grey render | Metallic materials. They are forced matte by default; do not pass `--keep-specular` |
| Noisy, speckled sprite | Too many colours for the size: lower `--colors`, or use `--shading flat` |
| It does not look cute | The model decides most of it: head as tall as the body, big eyes, thick short limbs, 5-8 bold colours. Then keep `--shading toon` and the tinted outline |
| Clips play on top of each other | The file stores clips in an unusual way. Export each clip to its own GLB and run with the same `--units-per-px` and `--foot-y` |
| Blender not found | Pass `--blender "C:/path/to/blender.exe"` |

## 6. Building a library of characters

For a set of characters (a cast, NPCs, pets), keep one folder per character and one
description file, then build the index:

```bash
python <SKILL_DIR>/scripts/glb2pixel.py models/knight.glb --name knight --out library/knight
python <SKILL_DIR>/scripts/build_catalog.py --library library --godot path/to/godot_project
```

`library/characters.json` lists each character's `id`, `title`, `kind`, `topology` and the
prompts used; `build_catalog.py` merges it with the pipeline output into `CATALOG.json`,
a poster (`showcase.png`), a walking animation (`showcase.gif`) and a Godot `gallery.tscn`.
Use the same `--cell`, `--view` and palette size for the whole set so it reads as one cast.
`<SKILL_DIR>/library` is a worked example with 20 characters.

## 7. Building a town

A town is a layout file plus a kit of 3D models; `<SKILL_DIR>/towns` has four worked examples.

1. **Agree on the town first**: theme, where the lake is and how frozen, the buildings, the map size (40 x 36 m is a hamlet, 53 x 50 m a small town).
2. **Kit**: list the models in `kit.json` (`id`, `kind`, `height_m`, prompt). Generate them (static models need no rig; export GLB straight from the model), or model them in code: buildings in `make_building.py`, small pieces in `town_parts.py`. Then:
   `python <SKILL_DIR>/scripts/build_town.py kit --kit towns/kit.json --models models_town --out towns/kit`
   Look at the sprites before going on: scale and facing mistakes are cheapest to fix here.
3. **Layout**: write `towns/<id>.json` in metres, by hand or with a script like `towns/make_layouts.py`, whose `put` refuses whatever does not fit and says why. Work in this order: ground, buildings, set pieces, street furniture, clutter, scatter, people.
4. **Build and read the audit**: `build_town.py build ...`. It fails on overlaps, props on water or ice (`"on_ice": true` / `"afloat": true` allow it on purpose), props outside the map and unreachable people. Fix the layout, not the audit.
5. **Look at `preview.png`**, then export with `--godot <project> --library <library> --towns a,b,c`.
6. **A film, if asked for**: `python <SKILL_DIR>/scripts/record_tour.py --project <project> --towns towns --out tour.mp4` (needs ffmpeg and a real GPU; a window opens while it records). Edit `TOUR` in that script to choose what each town's two street-level passes show.

What makes a town look full rather than sparse (learned on the four examples):

- **Use the whole map.** A 5 m house on a 40 m map is big: 12-20 buildings fill it, 30-38 fill 53 x 50 m. If the picture still looks empty, the empty part is usually outside the map; the forest beyond the edge (`backdrop`, on by default) fixes that, not more props.
- **Fronts face the viewer.** Rows north of an east-west street face `SW`, rows west of a north-south street face `SE`. The other side of a street shows backs: give it low things instead (stalls, fences, a park, water).
- **Tall at the back, low at the front.** A piece hides about 1.2 x its height of ground behind it. A three-storey house south of a square hides the square; a warehouse in front of a pier hides the pier.
- **Fill in layers**: lamps along every street, an arch or garland over each entrance, two or three things beside every house, benches and snowmen along the streets, then scattered bushes, rocks and snow heaps in the gaps.
- **A model made in code needs its detail modelled.** Flat boxes read as vector art, not pixel art. Give walls boards, bricks or logs, roofs shingles and a ragged edge of snow, windows bars and shutters (the `Builder` parts do this), and render with `tones: 3` and `grain: 0.1` (the default for code models) so flat colours break into pixel clusters.
- **More houses go at the back.** Grow a town away from the viewer (`grow` in `make_layouts.py`): rows behind the old ones add a skyline without hiding anything.
- **Light is density at night.** Give stalls, braziers, lanterns and arches a `light` in the kit.

Keep one scale for everything: a metre is a 64x32 px diamond (`PX_PER_M` = 45.25). Do not bake time of day into the ground; the scene lights it (night is on by default, `N` toggles).

## 8. In Godot

The generated scene is a `CharacterBody2D` whose origin is the foot pivot, with an
soft `Shadow` sprite and an `AnimatedSprite2D` using nearest filtering. `character_directional.gd` moves with the
arrow keys and picks `<clip>_<DIR>` from the movement direction; call
`move(direction)` yourself after setting `use_keyboard = false`. For crisp pixels set
the project's default texture filter to Nearest and use an integer window scale.
