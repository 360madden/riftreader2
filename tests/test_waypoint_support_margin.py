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

    def contact(self, lift=.0125, **kwargs):
        self.guide.update(offset=.06, slopeAdjusted=True,
                          distinct=[[[0, 4, -1], [1, 4, 1], [-1, 4, 1]]])
        self.track.setdefault("trace", self.track["continuousXYZ"])
        return self.run_review(support_lift=lift, obstacle_shell=.1, **kwargs)

    def test_conditional_contact_never_replaces_raw_failure(self):
        report = self.contact()
        self.assertEqual(report["proved"], 0)
        self.assertEqual(report["overlapExamples"], 1)
        self.assertEqual(report["contactModel"]["boundedTracks"], 1)
        response = report["results"]["forward"]["contact"]
        self.assertTrue(response["contactFromBelow"])
        self.assertAlmostEqual(response["coreGap"], .04)
        self.assertAlmostEqual(response["liftedGap"], .0025)
        self.assertTrue(response["strictObstacleMarginProved"])
        self.assertFalse(report["executionEligible"])
        self.assertTrue(report["STOP"])

    def test_lift_cannot_invent_clearance_or_relax_obstacle_margin(self):
        self.assertEqual(self.contact(lift=.01)["contactModel"]["boundedTracks"], 0)
        self.mesh.write_text("v -2 0 -2\nv 2 0 -2\nv 0 0 2\nf 1 2 3\n"
                             "v -1 2.29 -1\nv 1 2.29 -1\nv 0 2.29 1\nf 4 5 6\n")
        # The overhead obstacle passes without correction, fails with lift.
        self.assertTrue(self.contact(lift=.005)["results"]["forward"]["contact"]["strictObstacleMarginProved"])
        result = self.contact()["results"]["forward"]["contact"]
        self.assertFalse(result["strictObstacleMarginProved"])
        self.assertFalse(result["bounded"])

    def test_contact_keeps_disconnected_duplicates_as_obstacles(self):
        # Exact duplicate of a listed floor, outside the centerline; no seam.
        self.guide["supports"].append([[.3, 0, -.1], [.5, 0, -.1], [.4, 0, .1]])
        self.mesh.write_text(self.mesh.read_text() + "v .3 0 -.1\nv .5 0 -.1\nv .4 0 .1\nf 5 6 7\n")
        result = self.contact()["results"]["forward"]["contact"]
        self.assertEqual(result["rejectedDuplicates"], 1)
        self.assertFalse(result["bounded"])

    def test_stationary_repeat_cannot_promote_point_contact_to_support(self):
        # The path travels on the second face only. A stationary sample
        # at their shared tip ties on height and slope with the first face.
        self.guide["supports"] = [[[0, 0, 0], [-2, 0, 2], [-2, 0, -2]],
                                  [[0, 0, 0], [2, 0, 2], [2, 0, -2]]]
        self.mesh.write_text("v 0 0 0\nv -2 0 2\nv -2 0 -2\nv 2 0 2\nv 2 0 -2\n"
                             "f 1 2 3\nf 1 4 5\n")
        original = self.contact()["results"]["forward"]["contact"]
        self.assertEqual(original["connectedSupports"], 1)
        self.assertFalse(original["bounded"])
        first, last = self.track["continuousXYZ"]
        self.track["trace"] = [first, first, last]
        self.assertEqual(self.contact()["results"]["forward"]["contact"], original)

    def test_wrong_reconstruction_or_lowered_uncertainty_refused(self):
        with self.assertRaisesRegex(ValueError, "original errors"):
            self.contact(height_error=.001)
        with self.assertRaisesRegex(ValueError, "budget"):
            self.contact(lift=.03)
        with self.assertRaisesRegex(ValueError, "budget"):
            self.contact(shell=.15)
        self.track["trace"] = [[0, .061, 0], [.1, .06, 0]]
        with self.assertRaisesRegex(ValueError, "sampled height"):
            self.contact()
        self.track["trace"][0][1] = .06
        self.track["continuousXYZ"][0][1] = .07
        with self.assertRaisesRegex(ValueError, "reconstruction"):
            self.contact()

    def test_above_cap_and_steep_plane_never_classified_as_upward_contact(self):
        from scripts.waypoint_support_contact import _under_cap
        path = [[0, .06, 0], [0, .06, .1]]
        overhead = [[-1, .54, -1], [1, .54, -1], [0, .54, 1]]
        self.assertFalse(_under_cap(path, [overhead], .01, .02, .05))
        steep = [[-1, -3, -1], [1, -1, -1], [0, -2, 1]]
        self.assertFalse(_under_cap(path, [steep], .01, .02, .05))
