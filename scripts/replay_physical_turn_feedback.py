"""Offline replay of one supervised Waypoints heading trial (bounded A/D pulses).

Only accepts the recorded warm-up, two stationary reads, one feedback read per
pulse and two settled reads. Ambiguous or refreshed pose streams fail closed.
A separate optional image comparison checks view change, never actor heading.
"""
import argparse
import json
import math
from pathlib import Path
import re
import sys
from types import SimpleNamespace
from typing import NamedTuple

ROOT = Path(__file__).resolve().parents[1]
if __package__ in (None, ""):
    sys.path.insert(0, str(ROOT))

from scripts import physical_rift, replay_physical_telemetry_zone as zone
from scripts.collect_physical_player_state import source_matches_target
from scripts.physical_move_basis import BUNDLE_REPORT, calibration_bundle
from scripts.physical_move_basis_waypoint import read_basis
from scripts.physical_move_key_calibration import verified_single_key_pulse
from scripts.prepare_physical_move_calibration import verify_preflight
from scripts.waypoint_heading import choose_turn, heading_error
from scripts.waypoint_seed_feedback import verify_turn

DEFAULT_BASIS = ROOT / ".local/waypoints-calibration/legion"
LIMITS = dict(STOP=True, inputSent=False, executionEligible=False, navigationQualified=False,
              worldCollisionVerified=False, actorHeadingQualified=False, gameResponseVerified=False)


class Review(NamedTuple):
    max_degrees: int
    max_pulses: int
    dispatch_seconds: int


STANDARD = Review(35, 3, 10)
WIDE = Review(100, 5, 16)
CONTROLLER_MAX_PULSES = 8
CONTROLLER_MAX_SECONDS = 20


def require(ok, reason):
    if not ok:
        raise ValueError("turn-replay-" + reason)


def seconds(later, earlier):
    end, end_tick = zone._stamp(later)
    start, start_tick = zone._stamp(earlier)
    return (end - start).total_seconds() + (end_tick - start_tick) / 10_000_000


def rows(path):
    require(not path.is_symlink() and 0 < path.stat().st_size <= 32768, "invalid-log")
    entries = [zone.exact_json(line) for line in path.read_bytes().splitlines()]
    require(all(isinstance(entry, dict) for entry in entries), "invalid-entry")
    return entries


def xyz(pose):
    return tuple(pose["position"][axis] for axis in "xyz")


def read_context(path):
    verified = zone.replay(path)
    summary, _ = zone.load(path, verified["evidenceSummarySha256"])
    frames = summary["passes"][-1]["frames"]
    index, entry = max(((i, row) for i, row in enumerate(frames, 1) if "sha" in row),
                       key=lambda item: item[1]["seq"])
    wire = path.parent / f"pass-{len(summary['passes']):02d}" / f"frame-{index:02d}.wire"
    raw = wire.read_bytes()
    require(entry["seq"] == verified["lastSourceSequence"] and
            zone.digest(raw) == entry["sha"].upper(), "latest-wire")
    player = zone.exact_json(raw[len(zone.PREFIX):-len(zone.SUFFIX)])["player"]
    require(player["id"] == verified["playerUnitId"] and player["zone"] == verified["zoneIdCandidate"]
            and player["availability"] == "full" and player["health"] == player["healthMax"] > 0,
            "latest-player")
    return verified, summary, tuple(player["coord" + axis] for axis in "XYZ")


def verify_basis(directory, binding, target, unit):
    bundle = calibration_bundle(directory, verify=True)
    basis, digest = read_basis(directory / BUNDLE_REPORT)
    identity = basis["identity"]
    runtime = dict(machine=target["hostName"], processId=target["processId"],
                   processStartUtcTicks=target["processStartUtcTicks"], unitKey=unit,
                   gameBuildSha256=target["executableSha256"])
    reused = any(runtime[k] != identity[k] for k in ("processId", "processStartUtcTicks"))
    require(bundle["basisSha256"] == digest == binding["basisSha256"]
            and identity == bundle["identity"] == binding["calibrationIdentity"]
            and runtime == binding["runtimeIdentity"] and identity["unitKey"] == unit
            and identity["machine"] == runtime["machine"]
            and identity["gameBuildSha256"].upper() == runtime["gameBuildSha256"].upper()
            and binding["mode"] == ("reused-seed" if reused else "measured-epoch"), "binding")
    rates = {key: basis["turnCalibrationCandidate"]["rates"][key]["degreesPerMillisecondCandidate"]
             for key in ("a", "d")}
    require(.05 <= rates["a"] <= .5 and -.5 <= rates["d"] <= -.05, "rates")
    return rates, bundle


