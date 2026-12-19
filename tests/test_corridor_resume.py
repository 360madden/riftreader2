"""Interrupt and resume the entire Watch-to-plaza model. No live adapters or inputs."""
from dataclasses import replace
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts import physical_waypoints as app
from scripts.movement_controller import Position
from scripts.waypoint_corridor import assemble
from scripts.waypoint_playback import play_route
from scripts.waypoint_progress import ProgressError, RouteProgress
from tests.test_waypoint_corridor import project, route
from tests.test_waypoint_long_routes import Clock, SimStop, WestModel


class CorridorModel(WestModel):
    binding = {"runtimeIdentity": {"machine": "SIM", "gameBuildSha256": "a" * 64, "unitKey": "1"}}

    def __init__(self, path, stop):
        super().__init__()
        self.path = path
        self.position = Position(*path[0])
        self.bearing = 55.27219619177515
        self.stop = stop
        self.fault = self.stale = self.triggered_at = None

    def read(self):
        if self.stale is not None:
            prior, self.stale = self.stale, None
            return prior
        pose = super().read()
        if self.fault == "settle-height":
            self.fault = None
            self.triggered_at = len(self.calls)
            return replace(pose, position=replace(pose.position, y=pose.position.y + .75))
        return pose

    def pulse(self, action, *, focus):
        before = super().read()
        receipt = super().pulse(action, focus=focus)
        if action.key == "w":
            x, z = self.position.x, self.position.z
            self.position = Position(x, min(project(self.path, x, z))[1], z)
            if self.fault is not None:
                self.triggered_at = len(self.calls)
                if self.fault == "stop":
                    self.stop.set()
                elif self.fault == "stale":
                    self.stale = before
                elif self.fault == "turn":
                    self.bearing += 15
                self.fault = None
        return receipt


class CorridorResumeTests(unittest.TestCase):
    def exercise(self, direction):
        clock = Clock()
        stop = SimStop(clock)
        self.enterContext(patch.object(app.time, "monotonic", clock.monotonic))
        self.enterContext(patch.object(app.time, "sleep", clock.sleep))
        path = Path(self.enterContext(tempfile.TemporaryDirectory())) / "checkpoint.json"

        review = assemble(route())
        points = review["pointsXYZ"]
        self.assertEqual(209, len(points))
        self.assertTrue(review["simulationOnly"])
        self.assertFalse(review["executionEligible"])
        reverse = direction == "reverse"
        order = list(range(len(points)))
        if reverse:
            order.reverse()
        sim = CorridorModel([points[i] for i in order], stop)
        # Unique labels retain every stationary observation at coincident XYZ.
        document = {"waypoints": [[str(i), x, z] for i, (x, _, z) in enumerate(points)],
                    "heights": [p[1] for p in points]}
        arrivals = []
        starts = []
        retries = set()

        def emit(event):
            if event["status"] == "leg":
                starts.append(int(event["name"]))
                if event["nextWaypoint"] == interrupt and fault != "settle-height":
                    sim.fault = fault
            elif event["status"] == "confirming-arrival":
                if event["nextWaypoint"] == interrupt and fault == "settle-height":
                    sim.fault = fault
            elif event["status"] == "arrived":
                index = int(event["name"])
                self.assertEqual(index, order[len(arrivals)])
                self.assertEqual(event["nextWaypoint"], len(arrivals) + 1)
                self.assertEqual(event["goal"]["y"], points[index][1])
                self.assertAlmostEqual(event["position"]["y"], points[index][1], delta=.5)
                self.assertLessEqual(event["distance"], .30)
                self.assertTrue(event["allPulsesReleased"])
                arrivals.append(index)

        def play(resume):
            return play_route(sim, document, stop, emit, runner=app.run_route,
                              checkpoint=path, direction=direction, resume=resume,
                              face_waypoints=True, height_aware=True)

        transitions = {
            "watch-exit": ("stop", app.Stopped, "current pulse released"),
            "watch-bypass": ("stale", app.WaypointError, "fresh feedback"),
            "deck": ("turn", app.WaypointError, "Facing drifted"),
            "bridge-east": ("settle-height", app.WaypointError, "different height"),
        }
        sections = review["sections"][::-1] if reverse else review["sections"]
        resume = False
        turn_resume = None
        for part in sections:
            if part["name"] not in transitions:
                continue
            # The boundary itself belongs to both sections. Interrupt the first
            # leg leaving it, before its first durable arrival confirmation.
            interrupt = len(points) - part["last"] if reverse else part["first"] + 1
            retries.add(order[interrupt])
            fault, error, reason = transitions[part["name"]]
            sim.triggered_at = None
            with self.assertRaisesRegex(error, reason):
                play(resume)
            self.assertEqual(sim.triggered_at, len(sim.calls))
            self.assertEqual(arrivals, order[:interrupt])
            cursor = RouteProgress.load(path, document, sim.binding["runtimeIdentity"])
            self.assertEqual(cursor.direction, direction)
            self.assertEqual(cursor.next_index, interrupt)
            self.assertEqual(cursor.remaining_points()[0][0], str(order[interrupt]))
            saved = path.read_bytes()
            if fault == "stop":
                with self.assertRaises(app.Stopped):
                    play(True)
                stop.clear()
                with patch.dict(sim.binding["runtimeIdentity"], unitKey="2"):
                    with self.assertRaisesRegex(ProgressError, "identity changed"):
                        play(True)
                # A later route point, or the same XZ on another floor, must
                # not replace the actual unfinished leg during recovery.
                actual = sim.position
                for pose in (replace(actual, y=actual.y + 3), Position(*points[order[-1]])):
                    sim.position = pose
                    with self.assertRaises(ProgressError):
                        play(True)
                sim.position = actual
            if fault == "turn":
                turn_resume = len(sim.calls)
            self.assertEqual(len(sim.calls), sim.triggered_at)
            self.assertEqual(path.read_bytes(), saved)
            resume = True

        interrupt = None
        _, cursor = play(True)
        self.assertEqual(cursor.next_index, len(points))
        self.assertEqual(arrivals, order)
        # Each failed leg is entered exactly twice; no other leg is replayed.
        self.assertEqual(len(retries), len(transitions))
        expected_starts = []
        for i in order:
            expected_starts.extend([i, i] if i in retries else [i])
        self.assertEqual(starts, expected_starts)
        self.assertIsNotNone(turn_resume)
        self.assertIn(sim.calls[turn_resume][0].key, ("a", "d"))
        count = len(sim.calls)
        with self.assertRaisesRegex(ProgressError, "already complete"):
            play(True)
        self.assertEqual(len(sim.calls), count)

    def test_forward_stop_feedback_failures_and_recovery(self):
        self.exercise("forward")

    def test_reverse_stop_feedback_failures_and_recovery(self):
        self.exercise("reverse")


if __name__ == "__main__":
    unittest.main()
