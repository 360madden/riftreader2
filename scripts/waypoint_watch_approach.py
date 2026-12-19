"""Rebuild the stopped LEGION seam and Watch approach from pinned local assets.

python -B -m scripts.waypoint_watch_approach PATCH_DIR [--full]
No prior route JSON is read. Success covers only the archived static model.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path, PureWindowsPath
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import waypoint_seam_reference as seam, waypoint_watch_reference as watch
from scripts.waypoint_heading import heading_error
from scripts.waypoint_local_course import ARRIVAL, LATERAL, LIMITS, PADDING

START = (7165.3968332653385, 871.7861974815405, 3074.359316584133)
HANDOFF = (7171.45, 871.7778136503032, 3050.)
END = (7219.450000000005, 871.7761865234374, 3050.)
SEAM_LEGS = ((7170.1, 3073.85, 2), (7171.45, 3071.5, 1), (7171.45, 3050., 8))
WATCH_LEGS = ((7219.45, 3050., 18),)
# Hash ordered lists of canonical full-model hashes, including every reference
# loss, face ID, witness, endpoint and sweep bound. Fix the excluded probe too.
SEAM_MODELS = "1251069C3C6CDB2F7208DB4FE8080883A2E71AC4F03B70AF4F536E18B6FF51D1"
WATCH_MODELS = "5CD06480C899EB0815AB1FA6807F8873E67D611E04101936D3D5F87845A33850"
BRIDGE_VETO = "EF87F0A33A4C308F03FAEC3A68514ABA18DD58945513D7106F9C9CFC8ACD7901"
BASE = dict(schema="rr2.stopped-watch-approach/1", host="LEGION", **LIMITS)


def _digest(value):
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    return hashlib.sha256(raw).hexdigest().upper()


def model_digest(row):
    """Keep the reference names and hashes independent of the archive directory."""
    refs = [dict(r, path=PureWindowsPath(r["path"]).name) for r in row["references"]]
    return _digest(dict(row, references=refs))


def _require(ok, reason):
    if not ok:
        raise ValueError(reason)


def _overlap(root):
    def common(mode, pin):
        mesh, _ = seam.corridor.read_mesh(root/mode/"terrain.obj", pin)
        return {tuple(sorted(f)) for f in mesh if all(
            7168 <= x <= 7178 and 3044 <= z <= 3056 for x, _, z in f)}

    shared = common("seam-01", seam.FLOOR)
    _require(len(shared) == 60 and shared == common("watch-01", watch.FLOOR), "terrain handoff")
    return len(shared)


def _summary(row, mode, index, full):
    _require(row["modelPassed"] is True and row["STOP"] is True and row["executionEligible"] is False
             and row["minimumObstacleXZ"] > .30 and row["modeledFloorLowerBound"] > 0
             and row["maxDiskHeightChange"] <= .020327, f"blocked {mode} guide {index}")
    name = min(row["obstacleXZ"], key=lambda k: row["obstacleXZ"][k]["gap"])
    guide = {k: row[k] for k in ("origin", "goalXYZ", "bearing", "distanceXZ", "minimumObstacleXZ",
                                 "modeledFloorLowerBound", "maxDiskHeightChange")}
    guide.update(mode=mode, index=index, modelSha256=model_digest(row),
                 nearestCategory=name, nearest=row["obstacleXZ"][name])
    if full:
        guide["model"] = row
    return guide


def build(root, *, full=False):
    """Return a complete stopped report or a failure without partial guides."""
    try:
        root = Path(root)
        count = _overlap(root)
        guides, turns = [], []
        origin = list(START)
        for mode, source, legs, endpoint, expected in (
            ("seam", seam, SEAM_LEGS, HANDOFF, SEAM_MODELS),
            ("watch", watch, WATCH_LEGS, END, WATCH_MODELS),
        ):
            segment = []
            for x, z, steps in legs:
                dx, dz = x-origin[0], z-origin[2]
                angle = math.degrees(math.atan2(dx, dz))
                distance = math.hypot(dx, dz)/steps
                if guides:
                    turns.append(dict(beforeGuide=len(guides)+1, atXYZ=origin,
                                      changeDegrees=heading_error(angle, guides[-1]["bearing"])))
                for _ in range(steps):
                    row = source.review(root, origin, angle, distance)
                    _require(row["origin"] == origin, "discontinuous guide")
                    guide = _summary(row, mode, len(guides)+1, full)
                    guides.append(guide)
                    segment.append(guide["modelSha256"])
                    origin = guide["goalXYZ"]
            _require(tuple(origin) == endpoint and _digest(segment) == expected, f"{mode} model mismatch")

        # Standalone negative control near the bridge. It is never appended.
        probe = watch.review(root, [7217.85, 871.7761865234374, 3050], 90., 48/18)
        _require(probe["modelPassed"] is False and probe["obstacleXZ"]["watch-mesh"]["id"][0] == 384
                 and model_digest(probe) == BRIDGE_VETO, "changed bridge veto")
        return dict(BASE, status="passed", guides=guides, turns=turns, startXYZ=list(START), endXYZ=origin,
                    lengthXZ=math.fsum(g["distanceXZ"] for g in guides),
                    minimumObstacleXZ=min(g["minimumObstacleXZ"] for g in guides),
                    modeledFloorLowerBound=min(g["modeledFloorLowerBound"] for g in guides),
                    maxDiskHeightChange=max(g["maxDiskHeightChange"] for g in guides),
                    lateral=LATERAL, padding=PADDING, arrivalRadius=ARRIVAL, marginRequired=.30,
                    radial=.010, yError=.020327, handoffXYZ=list(HANDOFF), sharedTriangles=count,
                    courseSha256=_digest([g["modelSha256"] for g in guides]),
                    seam=dict(index=seam.INDEX, floor=seam.FLOOR, models=SEAM_MODELS),
                    watch=dict(index=watch.INDEX, floor=watch.FLOOR, models=WATCH_MODELS),
                    excludedBridge=dict(ordinal=384, modelSha256=BRIDGE_VETO, gap=probe["minimumObstacleXZ"]),
                    scope="Stop before bridge. Unknown anchor extents, actors and live response remain unverified.")
    except (OSError, ValueError, KeyError, TypeError, IndexError, ArithmeticError, RecursionError) as exc:
        return dict(BASE, status="blocked", reason=str(exc), guides=[])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--full", action="store_true", help="include the full stopped model for each guide")
    result = build(**vars(parser.parse_args(argv)))
    print(json.dumps(result, allow_nan=False, indent=2))
    return 0 if result["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
