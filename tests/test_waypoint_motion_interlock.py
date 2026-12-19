"""Pure release receipt replay. No process, input, reader or system clock."""
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from pathlib import PureWindowsPath
import unittest

from scripts.waypoint_motion_interlock import BUILD_1182, validate_position_veto, validate_release, validate_withheld


BASE = datetime(2026, 12, 20, tzinfo=timezone.utc)
EPOCH = 639332836167806083
TARGET = dict(hostName="LEGION", processId=42, processStartUtcTicks=str(EPOCH),
              executableSha256=BUILD_1182.lower(), executablePath=r"C:\Game\rift_x64.exe", hwnd=99)
STOP = PureWindowsPath(r"C:\review\motion.stop")


def at(ms):
    return (BASE + timedelta(milliseconds=ms)).isoformat()


def fixture(key="a", *, stopped=False, sent=True, early=False, completed=True):
    config = dict(target=TARGET, unit_key=789, max_health=18208, owner=(7, EPOCH+1), stop_file=STOP,
                  input_tick=100, key=key, hold_ms=100, now=BASE+timedelta(milliseconds=700), hazard=stopped)
    gate = dict(schema="rr2.move-key-interlock/1", status="halted" if stopped else "completed",
                reason="stop-requested" if stopped else None, stopRequested=stopped, externalInput=False,
                ownerPid=7, ownerStartTicks=EPOCH+1, stopFile=str(STOP), desktopInputsDown=[],
                expectedInputTick=100, lastInputTick=300 if sent else 100,
                windowHandle="0x63", executablePath=TARGET["executablePath"])
    r = dict(machine="LEGION", processId=42, processStartUtcTicks=EPOCH, executableSha256=BUILD_1182,
             keys=[key], holdMilliseconds=100, xyzSettleMilliseconds=350 if key == "w" else 0,
             windowsInputAttempted=sent, windowsInputInserted=sent, keyDownAttempts=int(sent),
             keyDownInsertions=int(sent), keySendEvents=[], keyReleaseFallbacks=[], interlock=gate)
    if early:
        r.update(status="blocked", inputSent=False, reason="interlock-stop-before-admission")
        gate.update(checkedAtUtc=at(0), expectedPlayerKey="789", expectedMaximumHealth=18208)
        return r, config
    gate.update(playerKey="789", selectedTargetKey="0", health=18208, maximumHealth=18208,
                combat=False, sampledAtUtc=at(0), downInputTick=None, upInputTick=None, upSampledAtUtc=None)
    r.update(status="input-uncertain" if stopped else "input-inserted-game-response-unverified",
             focusAttempt=None, actorPoseSettleMilliseconds=0, actorPoseSettleApplied=False,
             xyzSettleApplied=key == "w" and not stopped, xyzFeedback=None, poseFeedback=None,
             turnRateCandidate=None, gameResponseVerified=False, allRequestedKeyDownsInserted=sent,
             releaseSucceeded=True, insertionUncertain=False, cancelled=False, targetLost=not completed,
             boundedActionCompleted=completed, error=None, observedMilliseconds=115,
             inputCallTiming=dict(startedAtUtc=at(10), completedAtUtc=at(126),
                                  monotonicElapsedMilliseconds=116, executorObservedMilliseconds=115,
                                  utcOrderValid=True, wallClockConsistentWithMonotonic=True,
                                  exactKeyDownUpTimesKnown=False))
    if key == "w":
        r["xyzFeedback"] = dict(status="unavailable-after-pulse" if stopped else "candidate-native-xyz-feedback",
                                gameResponseVerified=False, beforeXYZ=dict(unitKey="789"),
                                afterXYZ=None if stopped else dict(unitKey="789"))
        r["xyzTrace"] = dict(schema="rr2.move-key-xyz-trace/1", status="unavailable" if stopped else "candidate",
                             reason="No verified trace window." if stopped else None, gameResponseVerified=False,
                             samples=[] if stopped else [dict(unitKey="789")])
    window = dict(key=key, status="unavailable-keydown-not-confirmed", minimumMillisecondsCandidate=None,
                  maximumMillisecondsCandidate=None, midpointMillisecondsCandidate=None,
                  downCallStartedAtUtc=None, downCallCompletedAtUtc=None, upCallStartedAtUtc=None,
                  upCallCompletedAtUtc=None, exactKeyDownUpTimesKnown=False, gameResponseVerified=False)
    r["keyHoldWindows"] = [window]
    if not sent:
        r["error"] = "The selected target is no longer current."
        return r, config
    if not completed:
        r["error"] = "The selected target changed during the bounded hold."
    length = 100 if completed else 20
    gate.update(downInputTick=300-length, upInputTick=300, upSampledAtUtc=at(length+23))
    r["keyReleaseFallbacks"] = [dict(key=key, status="not-needed-foreground")]
    for phase, start in (("key-down", 20), ("key-up", length+21)):
        r["keySendEvents"].append(dict(key=key, phase=phase, callStartedAtUtc=at(start),
                                       callCompletedAtUtc=at(start+1), sendCallElapsedMilliseconds=1, inserted=True))
    window.update(status="candidate-sendinput-hold-bounds", minimumMillisecondsCandidate=length,
                  maximumMillisecondsCandidate=length+2, midpointMillisecondsCandidate=length+1,
                  downCallStartedAtUtc=at(20), downCallCompletedAtUtc=at(21),
                  upCallStartedAtUtc=at(length+21), upCallCompletedAtUtc=at(length+22))
    return r, config


