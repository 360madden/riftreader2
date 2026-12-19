"""Read window and local player readiness together without requesting focus or input.

Exit 0 indicates a foreground client, released inputs and three matching cached
positions. Exit 1 reports blockers and 2 rejects invalid or changed evidence.
With --survival-session-file, missing combat or death flags are explicit
blockers even if HP is full and the addon clock is advancing. The survival
summary reports the last accepted sample. Blockers span the entire check.
On failure, survival.failure identifies the stage and a public reason code.
The attempted sample is one-based. A blocked sample is never retried here.
This diagnostic does not grant movement authority or prove a login state.
"""
import argparse
from contextlib import ExitStack
import ctypes
from ctypes import wintypes
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import physical_rift as physical
from scripts.collect_physical_player_state import source_matches_target
from scripts.physical_combat_watch import CombatWatch, recent_baseline_attack, sparse_observation
from scripts.physical_route_preview import _read_native
from scripts.physical_survival_stream import _Source
from scripts.physical_survival_wire import SurvivalWire, MAX_SECONDS


# Never pass through exception text, even if it begins with a known prefix.
_FAILURES = {
    "survival-sequence-gap", "survival-read-window", "survival-clock-gap",
    "survival-wire-frame-not-advanced", "survival-wire-sequence-gap-or-regression",
    "survival-wire-source-clock-gap-or-regression", "survival-wire-relative-clock-drift",
    "survival-wire-host-clock-regressed", "survival-wire-host-gap",
    "survival-wire-scan-timeout", "survival-wire-acquisition-window",
    "survival-wire-matching-frame-unavailable", "survival-wire-player-or-frame-unavailable",
    "survival-wire-missing-or-ambiguous-scope", "survival-wire-scope-budget-exceeded",
    "survival-wire-incomplete-packed-survey", "survival-wire-incomplete-compact-survey",
    "survival-wire-ring-source-unavailable", "survival-wire-ring-ambiguous", "survival-wire-ring-layout",
    "survival-wire-ring-frame", "survival-wire-ring-sequence", "survival-wire-ring-changed",
    "survival-wire-ring-unstable", "survival-wire-ring-discovery", "survival-wire-ring-private-span",
    "survival-wire-lost-discovery-frame", "survival-wire-invalid-discovered-scope",
    "survival-wire-marker-budget-exceeded", "survival-wire-short-read",
    "survival-wire-marker-changed", "survival-wire-wire-changed",
    "survival-wire-previous-generation-changed", "survival-wire-conflicting-generation",
    "survival-wire-mixed-epoch", "survival-wire-epoch-changed", "survival-wire-target-changed",
    "combat-watch-target-changed", "combat-watch-stale-poll", "combat-watch-wire-mismatch",
    "combat-watch-receipt-mismatch", "combat-watch-generation-discontinuity",
    "combat-watch-regressed-counter", "combat-watch-event-clock-changed",
    "combat-watch-unlatched-player-death", "combat-watch-stale-event",
}


def _failure(exc, stage, sample=None):
    code = exc.args[0] if isinstance(exc, ValueError) and len(exc.args) == 1 else None
    if type(code) is not str or code not in _FAILURES:
        code = "source-io-failure" if isinstance(exc, OSError) else "unclassified-source-failure"
    return dict(stage=stage, attemptedSample=sample, code=code)


def _minimized(target):
    # The native inspection rejects hidden and minimized windows identically.
    # Only attribute IsIconic to the pinned process, even on that denial.
    user = ctypes.WinDLL("user32")
    owner = wintypes.DWORD()
    hwnd = wintypes.HWND(target["hwnd"])
    iconic = user.IsIconic(hwnd)
    if (not user.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
            or owner.value != target["processId"]):
        raise ValueError("movement-window-owner-changed")
    return bool(iconic)


def _window(target, reader):
    if target["hwnd"] == 0:
        return dict(state="no-window", inputsHeld=None)
    try:
        check = physical.inspect_movement_target(target, native_reader=reader)
    except ValueError as exc:
        if str(exc) != "movement-visible-client-required":
            raise
        state = "minimized" if _minimized(target) else "visible-client-required"
        return dict(state=state, inputsHeld=None)
    foreground = check["target"]["isForeground"]
    if type(foreground) is not bool:
        raise ValueError("invalid-foreground-state")
    return dict(state="foreground" if foreground else "background",
                inputsHeld=bool(check["desktopInputsDown"]))


