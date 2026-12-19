"""Read window and local player readiness together without requesting focus or input.

Exit 0 indicates a foreground client, released inputs and three matching cached
positions. Exit 1 reports blockers and 2 rejects invalid or changed evidence.
This diagnostic does not grant movement authority or prove a login state.
"""
import argparse
import ctypes
from ctypes import wintypes
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import physical_rift as physical
from scripts.collect_physical_player_state import source_matches_target
from scripts.physical_route_preview import _read_native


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


def inspect(expected_host, physical_pid, output=None, native_reader=None):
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
    return dict(schema="rr2.motion-readiness/1", status="blocked" if blockers else "stationary-candidate",
                target=target, windowBefore=before, windowAfter=after, player=player, blockers=blockers,
                inputSent=False, focusRequested=False, executionEligible=False, navigationQualified=False)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expected-host", required=True)
    parser.add_argument("--physical-pid", type=int, required=True)
    parser.add_argument("--output", type=Path, help="fresh raw position file, relative to the RR2 root")
    parser.add_argument("--native-reader", type=Path, help="published local reader executable")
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
