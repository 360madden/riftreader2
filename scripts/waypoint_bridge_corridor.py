"""Build a stopped, modeled West–Watch–Plaza corridor for waypoint_corridor.

Reassemble the original observations unchanged. Emit a second, fully modeled
polyline with an explicit source-goal map. No input route or physical proof.
"""
import argparse
from itertools import pairwise
import json
import math
from pathlib import Path
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import waypoint_bridge_fence as pins, waypoint_bridge_guide as guide
from scripts.verify_navigation_sweep import _box, _sub, read_mesh
from scripts.waypoint_corridor import assemble, join_approach, substitute
from scripts.waypoint_navigation_candidate import _read_document, MAX_CANDIDATE_BYTES
from scripts.waypoint_surface_profile import _point, profile
from scripts.waypoint_terrain_clearance import support_roles, sweep_track

FIXTURES = Path(__file__).resolve().parents[1]/"tests"/"fixtures"
WEST = "0D036B81CACB366A16F37AB06E08829B60620719BD489546100964BF5AAF1472"
RESIDUAL = "6EC2518B7474F5234A868229EF695C0A2B15565C7F873FB200643E13FF44B432"


def _pinned(path, sha):
    data, digest = _read_document(path, MAX_CANDIDATE_BYTES)
    if digest != sha:
        raise ValueError("changed "+path.name)
    return data


def _source(model):
    def fixture(name):
        key = "tests\\fixtures\\" + name
        return _pinned(FIXTURES/name, model["pins"][key])

    east = substitute(fixture("watch_bridge_plaza.json"), fixture("watch_east_detour.json"))
    west = _pinned(FIXTURES/"watch_west_approach.json", WEST)
    route = join_approach(east, west, 92)
    fence = pins.audit_corridor(route, requested_goal=route["pointCount"]-1)
    if (route["pointsXYZ"] != model["proposedXYZ"] or not fence["requestedGoalFenced"]
            or route["junction"]["tripIndex"] != model["guide92"]):
        raise ValueError("unrecognized source or fence")
    return route, fence


def _map_goals(goals, knots):
    """Carry every XZ observation forward, including repeated junction reads."""
    indices, out = [], []
    cursor = 0
    for i, (x, y, z) in enumerate(goals):
        if i and goals[i-1][::2] == [x, z]:
            out.append(out[-1][:])
        else:
            while cursor < len(knots):
                node = knots[cursor]
                out.append(node)
                cursor += 1
                if node[::2] == [x, z]:
                    break
            else:
                raise ValueError("omitted or reordered source goal")
        indices.append(len(out)-1)
    if cursor != len(knots) or indices[0] != 0:
        raise ValueError("wrong guide endpoints")
    return out, indices


def _project(points, floors, body):
    model = profile(points, floors, offset=.060, slope_adjusted=True)
    repeated, ids = support_roles(floors, body, model, points=points)
    if repeated != ids or len(ids) != 76 or model["maxSlopeDegrees"] > 30:
        raise ValueError("unresolved deck roles or grade")
    deck = [body[i] for i in ids]
    nominal = model["pointsXYZ"]
    # Distinct exact seams can round to identical binary64 XZ. The bare
    # floor and slope profile then have different multiplicities. Check
    # coverage on the bare floor; retain *every* slope knot in the sweep.
    floor = []
    for p in profile(points, floors, offset=0)["pointsXYZ"]:
        if floor and p[::2] == floor[-1][::2]:
            if abs(p[1]-floor[-1][1]) > 1e-8:
                raise ValueError("discontinuous rounded seam")
            floor[-1][1] = max(floor[-1][1], p[1])
        else:
            floor.append(p)
    if [p[::2] for p in floor] != [p[::2] for i, p in enumerate(nominal)
                                  if not i or nominal[i-1][::2] != p[::2]]:
        raise ValueError("floor and slope footprints differ")
    boxes = [(_box(f), tuple(map(_point, f))) for f in floors]
    if not all(guide._covered(a, b, boxes) for a, b in pairwise(floor)):
        raise ValueError("uncovered floor footprint")
    # Split long grades in half exactly to tighten the under-cap box bound.
    pieces = [_point(nominal[0])]
    for a, b in pairwise(map(_point, nominal)):
        pieces.extend([tuple((u+v)/2 for u, v in zip(a, b)), b])
    if not guide._under_cap(pieces, deck, guide.XZ, guide.Y, guide.SHELL):
        raise ValueError("unverified support direction")
    planner, proof = guide._envelope(nominal, deck)
    if not proof["positiveSeparationProved"]:
        raise ValueError("unresolved support envelope")
    path, indices = _map_goals(points, planner)
    if any(3*dy*dy > dx*dx+dz*dz for a, b in pairwise(map(_point, path))
           for dx, dy, dz in [_sub(b, a)]):
        raise ValueError("excessive planner grade")
    differences = [path[j][1]-p[1] for j, p in zip(indices, points)]
    if max(map(abs, differences)) > guide.Y:
        raise ValueError("source goal outside modeled height band")
    return path, indices, nominal, ids, differences


