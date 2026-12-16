"""Screen offline route segments against closed, Y-up cylinders in map units."""
import math


def _finite(value):
    if not math.isfinite(value):
        raise ValueError("nonfinite exclusion geometry")
    return value


def _vector(values, size):
    if (not isinstance(values, (tuple, list)) or len(values) != size
            or any(type(n) not in (float, int) for n in values)):
        raise ValueError(f"expected {size} numeric coordinates or dimensions")
    try:
        return [_finite(float(n)) for n in values]
    except OverflowError as exc:
        raise ValueError("exclusion geometry out of range") from exc


def normalize_zones(zones):
    """Validate [centerX, centerY, centerZ, radius, halfHeight] records."""
    if not isinstance(zones, (tuple, list)) or len(zones) > 8:
        raise ValueError("expected up to eight exclusion zones")
    result = [_vector(zone, 5) for zone in zones]
    if any(radius <= 0 or height <= 0 for _, _, _, radius, height in result):
        raise ValueError("exclusion radius and half-height must be positive")
    return result


def _vertical_offset(y, center, half_height):
    # The precision of e.g. 20000.3 - 20000 depends on the world coordinates
    # before subtraction. Snap roundoff at a cap without padding the slab.
    offset = _finite(center - y)
    tolerance = 4 * max(math.ulp(y), math.ulp(center), math.ulp(half_height))
    if abs(abs(offset) - half_height) <= tolerance:
        return math.copysign(half_height, offset)
    return offset


def _entry(a, b, zone):
    x, y, z, radius, half_height = zone
    # Clip the segment parameter to the slab between the two end caps.
    # A map crossing on a different floor must remain available.
    low, high = 0.0, 1.0
    py = _vertical_offset(a[1], y, half_height)
    dy = _finite(py - _vertical_offset(b[1], y, half_height))
    if dy:
        t0 = _finite((py - half_height) / dy)
        t1 = _finite((py + half_height) / dy)
        low, high = max(low, min(t0, t1)), min(high, max(t0, t1))
        if low > high:
            return None
    elif abs(py) > half_height:
        return None

    dx, dz = b[0] - a[0], b[2] - a[2]
    length = _finite(math.hypot(dx, dz))
    px, pz = _finite(x - a[0]), _finite(z - a[2])
    # Account for precision lost when subtracting translated XZ coordinates.
    tolerance = 4 * max(math.ulp(v) for v in (x, z, a[0], a[2], b[0], b[2], px, pz, radius))
    # Check the clipped start directly. This includes vertical and stationary
    # segments, and avoids cancellation on departure from the cylinder side.
    if _finite(math.hypot(px - low * dx, pz - low * dz)) - radius <= tolerance:
        return low
    if not length:
        return None

    # Project the center onto the XZ line. The disk cuts out one chord,
    # whose endpoints must overlap the allowed height interval above.
    ux, uz = dx / length, dz / length
    along = _finite(px * ux + pz * uz)
    perpendicular = abs(_finite(px * uz - pz * ux))
    # A tangent can round just outside the radius after subtraction.
    gap = radius - perpendicular
    if gap < -tolerance:
        return None
    half = 0.0 if gap <= tolerance else _finite(math.sqrt(gap) * math.sqrt(radius + perpendicular))
    enter = _finite((along - half) / length)
    leave = _finite((along + half) / length)
    if leave < low or enter > high:
        # On a slope, subtracting translated heights can move the cap
        # fraction just past the disk rim. Check Y at the nearer chord
        # boundary in height units, without widening the horizontal disk.
        rim = leave if leave < low else enter
        if 0 <= rim <= 1:
            height = _finite(a[1] + rim * (b[1] - a[1]))
            if abs(_vertical_offset(height, y, half_height)) <= half_height:
                return rim
        # An isolated contact at the clipped end can round past the interval.
        end_distance = _finite(math.hypot(px - high * dx, pz - high * dz))
        return high if end_distance - radius <= tolerance else None
    return max(enter, low)


def first_intersection(points, zones):
    """Return the first contact along the path. Input order breaks zone ties.

    Segment and zone indices are zero-based. The fraction runs from the
    segment start (0) to its end (1). A single point is a stationary segment.
    """
    zones = normalize_zones(zones)
    if not isinstance(points, (list, tuple)) or not points:
        raise ValueError("nonempty XYZ path required")
    path = [_vector(point, 3) for point in points]
    if len(path) == 1:
        path.append(path[0])
    for index, (a, b) in enumerate(zip(path, path[1:])):
        first = None
        for zone_index, zone in enumerate(zones):
            fraction = _entry(a, b, zone)
            if fraction is not None and (first is None or fraction < first["fraction"]):
                first = {"zoneIndex": zone_index, "segmentIndex": index, "fraction": fraction}
        if first is not None:
            return first
    return None


def detour_probes(start, goal, zone, hit_xyz):
    """Suggest up to two intermediate map queries, left then right in XZ.

    The caller must plan and screen both legs, including their join. The hit
    height locates the relevant floor but does not establish a walkable surface.
    """
    try:
        start, goal = _vector(start, 3), _vector(goal, 3)
        height = _vector(hit_xyz, 3)[1]
        zone, = normalize_zones([zone])
        x, _, z, radius, _ = zone
        dx, dz = goal[0] - start[0], goal[2] - start[2]
        length = _finite(math.hypot(dx, dz))
        if length <= 1e-9 or any(_entry(p, p, zone) is not None for p in (start, goal)):
            return []
        nx, nz = -dz / length, dx / length
        margin = max(.5, radius * .5)
        probes = []
        for sign in (1, -1):
            # Near an edge a fixed offset can cut back through the cylinder.
            # Try a few wider bends without extrapolating a faraway tangent.
            chosen = None
            for scale in (1, 2, 3, 4, 6):
                offset = sign * (radius + scale * margin)
                point = [_finite(x + nx * offset), height, _finite(z + nz * offset)]
                if point in (start, goal) or _entry(point, point, zone) is not None:
                    continue
                if chosen is None:
                    chosen = point  # A curved mesh path may still work here.
                if _entry(start, point, zone) is None and _entry(point, goal, zone) is None:
                    chosen = point
                    break
            if chosen is not None:
                probes.append(chosen)
        return probes
    except ValueError:
        return []
