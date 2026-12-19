"""Check one build 1182 move-key release without reading the desktop or files.

The caller owns receipt provenance, the live last-input recheck, and STOP.
hazard=True attests that this supervisor created the movement STOP for this
interruption. A returned tick establishes no movement, route or combat result.
"""
from datetime import datetime, timedelta, timezone
import math
import ntpath
import os
import re
import struct

from scripts.physical_combat_watch import _identity
from scripts.physical_rift import _utc_tick_order_key, valid_host_name
from scripts.summarize_native_vitals_burst import BUILD_1182

_MS = 10_000
_TTL = 1250 * _MS
_EARLY = "interlock-stop-before-admission"
_STOP = "stop-requested"
_NO_DOWN_ERRORS = {
    "The selected target is no longer current.",
    "The selected target changed before all keys were pressed.",
}
_INTERRUPTED_ERRORS = {
    "The selected target changed during input setup.",
    "The selected target changed during the bounded hold.",
}


def _require(ok, reason):
    if not ok:
        raise ValueError("motion-interlock-" + reason)


def _fields(row, **expected):
    for name, value in expected.items():
        _require(type(row[name]) is type(value) and row[name] == value, "invalid-" + name)


def _int(value, lo=0, hi=2**32-1):
    _require(type(value) is int and lo <= value <= hi, "integer")
    return value


def _ms(value):
    _require(type(value) in (float, int) and 0 <= value <= 1000 and math.isfinite(value), "duration")
    return value


def _ticks(value):
    dt, digit = _utc_tick_order_key(value)
    delta = dt - datetime(1, 1, 1, tzinfo=timezone.utc)
    return ((delta.days * 86400 + delta.seconds) * 1_000_000 + delta.microseconds) * 10 + digit


def _path(value):
    drive, tail = ntpath.splitdrive(value)
    _require(isinstance(value, str) and re.fullmatch("[A-Za-z]:", drive)
             and tail.startswith(("\\", "/")) and ntpath.basename(tail)
             and not any(c in tail for c in ":\0") and ".." not in tail.replace("/", "\\").split("\\"),
             "invalid-path")
    return ntpath.normcase(value)


def _timing(row, sample, now, hold):
    timing = row["inputCallTiming"]
    _fields(timing, utcOrderValid=True, wallClockConsistentWithMonotonic=True,
            exactKeyDownUpTimesKnown=False)
    start, end = (_ticks(timing[name]) for name in ("startedAtUtc", "completedAtUtc"))
    duration = _ms(timing["monotonicElapsedMilliseconds"])
    executor = _ms(timing["executorObservedMilliseconds"])
    _require(sample <= start <= end <= now and start-sample <= 250*_MS
             and now-end <= _TTL and 0 < executor <= duration <= hold+150
             and abs(duration - (end-start)/_MS) <= 5
             and abs(_ms(row["observedMilliseconds"])-executor) <= .051, "executor-window")
    return start, end, executor


def _sent_pair(row, gate, key, hold, timing, now, tick, completed):
    _fields(row, windowsInputInserted=True, windowsInputAttempted=True, allRequestedKeyDownsInserted=True,
            keyDownAttempts=1, keyDownInsertions=1, keyReleaseFallbacks=[dict(key=key, status="not-needed-foreground")])
    start, end, executor = timing
    down, up = row["keySendEvents"]
    stamps = []
    for event, phase in ((down, "key-down"), (up, "key-up")):
        _fields(event, key=key, phase=phase, inserted=True)
        a, b = (_ticks(event[name]) for name in ("callStartedAtUtc", "callCompletedAtUtc"))
        _require(a <= b and abs(_ms(event["sendCallElapsedMilliseconds"])-(b-a)/_MS) <= 5, "send-duration")
        stamps.extend((a, b))
    a, b, c, d = stamps
    seen = _ticks(gate["upSampledAtUtc"])
    _require(start <= a <= b < c <= d <= seen <= end and seen-d <= 10*_MS
             and now-d <= _TTL and a-_ticks(gate["sampledAtUtc"]) <= 250*_MS, "send-order")
    window, = row["keyHoldWindows"]
    _fields(window, key=key, status="candidate-sendinput-hold-bounds",
            exactKeyDownUpTimesKnown=False, gameResponseVerified=False)
    names = ("downCallStartedAtUtc", "downCallCompletedAtUtc", "upCallStartedAtUtc", "upCallCompletedAtUtc")
    _require([_ticks(window[k]) for k in names] == stamps, "inconsistent-hold")
    low, high, mid = (_ms(window[k+"MillisecondsCandidate"]) for k in ("minimum", "maximum", "midpoint"))
    _require(0 < low <= mid <= high <= min(executor, hold+100)
             and abs(2*mid-low-high) <= .001 and abs(low-(c-b)/_MS) <= 5 and abs(high-(d-a)/_MS) <= 5
             and (not completed or low >= hold-1), "hold-duration")
    pressed, released = _int(gate["downInputTick"]), _int(gate["upInputTick"])
    # Windows input ticks are DWORDs. Allow two timer quanta of measurement
    # skew, but not a release unrelated to this measured hold (including wrap).
    elapsed = (released-pressed) % 2**32
    _require(pressed != tick and released != tick and max(1, low-32) <= elapsed <= high+32
             and _int(gate["lastInputTick"]) == released, "input-changed-or-ambiguous")
    return released


