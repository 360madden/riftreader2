"""Replay one native XYZ burst or two released-pulse endpoints around Telemetry scans."""
from __future__ import annotations

import argparse
from datetime import timedelta
import json
import math
from pathlib import Path
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import physical_route_preview as preview
from scripts import replay_physical_telemetry_zone as zone
from scripts import physical_move_key_calibration as calibration
from scripts.physical_motion_terrain import compare_points, compare as compare_native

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


def _path_comparison(native, lua):
    """Check geometry for a single translation without aligning unrelated clocks."""
    start, end = native[0], native[-1]
    length = error(start, end)[0]
    require(length >= MIN_CHANGE, "trace-motion-too-small")
    ux, uz = (end[0]-start[0])/length, (end[2]-start[2])/length

    def progression(points):
        peak = 0.
        reversal = 0.
        offsets = []
        for x, _, z in points:
            along = (x-start[0])*ux + (z-start[2])*uz
            offsets.append(along)
            peak = max(peak, along)
            reversal = max(reversal, peak-along)
        return offsets, reversal

    def distances(points, other):
        # Project onto the nearest XZ segment first. Do not select a segment
        # by Y, shift the clocks, or discard samples that miss the model.
        def project(p, a, b):
            dx, dz = b[0]-a[0], b[2]-a[2]
            norm = dx*dx + dz*dz
            t = ((p[0]-a[0])*dx + (p[2]-a[2])*dz)/norm if norm else 0.
            t = min(1., max(0., t))
            return error(p, tuple(u + t*(v-u) for u, v in zip(a, b)))

        gaps = [min((project(p, a, b) for a, b in zip(other, other[1:])),
                    key=lambda pair: pair[0]) for p in points]
        return [max(row[i] for row in gaps) for i in (0, 1)]

    _, reverse_native = progression(native)
    offsets, reverse_lua = progression(lua)
    interior = [i for i, value in enumerate(offsets) if 2*XZ < value < length-2*XZ]
    closest = [min(error(lua[i], q)[0] for q in native) for i in interior]
    to_native, to_lua = distances(lua, native), distances(native, lua)
    reversal = max(reverse_native, reverse_lua)
    return dict(luaToNativeChordXZandY=to_native, nativeToLuaChordXZandY=to_lua,
                maxReverseProgressXZ=reversal, luaInteriorIndices=interior,
                nearestNativeSampleXZ=closest,
                consistent=bool(interior) and reversal <= 2*XZ
                and all(x <= XZ and y <= Y for x, y in [to_native, to_lua]),
                scope="Sample-to-chord geometry in each direction. Chords are modeled. "
                      "Nearest raw samples can differ in time. No timing or continuous path proof.")


