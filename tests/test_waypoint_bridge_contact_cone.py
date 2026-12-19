"""Synthetic face, edge, vertex, seam and off-axis controls. No game data."""
from contextlib import redirect_stderr
from io import StringIO
import math
import unittest

from scripts import waypoint_bridge_contact_cone as cone

FLAT = [(-1., 0., -1.), (1., 0., -1.), (0., 0., 1.)]
POINT = (0., .06, 0.)
R = .5+cone.SHELL


def wall(x):
    return [(x, 0., -1.), (x, 0., 1.), (x, 2., 0.)]


class ContactConeTests(unittest.TestCase):
    def test_observed_foot_contact_and_separate_tall_obstacle_guard(self):
        points = [POINT, POINT]
        boxes = dict(bounds=[[(5., 2., -1.), (6., 3., 1.)]])
        def check(face=FLAT, item=wall(1.), supplied=boxes):
            return cone.assess_player(points, [face], [409], [item], supplied)

        case = check()
        self.assertEqual(case["contactClass"], "possible-upward-shell-contact")
        self.assertTrue(case["obstacleClear"] and case["nominal"]["clear"] and case["radial"]["clear"])
        self.assertEqual(case["combined"]["meshFace"], 409)
        self.assertFalse(case["shellClear"])
        # Wider lateral clearance still applies. Also reject an overhang
        # that the old 1.8-high player would have cleared.
        overhead = [(x, 2.55, z) for x, _, z in FLAT]
        over_box = dict(bounds=[[(0., 2.55, 0.), (1., 2.75, 1.)]])
        for row in (check(item=wall(.9)), check(item=overhead), check(supplied=over_box)):
            self.assertEqual(row["contactClass"], "obstacle-margin-unresolved")
            self.assertFalse(row["obstacleClear"])
        self.assertEqual(check(face=wall(.29))["contactClass"], "direction-unresolved")
        self.assertEqual(check(face=wall(.25))["contactClass"], "bare-deck-unresolved")
        self.assertEqual(check(face=wall(4.))["contactClass"], "separated-from-supplied-geometry")
        for bad in ({}, {"empty": []}):
            with self.assertRaises(ValueError):
                check(supplied=bad)

    def test_measured_capsule_does_not_dismiss_high_lateral_contact(self):
        high = [(0., 2., -.1), (0., 2., .1), (0., 2.25, 0.)]
        self.assertEqual(cone.classify([POINT, POINT], [high])["separate"], 1)
        for face in (high, wall(.25)):
            result = cone.classify([POINT, POINT], [face], player_1182=True)
            self.assertEqual(result["unresolved"], 1)
        floor = cone.classify([POINT, POINT], [FLAT], player_1182=True)
        self.assertEqual(floor["facePlane"], 1)
        with self.assertRaises(ValueError):
            cone.classify([POINT, POINT], [FLAT], player_1182=1)

    def test_tangent_height_is_independent_of_observed_y_and_winding(self):
        slope = .15
        face = [(x, x*slope, z) for x, _, z in FLAT]
        expected = R*math.hypot(1., slope)-.5
        for f in (face, face[::-1]):
            for y in (-100., 5.):
                level, kind = cone.tangent([0., y, 0.], f, R)
                self.assertEqual(kind, "face")
                self.assertAlmostEqual(level, expected)

    def test_exterior_edge_and_corner(self):
        f = [(0., 0., 0.), (0., 0., 2.), (2., 0., 0.)]
        for p, feature, offset in (([-.1, 4., .5], "edge", .1),
                                    ([-.1, 3., -.2], "vertex", math.hypot(.1, .2))):
            height, kind = cone.tangent(p, f, R)
            self.assertEqual(kind, feature)
            self.assertAlmostEqual(height, math.sqrt(R*R-offset*offset)-.5)
        self.assertIsNone(cone.tangent([-2., 0., 1.], f, R))

    def test_sloping_edge_tangency_is_along_edge(self):
        f = [(0., 0., -1.), (0., .2, 1.), (2., 0., 0.)]
        height, kind = cone.tangent([-.3, 0., 0.], f, R)
        self.assertEqual(kind, "edge")
        self.assertAlmostEqual(height, .1+math.sqrt(R*R-.09)*math.hypot(1., .1)-.5)

    def test_seam_feature_can_differ_from_vertical_face(self):
        low = [(0., 0., -1.), (0., 0., 1.), (-1., 0., 0.)]
        rising = [(0., 0., -1.), (1., .2, 0.), (0., 0., 1.)]
        r = cone.residuals([dict(xyz=[-.01, .06, 0.], supportFace=8)], [low, rising], [8, 9])
        self.assertEqual(r["differentFromVerticalFace"], 1)
        self.assertEqual(r["features"], {"face": 1})
        self.assertAlmostEqual(r["minObservedMinusTangent"], .06+.002+.5-R*math.hypot(1., .2))

    def test_cone_never_clears_shell_or_relaxes_obstacle_test(self):
        points = [POINT, POINT]
        report = cone.assess(points, [FLAT], [wall(1.)])
        self.assertTrue(report["coneProved"] and report["coreClear"] and report["obstacleClear"])
        self.assertFalse(report["shellClear"])
        self.assertFalse(cone.assess(points, [FLAT], [wall(.89)])["obstacleClear"])

    def test_endpoint_tilt_rejects_possible_lateral_contact_even_on_flat_face(self):
        for angle in (30., 31., 40.):
            x = cone.XZ+R*math.sin(math.radians(angle))
            y = POINT[1]+.5-cone.Y-R*math.cos(math.radians(angle))
            face = [(x, y, -.1), (x, y, .1), (x+.2, y, 0.)]
            result = cone.classify([POINT, POINT], [face])
            self.assertEqual(result["unresolved"], 1, angle)

    def test_full_chord_includes_middle_and_both_directions(self):
        a, b = (-2., .06, 0.), (2., .06, 0.)
        for points in ([a, b], [b, a]):
            result = cone.classify(points, [wall(0), wall(5), FLAT])
            self.assertEqual(sum(result.values()), 3)
            self.assertEqual(result["unresolved"], 1)
            self.assertEqual(result["outsideXZ"], 1)
            self.assertEqual(result["facePlane"], 1)

    def test_seam_plane_extension_and_corner_need_separate_proofs(self):
        # Extending this slope beyond its vertex would incorrectly place the
        # right endpoint too close to prove the cone with the face normal.
        seam = [(-1., -.1, -1.), (0., 0., 0.), (-1., -.1, 1.)]
        points = [(-1., .06, 0.), (1., .06, 0.)]
        self.assertEqual(cone.classify(points, [seam])["alternatePlane"], 1)
        # The corner survives the XZ box test but misses the actual disk.
        wall_corner = [(.5, 1., .5), (.5, 2., .5), (.5, 2., 1.)]
        self.assertEqual(cone.classify([POINT]*2, [wall_corner])["separate"], 1)

    def test_missing_or_invalid_evidence_refused(self):
        with self.assertRaises(ValueError):
            cone.classify([POINT, POINT], [])
        with self.assertRaises(ValueError):
            cone.classify([POINT, [math.nan, .1, 0.]], [FLAT])
        with redirect_stderr(StringIO()):
            self.assertEqual(cone.main(["missing"]*5), 2)