def position_fixture(key="a", **options):
    row, cfg = fixture(key, **options)
    cfg["expected_position"] = (7164.19, 871.772, 3075.89)
    sample = dict(unitKey="789", startedAtUtc=at(-20), completedAtUtc=at(-10), captureAttempts=1)
    row["interlock"]["positionCheck"] = dict(
        sample, expected=dict(zip("xyz", cfg["expected_position"])),
        observed=dict(x=7164.19189453125, y=871.771484375, z=3075.890625))
    if key == "w":
        row["xyzFeedback"]["beforeXYZ"] = dict(sample, x=7164.192, y=871.7715, z=3075.8906)
    return row, cfg


def position_veto(key="a"):
    row, cfg = fixture(key, stopped=True, sent=False, early=True)
    del cfg["hazard"]
    cfg.update(now=BASE+timedelta(milliseconds=200), expected_position=(7164.23, 871.772, 3075.89))
    check = position_fixture(key)[0]["interlock"]["positionCheck"]
    check["expected"] = dict(zip("xyz", cfg["expected_position"]))
    row["reason"] = "interlock-position-changed-before-admission"
    row["interlock"].update(
        reason="position-changed", stopRequested=False, checkedAtUtc=at(25), positionCheck=check,
        idle=dict(playerKey="789", selectedTargetKey="0", combat=False, health=18208,
                  maximumHealth=18208, sampledAtUtc=at(0)))
    return row, cfg


