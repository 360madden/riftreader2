"""Guard the optional measured translation path without operating a desktop."""
import json
from datetime import datetime, timezone
from pathlib import Path
from subprocess import CompletedProcess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts import physical_waypoints as wp
from scripts.movement_controller import MovementAction
from tests.test_physical_move_key_calibration import timed_receipt


class MeasuredPulseTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "pulse.json"
        self.adapter = adapter = object.__new__(wp.PhysicalAdapter)
        adapter.input_receipt_path = self.path.with_suffix(".jsonl")
        self.receipt = receipt = timed_receipt()
        adapter.host = receipt["machine"]
        adapter.unit_key = "42"
        adapter.pid = receipt["processId"]
        adapter.target = dict(processStartUtcTicks=str(receipt["processStartUtcTicks"]),
                              executableSha256=receipt["executableSha256"], hwnd=99)
        self.action = MovementAction("w", 100, 1., .5)
        receipt.update(holdMilliseconds=100, observedMilliseconds=108.2,
                       xyzSettleApplied=True, xyzSettleMilliseconds=350)
        receipt["inputCallTiming"].update(monotonicElapsedMilliseconds=120,
                                          executorObservedMilliseconds=108.2)
        receipt["keyHoldWindows"][0].update(minimumMillisecondsCandidate=99,
                                           maximumMillisecondsCandidate=101,
                                           midpointMillisecondsCandidate=100)
        receipt["xyzFeedback"]["afterXYZ"].update(x=9.5, z=20.)
        receipt["xyzFeedback"].update(deltaXYZ=dict(x=-.5, y=0., z=0.),
                                      planarDisplacementCandidate=.5)
        self.receipt = json.loads(json.dumps(receipt).replace("05.6", "05.3"))
        self.enterContext(patch.object(wp.physical_rift, "_native_reader_path", return_value="fixture"))
        self.run_helper = self.enterContext(patch.object(wp.subprocess, "run"))
        self.clock = self.enterContext(patch.object(wp, "datetime", wraps=datetime))
        self.clock.now.side_effect = [datetime(2026, 11, 11, 14, 54, n, tzinfo=timezone.utc)
                                      for n in (5, 6)]

    def send(self):
        self.run_helper.return_value = CompletedProcess([], 0, json.dumps(self.receipt))
        return self.adapter.pulse(self.action, focus=False, measurement_path=self.path)

    def test_retains_verified_measurement(self):
        self.assertEqual(self.send(), self.receipt)
        self.assertEqual(json.loads(self.path.read_text()), self.receipt)
        args = self.run_helper.call_args.args[0]
        self.assertIn("--measure-xyz", args)
        self.assertIn("--no-focus", args)
        self.assertIn("--expect-hwnd", args)

    def test_unrequested_measurement_is_absent(self):
        self.run_helper.return_value = CompletedProcess([], 0, json.dumps(self.receipt))
        self.adapter.pulse(self.action, focus=False)
        self.assertNotIn("--measure-xyz", self.run_helper.call_args.args[0])

    def test_refuse_before_call(self):
        for key, hold, focus in (("a", 90, False), ("w", 151, False), ("w", 100, True)):
            with self.assertRaises(wp.WaypointError):
                self.adapter.pulse(MovementAction(key, hold, 1., .5), focus=focus,
                                   measurement_path=self.path)
        self.path.touch()
        with self.assertRaises(wp.WaypointError):
            self.send()
        self.run_helper.assert_not_called()

    def test_wrong_unit_stops_after_release(self):
        self.adapter.unit_key = "43"
        with self.assertRaisesRegex(wp.WaypointError, "measured feedback"):
            self.send()
        self.run_helper.assert_called_once()
        self.assertTrue(self.adapter.last_input_receipt["releaseSucceeded"])

    def test_stale_receipt_rejected(self):
        self.clock.now.side_effect = [datetime(2026, 11, 12, tzinfo=timezone.utc)] * 2
        with self.assertRaisesRegex(wp.WaypointError, "measured feedback"):
            self.send()

    def test_settle_missing(self):
        self.receipt["xyzSettleApplied"] = False
        with self.assertRaisesRegex(wp.WaypointError, "measured feedback"):
            self.send()

    def test_uncertain_release_preserves_log_without_retry(self):
        self.receipt["releaseSucceeded"] = False
        with self.assertRaises(wp.WaypointError):
            self.send()
        self.run_helper.assert_called_once()
        self.assertFalse(json.loads(self.adapter.input_receipt_path.read_text())["releaseSucceeded"])

    def test_trace_requires_measurement_path(self):
        with self.assertRaises(wp.WaypointError):
            self.adapter.pulse(self.action, focus=False, trace_xyz=True)
        self.run_helper.assert_not_called()

    def test_trace_refuses_endpoint_only_receipt(self):
        self.run_helper.return_value = CompletedProcess([], 0, json.dumps(self.receipt))
        with self.assertRaisesRegex(wp.WaypointError, "measured feedback"):
            self.adapter.pulse(self.action, focus=False, measurement_path=self.path, trace_xyz=True)
        self.run_helper.assert_called_once()
        self.assertIn("--trace-xyz", self.run_helper.call_args.args[0])
        self.assertTrue(self.adapter.last_input_receipt["releaseSucceeded"])

    def traced(self):
        from scripts.physical_motion_terrain import BUILD_1182
        self.receipt["executableSha256"] = self.adapter.target["executableSha256"] = BUILD_1182
        row = dict(startedAtUtc="2026-11-11T14:54:05.240Z",
                   completedAtUtc="2026-11-11T14:54:05.260Z",
                   unitKey="42", phase="held", x=9.75, y=3., z=20.)
        self.receipt["xyzTrace"] = dict(schema="rr2.move-key-xyz-trace/1",
                                        status="candidate", reason=None,
                                        gameResponseVerified=False, samples=[row])

    def trace(self):
        self.run_helper.return_value = CompletedProcess([], 0, json.dumps(self.receipt))
        return self.adapter.pulse(self.action, focus=False, measurement_path=self.path, trace_xyz=True)

    def test_preserve_valid_trace(self):
        self.traced()
        self.assertEqual(self.trace(), self.receipt)
        self.assertEqual(json.loads(self.path.read_text()), self.receipt)

    def test_reject_repeated_observation(self):
        self.traced()
        self.receipt["xyzTrace"]["samples"] *= 2
        with self.assertRaisesRegex(wp.WaypointError, "measured feedback"):
            self.trace()
        self.run_helper.assert_called_once()
