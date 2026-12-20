"""Synthetic, decision-only tests. No reader, desktop, action or subprocess."""
from datetime import datetime, timedelta, timezone
from itertools import product
import unittest

from scripts import waypoint_defense as policy
from tests.test_physical_combat_watch import A, B, sample
from tests.test_survival_live import NONCE, PLAYER, wire

TARGET = dict(hostName="LEGION", executablePath=r"C:\Game\rift_x64.exe", hwnd=7,
              processId=42, processStartUtcTicks="639332836167806083", executableSha256=policy.BUILD_1182)
UTC = datetime(2026, 12, 20, tzinfo=timezone.utc)
ABILITY = "A1234567890ABCDE0"


class DefenseTests(unittest.TestCase):
    def setUp(self):
        self.p = policy.WaypointDefense(TARGET, NONCE, PLAYER, 100)
        self.sparse = False
        self.ability = ABILITY
        self.w = policy.CombatWatch(TARGET, NONCE, PLAYER)
        self.clock = 9.75
        self.sequence = 0
        self.attacks = []
        self.events = []
        self.marker = None
        self.released_at = self.attack_ticks = None
        self.transition = None

    def native(self, sent=False, **changes):
        target = dict(machineName="LEGION", isForeground=True, windowHandle="0x7",
                      executablePath=TARGET["executablePath"], processId=42,
                      processStartUtcTicks=int(TARGET["processStartUtcTicks"]),
                      executableSha256=policy.BUILD_1182.lower())
        data = dict(status="completed" if sent else "ready", operation="defend-4", target=target,
                    playerKey=str(int(PLAYER[1:],16)), selectedTargetKeyBefore="0", health=100,
                    maximumHealth=100, combat=True, sampledAtUtc=self.utc(.1 if sent else .05).isoformat(),
                    inputSent=sent, keyDownInserted=sent, releaseSucceeded=True, desktopInputsDown=[],
                    holdMilliseconds=40, responseVerified=False, attackTicks=self.attack_ticks if sent else None)
        return dict(data, **changes)

    def utc(self, delay):
        return UTC + timedelta(seconds=self.clock + delay)

    def read(self, *, combat=True, incoming=False, hit=False, hp=100, delay=.25, edit=None,
             forge=None, age=0., change_hit=None, host_lag=0., read_time=.01, pending=False, awaiting=False):
        self.clock += delay
        self.sequence += 1
        if incoming:
            self.attacks.append((A, self.clock-.1))
        if hit:
            self.events.append(self.clock-.03)
        frame = sample(self.sequence, self.clock, attacks=self.attacks)
        frame["player"].update(combat=combat, health=hp, power=40)
        frame["sweepingStrike"] = dict(status="learned", abilityId=ABILITY, abilityName="Sweeping Strike",
            readiness="candidate", sampledAt=self.clock, catalogAt=self.clock,
            currentCooldownRemaining=0, currentCooldownExpired=True, currentCooldownPaused=False,
            outOfRange=False, passive=False, unusable=False, costPower=20)
        latch = frame["combatLatch"]
        if combat and self.transition is None:
            self.transition = self.clock
        if self.transition is not None:
            latch.update(playerCombat=combat, engagementSequence=1, lastEngagementClock=self.transition)
        if self.events:
            seq = len(self.events)
            latch.update(outgoingSequence=seq, lastOutgoing=dict(caster=PLAYER, target=B, relation="hostile",
                damage=1, abilityId=self.ability, abilityName="Sweeping Strike", targets={B:True},
                distinctTargets=1, targetOverflow=False, firstSequence=seq, sequence=seq,
                firstClock=self.events[-1], clock=self.events[-1]))
        if self.sparse:
            self.omit_flags(frame)
        if edit:
            edit(frame)
        report = self.w.observe(wire(frame), target=TARGET)
        sampled = self.clock+host_lag
        started = sampled-read_time if read_time is not None else None
        evidence = (self.w.hits(self.marker, ability_id=self.ability, allow_sparse=self.sparse)
                    if self.marker else None)
        if self.released_at is not None and started is not None and started > self.released_at:
            self.marker = self.w.mark()
            self.released_at = None
        if change_hit:
            change_hit(evidence)
        if forge:
            forge(report)
        answer = self.p.update(report, frame, sampled_at=sampled, started_at=started,
                               now=sampled+age, hit=evidence, preflight_pending=pending, awaiting_release=awaiting)
        if answer["action"] != "wait-hit":
            self.marker = None
        self.assertFalse(answer["inputSent"] or answer["executionEligible"] or answer["automaticResume"])
        return answer["action"]

    def release(self, **changes):
        decision = self.p.released(self.native(**changes), now=self.clock+.08, utc_now=self.utc(.08))
        self.attack_ticks = decision.get("attackTicksCandidate")
        return decision

    def onset(self, **changes):
        self.assertEqual(self.read(combat=False), "watch")
        self.assertEqual(self.read(incoming=True, **changes), "release-motion")

    def strike(self):
        request = self.release()
        self.assertEqual(request["action"], "strike", request)
        self.assertEqual((request["key"], request["abilityId"], request["holdMilliseconds"]),
                         ("4", self.ability, 40))
        result = self.p.receipt(self.native(True), now=self.clock+.15, utc_now=self.utc(.15))
        self.assertEqual(result["action"], "wait-hit", result)
        self.released_at = self.clock+.15

    def omit_flags(self, frame):
        frame["addonVersion"] = "0.5.1"
        player, latch = frame["player"], frame["combatLatch"]
        player.pop("dead")
        player.update(player=True, relation="friendly", level=45, calling="warrior")
        if not player["combat"]:
            player.pop("combat")
            latch.pop("playerCombat")
            latch["playerCombatObserved"] = False
        latch.pop("playerDead")
        latch.update(playerDeadObserved=False, uncertainSequence=self.sequence,
                     sparseSequence=self.sequence, failureSequence=0)
        if self.attacks:
            latch["lastAttack"].update(casterStatus="observed", casterRelation="hostile",
                casterLevel=15, casterType="U7EB7DDD94B39589F", damage=4)
        frame["catalog"]["entries"] = {self.ability: "Sweeping Strike"}
        frame["sweepingStrike"] = dict(status="learned", abilityId=self.ability,
            abilityName="Sweeping Strike", sampledAt=self.clock, catalogAt=self.clock,
            readiness="unknown", castStatus="idle", detailMalformed=False, power=40, costPower=22)

    def sparse_setup(self):
        self.setUp()
        self.sparse, self.ability = True, policy.SWEEP_ID
        self.p = policy.WaypointDefense(TARGET, NONCE, PLAYER, 100, allow_sparse=True)

    def test_sparse_defense_is_explicit_passive_and_single_attempt(self):
        self.sparse = True
        self.assertEqual(self.read(combat=False), "halt")
        self.sparse_setup()
        self.onset()
        self.strike()
        self.assertEqual(self.read(), "wait-hit")
        self.assertEqual(self.read(hit=True), "wait")
        for _ in range(5):
            self.assertEqual(self.read(), "wait")
        self.assertEqual(self.read(incoming=True), "halt")
        self.assertEqual(self.p.attempts, 1)

    def test_sparse_flags_cannot_imply_recovery_or_combat(self):
        self.sparse_setup()
        self.onset(combat=False)
        for _ in range(7):
            self.assertEqual(self.read(combat=False, awaiting=True), "release-motion")
            self.assertFalse(self.p.directed_attack)
        self.assertEqual(self.release()["action"], "halt")
        self.assertEqual(self.p.attempts, 0)
        self.sparse_setup()
        self.onset()
        self.assertEqual(self.release(combat=False)["action"], "halt")
        self.sparse_setup()
        self.onset()
        self.assertEqual(self.release(health=0)["action"], "halt")
        self.sparse_setup()
        def failed(f):
            f["combatLatch"].update(sparseSequence=0, failureSequence=1)
        self.assertEqual(self.read(combat=False, edit=failed), "halt")

    def test_damage_before_positive_combat_keeps_original_clock_and_selection(self):
        def selected(f):
            f.update(targetId=A, target=dict(id=A, level=15, relation="hostile"))
        for edit, key in ((None, "0"), (selected, str(int(A[1:], 16)))):
            self.sparse_setup()
            self.onset(combat=False, edit=edit)
            at = self.clock
            self.assertFalse(self.p.directed_attack)
            self.read(combat=False, awaiting=True, edit=edit)
            self.assertFalse(self.p.directed_attack)
            self.read(awaiting=True, edit=edit)
            self.assertTrue(self.p.directed_attack)
            result = self.release(selectedTargetKeyBefore=key)
            self.assertEqual((result["action"], result["attackSequence"]), ("strike", 1))
            self.assertEqual(result["attackSampledAt"], at)
            self.assertAlmostEqual(result["attackClock"], at-.1)
            self.assertAlmostEqual(result["attackAgeSeconds"], .68)

    def test_delayed_observation_does_not_refresh_expiry(self):
        self.sparse_setup()
        self.onset(combat=False)
        self.read(combat=False, delay=.45, awaiting=True)
        self.read(delay=.46, awaiting=True)
        self.assertFalse(self.p.directed_attack)
        self.assertEqual(self.release()["action"], "halt")
        self.sparse_setup()
        self.onset(combat=False)
        self.read(combat=False, delay=.44, awaiting=True)
        self.read(delay=.44, awaiting=True)
        self.assertTrue(self.p.directed_attack)
        self.assertEqual(self.release()["reason"], "spent-ready-incoming-expired")
        self.assertEqual(self.p.attempts, 0)

    def test_observed_false_or_new_avoidance_cancels_delayed_damage(self):
        def explicit_false(f):
            f["player"]["combat"] = False
            f["combatLatch"].update(playerCombat=False, playerCombatObserved=True)

        for edit, later in ((explicit_false, None), (None, explicit_false)):
            self.sparse_setup()
            self.onset(combat=False, edit=edit)
            self.read(combat=False, awaiting=True, edit=later)
            self.read(awaiting=True)
            self.assertFalse(self.p.directed_attack)
            self.assertEqual(self.release()["action"], "halt")
        self.sparse_setup()
        self.onset(combat=False)
        self.read(awaiting=True, incoming=True, edit=lambda f:
                  f["combatLatch"]["lastAttack"].update(kind="dodge"))
        self.assertFalse(self.p.directed_attack)
        self.assertEqual(self.release()["action"], "halt")

    def test_additional_damage_cannot_restart_an_unconfirmed_onset(self):
        for caster in (A, B):
            self.sparse_setup()
            self.onset(combat=False)
            self.attacks.append((caster, self.clock+.05))
            self.read(combat=False, awaiting=True)
            self.read(awaiting=True)
            self.assertFalse(self.p.directed_attack)
            self.assertEqual(self.release()["action"], "halt")

    def test_multi_attacker_updates_cannot_reset_selection_while_combat_is_unknown(self):
        def select(unit, *, reengage=False):
            def edit(frame):
                if unit:
                    frame.update(targetId=unit, target=dict(id=unit, level=15, relation="hostile"))
                if reengage:
                    frame["combatLatch"].update(engagementSequence=2, lastEngagementClock=frame["frameTime"])
            return edit

        for initial, early, change in product((None, A), (False, True), (None, "second-hit", "between-hits")):
            with self.subTest(initial=initial, early=early, change=change):
                self.sparse_setup()
                self.onset(combat=early, edit=select(initial))
                self.attacks.append((B, self.clock+.05))
                self.read(combat=False, awaiting=True, edit=select(B if change == "second-hit" else initial))
                self.read(combat=False, awaiting=True, edit=select(B if change == "between-hits" else initial))
                self.read(incoming=True, awaiting=True, edit=select(initial, reengage=early))
                native = str(int(initial[1:], 16)) if initial else "0"
                decision = self.release(selectedTargetKeyBefore=native)
                if change:
                    self.assertEqual((decision["action"], self.p.attempts), ("halt", 0))
                else:
                    self.assertEqual((decision["action"], decision["attackSequence"], self.p.attempts),
                                     ("strike", 3, 1))

    def test_delayed_damage_rejects_rebinding_engagement_and_selection(self):
        def selected(f):
            f.update(targetId=A, target=dict(id=A, level=15, relation="hostile"))
        for edit in (selected, lambda f: f["combatLatch"].update(engagementSequence=2),
                     lambda f: f["combatLatch"].update(failureSequence=1,
                                                      uncertainSequence=self.sequence+1)):
            self.sparse_setup()
            self.onset(combat=False)
            self.assertEqual(self.read(awaiting=True, edit=edit), "halt")
            self.assertEqual(self.release()["action"], "halt")
        for native in (dict(combat=False), dict(health=0), dict(selectedTargetKeyBefore="42")):
            self.sparse_setup()
            self.onset(combat=False)
            self.read(awaiting=True)
            self.assertEqual(self.release(**native)["action"], "halt")
            self.assertEqual(self.p.attempts, 0)

    def test_sparse_damage_requires_positive_hostile_lower_level_npc_evidence(self):
        for change in (dict(casterRelation="friendly"), dict(casterPlayer=True), dict(damage=0),
                       dict(casterStatus="unavailable"), dict(casterLevel=45), dict(casterLevel=55),
                       dict(casterLevel=True), dict(casterType="U0000000000000000"),
                       dict(casterType="bad", casterPlayer=False), dict(damage=None)):
            self.sparse_setup()
            self.onset(edit=lambda f: f["combatLatch"]["lastAttack"].update(change))
            self.assertFalse(self.p.directed_attack, change)
            self.assertEqual(self.release()["action"], "halt", change)
        for nonplayer in (True, False):
            self.sparse_setup()
            def no_template(f):
                last = f["combatLatch"]["lastAttack"]
                del last["casterType"]
                if nonplayer:
                    last["casterPlayer"] = False
            self.onset(edit=no_template)
            self.assertEqual(self.release()["action"], "strike" if nonplayer else "halt")

    def damage_before_avoidance(self, *, combat=True, kind="dodge", interval=.25, forge=None):
        self.sparse_setup()
        self.read(combat=False)
        # The first event precedes the last callback and has its own age.
        t = self.clock+.02
        self.attacks.append((A, t))

        def add_first(frame):
            latch = frame["combatLatch"]
            last = latch["lastAttack"]
            latch["precedingDamage"] = dict(last, sequence=1, clock=t, damage=3)
            del last["damage"]
            last["kind"] = kind

        self.assertEqual(self.read(incoming=True, combat=combat, delay=interval, edit=add_first, forge=forge),
                         "halt" if forge else "release-motion")
        return t

    def test_avoidance_does_not_redate_earlier_damage(self):
        for kind in ("miss", "block", "dodge"):
            when = self.damage_before_avoidance(kind=kind)
            self.assertTrue(self.p.directed_attack)
            result = self.release()
            self.assertEqual((result["action"], result["attackSequence"], result["attackClock"]),
                             ("strike", 1, when))
            self.assertAlmostEqual(result["attackAgeSeconds"], .31)
        self.damage_before_avoidance(interval=.57)
        # The latest callback would still be fresh (.60), the actual hit
        # (.55+.5) is expired even though the native sample is recent.
        result = self.p.released(self.native(), now=self.clock+.5, utc_now=self.utc(.5))
        self.assertEqual(result["reason"], "spent-ready-incoming-expired")

    def test_avoidance_pair_needs_immediate_positive_combat_and_native_agreement(self):
        self.damage_before_avoidance(forge=lambda r: r.pop("precedingDamage"))
        self.assertEqual(self.release()["reason"], "report-source-mismatch")
        self.damage_before_avoidance(combat=False)
        self.assertFalse(self.p.directed_attack)
        self.assertEqual(self.release()["action"], "halt")
        for native in (dict(combat=False), dict(selectedTargetKeyBefore="42")):
            self.damage_before_avoidance()
            self.assertEqual(self.release(**native)["action"], "halt")
            self.assertEqual(self.p.attempts, 0)

    def test_sparse_requires_matching_native_and_caster_selection(self):
        for target_id, native_id, expected in ((A, A, "strike"), (B, B, "halt"), (A, B, "halt")):
            self.sparse_setup()
            def selected(f):
                f.update(targetId=target_id, target=dict(id=target_id, level=15, relation="hostile"))
            self.assertEqual(self.read(combat=False), "watch")
            self.assertEqual(self.read(incoming=True, edit=selected),
                             "release-motion" if target_id == A else "halt")
            if target_id != A:
                self.assertEqual(self.p.reason, "unconfirmed-npc-selection")
            result = self.release(selectedTargetKeyBefore=str(int(native_id[1:], 16)))
            self.assertEqual(result["action"], expected)
        self.sparse_setup()
        self.onset()
        self.assertEqual(self.release(selectedTargetKeyBefore="42")["action"], "halt")

    def test_sparse_preflight_binds_the_original_even_with_new_damage(self):
        self.sparse_setup()
        self.onset()
        self.assertEqual(self.read(pending=True, incoming=True), "release-motion")
        result = self.release()
        self.assertEqual((result["action"], result["attackSequence"]), ("strike", 1))
        self.sparse_setup()
        self.onset()
        self.assertEqual(self.read(pending=True, incoming=True, edit=lambda f:
                         f["combatLatch"]["lastAttack"].update(casterPlayer=True)), "release-motion")
        self.assertEqual(self.release()["reason"], "spent-ready-no-directed-incoming-damage")
        self.assertEqual(self.read(incoming=True), "halt")

    def test_sparse_hit_and_incoming_share_a_frame_without_rearming(self):
        self.sparse_setup()
        self.onset()
        self.strike()
        self.assertEqual(self.read(), "wait-hit")
        self.assertEqual(self.read(hit=True, incoming=True), "wait")
        self.assertEqual(self.p.reason, "post-release-hit-candidate-with-incoming")
        self.assertFalse(self.p.directed_attack)
        self.assertEqual(self.read(incoming=True), "halt")
        self.assertEqual(self.p.attempts, 1)

    def test_spent_ready_cannot_be_replaced_after_cooldown_change(self):
        self.sparse_setup()
        self.onset()
        blocked = lambda f: f["sweepingStrike"].update(readiness="blocked", currentCooldownRemaining=.1)
        self.assertEqual(self.read(pending=True, edit=blocked), "release-motion")
        decision = self.release()
        self.assertEqual((decision["action"], decision["reason"]), ("halt", "spent-ready-ability-blocked"))
        self.assertEqual(self.read(incoming=True), "halt")
        self.assertEqual(self.release()["action"], "halt")
        self.assertEqual(self.p.attempts, 0)
        self.sparse_setup()
        self.onset(edit=blocked)
        self.assertEqual(self.read(incoming=True, awaiting=True), "release-motion")
        self.assertEqual(self.release()["action"], "strike")

    def test_sparse_nothing_overrides_blockers_or_uncertain_learning(self):
        for change in (dict(abilityId=ABILITY), dict(costPower=0), dict(power=41),
                       dict(costPower=41), dict(currentCooldownRemaining=1),
                       dict(currentCooldownExpired=False), dict(currentCooldownPaused=True),
                       dict(unusable=True), dict(outOfRange=True), dict(passive=True),
                       dict(autoattack=True), dict(positioned=True), dict(detailMalformed=True),
                       dict(castStatus="unavailable"), dict(readiness="candidate")):
            self.sparse_setup()
            self.onset(edit=lambda f: f["sweepingStrike"].update(change))
            self.assertEqual(self.release()["action"], "halt", change)
        self.sparse_setup()
        self.onset(edit=lambda f: f["cast"].update(status="active"))
        self.assertEqual(self.release()["action"], "halt")
        self.sparse_setup()
        self.onset(edit=lambda f: f["catalog"].update(entries={"A01": "Other"}))
        self.assertEqual(self.release()["action"], "halt")
        self.sparse_setup()
        self.onset(edit=lambda f: f["sweepingStrike"].update(readiness="blocked"))
        self.assertEqual(self.release()["reason"], "spent-ready-ability-blocked")

    def test_full_health_baseline_attack_veto_lasts_until_a_separate_window(self):
        self.sparse_setup()
        self.assertEqual(self.read(combat=False, incoming=True), "release-motion")
        first = self.attacks[0]
        self.assertFalse(self.p.directed_attack)
        for _ in range(9):
            self.assertEqual(self.read(combat=False, awaiting=True), "release-motion")
        self.assertFalse(self.p.directed_attack)
        # A different review can start after the same callback has aged out.
        now = self.clock
        self.sparse_setup()
        self.clock = now
        self.attacks.append(first)
        self.assertEqual(self.read(combat=False), "watch")
        self.assertFalse(self.p.directed_attack)

    def test_baseline_never_supplies_a_trigger_even_if_combat_follows(self):
        self.sparse_setup()
        self.assertEqual(self.read(combat=False, incoming=True), "release-motion")
        self.assertEqual(self.read(awaiting=True), "release-motion")
        self.assertFalse(self.p.directed_attack)
        self.assertEqual(self.release()["action"], "halt")
        self.assertEqual(self.p.attempts, 0)
        self.sparse_setup()
        self.assertEqual(self.read(combat=False, incoming=True), "release-motion")
        self.read(awaiting=True, incoming=True)
        self.assertTrue(self.p.directed_attack)
        result = self.release()
        self.assertEqual((result["action"], result["attackSequence"]), ("strike", 2))
        self.assertAlmostEqual(result["attackAgeSeconds"], .18)

    def test_historical_attack_or_only_hp_or_combat_never_initiates(self):
        self.assertEqual(self.read(incoming=True), "release-motion")
        self.assertEqual(self.release()["action"], "wait")
        self.assertEqual(self.read(hp=80), "wait")
        self.assertEqual(self.read(incoming=True), "preflight")
        self.strike()

    def test_only_known_direct_damage_can_trigger(self):
        for unknown in (True, False):
            self.setUp()
            def edit(f):
                latch = f["combatLatch"]
                if unknown:
                    del latch["lastAttack"]["caster"]
                    del latch["latestAttacker"]
                else:
                    latch["lastAttack"]["kind"] = "miss"
            self.onset(edit=edit)
            self.assertEqual(self.release()["action"], "wait")
            self.assertEqual(self.p.attempts, 0)

    def test_manual_stop_death_unknown_and_gap_latch_permanently(self):
        self.onset()
        self.assertTrue(self.p.stop()["releaseAll"])
        self.assertEqual(self.release()["action"], "halt")
        self.setUp()
        self.assertEqual(self.read(hp=0), "halt")
        self.assertEqual(self.read(hp=100), "halt")
        self.setUp()
        self.assertEqual(self.read(combat=False), "watch")
        self.assertEqual(self.read(incoming=True, delay=.61), "halt")
        self.setUp()
        self.assertEqual(self.read(combat=False, age=.61), "halt")
        self.setUp()
        def hide(f):
            f["player"].pop("combat")
            latch = f["combatLatch"]
            latch.pop("playerCombat")
            latch.update(playerCombatObserved=False, uncertainSequence=1)
        self.assertEqual(self.read(edit=hide), "halt")

    def test_missing_motion_release_blocks_and_rejected_native_receipts_latch(self):
        self.onset()
        self.assertEqual(self.read(incoming=True), "halt")
        for change in (dict(combat=False), dict(combat=1), dict(health=0), dict(releaseSucceeded=False),
                       dict(desktopInputsDown=["w"]), dict(operation="other"), dict(inputSent=True),
                       dict(keyDownInserted=True), dict(holdMilliseconds=80), dict(playerKey="1"),
                       dict(target=dict(self.native()["target"], isForeground=False)),
                       dict(target=dict(self.native()["target"], processStartUtcTicks=2)),
                       dict(sampledAtUtc=UTC.isoformat())):
            with self.subTest(change=change):
                self.setUp()
                self.onset()
                self.assertEqual(self.release(**change)["action"], "halt")
                self.assertEqual(self.release()["action"], "halt")

    def test_ability_evidence_is_current_and_explicit(self):
        for change in (dict(abilityName="Strike"), dict(status="absent"), dict(readiness="unknown"),
                       dict(outOfRange=None), dict(currentCooldownRemaining=True),
                       dict(passive=True), dict(costPower=100), dict(sampledAt=0)):
            self.setUp()
            self.onset(edit=lambda f: f["sweepingStrike"].update(change))
            self.assertEqual(self.release()["action"], "halt")
        self.setUp()
        edit = lambda f: f["sweepingStrike"].update(readiness="blocked")
        self.onset(edit=edit)
        self.assertEqual(self.release()["action"], "wait")
        for _ in range(4):
            self.assertEqual(self.read(edit=edit), "wait")
        self.assertEqual(self.read(), "wait")  # attack expired

    def test_unverified_release_or_hit_cannot_unlock_repetition(self):
        self.onset()
        self.release()
        result = self.p.receipt(self.native(True, keyDownInserted=False),
                                now=self.clock+.15, utc_now=self.utc(.15))
        self.assertEqual(result["action"], "halt")
        self.setUp()
        self.onset()
        self.strike()
        self.assertEqual(self.read(), "wait-hit")
        self.assertEqual(self.read(change_hit=lambda h: h.update(candidate=True)), "halt")
        self.setUp()
        self.onset()
        self.strike()
        for _ in range(8):
            self.assertEqual(self.read(incoming=True), "wait-hit")
        self.assertEqual(self.read(incoming=True), "halt")

    def test_receipts_must_follow_their_boundary_and_keep_the_same_selection(self):
        self.onset()
        # Still inside 600 ms but from before the attack observation.
        self.assertEqual(self.release(sampledAtUtc=self.utc(-.02).isoformat())["action"], "halt")
        for changes in (dict(selectedTargetKeyBefore="7"),
                        dict(attackTicks=None), dict(attackTicks=42), dict(attackTicks=True),
                        dict(sampledAtUtc=self.utc(.06).isoformat())):
            self.setUp()
            self.onset()
            self.assertEqual(self.release()["action"], "strike")
            result = self.p.receipt(self.native(True, **changes), now=self.clock+.15, utc_now=self.utc(.15))
            self.assertEqual(result["action"], "halt")

    def test_drain_queued_and_straddling_frames_without_attributing_hits(self):
        self.onset()
        self.strike()
        self.assertEqual(self.read(hit=True, delay=.10, age=.10), "wait-hit")
        self.assertEqual(self.read(delay=.10, read_time=.09), "wait-hit")
        self.assertEqual(self.read(hit=True), "wait-hit")  # barrier read
        self.assertEqual(self.read(), "wait-hit")          # retained group
        self.assertEqual(self.read(hit=True), "wait")
        self.assertEqual(self.p.attempts, 1)

    def test_release_barrier_uses_read_start_and_rejects_spanning_groups(self):
        self.onset()
        self.strike()
        self.assertEqual(self.read(hit=True, read_time=.10), "wait-hit")  # starts at release
        self.assertIsNone(self.marker)
        self.assertEqual(self.read(hit=True), "wait-hit")  # first strictly later
        def continuing_group(f):
            f["combatLatch"]["lastOutgoing"].update(firstSequence=2, firstClock=self.events[1])
        self.assertEqual(self.read(hit=True, delay=.20, edit=continuing_group), "wait-hit")
        self.assertEqual(self.read(hit=True, delay=.30), "wait")

    def test_barrier_never_skips_or_ignores_invalid_rows(self):
        for options in (dict(read_time=None), dict(age=.61), dict(read_time=.26),
                        dict(hp=0), dict(pending=True)):
            self.setUp()
            self.onset()
            self.strike()
            self.assertEqual(self.read(**options), "halt")
        self.setUp()
        self.onset()
        self.strike()
        self.sequence += 1
        self.assertEqual(self.read(), "halt")
        self.setUp()
        self.onset()
        self.strike()
        self.marker = self.w.mark()  # forged early boundary
        self.assertEqual(self.read(hit=True), "halt")

    def test_ready_check_backlog_preserves_original_approval_boundary(self):
        self.onset()
        when = self.utc(.15).isoformat()
        self.assertEqual(self.read(delay=.15, pending=True, age=.20), "release-motion")
        self.assertEqual(self.read(delay=.20, pending=True, incoming=True), "release-motion")
        decision = self.release(sampledAtUtc=when)
        self.assertEqual(decision["action"], "strike", decision)
        self.assertEqual(decision["attackSequence"], 1)
        self.assertAlmostEqual(decision["attackAgeSeconds"], .53)
        self.setUp()
        self.onset()
        when = self.utc(-.01).isoformat()
        self.assertEqual(self.read(delay=.25, pending=True), "release-motion")
        self.assertEqual(self.release(sampledAtUtc=when)["action"], "halt")

    def test_ready_backlog_cannot_refresh_or_overrule_lost_combat(self):
        self.onset()
        self.assertEqual(self.read(delay=.55, pending=True), "release-motion")
        self.assertEqual(self.release()["action"], "halt")
        self.setUp()
        self.onset()
        self.assertEqual(self.read(pending=True, combat=False), "release-motion")
        self.assertEqual(self.release()["action"], "wait")
        self.setUp()
        self.onset()
        self.assertEqual(self.read(pending=True, hp=0), "halt")
        self.setUp()
        self.onset()
        self.assertEqual(self.release()["action"], "strike")
        self.assertEqual(self.read(pending=True), "halt")

    def test_source_age_and_host_preflight_delay_accumulate(self):
        self.assertEqual(self.read(combat=False), "watch")
        def early_attack(f):
            for key in ("lastAttack", "latestAttacker"):
                f["combatLatch"][key]["clock"] = f["frameTime"]-.50
        self.assertEqual(self.read(incoming=True, delay=.55, edit=early_attack), "release-motion")
        result = self.p.released(self.native(sampledAtUtc=self.utc(.53).isoformat()),
                                 now=self.clock+.55, utc_now=self.utc(.55))
        self.assertEqual(result["reason"], "incoming-expired")
        self.assertEqual(self.p.attempts, 0)

    def test_attack_ticks_backdate_the_event_and_round_older(self):
        self.onset()
        result = self.release()
        self.assertAlmostEqual(result["attackAgeSeconds"], .18)
        actual = self.utc(-.10) - datetime(1, 1, 1, tzinfo=timezone.utc)
        ticks = ((actual.days*86400+actual.seconds)*1_000_000+actual.microseconds)*10
        self.assertIn(result["attackTicksCandidate"], (ticks-1, ticks))

    def test_slow_source_clock_does_not_refresh_the_initial_attack(self):
        self.onset(edit=lambda f: f["sweepingStrike"].update(readiness="blocked"))
        self.assertEqual(self.release()["action"], "wait")
        self.assertEqual(self.read(host_lag=.3), "preflight")
        # First observation age .10 + .55 host delay + .38 preflight > 1s.
        # The latest Lua frame alone would give only .35 + .38.
        result = self.p.released(self.native(sampledAtUtc=self.utc(.64).isoformat()),
                                 now=self.clock+.68, utc_now=self.utc(.68))
        self.assertEqual(result["reason"], "incoming-expired")

    def test_receipt_missing_or_report_from_different_process_halts(self):
        self.onset()
        self.release()
        self.assertEqual(self.read(), "halt")
        self.setUp()
        def wrong_process(result):
            result["sourceIdentitySha256"] = "A"*64
        self.assertEqual(self.read(forge=wrong_process), "halt")

    def test_verified_attack_then_stable_recovery_only_replans(self):
        self.onset()
        self.strike()
        self.assertEqual(self.read(), "wait-hit")
        self.assertEqual(self.read(hit=True), "wait")
        self.assertEqual(self.read(combat=False, hp=90), "wait")
        for _ in range(4):
            self.assertEqual(self.read(combat=False), "wait")
        self.assertEqual(self.read(combat=False), "replan")
        self.assertEqual(self.read(combat=False), "replan")

    def test_fixed_attempt_cap_requires_separate_fresh_attacks(self):
        self.onset()
        for n in range(3):
            self.strike()
            self.assertEqual(self.read(), "wait-hit")
            self.assertEqual(self.read(hit=True), "wait")
            for _ in range(6):
                self.assertEqual(self.read(), "wait")
            self.assertEqual(self.read(incoming=True), "preflight" if n < 2 else "halt")
        self.assertEqual(self.p.attempts, 3)

    def test_fabricated_alert_cannot_override_frame(self):
        self.assertEqual(self.read(combat=False), "watch")
        self.assertEqual(self.read(forge=lambda r: r.update(incoming=True)), "halt")

    def test_combat_duration_is_bounded(self):
        self.onset()
        self.strike()
        self.assertEqual(self.read(), "wait-hit")
        self.assertEqual(self.read(hit=True), "wait")
        for _ in range(30):
            self.assertEqual(self.read(), "wait")
        self.assertEqual(self.read(), "halt")


if __name__ == "__main__":
    unittest.main()
