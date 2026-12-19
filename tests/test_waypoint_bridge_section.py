"""Cross-section sufficiency checks. All coordinates are synthetic."""
from contextlib import redirect_stdout
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest

from scripts import waypoint_bridge_section as bridge


def mesh():
    return [[(0, 1, 0), (4, 1, 0), (0, 1, 4)],
            [(0, 1, 4), (4, 1, 0), (4, 1, 4)]]


def analyze(floors, x=2):
    indices = {bridge._key(face): i for i, face in enumerate(mesh())}
    return bridge.cross_section(floors, indices, x)


class BridgeTests(unittest.TestCase):
    def test_flat_deck_vertical_witness_covers_full_width(self):
        cut = analyze(mesh())
        self.assertEqual([r["zRange"] for r in cut["rows"]], [[0, 2], [2, 4]])
        self.assertTrue(cut["overlapUnavoidableUnderScenario"])
        self.assertGreaterEqual(cut["shellGapUpper"], -.010327)
        self.assertLess(cut["shellGapUpper"], -.010326)

    def test_edge_and_vertex_are_included(self):
        self.assertEqual([r["zRange"] for r in analyze(mesh(), 0)["rows"]], [[0, 4], [4, 4]])
        self.assertEqual(len(analyze(mesh()+[[(2, 1, 0), (2, 3, 0), (2, 4, 1)]])["rows"]), 2)

    def test_possible_alternate_support_even_at_single_vertex_blocks_proof(self):
        other = [(2, 1, 6), (3, 1, 6), (3, 1, 7)]
        with self.assertRaisesRegex(ValueError, "non-bridge"):
            analyze(mesh()+[other])

    def test_tall_neighbor_can_lift_an_interpolated_chord(self):
        steep = [(4, 1, 0), (4, 1, 4), (6, 2, 0)]
        result = analyze(mesh()+[steep])
        self.assertFalse(result["overlapUnavoidableUnderScenario"])
        self.assertGreater(result["shellGapUpper"], 0)
        self.assertTrue(analyze(mesh()+[[(x+1, y, z) for x, y, z in steep]])["overlapUnavoidableUnderScenario"])

    def test_no_support_or_bad_coordinate_is_inconclusive(self):
        for x in (-1, 5, True, float("nan")):
            with self.subTest(x=x), self.assertRaises(ValueError):
                analyze(mesh(), x)

    def test_stop_reserves_arrival_and_obstacle_allowances_without_skipping(self):
        points = [[0, 0, 0], [1.8, 0, 0], [1.84, 0, 0], [0, 0, 0]]
        result = bridge.west_limit(points, 3)
        self.assertEqual(result["prefixLastIndex"], 1)
        self.assertLess(result["centerXStrictUpper"], 2.14)
        self.assertIsNone(bridge.west_limit(points, 1)["prefixLastIndex"])

    def setUp(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.model = folder/"model.json"
        self.obj = folder/"deck.obj"
        self.obj.write_bytes(b"v 0 1 0\nv 4 1 0\nv 0 1 4\nv 4 1 4\nf 1 2 3\nf 3 2 4\n")
        self.doc = dict(supports=mesh(), proposedXYZ=[[-2, 1, 2], [5, 1, 2]],
                        horizontal=.01, vertical=.020327, offset=.06, slopeAdjusted=True,
                        simulationOnly=True, STOP=True, navigationQualified=False,
                        executionEligible=False, inputSent=False, worldCollisionVerified=False)

    def args(self):
        self.model.write_text(json.dumps(self.doc), encoding="utf-8")
        digest = hashlib.sha256(self.obj.read_bytes()).hexdigest()
        return dict(model=self.model, floor=self.obj, mesh=self.obj, x=2,
                    model_sha256=hashlib.sha256(self.model.read_bytes()).hexdigest(),
                    floor_sha256=digest, mesh_sha256=digest)

    def test_stale_pins_stop_and_uncertainty_cannot_be_relaxed(self):
        args = self.args()
        for k in ("model_sha256", "mesh_sha256", "floor_sha256"):
            with self.subTest(k=k), self.assertRaises(ValueError):
                bridge.review(**dict(args, **{k: "F"*64}))
        for k, v in (("STOP", False), ("vertical", .0075), ("horizontal", 0), ("offset", .08)):
            old = self.doc[k]
            self.doc[k] = v
            with self.subTest(k=k), self.assertRaises(ValueError):
                bridge.review(**self.args())
            self.doc[k] = old

    def test_both_layers_must_match_the_bridge(self):
        self.doc["supports"].append([(1, 0, 8), (3, 0, 8), (1, 0, 9)])
        with self.assertRaisesRegex(ValueError, "non-bridge"):
            bridge.review(**self.args())

    def test_cli_reports_blocked_and_never_authorizes_input(self):
        args = self.args()
        with redirect_stdout(io.StringIO()) as stream:
            code = bridge.main([str(self.model), str(self.obj), str(self.obj), "--x", "2",
                                "--floor-sha256", args["floor_sha256"], "--mesh-sha256",
                                args["mesh_sha256"], "--model-sha256", args["model_sha256"]])
        self.assertEqual(code, 1)
        result = json.loads(stream.getvalue())
        self.assertTrue(result["lateralBypassExcluded"])
        self.assertTrue(result["STOP"])
        self.assertFalse(result["executionEligible"] or result["navigationQualified"]
                         or result["inputSent"] or result["worldCollisionVerified"])
        self.assertEqual(result["obstacleMargin"], .30)
