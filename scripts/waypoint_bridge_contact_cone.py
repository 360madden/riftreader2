"""Classify possible *directions* of contact on the archived Watch deck.

A failed support-shell sweep stays failed. Test whether every point able to
touch the capsule would push along a vector within 30 degrees of up under
a frictionless closest-point hypothesis. This is geometry, not an engine
response, collision filter, force, travel permission or verified contact.
"""
import argparse
from collections import Counter
from itertools import pairwise
import json
import math
from pathlib import Path
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import waypoint_bridge_fence as pins
from scripts import waypoint_recorded_support as recorded
from scripts.verify_navigation_sweep import _axes, _box, _cross, _dot, _sub, player_support_sweep, read_mesh, sweep
from scripts.waypoint_bridge_transition import SHELL, OBSTACLE_SHELL, CLEARANCE, XZ, Y
from scripts.waypoint_navigation_candidate import MAX_CANDIDATE_BYTES, _read_document
from scripts.waypoint_surface_profile import profile
from scripts.waypoint_terrain_clearance import support_roles, sweep_track

HISTORY = "C0FB88A67CEA42C15AAAD57177D1EEC5A227973404B250B19CF97D42426CB688"


def _cone(axis, cap, face, radial, radius):
    """Integer separating plane against the part of a ball outside a cone.

    Take n pointing up and tilted less than 30 degrees. For ANY vector v
    with |v| <= R and vy <= |v| cos(30), n.v is at most
    R * (ny cos(30) + |nXZ| sin(30)). Compare that support value with the
    *minimum* projection of cap - triangle, including the full XZ disk.
    The lower edge of the shifted spine suffices because ny > 0. Absolute
    coordinate scale cancels. cos(30) is rounded up, sin(30) is exactly 1/2.
    """
    x, y, z = n = axis if axis[1] >= 0 else tuple(-v for v in axis)
    h2 = x*x+z*z
    if 3*h2 >= y*y:
        return False
    low = min(_dot(n, p) for p in cap)-max(_dot(n, v) for v in face)
    rest = 10**9*low-866025404*radius*y
    return rest > 0 and (2*rest)**2 > (10**9*(radius+2*radial))**2*h2


