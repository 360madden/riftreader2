"""Synthetic grids and static census bounds only. No game or archived data."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
import math
from pathlib import Path
import unittest

from scripts import waypoint_local_course as course
from tests import test_waypoint_local_corridor as fixtures


class LocalCourseTests(unittest.TestCase):
    def setUp(self):
        self.grid = fixtures.LocalCorridorTests()
        self.grid.setUp()
        self.addCleanup(self.grid.doCleanups)
        self.origin = [.25, .06, 7.25]
        self.via = [.25, .06, 1.25]

    def search(self, **kwargs):
        return course.search(self.grid.floor, [self.grid.reference()], self.origin, 0.,
                             self.via, **kwargs)

    def stopped(self, report):
        self.assertTrue(report["STOP"] and report["simulationOnly"])
        for flag in ("inputSent", "executionEligible", "worldCollisionVerified",
                     "navigationQualified", "hostileClearanceVerified"):
            self.assertIs(report[flag], False)

    def test_turn_and_overlapping_reciprocal_envelopes(self):
        r = self.search(min_bend=15.)
        self.stopped(r)
        self.assertTrue(r["modelPassed"], r.get("reason"))
        self.assertGreater(r["oneWayXZ"], 10.)
        self.assertEqual(r["outAndBackXZ"], 2*r["oneWayXZ"])
        self.assertGreaterEqual(abs(r["bendDegrees"]), 15.)
        self.assertEqual(abs(r["initialTurnDegrees"]), 180.)
        self.assertGreater(r["commonJunctionRadius"], r["arrivalRadius"]+r["maxCrossTrack"])
        self.assertLess(math.dist(r["legs"][r["viaAfterLeg"]-1]["endXYZ"], self.via), 1e-7)
        self.assertGreater(r["minimumObstacleXZ"], .30)
        self.assertGreater(r["floorLowerBound"], 0)
        self.assertTrue(r["rejections"]["incomplete padded grid coverage"])
        previous = self.origin
        for leg in r["legs"]:
            self.assertEqual(leg["startXYZ"], previous)
            previous = leg["endXYZ"]
            self.assertGreater(abs(leg["bearing"]), 90.)
            self.assertAlmostEqual(abs(leg["bearing"] - leg["returnBearing"]), 180.)
            self.assertLessEqual(leg["distanceXZ"], 4.+1e-8)
            self.assertGreaterEqual(leg["stationsPerDirection"]-1, 2*leg["distanceXZ"])
            self.assertLessEqual(leg["maximumStationDiskResidual"], r["yError"])
            self.assertEqual(len(leg["envelopes"]), 2)
            for envelope in leg["envelopes"]:
                self.assertGreater(envelope["sweepGap"], 0)
                self.assertEqual(len(envelope["corners"]), 4)
                self.assertTrue(envelope["terrainFaces"])
                for obj in envelope["obstacleXZ"].values():
                    self.assertGreater(obj["gap"], .30)
        self.assertEqual(previous, r["terminalXYZ"])

    def test_grade_witness_matches_analytic_slope(self):
        slope = .05
        self.grid.grid(slope)
        for point in (self.origin, self.via):
            point[1] += slope*point[2] + .5*(math.hypot(1, slope)-1)
        r = self.search(max_bend=0)
        self.assertTrue(r["modelPassed"], r.get("reason"))
        self.assertEqual(r["bendDegrees"], 0.)
        self.assertAlmostEqual(r["minimumGrade"]["grade"], -slope)
        for leg in r["legs"]:
            for row in leg["gradeIntervals"]:
                self.assertAlmostEqual(row["grade"], slope*math.cos(math.radians(leg["bearing"])))

    def test_reject_every_extension_if_only_approach_fits(self):
        self.grid.doc.update(rangeAlong=[-1., 9.], lateral=2.)
        self.grid.doc["obstacleXZ"]["watch-cylinder"]["gap"] = .40
        r = self.search()
        self.stopped(r)
        self.assertFalse(r["modelPassed"])
        self.assertEqual(r["candidateExtensions"], 0)
        self.assertGreater(r["rejections"]["insufficient-obstacle-separation"], 0)
        self.assertNotIn("legs", r)

    def test_refuse_wrong_direction_untrusted_height_or_pin(self):
        ref = self.grid.reference()
        with self.assertRaisesRegex(ValueError, "behind"):
            course.search(self.grid.floor, [ref], self.origin, 90., self.via)
        for point in (self.origin, self.via):
            point[1] += .1
            with self.assertRaisesRegex(ValueError, "height"):
                self.search()
            point[1] -= .1
        Path(ref[0]).write_bytes(b"{}")
        with self.assertRaisesRegex(ValueError, "SHA256"):
            course.search(self.grid.floor, [ref], self.origin, 0., self.via)

    def test_reject_missing_off_axis_coverage_or_steep_grid(self):
        for kwargs in (dict(omit=(-2, 4)), dict(slope=.50)):
            self.grid.grid(**kwargs)
            if "slope" in kwargs:
                for point in (self.origin, self.via):
                    point[1] += .5*point[2] + .5*(math.hypot(1, .5)-1)
            r = self.search()
            self.stopped(r)
            self.assertFalse(r["modelPassed"])
            self.assertIn("approach", r["reason"])

    def test_cli_stops_if_padding_loses_margin_or_evidence_is_invalid(self):
        args = [str(self.grid.floor), "--heading", "0", "--origin", *map(str, self.origin),
                "--via", *map(str, self.via), "--reference"]
        # 7.25-1 centerline loss would pass, 7.25+1.75-1 does not.
        self.grid.doc["obstacleXZ"]["watch-cylinder"]["gap"] = 8.30
        args.extend(self.grid.reference())
        with redirect_stdout(StringIO()) as out, redirect_stderr(StringIO()):
            self.assertEqual(course.main(args), 1)
            self.assertEqual(course.main(args+["--min-bend", "46"]), 2)
        report = json.loads(out.getvalue())
        self.stopped(report)
        self.assertFalse(report["modelPassed"])
        self.assertIn("approach", report["reason"])
