"""Synthetic native and foreground receipts. No desktop or game access."""
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timedelta, timezone
from io import StringIO
from itertools import combinations
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts import physical_defense_window as window
from scripts import physical_survival_stream as stream
from tests.test_physical_survival_wire import NONCE, PLAYER, TARGET as WIRE_TARGET

NOW = datetime(2026, 12, 19, 6, 30, tzinfo=timezone.utc)
TICKS = int(NOW.timestamp())*10_000_000 + window.DOTNET_EPOCH
TARGET = dict(hostName="LEGION", processId=530, processStartUtcTicks="100", hwnd=700,
              executablePath=r"C:\game\rift_x64.exe", executableSha256="a"*64)
REVIEW = dict(target=TARGET, reviewTicks=TICKS-5_000_000, inputTick=7, imageSha256="B"*64,
              status="verified-awaiting-visual-review")
PIN = dict(pid=530, startTicks=100, sha256="A"*64, hwnd=700, foreground=True, isCloaked=False)
PROOF = dict(targetBefore=PIN, targetAfter=PIN, requestedBackend="wgc", machine="LEGION",
             imageSha256="B"*64, capturedStartedAtUtc=NOW.isoformat())
STOP = Path("owner.stop")


def stamp(offset):
    return (NOW-timedelta(milliseconds=offset)).isoformat()


def verify(r, sent=False):
    window._same_receipt(r, TARGET, 42, 100, REVIEW, 7, (12, 970), STOP,
                         operation="defend-4" if sent else "idle-check", sent=sent, now=NOW)


def native(sent=False):
    return dict(target=dict(machineName="LEGION", processId=530, processStartUtcTicks=100,
                            windowHandle=hex(700), executableSha256="A"*64,
                            executablePath=TARGET["executablePath"], isForeground=True),
                owner=dict(processId=12, processStartUtcTicks=970), stopFile=str(STOP),
                playerKey="42", selectedTargetKeyBefore="0", combat=sent, health=100, maximumHealth=100,
                status="completed" if sent else "ready", operation="defend-4" if sent else "idle-check",
                reason=None, reviewedInputTick=7, reviewTicks=REVIEW["reviewTicks"],
                keyDownInserted=sent, inputSent=sent, releaseSucceeded=True, desktopInputsDown=[],
                holdMilliseconds=40, responseVerified=False, sampledAtUtc=stamp(100),
                insertedAtUtc=stamp(60), releasedAtUtc=stamp(20), releasedInputTick=9,
                releaseFallback="not-needed-foreground")


