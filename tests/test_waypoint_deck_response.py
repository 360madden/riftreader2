"""Unilateral floor response for the stopped Watch course only."""
import math
import unittest

from scripts.waypoint_bridge_transition import SHELL
from scripts.waypoint_deck_response import DeckResponse
from scripts.verify_navigation_sweep import sweep


def floor(a, b, u, v):
    p, q, r, s = (a, u, -5.), (a, u, 5.), (b, v, -5.), (b, v, 5.)
    return [(p, q, r), (r, q, s)]


class ResponseTests(unittest.TestCase):
    def test_only_low_simulated_feet_rise_and_untrusted_heights_stop(self):
        model = DeckResponse(floor(0, 8, 10, 10), [.14, .1], reach=.551)
        self.assertLess(model.maximum_rise, .020327)
        for x, free in ((4., 10.06), (4., 10.076), (-1., 10.044), (9., 10.044)):
            self.assertEqual(model.apply(x, 10., free), free)
        up = model.apply(4., 10., 10.04)
        self.assertGreater(up, 10.+SHELL)
        self.assertLess(up, 10.06)
        self.assertEqual(model.apply(4., 10., up), up)
        for bad in (10., 10.2, math.inf, math.nan, True):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                model.apply(4., 10., bad)

    def test_crossing_ridge_needs_the_interior_contact_knot_and_both_caps(self):
        deck = floor(-3., 0., -.30, 0.) + floor(0., 3., 0., -.30)
        model = DeckResponse(deck, [.100001], reach=.551)
        raw = [(-1., -.1, 0.), (0., 0., 0.), (1., -.1, 0.)]
        path = model.envelope(raw)
        self.assertFalse(sweep([path[0], path[-1]], deck, horizontal_error=.01,
                               height_error=model.half_band, tracking_error=SHELL)["positiveSeparationProved"])
        self.assertIn(0., [p[0] for p in path])
        proof = model.verify(path)
        self.assertGreater(proof["plannerGap"], 0)
        self.assertGreater(proof["playerGap"], 0)
        with self.assertRaisesRegex(ValueError, "shell"):
            model.verify([path[0], path[-1]])

    def test_vertical_uncertainty_preserved_and_x_support_plane_switches_between_vertices(self):
        deck = floor(0., 10., 0., 0.)
        model = DeckResponse(deck, [.13], reach=.551)
        self.assertGreater(model.half_band, .020327)
        path = model.envelope([(-2., 0., 0.), (12., 0., 0.)])
        self.assertGreater(len(path), 3)
        self.assertGreater(model.verify(path)["plannerGap"], 0)
        self.assertAlmostEqual(path[0][1]-model.half_band, model.low)
        self.assertAlmostEqual(path[-1][1], path[0][1])

    def test_unsafe_floor_proof_rejected_before_any_response(self):
        deck = floor(0., 8., 10., 10.)
        for slopes, reach in (([], .551), ([.31], .551), ([.146], .55), ([math.nan], .551),
                              ([True], .551), ([0.], False), ([.146], math.inf)):
            with self.subTest(slopes=slopes, reach=reach), self.assertRaises(ValueError):
                DeckResponse(deck, slopes, reach=reach)
        for faces in ([], [[(0., 0., 0.), (1., 1., 0.), (0., 1., 0.)]], floor(0., 8., 0., 8.)):
            with self.assertRaises(ValueError):
                DeckResponse(faces, [.146], reach=.551)