def _position(selection, output, reader):
    target = selection["target"]
    tick = physical._utc_tick_order_key
    started = tick(datetime.now(timezone.utc).isoformat())
    receipt = physical.read_native(selection, "position", output, samples=3,
                                   interval_ms=150, native_reader=reader)
    ended = tick(datetime.now(timezone.utc).isoformat())
    if receipt.get("target") != target:
        raise ValueError("position-target-changed")
    if receipt.get("status") == "blocked":
        reason = receipt.get("reason", "position-read-failed")
        if reason == "native-reader-failed" and receipt.get("exitCode") == 2:
            try:
                error = physical._strict_native_json(receipt.get("detail", ""))
            except (ValueError, TypeError):
                error = None
            if error == {"error": "Player unit key missing."}:
                return dict(state="player-unit-missing", possibleCauses=["logged-out", "loading"])
        return dict(state="position-unavailable", reason=reason)
    if receipt.get("status") != "complete" or receipt.get("nativeRead") != "position":
        raise ValueError("invalid-position-receipt")
    path = Path(receipt["nativeOutput"])
    if output is not None and path != ROOT / output:
        raise ValueError("position-output-mismatch")
    report, digest = _read_native(path)
    if (digest != receipt["nativeSourceSha256"].upper() or report["sampleCount"] != 3
            or not source_matches_target(report["identity"], target)
            or not started <= tick(report["firstSampleUtc"]) < tick(report["lastSampleUtc"]) <= ended):
        raise ValueError("position-source-or-time-mismatch")
    points = report["positions"]
    stationary = all(p == points[0] for p in points)
    return dict(state="stationary-candidate" if stationary else "position-changing",
                unitKey=report["unitKey"], lastXYZ=vars(points[-1]), sampleCount=len(points),
                completedAtUtc=report["lastSampleUtc"], path=str(path), sha256=digest)


def _sample_survival(source, watch, player, key, maximum, summary, blockers):
    # Match the controller's fresh pose and native/Lua distance bounds. All
    # evidence is diagnostic. A recent baseline is never a new attack.
    tick = physical._utc_tick_order_key
    pose = tick(player["completedAtUtc"])
    xyz = [player["lastXYZ"][k] for k in "xyz"]
    previous = None
    for _ in range(3):
        report = watch.poll(source)
        frame = source.receipt["snapshot"]
        p, counts = frame["player"], report["counters"]
        at = source.receipt["acquisition"]
        if (tick(at["hostReadStartedUtc"]) < pose
                or (tick(at["hostReadCompletedUtc"])[0]-pose[0]).total_seconds() > 2):
            blockers.add("survival-stale-native-pose")
        if report["skippedFrames"]:
            raise ValueError("survival-sequence-gap")
        if not 0 < at["elapsedMilliseconds"] <= MAX_SECONDS*1000:
            raise ValueError("survival-read-window")
        if previous is not None and report["frameTime"]-previous > MAX_SECONDS:
            raise ValueError("survival-clock-gap")
        previous = report["frameTime"]
        if not sparse_observation(frame, report):
            blockers.add("survival-unqualified")
        if counts.get("failureSequence"):
            blockers.add("survival-source-failure")
        for flag in ("combat", "dead"):
            if report[flag] is None:
                blockers.add("survival-unknown-"+flag)
            elif report[flag]:
                blockers.add("survival-"+flag)
        if counts["deathSequence"] or counts["deadSequence"]:
            blockers.add("survival-death-history")
        if recent_baseline_attack(report):
            blockers.add("survival-recent-baseline-attack")
        blockers.update("survival-"+event for event in report["newEvents"])
        if report["health"] != maximum or report["healthMax"] != maximum:
            blockers.add("survival-health")
        if frame.get("targetId") is not None or frame["target"]:
            blockers.add("survival-target")
        point = [p.get("coord"+axis) for axis in "XYZ"]
        if (p.get("id", "").upper() != key.upper() or p.get("player") is not True
                or not all(type(v) in (int, float) and math.isfinite(v) for v in point)
                or math.dist(point, xyz) > .02):
            blockers.add("survival-player-or-position")
        summary.update(samples=summary["samples"]+1, health=report["health"], healthMax=report["healthMax"],
                       combat=report["combat"], dead=report["dead"], attackSequence=counts["attackSequence"],
                       failureSequence=counts.get("failureSequence"), sparseSequence=counts.get("sparseSequence"))
    summary["state"] = "advancing"


def _combined(selection, output, reader, path, unit_key, maximum, *, packed=False, ring=False):
    summary = dict(state="unavailable", samples=0)
    blockers = set()
    errors = (ValueError, OSError, RuntimeError, KeyError, TypeError, AttributeError, OverflowError, RecursionError)
    stack = ExitStack()
    try:
        try:
            # Discover the scope before starting the native pose age budget.
            key = f"u{unit_key:016X}"
            with physical.observe_physical._local_absolute_path(
                    ROOT / path, "invalid-session-path").open("rb") as stream:
                raw = stream.read(129)
            if len(raw) > 128:
                raise ValueError("invalid-session-file")
            session = raw.decode("ascii").strip()
            target = selection["target"]
            watch = CombatWatch(target, session, key)
            coverage = {"ring": True} if ring else {"packed": True} if packed else {"compact": True}
            source = _Source(stack.enter_context(SurvivalWire(target, session, key, local_1182=True, **coverage)))
        except errors as exc:
            # No paths, addresses, identifiers or wire data from exceptions.
            summary["failure"] = _failure(exc, "open")
            blockers.add("survival-unavailable")
        player = _position(selection, output, reader)
        if player["state"] != "stationary-candidate" or player.get("unitKey") != str(unit_key):
            blockers.add("survival-no-matching-stationary-player")
        elif not blockers:
            try:
                _sample_survival(source, watch, player, key, maximum, summary, blockers)
            except errors as exc:
                summary["failure"] = _failure(exc, "sample", summary["samples"]+1)
                blockers.add("survival-unavailable-or-stale")
    finally:
        try:
            stack.close()
        except errors as exc:
            summary.setdefault("failure", _failure(exc, "owner-recheck"))
            summary["state"] = "unavailable"
            blockers.add("survival-owner-recheck-failed")
    return player, summary, sorted(blockers)


