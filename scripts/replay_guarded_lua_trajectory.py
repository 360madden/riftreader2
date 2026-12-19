"""Cross-check saved Lua trajectories against individual completed W stages.

python -m scripts.replay_guarded_lua_trajectory NAVIGATION_DIR stage-leg01 stage-leg02a
Stages are independent. No inference about motion between them.
"""
import argparse
from dataclasses import asdict, dataclass
from functools import lru_cache
import json
import math
from pathlib import Path
import re

from scripts import replay_guarded_terrain_course as course
from scripts.movement_controller import Position, cross_track
from scripts.replay_physical_defense import T, LIMITS, check, digest, live, ticks
from scripts.physical_waypoints import spatial_distance

# Existing guarded_terrain_waypoint._verify_player XYZ agreement budget.
AGREEMENT = .020


@dataclass(frozen=True)
class Sample:
    sequence: int
    begin: int
    end: int
    point: Position


def _sample(data):
    row = course.zone.exact_json(data)
    frame = live.decode_frame(row["wire"].encode(), row["sessionId"], row["playerId"])["frame"]
    player = frame["player"]
    check(player["player"] is True and player["id"].casefold() == row["playerId"].casefold(), "Lua owner")
    xyz = [player["coord"+k] for k in "XYZ"]
    check(all(type(x) in (int, float) and math.isfinite(x) for x in xyz), "invalid Lua coordinate")
    a = row["acquisition"]
    return Sample(frame["sequence"], ticks(a["hostReadStartedUtc"]), ticks(a["hostReadCompletedUtc"]),
                  Position(*xyz))


def _samples(raw, expected):
    check(digest(raw) == expected, "changed survival observations")
    rows = [_sample(line) for line in raw.splitlines()]
    check(len(rows) >= 2 and all(a.sequence+1 == b.sequence and a.begin < a.end < b.begin < b.end
                                 for a, b in zip(rows, rows[1:])), "unordered Lua observations")
    return rows


def _nearest(point, native):
    """Distance to a finite 3D segment, including repeated settled positions."""
    def project(i, a, b):
        delta = [b[k]-a[k] for k in "xyz"]
        offset = [getattr(point, k)-a[k] for k in "xyz"]
        norm = sum(x*x for x in delta)
        t = min(1., max(0., sum(x*y for x, y in zip(offset, delta))/norm)) if norm else 0.
        return math.dist(offset, [t*x for x in delta]), i, t
    return min(project(i, a, b) for i, (a, b) in enumerate(zip(native, native[1:])))


def _pulse(rows, action, guard, anchor, goal, before, after, maximum):
    down, up = action["keySendEvents"]
    start = ticks(down["callStartedAtUtc"])
    release, released = ticks(up["callStartedAtUtc"]), ticks(up["callCompletedAtUtc"])
    fb = action["xyzFeedback"]
    native = [fb["beforeXYZ"], *action["xyzTrace"]["samples"], fb["afterXYZ"]]
    settled = ticks(native[-1]["completedAtUtc"])
    left = max((i for i, s in enumerate(rows) if s.end < start), default=-1)
    right = next((i for i, s in enumerate(rows) if s.begin > settled), None)
    check(left >= 0 and right is not None and left < right
          and max(start-rows[left].end, rows[right].begin-settled) <= course.defense.source.MAX_SECONDS*T,
          "missing Lua pulse bracket")
    a, b = rows[left], rows[right]
    endpoints = [spatial_distance(a.point, before), spatial_distance(b.point, after)]
    check(max(endpoints) < AGREEMENT, "Lua endpoint disagreement")
    selected = rows[left:right+1]
    trace = guard.trace(a.point, goal, [s.point for s in selected], leg_start=anchor, max_travel=maximum)
    evidence, errors, seen = [], [], set()
    for s in selected:
        distance, segment, fraction = _nearest(s.point, native)
        check(distance < AGREEMENT, "Lua position outside native chords")
        errors.append(distance)
        if s.point in seen or min(spatial_distance(s.point, p) for p in (before, after)) <= AGREEMENT:
            continue
        seen.add(s.point)
        timing = ("completedBeforeUp" if s.end < release else
                  "beganAfterUp" if s.begin > released else "overlapsUp")
        evidence.append(dict(sequence=s.sequence, xyz=asdict(s.point), hostRead=timing,
                             beginMsFromUp=(s.begin-released)/10000,
                             endMsFromUp=(s.end-released)/10000, distanceXYZ=distance,
                             nativeSegment=segment, fraction=fraction, crossTrack=cross_track(anchor, goal, s.point)))
    return left, right, dict(firstSequence=a.sequence, lastSequence=b.sequence, **trace,
                             beforeXYZ=asdict(a.point), afterXYZ=asdict(b.point),
                             beforeReadEndMsFromDown=(a.end-start)/10000,
                             afterReadStartMsFromUp=(b.begin-released)/10000,
                             maxEndpointDeltaXYZ=max(endpoints), maxChordDeltaXYZ=max(errors),
                             interior=evidence)


