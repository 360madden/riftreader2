"""Source-only controls and optional retained LEGION integration for the West crossing."""
import math
from pathlib import Path
import unittest
from unittest.mock import patch

from scripts import waypoint_west_approach as approach

ROOT = Path(__file__).resolve().parents[1]/"artifacts/patch-recovery/patch-20261219-01"


class ApproachTests(unittest.TestCase):
    def test_rectangle_is_direction_independent_and_checks_interior_samples(self):
        a, b = approach.START, approach.ANCHOR
        self.assertLess(approach._footprint([a, b]), 1e-10)
        self.assertLess(approach._footprint([b, a]), 1e-10)
        for along, lateral in ((-1.76, 0), (approach.LENGTH+1.76, 0), (10, 1.01)):
            x, z = approach.local._corners(a, approach.BEARING, [along, along], lateral)[0]
            with self.assertRaisesRegex(ValueError, "outside West"):
                approach._footprint([a, [x, 871., z], b])
        with self.assertRaises(ValueError):
            approach._footprint([a, [math.nan, 871., 3080.], b])

    def test_missing_or_altered_terrain_fails_closed(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(OSError):
                approach.review(tmp)
            obj = Path(tmp)/"livecheck-connect-02/western-floor.obj"
            obj.parent.mkdir()
            obj.write_bytes(b"v 0 0 0\n")
            with self.assertRaisesRegex(ValueError, "SHA"):
                approach.review(tmp)

    def test_changed_body_count_rejected(self):
        def fake(path, pin):
            if path.name == "typed-residual-bounds.json":
                return {"rows": [{"boundsXYZ": []}]*14}
            count = 165 if "2816" in path.name else 250
            return {"bodies": [{"kind": "mesh", "boundsXYZ": []}]*count}
        model = dict(core=[[]]*195, pins={"folder\\world_6912_"+z+".cdr.bodies.json": "a"*64
                                         for z in ("2816", "3072")})
        with patch.object(approach.bridge, "_pinned", fake):
            with self.assertRaisesRegex(ValueError, "incomplete"):
                approach.bridge._bodies(ROOT, model)


@unittest.skipUnless((ROOT/"seam-01/index.json").is_file() and approach.seam.ARCHIVE.is_dir(),
                     "retained LEGION archive unavailable")
class RetainedTests(unittest.TestCase):
    def test_whole_envelope_and_obstacle_inventory(self):
        r = approach.review(ROOT)
        self.assertTrue(r["modelPassed"])
        self.assertAlmostEqual(r["distanceXZ"], 23.15452818435)
        self.assertEqual((r["count"], r["terrainFaces"], r["maxJump"]), (28, 196, 0))
        self.assertGreater(r["envelopeFloorLower"], .0216)
        self.assertLess(r["maxDiskHeightChange"], r["heightError"])
        self.assertGreater(r["minimumObstacleXZ"], 4.33)
        groups = r["obstacleXZ"]
        for key, count in (("westMesh", 415), ("westResidual", 15), ("cylinderCore", 195),
                           ("west-empty-7318", 67), ("west-no-7318", 2), ("east-mesh", 126)):
            self.assertEqual(groups[key]["count"], count)
        for key, value in approach.LIMITS.items():
            self.assertIs(r[key], value)

    def test_feedback_stays_inside_the_reviewed_strip_in_both_directions(self):
        # No resets at Z=3072. Each run gets one simulator and one initial
        # pose. Use the actual translation samples and all intervening
        # support transitions, not interpolation of the old target heights.
        from tests.test_waypoint_corridor import PROFILES, app, terrain_replay

        report = approach.review(ROOT)
        self.assertTrue(report["modelPassed"])
        fixture = approach.bridge._pinned(approach.bridge.FIXTURES/"watch_west_approach.json",
                                          approach.bridge.WEST)
        path = approach.bridge.assemble(fixture)["pointsXYZ"][:report["count"]]
        floor, _, _ = approach._floor(ROOT, report["envelopeXZ"])
        bounds = app.ArrivalBounds.independent_reads(horizontal_error=report["radial"],
                                                     height_error=report["heightError"])
        self.assertEqual(len(PROFILES), 7)
        for name in PROFILES:
            for index in range(8):
                with self.subTest(profile=name, heading=index % 4, reverse=index >= 4):
                    legs, _, trace, surface = terrain_replay(
                        path, name, index, bounds, floor, offset=approach.local.OFFSET)
                    self.assertEqual(len(legs), len(path))
                    for leg in legs:
                        self.assertEqual(leg["status"], "arrived")
                        self.assertLessEqual(leg["distance"] + bounds.horizontal_error, .30)
                        dy = abs(leg["position"]["y"] - leg["goal"]["y"])
                        self.assertLessEqual(dy + bounds.height_error, .50)
                    self.assertEqual(surface["maxJump"], 0)
                    knots = surface["pointsXYZ"]
                    self.assertTrue(any(z == 3072 for _, _, z in knots))
                    for track in (trace, knots):
                        self.assertLess(approach._footprint(track), report["lateral"])
                    result = approach.local.sweep_track(
                        knots, floor, horizontal_error=bounds.horizontal_error,
                        height_error=bounds.height_error)
                    self.assertTrue(result["positiveSeparationProved"])
                    self.assertGreater(result["approximateLowerBound"], 0)

    def test_strict_margin_contact_does_not_pass(self):
        with patch.object(approach, "_structures", return_value={"body": {"gap": .30}}):
            report = approach.review(ROOT)
        self.assertFalse(report["modelPassed"])
        self.assertTrue(report["STOP"])
