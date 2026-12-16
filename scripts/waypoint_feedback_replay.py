"""Historical, input-free replay of one retained continuous route leg.

Requires hash-pinned route, checkpoint, externally pinned go run receipt and its single-record
native input receipt. A matching initial guide may precede the assessed window.
The status describes the held interval. nativeOutcome describes the whole receipt.
historicalStall is for review in native XYZ only. It is never a map exclusion.
No source here establishes current identity or freshness.
"""
from __future__ import annotations

import argparse
from datetime import datetime
import hashlib
import json
import math
from pathlib import Path, PurePosixPath, PureWindowsPath
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.waypoint_feedback_window import assess_leg_feedback
from scripts.waypoint_progress import RouteProgress


# Per file, with headroom for the run history surrounding a 64-sample leg.
MAX_SOURCE_BYTES = 8 * 1024 * 1024


def _number(value):
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError("nonfinite-or-nonnumeric-value")
    return value


_TICKS_PER_SECOND = 10_000_000


def _stamp(value):
    """Compare absolute instants to the native receipt's 100 ns precision."""
    match = isinstance(value, str) and re.fullmatch(
        r"([0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2})"
        r"(?:\.([0-9]{1,7}))?(Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])", value)
    if not match:
        raise ValueError("invalid-historical-timestamp")
    # datetime drops the seventh fractional digit. Parse only whole seconds,
    # normalize the offset and add the fractional ticks as an integer.
    dt = datetime.fromisoformat(match[1] + match[3].replace("Z", "+00:00"))
    seconds = dt.toordinal() * 86400 + dt.hour * 3600 + dt.minute * 60 + dt.second
    return ((seconds - int(dt.utcoffset().total_seconds())) * _TICKS_PER_SECOND
            + int((match[2] or "").ljust(7, "0")))


def _near_endpoint(position, point, radius=.30):
    # Match the producer's separate horizontal and vertical tolerances.
    return (math.hypot(position["x"] - point["x"], position["z"] - point["z"]) <= radius + 1e-9
            and abs(position["y"] - point["y"]) <= .50 + 1e-9)


def _check_stop_reason(source):
    for key in ("reason", "originalReason", "qualification"):
        reason = source.get(key)
        if reason is not None and (not isinstance(reason, str) or
                                   re.search(r"\bstop(?:ped)?\b", reason, re.IGNORECASE)):
            raise ValueError("STOP-or-unqualified-outcome")


def _check_outcome(run, native):
    # A failed stationary check can turn an operator STOP into a generic halt
    # while preserving its cause only in originalReason or stopVerification.
    failure = run.get("failure")
    if run.get("status") == "halted":
        if not isinstance(failure, dict) or failure.get("status") != "halted":
            raise ValueError("retained-halt-required")
        if (failure.get("inputReleaseFault", False) is not False or
                failure.get("inputReceiptPath", run.get("inputReceiptPath")) != run.get("inputReceiptPath")):
            raise ValueError("inconsistent-halt-receipt")
    elif run.get("status") != "completed" or failure is not None:
        raise ValueError("STOP-or-unqualified-outcome")
    # move_to records recovery only after rejecting the native receipt.
    # Even successful key release cannot restore trust in that move. The
    # producer also copies the failure into the retained event history.
    events = run.get("events", [])
    if not isinstance(events, list) or any(not isinstance(e, dict) for e in events):
        raise ValueError("invalid-retained-event-history")
    if (run.get("inputRecovery") is not None
            or (failure or {}).get("inputRecovery") is not None
            or any(e.get("inputRecovery") is not None for e in events)):
        raise ValueError("untrusted-move-input-recovery")
    for event in events:
        status = event.get("status")
        if status in ("stopping", "stopped") or event.get("inputReleaseFault", False) is not False:
            raise ValueError("inconsistent-retained-event")
        # Only terminal events report the final release or mirror the failure.
        # In-flight progress can legitimately describe held keys.
        if status in ("halted", "arrived"):
            _check_stop_reason(event)
            if event.get("releaseSucceeded", True) is not True or event.get("desktopInputsDown", []) != []:
                raise ValueError("inconsistent-retained-event")
    if run.get("inputReceiptPresent", True) is not True:
        raise ValueError("native-receipt-not-present")
    verification = run.get("stopVerification")
    if verification is not None and not isinstance(verification, dict):
        raise ValueError("invalid-stop-verification")
    for source in (failure or {}, verification or {}, native):
        _check_stop_reason(source)


