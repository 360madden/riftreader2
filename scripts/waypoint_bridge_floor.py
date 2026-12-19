"""Offline XZ coverage and grade of the higher of two supplied floor sheets.

The caller owns the floor/deck partition. This proves no obstacle clearance,
physical contact response, player height or movement permission.
"""
from collections import defaultdict
from dataclasses import dataclass
from fractions import Fraction as F
from functools import lru_cache
import math

from scripts.waypoint_buried_faces import _area, _clip
from scripts.waypoint_surface_profile import _point, _span


def _xz(pair):
    if not isinstance(pair, (list, tuple)) or len(pair) != 2:
        raise ValueError("expected an XZ pair")
    x, _, z = _point((pair[0], 0, pair[1]))
    return x, z


def _strip(start, end, width, padding):
    x, z = _xz(start)
    u, v = _xz(end)
    dx, dz = u-x, v-z
    norm = dx*dx + dz*dz
    if (not norm or any(type(a) not in (int, float) or not 0 <= a <= 1e7
                        for a in (width, padding)) or not width):
        raise ValueError("invalid strip geometry")
    # Round sqrt(norm) outward. Work in unnormalized along/across coordinates
    # so no rounding of the direction or either endpoint can shrink the strip.
    scale = 10**12
    n = math.isqrt(int(norm*scale*scale))
    length = F(n + int(n*n < norm*scale*scale), scale)
    w, p = F(width)*length, F(padding)*length
    a, b = dx*x+dz*z, dz*x-dx*z
    planes = [(dx, dz, p-a), (-dx, -dz, a+norm+p),
              (dz, -dx, w-b), (-dz, dx, w+b)]
    return planes, 4*w*(norm+2*p)/norm  # doubled area, as in _area


@dataclass
class _Face:
    index: int
    deck: bool
    xyz: tuple
    polygon: list
    cuts: list
    bounds: tuple
    plane: tuple
    area: F
    covered: F = F(0)
    below: bool = True


def _face(i, deck, triangle, strip):
    if not isinstance(triangle, (tuple, list)) or len(triangle) != 3:
        raise ValueError("expected a floor triangle")
    pts = tuple(map(_point, triangle))
    poly = _clip([(x, z, 1) for x, _, z in pts], strip)
    if not poly:
        return None
    area = _area(poly)
    # A tangent-only face might introduce a higher isolated edge or point.
    if not area:
        raise ValueError("degenerate or tangent strip face")
    (x, y, z), (u, v, w), (a, b, c) = pts
    det = (u-x)*(c-z)-(w-z)*(a-x)
    gx = ((v-y)*(c-z)-(b-y)*(w-z))/det
    gz = ((b-y)*(u-x)-(v-y)*(a-x))/det
    cuts = []
    sign = 1 if det > 0 else -1
    for (i0, _, j0), (i1, _, j1) in zip(pts, pts[1:]+pts[:1]):
        ex, ez = i1-i0, j1-j0
        cuts.append((-sign*ez, sign*ex, sign*(ez*i0-ex*j0)))
    xs, zs, _ = zip(*poly)
    return _Face(i, deck, pts, poly, cuts, (min(xs), max(xs), min(zs), max(zs)),
                 (gx, gz, y-gx*x-gz*z), area)


def _coverage(faces, expected):
    # No interiors may overlap within either sheet. With this established,
    # union area is exactly the sum of all faces minus cross-sheet overlaps.
    total = sum(f.area for f in faces)
    active = []
    for f in sorted(faces, key=lambda a: a.bounds[0]):
        left, _, near, far = f.bounds
        active = [g for g in active if g.bounds[1] > left]
        for g in active:
            if g.bounds[3] <= near or g.bounds[2] >= far:
                continue
            overlap = _clip(f.polygon, g.cuts)
            area = _area(overlap)
            if not area:
                continue
            if f.deck == g.deck:
                raise ValueError("same-layer floor overlap")
            total -= area
            f.covered += area
            g.covered += area
            # Heights are affine on each convex overlap. Ties retain both
            # gradients, including ties confined to a vertex.
            dx, dz, h = (a-b for a, b in zip(f.plane, g.plane))
            delta = [dx*x+dz*z+h for x, z, _ in overlap]
            f.below &= max(delta) < 0
            g.below &= min(delta) > 0
        active.append(f)
    if total != expected:
        raise ValueError("gap in strip coverage")


