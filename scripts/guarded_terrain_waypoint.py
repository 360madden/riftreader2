"""One guarded physical turn or local ground waypoint, with no automatic restart.

This is a bounded, reviewed local experiment. It intentionally requires an
existing physical calibration, verified foreground image, fresh survival
binding and explicit consent to both motion and one conditional defensive 4.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import physical_rift, physical_waypoints as wp, waypoint_watch_checkpoint as checkpoint
from scripts.capture_physical_telemetry_zone import native_zone
from scripts.physical_defense_window import (
    MAX_MONITOR, DefenseWindow, DefenseError, MotionInterrupted, _check, _load, last_input, terminal_feedback,
    verified_review,
)
from scripts.survival_live import _strict_object
from scripts.waypoint_grade_pulse import grade_pulse_limit
from scripts.waypoint_heading import approach_plan
from scripts.waypoint_motion_interlock import validate_release
from scripts.waypoint_terrain_feedback import TerrainFeedback


def _save(path, value):
    with path.open("x", encoding="utf-8") as out:
        json.dump(value, out, indent=2, allow_nan=False)


def _point(row):
    return wp.Position(*(row[k] for k in "xyz"))


def _new_pose(previous, current):
    _check(0 <= time.monotonic()-current.acquired <= 2, "stale-pose")
    if previous is not None:
        _check(previous.source != current.source and current.acquired > previous.acquired,
               "repeated-pose")


def _watch_veto(directory, review):
    """An additional veto on the same reviewed pixels. No signal grants clearance."""
    from scripts.waypoint_visual_risk import analyze
    cues = analyze(directory)
    _check(cues["imageSha256"].upper() == review["imageSha256"].upper(), "watch-image-changed")
    _check(not cues["signals"], "watch-review-blocked " + ", ".join(cues["signals"]))


class MotionGate:
    """Service every addon generation, including during reads, holds and settling.

    The foreground owner waits for an independent interlock release receipt
    before servicing a hazard. The sampler can publish the motion STOP at any
    point, including while the owner is inside a native operation.
    """
    def __init__(self, window, pool):
        self.window, self.pool = window, pool
        self.interrupted = False
        self.travel_closed = False
        self.pulses = 0
        self.walk_releases = 0
        self.turn_releases = 0
        self.watch_entry = None

    def check(self):
        w = self.window
        w._guard()
        w._drain()
        if w.stream.hazardous or w.stop.movement_file.exists():
            if not self.interrupted and not self.travel_closed and (w.stream.hazardous or w.native.alert):
                self.interrupted = True
                w.monitor(6.)
            raise wp.Stopped("Encounter or motion STOP. No route resumption.")
        _check(w.decision["action"] == "watch" and w.release is None, "unresolved-defense")

    def is_set(self):
        if self.window.stop.is_set():
            return True
        self.check()
        return False

    def require_reviewed_row(self):
        # caught_up checks freshness and ownership atomically without making
        # a new pending observation fatal to the defense stream. Even a benign
        # new row invalidates this movement decision.
        if not self.window.stream.caught_up(self.window.last):
            self.check()
            raise wp.Stopped("Observation changed before movement. Review required.")

    def idle(self):
        self.check()
        try:
            self.window.idle_check()
        except MotionInterrupted:
            self.check()
            raise
        except BaseException:
            # A simultaneous hit cannot convert a failed idle transaction
            # into a second request to an unverified owner.
            self.window.stop.set()
            raise
        approved = self.window.last
        self.check()
        # check() services attacks first, but may also consume a new passive
        # row whose target and ability were never checked for this motion.
        if self.window.last is not approved:
            raise wp.Stopped("Observation changed after idle check. Review required.")

    def wait(self, seconds):
        deadline = time.monotonic()+seconds
        while not self.is_set():
            remaining = deadline-time.monotonic()
            if remaining <= 0:
                return False
            self.window.stop.wait(min(.025, remaining))
        return True

    def observe_during(self, function, *args, **kwargs):
        self.check()
        task = self.pool.submit(function, *args, **kwargs)
        if function is checkpoint.checkpoints or function is checkpoint.select:
            # These two workers read only static map files. A hostile hit
            # need not wait for the mesh or be lost to an invalid guide.
            while not task.done():
                self.check()
                self.window.stop.wait(.025)
            self.check()
            return task.result()
        while not task.done():
            # The sampler has already revoked motion on a hazard. Drain in
            # order, but do not borrow a second native read lease for a
            # defense preflight until this one has returned successfully.
            self.window._guard()
            self.window._drain()
            self.window.stop.wait(.025)
        result = task.result()
        self.check()
        return result

    def move(self, dispatch, command, action, pose):
        w = self.window
        self.check()
        _check(not self.travel_closed and w.defend and w.remaining() >= 4 and self.pulses < 5
               and action.key in ("a", "d", "w") and type(action.hold_ms) is int
               and 20 <= action.hold_ms <= 150, "motion-budget")
        _check(Path(command[0]).absolute() == w.reader.absolute() and command[1] == "move-key"
               and "--no-focus" in command and "--execute" in command
               and (action.key != "w" or "--trace-xyz" in command), "unexpected-motion-request")
        self.idle()
        frame = w.last.frame
        point = _lua_position(frame, w.key)
        _check(wp.spatial_distance(point, pose.position) < wp.TURN_DRIFT_LIMIT, "lua-pose-disagreement")
        if self.pulses == 0 and self.watch_entry is not None:
            self.watch_entry(point)
        expected = pose.position.x, pose.position.y, pose.position.z
        _check(all(type(value) in (float, int) and abs(value) <= 1e7 for value in expected)
               and type(frame["sequence"]) is int and frame["sequence"] > 0, "invalid-motion-position")
        before = w.native.tick
        cmd = [*command, "--interlock-stop-file", str(w.stop.movement_file),
               "--expect-input-tick", str(before), "--owner-pid", str(w.native.owner[0]),
               "--owner-start-ticks", str(w.native.owner[1]), "--expect-player-key", str(w.key),
               "--max-health", str(w.maximum), "--expect-xyz", ",".join(repr(float(v)) for v in expected)]
        # Reading the desktop tick can overlap publication of a hit or
        # a new passive frame. Compare the exact idle approval afterwards.
        w._guard()
        selected_at = time.monotonic()
        self.require_reviewed_row()
        # STOP may have arrived during the comparison. Native admission
        # rechecks both the input tick and the motion stop through release.
        w._authority()
        _check(0 <= time.monotonic()-pose.acquired < 2 and w.remaining() >= 3.5,
               "pose-or-review-expired")
        self.pulses += 1
        try:
            completed, tick, withheld, drift, sent = self._deliver(
                dispatch, cmd, action, pose, frame["sequence"], selected_at, before, expected)
        except BaseException:
            # A caller may catch the error before the owner exits. Neither
            # motion nor defense may reuse an uncertain key or handoff.
            w.stop.set()
            raise
        if withheld:
            self.interrupted = True
            w.monitor(6.)
            if drift:
                raise wp.Stopped("Player moved before key-down. Travel remains stopped.")
            raise wp.Stopped("Player left idle before movement. Travel remains stopped.")
        w.native.tick = tick
        self.check()
        if sent:
            if action.key == "w":
                self.walk_releases += 1
            else:
                self.turn_releases += 1
        return completed

    def _deliver(self, dispatch, cmd, action, pose, sequence, selected_at, before, expected):
        w = self.window
        task = self.pool.submit(dispatch, cmd, action)
        # No unrelated input or attack until this pulse has a verified release.
        fault = None
        while not task.done():
            if fault is None:
                try:
                    w._drain()
                except BaseException as exc:
                    w.stop.set()
                    fault = exc
            time.sleep(.015)
        completed = task.result()
        receipt = json.loads(completed.stdout, object_pairs_hook=_strict_object)
        _save(w.root / f"delivery-{self.pulses}.json", receipt)
        from scripts.waypoint_defense import _json
        handoff = dict(schema="rr2.motion-handoff/1", index=self.pulses, key=action.key,
                       holdMs=action.hold_ms, exitCode=completed.returncode,
                       expectedPosition=asdict(pose.position), luaSequence=sequence,
                       luaSelectedAt=selected_at,
                       canonicalReceiptSha256=hashlib.sha256(_json(receipt).encode()).hexdigest().upper(),
                       validationUtc=None, recheckedInputTick=None, recheckedAtUtc=None)
        try:
            if fault is not None:
                raise fault
            expected_exit = 2 if receipt.get("status") in ("blocked", "input-uncertain") else 0
            _check(completed.returncode == expected_exit, "motion-exit-disagreement")
            drift = receipt.get("reason") == "interlock-position-changed-before-admission"
            withheld = drift or receipt.get("reason") == "interlock-idle-changed-before-admission"
            if withheld:
                w.stop.release_motion()
            now = datetime.now(timezone.utc)
            handoff["validationUtc"] = now.isoformat()
            pins = dict(target=w.target, unit_key=w.key, max_health=w.maximum,
                        owner=w.native.owner, stop_file=w.stop.movement_file, input_tick=before,
                        key=action.key, hold_ms=action.hold_ms, now=now)
            if drift:
                from scripts.waypoint_motion_interlock import validate_position_veto
                tick = validate_position_veto(receipt, **pins, expected_position=expected)
            elif withheld:
                from scripts.waypoint_motion_interlock import validate_withheld
                tick = validate_withheld(receipt, **pins)
            else:
                tick = validate_release(receipt, **pins, expected_position=expected,
                                        hazard=w.stream.hazardous and w.stop.movement_file.exists())
            observed = last_input()
            handoff.update(recheckedInputTick=observed, recheckedAtUtc=datetime.now(timezone.utc).isoformat())
            if withheld:
                _check(tick == before == observed, "external-input-at-motion-veto")
            else:
                _check(tick == observed, "external-input-after-motion")
        finally:
            _save(w.root / f"handoff-{self.pulses}.json", handoff)
        return completed, tick, withheld, drift, receipt["windowsInputInserted"] is True


class GuardedAdapter(wp.PhysicalAdapter):
    gate = latest = expected = None
    forward_limit = 150

    def attach(self, gate, terrain):
        _check(self.gate is None and self.target == gate.window.target
               and self.unit_key == str(gate.window.key)
               and terrain.model["host"].casefold() == self.host.casefold(), "motion-binding")
        self.gate, self.terrain = gate, terrain
        self.goal = self.anchor = None
        self.turns = 0

    def read(self, *, include_target=False):
        if self.gate is None:
            return super().read(include_target=include_target)
        _check(not include_target, "self-only")
        pose = self.gate.observe_during(super().read)
        _new_pose(self.latest, pose)
        height = self.terrain.check(pose.position)
        if self.gate.pulses == 0 and self.gate.watch_entry is not None:
            self.gate.watch_entry(pose.position)
        if self.expected is not None:
            _check(wp.spatial_distance(pose.position, self.expected) < .020, "trace-pose-disagreement")
            self.expected = None
        if self.goal is None and self.anchor is not None:
            _check(wp.spatial_distance(pose.position, self.anchor) < wp.TURN_DRIFT_LIMIT, "turn-displacement")
        self.latest = pose
        path = self.gate.window.root / "poses.jsonl"
        with path.open("a", encoding="utf-8") as out:
            out.write(json.dumps(dict(**asdict(pose), terrain=height,
                                      sha256=hashlib.sha256(Path(pose.source).read_bytes()).hexdigest().upper()),
                                 allow_nan=False)+"\n")
        return pose

    def _dispatch_pulse(self, command, action):
        return self.gate.move(super()._dispatch_pulse, command, action, self.latest)

    def pulse(self, action, *, focus):
        _check(self.gate is not None and focus is False and self.anchor is not None, "unreviewed-pulse")
        start = self.latest.position
        angle = abs(wp.heading_error(self.desired, self.latest.bearing))
        if action.key in ("a", "d"):
            _check(self.goal is None or self.forward_limit > 100, "separate-turn-required-at-grade")
            _check(angle <= (100 if self.goal is None else 35)
                   and self.turns < (5 if self.goal is None else 2), "reviewed-turn-limit")
            self.turns += 1
            return super().pulse(action, focus=False)
        _check(action.key == "w" and self.goal is not None and angle <= 4, "forward-heading")
        _check(type(action.hold_ms) is int and action.hold_ms <= self.forward_limit, "forward-grade-cap")
        model = self.terrain.predict(start, self.goal, action, self.calibrations(self.latest)["w"])
        index = self.gate.pulses+1
        path = self.gate.window.root / f"measured-{index}.json"
        receipt = super().pulse(action, focus=False, measurement_path=path, trace_xyz=True)
        feedback = receipt["xyzFeedback"]
        points = [_point(feedback["beforeXYZ"]), *map(_point, receipt["xyzTrace"]["samples"]),
                  _point(feedback["afterXYZ"])]
        self.expected = points[-1]
        trace = self.terrain.trace(start, self.goal, points, leg_start=self.anchor, max_travel=model["maxTravel"])
        _save(path.with_name(f"terrain-{index}.json"), dict(model=model, trace=trace))
        return receipt


def _lua_position(frame, key):
    p = frame["player"]
    _check(p["id"].lower() == f"u{key:016x}" and p["player"] is True, "lua-pose-disagreement")
    return wp.Position(*(float(p["coord"+a]) for a in "XYZ"))


def _verify_player(pose, frame, key):
    _check(wp.spatial_distance(_lua_position(frame, key), pose.position) <= .02,
           "lua-pose-disagreement")


def _goal(adapter, start, goal, angle):
    _check((goal is None) != (angle is None), "one-destination-required")
    adapter.goal, adapter.anchor = goal, start.position
    if goal is not None:
        _check(.30 < wp.planar_distance(start.position, goal) <= 3.25, "local-distance-limit")
        angle = math.degrees(math.atan2(goal.x-start.position.x, goal.z-start.position.z))
    _check(math.isfinite(angle) and -180 <= angle <= 180
           and abs(wp.heading_error(angle, start.bearing)) <= (100 if goal is None else 35),
           "local-turn-limit")
    adapter.desired = angle


def _watch_entry(rows, point, terrain, selected, *, interior, reacquire, **variant):
    """Require one guide and the same entry type across all pre-input observations."""
    def match(position):
        if reacquire:
            row, inside = checkpoint.reacquire(rows, position)
            _check(inside is interior, "changed-watch-entry-kind")
            return row
        return checkpoint.locate(rows, position, interior=True)

    row = match(point)
    _check(checkpoint.confirm(row, terrain, **variant) == selected, "changed-interior-guide")

    def verify(position):
        _check(wp.spatial_distance(position, point) <= .02,
               "watch-interior-moved" if interior else "watch-anchor-moved")
        _check(match(position) == row, "changed-watch-guide")
        terrain.check(position)
        if interior:
            return checkpoint.interior_projection(row, position)
    return verify


def _verify_turn_watch(gate, start, angle, result, settled, latest):
    """Only a released, stationary A/D stage can enter a turn watch."""
    samples = settled.get("samples")
    _check(result["status"] == "facing" and result["allPulsesReleased"] is True
           and 1 <= gate.turn_releases == gate.pulses <= 5 and gate.walk_releases == 0
           and all(a.get("keys") in (["a"], ["d"]) and a.get("windowsInputInserted") is True
                   for a in result["actions"])
           and isinstance(samples, list) and len(samples) == 2
           and samples[0]["acquired"] < samples[1]["acquired"] == latest.acquired
           and samples[1]["position"] == asdict(latest.position) and samples[1]["bearing"] == latest.bearing
           and all(wp.spatial_distance(start.position, _point(s["position"])) < wp.TURN_DRIFT_LIMIT
                   and abs(wp.heading_error(angle, s["bearing"])) <= 4 for s in (result, *samples)),
           "unverified-turn-watch")


def run_stage(adapter, window, terrain, zone, *, goal=None, angle=None, damp_lane=False, approach=False,
              next_watch_root=None, watch_interior=False, seam_detour=False, west_bypass=False,
              watch_reacquire=False, post_arrival_watch_seconds=0, post_stage_watch_seconds=0):
    """Run one stage under a current authorization. Arrival never starts another."""
    _check(type(approach) is bool and (not approach or (goal is None and angle is None)), "mixed-approach")
    _check(type(post_arrival_watch_seconds) is int and 0 <= post_arrival_watch_seconds <= MAX_MONITOR
           and (not post_arrival_watch_seconds or window.defend is True and angle is None),
           "invalid-arrival-watch")
    _check(type(post_stage_watch_seconds) is int and 0 <= post_stage_watch_seconds <= MAX_MONITOR
           and (not post_stage_watch_seconds or approach and window.defend is True and not post_arrival_watch_seconds),
           "invalid-stage-watch")
    _check(type(damp_lane) is bool and (not damp_lane or goal is not None or approach), "lane-requires-station")
    _check(type(watch_interior) is bool and (not watch_interior or next_watch_root is not None),
           "invalid-watch-interior")
    _check(type(watch_reacquire) is bool and
           (not watch_reacquire or (next_watch_root is not None and not watch_interior)), "invalid-watch-reacquire")
    _check(type(seam_detour) is bool and (not seam_detour or next_watch_root is not None),
           "invalid-seam-detour")
    _check(type(west_bypass) is bool and (not west_bypass or (next_watch_root is not None and not seam_detour)),
           "invalid-west-bypass")
    _check(next_watch_root is None or (approach and terrain is None and zone == checkpoint.ZONE
           and adapter.host == "LEGION"), "invalid-watch-checkpoint")
    with ThreadPoolExecutor(max_workers=1) as pool:
        gate = MotionGate(window, pool)

        def log(event):
            with (window.root / "events.jsonl").open("a", encoding="utf-8") as out:
                out.write(json.dumps(event, allow_nan=False)+"\n")

        zone_read = gate.observe_during(native_zone, adapter.selection, window.root, "zone",
                                        read=physical_rift.read_native)
        _check(zone_read["zoneIdCandidate"] == zone, "zone-changed")
        details = {}
        if next_watch_root is not None:
            # Select once from this window's own addon observation. Recheck
            # both native poses on the reconstructed terrain before any pulse.
            variant = dict(seam_detour=seam_detour, west_bypass=west_bypass)
            if watch_reacquire or watch_interior:
                rows = gate.observe_during(checkpoint.checkpoints, next_watch_root, **variant)
            gate.require_reviewed_row()
            selected_at = time.monotonic()
            frame = window.last.frame
            point = _lua_position(frame, window.key)
            if watch_reacquire:
                _, watch_interior = checkpoint.reacquire(rows, point)
                details["watchReacquire"] = True
            terrain, details["watchCheckpoint"] = gate.observe_during(
                checkpoint.select, next_watch_root, point, interior=watch_interior, **variant)
            selected = details["watchCheckpoint"]
            for field, enabled in (("seamDetour", seam_detour), ("westBypass", west_bypass)):
                _check(selected.get(field) is True if enabled else field not in selected, "changed-seam-choice")
            if watch_interior or watch_reacquire:
                gate.watch_entry = _watch_entry(rows, point, terrain, selected, interior=watch_interior,
                                               reacquire=watch_reacquire, **variant)
                claim = "watchInterior" if watch_interior else "watchAnchor"
                details[claim] = dict(luaPosition=asdict(point), luaSequence=frame["sequence"],
                                      luaSelectedAt=selected_at)
        adapter.attach(gate, terrain)
        first, start = wp.read_stationary_pair(adapter, gate)
        _verify_player(start, window.last.frame, window.key)
        if watch_interior or watch_reacquire:
            gate.watch_entry(first.position)
            projection = gate.watch_entry(start.position)
            if watch_interior:
                details["watchInterior"]["nativeProjection"] = projection
        else:
            _check(wp.planar_distance(start.position, terrain.origin) <= .30, "unexpected-start")
        adapter.forward_limit = grade_pulse_limit(terrain.model) if approach else 150
        if approach:
            station = terrain.goal(terrain.length)
            plan = approach_plan(start.position, start.bearing, station, adapter.turn_rates(),
                                 forward_limit=adapter.forward_limit, split_long_turns=seam_detour or west_bypass)
            details["approach"] = plan
            if plan["action"] == "face":
                angle, damp_lane = plan["heading"], False
            else:
                goal = station
        _goal(adapter, start, goal, angle)
        if goal is None:
            # The ordinary stationary tolerance is wider than an in-place turn permits.
            _check(wp.spatial_distance(first.position, start.position) < wp.TURN_DRIFT_LIMIT,
                   "turn-preflight-displacement")
        if next_watch_root is not None:
            details["entryHeadingTrim"] = damp_lane and goal is not None and adapter.forward_limit > 100
        watch_seconds = post_stage_watch_seconds or (post_arrival_watch_seconds if goal is not None else 0)
        watch_name = "postTurnWatch" if goal is None else "postArrivalWatch"
        if watch_seconds:
            details[watch_name+"Seconds"] = watch_seconds
        _save(window.root / "start.json",
              dict(start=asdict(start), goal=asdict(goal) if goal is not None else None,
                   heading=adapter.desired, zone=zone_read, binding=adapter.binding, laneTurnDamping=damp_lane,
                   review=window.review["imageSha256"], terrain=terrain.model, positionInterlock=True, **details))
        gate.idle()
        if not window.defend:
            return dict(status="observed-only", start=asdict(start.position), bearing=start.bearing,
                        heading=adapter.desired, inputSent=False, **details)
        budget = wp.TripBudget(time.monotonic())
        if goal is None:
            final, turns = wp.align_heading(adapter, angle, start, gate, gate, budget, log, focus=False)
            result = dict(status="facing", position=asdict(final.position), bearing=final.bearing,
                          headingError=wp.heading_error(angle, final.bearing), pulses=len(turns),
                          actions=turns, allPulsesReleased=True)
        else:
            entry_trim = details.get("entryHeadingTrim", False)
            result = wp.run_leg(adapter, goal.x, goal.z, gate, log, focus=False, reservation=gate,
                                budget=budget, face_waypoints=True, goal_y=goal.y,
                                maximum_pulse_ms=adapter.forward_limit,
                                entry_trim=entry_trim,
                                reviewed_heading=adapter.desired if watch_reacquire and entry_trim else None,
                                lane_bearing=terrain.model["bearing"] if damp_lane else None,
                                arrival_bounds=wp.ArrivalBounds.independent_reads(
                                    horizontal_error=.01, height_error=.020327))
        _save(window.root / "result.json", result)
        settled = wp.verify_stopped_pose(adapter, after=result["status"], stop=gate)
        _save(window.root / "settled.json", settled)
        _check(settled["status"] == "pass" and result["allPulsesReleased"]
               and result["pulses"] == gate.pulses, "unverified-stop")
        gate.check()
        _verify_player(adapter.latest, window.last.frame, window.key)
        gate.idle()
        if watch_seconds:
            if goal is None:
                _verify_turn_watch(gate, start, angle, result, settled, adapter.latest)
            else:
                _check(result["status"] == "arrived" and result["allPulsesReleased"] is True
                       and type(result["movementPulses"]) is int
                       and 1 <= result["movementPulses"] == gate.walk_releases <= gate.pulses,
                       "unverified-walking-arrival")
            gate.travel_closed = True
            settled_pose = adapter.latest
            print(json.dumps(dict(status="settled", final=False, position=result["position"],
                                  outputDir=str(window.root), automaticResume=False)), file=sys.stderr, flush=True)
            details[watch_name] = window.finish_after_arrival(
                watch_seconds, lambda frame: _verify_player(settled_pose, frame, window.key),
                **({"turn": True} if goal is None else {}))
        else:
            if post_arrival_watch_seconds:  # An approach may require a standalone turn.
                details["postArrivalWatch"] = dict(status="skipped-turn", requestedSeconds=post_arrival_watch_seconds)
            window.finish_motion()
        gate.check()
        return dict(details, **{k: result[k] for k in ("status", "position", "bearing", "pulses", "distance",
                                                 "headingError", "allPulsesReleased") if k in result})


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", type=Path, required=True)
    parser.add_argument("--session-file", type=Path, required=True)
    coverage = parser.add_mutually_exclusive_group()
    coverage.add_argument("--coverage-sha256", help="Matched four-band survival scope hint")
    coverage.add_argument("--compact-coverage", action="store_true", help="Use up to eight fixed 8 MiB bands")
    coverage.add_argument("--packed-coverage", action="store_true", help="Use up to 64 fixed 1 MiB bands")
    coverage.add_argument("--publisher-ring", action="store_true", help="Require the RR2Casting publisher ring")
    parser.add_argument("--local-identity-1182", action="store_true",
                        help="Require two fresh local Win32 identity checks per process selection on build 1182")
    parser.add_argument("--unit-key", type=int, required=True)
    parser.add_argument("--max-health", type=int, required=True)
    parser.add_argument("--zone-id", required=True)
    parser.add_argument("--basis-sha256", required=True)
    parser.add_argument("--review-dir", type=Path, required=True)
    parser.add_argument("--reviewed-image-sha256", required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--floor", type=Path)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--west-root", type=Path,
                        help="Recompute the pinned West mesh and anchor distances from this archive")
    source.add_argument("--seam-root", type=Path,
                        help="Check the pinned four-tile seam using this archive and its seam-01/terrain.obj")
    source.add_argument("--watch-root", type=Path,
                        help="Check the pinned Watch approach using this archive and watch-01/terrain.obj")
    source.add_argument("--next-watch-root", type=Path,
                        help="With --approach, match one fresh LEGION position to a surveyed lane. "
                             "Omit all manual lane arguments. Stops before bridge.")
    entry = parser.add_mutually_exclusive_group()
    entry.add_argument("--watch-interior", action="store_true",
                       help="Start a new reviewed Watch stage strictly inside one surveyed approach lane "
                            "after an interruption. Requires --next-watch-root and --approach.")
    entry.add_argument("--watch-reacquire", action="store_true",
                       help="For one new reviewed approach stage, match a fresh pose to either a single "
                            "checkpoint or a single lane interior. Never resume a previous run.")
    variant = parser.add_mutually_exclusive_group()
    variant.add_argument("--seam-detour", action="store_true",
                         help="With --next-watch-root, skirt the steep seam. Separate turns of 100 ms or more.")
    variant.add_argument("--west-bypass", action="store_true",
                         help="With --next-watch-root, use the 36-leg route west of boulder 106. "
                              "Separate turns of 100 ms or more. Keep the same stop before the bridge.")
    parser.add_argument("--reference", nargs=2, action="append", metavar=("FILE", "SHA256"))
    parser.add_argument("--origin", nargs=3, type=float, metavar=("X", "Y", "Z"))
    parser.add_argument("--lane-bearing", type=float)
    parser.add_argument("--lane-length", type=float)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--turn-to", type=float)
    action.add_argument("--station", type=float)
    action.add_argument("--approach", action="store_true",
                        help="Choose one turn-only or grade-limited walking stage to the lane end from the fresh pose")
    parser.add_argument("--damp-lane-turn", action="store_true",
                        help="Shorten a small first correction across the surveyed lane by up to 8 ms")
    parser.add_argument("--execute", action="store_true", help="Execute this single reviewed movement stage")
    parser.add_argument("--defend", action="store_true", help="Confirm top-row 4 is the authorized Sweeping Strike")
    watch = parser.add_mutually_exclusive_group()
    watch.add_argument("--post-arrival-watch-seconds", type=int, default=0, metavar="N",
                       help="After a settled walk, keep this same defense owner for up to N whole seconds "
                            "(1-24, default off). Uses only the original review. Never resumes movement.")
    watch.add_argument("--post-stage-watch-seconds", type=int, default=0, metavar="N", choices=range(1, MAX_MONITOR+1),
                       help="With --approach, keep the same bounded defense watch after a verified turn or walk "
                            "(1-24 seconds, default off). Never renews the review or resumes movement.")
    args = parser.parse_args(argv)
    if args.execute != args.defend:
        parser.error("Supply both --execute and --defend or neither for a read-only preflight")
    if args.post_stage_watch_seconds and not (args.defend and args.approach):
        parser.error("--post-stage-watch-seconds needs --approach, --execute and --defend")
    if not 0 <= args.post_arrival_watch_seconds <= MAX_MONITOR or (
            args.post_arrival_watch_seconds and (not args.defend or args.turn_to is not None)):
        parser.error("--post-arrival-watch-seconds needs 1-24, --execute, --defend and a walking destination")
    if args.damp_lane_turn and args.station is None and not args.approach:
        parser.error("--damp-lane-turn requires --station or --approach")
    lane = (args.floor, args.reference, args.origin, args.lane_bearing, args.lane_length)
    if args.next_watch_root is None:
        if args.watch_interior:
            parser.error("--watch-interior requires --next-watch-root")
        if args.watch_reacquire:
            parser.error("--watch-reacquire requires --next-watch-root")
        if args.seam_detour:
            parser.error("--seam-detour requires --next-watch-root")
        if args.west_bypass:
            parser.error("--west-bypass requires --next-watch-root")
        if any(v is None for v in lane):
            parser.error("Provide --floor, --reference, --origin, --lane-bearing and --lane-length")
    elif not args.approach or args.zone_id != checkpoint.ZONE or any(v is not None for v in lane):
        parser.error("--next-watch-root requires --approach in Sanctum Watch without manual lane arguments")
    window = None
    try:
        terrain = None
        if args.next_watch_root is None:
            _check(0 < args.lane_length <= 4 and math.isfinite(args.lane_bearing), "invalid-lane")
            refs = [(Path(path), pin) for path, pin in args.reference]
            terrain = TerrainFeedback(args.floor, refs, wp.Position(*args.origin), args.lane_bearing,
                                      args.lane_length, lateral=1., padding=1.75,
                                      west_root=args.west_root, seam_root=args.seam_root, watch_root=args.watch_root)
        goal = None if args.station is None else terrain.goal(args.station)
        data = _load(args.target.absolute())
        target = data.get("target", data)
        session = args.session_file.read_text(encoding="ascii").strip()
        review = verified_review(args.review_dir.absolute(), target, args.reviewed_image_sha256)
        if args.next_watch_root is not None:
            _watch_veto(args.review_dir.absolute(), review)
        adapter = GuardedAdapter(target["hostName"], target["processId"], local_1182=args.local_identity_1182)
        _check(adapter.target == target and adapter.basis_sha == args.basis_sha256.upper()
               and adapter.unit_key == str(args.unit_key), "changed-calibration-or-target")
        window = DefenseWindow(target, session, args.unit_key, args.max_health, args.output_dir.absolute(),
                               physical_rift._native_reader_path().absolute(), review, defend=args.defend,
                               coverage_sha256=args.coverage_sha256, local_1182=args.local_identity_1182,
                               compact=args.compact_coverage, packed=args.packed_coverage,
                               **({"ring": True} if args.publisher_ring else {}))
        with window as active:
            window = active
            result = run_stage(adapter, active, terrain, args.zone_id, goal=goal, angle=args.turn_to,
                               damp_lane=args.damp_lane_turn, approach=args.approach,
                               next_watch_root=args.next_watch_root, watch_interior=args.watch_interior,
                               seam_detour=args.seam_detour, west_bypass=args.west_bypass,
                               watch_reacquire=args.watch_reacquire,
                               post_arrival_watch_seconds=args.post_arrival_watch_seconds,
                               post_stage_watch_seconds=args.post_stage_watch_seconds)
        # STOP or a native motion veto can arrive during shutdown, also on
        # a plain walk, a turn without a watch, or a read-only preflight.
        window.check_closed()
        _check(not window.stream.hazardous and not window.stop.movement_file.exists(), "post-action-hazard")
        print(json.dumps(dict(result, **terminal_feedback(window), navigationQualified=False)))
        return 0
    except (ValueError, KeyError, TypeError, OSError, RuntimeError, AttributeError, OverflowError) as exc:
        print(json.dumps(dict(status="halted", reason=str(exc)[:200], **terminal_feedback(window))))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
