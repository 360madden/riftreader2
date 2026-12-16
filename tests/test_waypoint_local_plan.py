"""Offline local planner regressions. Real Watch mesh acceptance is separate."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts import waypoint_local_plan as local
from scripts.waypoint_candidate_adoption import reject_review_route
from tests.test_waypoint_navigation_candidate import sample, sign


def candidate(start, goal, points, *, status="complete"):
    value = sample()
    value.update(status=status, points=[
        {"id": str(i), "xyz": xyz, "flags": 1 if i == 0 else 2 if i == len(points)-1 else 0}
        for i, xyz in enumerate(points)])
    value["query"].update(requestedStartXYZ=start, requestedGoalXYZ=goal,
                          snappedStartXYZ=points[0], snappedGoalXYZ=points[-1])
    value["plannerResult"] = {
        "status": status, "cacheKey": value["planner"]["buildId"],
        **value["query"], "surfaceFollowing": {"status": "complete"},
        "waypoints": [{"pos": p["xyz"], "flags": p["flags"]} for p in value["points"]]}
    return sign(value)


class LocalPlanFixture(unittest.TestCase):
    def setUp(self):
        # Match the resolved paths returned by the real toolchain helpers.
        # Windows can spell the temporary root with a short-name alias.
        self.root = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.patch = self.root / "patch.json"
        self.build = self.root / "navigation.json"
        self.patch.write_text(json.dumps({"patchId": "a"*64}), encoding="utf-8")
        self.build.write_text(json.dumps({"buildId": "B"*64}), encoding="utf-8")
        self.enterContext(patch.object(local.platform, "node", return_value="TEST-STATION"))
        self.enterContext(patch.object(local.shared, "_registered_riftworld", return_value={}))
        self.enterContext(patch.object(local.shared, "_riftworld_tools",
                                      return_value=(self.root, self.root/"query.py", self.root/"python.exe")))
        self.enterContext(patch.object(local.shared, "_configured_riftworld_upstream", return_value=None))
        self.enterContext(patch.object(local.shared, "_riftworld_environment", return_value={}))
        self.output = self.root / "out"
        self.start, self.goals = [0, 1, 2], [[2, 1, 2], [3, 1, 2]]
        self.calls = 0
        self.change = None

    def obstacle_receipt(self, layer, goal, *, start=None):
        points = [self.start if start is None else start, goal]
        return {
            "schema": "riftworld.obstacle-aware-route/1", "area": "A",
            "requestedStartXYZ": points[0], "requestedGoalXYZ": points[1],
            "obstacles": {"descriptor": layer["path"], "sha256": layer["sha256"], "obstacleLayerId": "layer"},
            "navigationSafetyVerified": False, "nativeCollisionVerified": False, "traversalVerified": False,
            "status": "known-geometry-clear", "coverageStatus": "complete", "obstacleCleared": True,
            "coverage": {"complete": True}, "allowUnknownCoverage": False,
            "knownDecodedGeometryStatus": "clear", "points": points,
            "physicalAgentProfile": {"agent_radius": .5, "agent_height": 1.8},
            "plannerResult": {"status": "complete", "waypoints": [
                {"pos": point, "flags": i+1} for i, point in enumerate(points)]},
            "verification": {"schema": "riftworld.obstacle-route-verification/1", "area": "A",
                             "knownDecodedGeometryStatus": "clear",
                             "knownDecodedGeometryAvoidanceVerified": True, "obstacleLayerSource": layer,
                             "obstacleLayerId": "layer", "route": {"points": points},
                             "capsule": {"agentRadius": .5, "agentHeight": 1.8}},
            "verifiedPolylineSha256": local.shared._identity(points),
            "endpointConnectors": {name: {"requestedXYZ": point, "snappedXYZ": point,
                "traversalVerified": False, "status": "projection-only-not-in-verified-route"}
                for name, point in zip(("start", "goal"), points)},
        }


class LocalPlanTests(LocalPlanFixture):
    def runner(self, args, **kwargs):
        self.assertEqual(args[2:5], ["-m", "riftworld", "query"])
        self.assertEqual(kwargs["timeout"], 120)
        goal = self.goals[self.calls]
        # The nearer goal has a longer obstacle detour; the farther one wins.
        points = [self.start, [0, 1, 5], [2, 1, 5], goal] if not self.calls else [self.start, goal]
        value = candidate(self.start, goal, points)
        if self.change:
            self.change(self.calls, value)
        path = Path(args[args.index("--out")+1])
        path.write_text(json.dumps(sign(value)), encoding="utf-8")
        self.calls += 1
        return subprocess.CompletedProcess(args, {"complete": 0, "partial": 3}[value["status"]], "", "")

    def plan(self, **overrides):
        args = dict(expected_host="TEST-STATION", start=self.start, goals=self.goals,
                    patch=self.patch, build=self.build, output_directory=self.output, runner=self.runner)
        args.update(overrides)
        return local.plan_local(**args)

    def test_uses_actual_path_cost_not_nearest_euclidean_goal(self):
        result = self.plan()
        self.assertEqual(1, result["selected"]["index"])
        self.assertEqual(3.0, result["selected"]["pathLength3d"])
        self.assertFalse(result["movementEligible"])
        self.assertFalse(result["inputSent"])
        self.assertNotIn("waypoints", result)
        self.assertNotIn("avoidZones", result)
        self.assertTrue(all("exclusionHit" not in row for row in result["alternatives"]))
        self.assertEqual(2, self.calls)
        self.assertEqual(result, json.loads((self.output/"plan.json").read_text()))

    def test_zone_between_vertices_replaces_shortest_path_with_clear_detour(self):
        # The direct approach crosses the cylinder. Neither endpoint is inside.
        zones = [[1.5, 1, 2, .25, .5]]
        result = self.plan(avoid_zones=zones)
        self.assertEqual(zones, result["avoidZones"])
        self.assertEqual(0, result["selected"]["index"])
        direct = result["alternatives"][1]
        self.assertEqual("unavailable", direct["status"])
        self.assertEqual("intersects-avoid-zone", direct["reason"])
        hit = direct["exclusionHit"]
        self.assertEqual(0, hit["zoneIndex"])
        self.assertGreaterEqual(hit["segmentIndex"], 0)
        self.assertAlmostEqual(1.25 / 3, hit["fraction"])
        self.assertEqual(result, json.loads((self.output/"plan.json").read_text()))

    def test_cli_repeated_zones_keep_decimal_cap_contact(self):
        import io
        from contextlib import redirect_stdout
        from functools import partial

        # The direct path is at Y=1, touching the cap at 1.3 - .3.
        # Exercise real argument parsing, ranking and report publication.
        output = io.StringIO()
        planner = partial(local.plan_local, runner=self.runner)
        with patch.object(local, "plan_local", planner), redirect_stdout(output):
            code = local.main([
                "--expected-host", "TEST-STATION", "--from=0,1,2", "--to=2,1,2", "--to=3,1,2",
                "--avoid-zone=-7,1,2,.5,.5", "--avoid-zone=1.5,1.3,2,.25,.3",
                "--out-dir", str(self.output), "--patch", str(self.patch), "--build", str(self.build)])
        result = json.loads(output.getvalue())
        self.assertEqual(0, code)
        self.assertEqual(0, result["selected"]["index"])
        self.assertEqual(1, result["alternatives"][1]["exclusionHit"]["zoneIndex"])
        self.assertEqual(result, json.loads((self.output / "plan.json").read_text()))

    def test_exclusions_on_interior_segments_can_rule_out_every_approach(self):
        result = self.plan(avoid_zones=[[1, 1, 2, .2, .5], [1, 1, 5, .2, .5]])
        self.assertEqual("unavailable", result["status"])
        self.assertIsNone(result["selected"])
        self.assertEqual([1, 0], [r["exclusionHit"]["zoneIndex"] for r in result["alternatives"]])
        self.assertFalse(result["movementEligible"])
        self.assertFalse(result["inputSent"])
        self.assertFalse(result["currentRouteChanged"])

    def test_other_floor_does_not_exclude_a_planar_crossing(self):
        result = self.plan(avoid_zones=[[1.5, 3, 2, .5, .5]])
        self.assertEqual(1, result["selected"]["index"])
        self.assertNotIn("exclusionHit", result["selected"])

    def test_start_and_goal_projection_connectors_are_checked_separately(self):
        # Both mesh paths are clear. Only the short connector before the
        # detour and the one after the direct route cross the declared zones.
        def change(index, value):
            points = [p["xyz"] for p in value["points"]]
            points[0 if index == 0 else -1] = [-.25, 1, 2] if index == 0 else [2.75, 1, 2]
            value.update(candidate(self.start, self.goals[index], points))
        self.change = change
        result = self.plan(avoid_zones=[[-.125, 1, 2, .0625, .5], [2.875, 1, 2, .0625, .5]])
        self.assertIsNone(result["selected"])
        for i, row in enumerate(result["alternatives"]):
            self.assertEqual("intersects-avoid-zone", row["reason"])
            self.assertEqual(i, row["exclusionHit"]["zoneIndex"])
            self.assertAlmostEqual(.25, row["exclusionHit"]["fraction"])

    def test_invalid_zones_refuse_before_planning_or_output(self):
        for zones in ([[0, 1, 2, .5]], [[0, 1, 2, True, .5]], [[0, 1, 2, 0, .5]],
                      [[0, 1, 2, .25, -1]], [[float("nan"), 1, 2, .25, .5]],
                      [[0, 1, 2, .25, float("inf")]], [[x, 1, 2, .25, .5] for x in range(9)]):
            with self.subTest(zones=zones), self.assertRaises(ValueError):
                self.plan(avoid_zones=zones)
        self.assertEqual(0, self.calls)
        self.assertFalse(self.output.exists())

    def test_malformed_peer_diagnostics_cannot_break_publication_of_a_clear_alternate(self):
        partial = candidate(self.start, self.goals[0], [self.start, self.goals[0]], status="partial")
        partial["reason"] = "unavailable-\udfff"
        for i, raw in enumerate(('{"status":1e999}', r'{"status":"\ud800"}',
                                 r'{"\ud800":0,"\ud800":1}', json.dumps(partial))):
            def query(args, **kwargs):
                response = self.runner(args, **kwargs)
                if self.calls == 1:
                    Path(args[args.index("--out")+1]).write_text(raw, encoding="utf-8")
                return response

            with self.subTest(i=i):
                self.calls = 0
                output = self.root / f"malformed-{i}"
                result = self.plan(output_directory=output, runner=query)
                self.assertEqual(1, result["selected"]["index"])
                self.assertEqual("unavailable", result["alternatives"][0]["status"])
                self.assertEqual(result, json.loads((output/"plan.json").read_text(encoding="utf-8")))

    def test_obstacle_coordinates_distinguish_booleans_from_zero_and_one(self):
        layer = {"path": str(self.root/"obstacles.json"), "sha256": "A"*64}
        goal = self.goals[0]
        for key in ("request", "connector", "waypoint", "verification"):
            with self.subTest(key=key):
                route = self.obstacle_receipt(layer, goal)
                invalid = [False, True, 2]  # Compares equal to [0, 1, 2] in Python.
                if key == "request":
                    route["requestedStartXYZ"] = invalid
                elif key == "connector":
                    route["endpointConnectors"]["start"]["requestedXYZ"] = invalid
                elif key == "waypoint":
                    route["plannerResult"]["waypoints"][0]["pos"] = invalid
                else:
                    route["verification"]["route"]["points"] = [invalid, goal]
                route["routeId"] = local.shared._identity(route)
                with self.assertRaises(ValueError):
                    local._obstacle_candidate(route, self.start, goal, layer, "A", .3, .5)

    def test_partial_path_cannot_win(self):
        def change(index, value):
            if index == 1:
                value["status"] = value["plannerResult"]["status"] = "partial"
        self.change = change
        self.assertEqual(0, self.plan()["selected"]["index"])

    def test_negative_x_reaches_saved_mesh_query_as_a_coordinate(self):
        self.start = [-4, 1, 2]
        self.goals = [[-2.5, 1, 2], [-1, 1, 2]]
        # Match the peer's argparse handling of comma-separated XYZ values.
        parser = argparse.ArgumentParser(exit_on_error=False)
        parser.add_argument("--from", dest="start", type=local._xyz, required=True)
        parser.add_argument("--to", dest="goal", type=local._xyz, required=True)

        def query(args, **kwargs):
            coords, _ = parser.parse_known_args(args[5:])
            self.assertEqual(self.start, coords.start)
            self.assertEqual(self.goals[self.calls], coords.goal)
            return self.runner(args, **kwargs)

        result = self.plan(runner=query)
        self.assertEqual(2, self.calls)
        self.assertEqual(1, result["selected"]["index"])

    def test_null_surface_does_not_discard_other_complete_approach(self):
        def change(index, value):
            if index == 1:
                value["plannerResult"]["surfaceFollowing"] = None
        self.change = change
        result = self.plan()
        self.assertEqual(0, result["selected"]["index"])
        self.assertEqual("unavailable", result["alternatives"][1]["status"])
        self.assertIn("surface-path-incomplete", result["alternatives"][1]["reason"])

    def test_complete_path_with_excessive_snap_is_refused(self):
        def change(index, value):
            if index == 1:
                value["query"]["snappedGoalXYZ"] = [4, 1, 2]
                value["plannerResult"]["snappedGoalXYZ"] = [4, 1, 2]
        self.change = change
        result = self.plan()
        self.assertEqual(0, result["selected"]["index"])
        self.assertIn("endpoint-snap", result["alternatives"][1]["reason"])

    def test_nominal_snap_boundary_does_not_discard_the_shorter_approach(self):
        self.start = [7, 1, 2]
        self.goals = [[9, 1, 2], [10, 1, 2]]

        def change(index, value):
            if index == 1:
                value.update(candidate(self.start, self.goals[index], [self.start, [10.3, 1, 2]]))

        self.change = change
        self.assertEqual(1, self.plan()["selected"]["index"])

    def test_projection_boundaries_allow_only_roundoff(self):
        for offset in (10, -20000, 20000):
            start, goal = [offset - 5, offset, 0], [offset, offset, 0]
            for dimension, bound, error in ((0, .30, "snap"), (1, .30, "snap"), (2, .002, "projection")):
                def cost(delta):
                    projection = goal.copy()
                    endpoint = goal.copy()
                    if dimension == 2:
                        endpoint[0] += delta
                    else:
                        projection[dimension] += delta
                        endpoint = projection
                    return local._snap_cost(start, goal, [start, endpoint], start, projection, .30, .30)
                with self.subTest(offset=offset, dimension=dimension):
                    self.assertGreater(cost(bound)[0], 0)
                    with self.assertRaisesRegex(ValueError, error):
                        cost(bound + 1e-10)
        goal = [2, 1, 2]
        shifted = [1.0000000000000002, 1, 2]
        with self.assertRaisesRegex(ValueError, "snap"):
            local._snap_cost([1, 1, 2], goal, [shifted, goal], shifted, goal, 0, 0)

    def test_source_mutation_aborts_before_publication(self):
        self.change = lambda *_: self.patch.write_text("changed", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "local-planning-input-changed"):
            self.plan()
        self.assertFalse((self.output/"plan.json").exists())

    def test_wrong_host_and_duplicate_goals_refused_before_launch(self):
        for override in ({"expected_host": "WRONG-STATION"}, {"goals": [self.goals[0]]*2}):
            with self.subTest(override=override), self.assertRaises(ValueError):
                self.plan(**override)
        self.assertEqual(0, self.calls)

    def bound_pose(self, *, after=None, change_owner=False):
        owner = {"machine": "TEST-STATION", "gameBuildSha256": "A"*64, "unitKey": "123"}
        transform = {"kind": "identity", "qualification": "landmark-reprojection-candidate",
                     "owner": owner, "boundsXYZ": [-1, -1, -1, 10, 10, 10]}
        self.patch.write_text(json.dumps({"patchId": "a"*64, "coordinates": {
            "transformToRr2Native": transform}}), encoding="utf-8")
        identity = {**owner, "processId": 42, "processStartUtcTicks": 100}
        before = {"nativeXYZ": self.start, "runtimeIdentity": identity,
                  "sampledAtUtc": "2026-11-27T00:00:00Z"}
        end = deepcopy(before)
        end["sampledAtUtc"] = "2026-11-27T00:00:01Z"
        if after is not None:
            end["nativeXYZ"] = after
        if change_owner:
            end["runtimeIdentity"]["processStartUtcTicks"] += 1
        admission = {"sessionId": "test", "stopEpoch": 1, "stopLatched": False}
        self.enterContext(patch.object(local.shared, "_session_state", return_value=admission))
        self.pose = self.enterContext(patch.object(local.shared, "_current_pose",
                                                   side_effect=[before, end]))
        return before, end

    def test_current_pose_brackets_local_query_without_input(self):
        before, after = self.bound_pose()
        result = self.plan(start=None, from_current=True, session="test")
        self.assertEqual(1, result["selected"]["index"])
        self.assertEqual(before, result["startObservation"])
        self.assertEqual(after, result["postPlanningObservation"])
        self.assertEqual(self.start, result["startXYZ"])
        self.assertFalse(result["inputSent"])
        self.assertFalse(result["movementEligible"])
        self.assertEqual(2, self.pose.call_count)
        self.assertIsNone(result["observationBlocker"])

    def test_current_pose_drift_invalidates_selection(self):
        self.bound_pose(after=[.5, 1, 2])
        result = self.plan(start=None, from_current=True, session="test")
        self.assertIsNone(result["selected"])
        self.assertEqual("unavailable", result["status"])
        self.assertIn("moved-during-local-planning", result["observationBlocker"])

    def test_current_pose_changed_epoch_invalidates_selection(self):
        self.bound_pose(change_owner=True)
        result = self.plan(start=None, from_current=True, session="test")
        self.assertIsNone(result["selected"])
        self.assertIn("owner-or-stop-epoch-changed", result["observationBlocker"])

    def test_repeated_pose_is_not_fresh_feedback(self):
        before, after = self.bound_pose()
        after["sampledAtUtc"] = before["sampledAtUtc"]
        result = self.plan(start=None, from_current=True, session="test")
        self.assertIsNone(result["selected"])
        self.assertIn("did-not-advance", result["observationBlocker"])

    def test_stop_epoch_change_invalidates_selection(self):
        self.bound_pose()
        original = local.shared._session_state.return_value
        local.shared._session_state.side_effect = [original, {**original, "stopEpoch": 2}]
        result = self.plan(start=None, from_current=True, session="test")
        self.assertIsNone(result["selected"])
        self.assertIn("owner-or-stop-epoch-changed", result["observationBlocker"])

    def test_current_pose_outside_scope_refuses_before_query(self):
        before, _ = self.bound_pose()
        before["nativeXYZ"] = [20, 1, 2]
        with self.assertRaisesRegex(ValueError, "outside-qualified-map-scope"):
            self.plan(start=None, from_current=True, session="test")
        self.assertEqual(0, self.calls)
        self.assertFalse(self.output.exists())

    def test_unpinned_frame_and_wrong_map_owner_refuse_current_pose(self):
        before, _ = self.bound_pose()
        document = json.loads(self.patch.read_text())
        frame = document["coordinates"]["transformToRr2Native"]
        frame["owner"]["unitKey"] = "456"
        with self.assertRaisesRegex(ValueError, "map-owner-mismatch"):
            local._scoped_pose(document, before)
        frame["kind"] = "unknown"
        with self.assertRaisesRegex(ValueError, "identity-transform"):
            local._scoped_pose(document, before)

    def test_current_mode_requires_explicit_session_and_saved_mesh(self):
        for override in ({"start": None, "from_current": True},
                         {"from_current": True, "session": "test"},
                         {"session": "test"},
                         {"start": None, "from_current": True, "session": "test",
                          "obstacles": self.root/"layer.json"}):
            with self.subTest(override=override), self.assertRaises(ValueError):
                self.plan(**override)
        self.assertEqual(0, self.calls)

    def test_mapped_obstacles_keep_good_alternate_and_explain_rejections(self):
        # Exercise the same on-disk publication and ranking path as the peer
        # planner. Neither a broken verification nor missing coverage is clear.
        layer = self.root / "obstacles.json"
        layer.write_text("{}", encoding="utf-8")
        source = local.shared._reference(layer)
        goals = self.goals + [[4, 1, 2]]

        def query(args, **kwargs):
            goal = json.loads(args[7])
            route = self.obstacle_receipt(source, goal)
            folder = Path(args[8])
            folder.mkdir()
            code = 0
            if goal == goals[0]:
                route["verification"] = None
            elif goal == goals[1]:
                route.update(status="unavailable", coverageStatus="unknown",
                             obstacleCleared=False, reason="unknown-coverage-requires-explicit-diagnostic-opt-in")
                code = 2
            route["routeId"] = local.shared._identity(route)
            (folder / "route.json").write_text(json.dumps(route), encoding="utf-8")
            return subprocess.CompletedProcess(args, code, "", "")

        result = self.plan(patch=None, build=None, obstacles=layer, area="A", goals=goals, runner=query)
        self.assertEqual(2, result["selected"]["index"])
        self.assertIn("verification", result["alternatives"][0]["reason"])
        self.assertIn("unknown-coverage", result["alternatives"][1]["reason"])
        self.assertFalse(result["inputSent"])
        self.assertFalse(result["movementEligible"])

    def test_verified_obstacle_clearance_cannot_override_local_avoid_zone(self):
        layer = self.root / "obstacles.json"
        layer.write_text("{}", encoding="utf-8")
        source = local.shared._reference(layer)

        def query(args, **kwargs):
            route = self.obstacle_receipt(source, json.loads(args[7]))
            route["routeId"] = local.shared._identity(route)
            folder = Path(args[8])
            folder.mkdir()
            (folder / "route.json").write_text(json.dumps(route), encoding="utf-8")
            return subprocess.CompletedProcess(args, 0, "", "")

        result = self.plan(patch=None, build=None, obstacles=layer, area="A", runner=query,
                           goals=[[2, 1, 2], [0, 1, 6]], avoid_zones=[[1, 1, 2, .25, .5]])
        self.assertEqual(1, result["selected"]["index"])
        blocked = result["alternatives"][0]
        self.assertEqual("known-geometry-clear", blocked["plannerStatus"])
        self.assertEqual("intersects-avoid-zone", blocked["reason"])
        self.assertAlmostEqual(.375, blocked["exclusionHit"]["fraction"])

    def test_obstacle_planner_binds_raw_endpoints_and_digest(self):
        layer = {"path": str(self.root/"obstacles.json"), "sha256": "A"*64}
        start, goal = [-.125, 1, 2], [2.125, 1, 2]

        def check(changed=None):
            route = self.obstacle_receipt(layer, self.goals[0])
            route.update(requestedStartXYZ=start, requestedGoalXYZ=goal)
            route["endpointConnectors"]["start"]["requestedXYZ"] = start
            route["endpointConnectors"]["goal"]["requestedXYZ"] = goal
            raw = route["plannerResult"]
            raw.update(requestedStartXYZ=start, requestedGoalXYZ=goal,
                       snappedStartXYZ=self.start, snappedGoalXYZ=self.goals[0])
            # Recompute both hashes after changing one nested endpoint so
            # only its disagreement with the outer connector can reject it.
            if changed and changed != "digest":
                raw[changed] = [.25, 1, 2]
            route["plannerResultSha256"] = "0"*64 if changed == "digest" else local.shared._identity(raw)
            route["routeId"] = local.shared._identity(route)
            return local._obstacle_candidate(route, start, goal, layer, "A", .3, .5)

        self.assertEqual((2.0, 2.25), check())
        for field in ("requestedStartXYZ", "requestedGoalXYZ", "snappedStartXYZ", "snappedGoalXYZ", "digest"):
            with self.subTest(field=field), self.assertRaises(ValueError):
                check(field)

    def test_obstacle_receipt_and_scope_boundary(self):
        layer = {"path": str(self.root/"obstacles.json"), "sha256": "A"*64}
        points = [self.start, self.goals[0]]
        result = self.obstacle_receipt(layer, self.goals[0])

        def check(value):
            value["routeId"] = local.shared._identity({k: v for k, v in value.items() if k != "routeId"})
            return local._obstacle_candidate(value, *points, layer, "A", .3, .5)
        self.assertEqual((2.0, 2.0), check(result))
        for field in ("coverage", "obstacles", "physicalAgentProfile", "plannerResult", "endpointConnectors"):
            with self.subTest(field=field), self.assertRaises(ValueError):
                check(dict(result, **{field: None}))
        bad = deepcopy(result)
        del bad["obstacles"]["obstacleLayerId"], bad["verification"]["obstacleLayerId"]
        with self.assertRaisesRegex(ValueError, "source"):
            check(bad)
        bad = deepcopy(result)
        bad["verification"]["capsule"]["agentRadius"] = True
        bad["physicalAgentProfile"]["agent_radius"] = 1
        with self.assertRaisesRegex(ValueError, "verification"):
            check(bad)
        bad = deepcopy(result)
        bad.update(coverageStatus="unknown", obstacleCleared=False)
        with self.assertRaisesRegex(ValueError, "coverage"):
            check(bad)
        bad = deepcopy(result)
        bad["verification"]["route"]["points"] = [[99, 1, 2], points[1]]
        with self.assertRaisesRegex(ValueError, "verification"):
            check(bad)
        bad = deepcopy(result)
        bad["verification"]["capsule"]["agentRadius"] = .25
        with self.assertRaisesRegex(ValueError, "verification"):
            check(bad)
        bad = deepcopy(result)
        bad["plannerResult"]["waypoints"][0]["flags"] = 4
        with self.assertRaisesRegex(ValueError, "offmesh"):
            check(bad)
        for schema in (local.SCHEMA, "riftworld.obstacle-aware-route/1",
                       "riftworld.route-draft/1", "riftworld.route-draft-check/1"):
            with self.assertRaisesRegex(ValueError, "scoped-adoption"):
                reject_review_route({"schema": schema, "waypoints": [["x", 1, 2]]})


if __name__ == "__main__":
    unittest.main()
