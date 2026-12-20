"""Offline audit of explicitly ordered, completed guarded stages.

python -m scripts.replay_guarded_terrain_course NAVIGATION_DIR stage-turn01 ...
"""
import argparse
from dataclasses import asdict
from functools import lru_cache
import json
import math
from pathlib import Path, PureWindowsPath
import re

from scripts import physical_motion_terrain as motion, physical_waypoints as wp
from scripts import replay_physical_defense as defense, replay_physical_telemetry_zone as zone
from scripts.compare_physical_player_context_pair import load
from scripts.movement_controller import MovementAction, Position, planar_distance
from scripts.replay_physical_defense import check, ticks
from scripts.waypoint_grade_pulse import grade_pulse_limit
from scripts.waypoint_heading import approach_plan, choose_turn, damp_lane_turn, entry_target
from scripts.waypoint_local_corridor import CATEGORIES
from scripts import waypoint_seam_reference as seam, waypoint_watch_reference as watch
from scripts import waypoint_watch_checkpoint as checkpoint
from scripts.waypoint_terrain_feedback import TerrainFeedback
from scripts.waypoint_west_reference import DIRECT, PROJECTION

REFS = [
    ("local-square.json", "D4A6BB1F04B22ED54202C1501C03DDC736B297F4D90348F0CA9C2B84FC26F54F"),
    ("local-out.json", "9E3E1E320AD69467296D78248C7B2FA0464720FE4C038B6AAD821B3585530068"),
]
BASIS = "B14DD2963008E584F6160A766F3DCD05BEA8344665ACD25ADF9EDBCFAB470F7F"


def _same(actual, expected, label):
    def canonical(row):
        return json.dumps(row, allow_nan=False, sort_keys=True)
    check(canonical(actual) == canonical(expected), label)


def _normalized(data):
    # Compare names and pinned bytes without reopening paths supplied by a stage.
    return dict(data, references=[dict(r, path=PureWindowsPath(r["path"]).name)
                                  for r in data["references"]])


def _stationary(a, b):
    drift, yaw = wp.pose_drift(a, b)
    check(a.acquired < b.acquired and drift <= .05 and yaw <= .5, "discontinuous poses")
    return drift, yaw


def _poses(folder, identity, key, guard, previous):
    path = folder/"poses.jsonl"
    check(not path.is_symlink() and 0 < path.stat().st_size < 2**20, "pose log")
    raw = path.read_bytes()
    poses, windows = [], []
    for line in raw.splitlines():
        row = zone.exact_json(line)
        name = PureWindowsPath(row["source"]).name
        check(re.fullmatch(r"physical-native-facing-[0-9a-f]{32}\.json", name), "pose source")
        src, digest = load(wp.ROOT/"artifacts"/name, row["sha256"])
        observation = src["observation"]
        values = wp.physical_rift._native_values("facing", src)
        check(digest == row["sha256"] and src["status"] == "complete"
              and src["identity"] == observation["identity"] == identity
              and values["sampleCount"] == 1 and values["playerKey"] == key
              and values["positionSource"] == "entity-owned-position-component+0x48"
              and values["selectedTargetProjectionCandidate"] is None, "facing source identity")
        pose = wp.Snapshot(Position(**values["positionXYZCandidate"]), values["bodyBearingDegreesCandidate"],
                           defense.number(row["acquired"]), row["source"])
        _same(row, dict(**asdict(pose), terrain=guard.check(pose.position), sha256=digest), "pose projection")
        begin, end = ticks(observation["startedAtUtc"]), ticks(values["sampledAtUtc"])
        check(previous < begin < end and (not poses or poses[-1].acquired < pose.acquired), "pose order")
        if poses:
            check(abs((end-windows[0][1])/defense.T-(pose.acquired-poses[0].acquired)) < .010,
                  "inconsistent pose clock")
        poses.append(pose)
        windows.append((begin, end))
        previous = end
    return poses, windows, defense.digest(raw)


def _attempts(rows):
    if all("captureAttempts" not in r for r in rows):
        return None
    counts = [r.get("captureAttempts") for r in rows]
    check(all(defense.integer(c, 1, 3) for c in counts), "partial or invalid capture attempts")
    return counts