def _check_first_guide(passes, first, poses, selected_start):
    """Allow just the already reached guide at the beginning of this leg."""
    if passes == []:
        return False
    if (first["kind"] != "pass" or not isinstance(passes, list) or len(passes) != 1
            or not isinstance(passes[0], dict)):
        raise ValueError("ambiguous-guide-passage")
    guide = passes[0]
    observed = _stamp(guide.get("observedAtUtc"))
    position = _xyz(guide.get("position"))
    if (type(guide.get("index")) is not int or guide["index"] != 0 or guide.get("name") != first["name"]
            or observed > selected_start or (observed, position) not in poses
            or not _near_endpoint(position, first, radius=.50)):
        raise ValueError("initial-guide-does-not-match-path")
    return True


def _xyz(value):
    if not isinstance(value, dict):
        raise ValueError("measured-XYZ-required")
    return {axis: _number(value.get(axis)) for axis in "xyz"}


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate-JSON-key")
        result[key] = value
    return result


def _sha256(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9a-fA-F]{64}", value):
        raise ValueError("explicit-SHA256-required")
    return value.lower()


def _positive_ticks(value):
    if type(value) is int and value > 0:
        return value
    if isinstance(value, str) and re.fullmatch(r"[0-9]+", value) and int(value) > 0:
        return int(value)
    raise ValueError("positive-process-start-ticks-required")


def _process_identity(document, machine_key, build_key):
    if not isinstance(document, dict):
        raise ValueError("retained-identity-object-required")
    machine = document.get(machine_key)
    pid = document.get("processId")
    if not isinstance(machine, str) or not machine.strip():
        raise ValueError("retained-machine-required")
    if type(pid) is not int or pid <= 0:
        raise ValueError("positive-integer-process-id-required")
    return (machine.casefold(), _sha256(document.get(build_key)), pid,
            _positive_ticks(document.get("processStartUtcTicks")))


def read_pinned(path, expected_sha256):
    """Read exactly one JSON document (including one-record JSONL)."""
    expected_sha256 = _sha256(expected_sha256)
    with Path(path).open("rb") as stream:
        raw = stream.read(MAX_SOURCE_BYTES + 1)
    if len(raw) > MAX_SOURCE_BYTES:
        raise ValueError("source-size-limit-exceeded")
    digest = hashlib.sha256(raw).hexdigest()
    if digest != expected_sha256:
        raise ValueError("source-hash-mismatch")

    def finite_float(token):
        return _number(float(token))

    try:
        value = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=_unique,
                           parse_float=finite_float, parse_constant=finite_float)
    except RecursionError as exc:
        raise ValueError("source-nesting-too-deep") from exc
    if not isinstance(value, dict):
        raise ValueError("source-object-required")
    return value


def _reconcile_terminal(result, poses, release, goal, outcome, verification):
    """Later observations can withdraw a suggestion, never confirm an arrival."""
    up_start, up_end = release
    tick, last = poses[-1]
    phase = "held" if tick <= up_start else "release-call" if tick < up_end else "after-release"
    # verify_stopped_pose records up to two later reads. Its acquired values
    # use a different clock and cannot extend the native UTC hold window.
    samples = verification.get("samples", [])
    if not isinstance(samples, list) or len(samples) > 2 or any(not isinstance(s, dict) for s in samples):
        raise ValueError("invalid-stop-verification-samples")
    later = [_xyz(s.get("position")) for s in samples]
    terminal = later[-1] if later else last
    result["terminalObservation"] = {"phase": "post-halt-check" if later else phase,
                                     "position": terminal, "nearGoal": _near_endpoint(terminal, goal)}
    result["replanSuppressedReason"] = result["historicalStall"] = None
    if not result["replanSuggested"]:
        return

    # Keep the last held sample as the anchor. FollowRouteCommand can halt
    # with no post-release samples, or coast after the last held observation.
    # Apply its stationary-pair limits to the whole suffix so a return to
    # the anchor cannot hide a sampled excursion. This is a veto only.
    anchor = max(i for i, (t, _) in enumerate(poses) if t <= up_start)
    suffix = [p for _, p in poses[anchor:]] + later
    if outcome == "arrived":
        reason = "native-arrival"
    elif any(_near_endpoint(p, goal) for p in [last, *later]):
        reason = "terminal-near-goal"
    elif verification.get("status") == "movement-detected":
        reason = "movement-after-hold"
    elif any(math.hypot(a["x"]-b["x"], a["z"]-b["z"]) > .05 + 1e-9
             or abs(a["y"]-b["y"]) > .10 + 1e-9
             for i, a in enumerate(suffix) for b in suffix[i+1:]):
        reason = "movement-after-hold"
    else:
        if result["status"] == "stalled-candidate":
            result["historicalStall"] = {"reviewOnly": True, "coordinateFrame": "rr2-native-xyz",
                                         "position": suffix[0], "goal": goal}
        return
    result.update(replanSuggested=False, replanSuppressedReason=reason)


