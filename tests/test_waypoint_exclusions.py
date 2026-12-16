"""Regression cases for route screening in the planner's Y-up map frame."""
import math
import unittest

from scripts.waypoint_exclusions import detour_probes, first_intersection, normalize_zones


UNIT = (0, 0, 0, 1, 1)


class ExclusionTests(unittest.TestCase):
    def test_segment_crosses_without_a_waypoint_inside(self):
        self.assertEqual({"zoneIndex": 0, "segmentIndex": 0, "fraction": .25},
                         first_intersection([[-2, 0, 0], [2, 0, 0]], [UNIT]))

    def test_skip_overpass_and_select_first_crossing_in_traversal_order(self):
        path = [[-5, 4, 0], [5, 4, 0], [5, 0, 0], [-5, 0, 0], [5, 0, 0]]
        zones = [(-2, 0, 0, .5, 1), (2, 0, 0, .5, 1)]
        self.assertEqual({"zoneIndex": 1, "segmentIndex": 2, "fraction": .25},
                         first_intersection(path, zones))

    def test_entry_requires_simultaneous_height_and_radius_contact(self):
        # The segment enters the horizontal disk at 1/4 and leaves at 3/4.
        start = [-2, 0, 0]
        self.assertIsNone(first_intersection([start, [2, 5, 0]], [UNIT]))
        self.assertEqual(.25, first_intersection([start, [2, 4, 0]], [UNIT])["fraction"])
        self.assertEqual(.5, first_intersection([[-2, 3, 0], [2, -1, 0]], [UNIT])["fraction"])

    def test_sloped_path_touches_translated_cap_rim_in_both_directions(self):
        # At the midpoint the path enters the disk just as it leaves the
        # slab. 300.6 - 300 rounds high and can put those events out of order.
        for y in (30., 300., 1000., 10000., -10000.):
            for sign in (-1, 1):
                path = [[100, y, 0], [110, y + sign * .6, 0]]
                for points in (path, path[::-1]):
                    with self.subTest(points=points):
                        zone = [105.5, y, 0, .5, .3]
                        self.assertAlmostEqual(.5, first_intersection(points, [zone])["fraction"])
                        # Lowering the cap or shifting the disk along X
                        # separates the two intervals by a real gap.
                        self.assertIsNone(first_intersection(points, [[105.5, y, 0, .5, .3 - 1e-10]]))
                        self.assertIsNone(first_intersection(points, [[105.5 + 1e-9, y, 0, .5, .3]]))

    def test_closed_caps_and_side_tangency(self):
        for y in (-1, 1):
            hit = first_intersection([[1, y, -2], [1, y, 2]], [UNIT])
            self.assertEqual(.5, hit["fraction"])
        self.assertIsNone(first_intersection([[1.000001, 0, -2], [1.000001, 0, 2]], [UNIT]))
        self.assertIsNone(first_intersection([[-2, 1.000001, 0], [2, 1.000001, 0]], [UNIT]))
        self.assertEqual(1, first_intersection([[0, 0, -3], [0, 0, -1]], [UNIT])["fraction"])

    def test_oblique_tangent_and_departure_from_edge(self):
        # Direction (8, -15) is tangent at (15, 8) on a radius-17 circle.
        hit = first_intersection([[7, 0, 23], [31, 0, -22]], [(0, 0, 0, 17, 1)])
        self.assertAlmostEqual(1 / 3, hit["fraction"], places=13)
        for edge, outside, radius in (([0, 0, 18], [-5, -3, 19], 18),
                                      ([8, 0, -6], [4, 0, -12], 10)):
            self.assertEqual(0, first_intersection([edge, outside], [(0, 0, 0, radius, 1)])["fraction"])
            self.assertEqual(1, first_intersection([outside, edge], [(0, 0, 0, radius, 1)])["fraction"])

    def test_translated_decimal_boundaries_and_near_misses(self):
        # 10.3 - 10 rounds above .3. Translation must preserve which floor
        # intersects the path and whether a tangent hits the cylinder.
        for offset in (10., 20000., -20000.):
            for sign in (-1, 1):
                p = [-10, offset, offset]
                q = [-5, offset, offset]
                for extra in (0., 1e-10):
                    edge = offset + sign * (.3 + extra)
                    cases = [
                        ([p, q], [-7, edge, offset, .25, .3], .55),
                        ([p, q], [-7, offset, edge, .3, .25], .6),
                        ([p], [-10, offset, edge, .3, .25], 0),
                        ([p, [-10, offset + 1, offset]], [-10, offset, edge, .3, 1], 0),
                        ([[-10, offset - sign, offset], p], [-10, edge, offset, 1, .3], 1),
                    ]
                    for path, zone, fraction in cases:
                        with self.subTest(path=path, zone=zone):
                            hit = first_intersection(path, [zone])
                            if extra:
                                self.assertIsNone(hit)
                            else:
                                self.assertIsNotNone(hit)
                                self.assertAlmostEqual(fraction, hit["fraction"], places=12)

    def test_vertical_and_zero_length_paths(self):
        self.assertEqual(.25, first_intersection([[0, -2, 0], [0, 2, 0]], [UNIT])["fraction"])
        self.assertIsNone(first_intersection([[2, 2, 0], [2, -2, 0]], [UNIT]))
        self.assertIsNone(first_intersection([[2, 0, 0], [2, 0, 0]], [UNIT]))
        for path in ([[1, 0, 0]], [[1, 0, 0], [1, 0, 0]], [[0, 0, 0], [10, 10, 10]]):
            self.assertEqual({"zoneIndex": 0, "segmentIndex": 0, "fraction": 0.0},
                             first_intersection(path, [UNIT, UNIT]))

    def test_zone_validation_and_no_exclusions(self):
        self.assertEqual([list(UNIT)] * 8, normalize_zones((UNIT,) * 8))
        self.assertIsNone(first_intersection([[0, 0, 0]], []))
        for zones in (None, "0,0,0,1,1", [UNIT] * 9, [UNIT[:-1]], [None],
                      [(0, 0, 0, 0, 1)], [(0, 0, 0, 1, -1)],
                      [(True, 0, 0, 1, 1)], [(0, 0, 0, "1", 1)],
                      [(0, math.inf, 0, 1, 1)], [(0, 0, 0, 1, math.nan)]):
            with self.subTest(zones=zones), self.assertRaises(ValueError):
                normalize_zones(zones)

    def test_bad_path_never_counts_as_clear(self):
        for path in (None, [], [[1, 2]], [[0, 0, 0], [0, 1, False]], [[0, math.nan, 0]],
                     [[0, 10**500, 0]], [[-1e308, 0, 0], [1e308, 0, 0]]):
            with self.subTest(path=path), self.assertRaises(ValueError):
                first_intersection(path, [UNIT])


