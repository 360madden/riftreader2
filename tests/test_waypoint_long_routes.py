"""Exercise full route execution and durable Resume without real waits or input."""
from contextlib import ExitStack
import json
from pathlib import Path
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from scripts import physical_waypoints as app
from scripts.verify_navigation_sweep import sweep
from scripts.movement_controller import MovementHalted, Position
from scripts.waypoint_limits import (
    MAX_ROUTE_DISTANCE, MAX_WAYPOINTS, MAX_TRIP_SECONDS,
    MAX_TRIP_PULSES, MAX_TRIP_HOLD_MS,
)
from scripts.waypoint_playback import play_route
from scripts.waypoint_progress import ProgressError
from tests.test_waypoint_playback import BoundSim
from tests.test_waypoint_heading import TurningRift


class Clock:
    def __init__(self):
        self.now = 100.

    def monotonic(self):
        self.now += .001
        return self.now

    def sleep(self, seconds):
        self.now += seconds


class SimStop(threading.Event):
    def __init__(self, clock):
        super().__init__()
        self.clock = clock

    def wait(self, timeout=None):
        if not self.is_set() and timeout is not None:
            self.clock.sleep(timeout)
        return self.is_set()


class WestModel(TurningRift):
    def turn_rates(self):
        return {"a": .16334675838325802, "d": -.18207883704437264}

    def calibrations(self, _):
        # Retained 1182 horizontal speeds. The simulated player uses
        # independent left/right turns and no automatic heading reset.
        from scripts.physical_move_basis_waypoint import candidate_calibrations
        speeds = {"w": .00590207347162045, "s": .00304178802559385,
                  "q": .0060531612250917, "e": .00584642159598892}
        basis = {"samples": {k: {"vxCandidate": 0., "vzCandidate": v} for k, v in speeds.items()}}
        return candidate_calibrations(basis, -self.bearing)[0]


