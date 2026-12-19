"""Compare a saved stationary RR2 position pair with one explicit Y-up floor.

This is an offline consistency check. Matching cached coordinates do not
establish live freshness, world identity, collision safety or movement authority.
"""
from __future__ import annotations

import argparse
from fractions import Fraction
from itertools import combinations
import json
import math
from pathlib import Path
import sys

if __package__:
    from .physical_manual_motion_probe import replay
    from .verify_navigation_sweep import read_mesh
    from .waypoint_surface_profile import _point, profile
else:
    from physical_manual_motion_probe import replay
    from verify_navigation_sweep import read_mesh
    from waypoint_surface_profile import _point, profile


OFFSET = .060
RADIUS = Fraction("0.010")
# Round the historical .02032624573 residual outward for comparison only.
REFERENCE = .020327


def _separates(first, second):
    """Test the three edge normals of one projected triangle, allowing contact."""
    a, b, c = first
    for p, q, opposite in ((a, b, c), (b, c, a), (c, a, b)):
        def side(v):
            return (q[0]-p[0])*(v[2]-p[2]) - (q[2]-p[2])*(v[0]-p[0])

        direction = side(opposite)
        if all(side(v)*direction <= 0 for v in second):
            return True
    return False


def _vertex_support(mesh, candidates, x, z):
    """Check the local fan without extrapolating support across a boundary."""
    triangles = [tuple(map(_point, mesh[i])) for i, _ in candidates]
    common = set.intersection(*(set(face) for face in triangles))
    if len(common) != 1:
        return ()
    vertex, = common
    # No duplicate wedges, overlaps or stacked faces, even if some edges
    # of a second sheet also come in matching pairs.
    for first, second in combinations(triangles, 2):
        if not (_separates(first, second) or _separates(second, first)):
            return ()
    edges = {}
    for _, contacts in candidates:
        for p, q, interior in contacts:
            # The broad phase tests the infinite line. An off-center disk
            # may miss a radial segment that points away from the sample.
            dx, dz = q[0]-p[0], q[2]-p[2]
            t = ((x-p[0])*dx + (z-p[2])*dz)/(dx*dx + dz*dz)
            t = max(0, min(1, t))
            if (x-p[0]-t*dx)**2 + (z-p[2]-t*dz)**2 > RADIUS**2:
                continue
            if vertex not in (p, q):
                return ()
            edges.setdefault((p, q), []).append(interior)
    # The disk center already lies on selected support. A path to a gap
    # must cross an exposed edge. Every edge meeting the closed disk
    # must have exactly one face on each side with identical XYZ endpoints.
    if not edges or any(sorted(sides) != [False, True] for sides in edges.values()):
        return ()
    return tuple(i for i, _ in candidates)


def _disk_support(mesh, selected, x, z):
    """Prove one face, a shared edge or a conforming terrain vertex neighborhood."""
    x, z = Fraction(x), Fraction(z)
    candidates = []
    for index, triangle in enumerate(mesh):
        xs, _, zs = zip(*triangle)
        if min(xs) > x+RADIUS or max(xs) < x-RADIUS or min(zs) > z+RADIUS or max(zs) < z-RADIUS:
            continue
        a, b, c = map(_point, triangle)
        area = (b[0]-a[0])*(c[2]-a[2]) - (b[2]-a[2])*(c[0]-a[0])
        if not area:
            continue  # Vertical faces provide no floor support.
        # Cross / edge length is signed distance to the supporting line.
        # An outside edge farther than the radius separates the whole face.
        # Otherwise record every supporting line that touches the disk.
        contacts = []
        for p, q in ((a, b), (b, c), (c, a)):
            dx, dz = q[0]-p[0], q[2]-p[2]
            cross = dx*(z-p[2]) - dz*(x-p[0])
            outside = cross*area < 0
            beyond = cross**2 > RADIUS**2 * (dx**2 + dz**2)
            if outside and beyond:
                break
            if not beyond:
                contacts.append((min(p, q), max(p, q), (area > 0) == (p < q)))
        else:
            candidates.append((index, contacts))
            if len(candidates) > 8:  # four cells, at most two triangles each
                return ()
    if candidates == [(selected, [])]:
        return (selected,)
    if len(candidates) > 2 and any(i == selected for i, _ in candidates):
        return _vertex_support(mesh, candidates, x, z)
    if len(candidates) != 2 or any(len(edges) != 1 for _, edges in candidates):
        return ()
    # Both non-shared half-planes of each triangle strictly contain the
    # entire disk. The remaining two closed half-planes cover it when
    # the common XYZ edge has opposite interior sides, in either winding.
    # This proof does not require the center to be on the edge.
    a, b = (edges[0] for _, edges in candidates)
    indices = tuple(i for i, _ in candidates)
    if selected in indices and a[:2] == b[:2] and a[2] != b[2]:
        return indices
    return ()


