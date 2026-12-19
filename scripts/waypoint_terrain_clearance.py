"""Offline classification of near obstacles against a separate terrain layer.

The raw .30 sweep stays authoritative for strict obstacle clearance. A second
answer distinguishes a fully covered face from an exposed obstruction. This
diagnostic assumes one common XYZ frame, a single selected floor layer and a
terrain-only mesh. It does not infer the engine's collision filtering policy.
"""
from __future__ import annotations

if __package__:
    from .verify_navigation_sweep import read_mesh, sweep
    from .waypoint_buried_faces import verify_separate
    from .waypoint_surface_profile import profile
else:
    from verify_navigation_sweep import read_mesh, sweep
    from waypoint_buried_faces import verify_separate
    from waypoint_surface_profile import profile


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


def support_roles(floors, bodies, support):
    """Separate repeated geometry from support under and beside the path.

    A repeated triangle alone proves no floor role. Start on positive-length
    profile intervals. Extend only over an exact XYZ seam to the opposite
    side in XZ, so an overlapping lower sheet or wall cannot inherit support.
    Limit the flood to duplicate faces touching this path's support vertices.
    """
    floor_keys = {_key(f) for f in floors}
    repeated = {i: _key(f) for i, f in enumerate(bodies) if _key(f) in floor_keys}
    seeds = {_key(floors[s["face"]]) for s in support["sections"] if s["end"] > s["start"]}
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
    duplicates, supports = support_roles(floors, bodies, support)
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
