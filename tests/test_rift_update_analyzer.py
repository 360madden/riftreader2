r"""Focused black-box tests for the standalone .NET 10 RIFT update analyzer.

Run after building the helper:
    python -m unittest tests.test_rift_update_analyzer -v
"""
import json
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import unittest


REPO = Path(__file__).resolve().parents[1]
DLL = REPO / "tools" / "RiftUpdateAnalyzer" / "bin" / "Release" / "net10.0" / "RiftUpdateAnalyzer.dll"


class UpdateAnalyzerTests(unittest.TestCase):
    def setUp(self):
        self.work = tempfile.TemporaryDirectory()
        self.addCleanup(self.work.cleanup)
        self.root = Path(self.work.name)
        self.hostname = socket.gethostname()

    def run_cli(self, *args, expected=0):
        self.assertTrue(DLL.is_file(), f"Build missing: {DLL}")
        completed = subprocess.run(
            [os.environ.get("RIFTREADER2_DOTNET") or "dotnet", str(DLL), *map(str, args)],
            capture_output=True,
            text=True,
            timeout=40,
            check=False,
        )
        self.assertEqual(
            completed.returncode, expected,
            f"exit {completed.returncode} != {expected}\nstdout={completed.stdout}\nstderr={completed.stderr}",
        )
        return completed

    def write(self, path, content):
        path = self.root / path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def capture(self, name, *sources, max_files=None, max_bytes=None, expected=0):
        manifest = self.root / f"{name}.json"
        args = ["capture", "--expected-host", self.hostname]
        for group, path in sources:
            args.extend(["--source", f"{group}={path}"])
        args.extend(["--out", manifest])
        if max_files is not None:
            args.extend(["--max-files", str(max_files)])
        if max_bytes is not None:
            args.extend(["--max-bytes", str(max_bytes)])
        self.run_cli(*args, expected=expected)
        return manifest

    def compare(self, before, after, name="comparison", expected=0):
        output = self.root / f"{name}.json"
        self.run_cli("compare", "--before", before, "--after", after, "--out", output, expected=expected)
        return json.loads(output.read_text(encoding="utf-8"))

    def test_identical_content_has_zero_differences(self):
        root = self.write("source/config.json", '{"same":true}')
        before = self.capture("before", ("saved", root.parent))
        after = self.capture("after", ("saved", root.parent))
        result = self.compare(before, after)
        self.assertEqual(result["Deltas"], [])
        self.assertFalse(result["RuntimeRequalificationRequired"])

    def test_changed_added_removed_and_unchanged(self):
        source = self.root / "source"
        self.write("source/stable.txt", "stable")
        changed = self.write("source/change.txt", "old")
        removed = self.write("source/remove.txt", "gone")
        before = self.capture("before", ("saved", source))
        changed.write_text("new", encoding="utf-8")
        removed.unlink()
        self.write("source/add.txt", "added")
        after = self.capture("after", ("saved", source))
        result = self.compare(before, after, expected=1)
        self.assertEqual(
            {d["Key"]: d["Kind"] for d in result["Deltas"]},
            {"saved/change.txt": "modified", "saved/remove.txt": "removed", "saved/add.txt": "added"},
        )
        self.assertTrue(result["RuntimeRequalificationRequired"])

    def test_relocated_root_uses_stable_logical_paths(self):
        one = self.write("pre/saved/route.txt", "identical")
        two = self.write("post/saved/route.txt", "identical")
        before = self.capture("before", ("saved", one.parent))
        after = self.capture("after", ("saved", two.parent))
        self.assertEqual(self.compare(before, after)["Deltas"], [])

    def test_rejects_duplicate_groups_traversal_and_wrong_host(self):
        src = self.write("source/ok.txt", "x")
        self.run_cli(
            "capture", "--expected-host", self.hostname,
            "--source", f"saved={src.parent}", "--source", f"SAVED={src.parent}",
            "--out", self.root / "duplicates.json", expected=2,
        )
        self.run_cli(
            "capture", "--expected-host", self.hostname,
            "--source", f"saved={src.parent / '..' / 'source'}",
            "--out", self.root / "traversal.json", expected=2,
        )
        self.run_cli(
            "capture", "--expected-host", "NOT-THIS-HOST",
            "--source", f"saved={src.parent}",
            "--out", self.root / "wronghost.json", expected=3,
        )

    def test_rejects_tampered_hash_and_duplicate_manifest_key(self):
        src = self.write("source/data.txt", "data")
        before = self.capture("before", ("saved", src.parent))
        snapshot = json.loads(before.read_text(encoding="utf-8"))
        snapshot["Files"]["saved/data.txt"]["Sha256"] = "not-a-sha256"
        corrupted = self.root / "corrupt.json"
        corrupted.write_text(json.dumps(snapshot), encoding="utf-8")
        self.run_cli(
            "compare", "--before", corrupted, "--after", before,
            "--out", self.root / "badcompare.json", expected=3,
        )
        text = before.read_text(encoding="utf-8")
        item = json.dumps(snapshot["Files"]["saved/data.txt"])
        # The duplicate-key guard must not silently let a JSON parser overwrite facts.
        duplicate = text.replace('"Files": {', '"Files": {"saved/data.txt": ' + item + ",", 1)
        duplicated = self.root / "duplicated.json"
        duplicated.write_text(duplicate, encoding="utf-8")
        self.run_cli(
            "compare", "--before", duplicated, "--after", before,
            "--out", self.root / "dupcompare.json", expected=3,
        )

    def test_incompatible_source_coverage_is_not_unchanged(self):
        one = self.root / "one"
        two = self.root / "two"
        one.mkdir()
        two.mkdir()
        before = self.capture("before", ("first", one))
        after = self.capture("after", ("different", two))
        output = self.root / "mismatch.json"
        result = self.run_cli("compare", "--before", before, "--after", after,
                              "--out", output, expected=3)
        self.assertIn("source coverage mismatch", result.stderr)
        self.assertFalse(output.exists())

        file_source = self.write("file.txt", "content")
        after = self.capture("other-kind", ("first", file_source))
        self.run_cli("compare", "--before", before, "--after", after,
                     "--out", output, expected=3)
        self.assertFalse(output.exists())

    def test_missing_empty_source_is_a_change_even_without_file_deltas(self):
        source = self.root / "source"
        source.mkdir()
        before = self.capture("before", ("addon-example", source))
        snapshot = json.loads(before.read_text(encoding="utf-8"))
        snapshot["Sources"][0]["Status"] = "missing"
        after = self.write("after.json", json.dumps(snapshot))
        result = self.compare(before, after, expected=1)
        self.assertEqual(result["Deltas"], [])
        self.assertTrue(result["SourceCoverageChanged"])
        self.assertTrue(result["RuntimeRequalificationRequired"])
        self.assertFalse(result["GameExecutableObserved"])
        self.assertFalse(result["GameExecutableChanged"])
        report = self.root / "coverage.md"
        self.run_cli("report", "--comparison", self.root / "comparison.json",
                     "--out", report, expected=1)
        self.assertIn("Source presence changed:** YES", report.read_text(encoding="utf-8"))
        self.assertIn("Executable changed:** NOT COVERED", report.read_text(encoding="utf-8"))

    def test_case_insensitive_logical_keys_and_executable_lookup(self):
        one = self.write("before/RIFT_X64.EXE", "same")
        two = self.write("after/rift_x64.exe", "same")
        before = self.capture("before", ("GAME", one))
        after = self.capture("after", ("game", two))
        result = self.compare(before, after)
        self.assertEqual(result["Deltas"], [])
        self.assertEqual(result["UnchangedFiles"], 1)
        self.assertTrue(result["GameExecutableObserved"])
        self.assertFalse(result["GameExecutableChanged"])

    def test_rejects_invalid_source_facts_and_null_hashes(self):
        src = self.write("source/data.txt", "data")
        before = self.capture("before", ("saved", src.parent))
        for label, edit in (
            ("unknown-group", lambda doc: doc["Sources"][0].update(Group="other")),
            ("duplicate-group", lambda doc: doc["Sources"].append(dict(doc["Sources"][0], Group="SAVED"))),
            ("missing-source-with-file", lambda doc: doc["Sources"][0].update(Status="missing")),
            ("bad-source-kind", lambda doc: doc["Sources"][0].update(Kind="unknown")),
            ("null-hash", lambda doc: doc["Files"]["saved/data.txt"].update(Sha256=None)),
            ("missing-sources", lambda doc: doc.pop("Sources")),
            ("no-file-fact", lambda doc: (doc["Sources"][0].update(Kind="file"), doc["Files"].clear())),
        ):
            with self.subTest(label=label):
                snapshot = json.loads(before.read_text(encoding="utf-8"))
                edit(snapshot)
                invalid = self.write(f"{label}.json", json.dumps(snapshot))
                out = self.root / f"{label}-result.json"
                self.run_cli("compare", "--before", invalid, "--after", before,
                             "--out", out, expected=3)
                self.assertFalse(out.exists())

    def test_single_file_snapshot_must_match_recorded_origin(self):
        source = self.write("game/other.bin", "same")
        before = self.capture("before", ("game", source))
        original = json.loads(before.read_text(encoding="utf-8"))
        fact = original["Files"]["game/other.bin"]
        for label, key in (("false-exe", "game/rift_x64.exe"),
                           ("nested", "game/sub/other.bin")):
            with self.subTest(label=label):
                doc = dict(original, Files={key: fact})
                invalid = self.write(f"{label}.json", json.dumps(doc))
                out = self.root / f"{label}-result.json"
                # Comparing a malformed snapshot with itself would otherwise
                # silently produce an unchanged result with invented coverage.
                self.run_cli("compare", "--before", invalid, "--after", invalid,
                             "--out", out, expected=3)
                self.assertFalse(out.exists())

    def test_rejects_nested_case_insensitive_duplicate_json_properties(self):
        src = self.write("source/data.txt", "data")
        before = self.capture("before", ("saved", src.parent))
        original = before.read_text(encoding="utf-8")
        duplicate = original.replace('"Bytes": 4,', '"Bytes": 4, "bytes": 5,', 1)
        self.assertNotEqual(original, duplicate)
        invalid = self.write("duplicate-nested.json", duplicate)
        out = self.root / "duplicate-nested-result.json"
        self.run_cli("compare", "--before", invalid, "--after", before,
                     "--out", out, expected=3)
        self.assertFalse(out.exists())

    def test_scan_limits_fail_closed(self):
        source = self.root / "source"
        self.write("source/a.txt", "1234")
        self.write("source/b.txt", "5678")
        self.capture("too-many", ("saved", source), max_files=1, expected=3)
        self.capture("too-big", ("saved", source), max_bytes=3, expected=3)

    def test_data_only_detection_and_executable_change(self):
        exe = self.write("before/game/rift_x64.exe", "same-binary")
        addon = self.write("before/addons/tool.lua", "old")
        before = self.capture("before", ("game", exe), ("addon-tool", addon.parent))
        postexe = self.write("after/game/rift_x64.exe", "same-binary")
        postaddon = self.write("after/addons/tool.lua", "new")
        after = self.capture("after", ("game", postexe), ("addon-tool", postaddon.parent))
        result = self.compare(before, after, "data-only", expected=1)
        self.assertFalse(result["GameExecutableChanged"])
        self.assertTrue(result["DataOnlyChangePossible"])
        self.run_cli("report", "--comparison", self.root / "data-only.json",
                     "--out", self.root / "data-only.md", expected=1)
        postexe.write_text("different-binary", encoding="utf-8")
        changedexe = self.capture("changedexe", ("game", postexe), ("addon-tool", postaddon.parent))
        result = self.compare(before, changedexe, "binary-change", expected=1)
        self.assertTrue(result["GameExecutableChanged"])
        self.assertFalse(result["DataOnlyChangePossible"])

    def test_report_rejects_incomplete_or_contradictory_evidence_without_writing(self):
        exe = self.write("game/rift_x64.exe", "old")
        before = self.capture("before", ("game", exe))
        exe.write_text("new", encoding="utf-8")
        after = self.capture("after", ("game", exe))
        comparison = self.compare(before, after, expected=1)
        self.run_cli("report", "--comparison", self.root / "comparison.json",
                     "--out", self.root / "valid.md", expected=1)
        for label, edit in (
            ("empty", lambda c: c.clear()),
            ("schema", lambda c: c.pop("SchemaVersion")),
            ("count", lambda c: c.pop("UnchangedFiles")),
            ("missing-deltas", lambda c: c.pop("Deltas")),
            ("null-source-list", lambda c: c.update(BeforeSources=None)),
            ("null-source", lambda c: c.update(AfterSources=[None])),
            ("host", lambda c: c.update(AfterMachine="foreign-" + self.hostname)),
            ("coverage", lambda c: c.update(SourceCoverageChanged=True)),
            ("wrong-count", lambda c: c.update(BeforeFiles=2)),
            ("negative", lambda c: c.update(UnchangedFiles=-1)),
            ("empty-single-file", lambda c: c.update(Deltas=[], BeforeFiles=0, AfterFiles=0,
                                                    GameExecutableChanged=False, GameExecutableObserved=False,
                                                    RuntimeRequalificationRequired=False)),
            ("null-delta", lambda c: c.update(Deltas=[None])),
            ("bad-path", lambda c: c["Deltas"][0].update(Key="game/../x")),
            ("bad-hash", lambda c: c["Deltas"][0]["Before"].update(Sha256="x")),
            ("missing-size", lambda c: c["Deltas"][0]["After"].pop("Bytes")),
            ("missing-fact", lambda c: c["Deltas"][0].update(After=None)),
            ("identical", lambda c: c["Deltas"][0].update(After=c["Deltas"][0]["Before"])),
            ("exe", lambda c: c.update(GameExecutableChanged=False)),
            ("unobserved", lambda c: c.update(GameExecutableObserved=False)),
            ("data-only", lambda c: c.update(DataOnlyChangePossible=True)),
            ("requalification", lambda c: c.update(RuntimeRequalificationRequired=False)),
        ):
            with self.subTest(label=label):
                doc = json.loads(json.dumps(comparison))
                edit(doc)
                bad = self.write(f"broken-{label}.json", json.dumps(doc))
                report = self.root / f"broken-{label}.md"
                result = self.run_cli("report", "--comparison", bad, "--out", report, expected=3)
                self.assertIn("FAILED:", result.stderr)
                self.assertFalse(report.exists())

    def test_report_checks_single_file_coverage_and_allows_renaming(self):
        old = self.write("left/a.bin", "same")
        new = self.write("right/b.bin", "same")
        saved = self.write("stable/file", "other")
        before = self.capture("before", ("game", old), ("saved", saved))
        after = self.capture("after", ("game", new), ("saved", saved))
        result = self.compare(before, after, expected=1)
        self.run_cli("report", "--comparison", self.root / "comparison.json",
                     "--out", self.root / "rename.md", expected=1)
        result.update(GameExecutableObserved=True, DataOnlyChangePossible=True)
        invalid = self.write("false-coverage.json", json.dumps(result))
        self.run_cli("report", "--comparison", invalid, "--out", self.root / "bad.md", expected=3)

    def test_report_distinguishes_empty_directory_loss_from_changed_files(self):
        exe = self.write("game/rift_x64.exe", "stable")
        empty = self.root / "empty"
        empty.mkdir()
        before = self.capture("before", ("game", exe), ("addon", empty))
        doc = json.loads(before.read_text(encoding="utf-8"))
        doc["Sources"][1]["Status"] = "missing"
        after = self.write("after.json", json.dumps(doc))
        self.compare(before, after, expected=1)
        out = self.root / "coverage.md"
        self.run_cli("report", "--comparison", self.root / "comparison.json", "--out", out, expected=1)
        report = out.read_text(encoding="utf-8")
        self.assertIn("Source presence changed:** YES", report)
        self.assertIn("Other selected files changed while executable stayed identical:** NO", report)

    def test_report_legacy_coverage_never_claims_unchanged_executable(self):
        source = self.write("source/file.txt", "same")
        before = self.capture("before", ("saved", source.parent))
        comparison = self.compare(before, before)
        comparison.pop("GameExecutableObserved")
        legacy = self.write("legacy.json", json.dumps(comparison))
        out = self.root / "legacy.md"
        self.run_cli("report", "--comparison", legacy, "--out", out)
        self.assertIn("Executable changed:** NOT COVERED", out.read_text(encoding="utf-8"))
        comparison.update(GameExecutableObserved=True)
        invalid = self.write("impossible.json", json.dumps(comparison))
        self.run_cli("report", "--comparison", invalid, "--out", self.root / "bad.md", expected=3)

    def test_end_to_end_run_generates_four_artifacts(self):
        baseline = self.root / "prepatch"
        self.write("prepatch/game/rift_x64.exe", "game")
        self.write("prepatch/interface-saved/options.lua", "saved")
        self.write("prepatch/interface-addons/RiftReader2/main.lua", "addon-old")
        self.write("prepatch/waypoint-routes/route.json", "{}")
        game = self.write("live/rift_x64.exe", "game")
        iface = self.root / "Rift" / "Interface"
        self.write("Rift/Interface/Saved/options.lua", "saved")
        self.write("Rift/Interface/AddOns/RiftReader2/main.lua", "addon-new")
        routes = self.root / "routes"
        self.write("routes/route.json", "{}")
        out = self.root / "report"
        self.run_cli(
            "run", "--expected-host", self.hostname,
            "--baseline-dir", baseline,
            "--game-exe", game, "--interface-dir", iface,
            "--routes-dir", routes, "--out-dir", out, expected=1,
        )
        self.assertEqual(
            {p.name for p in out.iterdir()},
            {"before.json", "after.json", "changes.json", "REPORT.md"},
        )
        result = json.loads((out / "changes.json").read_text(encoding="utf-8"))
        self.assertEqual([(d["Key"], d["Kind"]) for d in result["Deltas"]],
                         [("addon-RiftReader2/main.lua", "modified")])
        self.assertIn("Selected sources and coverage", (out / "REPORT.md").read_text(encoding="utf-8"))
        self.run_cli(
            "run", "--expected-host", self.hostname,
            "--baseline-dir", baseline,
            "--game-exe", game, "--interface-dir", iface,
            "--routes-dir", routes, "--out-dir", out, expected=3,
        )


if __name__ == "__main__":
    unittest.main()
