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
from tests.test_waypoint_grade_pulse import fixture

RATES = dict(a=.16334675838325802, d=-.18207883704437264)
ZERO = Position(0., 10., 0.)


def goal(angle):
    return Position(2*math.sin(math.radians(angle)), 10., 2*math.cos(math.radians(angle)))


class ReacquiredHeadingTests(unittest.TestCase):
    """Two nearby starting observations can straddle the bearing wrap."""

    def steering(self, current, actions, *, reviewed=-179.194331, refreshed=179.194331,
                 reacquire=True, trim=True, final=None):
        def position(angle):
            return Position(-.32*math.sin(math.radians(angle)), 10., -.32*math.cos(math.radians(angle)))

        start = dict(watchCheckpoint={}, approach={"maximumForwardMs": 125},
                     heading=reviewed, goal=asdict(ZERO), laneTurnDamping=True,
                     entryHeadingTrim=trim, terrain={"bearing": 180.})
        if reacquire:
            start["watchReacquire"] = True
        anchor, fresh = position(reviewed), position(refreshed)
        poses = [guard.wp.Snapshot(anchor, current, i, "mock") for i in (1., 2.)]
        poses.append(guard.wp.Snapshot(fresh, current, 3., "mock"))
        dispatches = []
        for i, (key, duration, bearing) in enumerate(actions, 4):
            dispatches.append(dict(keys=[key], holdMilliseconds=duration))
            poses.append(guard.wp.Snapshot(fresh, bearing, i, "mock"))
        if final is None:
            final = poses[-1].bearing
        for _ in range(3):
            poses.append(guard.wp.Snapshot(ZERO, final, len(poses)+1., "mock"))
        return replay._steering(start, poses, dispatches, RATES)

    def test_wrapped_reviewed_target_corrects_both_directions_once(self):
        for sign, key in ((1, "a"), (-1, "d")):
            current = sign*176.536185
            pair = dict(reviewed=-sign*179.194331, refreshed=sign*179.194331)
            forward = ("w", 50, sign*179.9)
            with self.subTest(key=key):
                turn, = self.steering(current, [(key, 20, sign*179.9), forward], **pair)
                self.assertEqual(turn["targetDegrees"], pair["reviewed"])
                self.assertEqual(turn["requestedHoldMs"], 20)
                self.assertAlmostEqual(turn["errorDegrees"], sign*4.269484)
                with self.assertRaisesRegex(ValueError, "missed entry trim"):
                    self.steering(current, [forward], **pair)
                with self.assertRaisesRegex(ValueError, "request mismatch"):
                    self.steering(current, [(key, 21, sign*179.9), forward], **pair)
                for option in (dict(reacquire=False), dict(trim=False)):
                    with self.assertRaisesRegex(ValueError, "unexpected steering"):
                        self.steering(current, [(key, 20, sign*179.9), forward], **pair, **option)

    def test_reviewed_target_persists_through_damping_and_second_correction(self):
        pair = dict(reviewed=-177., refreshed=179.)
        steps = [("a", 29, 178.4), ("a", 22, -178.), ("w", 50, -178.)]
        turns = self.steering(176., steps, **pair)
        self.assertEqual([t["targetDegrees"] for t in turns], [-177., -177.])
        self.assertEqual([t["shortenedMs"] for t in turns], [8, 0])
        for bad in ([("a", 37, 178.4), *steps[1:]], [steps[0], steps[-1]],
                    [("a", 29, 176.4), *steps[1:]]):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.steering(176., bad, **pair)

    def test_both_headings_before_every_w_and_refreshed_feedback_afterwards(self):
        turn, walk = ("a", 20, 179.9), ("w", 50, 179.9)
        for bad in ([("a", 20, -176.), walk], [turn, ("w", 50, -176.)],
                    [turn, ("w", 50, 176.536185), walk]):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "forward heading"):
                self.steering(176.536185, bad, final=179.9)
        with self.assertRaisesRegex(ValueError, "result heading"):
            self.steering(176.536185, [turn, walk], final=-176.)
        with self.assertRaises(ValueError):
            self.steering(176.536185, [walk], reviewed=-176.)

    def test_fresh_target_keeps_trim_and_rejects_nonresponsive_or_wrong_turns(self):
        # Both initial errors fit the walk limit. Only the refreshed aim calls for trim.
        pair = dict(reviewed=179., refreshed=-179.1)
        walk = ("w", 50, -179.9)
        turn, = self.steering(177.3, [("a", 20, -179.9), walk], **pair)
        self.assertAlmostEqual(turn["targetDegrees"], -179.1)
        # Both end within four degrees, despite a tiny or backwards response.
        for observed in (177.4, 177.):
            with self.subTest(observed=observed), self.assertRaisesRegex(ValueError, "turn response"):
                self.steering(177.3, [("a", 20, observed), walk], **pair)


