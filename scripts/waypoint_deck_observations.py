"""Compare unchanged archived Watch observations to the simulated deck response.

python -B -m scripts.waypoint_deck_observations PATCH_DIR
The output is diagnostic even if every separation test succeeds. No live adapter.
"""
import argparse
from collections import defaultdict, namedtuple
from fractions import Fraction
from functools import lru_cache
import hashlib
from itertools import pairwise
import json
import math
from pathlib import Path
from statistics import median
import struct
import sys

from scripts import waypoint_bridge_course as course, waypoint_bridge_fence as pins
from scripts import waypoint_player_support_1182 as player, waypoint_recorded_support as recorded
from scripts.verify_navigation_sweep import player_support_sweep, read_mesh, sweep
from scripts.waypoint_bridge_contact_calibration import FloorContact
from scripts.waypoint_bridge_contact_cone import HISTORY
from scripts.waypoint_bridge_contact_fit import _read
from scripts.waypoint_bridge_floor import strip_grade
from scripts.waypoint_bridge_gap import ROOTS
from scripts.waypoint_bridge_transition import SHELL, XZ, Y
from scripts.waypoint_deck_proof import certify
from scripts.waypoint_deck_response import DeckResponse, RADIUS, ROUNDING_XYZ, ROUNDING_XZ
from scripts.waypoint_surface_profile import floor_sampler, profile

# These tests start with the original recorded feet, never the response band.
CASES = dict(nominal=(0., 0., SHELL), horizontal=(XZ, 0., SHELL), vertical=(0., Y, SHELL),
             both=(XZ, Y, SHELL), bareBoth=(XZ, Y, 0.),
             roundedHorizontal=(math.nextafter(XZ+ROUNDING_XZ, math.inf), ROUNDING_XYZ[1], SHELL))
STRIPS = tuple(pairwise([course.TIP[::2]]+[end for end, _ in course.DETOUR]))
Root = namedtuple("Root", "leg index xyz face strips phase raw low high tangent")


def _strips(x, z):
    """Membership in the padded course rectangles, excluding the extra support reach."""
    for i, ((a, b), (u, v)) in enumerate(STRIPS):
        dx, dz = u-a, v-b
        length = math.hypot(dx, dz)
        along = ((x-a)*dx+(z-b)*dz)/length
        across = ((x-a)*dz-(z-b)*dx)/length
        if -course.PAD <= along <= length+course.PAD and abs(across) <= course.WIDTH:
            yield i


def _phases(events, stamps, points):
    """Classify W call windows. Repeated XZ alone cannot establish rest."""
    windows = []
    for event in events:
        if event["key"].lower() != "w":
            continue
        a, b = (recorded.tick(event[k]) for k in ("callStartedAtUtc", "callCompletedAtUtc"))
        expected = "key-up" if len(windows) % 2 else "key-down"
        if (event["inserted"] is not True or event["phase"] != expected or b < a
                or windows and windows[-1][1] >= a):
            raise ValueError("invalid W event sequence")
        windows.append((a, b))
    if len(windows) % 2 or len(points) != len(stamps):
        raise ValueError("incomplete W evidence")
    for i, stamp in enumerate(stamps):
        t = recorded.tick(stamp)
        if any(a <= t <= b for a, b in windows):
            yield "duringCall"
        elif sum(b < t for _, b in windows) % 2:
            yield "wHeld"
        elif not i:
            yield "outsideWInitial"
        elif points[i][::2] == points[i-1][::2]:
            yield "outsideWRepeatedXZ"
        else:
            yield "outsideWChangedXZ"


def _timing(folder, leg, points):
    # _leg validated the exact receipt reference, identity and sample order.
    # Recheck its digest before reading the additional W event timestamps.
    path = folder/Path(leg["receipt"]["path"]).name
    with path.open("rb") as stream:
        raw = stream.read(recorded.MAX_INPUT_BYTES+1)
    if len(raw) > recorded.MAX_INPUT_BYTES or hashlib.sha256(raw).hexdigest() != leg["receipt"]["sha256"].lower():
        raise ValueError("changed receipt")
    lines = [s for s in raw.decode("utf-8-sig").splitlines() if s.strip()]
    row = recorded._decode(lines[leg["sourceRecord"]-1])
    return list(_phases(row["keySendEvents"], [p["observedAtUtc"] for p in row["path"]], points))


