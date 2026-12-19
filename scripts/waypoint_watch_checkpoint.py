"""Find one surveyed lane from an observed LEGION position, stopping before the bridge.

python -B -m scripts.waypoint_watch_checkpoint PATCH_DIR --at X Y Z [--interior]

The two West connectors start at the last surveyed leg 22 station. Matching a
lane is spatial evidence only. Never infer prior progress or resume a run.
Use --interior only for a new review from strictly inside a single lane.
"""
import argparse
import json
import math
from pathlib import Path

from scripts import waypoint_watch_approach as route, waypoint_west_reference as west
from scripts.movement_controller import Position, planar_distance
from scripts.physical_position_terrain import OFFSET
from scripts.verify_navigation_sweep import read_mesh
from scripts.waypoint_bridge_fence import CENTER_LIMIT
from scripts.waypoint_grade_pulse import grade_pulse_limit
from scripts.waypoint_local_course import ARRIVAL, LATERAL, LIMITS, PADDING, RADIAL
from scripts.waypoint_surface_profile import floor_sampler
from scripts.waypoint_terrain_feedback import TerrainFeedback


ZONE = "z0000000CB7B53FD7"
WEST = ((7164.19189453125, 871.7759542061906, 3076.02041015625),
        (7164.19189453125, 871.7919442825569, 3074.45), route.START)
WEST_MODELS = ("2497D3A603E11B93239F1D80695AB2678557CFF9A45488E780000D922CF05B7C",
               "7352D886AD26DF6E9F24B873010900533F77139B19BE1259949B0110394677DB")
# Projection of the 29 independently rebuilt static guides. Only these six
# geometric fields are used. No report or cached clearance is read at runtime.
GEOMETRY = "ED6BEFCE50014F0C76CE00571E4E6F89ACAEA44FEFD08AB5DB8BD97AAE0B2E11"
TIP = (route.END[0]+2., route.END[1], route.END[2])
FOOT_MODEL = "6AA8A54E21F2257119CC0EFE2B984234F1514D26D5498B0C53CABB12528F6962"
FIELDS = ("index", "origin", "goalXYZ", "bearing", "distanceXZ", "mode")


def _last_flat():
    return dict(mode="watch", index=30, origin=list(route.END), goalXYZ=list(TIP),
                bearing=90., distanceXZ=2.)


def _direction(origin, x, z, count):
    dx, dz = x-origin[0], z-origin[2]
    return math.degrees(math.atan2(dx, dz)), math.hypot(dx, dz)/count


def checkpoints(root):
    """Reconstruct geometry cheaply. This alone does not check any obstacles."""
    root = Path(root)
    guides = []
    origin = list(route.START)
    for mode, pin, legs in (("seam", route.seam.FLOOR, route.SEAM_LEGS),
                            ("watch", route.watch.FLOOR, route.WATCH_LEGS)):
        mesh, _ = read_mesh(root/f"{mode}-01/terrain.obj", pin)
        sample = floor_sampler(mesh, offset=OFFSET, slope_adjusted=True)
        for x, z, count in legs:
            angle, length = _direction(origin, x, z, count)
            radians = math.radians(angle)
            for _ in range(count):
                a, b = origin[0]+length*math.sin(radians), origin[2]+length*math.cos(radians)
                goal = [a, sample(a, b), b]
                guides.append(dict(mode=mode, index=len(guides)+1, origin=origin, goalXYZ=goal,
                                   bearing=angle, distanceXZ=length))
                origin = goal
    if route._digest(guides) != GEOMETRY or tuple(origin) != route.END:
        raise ValueError("changed Watch course geometry")
    # Only this additional flat guide refines the coarse approach box.
    guides.append(_last_flat())
    connectors = []
    for index, (p, q) in enumerate(zip(WEST, WEST[1:]), 1):
        angle, length = _direction(p, q[0], q[2], 1)
        connectors.append(dict(mode="west", index=index, origin=list(p), goalXYZ=list(q),
                               bearing=angle, distanceXZ=length))
    return connectors+guides


def _check_position(position):
    if not isinstance(position, Position) or any(type(v) not in (int, float) or not math.isfinite(v)
                                                for v in (position.x, position.y, position.z)):
        raise ValueError("invalid checkpoint position")


def _project(row, position):
    start, end = Position(*row["origin"]), Position(*row["goalXYZ"])
    _check_position(start)
    _check_position(end)
    length, bearing = row["distanceXZ"], row["bearing"]
    if any(type(v) not in (int, float) or not math.isfinite(v) for v in (length, bearing)) or length <= 0:
        raise ValueError("invalid Watch lane")
    angle = math.radians(bearing)
    s, c = math.sin(angle), math.cos(angle)
    if not math.hypot(end.x-start.x-length*s, end.z-start.z-length*c) <= 1e-8:
        raise ValueError("inconsistent Watch lane")
    dx, dz = position.x-start.x, position.z-start.z
    along, lateral = s*dx+c*dz, c*dx-s*dz
    return dict(along=along, lateral=lateral, remaining=length-along)


