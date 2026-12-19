"""Offline receipt and single-level terrain checks using synthetic evidence."""
import hashlib
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts import physical_manual_motion_probe as probe
from scripts.physical_position_terrain import compare, compare_sample
from tests.test_physical_route_preview import native


class StationaryTerrainTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.report = self.root / "manual-motion.json"
        self.floor = self.root / "floor.obj"
        self.enterContext(patch.object(probe.physical_rift, "select_physical",
                                      side_effect=AssertionError("unexpected live selection")))
        self.bundle()
        self.mesh("v -2 0 -2\nv 2 0 -2\nv 0 0 2\nf 1 2 3\n")

    def mesh(self, text):
        self.floor.write_bytes(text.encode())
        self.pin = hashlib.sha256(self.floor.read_bytes()).hexdigest()

    def bundle(self, y=.06, dx=0, dy=0):
        original = native()
        target = dict(original["identity"], hostName="SIM", hwnd=1)
        target["processStartUtcTicks"] = str(target["processStartUtcTicks"])
        sources = []
        for i, name in enumerate(probe.SOURCE_NAMES):
            row = dict(original["observations"][i], index=1, x=i*dx, y=y+i*dy, z=0)
            source = dict(original, requestedSamples=1, completedSamples=1, observations=[row])
            path = self.root / name
            path.write_text(json.dumps(source))
            capture, digest, _ = probe._read_capture(path, target)
            sources.append((capture, digest, name))
        self.report.write_text(json.dumps(probe._summarize(target, 1, *sources)))

    def test_flat_surface_and_bad_fit_are_both_diagnostic(self):
        for y, expected in ((.06, True), (.04, True), (.081, False)):
            self.bundle(y)
            result = compare(self.report, self.floor, self.pin)
            self.assertEqual(result["verification"], "source-replayed")
            self.assertEqual(result["diskWithinReference"], expected)
            self.assertEqual(result["floorY"], 0)
            self.assertAlmostEqual(result["residualY"], y-.06)
            self.assertTrue(result["STOP"])
            self.assertFalse(result["executionEligible"])
            self.assertFalse(result["inputSent"])

    def test_slope_lift_and_disk_sensitivity_for_both_windings(self):
        for face in ("1 2 3", "3 2 1"):
            self.mesh("v -2 -1 -2\nv 2 1 -2\nv 0 0 2\nf "+face+"\n")
            self.bundle(.06 + .5*(math.sqrt(1.25)-1) + .018)
            r = compare(self.report, self.floor, self.pin)
            self.assertAlmostEqual(r["residualY"], .018)
            self.assertAlmostEqual(r["maxFloorVariationY"], .005)
            self.assertTrue(r["withinReference"])
            self.assertFalse(r["diskWithinReference"])

    def test_edge_or_other_support_prevents_disk_claim(self):
        for extra in ("v 0 0 0\nv 1 0 0\nv 0 0 1\nf 4 5 6\n",
                      "v -1 -1 -1\nv 1 -1 -1\nv 0 -1 1\nf 4 5 6\n"):
            self.mesh("v -2 0 -2\nv 2 0 -2\nv 0 0 2\nf 1 2 3\n"+extra)
            r = compare(self.report, self.floor, self.pin)
            self.assertFalse(r["singleFaceDisk"])
            self.assertIsNone(r["diskWithinReference"])

    def test_wrong_mesh_changed_source_and_missing_support_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "SHA256"):
            compare(self.report, self.floor, "0"*64)
        self.mesh("v 2 0 0\nv 2 0 1\nv 3 0 1\nf 1 2 3\n")
        with self.assertRaisesRegex(ValueError, "unsupported"):
            compare(self.report, self.floor, self.pin)
        with (self.root / "before.json").open("ab") as source:
            source.write(b" ")
        with self.assertRaisesRegex(ValueError, "hash"):
            compare(self.report, self.floor, self.pin)

    def test_vertical_or_horizontal_motion_refuses_stationary_claim(self):
        for change in (dict(dx=.01), dict(dy=.02)):
            self.bundle(**change)
            with self.assertRaisesRegex(ValueError, "identical"):
                compare(self.report, self.floor, self.pin)


class VertexDiskTests(unittest.TestCase):
    @staticmethod
    def fan(points=8, rise=0.):
        center = (0., 0., 0.)
        rim = [(2., rise, 0.), (2., 0., 2.), (0., 0., 2.), (-2., 0., 2.),
               (-2., 0., 0.), (-2., 0., -2.), (0., 0., -2.), (2., 0., -2.)]
        if points == 4:
            rim = rim[::2]
        return [[center, a, b] for a, b in zip(rim, rim[1:]+rim[:1])]

    @staticmethod
    def check(mesh, x=0., y=.06, z=0.):
        return compare_sample(dict(x=x, y=y, z=z), mesh, allow_shared=True)

    def test_regular_vertex_preserves_all_bounds_and_stationary_denial(self):
        for count in (4, 8):
            mesh = self.fan(count)
            for face in mesh[::2]:
                face.reverse()
            result = self.check(mesh)
            self.assertTrue(result["sharedVertex"])
            self.assertTrue(result["diskWithinReference"])
            self.assertFalse(result["singleFaceDisk"])
            self.assertEqual(result["sharedEdgeFaces"], list(range(count)))
            self.assertEqual(len(result["sharedEdgeBoundsY"]), count)
            ordinary = compare_sample(dict(x=0., y=.06, z=0.), mesh)
            self.assertIsNone(ordinary["diskWithinReference"])

    def test_disk_meeting_three_faces_without_containing_the_vertex(self):
        mesh = self.fan()
        result = self.check(mesh, x=.009, z=.011)
        self.assertEqual(len(result["sharedEdgeFaces"]), 3)
        self.assertTrue(result["diskWithinReference"])
        for i in result["sharedEdgeFaces"]:
            partial = mesh[:i]+mesh[i+1:]
            if i == result["face"]:
                with self.assertRaisesRegex(ValueError, "unsupported floor"):
                    self.check(partial, x=.009, z=.011)
            else:
                self.assertIsNone(self.check(partial, x=.009, z=.011)["diskWithinReference"])

    def test_shallow_center_cannot_hide_a_steep_adjacent_face(self):
        result = self.check(self.fan(rise=1.), x=-.003, z=.002)
        self.assertTrue(result["withinReference"])
        self.assertGreater(result["worstAbsoluteResidualY"], .05)
        self.assertFalse(result["diskWithinReference"])

    def test_hole_slit_t_junction_duplicate_wedge_and_stacked_support(self):
        mesh = self.fan(4)
        shifted = [face[:] for face in mesh]
        shifted[0][1] = (2., .000001, 0.)
        shorter = [face[:] for face in mesh]
        shorter[0][1] = (1., 0., 0.)
        stacked = [[(x, y-.2, z) for x, y, z in face] for face in mesh]
        for invalid in (mesh[:-1], shifted, shorter, mesh+[mesh[0][::-1]], mesh+stacked):
            self.assertIsNone(self.check(invalid)["diskWithinReference"])

    def test_two_closed_rings_sharing_one_vertex_overlap_in_projection(self):
        mesh = self.fan(4)
        # Each ring alone has exactly paired edges. Edge incidence alone
        # must not admit overlapping sheets sharing their center.
        scaled = [[(x/2, y, z/2) for x, y, z in face] for face in mesh]
        self.assertIsNone(self.check(mesh+scaled)["diskWithinReference"])
