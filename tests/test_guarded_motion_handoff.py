"""Offline handoff fixtures only. A positive idle veto is not a movement release."""
from copy import deepcopy
from datetime import timedelta
import unittest

from scripts.waypoint_motion_interlock import validate_release, validate_withheld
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


class HandoffTests(unittest.TestCase):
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
