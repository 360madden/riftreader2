"""Offline regressions for same-epoch physical player-context comparisons."""
from __future__ import annotations

import hashlib
import io
import json
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts import compare_physical_player_context_pair as pair


def sample():
    return {
        "schemaVersion": 1,
        "contractVersion": "native-current-player-context-candidate-sample/1",
        "status": "complete",
        "qualification": "candidate-only; changed-state, API correspondence and restart unverified",
        "observation": {
            "identity": {
                "processId": 44888, "processStartUtcTicks": 639299470183328173,
                "executablePath": r"C:\Program Files (x86)\Glyph\Games\RIFT\Live\rift_x64.exe",
                "executableSha256": pair.BUILD_SHA,
                "moduleBaseAddress": 140701863903232, "moduleSize": 63164416,
            },
            "startedAtUtc": "2026-11-11T09:25:21.2408305+00:00",
            "completedAtUtc": "2026-11-11T09:25:21.2474764+00:00",
            "unitKey": 239816685251645959, "rawLevel": 45,
            "levelStatus": "numeric-getter-and-presentation-candidate",
            "rawCombat": 0, "combatStatus": "raw-byte-candidate",
            "combatCandidate": False, "rawCalling": 1,
            "callingCandidate": "warrior", "rawFallbackKey": 0,
            "targetStatus": "raw-getter-zero-candidate",
            "targetKeyCandidate": 0, "targetUnitIdCandidate": None,
            "qualification": "candidate-only; changed-state, API correspondence and restart unverified",
        },
    }


def later():
    result = sample()
    result["observation"]["startedAtUtc"] = "2026-11-11T09:52:49.7138254+00:00"
    result["observation"]["completedAtUtc"] = "2026-11-11T09:52:49.7211019+00:00"
    return result


def target(report, key):
    report["observation"].update(rawFallbackKey=key, targetKeyCandidate=key,
                                 targetStatus="fallback-key-candidate",
                                 targetUnitIdCandidate=f"u{key:016X}")

def burst(first, second):
    result = deepcopy(second)
    result["identity"] = deepcopy(first["observation"]["identity"])
    result["contractVersion"] = "native-current-player-context-candidate-burst/1"
    result["requestedSamples"] = result["completedSamples"] = 2
    result["observations"] = [deepcopy(first["observation"]), deepcopy(second["observation"])]
    return result


def intermediate():
    result = sample()
    result["observation"]["startedAtUtc"] = "2026-11-11T09:30:00.0000000Z"
    result["observation"]["completedAtUtc"] = "2026-11-11T09:30:00.1000000Z"
    return result