def _leg(folder, basis, floor, lane):
    # Reuse the full pose, native receipt, survival, identity and floor audit.
    stage, _, poses, _, _ = course._stage(folder, basis, floor, lane)
    start, _ = course.load(folder/"start.json", stage["startSha256"])
    result, _ = course.load(folder/"result.json", stage["resultSha256"])
    raw = (folder/"observations.jsonl").read_bytes()
    rows = _samples(raw, stage["observationsSha256"])
    model = start["terrain"]
    guard = lane(tuple(model["origin"]), model["bearing"], model["distanceXZ"], course._direct_west(model))
    anchor, goal = poses[1].position, Position(**start["goal"])
    heights = [guard.check(p)["heightBound"] for p in {s.point for s in rows}]
    pulses, cursor, stationary = [], 0, anchor
    for i, action in enumerate(result["actions"], 1):
        if action["keys"] != ["w"]:
            continue
        terrain, _ = course.load(folder/f"terrain-{i}.json", stage["traces"][len(pulses)]["terrainSha256"])
        after = poses[i+2].position
        left, right, audit = _pulse(rows, action, guard, anchor, goal, poses[i+1].position, after,
                                    terrain["model"]["maxTravel"])
        check(cursor <= left and all(spatial_distance(s.point, stationary) < AGREEMENT
                                     for s in rows[cursor:left+1]), "unexpected motion between pulses")
        pulses.append(dict(index=i, **audit))
        cursor, stationary = right, after
    check(pulses and all(spatial_distance(s.point, stationary) < AGREEMENT for s in rows[cursor:]),
          "Lua endpoint drift")
    return dict(name=folder.name, samples=len(rows), firstSequence=rows[0].sequence, lastSequence=rows[-1].sequence,
                maxHeightBound=max(heights), maxCrossTrack=max(cross_track(anchor, goal, s.point) for s in rows),
                pulses=pulses, observationsSha256=stage["observationsSha256"], posesSha256=stage["posesSha256"],
                resultSha256=stage["resultSha256"], meshSha256=model["meshSha256"])


def replay(directory, stages):
    check(isinstance(stages, (list, tuple)) and stages and len(set(stages)) == len(stages), "distinct legs required")
    directory = Path(directory)
    patch = directory.parent
    floor = patch/"livecheck-position-01/terrain-6912-3072.obj"
    basis, pin = course.wp.read_waypoints_basis(course.wp.ROOT/".local/waypoints-calibration/legion")
    check(pin == course.BASIS, "changed calibration")

    @lru_cache(maxsize=2)
    def lane(origin, bearing, distance, direct):
        refs = [(patch/"livecheck-archive-02"/name, sha) for name, sha in course.REFS]
        return course.TerrainFeedback(floor, refs, Position(*origin), bearing, distance, lateral=1., padding=1.75,
                                      west_root=patch if direct else None)

    legs = []
    for name in stages:
        check(re.fullmatch(r"stage-leg[0-9]{2,}[a-z0-9-]*", name)
              and not (directory/name).is_symlink(), "invalid leg")
        legs.append(_leg(directory/name, basis, floor, lane))
    check(len({leg["observationsSha256"] for leg in legs}) == len(legs), "duplicate observation log")
    pulses = [p for leg in legs for p in leg["pulses"]]
    interior = [s for p in pulses for s in p["interior"]]
    return dict(schema="rr2.guarded-lua-trajectory/1", status="consistent", legs=legs,
                luaFrames=sum(r["samples"] for r in legs), forwardPulses=len(pulses),
                pulsesWithInterior=sum(bool(p["interior"]) for p in pulses), distinctInterior=len(interior),
                hostWindows={k: sum(s["hostRead"] == k for s in interior)
                             for k in ("completedBeforeUp", "overlapsUp", "beganAfterUp")},
                maxChordDeltaXYZ=max(p["maxChordDeltaXYZ"] for p in pulses),
                maxEndpointDeltaXYZ=max(p["maxEndpointDeltaXYZ"] for p in pulses),
                maxCrossTrack=max(r["maxCrossTrack"] for r in legs),
                maxHeightBound=max(r["maxHeightBound"] for r in legs),
                **LIMITS, worldCollisionVerified=False, exactTimingVerified=False,
                scope="Saved Lua player samples compared with native chords and the modeled floor. "
                      "Host read intervals do not date Lua production. No interpolation between stages, "
                      "continuous coverage, contact or collision proof.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory")
    parser.add_argument("stages", nargs="+")
    try:
        print(json.dumps(replay(**vars(parser.parse_args())), indent=2, allow_nan=False))
    except (ValueError, KeyError, TypeError, OSError, AttributeError, ArithmeticError, RuntimeError) as exc:
        parser.error(str(exc))
