"""Synthetic timing windows and independent headings for pulse replay."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scripts import physical_pulse_response as response
from tests.test_physical_move_key_calibration import timed_receipt


def pulse():
    doc = timed_receipt()
    doc.update(executableSha256=response.BUILD_1182, holdMilliseconds=100, observedMilliseconds=108.2,
               xyzSettleApplied=True, xyzSettleMilliseconds=350, focusAttempt=None)
    doc["inputCallTiming"].update(monotonicElapsedMilliseconds=120, executorObservedMilliseconds=108.2)
    doc["keyHoldWindows"][0].update(minimumMillisecondsCandidate=99,
                                   maximumMillisecondsCandidate=101, midpointMillisecondsCandidate=100)
    doc["xyzFeedback"]["afterXYZ"].update(x=9.5, z=20.0)
    doc["xyzFeedback"].update(deltaXYZ=dict(x=-.5, y=0., z=0.), planarDisplacementCandidate=.5)
    doc = json.loads(json.dumps(doc).replace("05.6", "05.3"))

    def sample(start, end, x, z, phase):
        return dict(startedAtUtc=f"2026-11-11T14:54:05.{start}Z",
                    completedAtUtc=f"2026-11-11T14:54:05.{end}Z", phase=phase,
                    unitKey="42", x=x, y=3, z=z)

    doc["xyzTrace"] = dict(schema="rr2.move-key-xyz-trace/1", status="candidate", reason=None,
                           gameResponseVerified=False, samples=[
                               sample(250, 261, 9.7, 20.04, "held"),
                               sample(3060001, 311, 9.55, 20, "settling")])
    return doc


class PulseResponseTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))

    def save(self, doc, name="pulse.json"):
        path = self.root / name
        path.write_text(json.dumps(doc), encoding="utf-8")
        return path

    def test_trace_uses_heading_and_separates_change_across_release(self):
        report = response.review([(self.save(pulse()), -90)])
        row = report["pulses"][0]
        self.assertAlmostEqual(row["along"], .5)
        self.assertAlmostEqual(row["lateral"], 0)
        self.assertAlmostEqual(row["observedRate"], 5)
        self.assertAlmostEqual(report["observedRateEnvelopes"]["w"]["minimum"], 480/101)
        self.assertAlmostEqual(report["observedRateEnvelopes"]["w"]["maximum"], 520/99)
        trace = row["trace"]
        self.assertAlmostEqual(trace["maxAbsoluteLateral"], .04)
        self.assertEqual(trace["samples"][1]["msFromUpCompletion"], [.0001, 5.0])
        self.assertAlmostEqual(trace["lastHeldToFirstSettling"]["alongChange"], .15)
        self.assertAlmostEqual(trace["maxObservedXZFromFirstSettling"], .05)
        self.assertTrue(report["STOP"])
        self.assertFalse(report["executionEligible"])

    def test_backward_endpoint_only_and_inverted_direction(self):
        doc = pulse()
        del doc["xyzTrace"]
        doc["keys"] = ["s"]
        for item in doc["keyHoldWindows"] + doc["keySendEvents"]:
            item["key"] = "s"
        path = self.save(doc)
        self.assertIsNone(response.measure(path, 90)["trace"])
        for bearing in (-90, 0, True, float("nan")):
            with self.subTest(bearing=bearing), self.assertRaises(ValueError):
                response.measure(path, bearing)

    def test_strafe_keys_project_onto_opposite_calibrated_axes(self):
        for key, bearing, reverse in (("q", 180, 0), ("e", 0, 180)):
            doc = pulse()
            doc["keys"] = [key]
            for event in doc["keyHoldWindows"] + doc["keySendEvents"]:
                event["key"] = key
            path = self.save(doc)
            report = response.review([(path, bearing)])
            row = report["pulses"][0]
            self.assertAlmostEqual(row["along"], .5)
            self.assertAlmostEqual(row["lateral"], 0.)
            self.assertAlmostEqual(row["trace"]["maxAbsoluteLateral"], .04)
            self.assertEqual(report["observedRateEnvelopes"][key]["count"], 1)
            with self.assertRaisesRegex(ValueError, "insufficient displacement"):
                response.measure(path, reverse)

    def test_bad_time_wrong_owner_and_missing_release(self):
        for change in (dict(unitKey="9"), dict(startedAtUtc="2026-11-11T14:54:05.251Z", phase="other")):
            doc = pulse()
            doc["xyzTrace"]["samples"][1].update(change)
            with self.assertRaises(ValueError):
                response.measure(self.save(doc), -90)
        with self.assertRaises(ValueError):
            response.measure(self.save(dict(pulse(), releaseSucceeded=False)), -90)

    def test_no_settling_does_not_mean_measured_zero_drift(self):
        doc = pulse()
        del doc["xyzTrace"]["samples"][1:]
        trace = response.measure(self.save(doc), -90)["trace"]
        self.assertIsNone(trace["lastHeldToFirstSettling"])
        self.assertIsNone(trace["maxObservedXZFromFirstSettling"])

    def test_duplicate_and_mixed_host_receipts_rejected(self):
        path = self.save(pulse())
        for doc, reason in ((pulse(), "duplicate"), (dict(pulse(), machine="OTHER"), "hosts")):
            with self.assertRaisesRegex(ValueError, reason):
                response.review([(path, -90), (self.save(doc, "second.json"), -90)])