def _box_gap(path, bounds, *, tall=False):
    """Lower bound all cylinder cores and other supplied body boxes."""
    # The wider planner capsule also encloses the measured 1182 player
    # when its spine reaches Y+1.700001. Keep the same lower cap.
    upper = 1.700001 if tall else 1.3
    best = math.inf
    for a, b in pairwise(path):
        x, u, y, v, z, w = _box([a, b])
        for (lo, bottom, near), (hi, top, far) in bounds:
            dx, dz = max(0, x-hi, lo-u), max(0, z-far, near-w)
            dy = max(0, y+.5-guide.Y-top, bottom-v-upper-guide.Y)
            dist = math.hypot(max(0, math.hypot(dx, dz)-guide.XZ), dy)
            best = min(best, dist)
    return best-.5-guide.OBSTACLE_SHELL-1e-7


def _bodies(archive, model):
    meshes = []
    for z in (2816, 3072):
        name = f"world_6912_{z}.cdr.bodies.json"
        key, = [k for k in model["pins"] if k.endswith("\\"+name)]
        data = _pinned(archive/name, model["pins"][key])
        meshes.extend(r["boundsXYZ"] for r in data["bodies"] if r["kind"] == "mesh")
    other = _pinned(archive/"typed-residual-bounds.json", RESIDUAL)
    bounds = [r["boundsXYZ"] for r in other["rows"]]
    if (len(meshes), len(model["core"]), len(bounds)) != (415, 195, 15):
        raise ValueError("incomplete represented body inventory")
    return dict(westMesh=meshes, cylinderCore=model["core"], westResidual=bounds)


def _document(source, path, indices):
    sections = []
    for item in source["sections"]:
        lo, hi = indices[item["first"]], indices[item["last"]]
        sections.append(dict(kind="modeled", name=item["name"], source="derived from "+item["source"],
                             sourceSha256=item["sourceSha256"], pointsXYZ=path[lo:hi+1]))
    result = dict(schema="rr2.offline-corridor/1", **pins.FLAGS, contactResponseVerified=False,
                  segments=sections, sourceReview=source, goalKnotIndices=indices)
    if assemble(result)["pointsXYZ"] != path:
        raise ValueError("modeled corridor did not reassemble")
    return result


def build(root):
    archive = Path(root)/"livecheck-archive-02"
    model = pins._load(Path(root)/"livecheck-connect-02"/"west-plaza-model.json", pins.MODEL)
    source, fence = _source(model)
    body, mesh_sha = read_mesh(archive/"p0384-body02.obj", pins.MESH)
    floors = [[tuple(p) for p in f] for f in model["supports"]]
    path, indices, nominal, ids, differences = _project(source["pointsXYZ"], floors, body)
    doc = _document(source, path, indices)
    # Check what the existing corridor consumer actually reads, including
    # all former stationary observations, arrivals and section transitions.
    route = assemble(doc)
    points = route["pointsXYZ"]
    deck = [body[i] for i in ids]
    others = [f for i, f in enumerate(body) if i not in ids]+model["distinct"]
    original = sweep_track(nominal, deck, tracking_error=guide.SHELL, **guide.ERRORS)
    support = sweep_track(points, deck, tracking_error=guide.SHELL, **guide.ERRORS)
    floor = sweep_track(points, floors, **guide.ERRORS)
    obstacles = sweep_track(points, others, tracking_error=guide.OBSTACLE_SHELL, **guide.ERRORS)
    boxes = {k: _box_gap(points, v) for k, v in _bodies(archive, model).items()}
    if (not floor["positiveSeparationProved"] or not support["positiveSeparationProved"]
            or not obstacles["suppliedSurfaceMarginProved"] or min(boxes.values()) <= guide.CLEARANCE):
        raise ValueError("unresolved static route geometry")
    return dict(doc, sourceRouteSha256=pins.ROUTE, modelSha256=pins.MODEL, meshSha256=mesh_sha,
                westApproachSha256=WEST, residualSha256=RESIDUAL, sourceFence=fence,
                plannerPointCount=len(points), sectionRanges=route["sections"], deckFaces=ids,
                nominalStressClear=original["positiveSeparationProved"],
                nominalStressGap=original["approximateLowerBound"], nominalPointCount=len(nominal),
                plannerMinusSourceY=differences, horizontalError=guide.XZ, heightError=guide.Y,
                shell=guide.SHELL, obstacleShell=guide.OBSTACLE_SHELL, strictMargin=guide.CLEARANCE,
                floorGap=floor["approximateLowerBound"], deckGap=support["approximateLowerBound"],
                obstacleGap=obstacles["approximateLowerBound"], boxGaps=boxes,
                scope="Derived static guide over represented geometry only. The original source "
                      "and fence are unchanged. No controller trace, contact response, unknown "
                      "placement coverage, observed route or playback permission.")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    try:
        result = build(parser.parse_args(argv).root)
        print(json.dumps(result, allow_nan=False, indent=2))
    except (ValueError, TypeError, AttributeError, OSError, IndexError, KeyError, ArithmeticError) as exc:
        print(f"Cannot build bridge corridor: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
