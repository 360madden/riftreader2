"""Offline regression for a near-limit approach with independent turn and walk stages."""
import math
import unittest
from unittest.mock import patch

from scripts import physical_waypoints as wp
from scripts import waypoint_turn_sweep as sweep
from scripts.waypoint_grade_pulse import grade_pulse_limit
from scripts.waypoint_heading import approach_plan


class GradedLane(sweep.LaneModel):
    """Use a uniform test grade and synthetic key releases, never a native adapter."""

    def __init__(self, slope):
        # LEGION stage-leg18a arrival shifted into guide 4, with the timing
        # profile of stage-leg05a W pulse 3 and stage-turn05 A pulse 3 delay.
        super().__init__(151.97739665, (5.85487828, 4.48115, .00034179), 16.99685, 0., 0.)
        self.x, self.z, self.slope = -.15581730, .13746435, slope

    def read(self):
        self.clock.sleep(self.read_seconds)
        point = wp.Position(self.x, -self.slope*self.z, self.z)
        return wp.Snapshot(point, self.bearing, self.clock.monotonic(), "simulated")


class ApproachReplayTests(unittest.TestCase):
    def replay(self, degrees):
        clock = sweep.Clock()
        self.enterContext(patch.object(wp, "time", clock))
        slope = math.tan(math.radians(degrees))
        model = GradedLane(slope)
        station = wp.Position(0., slope*2.6875, -2.6875)
        cap = grade_pulse_limit(dict(schema="rr2.local-corridor/1", host="LEGION",
                                     simulationOnly=True, STOP=True, modelPassed=True, inputSent=False,
                                     executionEligible=False, navigationQualified=False, worldCollisionVerified=False,
                                     centerlineMaxSlopeDegrees=degrees, terrainLipschitz=slope+1e-7,
                                     minimumObstacleXZ=.87, modeledFloorLowerBound=.028,
                                     marginRequired=.30, maxDiskHeightChange=.011, radial=.01, yError=.020327))
        stages = []
        for _ in range(2):
            before = model.read()
            budget = wp.TripBudget(clock.monotonic())
            plan = approach_plan(before.position, before.bearing, station, model.turn_rates(), forward_limit=cap)
            if plan["action"] == "face":
                _, actions = wp.align_heading(model, plan["heading"], before, clock, clock,
                                              budget, lambda _: None, focus=False)
            else:
                result = wp.run_leg(model, station.x, station.z, clock, reservation=clock, budget=budget,
                                    focus=False, face_waypoints=True, goal_y=station.y, lane_bearing=180.,
                                    maximum_pulse_ms=plan["maximumForwardMs"], arrival_bounds=sweep.BOUNDS)
                self.assertEqual(result["status"], "arrived")
                self.assertLessEqual(result["distance"], .29)
                actions = result["actions"]
            self.assertEqual(len(actions), budget.pulses)
            self.assertLessEqual(len(actions), 5)
            self.assertTrue(all("seedFeedback" in a for a in actions))
            stages.append([(a["keys"][0], a["holdMilliseconds"]) for a in actions])
            if plan["action"] == "walk":
                return cap, stages
        self.fail("approach never reached a walking stage")

    def test_steep_turn_reserves_all_five_forward_slots(self):
        cap, stages = self.replay(10.068273227496817)
        self.assertEqual(cap, 100)
        self.assertEqual(stages[0], [("a", 146)])
        self.assertEqual([k for k, _ in stages[1]], ["w"]*5)
        self.assertEqual([ms for _, ms in stages[1][:4]], [100]*4)
        self.assertLess(stages[1][-1][1], cap)

    def test_moderate_grade_keeps_turn_and_walk_together(self):
        cap, stages = self.replay(8.478760521576053)
        self.assertEqual(cap, 120)
        self.assertEqual(len(stages), 1)
        self.assertEqual(stages[0][0], ("a", 146))
        self.assertEqual([k for k, _ in stages[0][1:]], ["w"]*4)
        self.assertEqual(max(ms for k, ms in stages[0] if k == "w"), cap)
