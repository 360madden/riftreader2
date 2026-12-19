"""A numerical veto can reject a bad pulse, never grant input authority."""
import math
import unittest
from dataclasses import replace

from scripts.movement_controller import Position, MovementAction, Calibration
from scripts.waypoint_terrain_feedback import TerrainFeedback
from tests import test_waypoint_local_corridor as fixtures


class FeedbackTests(unittest.TestCase):
    def setUp(self):
        self.grid = fixtures.LocalCorridorTests()
        self.addCleanup(self.grid.doCleanups)
        self.grid.setUp()
        self.origin = Position(.25, .06, .25)
        self.cal = Calibration("w", 0, .006, 100, .6, 0)
        self.pulse = MovementAction("w", 100, 2, 1.4)
        self.guard = self.prepare()

    def prepare(self, bearing=0, distance=5, **kwargs):
        return TerrainFeedback(self.grid.floor, [self.grid.reference()],
                               self.origin, bearing, distance, **kwargs)

    def test_recompute_from_sources_and_refuse_insufficient_margin(self):
        self.assertTrue(self.guard.model["STOP"])
        self.assertFalse(self.guard.model["executionEligible"])
        self.grid.doc["obstacleXZ"]["west-mesh"]["gap"] = .29
        with self.assertRaisesRegex(ValueError, "envelope"):
            self.prepare()

    def test_goals_are_on_the_terrain_axis_not_extrapolated(self):
        self.assertEqual(self.guard.goal(0), self.origin)
        self.assertEqual(self.guard.goal(3), Position(.25, .06, 3.25))
        for at in (-.2, 5.1, math.inf, math.nan, True):
            with self.subTest(at=at), self.assertRaises(ValueError):
                self.guard.goal(at)
        guard = self.prepare(bearing=90, distance=3)
        self.assertAlmostEqual(guard.goal(2).x, 2.25)
        self.assertAlmostEqual(guard.goal(2).z, .25)
        self.assertAlmostEqual(guard.check(Position(2.25, .06, .6))["lateral"], -.35)

    def test_stationary_and_intermediate_height_checked_even_between_valid_endpoints(self):
        self.grid.grid(slope=.05)
        guard = self.prepare()
        self.assertAlmostEqual(guard.goal(2).y, 2.25*.05+.06+.5*(math.hypot(1, .05)-1))
        row = guard.check(guard.goal(1))
        self.assertLess(row["heightBound"], .001)
        with self.assertRaisesRegex(ValueError, "height"):
            guard.trace(self.origin, guard.goal(2), [self.origin, Position(.25,.06,1.05), guard.goal(1)])

    def test_cross_track_escape_and_padded_ends(self):
        for pos in (Position(.85, .06, 1.), Position(.25, .06, -.85), Position(.25, .06, 6.35),
                    Position(1., .06, 1.), Position(.25, .06, 7.), Position(.25, .06, -2.)):
            with self.subTest(pos=pos), self.assertRaisesRegex(ValueError, "outside"):
                self.guard.check(pos)
        self.assertAlmostEqual(self.guard.check(Position(.83,.06,.25))["lateral"], .58)

    def test_nonfinite_or_boolean_measurements_fail(self):
        for v in (True, "2", math.nan, math.inf):
            for axis in "xyz":
                with self.subTest(axis=axis,v=v), self.assertRaises(ValueError):
                    self.guard.check(replace(self.origin, **{axis:v}))

    def test_veto_on_speed_and_timing_extreme_not_just_nominal_prediction(self):
        r = self.guard.predict(self.origin, self.guard.goal(2), self.pulse, self.cal)
        self.assertGreater(r["maxTravel"], .006 * 150)
        self.assertLess(r["maxTravel"], 1.5)
        slow = self.guard.goal(4)
        fast = replace(self.cal, dz_per_ms=.012)
        with self.assertRaisesRegex(ValueError, "outside"):
            self.guard.predict(slow, self.guard.goal(5), MovementAction("w", 100, 1, .2), fast)

    def test_timing_and_direction_must_be_plausible(self):
        for patch in (dict(hold_ms=True), dict(hold_ms=151), dict(hold_ms=19),
                      dict(key="q"), dict(key="d"), dict(distance_before=1),
                      dict(predicted_distance_after=2), dict(predicted_distance_after=math.nan)):
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                self.guard.predict(self.origin,self.guard.goal(2),replace(self.pulse, **patch),self.cal)
        for change in (dict(key="s"), dict(dx_per_ms=math.nan), dict(dz_per_ms=0),
                       dict(dz_per_ms=-.006), dict(dx_per_ms=.006)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.guard.predict(self.origin,self.guard.goal(2),self.pulse,replace(self.cal,**change))

    def test_reverse_prediction(self):
        cal = replace(self.cal, key="s", dz_per_ms=-.003)
        self.guard.predict(self.guard.goal(2), self.origin,
                           MovementAction("s", 100, 2, 1.7), cal)

    def test_forward_overshoot_inside_approach_disk_is_not_reverse_motion(self):
        # A released observation may be farther from the goal than the
        # preceding held sample even though travel never reversed.
        result = self.guard.trace(self.origin, self.guard.goal(.72),
                                  [self.guard.goal(t) for t in (0, .696, .765, .831)])
        self.assertAlmostEqual(result["progress"], .609)
        self.assertAlmostEqual(result["overshoot"], .111)
        result = self.guard.trace(self.guard.goal(2), self.guard.goal(1),
                                  [self.guard.goal(t) for t in (2, 1.2, 1.01, .89)])
        self.assertAlmostEqual(result["overshoot"], .11)

    def test_refuse_real_reversal_even_when_it_ends_closer_to_goal(self):
        with self.assertRaisesRegex(ValueError, "reversal"):
            self.guard.trace(self.origin, self.guard.goal(.72),
                             [self.guard.goal(t) for t in (0, .696, .831, .78)])

    def test_refuse_a_missed_goal_even_when_signed_progress_increases(self):
        with self.assertRaisesRegex(ValueError, "overshoot"):
            self.guard.trace(self.origin, self.guard.goal(.72),
                             [self.guard.goal(t) for t in (0, .696, 1.0)])
        with self.assertRaisesRegex(ValueError, "start"):
            self.guard.trace(self.origin, self.origin, [self.origin, self.guard.goal(.1)])

    def test_reject_sideways_held_sample_inside_strip_beyond_controller_limit(self):
        # A valid start/end pair can hide a large sideways jump mid-pulse.
        points = [self.origin, Position(.80, .06, .85), self.guard.goal(1.0)]
        with self.assertRaisesRegex(ValueError, "cross-track"):
            self.guard.trace(self.origin, self.guard.goal(2), points)

    def test_cross_track_is_relative_to_original_leg_and_checks_travel(self):
        start = Position(.15, .06, .25)
        current = self.guard.goal(.25)
        goal = self.guard.goal(2)
        points = [current, Position(.71, .06, .84), self.guard.goal(1.0)]
        with self.assertRaisesRegex(ValueError, "cross-track"):
            self.guard.trace(current, goal, points, leg_start=start)
        with self.assertRaisesRegex(ValueError, "travel"):
            self.guard.trace(current, goal, points, max_travel=.9)
        r = self.guard.trace(current, goal, [current, self.guard.goal(1.0)],
                             max_travel=.9, leg_start=start)
        self.assertAlmostEqual(r["pathXZ"], .75)
        self.assertGreater(r["maxCrossTrack"], .08)

    def test_trace_checks_every_sample_and_progress_and_before_pose(self):
        a,b,c = (self.guard.goal(s) for s in (0,.3,.6))
        goal = self.guard.goal(2)
        self.assertAlmostEqual(self.guard.trace(a,goal,[a,b,c])["progress"], .6)
        for rows in ([a], [], [a,b,a], [b,c], [a,Position(1,.06,.3),c], [a,b,c,b]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                self.guard.trace(a,goal,rows)


if __name__ == "__main__":
    unittest.main()
