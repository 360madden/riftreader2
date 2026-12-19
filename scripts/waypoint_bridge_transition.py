"""Locate possible inter-read shell contact on archived bridge crossings.

Preserve every recorded endpoint. Compare straight chords to a conditional
upward bend following the exact deck seams, without inferring live contact.
"""
import argparse
from fractions import Fraction
from itertools import pairwise
import json
import math
from pathlib import Path
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import waypoint_recorded_support as recorded
from scripts.verify_navigation_sweep import _dot, _sub, read_mesh
from scripts.waypoint_navigation_candidate import MAX_CANDIDATE_BYTES, _read_document
from scripts.waypoint_support_contact import _under_cap
from scripts.waypoint_surface_profile import _point, profile
from scripts.waypoint_terrain_clearance import _key, support_roles, sweep_track

SHELL, OBSTACLE_SHELL, CLEARANCE = .050001, .100001, .30
XZ, Y, MAX_BEND = .010, .020327, .0125


def _at(a, b, t):
    return [x+t*(y-x) for x, y in zip(a, b)]


def edge_witness(a, b, face, radial):
    """Exhibit a strictly overlapping lower sphere and a point on a real edge.

    Solve for the interior closest parameters on two unshifted lines. Then
    try an admissible XZ shift toward the edge. All predicates are rational.
    Failure to find this particular witness does not prove separation.
    """
    x, y, z = _point(a)
    p = (x, y+Fraction(1, 2), z)
    v = _sub(_point(b), _point(a))
    radius = Fraction(1, 2) + Fraction(SHELL)
    best = None
    vertices = list(map(_point, face))
    for i, (q, end) in enumerate(pairwise(vertices + vertices[:1])):
        w, d = _sub(end, q), _sub(q, p)
        vv, vw, ww = _dot(v, v), _dot(v, w), _dot(w, w)
        det = vv*ww - vw*vw
        if not det:
            continue
        t = (_dot(d, v)*ww - _dot(d, w)*vw) / det
        u = (_dot(d, v)*vw - _dot(d, w)*vv) / det
        if not (0 < t < 1 and 0 <= u <= 1):
            continue
        edge = _at(q, end, u)
        delta = [d+t*e-f for d, e, f in zip(p, v, edge)]
        dx, dy, dz = delta
        if dy <= 0:
            continue
        scale = 10**12
        length = Fraction(math.isqrt(int((dx*dx+dz*dz)*scale**2))+1, scale)
        amount = min(Fraction(1), Fraction(radial)/length)
        shift = [-dx*amount, 0, -dz*amount]
        planar2 = (dx+shift[0])**2 + (dz+shift[2])**2
        distance2 = planar2+dy*dy
        if distance2 >= radius**2 or (best and best[0] <= distance2):
            continue
        best = distance2, dict(edge=i, edgeParameter=float(u), segmentParameter=float(t),
                               shiftXYZ=list(map(float, shift)), edgePoint=list(map(float, edge)),
                               gap=math.sqrt(distance2)-float(radius),
                               requiredRiseAtWitness=math.sqrt(radius**2-planar2)-float(dy))
    return best[1] if best else None


def _bend(a, b, deck, floors=None):
    """At every seam interpolate the endpoint residuals from the same model.

    Positive sagitta only. Never lower a point, repair an endpoint, carry a
    trend between legs, extrapolate outside a face, or reduce a stress budget.
    """
    # Do not infer a deck when a different supplied surface covers it.
    if floors is not None:
        x0, x1 = sorted((a[0], b[0]))
        z0, z1 = sorted((a[2], b[2]))
        local = [f for left, right, near, far, f in floors
                 if left <= x1 and right >= x0 and near <= z1 and far >= z0]
        upper = profile([a, b], local, offset=.06, slope_adjusted=True)
        accepted = {_key(f) for f in deck}
        if any(_key(local[s["face"]]) not in accepted for s in upper["sections"]):
            raise ValueError("upper surface leaves the verified deck")
    path = profile([a, b], deck, offset=.06, slope_adjusted=True)
    sections, modeled = path["sections"], path["pointsXYZ"]
    params = sorted({s["end"] for s in sections if 0 < s["end"] < 1})
    if len(modeled) != len(params)+2:
        raise ValueError("ambiguous transition parameters")
    lifts = []
    for t, point in zip(params, modeled[1:-1]):
        linear = _at(modeled[0], modeled[-1], t)
        if math.hypot(point[0]-linear[0], point[2]-linear[2]) > 1e-8:
            raise ValueError("seam mismatch")
        lifts.append((t, max(0., point[1]-linear[1])))
    return lifts


