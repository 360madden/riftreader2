"""Offline terrain classification, endpoint preservation and controller replay."""
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scripts.waypoint_corridor import assemble, compare_surfaces, select_strict, substitute
from scripts.waypoint_terrain_clearance import review, review_replay, sweep_track
from scripts.waypoint_surface_profile import floor_sampler
from tests.test_waypoint_corridor import replay, route


def pad(y):
    return [(-3, y, -3), (3, y, -3), (0, y, 4)]


def obj(path, triangles):
    with path.open("w", encoding="ascii") as stream:
        for i, face in enumerate(triangles):
            for vertex in face:
                print("v", *vertex, file=stream)
            print("f", i*3+1, i*3+2, i*3+3, file=stream)
    return hashlib.sha256(path.read_bytes()).hexdigest()


class ReplayTests(unittest.TestCase):
    def test_support_crest_is_checked_between_release_samples(self):
        # Opposite slopes meet halfway along one pulse. The reported end
        # heights miss the low ceiling if joined as a straight chord.
        a, b = (0, .5, -2), (0, .5, 2)
        mesh = [[a, b, (-2, -.5, 0)], [a, b, (2, -.5, 0)]]
        sample = floor_sampler(mesh, offset=.06, slope_adjusted=True)
        path = [[x, sample(x, 0), 0] for x in (-1, 1)]
        record = dict(status="arrived", reached=2, pathXYZ=path)
        with TemporaryDirectory() as temp:
            floor, bodies = Path(temp)/"floor.obj", Path(temp)/"wall.obj"
            pin = obj(floor, mesh)
            args = dict(expected_goals=2, offset=.06, floor=floor, floor_sha256=pin,
                        obstacles=bodies, terrain=floor, terrain_sha256=pin,
                        horizontal_error=.01, height_error=.020326)
            self.assertTrue(sweep_track(path, [pad(2.45)])["suppliedSurfaceMarginProved"])
            for height, clear in ((2.45, False), (4, True)):
                args["obstacle_sha256"] = obj(bodies, [pad(height)])
                result = review_replay(record, **args)
                self.assertEqual(result["passesGeometry"], clear)
                self.assertEqual(result["reconstructedPoints"], 3)
                self.assertFalse(result["executionEligible"])
                self.assertTrue(result["STOP"])
            for invalid in (dict(record, reached=1), dict(record, status="stopped")):
                with self.assertRaisesRegex(ValueError, "completed"):
                    review_replay(invalid, **args)
            path[1][1] += .02
            with self.assertRaisesRegex(ValueError, "sample 1"):
                review_replay(record, **args)