def inspect(expected_host, physical_pid, output=None, native_reader=None, *,
            survival_session_file=None, unit_key=None, max_health=None, packed_coverage=False, ring=False):
    combined = survival_session_file is not None
    if type(ring) is not bool or (ring and not combined):
        raise ValueError("publisher-ring-requires-survival")
    if ring and packed_coverage:
        raise ValueError("mixed-survival-coverage")
    if type(packed_coverage) is not bool or (packed_coverage and not combined):
        raise ValueError("packed-coverage-requires-survival")
    if combined:
        if not (type(unit_key) is int and 0 < unit_key < 2**64
                and type(max_health) is int and 0 < max_health < 2**31):
            raise ValueError("survival-pins-required")
    elif unit_key is not None or max_health is not None:
        raise ValueError("survival-session-file-required")
    if not physical.is_local_host(expected_host):
        raise ValueError("wrong-host")
    if type(physical_pid) is not int or not 1 <= physical_pid <= 2**31-1:
        raise ValueError("explicit-pid-required")
    if output is not None:
        output = physical.observe_physical._local_absolute_path(ROOT / output, "invalid-position-path")
        if output.exists() or not output.parent.is_dir():
            raise ValueError("fresh-position-output-required")
    selection = physical.select_physical(expected_host, physical_pid)
    if selection.get("status") != "ready":
        raise ValueError(selection.get("reason", "target-unavailable"))
    target = selection["target"]
    if target["processId"] != physical_pid or not physical.is_local_host(target["hostName"]):
        raise ValueError("target-mismatch")
    reader = physical._native_reader_path(native_reader)
    before = _window(target, reader)
    if combined:
        player, survival, issues = _combined(selection, output, reader, survival_session_file, unit_key,
                                              max_health, packed=packed_coverage, **({"ring": True} if ring else {}))
    else:
        player = _position(selection, output, reader)
    current = physical.select_physical(expected_host, physical_pid)
    if current.get("status") != "ready" or current.get("target") != target:
        raise ValueError("target-changed")
    after = _window(target, reader)
    blockers = []
    for window in (before, after):
        if window["state"] != "foreground" and window["state"] not in blockers:
            blockers.append(window["state"])
        if window["inputsHeld"] and "inputs-held" not in blockers:
            blockers.append("inputs-held")
    if player["state"] != "stationary-candidate":
        blockers.append(player["state"])
    if combined:
        blockers.extend(issues)
    return dict(schema="rr2.motion-readiness/1", status="blocked" if blockers else "stationary-candidate",
                target=target, windowBefore=before, windowAfter=after, player=player, blockers=blockers,
                **({"survival": survival} if combined else {}),
                inputSent=False, focusRequested=False, executionEligible=False, navigationQualified=False)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expected-host", required=True)
    parser.add_argument("--physical-pid", type=int, required=True)
    parser.add_argument("--output", type=Path, help="fresh raw position file, relative to the RR2 root")
    parser.add_argument("--native-reader", type=Path, help="published local reader executable")
    parser.add_argument("--survival-session-file", type=Path, help="Also check three advancing build 1182 frames")
    coverage = parser.add_mutually_exclusive_group()
    coverage.add_argument("--packed-coverage", action="store_true", help="Use fixed 1 MiB survival bands")
    coverage.add_argument("--publisher-ring", dest="ring", action="store_true", default=argparse.SUPPRESS,
                          help="Require the RR2Casting publisher ring")
    parser.add_argument("--unit-key", type=int, help="Expected decimal player key for the survival check")
    parser.add_argument("--max-health", type=int, help="Expected maximum HP for the survival check")
    try:
        result = inspect(**vars(parser.parse_args(argv)))
        print(json.dumps(result, allow_nan=False))
        return 1 if result["blockers"] else 0
    except (ValueError, OSError, KeyError, TypeError, AttributeError, OverflowError, RecursionError) as exc:
        print(json.dumps(dict(status="blocked", reason=str(exc), inputSent=False,
                              focusRequested=False, executionEligible=False)))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
