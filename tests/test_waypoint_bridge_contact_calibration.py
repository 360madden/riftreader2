import math
from pathlib import Path
import unittest

from scripts import waypoint_bridge_contact_calibration as calibration


def slope(grade=0):
    return [(-3., -3.*grade, -3.), (0., 0., 3.), (3., 3.*grade, -3.)]


class FloorContactTests(unittest.TestCase):
    def test_interior_contact_margin_is_radial(self):
        for face in (slope(.35), slope(.35)[::-1]):
            floor = calibration.FloorContact({9: face})
            for radius in (.25, .50):
                value, key, feature = floor(.1, 0., radius=radius, margin=.05)
                self.assertEqual((key, feature), (9, "face"))
                self.assertAlmostEqual(value, .035+(radius+.05)*math.hypot(1., .35)-radius)
                old = floor(.1, 0., radius=.50, margin=0)[0]+.060
                self.assertAlmostEqual(old, .035+.060+.50*(math.hypot(1., .35)-1))

    def test_crest_tangent_stays_on_finite_edge(self):
        near, far = (0., 0., -2.), (0., 0., 2.)
        deck = {31: [near, far, (-2., 0., 0.)], 32: [near, far, (2., -.6, 0.)]}
        for order in (deck, dict(reversed(list(deck.items())))):
            floor = calibration.FloorContact(order)
            value, _, kind = floor(.03, 0., radius=.50, margin=0.)
            self.assertEqual(kind, "edge")
            self.assertAlmostEqual(value, math.sqrt(.50**2-.03**2)-.50)
            self.assertLess(value, -.30*.03+.50*(math.hypot(1., .30)-1))
            # The adjacent flat facet within reach cannot stand in for direct XZ support.
            with self.assertRaisesRegex(ValueError, "unsupported"):
                calibration.FloorContact([deck[31]])(.03, 0., radius=.50)

    def test_higher_neighbor_vertex_and_missing_coverage(self):
        corner = [(0., .2, 0.), (0., .2, 1.), (1., .2, 0.)]
        floor = calibration.FloorContact([slope(), corner])
        y, key, feature = floor(-.1, -.1, radius=.25, margin=.05)
        self.assertEqual((key, feature), (1, "vertex"))
        self.assertAlmostEqual(y, .2+math.sqrt(.30**2-.02)-.25)
        with self.assertRaisesRegex(ValueError, "unsupported"):
            calibration.FloorContact([corner])(-1e-15, 0., radius=.25)

    def test_invalid_inputs_fail_closed(self):
        vertical = [(0., 0., 0.), (0., 1., 0.), (0., 0., 1.)]
        for faces in ([], [vertical], [slope(), slope(math.nan)], {-1: slope()}):
            with self.assertRaises(ValueError):
                calibration.FloorContact(faces)
        floor = calibration.FloorContact([slope()])
        for x, r, m in [(math.nan, .25, .05), (0., 0., .05), (0., True, .05),
                        (0., .50, -.001), (0., .25, math.inf)]:
            with self.assertRaises(ValueError):
                floor(x, 0., radius=r, margin=m)


ART = Path(__file__).resolve().parents[1]/"artifacts"
ROOT = ART/"patch-recovery"/"patch-20261219-01"
WORLD = ART.parents[1]/"RiftWorld"/"artifacts"


@unittest.skipUnless((WORLD/"watch-west-two-tile-terrain-20261127-r1").is_dir()
                     and (ROOT/"connect-alignment-01/alignment.json").is_file(), "optional LEGION archive unavailable")
class ArchivedCalibrationTests(unittest.TestCase):
    def test_held_positions_isolate_extrapolation_from_radius_effect(self):
        report = calibration.review(ROOT, WORLD)
        self.assertTrue(report["STOP"])
        for field in ("executionEligible", "contactResponseVerified", "worldCollisionVerified",
                      "inputSent", "navigationQualified"):
            self.assertFalse(report[field])
        self.assertEqual((report["legs"], report["heldXZ"], report["comparisonFaces"]), (24, 663, 13207))
        self.assertEqual((report["horizontalStress"], report["verticalStress"]), (.01, .020327))
        rows = report["observedMinusPredictedY"]
        self.assertAlmostEqual(rows["priorSecant"]["minimum"], -.0203262457288)
        self.assertAlmostEqual(rows["finiteOffset050"]["minimum"], -.0140009786272)
        worst = report["worstPriorSample"]
        self.assertEqual(worst["priorSecant"][1:], ("e6badff2-1#47", ("223/192", 204), "plane"))
        self.assertEqual(worst["finiteOffset050"][-1], "edge")
        self.assertAlmostEqual(worst["finiteOffset050"][0], -.004568264328)
        self.assertAlmostEqual(rows["tangent025"]["minimum"], .002356459541)
        self.assertEqual(rows["tangent025"]["nonpositive"], 0)
        self.assertAlmostEqual(rows["tangent050"]["minimum"], -.006308082573)
        self.assertEqual(rows["tangent050"]["nonpositive"], 40)
        self.assertEqual(rows["tangent050"]["nonpositiveByContactSurface"], {"223/192": 40})