def _bent(a, b, lifts, scale):
    path = [a]
    for t, lift in lifts:
        middle = _at(a, b, t)
        middle[1] += scale*lift
        path.append(middle)
    return path+[b]


def holdout(before, middle, after, deck, floors=None):
    """Test the same bend on a wider interval hiding the middle Y.

    Use along-chord XZ progress, not time. Keep only consecutive readings,
    transitions and a middle projection within the unchanged radial budget.
    The comparison is descriptive: points need not be exactly collinear.
    """
    triplet = before, middle, after
    if any(a["index"]+1 != b["index"] for a, b in pairwise(triplet)):
        return None
    faces = [p["supportFace"] for p in triplet]
    if len(set(faces)) < 2:
        return None
    a, m, b = (p["xyz"] for p in triplet)
    dx, dz = b[0]-a[0], b[2]-a[2]
    if not dx and not dz:
        return None
    t = ((m[0]-a[0])*dx + (m[2]-a[2])*dz)/(dx*dx+dz*dz)
    linear = _at(a, b, t)
    distance = math.hypot(linear[0]-m[0], linear[2]-m[2])
    if not 0 < t < 1 or distance > XZ:
        return None
    shape = [(0, 0)] + _bend(a, b, deck, floors) + [(1, 0)]
    for (lo, left), (hi, right) in pairwise(shape):
        if lo <= t <= hi:
            rise = left+(right-left)*(t-lo)/(hi-lo)
            actual = m[1]-linear[1]
            return dict(index=middle["index"], faces=faces, fraction=t, lateralXZ=distance,
                        modeledBend=rise, observedBend=actual, observedMinusModeled=actual-rise)
    raise ValueError("missing holdout interval")


def _check(points, deck, horizontal, vertical):
    row = sweep_track(points, deck, tracking_error=SHELL,
                      horizontal_error=horizontal, height_error=vertical)
    return dict(separated=row["positiveSeparationProved"], gap=row["approximateLowerBound"],
                face=row["weakestBound"]["face"])


def transition(a, b, deck, ids, obstacles, floors=None):
    """Report only inter-read ambiguities with clear XZ-stressed endpoints."""
    linear = [a, b]
    horizontal = _check(linear, deck, XZ, 0)
    if horizontal["separated"]:
        return None
    endpoints = [_check([p, p], deck, XZ, 0) for p in linear]
    if not all(r["separated"] for r in endpoints):
        return dict(endpointConflict=True, horizontal=horizontal, endpoints=endpoints)
    nominal = _check(linear, deck, 0, 0)
    lifts = _bend(a, b, deck, floors)
    peak = max((y for _, y in lifts), default=0)
    curved = _bent(a, b, lifts, 1)
    lifted = _check(curved, deck, XZ, 0)
    under = _under_cap(linear, deck, XZ, Y, SHELL)
    # Bound the full possible upward bend as an extra symmetric obstacle
    # uncertainty. All remaining deck-body faces and model obstacles stay in.
    obstacle = sweep_track(linear, obstacles, horizontal_error=XZ,
                           height_error=math.nextafter(Y+peak, math.inf),
                           tracking_error=OBSTACLE_SHELL)
    result = dict(endpointConflict=False, xyz=linear, endpoints=endpoints,
                  nominal=nominal, horizontal=horizontal, combined=_check(linear, deck, XZ, Y),
                  bends=lifts, peakBend=peak, bentHorizontal=lifted,
                  bentCombined=_check(curved, deck, XZ, Y),
                  upwardMonotone=under, withinBendBudget=peak <= MAX_BEND,
                  obstacleGap=obstacle["approximateLowerBound"],
                  strictObstacleMarginProved=obstacle["suppliedSurfaceMarginProved"])
    for key, check, radial in (("nominalWitness", nominal, 0), ("horizontalWitness", horizontal, XZ)):
        face = check["face"]
        witness = edge_witness(a, b, deck[face], radial)
        result[key] = dict(meshFace=ids[face], **witness) if witness else None
    if under and lifted["separated"] and peak <= MAX_BEND and obstacle["suppliedSurfaceMarginProved"]:
        # A sufficient peak for this particular shape under XZ stress only.
        lo, hi = 0., 1.
        for _ in range(16):
            mid = (lo+hi)/2
            if _check(_bent(a, b, lifts, mid), deck, XZ, 0)["separated"]:
                hi = mid
            else:
                lo = mid
        result["sufficientPeakXZOnly"] = hi*peak
    return result


