"""Area-wide support bounds must not depend on chosen test lines."""
import math
import unittest

from scripts.waypoint_deck_proof import certify
from scripts.waypoint_deck_response import DeckResponse


def slope(h=.5):
    a, b, c, d = (-5., -h, -5.), (-5., -h, 5.), (5., h, -5.), (5., h, 5.)
    return [(a, b, c), (b, d, c)]


class ProofTests(unittest.TestCase):
    def setUp(self):
        self.deck = slope()
        self.model = DeckResponse(self.deck, [.100001], reach=.551)
        self.strip = [dict(originXZ=(-2., 0.), endXZ=(2., 0.))]

    def proof(self, **kw):
        return certify(self.model, self.deck, self.strip, width=1., padding=1., **kw)

    def test_held_drift_is_separate_from_rounding_and_proposal_errors(self):
        control = DeckResponse(self.deck, [.100001], reach=.551, finite=True)
        self.model = adjusted = DeckResponse(self.deck, [.100001], reach=.551, finite=True, held_drift=True)
        drift = 4*2**-14
        self.assertEqual(adjusted.held_drift_y, drift)
        self.assertEqual((adjusted.low, adjusted.half_band, adjusted.radial),
                         (control.low, control.half_band, control.radial))
        self.assertGreaterEqual(adjusted.vertical-adjusted.half_band, drift+2**-15)
        self.assertAlmostEqual(adjusted.maximum_rise-control.maximum_rise, drift)
        self.assertGreater(self.proof()["plannerGap"], 9e-7)
        # Reusing the old planes or paying only for binary32 must fail.
        adjusted.finite = control.finite
        with self.assertRaisesRegex(ValueError, "insufficient support"):
            self.proof()
        adjusted.vertical = control.vertical
        with self.assertRaisesRegex(ValueError, "insufficient vertical"):
            self.proof()
        with self.assertRaises(ValueError):
            DeckResponse(self.deck, [.100001], reach=.551, finite=True, held_drift=1)

    def test_both_caps_cover_whole_rectangle_and_finite_face_planes(self):
        planes = [[(.1, 0., self.model.offset)]]*2
        report = self.proof(local_planes=planes)
        self.assertEqual((report["localPlanes"], report["deckFaces"]), (2, 2))
        self.assertGreater(report["plannerGap"], 9e-7)
        self.assertGreater(report["playerGap"], .001)
        self.assertGreater(report["checkedReach"], .56)
        self.assertEqual(len(report["strips"]), 1)
        self.assertTrue(report["STOP"])
        self.assertFalse(report["executionEligible"] or report["worldCollisionVerified"])

    def test_one_incorrect_plane_is_unsafe_even_among_valid_alternatives(self):
        good = (.1, 0., self.model.offset)
        for bad in ((.1, 0., self.model.offset-2e-6), (.1, .001, self.model.offset),
                    (.1, 0., math.nan), (True, 0., 10.)):
            with self.subTest(plane=bad), self.assertRaises(ValueError):
                self.proof(local_planes=[[good], [good, bad]])
        for incomplete in ([], [[good]], [[good], []]):
            with self.assertRaises(ValueError):
                self.proof(local_planes=incomplete)

    def test_end_plane_and_global_height_checked_independently(self):
        self.model.offset -= .00001
        with self.assertRaises(ValueError):
            self.proof()
        self.model.offset += .00001
        self.model.ends[1] = (-.1, 0.)
        with self.assertRaises(ValueError):
            self.proof()

    def test_cannot_shrink_observation_disk_or_ignore_a_missing_strip_edge(self):
        self.model.radial = .01
        with self.assertRaises(ValueError):
            self.proof()
        self.setUp()
        self.strip[0]["endXZ"] = (3.45, 0.)
        with self.assertRaisesRegex(ValueError, "coverage"):
            self.proof()

    def test_wrong_sheet_or_understated_grade_rejected(self):
        self.model = DeckResponse(slope(.4), [.100001], reach=.551)
        with self.assertRaises(ValueError):
            self.proof()
        self.model = DeckResponse(self.deck, [.099], reach=.551)
        with self.assertRaisesRegex(ValueError, "slope"):
            self.proof()

    def test_trial_bank_must_cover_every_visible_terrain_face_within_reach(self):
        raised = [[(x, y+1., z) for x, y, z in face] for face in self.deck]
        for n in (1, 2):
            model = DeckResponse(self.deck, [.100001], reach=.551, finite=True, terrain=raised[:n])
            if n == 1:
                with self.assertRaisesRegex(ValueError, "visible terrain"):
                    certify(model, self.deck+raised, self.strip, width=1., padding=1.)
            else:
                proof = certify(model, self.deck+raised, self.strip, width=1., padding=1.)
                self.assertEqual((proof["deckFaces"], proof["terrainFaces"]), (2, 2))
                self.assertGreater(proof["plannerGap"], 9e-7)
                self.assertGreater(proof["localPlanes"], 0)
                self.assertGreater(model.apply(0., 1., 1.04, z=0.), 1.05)
