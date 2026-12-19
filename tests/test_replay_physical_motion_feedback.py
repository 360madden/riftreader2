"""Synthetic, source-backed movement feedback with independent publisher frames."""
from contextlib import redirect_stdout
from io import StringIO
import json
import unittest

from scripts import replay_physical_motion_feedback as motion
from tests import test_replay_physical_telemetry_zone as fixtures
from tests.test_physical_route_preview import native
from tests.test_physical_move_key_calibration import timed_receipt


class MotionFeedbackTests(unittest.TestCase):
    def setUp(self):
        f = self.fixture = fixtures.ZoneEvidenceTests()
        f.setUp()
        self.addCleanup(f.doCleanups)
        for i, seq in enumerate((1, 2, 3, 4)):
            def change(doc):
                doc.update(sequence=seq, frameTime=float(seq))
                doc["playerTelemetry"]["zone"]["sampledAt"] = seq - .5
                doc["player"] = dict(id=doc["playerId"], player=True, zone=fixtures.ZONE,
                                     availability="full", coordX=10 if seq <= 2 else 8,
                                     coordY=3, coordZ=20 if seq <= 2 else 20.5)
            f.edit_wire(1 + i // 2, 1 + i % 2, change)
        f.record["newSourceSequenceCount"] = 2
        f.save()
        self.report = native()
        self.report.update(identity=f.natives["before"]["observation"]["identity"],
                           sourceBuildSha256=fixtures.SHA, completedSamples=5, requestedSamples=5)
        self.trace = f.folder / "positions.json"
        rows = []
        for i, time in enumerate(("10.1", "10.3", "11.9", "12.6", "12.8")):
            rows.append(dict(index=i+1, unitKey=str(fixtures.SELF),
                             ownerIdentityStatus="player-component-chain-anchored",
                             startedAtUtc=fixtures.TIME+time+"0Z", completedAtUtc=fixtures.TIME+time+"5Z",
                             x=[10, 10, 9, 8, 8][i], y=3, z=[20, 20, 20.25, 20.5, 20.5][i]))
        self.report["observations"] = rows

    def compare(self, pulse=None):
        self.trace.write_text(json.dumps(self.report), encoding="utf-8")
        return motion.replay(self.fixture.summary, self.trace, pulse)

    def test_changed_anchored_endpoints(self):
        result = self.compare()
        self.assertEqual(result["status"], "matching-motion-candidates")
        self.assertEqual(result["nativeIntermediateCount"], 1)
        self.assertEqual(result["luaSequences"], [2, 4])
        self.assertFalse(result["executionEligible"])

    def test_stale_native_read(self):
        for r in self.report["observations"]:
            r.update(x=10, z=20)
        result = self.compare()
        self.assertEqual(result["status"], "inconclusive")
        self.assertFalse(result["changed"])

    def test_unsettled_native_or_lua(self):
        self.report["observations"][-1]["x"] += .011
        self.assertFalse(self.compare()["stableEndpoints"])
        self.report["observations"][-1]["x"] = 8
        self.fixture.edit_wire(2, 1, lambda doc: doc["player"].update(coordY=3.1))
        self.assertFalse(self.compare()["stableEndpoints"])

    def test_newest_source_must_agree(self):
        self.fixture.edit_wire(2, 2, lambda doc: doc["player"].update(coordX=10))
        self.assertFalse(self.compare()["agreement"])

    def test_reject_unavailable_source(self):
        self.fixture.edit_wire(2, 2, lambda doc: doc["player"].update(availability="partial"))
        with self.assertRaisesRegex(ValueError, "lua-player"):
            self.compare()

    def test_reject_changed_wire(self):
        self.fixture.edit_wire(2, 1, lambda doc: doc["player"].update(coordX=10), repin=False)
        with self.assertRaisesRegex(ValueError, "sha-mismatch"):
            self.compare()

    def test_reject_mixed_process(self):
        self.report["identity"]["processId"] += 1
        with self.assertRaisesRegex(ValueError, "native-player-or-process"):
            self.compare()

    def test_insufficient_samples(self):
        self.report["observations"][1].update(startedAtUtc=fixtures.TIME+"11.40Z",
                                              completedAtUtc=fixtures.TIME+"11.45Z")
        with self.assertRaisesRegex(ValueError, "insufficient-native"):
            self.compare()

    def pulse(self, second="11"):
        f = self.fixture
        f.record["passes"][0].update(startedAtUtc=fixtures.TIME+"11.12Z", completedAtUtc=fixtures.TIME+"11.18Z")
        f.save()
        pulse = timed_receipt()
        pulse.update(machine=f.target["hostName"], processId=f.target["processId"],
                     processStartUtcTicks=int(f.target["processStartUtcTicks"]),
                     executableSha256=fixtures.SHA)
        pulse["xyzFeedback"]["beforeXYZ"].update(startedAtUtc="2026-11-11T14:54:05.190Z",
                                                 completedAtUtc="2026-11-11T14:54:05.195Z")
        pulse["xyzFeedback"]["captureGapSeconds"] = .605
        for key in ("beforeXYZ", "afterXYZ"):
            pulse["xyzFeedback"][key]["unitKey"] = str(fixtures.SELF)
        path = f.folder / "pulse.json"
        raw = json.dumps(pulse).replace("2026-11-11T14:54:05.", fixtures.TIME+second+".")
        path.write_text(raw, encoding="utf-8")
        return path

    def test_pulse_fits_only_in_gap(self):
        self.assertIn("pulse", self.compare(self.pulse())["sourceSha256"])
        with self.assertRaisesRegex(ValueError, "pulse-outside"):
            self.compare(self.pulse("12"))

    def split(self):
        tail = self.fixture.folder / "after.json"
        rows = self.report["observations"]
        for path, group in ((self.trace, rows[:2]), (tail, rows[3:])):
            data = dict(self.report, requestedSamples=len(group), completedSamples=len(group),
                        observations=[dict(row, index=i) for i, row in enumerate(group, 1)])
            path.write_text(json.dumps(data), encoding="utf-8")
        return tail

    def test_paired_cli_reports_no_native_trace_and_pins_both_sources(self):
        tail, pulse = self.split(), self.pulse()
        with redirect_stdout(StringIO()) as output:
            code = motion.main([str(self.fixture.summary), str(self.trace),
                                "--after", str(tail), "--pulse", str(pulse)])
        result = json.loads(output.getvalue())
        self.assertEqual(code, 0, result)
        self.assertEqual(result["nativeCount"], 4)
        self.assertEqual(result["nativeLayout"], "paired-endpoints")
        self.assertEqual(result["nativeEndpointCounts"], [2, 2])
        self.assertIsNone(result["nativeIntermediateCount"])
        self.assertIn("unobserved gap", result["scope"])
        self.assertFalse(result["executionEligible"])
        self.assertTrue(result["STOP"])
        for key, path in (("nativeBefore", self.trace), ("nativeAfter", tail), ("pulse", pulse)):
            self.assertEqual(result["sourceSha256"][key], motion.zone.digest(path.read_bytes()))

    def test_paired_requires_released_pulse_in_scan_gap(self):
        tail = self.split()
        with self.assertRaisesRegex(ValueError, "require-pulse"):
            motion.replay(self.fixture.summary, self.trace, after=tail)
        with self.assertRaisesRegex(ValueError, "pulse-outside"):
            motion.replay(self.fixture.summary, self.trace, self.pulse("12"), after=tail)
        pulse = self.pulse()
        raw = json.loads(pulse.read_bytes())
        raw["releaseSucceeded"] = False
        pulse.write_text(json.dumps(raw))
        with self.assertRaisesRegex(ValueError, "release"):
            motion.replay(self.fixture.summary, self.trace, pulse, after=tail)

    def test_terrain_checks_each_new_lua_frame_including_intermediate_height(self):
        tail, pulse = self.split(), self.pulse()
        f = self.fixture
        floor = f.folder / "floor.obj"
        floor.write_bytes(b"v 0 2.94 20\nv 20 2.94 20\nv 10 2.94 10\nv 10 2.94 30\n"
                          b"f 1 2 3\nf 1 2 4\n")
        pin = motion.zone.digest(floor.read_bytes())
        # Add a third second-pass frame, keeping the last two observations settled.
        frames = f.record["passes"][1]
        dest = f.folder / "pass-02/frame-03.wire"
        dest.write_bytes(dest.with_name("frame-02.wire").read_bytes())
        frames["frames"].append(dict(frames["frames"][1], wire=str(dest), addr="0x15000"))
        frames["hits"] = f.record["newSourceSequenceCount"] = 3
        f.edit_wire(2, 3, lambda doc: doc.update(sequence=5, frameTime=5.0))
        f.edit_wire(2, 1, lambda doc: doc["player"].update(coordX=9, coordZ=20.25))
        args = [str(f.summary), str(self.trace), "--after", str(tail), "--pulse", str(pulse),
                "--floor", str(floor), "--mesh-sha256", pin]
        with redirect_stdout(StringIO()) as output:
            self.assertEqual(motion.main(args), 0, output.getvalue())
        terrain = json.loads(output.getvalue())["luaTerrain"]
        self.assertEqual(terrain["meshSha256"], pin)
        self.assertEqual([row["sequence"] for row in terrain["samples"]], [2, 3, 4, 5])
        self.assertEqual(terrain["samples"][0]["sharedEdgeFaces"], [0, 1])
        f.edit_wire(2, 1, lambda doc: doc["player"].update(coordY=3.1))
        with redirect_stdout(StringIO()) as output:
            self.assertEqual(motion.main(args), 1)
        r = json.loads(output.getvalue())
        self.assertTrue(r["agreement"])
        self.assertFalse(r["luaTerrain"]["comparisonPassed"])
        with redirect_stdout(StringIO()):
            self.assertEqual(motion.main(args[:-2]), 2)
            self.assertEqual(motion.main(args[:-1]+["0"*64]), 2)

    def test_paired_identity_and_player_must_match(self):
        for field in ("processStartUtcTicks", "unitKey"):
            tail = self.split()
            raw = json.loads(tail.read_bytes())
            if field == "unitKey":
                for row in raw["observations"]:
                    row[field] = "42"
            else:
                raw["identity"][field] += 1
            tail.write_text(json.dumps(raw))
            with self.assertRaisesRegex(ValueError, "native-player-or-process"):
                motion.replay(self.fixture.summary, self.trace, self.pulse(), after=tail)

    def test_paired_even_one_overlapping_endpoint_is_rejected(self):
        rows = self.report["observations"]
        pulse = self.pulse()
        for row, field, stamp in ((rows[1], "completedAtUtc", "11.12Z"),
                                  (rows[3], "startedAtUtc", "12.40Z")):
            original = row[field]
            row[field] = fixtures.TIME + stamp
            with self.assertRaisesRegex(ValueError, "must-bracket"):
                motion.replay(self.fixture.summary, self.trace, pulse, after=self.split())
            row[field] = original

    def test_paired_30_second_cap_preserves_native_ticks(self):
        pulse = self.pulse()
        last = self.report["observations"][-1]
        last["completedAtUtc"] = fixtures.TIME+"40.1000000Z"
        result = motion.replay(self.fixture.summary, self.trace, pulse, after=self.split())
        self.assertEqual(result["status"], "matching-motion-candidates")
        last["completedAtUtc"] = fixtures.TIME+"40.1000001Z"
        with self.assertRaisesRegex(ValueError, "too-long"):
            motion.replay(self.fixture.summary, self.trace, pulse, after=self.split())

    def test_paired_requires_settled_endpoints_and_pulse_agreement(self):
        pulse = self.pulse()
        rows = self.report["observations"]
        rows[-1]["x"] += .1
        result = motion.replay(self.fixture.summary, self.trace, pulse, after=self.split())
        self.assertEqual(result["status"], "inconclusive")
        rows[-2]["x"] += .1
        with self.assertRaisesRegex(ValueError, "pulse-endpoints"):
            motion.replay(self.fixture.summary, self.trace, pulse, after=self.split())

    def test_ordered_trace_compares_chords_separately_from_raw_reads(self):
        a, b = (0., 2., 0.), (1., 2.01, 0.)
        native = [a, (.25, 2., 0.), (.75, 2.01, 0.), b]
        lua = [a, (.5, 2.005, .002), b]
        r = motion._path_comparison(native, lua)
        self.assertTrue(r["consistent"])
        self.assertGreater(r["nearestNativeSampleXZ"][0], .24)
        self.assertLess(r["luaToNativeChordXZandY"][0], .003)
        self.assertEqual(r["luaInteriorIndices"], [1])

    def test_ordered_trace_refuses_backtracking_or_no_interior(self):
        a, b, c, d = [(x, 1., 1.) for x in (0., .4, .6, 1.)]
        for other in ([a, c, b, d], [a, a, d, d], [a, (.5, 1.1, 1.), d],
                      [a, (.5, 1., 1.05), d]):
            self.assertFalse(motion._path_comparison([a, b, c, d], other)["consistent"])
        self.assertFalse(motion._path_comparison([a, c, b, d], [a, b, d])["consistent"])

    def test_requested_trace_refuses_endpoint_only_inputs(self):
        tail, pulse = self.split(), self.pulse()
        with self.assertRaisesRegex(ValueError, "trace-requires"):
            motion.replay(self.fixture.summary, self.trace, pulse, after=tail, trace_xyz=True)
        floor = self.fixture.folder / "floor.obj"
        floor.write_bytes(b"v 0 2.94 10\nv 20 2.94 10\nv 10 2.94 30\nf 1 2 3\n")
        with self.assertRaisesRegex(ValueError, "trace"):
            motion.replay(self.fixture.summary, self.trace, pulse, after=tail, trace_xyz=True,
                          floor=floor, mesh_sha256=motion.zone.digest(floor.read_bytes()))
