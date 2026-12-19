"""Offline necessary height conditions for crossing the Watch bridge.

Pair each lateral coordinate at X with the same width fraction on a second
deck slice. This exhibits a real point on the inclined support, including
near edges, without extrapolating a plane beyond its triangle. It extends
the vertical-only check in waypoint_bridge_section to nonvertical witnesses.
"""
import argparse
from fractions import Fraction as F
from itertools import pairwise
import json
import math
from pathlib import Path
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import waypoint_bridge_fence as pins
from scripts.verify_navigation_sweep import _box, _cross, _sub, read_mesh
from scripts.waypoint_bridge_section import OFFSET, RADIUS, _gradient2
from scripts.waypoint_bridge_transition import SHELL, XZ, Y
from scripts.waypoint_support_margin import endpoint_example
from scripts.waypoint_surface_profile import _point, _prepare_floor, _span, profile
from scripts.waypoint_terrain_clearance import _key, support_roles

UNION = "2B32DD00B7BAF389A308B63FB4D3B440B947623F6690D934D3BDAF190B99164C"
CUTS = ((7227, 75), (7246, 60), (7326, -70), (7341, -75))  # X, uphill DX in thousandths
GUARD = F(1, 100_000_000)
SCALE = 10**12


def _sqrt(q, *, upper):
    return F(math.isqrt(int(q*SCALE*SCALE))+int(upper), SCALE)


def _at(row, z):
    return row[2]+row[3]*z


def _slice(faces, bridge, x):
    deck, other = [], []
    # Intersect the whole bounded Z range with each triangle exactly.
    far = F(10_000_000)
    for lo, hi, _, _, i, f in faces:
        if lo <= x <= hi and (s := _span((x, 0, -far), (x, 0, far), f, i)):
            start, end, y, rise, _, _ = s
            index = bridge.get(_key(f))
            row = (far*(2*start-1), far*(2*end-1), y+rise/2, rise/(2*far), index)
            (deck if index is not None else other).append(row)
    deck.sort()
    if (not deck or any(a[1] != b[0] or _at(a, a[1]) != _at(b, b[0])
                        for a, b in pairwise(deck))):
        raise ValueError("missing, overlapping or discontinuous deck slice")
    left, right = deck[0][0], deck[-1][1]
    if left >= right:
        raise ValueError("zero-width deck")
    return deck, other, left, right


def _lift(faces, selected):
    # At a section endpoint profile() can inherit the gradient of any
    # adjoining triangle at the same XYZ. Include every AABB candidate.
    lo, hi, bot, top, left, right = _box([p for face in selected for p in face])
    g2 = max(g for a, b, c, d, _, face in faces
             if a <= hi and b >= lo and c <= right and d >= left
             and min(p[1] for p in face) <= top and max(p[1] for p in face) >= bot
             and (g := _gradient2(face)) is not None)
    return F(RADIUS)*(_sqrt(1+g2, upper=True)-1)


def cut(faces, bridge, x, dx):
    """Upper-bound signed gap everywhere across one selected floor width.

    Faces are _prepare_floor output. Bridge maps exact XYZ triangle keys
    to the body face IDs. Use the admitted downward Y error and a
    horizontal error toward the second slice.
    """
    x, dx = F(x), F(dx)
    if not 0 < abs(dx) < F(RADIUS):
        raise ValueError("expected a nearby second section")
    deck, other, left, right = _slice(faces, bridge, x)
    target, _, start, end = _slice(faces, bridge, x+dx)
    lift = _lift(faces, [f for a, b, _, _, _, f in faces if a <= x <= b and _key(f) in bridge])

    def height(rows, z):
        return max(_at(row, z) for row in rows if row[0] <= z <= row[1])

    knots = {z for row in deck for z in row[:2]}
    # A higher or tied layer at even one point invalidates this test.
    # Outside candidates preclude claiming the deck is a mandatory cut.
    outside = 0
    for row in other:
        a, b = row[:2]
        outside += int(a < left or b > right)
        if b >= left and a <= right:
            points = {max(left, a), min(right, b)} | {z for z in knots if a <= z <= b}
            if any(_at(row, z) >= height(deck, z) for z in points):
                raise ValueError("another support can win on the cut")

    knots.update(left+(z-start)*(right-left)/(end-start) for row in target for z in row[:2])
    shift = max(-F(XZ), min(dx, F(XZ)))
    radius = F(RADIUS)+F(SHELL)
    gaps, required = [], []
    for z in knots:
        q = start+(z-left)*(end-start)/(right-left)
        rise = height(target, q)-height(deck, z)
        horizontal2 = (dx-shift)**2+(q-z)**2
        dy = F(OFFSET)+F(RADIUS)-F(Y)-rise
        if dy <= 0 or horizontal2 >= radius**2:
            raise ValueError("witness outside upper support hemisphere")
        # Between successive knots the 3D displacement is affine. Its norm
        # is convex, so the largest gap occurs at a knot. The corresponding
        # required root offset is concave, so its minimum is at a knot too.
        gaps.append(_sqrt(horizontal2+(dy+lift)**2, upper=True)-radius+GUARD)
        required.append(rise+F(Y)+_sqrt(radius**2-horizontal2, upper=False)-F(RADIUS))
    return dict(x=float(x), secondDX=float(dx), horizontalShift=float(shift),
                zRange=[float(left), float(right)], deckFaces=[r[-1] for r in deck],
                knots=len(knots), offDeckCandidates=outside, maxModeledOffset=float(F(OFFSET)+lift),
                minimumRequiredAboveDeck=float(min(required)), gapUpper=float(max(gaps)),
                wholeDeckWidthConflicts=max(gaps) < 0,
                mandatoryConflict=not outside and max(gaps) < 0)


