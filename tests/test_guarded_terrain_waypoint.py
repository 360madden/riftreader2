"""Offline checks of the bounded local waypoint wrapper."""
from contextlib import contextmanager, redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace as NS
import time
import unittest
from unittest.mock import Mock, patch

from scripts import guarded_terrain_waypoint as guarded
from scripts.physical_waypoints import Position, Snapshot


def pose(x=0, z=0, heading=0, delay=0, source="position-b"):
    return Snapshot(Position(x, 80, z), heading, time.monotonic()-delay, source, None)


class GuardedTerrainTests(unittest.TestCase):
    @contextmanager
    def cli(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        session = root/"binding"
        session.write_text("test", encoding="ascii")
        args = ["--target", "unused", "--session-file", str(session), "--unit-key", "42",
                "--max-health", "100", "--zone-id", guarded.checkpoint.ZONE, "--basis-sha256", "A"*64,
                "--review-dir", str(root), "--reviewed-image-sha256", "B"*64, "--output-dir", str(root),
                "--next-watch-root", str(root), "--approach", "--local-identity-1182"]
        target = dict(hostName="LEGION", processId=123)
        adapter = NS(target=target, basis_sha="A"*64, unit_key="42")
        with patch.object(guarded, "_load", return_value=target), \
                patch.object(guarded, "GuardedAdapter", return_value=adapter), \
                patch.object(guarded, "verified_review"), patch.object(guarded, "_watch_veto"), \
                patch.object(guarded.physical_rift, "_native_reader_path", return_value=root/"reader"), \
                patch.object(guarded, "DefenseWindow") as window, \
                patch.object(guarded, "run_stage", return_value={}) as run, redirect_stdout(StringIO()):
            active = window.return_value.__enter__.return_value
            active.stream.hazardous = False
            active.stop.movement_file.exists.return_value = False
            yield args, window, run, active

    def test_publisher_ring_only_changes_requested_survival_source(self):
        with self.cli() as (args, window, run, active):
            self.assertEqual(guarded.main(args), 0)
            defaults = window.call_args.kwargs
            self.assertNotIn("ring", defaults)
            self.assertFalse(defaults["defend"])
            self.assertTrue(defaults["local_1182"])
            self.assertEqual(run.call_args.kwargs["post_arrival_watch_seconds"], 0)
            self.assertEqual(guarded.main(args+["--publisher-ring"]), 0)
            self.assertEqual(window.call_args.kwargs, dict(defaults, ring=True))
            for flags in (["--compact-coverage"], ["--packed-coverage"], ["--coverage-sha256", "A"*64]):
                with self.subTest(flags=flags), redirect_stderr(StringIO()), self.assertRaises(SystemExit):
                    guarded.main(args+["--publisher-ring"]+flags)
            self.assertEqual(window.call_count, 2)
            armed = [*args, "--execute", "--defend"]
            flag = "--post-arrival-watch-seconds"
            for config, seconds in ((args, "1"), (armed, "-1"), (armed, "25"), (armed, "nan"), (armed, "1.5")):
                with self.subTest(seconds=seconds), redirect_stderr(StringIO()), self.assertRaises(SystemExit):
                    guarded.main([*config, flag, seconds])
            self.assertEqual(window.call_count, 2)
            self.assertEqual(guarded.main([*armed, flag, "24"]), 0)
            self.assertEqual(run.call_args.kwargs["post_arrival_watch_seconds"], 24)
            self.assertTrue(window.call_args.kwargs["defend"])
            stage = "--post-stage-watch-seconds"
            for invalid in ([*args, stage, "1"], [*armed, flag, "3", stage, "1"],
                            [*armed, stage, "-1"], [*armed, stage, "25"]):
                with self.subTest(flags=invalid[-4:]), redirect_stderr(StringIO()), self.assertRaises(SystemExit):
                    guarded.main(invalid)
            run.return_value = dict(postTurnWatchSeconds=5)
            self.assertEqual(guarded.main([*armed, stage, "5"]), 0)
            self.assertEqual(run.call_args.kwargs["post_stage_watch_seconds"], 5)
            self.assertEqual(run.call_args.kwargs["post_arrival_watch_seconds"], 0)
            self.assertEqual(active.check_closed.call_count, 4)

    def test_unwatched_stage_cannot_succeed_after_a_late_stop(self):
        with self.cli() as (args, _, run, active):
            armed = [*args, "--execute", "--defend"]
            # Revocation can arrive while the child and sampler are
            # joining, even without a post-arrival watch.
            run.return_value = dict(status="arrived")
            active.check_closed.side_effect = guarded.DefenseError("expired-or-stopped-at-close")
            with redirect_stdout(StringIO()) as output:
                self.assertEqual(guarded.main(armed), 2)
            self.assertEqual(json.loads(output.getvalue())["reason"], "expired-or-stopped-at-close")
            active.check_closed.side_effect = None
            active.stop.movement_file.exists.return_value = True
            with redirect_stdout(StringIO()) as output:
                self.assertEqual(guarded.main(armed), 2)
            self.assertEqual(json.loads(output.getvalue())["reason"], "post-action-hazard")

    def test_enter_failure_exposes_unlatched_player_death(self):
        with self.cli() as (args, window, run, _):
            window.return_value.stream.failure = "combat-watch-unlatched-player-death"
            window.return_value.__enter__.side_effect = guarded.DefenseError("expired-or-stopped")
            with redirect_stdout(StringIO()) as output:
                self.assertEqual(guarded.main([*args, "--execute", "--defend"]), 2)
            run.assert_not_called()
            report = json.loads(output.getvalue())
            self.assertTrue(report["survival"]["playerDeathSignal"])
            self.assertFalse(report["defenseActive"] or report["automaticResume"])

    def test_lane_adjustment_only_changes_first_turn_and_rechecks_feedback(self):
        for lane, expected in [(None, 35), (100., 27)]:
            adapter, stop = Mock(basis_reused=False), Mock()
            adapter.turn_rates.return_value = {"a": .2, "d": -.2}
            stop.is_set.return_value = stop.wait.return_value = False
            bearings = iter((97., 102.))
            adapter.read.side_effect = lambda: pose(heading=next(bearings))
            final, _ = guarded.wp.align_heading(adapter, 103., pose(heading=95.), stop, Mock(),
                                                 None, Mock(), focus=False, lane_bearing=lane)
            self.assertEqual(final.bearing, 102.)
            self.assertEqual([c.args[0].hold_ms for c in adapter.pulse.call_args_list], [expected, 25])

    def test_shortened_turn_cannot_continue_on_opposite_or_unproductive_feedback(self):
        for heading in (94., 95.1, 111.):
            adapter, stop = Mock(basis_reused=False), Mock()
            adapter.turn_rates.return_value = {"a": .2, "d": -.2}
            stop.is_set.return_value = stop.wait.return_value = False
            adapter.read.side_effect = lambda: pose(heading=heading)
            with self.assertRaises(guarded.wp.WaypointError):
                guarded.wp.align_heading(adapter, 103., pose(heading=95.), stop, Mock(),
                                         None, Mock(), focus=False, lane_bearing=100.)
            adapter.pulse.assert_called_once()

    def test_stop_verification_services_the_guard_during_both_waits(self):
        for abort, expected in [(0, 0), (1, 1), (2, 2)]:
            adapter, gate = Mock(), Mock()
            adapter.read.side_effect = [pose(source="first"), pose(source="second")]
            gate.wait.side_effect = [abort == 0, abort == 1]
            with patch.object(guarded.wp.time, "sleep", side_effect=AssertionError):
                result = guarded.wp.verify_stopped_pose(adapter, stop=gate)
            self.assertEqual(result["status"], "pass" if abort == 2 else "unavailable")
            self.assertEqual(adapter.read.call_count, expected)
            self.assertEqual([c.args[0] for c in gate.wait.call_args_list], [.35, .25][:abort+1])

    def test_goal_checks_the_actual_start_and_required_turn(self):
        start = pose()
        adapter = NS()
        guarded._goal(adapter, start, Position(0, 80, 2.4), None)
        self.assertEqual(adapter.desired, 0)
        self.assertEqual(adapter.anchor, start.position)
        guarded._goal(adapter, pose(heading=-153), None, 172)
        self.assertEqual(adapter.desired, 172)
        for goal, angle in [(None, None), (Position(0, 80, 1), 0),
                            (Position(0, 80, 3.251), None), (Position(0, 80, .3), None),
                            (Position(1, 80, 0), None), (None, 100.01), (None, float("nan"))]:
            with self.subTest(goal=goal, angle=angle), self.assertRaises(guarded.DefenseError):
                guarded._goal(adapter, start, goal, angle)

    def test_pose_requires_distinct_ordered_and_fresh_sources(self):
        old = pose(source="old", delay=.1)
        guarded._new_pose(old, pose())
        for bad in (old, pose(delay=.3), pose(delay=3), pose(delay=-1), pose(source="old")):
            with self.assertRaises(guarded.DefenseError):
                guarded._new_pose(old, bad)

    def test_addon_and_native_must_agree(self):
        player = dict(id="u000000000000000A", player=True, coordX=0, coordY=80, coordZ=.011)
        guarded._verify_player(pose(), {"player": player}, 10)
        for values in (dict(player=False), dict(coordY=80.03), dict(coordX=float("nan")), dict(id="x")):
            with self.subTest(values=values), self.assertRaises(guarded.DefenseError):
                guarded._verify_player(pose(), {"player": dict(player, **values)}, 10)

    def test_motion_limits_apply_before_dispatch(self):
        for key, duration, remaining in [("s", 50, 15), ("4", 40, 15), ("w", 151, 15),
                                         ("d", 19, 15), ("w", 100, 3.99)]:
            with self.subTest(key=key, ms=duration, remaining=remaining):
                window, pool = Mock(), Mock()
                window.remaining.return_value = remaining
                gate = guarded.MotionGate(window, pool)
                with patch.object(gate, "check"), self.assertRaises(guarded.DefenseError):
                    gate.move(Mock(), [], NS(key=key, hold_ms=duration), pose())
                pool.submit.assert_not_called()

    def test_single_owner_only_updates_tick_after_validated_receipt(self):
        window, pool = Mock(), Mock()
        window.reader = Path("native")
        window.remaining.return_value = 10.
        window.defend = True
        window.native.tick = 1
        window.native.owner = (1, 20)
        window.key = 10
        window.last.frame = dict(sequence=7, player=dict(id="u000000000000000A", player=True,
                                                         coordX=0., coordY=80., coordZ=0.))
        window.stream.hazardous = False
        window.root = Path(".")
        pool.submit.return_value.result.return_value = NS(
            stdout='{"status":"synthetic","windowsInputInserted":true,"keys":["d"]}', returncode=0)
        gate = guarded.MotionGate(window, pool)
        with patch.object(gate, "check"), patch.object(guarded, "_save"), \
                patch.object(guarded, "validate_release", return_value=5) as release, \
                patch.object(guarded, "last_input", return_value=5):
            gate.move(Mock(), ["native", "move-key", "--no-focus", "--execute"], NS(key="d", hold_ms=100), pose())
            self.assertEqual(window.native.tick, 5)
            self.assertEqual(gate.pulses, 1)
            self.assertEqual((gate.turn_releases, gate.walk_releases), (1, 0))
            self.assertEqual(release.call_args.kwargs["input_tick"], 1)
            self.assertEqual(release.call_args.kwargs["expected_position"], (0, 80, 0))
            self.assertFalse(release.call_args.kwargs["hazard"])
            args = pool.submit.call_args.args[1]
            self.assertIn("--interlock-stop-file", args)
            self.assertIn("--expect-player-key", args)
            self.assertIn("--expect-input-tick", args)

    def test_read_finishes_before_monitor_and_failure_prevents_handoff(self):
        for fail in (True, False):
            window, pool = Mock(), Mock()
            gate = guarded.MotionGate(window, pool)
            task = pool.submit.return_value
            task.done.side_effect = [False, True]
            window.stream.hazardous = False
            window.stop.movement_file.exists.return_value = False
            window.decision = {"action": "watch"}
            window.release = None
            def hazard():
                window.stream.hazardous = True
            window.stop.wait.side_effect = lambda _: hazard()
            if fail:
                task.result.side_effect = RuntimeError("native read failed")
                with self.assertRaisesRegex(RuntimeError, "native read failed"):
                    gate.observe_during(Mock())
                window.monitor.assert_not_called()
            else:
                window.monitor.side_effect = lambda _: task.result.assert_called_once()
                with self.assertRaises(guarded.wp.Stopped):
                    gate.observe_during(Mock())
                window.monitor.assert_called_once()
            self.assertGreaterEqual(window._drain.call_count, 2)


if __name__ == "__main__":
    unittest.main()
