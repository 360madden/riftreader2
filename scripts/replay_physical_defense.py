"""Offline consistency check of one saved DefenseWindow directory.

Unkeyed digests and replay can detect inconsistent records, not authenticate
their producer. A terminal in-flight read may have no matching policy action.
Guarded stages also replay saved movement receipts against native tick changes.
No game, review image or independent input proof is read.
"""
import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import json
import math
from pathlib import Path, PureWindowsPath
from statistics import median
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import physical_defense_window as window
from scripts import physical_survival_wire as source
from scripts import survival_live as live
from scripts.physical_combat_watch import CombatWatch, WINDOW, _unit, recent_baseline_attack, sparse_observation
from scripts.waypoint_defense import WaypointDefense, incoming_damage, _json, _ready
from scripts.waypoint_heading import heading_error
from scripts.waypoint_motion_interlock import validate_position_veto, validate_release, validate_withheld

T = window.TICKS_PER_SECOND
BASE = datetime(1, 1, 1, tzinfo=timezone.utc)
# UTC endpoints are INSIDE the monotonic read interval. Allow 2 ms clock
# disagreement, never add it to the 600 ms read or source cadence budgets.
SLACK = T // 500
LIMITS = dict(STOP=True, inputSent=False, executionEligible=False, navigationQualified=False,
              movementAuthorized=False, automaticResume=False, gameResponseVerified=False,
              keyCausalityVerified=False, eventCoverageConfirmed=False)


class ReplayError(ValueError):
    pass


def check(ok, reason):
    if not ok:
        raise ReplayError(reason)


def integer(n, lo=1, hi=2**63-1):
    return type(n) is int and lo <= n <= hi


def number(n):
    check(type(n) in (float, int) and math.isfinite(n) and 0 <= n < 1e12, "invalid-clock")
    return n


def ticks(s):
    date, digit = live.physical_rift._utc_tick_order_key(s)
    d = date-BASE
    return ((d.days*86400+d.seconds)*1_000_000+d.microseconds)*10+digit


