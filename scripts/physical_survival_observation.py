"""Read-only build 1182 self observation. Never authorizes input or a response.

Exit 0 means no alert observed across three sequential candidate samples.
Exit 1 reports a combat or health veto. Exit 2 means observation blocked.
The reader may block until its own timeout. Never wait on it with keys held.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
if __package__ in (None, ""):
    sys.path.insert(0, str(ROOT))

from scripts import physical_rift as physical
from scripts import summarize_native_vitals_burst as vitals
from scripts.collect_physical_player_state import pin, source_matches_target
from scripts.compare_physical_player_context_pair import load
from scripts.observe_physical import _local_absolute_path

KINDS = (("before", "player-context"), ("health", "vitals"), ("after", "player-context"))
CONTRACTS = {"player-context": "native-current-player-context-candidate-sample/1",
             "vitals": "native-current-vitals-candidate-sample/2"}
MAX_SECONDS = 2.


def _require(condition, reason):
    if not condition:
        raise ValueError(reason)


def _positive(value, limit):
    if isinstance(value, str) and value.isascii() and value.isdecimal() and value == str(int(value)):
        value = int(value)
    _require(type(value) is int and 0 < value < limit, "invalid-pinned-identity-or-health")
    return value


def _now():
    return datetime.now(timezone.utc)


def _validate_health(row, expected):
    _require(row["source"] == vitals.SOURCE and row["qualification"] == vitals.QUALIFICATION,
             "invalid-health-source")
    field = row["health"]
    pair = vitals._field(field, "health")
    _require(pair is not None, "health-unavailable")
    hp, maximum = pair
    raw = field["inputs"]
    _require(type(raw["baseRaw"]) is int and type(raw["maximumRaw"]) is int
             and raw["maximumRaw"] == maximum and maximum < 2**31
             and type(raw["recordRevision"]) is int and type(raw["wrapperRevision"]) is int
             and raw["recordRevision"] == raw["wrapperRevision"]
             and all(type(raw[k]) in (float, int) and math.isfinite(raw[k])
                     for k in ("gameClock", "wrapperClock", "capA", "capB"))
             and raw["gameClock"] >= raw["wrapperClock"]
             and 0 <= raw["capA"] <= 1 and 0 <= raw["capB"] <= 1, "invalid-health-inputs")
    reasons = []
    if maximum != expected:
        reasons.append("maximum-health-changed")
    if hp != maximum:
        reasons.append("zero-health" if hp == 0 else "health-below-maximum")
    if raw["baseRaw"] != maximum:
        reasons.append("health-baseline-not-full")
    return dict(current=hp, maximum=maximum, baseRaw=raw["baseRaw"]), reasons


def _sample(receipt, kind, path, target, key, started, ended):
    _require(receipt.get("status") == "complete" and receipt.get("nativeRead") == kind
             and receipt.get("target") == target and Path(receipt["nativeOutput"]) == path,
             kind+"-read-unavailable")
    report, digest = load(path)
    row = report["observation"]
    identity = row["identity"]
    _require(report["status"] == "complete" and type(report["schemaVersion"]) is int
             and report["schemaVersion"] == 1 and report["contractVersion"] == CONTRACTS[kind]
             and "observations" not in report and report.get("identity", identity) == identity
             and source_matches_target(identity, target)
             and type(identity["processStartUtcTicks"]) is int
             and all(type(identity[k]) is int and identity[k] > 0
                     for k in ("moduleBaseAddress", "moduleSize"))
             and type(row["unitKey"]) is int and row["unitKey"] == key,
             kind+"-source-mismatch")
    if kind == "vitals":
        _require(report["sourceBuildSha256"].upper() == vitals.BUILD_1182
                 and report["source"] == vitals.SOURCE and report["qualification"] == vitals.QUALIFICATION,
                 "invalid-vitals-contract")
    values = physical._native_values(kind, report, current_acquisition=True)
    _require(json.dumps(values, sort_keys=True, allow_nan=False)
             == json.dumps(receipt["nativeValues"], sort_keys=True, allow_nan=False),
             kind+"-projection-mismatch")
    tick = physical._utc_tick_order_key
    _require(tick(started.isoformat()) <= tick(row["startedAtUtc"]) < tick(row["completedAtUtc"])
             <= tick(ended.isoformat()), kind+"-outside-acquisition")
    return row, dict(path=str(path), sha256=digest, startedAtUtc=row["startedAtUtc"],
                     completedAtUtc=row["completedAtUtc"])


def _collect(expected_host, physical_pid, start_ticks, unit_key, max_health, output_dir, native_reader):
    _require(physical.valid_host_name(expected_host) and physical.is_local_host(expected_host),
             "wrong-host")
    ticks = _positive(start_ticks, 2**63)
    key = _positive(unit_key, 2**64)
    maximum = _positive(max_health, 2**31)
    directory = _local_absolute_path(ROOT / output_dir, "invalid-output-directory")
    _require(directory.parent.is_dir() and not directory.exists(), "fresh-directory-required")
    reader = physical._native_reader_path(native_reader)
    selection = pin(physical_pid, expected_host=expected_host)
    target = selection["target"]
    _require(target["processStartUtcTicks"] == str(ticks)
             and target["executableSha256"].upper() == vitals.BUILD_1182,
             "wrong-process-epoch-or-build")
    directory.mkdir()
    sources, combat, reasons = {}, [], []
    identity = owner = None
    begin = time.monotonic()
    first = previous = _now()
    since_epoch = first - datetime(1, 1, 1, tzinfo=timezone.utc)
    utc_ticks = ((since_epoch.days*86400 + since_epoch.seconds)*1_000_000
                 + since_epoch.microseconds)*10
    _require(ticks < utc_ticks, "process-start-after-observation")

    def check_age(now):
        elapsed = time.monotonic()-begin
        wall = (now-first).total_seconds()
        _require(0 <= elapsed <= MAX_SECONDS and 0 <= wall <= MAX_SECONDS
                 and abs(elapsed-wall) <= .1, "stale-or-inconsistent-observation")
        return elapsed

    for label, kind in KINDS:
        path = directory / (label+".json")
        started = _now()
        check_age(started)
        _require(previous <= started, "clock-regressed")
        receipt = physical.read_native(selection, kind, path, samples=1, native_reader=reader)
        previous = _now()
        check_age(previous)
        row, sources[label] = _sample(receipt, kind, path, target, key, started, previous)
        if identity is None:
            identity = row["identity"]
        _require(identity == row["identity"], "module-or-epoch-changed")
        if kind == "player-context":
            anchors = tuple(row[k] for k in ("entity", "owner", "healthComponent"))
            _require(all(type(n) is int and n > 0 for n in anchors)
                     and (owner is None or owner == anchors), "player-owner-changed")
            owner = anchors
            combat.append(row["combatCandidate"])
            if row["rawCombat"] != 0:
                reasons.append("combat-"+label)
        else:
            health, alerts = _validate_health(row, maximum)
            reasons.extend(alerts)
    _require(pin(physical_pid, expected_host=expected_host)["target"] == target,
             "target-changed-after-read")
    finished = _now()
    _require(previous <= finished, "clock-regressed")
    elapsed = check_age(finished)
    return dict(status="veto" if reasons else "no-alert-observed", veto=bool(reasons),
                reasons=reasons, combat=combat, health=health, expectedMaximum=maximum,
                target=target, unitKey=str(key), sources=sources, startedAtUtc=first.isoformat(),
                completedAtUtc=finished.isoformat(), elapsedSeconds=elapsed)


def observe(expected_host, physical_pid, start_ticks, unit_key, max_health, output_dir, native_reader=None):
    """Observe only self. Missing or expired data vetoes, even at previously full HP."""
    try:
        result = _collect(expected_host, physical_pid, start_ticks, unit_key, max_health,
                          output_dir, native_reader)
    except (OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError, RecursionError) as exc:
        result = dict(status="blocked", veto=True, reasons=[str(exc)[:240]], health=None, combat=None)
    return dict(result, schema="rr2.self-survival-observation/1", STOP=True, executionEligible=False,
                inputSent=False, navigationQualified=False, gameResponseVerified=False,
                qualification="Sequential self candidates only. Changed-state semantics, cache freshness, "
                              "attacker identity and count are unverified. No movement or combat authority.")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expected-host", required=True)
    parser.add_argument("--physical-pid", type=int, required=True)
    parser.add_argument("--start-ticks", required=True)
    parser.add_argument("--unit-key", required=True)
    parser.add_argument("--max-health", type=int, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--native-reader", type=Path)
    result = observe(**vars(parser.parse_args(argv)))
    print(json.dumps(result, indent=2, allow_nan=False))
    return {"blocked": 2, "veto": 1, "no-alert-observed": 0}[result["status"]]


if __name__ == "__main__":
    raise SystemExit(main())