class LongRouteTests(unittest.TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.clock = Clock()
        self.stack.enter_context(patch.object(app.time, "monotonic", self.clock.monotonic))
        self.stack.enter_context(patch.object(app.time, "sleep", self.clock.sleep))
        self.stop = SimStop(self.clock)
        self.path = Path(self.stack.enter_context(tempfile.TemporaryDirectory())) / "progress.json"

    def run_playback(self, sim, document, **kwargs):
        return play_route(sim, document, self.stop, kwargs.pop("emit", lambda _: None),
                          runner=app.run_route, checkpoint=self.path,
                          face_waypoints=kwargs.pop("face_waypoints", False), **kwargs)

    def western_approaches(self):
        # XZ projection of the two shortened Detour candidates 16f49c25 and
        # 6507c038. Preserve repeated XZ vertices (height changes in the mesh).
        # This exercises feedback only. Neither this plane nor its fixed rates
        # establish the live coordinate frame or bridge/obstacle clearance.
        paths = (
            (
                (7134.9560546875, 3066.64501953125),
                (7136.9169921875, 3065.7314453125),
                (7138.004728266044, 3065.2247753312085),
                (7142.3212890625, 3063.214111328125),
                (7142.3212890625, 3063.214111328125),
                (7145.8486328125, 3061.571044921875),
                (7145.8486328125, 3061.571044921875),
                (7148.9560546875, 3060.12353515625),
                (7148.9560546875, 3060.12353515625),
                (7151.9423050042615, 3058.732451692646),
                (7153.182063018457, 3058.1549358485327),
                (7159.813762114291, 3055.065694837478),
                (7162.604131883117, 3053.7658583097204),
                (7169.014928030007, 3050.779520406826),
                (7169.53686673383, 3050.536385966345),
                (7171.538214008328, 3049.6040993851234),
                (7178.071935767016, 3046.560499107114),
                (7179.55712890625, 3045.86865234375),
                (7181.200628569713, 3045.1030766405306),
                (7181.729779039771, 3044.856587546418),
                (7182.996047012282, 3044.2667340678495),
                (7184, 3043.799072265625),
                (7192.497520601316, 3039.8407365042567),
                (7207.84977852829, 3032.689310291688),
                (7212.49462890625, 3030.525634765625),
            ),
            (
                (7134.9560546875, 3066.64501953125),
                (7136.921875, 3065.73583984375),
                (7138.010893489481, 3065.2322117347344),
                (7142.33935546875, 3063.23046875),
                (7142.33935546875, 3063.23046875),
                (7145.87939453125, 3061.593505859375),
                (7145.87939453125, 3061.593505859375),
                (7149.00048828125, 3060.150146484375),
                (7149.00048828125, 3060.150146484375),
                (7151.95949558069, 3058.781728050555),
                (7153.184223267671, 3058.215342173916),
                (7159.8452527118125, 3055.134891685907),
                (7162.151109622857, 3054.068528279699),
                (7169.014952777055, 3050.894284843114),
                (7169.583861159695, 3050.631188257274),
                (7171.779714467934, 3049.615696965472),
                (7178.105238189259, 3046.690403991215),
                (7179.533203125, 3046.030029296875),
                (7181.193350821471, 3045.2622019134287),
                (7181.70301930504, 3045.026477454095),
                (7182.9838939532665, 3044.4340659284453),
                (7184, 3043.964111328125),
                (7192.620992875629, 3039.977280495918),
                (7207.851286228096, 3032.933938273373),
                (7212.50830078125, 3030.7802734375),
            ),
        )

        for index, path in enumerate(paths):
            model = WestModel()
            model.position = Position(7134.9560546875, 10, 3066.64501953125)
            model.bearing = -73.7482936862696
            points = [(str(i), x, z) for i, (x, z) in enumerate(path)]
            yield index, model, points

    def test_west_approaches_with_reloaded_build_speeds(self):
        for index, model, points in self.western_approaches():
            with self.subTest(approach=index):
                legs = app.run_route(model, points, self.stop, face_waypoints=True)
                self.assertEqual(len(legs), len(points))
                self.assertTrue(all(leg["status"] == "arrived" for leg in legs))
                self.assertLessEqual(legs[-1]["distance"], .30)
                self.assertTrue(any(len(leg["segments"]) > 1 for leg in legs))
                self.assertTrue(all(seg["movementPulses"] <= 6 for leg in legs for seg in leg["segments"]))
                self.assertTrue(all(a.key in ("a", "d", "w") for a, _ in model.calls))
                self.assertTrue(all(a.hold_ms <= 150 for a, _ in model.calls if a.key == "w"))
                self.assertTrue(all(not focus for _, focus in model.calls[1:]))

    def test_west_zero_compact_ramp_with_interpolated_heights(self):
        # Inlined 16f49c25 terrain Y and compact0-support vertices. Ideal response
        # and projected floor heights exercise the controller, not collision or live traversal.
        _, model, points = next(self.western_approaches())
        heights = [
            871.75, 871.75, 871.75, 871.75, 871.7500010107218,
            871.8497248815435, 871.8497217666368, 871.8591363163619, 871.8591366167838,
            871.875, 871.875, 871.8749999999999, 871.875, 871.9107878408785, 871.9408020757312,
            871.8750000000001, 871.875, 871.875, 871.875, 871.875, 871.875,
            871.8340889238557, 871.8749999999999, 871.7999868947987, 871.8075561523438,
        ]
        # The first vertex is the simulated approach endpoint, not another goal.
        ramp = [
            (7212.480506982691, 871.8075561523438, 3030.482418835181),
            (7212.48046875, 871.87109375, 3028.42529296875),
            (7213.094975744987, 871.886047863646, 3028.393938683485),
            (7215.724609375, 872.6522216796875, 3028.259765625),
            (7216.68896484375, 872.793518066406, 3028.57202148438),
        ]
        surface = [(x, y, z) for (_, x, z), y in zip(points, heights, strict=True)] + ramp
        for i, (x, y, z) in enumerate(ramp[1:]):
            points.append((f"ramp-{i}", x, z))
            heights.append(y)

        def projected_heights(x, z):
            for i, ((ax, ay, az), (bx, by, bz)) in enumerate(zip(surface, surface[1:])):
                dx, dz = bx - ax, bz - az
                if dx == dz == 0:
                    continue
                t = max(0., min(1., ((x-ax)*dx + (z-az)*dz) / (dx*dx + dz*dz)))
                yield (x-ax-t*dx)**2 + (z-az-t*dz)**2, i, ay + t*(by-ay)

        trace = [surface[0]]
        pulse = model.pulse

        def follow_surface(action, *, focus):
            receipt = pulse(action, focus=focus)
            x, z = model.position.x, model.position.z
            model.position = Position(x, min(projected_heights(x, z))[2], z)
            if action.key == "w":
                trace.append((x, model.position.y, z))
            return receipt

        model.position = Position(*surface[0])
        model.pulse = follow_surface
        legs = app.run_route(model, points, self.stop, face_waypoints=True, goal_heights=heights)
        self.assertEqual(len(legs), 29)
        self.assertTrue(all(leg["status"] == "arrived" for leg in legs))
        self.assertEqual([leg["goal"]["y"] for leg in legs], heights)
        self.assertEqual(sum(leg["pulses"] for leg in legs[:25]), 123)
        self.assertEqual([f"{a.key}{a.hold_ms}" for a, _ in model.calls[123:]],
                         "a150 a150 a121 w150 w150 d150 d150 d27 w113 d142 w150 w150 w147 d126 w150".split())
        for leg, distance in zip(legs[-4:], (.28816005, .01206527, .04590076, .14675897)):
            self.assertAlmostEqual(leg["distance"], distance, places=6)
        self.assertAlmostEqual(model.position.y, 872.7733015800914, places=6)

        # The limiting triangle (placement 223, body 192, face 200) is below
        # the floor. Keep it in the check. The nominal margin evaporates with
        # just 0.01 Y uncertainty. This one-face fixture cannot qualify a route.
        lip = [(7212.783250934959, 870.4778665304184, 3022.906087668205),
               (7212.947400898377, 871.5666865259409, 3031.454056637073),
               (7212.458688339115, 871.5666855275631, 3022.775112409371)]
        self.assertEqual(len(trace), 115)
        nominal = sweep(trace, [lip])
        self.assertAlmostEqual(nominal["approximateLowerBound"], .306149695, places=6)
        self.assertTrue(nominal["suppliedSurfaceMarginProved"])
        uncertain = sweep(trace, [lip], height_error=.01)
        self.assertEqual(uncertain["firstUnresolved"]["segment"], 109)
        self.assertFalse(uncertain["suppliedSurfaceMarginProved"])

    def test_west_rejects_replayed_pulse_feedback_and_arrival_confirmation(self):
        for phase in ("turn", "walk", "settle"):
            for index, model, points in self.western_approaches():
                with self.subTest(phase=phase, approach=index):
                    read = model.read
                    last = None
                    replay_at = None

                    def observe(event):
                        nonlocal replay_at
                        if phase == "settle" and event["status"] == "confirming-arrival":
                            replay_at = len(model.calls)

                    def delayed_read():
                        nonlocal last, replay_at
                        if model.calls and replay_at is None:
                            key = model.calls[-1][0].key
                            if (phase == "turn" and key in ("a", "d")) or (phase == "walk" and key == "w"):
                                replay_at = len(model.calls)
                        if replay_at == len(model.calls):
                            # Recomputing age against two clocks can shift a cached timestamp slightly.
                            skew = .000001 if phase == "walk" else 0
                            return app.Snapshot(last.position, last.bearing, last.acquired + skew, last.source)
                        last = read()
                        return last

                    model.read = delayed_read
                    with self.assertRaisesRegex(app.WaypointError, "expired|fresh"):
                        app.run_route(model, points, self.stop, observe, face_waypoints=True)
                    self.assertIsNotNone(replay_at)
                    self.assertEqual(len(model.calls), replay_at)

    def test_long_face_then_walk_route_turns_corners_and_reverses(self):
        class BoundTurningRift(TurningRift):
            binding = BoundSim.binding
        sim = BoundTurningRift()
        document = {"waypoints": [["Start", 0, 0], ["East", 30, 0],
                                   ["North", 30, 30], ["West", 0, 30]]}
        for direction, endpoint in (("forward", Position(0, 10, 30)), ("reverse", Position(0, 10, 0))):
            with self.subTest(direction=direction):
                first_call = len(sim.calls)
                legs, cursor = self.run_playback(sim, document, direction=direction, face_waypoints=True)
                self.assertEqual(4, cursor.next_index)
                self.assertLessEqual(app.planar_distance(sim.position, endpoint), .30)
                calls = sim.calls[first_call:]
                self.assertGreater(len(calls), 64)
                self.assertTrue(all(action.key in ("a", "d", "w") for action, _ in calls))
                self.assertTrue(calls[0][1])
                self.assertTrue(all(not focus for _, focus in calls[1:]))
                self.assertEqual(sum(leg["totalHoldMs"] for leg in legs),
                                 sum(action.hold_ms for action, _ in calls))

    def test_stale_pose_after_old_distance_limit_prevents_further_input(self):
        class StaleRift(BoundSim):
            def read(self):
                snapshot = super().read()
                if self.position.x >= 25:
                    return app.Snapshot(snapshot.position, snapshot.bearing, snapshot.acquired - 3, snapshot.source)
                return snapshot
        sim = StaleRift()
        with self.assertRaisesRegex(app.WaypointError, "expired"):
            app.run_route(sim, [("Far", 100, 0)], self.stop)
        self.assertGreaterEqual(sim.position.x, 25)
        self.assertLess(sim.position.x, 26)

    def test_thousand_unit_route_and_five_hundred_points_keep_local_guards(self):
        document = {"waypoints": [[f"Point {i}", i * 1000 / (MAX_WAYPOINTS - 1), 0]
                                  for i in range(MAX_WAYPOINTS)]}
        sim = BoundSim()
        legs, cursor = self.run_playback(sim, document)
        self.assertEqual(MAX_WAYPOINTS, cursor.next_index)
        self.assertLessEqual(abs(sim.position.x - MAX_ROUTE_DISTANCE), .30)
        self.assertGreater(len(sim.calls), 64)
        self.assertTrue(sim.calls[0][1])
        self.assertTrue(all(not focus for _, focus in sim.calls[1:]))
        for leg in legs:
            for segment in leg["segments"]:
                self.assertLessEqual(segment["movementPulses"], 6)
                self.assertLessEqual(segment["totalHoldMs"], 900)
                self.assertLessEqual(segment["elapsedSeconds"], 12)
                self.assertTrue(segment["allPulsesReleased"])
        self.assertEqual(MAX_WAYPOINTS, json.loads(self.path.read_text())["nextIndex"])
        calls = len(sim.calls)
        with self.assertRaisesRegex(ProgressError, "already complete"):
            self.run_playback(sim, document, resume=True)
        self.assertEqual(calls, len(sim.calls))

    def test_stop_past_old_limit_and_resume_forward_and_reverse(self):
        document = {"waypoints": [[f"Point {i}", i * 2, 0] for i in range(31)]}
        for direction in ("forward", "reverse"):
            with self.subTest(direction=direction):
                sim = BoundSim()
                if direction == "reverse":
                    sim.position = Position(60, 10, 0)
                self.stop.clear()
                def stop_midway(event):
                    if event["status"] == "arrived" and event["nextWaypoint"] == 16:
                        self.stop.set()
                with self.assertRaises(app.Stopped):
                    self.run_playback(sim, document, direction=direction, emit=stop_midway)
                payload = json.loads(self.path.read_text())
                self.assertEqual(16, payload["nextIndex"])
                self.assertEqual(direction, payload["direction"])
                calls = len(sim.calls)
                with self.assertRaises(app.Stopped):
                    self.run_playback(sim, document, direction=direction, resume=True)
                self.assertEqual(calls, len(sim.calls))
                self.stop.clear()
                _, cursor = self.run_playback(sim, document, direction=direction, resume=True)
                self.assertEqual(31, cursor.next_index)
                self.assertLessEqual(abs(sim.position.x - (60 if direction == "forward" else 0)), .30)

    def test_stop_in_long_unfinished_leg_then_resume_and_reject_foreign_cursor(self):
        sim = BoundSim(stop_after=self.stop)
        document = {"waypoints": [["Start", 0, 0], ["Far endpoint", 80, 0]]}
        with self.assertRaises(app.Stopped):
            self.run_playback(sim, document)
        self.assertEqual(1, len(sim.calls))
        self.assertEqual(1, json.loads(self.path.read_text())["nextIndex"])
        self.stop.clear()
        sim.stop_after = None
        calls = len(sim.calls)
        changed = {"waypoints": [["Start", 0, 0], ["Far endpoint", 81, 0]]}
        with self.assertRaisesRegex(ProgressError, "route"):
            self.run_playback(sim, changed, resume=True)
        self.assertEqual(calls, len(sim.calls))
        _, cursor = self.run_playback(sim, document, resume=True)
        self.assertEqual(2, cursor.next_index)
        self.assertLessEqual(abs(sim.position.x - 80), .30)

    def test_blocked_long_route_stops_after_two_pulses(self):
        sim = BoundSim(stuck=True)
        with self.assertRaisesRegex(MovementHalted, "no-progress"):
            app.run_route(sim, [("Far", 100, 0)], self.stop)
        self.assertEqual(2, len(sim.calls))

    def test_route_distance_includes_entry_leg_before_input(self):
        sim = BoundSim()
        with self.assertRaisesRegex(app.WaypointError, "1000 world units"):
            app.run_route(sim, [("Near", 1, 0), ("Far", 1001, 0)], self.stop)
        self.assertFalse(sim.calls)

    def test_trip_budget_remains_shared_across_segments_and_waypoints(self):
        sim = BoundSim()
        created = []
        class TinyBudget(app.TripBudget):
            def check(self, action=None):
                if action is not None and self.pulses >= 7:
                    raise app.WaypointError("test trip budget reached")
                super().check(action)
        def factory(started, *, resumed_alignment):
            budget = TinyBudget(started, resumed_alignment=resumed_alignment)
            created.append(budget)
            return budget
        with patch.object(app, "TripBudget", side_effect=factory):
            with self.assertRaisesRegex(app.WaypointError, "test trip budget"):
                app.run_route(sim, [("First", 2, 0), ("Second", 40, 0)], self.stop)
        self.assertEqual(1, len(created))
        self.assertFalse(created[0].resumed_alignment)
        self.assertEqual(7, len(sim.calls))

    def test_trip_time_pulse_and_hold_limits_stop_before_next_action(self):
        action = SimpleNamespace(hold_ms=150)
        for values in (
            dict(started=self.clock.now - MAX_TRIP_SECONDS - 1),
            dict(started=self.clock.now, pulses=MAX_TRIP_PULSES),
            dict(started=self.clock.now, hold_ms=MAX_TRIP_HOLD_MS - 149),
        ):
            with self.subTest(values=values), self.assertRaises(app.WaypointError):
                app.TripBudget(**values).check(action)
        app.TripBudget(self.clock.now, MAX_TRIP_PULSES - 1, MAX_TRIP_HOLD_MS - 150).check(action)


if __name__ == "__main__":
    unittest.main()
