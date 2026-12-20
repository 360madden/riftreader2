"""Synthetic native and foreground receipts. No desktop or game access."""
from contextlib import contextmanager, redirect_stderr, redirect_stdout
from datetime import datetime, timedelta, timezone
from io import StringIO
from itertools import combinations
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from scripts import physical_defense_window as window
from scripts import physical_survival_stream as stream
from tests import test_physical_defense_encounter as encounter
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
                enter.return_value.closed_monitor_result.side_effect = lambda r: r
                enter.return_value.monitor.return_value = dict(action="watch", hazardous=False)
                for flags, options in (([], {}), (["--packed-coverage"], {"packed": True}),
                                       (["--publisher-ring"], {"ring": True}),
                                       (["--publisher-ring", "--local-identity-1182"], {"ring": True})):
                    self.assertEqual(window.main(args+flags), 0)
                    reader.assert_called_with(WIRE_TARGET, NONCE, PLAYER, None, coverage_sha256=None,
                                              local_1182="--local-identity-1182" in flags, compact=False, **options)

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

    def test_standby_requires_final_guard_before_single_strike_write(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(window, "_owner_start_ticks", return_value=970), \
                patch.object(window, "last_input", side_effect=[7, 7, 9]), patch.object(window, "datetime") as clock:
            stop = window.StopSignal(Path(tmp))
            child = window._NativeWindow("reader", TARGET, 42, 100, REVIEW, stop, True)
            child.owner = (12, 970)
            child.process, child.lines = Mock(), Mock()
            clock.now.return_value = NOW
            reply = dict(native(True), stopFile=str(stop.stop_file))
            child.lines.get.return_value = json.dumps(reply).encode()
            with self.assertRaisesRegex(window.DefenseError, "missing-strike-guard"):
                child.call("strike 100")
            guard = Mock(side_effect=child.process.stdin.write.assert_not_called)
            self.assertEqual(child.call("strike 100", before_strike=guard), reply)
            with self.assertRaisesRegex(window.DefenseError, "stopped"):
                child.call("strike 100", before_strike=guard)
            guard.assert_called_once_with()
            child.process.stdin.write.assert_called_once_with(b"strike 100\n")
            self.assertEqual(child.tick, 9)


class MonitorBoundaryTests(unittest.TestCase):
    """Use the ordered stream, sparse observations, policy and simulated native receipts."""
    def setUp(self):
        self.feed = encounter.EncounterTests()
        self.addCleanup(self.feed.doCleanups)
        self.feed.setUp()
        self.w, self.src = self.feed.w, self.feed.src

    def arrival(self, seconds, *, age=5., packet=None, verify=None, turn=False):
        start = self.src.clock
        original = self.w.stream.next

        def utc():
            return self.w.review["reviewTicks"]+round((age+self.src.clock-start)*window.TICKS_PER_SECOND)

        def standby(message, **kwargs):
            if message == "idle 37":
                self.feed.commands.append(message)
                return self.src.native(operation="idle-check", combat=False)
            return self.feed.native(message, **kwargs)

        def read():
            request = self.w.stream._finish_after
            final = request is not None and self.src.clock > request
            options = packet(self.src.sequence+1, final) if packet else {}
            self.feed.push(**{"combat": False, "final": final, **options})
            return original()

        self.enterContext(patch.object(window, "utc_ticks", side_effect=utc))
        self.enterContext(patch.object(self.w.native, "call", side_effect=standby))
        self.enterContext(patch.object(self.w.stream, "next", side_effect=read))
        return self.w.finish_after_arrival(seconds, verify or (lambda frame: None), turn=turn)

    def test_settled_turn_uses_same_owner_and_only_one_close_marker(self):
        result = self.arrival(15, age=25.5, turn=True)
        self.assertEqual((result["status"], result["seconds"], result["nativeChecks"]), ("clipped", 1, 2))
        self.assertEqual(self.feed.commands, ["idle 37"]*3)
        self.assertEqual(self.w.motion_finish["postTurnWatch"]["seconds"], 1)
        self.assertNotIn("postArrivalWatch", self.w.motion_finish)

    def test_attack_after_turn_cannot_be_a_clean_turn_completion(self):
        def packet(seq, _):
            return dict(incoming=seq == 4, combat=seq >= 5, hp=96 if seq >= 4 else 100, hit=seq == 8)

        with self.assertRaisesRegex(window.DefenseError, "post-turn-hazard"):
            self.arrival(3, packet=packet, turn=True)
        self.assertEqual([m.split()[0] for m in self.feed.commands], ["idle", "ready", "strike"])
        self.assertTrue(self.w.stop.is_set())
        self.assertIsNone(self.w.motion_finish)
        self.assertEqual(self.w.policy.attempts, 1)

    def test_arrival_watch_clips_to_original_review_and_consumes_terminal_read(self):
        seen = []
        result = self.arrival(24, age=25.5, verify=lambda f: seen.append(f["sequence"]))
        self.assertEqual((result["status"], result["seconds"], result["nativeChecks"]), ("clipped", 1, 2))
        self.assertEqual(self.feed.commands, ["idle 37"]*3)  # two during the watch and one before close
        self.assertEqual(seen, list(range(2, self.w.motion_finish["sequence"]+1)))
        self.assertEqual(seen[-1], self.w.stream.records()[-1].report["sequence"])
        self.w.stream._thread.join(timeout=1)
        self.assertFalse(self.w.stream._thread.is_alive())
        self.assertGreater(self.w.remaining(), 0)
        with self.assertRaisesRegex(window.DefenseError, "invalid-arrival-watch"):
            self.w.finish_after_arrival(1, lambda _: None)
        self.assertEqual(len(self.feed.commands), 3)

    def test_insufficient_time_preserves_close_without_extra_native_calls(self):
        result = self.arrival(5, age=26.01)
        self.assertEqual((result["status"], result["seconds"]), ("insufficient-review-time", 0))
        self.assertEqual(self.feed.commands, [])
        self.assertEqual(self.w.motion_finish["postArrivalWatch"]["nativeChecks"], 0)
        self.assertEqual(self.w.motion_finish["sequence"], 4)

    def test_late_stop_revokes_completed_watch_after_sampler_shutdown(self):
        result = self.arrival(1)
        self.assertEqual(result["status"], "completed")
        self.feed.stream_context.close()
        self.w.check_closed()
        self.w.stop.stop_file.touch()
        with self.assertRaisesRegex(window.DefenseError, "expired-or-stopped-at-close"):
            self.w.check_closed()
        self.assertEqual(self.feed.commands, ["idle 37"]*3)

    def test_arrival_watch_delayed_damage_allows_one_defense_and_no_clean_close(self):
        def packet(seq, _):
            return dict(incoming=seq == 4, combat=seq >= 5, hp=96 if seq >= 4 else 100, hit=seq == 8)

        with self.assertRaisesRegex(window.DefenseError, "post-arrival-hazard"):
            self.arrival(5, packet=packet)
        self.assertEqual([m.split()[0] for m in self.feed.commands], ["idle", "ready", "strike"])
        self.assertTrue(self.w.hit["candidate"] and self.w.stop.is_set())
        self.assertIsNone(self.w.motion_finish)
        self.assertEqual(self.w.policy.attempts, 1)
        self.assertFalse(any(d["automaticResume"] for d in self.w.log))

    def test_hit_on_whole_close_row_never_restarts_expired_watch(self):
        with self.assertRaisesRegex(window.DefenseError, "post-arrival-hazard-at-close"):
            self.arrival(1, packet=lambda _, final: dict(incoming=final, combat=final))
        self.assertTrue(self.w.policy.directed_attack and self.w.stop.is_set())
        self.assertIsNone(self.w.motion_finish)
        self.assertEqual(self.feed.commands, ["idle 37"]*3)

    def test_position_loss_blocks_arrival_watch(self):
        def verify(frame):
            if frame["sequence"] == 3:
                raise window.DefenseError("lua-pose-disagreement")

        with self.assertRaisesRegex(window.DefenseError, "lua-pose-disagreement"):
            self.arrival(2, verify=verify)
        self.assertTrue(self.w.stop.is_set())
        self.assertEqual(self.feed.commands, ["idle 37"])
        self.assertIsNone(self.w.motion_finish)

    def test_operator_stop_during_arrival_watch_stays_latched(self):
        def packet(*_):
            self.w.stop.set()
            return dict(incoming=True, combat=True)

        with self.assertRaisesRegex(window.DefenseError, "operator-stop"):
            self.arrival(3, packet=packet)
        self.assertTrue(self.w.stop.is_set() and self.w.stop.stop_file.is_file())
        self.assertEqual(self.feed.commands, ["idle 37"])
        self.assertIsNone(self.w.release)

    def single_read(self, incoming):
        # One read crosses the requested 100 ms deadline at +200 ms.
        receive = self.w.stream.next

        def next_packet():
            self.feed.push(combat=incoming, incoming=incoming)
            return receive()

        def idle(message):
            self.assertEqual(message, "idle 37")
            self.feed.commands.append(message)
            return self.src.native(operation="idle-check", combat=False)

        self.enterContext(patch.object(self.w.stream, "next", side_effect=next_packet))
        self.enterContext(patch.object(self.w.native, "call", side_effect=idle))

    def test_attack_on_final_consumed_frame_does_not_start_late_preflight(self):
        self.single_read(True)
        summary = self.w.monitor(.1)
        self.assertTrue(summary["hazardous"] and self.w.policy.directed_attack)
        self.assertEqual(summary["action"], "release-motion")
        self.assertFalse(summary["release"])
        self.assertEqual(self.feed.commands, ["idle 37"])

    def test_preflight_overrunning_deadline_cannot_strike(self):
        self.feed.push(incoming=True)
        with self.assertRaisesRegex(window.DefenseError, "monitor-expired-during-preflight"):
            self.w.monitor(.05)  # ready receipt takes 80 ms
        self.assertEqual(self.feed.commands, ["ready 37 0"])
        self.assertIsNone(self.w.release)

    def test_draining_attack_across_deadline_cannot_start_ready(self):
        self.feed.push(incoming=True)
        receive = self.w.stream.next

        def delayed():
            self.src.clock += .08
            return receive()

        with patch.object(self.w.stream, "next", side_effect=delayed):
            report = self.w.monitor(.05)
        self.assertTrue(self.w.policy.directed_attack and report["hazardous"])
        self.assertFalse(self.feed.commands)

    def test_ready_must_not_consume_the_review_reserve(self):
        self.feed.push(incoming=True)
        initial = self.src.clock
        with patch.object(self.w, "remaining", side_effect=lambda: 1.55-(self.src.clock-initial)), \
                self.assertRaisesRegex(window.DefenseError, "monitor-expired-during-preflight"):
            self.w.monitor(24.)
        self.assertEqual(self.feed.commands, ["ready 37 0"])
        self.assertIsNone(self.w.release)

    def test_expiring_review_cannot_report_an_empty_watch(self):
        with patch.object(self.w, "remaining", return_value=1.5), \
                self.assertRaisesRegex(window.DefenseError, "no-monitor-idle-check"):
            self.w.monitor(24.)
        self.assertFalse(self.feed.commands)

    def run_cli(self, *, late_attack=False, stale=False, expired=False, failed=False, death=False):
        self.single_read(False)
        binding = self.w.root/"binding"
        binding.write_text(NONCE, encoding="ascii")
        args = ["--target", "unused", "--review-dir", "unused", "--session-file", str(binding),
                "--unit-key", str(self.w.key), "--max-health", "100", "--native-reader", __file__,
                "--output-dir", str(self.w.root), "--reviewed-image-sha256", "B"*64,
                "--defend", "--seconds", ".1"]

        @contextmanager
        def owner(*args, **kwargs):
            yield self.w
            # After monitor() returns, a final in-flight row can still be accepted.
            if late_attack:
                self.feed.push(incoming=True, hp=93)
            if death:
                self.feed.push(hp=0, fatal=True)
            if failed:
                self.feed.feed.final_error = stream.StreamError("close-failed")
            self.src.clock += .01
            self.feed.stream_context.close()
            if stale:
                self.src.clock += .61
            if expired:
                self.w.remaining = lambda: 0.

        output = StringIO()
        with patch.object(window, "_load", return_value=TARGET), \
                patch.object(window, "verified_review", return_value=REVIEW), \
                patch.object(window, "DefenseWindow", owner), redirect_stdout(output):
            code = window.main(args)
        self.assertEqual(self.feed.commands, ["idle 37"])
        return code, json.loads(output.getvalue())

    def test_clean_join_includes_the_last_sample(self):
        code, report = self.run_cli()
        self.assertEqual((code, report["action"], report["samples"]), (0, "watch", 4))
        self.assertFalse(report["hazardous"])
        self.assertFalse(report["defenseActive"] or report["automaticResume"])
        self.assertEqual(report["survival"]["lastObservedHealth"], 100)
        self.assertIsNone(report["survival"]["lastObservedDead"])
        self.assertIsNone(report["survival"]["incomingAfterReleaseBarrier"])

    def test_close_time_damage_revokes_success_without_another_command(self):
        code, report = self.run_cli(late_attack=True)
        self.assertEqual((code, report["action"], report["reason"]), (3, "halt", "hazard-at-monitor-close"))
        self.assertEqual(report["samples"], len(self.w.stream.records()))
        self.assertTrue(report["hazardous"] and report["STOP"])
        self.assertFalse(report["release"] or report["automaticResume"])
        state = report["survival"]
        self.assertEqual((state["lastObservedHealth"], state["incomingEvents"]), (93, 1))
        self.assertTrue(state["healthLossObserved"])
        self.assertFalse(state["strikeReleaseVerified"] or report["defenseActive"])

    def test_queued_death_survives_a_failed_close(self):
        code, report = self.run_cli(death=True)
        self.assertEqual(code, 2)
        self.assertTrue(report["survival"]["playerDeathSignal"])
        self.assertEqual(report["survival"]["feedFailure"], "survival-stream-dead")
        self.assertIsNone(report["survival"]["lastObservedHealth"])
        self.assertFalse(report["defenseActive"] or report["automaticResume"])

    def test_stale_join_is_not_clean(self):
        code, report = self.run_cli(stale=True)
        self.assertEqual((code, report["reason"]), (2, "stale-monitor-close"))

    def test_expired_review_at_close_is_not_clean(self):
        code, report = self.run_cli(expired=True)
        self.assertEqual((code, report["reason"]), (2, "expired-or-stopped-at-close"))

    def test_failed_join_is_not_clean(self):
        code, report = self.run_cli(failed=True)
        self.assertEqual((code, report["reason"]), (2, "close-failed"))
        self.assertEqual(report["survival"]["feedFailure"], "close-failed")
        self.assertIsNone(report["survival"]["lastObservedHealth"])
        self.assertIsNone(report["survival"]["playerDeathSignal"])


if __name__ == "__main__":
    unittest.main()
