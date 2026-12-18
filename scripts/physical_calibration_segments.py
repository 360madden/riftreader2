"""Replay measured W/S/Q/E endpoints and A/D turns from a saved calibration folder.

Requires the eight extra translation-facing bursts retained beside the bundle.
This is an offline comparison of sampled endpoints, not a route recording.
"""

import argparse
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.compare_physical_player_context_pair import load
from scripts.physical_move_basis import BUNDLE_REPORT, KEYS, calibration_bundle
from scripts.physical_rift import _utc_tick_order_key
from scripts.physical_turn_calibration_receipts import settled_facing
from scripts.prepare_physical_move_calibration import FACING, SUMMARY
from scripts.waypoint_heading import heading_error


def _check(ok, reason):
    if not ok:
        raise ValueError("calibration-segments-" + reason)


def _translation(folder, key, basis, before, after):
    pulse, digest = load(folder / f"{key}.json", basis["sourceReceiptsSha256"][key])
    xyz = pulse["xyzFeedback"]
    first, last = xyz["beforeXYZ"], xyz["afterXYZ"]
    _check(before["end"] <= _utc_tick_order_key(first["startedAtUtc"])
           and _utc_tick_order_key(last["completedAtUtc"]) <= after["start"],
           "xyz-not-bracketed")
    # Serialized native XYZ is rounded relative to the facing burst's binary32.
    for pose, sample in ((before, first), (after, last)):
        _check(math.dist(pose["position"], [sample[axis] for axis in "xyz"]) <= .001,
               "xyz-endpoint-mismatch")
    _check(abs(heading_error(after["bearing"], before["bearing"])) <= .5, "heading-changed")
    dx, _, dz = (b - a for a, b in zip(before["position"], after["position"]))
    expected = before["bearing"] + {"w": 0, "s": 180, "q": 90, "e": -90}[key]
    error = heading_error(math.degrees(math.atan2(dx, dz)), expected)
    _check(math.hypot(dx, dz) > 0 and abs(error) <= 10, "direction-mismatch")
    return digest, basis["samples"][key]["observedHoldMilliseconds"], {"directionErrorDegrees": error}


def analyze(directory):
    """Return directed observations from a single ordered W/S/Q/E/A/D calibration."""
    folder = Path(directory)
    verified = calibration_bundle(folder, verify=True)
    basis, digest = load(folder / BUNDLE_REPORT, verified["basisSha256"])
    summary, _ = load(folder / SUMMARY, basis["preflightSummarySha256"])
    baseline = settled_facing(folder / FACING)
    _check(baseline["sha256"] == summary["baseline"]["sha256"], "baseline-changed")
    unit, entity, system = baseline["owner"]
    _check(unit == verified["identity"]["unitKey"], "baseline-owner-mismatch")
    identity = dict(verified["identity"], playerEntityDecimal=entity, playerSystemDecimal=system)
    previous = baseline
    segments, turns = {}, {}
    for key in (*KEYS, "a", "d"):
        before, after = (settled_facing(folder / f"{key}-{part}.json") for part in ("before", "after"))
        for pose in (before, after):
            _check(pose["owner"] == baseline["owner"] and pose["identity"] == baseline["identity"],
                   "owner-or-process-changed")
        # Two consecutive turns may share an identical settled facing burst.
        _check(previous["end"] <= before["start"] or previous["sha256"] == before["sha256"],
               "out-of-order")
        _check(math.dist(previous["position"], before["position"]) <= .08
               and abs(heading_error(previous["bearing"], before["bearing"])) <= .5,
               "discontinuous-endpoints")
        _check(0 <= (after["start"][0] - before["end"][0]).total_seconds() <= 10,
               "invalid-trial-window")
        if key in KEYS:
            pulse, hold, details = _translation(folder, key, basis, before, after)
        else:
            rate = basis["turnCalibrationCandidate"]["rates"][key]
            _check(rate["beforePoseSha256"] == before["sha256"] and rate["afterPoseSha256"] == after["sha256"],
                   "turn-source-changed")
            pulse, hold = rate["pulseSha256"], rate["observedHoldMidpointMsCandidate"]
            details = {"turnDegrees": heading_error(after["bearing"], before["bearing"])}
        start, end = before["position"], after["position"]
        target = segments if key in KEYS else turns
        target[key] = {
            "startXYZ": list(start), "endXYZ": list(end),
            "beforeBearingDegrees": before["bearing"], "afterBearingDegrees": after["bearing"],
            "observedHoldMilliseconds": hold, "distanceXZ": math.hypot(end[0] - start[0], end[2] - start[2]),
            "beforeCompletedAtUtc": before["completedAtUtc"], "afterCompletedAtUtc": after["completedAtUtc"],
            "previousEndpointGapXYZ": math.dist(previous["position"], start),
            "sourceHashes": {"before": before["sha256"], "pulse": pulse, "after": after["sha256"]},
            **details,
        }
        previous = after
    return {
        "schema": "rr2-physical-calibration-segments/1", "status": "observed-endpoint-candidates",
        "identity": identity, "basisSha256": digest, "segments": segments, "turns": turns,
        "inputSent": False, "movementEligible": False, "navigationEligible": False,
        "worldInstanceMatched": False, "clearanceVerified": False, "gameResponseVerified": False,
        "qualification": "Only sampled endpoints agree. Intervening paths and obstacle clearance are unknown.",
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        report = analyze(args.bundle)
        rendered = json.dumps(report, sort_keys=True, indent=2, allow_nan=False)
        with args.out.open("x", encoding="utf-8") as stream:
            stream.write(rendered + "\n")
    except (OSError, ValueError, TypeError, KeyError, OverflowError) as exc:
        print(json.dumps({"status": "blocked", "reason": str(exc), "inputSent": False}))
        return 2
    print(json.dumps({"status": report["status"], "output": str(args.out), "inputSent": False}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