def _heights(rows):
    if not rows:
        return dict(count=0)
    delta = [r.xyz[1]-r.low for r in rows]
    worst = rows[delta.index(min(delta))]
    return dict(count=len(rows), distinctXYZ=len({r.xyz for r in rows}),
                minAboveRaw=min(r.xyz[1]-r.raw for r in rows),
                maxAboveRaw=max(r.xyz[1]-r.raw for r in rows),
                belowResolvedMin=sum(d < 0 for d in delta), aboveResolvedMax=sum(r.xyz[1] > r.high for r in rows),
                outsideWithYStress=sum(r.xyz[1]+Y < r.low or r.xyz[1]-Y > r.high for r in rows),
                minMinusResolvedMin=min(delta), medianMinusResolvedMin=median(delta), maxMinusResolvedMin=max(delta),
                minMinusPlayerTangent=min(r.xyz[1]-r.tangent for r in rows),
                maxMinusPlayerTangent=max(r.xyz[1]-r.tangent for r in rows), lowest=worst._asdict())


def _checks(deck):
    ids, faces = tuple(deck), tuple(deck.values())

    @lru_cache(maxsize=2048)
    def check(p, q):
        result = {}
        for shape, test in (("planner", sweep), ("player1182", player_support_sweep)):
            for case, (h, v, shell) in CASES.items():
                hit = test([p, q], faces, horizontal_error=h, height_error=v,
                           tracking_error=shell, refine_disk=True)
                result[shape, case] = (hit["approximateLowerBound"], hit["positiveSeparationProved"],
                                       ids[hit["weakestBound"]["face"]])
        return result

    return check


def _chords(rows, inside):
    return [(p, q) for p, q in pairwise(rows) if p.leg == q.leg and q.index == p.index+1
            and (not inside or set(p.strips).intersection(q.strips))]


def _finite_line(a, b, model, floor, prepared):
    """Compare the unmodified chord with both proposal extremes at every break."""
    p, q = a.xyz, b.xyz
    axis = max((0, 2), key=lambda k: abs(q[k]-p[k]))
    stationary = p[axis] == q[axis]
    if stationary:
        # Y may still change. Fixed XZ makes both limits constant.
        raw = [(r.xyz[0], r.raw, r.xyz[2]) for r in (a, b)]
        lower = [(r.xyz[0], r.low, r.xyz[2]) for r in (a, b)]
    else:
        x0, x1 = sorted((p[0], q[0]))
        z0, z1 = sorted((p[2], q[2]))
        faces = [floor[i] for left, right, near, far, i, _ in prepared
                 if left <= x1 and right >= x0 and near <= z1 and far >= z0]
        path = profile([p, q], faces, offset=0.)
        if path["maxJump"] or path["maxSlopeDegrees"] > math.degrees(math.atan(model.slope)):
            raise ValueError("unexpected in-strip floor change")
        raw = path["pointsXYZ"]
        lower = [(x, y-model.half_band, z) for x, y, z in model.envelope(raw)]
        if not {k[axis] for k in raw}.issubset(k[axis] for k in lower):
            raise ValueError("omitted floor seam")
    # The highest free proposal always exceeds the correction. It follows
    # the raw floor, not the looser swept band centered above the new low.
    upper = [(x, model.apply(x, y, y+model.low+2*model.half_band, z=z), z) for x, y, z in raw]

    def residuals(knots):
        for i, knot in enumerate(knots):
            t = float(i) if stationary else (knot[axis]-p[axis])/(q[axis]-p[axis])
            if not 0 <= t <= 1:
                raise ValueError("support knot outside historical chord")
            straight = tuple(u+t*(v-u) for u, v in zip(p, q))
            yield straight[1]-knot[1], t, straight, knot[1]

    return dict(low=min(residuals(lower)), high=max(residuals(upper)),
                rawInterior=len(raw)-2, addedInterior=len(lower)-len(raw))


def _resolved(r, model):
    x, _, z = r.xyz
    low = model.apply(x, r.raw, r.raw+model.low, z=z)
    high = model.apply(x, r.raw, r.raw+model.low+2*model.half_band, z=z)
    return r._replace(low=low, high=high)