class TerrainClearanceTests(unittest.TestCase):
    def check(self, obstacles, floor=None, terrain=None, height=.055, **errors):
        with TemporaryDirectory() as name:
            base = Path(name)
            files = {}
            for role, triangles in (("floor", floor or [pad(0)]),
                                    ("terrain", terrain or [pad(0)]),
                                    ("obstacles", obstacles)):
                path = base / (role+".obj")
                files[role] = path
                key = "obstacle" if role == "obstacles" else role
                files[key+"_sha256"] = obj(path, triangles)
            return review([[0, height, 0], [0, height, 1]], **files, **errors)

    def test_fully_covered_lip_has_no_strict_or_live_approval(self):
        r = self.check([pad(0), pad(-.149439), pad(-3)])
        self.assertEqual(r["repeatedFloorFaces"], [0])
        self.assertEqual(r["coveredFaces"], [1])
        self.assertTrue(r["coveredBufferProved"])
        self.assertTrue(r["terrainModelClear"])
        self.assertFalse(r["raw"]["suppliedSurfaceMarginProved"])
        self.assertFalse(r["strictDistinctMarginProved"])
        self.assertTrue(r["STOP"])
        self.assertFalse(r["executionEligible"])
        self.assertFalse(r["navigationQualified"])

    def test_any_exposed_or_shallow_face_stays_blocked(self):
        crossing = pad(-.15)
        crossing[0] = (-3, .01, -3)
        for face in (pad(-.10), pad(-.01), crossing, pad(.01)):
            r = self.check([pad(-.149), face])
            self.assertEqual(r["coveredFaces"], [0])
            self.assertEqual(r["unresolvedExposedFaces"], [1])
            self.assertFalse(r["terrainModelClear"])

    def test_floor_contact_or_unrelated_terrain_is_not_clear(self):
        r = self.check([pad(-.15)], height=0)
        self.assertFalse(r["floorSeparation"]["positiveSeparationProved"])
        self.assertFalse(r["terrainModelClear"])
        with self.assertRaisesRegex(ValueError, "subset"):
            self.check([pad(-.15)], terrain=[pad(.01)])

    def test_repeated_wall_and_unused_lower_sheet_still_block(self):
        wall = [(.66, -1, -2), (.66, 2, -2), (.66, .5, 3)]
        for face in (wall, pad(-.04)):
            r = self.check([face], floor=[pad(0), face], terrain=[pad(0)])
            self.assertEqual(r["repeatedFloorFaces"], [0])
            self.assertEqual(r["supportFaces"], [])
            self.assertEqual(r["unresolvedExposedFaces"], [0])
            self.assertFalse(r["terrainModelClear"])
            self.assertFalse(r["strictDistinctMarginProved"])

    def test_neighbor_requires_a_shared_edge_and_opposite_projection(self):
        a, b = (.3, 0, -2), (.3, 0, 3)
        deck = [a, b, (-3, 0, 0)]
        for third, ok in [((2, 0, 0), True), ((-2, -.01, 0), False), ((.3, 1, 0), False)]:
            face = [a, b, third]
            r = self.check([face], floor=[deck, face], terrain=[deck])
            self.assertEqual(r["supportFaces"], [0] if ok else [])
            self.assertEqual(r["terrainModelClear"], ok)

    def test_stationary_or_vertical_only_segments_cannot_seed_support(self):
        floor = [pad(0)]
        for y in (.06, .07):
            path = [[0, .06, 0], [0, y, 0]]
            result = compare_surfaces(path, floor, floor)
            self.assertEqual(result["supportFaces"], [])
            self.assertEqual(result["distinctOnlyDiagnostic"]["unresolvedFaceIndices"], [0])
            for x, z in ((0, .1), (.1, 0)):
                moved = compare_surfaces(path + [[x, y, z]], floor, floor)
                self.assertEqual(moved["supportFaces"], [0])

    def test_remote_duplicate_is_not_an_obstacle_hit(self):
        away = [(x+20, y, z) for x, y, z in pad(0)]
        r = self.check([away, pad(-2)], floor=[pad(0), away])
        self.assertEqual(r["repeatedFloorFaces"], [0])
        self.assertEqual(r["raw"]["unresolvedFaceIndices"], [])
        self.assertTrue(r["strictDistinctMarginProved"])

    def test_later_mesh_batches_keep_original_indices(self):
        points = [[0, 0, 0]] * 251
        r = sweep_track(points, [pad(-10)]*400 + [pad(-.32)], height_error=.021,
                        horizontal_error=.01)
        self.assertEqual(r["weakestBound"], {"segment": 0, "face": 400})
        self.assertEqual(r["unresolvedFaceIndices"], [400])
        self.assertEqual(r["unresolvedPairs"], 250)
        self.assertTrue(r["positiveSeparationProved"])


    def test_uncertainty_applies_to_support_and_covered_buffer(self):
        covered = self.check([pad(-.11)], height_error=.067, height=.09)
        self.assertTrue(covered["coveredBufferProved"])
        # A large downward excursion independently fails both checks.
        near = self.check([pad(-.11)], height_error=.07)
        self.assertFalse(near["coveredBufferProved"])
        self.assertFalse(near["terrainModelClear"])
        lower = self.check([pad(-3)], height_error=.055)
        self.assertTrue(lower["strictDistinctMarginProved"])
        self.assertFalse(lower["floorSeparation"]["positiveSeparationProved"])
        self.assertFalse(lower["terrainModelClear"])



