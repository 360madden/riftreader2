"""Coordinate existing file-only patch tools; never launch, modify or read game processes."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import socket
import stat
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
MAX_EVIDENCE_JSON_BYTES = 64 * 1024 * 1024
GROUPS = {"game", "rr2-addon", "rr2-config", "rr2-calibration"}
PREFIX = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}\Z")
ADDON_FILES = {"RiftAddon.toc", "wire.lua", "producer.lua", "reference.lua", "live.lua", "guidance.lua", "main.lua"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


_UNPINNED = object()


def read_json(path, expected=_UNPINNED):
    # Bound retained file reads, including growth after the initial size check.
    size = path.stat().st_size
    require(0 <= size <= MAX_EVIDENCE_JSON_BYTES, f"Evidence JSON exceeds size limit: {path}")
    with path.open("rb") as stream:
        raw = stream.read(size + 1)
    require(len(raw) == size, f"Evidence JSON size changed during read: {path}")
    # Hash and parse the same byte sequence; preserve exact integer values.
    actual = hashlib.sha256(raw).hexdigest()
    if expected is not _UNPINNED:
        require(isinstance(expected, str) and re.fullmatch(r"[0-9a-fA-F]{64}", expected),
                f"Invalid expected SHA-256: {path}")
        require(actual == expected.lower(), f"SHA-256 mismatch: {path}")

    return decode_evidence(raw, path), actual


def decode_evidence(raw, path):
    """Use the same strict JSON rules for retained files and helper stdout."""
    def unique(pairs):
        result = {}
        for key, value in pairs:
            require(key not in result, f"Duplicate JSON field: {key}")
            result[key] = value
        return result

    def finite_float(token):
        value = float(token)
        require(math.isfinite(value), f"Nonfinite JSON number: {path}")
        return value

    def reject_constant(token):
        raise ValueError(f"Nonfinite JSON constant: {token}")

    try:
        value = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique,
                           parse_float=finite_float, parse_constant=reject_constant)
    except RecursionError as exc:
        raise ValueError(f"Evidence JSON nesting too deep: {path}") from exc
    require(isinstance(value, dict), f"Evidence JSON must be an object: {path}")
    return value


def run_command(argv, cwd, logs, label, *, timeout=120, accepted=(0,)):
    """Keep separate receipts for failed and successful commands."""
    print(f"Running {label}", file=sys.stderr, flush=True)
    try:
        result = subprocess.run([str(x) for x in argv], cwd=cwd, capture_output=True,
                                timeout=timeout, check=False)
    except subprocess.TimeoutExpired as exc:
        (logs / f"{label}.stdout").write_bytes(exc.stdout or b"")
        (logs / f"{label}.stderr").write_bytes(exc.stderr or b"")
        raise
    (logs / f"{label}.stdout").write_bytes(result.stdout)
    (logs / f"{label}.stderr").write_bytes(result.stderr)
    require(result.returncode in accepted, f"{label} exited {result.returncode}; see {logs}")
    return result


def safe_prefix(value):
    require(isinstance(value, str) and PREFIX.fullmatch(value), "Invalid attempt or shared prefix")
    return value


def exe_fact(snapshot):
    return snapshot["Files"]["game/rift_x64.exe"]["Sha256"].lower()


def snapshot_content(snapshot):
    """Compare recorded content, not capture timestamps or file ordering."""
    require(isinstance(snapshot, dict) and snapshot.get("schema") == "update-helper.game-files.v1"
            and snapshot.get("complete") is True and snapshot.get("phase") == "after",
            "Incomplete or unsupported shared snapshot")
    rows = snapshot.get("files")
    require(isinstance(rows, list), "Invalid shared file inventory")
    content = {}
    for row in rows:
        require(isinstance(row, dict), "Invalid shared file record")
        path, size, sha = row.get("path"), row.get("size"), row.get("sha256")
        require(isinstance(path, str) and bool(path) and path not in content,
                "Invalid or duplicate shared file path")
        require(type(size) is int and size >= 0 and isinstance(sha, str)
                and re.fullmatch(r"[0-9a-fA-F]{64}", sha) is not None,
                "Invalid shared file fingerprint")
        content[path] = (size, sha.lower())
    return content


def read_shared_cycle(shared, prefix, before_sha, old_exe):
    """Require a complete, linked shared capture; no inference from a change list."""
    safe_prefix(prefix)
    changes, changes_sha = read_json(shared / f"{prefix}-changes.json")
    require(changes["schema"] == "update-helper.comparison.v1", "Unsupported shared comparison")
    require(changes["before_manifest_sha256"] == before_sha, "Shared baseline link mismatch")
    consistency, _ = read_json(shared / f"{prefix}-consistency.json",
                               changes["consistency_manifest_sha256"])
    require(consistency["schema"] == changes["schema"], "Shared consistency schema mismatch")
    counts = consistency.get("counts")
    require(isinstance(counts, dict) and all(type(counts.get(k)) is int and counts[k] == 0
                                            for k in ("added", "removed", "modified")),
            "Shared installation snapshots disagree or contain invalid counts")
    a = shared / f"{prefix}-after-a.json"
    b = shared / f"{prefix}-after-b.json"
    first, a_sha = read_json(a, consistency["before_manifest_sha256"])
    after, b_sha = read_json(b, consistency["after_manifest_sha256"])
    require(b_sha == changes["after_manifest_sha256"], "Shared after link mismatch")
    require(changes["before_executable_sha256"] == old_exe, "Shared old executable mismatch")
    require(first["host"] == after["host"] == changes["host"] == consistency["host"], "Shared host mismatch")
    require(first["root"] == after["root"] == changes["root"] == consistency["root"], "Shared root mismatch")
    # Hash links prove which files were compared, not that the reported result is correct.
    content = snapshot_content(after)
    require(snapshot_content(first) == content,
            "Shared installation snapshot contents disagree")
    require(type(counts.get("unchanged")) is int and counts["unchanged"] == len(content),
            "Shared consistency unchanged count mismatch")
    require(isinstance(consistency.get("changes"), list) and not consistency["changes"],
            "Shared consistency change list must be empty")
    game = [r for r in after["files"] if r["path"].casefold() == "rift_x64.exe"]
    require(len(game) == 1 and game[0]["sha256"] == changes["after_executable_sha256"],
            "Shared executable fact mismatch")
    require(consistency.get("executable_changed") is False and
            consistency.get("before_executable_sha256") == game[0]["sha256"] and
            consistency.get("after_executable_sha256") == game[0]["sha256"],
            "Shared consistency executable facts mismatch")
    return changes, changes_sha, a, a_sha, b, b_sha


def check_current_metadata(root, manifest):
    """Detect ordinary stale/reused captures without a second full content scan."""
    expected = {}
    for row in manifest["files"]:
        path, size, mtime = row["path"], row["size"], row["mtime_ns"]
        require(isinstance(path, str) and bool(path) and path not in expected,
                "Invalid or duplicate shared file path")
        require(type(size) is int and size >= 0 and type(mtime) is int,
                "Invalid shared file metadata")
        expected[path] = (size, mtime)
    actual = {}
    def visit(directory):
        with os.scandir(directory) as entries:
            for entry in entries:
                info = entry.stat(follow_symlinks=False)
                path = Path(entry.path)
                require(not stat.S_ISLNK(info.st_mode) and
                        not getattr(info, "st_file_attributes", 0) & 0x400,
                        f"Reparse point in current installation: {path}")
                if stat.S_ISDIR(info.st_mode):
                    visit(path)
                else:
                    require(stat.S_ISREG(info.st_mode), f"Unexpected installation file: {path}")
                    actual[path.relative_to(root).as_posix()] = (info.st_size, info.st_mtime_ns)
    visit(root)
    require(actual == expected, "Current installation inventory/metadata differs from shared snapshot; take a fresh shared capture")


def addon_facts(receipt, host):
    require(receipt["mode"] == "check" and receipt["machine"].upper() == host,
            "Addon receipt identity mismatch")
    facts = {item["name"]: item for item in receipt["after"]}
    require(set(facts) == ADDON_FILES and len(receipt["after"]) == len(ADDON_FILES),
            "Incomplete addon receipt")
    # Keep the original receipt untouched; hash spelling is not file content.
    normalized = {}
    for name, item in facts.items():
        require(all(type(item.get(flag)) is bool for flag in ("present", "pinned", "offline")),
                f"Invalid addon receipt flags: {name}")
        sha = item.get("sha256")
        require("sha256" in item and (sha is None or
                (isinstance(sha, str) and re.fullmatch(r"[0-9a-fA-F]{64}", sha) is not None)),
                f"Invalid addon receipt hash: {name}")
        normalized[name] = dict(item, sha256=sha.lower() if sha is not None else None)
    return normalized


def installed_addon_baseline(cfg, root, host):
    path = root / cfg["installedAddonReceipt"]
    receipt, sha = read_json(path, cfg["installedAddonReceiptSha256"])
    facts = addon_facts(receipt, host)
    for name, item in facts.items():
        require(item["present"] and item["pinned"] and not item["offline"] and
                item["sha256"] is not None and digest(path.parent / name) == item["sha256"],
                f"Installed addon baseline copy mismatch: {name}")
    return receipt, facts, sha


def checked_addon_status(target, current, observed, code):
    """Cross-check the PC-only command exit, summary and per-file PowerShell results."""
    success = target["success"]
    require(type(success) is bool and current["success"] is success and
            code == (0 if success else 2) and target.get("error") is None and
            current.get("error") is None and target["updated"] == current["updated"] == [] and
            type(current.get("schemaVersion")) is int and
            current["schemaVersion"] == 1, "Inconsistent addon check result")
    issues = []
    for name, item in observed.items():
        expected = item["expectedSha256"]
        reason = item["reason"]
        require(isinstance(expected, str) and re.fullmatch(r"[0-9a-fA-F]{64}", expected) and
                isinstance(reason, str) and bool(reason) and item["matches"] is (reason == "ok"),
                f"Inconsistent addon check status: {name}")
        if item["matches"]:
            # Plain local files can match without the OneDrive pinned flag.
            require(item["present"] and not item["offline"] and item["sha256"] == expected.lower() and
                    all(item.get(flag, False) is False
                        for flag in ("unpinned", "recallOnOpen", "recallOnDataAccess")),
                    f"Invalid addon match: {name}")
        else:
            issues.append({name: reason})
    require(target["issues"] == issues and success is (not issues),
            "Addon summary disagrees with installed files")
    endings = target.get("lineEndingOnly", [])
    require(isinstance(endings, list) and len(endings) == len(set(endings)) and
            all(name in observed and observed[name]["reason"] == "hash-mismatch" for name in endings),
            "Invalid addon line-ending details")


def compare_installed_addon(result, root, host, baseline, facts):
    # An unavailable installed addon is a separate blocker, not a failed
    # installation-file comparison. Never label missing evidence unchanged.
    try:
        summary = decode_evidence(result.stdout, "installed-addon-check")
        require(summary["action"] == "check" and isinstance(summary["targets"], dict) and
                set(summary["targets"]) == {"pc"},
                "Unexpected addon check operation")
        target = summary["targets"]["pc"]
        require(target["machine"].upper() == host, "Addon summary machine mismatch")
        run, report_path = Path(summary["run"]), Path(target["report"])
        require(run.is_absolute() and report_path.is_absolute(), "Unexpected addon report path")
        # Bind the exact PC report to this helper run after resolving aliases.
        run, report_path = run.resolve(strict=True), report_path.resolve(strict=True)
        require(run.parent == (root / "artifacts" / "addon-sync").resolve(strict=True) and
                report_path == run / "pc-result.json", "Unexpected addon report path")
        current, sha = read_json(report_path)
        require(Path(target["destination"]) == Path(current["destination"]) == Path(baseline["destination"]),
                "Installed addon location changed")
        observed = addon_facts(current, host)
        checked_addon_status(target, current, observed, result.returncode)
        changed = sorted(name for name in facts if
                         observed[name]["present"] != facts[name]["present"] or
                         observed[name]["sha256"] != facts[name]["sha256"])
        unavailable = sorted(name for name, item in observed.items() if not item["present"] or
                             item["offline"] or not item["pinned"] or not item["sha256"])
        return {"status": "changed-or-unavailable" if unavailable else "changed" if changed else "unchanged",
                "changed": changed, "unavailable": unavailable,
                "lineEndingOnlyVsRepo": target.get("lineEndingOnly", []),
                "exactRepositoryMatch": target["success"], "reportSha256": sha,
                "report": str(report_path)}
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RuntimeError) as exc:
        return {"status": "unavailable", "reason": str(exc)}


def checkpoint_admission(cfg, host):
    """Reject malformed checkpoints before accessing their referenced paths."""
    require(type(cfg.get("schemaVersion")) is int and cfg["schemaVersion"] == 1,
            "Unsupported recovery checkpoint")
    expected_host = cfg.get("expectedHost")
    require(isinstance(expected_host, str) and bool(expected_host.strip()),
            "Invalid checkpoint expectedHost")
    require(host == expected_host.upper(), f"Wrong host: {host}")
    for key in ("sharedBefore", "rr2Before", "archivedExe", "installedAddonReceipt",
                "dotnet", "sdkVersion"):
        value = cfg.get(key)
        require(isinstance(value, str) and bool(value.strip()) and "\0" not in value,
                f"Invalid checkpoint field: {key}")
    for key in ("rr2BeforeSha256", "sharedBeforeSha256", "beforeExeSha256",
                "installedAddonReceiptSha256"):
        value = cfg.get(key)
        require(isinstance(value, str) and re.fullmatch(r"[0-9a-fA-F]{64}", value),
                f"Invalid checkpoint SHA-256: {key}")


def require_shared_verification(verified, old_exe, host, before_sha):
    """Require an affirmative, correctly typed helper verification receipt."""
    require(isinstance(verified, dict) and verified.get("valid") is True and
            verified.get("phase") == "before" and verified.get("exe_sha256") == old_exe and
            verified.get("manifest_sha256") == before_sha and
            isinstance(verified.get("host"), str) and verified["host"].upper() == host,
            "Shared pre-patch verification failed")


def verify_shared_cycle(shared_before, prefix, before_sha, old_exe, host, logs):
    """Bind the helper's full, read-only recomputation to RR2's bounded reads."""
    shared = shared_before.parent
    changes, changes_sha, a, a_sha, b, b_sha = read_shared_cycle(
        shared, prefix, before_sha, old_exe)
    pins = {"before": before_sha, "after-a": a_sha, "after-b": b_sha,
            "consistency": changes["consistency_manifest_sha256"], "changes": changes_sha}

    # The producer's verifier checks both complete reports, including per-file
    # deltas, totals and capture order. Run it even for a just-produced cycle.
    # Unlike 'compare --out', it does not add files to the shared checkout.
    result = run_command([sys.executable, "-B", shared / "verify_cycle.py",
                          "--before", shared_before, "--prefix", prefix,
                          "--expected-evidence-host", host, "--expected-before-sha256", before_sha],
                         shared, logs, "shared-audit")
    receipt = decode_evidence(result.stdout, "shared-audit")
    require(receipt.get("status") == "verified-stored-evidence" and
            receipt.get("evidence_host") == receipt.get("verification_host") == host and
            receipt.get("before_executable_sha256") == old_exe and
            receipt.get("after_executable_sha256") == changes["after_executable_sha256"] and
            receipt.get("manifest_sha256") == pins,
            "Shared cycle audit identity or digest mismatch")
    # Equality alone accepts False == 0 and 1.0 == 1 in either direction.
    reported, audited = changes.get("counts"), receipt.get("counts")
    require(all(isinstance(counts, dict) and
                counts.keys() == {"added", "removed", "modified", "unchanged"} and
                all(type(value) is int and value >= 0 for value in counts.values())
                for counts in (reported, audited)) and reported == audited,
            "Shared cycle audit counts mismatch")
    return changes, changes_sha, a, a_sha, b, b_sha


def recover(checkpoint, attempt, reuse=None, *, root=ROOT):
    safe_prefix(attempt)
    require(len(attempt) <= 44, "Attempt prefix too long")
    if reuse:
        safe_prefix(reuse)
    cfg, cfg_sha = read_json(checkpoint)
    host = socket.gethostname().upper()
    checkpoint_admission(cfg, host)
    # Helper subprocesses run in the shared checkout, not the caller's cwd.
    shared_before = Path(cfg["sharedBefore"]).absolute()
    shared = shared_before.parent
    before_path = root / cfg["rr2Before"]
    baseline, baseline_sha = read_json(before_path, cfg["rr2BeforeSha256"])
    shared_baseline, shared_sha = read_json(shared_before, cfg["sharedBeforeSha256"])
    require(baseline["Machine"].upper() == shared_baseline["host"].upper() == host,
            "Baseline host mismatch")
    old_exe = exe_fact(baseline)
    require(old_exe == cfg["beforeExeSha256"].lower(), "RR2 baseline executable mismatch")
    archived = Path(cfg["archivedExe"])
    require(digest(archived) == old_exe, "Archived pre-patch executable mismatch")
    addon_before, addon_before_facts, addon_before_sha = installed_addon_baseline(cfg, root, host)

    # Derive the exact selected source groups from the pinned RR2 baseline.
    # Never change source coverage silently, even when the checkout has moved.
    sources = {item["Group"]: Path(item["Origin"]) for item in baseline["Sources"]}
    require(set(sources) == GROUPS and len(baseline["Sources"]) == len(GROUPS),
            "Unexpected RR2 source coverage")
    require(all(item["Status"] == "present" for item in baseline["Sources"]),
            "Incomplete RR2 baseline")
    game = sources["game"]
    require(game == Path(shared_baseline["root"]) / "rift_x64.exe", "Game root mismatch")
    require(sources["rr2-addon"] == root / "addon" and sources["rr2-config"] == root / "config"
            and sources["rr2-calibration"] == root / ".local" / "waypoints-calibration",
            "RR2 baseline checkout mismatch")
    require(all(p.exists() for p in sources.values()), "Required RR2 source missing")

    require((shared / "verify_cycle.py").is_file(),
            "Update Helper verify_cycle.py is required before starting patch recovery")
    output = root / "artifacts" / "patch-recovery" / attempt
    output.mkdir(parents=True, exist_ok=False)
    logs = output / "logs"
    logs.mkdir()
    python = sys.executable
    helper = shared / "update_helper.py"
    dotnet = Path(cfg["dotnet"])
    project = root / "tools" / "RiftUpdateAnalyzer" / "RiftUpdateAnalyzer.csproj"
    dll = project.parent / "bin" / "Release" / "net10.0" / "RiftUpdateAnalyzer.dll"

    verify = run_command([python, "-B", helper, "verify", shared_before,
                          "--expected-sha256", shared_sha], shared, logs, "shared-verify")
    verified = decode_evidence(verify.stdout, "shared-verify")
    require_shared_verification(verified, old_exe, host, shared_sha)
    sdk = run_command([dotnet, "--version"], root, logs, "sdk")
    require(sdk.stdout.decode().strip() == cfg["sdkVersion"], "Incorrect .NET SDK")
    run_command([dotnet, "build", project, "-c", "Release", "-p:RestoreLockedMode=true"],
                root, logs, "build")

    prefix = reuse or f"rr2-{attempt}"
    # The helper's actual prefix is allowed to be up to 80 characters;
    # our attempts are shorter, so this remains within its supported range.
    safe_prefix(prefix)
    if not reuse:
        run_command([python, "-B", shared / "post_patch.py", "--expected-host", host,
                     "--before", shared_before, "--expected-before-sha256", shared_sha,
                     "--prefix", prefix], shared, logs, "shared-capture", timeout=480)
    changes, changes_sha, a, a_sha, b, b_sha = verify_shared_cycle(
        shared_before, prefix, shared_sha, old_exe, host, logs)
    require(changes["host"] == host and Path(changes["root"]) == game.parent,
            "Wrong shared recovery source")

    shared_after, _ = read_json(b, b_sha)
    expected_new = changes["after_executable_sha256"]
    check_current_metadata(game.parent, shared_after)
    # A metadata check is not a full content rehash. Check the installed
    # executable by SHA-256 before and after selected scans as well.
    require(digest(game) == expected_new, "Installed executable no longer matches shared capture")
    capture_args = [dotnet, dll, "capture", "--expected-host", host]
    for group, path in sources.items():
        capture_args += ["--source", f"{group}={path}"]
    after_a, after_b = output / "after-a.json", output / "after-b.json"
    for label, dest in (("rr2-capture-a", after_a), ("rr2-capture-b", after_b)):
        run_command([*capture_args, "--out", dest], root, logs, label)
        selected, _ = read_json(dest)
        require(exe_fact(selected) == expected_new, "Selected and shared executable disagree")
    run_command([dotnet, dll, "compare", "--before", after_a, "--after", after_b,
                 "--out", output / "consistency.json"], root, logs, "rr2-consistency")
    result = run_command([dotnet, dll, "compare", "--before", before_path, "--after", after_b,
                          "--out", output / "changes.json"], root, logs, "rr2-compare", accepted=(0, 1))
    run_command([dotnet, dll, "report", "--comparison", output / "changes.json",
                 "--out", output / "REPORT.md"], root, logs, "rr2-report", accepted=(0, 1))

    # Archive a changed executable for offline comparison; never execute it.
    archive = archived
    if expected_new != old_exe:
        archive = output / "new-build" / "rift_x64.exe"
        archive.parent.mkdir()
        with game.open("rb") as src, archive.open("xb") as dest:
            shutil.copyfileobj(src, dest)
        require(digest(archive) == expected_new, "New executable copy mismatch")
    require(digest(game) == expected_new, "Game executable changed during recovery")
    require(digest(before_path) == baseline_sha and digest(shared_before) == shared_sha and
            digest(archived) == old_exe, "Pre-patch evidence changed during recovery")
    require(digest(shared / f"{prefix}-changes.json") == changes_sha and
            digest(shared / f"{prefix}-consistency.json") == changes["consistency_manifest_sha256"] and
            digest(a) == a_sha and digest(b) == b_sha, "Shared evidence changed during recovery")

    # The check is intentionally not a deployment, reload, or runtime test.
    addon = run_command([python, "-B", root / "scripts" / "addon_sync.py", "check",
                         "--target", "pc", "--expected-host", host], root, logs,
                        "installed-addon-check", accepted=(0, 2))
    addon_comparison = compare_installed_addon(addon, root, host, addon_before, addon_before_facts)
    check_current_metadata(game.parent, shared_after)
    require(digest(game) == expected_new, "Executable changed after addon check")
    summary = {
        "status": "file-evidence-complete", "host": host,
        "checkpointSha256": cfg_sha, "sharedPrefix": prefix, "sharedEvidenceReused": bool(reuse),
        "sharedReportSha256": changes_sha, "sharedCounts": changes["counts"],
        "sharedCaptureFinishedUtc": shared_after["finished_utc"],
        "beforeExeSha256": old_exe, "afterExeSha256": expected_new,
        "archivedExe": str(archive), "rr2ChangesDetected": result.returncode == 1,
        "rr2ReportSha256": digest(output / "changes.json"),
        "addonCheckExit": addon.returncode, "installedAddonBeforeReceiptSha256": addon_before_sha,
        "installedAddonComparison": addon_comparison, "runtimeCompatibilityEstablished": False,
        "coverage": "Shared full-content capture at recorded time; current metadata rechecked, not a full rehash. Repeated current RR2 selected files.",
        "output": str(output),
    }
    with (output / "summary.json").open("x", encoding="utf-8") as stream:
        json.dump(summary, stream, indent=2)
        stream.write("\n")
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkpoint", type=Path, required=True)
    parser.add_argument("--attempt", required=True)
    parser.add_argument("--reuse-shared-prefix", help="Reuse a completed shared Update Helper cycle")
    args = parser.parse_args()
    try:
        print(json.dumps(recover(args.checkpoint, args.attempt, args.reuse_shared_prefix), indent=2))
        return 0
    except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired) as exc:
        print(f"Recovery incomplete: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
