"""Pure decisions for a single supervised defensive interruption on build 1182.

The caller owns STOP, the actual motion release, fresh observations and native
receipts. A decision sends no input. There is no retreat or route resume path.
Supply host monotonic seconds for started_at, sampled_at and now, and UTC for
native receipt age. A replan is terminal and requires separate review.

allow_sparse=True is a single-attempt policy for the observed level 45 warrior.
Missing flags remain unknown. Healthy idle observations permit passive watching
only. Any action still requires a new hostile NPC hit and both combat sources.
"""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
import json
import math
import ntpath
import re

from scripts.physical_combat_watch import (
    CombatWatch, SWEEP_ID, SWEEP_NAME, _identity, _unit, _ability, _number,
    recent_baseline_attack, sparse_observation,
)
from scripts.player_action_coordinator import PlayerActionCoordinator
from scripts.summarize_native_vitals_burst import BUILD_1182
from scripts.survival_live import MARKER, SUFFIX, physical_rift

MAX_ATTEMPTS = 3
MAX_SECONDS = 8.
MAX_AGE = .60
ATTACK_WINDOW = 1.
MIN_INTERVAL = 1.5
HIT_WINDOW = 2.
RECOVERY_SECONDS = 1.


def _require(ok, reason):
    if not ok:
        raise ValueError(reason)


def _json(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False, ensure_ascii=False)


def _npc_damage(frame, last):
    """Require a lower-level hostile NPC positively identified by the damage event."""
    unit = frame["player"]
    template = last.get("casterType")
    if "casterType" in last:
        if not (isinstance(template, str) and re.fullmatch("U[0-9A-Fa-f]{16}", template)
                and int(template[1:], 16)):
            return False
    elif last.get("casterPlayer") is not False:
        return False
    return (unit.get("calling") == "warrior" and unit.get("level") == 45
            and ("player" not in unit or unit["player"] is True)
            and ("relation" not in unit or unit["relation"] == "friendly")
            and _unit(unit["id"]) == _unit(frame["playerId"]) != _unit(last["caster"])
            and last.get("casterStatus") == "observed" and last.get("casterRelation") == "hostile"
            and ("casterPlayer" not in last or last["casterPlayer"] is False)
            and type(last.get("casterLevel")) is int and 0 < last["casterLevel"] < unit["level"]
            and _number(last.get("damage"), 0, math.inf) and last["damage"] > 0)


def incoming_damage(frame, report):
    """Return (ordinal, event) for a verified CombatWatch observation, without granting readiness."""
    if not report["incoming"]:
        return None
    attack, ordinal = report["lastAttack"], report["attackSequence"]
    if attack["kind"] != "damage":
        # CombatWatch checks both callbacks, their clocks, ordinal and
        # identical observed caster details against the previous publication.
        attack = report.get("precedingDamage")
        if not attack or report["incomingCount"] != 2:
            return None
        ordinal = attack["sequence"]
    if (attack.get("caster") and _unit(attack["caster"]) in report["attackers"]
            and _npc_damage(frame, attack)):
        return ordinal, attack
    return None


def _selection(frame, attack):
    target = frame["target"]
    if frame.get("targetId") is None:
        _require(not target, "unresolved-target")
        return "0"
    ident = _unit(frame["targetId"])
    _require(_unit(target["id"]) == ident == _unit(attack["caster"])
             and target.get("relation") == "hostile" and target.get("level") == attack["casterLevel"]
             and ("player" not in target or target["player"] is False)
             and ("dead" not in target or target["dead"] is False)
             and ("health" not in target or _number(target["health"], 1, math.inf)),
             "unconfirmed-npc-selection")
    return str(int(ident[1:], 16))


