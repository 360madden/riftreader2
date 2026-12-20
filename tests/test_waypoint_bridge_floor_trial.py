"""The optional all-surface stress trial cannot authorize motion."""
from contextlib import redirect_stdout
import hashlib
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts import waypoint_bridge_floor_trial as trial


ROOT = Path(__file__).resolve().parents[1]/"artifacts/patch-recovery/patch-20261219-01"
TRACKS = trial.course.seam.ARCHIVE/"post-update-20261219-legion/bridge-assets-01"


class TrialTests(unittest.TestCase):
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
        self.assertEqual(doc["terrainTrialShell"], doc["shell"])
        self.assertEqual(doc["supportFaces"], 930)
        self.assertGreater(doc["height_error"], .020327)
        self.assertLess(doc["maxRise"], .020327)
        self.assertEqual(len(doc["paths"]), 9)
        self.assertEqual(sum(len(row["pointsXYZ"])-1 for row in doc["paths"]), 276)
        self.assertGreater(min(row["plannerGap"] for row in doc["checks"]), 9e-7)
        self.assertGreater(min(row["playerGap"] for row in doc["checks"]), .0026)
