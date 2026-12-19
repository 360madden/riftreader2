"""Diagnose a mandatory bridge crossing under the offline support-shell hypothesis.

Every continuous west/east path crosses a fixed X. If each possible support
there belongs to the bridge and even the highest slope lift permits contact
under just the downward perturbation, lateral steering cannot cure it.
This test does not grant passage, even when it finds no such obstruction.
"""
from __future__ import annotations

import argparse
from fractions import Fraction
import json
import math
from pathlib import Path
import sys

if __package__:
    from .verify_navigation_sweep import read_mesh
    from .waypoint_navigation_candidate import _read_document, MAX_CANDIDATE_BYTES
    from .waypoint_support_margin import _offline
    from .waypoint_terrain_clearance import _key
    from .waypoint_surface_profile import _point, _prepare_floor, _span
else:
    from verify_navigation_sweep import read_mesh
    from waypoint_navigation_candidate import _read_document, MAX_CANDIDATE_BYTES
    from waypoint_support_margin import _offline
    from waypoint_terrain_clearance import _key
    from waypoint_surface_profile import _point, _prepare_floor, _span


# Match the retained 1182 controller scenario. Do not adapt error bounds to a path.
RADIUS, OFFSET, VERTICAL, HORIZONTAL = .50, .060, .020327, .010
SHELL, CLEARANCE, ARRIVAL = .05, .30, .30
GUARD = 1e-7


def _gradient2(face):
    # A vertex suffices to query the constant gradient of a nonvertical plane.
    span = _span(face[0], face[0], face, 0)
    return span[-1] if span is not None else None


def _section(face, x):
    z = []
    for a, b in zip(face, face[1:]+face[:1]):
        if a[0] == x:
            z.append(a[2])
        if min(a[0], b[0]) < x < max(a[0], b[0]):
            z.append(a[2]+(x-a[0])*(b[2]-a[2])/(b[0]-a[0]))
    return [float(min(z)), float(max(z))]


def cross_section(floor, bridge, x):
    """Bound every supported point at x, including edges and profile joins."""
    if type(x) not in (float, int) or not -1e7 <= x <= 1e7:
        raise ValueError("invalid crossing X")
    faces = _prepare_floor(floor, OFFSET)
    cut = [(i, face) for lo, hi, _, _, i, face in faces
           if lo <= x <= hi and _gradient2(face) is not None]
    if not cut:
        raise ValueError("no represented support at crossing")
    rows = []
    for i, face in cut:
        index = bridge.get(_key(face))
        if index is None:
            raise ValueError("crossing includes a possible non-bridge support")
        rows.append(dict(floorFace=i, bridgeFace=index, zRange=_section(face, Fraction(x))))

    # profile() takes the greater slope lift at shared endpoints, then
    # interpolates along each supported segment. Bound both endpoint lifts.
    # Every adjacent face must intersect the current face's X extent. Taking
    # the complete slab deliberately overestimates the available lift.
    xs = [p[0] for _, face in cut for p in face]
    left, right = min(xs), max(xs)
    g2 = max(g for lo, hi, _, _, _, face in faces
             if lo <= right and hi >= left and (g := _gradient2(face)) is not None)
    # sqrt(1+g²) rounded strictly upwards using integer arithmetic.
    scale = 10**12
    secant = Fraction(math.isqrt(int((1+g2)*scale**2))+1, scale)
    lift = Fraction(RADIUS)*(secant-1)
    # Feasible shift (0,-vertical,0). The point vertically below is on
    # the support triangle, even on seams. Euclidean nearest is no farther.
    gap = Fraction(OFFSET)+lift-Fraction(VERTICAL)-Fraction(SHELL)+Fraction(GUARD)
    return dict(crossingX=x, rows=rows, adjoiningSlabX=[float(left), float(right)],
                maxSlopeDegrees=math.degrees(math.atan(math.sqrt(float(g2)))),
                slopeLiftUpper=float(lift), shellGapUpper=float(gap),
                overlapUnavoidableUnderScenario=gap < 0)


def west_limit(points, bridge_min_x):
    """Stop short of even the earliest X on the entire supplied bridge body.

    Reserve an additional arrival radius at the last guide point. This only
    checks the planned prefix. Actual tracks require their own sweep.
    """
    limit = bridge_min_x - RADIUS - SHELL - HORIZONTAL - CLEARANCE - GUARD
    last = None
    for i, (x, _, _) in enumerate(points):
        if x + ARRIVAL >= limit:
            break
        last = i
    return dict(bridgeMinX=bridge_min_x, centerXStrictUpper=limit,
                reservedArrivalRadius=ARRIVAL, prefixLastIndex=last,
                prefixGoalXYZ=points[last] if last is not None else None)


def review(model, floor, mesh, *, model_sha256, floor_sha256, mesh_sha256, x):
    guide, digest = _read_document(model, MAX_CANDIDATE_BYTES)
    if digest != model_sha256.upper() or not _offline(guide):
        raise ValueError("expected pinned stopped offline model")
    if (guide["offset"] != OFFSET or guide["slopeAdjusted"] is not True
            or guide["horizontal"] != HORIZONTAL or guide["vertical"] != VERTICAL):
        raise ValueError("different motion scenario")
    path = guide["proposedXYZ"]
    if not isinstance(path, list) or not 2 <= len(path) <= 50000:
        raise ValueError("invalid guide")
    for point in path:
        _point(point)
    if not path[0][0] < x < path[-1][0]:
        raise ValueError("crossing not between guide endpoints")
    floors, floor_hash = read_mesh(floor, floor_sha256)
    deck, mesh_hash = read_mesh(mesh, mesh_sha256)
    bridge = {_key(face): i for _, _, _, _, i, face in _prepare_floor(deck, OFFSET)}
    checks = [cross_section(faces, bridge, x) for faces in (floors, guide["supports"])]
    worst = max(r["shellGapUpper"] for r in checks)
    return dict(schema="rr2.bridge-section/1", modelSha256=digest, meshSha256=mesh_hash,
                floorSha256=floor_hash, corridor=checks[0], model=checks[1],
                offset=OFFSET, shell=SHELL, radius=RADIUS, roundingGuard=GUARD,
                horizontalError=HORIZONTAL, verticalError=VERTICAL, obstacleMargin=CLEARANCE,
                shiftXYZ=[0, -VERTICAL, 0], shellGapUpper=worst,
                lateralBypassExcluded=all(r["overlapUnavoidableUnderScenario"] for r in checks),
                west=west_limit(path, min(p[0] for tri in deck for p in tri)),
                scope="Continuous slope-adjusted paths on each supplied single layer only. "
                      "The .05 shell is hypothetical. A western stop bound covers the supplied "
                      "body only. No clearance, traversal or engine-contact inference.",
                STOP=True, simulationOnly=True, navigationQualified=False,
                worldCollisionVerified=False, executionEligible=False, inputSent=False)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("model", "floor", "mesh"):
        parser.add_argument(name, type=Path)
        parser.add_argument(f"--{name}-sha256", required=True)
    parser.add_argument("--x", type=float, required=True)
    try:
        report = review(**vars(parser.parse_args(argv)))
        print(json.dumps(report, indent=2, allow_nan=False))
    except (ValueError, OSError, TypeError, KeyError, AttributeError, OverflowError, RecursionError) as exc:
        print(f"Invalid bridge section: {exc}", file=sys.stderr)
        return 2
    return 1 if report["lateralBypassExcluded"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
