"""No client, live input, elapsed game time or bridge permission."""
from contextlib import redirect_stdout
from io import StringIO
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scripts import waypoint_bridge_course as course
from scripts.movement_controller import Position
from scripts.waypoint_grade_pulse import grade_pulse_limit, slope_pulse_limit


ROOT = Path(__file__).resolve().parents[1]/"artifacts/patch-recovery/patch-20261219-01"


class GeometryTests(unittest.TestCase):
    def test_possible_shell_contact_never_erases_raw_overlap(self):
        for radius in (.25, .5):
            bounds = course.contact_bounds(.146, radius)
            self.assertGreater(bounds["coreGap"], .03)
            self.assertLess(bounds["stressedShellBound"], 0)
            self.assertGreater(bounds["nominalShellBound"], 0)
            self.assertGreater(bounds["outsideConeSlack"], 0)
            self.assertLess(bounds["sufficientFootHeight"], course.OFFSET)
        for slope, radius in ((-.01, .25), (.30, .25), (math.nan, .5),
                              (True, .25), (.1, .1), (1., .25)):
            with self.subTest(slope=slope), self.assertRaises(ValueError):
                course.contact_bounds(slope, radius)

    def test_lane_checks_height_edge_and_pulse_scope(self):
        start = Position(0., 10., 0.)
        lane = course._Lane(start, Position(2., 10., 0.), lambda x, z: 10., .146)
        self.assertEqual(lane.forward_limit, 125)
        self.assertEqual(lane.goal(2.), Position(2., 10., 0.))
        self.assertTrue(lane.model["STOP"])
        self.assertFalse(lane.model["executionEligible"])
        self.assertLess(lane.check(Position(0., 10.01, .98))["heightBound"], .020327)
        with self.assertRaisesRegex(ValueError, "height"):
            lane.check(Position(0., 10.02, 0.))
        with self.assertRaisesRegex(ValueError, "outside"):
            lane.check(Position(0., 10., .99))
        with self.assertRaises(ValueError):
            grade_pulse_limit(lane.model)
        for slope in (False, math.inf, -1., "0"):
            with self.assertRaises(ValueError):
                slope_pulse_limit(slope)

    def test_bounds_check_height_over_entire_width(self):
        line = [(0., 0., 0.), (4., 0., 0.)]
        patch = [(x, z) for x in (0., 4.) for z in (-course.WIDTH, course.WIDTH)]
        anchor = [(2., 16., 0.)]*2
        far = [[(2., 0., 10.), (2., 3., 10.), (3., 0., 10.)]]

        def check(box, triangles):
            return course._obstacles(line, patch, .0, [("anchor", 1, box, 0.)], {}, triangles, {})

        self.assertGreater(check(anchor, far)["minimumBoxGap"], 10.)
        with self.assertRaisesRegex(ValueError, "anchor"):
            check([(2., 2., .95)]*2, far)
        # Low overhang beside the centerline only touches the taller envelope.
        ceiling = [(1., 2.5, .9), (2., 2.5, .9), (1., 2.5, 2.)]
        with self.assertRaisesRegex(ValueError, "non-support"):
            check(anchor, far+[ceiling])

    def test_missing_inputs_never_return_a_course(self):
        with TemporaryDirectory() as root, redirect_stdout(StringIO()) as out:
            self.assertEqual(course.main([root]), 2)
        result = json.loads(out.getvalue())
        self.assertEqual(result["status"], "blocked")
        self.assertTrue(result["STOP"])
        self.assertFalse(result["inputSent"] or result["executionEligible"])
        self.assertNotIn("results", result)


@unittest.skipUnless((ROOT/course.player.OWNER/"report.json").is_file(), "LEGION archive unavailable")
class RetainedTests(unittest.TestCase):
    def test_both_ramps_and_all_stations_replay_under_original_limits(self):
        legs, strips = course.prepare(ROOT)
        self.assertEqual(len(legs), 48)
        self.assertEqual(legs[0][0], Position(*course.TIP))
        self.assertEqual((legs[-1][1].x, legs[-1][1].z), course.EXIT)
        # A flat point just before the first ramp already admits a -.014348
        # witness. Interpolating the next face's slope lift hides this.
        self.assertLessEqual(strips[0]["stressedCenterlineShellGap"], -.014348)
        for strip in strips:
            self.assertEqual(strip["maximumForwardMs"], 125)
            self.assertFalse(strip["stressedCenterlineShellClear"])
            self.assertLess(strip["stressedCenterlineShellGap"], 0.)
            self.assertGreater(strip["obstacles"]["minimumBoxGap"], .30)
            self.assertGreater(strip["obstacles"]["triangleGap"], 1.4)
            self.assertLess(strip["maxDiskHeightChange"], .007)
            self.assertTrue(strip["grade"]["hidden"])
        for p, q, lane in legs:
            self.assertLess(lane.check(p)["heightBound"], .020327)
            self.assertLess(lane.check(q)["heightBound"], .020327)
        result = course.replay.approach_trial(legs, 90., course.replay.CASES[0])
        self.assertEqual(result["completed"], 48)
        self.assertLessEqual(result["maximumPulses"], 5)
        self.assertLess(result["maxima"]["observedStepY"], .15)
        self.assertFalse(result["navigationQualified"] or result["inputSent"])
        blocked = course.replay.approach_trial(legs, 90., course.replay.CHALLENGES[-1])
        self.assertEqual(blocked["completed"], 0)
        self.assertIn("height", blocked["stopReason"])
