"""Synthetic, source-backed movement feedback with independent publisher frames."""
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

    def test_pulse_fits_only_in_gap(self):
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
        for second, accepted in (("11", True), ("12", False)):
            raw = json.dumps(pulse).replace("2026-11-11T14:54:05.", fixtures.TIME+second+".")
            path.write_text(raw, encoding="utf-8")
            if accepted:
                self.assertIn("pulse", self.compare(path)["sourceSha256"])
            else:
                with self.assertRaisesRegex(ValueError, "pulse-outside"):
                    self.compare(path)
