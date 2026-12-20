"""Export a stopped support test for independent RiftWorld replay.

The deck has a serialized margin. Test that same shell on the 854 terrain
triangles as a sensitivity case only. No terrain margin has been measured.
With --finite-deck export the actual simulated support band on the deck
and check bare terrain separately, retaining all the original obstacles.
The nine polylines bound simulated motion at the middle of a vertical
interval. They are neither observed positions nor waypoint instructions.
"""
import argparse
import hashlib
import json
from pathlib import Path

from scripts import waypoint_bridge_course as course
from scripts.waypoint_deck_response import ROUNDING_XYZ


def review(root, motion_root, *, finite_deck=False):
    if type(finite_deck) is not bool:
        raise ValueError("invalid deck response choice")
    legs, strips = course.prepare(root, detour=True, motion_root=motion_root)
    if len(legs) != 48 or len(strips) != 3 or not all(
            strip["obstacles"][f"motion{n}"]["marginProved"] for strip in strips for n in course.TRACKS):
        raise ValueError("blocked bridge motion")
    floors = course.pins._load(root/"livecheck-connect-02/west-plaza-model.json", course.pins.MODEL)["supports"]
    deck = legs[0][2].deck
    if len(floors) != 930 or len(deck) != 76:
        raise ValueError("unexpected support partition")
    response = course.DeckResponse(deck, [s["grade"]["maximumSlope"] for s in strips], reach=course.REACH,
                                   finite=finite_deck)
    extra = {}
    if finite_deck:
        extra = dict(centerOffsetMin=response.low+response.half_band, centerOffsetMax=response.offset+response.half_band,
                     stripProof=course.certify(response, floors, strips, width=course.WIDTH, padding=course.PAD,
                                               local_planes=response.finite.planes))
        keys = {tuple(sorted(face)) for face in deck}
        terrain = [f for f in floors if tuple(sorted(map(tuple, f))) not in keys]
        if len(terrain) != 854:
            raise ValueError("incomplete terrain partition")
    paths, checks = [], []
    for i, lateral, raw in course._response_lines(legs, strips):
        if finite_deck:
            band = response.envelope(raw)
            check = response.verify(band)
            check["terrain"] = _bare_terrain(response, band, terrain)
        else:
            # The stress shell extends onto both banks. This control uses
            # one upper bound everywhere, without the two deck-end planes.
            band = [[x, y+response.offset+response.half_band, z] for x, y, z in raw]
            check = response.verify(band, all_floors=floors)
        checks.append(check)
        paths.append(dict(startXZ=strips[i]["originXZ"], endXZ=strips[i]["endXZ"],
                          lateral=lateral, pointsXYZ=band))
    return dict(host="LEGION", schema=f"rr2.stopped-support-test/{3 if finite_deck else 2}", **course.LIMITS, **extra,
                sources=[course.pins.MODEL, course.pins.MESH], supportFaces=len(floors),
                contactResponseVerified=False, maxSlope=response.slope, maxRise=response.maximum_rise,
                radial=course.RADIAL, height_error=response.half_band, roundingXYZ=ROUNDING_XYZ, shell=course.SHELL,
                terrainTrialShell=0. if finite_deck else course.SHELL, obstacleShell=course.OBSTACLE_SHELL,
                obstacleMargin=course.MARGIN, roundedObstacleGap=course._rounded_obstacles(strips),
                paths=paths, checks=checks)


def _bare_terrain(response, band, terrain):
    from scripts.verify_navigation_sweep import player_support_sweep, sweep
    gaps = {}
    for name, test in (("plannerGap", sweep), ("playerGap", player_support_sweep)):
        # Each sweep accepts at most 100,000 segment/face pairs.
        bound = float("inf")
        for i in range(0, len(band)-1, 100):
            result = test(band[i:i+101], terrain, horizontal_error=response.radial, height_error=response.vertical,
                          tracking_error=0., refine_disk=True)
            if not result["positiveSeparationProved"]:
                raise ValueError("unresolved bare terrain")
            bound = min(bound, result["approximateLowerBound"])
        gaps[name] = bound
    return gaps


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="retained LEGION patch directory")
    parser.add_argument("--motion-root", type=Path, required=True, help="all seven pinned motion tracks")
    parser.add_argument("--out", type=Path, required=True, help="new JSON file for independent offline verification")
    parser.add_argument("--finite-deck", action="store_true",
                        help="export the simulated finite deck response with a separate bare terrain check")
    args = parser.parse_args(argv)
    try:
        report = review(args.root, args.motion_root, finite_deck=args.finite_deck)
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
