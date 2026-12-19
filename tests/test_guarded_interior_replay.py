"""Offline entry checks for a single Watch interior selection."""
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
        point = audit._interior_lua(folder, claim, receipts, review, first["acquired"])
        self.assertEqual(asdict(point), claim["luaPosition"])
        for seq in (18948, 18950):
            with self.assertRaisesRegex(ValueError, "latest consumed"):
                audit._interior_lua(folder, dict(claim, luaSequence=seq), receipts, review, first["acquired"])
