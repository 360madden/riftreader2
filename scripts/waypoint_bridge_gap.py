"""Offline necessary gap test for the finite .25 contact hypothesis.

Test all lateral choices at one continuous bridge section, independently
of which XZ paths the controller selected. Compare a held-out observation
and measured uphill/downhill cohorts. No contact or movement authority.
"""
import argparse
from collections import defaultdict
from fractions import Fraction as F
from itertools import pairwise
import json
import math
from pathlib import Path
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import waypoint_bridge_fence as pins, waypoint_recorded_support as recorded
from scripts.verify_navigation_sweep import _cross, _dot, _sub, read_mesh
from scripts.waypoint_bridge_contact_calibration import FloorContact, MARGIN, cone, _read
from scripts.waypoint_bridge_support_cut import _slice, _at, _sqrt, _gradient2, _key, _prepare_floor
from scripts.waypoint_bridge_transition import SHELL, XZ, Y
from scripts.waypoint_surface_profile import profile
from scripts.waypoint_terrain_clearance import support_roles

PAD = 1e-7
ROOTS = "02CD53FA14B6C807B7D843256F87C244B85D38A098CB9FD3296030DA542C033A"


def section(faces, bridge, x):
    """Bound the gap required over the entire deck width, including edges."""
    x, half, r = F(x), F(31, 100), F(1, 4)
    rows, other, left, right = _slice(faces, bridge, x)
    if any(a < left or b > right for a, b, *_ in other):
        raise ValueError("other crossing available")
    # Each active triangle has affine slice endpoints over this slab (no
    # internal vertex). Matching ordered adjacent edges at both ends then
    # prove a continuous graph on a convex trapezoid. Its max slope bounds
    # the height difference to ANY point reachable by the trial cap.
    ids = [row[-1] for row in rows]
    for edge in (x-half, x+half):
        if [s[-1] for s in _slice(faces, bridge, edge)[0]] != ids:
            raise ValueError("strip changes faces")
    minimum = min(_at(row, z) for row in rows for z in row[:2])
    gradients = []
    for a, b, c, d, _, face in faces:
        if a > x+half or b < x-half or c > right+half or d < left-half:
            continue
        if bridge.get(_key(face)) in ids:
            if any(abs(v[0]-x) <= half for v in face):
                raise ValueError("interior strip vertex")
            gradients.append(_gradient2(face))
        elif max(v[1] for v in face) >= minimum:
            raise ValueError("competing surface near crossing")
    if len(gradients) != len(ids) or r+F(MARGIN) >= half:
        raise ValueError("incomplete floor strip")
    # Upper bound the trial tangent above the bare deck using the steepest
    # possible upward slope in the whole footprint.
    highest = (r+F(MARGIN))*_sqrt(1+max(gradients), upper=True)-r

    def height(layer, z):
        return max(_at(row, z) for row in layer if row[0] <= z <= row[1])

    def required(radius, uphill):
        second, _, lo, hi = _slice(faces, bridge, x-uphill)
        knots = {z for row in rows for z in row[:2]}
        knots.update(left+(z-lo)*(right-left)/(hi-lo) for row in second for z in row[:2])
        needs = []
        for z in knots:
            q = lo+(z-left)*(hi-lo)/(right-left)
            rise = height(second, q)-height(rows, z)
            d2 = (uphill-F(XZ))**2+(q-z)**2
            if rise >= radius-F(Y) or d2 >= radius**2:
                raise ValueError("invalid lower cap witness")
            # The same width fraction is a real support point. The required
            # height is concave between knots, hence minimized at a knot.
            dy = _sqrt((radius+F(SHELL))**2-d2, upper=False)
            needs.append(rise+F(Y)+dy-radius-highest)
        return float(min(needs))-PAD

    return dict(x=float(x), zRange=[float(left), float(right)], faces=ids,
                trialOffsetUpper=float(highest), trialRequired=required(r, F(53, 1000)),
                plannerRequired=required(F(1, 2), F(88, 1000)))