def _ready(frame, sparse):
    learned = frame.get("sweepingStrike")
    _require(isinstance(learned, dict) and learned.get("status") == "learned"
             and learned.get("abilityName") == SWEEP_NAME
             and _ability(learned.get("abilityId"), SWEEP_NAME)
             and _number(learned["sampledAt"], 0, float("inf"))
             and learned["sampledAt"] == frame["frameTime"]
             and _number(learned["catalogAt"], 0, learned["sampledAt"])
             and learned["sampledAt"]-learned["catalogAt"] < 2
             and frame["catalog"].get("status") == "observed"
             and frame["catalog"].get("sampledAt") == learned["catalogAt"],
             "unconfirmed-learned-ability")
    key = learned["abilityId"]
    for ident, name in frame["catalog"]["entries"].items():
        _require((ident.upper() == key.upper()) == (name == SWEEP_NAME), "contradictory-catalog")
    if learned.get("readiness") == "blocked":
        return None
    if sparse:
        page = frame["catalog"]
        _require(page["count"] > 0 and page["pages"] == (page["count"]+7)//8
                 and len(page["entries"]) == min(8, page["count"]-8*(page["page"]-1))
                 and (page["pages"] > 1 or key in page["entries"]), "inconsistent-catalog-page")
        _require(key == SWEEP_ID and learned.get("detailMalformed") is False
                 and learned.get("castStatus") == "idle" and frame["cast"] == {"status": "idle"}
                 and _number(learned.get("costPower"), 0, math.inf) and learned["costPower"] > 0
                 and _number(learned.get("power"), learned["costPower"], math.inf)
                 and _number(frame["player"].get("power"), learned["power"], learned["power"])
                 and all(k not in learned or learned[k] is False for k in
                         ("currentCooldownPaused", "unusable", "outOfRange", "passive",
                          "autoattack", "positioned"))
                 and ("currentCooldownRemaining" not in learned
                      or _number(learned["currentCooldownRemaining"], 0, 0))
                 and ("currentCooldownExpired" not in learned or learned["currentCooldownExpired"] is True),
                 "unsafe-sparse-ability")
        if learned.get("readiness") == "unknown":
            return key
    _require(learned.get("readiness") == "candidate"
             and _number(learned["currentCooldownRemaining"], 0, 0)
             and learned["currentCooldownExpired"] is True
             and all(learned[k] is False for k in
                     ("currentCooldownPaused", "unusable", "outOfRange", "passive"))
             and _number(learned["costPower"], 0, float("inf"))
             and _number(frame["player"].get("power"), learned["costPower"], float("inf")),
             "ability-readiness-unknown")
    return key