def _finite_review(rows, sources, model, floor, prepared, check):
    # Only apply the local law inside proved rectangles. An in-strip chord
    # needs a common rectangle at both ends so convexity covers the interior.
    local = [_resolved(r, model) for r in rows if r.strips]
    if not local:
        raise ValueError("missing in-strip observations")
    tested = {(a, b): _finite_line(a, b, model, floor, prepared) for a, b in _chords(local, True)}

    def summarize(part):
        if not part:
            return dict(points=0, chords=0)
        pairs = _chords(part, True)
        xs = [r.xyz[0] for r in part]
        lows = [r.xyz[1]-r.low for r in part]
        highs = [r.xyz[1]-r.high for r in part]
        result = dict(points=len(part), chords=len(pairs), distinctXYZ=len({r.xyz for r in part}),
                      legs=sorted({r.leg for r in part}), supportFaces=sorted({r.face for r in part}),
                      xRange=[min(xs), max(xs)], belowLower=sum(d < 0 for d in lows),
                      aboveUpper=sum(d > 0 for d in highs), minMinusLower=min(lows), maxMinusLower=max(lows),
                      minMinusUpper=min(highs), maxMinusUpper=max(highs))
        if not pairs:
            return result

        def witness(field, choose):
            a, b = choose(pairs, key=lambda pair: tested[pair][field][0])
            delta, t, point, limit = tested[a, b][field]
            # The direct capsule sweeps start at the original observations.
            # Falling below a sufficient support bound can still leave a gap.
            direct = check(a.xyz, b.xyz)
            return dict(leg=a.leg, start=a.index, end=b.index, fraction=t, straightXYZ=point,
                        limit=limit, difference=delta, roundedHorizontal={
                            shape: dict(minBound=direct[shape, "roundedHorizontal"][0],
                                        clear=direct[shape, "roundedHorizontal"][1])
                            for shape in ("planner", "player1182")})

        below = [(a, b) for a, b in pairs if tested[a, b]["low"][0] < 0]
        above = [(a, b) for a, b in pairs if tested[a, b]["high"][0] > 0]
        return dict(result, repeatedXZ=sum(a.xyz[::2] == b.xyz[::2] for a, b in pairs),
                    rawInteriorKnots=sum(tested[k]["rawInterior"] for k in pairs),
                    additionalSupportKnots=sum(tested[k]["addedInterior"] for k in pairs),
                    chordsBelowLower=len(below), chordsAboveUpper=len(above),
                    interiorOnlyBelow=sum(a.xyz[1] >= a.low and b.xyz[1] >= b.low for a, b in below),
                    interiorOnlyAbove=sum(a.xyz[1] <= a.high and b.xyz[1] <= b.high for a, b in above),
                    lowestChord=witness("low", min), highestChord=witness("high", max))

    def nearest(xz):
        distance, leg, index = min((math.dist(xz, r.xyz[::2]), r.leg, r.index) for r in local)
        return dict(distance=distance, leg=leg, index=index)

    return dict(**summarize(local), planeCount=sum(map(len, model.finite.planes)), tipXYZ=course.TIP,
                exitXZ=course.EXIT, nearestTipXZ=nearest(course.TIP[::2]), nearestExitXZ=nearest(course.EXIT),
                byCohort={key: summarize([r for r in local if sources[r.leg]["cohort"] == key])
                          for key in sorted({s["cohort"] for s in sources.values()})},
                byStrip=[dict(strip=i, originXZ=a, endXZ=b, **summarize([r for r in local if i in r.strips]))
                         for i, (a, b) in enumerate(STRIPS)],
                scope="Observed Y minus the finite response limits at observed XZ. Original straight chords "
                      "are modeled only. Padded strips can overlap. A support bound is sufficient for the "
                      "modeled deck and can exceed the finite contact height. No physical response inferred.")


def _summary(rows, check, *, inside=False):
    points = [(r, r) for r in rows]
    chords = _chords(rows, inside)

    def bounds(pairs, key):
        gaps, failures, interior = [], 0, 0
        for a, b in pairs:
            gap, clear, face = check(a.xyz, b.xyz)[key]
            gaps.append((gap, a.leg, a.index, b.index, face))
            if not clear:
                failures += 1
                if check(a.xyz, a.xyz)[key][1] and check(b.xyz, b.xyz)[key][1]:
                    interior += 1
        if not gaps:
            return None
        value, name, i, j, face = min(gaps)
        result = dict(unresolved=failures, minBound=value, leg=name, start=i, end=j, face=face)
        if pairs is chords:
            result["unresolvedWithBothEndpointsClear"] = interior
        return result

    def shape(name):
        return {key: dict(points=bounds(points, (name, key)), chords=bounds(chords, (name, key)))
                for key in CASES}

    return dict(heights=_heights(rows), points=len(points), chords=len(chords),
                byTiming={k: _heights([r for r in rows if r.phase == k]) for k in sorted({r.phase for r in rows})},
                planner=shape("planner"), player1182=shape("player1182"))


