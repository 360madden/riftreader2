"""Exact controls for support planes, switch coverage and the archived Watch strip."""
from fractions import Fraction as F
from itertools import combinations, pairwise
import math
from pathlib import Path
import random
import unittest

from scripts.verify_navigation_sweep import player_support_sweep, sweep
from scripts.waypoint_deck_planes import DeckPlanes, _at, height_knots


PARAMS = dict(reach=.550002, radial=math.nextafter(.01+math.hypot(2**-12, 2**-13), math.inf),
              round_y=2**-15, radius=.50)


def ridge():
    result = []
    for x, y, u, v in ((-2., -.2, 0., 0.), (0., 0., 2., -.3)):
        a, b, c, d = (x, y, -3.), (x, y, 3.), (u, v, -3.), (u, v, 3.)
        result.extend([(a, b, c), (b, d, c)])
    return result


def interpolate(knots, t):
    for (a, u), (b, v) in pairwise(knots):
        if a <= t <= b:
            return u+(v-u)*(t-a)/(b-a)
    raise AssertionError("profile does not cover parameter")


class PlaneTests(unittest.TestCase):
    def check_profile(self, groups, knots):
        # Exhaustive independent comparison. Between successive breakpoints
        # of either result both profiles are affine, so endpoints suffice.
        knots = [(F(t), F(y)) for t, y in knots]
        self.assertEqual((knots[0][0], knots[-1][0]), (0, 1))
        self.assertTrue(all(p[0] < q[0] for p, q in pairwise(knots)))
        groups = [[(F(a), F(b)) for a, b in lines] for lines in groups]
        times = {t for t, _ in knots}
        for (a, b), (u, v) in combinations([line for group in groups for line in group], 2):
            if (a-u)*(b-v) < 0:
                times.add((a-u)/(a-u+v-b))
        for t in times:
            expected = max(min(a+(b-a)*t for a, b in group) for group in groups)
            difference = interpolate(knots, t)-expected
            self.assertGreaterEqual(difference, 0)
            self.assertLess(float(difference), 1e-10)

    def test_hidden_interior_winner_and_breakpoints_rounding_to_the_same_time(self):
        for groups in ([[(1., 1.)], [(0., 4.), (4., 0.)]],
                       [[(1., 0.), (0., 1.), (.5, math.nextafter(.5, 0.))], [(.25, .25)]],
                       [[(3., 3.), (3., 3.)], [(1., 3.), (3., 1.)]],
                       [[(0., 1.), (1., -1.)]]):
            self.check_profile(groups, height_knots(groups))
        self.assertEqual(height_knots([[(1., 1.)], [(0., 4.), (4., 0.)]]),
                         ((0., 1.), (.25, 1.), (.5, 2.), (.75, 1.), (1., 1.)))

    def test_random_switches_against_all_rational_crossings(self):
        values = random.Random(31472)
        for _ in range(20):
            groups = [[(values.uniform(-5., 5.), values.uniform(-5., 5.)) for _ in range(3)] for _ in range(4)]
            self.check_profile(groups, height_knots(groups))

    def test_each_stored_plane_covers_its_finite_face_without_a_rounding_allowance(self):
        faces = ridge()
        model = DeckPlanes(faces, **PARAMS)
        reach, radial, dy, radius = map(F, PARAMS.values())
        for face, group in zip(faces, model.planes, strict=True):
            for coefficients in group:
                a, b, h = map(F, coefficients)
                g2 = a*a+b*b
                # Square twice to check the sum of both radicals exactly.
                p, q = reach**2*(1+g2), radial**2*g2
                for x, y, z in face:
                    delta = a*F(x)+b*F(z)+h-F(y)+radius-dy
                    self.assertGreater(delta, 0)
                    self.assertGreaterEqual(delta**2-p-q, 0)
                    self.assertGreaterEqual((delta**2-p-q)**2, 4*p*q)

    def test_ridge_clearance_needs_the_interior_switches_for_both_caps(self):
        faces = ridge()
        model = DeckPlanes(faces, **PARAMS)
        a, b = (-1., -90., .125), (1., 900., .125)
        knots = model.profile(a, b)
        groups = [[(F(h)-F(x)+F(z)/8, F(h)+F(x)+F(z)/8) for x, z, h in group] for group in model.planes]
        self.check_profile(groups, knots)
        self.assertEqual(knots[0][1], model.minimum(-1., .125))
        self.assertEqual(knots[-1][1], model.minimum(1., .125))
        track = [[-1+2*t, y, .125] for t, y in knots]
        for check in (sweep, player_support_sweep):
            errors = dict(horizontal_error=PARAMS["radial"], height_error=PARAMS["round_y"],
                          tracking_error=.050001, refine_disk=True)
            self.assertTrue(check(track, faces, **errors)["positiveSeparationProved"])
            self.assertFalse(check([track[0], track[-1]], faces, **errors)["positiveSeparationProved"])
        knots.clear()
        self.assertEqual(model.profile(a, b), model.profile((-1., 0., .125), (1., 0., .125)))
        h = model.minimum(0., .125)
        self.assertEqual(model.profile((0., 2., .125), (0., 3., .125)), [(0., h), (1., h)])

    def test_level_outer_edge_needs_no_perpendicular_grade_charge(self):
        triangle = [(-1., -.1, -1.), (0., 0., -1.), (0., 0., 1.)]
        planes = DeckPlanes([triangle], **PARAMS)
        expected = PARAMS["reach"]-PARAMS["radius"]+PARAMS["round_y"]
        self.assertAlmostEqual(planes.minimum(0., 0.), expected, places=14)
        sloped = [p for p in planes.planes[0] if p[0] or p[1]]
        self.assertGreater(min(_at(p, 0., 0.) for p in sloped), expected)

    def test_invalid_geometry_or_arguments_refused(self):
        for deck in ([], [[(0, 0, 0)]*3], [[(0, 0, 0), (1, 5, 0), (0, 0, 1)]]):
            with self.assertRaises(ValueError):
                DeckPlanes(deck, **PARAMS)
        for arg, value in (("radius", True), ("reach", .3), ("radial", -1.), ("round_y", math.nan)):
            with self.assertRaises(ValueError):
                DeckPlanes(ridge(), **dict(PARAMS, **{arg: value}))
        for groups in ([], [[]], [[(1., math.inf)]], [[(False, 1.)]], [[(1.,)]]):
            with self.assertRaises(ValueError):
                height_knots(groups)
        model = DeckPlanes(ridge(), **PARAMS)
        with self.assertRaises(ValueError):
            model.minimum(math.nan, 0.)
        with self.assertRaises(ValueError):
            model.profile([1., 0.], [2., 0.])


