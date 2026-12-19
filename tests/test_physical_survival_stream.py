"""Offline RR2SURV1 source with a deterministic in-flight read. No process access."""
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
from queue import Empty, Queue
import threading
import time
import unittest
from unittest.mock import patch
import uuid

from scripts import physical_survival_stream as stream
from scripts.physical_combat_watch import SWEEP_ID
from scripts.survival_live import decode_frame
from tests.test_physical_combat_watch import A, B, sample
from tests.test_physical_survival_wire import TARGET, PLAYER, wire


class Feed:
    def __init__(self, nonce):
        self.nonce = nonce
        self.requests, self.frames = Queue(), Queue()
        self.closed = False
        self.last = None
        self.final_error = None

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.closed = True
        if self.final_error:
            raise self.final_error

    def push(self, frame):
        self.requests.get(timeout=1)
        self.frames.put(frame)

    def snapshot(self):
        self.requests.put(True)
        begin = datetime.now(timezone.utc)
        while True:
            try:
                frame = self.frames.get(timeout=.005)
                break
            except Empty:
                if self.closing.is_set():
                    # The last in-flight acquisition can still succeed during close.
                    frame = deepcopy(self.last or sample())
                    if self.last:
                        frame["sequence"] += 1
                        frame["frameTime"] += .01
                        latch = frame["combatLatch"]
                        if (not latch["playerCombatObserved"] or not latch["playerDeadObserved"]):
                            latch["uncertainSequence"] += 1
                            if "sparseSequence" in latch:
                                latch["sparseSequence"] += 1
                    break
        if isinstance(frame, Exception):
            raise frame
        first = self.last is None
        self.last = frame
        frame["sessionId"] = self.nonce
        raw = wire(frame).split(b"\0")[0]
        decoded = decode_frame(raw, self.nonce, PLAYER)
        return dict(target=TARGET, sessionId=self.nonce, playerId=PLAYER, epoch=frame["epoch"],
                    sequence=frame["sequence"], frameTime=frame["frameTime"], snapshot=frame,
                    wire=raw, frameSha256=decoded["frameSha256"],
                    wireSha256=hashlib.sha256(raw).hexdigest().upper(),
                    baseline=first, telemetryReady=not first, STOP=True, inputSent=False, executionEligible=False,
                    acquisition=dict(hostReadStartedUtc=begin.isoformat(), selectedSequence=frame["sequence"],
                                     elapsedMilliseconds=.2, hostReadCompletedUtc=datetime.now(timezone.utc).isoformat()))


def sparse(seq=1, **options):
    frame = sample(seq, 10+(seq-1)*.027, **options)
    latch = frame["combatLatch"]
    for field, key in (("combat", "playerCombat"), ("dead", "playerDead")):
        del frame["player"][field], latch[key]
        latch[key+"Observed"] = False
    latch.update(uncertainSequence=seq, sparseSequence=seq, failureSequence=0)
    return frame