def date(t):
    return BASE+timedelta(microseconds=t//10)


def stats(values):
    v = sorted(1000*x for x in values)
    return dict(count=len(v), median=median(v), p95=v[math.ceil(.95*len(v))-1], maximum=v[-1]) if v else None


def digest(data):
    return hashlib.sha256(data).hexdigest().upper()


def _coverage(scope, expected):
    """A saved scope omits location. Check consistency and any supplied pin."""
    mode = scope["mode"]
    if mode == "publisher-ring":
        check(expected is None and set(scope) == {"mode", "slotCount", "slotBytes", "frameByteLimit",
                                                   "frameSearchExhausted", "ringSearchExhausted"}
              and integer(scope["slotCount"], 8, 8) and integer(scope["slotBytes"], 8, 8)
              and integer(scope["frameByteLimit"], 8192, 8192)
              and type(scope["frameSearchExhausted"]) is bool and type(scope["ringSearchExhausted"]) is bool,
              "invalid-publisher-ring-scope")
        return None
    seeds, bands = scope["discoveredBands"], scope["readableBands"]
    size = scope["bytesPerScan"]
    if mode in ("compact", "packed"):
        width = source.PACKED_BAND if mode == "packed" else source.COMPACT_BAND
        limit = source.MAX_SCOPE // width
        check(set(scope) == {"mode", "bandBytes", "discoveredBands", "discoveryExhausted",
                             "readableBands", "adjacentBands", "spanCount", "bytesPerScan"}
              and expected is None and type(scope["discoveryExhausted"]) is bool
              and integer(scope["bandBytes"], width, width)
              and integer(seeds, 1, limit) and integer(bands, seeds, limit)
              and integer(size, 1, min(source.MAX_SCOPE, bands*width))
              and integer(scope["adjacentBands"], 0, limit-1) and scope["adjacentBands"] == bands-seeds
              and integer(scope["spanCount"], 1, min(1024, size)), f"invalid-{mode}-scope")
        return None
    check(mode in ("discovered", "rediscovered") and integer(scope["bandBytes"], source.BAND, source.BAND)
          and integer(seeds, 1, 4) and integer(bands, seeds, 4 if mode == "rediscovered" else 3*seeds)
          and integer(size, 1, min(source.MAX_SCOPE, bands*source.BAND)), "invalid-scan-scope")
    if mode == "discovered":
        check("coverageSha256" not in scope and expected is None, "unexpected-or-unmatched-coverage")
        return None
    hint = scope.get("coverageSha256")
    check(set(scope) == {"mode", "bandBytes", "discoveredBands", "discoveryExhausted", "coverageSha256",
                          "readableBands", "adjacentBands", "spanCount", "bytesPerScan"}
          and type(scope["discoveryExhausted"]) is bool
          and integer(scope["adjacentBands"], 0, 3) and scope["adjacentBands"] == bands-seeds
          and integer(scope["spanCount"], 1, min(1024, size))
          and isinstance(hint, str) and len(hint) == 64 and all(c in "0123456789ABCDEF" for c in hint)
          and (expected is None or hint == expected), "invalid-or-unmatched-coverage")
    return hint


def _publisher_ring(row, previous):
    """Only the selected slot has retained wire bytes. Audit rotation of all eight digests."""
    info = row["acquisition"]
    check(set(info) == {"hostReadStartedUtc", "hostReadCompletedUtc", "utcTimingScope",
                        "elapsedMilliseconds", "selectedSequence", "scans", "scope",
                        "matchingGenerations", "slotFrameSha256", "selectedSlot"},
          "invalid-publisher-ring-acquisition")
    slots, selected = info["slotFrameSha256"], info["selectedSlot"]
    check(integer(row["sequence"], 8) and integer(info["matchingGenerations"], 8, 8)
          and integer(selected, 0, 7) and selected == (row["sequence"]-1) % 8
          and isinstance(slots, list) and len(slots) == 8
          and all(isinstance(h, str) and len(h) == 64 and all(c in "0123456789ABCDEF" for c in h)
                  for h in slots)
          and len(set(slots)) == 8 and slots[selected] == row["wireSha256"],
          "invalid-publisher-ring-slots")
    if previous is not None:
        old = previous["acquisition"]["slotFrameSha256"]
        check(row["sequence"] == previous["sequence"]+1
              and all((h != old[i]) == (i == selected) for i, h in enumerate(slots)),
              "invalid-publisher-ring-rotation")


def packets(rows, target, player, session, *, expected_coverage_sha256=None):
    _coverage(rows[0]["acquisition"]["scope"], expected_coverage_sha256)
    watch = CombatWatch(target, session, player)
    observations, hazards, npc = [], [], {}
    last = lower = upper = None
    for i, row in enumerate(rows):
        wire = row["wire"].encode("utf-8")
        decoded = live.decode_frame(wire, session, player)
        f = decoded["frame"]
        r = watch.observe(wire, target=target)
        check(row["schema"] == "rr2.physical-survival-wire/1" and row["target"] == target
              and row["sessionId"] == session and row["playerId"] == player
              and row["baseline"] is (i == 0) and row["telemetryReady"] is (i != 0)
              and row["STOP"] is True and all(row[k] is False for k in
                  ("inputSent", "focusChanged", "executionEligible"))
              and wire.find(live.SUFFIX)+len(live.SUFFIX) == len(wire)
              and row["wireSha256"] == digest(wire) and row["frameSha256"] == decoded["frameSha256"]
              and f["eventScope"] == "selected-or-self/1" and _unit(f["player"]["id"]) == player
              and all(_json(row[k]) == _json(f[k]) for k in ("epoch", "sequence", "frameTime")),
              "inconsistent-observation")
        check(sparse_observation(f, r) and not r["skippedFrames"]
              and (not i or r["healthMax"] == observations[0][0]["healthMax"]),
              "gap-or-unsafe-observation")
        info = row["acquisition"]
        scope = info["scope"]
        check(_json(scope) == _json(rows[0]["acquisition"]["scope"]), "bad-acquisition")
        if scope["mode"] == "publisher-ring":
            _publisher_ring(row, rows[i-1] if i else None)
            check(len(wire) <= scope["frameByteLimit"], "bad-acquisition")
        else:
            check(integer(info["matchingBands"], 1, scope["readableBands"])
                  and (scope["mode"] == "discovered" or scope["bytesPerScan"] >= len(wire)),
                  "bad-acquisition")
        a, b = number(row["startedAt"]), number(row["sampledAt"])
        begin, end = (ticks(info[k]) for k in ("hostReadStartedUtc", "hostReadCompletedUtc"))
        elapsed = number(info["elapsedMilliseconds"])/1000
        check(0 < elapsed <= b-a <= source.MAX_SECONDS and 0 < end-begin <= source.MAX_SECONDS*T
              and abs((end-begin)-elapsed*T) <= SLACK
              and info["utcTimingScope"] == "host-read-window-not-lua-production-time"
              and integer(info["selectedSequence"]) and info["selectedSequence"] == f["sequence"]
              and integer(info["scans"], 1, 32) and integer(info["matchingGenerations"], 1, source.MAX_MARKERS),
              "bad-acquisition")
        low, high = end-round(b*T), begin-round(a*T)
        lower, upper = (max(lower, low), min(upper, high)) if i else (low, high)
        check(lower-upper <= SLACK, "inconsistent-utc-clock")
        if i:
            prev = rows[i-1]
            check(last < begin and prev["sampledAt"] <= a
                  and 0 < b-prev["sampledAt"] <= source.MAX_SECONDS
                  and 0 < f["frameTime"]-prev["frameTime"] <= source.MAX_SECONDS
                  and abs((b-rows[0]["sampledAt"])-(f["frameTime"]-rows[0]["frameTime"])) <= source.MAX_SKEW,
                  "acquisition-gap")
        last = end
        if r["alert"] or recent_baseline_attack(r) or r["combat"] or r["health"] < r["healthMax"]:
            pair = incoming_damage(f, r)
            if pair is not None:
                _, attack = pair
                npc.setdefault(_unit(attack["caster"]), attack["clock"])
            hazards.append(dict(sequence=f["sequence"], events=r["newEvents"], health=r["health"],
                                combat=r["combat"], incoming=r["incomingCount"],
                                latestLowerLevelHostileNpcDamage=pair is not None and pair[0] == r["attackSequence"],
                                precedingLowerLevelHostileNpcDamage=pair is not None and pair[0] < r["attackSequence"]))
        observations.append((r, f))
    return observations, hazards, npc, (lower+upper)//2


def native(doc, rows, maximum):
    logs = doc["inputs"]
    first = logs[0]["receipt"]
    review = first["reviewTicks"]
    owner = first["owner"]
    stop = PureWindowsPath(first["stopFile"])
    check(integer(review) and integer(owner["processId"]) and integer(owner["processStartUtcTicks"])
          and stop.is_absolute() and stop.name == "owner.stop"
          and int(doc["target"]["processStartUtcTicks"]) < review, "invalid-owner-or-review")
    begin = ticks(rows[0]["acquisition"]["hostReadStartedUtc"])
    end = ticks(rows[-1]["acquisition"]["hostReadCompletedUtc"])
    check(end-review <= (window.MAX_REVIEW+source.MAX_SECONDS)*T, "expired-window")
    previous = max(owner["processStartUtcTicks"], review)
    calls, combat = [], []
    alerted = False
    for i, log in enumerate(logs):
        r = log["receipt"]
        at = ticks(r["sampledAtUtc"])
        sent = r["inputSent"]
        done = ticks(r["releasedAtUtc"]) if sent else at
        delay = number(log["elapsedSeconds"])
        operation = r["operation"]
        check(0 < delay <= (source.MAX_SECONDS if i else 3) and previous < at <= done
              and (done-at) <= delay*T+SLACK and done-review <= window.MAX_REVIEW*T
              and (begin <= at <= end if i else at < begin and operation == "idle-check")
              and integer(r["reviewedInputTick"], 0, 2**32-1) and integer(r["maximumHealth"])
              and integer(r["holdMilliseconds"])
              and integer(r["target"]["processId"]) and integer(r["target"]["processStartUtcTicks"])
              and type(sent) is bool and (not sent or i == len(logs)-1)
              and (sent or all(r[k] is None for k in ("attackTicks", "insertedAtUtc",
                  "releasedAtUtc", "releasedInputTick", "releaseFallback"))), "invalid-native-order")
        window._same_receipt(r, doc["target"], int(doc["playerId"][1:], 16), maximum, first,
                             r["reviewedInputTick"], (owner["processId"], owner["processStartUtcTicks"]),
                             first["stopFile"], operation=operation, sent=sent, now=date(done))
        if operation == "idle-check":
            check(not alerted and not combat, "idle-after-alert")
            alerted = r["status"] == "guard-alert"
        else:
            check(doc.get("defenseEnabled") is True, "unconfirmed-defense-mode")
            if sent:
                check(combat and combat[-1] is logs[i-1]["receipt"]
                      and combat[-1]["reviewedInputTick"] == r["reviewedInputTick"],
                      "changed-input-before-strike")
            else:
                check(not combat, "standby-ready-already-spent")
            combat.append(r)
        previous = done
        calls.append(dict(operation=operation, status=r["status"], health=r["health"], combat=r["combat"],
                          sent=sent, roundTripMs=1000*delay,
                          inputTickChanged=i > 0 and r["reviewedInputTick"] != logs[i-1]["receipt"]["reviewedInputTick"],
                          holdMs=(done-ticks(r["insertedAtUtc"]))/10000 if sent else None,
                          sampledRelativeMs=(at-begin)/10000))
    return calls, combat


def handoff(read, index, receipt, done, after, end):
    raw = read(f"handoff-{index}.json", 4096)
    row = json.loads(raw, object_pairs_hook=live._strict_object)
    expected = 2 if receipt["status"] in ("blocked", "input-uncertain") else 0
    check(row["schema"] == "rr2.motion-handoff/1" and integer(row["index"]) and row["index"] == index
          and integer(row["exitCode"], 0, 2) and row["exitCode"] == expected
          and [row["key"]] == receipt["keys"] and integer(row["holdMs"], 20, 150)
          and row["holdMs"] == receipt["holdMilliseconds"]
          and row["canonicalReceiptSha256"] == digest(_json(receipt).encode())
          and integer(row["recheckedInputTick"], 0, 2**32-1)
          and isinstance(row["validationUtc"], str) and isinstance(row["recheckedAtUtc"], str),
          "invalid-motion-handoff")
    start, finish = ticks(row["validationUtc"]), ticks(row["recheckedAtUtc"])
    check(start % 10 == finish % 10 == 0 and done <= start <= finish <= end
          and (after is None or finish < ticks(after["sampledAtUtc"])), "invalid-handoff-time")
    return date(start), row, digest(raw)


POSITION_FIELDS = {"expectedPosition", "luaSequence", "luaSelectedAt"}


def _dispatch_position(record, pose, rows, observed, doc, idle, admission, offset):
    """Bind a planned pose to the last consumed watch frame before dispatch."""
    check(POSITION_FIELDS <= record.keys(), "missing-position-handoff")
    expected = record["expectedPosition"]
    seq, when = record["luaSequence"], number(record["luaSelectedAt"])
    acquired = number(pose["acquired"])
    check(isinstance(expected, dict) and set(expected) == set("xyz")
          and all(type(v) in (int, float) and abs(v) <= 1e7 for v in expected.values())
          and _json(expected) == _json(pose["position"]) and integer(seq)
          and 0 <= when-acquired < 2 and offset+round(acquired*T) <= idle+SLACK
          and idle < offset+round(when*T) <= admission+SLACK, "invalid-position-handoff")
    decisions = [d for d in doc["actions"] if d["now"] <= when]
    i = seq-rows[0]["sequence"]
    check(0 < i < len(rows) and rows[i]["sequence"] == seq and decisions
          and decisions[-1]["sequence"] == seq and decisions[-1]["action"] == "watch"
          and rows[i]["sampledAt"] <= decisions[-1]["now"]
          and 0 <= when-rows[i]["sampledAt"] <= source.MAX_SECONDS
          and ticks(rows[i]["acquisition"]["hostReadCompletedUtc"]) <= admission
          and (i+2 >= len(rows) or rows[i+2]["startedAt"] > when), "stale-dispatch-position")
    # The sampler records completion before enqueuing. One newer read could
    # still be in validation, but starting a second proves the first was queued.
    overlap = i+1 < len(rows) and rows[i+1]["sampledAt"] <= when
    player = observed[i][1]["player"]
    xyz = [player.get("coord"+axis) for axis in "XYZ"]
    check(player.get("player") is True and all(type(v) in (float, int) and math.isfinite(v) for v in xyz)
          and math.dist(xyz, [expected[k] for k in "xyz"]) < .020, "lua-position-disagreement")
    return dict(expectedPosition=expected, luaPosition=dict(zip("xyz", xyz)), luaSequence=seq,
                luaSelectedAt=when, possibleEnqueueOverlap=overlap)


WATCH_FIELDS = {"postArrivalWatch": "arrival", "postTurnWatch": "turn"}


def _turn_anchor(start, result, poses, settled):
    """Bind the recorded in-place correction to both settled watch samples."""
    check(result and result["status"] == "facing" and result["pulses"] > 0
          and integer(result.get("movementPulses", 0), 0, 0)
          and all(a.get("keys") in (["a"], ["d"]) and a.get("windowsInputInserted") is True
                  for a in result["actions"])
          and settled.get("status") == "pass" and len(poses) == result["pulses"]+4,
          "unsettled-turn-watch")
    # Two initial poses, one feedback per release, then two settled samples.
    # The course replay independently reconstructs the approach and pulse sizes.
    positions = []
    for pose in poses:
        check(isinstance(pose, dict) and isinstance(pose.get("source"), str) and pose["source"],
              "invalid-turn-watch-pose")
        point, bearing = pose.get("position"), pose.get("bearing")
        check(isinstance(point, dict) and set(point) == set("xyz")
              and all(type(v) in (int, float) and abs(v) <= 1e7 for v in point.values())
              and type(bearing) in (int, float) and -180 <= bearing <= 180, "invalid-turn-watch-pose")
        positions.append([point[k] for k in "xyz"])
    first, final, target = poses[1], poses[-3], start["heading"]
    keys = ("position", "bearing", "acquired", "source")
    check(all(math.dist(p, positions[1]) < .020 for p in positions)
          and all(number(a["acquired"]) < number(b["acquired"]) and a["source"] != b["source"]
                  for a, b in zip(poses, poses[1:]))
          and all(_json(start["start"][k]) == _json(first[k]) for k in keys)
          and abs(heading_error(first["bearing"], poses[0]["bearing"])) <= .5
          and abs(heading_error(target, first["bearing"])) <= 100
          and _json(result["position"]) == _json(final["position"])
          and _json(result["bearing"]) == _json(final["bearing"])
          and type(result["headingError"]) in (int, float)
          and result["headingError"] == heading_error(target, final["bearing"])
          and abs(result["headingError"]) <= 4, "invalid-turn-watch-pose")
    for action, before, after in zip(result["actions"], poses[1:-3], poses[2:-2]):
        sign = 1 if action["keys"] == ["a"] else -1
        error = heading_error(target, before["bearing"])
        remaining = abs(heading_error(target, after["bearing"]))
        check(sign*error > 4 and sign*heading_error(after["bearing"], before["bearing"]) >= .25
              and (remaining <= 4 or remaining < abs(error)-.5), "invalid-turn-watch-response")
    samples = settled.get("samples")
    yaw = abs(heading_error(poses[-1]["bearing"], poses[-2]["bearing"]))
    check(isinstance(samples, list) and len(samples) == 2 and all(
        _json(s) == _json({k: p[k] for k in keys}) and abs(heading_error(target, p["bearing"])) <= 4
        for s, p in zip(samples, poses[-2:]))
        and poses[-2]["acquired"]-final["acquired"] >= .35
        and poses[-1]["acquired"]-poses[-2]["acquired"] >= .25
        and number(settled["xyzDrift"]) == math.dist(*positions[-2:])
        and number(settled["yawDriftDegrees"]) == yaw <= .5, "invalid-turn-watch-settle")


def _watch_positions(doc, rows, observed, poses, settled, offset, field):
    """Recheck the Lua position on every watch and close row against the settled native pose."""
    check(isinstance(doc["motionFinish"], dict), "invalid-motion-finish")
    marker = doc["motionFinish"].get(field)
    kind = WATCH_FIELDS[field]
    check(isinstance(marker, dict) and integer(marker.get("startSequence")) and integer(marker.get("startedTicks")),
          "invalid-motion-finish")
    i = marker["startSequence"]-rows[0]["sequence"]
    begin = marker["startedTicks"]
    started = number(marker.get("startedAt"))
    actions = doc["actions"]
    check(0 < i < len(rows) and i < len(actions) and actions[i]["sequence"] == marker["startSequence"]
          and abs(offset+round(started*T)-begin) <= SLACK
          and 0 <= started-number(rows[i]["sampledAt"]) <= source.MAX_SECONDS
          and number(actions[i]["now"]) <= started
          and (i+1 == len(actions) or number(actions[i+1]["now"]) > started),
          f"invalid-{kind}-watch-start")
    samples = settled.get("samples")
    check(isinstance(samples, list) and len(samples) == 2 and len(poses) >= 2 and all(
        _json(p["position"]) == _json(s["position"]) and p["acquired"] == s["acquired"]
        for p, s in zip(poses[-2:], samples)) and number(poses[-2]["acquired"]) < number(poses[-1]["acquired"])
        and offset+round(poses[-1]["acquired"]*T) < begin, f"invalid-{kind}-watch-anchor")
    anchor = [poses[-1]["position"][axis] for axis in "xyz"]
    for _, frame in observed[i:]:
        player = frame["player"]
        position = [player.get("coord"+axis) for axis in "XYZ"]
        check(player.get("player") is True and all(type(v) in (int, float) and math.isfinite(v)
              for v in anchor+position) and math.dist(position, anchor) <= .020, f"{kind}-watch-position-drift")


def movement(directory, read, doc, rows, hazards, maximum, observed, offset):
    """Replay the stage's native idle -> delivery -> next native observation chain.

    Legacy stages without companions use the earliest possible validation time.
    An interrupted last delivery may lack a subsequent native tick observation.
    """
    root = Path(directory)
    names = {p.name for p in root.glob("delivery-*.json")}
    companions = {p.name for p in root.glob("handoff-*.json")}
    check(not companions or companions == {f"handoff-{i+1}.json" for i in range(len(names))},
          "incomplete-motion-handoffs")
    if not names and not any((root/k).exists() for k in ("start.json", "result.json", "settled.json")):
        return None
    check(len(names) <= 5 and names == {f"delivery-{i+1}.json" for i in range(len(names))},
          "missing-or-extra-delivery")
    check(type(doc.get("defenseEnabled")) is bool and (not names or doc["defenseEnabled"]),
          "unconfirmed-motion-mode")
    start = json.loads(read("start.json", 2**20), object_pairs_hook=live._strict_object)
    _json(start)
    positioned = "positionInterlock" in start
    position_info, poses = {}, []
    if positioned:
        check(start["positionInterlock"] is True and (not names or companions), "invalid-position-mode")
        if names:
            raw_poses = read("poses.jsonl", 2**20)
            poses = [json.loads(s, object_pairs_hook=live._strict_object) for s in raw_poses.splitlines()]
            _json(poses)
            first_pose = 1 if start["goal"] is None else 2
            check(len(poses) >= first_pose+len(names), "missing-dispatch-pose")
            position_info = dict(positionInterlock=True, posesSha256=digest(raw_poses))
    result = None
    if (root/"result.json").exists():
        result = json.loads(read("result.json", 2**20), object_pairs_hook=live._strict_object)
        _json(result)
        check(doc["defenseEnabled"] and result["status"] == ("facing" if start["goal"] is None else "arrived")
              and result["allPulsesReleased"] is True and integer(result["pulses"], 0, 5)
              and isinstance(result["actions"], list) and all(isinstance(a, dict) for a in result["actions"])
              and result["pulses"] == len(names) == len(result["actions"]), "inconsistent-stage-result")
    else:
        check(not (root/"settled.json").exists() and (doc["stopped"] or not doc["defenseEnabled"]),
              "missing-stage-result")
    watches = [field for field in WATCH_FIELDS if field+"Seconds" in start]
    check(len(watches) <= 1, "conflicting-motion-watches")
    if watches:
        field, = watches
        turn = field == "postTurnWatch"
        seconds = start[field+"Seconds"]
        check(integer(seconds, 1, window.MAX_MONITOR) and (start["goal"] is None) == turn
              and positioned and doc["defenseEnabled"] and ("motionFinish" in doc or doc["stopped"]),
              "invalid-turn-watch-request" if turn else "invalid-arrival-watch-request")
        if turn:
            plan, heading = start.get("approach"), start.get("heading")
            check(isinstance(plan, dict) and plan.get("action") == "face"
                  and type(heading) in (float, int) and -180 <= heading <= 180
                  and _json(plan.get("heading")) == _json(heading) and start.get("laneTurnDamping") is False,
                  "invalid-turn-watch-request")
        if "motionFinish" in doc:
            settled = json.loads(read("settled.json", 2**20), object_pairs_hook=live._strict_object)
            if turn:
                _turn_anchor(start, result, poses, settled)
            else:
                check(result and result["status"] == "arrived" and settled["status"] == "pass"
                      and integer(result["movementPulses"], 1, 5)
                      and result["movementPulses"] == sum(a["keys"] == ["w"] for a in result["actions"]),
                      "unsettled-arrival-watch")
            _watch_positions(doc, rows, observed, poses, settled, offset, field)
        position_info[field+"Seconds"] = seconds
    logs = [log["receipt"] for log in doc["inputs"]]
    first = logs[0]
    tick = first["reviewedInputTick"]
    owner = first["owner"]
    stop = PureWindowsPath(first["stopFile"]).with_name("motion.stop")
    end = min(ticks(rows[-1]["acquisition"]["hostReadCompletedUtc"]),
              first["reviewTicks"]+window.MAX_REVIEW*T)
    hazard_at = next((ticks(row["acquisition"]["hostReadCompletedUtc"]) for row in rows
                      if hazards and row["sequence"] == hazards[0]["sequence"]), None)
    deliveries = []
    previous_handoff = None
    # The startup and stage-start checks precede a distinct idle check per pulse.
    check(len(logs) >= len(names)+2 or not names, "missing-motion-idle")
    for i, native_row in enumerate(logs):
        check(native_row["reviewedInputTick"] == tick, "unexplained-input-tick")
        if not 2 <= i < len(names)+2:
            continue
        index = i-1
        prior = ticks(native_row["sampledAtUtc"])
        check(native_row["operation"] == "idle-check" and native_row["status"] == "ready"
              and (hazard_at is None or prior <= hazard_at+SLACK), "motion-after-alert")
        raw = read(f"delivery-{index}.json", 2**20)
        r = json.loads(raw, object_pairs_hook=live._strict_object)
        _json(r)
        g = r["interlock"]
        withheld = r.get("reason") == "interlock-idle-changed-before-admission"
        position_veto = r.get("reason") == "interlock-position-changed-before-admission"
        check(positioned or not (position_veto or "positionCheck" in g), "unexpected-position-check")
        halted = g["status"] == "halted"
        if halted:
            check(index == len(names) and result is None and doc["stopped"]
                  and (root/"motion.stop").is_file()
                  and all(q["operation"] == "defend-4" for q in logs[i+1:]), "motion-after-stop")
        if r["status"] == "blocked":
            done = ticks(g["checkedAtUtc"])
            at = ticks(g["idleChange"]["sampledAtUtc"]) if withheld else done
            if position_veto:
                check(isinstance(g.get("idle"), dict) and "sampledAtUtc" in g["idle"], "missing-veto-idle")
                at = ticks(g["idle"]["sampledAtUtc"])
        else:
            at = ticks(g["sampledAtUtc"])
            done = ticks(r["inputCallTiming"]["completedAtUtc"])
            if r["xyzSettleApplied"]:
                done += 350*T//1000
        after = logs[i+1] if i+1 < len(logs) else None
        if halted and not (withheld or position_veto):
            # A blocked or interrupted executor must already have observed the
            # STOP. A completed hold can instead encounter it during settling.
            latest = done if not r.get("boundedActionCompleted") else (
                ticks(after["sampledAtUtc"]) if after else end)
            check(hazard_at is not None and hazard_at <= latest, "missing-timely-motion-hazard")
            done = max(done, hazard_at)
        check(prior < at <= done <= end and (after is None or done < ticks(after["sampledAtUtc"]))
              and (after is not None or doc["stopped"]), "invalid-motion-order")
        key, = r["keys"]
        check(key != "w" or start["goal"] is not None, "unexpected-translation")
        now, companion_sha, detail = date(done+9), None, {}
        if companions:
            now, record, companion_sha = handoff(read, index, r, done, after, end)
            check(positioned or not POSITION_FIELDS.intersection(record), "unexpected-position-handoff")
            if positioned:
                if "positionCheck" in g:
                    check(isinstance(g["positionCheck"], dict) and "startedAtUtc" in g["positionCheck"],
                          "invalid-position-check")
                    at = min(at, ticks(g["positionCheck"]["startedAtUtc"]))
                    check(prior < at, "invalid-position-order")
                pose = poses[first_pose+index-1]
                check(previous_handoff is None or previous_handoff < offset+round(number(pose["acquired"])*T)+SLACK,
                      "reused-dispatch-pose")
                detail = _dispatch_position(record, pose, rows, observed, doc, prior, at, offset)
                detail["positionVeto"] = position_veto
                previous_handoff = ticks(record["recheckedAtUtc"])
        pins = dict(target=doc["target"], unit_key=int(doc["playerId"][1:], 16), max_health=maximum,
                    owner=(owner["processId"], owner["processStartUtcTicks"]), stop_file=stop,
                    input_tick=tick, key=key, hold_ms=r["holdMilliseconds"], now=now)
        try:
            if withheld:
                tick = validate_withheld(r, **pins)
            else:
                if positioned:
                    pins["expected_position"] = tuple(detail["expectedPosition"][k] for k in "xyz")
                if position_veto:
                    tick = validate_position_veto(r, **pins)
                else:
                    tick = validate_release(r, hazard=bool(hazards), **pins)
        except ValueError as exc:
            raise ReplayError(f"invalid-motion-interlock-{index}") from exc
        check(not companions or record["recheckedInputTick"] == tick, "motion-recheck-disagreement")
        if result is not None:
            action = dict(result["actions"][index-1])
            action.pop("seedFeedback", None)
            check(_json(action) == _json(r), "stage-action-mismatch")
        deliveries.append(dict(index=index, key=key, holdMs=r["holdMilliseconds"], status=r["status"],
                               sha256=digest(raw), handoffSha256=companion_sha, halted=halted, idleVeto=withheld,
                               released=r["windowsInputInserted"], followingNativeTickObserved=after is not None,
                               **detail))
    return dict(deliveries=deliveries, stageResultRecorded=result is not None,
                terminalInterlock=any(x["halted"] for x in deliveries),
                handoffsRecorded=bool(companions), **position_info,
                timingScope=("Recorded validation time, exit code and OS tick recheck. No independent proof."
                             if companions else "Earliest possible validation time only. No exit code or OS tick recheck recorded."))


def strike_time(entry, rows, latest, offset):
    """Invert the two elapsed clocks and rounded UTC ticks logged at preflight.

    The action logger takes a slightly later sample. Reconstruct the evaluation
    boundary, then require exact policy agreement including the original ticks.
    """
    age, clock = number(entry["attackAgeSeconds"]), number(entry["attackClock"])
    initial = [r for r in rows if r["sampledAt"] == entry["attackSampledAt"]]
    check(len(initial) == 1 and initial[0]["sequence"] <= latest["sequence"]
          and integer(entry["attackTicksCandidate"]), "inconsistent-trigger")
    when = min(r["sampledAt"]+(age-(r["frameTime"]-clock)) for r in (initial[0], latest))
    utc = entry["attackTicksCandidate"]+math.ceil(age*T)
    check(0 <= entry["now"]-when <= .01 and utc % 10 == 0
          and abs(utc-round(when*T)-offset) <= SLACK, "inconsistent-attack-time")
    return when, date(utc)


def decisions(doc, rows, observations, policy, combat, offset):
    """One action per consumed packet, plus an action for each defense receipt."""
    activity, hit = [], None
    index, used = -1, 0
    previous = 0
    release = doc.get("releasedAtMonotonic")
    pending_ready = False
    for entry in doc["actions"]:
        spent = False
        seq, now = entry["sequence"], number(entry["now"])
        check(integer(seq) and previous <= now and seq >= rows[0]["sequence"], "invalid-decision-clock")
        previous = now
        if index < 0 or seq != rows[index]["sequence"]:
            pending = entry["reason"] == "awaiting-ready-receipt"
            if pending and not pending_ready:
                check(index > 0 and policy.directed_attack and _ready(observations[index][1], True),
                      "unexplained-pending-frame")
                pending_ready = True
            index += 1
            row = rows[index]
            report, frame = observations[index]
            check(seq == row["sequence"] and 0 <= now-row["sampledAt"] <= source.MAX_SECONDS,
                  "missing-or-stale-action")
            candidate = doc["hit"] if doc["hit"] and doc["hit"]["sequence"] == seq else None
            expected = policy.update(report, frame, started_at=row["startedAt"], sampled_at=row["sampledAt"],
                                     now=now, hit=candidate, preflight_pending=pending,
                                     awaiting_release=not pending and policy.action == "release-motion")
            if candidate is not None:
                check(candidate["candidate"] is True and release is not None
                      and 0 < now-release <= WINDOW, "hit-outside-release")
                hit = candidate
        else:
            check(index > 0 and used < len(combat), "extra-action")
            receipt = combat[used]
            used += 1
            logged = offset+round(now*T)
            at = ticks(receipt["sampledAtUtc"])
            check(at <= logged+SLACK and 0 <= now-row["sampledAt"] <= source.MAX_SECONDS,
                  "inconsistent-defense-clock")
            if receipt["inputSent"]:
                check(policy.action == "strike" and row["sampledAt"] < number(release) <= now
                      and now-release <= .01 and integer(receipt["releasedInputTick"], 0, 2**32-1)
                      and integer(receipt["attackTicks"])
                      and ticks(receipt["releasedAtUtc"]) <= offset+round(release*T)+SLACK,
                      "inconsistent-release")
                expected = policy.receipt(receipt, now=release,
                                          utc_now=date(max(at, offset+round(release*T))))
            else:
                check(policy.action in ("release-motion", "preflight")
                      and (pending_ready or policy.directed_attack and _ready(frame, True)),
                      "unexplained-preflight")
                pending_ready = False
                when, utc = (strike_time(entry, rows, row, offset) if entry["action"] == "strike"
                             else (now, date(max(logged, at))))
                expected = policy.released(receipt, now=when, utc_now=utc)
                spent = (expected["reason"].startswith("spent-ready-") and doc["stopped"]
                         and entry is doc["actions"][-1] and used == len(combat))
        check((expected["action"] != "halt" or spent)
              and _json(dict(expected, sequence=seq, now=now)) == _json(entry),
              "decision-mismatch")
        activity.append(dict(sequence=seq, action=entry["action"], reason=entry["reason"],
                             sinceSampleMs=1000*(now-row["sampledAt"]),
                             attackAgeMs=entry["attackAgeSeconds"]*1000 if "attackAgeSeconds" in entry else None,
                             sinceStartMs=1000*(now-rows[0]["startedAt"])))
    check(index >= 1 and used == len(combat) and policy.action != "strike" and not pending_ready
          and (release is not None) == any(r["inputSent"] for r in combat)
          and _json(hit) == _json(doc["hit"]), "incomplete-actions")
    return activity, index+1


def _uncredited_damage(doc, rows, observed, consumed, combat):
    """First new matching group through the release barrier, after full policy replay.

    Host acquisition timing says when we read a frame, never when damage
    occurred. Use a separate watch so this cannot move the policy marker.
    """
    release = doc.get("releasedAtMonotonic")
    if release is None:
        return None
    strike, = (entry for entry in doc["actions"] if entry["action"] == "strike")
    down, up = (ticks(combat[-1][key]) for key in ("insertedAtUtc", "releasedAtUtc"))
    watch = CombatWatch(doc["target"], rows[0]["sessionId"], doc["playerId"])
    marker = None
    for i, row in enumerate(rows):
        watch.observe(row["wire"].encode(), target=doc["target"])
        if row["sequence"] == strike["sequence"]:
            marker = watch.mark()
            baseline = row["sampledAt"]
            continue
        if marker is None:
            continue
        if row["sampledAt"]-baseline > WINDOW:
            break
        barrier = row["startedAt"] > release
        hit = watch.hits(marker, ability_id=strike["abilityId"], allow_sparse=True)
        start, end = (ticks(row["acquisition"][key])
                      for key in ("hostReadStartedUtc", "hostReadCompletedUtc"))
        if hit["candidate"] and end >= down:
            group = observed[i][1]["combatLatch"]["lastOutgoing"]
            if group["firstSequence"] > observed[i-1][1]["combatLatch"]["outgoingSequence"]:
                phase = ("during-press" if down <= start <= end <= up else
                         "after-key-up" if start > up else "overlaps-press")
                return dict(sequence=row["sequence"], frameSha256=hit["frameSha256"],
                            hostReadPhase=phase, releaseBarrierFrame=barrier,
                            consumedByPolicy=i < consumed, abilityId=strike["abilityId"],
                            firstClock=hit["firstClock"], lastClock=hit["lastClock"],
                            observedRecipients=hit["recipientCount"], credited=False,
                            keyCausalityVerified=False)
        if barrier:
            break
    return None


def _stationary_watch(marker, seconds, logs, base, requested, kind):
    """Only a verified stage may add idle checks, inside its original review."""
    check(type(marker) is dict and set(marker) == {"seconds", "startedTicks", "endedTicks", "nativeChecks",
                                                   "startSequence", "startedAt"}
          and integer(marker["seconds"], 0, window.MAX_MONITOR)
          and integer(marker["nativeChecks"], 0, 64) and len(logs) >= base,
          f"invalid-{kind}-watch")
    begin, end = marker["startedTicks"], marker["endedTicks"]
    allowed, count = marker["seconds"], marker["nativeChecks"]
    check(integer(begin) and integer(end) and ticks(logs[base-1]["sampledAtUtc"]) < begin <= end <= requested+SLACK
          and allowed == window.arrival_budget(seconds, logs[0]["reviewTicks"], begin),
          f"invalid-{kind}-watch-budget")
    if not allowed:
        check(begin == end and not count and len(logs) == base, f"invalid-skipped-{kind}-watch")
        return
    check(1 <= count <= math.ceil(allowed/window.IDLE_INTERVAL) and len(logs) == base+count+1
          and allowed*T-SLACK <= end-begin <= (allowed+2*source.MAX_SECONDS)*T
          and end < ticks(logs[-1]["sampledAtUtc"]), f"invalid-{kind}-watch-duration")
    samples = [ticks(r["sampledAtUtc"]) for r in logs[base:-1]]
    check(all(begin+round(i*window.IDLE_INTERVAL*T) <= t <= end for i, t in enumerate(samples))
          and all(b-a <= (window.IDLE_INTERVAL+3*source.MAX_SECONDS)*T
                  for a, b in zip([begin, *samples], [*samples, end])), f"invalid-{kind}-watch-cadence")


def _motion_finish(doc, rows, motion, consumed, offset):
    """A clean completion requires the first read begun after final idle verification."""
    finish = doc["motionFinish"]
    fields = {"requestedAt", "sequence"}
    watch = next((field for field in WATCH_FIELDS if motion and field+"Seconds" in motion), None)
    if watch:
        fields.add(watch)
    check(isinstance(finish, dict) and set(finish) == fields
          and integer(finish["sequence"]), "invalid-motion-finish")
    requested = number(finish["requestedAt"])
    logs = [entry["receipt"] for entry in doc["inputs"]]
    check(motion and motion["stageResultRecorded"] and not motion["terminalInterlock"]
          and all(r["released"] and r["followingNativeTickObserved"] for r in motion["deliveries"])
          and doc["defenseEnabled"] is True and not doc["stopped"] and not doc["hazardous"]
          and all(r["operation"] == "idle-check" and r["status"] == "ready" for r in logs),
          "unsafe-motion-finish")
    base = len(motion["deliveries"])+3
    if watch:
        _stationary_watch(finish[watch], motion[watch+"Seconds"], logs, base,
                          offset+round(requested*T), WATCH_FIELDS[watch])
    else:
        check(len(logs) == base, "unsafe-motion-finish")
    last = doc["actions"][-1]
    deadline = logs[0]["reviewTicks"]+window.MAX_REVIEW*T
    # Packet start times are already strictly increasing. A read in progress
    # at the request must be consumed but cannot serve as the final read.
    check(consumed == len(rows) and last["action"] == "watch"
          and last["sequence"] == finish["sequence"] == rows[-1]["sequence"]
          and rows[-2]["startedAt"] <= requested < rows[-1]["startedAt"]
          and ticks(logs[-1]["sampledAtUtc"]) < offset+round(requested*T)
          and offset+round(last["now"]*T) <= deadline
          and ticks(rows[-1]["acquisition"]["hostReadCompletedUtc"]) <= deadline,
          "invalid-motion-finish-order")
    return finish


def replay(directory, *, expected_coverage_sha256=None):
    def read(name, bound):
        with (Path(directory)/name).open("rb") as f:
            data = f.read(bound+1)
        check(0 < len(data) <= bound, "missing-or-oversized-evidence")
        return data

    raw = read("receipts.json", 2**20)
    packets_raw = read("observations.jsonl", 8*2**20)
    doc = json.loads(raw, object_pairs_hook=live._strict_object)
    lines = packets_raw.splitlines()
    check(2 <= len(lines) <= 256 and 1 <= len(doc["inputs"]) <= 256
          and 2 <= len(doc["actions"]) <= 512 and doc["automaticResume"] is False
          and type(doc["stopped"]) is bool and doc["failure"] is None
          and ("localIdentity1182" not in doc or type(doc["localIdentity1182"]) is bool)
          and ("defenseEnabled" in doc) == ("releasedAtMonotonic" in doc)
          and ("defenseEnabled" not in doc or type(doc["defenseEnabled"]) is bool), "incomplete-window")
    rows = [json.loads(s, object_pairs_hook=live._strict_object) for s in lines]
    _json([doc, rows])  # reject non-finite numbers even in unused metadata
    target, player = doc["target"], doc["playerId"]
    session = rows[0]["sessionId"]
    check(_unit(player) == player and live.NONCE.fullmatch(session), "invalid-binding")
    observed, hazards, npc, offset = packets(rows, target, player, session,
                                            expected_coverage_sha256=expected_coverage_sha256)
    coverage = rows[0]["acquisition"]["scope"].get("coverageSha256")
    check(doc["hazardous"] is bool(hazards), "hazard-mismatch")
    reports = [r for r, _ in observed]
    maximum = reports[0]["healthMax"]
    policy = WaypointDefense(target, session, player, maximum, allow_sparse=True)
    calls, combat = native(doc, rows, maximum)
    motion = movement(directory, read, doc, rows, hazards, maximum, observed, offset)
    actions, consumed = decisions(doc, rows, observed, policy, combat, offset)
    completion = {}
    if "motionFinish" in doc:
        completion["motionFinish"] = _motion_finish(doc, rows, motion, consumed, offset)
    hits = set(doc["hit"]["recipients"]) if doc["hit"] else set()
    alert = any(call["status"] == "guard-alert" for call in calls)
    pairs = list(zip(rows, rows[1:]))
    return dict(schema="rr2.physical-defense-replay/1", status="consistent", **LIMITS,
                receiptsSha256=digest(raw), observationsSha256=digest(packets_raw),
                coverageSha256=coverage, coveragePinMatched=expected_coverage_sha256 is not None,
                sourceIdentitySha256=reports[0]["sourceIdentitySha256"], epoch=reports[0]["epoch"],
                host=target["hostName"], samples=len(rows), unconsumedTail=len(rows)-consumed,
                localIdentity1182=doc.get("localIdentity1182"),
                durationSeconds=rows[-1]["sampledAt"]-rows[0]["startedAt"],
                acquisitionMs=stats(x["acquisition"]["elapsedMilliseconds"]/1000 for x in rows),
                hostCadenceMs=stats(b["sampledAt"]-a["sampledAt"] for a, b in pairs),
                sourceCadenceMs=stats(b["frameTime"]-a["frameTime"] for a, b in pairs),
                startupMs=calls[0]["roundTripMs"], nativeRoundTripMs=stats(
                    log["elapsedSeconds"] for log in doc["inputs"][1:]),
                native=calls, actions=actions, hazards=hazards, ownerStopped=doc["stopped"],
                movement=motion, nativeGuardAlert=alert, **completion,
                anyRecordedHazard=alert or bool(hazards) or bool(combat) or bool(motion and motion["terminalInterlock"]),
                minimumNativeHealth=min(call["health"] for call in calls),
                incoming=sum(r["incomingCount"] for r in reports), minimumHealth=min(r["health"] for r in reports),
                maximumHealth=maximum, unknownCombat=sum(r["combat"] is None for r in reports),
                unknownDead=sum(r["dead"] is None for r in reports),
                distinctLowerLevelNpcAttackers=len(npc), defenseEnabled=doc.get("defenseEnabled"),
                preflights=sum(not r["inputSent"] for r in combat), strikeReleased=any(r["inputSent"] for r in combat),
                uncreditedPreBarrierDamage=_uncredited_damage(doc, rows, observed, consumed, combat),
                hitCandidate=bool(hits), distinctHostileHitCandidates=len(hits),
                distinctAttackingNpcHitCandidates=sum(npc[k] <= doc["hit"]["firstClock"] for k in hits & npc.keys()),
                scope="Internal consistency only. Early damage timing describes the host read only. "
                      "Missing booleans remain unknown. No visual, displacement, "
                      "input continuity or absolute freshness proof. Hostile recipients are only counted "
                      "as NPC candidates when independently seen as lower-level NPC attackers.")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--coverage-sha256", help="Require this exact recorded survival scope digest")
    args = parser.parse_args(argv)
    try:
        print(json.dumps(replay(args.directory, expected_coverage_sha256=args.coverage_sha256),
                         allow_nan=False, indent=2))
        return 0
    except (OSError, ValueError, TypeError, AttributeError, IndexError, KeyError, ArithmeticError, RecursionError) as exc:
        reason = str(exc) if isinstance(exc, ReplayError) else "invalid-record"
        print(json.dumps(dict(status="inconsistent-or-incomplete", reason=reason, **LIMITS)))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