ROOT = Path(__file__).resolve().parents[1]/"artifacts"/"patch-recovery"/"patch-20261219-01"


@unittest.skipUnless((ROOT/"historical-support/recorded-02.json").is_file(), "optional LEGION archive")
class ArchivedPlanes(unittest.TestCase):
    def test_plane_and_grade_bounds_together_cover_all_observed_in_strip_heights(self):
        from scripts import waypoint_deck_observations as obs
        from scripts.waypoint_bridge_floor import strip_grade
        from scripts.waypoint_surface_profile import floor_sampler

        model = obs._read(ROOT/"livecheck-connect-02/west-plaza-model.json", obs.pins.MODEL)
        saved = obs._read(ROOT/"historical-support/recorded-02.json", obs.ROOTS)
        body, _ = obs.read_mesh(ROOT/"livecheck-archive-02/p0384-body02.obj", obs.pins.MESH)
        floor = [tuple(map(tuple, f)) for f in model["supports"]]
        keys = {tuple(sorted(f)) for f in body}
        indices = {i for i, f in enumerate(floor) if tuple(sorted(f)) in keys}
        self.assertEqual(len(indices), 76)
        bounds = [strip_grade(floor, indices, a, b, width=obs.course.WIDTH+obs.course.REACH,
                              padding=obs.course.PAD+obs.course.REACH) for a, b in obs.STRIPS]
        m = max(row["maximumSlope"] for row in bounds)
        offset = (.550002*math.hypot(1., m)+m*PARAMS["radial"]+PARAMS["round_y"]-.50)
        planes = DeckPlanes([floor[i] for i in sorted(indices)], **PARAMS)
        self.assertEqual(sum(map(len, planes.planes)), 759)
        raw = floor_sampler(floor, offset=0.)
        residuals = []
        for row in saved["results"].values():
            for sample in row["samples"]:
                x, y, z = sample["xyz"]
                if tuple(obs._strips(x, z)):
                    residuals.append((y-raw(x, z)-offset, y-planes.minimum(x, z)))
        # Exercise whole-segment culling on every strip, including the
        # long crossing where different faces win only in the interior.
        for a, b in obs.STRIPS:
            all_lines = [[(_at(p, *a), _at(p, *b)) for p in group] for group in planes.planes]
            expected = height_knots(all_lines)
            self.assertEqual(tuple(planes.profile((a[0], 0., a[1]), (b[0], 0., b[1]))), expected)
        self.assertEqual(len(residuals), 283)
        self.assertEqual(sum(a < 0 for a, _ in residuals), 76)
        self.assertEqual(sum(b < 0 for _, b in residuals), 25)
        self.assertAlmostEqual(min(map(max, residuals)), .00080970754)