def _west_scale(root, evidence):
    """Recompute the held shortfall identified by waypoint_west_contact_observations."""
    digest = "B0B2214FB6E0595CFC687E94CFF939079A0821511765958C6A62E714F5A567EA"
    pulse = _read(root/"navigation-live-02/stage-leg09/measured-3.json", digest)
    owner = _read(root/player.OWNER/"report.json", evidence["reportSha256"])
    sample = pulse["xyzTrace"]["samples"][3]
    if (pulse["machine"] != "LEGION" or pulse["keys"] != ["w"] or sample["phase"] != "held"
            or sample["unitKey"] != str(owner["playerUnitKey"]) or any(pulse[k] != owner["identity"][k]
                for k in ("processId", "processStartUtcTicks", "executableSha256"))):
        raise ValueError("changed West comparison sample")
    x, y, z = struct.unpack("<3f", struct.pack("<3f", *(sample[k] for k in "xyz")))
    mesh, pin = read_mesh(root/"livecheck-position-01/terrain-6912-3072.obj", evidence["westSha256"])
    radius = evidence["capsule"]["radius"]
    tangent, face, _ = FloorContact({10443: mesh[10443]})(x, z, radius=radius, margin=SHELL)
    return dict(stage="stage-leg09", pulse=3, sample=3, phase="held", pulseSha256=digest, meshSha256=pin,
                radius=radius, face=face, xyz=[x, y, z], shortfallY=tangent-y)


def _bias_witness(a, b, triangle, radius, drop_um, t, shift, uv, *, component):
    """Prove overlap by exhibiting a point on the finite triangle inside the lower shell."""
    dx, dz = map(Fraction, shift)
    u, v = map(Fraction, uv)
    x, y, z = (Fraction(p)*(1-Fraction(t))+Fraction(q)*Fraction(t) for p, q in zip(a, b))
    center = x+dx, y+Fraction(radius)-Fraction(ROUNDING_XYZ[1])-Fraction(drop_um, 1_000_000), z+dz
    point = [(1-u-v)*Fraction(p)+u*Fraction(q)+v*Fraction(r) for p, q, r in zip(*triangle)]
    d2 = sum((p-q)**2 for p, q in zip(center, point))
    # The enclosing disk admits some shifts outside .01 disk + half-ULP box.
    residual2 = sum(max(0, abs(s)-Fraction(h))**2 for s, h in zip((dx, dz), ROUNDING_XYZ[::2]))
    if (not 0 <= t <= 1 or min(u, v, 1-u-v) < 0 or drop_um <= 0
            or dx*dx+dz*dz > Fraction(CASES["roundedHorizontal"][0])**2
            or component and residual2 > Fraction(XZ)**2
            or d2 >= (Fraction(radius)+Fraction(SHELL))**2):
        raise ValueError("invalid downward bias witness")
    return dict(dropMicrometers=drop_um, fraction=t, shiftXZ=shift, triangleUV=uv,
                withinComponentRounding=residual2 <= Fraction(XZ)**2,
                gap=math.sqrt(d2)-radius-SHELL, modeledOverlapProved=True)