def _feedback(row, key, unit, stopped):
    # Check the requested command and owner. The route verifier still owns
    # displacement, intermediate trace and collision checks.
    _fields(row, actorPoseSettleMilliseconds=0, actorPoseSettleApplied=False, poseFeedback=None,
            turnRateCandidate=None, gameResponseVerified=False, focusAttempt=None)
    if key != "w":
        _fields(row, xyzSettleApplied=False, xyzFeedback=None)
        _require("xyzTrace" not in row, "unexpected-trace")
        return
    feedback, trace = row["xyzFeedback"], row["xyzTrace"]
    _fields(feedback, gameResponseVerified=False)
    _fields(trace, schema="rr2.move-key-xyz-trace/1", gameResponseVerified=False)
    _require(type(row["xyzSettleApplied"]) is bool and feedback["beforeXYZ"]["unitKey"] == unit
             and (feedback["afterXYZ"] is None or feedback["afterXYZ"]["unitKey"] == unit)
             and isinstance(trace["samples"], list) and len(trace["samples"]) <= 30
             and all(s["unitKey"] == unit for s in trace["samples"]), "xyz-owner")
    if stopped:
        _fields(trace, status="unavailable", samples=[])
    else:
        _fields(row, xyzSettleApplied=True)
        _fields(feedback, status="candidate-native-xyz-feedback")
        _fields(trace, status="candidate", reason=None)
        _require(feedback["afterXYZ"] and trace["samples"], "incomplete-trace")


def _no_down(row, gate, tick, early):
    _fields(row, windowsInputAttempted=False, windowsInputInserted=False, keyDownAttempts=0,
            keyDownInsertions=0, keySendEvents=[], keyReleaseFallbacks=[])
    _fields(gate, lastInputTick=tick)
    _require(all(gate.get(name) is None for name in ("downInputTick", "upInputTick", "upSampledAtUtc")),
             "unexpected-tick")
    if early:
        _fields(row, reason=_EARLY, inputSent=False)
        _require(not any(k in row for k in ("inputCallTiming", "keyHoldWindows", "error", "cancelled",
                                           "allRequestedKeyDownsInserted", "insertionUncertain", "targetLost",
                                           "boundedActionCompleted", "releaseSucceeded", "xyzTrace"))
                 and "sampledAtUtc" not in gate, "unexpected-executor")
    else:
        _fields(row, allRequestedKeyDownsInserted=False, boundedActionCompleted=False, xyzSettleApplied=False)
        window, = row["keyHoldWindows"]
        _fields(window, key=row["keys"][0], status="unavailable-keydown-not-confirmed",
                minimumMillisecondsCandidate=None, maximumMillisecondsCandidate=None,
                midpointMillisecondsCandidate=None, downCallStartedAtUtc=None, downCallCompletedAtUtc=None,
                upCallStartedAtUtc=None, upCallCompletedAtUtc=None)
        _require((row["targetLost"] is True and row["error"] in _NO_DOWN_ERRORS)
                 or (row["targetLost"] is False and row["error"] == "InvalidOperationException: stop-requested"),
                 "unconfirmed-stop")
    return tick


def _validate_pins(r, g, target, unit_key, max_health, owner, stop_file, input_tick, key, hold_ms, now):
    _require(isinstance(now, datetime) and now.utcoffset() == timedelta(0)
             and key in ("a", "d", "w") and type(owner) is tuple,
             "arguments")
    now = _ticks(now.isoformat())
    _int(input_tick)
    _int(hold_ms, 20, 150)
    _int(unit_key, 1, 2**64-1)
    _int(max_health, 1, 2**31-1)
    pid, epoch, sha = _identity(target)
    supervisor, started = owner
    _int(supervisor, 1, 2**31-1)
    _int(started, 1, now)
    _require(valid_host_name(target["hostName"]) and pid != supervisor and sha == BUILD_1182
             and r["executableSha256"].upper() == sha
             and re.fullmatch(r"0[xX][0-9a-fA-F]+", g["windowHandle"])
             and int(g["windowHandle"], 16) == _int(target["hwnd"], 1, 2**63-1)
             and _path(g["executablePath"]) == _path(target["executablePath"])
             and ntpath.basename(g["executablePath"]).casefold() == "rift_x64.exe"
             and _path(g["stopFile"]) == _path(os.fspath(stop_file)), "identity")
    _fields(r, machine=target["hostName"], processId=pid, processStartUtcTicks=epoch,
            keys=[key], holdMilliseconds=hold_ms, xyzSettleMilliseconds=350 if key == "w" else 0)
    _fields(g, schema="rr2.move-key-interlock/1", ownerPid=supervisor, ownerStartTicks=started,
            externalInput=False, desktopInputsDown=[], expectedInputTick=input_tick)
    return now, max(started, epoch)