class DetourProbeTests(unittest.TestCase):
    def test_two_opposite_probes_for_a_direct_crossing(self):
        start, goal, zone = [-4, 1, 0], [4, 1, 0], [0, 1, 0, 1, 1]
        probes = detour_probes(start, goal, zone, [-1, 1, 0])
        self.assertEqual([[0, 1, 1.5], [0, 1, -1.5]], probes)
        self.assertEqual(probes[::-1], detour_probes(goal, start, zone, [1, 1, 0]))
        for point in probes:
            self.assertIsNone(first_intersection([start, point, goal], [zone]))

    def test_translated_diagonal_uses_hit_height_and_zone_center(self):
        start, goal = [19997, 3, -10004], [20003, 5, -9996]
        zone = [20000, 4, -10000, 2, 1]
        probes = detour_probes(start, goal, zone, [19998.8, 3.6, -10001.6])
        self.assertEqual(2, len(probes))
        for point, sign in zip(probes, [1, -1]):
            self.assertAlmostEqual(20000 - sign * 2.4, point[0])
            self.assertEqual(3.6, point[1])
            self.assertAlmostEqual(-10000 + sign * 1.8, point[2])
            self.assertIsNone(first_intersection([start, point, goal], [zone]))

    def test_offset_and_near_edge_approaches_widen_when_needed(self):
        for z in (0, .25):
            start, goal = [-1.15, 0, z], [2, 0, z]
            hit = [-math.sqrt(1 - z*z), 0, z]
            probes = detour_probes(start, goal, UNIT, hit)
            self.assertEqual(2, len(probes))
            for point in probes:
                self.assertIsNone(first_intersection([start, point, goal], [UNIT]))
        # A nearly touching endpoint would push a tangent construction
        # arbitrarily far away. Keep the planner's queries local.
        probes = detour_probes([-1.000001, 0, 0], [2, 0, 0], UNIT, [-1, 0, 0])
        self.assertEqual(2, len(probes))
        self.assertTrue(all(1 < abs(point[2]) <= 4 for point in probes))

    def test_no_useful_planar_direction_or_unusable_endpoint(self):
        for a, b in (([0, -2, 0], [0, 2, 0]), ([2, 0, 0], [2, 0, 0]),
                     ([0, 0, 0], [2, 0, 0]), ([-3, 0, 0], [1, 0, 0]),
                     ([math.inf, 0, 0], [3, 0, 0]), ([-1e308, 0, 0], [1e308, 0, 0])):
            with self.subTest(a=a, b=b):
                self.assertEqual([], detour_probes(a, b, UNIT, [0, 0, 0]))
        self.assertEqual([], detour_probes([-2, 0, 0], [2, 0, 0], UNIT, [0, math.nan, 0]))


if __name__ == "__main__":
    unittest.main()
