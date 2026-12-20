"""One-sided support response for the simulated Watch bridge only.

The caller first proves a continuous upper floor over the expanded strips
and separates non-support obstacles. This solves for simulated feet before
sensor errors. It never changes an observation, a guide or a movement gate.
"""
from itertools import combinations, pairwise
import math

from scripts.physical_position_terrain import OFFSET, REFERENCE
from scripts.verify_navigation_sweep import _box, _cross, _sub, player_support_sweep, sweep
from scripts.waypoint_bridge_transition import SHELL
from scripts.waypoint_deck_planes import DeckPlanes, height_knots
from scripts.waypoint_local_corridor import GUARD, RADIAL
from scripts.waypoint_surface_profile import _point, profile


# Enclose both bottom spheres. Reserve a further micron beyond the shell
# for floating construction, the integer sweep and the FCL contact band.
RADIUS = .50
RESERVE = .000001
SAMPLE_TOLERANCE = 1e-9
REACH = RADIUS + SHELL + RESERVE
# Root XYZ is stored as binary32. In the Watch coordinate ranges these
# are half ULPs, including negative values in the same exponent bins.
LIMIT_XYZ = (8192., 1024., 4096.)
ROUNDING_XYZ = tuple(value * 2**-25 for value in LIMIT_XYZ)
ROUNDING_XZ = math.hypot(ROUNDING_XYZ[0], ROUNDING_XYZ[2])
ROUNDING_DISTANCE = math.hypot(*ROUNDING_XYZ)
# Four whole binary32 Y steps at the Watch elevation. This is the smallest
# whole-step stress above the retained West W shortfall (0.00021313343).
# It is additional to rounding and is not a measured bridge response.
HELD_DRIFT_Y = 8*ROUNDING_XYZ[1]


