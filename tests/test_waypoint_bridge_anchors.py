"""Synthetic padded bridge strips. No client or movement."""
import math
from types import SimpleNamespace
import unittest

from scripts import waypoint_bridge_course as course
from scripts.waypoint_bridge_anchors import anchor_radii, approach_radii


STRIP = [(0., 1.), (0., -1.), (10., 1.), (10., -1.)]


def point(key, position, *, kind="watch-empty-7318", margin=0.):
    return kind, key, [position, position], margin


class AnchorTests(unittest.TestCase):
    def test_approach_charges_all_points_even_above_the_player_and_checks_later_guides(self):
        rows = [point(i, [5., 14., 10.+i]) for i in range(311)]
        legs = [(None, None, SimpleNamespace(model=dict(envelopeXZ=[(x, z+d) for x, z in STRIP])))
                for d in (0., 3., 1.)]
        result = approach_radii(rows, legs)
        self.assertEqual((result["leg"], result["legs"], result["closestId"]), (2, 3, 0))
        self.assertEqual(result["motionPlacements"], 0)
        self.assertAlmostEqual(result["radiusExclusive"],
                               6.-.50-course.RADIAL-course.OBSTACLE_SHELL-course.GUARD-course.MARGIN)
        with self.assertRaisesRegex(ValueError, "inventory"):
            approach_radii(rows[:-1], legs)
        with self.assertRaisesRegex(ValueError, "envelope"):
            anchor_radii(rows, STRIP, low=0.)

    def test_rotated_strip_uses_distance_to_corner_and_preserves_all_allowances(self):
        def rotate(x, z):
            return 100+.6*x-.8*z, 200+.8*x+.6*z

        corners = [rotate(*p) for p in STRIP]
        # A 3 by 4 offset beyond the padded end and side is five units away.
        x, z = rotate(13., 5.)
        rows = [point("corner", [x, 1., z]), ("mesh", 0, [[0., 0., 0.], [1., 1., 1.]], 0.)]
        result = anchor_radii(rows, corners, 0., 2.)
        self.assertEqual(result["closestId"], "corner")
        self.assertEqual(result["pointPlacements"], 1)
        self.assertAlmostEqual(result["gap"], 5.-.50-course.RADIAL-course.OBSTACLE_SHELL-course.GUARD)
        self.assertEqual(result["marginRequired"], .30)
        self.assertAlmostEqual(result["radiusExclusive"], result["gap"]-.30)
        self.assertIs(result["anchorExtentsVerified"], False)

    def test_vertical_separation_and_explicit_larger_shell(self):
        rows = [point("above", [5., 14., 0.]), point("below", [5., -11., 0.]),
                point("side", [5., 1., 5.], margin=.25)]
        result = anchor_radii(rows, STRIP, 0., 2.)
        self.assertEqual(result["closestId"], "side")
        self.assertAlmostEqual(result["gap"], 4.-.50-course.RADIAL-.25-course.GUARD)
        self.assertAlmostEqual(anchor_radii(rows[:2], STRIP, 0., 2.)["gap"],
                               11.-course.OBSTACLE_SHELL-course.GUARD)
        self.assertLess(anchor_radii([point(0, [5., 1., 0.])], STRIP, 0., 2.)["radiusExclusive"], 0.)

    def test_only_the_complete_motion_set_separates_the_exact_watch_placements(self):
        names = [f"motion{n}" for n in course.TRACKS]
        rows = [point(f"world_7168_2816.cdr|{n}", [4., 1., 3.], kind="watch-no-7318")
                for n in course.TRACKS]
        rows.append(point("world_7168_3072.cdr|367", [5., 1., 5.], kind="east-no-7318"))
        for tested in ([], names[-2:], names[:-1]+names[:1]):
            result = anchor_radii(rows, STRIP, 0., 2., tested=tested)
            self.assertEqual(result["remainingPlacements"], 8)
            self.assertEqual(result["motionPlacements"], 0)
        result = anchor_radii(rows, STRIP, 0., 2., tested=names)
        self.assertEqual(result["pointPlacements"], 8)
        self.assertEqual(result["motionPlacements"], 7)
        self.assertEqual(result["remainingPlacements"], 1)
        self.assertEqual(result["closestKind"], "east-no-7318")
        self.assertEqual(result["closestId"], "world_7168_3072.cdr|367")
        with self.assertRaisesRegex(ValueError, "inventory"):
            anchor_radii(rows[1:], STRIP, 0., 2., tested=names)

    def test_invalid_envelope_or_point_cannot_hide_a_closer_placement(self):
        rows = [point("good", [10., 1., 4.])]
        for corners, low, high in ((STRIP[:2], 0., 2.), (STRIP[:2]*2, 0., 2.),
                                   (STRIP, 2., 0.), (STRIP, 0., math.inf)):
            with self.assertRaises(ValueError):
                anchor_radii(rows, corners, low, high)
        with self.assertRaises(ValueError):
            anchor_radii(rows+[point("bad", [math.nan, 1., 2.])], STRIP, 0., 2.)
