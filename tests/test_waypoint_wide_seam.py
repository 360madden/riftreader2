"""Stopped western source extension. No process or input adapter."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from scripts import waypoint_seam_reference as seam, waypoint_wide_seam as wide
from scripts.movement_controller import Position


ROOT = wide.ROOT


class WideSeamTests(unittest.TestCase):
    def test_only_the_west_limit_can_be_extended_by_explicit_request(self):
        corners = [(x, z) for x in (7153., 7156.) for z in (3050., 3053.)]
        self.assertEqual(seam._envelope(corners, wide_seam=True), (7153., 3050., 7156., 3053.))
        with self.assertRaisesRegex(ValueError, "padded"):
            seam._envelope(corners)
        for point in [(7152.56, 3050.), (7175.44, 3050.), (7155., 3046.56), (7155., 3081.44)]:
            with self.subTest(point=point), self.assertRaisesRegex(ValueError, "padded"):
                seam._envelope([*corners[:3], point], wide_seam=True)
        for invalid in (0, 1, "wide", None):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                seam.SeamReference(ROOT, wide_seam=invalid)

    def test_archives_must_be_distinct_and_keep_the_same_padded_width(self):
        args = dict(seam_root=ROOT, lateral=1., padding=1.75, wide_seam=True)
        for edit in (dict(wide_seam=1), dict(wide_seam=False), dict(west_root=ROOT), dict(watch_root=ROOT),
                     dict(seam_root=None), dict(watch_facets=True), dict(padding=1.), dict(lateral=.99)):
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                wide.TerrainFeedback(ROOT/wide.FLOOR, [], Position(*wide.route.START), -110., 2.,
                                     **{**args, **edit})
        with self.assertRaisesRegex(ValueError, "terrain path"):
            wide.TerrainFeedback(ROOT/"seam-01/terrain.obj", [], Position(*wide.route.START), -110., 2., **args)
        with self.assertRaisesRegex(ValueError, "full stopped"):
            wide.replace_seam(ROOT, [])

    def test_cli_cannot_restore_an_arbitrary_path(self):
        with patch.object(wide, "_mesh", side_effect=AssertionError), redirect_stdout(StringIO()) as out:
            self.assertEqual(wide.main([str(Path("elsewhere")), "--restore"]), 2)
        report = json.loads(out.getvalue())
        self.assertEqual(report["status"], "blocked")
        self.assertTrue(report["STOP"])
        self.assertFalse(report["inputSent"] or report["executionEligible"])


@unittest.skipUnless((ROOT/wide.FLOOR).is_file(), "LEGION western archive unavailable")
class ArchiveTests(unittest.TestCase):
    def test_pinned_regeneration_covers_the_original_mesh_and_detects_changes(self):
        self.assertEqual(wide._mesh(ROOT), (ROOT/wide.FLOOR).read_bytes())
        with patch.object(wide, "_southwest", return_value=[]), self.assertRaisesRegex(ValueError, "seam join"):
            wide._mesh(ROOT)
        with patch.object(seam, "WIDE_FLOOR", "A"*64), self.assertRaisesRegex(ValueError, "source-hash"):
            next(wide._legs(ROOT))

    def test_rebuild_all_guides_with_exact_joins_and_original_limits(self):
        legs, report = wide.build(ROOT)
        self.assertEqual((len(legs), len(report["guides"])), (16, 16))
        self.assertEqual(legs[0][0], Position(*wide.route.START))
        self.assertEqual(legs[-1][1], Position(*wide.route.HANDOFF))
        self.assertTrue(all(a[1] == b[0] for a, b in zip(legs, legs[1:])))
        self.assertTrue(all(report[k] is v for k, v in wide.LIMITS.items()))
        self.assertAlmostEqual(report["distanceXZ"], 41.466054091048356)
        self.assertAlmostEqual(report["minimumObstacleXZ"], .8479559237365256)
        self.assertAlmostEqual(report["maxDiskHeightChange"], .00692995046784924)
        self.assertEqual(report["modelsSha256"], wide.MODELS)
        for p, q, guard in legs:
            model = guard.model
            self.assertEqual(model["directSeamSha256"], seam.INDEX)
            self.assertEqual(model["wideSeamSha256"], seam.WIDE_FLOOR)
            self.assertEqual((guard.lateral, guard.low, guard.high), (1., -1.75, guard.length+1.75))
            self.assertEqual((model["radial"], model["yError"], model["marginRequired"]), (.01, .020327, .30))
            self.assertGreater(model["modeledFloorLowerBound"], .032)
            self.assertEqual(guard.forward_limit, 150)
            self.assertLess(guard.check(p)["heightBound"], .001)
            self.assertLess(guard.check(q)["heightBound"], .001)
        with self.assertRaisesRegex(ValueError, "height"):
            guard.check(Position(p.x, p.y+1., p.z))
        with patch.object(wide, "_legs", return_value=legs), patch.object(wide, "MODELS", "B"*64), \
                self.assertRaisesRegex(ValueError, "changed western seam models"):
            wide.build(ROOT)
