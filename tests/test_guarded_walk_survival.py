"""Synthetic pending W handoff through the guarded route, sampler and defense owner."""
from concurrent.futures import Future
from contextlib import ExitStack
import json
from threading import Event
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from scripts import guarded_terrain_waypoint as stage
from scripts import physical_defense_window as owner
from scripts import replay_physical_defense as replay
from scripts.physical_survival_stream import StreamError
from tests import test_guarded_turn_watch_integration as fixture
from tests import test_waypoint_motion_interlock as motion
from tests.test_physical_waypoints import SimulatedRift
from tests.test_waypoint_grade_pulse import fixture as corridor


class WalkSurvivalTests(unittest.TestCase):
    def setUp(self):
        case = self.case = fixture.TurnWatchIntegrationTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        self.w, self.feed = case.w, case.case
        case.mode = "attack"
        case.bearings = iter((0.,) * 5)
        case.dispatch.side_effect = self.walk
        self.pending = Future()
        pool = stage.ThreadPoolExecutor.return_value.__enter__.return_value
        pool.submit.side_effect = self.submit
        self.enterContext(patch.object(stage.time, "sleep", self.finish, create=True))
        self.w.stream.next.side_effect = self.packet
        self.reads_after_walk = 0

        def position():
            self.feed.push(combat=False)
            return case.pose()

        stage.wp.PhysicalAdapter.read.side_effect = position

    def submit(self, function, *args, **kwargs):
        if function is not self.case.dispatch:
            return self.case.submit(function, *args, **kwargs)
        self.result = function(*args, **kwargs)
        return self.pending

    def walk(self, command, action):
        self.assertEqual((action.key, action.hold_ms), ("w", 100))
        self.assertIn("--trace-xyz", command)
        self.assertIn("--no-focus", command)
        # Publish at +200 ms during the +190 to +212 ms hold, or during early admission.
        w, early = self.w, self.mode == "malformed"
        with patch.object(motion, "BASE", self.case.src.utc(.21 if early else .17)):
            if early:
                row, _ = motion.fixture("w", stopped=True, sent=False, early=True)
                row["interlock"].update(expectedPlayerKey=str(w.key), expectedMaximumHealth=100)
                stage.last_input.return_value = w.native.tick  # No key down, no tick change.
            else:
                row, _ = motion.position_fixture("w", stopped=True, completed=False)
                row["interlock"].update(playerKey=str(w.key), maximumHealth=100, health=100)
                row["interlock"]["positionCheck"]["unitKey"] = str(w.key)
                row["xyzFeedback"]["beforeXYZ"]["unitKey"] = str(w.key)
        row["interlock"].update(ownerPid=w.native.owner[0], ownerStartTicks=w.native.owner[1],
                                windowHandle="0x7", stopFile=str(w.stop.movement_file))
        if self.mode == "lost":
            # Wait on the actual stop event for the fatal packet.
            w.stop.wait.side_effect = lambda seconds: Event.wait(w.stop, seconds)
            self.feed.push(incoming=True, hp=96, edit=lambda f: f["player"].pop("id"), fatal=True)
        else:
            self.feed.push(incoming=True, hp=96, combat=False)
        if self.mode in ("unreleased", "malformed"):
            row["releaseSucceeded"] = False
        return SimpleNamespace(stdout=json.dumps(row), returncode=2)

    def finish(self, _):
        self.assertFalse(self.pending.done())
        self.assertTrue(self.w.stop.movement_file.is_file())
        self.assertEqual(self.case.events, ["startup", "idle", "idle"])
        if self.mode == "stop":
            self.w.stop.set()
        self.case.src.clock += .1
        self.pending.set_result(self.result)

    def packet(self):
        if not self.w.stream.pending():
            self.assertTrue(self.pending.done())
            self.reads_after_walk += 1
            self.assertLessEqual(self.reads_after_walk, 4)
            hit = self.reads_after_walk == 4
            self.feed.push(combat=True, incoming=hit, hit=hit, hp=92 if hit else 96)
        return self.case.receive()

    def run_walk(self, mode):
        self.mode = mode
        w, p = self.w, self.case.point
        a = object.__new__(stage.GuardedAdapter)
        a.host, a.target, a.selection, a.binding = "LEGION", w.target, {}, {}
        a.pid, a.unit_key = w.target["processId"], str(w.key)
        a.input_receipt_path = w.root / "synthetic-input.jsonl"
        a.turn_rates = lambda: dict(a=.4, d=-.4)
        a.calibrations = SimulatedRift().calibrations
        lane = SimpleNamespace(model=corridor(10.), origin=p, length=2., check=lambda q: q.y,
                               goal=lambda n: stage.wp.Position(p.x, p.y, p.z+n), predict=lambda *_: {})
        # Use the real unwind order with a synthetic, already-ended native process.
        native = object.__new__(owner._NativeWindow)
        vars(native).update(vars(w.native), stop=w.stop, process=Mock(), reader=Mock(), ended=True)
        w.native, w._stack = native, ExitStack()
        w._stack.push(native)
        w._stack.push(self.feed.stream_context)
        with ExitStack() as active:
            active.push(w)
            try:
                stage.run_stage(a, w, lane, 7, approach=True, post_stage_watch_seconds=2)
            except ValueError:
                if mode == "malformed":
                    # Re-enter before native teardown could latch a STOP for us.
                    self.feed.push(combat=True, hp=96)
                    with self.assertRaisesRegex(owner.DefenseError, "expired-or-stopped"):
                        w.observe()
                raise
            finally:
                self.case.src.clock += .01

    def terminal(self):
        self.case.dispatch.assert_called_once()
        self.assertTrue(self.pending.done() and self.w.stop.movement_file.is_file())
        self.assertFalse((self.w.root/"result.json").exists())
        with self.assertRaisesRegex(owner.DefenseError, "expired-or-stopped-at-close"):
            self.w.check_closed()
        report = owner.terminal_feedback(self.w)
        self.assertTrue(report["STOP"])
        self.assertFalse(report["defenseActive"] or report["automaticResume"])
        return report["survival"]

    def test_w_release_allows_one_strike_and_reports_continuing_damage(self):
        with self.assertRaisesRegex(stage.wp.Stopped, "No route resumption"):
            self.run_walk("attack")
        state = self.terminal()
        self.assertEqual(self.case.events, ["startup", "idle", "idle", "ready", "strike"])
        strike, = (d for d in self.w.log if d["action"] == "strike")
        self.assertEqual((strike["key"], strike["holdMilliseconds"]), ("4", 40))
        self.assertTrue(state["strikeReleaseVerified"] and state["hitCandidate"])
        self.assertTrue(state["lastObservedCombat"] and state["healthLossObserved"])
        self.assertEqual((state["lastObservedHealth"], state["lastObservedMaximum"]), (92, 100))
        self.assertEqual((state["incomingEvents"], state["incomingAfterReleaseBarrier"]), (2, 1))
        result = replay.replay(self.w.root)
        delivery, = result["movement"]["deliveries"]
        self.assertTrue(delivery["halted"] and delivery["released"] and delivery["followingNativeTickObserved"])
        self.assertTrue(result["ownerStopped"] and result["strikeReleased"])
        self.assertFalse(result["movementAuthorized"] or result["automaticResume"])

    def veto(self, mode, kind, reason):
        with self.assertRaisesRegex(kind, reason):
            self.run_walk(mode)
        state = self.terminal()
        self.assertEqual(self.case.events, ["startup", "idle", "idle"])
        self.assertFalse(state["strikeReleaseVerified"] or state["hitCandidate"])
        self.assertIsNone(state["incomingAfterReleaseBarrier"])
        return state

    def test_lost_player_during_w_discards_the_simultaneous_attack(self):
        reason = "survival-stream-player-unavailable"
        state = self.veto("lost", StreamError, reason)
        self.assertEqual(state["feedFailure"], reason)
        self.assertIsNone(state["lastObservedHealth"])
        self.assertIsNone(state["playerDeathSignal"])

    def test_unverified_w_release_blocks_preflight(self):
        self.veto("unreleased", ValueError, "motion-interlock-invalid-releaseSucceeded")

    def test_caught_malformed_no_input_receipt_cannot_reuse_the_owner(self):
        self.veto("malformed", ValueError, "motion-interlock-unexpected-executor")

    def test_stop_before_w_returns_overrides_a_verified_release(self):
        self.veto("stop", owner.DefenseError, "expired-or-stopped")
        delivery, = replay.replay(self.w.root)["movement"]["deliveries"]
        self.assertTrue(delivery["released"])
