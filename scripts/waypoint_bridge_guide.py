"""Offline Watch bridge guide heights. Never rewrite measured XYZ or release STOP.

The historical .060 floor model and the planner's required Y envelope are
separate. Observed Y participates only in comparisons after construction.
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

from scripts import waypoint_bridge_fence as pins, waypoint_recorded_support as recorded
from scripts.verify_navigation_sweep import _axes, _box, _cross, _dot, _sub, read_mesh
from scripts.waypoint_bridge_contact_cone import HISTORY
from scripts.waypoint_bridge_transition import XZ, Y, SHELL, OBSTACLE_SHELL, CLEARANCE
from scripts.waypoint_buried_faces import _area, _clip
from scripts.waypoint_navigation_candidate import MAX_CANDIDATE_BYTES, _read_document
from scripts.waypoint_support_contact import _under_cap
from scripts.waypoint_support_margin import endpoint_example
from scripts.waypoint_surface_profile import _point, profile
from scripts.waypoint_terrain_clearance import _key, support_roles, sweep_track

# Reserve FCL's contact band in addition to the integer sweep guard and
# allow another guard for construction. Only the integer recheck decides.
R = .5 + SHELL + 5e-7 + 2e-8
ERRORS = dict(horizontal_error=XZ, height_error=Y)


def _covered(a, b, floors):
    """Prove near-height floor coverage over the complete XZ error disk.

    Subtract projected shallow faces from the chord plus a square enclosing
    the disk. Restrict each face to the height band about the longitudinal
    floor plane. Projecting the XZ error onto that plane costs at most XZ
    in Y because the chord grade is below one. Exact homogeneous (X,Z,1)
    clipping permits overlaps but no holes, including inside a segment.
    """
    x0, x1, _, _, z0, z1 = _box([a, b])
    x, y, z = _point(a)
    dx, dy, dz = _sub(_point(b), (x, y, z))
    norm = dx*dx + dz*dz
    if 3*dy*dy > norm:
        return False
    h = Fraction(XZ)
    width = Fraction(Y)-h
    gx, gz = (dy*dx/norm, dy*dz/norm) if norm else (0, 0)
    left, right = Fraction(x0)-h, Fraction(x1)+h
    near, far = Fraction(z0)-h, Fraction(z1)+h
    strip = [(left, near, 1), (right, near, 1), (right, far, 1), (left, far, 1)]
    if norm:
        center = dx*z-dz*x
        reach = h*(abs(dx)+abs(dz))
        strip = _clip(strip, [(-dz, dx, reach-center), (dz, -dx, reach+center)])
    remaining = [strip]
    for (lo, hi, _, _, front, back), face in floors:
        if max(x0-hi, lo-x1, z0-back, front-z1) > XZ+1e-8:
            continue
        u, v, w = face
        nx, ny, nz = _cross(_sub(v, u), _sub(w, u))
        if not ny or 3*(nx*nx+nz*nz) > ny*ny:
            continue
        cuts = []
        for p, q, other in ((u, v, w), (v, w, u), (w, u, v)):
            i, j = p[0], p[2]
            ex, ez = q[0]-i, q[2]-j
            sign = 1 if ex*(other[2]-j)-ez*(other[0]-i) > 0 else -1
            cuts.append((-sign*ez, sign*ex, sign*(ez*i-ex*j)))
        sx, sz = -nx/ny, -nz/ny
        diff = u[1]-sx*u[0]-sz*u[2]-(y-gx*x-gz*z)
        cuts.extend([(sx-gx, sz-gz, width+diff), (gx-sx, gz-sz, width-diff)])
        keep = []
        for cell in remaining:
            for cut in cuts:
                outside = _clip(cell, [tuple(-c for c in cut)])
                if _area(outside):
                    keep.append(outside)
                cell = _clip(cell, [cut])
                if not _area(cell):
                    break
        if not keep:
            return True
        if len(keep) > 128:
            raise ValueError("excessive floor fragmentation")
        remaining = keep
    return False


def _need(a, b, face):
    """Sufficient simultaneous Y change at both ends of one affine chord.

    Normalize separating axes to ny=1. A sphere contributes R*|n| and
    the horizontal disk contributes XZ*|nXZ|. On an infinite plane this
    gives R*sqrt(1+grade²) + XZ*grade. Edge and vertex axes avoid extending
    sloping triangles to infinity. No fitted height or sampled Y is used.
    """
    spine = [(p[0], p[1]+dy, p[2]) for p, dy in
             ((a, .5-Y), (a, 1.3+Y), (b, 1.3+Y), (b, .5-Y))]
    vertices = [_sub(p, a) for p in face]
    delta = _sub(b, a)
    best = math.inf
    for nx, ny, nz in _axes(spine, face):
        if not ny:
            continue
        axis = nx/ny, 1., nz/ny
        required = (max(_dot(axis, q) for q in vertices)-min(_dot(axis, delta), 0)
                    + XZ*math.hypot(axis[0], axis[2]) + R*math.hypot(*axis) - .5 + Y)
        best = min(best, required)
    return best


def _envelope(nominal, deck):
    path = nominal
    boxes = [_box(f) for f in deck]
    weakest = None
    for _ in range(12):
        change = [0.]*len(path)
        # The nearest edge axes can change when adjacent heights change.
        # Refine only a failing pair, then recheck every chord and triangle.
        for i, (a, b) in enumerate(pairwise(path)):
            if weakest and i != weakest["segment"]:
                continue
            x0, x1, _, _, z0, z1 = _box([a, b])
            for j in ([weakest["face"]] if weakest else range(len(deck))):
                left, right, _, _, near, far = boxes[j]
                if max(x0-right, left-x1, z0-far, near-z1) <= R+XZ:
                    rise = _need(a, b, deck[j])
                    change[i] = max(change[i], rise)
                    change[i+1] = max(change[i+1], rise)
        path = [[x, y+d, z] for (x, y, z), d in zip(path, change)]
        # Propagate the upper constraints both ways. A grade of 1/2
        # keeps tiny adjacent intervals strictly below the 30-degree cap.
        for direction in (path, path[::-1]):
            for a, b in pairwise(direction):
                b[1] = max(b[1], a[1]-.5*math.hypot(b[0]-a[0], b[2]-a[2]))
        proof = sweep_track(path, deck, tracking_error=SHELL, **ERRORS)
        if proof["positiveSeparationProved"]:
            break
        weakest = proof["weakestBound"]
    return path, proof


def plan(points, floors, deck, obstacles):
    """Geometry only. Require independently selected floor and obstacle roles."""
    if not deck or not obstacles or not 2 <= len(points) <= 512:
        raise ValueError("missing or excessive guide geometry")
    floor = profile(points, floors, offset=0)["pointsXYZ"]
    model = profile(points, floors, offset=.060, slope_adjusted=True)
    nominal = model["pointsXYZ"]
    accepted = {_key(face) for face in deck}
    if not any(s["end"] > s["start"] and _key(floors[s["face"]]) in accepted
               for s in model["sections"]):
        raise ValueError("guide does not cross the selected deck")
    if (model["maxSlopeDegrees"] > 30 or [p[::2] for p in floor] != [p[::2] for p in nominal]
            or len(nominal)*max(map(len, (deck, floors, obstacles))) > 2_000_000):
        raise ValueError("ambiguous, steep or excessive floor")
    if len(nominal) == 1:
        floor.append(floor[0])
        nominal.append(nominal[0])
    boxes = [(_box(f), tuple(map(_point, f))) for f in floors]
    if not all(_covered(a, b, boxes) for a, b in pairwise(floor)):
        raise ValueError("unsupported uncertainty footprint")
    # _under_cap uses the lower endpoint against the whole interval's
    # box. Partition long grades exactly without changing the polyline.
    pieces = [_point(nominal[0])]
    for a, b in pairwise(map(_point, nominal)):
        count = max(1, math.ceil(4*abs(a[1]-b[1])))
        if count > 64:
            raise ValueError("excessive deck interval")
        pieces.extend(tuple(x+(y-x)*i/count for x, y in zip(a, b)) for i in range(1, count+1))
    if not _under_cap(pieces, deck, XZ, Y, SHELL):
        raise ValueError("unverified deck support under capsule")
    planner, proof = _envelope(nominal, deck)
    if any(3*dy*dy > dx*dx+dz*dz for a, b in pairwise(planner)
           for dx, dy, dz in [_sub(_point(a), _point(b))]):
        raise ValueError("excessive planner grade")
    raw = sweep_track(points, deck, tracking_error=SHELL)
    base = sweep_track(nominal, deck, tracking_error=SHELL)
    stressed = sweep_track(nominal, deck, tracking_error=SHELL, **ERRORS)
    # Bound the entire interval between the two models against obstacles.
    delta = max(q[1]-p[1] for p, q in zip(nominal, planner))
    margin = sweep_track(nominal, obstacles, horizontal_error=XZ, tracking_error=OBSTACLE_SHELL,
                         height_error=math.nextafter(Y+delta, math.inf))
    # Preserve repeated observations and their order, even while stationary.
    errors = []
    it = iter(planner)
    knot = next(it)
    for x, y, z in points:
        while knot[0] != x or knot[2] != z:
            knot = next(it, None)
            if knot is None:
                raise ValueError("guide lost an input XZ")
        errors.append(y-knot[1])
    outside = [i for i, e in enumerate(errors) if abs(e) > Y]
    # If a band must include observed Y, the same Y with any permitted
    # horizontal shift belongs to it. Such a contact contradicts clearance
    # independently of planner choice. No witness is not proof of fit.
    conflicts = []
    for i in outside:
        for j, face in enumerate(deck):
            example = endpoint_example(points[i], face, XZ, 0., SHELL)
            if example and example["overlaps"]:
                conflicts.append(dict(index=i, deckIndex=j, **example))
                break
    return dict(nominalXYZ=nominal, plannerXYZ=planner, rawChordGap=raw["approximateLowerBound"],
                nominalGap=base["approximateLowerBound"], nominalStressGap=stressed["approximateLowerBound"],
                nominalClear=base["positiveSeparationProved"], nominalStressClear=stressed["positiveSeparationProved"],
                plannerGap=proof["approximateLowerBound"], plannerShellClear=proof["positiveSeparationProved"],
                obstacleGap=margin["approximateLowerBound"], obstacleClear=margin["suppliedSurfaceMarginProved"],
                maxPlannerMinusNominalY=delta, samples=len(errors), minSourceMinusPlannerY=min(errors),
                maxSourceMinusPlannerY=max(errors), outsideBand=outside, sourceXZConflicts=conflicts,
                **pins.FLAGS, contactResponseVerified=False)


def review(model, mesh, source, receipt_dir=None):
    guide, digest = _read_document(model, MAX_CANDIDATE_BYTES)
    if digest != pins.MODEL:
        raise ValueError("unrecognized bridge floor")
    body, mesh_sha = read_mesh(mesh, pins.MESH)
    floors = [[tuple(p) for p in f] for f in guide["supports"]]
    proposed = guide["proposedXYZ"]
    surface = profile(proposed, floors, offset=.060, slope_adjusted=True)
    repeated, ids = support_roles(floors, body, surface, points=proposed)
    if repeated != ids or len(ids) != 76:
        raise ValueError("unverified deck roles")
    deck = [body[i] for i in ids]
    obstacles = [f for i, f in enumerate(body) if i not in ids]+guide["distinct"]
    results = {}
    if receipt_dir is None:
        doc, source_sha = _read_document(source, MAX_CANDIDATE_BYTES)
        if (doc["schema"] != "riftworld.obstacle-route-worker-input/1"
                or doc["capsule"] != dict(agentRadius=.5, agentHeight=1.8)):
            raise ValueError("expected sparse bridge guide")
        results["sparse"] = plan(doc["points"], floors, deck, obstacles)
    else:
        history = recorded.review(source, model, mesh, receipt_dir, shell=SHELL,
                                  summary_sha256=HISTORY, model_sha256=digest, mesh_sha256=mesh_sha)
        source_sha = history["summarySha256"]
        for name, leg in history["results"].items():
            samples = leg["samples"]
            if not samples:
                continue
            if any(a["index"]+1 != b["index"] for a, b in pairwise(samples)):
                raise ValueError("noncontiguous observations")
            result = plan([s["xyz"] for s in samples], floors, deck, obstacles)
            results[name] = dict(cohort=leg["cohort"], sourceSha256=leg["sourceSha256"],
                                 sourceRecord=leg["sourceRecord"], firstIndex=samples[0]["index"],
                                 identity=leg["identity"], **result)
    if not results:
        raise ValueError("empty bridge sample")
    return dict(schema="rr2.bridge-guide/1", modelSha256=digest, meshSha256=mesh_sha,
                sourceSha256=source_sha, deckFaces=ids, obstacleFaces=len(obstacles),
                horizontalError=XZ, heightError=Y, shell=SHELL, obstacleShell=OBSTACLE_SHELL,
                obstacleMargin=CLEARANCE, results=results, **pins.FLAGS, contactResponseVerified=False,
                scope="Supplied deck and distinct model triangles only. Sparse inputs supply coordinates "
                      "only. Geometry does not establish world coverage, support response or traversal. "
                      "Source Y is held out. Band misses index inputs from zero within each leg.")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("model", "mesh", "source"):
        parser.add_argument(field, type=Path)
    parser.add_argument("--receipt-dir", type=Path, help="review a pinned history instead of sparse goals")
    try:
        report = review(**vars(parser.parse_args(argv)))
        print(json.dumps(report, allow_nan=False, indent=2))
        return 0
    except (ValueError, TypeError, AttributeError, OSError, IndexError, KeyError, ArithmeticError) as exc:
        print(f"Invalid bridge guide: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
