"""Offline bridge assembly, source fidelity and replay controls."""
from copy import deepcopy
import unittest

from scripts import waypoint_bridge_corridor as bridge
from scripts.waypoint_candidate_adoption import reject_review_route
from scripts.waypoint_corridor import assemble
from scripts.waypoint_support_margin import endpoint_example
from tests.test_waypoint_bridge_fence import corridor
from tests.test_waypoint_corridor import app, terrain_replay


def surface():
    faces = []
    for x in range(38):
        a, b, c, d = (x, 0, -1), (x, 0, 1), (x+1, 0, -1), (x+1, 0, 1)
        faces.extend([[a, b, c], [b, c, d]])
    return faces


class BridgeCorridorTests(unittest.TestCase):
    def test_project_uses_uncertainty_envelope_and_keeps_stationary_goals(self):
        points = [[.25, .060, 0], [.25, .060, 0], [37.75, .061, 0]]
        source = deepcopy(points)
        deck = surface()
        arc, hits, nominal, ids, deltas = bridge._project(points, deck, deck)
        self.assertEqual(points, source)
        self.assertEqual(len(ids), 76)
        self.assertEqual(hits, [0, 1, len(arc)-1])
        self.assertEqual(len(nominal)+1, len(arc))
        self.assertEqual(arc[0], arc[1])
        self.assertGreater(len(arc), 38)
        self.assertAlmostEqual(min(deltas), bridge.guide.R-.5+bridge.guide.Y-.061)
        self.assertTrue(all(abs(e) < bridge.guide.Y for e in deltas))

    def test_unsupported_or_out_of_band_goals_do_not_get_repaired(self):
        deck = surface()
        for z, y in ((0., .04), (.999, .06)):
            with self.subTest(z=z), self.assertRaises(ValueError):
                bridge._project([[.25, y, z], [37.75, y, z]], deck, deck)

    def test_controller_arrival_at_planner_goals_cannot_establish_deck_clearance(self):
        # The synthetic controller steers in XZ. Preserve the independent
        # terrain feedback and replay the same motion with nominal goal Y.
        deck = surface()
        planner, _, nominal, _, _ = bridge._project([[.25, .06, 0.], [37.75, .06, 0.]], deck, deck)
        self.assertEqual([p[::2] for p in planner], [p[::2] for p in nominal])
        self.assertTrue(all(a[1] > b[1] for a, b in zip(planner, nominal)))
        guide = bridge.guide
        bounds = app.ArrivalBounds.independent_reads(**guide.ERRORS)
        errors = dict(**guide.ERRORS, tracking_error=guide.SHELL)
        self.assertTrue(guide.sweep_track(planner, deck, **errors)["positiveSeparationProved"])
        for case, seed in (("combined", 0), ("fast", 4)):
            with self.subTest(response=case):
                legs, calls, samples, arc = terrain_replay(planner, case, seed, bounds, deck, offset=.06)
                control = terrain_replay(nominal, case, seed, bounds, deck, offset=.06)
                self.assertEqual((calls, samples), control[1:3])
                self.assertEqual(len(legs), len(planner))
                self.assertTrue(all(l["status"] == "arrived" and l["allPulsesReleased"]
                                    and l["distance"]+guide.XZ <= .30
                                    and abs(l["position"]["y"]-l["goal"]["y"])+guide.Y <= .50
                                    for l in legs))
                self.assertEqual(arc["maxJump"], 0)
                self.assertTrue(all(y == .06 and abs(z)+guide.XZ < 1. for x, y, z in samples))
                swept = guide.sweep_track(arc["pointsXYZ"], deck, **errors)
                self.assertFalse(swept["positiveSeparationProved"])
                # One admissible downward displacement at a real simulated
                # translation endpoint suffices, without changing XZ at all.
                self.assertTrue(any((w := endpoint_example(p, face, 0., guide.Y, guide.SHELL))
                                    and w["overlaps"] for p in samples[1:] for face in deck))

    def test_source_index_map_preserves_multiplicity_and_extra_seams(self):
        goals = [[0, 0, 0], [1, 0, 0], [1, .01, 0], [3, 0, 0]]
        knots = [[x, .07, 0] for x in (0, .5, 1, 2, 3)]
        out, indices = bridge._map_goals(goals, knots)
        self.assertEqual(indices, [0, 2, 3, 5])
        self.assertEqual(out[2], out[3])
        self.assertEqual(len(out), 6)
        for bad in (knots[::-1], knots[:2]+knots[3:], knots[:-1], knots+knots[:1]):
            with self.assertRaises(ValueError):
                bridge._map_goals(goals, bad)

    def test_complete_fixture_reassembles_but_cannot_become_a_live_route(self):
        source = corridor()
        original = deepcopy(source)
        goals = source["pointsXYZ"]
        arc = [[x, y+.01, z] for x, y, z in goals]
        arc.insert(95, [(x+y)/2 for x, y in zip(arc[94], arc[95])])
        indexes = [i+(i >= 95) for i in range(len(goals))]
        doc = bridge._document(source, arc, indexes)
        self.assertEqual(source, original)
        self.assertEqual(doc["sourceReview"], original)
        self.assertEqual(assemble(doc)["pointsXYZ"], arc)
        self.assertEqual([p["kind"] for p in doc["segments"]], ["modeled"]*7)
        self.assertTrue(doc["STOP"] and doc["simulationOnly"])
        self.assertFalse(doc["contactResponseVerified"])
        self.assertEqual(bridge.pins.audit_corridor(source)["checkpoint"]["firstBlockedGoal"], 117)
        for candidate in (doc, assemble(doc)):
            with self.assertRaisesRegex(ValueError, "not-playable"):
                reject_review_route(candidate)

    def test_box_bound_accounts_for_middle_and_independent_errors(self):
        path = [[0., 0., 0.], [10., 0., 0.]]
        for z, expected in ((.91, False), (.911, True)):
            box = [[4., .8, z], [5., .9, z+1]]
            self.assertEqual(bridge._box_gap(path, [box]) > .30, expected)
        ceiling = [[4., 2.21, 0.], [5., 2.3, 0.]]
        self.assertLess(bridge._box_gap(path, [ceiling]), .30)

    def test_source_digest_and_assembly_are_both_mandatory(self):
        model = dict(proposedXYZ=corridor()["pointsXYZ"], guide92=121, pins={
            "tests\\fixtures\\watch_bridge_plaza.json":
                "8F68A2C3B951F8D42AF6BED10E5ED41698087232E1F3B2F7FB6058F97B06F1A8",
            "tests\\fixtures\\watch_east_detour.json":
                "685055EFB7A7F514E63F127698153E6D6DCE663FBA967A36FBCE370F10DF2C7D"})
        route, stop = bridge._source(model)
        self.assertEqual(route["pointCount"], 280)
        self.assertTrue(stop["requestedGoalFenced"])
        model["proposedXYZ"][0][1] += .0001
        with self.assertRaisesRegex(ValueError, "source"):
            bridge._source(model)
        model["pins"]["tests\\fixtures\\watch_east_detour.json"] = "0"*64
        with self.assertRaisesRegex(ValueError, "changed"):
            bridge._source(model)
