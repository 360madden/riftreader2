"""Offline detour selection through the real planner and a synthetic mesh query."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import subprocess
import unittest

from scripts import waypoint_local_plan as local
from scripts.waypoint_candidate_adoption import reject_review_route
from scripts.waypoint_local_detour import plan_detour
from tests.test_waypoint_local_plan import LocalPlanFixture, candidate
from tests.test_waypoint_navigation_candidate import sign


class LocalDetourTests(LocalPlanFixture):
    def setUp(self):
        super().setUp()
        self.start, self.goal = [-4, 1, 0], [4, 1, 0]
        self.zones = [[0, 1, 0, 1, 1]]
        self.calls = []
        self.published = {}

    def query(self, command, **kwargs):
        self.assertEqual(command[2:5], ["-m", "riftworld", "query"])
        parser = argparse.ArgumentParser(exit_on_error=False)
        parser.add_argument("--from", dest="start", type=local._xyz, required=True)
        parser.add_argument("--to", dest="goal", type=local._xyz, required=True)
        parser.add_argument("--out", type=Path, required=True)
        args, _ = parser.parse_known_args(command[5:])
        start, goal = args.start, args.goal
        self.calls.append((start, goal))
        if (start, goal) == (self.start, self.goal):
            doc = candidate(start, goal, [start, goal])
        else:
            # Supply real, continuous corner paths on both sides of the zone.
            outbound = start == self.start
            via = goal if outbound else start
            corner = [start[0] if outbound else goal[0], 1, via[2]]
            doc = self.make_leg(start, goal, corner, outbound)
        raw = json.dumps(sign(doc)).encode("utf-8")
        args.out.write_bytes(raw)
        self.published[args.out] = raw
        return subprocess.CompletedProcess(command, 0, "", "")

    def plan(self, make_leg=None):
        self.make_leg = make_leg or (lambda a, b, corner, first: candidate(a, b, [a, corner, b]))
        self.calls.clear()
        output = self.root / f"plan-{len(self.published)}"
        result = plan_detour(expected_host="TEST-STATION", start=self.start, goals=[self.goal],
                             patch=self.patch, build=self.build, output_directory=output,
                             avoid_zones=self.zones, runner=self.query)
        self.assertEqual("rr2.local-detour-review/1", result["schema"])
        self.assertEqual(result, json.loads((output/"detour.json").read_bytes()))
        direct = json.loads((output/"plan.json").read_bytes())
        self.assertEqual([self.goal], [row["goalXYZ"] for row in direct["alternatives"]])
        self.assertEqual((self.start, self.goal), self.calls[0])
        self.assertLessEqual(len(self.calls), 5)
        for key in ("movementEligible", "inputSent", "currentRouteChanged"):
            self.assertIs(result[key], False)
        with self.assertRaisesRegex(ValueError, "scoped-adoption"):
            reject_review_route(result)
        for path, raw in self.published.items():
            self.assertEqual(raw, path.read_bytes())
        return result["selected"]

    def leg(self, ref):
        raw = self.published[Path(ref["path"])]
        self.assertEqual(hashlib.sha256(raw).hexdigest(), ref["sha256"].lower())
        return [p["xyz"] for p in json.loads(raw)["points"]]

    def relocated_queries(self, *, mutate=False):
        upstream = self.root / "local-upstream"
        upstream.mkdir()
        local.shared._configured_riftworld_upstream.return_value = upstream
        files = {}
        for key, name in (("navmesh", "mesh.bin"), ("preparedObj", "prepared.obj")):
            path = self.root / name
            path.write_bytes(key.encode())
            files[key] = {"path": name, "sha256": local.shared._hash(path)}
        self.build.write_text(json.dumps({"schema": "riftworld.navigation-build/1",
            "buildId": "B"*64, "pipelineCheckout": str(self.root / "old"), "files": files}))
        query, builds = self.query, []

        def observe(command, **kwargs):
            builds.append(Path(command[command.index("--build")+1]))
            result = query(command, **kwargs)
            if len(builds) == 2:
                self.direct_bytes = (self.root / "plan-0" / "plan.json").read_bytes()
            if mutate and len(builds) == 5:
                builds[0].with_name("mesh.bin").write_bytes(b"changed")
            return result

        self.query = observe
        return builds

    def test_detour_reuses_one_relocated_build(self):
        builds = self.relocated_queries()
        self.assertIsNotNone(self.plan())
        self.assertEqual([self.root / "plan-0" / "navigation-build" / "navigation.json"] * 5, builds)
        self.assertEqual(b"navmesh", builds[0].with_name("mesh.bin").read_bytes())

    def test_changed_relocated_mesh_blocks_detour_publication(self):
        builds = self.relocated_queries(mutate=True)
        with self.assertRaisesRegex(ValueError, "detour-build-asset-changed"):
            self.plan()
        self.assertEqual(5, len(builds))
        self.assertEqual(b"navmesh", (self.root / "mesh.bin").read_bytes())
        self.assertEqual(self.direct_bytes, (self.root / "plan-0" / "plan.json").read_bytes())
        self.assertFalse((self.root / "plan-0" / "detour.json").exists())

    def test_second_zone_rules_out_only_one_side(self):
        self.zones.append([2, 1, 1.5, .25, .5])
        self.assertLess(self.plan()["viaXYZ"][2], 0)
        self.zones.append([2, 1, -1.5, .25, .5])
        self.assertIsNone(self.plan())

    def test_excluded_goal_cannot_be_rescued_by_an_intermediate_point(self):
        self.zones.append([4, 1, 0, .2, .2])
        self.assertIsNone(self.plan())
        self.assertEqual(1, len(self.calls))
        report = json.loads((self.root / "plan-0" / "detour.json").read_bytes())
        self.assertEqual("goal-inside-avoid-zone", report["reason"])

    def test_cli_rejects_session_mode_multiple_goals_and_missing_zones_before_planning(self):
        from contextlib import redirect_stdout
        import io
        from unittest.mock import patch

        common = ["--try-detour", "--expected-host", "TEST-STATION", "--to=4,1,0",
                  "--patch", str(self.patch), "--build", str(self.build), "--out-dir", str(self.output)]
        zone = "--avoid-zone=0,1,0,1,1"
        for extra in (["--from=-4,1,0"], ["--from=-4,1,0", "--to=6,1,0", zone],
                      ["--from-current", "--session", "example", zone]):
            stream = io.StringIO()
            with self.subTest(args=extra), patch.object(local.shared, "_session_state") as observe, redirect_stdout(stream):
                self.assertEqual(2, local.main(common + extra))
                self.assertIn("detour-requires", json.loads(stream.getvalue())["reason"])
                observe.assert_not_called()
                self.assertFalse(self.output.exists())

    def test_clear_direct_path_needs_one_query(self):
        self.zones = [[0, 5, 0, 1, 1]]
        selected = self.plan()
        self.assertEqual(1, len(self.calls))
        self.assertIsNone(selected["viaXYZ"])
        self.assertEqual(8, selected["score"])
        ref, = selected["legs"]
        self.assertEqual([self.start, self.goal], self.leg(ref))

    def test_selected_detour_references_two_continuous_legs_to_original_goal(self):
        selected = self.plan()
        self.assertEqual(5, len(self.calls))
        probes = [goal for start, goal in self.calls[1:] if start == self.start]
        self.assertEqual(2, len(probes))
        self.assertLess(probes[0][2] * probes[1][2], 0)
        for via in probes:
            self.assertEqual([0, 1], via[:2])
            self.assertGreater(abs(via[2]), 1)
            self.assertIn((via, self.goal), self.calls)
        first, second = map(self.leg, selected["legs"])
        self.assertEqual(self.start, first[0])
        self.assertEqual(selected["viaXYZ"], first[-1])
        self.assertEqual(first[-1], second[0])
        self.assertEqual(self.goal, second[-1])
        length = sum(math.dist(a, b) for leg in (first, second) for a, b in zip(leg, leg[1:]))
        self.assertAlmostEqual(length, selected["score"])

    def test_clear_first_legs_cannot_rescue_blocked_return_legs(self):
        def route(a, b, corner, first):
            return candidate(a, b, [a, corner if first else [0, 1, 0], b])
        self.assertIsNone(self.plan(route))

    def test_total_cost_beats_the_shortest_first_leg(self):
        def route(a, b, corner, first):
            points = [a, corner, b]
            if first and corner[2] < 0:
                points.insert(1, [-6, 1, 0])
            if not first and corner[2] > 0:
                points.insert(2, [30, 1, 0])
            return candidate(a, b, points)
        selected = self.plan(route)
        self.assertLess(selected["viaXYZ"][2], 0)

    def test_shared_projection_is_the_via_and_only_outer_connectors_add_cost(self):
        def route(a, b, corner, first):
            # Both queries project the requested probe (x=0) to x=.1.
            via = [.1, 1, corner[2]]
            points = ([[-3.875, 1, 0], corner, via] if first else
                      [via, corner, [3.75, 1, 0]])
            return candidate(a, b, points)

        selected = self.plan(route)
        first, second = map(self.leg, selected["legs"])
        self.assertEqual(.1, selected["viaXYZ"][0])
        self.assertEqual(first[-1], selected["viaXYZ"])
        self.assertEqual(first[-1], second[0])
        length = sum(math.dist(a, b) for leg in (first, second) for a, b in zip(leg, leg[1:]))
        self.assertAlmostEqual(length + .125 + .25, selected["score"])

    def test_tiny_surface_gap_at_probe_cannot_be_bridged(self):
        def route(a, b, corner, first):
            # Both requests and projections still agree at the probe. The
            # second actual path starts .001 away, within one-leg tolerance.
            initial = a if first else [a[0]+.001, a[1], a[2]]
            doc = candidate(a, b, [initial, corner, b])
            doc["query"]["snappedStartXYZ"] = doc["plannerResult"]["snappedStartXYZ"] = a
            return doc
        self.assertIsNone(self.plan(route))

    def test_one_mismatched_return_leg_does_not_discard_the_other_side(self):
        def route(a, b, corner, first):
            points = [a, corner, b]
            if first and corner[2] < 0:
                points.insert(1, [-6, 1, 0])  # Make the valid pair more expensive.
            doc = candidate(a, b, points)
            if not first and corner[2] > 0:
                doc["coordinates"]["frameId"] = "another-frame"
            return doc
        self.assertLess(self.plan(route)["viaXYZ"][2], 0)

    def test_matching_legs_must_also_match_the_original_query_context(self):
        for field in ("world", "frame", "profile"):
            def route(a, b, corner, first):
                doc = candidate(a, b, [a, corner, b])
                if field == "world":
                    doc["world"]["sourceWorld"] = "different"
                elif field == "frame":
                    doc["coordinates"]["frameId"] = "other-frame"
                else:
                    doc["planner"]["profile"]["agent_radius"] = .75
                return doc
            with self.subTest(field=field):
                self.assertIsNone(self.plan(route))


if __name__ == "__main__":
    unittest.main()
