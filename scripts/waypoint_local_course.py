"""Search a stopped, two-heading out-and-back model via an archived position.

A bearing is a direction preference, not a hostile observation. Each short
rectangle has its own padded clearance and terrain checks in both directions.
No generated point is an instruction to move.
"""
import argparse
from collections import Counter
from dataclasses import astuple
import json
import math
from pathlib import Path
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import waypoint_local_corridor as corridor
from scripts.movement_controller import Position, DEFAULT_MAX_CROSS_TRACK
from scripts.physical_motion_terrain import _nearby
from scripts.physical_position_terrain import REFERENCE, compare_sample
from scripts.verify_navigation_sweep import read_mesh
from scripts.waypoint_heading import heading_error
from scripts.waypoint_surface_profile import profile
from scripts.waypoint_terrain_feedback import TerrainFeedback

LATERAL, PADDING, ARRIVAL, LEG = 1., 1.75, .30, 4.
RADIAL = corridor.RADIAL
LIMITS = dict(STOP=True, inputSent=False, simulationOnly=True, worldCollisionVerified=False,
              executionEligible=False, navigationQualified=False, hostileClearanceVerified=False)


def _heading(dx, dz):
    return math.degrees(math.atan2(dx, dz))


def _end(origin, bearing, distance):
    return corridor._corners(origin, bearing, [distance, distance], 0)[0]


def _grades(a, b, faces):
    """Calculate grade from the terrain, without the controller's foot lift."""
    raw = profile([a, b], faces, offset=0, slope_adjusted=False)
    if raw["maxJump"] != 0:
        raise ValueError("discontinuous terrain")
    witness = []
    for left, right in zip(raw["pointsXYZ"], raw["pointsXYZ"][1:]):
        horizontal = math.dist(left[::2], right[::2])
        if horizontal <= 0:
            raise ValueError("unresolved vertical interval")
        witness.append(dict(startXYZ=left, endXYZ=right, grade=(right[1]-left[1])/horizontal))
    if not witness:
        raise ValueError("empty grade profile")
    return witness


def _leg(floor, references, start, end_xz, pin):
    distance = math.dist(start[::2], end_xz)
    bearing = _heading(end_xz[0]-start[0], end_xz[1]-start[2])

    def verify(origin, angle):
        guard = TerrainFeedback(floor, references, Position(*origin), angle, distance,
                                lateral=LATERAL, padding=PADDING)
        if guard.model["meshSha256"] != pin:
            raise ValueError("terrain changed during search")
        return guard

    outbound = verify(start, bearing)
    end = list(astuple(outbound.goal(distance)))
    reverse = verify(end, heading_error(bearing+180, 0))
    if math.dist(end[::2], end_xz) > 1e-8:
        raise ValueError("incorrect leg endpoint")
    # Recheck both supplied and generated heights in each envelope. Also
    # require the independently sampled reverse floor to retrace the forward.
    for guard in (outbound, reverse):
        guard.check(Position(*start))
        guard.check(Position(*end))
    intervals = math.ceil(2*distance)
    worst = 0.
    for i in range(intervals+1):
        at = distance*(i/intervals)
        p, q = outbound.goal(at), reverse.goal(distance-at)
        if math.dist(astuple(p), astuple(q)) > 1e-7:
            raise ValueError("reciprocal terrain disagreement")
        worst = max(worst, outbound.check(p)["heightBound"], reverse.check(q)["heightBound"])
    grades = _grades(start, end, outbound.faces)
    models = [outbound.model, reverse.model]
    return dict(startXYZ=start, endXYZ=end, distanceXZ=distance, bearing=bearing,
                returnBearing=reverse.model["bearing"], gradeIntervals=grades,
                stationsPerDirection=intervals+1, maximumStationDiskResidual=worst,
                minimumObstacleXZ=min(m["minimumObstacleXZ"] for m in models),
                floorLowerBound=min(m["modeledFloorLowerBound"] for m in models),
                maxDiskVariation=max(m["maxDiskHeightChange"] for m in models),
                envelopes=[dict(bearing=m["bearing"], corners=m["envelopeXZ"],
                                terrainFaces=m["terrainFaces"], obstacleXZ=m["obstacleXZ"],
                                sweepGap=m["centerlineSweepLowerBound"]) for m in models])