def _forward(folder, i, action, before, after, goal, anchor, basis, guard):
    measured = folder/f"measured-{i}.json"
    report = motion.compare(guard.floor, guard.model["meshSha256"], pulse=measured, trace_xyz=True)
    saved, digest = load(measured, report["sources"][0]["sha256"])
    _same(saved, action, "measured delivery")
    check(report["comparisonPassed"] and report["unitKey"] == basis["identity"]["unitKey"],
          "trace lacks distinct held progress or terrain support")
    p, ms = before.position, action["holdMilliseconds"]
    calibration = wp.candidate_calibrations(basis, -before.bearing)[0]["w"]
    seed = wp.verify_translation(before, after, calibration, action)
    predicted = math.hypot(goal.x-p.x-calibration.dx_per_ms*ms, goal.z-p.z-calibration.dz_per_ms*ms)
    pulse = MovementAction("w", ms, planar_distance(p, goal), predicted)
    model = guard.predict(p, goal, pulse, calibration)
    fb = action["xyzFeedback"]
    rows = [fb["beforeXYZ"], *action["xyzTrace"]["samples"], fb["afterXYZ"]]
    points = [Position(*(r[k] for k in "xyz")) for r in rows]
    check(wp.spatial_distance(points[-1], after.position) < .020, "trace endpoint vs pose")
    trace = guard.trace(p, goal, points, leg_start=anchor, max_travel=model["maxTravel"])
    terrain, pin = load(folder/f"terrain-{i}.json")
    _same(terrain, dict(model=model, trace=trace), "terrain projection")
    return seed, dict(**trace, captureAttempts=_attempts(rows),
                      heldIntermediate=report["xyzTrace"]["heldIntermediateCount"],
                      maxSlopeDegrees=report["chordSupport"]["maxSlopeDegrees"],
                      measuredSha256=digest, terrainSha256=pin)


def _direct_west(model):
    bounds = model["obstacleXZ"]
    direct = {k for k, row in bounds.items() if row["referenceSha256"] == PROJECTION}
    if not direct and "directWestSha256" not in model:
        return False
    check(model.get("directWestSha256") == PROJECTION and direct == set(DIRECT),
          "invalid direct West signature")
    return True


def _lane_source(model):
    pins = {name: row["referenceSha256"] for name, row in model["obstacleXZ"].items()}
    facets = {name for name, row in model["obstacleXZ"].items() if "facetCheck" in row}
    if facets:
        check(facets == {"watch-mesh"} and model.get("directWatchSha256") == watch.INDEX
              and checkpoint.route.model_digest(model) == checkpoint.FOOT_MODEL,
              "invalid final Watch facet signature")
    direct = {k for k, pin in pins.items() if pin == seam.INDEX}
    approach = {k for k, pin in pins.items() if pin == watch.INDEX}
    if "wideSeamSha256" in model or model.get("meshSha256") == seam.WIDE_FLOOR:
        check(model.get("wideSeamSha256") == model.get("meshSha256") == seam.WIDE_FLOOR
              and model.get("directSeamSha256") == seam.INDEX and direct == set(seam.DIRECT)
              and set(pins) == CATEGORIES | direct and not facets
              and all(pins[k] in (REFS[0][1], REFS[1][1]) for k in CATEGORIES-direct)
              and "directWatchSha256" not in model and "directWestSha256" not in model,
              "invalid wide seam signature")
        return "seam-wide"
    if approach or "directWatchSha256" in model or model.get("meshSha256") == watch.FLOOR:
        check(model.get("directWatchSha256") == watch.INDEX and model.get("meshSha256") == watch.FLOOR
              and approach == set(watch.DIRECT) and direct == set(seam.DIRECT)
              and "directSeamSha256" not in model and "directWestSha256" not in model
              and PROJECTION not in pins.values(), "invalid direct Watch signature")
        return "watch-facets" if facets else "watch"
    if direct or "directSeamSha256" in model or model.get("meshSha256") == seam.FLOOR:
        check(model.get("directSeamSha256") == seam.INDEX and model.get("meshSha256") == seam.FLOOR
              and direct == set(seam.DIRECT) and "directWestSha256" not in model
              and PROJECTION not in pins.values(), "invalid direct seam signature")
        return "seam"
    return "west" if _direct_west(model) else "transfer"


def _variant(recorded):
    check(type(recorded) is dict and ("seamDetour" not in recorded or recorded["seamDetour"] is True),
          "invalid Watch seam detour")
    if "westBypass" in recorded:
        check(recorded["westBypass"] is True and "seamDetour" not in recorded,
              "invalid Watch West bypass")
        return "westBypass"
    return "seamDetour" if "seamDetour" in recorded else "original"


