"""A checkpoint can identify one reviewed lane, never an implied completed trip."""
from contextlib import redirect_stdout
from io import StringIO
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from scripts import waypoint_watch_checkpoint as cp
from scripts.movement_controller import Position
from tests.test_waypoint_grade_pulse import fixture

ROOT = Path(__file__).resolve().parents[1]/"artifacts/patch-recovery/patch-20261219-01"
AT = Position(7164.19189453125, 871.771484375, 3075.890625)
ROW = dict(mode="seam", index=1, origin=[0., 10., 0.], goalXYZ=[0., 10., 2.],
           bearing=0., distanceXZ=2.)


def guard():
    model = dict(fixture(), **ROW, directSeamSha256=cp.route.seam.INDEX, references=[])
    result = Mock(model=model, length=2.)
    result.goal.return_value = Position(*ROW["goalXYZ"])
    return result


class CheckpointTests(unittest.TestCase):
    def test_exactly_one_anchor_no_skip_or_crossing(self):
        origin = Position(*ROW["origin"])
        self.assertIs(cp.locate([ROW], Position(.30, 10., 0.)), ROW)
        for rows, point, expected in (
                ([], origin, "one Watch"), ([ROW, ROW], origin, "one Watch"),
                ([ROW], Position(.30001, 10., 0.), "one Watch"),
                ([ROW], Position(0., 10., 1.), "one Watch"),
                ([dict(ROW, origin=cp.route.END)], Position(*cp.route.END), "bridge stopped"),
                ([ROW], Position(math.nan, 10., 0.), "invalid"),
                ([ROW], Position(False, 10., 0.), "invalid"),
                ([ROW], Position(0., math.inf, 0.), "invalid"), ([ROW], None, "invalid")):
            with self.subTest(point=point), self.assertRaisesRegex(ValueError, expected):
                cp.locate(rows, point)

    def test_rebuild_uses_only_pinned_source_and_observed_height(self):
        terrain = guard()
        p = Position(0., 10., 0.)
        with patch.object(cp, "checkpoints", return_value=[ROW]), \
                patch.object(cp, "TerrainFeedback", return_value=terrain) as build:
            fresh, selection = cp.select(ROOT, p)
            self.assertIs(terrain, fresh)
            self.assertEqual(selection["index"], 1)
            self.assertEqual(selection["mode"], "seam")
            self.assertEqual(build.call_args.args[0], ROOT/"seam-01/terrain.obj")
            self.assertEqual(build.call_args.kwargs, dict(lateral=1., padding=1.75, seam_root=ROOT))
            terrain.check.assert_called_once_with(p)
            terrain.check.side_effect = ValueError("height unresolved")
            with self.assertRaisesRegex(ValueError, "height"):
                cp.select(ROOT, Position(0., 11., 0.))

    def test_changed_station_inventory_or_grade_does_not_match(self):
        for edit in (dict(directSeamSha256=cp.west.PROJECTION), dict(origin=[.2, 10., 0.]),
                     dict(goalXYZ=[0., 10., 2.1]), dict(bearing=360.), dict(distanceXZ=2.01),
                     dict(STOP=False), dict(minimumObstacleXZ=.3)):
            terrain = guard()
            terrain.model.update(edit)
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                cp.confirm(ROW, terrain)
        terrain = guard()
        terrain.goal.return_value = Position(0., 10.0001, 2.)
        with self.assertRaisesRegex(ValueError, "mismatch"):
            cp.confirm(ROW, terrain)

    def test_displaced_mesh_and_missing_root_stop(self):
        with patch.object(cp, "read_mesh", return_value=([], "digest")), \
                patch.object(cp, "floor_sampler", return_value=lambda x, z: 870.):
            with self.assertRaisesRegex(ValueError, "geometry"):
                cp.checkpoints(ROOT)
        with TemporaryDirectory() as root, redirect_stdout(StringIO()) as out:
            self.assertEqual(cp.main([root, "--at", "0", "10", "0"]), 1)
        result = json.loads(out.getvalue())
        self.assertTrue(result["STOP"])
        self.assertFalse(result["automaticResume"] or result["executionEligible"])
        self.assertNotIn("checkpoint", result)


@unittest.skipUnless((ROOT/"watch-01/index.json").is_file(), "LEGION archive unavailable")
class ArchiveTests(unittest.TestCase):
    def test_connections_and_seam_match_full_source_model(self):
        rows = cp.checkpoints(ROOT)
        self.assertEqual(len(rows), 31)
        self.assertEqual([row["mode"] for row in rows], ["west"]*2+["seam"]*11+["watch"]*18)
        for row, following in zip(rows, rows[1:]):
            self.assertEqual(row["goalXYZ"], following["origin"])
        self.assertEqual(tuple(rows[-1]["goalXYZ"]), cp.route.END)
        self.assertEqual(tuple(rows[13]["origin"]), cp.route.HANDOFF)
        for offset, expected in ((0, 150), (1, 150), (2, 150), (5, 100), (7, 120),
                                 (13, 150), (30, 150)):
            p = AT if offset == 0 else Position(*rows[offset]["origin"])
            terrain, checkpoint = cp.select(ROOT, p)
            self.assertEqual(checkpoint["maximumForwardMs"], expected)
            self.assertEqual(checkpoint["index"], rows[offset]["index"])
            self.assertEqual(terrain.goal(terrain.length), Position(*rows[offset]["goalXYZ"]))
        with self.assertRaisesRegex(ValueError, "height"):
            cp.select(ROOT, Position(AT.x, AT.y+1., AT.z))
        with self.assertRaisesRegex(ValueError, "bridge"):
            cp.select(ROOT, Position(*cp.route.END))
