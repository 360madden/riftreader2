"""Offline seam examples. Geometry is synthetic and never authorizes movement."""
import math
import unittest

from scripts import waypoint_bridge_transition as bridge


class BridgeTransitionTests(unittest.TestCase):
    def setUp(self):
        self.left = [-.1, .049, 0.]
        self.right = [.1, .049, 0.]
        self.deck = [[(i, -.1, 0), (0, 0, -1), (0, 0, 1)] for i in (-1, 1)]
        self.obstacles = [[(x, 10, z) for x, _, z in self.deck[0]]]

    def check(self):
        return bridge.transition(self.left, self.right, self.deck, [7, 8], self.obstacles)

    def test_clear_endpoints_with_true_chord_overlap(self):
        result = self.check()
        self.assertFalse(result["endpointConflict"])
        self.assertTrue(all(p["separated"] for p in result["endpoints"]))
        witness = result["nominalWitness"]
        self.assertEqual(witness["segmentParameter"], .5)
        self.assertEqual(witness["edgePoint"], [0., 0., 0.])
        self.assertAlmostEqual(witness["requiredRiseAtWitness"], .001001)
        self.assertAlmostEqual(witness["gap"], -.001001)
        self.assertFalse(result["nominal"]["separated"])
        self.assertTrue(result["bentHorizontal"]["separated"])
        self.assertFalse(result["bentCombined"]["separated"])
        self.assertFalse(result["combined"]["separated"])
        self.assertLess(result["sufficientPeakXZOnly"], result["peakBend"])
        self.assertGreater(result["sufficientPeakXZOnly"], witness["requiredRiseAtWitness"])
        self.assertTrue(result["strictObstacleMarginProved"])
        self.assertEqual(result["xyz"], [self.left, self.right])

    def test_witness_cannot_spend_vertical_error_or_exceed_radial_disk(self):
        self.left[1] += .002
        self.right[1] += .002
        self.assertIsNone(bridge.edge_witness(self.left, self.right, self.deck[0], bridge.XZ))
        self.left[1] -= .004
        hit = bridge.edge_witness(self.left, self.right, self.deck[0], bridge.XZ)
        self.assertLessEqual(math.hypot(*hit["shiftXYZ"]), bridge.XZ)
        self.assertEqual(hit["shiftXYZ"][1], 0)
        self.assertLess(hit["gap"], 0)

    def test_clear_path_is_not_flagged(self):
        self.left[1] = self.right[1] = .065
        self.assertIsNone(self.check())

    def test_endpoints_are_never_repaired(self):
        self.left[1] = .039
        result = self.check()
        self.assertTrue(result["endpointConflict"])
        self.assertNotIn("bends", result)

    def test_excess_bend_has_no_sufficient_peak_claim(self):
        self.left[0], self.right[0] = -.2, .2
        result = self.check()
        self.assertGreater(result["peakBend"], bridge.MAX_BEND)
        self.assertFalse(result["withinBendBudget"])
        self.assertNotIn("sufficientPeakXZOnly", result)

    def test_other_faces_keep_distinct_margin_and_shell(self):
        self.obstacles = [[(x, 2.25, z) for x, _, z in self.deck[0]]]
        result = self.check()
        self.assertTrue(result["bentHorizontal"]["separated"])
        self.assertFalse(result["strictObstacleMarginProved"])
        self.assertLess(result["obstacleGap"], .30)
        self.assertNotIn("sufficientPeakXZOnly", result)

    def test_missing_floor_is_never_interpolated(self):
        with self.assertRaisesRegex(ValueError, "unsupported"):
            bridge._bend(self.left, self.right, self.deck[:1])

    def test_different_upper_sheet_is_not_assumed_to_be_the_deck(self):
        upper = [(-1, .02, -1), (1, .02, -1), (0, .02, 1)]
        boxes = [(-1, 1, -1, 1, f) for f in self.deck+[upper]]
        with self.assertRaisesRegex(ValueError, "upper surface"):
            bridge._bend(self.left, self.right, self.deck, boxes)

    def test_holdout_does_not_fit_hidden_height(self):
        before = dict(index=4, xyz=self.left, supportFace=7)
        after = dict(index=6, xyz=self.right, supportFace=8)
        middle = dict(index=5, xyz=[0., .060, 0.], supportFace=8)
        good = bridge.holdout(before, middle, after, self.deck)
        self.assertAlmostEqual(good["modeledBend"], .010)
        self.assertAlmostEqual(good["observedMinusModeled"], .001)
        middle["xyz"][1] = .048
        bad = bridge.holdout(before, middle, after, self.deck)
        self.assertEqual(bad["modeledBend"], good["modeledBend"])
        self.assertLess(bad["observedBend"], 0)
        for k, v in (("index", 8), ("xyz", [0, .040, .011]), ("xyz", [.2, .06, 0.])):
            self.assertIsNone(bridge.holdout(before, dict(middle, **{k: v}), after, self.deck))


if __name__ == "__main__":
    unittest.main()
