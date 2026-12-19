"""Historical support replay must retain raw observations and source cohorts."""
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scripts import waypoint_recorded_support as support


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


class RecordedSupportTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.mesh = self.root / "mesh.obj"
        self.mesh.write_text("v -2 0 -2\nv 2 0 -2\nv 0 0 2\nf 1 2 3\n")
        self.model = self.root / "model.json"
        self.guide = dict(STOP=True, simulationOnly=True, executionEligible=False, inputSent=False,
                          navigationQualified=False, worldCollisionVerified=False,
                          supports=[[[-2, 0, -2], [2, 0, -2], [0, 0, 2]]],
                          offset=.06, slopeAdjusted=True, horizontal=.01, vertical=.020327)
        self.receipt = self.root / ("waypoint-input-" + "a"*32 + ".jsonl")
        target = dict(machineName="HOST", executableSha256="F"*64, processId=12, processStartUtcTicks=34)
        points = [[0, .055, 0], [.1, .065, 0]]
        path = [dict(zip("xyz", p), observedAtUtc=f"2026-12-01T01:00:00.{i}Z") for i, p in enumerate(points)]
        self.row = dict(target=target, playerKey="1", kind="native-continuous-move",
                        status="arrived", inputSent=True, releaseSucceeded=True, desktopInputsDown=[],
                        pathTruncated=False, readCount=2, path=path)
        self.item = dict(receipt=dict(path="artifacts/"+self.receipt.name), sourceRecord=1, leg="one",
                         identity=support._identity(self.row), sampleCount=2,
                         startedAtUtc=path[0]["observedAtUtc"], endedAtUtc=path[1]["observedAtUtc"],
                         startXYZ=points[0], endXYZ=points[1],
                         status="withheld-without-zone-context", zoneEvidence=None)
        self.summary = self.root / "summary.json"
        self.history = dict(movementEligible=False, worldInstanceQualified=False, legs=[self.item],
                            excludedHaltedLegs=[])

    def review(self, pin=None):
        self.model.write_text(json.dumps(self.guide))
        self.receipt.write_text(json.dumps(self.row)+"\n")
        self.item["receipt"]["sha256"] = pin or digest(self.receipt)
        self.summary.write_text(json.dumps(self.history))
        return support.review(self.summary, self.model, self.mesh, self.root,
                              summary_sha256=digest(self.summary), model_sha256=digest(self.model),
                              mesh_sha256=digest(self.mesh), shell=.050001)

    def test_observed_y_model_and_stress_are_separate(self):
        report = self.review()
        self.assertTrue(report["STOP"])
        self.assertFalse(report["executionEligible"])
        leg = report["results"]["one"]
        self.assertEqual(leg["cohort"], "withheld-without-zone-context")
        first, second = leg["samples"]
        self.assertAlmostEqual(first["observedMinusPredictedY"], -.005)
        self.assertAlmostEqual(second["observedMinusPredictedY"], .005)
        self.assertAlmostEqual(first["modelAtSameXZ"]["lower"], .009999)
        self.assertAlmostEqual(first["stress"]["nominal"]["lower"], .004999)
        self.assertTrue(first["stress"]["horizontal"]["positive"])
        self.assertFalse(first["stress"]["vertical"]["positive"])
        self.assertTrue(first["stress"]["both"]["example"]["overlaps"])
        self.assertIsNone(first["incomingModeledGrade"])
        self.assertEqual(second["incomingModeledGrade"], 0)

    def test_halted_leg_is_diagnostic_only(self):
        self.history["excludedHaltedLegs"].append(self.history["legs"].pop())
        self.row.update(status="halted", reason="alignment")
        row = self.review()["results"]["one"]
        self.assertEqual((row["cohort"], row["reason"]), ("halted", "alignment"))

    def test_upper_surface_wins_even_if_observation_would_fit_deck(self):
        self.guide["supports"].append([[-2, .3, -2], [2, .3, -2], [0, .3, 2]])
        leg = self.review()["results"]["one"]
        self.assertEqual(leg["samples"], [])
        self.assertIsNone(leg["withinLegChords"])

    def test_pins_owner_order_release_and_duplicate_checks(self):
        with self.assertRaisesRegex(ValueError, "mismatched"):
            self.review(pin="0"*64)
        for field, value in [("playerKey", "2"), ("releaseSucceeded", False), ("readCount", 3)]:
            original = self.row[field]
            self.row[field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.review()
            self.row[field] = original
        self.history["legs"].append(self.item)
        with self.assertRaisesRegex(ValueError, "duplicate"):
            self.review()
        self.history["legs"].pop()
        self.row["path"].reverse()
        with self.assertRaisesRegex(ValueError, "time"):
            self.review()

    def test_missing_zone_cannot_be_reclassified_or_change_folder(self):
        self.item["status"] = "offline-historical-export"
        with self.assertRaisesRegex(ValueError, "cohort"):
            self.review()
        self.item["receipt"]["path"] = "../"+self.receipt.name
        with self.assertRaisesRegex(ValueError, "receipt reference"):
            self.review()
