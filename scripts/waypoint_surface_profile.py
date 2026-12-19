"""Offline Y-up floor alignment on an explicit single-layer triangle selection.

Input is a bare XYZ polyline. The caller supplies the terrain and supporting
structure faces for this level only. Roofs, overpasses and walls must not be
silently treated as this floor. Work in the supplied frame, without estimating
an XZ transform or granting movement authority.
"""
from __future__ import annotations

import argparse
from fractions import Fraction
from itertools import combinations, pairwise
import json
import math
from pathlib import Path
import sys

if __package__:
    from .verify_navigation_sweep import read_mesh
    from .waypoint_navigation_candidate import _read_document, MAX_CANDIDATE_BYTES
else:
    from verify_navigation_sweep import read_mesh
    from waypoint_navigation_candidate import _read_document, MAX_CANDIDATE_BYTES


def _point(v):
    if not isinstance(v, (list, tuple)) or len(v) != 3 or any(
            type(x) not in (float, int) or not -1e7 <= x <= 1e7 for x in v):
        raise ValueError("expected bounded XYZ")
    return tuple(map(Fraction, v))


def _span(a, b, face, index):
    # Barycentric weights are affine along the leg. Intersect their three
    # nonnegative intervals exactly, including travel along a shared edge.
    (x, y, z), (u, v, w), (l, m, n) = face
    ux, uz, lx, lz = u-x, w-z, l-x, n-z
    det = ux*lz - uz*lx
    if not det:
        return None  # no projected floor area

    def weights(point):
        dx, dz = point[0]-x, point[2]-z
        s, t = (dx*lz - dz*lx)/det, (dz*ux - dx*uz)/det
        return 1-s-t, s, t

    def height(weights):
        return sum(weight * p[1] for weight, p in zip(weights, face))

    start, end = weights(a), weights(b)
    lo, hi = Fraction(0), Fraction(1)
    for p, q in zip(start, end):
        if max(p, q) < 0:
            return None
        if p < 0:
            lo = max(lo, p/(p-q))
        elif q < 0:
            hi = min(hi, p/(p-q))
    if lo > hi:
        return None
    gy = ((v-y)*lz - (m-y)*uz)/det
    gz = ((m-y)*ux - (v-y)*lx)/det
    h = height(start)
    return lo, hi, h, height(end)-h, index, gy*gy + gz*gz


def _upper(spans, leg):
    # Two overlapping supports may exchange height order inside a triangle,
    # e.g. where the stair ramp first emerges through terrain.
    breaks = {Fraction(0), Fraction(1)}
    intervals, touches = [], {}
    for span in spans:
        lo, hi = span[:2]
        if lo == hi:
            touches.setdefault(lo, []).append(span)
        else:
            intervals.append(span)
            breaks.update((lo, hi))

    # A corner touched at one parameter can project above both adjacent
    # supports. Keep that single height, never a dip to a lower tangent.
    peaks = {}
    for t, contacts in touches.items():
        top = max(contacts, key=lambda s: (s[2]+s[3]*t, s[5]))
        height = top[2]+top[3]*t
        if all(height > s[2]+s[3]*t for s in intervals if s[0] <= t <= s[1]):
            peaks[t] = top
            breaks.add(t)

    for lo, hi in pairwise(sorted(breaks)):
        active = [s for s in intervals if s[0] <= lo and s[1] >= hi]
        if not active:
            raise ValueError(f"unsupported floor on segment {leg} at {float(lo):.12g}..{float(hi):.12g}")
        if len(active) > 32:
            raise ValueError("too many overlapping floor faces")
        if lo in peaks:
            yield lo, lo, peaks[lo]
        cuts = {lo, hi}
        for a, b in combinations(active, 2):
            if a[3] != b[3]:
                cross = (b[2]-a[2])/(a[3]-b[3])
                if lo < cross < hi:
                    cuts.add(cross)
        for start, end in pairwise(sorted(cuts)):
            mid = (start+end)/2
            winner = max(active, key=lambda s: (s[2]+s[3]*mid, s[5]))
            yield start, end, winner
    if 1 in peaks:
        yield Fraction(1), Fraction(1), peaks[1]


def _slope_degrees(gradient2):
    # A thin projected face can have a squared slope too large for a float.
    if gradient2 > 1:
        return 90 - math.degrees(math.atan(math.sqrt(1 / gradient2)))
    return math.degrees(math.atan(math.sqrt(gradient2)))


def _prepare_floor(triangles, offset):
    if not triangles or len(triangles) > 2_000_000:
        raise ValueError("expected a bounded floor mesh")
    if type(offset) not in (float, int) or not 0 <= offset <= 1:
        raise ValueError("expected foot offset in [0, 1]")
    faces = []
    for i, triangle in enumerate(triangles):
        if len(triangle) != 3:
            raise ValueError("expected triangle")
        face = [_point(p) for p in triangle]
        x, _, z = zip(*triangle)
        faces.append((min(x), max(x), min(z), max(z), i, face))
    return faces


