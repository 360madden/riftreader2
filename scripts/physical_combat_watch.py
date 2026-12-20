"""Consume nonce-bound RR2SURV1 combat latches without selecting or acting.

Use CombatWatch(target, session_id, player_id).poll(consumer) for an existing
read-only source, or observe(wire, target=target) for caller-bound retained
bytes. The first frame establishes history, never a new attack or clearance.
Call mark() just after an independently verified key release and hits(mark)
after a later observation. Host and game clocks are distinct. Even an exact
fresh match cannot establish that a key caused a cast or identify every enemy.
"""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
import math
import re
import time

from scripts import survival_live as live

SWEEP_ID = "A35B3F73E433F3E42"  # Historical candidate, always require the name too.
SWEEP_NAME = "Sweeping Strike"
KINDS = {"damage", "miss", "immune", "resist", "dodge", "parry", "block", "absorb"}
CLOCKS = {"deathSequence": "lastDeathClock", "deadSequence": "lastDeadClock",
          "engagementSequence": "lastEngagementClock"}
INCOMING = ("attackSequence", "uncertainSequence", *CLOCKS)
OUTGOING = ("outgoingSequence", "outgoingUnavailableSequence")
UNCERTAINTY = ("failureSequence", "sparseSequence")
FLAGS = dict(STOP=True, inputSent=False, executionEligible=False, gameResponseVerified=False,
             navigationQualified=False, coverageConfirmed=False)
WINDOW = 2.


def _check(ok, reason):
    if not ok:
        raise ValueError("combat-watch-"+reason)


def _number(v, lo, hi):
    return type(v) in (int, float) and lo <= v <= hi and math.isfinite(v)


def _unit(v):
    _check(isinstance(v, str) and live.UNIT.fullmatch(v) and int(v[1:], 16), "invalid-unit")
    return "u"+v[1:].upper()


def _identity(target):
    pid, ticks, sha = (target[k] for k in ("processId", "processStartUtcTicks", "executableSha256"))
    if isinstance(ticks, str):
        _check(re.fullmatch("[1-9][0-9]{0,18}", ticks), "invalid-epoch")
        ticks = int(ticks)
    _check(type(pid) is int and 0 < pid < 2**32 and type(ticks) is int and 0 < ticks < 2**63
           and isinstance(sha, str) and re.fullmatch("[0-9a-fA-F]{64}", sha), "invalid-target")
    return pid, ticks, sha.upper()


def _ability(key, name):
    return (isinstance(key, str) and re.fullmatch("A[0-9A-Fa-f]{1,16}", key)
            and isinstance(name, str) and 0 < len(name.encode()) <= 128 and name.isprintable())


def _outgoing(latch, player, now):
    hit = latch.get("lastOutgoing")
    n = latch["outgoingSequence"]
    if not n:
        _check(hit is None, "unexpected-outgoing")
        return
    _check(isinstance(hit, dict) and type(hit["sequence"]) is int and hit["sequence"] == n
           and type(hit["firstSequence"]) is int and 1 <= hit["firstSequence"] <= n
           and _number(hit["clock"], latch["boundAt"], now)
           and _number(hit["firstClock"], latch["boundAt"], hit["clock"])
           and hit["clock"]-hit["firstClock"] <= .25
           and (hit["firstSequence"] != n or hit["firstClock"] == hit["clock"])
           and _unit(hit["caster"]) == player and hit["relation"] == "hostile"
           and _number(hit["damage"], 0, math.inf) and hit["damage"] > 0, "invalid-outgoing")
    if "abilityId" in hit or "abilityName" in hit:
        _check(_ability(hit["abilityId"], hit["abilityName"]), "invalid-ability")
    else:
        _check(latch["outgoingUnavailableSequence"] > 0, "unaccounted-ability")
    targets = hit["targets"]
    count, overflow = hit["distinctTargets"], hit["targetOverflow"]
    _check(isinstance(targets, dict) and type(count) is int and 1 <= count == len(targets) <= 8
           and type(overflow) is bool and (not overflow or count == 8)
           and count+int(overflow) <= n-hit["firstSequence"]+1
           and all(_unit(t) == t and t != player and seen is True for t, seen in targets.items())
           and _unit(hit["target"]) != player and (overflow or hit["target"] in targets),
           "invalid-recipients")