def read_poses(entries, target, unit, artifacts):
    times = []
    owner = None
    for i, pose in enumerate(entries):
        name = Path(pose["source"]).name
        require(re.fullmatch(r"physical-native-facing-[0-9a-f]{32}\.json", name), "pose-name")
        report, digest = zone.load(artifacts / name, pose["sha"])
        projection = physical_rift._native_values("facing", report)
        require(digest == pose["sha"] and len(report["observations"]) == 1
                and projection["positionSource"] == "entity-owned-position-component+0x48"
                and projection["playerKey"] == unit and pose["selected_target"] is None
                and projection["positionXYZCandidate"] == pose["position"]
                and projection["bodyBearingDegreesCandidate"] == pose["bearing"], "native-values")
        raw = report["observations"][0]
        inner = raw["positionOrientationCandidate"]
        current = (raw["identity"], raw["playerEntityDecimal"], raw["playerSystemDecimal"],
                   inner["componentAddress"])
        require(current[0] == report["identity"] == inner["identity"]
                and source_matches_target(current[0], target) and raw["playerKeyDecimal"] == unit
                and inner["unitKey"] == unit
                and (owner is None or owner == current), "native-owner")
        owner = current
        start, end = raw["startedAtUtc"], raw["completedAtUtc"]
        acquired = pose["acquired"]
        require(type(acquired) in (int, float) and math.isfinite(acquired) and acquired > 0
                and seconds(inner["startedAtUtc"], start) >= 0
                and seconds(inner["completedAtUtc"], inner["startedAtUtc"]) >= 0
                and seconds(end, inner["completedAtUtc"]) >= 0 and seconds(end, start) > 0,
                "pose-window")
        if times:
            require(seconds(start, times[-1][1]) > 0 and acquired > entries[i - 1]["acquired"]
                    and abs(acquired - entries[0]["acquired"] - seconds(end, times[0][1])) <= .05,
                    "pose-chronology")
        times.append((start, end))
    return times


def plain(pose, *, settled=False):
    fields = ("source", "position", "bearing", "acquired")
    return {k: pose[k] for k in fields + (() if settled else ("selected_target",))}


def stable(first, second):
    drift = math.dist(xyz(first), xyz(second))
    yaw = abs(heading_error(second["bearing"], first["bearing"]))
    require(drift <= .05 and yaw <= .5, "unstable-pair")
    return drift, yaw


def verify_pulse(path, action, event, before, after, goal, rates, target, reused,
                 *, acquired, feedback_start, trial_start, review):
    def snapshot(row):
        return SimpleNamespace(position=SimpleNamespace(**row["position"]), bearing=row["bearing"])

    chosen = choose_turn(before["bearing"], goal, rates)
    require(chosen is not None and abs(chosen.error_degrees) <= review.max_degrees,
            "unexpected-pulse")
    key, hold = chosen.key, chosen.hold_ms
    pulse, timing = verified_single_key_pulse(path, {"a", "d"})
    require(pulse["keys"] == [key] and pulse["holdMilliseconds"] == hold
            and pulse["focusAttempt"] is None and pulse["keyReleaseFallbacks"] == [
                {"key": key, "status": "not-needed-foreground"}], "decision-or-fallback")
    require(pulse["machine"] == target["hostName"] and pulse["processId"] == target["processId"]
            and str(pulse["processStartUtcTicks"]) == target["processStartUtcTicks"]
            and pulse["executableSha256"].upper() == target["executableSha256"].upper(), "pulse-target")
    require(timing["holdMeasurementSource"] == "sendinput-keydown-keyup-bounded-midpoint",
            "missing-key-window")
    call = pulse["inputCallTiming"]
    start, end = call["startedAtUtc"], call["completedAtUtc"]
    window = pulse["keyHoldWindows"][0]
    edges = [start, window["downCallStartedAtUtc"], window["downCallCompletedAtUtc"],
             window["upCallStartedAtUtc"], window["upCallCompletedAtUtc"], end]
    # Preserve .NET ticks, and compare UTC bounds to the independent monotonic measurements.
    require(all(seconds(right, left) >= 0 for left, right in zip(edges, edges[1:]))
            and abs(seconds(edges[3], edges[2]) * 1000 - window["minimumMillisecondsCandidate"]) <= 1
            and abs(seconds(edges[4], edges[1]) * 1000 - window["maximumMillisecondsCandidate"]) <= 1,
            "key-window")
    age = seconds(start, acquired)
    wait = seconds(feedback_start, end)
    require(0 < age < 2 and seconds(start, trial_start) < review.dispatch_seconds and wait >= .5,
            "pulse-chronology")
    response = verify_turn(snapshot(before), snapshot(after), key, rates[key], pulse)
    expected_action = pulse.copy()
    if reused:
        expected_action["seedFeedback"] = dict(response, beforeSource=before["source"],
                                                afterSource=after["source"])
    error = heading_error(goal, after["bearing"])
    require(action == expected_action and event == dict(
        status="turning", position=after["position"], bearing=after["bearing"],
        acquired=after["acquired"], headingError=error, key=key, holdMs=hold), "action-log")
    require(abs(error) <= 4 or abs(error) < abs(chosen.error_degrees) - .5, "no-progress")
    return dict(key=key, **timing, startedAtUtc=start, completedAtUtc=end,
                upCallCompletedAtUtc=pulse["keyHoldWindows"][0]["upCallCompletedAtUtc"],
                releaseSucceeded=True, poseAgeAtCallSeconds=age, postCallWaitSeconds=wait,
                errorBeforeDegrees=chosen.error_degrees, errorAfterDegrees=error,
                expectedDegreesCandidate=response["expectedDegrees"],
                observedDegreesCandidate=response["observedDegrees"],
                positionDrift=response["positionDrift"])