def probe(point, face):
    """Single-face diagnostic only, requiring an interior tangent witness."""
    _point(point)
    x, y, z = point
    a, b, c = face
    nx, ny, nz = _cross(_sub(b, a), _sub(c, a))
    if not ny:
        raise ValueError("vertical face")
    grade = math.hypot(nx, nz)/abs(ny)
    floor = a[1]-(nx*(x-a[0])+nz*(z-a[2]))/ny
    # Project the full error disk uphill along the face gradient. Convert
    # normal clearance to vertical via the plane secant. These floating
    # diagnostics never decide the exact conflict test above.
    required = floor+Y+XZ*grade+(RADIUS+SHELL+float(GUARD))*math.hypot(1, grade)-RADIUS
    witness = endpoint_example([x, required, z], face, XZ, Y, SHELL)
    if not witness or abs(witness["shellGap"]-float(GUARD)) > 1e-9:
        raise ValueError("projection outside face or unresolved tangent")
    return dict(xyz=point, deckY=floor, reportedAboveDeck=y-floor, requiredAboveDeck=required-floor,
                rootThresholdY=required, thresholdMinusReportedY=required-y, tangent=witness)


def review(root, probes=()):
    root = Path(root)
    model = pins._load(root/"livecheck-connect-02"/"west-plaza-model.json", pins.MODEL)
    body, digest = read_mesh(root/"livecheck-archive-02"/"p0384-body02.obj", pins.MESH)
    union, floor_sha = read_mesh(
        root/"connect-watch-01"/"east-185-01"/"corridor-floor-union.obj", UNION)
    floors = [[tuple(p) for p in face] for face in model["supports"]]
    path = model["proposedXYZ"]
    surface = profile(path, floors, offset=OFFSET, slope_adjusted=True)
    repeated, ids = support_roles(floors, body, surface, points=path)
    if (repeated != ids or len(ids) != 76 or not all(path[0][0] < x < path[-1][0] for x, _ in CUTS)
            or (model["horizontal"], model["vertical"], model["offset"]) != (XZ, Y, OFFSET)
            or model["slopeAdjusted"] is not True):
        raise ValueError("incompatible bridge model")
    bridge = {_key(body[i]): i for i in ids}
    result, samples = {}, []
    for name, layer in (("model", floors), ("union", union)):
        faces = _prepare_floor(layer, OFFSET)
        result[name] = [cut(faces, bridge, x, F(dx, 1000)) for x, dx in CUTS]
    for index, xyz in probes:
        if index not in ids:
            raise ValueError("unrecognized support face")
        samples.append(dict(meshFace=index, **probe(xyz, body[index])))
    return dict(schema="rr2.bridge-support-cut/1", modelSha256=pins.MODEL, meshSha256=digest,
                unionSha256=floor_sha, horizontalError=XZ, heightError=Y, shell=SHELL,
                guard=float(GUARD), cuts=result, suppliedProbes=samples,
                lateralBypassExcluded=all(any(r["mandatoryConflict"] for r in rows)
                                          for rows in result.values()),
                scope="Continuous slope-adjusted paths on either supplied layer only. Probes are "
                      "caller-supplied, single-face necessary thresholds. No measured contact, "
                      "engine shell, route clearance or physical support proof.",
                contactResponseVerified=False, **pins.FLAGS)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, epilog=(
        "Exit 1 when a crossing conflict is proved, 0 when unresolved, 2 for invalid evidence."))
    parser.add_argument("root", type=Path)
    parser.add_argument("--probe", nargs=4, action="append", default=[], metavar=("FACE", "X", "Y", "Z"))
    args = parser.parse_args(argv)
    try:
        report = review(args.root, [(int(i), list(map(float, xyz))) for i, *xyz in args.probe])
        print(json.dumps(report, indent=2, allow_nan=False))
        return int(report["lateralBypassExcluded"])
    except (OSError, TypeError, ValueError, IndexError, KeyError, ArithmeticError) as exc:
        print(f"Invalid bridge cut: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
