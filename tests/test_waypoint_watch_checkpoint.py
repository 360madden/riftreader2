"""A checkpoint can identify one reviewed lane, never an implied completed trip."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from scripts import waypoint_seam_detour as detour, waypoint_watch_checkpoint as cp, waypoint_wide_seam as wide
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
    def test_bypass_is_explicit_exclusive_and_cannot_mix_floors(self):
        terrain = guard()
        position = Position(*ROW["origin"])
        for flags in [dict(west_bypass=x) for x in (0, 1, None, "yes")] + [
                dict(seam_detour=True, west_bypass=True)]:
            with self.subTest(flags=flags), self.assertRaisesRegex(ValueError, "boolean|one Watch"):
                cp.checkpoints(ROOT, **flags)
            with self.subTest(flags=flags), self.assertRaisesRegex(ValueError, "boolean|one Watch"):
                cp.select(ROOT, position, **flags)
            with self.subTest(flags=flags), self.assertRaisesRegex(ValueError, "boolean|one Watch"):
                cp.confirm(ROW, terrain, **flags)
        with redirect_stderr(StringIO()), self.assertRaises(SystemExit):
            cp.main([str(ROOT), "--at", "0", "10", "0", "--west-bypass", "--seam-detour"])
        with self.assertRaisesRegex(ValueError, "bypass floor"):
            cp.confirm(ROW, terrain, west_bypass=True)
        for edit in (dict(wideSeamSha256=cp.route.seam.WIDE_FLOOR),
                     dict(meshSha256=cp.route.seam.WIDE_FLOOR)):
            with patch.dict(terrain.model, edit):
                for flags in ({}, dict(seam_detour=True), dict(west_bypass=True)):
                    with self.assertRaisesRegex(ValueError, "bypass floor"):
                        cp.confirm(ROW, terrain, **flags)
        for field in ("BYPASS_MODELS", "DETOUR_MODELS"):
            with patch.object(cp, field, getattr(cp, field)[::-1]), self.assertRaisesRegex(ValueError, "pins"):
                cp.checkpoints(ROOT, west_bypass=True)
        # The previous first wide guide started at West 2 and doubled back.
        old = "17D3FC1294E3C166E2DBCD01C1055AB2B66F65E7810C8DCD95106DEE82349EE3"
        with patch.object(cp, "BYPASS_MODELS", (old, *cp.BYPASS_MODELS[1:])), \
                self.assertRaisesRegex(ValueError, "pins"):
            cp.checkpoints(ROOT, west_bypass=True)

    def test_detour_requires_explicit_boolean_and_the_exact_selected_model(self):
        position = Position(*ROW["origin"])
        terrain = guard()
        for invalid in (0, 1, "yes", None):
            with self.subTest(invalid=invalid), self.assertRaisesRegex(ValueError, "boolean"):
                cp.checkpoints(ROOT, seam_detour=invalid)
            with self.subTest(invalid=invalid), self.assertRaisesRegex(ValueError, "boolean"):
                cp.select(ROOT, position, seam_detour=invalid)
            with self.subTest(invalid=invalid), self.assertRaisesRegex(ValueError, "boolean"):
                cp.confirm(ROW, terrain, seam_detour=invalid)
        self.assertNotIn("seamDetour", cp.confirm(ROW, terrain))
        for edit in ({}, dict(index=0), dict(index=True), dict(index=12), dict(mode="watch")):
            with self.subTest(edit=edit), self.assertRaisesRegex(ValueError, "alternate"):
                cp.confirm(dict(ROW, **edit), terrain, seam_detour=True)
        with patch.object(cp, "DETOUR_MODELS", cp.DETOUR_MODELS[::-1]), self.assertRaisesRegex(ValueError, "pins"):
            cp.checkpoints(ROOT, seam_detour=True)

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

    def test_reacquire_keeps_the_whole_disk_on_one_side_of_the_boundary(self):
        for z, interior in ((0., False), (.289482, False), (.29, False), (.310001, True), (1., True)):
            row, selected = cp.reacquire([ROW], Position(0., 10., z))
            self.assertIs(row, ROW)
            self.assertIs(selected, interior)
        # Ordinary anchor matching tests the center only. A rejected disk
        # must never fall through to an interior match.
        self.assertIs(cp.locate([ROW], Position(0., 10., .291778)), ROW)
        with patch.object(cp, "locate", side_effect=AssertionError):
            for z in (.290001, .291778, .30, .305, .31):
                with self.subTest(z=z), self.assertRaisesRegex(ValueError, "anchor disk"):
                    cp.reacquire([ROW], Position(0., 10., z))
        for x, z in ((.291778, 1.), (0., 1.69), (0., 2.), (1., 1.)):
            with self.assertRaises(ValueError):
                cp.reacquire([ROW], Position(x, 10., z))

    def test_reacquire_rejects_overlaps_bad_guides_and_bridge_proximity(self):
        origin = Position(*ROW["origin"])
        crossing = dict(ROW, origin=[-1., 10., 0.], goalXYZ=[1., 10., 0.], bearing=90.)
        nearby = dict(ROW, origin=[.305, 10., 0.], goalXYZ=[.305, 10., 2.])
        for rows in ([], [ROW, ROW], [ROW, crossing], [ROW, nearby], [{}], [dict(ROW, mode="unknown")],
                     [dict(ROW, bearing=90.)], [dict(ROW, index=True)], [dict(ROW, distanceXZ=math.nan)]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                cp.reacquire(rows, origin)
        for displaced in (None, Position(math.nan, 0., 0.), Position(True, 10., 0.)):
            with self.assertRaises(ValueError):
                cp.reacquire([ROW], displaced)
        with patch.object(cp, "TIP", (.305, 10., 0.)), self.assertRaisesRegex(ValueError, "bridge stopped"):
            cp.reacquire([ROW], origin)

    def test_reacquire_cli_rechecks_the_selected_model_and_never_resumes(self):
        terrain = guard()
        terrain.check.return_value = dict(heightBound=.01)
        base = [str(ROOT), "--reacquire", "--at", "0", "10"]
        with patch.object(cp, "checkpoints", return_value=[ROW]), \
                patch.object(cp, "TerrainFeedback", return_value=terrain) as build:
            with redirect_stderr(StringIO()), self.assertRaises(SystemExit):
                cp.main([*base, "1", "--interior"])
            with redirect_stdout(StringIO()) as out:
                self.assertEqual(cp.main([*base, ".291778"]), 1)
            self.assertNotIn("checkpoint", json.loads(out.getvalue()))
            build.assert_not_called()
            for z, interior in ((".289482", False), ("1", True)):
                with redirect_stdout(StringIO()) as out:
                    self.assertEqual(cp.main([*base, z]), 0)
                report = json.loads(out.getvalue())
                self.assertIs(report["interior"], interior)
                self.assertEqual("projection" in report, interior)
                self.assertEqual(report["checkpoint"], cp.confirm(ROW, terrain))
                self.assertTrue(report["STOP"] and report["reacquire"])
                self.assertFalse(report["automaticResume"] or report["executionEligible"] or report["inputSent"])
            with patch.object(cp, "select", return_value=(terrain, {})), redirect_stdout(StringIO()) as out:
                self.assertEqual(cp.main([*base, "1"]), 1)
            self.assertIn("changed Watch checkpoint", json.loads(out.getvalue())["reason"])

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
    @unittest.skipUnless((ROOT/wide.FLOOR).is_file(), "LEGION wide terrain unavailable")
    def test_bypass_matches_all_stopped_models_and_preserves_final_fence(self):
        from scripts import waypoint_bridge_course as bridge
        original = cp.checkpoints(ROOT)
        prefix, _, _ = bridge._west(ROOT)
        expected, report = wide.replace_seam(ROOT, prefix)
        self.assertEqual(report["modelsSha256"], wide.MODELS)
        with patch.object(wide, "build", side_effect=AssertionError), \
                patch.object(cp, "TerrainFeedback", wraps=cp.TerrainFeedback) as build:
            rows = cp.checkpoints(ROOT, west_bypass=True)
            build.assert_not_called()
            self.assertEqual(len(rows), 36)
            self.assertEqual(rows[0], original[0])
            self.assertEqual(rows[17:], original[13:])
            self.assertEqual([r["index"] for r in rows[1:17]], list(range(1, 17)))
            self.assertEqual(rows[1]["origin"], list(cp.WEST[1]))
            self.assertLess(abs(cp.route.heading_error(rows[1]["bearing"], rows[0]["bearing"])), 70.)
            with self.assertRaisesRegex(ValueError, "alternate"):
                cp.confirm(original[1], prefix[1][2], west_bypass=True)
            self.assertTrue(all(a["goalXYZ"] == b["origin"] for a, b in zip(rows, rows[1:])))
            for i, (row, (p, goal, reference)) in enumerate(zip(rows, expected, strict=True)):
                with self.subTest(i=i):
                    self.assertEqual(set(row), set(cp.FIELDS))
                    lane, selected = cp.select(ROOT, p, west_bypass=True)
                    self.assertEqual(build.call_count, i+1)
                    self.assertEqual(selected, dict(mode=row["mode"], index=row["index"], westBypass=True,
                        modelSha256=cp.route.model_digest(reference.model), maximumForwardMs=reference.forward_limit))
                    self.assertEqual(lane.goal(lane.length), goal)
                    inside = lane.goal(lane.length/2)
                    self.assertIs(cp.locate(rows, inside, interior=True), row)
                    self.assertEqual(lane.floor, reference.floor)
                    if row["mode"] == "seam":
                        self.assertEqual(lane.floor, ROOT/wide.FLOOR)
                        for flags in ({}, dict(seam_detour=True)):
                            with self.assertRaisesRegex(ValueError, "bypass floor"):
                                cp.confirm(row, lane, **flags)
                    with patch.dict(lane.model, scope="changed"), self.assertRaisesRegex(ValueError, "alternate"):
                        cp.confirm(row, lane, west_bypass=True)
        self.assertEqual(selected["modelSha256"], cp.FOOT_MODEL)
        edge = max(x for x, _ in lane.model["envelopeXZ"])
        with patch.object(cp, "CENTER_LIMIT", edge), self.assertRaisesRegex(ValueError, "bridge"):
            cp.confirm(rows[-1], lane, west_bypass=True)
        for interior in (False, True):
            with self.assertRaisesRegex(ValueError, "bridge"):
                cp.select(ROOT, Position(*cp.TIP), west_bypass=True, interior=interior)

    @unittest.skipUnless((ROOT/wide.FLOOR).is_file(), "LEGION wide terrain unavailable")
    def test_bypass_restart_positions_near_the_interior_limits_are_unique(self):
        rows = cp.checkpoints(ROOT, west_bypass=True)
        for row in rows:
            # Position matching uses only XZ. The caller still has to check Y.
            x, y, z = row["origin"]
            self.assertEqual(cp.reacquire(rows, Position(x, y, z)), (row, False))
            angle = math.radians(row["bearing"])
            s, c = math.sin(angle), math.cos(angle)
            length = row["distanceXZ"]
            for along in (.311, length/2, length-.311):
                for side in (-.289, 0., .289):
                    point = Position(x+along*s+side*c, y, z+along*c-side*s)
                    self.assertIs(cp.locate(rows, point, interior=True), row)
                    self.assertEqual(cp.reacquire(rows, point), (row, True))
        with self.assertRaisesRegex(ValueError, "bridge stopped"):
            cp.reacquire(rows, Position(*cp.TIP))

    @unittest.skipUnless((ROOT/wide.FLOOR).is_file(), "LEGION wide terrain unavailable")
    def test_bypass_interior_cli_and_geometry_veto(self):
        rows = cp.checkpoints(ROOT, west_bypass=True)
        row = rows[7]
        p = Position(*row["origin"])
        for flags in ({}, dict(seam_detour=True)):
            with self.assertRaisesRegex(ValueError, "one Watch"):
                cp.select(ROOT, p, **flags)
        with self.assertRaisesRegex(ValueError, "height"):
            cp.select(ROOT, Position(p.x, p.y+1., p.z), west_bypass=True)
        lane, selection = cp.select(ROOT, p, west_bypass=True)
        at = lane.goal(.8)
        args = [str(ROOT), "--west-bypass", "--interior", "--at", str(at.x), str(at.y), str(at.z)]
        with redirect_stdout(StringIO()) as out:
            self.assertEqual(cp.main(args), 0)
        result = json.loads(out.getvalue())
        self.assertTrue(result["STOP"] and result["westBypass"] and result["interior"])
        self.assertNotIn("seamDetour", result)
        self.assertFalse(result["automaticResume"] or result["inputSent"] or result["executionEligible"])
        self.assertEqual(result["checkpoint"], selection)
        self.assertEqual(result["projection"], cp.interior_projection(row, at))
        with patch.object(wide, "LEGS", ((7155.51, 3070.8, 4), *wide.LEGS[1:])):
            with self.assertRaisesRegex(ValueError, "geometry"):
                cp.checkpoints(ROOT, west_bypass=True)

    def test_detour_reconstructs_one_full_model_at_a_time_and_keeps_both_fences(self):
        original = cp.checkpoints(ROOT)
        with patch.object(detour, "replace_seam", side_effect=AssertionError), \
                patch.object(cp, "TerrainFeedback", wraps=cp.TerrainFeedback) as build:
            rows = cp.checkpoints(ROOT, seam_detour=True)
            build.assert_not_called()
            self.assertEqual(len(rows), 32)
            self.assertTrue(all(set(row) == set(cp.FIELDS) for row in rows))
            self.assertEqual(rows[:5], original[:5])
            self.assertEqual(rows[13:], original[13:])
            self.assertTrue(all(a["goalXYZ"] == b["origin"] for a, b in zip(rows, rows[1:])))
            self.assertEqual([tuple(r["goalXYZ"][::2]) for r in rows[5:13]], list(detour.TARGETS))
            pins = []
            for offset in (0, *range(2, 14), 31):
                row = rows[offset]
                count = build.call_count
                terrain, details = cp.select(ROOT, Position(*row["origin"]), seam_detour=True)
                self.assertEqual(build.call_count, count+1)
                self.assertIs(details["seamDetour"], True)
                self.assertEqual(details, cp.confirm(row, terrain, seam_detour=True))
                if row["mode"] == "seam":
                    pins.append(details["modelSha256"])
                if offset == 5:
                    self.assertEqual(details["maximumForwardMs"], 110)
                    with self.assertRaisesRegex(ValueError, "checkpoint terrain mismatch"):
                        cp.confirm(original[offset], terrain, seam_detour=True)
                with patch.dict(terrain.model, scope="changed"), self.assertRaisesRegex(ValueError, "alternate"):
                    cp.confirm(row, terrain, seam_detour=True)
            self.assertEqual(cp.route._digest(pins), detour.MODELS)
            self.assertEqual(details["modelSha256"], cp.FOOT_MODEL)
            edge = max(x for x, _ in terrain.model["envelopeXZ"])
            with patch.object(cp, "CENTER_LIMIT", edge), self.assertRaisesRegex(ValueError, "bridge"):
                cp.confirm(row, terrain, seam_detour=True)
            with self.assertRaisesRegex(ValueError, "bridge"):
                cp.select(ROOT, Position(*cp.TIP), seam_detour=True)
        with patch.object(detour, "TARGETS", ((7172.31, 3069.2), *detour.TARGETS[1:])):
            with self.assertRaisesRegex(ValueError, "geometry"):
                cp.checkpoints(ROOT, seam_detour=True)
            self.assertEqual(cp.checkpoints(ROOT), original)

    def test_alternate_interior_and_cli_keep_independent_checks(self):
        rows = cp.checkpoints(ROOT, seam_detour=True)
        row = rows[6]
        p = Position(*row["origin"])
        with self.assertRaisesRegex(ValueError, "one Watch"):
            cp.select(ROOT, p)
        with self.assertRaisesRegex(ValueError, "anchor"):
            cp.select(ROOT, p, interior=True, seam_detour=True)
        with self.assertRaisesRegex(ValueError, "height"):
            cp.select(ROOT, Position(p.x, p.y+1, p.z), seam_detour=True)
        terrain, details = cp.select(ROOT, p, seam_detour=True)
        at = terrain.goal(.8)
        args = [str(ROOT), "--seam-detour", "--at", str(at.x), str(at.y), str(at.z)]
        with redirect_stdout(StringIO()) as out:
            self.assertEqual(cp.main(args), 1)
        self.assertTrue(json.loads(out.getvalue())["STOP"])
        with redirect_stdout(StringIO()) as out:
            self.assertEqual(cp.main([*args, "--interior"]), 0)
        result = json.loads(out.getvalue())
        self.assertTrue(result["STOP"] and result["seamDetour"] and result["interior"])
        self.assertFalse(result["automaticResume"] or result["inputSent"] or result["executionEligible"])
        self.assertEqual(result["checkpoint"], details)
        self.assertEqual(result["projection"], cp.interior_projection(row, at))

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
