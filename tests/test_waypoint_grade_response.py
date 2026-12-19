"""Synthetic receipts on one incline for the numerical W trace replay."""
from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scripts import waypoint_grade_response as grade
from tests.test_physical_pulse_response import pulse


def later(doc):
    return json.loads(json.dumps(doc).replace("14:54:05.", "14:54:06."))


def extra(sample, ms, **changes):
    row = dict(sample, startedAtUtc=f"2026-11-11T14:54:05.{ms}Z",
               completedAtUtc=f"2026-11-11T14:54:05.{ms+1}Z")
    row.update(changes)
    return row


class GradeResponseTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.mesh = self.root / "terrain.obj"
        self.mesh.write_text("v 0 2.44 10\nv 20 3.44 10\nv 10 2.94 30\nf 1 2 3\n", encoding="ascii")
        self.digest = hashlib.sha256(self.mesh.read_bytes()).hexdigest()

    def save(self, doc, name="pulse.json"):
        path = self.root / name
        path.write_text(json.dumps(doc), encoding="utf-8")
        return path

    def run_replay(self, *paths):
        return grade.review(self.mesh, self.digest, paths)

    def test_grade_lift_and_repeated_windows(self):
        doc = pulse()
        rows = doc["xyzTrace"]["samples"]
        held, first = rows
        rows[1:1] = [extra(held, 262), extra(held, 268, x=9.6)]
        rows.extend([extra(first, 320), extra(first, 340, x=9.47), extra(first, 360, x=9.47),
                     extra(first, 390, x=9.5)])
        path = self.save(doc)
        report = self.run_replay(path)
        self.assertEqual(report["meshSha256"], self.digest.upper())
        self.assertTrue(report["STOP"])
        for k in ["inputSent", "worldCollisionVerified", "navigationQualified", "executionEligible"]:
            self.assertIs(report[k], False)
        r, = report["pulses"]
        self.assertEqual(r["source"]["sha256"], hashlib.sha256(path.read_bytes()).hexdigest().upper())
        self.assertEqual(r["direction"], "downhill")
        self.assertAlmostEqual(r["grade"], -.05)
        lift = (math.hypot(1, .05)-1)/2
        h = r["heldIntermediate"]
        self.assertEqual((h["reads"], h["distinctXYZ"]), (3, 2))
        self.assertAlmostEqual(h["slopeLiftY"]["mean"], lift)
        self.assertAlmostEqual(h["offsetOnlyResidualY"]["mean"], .0175)
        self.assertAlmostEqual(h["residualY"]["mean"], .0175-lift)
        self.assertAlmostEqual(r["lastHeldToFirstSettlingAlong"], .05)
        self.assertAlmostEqual(r["firstSettlingToEndpointAlong"], .05)
        self.assertAlmostEqual(r["maxXZChangeAfterFirstSettling"], .08)
        self.assertAlmostEqual(r["firstSettlingBeyondEndpointAlong"], 0.)
        self.assertAlmostEqual(r["laterSettlingBeyondEndpointAlong"], .03)
        self.assertAlmostEqual(r["firstSettlingMinusAfterResidualY"], -.0025)
        self.assertAlmostEqual(r["laterSettlingMinusAfterResidualY"]["maximum"], .0015)
        self.assertEqual(r["laterSettlingMinusAfterResidualY"]["count"], 3)
        self.assertAlmostEqual(r["firstSettlingResidualY"], .0225-lift)
        self.assertEqual(r["laterSettlingChanged"]["distinctXYZ"], 2)
        self.assertEqual(r["phaseReads"]["settling"], 5)
        self.assertFalse(r["allDisksWithinReference"])

    def test_equal_weight_per_pulse_and_direction(self):
        first = pulse()
        second = pulse()
        rows = second["xyzTrace"]["samples"]
        rows.insert(1, extra(rows[0], 275, x=9.6))
        third = pulse()
        third["xyzFeedback"]["afterXYZ"]["x"] = 10.5
        third["xyzFeedback"]["deltaXYZ"]["x"] = .5
        for r in third["xyzTrace"]["samples"]:
            r["x"] = 20-r["x"]
        third = json.loads(json.dumps(third).replace("14:54:05.", "14:54:07."))
        report = self.run_replay(self.save(first), self.save(later(second), "second.json"),
                                 self.save(third, "third.json"))
        groups = report["byDirection"]
        self.assertEqual(groups["uphill"]["pulseCount"], 1)
        self.assertEqual(groups["downhill"]["pulseCount"], 2)
        self.assertIsNone(groups["downhill"]["laterSettlingChangedPulseMeanY"])
        mean = groups["downhill"]["heldIntermediatePulseMeanY"]
        self.assertEqual(mean["count"], 2)
        self.assertAlmostEqual(mean["mean"], .01625 - (math.hypot(1, .05)-1)/2)
        self.assertLess(groups["uphill"]["heldIntermediatePulseMeanY"]["mean"], 0.)

    def test_source_and_trace_validation(self):
        path = self.save(pulse())
        with self.assertRaises(ValueError):
            grade.review(self.mesh, "0"*64, [path])
        with self.assertRaisesRegex(ValueError, "overlap"):
            self.run_replay(path, path)
        doc = later(pulse())
        doc["processId"] += 1
        with self.assertRaisesRegex(ValueError, "process"):
            self.run_replay(path, self.save(doc, "changed.json"))
        for change in [dict(unitKey="13"), dict(phase="settling")]:
            doc = pulse()
            doc["xyzTrace"]["samples"][0].update(change)
            with self.assertRaises(ValueError):
                self.run_replay(self.save(doc))
        doc = pulse()
        doc["keys"] = ["s"]
        for event in doc["keyHoldWindows"] + doc["keySendEvents"]:
            event["key"] = "s"
        with self.assertRaisesRegex(ValueError, "W pulses"):
            self.run_replay(self.save(doc))

    def test_only_repeated_held_frames_are_uninformative(self):
        doc = pulse()
        doc["xyzTrace"]["samples"][0].update(x=10., z=20.)
        report = self.run_replay(self.save(doc))
        self.assertIsNone(report["byDirection"]["downhill"]["heldIntermediatePulseMeanY"])
        self.assertEqual(report["pulses"][0]["phaseReads"]["held"], 1)
        self.assertTrue(report["STOP"])

    def test_cli_and_incomplete_trace(self):
        path = self.save(pulse())
        args = [str(self.mesh), "--mesh-sha256", self.digest, "--pulse", str(path)]
        with redirect_stdout(io.StringIO()) as output:
            self.assertEqual(grade.main(args), 0)
        self.assertEqual(json.loads(output.getvalue())["unitKey"], "42")
        doc = pulse()
        doc["xyzTrace"]["samples"].pop()
        self.save(doc)
        with redirect_stderr(io.StringIO()):
            self.assertEqual(grade.main(args), 2)


if __name__ == "__main__":
    unittest.main()