def _stage_source(start):
    source = _lane_source(start["terrain"])
    selected = start.get("watchCheckpoint", {})
    bypass = _variant(selected) == "westBypass"
    if bypass or source == "seam-wide":
        mode = {"seam-wide": "seam", "west": "west", "watch": "watch", "watch-facets": "watch"}
        check(bypass and source in mode and selected.get("mode") == mode[source]
              and "approach" in start, "missing or mismatched West bypass checkpoint")
    check(source != "watch-facets" or "watchCheckpoint" in start, "missing final Watch checkpoint")
    return source


def _lane_reader(patch):
    """Rebuild only from known local files, regardless of any path in a stage."""
    refs = [(patch/"livecheck-archive-02"/name, sha) for name, sha in REFS]

    @lru_cache(maxsize=4)
    def lane(origin, bearing, distance, source):
        check(source in ("watch", "watch-facets", "seam", "seam-wide", "west", "transfer"), "unknown lane source")
        mode = "watch" if source == "watch-facets" else source
        floor = (patch/f"{mode}-01/terrain.obj" if mode in ("seam", "seam-wide", "watch")
                 else patch/"livecheck-position-01/terrain-6912-3072.obj")
        return TerrainFeedback(floor, refs, Position(*origin), bearing, distance, lateral=1., padding=1.75,
                               west_root=patch if source == "west" else None,
                               seam_root=patch if source in ("seam", "seam-wide") else None,
                               wide_seam=source == "seam-wide",
                               watch_root=patch if mode == "watch" else None,
                               watch_facets=source == "watch-facets")
    return lane


def _approach(start, pose, guard, rates):
    station = guard.goal(guard.length)
    detour = _variant(start.get("watchCheckpoint", {})) != "original"
    plan = approach_plan(pose.position, pose.bearing, station, rates,
                         forward_limit=grade_pulse_limit(guard.model), split_long_turns=detour)
    _same(start["approach"], plan, "changed approach")
    _same(start["goal"], asdict(station) if plan["action"] == "walk" else None, "approach station")
    check(start["heading"] == plan["heading"] and (plan["action"] == "walk"
          or start["laneTurnDamping"] is False), "approach heading")


def _entry_lua(folder, claim, doc, review, first_pose_at, *, interior):
    """Resolve selection against the already verified defense stream and action log."""
    kind = "interior" if interior else "anchor"
    fields = {"luaPosition", "luaSequence", "luaSelectedAt"}
    if interior:
        fields.add("nativeProjection")
    check(type(claim) is dict and set(claim) == fields, f"invalid {kind} claim")
    seq, when = claim["luaSequence"], defense.number(claim["luaSelectedAt"])
    check(defense.integer(seq) and when < first_pose_at, f"invalid {kind} selection")
    # 'now', 'sampledAt', 'luaSelectedAt' and native acquired time are host
    # monotonic seconds. Neither Lua frameTime nor UTC is in this clock domain.
    decisions = [d for d in doc["actions"] if d["now"] <= when]
    check(decisions and decisions[-1]["sequence"] == seq and decisions[-1]["action"] == "watch",
          f"{kind} selection was not the latest consumed watch frame")
    path = folder/"observations.jsonl"
    check(not path.is_symlink(), f"invalid {kind} observations")
    with path.open("rb") as stream:
        raw = stream.read(8*2**20+1)
    check(0 < len(raw) <= 8*2**20 and defense.digest(raw) == review["observationsSha256"],
          f"changed {kind} observations")
    rows = [zone.exact_json(line) for line in raw.splitlines()]
    i = seq-rows[0]["sequence"]
    check(0 < i < len(rows)-review["unconsumedTail"] and rows[i]["sequence"] == seq
          and rows[i]["telemetryReady"] is True
          and rows[i]["sampledAt"] <= decisions[-1]["now"]
          and 0 <= when-rows[i]["sampledAt"] <= defense.source.MAX_SECONDS
          and (i+1 == len(rows) or when < rows[i+1]["sampledAt"]),
          f"stale or ambiguous {kind} frame")
    row = rows[i]
    frame = defense.live.decode_frame(row["wire"].encode(), rows[0]["sessionId"], doc["playerId"])["frame"]
    player = frame["player"]
    values = [player["coord"+axis] for axis in "XYZ"]
    check(frame["sequence"] == seq and player["player"] is True
          and player["id"].casefold() == doc["playerId"].casefold()
          and all(type(x) in (int, float) and math.isfinite(x) for x in values),
          f"invalid {kind} Lua position")
    point = Position(*map(float, values))
    _same(claim["luaPosition"], asdict(point), f"changed {kind} Lua position")
    return point