class ApproachTests(unittest.TestCase):
    def test_detour_separates_long_turns_before_spending_the_walking_budget(self):
        for key, sign in (("a", 1), ("d", -1)):
            for duration, expected in ((99, "walk"), (100, "face"), (125, "face")):
                angle = -sign*(1+duration*abs(RATES[key]))
                with self.subTest(key=key, duration=duration):
                    default = approach_plan(ZERO, angle, goal(0), RATES, forward_limit=125)
                    self.assertEqual(default["action"], "walk")
                    self.assertNotIn("separateTurnMs", default)
                    plan = approach_plan(ZERO, angle, goal(0), RATES, forward_limit=125,
                                         split_long_turns=True)
                    self.assertEqual(plan["action"], expected)
                    self.assertEqual(plan["separateTurnMs"], 100)
                    self.assertEqual(plan["maximumForwardMs"], 125)
        with self.assertRaisesRegex(ValueError, "turn separation"):
            approach_plan(ZERO, 0., goal(0), RATES, split_long_turns=1)

    def test_approach_replay_binds_turn_separation_to_detour_choice(self):
        terrain = Mock(length=2., model=fixture(10.06827))
        terrain.goal.return_value = goal(0)
        pose = guard.wp.Snapshot(ZERO, 22., 1., "mock")
        start = dict(approach=approach_plan(ZERO, 22., goal(0), RATES, forward_limit=100,
                                            split_long_turns=True),
                     watchCheckpoint={"seamDetour": True}, heading=0., goal=None, laneTurnDamping=False)
        replay._approach(start, pose, terrain, RATES)
        start["approach"].pop("separateTurnMs")
        with self.assertRaisesRegex(ValueError, "changed approach"):
            replay._approach(start, pose, terrain, RATES)

    def test_first_lane_correction_is_required_only_on_trimmed_walks(self):
        start = dict(watchCheckpoint={}, approach={"maximumForwardMs": 125},
                     heading=0., goal=asdict(goal(0)), laneTurnDamping=True,
                     entryHeadingTrim=True, terrain={"bearing": 0.})
        before = guard.wp.Snapshot(ZERO, -3.92, 1., "mock")
        after = guard.wp.Snapshot(ZERO, 1.5, 2., "mock")
        skip = [dict(keys=["w"], holdMilliseconds=125)]
        with self.assertRaisesRegex(ValueError, "missed entry trim"):
            replay._steering(start, [before]*7, skip, RATES)
        actions = [dict(keys=["a"], holdMilliseconds=20), *skip]
        poses = [before]*3+[after]*5
        result = replay._steering(start, poses, actions, RATES)
        self.assertEqual(result[0]["requestedHoldMs"], 20)
        with self.assertRaisesRegex(ValueError, "unexpected steering"):
            replay._steering(dict(start, entryHeadingTrim=False), poses, actions, RATES)
        for change in (dict(entryHeadingTrim=1), dict(laneTurnDamping=False),
                       dict(approach={"maximumForwardMs": 100})):
            with self.assertRaisesRegex(ValueError, "invalid entry trim"):
                replay._steering(dict(start, **change), poses, actions, RATES)

    def test_shortest_grade_cap_reserves_turns_for_a_separate_stage(self):
        for error, cap, expected in ((4., 100, "walk"), (4.01, 100, "face"),
                                     (23., 100, "face"), (23., 120, "walk")):
            plan = approach_plan(ZERO, -error, goal(0), RATES, forward_limit=cap)
            self.assertEqual(plan["action"], expected)
            self.assertEqual(plan["maximumForwardMs"], cap)
        for value in (99, 101, 151, 100., True):
            with self.assertRaises(ValueError):
                approach_plan(ZERO, 0., goal(0), RATES, forward_limit=value)

    def test_replay_recomputes_the_cap_and_checks_each_request(self):
        terrain = Mock(length=2., model=fixture(10.06827))
        terrain.goal.return_value = goal(0)
        pose = guard.wp.Snapshot(ZERO, 0., 1., "mock")
        start = dict(approach=approach_plan(ZERO, 0., goal(0), RATES, forward_limit=100),
                     heading=0., goal=asdict(goal(0)), laneTurnDamping=False)
        replay._approach(start, pose, terrain, RATES)
        for hold in (101, 150):
            with self.assertRaisesRegex(ValueError, "grade cap"):
                replay._steering(start, [pose]*7, [dict(keys=["w"], holdMilliseconds=hold)], RATES)
        start["approach"]["maximumForwardMs"] = 150
        with self.assertRaisesRegex(ValueError, "changed approach"):
            replay._approach(start, pose, terrain, RATES)

    def test_dispatch_rejects_a_late_inline_turn_or_excess_hold_at_the_steepest_grade(self):
        adapter = object.__new__(guard.GuardedAdapter)
        adapter.forward_limit, adapter.goal, adapter.turns = 100, goal(0), 0
        adapter.gate, adapter.anchor, adapter.desired = Mock(), ZERO, 0.
        adapter.latest = guard.wp.Snapshot(ZERO, 0., 1., "mock")
        with patch.object(guard.wp.PhysicalAdapter, "pulse", side_effect=AssertionError):
            for key, duration in [("w", 101), ("a", 21), ("d", 25)]:
                with self.subTest(key=key), self.assertRaisesRegex(guard.DefenseError, "grade"):
                    adapter.pulse(SimpleNamespace(key=key, hold_ms=duration), focus=False)
            self.assertEqual(adapter.turns, 0)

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
        terrain = Mock(length=2., model=fixture())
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
            terrain = Mock(origin=ZERO, length=2., model=fixture(10.06827, bearing=90.))
            terrain.goal.return_value = goal(90)
            pose = guard.wp.Snapshot(ZERO, heading, 1., "mock")
            with patch.object(guard, "MotionGate") as gate, patch.object(guard, "_verify_player"), \
                    patch.object(guard.wp, "read_stationary_pair", return_value=(pose, pose)), \
                    patch.object(guard.wp, "align_heading", side_effect=AssertionError), \
                    patch.object(guard.wp, "run_leg", side_effect=AssertionError):
                gate.return_value.observe_during.return_value = {"zoneIdCandidate":"sample"}
                result = guard.run_stage(adapter, window, terrain, "sample", approach=True, damp_lane=True)
            self.assertFalse(result["inputSent"])
            self.assertEqual(result["approach"]["action"], action)
            self.assertEqual(result["approach"]["maximumForwardMs"], 100)
            start = json.loads((root/"start.json").read_bytes())
            self.assertEqual(start["approach"], result["approach"])
            self.assertEqual(start["laneTurnDamping"], action == "walk")
            replay._approach(start, pose, terrain, RATES)
            adapter.pulse.assert_not_called()
            gate.return_value.idle.assert_called_once()
