"""Offline junctions from the western bypass to either end of the Watch corridor."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import unittest

from scripts.waypoint_corridor import assemble, join_approach, main, substitute

FIXTURES = Path(__file__).parent / "fixtures"
ROUTE = FIXTURES / "watch_bridge_plaza.json"
EAST = FIXTURES / "watch_east_detour.json"
WEST = FIXTURES / "watch_west_approach.json"


class ApproachTests(unittest.TestCase):
    def setUp(self):
        self.route = substitute(json.loads(ROUTE.read_bytes()), json.loads(EAST.read_bytes()))
        self.west = json.loads(WEST.read_bytes())
        self.points = assemble(self.route)["pointsXYZ"]
        self.prefix = assemble(self.west)["pointsXYZ"]

    def test_junction_preserves_repeated_points_and_directions(self):
        self.assertEqual(self.points[92], self.points[93])
        self.assertEqual(len(self.prefix), 122)
        self.assertEqual(self.prefix[0], [7126.477, 870.6081, 3088.1912])
        self.assertIn([7158, 3052], [p[::2] for p in self.prefix])
        for reverse, tail, count in ((False, self.points[93:], 280),
                                     (True, self.points[:92][::-1], 214)):
            result = join_approach(self.route, self.west, 92, toward_start=reverse)
            self.assertEqual(result["pointsXYZ"], self.prefix + tail)
            self.assertEqual(result["pointCount"], count)
            self.assertEqual(result["junction"]["tripIndex"], 121)
            self.assertEqual(result["sections"][1]["name"], "approach-tail")
            self.assertEqual(result["sections"][-1]["last"], count-1)
            self.assertTrue(result["STOP"])
            for key in ("executionEligible", "navigationQualified", "worldCollisionVerified",
                        "continuousRecording", "inputSent"):
                self.assertFalse(result[key])
        self.assertEqual(assemble(self.route)["pointsXYZ"], self.points)

    def test_boundary_uses_only_the_onward_section(self):
        segment = self.west["segments"][0]
        segment["pointsXYZ"][-1] = self.points[107]
        for reverse, name in ((False, "deck"), (True, "approach-tail")):
            result = join_approach(self.route, self.west, 107, toward_start=reverse)
            self.assertEqual(result["sections"][1]["name"], name)

    def test_no_snap_wrong_floor_or_excess_join(self):
        for bad in (False, -1, 251, 92.0):
            with self.assertRaisesRegex(ValueError, "index"):
                join_approach(self.route, self.west, bad)
        segment = self.west["segments"][0]
        for axis in range(3):
            segment["pointsXYZ"][-1] = self.points[92].copy()
            segment["pointsXYZ"][-1][axis] += 1e-7
            with self.assertRaisesRegex(ValueError, "exact XYZ"):
                join_approach(self.route, self.west, 92)
        segment["pointsXYZ"][-1] = self.points[-1]
        with self.assertRaisesRegex(ValueError, "no onward"):
            join_approach(self.route, self.west, 250)
        segment["pointsXYZ"] = [self.points[91]] * 400 + [self.points[92]]
        with self.assertRaisesRegex(ValueError, "waypoint count"):
            join_approach(self.route, self.west, 92)

    def test_one_controller_crosses_the_join_in_both_directions(self):
        # The portable simulator interpolates guide Y. Only the separate
        # local terrain replay tests actual modeled support and clearance.
        from tests.test_waypoint_corridor import app, joint_replay

        bounds = app.ArrivalBounds.independent_reads(horizontal_error=.010, height_error=.020327)
        for toward_start in (False, True):
            trip = join_approach(self.route, self.west, 92, toward_start=toward_start)
            points = trip["pointsXYZ"]
            for index in (0, 4):
                with self.subTest(toward_start=toward_start, reverse=index == 4):
                    legs, calls, trace = joint_replay(points, "combined", index, bounds)
                    self.assertEqual(len(legs), len(points))
                    self.assertEqual(len(trace), 1 + sum(a.key == "w" for a, _ in calls))
                    self.assertFalse(any(focus for _, focus in calls[1:]))
                    for leg in legs:
                        self.assertEqual(leg["status"], "arrived")
                        self.assertLessEqual(leg["distance"] + bounds.horizontal_error, .30)
                        dy = abs(leg["position"]["y"] - leg["goal"]["y"])
                        self.assertLessEqual(dy + bounds.height_error, .50)

    def test_cli_joins_after_substitution_and_requires_explicit_index(self):
        argv = [str(ROUTE), "--detour", str(EAST), "--approach", str(WEST)]
        with redirect_stderr(io.StringIO()):
            self.assertEqual(main(argv), 2)
            self.assertEqual(main(argv + ["--join-at", "92", "--select-strict"]), 2)
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(main(argv + ["--join-at", "92"]), 0)
        trip = json.loads(out.getvalue())
        self.assertEqual(trip["pointsXYZ"], self.prefix + self.points[93:])
        for key in ("corridorSha256", "approachSha256", "detourSha256"):
            self.assertEqual(len(trip[key]), 64)
