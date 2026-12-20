"""Offline handoff fixtures only. A positive idle veto is not a movement release."""
from copy import deepcopy
from datetime import timedelta
import json
from pathlib import Path
import time
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, Mock, patch

from scripts.waypoint_motion_interlock import validate_release, validate_withheld
from scripts import guarded_terrain_waypoint as guarded
from tests.test_waypoint_motion_interlock import BASE, at, fixture


def withheld(key="w", *, combat=True, hp=18208):
    row, args = fixture(key, stopped=True, sent=False, early=True)
    del args["hazard"]
    args["now"] = BASE+timedelta(milliseconds=200)
    row["reason"] = "interlock-idle-changed-before-admission"
    row["interlock"].update(
        reason="player-idle-changed", stopRequested=False, checkedAtUtc=at(150),
        idleChange=dict(playerKey="789", selectedTargetKey="0", combat=combat, health=hp,
                        maximumHealth=18208, sampledAtUtc=at(10)))
    return row, args


def motion_pose(window):
    window.last.frame = dict(sequence=27, player=dict(id="u0000000000000315", player=True,
                                                       coordX=3., coordY=10., coordZ=5.))
    return SimpleNamespace(acquired=time.monotonic(), position=guarded.wp.Position(3., 10., 5.))


def position_check(x=3.):
    return dict(unitKey="789", expected=dict(x=3., y=10., z=5.), observed=dict(x=x, y=10., z=5.),
                startedAtUtc=at(-10), completedAtUtc=at(-5), captureAttempts=1)


