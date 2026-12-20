"""Unit tests for the parts that do not need Blender.

    python -m unittest discover -s tests -v
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import build_catalog  # noqa: E402
import build_town  # noqa: E402
import export_godot  # noqa: E402
import motion_utils  # noqa: E402
import pixelize  # noqa: E402

RED, BLUE, DARK = (220, 40, 40), (40, 60, 220), (30, 30, 40)


def solid(size, rgb, alpha=255):
    frame = np.zeros((size, size, 4), dtype=np.uint8)
    frame[..., :3] = rgb
    frame[..., 3] = alpha
    return frame


class PaletteTests(unittest.TestCase):
    def test_nearest_index_picks_closest_colour(self):
        palette = np.array([DARK, RED, BLUE], dtype=np.uint8)
        pixels = np.array([(210, 50, 45), (35, 70, 200), (20, 20, 30)], dtype=np.uint8)
        self.assertEqual(pixelize.nearest_index(pixels, palette).tolist(), [1, 2, 0])

    def test_build_palette_recovers_flat_colours_sorted_dark_to_light(self):
        pixels = np.array([RED] * 500 + [BLUE] * 500 + [DARK] * 500, dtype=np.uint8)
        palette = pixelize.build_palette(pixels, 8)
        self.assertEqual({tuple(c) for c in palette}, {RED, BLUE, DARK})
        luma = pixelize._luma(palette)
        self.assertTrue(np.all(np.diff(luma) >= 0))

    def test_load_palette_from_hex_file(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "p.hex"
            path.write_text("#ff0000\n00ff00\n\n0000ff\n", encoding="utf-8")
            palette = pixelize.load_palette(path)
        self.assertEqual({tuple(c) for c in palette}, {(255, 0, 0), (0, 255, 0), (0, 0, 255)})


class FrameTests(unittest.TestCase):
    def test_vote_takes_majority_not_average(self):
        # A 4x4 block with 10 red and 6 blue samples must come out pure red.
        index = np.zeros((4, 4), dtype=np.int32)
        index.flat[:6] = 1
        out_index, out_opaque = pixelize.downsample_vote(index, np.ones((4, 4), dtype=bool), 4, 2)
        self.assertEqual(out_index.tolist(), [[0]])
        self.assertTrue(out_opaque[0, 0])

    def test_vote_alpha_threshold(self):
        index = np.zeros((4, 8), dtype=np.int32)
        opaque = np.zeros((4, 8), dtype=bool)
        opaque[:, :4].flat[:7] = True   # 7/16 covered  -> transparent
        opaque[:, 4:].flat[:8] = True   # 8/16 covered  -> opaque
        _, out_opaque = pixelize.downsample_vote(index, opaque, 4, 1)
        self.assertEqual(out_opaque.tolist(), [[False, True]])

    def test_transparent_samples_do_not_vote(self):
        index = np.ones((4, 4), dtype=np.int32)       # hidden samples say "1"
        opaque = np.zeros((4, 4), dtype=bool)
        index[:2, :] = 0
        opaque[:2, :] = True                            # visible half says "0"
        out_index, _ = pixelize.downsample_vote(index, opaque, 4, 2)
        self.assertEqual(out_index[0, 0], 0)

    def test_remove_orphans_and_fill_pinholes(self):
        opaque = np.zeros((7, 7), dtype=bool)
        opaque[1:4, 1:4] = True
        opaque[2, 2] = False        # pinhole
        opaque[5, 5] = True         # isolated speck
        cleaned = pixelize.remove_orphans(opaque)
        self.assertFalse(cleaned[5, 5])
        _, filled = pixelize.fill_pinholes(np.zeros((7, 7), dtype=np.int32), cleaned)
        self.assertTrue(filled[2, 2])

    def test_outline_is_one_pixel_and_four_connected(self):
        opaque = np.zeros((5, 5), dtype=bool)
        opaque[2, 2] = True
        edge = pixelize.outline_mask(opaque)
        self.assertEqual(int(edge.sum()), 4)
        self.assertFalse(edge[1, 1])    # diagonals stay empty
        self.assertFalse(edge[2, 2])    # never paints over the sprite

    def test_pixelize_frame_end_to_end(self):
        factor, cell = 4, 8
        frame = np.zeros((cell * factor, cell * factor, 4), dtype=np.uint8)
        frame[8:24, 8:24] = (*RED, 255)                 # a 4x4 block in cell pixels
        palette = np.array([DARK, RED], dtype=np.uint8)
        out = pixelize.pixelize_frame(frame, palette, factor, outline_rgb=(1, 2, 3))
        self.assertEqual(out.shape, (cell, cell, 4))
        self.assertEqual(set(np.unique(out[..., 3]).tolist()), {0, 255})   # binary alpha
        self.assertEqual(tuple(out[3, 3, :3]), RED)
        self.assertEqual(tuple(out[1, 3]), (1, 2, 3, 255))                  # outline above
        self.assertEqual(out[0, 0, 3], 0)

    def test_tinted_outline_follows_the_colour_it_touches(self):
        factor, cell = 4, 8
        frame = np.zeros((cell * factor, cell * factor, 4), dtype=np.uint8)
        frame[8:24, 8:16] = (*RED, 255)       # left half red
        frame[8:24, 16:24] = (*BLUE, 255)     # right half blue
        palette = np.array([RED, BLUE], dtype=np.uint8)
        out = pixelize.pixelize_frame(frame, palette, factor)          # default: tinted
        left, right = out[3, 1], out[3, 6]
        self.assertEqual(left[3], 255)
        self.assertEqual(tuple(left[:3]), tuple(pixelize.tint_outline(np.array([RED]))[0]))
        self.assertEqual(tuple(right[:3]), tuple(pixelize.tint_outline(np.array([BLUE]))[0]))
        self.assertGreater(int(left[0]), int(left[2]))     # still reddish
        self.assertGreater(int(right[2]), int(right[0]))   # still bluish
        self.assertLess(int(left[0]), RED[0] // 2)         # and clearly darker

    def test_shadow_sprite_is_a_flat_ellipse(self):
        iso = pixelize.shadow_sprite(64, "iso8")
        side = pixelize.shadow_sprite(64, "side2")
        self.assertEqual(iso.shape[:2], (11, 22))
        self.assertLess(side.shape[0], iso.shape[0])
        self.assertEqual(set(np.unique(iso[..., 3]).tolist()), {0, 255})
        self.assertEqual(iso[0, 0, 3], 0)                  # corners are empty
        self.assertEqual(iso[5, 11, 3], 255)               # centre is filled

    def test_frame_report_flags_clipping(self):
        frame = np.zeros((8, 8, 4), dtype=np.uint8)
        frame[2:6, 2:6, 3] = 255
        self.assertFalse(pixelize.frame_report(frame)["clipped"])
        frame[0, 3, 3] = 255
        self.assertTrue(pixelize.frame_report(frame)["clipped"])
        self.assertTrue(pixelize.frame_report(np.zeros((8, 8, 4), dtype=np.uint8))["empty"])


class DespeckleTests(unittest.TestCase):
    PALETTE = np.array([(20, 20, 30), (120, 60, 60), (250, 250, 250)], dtype=np.uint8)   # dark, mid, white

    def test_lone_pixel_takes_the_surrounding_colour(self):
        index = np.ones((5, 5), dtype=np.int32)
        index[2, 2] = 0                                   # one dark speck in a mid-tone field
        out = pixelize.despeckle(index, np.ones((5, 5), dtype=bool), self.PALETTE)
        self.assertEqual(out[2, 2], 1)

    def test_bright_lone_pixel_is_kept_as_a_highlight(self):
        index = np.zeros((5, 5), dtype=np.int32)
        index[2, 2] = 2                                   # an eye shine on a dark eye
        out = pixelize.despeckle(index, np.ones((5, 5), dtype=bool), self.PALETTE)
        self.assertEqual(out[2, 2], 2)

    def test_two_pixel_features_survive(self):
        index = np.ones((5, 5), dtype=np.int32)
        index[2, 2] = index[2, 3] = 0                     # a two-pixel eye
        out = pixelize.despeckle(index, np.ones((5, 5), dtype=bool), self.PALETTE)
        self.assertEqual((out[2, 2], out[2, 3]), (0, 0))


class MotionUtilsTests(unittest.TestCase):
    def test_side_pairs_understand_common_naming_schemes(self):
        names = ["L_Hand", "R_Hand", "mixamorig:LeftArm", "mixamorig:RightArm", "arm.L", "arm.R",
                 "Head", "Pelvis", "LowerLip", "Ring", "L_Eye"]
        self.assertEqual(motion_utils.side_pairs(names),
                         [("L_Hand", "R_Hand"), ("mixamorig:LeftArm", "mixamorig:RightArm"), ("arm.L", "arm.R")])

    def test_yaw_from_sides(self):
        self.assertEqual(motion_utils.yaw_from_sides((1.0, 0.0)), 0.0)      # left is +X: already faces -Y
        self.assertEqual(motion_utils.yaw_from_sides((0.0, 1.0)), 270.0)    # faces +X
        self.assertEqual(motion_utils.yaw_from_sides((0.0, -1.0)), 90.0)    # faces -X
        self.assertEqual(motion_utils.yaw_from_sides((-1.0, 0.05)), 180.0)  # faces +Y, snapped
        self.assertIsNone(motion_utils.yaw_from_sides((0.0, 0.0)))
        self.assertAlmostEqual(motion_utils.yaw_from_sides((1.0, 1.0)), 315.0)   # a real diagonal is kept

    def test_sides_agreement_separates_humanoids_from_noise(self):
        total, agreement = motion_utils.sides_agreement([(0.3, 0.0), (0.2, 0.01), (0.5, -0.02)])
        self.assertGreater(agreement, 0.99)
        self.assertGreater(total[0], 2.9)
        _, noisy = motion_utils.sides_agreement([(0.3, 0.0), (-0.2, 0.1), (0.0, -0.4)])
        self.assertLess(noisy, 0.5)
        self.assertEqual(motion_utils.sides_agreement([]), ((0.0, 0.0), 0.0))

    def test_symmetry_axis_finds_a_turned_mirror_plane(self):
        rng = np.random.default_rng(3)
        # A body longer than it is wide, with a head at one end: symmetric left to right only.
        half = np.column_stack([rng.uniform(0.0, 0.25, 6000), rng.uniform(-0.5, 0.5, 6000), rng.uniform(0, 0.6, 6000)])
        head = np.column_stack([rng.uniform(0.0, 0.18, 2500), rng.uniform(0.4, 0.75, 2500), rng.uniform(0.5, 0.95, 2500)])
        side = np.vstack([half, head])
        body = np.vstack([side, side * np.array([-1.0, 1.0, 1.0])])     # forward axis = +Y (90 degrees)
        angle, score = motion_utils.symmetry_axis(body)
        self.assertAlmostEqual(angle, 90.0, delta=3.0)
        self.assertGreater(score, 0.8)
        turn = np.radians(30.0)
        rot = np.array([[np.cos(turn), -np.sin(turn), 0], [np.sin(turn), np.cos(turn), 0], [0, 0, 1]])
        angle, _ = motion_utils.symmetry_axis(body @ rot.T)
        self.assertAlmostEqual(angle, 120.0, delta=3.0)

    def test_pick_forward_and_yaw(self):
        self.assertEqual(motion_utils.pick_forward(120.0, 100.0), 120.0)
        self.assertEqual(motion_utils.pick_forward(120.0, -70.0), 300.0)      # the hint points the other way
        self.assertEqual(motion_utils.yaw_from_forward(-90.0), 0.0)           # already faces -Y
        self.assertEqual(motion_utils.yaw_from_forward(0.0), 270.0)           # faces +X

    def test_loop_cut_at_the_first_full_cycle(self):
        # Two cycles of 10 frames; motion capture never returns exactly to zero.
        cycle = [0.0, 0.4, 0.8, 1.0, 0.9, 0.5, 0.7, 0.9, 0.5, 0.2]
        distance = cycle + [0.1] + cycle[1:] + [0.15]
        self.assertEqual(motion_utils.loop_end_index(distance, 3, 20), (10, "auto"))

    def test_standing_still_before_the_action_is_not_a_loop(self):
        distance = [0.0, 0.01, 0.0, 0.01, 0.0, 0.3, 0.8, 1.0, 0.6, 0.2, 0.0]
        self.assertEqual(motion_utils.loop_end_index(distance, 2, 10), (10, "auto"))

    def test_wandering_idle_falls_back_to_the_closest_late_return(self):
        distance = [0.0, 0.2, 0.5, 0.9, 1.0, 0.8, 0.6, 0.5, 0.45, 0.5, 0.6, 0.7, 0.8] + [0.9] * 8
        index, how = motion_utils.loop_end_index(distance, 2, 12)
        self.assertEqual((index, how), (8, "nearest"))

    def test_short_clip_without_a_clean_loop_is_kept_whole(self):
        distance = [0.0, 0.5, 1.0, 0.9, 0.8, 0.7]
        self.assertEqual(motion_utils.loop_end_index(distance, 2, 5), (5, "full"))


class TownTests(unittest.TestCase):
    SPEC = {"id": "t", "size": [20, 20], "seed": 3, "spawn": [3, 3], "ice_width": 1.0,
            "lakes": [{"center": [14, 14], "radius": [4, 4], "wobble": 0.0}],
            "paths": [{"points": [[1, 3], [10, 3]], "width": 2.0}],
            "docks": [{"rect": [9, 13, 14, 15]}]}
    KIT = {"house": {"id": "house", "kind": "building", "width_m": 4.0, "depth_m": 2.0},
           "tree": {"id": "pine", "kind": "prop", "width_m": 2.0, "depth_m": 2.0}}

    def test_projection_round_trip_and_tile_shape(self):
        proj = build_town.Projection([20, 30])
        x0, y0 = proj.to_screen(0, 0)
        self.assertEqual(proj.to_screen(1, 0), (x0 + 32, y0 + 16))      # +x: right and down
        self.assertEqual(proj.to_screen(0, 1), (x0 - 32, y0 + 16))      # +y: left and down
        gx, gy = proj.to_grid(*proj.to_screen(7.25, 11.5))
        self.assertAlmostEqual(gx, 7.25)
        self.assertAlmostEqual(gy, 11.5)
        self.assertEqual(proj.width, 32 * 50 + 2 * build_town.MARGIN_SIDE)

    def test_materials_layer_in_the_right_order(self):
        xs = np.array([3.0, 5.0, 14.0, 10.9, 12.0, 14.0])
        ys = np.array([10.0, 3.0, 12.0, 11.2, 14.0, 17.9])
        mat, depth, _ = build_town.materials(xs, ys, self.SPEC)
        self.assertEqual(mat.tolist(), [build_town.SNOW, build_town.PATH, build_town.WATER, build_town.SHORE,
                                        build_town.DOCK, build_town.ICE])
        self.assertGreater(depth[2], 1.0)       # well inside the lake
        self.assertLess(depth[0], -5.0)         # far from any water

    def test_footprint_turns_with_the_facing(self):
        full_se, solid = build_town.footprint(self.KIT["house"], [10, 10], "SE")
        full_sw, _ = build_town.footprint(self.KIT["house"], [10, 10], "SW")
        self.assertEqual(full_se, (9.0, 8.0, 11.0, 12.0))      # depth runs along x when facing SE
        self.assertEqual(full_sw, (8.0, 9.0, 12.0, 11.0))
        self.assertLess(solid[2] - solid[0], full_se[2] - full_se[0])
        tree_full, tree_solid = build_town.footprint(self.KIT["tree"], [5, 5], "SE")
        self.assertLess(tree_solid[2] - tree_solid[0], 0.5 * (tree_full[2] - tree_full[0]))   # only the trunk blocks

    def _audit(self, props, **extra):
        spec = {**self.SPEC, "props": props, **extra}
        return build_town.audit(spec, build_town.place_props(spec, self.KIT), self.KIT)

    def test_audit_accepts_a_sound_layout(self):
        report = self._audit([{"model": "house", "at": [5, 8], "facing": "SE"}], npcs=[{"character": "a", "at": [8, 3]}])
        self.assertTrue(report["pass"], report)
        self.assertEqual(report["buildings"], 1)

    def test_audit_catches_overlap_water_ice_and_map_edge(self):
        report = self._audit([{"model": "house", "at": [5, 8], "facing": "SE"},
                              {"model": "house", "at": [5.5, 8.5], "facing": "SE"},
                              {"model": "tree", "at": [14, 11.5]},
                              {"model": "tree", "at": [14, 17.7]},
                              {"model": "house", "at": [19.5, 5], "facing": "SW"}])
        text = " | ".join(report["errors"])
        self.assertFalse(report["pass"])
        for expected in ("overlaps", "open water", "stands on ice", "outside the map"):
            self.assertIn(expected, text)
        afloat = self._audit([{"model": "tree", "at": [14, 11.5], "afloat": True},
                              {"model": "tree", "at": [14, 17.7], "on_ice": True}])
        self.assertTrue(afloat["pass"], afloat)

    def test_audit_flags_people_cut_off_from_the_spawn(self):
        report = self._audit([], npcs=[{"character": "islander", "at": [14, 12.5]}])    # in the open water
        self.assertIn("cannot be reached", " ".join(report["errors"]))

    def test_scatter_is_seeded_and_keeps_off_water_and_paving(self):
        spec = {**self.SPEC, "scatter": [{"model": "tree", "count": 12, "min_gap": 0.2}]}
        first = build_town.place_props(spec, self.KIT)
        again = build_town.place_props(spec, self.KIT)
        self.assertEqual([p["at"] for p in first], [p["at"] for p in again])
        self.assertEqual(len(first), 12)
        xs, ys = np.array([p["at"][0] for p in first]), np.array([p["at"][1] for p in first])
        self.assertTrue(np.all(build_town.materials(xs, ys, spec)[0] == build_town.SNOW))

    def test_blocked_cells_merge_into_rectangles(self):
        walk = np.ones((4, 6), dtype=bool)
        walk[1:3, 2:5] = False                      # one 3 x 2 block
        walk[3, 0] = False                          # and a single cell
        rects = build_town.blocked_rects(walk, 0.5)
        self.assertEqual(sorted(rects), [(0.0, 1.5, 0.5, 2.0), (1.0, 0.5, 2.5, 1.5)])

    def test_ground_painting_is_deterministic_and_flat_shaded(self):
        proj = build_town.Projection([6, 6])
        spec = {"size": [6, 6], "seed": 5, "lakes": [{"center": [4, 4], "radius": [1.5, 1.5], "wobble": 0}], "ice_width": 0.4}
        a, mat, _ = build_town.paint_ground(spec, proj)
        b, _, _ = build_town.paint_ground(spec, proj)
        self.assertTrue(np.array_equal(a, b))
        self.assertLess(len(np.unique(a.reshape(-1, 3), axis=0)), 32)       # a small palette, no gradients
        self.assertTrue((mat == build_town.WATER).any() and (mat == build_town.ICE).any())

    def test_a_path_over_water_is_a_bridge_and_hedge_rows_stay_off_paving(self):
        spec = {"size": [20, 20], "ice_width": 0.3, "streams": [{"points": [[10, 0], [10, 20]], "width": 2.0}],
                "paths": [{"points": [[2, 10], [18, 10]], "width": 2.0}], "fields": [{"rect": [2, 2, 8, 12]}]}
        mat, _, _ = build_town.materials(np.array([10.0, 10.0, 5.0, 5.0, 15.0]), np.array([10.0, 4.0, 5.0, 10.0, 5.0]), spec)
        self.assertEqual(mat.tolist(), [build_town.BRIDGE, build_town.WATER, build_town.FIELD, build_town.PATH, build_town.SNOW])
        self.assertIn(build_town.BRIDGE, build_town.WALKABLE)

    def test_rows_follow_the_line_and_open_where_a_path_crosses(self):
        spec = {**self.SPEC, "rows": [{"model": "tree", "from": [6, 0.5], "to": [6, 8.5], "spacing": 2.0},
                                      {"model": "tree", "from": [2, 6], "to": [8, 6], "spacing": 3.0, "ends": True}]}
        pieces = build_town.expand_rows(spec)
        fence, lamps = pieces[:3], pieces[3:]
        self.assertEqual([p["at"] for p in fence], [[6, 1.5], [6, 5.5], [6, 7.5]])          # the piece at y = 3.5 is on the path
        self.assertEqual({p["facing"] for p in fence}, {"SE"})                              # a line along y
        self.assertEqual([p["at"][0] for p in lamps], [2, 5, 8])                            # both ends count
        self.assertEqual({p["facing"] for p in lamps}, {"SW"})
        self.assertEqual(len(build_town.place_props(spec, self.KIT)), 6)

    def test_scatter_mixes_models_and_can_keep_to_the_edge(self):
        kit = {**self.KIT, "bush": {"id": "bush", "kind": "prop", "width_m": 1.0, "depth_m": 1.0}}
        spec = {**self.SPEC, "scatter": [{"models": ["tree", "bush"], "count": 30, "band": [0.5, 4.0], "min_gap": 0.1, "paving": 0.5}]}
        placed = build_town.place_props(spec, kit)
        self.assertEqual({p["model"] for p in placed}, {"tree", "bush"})
        for prop in placed:
            x, y = prop["at"]
            self.assertLessEqual(min(x, y, 20 - x, 20 - y), 4.0)
            self.assertFalse(1.0 <= x <= 10.0 and abs(y - 3.0) < 1.5, prop)                 # half a metre clear of the path

    def test_forest_beyond_the_map_stays_outside_and_off_the_water(self):
        kit = {"pine_tall": {"id": "pine_tall", "kind": "prop", "height_m": 5.2}, "pine_small": {"id": "pine_small", "kind": "prop", "height_m": 2.4}}
        proj = build_town.Projection([20, 20])
        trees = build_town.backdrop_props(self.SPEC, proj, kit)
        self.assertGreater(len(trees), 40)
        self.assertEqual(trees, build_town.backdrop_props(self.SPEC, proj, kit))
        for tree in trees:
            x, y = tree["at"]
            self.assertGreater(max(-x, -y, x - 20, y - 20), 1.0)
            if 0 < max(x - 20, y - 20) < 7.0:
                self.assertEqual(tree["model"], "pine_small")       # low trees in front, so the town stays in view
        self.assertEqual(build_town.backdrop_props({**self.SPEC, "backdrop": []}, proj, kit), [])

    def test_ground_tiles_shrink_until_no_tile_has_too_many_lights(self):
        cluster = [{"x": 300 + 10 * i, "y": 300, "scale": 0.5} for i in range(20)]
        self.assertEqual(build_town.lights_per_chunk(cluster, 1024, 1024, 256), 20)
        self.assertEqual(build_town.chunk_size(cluster[:10], 1024, 1024), 256)
        self.assertLess(build_town.chunk_size(cluster, 1024, 1024), 256)
        self.assertEqual(list(build_town.chunks(300, 200, 256)), [(0, 0, 256, 200), (256, 0, 44, 200)])

    def test_the_kit_can_say_where_a_piece_glows(self):
        sprite = {"image": Image.new("RGBA", (20, 100))}
        glow = build_town.light_for({"id": "brazier", "kind": "prop", "light": [0.75, 1.5, 1.2, [1.0, 0.6, 0.2]]}, sprite)
        self.assertEqual(glow, (0, -75, (1.0, 0.6, 0.2), 1.5, 1.2))
        self.assertIsNone(build_town.light_for({"id": "crate", "kind": "prop"}, sprite))

    def test_shadows_and_door_tracks_are_painted_under_the_props(self):
        proj = build_town.Projection([20, 20])
        spec = {**self.SPEC, "props": [{"model": "house", "at": [6, 7], "facing": "SW"}], "trails": 0, "ground_detail": 0}
        placed = build_town.place_props(spec, self.KIT)
        bare, mat, _ = build_town.paint_ground(spec, proj)
        lived, _, _ = build_town.paint_ground(spec, proj, placed, self.KIT)
        changed = np.any(bare != lived, axis=2)
        self.assertTrue(changed.any())
        ys, xs = np.nonzero(changed)
        gx, gy = proj.to_grid(xs + 0.5, ys + 0.5)
        self.assertTrue(np.all((gx > 2.5) & (gx < 9.5) & (gy > 3.0) & (gy < 9.5)))          # only round the house and its door
        self.assertTrue(np.all(lived[changed].sum(axis=1) < bare[changed].sum(axis=1)))     # and only darker

    def test_tour_plan_is_one_unbroken_timeline(self):
        import record_tour
        with tempfile.TemporaryDirectory() as td:
            for town in ("a", "b"):
                (Path(td) / f"{town}.json").write_text(json.dumps({**self.SPEC, "id": town, "title": town.upper()}), encoding="utf-8")
            plan = record_tour.plan_tour(["a", "b"], Path(td), (1280, 720))
            short = record_tour.plan_tour(["a", "b"], Path(td), (1280, 720), limit=5.0)
        shots = plan["shots"]
        self.assertEqual(shots[0]["start"], 0.0)
        for before, after in zip(shots[:-1], shots[1:]):
            self.assertAlmostEqual(before["end"], after["start"], places=3)         # no gaps, no overlaps
        self.assertAlmostEqual(plan["total"], shots[-1]["end"], places=3)
        self.assertEqual(short["total"], 5.0)
        self.assertEqual([s["town"] for s in shots].count("a"), 5)                   # opening, day, dusk, two passes
        self.assertEqual([s["town"] for s in shots].count("b"), 5)                   # day, dusk, two passes, closing
        self.assertFalse(shots[0]["night"])
        self.assertTrue(shots[-1]["night"])
        self.assertEqual(shots[1]["title"], "A")
        proj = build_town.Projection(self.SPEC["size"])
        for shot in shots:
            for x, y, zoom in (shot["from"], shot["to"]):
                self.assertTrue(0 <= x <= proj.width and 0 <= y <= proj.height and zoom > 0.5, shot)

    def test_music_box_fills_the_film_and_fades_out(self):
        import record_tour
        tune = record_tour.music_box(12.0, rate=8000)
        self.assertEqual(len(tune), 12 * 8000)
        self.assertLessEqual(float(np.abs(tune).max()), 0.71)
        self.assertGreater(float(np.abs(tune[8000:16000]).mean()), 0.01)             # it is playing
        self.assertLess(float(np.abs(tune[-80:]).max()), 0.02)                       # and has faded by the end
        self.assertAlmostEqual(record_tour._hz("A4"), 440.0)
        self.assertAlmostEqual(record_tour._hz("C5"), 523.25, places=1)

    def test_a_grown_layout_keeps_its_coordinates_and_is_saved_from_zero(self):
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "towns"))
        import make_layouts
        town = make_layouts.Layout(self.KIT, "t", "T", 3, "a", size=(20, 20), grow=(10, 8), lakes=self.SPEC["lakes"], spawn=[3, 3])
        town.path([[1, 3], [10, 3]], 2.0)
        self.assertTrue(town.put("house", -6, -5, "SW"))               # on the new land
        self.assertFalse(town.put("house", -9.5, 5, "SW"))             # over its edge
        back, side = town.quarter(["house", "house", "house"], ["house", "house"], street=-3.0)
        row = [p for p in town.spec["props"] if p["at"][1] == -5.25][:3]        # fronts on y = -4.25, 2 m deep
        self.assertEqual(len(row), 3)
        xs = sorted(p["at"][0] for p in row)
        self.assertGreaterEqual(xs[1] - xs[0], 4.0)                     # 4 m wide: shoulder to shoulder, not overlapping
        town.people(("a", 5, 3, 10))
        done = town.finished()
        self.assertEqual(done["size"], [30, 28])
        self.assertEqual(done["spawn"], [13, 11])
        self.assertEqual(done["lakes"][0]["center"], [24, 22])
        self.assertEqual(done["paths"][0]["points"], [[11, 11], [20, 11]])
        self.assertEqual(done["npcs"][0]["at"], [15, 11])
        self.assertEqual(done["props"][0]["at"], [4, 3])
        self.assertTrue(all(0 <= p["at"][0] <= 30 and 0 <= p["at"][1] <= 28 for p in done["props"]))
        report = build_town.audit(done, build_town.place_props(done, self.KIT), self.KIT)
        self.assertTrue(report["pass"], report)

    def test_layout_helper_refuses_what_does_not_fit(self):
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "towns"))
        import make_layouts
        kit = {**self.KIT, "lamp": {"id": "lamp", "kind": "prop", "width_m": 0.6, "depth_m": 0.6}}
        town = make_layouts.Layout(kit, "t", "T", 3, "a", size=(20, 20), lakes=self.SPEC["lakes"], spawn=[3, 3])
        street = town.path([[1, 3], [10, 3]], 2.0)
        self.assertTrue(town.put("house", 5, 8, "SW"))
        self.assertFalse(town.put("house", 5.5, 8.5, "SW"))            # on top of the first
        self.assertFalse(town.put("lamp", 5, 9.8))                     # in front of its door
        self.assertFalse(town.put("house", 5, 3, "SW"))                # on the street
        self.assertFalse(town.put("house", 14, 14, "SW"))              # in the lake
        self.assertFalse(town.put("house", 19.5, 5, "SW"))             # over the edge
        self.assertEqual(len(town.refused), 5)
        town.lamps(street, every=3.0, model="lamp")
        lamps = [p for p in town.spec["props"] if p["model"] == "lamp"]
        self.assertEqual(len(lamps), 3)
        self.assertEqual({round(abs(p["at"][1] - 3.0), 2) for p in lamps}, {1.55})   # beside the street, never on it
        report = build_town.audit(town.spec, build_town.place_props(town.spec, kit), kit)
        self.assertTrue(report["pass"], report)


class PipelineTests(unittest.TestCase):
    def _make_raw(self, root: Path) -> Path:
        raw = root / "raw"
        cell, factor = 16, 4
        meta = {"source": "t.glb", "view": "side2", "elevation": 0.0, "dirs": ["E", "W"], "cell": cell,
                "foot_y": 13, "supersample": factor, "units_per_px": 0.05,
                "clips": [{"name": "idle", "frames": 2, "duration": 0.5}, {"name": "walk", "frames": 3, "duration": 0.0}]}
        for clip in meta["clips"]:
            for d in meta["dirs"]:
                folder = raw / clip["name"] / d
                folder.mkdir(parents=True)
                for f in range(clip["frames"]):
                    frame = np.zeros((cell * factor, cell * factor, 4), dtype=np.uint8)
                    frame[16:48, 20 + f * 4:44 + f * 4] = (*(RED if d == "E" else BLUE), 255)
                    Image.fromarray(frame, "RGBA").save(folder / f"f{f:02d}.png")
        (raw / "render_meta.json").write_text(json.dumps(meta), encoding="utf-8")
        return raw

    def test_run_writes_atlas_meta_and_godot_resources(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            raw = self._make_raw(root)
            result = pixelize.run(raw, root / "out", "hero", colors=8)

            self.assertEqual(result["foot"], [8, 13])
            self.assertEqual(result["clips"]["idle"]["row"], 0)
            self.assertEqual(result["clips"]["walk"]["row"], 2)
            self.assertEqual(result["clips"]["idle"]["fps"], 4.0)       # 2 frames over 0.5 s
            self.assertEqual(result["warnings"], [])
            atlas = Image.open(root / "out" / "hero_atlas.png")
            self.assertEqual(atlas.size, (16 * 3, 16 * 4))             # widest clip x (2 clips * 2 dirs)
            self.assertEqual(atlas.getpixel((8, 8))[:3], RED)           # idle / E
            self.assertEqual(atlas.getpixel((8, 16 + 8))[:3], BLUE)     # idle / W
            self.assertTrue((root / "out" / "preview" / "hero_walk.gif").exists())

            project = root / "game"
            exported = export_godot.export(root / "out" / "hero.json", project, init_project=True)
            self.assertTrue(exported["created_project"])
            self.assertEqual(exported["animations"], ["idle_E", "idle_W", "walk_E", "walk_W"])
            tres = (project / "characters" / "hero" / "hero_frames.tres").read_text(encoding="utf-8")
            self.assertIn("load_steps=12", tres)                        # 10 frames + texture + resource
            self.assertIn('type="CircleShape2D"', (project / "characters" / "hero" / "hero.tscn").read_text(encoding="utf-8"))
            self.assertIn("region = Rect2(32, 48, 16, 16)", tres)       # walk / W / frame 2
            self.assertIn('"name": &"walk_W"', tres)
            scene = (project / "characters" / "hero" / "hero.tscn").read_text(encoding="utf-8")
            self.assertIn("offset = Vector2(0, -5)", scene)             # 16 / 2 - 13
            self.assertLess(scene.index('name="Shadow"'), scene.index('name="Sprite"'))   # drawn underneath
            self.assertTrue((project / "characters" / "hero" / "hero_shadow.png").exists())
            self.assertTrue((project / "demo_floor.gd").exists())
            self.assertIn("isometric = false", (project / "main.tscn").read_text(encoding="utf-8"))
            self.assertIn('PackedStringArray("E", "W")', scene)
            self.assertTrue((project / "project.godot").exists())

    def test_catalog_poster_and_gallery(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            library = root / "library"
            for name in ("hero", "pet"):
                raw = self._make_raw(root / name)
                pixelize.run(raw, library / name, name, colors=8)
            (library / "characters.json").write_text(json.dumps({"generator": "test", "characters": [
                {"id": "pet", "title": "Good Dog", "kind": "pet", "topology": "quadruped", "prompt": "a dog"}]}),
                encoding="utf-8")
            self.assertEqual(build_catalog.main(["--library", str(library), "--godot", str(root / "game")]), 0)

            catalog = json.loads((library / "CATALOG.json").read_text(encoding="utf-8"))
            self.assertEqual(catalog["count"], 2)
            self.assertEqual(catalog["kinds"], {"character": 1, "pet": 1})
            self.assertEqual([c["id"] for c in catalog["characters"]], ["pet", "hero"])     # described ones first
            pet = catalog["characters"][0]
            self.assertEqual((pet["title"], pet["prompt"]), ("Good Dog", "a dog"))
            self.assertEqual(pet["files"]["atlas"], "pet/pet_atlas.png")
            self.assertEqual(pet["clips"]["walk"]["row"], 2)
            self.assertNotIn("prompt", catalog["characters"][1])                            # unknown values are left out
            self.assertTrue((library / "showcase.png").exists())
            self.assertTrue((library / "showcase.gif").exists())

            gallery = (root / "game" / "gallery.tscn").read_text(encoding="utf-8")
            self.assertEqual(gallery.count("instance=ExtResource"), 2)
            self.assertEqual(gallery.count("use_keyboard = false"), 1)                       # the first one is playable
            self.assertIn('run/main_scene="res://gallery.tscn"', (root / "game" / "project.godot").read_text(encoding="utf-8"))
            self.assertTrue((root / "game" / "characters" / "pet" / "pet_frames.tres").exists())

    def test_wrong_raw_size_is_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            raw = self._make_raw(Path(td))
            Image.new("RGBA", (10, 10)).save(raw / "idle" / "E" / "f00.png")
            with self.assertRaises(ValueError):
                pixelize.run(raw, Path(td) / "out", "hero")


if __name__ == "__main__":
    unittest.main()
