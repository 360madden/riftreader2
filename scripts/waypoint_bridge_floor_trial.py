"""Export a stopped all-ground stress test for independent RiftWorld replay.

The deck has a serialized margin. Test that same shell on the 854 terrain
triangles as a sensitivity case only. No terrain margin has been measured.
The nine polylines bound simulated motion at the middle of a vertical
interval. They are neither observed positions nor waypoint instructions.
"""
import argparse
import hashlib
import json
from pathlib import Path

from scripts import waypoint_bridge_course as course
from scripts.waypoint_deck_response import ROUNDING_XYZ


def review(root, motion_root):
    legs, strips = course.prepare(root, detour=True, motion_root=motion_root)
    if len(legs) != 48 or len(strips) != 3 or not all(
            strip["obstacles"][f"motion{n}"]["marginProved"] for strip in strips for n in course.TRACKS):
        raise ValueError("blocked bridge motion")
    floors = course.pins._load(root/"livecheck-connect-02/west-plaza-model.json", course.pins.MODEL)["supports"]
    deck = legs[0][2].deck
    if len(floors) != 930 or len(deck) != 76:
        raise ValueError("unexpected support partition")
    response = course.DeckResponse(deck, [s["grade"]["maximumSlope"] for s in strips], reach=course.REACH)
    paths, checks = [], []
    for i, lateral, raw in course._response_lines(legs, strips):
        # The stress shell now extends onto both banks. The upper floor
        # bound applies everywhere, without the two deck-end planes.
        band = [[x, y+response.offset+response.half_band, z] for x, y, z in raw]
        checks.append(response.verify(band, all_floors=floors))
        paths.append(dict(startXZ=strips[i]["originXZ"], endXZ=strips[i]["endXZ"],
                          lateral=lateral, pointsXYZ=band))
    return dict(host="LEGION", schema="rr2.stopped-support-test/2", **course.LIMITS,
                sources=[course.pins.MODEL, course.pins.MESH], supportFaces=len(floors),
                contactResponseVerified=False, maxSlope=response.slope, maxRise=response.maximum_rise,
                radial=course.RADIAL, height_error=response.half_band, roundingXYZ=ROUNDING_XYZ, shell=course.SHELL,
                terrainTrialShell=course.SHELL, obstacleShell=course.OBSTACLE_SHELL,
                obstacleMargin=course.MARGIN, roundedObstacleGap=course._rounded_obstacles(strips),
                paths=paths, checks=checks)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="retained LEGION patch directory")
    parser.add_argument("--motion-root", type=Path, required=True, help="all seven pinned motion tracks")
    parser.add_argument("--out", type=Path, required=True, help="new JSON file for independent offline verification")
    args = parser.parse_args(argv)
    try:
        report = review(args.root, args.motion_root)
        data = json.dumps(report, allow_nan=False).encode("utf-8")
        with args.out.open("xb") as output:
            output.write(data)
        print(json.dumps(dict(status="exported", sha256=hashlib.sha256(data).hexdigest().upper(),
                              paths=len(report["paths"]), **course.LIMITS)))
        return 0
    except (ValueError, TypeError, IndexError, KeyError, OSError, ArithmeticError) as exc:
        print(json.dumps(dict(status="blocked", reason=str(exc), **course.LIMITS)))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
