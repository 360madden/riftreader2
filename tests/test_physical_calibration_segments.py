"""Offline endpoint and provenance checks using only synthetic calibration data."""

import contextlib
from datetime import datetime, timedelta, timezone
import io
import json
import shutil
import struct
import unittest

from scripts import physical_calibration_segments as segments
from scripts import physical_move_basis as basis
from scripts import prepare_physical_move_calibration as preflight
from tests import test_physical_move_basis as fixtures


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path, document):
    path.write_text(json.dumps(document), encoding="utf-8")


def move_burst(path, position, start):
    doc = read(path)
    for i, row in enumerate(doc["observations"]):
        offset = start + timedelta(milliseconds=25 * i)
        row.update(startedAtUtc=offset.isoformat(), completedAtUtc=(offset + timedelta(milliseconds=1)).isoformat(),
                   entityPositionCandidate=dict(zip("xyz", position)),
                   entityPositionRawBits=[struct.unpack("<I", struct.pack("<f", v))[0] for v in position])
    doc["observation"] = doc["observations"][-1]
    write(path, doc)


class CalibrationSegmentTests(unittest.TestCase):
    def setUp(self):
        source = fixtures.PhysicalMoveBasisTests()
        source.setUp()
        self.addCleanup(source.doCleanups)
        self.folder = folder = source.calibration_folder()
        for trial in (source.turn_trial("a", 5, -90, -55), source.turn_trial("d", 7, -55, -90)):
            for path in trial:
                shutil.copyfile(path, folder / path.name)
        anchor = folder / "a-before.json"
        x, y, z = segments.settled_facing(anchor)["position"]
        point = [x + 1, y, z]
        stamp = datetime(2026, 11, 11, 14, 50, tzinfo=timezone.utc)
        facing = folder / preflight.FACING
        shutil.copyfile(anchor, facing)
        move_burst(facing, point, stamp - timedelta(seconds=2))
        summary = read(folder / preflight.SUMMARY)
        summary["baseline"] = preflight.baseline(facing, summary["target"])
        write(folder / preflight.SUMMARY, summary)
        for key in basis.KEYS:
            path = folder / f"{key}.json"
            pulse = read(path)
            xyz = pulse["xyzFeedback"]
            for part, offset in (("before", -300), ("after", 900)):
                if part == "after":
                    point = [v + xyz["deltaXYZ"][axis] for axis, v in zip("xyz", point)]
                xyz[part + "XYZ"].update(zip("xyz", point))
                burst = folder / f"{key}-{part}.json"
                shutil.copyfile(anchor, burst)
                move_burst(burst, point, stamp + timedelta(milliseconds=offset))
            write(path, pulse)
            stamp += timedelta(seconds=2)
        basis.calibration_bundle(folder)

    def test_verified_endpoints_are_directed_observations_only(self):
        report = segments.analyze(self.folder)
        self.assertEqual(list(report["segments"]), list("wsqe"))
        self.assertEqual(report["identity"]["unitKey"], "42")
        w, s = report["segments"]["w"], report["segments"]["s"]
        self.assertEqual(w["endXYZ"], s["startXYZ"])
        self.assertEqual(w["distanceXZ"], 2)
        self.assertAlmostEqual(w["directionErrorDegrees"], 0, places=4)
        self.assertEqual(report["turns"]["d"]["distanceXZ"], 0)
        self.assertAlmostEqual(report["turns"]["a"]["turnDegrees"], 35, places=4)
        for name in ("movementEligible", "navigationEligible", "clearanceVerified", "inputSent"):
            self.assertFalse(report[name])
        for sha in w["sourceHashes"].values():
            self.assertRegex(sha, r"^[0-9A-F]{64}$")

    def test_external_burst_must_match_pinned_xyz(self):
        path = self.folder / "q-after.json"
        pose = segments.settled_facing(path)
        x, y, z = pose["position"]
        move_burst(path, [x + .05, y, z], pose["start"][0])
        with self.assertRaisesRegex(ValueError, "xyz-endpoint-mismatch"):
            segments.analyze(self.folder)

    def test_swapped_or_stale_bursts_are_blocked(self):
        shutil.copyfile(self.folder / "w-before.json", self.folder / "s-before.json")
        with self.assertRaisesRegex(ValueError, "out-of-order"):
            segments.analyze(self.folder)

    def test_missing_burst_and_modified_receipt_are_blocked(self):
        path = self.folder / "q-before.json"
        path.unlink()
        with self.assertRaises(ValueError):
            segments.analyze(self.folder)
        shutil.copyfile(self.folder / "s-after.json", path)
        with (self.folder / "e.json").open("ab") as stream:
            stream.write(b" ")
        with self.assertRaisesRegex(ValueError, "bundle-basis-mismatch"):
            segments.analyze(self.folder)

    def test_cli_never_replaces_an_existing_report(self):
        path = self.folder / "segments.json"
        args = ["--bundle", str(self.folder), "--out", str(path)]
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(segments.main(args), 0)
            self.assertEqual(read(path), segments.analyze(self.folder))
            path.write_text("keep", encoding="utf-8")
            self.assertEqual(segments.main(args), 2)
            self.assertEqual(path.read_text(encoding="utf-8"), "keep")
