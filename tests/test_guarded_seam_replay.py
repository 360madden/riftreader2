"""Offline source selection for guarded seam motion and both trajectory audits."""
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
from pathlib import Path
import unittest
from unittest.mock import patch

from scripts import guarded_terrain_waypoint as command
from scripts import replay_guarded_terrain_course as audit
from scripts import waypoint_seam_reference as seam
from scripts import waypoint_watch_reference as watch

ROOT = audit.wp.ROOT/"artifacts/patch-recovery/patch-20261219-01"
START = (7167.748416632669, 871.7831762110117, 3074.1046582920662)


class SeamReplayTests(unittest.TestCase):
    def test_watch_requires_both_exact_inventories(self):
        pins = {k: dict(referenceSha256=seam.INDEX) for k in seam.DIRECT}
        pins.update({k: dict(referenceSha256=watch.INDEX) for k in watch.DIRECT})
        model = dict(meshSha256=watch.FLOOR, directWatchSha256=watch.INDEX, obstacleXZ=pins)
        self.assertEqual(audit._lane_source(model), "watch")
        for key in pins:
            copy = deepcopy(model)
            del copy["obstacleXZ"][key]
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "signature"):
                audit._lane_source(copy)
        for edit in (dict(directSeamSha256=seam.INDEX), dict(directWestSha256=None),
                     dict(meshSha256=seam.FLOOR), dict(directWatchSha256=seam.INDEX)):
            with self.assertRaisesRegex(ValueError, "signature"):
                audit._lane_source(dict(model, **edit))

    def test_exact_sources_and_categories(self):
        model = dict(meshSha256=seam.FLOOR, directSeamSha256=seam.INDEX,
                     obstacleXZ={k: dict(referenceSha256=seam.INDEX) for k in seam.DIRECT})
        self.assertEqual(audit._lane_source(model), "seam")
        invalid = [dict(model, directWestSha256=seam.west.PROJECTION),
                   dict(model, directSeamSha256=None), dict(model, meshSha256=seam.west.FLOOR),
                   dict(model, directSeamSha256=seam.INDEX.lower())]
        for name in seam.DIRECT:
            changed = deepcopy(model)
            changed["obstacleXZ"][name]["referenceSha256"] = seam.west.PROJECTION
            invalid.append(changed)
        del model["directSeamSha256"]
        invalid.extend([model, dict(meshSha256=seam.FLOOR, obstacleXZ={})])
        for altered in invalid:
            with self.subTest(model=altered), self.assertRaisesRegex(ValueError, "signature"):
                audit._lane_source(altered)

    def test_reader_uses_fixed_files_and_keeps_the_source_in_the_cache_key(self):
        with patch.object(audit, "TerrainFeedback") as build:
            lane = audit._lane_reader(ROOT)
            for name in ("seam", "west", "transfer", "watch", "seam"):
                lane(START, 96.18, 2.36, name)
            self.assertEqual(build.call_count, 4)
            seam_call, west_call, old, watch_call = build.call_args_list
            self.assertEqual(seam_call.args[0], ROOT/"seam-01/terrain.obj")
            self.assertEqual(west_call.args[0], ROOT/"livecheck-position-01/terrain-6912-3072.obj")
            self.assertEqual(old.args, west_call.args)
            self.assertEqual(seam_call.kwargs["seam_root"], ROOT)
            self.assertIsNone(seam_call.kwargs["west_root"])
            self.assertEqual(west_call.kwargs["west_root"], ROOT)
            self.assertIsNone(old.kwargs["west_root"])
            self.assertEqual(watch_call.args[0], ROOT/"watch-01/terrain.obj")
            self.assertEqual(watch_call.kwargs["watch_root"], ROOT)
            self.assertIsNone(watch_call.kwargs["seam_root"])
            with self.assertRaises(ValueError):
                lane(START, 96.18, 2.36, "changed")

    def test_cli_requires_exclusive_source_before_any_client_read(self):
        args = ("--target t --session-file f --unit-key 1 --max-health 2 --zone-id zone "
                "--basis-sha256 b --review-dir r --reviewed-image-sha256 i --output-dir o "
                "--floor a/seam-01/terrain.obj --seam-root a --reference s d "
                "--origin 1 2 3 --lane-bearing 96 --lane-length 2 --station 2").split()
        with patch.object(command, "_load", side_effect=AssertionError), \
                patch.object(command, "TerrainFeedback", side_effect=ValueError("offline")) as build, \
                redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            self.assertEqual(command.main(args), 2)
            self.assertEqual(build.call_args.kwargs["seam_root"], Path("a"))
            self.assertIsNone(build.call_args.kwargs["west_root"])
            with self.assertRaises(SystemExit):
                command.main(args+["--west-root", "a"])
            with self.assertRaises(SystemExit):
                command.main(args+["--watch-root", "a"])
            self.assertEqual(build.call_count, 1)
            self.assertEqual(command.main(["--watch-root" if k == "--seam-root" else k for k in args]), 2)
            self.assertEqual(build.call_args.kwargs["watch_root"], Path("a"))
            self.assertIsNone(build.call_args.kwargs["seam_root"])

    @unittest.skipUnless((ROOT/"watch-01/index.json").is_file(), "Local Watch package unavailable")
    def test_facet_replay_is_a_separate_bounded_checkpoint(self):
        origin = audit.checkpoint.route.END
        lane = audit._lane_reader(ROOT)
        guard = lane(origin, 90., 2., "watch-facets")
        self.assertEqual(audit._lane_source(guard.model), "watch-facets")
        self.assertEqual(guard.model["goalXYZ"], list(audit.checkpoint.TIP))
        for distance, mode in ((2., "watch"), (2.1, "watch-facets")):
            with self.assertRaisesRegex(ValueError, "insufficient"):
                lane(origin, 90., distance, mode)
        forged = deepcopy(guard.model)
        forged["obstacleXZ"]["watch-mesh"]["facetCheck"]["meshSha256"] = audit.checkpoint.FOOT_MODEL
        with self.assertRaisesRegex(ValueError, "facet signature"):
            audit._lane_source(forged)

    @unittest.skipUnless((ROOT/"watch-01/index.json").is_file(), "Local Watch package unavailable")
    def test_last_walking_guide_stops_before_bridge(self):
        lane = audit._lane_reader(ROOT)
        origin = (7219.45-8/3, 871.7761865234374, 3050.)
        guard = lane(origin, 90., 8/3, "watch")
        self.assertEqual(audit._lane_source(guard.model), "watch")
        self.assertGreater(guard.model["minimumObstacleXZ"], .92)
        with self.assertRaisesRegex(ValueError, "insufficient"):
            lane(tuple(guard.model["goalXYZ"]), 90., 1., "watch")

    @unittest.skipUnless((ROOT/"seam-01/index.json").is_file(), "Local seam package unavailable")
    def test_auditor_verifies_real_crossing(self):
        guard = audit._lane_reader(ROOT)(START, 96.18, 2.36, "seam")
        self.assertEqual(audit._lane_source(guard.model), "seam")
        self.assertEqual(guard.floor, ROOT/"seam-01/terrain.obj")
        self.assertTrue(guard.model["STOP"])
        self.assertGreater(guard.goal(guard.length).x, 7168)
        self.assertLess(guard.check(guard.goal(guard.length))["heightBound"], .020327)
