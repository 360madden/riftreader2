"""The optional all-surface stress trial cannot authorize motion."""
from contextlib import redirect_stdout
import hashlib
from io import StringIO
import json
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts import waypoint_bridge_floor_trial as trial
from scripts.verify_navigation_sweep import player_support_sweep, sweep


ROOT = Path(__file__).resolve().parents[1]/"artifacts/patch-recovery/patch-20261219-01"
TRACKS = trial.course.seam.ARCHIVE/"post-update-20261219-legion/bridge-assets-01"


class TrialTests(unittest.TestCase):
    @unittest.skipUnless((ROOT/"navigation-live-02/audit-fence01.json").is_file() and
                         (ROOT/"livecheck-archive-02/p0384-body02.obj").is_file() and
                         all(p.is_file() for p in trial.course._motion_paths(TRACKS, None, None).values()),
                         "pinned LEGION West audit, terrain or tracks unavailable")
    def test_held_drift_covers_measured_west_shortfall_and_both_banks(self):
        from scripts import waypoint_west_contact_observations as west
        shortfall = west.review(ROOT)["maximumShortfallY"]
        doc = trial.review(ROOT, TRACKS, held_drift=True)
        self.assertEqual(doc["schema"], "rr2.stopped-support-test/4")
        self.assertEqual(doc["heldDriftY"], 4*2**-14)
        self.assertLess(doc["heldDriftY"]-2**-14, shortfall)
        self.assertGreater(doc["heldDriftY"], shortfall)
        self.assertTrue(doc["STOP"] and doc["simulationOnly"])
        self.assertFalse(doc["stripProof"]["terrainShellVerified"] or doc["contactResponseVerified"])
        self.assertEqual(doc["terrainTrialShell"], .050001)
        self.assertEqual(doc["height_error"], .024422659909025497)
        self.assertLess(doc["maxRise"], .020327)
        self.assertAlmostEqual(doc["centerOffsetMax"]-doc["centerOffsetMin"], doc["maxRise"])
        self.assertAlmostEqual(doc["roundedObstacleGap"], .5333148375811947-doc["heldDriftY"])
        self.assertEqual(len(doc["checks"]), 9)
        for row in doc["checks"]:
            for key in ("plannerGap", "playerGap"):
                self.assertGreater(row[key], 9e-7)
                self.assertGreater(row["bankSensitivity"][key], 9e-7)

    @unittest.skipUnless((ROOT/"livecheck-archive-02/p0384-body02.obj").is_file() and
                         all(p.is_file() for p in trial.course._motion_paths(TRACKS, None, None).values()),
                         "pinned LEGION terrain and tracks unavailable")
    def test_banks_trial_encloses_every_terrain_face_without_relabeling_the_shell(self):
        doc = trial.review(ROOT, TRACKS, stress_banks=True)
        self.assertEqual(doc["schema"], "rr2.stopped-support-test/3")
        proof = doc["stripProof"]
        self.assertEqual((proof["deckFaces"], proof["terrainFaces"], proof["localPlanes"]), (76, 44, 1073))
        self.assertEqual((doc["terrainTrialShell"], proof["terrainTrialShell"]), (0., .050001))
        self.assertFalse(proof["terrainShellVerified"])
        self.assertTrue(doc["STOP"] and doc["simulationOnly"])
        self.assertEqual(len(doc["checks"]), 9)
        self.assertEqual(sum(row["segments"] for row in doc["checks"]), 720)
        for row in doc["checks"]:
            for key in ("plannerGap", "playerGap"):
                self.assertGreater(row[key], 9e-7)
                self.assertGreater(row["terrain"][key], .050001)
                self.assertGreater(row["bankSensitivity"][key], 9e-7)

    @unittest.skipUnless((ROOT/"livecheck-archive-02/p0384-body02.obj").is_file() and
                         all(p.is_file() for p in trial.course._motion_paths(TRACKS, None, None).values()),
                         "pinned LEGION terrain and tracks unavailable")
    def test_finite_support_exports_the_real_deck_band_and_unexpanded_terrain(self):
        with TemporaryDirectory() as tmp, redirect_stdout(StringIO()) as out:
            path = Path(tmp)/"finite.json"
            self.assertEqual(trial.main([str(ROOT), "--motion-root", str(TRACKS), "--finite-deck",
                                         "--out", str(path)]), 0)
            data = path.read_bytes()
        doc = json.loads(data)
        self.assertEqual(json.loads(out.getvalue())["sha256"], hashlib.sha256(data).hexdigest().upper())
        self.assertEqual(doc["schema"], "rr2.stopped-support-test/3")
        self.assertTrue(doc["STOP"] and doc["simulationOnly"])
        self.assertFalse(doc["inputSent"] or doc["executionEligible"] or doc["contactResponseVerified"])
        self.assertEqual((doc["shell"], doc["terrainTrialShell"], doc["obstacleMargin"]), (.050001, 0., .30))
        self.assertAlmostEqual(doc["centerOffsetMax"]-doc["centerOffsetMin"], doc["maxRise"])
        self.assertEqual(doc["stripProof"]["localPlanes"], 759)
        self.assertGreater(doc["stripProof"]["playerGap"], 9e-7)
        self.assertGreater(doc["stripProof"]["plannerGap"], 9e-7)
        self.assertGreater(min(row["terrain"]["plannerGap"] for row in doc["checks"]), .038)
        self.assertGreater(min(row["terrain"]["playerGap"] for row in doc["checks"]), .038)
        self.assertEqual(len(doc["paths"]), 9)
        self.assertEqual(sum(len(row["pointsXYZ"])-1 for row in doc["paths"]), 734)
        deck = trial.course._sources(ROOT)["deck"]
        for path in doc["paths"]:
            single = [struct.unpack("<3f", struct.pack("<3f", *p)) for p in path["pointsXYZ"]]
            for check in (sweep, player_support_sweep):
                hit = check(single, deck, horizontal_error=.01, height_error=doc["height_error"],
                            tracking_error=.050001, refine_disk=True)
                self.assertTrue(hit["positiveSeparationProved"])
                self.assertGreater(hit["approximateLowerBound"], 1e-5)

    def test_unresolved_motion_never_exports_a_band(self):
        with TemporaryDirectory() as tmp, patch.object(trial.course, "prepare", return_value=([], [{}]*3)), \
                redirect_stdout(StringIO()) as out:
            path = Path(tmp)/"test.json"
            self.assertEqual(trial.main([tmp, "--motion-root", tmp, "--out", str(path)]), 2)
            self.assertFalse(path.exists())
            report = json.loads(out.getvalue())
            self.assertTrue(report["STOP"])
            self.assertFalse(report["inputSent"] or report["executionEligible"])

    def test_export_preserves_existing_file_even_on_successful_trial(self):
        with TemporaryDirectory() as tmp, patch.object(trial, "review", return_value={}), \
                redirect_stdout(StringIO()) as out:
            path = Path(tmp)/"prior.json"
            path.write_bytes(b"prior")
            self.assertEqual(trial.main([tmp, "--motion-root", tmp, "--out", str(path)]), 2)
            self.assertEqual(path.read_bytes(), b"prior")
            self.assertEqual(json.loads(out.getvalue())["status"], "blocked")

    @unittest.skipUnless((ROOT/"livecheck-archive-02/p0384-body02.obj").is_file() and
                         all(p.is_file() for p in trial.course._motion_paths(TRACKS, None, None).values()),
                         "pinned LEGION terrain and tracks unavailable")
    def test_full_terrain_sensitivity_uses_each_support_and_both_shapes(self):
        with TemporaryDirectory() as tmp, redirect_stdout(StringIO()) as out:
            path = Path(tmp)/"bands.json"
            self.assertEqual(trial.main([str(ROOT), "--motion-root", str(TRACKS), "--out", str(path)]), 0)
            data = path.read_bytes()
        doc = json.loads(data)
        self.assertEqual(json.loads(out.getvalue())["sha256"], hashlib.sha256(data).hexdigest().upper())
        self.assertTrue(doc["STOP"] and doc["simulationOnly"])
        for name in ("inputSent", "contactResponseVerified", "worldCollisionVerified", "executionEligible",
                     "navigationQualified"):
            self.assertFalse(doc[name])
        self.assertEqual(doc["sources"], [trial.course.pins.MODEL, trial.course.pins.MESH])
        self.assertEqual(doc["schema"], "rr2.stopped-support-test/2")
        self.assertEqual(doc["roundingXYZ"], [2**-12, 2**-15, 2**-13])
        self.assertEqual(doc["terrainTrialShell"], doc["shell"])
        self.assertEqual(doc["supportFaces"], 930)
        self.assertGreater(doc["height_error"], .020327)
        self.assertLess(doc["maxRise"], .020327)
        self.assertEqual(len(doc["paths"]), 9)
        self.assertEqual(sum(len(row["pointsXYZ"])-1 for row in doc["paths"]), 276)
        self.assertGreater(min(row["plannerGap"] for row in doc["checks"]), 9e-7)
        self.assertGreater(min(row["playerGap"] for row in doc["checks"]), .0026)
        self.assertGreater(doc["roundedObstacleGap"], .53)
        # Round the actual vertices too. Five of these nine paths lost
        # strict planner separation with the unexpanded double-only model.
        deck = trial.course._sources(ROOT)["deck"]
        for path in doc["paths"]:
            singles = [struct.unpack("<3f", struct.pack("<3f", *p)) for p in path["pointsXYZ"]]
            check = sweep(singles, deck, horizontal_error=doc["radial"], height_error=doc["height_error"],
                          tracking_error=doc["shell"], refine_disk=True)
            self.assertTrue(check["positiveSeparationProved"])
            self.assertGreater(check["approximateLowerBound"], .00003)
