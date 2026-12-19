"""Synthetic control and refusal paths for an offline-only slope comparison."""
from contextlib import redirect_stdout
from io import StringIO
import json
import math
import unittest
from unittest.mock import patch

from scripts import waypoint_bridge_course as course
from scripts import waypoint_player_terrain_trial as trial
from scripts.movement_controller import Position
from scripts.physical_position_terrain import _plane_disk_bound
from scripts.waypoint_terrain_feedback import TerrainFeedback
from tests import test_waypoint_local_corridor as fixtures


class PlayerTerrainTests(unittest.TestCase):
    def setUp(self):
        grid = fixtures.LocalCorridorTests()
        self.addCleanup(grid.doCleanups)
        grid.setUp()
        grid.grid(slope=.05)
        self.planner = TerrainFeedback(grid.floor, [grid.reference()], Position(.25, .073, .25), 0., 2.)
        self.planner.forward_limit = 125
        self.planner.split_long_turns = True

    def test_only_observation_lift_changes_at_a_shared_edge(self):
        guard = trial.PlayerTerrainTrial(self.planner)
        offset = math.hypot(1., .05)-1
        for z in (.5, 1.75, 2.):
            xyz = Position(.25, .05*z+.060+.25*offset, z)
            row = guard.check(xyz)
            self.assertAlmostEqual(row["predictedY"], xyz.y)
            self.assertAlmostEqual(row["heightBound"], .01*.05)
            self.assertAlmostEqual(self.planner.check(xyz)["heightBound"], .01*.05+.25*offset)
            self.assertEqual(guard.goal(z-.25), self.planner.goal(z-.25))
        self.assertEqual(guard.forward_limit, 125)
        self.assertTrue(guard.split_long_turns)
        self.assertIs(guard.model, self.planner.model)
        self.assertIs(guard.faces, self.planner.faces)

    def test_full_uncertainty_disk_and_original_stop_limits(self):
        guard = trial.PlayerTerrainTrial(self.planner)
        nominal = .025+.06+.25*(math.hypot(1., .05)-1)
        guard.check(Position(.25, nominal+.0198, .5))
        with self.assertRaisesRegex(ValueError, "height unresolved"):
            guard.check(Position(.25, nominal+.0199, .5))
        with self.assertRaisesRegex(ValueError, "position disk"):
            guard.check(Position(.85, nominal, .5))
        with patch.object(trial, "_disk_support", return_value=()), self.assertRaisesRegex(ValueError, "terrain"):
            guard.check(Position(.25, nominal, .5))
        for radius in (.24, .26, True, float("inf")):
            with self.assertRaisesRegex(ValueError, "radius"):
                _plane_disk_bound((.25, nominal, .5), self.planner.faces[0], lift_radius=radius)

    def test_bridge_guards_and_source_legs_are_untouched(self):
        leg = self.planner.origin, self.planner.goal(2.), self.planner
        tail = [(None, None, object()) for _ in range(48)]
        for count in (32, 36):
            original = [leg]*count+tail
            comparison = trial.terrain_trial(original)
            self.assertEqual(comparison[-48:], tail)
            self.assertTrue(all(g is self.planner for _, _, g in original[:count]))
            self.assertTrue(all(type(g) is trial.PlayerTerrainTrial for _, _, g in comparison[:count]))
            with self.assertRaisesRegex(ValueError, "complete"):
                trial.terrain_trial(original[:-1])
            with self.assertRaisesRegex(ValueError, "original terrain"):
                trial.terrain_trial(comparison)

    def test_alternative_cannot_replace_primary_veto(self):
        with patch.object(course, "prepare", side_effect=AssertionError), redirect_stdout(StringIO()) as out:
            self.assertEqual(course.main([".", "--compare-player-height"]), 2)
        self.assertTrue(json.loads(out.getvalue())["STOP"])
        report = dict(stoppedCases=1, stressStoppedCases=0, playerTerrainTrial=dict(stoppedCases=0))
        with patch.object(course, "review", return_value=report), redirect_stdout(StringIO()):
            self.assertEqual(course.main([".", "--from-west", "--detour", "--compare-player-height"]), 1)

    def test_comparison_reports_both_ordinary_and_stress_stops(self):
        rows = [{"finished": True}, {"finished": False}]
        with patch.object(trial, "terrain_trial", return_value=["compared"]), \
                patch.object(course, "_results", side_effect=[rows, rows[1:]]), \
                patch.object(course, "_west_responses", return_value={"stoppedCases": 2}) as run:
            result = course._compare_player([], 90, [], [], None, ".", {"example": 1})
        self.assertEqual((result["completeCases"], result["stoppedCases"], result["stressStoppedCases"]), (1, 1, 1))
        self.assertEqual(result["westResponses"]["stoppedCases"], 2)
        run.assert_called_once_with(".", ["compared"], 90, None, groups={"example": 1})
        self.assertEqual((result["liftRadius"], result["footOffset"], result["heightLimit"]), (.25, .060, .020327))
        self.assertTrue(result["STOP"] and result["simulationOnly"])
        self.assertFalse(result["executionEligible"] or result["contactResponseVerified"])