def _watch_claim(start):
    """The old explicit interior claim is also valid without reacquisition."""
    inside, anchor = "watchInterior" in start, "watchAnchor" in start
    if "watchReacquire" in start:
        check(start["watchReacquire"] is True and inside != anchor
              and type(start.get("approach")) is dict and type(start.get("watchCheckpoint")) is dict
              and start.get("positionInterlock") is True, "invalid Watch reacquisition")
    else:
        check(not anchor, "Watch anchor requires reacquisition")
    if inside or anchor:
        check("watchCheckpoint" in start and "approach" in start, "entry requires Watch approach")
        return "watchInterior" if inside else "watchAnchor"
    return None


def _checkpoint(root, start, position, guard, *, lua=None, preinput=()):
    """Independently match the stationary native pose to the selected guide."""
    check("approach" in start, "checkpoint requires approach")
    claim = _watch_claim(start)
    recorded = start["watchCheckpoint"]
    variant = _variant(recorded)
    options = dict(west_bypass=True) if variant == "westBypass" else dict(seam_detour=variant == "seamDetour")
    rows = checkpoint.checkpoints(root, **options)
    if claim:
        interior = claim == "watchInterior"
        check(lua is not None and len(preinput) >= 2 and preinput[1] == position,
              "missing Watch start evidence")
        if "watchReacquire" in start:
            check(len(preinput) == (3 if start["goal"] is None else 4), "missing Watch dispatch position")

        def match(point):
            if "watchReacquire" in start:
                guide, inside = checkpoint.reacquire(rows, point)
                check(inside is interior, "changed Watch entry kind")
                return guide
            return checkpoint.locate(rows, point, interior=True)

        row = match(lua)
        guard.check(lua)
        for point in preinput:
            check(wp.spatial_distance(lua, point) <= .02 and match(point) == row, "Watch pose disagreement")
            guard.check(point)
        if interior:
            _same(start[claim]["nativeProjection"], checkpoint.interior_projection(row, position),
                  "changed interior projection")
    else:
        row = checkpoint.locate(rows, position)
    selected = checkpoint.confirm(row, guard, **options)
    _same(recorded, selected, "changed Watch checkpoint")
    trimmed = start["laneTurnDamping"] and start["goal"] is not None and selected["maximumForwardMs"] > 100
    check(start.get("entryHeadingTrim") is trimmed, "changed Watch entry trim")


def _entry(folder, start, poses, guard, doc, review):
    check("seamDetour" not in start and "westBypass" not in start
          and ("entryHeadingTrim" not in start or "watchCheckpoint" in start),
          "missing or misplaced Watch checkpoint")
    claim = _watch_claim(start)
    # Walking adds a third native pose before the first dispatch.
    count = 3 if claim and start["goal"] is not None else 2
    check(len(poses) >= count, "missing preinput pose")
    anchor = poses[1].position
    if claim:
        lua = _entry_lua(folder, start[claim], doc, review, poses[0].acquired, interior=claim == "watchInterior")
        points = [p.position for p in poses[:count]]
        if "positionInterlock" in start:
            movement = review.get("movement") or {}
            deliveries = movement.get("deliveries")
            check(start["positionInterlock"] is True and movement.get("positionInterlock") is True
                  and deliveries and "luaPosition" in deliveries[0],
                  "missing Watch dispatch position")
            points.append(Position(**deliveries[0]["luaPosition"]))
        _checkpoint(folder.parent.parent, start, anchor, guard, lua=lua, preinput=points)
    else:
        check(planar_distance(guard.origin, anchor) <= .30, "initial envelope")
        if "watchCheckpoint" in start:
            _checkpoint(folder.parent.parent, start, anchor, guard)