def _boundary(faces, strip):
    # Matched XYZ edges continue at exactly the same height. Every interior
    # unmatched edge must be strictly below a continuous higher cover. Requiring
    # strict burial prevents two coincident ledges from certifying each other.
    edges = defaultdict(list)
    for f in faces:
        for a, b in zip(f.xyz, f.xyz[1:]+f.xyz[:1]):
            edges[f.deck, tuple(sorted((a, b)))].append(f.index)
    minimum = None
    for (deck, (a, b)), indices in edges.items():
        if len(indices) == 2:
            continue
        lo, hi = F(0), F(1)
        for x, z, k in strip:
            u, v = (x*p[0]+z*p[2]+k for p in (a, b))
            if max(u, v) <= 0:  # exterior or along the strip boundary
                hi = F(0)
                break
            if u < v:
                lo = max(lo, u/(u-v))
            if u > v:
                hi = min(hi, u/(u-v))
        if lo >= hi:
            continue
        spans = []
        for f in faces:
            left, right, near, far = f.bounds
            if (deck == f.deck or left > max(a[0], b[0]) or right < min(a[0], b[0])
                    or near > max(a[2], b[2]) or far < min(a[2], b[2])):
                continue
            hit = _span(a, b, f.xyz, f.index)
            if hit is None:
                continue
            start, end = max(lo, hit[0]), min(hi, hit[1])
            if start >= end:
                continue
            gap = min(hit[2]-a[1]+t*(hit[3]-b[1]+a[1]) for t in (start, end))
            if gap > 0:
                spans.append((start, end, gap))
        for start, end, gap in sorted(spans):
            if start <= lo < end:
                lo = end
                minimum = gap if minimum is None else min(minimum, gap)
        if lo < hi:
            raise ValueError("uncovered step at floor boundary")
    return math.nextafter(float(minimum), 0.) if minimum is not None else None


def _prove_strip(floors, deck_indices, origin_xz, end_xz, width, padding):
    if not isinstance(floors, (list, tuple)) or not floors or not isinstance(
            deck_indices, (list, tuple, set, frozenset, range)):
        raise ValueError("expected floors and deck indices")
    if (any(type(i) is not int or not 0 <= i < len(floors) for i in deck_indices)
            or len(set(deck_indices)) != len(deck_indices)):
        raise ValueError("invalid deck indices")
    deck = set(deck_indices)
    strip, expected = _strip(origin_xz, end_xz, width, padding)
    faces = [f for i, triangle in enumerate(floors)
             if (f := _face(i, i in deck, triangle, strip)) is not None]
    _coverage(faces, expected)
    burial = _boundary(faces, strip)
    hidden = [f.index for f in faces if f.below and f.covered == f.area]
    excluded = set(hidden)
    visible = [f for f in faces if f.index not in excluded]
    grade2 = max(f.plane[0]**2 + f.plane[1]**2 for f in visible)
    if 3*grade2 > 1:
        raise ValueError("upper floor exceeds 30 degree grade")
    slope = math.sqrt(grade2)+1e-7
    report = dict(maximumSlope=slope, maximumDegrees=math.degrees(math.atan(slope)),
                  terrainFaces=[f.index for f in faces if not f.deck],
                  deckFaces=[f.index for f in faces if f.deck],
                  hidden=hidden, minimumBoundaryBurial=burial)
    return report, strip, visible, grade2


