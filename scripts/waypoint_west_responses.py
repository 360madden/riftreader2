"""Offline paired responses from the pinned West course, never input authority.

Each row retains a single pulse's requested ms, candidate midpoint minus
request in ms, rate (W units/s or A/D signed degrees/ms), and signed lateral
displacement in game units. Timing midpoints are estimates.
"""
import json
import math
from pathlib import Path

from scripts import replay_guarded_terrain_course as course
from scripts.compare_physical_player_context_pair import load
from scripts.replay_physical_defense import check, digest
from scripts.replay_physical_telemetry_zone import exact_json
from scripts.waypoint_heading import heading_error
from scripts.waypoint_seed_feedback import _hold
from scripts.waypoint_west_contact_observations import AUDIT


# Three separately replayed walking legs outside the 68-pulse West audit.
# Only the last leg recorded input handoffs. No continuity is implied.
HELD_OUT_STAGES = ("stage-leg01", "stage-leg02a", "stage-leg03")
HELD_OUT_AUDIT = "0FCA18FBA02C54D4915B38B2031D04AF62AFFC4FF16F91F6BBB6E231CA77CA67"


def group_key(key, requested_ms):
    """Classify requested duration before accounting for any observed excess."""
    check(type(key) is str and key.lower() in ("w", "a", "d")
          and type(requested_ms) is int and 20 <= requested_ms <= 150, "invalid West pulse request")
    key = key.lower()
    return key, requested_ms > (100 if key == "w" else 40)


def _response(action, before, after):
    key, = action["keys"]
    request, seed = action["holdMilliseconds"], action["seedFeedback"]
    group = group_key(key, request)
    check(key == group[0]
          and seed["beforeSource"] == before["source"] and seed["afterSource"] == after["source"]
          and before["source"] != after["source"], "unexpected West pulse or pose pair")
    mid, source = _hold(action, key)
    check(source == seed["holdSource"] == "sendinput-window-midpoint"
          and mid == seed["holdMilliseconds"], "missing or mismatched West hold window")
    if key == "w":
        angle = math.radians(before["bearing"])
        dx, dz = (after["position"][axis]-before["position"][axis] for axis in "xz")
        along = seed["alongDistance"]
        lateral = dx*math.cos(angle)-dz*math.sin(angle)
        check(along > 0 and math.isclose(along, dx*math.sin(angle)+dz*math.cos(angle),
                                         rel_tol=0., abs_tol=1e-12)
              and math.isclose(abs(lateral), seed["crossDistance"], rel_tol=0., abs_tol=1e-12),
              "inconsistent West translation")
        rate = along*1000/mid
    else:
        turn = heading_error(after["bearing"], before["bearing"])
        check(turn == seed["observedDegrees"] and (turn > 0 if key == "a" else turn < 0),
              "inconsistent West turn")
        rate, lateral = turn/mid, 0.
    check(math.isfinite(rate) and math.isfinite(lateral), "nonfinite West response")
    return group, (request, mid-request, rate, lateral)


def _stage(directory, stage):
    folder = directory/stage["name"]
    result, _ = load(folder/"result.json", stage["resultSha256"])
    path = folder/"poses.jsonl"
    check(not path.is_symlink() and 0 < path.stat().st_size < 2**20, "invalid West pose log")
    raw = path.read_bytes()
    check(digest(raw) == stage["posesSha256"], "changed West poses")
    poses = [exact_json(line) for line in raw.splitlines()]
    actions = result["actions"]
    check(len(poses) == stage["poses"] and len(actions) == stage["pulses"]
          and len(actions) == len(stage["turnRequests"])+len(stage["traces"]), "West pulse count")
    # A walking leg acquires another fresh pose after the stationary pair.
    first = 2 if stage["traces"] else 1
    for i, action in enumerate(actions, first):
        yield _response(action, poses[i], poses[i+1])


def _groups(directory, stages):
    groups = {}
    for stage in stages:
        for group, response in _stage(directory, stage):
            groups.setdefault(group, []).append(response)
    return {group: tuple(rows) for group, rows in groups.items()}


def held_out_groups(root):
    """Challenge response estimates with nine other pulses, preserving absent groups."""
    directory = Path(root)/"navigation-live-02"
    audits = [course.replay(directory, [name]) for name in HELD_OUT_STAGES]
    raw = json.dumps(audits, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
    check(digest(raw) == HELD_OUT_AUDIT, "changed held-out West replay")
    groups = _groups(directory, [audit["stages"][0] for audit in audits])
    requested = {group: tuple(row[0] for row in rows) for group, rows in groups.items()}
    check(requested == {("w", True): (150,)*5, ("w", False): (86, 82, 51), ("a", False): (20,)},
          "incomplete held-out West responses")
    return groups


def response_groups(root):
    """Return chronological tuples keyed by (key, long), using requests >100 ms W or >40 ms A/D."""
    directory = Path(root)/"navigation-live-02"
    audit, _ = load(directory/"audit-fence01.json", AUDIT)
    current = course.replay(directory, [stage["name"] for stage in audit["stages"]])
    course._same(current, audit, "changed West replay")
    groups = _groups(directory, audit["stages"])
    check(groups.keys() == {(key, long) for key in "wad" for long in (False, True)}
          and sum(map(len, groups.values())) == audit["pulses"], "incomplete West responses")
    return groups