def _validate(frame, player):
    now, latch = frame["frameTime"], frame.get("combatLatch")
    _check(type(frame["schemaVersion"]) is int and frame["status"] == "observed" and isinstance(latch, dict)
           and type(latch["schemaVersion"]) is int and latch["schemaVersion"] == 1
           and _unit(latch["playerId"]) == player and _number(latch["boundAt"], 0, now)
           and type(latch["eventHooksAttached"]) is bool and latch["coverageConfirmed"] is False,
           "invalid-latch")
    unit = frame["player"]
    _check("id" not in unit or _unit(unit["id"]) == player, "wrong-player")
    counters = (*INCOMING, *OUTGOING) if any(k in latch for k in OUTGOING) else INCOMING
    if any(k in latch for k in UNCERTAINTY):
        counters = (*counters, *UNCERTAINTY)
    for k in counters:
        _check(type(latch[k]) is int and 0 <= latch[k] < 2**53, "invalid-counter")
    if "failureSequence" in counters:
        _check(latch["failureSequence"] + latch["sparseSequence"] == latch["uncertainSequence"],
               "invalid-uncertainty-count")
    for k, stamp in CLOCKS.items():
        _check(_number(latch.get(stamp), latch["boundAt"], now)
               if latch[k] else stamp not in latch, "invalid-event-clock")
    # decode_frame checks the exact-unit event scope and five-second clock.
    # This listener counts all deaths. Only its target identifies our player,
    # and its sequence need not equal the separate player-only latch count.
    death = frame.get("lastDeath")
    if death is not None and death["target"].casefold() == player.casefold():
        _check(latch["deathSequence"] > 0, "unlatched-player-death")
    for flag, field, counter in (("playerCombat", "combat", "engagementSequence"),
                                 ("playerDead", "dead", "deadSequence")):
        observed = latch.get(flag+"Observed", False)
        _check(type(observed) is bool, "invalid-observed-flag")
        if observed:
            _check(type(latch[flag]) is bool and latch[flag] is unit.get(field)
                   and (not latch[flag] or latch[counter]), "inconsistent-player-state")
        else:
            _check(flag not in latch, "unobserved-boolean")
    hp, maximum = unit.get("health"), unit.get("healthMax")
    _check((hp is None or type(hp) is int and hp >= 0)
           and (maximum is None or type(maximum) is int and maximum > 0)
           and (hp is None or maximum is None or hp <= maximum), "invalid-health")
    attack = latch.get("lastAttack")
    history = [latch[k] for k in ("latestAttacker", "previousAttacker") if k in latch]
    if latch["attackSequence"]:
        _check(isinstance(attack, dict) and attack["kind"] in KINDS
               and _number(attack["clock"], latch["boundAt"], now), "invalid-incoming")
        if "caster" in attack and _unit(attack["caster"]) != player:
            _check(history and _unit(history[0]["caster"]) == _unit(attack["caster"])
                   and history[0]["clock"] == attack["clock"], "incoming-caster-mismatch")
        _check(not history or "latestAttacker" in latch, "missing-latest-attacker")
        upper, seen = attack["clock"], {player}
        for attacker in history:
            caster = _unit(attacker["caster"])
            _check(caster not in seen and _number(attacker["clock"], latch["boundAt"], upper),
                   "invalid-attacker-history")
            upper = attacker["clock"]
            seen.add(caster)
        _check(len(history) <= latch["attackSequence"], "invalid-attacker-count")
    else:
        _check(attack is None and not history, "unexpected-incoming")
    if "precedingDamage" in latch:
        earlier = latch["precedingDamage"]
        _check(isinstance(earlier, dict) and latch["attackSequence"] >= 2
               and type(earlier["sequence"]) is int and earlier["sequence"] == latch["attackSequence"]-1
               and earlier["kind"] == "damage" and attack["kind"] in ("dodge", "miss", "block")
               and "damage" not in attack and _number(earlier["damage"], 0, math.inf) and earlier["damage"] > 0
               and _number(earlier["clock"], latch["boundAt"], attack["clock"])
               and _unit(earlier["caster"]) != player and earlier["caster"] == attack["caster"]
               and earlier["casterStatus"] == attack["casterStatus"] == "observed"
               and all((k in earlier) == (k in attack) and earlier.get(k) == attack.get(k)
                       and type(earlier.get(k)) is type(attack.get(k))
                       for k in ("casterRelation", "casterLevel", "casterPlayer", "casterType")),
               "invalid-preceding-damage")
    if "outgoingSequence" in latch:
        _outgoing(latch, player, now)
    else:
        _check("lastOutgoing" not in latch, "missing-outgoing-counter")
    return {k: latch[k] for k in counters}