def _foot_height(base, offset, gradient2, slope_adjusted):
    y = float(base + Fraction(offset))
    if slope_adjusted:
        y += .5 * (math.sqrt(1 + gradient2) - 1)
        if not -1e7 <= y <= 1e7:
            raise ValueError("slope model exceeds coordinate bounds")
    return y


def floor_sampler(triangles, *, offset, slope_adjusted=False):
    """Prepare a point query for offline controller feedback on a single level.

    Choose the upper surface before applying any lift. At shared heights,
    use the steeper face, as in the interval profile. Never extrapolate
    across missing terrain. This query alone cannot validate travel
    between reads. Use profile() on the full XZ trace for that.
    """
    faces = _prepare_floor(triangles, offset)

    def sample(x, z):
        point = _point((x, 0, z))
        top = None
        for left, right, near, far, index, face in faces:
            if left <= x <= right and near <= z <= far:
                span = _span(point, point, face, index)
                if span is not None:
                    candidate = (span[2], span[5])
                    if top is None or candidate > top:
                        top = candidate
        if top is None:
            raise ValueError("unsupported floor at feedback position")
        return _foot_height(top[0], offset, top[1], slope_adjusted)

    return sample


def profile(points, triangles, *, offset, slope_adjusted=False):
    """Report original Y residuals separately from a simulated foot path.

    On a plane of gradient g, a radius .50 sphere needs its center
    .50 * sqrt(1 + |g|^2) above that plane along world Y. For the optional
    model, keep the higher of the two requirements where slopes meet.
    Neither reconstruction establishes the actual player's height.
    """
    if (not isinstance(points, (tuple, list)) or len(points) < 2 or not triangles
            or (len(points)-1)*len(triangles) > 2_000_000):
        raise ValueError("expected 1..2000000 segment/face pairs")
    pts = [_point(p) for p in points]
    faces = _prepare_floor(triangles, offset)

    out, sections = [], []
    residual_min, residual_max = math.inf, -math.inf
    worst_jump = worst_slope = 0
    last_xz = None
    previous = None
    for leg, (a, b) in enumerate(pairwise(pts)):
        x0, x1 = sorted((points[leg][0], points[leg+1][0]))
        z0, z1 = sorted((points[leg][2], points[leg+1][2]))
        spans = []
        for left, right, near, far, i, face in faces:
            if right < x0 or left > x1 or far < z0 or near > z1:
                continue
            hit = _span(a, b, face, i)
            if hit:
                spans.append(hit)
        if len(spans) > 1024:
            raise ValueError("split long floor queries into shorter legs")
        for lo, hi, (_, _, base, rise, i, gradient2) in _upper(spans, leg):
            if len(sections) >= 50_000:
                raise ValueError("too many floor intervals")
            jump = abs(base+lo*rise-previous) if previous is not None else 0
            worst_jump = max(worst_jump, jump)
            worst_slope = max(worst_slope, gradient2)
            sections.append(dict(segment=leg, face=i, start=float(lo), end=float(hi),
                                 jump=float(jump)))
            if slope_adjusted and jump:
                raise ValueError("slope model requires continuous support")
            for t in (lo, hi):
                x, y, z = (s+t*(e-s) for s, e in zip(a, b))
                previous = base+rise*t
                residual_min = min(residual_min, y-previous)
                residual_max = max(residual_max, y-previous)
                foot = [float(x), _foot_height(previous, offset, gradient2, slope_adjusted), float(z)]
                if slope_adjusted:
                    # Only an exact shared boundary can coalesce. A short
                    # exposed interval still contributes both endpoints.
                    if last_xz == (x, z):
                        out[-1][1] = max(out[-1][1], foot[1])
                        continue
                    last_xz = (x, z)
                if not out or out[-1] != foot:
                    out.append(foot)

    # A resolved step still appears explicitly. Never promote a step, steep
    # incline or even a perfectly continuous profile to a traversable route.
    return dict(schema="rr2.floor-profile/1", footOffset=offset, sections=sections,
                slopeAdjusted=slope_adjusted,
                maxJump=float(worst_jump), maxSlopeDegrees=_slope_degrees(worst_slope),
                minFootDelta=float(residual_min), maxFootDelta=float(residual_max),
                pointsXYZ=out, simulationOnly=True, inputSent=False, executionEligible=False,
                navigationQualified=False, STOP=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path, help="XYZ JSON array in source coordinates")
    parser.add_argument("floor", type=Path, help="triangular OBJ for one explicit floor layer")
    parser.add_argument("--mesh-sha256", required=True)
    parser.add_argument("--offset", type=float, required=True)
    parser.add_argument("--slope-adjusted", action="store_true",
                        help="simulate a 0.50 radius foot on continuous inclined surfaces")
    args = parser.parse_args(argv)
    try:
        points, digest = _read_document(args.path, MAX_CANDIDATE_BYTES)
        mesh, mesh_hash = read_mesh(args.floor, args.mesh_sha256)
        report = profile(points, mesh, offset=args.offset, slope_adjusted=args.slope_adjusted)
    except (OSError, ValueError, OverflowError, RecursionError) as exc:
        print(f"Invalid floor profile: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(dict(report, pathSha256=digest, geometrySha256=mesh_hash), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