def verify_visual(view, directory, target, frame, pulses, times):
    from scripts.physical_turn_visual_pair import verified_frame, visual_compare

    after = directory / "after"
    left, right = view / "image.png.json", after / "image.png.json"
    before, before_sha = zone.load(left)
    later, after_sha = zone.load(right)
    pre = before["capturedCompletedAtUtc"]
    post = later["capturedStartedAtUtc"]
    require(seconds(times[0][0], pre) > 0 and seconds(post, times[-1][1]) > 0
            and 0 < seconds(pulses[-1]["startedAtUtc"], pre) < 30, "visual-window")
    for receipt in (before, later):
        identity = receipt["targetBefore"]
        require(receipt["machine"] == target["hostName"] and identity["hwnd"] == target["hwnd"]
                and identity["pid"] == target["processId"]
                and str(identity["startTicks"]) == target["processStartUtcTicks"]
                and identity["sha256"].upper() == target["executableSha256"].upper(), "visual-owner")
    gap = seconds(post, pre)
    if gap > 30:
        # The capture harness cannot produce a valid visual.json past this limit.
        # Check both original PNGs individually without attributing a pixel change.
        _, _, original, first = verified_frame(view / "image.png", left)
        _, _, _, second = verified_frame(after / "image.png", right)
        require(original == frame and (first, second) == (before_sha, after_sha), "visual-report")
        return dict(status="unqualified", reason="capture-gap-over-30-seconds",
                    captureGapSeconds=gap, visibleViewChangeCandidate=None,
                    beforeReceiptSha256=first, afterReceiptSha256=second, **LIMITS)
    result = visual_compare(view / "image.png", after / "image.png", left, right)
    require(zone.load(directory / "visual.json")[0] == json.loads(json.dumps(result))
            and result["beforeImageSha256"] == frame and result["beforeReceiptSha256"] == before_sha
            and result["afterReceiptSha256"] == after_sha, "visual-report")
    return result


