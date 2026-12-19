"""Offline upper bound on a hypothetical vertical support response.

Keep the original surface sweep. Only test whether the *same* uncertain capsule
can clear a specified shell by moving upward on geometrically connected floor
faces. No input, controller update or runtime collision classification.
"""
from __future__ import annotations

import math

if __package__:
    from .verify_navigation_sweep import _cross, _sub
    from .waypoint_surface_profile import floor_sampler, profile
    from .waypoint_terrain_clearance import support_roles, sweep_track
else:
    from verify_navigation_sweep import _cross, _sub
    from waypoint_surface_profile import floor_sampler, profile
    from waypoint_terrain_clearance import support_roles, sweep_track


def _under_cap(points, faces, radial, vertical, shell):
    """Prove upward motion cannot decrease distance to a possible contact.

    For each segment expand its XZ box by the full shell, capsule radius and
    radial uncertainty. Bound each overlapping plane on the intersection of
    the two XZ boxes. Every point capable of contact must be strictly below
    the lowest possible bottom sphere center. Work on an exact integer grid.
    """
    values = [radial, vertical, shell]
    for vertex in points:
        values.extend(vertex)
    for face in faces:
        for vertex in face:
            values.extend(vertex)
    scale = math.lcm(100_000_000, *(v.as_integer_ratio()[1] for v in values))

    def scaled(v):
        n, d = v.as_integer_ratio()
        return n * (scale // d)

    def xyz(v):
        return tuple(map(scaled, v))

    planes = []
    for face in faces:
        a, b, c = map(xyz, face)
        nx, ny, nz = _cross(_sub(b, a), _sub(c, a))
        if ny == 0 or 3*(nx*nx + nz*nz) > ny*ny:
            return False
        if ny < 0:
            nx, ny, nz = -nx, -ny, -nz
        xs, _, zs = zip(a, b, c)
        planes.append((min(xs), max(xs), min(zs), max(zs), a, nx, ny, nz))
    guard = scale // 100_000_000
    extent = scale//2 + scaled(radial) + scaled(shell) + guard
    path = list(map(xyz, points))
    for (x, y, z), (u, v, w) in zip(path, path[1:]):
        x0, x1 = min(x, u)-extent, max(x, u)+extent
        z0, z1 = min(z, w)-extent, max(z, w)+extent
        bottom = min(y, v) + scale//2 - scaled(vertical) - guard
        for left, right, near, far, (ax, ay, az), nx, ny, nz in planes:
            if right < x0 or left > x1 or far < z0 or near > z1:
                continue
            # Lowest signed distance to the plane is at a box corner.
            cx = max(left, x0) if nx >= 0 else min(right, x1)
            cz = max(near, z0) if nz >= 0 else min(far, z1)
            if nx*(cx-ax) + ny*(bottom-ay) + nz*(cz-az) <= 0:
                return False
    return True


def contact_bound(track, guide, mesh, *, shell, lift, obstacle_shell):
    """Sensitivity test for an archived terrain-feedback simulation only."""
    radial, vertical = guide["horizontal"], guide["vertical"]
    if (guide["offset"] != .06 or guide["slopeAdjusted"] is not True
            or type(lift) not in (int, float) or not 0 < lift <= vertical
            or type(obstacle_shell) not in (int, float) or not shell <= obstacle_shell <= 1):
        raise ValueError("invalid contact model or correction budget")
    floors = [[tuple(v) for v in face] for face in guide["supports"]]
    samples = track["trace"]
    opts = dict(offset=.06, slope_adjusted=True)
    surface = profile(samples, floors, **opts)
    sampler = floor_sampler(floors, **opts)
    points = track["continuousXYZ"]
    if (surface["pointsXYZ"] != points
            or any(abs(sampler(x, z)-y) > 1e-8 for x, y, z in samples)):
        raise ValueError("support reconstruction or original sampled height mismatch")

    # Repeated faces must be shallow and belong to the observed upper floor
    # or a neighbor reachable over opposite sides of an exact XYZ seam.
    repeated, indices = support_roles(floors, mesh, surface, points=samples)
    accepted = set(indices)
    if not accepted:
        raise ValueError("no connected supports in selected mesh")
    supports = [mesh[i] for i in indices]
    others = [face for i, face in enumerate(mesh) if i not in accepted]
    obstacles = others + guide["distinct"]
    if not obstacles:
        raise ValueError("expected separate obstacle geometry")

    # Preserve the uninflated core check at the original heights. No nominal
    # geometry is repaired. The lifted envelope retains the entire error box.
    errors = dict(horizontal_error=radial, height_error=vertical)
    core = sweep_track(points, supports, **errors)
    upward = _under_cap(points, supports, radial, vertical, shell)
    raised = [[x, y+lift, z] for x, y, z in points]
    high = sweep_track(raised, supports, tracking_error=shell, **errors)
    # Cover every partial correction, conservatively adding lift to both
    # signs of the vertical error. Keep the strict .30 separation predicate.
    margin = sweep_track(points, obstacles, horizontal_error=radial,
                         height_error=math.nextafter(vertical+lift, math.inf),
                         tracking_error=obstacle_shell)
    return dict(connectedSupports=len(indices), rejectedDuplicates=len(repeated)-len(indices),
                otherMeshFaces=len(others), suppliedObstacleFaces=len(guide["distinct"]),
                coreGap=core["approximateLowerBound"], contactFromBelow=upward,
                liftedGap=high["approximateLowerBound"], obstacleGap=margin["approximateLowerBound"],
                strictObstacleMarginProved=margin["suppliedSurfaceMarginProved"],
                bounded=core["positiveSeparationProved"] and upward
                and high["positiveSeparationProved"] and margin["suppliedSurfaceMarginProved"])
