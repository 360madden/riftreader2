"""Synthetic grade and discontinuity checks, plus the optional Watch archive."""
from fractions import Fraction
import math
from pathlib import Path
import unittest

from scripts import waypoint_bridge_fence as pins
from scripts.verify_navigation_sweep import read_mesh
from scripts.waypoint_bridge_floor import strip_grade, strip_projection
from scripts.waypoint_surface_profile import floor_sampler


def sheet(left=-3., right=3., height=lambda x, z: 0., width=2.):
    a, b, c, d = [(x, height(x, z), z) for x in (left, right) for z in (-width, width)]
    return [(a, b, c), (c, b, d)]


def check(faces, deck=()):
    return strip_grade(faces, deck, (-1., 0.), (1., 0.), width=1., padding=.5)


class StripGradeTests(unittest.TestCase):
    def test_upper_envelope_can_swap_layers_inside_faces(self):
        terrain = sheet(height=lambda x, z: -.12*x)
        deck = sheet(height=lambda x, z: .15*x+.2*z)
        r = check(terrain+deck, [3, 2])
        self.assertEqual(r["terrainFaces"], [0, 1])
        self.assertEqual(r["deckFaces"], [2, 3])
        self.assertEqual(r["hidden"], [])
        self.assertIsNone(r["minimumBoundaryBurial"])
        self.assertAlmostEqual(r["maximumSlope"], .25+1e-7, places=12)
        self.assertAlmostEqual(r["maximumDegrees"], math.degrees(math.atan(r["maximumSlope"])))

    def test_opposite_layers_can_hide_steep_floor_but_not_ties(self):
        steep = sheet(height=lambda x, z: x-1.51)
        for layers in (steep+sheet(), sheet()+steep):
            r = check(layers, range(2))
            self.assertEqual(r["hidden"], [0, 1] if layers[0] == steep[0] else [2, 3])
            self.assertEqual(r["maximumSlope"], 1e-7)
        for edge in (1.50, 1.49):
            with self.assertRaisesRegex(ValueError, "grade"):
                check(sheet()+sheet(height=lambda x, z: x-edge), [2, 3])

    def test_partial_ramp_emerges_from_buried_edge(self):
        r = check(sheet()+sheet(-.5, 3., lambda x, z: x/8), [2, 3])
        self.assertAlmostEqual(r["minimumBoundaryBurial"], .0625)
        self.assertGreater(r["maximumSlope"], .125)
        self.assertFalse(r["hidden"])

    def test_unmatched_edge_must_be_buried_along_its_entire_length(self):
        # Both ends are below the terrain but the middle crosses a narrow trough.
        terrain = sheet(-3., 0., lambda x, z: -x/8)+sheet(0., 3., lambda x, z: x/8)
        island = [((-1., .01, 0.), (1., .01, 0.), (1., .01, .5))]
        with self.assertRaisesRegex(ValueError, "boundary"):
            check(terrain+island, [4])

    def test_steps_and_coincident_ledge_boundaries_fail(self):
        for jump in (1e-10, -1e-10):
            left = sheet(-3., 0.)
            right = sheet(0., 3., lambda x, z: jump)
            for deck in ([], [2, 3]):
                with self.assertRaisesRegex(ValueError, "boundary"):
                    check(left+right, deck)
        with self.assertRaisesRegex(ValueError, "boundary"):
            check(sheet()+sheet(0., 3.), [2, 3])

    def test_gap_overlap_and_inadequate_endpoint_or_side_padding(self):
        with self.assertRaisesRegex(ValueError, "gap"):
            check(sheet(-3., 0.)+sheet(1e-11, 3.))
        for faces in (sheet(right=1.499), sheet(width=.999)):
            with self.assertRaisesRegex(ValueError, "gap"):
                check(faces)
        for faces in (sheet()+sheet(), sheet(-3., 1e-11)+sheet(0., 3.)):
            with self.assertRaisesRegex(ValueError, "overlap"):
                check(faces)

    def test_tangent_spike_and_vertical_face_fail(self):
        for face in (((0., 3., 1.), (0., 3., 2.), (1., 3., 2.)),
                     ((0., 0., 0.), (1., 0., 0.), (1., 3., 0.))):
            with self.assertRaisesRegex(ValueError, "tangent"):
                check(sheet()+[face], [2])

    def test_reverse_diagonal_matches_and_distant_faces_do_not_contribute(self):
        faces = sheet(-8., 8., lambda x, z: x/8-z/4, width=8.)+sheet(12., 13.)
        a, b = (-1., -1.), (1., 2.)
        r = strip_grade(faces, set(), a, b)
        self.assertEqual(r, strip_grade(faces, [], b, a))
        self.assertEqual(r["terrainFaces"], [0, 1])
        self.assertGreater(r["maximumSlope"], math.hypot(.125, .25))

    def test_invalid_sources_and_parameters(self):
        for invalid in ([], [[(math.inf, 0, 0)]*3], [(0, 1, 2)]):
            with self.assertRaises(ValueError):
                check(invalid)
        for deck in ([True], [-1], [2], [1, 1], None):
            with self.assertRaises(ValueError):
                check(sheet(), deck)
        for end, w, p in (((0, 0), 1., 1.), ((1, 0), 0., 1.), ((1, 0), 1., -1.),
                          ((1, 0), math.nan, 1.), ((1, math.inf), 1., 1.)):
            with self.assertRaises(ValueError):
                strip_grade(sheet(), [], (0, 0), end, width=w, padding=p)


