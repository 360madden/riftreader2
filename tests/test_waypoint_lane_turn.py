"""Pure steering tests and a bounded timing sensitivity check. No game access."""
from dataclasses import replace
import unittest

from scripts.waypoint_heading import TurnAction, choose_turn, damp_lane_turn, heading_error


RATES = {"a": .16334675838325802, "d": -.18207883704437264}


class LaneTurnTests(unittest.TestCase):
    def test_recomputed_heading_at_either_endpoint_is_not_a_crossing(self):
        for current, target in ((177., -177.), (-177., 177.), (93., 87.), (87., 93.)):
            action = choose_turn(current, target, RATES)
            for endpoint in (current, target):
                for delta in (-3e-12, 3e-12):
                    self.assertIs(damp_lane_turn(action, current, target, endpoint+delta), action)

    def test_strict_crossing_on_the_short_arc_in_both_directions(self):
        for current, target in [(177, -177), (-177, 177)]:
            original = choose_turn(current, target, RATES)
            for lane in (-180, 180):
                result = damp_lane_turn(original, current, target, lane)
                self.assertEqual(result, replace(original, hold_ms=max(20, original.hold_ms-8)))
            for lane in (current, target, 0, 176, -176):
                self.assertIs(damp_lane_turn(original, current, target, lane), original)

    def test_tolerance_trim_minimum_hold_and_outside_band(self):
        self.assertIsNone(damp_lane_turn(None, 0, 4, 2))
        for target in (3.75, 4, 8.001, -9, 35):
            original = choose_turn(0, target, RATES, trim=True)
            self.assertIs(damp_lane_turn(original, 0, target, target/2), original)
        for target in (4.001, 4.5, 5.5, 8, -8):
            original = choose_turn(0, target, RATES)
            result = damp_lane_turn(original, 0, target, target/2)
            self.assertEqual(result, replace(original, hold_ms=max(20, original.hold_ms-8)))

    def test_bad_direction_hold_or_stale_target_is_rejected(self):
        original = choose_turn(0, 6, RATES)
        for action in (None, object(), replace(original, key="w"), replace(original, key="d"),
                       replace(original, error_degrees=5), TurnAction("a", 30, float("nan")),
                       *(replace(original, hold_ms=v) for v in (True, 30., 19, 151))):
            with self.subTest(action=action), self.assertRaises(ValueError):
                damp_lane_turn(action, 0, 6, 3)
        for args in ((0, 6, True), (False, 6, 3), (0, float("inf"), 3), (0, 6, float("nan"))):
            with self.assertRaises(ValueError):
                damp_lane_turn(original, *args)

    def test_legion_100_degree_lane_anchored_sensitivity(self):
        # navigation-live-02, released turns of stage-leg11, 12, 13, 14, 16, 17.
        # Initial / goal bearing, request ms, send-window midpoint ms, observed yaw.
        # Preserve each measured excess duration and yaw rate for one simulated
        # change. A scheduler can produce the same yaw despite a shorter request.
        records = [(101.8522909, 96.222604, 25, 36.94485, -6.3862883),
                   (95.4660026, 101.0844771, 28, 42.84975, 8.7239412),
                   (104.1899438, 97.0282102, 34, 51.39275, -8.2317581),
                   (95.9581857, 101.1393095, 26, 39.1089, 5.9035652),
                   (101.8617509, 97.4085857, 20, 34.5157, -5.6284859),
                   (96.2332650, 101.1828355, 24, 37.75915, 6.1627981)]
        measured, modeled, requests = [], [], []
        for current, target, hold, midpoint, yaw in records:
            original = choose_turn(current, target, RATES)
            self.assertEqual(original.hold_ms, hold)
            adjusted = damp_lane_turn(original, current, target, 100)
            requests.append(adjusted.hold_ms)
            estimate = yaw * (midpoint + adjusted.hold_ms - hold) / midpoint
            measured.append(abs(heading_error(target, current+yaw)))
            modeled.append(abs(heading_error(target, current+estimate)))
        self.assertEqual(requests, [20, 20, 26, 20, 20, 20])
        self.assertAlmostEqual(max(measured), 3.10547, places=4)
        self.assertAlmostEqual(max(modeled), 1.477, places=3)