class DeckResponse:
    """Project low proposals onto a continuous, conservative contact surface.

    Let h be the raw upper floor and m its maximum slope. A deck point a
    horizontal distance d from a possible spine is at most h + m*(d+radial)
    high. The maximum of m*d + sqrt(REACH²-d²) is REACH*hypot(1,m).
    The same inequality holds for any plane above all deck vertices. Use
    the lower of these bounds, so the deck releases the feet on either bank.
    The smaller measured cap requires no greater lift, since the required
    height increases with radius. Include binary32 rounding after resolution
    in addition to both original errors. Both capsules get independent sweeps.
    """
    def __init__(self, deck, slopes, *, reach, finite=False, terrain=(), held_drift=False):
        if (not deck or not slopes or type(reach) not in (float, int) or type(finite) is not bool
                or type(held_drift) is not bool or (held_drift and not finite)
                or not REACH+ROUNDING_XZ+GUARD <= reach <= 1
                or any(type(s) not in (float, int) or not 0 <= s < 1/math.sqrt(3) for s in slopes)):
            raise ValueError("invalid deck support coverage")
        # The optional sensitivity case extends the deck shell to the
        # visible bank triangles. Keep the original partition for proof.
        self.terrain = tuple(terrain)
        if self.terrain and not finite:
            raise ValueError("terrain sensitivity requires finite supports")
        self.supports = (*deck, *self.terrain)
        for face in self.supports:
            a, b, c = map(_point, face)
            x, y, z = _cross(_sub(b, a), _sub(c, a))
            if not y or 3*(x*x+z*z) > y*y:
                raise ValueError("invalid deck support face")
        self.deck = deck
        self.slope = m = max(slopes)
        self.low = OFFSET - REFERENCE - m*RADIAL - GUARD
        self.half_band = .25*(math.hypot(1., m)-1) + REFERENCE + m*RADIAL + GUARD
        self.radial = math.nextafter(RADIAL+ROUNDING_XZ, math.inf)
        self.held_drift_y = HELD_DRIFT_Y if held_drift else 0.
        # Raise the required support and charge the same independent error
        # again at verification. The original free proposal is unchanged.
        post = ROUNDING_XYZ[1]+self.held_drift_y
        self.vertical = math.nextafter(self.half_band+post, math.inf)

        def offset(g):
            return REACH*math.hypot(1., g) + abs(g)*self.radial + post - RADIUS

        self.offset = offset(m)
        self.maximum_rise = self.offset - self.low
        # A correction never raises a proposal above the nominal unlifted
        # model. The original tall obstacle envelope therefore still holds.
        if not (0 < self.maximum_rise <= REFERENCE and self.offset + GUARD < OFFSET):
            raise ValueError("support response outside vertical budget")
        # Both end planes have slopes no larger than any strip's grade bound.
        grade = min(slopes)
        self.ends = [(g, max(y-g*x for face in self.supports for x, y, _ in face)+offset(g))
                     for g in (grade, -grade)]
        self.finite = (DeckPlanes(self.supports, reach=REACH, radial=self.radial, round_y=post,
                                  radius=RADIUS) if finite else None)

    def _levels(self, x, raw):
        return raw+self.low, raw+self.offset, *(b+g*x for g, b in self.ends)

    def apply(self, x, raw, free, *, z=None):
        if (any(type(v) not in (int, float) or not -1e7 <= v <= 1e7 for v in (x, raw, free))
                or not raw+self.low <= free <= raw+self.low+2*self.half_band):
            raise ValueError("simulated height outside support envelope")
        _, *levels = self._levels(x, raw)
        if self.finite is not None:
            levels.append(self.finite.minimum(x, z))
        return max(free, min(levels))

    def _finite_path(self, raw_line):
        """Intersect the finite support profile with both bank planes and the grade bound."""
        path = []
        for a, b in pairwise(raw_line):
            def at(u):
                return a if u == 0 else b if u == 1 else [p+u*(q-p) for p, q in zip(a, b)]

            axis = 0 if abs(b[0]-a[0]) > abs(b[2]-a[2]) else 2
            resolution = 4*math.ulp(LIMIT_XYZ[axis])
            for (s, low), (t, high) in pairwise(self.finite.profile(a, b)):
                left, right = at(s), at(t)
                floor, *caps = zip(self._levels(*left[:2]), self._levels(*right[:2]))
                caps.append((low, high))
                # max(free lower bound, min(all upper supports)). Include
                # every interior branch change, even on a single raw face.
                for u, y in height_knots([[floor], caps]):
                    if u == 0 and path:
                        continue
                    p = right if u == 1 else at(s+u*(t-s))
                    # Adjacent branches can round to the same XYZ station.
                    # Keep every raw seam and omit only sub-resolution
                    # switches. The final polylines still require sweeps.
                    if path and not (u == t == 1) and min(
                            abs(p[axis]-q[axis]) for q in (path[-1], b)) <= resolution:
                        continue
                    path.append([p[0], y+self.half_band, p[2]])
        return path

    def envelope(self, raw_line):
        """Lowest resolved root plus half the *entire* original Y band.

        The one-sided map is monotone in the proposal. Sweeping the original
        band from its corrected lower end contains every possible output.
        The floor profile is already split at every seam. Also split at
        all interior changes of order of the affine height constraints.
        """
        if self.finite is not None:
            return self._finite_path(raw_line)

        def knot(p):
            x, raw, z = p
            y = self.apply(x, raw, raw+self.low)
            return [x, y+self.half_band, z]

        path = [knot(raw_line[0])]
        for a, b in pairwise(raw_line):
            cuts = set()
            for (u, v), (w, t) in combinations(zip(self._levels(*a[:2]), self._levels(*b[:2])), 2):
                if (u-w)*(v-t) < 0:
                    cuts.add((u-w)/((u-w)+(t-v)))
            for cut in sorted(cuts):
                path.append(knot([p+cut*(q-p) for p, q in zip(a, b)]))
            path.append(knot(b))
        return path

    def verify(self, path, *, all_floors=None, sampled=False):
        if any(abs(v) >= limit for p in path for v, limit in zip(p, LIMIT_XYZ, strict=True)):
            raise ValueError("path outside Watch rounding range")
        faces = self.supports if all_floors is None else all_floors
        # Each accepted sample may straddle a band edge by the comparison
        # tolerance. Enclose that independently of the binary32 rounding.
        vertical = math.nextafter(self.vertical+SAMPLE_TOLERANCE, math.inf) if sampled else self.vertical
        errors = dict(horizontal_error=self.radial, height_error=vertical, tracking_error=SHELL, refine_disk=True)
        planner = sweep(path, faces, **errors)
        player = player_support_sweep(path, faces, **errors)
        if not (planner["positiveSeparationProved"] and player["positiveSeparationProved"]):
            raise ValueError("unresolved corrected deck shell")
        return dict(segments=len(path)-1, plannerGap=planner["approximateLowerBound"],
                    playerGap=player["approximateLowerBound"])