class WaypointDefense:
    """Use exactly one onset and one outcome per strike, with terminal failures."""

    def __init__(self, target, session_id, player_id, expected_max_health, *, allow_sparse=False):
        _require(type(allow_sparse) is bool, "invalid-sparse-option")
        self._sparse = allow_sparse
        self.identity = _identity(target)
        _require(self.identity[2] == BUILD_1182 and type(expected_max_health) is int
                 and 0 < expected_max_health < 2**31
                 and type(target["hwnd"]) is int and target["hwnd"] > 0
                 and physical_rift.valid_host_name(target["hostName"])
                 and isinstance(target["executablePath"], str) and target["executablePath"],
                 "invalid-defense-target")
        self.target = dict(target)
        self._watch = CombatWatch(target, session_id, player_id)
        self.key = str(int(_unit(player_id)[1:], 16))
        self.maximum = expected_max_health
        self.action, self.attempts = "baseline", 0
        self._now = self._sample = self._frame = self._report = None
        self._start = self._attack = self._strike = self._recovery = None
        self._native_time = self._hit_marker = self._ability = None
        self._pending_at = None
        self._released = False
        self._selection_pin = None
        self._deferred = None
        self._can_defer = allow_sparse

    def _decision(self, action, reason, **details):
        self.action, self.reason = action, reason
        return dict(action=action, reason=reason, attempts=self.attempts,
                    releaseAll=action in ("halt", "release-motion"), inputSent=False,
                    executionEligible=False, automaticResume=False, **details)

    def stop(self):
        return self._decision("halt", "operator-stop")

    def _step(self, now, stop, fn, *args):
        if stop is not False:
            return self.stop()
        if self.action in ("halt", "replan"):
            return self._decision(self.action, self.reason)
        try:
            _require(_number(now, 0, float("inf")) and (self._now is None or now >= self._now),
                     "clock-regressed")
            self._now = now
            if self._start is not None:
                _require(now-self._start <= MAX_SECONDS, "defense-time-limit")
            return fn(*args)
        except (ValueError, TypeError, AttributeError, KeyError, OverflowError, RecursionError) as exc:
            return self._decision("halt", str(exc)[:160])

    def update(self, report, frame, *, sampled_at, now, started_at=None, stop=False,
               native=None, hit=None, utc_now=None, preflight_pending=False, awaiting_release=False):
        """Feed all generations in order, including those read during native calls.

        Use awaiting_release=True while waiting for movement to stop. New damage
        can become the trigger until the native readiness request is actually sent.
        Drain pending ready-check rows with preflight_pending=True before released().
        Check stream.require_current(row) before dispatch. After a press, call
        receipt() and stream.mark_release() with the same verified completion
        time before consuming queued rows. Supply their original read boundaries.
        """
        return self._step(now, stop, self._update, report, frame, sampled_at, started_at,
                          native, hit, utc_now, preflight_pending, awaiting_release)

    def _update(self, report, frame, sampled, started, native, hit, utc, pending, releasing):
        _require(type(releasing) is bool and type(pending) is bool, "invalid-handoff")
        if releasing:
            _require(not pending and self.action == "release-motion" and not self._released
                     and self._pending_at is None and native is None and hit is None,
                     "unexpected-release-frame")
        elif pending:
            _require(self.action in ("release-motion", "preflight") and native is None
                     and hit is None, "unexpected-preflight-frame")
            if self._pending_at is None:
                self._pending_at = self._sample
        else:
            _require(pending is False and self._pending_at is None
                     and self.action not in ("strike", "release-motion"), "missing-receipt")
        _require(_number(sampled, 0, self._now) and self._now-sampled <= MAX_AGE, "expired-frame")
        if started is not None or self.action == "wait-hit" or pending or releasing:
            _require(_number(started, self._sample or 0, sampled)
                     and sampled-started <= MAX_AGE, "invalid-read-window")
        # Recompute from the decoded source, never trust standalone alert/hit flags.
        verified = self._watch.observe(MARKER+_json(frame).encode()+SUFFIX, target=self.target)
        _require(_json(verified) == _json(report), "report-source-mismatch")
        clock = report["frameTime"]
        if self._sample is None:
            self._offset = sampled-clock
        else:
            _require(report["skippedFrames"] == 0 and 0 < sampled-self._sample <= MAX_AGE
                     and 0 < clock-self._report["frameTime"] <= MAX_AGE
                     and abs(sampled-clock-self._offset) <= .35, "frame-gap")
        if self._sparse:
            _require(sparse_observation(frame, report), "unsafe-sparse-observation")
            if self._selection_pin is not None:
                # A new callback or a missing combat flag may cancel the
                # damage trigger. Neither permits a different selection.
                attack, selected = self._selection_pin
                _require(_selection(frame, attack) == selected, "changed-attack-selection")
        else:
            _require(report["dead"] is False and report["health"] and not report["counters"]["deathSequence"]
                     and not report["counters"]["deadSequence"], "dead-or-unavailable")
            _require(not report["uncertain"] and report["outgoingAvailable"], "critical-unavailable")
        _require(report["healthMax"] == self.maximum, "maximum-health-changed")
        self._sample, self._frame, self._report = sampled, deepcopy(frame), verified
        if self.action == "wait-hit":
            _require(native is None and self._now-self._strike <= HIT_WINDOW,
                     "unexpected-native-or-hit-timeout")
            # Mirror SurvivalStream's barrier. Reads in flight at release may
            # still deliver pre-key events. Even the first entirely later read
            # only establishes history for a subsequent, strictly newer group.
            if self._hit_marker is None:
                _require(hit is None, "hit-before-release-barrier")
                if started > self._released_at:
                    self._hit_marker = self._watch.mark()
                return self._decision("wait-hit", "no-new-matching-hit")
            observed = self._watch.hits(self._hit_marker, ability_id=self._ability, allow_sparse=self._sparse)
            if hit is not None:
                _require(_json(observed) == _json(hit), "hit-source-mismatch")
            if hit is None or not observed["candidate"]:
                return self._decision("wait-hit", "no-new-matching-hit")
            self._hit_marker = None
            if self._sparse and report["incoming"]:
                # Preserve the verified group even when hit and damage share a
                # frame. Never turn that damage into a second strike request.
                self._attack = None
                return self._decision("wait", "post-release-hit-candidate-with-incoming")
        else:
            _require(hit is None, "unexpected-hit")
        if self._deferred is not None:
            self._check_deferred(pending)
        if report["combat"] is True or report["changes"]["engagementSequence"]:
            self._can_defer = False
        if report["incoming"]:
            first = self._can_defer
            self._can_defer = False
            sequence, last = report["attackSequence"], report["lastAttack"]
            defer = False
            if self._sparse or "failureSequence" in report["counters"]:
                evidence = incoming_damage(frame, report)
                if evidence and evidence[0] != sequence and (not self._sparse or pending):
                    # Never substitute a pair during an existing ready request.
                    evidence = None
                if evidence:
                    sequence, last = evidence
                directed = evidence is not None and report["combat"] is True
                # A pair cannot wait for combat or extend a prior trigger.
                defer = (first and evidence is not None and report["combat"] is None
                         and report["incomingCount"] == 1 and not pending and not self._released)
            else:
                directed = (last["kind"] == "damage" and last.get("caster")
                            and _unit(last["caster"]) in report["attackers"])
            trigger = (sampled, last["clock"], sequence, clock-last["clock"], deepcopy(last))
            if self._sparse and (defer or directed) and self._selection_pin is None and not self._released:
                self._selection_pin = (trigger[4], _selection(frame, last))
            if defer:
                self._deferred = trigger
            if not directed:
                self._attack = None
            elif not pending:
                self._attack = trigger
        if pending or releasing:
            # Never refresh the original trigger or make a second decision
            # while awaiting independent native evidence for that trigger.
            if not report["combat"]:
                self._attack = None
            return self._decision(self.action, "awaiting-motion-release" if releasing else "awaiting-ready-receipt")
        if self._start is None:
            if (not report["alert"] and not recent_baseline_attack(verified)
                    and not report["combat"] and report["health"] == self.maximum):
                return self._decision("watch", "passive-observation" if self._sparse else "no-new-threat")
            self._start = sampled
            return self._decision("release-motion", "hazard-observed")
        if not report["combat"]:
            self._attack = None
            if (report["combat"] is not False or report["dead"] is not False
                    or report["alert"] or report["health"] != self.maximum):
                self._recovery = None
            elif self._recovery is None:
                self._recovery = (sampled, clock)
            elif min(sampled-self._recovery[0], clock-self._recovery[1]) >= RECOVERY_SECONDS:
                return self._decision("replan", "stable-full-health-out-of-combat")
            return self._decision("wait", "recovery-incomplete")
        self._recovery = None
        if native is not None:
            return self._preflight(native, utc)
        return self._consider(preflight=False)

    def _attack_age(self, attack):
        sampled, clock, _, initial_age, _ = attack
        # Include host waiting time even if the source clock falls behind.
        return max(initial_age + (self._now-sampled),
                   (self._report["frameTime"]-clock) + (self._now-self._sample))

    def _check_deferred(self, pending):
        trigger = self._deferred
        report = self._report
        combat = report["combat"]
        # CombatWatch already rejects any lastAttack rewrite at a fixed
        # sequence. Keep the original age through ready as well.
        if (report["attackSequence"] != trigger[2] or combat is False
                or self._attack is not None and combat is not True
                or self._attack_age(trigger) > ATTACK_WINDOW):
            self._deferred = self._attack = None
            return
        promote = combat is True and self._attack is None
        _require(report["changes"]["engagementSequence"] == int(promote), "ambiguous-engagement")
        if promote:
            _require(not pending and self._frame["combatLatch"]["lastEngagementClock"] >= trigger[1],
                     "unconfirmed-engagement-order")
            self._attack = trigger

    @property
    def directed_attack(self):
        """Presence of a trigger only. Its age, ability and native state still need checking."""
        return self._attack is not None and self._report["combat"] is True

    def released(self, receipt, *, now, stop=False, utc_now=None):
        """Consume a ready defend-4 observation after the external motion release."""
        return self._step(now, stop, self._preflight, receipt, utc_now)

    def _preflight(self, receipt, utc):
        _require(self.action in ("release-motion", "preflight", "wait"), "unexpected-preflight")
        _require(not (self._sparse and self._released), "standby-ready-already-spent")
        self._native(receipt, False, utc)
        self._pending_at = None
        self._selection_pin = None
        self._released = True
        candidate = self._consider(preflight=True)
        if self._sparse and candidate["action"] == "wait":
            # Standby accepts only strike or close after its one ready receipt.
            # No replacement preflight on later combat, cooldown or damage.
            self._attack = None
            return self._decision("halt", "spent-ready-"+candidate["reason"])
        return candidate

    def _consider(self, *, preflight):
        _require(self._released, "motion-release-required")
        if not self._report["combat"] or self._attack is None:
            return self._decision("wait", "no-directed-incoming-damage")
        sampled, clock, sequence, _, trigger = self._attack
        age = self._attack_age(self._attack)
        if age > ATTACK_WINDOW:
            self._attack = None
            return self._decision("wait", "incoming-expired")
        _require(self.attempts < (1 if self._sparse else MAX_ATTEMPTS), "attempt-limit")
        if self._strike is not None and self._now-self._strike < MIN_INTERVAL:
            return self._decision("wait", "strike-interval")
        if self._sparse or "failureSequence" in self._report["counters"]:
            _require(_npc_damage(self._frame, trigger), "changed-npc-attack")
            selected = _selection(self._frame, trigger)
            if preflight:
                _require(selected == self._selected, "native-selection-mismatch")
        ability = _ready(self._frame, self._sparse)
        if not ability:
            return self._decision("wait", "ability-blocked")
        _require(self._ability in (None, ability), "learned-ability-changed")
        if not preflight:
            return self._decision("preflight", "fresh-native-combat-required")
        self._deferred = self._attack = None
        self._strike, self._ability = self._now, ability
        self.attempts += 1
        # Approximate UTC for the independent native age gate. Round toward
        # older, never substitute the later preflight or submission timestamp.
        delta = self._utc - datetime(1, 1, 1, tzinfo=timezone.utc)
        ticks = ((delta.days*86400 + delta.seconds)*1_000_000 + delta.microseconds)*10
        self._attack_ticks = ticks-math.ceil(age*10_000_000)
        return self._decision("strike", "directed-incoming-damage", key="4",
                              holdMilliseconds=40, abilityId=ability, abilityName=SWEEP_NAME,
                              abilityReadiness=self._frame["sweepingStrike"]["readiness"],
                              sparseDefense=self._sparse,
                              attackSampledAt=sampled, attackClock=clock, attackSequence=sequence,
                              attackAgeSeconds=age, attackTicksCandidate=self._attack_ticks)

    def receipt(self, receipt, *, now, stop=False, utc_now=None):
        return self._step(now, stop, self._receipt, receipt, utc_now)

    def _receipt(self, receipt, utc):
        _require(self.action == "strike" and self._now-self._strike <= MAX_AGE, "unexpected-strike-receipt")
        self._native(receipt, True, utc)
        self._released_at = self._now
        return self._decision("wait-hit", "strike-released")

    def _native(self, row, sent, utc):
        target = row["target"]
        _require(_identity(target) == self.identity and target["isForeground"] is True
                 and target["machineName"].casefold() == self.target["hostName"].casefold()
                 and ntpath.normcase(target["executablePath"]) == ntpath.normcase(self.target["executablePath"])
                 and re.fullmatch("0[xX][a-fA-F0-9]+", target["windowHandle"])
                 and int(target["windowHandle"], 16) == self.target["hwnd"]
                 and row["playerKey"] == self.key, "wrong-native-owner")
        selected = row["selectedTargetKeyBefore"]
        _require(isinstance(selected, str) and re.fullmatch("0|[1-9][0-9]{0,19}", selected)
                 and int(selected) < 2**64, "selection-unavailable")
        if sent:
            _require(selected == self._selected, "selection-changed")
            _require(type(row.get("attackTicks")) is int and row["attackTicks"] == self._attack_ticks,
                     "attack-time-mismatch")
        else:
            _require(row.get("attackTicks") is None, "unexpected-attack-time")
            self._selected = selected
        _require(row["status"] == ("completed" if sent else "ready")
                 and row["operation"] == "defend-4" and row["responseVerified"] is False
                 and row["inputSent"] is sent and row["keyDownInserted"] is sent
                 and type(row["holdMilliseconds"]) is int and row["holdMilliseconds"] == 40
                 and row["releaseSucceeded"] is True and row["desktopInputsDown"] == []
                 and PlayerActionCoordinator._confirmed(row), "uncertain-action-or-release")
        _require(row["combat"] is True and type(row["health"]) is int
                 and type(row["maximumHealth"]) is int and row["maximumHealth"] == self.maximum
                 and 0 < row["health"] <= self.maximum, "native-combat-or-health-unavailable")
        if utc is None:
            utc = datetime.now(timezone.utc)
        tick = physical_rift._utc_tick_order_key
        at = tick(row["sampledAtUtc"])
        boundary = self._strike if sent else (
            self._sample if self._pending_at is None else self._pending_at)
        # A nominally fresh receipt might still precede the triggering observation.
        _require(at <= tick(utc.isoformat()) and (utc-at[0]).total_seconds() <= MAX_AGE
                 and (utc-at[0]).total_seconds() <= self._now-boundary
                 and (self._native_time is None or at > self._native_time)
                 and self._now-boundary <= MAX_AGE, "expired-native-sample")
        self._native_time = at
        self._utc = utc