class HandoffTests(unittest.TestCase):
    def test_later_pulses_also_recheck_lua_against_the_planned_pose(self):
        for key in "adw":
            window, pool = Mock(), Mock()
            window.reader, window.key, window.defend = Path("native"), 789, True
            window.remaining.return_value = 10.
            pose = motion_pose(window)
            window.last.frame["player"]["coordZ"] += .021
            gate = guarded.MotionGate(window, pool)
            gate.check, gate.idle = Mock(), Mock()
            gate.pulses = 1
            cmd = ["native", "move-key", "--no-focus", "--execute"]
            if key == "w":
                cmd.append("--trace-xyz")
            with self.subTest(key=key), self.assertRaisesRegex(guarded.DefenseError, "lua-pose"):
                gate.move(Mock(), cmd, SimpleNamespace(key=key, hold_ms=100), pose)
            pool.submit.assert_not_called()
            self.assertEqual(gate.pulses, 1)

    def test_interior_start_rechecks_current_lua_position_before_dispatch(self):
        window, pool = Mock(), Mock()
        window.reader, window.key, window.defend = Path("native"), 10, True
        window.remaining.return_value = 10.
        window.last.frame = dict(sequence=10, player=dict(id="u000000000000000A", player=True, coordX=0.,
                                             coordY=10., coordZ=1.))
        gate = guarded.MotionGate(window, pool)
        gate.check, gate.idle = Mock(), Mock()
        gate.watch_entry = Mock(side_effect=ValueError("outside interior"))
        command = ["native", "move-key", "--no-focus", "--execute", "--trace-xyz"]
        action = SimpleNamespace(key="w", hold_ms=100)
        pose = SimpleNamespace(acquired=time.monotonic(), position=guarded.wp.Position(0., 10., 1.))
        with self.assertRaisesRegex(ValueError, "outside interior"):
            gate.move(Mock(), command, action, pose)
        gate.watch_entry.assert_called_once_with(pose.position)
        window.last.frame["player"]["coordZ"] = 1.2
        with self.assertRaisesRegex(guarded.DefenseError, "lua-pose"):
            gate.move(Mock(), command, action, pose)
        pool.submit.assert_not_called()
        self.assertEqual(gate.pulses, 0)

    def test_inflight_hazard_waits_for_release_and_rejects_mixed_evidence(self):
        for kind in ("normal", "stop-during-hold", "stop-during-settle", "external", "gap", "lost",
                     "failed-exit", "unexpected-success"):
            interrupted = kind not in ("normal", "failed-exit")
            row, args = fixture("w", stopped=interrupted, completed=kind != "stop-during-hold")
            check = row["interlock"]["positionCheck"] = position_check()
            row["xyzFeedback"]["beforeXYZ"] = dict(check["observed"], unitKey=check["unitKey"],
                startedAtUtc=check["startedAtUtc"], completedAtUtc=check["completedAtUtc"], captureAttempts=1)
            if kind == "lost":
                row["releaseSucceeded"] = False
            window, pool = Mock(), Mock()
            window.reader, window.root = Path("native"), Path(".")
            window.decision, window.release = dict(action="watch"), None
            window.remaining.return_value = 10
            window.native.tick, window.native.owner = args["input_tick"], args["owner"]
            window.native.alert = window.stream.hazardous = False
            window.target, window.key, window.maximum = args["target"], args["unit_key"], args["max_health"]
            window.stop.movement_file = stop = MagicMock()
            stop.__fspath__.return_value = str(args["stop_file"])
            stop.exists.side_effect = lambda: window.stream.hazardous
            task = pool.submit.return_value
            task.done.side_effect = [False, True]
            status = 2 if interrupted else 0
            if kind == "failed-exit":
                status = 2
            elif kind == "unexpected-success":
                status = 0
            task.result.return_value = SimpleNamespace(stdout=json.dumps(row), returncode=status)

            def drain():
                if pool.submit.called:
                    window.stream.hazardous = interrupted
                    if kind == "gap":
                        raise ValueError("sequence-gap")

            window._drain.side_effect = drain
            window.monitor.side_effect = lambda _: task.result.assert_called_once()
            gate = guarded.MotionGate(window, pool)
            command = ["native", "move-key", "--no-focus", "--execute", "--trace-xyz"]
            action = SimpleNamespace(key="w", hold_ms=100)
            pose = motion_pose(window)
            with self.subTest(kind=kind), patch.object(guarded, "_save") as save, \
                    patch.object(guarded, "datetime") as dt, patch.object(guarded, "last_input") as tick:
                dt.now.return_value = args["now"]
                tick.return_value = 301 if kind == "external" else 300
                if kind == "normal":
                    self.assertIs(gate.move(Mock(), command, action, pose), task.result.return_value)
                elif kind in ("stop-during-hold", "stop-during-settle"):
                    with self.assertRaises(guarded.wp.Stopped):
                        gate.move(Mock(), command, action, pose)
                    with self.assertRaises(guarded.wp.Stopped):
                        gate.check()
                    window.monitor.assert_called_once()
                else:
                    with self.assertRaises(ValueError):
                        gate.move(Mock(), command, action, pose)
                task.result.assert_called_once()
                delivery, handoff = save.call_args_list
                self.assertEqual(delivery.args, (Path("delivery-1.json"), row))
                self.assertEqual(handoff.args[0], Path("handoff-1.json"))
                report = handoff.args[1]
                cmd = pool.submit.call_args.args[1]
                self.assertEqual(cmd[cmd.index("--expect-xyz")+1], "3.0,10.0,5.0")
                self.assertEqual(report["expectedPosition"], check["expected"])
                self.assertEqual(report["luaSequence"], 27)
                self.assertGreaterEqual(report["luaSelectedAt"], pose.acquired)
                self.assertEqual(report["exitCode"], status)
                self.assertEqual(report["validationUtc"], None if kind in ("gap", "failed-exit", "unexpected-success")
                                 else args["now"].isoformat())
                self.assertEqual(report["recheckedInputTick"], tick.return_value if tick.called else None)
                self.assertEqual(report["recheckedAtUtc"], args["now"].isoformat() if tick.called else None)
                if kind in ("gap", "external", "lost", "failed-exit", "unexpected-success"):
                    self.assertTrue(window.stop.set.called)
                    self.assertEqual(window.native.tick, args["input_tick"])
                    window.monitor.assert_not_called()
                else:
                    window.stop.set.assert_not_called()
                    self.assertEqual(window.native.tick, 300)
                if kind == "normal":
                    window.monitor.assert_not_called()

    def test_gate_only_monitors_authenticated_withheld_receipt_after_rechecking_input(self):
        for kind in ("stable", "position", "false-position", "changed-tick", "mixed", "abnormal-exit"):
            row, args = withheld()
            if kind in ("position", "false-position"):
                row["reason"] = "interlock-position-changed-before-admission"
                g = row["interlock"]
                g.update(reason="position-changed", idle=dict(g.pop("idleChange"), combat=False),
                         positionCheck=position_check(3.125 if kind == "position" else 3.))
            verified = kind in ("stable", "position")
            if kind == "mixed":
                row["keyDownAttempts"] = 1
            window, pool = Mock(), Mock()
            window.reader, window.root = Path("native"), Path(".")
            window.remaining.return_value = 10
            window.native.tick, window.native.owner = args["input_tick"], args["owner"]
            window.stop.movement_file = args["stop_file"]
            window.stream.hazardous = False
            window.target, window.key, window.maximum = args["target"], args["unit_key"], args["max_health"]
            pool.submit.return_value.result.return_value = SimpleNamespace(
                stdout=json.dumps(row), returncode=3 if kind == "abnormal-exit" else 2)
            gate = guarded.MotionGate(window, pool)
            command = ["native", "move-key", "--no-focus", "--execute", "--trace-xyz"]
            exception = (guarded.wp.Stopped if verified else
                         guarded.DefenseError if kind == "changed-tick" else ValueError)
            with self.subTest(kind=kind), patch.object(gate, "check"), patch.object(guarded, "_save") as save, \
                    patch.object(guarded, "datetime") as dt, patch.object(guarded, "last_input") as tick, \
                    patch.object(guarded, "validate_release") as normal:
                dt.now.return_value = args["now"]
                tick.return_value = args["input_tick"]+int(kind == "changed-tick")
                with self.assertRaises(exception):
                    gate.move(Mock(), command, SimpleNamespace(key="w", hold_ms=100),
                              motion_pose(window))
                normal.assert_not_called()
                pool.submit.assert_called_once()
                self.assertEqual(save.call_args.args[1]["recheckedInputTick"],
                                 tick.return_value if verified or kind == "changed-tick" else None)
                if kind != "abnormal-exit":
                    window.stop.release_motion.assert_called_once()
                self.assertEqual(window.monitor.call_count, int(verified))
                self.assertEqual(window.native.tick, args["input_tick"])
                self.assertEqual(gate.interrupted, verified)

    def test_verified_change_preserves_tick_but_is_not_a_normal_release(self):
        for key in "adw":
            for combat, hp in ((True, 18208), (True, 18000), (False, 18000)):
                row, args = withheld(key, combat=combat, hp=hp)
                self.assertEqual(validate_withheld(row, **args), args["input_tick"])
                for hazard in (True, False):
                    with self.assertRaises(ValueError):
                        validate_release(row, hazard=hazard, **args)

    def test_wrong_owner_health_or_bracket_is_terminal(self):
        row, args = withheld()
        for changes in (dict(playerKey="790"), dict(selectedTargetKey="1"), dict(combat=False),
                        dict(health=0), dict(health=True), dict(health=18209), dict(maximumHealth=18209),
                        dict(combat=1), dict(sampledAtUtc=at(-51)), dict(sampledAtUtc=at(151)),
                        dict(sampledAtUtc=None), dict(inputSent=False)):
            bad = deepcopy(row)
            bad["interlock"]["idleChange"].update(changes)
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                validate_withheld(bad, **args)
        for changes in (dict(input_tick=101), dict(unit_key=1), dict(key="a"), dict(owner=(56, 1)),
                        dict(now=BASE.replace(tzinfo=None)), dict(now=BASE+timedelta(milliseconds=261))):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                validate_withheld(row, **dict(args, **changes))

    def test_no_combining_intervention_stop_or_executor_receipts(self):
        row, args = withheld()
        for changes in (dict(keyDownAttempts=1), dict(keyDownInsertions=False), dict(keySendEvents=[{}]),
                        dict(windowsInputAttempted=True), dict(windowsInputInserted=True),
                        dict(reason="interlock-stop-before-admission"), dict(status="completed"),
                        dict(inputSent=True), dict(inputCallTiming=None), dict(releaseSucceeded=True),
                        dict(xyzTrace={}), dict(machine="OTHER")):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                validate_withheld(dict(row, **changes), **args)
        for changes in (dict(stopRequested=True), dict(desktopInputsDown=["x"]),
                        dict(lastInputTick=105), dict(externalInput=True), dict(checkedAtUtc=at(201)),
                        dict(reason="stop-requested"), dict(upInputTick=None),
                        dict(expectedPlayerKey="7890"), dict(windowHandle="0x64")):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                validate_withheld(dict(row, interlock=dict(row["interlock"], **changes)), **args)

    def test_ordinary_early_stop_and_ambiguous_failures_stay_separate(self):
        row, args = withheld()
        early, cfg = fixture("w", stopped=True, sent=False, early=True)
        self.assertEqual(validate_release(early, **cfg), 100)
        for ambiguous in (early, dict(status="blocked", inputSent=False), None, fixture("w")[0]):
            with self.assertRaises(ValueError):
                validate_withheld(ambiguous, **args)
        early["interlock"]["idleChange"] = row["interlock"]["idleChange"]
        with self.assertRaises(ValueError):
            validate_release(early, **cfg)
