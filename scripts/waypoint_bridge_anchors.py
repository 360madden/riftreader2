"""Conditional radius limits for point-only placements on an offline bridge strip."""
import math

from scripts.waypoint_bridge_transition import OBSTACLE_SHELL
from scripts.waypoint_local_corridor import GUARD, MARGIN, RADIAL
from scripts.waypoint_navigation_candidate import _finite_number


_TRACKS = (337, 338, 339, 340, 341, 367, 368)


def anchor_radii(rows, corners, low, high, *, tested=()):
    """Bound an additional isotropic radius, strictly excluding the reported limit.

    Use the already padded strip and tall vertical envelope. Only separate the
    seven Watch motion placements when their entire set was checked on this strip.
    Their render bounds and this calculation cannot establish physical extents.
    """
    if (len(corners) != 4 or any(len(p) != 2 or not all(map(_finite_number, p)) for p in corners)
            or not all(map(_finite_number, (low, high))) or low > high):
        raise ValueError("invalid bridge anchor envelope")
    x, z = corners[0]
    dx, dz = corners[2][0]-x, corners[2][1]-z
    length = math.hypot(dx, dz)
    if not math.isfinite(length) or length <= GUARD:
        raise ValueError("degenerate bridge strip")
    sx, sz = dx/length, dz/length

    def project(u, w):
        return (u-x)*sx+(w-z)*sz, (u-x)*sz-(w-z)*sx

    # Distance to the whole oriented rectangle, including the padded ends.
    along, cross = zip(*(project(*p) for p in corners))
    left, right, near, far = min(along), max(along), min(cross), max(cross)
    complete = set(tested) == {f"motion{n}" for n in _TRACKS}
    tracked = {f"world_7168_2816.cdr|{n}" for n in _TRACKS} if complete else set()
    total = skipped = 0
    best = math.inf
    for kind, key, (p, q), margin in rows:
        if p != q:
            continue
        total += 1
        if kind == "watch-no-7318" and key in tracked:
            tracked.remove(key)
            skipped += 1
            continue
        u, y, w = p
        if not all(map(_finite_number, (u, y, w, margin))) or margin < 0:
            raise ValueError("invalid bridge point placement")
        a, b = project(u, w)
        distance = math.hypot(max(left-a, a-right, 0.), max(near-b, b-far, 0.))
        # As in the course obstacle check, either axis can separate the bodies.
        gap = max(distance-.50-RADIAL, low-y, y-high)-max(OBSTACLE_SHELL, margin)-GUARD
        if gap < best:
            best, closest, identity = gap, kind, key
    if tracked or not math.isfinite(best):
        raise ValueError("incomplete bridge point inventory")
    return dict(pointPlacements=total, motionPlacements=skipped, remainingPlacements=total-skipped,
                closestKind=closest, closestId=identity, gap=best, radiusExclusive=best-MARGIN,
                marginRequired=MARGIN, anchorExtentsVerified=False)