def observation(point, face):
    """Upper bound on any trial gap compatible with a measured root."""
    x, y, z = point
    a, b, c = face
    axis = _cross(_sub(b, a), _sub(c, a))
    if not axis[1]:
        raise ValueError("not a floor")
    unit = tuple(v/math.copysign(math.hypot(*axis), axis[1]) for v in axis)
    nx, ny, nz = unit
    # The plane tangent translates one-for-one with XZ. It must stay on
    # this finite face throughout the disk even for the most favorable Y.
    u, v = x-(.25+MARGIN)*nx, z-(.25+MARGIN)*nz
    edges = [((u-p[0])*(q[2]-p[2])-(v-p[2])*(q[0]-p[0]))/math.dist(p[::2], q[::2])
             for p, q in ((a, b), (b, c), (c, a))]
    if not (min(edges) > XZ+PAD or max(edges) < -XZ-PAD):
        raise ValueError("contact too close to edge")
    distance = _dot(_sub(point, a), unit)+.25*ny-.25-MARGIN
    return dict(normalGap=distance, verticalGap=distance/ny,
                allowedGapUpper=distance/ny+Y+XZ*math.hypot(nx, nz)/ny+PAD)


def review(root):
    model = _read(root/"livecheck-connect-02/west-plaza-model.json", pins.MODEL)
    body, _ = read_mesh(root/"livecheck-archive-02/p0384-body02.obj", pins.MESH)
    floor = [[tuple(p) for p in f] for f in model["supports"]]
    path = model["proposedXYZ"]
    shared, ids = support_roles(floor, body, profile(path, floor, offset=.06, slope_adjusted=True), points=path)
    if shared != ids or len(ids) != 76 or not path[0][0] < 7341 < path[-1][0]:
        raise ValueError("unexpected bridge model")
    cut = section(_prepare_floor(floor, 0), {_key(body[i]): i for i in ids}, 7341)
    predictor = FloorContact(floor)
    history = _read(root/"bridge-replay-01/summary.json", cone.HISTORY)
    saved = _read(root/"historical-support/recorded-02.json", ROOTS)
    groups, anchor = defaultdict(list), None
    for field in ("legs", "excludedHaltedLegs"):
        for leg in history[field]:
            name = leg["leg"]
            raw, _ = recorded._leg(root.parents[1], leg, field == "excludedHaltedLegs")
            samples = saved["results"][name]["samples"]
            for prev, sample in pairwise(samples):
                key, i = sample["supportFace"], sample["index"]
                if key not in (147, 283, 409) or prev["supportFace"] != key:
                    continue
                if raw[i] != sample["xyz"] or raw[i-1] != prev["xyz"] or prev["index"] != i-1:
                    raise ValueError("raw trajectory mismatch")
                x, y, z = raw[i]
                dx, _, dz = _sub(raw[i], raw[i-1])
                if math.hypot(dx, dz) <= 2*XZ:
                    continue
                face = body[key]
                height, j, kind = predictor(x, z, radius=.25)
                result = observation(raw[i], face)
                if kind != "face" or floor[j] != face or abs(y-height-result["verticalGap"]) > PAD:
                    raise ValueError("ambiguous tangent feature")
                # Direction comes only from the horizontal chord and facet.
                a, b, c = face
                nx, ny, nz = _cross(_sub(b, a), _sub(c, a))
                rise = -(nx*dx+nz*dz)/ny
                direction = "up" if rise > 0 else "down" if rise < 0 else "level"
                groups[f"{key}-{direction}"].append((result["normalGap"], name))
                if name == "d455158e-1" and i == 55 and field == "excludedHaltedLegs":
                    anchor = dict(leg=name, index=i, face=key, xyz=raw[i], **result)
    if not anchor:
        raise ValueError("missing independent held-out sample")
    cohorts = {key: dict(count=len(v), legs=sorted({leg for _, leg in v}),
                         minNormalGap=min(v)[0], maxNormalGap=max(v)[0]) for key, v in groups.items()}
    return dict(schema="rr2.finite-gap-test/1", **pins.FLAGS, contactResponseVerified=False,
                model=pins.MODEL, mesh=pins.MESH, summary=cone.HISTORY, roots=ROOTS,
                radial=XZ, vertical=Y, shell=SHELL, section=cut, heldOut=anchor, directional=cohorts,
                fixedGapExcluded=anchor["allowedGapUpper"] < min(cut["trialRequired"], cut["plannerRequired"]),
                scope="A single nonnegative vertical gap above the .25 finite tangent on the pinned floor only. "
                      "Both stress budgets generously allowed for the historical root. Directional cohorts "
                      "use consecutive moving roots on one facet. No live response, velocity or authority.")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, epilog="Exit 1 for a fixed-gap contradiction, 2 for invalid inputs.")
    parser.add_argument("root", type=Path)
    try:
        report = review(parser.parse_args(argv).root)
        print(json.dumps(report, allow_nan=False, indent=2))
        return int(report["fixedGapExcluded"])
    except (OSError, ValueError, TypeError, AttributeError, ArithmeticError, KeyError, IndexError) as exc:
        print(f"Invalid gap evidence: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
