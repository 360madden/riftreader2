"""Verify the simulated support rule on complete Watch rectangles.

The nine line sweeps and individual step checks cover actual interpolants.
This separate check covers the pointwise rule at *any* XZ in the strips,
including positions between those lines. No observation is adjusted.
"""
from fractions import Fraction as F
import math

from scripts.waypoint_bridge_floor import _prove_strip
from scripts.waypoint_bridge_transition import SHELL
from scripts.waypoint_deck_response import LIMIT_XYZ, REACH, ROUNDING_XYZ, SAMPLE_TOLERANCE
from scripts.waypoint_local_corridor import RADIAL
from scripts.waypoint_local_course import LIMITS


def _upper_root(square):
    """Rational upper endpoint on a 64-bit fractional grid."""
    n = math.isqrt((square.numerator << 128)//square.denominator)
    return F(n+1, 1 << 64)


def _key(face):
    return tuple(sorted(map(tuple, face)))


def certify(response, floors, strips, *, width, padding, local_planes=None):
    """Check every branch of the lower support rule, before any max with free Y.

    For a candidate height gx*x+gz*z+b and a surface point q, the
    projection of any cap center minus q onto (-gx,1,-gz) is at least
    b - max(q.y-gx*q.x-gz*q.z) + radius - vertical - slope*radial.
    Check this at all three vertices of each covered triangle. A minimum
    is safe only if every competing plane is safe for that same face.
    A maximum across faces then covers the whole deck.
    """
    deck = [tuple(tuple(map(F, p)) for p in face) for face in response.deck]
    keys = set(map(_key, deck))
    indices = {i for i, face in enumerate(floors) if _key(face) in keys}
    if (not strips or not deck or len(indices) != len(deck) or len(keys) != len(deck)
            or not keys.issubset({_key(floors[i]) for i in indices})):
        raise ValueError("incomplete deck proof geometry")
    supports = deck + [tuple(tuple(map(F, p)) for p in face) for face in response.terrain]
    extra = {}
    if response.terrain:
        support_keys = set(map(_key, supports))
        support_ids = {i for i, face in enumerate(floors) if _key(face) in support_keys}
        if len(support_keys) != len(supports) or len(support_ids) != len(supports):
            raise ValueError("incomplete terrain trial geometry")
        extra.update(terrainFaces=len(response.terrain), terrainTrialShell=SHELL, terrainShellVerified=False)
    if response.finite is not None:
        if local_planes is not None and local_planes != response.finite.planes:
            raise ValueError("mismatched finite deck planes")
        local_planes = response.finite.planes
    radial = F(response.radial)
    rx, ry, rz = map(F, ROUNDING_XYZ)
    if radial < F(RADIAL) or (radial-F(RADIAL))**2 < rx*rx+rz*rz:
        raise ValueError("insufficient root rounding coverage")
    # Charge the full sample tolerance and binary32 uncertainty, plus
    # separate 1e-8 guards for arithmetic and the strict sweep predicate.
    guard = F(1, 100_000_000)
    post = F(response.vertical)-F(response.half_band)
    if post < ry+F(response.held_drift_y):
        raise ValueError("insufficient vertical error coverage")
    dy = post + F(SAMPLE_TOLERANCE) + guard
    shell = F(SHELL)+guard
    radii = (F(1, 2), F(1, 4))
    reach = math.nextafter(float(radial+F(REACH)), math.inf)
    if F(reach) <= radial+max(radii)+shell:
        raise ValueError("inadequate floor reach")
    gaps = []

    def check(delta, slope2):
        gradient, length = _upper_root(slope2), _upper_root(1+slope2)
        pair = tuple((delta+r-dy-gradient*radial)/length-r-shell for r in radii)
        if min(pair) <= 0:
            raise ValueError("insufficient support separation")
        gaps.append(pair)
        return pair

    def plane(coefficients, faces):
        if (len(coefficients) != 3 or any(type(x) not in (int, float) or not math.isfinite(x)
                                          for x in coefficients)):
            raise ValueError("invalid deck plane")
        a, b, c = map(F, coefficients)
        if max(abs(a), abs(b)) > 1 or abs(c) > 32768:
            raise ValueError("deck plane outside arithmetic range")
        top = max(y-a*x-b*z for face in faces for x, y, z in face)
        check(c-top, a*a+b*b)

    for g, intercept in response.ends:
        plane((g, 0., intercept), supports)
    count = 0
    if local_planes is not None:
        if len(local_planes) != len(supports) or not all(local_planes):
            raise ValueError("incomplete deck plane inventory")
        for face, planes in zip(supports, local_planes):
            for coefficients in planes:
                plane(coefficients, [face])
                count += 1

    # The continuous top floor h gives q.y <= h(p) + grade*|q.xz-p|
    # for every q within reach. The same projection bound therefore
    # applies to h(p)+offset. More distant points clear on XZ alone.
    rows = []
    w = math.nextafter(width+reach, math.inf)
    pad = math.nextafter(padding+reach, math.inf)
    for row in strips:
        endpoints = row["originXZ"], row["endXZ"]
        _, _, visible, grade2 = _prove_strip(floors, indices, *endpoints, w, pad)
        # A buried face lies strictly below the top sheet. Proving all
        # visible faces therefore covers it at every XZ within reach.
        if response.terrain and any(face.index not in support_ids for face in visible):
            raise ValueError("unmodeled visible terrain within support reach")
        if grade2 > F(response.slope)**2:
            raise ValueError("unbounded support slope")
        if (any(abs(x)+w+pad >= LIMIT_XYZ[0] or abs(z)+w+pad >= LIMIT_XYZ[2] for x, z in endpoints)
                or any(abs(y)+1 >= LIMIT_XYZ[1] for face in visible for _, y, _ in face.xyz)):
            raise ValueError("strip outside Watch rounding range")
        check(F(response.offset), grade2)
        rows.append(dict(visibleFaces=len(visible), slopeUpper=float(_upper_root(grade2))))
    # A center outside the expanded strip is separated by at least
    # reach-radial in XZ, irrespective of the gradient there.
    gaps.append(tuple(F(reach)-radial-r-shell for r in radii))
    lower = [math.nextafter(float(min(group)), -math.inf) for group in zip(*gaps)]
    return dict(**LIMITS, **extra, deckFaces=len(deck), localPlanes=count, checkedReach=reach,
                width=width, padding=padding, plannerGap=lower[0], playerGap=lower[1], strips=rows,
                scope="Continuous support law over the supplied rectangles. Interpolated paths "
                      "require separate sweeps. No physical contact response inferred.")