def _downward_bias(rows, deck, west):
    """Bracket extra vertical error by direct whole-mesh tests and finite counterexamples."""
    selected = [r for r in rows if r.strips]
    points, chords = [(r, r) for r in selected], _chords(selected, True)
    ids, faces = tuple(deck), tuple(deck.values())
    disk, half_y, shell = CASES["roundedHorizontal"]

    def bracket(pairs, test, clear_um, component_um, disk_uv, component_uv):
        # Lower bounds include both signs of the extra Y error everywhere.
        height = math.nextafter(float(Fraction(half_y)+Fraction(clear_um, 1_000_000)), math.inf)
        results = []
        for a, b in pairs:
            hit = test([a.xyz, b.xyz], faces, horizontal_error=disk, height_error=height,
                       tracking_error=shell, refine_disk=True)
            if not hit["positiveSeparationProved"]:
                raise ValueError("uncertified downward bias bracket")
            results.append((hit["approximateLowerBound"], a, b, ids[hit["weakestBound"]["face"]], hit["radius"]))
        gap, a, b, face, radius = min(results)
        # Explicit near-tangency witnesses on the limiting face or edge. Each
        # uses exact rational arithmetic on the binary64 mesh and observations.
        if face == 283:
            t, enclosing, separate = 0., (.0101134486, .0018032781), (.0100888700, .0018774344)
        elif face == 136:
            t, enclosing, separate = .236241775, (-.0083108452, -.006038502), (-.0083341626, -.0060001263)
        else:
            raise ValueError("unexpected limiting face")
        disk_hit = _bias_witness(a.xyz, b.xyz, deck[face], radius, clear_um+1, t, enclosing, disk_uv,
                                 component=False)
        box_hit = _bias_witness(a.xyz, b.xyz, deck[face], radius, component_um, t, separate, component_uv,
                                component=True)
        return dict(count=len(pairs), radius=radius, clearMicrometers=clear_um, minBoundAtClear=gap,
                    leg=a.leg, start=a.index, end=b.index, face=face, diskWitness=disk_hit,
                    componentWitness=box_hit, westScaleCovered=0 < west["shortfallY"] < clear_um/1e6,
                    fullDisturbanceCounterexample=component_um/1e6 <= Y)

    planner = (sweep, 867, 870, (.116806284, .866488547), (.116794542, .866494960))
    return dict(horizontalDisk=disk, baseXZ=XZ, roundingXYZ=ROUNDING_XYZ, shell=shell, fullDisturbanceY=Y,
                westScale=west, planner=dict(points=bracket(points, *planner), chords=bracket(chords, *planner)),
                player1182=dict(points=bracket(points, player_support_sweep, 3506, 3508,
                                               (.117890514, .875335719), (.117878767, .875342096)),
                                chords=bracket(chords, player_support_sweep, 1582, 1583,
                                               (.997523553, 0.), (.997516193, 0.))),
                scope="Extra downward error beyond XZ and binary32 rounding on unchanged in-strip readings "
                      "and assumed straight chords. Clear values cover the enclosing XZ disk. Component "
                      "witnesses also fit the base disk plus separate half-ULPs. West is a sensitivity "
                      "comparison only. No bridge error distribution, observed impact or travel inference.")


def _exit_witness(a, b, deck):
    """Verify one explicit counterexample on the finite edge with exact squared distances."""
    # Chord and sorted-edge fractions, plus one point inside the XZ disk.
    # These values describe the counterexample, never an input correction.
    t, u = .38717805, .21007982
    dx, dz = -.009823983, -.001867978
    p, q = sorted(set(deck[a.face]).intersection(deck[b.face]))

    def lerp(left, right, s):
        return [Fraction(x)+(Fraction(y)-Fraction(x))*Fraction(s) for x, y in zip(left, right)]

    x, y, z = lerp(a.xyz, b.xyz, t)
    center = x+Fraction(dx), y+Fraction(RADIUS), z+Fraction(dz)
    edge = lerp(p, q, u)
    d2 = sum((j-k)**2 for j, k in zip(center, edge))
    if (a.leg != b.leg or a.index+1 != b.index or not (0 < t < 1 and 0 < u < 1)
            or Fraction(dx)**2+Fraction(dz)**2 > Fraction(XZ)**2
            or d2 >= (Fraction(RADIUS)+Fraction(SHELL))**2):
        raise ValueError("invalid exit chord witness")
    return dict(leg=a.leg, start=a.index, end=b.index, fraction=t, shiftXZ=[dx, dz], shiftY=0.,
                faces=[a.face, b.face], edgeXYZ=[p, q], edgeFraction=u, radius=RADIUS, shell=SHELL,
                gap=math.sqrt(d2)-RADIUS-SHELL, modeledOverlapProved=True)


