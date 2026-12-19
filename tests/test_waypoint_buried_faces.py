"""Offline, exact-decimal burial diagnostics, with no game or planner dependencies."""
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scripts.waypoint_buried_faces import verify, verify_separate


BASE = [(0, 0, 0), (2, 0, 0), (0, 0, 2)]
A, B, C = [(x, 1, z) for x, _, z in BASE]
MID = (1, 1, 1)
LEFT, RIGHT = [A, B, MID], [A, MID, C]


class BuriedFacesTests(unittest.TestCase):
    def fixture(self, *triangles):
        path = Path(self.enterContext(TemporaryDirectory())) / "mesh.obj"
        lines = ["# explicit triangles"]
        for i, tri in enumerate(triangles):
            lines.extend(f"v {x} {y} {z}" for x, y, z in tri)
            lines.append(f"f {3*i+1} {3*i+2} {3*i+3}")
        path.write_text("\n".join(lines), encoding="utf-8")
        return path, hashlib.sha256(path.read_bytes()).hexdigest()

    def check(self, reason, *triangles):
        result = verify(*self.fixture(*triangles), 1, [0])
        self.assertTrue(result["STOP"])
        self.assertFalse(result["navigationQualified"] or result["executionEligible"] or result["inputSent"])
        self.assertEqual(reason == "strictly-below", result["allStrictlyBelow"])
        self.assertEqual(reason, result["results"][0]["reason"])
        return result["results"][0]

    def test_exact_gap_along_high_edge_and_opposite_windings(self):
        edge = [(0, "0.99999999999999999999", 0), (2, "0.99999999999999999999", 0), BASE[2]]
        row = self.check("strictly-below", edge, LEFT, RIGHT[::-1])
        self.assertEqual("1/100000000000000000000", row["minimumVerticalGapExact"])
        self.assertEqual(0, row["bodyXYZ"][2])
        self.assertEqual(2, row["terrainContacts"])

    def test_vertical_body_face_crosses_terrain_seam(self):
        wall = [(0, 0, 1), (1, 0, 0), (0, "0.75", 1)]
        row = self.check("strictly-below", wall, LEFT, RIGHT)
        self.assertEqual("1/4", row["minimumVerticalGapExact"])
        self.assertEqual(2, row["terrainContacts"])

    def test_reject_hole_even_when_all_vertices_are_covered(self):
        ab, ac = (1, 1, 0), (0, 1, 1)
        self.check("terrain-gap", BASE, [A, ab, ac], [B, ab, MID], [C, MID, ac])
        self.check("terrain-gap", BASE, LEFT, [A, (1, 1, "1.000000000000000001"), C])

    def test_overlap_cannot_cancel_gap_and_adjoining_heights_must_match(self):
        self.check("overlapping-terrain", BASE, LEFT, LEFT)
        self.check("discontinuous-terrain", BASE, LEFT, [A, (1, 2, 1), C])
        self.check("degenerate-terrain-projection", BASE, [A, B, C], [A, B, BASE[0]])

    def test_interior_dip_or_edge_contact_blocks_burial(self):
        for h in (0, -1):
            p = (".5", h, ".5")
            row = self.check("contact-or-above", BASE, [A, B, p], [B, C, p], [C, A, p])
            self.assertEqual(h, row["minimumVerticalGap"])
        self.check("contact-or-above", BASE, [A, B, BASE[2]])

    def test_partition_and_byte_identity(self):
        path, digest = self.fixture(BASE, [A, B, C])
        for start, faces in [(0, [0]), (2, [0]), (1, [1]), (1, [-1]), (1, [0, 0]), (1, [])]:
            with self.assertRaises(ValueError):
                verify(path, digest, start, faces)
        with self.assertRaisesRegex(ValueError, "SHA256"):
            verify(path, "0"*64, 1, [0])


    def test_separate_mesh_pins_original_face_ids_and_seams(self):
        body = self.fixture([A, B, BASE[2]], BASE)
        far = [(x+10, y, z) for x, y, z in LEFT]
        terrain, _ = self.fixture(far, RIGHT, LEFT)
        data = b"g instance_0000_mesh_0000\n" + terrain.read_bytes().replace(
            b"f 1 2 3", b"f 1 2 3\ng instance_0001_mesh_0000")
        terrain.write_bytes(data)
        digest = hashlib.sha256(data).hexdigest()
        result = verify_separate(*body, terrain, digest, [1, 0], minimum_depth=.5)
        self.assertEqual(body[1].upper(), result["geometrySha256"])
        self.assertEqual(digest.upper(), result["terrainSha256"])
        self.assertEqual(3, result["terrainCount"])
        passed, blocked = result["results"]
        self.assertEqual([1, 0], [passed["face"], blocked["face"]])
        self.assertEqual("strictly-below", passed["reason"])
        self.assertEqual([1, 2], passed["terrainFaces"])
        self.assertIn(passed["terrainFace"], passed["terrainFaces"])
        self.assertEqual("contact-or-above", blocked["reason"])
        self.assertFalse(result["allStrictlyBelow"])
        self.assertTrue(result["STOP"] and result["reviewOnly"])
        for key in ("inputSent", "executionEligible", "navigationQualified", "worldCollisionVerified"):
            self.assertFalse(result[key])

    def test_separate_minimum_depth_is_strict_and_decimal(self):
        body = self.fixture(BASE)
        for y, reason in (("0.14999999999999999999", "insufficient-depth"),
                          ("0.15", "insufficient-depth"), ("0.15000000000000000001", "strictly-below")):
            with self.subTest(y=y):
                ground = self.fixture([(x, y, z) for x, _, z in BASE])
                result = verify_separate(*body, *ground, [0], minimum_depth=.15)
                self.assertEqual(reason, result["results"][0]["reason"])
                self.assertEqual(reason == "strictly-below", result["allStrictlyBelow"])

    def test_separate_incomplete_or_ambiguous_terrain_cannot_pass(self):
        body = self.fixture(BASE)
        for reason, triangles in [("terrain-gap", [LEFT]),
                                  ("overlapping-terrain", [LEFT, LEFT]),
                                  ("discontinuous-terrain", [LEFT, [A, (1, 2, 1), C]]),
                                  ("degenerate-terrain-projection", [LEFT, RIGHT, [A, B, BASE[0]]])]:
            with self.subTest(reason=reason):
                result = verify_separate(*body, *self.fixture(*triangles), [0], minimum_depth=0)
                self.assertFalse(result["allStrictlyBelow"])
                self.assertEqual(reason, result["results"][0]["reason"])

    def test_separate_rejects_invalid_hash_depth_faces_and_records(self):
        body = self.fixture(BASE)
        ground = self.fixture(LEFT, RIGHT)
        for args in [(body[0], "a"*64, *ground), (*body, ground[0], "a"*64), (*body, *body),
                     (*self.fixture([BASE[0]]*3), *ground)]:
            with self.assertRaises(ValueError):
                verify_separate(*args, [0], minimum_depth=0)
        for depth in (-1, True, float("inf"), float("nan"), None, ".01"):
            with self.assertRaises(ValueError):
                verify_separate(*body, *ground, [0], minimum_depth=depth)
        for faces in ([], [0, 0], [False], [-1], [1], [0.0], list(range(65))):
            with self.assertRaises(ValueError):
                verify_separate(*body, *ground, faces, minimum_depth=0)
        for record in (b"g one two", b"f 1 2 -1", b"v 1_2 3 4", b"v 1e100 0 1", b"v NaN 0 1"):
            path = ground[0]
            data = record + b"\nv 0 1 0\nv 2 1 0\nv 0 1 2\nf 1 2 3"
            path.write_bytes(data)
            with self.assertRaises(ValueError):
                verify_separate(*body, path, hashlib.sha256(data).hexdigest(), [0], minimum_depth=0)


if __name__ == "__main__":
    unittest.main()
