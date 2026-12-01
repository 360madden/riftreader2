"""Compare two retained same-lab native player readouts; strictly offline, candidate-only.

Reads saved read_native_telemetry.py output (position/vitals/actor-pose/scalar).
Does not contact VMware, controllers, game, desktop, or the network. Values are
not independent movement proof or evidence of passive field freshness.
"""
from __future__ import annotations

import argparse
from datetime import datetime
import hashlib
import json
import math
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.compare_native_actor_pose_turn import compare as compare_pose_turn
from scripts.compare_native_scalar_turn import compare as compare_scalar_turn
from scripts.vm_console_native import Blocked

MAX_BYTES = 8_000_000
SHA = re.compile(r"[0-9A-Fa-f]{64}\Z")
KEY = re.compile(r"[1-9][0-9]{0,19}\Z")
FIELDS = ("position", "vitals", "actor-pose", "smoothed-scalar")
RESOURCES = ("health", "energy", "mana")


def _need(condition, reason):
    if not condition:
        raise ValueError("native-player-compare-" + reason)


def _key(value):
    _need(type(value) is str and KEY.fullmatch(value)
          and int(value) <= 2**64 - 1, "unit-key-invalid")
    return value


def _utc(value):
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        _need(parsed.tzinfo is not None and parsed.utcoffset().total_seconds() == 0,
              "timestamp-invalid")
        return parsed
    except (AttributeError, TypeError, ValueError) as exc:
        raise ValueError("native-player-compare-timestamp-invalid") from exc


def _sha(value):
    _need(isinstance(value, str) and SHA.fullmatch(value) is not None, "sha-invalid")
    return value.upper()


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        _need(key not in result, "duplicate-json-key")
        result[key] = value
    return result


def _finite_float(text):
    value = float(text)
    _need(math.isfinite(value), "nonfinite-json")
    return value


