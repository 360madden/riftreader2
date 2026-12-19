"""Offline Lua 5.1 tests for the complete Casting + survival startup bundle."""
import json
from pathlib import Path
import unittest

from lupa.lua51 import LuaRuntime
from tests import test_casting_addon as casting


PACKAGE = Path(__file__).resolve().parents[1] / "addon" / "RiftReader2Casting"
NONCE = "0123456789abcdef" * 2


class SurvivalAddonTests(unittest.TestCase):
    def setUp(self):
        self.lua = LuaRuntime(unpack_returned_tuples=True)
        self.g = self.lua.globals()
        self.lua.execute(casting.UI_STUB)
        self.lua.execute("""
            SLASHES={}
            Command.Slash.Register=function(name) SLASHES[name]={}; return SLASHES[name] end
            UIParent.GetLeft=function() return 0 end
            UIParent.GetTop=function() return 0 end
        """)
        self.st = self.lua.table_from({
            "clock": 21, "playerId":"u0000000000000001", "targetId":"u0000000000000002",
            "units":{"u0000000000000001":{"id":"u0000000000000001","health":100,"healthMax":100,
                      "name":"Player", "power":0,"level":45,"calling":"warrior","combat":False,"dead":False},
                     "u0000000000000002":{"id":"u0000000000000002","health":99,"level":40,
                      "relation":"hostile","coordX":2,"coordY":3,"coordZ":4}},
            "abilities":{"A01":{"id":"A01","idNew":"A01","name":"Strike","costPower":20,
                         "target":"u0000000000000002","currentCooldownRemaining":0}},
            "abilityList":{"A01":True}, "legacyAbilities":{}}, recursive=True)
        self.g.Inspect, _ = self.lua.execute(casting.API_FACTORY)(self.st)
        self.g.Event.Combat.Death = self.lua.table()
        self.load_bundle()

    def load_bundle(self, version="0.4.2"):
        self.private = self.lua.table()
        metadata = self.lua.table(identifier="RiftReader2Casting", toc=self.lua.table(Version=version))
        for filename in ("model.lua","ability_reference.lua","survival.lua","main.lua"):
            self.lua.execute((PACKAGE / filename).read_text(encoding="utf-8"), metadata, self.private)
        self.lua.execute("""
            local function rect(frame,x,w)
                frame.GetLeft=function() return x end; frame.GetTop=function() return 120 end
                frame.GetHeight=function() return 40 end; frame.GetWidth=function() return w end
            end
            rect(TEST_FRAMES.RR2CastingSecureButton,300,350)
            rect(TEST_FRAMES.RR2CastingStopButton,660,194)
        """)

    def command(self, msg):
        return self.private.Survival.Command(msg)

    def observe(self, clock):
        self.st.clock = clock
        self.g.TEST_HANDLERS["RR2 casting readout"]()
        wire = self.g.RiftReader2SurvivalWire
        if wire is None:
            return None
        self.assertLessEqual(len(wire.encode()), 8192)
        self.assertTrue(wire.startswith("RR2SURV1|") and wire.endswith("|ENDRR2SURV1"))
        return json.loads(wire[len("RR2SURV1|"):-len("|ENDRR2SURV1")])

    def hazard(self, kind, **event):
        self.g.TEST_HANDLERS["RR2 player hazard " + kind](None, self.lua.table(**event))

    def test_passive_hazard_survives_two_unselected_attackers_and_missing_caster(self):
        from scripts.survival_live import decode_frame

        self.load_bundle(version="0.5.1")
        p, a, b = self.st.playerId, self.st.targetId, "u80000000000000B1"
        self.st.targetId = None
        self.st.listError = True
        self.command("bind " + NONCE)
        baseline = self.observe(22)["combatLatch"]
        self.assertEqual((baseline["schemaVersion"], baseline["playerId"], baseline["boundAt"]), (1, p, 21))
        self.assertTrue(baseline["eventHooksAttached"])
        self.assertFalse(baseline["coverageConfirmed"])
        self.assertTrue(baseline["playerCombatObserved"] and baseline["playerDeadObserved"])
        self.assertFalse(baseline["playerCombat"] or baseline["playerDead"])
        self.hazard("damage", target=p, caster=a, damage=0)
        self.st.clock = 23
        self.st.targetId = a
        self.hazard("dodge", target=p, caster=b)
        self.hazard("damage", target=p, caster=b, damage=15)
        self.st.targetId = None
        self.st.clock = 24
        self.hazard("damage", target=p, damage=2)
        # No HP loss, combat bit or ability configuration in any sampled frame.
        for tick in range(25, 39):
            frame = self.observe(tick)
        self.assertEqual(frame["status"], "observed")
        self.assertNotIn("targetId", frame)
        self.assertNotIn("lastIncoming", frame)
        self.assertEqual(frame["player"]["health"], 100)
        latch = frame["combatLatch"]
        self.assertEqual(latch["attackSequence"], 4)
        self.assertEqual(latch["uncertainSequence"], 0)
        self.assertEqual(latch["lastAttack"], {"kind": "damage", "clock": 24, "damage": 2,
                                                "casterStatus": "unavailable"})
        self.assertEqual(latch["latestAttacker"], {"caster": b, "clock": 23})
        self.assertEqual(latch["previousAttacker"], {"caster": a, "clock": 22})
        wire = self.g.RiftReader2SurvivalWire.encode()
        self.assertEqual(decode_frame(wire, NONCE, p)["frame"]["combatLatch"], latch)

    def test_damage_then_avoidance_preserves_both_exact_callbacks_for_one_publication(self):
        from scripts.physical_combat_watch import CombatWatch
        from scripts.waypoint_defense import incoming_damage
        from tests.test_waypoint_defense import TARGET

        self.g.Event.Combat.Block = self.lua.table()
        self.load_bundle(version="0.5.1")
        p, a = self.st.playerId, self.st.targetId
        self.st.units[a].type = "U7EB7DDD94B39589F"
        self.st.targetId = None
        self.command("bind " + NONCE)
        watch = CombatWatch(TARGET, NONCE, p)

        def publish(at):
            frame = self.observe(at)
            r = watch.observe(self.g.RiftReader2SurvivalWire.encode(), target=TARGET)
            return frame, r

        publish(22)
        for i, kind in enumerate(("miss", "block", "dodge")):
            start = 23+i
            self.st.clock = start
            self.hazard("damage", target=p, caster=a, damage=5)
            self.st.clock += .05
            self.hazard(kind, target=p, caster=a)
            frame, r = publish(start+.1)
            self.assertEqual((r["incomingCount"], r["attackSequence"]), (2, 2*i+2))
            self.assertEqual((r["lastAttack"]["kind"], r["lastAttack"]["clock"]), (kind, start+.05))
            sequence, damage = incoming_damage(frame, r)
            self.assertEqual((sequence, damage["damage"], damage["clock"], damage["caster"]),
                             (2*i+1, 5, start, a))
            frame, r = publish(start+.4)
            self.assertNotIn("precedingDamage", frame["combatLatch"])
            self.assertIsNone(incoming_damage(frame, r))

    def test_earlier_damage_cannot_cross_caster_publication_or_third_callback(self):
        p, a, b = self.st.playerId, self.st.targetId, "u800000000000000B"
        self.st.units[b] = self.lua.table(id=b, level=40, relation="hostile")
        self.command("bind " + NONCE)
        for i, events in enumerate((("damage",), ("miss",), ("damage", "other"),
                                    ("damage", "dodge", "miss"), ("zero", "dodge"))):
            for kind in events:
                self.hazard({"other":"miss", "zero":"damage"}.get(kind, kind),
                            target=p, caster=b if kind=="other" else a, damage=0 if kind=="zero" else 5)
            self.assertNotIn("precedingDamage", self.observe(22+i)["combatLatch"])

    def test_optional_damage_shed_first_cannot_reappear_after_overflow(self):
        p, a = self.st.playerId, self.st.targetId
        self.sweep_fixture()
        # Only the first encoding overflows. The rest must retain the
        # existing ability, counter and latest callback, including on retry.
        self.lua.execute("""
            local ref=(...).AbilityReference
            local original=ref.EncodeJson
            padded=0
            ref.EncodeJson=function(f)
                if f.combatLatch and f.combatLatch.precedingDamage then
                    padded=padded+1
                    return string.rep(" ",8192)..original(f)
                end
                return original(f)
            end
        """, self.private)
        self.hazard("damage", target=p, caster=a, damage=3)
        self.hazard("miss", target=p, caster=a)
        for at in (22, 23):
            frame = self.observe(at)
            latch = frame["combatLatch"]
            self.assertNotIn("precedingDamage", latch)
            self.assertEqual((latch["attackSequence"], latch["lastAttack"]["kind"]), (2, "miss"))
            self.assertEqual(frame["sweepingStrike"]["status"], "learned")
        self.assertEqual(self.g.padded, 1)

    def test_mitigated_attempts_latch_but_unrelated_events_do_not(self):
        p, t = self.st.playerId, self.st.targetId
        self.command("bind " + NONCE)
        self.hazard("damage", target=t, caster=p, damage=15)
        self.hazard("death", target=t)
        self.assertEqual(self.observe(22)["combatLatch"]["attackSequence"], 0)
        for i, kind in enumerate(("miss", "immune", "resist", "dodge", "parry"), 1):
            self.hazard(kind, target=p, caster=t)
            latch = self.observe(22 + i)["combatLatch"]
            self.assertEqual(latch["attackSequence"], i)
            self.assertEqual(latch["lastAttack"]["kind"], kind)
            self.assertEqual(latch["deathSequence"], 0)
        self.hazard("damage", target=p, caster=p)
        latch = self.observe(29)["combatLatch"]
        self.assertEqual(latch["attackSequence"], 6)
        self.assertEqual(latch["latestAttacker"]["caster"], t)
        self.assertNotIn("previousAttacker", latch)

    def test_combat_and_death_edges_remain_after_recovery(self):
        self.command("bind " + NONCE)
        self.observe(22)
        unit = self.st.units[self.st.playerId]
        unit.combat = True
        self.observe(22.125)  # Readout advances before the next 200 ms wire publish.
        unit.combat = False
        self.assertEqual(self.observe(22.5)["combatLatch"]["engagementSequence"], 1)
        unit.combat = True
        self.observe(23)
        self.hazard("death", target=self.st.playerId)
        unit.dead = True
        self.observe(24)
        self.observe(25)
        unit.combat = unit.dead = False
        latch = self.observe(40)["combatLatch"]
        self.assertEqual((latch["deathSequence"], latch["deadSequence"]), (1, 1))
        self.assertEqual((latch["lastDeathClock"], latch["lastDeadClock"]), (23, 24))
        self.assertEqual((latch["engagementSequence"], latch["lastEngagementClock"]), (2, 23))
        self.assertFalse(latch["playerCombat"] or latch["playerDead"])

    def test_missing_detail_and_unassignable_events_are_sticky_uncertainty(self):
        self.command("bind " + NONCE)
        p = self.st.playerId
        self.hazard("damage", caster=self.st.targetId)
        self.hazard("death", target="bad")
        self.st.lookupError = True
        self.hazard("damage", target=p)
        self.st.lookupError = False
        self.st.clockError = True
        self.hazard("miss", target=p)
        self.st.clockError = False
        self.st.units[p].combat = self.st.units[p].dead = None
        latch = self.observe(22)["combatLatch"]
        self.assertFalse(latch["playerCombatObserved"] or latch["playerDeadObserved"])
        self.assertNotIn("playerCombat", latch)
        self.assertNotIn("playerDead", latch)
        self.assertEqual(latch["uncertainSequence"], 5)
        self.st.units[p].combat = self.st.units[p].dead = False
        self.st.playerId = self.st.targetId
        self.hazard("damage", target=self.st.playerId)
        self.st.playerId = p
        latch = self.observe(23)["combatLatch"]
        self.assertEqual(latch["uncertainSequence"], 6)
        self.assertEqual((latch["attackSequence"], latch["deathSequence"]), (0, 0))

    def test_regressed_event_clock_and_failed_bind_identity_cannot_reset_to_clear(self):
        self.command("bind " + NONCE)
        p = self.st.playerId
        self.observe(22)
        self.st.clock = 21.5
        self.hazard("damage", target=p)
        latch = self.observe(23)["combatLatch"]
        self.assertEqual((latch["attackSequence"], latch["uncertainSequence"]), (0, 1))
        self.st.lookupError = True
        self.command("bind " + "d" * 32)
        self.st.lookupError = False
        latch = self.observe(24)["combatLatch"]
        self.assertNotIn("playerId", latch)
        self.assertGreater(latch["uncertainSequence"], 0)
        self.assertFalse(latch["playerCombatObserved"])
        self.assertIsNone(self.observe(20))

    def test_hazard_is_scoped_to_nonce_and_reload(self):
        p = self.st.playerId
        self.hazard("damage", target=p)
        self.assertIsNone(self.observe(22))
        self.command("bind " + NONCE)
        self.hazard("damage", target=p)
        self.command("bind " + NONCE)
        self.assertEqual(self.observe(23)["combatLatch"]["attackSequence"], 1)
        self.command("bind " + "a" * 32)
        frame = self.observe(24)
        self.assertEqual((frame["epoch"], frame["combatLatch"]["attackSequence"]), (2, 0))
        self.hazard("death", target=p)
        self.assertEqual(self.observe(25)["combatLatch"]["deathSequence"], 1)
        self.load_bundle()
        self.assertIsNone(self.observe(26))
        self.command("bind " + "b" * 32)
        frame = self.observe(27)
        self.assertEqual((frame["sessionId"], frame["epoch"], frame["sequence"]), ("b" * 32, 1, 1))
        self.assertEqual((frame["combatLatch"]["boundAt"], frame["combatLatch"]["deathSequence"]), (26, 0))

    def test_missing_or_rejected_hooks_do_not_claim_coverage(self):
        self.g.Event.Combat.Death = None
        self.load_bundle()
        self.command("bind " + NONCE)
        latch = self.observe(22)["combatLatch"]
        self.assertFalse(latch["eventHooksAttached"])
        self.assertFalse(latch["coverageConfirmed"])
        self.g.Event.Combat.Death = self.lua.table()
        self.g.Event.Combat.Block = self.lua.table()
        self.g.Event.Combat.Absorb = self.lua.table()
        self.lua.execute("""
            local attach=Command.Event.Attach
            Command.Event.Attach=function(e,h,label)
                if label=="RR2 player hazard damage" then error("test attachment failure") end
                return attach(e,h,label)
            end
        """)
        self.load_bundle()
        self.command("bind " + "c" * 32)
        self.hazard("block", target=self.st.playerId)
        self.hazard("absorb", target=self.st.playerId)
        latch = self.observe(23)["combatLatch"]
        self.assertEqual(latch["attackSequence"], 2)
        self.assertFalse(latch["eventHooksAttached"])
        self.assertFalse(latch["coverageConfirmed"])

    def outgoing_fixture(self, count=2):
        self.load_bundle(version="0.5.1")
        self.st.targetId = None
        self.st.abilities.A01.name = "Sweeping Strike"
        self.st.abilities.A02 = self.lua.table(id="A02", idNew="A02", name="Unrelated Strike")
        enemies = [f"u8{i:015X}" for i in range(1, count + 1)]
        for uid in enemies:
            self.st.units[uid] = self.lua.table(id=uid, relation="hostile", health=99)
        self.command("bind " + NONCE)
        self.observe(22)
        return enemies

    def hit(self, target, damage=15, ability="A01", **extra):
        self.hazard("damage", caster=self.st.playerId, target=target, damage=damage,
                    abilityNew=ability, **extra)

    def test_outgoing_single_target_and_wire_decoder(self):
        from scripts.survival_live import decode_frame

        a, _ = self.outgoing_fixture()
        self.hit(a)
        self.hit(a, 4)
        frame = self.observe(23)
        latch = frame["combatLatch"]
        self.assertEqual((latch["attackSequence"], latch["outgoingSequence"],
                          latch["outgoingUnavailableSequence"]), (0, 2, 0))
        self.assertEqual(latch["lastOutgoing"], dict(
            sequence=2, clock=22, firstSequence=1, firstClock=22, caster=self.st.playerId,
            target=a, relation="hostile", damage=4, abilityId="A01", abilityName="Sweeping Strike",
            targets={a: True}, distinctTargets=1, targetOverflow=False))
        self.assertNotIn("targetId", frame)
        self.assertNotIn("lastIncoming", frame)
        wire = self.g.RiftReader2SurvivalWire.encode()
        self.assertEqual(decode_frame(wire, NONCE, self.st.playerId)["frame"]["combatLatch"], latch)
        self.assertEqual(self.observe(35)["combatLatch"]["lastOutgoing"], latch["lastOutgoing"])

    def test_outgoing_distinct_targets_and_no_sliding_group(self):
        a, b = self.outgoing_fixture()
        self.hit(a)
        self.st.clock = 22.125
        self.hit(a, 3)
        self.hazard("death", caster=self.st.playerId, target=a)
        self.st.clock = 22.25
        self.hit(b, 9)
        hit = self.observe(22.25)["combatLatch"]["lastOutgoing"]
        self.assertEqual((hit["distinctTargets"], hit["targets"], hit["target"]),
                         (2, {a: True, b: True}, b))
        self.assertEqual((hit["firstClock"], hit["clock"], hit["firstSequence"], hit["sequence"]),
                         (22, 22.25, 1, 3))
        self.st.clock = 22.251
        self.hit(a)
        hit = self.observe(23)["combatLatch"]["lastOutgoing"]
        self.assertEqual((hit["firstSequence"], hit["distinctTargets"], hit["targets"]), (4, 1, {a: True}))

    def test_outgoing_unrelated_damage_starts_its_own_group(self):
        a, b = self.outgoing_fixture()
        self.hit(a)
        self.hit(b, ability="A02")
        hit = self.observe(23)["combatLatch"]["lastOutgoing"]
        self.assertEqual((hit["abilityId"], hit["abilityName"], hit["targets"]),
                         ("A02", "Unrelated Strike", {b: True}))
        self.hit(a)
        self.hit(b, ability="A02")
        self.hit(b)
        hit = self.observe(24)["combatLatch"]["lastOutgoing"]
        self.assertEqual((hit["firstSequence"], hit["sequence"], hit["targets"]), (5, 5, {b: True}))

    def test_outgoing_unverified_ability_never_imputes_the_expected_hit(self):
        a, b = self.outgoing_fixture()
        self.st.abilities.legacy = self.st.abilities.A01
        self.hit(a, ability=None, abilityName="Sweeping Strike")
        self.hit(b, ability="A02", abilityName="Sweeping Strike")
        self.hit(b, ability="bogus", abilityName="Sweeping Strike")
        self.hit(b, ability="A03")
        self.st.abilities.A04 = self.st.abilities.A01
        self.hit(b, ability="A04")
        latch = self.observe(23)["combatLatch"]
        self.assertEqual((latch["outgoingSequence"], latch["outgoingUnavailableSequence"]), (5, 5))
        self.assertNotIn("abilityId", latch["lastOutgoing"])
        self.assertNotIn("abilityName", latch["lastOutgoing"])
        self.assertEqual(latch["lastOutgoing"]["targets"], {b: True})
        self.hazard("damage", caster=self.st.playerId, target=a, damage=7, ability="legacy")
        hit = self.observe(24)["combatLatch"]["lastOutgoing"]
        self.assertEqual((hit["abilityId"], hit["abilityName"], hit["targets"]),
                         ("A01", "Sweeping Strike", {a: True}))

    def test_outgoing_misses_nonplayer_and_unknown_recipients(self):
        a, b = self.outgoing_fixture()
        p = self.st.playerId
        self.hazard("damage", caster=b, target=a, damage=15, abilityNew="A01")
        self.hazard("damage", target=a, damage=9, abilityNew="A01")
        self.hazard("immune", caster=p, target=b, damage=15, abilityNew="A01")
        self.hit(a, 0)
        self.hit(a, -1)
        self.hit(p)
        self.hit(a, float("nan"))
        self.st.units[a].relation = "friendly"
        self.hit(a)
        self.st.units[b].id = a
        self.hit(b)
        self.st.detailError = True
        self.hit(b)
        self.st.detailError = False
        latch = self.observe(23)["combatLatch"]
        self.assertEqual(latch["attackSequence"], 1)  # Self-directed damage remains a hazard.
        self.assertEqual((latch["outgoingSequence"], latch["outgoingUnavailableSequence"]), (0, 4))
        self.assertNotIn("lastOutgoing", latch)

    def test_outgoing_unknown_recipient_breaks_group_and_new_epoch_clears(self):
        a, b = self.outgoing_fixture()
        self.hit(a)
        self.hit("u80000000000000FF")
        self.hit(b)
        latch = self.observe(23)["combatLatch"]
        self.assertEqual((latch["outgoingUnavailableSequence"], latch["outgoingSequence"]), (1, 2))
        self.assertEqual(latch["lastOutgoing"]["targets"], {b: True})
        self.command("bind " + "b" * 32)
        latch = self.observe(24)["combatLatch"]
        self.assertEqual((latch["outgoingUnavailableSequence"], latch["outgoingSequence"]), (0, 0))
        self.assertNotIn("lastOutgoing", latch)

    def test_outgoing_invalid_recipient_and_player_change_fail_closed(self):
        _, b = self.outgoing_fixture()
        self.hit("u0000000000000000")
        self.g.FIXTURE = self.st
        self.lua.execute("""
            local detail=Inspect.Unit.Detail
            Inspect.Unit.Detail=function(id)
                Inspect.Unit.Detail=detail
                FIXTURE.playerId=id
                return detail(id)
            end
        """)
        p = self.st.playerId
        self.hit(b)
        self.st.playerId = p
        latch = self.observe(23)["combatLatch"]
        self.assertEqual(latch["outgoingSequence"], 0)
        self.assertNotIn("lastOutgoing", latch)
        self.assertGreaterEqual(latch["uncertainSequence"], 2)

    def test_outgoing_recipient_budget_is_explicit_and_limited_to_group(self):
        enemies = self.outgoing_fixture(12)
        for enemy in enemies:
            self.hit(enemy)
        hit = self.observe(23)["combatLatch"]["lastOutgoing"]
        self.assertEqual((hit["distinctTargets"], hit["targets"]), (8, dict.fromkeys(enemies[:8], True)))
        self.assertEqual((hit["target"], hit["sequence"], hit["targetOverflow"]), (enemies[-1], 12, True))
        self.hit(enemies[-1])
        hit = self.observe(24)["combatLatch"]["lastOutgoing"]
        self.assertEqual(hit["distinctTargets"], 1)
        self.assertFalse(hit["targetOverflow"])

    def test_outgoing_pressure_keeps_incoming_and_target_overflow_within_wire_cap(self):
        enemies = self.outgoing_fixture(12)
        p, t = self.st.playerId, enemies[0]
        self.st.targetId = t
        self.hazard("damage", caster=t, target=p, damage=3)
        for enemy in enemies:
            self.hit(enemy)
        # Force the existing catalog and positive-event budget to shed detail.
        long_name = '"' * 128
        damage = self.g.TEST_HANDLERS["RR2 casting damage"]
        for i in range(8):
            key = "A" + str(i).zfill(127)
            self.st.abilityList[key] = True
            self.st.abilities[key] = self.lua.table(id=key, idNew=key, name=long_name)
            damage(None, self.lua.table(caster=p, target=t, damage=1, abilityNew=key, ability=long_name))
        damage(None, self.lua.table(caster=t, target=p, damage=3, abilityNew=key, ability=long_name))
        frame = self.observe(23)
        self.assertEqual(frame["status"], "observed")
        self.assertLess(len(frame["positiveEvents"]), 8)
        self.assertNotIn("sweepingStrike", frame)
        self.assertEqual(frame["lastIncoming"]["damage"], 3)
        latch = frame["combatLatch"]
        self.assertEqual((latch["attackSequence"], latch["outgoingSequence"]), (1, 12))
        self.assertTrue(latch["lastOutgoing"]["targetOverflow"])

    def sweep_fixture(self):
        self.st.targetId = None
        self.st.units[self.st.playerId].power = 45
        for i in range(2, 10):
            key = f"A{i:02}"
            self.st.abilityList[key] = True
            self.st.abilities[key] = self.lua.table(id=key, name="Other")
        key = "A1234567890ABCDE0"
        detail = self.lua.table(idNew=key, name="Sweeping Strike", costPower=20,
                                currentCooldownRemaining=0, currentCooldownExpired=True,
                                currentCooldownPaused=False, passive=False, outOfRange=False,
                                unusable=False)
        self.st.abilityList[key] = True
        self.st.abilities[key] = detail
        self.command("bind " + NONCE)
        return detail

    def test_sweep_observed_beyond_catalog_page_without_selection_or_setup(self):
        detail = self.sweep_fixture()
        frame = self.observe(22)
        sample = frame["sweepingStrike"]
        self.assertNotIn(detail.idNew, frame["catalog"]["entries"])
        self.assertNotIn("targetId", frame)
        self.assertNotIn("lookupId", frame["ability"])
        self.assertEqual((sample["status"], sample["abilityId"], sample["abilityName"]),
                         ("learned", detail.idNew, "Sweeping Strike"))
        self.assertEqual(sample["readiness"], "candidate")
        self.assertEqual((sample["catalogAt"], sample["sampledAt"]), (22, 22))
        detail.currentCooldownRemaining = 2.5
        detail.currentCooldownExpired = False
        sample = self.observe(22.25)["sweepingStrike"]
        self.assertEqual((sample["catalogAt"], sample["sampledAt"]), (22, 22.25))
        self.assertEqual((sample["readiness"], sample["currentCooldownRemaining"]), ("blocked", 2.5))
        self.assertEqual(frame["combatLatch"]["outgoingSequence"], 0)

    def test_sweep_no_missing_flag_or_invalid_value_implies_readiness(self):
        detail = self.sweep_fixture()
        for index, key in enumerate(("outOfRange", "passive", "unusable", "currentCooldownPaused",
                                     "currentCooldownExpired", "currentCooldownRemaining", "costPower")):
            old = detail[key]
            detail[key] = None
            sample = self.observe(22 + index)["sweepingStrike"]
            self.assertNotIn(key, sample)
            self.assertEqual(sample["readiness"], "unknown")
            detail[key] = old
        detail.currentCooldownRemaining = float("nan")
        self.assertEqual(self.observe(29)["sweepingStrike"]["readiness"], "unknown")
        detail.currentCooldownRemaining = 0
        self.st.units[self.st.playerId].power = None
        self.assertEqual(self.observe(30)["sweepingStrike"]["readiness"], "unknown")
        self.st.units[self.st.playerId].power = 19
        self.assertEqual(self.observe(31)["sweepingStrike"]["readiness"], "blocked")

    def test_sweep_missing_ambiguous_incomplete_or_changed_catalog(self):
        self.command("bind " + NONCE)
        self.assertEqual(self.observe(22)["sweepingStrike"]["status"], "absent")
        detail = self.sweep_fixture()
        self.st.abilities.A01.name = "Sweeping Strike"
        sample = self.observe(24)["sweepingStrike"]
        self.assertEqual(sample["status"], "ambiguous")
        self.assertNotIn("abilityId", sample)
        self.st.abilities.A01.name = None
        self.assertEqual(self.observe(26)["sweepingStrike"]["status"], "unavailable")
        self.st.abilities.A01.name = "Other"
        self.assertEqual(self.observe(28)["sweepingStrike"]["status"], "learned")
        self.st.abilityList[detail.idNew] = None
        self.assertEqual(self.observe(28.5)["sweepingStrike"]["status"], "unavailable")

    def test_sweep_mismatched_identity_and_missing_detail(self):
        detail = self.sweep_fixture()
        key = detail.idNew
        detail.idNew = "A777"
        self.assertEqual(self.observe(22)["sweepingStrike"]["status"], "unavailable")
        detail.idNew, detail.name = key, "Another Strike"
        self.assertEqual(self.observe(22.25)["sweepingStrike"]["status"], "unavailable")
        detail.name = "Sweeping Strike"
        self.st.abilityError = True
        self.assertEqual(self.observe(22.5)["sweepingStrike"]["status"], "unavailable")

    def test_sparse_bools_are_unknown_and_separate_from_real_failures(self):
        detail = self.sweep_fixture()
        unit = self.st.units[self.st.playerId]
        unit.combat = unit.dead = None
        detail.currentCooldownRemaining = detail.currentCooldownExpired = None
        detail.currentCooldownPaused = detail.passive = detail.unusable = detail.outOfRange = None
        frame = self.observe(23)
        sample = frame["sweepingStrike"]
        self.assertEqual((sample["status"], sample["readiness"], sample["castStatus"]),
                         ("learned", "unknown", "idle"))
        self.assertEqual((sample["costPower"], sample["power"]), (20, 45))
        self.assertFalse(sample["detailMalformed"])
        latch = frame["combatLatch"]
        self.assertEqual((latch["sparseSequence"], latch["failureSequence"], latch["uncertainSequence"]),
                         (1, 0, 1))
        self.assertFalse(latch["playerCombatObserved"] or latch["playerDeadObserved"])
        self.assertFalse(latch["coverageConfirmed"])
        self.hazard("damage", caster=self.st.targetId)  # Recipient missing.
        self.observe(23.125)
        latch = self.observe(24)["combatLatch"]
        self.assertEqual((latch["sparseSequence"], latch["failureSequence"], latch["uncertainSequence"]),
                         (3, 1, 4))
        unit.combat, unit.dead = True, False
        latch = self.observe(25)["combatLatch"]
        self.assertEqual((latch["failureSequence"], latch["sparseSequence"]), (1, 3))
        self.assertEqual(latch["engagementSequence"], 1)
        self.command("bind " + "a" * 32)
        latch = self.observe(26)["combatLatch"]
        self.assertEqual((latch["sparseSequence"], latch["failureSequence"]), (0, 0))

    def test_sparse_invalid_player_fields_and_failed_reads_stay_failures(self):
        self.sweep_fixture()
        unit = self.st.units[self.st.playerId]
        unit.dead = None
        for clock, value in enumerate((self.lua.table(), "false", 0), 23):
            unit.combat = value
            latch = self.observe(clock)["combatLatch"]
            self.assertEqual(latch["sparseSequence"], 0)
            self.assertEqual(latch["failureSequence"], clock - 22)
        unit.combat = None
        unit.health = 0
        latch = self.observe(26)["combatLatch"]
        self.assertEqual((latch["sparseSequence"], latch["failureSequence"]), (0, 4))
        self.st.detailError = True
        latch = self.observe(27)["combatLatch"]
        self.assertEqual(latch["sparseSequence"], 0)
        self.assertGreater(latch["failureSequence"], 4)
        self.assertEqual(latch["failureSequence"], latch["uncertainSequence"])

    def test_unselected_hostile_caster_evidence_and_zero_damage(self):
        p, selected = self.st.playerId, self.st.targetId
        self.command("bind " + NONCE)
        caster = "u800000006A046527"
        self.st.units[caster] = self.lua.table(id=caster, relation="hostile", level=13,
                                               type="U7EB7DDD94B39589F")
        self.hazard("damage", caster=caster, target=p, damage=0)
        frame = self.observe(22)
        self.assertEqual(frame["targetId"], selected)
        attack = frame["combatLatch"]["lastAttack"]
        self.assertEqual((attack["caster"], attack["casterStatus"], attack["damage"]),
                         (caster, "observed", 0))
        self.assertEqual((attack["casterRelation"], attack["casterLevel"], attack["casterType"]),
                         ("hostile", 13, "U7EB7DDD94B39589F"))
        self.assertNotIn("casterPlayer", attack)
        self.st.units[caster].player = False
        self.hazard("damage", caster=caster, target=p, damage=4)
        attack = self.observe(23)["combatLatch"]["lastAttack"]
        self.assertIs(attack["casterPlayer"], False)
        self.assertEqual(attack["damage"], 4)
        self.st.units[caster].player = True
        self.hazard("dodge", caster=caster, target=p)
        attack = self.observe(24)["combatLatch"]["lastAttack"]
        self.assertIs(attack["casterPlayer"], True)
        self.assertNotIn("damage", attack)

    def test_ambiguous_or_missing_caster_detail_does_not_erase_hazard(self):
        self.command("bind " + NONCE)
        p, t = self.st.playerId, self.st.targetId
        self.st.units[t].id = p
        self.hazard("damage", target=p, caster=t, damage=2)
        first = self.observe(22)["combatLatch"]
        self.assertEqual((first["attackSequence"], first["failureSequence"]), (1, 1))
        self.assertEqual(first["lastAttack"]["casterStatus"], "malformed")
        self.assertNotIn("casterRelation", first["lastAttack"])
        self.st.units[t] = None
        self.hazard("damage", target=p, caster=t, damage=8)
        second = self.observe(23)["combatLatch"]
        self.assertEqual((second["attackSequence"], second["failureSequence"]), (2, 1))
        self.assertEqual(second["lastAttack"]["casterStatus"], "unavailable")
        self.assertNotIn("casterPlayer", second["lastAttack"])

    def test_sweep_cast_status_and_malformed_flags(self):
        detail = self.sweep_fixture()
        self.st.cast = self.lua.table(ability="A01")
        active = self.observe(23)["sweepingStrike"]
        self.assertEqual((active["castStatus"], active["readiness"]), ("active", "blocked"))
        self.st.cast = None
        self.st.castError = True
        missing = self.observe(24)["sweepingStrike"]
        self.assertEqual((missing["castStatus"], missing["readiness"]), ("unavailable", "unknown"))
        self.st.castError = False
        for i, (key, value) in enumerate((("passive", "false"), ("costPower", float("nan")),
                                          ("currentCooldownRemaining", -1), ("positioned", {})), 25):
            old = detail[key]
            detail[key] = value
            sample = self.observe(i)["sweepingStrike"]
            self.assertTrue(sample["detailMalformed"])
            self.assertEqual(sample["readiness"], "unknown")
            self.assertNotIn(key, sample)
            detail[key] = old
        detail.autoattack = True
        self.assertEqual(self.observe(30)["sweepingStrike"]["readiness"], "blocked")

    def test_no_implicit_bind_or_cast_and_shared_secure_mapping(self):
        self.assertIsNone(self.observe(22))
        self.assertFalse(self.command("select A01")[0])
        self.assertFalse(self.command("bind bad")[0])
        self.g.SLASHES.rr2surv[1][1]("bind " + NONCE)
        self.assertTrue(self.command("select A01")[0])
        self.assertFalse(self.command("select not-learned")[0])
        self.assertFalse(self.command("cast A01")[0])
        snap = self.observe(23)
        self.assertEqual((snap["status"],snap["sessionId"],snap["epoch"],snap["sequence"]),
                         ("observed",NONCE,1,1))
        self.assertEqual(snap["player"]["power"],0)
        self.assertIs(snap["player"]["dead"],False)
        self.assertEqual((snap["target"]["level"],snap["target"]["relation"],snap["target"]["coordX"]),
                         (40,"hostile",2))
        self.assertEqual(snap["ability"]["lookupId"],"A01")
        self.assertEqual(snap["catalog"]["entries"],{"A01":"Strike"})
        self.assertEqual(snap["cast"]["status"],"idle")
        self.assertEqual(snap["readiness"]["reason"],"insufficient-or-unknown-power")
        self.assertEqual(snap["controls"]["cast"]["macro"],"cast Strike")
        self.assertTrue(snap["controls"]["cast"]["uniqueLearnedName"])
        self.assertTrue(snap["controls"]["stop"]["mapped"])
        self.assertEqual(snap["controls"]["cast"]["left"],300)
        self.assertEqual(snap["controls"]["cast"]["width"],350)

    def test_eight_retained_frames_epoch_reset_and_clock_regression(self):
        self.command("bind " + NONCE)
        for i in range(12):
            self.observe(22+i)
        sequences = set()
        for wire in self.g.RiftReader2SurvivalFrames.values():
            sequences.add(json.loads(wire[9:-12])["sequence"])
        self.assertEqual(sequences,set(range(5,13)))
        self.assertEqual(self.observe(34)["sequence"],13)
        self.command("bind " + "a"*32)
        self.assertEqual((self.observe(35)["epoch"],self.observe(35)["sequence"]),(2,1))
        self.assertIsNone(self.observe(20))
        self.assertFalse(self.command("select A01")[0])

    def test_target_absence_and_field_availability(self):
        self.st.targetId = None
        self.st.units[self.st.playerId].power = None
        self.st.units[self.st.playerId].dead = None
        self.st.castError = True
        self.command("bind " + NONCE)
        s = self.observe(24)
        self.assertEqual(s["status"],"observed")
        self.assertNotIn("targetId",s)
        self.assertNotIn("dead",s["player"])
        self.assertNotIn("power",s["player"])
        self.assertEqual((s["readiness"]["reason"],s["cast"]["status"]),("no-target","unavailable"))
        self.st.lookupError=True
        self.assertEqual(self.observe(25)["status"],"unavailable")

    def test_catalog_pages_and_ambiguous_macro_names(self):
        for i in range(2,13):
            key=f"A{i:02}"
            self.st.abilityList[key]=True
            self.st.abilities[key]=self.lua.table(id=key,name="Strike" if i==2 else key)
        self.command("bind " + NONCE)
        self.command("select A01")
        first=self.observe(22)
        self.assertFalse(first["controls"]["cast"]["uniqueLearnedName"])
        self.assertEqual((first["catalog"]["count"],first["catalog"]["pages"]), (12,2))
        self.assertFalse(self.command("page 3")[0])
        self.assertTrue(self.command("page 2")[0])
        second=self.observe(23)
        self.assertEqual(len(second["catalog"]["entries"]),4)
        self.assertFalse(first["catalog"]["entries"].keys() & second["catalog"]["entries"].keys())
        self.st.secure=True
        self.assertFalse(self.command("select A02")[0])
        self.command("clear")
        self.assertIsNone(self.observe(24))

    def test_prepared_slots_work_without_remapping_in_combat(self):
        self.st.abilityList.A02=True
        self.st.abilities.A02=self.lua.table(id="A02",idNew="A02",name="Followup",
                                              target=self.st.targetId,costPower=0)
        self.command("bind "+NONCE)
        self.assertTrue(self.command("slot 1 A01")[0])
        self.assertTrue(self.command("slot 2 A02")[0])
        self.assertFalse(self.command("slot 3 A02")[0])
        self.st.secure=True
        self.assertFalse(self.command("slot 2 clear")[0])
        snap=self.observe(22)
        actions=snap["controls"]["actions"]
        self.assertEqual(set(actions),{"A01","A02"})
        self.assertNotIn("lookupId",snap["ability"])
        self.assertEqual(actions["A02"]["readiness"]["status"],"ready")
        self.assertEqual(actions["A01"]["readiness"]["reason"],"insufficient-or-unknown-power")
        self.assertEqual(self.g.TEST_MACROS.RR2SurvivalSlot2,"cast Followup\nstopattack")
        self.assertEqual(snap["controls"]["cancel"]["effectQualification"],"unverified")
        self.g.TEST_HANDLERS["RR2 casting damage"](None,self.lua.table(caster=self.st.playerId,
            target=self.st.targetId,abilityNew="A02",damage=7))
        event=self.observe(23)["lastEvent"]
        self.assertEqual((event["normalizedAbilityId"],event["target"],event["damage"]),("A02",self.st.targetId,7))
        self.st.secure=False
        self.assertTrue(self.command("slot 2 clear")[0])
        self.assertNotIn("A02",self.observe(24)["controls"]["actions"])

    def test_exact_self_effect_and_selected_incoming_have_independent_receipts(self):
        p, t = self.st.playerId, self.st.targetId
        self.st.abilityList.A02=True
        self.st.abilities.A02=self.lua.table(id="A02", idNew="A02", name="Self Heal",
                                             target=p, costPower=0)
        self.command("bind "+NONCE)
        self.command("slot 1 A02")
        self.command("select A02")
        frame=self.observe(22)
        slot=frame["controls"]["actions"]["A02"]
        self.assertEqual((slot["readiness"]["status"],slot["ability"]["target"]),("ready",p))
        self.assertEqual(frame["readiness"]["reason"],"ability-target-mismatch")
        self.assertEqual(frame["eventScope"],"selected-or-self/1")
        heal=self.g.TEST_HANDLERS["RR2 casting heal"]
        hit=self.g.TEST_HANDLERS["RR2 casting damage"]
        heal(None,self.lua.table(caster=p,target=p,abilityNew="A02",heal=9))
        hit(None,self.lua.table(caster="u0000000000000003",target=p,damage=12))
        hit(None,self.lua.table(caster=t,target=p,damage=0))
        hit(None,self.lua.table(caster=t,target=p,damage=13))
        frame=self.observe(22.5)
        self.assertEqual(frame["lastEvent"]["selectedTargetId"],t)
        self.assertEqual((frame["lastEvent"]["target"],frame["lastEvent"]["heal"]),(p,9))
        self.assertEqual((frame["lastIncoming"]["sequence"],frame["lastIncoming"]["caster"],
                          frame["lastIncoming"]["target"],frame["lastIncoming"]["damage"]),(1,t,p,13))
        self.st.targetId=None
        changed=self.observe(23)
        self.assertNotIn("lastIncoming",changed)
        self.assertNotIn("lastEvent",changed)
        self.assertEqual(changed["controls"]["actions"]["A02"]["readiness"]["status"],"ready")
        self.st.targetId=t
        expired=self.observe(24.25)
        self.assertNotIn("lastIncoming",expired)
        self.assertNotIn("lastEvent",expired)

    def test_effective_outcome_survives_later_immunity_for_five_seconds(self):
        p,t=self.st.playerId,self.st.targetId
        self.command("bind "+NONCE)
        self.observe(22)
        hit=self.g.TEST_HANDLERS["RR2 casting damage"]
        heal=self.g.TEST_HANDLERS["RR2 casting heal"]
        immune=self.g.TEST_HANDLERS["RR2 casting immune"]
        hit(None,self.lua.table(caster=p,target=t,abilityNew="A01",damage=42))
        immune(None,self.lua.table(caster=p,target=t,abilityNew="A01",damage=42))
        frame=self.observe(22.5)
        self.assertEqual(frame["positiveEventScope"], "last-effective-damage-or-heal/1")
        self.assertEqual((frame["lastEvent"]["kind"],frame["lastEvent"]["sequence"]),("immune",2))
        self.assertEqual((frame["lastPositiveEvent"]["kind"],frame["lastPositiveEvent"]["sequence"],
                          frame["lastPositiveEvent"]["damage"]),("damage",1,42))
        heal(None,self.lua.table(caster=p,target=p,abilityNew="A02",heal=0,overheal=100))
        old=self.observe(27)
        self.assertNotIn("lastEvent",old)
        self.assertEqual(old["lastPositiveEvent"]["normalizedAbilityId"],"A01")
        self.assertNotIn("lastPositiveEvent",self.observe(27.25))
        heal(None,self.lua.table(caster=p,target=p,abilityNew="A02",heal=15))
        self.assertEqual(self.observe(28)["lastPositiveEvent"]["target"],p)
        self.st.targetId=None
        self.assertNotIn("lastPositiveEvent",self.observe(29))

    def test_exact_death_persists_after_selection_clear_and_resets_with_session(self):
        p,t=self.st.playerId,self.st.targetId
        self.command("bind "+NONCE)
        self.observe(22)
        death=self.g.TEST_HANDLERS["RR2 casting death"]
        death(None,self.lua.table(target=t,targetName="Hostile"))
        self.st.targetId=None
        frame=self.observe(22.5)
        self.assertEqual(frame["deathScope"],"exact-unit-death/1")
        self.assertEqual((frame["lastDeath"]["sequence"],frame["lastDeath"]["target"],
                          frame["lastDeath"]["targetName"]),(1,t,"Hostile"))
        self.assertNotIn("caster",frame["lastDeath"])
        self.st.clock=23
        death(None,self.lua.table(caster=p,target=t,casterName="Player",targetName="Hostile"))
        killed=self.observe(23.25)["lastDeath"]
        self.assertEqual((killed["sequence"],killed["caster"],killed["target"]),(2,p,t))
        self.assertNotIn("lastDeath",self.observe(28.25))
        self.command("bind "+"a"*32)
        self.assertNotIn("lastDeath",self.observe(29))

    def test_death_rejects_invalid_target_and_regressing_clock(self):
        p,t=self.st.playerId,self.st.targetId
        self.command("bind "+NONCE)
        death=self.g.TEST_HANDLERS["RR2 casting death"]
        death(None,self.lua.table(caster=p))
        self.assertNotIn("lastDeath",self.observe(22))
        self.st.clock=23
        death(None,self.lua.table(caster=p,target=t))
        self.st.clock=22.5
        death(None,self.lua.table(caster=p,target="u0000000000000003"))
        frame=self.observe(23.25)
        self.assertEqual((frame["lastDeath"]["sequence"],frame["lastDeath"]["target"]),(1,t))

    def test_later_different_proc_preserves_exact_ability_receipt(self):
        p,t=self.st.playerId,self.st.targetId
        self.command("bind "+NONCE)
        self.observe(22)
        hit=self.g.TEST_HANDLERS["RR2 casting damage"]
        hit(None,self.lua.table(caster=p,target=t,abilityNew="A01",damage=100))
        hit(None,self.lua.table(caster=p,target=t,abilityNew="A02",damage=212))
        frame=self.observe(22.5)
        self.assertEqual(frame["positiveEventsScope"],"per-ability/1")
        self.assertEqual(frame["lastPositiveEvent"]["normalizedAbilityId"],"A02")
        self.assertEqual(frame["positiveEvents"]["A01"]["abilityName"],"Strike")
        self.assertEqual(frame["positiveEvents"]["A01"]["damage"],100)
        self.assertEqual(frame["positiveEvents"]["A02"]["damage"],212)
        for n in range(3,10):
            hit(None,self.lua.table(caster=p,target=t,abilityNew=f"A{n:02}",damage=n))
        self.assertEqual(set(self.observe(23)["positiveEvents"]),{f"A{n:02}" for n in range(2,10)})
        self.st.targetId=None
        self.assertFalse(self.observe(24)["positiveEvents"])
        self.st.targetId=t
        self.assertFalse(self.observe(28)["positiveEvents"])

    def test_batch_setup_validates_prepares_and_rolls_back_slots(self):
        new="a"*32
        self.st.abilityList.A02=True
        self.st.abilities.A02=self.lua.table(id="A02",idNew="A02",name="Heal",target=self.st.playerId)
        self.assertTrue(self.command("setup "+NONCE+" A01,A02")[0])
        first=self.observe(22)
        self.assertEqual(set(first["controls"]["actions"]),{"A01","A02"})
        self.assertEqual(first["sessionId"],NONCE)
        self.assertTrue(self.command("setup "+new+" A02")[0])
        second=self.observe(23)
        self.assertEqual(set(second["controls"]["actions"]),{"A02"})
        self.assertEqual((second["sessionId"],second["epoch"],second["controls"]["actions"]["A02"]["slot"]),(new,2,1))
        for invalid in ("A02,A02","A01,","A01,,A02","A03"):
            self.assertFalse(self.command("setup "+NONCE+" "+invalid)[0])
            self.assertIsNone(self.observe(24))
        self.st.abilities.A02.passive=True
        self.assertFalse(self.command("setup "+NONCE+" A01,A02")[0])
        self.assertIsNone(self.observe(25))
        self.assertTrue(self.command("bind "+NONCE)[0])
        self.assertFalse(self.observe(26)["controls"]["actions"])
        self.st.secure=True
        self.assertFalse(self.command("setup "+new+" A01")[0])
        self.assertIsNone(self.observe(27))
        self.assertFalse(self.command("bind "+new)[0])
        self.st.secure=False
        self.assertTrue(self.command("setup "+new+" A01")[0])
        self.assertEqual(set(self.observe(28)["controls"]["actions"]),{"A01"})

    def setup_toolbar(self, count):
        ids=[f"A{i:02}" for i in range(1,count+1)]
        for i,key in enumerate(ids,1):
            self.st.abilityList[key]=True
            self.st.abilities[key]=self.lua.table(id=key,idNew=key,name=f"Ability {i}",
                target=self.st.targetId,costPower=0 if i==1 else 20)
        self.assertTrue(self.command("setup "+NONCE+" "+",".join(ids))[0])
        # Read the real anchor hierarchy through RIFT's geometry accessors.
        self.lua.execute("""
            local function geometry(f)
                f.GetLeft=function(self) return self.SetPointValue[2]:GetLeft()+self.SetPointValue[4] end
                f.GetTop=function(self) return self.SetPointValue[2]:GetTop()+self.SetPointValue[5] end
                f.GetWidth=function(self) return self.SetWidthValue[1] end
                f.GetHeight=function(self) return self.SetHeightValue[1] end
            end
            geometry(TEST_FRAMES.RR2SurvivalToolbar)
            geometry(TEST_FRAMES.RR2SurvivalCancel)
            for i=1,8 do
                local f=TEST_FRAMES["RR2SurvivalSlot"..i]
                if f then geometry(f) end
            end
        """)
        return self.g.TEST_FRAMES.RR2SurvivalToolbar

    def test_toolbar_packs_two_or_eight_actions_with_a_stable_stop_and_readable_status(self):
        for count in (2,8):
            bar=self.setup_toolbar(count)
            controls=self.observe(21+count)["controls"]
            actions=controls["actions"]
            self.assertEqual((bar.SetWidthValue[1],bar.SetHeightValue[1]),(248,44+50*count))
            self.assertEqual((controls["cancel"]["left"],controls["cancel"]["top"]),(232,272))
            self.assertEqual(controls["cancel"]["macro"],"stopcasting\nstopattack")
            for i in range(1,count+1):
                action=actions[f"A{i:02}"]
                self.assertEqual((action["left"],action["top"],action["width"],action["height"]),
                                 (76,314+(i-1)*50,240,48))
                self.assertTrue(action["mapped"])
                status=self.g.TEST_FRAMES[f"RR2SurvivalSlot{i}Status"]
                self.assertEqual(status.SetTextValue[1],"Ready" if i==1 else "Blocked")
            self.assertGreaterEqual(self.g.TEST_FRAMES.RR2SurvivalSlot1Label.SetFontSizeValue[1],20)
        self.command("slot 2 clear")
        compact=self.observe(32)["controls"]
        self.assertEqual(compact["actions"]["A03"]["top"],364)
        self.assertEqual(compact["cancel"]["top"],272)

    def test_toolbar_drag_persists_and_resize_waits_for_combat_unlock(self):
        bar=self.setup_toolbar(8)
        self.lua.execute("TEST_MOUSE={x=82,y=275,Left=true}")
        self.g.TEST_HANDLERS["RR2 casting drag start survival"]()
        self.lua.execute("TEST_MOUSE={x=1700,y=890,Left=true}")
        self.g.TEST_HANDLERS["RR2 casting drag move survival"]()
        self.g.TEST_HANDLERS["RR2 casting drag end survival"]()
        self.assertEqual((bar.SetPointValue[4],bar.SetPointValue[5]),(1672,636))
        self.g.TEST_HANDLERS["RR2 casting saved evidence"](None,"RiftReader2Casting")
        saved=self.g.RiftReader2CastingEvidence.survivalToolbarPosition
        self.assertEqual((saved.x,saved.y),(1672,636))
        self.st.units[self.st.playerId].combat=True
        self.lua.execute("TEST_VIEWPORT={width=320,height=450}")
        self.assertFalse(self.command("slot 1 clear")[0])
        self.assertFalse(self.observe(22)["controls"]["actions"]["A01"]["mapped"])
        self.assertEqual((bar.SetPointValue[4],bar.SetPointValue[5]),(1672,636))
        self.st.units[self.st.playerId].combat=False
        self.st.secure=True
        self.lua.execute("TEST_VIEWPORT={width=320,height=450}; TEST_MOUSE={x=100,y=30,Left=true}")
        self.g.TEST_HANDLERS["RR2 casting drag start survival"]()
        self.g.TEST_HANDLERS["RR2 casting drag move survival"]()
        locked=self.observe(23)["controls"]
        self.assertFalse(locked["cancel"]["mapped"])
        self.assertFalse(locked["actions"]["A08"]["mapped"])
        self.assertEqual((bar.SetPointValue[4],bar.SetPointValue[5]),(1672,636))
        self.st.secure=False
        clamped=self.observe(24)["controls"]
        self.assertEqual((bar.SetPointValue[4],bar.SetPointValue[5]),(72,6))
        self.assertTrue(clamped["cancel"]["mapped"])
        self.assertTrue(clamped["actions"]["A08"]["mapped"])
        self.assertLessEqual(clamped["actions"]["A08"]["top"]+48,450)

    def test_toolbar_restores_only_position_and_refuses_an_oversized_profile(self):
        self.lua.execute("RiftReader2CastingEvidence={survivalToolbarPosition={x=110,y=90}}")
        self.g.TEST_HANDLERS["RR2 casting saved evidence"](None,"RiftReader2Casting")
        bar=self.setup_toolbar(2)
        self.assertEqual((bar.SetPointValue[4],bar.SetPointValue[5]),(110,90))
        self.lua.execute("TEST_VIEWPORT={width=280,height=100}")
        self.assertFalse(self.command("setup "+NONCE+" A01,A02")[0])
        self.assertIsNone(self.observe(22))
        self.assertFalse(bar.SetVisibleValue[1])

    def test_toolbar_decorations_cannot_interrupt_producer_and_stale_readiness_expires(self):
        self.setup_toolbar(2)
        self.assertEqual(self.observe(22)["controls"]["actions"]["A01"]["readiness"]["status"],"ready")
        self.lua.execute('TEST_FRAMES.RR2SurvivalSlot1Status.SetText=function() error("restricted") end')
        self.st.abilities.A01.unusable=True
        self.assertEqual(self.observe(23)["controls"]["actions"]["A01"]["readiness"]["status"],"blocked")
        self.command("clear")
        self.assertIsNone(self.observe(25))
        self.assertEqual(self.g.TEST_FRAMES.RR2SurvivalSlot2Status.SetTextValue[1],"Unknown")


if __name__ == "__main__":
    unittest.main()
