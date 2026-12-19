"""No live access. Watch projections, seams and unqualified bridge stop."""
import math
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts import waypoint_watch_reference as watch
from scripts.waypoint_terrain_feedback import Position, TerrainFeedback


ROOT = Path(__file__).resolve().parents[1]/"artifacts/patch-recovery/patch-20261219-01"
START = [7171.45, 871.7778136503032, 3050.]
CORNERS = [(x, z) for x in (7170., 7176.) for z in (3049., 3051.)]
FLOOR = ROOT/"watch-01/terrain.obj"
REFS = [(ROOT/"livecheck-archive-02"/name, pin) for name, pin in watch.seam.west.REFS]


class BoundsTests(unittest.TestCase):
    def test_facets_require_watch_and_exactly_one_gate(self):
        for value in (True, 1, "yes"):
            with self.assertRaisesRegex(ValueError, "Watch archive"):
                watch.corridor.review(FLOOR, [], START, 90., 2., watch_facets=value)
        gate = ("watch-mesh", list(watch.GATE), [[7175., 800., 3051.]]*2, .050001)
        other = ("watch-mesh", [384, 31472, watch.GATE[2]], gate[2], .050001)
        for rows in ([gate], [gate]*2+[other]*496, [other]*498):
            with self.assertRaisesRegex(ValueError, "gate-inventory"):
                watch._mesh_bounds(rows, CORNERS, watch._envelope(CORNERS))

    def test_refines_only_one_body_and_keeps_all_faces(self):
        near = [(7175., 901., 3050.), (7176., 901., 3050.), (7175., 902., 3050.)]
        far = [(7180., 800., 3050.), (7181., 800., 3050.), (7180., 801., 3051.)]
        other = ("watch-mesh", [384, 31472, watch.GATE[2]], watch._bounds_xyz(far), .050001)
        gate = ("watch-mesh", list(watch.GATE), watch._bounds_xyz(near+far), .050001)
        env = watch._envelope(CORNERS)
        with patch.object(watch, "_gate_faces", return_value=[far]*651+[near]):
            result = watch._mesh_bounds([gate]+[other]*497, CORNERS, env)
            self.assertEqual(result["facetCheck"]["faceIndex"], 651)
            self.assertEqual(result["id"], gate[1])
            self.assertLess(result["gap"], 0)
        with patch.object(watch, "_gate_faces", return_value=[far]*652):
            close = (*other[:2], watch._bounds_xyz(near), .050001)
            result = watch._mesh_bounds([gate]+[other]*496+[close], CORNERS, env)
            self.assertEqual(result["id"], other[1])
            self.assertLess(result["gap"], 0)
            self.assertGreater(result["facetCheck"]["faceGap"], 3.)

    def test_rejects_mixed_roots_bad_width_and_long_guides(self):
        settings = dict(lateral=1., padding=1.75, watch_root=ROOT)
        for change in (dict(lateral=True), dict(lateral=.8), dict(padding=1.7),
                       dict(west_root=ROOT), dict(seam_root=ROOT), dict(watch_root=object())):
            with self.assertRaises(ValueError):
                watch.corridor.review(FLOOR, [], START, 90., 2., **{**settings, **change})
        with self.assertRaisesRegex(ValueError, "terrain path"):
            watch.corridor.review(ROOT/"seam-01/terrain.obj", [], START, 90., 2., **settings)
        for distance in (.30, 2.951, False, math.inf):
            with self.assertRaises(ValueError):
                watch.review(ROOT, START, 90., distance)

    def test_strict_padded_interval(self):
        self.assertEqual(watch._envelope(CORNERS), (7170., 3049., 7176., 3051.))
        for corner in [(7168.56, 3050.), (7223.44, 3050.), (7172., 3046.56),
                       (7172., 3053.44), (7172., math.nan)]:
            with self.assertRaises(ValueError):
                watch._envelope([*CORNERS[:3], corner])

    def test_anchor_and_scaled_cylinder(self):
        env = watch._envelope(CORNERS)
        rows = [("watch-empty-7318", "anchor", [[7175., 800., 3051.]]*2, 0.)]
        with self.assertRaisesRegex(ValueError, "incomplete"):
            watch._bounds(rows, CORNERS, env)
        rows.append(("watch-cylinder", [1, 4], [[7177., 910., 3051.], [7178., 913., 3052.]], .20))
        bounds = watch._bounds(rows, CORNERS, env)
        self.assertLess(bounds["watch-empty-7318"]["gap"], 0)
        self.assertAlmostEqual(bounds["watch-cylinder"]["gap"], 1.-.51-.20-1e-7)

    def test_missing_or_changed_package(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        with self.assertRaises(ValueError):
            watch._additional(root)
        (root/"watch-01").mkdir()
        (root/"watch-01/index.json").write_bytes(b"{}")
        with self.assertRaisesRegex(ValueError, "sha-mismatch"):
            watch._additional(root)


@unittest.skipUnless((ROOT/"watch-01/index.json").is_file(), "LEGION Watch archive unavailable")
class WatchArchiveTests(unittest.TestCase):
    def test_margin_and_original_body_must_match_export(self):
        with self.assertRaisesRegex(ValueError, "gate-bounds"):
            watch._gate_faces([[0., 0., 0.]]*2, .050001)
        with self.assertRaisesRegex(ValueError, "gate-identity"):
            watch._gate_faces([[0., 0., 0.]]*2, .05)

    def test_overlap_and_reference_binding(self):
        def common(path, pin):
            mesh, _ = watch.corridor.read_mesh(path, pin)
            return {tuple(sorted(face)) for face in mesh
                    if all(7168 <= x <= 7178 and 3044 <= z <= 3056 for x, _, z in face)}
        overlap = common(FLOOR, watch.FLOOR)
        self.assertEqual(len(overlap), 60)
        self.assertEqual(overlap, common(ROOT/"seam-01/terrain.obj", watch.seam.FLOOR))
        source = watch.WatchReference(ROOT)
        for refs in (REFS[:1], REFS[::-1]):
            with self.assertRaisesRegex(ValueError, "reference-set"):
                source.obstacles(refs, CORNERS)
        with patch.object(watch.seam, "ARCHIVE", ROOT/"missing"):
            with self.assertRaisesRegex(ValueError, "source-unavailable"):
                source.obstacles(REFS, CORNERS)

    def test_preserves_unreplaced_categories(self):
        previous = watch.corridor._obstacles(REFS, CORNERS)[3]
        host, pin, _, bounds = watch.WatchReference(ROOT).obstacles(REFS, CORNERS)
        self.assertEqual((host, pin), ("LEGION", watch.FLOOR))
        for key, prior in previous.items():
            if key in watch.DIRECT or key in watch.seam.DIRECT:
                self.assertEqual(bounds[key]["transferredGap"], prior["gap"])
                expected = watch.INDEX if key in watch.DIRECT else watch.seam.INDEX
                self.assertEqual(bounds[key]["referenceSha256"], expected)
            else:
                self.assertEqual(bounds[key], prior)

    def test_feedback_and_out_of_scope_bridge(self):
        guard = TerrainFeedback(FLOOR, REFS, Position(*START), 90., 48/18,
                                lateral=1., padding=1.75, watch_root=ROOT)
        self.assertNotIn("directSeamSha256", guard.model)
        self.assertNotIn("directWestSha256", guard.model)
        self.assertEqual(guard.model["directWatchSha256"], watch.INDEX)
        self.assertLess(guard.check(guard.goal(.55))["heightBound"], .020327)
        self.assertTrue(guard.model["STOP"])
        self.assertFalse(guard.model["executionEligible"])
        self.assertLess(guard.model["obstacleXZ"]["watch-empty-7318"]["transferredGap"], 0)
        end = watch.review(ROOT, [7216.783333333333, 871.7761865234374, 3050.], 90., 48/18)
        self.assertTrue(end["modelPassed"])
        self.assertAlmostEqual(end["minimumObstacleXZ"], .922966268)
        self.assertLess(end["obstacleXZ"]["watch-cylinder"]["transferredGap"], 0)
        blocked = watch.review(ROOT, [7217.85, 871.7761865234374, 3050.], 90., 48/18)
        self.assertFalse(blocked["modelPassed"])
        self.assertLess(blocked["minimumObstacleXZ"], 0)
        self.assertEqual(blocked["obstacleXZ"]["watch-mesh"]["id"][0], 384)