class StripProjectionTests(unittest.TestCase):
    def project(self, faces, deck=(), radius=.125):
        grade, disk = strip_projection(faces, deck, (-1., 0.), (1., 0.),
                                       radial=radius, width=1., padding=.5)
        self.assertEqual(grade, check(faces, deck))
        return disk

    def test_swapping_sheets_include_ties_but_exclude_locally_buried_planes(self):
        ramp = sheet(height=lambda x, z: x/8)
        disk = self.project(sheet()+ramp, [2, 3])
        self.assertEqual(disk(-.5, 0), (0., 0., 0., 0.))
        y, low, high, slope = disk(.5, 0)
        self.assertEqual((y, slope), (.0625, .125))
        self.assertGreater(low, 0)
        self.assertLessEqual((1+2*Fraction(low))**2, Fraction(65, 64))
        self.assertGreaterEqual((1+2*Fraction(high))**2, Fraction(65, 64))
        self.assertEqual(disk(0, 0), (0., 0., high, .125))
        self.assertEqual(disk(-.125, 0), (0., 0., high, .125))
        self.assertEqual(disk(.125, 0), (.015625, 0., high, .125))

    def test_disk_tangent_to_adjacent_face_retains_its_lift(self):
        disk = self.project(sheet(right=0.)+sheet(left=0., height=lambda x, z: x/4))
        self.assertEqual(disk(-.126, 0), (0., 0., 0., 0.))
        y, low, high, slope = disk(-.125, 0)
        self.assertEqual((y, low, slope), (0., 0., .25))
        self.assertGreater(high, .015)
        self.assertEqual(disk(.125, 0), (.03125, 0., high, .25))

    def test_affine_dominance_is_strict_over_the_closed_disk(self):
        ramp = sheet(height=lambda x, z: x/8)
        disk = self.project(sheet()+ramp, [2, 3])
        # A single terrain triangle covers all three queries at z=-.5.
        self.assertEqual(disk(math.nextafter(-.125, -1.), -.5), (0., 0., 0., 0.))
        for x in (-.125, math.nextafter(-.125, 0.)):
            self.assertEqual(disk(x, -.5)[3], .125)
        # The difference in gradients controls a sloped cover, not the
        # candidate ramp gradient alone. The ramp wins at x=.005.
        disk = self.project(sheet(height=lambda x, z: -x/16)+ramp, [2, 3])
        self.assertEqual(disk(-.12, -.5)[3], .125)

    def test_cover_ending_inside_the_disk_cannot_hide_a_ramp(self):
        terrain = sheet(right=0.)+sheet(left=0., height=lambda x, z: -x/8)
        ramp = sheet(height=lambda x, z: x/4-1/32)
        # The flat center plane would hide the ramp if extrapolated. After
        # the terrain turns downhill the ramp actually wins at x=.1.
        disk = self.project(terrain+ramp, [4, 5])
        self.assertEqual(disk(-1/64, -.5)[3], .25)

    def test_bounding_box_never_extrapolates_a_plane_for_center_height(self):
        first, _ = sheet(width=3.)
        _, second = sheet(width=3., height=lambda x, z: -(x+z)/8)
        disk = self.project([first, second])
        # The second plane would give +.015625, outside its triangle.
        self.assertEqual(disk(-.125, 0)[0], 0.)
        self.assertEqual(disk(.125, 0)[0], -.015625)

    def test_full_disk_must_fit_in_both_strip_dimensions(self):
        disk = self.project(sheet()+sheet(height=lambda x, z: x-2.), [2, 3])
        for sign in (-1., 1.):
            self.assertEqual(disk(sign*1.375, sign*.875), (0., 0., 0., 0.))
            for x, z in ((math.nextafter(1.375, 2.), 0), (0, math.nextafter(.875, 1.))):
                with self.assertRaisesRegex(ValueError, "outside"):
                    disk(sign*x, sign*z)
        disk(1, 0)
        for x in (True, math.nan, math.inf):
            with self.assertRaises(ValueError):
                disk(x, 0)
        for r in (True, -.01, math.inf, math.nan):
            with self.assertRaisesRegex(ValueError, "radius"):
                self.project(sheet(), radius=r)
        with self.assertRaisesRegex(ValueError, "gap"):
            self.project(sheet(right=-.001)+sheet(left=0.))