def _steering(start, poses, actions, rates):
    """Recompute the initial trim and damping, then ordinary subsequent turns."""
    enabled = start.get("laneTurnDamping", False)
    trim = start.get("entryHeadingTrim", False)
    turn = start["goal"] is None
    check(type(enabled) is bool and not (turn and enabled), "invalid lane damping flag")
    check(type(trim) is bool and (not trim or (enabled and "watchCheckpoint" in start
          and "approach" in start and start["approach"]["maximumForwardMs"] > 100)), "invalid entry trim")
    first = 1 if turn else 2
    target = refreshed = start["heading"]
    paired = not turn and trim and start.get("watchReacquire") is True
    if not turn:
        # run_leg recomputes its target at the extra pose read after start.json.
        goal, origin = Position(**start["goal"]), poses[first].position
        refreshed = math.degrees(math.atan2(goal.x-origin.x, goal.z-origin.z))
        # Keep one correction target through the entire alignment. Walking
        # still checks the refreshed aim even if the reviewed aim drove a turn.
        target = entry_target(poses[first].bearing, refreshed, start["heading"]) if paired else refreshed
    decisions = []
    for i, action in enumerate(actions):
        before, after = poses[first+i:first+i+2]
        if action["keys"] == ["w"]:
            if trim and i == 0:
                check(choose_turn(before.bearing, target, rates, trim=True) is None, "missed entry trim")
            if "approach" in start:
                check(defense.integer(action["holdMilliseconds"], 20, start["approach"]["maximumForwardMs"]),
                      "forward request over grade cap")
            check(not turn and abs(wp.heading_error(refreshed, before.bearing)) <= 4
                  and (not paired or abs(wp.heading_error(start["heading"], before.bearing)) <= 4)
                  and abs(wp.heading_error(refreshed, after.bearing)) <= 4, "fresh forward heading")
            continue
        if "approach" in start and not turn:
            check(start["approach"]["maximumForwardMs"] > 100, "unexpected inline turn at grade cap")
        nominal = choose_turn(before.bearing, target, rates, trim=trim and i == 0)
        check(nominal is not None and len(decisions) == i, "unexpected steering request")
        expected = (damp_lane_turn(nominal, before.bearing, target, start["terrain"]["bearing"])
                    if enabled and i == 0 else nominal)
        actual = action["holdMilliseconds"]
        check(action["keys"] == [expected.key] and defense.integer(actual, 20, 150)
              and actual == expected.hold_ms and 0 <= nominal.hold_ms-actual <= 8, "steering request mismatch")
        if paired:
            change = wp.heading_error(after.bearing, before.bearing)
            check(change*rates[expected.key] > 0 and abs(change) >= .25, "unexpected turn response")
        residual = abs(wp.heading_error(target, after.bearing))
        check(residual <= 4 or residual < abs(nominal.error_degrees)-.5, "steering did not improve")
        decisions.append(dict(key=expected.key, targetDegrees=target, errorDegrees=nominal.error_degrees,
                              nominalHoldMs=nominal.hold_ms, requestedHoldMs=actual,
                              shortenedMs=nominal.hold_ms-actual, remainingDegrees=residual))
    check(abs(wp.heading_error(refreshed, poses[-3].bearing)) <= 4, "fresh result heading")
    return decisions


def _dispatch_poses(start, motion, poses, pose_hash):
    """Bind position handoffs to individually reconstructed native facing sources."""
    if "positionInterlock" not in start:
        check("positionInterlock" not in motion, "unexpected position handoffs")
        return
    check(start["positionInterlock"] is True and motion.get("positionInterlock") is True
          and motion["posesSha256"] == pose_hash, "changed dispatch pose sources")
    first = 1 if start["goal"] is None else 2
    for i, delivery in enumerate(motion["deliveries"], first):
        _same(delivery["expectedPosition"], asdict(poses[i].position), "unexpected dispatch pose")
        check(poses[i].acquired <= delivery["luaSelectedAt"] < poses[i+1].acquired,
              "dispatch outside native poses")


def _stage_watch(start, review):
    """Bind the separately loaded stage to its validated defense watch."""
    expected = "postTurnWatch" if start["goal"] is None else "postArrivalWatch"
    motion, finish = review["movement"], review.get("motionFinish", {})
    fields = {name for name in defense.WATCH_FIELDS if name in finish
              or name+"Seconds" in start or name+"Seconds" in motion}
    if not fields:
        return expected, None
    key = expected+"Seconds"
    check(fields == {expected} and expected in finish and defense.integer(start.get(key))
          and start[key] == motion.get(key), "changed stage watch")
    return expected, dict(finish[expected], requestedSeconds=start[key])


def _stage_idle_checks(doc, count, zone_start, windows, watch):
    # Defense replay verifies the optional stationary interval and its final
    # idle check. The original idle must still follow both settled poses.
    idle = [ticks(x["receipt"]["sampledAtUtc"]) for x in doc["inputs"]]
    extra = watch["nativeChecks"]+1 if watch and watch["seconds"] else 0
    check(len(idle) == count+3+extra and idle[0] < zone_start
          and windows[1][1] < idle[1] and windows[-1][1] < idle[count+2], "stage time bracket")
    return idle


