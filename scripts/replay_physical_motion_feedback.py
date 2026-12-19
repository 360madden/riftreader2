"""Replay a native XYZ burst spanning two independently verified Telemetry passes."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import physical_route_preview as preview
from scripts import replay_physical_telemetry_zone as zone
from scripts import physical_move_key_calibration as calibration

# Diagnostic comparisons only. These do not establish reader accuracy.
XZ = 0.010
Y = 0.020327
MIN_CHANGE = 0.10


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def xyz(row):
    point = tuple(row[k] for k in "xyz")
    require(all(type(v) in (int, float) and math.isfinite(v) and abs(v) <= 1e6
                for v in point), "invalid-position")
    return point


def error(a, b):
    return math.hypot(a[0] - b[0], a[2] - b[2]), abs(a[1] - b[1])


def close(a, b):
    horizontal, vertical = error(a, b)
    return horizontal <= XZ and vertical <= Y


def lua_points(summary, report, verified):
    """Select by increasing publisher sequence, never by distance to native."""
    groups = []
    for i, entry in enumerate(report["passes"], 1):
        points = {}
        for n, frame in enumerate(entry["frames"], 1):
            if "sha" not in frame:
                continue
            path = summary.parent / f"pass-{i:02d}" / f"frame-{n:02d}.wire"
            raw = path.read_bytes()
            require(zone.digest(raw) == frame["sha"].upper(), "changed-frame")
            doc = zone.exact_json(raw[len(zone.PREFIX):-len(zone.SUFFIX)])
            player = doc["player"]
            require(player["id"] == verified["playerUnitId"] and player["player"] is True
                    and player["zone"] == verified["zoneIdCandidate"]
                    and player["availability"] == "full", "lua-player-unavailable")
            points[doc["sequence"]] = xyz({a: player["coord" + a.upper()] for a in "xyz"})
        groups.append(points)
    first, second = groups
    boundary = max(first)
    return sorted(first.items()), sorted((k, v) for k, v in second.items() if k > boundary)


def replay(summary, native, pulse=None):
    summary, native = Path(summary), Path(native)
    verified = zone.replay(summary)
    report, summary_sha = zone.load(summary, verified["evidenceSummarySha256"])
    trace, trace_sha = preview._read_native(native)
    source, _ = zone.load(native, trace_sha)
    target = report["target"]
    identity = trace["identity"]
    require(identity["processId"] == verified["processId"]
            and str(identity["processStartUtcTicks"]) == verified["processStartUtcTicks"]
            and identity["executableSha256"].upper() == verified["executableSha256"]
            and identity["executablePath"].casefold() == target["executablePath"].casefold()
            and f'u{int(trace["unitKey"]):016X}' == verified["playerUnitId"],
            "native-player-or-process-changed")
    left, right = report["passes"]
    stamp = zone._stamp
    samples = source["observations"]
    start, end = stamp(trace["firstSampleUtc"]), stamp(trace["lastSampleUtc"])
    require(start < stamp(left["startedAtUtc"]) and end > stamp(right["completedAtUtc"])
            and (end[0] - start[0]).total_seconds() <= 15, "native-burst-must-span-both-scans")
    before = [xyz(r) for r in samples if stamp(r["completedAtUtc"]) < stamp(left["startedAtUtc"])]
    after = [xyz(r) for r in samples if stamp(r["startedAtUtc"]) > stamp(right["completedAtUtc"])]
    require(len(before) >= 2 and len(after) >= 2, "insufficient-native-endpoints")
    l1, l2 = lua_points(summary, report, verified)
    require(len(l1) >= 2 and len(l2) >= 2, "insufficient-advancing-lua-endpoints")
    a, b = before[-1], after[0]
    c, d = l1[-1][1], l2[-1][1]
    sources = {"native": trace_sha, "telemetry": summary_sha}
    if pulse is not None:
        check = calibration.from_helper_receipt(Path(pulse))
        receipt, sources["pulse"] = zone.load(pulse, check["sourceReceiptSha256"])
        require(check["machine"].casefold() == verified["hostName"].casefold()
                and check["processId"] == verified["processId"]
                and check["processStartUtcTicks"] == verified["processStartUtcTicks"]
                and check["gameBuildSha256"] == verified["executableSha256"]
                and check["unitKey"] == trace["unitKey"], "pulse-owner-changed")
        fb = receipt["xyzFeedback"]
        require(receipt.get("inputCallTiming") and receipt.get("keySendEvents")
                and stamp(left["completedAtUtc"]) < stamp(fb["beforeXYZ"]["startedAtUtc"])
                and stamp(fb["afterXYZ"]["completedAtUtc"]) < stamp(right["startedAtUtc"]),
                "pulse-outside-telemetry-gap")
        require(close(xyz(fb["beforeXYZ"]), a) and close(xyz(fb["afterXYZ"]), b),
                "pulse-endpoints-disagree")
    stable = (all(close(p, a) for p in before) and all(close(p, b) for p in after)
              and close(l1[-2][1], c) and close(l2[-2][1], d))
    changed = min(error(a, b)[0], error(c, d)[0]) >= MIN_CHANGE
    agreement = close(a, c) and close(b, d)
    matched = stable and changed and agreement
    return dict(schema="rr2.motion-feedback/1", status="matching-motion-candidates" if matched
                else "inconclusive", sourceSha256=sources, host=verified["hostName"],
                processId=verified["processId"], player=verified["playerUnitId"],
                zone=verified["zoneIdCandidate"], nativeCount=len(samples),
                nativeEndpointCounts=[len(before), len(after)], newLuaFrames=len(l2),
                nativeXYZ=[a, b], luaXYZ=[c, d], luaSequences=[l1[-1][0], l2[-1][0]],
                nativeDistanceXZ=error(a, b)[0], luaDistanceXZ=error(c, d)[0],
                endpointErrorsXZandY=[error(a, c), error(b, d)], stableEndpoints=stable,
                changed=changed, agreement=agreement,
                nativeIntermediateCount=sum(not close(xyz(r), a) and not close(xyz(r), b)
                                            for r in samples),
                luaIntermediateCount=sum(not close(p, c) and not close(p, d) for _, p in l2),
                STOP=True, executionEligible=False, navigationQualified=False,
                scope="Ordered endpoints only. No synchronized clocks, input causation, "
                      "intermediate path agreement, freshness guarantee or collision clearance.")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("summary", type=Path, help="physical Telemetry zone summary.json")
    parser.add_argument("native", type=Path, help="native position burst spanning both passes")
    parser.add_argument("--pulse", type=Path, help="optional released move-key XYZ receipt in the gap")
    try:
        result = replay(**vars(parser.parse_args(argv)))
        print(json.dumps(result, allow_nan=False))
        return 0 if result["status"] == "matching-motion-candidates" else 1
    except (ValueError, TypeError, KeyError, OSError, AttributeError, OverflowError,
            RecursionError, IndexError) as exc:
        print(json.dumps({"status": "blocked", "reason": str(exc)[:200]}))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
