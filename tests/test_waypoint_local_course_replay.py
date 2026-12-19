"""Offline controller tests on a synthetic tilted, padded grid."""
from contextlib import redirect_stdout
from io import StringIO
import json
import unittest
from unittest.mock import patch

from scripts import waypoint_local_course_replay as replay
from tests import test_waypoint_local_corridor as fixtures


class CourseReplayTests(unittest.TestCase):
    def setUp(self):
        self.grid = fixtures.LocalCorridorTests()
        self.addCleanup(self.grid.doCleanups)
        self.grid.setUp()
        self.grid.grid(slope=.055)
        self.enterContext(patch.object(replay.wp, "PhysicalAdapter", side_effect=AssertionError("live")))
        origin = replay.Position(.25, .074, .25)
        self.legs = []
        for bearing in (0., -15.):
            guard = replay.TerrainFeedback(self.grid.floor, [self.grid.reference()],
                                           origin, bearing, 2.4, lateral=1., padding=1.75)
            end = guard.goal(2.4)
            self.legs.append((origin, end, guard))
            origin = end

    def test_two_staged_reversals_and_bend_with_continuous_pose(self):
        clock = replay.wp.time
        result = replay.trial(self.legs, 178., replay.Stress("nominal"))
        self.assertIs(replay.wp.time, clock)
        self.assertIsNone(result["stopReason"])
        self.assertEqual(len(result["legs"]), 4)
        self.assertEqual([len(row) for row in result["reversals"]], [2, 2])
        self.assertTrue(all(1 <= step["pulses"] <= 5 for row in result["reversals"] for step in row))
        self.assertGreater(result["legs"][1]["turnPulses"], 0)
        self.assertGreater(result["legs"][3]["turnPulses"], 0)
        self.assertLessEqual(result["maxima"]["arrivalXZ"], .30)
        self.assertLessEqual(result["maxima"]["heldEndpointXZ"], .29)
        self.assertLess(result["maxima"]["actualTravel"], result["maxima"]["predictedTravel"])
        self.assertEqual(result["legs"][-1]["endpointXYZ"], result["finalXYZ"])

    def test_full_independent_y_is_not_the_remaining_budget_on_a_slope(self):
        result = replay.trial(self.legs, 178., replay.CHALLENGES[-1])
        self.assertIn("terrain height unresolved", result["stopReason"])
        self.assertEqual(result["completed"], 0)
        self.assertEqual(result["keys"], "")

    def test_alternating_pose_and_measured_turn_profiles(self):
        result = replay.trial(self.legs, 178.,
                              replay.Stress("slow", replay.LOW_DELAY, 1, z_axis=True, cycle_d=True))
        self.assertIsNone(result["stopReason"])
        self.assertGreater(result["maxima"]["peakDrift"], .02)
        self.assertLessEqual(result["maxima"]["heightBound"], .020327)
        self.assertGreater(result["maxima"]["observedStepY"], .02)

    def test_no_translation_if_fresh_pose_is_too_far(self):
        start, _, guard = self.legs[0]
        goal = replay.Position(start.x, start.y, start.z+3.26)
        result = replay.trial([(start, goal, guard)], 178., replay.Stress("nominal"))
        self.assertEqual(result["stopReason"], "local distance limit")
        self.assertEqual(result["stoppedLeg"], 1)
        self.assertNotIn("w", result["keys"])

    def test_reject_unconnected_or_empty_paths_and_unpinned_inputs(self):
        for bad in ([], self.legs[::-1]):
            with self.assertRaisesRegex(ValueError, "broken course"):
                replay.trial(bad, 178., replay.Stress("nominal"))
        for n in (True, 2, 6, 4.0):
            with self.assertRaisesRegex(ValueError, "segment count"):
                replay.prepare(self.grid.root, "straight", n)
        folder = self.grid.root/"long-corridor"
        folder.mkdir()
        (folder/"course-turn-01.json").write_text("{}", encoding="ascii")
        with self.assertRaisesRegex(ValueError, "changed"):
            replay.prepare(self.grid.root, "turn", 4)

    def test_overspeed_is_terminal_and_actual_stop_is_retained(self):
        result = replay.trial(self.legs, 178., replay.Stress("fast", (12., 0., 0.)))
        self.assertEqual(result["stopReason"], "sampled path exceeds modeled travel")
        self.assertEqual(result["completed"], 0)
        self.assertEqual(result["keys"].count("w"), 1)
        self.assertNotEqual(result["finalXYZ"], replay.astuple(self.legs[0][0]))

    def test_report_does_not_upgrade_a_partial_replay(self):
        data = dict(suppliedHeading=178., origin=[.25, .074, .25], oneWayXZ=4.8, bendDegrees=-15.,
                    minimumGrade=dict(grade=0), maximumGrade=dict(grade=.055))
        with patch.object(replay, "prepare", return_value=(data, self.legs)), \
                patch.object(replay, "CASES", replay.CASES[:1]), \
                patch.object(replay, "CHALLENGES", replay.CHALLENGES[-1:]), \
                redirect_stdout(StringIO()) as stream:
            self.assertEqual(replay.main(["offline", "turn"]), 1)
        result = json.loads(stream.getvalue())
        self.assertEqual(result["completed"], 1)
        self.assertEqual(result["measuredResponseCompleted"], result["measuredResponseTrials"])
        self.assertEqual(result["independentChallenges"], ["full-independent-y"])
        self.assertTrue(result["STOP"] and result["simulationOnly"])
        self.assertFalse(result["executionEligible"] or result["navigationQualified"]
                         or result["hostileClearanceVerified"] or result["inputSent"])
