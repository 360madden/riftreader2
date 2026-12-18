import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from scripts import export_continuous_route as export
from scripts.waypoint_measurements import parse_projection_route


SHA = "a" * 64
PLAYER = "239816685251645959"


def native(points, *, status="arrived", release=True):
    return {"status": status, "inputSent": True, "releaseSucceeded": release,
            "desktopInputsDown": [], "playerKey": PLAYER,
            "target": {"machineName": "AMD-DESKTOP", "processId": 21672,
                       "processStartUtcTicks": 639302305454629980,
                       "executableSha256": SHA}, "path": points}


def point(x, z, second, *, y=863.0, bearing=0.0):
    return {"x": x, "y": y, "z": z, "bearing": bearing,
            "distance": 1, "observedAtUtc": f"2026-11-14T12:00:{second:02d}Z"}


class ExportContinuousRouteTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.zone = self.root / "zone.json"
        self.zone.write_text(json.dumps({"ok": True, "data": {"context": {
            "version": 1, "zoneIdCandidate": "z1234567800000001",
            "rawZoneKey": 0x12345678, "source": "zone-native.json",
            "observedAtUtc": "2026-11-14T11:59:59Z", "playerKey": PLAYER,
            "target": {"hostName": "AMD-DESKTOP", "processId": 21672,
                       "processStartUtcTicks": 639302305454629980,
                       "executableSha256": SHA}}}}), encoding="utf-8")

    def tearDown(self):
        self.temp.cleanup()

    def save(self, name, value):
        path = self.root / name
        path.write_text(json.dumps(value), encoding="utf-8")
        return path

    def test_forward_reverse_keeps_only_actual_timed_samples(self):
        forward = self.save("forward.json", {"nativeReceipt": native([
            point(0, 0, 0), point(0, 0.25, 1), point(0, 0.75, 2), point(0, 1, 3)])})
        reverse = self.save("reverse.json", native([
            point(0, 1, 4, bearing=180), point(0, 0.5, 5, bearing=180),
            point(0, 0, 6, bearing=180)]))
        document = export.export_route([forward, reverse], self.zone, spacing=.5)
        parsed = parse_projection_route(document)
        self.assertEqual("independent-point-observations", parsed["provenanceKind"])
        self.assertEqual([0, .75, 1, .5, 0], [row[2] for row in document["waypoints"]])
        self.assertEqual(["2026-11-14T12:00:00Z", "2026-11-14T12:00:02Z",
                          "2026-11-14T12:00:03Z", "2026-11-14T12:00:05Z",
                          "2026-11-14T12:00:06Z"],
                         [row["observedAtUtc"] for row in document["pointMeasurements"]])
        self.assertTrue(all(row["kind"] == "native-player-position"
                            for row in document["pointMeasurements"]))
        self.assertEqual("z1234567800000001".upper().replace("Z", "z", 1),
                         document["routeContext"]["zoneIdCandidate"])

    def test_jsonl_survival_interrupt_and_return_export_three_endpoints(self):
        interrupted = native([point(0, 0, 0), point(0, .5, 1), point(0, 1, 2)],
                             status="halted")
        interrupted.update(reason="survival-combat", survivalInterrupt=True)
        forward = self.root / "forward.jsonl"
        forward.write_text(json.dumps({"status": "progress"}) + "\n"
                           + json.dumps(interrupted) + "\n", encoding="utf-8")
        reverse = self.save("reverse.json", native([
            point(0, 1, 3, bearing=180), point(0, .5, 4, bearing=180),
            point(0, 0, 5, bearing=180)]))
        document = export.export_route(
            [forward, reverse], self.zone, endpoints_only=True)
        self.assertEqual([["Observed 1", 0, 0], ["Observed 2", 0, 1],
                          ["Observed 3", 0, 0]], document["waypoints"])
        self.assertEqual(["2026-11-14T12:00:00Z", "2026-11-14T12:00:02Z",
                          "2026-11-14T12:00:05Z"],
                         [row["observedAtUtc"] for row in document["pointMeasurements"]])

    def test_jsonl_requires_selection_and_preserves_record_order_and_source(self):
        stream = self.root / "eight.jsonl"
        legs = [native([point(i, 0, 2 * i), point(i + 1, 0, 2 * i + 1)])
                for i in range(8)]
        stream.write_text("\n\n".join(map(json.dumps, legs)), encoding="utf-8-sig")
        output = self.root / "route.json"
        options = ["--zone-context", str(self.zone), "--output", str(output)]
        with self.assertRaisesRegex(export.ExportError, "jsonl-record-selection-required"):
            export.export_route([stream], self.zone)
        self.assertEqual(2, export.main(["--receipt", str(stream), *options]))
        self.assertFalse(output.exists())
        args = []
        for index in range(1, 9):
            args.extend(["--receipt-record", str(stream), str(index)])
        end = self.save("end.json", native([point(8, 0, 16), point(9, 0, 17)]))
        self.assertEqual(0, export.main([*args, "--receipt", str(end), *options]))
        route = json.loads(output.read_text(encoding="utf-8"))
        self.assertEqual(list(range(10)), [row[1] for row in route["waypoints"]])
        measurements = route["pointMeasurements"]
        self.assertEqual([1, 1, 2, 3, 4, 5, 6, 7, 8, None],
                         [row.get("sourceRecord") for row in measurements])
        self.assertEqual(str(stream.resolve()), measurements[0]["source"])

    def test_jsonl_selection_rejects_invalid_indices_and_non_jsonl(self):
        move = native([point(0, 0, 0), point(1, 0, 1)])
        stream = self.save("single.jsonl", move)
        for index in (0, -1, 2, True, 1.0):
            with self.subTest(index=index), self.assertRaisesRegex(
                    export.ExportError, "jsonl-record-out-of-range"):
                export.export_route([(stream, index)], self.zone)
        with self.assertRaisesRegex(export.ExportError, "record-selection-requires-jsonl"):
            export.export_route([(self.save("move.json", move), 1)], self.zone)
        output = self.root / "route.json"
        self.assertEqual(2, export.main(["--receipt-record", str(stream), "0",
                                         "--zone-context", str(self.zone), "--output", str(output)]))
        self.assertFalse(output.exists())

    def test_jsonl_selection_keeps_leg_and_context_checks(self):
        first = native([point(0, 0, 0), point(1, 0, 1)])
        second = native([point(1, 0, 2), point(2, 0, 3)])
        stream = self.root / "legs.jsonl"
        for changes, reason in (({"releaseSucceeded": False}, "native-release-required"),
                                ({"pathTruncated": True}, "native-path-truncated"),
                                ({"status": "halted"}, "native-arrival"),
                                ({"playerKey": "42"}, "native-receipt-identity-mismatch")):
            stream.write_text(json.dumps(first) + "\n" + json.dumps(dict(second, **changes)),
                              encoding="utf-8")
            with self.subTest(changes=changes), self.assertRaisesRegex(export.ExportError, reason):
                export.export_route([(stream, 1), (stream, 2)], self.zone)
        with self.assertRaisesRegex(export.ExportError, "zone-context-identity-mismatch"):
            export.export_route([(stream, 2)], self.zone)
        stream.write_text(json.dumps(first) + "\n" + json.dumps(second), encoding="utf-8")
        with self.assertRaisesRegex(export.ExportError, "receipt-order-or-time-regressed"):
            export.export_route([(stream, 2), (stream, 1)], self.zone)
        with self.assertRaisesRegex(export.ExportError, "zone-context-too-far"):
            export.export_route([(stream, 2)], self.zone, maximum_zone_gap_seconds=1)

    def test_rejects_explicit_or_count_proven_loss_before_any_thinning(self):
        # The original walk went out around a loop and returned near admission.
        # A capped native receipt may retain only admission plus its final tail;
        # nearby retained endpoints cannot prove that omitted middle was walked.
        original = [point(0, 0, 0), point(0, 10, 1), point(10, 10, 2),
                    point(10, 0, 3), point(.1, 0, 4)]
        retained = [original[0], original[-1]]
        for metadata in ({"pathTruncated": True},
                         {"readCount": len(original)},
                         {"pathTruncated": False, "readCount": len(original)}):
            value = native(retained)
            value.update(metadata)
            path = self.save("missing-loop.json", value)
            for endpoints in (False, True):
                with self.subTest(metadata=metadata, endpoints=endpoints):
                    with self.assertRaisesRegex(export.ExportError,
                                                "native-path-(truncated|observations-lost)"):
                        export.export_route([path], self.zone, endpoints_only=endpoints)
                    # Candidate corroboration consumes this same unsimplified seam.
                    with self.assertRaises(export.ExportError):
                        export._samples(value, path, 0.0, endpoints)

    def test_legacy_absent_completeness_metadata_retains_existing_export(self):
        points = [point(0, 0, 0), point(0, 1, 1), point(0, 2, 2)]
        for metadata in ({}, {"pathTruncated": False}, {"readCount": 3},
                         {"pathTruncated": False, "readCount": 3}):
            value = native(points)
            value.update(metadata)
            path = self.save("legacy.json", value)
            with self.subTest(metadata=metadata):
                document = export.export_route([path], self.zone)
                self.assertEqual([row[2] for row in document["waypoints"]], [0, 1, 2])
                self.assertNotIn("pathComplete", document)
                self.assertNotIn("pathComplete", document["pointMeasurements"][0])

    def test_rejects_malformed_completeness_metadata(self):
        for metadata in ({"pathTruncated": 1}, {"pathTruncated": "false"},
                         {"pathTruncated": None}, {"readCount": True},
                         {"readCount": -1}, {"readCount": 2.0}, {"readCount": None}):
            value = native([point(0, 0, 0), point(0, 1, 1)])
            value.update(metadata)
            path = self.save("malformed.json", value)
            with self.subTest(metadata=metadata), self.assertRaises(export.ExportError):
                export.export_route([path], self.zone)

    def test_rejects_unreleased_or_nonarrival_receipt(self):
        for value in (native([point(0, 0, 0), point(0, 1, 1)], release=False),
                      native([point(0, 0, 0), point(0, 1, 1)], status="stopped"),
                      native([point(0, 0, 0), point(0, 1, 1)], status="halted")):
            path = self.save("bad.json", value)
            with self.subTest(status=value["status"]), self.assertRaises(export.ExportError):
                export.export_route([path], self.zone)

    def test_rejects_stale_or_wrong_identity_zone_context(self):
        receipt = self.save("move.json", native([point(0, 0, 0), point(0, 1, 1)]))
        zone = json.loads(self.zone.read_text(encoding="utf-8"))
        zone["data"]["context"]["playerKey"] = "42"
        self.zone.write_text(json.dumps(zone), encoding="utf-8")
        with self.assertRaisesRegex(export.ExportError, "identity-mismatch"):
            export.export_route([receipt], self.zone)

    def test_cli_writes_valid_route_and_refuses_overwrite(self):
        receipt = self.save("move.json", native([point(0, 0, 0), point(0, 1, 1)]))
        output = self.root / "route.json"
        args = ["--receipt", str(receipt), "--zone-context", str(self.zone),
                "--output", str(output)]
        self.assertEqual(0, export.main(args))
        self.assertTrue(output.is_file())
        self.assertEqual(2, export.main(args))

    def test_direct_script_help_bootstraps_repository_imports(self):
        script = Path(export.__file__).resolve()
        completed = subprocess.run(
            [sys.executable, str(script), "--help"], cwd=self.root,
            capture_output=True, text=True, timeout=10)
        self.assertEqual(0, completed.returncode, completed.stderr)
        self.assertIn("--receipt", completed.stdout)
        self.assertNotIn("ModuleNotFoundError", completed.stderr)


if __name__ == "__main__":
    unittest.main()