def load(path: Path):
    """Read one saved file with a size bound and preserve its byte-level SHA."""
    path = Path(path)
    _need(not path.is_symlink() and path.is_file(), "source-unavailable")
    size = path.stat().st_size
    _need(0 < size <= MAX_BYTES, "source-size-invalid")
    # Read at most the admitted size plus one byte, even if the file grows.
    with path.open("rb") as stream:
        raw = stream.read(size + 1)
    _need(len(raw) == size, "source-changed")
    try:
        data = json.loads(raw.decode("utf-8-sig"),
                          object_pairs_hook=_unique_object,
                          parse_float=_finite_float,
                          parse_constant=lambda _: _need(False, "nonfinite-json"))
    except (UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise ValueError("native-player-compare-json-invalid") from exc
    _need(type(data) is dict, "root-invalid")
    return data, hashlib.sha256(raw).hexdigest().upper()


def _source(row, field, unit, lab):
    _need(type(row) is dict and type(row.get("schemaVersion")) is int
          and row["schemaVersion"] == 1
          and row.get("status") == "candidate-only" and row.get("lab") == lab
          and row.get("transport") == "persistent-control-agent", "source-invalid")
    _need(type(row.get("vmIdentity")) is dict
          and type(row.get("gameProcessId")) is int and row["gameProcessId"] > 0
          and type(row.get("gameProcessStartUtcTicks")) is int
          and row["gameProcessStartUtcTicks"] > 0
          and type(row.get("activeAgentInstanceId")) is str
          and re.fullmatch(r"[0-9a-f]{32}", row["activeAgentInstanceId"]) is not None,
          "identity-invalid")
    _sha(row.get("gameSha256"))
    _sha(row.get("sourceReportSha256"))
    _utc(row.get("observedAtUtc"))
    metrics = row.get("metrics")
    _need(type(metrics) is dict and _key(metrics.get("unitKey")) == unit,
          "source-unit-mismatch")
    # No source path is opened; only original report SHA pins are retained.
    return (
        row["vmIdentity"], row["gameProcessId"], row["gameProcessStartUtcTicks"],
        row["gameSha256"].upper(), row["activeAgentInstanceId"],
    )


def _check_readout(readout):
    _need(type(readout) is dict and type(readout.get("schemaVersion")) is int
          and readout["schemaVersion"] == 1
          and readout.get("status") == "candidate-only"
          and readout.get("targetId") in ("lab1", "lab2")
          and readout.get("ownerHost") == "AMD-DESKTOP"
          and readout.get("mode") == "native-read-only"
          and readout.get("atomic") is False
          and readout.get("luaReaderUsed") is False
          and readout.get("screenshotUsed") is False, "readout-invalid")
    lab = readout["targetId"]
    unit = _key(readout.get("unitKey"))
    fields = tuple(field for field in FIELDS if field in readout)
    _need(bool(fields), "no-fields")
    identities = [_source(readout[field], field, unit, lab) for field in fields]
    _need(all(identity == identities[0] for identity in identities),
          "mixed-source-identity")
    return unit, fields, identities[0], lab


def _position(first, second):
    ma, mb = first["metrics"], second["metrics"]
    anchor = "player-component-chain-anchored"
    xyz = []
    for metrics in (ma, mb):
        point = {}
        for axis in ("x", "y", "z"):
            value = metrics.get(axis)
            # An arbitrarily large JSON integer can overflow float conversion.
            try:
                finite = type(value) in (int, float) and math.isfinite(value)
            except OverflowError:
                return {"status": "unavailable-overflow", "deltaCandidate": None,
                        "horizontalXZDistanceCandidate": None, "distance3dCandidate": None,
                        "xzTravelAngleDegreesCandidate": None}
            if not finite:
                return {"status": "unavailable-xyz", "deltaCandidate": None,
                        "horizontalXZDistanceCandidate": None, "distance3dCandidate": None,
                        "xzTravelAngleDegreesCandidate": None}
            point[axis] = float(value)
        xyz.append(point)
    if ma.get("ownerIdentityStatus") != anchor or mb.get("ownerIdentityStatus") != anchor:
        return {"status": "unavailable-owner-anchor", "deltaCandidate": None,
                "horizontalXZDistanceCandidate": None, "distance3dCandidate": None,
                        "xzTravelAngleDegreesCandidate": None}
    delta = {a: xyz[1][a] - xyz[0][a] for a in ("x", "y", "z")}
    horizontal = math.hypot(delta["x"], delta["z"])
    distance = math.hypot(horizontal, delta["y"])
    if not all(math.isfinite(v) for v in (*delta.values(), horizontal, distance)):
        return {"status": "unavailable-overflow", "deltaCandidate": None,
                "horizontalXZDistanceCandidate": None, "distance3dCandidate": None,
                        "xzTravelAngleDegreesCandidate": None}
    # Direction of displacement only: +X = 0 degrees, +Z = 90 degrees.
    # It is not actor facing, camera orientation, or proof of movement input.
    travel_angle = math.degrees(math.atan2(delta["z"], delta["x"])) if horizontal > 0 else None
    return {"status": "same-owner-displacement-candidate", "deltaCandidate": delta,
            "horizontalXZDistanceCandidate": horizontal, "distance3dCandidate": distance,
            "xzTravelAngleDegreesCandidate": travel_angle}


def _vitals(first, second):
    result = {}
    for field in RESOURCES:
        a, b = first["metrics"].get(field), second["metrics"].get(field)
        def value(metric):
            if (type(metric) is dict and metric.get("status") == "calculated-candidate"
                    and type(metric.get("current")) is int and metric["current"] >= 0
                    and type(metric.get("maximum")) is int and metric["maximum"] >= 0):
                return metric["current"], metric["maximum"]
            return None
        before, after = value(a), value(b)
        result[field] = {
            "beforeCandidate": before,
            "afterCandidate": after,
            "deltaCurrentCandidate": after[0] - before[0] if before and after else None,
            "deltaMaximumCandidate": after[1] - before[1] if before and after else None,
            "status": "comparable-candidate" if before and after else "unavailable",
        }
    return result


def compare(before: dict, after: dict, before_sha: str, after_sha: str) -> dict:
    _need(_sha(before_sha) != _sha(after_sha), "identical-source")
    unit_a, fields_a, identity_a, lab_a = _check_readout(before)
    unit_b, fields_b, identity_b, lab_b = _check_readout(after)
    _need(lab_a == lab_b, "target-changed")
    _need(fields_a == fields_b, "field-selection-mismatch")
    _need(unit_a == unit_b, "unit-changed")
    _need(identity_a == identity_b, "process-vm-or-agent-changed")
    source_info = {}
    for field in fields_a:
        a, b = before[field], after[field]
        before_time, after_time = _utc(a["observedAtUtc"]), _utc(b["observedAtUtc"])
        _need(before_time < after_time, "nonadvancing-" + field)
        _need(_sha(a["sourceReportSha256"]) != _sha(b["sourceReportSha256"]),
              "reused-" + field + "-report")
        source_info[field] = {"beforeObservedAtUtc": before_time.isoformat(),
                              "afterObservedAtUtc": after_time.isoformat(),
                              "beforeReportSha256": a["sourceReportSha256"].upper(),
                              "afterReportSha256": b["sourceReportSha256"].upper()}
    comparison = {}
    if "position" in fields_a:
        comparison["position"] = _position(before["position"], after["position"])
    if "vitals" in fields_a:
        comparison["vitals"] = _vitals(before["vitals"], after["vitals"])
    if "actor-pose" in fields_a:
        paths = []
        for row in (before["actor-pose"], after["actor-pose"]):
            summary = row.get("summaryPath")
            source = row.get("sourceReport")
            _need(isinstance(summary, str) and isinstance(source, str),
                  "pose-source-path-invalid")
            summary, source = Path(summary), Path(source)
            _need(summary.is_absolute() and summary.name == "summary.json"
                  and source == summary.with_name("samples.json"), "pose-source-path-invalid")
            paths.append(summary)
        try:
            pose = compare_pose_turn(*paths)
        except (Blocked, OSError, ValueError, TypeError, KeyError):
            raise ValueError("native-player-compare-pose-source-invalid") from None
        _need(pose["status"] == "candidate-only"
              and pose["lab"] == lab_a
              and pose["vmIdentity"] == identity_a[0]
              and pose["gameProcessId"] == identity_a[1]
              and pose["gameProcessStartUtcTicks"] == identity_a[2]
              and pose["gameSha256"].upper() == identity_a[3]
              and pose["activeAgentInstanceId"] == identity_a[4]
              and pose["playerKeyDecimal"] == unit_a,
              "pose-identity-mismatch")
        _need(pose["beforeSourceSha256"] == source_info["actor-pose"]["beforeReportSha256"]
              and pose["afterSourceSha256"] == source_info["actor-pose"]["afterReportSha256"],
              "pose-source-hash-mismatch")
        comparison["actor-pose"] = pose
    if "smoothed-scalar" in fields_a:
        paths = []
        for row in (before["smoothed-scalar"], after["smoothed-scalar"]):
            summary = row.get("summaryPath")
            source = row.get("sourceReport")
            _need(isinstance(summary, str) and isinstance(source, str),
                  "scalar-source-path-invalid")
            summary, source = Path(summary), Path(source)
            _need(summary.is_absolute() and summary.name == "summary.json"
                  and source == summary.with_name("samples.json"), "scalar-source-path-invalid")
            paths.append(summary)
        try:
            scalar = compare_scalar_turn(*paths)
        except (Blocked, OSError, ValueError, TypeError, KeyError):
            raise ValueError("native-player-compare-scalar-source-invalid") from None
        _need(scalar["status"] == "candidate-only"
              and scalar["lab"] == lab_a
              and scalar["vmIdentity"] == identity_a[0]
              and scalar["gameProcessId"] == identity_a[1]
              and scalar["gameProcessStartUtcTicks"] == identity_a[2]
              and scalar["gameSha256"].upper() == identity_a[3]
              and scalar["activeAgentInstanceId"] == identity_a[4]
              and scalar["playerKeyDecimal"] == unit_a,
              "scalar-identity-mismatch")
        _need(scalar["beforeSourceSha256"] == source_info["smoothed-scalar"]["beforeReportSha256"]
              and scalar["afterSourceSha256"] == source_info["smoothed-scalar"]["afterReportSha256"],
              "scalar-source-hash-mismatch")
        comparison["smoothed-scalar"] = scalar
    return {
        "schemaVersion": 1, "status": "candidate-only",
        "mode": "offline-retained-native-readouts",
        "targetId": lab_a, "unitKey": unit_a,
        "fieldsCompared": list(fields_a),
        "beforeSourceSha256": before_sha.upper(),
        "afterSourceSha256": after_sha.upper(),
        "sourceProvenance": source_info, "comparison": comparison,
        "qualification": "strict same game/VM/agent/unit and increasing report times; "
                         "candidate arithmetic only, NOT movement proof, field semantic "
                         "qualification, passive freshness, or restart recovery",
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--before", type=Path, required=True)
    parser.add_argument("--after", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        first, first_sha = load(args.before)
        second, second_sha = load(args.after)
        result = compare(first, second, first_sha, second_sha)
        print(json.dumps(result, allow_nan=False, separators=(",", ":")))
        return 0
    except (OSError, ValueError, TypeError, KeyError, OverflowError):
        print(json.dumps({"status": "blocked", "reason": "native-player-compare-unavailable"}))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
