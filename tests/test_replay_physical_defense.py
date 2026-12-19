"""Manufacture stopped DefenseWindow artifacts entirely from synthetic packets."""
from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scripts import replay_physical_defense as replay
from tests import test_waypoint_defense as data


class ReplayTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.source = data.DefenseTests()
        self.source.sparse_setup()
        self.rows = []
        self.doc = dict(target=deepcopy(data.TARGET), playerId=data.PLAYER, defenseEnabled=True,
                        releasedAtMonotonic=None, stopped=False, hazardous=False, failure=None,
                        inputs=[], actions=[], hit=None, automaticResume=False)
        self.receipt(idle=True)
        self.push()
        self.push()

    def receipt(self, *, idle=False, sent=False):
        s = self.source
        stamp = lambda dt: s.utc(dt).isoformat()
        r = s.native(sent)
        r.update(reviewTicks=replay.ticks(data.UTC.isoformat()), reviewedInputTick=100,
                 owner=dict(processId=91, processStartUtcTicks=replay.ticks(data.UTC.isoformat())-100),
                 stopFile=r"C:\mock\owner.stop", reason=None, attackTicks=s.attack_ticks if sent else None,
                 insertedAtUtc=stamp(.105) if sent else None, releasedAtUtc=stamp(.145) if sent else None,
                 releasedInputTick=115 if sent else None,
                 releaseFallback="not-needed-foreground" if sent else None)
        if idle:
            r.update(operation="idle-check", combat=False)
        self.doc["inputs"].append(dict(receipt=r, elapsedSeconds=.07 if sent else .08))
        return r

    def log(self, decision, dt=0.):
        self.doc["actions"].append(dict(sequence=self.source.sequence,
                                        now=self.source.clock+dt, **decision))

    def push(self, *, attack=False, hit=False, tail=False, pending_loss=False):
        s = self.source
        s.clock += .25
        s.sequence += 1
        t = s.clock
        if attack:
            self.doc["hazardous"] = True
            s.attacks.append((data.A, t-.1))
        f = data.sample(s.sequence, t, attacks=s.attacks)
        f["player"].update(combat=bool(s.attacks) and not pending_loss, power=40)
        if s.attacks:
            f["combatLatch"].update(playerCombat=True, engagementSequence=1,
                                     lastEngagementClock=s.attacks[0][1])
        if hit:
            f["combatLatch"].update(outgoingSequence=2, lastOutgoing=dict(
                caster=data.PLAYER, target=data.B, relation="hostile", damage=4,
                abilityId=s.ability, abilityName="Sweeping Strike", targets={data.A: True, data.B: True},
                distinctTargets=2, targetOverflow=False, firstSequence=1, sequence=2,
                firstClock=t-.05, clock=t-.04))
        s.omit_flags(f)
        raw = data.wire(f).split(b"\0")[0]
        report = s.w.observe(raw, target=data.TARGET)
        self.rows.append(dict(schema="rr2.physical-survival-wire/1", target=deepcopy(data.TARGET),
            playerId=data.PLAYER, sessionId=data.NONCE, sequence=s.sequence, epoch=f["epoch"],
            frameTime=t, startedAt=t-.02, sampledAt=t, baseline=s.sequence == 1,
            telemetryReady=s.sequence != 1, wire=raw.decode(), wireSha256=replay.digest(raw),
            frameSha256=report["frameSha256"], STOP=True, focusChanged=False,
            inputSent=False, executionEligible=False, acquisition=dict(
                hostReadStartedUtc=s.utc(-.015).isoformat(), hostReadCompletedUtc=s.utc(-.005).isoformat(),
                selectedSequence=s.sequence, scans=1, matchingBands=1, matchingGenerations=2,
                scope=dict(bytesPerScan=200, mode="discovered", bandBytes=replay.source.BAND,
                           discoveredBands=1, readableBands=1), elapsedMilliseconds=10.,
                utcTimingScope="host-read-window-not-lua-production-time")))
        if tail:
            return
        if hit:
            self.doc["hit"] = s.w.hits(s.marker, ability_id=s.ability, allow_sparse=True)
        self.log(s.p.update(report, f, now=t, started_at=t-.02, sampled_at=t, hit=self.doc["hit"],
                            preflight_pending=pending_loss))

    def encounter(self):
        self.push(attack=True)
        s = self.source
        ready = s.p.released(self.receipt(), now=s.clock+.08, utc_now=s.utc(.08))
        self.assertEqual(ready["action"], "strike")
        s.attack_ticks = ready["attackTicksCandidate"]
        self.log(ready, .0803)  # action logger runs just after policy evaluation
        self.doc["releasedAtMonotonic"] = s.clock+.15
        self.log(s.p.receipt(self.receipt(sent=True), now=s.clock+.15, utc_now=s.utc(.15)), .15)
        self.push()
        s.marker = s.w.mark()
        self.push(hit=True)

    def write(self):
        (self.root/"observations.jsonl").write_text("".join(json.dumps(r)+"\n" for r in self.rows))
        (self.root/"receipts.json").write_text(json.dumps(self.doc))

    def result(self):
        self.write()
        return replay.replay(self.root)

    def rejected(self, row, **changes):
        for k, value in changes.items():
            old, row[k] = row[k], value
            with self.subTest(field=k), self.assertRaises(ValueError):
                self.result()
            row[k] = old

    def test_idle_legacy_tail_and_sparse_flags(self):
        del self.doc["defenseEnabled"], self.doc["releasedAtMonotonic"]
        self.push(tail=True)
        r = self.result()
        self.assertEqual(r["unconsumedTail"], 1)
        self.assertEqual(r["hostCadenceMs"]["maximum"], 250)
        self.assertEqual(r["unknownCombat"], 3)
        self.assertEqual(r["unknownDead"], 3)
        self.assertIsNone(r["defenseEnabled"])
        self.assertFalse(r["hazards"] or r["strikeReleased"] or r["hitCandidate"])
        self.assertNotIn(data.NONCE, json.dumps(r))

    def test_hazard_on_unconsumed_tail_cannot_be_erased(self):
        self.push(attack=True, tail=True)
        self.assertEqual(self.result()["incoming"], 1)
        self.rejected(self.doc, hazardous=False)

    def test_idle_input_tick_change_is_visible_without_movement_claim(self):
        self.receipt(idle=True)["reviewedInputTick"] = 101
        self.push(tail=True)
        r = self.result()
        self.assertTrue(r["native"][-1]["inputTickChanged"])
        self.assertFalse(r["movementAuthorized"])

    def test_native_health_alert_without_stream_hazard_prevents_further_idle(self):
        self.receipt(idle=True).update(status="guard-alert", reason="combat-or-health-changed", health=96)
        self.push()
        r = self.result()
        self.assertFalse(r["hazards"])
        self.assertTrue(r["nativeGuardAlert"] and r["anyRecordedHazard"])
        self.assertEqual(r["minimumNativeHealth"], 96)
        self.receipt(idle=True)
        self.push(tail=True)
        with self.assertRaisesRegex(ValueError, "idle-after-alert"):
            self.result()

    def test_combat_lost_while_native_ready_pending(self):
        self.push(attack=True)
        ready = self.receipt()
        self.doc["inputs"][-1]["elapsedSeconds"] = .32
        self.push(pending_loss=True)
        s = self.source
        self.log(s.p.released(ready, now=s.clock+.08, utc_now=s.utc(.08)), .08)
        r = self.result()
        self.assertEqual(r["preflights"], 1)
        self.assertFalse(r["strikeReleased"] or r["hitCandidate"])

    def test_post_release_group_is_not_key_causality_or_npc_classification(self):
        self.encounter()
        r = self.result()
        self.assertEqual(r["preflights"], 1)
        self.assertTrue(r["strikeReleased"] and r["hitCandidate"])
        self.assertEqual(r["distinctHostileHitCandidates"], 2)
        self.assertEqual(r["distinctAttackingNpcHitCandidates"], 1)
        self.assertEqual(r["nativeRoundTripMs"]["maximum"], 80)
        self.assertTrue(r["STOP"])
        self.assertFalse(any(r[k] for k in replay.LIMITS if k != "STOP"))

    def test_data_integrity_and_bindings(self):
        row = self.rows[-1]
        self.rejected(row, wireSha256="0"*64, frameSha256="F"*64, baseline=True, epoch=2,
                      sessionId="0"*32, playerId=data.B, target=dict(data.TARGET, hwnd=2), sequence=7,
                      inputSent=True, executionEligible=True, wire=row["wire"]+"x")
        self.rejected(self.doc, automaticResume=True, stopped=0, failure="gap", hazardous=True)
        self.rejected(self.doc["actions"][-1], now=11.5, action="wait", reason="forged")

    def test_inconsistent_read_windows(self):
        row = self.rows[-1]
        self.rejected(row["acquisition"], elapsedMilliseconds=18., selectedSequence=100,
                      hostReadCompletedUtc=self.source.utc(.15).isoformat())
        self.rejected(row, startedAt=9.9, sampledAt=9.8, frameTime=10.01)
        row["acquisition"].update(hostReadCompletedUtc=self.source.utc(.105).isoformat(),
                                  hostReadStartedUtc=self.source.utc(.095).isoformat())
        with self.assertRaisesRegex(ValueError, "utc-clock"):
            self.result()

    def test_foreign_or_missing_native_response(self):
        self.encounter()
        log = self.doc["inputs"][-1]
        self.rejected(log["receipt"], playerKey="1", owner={}, stopFile=r"C:\other\owner.stop",
                      releaseSucceeded=False, attackTicks=123, reviewedInputTick=101,
                      releasedAtUtc=self.source.utc(-.6).isoformat())
        self.rejected(log, elapsedSeconds=0.)
        self.rejected(self.doc, inputs=self.doc["inputs"][:-1], releasedAtMonotonic=10.8,
                      defenseEnabled=False)

    def test_legacy_window_cannot_confirm_strike_or_reaction(self):
        self.encounter()
        del self.doc["defenseEnabled"], self.doc["releasedAtMonotonic"]
        with self.assertRaisesRegex(ValueError, "unconfirmed-defense-mode"):
            self.result()

    def test_stale_decision_and_invented_hit(self):
        self.encounter()
        self.rejected(self.doc["actions"][3], attackAgeSeconds=.5, attackTicksCandidate=1, key="5")
        self.rejected(self.doc["hit"], recipients=[data.A], baselineSequence=3, keyCausalityVerified=True)
        self.rejected(self.doc, hit=None)

    def test_cli_rejects_duplicate_json_keys(self):
        self.write()
        with redirect_stdout(StringIO()):
            self.assertEqual(replay.main([str(self.root)]), 0)
        (self.root/"receipts.json").write_text('{"hit":null,"hit":null}')
        with redirect_stdout(StringIO()) as out:
            self.assertEqual(replay.main([str(self.root)]), 1)
        self.assertTrue(json.loads(out.getvalue())["STOP"])