def review(summary, model, mesh, receipt_dir, *, summary_sha256, model_sha256, mesh_sha256):
    # Reopen the original receipts, retaining halted and unzoned cohorts.
    replay = recorded.review(summary, model, mesh, receipt_dir, shell=SHELL,
                             summary_sha256=summary_sha256, model_sha256=model_sha256,
                             mesh_sha256=mesh_sha256)
    guide, digest = _read_document(model, MAX_CANDIDATE_BYTES)
    if (digest != replay["modelSha256"] or guide["horizontal"] != XZ or guide["vertical"] != Y):
        raise ValueError("model or stress budget changed")
    body, mesh_hash = read_mesh(mesh, mesh_sha256)
    floors = [[tuple(v) for v in face] for face in guide["supports"]]
    points = guide["proposedXYZ"]
    shape = profile(points, floors, offset=.06, slope_adjusted=True)
    shared, ids = support_roles(floors, body, shape, points=points)
    if not shared or shared != ids or len(ids) != replay["sharedFaces"]:
        raise ValueError("unverified or disconnected deck supports")
    deck = [body[i] for i in ids]
    obstacles = [f for i, f in enumerate(body) if i not in ids] + guide["distinct"]
    if not obstacles or mesh_hash != replay["meshSha256"]:
        raise ValueError("missing obstacles or changed body")
    boxes = []
    for face in floors:
        x, _, z = zip(*face)
        boxes.append((min(x), max(x), min(z), max(z), face))
    results = {}
    for name, leg in replay["results"].items():
        samples = leg["samples"]
        if not samples:
            continue
        chords, cases, breaks = 0, [], 0
        for before, after in pairwise(samples):
            if before["index"]+1 != after["index"]:
                breaks += 1
                continue
            chords += 1
            result = transition(before["xyz"], after["xyz"], deck, ids, obstacles, boxes)
            if result is not None:
                cases.append(dict(segment=before["index"], fromMeshFace=before["supportFace"],
                                  toMeshFace=after["supportFace"], **result))
        holdouts = [test for trio in zip(samples, samples[1:], samples[2:])
                    if (test := holdout(*trio, deck, boxes)) is not None]
        results[name] = dict(cohort=leg["cohort"], identity=leg["identity"], holdouts=holdouts,
                             sourceSha256=leg["sourceSha256"], sourceRecord=leg["sourceRecord"],
                             sampleCount=len(samples), chords=chords, omittedGaps=breaks,
                             nominalSampleFailures=[s["index"] for s in samples
                                                    if not s["stress"]["nominal"]["positive"]],
                             horizontalSampleFailures=[s["index"] for s in samples
                                                       if not s["stress"]["horizontal"]["positive"]],
                             combinedSampleFailures=sum(not s["stress"]["both"]["positive"]
                                                        for s in samples),
                             unresolvedHorizontalChords=cases)
    if not any(leg["chords"] for leg in results.values()):
        raise ValueError("no consecutive deck readings")
    positive = [row for leg in results.values() for row in leg["holdouts"] if row["modeledBend"] > 1e-8]
    stats = dict(positiveModel=len(positive), observedAboveChord=sum(r["observedBend"] > 0 for r in positive),
                 belowModeled=sum(r["observedMinusModeled"] < 0 for r in positive))
    return dict(schema="rr2.bridge-transition/1", holdoutCounts=stats, modelSha256=digest, meshSha256=mesh_hash,
                summarySha256=replay["summarySha256"], deckFaceIds=ids,
                obstacleFaces=len(obstacles), shell=SHELL, obstacleShell=OBSTACLE_SHELL,
                obstacleMargin=CLEARANCE, verticalError=Y, horizontalError=XZ, bendBudget=MAX_BEND,
                results=results, STOP=True, inputSent=False, executionEligible=False,
                worldCollisionVerified=False, navigationQualified=False, simulationOnly=True,
                scope="Chords and upward bends are hypotheses between historical observations. "
                      "Only XZ-unresolved chords with clear endpoints receive the seam sensitivity test. "
                      "Additional full stress includes Y on top of the measured residuals. Face fields "
                      "index deckFaceIds. Obstacles are remaining body and supplied model triangles only. "
                      "No physical contact, motion, world coverage or passage is established.")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("summary", "model", "mesh"):
        parser.add_argument(name, type=Path)
        parser.add_argument("--"+name+"-sha256", required=True)
    parser.add_argument("--receipt-dir", type=Path, required=True)
    try:
        print(json.dumps(review(**vars(parser.parse_args(argv))), indent=2, allow_nan=False))
    except (ValueError, OSError, TypeError, KeyError, IndexError, AttributeError, OverflowError) as exc:
        print(f"Invalid transition evidence: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