class ChoiceTests(unittest.TestCase):
    def test_no_burial_override_no_clear_candidate_and_shortest_clear_choice(self):
        a, b = [0, .06, -1], [0, .06, 1]
        original = dict(name="join", kind="modeled", source="fixture", sourceSha256="a"*64,
                        pointsXYZ=[a, b])
        doc = dict(route(), segments=[original])
        longer = dict(original, sourceSha256="b"*64, pointsXYZ=[a, [1, .06, -1], [1, .06, 1], b])
        buried = [(-.1, -.15, -.1), (.1, -.15, -.1), (0, -.15, .1)]
        with TemporaryDirectory() as folder:
            floor, bodies = Path(folder)/"floor.obj", Path(folder)/"obstacles.obj"
            pin = obj(floor, [pad(0)])
            for faces, expected in (([buried], "detour"), ([pad(-.15)], None), ([pad(-2)], "original")):
                review = select_strict(doc, longer, floor=floor, floor_sha256=pin, terrain=floor,
                                       terrain_sha256=pin, obstacles=bodies, obstacle_sha256=obj(bodies, faces))
                self.assertEqual(review["selected"], expected)
                self.assertTrue(review["STOP"])
                self.assertFalse(review["executionEligible"])
                self.assertTrue(review["candidates"][0]["evidence"]["terrainModelClear"])


    def test_joint_error_changes_choice_and_retains_source_face(self):
        a, b = [0, .06, -1], [0, .06, 1]
        part = dict(name="join", kind="modeled", source="fixture", sourceSha256="a"*64,
                    pointsXYZ=[a, b])
        doc = dict(route(), segments=[part])
        around = dict(part, pointsXYZ=[a, [-1, .06, 0], b])
        edge = [(.58, -.02, 0), (.8, -.02, .2), (.8, -.02, -.2)]
        with TemporaryDirectory() as folder:
            floor, bodies = Path(folder)/"floor.obj", Path(folder)/"obstacles.obj"
            pin = obj(floor, [pad(0)])
            meshes = dict(floor=floor, floor_sha256=pin, terrain=floor, terrain_sha256=pin,
                          obstacles=bodies, obstacle_sha256=obj(bodies, [pad(0), edge]))
            for xz, y, expected in ((0, .020326, "original"), (.01, 0, "original"),
                                    (.01, .020326, "detour"), (.01, .06, None)):
                result = select_strict(doc, around, horizontal_error=xz, height_error=y, **meshes)
                self.assertEqual(result["selected"], expected)
                self.assertTrue(result["STOP"])
                self.assertFalse(result["executionEligible"])
                proof = result["candidates"][0]["evidence"]["distinctOnlyDiagnostic"]
                self.assertEqual(proof["weakestBound"]["face"], 1)
                self.assertEqual(proof["horizontalError"], xz)
                self.assertEqual(proof["heightError"], y)



class EastTests(unittest.TestCase):
    def detour(self):
        return json.loads((Path(__file__).parent/"fixtures"/"watch_east_detour.json").read_bytes())

    def test_only_replace_one_modeled_leg_with_exact_endpoints(self):
        base = route()
        detour = self.detour()
        updated = substitute(base, detour)
        self.assertEqual(assemble(updated)["pointCount"], 251)
        self.assertEqual(assemble(base)["pointCount"], 209)
        with self.assertRaises(ValueError):
            substitute(base, dict(base["segments"][0], kind="modeled"))
        detour["pointsXYZ"][0][1] += .01
        with self.assertRaises(ValueError):
            substitute(base, detour)

    def test_east_replay_in_both_directions(self):
        result = assemble(substitute(route(), self.detour()))
        self.assertTrue(result["STOP"])
        self.assertAlmostEqual(result["lengthXYZ"], 218.34532, places=4)
        points = result["pointsXYZ"]
        for path in (points, points[::-1]):
            legs, calls, trace = replay(path, 55.27219619177515)
            self.assertEqual(len(legs), len(path))
            self.assertTrue(all(leg["status"] == "arrived" for leg in legs))
            self.assertEqual(len(trace), 1+sum(a.key == "w" for a, _ in calls))
            self.assertTrue(all(not focus for _, focus in calls[1:]))