def _stage(folder, basis, lane):
    doc, receipt_sha = load(folder/"receipts.json")
    check(doc["stopped"] is False and doc["defenseEnabled"] is True, "incomplete stage")
    review = defense.replay(folder)
    movement = review["movement"]
    check(review["status"] == "consistent" and review["receiptsSha256"] == receipt_sha
          and not review["anyRecordedHazard"] and movement and movement["stageResultRecorded"]
          and all(r["released"] and r["followingNativeTickObserved"] for r in movement["deliveries"]),
          "unresolved guarded window")
    start, start_sha = load(folder/"start.json")
    check("laneTurnDamping" not in start or movement["handoffsRecorded"],
          "missing steering handoff evidence")
    result, result_sha = load(folder/"result.json")
    settle, settle_sha = load(folder/"settled.json")
    target, binding = doc["target"], start["binding"]
    key = str(int(doc["playerId"][1:], 16))
    info, identity, zone_sha = zone._native(folder/"native-zone.json", start["zone"], target)
    check(start["zone"]["sha256"].upper() == zone_sha and info["selfKey"] == key == basis["identity"]["unitKey"]
          and target["hostName"] == "LEGION"
          and info["zoneIdCandidate"] == "z0000000CB7B53FD7" and binding["basisSha256"] == BASIS
          and target["executableSha256"].upper() == basis["identity"]["gameBuildSha256"], "stage binding")
    _same(binding["calibrationIdentity"], basis["identity"], "calibration identity")
    _same(binding["runtimeIdentity"], dict(machine="LEGION", processId=target["processId"], unitKey=key,
          processStartUtcTicks=target["processStartUtcTicks"], gameBuildSha256=target["executableSha256"]),
          "runtime identity")
    # PhysicalAdapter reuses only the numerical seed across process epochs.
    reused = any(target[k] != basis["identity"][k] for k in ("processId", "processStartUtcTicks"))
    check(binding.get("mode") == ("reused-seed" if reused else "measured-epoch"), "calibration mode")
    model = start["terrain"]
    check(0 < model["distanceXZ"] <= 4, "invalid lane length")
    source = _stage_source(start)
    guard = lane(tuple(model["origin"]), model["bearing"], model["distanceXZ"], source)
    _same(_normalized(model), _normalized(guard.model), "terrain model")
    poses, windows, poses_sha = _poses(folder, identity, key, guard, ticks(info["sampledAtUtc"]))
    turn = start["goal"] is None
    actions = result["actions"]
    approach = "approach" in start
    kind = "approach" if approach else "turn" if turn else "leg"
    check(len(poses) == len(actions)+(4 if turn else 6) and 1 <= len(actions) <= 5
          and folder.name.startswith("stage-"+kind), "unexpected stage or pose count")
    _dispatch_poses(start, movement, poses, poses_sha)
    watch_name, watch_result = _stage_watch(start, review)
    idle = _stage_idle_checks(doc, len(actions), ticks(info["startedAtUtc"]), windows, watch_result)
    _stationary(*poses[:2])
    _same(start["start"], asdict(poses[1]), "starting pose")
    anchor, heading = poses[1].position, start["heading"]
    _entry(folder, start, poses, guard, doc, review)
    check(-180 <= heading <= 180
          and abs(wp.heading_error(heading, poses[1].bearing)) <= (100 if turn else 35), "initial envelope")
    if not turn:
        goal = Position(**start["goal"])
        _stationary(poses[1], poses[2])
        distance = min(guard.length, planar_distance(guard.origin, goal))
        check(wp.spatial_distance(goal, guard.goal(distance)) < 1e-7
              and .30 < planar_distance(anchor, goal) <= 3.25
              and heading == math.degrees(math.atan2(goal.x-anchor.x, goal.z-anchor.z))
              and result["goal"] == start["goal"] and result["start"] == asdict(poses[2].position), "wrong goal")
        _same(result["calibrationBinding"], binding, "result calibration binding")
    rates = {k: basis["turnCalibrationCandidate"]["rates"][k]["degreesPerMillisecondCandidate"]
             for k in ("a", "d")}
    if approach:
        check("laneTurnDamping" in start and movement["handoffsRecorded"], "incomplete approach")
        _approach(start, poses[1], guard, rates)
    requests = _steering(start, poses, actions, rates)
    traces, yaw, files = [], [], set()
    for i, entry in enumerate(actions, 1):
        action = dict(entry)
        feedback = action.pop("seedFeedback")
        delivery, _ = load(folder/f"delivery-{i}.json", movement["deliveries"][i-1]["sha256"])
        _same(action, delivery, "delivery projection")
        index = i if turn else i+1
        before, after = poses[index:index+2]
        key_name, = action["keys"]
        times = action["inputCallTiming"]
        fb = action.get("xyzFeedback")
        left, right = (fb["beforeXYZ"], fb["afterXYZ"]) if fb else (times, times)
        check(windows[index][1] < idle[i+1] < ticks(left["startedAtUtc"]) < ticks(right["completedAtUtc"])
              < windows[index+1][0], "pulse outside poses")
        angle = abs(wp.heading_error(heading, before.bearing))
        if key_name == "w":
            check(not turn and angle <= 4, "forward heading")
            seed, trace = _forward(folder, i, action, before, after, goal, anchor, basis, guard)
            traces.append(trace)
            files.update((f"measured-{i}.json", f"terrain-{i}.json"))
        else:
            check(not traces and angle <= (100 if turn else 35) and (turn or i <= 2)
                  and wp.spatial_distance(after.position, anchor) < .020, "invalid turn")
            seed = wp.verify_turn(before, after, key_name, rates[key_name], action)
            requests[i-1].update(holdMidpointMs=seed["holdMilliseconds"], yawDegrees=seed["observedDegrees"])
            yaw.append(seed["observedDegrees"])
        _same(feedback, dict(seed, beforeSource=before.source, afterSource=after.source), "seed feedback")
    if traces:
        recorded = [t["captureAttempts"] is not None for t in traces]
        check(all(recorded) or (not any(recorded) and not movement["handoffsRecorded"]),
              "missing capture attempts")
    check(files == {p.name for pattern in ("measured-*", "terrain-*") for p in folder.glob(pattern)},
          "trace inventory")
    final = poses[-3]
    check(result["position"] == asdict(final.position) and result["bearing"] == final.bearing
          and abs(wp.heading_error(heading, final.bearing)) <= 4, "result pose")
    _stationary(final, poses[-2])
    drift, angle = _stationary(*poses[-2:])
    samples = [{k: v for k, v in asdict(p).items() if k != "selected_target"} for p in poses[-2:]]
    check(settle["status"] == "pass" and settle["samples"] == samples and settle["xyzDrift"] == drift
          and settle["yawDriftDegrees"] == angle and poses[-2].acquired-final.acquired >= .35
          and poses[-1].acquired-poses[-2].acquired >= .25, "settle mismatch")
    if turn:
        check(result["headingError"] == wp.heading_error(heading, final.bearing)
              and all(wp.spatial_distance(p.position, anchor) < .020 for p in poses), "turn drift")
        error = 0.
    else:
        _stationary(*poses[-4:-2])
        error = max(planar_distance(goal, p.position) for p in poses[-4:])
        check(traces and result["movementPulses"] == len(traces) and result["turnPulses"] == len(yaw)
              and result["totalHoldMs"] == sum(a["holdMilliseconds"] for a in actions)
              and result["distance"] == planar_distance(final.position, goal)
              and result["acquired"] == final.acquired and error <= .29
              and all(abs(p.position.y-goal.y) <= .5-.020327 for p in poses[-4:]), "arrival")
    rows = [guard.check(p.position) for p in poses]
    metrics = dict(name=folder.name, pulses=len(actions), poses=len(poses), traces=traces,
                   laneTurnDamping=start.get("laneTurnDamping"), turnRequests=requests,
                   handoffsRecorded=movement["handoffsRecorded"], turnTravelDegrees=math.fsum(map(abs, yaw)),
                   signedTurnDegrees=math.fsum(yaw), arrivalErrorXZ=error, settleDrift=drift,
                   displacementXZ=planar_distance(anchor, poses[-1].position),
                   maxHeightBound=max(r["heightBound"] for r in rows),
                   maxLateral=max(abs(r["lateral"]) for r in rows),
                   minimumObstacleXZ=model["minimumObstacleXZ"], floorLower=model["modeledFloorLowerBound"],
                   receiptsSha256=receipt_sha, observationsSha256=review["observationsSha256"],
                   posesSha256=poses_sha, startSha256=start_sha, resultSha256=result_sha, settledSha256=settle_sha)
    if watch_result:
        metrics[watch_name] = watch_result
    if approach:
        metrics["approach"] = start["approach"]
    if "positionInterlock" in start:
        metrics["positionInterlock"] = True
    for field in ("watchCheckpoint", "watchReacquire", "watchAnchor", "watchInterior"):
        if field in start:
            metrics[field] = start[field]
    if "directWestSha256" in model:
        metrics["directWestSha256"] = PROJECTION
    if "directSeamSha256" in model:
        metrics["directSeamSha256"] = seam.INDEX
    if source == "seam-wide":
        metrics["wideSeamSha256"] = seam.WIDE_FLOOR
    if "directWatchSha256" in model:
        metrics["directWatchSha256"] = watch.INDEX
    owner = (target, identity, binding, review["sourceIdentitySha256"], review["epoch"])
    return metrics, owner, poses, idle[0], idle[-1]


