"""Offline selected-target exclusions. No reader or input adapter."""
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts import waypoint_hostile_veto as veto
from tests import test_replay_physical_telemetry_zone as fixture


class HistoricalVetoTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.f = fixture.ZoneEvidenceTests()
        self.addCleanup(self.f.doCleanups)
        self.f.setUp()
        self.f.target["hostName"] = "LEGION"
        for i in (1, 2):
            for j in (1, 2):
                self.f.edit_wire(i, j, lambda x: x.update(
                    eventScope="player-selected-target/2", selectionState="none", target={}))
        self.unit = dict(id="u800000006A046527", relation="hostile", level=1,
                         coordX=3.5, coordY=-500, coordZ=1, radius=.5)
        self.course = self.root/"long-corridor"/"course-test-01.json"
        self.course.parent.mkdir()
        self.leg = dict(startXYZ=[0, 0, 0], endXYZ=[0, 0, 3])
        data = dict(schema="rr2.local-course/1", host="LEGION", modelPassed=True,
                    lateral=1., endpointPadding=1.75, **veto.LIMITS,
                    legs=[self.leg, dict(startXYZ=[0, 0, 3], endXYZ=[3, 0, 3])])
        self.course.write_text(json.dumps(data), encoding="utf-8")
        self.enterContext(patch.object(veto, "PINS", {"test": veto.load(self.course)[1]}))
        self.enterContext(patch.object(veto, "ZONE", fixture.ZONE))
        self.now = datetime(2026, 12, 20, tzinfo=timezone.utc)

    def select(self, unit, *, uid=None):
        for i, j in ((1, 2), (2, 1)):  # same frame retained in both scans
            self.f.edit_wire(i, j, lambda x: x.update(
                selectionState="selected", targetId=uid or unit["id"], target=unit))

    def review(self, buffer=.5, pin=None):
        dest = self.root/"navigation-live-02"/"fixture"
        shutil.copytree(self.f.folder, dest, dirs_exist_ok=True)
        brackets = {"fixture": pin or veto.load(self.f.summary)[1]}
        with patch.object(veto, "BRACKETS", brackets):
            result = veto.review(self.root, "test", buffer, now=self.now)
        for k, value in veto.LIMITS.items():
            self.assertIs(result[k], value)
        self.assertIs(result["coverageComplete"], False)
        return result

    def test_corner_end_caps_and_rotated_leg(self):
        self.assertEqual(veto._gap(self.leg, [1, 66, -1.75]), 0.)
        self.assertAlmostEqual(veto._gap(self.leg, [-4, 0, 8.75]), 5.)
        diagonal = dict(startXYZ=[0, 0, 0], endXYZ=[3, 3, 4])
        self.assertAlmostEqual(veto._gap(diagonal, [3.9, 0, .2]), 2.)

    def test_old_low_level_contact_at_boundary_on_second_leg_still_vetoes(self):
        self.select(self.unit)
        result = self.review()
        self.assertEqual(result["status"], "historical-hostile-veto")
        self.assertEqual(result["hostileSightings"], 1)
        row = result["nearest"]
        self.assertEqual((row["level"], row["leg"], row["gapXZ"]), (1, 2, .5))
        self.assertEqual(row["wireSha256"], self.f.rows[0][1]["sha"])
        self.assertGreater(row["secondsSinceScanStart"], 86400)
        self.assertEqual(row["secondsBehindLatestLuaInBracket"], 1.)
        self.assertEqual(self.review(.49)["status"], "inconclusive")

    def test_empty_selection_or_friendly_never_clears(self):
        self.assertIsNone(self.review()["nearest"])
        self.select(dict(self.unit, relation="friendly"))
        self.assertEqual(self.review(100)["status"], "inconclusive")

    def test_invalid_selection_or_measurement_rejected(self):
        for change in (dict(radius=True), dict(coordX=None), dict(level=False),
                       dict(id="u035400012FA2D207")):
            self.select(dict(self.unit, **change))
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.review()
        self.select(self.unit, uid="u800000006A046528")
        with self.assertRaisesRegex(ValueError, "ambiguous selected target"):
            self.review()

    def test_invalid_time_or_buffer_rejected(self):
        for value in (-1, True, float("nan"), float("inf")):
            with self.assertRaises(ValueError):
                self.review(value)
        self.now = datetime(2026, 11, 20, tzinfo=timezone.utc)
        with self.assertRaisesRegex(ValueError, "future"):
            self.review()

    def test_pinned_course_summary_and_wire_required(self):
        old = veto.load(self.f.summary)[1]
        self.select(self.unit)
        with self.assertRaisesRegex(ValueError, "sha-mismatch"):
            self.review(pin=old)
        self.f.edit_wire(1, 2, lambda x: x["target"].update(coordX=99), repin=False)
        with self.assertRaisesRegex(ValueError, "wire-source-sha-mismatch"):
            self.review()
        self.course.write_bytes(self.course.read_bytes()+b" ")
        with self.assertRaisesRegex(ValueError, "source-sha-mismatch"):
            self.review()


class RetainedCourseTests(unittest.TestCase):
    def test_archived_sensitivity_on_both_pinned_courses(self):
        root = fixture.ROOT/"artifacts/patch-recovery/patch-20261219-01"
        if not (root/"navigation-live-02/ready-01/summary.json").is_file():
            self.skipTest("Ignored LEGION brackets unavailable")
        for course in ("straight", "turn"):
            result = veto.review(root, course, 25, now=datetime(2027, 1, 1, tzinfo=timezone.utc))
            self.assertEqual(result["hostileSightings"], 115)
            self.assertEqual(result["inBufferSightings"], 7)
            self.assertAlmostEqual(result["nearest"]["gapXZ"], 24.697201798)
            self.assertTrue(result["STOP"])
            self.assertFalse(result["executionEligible"])