def _route(floor, references, start, end_xz, pin):
    distance = math.dist(start[::2], end_xz)
    count = math.ceil(distance/LEG)
    rows = []
    for i in range(1, count+1):
        point = [x+(y-x)*i/count for x, y in zip(start[::2], end_xz)]
        row = _leg(floor, references, rows[-1]["endXYZ"] if rows else start, point, pin)
        rows.append(row)
    return rows


def _screen(mesh, start, bearing, distance):
    """Fast rejection only. TerrainFeedback still verifies each selected leg."""
    count = math.ceil(distance/LEG)
    length = distance/count
    for i in range(count):
        x, z = _end(start, bearing, i*length)
        corners = corridor._corners([x, 0, z], bearing, [-PADDING, length+PADDING], LATERAL)
        xs, zs = zip(*corners)
        pad = .56+corridor.GUARD
        low = [min(xs)-pad, 0, min(zs)-pad]
        high = [max(xs)+pad, 0, max(zs)+pad]
        faces, _ = _nearby(mesh, [low, high])
        slope = corridor._grid(faces, low, high)
        if RADIAL*slope + .50*(math.hypot(1, slope)-1) + corridor.GUARD > REFERENCE:
            raise ValueError("grid variation exceeds reference")


def _choices(references, via, heading, bearing, approach, min_bend, max_bend, rejected):
    # The complete extension rectangle has to fit the transferred static
    # bounds before considering its shorter, overlapping terrain sections.
    choices = []
    for offset in range(-45, 46, 5):
        angle = heading_error(bearing+offset, 0)
        if not min_bend <= abs(offset) <= max_bend or abs(heading_error(angle, heading)) <= 90:
            continue
        for half_units in range(28, 3, -1):
            length = half_units/2
            if approach+length <= 10:
                continue
            corners = corridor._corners(via, angle, [-PADDING, length+PADDING], LATERAL)
            _, _, _, gaps = corridor._obstacles(references, corners)
            minimum = min(row["gap"] for row in gaps.values())
            if minimum <= corridor.MARGIN:
                rejected["insufficient-obstacle-separation"] += 1
                continue
            # Prefer an extra reserve of one unit total gap when available.
            # The existing strict .30 clearance predicate still applies.
            rank = (minimum >= 1., length, -abs(offset), minimum)
            choices.append((rank, angle, length))
    return sorted(choices, reverse=True)