def assess_retained_leg(route, checkpoint, run, native, *, route_sha256):
    """Pure diagnosis of a single final leg; never changes the supplied cursor."""
    if not all(isinstance(doc, dict) for doc in (route, checkpoint, run, native)):
        raise ValueError("retained-source-objects-required")
    binding = run.get("calibrationBinding")
    if not isinstance(binding, dict):
        raise ValueError("retained-runtime-binding-required")
    runtime = binding.get("runtimeIdentity")
    if not isinstance(runtime, dict):
        raise ValueError("retained-runtime-identity-required")
    runtime_identity = _process_identity(runtime, "machine", "gameBuildSha256")
    cursor = RouteProgress._from_payload(checkpoint, route, runtime)
    if (len(cursor.points) != 2 or cursor.next_index != 1 or cursor.start is None
            or any(p["y"] is None for p in cursor.route_view)):
        raise ValueError("one-unfinished-two-point-XYZ-leg-required")
    if run.get("operation") != "go":
        raise ValueError("externally-pinned-go-receipt-required")
    if (_sha256(run.get("externalRouteSha256")) != _sha256(route_sha256)
            or run.get("movementEngine") != "continuous"
            or run.get("inputReleaseFault") is not False
            or not isinstance(run.get("requestId"), str) or not run["requestId"]):
        raise ValueError("retained-route-operation-binding-required")
    _check_outcome(run, native)
    if (native.get("kind") != "native-continuous-move"
            or type(native.get("version")) is not int or native["version"] != 1
            or native.get("status") not in ("arrived", "halted")
            or (native["status"] == "halted") != (run["status"] == "halted")
            or native.get("releaseSucceeded") is not True
            or native.get("desktopInputsDown") != []
            or native.get("inputSent") is not True
            or native.get("survivalInterrupt") is not False
            or native.get("survivalMode") != "disabled"
            or native.get("controlPauseVersion") is not None
            or native.get("pathTruncated") is not False
            or native.get("controlPauseReceipts") not in (None, [])
            or str(native.get("reason", "")).startswith("survival-")):
        raise ValueError("released-single-leg-outcome-required")
    target = native.get("target")
    if not isinstance(target, dict):
        raise ValueError("native-target-required")
    if runtime_identity != _process_identity(target, "machineName", "executableSha256"):
        raise ValueError("retained-target-or-process-epoch-mismatch")
    if (not isinstance(runtime.get("unitKey"), str) or not runtime["unitKey"]
            or not isinstance(native.get("playerKey"), str)
            or runtime["unitKey"] != native["playerKey"]):
        raise ValueError("retained-player-mismatch")
    view = cursor.route_view
    goal = _xyz(native.get("goal"))
    if goal != {a: view[1][a] for a in "xyz"}:
        raise ValueError("native-goal-does-not-match-unfinished-leg")
    events = native.get("keySendEvents")
    if not isinstance(events, list) or len(events) != 2:
        raise ValueError("one-continuous-W-hold-required")
    windows = []
    for event, phase in zip(events, ("key-down", "key-up")):
        if (not isinstance(event, dict) or not isinstance(event.get("key"), str)
                or event["key"].upper() != "W"
                or event.get("phase") != phase or event.get("inserted") is not True):
            raise ValueError("successful-W-only-events-required")
        start, end = _stamp(event.get("callStartedAtUtc")), _stamp(event.get("callCompletedAtUtc"))
        if end < start:
            raise ValueError("invalid-input-call-window")
        windows.append((start, end))
    if windows[0][1] >= windows[1][0]:
        raise ValueError("overlapping-input-call-windows")
    path = native.get("path")
    if (not isinstance(path, list) or not 3 <= len(path) <= 64
            or type(native.get("readCount")) is not int or native["readCount"] != len(path)):
        raise ValueError("complete-bounded-path-required")
    poses = [(_stamp(p.get("observedAtUtc")), _xyz(p)) for p in path if isinstance(p, dict)]
    if len(poses) != len(path) or any(a[0] >= b[0] for a, b in zip(poses, poses[1:])):
        raise ValueError("increasing-historical-path-required")
    for point in path:
        _number(point.get("bearing"))
    # Validate all historical geometry, even observations outside the hold.
    if any(abs(pos["y"] - view[0]["y"]) > 1.0 for _, pos in poses):
        raise ValueError("path-height-context-mismatch")
    # This first slice supports constant-height legs only.
    if view[0]["y"] != view[1]["y"]:
        raise ValueError("constant-height-leg-required")
    if _xyz(native.get("position")) != poses[-1][1]:
        raise ValueError("final-path-position-mismatch")
    if native["status"] == "arrived" and not _near_endpoint(poses[-1][1], goal):
        raise ValueError("arrival-outside-goal")
    if not _near_endpoint(poses[0][1], view[0]):
        raise ValueError("path-does-not-start-at-unfinished-leg")
    selected = [(t, p) for t, p in poses if windows[0][1] <= t <= windows[1][0]]
    if len(selected) < 3:
        raise ValueError("insufficient-W-only-observations")
    origin = selected[0][0]
    initial_guide = _check_first_guide(native.get("passedWaypoints"), view[0], poses, origin)
    samples = [{"routeHash": cursor.route_hash, "legIndex": cursor.next_index,
                "elapsedSeconds": (t-origin) / _TICKS_PER_SECOND, "position": p} for t, p in selected]
    result = assess_leg_feedback(cursor, samples, translation_expected=True)
    tail = result["stationaryTailCandidate"]
    if tail is not None:
        # Subtract integral ticks before converting the reported interval to
        # seconds. Otherwise 2.3 - 0.8 displays a qualifying 1.5 s as shorter.
        start_tick = selected[-tail["sampleCount"]][0]
        tail["durationSeconds"] = (selected[-1][0] - start_tick) / _TICKS_PER_SECOND
    _reconcile_terminal(result, poses, windows[1], goal, native["status"], run.get("stopVerification") or {})
    return dict(result, initialGuideVerified=initial_guide, nativeOutcome=native["status"],
                schema="rr2.retained-leg-feedback/1", candidateOnly=True,
                automaticRetry=False, requiresExplicitNewRun=True,
                timingBasis="historical-aware-UTC-differences",
                currentIdentityVerified=False, currentFreshnessVerified=False,
                qualification="Historical geometry diagnosis; UTC differences are not monotonic timing proof. "
                              "No current admission, collision proof, route promotion or action authority.")


