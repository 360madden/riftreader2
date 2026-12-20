"""Manufacture stopped DefenseWindow artifacts entirely from synthetic packets."""
from contextlib import redirect_stdout
from copy import deepcopy
from datetime import datetime, timedelta
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scripts import replay_physical_defense as replay
from tests import test_waypoint_defense as data
from tests.test_guarded_motion_handoff import withheld
from tests.test_waypoint_motion_interlock import fixture, position_fixture, position_veto


class ReplayTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.source = data.DefenseTests()
        self.source.sparse_setup()
        self.rows = []
        self.outgoing = {}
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

    def push(self, *, attack=False, hit=False, tail=False, pending_loss=False, avoidance=None,
             quiet_history=False, outgoing=False, delay=.25):
        s = self.source
        s.clock += delay
        s.sequence += 1
        t = s.clock
        if attack:
            self.doc["hazardous"] = True
            s.attacks.append((data.A, t-.1))
        f = data.sample(s.sequence, t, attacks=s.attacks)
        if hasattr(self, "lua_xyz"):
            f["player"].update(dict(zip(("coordX", "coordY", "coordZ"), self.lua_xyz)))
        f["player"].update(combat=bool(s.attacks) and not pending_loss and not quiet_history, power=40)
        if s.attacks and not quiet_history:
            f["combatLatch"].update(playerCombat=True, engagementSequence=1,
                                     lastEngagementClock=s.attacks[0][1])
        if hit or outgoing:
            count = self.outgoing.get("outgoingSequence", 0)+2
            self.outgoing = dict(outgoingSequence=count, lastOutgoing=dict(
                caster=data.PLAYER, target=data.B, relation="hostile", damage=4,
                abilityId=data.ABILITY if outgoing == "wrong" else s.ability,
                abilityName="Sweeping Strike", targets={data.A: True, data.B: True},
                distinctTargets=2, targetOverflow=False, firstSequence=count-1, sequence=count,
                firstClock=t-.05, clock=t-.04))
        f["combatLatch"].update(self.outgoing)
        s.omit_flags(f)
        if avoidance:
            group = f["combatLatch"]
            last = group["lastAttack"]
            group["precedingDamage"] = dict(last, clock=t-.14, sequence=group["attackSequence"])
            group["attackSequence"] += 1
            last.update(kind=avoidance)
            del last["damage"]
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
                            preflight_pending=pending_loss,
                            awaiting_release=not pending_loss and s.p.action == "release-motion"))

    def strike(self):
        self.push(attack=True)
        s = self.source
        ready = s.p.released(self.receipt(), now=s.clock+.08, utc_now=s.utc(.08))
        self.assertEqual(ready["action"], "strike")
        s.attack_ticks = ready["attackTicksCandidate"]
        self.log(ready, .0803)  # action logger runs just after policy evaluation
        self.doc["releasedAtMonotonic"] = s.clock+.15
        self.log(s.p.receipt(self.receipt(sent=True), now=s.clock+.15, utc_now=s.utc(.15)), .15)

    def encounter(self, *, simultaneous=False):
        self.strike()
        self.push()
        self.source.marker = self.source.w.mark()
        self.push(hit=True, attack=simultaneous)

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

    def test_identity_method_is_optional_and_strictly_boolean(self):
        self.assertIsNone(self.result()["localIdentity1182"])
        self.doc["localIdentity1182"] = True
        self.assertIs(self.result()["localIdentity1182"], True)
        self.rejected(self.doc, localIdentity1182=1)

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

    def test_damage_before_avoidance_is_counted_separately_and_never_implies_a_strike(self):
        self.push(attack=True, avoidance="dodge", tail=True)
        r = self.result()
        self.assertEqual((r["incoming"], r["distinctLowerLevelNpcAttackers"]), (2, 1))
        self.assertTrue(r["hazards"][-1]["precedingLowerLevelHostileNpcDamage"])
        self.assertFalse(r["hazards"][-1]["latestLowerLevelHostileNpcDamage"])
        self.assertFalse(r["strikeReleased"] or r["hitCandidate"])

    def test_recent_history_blocks_movement_without_new_attack_authority(self):
        self.rows.clear()
        self.doc["actions"].clear()
        self.source.sparse_setup()
        self.push(attack=True, quiet_history=True)
        self.push(quiet_history=True)
        r = self.result()
        self.assertTrue(r["anyRecordedHazard"])
        self.assertEqual((len(r["hazards"]), r["incoming"], r["distinctLowerLevelNpcAttackers"]), (1, 0, 0))
        self.assertFalse(r["strikeReleased"] or r["preflights"])

    def test_hazard_on_unconsumed_tail_cannot_be_erased(self):
        self.push(attack=True, tail=True)
        self.assertEqual(self.result()["incoming"], 1)
        self.rejected(self.doc, hazardous=False)

    def test_exact_death_mismatch_rejected_even_in_rehashed_tail(self):
        self.push(tail=True)
        row = self.rows[-1]
        decode = replay.live.decode_frame
        f = decode(row["wire"].encode(), data.NONCE, data.PLAYER)["frame"]
        for target in (data.B, data.PLAYER.lower()):
            f.update(deathScope="exact-unit-death/1",
                     lastDeath=dict(sequence=3, target=target, clock=f["frameTime"]-.01))
            raw = data.wire(f).split(b"\0")[0]
            row.update(wire=raw.decode(), wireSha256=replay.digest(raw),
                       frameSha256=decode(raw, data.NONCE, data.PLAYER)["frameSha256"])
            if target == data.B:
                self.assertEqual(self.result()["unconsumedTail"], 1)
            else:
                with self.assertRaisesRegex(ValueError, "unlatched-player-death"):
                    self.result()

    def test_idle_input_tick_change_is_visible_without_movement_claim(self):
        self.receipt(idle=True)["reviewedInputTick"] = 101
        self.push(tail=True)
        r = self.result()
        self.assertTrue(r["native"][-1]["inputTickChanged"])
        self.assertFalse(r["movementAuthorized"])
        self.assertIsNone(r["movement"])

    def stage(self, *, key="a", stop=False, veto=False, tail=True, positioned=False):
        """Insert a delivery between the second in-window idle and the next check."""
        for delay in (.01, .08):
            self.receipt(idle=True)["sampledAtUtc"] = self.source.utc(delay).isoformat()
        unit = str(int(data.PLAYER[1:], 16))
        first = self.doc["inputs"][0]["receipt"]
        if positioned:
            row, _ = position_veto(key) if veto else position_fixture(key)
        else:
            row, _ = withheld(key) if veto else fixture(key, stopped=stop, completed=not stop)
        offset = timedelta(seconds=self.source.clock+.21)

        def bind(value):
            if isinstance(value, dict):
                return {k: bind(v) for k, v in value.items()}
            if isinstance(value, list):
                return list(map(bind, value))
            if isinstance(value, str) and value.startswith("2026-"):
                return (datetime.fromisoformat(value)+offset).isoformat()
            return unit if value == "789" else 100 if value == 18208 else value

        row = bind(row)
        if stop:
            row["inputCallTiming"].update(completedAtUtc=self.source.utc(.274).isoformat(),
                                          monotonicElapsedMilliseconds=54, executorObservedMilliseconds=50)
            row["observedMilliseconds"] = 50
        row["interlock"].update(ownerPid=91, ownerStartTicks=first["owner"]["processStartUtcTicks"],
                                stopFile=r"C:\mock\motion.stop", windowHandle="0x7")
        (self.root/"start.json").write_text(json.dumps(dict(goal={} if key == "w" else None)))
        (self.root/"delivery-1.json").write_text(json.dumps(row))
        if stop or veto:
            self.doc["stopped"] = True
            (self.root/"motion.stop").touch()
        else:
            for _ in range(3 if key == "w" else 2):
                self.push()
            self.receipt(idle=True)["reviewedInputTick"] = 300
            result = dict(status="arrived" if key == "w" else "facing", pulses=1,
                          actions=[dict(row, seedFeedback={})], allPulsesReleased=True)
            (self.root/"result.json").write_text(json.dumps(result))
        if not stop:
            self.push(tail=tail)
        return row

    def finish(self):
        marker = dict(requestedAt=self.rows[-1]["sampledAt"]-.15, sequence=self.rows[-1]["sequence"])
        self.doc["motionFinish"] = marker
        return marker

    def test_motion_finish_binds_final_idle_and_first_new_read(self):
        self.stage(key="w", tail=False)
        self.assertNotIn("motionFinish", self.result())
        marker = self.finish()
        result = self.result()
        self.assertEqual(result["motionFinish"], marker)
        self.assertEqual(result["unconsumedTail"], 0)
        self.assertFalse(result["movementAuthorized"] or result["anyRecordedHazard"])
        self.rejected(marker, sequence=marker["sequence"]-1, requestedAt=self.rows[-1]["startedAt"])
        self.rejected(marker, sequence=True, requestedAt=self.source.clock-.20)
        self.rejected(marker, sequence=float(marker["sequence"]), requestedAt=self.source.clock-.21)
        self.rejected(self.doc, stopped=True)
        for bad in (None, [], dict(marker, other=True), {"sequence": marker["sequence"]},
                    dict(marker, requestedAt=True), dict(marker, requestedAt="1.0")):
            self.rejected(self.doc, motionFinish=bad)

    def test_motion_finish_skips_an_inflight_read_only(self):
        self.stage(tail=False)
        previous = self.rows[-1]
        self.push()
        marker = self.finish()
        marker["requestedAt"] = previous["startedAt"]
        self.assertEqual(self.result()["motionFinish"], marker)
        marker["requestedAt"] = previous["sampledAt"]-.01
        self.assertEqual(self.result()["motionFinish"], marker)
        self.rejected(marker, requestedAt=previous["startedAt"]-.001)
        self.push(tail=True)
        with self.assertRaises(ValueError):
            self.result()

    def test_motion_finish_rejects_unconsumed_final_and_missing_motion(self):
        self.finish()
        with self.assertRaises(ValueError):
            self.result()
        self.stage()
        self.finish()
        with self.assertRaises(ValueError):
            self.result()

    def test_motion_finish_rejects_hazard_after_idle(self):
        self.stage(tail=False)
        self.push(attack=True)
        self.assertTrue(self.result()["anyRecordedHazard"])
        self.finish()
        with self.assertRaisesRegex(ValueError, "motion-finish"):
            self.result()

    def test_motion_finish_allows_verified_noop_turn_but_still_requires_final_idle(self):
        (self.root/"start.json").write_text(json.dumps(dict(goal=None)))
        (self.root/"result.json").write_text(json.dumps(dict(
            status="facing", pulses=0, actions=[], allPulsesReleased=True)))
        self.receipt(idle=True)
        self.receipt(idle=True)["sampledAtUtc"] = self.source.utc(.08).isoformat()
        self.push()
        marker = self.finish()
        self.assertEqual(self.result()["motionFinish"], marker)
        self.doc["inputs"].pop()
        with self.assertRaisesRegex(ValueError, "motion-finish"):
            self.result()

    def test_motion_finish_rejects_alert_on_last_idle_with_healthy_wire(self):
        self.stage(tail=False)
        self.doc["inputs"][-1]["receipt"].update(status="guard-alert", health=99,
                                                   reason="combat-or-health-changed")
        self.assertTrue(self.result()["nativeGuardAlert"])
        self.finish()
        with self.assertRaisesRegex(ValueError, "motion-finish"):
            self.result()

    def test_motion_finish_uses_original_review_deadline_for_decision(self):
        self.stage(tail=False)
        end = replay.ticks(self.source.utc(0).isoformat())
        for entry in self.doc["inputs"]:
            entry["receipt"]["reviewTicks"] = end-replay.window.MAX_REVIEW*replay.T
        self.doc["actions"][-1]["now"] += .01
        self.assertEqual(self.result()["status"], "consistent")
        self.finish()
        with self.assertRaisesRegex(ValueError, "motion-finish"):
            self.result()

    def test_motion_links_idle_tick_result_and_native_release(self):
        row = self.stage()
        r = self.result()
        pulse, = r["movement"]["deliveries"]
        self.assertTrue(pulse["released"] and pulse["followingNativeTickObserved"])
        self.assertFalse(r["anyRecordedHazard"] or r["movementAuthorized"])
        for index in (1, 2, 3):
            self.rejected(self.doc["inputs"][index]["receipt"], reviewedInputTick=101)
        path = self.root/"delivery-1.json"
        for field, value in (("ownerPid", 92), ("stopFile", r"C:\else\motion.stop"),
                             ("expectedInputTick", 99), ("upInputTick", 299)):
            path.write_text(json.dumps(dict(row, interlock=dict(row["interlock"], **{field: value}))))
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "invalid-motion-interlock"):
                self.result()
        path.write_text(json.dumps(dict(row, holdMilliseconds=99)))
        with self.assertRaisesRegex(ValueError, "stage-action-mismatch"):
            self.result()
        path.rename(self.root/"delivery-2.json")
        with self.assertRaisesRegex(ValueError, "missing-or-extra-delivery"):
            self.result()

    def test_translation_must_settle_before_further_native_observation(self):
        row = self.stage(key="w")
        self.assertEqual(self.result()["movement"]["deliveries"][0]["key"], "w")
        self.rejected(self.doc["inputs"][-1]["receipt"], sampledAtUtc=self.source.utc(-.35).isoformat())
        self.rejected(self.doc, defenseEnabled=False)
        row["xyzTrace"].update(status="unavailable", reason="Native pose payload changed: entity XYZ.", samples=[])
        (self.root/"delivery-1.json").write_text(json.dumps(row))
        with self.assertRaisesRegex(ValueError, "invalid-motion-interlock-1"):
            self.result()

    def companion(self, row, delay, observed=300, code=0):
        stamp = (data.UTC+timedelta(seconds=10.25+delay)).isoformat()
        return dict(schema="rr2.motion-handoff/1", index=1, key=row["keys"][0], holdMs=row["holdMilliseconds"],
                    exitCode=code, canonicalReceiptSha256=replay.digest(replay._json(row).encode()),
                    validationUtc=stamp, recheckedAtUtc=stamp, recheckedInputTick=observed)

    def positioned(self, key="a", *, veto=False, shift=0., tail=True):
        self.source.sparse_setup()
        self.rows.clear()
        self.doc["actions"].clear()
        self.lua_xyz = (7164.23 if veto else 7164.19, 871.772+shift, 3075.89)
        self.push()
        self.push()
        row = self.stage(key=key, positioned=True, veto=veto, tail=tail)
        if veto:
            self.push(tail=True)
        xyz = row["interlock"]["positionCheck"]["expected"]
        poses = [dict(position=dict(xyz, x=0.), acquired=10.1)]*(2 if key == "w" else 1)
        poses.append(dict(position=xyz, acquired=10.29))
        (self.root/"poses.jsonl").write_text("\n".join(map(json.dumps, poses)))
        (self.root/"start.json").write_text(json.dumps(dict(
            goal={} if key == "w" else None, positionInterlock=True)))
        detail = self.companion(row, .73 if key == "w" else .4, 100 if veto else 300, 2 if veto else 0)
        detail.update(expectedPosition=xyz, luaSequence=2, luaSelectedAt=10.37)
        (self.root/"handoff-1.json").write_text(json.dumps(detail))
        return row, detail

    def stationary_watch(self, key="w", *, skipped=False):
        self.positioned(key, tail=False)
        watch = "postArrivalWatch" if key == "w" else "postTurnWatch"
        for _ in range(3 if key == "w" else 5):
            self.push()
        self.doc["inputs"][-1]["receipt"]["sampledAtUtc"] = self.source.utc(-.04).isoformat()
        samples = [dict(position=dict(zip("xyz", self.lua_xyz)), acquired=self.source.clock-delay)
                   for delay in (.40, .10)]
        start, result = {watch+"Seconds": 24}, dict(movementPulses=1)
        settle = dict(status="pass", samples=samples)
        if key != "w":
            stage_idle = data.UTC+timedelta(seconds=10.31)
            self.doc["inputs"][1]["receipt"]["sampledAtUtc"] = stage_idle.isoformat()
            heading = 17.375 if key == "a" else -19.25
            bearing = heading-.25
            poses = [dict(position=samples[0]["position"], bearing=b, source=f"pose-{i}", acquired=t)
                     for i, (b, t) in enumerate(((0., 10.1), (0., 10.29), (bearing, self.source.clock-.85)))]
            (self.root/"poses.jsonl").write_text("\n".join(map(json.dumps, poses)))
            for i, sample in enumerate(samples, 3):
                sample.update(bearing=bearing, source=f"pose-{i}")
            settle.update(xyzDrift=0., yawDriftDegrees=0.)
            start.update(heading=heading, start=poses[1], laneTurnDamping=False,
                         approach=dict(action="face", heading=heading))
            result = dict(position=poses[-1]["position"], bearing=bearing, headingError=.25)
        for name, fields in (("start", start), ("result", result)):
            path = self.root/f"{name}.json"
            path.write_text(json.dumps(dict(json.loads(path.read_bytes()), **fields)))
        with (self.root/"poses.jsonl").open("a") as out:
            out.write("".join("\n"+json.dumps(s) for s in samples))
        (self.root/"settled.json").write_text(json.dumps(settle))
        first, started = self.source.sequence, self.source.clock
        begin = replay.ticks(self.source.utc(0).isoformat())
        original = begin-round((27.5 if skipped else 25.75)*replay.T)
        for log in self.doc["inputs"]:
            log["receipt"]["reviewTicks"] = original
        if not skipped:
            # One second remains after the close reserve, with checks at
            # 50 and 800 ms. The last idle bracket is outside the watch.
            for i in range(5):
                if i in (0, 3, 4):
                    self.receipt(idle=True).update(reviewTicks=original, reviewedInputTick=300)
                self.push()
        else:
            self.push()
        marker = dict(seconds=0 if skipped else 1, startedTicks=begin, startedAt=started, startSequence=first,
                      endedTicks=begin if skipped else begin+replay.T, nativeChecks=0 if skipped else 2)
        self.finish()[watch] = marker
        return marker

    def test_arrival_watch_binds_review_budget_idle_cadence_and_final_check(self):
        marker = self.stationary_watch()
        self.assertEqual(self.result()["motionFinish"]["postArrivalWatch"], marker)
        self.rejected(marker, seconds=2, startedTicks=True, endedTicks=marker["endedTicks"]-replay.T//3,
                      nativeChecks=1, startSequence=marker["startSequence"]-1)
        self.rejected(self.doc["inputs"][-2]["receipt"], sampledAtUtc=self.source.utc(-.6).isoformat())
        self.rejected(self.doc["inputs"][-1]["receipt"], sampledAtUtc=self.source.utc(-.3).isoformat())
        self.rejected(self.doc["motionFinish"], postArrivalWatch=dict(marker, other=1))
        (self.root/"settled.json").write_text(json.dumps(dict(status="unavailable")))
        with self.assertRaisesRegex(ValueError, "unsettled-arrival-watch"):
            self.result()

    def test_rehashed_position_drift_during_arrival_watch_revokes_success(self):
        self.stationary_watch()
        self.drift(self.rows[-3])
        with self.assertRaisesRegex(ValueError, "arrival-watch-position-drift"):
            self.result()

    def drift(self, row):
        decode = replay.live.decode_frame
        frame = decode(row["wire"].encode(), data.NONCE, data.PLAYER)["frame"]
        frame["player"]["coordZ"] += .03
        raw = data.wire(frame).split(b"\0")[0]
        row.update(wire=raw.decode(), wireSha256=replay.digest(raw),
                   frameSha256=decode(raw, data.NONCE, data.PLAYER)["frameSha256"])

    def test_insufficient_review_keeps_original_close_count_and_cannot_claim_watch(self):
        marker = self.stationary_watch(skipped=True)
        self.assertEqual(self.result()["motionFinish"]["postArrivalWatch"], marker)
        self.rejected(marker, seconds=1, nativeChecks=1, endedTicks=marker["endedTicks"]+1)
        del self.doc["motionFinish"]["postArrivalWatch"]
        with self.assertRaisesRegex(ValueError, "invalid-motion-finish"):
            self.result()

    def test_turn_watch_binds_face_request_and_cannot_be_an_arrival(self):
        marker = self.stationary_watch("a")
        row = self.result()
        self.assertEqual(row["motionFinish"]["postTurnWatch"], marker)
        self.assertEqual(row["movement"]["postTurnWatchSeconds"], 24)
        self.assertNotIn("postArrivalWatchSeconds", row["movement"])
        self.assertFalse(row["movementAuthorized"] or row["automaticResume"])
        self.rejected(marker, seconds=2, nativeChecks=1, startSequence=marker["startSequence"]-1)
        self.rejected(self.doc["inputs"][-1]["receipt"], reviewedInputTick=301)
        self.rejected(self.doc["inputs"][-2]["receipt"], sampledAtUtc=self.source.utc(-.6).isoformat())
        finish = self.doc["motionFinish"]
        self.rejected(self.doc, motionFinish=dict(finish, postArrivalWatch=marker))
        finish["postArrivalWatch"] = finish.pop("postTurnWatch")
        with self.assertRaisesRegex(ValueError, "invalid-motion-finish"):
            self.result()

    def test_turn_watch_rejects_missing_release_wrong_plan_and_rewritten_settle(self):
        self.stationary_watch("d")
        self.assertEqual(self.result()["status"], "consistent")
        for name, replacements in (
                ("start", [dict(approach=None), dict(approach=dict(action="walk", heading=-19.25)),
                           dict(postArrivalWatchSeconds=24), dict(postTurnWatchSeconds=True),
                           dict(positionInterlock=False), dict(heading=-18.), dict(goal={})]),
                ("result", [dict(allPulsesReleased=False), dict(actions=[dict(keys=["w"])]),
                            dict(headingError=.5), dict(bearing=0.), dict(movementPulses=1)]),
                ("settled", [dict(status="unavailable"), dict(samples=[]), dict(xyzDrift=.1)])):
            path = self.root/f"{name}.json"
            raw = path.read_bytes()
            for change in replacements:
                path.write_text(json.dumps(dict(json.loads(raw), **change)))
                with self.subTest(name=name, change=change), self.assertRaises(ValueError):
                    self.result()
            path.write_bytes(raw)
        path = self.root/"poses.jsonl"
        poses = list(map(json.loads, path.read_bytes().splitlines()))
        poses[0]["position"]["z"] += .021
        path.write_text("\n".join(map(json.dumps, poses)))
        with self.assertRaisesRegex(ValueError, "turn-watch"):
            self.result()

    def test_turn_watch_rechecks_position_through_the_final_consumed_row(self):
        self.stationary_watch("d")
        self.drift(self.rows[-1])
        with self.assertRaisesRegex(ValueError, "turn-watch-position-drift"):
            self.result()

    def test_turn_watch_requires_a_signed_correction_even_with_an_aligned_result(self):
        self.stationary_watch("d")
        start_path, poses_path = self.root/"start.json", self.root/"poses.jsonl"
        start = json.loads(start_path.read_bytes())
        poses = list(map(json.loads, poses_path.read_bytes().splitlines()))
        # The same result would require A from this altered initial heading.
        start["start"]["bearing"] = poses[0]["bearing"] = poses[1]["bearing"] = -40.
        start_path.write_text(json.dumps(start))
        poses_path.write_text("\n".join(map(json.dumps, poses)))
        with self.assertRaisesRegex(ValueError, "invalid-turn-watch-response"):
            self.result()

    def test_turn_watch_binds_each_settle_heading_time_source_and_both_coordinates(self):
        self.stationary_watch("a")
        poses_path, settled_path = self.root/"poses.jsonl", self.root/"settled.json"
        poses = list(map(json.loads, poses_path.read_bytes().splitlines()))
        settled = json.loads(settled_path.read_bytes())
        target = json.loads((self.root/"start.json").read_bytes())["heading"]
        # Bring the released heading close to the orientation limit.
        result_path = self.root/"result.json"
        result = json.loads(result_path.read_bytes())
        result.update(bearing=target-4, headingError=4.)
        result_path.write_text(json.dumps(result))
        for sample in poses[-3:]:
            sample["bearing"] = result["bearing"]

        def save(samples, **changes):
            poses_path.write_text("\n".join(map(json.dumps, poses[:-2]+samples)))
            settled_path.write_text(json.dumps(dict(settled, samples=samples, **changes)))

        save(poses[-2:])
        self.assertEqual(self.result()["status"], "consistent")
        for i in (0, 1):
            for change, fields in (
                    (dict(bearing=target-4.125), dict(yawDriftDegrees=.125)),
                    (dict(source=poses[-3+i]["source"]), {}),
                    (dict(acquired=poses[-3+i]["acquired"]+.125), {})):
                samples = deepcopy(poses[-2:])
                samples[i].update(change)
                save(samples, **fields)
                with self.subTest(index=i, change=change), self.assertRaisesRegex(ValueError, "turn-watch"):
                    self.result()
        # A common drift would still agree between the two settled reads
        # and stay inside the Lua bound on each axis considered separately.
        samples = deepcopy(poses[-2:])
        for p in samples:
            p["position"]["x"] += .015
            p["position"]["z"] += .015
        save(samples)
        with self.assertRaisesRegex(ValueError, "invalid-turn-watch-pose"):
            self.result()

    def test_turn_watch_request_preserves_stopped_veto_without_claiming_a_watch(self):
        self.positioned("d", veto=True)
        path = self.root/"start.json"
        start = json.loads(path.read_bytes())
        start.update(postTurnWatchSeconds=24, heading=-19., laneTurnDamping=False,
                     approach=dict(action="face", heading=-19.))
        path.write_text(json.dumps(start))
        row = self.result()
        self.assertTrue(row["ownerStopped"] and row["movement"]["terminalInterlock"])
        self.assertNotIn("motionFinish", row)
        self.assertFalse(row["movementAuthorized"] or row["automaticResume"])

    def test_turn_watch_insufficient_review_keeps_close_and_rejects_noop(self):
        marker = self.stationary_watch("a", skipped=True)
        self.assertEqual(self.result()["motionFinish"]["postTurnWatch"], marker)
        self.rejected(marker, seconds=1, nativeChecks=1, endedTicks=marker["endedTicks"]+1)
        (self.root/"result.json").write_text(json.dumps(dict(
            status="facing", pulses=0, actions=[], allPulsesReleased=True)))
        (self.root/"delivery-1.json").unlink()
        (self.root/"handoff-1.json").unlink()
        with self.assertRaisesRegex(ValueError, "unsettled-turn-watch"):
            self.result()

    def test_turn_watch_cannot_replace_existing_arrival_request(self):
        self.stationary_watch()
        path = self.root/"start.json"
        start = json.loads(path.read_bytes())
        start["postTurnWatchSeconds"] = start.pop("postArrivalWatchSeconds")
        start["approach"] = dict(action="face", heading=0.)
        path.write_text(json.dumps(start))
        with self.assertRaisesRegex(ValueError, "turn-watch-request"):
            self.result()

    def test_position_handoff_binds_issued_turn_to_both_pose_sources(self):
        _, detail = self.positioned("d")
        motion = self.result()["movement"]
        self.assertTrue(motion["positionInterlock"])
        delivery, = motion["deliveries"]
        self.assertEqual(delivery["expectedPosition"], detail["expectedPosition"])
        self.assertFalse(delivery["positionVeto"] or delivery["possibleEnqueueOverlap"])
        path = self.root/"handoff-1.json"
        for change in (dict(luaSequence=True), dict(luaSequence=1), dict(luaSequence=3),
                       dict(luaSelectedAt=10.3), dict(luaSelectedAt=10.48), dict(luaSelectedAt=True),
                       dict(expectedPosition=dict(detail["expectedPosition"], x=7164.191))):
            path.write_text(json.dumps(dict(detail, **change)))
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.result()
        for field in replay.POSITION_FIELDS:
            path.write_text(json.dumps({k: v for k, v in detail.items() if k != field}))
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.result()
        path.write_text(json.dumps(detail))
        (self.root/"start.json").write_text(json.dumps(dict(goal=None, positionInterlock=1)))
        with self.assertRaisesRegex(ValueError, "invalid-position-mode"):
            self.result()
        (self.root/"start.json").write_text(json.dumps(dict(goal=None)))
        with self.assertRaisesRegex(ValueError, "unexpected-position"):
            self.result()
        (self.root/"start.json").write_text(json.dumps(dict(goal=None, positionInterlock=True)))
        path.unlink()
        with self.assertRaisesRegex(ValueError, "invalid-position-mode"):
            self.result()

    def test_position_handoff_binds_forward_before_xyz_and_exact_planned_pose(self):
        _, detail = self.positioned("w")
        pulse, = self.result()["movement"]["deliveries"]
        self.assertTrue(pulse["released"])
        path = self.root/"poses.jsonl"
        poses = list(map(json.loads, path.read_text().splitlines()))
        poses[2]["position"]["x"] += .001
        path.write_text("\n".join(map(json.dumps, poses)))
        with self.assertRaisesRegex(ValueError, "position-handoff"):
            self.result()
        detail["expectedPosition"] = poses[2]["position"]
        (self.root/"handoff-1.json").write_text(json.dumps(detail))
        with self.assertRaisesRegex(ValueError, "invalid-motion-interlock"):
            self.result()

    def test_position_handoff_rejects_lua_disagreement(self):
        self.positioned(shift=.021)
        with self.assertRaisesRegex(ValueError, "lua-position-disagreement"):
            self.result()

    def test_position_selection_distinguishes_inflight_from_queued_and_consumed(self):
        _, detail = self.positioned()
        (self.root/"handoff-1.json").write_text(json.dumps(dict(detail, luaSelectedAt=10.39)))

        def shift_sample(i, sampled):
            row = self.rows[i]
            row.update(startedAt=sampled-.02, sampledAt=sampled)
            row["acquisition"].update(
                hostReadStartedUtc=(data.UTC+timedelta(seconds=sampled-.015)).isoformat(),
                hostReadCompletedUtc=(data.UTC+timedelta(seconds=sampled-.005)).isoformat())

        # The decision was made at 10.39 and enqueue time isn't archived.
        shift_sample(2, 10.3895)
        self.assertTrue(self.result()["movement"]["deliveries"][0]["possibleEnqueueOverlap"])
        self.doc["actions"][2]["now"] = 10.3899
        with self.assertRaisesRegex(ValueError, "stale-dispatch-position"):
            self.result()
        self.doc["actions"][2]["now"] = 10.50
        shift_sample(3, 10.4098)
        with self.assertRaisesRegex(ValueError, "stale-dispatch-position"):
            self.result()

    def test_position_veto_is_terminal_without_a_combat_claim(self):
        row, detail = self.positioned(veto=True)
        report = self.result()
        pulse, = report["movement"]["deliveries"]
        self.assertTrue(pulse["positionVeto"] and report["movement"]["terminalInterlock"])
        self.assertFalse(pulse["idleVeto"] or pulse["released"] or report["hazards"] or report["strikeReleased"])
        self.rejected(self.doc, stopped=False)
        (self.root/"motion.stop").unlink()
        with self.assertRaisesRegex(ValueError, "motion-after-stop"):
            self.result()
        (self.root/"motion.stop").touch()
        row["interlock"]["positionCheck"]["observed"]["x"] = 7164.22998046875
        detail["canonicalReceiptSha256"] = replay.digest(replay._json(row).encode())
        (self.root/"delivery-1.json").write_text(json.dumps(row))
        (self.root/"handoff-1.json").write_text(json.dumps(detail))
        with self.assertRaisesRegex(ValueError, "invalid-motion-interlock"):
            self.result()

    def test_motion_companion_binding_and_chronology(self):
        row = self.stage()
        self.assertFalse(self.result()["movement"]["handoffsRecorded"])
        path = self.root/"handoff-1.json"
        evidence = self.companion(row, .4)
        path.write_text(json.dumps(evidence))
        m = self.result()["movement"]
        self.assertTrue(m["handoffsRecorded"])
        self.assertEqual(m["deliveries"][0]["handoffSha256"], replay.digest(path.read_bytes()))
        for field, value in dict(schema="other", index=True, key="w", holdMs=120, exitCode=2,
                                 canonicalReceiptSha256="F"*64, recheckedInputTick=299,
                                 validationUtc=self.source.utc(-.5).isoformat(),
                                 recheckedAtUtc=self.source.utc(-.1).isoformat()).items():
            path.write_text(json.dumps(dict(evidence, **{field: value})))
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.result()
        path.rename(self.root/"handoff-2.json")
        with self.assertRaisesRegex(ValueError, "incomplete-motion-handoffs"):
            self.result()

    def test_withheld_companion_enforces_actual_validation_age(self):
        row = self.stage(veto=True)
        self.push(tail=True)
        path = self.root/"handoff-1.json"
        path.write_text(json.dumps(self.companion(row, .4, 100, 2)))
        self.assertTrue(self.result()["movement"]["handoffsRecorded"])
        path.write_text(json.dumps(self.companion(row, .48, 100, 2)))
        with self.assertRaisesRegex(ValueError, "invalid-motion-interlock-1"):
            self.result()

    def test_future_hazard_cannot_explain_interrupted_delivery(self):
        self.stage(stop=True)
        self.push()
        self.push(attack=True)
        with self.assertRaisesRegex(ValueError, "missing-timely-motion-hazard"):
            self.result()

    def test_interrupted_delivery_tick_must_reach_defense_preflight(self):
        self.stage(stop=True)
        self.encounter()
        with self.assertRaisesRegex(ValueError, "unexplained-input-tick"):
            self.result()
        for log in self.doc["inputs"][-2:]:
            log["receipt"]["reviewedInputTick"] = 300
        r = self.result()
        self.assertTrue(r["movement"]["terminalInterlock"] and r["strikeReleased"])
        (self.root/"motion.stop").unlink()
        with self.assertRaisesRegex(ValueError, "motion-after-stop"):
            self.result()

    def test_idle_veto_is_hazard_without_release_or_following_tick(self):
        self.stage(veto=True)
        self.push(tail=True)
        r = self.result()
        pulse, = r["movement"]["deliveries"]
        self.assertTrue(r["anyRecordedHazard"] and pulse["idleVeto"])
        self.assertFalse(pulse["released"] or pulse["followingNativeTickObserved"] or r["hazards"])
        self.rejected(self.doc, stopped=False)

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
        self.doc["stopped"] = True
        r = self.result()
        self.assertEqual(r["preflights"], 1)
        self.assertFalse(r["strikeReleased"] or r["hitCandidate"])
        self.assertEqual(r["actions"][-1]["action"], "halt")
        self.rejected(self.doc, stopped=False)
        self.receipt()
        self.push(tail=True, pending_loss=True)
        with self.assertRaisesRegex(ValueError, "standby-ready-already-spent"):
            self.result()

    def test_hit_candidate_preserved_when_further_damage_arrives_together(self):
        self.encounter(simultaneous=True)
        r = self.result()
        self.assertTrue(r["hitCandidate"] and r["strikeReleased"] and r["anyRecordedHazard"])
        self.assertEqual((r["preflights"], r["incoming"]), (1, 2))
        self.assertEqual(r["actions"][-1]["reason"], "post-release-hit-candidate-with-incoming")
        self.assertFalse(r["automaticResume"] or r["keyCausalityVerified"])
        self.rejected(self.doc, hit=None)

    def test_post_release_group_is_not_key_causality_or_npc_classification(self):
        self.encounter()
        r = self.result()
        self.assertIsNone(r["uncreditedPreBarrierDamage"])
        self.assertEqual(r["preflights"], 1)
        self.assertTrue(r["strikeReleased"] and r["hitCandidate"])
        self.assertEqual(r["distinctHostileHitCandidates"], 2)
        self.assertEqual(r["distinctAttackingNpcHitCandidates"], 1)
        self.assertEqual(r["nativeRoundTripMs"]["maximum"], 80)
        self.assertTrue(r["STOP"])
        self.assertFalse(any(r[k] for k in replay.LIMITS if k != "STOP"))

    def test_uncredited_damage_during_press_on_unconsumed_tail(self):
        self.strike()
        self.push(outgoing=True, delay=.14, tail=True)
        r = self.result()
        early = r["uncreditedPreBarrierDamage"]
        self.assertEqual(early["hostReadPhase"], "during-press")
        self.assertFalse(early["consumedByPolicy"] or early["releaseBarrierFrame"])
        self.assertEqual(early["observedRecipients"], 2)
        self.assertFalse(early["credited"] or early["keyCausalityVerified"] or r["hitCandidate"])
        self.assertEqual(r["distinctHostileHitCandidates"], 0)
        self.assertFalse(r["movementAuthorized"] or r["automaticResume"])
        self.rejected(self.doc, defenseEnabled=False)
        self.rejected(self.rows[-1], sampledAt=self.rows[-1]["sampledAt"]+1)

    def test_barrier_frame_damage_stays_separate_from_later_hit(self):
        self.strike()
        self.push(outgoing=True, attack=True)
        r = self.result()
        early = r["uncreditedPreBarrierDamage"]
        self.assertTrue(early["releaseBarrierFrame"] and early["consumedByPolicy"])
        self.assertEqual(early["hostReadPhase"], "after-key-up")
        self.assertFalse(r["hitCandidate"])
        self.assertEqual(r["incoming"], 2)
        self.source.marker = self.source.w.mark()
        self.push(hit=True, delay=.35)
        later = self.result()
        self.assertEqual(later["uncreditedPreBarrierDamage"], early)
        self.assertTrue(later["hitCandidate"])
        self.assertEqual(later["distinctHostileHitCandidates"], 2)
        self.assertEqual(later["preflights"], 1)
        self.assertFalse(later["keyCausalityVerified"])

    def test_read_overlapping_release_then_repeated_group_earns_no_credit(self):
        self.strike()
        self.push(outgoing=True, delay=.155)
        self.push()
        self.push()
        r = self.result()
        early = r["uncreditedPreBarrierDamage"]
        self.assertEqual(early["hostReadPhase"], "overlaps-press")
        self.assertTrue(early["consumedByPolicy"])
        self.assertFalse(early["releaseBarrierFrame"] or r["hitCandidate"])
        self.assertEqual(early["sequence"], self.rows[-3]["sequence"])

    def test_missing_unrelated_and_post_barrier_damage_never_backfilled(self):
        self.strike()
        with self.assertRaisesRegex(ValueError, "invalid-native-order"):
            self.result()  # No sample spanning the release yet.
        self.push(outgoing="wrong")
        self.push(outgoing=True, delay=.35, tail=True)
        r = self.result()
        self.assertIsNone(r["uncreditedPreBarrierDamage"])
        self.assertFalse(r["hitCandidate"])

    def test_no_outgoing_evidence_after_release_stays_inconclusive(self):
        self.strike()
        self.push()
        r = self.result()
        self.assertTrue(r["strikeReleased"])
        self.assertIsNone(r["uncreditedPreBarrierDamage"])
        self.assertFalse(r["hitCandidate"])

    def test_older_damage_retained_through_barrier_is_not_new(self):
        self.push(outgoing=True)
        self.strike()
        self.push()
        r = self.result()
        self.assertIsNone(r["uncreditedPreBarrierDamage"])
        self.assertFalse(r["hitCandidate"])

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

    def rediscovered(self, **changes):
        scope = dict(mode="rediscovered", discoveredBands=2, readableBands=4, adjacentBands=2,
                     coverageSha256="AF"*32, discoveryExhausted=True, spanCount=1,
                     bandBytes=replay.source.BAND, bytesPerScan=replay.source.MAX_SCOPE)
        scope.update(changes)
        for row in self.rows:
            row["acquisition"]["scope"] = scope.copy()

    def test_compact_coverage_checks_count_budget_and_excludes_prior_hints(self):
        def compact(**changes):
            scope = dict(mode="compact", discoveredBands=7, readableBands=8, adjacentBands=1,
                         discoveryExhausted=True, spanCount=2, bandBytes=8*1024*1024,
                         bytesPerScan=replay.source.MAX_SCOPE)
            scope.update(changes)
            for row in self.rows:
                row["acquisition"]["scope"] = scope.copy()
        compact()
        self.assertIsNone(self.result()["coverageSha256"])
        with self.assertRaises(ValueError):
            replay.replay(self.root, expected_coverage_sha256="AF"*32)
        for change in (dict(coverageSha256="AF"*32), dict(spanCount=0), dict(adjacentBands=2),
                       dict(readableBands=9, adjacentBands=2), dict(discoveredBands=9),
                       dict(bytesPerScan=3), dict(bytesPerScan=replay.source.MAX_SCOPE+1),
                       dict(bandBytes=replay.source.BAND), dict(discoveryExhausted=1)):
            compact(**change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.result()

    def test_rediscovered_stage_with_optional_independent_pin(self):
        self.stage()
        hint = "AF"*32
        self.assertIsNone(self.result()["coverageSha256"])
        with self.assertRaises(ValueError):
            replay.replay(self.root, expected_coverage_sha256=hint)
        self.rediscovered()
        r = self.result()
        self.assertEqual(r["coverageSha256"], hint)
        self.assertFalse(r["coveragePinMatched"] or r["movementAuthorized"])
        self.assertTrue(r["movement"]["deliveries"][0]["followingNativeTickObserved"])
        with redirect_stdout(StringIO()) as out:
            self.assertEqual(replay.main([str(self.root), "--coverage-sha256", hint]), 0)
        self.assertTrue(json.loads(out.getvalue())["coveragePinMatched"])
        with self.assertRaises(ValueError):
            replay.replay(self.root, expected_coverage_sha256="FA"*32)
        self.rejected(self.rows[-1]["acquisition"]["scope"], coverageSha256="FA"*32, spanCount=True,
                      bytesPerScan=replay.source.MAX_SCOPE-1, mode="discovered")

    def publisher_ring(self, *, first=8, encounter=False, count=2, **scope):
        self.rows.clear()
        self.doc["actions"].clear()
        self.source.sparse_setup()
        self.source.sequence = first-1
        for _ in range(count):
            self.push()
        self.rows[0].update(baseline=True, telemetryReady=False)
        if encounter:
            self.encounter()
        slots = [replay.digest(bytes([i])) for i in range(8)]
        for row in self.rows:
            i = (row["sequence"]-1) % 8
            slots[i] = row["wireSha256"]
            info = row["acquisition"]
            del info["matchingBands"]
            info.update(matchingGenerations=8, selectedSlot=i, slotFrameSha256=slots.copy(),
                        scope=dict(mode="publisher-ring", slotCount=8, slotBytes=8, frameByteLimit=8192,
                                   frameSearchExhausted=True, ringSearchExhausted=False))
            info["scope"].update(scope)

    def test_publisher_ring_wraps_and_retains_hazard_and_receipt_checks(self):
        self.publisher_ring(count=11, encounter=True)
        r = self.result()
        self.assertTrue(r["hazards"] and r["hitCandidate"] and r["strikeReleased"])
        self.assertFalse(r["movementAuthorized"] or r["coveragePinMatched"])
        self.assertIsNone(r["coverageSha256"])
        self.rejected(self.rows[-1], playerId=data.A, sampledAt=self.rows[-2]["sampledAt"])
        self.rejected(self.doc, hazardous=False)
        with self.assertRaises(ValueError):
            replay.replay(self.root, expected_coverage_sha256="AF"*32)

    def test_publisher_ring_scope_and_acquisition_are_exact(self):
        self.publisher_ring(frameSearchExhausted=False, ringSearchExhausted=True)
        self.assertEqual(self.result()["status"], "consistent")
        for change in (dict(slotCount=9), dict(slotBytes=8.), dict(frameByteLimit=8191),
                       dict(frameSearchExhausted=1), dict(ringSearchExhausted=0),
                       dict(coverageSha256=None), dict(bytesPerScan=65536)):
            self.publisher_ring(**change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.result()
        self.publisher_ring()
        info = self.rows[1]["acquisition"]
        self.rejected(info["scope"], ringSearchExhausted=True)
        self.rejected(info, matchingGenerations=7, selectedSlot=False)
        for field in ("matchingBands", "coverageSha256"):
            info[field] = None
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.result()
            del info[field]
        self.publisher_ring(first=7)
        with self.assertRaises(ValueError):
            self.result()

    def test_publisher_ring_checks_all_slot_hashes_and_single_replacement(self):
        self.publisher_ring()
        before, after = (row["acquisition"] for row in self.rows)
        slots = after["slotFrameSha256"]
        self.rejected(after, selectedSlot=7, slotFrameSha256=slots[:7])
        for value in (None, [None]*8, slots+[slots[0]], ["AF"*32]+slots[1:],
                      [slots[0]]*8, slots[:1]+["FA"*32]+slots[2:],
                      slots[:1]+[slots[1].lower()]+slots[2:]):
            self.rejected(after, slotFrameSha256=value)
        # On the 8 -> 9 transition slot zero is replaced. Its prior value is
        # never selected, so only the baseline digest and rotation checks see it.
        for old in ("ac"*32, "GG"*32, "A"*63, 1, slots[0], slots[1]):
            self.rejected(before, slotFrameSha256=[old]+before["slotFrameSha256"][1:])

    def packed(self, **changes):
        scope = dict(mode="packed", discoveredBands=39, readableBands=64, adjacentBands=25,
                     discoveryExhausted=True, spanCount=11, bandBytes=1024*1024,
                     bytesPerScan=64*1024*1024)
        scope.update(changes)
        for row in self.rows:
            row["acquisition"]["scope"] = scope.copy()

    def test_packed_large_scope_without_hint_keeps_motion_checks(self):
        self.stage()
        self.packed()
        self.rows[0]["acquisition"]["matchingBands"] = 39
        result = self.result()
        self.assertEqual(result["status"], "consistent")
        self.assertIsNone(result["coverageSha256"])
        self.assertFalse(result["coveragePinMatched"] or result["movementAuthorized"])
        self.assertTrue(result["movement"]["deliveries"][0]["followingNativeTickObserved"])
        with self.assertRaises(ValueError):
            replay.replay(self.root, expected_coverage_sha256="AF"*32)
        self.rejected(self.rows[0]["acquisition"], matchingBands=65)
        self.rejected(self.rows[-1]["acquisition"]["scope"], spanCount=10, mode="compact")
        self.packed(readableBands=39, adjacentBands=0, bytesPerScan=39*1024*1024)
        self.assertEqual(self.result()["status"], "consistent")
        self.packed(discoveredBands=64, adjacentBands=0)
        self.assertEqual(self.result()["status"], "consistent")

    def test_packed_scope_rejects_relabeling_overbudget_and_invalid_metadata(self):
        mib = 1024*1024
        for change in (dict(mode="compact"), dict(mode="compact", bandBytes=8*mib),
                       dict(mode="discovered"), dict(mode="rediscovered"), dict(bandBytes=8*mib),
                       dict(bandBytes=float(mib)), dict(discoveredBands=0), dict(discoveredBands=True),
                       dict(discoveredBands=65), dict(readableBands=65, adjacentBands=26),
                       dict(readableBands=38, adjacentBands=0), dict(adjacentBands=24),
                       dict(bytesPerScan=64*mib+1), dict(bytesPerScan=3),
                       dict(readableBands=39, adjacentBands=0, bytesPerScan=39*mib+1),
                       dict(spanCount=0), dict(spanCount=1025), dict(discoveryExhausted=1),
                       dict(coverageSha256="AF"*32), dict(coverageSha256=None), dict(flankBytes=0)):
            self.packed(**change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.result()
        self.packed()
        for row in self.rows:
            del row["acquisition"]["scope"]["discoveryExhausted"]
        with self.assertRaises(ValueError):
            self.result()

    def test_rediscovered_requires_complete_consistent_bounded_scope(self):
        self.rediscovered(discoveredBands=1, readableBands=2, adjacentBands=1,
                          bytesPerScan=replay.source.BAND, spanCount=2)
        self.assertEqual(self.result()["status"], "consistent")
        for change in (dict(coverageSha256="af"*32), dict(coverageSha256=None), dict(coverageSha256="A"*63),
                       dict(coverageSha256="Z"*64), dict(mode="discovered"), dict(discoveredBands=True),
                       dict(discoveryExhausted=1), dict(spanCount=1025), dict(spanCount=0),
                       dict(readableBands=5, adjacentBands=3), dict(readableBands=1, adjacentBands=0),
                       dict(bytesPerScan=3), dict(bytesPerScan=replay.source.MAX_SCOPE+1),
                       dict(flankBytes=0), dict(adjacentBands=1), dict(bandBytes=float(replay.source.BAND)),
                       dict(readableBands=3, adjacentBands=1)):
            self.rediscovered(**change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.result()
        self.rediscovered()
        for row in self.rows:
            del row["acquisition"]["scope"]["coverageSha256"]
        with self.assertRaises(ValueError):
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