def _exit_control(rows, sources, model, floor, prepared, deck, check):
    # These existing readings sit outside the course. Use the original
    # support footprint as a separate observation domain. Certify support
    # over the extra reach needed there, without extending the walking lane.
    origin, end = STRIPS[-1]
    width = course.WIDTH+course.REACH
    proof = certify(model, floor, [dict(originXZ=origin, endXZ=end)], width=width, padding=course.PAD,
                    local_planes=model.finite.planes)
    dx, dz = end[0]-origin[0], end[1]-origin[1]
    length = math.hypot(dx, dz)
    groups, lateral = defaultdict(list), []
    for r in rows:
        x, _, z = r.xyz
        if x < 7332.:
            continue
        along = ((x-origin[0])*dx+(z-origin[1])*dz)/length
        cross = abs(((x-origin[0])*dz-(z-origin[1])*dx)/length)
        if r.strips or not (0 < along < length and course.WIDTH < cross < width):
            raise ValueError("unexpected exit control coverage")
        groups[r.leg].append(_resolved(r, model))
        lateral.append(cross)

    legs = {}
    for name, part in groups.items():
        direct = _summary(part, check)
        pairs = _chords(part, False)
        if len(pairs) != len(part)-1 or not pairs:
            raise ValueError("discontinuous exit history")
        lines = [_finite_line(a, b, model, floor, prepared) for a, b in pairs]
        misses = [dict(start=a.index, end=b.index, fraction=row["low"][1], difference=row["low"][0])
                  for (a, b), row in zip(pairs, lines) if row["low"][0] < 0]
        legs[name] = dict(cohort=sources[name]["cohort"], reason=sources[name]["reason"],
                          first=part[0].index, last=part[-1].index, points=len(part), chords=len(pairs),
                          heights=direct["heights"], chordsBelow=misses,
                          maxMinusUpper=max(line["high"][0] for line in lines),
                          planner=direct["planner"], player1182=direct["player1182"])
    trial = {r.index: r for r in groups["40ffe18b-4"]}
    return dict(**pins.FLAGS, fromX=7332., originXZ=origin, endXZ=end,
                courseHalfWidth=course.WIDTH, diagnosticHalfWidth=width,
                absLateralRange=[min(lateral), max(lateral)], floorProof=proof, legs=legs,
                plannerWitness=_exit_witness(trial[23], trial[24], deck),
                scope="Same archived readings, outside the walking lane. A horizontal shift on an assumed "
                      "straight chord can overlap the planner shell. No observed impact, new exit sample, "
                      "obstacle check or route extension. Keep STOP at the bridge handoff.")


