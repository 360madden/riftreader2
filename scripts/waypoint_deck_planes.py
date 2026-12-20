"""Piecewise affine upper bounds for an upright capsule over finite deck faces.

These are simulated minimum heights, independent of recorded heights or
controller paths. A caller still has to handle the free proposal, terrain,
other obstacles, rounded output and the complete swept path.
"""
from fractions import Fraction as F
from functools import lru_cache
import math

from scripts.verify_navigation_sweep import _cross, _sub
from scripts.waypoint_surface_profile import _point


def _up(q):
    value = float(q)
    return math.nextafter(value, math.inf) if value < q else value


def _root(q):
    """Upper bound a nonnegative square root on a binary grid."""
    n, d = q.numerator << 128, q.denominator
    k = math.isqrt(n // d)
    return F(k + (k*k*d < n), 1 << 64)


def _face(triangle):
    a, b, c = map(_point, triangle)
    x, y, z = _cross(_sub(b, a), _sub(c, a))
    if not y or 3*(x*x+z*z) > y*y:
        raise ValueError("invalid deck plane grade")
    return (a, b, c), (-x/y, -z/y)


def _directions(face, gradient, grade2):
    # Start with the face itself. For each edge retain the slope along it
    # and try zero perpendicular slope (the least possible norm) as well
    # as both perpendicular directions out to the steepest deck grade.
    # The actual floating gradients are used in the exact support calculation.
    yield tuple(map(float, gradient))
    for p, q in zip(face, face[1:]+face[:1]):
        dx, dy, dz = _sub(p, q)
        length2 = dx*dx+dz*dz
        normal = math.sqrt(float(grade2-dy*dy/length2))
        ux = math.copysign(math.sqrt(float(dx*dx/length2)), dx)
        uz = math.copysign(math.sqrt(float(dz*dz/length2)), dz)
        for d in (normal, -normal, 0.):
            yield float(dy*dx/length2)+d*uz, float(dy*dz/length2)-d*ux


def _plane(face, gradient, reach, radial, round_y, radius):
    # Every finite point q of this face obeys q.y <= g·q.xz + h.
    # Support of a ball of radius reach along (-g, 1) adds reach*|(g, 1)|.
    # The horizontal disk contributes radial*|g| independently.
    gx, gz = map(F, gradient)
    h = max(y-gx*x-gz*z for x, y, z in face)
    m2 = gx*gx+gz*gz
    return (*gradient, _up(h + reach*_root(1+m2) + radial*_root(m2) + round_y - radius))


def _at(plane, x, z):
    # Round each fused multiply-add upward, even for large cancelling terms.
    gx, gz, h = plane
    b = math.nextafter(math.fma(gz, z, h), math.inf)
    return math.nextafter(math.fma(gx, x, b), math.inf)


def _prune(planes, left, right, near, far):
    # For each face bound its minimum from both sides over the WHOLE
    # rectangle. The rounded evaluations are monotone in each coordinate.
    # Thus these bounds also cover linear interpolation of endpoint values.
    bounds = []
    for face in planes:
        lower = min(_at(p, left if p[0] >= 0 else right, near if p[1] >= 0 else far) for p in face)
        upper = min(_at(p, right if p[0] >= 0 else left, far if p[1] >= 0 else near) for p in face)
        bounds.append((lower, upper, face))
    floor = max(row[0] for row in bounds)
    return tuple(face for _, upper, face in bounds if upper >= floor)


def _merge(a, b, lower):
    """Merge two profiles. Each piece holds its end t and a line on [0, 1]."""
    result = []

    def append(t, line):
        if result and result[-1][1] == line:
            result.pop()
        result.append((t, line))

    i = j = start = 0
    while start < 1:
        ta, p = a[i]
        tb, q = b[j]
        end = min(ta, tb)
        u, v = p[0]-q[0], p[1]-q[1]
        # Signs are exact integers, including crossings arbitrarily close
        # to either end of the current overlap.
        first = u*start.denominator+(v-u)*start.numerator
        last = u*end.denominator+(v-u)*end.numerator
        if first*last < 0:
            append(F(u, u-v), p if (first < 0) == lower else q)
        append(end, p if ((last or first) < 0) == lower else q)
        i += ta == end
        j += tb == end
        start = end
    return result


def _combine(profiles, lower):
    while len(profiles) > 1:
        paired = [_merge(a, b, lower) for a, b in zip(profiles[::2], profiles[1::2])]
        if len(profiles) % 2:
            paired.append(profiles[-1])
        profiles = paired
    return profiles[0]


def height_knots(groups):
    """Return the upper profile of grouped affine heights on [0, 1].

    Each nonempty group contains (y0, y1) pairs already rounded by the
    caller. Take the minimum within each group, then the maximum over
    groups. Return a tuple of increasing (time, height) knots.
    """
    groups = [[(a, b) for a, b in group] for group in groups]
    if (not groups or not all(groups)
            or any(type(y) not in (int, float) or not math.isfinite(y)
                   for group in groups for pair in group for y in pair)):
        raise ValueError("expected finite affine height groups")
    return _knots(groups)


def _knots(groups):
    # Discard a line only if another line of that face is lower at both ends.
    # Conversely a face minimum is concave, hence bounded below by the
    # chord between its endpoint minima. Use one such chord for pruning.
    hulls = []
    for lines in groups:
        keep = []
        for pair in sorted(lines):
            if not keep or pair[1] < keep[-1][1]:
                keep.append(pair)
        hulls.append(keep)
    best = max(hulls, key=lambda h: h[0][0]+h[-1][1])
    lo, hi = best[0][0], best[-1][1]
    active = [h for h in hulls if h is best or not any(a <= lo and b <= hi for a, b in h)]
    if len(active) == len(best) == 1:
        return ((0., lo), (1., hi))

    # Convert the surviving binary64 values to a common integer grid.
    scale = max(y.as_integer_ratio()[1] for h in active for pair in h for y in pair)

    def integer(y):
        n, d = y.as_integer_ratio()
        return n*(scale//d)

    profiles = [_combine([[(1, (integer(a), integer(b)))] for a, b in h], True) for h in active]
    pieces = _combine(profiles, False)
    speed = max(abs(v-u) for _, (u, v) in pieces)
    result = [(0., pieces[0][1][0]/scale)]
    for t, (u, v) in pieces:
        # Mapping exact times to rounded times displaces the interpolated
        # argument by at most the interpolation of endpoint displacements.
        # The maximum absolute slope pays for that change, including when
        # several distinct rational knots round to the same binary64 time.
        stamp = float(t)
        if t == 1:
            y = v/scale
        else:
            y = _up((u+(v-u)*t + speed*abs(F(stamp)-t))/scale)
        if stamp == result[-1][0]:
            y = max(y, result.pop()[1])
        result.append((stamp, y))
    return tuple(result)


def _xz(x, z):
    if any(type(v) not in (int, float) or not -1e7 <= v <= 1e7 for v in (x, z)):
        raise ValueError("invalid deck coordinates")
    return float(x), float(z)


class DeckPlanes:
    """Bound each triangle by its lowest supporting plane, then take the highest face.

    reach is the lower-sphere radius plus shell and reserve. radial and
    round_y are independent horizontal and vertical uncertainties at the
    resolved position. Input triangles retain their original order.
    """
    def __init__(self, deck, *, reach, radial, round_y, radius):
        params = reach, radial, round_y, radius
        if (not deck or any(type(v) not in (int, float) or not 0 <= v <= 1e7 for v in params)
                or not 0 < radius <= reach):
            raise ValueError("invalid deck support parameters")
        faces = [_face(f) for f in deck]
        grade2 = max(x*x+z*z for _, (x, z) in faces)
        limits = tuple(map(F, params))
        self.planes = tuple(tuple(_plane(f, g, *limits) for g in dict.fromkeys(_directions(f, grad, grade2)))
                            for f, grad in faces)
        # Reuse repeated cells and endpoints within this one model only.
        self._region = lru_cache(maxsize=4096)(lambda *box: _prune(self.planes, *box))
        self._sample = lru_cache(maxsize=8192)(self._minimum)
        self._path = lru_cache(maxsize=8192)(self._profile)

    def _minimum(self, x, z):
        a, b = math.floor(x), math.floor(z)
        faces = self._region(a, a+1, b, b+1)
        return max(min(_at(p, x, z) for p in face) for face in faces)

    def minimum(self, x, z):
        """An upper bound on the necessary support at a single XZ."""
        return self._sample(*_xz(x, z))

    def _profile(self, x, z, u, w):
        faces = self._region(math.floor(min(x, u)), math.floor(max(x, u))+1,
                             math.floor(min(z, w)), math.floor(max(z, w))+1)
        return _knots([[(_at(p, x, z), _at(p, u, w)) for p in face] for face in faces])

    def profile(self, a, b):
        """Return (fraction, height) knots covering the entire XZ chord. Ignore input Y."""
        if len(a) != 3 or len(b) != 3:
            raise ValueError("expected deck XYZ endpoints")
        return list(self._path(*_xz(a[0], a[2]), *_xz(b[0], b[2])))
