"""Offline classification of near obstacles against a separate terrain layer.

The raw .30 sweep stays authoritative for strict obstacle clearance. A second
answer distinguishes a fully covered face from an exposed obstruction. This
diagnostic assumes one common XYZ frame, a single selected floor layer and a
terrain-only mesh. It does not infer the engine's collision filtering policy.
"""
from __future__ import annotations

import argparse
from itertools import pairwise
import json
from pathlib import Path
import sys

if __package__:
    from .verify_navigation_sweep import read_mesh, sweep
    from .waypoint_buried_faces import verify_separate
    from .waypoint_surface_profile import floor_sampler, profile
    from .waypoint_navigation_candidate import _read_document, MAX_CANDIDATE_BYTES
else:
    from verify_navigation_sweep import read_mesh, sweep
    from waypoint_buried_faces import verify_separate
    from waypoint_surface_profile import floor_sampler, profile
    from waypoint_navigation_candidate import _read_document, MAX_CANDIDATE_BYTES


# Separate from the obstacle margin. In the Watch data the decoded shape
# margin (~.05) plus max observed slope-model residual (~.021) fits inside
# this diagnostic allowance. Require BOTH full vertical cover and actual
# swept separation above this allowance. Never use burial to excuse contact.
COVER_ALLOWANCE = .10


def _key(face):
    return tuple(sorted(face))


def sweep_track(points, triangles, *, horizontal_error=0, height_error=0, tracking_error=0):
    """Bound the whole mesh in strips. Do not drop pairs on large crops."""
    if (len(points)-1)*len(triangles) > 2_000_000 or not triangles or len(points) < 2:
        raise ValueError("invalid or excessive sweep")
    size = 100_000 // (len(points)-1)
    if not size:
        raise ValueError("excessive track")
    rows = []
    for start in range(0, len(triangles), size):
        row = sweep(points, triangles[start:start+size], horizontal_error=horizontal_error,
                    height_error=height_error, tracking_error=tracking_error)
        for key in ("weakestBound", "firstUnresolved"):
            if row[key] is not None:
                row[key]["face"] += start
        row["unresolvedFaceIndices"] = [i+start for i in row["unresolvedFaceIndices"]]
        rows.append(row)
    # Each local decision used integer arithmetic. The displayed float is
    # only for identifying the weakest bound, never deciding clearance.
    weakest = min(rows, key=lambda r: r["approximateLowerBound"])
    first = min((r["firstUnresolved"] for r in rows if r["firstUnresolved"]),
                key=lambda p: (p["segment"], p["face"]), default=None)
    return dict(weakest, triangles=len(triangles), firstUnresolved=first,
                unresolvedPairs=sum(r["unresolvedPairs"] for r in rows),
                unresolvedFaceIndices=[i for r in rows for i in r["unresolvedFaceIndices"]],
                positiveSeparationProved=all(r["positiveSeparationProved"] for r in rows),
                suppliedSurfaceMarginProved=all(r["suppliedSurfaceMarginProved"] for r in rows))


