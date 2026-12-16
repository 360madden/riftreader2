"""Offline mapped-obstacle detours using signed, per-query route fixtures."""
import json
import math
from pathlib import Path
import subprocess
import unittest

from scripts import waypoint_local_plan as local
from scripts.waypoint_local_detour import plan_detour
from tests.test_waypoint_local_plan import LocalPlanFixture as _LocalPlanFixture


class ObstacleDetourTests(_LocalPlanFixture):
    def plan(self, case="clear", side=1):
        layer = self.root / "obstacles.json"
        layer.write_text("{}", encoding="utf-8")
        source = local.shared._reference(layer)
        self.output = self.root / f"{case}-{side}"
        self.queries = {}

        def query(args, **kwargs):
            self.assertEqual([source["path"], "A"], args[4:6])
            start, goal = map(json.loads, args[6:8])
            route = self.obstacle_receipt(source, goal, start=start)
            raw = route["plannerResult"]
            raw.update(requestedStartXYZ=start, requestedGoalXYZ=goal, snappedStartXYZ=start, snappedGoalXYZ=goal)
            if case == "verification" and side * goal[2] > 0:
                del route["verification"]
            if case == "coverage" and side * start[2] > 0:
                route["coverage"]["complete"] = False
            if start[2] or goal[2]:
                # Make both legs agree with each other but not the direct query.
                if case == "profile":
                    route["physicalAgentProfile"]["agent_radius"] = .4
                    route["verification"]["capsule"]["agentRadius"] = .4
                if case == "layer" or (case == "onward-layer" and start[2]):
                    route["obstacles"]["obstacleLayerId"] = route["verification"]["obstacleLayerId"] = "other"
            if case in ("gap", "snap-gap") and start[2]:
                # Disagree only at the join, within one route's projection tolerance.
                displaced = [.001, *start[1:]]
                if case == "gap":
                    route["points"][0] = route["verification"]["route"]["points"][0] = displaced
                    raw["waypoints"][0]["pos"] = displaced
                else:
                    route["endpointConnectors"]["start"]["snappedXYZ"] = raw["snappedStartXYZ"] = displaced
            route["verifiedPolylineSha256"] = local.shared._identity(route["points"])
            route["plannerResultSha256"] = local.shared._identity(raw)
            route["routeId"] = local.shared._identity(route)
            path = Path(args[8]) / "route.json"
            path.parent.mkdir()
            path.write_text(json.dumps(route), encoding="utf-8")
            if case == "changed" and len(self.queries) == 4:
                earlier = list(self.queries)[1]
                earlier.write_bytes(earlier.read_bytes() + b" ")
            self.queries[path] = (start, goal)
            return subprocess.CompletedProcess(args, 0, "", "")

        return plan_detour(expected_host="TEST-STATION", start=[-4, 1, 0], goals=[[4, 1, 0]],
                           obstacles=layer, area="A", avoid_zones=[[0, 1, 0, 1, 1]],
                           output_directory=self.output, runner=query)

    def test_two_complete_flanks_preserve_the_original_and_pin_both_legs(self):
        result = self.plan()
        direct = json.loads((self.output / "plan.json").read_text(encoding="utf-8"))
        self.assertIsNone(direct["selected"])
        self.assertEqual("intersects-avoid-zone", direct["alternatives"][0]["reason"])
        self.assertEqual(result, json.loads((self.output / "detour.json").read_text(encoding="utf-8")))
        self.assertFalse(result["inputSent"] or result["movementEligible"] or result["currentRouteChanged"])
        (start, goal), *legs = self.queries.values()
        probes = sorted(b for a, b in legs if a == start)
        self.assertEqual(2, len(probes))
        self.assertLess(probes[0][2], -1)
        self.assertGreater(probes[1][2], 1)
        self.assertCountEqual(legs, [(start, via) for via in probes] + [(via, goal) for via in probes])
        selected = result["selected"]
        via = selected["viaXYZ"]
        self.assertIn(via, probes)
        self.assertTrue(all(p[:2] == [0, 1] for p in probes))
        self.assertAlmostEqual(math.dist(start, via) + math.dist(via, goal), selected["score"])
        self.assertEqual(2, len(selected["legs"]))
        for ref, endpoints in zip(selected["legs"], [(start, via), (via, goal)]):
            self.assertEqual(local.shared._reference(ref["path"]), ref)
            self.assertEqual(endpoints, self.queries[Path(ref["path"])])

    def test_unverified_first_or_uncovered_second_leg_leaves_only_the_other_flank(self):
        for case in ("verification", "coverage"):
            for side in (-1, 1):
                with self.subTest(case=case, side=side):
                    self.assertLess(side * self.plan(case, side)["selected"]["viaXYZ"][2], 0)

    def test_individually_valid_routes_must_share_the_direct_context_and_meet_exactly(self):
        for case, reason in (("profile", "first-leg-context-mismatch"), ("layer", "first-leg-context-mismatch"),
                             ("onward-layer", "second-leg-context-mismatch"),
                             ("gap", "disconnected-detour-legs"), ("snap-gap", "disconnected-detour-legs")):
            with self.subTest(case=case):
                result = self.plan(case)
                self.assertIsNone(result["selected"])
                self.assertEqual([reason, reason], [r["reason"] for r in result["alternatives"]])

    def test_last_query_cannot_change_an_earlier_candidate_before_publication(self):
        with self.assertRaisesRegex(ValueError, "detour-source-changed"):
            self.plan("changed")
        self.assertEqual(5, len(self.queries))
        self.assertFalse((self.output / "detour.json").exists())


if __name__ == "__main__":
    unittest.main()