def _native_reference_mode(retained, supplied, recorded_path):
    """Check the original reference without opening it on a different host.

    A relocated file needs an explicit, exact acknowledgement of the original
    absolute path. Its bytes must still pass the separately supplied hash;
    relocation does not establish a new capture identity or freshness.
    """
    if not isinstance(retained, str) or not retained.strip() or "\0" in retained:
        raise ValueError("native-receipt-reference-mismatch")
    if recorded_path is not None:
        # Pure paths deliberately avoid filesystem/network access to the old
        # Windows or POSIX location (which may no longer exist).
        if (recorded_path != retained
                or not (PureWindowsPath(retained).is_absolute()
                        or PurePosixPath(retained).is_absolute())):
            raise ValueError("native-receipt-relocation-reference-mismatch")
        return "explicit-relocation"
    if Path(retained).resolve() != Path(supplied).resolve():
        raise ValueError("native-receipt-reference-mismatch")
    return "original-path"


def replay(*, route, route_sha256, checkpoint, checkpoint_sha256,
           run_receipt, run_receipt_sha256, native_receipt, native_receipt_sha256,
           recorded_native_receipt_path=None):
    refs = {"route": (route, route_sha256), "checkpoint": (checkpoint, checkpoint_sha256),
            "runReceipt": (run_receipt, run_receipt_sha256),
            "nativeReceipt": (native_receipt, native_receipt_sha256)}
    docs = {key: read_pinned(*ref) for key, ref in refs.items()}
    retained = docs["runReceipt"].get("inputReceiptPath")
    reference_mode = _native_reference_mode(
        retained, native_receipt, recorded_native_receipt_path)
    result = assess_retained_leg(docs["route"], docs["checkpoint"], docs["runReceipt"],
                                 docs["nativeReceipt"], route_sha256=route_sha256)
    result["sources"] = {key: {"path": str(Path(path).resolve()), "sha256": sha.lower()}
                         for key, (path, sha) in refs.items()}
    result["nativeReceiptReference"] = {"recordedPath": retained, "mode": reference_mode}
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("route", "checkpoint", "run-receipt", "native-receipt"):
        parser.add_argument("--" + name, required=True, type=Path)
        parser.add_argument("--" + name + "-sha256", required=True)
    parser.add_argument("--recorded-native-receipt-path",
                        help="Exact original absolute inputReceiptPath for an explicitly relocated file")
    args = parser.parse_args(argv)
    try:
        result = replay(**vars(args))
    except (OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError) as exc:
        print(json.dumps({"status": "refused", "reason": str(exc), "inputSent": False,
                          "candidateOnly": True, "automaticRetry": False,
                          "requiresExplicitNewRun": True}, allow_nan=False))
        return 2
    print(json.dumps(result, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
