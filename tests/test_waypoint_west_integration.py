"""No input. Verify opt-in pinned mesh review and replay of a copied stage."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts import replay_guarded_terrain_course as audit, waypoint_west_reference as west
from scripts.movement_controller import Position
from scripts.waypoint_terrain_feedback import TerrainFeedback

ROOT = audit.wp.ROOT/"artifacts/patch-recovery/patch-20261219-01"
FLOOR = ROOT/"livecheck-position-01/terrain-6912-3072.obj"
REFS = [(ROOT/"livecheck-archive-02"/name, sha) for name, sha in west.REFS]


class WestModeTests(unittest.TestCase):
    def test_mesh_limit_only_tightens_original_limit(self):
        obj = Path(self.enterContext(TemporaryDirectory()))/"test.obj"
        raw = b"v 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n"
        obj.write_bytes(raw)
        digest = hashlib.sha256(raw).hexdigest()
        read = west.corridor.read_mesh
        self.assertEqual(read(obj, digest), read(obj, digest, max_bytes=len(raw)))
        for size in (len(raw)-1, 8*1024*1024+1, 0, True, 1.0):
            with self.assertRaises(ValueError):
                read(obj, digest, max_bytes=size)
        with self.assertRaisesRegex(ValueError, "SHA256"):
            read(obj, "0"*64, max_bytes=256*1024)

    def test_no_witness_injection_or_silent_fallback(self):
        class Fake:
            def obstacles(self, *args):
                raise AssertionError("should never be called")

        for value in (Fake(), False, {}, "archive", Path(self.enterContext(TemporaryDirectory()))):
            with self.assertRaises(ValueError):
                TerrainFeedback(FLOOR, REFS, Position(0, 0, 0), 0., 2., west_root=value)

    def test_replay_requires_all_exact_signatures(self):
        model = dict(obstacleXZ={k: dict(referenceSha256=west.PROJECTION) for k in west.DIRECT},
                     directWestSha256=west.PROJECTION)
        self.assertTrue(audit._direct_west(model))
        for name in west.DIRECT:
            altered = deepcopy(model)
            altered["obstacleXZ"][name]["referenceSha256"] = "A"*64
            with self.assertRaisesRegex(ValueError, "signature"):
                audit._direct_west(altered)
        for value in (None, "A"*64, west.PROJECTION.lower()):
            with self.assertRaisesRegex(ValueError, "signature"):
                audit._direct_west(dict(model, directWestSha256=value))
        del model["directWestSha256"]
        with self.assertRaisesRegex(ValueError, "signature"):
            audit._direct_west(model)


@unittest.skipUnless(REFS[0][0].is_file(), "Ignored West archive unavailable")
class RetainedWestTests(unittest.TestCase):
    def test_first_extension_guide_opt_in_and_endpoint(self):
        args = FLOOR, REFS, Position(7133.436873200457, 871.040686905902, 3081.8817711905667), 100., 22/9
        with self.assertRaisesRegex(ValueError, "insufficient"):
            TerrainFeedback(*args, lateral=1., padding=1.75)
        guard = TerrainFeedback(*args, lateral=1., padding=1.75, west_root=ROOT)
        self.assertTrue(audit._direct_west(guard.model))
        self.assertAlmostEqual(guard.model["minimumObstacleXZ"], 3.27612218)
        self.assertAlmostEqual(guard.goal(guard.length).x, 7135.84418104)
        self.assertTrue(guard.model["STOP"])
        self.assertFalse(guard.model["navigationQualified"] or guard.model["executionEligible"])

    def test_legacy_model_equivalent_and_replay_rebuilds_direct_witness(self):
        nav = ROOT/"navigation-live-02"
        name = "stage-leg01"
        if not (nav/name/"receipts.json").is_file() or not (audit.wp.ROOT/".local/waypoints-calibration/legion").is_dir():
            self.skipTest("Ignored completed leg or basis unavailable")
        stage = Path(self.enterContext(TemporaryDirectory()))/name
        shutil.copytree(nav/name, stage)
        path = stage/"start.json"
        start = json.loads(path.read_bytes())
        model = start["terrain"]
        args = FLOOR, REFS, Position(*model["origin"]), model["bearing"], model["distanceXZ"]
        old = TerrainFeedback(*args, lateral=1., padding=1.75)
        self.assertFalse(audit._direct_west(old.model))
        audit._same(audit._normalized(old.model), audit._normalized(model), "legacy changed")
        direct = TerrainFeedback(*args, lateral=1., padding=1.75, west_root=ROOT)
        start["terrain"] = direct.model
        path.write_text(json.dumps(start), encoding="utf-8")
        # Redirect only the stage folder. The archive and pose paths must
        # still be derived by the auditor, never supplied by the test model.
        original = audit._stage
        with patch.object(audit, "_stage", side_effect=lambda folder, *a: original(stage, *a)):
            result = audit.replay(nav, [name])
            self.assertEqual(result["stages"][0]["directWestSha256"], west.PROJECTION)
            direct.model["obstacleXZ"]["west-mesh"]["gap"] += 1
            path.write_text(json.dumps(start), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "terrain model"):
                audit.replay(nav, [name])
