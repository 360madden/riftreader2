"""Pure geometry controls and optional local stationary record replay."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts import waypoint_player_support_1182 as support

ARCHIVE = Path(__file__).resolve().parents[1]/"artifacts/patch-recovery/patch-20261219-01"
ROOT = [7164.19189453125, 871.771484375, 3075.890625]
POINT = dict(pointXYZ=[7164.19189453125, 871.7664794921875, 3075.88916015625],
             normalXYZ=[-0., 0.9999861717224121, 0.005279467906802893],
             shapeKeyB=65789, storedDistanceOrCastFraction=.005021333694458008)
FACE = [(7166., 871.7266845703125, 3074.), (7164., 871.7161865234375, 3076.),
        (7166., 871.7161865234375, 3076.)]


class PlayerSupportTests(unittest.TestCase):
    def test_observed_point_matches_only_after_final_rounding(self):
        value = support._measure(ROOT, POINT, .25, [FACE], [FACE])
        self.assertNotEqual(value["predictedPointXYZ"], POINT["pointXYZ"])
        self.assertAlmostEqual(value["residual"], .00011916972322)
        self.assertEqual(value["predictedPointFloat32XYZ"], POINT["pointXYZ"])
        self.assertTrue(value["float32MatchesStoredPoint"])
        self.assertAlmostEqual(value["storedPointSignedPlaneOffset"], .049710483)
        self.assertAlmostEqual(value["normalErrorDegrees"], .001748474)
        self.assertAlmostEqual(value["rootAboveTrialTangentY"], .0047196068)
        self.assertAlmostEqual(value["rootMinusPlannerY"], -.0052831484)

    def test_telemetry_and_planner_radii_yield_visible_mismatch(self):
        for radius, steps in ((.474999994, -4), (.50, -5)):
            result = support._measure(ROOT, POINT, radius, [FACE], [FACE])
            self.assertFalse(result["float32MatchesStoredPoint"])
            self.assertEqual(result["float32MinusStoredXYZ"][2], steps/4096)

    def test_signed_offset_survives_winding_and_point_below_plane(self):
        reversed_face = list(reversed(FACE))
        point = dict(POINT, pointXYZ=[ROOT[0], 871.70, ROOT[2]])
        result = support._measure(ROOT, point, .25, [reversed_face], [reversed_face])
        self.assertFalse(result["float32MatchesStoredPoint"])
        self.assertAlmostEqual(result["storedPointSignedPlaneOffset"], -.0167604)
        self.assertGreater(result["terrainNormalXYZ"][1], 0)

    def test_different_ambiguous_or_missing_support_and_bad_normal_rejected(self):
        lifted = [(x, y+.01, z) for x, y, z in FACE]
        for mesh in ([], [FACE, FACE], [lifted]):
            with self.assertRaises(ValueError):
                support._measure(ROOT, POINT, .25, mesh, [FACE])
        for normal in ([0., 0., 0.], [0., -1., 0.], [0., 1., float("nan")]):
            with self.assertRaisesRegex(ValueError, "invalid-support"):
                support._measure(ROOT, dict(POINT, normalXYZ=normal), .25, [FACE], [FACE])

    def test_unpinned_report_rejected_even_with_complete_status(self):
        with TemporaryDirectory() as root:
            owner = Path(root)/support.OWNER
            owner.mkdir(parents=True)
            (owner/"report.json").write_text('{"status":"complete","STOP":true}', encoding="utf8")
            with self.assertRaisesRegex(ValueError, "sha-mismatch"):
                support.review(root)
            with redirect_stdout(StringIO()) as output:
                self.assertEqual(support.main([root]), 2)
            result = json.loads(output.getvalue())
            self.assertTrue(result["STOP"])
            self.assertFalse(result["executionEligible"])

    @unittest.skipUnless((ARCHIVE/support.OWNER/"report.json").exists(), "local 1182 archive absent")
    def test_pinned_report_raw_snapshots_and_both_meshes(self):
        result = support.review(ARCHIVE)
        self.assertEqual(result["retainedFileCount"], 76)
        self.assertEqual(result["capsule"]["radius"], .25)
        self.assertAlmostEqual(result["capsule"]["height"], 2.20000004768)
        self.assertEqual(result["comparison"]["westFaceIndex"], 10927)
        self.assertEqual(result["comparison"]["seamFaceIndex"], 23)
        self.assertTrue(result["comparison"]["float32MatchesStoredPoint"])
        self.assertTrue(result["STOP"])
        for key in ("navigationQualified", "executionEligible", "currentFrameContactQualified",
                    "manifoldFreshnessVerified", "storedScalarMeaningVerified", "sourceObjectJoined",
                    "worldCollisionVerified", "physicalBlockingQualified", "sampledSimultaneously"):
            self.assertIs(result[key], False)

    @unittest.skipUnless((ARCHIVE/support.OWNER/"report.json").exists(), "local 1182 archive absent")
    def test_rechecks_both_raw_brackets_independently_of_summary(self):
        original = support.load

        def changed(path, pin):
            value, sha = original(path, pin)
            if path.name == "stored-manifold-points-after.snapshot.json":
                value["chunks"][0]["bytesRead"] -= 1
            return value, sha

        with patch.object(support, "load", side_effect=changed):
            with self.assertRaisesRegex(ValueError, "chunk"):
                support.review(ARCHIVE)


if __name__ == "__main__":
    unittest.main()
