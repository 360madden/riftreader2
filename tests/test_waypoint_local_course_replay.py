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

    def test_approach_plans_separate_turns_and_caps_every_forward_prediction(self):
        for _, _, guard in self.legs:
            guard.forward_limit = 100
        first = self.legs[0][2]
        clock = replay.wp.time
        with patch.object(first, "predict", wraps=first.predict) as predict, \
                patch.object(first, "trace", wraps=first.trace) as trace:
            result = replay.approach_trial(self.legs, 178., replay.Stress("nominal"))
        self.assertIs(replay.wp.time, clock)
        self.assertIsNone(result["stopReason"])
        self.assertEqual(result["completed"], 2)
        self.assertEqual([row["leg"] for row in result["turns"]], [1, 1, 2])
        self.assertTrue(all(leg["turnPulses"] == 0 for leg in result["legs"]))
        self.assertEqual(result["turnPulses"], sum(t["pulses"] for t in result["turns"]))
        self.assertEqual(result["maximumPulses"], 4)
        self.assertEqual(predict.call_count, result["legs"][0]["pulses"])
        self.assertEqual(predict.call_count, trace.call_count)
        self.assertEqual(max(c.args[2].hold_ms for c in predict.call_args_list), 100)
        self.assertLessEqual(result["maxima"]["heldEndpointXZ"], .29)
        self.assertEqual(result["legs"][-1]["endpointXYZ"], result["finalXYZ"])
        self.assertTrue(all(result[k] is v for k, v in replay.LIMITS.items()))

    def test_reserve_for_read_drift_and_no_inline_turn_at_the_steep_cap(self):
        for limit, first in ((125, "a"), (150, "a"), (100, "w")):
            self.legs[0][2].forward_limit = limit
            result = replay.approach_trial(self.legs[:1], -3.92, replay.Stress("entry"))
            self.assertEqual(result["completed"], 1)
            self.assertEqual(result["keys"][0], first)
            self.assertLessEqual(result["maximumPulses"], 5)
        self.legs[0][2].forward_limit = 125
        result = replay.approach_trial(self.legs[:1], -3.5, replay.Stress("entry"))
        self.assertEqual(result["keys"][0], "w")

    def test_fresh_short_reversal_rechecks_both_aims_without_changing_normal_steering(self):
        from dataclasses import replace
        goal, _, guard = self.legs[0]
        guard.forward_limit = 150
        guard.split_long_turns = True
        args = [(guard.goal(.32), goal, guard)], 0., replace(replay.CASES[4], phase=.45)
        original = replay.approach_trial(*args)
        self.assertEqual(original["stopReason"], "translation heading")
        self.assertNotIn("w", original["keys"])
        checked = replay.approach_trial(*args, reacquire=True)
        self.assertEqual(checked["turns"], original["turns"])
        self.assertEqual(checked["completed"], 1)
        self.assertEqual(checked["keys"], original["keys"]+"aw")
        self.assertLessEqual(checked["maximumPulses"], 5)
        with self.assertRaisesRegex(ValueError, "reentry choice"):
            replay.approach_trial(*args, reacquire=1)

    def test_approach_keeps_inline_turn_and_damping_on_shallow_bend(self):
        for _, _, guard in self.legs:
            guard.forward_limit = 150
        with patch.object(replay.wp, "damp_lane_turn", wraps=replay.wp.damp_lane_turn) as damp:
            result = replay.approach_trial(self.legs, 0., replay.Stress("nominal"))
        self.assertEqual(result["completed"], 2)
        self.assertEqual(result["turns"], [])
        self.assertEqual(result["legs"][1]["turnPulses"], 1)
        self.assertEqual(damp.call_args.args[3], self.legs[1][2].model["bearing"])

    def test_response_cycle_changes_each_pulse_but_preserves_feedback_and_limits(self):
        for _, _, guard in self.legs:
            guard.forward_limit = 125
        calls = []

        def varied(key, hold):
            calls.append((key, hold))
            if key == "w":
                return (6.1, 5., .0003) if len(calls) % 2 else (5.8, 12., -.0005)
            return (.166 if key == "a" else -.173, 9., 0.)

        args = self.legs, -65., replay.Stress("responses")
        result = replay.approach_trial(*args, responses=varied)
        self.assertEqual(result["completed"], 2)
        self.assertEqual(result["keys"], "".join(k for k, _ in calls))
        self.assertTrue(all(k in result["keys"] for k in "awd"))
        self.assertLessEqual(max(t for k, t in calls if k == "w"), 125)
        self.assertLessEqual(result["maximumPulses"], 5)
        self.assertNotEqual(result["finalXYZ"], replay.approach_trial(*args)["finalXYZ"])
        self.assertFalse(result["inputSent"] or result["navigationQualified"])
        # The response is external to prediction. An implausibly large step
        # must not justify itself with a recalibrated speed or wider guard.
        stopped = replay.approach_trial(self.legs, 0., args[2], responses=lambda *_: (19., 5., 0.))
        self.assertEqual(stopped["completed"], 0)
        self.assertEqual(stopped["keys"], "w")
        self.assertTrue(stopped["stopReason"])

    def test_rejects_invalid_or_conflicting_motion_responses(self):
        self.legs[0][2].forward_limit = 150
        with self.assertRaisesRegex(ValueError, "invalid pulse responses"):
            replay.approach_trial(self.legs, 0., replay.Stress("clash", cycle_d=True),
                                  responses=lambda *_: (6., 1., 0.))
        for angle, sample in ((0., (-6., 1., 0.)), (0., (6., 51., 0.)), (0., (6., 1., float("nan"))),
                              (45., (.163, 7., 0.)), (-45., (.173, 8., .1))):
            with self.subTest(angle=angle, sample=sample):
                trial = replay.approach_trial(self.legs, angle, replay.Stress("invalid"),
                                               responses=lambda *_: sample)
                self.assertEqual((trial["completed"], trial["keys"]), (0, ""))
                self.assertEqual(trial["stopReason"], "invalid simulated response")

    def test_observer_sees_only_the_first_feedback_after_each_released_walk(self):
        guard = self.legs[0][2]
        guard.forward_limit = 150
        args = self.legs[:1], 90., replay.Stress("release", phase=.45)
        seen = []
        expected = replay.approach_trial(*args)
        result = replay.approach_trial(*args, on_release=lambda *values: seen.append(values))
        self.assertEqual(result, expected)
        self.assertEqual(result["completed"], 1)
        self.assertTrue(result["turnPulses"])
        self.assertGreater(len(seen), 1)
        self.assertEqual(len(seen), result["keys"].count("w"))
        for active, actual, snapshot in seen:
            self.assertIs(active, guard)
            self.assertAlmostEqual(abs(snapshot.position.x-actual.x), .0045)
            self.assertAlmostEqual(abs(snapshot.position.y-actual.y), .0045)
        self.assertEqual(seen[-1][1], replay.Position(*result["finalXYZ"]))
        with self.assertRaisesRegex(ValueError, "release observer"):
            replay.approach_trial(*args, on_release=True)

    def test_fast_penultimate_release_leaves_room_for_an_independent_lane_review(self):
        from scripts.waypoint_grade_pulse import EXCESS_MS, SPEED_PER_MS
        from scripts.waypoint_watch_checkpoint import interior_projection

        start, goal, guard = self.legs[0]
        guard.forward_limit = 150
        # Two 150 ms requests at this response would stop 0.3005 short.
        # The next observation disk would overlap the anchor boundary.
        case = replay.Stress("fast approach", profile=(6.5, 11.5, 0.))
        releases = []
        with patch.object(guard, "predict", wraps=guard.predict) as predict:
            result = replay.approach_trial(
                [(start, goal, guard)], 0., case, reacquire=True,
                on_release=lambda _, point, pose: releases.append(point))
        self.assertIsNone(result["stopReason"])
        self.assertEqual(result["keys"], "www")
        self.assertEqual(len(releases), 3)
        holds = [call.args[2].hold_ms for call in predict.call_args_list]
        self.assertEqual(holds[0], 150)
        self.assertTrue(100 < holds[1] < 150)
        remaining = goal.z - releases[0].z
        self.assertGreater(remaining - (holds[1]+EXCESS_MS)*SPEED_PER_MS, .33)
        self.assertLessEqual(remaining - (holds[1]+1+EXCESS_MS)*SPEED_PER_MS, .33)
        for dz in (-.01, .01):
            point = replay.Position(releases[1].x, releases[1].y, releases[1].z+dz)
            self.assertGreater(interior_projection(guard.model, point)["remaining"], .31)
        self.assertLessEqual(replay.planar_distance(goal, releases[2]), .27)
        self.assertTrue(result["STOP"])
        self.assertFalse(result["inputSent"])

        # The historical unreviewed replay still exposes the ambiguous disk.
        releases.clear()
        with patch.object(guard, "predict", wraps=guard.predict) as baseline:
            replay.approach_trial([(start, goal, guard)], 0., case,
                                  on_release=lambda _, point, pose: releases.append(point))
        self.assertEqual([c.args[2].hold_ms for c in baseline.call_args_list[:2]], [150, 150])
        with self.assertRaisesRegex(ValueError, "outside strict"):
            interior_projection(guard.model, releases[1])

    def test_lane_reserve_keeps_grade_caps_final_pulses_and_the_third_walk_slot(self):
        _, goal, guard = self.legs[0]
        for cap, remaining, rate, expected in (
            (125, 1.20, 6., [125]), (140, 1.27, 6., [140]),  # Shorter grade caps.
            (150, 1.10, 6., [150]),                         # Nominal final pulse.
            (150, 2.40, 4., [150, 150, 150]),               # Two slow steps leave 1.20.
            (150, 1.35, 3.2, [141, 150]),                   # Recompute after a short step.
        ):
            with self.subTest(cap=cap, remaining=remaining, rate=rate):
                guard.forward_limit = cap
                start = guard.goal(guard.length-remaining)
                case = replay.Stress("approach", profile=(rate, 0., 0.))
                with patch.object(guard, "predict", wraps=guard.predict) as predict:
                    result = replay.approach_trial([(start, goal, guard)], 0., case, reacquire=True)
                self.assertIsNone(result["stopReason"])
                holds = [call.args[2].hold_ms for call in predict.call_args_list]
                self.assertEqual(holds[:len(expected)], expected)
                self.assertLessEqual(max(holds), cap)

    def test_reserve_preserves_the_nominal_arrival_threshold(self):
        _, goal, guard = self.legs[0]
        guard.forward_limit = 150
        nominal = replay.sim.W_SEED * 150
        case = replay.Stress("calibrated", profile=(replay.sim.W_SEED*1000, 0., 0.))
        for residual, count in ((.26999, 1), (.27001, 2), (.30, 2)):
            with self.subTest(residual=residual):
                start = guard.goal(guard.length - nominal - residual)
                with patch.object(guard, "predict", wraps=guard.predict) as predict:
                    result = replay.approach_trial([(start, goal, guard)], 0., case, reacquire=True)
                self.assertIsNone(result["stopReason"])
                self.assertEqual(result["keys"], "w"*count)
                hold = predict.call_args_list[0].args[2].hold_ms
                self.assertEqual(hold == 150, count == 1)
                self.assertLessEqual(result["legs"][0]["actualError"], .27)

    def _turn_preview(self, last=0.):
        legs = self.legs[:1]
        for bearing in (0., last):
            p = legs[-1][1]
            g = replay.TerrainFeedback(self.grid.floor, [self.grid.reference()], p, bearing, 2.4)
            legs.append((p, g.goal(g.length), g))
        for _, _, g in legs:
            g.forward_limit, g.split_long_turns = 150, True
        groups = {("a", True): ((150, 17., .1767, 0.),)*3,
                  ("d", True): ((150, 10., -.155, 0.),)*3}
        return legs, groups

    def test_turn_preview_changes_only_corrections_on_three_aligned_stopped_guides(self):
        legs, groups = self._turn_preview()

        def simulate(preview):
            holds = []

            def response(key, ms):
                holds.append((key, ms))
                if key == "w":
                    return replay.FAST
                _, delay, rate, _ = groups[key, True][0]
                return rate, delay, 0.

            result = replay.approach_trial(legs, -80., replay.Stress("turn"), responses=response,
                                           reacquire=True, turn_preview=preview)
            self.assertIsNone(result["stopReason"])
            self.assertEqual(result["completed"], 3)
            self.assertLessEqual(result["maximumPulses"], 5)
            self.assertEqual(result["turns"][0]["target"], 0.)
            self.assertTrue(all(result[k] is v for k, v in replay.LIMITS.items()))
            return result, holds

        base, before = simulate(None)
        self.assertNotIn("turnPreview", base)
        trial, after = simulate(groups)
        self.assertEqual(after[:2], before[:2])
        self.assertLess(after[2][1], before[2][1])
        self.assertEqual(trial["turnPreview"]["changes"], [
            dict(leg=1, key="a", originalMs=before[2][1], requestedMs=after[2][1])])
        self.assertIn("aaad", base["keys"])
        self.assertNotIn("aaad", trial["keys"])
        self.assertEqual(trial["turnPreview"]["reversalLegs"], [])
        self.assertLess(trial["turnPulses"], base["turnPulses"])

        legs, groups = self._turn_preview(last=2.)
        base, before = simulate(None)
        trial, after = simulate(groups)
        self.assertEqual(trial["turnPreview"]["changes"], [])
        self.assertEqual(trial["turnPreview"]["reversalLegs"], [1])
        self.assertEqual(trial["turnPreview"]["fourTurnLegs"], [1])
        trial.pop("turnPreview")
        self.assertEqual((trial, after), (base, before))

    def test_turn_preview_keeps_turn_veto_and_restores_original_choice_on_failure(self):
        legs, groups = self._turn_preview()
        args = legs, -80., replay.Stress("preview")
        with self.assertRaisesRegex(ValueError, "turn preview"):
            replay.approach_trial(*args, turn_preview=groups)
        for bad in (True, {}, {**groups, ("d", True): ((150, 3., .16, 0.),)*3},
                    {**groups, ("a", True): ((150, float("nan"), .16, 0.),)*3}):
            with self.assertRaisesRegex(ValueError, "turn preview"):
                replay.approach_trial(*args, reacquire=True, turn_preview=bad)
        for key, value in (("STOP", False), ("executionEligible", True), ("inputSent", True)):
            with patch.dict(legs[2][2].model, {key: value}), self.assertRaisesRegex(ValueError, "stopped"):
                replay.approach_trial(*args, reacquire=True, turn_preview=groups)
        clock, choose = replay.wp.time, replay.wp.choose_turn
        count = []

        def interrupt(key, duration):
            count.append(key)
            if len(count) == 3:
                raise RuntimeError("turn interrupted")
            return .1767, 17., 0.

        with self.assertRaisesRegex(RuntimeError, "turn interrupted"):
            replay.approach_trial(*args, reacquire=True, turn_preview=groups, responses=interrupt)
        self.assertIs(replay.wp.choose_turn, choose)
        self.assertIs(replay.wp.time, clock)
        stop = replay.approach_trial(legs, -80., replay.Stress("drift", phase=.8),
                                      reacquire=True, turn_preview=groups)
        self.assertEqual((stop["stopReason"], stop["keys"]), ("turn-preflight-displacement", ""))

        read = replay.CourseModel.read

        def drift(model):
            if model.stage == "turn" and len(model.keys) == 3:
                model.x += .021
            return read(model)

        with patch.object(replay.CourseModel, "read", drift):
            stop = replay.approach_trial(*args, reacquire=True, turn_preview=groups)
        self.assertEqual((stop["stopReason"], stop["keys"]), ("turn displacement", "aaa"))
        self.assertEqual(len(stop["turnPreview"]["changes"]), 1)
        self.assertIs(replay.wp.choose_turn, choose)

    def test_turn_audit_preserves_original_turns_and_reports_no_proposals(self):
        legs, groups = self._turn_preview()
        args = legs, 80., replay.Stress("audit")
        base = replay.approach_trial(*args, reacquire=True)
        with patch.object(replay._TurnPreview, "correction", side_effect=AssertionError("hooked")):
            audit = replay.approach_trial(*args, reacquire=True, turn_audit=True)
        self.assertEqual(audit.pop("turnPreview")["changes"], [])
        self.assertEqual(audit, base)
        for options in (dict(turn_audit=True), dict(reacquire=True, turn_audit=1),
                        dict(reacquire=True, turn_audit=True, turn_preview=groups)):
            with self.assertRaisesRegex(ValueError, "turn audit"):
                replay.approach_trial(*args, **options)
        trial = replay.approach_trial(*args, reacquire=True, turn_preview=groups)
        self.assertIsNone(trial["stopReason"])
        change, = trial["turnPreview"]["changes"]
        self.assertEqual(change["key"], "d")
        self.assertLess(change["originalMs"], change["requestedMs"])
        self.assertLessEqual(change["requestedMs"], 150)
        self.assertLessEqual((change["requestedMs"]-change["originalMs"])*abs(replay.sim.TURN_SEEDS["d"]), 4)
        # No overlap of the first target's +/-3.5 degree intervals.
        groups["d", True] = ((150, 0., -.08, 0.), (150, 0., -.3, 0.), (150, 0., -.17, 0.))
        trial = replay.approach_trial(*args, reacquire=True, turn_preview=groups)
        self.assertEqual(trial.pop("turnPreview")["changes"], [])
        self.assertEqual(trial, base)

    def test_turn_preview_never_extends_the_lookahead_onto_a_bridge(self):
        legs, groups = self._turn_preview()
        args = legs, -80., replay.Stress("mixed")
        last = legs[-1][2]
        last.forward_limit = 125
        last.model = dict(schema="rr2.simulated-bridge-strip/1", bearing=0., **replay.LIMITS)
        base = replay.approach_trial(*args, reacquire=True, bridge_reserve=True)
        trial = replay.approach_trial(*args, reacquire=True, bridge_reserve=True, turn_preview=groups)
        self.assertIsNone(trial["stopReason"])
        self.assertEqual(trial.pop("turnPreview")["changes"], [])
        self.assertEqual(trial, base)
        self.assertIn("bridgeReserve", trial)

    def _bridge_leg(self, cap):
        start, goal, guard = self.legs[0]
        guard.forward_limit = cap
        guard.split_long_turns = True
        guard.model = dict(schema="rr2.simulated-bridge-strip/1", bearing=0., **replay.LIMITS)
        return start, goal, guard

    def test_bridge_reserve_only_shortens_a_full_step_outside_nominal_arrival(self):
        for cap, distance, expected in ((125, 1.1, 104), (140, 1.25, 126), (140, 1.05, None), (125, .5, None)):
            _, goal, g = self._bridge_leg(cap)
            args = [(g.goal(g.length-distance), goal, g)], 0., replay.Stress("bridge")
            with self.subTest(cap=cap, distance=distance):
                baseline = replay.approach_trial(*args, reacquire=True)
                self.assertNotIn("bridgeReserve", baseline)
                with patch.object(g, "predict", wraps=g.predict) as predict:
                    result = replay.approach_trial(*args, reacquire=True, bridge_reserve=True)
                self.assertIsNone(result["stopReason"])
                stats = result.pop("bridgeReserve")
                if expected is None:
                    self.assertEqual(stats, dict(pulses=0, holdsMs={}))
                    self.assertEqual(result, baseline)
                else:
                    self.assertEqual(predict.call_args_list[0].args[2].hold_ms, expected)
                    self.assertEqual(stats, dict(pulses=1, holdsMs={str(expected): 1}))

    def test_bridge_reserve_never_spends_a_sixth_stage_slot(self):
        for bearing, keys, shortened in ((0., "wwww", 1), (16.25, "ddwww", 0)):
            holds = []

            def response(key, ms):
                if key == "d":
                    return -.12, 0., 0.
                holds.append(ms)
                return (5.2, 0., 0.) if len(holds) <= 2 else (6.5, 12., 0.)

            result = replay.approach_trial([self._bridge_leg(125)], bearing, replay.Stress("turns"),
                                           responses=response, reacquire=True, bridge_reserve=True)
            self.assertEqual(result["keys"], keys)
            self.assertIsNone(result["stopReason"])
            self.assertEqual(result["bridgeReserve"]["pulses"], shortened)
            self.assertEqual(holds[2], 104 if shortened else 125)
            self.assertLessEqual(result["maximumPulses"], 5)

    def test_bridge_reserve_requires_stopped_simulation_and_restores_on_observer_exception(self):
        args = self.legs[:1], 0., replay.Stress("bridge")
        with self.assertRaisesRegex(ValueError, "no simulated bridge"):
            replay.approach_trial(*args, reacquire=True, bridge_reserve=True)
        _, _, g = self._bridge_leg(125)
        for key, value in (("STOP", False), ("executionEligible", True), ("inputSent", True)):
            with patch.dict(g.model, {key: value}), self.assertRaisesRegex(ValueError, "stopped bridge"):
                replay.approach_trial(*args, reacquire=True, bridge_reserve=True)
        for paired, opt in ((False, True), (True, 1)):
            with self.assertRaisesRegex(ValueError, "bridge reserve choice"):
                replay.approach_trial(*args, reacquire=paired, bridge_reserve=opt)

        original, clock = replay.wp._watch_forward_limit, replay.wp.time

        def interrupt(*_):
            raise RuntimeError("observer failed")

        with self.assertRaisesRegex(RuntimeError, "observer failed"):
            replay.approach_trial(*args, reacquire=True, bridge_reserve=True, on_release=interrupt)
        self.assertIs(replay.wp._watch_forward_limit, original)
        self.assertIs(replay.wp.time, clock)

    def test_bridge_interruptions_require_one_lane_and_a_finished_approach_at_anchors(self):
        from copy import copy

        def point(z):
            return replay.Position(0., 0., z)

        _, _, template = self._bridge_leg(125)
        legs = []
        for i in range(48):
            g = copy(template)
            g.origin, g.length = point(i*2.5), 2.5
            g.check = lambda p: None
            legs.append((g.origin, point((i+1)*2.5), g))
        with self.assertRaisesRegex(ValueError, "incomplete"):
            replay.bridge_interruption_check(legs[:-1])
        with patch.object(legs[3][2], "length", 2.6), self.assertRaisesRegex(ValueError, "mismatched"):
            replay.bridge_interruption_check(legs)
        report, observe = replay.bridge_interruption_check(legs)

        def release(i, z, *, error=0., bearing=0.):
            pose = replay.wp.Snapshot(point(z+error), bearing, 1., "simulation")
            observe(legs[i][2], point(z), pose)

        observe(object(), None, None)  # West releases belong to a separate observer.
        release(0, 1.25, bearing=90.)
        release(0, 2.45, error=.005)
        release(0, 2.22)  # Inside the .29 anchor, outside the .27 approach disk.
        release(0, 2.2)
        release(0, 2.186, error=.005)  # Only one reading touches the anchor.
        release(0, .2)  # Physical Watch fence.
        release(47, 119.95)
        self.assertEqual((report["bridgeReleases"], report["withheld"], report["beforeArrival"]), (7, 4, 1))
        self.assertEqual((report["anchor"], report["interior"], report["endStops"]), (1, 1, 1))
        self.assertEqual((report["face"], report["walk"]), (1, 1))
        self.assertTrue(report["STOP"] and not report["automaticResume"] and not report["executionEligible"])
        with patch.object(legs[1][2], "check", side_effect=ValueError("unresolved terrain")):
            release(0, 2.45)
        self.assertEqual((report["withheld"], report["walk"]), (5, 1))
        with self.assertRaisesRegex(ValueError, "skip or repeat"):
            release(0, 7.5)

    def test_foot_height_applies_to_every_true_pose_and_keeps_original_goals(self):
        for _, _, guard in self.legs:
            guard.forward_limit = 150
        args = self.legs, 178., replay.Stress("nominal")
        expected, seen = [], []
        original = replay.CourseModel.point

        def record(model, x, z):
            expected.append((model.guard, x, z))
            return original(model, x, z)

        def raised(guard, x, z):
            seen.append((guard, x, z))
            return guard.sample(x, z)+.003

        with patch.object(replay.CourseModel, "point", record):
            nominal = replay.approach_trial(*args)
        self.assertEqual(nominal["completed"], 2)
        self.assertEqual(replay.approach_trial(*args, foot_height=None), nominal)
        self.assertEqual(replay.approach_trial(*args, foot_height=lambda g, x, z: g.sample(x, z)), nominal)
        _, goal, first = self.legs[0]
        with patch.object(first, "trace", wraps=first.trace) as trace:
            result = replay.approach_trial(*args, foot_height=raised)
        self.assertEqual(result["completed"], 2)
        self.assertEqual(seen, expected)
        self.assertEqual(result["keys"], nominal["keys"])
        self.assertAlmostEqual(result["finalXYZ"][1], nominal["finalXYZ"][1]+.003)
        self.assertGreater(trace.call_count, 0)
        for call in trace.call_args_list:
            self.assertIs(call.args[1], goal)
            for p in call.args[2]:
                self.assertAlmostEqual(p.y, first.sample(p.x, p.z)+.003)

    def test_foot_height_never_overrides_trace_or_accepts_invalid_samples(self):
        origin, _, first = self.legs[0]
        first.forward_limit = 150
        args = self.legs[:1], 0., replay.Stress("nominal")
        with self.assertRaisesRegex(ValueError, "foot height function"):
            replay.approach_trial(*args, foot_height=False)
        for bad in (None, True, "0", float("inf"), float("-inf"), float("nan")):
            with self.subTest(bad=bad):
                row = replay.approach_trial(*args, foot_height=lambda *_: bad)
                self.assertEqual(row["stopReason"], "invalid simulated foot height")
                self.assertEqual(row["keys"], "")

        def bump(guard, x, z):
            return guard.sample(x, z)+(.05 if .1 < z-origin.z < .65 else 0.)

        row = replay.approach_trial(*args, foot_height=bump)
        self.assertIn("terrain height unresolved", row["stopReason"])
        self.assertEqual(row["keys"], "w")
        self.assertEqual(row["completed"], 0)
        self.assertIsNone(row["finalXYZ"])
        self.assertTrue(all(row[k] is v for k, v in replay.LIMITS.items()))

    def test_standalone_turn_rechecks_the_stationary_pair_before_each_half_of_reversal(self):
        self.legs[0][2].forward_limit = 150
        read_pair = replay.wp.read_stationary_pair
        for attempt in (1, 2):
            pairs = []

            def stationary(model, clock):
                # Each axis shifts only .016, but the full XYZ drift exceeds .020.
                if len(pairs)+1 == attempt:
                    model.phase = .8
                pairs.append(read_pair(model, clock))
                return pairs[-1]

            with self.subTest(attempt=attempt), patch.object(replay.wp, "read_stationary_pair", stationary):
                result = replay.approach_trial(self.legs, 178., replay.Stress("preflight"))
                self.assertEqual(len(pairs), attempt)
                self.assertEqual(result["stopReason"], "turn-preflight-displacement")
                self.assertEqual(result["stoppedStage"], "preflight")
                self.assertEqual(len(result["turns"]), attempt-1)
                self.assertEqual(len(result["keys"]), sum(t["pulses"] for t in result["turns"]))
                self.assertEqual(result["completed"], 0)
                self.assertIsNone(result["finalXYZ"])

    def test_standalone_turn_still_stops_on_displacement_after_first_pulse(self):
        self.legs[0][2].forward_limit = 150
        read = replay.CourseModel.read

        def displaced(model):
            if model.stage == "turn":
                model.x += .021
            return read(model)

        with patch.object(replay.CourseModel, "read", displaced):
            result = replay.approach_trial(self.legs, 178., replay.Stress("post"))
        self.assertEqual(result["stopReason"], "turn displacement")
        self.assertEqual(result["stoppedStage"], "turn")
        self.assertEqual(result["keys"], "d")
        self.assertEqual(result["maximumPulses"], 1)

    def test_approach_stops_on_inconsistent_pair_or_bad_forward_trace(self):
        for _, _, guard in self.legs:
            guard.forward_limit = 150
        for heading, stress, key, reason in (
                (178., replay.Stress("alternating", phase=1), "", "turn-preflight-displacement"),
                (0., replay.Stress("fast", (12., 0., 0.)), "w", "sampled path exceeds modeled travel")):
            with self.subTest(reason=reason):
                result = replay.approach_trial(self.legs, heading, stress)
                self.assertEqual(result["stopReason"], reason)
                self.assertEqual(result["stoppedLeg"], 1)
                self.assertEqual(result["completed"], 0)
                self.assertEqual(result["keys"], key)
                self.assertEqual(result["maximumPulses"], len(key))
                self.assertIsNone(result["finalXYZ"])

    def test_approach_requires_connected_legs_and_never_defaults_to_uncapped(self):
        with self.assertRaisesRegex(ValueError, "broken course"):
            replay.approach_trial(self.legs[::-1], 0., replay.Stress("nominal"))
        first = self.legs[0][2]
        for cap in (None, True, 99, 101, 155):
            if cap is not None:
                first.forward_limit = cap
            result = replay.approach_trial(self.legs, 0., replay.Stress("nominal"))
            self.assertEqual(result["stopReason"], "invalid forward pulse limit")
            self.assertEqual(result["keys"], "")
        first.forward_limit = 150
        result = replay.approach_trial(self.legs, 0., replay.Stress("nominal"))
        self.assertEqual(result["stoppedLeg"], 2)
        self.assertEqual(result["completed"], 1)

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
