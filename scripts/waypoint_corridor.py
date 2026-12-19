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
    from .verify_navigation_sweep import sweep
    from .waypoint_limits import MAX_ROUTE_DISTANCE, MAX_WAYPOINTS
    from .waypoint_navigation_candidate import _read_document, _xyz, MAX_CANDIDATE_BYTES
    from .waypoint_surface_profile import profile, read_mesh
else:
    from verify_navigation_sweep import sweep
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


def compare_surfaces(points, floor, obstacles):
    """Report support faces repeated in obstacle crops without hiding raw hits.

    The same bridge deck can appear in a structure export and in the floor.
    Only equal triples of parsed XYZ vertices count, in any winding. Keep
    even deeply buried but distinct faces in the second diagnostic.
    """
    keys = {tuple(sorted(face)) for face in floor}
    repeated, other = [], []
    for index, face in enumerate(obstacles):
        (repeated if tuple(sorted(face)) in keys else other).append(index)

    raw = sweep(points, obstacles)
    distinct = None
    if other:
        distinct = sweep(points, [obstacles[i] for i in other])
        # Remap diagnostic indices to the original OBJ for comparison.
        for key in ("firstUnresolved", "weakestBound"):
            if distinct[key] is not None:
                distinct[key]["face"] = other[distinct[key]["face"]]
        distinct["unresolvedFaceIndices"] = [other[i] for i in distinct["unresolvedFaceIndices"]]
    return dict(raw=raw, repeatedFloorFaces=repeated, distinctOnlyDiagnostic=distinct)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("corridor", type=Path)
    parser.add_argument("--floor", type=Path, help="single-level terrain and support OBJ")
    parser.add_argument("--mesh-sha256")
    parser.add_argument("--offset", type=float, help="model foot height above supplied floor")
    parser.add_argument("--obstacles", type=Path, help="optional obstacle OBJ to compare with the floor")
    parser.add_argument("--obstacle-sha256")
    args = parser.parse_args(argv)
    try:
        doc, digest = _read_document(args.corridor, MAX_CANDIDATE_BYTES)
        result = assemble(doc)
        result["corridorSha256"] = digest
        opts = (args.floor, args.mesh_sha256, args.offset)
        compare = args.obstacles is not None or args.obstacle_sha256 is not None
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
                    original=compare_surfaces(result["pointsXYZ"], faces, objects),
                    projected=compare_surfaces(result["floor"]["pointsXYZ"], faces, objects))
    except (OSError, ValueError, RecursionError, OverflowError) as error:
        print(f"Invalid corridor: {error}", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
