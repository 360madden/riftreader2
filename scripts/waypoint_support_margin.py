"""Test an outward collision shell on archived support faces, offline only.

A shell is a hypothesis in world units, not an engine setting or a reason to
change the required obstacle clearance. Test only exact shared XYZ triangles.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import sys

if __package__:
    from .waypoint_support_contact import contact_bound
    from .verify_navigation_sweep import _cross, _dot, _sub, read_mesh
    from .waypoint_navigation_candidate import MAX_CANDIDATE_BYTES, _read_document, _xyz
    from .waypoint_terrain_clearance import _key, sweep_track
else:
    from waypoint_support_contact import contact_bound
    from verify_navigation_sweep import _cross, _dot, _sub, read_mesh
    from waypoint_navigation_candidate import MAX_CANDIDATE_BYTES, _read_document, _xyz
    from waypoint_terrain_clearance import _key, sweep_track


def endpoint_example(point, face, radial, vertical, shell):
    """Try a feasible lower-cap displacement toward a floor plane.

    Return a concrete interior projection, or None near edges or degeneracy.
    A missing example never establishes separation. The continuous integer
    sweep, independent of this diagnostic, owns the separation decision.
    """
    a, b, c = face
    u, v = _sub(b, a), _sub(c, a)
    normal = _cross(u, v)
    if not normal[1]:
        return None
    length = math.copysign(math.hypot(*normal), normal[1])
    n = tuple(k / length for k in normal)
    slope = math.hypot(n[0], n[2])
    shift = (-radial * (n[0] / slope), -vertical, -radial * (n[2] / slope)) if slope else (0, -vertical, 0)
    x, y, z = point
    center = (x+shift[0], y+.5+shift[1], z+shift[2])
    distance = _dot(n, _sub(center, a))
    projection = _sub(center, tuple(distance*k for k in n))
    w = _sub(projection, a)
    s = _dot(_cross(w, v), n) / length
    t = _dot(_cross(u, w), n) / length
    if min(s, t, 1-s-t) <= 1e-8:
        return None
    # Reconstruct an actual point of the triangle from the weights.
    foot = tuple(a[i]+s*u[i]+t*v[i] for i in range(3))
    residual = math.dist(center, foot)-.5-shell
    return dict(shiftXYZ=shift, facePointXYZ=foot, shellGap=residual,
                overlaps=residual < -1e-8)


def _offline(doc):
    return (doc["simulationOnly"] is True and doc["STOP"] is True
            and doc["executionEligible"] is False and doc["inputSent"] is False
            and doc["navigationQualified"] is False and doc["worldCollisionVerified"] is False)


def review(replay, model, mesh, *, replay_sha256, mesh_sha256, shell, height_error=None,
           support_lift=None, obstacle_shell=None):
    if ((support_lift is None) != (obstacle_shell is None)
            or (support_lift is not None and height_error is not None)):
        raise ValueError("contact review requires both lift and obstacle shell with original errors")
    runs, digest = _read_document(replay, MAX_CANDIDATE_BYTES)
    guide, model_digest = _read_document(model, MAX_CANDIDATE_BYTES)
    if digest != replay_sha256.upper() or runs["model"] != model_digest:
        raise ValueError("replay or model digest mismatch")
    if not _offline(runs) or not _offline(guide):
        raise ValueError("expected stopped offline model and replay")
    for field in ("horizontal", "vertical"):
        for obj in (runs, guide):
            value = obj[field]
            if type(value) not in (float, int) or not 0 <= value <= 1 or value != runs[field]:
                raise ValueError("invalid or conflicting replay error")
    if type(shell) not in (float, int) or not 0 <= shell <= 1:
        raise ValueError("invalid world shell radius")
    vertical = runs["vertical"] if height_error is None else height_error
    radial = runs["horizontal"]
    triangles, mesh_digest = read_mesh(mesh, mesh_sha256)
    if not isinstance(guide["supports"], list) or not isinstance(guide["proposedXYZ"], list):
        raise ValueError("invalid model")
    selected = set()
    for face in guide["supports"]:
        if not isinstance(face, list) or len(face) != 3:
            raise ValueError("expected triangular support")
        for vertex in face:
            _xyz(vertex, "support vertex")
        selected.add(_key(map(tuple, face)))
    indices = [i for i, f in enumerate(triangles) if _key(f) in selected]
    if not indices:
        raise ValueError("no exact shared support faces")
    faces = [triangles[i] for i in indices]
    tracks = runs["results"]
    if (not tracks or not isinstance(tracks, dict) or type(runs["summary"]["arrived"]) is not int
            or len(tracks) != runs["summary"]["arrived"] or len(guide["proposedXYZ"]) < 2):
        raise ValueError("incomplete replay")
    rows = {}
    for name, track in tracks.items():
        if (type(track["jump"]) not in (int, float) or track["jump"] != 0
                or type(track["goals"]) is not int or track["goals"] != len(guide["proposedXYZ"])):
            raise ValueError("discontinuous or incomplete track")
        points = track["continuousXYZ"]
        if not isinstance(points, list) or len(points) < 2:
            raise ValueError("expected a continuous path")
        for point in points:
            _xyz(point, "path point")
        result = sweep_track(points, faces, horizontal_error=radial, height_error=vertical,
                             tracking_error=shell)
        weakest = result["weakestBound"]
        seg, face = weakest["segment"], weakest["face"]
        examples = []
        for idx in (seg, seg+1):
            example = endpoint_example(points[idx], faces[face], radial, vertical, shell)
            if example:
                examples.append(dict(example, pointIndex=idx, pointXYZ=points[idx]))
        rows[name] = dict(segment=seg, meshFace=indices[face],
                          positiveSeparationProved=result["positiveSeparationProved"],
                          approximateLowerBound=result["approximateLowerBound"],
                          endpointExample=min(examples, key=lambda e: e["shellGap"], default=None))
        if support_lift is not None:
            rows[name]["contact"] = contact_bound(track, guide, triangles, shell=shell,
                                                  lift=support_lift, obstacle_shell=obstacle_shell)
    report = dict(schema="rr2.support-shell/1", replaySha256=digest, modelSha256=model_digest,
                meshSha256=mesh_digest, sharedFaces=len(faces), shell=shell,
                horizontalError=radial, heightError=vertical, replayHeightError=runs["vertical"],
                tracks=len(rows), results=rows,
                weakestTrack=min(rows, key=lambda k: rows[k]["approximateLowerBound"]),
                proved=sum(row["positiveSeparationProved"] for row in rows.values()),
                overlapExamples=sum((row["endpointExample"] or {}).get("overlaps", False)
                                    for row in rows.values()),
                scope="Shared support triangles and hypothetical shell only. No obstacle or live contact claim.",
                STOP=True, simulationOnly=True, navigationQualified=False, executionEligible=False,
                worldCollisionVerified=False, inputSent=False)
    if support_lift is not None:
        report["contactModel"] = dict(
            maxUpwardCorrection=support_lift, obstacleShell=obstacle_shell, strictObstacleMargin=.30,
            boundedTracks=sum(row["contact"]["bounded"] for row in rows.values()),
            scope="Conditional upward response on connected source supports only. "
                  "Obstacle coverage limited to remaining mesh and supplied distinct triangles. "
                  "No cylinders, live contact, correction authority or change to the raw decision.")
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("replay", "model", "mesh"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--replay-sha256", required=True)
    parser.add_argument("--mesh-sha256", required=True)
    parser.add_argument("--shell", type=float, required=True, help="outward shell in world units")
    parser.add_argument("--height-error", type=float, help="sensitivity test instead of replay Y error")
    parser.add_argument("--support-lift", type=float, help="conditional vertical response budget")
    parser.add_argument("--obstacle-shell", type=float, help="shell on all distinct obstacles for lift test")
    args = parser.parse_args(argv)
    try:
        report = review(**vars(args))
        print(json.dumps(report, indent=2, allow_nan=False))
    except (KeyError, TypeError, AttributeError, ValueError, OSError, OverflowError) as exc:
        print(f"Invalid support review: {exc}", file=sys.stderr)
        return 2
    return 0 if report["proved"] == report["tracks"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
