"""Offline height checks for bounded pulse routes, selected rows and playback."""
from contextlib import nullcontext, redirect_stdout
from dataclasses import replace
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts import physical_waypoints as app
from scripts.waypoint_playback import play_route
from scripts.waypoint_progress import RouteProgress
from tests.test_waypoint_heading import ImmediateStop
from tests.test_waypoint_playback import BoundSim


class PulseHeightTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(app.time, "sleep", return_value=None))
        self.stop = ImmediateStop()

    def test_stacked_waypoints_cannot_both_arrive_on_lower_floor(self):
        sim, events = BoundSim(), []
        with self.assertRaisesRegex(app.WaypointError, "height"):
            app.run_route(sim, [("Lower", 0, 0), ("Upper", 0, 0)], self.stop, events.append,
                          goal_heights=[10, 16])
        self.assertEqual(["Lower"], [e["name"] for e in events if e["status"] == "arrived"])
        self.assertFalse(sim.calls)

    def test_unreachable_height_stops_before_any_turn_or_translation(self):
        sim = BoundSim()
        with self.assertRaisesRegex(app.WaypointError, "vertical limit"):
            app.run_route(sim, [("Upper", 1, 0)], self.stop, face_waypoints=True, goal_heights=[12])
        self.assertFalse(sim.calls)

    def test_in_tolerance_planar_feedback_cannot_confirm_wrong_height(self):
        sim, events = BoundSim(), []
        with self.assertRaisesRegex(app.WaypointError, "different height"):
            app.run_route(sim, [("Raised", 0, .8)], self.stop, events.append, goal_heights=[10.75])
        self.assertEqual(1, len(sim.calls))
        self.assertFalse(any(e["status"] in ("confirming-arrival", "segment-arrived", "arrived")
                             for e in events))

    def test_second_released_observation_rechecks_height(self):
        sim, events = BoundSim(), []

        def sink(event):
            events.append(event)
            if event["status"] == "confirming-arrival":
                sim.position = replace(sim.position, y=10.6)

        with self.assertRaisesRegex(app.WaypointError, "different height"):
            app.run_route(sim, [("Goal", 0, .8)], self.stop, sink, goal_heights=[10])
        self.assertEqual(1, len(sim.calls))
        self.assertFalse(any(e["status"] in ("segment-arrived", "arrived") for e in events))

    def test_sloped_multi_segment_route_uses_known_destination_only_at_end(self):
        class Slope(BoundSim):
            def pulse(self, action, *, focus):
                receipt = super().pulse(action, focus=focus)
                self.position = replace(self.position, y=10 + .4 * self.position.z)
                return receipt

        for z in (-5, 5):
            with self.subTest(z=z):
                sim = Slope()
                leg, = app.run_route(sim, [("Slope", 0, z)], self.stop, goal_heights=[10 + .4*z])
                self.assertGreater(len(leg["segments"]), 1)
                self.assertEqual(10 + .4*z, leg["goal"]["y"])
                self.assertEqual(leg["goal"]["y"], leg["segments"][-1]["goal"]["y"])
                self.assertAlmostEqual(leg["position"]["y"], leg["goal"]["y"], delta=.5)

    def test_intermediate_height_mismatch_stops_without_reaching_next_segment(self):
        sim, events = BoundSim(), []
        with self.assertRaisesRegex(app.WaypointError, "different height"):
            app.run_route(sim, [("Slope", 0, 3)], self.stop, events.append, goal_heights=[12.5])
        self.assertLess(sim.position.z, 2)
        self.assertFalse(any(e["status"] == "segment-arrived" for e in events))

    def test_selection_uses_source_indices_even_in_reverse_and_preserves_unknown(self):
        rows = [["A", 0, 0], ["B", 0, 1], ["C", 0, 2]]
        document = {"waypoints": rows, "heights": [10, None, 15]}
        self.assertEqual([15, None], app.selected_route_heights(document, [2, 1], rows[:0:-1]))
        with self.assertRaisesRegex(app.WaypointError, "do not match"):
            app.selected_route_heights(document, [1, 2], rows[:0:-1])
        leg, = app.run_route(BoundSim(), [rows[1]], self.stop, goal_heights=[None])
        self.assertEqual("arrived", leg["status"])

    def test_invalid_height_arrays_are_rejected_before_any_motion(self):
        for values in ([10], [10, True], [10, float("nan")], [10, float("inf")]):
            with self.subTest(values=values):
                sim = BoundSim()
                with self.assertRaises(app.WaypointError):
                    app.run_route(sim, [("A", 0, .8), ("B", 0, 1)], self.stop, goal_heights=values)
                self.assertFalse(sim.calls)

    def test_headless_run_and_play_preserve_known_height_for_pulse(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        (root / "artifacts").mkdir()
        route = root / "route.json"
        route.write_text(json.dumps({"waypoints": [["Upper", 0, 0]], "heights": [10.75]}))
        self.enterContext(patch.object(app, "ROOT", root))
        self.enterContext(patch.object(app.socket, "gethostname", return_value="SIM"))
        self.enterContext(patch.object(app, "cli_stop_controls", side_effect=lambda _: nullcontext()))
        for command in ("--run-route", "--play-route"):
            with self.subTest(command=command):
                sim, output = BoundSim(), io.StringIO()
                with patch.object(app, "PhysicalAdapter", return_value=sim), redirect_stdout(output):
                    result = app.main(["--expected-host", "SIM", "--physical-pid", "23", "--execute",
                                       "--movement-engine", "pulse", command, str(route)])
                self.assertEqual(2, result)
                self.assertIn("different height", json.loads(output.getvalue().splitlines()[-1])["reason"])
                self.assertFalse(sim.calls)

    def test_forward_and_reverse_resume_refuse_wrong_floor_without_advancing(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        checkpoint = Path(directory) / "route.progress.json"
        for direction in ("forward", "reverse"):
            with self.subTest(direction=direction):
                sim = BoundSim()
                rows = [["Lower", 0, 0], ["Upper", 0, 2]]
                order = 1 if direction == "forward" else -1
                document = {"waypoints": rows[::order], "heights": [10, 16][::order]}
                cursor = RouteProgress(document, direction, sim.binding["runtimeIdentity"])
                cursor.begin({"x": 0, "y": 10, "z": 0})
                cursor.confirm_arrival(0, ("Lower", 0, 0))
                cursor.save(checkpoint)
                with self.assertRaisesRegex(app.WaypointError, "vertical limit"):
                    play_route(sim, document, self.stop, lambda _: None, runner=app.run_route,
                               checkpoint=checkpoint, direction=direction, resume=True,
                               face_waypoints=False, height_aware=True)
                self.assertEqual(1, json.loads(checkpoint.read_bytes())["nextIndex"])
                self.assertFalse(sim.calls)


if __name__ == "__main__":
    unittest.main()
