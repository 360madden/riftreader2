import unittest
from unittest.mock import patch

from scripts import physical_waypoints as wp
from scripts import waypoint_turn_sweep as sweep


class TurnSweepTests(unittest.TestCase):
    def setUp(self):
        self.clock = sweep.Clock()
        clock_patch = patch.object(wp, "time", self.clock)
        clock_patch.start()
        self.addCleanup(clock_patch.stop)
        adapter_patch = patch.object(wp, "PhysicalAdapter", side_effect=AssertionError("live adapter"))
        adapter_patch.start()
        self.addCleanup(adapter_patch.stop)

    def test_offline_only(self):
        with patch.object(wp, "time", None), self.assertRaisesRegex(RuntimeError, "clock"):
            sweep.trial(8, 3)
        for args in ((8, 0), (8, 2), (7, 4), (float("nan"), 3)):
            with self.assertRaises(ValueError):
                sweep.trial(*args)

    def test_measured_profiles_and_guide_spans(self):
        report = sweep.sweep(8, 3)
        self.assertTrue(report["simulationOnly"] and report["STOP"])
        for field in ("inputSent", "executionEligible", "navigationQualified"):
            self.assertFalse(report[field])
        self.assertEqual(report["outcomes"], {"completed": 15})
        self.assertLess(report["peakLateral"], .15)
        self.assertLess(report["completedLegMaxima"]["arrivalError"], .27)
        self.assertEqual(report["completedLegMaxima"]["walks"], 3)
        for distance, guides in ((8, 4), (10, 4), (9, 3), (10, 3), (7, 2)):
            with self.subTest(distance=distance, guides=guides):
                row = sweep.trial(distance, guides)
                self.assertEqual(row["outcome"], "completed")
                self.assertEqual(len(row["legs"]), guides*2)
                self.assertLessEqual(max(leg["movementPulses"] for leg in row["legs"]), 4)

    def test_reversal_and_small_corrections_use_actual_heading_controller(self):
        for target in (180, 179.999, 4.01, -4.01, 7, -7):
            for delay in (None, *sweep.TURN_DELAYS.values()):
                with self.subTest(target=target, delay=delay):
                    model = sweep.LaneModel(0, sweep.W_PROFILES[0], delay, 0, 0)
                    start = model.read()
                    budget = wp.TripBudget(self.clock.monotonic())
                    end, actions = wp.align_heading(model, target, start, self.clock, self.clock,
                                                   budget, lambda _: None, focus=False)
                    self.assertEqual(len(actions), 7 if abs(target) > 100 else 1)
                    self.assertLess(abs(wp.heading_error(target, end.bearing)), 2)
                    self.assertEqual(start.position, end.position)
                    self.assertTrue(all("seedFeedback" in action for action in actions))
                    self.assertEqual(budget.pulses, len(actions))
        row = sweep.trial(8, 3, bearing=-3.25)
        self.assertEqual([leg["turnPulses"] for leg in row["legs"][:4]], [0, 1, 1, 7])
        self.assertEqual(row["outcome"], "completed")

    def test_guard_stops_before_return_walk_on_turn_timeout(self):
        self.assertEqual(sweep.trial(8, 3, extra_seconds=.60)["outcome"], "completed")
        slow = sweep.trial(8, 3, extra_seconds=.61)
        self.assertIn("20-second budget", slow["outcome"])
        self.assertEqual(len(slow["legs"]), 3)
        self.assertEqual(slow["keys"], "w"*9+"d"*7)

    def test_walk_time_drift_and_seed_guards_are_active(self):
        delayed = sweep.trial(8, 3, extra_seconds=2.4)
        self.assertEqual(delayed["outcome"], "elapsed-budget")
        drift = sweep.trial(8, 3, bearing=4., yaw=.025)
        self.assertIn("Facing drifted", drift["outcome"])
        self.assertEqual(drift["keys"], "w")
        stopped = sweep.trial(8, 3, profile=(0., 3.8349, 0.))
        self.assertIn("translation disagrees", stopped["outcome"])
        self.assertEqual(stopped["keys"], "w")


if __name__ == "__main__":
    unittest.main()