class StreamTests(unittest.TestCase):
    def setUp(self):
        self.nonce = uuid.uuid4().hex
        self.feed = Feed(self.nonce)
        self.reader = self.enterContext(patch.object(stream, "SurvivalWire", return_value=self.feed))
        self.alerts, self.failures = [], []
        self.fatal = threading.Event()
        self.s = self.make(self.nonce)
        self.feed.closing = self.s._closing

    def make(self, nonce, **options):
        def fail(reason):
            self.failures.append(reason)
            self.fatal.set()
        return stream.SurvivalStream(TARGET, nonce, PLAYER, on_hazard=self.alerts.append,
                                     on_failure=fail, **options)

    def enable_sparse(self):
        self.s = self.make(self.nonce, allow_sparse=True)
        self.feed.closing = self.s._closing

    def read(self, frame):
        self.feed.push(frame)
        return self.s.next()

    def fresh(self):
        self.read(sample())
        return self.read(sample(2, 10.02))

    def test_worker_samples_while_foreground_busy_and_preserves_order(self):
        with self.s:
            self.fresh()
            self.feed.push(sample(3, 10.04, attacks=[(A, 10.03)]))
            self.feed.push(sample(4, 10.06, attacks=[(A, 10.03), (B, 10.05)]))
            self.feed.requests.get(timeout=1)
            self.assertTrue(self.s.hazardous)
            self.assertEqual([a.report["sequence"] for a in self.alerts], [3])
            self.assertEqual(self.s.pending(), 2)
            first = self.s.next()
            self.assertFalse(self.s.caught_up(first))
            second = self.s.next()
            self.assertTrue(self.s.caught_up(second))
            self.assertEqual([first.report["sequence"], second.report["sequence"]], [3, 4])
            self.s.require_current(second)
            self.assertEqual(self.s.pending(), 0)
            first.frame.clear()
            self.s.records()[0].report.clear()
        self.assertTrue(self.feed.closed)
        rows = self.s.records()
        self.assertEqual([r.report["sequence"] for r in rows], [1, 2, 3, 4, 5])
        self.assertEqual(rows[2].frame["sequence"], 3)
        self.assertTrue(all(a.started_at < a.sampled_at <= b.started_at for a, b in zip(rows, rows[1:])))
        self.assertFalse(self.failures)

    def test_receipt_barrier_ignores_buffered_inflight_and_same_generation_hits(self):
        with self.s:
            self.fresh()
            self.feed.push(sample(3, 10.04))
            self.feed.requests.get(timeout=1)  # frame 4 is in flight
            released = time.monotonic()
            self.feed.frames.put(sample(4, 10.06))
            self.feed.push(sample(5, 10.11, hits=[A]))
            self.feed.requests.get(timeout=1)
            self.s.mark_release(released, SWEEP_ID)
            for seq in (3, 4, 5):
                row = self.s.next()
                self.assertEqual(row.report["sequence"], seq)
                self.assertEqual(row.started_at > released, seq == 5)
                self.assertIsNone(self.s.hits(row))
            self.feed.frames.put(sample(6, 10.13, hits=[A]))
            self.assertIsNone(self.s.hits(self.s.next()))
            later = sample(7, 10.18, hits=[B])
            later["combatLatch"]["outgoingSequence"] = 2
            later["combatLatch"]["lastOutgoing"].update(firstSequence=2, sequence=2,
                                                         firstClock=10.17, clock=10.17)
            current = self.read(later)
            candidate = self.s.hits(current)
            self.assertEqual(candidate["baselineSequence"], 5)
            self.assertEqual(candidate["recipients"], [B])
            self.assertFalse(candidate["keyCausalityVerified"])
            self.assertIsNone(self.s.hits(current))

    def test_death_stops_without_transition_to_motion_release(self):
        with self.assertRaisesRegex(stream.StreamError, "dead"), self.s:
            self.fresh()
            dead = sample(3, 10.04)
            dead["player"].update(dead=True, health=0)
            dead["combatLatch"].update(playerDead=True, deadSequence=1, lastDeadClock=10.03)
            self.feed.push(dead)
            self.assertTrue(self.fatal.wait(1))
            self.assertFalse(self.alerts)
            self.assertTrue(self.s.records()[-1].report["dead"])
            self.s.next()
        self.assertEqual(len(self.failures), 1)

    def test_recent_sparse_baseline_stops_motion_once_and_keeps_watching(self):
        self.enable_sparse()
        with self.s:
            attacks = [(A, 9.9)]
            baseline = self.read(sparse(1, attacks=attacks))
            self.assertFalse(baseline.report["incoming"])
            self.assertTrue(self.s.hazardous)
            self.assertEqual(self.alerts, [baseline])
            self.read(sparse(2, attacks=attacks))
            later = self.read(sparse(3, attacks=attacks+[(B, 10.03)]))
            self.assertEqual(later.report["incomingCount"], 1)
            self.assertEqual(later.report["attackers"], [B])
            self.assertEqual(self.alerts, [baseline])
            self.assertFalse(self.failures)

    def test_sparse_baseline_with_unlatched_player_death_fails_closed(self):
        self.enable_sparse()
        first = sparse()
        first.update(deathScope="exact-unit-death/1",
                     lastDeath=dict(sequence=17, target=PLAYER.lower(), clock=9.9))
        with self.assertRaisesRegex(stream.StreamError, "unlatched-player-death"), self.s:
            self.read(first)
        self.assertTrue(self.fatal.wait(1))
        self.assertFalse(self.alerts)

    def test_advancing_unlatched_death_overrides_full_health_and_missing_flags(self):
        self.enable_sparse()
        with self.assertRaisesRegex(stream.StreamError, "unlatched-player-death"), self.s:
            self.read(sparse())
            row = self.read(sparse(2))
            self.s.require_current(row)
            changed = sparse(3)
            changed.update(deathScope="exact-unit-death/1",
                           lastDeath=dict(sequence=1, target=PLAYER, clock=10.04))
            self.read(changed)
        self.assertTrue(self.fatal.wait(1))
        self.assertFalse(self.alerts)

    def test_global_and_player_death_sequences_are_independent(self):
        self.enable_sparse()
        first = sparse()
        first.update(deathScope="exact-unit-death/1", lastDeath=dict(sequence=17, target=PLAYER, clock=9.9))
        first["combatLatch"].update(deathSequence=1, lastDeathClock=9.9)
        with self.assertRaisesRegex(stream.StreamError, "survival-stream-dead"), self.s:
            self.read(first)
        self.assertTrue(self.fatal.wait(1))
        self.assertEqual(self.s.records()[0].report["counters"]["deathSequence"], 1)

    def test_aged_out_history_alone_does_not_revoke_a_new_window(self):
        with self.s:
            self.read(sample(1, 12.01, attacks=[(A, 10.)]))
            self.read(sample(2, 12.03, attacks=[(A, 10.)]))
            self.assertFalse(self.s.hazardous)
            self.assertFalse(self.alerts)

    def test_existing_combat_releases_motion_but_does_not_stop_observation(self):
        with self.s:
            combat = sample()
            combat["player"]["combat"] = True
            combat["combatLatch"].update(playerCombat=True, engagementSequence=1, lastEngagementClock=9.9)
            row = self.read(combat)
            self.assertFalse(row.report["alert"])
            self.assertTrue(self.s.hazardous)
            self.assertEqual(self.alerts, [row])
            self.assertIsNone(self.s.failure)

    def test_source_failure_wakes_waiter_even_when_queue_had_data(self):
        with self.assertRaisesRegex(stream.StreamError, "bad-pin"), self.s:
            self.feed.push(sample())
            self.feed.push(ValueError("bad-pin"))
            self.assertTrue(self.fatal.wait(1))
            self.s.next()
        self.assertEqual(len(self.s.records()), 1)
        self.assertEqual(self.failures, ["bad-pin"])

    def test_source_gap_is_never_bridged(self):
        with self.assertRaisesRegex(stream.StreamError, "gap"), self.s:
            self.read(sample())
            self.read(sample(3, 10.04))
        self.assertEqual(len(self.failures), 1)

    def test_packed_coverage_is_opt_in_and_preserves_binding_and_consecutive_frames(self):
        self.reader.assert_called_once_with(TARGET, self.nonce, PLAYER, None,
                                            coverage_sha256=None, local_1182=False, compact=False)
        self.s = self.make(self.nonce, packed=True, local_1182=True)
        self.feed.closing = self.s._closing
        self.reader.assert_called_with(TARGET, self.nonce, PLAYER, None, coverage_sha256=None,
                                       local_1182=True, compact=False, packed=True)
        with self.assertRaisesRegex(stream.StreamError, "gap"), self.s:
            self.s.require_current(self.fresh())
            self.read(sample(4, 10.04))
        self.assertTrue(self.s.hazardous)
        self.assertEqual(len(self.failures), 1)

    def test_packed_coverage_rejects_mixed_modes_before_opening_wire(self):
        for options in (dict(packed=0), dict(packed=1), dict(packed=None), dict(packed=True, compact=True),
                        dict(packed=True, coverage_sha256="A"*64), dict(packed=True, start_address=0x2000000)):
            with self.subTest(options=options), self.assertRaisesRegex(stream.StreamError, "invalid-packed-option"):
                self.make(self.nonce, **options)
        self.assertEqual(self.reader.call_count, 1)

    def test_ring_keeps_identity_checks_and_stops_on_skipped_generation(self):
        self.s = self.make(self.nonce, ring=True, local_1182=True)
        self.feed.closing = self.s._closing
        self.reader.assert_called_with(TARGET, self.nonce, PLAYER, None, coverage_sha256=None,
                                       local_1182=True, compact=False, ring=True)
        with self.assertRaisesRegex(stream.StreamError, "gap"), self.s:
            self.s.require_current(self.fresh())
            self.read(sample(4, 10.04))
        self.assertTrue(self.s.hazardous)
        self.assertEqual(len(self.failures), 1)

    def test_ring_excludes_every_other_coverage_mode(self):
        for options in (dict(ring=0), dict(ring=1), dict(ring=None), dict(ring=True, compact=True),
                        dict(ring=True, packed=True), dict(ring=True, coverage_sha256="A"*64),
                        dict(ring=True, start_address=0x2000000)):
            with self.subTest(options=options), self.assertRaisesRegex(stream.StreamError, "invalid-ring-option"):
                self.make(self.nonce, **options)
        self.assertEqual(self.reader.call_count, 1)

    def test_sparse_is_explicit_and_unknown_by_default(self):
        with self.assertRaisesRegex(stream.StreamError, "invalid-sparse-option"):
            self.make(self.nonce, allow_sparse=1)
        with self.assertRaisesRegex(stream.StreamError, "uncertain"), self.s:
            self.read(sparse())
        self.assertTrue(self.s.hazardous)

    def test_sparse_preserves_uncertainty_and_incoming_release(self):
        self.enable_sparse()
        with self.s:
            row = self.read(sparse())
            self.assertTrue(row.report["uncertain"])
            self.assertIsNone(row.report["combat"])
            self.assertIsNone(row.report["dead"])
            self.assertFalse(self.s.hazardous)
            attack = self.read(sparse(2, attacks=[(A, 10.01)]))
            self.assertTrue(self.s.hazardous)
            self.assertEqual(self.alerts, [attack])

    def test_sparse_still_rejects_hard_failure_even_without_flag_changes(self):
        self.enable_sparse()
        with self.assertRaisesRegex(stream.StreamError, "uncertain"), self.s:
            self.read(sparse())
            bad = sparse(2)
            bad["combatLatch"].update(sparseSequence=1, failureSequence=1)
            self.read(bad)
        self.assertTrue(self.s.hazardous)
        self.assertEqual(len(self.failures), 1)

    def test_sparse_does_not_bypass_release_marker(self):
        self.enable_sparse()
        with self.s:
            self.read(sparse())
            self.read(sparse(2))
            self.feed.requests.get(timeout=1)
            self.s.mark_release(time.monotonic(), SWEEP_ID)
            self.feed.frames.put(sparse(3))
            self.assertIsNone(self.s.hits(self.s.next()))
            self.assertIsNone(self.s.hits(self.read(sparse(4))))
            hit = self.s.hits(self.read(sparse(5, hits=[A])))
            self.assertEqual(hit["baselineSequence"], 4)
            self.assertEqual(hit["recipients"], [A])

    def test_clock_drift_is_terminal(self):
        with self.assertRaisesRegex(stream.StreamError, "clock-drift"), self.s:
            self.read(sample())
            self.read(sample(2, 10.55))

    def test_stale_backlog_cannot_be_refreshed_by_delivery(self):
        with self.assertRaisesRegex(stream.StreamError, "stale"), self.s:
            self.feed.push(sample())
            self.feed.requests.get(timeout=1)
            with patch.object(stream, "time") as clock:
                clock.monotonic.return_value = time.monotonic()+1
                self.s.next()
        self.assertEqual(len(self.failures), 1)

    def test_duplicate_reader_cannot_open_or_reuse_a_binding(self):
        with self.s:
            self.fresh()
            with self.assertRaisesRegex(stream.StreamError, "already-active"):
                with self.make(uuid.uuid4().hex):
                    self.fail("duplicate")
        with self.assertRaisesRegex(stream.StreamError, "binding-reused"):
            with self.make(self.nonce):
                self.fail("reuse")
        with self.assertRaisesRegex(stream.StreamError, "single-use"):
            with self.s:
                self.fail("restart")

    def test_queued_or_altered_rows_are_not_current(self):
        with self.assertRaisesRegex(stream.StreamError, "not-current"), self.s:
            row = self.fresh()
            self.feed.push(sample(3, 10.04))
            self.feed.requests.get(timeout=1)
            self.s.require_current(row)
        self.assertEqual(len(self.failures), 1)

    def test_altered_observation_is_not_accepted(self):
        with self.assertRaisesRegex(stream.StreamError, "wrong-observation"), self.s:
            row = self.fresh()
            row.report["health"] = 99
            self.s.require_current(row)

    def test_no_release_on_baseline(self):
        with self.assertRaisesRegex(stream.StreamError, "invalid-release"), self.s:
            self.read(sample())
            self.s.mark_release(time.monotonic(), SWEEP_ID)

    def test_bad_release_time_fails_closed(self):
        with self.assertRaisesRegex(stream.StreamError, "invalid-release"), self.s:
            row = self.fresh()
            self.s.mark_release(row.sampled_at, SWEEP_ID)

    def test_close_pin_failure_signals_stop(self):
        self.feed.final_error = ValueError("final-pin")
        with self.assertRaisesRegex(ValueError, "final-pin"), self.s:
            self.fresh()
        self.assertEqual(self.failures, ["final-pin"])

    def test_broken_hazard_callback_forces_terminal_stop(self):
        def broken(_):
            raise ValueError("release-failed")
        self.s._hazard = broken
        with self.assertRaisesRegex(stream.StreamError, "release-failed"), self.s:
            self.read(sample())
            self.read(sample(2, 10.02, attacks=[(A, 10.01)]))
        self.assertEqual(self.failures, ["release-failed"])
