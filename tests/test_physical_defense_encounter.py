"""Scripted sparse RR2SURV1 through the real ordered stream and defense owner.

No desktop calls, reader process, native action or live game. All packets and
receipts are invented. Synchronize on the next read, never on wall-clock sleeps.
"""
from contextlib import ExitStack
from datetime import datetime
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
import uuid

from scripts import guarded_terrain_waypoint as stage
from scripts import physical_defense_window as window
from scripts import physical_survival_stream as stream
from tests import test_waypoint_defense as fixtures
from tests import test_waypoint_motion_interlock as motion
from tests.test_physical_survival_stream import Feed


class EncounterFeed(Feed):
    def snapshot(self):
        return dict(super().snapshot(), target=fixtures.TARGET)


def blocked(frame):
    frame["sweepingStrike"].update(readiness="blocked")


class EncounterTests(unittest.TestCase):
    def setUp(self):
        self.src = fixtures.DefenseTests()
        self.src.sparse_setup()
        src = self.src
        self.feed = feed = EncounterFeed(uuid.uuid4().hex)
        self.enterContext(patch.object(stream, "SurvivalWire", return_value=feed))
        self.enterContext(patch.object(window, "last_input", return_value=37))
        self.enterContext(patch.object(window, "utc_ticks", return_value=101))
        clock = SimpleNamespace(monotonic=lambda: src.clock)
        for module in (stream, window):
            self.enterContext(patch.object(module, "time", clock))

        class Utc(datetime):
            @classmethod
            def now(cls, tz):
                return src.utc(0).astimezone(tz)

        self.enterContext(patch.object(fixtures.policy, "datetime", Utc))
        root = Path(self.enterContext(TemporaryDirectory()))
        key = int(fixtures.PLAYER[1:], 16)
        self.w = w = window.DefenseWindow(fixtures.TARGET, feed.nonce, key, 100, root,
                                           __file__, dict(reviewTicks=100, inputTick=37), defend=True)
        self.commands = []
        self.during_ready = self.during_strike = None
        w.native = SimpleNamespace(tick=37, call=self.native)
        w.lease = Mock(spec=["check"])
        feed.closing = w.stream._closing
        self.stream_context = self.enterContext(ExitStack())
        self.stream_context.enter_context(w.stream)
        # Feed synthesizes one final in-flight frame at close, 10 ms later.
        self.addCleanup(lambda: setattr(src, "clock", src.clock+.01))
        feed.requests.get(timeout=1)
        for _ in range(2):
            self.push(combat=False)
            w._next()
        self.assertEqual(w.observe()["action"], "watch")
        self.assertFalse(w.stop.movement_file.exists())

    def push(self, *, combat=True, incoming=False, hit=False, hp=100, edit=None, fatal=False,
             final=False):
        src = self.src
        src.clock += .2
        src.sequence += 1
        if incoming:
            src.attacks.append((fixtures.A, src.clock-.1))
        if hit:
            src.events.append(src.clock-.03)
        f = fixtures.sample(src.sequence, src.clock, attacks=src.attacks)
        f["player"].update(combat=combat, health=hp, power=40)
        latch = f["combatLatch"]
        if combat and src.transition is None:
            src.transition = src.clock
        if src.transition is not None:
            latch.update(playerCombat=combat, engagementSequence=1, lastEngagementClock=src.transition)
        if src.events:
            seq = len(src.events)
            latch.update(outgoingSequence=seq, lastOutgoing=dict(caster=fixtures.PLAYER,
                target=fixtures.B, relation="hostile", damage=7, abilityId=src.ability,
                abilityName="Sweeping Strike", targets={fixtures.B: True}, distinctTargets=1,
                targetOverflow=False, firstSequence=seq, sequence=seq,
                firstClock=src.events[-1], clock=src.events[-1]))
        src.omit_flags(f)
        if edit:
            edit(f)
        self.feed.frames.put(f)
        if fatal:
            self.assertTrue(self.w.stop.wait(1))
        elif not final:
            self.feed.requests.get(timeout=1)

    def test_motion_finish_consumes_inflight_and_stops_at_first_whole_idle_observation(self):
        now = self.src.clock
        original = self.w._next
        seen = []

        def read():
            self.push(combat=False, final=bool(seen))
            original()
            seen.append(self.w.last)

        with patch.object(self.w, "_next", read):
            self.w.finish_motion()
        self.assertEqual(len(seen), 2)
        self.assertLessEqual(seen[0].started_at, now)
        self.assertGreater(seen[1].started_at, now)
        self.assertEqual(self.w.motion_finish, dict(requestedAt=now, sequence=seen[-1].report["sequence"]))
        self.w.stream._thread.join(timeout=1)
        self.assertFalse(self.w.stream._thread.is_alive())
        self.assertEqual(len(self.w.stream.records()), len(self.w.log))
        self.assertFalse(self.w.stream.hazardous)
        with self.assertRaises(window.DefenseError):
            self.w.idle_check()
        self.assertEqual(self.commands, [])

    def test_damage_on_final_whole_observation_keeps_defense_available(self):
        original = self.w._next
        seen = []

        def read():
            self.push(combat=bool(seen), incoming=bool(seen))
            original()
            seen.append(self.w.last)

        with patch.object(self.w, "_next", read):
            self.w.finish_motion()
        self.assertEqual(len(seen), 2)
        self.assertTrue(self.w.stream.hazardous)
        self.assertIsNone(self.w.motion_finish)
        self.assertTrue(self.w.stop.movement_file.is_file())
        self.assertTrue(self.w.stream._thread.is_alive())
        self.check_strike()

    def native(self, command, *, before_strike=None):
        self.assertEqual(command.startswith("strike "), callable(before_strike))
        if before_strike:
            before_strike()
        if command == "idle 37":
            self.commands.append(command)
            idle = self.src.native(operation="idle-check", combat=False)
            self.push(incoming=True)
            return idle
        self.assertTrue(self.w.stop.movement_file.is_file())
        self.assertFalse(self.w.stop.is_set())
        self.commands.append(command)
        src = self.src
        if command == f"ready {self.w.native.tick} 0":
            receipt = src.native()
            src.clock += .08
            if self.during_ready:
                self.during_ready()
            return receipt
        self.assertTrue(command.startswith("strike "), command)
        src.attack_ticks = int(command.split()[1])
        receipt = src.native(True)
        src.clock += .15
        if self.during_strike:
            self.during_strike()
        return receipt

    def check_strike(self):
        self.assertEqual(self.w.observe()["action"], "wait-hit")
        strikes = [d for d in self.w.log if d["action"] == "strike"]
        self.assertEqual(len(strikes), 1)
        decision = strikes[0]
        self.assertEqual((decision["key"], decision["abilityId"], decision["holdMilliseconds"]),
                         ("4", fixtures.policy.SWEEP_ID, 40))
        self.assertEqual(self.commands, ["ready 37 0", "strike "+str(decision["attackTicksCandidate"])])
        self.assertIsNotNone(self.w.release)
        self.assertIsNone(self.w.hit)
        return decision

    def check_spent_ready(self, reason):
        # A real standby accepts only strike or close after its first ready.
        with self.assertRaisesRegex(window.DefenseError, "^"+reason+"$"):
            self.w.observe()
        self.assertEqual(self.commands, ["ready 37 0"])
        self.assertEqual(self.w.decision["action"], "halt")
        self.assertTrue(self.w.stop.movement_file.is_file())
        self.during_ready = None
        # Even if the caller catches that exception, a fresh, eligible attack
        # must not lead to another ready request or a strike on the old one.
        def reengage(frame):
            if self.w.last.report["combat"] is not True:
                frame["combatLatch"].update(engagementSequence=2, lastEngagementClock=frame["frameTime"])

        self.push(incoming=True, edit=reengage)
        with self.assertRaisesRegex(window.DefenseError, "^"+reason+"$"):
            self.w.observe()
        self.assertTrue(self.w.last.report["incoming"])
        self.assertTrue(self.w.last.report["combat"])
        self.assertEqual(self.w.decision["action"], "halt")
        self.assertEqual(self.commands, ["ready 37 0"])
        self.assertEqual(self.w.policy.attempts, 0)
        self.assertIsNone(self.w.release)
        self.assertIsNone(self.w.hit)

    def test_sweep_needs_post_release_barrier_and_later_fresh_group(self):
        self.push(incoming=True)
        self.during_strike = lambda: self.push(hit=True)
        self.check_strike()
        # One queued, one in-flight, then the first read begun after release.
        self.assertEqual(self.w.observe()["action"], "wait-hit")
        for hit in (False, True, False):
            self.push(hit=hit)
            self.assertEqual(self.w.observe()["action"], "wait-hit")
            self.assertIsNone(self.w.hit)
        self.push(hit=True)
        self.assertEqual(self.w.observe()["action"], "wait")
        self.assertTrue(self.w.hit["candidate"])
        self.assertEqual(self.w.hit["recipients"], [fixtures.B])
        self.assertEqual(self.w.hit["baselineSequence"], 6)
        self.assertFalse(self.w.hit["keyCausalityVerified"])
        self.assertTrue(self.w.stop.movement_file.is_file())
        self.assertTrue(all(not d["automaticResume"] for d in self.w.log))
        self.push(incoming=True)
        with self.assertRaisesRegex(window.DefenseError, "attempt-limit"):
            self.w.observe()
        self.assertEqual(len(self.commands), 2)

    def test_queued_combat_then_attack_keeps_trigger(self):
        self.push()
        self.push(incoming=True)
        self.assertEqual(self.check_strike()["attackSequence"], 1)

    def test_incoming_on_hit_frame_retains_candidate_without_another_ready(self):
        self.push(incoming=True)
        self.check_strike()
        for _ in range(2):  # in-flight read, then the first post-release read
            self.push()
            self.assertEqual(self.w.observe()["action"], "wait-hit")
        self.push(incoming=True, hit=True)
        self.assertEqual(self.w.observe()["reason"], "post-release-hit-candidate-with-incoming")
        self.assertTrue(self.w.hit["candidate"])
        self.assertFalse(self.w.hit["keyCausalityVerified"])
        self.assertTrue(self.w.stop.movement_file.is_file())
        self.assertEqual(len(self.commands), 2)

    def test_attack_during_idle_receipt_revokes_motion(self):
        with self.assertRaisesRegex(window.DefenseError, "motion-interrupted"):
            self.w.idle_check()
        self.assertEqual(self.commands, ["idle 37"])
        self.assertTrue(self.w.stop.movement_file.is_file())

    def test_failed_idle_receipt_cannot_handoff_a_concurrent_attack(self):
        gate = stage.MotionGate(self.w, Mock())

        def invalid_idle(command):
            self.commands.append(command)
            self.push(incoming=True)
            raise window.DefenseError("foreign-defense-receipt")

        with patch.object(self.w.native, "call", side_effect=invalid_idle), \
                patch.object(self.w, "monitor") as monitor:
            with self.assertRaisesRegex(window.DefenseError, "foreign-defense-receipt"):
                gate.idle()
            self.assertTrue(self.w.stop.is_set() and self.w.stop.stop_file.is_file())
            with self.assertRaisesRegex(window.DefenseError, "expired-or-stopped"):
                gate.check()
            monitor.assert_not_called()
        self.assertTrue(self.w.stream.hazardous and self.w.stop.movement_file.is_file())
        self.assertEqual(self.commands, ["idle 37"])
        gate.pool.submit.assert_not_called()

    def test_accepted_idle_receipt_hands_off_a_concurrent_attack_once(self):
        gate = stage.MotionGate(self.w, Mock())
        receive = self.w.stream.next

        def next_packet():
            if not self.w.stream.pending():
                self.assertIsNotNone(self.w.release)
                self.push(hit=self.src.sequence == 5)
            return receive()

        with patch.object(self.w.stream, "next", side_effect=next_packet), \
                patch.object(self.w, "monitor", wraps=self.w.monitor) as monitor:
            with self.assertRaises(stage.wp.Stopped):
                gate.idle()
            with self.assertRaises(stage.wp.Stopped):
                gate.check()
            monitor.assert_called_once_with(6.)
        self.assertEqual([command.split()[0] for command in self.commands], ["idle", "ready", "strike"])
        self.assertTrue(self.w.hit["candidate"] and self.w.stop.movement_file.is_file())
        gate.pool.submit.assert_not_called()

    def test_damage_during_walk_waits_for_verified_release_and_delayed_combat(self):
        self.interrupted_motion("w")

    def test_damage_during_turn_waits_for_verified_release_and_delayed_combat(self):
        self.interrupted_motion("d")

    def interrupted_motion(self, key):
        w = self.w
        gate = stage.MotionGate(w, Mock())
        # After the pose at +200 ms, the synthetic hold spans +390 to
        # +412 ms. The damage publication arrives at +400 ms, before key-up.
        with patch.object(motion, "BASE", self.src.utc(.37)):
            receipt, pins = motion.position_fixture(key, stopped=True, completed=False)
        interlock = receipt["interlock"]
        w.native.owner = pins["owner"]
        interlock.update(windowHandle=hex(w.target["hwnd"]), stopFile=str(w.stop.movement_file),
                         playerKey=str(w.key), expectedInputTick=w.native.tick, health=100, maximumHealth=100)
        interlock["positionCheck"]["unitKey"] = str(w.key)
        if key == "w":
            receipt["xyzFeedback"]["beforeXYZ"]["unitKey"] = str(w.key)
        x, y, z = pins["expected_position"]
        self.push(combat=False, edit=lambda f: f["player"].update(coordX=x, coordY=y, coordZ=z))
        w._next()
        task = Mock()
        task.done.side_effect = [False, True]

        def released():
            self.assertTrue(w.stop.movement_file.is_file())
            self.assertEqual(self.commands, ["idle 37"])
            self.src.clock += .1
            return SimpleNamespace(stdout=json.dumps(receipt), returncode=2)

        task.result.side_effect = released

        def interrupted_hold(*_):
            self.push(incoming=True, combat=False, hp=96)
            return task

        def standby(command, **kwargs):
            if command == "idle 37":
                self.commands.append(command)
                return self.src.native(operation="idle-check", combat=False)
            task.result.assert_called_once()
            self.assertEqual(w.native.tick, 300)
            return self.native(command, **kwargs)

        receive = w.stream.next
        later = iter([{}, {}, {}, dict(hit=True)])

        def next_packet():
            if not w.stream.pending():
                task.result.assert_called_once()
                self.push(hp=96, **next(later))
            return receive()

        gate.pool.submit.side_effect = interrupted_hold
        w.native.call = standby
        command = [str(w.reader), "move-key", "--execute", "--no-focus"]
        if key == "w":
            command.append("--trace-xyz")
        pose = SimpleNamespace(position=stage.wp.Position(x, y, z), acquired=stage.time.monotonic())
        with patch.object(w.stream, "next", side_effect=next_packet), \
                patch.object(stage, "last_input", return_value=300), patch.object(stage, "datetime") as clock, \
                patch.object(window, "last_input", side_effect=lambda: 300 if task.result.called else 37):
            clock.now.side_effect = lambda _: self.src.utc(0)
            with self.assertRaises(stage.wp.Stopped):
                gate.move(Mock(), command, SimpleNamespace(key=key, hold_ms=100), pose)
            with self.assertRaises(stage.wp.Stopped):
                gate.check()
        gate.pool.submit.assert_called_once()
        self.assertEqual(self.commands[:2], ["idle 37", "ready 300 0"])
        self.assertEqual(len(self.commands), 3)
        self.assertTrue(self.commands[-1].startswith("strike "))
        self.assertTrue(gate.interrupted and w.hit["candidate"] and w.stop.movement_file.is_file())
        self.assertFalse(any(d["automaticResume"] for d in w.log))

    def test_monitor_handles_attack_queued_during_idle_receipt(self):
        receive = self.w.stream.next
        later = iter([{}, {}, dict(hit=True)])

        def next_packet():
            if not self.w.stream.pending():
                self.assertIsNotNone(self.w.release)
                self.push(**next(later))
            return receive()

        with patch.object(self.w.stream, "next", side_effect=next_packet):
            summary = self.w.monitor(4.)
        self.assertEqual(self.commands[:2], ["idle 37", "ready 37 0"])
        self.assertEqual(len(self.commands), 3)
        self.assertEqual(summary["nativeChecks"], 1)
        self.assertTrue(summary["hitCandidate"])

    def test_monitor_waits_for_directed_damage_and_temporary_blocker(self):
        self.push(hp=96, combat=False)
        script = iter([{}, dict(incoming=True, edit=blocked), {}, {}, {}, dict(hit=True)])
        receive = self.w.stream.next

        def next_packet():
            if not self.w.stream.pending():
                if self.src.sequence <= 5:
                    self.assertFalse(self.commands)
                self.push(**next(script))
            return receive()

        with patch.object(self.w.stream, "next", side_effect=next_packet):
            summary = self.w.monitor(4.)
        self.assertTrue(summary["hazardous"])
        self.assertTrue(summary["release"])
        self.assertTrue(summary["hitCandidate"])
        self.assertEqual(len(self.commands), 2)

    def test_stale_attack_does_not_gain_freshness_when_blocker_clears(self):
        for i in range(6):
            self.push(incoming=i == 0, edit=blocked)
            self.w.observe()
        self.assertFalse(self.commands)
        self.push()
        self.check_spent_ready("spent-ready-incoming-expired")

    def test_hit_timeout_cannot_authorize_repetition(self):
        self.push(incoming=True)
        self.check_strike()
        with self.assertRaisesRegex(ValueError, "timeout|expired"):
            for _ in range(12):
                self.push(incoming=True)
                self.w.observe()
        self.assertEqual(len(self.commands), 2)
        self.assertIsNone(self.w.hit)

    def test_health_loss_before_combat_then_directed_damage(self):
        self.push(hp=96, combat=False)
        self.w.observe()
        self.assertTrue(self.w.stop.movement_file.is_file())
        self.push(hp=96)
        self.w.observe()
        self.assertFalse(self.commands)
        self.push(incoming=True, hp=92)
        self.check_strike()

    def test_damage_then_positive_combat_requires_both_observations_and_one_ready(self):
        self.push(incoming=True, combat=False, hp=96)
        at = self.src.clock
        self.w.observe()
        self.assertTrue(self.w.stop.movement_file.is_file())
        self.assertEqual(self.commands, [])
        self.push(hp=96)
        strike = self.check_strike()
        self.assertEqual(strike["attackSampledAt"], at)
        self.assertAlmostEqual(strike["attackAgeSeconds"], .38)
        for _ in range(2):
            self.push(hp=96)
            self.assertEqual(self.w.observe()["action"], "wait-hit")
        self.push(hit=True, incoming=True, hp=92)
        self.w.observe()
        self.assertIsNotNone(self.w.hit)
        self.assertEqual(len(self.commands), 2)
        state = window.terminal_feedback(self.w)["survival"]
        self.assertTrue(state["hitCandidate"])
        self.assertEqual((state["incomingEvents"], state["incomingAfterReleaseBarrier"]), (2, 1))
        self.assertEqual(state["lastObservedHealth"], 92)

    def test_late_combat_after_expiry_never_spends_ready(self):
        self.push(incoming=True, combat=False, hp=96)
        self.w.observe()
        for _ in range(4):
            self.push(combat=False, hp=96)
            self.w.observe()
        self.push(hp=96)
        self.w.observe()
        self.assertTrue(self.w.stop.movement_file.is_file())
        self.assertFalse(self.w.policy.directed_attack)
        self.assertFalse(self.commands)

    def test_delayed_combat_cannot_survive_lost_lua_confirmation_during_ready(self):
        self.push(incoming=True, combat=False, hp=96)
        self.push(hp=96)
        self.during_ready = lambda: self.push(combat=False, hp=96)
        self.check_spent_ready("spent-ready-no-directed-incoming-damage")

    def test_inflight_new_damage_cannot_refresh_the_attack(self):
        self.push(incoming=True)
        original = self.src.clock
        self.during_ready = lambda: self.push(incoming=True)
        strike = self.check_strike()
        self.assertEqual(strike["attackSequence"], 1)
        self.assertEqual(strike["attackSampledAt"], original)
        self.assertAlmostEqual(strike["attackAgeSeconds"], .38)

    def test_update_during_lease_check_still_uses_original_attack_and_ready(self):
        self.push(incoming=True)
        original = self.src.clock
        self.w.lease.check.side_effect = lambda: self.push(incoming=True)
        strike = self.check_strike()
        self.assertEqual((strike["sequence"], strike["attackSequence"]), (4, 1))
        self.assertEqual(strike["attackSampledAt"], original)
        self.assertAlmostEqual(strike["attackAgeSeconds"], .38)
        self.assertEqual(self.w.log[-3]["reason"], "awaiting-ready-receipt")
        self.w.lease.check.assert_called_once()

    def test_combat_loss_during_lease_check_spends_ready_without_strike(self):
        self.push(incoming=True)
        self.w.lease.check.side_effect = lambda: self.push(combat=False)
        self.check_spent_ready("spent-ready-no-directed-incoming-damage")

    def test_lease_check_backlog_cannot_refresh_native_readiness(self):
        self.push(incoming=True)
        self.during_ready = self.push
        self.w.lease.check.side_effect = lambda: (self.push(), self.push())
        self.check_spent_ready("expired-native-sample")

    def test_owner_stop_at_final_feed_check_prevents_strike(self):
        self.push(incoming=True)
        current = self.w.stream.require_current

        def stop(row):
            current(row)
            self.w.stop.stop_file.touch(exist_ok=False)

        with patch.object(self.w.stream, "require_current", side_effect=stop), \
                self.assertRaisesRegex(window.DefenseError, "expired-or-stopped"):
            self.w.observe()
        self.assertEqual(self.commands, ["ready 37 0"])
        self.assertIsNone(self.w.release)

    def test_blocker_during_final_native_tick_check_prevents_strike_write(self):
        self.push(incoming=True)
        w = self.w
        with patch.object(window, "_owner_start_ticks", return_value=17):
            child = window._NativeWindow(w.reader, w.target, w.key, w.maximum, w.review, w.stop, True)
        child.process, child.lines = Mock(), Mock()
        child.lines.get.return_value = None

        def tick():
            if not w.stream.pending():
                self.push(edit=blocked)
            return 37

        def standby(command, **kwargs):
            if command.startswith("ready "):
                return self.native(command)
            with patch.object(window, "last_input", side_effect=tick):
                return child.call(command, **kwargs)

        with patch.object(w.native, "call", side_effect=standby), \
                self.assertRaisesRegex(stream.StreamError, "not-current"):
            w.observe()
        with self.assertRaisesRegex(stream.StreamError, "not-current"):
            self.stream_context.close()
        child.process.stdin.write.assert_not_called()
        child.lines.get.assert_not_called()
        self.assertTrue(w.stop.is_set() and w.stop.stop_file.is_file())
        self.assertEqual(self.commands, ["ready 37 0"])
        self.assertIsNone(w.release)

    def test_selection_change_and_return_during_preflight_cannot_be_hidden(self):
        def select_caster(frame):
            frame.update(targetId=fixtures.A, target=dict(id=fixtures.A, level=15, relation="hostile"))

        def during_ready():
            self.push(edit=select_caster)
            self.push()

        self.push(incoming=True)
        self.during_ready = during_ready
        with self.assertRaisesRegex(window.DefenseError, "changed-attack-selection"):
            self.w.observe()
        self.assertEqual(self.commands, ["ready 37 0"])
        self.assertEqual(self.w.policy.attempts, 0)
        self.assertIsNone(self.w.release)

    def test_inflight_combat_loss_vetoes_the_strike(self):
        self.push(incoming=True)
        self.during_ready = lambda: self.push(combat=False)
        self.check_spent_ready("spent-ready-no-directed-incoming-damage")

    def test_blocker_during_ready_ends_the_single_preflight(self):
        self.push(incoming=True)
        self.during_ready = lambda: self.push(edit=blocked)
        self.check_spent_ready("spent-ready-ability-blocked")

    def test_changed_target_during_preflight_vetoes_strike(self):
        def changed(frame):
            frame.update(targetId=fixtures.B, target=dict(id=fixtures.B, level=15, relation="hostile"))

        self.push(incoming=True)
        self.during_ready = lambda: self.push(edit=changed)
        with self.assertRaisesRegex(window.DefenseError, "unconfirmed-npc-selection"):
            self.w.observe()
        self.assertEqual(self.commands, ["ready 37 0"])

    def test_owner_stop_during_preflight(self):
        self.push(incoming=True)
        self.during_ready = self.w.stop.set
        with self.assertRaises(window.DefenseError):
            self.w.observe()
        self.assertTrue(self.w.stop.stop_file.is_file())
        self.assertEqual(self.commands, ["ready 37 0"])

    def test_exact_player_death_while_ready_pending_blocks_strike(self):
        def death(frame):
            frame.update(deathScope="exact-unit-death/1", lastDeath=dict(
                sequence=7, clock=frame["frameTime"]-.01, target=fixtures.PLAYER.lower()))

        self.push(incoming=True)
        self.during_ready = lambda: self.push(edit=death, fatal=True)
        with self.assertRaisesRegex(stream.StreamError, "unlatched-player-death"):
            self.w.observe()
        with self.assertRaisesRegex(stream.StreamError, "unlatched-player-death"):
            self.stream_context.close()
        self.assertEqual(self.commands, ["ready 37 0"])
        self.assertTrue(self.w.stop.stop_file.is_file() and self.w.stop.movement_file.is_file())
        self.assertIsNone(self.w.release)

    def test_other_unit_dying_during_ready_does_not_veto_valid_strike(self):
        def death(frame):
            frame.update(deathScope="exact-unit-death/1", lastDeath=dict(
                sequence=7, clock=frame["frameTime"]-.01, target=fixtures.B, caster=fixtures.PLAYER))

        self.push(incoming=True)
        self.during_ready = lambda: self.push(edit=death)
        self.check_strike()

    def test_external_stop_file_before_preflight(self):
        self.push(incoming=True)
        self.w.stop.stop_file.touch()
        with self.assertRaisesRegex(window.DefenseError, "expired-or-stopped"):
            self.w.observe()
        self.assertFalse(self.commands)

    def test_passive_mode_only_interrupts_movement(self):
        self.w.defend = False
        self.push(incoming=True)
        self.w.observe()
        self.assertTrue(self.w.stop.movement_file.is_file())
        self.assertFalse(self.commands)

    def test_missing_positive_npc_evidence_cannot_trigger(self):
        self.push(incoming=True, edit=lambda f: f["combatLatch"]["lastAttack"].pop("casterLevel"))
        self.w.observe()
        self.assertTrue(self.w.stop.movement_file.is_file())
        self.assertFalse(self.commands)

    def test_inflight_missing_power_prevents_a_strike(self):
        self.push(incoming=True)
        self.during_ready = lambda: self.push(edit=lambda f: f["sweepingStrike"].pop("power"))
        with self.assertRaisesRegex(window.DefenseError, "unsafe-sparse-ability"):
            self.w.observe()
        self.assertEqual(self.commands, ["ready 37 0"])
        self.assertIsNone(self.w.release)
