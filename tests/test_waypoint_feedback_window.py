"""Offline tests for deterministic route feedback; no native or input adapters."""
import unittest

from scripts.waypoint_progress import RouteProgress
from scripts.waypoint_feedback_window import assess_leg_feedback


def cursor():
    route = {"waypoints": [["start", 0, 0], ["end", 4, 0], ["return", 0, .4]],
             "heights": [10, 10, 10]}
    value = RouteProgress(route, identity={"machine": "fixture", "gameBuildSha256": "fixture",
                                          "unitKey": "fixture"})
    value.begin({"x": 0, "y": 10, "z": 0})
    value.confirm_arrival(0, value.ordered_points[0])
    return value


def window(route, xyz, *, times=(0, .5, 1, 1.5)):
    return [{"routeHash": route.route_hash, "legIndex": route.next_index,
             "elapsedSeconds": t, "position": dict(zip("xyz", p))}
            for t, p in zip(times, xyz)]


class FeedbackTests(unittest.TestCase):
    def setUp(self):
        self.route = cursor()

    def assess(self, points, *, expected=True, times=(0, .5, 1, 1.5)):
        result = assess_leg_feedback(self.route, window(self.route, points, times=times),
                                     translation_expected=expected)
        self.assertEqual(1, self.route.next_index)
        self.assertFalse(result["inputSent"])
        return result

    def test_forward_and_stationary_translation(self):
        moving = [(x, 10, 0) for x in (0, .2, .4, .6)]
        self.assertEqual("forward-progress-candidate", self.assess(moving)["status"])
        stopped = [(0, 10, 0)]*4
        result = self.assess(stopped)
        self.assertEqual("stalled-candidate", result["status"])
        self.assertTrue(result["replanSuggested"])
        self.assertEqual("translation-not-expected", self.assess(stopped, expected=False)["status"])

    def test_early_advance_does_not_hide_a_sustained_stall_at_the_end(self):
        points = [(x, 10, 0) for x in (0, .6, 1, 1.01, 1, 1)]
        times = (0, .5, 1, 1.5, 2, 2.5)
        result = self.assess(points, times=times)
        self.assertEqual("stalled-candidate", result["status"])
        self.assertTrue(result["replanSuggested"])
        self.assertEqual(1, result["netProgressCandidate"])
        tail = result["stationaryTailCandidate"]
        self.assertEqual(4, tail["sampleCount"])
        self.assertEqual(1, tail["startElapsedSeconds"])
        self.assertEqual(1.5, tail["durationSeconds"])
        self.assertEqual(1, tail["distanceAlong"])
        self.assertEqual({"x": 1, "y": 10, "z": 0}, tail["position"])
        self.assertAlmostEqual(.01, tail["planarDiameter"])

    def test_no_stall_for_lateral_oscillation_across_start(self):
        # Neither extreme is far from the first sample, but they are .28 apart.
        result = self.assess([(0, 10, z) for z in (0, .14, -.14, 0)])
        self.assertEqual("no-net-progress-candidate", result["status"])
        self.assertIsNone(result["stationaryTailCandidate"])
        self.assertEqual("lateral-reversal", result["motionPatternCandidate"])

    def test_motion_pattern_distinguishes_return_retreat_and_lateral_drift(self):
        # The last retreat goes behind the leg start. Route distance clamps
        # there, but the observed displacement still points backward.
        for xs, zs, pattern in (
                ((1, 1.4, 1.2, 1.1), (0,)*4, "along-leg-reversal"),
                ((1, .9, .8, .7), (0,)*4, "backtracking"),
                ((0, -.05, -.10, -.15), (0,)*4, "backtracking"),
                ((1,)*4, (0, -.08, -.18, -.25), "lateral-drift"),
                ((1, 1.04, 1.08, 1.12), (0, .04, .08, .12), "unresolved")):
            with self.subTest(pattern=pattern, xs=xs):
                result = self.assess([(x, 10, z) for x, z in zip(xs, zs)])
                self.assertEqual("no-net-progress-candidate", result["status"])
                self.assertEqual(pattern, result["motionPatternCandidate"])
                self.assertIsNone(result["stationaryTailCandidate"])
                self.assertTrue(result["replanSuggested"])

    def test_motion_pattern_follows_reverse_traversal_on_a_rotated_leg(self):
        route = {"waypoints": [["a", 3, 4], ["b", 0, 0]], "heights": [10, 10]}
        self.route = RouteProgress(route, direction="reverse", identity=self.route.identity)
        self.route.begin({"x": 0, "y": 10, "z": 0})
        self.route.confirm_arrival(0, self.route.ordered_points[0])
        for distances, offsets, pattern in (
                ((2, 1.9, 1.8, 1.7), (0,)*4, "backtracking"),
                ((2, 2.4, 2.2, 2.1), (0,)*4, "along-leg-reversal"),
                ((2,)*4, (0, .2, -.2, .01), "lateral-reversal")):
            points = [(.6*d - .8*s, 10, .8*d + .6*s) for d, s in zip(distances, offsets)]
            self.assertEqual(pattern, self.assess(points)["motionPatternCandidate"])

    def test_motion_pattern_never_overrides_terminal_or_context_checks(self):
        for points, expected, status in (
                ([(1, 10, 0)] * 4, True, "stalled-candidate"),
                ([(x, 10, 0) for x in (1, 1.4, 1.1, 1.3)], True, "forward-progress-candidate"),
                ([(x, 10, 0) for x in (1, .9, .8, .7)], False, "translation-not-expected"),
                ([(x, 10, 0) for x in (4, 4, 3.9, 3.8)], True, "near-waypoint-candidate"),
                ([(1, 12, 0)] * 4, True, "height-context-mismatch")):
            result = self.assess(points, expected=expected)
            self.assertEqual(status, result["status"])
            self.assertNotIn("motionPatternCandidate", result)

    def test_terminal_diagnosis_keeps_duration_and_context_guards(self):
        times = (0, .5, 1, 1.5, 2)
        for xs, expected, status in (
                ((0, .5, 1, 1, 1), True, "forward-progress-candidate"),
                ((0, 0, 0, 0, .5), True, "forward-progress-candidate"),
                ((0, .5, .5, .5, .5), False, "translation-not-expected"),
                ((3, 4, 4, 4, 4), True, "near-waypoint-candidate"),
                ((0, .5, .6, .7, .8), True, "forward-progress-candidate")):
            with self.subTest(xs=xs):
                result = self.assess([(x, 10, 0) for x in xs], expected=expected, times=times)
                self.assertEqual(status, result["status"])
                self.assertIsNone(result["stationaryTailCandidate"])
                self.assertFalse(result["replanSuggested"])

    def test_terminal_stall_uses_configured_threshold_and_inclusive_time_boundary(self):
        points = [(x, 10, 0) for x in (0, .5, .5, .5, .5)]
        samples = window(self.route, points, times=(10, 10.25, 10.5, 10.75, 11))
        for seconds, progress, expected in ((.75, .5, .75), (1, .5, None), (1, .51, 1)):
            with self.subTest(seconds=seconds, progress=progress):
                result = assess_leg_feedback(self.route, samples, translation_expected=True,
                                             min_window_seconds=seconds, min_progress=progress)
                tail = result["stationaryTailCandidate"]
                self.assertEqual(expected, None if tail is None else tail["durationSeconds"])

    def test_lateral_or_reversing_motion_is_not_stationary_stall(self):
        result = self.assess([(0, 10, 0), (.4, 10, 0), (.2, 10, 0), (0, 10, 0)])
        self.assertEqual("no-net-progress-candidate", result["status"])
        self.assertTrue(result["replanSuggested"])

    def test_near_waypoint_does_not_confirm_arrival(self):
        result = self.assess([(3.9, 10, 0)]*4)
        self.assertEqual("near-waypoint-candidate", result["status"])
        self.assertFalse(result["replanSuggested"])

    def test_endpoint_rounding_matches_replay_without_expanding_the_goal(self):
        # 10 - 9.7 rounds above .30. The native arrival check and retained
        # replay accept the boundary separately on the plane and in height.
        document = {"waypoints": [["start", 6, 0], ["end", 10, 0]], "heights": [10, 10]}
        self.route = RouteProgress(document, identity=self.route.identity)
        self.route.begin({"x": 6, "y": 10, "z": 0})
        self.route.confirm_arrival(0, self.route.ordered_points[0])
        for x, y, near in ((9.7, 10.5, True), (10.3, 9.5, True),
                           (9.7 - 2e-9, 10, False), (9.7, 10.5 + 2e-9, False)):
            with self.subTest(x=x, y=y):
                result = self.assess([(x, y, 0)] * 4)
                self.assertEqual("near-waypoint-candidate" if near else "stalled-candidate",
                                 result["status"])
                self.assertEqual(not near, result["replanSuggested"])

    def test_progress_boundary_is_consistent_for_stall_and_net_motion(self):
        # 1.15 - 1 rounds below .15. Both the diameter and the projected
        # displacement must credit the same movement.
        for x, forward in ((1.15, True), (1.15 - 2e-9, False)):
            with self.subTest(x=x):
                result = self.assess([(v, 10, 0) for v in (1, 1, 1, x)])
                self.assertEqual("forward-progress-candidate" if forward else "stalled-candidate",
                                 result["status"])
                self.assertEqual(forward, result["stationaryTailCandidate"] is None)
                self.assertEqual(not forward, result["replanSuggested"])

        # A fixed absolute tolerance must not turn zero movement into
        # progress at small configured thresholds.
        still = window(self.route, [(1, 10, 0)] * 4)
        result = assess_leg_feedback(self.route, still, translation_expected=True, min_progress=1e-10)
        self.assertEqual("stalled-candidate", result["status"])

    def test_off_corridor_and_wrong_floor_are_distinct(self):
        result = self.assess([(1, 10, .8)]*4)
        self.assertEqual("off-corridor-candidate", result["status"])
        self.assertTrue(result["replanSuggested"])
        result = self.assess([(1, 12, 0)]*4)
        self.assertEqual("height-context-mismatch", result["status"])
        self.assertFalse(result["replanSuggested"])

    def test_wrong_floor_and_off_corridor_in_every_sample_refuses_replan(self):
        result = self.assess([(1, 12, .8)]*4)
        self.assertEqual("height-context-mismatch", result["status"])
        self.assertFalse(result["replanSuggested"])

    def test_sloping_leg_height_precedes_corridor_using_interpolated_height(self):
        document = dict(self.route.document, heights=[10, 14, 10])
        self.route = RouteProgress(document, identity=self.route.identity)
        self.route.begin({"x": 0, "y": 10, "z": 0})
        self.route.confirm_arrival(0, self.route.ordered_points[0])
        # At x=1 the expected height is 11, not the endpoint height of 14.
        result = self.assess([(1, 13, .8)]*4)
        self.assertEqual("height-context-mismatch", result["status"])
        self.assertFalse(result["replanSuggested"])
        result = self.assess([(1, 11, .8)]*4)
        self.assertEqual("off-corridor-candidate", result["status"])
        self.assertTrue(result["replanSuggested"])
        result = self.assess([(1, 11, 0)]*4)
        self.assertEqual("stalled-candidate", result["status"])

    def test_height_refusal_wins_over_earlier_off_corridor_sample(self):
        result = self.assess([(1, 10, .8), (1, 12, 0), (1, 10, 0), (1, 10, 0)])
        self.assertEqual("height-context-mismatch", result["status"])
        self.assertFalse(result["replanSuggested"])
        result = self.assess([(1, 10, .8)]*4, expected=False)
        self.assertFalse(result["replanSuggested"])

    def test_vertical_leg_cannot_be_a_planar_stall(self):
        self.route = RouteProgress(
            {"waypoints": [["a", 0, 0], ["b", 0, 0]], "heights": [10, 12]},
            identity={"machine": "fixture", "gameBuildSha256": "fixture", "unitKey": "fixture"})
        self.route.begin({"x": 0, "y": 10, "z": 0})
        self.route.confirm_arrival(0, self.route.ordered_points[0])
        result = self.assess([(0, 10, 0)]*4)
        self.assertEqual("degenerate-planar-leg", result["status"])
        self.assertFalse(result["replanSuggested"])

    def test_sparse_or_short_window_is_not_a_stall(self):
        for times in ((0, .1, .2, .3), (0, .1, 1.3, 1.5)):
            with self.subTest(times=times):
                self.assertEqual("insufficient-feedback",
                                 self.assess([(0, 10, 0)]*4, times=times)["status"])

    def test_wrong_leg_repeated_timestamp_and_missing_height_refuse(self):
        for key, value in (("legIndex", 2), ("routeHash", "foreign"), ("elapsedSeconds", 0),
                           ("position", {"x": 0, "z": 0})):
            samples = window(self.route, [(0, 10, 0)]*4)
            samples[1][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                assess_leg_feedback(self.route, samples, translation_expected=True)


if __name__ == "__main__":
    unittest.main()
