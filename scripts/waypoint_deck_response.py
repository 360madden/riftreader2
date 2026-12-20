"""One-sided support response for the simulated Watch bridge only.

The caller first proves a continuous upper floor over the expanded strips
and separates non-support obstacles. This solves for simulated feet before
sensor errors. It never changes an observation, a guide or a movement gate.
"""
from itertools import combinations, pairwise
import math

from scripts.physical_position_terrain import OFFSET, REFERENCE
from scripts.verify_navigation_sweep import _cross, _sub, player_support_sweep, sweep
from scripts.waypoint_bridge_transition import SHELL
from scripts.waypoint_local_corridor import GUARD, RADIAL
from scripts.waypoint_surface_profile import _point


# Enclose both bottom spheres. Reserve a further micron beyond the shell
# for floating construction, the integer sweep and the FCL contact band.
RADIUS = .50
RESERVE = .000001
REACH = RADIUS + SHELL + RESERVE


class DeckResponse:
    """Project low proposals onto a continuous, conservative contact surface.

    Let h be the raw upper floor and m its maximum slope. A deck point a
    horizontal distance d from a possible spine is at most h + m*(d+RADIAL)
    high. The maximum of m*d + sqrt(REACH²-d²) is REACH*hypot(1,m).
    The same inequality holds for any plane above all deck vertices. Use
    the lower of these bounds, so the deck releases the feet on either bank.
    The smaller measured cap requires no greater lift, since the required
    height increases with radius. Both capsules get independent sweeps.
    """
    def __init__(self, deck, slopes, *, reach):
        if (not deck or not slopes or type(reach) not in (float, int) or not REACH+GUARD <= reach <= 1
                or any(type(s) not in (float, int) or not 0 <= s < 1/math.sqrt(3) for s in slopes)):
            raise ValueError("invalid deck support coverage")
        for face in deck:
            a, b, c = map(_point, face)
            x, y, z = _cross(_sub(b, a), _sub(c, a))
            if not y or 3*(x*x+z*z) > y*y:
                raise ValueError("invalid deck support face")
        self.deck = deck
        self.slope = m = max(slopes)
        self.low = OFFSET - REFERENCE - m*RADIAL - GUARD
        self.half_band = .25*(math.hypot(1., m)-1) + REFERENCE + m*RADIAL + GUARD

        def offset(g):
            return REACH*math.hypot(1., g) + abs(g)*RADIAL - RADIUS

        self.offset = offset(m)
        self.maximum_rise = self.offset - self.low
        # A correction never raises a proposal above the nominal unlifted
        # model. The original tall obstacle envelope therefore still holds.
        if not (0 < self.maximum_rise <= REFERENCE and self.offset + GUARD < OFFSET):
            raise ValueError("support response outside vertical budget")
        # Both end planes have slopes no larger than any strip's grade bound.
        grade = min(slopes)
        self.ends = [(g, max(y-g*x for face in deck for x, y, _ in face)+offset(g))
                     for g in (grade, -grade)]

    def _levels(self, x, raw):
        return raw+self.low, raw+self.offset, *(b+g*x for g, b in self.ends)

    def apply(self, x, raw, free):
        if (any(type(v) not in (int, float) or not -1e7 <= v <= 1e7 for v in (x, raw, free))
                or not raw+self.low <= free <= raw+self.low+2*self.half_band):
            raise ValueError("simulated height outside support envelope")
        _, *levels = self._levels(x, raw)
        return max(free, min(levels))

    def envelope(self, raw_line):
        """Lowest resolved root plus half the *entire* original Y band.

        The one-sided map is monotone in the proposal. Sweeping the original
        band from its corrected lower end contains every possible output.
        The floor profile is already split at every seam. Also split at
        all interior changes of order of the affine height constraints.
        """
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

    def verify(self, path, *, all_floors=None):
        faces = self.deck if all_floors is None else all_floors
        errors = dict(horizontal_error=RADIAL, height_error=self.half_band, tracking_error=SHELL, refine_disk=True)
        planner = sweep(path, faces, **errors)
        player = player_support_sweep(path, faces, **errors)
        if not (planner["positiveSeparationProved"] and player["positiveSeparationProved"]):
            raise ValueError("unresolved corrected deck shell")
        return dict(segments=len(path)-1, plannerGap=planner["approximateLowerBound"],
                    playerGap=player["approximateLowerBound"])