def replay(summary, native, pulse=None, *, after=None, floor=None, mesh_sha256=None, trace_xyz=False):
    summary, native = Path(summary), Path(native)
    require((floor is None) == (mesh_sha256 is None), "terrain-requires-floor-and-sha256")
    paired = after is not None
    require(type(trace_xyz) is bool and (not trace_xyz or (paired and floor is not None)),
            "trace-requires-paired-bursts-and-floor")
    require(not paired or pulse is not None, "paired-bursts-require-pulse")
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
    left_start, right_end = stamp(left["startedAtUtc"]), stamp(right["completedAtUtc"])
    sources = {"telemetry": summary_sha}
    if paired:
        # A measured pulse must acquire its own native lease. Never concatenate
        # the two endpoint files into an apparent trace of the intervening trip.
        tail, tail_sha = preview._read_native(Path(after))
        second, _ = zone.load(Path(after), tail_sha)
        require(tail["identity"] == identity and tail["unitKey"] == trace["unitKey"],
                "native-player-or-process-changed")
        require(end < left_start and right_end < stamp(tail["firstSampleUtc"]),
                "paired-bursts-must-bracket-both-scans")
        require(stamp(tail["lastSampleUtc"]) <= (start[0] + timedelta(seconds=30), start[1]),
                "paired-bursts-too-long")
        sources.update(nativeBefore=trace_sha, nativeAfter=tail_sha)
        before = [xyz(r) for r in samples]
        later = [xyz(r) for r in second["observations"]]
        count = len(before) + len(later)
    else:
        require(start < left_start and end > right_end
                and end <= (start[0] + timedelta(seconds=15), start[1]),
                "native-burst-must-span-both-scans")
        sources["native"] = trace_sha
        before = [xyz(r) for r in samples if stamp(r["completedAtUtc"]) < left_start]
        later = [xyz(r) for r in samples if stamp(r["startedAtUtc"]) > right_end]
        count = len(samples)
    require(len(before) >= 2 and len(later) >= 2, "insufficient-native-endpoints")
    l1, l2 = lua_points(summary, report, verified)
    require(len(l1) >= 2 and len(l2) >= 2, "insufficient-advancing-lua-endpoints")
    a, b = before[-1], later[0]
    c, d = l1[-1][1], l2[-1][1]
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
    stable = (all(close(p, a) for p in before) and all(close(p, b) for p in later)
              and close(l1[-2][1], c) and close(l2[-2][1], d))
    changed = min(error(a, b)[0], error(c, d)[0]) >= MIN_CHANGE
    agreement = close(a, c) and close(b, d)
    matched = stable and changed and agreement
    extra = {}
    intermediate = None if paired else sum(
        not close(xyz(r), a) and not close(xyz(r), b) for r in samples)
    if floor is not None:
        # The last pass-1 point anchors the change. Keep every newer retained
        # publisher sequence from pass 2, including repeated XYZ and outliers.
        frames = l1[-1:] + l2
        terrain = compare_points(floor, mesh_sha256, [p for _, p in frames])
        for sample, (sequence, _) in zip(terrain["samples"], frames):
            sample["sequence"] = sequence
        terrain["scope"] = "Observed Lua frames and modeled chords only. Missing sequences are not observations."
        matched = matched and terrain["comparisonPassed"]
        extra["luaTerrain"] = terrain
        if trace_xyz:
            measured = compare_native(floor, mesh_sha256, pulse=pulse, trace_xyz=True)
            require(measured["sources"][0]["sha256"] == sources["pulse"], "pulse-changed")
            path_check = _path_comparison([xyz(s["observedXYZ"]) for s in measured["samples"]],
                                          [p for _, p in frames])
            path_check["luaInteriorSequences"] = [frames[i][0] for i in path_check["luaInteriorIndices"]]
            extra.update(pulseTerrain=measured, pathComparison=path_check)
            intermediate = measured["xyzTrace"]["heldIntermediateCount"]
            count += measured["sampleCount"]
            matched = matched and measured["comparisonPassed"] and path_check["consistent"]
    return dict(schema="rr2.motion-feedback/1", status="matching-motion-candidates" if matched
                else "inconclusive", sourceSha256=sources, host=verified["hostName"],
                processId=verified["processId"], player=verified["playerUnitId"],
                zone=verified["zoneIdCandidate"], nativeCount=count,
                nativeLayout=("paired-endpoints-with-pulse-trace" if trace_xyz else
                              "paired-endpoints" if paired else "single-burst"),
                nativeEndpointCounts=[len(before), len(later)], newLuaFrames=len(l2),
                nativeXYZ=[a, b], luaXYZ=[c, d], luaSequences=[l1[-1][0], l2[-1][0]],
                nativeDistanceXZ=error(a, b)[0], luaDistanceXZ=error(c, d)[0],
                endpointErrorsXZandY=[error(a, c), error(b, d)], stableEndpoints=stable,
                changed=changed, agreement=agreement,
                nativeIntermediateCount=intermediate,
                luaIntermediateCount=sum(not close(p, c) and not close(p, d) for _, p in l2),
                STOP=True, executionEligible=False, navigationQualified=False, **extra,
                scope="Separate endpoint bursts plus a helper trace. No shared clock, action causation, "
                      "freshness guarantee or collision clearance." if trace_xyz else
                      ("Separate native bursts with an unobserved gap. " if paired else "") +
                      "Ordered endpoints only. No synchronized clocks, input causation, "
                      "intermediate path agreement, freshness guarantee or collision clearance.")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("summary", type=Path, help="physical Telemetry zone summary.json")
    parser.add_argument("native", type=Path, help="native position burst spanning both scans or before scan 1")
    parser.add_argument("--after", type=Path, help="separate native burst after scan 2, requires --pulse")
    parser.add_argument("--pulse", type=Path, help="released move-key XYZ receipt between scans")
    parser.add_argument("--floor", type=Path, help="also check ordered Lua samples against this single-level OBJ")
    parser.add_argument("--trace-xyz", action="store_true",
                        help="compare both movement traces spatially, requires --after, --pulse and floor")
    parser.add_argument("--mesh-sha256", help="required floor SHA256 with --floor")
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
