"""Adversarial bridge sections and optional pinned Watch geometry replay."""
from fractions import Fraction
import math
from pathlib import Path
import unittest

from scripts import waypoint_bridge_support_cut as support


def ramp(slope=.13):
    a, b, c, d = (-1., -slope, -1.), (-1., -slope, 1.), (1., slope, -1.), (1., slope, 1.)
    return [[a, b, c], [b, c, d]]


def check(deck, dx=.075, extra=()):
    keys = {support._key(face): i for i, face in enumerate(deck)}
    floor = support._prepare_floor(deck+list(extra), .06)
    return support.cut(floor, keys, 0, dx)


class SupportCutTests(unittest.TestCase):
    def test_uphill_witness_over_whole_slice_in_both_directions(self):
        for sign in (-1, 1):
            delta = .075*sign
            result = check(ramp(.13*sign), delta)
            self.assertEqual(result["zRange"], [-1., 1.])
            self.assertEqual(result["knots"], 4)
            self.assertTrue(result["mandatoryConflict"])
            self.assertEqual(result["horizontalShift"], .01*sign)
            expected = .13*.075+.020327+math.sqrt(.550001**2-.065**2)-.5
            self.assertAlmostEqual(result["minimumRequiredAboveDeck"], expected)
            self.assertLess(result["gapUpper"], -.011)

    def test_lower_sheet_does_not_mask_an_outside_candidate(self):
        lower = [(-1., -2., -.5), (1., -2., -.5), (1., -2., .5)]
        self.assertTrue(check(ramp(), extra=[lower])["mandatoryConflict"])
        side = [(x, y, z+5.) for x, y, z in lower]
        result = check(ramp(), extra=[side])
        self.assertTrue(result["wholeDeckWidthConflicts"])
        self.assertFalse(result["mandatoryConflict"])

    def test_even_a_tiny_competing_support_invalidates_the_proof(self):
        for y in (0., 1.e-9):
            island = [(-1., y, .44), (1., y, .44), (0., y, .440000001)]
            with self.assertRaisesRegex(ValueError, "another support"):
                check(ramp(), extra=[island])

    def test_hidden_interior_grade_reversal_can_defeat_the_chosen_witness(self):
        # The outer edges both rise by .13 per X. The central seam falls
        # just as fast. An endpoint-only width scan would miss this.
        deck = []
        for z in (-1., 0.):
            a, b, c, d = [(x, x*(.13 if w else -.13), w)
                          for x in (-.15, .15) for w in (z, z+1.)]
            deck.extend([[a, b, c], [b, c, d]])
        result = check(deck)
        self.assertGreater(result["knots"], 4)
        self.assertGreater(result["gapUpper"], 0.)
        self.assertFalse(result["mandatoryConflict"])

    def test_gap_in_second_section_or_invalid_step_is_not_a_proof(self):
        ledge = [(x*.01, y, z+3.) for x, y, z in ramp()[0]]
        ledge = [(x+.075, y, z) for x, y, z in ledge]
        with self.assertRaisesRegex(ValueError, "deck slice"):
            check(ramp()+[ledge])
        for step in (0, Fraction(1, 2)):
            with self.assertRaises(ValueError):
                check(ramp(), step)

    def test_probe_requires_an_interior_contact_and_independent_y(self):
        face = ramp()[0]
        first = support.probe([-.2, 0., -.2], face)
        second = support.probe([-.2, 4., -.2], face[::-1])
        self.assertEqual(first["rootThresholdY"], second["rootThresholdY"])
        expected = .020327+.13*.010+.55000101*math.hypot(1, .13)-.5
        self.assertAlmostEqual(first["requiredAboveDeck"], expected)
        self.assertAlmostEqual(first["tangent"]["shellGap"], 1e-8)
        with self.assertRaisesRegex(ValueError, "outside"):
            support.probe([1., 0., 5.], face)


ROOT = Path(__file__).resolve().parents[1]/"artifacts"/"patch-recovery"/"patch-20261219-01"


@unittest.skipUnless(all((ROOT/p).is_file() for p in (
                         "livecheck-connect-02/west-plaza-model.json",
                         "livecheck-archive-02/p0384-body02.obj",
                         "connect-watch-01/east-185-01/corridor-floor-union.obj")),
                     "optional local Watch archive unavailable")
class LocalSupportCutTests(unittest.TestCase):
    def test_archived_layers_keep_their_own_scope(self):
        result = support.review(ROOT)
        self.assertTrue(result["lateralBypassExcluded"] and result["STOP"])
        self.assertFalse(result["navigationQualified"] or result["executionEligible"]
                         or result["inputSent"] or result["worldCollisionVerified"]
                         or result["contactResponseVerified"])
        rows = result["cuts"]
        self.assertTrue(all(r["mandatoryConflict"] for r in rows["model"]))
        self.assertEqual([r["mandatoryConflict"] for r in rows["union"]],
                         [False, True, True, False])
        for r in rows["model"][::3]:
            self.assertGreater(r["minimumRequiredAboveDeck"], .07714)
            self.assertLess(r["gapUpper"], -.01178)
