"""Assemble a spatial corridor for offline replay, preserving evidence boundaries.

Input segments are explicit and ordered. Never infer links from time, proximity,
or a matching XZ pair on different floors. A source digest records provenance,
not a check of the original historical receipt or map. No file referenced by
the input is opened. The report is intentionally not a playback route.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import re
import sys

if __package__:
    from .waypoint_terrain_clearance import distinct_sweep, review, support_roles, sweep_track
    from .waypoint_limits import MAX_ROUTE_DISTANCE, MAX_WAYPOINTS
    from .waypoint_navigation_candidate import _read_document, _xyz, MAX_CANDIDATE_BYTES
    from .waypoint_surface_profile import profile, read_mesh
else:
    from waypoint_terrain_clearance import distinct_sweep, review, support_roles, sweep_track
    from waypoint_limits import MAX_ROUTE_DISTANCE, MAX_WAYPOINTS
    from waypoint_navigation_candidate import _read_document, _xyz, MAX_CANDIDATE_BYTES
    from waypoint_surface_profile import profile, read_mesh


def assemble(document):
    """Return one XYZ track and inclusive index ranges for its contributing parts."""
    if (not isinstance(document, dict) or document.get("schema") != "rr2.offline-corridor/1"
            or document.get("simulationOnly") is not True or document.get("STOP") is not True
            or document.get("navigationQualified") is not False
            or document.get("executionEligible") is not False):
        raise ValueError("expected a stopped offline corridor")
    segments = document.get("segments")
    if not isinstance(segments, list) or not 1 <= len(segments) < MAX_WAYPOINTS:
        raise ValueError("invalid segment count")
    track, parts, names = [], [], set()
    for segment in segments:
        if not isinstance(segment, dict):
            raise ValueError("expected a segment object")
        name, source, digest, kind = (segment.get(k) for k in ("name", "source", "sourceSha256", "kind"))
        if (not all(isinstance(v, str) and v.strip() for v in (name, source, digest, kind))
                or not re.fullmatch("[a-fA-F0-9]{64}", digest) or name in names
                or kind not in ("recorded", "halted-prefix", "modeled")):
            raise ValueError("invalid or duplicate segment provenance")
        names.add(name)
        points = segment.get("pointsXYZ")
        first = max(0, len(track)-1)
        if not isinstance(points, list) or not 2 <= len(points) <= MAX_WAYPOINTS-first:
            raise ValueError("invalid or excessive waypoint count")
        for point in points:
            _xyz(point, name)
            if any(abs(v) > 1e7 for v in point):
                raise ValueError("out of range XYZ")
        if track and track[-1] != points[0]:
            raise ValueError(f"unconnected XYZ boundary before {name}")
        # Drop only the identical junction. Internal stationary observations
        # remain part of the replay, even if they have identical coordinates.
        track.extend(points[1:] if track else points)
        length = sum(math.dist(a, b) for a, b in zip(points, points[1:]))
        parts.append(dict(name=name, source=source, kind=kind, sourceSha256=digest,
                          first=first, last=len(track)-1, lengthXYZ=length))
    total = sum(p["lengthXYZ"] for p in parts)
    if not 0 < total <= MAX_ROUTE_DISTANCE:
        raise ValueError("invalid corridor length")
    return dict(schema="rr2.corridor-review/1", pointsXYZ=track, sections=parts,
                lengthXYZ=total, pointCount=len(track), simulationOnly=True, STOP=True,
                executionEligible=False, navigationQualified=False, inputSent=False,
                continuousRecording=False, worldCollisionVerified=False)


def join_approach(document, approach, index, *, toward_start=False):
    """Follow a separate offline corridor to an explicit XYZ junction.

    Never snap to the nearest waypoint. A bridge can cross another floor
    at the same XZ and adjacent observations can share the same XYZ. Retain
    repeated observations after the chosen index, even on a reverse trip.
    """
    target = assemble(document)
    prefix = assemble(approach)
    points = target["pointsXYZ"]
    if type(index) is not int or not 0 <= index < len(points):
        raise ValueError("invalid corridor junction index")
    if prefix["pointsXYZ"][-1] != points[index]:
        raise ValueError("approach must end at the exact XYZ junction")
    if index == (0 if toward_start else len(points)-1):
        raise ValueError("no onward corridor at this junction")

    # Slice at the shared observation. At a section boundary only the
    # section with actual onward legs contributes to the new trip.
    segments = list(approach["segments"])
    pairs = list(zip(document["segments"], target["sections"]))
    if toward_start:
        pairs.reverse()
    for part, scope in pairs:
        first, last = scope["first"], scope["last"]
        if toward_start:
            tail = points[first:min(index, last)+1][::-1] if first < index else []
        else:
            tail = points[max(index, first):last+1] if last > index else []
        if len(tail) >= 2:
            segments.append(dict(part, pointsXYZ=tail))

    # Enforce the total distance, waypoint count and provenance checks
    # again across the splice. The returned review never enables playback.
    result = assemble(dict(document, segments=segments))
    result["junction"] = dict(corridorIndex=index, tripIndex=prefix["pointCount"]-1,
                              towardStart=toward_start)
    return result


def compare_surfaces(points, floor, obstacles, **errors):
    """Report support faces repeated in obstacle crops without hiding raw hits.

    Exclude only matching floor supports. Keep repeated walls, disconnected
    lower sheets and other non-support duplicates in the diagnostic.
    """
    support = profile(points, floor, offset=0)
    repeated, supports = support_roles(floor, obstacles, support, points=points)
    raw = sweep_track(points, obstacles, **errors)
    distinct = distinct_sweep(points, obstacles, supports, **errors)
    return dict(raw=raw, repeatedFloorFaces=repeated, supportFaces=supports,
                distinctOnlyDiagnostic=distinct)


def substitute(document, detour):
    """Replace a single modeled section without erasing any recorded leg."""
    assemble(document)
    if not isinstance(detour, dict) or detour.get("kind") != "modeled":
        raise ValueError("expected a modeled detour")
    parts = list(document["segments"])
    for i, original in enumerate(parts):
        if original["name"] != detour.get("name"):
            continue
        points = detour.get("pointsXYZ")
        if (original["kind"] != "modeled" or not isinstance(points, list) or not points
                or points[0] != original["pointsXYZ"][0] or points[-1] != original["pointsXYZ"][-1]):
            raise ValueError("detour must preserve both endpoints of a modeled section")
        parts[i] = detour
        updated = dict(document, segments=parts)
        assemble(updated)
        return updated
    raise ValueError("unknown detour section")


def select_strict(document, detour, **geometry):
    """Choose the shorter passing polyline for simulation on the same pinned meshes.

    Keep support separation and the full obstacle margin mandatory. A buried
    face can explain an unresolved margin but cannot make a route selectable.
    Bad inputs abort comparison. A valid pair may have no qualifying route.
    """
    candidates = []
    for name, candidate in (("original", document), ("detour", substitute(document, detour))):
        trip = assemble(candidate)
        evidence = review(trip["pointsXYZ"], **geometry)
        passed = evidence["strictDistinctMarginProved"] and evidence["terrainModelClear"]
        candidates.append(dict(name=name, lengthXYZ=trip["lengthXYZ"], pointCount=trip["pointCount"],
                               passesGeometry=passed, evidence=evidence))
    winner = min((row for row in candidates if row["passesGeometry"]),
                 key=lambda row: row["lengthXYZ"], default=None)
    return dict(schema="rr2.offline-choice/1", candidates=candidates,
                selected=None if winner is None else winner["name"],
                scope="Supplied polylines and triangle subsets only. No controller or cylinder proof.",
                simulationOnly=True, navigationQualified=False, executionEligible=False,
                worldCollisionVerified=False, STOP=True, inputSent=False)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("corridor", type=Path)
    parser.add_argument("--floor", type=Path, help="single-level terrain and support OBJ")
    parser.add_argument("--mesh-sha256")
    parser.add_argument("--offset", type=float, help="model foot height above supplied floor")
    parser.add_argument("--obstacles", type=Path, help="optional obstacle OBJ to compare with the floor")
    parser.add_argument("--obstacle-sha256")
    parser.add_argument("--detour", type=Path, help="replacement modeled section with identical XYZ endpoints")
    parser.add_argument("--approach", type=Path, help="stopped offline corridor leading to the junction")
    parser.add_argument("--join-at", type=int, help="zero-based junction in the corridor after detour substitution")
    parser.add_argument("--toward-start", action="store_true", help="from the junction follow the corridor in reverse")
    parser.add_argument("--terrain", type=Path, help="independently exported terrain-only subset of the floor")
    parser.add_argument("--terrain-sha256")
    parser.add_argument("--select-strict", action="store_true",
                        help="compare both original and detour using supplied heights, no floor projection")
    parser.add_argument("--horizontal-error", type=float, default=0, help="radial XZ error on every sweep")
    parser.add_argument("--height-error", type=float, default=0, help="independent absolute Y error")
    args = parser.parse_args(argv)
    try:
        if (args.approach is None) != (args.join_at is None) or (args.toward_start and not args.approach):
            raise ValueError("supply --approach and --join-at together")
        if args.approach and args.select_strict:
            raise ValueError("apply an explicit detour before joining an approach")
        errors = dict(horizontal_error=args.horizontal_error, height_error=args.height_error)
        if any(errors.values()) and not args.obstacles:
            raise ValueError("position errors require an obstacle and floor review")
        doc, digest = _read_document(args.corridor, MAX_CANDIDATE_BYTES)
        detour_hash = None
        if args.select_strict:
            if (not all((args.detour, args.floor, args.mesh_sha256, args.obstacles, args.obstacle_sha256,
                         args.terrain, args.terrain_sha256)) or args.offset is not None):
                raise ValueError("strict selection requires detour, pinned floor, obstacles and terrain without offset")
            detour, detour_hash = _read_document(args.detour, MAX_CANDIDATE_BYTES)
            choice = select_strict(doc, detour, floor=args.floor, floor_sha256=args.mesh_sha256,
                                   obstacles=args.obstacles, obstacle_sha256=args.obstacle_sha256,
                                   terrain=args.terrain, terrain_sha256=args.terrain_sha256, **errors)
            print(json.dumps(dict(choice, corridorSha256=digest, detourSha256=detour_hash), indent=2))
            return 0 if choice["selected"] is not None else 1
        if args.detour:
            detour, detour_hash = _read_document(args.detour, MAX_CANDIDATE_BYTES)
            doc = substitute(doc, detour)
        if args.approach:
            approach, approach_hash = _read_document(args.approach, MAX_CANDIDATE_BYTES)
            result = join_approach(doc, approach, args.join_at, toward_start=args.toward_start)
            result["approachSha256"] = approach_hash
        else:
            result = assemble(doc)
        result["corridorSha256"] = digest
        if detour_hash:
            result["detourSha256"] = detour_hash
        opts = (args.floor, args.mesh_sha256, args.offset)
        compare = args.obstacles is not None or args.obstacle_sha256 is not None
        if args.terrain or args.terrain_sha256 is not None:
            if not (args.terrain and args.terrain_sha256 and compare):
                raise ValueError("terrain classification requires pinned terrain and obstacles")
        if compare or any(x is not None for x in opts):
            if any(x is None for x in opts):
                raise ValueError("supply floor, mesh SHA256 and offset together")
            faces, mesh_hash = read_mesh(args.floor, args.mesh_sha256)
            result["floor"] = dict(profile(result["pointsXYZ"], faces, offset=args.offset),
                                   geometrySha256=mesh_hash)
            if compare:
                if not args.obstacles or not args.obstacle_sha256:
                    raise ValueError("supply both obstacle file and digest")
                objects, pin = read_mesh(args.obstacles, args.obstacle_sha256)
                result["obstacles"] = dict(
                    geometrySha256=pin,
                    original=compare_surfaces(result["pointsXYZ"], faces, objects, **errors),
                    projected=compare_surfaces(result["floor"]["pointsXYZ"], faces, objects, **errors))
                if args.terrain:
                    # Classify the supplied heights only. Do not use the floor
                    # projection to repair an intersecting or uncertain route.
                    result["terrainReview"] = review(
                        result["pointsXYZ"], floor=args.floor, floor_sha256=mesh_hash,
                        obstacles=args.obstacles, obstacle_sha256=pin,
                        terrain=args.terrain, terrain_sha256=args.terrain_sha256, **errors)
    except (OSError, ValueError, RecursionError, OverflowError) as error:
        print(f"Invalid corridor: {error}", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