def strip_grade(floors, deck_indices, origin_xz, end_xz, *, width=1.011, padding=1.751):
    """Bound the continuous upper floor over a closed padded rectangle.

    Width is lateral reach on each side. All returned indices address floors.
    Hidden faces are strictly buried throughout their intersection with the
    strip. Unresolvable geometry raises ValueError. No action is authorized.
    """
    return _prove_strip(floors, deck_indices, origin_xz, end_xz, width, padding)[0]


def _sqrt_bounds(value):
    # Inputs are <= 4/3, so the two binary-grid endpoints are exact doubles.
    scale = 1 << 52
    scaled = value * scale**2
    n = math.isqrt(int(scaled))
    return n/scale, (n + int(n*n < scaled))/scale


def _disk_face(face, radius):
    # Expand the clipped XZ box before converting to float, outward on
    # both sides. The broad phase must retain point and edge tangencies.
    bounds = tuple(math.nextafter(float(b+s*radius), s*math.inf)
                   for b, s in zip(face.bounds, (-1, 1, -1, 1)))
    gx, gz, _ = face.plane
    slope2 = gx*gx+gz*gz
    low, high = _sqrt_bounds(1+slope2)
    return bounds, face, ((low-1)/2, (high-1)/2, _sqrt_bounds(slope2)[1])


def strip_projection(floors, deck_indices, origin_xz, end_xz, *, radial, width=1.011, padding=1.751):
    """Return strip_grade and a cached disk(x, z) query on that same proof.

    The query returns the unlifted upper height at the center (rounded to
    nearest float), lower and upper .50 planner lifts and maximum slope over
    the closed disk. Retain the caller's numeric guard for height arithmetic.
    This does not estimate a physical contact response.
    """
    if type(radial) not in (int, float) or not 0 <= radial <= 1e7:
        raise ValueError("invalid disk radius")
    report, strip, visible, grade2 = _prove_strip(floors, deck_indices, origin_xz, end_xz, width, padding)
    radius = F(radial)
    faces = [_disk_face(face, radius) for face in visible]
    limits = [(a, b, k, (a*a+b*b)*radius**2) for a, b, k in strip]
    radius2 = radius**2
    delta2 = 4*grade2*radius2

    @lru_cache(maxsize=4096, typed=True)
    def disk(x, z):
        u, v = _xz((x, z))
        for a, b, k, limit in limits:
            d = a*u+b*v+k
            if d < 0 or d*d < limit:
                raise ValueError("disk outside proved strip")
        top, cover, candidates = None, None, []
        for (left, right, near, far), face, bounds in faces:
            if not (left <= x <= right and near <= z <= far):
                continue
            gx, gz, h = face.plane
            y = gx*u+gz*v+h
            candidates.append((y, face, bounds))
            if (top is None or y > top) and all(a*u+b*v+k >= 0 for a, b, k in face.cuts):
                top, cover = y, face
        if top is None:
            raise ValueError("unsupported disk center")
        # A face visible anywhere in the disk meets the continuous upper
        # floor there. Each can change by at most maximumSlope * radius on
        # the chord to the center. Extended planes serve only this exclusion,
        # never the raw height. Retain equality and every possible tie.
        possible = [(y, face, bounds) for y, face, bounds in candidates if (y-top)**2 <= delta2]
        # Only if the center's triangle covers the entire closed disk can its
        # plane serve as a lower bound for the upper floor throughout. For
        # each lower candidate, the most it can gain on that plane is radius
        # times the norm of the gradient difference. Keep exact tangencies.
        if any(y < top for y, _, _ in possible) and all(
                (a*u+b*v+k)**2 >= (a*a+b*b)*radius2 for a, b, k in cover.cuts):
            gx, gz, _ = cover.plane
            possible = [(y, face, bounds) for y, face, bounds in possible
                        if y >= top or (top-y)**2 <= radius2*((gx-face.plane[0])**2+(gz-face.plane[1])**2)]
        lows, highs, slopes = zip(*(bounds for _, _, bounds in possible))
        return float(top), min(lows), max(highs), max(slopes)

    return report, disk