def search(floor, references, origin, heading, via, *, min_bend=0, max_bend=45):
    corridor._number(heading, -180, 180)
    corridor._number(min_bend, 0, 45)
    corridor._number(max_bend, min_bend, 45)
    corridor._corners(origin, heading, [0, 0], 0)
    corridor._corners(via, heading, [0, 0], 0)
    approach = corridor._number(math.dist(origin[::2], via[::2]), 2, 15)
    bearing = _heading(via[0]-origin[0], via[2]-origin[2])
    if abs(heading_error(bearing, heading)) <= 90:
        raise ValueError("via must be behind the supplied heading")
    if min(LATERAL, PADDING) <= ARRIVAL+RADIAL+DEFAULT_MAX_CROSS_TRACK:
        raise ValueError("insufficient common junction disk")
    host, pin, evidence, _ = corridor._obstacles(references, [origin[::2]])
    mesh, digest = read_mesh(floor, pin)
    # Bound all extension choices plus the rotated envelopes and terrain pad.
    x, _, z = via
    local, _ = _nearby(mesh, [[x-20, 0, z-20], [x+20, 0, z+20]])
    for point in (origin, via):
        near, _ = _nearby(local, [point])
        check = compare_sample(dict(zip("xyz", point)), near, allow_shared=True)
        if check["diskWithinReference"] is not True:
            raise ValueError("supplied point outside the terrain height reference")
    rejected = Counter()
    result = dict(schema="rr2.local-course/1", host=host, meshSha256=digest,
                  referenceSha256=[row["sha256"] for row in evidence],
                  origin=origin, via=via, suppliedHeading=heading,
                  minimumBend=min_bend, maximumBend=max_bend,
                  lateral=LATERAL, endpointPadding=PADDING, arrivalRadius=ARRIVAL,
                  requiredMargin=corridor.MARGIN, radial=RADIAL, yError=REFERENCE,
                  maxCrossTrack=DEFAULT_MAX_CROSS_TRACK,
                  commonJunctionRadius=min(LATERAL, PADDING)-RADIAL-corridor.GUARD,
                  modelPassed=False, rejections=rejected, **LIMITS,
                  scope="Archived static geometry only. Outbound centerlines point away from the "
                        "supplied heading. The return heads back toward the start. No hostile "
                        "locations, dynamic obstacles, control response, turn execution, "
                        "world coverage or current observations are established. Assumes ground "
                        "following. Unknown anchors have no extent guarantee.")
    try:
        _screen(local, origin, bearing, approach)
        first = _route(floor, references, origin, via[::2], digest)
    except ValueError as exc:
        result["reason"] = "approach: "+str(exc)
        return result
    pivot = first[-1]["endXYZ"]
    choices = _choices(references, pivot, heading, bearing, approach, min_bend, max_bend, rejected)
    result["candidateExtensions"] = len(choices)
    for rank, angle, length in choices:
        try:
            _screen(local, pivot, angle, length)
            second = _route(floor, references, pivot, _end(pivot, angle, length), digest)
        except ValueError as exc:
            rejected[str(exc)] += 1
            continue
        legs = first+second
        grades = [s for leg in legs for s in leg["gradeIntervals"]]
        return dict(result, modelPassed=True, legs=legs, viaAfterLeg=len(first),
                    initialTurnDegrees=heading_error(bearing, heading),
                    bendDegrees=heading_error(angle, bearing), turnaroundDegrees=180,
                    approachXZ=approach, extensionXZ=length, extensionObstacleBound=rank[-1],
                    oneWayXZ=approach+length, outAndBackXZ=2*(approach+length),
                    terminalXYZ=legs[-1]["endXYZ"],
                    minimumObstacleXZ=min(r["minimumObstacleXZ"] for r in legs),
                    floorLowerBound=min(r["floorLowerBound"] for r in legs),
                    minimumGrade=min(grades, key=lambda s: s["grade"]),
                    maximumGrade=max(grades, key=lambda s: s["grade"]))
    result["reason"] = "no modeled extension passed"
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("floor", type=Path)
    parser.add_argument("--reference", dest="references", nargs=2, action="append", required=True,
                        metavar=("REPORT", "SHA256"))
    parser.add_argument("--origin", nargs=3, type=float, required=True)
    parser.add_argument("--heading", type=float, required=True, help="current degrees from +Z toward +X")
    parser.add_argument("--via", nargs=3, type=float, required=True, help="earlier supplied XYZ")
    parser.add_argument("--min-bend", type=float, default=0, help="minimum turn at via, 0..45 degrees")
    parser.add_argument("--max-bend", type=float, default=45, help="maximum turn at via, 0 for straight")
    try:
        report = search(**vars(parser.parse_args(argv)))
        print(json.dumps(report, allow_nan=False, indent=2))
        return 0 if report["modelPassed"] else 1
    except (OSError, ValueError, KeyError, TypeError, IndexError, ArithmeticError,
            AttributeError, RecursionError) as exc:
        print(f"Invalid course evidence: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
