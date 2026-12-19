"""Offline out-and-back checks on a synthetic grid and pinned local bounds."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scripts import waypoint_local_corridor as corridor


class LocalCorridorTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.floor = self.root / "terrain.obj"
        self.doc = dict(host="SIM", STOP=True, inputSent=False, executionEligible=False,
                        navigationQualified=False, worldCollisionVerified=False,
                        origin=[0, .06, 0], bearing=0, rangeAlong=[-1., 1.], lateral=1.,
                        radial=.010, yError=.020327, marginRequired=.30,
                        pins={"census": "B"*64},
                        obstacleXZ={k: {"gap": 20.} for k in corridor.CATEGORIES})
        self.doc["obstacleXZ"]["west-mesh"]["gap"] = 10.
        self.grid()

    def grid(self, slope=0., *, omit=None, duplicate=None, step=None, wrong_diagonal=None):
        lines = []
        for x in range(-8, 8, 2):
            for z in range(-8, 10, 2):
                if (x, z) == omit:
                    continue
                index = sum(line.startswith("v ") for line in lines) + 1
                for u, v in ((x, z), (x+2, z), (x, z+2), (x+2, z+2)):
                    y = v*slope + (.01 if (x, z) == step else 0.)
                    lines.append(f"v {u} {y} {v}")
                lines.append(f"f {index} {index+1} {index+2}")
                other = index if (x, z) == wrong_diagonal else index+1
                lines.append(f"f {other} {index+2} {index+3}")
                if (x, z) == duplicate:
                    lines.append(lines[-1])
        self.floor.write_bytes(("\n".join(lines)+"\n").encode())
        self.doc["terrainSha256"] = hashlib.sha256(self.floor.read_bytes()).hexdigest()

    def reference(self, name="ref.json"):
        path = self.root / name
        path.write_bytes(json.dumps(self.doc).encode())
        return str(path), hashlib.sha256(path.read_bytes()).hexdigest()

    def review(self, distance=5., **kwargs):
        return corridor.review(self.floor, [self.reference()], [.25, .06, .25], 0., distance, **kwargs)

    def test_flat_complete_grid_includes_all_chords_and_padded_envelope(self):
        r = self.review()
        self.assertTrue(r["modelPassed"])
        self.assertEqual(r["rangeAlong"], [-1.10, 6.10])
        self.assertEqual(r["goalXYZ"], [.25, .06, 5.25])
        self.assertEqual(r["endpoints"][1]["source"], "modeled-goal")
        self.assertNotIn("observedXYZ", r["endpoints"][1])
        self.assertEqual(r["centerlineXYZ"][0], r["centerlineXYZ"][-1])
        self.assertIn(r["goalXYZ"], r["centerlineXYZ"])
        self.assertAlmostEqual(r["modeledFloorLowerBound"], .06-.020327, places=6)
        self.assertAlmostEqual(r["minimumObstacleXZ"], 10.-(6.35-1), places=6)
        self.assertGreater(r["centerlineSweepLowerBound"], 0)
        self.assertTrue(r["STOP"] and r["simulationOnly"])
        for key in ("inputSent", "executionEligible", "navigationQualified", "worldCollisionVerified"):
            self.assertFalse(r[key])

    def test_terrain_height_and_signed_axes(self):
        self.grid(.05)
        r = self.review()
        self.assertTrue(r["modelPassed"])
        self.assertAlmostEqual(r["goalXYZ"][1], 5.25*.05+.06+.5*((1+.05**2)**.5-1))
        r = corridor.review(self.floor, [self.reference()], [.25, .06, .25], -90, 4)
        self.assertAlmostEqual(r["goalXYZ"][0], -3.75)
        self.assertAlmostEqual(r["goalXYZ"][2], .25)

    def test_nominally_clear_centerline_is_insufficient_with_overshoot(self):
        self.doc["obstacleXZ"]["west-cylinder"]["gap"] = 5.65
        self.assertTrue(self.review(padding=.5)["modelPassed"])
        r = self.review()
        self.assertLessEqual(r["minimumObstacleXZ"], .30)
        self.assertFalse(r["modelPassed"])

    def test_corner_loss_and_common_archive_bounds(self):
        first = self.reference()
        self.doc.update(rangeAlong=[-1, 2])
        second = self.reference("second.json")
        r = corridor.review(self.floor, [first, second], [.25, .06, .25], 0, 5., lateral=2.)
        self.assertAlmostEqual(r["minimumObstacleXZ"], 10.-(4.35**2+1.25**2)**.5, places=6)
        self.doc["pins"]["census"] = "C"*64
        with self.assertRaisesRegex(ValueError, "mixed"):
            corridor.review(self.floor, [first, self.reference("second.json")], [.25, .06, .25], 0, 5.)

    def test_missing_off_axis_coverage_and_overlapping_faces_block(self):
        for key in ("omit", "step", "duplicate", "wrong_diagonal"):
            with self.subTest(key=key):
                self.grid(**{key: (-2, 2)})
                with self.assertRaisesRegex(ValueError, "grid|terrain step"):
                    self.review()
        self.grid()
        with self.assertRaisesRegex(ValueError, "coverage"):
            self.review(distance=9.)

    def test_invalid_pins_and_untrusted_sources(self):
        ref = self.reference()
        Path(ref[0]).write_bytes(b"{}")
        with self.assertRaisesRegex(ValueError, "SHA256"):
            corridor.review(self.floor, [ref], [.25, .06, .25], 0, 5)
        for key, value in (("STOP", False), ("executionEligible", True), ("yError", 0),
                           ("radial", .001), ("marginRequired", .20), ("obstacleXZ", {})):
            saved = self.doc[key]
            self.doc[key] = value
            with self.assertRaisesRegex(ValueError, "reference"):
                self.review()
            self.doc[key] = saved
        self.floor.write_bytes(b"")
        with self.assertRaisesRegex(ValueError, "SHA256"):
            self.review()

    def test_vertical_mismatch_or_steep_slope_cannot_pass(self):
        r = corridor.review(self.floor, [self.reference()], [.25, .09, .25], 0., 5)
        self.assertFalse(r["modelPassed"])
        self.assertFalse(r["endpoints"][0]["diskWithinReference"])
        self.grid(.5)
        r = self.review()
        self.assertFalse(r["modelPassed"])
        self.assertLess(r["modeledFloorLowerBound"], 0)

    def test_cli_exit_status(self):
        args = [str(self.floor), "--origin", ".25", ".06", ".25", "--bearing", "0",
                "--distance", "5", "--reference"]
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            self.assertEqual(corridor.main(args+list(self.reference())), 0)
            self.doc["obstacleXZ"]["west-mesh"]["gap"] = 5.
            self.assertEqual(corridor.main(args+list(self.reference())), 1)
            self.assertEqual(corridor.main(args+list(self.reference())+["--padding", "-1"]), 2)
