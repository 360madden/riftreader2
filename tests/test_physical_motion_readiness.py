"""Offline movement readiness tests. No RIFT, window or reader access."""
from contextlib import redirect_stdout
from datetime import datetime
import hashlib
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from scripts import physical_motion_readiness as readiness
from scripts import physical_rift as physical
from tests.test_physical_route_preview import native


class MinimizedWindowTests(unittest.TestCase):
    def test_iconic_result_requires_same_process(self):
        target = dict(hwnd=456, processId=44888)
        user = Mock()
        user.IsIconic.return_value = 1

        def owner(hwnd, value):
            self.assertEqual(hwnd.value, target["hwnd"])
            value._obj.value = 44888
            return 1

        user.GetWindowThreadProcessId.side_effect = owner
        with patch.object(readiness.ctypes, "WinDLL", create=True, return_value=user):
            self.assertTrue(readiness._minimized(target))
            with self.assertRaisesRegex(ValueError, "owner-changed"):
                readiness._minimized(dict(target, processId=1))


class ReadinessTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.path = self.root / "position.json"
        self.reader = self.root / "reader.exe"
        self.reader.touch()
        self.report = native()
        self.report["observations"][1].update(x=0, y=5, z=0)
        self.report["observations"].append(dict(
            self.report["observations"][1], index=3, startedAtUtc="2026-11-11T07:06:42.400Z",
            completedAtUtc="2026-11-11T07:06:42.500Z"))
        self.report.update(requestedSamples=3, completedSamples=3)
        self.target = dict(self.report["identity"], hostName="SIM", hwnd=456)
        self.target["processStartUtcTicks"] = str(self.target["processStartUtcTicks"])
        self.selection = dict(status="ready", target=self.target, ownerHost="SIM")
        self.enterContext(patch.object(physical.socket, "gethostname", return_value="SIM"))
        self.select = self.enterContext(patch.object(physical, "select_physical", return_value=self.selection))
        self.window = dict(target=dict(isForeground=True), desktopInputsDown=[])
        self.inspect = self.enterContext(patch.object(physical, "inspect_movement_target",
                                                      return_value=self.window))
        self.iconic = self.enterContext(patch.object(readiness, "_minimized", return_value=True))
        self.read = self.enterContext(patch.object(physical, "read_native", side_effect=self.capture))
        self.clock = self.enterContext(patch.object(readiness, "datetime"))
        self.clock.now.side_effect = [datetime.fromisoformat(t) for t in
                                     ("2026-11-11T07:06:41Z", "2026-11-11T07:06:43Z")]
        self.args = ["--expected-host", "SIM", "--physical-pid", "44888", "--output", str(self.path),
                     "--native-reader", str(self.reader)]

    def capture(self, selection, kind, output, **kwargs):
        self.assertEqual((selection, kind, output), (self.selection, "position", self.path))
        self.assertEqual(kwargs, dict(samples=3, interval_ms=150, native_reader=self.reader))
        self.path.write_text(json.dumps(self.report))
        return dict(status="complete", nativeOutput=str(self.path), target=self.target, nativeRead=kind,
                    nativeSourceSha256=hashlib.sha256(self.path.read_bytes()).hexdigest())

    def run_check(self, expected):
        with redirect_stdout(StringIO()) as stream:
            code = readiness.main(self.args)
        self.assertEqual(code, expected, stream.getvalue())
        result = json.loads(stream.getvalue())
        for flag in ("inputSent", "focusRequested", "executionEligible"):
            self.assertIs(result[flag], False)
        return result

    def missing_player(self, detail='{"error":"Player unit key missing."}'):
        self.read.side_effect = None
        self.read.return_value = dict(status="blocked", reason="native-reader-failed", exitCode=2,
                                      target=self.target, detail=detail)

    def test_window_and_missing_unit_are_reported_together(self):
        self.inspect.side_effect = ValueError("movement-visible-client-required")
        self.missing_player()
        r = self.run_check(1)
        self.assertEqual(r["blockers"], ["minimized", "player-unit-missing"])
        self.assertEqual(self.iconic.call_count, 2)
        self.assertEqual(self.select.call_count, 2)
        self.assertEqual(self.read.call_count, 1)

    def test_not_visible_is_not_necessarily_minimized_or_logged_out(self):
        self.iconic.return_value = False
        self.inspect.side_effect = ValueError("movement-visible-client-required")
        r = self.run_check(1)
        self.assertEqual(r["blockers"], ["visible-client-required"])
        self.assertEqual(r["player"]["state"], "stationary-candidate")

    def test_minimized_with_player(self):
        self.inspect.side_effect = ValueError("movement-visible-client-required")
        self.assertEqual(self.run_check(1)["blockers"], ["minimized"])

    def test_missing_player_with_visible_window(self):
        self.missing_player()
        self.assertEqual(self.run_check(1)["blockers"], ["player-unit-missing"])

    def test_other_failure_does_not_imply_missing_player(self):
        self.missing_player('{"error":"Player unit key missing.","error":"other"}')
        self.assertEqual(self.run_check(1)["blockers"], ["position-unavailable"])

    def test_ready_stationary_candidate_bracketed_by_two_checks(self):
        r = self.run_check(0)
        self.assertEqual(r["player"]["lastXYZ"], {"x": 0, "y": 5, "z": 0})
        self.assertEqual(r["player"]["sha256"], hashlib.sha256(self.path.read_bytes()).hexdigest().upper())
        self.assertEqual(self.inspect.call_count, 2)
        self.inspect.assert_called_with(self.target, native_reader=self.reader)
        self.iconic.assert_not_called()

    def test_y_excursion_and_background_or_held_input_block(self):
        self.report["observations"][1]["y"] += .01
        self.inspect.side_effect = [dict(target=dict(isForeground=False), desktopInputsDown=["w"]), self.window]
        self.assertEqual(self.run_check(1)["blockers"], ["background", "inputs-held", "position-changing"])

    def test_wrong_host_and_implicit_pid_fail_before_selection(self):
        for host, pid in (("OTHER", 44888), ("SIM", None), ("SIM", True)):
            with self.assertRaises(ValueError):
                readiness.inspect(host, pid)
        self.select.assert_not_called()
        self.read.assert_not_called()

    def test_saved_position_is_never_reused(self):
        self.path.write_text("keep")
        self.assertEqual(self.run_check(2)["reason"], "fresh-position-output-required")
        self.assertEqual(self.path.read_text(), "keep")
        self.select.assert_not_called()

    def test_wrong_window_after_read_rejects_both_observations(self):
        self.select.side_effect = [self.selection, dict(self.selection, target=dict(self.target, hwnd=12))]
        self.assertEqual(self.run_check(2)["reason"], "target-changed")

    def test_unknown_inspection_failure_is_not_a_minimized_window(self):
        self.inspect.side_effect = ValueError("movement-inspection-identity-mismatch")
        self.assertEqual(self.run_check(2)["reason"], "movement-inspection-identity-mismatch")
        self.read.assert_not_called()

    def test_stale_capture_is_rejected(self):
        self.clock.now.side_effect = None
        self.clock.now.return_value = datetime.fromisoformat("2026-11-11T07:06:43Z")
        self.assertEqual(self.run_check(2)["reason"], "position-source-or-time-mismatch")

    def test_unrelated_position_source_is_rejected(self):
        self.report["identity"]["processStartUtcTicks"] += 1
        self.assertEqual(self.run_check(2)["reason"], "position-source-or-time-mismatch")
