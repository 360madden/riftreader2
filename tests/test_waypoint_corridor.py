"""Offline spatial joins and full pulse replays. No source geometry or live reader required."""
import json
import math
import random
from pathlib import Path
import unittest
from unittest.mock import patch

from scripts import physical_waypoints as app
from scripts.verify_navigation_sweep import sweep
from scripts.movement_controller import Position
from scripts.waypoint_surface_profile import _point, _span
from scripts.waypoint_corridor import assemble, compare_surfaces, substitute
from scripts.waypoint_heading import heading_error
from tests.test_waypoint_long_routes import Clock, SimStop, WestModel


FIXTURE = Path(__file__).parent / "fixtures" / "watch_bridge_plaza.json"


def route():
    return json.loads(FIXTURE.read_bytes())


def project(path, x, z):
    # The closest point on the model supplies Y in repository-only tests.
    # This is not a floor query. Independent mesh checks must use the actual
    # simulated track because pulse rounding cuts corners.
    for (ax, ay, az), (bx, by, bz) in zip(path, path[1:]):
        dx, dz = bx-ax, bz-az
        if dx or dz:
            t = min(1, max(0, ((x-ax)*dx+(z-az)*dz)/(dx*dx+dz*dz)))
            yield math.hypot(x-ax-dx*t, z-az-dz*t), ay+(by-ay)*t


def replay(path, bearing, floor_y=None, *, fast=False, response=None):
    """Use one controller, one initial pose and one trip budget across every seam."""
    model = WestModel()
    model.position = Position(*path[0])
    model.bearing = bearing
    clock = Clock()
    trace = [path[0]]
    pulse = model.pulse

    rng = random.Random(123)
    if fast:
        response = (1.12, .96, 1.04, 5)

    def follow(action, *, focus):
        before, heading = model.position, model.bearing
        receipt = pulse(action, focus=focus)
        if response is not None:
            # Hold the calibrated controller fixed and perturb only the
            # simulated response. Use the same jitter sequence on each run.
            clock.sleep(action.hold_ms / 1000)
            walk, left, right, jitter = response
            scale = {"w": walk, "a": left, "d": right}[action.key]
            elapsed = action.hold_ms * scale + rng.uniform(-jitter, jitter)
            if action.key == "w":
                speed = model.calibrations(None)["w"]
                model.position = Position(before.x + elapsed*speed.dx_per_ms, before.y,
                                          before.z + elapsed*speed.dz_per_ms)
            else:
                model.bearing = heading_error(heading + model.turn_rates()[action.key]*elapsed, 0)
        if action.key == "w":
            x, z = model.position.x, model.position.z
            y = min(project(path, x, z))[1] if floor_y is None else floor_y(x, z)
            model.position = Position(x, y, z)
            trace.append([x, y, z])
        return receipt

    model.pulse = follow
    with patch.object(app.time, "monotonic", clock.monotonic), patch.object(app.time, "sleep", clock.sleep):
        legs = app.run_route(model, [(str(i), x, z) for i, (x, _, z) in enumerate(path)],
                             SimStop(clock), face_waypoints=True, goal_heights=[p[1] for p in path])
    return legs, model.calls, trace


