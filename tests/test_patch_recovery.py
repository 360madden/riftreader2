"""File-only recovery regression tests; no game installation or processes required."""
import copy
import hashlib
import io
import json
from pathlib import Path
import socket
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts import patch_recovery as recovery


class PatchRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.host = socket.gethostname().upper()

    def save(self, name, value):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value), encoding="utf-8")
        return path, recovery.digest(path)

    def shared_cycle(self, *, changed=False, edit_first=None):
        prefix = "fixture"
        before_sha, old_exe, new_exe = "a" * 64, "b" * 64, "c" * 64
        snapshot = {"schema": "update-helper.game-files.v1", "host": self.host,
                    "root": str(self.root / "game"), "phase": "after", "complete": True,
                    "files": [{"path": "rift_x64.exe", "size": 10, "sha256": new_exe},
                              {"path": "asset.dat", "size": 20, "sha256": "e" * 64}]}
        first = copy.deepcopy(snapshot)
        if edit_first is not None:
            edit_first(first)
        _, a_sha = self.save(f"{prefix}-after-a.json", first)
        _, b_sha = self.save(f"{prefix}-after-b.json", snapshot)
        common = {"schema": "update-helper.comparison.v1", "host": self.host,
                  "root": snapshot["root"],
                  "counts": {"added": 0, "removed": 0, "modified": int(changed), "unchanged": 2}}
        _, consistency_sha = self.save(f"{prefix}-consistency.json",
            dict(common, before_manifest_sha256=a_sha, after_manifest_sha256=b_sha,
                 before_executable_sha256=new_exe, after_executable_sha256=new_exe,
                 executable_changed=False, changes=[]))
        _, changes_sha = self.save(f"{prefix}-changes.json",
            dict(common, before_manifest_sha256=before_sha, after_manifest_sha256=b_sha,
                 consistency_manifest_sha256=consistency_sha,
                 before_executable_sha256=old_exe, after_executable_sha256=new_exe))
        return prefix, before_sha, old_exe, new_exe, changes_sha

    def test_rejects_wrong_host_before_creating_output(self):
        cfg, _ = self.save("checkpoint.json", {"schemaVersion": 1, "expectedHost": "NOT-THIS-HOST"})
        with self.assertRaisesRegex(ValueError, "Wrong host"):
            recovery.recover(cfg, "fixture", root=self.root)
        self.assertFalse((self.root / "artifacts").exists())

    def test_checkpoint_admission_rejects_invalid_required_fields(self):
        checkpoint = {
            "schemaVersion": 1, "expectedHost": self.host.lower(),
            "sharedBefore": "shared.json", "rr2Before": "rr2.json",
            "archivedExe": "archive.exe", "installedAddonReceipt": "addon.json",
            "dotnet": "dotnet.exe", "sdkVersion": "10.0.302",
            "rr2BeforeSha256": "a" * 64, "sharedBeforeSha256": "b" * 64,
            "beforeExeSha256": "c" * 64, "installedAddonReceiptSha256": "D" * 64,
        }
        recovery.checkpoint_admission(checkpoint, self.host)
        cases = [
            ("schemaVersion", (True, 1.0, "1", None, 2), "Unsupported recovery checkpoint"),
            ("expectedHost", (None, False, 1, [], {}, "", "  "), "Invalid checkpoint expectedHost"),
        ]
        for key in ("sharedBefore", "rr2Before", "archivedExe", "installedAddonReceipt",
                    "dotnet", "sdkVersion"):
            cases.append((key, (None, False, "", " ", [], "abc\0def"), f"Invalid checkpoint field: {key}"))
        for key in ("rr2BeforeSha256", "sharedBeforeSha256", "beforeExeSha256",
                    "installedAddonReceiptSha256"):
            cases.append((key, (None, False, "", "g" * 64, [], "a" * 63),
                          f"Invalid checkpoint SHA-256: {key}"))
        for key, values, reason in cases:
            for value in values:
                with self.subTest(key=key, value=value):
                    cfg, _ = self.save("checkpoint.json", dict(checkpoint, **{key: value}))
                    with patch.object(recovery, "run_command") as run:
                        with self.assertRaisesRegex(ValueError, reason):
                            recovery.recover(cfg, "fixture", root=self.root)
                        run.assert_not_called()
            with self.subTest(missing=key):
                incomplete = dict(checkpoint)
                del incomplete[key]
                cfg, _ = self.save("checkpoint.json", incomplete)
                with self.assertRaisesRegex(ValueError, reason):
                    recovery.recover(cfg, "fixture", root=self.root)
        self.assertFalse((self.root / "artifacts").exists())

    def test_explicit_null_pin_is_rejected_but_unpinned_read_remains_valid(self):
        path, sha = self.save("retained.json", {"id": 900719925474099312345})
        self.assertEqual(recovery.read_json(path), ({"id": 900719925474099312345}, sha))
        self.assertEqual(recovery.read_json(path, sha.upper())[1], sha)
        with self.assertRaisesRegex(ValueError, "Invalid expected SHA-256"):
            recovery.read_json(path, None)

    def test_shared_cycle_requires_nonnull_hash_links(self):
        for key in ("consistency_manifest_sha256", "before_manifest_sha256", "after_manifest_sha256"):
            with self.subTest(key=key):
                prefix, before, old, *_ = self.shared_cycle()
                changes_path = self.root / f"{prefix}-changes.json"
                consistency_path = self.root / f"{prefix}-consistency.json"
                changes, _ = recovery.read_json(changes_path)
                consistency, _ = recovery.read_json(consistency_path)
                if key == "consistency_manifest_sha256":
                    changes[key] = None
                else:
                    consistency[key] = None
                    _, pin = self.save(consistency_path.name, consistency)
                    changes["consistency_manifest_sha256"] = pin
                self.save(changes_path.name, changes)
                with self.assertRaisesRegex(ValueError, "Invalid expected SHA-256"):
                    recovery.read_shared_cycle(self.root, prefix, before, old)

    def test_shared_verify_receipt_requires_boolean_and_matching_identity(self):
        sha = "a" * 64
        receipt = {"valid": True, "phase": "before", "exe_sha256": sha, "host": self.host}
        recovery.require_shared_verification(receipt, sha, self.host)
        for value in (False, None, 1, 1.0, "true", "false", [], {}):
            with self.subTest(valid=value):
                with self.assertRaisesRegex(ValueError, "Shared pre-patch verification failed"):
                    recovery.require_shared_verification(dict(receipt, valid=value), sha, self.host)
        for edit in ({"phase": "after"}, {"exe_sha256": "b" * 64},
                     {"host": "OTHER"}, {"host": None}, {"host": 1}):
            with self.subTest(edit=edit):
                with self.assertRaisesRegex(ValueError, "Shared pre-patch verification failed"):
                    recovery.require_shared_verification(dict(receipt, **edit), sha, self.host)
        for value in (None, [], {}, "text"):
            with self.subTest(shape=value):
                with self.assertRaisesRegex(ValueError, "Shared pre-patch verification failed"):
                    recovery.require_shared_verification(value, sha, self.host)

    def test_rejects_invalid_prefix_and_tampered_json(self):
        with self.assertRaisesRegex(ValueError, "Invalid attempt"):
            recovery.safe_prefix("../bad")
        doc, sha = self.save("pinned.json", {"a": 1})
        doc.write_text('{"a": 2}', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
            recovery.read_json(doc, sha)
        doc.write_text('{"a": 1, "a": 2}', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Duplicate JSON"):
            recovery.read_json(doc)

    def test_evidence_json_strict_numbers_and_object(self):
        path = self.root / "evidence.json"
        raw = b'\xef\xbb\xbf{"id":900719925474099312345,"value":1.25}'
        path.write_bytes(raw)
        sha = hashlib.sha256(raw).hexdigest()
        self.assertEqual(recovery.read_json(path, sha.upper()),
                         ({"id": 900719925474099312345, "value": 1.25}, sha))
        for raw in (b'{"x":NaN}', b'{"x":Infinity}', b'{"x":-Infinity}',
                    b'{"nested":[1e9999]}', b'{"nested":[-1e9999]}',
                    b'[]', b'null', b'1', b'"text"'):
            with self.subTest(raw=raw):
                path.write_bytes(raw)
                with self.assertRaises(ValueError):
                    recovery.read_json(path)

    def test_evidence_json_invalid_pin_and_decoder_recursion(self):
        path, _ = self.save("evidence.json", {})
        for pin in (True, "bad"):
            with self.subTest(pin=pin):
                with self.assertRaisesRegex(ValueError, "Invalid expected SHA-256"):
                    recovery.read_json(path, pin)
        # Exercise the exception boundary without relying on Python's
        # version-specific decoder nesting behavior.
        with patch.object(recovery.json, "loads", side_effect=RecursionError("fixture")):
            with self.assertRaisesRegex(ValueError, "nesting too deep"):
                recovery.read_json(path)

    def test_evidence_json_size_cap_and_changing_file(self):
        path, _ = self.save("evidence.json", {})
        with patch.object(recovery, "MAX_EVIDENCE_JSON_BYTES", 1):
            with patch.object(Path, "open", side_effect=AssertionError("oversized file opened")):
                with self.assertRaisesRegex(ValueError, "size limit"):
                    recovery.read_json(path)

        class Growing(io.BytesIO):
            def read(self, size=-1):
                if size != 3:
                    raise AssertionError(f"expected bounded read of 3, got {size}")
                return super().read(size)

        with patch.object(Path, "open", return_value=Growing(b"{} ")):
            with self.assertRaisesRegex(ValueError, "size changed"):
                recovery.read_json(path)
        path.write_bytes(b"{} ")
        with patch.object(Path, "open", return_value=io.BytesIO(b"{}")):
            with self.assertRaisesRegex(ValueError, "size changed"):
                recovery.read_json(path)

    def test_shared_consistency_requires_actual_integer_zero_counts(self):
        malformed = []
        for key in ("added", "removed", "modified"):
            for value in (False, 0.0, "0", None, 1):
                counts = {"added": 0, "removed": 0, "modified": 0, "unchanged": 2}
                counts[key] = value
                malformed.append(counts)
        malformed.extend([{"added": 0, "removed": 0}, [], None])
        for counts in malformed:
            with self.subTest(counts=counts):
                prefix, before, old, *_ = self.shared_cycle()
                consistency_path = self.root / f"{prefix}-consistency.json"
                changes_path = self.root / f"{prefix}-changes.json"
                consistency, _ = recovery.read_json(consistency_path)
                changes, _ = recovery.read_json(changes_path)
                consistency["counts"] = counts
                _, pin = self.save(consistency_path.name, consistency)
                changes["consistency_manifest_sha256"] = pin
                self.save(changes_path.name, changes)
                with self.assertRaisesRegex(ValueError, "snapshots disagree"):
                    recovery.read_shared_cycle(self.root, prefix, before, old)

    def test_shared_consistency_reconciles_unchanged_count(self):
        for value in (None, False, True, 2.0, "2", -1, 0, 1, 3):
            with self.subTest(value=value):
                self.assert_inconsistent_receipt(
                    lambda c: c["counts"].update(unchanged=value), "unchanged count")
        self.assert_inconsistent_receipt(
            lambda c: c["counts"].pop("unchanged"), "unchanged count")

    def assert_inconsistent_receipt(self, edit, reason):
        prefix, before, old, *_ = self.shared_cycle()
        consistency_path = self.root / f"{prefix}-consistency.json"
        changes_path = self.root / f"{prefix}-changes.json"
        consistency, _ = recovery.read_json(consistency_path)
        changes, _ = recovery.read_json(changes_path)
        edit(consistency)
        _, pin = self.save(consistency_path.name, consistency)
        changes["consistency_manifest_sha256"] = pin
        self.save(changes_path.name, changes)
        with self.assertRaisesRegex(ValueError, reason):
            recovery.read_shared_cycle(self.root, prefix, before, old)

    def test_shared_consistency_rejects_contradictory_change_list(self):
        for value in (None, {}, False, "", [{"kind": "modified", "path": "asset.dat"}]):
            with self.subTest(value=value):
                self.assert_inconsistent_receipt(
                    lambda c: c.update(changes=value), "change list")
        self.assert_inconsistent_receipt(lambda c: c.pop("changes"), "change list")

    def test_shared_consistency_rejects_contradictory_executable_facts(self):
        for key, values in (
                ("executable_changed", (True, 0, "false", None)),
                ("before_executable_sha256", (None, "b" * 64, "", True)),
                ("after_executable_sha256", (None, "b" * 64, "", True))):
            for value in values:
                with self.subTest(key=key, value=value):
                    self.assert_inconsistent_receipt(
                        lambda c: c.update({key: value}), "executable facts")
            with self.subTest(missing=key):
                self.assert_inconsistent_receipt(lambda c: c.pop(key), "executable facts")

    def test_shared_cycle_pins_and_executable_identity(self):
        prefix, before, old, new, report_sha = self.shared_cycle()
        report, sha, *_ = recovery.read_shared_cycle(self.root, prefix, before, old)
        self.assertEqual(report["after_executable_sha256"], new)
        self.assertEqual(sha, report_sha)
        with self.assertRaisesRegex(ValueError, "baseline link mismatch"):
            recovery.read_shared_cycle(self.root, prefix, "d" * 64, old)
        with self.assertRaisesRegex(ValueError, "old executable mismatch"):
            recovery.read_shared_cycle(self.root, prefix, before, "d" * 64)
        (self.root / f"{prefix}-after-b.json").write_text("{}", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
            recovery.read_shared_cycle(self.root, prefix, before, old)

    def test_unstable_shared_capture_is_refused(self):
        prefix, before, old, *_ = self.shared_cycle(changed=True)
        with self.assertRaisesRegex(ValueError, "snapshots disagree"):
            recovery.read_shared_cycle(self.root, prefix, before, old)

    def test_shared_zero_counts_do_not_override_actual_snapshot_disagreement(self):
        for edit in (
                lambda s: s["files"][1].update(sha256="f" * 64),
                lambda s: s["files"][1].update(size=21),
                lambda s: s["files"].pop()):
            with self.subTest(edit=edit):
                prefix, before, old, *_ = self.shared_cycle(edit_first=edit)
                with self.assertRaisesRegex(ValueError, "contents disagree"):
                    recovery.read_shared_cycle(self.root, prefix, before, old)

    def test_first_shared_capture_identity_and_completeness_required(self):
        for edit, reason in (
                (lambda s: s.update(host="WRONG-HOST"), "host mismatch"),
                (lambda s: s.update(root="wrong-root"), "root mismatch"),
                (lambda s: s.update(complete=False), "Incomplete"),
                (lambda s: s.update(phase="before"), "Incomplete"),
                (lambda s: s.update(schema="unsupported"), "unsupported")):
            with self.subTest(reason=reason):
                prefix, before, old, *_ = self.shared_cycle(edit_first=edit)
                with self.assertRaisesRegex(ValueError, reason):
                    recovery.read_shared_cycle(self.root, prefix, before, old)

    def test_shared_inventory_rejects_duplicate_paths_and_invalid_fingerprints(self):
        for edit, reason in (
                (lambda s: s["files"].append(copy.deepcopy(s["files"][1])),
                 "duplicate shared file path"),
                (lambda s: s["files"][1].update(size=True), "Invalid shared file fingerprint"),
                (lambda s: s["files"][1].update(size=-1), "Invalid shared file fingerprint"),
                (lambda s: s["files"][1].update(sha256="invalid"), "Invalid shared file fingerprint")):
            with self.subTest(reason=reason):
                prefix, before, old, *_ = self.shared_cycle(edit_first=edit)
                with self.assertRaisesRegex(ValueError, reason):
                    recovery.read_shared_cycle(self.root, prefix, before, old)

    def test_shared_content_comparison_ignores_order_and_mtime(self):
        def edit(s):
            s["files"].reverse()
            s["files"][0]["mtime_ns"] = 123
        prefix, before, old, *_ = self.shared_cycle(edit_first=edit)
        recovery.read_shared_cycle(self.root, prefix, before, old)

    def test_metadata_rejects_duplicate_rows_and_boolean_size(self):
        game = self.root / "game"
        game.mkdir()
        asset = game / "asset.dat"
        asset.write_bytes(b"a")
        row = {"path": asset.name, "size": 1, "mtime_ns": asset.stat().st_mtime_ns}
        recovery.check_current_metadata(game, {"files": [row]})
        with self.assertRaisesRegex(ValueError, "duplicate shared file path"):
            recovery.check_current_metadata(game, {"files": [row, row]})
        with self.assertRaisesRegex(ValueError, "Invalid shared file metadata"):
            recovery.check_current_metadata(game, {"files": [dict(row, size=True)]})

    def test_stale_data_only_metadata_is_refused(self):
        game = self.root / "game"
        game.mkdir()
        binary = game / "rift_x64.exe"
        binary.write_bytes(b"unchanged")
        asset = game / "asset.dat"
        asset.write_bytes(b"original")
        manifest = {"files": [
            {"path": p.name, "size": p.stat().st_size, "mtime_ns": p.stat().st_mtime_ns}
            for p in (binary, asset)]}
        recovery.check_current_metadata(game, manifest)
        added = game / "new.dat"
        added.write_bytes(b"new")
        with self.assertRaisesRegex(ValueError, "take a fresh shared capture"):
            recovery.check_current_metadata(game, manifest)
        added.unlink()
        asset.write_bytes(b"modified asset")
        with self.assertRaisesRegex(ValueError, "take a fresh shared capture"):
            recovery.check_current_metadata(game, manifest)

    def test_installed_addon_baseline_and_line_endings_are_distinct(self):
        backup = self.root / "backup"
        backup.mkdir()
        entries = []
        for name in sorted(recovery.ADDON_FILES):
            path = backup / name
            path.write_bytes(b"original\r\n")
            entries.append({"name": name, "present": True, "pinned": True, "offline": False,
                            "sha256": recovery.digest(path).upper()})
        receipt = {"mode": "check", "machine": self.host, "after": entries,
                   "destination": str(self.root / "installed")}
        before, sha = self.save("backup/receipt.json", receipt)
        cfg = {"installedAddonReceipt": str(before.relative_to(self.root)),
               "installedAddonReceiptSha256": sha}
        baseline, facts, _ = recovery.installed_addon_baseline(cfg, self.root, self.host)
        current, _ = self.save("artifacts/addon-sync/fixture/pc-result.json", receipt)
        result = subprocess.CompletedProcess([], 2, stdout=json.dumps({"targets": {"pc": {
            "report": str(current), "success": False, "lineEndingOnly": ["live.lua"]}}}).encode())
        comparison = recovery.compare_installed_addon(result, self.root, self.host, baseline, facts)
        self.assertEqual(comparison["status"], "unchanged")
        self.assertFalse(comparison["exactRepositoryMatch"])
        self.assertEqual(comparison["lineEndingOnlyVsRepo"], ["live.lua"])

        observed = json.loads(current.read_text(encoding="utf-8"))
        next(item for item in observed["after"] if item["name"] == "live.lua")["sha256"] = "E" * 64
        current.write_text(json.dumps(observed), encoding="utf-8")
        comparison = recovery.compare_installed_addon(result, self.root, self.host, baseline, facts)
        self.assertEqual(comparison["status"], "changed")
        self.assertEqual(comparison["changed"], ["live.lua"])

        (backup / "live.lua").write_bytes(b"corrupted")
        with self.assertRaisesRegex(ValueError, "baseline copy mismatch"):
            recovery.installed_addon_baseline(cfg, self.root, self.host)

    def test_addon_comparison_validates_flags_hashes_and_report_location(self):
        receipt = {"mode": "check", "machine": self.host,
                   "destination": str(self.root / "installed"),
                   "after": [{"name": name, "present": True, "pinned": True,
                              "offline": False, "sha256": "A" * 64}
                             for name in sorted(recovery.ADDON_FILES)]}
        facts = recovery.addon_facts(receipt, self.host)
        report, _ = self.save("artifacts/addon-sync/fixture/pc-result.json", receipt)

        def compare(current, *, path=report, success=False):
            path.write_text(json.dumps(current), encoding="utf-8")
            result = subprocess.CompletedProcess([], 2, stdout=json.dumps({
                "targets": {"pc": {"report": str(path), "success": success}}
            }).encode())
            return recovery.compare_installed_addon(result, self.root, self.host, receipt, facts)

        # Hash spelling alone must not imply a changed installed file.
        current = copy.deepcopy(receipt)
        current["after"][0]["sha256"] = "a" * 64
        self.assertEqual(compare(current)["status"], "unchanged")
        self.assertEqual(receipt["after"][0]["sha256"], "A" * 64)
        for field, value in (("pinned", "false"), ("present", 1), ("offline", "false"),
                             ("sha256", "invalid")):
            with self.subTest(field=field):
                current = copy.deepcopy(receipt)
                current["after"][0][field] = value
                self.assertEqual(compare(current)["status"], "unavailable")
        self.assertEqual(compare(receipt, success="false")["status"], "unavailable")
        escaped = report.parent / ".." / ".." / "outside.json"
        self.assertEqual(compare(receipt, path=escaped)["status"], "unavailable")

        for update, expected in (
                ({"sha256": "B" * 64}, "changed"),
                ({"present": False, "pinned": False, "sha256": None}, "changed-or-unavailable"),
                ({"offline": True, "sha256": None}, "changed-or-unavailable")):
            with self.subTest(update=update):
                current = copy.deepcopy(receipt)
                current["after"][0].update(update)
                self.assertEqual(compare(current)["status"], expected)

    def test_missing_addon_receipt_is_not_success(self):
        result = subprocess.CompletedProcess([], 2, stdout=b'{"targets":{}}')
        report = recovery.compare_installed_addon(result, self.root, self.host, {}, {})
        self.assertEqual(report["status"], "unavailable")


if __name__ == "__main__":
    unittest.main()
