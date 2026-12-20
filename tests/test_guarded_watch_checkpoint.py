"""Exercise one positional approach with a synthetic foreground owner."""
from contextlib import redirect_stderr
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from scripts import guarded_terrain_waypoint as stage, replay_guarded_terrain_course as replay
from scripts import waypoint_watch_checkpoint as cp
from tests.test_waypoint_watch_checkpoint import guard, ROW


class CheckpointStageTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.window = SimpleNamespace(root=self.root, key=10, review={"imageSha256":"test"}, defend=False,
                                      stream=Mock(), last=SimpleNamespace(frame={"player": dict(
                                          id="u000000000000000A", player=True, coordX=0, coordY=10, coordZ=0)}))
        self.adapter = Mock(host="LEGION", selection={}, binding={})
        self.adapter.turn_rates.return_value = dict(a=.17, d=-.18)
        self.pose = stage.wp.Snapshot(stage.wp.Position(0., 10., 0.), 90., 1., "mock")
        self.lane = guard()
        self.lane.origin = self.pose.position
        self.enterContext(patch.object(cp, "checkpoints", return_value=[ROW]))
        self.build = self.enterContext(patch.object(cp, "TerrainFeedback", return_value=self.lane))
        self.zone = self.enterContext(patch.object(stage, "native_zone", return_value=dict(zoneIdCandidate=cp.ZONE)))
        self.gate = stage.MotionGate(self.window, Mock())
        self.enterContext(patch.object(stage, "MotionGate", return_value=self.gate))
        self.gate.observe_during = Mock(side_effect=lambda f, *a, **kw: f(*a, **kw))
        self.gate.idle = Mock()
        self.window.stream.caught_up.return_value = True
        self.original_pair = stage.wp.read_stationary_pair
        self.read = self.enterContext(patch.object(stage.wp, "read_stationary_pair",
                                                   return_value=(self.pose, self.pose)))
        for op in ("align_heading", "run_leg"):
            self.enterContext(patch.object(stage.wp, op, side_effect=AssertionError))

    def run_one(self, **options):
        return stage.run_stage(self.adapter, self.window, None, cp.ZONE,
                               approach=True, damp_lane=True, next_watch_root=self.root, **options)

    def midlane(self, z=1.):
        self.window.last.frame.update(sequence=23)
        self.window.last.frame["player"]["coordZ"] = z
        self.read.return_value = (stage.wp.Snapshot(stage.wp.Position(0., 10., z), 0., 2., "mock"),)*2

    def test_interior_run_requires_explicit_mode_and_rechecks_remaining_lane(self):
        self.midlane()
        with self.assertRaisesRegex(ValueError, "one Watch"):
            self.run_one()
        result = self.run_one(watch_interior=True)
        self.assertFalse(result["inputSent"])
        self.assertEqual(result["approach"]["action"], "walk")
        self.assertEqual(result["approach"]["station"], dict(x=0., y=10., z=2.))
        interior = dict(luaSequence=23, luaPosition=dict(x=0., y=10., z=1.),
                        luaSelectedAt=result["watchInterior"]["luaSelectedAt"],
                        nativeProjection=dict(along=1., lateral=0., remaining=1.))
        self.assertGreater(interior["luaSelectedAt"], 0)
        self.assertEqual(result["watchInterior"], interior)
        self.assertEqual(json.loads((self.root/"start.json").read_bytes())["watchInterior"], interior)
        with self.assertRaisesRegex(stage.DefenseError, "interior-moved"):
            self.gate.watch_entry(stage.wp.Position(.04, 10., 1.))
        self.adapter.pulse.assert_not_called()

    def test_interior_cannot_fall_back_to_anchor_or_cross_an_end_boundary(self):
        for z in (0., .301, .31, 1.70, 2.):
            self.midlane(z)
            with self.subTest(z=z), self.assertRaises(ValueError):
                self.run_one(watch_interior=True)
        self.midlane(.32)
        self.read.return_value = (stage.wp.Snapshot(stage.wp.Position(0., 10., .305), 0., 2., "mock"),)*2
        with self.assertRaises(ValueError):
            self.run_one(watch_interior=True)
        self.gate.idle.assert_not_called()
        self.adapter.pulse.assert_not_called()

    def test_reacquire_selects_one_wholly_inside_anchor_and_rechecks_every_pose(self):
        self.midlane(.28)
        result = self.run_one(watch_reacquire=True)
        start = json.loads((self.root/"start.json").read_bytes())
        self.assertIs(start["watchReacquire"], True)
        self.assertNotIn("watchInterior", start)
        self.assertTrue(start["positionInterlock"])
        self.assertEqual(result["watchAnchor"], start["watchAnchor"])
        self.assertEqual(start["watchAnchor"]["luaPosition"], dict(x=0., y=10., z=.28))
        self.assertEqual(start["watchAnchor"]["luaSequence"], 23)
        self.assertEqual(result["approach"]["action"], "walk")
        self.assertFalse(result["inputSent"])
        self.gate.watch_entry(stage.wp.Position(0., 10., .285))
        # 0.295 agrees to .02 but its disk no longer fits within the anchor.
        with self.assertRaises(ValueError):
            self.gate.watch_entry(stage.wp.Position(0., 10., .295))
        with self.assertRaisesRegex(stage.DefenseError, "anchor-moved"):
            self.gate.watch_entry(stage.wp.Position(0., 10., .25))
        self.adapter.pulse.assert_not_called()

    def test_reacquire_uses_the_remaining_lane_when_strictly_inside(self):
        self.midlane(1.1)
        result = self.run_one(watch_reacquire=True)
        self.assertIs(result["watchReacquire"], True)
        self.assertNotIn("watchAnchor", result)
        self.assertAlmostEqual(result["watchInterior"]["nativeProjection"]["remaining"], .9)
        self.assertEqual(result["approach"]["station"], dict(x=0., y=10., z=2.))
        self.assertIs(result["inputSent"], False)
        self.adapter.pulse.assert_not_called()

    def test_reacquire_passes_the_reviewed_heading_to_the_trimmed_walk(self):
        self.midlane()
        self.window.defend = True
        with patch.object(stage.wp, "run_leg", side_effect=ValueError("simulated walk")) as run, \
                self.assertRaisesRegex(ValueError, "simulated walk"):
            self.run_one(watch_reacquire=True)
        self.assertIs(run.call_args.kwargs["entry_trim"], True)
        self.assertEqual(run.call_args.kwargs["reviewed_heading"], 0.)
        self.adapter.pulse.assert_not_called()

    def test_explicit_interior_preserves_the_original_steering(self):
        self.midlane()
        self.window.defend = True
        with patch.object(stage.wp, "run_leg", side_effect=ValueError("simulated walk")) as run, \
                self.assertRaisesRegex(ValueError, "simulated walk"):
            self.run_one(watch_interior=True)
        self.assertIs(run.call_args.kwargs["entry_trim"], True)
        self.assertIsNone(run.call_args.kwargs["reviewed_heading"])
        self.adapter.pulse.assert_not_called()

    def test_reacquire_requires_a_unique_current_pose_and_two_consistent_native_reads(self):
        for z in (.291778, .305, .31, 1.7, 1.999, 2.4):
            self.midlane(z)
            with self.subTest(z=z), self.assertRaises(ValueError):
                self.run_one(watch_reacquire=True)
        self.read.assert_not_called()
        for z, bad in ((.289, .291), (.32, .309)):
            for index in (0, 1):
                self.midlane(z)
                pair = list(self.read.return_value)
                pair[index] = stage.wp.Snapshot(stage.wp.Position(0., 10., bad), 0., 1., "other")
                self.read.return_value = tuple(pair)
                with self.subTest(z=z, index=index), self.assertRaises(ValueError):
                    self.run_one(watch_reacquire=True)
        self.assertFalse((self.root/"start.json").exists())
        self.gate.idle.assert_not_called()
        self.adapter.pulse.assert_not_called()

    def test_reacquire_requires_an_explicit_new_watch_selection(self):
        for root, choice, inside in ((None, True, False), (self.root, 1, False), (self.root, True, True)):
            with self.subTest(choice=choice), self.assertRaisesRegex(stage.DefenseError, "invalid-watch-reacquire"):
                stage.run_stage(self.adapter, self.window, None, cp.ZONE, approach=True, next_watch_root=root,
                                watch_reacquire=choice, watch_interior=inside)
        self.build.assert_not_called()
        self.read.assert_not_called()

    def test_detour_option_reaches_both_interior_rechecks_and_saved_decision(self):
        self.midlane()
        with patch.object(cp, "DETOUR_MODELS", (cp.route.model_digest(self.lane.model),)):
            result = self.run_one(watch_interior=True, seam_detour=True)
        cp.checkpoints.assert_any_call(self.root, seam_detour=True, west_bypass=False)
        self.assertEqual(cp.checkpoints.call_count, 2)
        record = json.loads((self.root/"start.json").read_bytes())
        self.assertIs(record["watchCheckpoint"]["seamDetour"], True)
        self.assertEqual(record["approach"]["separateTurnMs"], 100)
        self.assertEqual(result["watchCheckpoint"], record["watchCheckpoint"])
        self.assertFalse(result["inputSent"])
        self.adapter.pulse.assert_not_called()

    def test_bypass_builds_the_exact_wide_guide_and_records_the_interrupted_walk(self):
        from scripts import waypoint_wide_seam as wide
        self.midlane()
        self.lane.model.update(meshSha256=cp.route.seam.WIDE_FLOOR, wideSeamSha256=cp.route.seam.WIDE_FLOOR)
        pins = (cp.route.model_digest(self.lane.model),) + cp.BYPASS_MODELS[1:]
        with patch.object(cp, "BYPASS_MODELS", pins), patch.object(wide, "MODELS", cp.route._digest(pins)):
            result = self.run_one(watch_interior=True, west_bypass=True)
        self.assertEqual(cp.checkpoints.call_count, 2)
        cp.checkpoints.assert_called_with(self.root, seam_detour=False, west_bypass=True)
        self.assertEqual(self.build.call_args.args[0], self.root/wide.FLOOR)
        self.assertIs(self.build.call_args.kwargs["wide_seam"], True)
        record = json.loads((self.root/"start.json").read_bytes())
        self.assertIs(record["watchCheckpoint"]["westBypass"], True)
        self.assertNotIn("seamDetour", record["watchCheckpoint"])
        self.assertEqual(record["approach"]["separateTurnMs"], 100)
        self.assertEqual(result["watchCheckpoint"], record["watchCheckpoint"])
        self.assertFalse(result["inputSent"])
        self.adapter.pulse.assert_not_called()

    def test_bypass_never_accepts_mixed_or_missing_evidence(self):
        for root, choice, detour in ((None, True, False), (self.root, 1, False), (self.root, True, True)):
            with self.subTest(option=choice), self.assertRaisesRegex(stage.DefenseError, "invalid-west-bypass"):
                stage.run_stage(self.adapter, self.window, None, cp.ZONE, approach=True,
                                next_watch_root=root, west_bypass=choice, seam_detour=detour)
        for enabled, markers in ((True, {}), (True, dict(westBypass=1)), (False, dict(westBypass=False)),
                                 (True, dict(westBypass=True, seamDetour=True))):
            with patch.object(cp, "select", return_value=(self.lane, dict(mode="west", index=1, **markers))), \
                    self.assertRaisesRegex(stage.DefenseError, "changed-seam-choice"):
                self.run_one(west_bypass=enabled)
        self.read.assert_not_called()
        self.adapter.pulse.assert_not_called()

    def test_detour_cannot_fall_back_to_a_default_or_unverified_guide(self):
        for root, option in ((None, True), (self.root, 1), (self.root, "true")):
            with self.subTest(option=option), self.assertRaisesRegex(stage.DefenseError, "invalid-seam-detour"):
                stage.run_stage(self.adapter, self.window, None, cp.ZONE, approach=True,
                                next_watch_root=root, seam_detour=option)
        with self.assertRaisesRegex(ValueError, "alternate Watch model mismatch"):
            self.run_one(seam_detour=True)
        with patch.object(cp, "select", return_value=(self.lane, dict(mode="seam", index=1))), \
                self.assertRaisesRegex(stage.DefenseError, "changed-seam-choice"):
            self.run_one(seam_detour=True)
        self.read.assert_not_called()
        self.adapter.pulse.assert_not_called()

    def test_interior_needs_explicit_watch_approach(self):
        for root, option in ((None, True), (self.root, 1), (self.root, "yes")):
            with self.subTest(option=option), self.assertRaisesRegex(stage.DefenseError, "invalid-watch-interior"):
                stage.run_stage(self.adapter, self.window, None, cp.ZONE, approach=True,
                                next_watch_root=root, watch_interior=option)
        self.build.assert_not_called()

    def test_one_dry_turn_replays_against_stationary_pose(self):
        result = self.run_one()
        self.assertFalse(result["inputSent"])
        self.assertEqual(result["approach"]["action"], "face")
        self.window.stream.caught_up.assert_called_once_with(self.window.last)
        self.adapter.pulse.assert_not_called()
        self.build.assert_called_once()
        self.gate.idle.assert_called_once()
        data = json.loads((self.root/"start.json").read_bytes())
        self.assertEqual(data["watchCheckpoint"], result["watchCheckpoint"])
        replay._checkpoint(self.root, data, self.pose.position, self.lane)
        data["watchCheckpoint"]["index"] = 2
        with self.assertRaisesRegex(ValueError, "changed Watch checkpoint"):
            replay._checkpoint(self.root, data, self.pose.position, self.lane)

    def test_standalone_turn_requires_tight_xyz_agreement_before_any_pulse(self):
        self.window.defend = True
        for xyz in ((.020, 10., 0.), (0., 10.021, 0.), (.012, 10., .017)):
            first = stage.wp.Snapshot(stage.wp.Position(*xyz), 90., .8, "first")
            self.read.return_value = first, self.pose
            with self.subTest(xyz=xyz), self.assertRaisesRegex(stage.DefenseError, "turn-preflight-displacement"):
                self.run_one()
        self.assertFalse((self.root/"start.json").exists())
        self.gate.idle.assert_not_called()
        self.adapter.pulse.assert_not_called()

    def test_stationary_turn_keeps_two_observations_and_uses_the_second(self):
        first = stage.wp.Snapshot(stage.wp.Position(.0199, 10., 0.), 90.2, .8, "first")
        self.adapter.read.side_effect = (first, self.pose)
        self.gate.is_set = Mock(return_value=False)
        self.gate.wait = Mock(return_value=False)
        with patch.object(stage.wp, "read_stationary_pair", self.original_pair):
            result = self.run_one()
        self.assertEqual(result["approach"]["action"], "face")
        self.assertEqual(result["start"]["x"], 0.)
        self.assertEqual(self.adapter.read.call_count, 2)
        self.gate.wait.assert_called_once_with(.15)

    def test_final_post_idle_attack_is_serviced_before_leaving_stage(self):
        self.window.defend = True
        self.window.stream.hazardous = False
        self.window.stop = Mock()
        self.window.stop.movement_file.exists.return_value = False
        self.window._guard, self.window._drain, self.window.monitor = Mock(), Mock(), Mock()
        self.window.release, self.window.decision = None, {"action": "watch"}
        self.adapter.latest = self.pose
        self.gate.pulses = 1

        def finish():
            self.assertEqual(self.gate.idle.call_count, 2)
            self.window.stream.hazardous = True

        self.window.finish_motion = Mock(side_effect=finish)
        with patch.object(stage.wp, "align_heading", return_value=(self.pose, [{}])), \
                patch.object(stage.wp, "verify_stopped_pose", return_value={"status": "pass"}), \
                self.assertRaisesRegex(stage.wp.Stopped, "Encounter"):
            self.run_one()
        self.window.finish_motion.assert_called_once_with()
        self.window.monitor.assert_called_once_with(6.)

    def prepare_arrival(self):
        self.midlane()
        self.window.defend = True
        self.window.finish_motion = Mock()
        self.window.finish_after_arrival = Mock()
        self.gate.check = Mock()
        self.gate.walk_releases = self.gate.pulses = 1
        final = stage.wp.Position(0., 10., 2.)
        self.adapter.latest = stage.wp.Snapshot(final, 0., 2., "end")
        result = dict(status="arrived", pulses=1, movementPulses=1, allPulsesReleased=True,
                      position=dict(x=0., y=10., z=2.))

        def walk(*_, **options):
            self.window.last.frame["player"]["coordZ"] = 2.
            return result

        self.enterContext(patch.object(stage.wp, "run_leg", side_effect=walk))
        settled = self.enterContext(patch.object(stage.wp, "verify_stopped_pose", return_value={"status": "pass"}))
        return result, settled

    def test_arrival_watch_follows_settling_and_never_submits_another_key(self):
        self.prepare_arrival()

        def watch(seconds, verify):
            self.assertEqual(self.gate.idle.call_count, 2)
            self.assertTrue(self.gate.travel_closed)
            self.assertEqual(json.loads((self.root/"settled.json").read_bytes())["status"], "pass")
            self.assertEqual(json.loads((self.root/"result.json").read_bytes())["status"], "arrived")
            verify(self.window.last.frame)
            self.window.last.frame["player"]["coordZ"] = 2.1
            with self.assertRaisesRegex(stage.DefenseError, "lua-pose-disagreement"):
                verify(self.window.last.frame)
            return dict(status="completed", seconds=seconds)

        self.window.finish_after_arrival.side_effect = watch
        with redirect_stderr(StringIO()) as progress:
            report = self.run_one(watch_reacquire=True, post_arrival_watch_seconds=5)
        self.assertFalse(json.loads(progress.getvalue())["final"])
        self.assertEqual(report["postArrivalWatch"], dict(status="completed", seconds=5))
        self.assertEqual(json.loads((self.root/"start.json").read_bytes())["postArrivalWatchSeconds"], 5)
        self.window.finish_motion.assert_not_called()
        with self.assertRaisesRegex(stage.DefenseError, "motion-budget"):
            self.gate.move(Mock(), [], Mock(), self.pose)
        self.gate.pool.submit.assert_not_called()

    def test_unreleased_pulse_cannot_start_arrival_watch(self):
        result, _ = self.prepare_arrival()
        result["allPulsesReleased"] = False
        with self.assertRaisesRegex(stage.DefenseError, "unverified-stop"):
            self.run_one(watch_reacquire=True, post_arrival_watch_seconds=5)
        self.window.finish_after_arrival.assert_not_called()

    def test_missing_walk_handoff_cannot_start_arrival_watch(self):
        self.prepare_arrival()
        self.gate.walk_releases = 0
        with self.assertRaisesRegex(stage.DefenseError, "unverified-walking-arrival"):
            self.run_one(watch_reacquire=True, post_arrival_watch_seconds=5)
        self.window.finish_after_arrival.assert_not_called()

    def test_failed_settle_cannot_start_arrival_watch(self):
        _, settled = self.prepare_arrival()
        settled.return_value = {"status": "movement-detected"}
        with self.assertRaisesRegex(stage.DefenseError, "unverified-stop"):
            self.run_one(watch_reacquire=True, post_arrival_watch_seconds=5)
        self.window.finish_after_arrival.assert_not_called()

    def test_post_arrival_watch_is_skipped_on_turn_only_approach(self):
        self.window.defend = True
        self.window.finish_motion, self.window.finish_after_arrival = Mock(), Mock()
        self.adapter.latest = self.pose
        self.gate.pulses = 1
        self.gate.check = Mock()
        with patch.object(stage.wp, "align_heading", return_value=(self.pose, [{}])), \
                patch.object(stage.wp, "verify_stopped_pose", return_value={"status": "pass"}):
            report = self.run_one(post_arrival_watch_seconds=8)
        self.assertEqual(report["postArrivalWatch"]["status"], "skipped-turn")
        self.window.finish_motion.assert_called_once_with()
        self.window.finish_after_arrival.assert_not_called()
        self.assertNotIn("postArrivalWatchSeconds", json.loads((self.root/"start.json").read_bytes()))

    def prepare_turn_watch(self):
        self.window.defend = True
        self.window.finish_motion, self.window.finish_after_arrival = Mock(), Mock()
        self.gate.pulses = self.gate.turn_releases = 1
        self.gate.check = Mock()
        latest = self.adapter.latest = stage.wp.Snapshot(self.pose.position, 0., 3., "settled-2")
        final = stage.wp.Snapshot(self.pose.position, 0., 1.8, "turn")
        actions = [dict(keys=["d"], windowsInputInserted=True)]
        samples = [dict(position=dict(x=0., y=10., z=0.), bearing=0., acquired=t, source=f"settled-{n}")
                   for n, t in enumerate((2., latest.acquired), 1)]
        self.enterContext(patch.object(stage.wp, "align_heading", return_value=(final, actions)))
        self.enterContext(patch.object(stage.wp, "verify_stopped_pose",
                                       return_value=dict(status="pass", samples=samples)))
        return actions, samples

    def test_stage_option_holds_owner_after_verified_turn_and_pins_settled_player(self):
        self.prepare_turn_watch()

        def watch(seconds, verify, *, turn):
            self.assertTrue(turn and self.gate.travel_closed)
            self.assertEqual(self.gate.idle.call_count, 2)
            verify(self.window.last.frame)
            self.window.last.frame["player"]["coordX"] = .03
            with self.assertRaisesRegex(stage.DefenseError, "lua-pose-disagreement"):
                verify(self.window.last.frame)
            return dict(status="completed", seconds=seconds)

        self.window.finish_after_arrival.side_effect = watch
        with redirect_stderr(StringIO()):
            report = self.run_one(post_stage_watch_seconds=5)
        self.assertEqual(report["postTurnWatch"]["seconds"], 5)
        start = json.loads((self.root/"start.json").read_bytes())
        self.assertEqual(start["postTurnWatchSeconds"], 5)
        self.assertNotIn("postArrivalWatchSeconds", start)
        self.window.finish_motion.assert_not_called()
        self.adapter.pulse.assert_not_called()

    def test_stage_option_keeps_existing_walk_marker(self):
        self.prepare_arrival()
        self.window.finish_after_arrival.return_value = dict(status="completed", seconds=3)
        with redirect_stderr(StringIO()):
            report = self.run_one(watch_reacquire=True, post_stage_watch_seconds=3)
        self.assertEqual(report["postArrivalWatch"]["seconds"], 3)
        self.assertNotIn("postTurnWatchSeconds", report)

    def test_missing_verified_turn_release_cannot_start_a_stationary_watch(self):
        self.prepare_turn_watch()
        self.gate.turn_releases = 0
        with self.assertRaisesRegex(stage.DefenseError, "unverified-turn"):
            self.run_one(post_stage_watch_seconds=4)
        self.window.finish_after_arrival.assert_not_called()

    def test_turn_watch_rejects_a_settled_pose_outside_the_selected_heading(self):
        _, samples = self.prepare_turn_watch()
        samples[0]["bearing"] = 4.01
        with self.assertRaisesRegex(stage.DefenseError, "unverified-turn"):
            self.run_one(post_stage_watch_seconds=4)
        self.window.finish_after_arrival.assert_not_called()

    def test_stage_watch_requires_defended_approach_and_no_conflicting_watch(self):
        for value in (True, 1, 2.5, -1, 25):
            with self.subTest(value=value), self.assertRaisesRegex(stage.DefenseError, "invalid-stage-watch"):
                self.run_one(post_stage_watch_seconds=value)
        self.window.defend = True
        with self.assertRaisesRegex(stage.DefenseError, "invalid-stage-watch"):
            self.run_one(post_arrival_watch_seconds=3, post_stage_watch_seconds=3)
        with self.assertRaisesRegex(stage.DefenseError, "invalid-stage-watch"):
            stage.run_stage(self.adapter, self.window, self.lane, cp.ZONE, angle=35., post_stage_watch_seconds=1)
        self.gate.idle.assert_not_called()

    def test_wrong_zone_or_player_or_missing_telemetry_never_select(self):
        self.zone.return_value = dict(zoneIdCandidate="changed")
        with self.assertRaisesRegex(stage.DefenseError, "zone-changed"):
            self.run_one()
        self.zone.return_value = dict(zoneIdCandidate=cp.ZONE)
        self.window.key = 11
        with self.assertRaisesRegex(stage.DefenseError, "lua-pose"):
            self.run_one()
        self.window.stream.caught_up.side_effect = ValueError("expired")
        with self.assertRaisesRegex(ValueError, "expired"):
            self.run_one()
        self.build.assert_not_called()
        self.read.assert_not_called()
        self.adapter.pulse.assert_not_called()

    def test_native_disagreement_or_displaced_start_blocks_input(self):
        self.window.defend = True
        self.window.last.frame["player"]["coordZ"] = .10
        with self.assertRaisesRegex(stage.DefenseError, "lua-pose"):
            self.run_one()
        self.window.last.frame["player"]["coordZ"] = .29
        self.read.return_value = (stage.wp.Snapshot(stage.wp.Position(0., 10., .305), 0., 2., "mock"),)*2
        with self.assertRaisesRegex(stage.DefenseError, "unexpected-start"):
            self.run_one()
        self.adapter.pulse.assert_not_called()
        self.gate.idle.assert_not_called()

    def test_veto_on_changed_image_or_visible_interruption(self):
        for signals, sha in ((["loot-panel"], "test"), (["red-nameplate-cluster"], "test"), ([], "other")):
            with patch("scripts.waypoint_visual_risk.analyze", return_value=dict(
                    signals=signals, imageSha256=sha)), self.assertRaises(stage.DefenseError):
                stage._watch_veto(self.root, self.window.review)

    def test_manual_geometry_mixed_or_missing_refused_before_access(self):
        args = ("--target t --session-file s --unit-key 10 --max-health 5 --zone-id "+cp.ZONE+
                " --basis-sha256 b --review-dir r --reviewed-image-sha256 i --output-dir o").split()
        with patch.object(stage, "_load", side_effect=AssertionError), redirect_stderr(StringIO()):
            for extra in ("--approach", "--next-watch-root r --turn-to 0",
                          "--next-watch-root r --approach --watch-reacquire --watch-interior",
                          "--watch-reacquire --approach --floor f --origin 0 1 2 --reference p s "
                          "--lane-bearing 0 --lane-length 2",
                          "--next-watch-root r --approach --seam-detour --west-bypass",
                          "--west-bypass --approach --floor f --origin 0 1 2 --reference p s "
                          "--lane-bearing 0 --lane-length 2",
                          "--seam-detour --approach --floor f --origin 0 1 2 --reference p s "
                          "--lane-bearing 0 --lane-length 2",
                          "--watch-interior --approach --floor f --origin 0 1 2 --reference p s "
                          "--lane-bearing 0 --lane-length 2",
                          "--next-watch-root r --approach --origin 0 1 2",
                          "--next-watch-root r --approach --lane-bearing 0",
                          "--next-watch-root r --approach --watch-root s"):
                with self.assertRaises(SystemExit):
                    stage.main(args+extra.split())
