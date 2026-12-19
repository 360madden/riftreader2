"""Compare a saved stationary RR2 position pair with one explicit Y-up floor.

This is an offline consistency check. Matching cached coordinates do not
establish live freshness, world identity, collision safety or movement authority.
"""
from __future__ import annotations

import argparse
from fractions import Fraction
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


def _single_face_disk(mesh, selected, x, z):
    """Sufficient proof on parsed coordinates. Decline near seams or stacked floors."""
    x, z = Fraction(x), Fraction(z)
    for index, triangle in enumerate(mesh):
        xs, _, zs = zip(*triangle)
        if min(xs) > x+RADIUS or max(xs) < x-RADIUS or min(zs) > z+RADIUS or max(zs) < z-RADIUS:
            continue
        a, b, c = map(_point, triangle)
        area = (b[0]-a[0])*(c[2]-a[2]) - (b[2]-a[2])*(c[0]-a[0])
        if not area:
            continue  # Vertical faces provide no floor support.
        # Cross / edge length is signed distance to the supporting line.
        # Demand strict containment for the winner and a separating edge
        # for every competing triangle. A tie leaves sensitivity unknown.
        for p, q in ((a, b), (b, c), (c, a)):
            dx, dz = q[0]-p[0], q[2]-p[2]
            cross = dx*(z-p[2]) - dz*(x-p[0])
            outside = cross*area < 0
            beyond = cross**2 > RADIUS**2 * (dx**2 + dz**2)
            if index == selected and (outside or not beyond):
                return False
            if outside and beyond:
                break
        else:
            if index != selected:
                return False
    return True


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


def compare_sample(xyz, mesh):
    """Evaluate one observation against the explicit single-level floor."""
    point = [xyz[axis] for axis in "xyz"]
    # The zero-length leg gives the point's actual support face and slope.
    support = profile([point, point], mesh, offset=OFFSET, slope_adjusted=True)
    face = support["sections"][0]["face"]
    slope = support["maxSlopeDegrees"]
    predicted = support["pointsXYZ"][0][1]
    residual = xyz["y"] - predicted
    single = _single_face_disk(mesh, face, xyz["x"], xyz["z"])
    # The slope correction is constant on one plane. Horizontal perturbation
    # of the fixed observation can change floor Y by r * |gradient|.
    variation = float(RADIUS) * math.tan(math.radians(slope)) if single else None
    worst = abs(residual) + variation if single else None
    return dict(observedXYZ=xyz, face=face, slopeDegrees=slope, footOffset=OFFSET,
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