ROOT = Path(__file__).resolve().parents[1]/"artifacts/patch-recovery/patch-20261219-01"
MODEL = ROOT/"livecheck-connect-02/west-plaza-model.json"
MESH = ROOT/"livecheck-archive-02/p0384-body02.obj"


@unittest.skipUnless(MODEL.is_file() and MESH.is_file(), "optional Watch geometry unavailable")
class WatchGradeTests(unittest.TestCase):
    def geometry(self):
        floors = pins._load(MODEL, pins.MODEL)["supports"]
        body, _ = read_mesh(MESH, pins.MESH)
        mesh = {tuple(sorted(face)) for face in body}
        deck = {i for i, f in enumerate(floors) if tuple(sorted(map(tuple, f))) in mesh}
        self.assertEqual((len(floors), len(deck)), (930, 76))
        return floors, deck

    def test_detour_stage_34_paired_response_disks_are_wholly_flat(self):
        from scripts import waypoint_bridge_course as course
        floors, deck = self.geometry()
        a, b = (7221.450000000005, 3050.), (7231.45, 3053.72)
        grade, disk = strip_projection(floors, deck, a, b, radial=course.RADIAL,
                                       width=course.WIDTH+course.REACH, padding=course.PAD+course.REACH)
        sample = floor_sampler(floors, offset=course.OFFSET, slope_adjusted=True)
        start = course.Position(7223.950000000004, 871.7761865234374, 3050.93)
        end = course.Position(7226.450000000003, 872.0648394990639, 3051.8599999999997)
        lane = course._Lane(start, end, sample, grade["maximumSlope"], faces=floors, disk=disk)
        # Simulated west-8--0.45 and west-26--0.45, zero tangent gap.
        for x, y, z in ((7224.573826136645, 871.7621749548731, 3051.188427612904),
                        (7224.592182815574, 871.7625645588935, 3051.0980836731605)):
            self.assertEqual(disk(x, z), (871.7161865234375, 0., 0., 0.))
            self.assertGreater(abs(y-sample(x, z))+lane.variation, course.REFERENCE)
            checked = lane.check(course.Position(x, y, z))
            self.assertAlmostEqual(checked["heightBound"], abs(y-sample(x, z))+course.GUARD)
            with self.assertRaisesRegex(ValueError, "height outside"):
                lane.check(course.Position(x, sample(x, z)-course.REFERENCE, z))

    def test_two_padded_strips_from_tip_to_far_flat(self):
        floors, deck = self.geometry()
        a, b, c = (7221.450000000005, 3050.), (7225.45, 3052.56), (7346.45, 3050.89)
        for start, end, counts, slope in ((a, b, [23, 4, 7], .14567661162519824),
                                          (b, c, [70, 76, 49], .14567684507758624)):
            r, disk = strip_projection(floors, deck, start, end, radial=.010)
            self.assertEqual([len(r[k]) for k in ("terrainFaces", "deckFaces", "hidden")], counts)
            self.assertAlmostEqual(r["maximumSlope"], slope, places=12)
            self.assertGreater(r["minimumBoundaryBurial"], .014109)
            self.assertEqual(disk(*(a if start == a else c)), (871.7161865234375, 0., 0., 0.))
            y, low, high, local = disk(*b)
            self.assertAlmostEqual(y, 871.8740474296759)
            self.assertGreater(low, .00527)
            self.assertLess(high, .00528)
            self.assertLess(local, slope)
            raw = floor_sampler(floors, offset=0.)
            lifted = floor_sampler(floors, offset=0., slope_adjusted=True)
            for i in range(21):
                x, z = (u+(v-u)*i/20 for u, v in zip(start, end))
                y, low, high, local = disk(x, z)
                self.assertEqual(y, raw(x, z))
                for j in range(8):
                    t = math.pi*j/4
                    h = lifted(x+.00999*math.cos(t), z+.00999*math.sin(t))
                    self.assertLessEqual(y+low-local*.010-1e-7, h)
                    self.assertLessEqual(h, y+high+local*.010+1e-7)
