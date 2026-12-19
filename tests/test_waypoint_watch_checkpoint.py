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
    def test_interior_has_strict_ends_and_signed_disk_limit(self):
        point = Position(-.29, 10., .5)
        self.assertIs(cp.locate([ROW], point, interior=True), ROW)
        self.assertEqual(cp.interior_projection(ROW, point), dict(along=.5, lateral=-.29, remaining=1.5))
        for x, z in ((0., 0.), (0., .31), (.2, .30), (0., 1.69), (.2, 1.70),
                     (0., 2.), (.290001, 1.), (-.290001, 1.), (math.nan, 1.), (False, 1.)):
            p = Position(x, 10., z)
            with self.subTest(p=p), self.assertRaises(ValueError):
                cp.interior_projection(ROW, p)
            with self.subTest(p=p), self.assertRaises(ValueError):
                cp.locate([ROW], p, interior=True)
        for z in (.310001, 1.689999):
            self.assertIs(cp.locate([ROW], Position(.29, 10., z), interior=True), ROW)
        for invalid in (1, 0, "true", None):
            with self.subTest(invalid=invalid), self.assertRaisesRegex(ValueError, "boolean"):
                cp.locate([ROW], point, interior=invalid)

    def test_interior_rejects_crossings_anchors_and_partial_overlaps(self):
        p = Position(0., 10., 1.)
        crossing = dict(ROW, origin=[-1., 10., 1.], goalXYZ=[1., 10., 1.], bearing=90.)
        self.assertAlmostEqual(cp.interior_projection(crossing, Position(0., 10., 1.2))["lateral"], -.2)
        anchor = dict(ROW, origin=[.2, 10., 1.], goalXYZ=[.2, 10., 3.])
        parallel = dict(ROW, origin=[.305, 10., 0.], goalXYZ=[.305, 10., 2.])
        for other in (ROW, crossing, anchor, parallel, dict(ROW, bearing=90.)):
            with self.subTest(other=other), self.assertRaises(ValueError):
                cp.locate([ROW, other], p, interior=True)
        with patch.object(cp, "TIP", (.305, 10., 1.)), self.assertRaisesRegex(ValueError, "bridge"):
            cp.locate([ROW], p, interior=True)

    def test_interior_cli_keeps_full_envelope_goal_and_stopped_status(self):
        terrain = guard()
        terrain.check.return_value = dict(along=1., lateral=.1)
        with patch.object(cp, "checkpoints", return_value=[ROW]), \
                patch.object(cp, "TerrainFeedback", return_value=terrain) as build:
            args = [str(ROOT), "--at", ".1", "10", "1"]
            with redirect_stdout(StringIO()) as out:
                self.assertEqual(cp.main(args), 1)
            self.assertNotIn("interior", json.loads(out.getvalue()))
            with self.assertRaisesRegex(ValueError, "boolean"):
                cp.select(ROOT, Position(.1, 10., 1.), interior=1)
            build.assert_not_called()
            with redirect_stdout(StringIO()) as out:
                self.assertEqual(cp.main([*args, "--interior"]), 0)
            result = json.loads(out.getvalue())
            self.assertIs(result["interior"], True)
            self.assertTrue(result["STOP"])
            self.assertFalse(result["automaticResume"] or result["executionEligible"])
            self.assertEqual(result["projection"], dict(along=1., lateral=.1, remaining=1.))
            self.assertEqual(result["checkpoint"], cp.confirm(ROW, terrain))
            self.assertEqual(build.call_args.args[2:], (Position(*ROW["origin"]), 0., 2.))
            self.assertEqual(result["goalXYZ"], ROW["goalXYZ"])
            terrain.check.side_effect = ValueError("height unresolved")
            with self.assertRaisesRegex(ValueError, "height"):
                cp.select(ROOT, Position(.1, 10., 1.), interior=True)

    def test_exactly_one_anchor_no_skip_or_crossing(self):
        origin = Position(*ROW["origin"])
        self.assertIs(cp.locate([ROW], Position(.30, 10., 0.)), ROW)
        for rows, point, expected in (
                ([], origin, "one Watch"), ([ROW, ROW], origin, "one Watch"),
                ([ROW], Position(.30001, 10., 0.), "one Watch"),
                ([ROW], Position(0., 10., 1.), "one Watch"),
                ([dict(ROW, origin=cp.route.END)], Position(*cp.route.END), "bridge stopped"),
                ([dict(ROW, origin=cp.TIP)], Position(*cp.TIP), "bridge stopped"),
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
    def test_seam_and_watch_interiors_rebuild_original_envelope(self):
        rows = cp.checkpoints(ROOT)
        for index in (2, 13, 31):
            row = rows[index]
            terrain, original = cp.select(ROOT, Position(*row["origin"]))
            p = terrain.goal(terrain.length/2)
            with self.assertRaises(ValueError):
                cp.locate(rows, p)
            self.assertIs(cp.locate(rows, p, interior=True), row)
            rebuilt, token = cp.select(ROOT, p, interior=True)
            self.assertEqual(token, original)
            self.assertEqual(rebuilt.goal(rebuilt.length), Position(*row["goalXYZ"]))
            proj = cp.interior_projection(row, p)
            checked = rebuilt.check(p)
            self.assertEqual((proj["along"], proj["lateral"]), (checked["along"], checked["lateral"]))
            self.assertAlmostEqual(proj["remaining"], terrain.length/2)

    def test_connections_and_seam_match_full_source_model(self):
        rows = cp.checkpoints(ROOT)
        self.assertEqual(len(rows), 32)
        self.assertEqual([row["mode"] for row in rows], ["west"]*2+["seam"]*11+["watch"]*19)
        for row, following in zip(rows, rows[1:]):
            self.assertEqual(row["goalXYZ"], following["origin"])
        self.assertEqual(tuple(rows[-2]["goalXYZ"]), cp.route.END)
        self.assertEqual(tuple(rows[-1]["goalXYZ"]), cp.TIP)
        self.assertEqual(tuple(rows[13]["origin"]), cp.route.HANDOFF)
        for offset, expected in ((0, 150), (1, 150), (2, 150), (5, 100), (7, 120),
                                 (13, 150), (30, 150), (31, 150)):
            p = AT if offset == 0 else Position(*rows[offset]["origin"])
            terrain, checkpoint = cp.select(ROOT, p)
            self.assertEqual(checkpoint["maximumForwardMs"], expected)
            self.assertEqual(checkpoint["index"], rows[offset]["index"])
            self.assertEqual(terrain.goal(terrain.length), Position(*rows[offset]["goalXYZ"]))
        with self.assertRaisesRegex(ValueError, "height"):
            cp.select(ROOT, Position(AT.x, AT.y+1., AT.z))
        with self.assertRaisesRegex(ValueError, "bridge"):
            cp.select(ROOT, Position(*cp.TIP))

    def test_final_flat_keeps_deck_margin_and_stops_on_drift(self):
        terrain, check = cp.select(ROOT, Position(*cp.route.END))
        self.assertEqual(check["modelSha256"], cp.FOOT_MODEL)
        self.assertEqual(check["index"], 30)
        mesh = terrain.model["obstacleXZ"]["watch-mesh"]
        self.assertEqual(mesh["count"], 498)
        self.assertEqual(mesh["id"][:2], [384, 31472])
        self.assertAlmostEqual(mesh["gap"], .38791106344583515)
        facet = mesh["facetCheck"]
        self.assertEqual(facet["faceCount"], 652)
        self.assertEqual(facet["faceIndex"], 461)
        self.assertLess(facet["broadGap"], 0.)
        self.assertAlmostEqual(facet["faceGap"], 1.29705395644)
        row = cp.checkpoints(ROOT)[-1]
        edge = max(x for x, _ in terrain.model["envelopeXZ"])
        self.assertLess(edge, cp.CENTER_LIMIT)
        with patch.object(cp, "CENTER_LIMIT", edge), self.assertRaisesRegex(ValueError, "bridge"):
            cp.confirm(row, terrain)
        facet["faceCount"] -= 1
        with self.assertRaisesRegex(ValueError, "bridge"):
            cp.confirm(row, terrain)