def review(root):
    history = _read(root/"bridge-replay-01/summary.json", HISTORY)
    saved = _read(root/"historical-support/recorded-02.json", ROOTS)
    model = _read(root/"livecheck-connect-02/west-plaza-model.json", pins.MODEL)
    body, _ = read_mesh(root/"livecheck-archive-02/p0384-body02.obj", pins.MESH)
    evidence = player.review(root)
    capsule = evidence["capsule"]
    if (capsule["radius"] != .25 or capsule["height"] != 2.200000047683716
            or capsule["lowerCenterLocalXYZ"] != [0., .25, 0.]
            or capsule["upperCenterLocalXYZ"] != [0., 1.9500000476837158, 0.]
            or history["movementEligible"] is not False or history["worldInstanceQualified"] is not False
            or model["horizontal"] != XZ or model["vertical"] != Y):
        raise ValueError("unexpected historical evidence")
    if (saved["summarySha256"] != HISTORY or saved["modelSha256"] != pins.MODEL
            or saved["meshSha256"] != pins.MESH or saved["shell"] != SHELL):
        raise ValueError("mismatched historical deck selection")
    floor = [tuple(map(tuple, f)) for f in model["supports"]]
    lookup = {tuple(sorted(f)): i for i, f in enumerate(body)}
    indices = {i: lookup[tuple(sorted(f))] for i, f in enumerate(floor) if tuple(sorted(f)) in lookup}
    deck = {i: body[i] for i in sorted(indices.values())}
    if len(floor) != 930 or not len(indices) == len(deck) == saved["sharedFaces"] == 76:
        raise ValueError("unexpected deck inventory")
    slopes = [strip_grade(floor, set(indices), a, b, width=course.WIDTH+course.REACH,
                          padding=course.PAD+course.REACH)["maximumSlope"] for a, b in STRIPS]
    response = DeckResponse(list(deck.values()), slopes, reach=course.REACH)
    sample, tangent = floor_sampler(floor, offset=0.), FloorContact(deck)
    prepared = recorded._prepare_floor(floor, 0.)
    sources, groups, rows = {}, defaultdict(list), []
    for field in ("legs", "excludedHaltedLegs"):
        halted = field == "excludedHaltedLegs"
        for leg in history[field]:
            name = leg["leg"]
            points, reason = recorded._leg(root.parents[1], leg, halted)
            archived = saved["results"][name]
            cohort = "halted" if halted else leg["status"]
            if (name in sources or leg["identity"]["machine"] != "LEGION" or cohort != archived["cohort"]
                    or archived["identity"] != leg["identity"] or archived["reason"] != reason
                    or archived["sourceRecord"] != leg["sourceRecord"]
                    or archived["sourceSha256"] != leg["receipt"]["sha256"].upper()):
                raise ValueError("historical leg mismatch")
            phases = _timing(root.parents[1], leg, points)
            expected = [(i, prediction[0]) for i, p in enumerate(points)
                        if (prediction := recorded._prediction(p, prepared, indices)) is not None]
            if expected != [(s["index"], s["supportFace"]) for s in archived["samples"]]:
                raise ValueError("changed deck membership")
            selected = []
            for item in archived["samples"]:
                i = item["index"]
                if points[i] != item["xyz"] or item["supportFace"] not in deck:
                    raise ValueError("historical root mismatch")
                x, _, z = points[i]
                raw = sample(x, z)
                # Evaluate the monotone map at both extremes of the original
                # proposal band. Never project an observation onto the deck.
                low = response.apply(x, raw, raw+response.low)
                high = response.apply(x, raw, raw+response.low+2*response.half_band)
                target, _, _ = tangent(x, z, radius=capsule["radius"], margin=SHELL)
                selected.append(Root(name, i, tuple(points[i]), item["supportFace"], tuple(_strips(x, z)),
                                     phases[i], raw, low, high, target))
            sources[name] = dict(cohort=cohort, excludedHalted=halted, reason=reason, identity=leg["identity"],
                                 sourceSha256=archived["sourceSha256"], sourceRecord=leg["sourceRecord"],
                                 sampleCount=len(points), heights=_heights(selected))
            groups[cohort].extend(selected)
            rows.extend(selected)
    if not rows or sources.keys() != saved["results"].keys():
        raise ValueError("incomplete historical inventory")
    check = _checks(deck)
    finite = DeckResponse(list(deck.values()), slopes, reach=course.REACH, finite=True)
    return dict(schema="rr2.deck-observations/1", **pins.FLAGS, contactResponseVerified=False,
                modelSha256=pins.MODEL, meshSha256=pins.MESH, historySha256=HISTORY, selectionSha256=ROOTS,
                playerEvidence=evidence["reportSha256"], playerBuild=evidence["executableSha256"],
                deckFaces=list(deck), stripSlopes=slopes, paddedWidth=course.WIDTH, padding=course.PAD,
                responseOffset=response.offset, maximumRise=response.maximum_rise,
                cases={k: dict(horizontal=h, vertical=v, shell=s) for k, (h, v, s) in CASES.items()},
                sources=sources, total=_summary(rows, check),
                cohorts={k: _summary(group, check) for k, group in groups.items()},
                inPaddedStrips=_summary([r for r in rows if r.strips], check, inside=True),
                finiteInPaddedStrips=_finite_review(rows, sources, finite, floor, prepared, check),
                additionalDownwardBias=_downward_bias(rows, deck, _west_scale(root, evidence)),
                exitHistoryControl=_exit_control(rows, sources, finite, floor, prepared, deck, check),
                extrapolatedHeights=_heights([r for r in rows if not r.strips]),
                scope="Archived 1179 observations versus simulated support and separate 1182 geometry. "
                      "Heights outside the padded strips extrapolate the response. W timing uses historical "
                      "UTC call windows only. Added errors stress unchanged observations. Chords join only "
                      "consecutive deck samples within one leg. Unresolved separation does not prove impact. "
                      "No physical response, obstacle clearance or movement authority.")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    try:
        print(json.dumps(review(parser.parse_args(argv).root), allow_nan=False, indent=2))
        return 0
    except (OSError, ValueError, TypeError, AttributeError, ArithmeticError, KeyError, IndexError) as exc:
        print(f"Invalid deck evidence: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
