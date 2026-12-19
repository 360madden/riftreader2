"""No game access. Exercise both RR2SURV1 payloads and retained receipt shapes."""
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import unittest
from unittest.mock import patch

from scripts import physical_combat_watch as c
from tests.test_survival_live import frame, wire, NONCE, PLAYER, TARGET

A, B = "u800000000000000A", "u800000000000000B"


def sample(sequence=1, clock=10., *, attacks=(), hits=()):
    f = frame(sequence, clock)
    f["player"].update(id=PLAYER, dead=False, combat=False)
    latch = dict(schemaVersion=1, playerId=PLAYER, boundAt=9., attackSequence=len(attacks),
                 deathSequence=0, engagementSequence=0, deadSequence=0, uncertainSequence=0,
                 eventHooksAttached=True, coverageConfirmed=False, playerCombatObserved=True,
                 playerCombat=False, playerDeadObserved=True, playerDead=False,
                 outgoingSequence=len(hits), outgoingUnavailableSequence=0)
    f["combatLatch"] = latch
    for caster, at in attacks:
        latch["lastAttack"] = dict(kind="damage", clock=at)
        if caster:
            latch["lastAttack"]["caster"] = caster
            if caster != PLAYER:
                previous = latch.get("latestAttacker")
                if previous and previous["caster"] != caster:
                    latch["previousAttacker"] = previous
                latch["latestAttacker"] = dict(caster=caster, clock=at)
    if hits:
        ids = dict.fromkeys(hits, True)
        latch["lastOutgoing"] = dict(caster=PLAYER, target=hits[-1], relation="hostile", damage=1,
            abilityId=c.SWEEP_ID, abilityName=c.SWEEP_NAME, targets=ids, distinctTargets=len(ids),
            targetOverflow=False, firstSequence=1, sequence=len(hits), firstClock=10.1,
            clock=10.2 if len(hits) > 1 else 10.1)
    return f


class Source:
    """Mirror a read-only consumer, including host-read boundaries."""

    def __init__(self, raw=True):
        self.raw = raw
        self.seq = 0
        self.mutate = lambda _: None

    def snapshot(self):
        start = datetime.now(timezone.utc)
        self.seq += 1
        value = sample(self.seq, 10+self.seq*.25)
        raw = wire(value)
        decoded = c.live.decode_frame(raw, NONCE, PLAYER)
        digest = decoded["frameSha256"]
        receipt = dict(target=TARGET, sessionId=NONCE, playerId=PLAYER, epoch=7, sequence=self.seq,
                       frameTime=value["frameTime"], snapshot=value, baseline=self.seq == 1,
                       telemetryReady=self.seq > 1, source=dict(frameSha256=digest),
                       acquisition=dict(hostReadStartedUtc=start.isoformat(), selectedSequence=self.seq,
                                        elapsedMilliseconds=.2,
                                        hostReadCompletedUtc=datetime.now(timezone.utc).isoformat()))
        if self.raw:
            receipt.update(wire=raw, wireSha256=hashlib.sha256(raw).hexdigest().upper(),
                           frameSha256=digest, STOP=True, inputSent=False, executionEligible=False)
        self.mutate(receipt)
        return receipt