def classify(points, deck, *, player_1182=False):
    """Cover entire chords, including contacts with neighboring seam features."""
    if type(player_1182) is not bool:
        raise ValueError("expected an explicit capsule selection")
    separate = player_support_sweep if player_1182 else sweep
    values = [XZ, Y, SHELL]
    for v in list(points)+[v for face in deck for v in face]:
        if len(v) != 3 or any(type(x) not in (float, int) or not -1e7 <= x <= 1e7 for x in v):
            raise ValueError("invalid point")
        values.extend(v)
    if len(points) < 2 or not deck or len(points)*len(deck) > 2_000_000:
        raise ValueError("missing or oversized geometry")
    scale = math.lcm(100_000_000, *(v.as_integer_ratio()[1] for v in values))

    def scaled(x):
        n, d = x.as_integer_ratio()
        return n*(scale//d)

    lower_radius = scale//4 if player_1182 else scale//2

    def lower(p):
        x, y, z = map(scaled, p)
        return x, y+lower_radius-scaled(Y), z

    radial = scaled(XZ)
    radius = lower_radius+scaled(SHELL)+scale//100_000_000
    faces = [[tuple(map(scaled, v)) for v in f] for f in deck]
    boxes = [_box(f) for f in faces]
    counts = Counter()
    for i, (a, b) in enumerate(pairwise(map(lower, points))):
        x0, x1, _, _, z0, z1 = _box([a, b])
        for j, (left, right, _, _, near, far) in enumerate(boxes):
            if max(left-x1, x0-right, near-z1, z0-far) > radius+radial:
                counts["outsideXZ"] += 1
                continue
            f = faces[j]
            normal = _cross(_sub(f[1], f[0]), _sub(f[2], f[0]))
            if _cone(normal, (a, b), f, radial, radius):
                counts["facePlane"] += 1
            elif any(_cone(n, (a, b), f, radial, radius) for n in _axes([a, b, b, a], f)):
                counts["alternatePlane"] += 1
            elif separate(points[i:i+2], [deck[j]], horizontal_error=XZ, height_error=Y,
                          tracking_error=SHELL)["positiveSeparationProved"]:
                counts["separate"] += 1
            else:
                counts["unresolved"] += 1
    return counts


def tangent(point, face, radius):
    """Diagnostic upper tangent foot height at XZ. Never use observed Y.

    Maximize qy + sqrt(R² - |qXZ-pXZ|²) over the triangle. A maximum is
    either tangent to the plane, tangent along one edge, or at a vertex.
    Use floating point only for residuals and feature attribution.
    """
    x, _, z = point
    a, b, c = face
    nx, ny, nz = normal = _cross(_sub(b, a), _sub(c, a))
    if not ny:
        raise ValueError("vertical support")
    distance = radius/math.copysign(math.hypot(*normal), ny)
    qx, qz = x-distance*nx, z-distance*nz
    candidates = []
    inside = True
    for u, v in ((a, b), (b, c), (c, a)):
        dx, dy, dz = edge = _sub(v, u)
        if ((qz-u[2])*dx-(qx-u[0])*dz)*ny >= 0:
            inside = False
        sq = dx*dx+dz*dz
        t = ((x-u[0])*dx+(z-u[2])*dz)/sq
        rest = radius**2-(x-u[0]-t*dx)**2-(z-u[2]-t*dz)**2
        if rest < 0:
            continue
        at = max(0., min(1., t+math.sqrt(rest/sq)*dy/math.hypot(*edge)))
        height2 = radius**2-(x-u[0]-at*dx)**2-(z-u[2]-at*dz)**2
        if height2 >= 0:
            candidates.append((u[1]+at*dy+math.sqrt(height2)-.5,
                               "edge" if 0 < at < 1 else "vertex"))
    if inside:
        y = a[1]-((qx-a[0])*nx+(qz-a[2])*nz)/ny
        candidates.append((y+distance*ny-.5, "face"))
    return max(candidates, default=None)


def residuals(samples, deck, ids, *, radius=.5):
    values, kinds, changed = [], Counter(), 0
    faces = [(i, f, _box(f)) for i, f in zip(ids, deck)]
    for s in samples:
        x, y, z = p = s["xyz"]
        candidates = []
        for i, f, (left, right, _, _, near, far) in faces:
            if max(left-x, x-right, near-z, z-far) <= radius+SHELL:
                result = tangent(p, f, radius+SHELL)
                if result is not None:
                    candidates.append((result[0]+(.5-radius), result[1], i))
        level, feature, chosen = max(candidates)
        kinds[feature] += 1
        changed += chosen != s["supportFace"]
        values.append(y-level)
    return dict(samples=len(values), features=kinds, differentFromVerticalFace=changed,
                minObservedMinusTangent=min(values), maxObservedMinusTangent=max(values),
                meanObservedMinusTangent=math.fsum(values)/len(values))


def assess(points, deck, obstacles):
    budgets = dict(horizontal_error=XZ, height_error=Y)
    counts = classify(points, deck)
    core = sweep_track(points, deck, **budgets)
    shell = sweep_track(points, deck, **budgets, tracking_error=SHELL)
    other = sweep_track(points, obstacles, **budgets, tracking_error=OBSTACLE_SHELL)
    return dict(chords=len(points)-1, pairs=counts, coneProved=not counts["unresolved"],
                coreClear=core["positiveSeparationProved"], coreGap=core["approximateLowerBound"],
                shellClear=shell["positiveSeparationProved"], shellGap=shell["approximateLowerBound"],
                obstacleClear=other["suppliedSurfaceMarginProved"], obstacleGap=other["approximateLowerBound"])


def assess_player(points, deck, ids, obstacles, boxes):
    """Compare measured foot contact and conservative obstacle clearance.

    Only the verified deck faces may supply support. Retain the larger
    planner radius and cover the full observed height for every obstacle.
    A support-only ambiguity is still a stop, including at seams.
    """
    from scripts.waypoint_bridge_corridor import _box_gap
    from scripts.waypoint_bridge_contact_fit import _height_check
    if len(ids) != len(deck) or len(set(ids)) != len(ids) or not boxes or not all(boxes.values()):
        raise ValueError("missing or ambiguous surface inventory")

    def distance(xz, y, shell):
        result = player_support_sweep(points, deck, horizontal_error=xz, height_error=y, tracking_error=shell)
        weakest = result["weakestBound"]
        return dict(clear=result["positiveSeparationProved"], gap=result["approximateLowerBound"],
                    chord=weakest["segment"], meshFace=ids[weakest["face"]])

    core = distance(XZ, Y, 0)
    shell = distance(XZ, Y, SHELL)
    nominal = distance(0, 0, SHELL)
    radial = distance(XZ, 0, SHELL)
    counts = classify(points, deck, player_1182=True)
    other = _height_check({"track": points}, obstacles)
    box_gap = min(_box_gap(points, rows, tall=True) for rows in boxes.values())
    obstacle_clear = other["representedMarginProved"] and box_gap > CLEARANCE
    if not obstacle_clear:
        status = "obstacle-margin-unresolved"
    elif not core["clear"]:
        status = "bare-deck-unresolved"
    elif not shell["clear"]:
        status = "direction-unresolved" if counts["unresolved"] else "possible-upward-shell-contact"
    else:
        status = "separated-from-supplied-geometry"
    return dict(chords=len(points)-1, pairs=counts, coneProved=not counts["unresolved"],
                contactClass=status, coreClear=core["clear"], coreGap=core["gap"],
                shellClear=shell["clear"], shellGap=shell["gap"], nominal=nominal, radial=radial,
                combined=shell, obstacleClear=obstacle_clear, boxGap=box_gap,
                triangleGap=other["minObstacleBound"], obstacleGap=min(box_gap, other["minObstacleBound"]))


def review(summary, model, mesh, replay, receipt_dir, *, player_1182=False):
    observed = recorded.review(summary, model, mesh, receipt_dir, shell=SHELL, summary_sha256=HISTORY,
                               model_sha256=pins.MODEL, mesh_sha256=pins.MESH)
    guide, digest = _read_document(model, MAX_CANDIDATE_BYTES)
    simulation, replay_sha = _read_document(replay, MAX_CANDIDATE_BYTES)
    body, body_sha = read_mesh(mesh, pins.MESH)
    if (digest != pins.MODEL or replay_sha != pins.REPLAY or simulation["model"] != digest
            or guide["horizontal"] != XZ or guide["vertical"] != Y
            or simulation["horizontal"] != XZ or simulation["vertical"] != Y):
        raise ValueError("model or replay mismatch")
    floors = [[tuple(v) for v in face] for face in guide["supports"]]
    path = guide["proposedXYZ"]
    profile_data = profile(path, floors, offset=.06, slope_adjusted=True)
    repeated, ids = support_roles(floors, body, profile_data, points=path)
    if repeated != ids or len(ids) != observed["sharedFaces"] or not ids:
        raise ValueError("support roles unresolved")
    deck = [body[i] for i in ids]
    obstacles = [f for i, f in enumerate(body) if i not in ids]+guide["distinct"]
    extra = {}
    if player_1182:
        from scripts import waypoint_bridge_corridor as corridor, waypoint_player_support_1182 as player
        root = Path(model).parent.parent
        observed_player = player.review(root)
        capsule = observed_player["capsule"]
        if (capsule["radius"] != .25 or capsule["height"] != 2.200000047683716
                or capsule["lowerCenterLocalXYZ"] != [0., .25, 0.]
                or capsule["upperCenterLocalXYZ"] != [0., 1.9500000476837158, 0.]
                or len(ids) != 76 or len(obstacles) != 714):
            raise ValueError("changed 1182 dimensions or bridge inventory")
        boxes = corridor._bodies(root/"livecheck-archive-02", guide)
        extra = dict(playerEvidence=observed_player["reportSha256"], totalHeight=capsule["height"],
                     obstacleRadius=.5, obstacleHeightAtLeast=2.200000048, boxCount=sum(map(len, boxes.values())),
                     currentFrameContactQualified=False, liveBridgeObserved=False)

    def evaluate(points):
        return (assess_player(points, deck, ids, obstacles, boxes) if player_1182
                else assess(points, deck, obstacles))

    historical, modeled = {}, {}
    radius = .25 if player_1182 else .5
    for name, leg in observed["results"].items():
        samples = leg["samples"]
        if not samples:
            continue
        if any(a["index"]+1 != b["index"] for a, b in pairwise(samples)):
            raise ValueError("noncontiguous deck observations")
        historical[name] = dict(cohort=leg["cohort"], sourceSha256=leg["sourceSha256"],
                                sourceRecord=leg["sourceRecord"], identity=leg["identity"],
                                **residuals(samples, deck, ids, radius=radius),
                                **evaluate([s["xyz"] for s in samples]))
    for name, track in simulation["results"].items():
        modeled[name] = evaluate(track["continuousXYZ"])
    if not historical or not modeled:
        raise ValueError("missing records")
    if player_1182:
        extra.update(measuredLegClasses=Counter(r["contactClass"] for r in historical.values()),
                     simulatedTrackClasses=Counter(r["contactClass"] for r in modeled.values()))
    return dict(schema="rr2.bridge-player-contact/1" if player_1182 else "rr2.bridge-contact-cone/1",
                summarySha256=HISTORY, modelSha256=digest,
                replaySha256=replay_sha, meshSha256=body_sha, deckFaces=ids,
                otherBodyFaces=len(body)-len(ids), distinctFaces=len(guide["distinct"]),
                radius=radius, horizontalError=XZ, verticalError=Y, shell=SHELL, obstacleShell=OBSTACLE_SHELL,
                obstacleMargin=CLEARANCE, guard=1e-8, coneDegrees=30, measuredLegs=historical,
                simulatedTracks=modeled, **pins.FLAGS, **extra, contactResponseVerified=False,
                scope="Only the supplied geometry. Raw separation failures "
                      "remain failures. Direction is a geometric bound for possible contacts, not a "
                      "measured response. Historical Y already contains model residuals. Additional "
                      "errors stress the recorded straight chords. No continuity between legs.")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--player-1182", action="store_true",
                        help="Use pinned LEGION player dimensions on deck surfaces, retain wide obstacles")
    for field in ("summary", "model", "mesh", "replay", "receipt_dir"):
        parser.add_argument(field, type=Path)
    try:
        report = review(**vars(parser.parse_args(argv)))
        print(json.dumps(report, allow_nan=False, indent=2))
        return 0
    except (ValueError, TypeError, AttributeError, OSError, IndexError, KeyError, ArithmeticError) as exc:
        print(f"Invalid bridge contact evidence: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
