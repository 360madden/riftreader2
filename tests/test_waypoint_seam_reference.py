"""Offline seam evidence, footprint separation and stopped terrain reviews."""
import hashlib
import math
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts import waypoint_seam_reference as seam
from scripts.waypoint_terrain_feedback import Position, TerrainFeedback

ROOT = Path(__file__).resolve().parents[1]/"artifacts/patch-recovery/patch-20261219-01"
START = [7165.3968332653385, 871.7861974815405, 3074.359316584133]
CORNERS = [(x, z) for x in (7166., 7170.) for z in (3073., 3075.)]


class SeamTests(unittest.TestCase):
    def test_mixed_roots_nonstandard_envelopes_and_wrong_floor(self):
        options = dict(lateral=1., padding=1.75, seam_root=ROOT)
        for overrides in (dict(west_root=ROOT), dict(seam_root=object()), dict(lateral=.6),
                          dict(lateral=True), dict(padding=1.1)):
            with self.assertRaises(ValueError):
                seam.corridor.review(ROOT/"seam-01/terrain.obj", [], START, 90., 2.,
                                     **{**options, **overrides})
        with self.assertRaisesRegex(ValueError, "terrain path"):
            seam.corridor.review(ROOT/"other.obj", [], START, 90., 2., **options)

    def test_padded_interval_and_length(self):
        seam._envelope(CORNERS)
        for point in [(7160.56, 3074.), (7175.44, 3074.), (7168., 3046.56),
                      (7168., 3081.44), (math.nan, 3074.)]:
            with self.assertRaises(ValueError):
                seam._envelope(CORNERS[:3]+[point])
        for value in (False, .30, 2.96, math.nan):
            with self.assertRaises(ValueError):
                seam.review(ROOT, START, 90., value)

    def test_oblique_footprint_projection_and_tangency(self):
        corners = [(7168., 3074.), (7169., 3073.), (7171., 3077.), (7172., 3076.)]
        extent = seam._envelope(corners)
        box = [[7168., 870., 3076.], [7168.5, 872., 3077.]]
        gap = seam._gap(box, .05, extent, corners)
        self.assertAlmostEqual(gap, 1.5/math.sqrt(2)-.56-seam.corridor.GUARD)
        # A different Y cannot clear a horizontal obstruction.
        self.assertLess(seam._gap([[7169., 0., 3074.]]*2, .05, extent, corners), 0)
        gap = seam._gap([[7170.86, 1., 3074.]]*2, .05, seam._envelope(CORNERS), CORNERS)
        self.assertLess(gap, .30)

    def test_missing_category_and_missing_index(self):
        with self.assertRaisesRegex(ValueError, "incomplete-bounds"):
            seam._direct([], CORNERS, seam._envelope(CORNERS))
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        with self.assertRaises(ValueError):
            seam._rows(root)
        (root/"seam-01").mkdir()
        (root/"seam-01/index.json").write_bytes(b"{}")
        with self.assertRaisesRegex(ValueError, "sha-mismatch"):
            seam._rows(root)

    def test_changed_asset(self):
        path = Path(self.enterContext(tempfile.TemporaryDirectory()))/"body"
        path.write_bytes(b"sample")
        expected = hashlib.sha256(b"sample").hexdigest().upper()
        seam._verify(path, expected)
        path.write_bytes(b"tamper")
        with self.assertRaisesRegex(ValueError, "source-hash"):
            seam._verify(path, expected)


@unittest.skipUnless((ROOT/"seam-01/index.json").is_file(), "LEGION archive unavailable")
class ArchiveTests(unittest.TestCase):
    def test_feedback_crosses_grid_and_checks_height(self):
        refs = [(ROOT/"livecheck-archive-02"/name, pin) for name, pin in seam.west.REFS]
        origin = Position(7167.748416632669, 871.7831762110117, 3074.1046582920662)
        guard = TerrainFeedback(ROOT/"seam-01/terrain.obj", refs, origin, 96.18, 2.36,
                                lateral=1., padding=1.75, seam_root=ROOT)
        self.assertNotIn("directWestSha256", guard.model)
        self.assertEqual(guard.model["directSeamSha256"], seam.INDEX)
        distance = (7168-origin.x)/math.sin(math.radians(96.18))
        seam_point = guard.goal(distance)
        self.assertLess(guard.check(seam_point)["heightBound"], .020327)
        with self.assertRaisesRegex(ValueError, "height unresolved"):
            guard.check(Position(seam_point.x, seam_point.y+.1, seam_point.z))

    def test_direct_categories_and_exact_reference_pair(self):
        refs = [(ROOT/"livecheck-archive-02"/name, pin) for name, pin in seam.west.REFS]
        source = seam.SeamReference(ROOT)
        for bad in (refs[:1], refs[::-1]):
            with self.assertRaisesRegex(ValueError, "reference-set"):
                source.obstacles(bad, CORNERS)
        before = seam.corridor._obstacles(refs, CORNERS)[3]
        host, mesh, _, bounds = source.obstacles(refs, CORNERS)
        self.assertEqual((host, mesh), ("LEGION", seam.FLOOR))
        self.assertEqual(set(bounds), set(before) | set(seam.DIRECT))
        for k, v in before.items():
            if k in seam.DIRECT:
                self.assertEqual(bounds[k]["transferredGap"], v["gap"])
            else:
                self.assertEqual(bounds[k], v)
        with patch.object(seam, "ARCHIVE", ROOT/"missing"):
            with self.assertRaisesRegex(ValueError, "source-unavailable"):
                source.obstacles(refs, CORNERS)

    def test_cross_both_seams_then_hold(self):
        start = START
        for x, z, steps in [(7170.1, 3073.85, 2), (7171.7, 3071.5, 1), (7171.7, 3050., 8)]:
            dx, dz = x-start[0], z-start[2]
            for _ in range(steps):
                r = seam.review(ROOT, start, math.degrees(math.atan2(dx, dz)), math.hypot(dx, dz)/steps)
                self.assertTrue(r["modelPassed"])
                self.assertTrue(r["STOP"])
                self.assertFalse(any(r[k] for k in ("inputSent", "executionEligible",
                                                   "worldCollisionVerified", "navigationQualified")))
                self.assertGreater(r["minimumObstacleXZ"], .66)
                self.assertGreater(r["modeledFloorLowerBound"], 0)
                self.assertLess(r["maxDiskHeightChange"], .011)
                self.assertEqual(r["directSeamSha256"], seam.INDEX)
                self.assertTrue(all(t["diskWithinReference"] for t in r["endpoints"]))
                start = r["goalXYZ"]
        self.assertAlmostEqual(start[2], 3050.)

    def test_fence_and_bad_height_stay_blocked(self):
        mesh, _ = seam.corridor.read_mesh(ROOT/"seam-01/terrain.obj", seam.FLOOR)
        from scripts.waypoint_surface_profile import floor_sampler
        height = floor_sampler(mesh, offset=.06, slope_adjusted=True)
        r = seam.review(ROOT, [7170.1, height(7170.1, 3074.7), 3074.7], 180., 2.5)
        self.assertFalse(r["modelPassed"])
        self.assertEqual(r["obstacleXZ"]["east-mesh"]["id"][0], 104)
        self.assertLess(r["minimumObstacleXZ"], .1)
        r = seam.review(ROOT, [START[0], START[1]+.1, START[2]], 96., 2.3)
        self.assertFalse(r["modelPassed"])
