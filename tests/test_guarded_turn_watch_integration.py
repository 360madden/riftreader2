"""Synthetic turn, release, stationary defense and replay through the actual owner.

The desktop, native process, clock, map and input dispatcher are all fixtures.
No live selection, image, process, command, or physical-key operation occurs.
"""
from concurrent.futures import Future
from contextlib import redirect_stderr
from io import StringIO
import json
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from scripts import guarded_terrain_waypoint as stage
from scripts import physical_combat_watch as combat
from scripts import physical_defense_window as owner
from scripts import replay_physical_defense as replay
from tests import test_physical_defense_encounter as encounter
from tests import test_waypoint_defense as data
from tests import test_waypoint_motion_interlock as motion
from tests.test_waypoint_grade_pulse import fixture as corridor


class TurnWatchIntegrationTests(unittest.TestCase):
    def setUp(self):
        case = self.case = encounter.EncounterTests()
        self.addCleanup(case.doCleanups)
        snapshot = encounter.EncounterFeed.snapshot

        def stamped(feed):
            # The source clock advances while this synthetic read is in flight.
            first = case.src.utc(.001)
            row = snapshot(feed)
            last = case.src.utc(-.001)
            row.update(schema="rr2.physical-survival-wire/1", focusChanged=False)
            row["acquisition"].update(hostReadStartedUtc=first.isoformat(), hostReadCompletedUtc=last.isoformat(),
                                      elapsedMilliseconds=(last-first).total_seconds()*1000, scans=1,
                                      matchingBands=1, matchingGenerations=2,
                                      scope=dict(bytesPerScan=8192, mode="discovered", bandBytes=replay.source.BAND,
                                                 discoveredBands=1, readableBands=1),
                                      utcTimingScope="host-read-window-not-lua-production-time")
            return row

        self.enterContext(patch.object(encounter.EncounterFeed, "snapshot", stamped))
        self.enterContext(patch.object(combat, "datetime")).now.side_effect = lambda _: case.src.utc(0)
        case.setUp()
        w = self.w = case.w
        self.src = src = case.src
        self.point = stage.wp.Position(*motion.position_fixture()[1]["expected_position"])
        self.events = []
        w.review.update(imageSha256="A"*64, reviewTicks=replay.ticks(data.UTC.isoformat()), inputTick=100)
        w.native = SimpleNamespace(tick=100, alert=False, owner=(91, w.review["reviewTicks"]-100),
                                   logs=[], call=self.native)
        self.native(None)  # standby's initial read precedes the first publication
        clock = owner.time
        self.enterContext(patch.object(stage, "time", clock))
        self.enterContext(patch.object(stage.wp, "time", clock))
        self.enterContext(patch.object(owner, "utc_ticks", side_effect=lambda: replay.ticks(src.utc(0).isoformat())))
        self.enterContext(patch.object(owner, "last_input", side_effect=lambda: w.native.tick))
        self.enterContext(patch.object(stage, "last_input", return_value=300))
        self.enterContext(patch.object(stage, "datetime")).now.side_effect = lambda _: src.utc(0)
        self.enterContext(patch.object(stage, "native_zone", return_value=dict(zoneIdCandidate=7)))
        self.enterContext(patch.object(stage.physical_rift, "_native_reader_path", return_value=w.reader))
        self.enterContext(patch.object(stage.wp.PhysicalAdapter, "read", side_effect=self.pose))
        self.dispatch = self.enterContext(patch.object(stage.wp.PhysicalAdapter, "_dispatch_pulse",
                                                       side_effect=self.turn))
        pool = self.enterContext(patch.object(stage, "ThreadPoolExecutor")).return_value.__enter__.return_value
        pool.submit.side_effect = self.submit
        self.enterContext(patch.object(w.stop, "wait", side_effect=lambda _: case.push(combat=False)))
        self.receive = w.stream.next
        self.enterContext(patch.object(w.stream, "next", side_effect=self.packet))
        omit = src.omit_flags

        def located(frame):
            omit(frame)
            frame["player"].update(coordX=self.point.x, coordY=self.point.y, coordZ=self.point.z)

        self.enterContext(patch.object(src, "omit_flags", side_effect=located))
        self.bearings = iter((41., 41., 0., 0., 0.))
        self.watch_reads = 0

    @staticmethod
    def submit(function, *args, **kwargs):
        task = Future()
        task.set_result(function(*args, **kwargs))
        return task

    def pose(self):
        path = self.w.root / f"synthetic-{self.src.sequence}.json"
        path.write_text("{}")
        return stage.wp.Snapshot(self.point, next(self.bearings), self.src.clock, str(path))

    def turn(self, command, action):
        self.assertEqual((action.key, action.hold_ms), ("d", 100))
        self.assertIn("--no-focus", command)
        with patch.object(motion, "BASE", self.src.utc(.05)):
            row, _ = motion.position_fixture("d")
        w = self.w
        gate = row["interlock"]
        gate.update(playerKey=str(w.key), maximumHealth=100, health=100, ownerPid=w.native.owner[0],
                    ownerStartTicks=w.native.owner[1], windowHandle="0x7", stopFile=str(w.stop.movement_file))
        gate["positionCheck"]["unitKey"] = str(w.key)
        self.src.clock += .19
        self.events.append("turn")
        return SimpleNamespace(stdout=json.dumps(row), returncode=0)

    def native(self, command, *, before_strike=None):
        w, src = self.w, self.src
        kind = command.split()[0] if command else "startup"
        sent = kind == "strike"
        idle = kind in ("idle", "startup")
        if sent:
            self.assertEqual(command, f"strike {w.decision['attackTicksCandidate']}")
            if self.mode == "stop":
                w.stop.stop_file.touch()
            before_strike()
            src.attack_ticks = int(command.split()[1])
        elif command:
            self.assertEqual(command, f"idle {w.native.tick}" if idle else f"ready {w.native.tick} 0")
        self.events.append(kind)
        sampled, dt = {"startup": (-.5, .02), "idle": (.01, .02), "ready": (.04, .08), "strike": (.1, .15)}[kind]
        row = src.native(sent, operation="idle-check" if idle else "defend-4", combat=not idle,
                         sampledAtUtc=src.utc(sampled).isoformat(),
                         reviewTicks=w.review["reviewTicks"], reviewedInputTick=w.native.tick,
                         owner=dict(processId=w.native.owner[0], processStartUtcTicks=w.native.owner[1]),
                         stopFile=str(w.stop.stop_file), reason=None, health=100 if idle else 96,
                         insertedAtUtc=src.utc(.105).isoformat() if sent else None,
                         releasedAtUtc=src.utc(.145).isoformat() if sent else None,
                         releasedInputTick=405 if sent else None,
                         releaseFallback="not-needed-foreground" if sent else None)
        if command:
            src.clock += dt
        if sent:
            w.native.tick = 405
        w.native.logs.append(dict(receipt=row, elapsedSeconds=dt))
        return row

    def packet(self):
        stream = self.w.stream
        if not stream.pending():
            self.assertTrue(self.adapter.gate.travel_closed)
            self.assertEqual(self.adapter.gate.turn_releases, 1)
            self.watch_reads += 1
            n = self.watch_reads
            alert = self.mode != "quiet"
            edit = None
            if self.mode == "target" and n == 2:
                edit = lambda f: f.update(targetId=data.A, target=dict(id=data.A, level=15, relation="hostile"))
            final = stream._finish_after is not None and self.src.clock > stream._finish_after
            self.case.push(combat=alert and n >= 2, incoming=alert and n == 1, hp=96 if alert else 100,
                           hit=alert and n == 5, edit=edit, final=final)
        return self.receive()

    def run_turn(self, mode):
        w = self.w
        self.mode = mode
        # Bypass the real adapter constructor and supply only synthetic pins.
        self.adapter = a = object.__new__(stage.GuardedAdapter)
        a.host, a.target, a.selection, a.binding = "LEGION", w.target, {}, {}
        a.pid, a.unit_key = w.target["processId"], str(w.key)
        a.input_receipt_path = w.root / "synthetic-input.jsonl"
        a.turn_rates = lambda: dict(a=.4, d=-.4)
        lane = SimpleNamespace(model=corridor(), origin=self.point, length=2., check=lambda p: p.y,
                               goal=lambda n: stage.wp.Position(self.point.x, self.point.y, self.point.z+n))
        try:
            with redirect_stderr(StringIO()):
                return stage.run_stage(a, w, lane, 7, approach=True, post_stage_watch_seconds=2)
        finally:
            self.src.clock += .01  # one in-flight read can finish at shutdown
            self.case.stream_context.close()
            w._save()

    def test_clean_post_turn_watch_replays_the_verified_close(self):
        result = self.run_turn("quiet")
        self.w.check_closed()
        self.assertEqual(result["postTurnWatch"]["status"], "completed")
        report = replay.replay(self.w.root)
        self.assertEqual(report["motionFinish"]["postTurnWatch"]["seconds"], 2)
        self.assertFalse(report["anyRecordedHazard"] or report["strikeReleased"] or report["movementAuthorized"])
        self.dispatch.assert_called_once()

    def test_early_hit_after_verified_turn_replays_one_defense_and_no_completion(self):
        with self.assertRaisesRegex(owner.DefenseError, "post-turn-hazard"):
            self.run_turn("attack")
        report = replay.replay(self.w.root)
        self.assertEqual(self.events, ["startup", "idle", "idle", "turn", "idle", "idle", "ready", "strike"])
        self.assertEqual(report["movement"]["postTurnWatchSeconds"], 2)
        delivery, = report["movement"]["deliveries"]
        self.assertTrue(delivery["released"] and delivery["followingNativeTickObserved"])
        self.assertEqual((delivery["key"], delivery["holdMs"]), ("d", 100))
        strike, = (a for a in self.w.log if a["action"] == "strike")
        self.assertEqual((strike["key"], strike["holdMilliseconds"], strike["abilityId"]),
                         ("4", 40, data.policy.SWEEP_ID))
        self.assertEqual([r["receipt"]["reviewedInputTick"] for r in self.w.native.logs[-2:]], [300, 300])
        self.assertEqual((report["incoming"], report["preflights"]), (1, 1))
        self.assertTrue(report["strikeReleased"] and report["hitCandidate"] and report["ownerStopped"])
        state = owner.terminal_feedback(self.w)["survival"]
        self.assertTrue(state["strikeReleaseVerified"] and state["hitCandidate"])
        self.assertEqual((state["candidateRecipients"], state["incomingEvents"]), (1, 1))
        self.assertEqual(state["incomingAfterReleaseBarrier"], 0)
        self.assertTrue(state["healthLossObserved"])
        self.assertFalse(report["automaticResume"] or report["movementAuthorized"])
        self.assertNotIn("motionFinish", report)
        self.dispatch.assert_called_once()

    def assert_vetoed(self):
        doc = json.loads((self.w.root/"receipts.json").read_bytes())
        self.assertTrue(doc["stopped"] and self.w.stop.stop_file.is_file() and self.w.stop.movement_file.is_file())
        self.assertFalse(any(r["receipt"]["inputSent"] for r in doc["inputs"]))
        self.assertNotIn("motionFinish", doc)
        self.assertNotIn("strike", self.events)
        self.assertIsNone(self.w.release)
        state = owner.terminal_feedback(self.w)["survival"]
        self.assertFalse(state["strikeReleaseVerified"] or state["hitCandidate"])
        self.assertIsNone(state["incomingAfterReleaseBarrier"])
        self.dispatch.assert_called_once()
        with self.assertRaisesRegex(owner.DefenseError, "expired-or-stopped-at-close"):
            self.w.check_closed()
        # The two vetoes leave either a terminal policy halt or an unissued
        # candidate. Neither is a complete replayable defense transaction.
        with self.assertRaises(replay.ReplayError):
            replay.replay(self.w.root)

    def test_selection_changes_before_positive_combat_cannot_arm(self):
        with self.assertRaisesRegex(owner.DefenseError, "changed-attack-selection"):
            self.run_turn("target")
        self.assertNotIn("ready", self.events)
        self.assert_vetoed()

    def test_external_stop_after_ready_prevents_the_only_strike(self):
        with self.assertRaisesRegex(owner.DefenseError, "expired-or-stopped"):
            self.run_turn("stop")
        self.assertEqual(self.events[-1], "ready")
        self.assert_vetoed()
