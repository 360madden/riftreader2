"""Automatic choice of one bounded action under the same reviewed owner."""
from dataclasses import asdict
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from scripts import guarded_terrain_waypoint as guard, replay_guarded_terrain_course as replay
from scripts.movement_controller import Position
from scripts.waypoint_heading import approach_plan, heading_error

RATES = dict(a=.16334675838325802, d=-.18207883704437264)
ZERO = Position(0., 10., 0.)


def goal(angle):
    return Position(2*math.sin(math.radians(angle)), 10., 2*math.cos(math.radians(angle)))


class ApproachTests(unittest.TestCase):
    def test_turn_only_for_bends_and_a_single_bounded_step_for_a_reversal(self):
        for current, target in ((96.18, 150.124), (150.124, 180), (180, 90), (-28., -170.), (0., 180.)):
            plan = approach_plan(ZERO, current, goal(target), RATES)
            self.assertEqual(plan["action"], "face")
            delta = heading_error(plan["heading"], current)
            self.assertLessEqual(abs(delta), 90.0000001)
            self.assertAlmostEqual(heading_error(target, current), delta+heading_error(target, plan["heading"]))
            self.assertEqual(plan["station"], asdict(goal(target)))
            self.assertAlmostEqual(plan["aimDegrees"], target)

    def test_small_turn_wrap_and_fresh_lateral_correction(self):
        for current, angle in [(-179., 178.), (8., 23.), (100., 100.), (-15., -28.)]:
            plan = approach_plan(ZERO, current, goal(angle), RATES)
            self.assertEqual(plan["action"], "walk")
            self.assertAlmostEqual(plan["heading"], angle)
        near = approach_plan(Position(.2, 10., 0.), 0., goal(0), RATES)
        self.assertAlmostEqual(near["heading"], -5.7105931, places=6)
        self.assertEqual(near["action"], "walk")
        self.assertEqual(approach_plan(ZERO, 0., goal(15), dict(a=.08, d=-.2))["action"], "face")

    def test_bad_measurements_calibration_or_distance_before_turn(self):
        for p in (ZERO, Position(.3, 10., 0.), Position(3.251, 10., 0.), Position(2., 11.51, 0.),
                  Position(2., math.nan, 0.), Position(True, 10., 0.)):
            with self.assertRaises(ValueError):
                approach_plan(ZERO, -90., p, RATES)
        for heading in (True, math.inf, -181.):
            with self.assertRaises(ValueError):
                approach_plan(ZERO, heading, goal(45), RATES)
        for rates in (dict(a=-.16, d=-.16), dict(a=.17, d=.23), {}, dict(a=True, d=-.16)):
            with self.assertRaises(ValueError):
                approach_plan(ZERO, 0., goal(45), rates)

    def test_replay_rejects_an_altered_turn_or_station_request(self):
        terrain = Mock(length=2.)
        terrain.goal.return_value = goal(90)
        pose = guard.wp.Snapshot(ZERO, 0., 1., "mock")
        plan = approach_plan(ZERO, 0., goal(90), RATES)
        start = dict(approach=plan, heading=plan["heading"], goal=None, laneTurnDamping=False)
        replay._approach(start, pose, terrain, RATES)
        for changed in (dict(heading=89.), dict(goal=asdict(goal(90))),
                        dict(approach=dict(plan, action="walk")), dict(approach=None)):
            with self.assertRaises(ValueError):
                replay._approach(dict(start, **changed), pose, terrain, RATES)
        terrain.goal.return_value = goal(80)
        with self.assertRaises(ValueError):
            replay._approach(start, pose, terrain, RATES)

    def test_dry_stage_selects_from_live_pose_and_never_dispatches(self):
        for heading, action in ((0., "face"), (91., "walk")):
            root = Path(self.enterContext(TemporaryDirectory()))
            adapter = Mock(binding={}, selection={})
            adapter.turn_rates.return_value = RATES
            window = SimpleNamespace(root=root, defend=False, review={"imageSha256":"digest"},
                                     key=10, last=SimpleNamespace(frame={}))
            terrain = Mock(origin=ZERO, length=2., model={"bearing":90.})
            terrain.goal.return_value = goal(90)
            pose = guard.wp.Snapshot(ZERO, heading, 1., "mock")
            with patch.object(guard, "MotionGate") as gate, patch.object(guard, "_verify_player"), \
                    patch.object(guard.wp, "read_stationary", return_value=pose), \
                    patch.object(guard.wp, "align_heading", side_effect=AssertionError), \
                    patch.object(guard.wp, "run_leg", side_effect=AssertionError):
                gate.return_value.observe_during.return_value = {"zoneIdCandidate":"sample"}
                result = guard.run_stage(adapter, window, terrain, "sample", approach=True, damp_lane=True)
            self.assertFalse(result["inputSent"])
            self.assertEqual(result["approach"]["action"], action)
            start = json.loads((root/"start.json").read_bytes())
            self.assertEqual(start["approach"], result["approach"])
            self.assertEqual(start["laneTurnDamping"], action == "walk")
            replay._approach(start, pose, terrain, RATES)
            adapter.pulse.assert_not_called()
            gate.return_value.idle.assert_called_once()
