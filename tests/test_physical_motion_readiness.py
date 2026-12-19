"""Offline movement readiness tests. No RIFT, window or reader access."""
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timedelta, timezone
import hashlib
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from scripts import physical_motion_readiness as readiness
from scripts import physical_rift as physical
from scripts import physical_survival_wire as scanner
from tests.test_physical_route_preview import native
from tests import test_physical_combat_watch as watch
from scripts.summarize_native_vitals_burst import BUILD_1182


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

    def combined(self, change=lambda frame: None, *, stale=False):
        session = self.root / "binding.txt"
        session.write_text(watch.NONCE)
        key = str(int(watch.PLAYER[1:], 16))
        self.args += ["--survival-session-file", str(session), "--unit-key", key, "--max-health", "100"]
        self.target["executableSha256"] = self.report["sourceBuildSha256"] = BUILD_1182
        self.report["identity"]["executableSha256"] = BUILD_1182
        now = datetime.now(timezone.utc)
        self.clock.now.side_effect = [now-timedelta(seconds=4), now]
        for i, row in enumerate(self.report["observations"]):
            end = now-timedelta(seconds=(2 if stale else 0)+.6-.2*i)
            row.update(unitKey=key, startedAtUtc=(end-timedelta(seconds=.1)).isoformat(),
                       completedAtUtc=end.isoformat())
        original = watch.sample

        def sample(seq, clock):
            frame = original(seq, clock)
            frame["player"].update(player=True, coordX=0., coordY=5., coordZ=0.)
            frame["combatLatch"].update(failureSequence=0, sparseSequence=0)
            change(frame)
            return frame

        self.enterContext(patch.object(watch, "sample", side_effect=sample))
        self.wire = self.enterContext(patch.object(readiness, "SurvivalWire"))
        self.feed = watch.Source()
        self.feed.mutate = lambda row: row.update(target=self.target)
        self.wire.return_value.__enter__.return_value = self.feed

    def test_combined_reports_three_same_owner_frames_and_no_private_data(self):
        self.combined()
        r = self.run_check(0)
        self.wire.assert_called_once_with(self.target, watch.NONCE, watch.PLAYER, compact=True, local_1182=True)
        self.assertEqual(r["survival"], dict(state="advancing", samples=3, health=100, healthMax=100,
                         combat=False, dead=False, attackSequence=0, failureSequence=0, sparseSequence=0))
        self.assertNotIn(watch.NONCE, json.dumps(r))
        self.assertNotIn(watch.PLAYER, json.dumps(r))
        self.assertFalse(r["navigationQualified"])
        self.assertEqual(self.inspect.call_count, 2)

    def test_packed_coverage_needs_a_binding_and_keeps_all_three_samples(self):
        self.args.append("--packed-coverage")
        self.assertEqual(self.run_check(2)["reason"], "packed-coverage-requires-survival")
        self.combined()
        result = self.run_check(0)
        self.wire.assert_called_once_with(self.target, watch.NONCE, watch.PLAYER, packed=True, local_1182=True)
        self.assertEqual(result["survival"]["samples"], 3)
        self.assertFalse(result["inputSent"] or result["executionEligible"])

    def test_publisher_ring_requires_binding_and_three_frames(self):
        self.args.append("--publisher-ring")
        self.assertEqual(self.run_check(2)["reason"], "publisher-ring-requires-survival")
        self.select.assert_not_called()
        self.combined()
        result = self.run_check(0)
        self.wire.assert_called_once_with(self.target, watch.NONCE, watch.PLAYER, ring=True, local_1182=True)
        self.assertEqual(result["survival"]["samples"], 3)
        self.assertFalse(result["navigationQualified"])

    def test_ring_conflicts_are_rejected_before_inspection(self):
        with redirect_stderr(StringIO()), self.assertRaises(SystemExit):
            readiness.main(self.args+["--publisher-ring", "--packed-coverage"])
        with self.assertRaisesRegex(ValueError, "mixed-survival-coverage"):
            readiness.inspect("SIM", 44888, ring=True, packed_coverage=True, survival_session_file="unused")
        with self.assertRaisesRegex(ValueError, "publisher-ring-requires-survival"):
            readiness.inspect("SIM", 44888, ring=1)
        self.select.assert_not_called()

    def test_ring_change_blocks_without_fallback_and_only_exposes_public_code(self):
        self.combined()
        self.args.append("--publisher-ring")
        self.feed.snapshot = Mock(side_effect=ValueError("survival-wire-ring-changed"))
        result = self.run_check(1)
        self.wire.assert_called_once_with(self.target, watch.NONCE, watch.PLAYER, ring=True, local_1182=True)
        self.feed.snapshot.assert_called_once()
        self.assertEqual(result["survival"]["failure"],
                         dict(stage="sample", attemptedSample=1, code="survival-wire-ring-changed"))
        private = ValueError("survival-wire-ring-changed-" + watch.NONCE)
        self.assertEqual(readiness._failure(private, "sample")["code"], "unclassified-source-failure")
        span = ValueError("survival-wire-ring-private-span")
        self.assertEqual(readiness._failure(span, "sample")["code"], str(span))

    def test_combined_sparse_and_recent_history_are_not_confirmed_death_or_new_damage(self):
        def change(f):
            latch = f["combatLatch"]
            for field, name in (("combat", "playerCombat"), ("dead", "playerDead")):
                del f["player"][field], latch[name]
                latch[name+"Observed"] = False
            latch.update(attackSequence=1, lastAttack=dict(kind="miss", clock=10.),
                         sparseSequence=f["sequence"], uncertainSequence=f["sequence"])
        self.combined(change)
        r = self.run_check(1)
        self.assertEqual(set(r["blockers"]), {"survival-unknown-combat", "survival-unknown-dead",
                                             "survival-recent-baseline-attack"})
        self.assertEqual(r["survival"]["attackSequence"], 1)
        self.assertIsNone(r["survival"]["dead"])

    def test_combined_keeps_transient_damage_target_failure_and_pose_disagreement(self):
        def change(f):
            if f["sequence"] >= 2:
                f["combatLatch"].update(attackSequence=1, lastAttack=dict(kind="damage", clock=10.4),
                                        failureSequence=1, uncertainSequence=1)
            if f["sequence"] == 2:
                f["player"].update(health=97, coordY=5.03)
                f.update(targetId=watch.A, target=dict(id=watch.A))
        self.combined(change)
        r = self.run_check(1)
        self.assertEqual((r["survival"]["health"], r["survival"]["failureSequence"]), (100, 1))
        self.assertTrue({"survival-unqualified", "survival-health", "survival-health-loss",
                         "survival-player-or-position", "survival-target", "survival-incoming",
                         "survival-source-failure"}
                        <= set(r["blockers"]))

    def test_combined_confirmed_combat_death_and_health_have_separate_blockers(self):
        def change(f):
            f["player"].update(combat=True, dead=True, health=0)
            f["combatLatch"].update(playerCombat=True, playerDead=True, deadSequence=1,
                                    engagementSequence=1, lastEngagementClock=10., lastDeadClock=10.)
        self.combined(change)
        result = self.run_check(1)
        self.assertEqual(result["survival"]["health"], 0)
        self.assertEqual(set(result["blockers"]), {"survival-dead", "survival-combat", "survival-health",
                                                   "survival-death-history", "survival-unqualified"})

    def test_combined_gap_cannot_claim_advancement(self):
        self.combined()
        def skip(row):
            row.update(target=self.target)
            if self.feed.seq == 1:
                self.feed.seq += 1
        self.feed.mutate = skip
        r = self.run_check(1)
        self.assertEqual(r["survival"]["samples"], 1)
        self.assertEqual(r["survival"]["state"], "unavailable")
        self.assertEqual(r["blockers"], ["survival-unavailable-or-stale"])
        self.assertEqual(r["survival"]["failure"],
                         dict(stage="sample", attemptedSample=2, code="survival-sequence-gap"))

    def scanner_check(self, generations, expected):
        """Exercise snapshot's real advancement loop over invented scan results."""
        self.combined()
        memory = self.enterContext(patch.object(scanner.zone, "ReadOnlyWindowsProcess"))
        self.enterContext(patch.object(physical, "select_for_review", return_value=self.selection))
        self.enterContext(patch.object(scanner, "_locations", return_value=[]))
        reader = memory.return_value.__enter__.return_value
        series = iter(generations)

        def scan(*args, **kwargs):
            seq = next(series)
            frame = watch.sample(seq, 10.+seq*.05)
            raw = watch.wire(frame).split(b"\0")[0]
            reader.read.return_value = raw
            return {seq: (raw, scanner.live.decode_frame(raw, watch.NONCE, watch.PLAYER), 123)}

        self.enterContext(patch.object(scanner, "_scan", side_effect=scan))
        self.wire.return_value.__enter__.return_value = self.enterContext(
            scanner.SurvivalWire(self.target, watch.NONCE, watch.PLAYER, compact=True, local_1182=True))
        return self.run_check(expected)

    def test_duplicate_waits_for_next_source_frame_instead_of_accepting_replay(self):
        result = self.scanner_check([1, 1, 2, 2, 3], 0)
        self.assertEqual(result["survival"]["samples"], 3)
        self.assertNotIn("failure", result["survival"])

    def test_scanner_gap_after_duplicate_preserves_real_veto(self):
        result = self.scanner_check([1, 1, 3], 1)
        self.assertEqual(result["survival"]["samples"], 1)
        self.assertEqual(result["survival"]["failure"], dict(
            stage="sample", attemptedSample=2, code="survival-wire-sequence-gap-or-regression"))

    def test_duplicate_timeout_retained_when_final_owner_check_also_fails(self):
        self.combined()
        def fail_second(row):
            row.update(target=self.target)
            if self.feed.seq == 2:
                raise ValueError("survival-wire-frame-not-advanced")
        self.feed.mutate = fail_second
        self.wire.return_value.__exit__.side_effect = ValueError("survival-wire-target-changed")
        result = self.run_check(1)
        self.assertIn("survival-owner-recheck-failed", result["blockers"])
        self.assertEqual(result["survival"]["failure"],
                         dict(stage="sample", attemptedSample=2, code="survival-wire-frame-not-advanced"))

    def test_known_prefix_cannot_leak_private_source_details(self):
        self.combined()
        self.feed.snapshot = Mock(side_effect=ValueError("survival-wire-wire-changed-" + watch.NONCE))
        result = self.run_check(1)
        self.assertEqual(result["survival"]["failure"],
                         dict(stage="sample", attemptedSample=1, code="unclassified-source-failure"))
        self.assertNotIn(watch.NONCE, json.dumps(result))

    def test_unlatched_player_death_is_distinct_from_source_delay(self):
        def death(frame):
            if frame["sequence"] == 2:
                frame.update(deathScope="exact-unit-death/1", lastDeath=dict(
                    sequence=8, target=watch.PLAYER.lower(), clock=frame["frameTime"]-.01))
        self.combined(death)
        result = self.run_check(1)
        self.assertEqual(result["survival"]["samples"], 1)
        self.assertEqual(result["survival"]["failure"], dict(
            stage="sample", attemptedSample=2, code="combat-watch-unlatched-player-death"))
        self.assertNotIn(watch.PLAYER.lower(), json.dumps(result))

    def test_combined_rejects_unknown_owner(self):
        self.combined()
        self.feed.mutate = lambda row: row.update(target=dict(self.target, hwnd=33))
        r = self.run_check(1)
        self.assertEqual(r["player"]["state"], "stationary-candidate")
        self.assertEqual(r["survival"]["samples"], 0)
        self.assertIn("survival-unavailable-or-stale", r["blockers"])
        self.assertEqual(r["survival"]["failure"]["code"], "combat-watch-target-changed")

    def test_combined_native_pose_cannot_go_stale_waiting_for_wire(self):
        self.combined(stale=True)
        self.assertIn("survival-stale-native-pose", self.run_check(1)["blockers"])

    def test_combined_missing_player_and_window_survive_source_failure(self):
        self.combined()
        self.missing_player()
        self.inspect.side_effect = ValueError("movement-visible-client-required")
        self.wire.return_value.__enter__.side_effect = ValueError(watch.NONCE)
        r = self.run_check(1)
        self.assertTrue({"player-unit-missing", "minimized", "survival-unavailable"} <= set(r["blockers"]))
        self.assertNotIn(watch.NONCE, json.dumps(r))
        self.assertEqual(r["survival"]["failure"]["stage"], "open")
        self.assertEqual(r["player"]["possibleCauses"], ["logged-out", "loading"])

    def test_combined_requires_both_explicit_pins(self):
        self.args += ["--survival-session-file", str(self.root/"missing")]
        self.assertEqual(self.run_check(2)["reason"], "survival-pins-required")
        self.select.assert_not_called()

    def test_combined_rejects_changed_player_without_polling(self):
        self.combined()
        self.args[-3] = "44"
        r = self.run_check(1)
        self.assertEqual(self.feed.seq, 0)
        self.assertIn("survival-no-matching-stationary-player", r["blockers"])

    def test_combined_rejects_owner_change_at_close(self):
        self.combined()
        self.wire.return_value.__exit__.side_effect = ValueError("changed")
        self.assertIn("survival-owner-recheck-failed", self.run_check(1)["blockers"])