def interior_projection(row, position):
    """Project onto one original guide. Only locate checks the other lanes."""
    _check_position(position)
    point = _project(row, position)
    radius = ARRIVAL+RADIAL
    if planar_distance(Position(*TIP), position) <= radius:
        raise ValueError("end of Watch approach, bridge stopped")
    if not (radius < point["along"] < row["distanceXZ"]-radius and point["remaining"] > radius
            and abs(point["lateral"])+RADIAL <= ARRIVAL):
        raise ValueError("outside strict Watch lane interior")
    return point


def locate(rows, position, *, interior=False):
    """Require one anchor or, by explicit request, one unambiguous interior."""
    if type(interior) is not bool:
        raise ValueError("expected boolean interior")
    _check_position(position)
    if planar_distance(Position(*TIP), position) <= ARRIVAL+(RADIAL if interior else 0.):
        raise ValueError("end of Watch approach, bridge stopped")
    if interior:
        # Count even a partial disk overlap with another guide as ambiguous.
        matches = []
        for row in rows:
            if any(planar_distance(Position(*row[k]), position) <= ARRIVAL+RADIAL
                   for k in ("origin", "goalXYZ")):
                raise ValueError("too close to a Watch anchor")
            p = _project(row, position)
            if min(p["along"], p["remaining"]) >= 0 and abs(p["lateral"]) <= ARRIVAL+RADIAL:
                matches.append(row)
        if len(matches) != 1:
            raise ValueError("expected one Watch lane interior")
        interior_projection(matches[0], position)
        return matches[0]
    matches = [row for row in rows if planar_distance(Position(*row["origin"]), position) <= ARRIVAL]
    if len(matches) != 1:
        raise ValueError("expected one Watch checkpoint")
    if planar_distance(Position(*route.END), position) <= ARRIVAL and matches[0] != _last_flat():
        raise ValueError("unrecognized flat guide, bridge stopped")
    return matches[0]


def confirm(row, terrain):
    """Cross-check the fresh terrain reconstruction against the selected lane."""
    model = terrain.model
    expected = {k: row[k] for k in FIELDS if k not in ("index", "mode")}
    source = {"west": "directWestSha256", "seam": "directSeamSha256", "watch": "directWatchSha256"}
    pin = {"west": west.PROJECTION, "seam": route.seam.INDEX, "watch": route.watch.INDEX}
    mode, index = row["mode"], row["index"]
    digest = route.model_digest(model)
    if (model.get(source[mode]) != pin[mode] or any(model.get(k) != v for k, v in expected.items())
            or terrain.goal(terrain.length) != Position(*row["goalXYZ"])
            or (mode == "west" and digest != WEST_MODELS[index-1])):
        raise ValueError("checkpoint terrain mismatch")
    if mode == "watch" and (index == 30 or "facetCheck" in model["obstacleXZ"]["watch-mesh"]):
        if (row != _last_flat() or digest != FOOT_MODEL
                or not max(x for x, _ in model["envelopeXZ"]) < CENTER_LIMIT):
            raise ValueError("invalid final flat guide, bridge stopped")
    return dict(mode=mode, index=index, modelSha256=digest,
                maximumForwardMs=grade_pulse_limit(model))


def select(root, position, *, interior=False):
    """Check one complete new static envelope, including the observed height."""
    root = Path(root)
    row = locate(checkpoints(root), position, interior=interior)
    mode = row["mode"]
    floor = (root/"livecheck-position-01/terrain-6912-3072.obj" if mode == "west"
             else root/f"{mode}-01/terrain.obj")
    refs = [(root/"livecheck-archive-02"/name, pin) for name, pin in west.REFS]
    options = {mode+"_root": root}
    if row == _last_flat():
        options["watch_facets"] = True
    terrain = TerrainFeedback(floor, refs, Position(*row["origin"]), row["bearing"], row["distanceXZ"],
                              lateral=LATERAL, padding=PADDING, **options)
    terrain.check(position)
    return terrain, confirm(row, terrain)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--at", nargs=3, type=float, required=True, metavar=("X", "Y", "Z"))
    parser.add_argument("--interior", action="store_true", help="review a new start strictly inside one guide")
    args = parser.parse_args(argv)
    result = dict(schema="rr2.stopped-watch-checkpoint/1", host="LEGION", automaticResume=False, **LIMITS)
    if args.interior:
        result["interior"] = True
    try:
        position = Position(*args.at)
        terrain, checkpoint = select(args.root, position, interior=args.interior)
        row = terrain.model
        if args.interior:
            result["projection"] = interior_projection(row, position)
        result.update(status="matched", checkpoint=checkpoint, observation=terrain.check(position),
                      **{k: row[k] for k in ("origin", "goalXYZ", "bearing", "distanceXZ",
                                            "minimumObstacleXZ", "modeledFloorLowerBound")})
    except (ValueError, KeyError, TypeError, OSError, IndexError, ArithmeticError) as exc:
        result.update(status="blocked", reason=str(exc))
    print(json.dumps(result, allow_nan=False))
    return 0 if result["status"] == "matched" else 1


if __name__ == "__main__":
    raise SystemExit(main())