class ReleaseTests(unittest.TestCase):
    def invalid(self, r, config, *changes, validator=validate_release):
        for dotpath, value in changes:
            with self.subTest(path=dotpath, value=value), self.assertRaises(ValueError):
                row = deepcopy(r)
                *parts, key = dotpath.split(".")
                node = row
                for part in parts:
                    node = node[int(part) if part.isdigit() else part]
                node[key] = value
                validator(row, **config)

    def test_position_pin_required_on_all_admitted_pulses_including_interrupts(self):
        for key in "adw":
            for options in ({}, dict(stopped=True), dict(stopped=True, completed=False),
                            dict(stopped=True, completed=False, sent=False)):
                with self.subTest(key=key, options=options):
                    r, cfg = position_fixture(key, **options)
                    tick = 300 if options.get("sent", True) else 100
                    self.assertEqual(validate_release(r, **cfg), tick)
                    for pos in ((1, 2, 3), (True, 0, 0), (0, 1), list(cfg["expected_position"])):
                        with self.assertRaises(ValueError):
                            validate_release(r, **dict(cfg, expected_position=pos))
                    del r["interlock"]["positionCheck"]
                    with self.assertRaises(ValueError):
                        validate_release(r, **cfg)
                    del cfg["expected_position"]
                    self.assertEqual(validate_release(r, **cfg), tick)
        early, cfg = fixture("w", stopped=True, sent=False, early=True)
        self.assertEqual(validate_release(early, expected_position=(1., 2., 3.), **cfg), 100)
        self.invalid(early, cfg, ("interlock.positionCheck", None))

    def test_position_check_always_verified_and_matches_w_trace_single_precision(self):
        r, cfg = position_fixture("w")
        del cfg["expected_position"]
        self.assertEqual(validate_release(r, **cfg), 300)
        self.invalid(r, cfg, ("interlock.positionCheck", None),
                     ("interlock.positionCheck.unitKey", "9"),
                     ("interlock.positionCheck.expected.x", float("nan")),
                     ("interlock.positionCheck.expected.y", 870.),
                     ("interlock.positionCheck.observed.z", float("inf")),
                     ("interlock.positionCheck.observed.x", 7164.192),
                     ("interlock.positionCheck.observed.extra", 1),
                     ("interlock.positionCheck.captureAttempts", True),
                     ("interlock.positionCheck.captureAttempts", 4),
                     ("interlock.positionCheck.extra", False),
                     ("xyzFeedback.beforeXYZ.x", 7164.193),
                     ("xyzFeedback.beforeXYZ.y", False),
                     ("xyzFeedback.beforeXYZ.z", 3075.889),
                     ("xyzFeedback.beforeXYZ.captureAttempts", 2),
                     ("xyzFeedback.beforeXYZ.startedAtUtc", at(-21)),
                     ("xyzFeedback.beforeXYZ.completedAtUtc", at(-9)))
        r["interlock"]["positionCheck"]["captureAttempts"] = 3
        r["xyzFeedback"]["beforeXYZ"]["captureAttempts"] = 3
        self.assertEqual(validate_release(r, **cfg), 300)

    def test_xyz_window_ends_at_actual_down_or_executor_start_without_down(self):
        for sent, first in ((True, -230), (False, -240)):
            r, cfg = position_fixture("d", stopped=True, sent=sent, completed=sent)
            r["interlock"]["positionCheck"]["startedAtUtc"] = at(first)
            self.assertEqual(validate_release(r, **cfg), 300 if sent else 100)
            self.invalid(r, cfg, ("interlock.positionCheck.startedAtUtc", at(first-.001)),
                         ("interlock.positionCheck.startedAtUtc", at(-9)),
                         ("interlock.positionCheck.completedAtUtc", at(.001)))

    def test_distance_is_strict_xyz_with_equality_only_a_veto(self):
        for make, validate, tick in ((position_fixture, validate_release, 300),
                                     (position_veto, validate_position_veto, 100)):
            r, cfg = make()
            pin = r["interlock"]["positionCheck"]
            pin["observed"] = dict.fromkeys("xyz", 0.)
            for position, veto in (((.019999, 0., 0.), False), ((0., .020, 0.), True),
                                   ((.012, .012, .012), True)):
                with self.subTest(make=make.__name__, position=position):
                    cfg["expected_position"] = position
                    pin["expected"] = dict(zip("xyz", position))
                    if veto == (make is position_veto):
                        self.assertEqual(validate(r, **cfg), tick)
                    else:
                        with self.assertRaisesRegex(ValueError, "position-drift"):
                            validate(r, **cfg)

    def test_position_veto_requires_exact_idle_pins_no_input_and_unchanged_tick(self):
        for key in "adw":
            r, cfg = position_veto(key)
            self.assertEqual(validate_position_veto(r, **cfg), 100)
            with self.assertRaises(ValueError):
                validate_release(r, hazard=True, **cfg)
            with self.assertRaises(ValueError):
                validate_withheld(r, **{k: v for k, v in cfg.items() if k != "expected_position"})
        self.invalid(r, cfg, ("inputSent", True), ("keySendEvents", [{}]), ("keyDownAttempts", 1),
                     ("keyDownInsertions", False), ("windowsInputAttempted", True),
                     ("releaseSucceeded", True), ("interlock.lastInputTick", 99),
                     ("interlock.externalInput", True), ("interlock.stopRequested", True),
                     ("interlock.idleChange", {}), ("interlock.idle.combat", True),
                     ("interlock.idle.health", 18207), ("interlock.idle.selectedTargetKey", "1"),
                     ("interlock.idle.playerKey", "1"), ("interlock.idle.sampledAtUtc", at(-11)),
                     ("interlock.positionCheck.startedAtUtc", at(-225.001)),
                     ("interlock.positionCheck.expected.x", 7164.231),
                     ("interlock.checkedAtUtc", at(-1)), ("interlock.checkedAtUtc", at(201)),
                     ("interlock.positionCheck.unitKey", "1"), ("interlock.positionCheck.observed.x", 7164.23),
                     validator=validate_position_veto)
        for change in (dict(expected_position=None), dict(expected_position=(1., 2., 3.)),
                       dict(now=BASE+timedelta(milliseconds=251))):
            with self.assertRaises(ValueError):
                validate_position_veto(r, **dict(cfg, **change))

    def test_full_pulse_new_tick_and_race_after_completion(self):
        for key in "adw":
            r, cfg = fixture(key)
            self.assertEqual(validate_release(r, **cfg), 300)
            cfg.update(hazard=True)
            self.assertEqual(validate_release(r, **cfg), 300)
            cfg.update(input_tick=300)
            with self.assertRaises(ValueError):
                validate_release(r, **cfg)

    def test_stop_during_hold_or_settle_requires_positive_handoff(self):
        for completed in (True, False):
            r, cfg = fixture("w", stopped=True, completed=completed)
            self.assertEqual(validate_release(r, **cfg), 300)
            self.invalid(r, cfg, ("error", "owner lost"), ("targetLost", completed),
                         ("interlock.downInputTick", 299 if completed else 200),
                         ("interlock.reason", "owner-lost"), ("interlock.stopRequested", False),
                         ("interlock.externalInput", True), ("interlock.desktopInputsDown", ["other"]),
                         ("releaseSucceeded", False), ("keySendEvents.1.inserted", False))
            with self.assertRaises(ValueError):
                validate_release(r, **dict(cfg, hazard=False))

    def test_stop_before_keydown_only_when_proven(self):
        for early in (False, True):
            r, cfg = fixture("w", stopped=True, sent=False, completed=False, early=early)
            self.assertEqual(validate_release(r, **cfg), 100)
            self.invalid(r, cfg, ("interlock.lastInputTick", 101), ("windowsInputAttempted", True),
                         ("keyDownAttempts", 1), ("keyDownInsertions", True), ("keySendEvents", [{}]),
                         ("interlock.upInputTick", 100), ("keyReleaseFallbacks", [{}]),
                         ("interlock.stopFile", r"C:\review\owner.stop"))
            with self.assertRaises(ValueError):
                validate_release(r, **dict(cfg, hazard=False))
        self.invalid(r, cfg, ("reason", "other"), ("interlock.checkedAtUtc", at(-600)),
                     ("interlock.expectedPlayerKey", "123"), ("inputSent", True),
                     ("allRequestedKeyDownsInserted", True))
        with self.assertRaises(ValueError):
            validate_release(dict(status="blocked", inputSent=False, reason=r["reason"]), **cfg)

    def test_identity_and_exact_pulse_pins(self):
        r, cfg = fixture()
        self.invalid(r, cfg, ("machine", "elsewhere"), ("processId", 41), ("processStartUtcTicks", EPOCH+1),
                     ("executableSha256", "F"*64), ("keys", ["a", "d"]), ("holdMilliseconds", 101),
                     ("interlock.playerKey", "0789"), ("interlock.ownerPid", 8),
                     ("interlock.ownerStartTicks", EPOCH+2), ("interlock.health", 1),
                     ("interlock.combat", None), ("interlock.selectedTargetKey", "123"),
                     ("interlock.maximumHealth", 100), ("interlock.stopFile", "relative"),
                     ("interlock.windowHandle", "0x64"), ("interlock.executablePath", r"C:\rift_x64.exe"),
                     ("interlock.schema", "legacy"), ("interlock.expectedInputTick", 101))
        for change in [dict(owner=(42, EPOCH)), dict(input_tick=True), dict(hazard=1), dict(hold_ms=151),
                       dict(now=BASE.replace(tzinfo=None)), dict(unit_key=0), dict(key="s")]:
            with self.assertRaises(ValueError):
                validate_release(r, **dict(cfg, **change))

    def test_uncertain_releases_and_timing_corruption(self):
        r, cfg = fixture()
        self.invalid(r, cfg, ("releaseSucceeded", 1), ("keyDownInsertions", True),
                     ("keySendEvents.0.phase", "key-up"), ("keySendEvents.1.key", "w"),
                     ("keyReleaseFallbacks.0.status", "queued-game-consumption-unverified"),
                     ("keySendEvents.1.callCompletedAtUtc", at(110)), ("keyHoldWindows.0.key", "w"),
                     ("keyHoldWindows.0.upCallStartedAtUtc", at(120)),
                     ("keyHoldWindows.0.minimumMillisecondsCandidate", 90),
                     ("keyHoldWindows.0.midpointMillisecondsCandidate", float("nan")),
                     ("inputCallTiming.startedAtUtc", at(26)), ("inputCallTiming.completedAtUtc", at(119)),
                     ("observedMilliseconds", 0), ("inputCallTiming.wallClockConsistentWithMonotonic", False),
                     ("interlock.sampledAtUtc", at(-240)), ("interlock.downInputTick", 100),
                     ("interlock.downInputTick", 300), ("interlock.lastInputTick", 301),
                     ("interlock.upSampledAtUtc", at(120)), ("interlock.upInputTick", 0))
        for now in (BASE+timedelta(milliseconds=110), BASE+timedelta(milliseconds=1373)):
            with self.assertRaises(ValueError):
                validate_release(r, **dict(cfg, now=now))

    def test_xyz_measurement_belongs_to_the_same_pulse(self):
        r, cfg = fixture("w")
        self.invalid(r, cfg, ("xyzSettleMilliseconds", 349), ("xyzSettleApplied", False),
                     ("xyzFeedback.beforeXYZ.unitKey", "9"), ("xyzFeedback.afterXYZ.unitKey", "9"),
                     ("xyzTrace.samples.0.unitKey", "9"), ("xyzTrace.status", "unavailable"))
        with self.assertRaises(ValueError):
            validate_release(r, **dict(cfg, now=BASE+timedelta(milliseconds=300)))

    def test_tick_wrap_and_seventh_digit_comparison(self):
        r, cfg = fixture()
        r["interlock"].update(downInputTick=2**32-40, upInputTick=60, lastInputTick=60)
        self.assertEqual(validate_release(r, **cfg), 60)
        self.invalid(r, cfg, ("keyHoldWindows.0.downCallCompletedAtUtc",
                              "2026-12-20T00:00:00.0210001+00:00"))


if __name__ == "__main__":
    unittest.main()
