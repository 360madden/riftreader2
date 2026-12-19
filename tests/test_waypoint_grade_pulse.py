"""Pure grade screen and optional replay of the retained LEGION observations."""
import hashlib
import json
import math
from pathlib import Path
import unittest

from scripts import waypoint_grade_pulse as grade

PATCH = Path(__file__).resolve().parents[1]/"artifacts/patch-recovery/patch-20261219-01"
NAV = PATCH/"navigation-live-02"
LEGS = "01 02a 03 05a 06a 07a 08 09 10 11 12 13 14 15 16 17 18a 19 20 21 22".split()


def fixture(degrees=0., **overrides):
    slope = math.tan(math.radians(degrees))
    row = dict(schema="rr2.local-corridor/1", host="LEGION", modelPassed=True, STOP=True,
               simulationOnly=True, inputSent=False, worldCollisionVerified=False,
               executionEligible=False, navigationQualified=False, marginRequired=.30,
               radial=.010, yError=.020327, minimumObstacleXZ=.65, modeledFloorLowerBound=.028,
               maxDiskHeightChange=.011, centerlineMaxSlopeDegrees=degrees, terrainLipschitz=slope+1e-7)
    return {**row, **overrides}


class GradeTests(unittest.TestCase):
    def test_observed_grades_and_too_steep_veto(self):
        for degrees, cap in ((0., 150), (6.94958, 150), (8.47876, 120), (8.63658, 120), (10.06827, 100)):
            self.assertEqual(grade.grade_pulse_limit(fixture(degrees)), cap)
        with self.assertRaisesRegex(ValueError, "no supported"):
            grade.grade_pulse_limit(fixture(10.1))

    def test_longest_strict_step(self):
        for degrees in range(11):
            ms = grade.grade_pulse_limit(fixture(degrees))
            slope = math.tan(math.radians(degrees))
            lift = .5*(math.hypot(1, slope)-1)

            def delta(t):
                return (t+10.49)*.006705*slope + lift + .01051

            self.assertIn(ms, range(100, 151, 5))
            self.assertLess(delta(ms), .15)
            if ms < 150:
                self.assertGreaterEqual(delta(ms+5), .15)

    def test_reject_unverified_or_inconsistent_model(self):
        for key in fixture():
            row = fixture()
            row.pop(key)
            with self.assertRaises(ValueError, msg=key):
                grade.grade_pulse_limit(row)
        for change in (dict(STOP=False), dict(host="elsewhere"), dict(executionEligible=True),
                       dict(inputSent=True), dict(modelPassed=1), dict(maxDiskHeightChange=.020328),
                       dict(yError=.021), dict(radial=0), dict(minimumObstacleXZ=.30), dict(marginRequired=0),
                       dict(terrainLipschitz=.01), dict(modeledFloorLowerBound=0)):
            with self.assertRaises(ValueError, msg=change):
                grade.grade_pulse_limit(fixture(10., **change))
        for value in (True, "0", -1., 90., math.inf, math.nan, None):
            with self.assertRaises(ValueError):
                grade.grade_pulse_limit(fixture(centerlineMaxSlopeDegrees=value))


def read(path):
    return json.loads(path.read_bytes())


class RetainedTests(unittest.TestCase):
    @unittest.skipUnless((NAV/"stage-leg22/settled.json").is_file(), "LEGION feedback unavailable")
    def test_observed_paired_travel_and_vertical_span(self):
        from scripts import waypoint_local_corridor as corridor, waypoint_west_reference as west
        from scripts.waypoint_surface_profile import floor_sampler

        mesh, _ = corridor.read_mesh(PATCH/"livecheck-position-01/terrain-6912-3072.obj", west.FLOOR)
        offsets, long_holds, pin = [], 0, hashlib.sha256()
        for tag in LEGS:
            folder = NAV/("stage-leg"+tag)
            files = sorted(folder.glob("measured-*.json"))
            for path in [folder/name for name in ("start.json", "result.json", "settled.json")]+files:
                pin.update(hashlib.sha256(path.read_bytes()).digest())
            self.assertEqual(read(folder/"settled.json")["status"], "pass")
            terrain = read(folder/"start.json")["terrain"]
            self.assertEqual(terrain["meshSha256"], west.FLOOR)
            sample = floor_sampler([mesh[i] for i in terrain["terrainFaces"]], offset=.06, slope_adjusted=True)
            actions = read(folder/"result.json")["actions"]
            for path in files:
                report = read(path)
                fb = report["xyzFeedback"]
                for point in [fb["beforeXYZ"], *report["xyzTrace"]["samples"], fb["afterXYZ"]]:
                    offsets.append(point["y"] - sample(point["x"], point["z"]))
                requested = report["holdMilliseconds"]
                if requested < 80:
                    continue
                long_holds += 1
                self.assertEqual(report["keys"], ["w"])
                seed = actions[int(path.stem.split("-")[1])-1]["seedFeedback"]
                midpoint = report["keyHoldWindows"][0]["midpointMillisecondsCandidate"]
                self.assertEqual(seed["holdMilliseconds"], midpoint)
                for ms in range(100, 151, 5):
                    travel = seed["alongDistance"]*(ms+midpoint-requested)/midpoint
                    self.assertLess(math.hypot(travel, seed["crossDistance"]),
                                    grade.SPEED_PER_MS*(ms+grade.EXCESS_MS))
        self.assertEqual(pin.hexdigest(), "e2d05e65386b20f24b77d9d3b89cce7c3aa8437b44b86547e6cf70a85bfd59f4")
        self.assertEqual((long_holds, len(offsets)), (51, 1153))
        self.assertLess(max(offsets)-min(offsets)+.0001, grade.OFFSET_SPAN)

    @unittest.skipUnless((PATCH/"watch-01/index.json").is_file(), "LEGION Watch archive unavailable")
    def test_approach_caps(self):
        from scripts.waypoint_watch_approach import build
        report = build(PATCH, full=True)
        self.assertEqual(report["status"], "passed", report.get("reason"))
        caps = [grade.grade_pulse_limit(g["model"]) for g in report["guides"]]
        self.assertEqual(len(caps), 29)
        self.assertEqual({i: ms for i, ms in enumerate(caps, 1) if ms < 150},
                         {4: 100, 5: 100, 6: 120, 9: 120})