def support_roles(floors, bodies, support, *, points):
    """Separate repeated geometry from support under and beside the path.

    A repeated triangle alone proves no floor role. Start on positive-length
    profile intervals. Extend only over an exact XYZ seam to the opposite
    side in XZ, so an overlapping lower sheet or wall cannot inherit support.
    Limit the flood to duplicate faces touching this path's support vertices.
    """
    floor_keys = {_key(f) for f in floors}
    repeated = {i: _key(f) for i, f in enumerate(bodies) if _key(f) in floor_keys}
    # Sections use normalized parameters along the original input segments.
    # Even a stationary read can span [0, 1] and select a face touched
    # only at a vertex. The reconstructed profile can coalesce such reads.
    moving = {i for i, (a, b) in enumerate(pairwise(points))
              if a[0] != b[0] or a[2] != b[2]}
    seeds = {_key(floors[s["face"]]) for s in support["sections"]
             if s["segment"] in moving and s["end"] > s["start"]}
    vertices = {p for f in seeds for p in f}
    adjacent = {f for f in repeated.values() if vertices.intersection(f)}
    seams = {}
    accepted = set()
    for face in seeds | adjacent:
        a, b, c = face
        # A conservative 30 degree limit covers the measured deck and the
        # 27.77 degree eastern approach. Steeper duplicates stay obstacles.
        ux, uy, uz = (v-u for u, v in zip(a, b))
        vx, vy, vz = (v-u for u, v in zip(a, c))
        area = ux*vz-uz*vx
        if not area or 3*((uy*vz-uz*vy)**2 + (ux*vy-uy*vx)**2) > area**2:
            continue
        if face in seeds:
            accepted.add(face)
        for edge, side in (((a, b), area), ((a, c), -area), ((b, c), area)):
            seams.setdefault(edge, []).append((face, side))

    links = {}
    for pair in seams.values():
        if len(pair) != 2:
            continue  # ambiguous junction
        (a, sa), (b, sb) = pair
        if (sa > 0) != (sb > 0):
            links.setdefault(a, []).append(b)
            links.setdefault(b, []).append(a)
    pending = list(accepted)
    while pending:
        for neighbor in links.get(pending.pop(), ()):
            if neighbor not in accepted:
                accepted.add(neighbor)
                pending.append(neighbor)
    return list(repeated), [i for i, f in repeated.items() if f in accepted]


def distinct_sweep(points, obstacles, supports, **errors):
    """Keep original OBJ indices when filtering connected floor supports."""
    excluded = set(supports)
    other = [i for i in range(len(obstacles)) if i not in excluded]
    if not other:
        return None
    distinct = sweep_track(points, [obstacles[i] for i in other], **errors)
    for key in ("firstUnresolved", "weakestBound"):
        if distinct[key] is not None:
            distinct[key]["face"] = other[distinct[key]["face"]]
    distinct["unresolvedFaceIndices"] = [other[i] for i in distinct["unresolvedFaceIndices"]]
    return distinct


def review_replay(record, *, expected_goals, offset, floor, floor_sha256, **geometry):
    """Check a completed synthetic track, including motion after recovery.

    A receipt alone cannot prove the track cleared obstacles. Only accept
    samples from this height model. Refuse missing or inconsistent samples
    instead of silently snapping them onto a more favorable floor.
    """
    if (not isinstance(record, dict) or record.get("status") != "arrived"
            or type(expected_goals) is not int or expected_goals < 1
            or type(record.get("reached")) is not int or record["reached"] != expected_goals):
        raise ValueError("expected a completed replay with every goal accounted for")
    points = record.get("pathXYZ")
    faces, digest = read_mesh(floor, floor_sha256)
    surface = profile(points, faces, offset=offset, slope_adjusted=True)
    sample = floor_sampler(faces, offset=offset, slope_adjusted=True)
    for i, (x, y, z) in enumerate(points):
        if abs(sample(x, z) - y) > 1e-8:
            raise ValueError(f"replay height disagrees with floor at sample {i}")
    # Use the actual XZ segments with all intervening support boundaries.
    # Joining the feedback snapshots directly can cut through a crest.
    expanded = surface["pointsXYZ"]
    result = review(expanded, floor=floor, floor_sha256=digest, **geometry)
    return dict(schema="rr2.terrain-replay/1", goals=expected_goals, offset=offset,
                samples=len(points), reconstructedPoints=len(expanded),
                passesGeometry=result["terrainModelClear"] and result["strictDistinctMarginProved"],
                clearance=result, simulationOnly=True, navigationQualified=False, STOP=True,
                executionEligible=False, inputSent=False, worldCollisionVerified=False,
                scope="Supplied simulated positions and triangles only. No cylinder or live proof.")