def _xyz(values):
    _require(type(values) is tuple and len(values) == 3
             and all(type(v) in (float, int) and -1e7 <= v <= 1e7 for v in values), "invalid-position")
    return values


def _float32(values):
    # W's existing beforeXYZ uses shortest round-trip single-precision JSON.
    return struct.unpack("<fff", struct.pack("<fff", *values))


def _position(check, expected, unit, epoch, sample, boundary, *, veto=False, before=None):
    fields = {"expected", "observed", "unitKey", "startedAtUtc", "completedAtUtc", "captureAttempts"}
    _require(type(check) is dict and set(check) == fields
             and all(type(check[k]) is dict and set(check[k]) == set("xyz") for k in ("expected", "observed")),
             "position-fields")
    _fields(check, unitKey=unit)
    attempts = _int(check["captureAttempts"], 1, 3)
    start, end = _ticks(check["startedAtUtc"]), _ticks(check["completedAtUtc"])
    _require(epoch < start <= end <= sample <= boundary and boundary-start <= 250*_MS, "position-time")
    goal, actual = (_xyz(tuple(check[k][axis] for axis in "xyz")) for k in ("expected", "observed"))
    _require(expected is None or goal == expected, "position-pin")
    _require(actual == _float32(actual), "position-precision")
    # Keep the native order of operations at the strict .020 boundary.
    dx, dy, dz = (a-b for a, b in zip(goal, actual))
    _require((math.sqrt(dx*dx + dy*dy + dz*dz) >= .020) == veto, "position-drift")
    if before is not None:
        _fields(before, unitKey=unit, captureAttempts=attempts)
        _require(start == _ticks(before["startedAtUtc"]) and end == _ticks(before["completedAtUtc"])
                 and actual == _float32(_xyz(tuple(before[k] for k in "xyz"))), "position-before")


def _veto(receipt, target, unit_key, max_health, owner, stop_file, input_tick, key, hold_ms, now,
          expected_position=None):
    """Both pre-admission vetoes require a positive sample and zero attempted keys."""
    drift = expected_position is not None
    r, g = receipt, receipt["interlock"]
    now, epoch = _validate_pins(r, g, target, unit_key, max_health, owner, stop_file,
                                input_tick, key, hold_ms, now)
    sample = g["idle" if drift else "idleChange"]
    gate_fields = set("schema status reason stopRequested externalInput expectedInputTick "
                      "lastInputTick checkedAtUtc expectedPlayerKey expectedMaximumHealth "
                      "ownerPid ownerStartTicks stopFile desktopInputsDown windowHandle executablePath".split())
    gate_fields.update(("idle", "positionCheck") if drift else ("idleChange",))
    _require(set(r) == set("status reason inputSent machine processId processStartUtcTicks "
                            "executableSha256 keys holdMilliseconds xyzSettleMilliseconds "
                            "windowsInputAttempted windowsInputInserted keyDownAttempts keyDownInsertions "
                            "keySendEvents keyReleaseFallbacks interlock".split())
             and set(g) == gate_fields
             and set(sample) == set("playerKey selectedTargetKey health maximumHealth combat sampledAtUtc".split()),
             "mixed-withheld-receipt")
    reason = "interlock-position-changed-before-admission" if drift else "interlock-idle-changed-before-admission"
    _fields(r, status="blocked", reason=reason, inputSent=False,
            windowsInputAttempted=False, windowsInputInserted=False, keyDownAttempts=0,
            keyDownInsertions=0, keySendEvents=[], keyReleaseFallbacks=[])
    _fields(g, status="halted", reason="position-changed" if drift else "player-idle-changed", stopRequested=False,
            lastInputTick=input_tick, expectedPlayerKey=str(unit_key), expectedMaximumHealth=max_health)
    _fields(sample, playerKey=str(unit_key), selectedTargetKey="0", maximumHealth=max_health)
    at, checked = _ticks(sample["sampledAtUtc"]), _ticks(g["checkedAtUtc"])
    _require(epoch < at <= checked <= now and now-at <= 250*_MS, "stale-idle-change")
    if drift:
        _fields(sample, combat=False, health=max_health)
        _position(g["positionCheck"], expected_position, str(unit_key), epoch, at, checked, veto=True)
    else:
        hp = _int(sample["health"], 1, max_health)
        _require(type(sample["combat"]) is bool and (sample["combat"] or hp < max_health), "no-idle-change")
    return input_tick


