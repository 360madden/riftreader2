"""Rebuild the stopped 23.15-unit crossing from the pinned 1182 West archive.

Run python -B -m scripts.waypoint_west_approach PATCH_ROOT. This segment
crosses Z=3072 outside the Watch seam terrain. Only static body projections
are shared with that seam. Neither the live start nor the bridge is inferred.
"""
import argparse
import json
import math
from pathlib import Path
import sys

from scripts import waypoint_bridge_corridor as bridge
from scripts import waypoint_local_corridor as local
from scripts import waypoint_seam_reference as seam
from scripts import waypoint_west_reference as west
from scripts.waypoint_local_course import LATERAL, LIMITS, PADDING

FLOOR = "49C4DF1ADCE06E9D18EBCCF302FA02B970A7C6CD8C51276E8947A1DA6AD07AF2"
START = [7126.477, 870.6081, 3088.1912]
ANCHOR = [7134.956, 871.77313, 3066.645]
LENGTH = math.dist(START[::2], ANCHOR[::2])
BEARING = math.degrees(math.atan2(ANCHOR[0]-START[0], ANCHOR[2]-START[2]))


def _envelope():
    return local._corners(START, BEARING, [-PADDING, LENGTH+PADDING], LATERAL)


def _footprint(points):
    """All chords of a contained polyline stay in this convex rectangle."""
    if not isinstance(points, list) or not 2 <= len(points) <= 1000:
        raise ValueError("invalid West trace size")
    dx, dz = (ANCHOR[0]-START[0])/LENGTH, (ANCHOR[2]-START[2])/LENGTH
    cross = 0.
    for point in points:
        local._xyz(point, "West trace")
        x, _, z = point
        x, z = x-START[0], z-START[2]
        along = x*dx+z*dz
        cross = max(cross, abs(x*dz-z*dx))
        if not (-PADDING+local.GUARD < along < LENGTH+PADDING-local.GUARD
                and cross < LATERAL-local.GUARD):
            raise ValueError("outside West approach envelope")
    return cross


def _floor(root, corners):
    mesh, _ = local.read_mesh(root/"livecheck-connect-02/western-floor.obj", FLOOR)
    x, z = zip(*corners)
    pad = .56 + local.GUARD
    low = [min(x)-pad, 0, min(z)-pad]
    high = [max(x)+pad, 0, max(z)+pad]
    faces, _ = local._nearby(mesh, [low, high])
    # Check the whole grid on both sides of the tile boundary. Matching
    # endpoint heights alone cannot exclude a crack or a missing triangle.
    gradient = local._grid(faces, low, high)
    # Same conservative cone as local.review. Ignore beneficial lift for
    # separation, include its maximum for sensitivity at a support edge.
    scale = math.hypot(1., gradient)
    gap = (.50+local.OFFSET-local.REFERENCE-local.RADIAL*gradient)/scale-.50-local.GUARD
    variation = local.RADIAL*gradient+.50*(scale-1)+local.GUARD
    return faces, gap, variation


def _structures(root, corners):
    archive = root/"livecheck-archive-02"
    refs = [(archive/name, pin) for name, pin in west.REFS]
    host, floor, evidence, bounds = local._obstacles(refs, corners)
    if (host != "LEGION" or floor != west.FLOOR or set(bounds) != local.CATEGORIES
            or [r["sha256"] for r in evidence] != [pin for _, pin in west.REFS]):
        raise ValueError("wrong West source references")
    xs, zs = zip(*corners)
    envelope = min(xs), min(zs), max(xs), max(zs)
    # Body coordinates are in world space. Do not use the seam's terrain
    # or widen its admitted operating area. Keep the other Watch bounds.
    bounds.update(seam._direct(seam._rows(root), corners, envelope))
    model = bridge.pins._load(root/"livecheck-connect-02/west-plaza-model.json", bridge.pins.MODEL)
    groups = bridge._bodies(archive, model)
    # Independently include all 415 western meshes, the typed residual
    # shapes and all 195 West/Watch cylinder cores. Projecting onto XZ
    # accounts for every Y, including the taller player and height error.
    # Apply the larger bridge allowance afresh to these raw body boxes.
    shell = bridge.guide.OBSTACLE_SHELL
    for kind, boxes in groups.items():
        gap, index = min((seam._gap(box, shell, envelope, corners), i)
                         for i, box in enumerate(boxes))
        bounds[kind] = dict(gap=gap, boxIndex=index, count=len(boxes), margin=shell)
    return bounds


def review(root):
    root = Path(root)
    fixture = bridge._pinned(bridge.FIXTURES/"watch_west_approach.json", bridge.WEST)
    points = bridge.assemble(fixture)["pointsXYZ"][:28]
    if len(points) != 28 or points[0] != START or points[-1] != ANCHOR:
        raise ValueError("unrecognized West approach")
    cross = _footprint(points)
    corners = _envelope()
    faces, gap, variation = _floor(root, corners)
    line = local.profile([START, ANCHOR], faces, offset=local.OFFSET, slope_adjusted=True)
    if line["pointsXYZ"][1:-1] != points[1:-1] or line["maxJump"]:
        raise ValueError("changed West terrain projection")
    checks = [local.compare_sample(dict(zip("xyz", p)), faces, allow_shared=True) for p in points]
    sweep = local.sweep_track(points, faces, horizontal_error=local.RADIAL, height_error=local.REFERENCE)
    bounds = _structures(root, corners)
    weakest = min(bounds, key=lambda k: bounds[k]["gap"])
    minimum = bounds[weakest]["gap"]
    passed = (gap > 0 and variation <= local.REFERENCE and minimum > local.MARGIN
              and all(row["diskWithinReference"] is True for row in checks)
              and sweep["positiveSeparationProved"])
    return dict(schema="rr2.west-approach/1", host="LEGION", approachSha256=bridge.WEST,
                terrainSha256=FLOOR, seamSha256=seam.INDEX, residualSha256=bridge.RESIDUAL,
                modelSha256=bridge.pins.MODEL, origin=START[:], anchor=ANCHOR[:],
                distanceXZ=LENGTH, count=len(points), bearing=BEARING, lateral=LATERAL,
                padding=PADDING, envelopeXZ=corners, maxCrossTrackXZ=cross,
                radial=local.RADIAL, heightError=local.REFERENCE, marginRequired=local.MARGIN,
                terrainFaces=len(faces), maxSlopeDegrees=line["maxSlopeDegrees"],
                maxJump=line["maxJump"], envelopeFloorLower=gap, maxDiskHeightChange=variation,
                nominalFloorLower=sweep["approximateLowerBound"], limitingGroup=weakest,
                minimumObstacleXZ=minimum, obstacleXZ=bounds, modelPassed=passed,
                scope="Archived geometry only. Unmatched placement origins have unknown extents. "
                      "No engine collision, current pose or live traversal qualification.", **LIMITS)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    args = parser.parse_args(argv)
    try:
        result = review(args.root)
        print(json.dumps(result, allow_nan=False, indent=2))
        return 0 if result["modelPassed"] else 1
    except (ValueError, TypeError, OSError, KeyError, IndexError, AttributeError, ArithmeticError) as exc:
        print(f"Invalid West approach: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
