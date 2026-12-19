"""Reproducible offline checks, no route artifacts or client required."""
from contextlib import redirect_stdout
from io import StringIO
import json
import math
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts import waypoint_watch_approach as route

ROOT = Path(__file__).resolve().parents[1]/"artifacts/patch-recovery/patch-20261219-01"


def guide(origin, angle, distance):
    a = math.radians(angle)
    x, y, z = origin
    goal = [x+distance*math.sin(a), y, z+distance*math.cos(a)]
    return dict(STOP=True, modelPassed=True, executionEligible=False, bearing=angle,
                origin=origin, goalXYZ=goal, distanceXZ=distance, minimumObstacleXZ=.5,
                modeledFloorLowerBound=.01, maxDiskHeightChange=.012,
                obstacleXZ={"test": dict(gap=.5)},
                references=[dict(path="snapshot/ref.json", sha256="A"*64)])


class BuilderTests(unittest.TestCase):
    def test_missing_archive_exits_stopped(self):
        with tempfile.TemporaryDirectory() as root, redirect_stdout(StringIO()) as stream:
            self.assertEqual(route.main([root]), 1)
        result = json.loads(stream.getvalue())
        self.assertEqual(result["status"], "blocked")
        self.assertEqual(result["guides"], [])
        self.assertTrue(result["STOP"])
        self.assertFalse(result["executionEligible"])

    def test_digest_normalizes_directory_only(self):
        model = guide(route.START, 90., 2.)
        pin = route.model_digest(model)
        ref, = model["references"]
        ref["path"] = r"C:\archive\ref.json"
        self.assertEqual(route.model_digest(model), pin)
        for k, v in (("path", "other.json"), ("sha256", "B"*64)):
            other = dict(model, references=[{**ref, k: v}])
            self.assertNotEqual(route.model_digest(other), pin)
        model["obstacleXZ"]["test"]["gap"] += 1e-10
        self.assertNotEqual(route.model_digest(model), pin)

    def test_guide_veto_and_missing_handoff_return_no_partial_guides(self):
        def reject_second(root, origin, angle, distance):
            return dict(guide(origin, angle, distance), modelPassed=origin == list(route.START))

        with patch.object(route, "_overlap", return_value=60), \
                patch.object(route.seam, "review", side_effect=reject_second):
            report = route.build(ROOT, full=True)
        self.assertEqual(report["guides"], [])
        self.assertEqual(report["reason"], "blocked seam guide 2")
        with patch.object(route.seam.corridor, "read_mesh", return_value=([], "")):
            report = route.build(ROOT)
        self.assertEqual(report["reason"], "terrain handoff")
        self.assertEqual(report["status"], "blocked")

    def test_thresholds_and_no_execution(self):
        original = guide(route.START, 90., 2.)
        self.assertNotIn("model", route._summary(original, "seam", 1, False))
        for change in (dict(minimumObstacleXZ=.30), dict(maxDiskHeightChange=.020328),
                       dict(modeledFloorLowerBound=0), dict(STOP=False), dict(executionEligible=True)):
            with self.assertRaises(ValueError):
                route._summary(dict(original, **change), "seam", 1, True)

    def test_unpinned_models_with_correct_endpoints_do_not_pass(self):
        def substitute(root, origin, angle, distance):
            row = guide(origin, angle, distance)
            if abs(row["goalXYZ"][2]-3050) < .001:
                row["goalXYZ"] = list(route.HANDOFF)
            return row

        with patch.object(route, "_overlap", return_value=60), \
                patch.object(route.seam, "review", side_effect=substitute):
            result = route.build(ROOT)
        self.assertEqual(result["status"], "blocked")
        self.assertEqual(result["reason"], "seam model mismatch")
        self.assertEqual(result["guides"], [])


@unittest.skipUnless((ROOT/"watch-01/index.json").is_file(), "LEGION archive unavailable")
class ArchiveTests(unittest.TestCase):
    def test_full_rebuild_exact_handoff_and_bridge_stop(self):
        result = route.build(ROOT, full=True)
        self.assertEqual(result["status"], "passed", result.get("reason"))
        self.assertEqual(result["courseSha256"], "B2E546E28A075FEAC6A18C1E74A52B4B32E60A8D951AFEF31CFBF7AF38836D25")
        guides = result["guides"]
        self.assertEqual([g["mode"] for g in guides], ["seam"]*11+["watch"]*18)
        self.assertEqual([t["beforeGuide"] for t in result["turns"]], [3, 4, 12])
        self.assertEqual(result["sharedTriangles"], 60)
        self.assertEqual(guides[11]["origin"], list(route.HANDOFF))
        previous = list(route.START)
        for i, g in enumerate(guides, 1):
            self.assertEqual(g["index"], i)
            self.assertEqual(g["origin"], previous)
            self.assertEqual(g["modelSha256"], route.model_digest(g["model"]))
            previous = g["goalXYZ"]
        self.assertEqual(previous, list(route.END))
        self.assertAlmostEqual(result["lengthXZ"], 76.9408299235464)
        self.assertGreater(result["minimumObstacleXZ"], .65)
        self.assertEqual(result["excludedBridge"]["ordinal"], 384)
        self.assertLess(result["excludedBridge"]["gap"], 0)
        for key, expected in route.LIMITS.items():
            self.assertIs(result[key], expected)