def _plane_disk_bound(point, triangle, *, lift_radius=.50):
    """Bound one lifted plane over the full disk, including its extension."""
    if type(lift_radius) is not float or lift_radius not in (.25, .50):
        raise ValueError("expected measured or planner lift radius")
    x, y, z = _point(point)
    (x0, y0, z0), (x1, y1, z1), (x2, y2, z2) = map(_point, triangle)
    det = (x1-x0)*(z2-z0) - (z1-z0)*(x2-x0)
    gx = ((y1-y0)*(z2-z0) - (z1-z0)*(y2-y0))/det
    gz = ((x1-x0)*(y2-y0) - (y1-y0)*(x2-x0))/det
    center = y0 + gx*(x-x0) + gz*(z-z0)
    gradient2 = gx*gx + gz*gz

    # Keep exact arithmetic through the residual. Enclose each square root
    # between adjacent multiples of 2^-64 and round the final bound outward.
    scale = 1 << 64
    def lower_root(q):
        return Fraction(math.isqrt((q.numerator * scale**2) // q.denominator), scale)

    step = Fraction(1, scale)
    radius = Fraction(lift_radius)
    lift = radius*(lower_root(1 + gradient2) - 1)
    delta = y - center - Fraction(OFFSET) - lift
    bound = max(abs(delta), abs(delta-step*radius)) + RADIUS*(lower_root(gradient2) + step)
    upper = float(bound)
    return math.nextafter(upper, math.inf) if upper < bound else upper


def compare(report, floor, mesh_sha256):
    pair = replay(Path(report))
    xyz = pair["beforeXYZ"]
    if xyz != pair["afterXYZ"]:
        raise ValueError("stationary comparison requires identical XYZ observations")
    mesh, digest = read_mesh(floor, mesh_sha256)
    return dict(schema="rr2.stationary-terrain/1", status="candidate-only",
                verification=pair["verification"], sources=pair["sourceReports"],
                identity=pair["identity"], unitKey=pair["unitKey"],
                beforeSampleUtc=pair["beforeSampleUtc"], afterSampleUtc=pair["afterSampleUtc"],
                meshSha256=digest, **compare_sample(xyz, mesh),
                scope="Cached XYZ on the supplied floor only. No world, freshness or clearance proof.",
                STOP=True, navigationQualified=False, executionEligible=False,
                inputSent=False, focusChanged=False, worldCollisionVerified=False)


def compare_sample(xyz, mesh, *, allow_shared=False):
    """Evaluate one observation against the explicit single-level floor."""
    point = [xyz[axis] for axis in "xyz"]
    # The zero-length leg gives the point's actual support face and slope.
    support = profile([point, point], mesh, offset=OFFSET, slope_adjusted=True)
    face = support["sections"][0]["face"]
    slope = support["maxSlopeDegrees"]
    predicted = support["pointsXYZ"][0][1]
    residual = xyz["y"] - predicted
    faces = _disk_support(mesh, face, xyz["x"], xyz["z"])
    single = len(faces) == 1
    # The slope correction is constant on one plane. Horizontal perturbation
    # of the fixed observation can change floor Y by r * |gradient|.
    variation = float(RADIUS) * math.tan(math.radians(slope)) if single else None
    worst = abs(residual) + variation if single else None
    extra = {}
    if allow_shared and len(faces) >= 2:
        # Each plane extension covers more than the portion it supports.
        # Keep the nominal support from profile() and bound each independently.
        bounds = [_plane_disk_bound(point, mesh[index]) for index in faces]
        worst = max(bounds)
        extra.update(sharedEdgeFaces=list(faces), sharedEdgeBoundsY=bounds)
        if len(faces) > 2:
            extra["sharedVertex"] = True
    return dict(observedXYZ=xyz, face=face, slopeDegrees=slope, footOffset=OFFSET, **extra,
                floorY=xyz["y"]-support["minFootDelta"], observedAboveFloor=support["minFootDelta"],
                predictedY=predicted, residualY=residual, historicalReference=REFERENCE,
                withinReference=abs(residual) <= REFERENCE, horizontalRadius=float(RADIUS),
                singleFaceDisk=single, maxFloorVariationY=variation, worstAbsoluteResidualY=worst,
                diskWithinReference=None if worst is None else worst <= REFERENCE)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path, help="manual-motion.json with both original source files")
    parser.add_argument("floor", type=Path, help="single-level triangulated OBJ")
    parser.add_argument("--mesh-sha256", required=True)
    args = parser.parse_args(argv)
    try:
        result = compare(args.report, args.floor, args.mesh_sha256)
        print(json.dumps(result, allow_nan=False, indent=2))
    except (OSError, ValueError, KeyError, TypeError, AttributeError, OverflowError, RecursionError) as exc:
        print(f"Invalid terrain comparison: {exc}", file=sys.stderr)
        return 2
    return 0 if result["diskWithinReference"] is True else 1


if __name__ == "__main__":
    raise SystemExit(main())