def recent_baseline_attack(report):
    """Veto travel for recent player-directed history in a verified first report.

    This uses only the two Lua clocks. It never makes a baseline callback a
    new attack, even if a later observation confirms ongoing combat.
    """
    attack = report["lastAttack"]
    return (report["baseline"] and attack is not None
            and 0 <= report["frameTime"]-attack["clock"] <= WINDOW)


def player_detail_matches(frame):
    """Match the current player detail to the already pinned frame identity."""
    unit = frame["player"]
    return (isinstance(unit.get("id"), str) and unit["id"].casefold() == frame["playerId"].casefold()
            and ("player" not in unit or unit["player"] is True)
            and ("relation" not in unit or unit["relation"] == "friendly"))


def sparse_observation(frame, report):
    """For an already verified CombatWatch report, tolerate only absent player flags.

    Unknown flags remain unknown. This never establishes life, combat, ability
    readiness or permission to move. Older combined uncertainty is inseparable.
    """
    counters, unit = report["counters"], frame["player"]
    if not (player_detail_matches(frame) and counters.get("failureSequence") == 0
            and counters.get("sparseSequence") == counters["uncertainSequence"]
            and report["eventHooksAttached"] and report["outgoingAvailable"]
            and not counters["deathSequence"] and not counters["deadSequence"]
            and report["dead"] is not True and report["health"] and report["healthMax"]):
        return False
    for field, flag in (("combat", "playerCombatObserved"), ("dead", "playerDeadObserved")):
        if report[field] is None:
            if (not counters["sparseSequence"] or field in unit
                    or (not report["baseline"] and not report["changes"]["sparseSequence"])
                    or frame["combatLatch"].get(flag) is not False):
                return False
    return True


def _advance(previous, frame, counters):
    a, b = previous["combatLatch"], frame["combatLatch"]
    prev = previous["frameTime"]
    _check(frame["epoch"] == previous["epoch"] and frame["addonVersion"] == previous["addonVersion"]
           and a["boundAt"] == b["boundAt"] and a["eventHooksAttached"] == b["eventHooksAttached"]
           and frame["sequence"] > previous["sequence"] and frame["frameTime"] > prev
           and ("outgoingSequence" in a) == ("outgoingSequence" in b)
           and ("failureSequence" in a) == ("failureSequence" in b), "generation-discontinuity")
    delta = {k: v-a[k] for k, v in counters.items()}
    _check(min(delta.values()) >= 0, "regressed-counter")
    if "precedingDamage" in b:
        _check(frame["sequence"] == previous["sequence"]+1 and delta["attackSequence"] == 2
               and b["precedingDamage"]["clock"] >= prev, "stale-preceding-damage")
        # Both callbacks came from the same caster, so at most one
        # distinct attacker could have changed in the two-entry history.
        latest, older = a.get("latestAttacker"), a.get("previousAttacker")
        if latest and _unit(latest["caster"]) != _unit(b["lastAttack"]["caster"]):
            older = latest
        _check(b.get("previousAttacker") == older, "conflicting-preceding-damage")
    for k, field in CLOCKS.items():
        _check(b[field] >= prev if delta[k] else b.get(field) == a.get(field), "event-clock-changed")
    for k, flag in (("engagementSequence", "playerCombat"), ("deadSequence", "playerDead")):
        if a.get(flag) is not True and b.get(flag) is True:
            _check(delta[k], "missing-transition")
    for k, field in (("attackSequence", "lastAttack"), ("outgoingSequence", "lastOutgoing")):
        if delta.get(k):
            _check(b[field]["clock"] >= prev, "stale-event")
        else:
            _check(a.get(field) == b.get(field), "rewritten-event")
    for k in ("latestAttacker", "previousAttacker"):
        if a.get(k) != b.get(k):
            _check(delta["attackSequence"] and k in b and
                   (b[k]["clock"] >= prev or k == "previousAttacker" and b[k] == a.get("latestAttacker")),
                   "rewritten-attacker")
    if delta.get("outgoingSequence"):
        hit = b["lastOutgoing"]
        if hit["firstSequence"] > a["outgoingSequence"]:
            _check(hit["firstClock"] >= prev, "stale-hit-group")
        else:
            old = a["lastOutgoing"]
            _check(all(hit.get(k) == old.get(k) for k in
                       ("firstClock", "firstSequence", "abilityId", "abilityName"))
                   and old["targets"].keys() <= hit["targets"].keys()
                   and (not old["targetOverflow"] or hit["targetOverflow"]), "rewritten-hit-group")
    return delta


