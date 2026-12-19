"""Compare retained RR2 movement observations to one pinned, single-level floor.

Read-only replay. Exit 0 requires XZ separation beyond two modeled error radii,
a height match over each sample disk and continuous support under the straight
chords. --trace-xyz also requires a distinct intermediate held sample.
Exit 1 is a diagnostic result and 2 indicates invalid evidence.
"""
from __future__ import annotations

import argparse
from itertools import combinations
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.compare_physical_player_context_pair import load
from scripts.physical_manual_motion_probe import replay
from scripts.physical_move_key_calibration import from_helper_receipt
from scripts.physical_position_terrain import OFFSET, RADIUS, compare_sample
from scripts.physical_rift import _utc_tick_order_key as tick
from scripts.physical_route_preview import _read_native
from scripts.summarize_native_vitals_burst import BUILD_1182
from scripts.verify_navigation_sweep import read_mesh
from scripts.waypoint_surface_profile import profile


def _trace_rows(doc, verified):
    """Cross-check the helper's monotonic/UTC phase labels against serialized UTC."""
    trace = doc.get("xyzTrace")
    if (not isinstance(trace, dict) or trace.get("schema") != "rr2.move-key-xyz-trace/1"
            or trace.get("status") != "candidate" or trace.get("gameResponseVerified") is not False
            or "reason" not in trace or trace["reason"] is not None
            or not isinstance(trace.get("samples"), list) or not 1 <= len(trace["samples"]) <= 30):
        raise ValueError("missing or unavailable XYZ trace")
    settle = doc.get("xyzSettleMilliseconds")
    if (verified["gameBuildSha256"] != BUILD_1182 or not 20 <= doc["holdMilliseconds"] <= 300
            or doc.get("focusAttempt") is not None or doc.get("xyzSettleApplied") is not True
            or type(settle) is not int or not 1 <= settle <= 2000
            or verified["holdMeasurementSource"] != "sendinput-keydown-keyup-bounded-midpoint"):
        raise ValueError("invalid XYZ trace measurement or timing")
    down, up = doc["keySendEvents"]
    timing, fb = doc["inputCallTiming"], doc["xyzFeedback"]
    held_start, held_end = tick(down["callCompletedAtUtc"]), tick(up["callStartedAtUtc"])
    released = tick(up["callCompletedAtUtc"])
    if not (tick(fb["beforeXYZ"]["completedAtUtc"]) <= tick(timing["startedAtUtc"])
            <= tick(down["callStartedAtUtc"]) <= held_start < held_end <= released
            <= tick(timing["completedAtUtc"]) <= tick(fb["afterXYZ"]["startedAtUtc"])):
        raise ValueError("invalid XYZ trace event order")
    for row in trace["samples"]:
        if (not isinstance(row, dict) or row.get("unitKey") != verified["unitKey"]
                or row.get("phase") not in ("held", "settling", "other")
                or any(type(row.get(k)) not in (int, float) or not -1e7 <= row[k] <= 1e7
                       for k in "xyz")):
            raise ValueError("invalid XYZ trace sample or player")
        start, end = tick(row["startedAtUtc"]), tick(row["completedAtUtc"])
        # A straddling or otherwise ambiguous read stays "other" even when
        # its UTC interval alone would appear eligible for a narrower phase.
        if ((row["phase"] == "held" and not held_start < start < end < held_end)
                or (row["phase"] == "settling" and not released < start < end)):
            raise ValueError("inconsistent XYZ trace phase")
    return trace["samples"]


def _observations(native, pair, pulse, trace_xyz):
    if type(trace_xyz) is not bool or (trace_xyz and pulse is None):
        raise ValueError("--trace-xyz requires --pulse")
    if sum(value is not None for value in (native, pair, pulse)) != 1:
        raise ValueError("choose one capture type")
    if pulse is not None:
        verified = from_helper_receipt(pulse)
        doc, digest = load(pulse, verified["sourceReceiptSha256"])
        identity = {key: doc[key] for key in
                    ("machine", "processId", "processStartUtcTicks", "executableSha256")}
        samples = [doc["xyzFeedback"][side] for side in ("beforeXYZ", "afterXYZ")]
        if trace_xyz:
            samples[1:1] = _trace_rows(doc, verified)
        return (identity, verified["unitKey"], [dict(path=str(pulse), sha256=digest,
                kind="move-key", key=verified["key"])], samples)

    sources, samples = [], []
    if pair is not None:
        verified = replay(pair)
        native = [Path(pair).parent / source["path"] for source in verified["sourceReports"]]
    if not 1 <= len(native) <= 16:
        raise ValueError("expected one to sixteen native reports")
    for i, path in enumerate(native):
        captured, digest = _read_native(path)
        if pair is not None and digest != verified["sourceReports"][i]["sha256"]:
            raise ValueError("pair source changed")
        if i == 0:
            identity, unit = captured["identity"], captured["unitKey"]
        elif captured["identity"] != identity or captured["unitKey"] != unit:
            raise ValueError("process, build or player changed between captures")
        # Reopen only against the validated bytes to retain per-sample UTC windows.
        doc, _ = load(path, digest)
        sources.append(dict(path=str(path), sha256=digest, kind="position",
                            sampleCount=captured["sampleCount"]))
        samples.extend(doc["observations"])
    return identity, unit, sources, samples


