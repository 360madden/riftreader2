"""Observed-sample vs modeled terrain replay with no game or Windows dependency."""
from contextlib import redirect_stderr, redirect_stdout
import hashlib
from io import StringIO
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts import physical_manual_motion_probe as probe
from scripts import physical_motion_terrain as terrain
from tests.test_physical_move_key_calibration import timed_receipt
from tests.test_physical_route_preview import native


class MotionTerrainTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.object(probe.physical_rift, "select_physical",
                                      side_effect=AssertionError("unexpected live selection")))
        self.floor = self.root / "terrain.obj"
        self.mesh("v 20 0 30\nv 22 0 30\nv 20 0 32\nf 1 2 3\n"
                  "v -4 0 -4\nv 4 0 -4\nv 0 0 4\nf 4 5 6\n")
        self.path = self.root / "burst.json"
        self.burst = native()
        for i, row in enumerate(self.burst["observations"]):
            row.update(x=i, y=.06, z=0)
        self.write()

    def write(self):
        self.path.write_text(json.dumps(self.burst), encoding="utf-8")

    def mesh(self, text):
        self.floor.write_bytes(text.encode())
        self.pin = hashlib.sha256(self.floor.read_bytes()).hexdigest()

    def result(self):
        return terrain.compare(self.floor, self.pin, native=[self.path])

    def test_ordered_burst_retains_source_face_times_and_candidate_limits(self):
        r = self.result()
        self.assertTrue(r["comparisonPassed"])
        self.assertEqual(r["sampleCount"], 2)
        self.assertEqual(r["sources"][0]["sha256"], hashlib.sha256(self.path.read_bytes()).hexdigest().upper())
        self.assertEqual(r["meshSha256"], self.pin.upper())
        self.assertEqual(r["samples"][0]["face"], 1)
        self.assertEqual(r["samples"][1]["completedAtUtc"], self.burst["observations"][1]["completedAtUtc"])
        self.assertTrue(r["STOP"])
        for field in ("worldCollisionVerified", "executionEligible", "navigationQualified", "inputSent"):
            self.assertIs(r[field], False)

    def test_changed_slope_and_wrong_middle_sample_even_on_return(self):
        self.mesh("v -4 -2 -4\nv 4 2 -4\nv 0 0 4\nf 1 2 3\n")
        rows = self.burst["observations"]
        rows[0]["y"] = .06 + .5*(math.sqrt(1.25)-1)
        rows[1]["y"] = rows[0]["y"] + .5
        rows.append(dict(rows[0], index=3, startedAtUtc="2026-11-11T07:06:42.400Z",
                         completedAtUtc="2026-11-11T07:06:42.500Z"))
        self.burst.update(requestedSamples=3, completedSamples=3)
        self.write()
        r = self.result()
        self.assertTrue(r["comparisonPassed"])
        self.assertEqual(r["netDisplacementXZ"], 0)
        self.assertEqual(r["maxSeparationXZ"], 1)
        self.assertAlmostEqual(r["maxAbsoluteResidualY"], 0)
        rows[1]["y"] += .018
        self.write()
        r = self.result()
        self.assertTrue(r["samples"][1]["withinReference"])
        self.assertAlmostEqual(r["samples"][1]["worstAbsoluteResidualY"], .023)
        self.assertFalse(r["comparisonPassed"])

    def test_plausible_endpoints_do_not_hide_a_gap(self):
        self.mesh("v -.2 0 -.2\nv .2 0 -.2\nv 0 0 .2\nf 1 2 3\n"
                  "v .8 0 -.2\nv 1.2 0 -.2\nv 1 0 .2\nf 4 5 6\n")
        r = self.result()
        self.assertTrue(r["allDisksWithinReference"])
        self.assertIn("unsupported", r["chordSupport"]["reason"])
        self.assertFalse(r["comparisonPassed"])

    def test_ambiguous_support_inside_disk_fails_even_when_other_center_is_clear(self):
        self.mesh("v -4 0 -4\nv 4 0 -4\nv 0 0 4\nf 1 2 3\n"
                  "v 1.009 1 0\nv 2 1 0\nv 2 1 1\nf 4 5 6\n")
        r = self.result()
        self.assertIsNone(r["samples"][1]["diskWithinReference"])
        self.assertFalse(r["comparisonPassed"])

    def test_shared_edge_covers_opposite_half_disks_in_either_winding(self):
        for other in ("4 5 7", "7 5 4"):
            self.mesh("v 20 0 30\nv 22 0 30\nv 20 0 32\nf 1 2 3\n"
                      "v -4 0 0\nv 4 0 0\nv 0 .4 -4\nv 0 .2 4\nf 4 5 6\nf "+other+"\n")
            report = self.result()
            self.assertTrue(report["comparisonPassed"])
            check = report["samples"][0]
            self.assertFalse(check["singleFaceDisk"])
            self.assertEqual(check["sharedEdgeFaces"], [1, 2])
            for gradient, bound in zip((.1, .05), check["sharedEdgeBoundsY"]):
                self.assertAlmostEqual(bound, .5*(math.sqrt(1+gradient**2)-1) + .01*gradient)
            self.assertEqual(report["maxDiskResidualY"], max(check["sharedEdgeBoundsY"]))

    def test_steeper_center_match_does_not_hide_wrong_height_across_edge(self):
        self.mesh("v -4 0 0\nv 4 0 0\nv 0 2 -4\nv 0 0 4\nf 1 2 3\nf 1 2 4\n")
        for row in self.burst["observations"]:
            row["y"] = .06 + .5*(math.sqrt(1.25)-1)
        self.write()
        report = self.result()
        self.assertAlmostEqual(report["maxAbsoluteResidualY"], 0)
        self.assertGreater(report["maxDiskResidualY"], .05)
        self.assertFalse(report["comparisonPassed"])

    def test_steps_same_side_third_face_and_corner_are_unresolved(self):
        base = "v -4 0 0\nv 4 0 0\nv 0 0 4\nf 1 2 3\n"
        for extra in ("v -4 -.01 0\nv 4 -.01 0\nv 0 0 -4\nf 4 5 6\n",
                      "v 0 0 3\nf 1 2 4\n",
                      "v 0 0 -4\nf 1 2 4\nf 1 2 3\n",
                      "v 0 0 -.005\nf 1 2 4\n"):
            self.mesh(base+extra)
            report = self.result()
            self.assertIsNone(report["maxDiskResidualY"])
            self.assertFalse(report["comparisonPassed"])

    def test_off_center_disk_bounds_both_plane_extensions_in_either_winding(self):
        # Common edge y=x/8, first plane z slope 1/8, second -1/16.
        for face in ("1 2 4", "2 1 4"):
            self.mesh("v -4 -.5 0\nv 4 .5 0\nv 0 .5 4\nv 0 .25 -4\nf 1 2 3\nf "+face+"\n")
            for i, row in enumerate(self.burst["observations"]):
                row.update(z=.005 if i == 0 else -.0022, y=.06+i/8)
            self.write()
            report = self.result()
            self.assertTrue(report["comparisonPassed"])
            for i, check in enumerate(report["samples"]):
                self.assertEqual(check["face"], i)
                self.assertEqual(check["sharedEdgeFaces"], [0, 1])
                for gz, bound in zip((.125, -.0625), check["sharedEdgeBoundsY"]):
                    g = math.hypot(.125, gz)
                    center = gz*check["observedXYZ"]["z"] + .5*(math.sqrt(1+g*g)-1)
                    self.assertAlmostEqual(bound, abs(center) + .01*g)
            mesh, _ = terrain.read_mesh(self.floor, self.pin)
            stationary = terrain.compare_sample(report["samples"][0]["observedXYZ"], mesh)
            self.assertIsNone(stationary["diskWithinReference"])

    def test_off_center_hidden_steep_slope_and_partial_seam_do_not_pass(self):
        self.mesh("v -4 0 0\nv 4 0 0\nv 0 0 4\nv 0 2 -4\nf 1 2 3\nf 1 2 4\n")
        for row in self.burst["observations"]:
            row["z"] = .009
        self.write()
        report = self.result()
        self.assertEqual(report["maxAbsoluteResidualY"], 0)
        self.assertGreater(report["maxDiskResidualY"], .05)
        self.assertFalse(report["comparisonPassed"])
        # A shorter, collinear edge is not an exact shared XYZ edge.
        self.mesh("v -4 0 0\nv 4 0 0\nv 0 0 4\nv 0 0 -4\nv 3 0 0\nf 1 2 3\nf 1 5 4\n")
        report = self.result()
        self.assertIsNone(report["maxDiskResidualY"])
        self.assertFalse(report["comparisonPassed"])

    def test_manual_pair_and_split_native_refuse_owner_time_and_hash_changes(self):
        target = dict(self.burst["identity"], hostName="SIM", hwnd=1)
        target["processStartUtcTicks"] = str(target["processStartUtcTicks"])
        sources, paths = [], []
        for row, name in zip(self.burst["observations"], probe.SOURCE_NAMES):
            data = dict(self.burst, requestedSamples=1, completedSamples=1, observations=[dict(row, index=1)])
            path = self.root / name
            path.write_text(json.dumps(data))
            capture, digest, _ = probe._read_capture(path, target)
            paths.append(path)
            sources.append((capture, digest, name))
        pair = self.root / "manual-motion.json"
        pair.write_text(json.dumps(probe._summarize(target, 1, *sources)))
        r = terrain.compare(self.floor, self.pin, pair=pair)
        self.assertTrue(r["comparisonPassed"])
        self.assertEqual(r["samples"], self.result()["samples"])
        with self.assertRaisesRegex(ValueError, "overlap"):
            terrain.compare(self.floor, self.pin, native=paths[::-1])
        with self.assertRaisesRegex(ValueError, "SHA256"):
            terrain.compare(self.floor, "0"*64, native=paths)
        data["observations"][0]["unitKey"] = "5"
        path.write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError, "changed"):
            terrain.compare(self.floor, self.pin, native=paths)
        with self.assertRaisesRegex(ValueError, "hash"):
            terrain.compare(self.floor, self.pin, pair=pair)

    def test_helper_receipt_requires_verified_release(self):
        self.mesh("v 0 2.94 10\nv 20 2.94 10\nv 10 2.94 30\nf 1 2 3\n")
        doc = timed_receipt()
        self.path.write_text(json.dumps(doc))
        r = terrain.compare(self.floor, self.pin, pulse=self.path)
        self.assertTrue(r["comparisonPassed"])
        self.assertEqual(r["sources"][0]["key"], "w")
        doc["releaseSucceeded"] = False
        self.path.write_text(json.dumps(doc))
        with self.assertRaisesRegex(ValueError, "release"):
            terrain.compare(self.floor, self.pin, pulse=self.path)

    def traced(self):
        self.mesh("v 0 2.94 10\nv 20 2.94 10\nv 10 2.94 30\nf 1 2 3\n")
        doc = timed_receipt()
        doc.update(executableSha256=terrain.BUILD_1182, holdMilliseconds=100, observedMilliseconds=108.2,
                   xyzSettleApplied=True, xyzSettleMilliseconds=350, focusAttempt=None)
        doc["inputCallTiming"].update(monotonicElapsedMilliseconds=120, executorObservedMilliseconds=108.2)
        doc["keyHoldWindows"][0].update(minimumMillisecondsCandidate=99,
                                       maximumMillisecondsCandidate=101,
                                       midpointMillisecondsCandidate=100)
        doc["xyzFeedback"]["afterXYZ"].update(x=9.5, z=20.)
        doc["xyzFeedback"].update(deltaXYZ=dict(x=-.5, y=0., z=0.), planarDisplacementCandidate=.5)
        doc = json.loads(json.dumps(doc).replace("05.6", "05.3"))

        def row(start, end, x, phase):
            return dict(startedAtUtc=f"2026-11-11T14:54:05.{start}Z",
                        completedAtUtc=f"2026-11-11T14:54:05.{end}Z",
                        unitKey="42", x=x, y=3, z=20, phase=phase)

        doc["xyzTrace"] = dict(schema="rr2.move-key-xyz-trace/1", status="candidate", reason=None,
                               gameResponseVerified=False,
                               samples=[row(201, 213, 10, "other"),
                                        row(250, 266, 9.7, "held"),
                                        row(350, 366, 9.55, "settling")])
        return doc

    def check_trace(self, doc):
        self.path.write_text(json.dumps(doc))
        return terrain.compare(self.floor, self.pin, pulse=self.path, trace_xyz=True)

    def test_trace_replays_all_samples_and_retains_endpoint_only_mode(self):
        doc = self.traced()
        r = self.check_trace(doc)
        self.assertTrue(r["comparisonPassed"])
        self.assertEqual(r["sampleCount"], 5)
        self.assertEqual(r["xyzTrace"]["phaseCounts"], dict(held=1, settling=1, other=1))
        self.assertEqual(r["xyzTrace"]["heldIntermediateCount"], 1)
        self.assertAlmostEqual(r["samples"][2]["projectedProgressXZ"], .3)
        self.assertTrue(r["STOP"])
        self.assertFalse(r["executionEligible"])
        doc["xyzTrace"]["samples"][-1]["y"] += .04
        self.assertFalse(self.check_trace(doc)["comparisonPassed"])
        endpoints = terrain.compare(self.floor, self.pin, pulse=self.path)
        self.assertTrue(endpoints["comparisonPassed"])
        self.assertNotIn("xyzTrace", endpoints)
        self.assertEqual(endpoints["sampleCount"], 2)

    def test_settling_only_or_held_near_endpoints_does_not_prove_a_held_intermediate(self):
        for change in (dict(phase="other"), dict(x=10), dict(x=9.51), dict(x=9.4), dict(x=10.1)):
            doc = self.traced()
            doc["xyzTrace"]["samples"][1].update(change)
            result = self.check_trace(doc)
            self.assertTrue(result["allDisksWithinReference"])
            self.assertFalse(result["comparisonPassed"])
            self.assertEqual(result["xyzTrace"]["heldIntermediateCount"], 0)

    def test_trace_requires_valid_schema_release_build_and_measured_timing(self):
        for change in (dict(schema="unknown"), dict(status="unavailable"), dict(reason="owner changed"),
                       dict(samples=[]), dict(gameResponseVerified=True), dict(samples=[{}]*31)):
            doc = self.traced()
            doc["xyzTrace"].update(change)
            with self.assertRaises(ValueError):
                self.check_trace(doc)
        for change in (dict(executableSha256="A"*64), dict(xyzSettleApplied=False), dict(xyzTrace=None),
                       dict(keySendEvents=[]), dict(releaseSucceeded=False), dict(focusAttempt={})):
            with self.assertRaises(ValueError):
                self.check_trace(dict(self.traced(), **change))

    def test_trace_requires_same_unit_valid_xyz_and_strictly_ordered_phases(self):
        for idx, change in ((1, dict(unitKey="12")), (1, dict(x=True)), (1, dict(phase="unknown")),
                            (0, dict(phase="held")), (1, dict(phase="settling")),
                            (1, dict(completedAtUtc="2026-11-11T14:54:05.3050000Z")),
                            (2, dict(completedAtUtc="2026-11-11T14:54:05.800Z")),
                            (0, dict(startedAtUtc="2026-11-11T14:54:05.110Z")),
                            (1, dict(startedAtUtc="2026-11-11T14:54:05.213Z"))):
            doc = self.traced()
            doc["xyzTrace"]["samples"][idx].update(change)
            with self.assertRaises(ValueError):
                self.check_trace(doc)
        doc = self.traced()
        doc["xyzTrace"]["samples"][1].update(completedAtUtc="2026-11-11T14:54:05.3049999Z")
        self.assertTrue(self.check_trace(doc)["comparisonPassed"])

    def test_trace_cli_distinguishes_absent_unproven_and_verified(self):
        args = [str(self.floor), "--mesh-sha256", self.pin, "--native", str(self.path), "--trace-xyz"]
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            self.assertEqual(terrain.main(args), 2)
            doc = self.traced()
            args[2:4] = [self.pin, "--pulse"]
            self.path.write_text(json.dumps(doc))
            self.assertEqual(terrain.main(args), 0)
            del doc["xyzTrace"]["samples"][1]
            self.path.write_text(json.dumps(doc))
            self.assertEqual(terrain.main(args), 1)
            del doc["xyzTrace"]
            self.path.write_text(json.dumps(doc))
            self.assertEqual(terrain.main(args), 2)

    def test_cli_distinguishes_fit_motion_and_invalid_sources(self):
        args = [str(self.floor), "--mesh-sha256", self.pin, "--native", str(self.path)]
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            self.assertEqual(terrain.main(args), 0)
            for dx in (0, .02):
                self.burst["observations"][1].update(x=dx, y=.07)
                self.write()
                self.assertEqual(terrain.main(args), 1)
            self.burst["observations"].pop()
            self.burst.update(requestedSamples=1, completedSamples=1)
            self.write()
            self.assertEqual(terrain.main(args), 2)
