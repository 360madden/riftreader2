"""Fence the stopped Watch west-to-Plaza guide before the unresolved deck.

audit_corridor() accepts the exact assembled offline route (including repeated
junction points). review() additionally reopens the archived geometry and
continuous replay evidence. Indices are zero based. No playback document is
produced. The controller radius is a modeled limit, not a braking guarantee.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.movement_controller import DEFAULT_MAX_CROSS_TRACK
from scripts.verify_navigation_sweep import read_mesh
from scripts.waypoint_bridge_section import ARRIVAL, CLEARANCE, GUARD, HORIZONTAL, RADIUS, VERTICAL
from scripts.waypoint_navigation_candidate import _read_document, MAX_CANDIDATE_BYTES
from scripts.waypoint_support_margin import _offline
from scripts.waypoint_surface_profile import _point

# The westernmost vertex of the entire pinned body, including non-support faces.
WEST_X = 7224.147912163451
DECK_SHELL, OTHER_SHELL = .050001, .100001
LEG_RADIUS = 6.0
CENTER_LIMIT = math.nextafter(WEST_X - math.fsum(
    (RADIUS, HORIZONTAL, DECK_SHELL, CLEARANCE, GUARD)), -math.inf)
TUBE = ARRIVAL + DEFAULT_MAX_CROSS_TRACK
ROUTE = "5D209BE8975DAFAE4B7CB0545704A3159A314ADC6B75836C93042338AFCC7C8F"
MODEL = "B9519BB77FC2CE0F65F8A0728080D2ED09972469A2E66B1F4F97E7E8A2460ED1"
REPLAY = "828E8E6A161B1CABB632ED2C520660ABD45B84875C47AF3534B189CBCEE23F55"
CLEAR = "493CCDFDF6FF1A828A3D1424F39AB076F86FB595F4BF518479B7BEE4ED81EED2"
MESH = "092531B774F55CC0C109E59D0BBA64467331B6304585517AB080CDF969189098"
SHELL = "C566DFC9B5AED82942E1B8B3D95712FA4D34346DAB04AEBBCBC323F9DA5DBC47"
MARGINS = "584EAEF03B64D0D165CD7441A02DD44964223294FC9005913C47AEE537392F9D"
BOUNDS = "424830EAC1C8954B347F7B38F78376D297E5CE982061541D717F62760D5A05B4"
FLAGS = dict(STOP=True, simulationOnly=True, executionEligible=False,
             worldCollisionVerified=False, inputSent=False, navigationQualified=False)


def _require(ok, reason):
    if not ok:
        raise ValueError(reason)


def _prefix(points, bounds):
    # X is affine on every chord. The body's half-space is independent of
    # altitude, slope, seams and the full vertical error in either direction.
    first = next((i for i, x in enumerate(bounds) if x >= CENTER_LIMIT), len(points))
    return dict(lastGoal=first-1 if first else None, goalXYZ=list(points[first-1]) if first else None,
                firstBlockedGoal=first if first < len(points) else None,
                blockedCenterUpperX=bounds[first] if first < len(points) else None,
                minimumReservedSlackX=CENTER_LIMIT-max(bounds[:first]) if first else None)


def _fence(points, requested_goal):
    _require(isinstance(points, list) and 2 <= len(points) <= 500, "invalid route")
    for p in points:
        _point(p)
    _require(requested_goal is None or type(requested_goal) is int and 0 <= requested_goal < len(points),
             "invalid requested goal")
    arrival = [x+ARRIVAL for x, _, _ in points]
    tube = [x+TUBE for x, _, _ in points]
    # Cross-track bounds apply to an infinite line and cannot bound overshoot.
    # Reserve every direction of the full controller radius from any previous
    # arrival, including a new reading error at that start. CENTER_LIMIT already
    # reserves the independent error at the moving center.
    reach = [tube[0]] + [max(end, start+HORIZONTAL+LEG_RADIUS)
                        for start, end in zip(arrival, tube[1:])]
    stop = _prefix(points, reach)
    cut = stop["firstBlockedGoal"]
    return dict(schema="rr2.bridge-fence/1", deckWestX=WEST_X, centerXStrictUpper=CENTER_LIMIT,
                requestedGoal=requested_goal,
                requestedGoalFenced=cut is not None and (requested_goal is None or requested_goal >= cut),
                checkpoint=stop, arrivalOnly=_prefix(points, arrival), tubeOnly=_prefix(points, tube),
                budgets=dict(deckShell=DECK_SHELL, radius=RADIUS, strictObstacleMargin=CLEARANCE,
                             horizontal=HORIZONTAL, vertical=VERTICAL, roundingGuard=GUARD,
                             arrivalRadius=ARRIVAL, lateral=DEFAULT_MAX_CROSS_TRACK,
                             controllerRadius=LEG_RADIUS),
                scope="Only the pinned western approach. The half-space excludes the entire deck "
                      "under the modeled controller radius. Other surfaces are not certified across "
                      "this radius. No physical stopping distance, route release or resumption.",
                **FLAGS)


def audit_corridor(corridor, *, requested_goal=None):
    """Offline veto for join_approach(..., 92). Never bypass an earlier blocked leg."""
    _require(corridor.get("schema") == "rr2.corridor-review/1" and _offline(corridor),
             "expected a stopped corridor")
    points = corridor["pointsXYZ"]
    _require(len(points) == corridor["pointCount"], "wrong corridor length")
    return _audit_points(points, requested_goal)


def _audit_points(points, requested_goal):
    _require(len(points) == 280, "wrong corridor length")
    report = _fence(points, requested_goal)
    # Fixture coordinates sometimes spell an integral float as an integer.
    data = json.dumps([list(map(float, p)) for p in points], separators=(",", ":"), allow_nan=False).encode()
    _require(hashlib.sha256(data).hexdigest().upper() == ROUTE, "wrong corridor or direction")
    return dict(report, routeSha256=ROUTE, meshSha256=MESH, archivedReplayChecked=False)


def _latest_arrivals(goals, arc):
    # Saved terrain profiles contain each pulse endpoint and extra seam points.
    # Reverse greedy matching gives the latest possible arrival for every goal
    # among nondecreasing assignments. Repeated goals may share a sample.
    latest = []
    j = len(arc)-1
    for x, _, z in reversed(goals):
        while j >= 0 and math.hypot(arc[j][0]-x, arc[j][2]-z) > ARRIVAL+GUARD:
            j -= 1
        _require(j >= 0, "missing chronological arrival")
        latest.append(j)
    return latest[::-1]


def _check_arc(goals, track, last):
    arc = track["continuousXYZ"]
    trace = track["trace"]
    _require(track["jump"] == 0 and track["goals"] == len(goals)
             and len(arc) >= len(trace) >= 2 and trace[0] == arc[0] and trace[-1] == arc[-1],
             "incomplete reconstruction")
    _require(arc[0][::2] == goals[0][::2] and math.dist(arc[-1][::2], goals[-1][::2]) <= ARRIVAL,
             "wrong reconstruction direction or endpoint")
    vertices = iter(arc)
    _require(all(any((p[0], p[2]) == (x, z) for p in vertices) for x, _, z in trace),
             "omitted pulse endpoint")
    stop = _latest_arrivals(goals, arc)[last]
    # Include every intermediate vertex, not just the nearest approach to the goal.
    index = max(range(stop+1), key=lambda i: arc[i][0])
    upper = arc[index][0]+TUBE
    _require(upper < CENTER_LIMIT, "swept prefix reaches deck fence")
    return dict(lastPossibleArrivalVertex=stop, furthestVertex=index,
                sweptCenterUpperX=upper, reservedSlackX=CENTER_LIMIT-upper)


def _load(path, digest):
    obj, actual = _read_document(path, MAX_CANDIDATE_BYTES)
    _require(actual == digest, "changed "+path.name)
    _require(obj["STOP"] is True and obj["navigationQualified"] is False
             and obj["executionEligible"] is False and obj["worldCollisionVerified"] is False,
             "unexpected evidence authority")
    return obj


def review(root, *, requested_goal=None):
    """Reopen the exact retained artifacts, without following any embedded paths."""
    source = Path(root)/"livecheck-connect-02"
    archive = Path(root)/"livecheck-archive-02"
    model = _load(source/"west-plaza-model.json", MODEL)
    replay = _load(source/"west-plaza-replay.json", REPLAY)
    clearance = _load(source/"west-plaza-clearance.json", CLEAR)
    shell = _load(archive/"bridge-shell-final-full.json", SHELL)
    margins = _load(archive/"watch-margins.json", MARGINS)
    bounds = _load(archive/"body-margin-bounds.json", BOUNDS)
    mesh, _ = read_mesh(archive/"p0384-body02.obj", MESH)
    _require(min(p[0] for f in mesh for p in f) == WEST_X and shell["meshSha256"] == MESH
             and shell["shell"] == DECK_SHELL and margins["maxMargin"] == OTHER_SHELL
             and shell["proved"] == 0 and shell["overlapExamples"] == 56, "deck evidence changed")
    _require(replay["model"] == clearance["model"] == shell["modelSha256"] == MODEL
             and clearance["replay"] == shell["replaySha256"] == REPLAY
             and REPLAY in margins["pins"].values() and REPLAY in bounds["pins"].values()
             and replay["horizontal"] == model["horizontal"] == HORIZONTAL
             and replay["vertical"] == model["vertical"] == VERTICAL, "archive mismatch")
    _require(_offline(model) and _offline(replay), "expected stopped simulations")
    points = model["proposedXYZ"]
    report = _audit_points(points, requested_goal)
    last = report["checkpoint"]["lastGoal"]
    _require(last is not None, "no initial checkpoint")
    rows = {r["name"]: r for r in clearance["results"]}
    profiles = ("combined", "ideal", "slow", "fast", "jitter", "drift", "noise")
    forward = [f"{name}-{k}" for name in profiles for k in range(4)]
    tested = {}
    floor, obstacle = [], []
    for name in forward:
        row = rows[name]
        floor.append(row["floor"])
        obstacle.append(min(row["distinct"]-OTHER_SHELL, row["core"]-OTHER_SHELL,
                            margins["results"][name]["distinctMinusMaxMargin"],
                            bounds["trips"][name]["west-mesh"]["lower"],
                            bounds["trips"][name]["watch-cylinder"]["lower"]))
        _require(row["positive"] and row["floor"] > 0 and row["unresolved"] == 0
                 and obstacle[-1] > CLEARANCE,
                 "prior represented clearance unresolved")
        tested[name] = _check_arc(points, replay["results"][name], last)
    return dict(report, archivedReplayChecked=True, modelSha256=MODEL, replaySha256=REPLAY,
                clearanceSha256=CLEAR, shellSha256=SHELL, marginSha256=MARGINS, boundsSha256=BOUNDS,
                outboundTracks=len(tested), traces=tested,
                priorFloorWithoutDeckShell=min(floor), priorDistinctWithMargin=min(obstacle),
                minimumSweptSlackX=min(row["reservedSlackX"] for row in tested.values()),
                evidenceScope="The existing floor, mesh and core bounds apply to reconstructed tracks "
                              "only. Empty or missing bodies and engine contacts remain unresolved.")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--goal-index", type=int)
    try:
        args = parser.parse_args(argv)
        result = review(args.root, requested_goal=args.goal_index)
        print(json.dumps(result, indent=2, allow_nan=False))
    except (ValueError, OSError, TypeError, KeyError, IndexError, AttributeError, OverflowError) as exc:
        print(f"Invalid bridge fence evidence: {exc}", file=sys.stderr)
        return 2
    return int(result["requestedGoalFenced"])


if __name__ == "__main__":
    raise SystemExit(main())