class PhysicalContextPairTests(unittest.TestCase):
    def test_same_epoch_passive_self_key_stability_target_unknown(self):
        result = pair.compare(sample(), later(), "A" * 64, "B" * 64)
        self.assertTrue(result["selfKey"]["unchangedCandidate"])
        self.assertEqual(str(sample()["observation"]["unitKey"]),
                         result["selfKey"]["beforeCandidate"])
        self.assertIsNone(result["target"]["selectionChangedCandidate"])
        self.assertGreater(result["elapsedBetweenSamplesSeconds"], 1600)
        self.assertIn("candidate-only", result["qualification"])
        self.assertNotIn("entity", result)

    def test_changed_selected_target_is_candidate_only(self):
        first, second = sample(), later()
        target(first, 0x1234)
        target(second, 0x2345)
        result = pair.compare(first, second, "A" * 64, "B" * 64)
        self.assertTrue(result["selfKey"]["unchangedCandidate"])
        self.assertTrue(result["target"]["selectionChangedCandidate"])
        self.assertEqual("u0000000000001234", result["target"]["beforeIdCandidate"])

    def test_changed_self_key_is_flagged_not_relabelled_stable(self):
        second = later()
        second["observation"]["unitKey"] += 1
        result = pair.compare(sample(), second, "A" * 64, "B" * 64)
        self.assertFalse(result["selfKey"]["unchangedCandidate"])

    def test_partial_target_does_not_prove_selection_changed(self):
        second = later()
        target(second, 42)
        result = pair.compare(sample(), second, "A" * 64, "B" * 64)
        self.assertIsNone(result["target"]["selectionChangedCandidate"])

    def test_rejects_other_process_epoch_or_module(self):
        for key, new_value in (
            ("processId", 2), ("processStartUtcTicks", 777),
            ("moduleBaseAddress", 3), ("moduleSize", 1000),
            ("executableSha256", "0" * 64),
            ("executablePath", r"C:\Other\rift_x64.exe"),
        ):
            second = later()
            second["observation"]["identity"][key] = new_value
            with self.subTest(key=key), self.assertRaises(ValueError):
                pair.compare(sample(), second, "A" * 64, "B" * 64)

    def test_rejects_overlapping_or_reversed_or_non_utc(self):
        cases = (
            ("startedAtUtc", "2026-11-11T09:25:21.2408305Z"),
            ("startedAtUtc", "2026-11-11T09:25:19Z"),
            ("startedAtUtc", "2026-11-11T09:52:49"),
            ("completedAtUtc", "2026-11-11T09:20:00Z"),
        )
        for key, value in cases:
            second = later()
            second["observation"][key] = value
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                pair.compare(sample(), second, "A" * 64, "B" * 64)

    def test_rejects_cross_capture_overlap_hidden_by_last_burst_sample(self):
        # A later final observation does not make an overlapping first observation valid.
        before, during, after = sample(), intermediate(), later()
        for first, second in (
            (before, burst(before, after)),
            (burst(before, during), burst(during, after)),
        ):
            with self.subTest(before_burst="observations" in first), self.assertRaisesRegex(
                ValueError, "overlapping-or-reordered-observations"
            ):
                pair.compare(first, second, "A" * 64, "B" * 64)

    def test_rejects_inconsistent_target_and_duplicate_source(self):
        with self.assertRaisesRegex(ValueError, "reused-source"):
            pair.compare(sample(), later(), "A" * 64, "A" * 64)
        second = later()
        second["observation"]["targetUnitIdCandidate"] = "u0000000000000001"
        with self.assertRaises(ValueError):
            pair.compare(sample(), second, "A" * 64, "B" * 64)

    def test_rejects_incomplete_receipt_even_with_stale_observation(self):
        first, second = sample(), later()
        for status in ("blocked", "partial", None):
            first["status"] = status
            with self.subTest(status=status), self.assertRaisesRegex(ValueError, "incomplete-report"):
                pair.compare(first, second, "A" * 64, "B" * 64)

    def test_cannot_infer_target_selection_when_self_owner_changes(self):
        first, second = sample(), later()
        target(first, 0x1234)
        target(second, 0x2345)
        second["observation"]["unitKey"] += 1
        result = pair.compare(first, second, "A" * 64, "B" * 64)
        self.assertFalse(result["selfKey"]["unchangedCandidate"])
        self.assertIsNone(result["target"]["selectionChangedCandidate"])


    def test_detects_target_transition_inside_burst_not_visible_at_endpoints(self):
        first, middle, after = sample(), intermediate(), later()
        target(first, 0x1234)
        target(middle, 0x2345)
        target(after, 0x2345)
        result = pair.compare(burst(first, middle), after, "A" * 64, "B" * 64)
        self.assertIs(result["target"]["selectionChangedCandidate"], False)
        self.assertEqual(
            {"beforeSamples": 2, "afterSamples": 1, "adjacentPairs": 2,
             "comparableAdjacentPairsCandidate": 2, "changedAdjacentPairsCandidate": 1,
             "unavailableOrUnqualifiedPairs": 0, "differentSelfOwnerPairs": 0},
            result["targetSequenceCandidate"])
        self.assertIn("candidate-only", result["qualification"])

    def test_burst_unknown_target_never_fabricates_change(self):
        first, middle, after = sample(), intermediate(), later()
        target(middle, 0x2345)
        target(after, 0x2345)
        result = pair.compare(burst(first, middle), after, "A" * 64, "B" * 64)
        summary = result["targetSequenceCandidate"]
        self.assertEqual(1, summary["comparableAdjacentPairsCandidate"])
        self.assertEqual(0, summary["changedAdjacentPairsCandidate"])
        self.assertEqual(1, summary["unavailableOrUnqualifiedPairs"])

    def test_burst_cross_owner_pair_not_counted_as_selection_change(self):
        first, middle, after = sample(), intermediate(), later()
        target(first, 0x1234)
        target(middle, 0x2345)
        target(after, 0x3456)
        after["observation"]["unitKey"] += 1
        result = pair.compare(burst(first, middle), after, "A" * 64, "B" * 64)
        summary = result["targetSequenceCandidate"]
        self.assertFalse(result["selfKey"]["unchangedCandidate"])
        self.assertIsNone(result["target"]["selectionChangedCandidate"])
        self.assertEqual(1, summary["comparableAdjacentPairsCandidate"])
        self.assertEqual(1, summary["changedAdjacentPairsCandidate"])
        self.assertEqual(1, summary["differentSelfOwnerPairs"])

    def test_rejects_inconsistent_or_reordered_burst(self):
        for change in ("wrong-count", "different-owner", "reversed-times", "wrong-identity"):
            first, middle = sample(), intermediate()
            report = burst(first, middle)
            if change == "wrong-count":
                report["completedSamples"] = 1
            elif change == "different-owner":
                report["observations"][0]["unitKey"] += 1
            elif change == "reversed-times":
                report["observations"][0]["completedAtUtc"] = "2026-11-11T09:31:00Z"
            else:
                report["observations"][0]["identity"]["moduleBaseAddress"] += 8
            with self.subTest(change=change), self.assertRaises(ValueError):
                pair.compare(report, later(), "A" * 64, "B" * 64)

    def test_rejects_duplicate_json_fields_even_when_later_field_is_valid(self):
        # JSON's default last-key-wins behavior can conceal a failed receipt
        # or an earlier, contradictory native player identity.
        valid = json.dumps(sample(), separators=(",", ":"))
        duplicate_cases = (
            '{"status":"partial",' + valid[1:],
            valid.replace('"unitKey":239816685251645959',
                          '"unitKey":777,"unitKey":239816685251645959', 1),
        )
        with TemporaryDirectory() as tmp:
            source = Path(tmp) / "ambiguous.json"
            for raw in duplicate_cases:
                with self.subTest(raw=raw[:45]):
                    source.write_text(raw, encoding="utf-8")
                    with self.assertRaisesRegex(ValueError, "duplicate-json-key"):
                        pair.load(source)

    def test_loader_rejects_exponent_overflow_and_parser_recursion(self):
        with TemporaryDirectory() as tmp:
            source = Path(tmp) / "capture.json"
            for raw in (b'{"x":1e999}', b'{"x":-1e999}'):
                with self.subTest(raw=raw):
                    source.write_bytes(raw)
                    with self.assertRaisesRegex(ValueError, "nonfinite-json"):
                        pair.load(source)
            source.write_bytes(b'{}')
            with patch.object(pair.json, "loads", side_effect=RecursionError):
                with self.assertRaisesRegex(ValueError, "invalid-json"):
                    pair.load(source)

    def test_loader_bounds_reads_and_preserves_exact_bytes(self):
        with TemporaryDirectory() as tmp:
            source = Path(tmp) / "capture.json"
            source.write_bytes(b'{}')
            stream = io.BytesIO(b'{}' + b'x' * 100)
            with patch.object(Path, "open", return_value=stream), \
                 patch.object(stream, "read", wraps=stream.read) as read:
                with self.assertRaisesRegex(ValueError, "source-changed"):
                    pair.load(source)
                read.assert_called_once_with(3)
            with patch.object(pair, "MAX_BYTES", 1), patch.object(Path, "open") as opened:
                with self.assertRaisesRegex(ValueError, "source-size-invalid"):
                    pair.load(source)
                opened.assert_not_called()
            raw = b'\xef\xbb\xbf{"x":1.5,"id":18446744073709551615}'
            source.write_bytes(raw)
            sha = hashlib.sha256(raw).hexdigest()
            self.assertEqual(({"x": 1.5, "id": 18446744073709551615}, sha.upper()),
                             pair.load(source, sha))

    def test_source_hash_pinning_and_cli(self):
        with TemporaryDirectory() as tmp:
            before, after = Path(tmp) / "before.json", Path(tmp) / "after.json"
            before.write_text(json.dumps(sample()), encoding="utf-8")
            after.write_text(json.dumps(later()), encoding="utf-8")
            source, sha = pair.load(before)
            self.assertEqual(sample(), source)
            self.assertEqual(hashlib.sha256(before.read_bytes()).hexdigest().upper(), sha)
            with self.assertRaisesRegex(ValueError, "sha-mismatch"):
                pair.load(before, "0" * 64)
            self.assertEqual(0, pair.main([str(before), str(after),
                                           "--before-sha256", sha]))
            self.assertEqual(2, pair.main([str(before), str(after),
                                           "--after-sha256", "0" * 64]))


if __name__ == "__main__":
    unittest.main()
