"""Synthetic offline checks of the continuous upright capsule bound."""
import hashlib
import json
import math
from pathlib import Path
import tempfile
import unittest

from scripts.verify_navigation_sweep import player_support_sweep, sweep, verify


def wall(x):
    return [(x, -4, -4), (x, 6, -4), (x, 1, 6)]


class SweepTests(unittest.TestCase):
    def test_disk_axis_refines_a_near_vertex_on_the_exit_ramp(self):
        # A lateral disk shifts the closest point off the ordinary
        # vertex-to-edge perpendicular. Independent FCL witness on LEGION.
        path = [[7340.307191175421, 872.3454366494839, 3050.9962342125987],
                [7340.504761931719, 872.317025465049, 3050.999230106116]]
        face = [(7340.149819925116, 872.101159453392, 3044.697578299418),
                (7336.152586348032, 872.6146225705743, 3044.9259586640164),
                (7340.236388213842, 872.2742724716663, 3050.981826830521)]
        errors = dict(horizontal_error=.01, height_error=.024422659909025497, tracking_error=.050001)
        self.assertFalse(sweep(path, [face], **errors)["positiveSeparationProved"])
        for pts in (path, path[::-1]):
            for triangle in (face, face[::-1]):
                row = sweep(pts, [triangle], **errors, refine_disk=True)
                self.assertTrue(row["positiveSeparationProved"])
                self.assertGreater(row["approximateLowerBound"], 1.7e-6)
                self.assertLessEqual(row["approximateLowerBound"], 1.819e-6)
                self.assertFalse(row["suppliedSurfaceMarginProved"])
        # An initially positive but sub-guard projection can still conceal
        # almost all of the actual separation at the same vertex.
        barely = [(x, y+4e-7, z) for x, y, z in path]
        first = sweep(barely, [face], **errors)["approximateLowerBound"]
        self.assertTrue(0 < first < 1e-7)
        self.assertGreater(sweep(barely, [face], **errors, refine_disk=True)["approximateLowerBound"], 2e-6)
        lower = [(x, y-.000002, z) for x, y, z in path]
        self.assertFalse(sweep(lower, [face], **errors, refine_disk=True)["positiveSeparationProved"])
        with self.assertRaises(ValueError):
            sweep(path, [face], **errors, refine_disk=1)

    def test_disk_axis_retains_strict_contact_and_lateral_uncertainty(self):
        for x, separate in ((.56, False), (.56000001, False), (.560001, True)):
            row = sweep([(0., 0., 0.), (0., 1., 0.)], [wall(x)], horizontal_error=.01,
                        tracking_error=.05, refine_disk=True)
            self.assertIs(row["positiveSeparationProved"], separate)
            self.assertFalse(row["suppliedSurfaceMarginProved"])

    def test_1182_height_is_not_the_short_planner_spine(self):
        path = [(0., 0., 0.)]*2
        def ceiling(y):
            return [(-3., y, -3.), (3., y, -3.), (0., y, 4.)]
        for y, separated in ((0., False), (-.0001, True), (2.2, False), (2.20001, True)):
            with self.subTest(y=y):
                result = player_support_sweep(path, [ceiling(y)], horizontal_error=0.,
                                              height_error=0., tracking_error=0.)
                self.assertIs(result["positiveSeparationProved"], separated)
                self.assertEqual((result["radius"], result["totalHeight"]), (.25, 2.200000047683716))
                self.assertTrue(result["STOP"])
                self.assertFalse(result["executionEligible"])
        self.assertTrue(sweep(path, [ceiling(2.2)])["suppliedSurfaceMarginProved"])
        self.assertEqual(sweep(path, [ceiling(2.2)])["totalHeight"], 1.8)

    def test_1182_radius_keeps_uncertainty_and_does_not_relax_planner(self):
        path = [(0., .055, 0.)]*2
        floor = [(-3., 0., -3.), (3., 0., -3.), (0., 0., 4.)]
        def observed(triangle, x=0., y=0.):
            return player_support_sweep(path, [triangle], horizontal_error=x, height_error=y,
                                        tracking_error=.050001)
        self.assertFalse(observed(wall(.30))["positiveSeparationProved"])
        self.assertTrue(observed(wall(.31))["positiveSeparationProved"])
        self.assertFalse(observed(wall(.31), .01)["positiveSeparationProved"])
        self.assertTrue(observed(floor)["positiveSeparationProved"])
        self.assertFalse(observed(floor, .01, .020327)["positiveSeparationProved"])
        self.assertFalse(sweep(path, [wall(.31)])["positiveSeparationProved"])
        self.assertFalse(observed(wall(.60))["suppliedSurfaceMarginProved"])

    def test_thin_wall_between_clear_samples(self):
        a, b = (-2, 0, 0), (2, 0, 0)
        for point in (a, b):
            self.assertTrue(sweep([point, point], [wall(0)])["suppliedSurfaceMarginProved"])
        report = sweep([a, a, b], [wall(8), wall(0)])
        self.assertEqual(report["firstUnresolved"], {"segment": 1, "face": 1})
        self.assertEqual(report["unresolvedPairs"], 1)
        self.assertFalse(report["suppliedSurfaceMarginProved"])

    def test_all_close_faces_and_positive_separation_are_independent(self):
        path = [(0, 0, 0), (0, 0, 1), (0, 0, 0)]
        result = sweep(path, [wall(4), wall(.71), wall(.9), wall(-.7)])
        self.assertEqual(result["unresolvedFaceIndices"], [1, 3])
        self.assertEqual(result["unresolvedPairs"], 4)
        self.assertTrue(result["positiveSeparationProved"])
        self.assertFalse(result["suppliedSurfaceMarginProved"])
        self.assertFalse(sweep(path, [wall(.5)])["positiveSeparationProved"])
        self.assertFalse(sweep(path, [wall(.7)], tracking_error=.2)["positiveSeparationProved"])
        self.assertTrue(sweep(path, [wall(.7)], tracking_error=.19)["positiveSeparationProved"])

    def test_y_up_spine_and_strict_margin(self):
        path = [(0, 0, 0), (1, 0, 0)]
        def floor(y):
            return [(-5, y, -4), (5, y, -4), (0, y, 6)]
        for height, ok in ((-.25, False), (-.5, True), (2, False), (2.25, True)):
            self.assertEqual(sweep(path, [floor(height)])["suppliedSurfaceMarginProved"], ok)
        # Exact 3-4-5 normal: plane 3x + 4z = 4 is exactly 0.8 away.
        face = [(0, -5, 1), (0, 6, 1), (4, 1, -2)]
        for x, ok in ((0, False), (-1e-6, True), (1e-14, False)):
            report = sweep([(x, 0, 0)]*2, [face])
            self.assertEqual(report["suppliedSurfaceMarginProved"], ok)

    def test_decimal_margin_rounded_outward(self):
        for x in (0, 7212):
            report = sweep([(x, 0, 0)]*2, [wall(x + .8)])
            self.assertFalse(report["suppliedSurfaceMarginProved"])

    def test_error_envelopes_are_additive_and_directional(self):
        path = [(0, 0, 0), (0, 0, 1)]
        ceiling = [(-5, 2.125, -5), (5, 2.125, -5), (0, 2.125, 6)]
        self.assertTrue(sweep(path, [ceiling], height_error=.02)["suppliedSurfaceMarginProved"])
        report = sweep(path, [ceiling], height_error=.02, tracking_error=.01)
        self.assertFalse(report["suppliedSurfaceMarginProved"])
        self.assertAlmostEqual(report["approximateLowerBound"], .295, places=6)
        self.assertTrue(sweep(path, [wall(.81)], height_error=.2)["suppliedSurfaceMarginProved"])
        self.assertFalse(sweep(path, [wall(.81)], tracking_error=.02)["suppliedSurfaceMarginProved"])
        for value in (True, -1, math.inf, math.nan):
            for key in ("horizontal_error", "height_error", "tracking_error"):
                with self.assertRaises(ValueError):
                    sweep(path, [ceiling], **{key: value})

    def test_joint_horizontal_and_vertical_error(self):
        path = [(0, 0, 0), (0, 0, 1)]
        errors = dict(horizontal_error=.010, height_error=.020326)
        ceiling = [(-5, 2.125, -5), (5, 2.125, -5), (0, 2.125, 6)]
        # Horizontal error cannot consume height under a flat ceiling.
        result = sweep(path, [ceiling], **errors)
        self.assertTrue(result["suppliedSurfaceMarginProved"])
        self.assertAlmostEqual(result["approximateLowerBound"], .304674, places=6)
        self.assertFalse(sweep(path, [ceiling], tracking_error=.005, **errors)["suppliedSurfaceMarginProved"])
        self.assertFalse(sweep(path, [wall(.81)], **errors)["suppliedSurfaceMarginProved"])

        # Each uncertainty alone passes. Together they put a point within
        # 0.8 of the spine as the sweep crosses the middle of this segment.
        point = [(.58, -.08, .5)] * 3
        for key, value in errors.items():
            self.assertTrue(sweep(path, [point], **{key: value})["suppliedSurfaceMarginProved"])
        self.assertLess(math.hypot(.58-.01, .58-.020326), .8)
        self.assertFalse(sweep(path, [point], **errors)["suppliedSurfaceMarginProved"])

    def test_xz_uncertainty_is_radial_on_an_oblique_wall(self):
        face = [(0, -5, 1), (0, 6, 1), (4, 1, -2)]
        for extra, ok in ((.01, False), (.011, True)):
            path = [(-.6*extra, 0, -.8*extra)]*2
            result = sweep(path, [face], horizontal_error=.01, height_error=.02)
            self.assertEqual(result["suppliedSurfaceMarginProved"], ok)
            self.assertAlmostEqual(result["approximateLowerBound"], .29+extra, places=6)

    def test_vertical_segment_and_degenerate_face(self):
        point = [(0, 2.5, 0)]*3
        self.assertFalse(sweep([(0, 0, 0), (0, 4, 0)], [point])["suppliedSurfaceMarginProved"])
        self.assertTrue(sweep([(0, 0, 0)]*2, [point])["suppliedSurfaceMarginProved"])

    def test_rounded_corner_and_sloped_path(self):
        # Both coordinate gaps are below 0.8, but the nearest vertical
        # edge is more than 0.8 away throughout the climb.
        edge = [(.6, -2, .6), (.6, 5, .6), (1, 0, 1)]
        report = sweep([(-1, 0, 0), (0, 1, 0)], [edge])
        self.assertTrue(report["suppliedSurfaceMarginProved"])
        self.assertAlmostEqual(report["approximateLowerBound"], math.hypot(.6, .6)-.5)
        self.assertFalse(report["navigationQualified"])
        self.assertFalse(report["executionEligible"])
        self.assertTrue(report["STOP"])

    def test_invalid_geometry(self):
        for bad in (True, math.inf, math.nan, 1e12):
            with self.assertRaises(ValueError):
                sweep([(0, 0, 0), (1, bad, 0)], [wall(0)])
        for points, faces in (([(0, 0, 0)], [wall(1)]), ([(0, 0, 0)]*2, []),
                              ([(0, 0, 0)]*2, [wall(0)[:2]])):
            with self.assertRaises(ValueError):
                sweep(points, faces)

    def test_bound_artifacts(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "path.json"
            obj = Path(directory) / "source.obj"
            mesh = b"v 4 0 0\nv 4 1 0\nv 4 0 1\nf 1 2 3\n"
            obj.write_bytes(mesh)
            digest = hashlib.sha256(mesh).hexdigest()
            sim = dict(simulationOnly=True, inputSent=False, executionEligible=False,
                       pointsXYZ=[[0, 0, 0], [1, 0, 0]])
            path.write_text(json.dumps(sim))
            result = verify(path, obj, digest)
            self.assertEqual(result["pathSha256"], hashlib.sha256(path.read_bytes()).hexdigest().upper())
            self.assertTrue(result["suppliedSurfaceMarginProved"])
            with self.assertRaisesRegex(ValueError, "SHA256"):
                verify(path, obj, "0"*64)
            for data in (mesh + b"l 1 2\n", mesh + b"f 0 1 2\n", mesh + b"f 1 2 3 4\n"):
                obj.write_bytes(data)
                with self.assertRaises(ValueError):
                    verify(path, obj, hashlib.sha256(data).hexdigest())
            obj.write_bytes(mesh)
            path.write_text(json.dumps(dict(sim, executionEligible=True)))
            with self.assertRaises(ValueError):
                verify(path, obj, digest)