def _nearby(mesh, points):
    # Retain every face intersecting the bounding box of all chords and disks.
    # Round outward and map indices back to the supplied OBJ for diagnostics.
    xs, _, zs = zip(*points)
    r = float(RADIUS)
    left, right = math.nextafter(min(xs)-r, -math.inf), math.nextafter(max(xs)+r, math.inf)
    near, far = math.nextafter(min(zs)-r, -math.inf), math.nextafter(max(zs)+r, math.inf)
    selected = []
    for i, face in enumerate(mesh):
        if any(not -1e7 <= v <= 1e7 for p in face for v in p):
            raise ValueError("expected bounded floor coordinates")
        x, _, z = zip(*face)
        if min(x) <= right and max(x) >= left and min(z) <= far and max(z) >= near:
            selected.append(i)
    if not selected:
        raise ValueError("unsupported floor at observations")
    if len(selected)*len(points) > 2_000_000:
        raise ValueError("split large floor comparisons into smaller traces")
    return [mesh[i] for i in selected], selected


def _summarize_trace(samples, rows):
    """Require projected progress between the endpoint disks, not just elapsed time."""
    start, end = rows[0], rows[-1]
    dx, dz = end["x"]-start["x"], end["z"]-start["z"]
    distance = math.hypot(dx, dz)
    counts = dict(held=0, settling=0, other=0)
    intermediate = 0
    for row, sample in zip(rows[1:-1], samples[1:-1]):
        phase = row["phase"]
        counts[phase] += 1
        progress = ((row["x"]-start["x"])*dx + (row["z"]-start["z"])*dz) / distance
        margin = 2*float(RADIUS)
        distinct = phase == "held" and margin < progress < distance-margin
        intermediate += int(distinct)
        sample.update(phase=phase, projectedProgressXZ=progress, heldIntermediate=distinct)
    return dict(phaseCounts=counts, heldIntermediateCount=intermediate,
                scope="Helper phase labels checked against UTC. No exact game response timing or continuous trace.")


def compare(floor, mesh_sha256, *, native=None, pair=None, pulse=None, trace_xyz=False):
    identity, unit, sources, rows = _observations(native, pair, pulse, trace_xyz)
    if not 2 <= len(rows) <= 128:
        raise ValueError("expected 2..128 position observations")
    previous = None
    for row in rows:
        start, end = tick(row["startedAtUtc"]), tick(row["completedAtUtc"])
        if start >= end or (previous is not None and start <= previous):
            raise ValueError("samples overlap or reorder")
        previous = end
    points = [[row[k] for k in "xyz"] for row in rows]
    result = compare_points(floor, mesh_sha256, points)
    for sample, row in zip(result["samples"], rows):
        sample.update(startedAtUtc=row["startedAtUtc"], completedAtUtc=row["completedAtUtc"])
    if trace_xyz:
        summary = _summarize_trace(result["samples"], rows)
        result["xyzTrace"] = summary
        result["comparisonPassed"] = result["comparisonPassed"] and summary["heldIntermediateCount"] > 0
    return dict(result, schema="rr2.motion-terrain/1", status="candidate-only",
                identity=identity, unitKey=unit, sources=sources,
                scope="Sampled cached XYZ and modeled chords only. No measured path between reads, "
                      "world match, freshness, game response or collision proof.",
                STOP=True, navigationQualified=False, executionEligible=False,
                inputSent=False, focusChanged=False, worldCollisionVerified=False)


def compare_points(floor, mesh_sha256, points):
    """Compare ordered sample centers and disks without inferring source timing."""
    if not 2 <= len(points) <= 128:
        raise ValueError("expected 2..128 sample positions")
    mesh, digest = read_mesh(floor, mesh_sha256)
    local, indices = _nearby(mesh, points)
    samples = []
    for point in points:
        check = compare_sample(dict(zip("xyz", point)), local, allow_shared=True)
        check["face"] = indices[check["face"]]
        if "sharedEdgeFaces" in check:
            check["sharedEdgeFaces"] = [indices[i] for i in check["sharedEdgeFaces"]]
        samples.append(check)

    # Check for unsupported gaps or steps even when both endpoints agree.
    # Chords are hypotheses only. Do not interpolate the measured heights.
    try:
        chords = profile(points, local, offset=OFFSET, slope_adjusted=True)
        support = dict(continuous=True, sections=len(chords["sections"]),
                       maxSlopeDegrees=chords["maxSlopeDegrees"])
    except ValueError as exc:
        support = dict(continuous=False, reason=str(exc))

    planar = [(x, z) for x, _, z in points]
    span = max(math.dist(a, b) for a, b in combinations(planar, 2))
    changed = span > 2*float(RADIUS)
    matches = all(s["diskWithinReference"] is True for s in samples)
    bounds = [s["worstAbsoluteResidualY"] for s in samples]
    return dict(meshSha256=digest,
                samples=samples, sampleCount=len(samples), maxSeparationXZ=span,
                netDisplacementXZ=math.dist(planar[0], planar[-1]),
                exceedsTwoErrorRadii=changed, allDisksWithinReference=matches,
                maxAbsoluteResidualY=max(abs(s["residualY"]) for s in samples),
                maxDiskResidualY=None if None in bounds else max(bounds),
                chordSupport=support, comparisonPassed=changed and matches and support["continuous"])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("floor", type=Path, help="triangular OBJ for one explicit floor layer")
    parser.add_argument("--mesh-sha256", required=True)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--native", type=Path, action="append",
                        help="sample-current-position report, repeat in time order")
    source.add_argument("--pair", type=Path, help="manual-motion.json beside original source files")
    source.add_argument("--pulse", type=Path, help="move-key receipt with measured XYZ endpoints")
    parser.add_argument("--trace-xyz", action="store_true",
                        help="require and replay all XYZ trace samples inside the --pulse receipt")
    args = parser.parse_args(argv)
    try:
        result = compare(**vars(args))
        print(json.dumps(result, allow_nan=False, indent=2))
    except (OSError, ValueError, KeyError, TypeError, AttributeError, OverflowError, RecursionError) as exc:
        print(f"Invalid motion terrain comparison: {exc}", file=sys.stderr)
        return 2
    return 0 if result["comparisonPassed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