class DeckStep:
    """Resolve between simulated samples and verify every resulting chord."""

    def __init__(self, response, floor):
        self.model = response
        self.floor = [(_box(face), face) for face in floor]
        self.deck = [(_box(face), face) for face in response.supports]

    def resolve(self, points):
        if not 2 <= len(points) <= 32:
            raise ValueError("invalid simulated step")
        for p in points:
            _point(p)
        xmin, xmax, _, _, zmin, zmax = _box(points)

        def nearby(faces, pad):
            return [face for (left, right, _, _, near, far), face in faces
                    if max(left-xmax, xmin-right, near-zmax, zmin-far) <= pad]

        # Keep a full unit around every chord. For omitted faces one
        # horizontal coordinate alone clears both capsules and the disk.
        deck = nearby(self.deck, 1.)
        far = 1.-self.model.radial-SHELL-GUARD
        if not deck:
            return points, dict(segments=len(points)-1, rise=0., plannerGap=far-.5, playerGap=far-.25)
        floor = nearby(self.floor, GUARD)
        expanded, band, rise = [points[0]], [], 0.
        half = self.model.half_band
        for a, b in pairwise(points):
            axis = 0 if abs(b[0]-a[0]) > abs(b[2]-a[2]) else 2
            if a[axis] == b[axis]:
                raise ValueError("stationary simulated step")
            raw = profile([a, b], floor, offset=0.)
            if raw["maxJump"] or raw["maxSlopeDegrees"] > math.degrees(math.atan(self.model.slope)):
                raise ValueError("discontinuous or steep step")
            knots = self.model.envelope(raw["pointsXYZ"])
            for sample, knot in ((a, knots[0]), (b, knots[-1])):
                if tuple(sample[::2]) != tuple(knot[::2]) or abs(sample[1]-knot[1]) > half+SAMPLE_TOLERANCE:
                    raise ValueError("sample outside resolved support band")
            band.extend(knots[1:] if band else knots)
            for knot in knots[1:-1]:
                t = (knot[axis]-a[axis])/(b[axis]-a[axis])
                if not 0 < t < 1:
                    raise ValueError("invalid interior split")
                free = a[1]+t*(b[1]-a[1])
                if free > knot[1]+half:
                    raise ValueError("interpolated step above height band")
                y = max(free, knot[1]-half)
                rise = max(rise, y-free)
                if rise > REFERENCE:
                    raise ValueError("excessive interior rise")
                expanded.append([knot[0], y, knot[2]])
            expanded.append(b)
        # All original samples are unchanged. The affine pieces between
        # knots lie inside the swept band by convex interpolation.
        result = self.model.verify(band, all_floors=deck, sampled=True)
        result["plannerGap"] = min(far-.5, result["plannerGap"])
        result["playerGap"] = min(far-.25, result["playerGap"])
        result["rise"] = rise
        if rise > GUARD:
            straight = sweep(points, deck, horizontal_error=RADIAL, tracking_error=SHELL, refine_disk=True)
            result["straightGap"] = straight["approximateLowerBound"]
        return expanded, result
