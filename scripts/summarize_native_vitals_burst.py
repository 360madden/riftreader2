"""Summarize a retained current-build native vitals burst; offline, candidate-only.

Usage: python -B scripts/summarize_native_vitals_burst.py path/to/report.json
No process, VM, desktop, controller, network or game access.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timedelta
import hashlib
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from scripts.project_xyz_track import GAME_SHA

UPDATED_GAME_SHA = "DF954B798331E18359BE62A31CC74B49FC3F50B87385EBB080A5448256322C01"
BUILD_1182 = "DE789D4CBFF7CAD24F2DC8E065454E25401ACAA5774A6DD3E68EB69F50378A79"
SUPPORTED_GAME_SHA = (GAME_SHA, UPDATED_GAME_SHA, BUILD_1182)
CONTRACT = "native-current-vitals-candidate-burst/1"
QUALIFICATION = "candidate-only; semantics/passive-freshness/restart-unverified"
SOURCE = "native-process-memory"
MAX_BYTES = 2_000_000
FIELDS = ("health", "mana", "energy")


def need(ok, reason):
    if not ok:
        raise ValueError("native-vitals-burst-" + reason)


def _pairs(pairs):
    result = {}
    for key, value in pairs:
        need(key not in result, "duplicate-json-key")
        result[key] = value
    return result


def utc(value):
    need(isinstance(value, str) and len(value) <= 48, "time-invalid")
    try:
        result = datetime.fromisoformat(value.replace("Z", "+00:00"))
        need(result.utcoffset() == timedelta(0), "time-not-utc")
        return result
    except (ValueError, OverflowError, TypeError):
        raise ValueError("native-vitals-burst-time-invalid") from None


def _field(value, name):
    need(type(value) is dict, "field-missing")
    status = value.get("status")
    if status == "calculated-candidate":
        a, b = value.get("current"), value.get("maximum")
        need(type(a) is int and type(b) is int and 0 <= a <= b and b > 0
             and value.get("unavailableReason") is None
             and type(value.get("inputs")) is dict, "field-invalid")
        if name == "mana":
            need(value["inputs"].get("verifiedTypeCode") == "0x072A",
                 "mana-type-invalid")
        if name == "energy":
            need(value["inputs"].get("verifiedTypeCode") == "0x072B",
                 "energy-type-invalid")
        return a, b
    need(status == "unavailable" and isinstance(value.get("unavailableReason"), str)
         and bool(value["unavailableReason"]) and value.get("current") is None
         and value.get("maximum") is None, "field-invalid")
    return None


_TYPED_ARITHMETIC_FAILURES = frozenset((
    "revision-mismatch-needs-native-cache-write", "outside-normal-integer-domain",
    "clock-delta-outside-normal-domain", "int32-conversion-overflow-or-sentinel",
    "signed32-subtraction-overflow",
))


def _updated_unavailable(field, name, kind, required, wrong_kind, code):
    reason, inputs = field["unavailableReason"], field.get("inputs")
    if kind != required:
        expected = "resource-kind-unavailable" if kind is None else wrong_kind
        need(reason == expected and inputs is None, "resource-unavailable-provenance")
    elif reason == f"postpatch-{name}-record-unverified":
        need(inputs is None, "resource-unavailable-provenance")
    else:
        need((reason in _TYPED_ARITHMETIC_FAILURES or (name == "mana" and reason == "invalid-float-input"))
             and type(inputs) is dict and inputs.get("verifiedTypeCode") == code,
             "resource-unavailable-provenance")


def typed_resources(row, *, updated, current_acquisition=False, hp_only=False):
    """Build 1182 only qualifies HP. Reject fabricated optional resources even on replay."""
    values = {name: _field(row.get(name), name) for name in ("mana", "energy")}
    kind = row.get("resourceKindCandidate")
    need(kind is None or (type(kind) is int and (not updated or 0 <= kind <= 16)),
         "resource-kind-invalid")
    for name, required, other, excluded, wrong_kind, code in (
            ("mana", 3, "energy", "not-energy-kind-four", "not-mana-kind-three", "0x072A"),
            ("energy", 4, "mana", "not-mana-kind-three", "not-energy-kind-four", "0x072B")):
        if hp_only:
            reason = ("resource-kind-unavailable" if kind is None else
                      f"{name}-build-unqualified" if kind == required else wrong_kind)
            need(values[name] is None and row[name].get("inputs") is None
                 and row[name].get("unavailableReason") == reason, "resource-unavailable-provenance")
        elif values[name] is not None:
            need((kind == required or (not updated and kind is None))
                 and values[other] is None and row[other].get("unavailableReason") == excluded,
                 "resource-kind-conflict")
            if updated:
                need(values[name][1] <= 0x7FFFFFFF, "field-invalid")
        elif updated and current_acquisition:
            # Historical native readers shared this contract but emitted other no-value reasons.
            _updated_unavailable(row[name], name, kind, required, wrong_kind, code)
    return values


def summarize(report, source_sha, *, current_acquisition=False):
    build_sha = report.get("sourceBuildSha256") if isinstance(report, dict) else None
    need(build_sha in SUPPORTED_GAME_SHA, "unqualified-build")
    need(type(report) is dict and report.get("schemaVersion") == 1
         and type(report.get("schemaVersion")) is int
         and report.get("contractVersion") == CONTRACT
         and report.get("status") == "complete"
         and report.get("sourceBuildSha256") == build_sha
         and report.get("source") == SOURCE
         and report.get("qualification") == QUALIFICATION, "contract-invalid")
    identity = report.get("identity")
    need(type(identity) is dict and type(identity.get("processId")) is int
         and 0 < identity["processId"] < 2**31
         and type(identity.get("processStartUtcTicks")) is int
         and 0 < identity["processStartUtcTicks"] < 2**63
         and identity.get("executableSha256") == build_sha, "identity-invalid")
    count = report.get("requestedSamples")
    rows = report.get("observations")
    need(type(count) is int and 2 <= count <= 30
         and type(report.get("completedSamples")) is int
         and report["completedSamples"] == count
         and type(rows) is list and len(rows) == count
         and report.get("observation") == rows[-1], "samples-invalid")
    elapsed = report.get("captureElapsedMilliseconds")
    need(type(elapsed) in (int, float) and math.isfinite(elapsed) and elapsed >= 0,
         "elapsed-invalid")

    unit = None
    first_start = None
    last_end = None
    per_field = {name: [] for name in FIELDS}
    unavailable_reasons = {name: {} for name in FIELDS}
    for row in rows:
        need(type(row) is dict and row.get("identity") == identity
             and row.get("source") == SOURCE
             and row.get("qualification") == QUALIFICATION, "sample-identity-changed")
        key = row.get("unitKey")
        need(type(key) is int and 0 < key < 2**64, "unit-key-invalid")
        if unit is None:
            unit = key
        need(unit == key, "unit-changed")
        started, completed = utc(row.get("startedAtUtc")), utc(row.get("completedAtUtc"))
        need(started <= completed and (last_end is None or started >= last_end),
             "capture-overlap-or-reversed")
        if first_start is None:
            first_start = started
        last_end = completed
        resources = typed_resources(row, updated=build_sha != GAME_SHA,
                                    current_acquisition=current_acquisition, hp_only=build_sha == BUILD_1182)
        for name in FIELDS:
            value = _field(row.get(name), name) if name == "health" else resources[name]
            per_field[name].append(value)
            if value is None:
                reason = row[name]["unavailableReason"]
                counts = unavailable_reasons[name]
                counts[reason] = counts.get(reason, 0) + 1

    # The producer's Stopwatch spans all reads; reject impossible UTC spans.
    # Allow one second of wall-clock vs monotonic-clock skew.
    need((last_end - first_start).total_seconds() * 1000 <= elapsed + 1000.0,
         "elapsed-window-mismatch")

    resources = {}
    for name, values in per_field.items():
        first, last = values[0], values[-1]
        complete = all(item is not None for item in values)
        resources[name] = {
            "status": "complete-candidate" if complete else "incomplete-candidates",
            "availableSamples": sum(item is not None for item in values),
            "unavailableReasons": dict(sorted(unavailable_reasons[name].items())),
            "sampleCount": count,
            "firstCandidate": {"current": first[0], "maximum": first[1]} if first else None,
            "lastCandidate": {"current": last[0], "maximum": last[1]} if last else None,
            "deltaCurrentCandidate": last[0] - first[0] if first and last else None,
            "deltaMaximumCandidate": last[1] - first[1] if first and last else None,
            "minimumCurrentCandidate": min(item[0] for item in values) if complete else None,
            "maximumCurrentCandidate": max(item[0] for item in values) if complete else None,
        }
    return {
        "schemaVersion": 1, "status": "candidate-only",
        "mode": "offline-retained-native-vitals-burst",
        "sourceReportSha256": source_sha.upper(), "sourceBuildSha256": build_sha,
        "processId": identity["processId"],
        "processStartUtcTicks": str(identity["processStartUtcTicks"]),
        "unitKey": str(unit), "sampleCount": count,
        "captureElapsedMilliseconds": elapsed,
        "resources": resources,
        **({"unavailableReasonProvenance": "current-reader-contract-checked" if current_acquisition
            else "reported-only; historical reader generation unknown"} if build_sha != GAME_SHA else {}),
        "qualification": "strict same process/build/player and nonoverlapping UTC samples; "
                         "native values are calculated candidates; saved-file host provenance, "
                         "HP/resource semantics, passive freshness and gameplay causality "
                         "are not independently qualified",
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    args = parser.parse_args(argv)
    try:
        path = args.report
        need(not path.is_symlink() and path.is_file(), "report-unavailable")
        with path.open("rb") as stream:
            raw = stream.read(MAX_BYTES + 1)
        need(0 < len(raw) <= MAX_BYTES, "report-size-invalid")
        report = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=_pairs,
                            parse_constant=lambda _: need(False, "nonfinite-json"))
        result = summarize(report, hashlib.sha256(raw).hexdigest())
        print(json.dumps(result, separators=(",", ":"), allow_nan=False))
        return 0
    except (OSError, ValueError, TypeError, KeyError, OverflowError):
        print(json.dumps({"status": "blocked", "reason": "native-vitals-burst-unavailable"}))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