def replay(directory, *, basis=DEFAULT_BASIS, visual=False, wide_review=False):
    review = WIDE if wide_review is True else STANDARD
    directory = Path(directory)
    start, _ = zone.load(directory / "start.json")
    result, _ = zone.load(directory / "result.json")
    settled, _ = zone.load(directory / "settled.json")
    goal = start["goal"]
    require(type(goal) in (float, int) and math.isfinite(goal)
            and re.fullmatch("[0-9]{2,6}", start["review"]), "start")
    poses = rows(directory / "poses.jsonl")
    events = rows(directory / "events.jsonl")
    count = len(events)
    require(1 <= count <= min(review.max_pulses, CONTROLLER_MAX_PULSES)
            and len(poses) == 5 + count and len(result["actions"]) == count
            and {p.name for p in directory.glob("pulse-*.json")} ==
            {f"pulse-{i}.json" for i in range(1, count + 1)}, "unexpected-stream")
    initial, final = poses[2], poses[-3]
    require(start["start"] == plain(initial) and result["final"] == plain(final), "pose-log")
    context, summary, lua_xyz = read_context(directory / "lua/summary.json")
    target = summary["target"]
    unit = str(int(context["playerUnitId"][1:], 16))
    view = directory.parent / ("view-" + start["review"])
    owner, baseline, baseline_sha = verify_preflight(
        view.with_name(view.name + "-baseline") / "calibration-preflight.json")
    require(owner == target and baseline["unitKey"] == unit
            and math.dist(baseline["positionCandidate"], xyz(initial)) < .01
            and abs(heading_error(initial["bearing"], baseline["bodyBearingCandidate"])) < .1
            and math.dist(lua_xyz, xyz(initial)) < .02, "review-owner-or-pose")
    rates, bundle = verify_basis(Path(basis), result["binding"], target, unit)
    times = read_poses(poses, target, unit, ROOT / "artifacts")
    require(seconds(times[0][0], baseline["completedAtUtc"]) > 0
            and seconds(summary["nativeBefore"]["startedAtUtc"], times[0][1]) > 0
            and seconds(times[1][0], summary["nativeAfter"]["completedAtUtc"]) > 0
            and seconds(times[2][0], times[1][1]) >= .15, "pre-turn-order")
    max_drift = max(math.dist(xyz(initial), xyz(pose)) for pose in poses)
    require(max_drift < .02, "position-drift")
    stable(poses[1], initial)
    pulses = []
    for i, event in enumerate(events, 1):
        pulses.append(verify_pulse(
            directory / f"pulse-{i}.json", result["actions"][i - 1], event,
            poses[i + 1], poses[i + 2], goal, rates, target, result["binding"]["mode"] == "reused-seed",
            acquired=times[i + 1][1], feedback_start=times[i + 2][0], trial_start=times[2][1],
            review=review))
    require(seconds(times[-2][0], times[-3][1]) >= .35
            and seconds(times[-1][0], times[-2][1]) >= .25
            and seconds(times[-1][1], times[2][1]) <= CONTROLLER_MAX_SECONDS, "settle-order")
    drift, yaw = stable(*poses[-2:])
    for pose in poses[-3:]:
        stable(final, pose)
        require(choose_turn(pose["bearing"], goal, rates) is None, "goal-not-reached")
    require(settled["samples"] == [plain(p, settled=True) for p in poses[-2:]]
            and settled["status"] == "pass" and settled["maxXyzDrift"] == .05
            and settled["maxYawDriftDegrees"] == .5 and settled["xyzDrift"] == drift
            and settled["yawDriftDegrees"] == yaw, "settle-report")
    comparison = verify_visual(view, directory, target, start["frame"], pulses, times) if visual else None
    return dict(schemaVersion=1, evidenceKind="waypoints-supervised-turn-offline-replay/1",
                status="matching-turn-candidates", **LIMITS,
                reviewLimits=dict(maxDegrees=review.max_degrees, maxPulses=review.max_pulses,
                                  dispatchBeforeSeconds=review.dispatch_seconds),
                elapsedThroughSettleSeconds=seconds(times[-1][1], times[2][1]),
                preTurnContext=context, preflightSha256=baseline_sha, calibration=bundle,
                bindingMode=result["binding"]["mode"], rateDegreesPerMsCandidate=rates,
                goalDegrees=goal, initialBearingCandidate=initial["bearing"],
                finalBearingCandidate=final["bearing"], finalErrorDegrees=heading_error(goal, final["bearing"]),
                nativeSourceSha256=[p["sha"] for p in poses],
                nativeWindowsUtc=[dict(startedAtUtc=a, completedAtUtc=b) for a, b in times],
                pulses=pulses,
                maxDriftFromStart=max_drift, settledXyzDrift=drift, settledYawDriftDegrees=yaw,
                visualPair=comparison,
                qualification="Offline consistency only. Host call bounds and native pose candidates do "
                              "not prove game consumption, actor control, camera yaw or route clearance. "
                              "Lua context precedes the trial. Visual differences are separate.")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--basis", type=Path, default=DEFAULT_BASIS)
    parser.add_argument("--wide-review", action="store_true",
                        help="replay the 100-degree, five-pulse, 16s dispatch review instead of 35/3/10")
    parser.add_argument("--visual", action="store_true", help="also replay the separate PNG pair (Pillow)")
    parser.add_argument("--out", type=Path, help="new JSON file in an existing directory")
    args = parser.parse_args(argv)
    try:
        evidence = replay(args.directory, basis=args.basis, visual=args.visual,
                          wide_review=args.wide_review)
        output = json.dumps(evidence, indent=2, allow_nan=False)
        if args.out:
            with args.out.open("x", encoding="utf-8") as stream:
                stream.write(output + "\n")
        print(output)
        return 0
    except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError, OverflowError,
            ImportError, RuntimeError) as exc:
        print(json.dumps(dict(status="blocked", reason=str(exc), **LIMITS)))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
