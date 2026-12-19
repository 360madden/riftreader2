"""Replay released build 1182 W traces on one pinned floor, in time order.

Repeat --pulse PATH for each translation, omitting turns. Exit 0 means the
diagnostic ran, even for large residuals. It grants no navigation authority.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from statistics import fmean
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.compare_physical_player_context_pair import load
from scripts.physical_motion_terrain import compare
from scripts.physical_position_terrain import OFFSET, RADIUS, REFERENCE
from scripts.physical_pulse_response import _milliseconds
from scripts.physical_rift import _utc_tick_order_key as tick


def _xyz(row):
    return tuple(row["observedXYZ"][axis] for axis in "xyz")


def _stats(values):
    values = list(values)
    if not values:
        return None
    return dict(count=len(values), mean=fmean(values), minimum=min(values), maximum=max(values))


def _bias(samples):
    # A stationary cached frame may appear many times. Preserve all read
    # windows in the evidence but give each exact XYZ one vote per phase.
    unique = {_xyz(r): r for r in samples}
    return dict(distinctXYZ=len(unique), reads=len(samples),
                residualY=_stats(r["residualY"] for r in unique.values()),
                offsetOnlyResidualY=_stats(r["offsetOnlyResidualY"] for r in unique.values()),
                slopeLiftY=_stats(r["slopeLiftY"] for r in unique.values()))


def _summarize(report):
    source, = report["sources"]
    if source["key"] != "w":
        raise ValueError("choose only released W pulses")
    if not report["exceedsTwoErrorRadii"] or report["netDisplacementXZ"] <= 2*float(RADIUS):
        raise ValueError("pulse endpoint separation too small for grade")
    doc, _ = load(Path(source["path"]), source["sha256"])
    up = doc["keySendEvents"][1]["callCompletedAtUtc"]
    rows = report["samples"]
    start, end = rows[0], rows[-1]
    distance = report["netDisplacementXZ"]
    start.update(phase="before", projectedProgressXZ=0.)
    end.update(phase="after", projectedProgressXZ=distance)
    for row in rows:
        row.update(offsetOnlyResidualY=row["observedAboveFloor"] - OFFSET,
                   slopeLiftY=row["predictedY"] - row["floorY"] - OFFSET,
                   msFromUpCompletion=[_milliseconds(row[k], up) for k in ("startedAtUtc", "completedAtUtc")])
    held = [r for r in rows if r["phase"] == "held"]
    settling = [r for r in rows if r["phase"] == "settling"]
    if not held or not settling:
        raise ValueError("expected held and settling observations")

    first = settling[0]
    first_xz = _xyz(first)[::2]
    later = settling[1:]
    # Exclude returns to the first frame from the changed-frame average.
    # The endpoint is always reported separately, even when already sampled.
    changes = [r for r in later if _xyz(r) != _xyz(first)]
    after_first = later + [end]
    grade = (end["floorY"] - start["floorY"])/distance
    direction = "uphill" if grade > 0 else "downhill" if grade < 0 else "level"
    return dict(source=source, requestedHoldMs=doc["holdMilliseconds"],
                startedAtUtc=start["startedAtUtc"], completedAtUtc=end["completedAtUtc"],
                direction=direction, grade=grade, distanceXZ=distance,
                measuredDeltaY=end["observedXYZ"]["y"] - start["observedXYZ"]["y"],
                predictedDeltaY=end["predictedY"] - start["predictedY"],
                beforeResidualY=start["residualY"], afterResidualY=end["residualY"],
                heldIntermediate=_bias([r for r in held if r["heldIntermediate"]]),
                firstSettlingResidualY=first["residualY"],
                firstSettlingMinusAfterResidualY=first["residualY"] - end["residualY"],
                laterSettlingMinusAfterResidualY=_stats(r["residualY"] - end["residualY"]
                                                        for r in {_xyz(r): r for r in later}.values()),
                laterSettlingChanged=_bias(changes),
                lastHeldToFirstSettlingAlong=first["projectedProgressXZ"] - held[-1]["projectedProgressXZ"],
                firstSettlingToEndpointAlong=distance - first["projectedProgressXZ"],
                maxXZChangeAfterFirstSettling=max(math.dist(first_xz, _xyz(r)[::2]) for r in after_first),
                firstSettlingBeyondEndpointAlong=max(0., first["projectedProgressXZ"] - distance),
                laterSettlingBeyondEndpointAlong=max((max(0., r["projectedProgressXZ"] - distance)
                                                      for r in later), default=None),
                phaseReads=report["xyzTrace"]["phaseCounts"], chordSupport=report["chordSupport"],
                maxDiskResidualY=report["maxDiskResidualY"], maxAbsoluteResidualY=report["maxAbsoluteResidualY"],
                allDisksWithinReference=report["allDisksWithinReference"], samples=rows)


def _group(pulses):
    return dict(pulseCount=len(pulses), grade=_stats(p["grade"] for p in pulses),
                heldIntermediatePulseMeanY=_stats(p["heldIntermediate"]["residualY"]["mean"] for p in pulses
                                                   if p["heldIntermediate"]["distinctXYZ"]),
                firstSettlingResidualY=_stats(p["firstSettlingResidualY"] for p in pulses),
                laterSettlingChangedPulseMeanY=_stats(p["laterSettlingChanged"]["residualY"]["mean"] for p in pulses
                                                       if p["laterSettlingChanged"]["distinctXYZ"]),
                afterResidualY=_stats(p["afterResidualY"] for p in pulses),
                maxXZChangeAfterFirstSettling=_stats(p["maxXZChangeAfterFirstSettling"] for p in pulses),
                firstSettlingBeyondEndpointAlong=_stats(p["firstSettlingBeyondEndpointAlong"] for p in pulses),
                laterSettlingBeyondEndpointAlong=_stats(p["laterSettlingBeyondEndpointAlong"] for p in pulses
                                                       if p["laterSettlingBeyondEndpointAlong"] is not None))


def review(floor, mesh_sha256, pulse):
    if not pulse:
        raise ValueError("expected at least one W trace")
    pulses = []
    for path in pulse:
        # Reopen the original receipt (including release, timing, phase,
        # player and build checks) and recompute every center and disk.
        report = compare(floor, mesh_sha256, pulse=path, trace_xyz=True)
        row = _summarize(report)
        if not pulses:
            identity, unit = report["identity"], report["unitKey"]
        elif (identity, unit) != (report["identity"], report["unitKey"]):
            raise ValueError("process, player or build changed")
        elif tick(row["startedAtUtc"]) <= tick(pulses[-1]["completedAtUtc"]):
            raise ValueError("pulses overlap or reorder")
        pulses.append(row)
    groups = {d: _group([p for p in pulses if p["direction"] == d])
              for d in sorted({p["direction"] for p in pulses})}
    return dict(schema="rr2.waypoint-grade-response/1", status="candidate-only",
                floor=str(floor), meshSha256=report["meshSha256"], identity=identity, unitKey=unit,
                footOffset=OFFSET, horizontalRadius=float(RADIUS), historicalReference=REFERENCE,
                byDirection=groups, pulses=pulses,
                scope="Endpoint terrain grade. Residual = measured Y minus floor, foot offset and slope lift. "
                      "Held means use distinct XYZ strictly between endpoint disks. Changed settling means "
                      "exclude the first XYZ and endpoint report. Equal weight per contributing pulse. "
                      "Along uses the measured XZ chord. Change across release has unknown timing. "
                      "Cached reads cannot establish freshness, continuous motion, contact or bridge clearance.",
                STOP=True, inputSent=False, focusChanged=False, gameResponseVerified=False,
                executionEligible=False, navigationQualified=False, worldCollisionVerified=False)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("floor", type=Path)
    parser.add_argument("--mesh-sha256", required=True)
    parser.add_argument("--pulse", type=Path, required=True, action="append")
    args = parser.parse_args(argv)
    try:
        print(json.dumps(review(**vars(args)), allow_nan=False, indent=2))
    except (OSError, ValueError, KeyError, TypeError, AttributeError, OverflowError, RecursionError) as exc:
        print(f"Invalid grade replay: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