def replay(directory, stages):
    directory = Path(directory)
    lane = _lane_reader(directory.parent)
    basis, pin = wp.read_waypoints_basis(wp.ROOT/".local/waypoints-calibration/legion")
    check(pin == BASIS and isinstance(stages, (tuple, list)) and stages, "missing stages or changed calibration")

    rows, previous = [], None
    watch_variant = None
    for name in stages:
        check(re.fullmatch(r"stage-(?:leg|turn|approach)[0-9]{2,}[a-z0-9-]*", name)
              and not (directory/name).is_symlink(), "invalid stage name")
        row, owner, poses, begin, end = _stage(directory/name, basis, lane)
        # All three variants share the West connectors and final Watch lanes.
        # A bypass requires a confirmed checkpoint on every stage.
        if "watchCheckpoint" in row:
            variant = _variant(row["watchCheckpoint"])
            check((watch_variant is None or watch_variant == variant)
                  and (variant != "westBypass" or not rows or watch_variant is not None),
                  "changed Watch course variant")
            watch_variant = variant
        else:
            check(watch_variant != "westBypass", "missing West bypass checkpoint")
        if previous:
            check(owner == identity and last < begin, "stage identity or time discontinuity")
            drift, angle = _stationary(previous, poses[0])
            row.update(joinDrift=drift, joinYawDegrees=angle, idleCheckGapSeconds=(begin-last)/defense.T)
        else:
            identity, initial = owner, poses[0]
        previous, last = poses[-1], end
        rows.append(row)
    traces = [t for r in rows for t in r["traces"]]
    counts = [c for t in traces for c in (t["captureAttempts"] or [])]
    reductions = [request["shortenedMs"] for r in rows for request in r["turnRequests"]]
    return dict(schema="rr2.guarded-terrain-course-replay/1", status="consistent", stages=rows,
                target=identity[0], basisSha256=pin, start=asdict(initial), end=asdict(previous),
                legs=sum(bool(r["traces"]) for r in rows), pulses=sum(r["pulses"] for r in rows),
                dampingEnabledLegs=sum(r["laneTurnDamping"] is True for r in rows),
                shortenedTurns=sum(ms > 0 for ms in reductions), shortenedHoldMs=sum(reductions),
                recordedHandoffs=sum(r["pulses"] for r in rows if r["handoffsRecorded"]),
                heldIntermediate=sum(t["heldIntermediate"] for t in traces),
                sampledPathXZ=math.fsum(t["pathXZ"] for t in traces),
                sampledPoints=sum(t["sampleCount"] for t in traces),
                captureAttempts=dict(pointsReporting=len(counts), maximum=max(counts, default=None),
                                     reacquiredPoints=sum(c > 1 for c in counts),
                                     extraReads=sum(c-1 for c in counts)),
                maxSlopeDegrees=max((t["maxSlopeDegrees"] for t in traces), default=None),
                turnTravelDegrees=math.fsum(r["turnTravelDegrees"] for r in rows),
                displacementXZ=planar_distance(initial.position, previous.position),
                maxCrossTrack=max((t["maxCrossTrack"] for t in traces), default=0.),
                maxArrivalXZ=max(r["arrivalErrorXZ"] for r in rows),
                maxHeightBound=max(r["maxHeightBound"] for r in rows+traces),
                maxLateral=max(r["maxLateral"] for r in rows+traces),
                minimumObstacleXZ=min(r["minimumObstacleXZ"] for r in rows),
                floorLower=min(r["floorLower"] for r in rows), **defense.LIMITS,
                worldCollisionVerified=False, scope="Recorded stages only. Sampled W chords, "
                "static terrain and observed endpoint continuity. No producer authentication, "
                "continuous motion, clearance or coverage of gaps between stages.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory")
    parser.add_argument("stages", nargs="+")
    try:
        print(json.dumps(replay(**vars(parser.parse_args())), indent=2, allow_nan=False))
    except (ValueError, TypeError, KeyError, AttributeError, OSError, ArithmeticError, RuntimeError) as exc:
        parser.error(str(exc))
