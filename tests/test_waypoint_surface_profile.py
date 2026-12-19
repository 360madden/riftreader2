"""Synthetic single-level floor tests with no map or client dependency."""
import hashlib
import io
import json
import math
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scripts.waypoint_surface_profile import floor_sampler, main, profile


def strip(left, right, y=0):
    a, b = (left, y, 0), (right, y, 0)
    return [[a, b, (right, y, 1)], [a, (right, y, 1), (left, y, 1)]]


class ProfileTests(unittest.TestCase):
    def test_emerging_ramp_changes_support_inside_overlapping_faces(self):
        floor = [(0, 0, 0), (2, 0, 0), (0, 0, 2)]
        ramp = [(0, -.5, 0), (2, 1.5, 0), (0, -.5, 2)]
        p = profile([[0, .125, .25], [1, .625, .25]], [floor, ramp], offset=.0625)
        self.assertEqual([s["face"] for s in p["sections"]], [0, 1])
        self.assertEqual(p["pointsXYZ"][1], [.5, .0625, .25])
        self.assertEqual(p["maxJump"], 0)
        self.assertAlmostEqual(p["maxSlopeDegrees"], 45)
        self.assertEqual((p["minFootDelta"], p["maxFootDelta"]), (.125, .375))
        self.assertFalse(p["navigationQualified"])
        self.assertFalse(p["executionEligible"])
        self.assertTrue(p["STOP"])

    def test_slope_model_raises_shared_edge_but_preserves_raw_measurement(self):
        floor = [(0, 0, 0), (2, 0, 0), (0, 0, 2)]
        ramp = [(0, -.5, 0), (2, 1.5, 0), (0, -.5, 2)]
        path = [[0, .125, .25], [1, .625, .25]]
        raised = profile(path, [floor, ramp], offset=.06, slope_adjusted=True)
        back = profile(path[::-1], [floor, ramp], offset=.06, slope_adjusted=True)
        self.assertEqual(raised["pointsXYZ"], back["pointsXYZ"][::-1])
        self.assertEqual(len(raised["pointsXYZ"]), 3)
        self.assertAlmostEqual(raised["pointsXYZ"][1][1], .06 + .5*(math.sqrt(2)-1))
        self.assertEqual(raised["minFootDelta"], .125)
        self.assertEqual(raised["maxFootDelta"], .375)
        self.assertFalse(raised["executionEligible"])
        with self.assertRaisesRegex(ValueError, "continuous support"):
            profile([[0, 0, .5], [2, 0, .5]], strip(0, 1)+strip(1, 2, .01),
                    offset=.06, slope_adjusted=True)


    def test_feedback_samples_upper_floor_with_deterministic_seam_height(self):
        flat = [(0, 0, 0), (2, 0, 0), (0, 0, 2)]
        ramp = [(0, -.5, 0), (2, 1.5, 0), (0, -.5, 2)]
        for faces in ([flat, ramp], [ramp, flat]):
            sample = floor_sampler(faces, offset=.06, slope_adjusted=True)
            self.assertAlmostEqual(sample(.49, .25), .06)
            self.assertAlmostEqual(sample(.5, .25), .06 + .5*(math.sqrt(2)-1))
            self.assertAlmostEqual(sample(.75, .25), .31 + .5*(math.sqrt(2)-1))
            with self.assertRaisesRegex(ValueError, "unsupported floor"):
                sample(1.5, 1.5)
            with self.assertRaises(ValueError):
                sample(math.nan, .25)

    def test_supported_feedback_points_do_not_bridge_a_gap(self):
        mesh = strip(0, .4) + strip(.6, 1)
        sample = floor_sampler(mesh, offset=.06, slope_adjusted=True)
        trace = [[x, sample(x, .5), .5] for x in (.2, .8)]
        with self.assertRaisesRegex(ValueError, "unsupported floor"):
            profile(trace, mesh, offset=.06, slope_adjusted=True)


    def test_subsample_hole_and_projected_wall_do_not_support_a_path(self):
        after = math.nextafter(1., math.inf)
        mesh = strip(0, 1) + strip(after, 2) + [[(1, 0, 0), (1, 0, 1), (1, 8, 1)]]
        with self.assertRaisesRegex(ValueError, "unsupported floor on segment 1"):
            profile([[0, 0, .25], [.7, 0, .25], [2, 0, .25]], mesh, offset=.055)

    def test_step_is_kept_and_measured_in_either_direction(self):
        mesh = strip(0, 1) + strip(1, 2, .25)
        path = [[0, 0, .5], [1, 0, .5], [2, .25, .5]]
        a = profile(path, mesh, offset=0)
        b = profile(path[::-1], mesh, offset=0)
        self.assertEqual(a["pointsXYZ"], b["pointsXYZ"][::-1])
        self.assertEqual(a["maxJump"], .25)
        self.assertEqual(b["maxJump"], .25)

    def test_shared_diagonal_and_repeated_measurement(self):
        pts = [[0, 1, 0], [.5, 1, .5], [.5, 1.25, .5], [1, 1, 1]]
        report = profile(pts, strip(0, 1, 1), offset=.0625)
        self.assertEqual(report["maxFootDelta"], .25)
        self.assertEqual(report["maxJump"], 0)
        self.assertEqual(len(report["pointsXYZ"]), 3)

    def test_raised_endpoint_survives_reversal_turnaround_and_repetition(self):
        mesh = strip(0, 1) + strip(1, 2, .5)
        left, edge = [.5, 0, .5], [1, 0, .5]
        high = [1, .5, .5]
        for path, expected in (([left, edge], [left, edge, high]),
                               ([edge, left], [high, edge, left]),
                               ([left, edge, left], [left, edge, high, edge, left]),
                               ([left, edge, edge], [left, edge, high])):
            with self.subTest(path=path):
                result = profile(path, mesh, offset=0)
                self.assertEqual(result["pointsXYZ"], expected)
                self.assertEqual(result["maxJump"], .5)
                self.assertEqual(result["minFootDelta"], -.5)

    def test_only_highest_exposed_tangent_adds_a_point(self):
        path = [[0, 0, .5], [2, 0, .5]]
        floor = [[(-1, 0, 0), (4, 0, 0), (-1, 0, 2)]]

        def tip(y):
            return [(1, y, .5), (.5, y, 1), (1.5, y, 1)]

        plain = profile(path, floor, offset=0)
        self.assertEqual(profile(path, floor + [tip(-1), tip(0)], offset=0), plain)
        for extra in ([tip(-1), tip(.125), tip(.25)], [tip(.25), tip(.125)]):
            result = profile(path, floor + extra, offset=0)
            self.assertEqual(result["pointsXYZ"],
                             [path[0], [1, 0, .5], [1, .25, .5], [1, 0, .5], path[1]])
            self.assertEqual(result["maxJump"], .25)
            self.assertEqual(result["minFootDelta"], -.25)
            self.assertEqual(result["sections"][1]["start"], .5)
            self.assertEqual(result["sections"][1]["end"], .5)
        with self.assertRaisesRegex(ValueError, "unsupported floor"):
            profile(path, [tip(.25)], offset=0)

    def test_thin_floor_does_not_overflow_squared_slope(self):
        mesh = [[(0, 0, 0), (1, 0, 0), (0, 1, 1e-156)]]
        result = profile([[0, 0, 0], [1, 0, 0]], mesh, offset=0)
        self.assertEqual(result["maxSlopeDegrees"], 90)
        self.assertFalse(result["navigationQualified"])

    def test_reject_invalid_inputs(self):
        for bad in (True, float("inf"), float("nan"), "0", None):
            with self.assertRaises(ValueError):
                profile([[0, 0, 0], [1, bad, 1]], strip(0, 1), offset=0)
            with self.assertRaises(ValueError):
                profile([[0, 0, 0], [1, 0, 1]], strip(0, 1), offset=bad)

    def test_cli_pins_and_rejects_changed_floor(self):
        with TemporaryDirectory() as directory:
            path, obj = Path(directory)/"points.json", Path(directory)/"floor.obj"
            path.write_bytes(b"[[0,1,0],[1,1,0]]")
            obj.write_bytes(b"v 0 1 0\nv 2 1 0\nv 0 1 2\nf 1 2 3\n")
            pin = hashlib.sha256(obj.read_bytes()).hexdigest()
            args = [str(path), str(obj), "--mesh-sha256", pin, "--offset", ".06"]
            with redirect_stdout(io.StringIO()) as output:
                self.assertEqual(main(args), 0)
            self.assertEqual(json.loads(output.getvalue())["geometrySha256"], pin.upper())
            obj.write_bytes(obj.read_bytes()+b"# changed\n")
            with redirect_stderr(io.StringIO()):
                self.assertEqual(main(args), 2)