class DefenseWindowTests(unittest.TestCase):
    def test_coverage_cli_reaches_only_the_requested_wire_mode(self):
        with tempfile.TemporaryDirectory() as tmp:
            session = Path(tmp)/"binding"
            session.write_text(NONCE, encoding="ascii")
            args = ["--target", "target.json", "--session-file", str(session),
                    "--review-dir", tmp, "--reviewed-image-sha256", "B"*64,
                    "--unit-key", str(int(PLAYER[1:], 16)), "--max-health", "100",
                    "--native-reader", __file__, "--output-dir", tmp]
            with patch.object(window, "_load", return_value=WIRE_TARGET), \
                    patch.object(window, "verified_review", return_value=REVIEW), \
                    patch.object(window.physical_rift, "is_local_host", return_value=True), \
                    patch.object(stream, "SurvivalWire", wraps=stream.SurvivalWire) as reader, \
                    patch.object(window.DefenseWindow, "__enter__") as enter, \
                    patch.object(window.DefenseWindow, "__exit__", return_value=False), redirect_stdout(StringIO()):
                enter.return_value.monitor.return_value = dict(action="watch", hazardous=False)
                for flags, options in (([], {}), (["--packed-coverage"], {"packed": True}),
                                       (["--publisher-ring"], {"ring": True})):
                    self.assertEqual(window.main(args+flags), 0)
                    reader.assert_called_with(WIRE_TARGET, NONCE, PLAYER, None, coverage_sha256=None,
                                              local_1182=False, compact=False, **options)

    def test_coverage_modes_are_exclusive(self):
        args = ["--target", "unused", "--review-dir", "unused", "--capture"]
        modes = (["--compact-coverage"], ["--coverage-sha256", "A"*64],
                 ["--packed-coverage"], ["--publisher-ring"])
        with patch.object(window, "_load", side_effect=AssertionError("must fail during parsing")):
            for first, second in combinations(modes, 2):
                with self.subTest(flags=first+second), redirect_stderr(StringIO()), self.assertRaises(SystemExit) as error:
                    window.main(args+first+second)
                self.assertEqual(error.exception.code, 2)

    def test_foreground_review_binds_exact_epoch_identity_digest_and_input(self):
        def review(proof=PROOF, meta=REVIEW, digest="B"*64, now=TICKS, tick=7):
            window._review_metadata(proof, meta, TARGET, digest, now, tick)
        review()
        for arg in [dict(proof=dict(PROOF, targetBefore=dict(PIN, pid=809))),
                    dict(proof=dict(PROOF, targetAfter=dict(PIN, foreground=False))),
                    dict(proof=dict(PROOF, targetAfter=dict(PIN, isCloaked=True))),
                    dict(proof=dict(PROOF, targetAfter=dict(PIN, hwnd=91))),
                    dict(meta=dict(REVIEW, reviewTicks=TICKS+1)), dict(now=TICKS+300000000),
                    dict(now=TICKS-1), dict(tick=8), dict(digest="A"*64)]:
            with self.subTest(arg=arg), self.assertRaises(window.DefenseError):
                review(**arg)

    def test_receipt_requires_exact_native_owner_health_selection_and_clean_release(self):
        r = native()
        verify(r)
        for edit in [dict(playerKey="41"), dict(target=dict(r["target"], windowHandle="0x20")),
                     dict(target=dict(r["target"], isForeground=False)), dict(status="blocked"),
                     dict(health=99), dict(combat=True), dict(selectedTargetKeyBefore="7"),
                     dict(stopFile="wrong"), dict(owner=dict(processId=12, processStartUtcTicks=969)),
                     dict(reviewedInputTick=6), dict(holdMilliseconds=50), dict(sampledAtUtc=stamp(601)),
                     dict(sampledAtUtc=stamp(-1)), dict(inputSent=True), dict(releaseSucceeded=False),
                     dict(desktopInputsDown=["other"])]:
            with self.subTest(edit=edit), self.assertRaises(window.DefenseError):
                verify(dict(r, **edit))

    def test_new_native_alert_is_a_separate_no_input_receipt(self):
        alert = dict(native(), status="guard-alert", reason="combat-or-health-changed", combat=True)
        verify(alert)
        verify(dict(alert, combat=False, health=80))
        for edit in (dict(combat=False), dict(reason=None), dict(health=0), dict(combat=1),
                     dict(inputSent=True), dict(selectedTargetKeyBefore="3"), dict(keyDownInserted=True)):
            with self.subTest(edit=edit), self.assertRaises(window.DefenseError):
                verify(dict(alert, **edit))

    def test_actual_press_has_timing_and_foreground_release(self):
        r = native(True)
        verify(r, True)
        for edit in [dict(combat=False), dict(health=0), dict(releaseFallback="unavailable"),
                     dict(releasedInputTick=None), dict(insertedAtUtc=stamp(18)),
                     dict(sampledAtUtc=stamp(320), insertedAtUtc=stamp(310)),
                     dict(releasedAtUtc=stamp(-2)), dict(keyDownInserted=False)]:
            with self.subTest(edit=edit), self.assertRaises(window.DefenseError):
                verify(dict(r, **edit), True)

    def test_hazard_stops_motion_and_operator_stop_revokes_both(self):
        with tempfile.TemporaryDirectory() as tmp:
            signal = window.StopSignal(Path(tmp))
            signal.release_motion()
            self.assertTrue(signal.movement_file.is_file())
            self.assertFalse(signal.stop_file.exists())
            self.assertFalse(signal.is_set())
            signal.set()
            signal.set()
            self.assertTrue(signal.stop_file.is_file())
            self.assertTrue(signal.is_set())

    def test_no_armed_flag_by_default(self):
        with patch.object(window, "_owner_start_ticks", return_value=17):
            def child(defend):
                return window._NativeWindow("reader", TARGET, 42, 100, REVIEW, window.StopSignal(Path(".")), defend)
            self.assertNotIn("--execute", child(False).args)
            self.assertEqual(child(True).args.count("--execute"), 1)
            self.assertNotIn("--attack-ticks", child(True).args)
            self.assertNotIn("--nonce", child(True).args)
            self.assertIn("--standby", child(True).args)


if __name__ == "__main__":
    unittest.main()
