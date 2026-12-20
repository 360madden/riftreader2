"""Exercise the final movement checks with an ordered synthetic survival feed."""
from pathlib import Path
from tempfile import TemporaryDirectory
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
import uuid

from scripts import guarded_terrain_waypoint as stage, physical_defense_window as defense
from scripts import physical_survival_stream as stream
from scripts.physical_combat_watch import SWEEP_ID, SWEEP_NAME
from tests.test_physical_survival_stream import A, Feed, PLAYER, TARGET, sparse


def frame(sequence, *, attacked=False):
    data = sparse(sequence, attacks=[(A, 10.04)] if attacked else [])
    data["player"].update(player=True, relation="friendly", level=45, calling="warrior",
                          power=40, coordX=3., coordY=10., coordZ=5.)
    data["catalog"]["entries"] = {SWEEP_ID: SWEEP_NAME}
    data["sweepingStrike"] = dict(status="learned", abilityId=SWEEP_ID, abilityName=SWEEP_NAME,
                                  sampledAt=data["frameTime"], catalogAt=data["frameTime"],
                                  readiness="unknown", castStatus="idle", detailMalformed=False,
                                  power=40, costPower=22)
    if attacked:
        data["player"].update(combat=True, health=96)
        latch = data["combatLatch"]
        latch.update(playerCombat=True, playerCombatObserved=True, engagementSequence=1,
                     lastEngagementClock=10.045)
        latch["lastAttack"].update(casterStatus="observed", casterRelation="hostile",
                                   casterLevel=15, casterType="U7EB7DDD94B39589F", damage=4)
    return data


class PendingSurvivalTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        session = uuid.uuid4().hex
        self.feed = Feed(session)
        self.enterContext(patch.object(stream, "SurvivalWire", return_value=self.feed))
        self.enterContext(patch.object(defense, "last_input", return_value=7))
        self.w = defense.DefenseWindow(TARGET, session, int(PLAYER[1:], 16), 100,
                                       root, Path(__file__), {}, defend=True)
        self.feed.closing = self.w.stream._closing
        self.w.native = SimpleNamespace(tick=7, owner=(99, 100), alert=False)
        self.w.remaining = Mock(return_value=12.)
        self.w.monitor = Mock()
        self.w.idle_check = Mock()
        self.gate = stage.MotionGate(self.w, Mock())

    def baseline(self):
        for sequence in (1, 2):
            self.feed.push(frame(sequence))
            self.w._next()
        self.w.stream.require_current(self.w.last)

    def queue(self, attacked):
        for sequence in (3, 4):
            self.feed.push(frame(sequence, attacked=attacked))
        self.feed.requests.get(timeout=1)  # both rows published, next read in flight
        self.assertEqual(self.w.stream.pending(), 2)

    def move(self, key="w"):
        cmd = [str(self.w.reader), "move-key", "--execute", "--no-focus", "--trace-xyz"]
        pose = SimpleNamespace(position=stage.wp.Position(3., 10., 5.), acquired=time.monotonic())
        self.gate.move(Mock(), cmd, SimpleNamespace(key=key, hold_ms=100), pose)

    def test_owner_stop_during_last_feed_check_blocks_every_movement_before_submit(self):
        with self.w.stream:
            self.baseline()
            current = self.w.stream.caught_up

            def request_stop(last):
                self.assertTrue(current(last))
                self.w.stop.stop_file.touch(exist_ok=False)
                return True

            # Install only after idle and entry checks. Simulate an external
            # owner writing owner.stop alone during the final feed comparison.
            self.gate.watch_entry = lambda _: setattr(self.w.stream, "caught_up", request_stop)
            with self.assertRaisesRegex(defense.DefenseError, "expired-or-stopped"):
                self.move("w")
            self.assertTrue(self.w.stop.stop_file.is_file())
            self.assertFalse(self.w.stop.movement_file.exists())
            for key in ("a", "d"):
                with self.assertRaisesRegex(defense.DefenseError, "expired-or-stopped"):
                    self.move(key)
            self.assertEqual(self.gate.pulses, 0)
            self.gate.pool.submit.assert_not_called()
            self.w.monitor.assert_not_called()

    def check_interruption(self):
        self.assertTrue(self.w.stop.movement_file.is_file())
        self.assertFalse(self.w.stop.is_set())
        self.assertIsNone(self.w.stream.failure)
        self.assertEqual([entry["sequence"] for entry in self.w.log], [1, 2, 3, 4])
        self.assertTrue(self.w.policy.directed_attack)
        self.assertEqual(defense._ready(self.w.last.frame, True), SWEEP_ID)
        with self.assertRaises(stage.wp.Stopped):
            self.gate.check()
        self.w.monitor.assert_called_once_with(6.)
        self.gate.pool.submit.assert_not_called()
        self.assertEqual(self.gate.pulses, 0)

    def test_attack_after_idle_reaches_monitor_once_without_motion(self):
        with self.w.stream:
            self.baseline()
            self.gate.watch_entry = lambda _: self.queue(True)
            with self.assertRaisesRegex(stage.wp.Stopped, "Encounter"):
                self.move()
            self.w.idle_check.assert_called_once()
            self.check_interruption()

    def at_final_input_tick(self, attacked):
        def final_tick():
            if not self.w.stream.pending() and self.w.last.report["sequence"] == 2:
                self.queue(attacked)
            return 7

        def arm(_):
            self.enterContext(patch.object(defense, "last_input", side_effect=final_tick))

        self.gate.watch_entry = arm
        self.gate.pool.submit.side_effect = AssertionError("motion request after new survival frame")

    def test_attack_during_final_foreground_check_preempts_turn_dispatch(self):
        with self.w.stream:
            self.baseline()
            self.at_final_input_tick(True)
            with self.assertRaisesRegex(stage.wp.Stopped, "Encounter"):
                self.move("d")
            self.check_interruption()

    def test_passive_row_during_final_foreground_check_vetoes_forward_dispatch(self):
        with self.w.stream:
            self.baseline()
            self.at_final_input_tick(False)
            with self.assertRaisesRegex(stage.wp.Stopped, "Observation changed"):
                self.move()
            self.assertEqual(self.w.last.report["sequence"], 4)
            self.assertEqual(self.gate.pulses, 0)
            self.gate.pool.submit.assert_not_called()
            self.w.monitor.assert_not_called()

    def test_attack_before_checkpoint_never_builds_lane(self):
        with self.w.stream, patch.object(stage, "MotionGate", return_value=self.gate), \
                patch.object(stage.checkpoint, "select") as select:
            self.baseline()

            def zone_read(*args, **kwargs):
                self.queue(True)
                return dict(zoneIdCandidate=stage.checkpoint.ZONE)

            self.gate.observe_during = zone_read
            adapter = SimpleNamespace(host="LEGION", selection={})
            with self.assertRaisesRegex(stage.wp.Stopped, "Encounter"):
                stage.run_stage(adapter, self.w, None, stage.checkpoint.ZONE,
                                approach=True, next_watch_root=self.w.root)
            select.assert_not_called()
            self.check_interruption()

    def _attack_during_geometry(self, function, done):
        with self.w.stream:
            self.baseline()
            task = self.gate.pool.submit.return_value

            def arrived():
                if task.done.call_count > 1:
                    return True
                self.queue(True)
                return done

            task.done.side_effect = arrived
            task.result.side_effect = ValueError("rejected terrain")
            with self.assertRaisesRegex(stage.wp.Stopped, "Encounter"):
                self.gate.observe_during(function, self.w.root)
            self.gate.pool.submit.assert_called_once_with(function, self.w.root)
            task.done.assert_called_once()
            task.result.assert_not_called()
            self.assertTrue(self.w.policy.directed_attack)
            self.assertTrue(self.w.stop.movement_file.is_file())
            self.assertEqual(self.gate.pulses, 0)
            with self.assertRaises(stage.wp.Stopped):
                self.gate.check()
            self.w.monitor.assert_called_once_with(6.)

    def test_attack_interrupts_static_selection_while_the_worker_is_busy(self):
        self._attack_during_geometry(stage.checkpoint.select, False)

    def test_attack_at_geometry_completion_precedes_a_failed_map_result(self):
        self._attack_during_geometry(stage.checkpoint.checkpoints, True)

    def test_geometry_failure_without_attack_never_triggers_defense(self):
        with self.w.stream:
            self.baseline()
            task = self.gate.pool.submit.return_value
            task.done.side_effect = [False, True]
            task.result.side_effect = ValueError("rejected terrain")
            with self.assertRaisesRegex(ValueError, "rejected terrain"):
                self.gate.observe_during(stage.checkpoint.select, self.w.root)
            self.w.monitor.assert_not_called()
            self.assertEqual(self.gate.pulses, 0)

    def test_benign_pending_rows_still_cancel_the_pulse(self):
        with self.w.stream:
            self.baseline()
            self.gate.watch_entry = lambda _: self.queue(False)
            with self.assertRaisesRegex(stage.wp.Stopped, "Observation changed"):
                self.move()
            self.assertEqual(self.w.last.report["sequence"], 4)
            self.w.stream.require_current(self.w.last)
            self.gate.pool.submit.assert_not_called()
            self.w.monitor.assert_not_called()

    def test_update_after_idle_validation_cannot_replace_the_reviewed_motion_row(self):
        with self.w.stream:
            self.baseline()
            self.w.native.call = Mock(return_value={})
            self.w.lease = Mock(spec=["check"])

            def after_idle():
                defense.DefenseWindow.idle_check(self.w)
                update = frame(3)
                update["sweepingStrike"]["readiness"] = "blocked"
                self.feed.push(update)
                self.feed.requests.get(timeout=1)

            self.w.idle_check.side_effect = after_idle
            self.gate.pool.submit.side_effect = AssertionError("unreviewed movement")
            with self.assertRaisesRegex(stage.wp.Stopped, "Observation changed"):
                self.move()
            self.w.native.call.assert_called_once_with("idle 7")
            self.assertEqual(self.w.last.report["sequence"], 3)
            self.assertIsNone(defense._ready(self.w.last.frame, True))
            self.assertEqual(self.gate.pulses, 0)
            self.gate.pool.submit.assert_not_called()
            self.w.monitor.assert_not_called()

    def test_stale_observation_fails_closed(self):
        with self.assertRaisesRegex(stream.StreamError, "stale"), self.w.stream:
            self.baseline()
            clock = SimpleNamespace(monotonic=lambda: self.w.last.sampled_at+1.)
            with patch.object(stream, "time", clock):
                self.gate.require_reviewed_row()
        self.assertTrue(self.w.stop.is_set())
        self.w.monitor.assert_not_called()
        self.gate.pool.submit.assert_not_called()

    def test_sequence_gap_stops_both_even_with_attack(self):
        with self.assertRaises(stream.StreamError), self.w.stream:
            self.baseline()
            self.feed.push(frame(4, attacked=True))
            self.assertTrue(self.feed.closing.wait(1.))
            self.gate.require_reviewed_row()
        self.assertTrue(self.w.stop.is_set())
        self.w.monitor.assert_not_called()
        self.gate.pool.submit.assert_not_called()
