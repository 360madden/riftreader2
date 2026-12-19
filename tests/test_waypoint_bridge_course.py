"""No client, live input, elapsed game time or bridge permission."""
from contextlib import redirect_stdout
from io import StringIO
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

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

    def test_west_requires_exact_settled_bytes_pass_and_station(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            report = root/"navigation-live-02/stage-leg22/settled.json"
            report.parent.mkdir(parents=True)
            report.write_text('{"status":"pass"}')
            with self.assertRaisesRegex(ValueError, "sha-mismatch"):
                course._west(root)
        sample = dict(position=dict(x=11., y=0., z=2.), bearing=90.)
        for status, message in (("blocked", "unverified"), ("pass", "wrong western")):
            stop = dict(status=status, samples=[sample, sample])
            rows = [dict(origin=[10.+i, 0., 2.]) for i in range(32)]
            with patch.object(course, "load", return_value=(stop, course.WEST_STOP)), \
                    patch.object(course.checkpoints, "checkpoints", return_value=rows), \
                    self.assertRaisesRegex(ValueError, message):
                course._west(ROOT)

    def test_only_nonzero_phases_are_scaled_and_stress_stops_are_separate(self):
        tip = Position(*course.TIP)
        leg = (tip, tip, None)
        held = course.replay.CASES[0]

        def trial(legs, heading, case):
            self.assertEqual((len(legs), heading), (80, 179.))
            halted = abs(case.phase) == 1 or case in course.replay.CHALLENGES
            # A stop flag takes precedence even if a result counted the last leg.
            return dict(name=case.name, completed=80, turns=[], maximumPulses=1,
                        stopReason="height" if halted else None,
                        stoppedLeg=80 if halted else None, stoppedStage="leg" if halted else None,
                        maxima={}, turnPulses=0)

        with patch.object(course, "prepare", return_value=([leg]*48, [])), \
                patch.object(course, "_west", return_value=([leg]*32, 179., {})), \
                patch.object(course.replay, "approach_trial", side_effect=trial) as run, \
                redirect_stdout(StringIO()) as out:
            self.assertEqual(course.main([".", "--from-west"]), 1)
        r = json.loads(out.getvalue())
        self.assertEqual((r["completeCases"], r["stoppedCases"]), (12, 0))
        self.assertEqual((r["stressCompleteCases"], r["stressStoppedCases"]), (0, 10))
        self.assertEqual([row["phase"] for row in r["results"]], [s.phase*.45 for s in course.replay.CASES])
        original = [c for c in course.replay.CASES if c.phase]+list(course.replay.CHALLENGES)
        self.assertEqual([t.args[2] for t in run.call_args_list if t.args[2] in original], original)
        self.assertEqual(run.call_count, 22)
        self.assertEqual(r["results"][0]["name"], held.name)
        for row in r["stressResults"]:
            self.assertFalse(row["finished"])
            self.assertEqual((row["stoppedLeg"], row["stoppedStage"], row["stopReason"]), (80, "leg", "height"))

    def test_default_cli_remains_the_48_leg_bridge_only_trial(self):
        trial = dict(name="sample", completed=48, turns=[], maximumPulses=3, stopReason=None,
                     stoppedLeg=None, stoppedStage=None, maxima={}, turnPulses=1)
        with patch.object(course, "prepare", return_value=([None]*48, [])), \
                patch.object(course, "_west") as west, \
                patch.object(course.replay, "approach_trial", return_value=trial) as run, \
                redirect_stdout(StringIO()) as out:
            self.assertEqual(course.main(["."]), 0)
        west.assert_not_called()
        self.assertEqual([t.args[1:] for t in run.call_args_list],
                         [(90., c) for c in course.replay.CASES+course.replay.CHALLENGES])
        result = json.loads(out.getvalue())
        self.assertFalse(result["fromWest"])
        self.assertNotIn("stressResults", result)


@unittest.skipUnless((ROOT/course.player.OWNER/"report.json").is_file(), "LEGION archive unavailable")
class RetainedTests(unittest.TestCase):
    @unittest.skipUnless((ROOT/"navigation-live-02/stage-leg22/settled.json").is_file(),
                         "LEGION stopped approach sample unavailable")
    def test_recorded_west_start_to_far_flat_preserves_full_stress_stops(self):
        report = course.review(ROOT, from_west=True)
        self.assertEqual((report["start"]["approachStages"], report["stages"]), (32, 80))
        self.assertAlmostEqual(report["distanceXZ"], 207.350388142832)
        self.assertEqual(report["start"]["settledSha256"], course.WEST_STOP)
        self.assertEqual(report["start"]["bearing"], 179.9383830429258)
        self.assertAlmostEqual(report["start"]["simulatedStartY"], 871.7767675233903)
        self.assertNotEqual(report["start"]["recordedXYZ"]["y"], report["start"]["simulatedStartY"])
        self.assertFalse(report["start"]["automaticResume"])
        self.assertTrue(report["STOP"] and report["simulationOnly"])
        self.assertFalse(report["executionEligible"] or report["navigationQualified"] or report["inputSent"])
        self.assertEqual(report["liveStopXYZ"], course.TIP)
        self.assertEqual((report["completeCases"], report["stressStoppedCases"]), (12, 10))
        for r in report["results"]:
            self.assertTrue(r["finished"])
            self.assertEqual(r["completed"], 80)
            self.assertIsNone(r["stopReason"])
            self.assertIn(len(r["turns"]), (6, 7))
            self.assertLessEqual(r["maximumPulses"], 5)
            self.assertLess(r["maxima"]["observedStepY"], .15)
        stress = report["stressResults"]
        self.assertFalse(any(r["finished"] for r in stress))
        self.assertEqual([(r["stoppedLeg"], r["stopReason"]) for r in stress[:7]],
                         [(2, "turn displacement")]*7)
        self.assertEqual([r["stoppedLeg"] for r in stress[7:]], [4, 2, 1])
        self.assertIn("overshoot", stress[7]["stopReason"])
        self.assertIn("overshoot", stress[8]["stopReason"])
        self.assertIn("terrain height unresolved", stress[9]["stopReason"])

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
