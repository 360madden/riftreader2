"""Unilateral floor response for the stopped Watch course only."""
import math
import struct
import unittest

from scripts.waypoint_bridge_transition import SHELL
from scripts.waypoint_deck_response import DeckResponse, DeckStep
from scripts.verify_navigation_sweep import sweep


def floor(a, b, u, v):
    p, q, r, s = (a, u, -5.), (a, u, 5.), (b, v, -5.), (b, v, 5.)
    return [(p, q, r), (r, q, s)]


class ResponseTests(unittest.TestCase):
    def test_finite_footprint_retains_low_flat_samples_and_splits_near_a_ramp(self):
        deck = floor(-4., 0., 0., 0.) + floor(0., 4., 0., .56)
        control = DeckResponse(deck, [.140001], reach=.551)
        model = DeckResponse(deck, [.140001], reach=.551, finite=True)
        self.assertGreater(control.apply(-1., 0., .054), .054)
        self.assertEqual(model.apply(-1., 0., .054, z=0.), .054)
        with self.assertRaises(ValueError):
            model.apply(-1., 0., .054)
        line = [(-1., 0., 0.), (0., 0., 0.), (1., .14, 0.)]
        path = model.envelope(line)
        self.assertGreater(len(path), 3)
        self.assertTrue(any(-.1 < p[0] < 0 for p in path))
        self.assertGreater(model.verify(path)["plannerGap"], 0.)
        for a, b in zip(path, path[1:]):
            for i in range(21):
                x, y, z = (p+(q-p)*i/20 for p, q in zip(a, b))
                raw = max(0., x*.14)
                bound = model.apply(x, raw, raw+model.low, z=z)
                self.assertAlmostEqual(y-model.half_band, bound, places=9)
                self.assertLessEqual(bound, control.apply(x, raw, raw+control.low)+1e-12)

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

    def test_unobserved_ridge_is_inserted_without_rewriting_the_three_samples(self):
        faces = floor(-2., 0., -.2, 0.) + floor(0., 2., 0., -.2)
        response = DeckResponse(faces, [.100001], reach=.551)
        step = DeckStep(response, faces)
        raw = [(x, response.offset-.1*abs(x), 0.) for x in (-.3, -.1, .1)]
        saved = list(raw)
        resolved, stats = step.resolve(raw)
        self.assertEqual(raw, saved)
        self.assertEqual([p for p in resolved if p in raw], raw)
        self.assertIn([0., response.offset, 0.], resolved)
        self.assertAlmostEqual(stats["rise"], .01)
        self.assertLess(stats["straightGap"], 0.)
        self.assertGreater(stats["plannerGap"], 0.)
        self.assertGreater(stats["playerGap"], 0.)
        self.assertEqual(stats["segments"], len(resolved)-1)

    def test_step_rejects_bad_samples_and_excessive_interior_rise(self):
        faces = floor(-2., 0., -.2, 0.) + floor(0., 2., 0., -.2)
        response = DeckResponse(faces, [.100001], reach=.551)
        step = DeckStep(response, faces)
        a = (-.1, response.offset-.01, 0.)
        with self.assertRaisesRegex(ValueError, "sample"):
            step.resolve([a, (.1, response.offset-.011, 0.)])
        with self.assertRaisesRegex(ValueError, "rise"):
            step.resolve([(-.4, response.offset-.04, 0.), (.4, response.offset-.04, 0.)])
        with self.assertRaises(ValueError):
            step.resolve([a, a])
        with self.assertRaises(ValueError):
            step.resolve([a, (.1, math.nan, 0.)])

    def test_step_proof_covers_the_full_sample_comparison_tolerance(self):
        faces = floor(-2., 2., 0., 0.)
        model = DeckResponse(faces, [0.], reach=.551)
        raw = [(.1, 0., 0.), (.2, 0., 0.)]
        simple = model.verify(model.envelope(raw))
        points = [(x, model.offset-9e-10, z) for x, _, z in raw]
        resolved, proof = DeckStep(model, faces).resolve(points)
        self.assertEqual(resolved, points)
        for key in ("plannerGap", "playerGap"):
            self.assertGreater(proof[key], 0.)
            self.assertGreater(simple[key]-proof[key], 9e-10)
        with self.assertRaisesRegex(ValueError, "sample"):
            DeckStep(model, faces).resolve([(x, y-3e-10, z) for x, y, z in points])

    def test_single_precision_rounding_after_resolution_preserves_both_budgets(self):
        faces = floor(7220., 7228., 871.7, 872.86)
        model = DeckResponse(faces, [.145001], reach=.551)
        self.assertGreater(model.offset, .05727)
        self.assertGreater(model.radial, .01)
        self.assertLess(model.maximum_rise, .020327)
        line = [(7221., 871.845, .1), (7226., 872.57, .2)]
        band = model.envelope(line)
        single = [struct.unpack("<3f", struct.pack("<3f", *p)) for p in band]
        proof = model.verify(band)
        direct = sweep(single, faces, horizontal_error=.01, height_error=model.half_band,
                       tracking_error=SHELL)
        self.assertTrue(direct["positiveSeparationProved"])
        self.assertGreater(proof["plannerGap"], 0.)
        self.assertLessEqual(proof["plannerGap"], direct["approximateLowerBound"])
        for key, limit in enumerate((8192., 1024., 4096.)):
            bad = list(band[0])
            bad[key] = limit
            with self.assertRaisesRegex(ValueError, "rounding"):
                model.verify([bad, band[1]])