def review(points, *, floor, floor_sha256, obstacles, obstacle_sha256, terrain, terrain_sha256,
           horizontal_error=0, height_error=0):
    """Review an original or simulated track, never an interpolated substitute."""
    errors = dict(horizontal_error=horizontal_error, height_error=height_error)
    floors, floor_hash = read_mesh(floor, floor_sha256)
    bodies, body_hash = read_mesh(obstacles, obstacle_sha256)
    ground, terrain_hash = read_mesh(terrain, terrain_sha256)
    floor_keys = {_key(f) for f in floors}
    if not ground or any(_key(f) not in floor_keys for f in ground):
        raise ValueError("terrain must be a nonempty subset of the supplied floor")
    # Check real foot heights. Projecting them up before looking for contact
    # could conceal an actual intersection with a buried or exposed surface.
    support = profile(points, floors, offset=0)
    floor_check = sweep_track(points, floors, **errors)
    raw = sweep_track(points, bodies, **errors)
    duplicates, supports = support_roles(floors, bodies, support, points=points)
    distinct = distinct_sweep(points, bodies, supports, **errors) if supports else raw
    near = distinct["unresolvedFaceIndices"] if distinct else []
    covered, proof = [], None
    if near:
        proof = verify_separate(obstacles, body_hash, terrain, terrain_hash,
                                near, minimum_depth=COVER_ALLOWANCE)
        covered = [r["face"] for r in proof["results"] if r["reason"] == "strictly-below"]
    # A second sweep tests extra radial clearance to ALL covered faces.
    # contact with any geometry, including an exact deck duplicate, blocks.
    buffer = (sweep_track(points, [bodies[i] for i in covered], tracking_error=COVER_ALLOWANCE,
                          **errors) if covered else None)
    remaining = sorted(set(near).difference(covered))
    ok = (support["maxJump"] == 0 and support["minFootDelta"] > height_error
          and floor_check["positiveSeparationProved"] and raw["positiveSeparationProved"]
          and not remaining and (buffer is None or buffer["positiveSeparationProved"]))
    return dict(schema="rr2.terrain-clearance/1", floorSha256=floor_hash,
                obstacleSha256=body_hash, terrainSha256=terrain_hash,
                horizontalError=horizontal_error, heightError=height_error,
                supportScope="Centerline profile only. Sweeps include independent XZ disk and Y interval.",
                raw=raw, distinctOnlyDiagnostic=distinct,
                floorSeparation={k: floor_check[k] for k in
                                          ("positiveSeparationProved", "approximateLowerBound", "weakestBound")}, maxJump=support["maxJump"],
                minFootDelta=support["minFootDelta"], maxFootDelta=support["maxFootDelta"],
                repeatedFloorFaces=duplicates, supportFaces=supports, coveredFaces=covered, burialProof=proof,
                coverAllowance=COVER_ALLOWANCE,
                coveredBufferProved=None if buffer is None else buffer["positiveSeparationProved"],
                unresolvedExposedFaces=remaining, strictDistinctMarginProved=not near,
                terrainModelClear=ok, reviewOnly=True, STOP=True, inputSent=False,
                navigationQualified=False, executionEligible=False, worldCollisionVerified=False)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Review an offline terrain-feedback replay")
    parser.add_argument("traces", type=Path)
    parser.add_argument("--case", required=True)
    parser.add_argument("--goals", required=True, type=int)
    parser.add_argument("--offset", required=True, type=float)
    for name in ("floor", "obstacles", "terrain"):
        parser.add_argument("--" + name, type=Path, required=True)
    for name in ("mesh", "obstacle", "terrain"):
        parser.add_argument("--" + name + "-sha256", required=True)
    parser.add_argument("--horizontal-error", type=float, required=True)
    parser.add_argument("--height-error", type=float, required=True)
    args = parser.parse_args(argv)
    try:
        data, digest = _read_document(args.traces, MAX_CANDIDATE_BYTES)
        if not isinstance(data, dict) or args.case not in data:
            raise ValueError("missing replay case")
        report = review_replay(
            data[args.case], expected_goals=args.goals, offset=args.offset,
            floor=args.floor, floor_sha256=args.mesh_sha256, obstacles=args.obstacles,
            obstacle_sha256=args.obstacle_sha256, terrain=args.terrain,
            terrain_sha256=args.terrain_sha256, horizontal_error=args.horizontal_error,
            height_error=args.height_error)
    except (OSError, ValueError, RecursionError, OverflowError) as exc:
        print(f"Invalid replay: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(dict(report, case=args.case, tracesSha256=digest), indent=2))
    return 0 if report["passesGeometry"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