class CombatWatch:
    """One pinned player/session. Discard this watch after any source failure."""

    def __init__(self, target, session_id, player_id):
        _check(isinstance(session_id, str) and live.NONCE.fullmatch(session_id), "invalid-session")
        self._target = _identity(target)
        self._pins = {k: target[k] for k in ("hostName", "hwnd", "executablePath") if k in target}
        # Wire bytes identify the addon binding, not the host/process that supplied them.
        binding = json.dumps([self._target, self._pins], sort_keys=True, allow_nan=False)
        self._source_digest = hashlib.sha256(binding.encode()).hexdigest().upper()
        self._session, self._player = session_id, _unit(player_id)
        self._frame = self._marker = self._source = None
        self._baseline_clock = None
        self._catalog = {}
        self._broken = False

    def observe(self, wire, *, target):
        """Consume one retained frame. The caller owns process/byte provenance."""
        return self._consume(lambda: {"wire": wire, "target": target}, None)

    def poll(self, consumer):
        """Consume one new SurvivalWire or SurvivalLiveConsumer snapshot."""
        return self._consume(consumer.snapshot, consumer)

    def _consume(self, read, consumer):
        _check(not self._broken, "discontinued")
        self._broken = True
        try:
            start = datetime.now(timezone.utc)
            item = read()
            end = datetime.now(timezone.utc)
            target = item["target"]
            _check(self._target == _identity(target)
                   and all(target.get(k) == v for k, v in self._pins.items()), "target-changed")
            _check(not self._frame or consumer is self._source, "source-changed")
            wire = item.get("wire")
            if wire is None and consumer is not None:
                # SurvivalLiveConsumer retains the validated object plus its canonical digest.
                raw = json.dumps(item["snapshot"], separators=(",", ":"), allow_nan=False,
                                 ensure_ascii=False).encode()
                wire = live.MARKER+raw+live.SUFFIX
            decoded = live.decode_frame(wire, self._session, self._player)
            frame = decoded["frame"]
            if consumer is not None:
                check = item["acquisition"]
                digest = item["frameSha256"] if "wire" in item else item["source"]["frameSha256"]
                if "wire" in item:
                    _check(item["wireSha256"] == hashlib.sha256(wire).hexdigest().upper()
                           and item["STOP"] is True and item["inputSent"] is False
                           and item["executionEligible"] is False, "wire-mismatch")
                tick = live.physical_rift._utc_tick_order_key
                _check(tick(start.isoformat()) <= tick(check["hostReadStartedUtc"])
                       < tick(check["hostReadCompletedUtc"]) <= tick(end.isoformat())
                       and (end-start).total_seconds() <= WINDOW
                       and _number(check["elapsedMilliseconds"], 0, WINDOW*1000), "stale-poll")
                _check(digest == decoded["frameSha256"] and item["snapshot"] == frame
                       and item["baseline"] is (self._frame is None)
                       and item["telemetryReady"] is (self._frame is not None)
                       and check["selectedSequence"] == frame["sequence"]
                       and _unit(item["playerId"]) == self._player
                       and all(item[k] == frame[k] for k in ("sessionId", "epoch", "sequence", "frameTime")),
                       "receipt-mismatch")
            result = self._record(frame)
        except (KeyError, AttributeError, TypeError, OverflowError, RecursionError) as exc:
            raise ValueError("combat-watch-invalid-source") from exc
        self._accepted = time.monotonic()
        self._frame, self._source, self._broken = frame, consumer, False
        self._digest = decoded["frameSha256"]
        return dict(result, frameSha256=self._digest, sourceIdentitySha256=self._source_digest, **FLAGS)

    def _record(self, frame):
        counters = _validate(frame, self._player)
        latch = frame["combatLatch"]
        old = self._frame
        delta = _advance(old, frame, counters) if old else dict.fromkeys(counters, 0)
        gap = frame["sequence"]-old["sequence"]-1 if old else 0
        hp, maximum = frame["player"].get("health"), frame["player"].get("healthMax")
        alerts = [label for k, label in (("attackSequence", "incoming"), ("deathSequence", "death"),
                  ("engagementSequence", "engagement"), ("deadSequence", "dead")) if delta[k]]
        if old and hp is not None and old["player"].get("health") is not None and hp < old["player"]["health"]:
            alerts.append("health-loss")
        incoming = delta["attackSequence"]
        history = [latch[k] for k in ("latestAttacker", "previousAttacker") if k in latch]
        attackers = []
        if incoming:
            for attacker in history:
                # Equal-clock callbacks can be fresh. Never attribute a retained older
                # caster to a new hit with missing identity.
                prior = old["combatLatch"]
                unchanged = attacker in (prior.get("latestAttacker"), prior.get("previousAttacker"))
                direct = latch["lastAttack"].get("caster") == attacker["caster"]
                if not unchanged or direct:
                    attackers.append(_unit(attacker["caster"]))
            _check(len(attackers) <= incoming, "inconsistent-attack-delta")
        if old is None:
            self._baseline_clock = frame["frameTime"]
        recent = [_unit(a["caster"]) for a in history
                  if a["clock"] > self._baseline_clock and frame["frameTime"]-a["clock"] <= WINDOW]
        catalog = frame["catalog"]
        if catalog.get("status") in ("observed", "available"):
            for key, name in catalog["entries"].items():
                if self._catalog.setdefault(key.upper(), name) != name:
                    self._catalog[key.upper()] = None
        combat, dead = latch.get("playerCombat"), latch.get("playerDead")
        uncertain = bool(counters["uncertainSequence"] or not latch["eventHooksAttached"]
                         or None in (combat, dead, hp, maximum))
        report = dict(baseline=not old, epoch=frame["epoch"], sequence=frame["sequence"],
                    frameTime=frame["frameTime"], skippedFrames=gap, alert=bool(alerts),
                    newEvents=alerts, incoming=bool(incoming), incomingCount=incoming,
                    attackSequence=latch["attackSequence"], lastAttack=deepcopy(latch.get("lastAttack")),
                    attackers=attackers, distinctAttackers=len(attackers), multipleAttackers=len(attackers)>1,
                    attackerHistory=deepcopy(history), recentAttackers=recent,
                    combat=combat, dead=dead, health=hp,
                    healthMax=maximum, uncertain=uncertain, counters=counters, changes=delta,
                    eventHooksAttached=latch["eventHooksAttached"], outgoingAvailable="outgoingSequence" in latch)
        if "precedingDamage" in latch:
            report["precedingDamage"] = deepcopy(latch["precedingDamage"])
        return report

    def mark(self):
        """Record the last source generation at an externally verified release."""
        now = time.monotonic()
        _check(not self._broken and self._frame and 0 <= now-self._accepted <= WINDOW,
               "no-recent-baseline")
        token = object()
        self._marker = (token, self._frame, now)
        return token

    def hits(self, mark, *, ability_id=SWEEP_ID, ability_name=SWEEP_NAME, allow_sparse=False):
        """Latest positive hostile hit group only. A missing match is inconclusive."""
        _check(not self._broken and self._marker and mark is self._marker[0], "invalid-marker")
        _check(_ability(ability_id, ability_name), "invalid-expected-ability")
        _, base, at = self._marker
        frame = self._frame
        a, b = base["combatLatch"], frame["combatLatch"]
        hit = b.get("lastOutgoing")
        result = dict(candidate=False, recipientCount=None, recipients=[], abilityId=ability_id,
                      abilityName=ability_name, baselineSequence=base["sequence"],
                      frameSha256=self._digest, sourceIdentitySha256=self._source_digest,
                      sequence=frame["sequence"], keyCausalityVerified=False, **FLAGS)
        if not (at <= self._accepted <= time.monotonic() <= at+WINDOW
                and 0 < frame["frameTime"]-base["frameTime"] <= WINDOW):
            return dict(result, reason="no-fresh-post-marker-frame")
        sparse = allow_sparse is True and a.get("failureSequence") == b.get("failureSequence") == 0
        if ("outgoingSequence" not in a or not b["eventHooksAttached"]
                or a["outgoingUnavailableSequence"] != b["outgoingUnavailableSequence"]
                or (not sparse and a["uncertainSequence"] != b["uncertainSequence"])):
            return dict(result, reason="incomplete-event-observation")
        if not hit or hit["firstSequence"] <= a["outgoingSequence"] or hit["firstClock"] <= base["frameTime"]:
            return dict(result, reason="no-new-hit-group")
        if (hit.get("abilityId", "").upper() != ability_id.upper() or hit.get("abilityName") != ability_name
                or self._catalog.get(ability_id.upper(), ability_name) != ability_name):
            return dict(result, reason="ability-unconfirmed")
        if hit["targetOverflow"]:
            return dict(result, reason="recipient-overflow")
        return dict(result, candidate=True, reason="post-marker-hit-candidate",
                    recipientCount=hit["distinctTargets"], recipients=sorted(hit["targets"]),
                    firstClock=hit["firstClock"], lastClock=hit["clock"],
                    catalogMatch=self._catalog.get(ability_id.upper()) == ability_name)
