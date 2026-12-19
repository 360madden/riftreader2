"""Offline out-and-back envelope on a pinned two-unit terrain grid.

Use --reference REPORT SHA256 for each retained local-square/local-out census
bound. These are trusted, pinned derived bounds, not live obstacle observations.
Exit 0 means modeled checks passed, 1 means insufficient separation or fit,
and 2 means invalid evidence. This command cannot enable movement.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
import json
import math
from pathlib import Path
import re
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.physical_motion_terrain import _nearby
from scripts.physical_position_terrain import OFFSET, RADIUS, REFERENCE, compare_sample
from scripts.verify_navigation_sweep import _cross, _sub, read_mesh
from scripts.waypoint_navigation_candidate import _read_document, _xyz
from scripts.waypoint_surface_profile import profile
from scripts.waypoint_terrain_clearance import sweep_track

RADIAL = float(RADIUS)
MARGIN = .30
GUARD = 1e-7
CATEGORIES = frozenset("""
west-mesh west-cylinder west-hkpSphereShape west-hkpListShape west-empty-7318 west-no-7318
watch-mesh watch-cylinder watch-empty-7318 watch-no-7318 watch-empirical watch-rotation-534
""".split())


def _number(x, lo, hi):
    if type(x) not in (int, float) or not lo <= x <= hi:
        raise ValueError("invalid bounded corridor value")
    return x


def _corners(origin, bearing, along, lateral):
    _xyz(origin, "origin")
    if max(map(abs, origin)) > 1e6:
        raise ValueError("origin outside local coordinate range")
    angle = math.radians(_number(bearing, -360, 360))
    s, c = math.sin(angle), math.cos(angle)
    _number(lateral, 0, 10)
    a, b = along
    if _number(a, -50, 50) > _number(b, -50, 50):
        raise ValueError("reversed range")
    return [(origin[0]+t*s+v*c, origin[2]+t*c-v*s) for t in (a, b) for v in (-lateral, lateral)]


def _obstacles(references, corners):
    # Euclidean distance to any fixed object is 1-Lipschitz. The largest
    # distance from this rectangle to the previously reviewed AABB occurs
    # at a corner (convex function). Subtract that loss from each old
    # minimum, which already includes capsule radius, radial error and margin.
    if not 1 <= len(references) <= 8:
        raise ValueError("expected 1..8 pinned references")
    evidence, common = [], None
    bounds = {}
    for path, pin in references:
        doc, digest = _read_document(path, 1024*1024)
        if digest != pin.upper():
            raise ValueError("reference SHA256 mismatch")
        if (not isinstance(doc["host"], str) or not doc["host"].strip()
                or doc["STOP"] is not True or any(doc[k] is not False for k in
                ("executionEligible", "navigationQualified", "worldCollisionVerified", "inputSent"))
                or doc["radial"] != RADIAL or doc["yError"] != REFERENCE or doc["marginRequired"] != MARGIN
                or set(doc["obstacleXZ"]) != CATEGORIES or not isinstance(doc["pins"], dict)
                or not doc["pins"] or any(not re.fullmatch("[0-9A-Fa-f]{64}", h) for h in doc["pins"].values())):
            raise ValueError("invalid stopped local obstacle reference")
        identity = doc["host"], doc["terrainSha256"], doc["pins"]
        if common is not None and common != identity:
            raise ValueError("mixed obstacle references")
        common = identity
        xs, zs = zip(*_corners(doc["origin"], doc["bearing"], doc["rangeAlong"], doc["lateral"]))
        loss = max(math.hypot(max(min(xs)-x, x-max(xs), 0), max(min(zs)-z, z-max(zs), 0))
                   for x, z in corners) + GUARD
        evidence.append(dict(path=str(path), sha256=digest, maximumTransferLoss=loss))
        for name, row in doc["obstacleXZ"].items():
            gap = _number(row["gap"], -1e6, 1e6) - loss
            # A second bound from the same archive may be tighter.
            if name not in bounds or gap > bounds[name]["gap"]:
                bounds[name] = dict(gap=gap, referenceSha256=digest)
    return common[0], common[1], evidence, bounds


def _grid(faces, low, high):
    """Verify both triangles in every cell, diagonal split and exact common vertices."""
    heights, cells = {}, defaultdict(list)
    gradient = 0.
    for face in faces:
        corners = {(x, z) for x, _, z in face}
        left, near = map(min, zip(*corners))
        if len(corners) != 3 or any(x-left not in (0, 2) or z-near not in (0, 2)
                                    for x, z in corners):
            raise ValueError("not a two-unit grid triangle")
        for x, y, z in face:
            if heights.setdefault((x, z), y) != y:
                raise ValueError("terrain step at shared vertex")
        cells[left, near].append(corners)
        a, b, c = face
        nx, ny, nz = _cross(_sub(b, a), _sub(c, a))
        gradient = max(gradient, math.hypot(nx, nz)/abs(ny))
    xs, zs = zip(*cells)
    left, near = min(xs), min(zs)
    right, far = max(xs)+2, max(zs)+2
    if not (left <= low[0] < high[0] <= right and near <= low[2] < high[2] <= far
            and all((x-left) % 2 == (z-near) % 2 == 0 for x, z in cells)
            and len(cells)*4 == (right-left)*(far-near)):
        raise ValueError("incomplete padded grid coverage")
    for pair in cells.values():
        if len(pair) != 2 or len(pair[0] | pair[1]) != 4:
            raise ValueError("missing or duplicate grid triangle")
        a, b = pair[0] & pair[1]
        if abs(a[0]-b[0]) != 2 or abs(a[1]-b[1]) != 2:
            raise ValueError("grid triangles do not share a diagonal")
    return gradient + GUARD


def review(floor, references, origin, bearing, distance, *, lateral=.60, padding=1.10,
           west_root: Path | None = None, seam_root: Path | None = None, watch_root: Path | None = None,
           watch_facets=False, wide_seam=False):
    """Return a stopped model for a rectangular envelope around one straight leg."""
    _number(distance, .05, 30)
    _number(padding, 0, 10)
    along = [-padding, distance+padding]
    corners = _corners(origin, bearing, along, lateral)
    if type(wide_seam) is not bool or (wide_seam and seam_root is None):
        raise ValueError("expected seam archive for wide seam")
    if type(watch_facets) is not bool or (watch_facets and watch_root is None):
        raise ValueError("expected Watch archive for facet check")
    if seam_root is not None or watch_root is not None:
        from scripts.waypoint_local_course import LATERAL, PADDING
        if (west_root is not None or (seam_root is not None and watch_root is not None)
                or lateral != LATERAL or padding != PADDING or not .30 < distance <= 2.95):
            raise ValueError("invalid guide or mixed archive modes")
        if seam_root is not None:
            from scripts import waypoint_seam_reference as seam
            root, package, reader = seam_root, "seam-wide-01" if wide_seam else "seam-01", seam.SeamReference
        else:
            from scripts import waypoint_watch_reference as watch
            root, package, reader = watch_root, "watch-01", watch.WatchReference
        if not isinstance(root, Path) or Path(floor).absolute() != (root/package/"terrain.obj").absolute():
            raise ValueError("expected pinned terrain path")
        if wide_seam:
            source = reader(root, wide_seam=True)
        else:
            source = reader(root, facets=True) if watch_facets else reader(root)
        host, mesh_pin, evidence, obstacles = source.obstacles(references, corners)
    elif west_root is None:
        host, mesh_pin, evidence, obstacles = _obstacles(references, corners)
    else:
        # Verify the archive from its directory for every new review. Never
        # accept a caller-supplied witness or precomputed gap.
        from scripts.waypoint_west_reference import WestReference
        if not isinstance(west_root, Path):
            raise ValueError("expected West archive root path")
        west = WestReference(west_root)
        host, mesh_pin, evidence, obstacles = west.obstacles(references, corners)
    mesh, digest = read_mesh(floor, mesh_pin)
    xs, zs = zip(*corners)
    pad = .56 + GUARD
    low, high = [min(xs)-pad, 0, min(zs)-pad], [max(xs)+pad, 0, max(zs)+pad]
    local, ids = _nearby(mesh, [low, high])
    slope = _grid(local, low, high)
    # A continuous grid with bounded gradient L lies below a cone of slope L.
    # Ignore beneficial slope lift. Allow independent XZ/Y errors everywhere.
    # Outside the padded rectangle, horizontal separation alone exceeds .05.
    gap = (.50+OFFSET-REFERENCE-RADIAL*slope) / math.hypot(1, slope) - .50 - GUARD
    variation = RADIAL*slope + .50*(math.hypot(1, slope)-1) + GUARD

    x, z = _corners(origin, bearing, [distance, distance], 0)[0]
    line = profile([origin, [x, 0, z], origin], local, offset=OFFSET, slope_adjusted=True)
    points = line["pointsXYZ"]
    goal = next(p for p in points if p[0] == x and p[2] == z)
    endpoints = []
    for p in (origin, goal):
        check = compare_sample(dict(zip("xyz", p)), local, allow_shared=True)
        check["source"] = "supplied-origin" if p is origin else "modeled-goal"
        if p is goal:
            check["modeledXYZ"] = check.pop("observedXYZ")
        check["face"] = ids[check["face"]]
        if "sharedEdgeFaces" in check:
            check["sharedEdgeFaces"] = [ids[i] for i in check["sharedEdgeFaces"]]
        endpoints.append(check)
    sweep = sweep_track(points, local, horizontal_error=RADIAL, height_error=REFERENCE)
    minimum = min(row["gap"] for row in obstacles.values())
    passed = (minimum > MARGIN and gap > 0 and variation <= REFERENCE
              and all(c["diskWithinReference"] is True for c in endpoints)
              and sweep["positiveSeparationProved"])
    result = dict(schema="rr2.local-corridor/1", host=host, meshSha256=digest, references=evidence,
                origin=origin, goalXYZ=goal, bearing=bearing, distanceXZ=distance,
                rangeAlong=along, lateral=lateral, envelopeXZ=corners,
                radial=RADIAL, yError=REFERENCE, marginRequired=MARGIN,
                minimumObstacleXZ=minimum, obstacleXZ=obstacles, terrainFaces=ids,
                terrainLipschitz=slope, maxDiskHeightChange=variation,
                modeledFloorLowerBound=gap, centerlineSweepLowerBound=sweep["approximateLowerBound"],
                centerlineMaxSlopeDegrees=line["maxSlopeDegrees"], centerlineXYZ=points,
                endpoints=endpoints, modelPassed=passed, STOP=True, simulationOnly=True,
                inputSent=False, navigationQualified=False, executionEligible=False,
                worldCollisionVerified=False,
                scope="Static bounds transferred from pinned censuses. Unknown anchors have no extent guarantee. "
                      "Terrain model assumes ground following. No runtime collision, tracking or traversal proof.")
    if west_root is not None:
        result["directWestSha256"] = west.sha256
        result["scope"] += (" Direct West mesh and anchor bounds. Other classes use transferred bounds."
                            " No adjacent tile completeness or live clearance.")
    if seam_root is not None:
        result["directSeamSha256"] = seam.INDEX
        if wide_seam:
            result["wideSeamSha256"] = seam.WIDE_FLOOR
        result["scope"] += (" Four-tile seam uses direct West mesh and anchors, Watch mesh and East"
                            " bodies and anchors. Other classes retain transferred bounds.")
    if watch_root is not None:
        result["directWatchSha256"] = watch.INDEX
        result["scope"] += (" Watch approach uses the seam's static objects plus direct Watch"
                            " empty-component anchors and cylinders. No bridge or deck qualification.")
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("floor", type=Path)
    parser.add_argument("--reference", dest="references", nargs=2, action="append", required=True,
                        metavar=("REPORT", "SHA256"))
    parser.add_argument("--origin", type=float, nargs=3, required=True, metavar=("X", "Y", "Z"))
    parser.add_argument("--bearing", type=float, required=True, help="degrees from +Z toward +X")
    parser.add_argument("--distance", type=float, required=True)
    parser.add_argument("--lateral", type=float, default=.60, help="half width")
    parser.add_argument("--padding", type=float, default=1.10, help="extra distance at each end")
    parser.add_argument("--west-root", type=Path, help="recheck pinned West meshes and anchors in this archive")
    parser.add_argument("--seam-root", type=Path, help="recheck the pinned four-tile seam in this archive")
    parser.add_argument("--watch-root", type=Path, help="recheck the pinned Watch approach in this archive")
    try:
        result = review(**vars(parser.parse_args(argv)))
        print(json.dumps(result, allow_nan=False, indent=2))
        return 0 if result["modelPassed"] else 1
    except (OSError, ValueError, TypeError, AttributeError, KeyError, OverflowError, RecursionError) as exc:
        print(f"Invalid corridor: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
