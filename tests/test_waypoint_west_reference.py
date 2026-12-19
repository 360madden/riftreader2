"""Offline geometry, source integrity and stopped review controls."""
import hashlib
import math
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts import waypoint_west_reference as west


ROOT = Path(__file__).resolve().parents[1]/"artifacts/patch-recovery/patch-20261219-01"
ORIGIN = [7133.436873200457, 871.040686905902, 3081.8817711905667]
CORNERS = [(x, z) for x in (7133., 7134.) for z in (3080., 3081.)]


class BoundsTests(unittest.TestCase):
    def setUp(self):
        self.placement = dict(sourceRotationXYZW=[0., 0., 0., 1.], sourceScale=1.2,
                              ordinal=1, sourcePositionXYZ=[7133., 870., 3080.])
        self.body = dict(bodyIndex=0, bodyOffset=192, placementKey="example|1", basename="rock.hkx",
                         serializedMargin=.05000000074505806,
                         sourceTransform=[1.2, 0, 0, 7133., 0, 1.2, 0, 870., 0, 0, 1.2, 3080., 0, 0, 0, 1])

    def test_scaled_shell_and_horizontal_gap(self):
        margin = west._margin(self.body, self.placement)
        self.assertEqual(margin, .060001)
        box = [[7137., 100., 3085.], [7140., 102., 3088.]]
        row = ("west-mesh", "rock", box, margin)
        gap = west._bounds([row], CORNERS)["west-mesh"]["gap"]
        self.assertAlmostEqual(gap, 5-.5-.01-.060001-1e-7)
        box[0] = [7134., 100., 3081.]
        self.assertLess(west._bounds([row], CORNERS)["west-mesh"]["gap"], 0)

    def test_changed_orientation_translation_scale_or_margin(self):
        for change in (dict(sourcePositionXYZ=[7133., 870., 3081.]), dict(sourceScale=1.),
                       dict(sourceRotationXYZW=[0., 1., 0., 0.])):
            with self.assertRaisesRegex(ValueError, "placement-transform"):
                west._margin(self.body, dict(self.placement, **change))
        with self.assertRaisesRegex(ValueError, "mesh-margin"):
            west._margin(dict(self.body, serializedMargin=0), self.placement)

    def test_outside_padded_tile_and_nan_rejected(self):
        for p in ((7167.5, 3081.), (7133., 3072.56), (math.nan, 3081.)):
            with self.assertRaises(ValueError):
                west._bounds([], CORNERS[:3]+[p])

    def test_pinned_surface_file_extents_and_hash(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        name = "example/p0001-body00.obj"
        (root/name).parent.mkdir()
        data = b"v 7133 870 3080\nv 7134 870 3080\nv 7134 870 3081\nf 1 2 3\n"
        (root/name).write_bytes(data)
        self.body.update(mesh=dict(path=name, triangles=1, sha256=hashlib.sha256(data).hexdigest()),
                         boundsXYZ=[[7133., 870., 3080.], [7134., 870., 3081.]])
        self.assertEqual(west._mesh(root, "example", self.body, self.placement)[0], "west-mesh")
        self.body["boundsXYZ"][1][0] = 7133.99
        with self.assertRaisesRegex(ValueError, "mesh-extents"):
            west._mesh(root, "example", self.body, self.placement)
        (root/name).write_bytes(data+b"\n")
        with self.assertRaisesRegex(ValueError, "SHA256"):
            west._mesh(root, "example", self.body, self.placement)

    def test_request_bounds_reject_oversized_or_ambiguous_guides(self):
        for count in (0, True, 1, 17):
            with self.assertRaises(ValueError):
                west.review(ROOT, ORIGIN, 100, 22, count, direct_west=True)
        with self.assertRaises(ValueError):
            west.review(ROOT, ORIGIN, 100, 22, 9, direct_west=1)


@unittest.skipUnless((ROOT/"livecheck-archive-02/local-out.json").is_file(), "LEGION archive unavailable")
class RetainedArchiveTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.refs = [(ROOT/"livecheck-archive-02"/name, pin) for name, pin in west.REFS]
        cls.source = west.WestReference(ROOT)

    def test_only_named_categories_replaced_and_blockers_maintained(self):
        before = west.corridor._obstacles(self.refs, CORNERS)
        after = self.source.obstacles(self.refs, CORNERS)
        self.assertEqual(after[:3], before[:3])
        self.assertEqual(set(after[3]), west.corridor.CATEGORIES)
        self.assertEqual({k for k in before[3] if before[3][k] != after[3][k]}, set(west.DIRECT))
        self.assertEqual(self.source.sha256, west.PROJECTION)
        for x, z, kind in ((7140, 3088, "west-mesh"), (7161, 3075, "west-empty-7318")):
            corners = west.corridor._corners([x, 0, z], 0, [-1., 1.], 1.)
            self.assertLess(self.source.obstacles(self.refs, corners)[3][kind]["gap"], 0)

    def test_missing_categories_or_references_rejected(self):
        for refs in (self.refs[:1], self.refs[::-1]):
            with self.assertRaisesRegex(ValueError, "reference-set"):
                self.source.obstacles(refs, CORNERS)
        with patch.object(self.source, "_rows", self.source._rows[:-1]):
            with self.assertRaisesRegex(ValueError, "reference-set"):
                self.source.obstacles(self.refs, CORNERS)

    def test_default_still_blocks_and_direct_guides_preserve_stop(self):
        default = west.review(ROOT, ORIGIN, 100., 22./9, 1)
        self.assertFalse(default["modelPassed"])
        self.assertIsNone(default["directWestSha256"])
        report = west.review(ROOT, ORIGIN, 100., 22., 9, direct_west=True)
        self.assertTrue(report["modelPassed"])
        self.assertTrue(all(not r["originalModelPassed"] for r in report["guides"]))
        self.assertAlmostEqual(report["minimumObstacleXZ"], 3.27612218)
        self.assertAlmostEqual(report["floorLower"], .028682714)
        self.assertAlmostEqual(report["maxDiskHeightChange"], .010495261)
        self.assertLess(math.dist(report["guides"][-1]["goalXYZ"], [7155.102644, 871.763460, 3078.061511]), 1e-6)
        for k, v in west.LIMITS.items():
            self.assertIs(report[k], v)
