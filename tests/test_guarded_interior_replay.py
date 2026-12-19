"""Offline entry checks for one freshly selected Watch anchor or interior."""
from dataclasses import asdict, replace
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import call, patch

from scripts import replay_guarded_terrain_course as audit
from scripts import waypoint_watch_checkpoint as cp
from scripts.movement_controller import Position
from tests.test_physical_survival_wire import NONCE, PLAYER, sample
from tests.test_waypoint_watch_checkpoint import guard, ROW, ROOT


def snapshot(p, when):
    return audit.wp.Snapshot(p, 0., when, "synthetic")


class InteriorTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(TemporaryDirectory()))
        self.lane = guard()
        self.lane.origin = Position(*ROW["origin"])
        self.rows = self.enterContext(patch.object(cp, "checkpoints", return_value=[ROW]))
        self.lua = Position(0., 10., 1.)
        self.poses = [snapshot(Position(0., 10., z), 20.+i) for i, z in enumerate((1., 1.005, .996))]
        self.doc = dict(playerId=PLAYER, actions=[dict(action="watch", sequence=i, now=10.+i*.2+.01)
                                                for i in range(1, 5)])
        self.raw = []
        for seq in range(1, 5):
            wire = sample(seq, seq*.2, player=dict(id=PLAYER.lower(), player=True, health=100, healthMax=100,
                                                   coordX=0, coordY=10, coordZ=1))
            self.raw.append(dict(sequence=seq, sessionId=NONCE, telemetryReady=seq != 1,
                                 sampledAt=10.+seq*.2, wire=wire.decode()))
        self.save()
        claim = dict(luaPosition=asdict(self.lua), luaSequence=3, luaSelectedAt=10.7,
                     nativeProjection=cp.interior_projection(ROW, self.poses[1].position))
        self.start = dict(watchInterior=claim, watchCheckpoint=cp.confirm(ROW, self.lane),
                          approach={}, goal=asdict(self.lane.goal(2.)), laneTurnDamping=False,
                          entryHeadingTrim=False)

    def save(self):
        data = "\n".join(map(json.dumps, self.raw)).encode()
        (self.folder/"observations.jsonl").write_bytes(data)
        self.review = dict(observationsSha256=audit.defense.digest(data), unconsumedTail=0)

    def enter(self, **changes):
        audit._entry(self.folder, dict(self.start, **changes), self.poses, self.lane, self.doc, self.review)

    def reacquire(self, z):
        self.lua = Position(0., 10., z)
        self.poses = [snapshot(self.lua, 20.+i) for i in range(3)]
        self.raw[2]["wire"] = sample(3, .6, player=dict(id=PLAYER.lower(), player=True, health=100,
                                     healthMax=100, coordX=0, coordY=10, coordZ=z)).decode()
        self.save()
        self.review["movement"] = dict(positionInterlock=True, deliveries=[dict(luaPosition=asdict(self.lua))])
        self.start.update(watchReacquire=True, positionInterlock=True)
        self.start.pop("watchInterior", None)
        self.start.pop("watchAnchor", None)
        claim = dict(luaPosition=asdict(self.lua), luaSequence=3, luaSelectedAt=10.7)
        if z > .31:
            self.start["watchInterior"] = dict(claim, nativeProjection=cp.interior_projection(ROW, self.lua))
        else:
            self.start["watchAnchor"] = claim

    def test_reacquire_checks_the_wire_native_pair_walk_read_and_dispatch_lua(self):
        for z in (.29, 1.):
            self.reacquire(z)
            for goal, count in ((None, 4), (self.start["goal"], 5)):
                with self.subTest(z=z, goal=goal), patch.object(cp, "reacquire", wraps=cp.reacquire) as classify:
                    self.lane.check.reset_mock()
                    self.enter(goal=goal)
                    self.assertEqual(classify.call_args_list, [call([ROW], self.lua)]*count)
                    self.assertEqual(self.lane.check.call_args_list, [call(self.lua)]*count)

    def test_reacquire_requires_one_claim_and_an_interlocked_watch_approach(self):
        self.reacquire(.1)
        for missing in ("watchReacquire", "watchAnchor", "watchCheckpoint", "positionInterlock", "approach"):
            with self.subTest(missing=missing), patch.dict(self.start), self.assertRaises(ValueError):
                del self.start[missing]
                self.enter()
        for field in ("watchReacquire", "positionInterlock"):
            for invalid in (False, 1, "true", None):
                with self.subTest(field=field, invalid=invalid), self.assertRaises(ValueError):
                    self.enter(**{field: invalid})
        for field in ("watchAnchor", "watchCheckpoint", "approach"):
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.enter(**{field: True})
        with self.assertRaises(ValueError):
            self.enter(watchInterior=self.start["watchAnchor"])
        for edit in (dict(nativeProjection={}), dict(luaPosition=dict(x=.001, y=10., z=.1)),
                     dict(luaSequence=2), dict(luaSelectedAt=10.81), dict(resume=True)):
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                self.enter(watchAnchor=dict(self.start["watchAnchor"], **edit))
        self.reacquire(1.)
        with self.assertRaisesRegex(ValueError, "projection"):
            self.enter(watchInterior=dict(self.start["watchInterior"], nativeProjection={}))
        claim = self.start.pop("watchInterior")
        del claim["nativeProjection"]
        with self.assertRaisesRegex(ValueError, "kind"):
            self.enter(watchAnchor=claim)

    def test_reacquire_blocks_missing_and_changed_preinput_evidence(self):
        for z in (.10, 1.):
            self.reacquire(z)
            for i in range(3):
                original = self.poses[i]
                self.poses[i] = replace(original, position=Position(.015, 10.015, z))
                with self.subTest(z=z, i=i), self.assertRaisesRegex(ValueError, "pose disagreement"):
                    self.enter()
                self.poses[i] = original
            for edit in (dict(deliveries=[]), dict(deliveries=[{}]), dict(positionInterlock=1)):
                with patch.dict(self.review["movement"], **edit), self.assertRaises(ValueError):
                    self.enter()
            with patch.dict(self.review["movement"]["deliveries"][0], luaPosition=dict(x=.021, y=10., z=z)), \
                    self.assertRaisesRegex(ValueError, "pose disagreement"):
                self.enter()
            self.poses.pop()
            with self.assertRaises(ValueError):
                self.enter()
            self.enter(goal=None)

    def test_reacquire_rejects_ambiguous_and_crossing_evidence_even_within_drift(self):
        self.reacquire(.29)
        self.enter()
        with patch.dict(self.review["movement"]["deliveries"][0], luaPosition=dict(x=0., y=10., z=.291778)):
            with self.assertRaises(ValueError):
                self.enter()
        self.rows.return_value = [ROW, ROW]
        with self.assertRaises(ValueError):
            self.enter()
        self.rows.return_value = [ROW]
        with patch.object(cp, "reacquire", side_effect=[(ROW, False), (dict(ROW, index=2), False)]), \
                self.assertRaisesRegex(ValueError, "pose disagreement"):
            self.enter()
        with patch.object(cp, "reacquire", side_effect=[(ROW, False), (ROW, True)]), \
                self.assertRaisesRegex(ValueError, "kind"):
            self.enter()

    def test_one_confirmed_lane_for_the_selected_wire_and_all_preinput_poses(self):
        self.enter()
        self.assertEqual(self.lane.check.call_args_list, [call(self.lua)]+[call(p.position) for p in self.poses])
        self.lane.check.reset_mock()
        self.enter(goal=None)
        self.assertEqual(self.lane.check.call_count, 3)
        self.rows.return_value = [ROW, ROW]
        with self.assertRaisesRegex(ValueError, "one Watch"):
            self.enter()

    def test_default_radius_and_missing_opt_in_remain_closed(self):
        for missing in ("watchInterior", "watchCheckpoint", "approach"):
            with self.subTest(missing=missing), patch.dict(self.start):
                del self.start[missing]
                with self.assertRaises(ValueError):
                    self.enter()
        self.poses[1] = snapshot(Position(.30, 10., 0.), 20.)
        audit._entry(self.folder, {}, self.poses, self.lane, {}, {})
        self.poses[1] = snapshot(Position(.300001, 10., 0.), 20.)
        with self.assertRaisesRegex(ValueError, "initial envelope"):
            audit._entry(self.folder, {}, self.poses, self.lane, {}, {})

    def test_detour_binds_selection_and_confirmation_on_an_interior_walk_or_turn(self):
        selected = dict(self.start["watchCheckpoint"], seamDetour=True)
        with patch.object(cp, "confirm", return_value=selected) as confirm:
            for goal in (None, self.start["goal"]):
                self.enter(watchCheckpoint=selected, goal=goal)
                self.rows.assert_called_with(self.folder.parent.parent, seam_detour=True)
                confirm.assert_called_with(ROW, self.lane, seam_detour=True)
            for edit in (dict(index=2), dict(modelSha256="F"*64), dict(maximumForwardMs=99)):
                with self.subTest(edit=edit), self.assertRaisesRegex(ValueError, "changed Watch checkpoint"):
                    self.enter(watchCheckpoint=dict(selected, **edit))

    def test_only_literal_true_inside_the_checkpoint_selects_a_detour(self):
        for bad in (None, False, 0, 1, 1., "true"):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "invalid Watch seam detour"):
                self.enter(watchCheckpoint=dict(self.start["watchCheckpoint"], seamDetour=bad))
        with self.assertRaisesRegex(ValueError, "misplaced"):
            self.enter(seamDetour=True)
        self.rows.assert_not_called()
        self.enter()
        self.rows.assert_called_once_with(self.folder.parent.parent, seam_detour=False)

    def test_west_bypass_requires_one_exclusive_nested_true_marker(self):
        selected = dict(self.start["watchCheckpoint"], westBypass=True)
        for bad in (None, False, 0, 1, 1., "true"):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "invalid Watch West bypass"):
                self.enter(watchCheckpoint=dict(selected, westBypass=bad))
        with self.assertRaisesRegex(ValueError, "invalid Watch West bypass"):
            self.enter(watchCheckpoint=dict(selected, seamDetour=True))
        with self.assertRaisesRegex(ValueError, "misplaced"):
            self.enter(westBypass=True)
        self.rows.assert_not_called()
        with patch.object(cp, "confirm", return_value=selected) as confirm:
            for goal in (None, self.start["goal"]):
                self.enter(watchCheckpoint=selected, goal=goal)
                self.rows.assert_called_with(self.folder.parent.parent, west_bypass=True)
                confirm.assert_called_with(ROW, self.lane, west_bypass=True)

    def test_no_edited_claims_or_rebinding(self):
        claim = self.start["watchInterior"]
        edits = [dict(luaSelectedAt=t) for t in (10.59, 10.81, 20., True, float("nan"))]
        edits += [dict(luaSequence=s) for s in (2, 4, True, 3.)]
        edits += [dict(luaPosition=dict(x=0., y=10., z=1.001)), dict(nativeProjection={}), dict(resume=True)]
        for edit in edits:
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                self.enter(watchInterior=dict(claim, **edit))
        with self.assertRaisesRegex(ValueError, "changed Watch checkpoint"):
            self.enter(watchCheckpoint=dict(self.start["watchCheckpoint"], index=2))
        with self.assertRaisesRegex(ValueError, "entry trim"):
            self.enter(entryHeadingTrim=True)

    def test_each_native_pose_must_agree_before_first_dispatch(self):
        for i in range(3):
            original = self.poses[i]
            self.poses[i] = replace(original, position=Position(.015, 10.015, 1.))
            with self.subTest(i=i), self.assertRaisesRegex(ValueError, "pose disagreement"):
                self.enter()
            self.poses[i] = original
        self.lane.check.side_effect = ValueError("height")
        with self.assertRaisesRegex(ValueError, "height"):
            self.enter()

    def test_absent_current_or_stale_observation_fails(self):
        with patch.dict(self.doc["actions"][2], action="halt"), self.assertRaises(ValueError):
            self.enter()
        with patch.dict(self.review, unconsumedTail=2), self.assertRaises(ValueError):
            self.enter()
        with patch.dict(self.doc, actions=self.doc["actions"][:3]), self.assertRaises(ValueError):
            self.enter(watchInterior=dict(self.start["watchInterior"], luaSelectedAt=10.81))
        with (self.folder/"observations.jsonl").open("ab") as stream:
            stream.write(b"\n")
        with self.assertRaisesRegex(ValueError, "changed interior observations"):
            self.enter()
        self.raw.pop()
        self.doc["actions"].pop()
        self.save()
        with self.assertRaisesRegex(ValueError, "stale"):
            self.enter(watchInterior=dict(self.start["watchInterior"], luaSelectedAt=11.3))

    def test_before_anchor_edge_is_not_an_interior_even_with_small_drift(self):
        self.raw[2]["wire"] = self.raw[2]["wire"].replace('"coordZ":1', '"coordZ":0.32')
        self.save()
        self.poses = [snapshot(Position(0., 10., z), 20.+i) for i, z in enumerate((.305, .32, .32))]
        with self.assertRaisesRegex(ValueError, "anchor"):
            self.enter(watchInterior=dict(self.start["watchInterior"], luaPosition=dict(x=0., y=10., z=.32)))


