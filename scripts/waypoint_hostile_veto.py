"""Offline historical exclusion for two pinned LEGION courses.

Run with python -m scripts.waypoint_hostile_veto ROOT straight --buffer-xz N.
The buffer is a sensitivity parameter. No aggro radius or current location is
known. Exit 1 for a veto, 2 for invalid evidence and 3 for inconclusive.
"""
import argparse
from datetime import datetime, timedelta, timezone
import json
import math
from pathlib import Path
import re

from scripts import replay_physical_telemetry_zone as telemetry
from scripts.compare_physical_player_context_pair import load
from scripts.physical_rift import _utc_tick_order_key
from scripts.waypoint_local_corridor import GUARD, _number
from scripts.waypoint_local_course import LATERAL, LIMITS, PADDING
from scripts.waypoint_local_course_replay import PINS
from scripts.waypoint_navigation_candidate import _xyz

ZONE = "z0000000CB7B53FD7"
BRACKETS = {
    "ready-01": "E823AAFFD4FF39985B312687BD8CD2045F6786CADDEEC717D7FA711CF616315F",
    "turn-01/lua": "48584E3E7AE5B834EF6A38E6AAB0533502E9479AC7E6189E609F61E5DEA7AC66",
}


def _gap(leg, xyz):
    """Distance to the closed padded rectangle shared by both directions."""
    a, b = leg["startXYZ"], leg["endXYZ"]
    dx, dz = b[0]-a[0], b[2]-a[2]
    length = math.hypot(dx, dz)
    if length <= GUARD:
        raise ValueError("degenerate leg")
    x, z = xyz[0]-a[0], xyz[2]-a[2]
    along = (dx*x + dz*z)/length
    cross = abs(dz*x - dx*z)/length
    return math.hypot(max(-PADDING-along, along-length-PADDING, 0), max(cross-LATERAL, 0))


def _sightings(path, pin, now):
    doc, digest = load(path, pin)
    verified = telemetry.replay(path)
    if (verified["evidenceSummarySha256"] != digest or verified["hostName"] != "LEGION"
            or verified["playerUnitId"] != "u035400012FA2D207"
            or verified["zoneIdCandidate"] != ZONE):
        raise ValueError("wrong Telemetry bracket")
    frames = {}
    for i, scan in enumerate(doc["passes"], 1):
        if _utc_tick_order_key(scan["completedAtUtc"]) > (now, 0):
            raise ValueError("future acquisition")
        for j, row in enumerate(scan["frames"], 1):
            if "sha" not in row or row["seq"] in frames:
                continue
            wire = path.parent/f"pass-{i:02d}"/f"frame-{j:02d}.wire"
            raw = wire.read_bytes()
            if wire.is_symlink() or telemetry.digest(raw) != row["sha"].upper():
                raise ValueError("wire changed after replay")
            frame = telemetry.exact_json(raw[len(telemetry.PREFIX):-len(telemetry.SUFFIX)])
            frames[row["seq"]] = frame, scan, row["sha"]
    latest = frames[verified["lastSourceSequence"]][0]["frameTime"]
    observations = []
    for seq, (frame, scan, sha) in frames.items():
        target, uid = frame.get("target"), frame.get("targetId")
        if frame.get("eventScope") != "player-selected-target/2":
            raise ValueError("wrong selection scope")
        if frame["selectionState"] == "none" and uid is None and target in ({}, None):
            continue
        if (frame["selectionState"] != "selected" or type(target) is not dict
                or type(uid) is not str or not re.fullmatch(r"u[0-9A-F]{16}", uid)
                or target.get("id") != uid or uid == frame["playerId"]):
            raise ValueError("ambiguous selected target")
        if target.get("relation") != "hostile":
            continue
        xyz = [target.get("coord"+axis) for axis in "XYZ"]
        _xyz(xyz, "hostile position")
        level = target.get("level")
        if level is not None and (type(level) is not int or level <= 0):
            raise ValueError("invalid hostile level")
        start = scan["startedAtUtc"]
        observations.append(dict(unitId=uid, level=level, xyz=xyz,
                                 radius=_number(target.get("radius"), 0, 1e6),
                                 sequence=seq, wireSha256=sha, hostScanStartedUtc=start,
                                 secondsSinceScanStart=(now-_utc_tick_order_key(start)[0]).total_seconds(),
                                 secondsBehindLatestLuaInBracket=latest-frame["frameTime"]))
    return verified, observations


def review(root, course, buffer_xz, *, now=None):
    root = Path(root)
    now = datetime.now(timezone.utc) if now is None else now
    if course not in PINS or not isinstance(now, datetime) or now.utcoffset() != timedelta(0):
        raise ValueError("expected pinned course and UTC time")
    _number(buffer_xz, 0, 1e6)
    data, digest = load(root/"long-corridor"/f"course-{course}-01.json", PINS[course])
    if (data["schema"] != "rr2.local-course/1" or data["host"] != "LEGION"
            or data["modelPassed"] is not True or data["lateral"] != LATERAL
            or data["endpointPadding"] != PADDING or not data["legs"]
            or any(data[k] is not v for k, v in LIMITS.items())):
        raise ValueError("expected stopped local course")
    sources, positives = {}, []
    for source, pin in BRACKETS.items():
        verified, rows = _sightings(root/"navigation-live-02"/source/"summary.json", pin, now)
        sources[source] = verified
        for row in rows:
            center, leg = min((_gap(segment, row["xyz"]), i)
                              for i, segment in enumerate(data["legs"], 1))
            positives.append(dict(row, source=source, leg=leg, centerGapXZ=center,
                                  gapXZ=max(0., center-row["radius"])))
    hits = [r for r in positives if r["gapXZ"] <= buffer_xz + GUARD]
    return dict(schema="rr2.historical-hostile-veto/1", course=course, courseSha256=digest,
                status="historical-hostile-veto" if hits else "inconclusive",
                reviewedAtUtc=now.isoformat(), bufferXZ=buffer_xz, sources=sources,
                hostileSightings=len(positives), inBufferSightings=len(hits),
                nearest=min(positives, key=lambda r: r["gapXZ"], default=None),
                coverageComplete=False, **LIMITS,
                scope="Historical selected targets only. All levels included. Horizontal distance "
                      "to padded course less observed radius. Host scan age cannot date a Lua "
                      "observation. No unselected census, current occupancy or aggro inference.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root")
    parser.add_argument("course", choices=PINS)
    parser.add_argument("--buffer-xz", type=float, required=True)
    try:
        result = review(**vars(parser.parse_args()))
        print(json.dumps(result, allow_nan=False, indent=2))
        raise SystemExit(1 if result["inBufferSightings"] else 3)
    except (ValueError, TypeError, OSError, KeyError, ArithmeticError, AttributeError) as exc:
        parser.error(str(exc))