class CorridorTests(unittest.TestCase):
    def test_three_gaps_filled_with_explicit_sections(self):
        review = assemble(route())
        parts = review["sections"]
        self.assertEqual([s["name"] for s in parts if s["kind"] != "recorded"],
                         ["watch-exit", "watch-bypass", "deck", "plaza-entry"])
        self.assertEqual(parts[7]["kind"], "halted-prefix")
        self.assertEqual(review["pointCount"], 209)
        self.assertAlmostEqual(review["lengthXYZ"], 190.686611734, places=6)
        self.assertTrue(review["STOP"])
        for key in ("continuousRecording", "executionEligible", "navigationQualified",
                    "inputSent", "worldCollisionVerified"):
            self.assertFalse(review[key])
        for a, b in zip(parts, parts[1:]):
            self.assertEqual(a["last"], b["first"])

    def test_missing_connectors_do_not_create_shortcuts(self):
        for index in (3, 5, 7):
            doc = route()
            doc["segments"].pop(index)
            with self.assertRaisesRegex(ValueError, "unconnected"):
                assemble(doc)
        for axis in range(3):
            doc = route()
            doc["segments"][5]["pointsXYZ"][0][axis] += .000001
            with self.assertRaisesRegex(ValueError, "unconnected"):
                assemble(doc)

    def test_reject_ambiguous_or_executable_input(self):
        for key, value in (("name", "deck"), ("sourceSha256", "bad"),
                           ("pointsXYZ", [[1, 2, True], [1, 2, 3]]), ("kind", "verified")):
            doc = route()
            doc["segments"][0][key] = value
            with self.assertRaises(ValueError):
                assemble(doc)
        with self.assertRaises(ValueError):
            assemble(dict(route(), executionEligible=True))

    def test_overlapping_floor_and_obstacle_exports_keep_raw_hits(self):
        deck = [(0, 0, 0), (2, 0, 0), (0, 0, 2)]
        lip = [(x, y-.15, z) for x, y, z in deck]
        path = [[0, .055, .5], [1, .055, .5]]
        report = compare_surfaces(path, [deck], [deck[::-1], lip])
        self.assertEqual(report["repeatedFloorFaces"], [0])
        self.assertEqual(report["raw"]["firstUnresolved"]["face"], 0)
        other = report["distinctOnlyDiagnostic"]
        self.assertEqual(other["weakestBound"]["face"], 1)
        self.assertEqual(other["firstUnresolved"]["face"], 1)
        self.assertEqual(other["unresolvedFaceIndices"], [1])
        self.assertAlmostEqual(other["approximateLowerBound"], .205, places=6)
        self.assertFalse(other["suppliedSurfaceMarginProved"])
        self.assertIsNone(compare_surfaces(path, [deck], [deck])["distinctOnlyDiagnostic"])

    def test_pillar_detour_and_buried_lip(self):
        # Placement 223 body 192, pillar faces 90 and 94, then lip 218.
        # Keep the buried face as a negative control for the raw margin.
        pillar = [
            [(7218.350088795665, 873.1334465742111, 3028.8600955926263),
             (7218.315431035899, 879.9857063293457, 3029.410634270639),
             (7219.502146018662, 873.1311465501785, 3030.276008981086)],
            [(7218.350088795665, 873.1334465742111, 3028.8600955926263),
             (7217.608063891921, 873.1330364942551, 3029.621685988945),
             (7218.315431035899, 879.9857063293457, 3029.410634270639)],
        ]
        lip = [(7215.887769680621, 871.5666865259409, 3035.057994997518),
               (7224.2316367467765, 870.4778665304184, 3036.8920072010205),
               (7224.294958303274, 871.5666865259409, 3037.2348920428994)]
        points = assemble(route())["pointsXYZ"]
        for path in (points, points[::-1]):
            _, _, trace = replay(path, 55.27219619177515)
            self.assertTrue(sweep(trace, pillar, tracking_error=.01)["suppliedSurfaceMarginProved"])
            result = sweep(trace, [lip])
            self.assertFalse(result["suppliedSurfaceMarginProved"])
            self.assertGreater(result["approximateLowerBound"], 0)
        # The eastern detour must clear the same pillar and buried lip,
        # plus the critical eastern edge (placement 223, body 192, face 183).
        edge = [(7228.628935718703, 871.5666865259409, 3035.592818632161),
                (7232.974627987284, 870.4778665304184, 3028.2342707113276),
                (7233.334167952139, 871.5524045228958, 3028.283821423512)]
        east = json.loads((FIXTURE.parent / "watch_east_detour.json").read_bytes())
        longer = assemble(substitute(route(), east))["pointsXYZ"]
        # Slow forward pulses and timing jitter used to cut the corner at
        # waypoint 46. Perturb actual timing without changing calibration.
        for response in ((1.12, .96, 1.04, 5), (.87, 1.05, .95, 4), (1., 1., 1., 8)):
            for reverse in (False, True):
                path = longer[::-1] if reverse else longer
                for offset in (0, 90, 180, 270):
                    with self.subTest(response=response, reverse=reverse, offset=offset):
                        bearing = heading_error(55.27219619177515 + offset, 0)
                        legs, _, trace = replay(path, bearing, response=response)
                        self.assertEqual(len(legs), len(path))
                        self.assertTrue(all(leg["status"] == "arrived" for leg in legs))
                        margin = sweep(trace, pillar + [lip, edge], tracking_error=.01)
                        self.assertTrue(margin["suppliedSurfaceMarginProved"], margin)
                        # Reverse fast runs used to cross a sliver of this
                        # 51.51-degree face. Check whole XZ segments, including
                        # those with both endpoints outside the triangle.
                        steep = [_point(p) for p in ((7234, 871.4957885742188, 3030),
                                                      (7236, 871.00439453125, 3032),
                                                      (7236, 869.488525390625, 3030))]
                        for a, b in zip(trace, trace[1:]):
                            if min(a[0], b[0]) <= 7236 and max(a[0], b[0]) >= 7234:
                                self.assertIsNone(_span(_point(a), _point(b), steep, 2130))


    def test_connected_round_trip_directions_and_entry_headings(self):
        points = assemble(route())["pointsXYZ"]
        for reverse in (False, True):
            path = points[::-1] if reverse else points
            for offset in (0, 90, 180, -90):
                with self.subTest(reverse=reverse, offset=offset):
                    bearing = (55.27219619177515 + offset + 180) % 360 - 180
                    legs, calls, trace = replay(path, bearing)
                    self.assertEqual(len(legs), len(path))
                    self.assertTrue(all(leg["status"] == "arrived" for leg in legs))
                    self.assertEqual([leg["goal"]["y"] for leg in legs], [p[1] for p in path])
                    self.assertLess(legs[-1]["distance"], .1)
                    self.assertTrue(all(not focus for _, focus in calls[1:]))
                    self.assertTrue(all(a.key in ("a", "d", "w") for a, _ in calls))
                    self.assertEqual(len(trace), 1 + sum(a.key == "w" for a, _ in calls))
