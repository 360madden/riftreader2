"""Tests for the offline support shell sensitivity check."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from scripts import waypoint_support_margin as shell


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


class SupportShellTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        self.replay, self.model, self.mesh = (root / f for f in ("replay", "model", "mesh"))
        self.mesh.write_text("v -2 0 -2\nv 2 0 -2\nv 0 0 2\nv 0 -1 0\nf 1 2 4\nf 1 2 3\n")
        flags = dict(simulationOnly=True, executionEligible=False, STOP=True,
                     navigationQualified=False, inputSent=False, worldCollisionVerified=False,
                     horizontal=.01, vertical=.02)
        self.guide = dict(flags, supports=[[[0, 0, 2], [2, 0, -2], [-2, 0, -2]]],
                          proposedXYZ=[[0, .06, 0], [.1, .06, 0]])
        self.track = dict(continuousXYZ=self.guide["proposedXYZ"], goals=2, jump=0)
        self.data = dict(flags, results={"forward": self.track}, summary={"arrived": 1})

    def run_review(self, **kwargs):
        self.model.write_text(json.dumps(self.guide))
        self.replay.write_text(json.dumps(dict(self.data, model=digest(self.model))))
        args = dict(replay_sha256=digest(self.replay), mesh_sha256=digest(self.mesh), shell=.05)
        return shell.review(self.replay, self.model, self.mesh, **{**args, **kwargs})

    def test_positive_nominal_and_interior_overlap_under_error(self):
        nominal = self.run_review(height_error=0)
        self.assertEqual(nominal["proved"], 1)
        self.assertEqual(nominal["replayHeightError"], .02)
        self.assertEqual(nominal["heightError"], 0)
        self.assertFalse(nominal["executionEligible"])
        self.assertTrue(nominal["STOP"])
        report = self.run_review()
        self.assertEqual(report["proved"], 0)
        self.assertEqual(report["overlapExamples"], 1)
        row = report["results"]["forward"]
        self.assertEqual(row["meshFace"], 1)
        self.assertAlmostEqual(row["endpointExample"]["shellGap"], -.01)

    def test_slope_reversed_normal_uses_radial_disk(self):
        face = [[-2, -2, -2], [2, 2, -2], [0, 0, 2]]
        a = shell.endpoint_example([0, .3, 0], face, .01, .02, .05)
        b = shell.endpoint_example([0, .3, 0], face[::-1], .01, .02, .05)
        self.assertEqual(a["shiftXYZ"], (.01, -.02, 0))
        self.assertAlmostEqual(a["shellGap"], b["shellGap"])
        self.assertAlmostEqual(a["shellGap"], .77 / 2**.5 - .55)

    def test_interior_segment_hit_without_endpoint_witness(self):
        self.track["continuousXYZ"] = [[-4, .06, 0], [4, .06, 0]]
        report = self.run_review()
        self.assertEqual(report["proved"], 0)
        self.assertIsNone(report["results"]["forward"]["endpointExample"])

    def test_bad_pins_and_shell_refused(self):
        for kwargs in (dict(replay_sha256="0"*64), dict(mesh_sha256="0"*64),
                       dict(shell=False), dict(shell=-.1), dict(height_error=float("inf"))):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                self.run_review(**kwargs)

    def test_changed_support_or_non_offline_input_refused(self):
        self.data["STOP"] = False
        with self.assertRaisesRegex(ValueError, "stopped offline"):
            self.run_review()
        self.data["STOP"] = True
        self.guide["supports"][0][0][1] = .00001
        with self.assertRaisesRegex(ValueError, "no exact"):
            self.run_review()

    def test_incomplete_and_conflicting_replay_refused(self):
        self.track["jump"] = .1
        with self.assertRaisesRegex(ValueError, "discontinuous"):
            self.run_review()
        self.track["jump"] = 0
        self.data["horizontal"] = .005
        with self.assertRaisesRegex(ValueError, "conflicting"):
            self.run_review()

    def test_bad_path_or_summary_refused(self):
        self.data["summary"]["arrived"] = True
        with self.assertRaisesRegex(ValueError, "incomplete"):
            self.run_review()
        self.data["summary"]["arrived"] = 1
        self.track["continuousXYZ"] = [[False, 0, 0], [1, 0, 0]]
        with self.assertRaisesRegex(ValueError, "path point"):
            self.run_review()