class RetainedTests(unittest.TestCase):
    @unittest.skipUnless((ROOT/"seam-wide-01/terrain.obj").is_file(), "Wide seam archive unavailable")
    def test_west_two_cannot_replay_as_the_first_bypass_guide(self):
        row = cp.checkpoints(ROOT)[1]
        self.assertEqual((row["mode"], row["index"]), ("west", 2))
        lane = audit._lane_reader(ROOT)(tuple(row["origin"]), row["bearing"], row["distanceXZ"], "west")
        point = lane.goal(lane.length/2)
        start = dict(watchCheckpoint=cp.confirm(row, lane), approach={}, goal=None, laneTurnDamping=False,
                     entryHeadingTrim=False, watchInterior=dict(nativeProjection=cp.interior_projection(row, point)))
        audit._checkpoint(ROOT, start, point, lane, lua=point, preinput=[point, point])
        start["watchCheckpoint"]["westBypass"] = True
        with self.assertRaisesRegex(ValueError, "one Watch lane interior"):
            audit._checkpoint(ROOT, start, point, lane, lua=point, preinput=[point, point])
        row = cp.checkpoints(ROOT, west_bypass=True)[1]
        self.assertEqual((row["mode"], row["index"]), ("seam", 1))
        lane = audit._lane_reader(ROOT)(tuple(row["origin"]), row["bearing"], row["distanceXZ"], "seam-wide")
        point = lane.goal(lane.length/2)
        start["watchCheckpoint"] = cp.confirm(row, lane, west_bypass=True)
        start["watchInterior"]["nativeProjection"] = cp.interior_projection(row, point)
        audit._checkpoint(ROOT, start, point, lane, lua=point, preinput=[point, point])

    @unittest.skipUnless((ROOT/"seam-wide-01/terrain.obj").is_file(), "Wide seam archive unavailable")
    def test_west_bypass_rebuilds_the_interior_and_splits_long_turns(self):
        row = cp.checkpoints(ROOT, west_bypass=True)[5]
        self.assertEqual((row["mode"], row["index"]), ("seam", 5))
        lane = audit._lane_reader(ROOT)(tuple(row["origin"]), row["bearing"], row["distanceXZ"], "seam-wide")
        point = lane.goal(lane.length/2)
        selected = cp.confirm(row, lane, west_bypass=True)
        self.assertEqual(selected["modelSha256"], "D64760B12D2D2161799C98BAD5EA8A105B78FD2DF7BBCABCB8F83DFD9DB34D4D")
        rates = dict(a=.17, d=-.17)
        pose = replace(snapshot(point, 20.), bearing=158.)
        goal = lane.goal(lane.length)
        plan = audit.approach_plan(point, pose.bearing, goal, rates, split_long_turns=True)
        self.assertEqual(plan["action"], "face")
        self.assertEqual(audit.approach_plan(point, pose.bearing, goal, rates)["action"], "walk")
        start = dict(watchCheckpoint=selected, approach=plan, heading=plan["heading"], terrain=lane.model,
                     watchInterior=dict(nativeProjection=cp.interior_projection(row, point)),
                     goal=None, laneTurnDamping=False, entryHeadingTrim=False)
        self.assertEqual(audit._stage_source(start), "seam-wide")
        audit._approach(start, pose, lane, rates)
        audit._checkpoint(ROOT, start, point, lane, lua=point, preinput=[point, point])
        # An earlier western bypass used a different approach to boulder 106.
        stale = dict(selected, modelSha256="F8849FA9BFAF1C08CC79F1812873BD0D8F7D4A323F1ED43C6E5C59223E05148F")
        with self.assertRaisesRegex(ValueError, "changed Watch checkpoint"):
            audit._checkpoint(ROOT, dict(start, watchCheckpoint=stale), point, lane,
                              lua=point, preinput=[point, point])
        del selected["westBypass"]
        with self.assertRaisesRegex(ValueError, "changed approach"):
            audit._approach(start, pose, lane, rates)
        with self.assertRaises(ValueError):
            audit._checkpoint(ROOT, start, point, lane, lua=point, preinput=[point, point])

    @unittest.skipUnless((ROOT/"seam-01/index.json").is_file(), "Seam archive unavailable")
    def test_detour_only_seam_rebuilds_from_anchor_and_interior(self):
        row = cp.checkpoints(ROOT, seam_detour=True)[6]
        self.assertEqual((row["mode"], row["index"]), ("seam", 5))
        anchor = Position(*row["origin"])
        lane, selected = cp.select(ROOT, anchor, seam_detour=True)
        self.assertIs(selected["seamDetour"], True)
        self.assertEqual(selected["modelSha256"], "B20E577BFB053A1AE14F02AB0AF52D8EDF8B3BB3B40636411EAE0037065A8908")
        start = dict(watchCheckpoint=selected, approach={}, goal=None, laneTurnDamping=False, entryHeadingTrim=False)
        point = lane.goal(lane.length/2)
        for pose in (anchor, point):
            if pose == point:
                start["watchInterior"] = dict(nativeProjection=cp.interior_projection(row, point))
            audit._checkpoint(ROOT, start, pose, lane, lua=pose, preinput=[pose, pose])
            stripped = {k: v for k, v in selected.items() if k != "seamDetour"}
            with self.assertRaises(ValueError):
                audit._checkpoint(ROOT, dict(start, watchCheckpoint=stripped), pose, lane,
                                  lua=pose, preinput=[pose, pose])

    @unittest.skipUnless((ROOT/"watch-01/index.json").is_file(), "Watch archive unavailable")
    def test_stationary_probe_inside_archived_watch_lane(self):
        row = cp.checkpoints(ROOT)[13]
        guard, selected = cp.select(ROOT, Position(*row["origin"]))
        point = guard.goal(guard.length/2)
        start = dict(watchInterior=dict(nativeProjection=cp.interior_projection(row, point)),
                     watchCheckpoint=selected, approach={}, goal=None, laneTurnDamping=False,
                     entryHeadingTrim=False)
        audit._checkpoint(ROOT, start, point, guard, lua=point, preinput=[point, point])
        with self.assertRaises(ValueError):
            cp.locate(cp.checkpoints(ROOT), point)

    @unittest.skipUnless((ROOT/"navigation-live-02/stage-leg22/observations.jsonl").is_file(),
                         "Guarded observations unavailable")
    def test_recorded_selection_window_is_bound_to_sequence_even_at_rest(self):
        # A retrospective selection probe, no claim that the old stage started inside a Watch lane.
        folder = ROOT/"navigation-live-02/stage-leg22"
        review = audit.defense.replay(folder)
        receipts, _ = audit.load(folder/"receipts.json", review["receiptsSha256"])
        first = json.loads((folder/"poses.jsonl").read_bytes().splitlines()[0])
        claim = dict(luaSequence=18949, luaSelectedAt=64913.50, nativeProjection={},
                     luaPosition=dict(x=7164.1899414062, y=871.76000976562, z=3077.58984375))
        point = audit._entry_lua(folder, claim, receipts, review, first["acquired"], interior=True)
        self.assertEqual(asdict(point), claim["luaPosition"])
        for seq in (18948, 18950):
            with self.assertRaisesRegex(ValueError, "latest consumed"):
                audit._entry_lua(folder, dict(claim, luaSequence=seq), receipts, review, first["acquired"],
                                 interior=True)
