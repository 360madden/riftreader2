"""Synthetic bridge geometry only. No controls or local assets."""
import math
import unittest

from scripts import waypoint_bridge_guide as guide


def strip(x0, y0, x1, y1, z0=-1., z1=1.):
    a, b = (x0, y0, z0), (x0, y0, z1)
    c, d = (x1, y1, z0), (x1, y1, z1)
    return [[a, b, c], [b, c, d]]


FLOOR = strip(-2., 0., 2., 0.)
POINTS = [[-1., .06, 0.], [1., .06, 0.]]
FAR = strip(-2., 5., 2., 5.)


def run(points=POINTS, deck=FLOOR, obstacles=FAR):
    return guide.plan(points, deck, deck, obstacles)


class BridgeGuideTests(unittest.TestCase):
    def test_flat_height_is_derived_from_shell_and_error(self):
        result = run()
        self.assertTrue(result["plannerShellClear"] and result["obstacleClear"])
        self.assertTrue(result["nominalClear"])
        self.assertFalse(result["nominalStressClear"])
        for _, y, _ in result["plannerXYZ"]:
            self.assertAlmostEqual(y, guide.SHELL+guide.Y+5.2e-7)
        self.assertTrue(result["STOP"] and result["simulationOnly"])
        for flag in ("executionEligible", "navigationQualified", "contactResponseVerified",
                     "worldCollisionVerified", "inputSent"):
            self.assertIs(result[flag], False)

    def test_plane_uses_radial_disk_and_grade_not_constant_lift(self):
        slope = .15
        ramp = strip(-2., -.30, 2., .30)
        result = run(deck=ramp)
        for x, y, _ in result["plannerXYZ"]:
            expected = x*slope+guide.Y+guide.XZ*slope+guide.R*math.hypot(1., slope)-.5
            self.assertAlmostEqual(y, expected)
        self.assertTrue(result["plannerShellClear"])

    def test_sparse_chord_across_crest_keeps_seam(self):
        deck = strip(-2., 0., 0., .2)+strip(0., .2, 2., 0.)
        result = run(deck=deck)
        self.assertLess(result["rawChordGap"], 0)
        self.assertGreater(result["nominalGap"], 0)
        self.assertTrue(result["plannerShellClear"])
        self.assertTrue(any(x == 0 and y > .26 for x, y, _ in result["plannerXYZ"]))

    def test_held_out_y_does_not_move_planner_or_hide_misses(self):
        points = [[.25, y, 0.] for y in (.07, .049, .10)]
        result = run(points)
        self.assertEqual(result["plannerXYZ"], run([[.25, .06, 0.]]*3)["plannerXYZ"])
        self.assertEqual(result["samples"], 3)
        self.assertEqual(result["outsideBand"], [1, 2])
        self.assertEqual([w["index"] for w in result["sourceXZConflicts"]], [1])
        self.assertEqual(result["sourceXZConflicts"][0]["shiftXYZ"][1], 0)

    def test_unsupported_or_high_neighbor_cannot_supply_width(self):
        partial = strip(-2., 0., 2., 0., z1=.005)
        for deck in (partial, partial+strip(-2., 1., 2., 1., z0=.005)):
            with self.assertRaisesRegex(ValueError, "footprint"):
                run(deck=deck)

    def test_missing_middle_and_steep_grade_rejected(self):
        with self.assertRaisesRegex(ValueError, "unsupported"):
            run(deck=strip(-2., 0., -.1, 0.)+strip(.1, 0., 2., 0.))
        with self.assertRaisesRegex(ValueError, "steep"):
            run(deck=strip(-2., -2., 2., 2.))

    def test_intermediate_wall_and_ceiling_remain_obstacles(self):
        wall = [[(0., 0., -1.), (0., 0., 1.), (0., 2., -1.)]]
        for obstacle in (wall, strip(-2., 2.25, 2., 2.25)):
            result = run(obstacles=obstacle)
            self.assertTrue(result["plannerShellClear"])
            self.assertFalse(result["obstacleClear"])

    def test_obstacle_margin_counts_horizontal_uncertainty(self):
        for z, clear in ((.91, False), (.911, True)):
            wall = [[(-2., 0., z), (2., 0., z), (0., 3., z)]]
            self.assertEqual(run(obstacles=wall)["obstacleClear"], clear)

    def test_malformed_and_empty_inputs(self):
        for points in ([], POINTS[:1], [[0., 1., math.nan]]*2):
            with self.assertRaises(ValueError):
                run(points)
        with self.assertRaises(ValueError):
            run(obstacles=[])
        with self.assertRaisesRegex(ValueError, "selected deck"):
            guide.plan(POINTS, FLOOR, FAR, FAR)