def validate_position_veto(receipt, *, target, unit_key, max_health, owner, stop_file, input_tick,
                           key, hold_ms, now, expected_position):
    """A verified no-key refusal on drift. This supplies no evidence of an attack."""
    try:
        return _veto(receipt, target, unit_key, max_health, owner, stop_file, input_tick, key, hold_ms,
                     now, _xyz(expected_position))
    except (AttributeError, KeyError, IndexError, TypeError, OverflowError, OSError) as exc:
        raise ValueError("motion-interlock-invalid-position-veto") from exc


def validate_withheld(receipt, *, target, unit_key, max_health, owner, stop_file, input_tick,
                      key, hold_ms, now):
    """A fresh idle veto before any movement attempt. Never a release or strike permit.

    The owner must stop motion, verify last input again and demand independent
    directed attack evidence. No missing, out-of-order or generic veto qualifies.
    """
    try:
        return _veto(receipt, target, unit_key, max_health, owner, stop_file, input_tick, key, hold_ms, now)
    except (AttributeError, KeyError, IndexError, TypeError, OverflowError, OSError) as exc:
        raise ValueError("motion-interlock-invalid-withheld-receipt") from exc


def validate_release(receipt, *, target, unit_key, max_health, owner, stop_file, input_tick,
                     key, hold_ms, now, hazard=False, expected_position=None):
    """Return the next expected Windows tick, unchanged on a proven no-down STOP.

    Feed only the just-completed command with its original pins. Compare the
    returned tick to live last input before doing anything else. A movement
    interruption is terminal for travel even if the release is acknowledged.
    Supply the controller's exact XYZ tuple to require fresh native admission.
    Without it, legacy receipts remain readable and any position evidence is checked internally.
    """
    try:
        r, g = receipt, receipt["interlock"]
        _require(type(hazard) is bool and "idleChange" not in g and "idle" not in g, "invalid-hazard")
        if expected_position is not None:
            _xyz(expected_position)
        now, epoch = _validate_pins(r, g, target, unit_key, max_health, owner, stop_file,
                                    input_tick, key, hold_ms, now)
        stopped = g["status"] == "halted"
        _require(not stopped or hazard, "unexpected-stop")
        _fields(g, status="halted" if stopped else "completed", stopRequested=stopped,
                reason=_STOP if stopped else None)
        if r["status"] == "blocked":
            at = _ticks(g["checkedAtUtc"])
            _require(stopped and "positionCheck" not in g and epoch < at <= now and now-at <= _TTL, "early-stop")
            _fields(g, expectedPlayerKey=str(unit_key), expectedMaximumHealth=max_health)
            return _no_down(r, g, input_tick, True)
        _fields(r, status="input-uncertain" if stopped else "input-inserted-game-response-unverified",
                releaseSucceeded=True, insertionUncertain=False, cancelled=False)
        _require("inputSent" not in r and "reason" not in r and "checkedAtUtc" not in g,
                 "mixed-admission")
        _fields(g, playerKey=str(unit_key), selectedTargetKey="0", combat=False,
                health=max_health, maximumHealth=max_health)
        sample = _ticks(g["sampledAtUtc"])
        _require(epoch < sample, "expired-owner")
        timing = _timing(r, sample, now, hold_ms)
        _feedback(r, key, str(unit_key), stopped)
        if expected_position is not None or "positionCheck" in g:
            boundary = (_ticks(r["keySendEvents"][0]["callStartedAtUtc"])
                        if r["windowsInputAttempted"] else timing[0])
            _position(g["positionCheck"], expected_position, str(unit_key), epoch, sample, boundary,
                      before=r["xyzFeedback"]["beforeXYZ"] if key == "w" else None)
        if r["xyzSettleApplied"]:
            _require(now-timing[1] >= 350*_MS, "unfinished-settle")
        if stopped and r["windowsInputAttempted"] is False:
            return _no_down(r, g, input_tick, False)
        completed = r["boundedActionCompleted"]
        if completed is True:
            _fields(r, targetLost=False, error=None)
        else:
            _require(stopped and completed is False and r["targetLost"] is True
                     and r["error"] in _INTERRUPTED_ERRORS, "uncertain-handoff")
        return _sent_pair(r, g, key, hold_ms, timing, now, input_tick, completed)
    except (AttributeError, KeyError, IndexError, TypeError, OverflowError, OSError) as exc:
        raise ValueError("motion-interlock-invalid-receipt") from exc