class WatchTests(unittest.TestCase):
    def setUp(self):
        self.watch = c.CombatWatch(TARGET, NONCE, PLAYER)

    def observe(self, value, target=TARGET):
        return self.watch.observe(wire(value), target=target)

    @staticmethod
    def sparse(seq=1, **params):
        f = sample(seq, 10 + (seq-1)*.25, **params)
        f["player"].pop("dead")
        latch = f["combatLatch"]
        latch.pop("playerDead")
        latch.update(playerDeadObserved=False, uncertainSequence=seq, sparseSequence=seq,
                     failureSequence=0)
        return f

    def test_split_absences_are_observations_only(self):
        f = self.sparse()
        result = self.observe(f)
        self.assertIsNone(result["dead"])
        self.assertTrue(result["uncertain"])
        self.assertTrue(c.sparse_observation(f, result))
        marker = self.watch.mark()
        f = self.sparse(2, hits=[A, B])
        self.observe(f)
        self.assertFalse(self.watch.hits(marker)["candidate"])
        self.assertTrue(self.watch.hits(marker, allow_sparse=True)["candidate"])
        f = self.sparse(3, hits=[A, B])
        f["combatLatch"].update(sparseSequence=2, failureSequence=1)
        self.assertFalse(c.sparse_observation(f, self.observe(f)))
        self.assertFalse(self.watch.hits(marker, allow_sparse=True)["candidate"])

    def test_sparse_absences_never_mask_hard_failures_or_unavailable_flags(self):
        for changes in (dict(failureSequence=1, sparseSequence=0), dict(eventHooksAttached=False),
                        dict(sparseSequence=0, uncertainSequence=0)):
            self.setUp()
            f = self.sparse()
            f["combatLatch"].update(changes)
            self.assertFalse(c.sparse_observation(f, self.observe(f)))
        self.setUp()
        f = self.sparse()
        f["player"]["dead"] = True
        self.assertFalse(c.sparse_observation(f, self.observe(f)))
        self.setUp()
        f = self.sparse()
        for key in c.UNCERTAINTY:
            del f["combatLatch"][key]
        self.assertFalse(c.sparse_observation(f, self.observe(f)))
        self.setUp()
        self.observe(self.sparse())
        f = self.sparse(2)
        f["combatLatch"].update(sparseSequence=1, uncertainSequence=1)
        self.assertFalse(c.sparse_observation(f, self.observe(f)))

    def test_uncertainty_counts_are_pinned_and_monotone(self):
        for changes in (dict(sparseSequence=1), dict(failureSequence=True),
                        dict(sparseSequence=0, failureSequence=2)):
            self.setUp()
            self.observe(self.sparse())
            f = self.sparse(2)
            f["combatLatch"].update(changes)
            with self.assertRaises(ValueError):
                self.observe(f)
        self.setUp()
        self.observe(self.sparse())
        with self.assertRaises(ValueError):
            self.observe(sample(2, 10.25))

    def test_recent_baseline_veto_is_inclusive_and_does_not_count_a_new_attack(self):
        for stamp, expected in ((12., True), (10., True), (9.999, False)):
            self.setUp()
            frame = sample(1, 12., attacks=[(None, stamp)])
            frame["combatLatch"]["lastAttack"]["kind"] = "miss"
            r = self.observe(frame)
            self.assertEqual(c.recent_baseline_attack(r), expected)
            self.assertEqual(r["incomingCount"], 0)
            self.assertFalse(r["alert"] or r["incoming"] or r["attackers"])
            later = self.observe(dict(frame, sequence=2, frameTime=12.1))
            self.assertFalse(c.recent_baseline_attack(later))

    def test_only_new_hazards_alert_and_unselected_casters_are_distinct(self):
        old = [(A, 9.5)]
        start = self.observe(sample(attacks=old))
        self.assertEqual(start["attackSequence"], 1)
        self.assertFalse(start["alert"] or start["incoming"])
        f = sample(4, 10.8, attacks=old+[(A, 10.1), (B, 10.2), (B, 10.3), (None, 10.4)])
        row = self.observe(f)
        self.assertEqual(row["skippedFrames"], 2)
        self.assertTrue(row["alert"] and row["incoming"] and row["multipleAttackers"])
        self.assertEqual(row["attackers"], [B, A])
        self.assertEqual(row["incomingCount"], 4)
        self.assertNotIn("caster", row["lastAttack"])
        self.assertFalse(row["coverageConfirmed"] or row["executionEligible"])
        row["lastAttack"]["clock"] = 42
        row["counters"]["attackSequence"] = 300
        f.update(sequence=5, frameTime=11)
        row = self.observe(f)
        self.assertFalse(row["alert"] or row["incoming"])
        self.assertEqual(row["attackers"], [])

    @staticmethod
    def pair(sequence=2):
        frame = sample(sequence, 10.25, attacks=((A,10.1), (A,10.2)))
        latch = frame["combatLatch"]
        last = latch["lastAttack"]
        last.update(kind="miss", casterStatus="observed", casterType="U7EB7DDD94B39589F",
                    casterLevel=12, casterRelation="hostile")
        latch.update(precedingDamage=dict(last, kind="damage", damage=5, sequence=1, clock=10.1))
        return frame

    def test_preceding_damage_requires_same_actor_strict_order_and_positive_amount(self):
        for change in (dict(sequence=True), dict(sequence=2), dict(clock=9.99), dict(clock=10.21),
                       dict(caster=B), dict(casterStatus="unavailable"), dict(kind="miss"),
                       dict(casterLevel=11), dict(casterPlayer=True), dict(damage=0), dict(damage=True)):
            self.setUp()
            self.observe(sample())
            f = self.pair()
            f["combatLatch"]["precedingDamage"].update(change)
            with self.assertRaisesRegex(ValueError, "preceding-damage"):
                self.observe(f)

    def test_preceding_damage_needs_exactly_two_new_callbacks_in_one_generation(self):
        inconsistent = self.pair()
        inconsistent["combatLatch"]["previousAttacker"] = dict(caster=B, clock=10.1)
        self.observe(sample())
        with self.assertRaisesRegex(ValueError, "conflicting-preceding-damage"):
            self.observe(inconsistent)
        for prior, pair in ((sample(), self.pair(3)), (sample(attacks=((A,10.),)), self.pair())):
            self.setUp()
            self.observe(prior)
            with self.assertRaisesRegex(ValueError, "stale-preceding-damage"):
                self.observe(pair)
        self.setUp()
        self.observe(sample())
        self.assertEqual(self.observe(self.pair())["incomingCount"], 2)
        with self.assertRaisesRegex(ValueError, "stale-preceding-damage"):
            self.observe(dict(self.pair(3), frameTime=10.5))

    def test_unknown_caster_never_inherits_a_retained_id(self):
        self.observe(sample(attacks=[(A, 10)]))
        row = self.observe(sample(2, 10.3, attacks=[(A, 10), (None, 10.1)]))
        self.assertEqual(row["distinctAttackers"], 0)
        self.assertTrue(row["incoming"])

    def test_two_recent_casters_across_polls_expire_independently(self):
        self.observe(sample())
        self.observe(sample(2, 10.25, attacks=[(A, 10.1)]))
        both = [(A, 10.1), (B, 10.3)]
        row = self.observe(sample(3, 10.5, attacks=both))
        self.assertEqual(row["attackers"], [B])
        self.assertEqual(row["recentAttackers"], [B, A])
        row = self.observe(sample(10, 12.2, attacks=both))
        self.assertEqual(row["recentAttackers"], [B])
        self.assertFalse(row["alert"])

    def test_latched_death_combat_and_loss_survive_recovery(self):
        self.observe(sample())
        f = sample(2, 10.4)
        f["player"]["health"] = 98
        f["combatLatch"].update(deathSequence=1, lastDeathClock=10.1, deadSequence=1,
                                lastDeadClock=10.2, engagementSequence=1, lastEngagementClock=10.)
        row = self.observe(f)
        self.assertEqual(set(row["newEvents"]), {"death", "dead", "engagement", "health-loss"})
        self.assertFalse(row["dead"] or row["combat"])
        self.assertTrue(row["alert"])

    def test_missing_booleans_and_historical_missing_outgoing_are_unknown(self):
        f = sample()
        for k in ("playerDead", "playerCombat", *c.OUTGOING):
            del f["combatLatch"][k]
        f["combatLatch"].update(playerCombatObserved=False, playerDeadObserved=False, uncertainSequence=1)
        f["player"] = {}
        row = self.observe(f)
        self.assertIsNone(row["combat"])
        self.assertIsNone(row["dead"])
        self.assertIsNone(row["health"])
        self.assertTrue(row["uncertain"])
        self.assertFalse(row["outgoingAvailable"])

    def test_invalid_epoch_nonce_player_sequence_and_clock_end_the_watch(self):
        for field, value in (("epoch", 8), ("sessionId", "1"*32), ("playerId", B),
                             ("sequence", 1), ("frameTime", 10), ("frameTime", 9)):
            with self.subTest(field=field):
                self.setUp()
                self.observe(sample())
                f = sample(2, 10.3)
                f[field] = value
                with self.assertRaises(ValueError):
                    self.observe(f)
                with self.assertRaisesRegex(ValueError, "discontinued"):
                    self.observe(sample(3, 11))
        for field, value in (("processId", 1), ("executableSha256", "B"*64), ("processStartUtcTicks", 1)):
            self.setUp()
            with self.assertRaises(ValueError):
                self.observe(sample(), dict(TARGET, **{field: value}))

    def test_latch_ownership_controls_counters_and_rewrites_fail_closed(self):
        for change in (dict(playerId=B), dict(boundAt=8.), dict(attackSequence=True),
                       dict(uncertainSequence=-1), dict(playerDead=True), dict(coverageConfirmed=True),
                       dict(lastAttack={"kind":"damage","clock":10.1,"caster":A}),
                       dict(outgoingSequence=1), dict(latestAttacker={"caster":A,"clock":9.5})):
            with self.subTest(change=change):
                self.setUp()
                self.observe(sample(attacks=[(A, 9.6)]))
                f = sample(2, 10.4, attacks=[(A, 9.6)])
                f["combatLatch"].update(change)
                with self.assertRaises(ValueError):
                    self.observe(f)
        self.setUp()
        self.observe(sample(attacks=[(A, 9.6)]))
        with self.assertRaisesRegex(ValueError, "regressed-counter"):
            self.observe(sample(2, 10.4))

    def test_hit_group_requires_new_exact_ability_and_unique_recipients(self):
        self.observe(sample())
        key = self.watch.mark()
        self.assertFalse(self.watch.hits(key)["candidate"])
        row = self.observe(sample(2, 10.25, hits=(A, A, B)))
        self.assertFalse(row["alert"])
        result = self.watch.hits(key)
        self.assertTrue(result["candidate"])
        self.assertEqual(result["recipientCount"], 2)
        self.assertEqual(result["recipients"], [A, B])
        self.assertFalse(result["keyCausalityVerified"] or result["catalogMatch"])
        for change in (dict(ability_id="A01"), dict(ability_name="Different")):
            self.assertFalse(self.watch.hits(key, **change)["candidate"])
        new = self.watch.mark()
        with self.assertRaises(ValueError):
            self.watch.hits(key)
        self.observe(sample(3, 10.6, hits=(A, A, B)))
        self.assertFalse(self.watch.hits(new)["candidate"])

    def test_stale_group_mixed_or_uncertain_observation_cannot_confirm(self):
        for delta in (dict(uncertainSequence=1), dict(outgoingUnavailableSequence=1),
                      dict(eventHooksAttached=False), dict()):
            self.setUp()
            self.observe(sample())
            mark = self.watch.mark()
            f = sample(2, 10.25, hits=(A,))
            f["combatLatch"].update(delta)
            if not delta:
                f["combatLatch"]["lastOutgoing"].update(firstClock=10., clock=10.)
            if "eventHooksAttached" in delta:
                with self.assertRaises(ValueError):
                    self.observe(f)
            else:
                self.observe(f)
                self.assertFalse(self.watch.hits(mark)["candidate"])

    def test_conflicting_catalog_page_or_deadline_suppresses_hit(self):
        self.observe(sample())
        mark = self.watch.mark()
        f = sample(2, 10.25, hits=(A,))
        f["catalog"]["entries"] = {c.SWEEP_ID: "Another ability"}
        self.observe(f)
        self.assertEqual(self.watch.hits(mark)["reason"], "ability-unconfirmed")
        with patch.object(c.time, "monotonic", return_value=self.watch._accepted+2.1):
            self.assertEqual(self.watch.hits(mark)["reason"], "no-fresh-post-marker-frame")

    def test_group_crossing_marker_or_overflow_never_confirms(self):
        self.observe(sample(1, 10.15, hits=(A,)))
        mark = self.watch.mark()
        self.observe(sample(2, 10.4, hits=(A, B)))
        self.assertFalse(self.watch.hits(mark)["candidate"])
        self.setUp()
        self.observe(sample())
        mark = self.watch.mark()
        ids = [f"u8{i:015X}" for i in range(9)]
        f = sample(2, 10.4, hits=ids)
        f["combatLatch"]["lastOutgoing"].update(targetOverflow=True, distinctTargets=8,
                                                 targets=dict.fromkeys(ids[:8], True))
        self.observe(f)
        self.assertEqual(self.watch.hits(mark)["reason"], "recipient-overflow")

    def test_catalog_name_verified_on_prior_page(self):
        f = sample()
        f["catalog"]["entries"] = {c.SWEEP_ID: c.SWEEP_NAME}
        self.observe(f)
        marker = self.watch.mark()
        self.observe(sample(2, 10.3, hits=(A,)))
        self.assertTrue(self.watch.hits(marker)["catalogMatch"])

    def test_forged_hit_counts_targets_damage_and_interval_rejected(self):
        for change in (dict(distinctTargets=2), dict(damage=0), dict(target=PLAYER), dict(caster=A),
                       dict(relation="friendly"), dict(targets={A:False}), dict(firstClock=9.9),
                       dict(sequence=2), dict(firstSequence=0), dict(targetOverflow=True)):
            with self.subTest(change=change):
                self.setUp()
                f = sample(2, 10.25, hits=(A,))
                f["combatLatch"]["lastOutgoing"].update(change)
                with self.assertRaises(ValueError):
                    self.observe(f)

    def test_source_receipt_binding_and_immutable_watch_input(self):
        for raw in (True, False):
            self.setUp()
            source = Source(raw)
            self.assertTrue(self.watch.poll(source)["baseline"])
            self.assertFalse(self.watch.poll(source)["baseline"])
            with self.assertRaisesRegex(ValueError, "source-changed"):
                self.observe(sample(3, 10.9))
        for change in (lambda r: r.update(wireSha256="A"*64),
                       lambda r: r.update(frameSha256="A"*64),
                       lambda r: r.update(epoch=3),
                       lambda r: r["acquisition"].update(hostReadCompletedUtc="2001-01-01T00:00:00Z")):
            self.setUp()
            source = Source()
            source.mutate = change
            with self.assertRaises(ValueError):
                self.watch.poll(source)

    def test_identical_bytes_in_different_epochs_have_distinct_source_bindings(self):
        other = dict(TARGET, processStartUtcTicks=TARGET["processStartUtcTicks"]+1)
        first = self.observe(sample())
        second = c.CombatWatch(other, NONCE, PLAYER).observe(wire(sample()), target=other)
        self.assertEqual(first["frameSha256"], second["frameSha256"])
        self.assertNotEqual(first["sourceIdentitySha256"], second["sourceIdentitySha256"])


if __name__ == "__main__":
    unittest.main()
