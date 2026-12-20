"""One supervised build 1182 defense window on a pinned local RIFT player.

The native child checks a fresh player bracket for every request. The Python
owner retains the physical reservation and consumes all addon updates in order.
Monitoring is read-only by default. A live window never starts another window.
"""
from __future__ import annotations

import argparse
from contextlib import ExitStack
import ctypes
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import queue
import socket
import subprocess
import sys
import threading
import time

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import physical_rift, physical_waypoints as wp
from scripts.continuous_move import _create_stop, _owner_start_ticks
from scripts.nav_physical_reservation import PhysicalClientReservation
from scripts.observe_gpu import capture_gpu
from scripts.observe_physical import _plain_path
from scripts.physical_reservation_preflight import selected_identity
from scripts.physical_survival_stream import SurvivalStream
from scripts.physical_survival_wire import MAX_SECONDS
from scripts.physical_turn_visual_pair import read_frame
from scripts.survival_live import _strict_object
from scripts.waypoint_defense import WaypointDefense, _ready

TICKS_PER_SECOND = 10_000_000
DOTNET_EPOCH = 621355968000000000
MAX_REVIEW = 30
MAX_PULSE = .150
MAX_MONITOR = 24
IDLE_INTERVAL = .75
ARRIVAL_CLOSE_RESERVE = 3


class DefenseError(ValueError):
    pass


class MotionInterrupted(DefenseError):
    """A hazard revoked idle motion without a failed owner or receipt check."""


def _check(value, reason):
    if not value:
        raise DefenseError(reason)


def utc_ticks():
    return time.time_ns() // 100 + DOTNET_EPOCH


def arrival_budget(seconds, review_ticks, started_ticks):
    """Whole seconds left after reserving the final idle, trailing reads and shutdown."""
    _check(type(seconds) is int and 1 <= seconds <= MAX_MONITOR
           and type(review_ticks) is type(started_ticks) is int
           and 0 < review_ticks <= started_ticks < review_ticks+MAX_REVIEW*TICKS_PER_SECOND,
           "invalid-arrival-watch")
    remaining = (review_ticks+MAX_REVIEW*TICKS_PER_SECOND-started_ticks)//TICKS_PER_SECOND
    return min(seconds, max(0, remaining-ARRIVAL_CLOSE_RESERVE))


def last_input():
    state = (ctypes.c_uint32 * 2)(8, 0)
    _check(ctypes.windll.user32.GetLastInputInfo(ctypes.byref(state)), "last-input-unavailable")
    return state[1]


def _load(file):
    _plain_path(file)
    _check(file.stat().st_size <= 1048576, "oversized-input")
    return json.loads(file.read_bytes(), object_pairs_hook=_strict_object)


def _review_metadata(proof, row, target, digest, now, tick):
    expected = (target["processId"], int(target["processStartUtcTicks"]),
                target["executableSha256"].upper(), target["hwnd"])
    for name in ("targetBefore", "targetAfter"):
        pin = proof[name]
        _check((pin["pid"], pin["startTicks"], pin["sha256"].upper(), pin["hwnd"]) == expected
               and pin["foreground"] is True and pin["isCloaked"] is False, "review-target")
    _check(row["target"] == target and proof["requestedBackend"] == "wgc"
           and proof["machine"] == target["hostName"]
           and row["imageSha256"].upper() == digest.upper() == proof["imageSha256"].upper()
           and row["status"] == "verified-awaiting-visual-review"
           and row["inputTick"] == tick and type(tick) is int and 0 <= tick < 2**32,
           "review-intervention-or-mismatch")
    start, remainder = physical_rift._utc_tick_order_key(proof["capturedStartedAtUtc"])
    delta = start - datetime(1970, 1, 1, tzinfo=timezone.utc)
    captured = DOTNET_EPOCH + (delta.days*86400 + delta.seconds)*TICKS_PER_SECOND + delta.microseconds*10 + remainder
    _check(type(row["reviewTicks"]) is int and target["hwnd"] > 0
           and expected[1] < row["reviewTicks"] <= captured <= now
           and now-row["reviewTicks"] <= MAX_REVIEW*TICKS_PER_SECOND, "expired-review")


def verified_review(directory, target, digest):
    image = directory / "image.png"
    _plain_path(image)
    proof, _, actual = read_frame(image, directory / "image.png.json")
    _check(actual.upper() == digest.upper(), "unreviewed-image")
    row = _load(directory / "review.json")
    _review_metadata(proof, row, target, digest, utc_ticks(), last_input())
    return row


def capture_review(directory, target):
    """Read only. Do not restore the game, request focus or approve the result."""
    before = last_input()
    started = utc_ticks()
    result = capture_gpu(target["hostName"], directory, physical_pid=target["processId"])
    _check(result.get("status") == "verified-awaiting-visual-review", result.get("reason", "capture-failed"))
    result.update(inputTick=before, reviewTicks=started)
    proof = _load(directory / "image.png.json")
    _review_metadata(proof, result, target, result["imageSha256"], utc_ticks(), last_input())
    with (directory / "review.json").open("x", encoding="utf-8") as out:
        json.dump(result, out, allow_nan=False)
    return result


class StopSignal(threading.Event):
    """Owner STOP revokes both inputs. A hazard revokes movement separately."""
    def __init__(self, root):
        super().__init__()
        self.stop_file = root / "owner.stop"
        self.movement_file = root / "motion.stop"

    def release_motion(self, *_):
        _create_stop(self.movement_file)

    def set(self, *_):
        super().set()
        try:
            _create_stop(self.stop_file)
        finally:
            self.release_motion()


def _same_receipt(r, target, key, maximum, review, tick, owner, stop_file, *, operation, sent, now):
    t = r["target"]
    identity = (t["machineName"], t["processId"], t["processStartUtcTicks"],
                t["executableSha256"].upper(), int(t["windowHandle"], 16), t["executablePath"].casefold())
    expected = (target["hostName"], target["processId"], int(target["processStartUtcTicks"]),
                target["executableSha256"].upper(), target["hwnd"], target["executablePath"].casefold())
    _check(identity == expected and t["isForeground"] is True and r["playerKey"] == str(key)
           and r["owner"] == {"processId": owner[0], "processStartUtcTicks": owner[1]}
           and r["stopFile"] == str(stop_file) and r["operation"] == operation
           and r["reviewTicks"] == review["reviewTicks"] and r["reviewedInputTick"] == tick,
           "foreign-defense-receipt")
    alert = r["status"] == "guard-alert"
    _check((alert and not sent and operation == "idle-check" and r["reason"] == "combat-or-health-changed"
            or r["status"] == ("completed" if sent else "ready") and r["reason"] is None)
           and r["inputSent"] is sent and r["keyDownInserted"] is sent
           and r["releaseSucceeded"] is True and r["desktopInputsDown"] == []
           and r["responseVerified"] is False and r["holdMilliseconds"] == 40, "unconfirmed-release")
    sampled = physical_rift._utc_tick_order_key(r["sampledAtUtc"])[0]
    _check(0 <= (now-sampled).total_seconds() <= .6, "stale-native")
    _check(r["maximumHealth"] == maximum and type(r["health"]) is int
           and 0 < r["health"] <= maximum, "invalid-health")
    if operation == "idle-check":
        _check(not sent and r["selectedTargetKeyBefore"] == "0" and type(r["combat"]) is bool
               and (r["combat"] or r["health"] < maximum) == alert, "not-idle")
    else:
        _check(operation == "defend-4" and r["combat"] is True, "not-in-combat")
    if sent:
        down, up = (physical_rift._utc_tick_order_key(r[k])[0] for k in ("insertedAtUtc", "releasedAtUtc"))
        _check(sampled <= down < up <= now and (up-down).total_seconds() <= MAX_PULSE
               and type(r["releasedInputTick"]) is int and r["releaseFallback"] == "not-needed-foreground",
               "unconfirmed-strike-timing")


class _NativeWindow:
    def __init__(self, reader, target, key, maximum, review, stop, defend):
        self.target, self.key, self.maximum = target, key, maximum
        self.review, self.stop = review, stop
        self.owner = (os.getpid(), _owner_start_ticks())
        self.tick = review["inputTick"]
        self.logs = []
        self.ended = False
        self.alert = False
        self.process = None
        self.args = [str(reader), "player-action", "--operation", "defend-4", "--standby", "--json",
                     "--expected-host", target["hostName"], "--pid", str(target["processId"]),
                     "--expect-start-ticks", target["processStartUtcTicks"],
                     "--expect-sha256", target["executableSha256"], "--expect-hwnd", hex(target["hwnd"]),
                     "--expect-player-key", str(key), "--expect-target-key", "0", "--max-health", str(maximum),
                     "--owner-pid", str(self.owner[0]), "--owner-start-ticks", str(self.owner[1]),
                     "--stop-file", str(stop.stop_file), "--review-ticks", str(review["reviewTicks"]),
                     "--expect-input-tick", str(self.tick)]
        if defend:
            self.args.append("--execute")

    def _read(self):
        try:
            for line in iter(self.process.stdout.readline, b""):
                self.lines.put(line)
        finally:
            self.lines.put(None)

    def __enter__(self):
        self.lines = queue.SimpleQueue()
        self.process = subprocess.Popen(self.args, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                        creationflags=subprocess.CREATE_NO_WINDOW)
        self.reader = threading.Thread(target=self._read, name="rr2-native-receipts", daemon=True)
        self.reader.start()
        try:
            self.call(None)
        except BaseException:
            self.__exit__(*sys.exc_info())
            raise
        return self

    def __exit__(self, kind, *_):
        if kind:
            self.stop.set()
        try:
            if not self.ended and self.process.poll() is None:
                self.process.stdin.write(b"close\n")
                self.process.stdin.flush()
        except OSError:
            pass
        finally:
            self.process.stdin.close()
            # Do not kill a child in its release path. It is also bounded by
            # the review, read lease, cancellation and stdin deadlines.
            code = self.process.wait()
            self.reader.join()
            self.process.stdout.close()
        if kind is None:
            _check(code == 0 and self.lines.get_nowait() is None, "unverified-controller-cleanup")

    def call(self, message, *, before_strike=None):
        _check(not self.stop.is_set() and not self.stop.stop_file.exists() and not self.ended, "stopped")
        _check(not self.alert or message is not None and not message.startswith("idle "), "motion-revoked")
        _check(last_input() == self.tick, "external-input")
        sent = message is not None and message.startswith("strike ")
        if sent:
            # The sampler can publish while the foreground tick is read.
            # Validate the owner's exact approval before writing to standby.
            _check(callable(before_strike), "missing-strike-guard")
            before_strike()
        now = time.monotonic()
        if message is not None:
            self.process.stdin.write((message+"\n").encode("ascii"))
            self.process.stdin.flush()
        try:
            data = self.lines.get(timeout=3 if message is None else .6)
        except queue.Empty as exc:
            self.stop.set()
            raise DefenseError("native-timeout") from exc
        _check(data is not None and len(data) <= 16384, "missing-native-receipt")
        receipt = json.loads(data, object_pairs_hook=_strict_object)
        idle = message is None or message.startswith("idle ")
        self.ended = sent or receipt.get("status") in ("blocked", "halted")
        self.logs.append({"elapsedSeconds": time.monotonic()-now, "receipt": receipt})
        _check(receipt["status"] in ("ready", "completed", "guard-alert"), receipt.get("reason") or "native-veto")
        _same_receipt(receipt, self.target, self.key, self.maximum, self.review, self.tick,
                      self.owner, self.stop.stop_file, operation="idle-check" if idle else "defend-4",
                      sent=sent, now=datetime.now(timezone.utc))
        if sent:
            self.tick = receipt["releasedInputTick"]
        _check(last_input() == self.tick and not self.stop.is_set(), "intervening-input")
        if receipt["status"] == "guard-alert":
            self.alert = True
            self.stop.release_motion()
        return receipt


class DefenseWindow:
    """One foreground owner. Process movement synchronously through the same owner."""
    def __init__(self, target, session_id, key, maximum, root, reader, review, *, defend=False,
                 coverage_sha256=None, local_1182=False, compact=False, packed=False, ring=False):
        self.target, self.key, self.maximum = dict(target), key, maximum
        self.root, self.reader, self.review = root, Path(reader), review
        self.session_id = session_id
        self.player_id = f"u{key:016X}"
        _check(type(ring) is bool, "invalid-ring-option")
        _check(type(defend) is bool and type(key) is int and 0 < key < 2**64 and type(maximum) is int
               and maximum > 0 and self.reader.is_file(), "invalid-configuration")
        self.defend = defend
        self.local_1182 = local_1182
        self.stop = StopSignal(root)
        self.policy = WaypointDefense(target, session_id, self.player_id, maximum, allow_sparse=True)
        self.native = None
        self.last = self.decision = self.release = self.hit = None
        self.motion_finish = None
        self._arrival_verify = None
        self.log = []
        self._fresh = None
        self._used = False
        self.stream = SurvivalStream(target, session_id, self.player_id, allow_sparse=True,
                                     coverage_sha256=coverage_sha256, local_1182=local_1182, compact=compact,
                                     packed=packed, on_hazard=self.stop.release_motion, on_failure=self.stop.set,
                                     **({"ring": True} if ring else {}))

    def _identify(self):
        host, pid = self.target["hostName"], self.target["processId"]
        _check(socket.gethostname().casefold() == host.casefold(), "wrong-machine")
        fresh, self._fresh = self._fresh, None
        if fresh is not None:
            # A transaction just validated by _same_receipt has independently
            # checked the live PID/start, pinned file, owner, HWND and foreground.
            completed, receipt = fresh
            _check(0 <= time.monotonic()-completed <= .15, "stale-standby-identity")
            target = receipt["target"]
            selection = dict(status="ready", workflow="physical", ownerHost=target["machineName"],
                             target=dict(hostName=target["machineName"], processId=target["processId"],
                                         processStartUtcTicks=str(target["processStartUtcTicks"]),
                                         executablePath=target["executablePath"],
                                         executableSha256=target["executableSha256"].lower(),
                                         hwnd=int(target["windowHandle"], 16)))
        else:
            selection = physical_rift.select_for_review(host, pid, local_1182=self.local_1182)
        _check(selection.get("target") == self.target, "changed-target")
        return selected_identity(selection, host, pid)

    def __enter__(self):
        _check(not self._used, "window-already-consumed")
        self._used = True
        _plain_path(self.root)
        self.root.mkdir()
        try:
            with ExitStack() as stack:
                stack.enter_context(wp.cli_stop_controls(self.stop))
                self.lease = stack.enter_context(PhysicalClientReservation(self._identify(), self._identify))
                self.native = _NativeWindow(self.reader, self.target, self.key, self.maximum,
                                            self.review, self.stop, self.defend)
                stack.enter_context(self.native)
                stack.enter_context(self.stream)
                self._next()
                self._next()
                self._stack = stack.pop_all()
            return self
        except BaseException:
            self._save()
            raise

    def _save(self):
        with (self.root / "receipts.json").open("x", encoding="utf-8") as out:
            json.dump(dict(target=self.target, playerId=self.player_id, localIdentity1182=self.local_1182,
                           defenseEnabled=self.defend, releasedAtMonotonic=self.release,
                           stopped=self.stop.is_set(), hazardous=self.stream.hazardous,
                           failure=self.stream.failure, inputs=self.native.logs if self.native else [],
                           actions=self.log, hit=self.hit, automaticResume=False,
                           **({"motionFinish": self.motion_finish} if self.motion_finish else {})),
                      out, indent=2, allow_nan=False)
        with (self.root / "observations.jsonl").open("x", encoding="utf-8") as out:
            for row in self.stream.records():
                preserved = {k: v for k, v in row.receipt.items() if k not in ("snapshot", "wire")}
                preserved.update(wire=row.receipt["wire"].decode("utf-8"),
                                 startedAt=row.started_at, sampledAt=row.sampled_at)
                out.write(json.dumps(preserved, allow_nan=False)+"\n")

    def __exit__(self, kind, exc, tb):
        try:
            self._stack.__exit__(kind, exc, tb)
        finally:
            self._save()

    def remaining(self):
        return MAX_REVIEW - (utc_ticks()-self.review["reviewTicks"])/TICKS_PER_SECOND

    def _authority(self):
        _check(not self.stop.is_set() and not self.stop.stop_file.exists()
               and not self.stream.failure and 0 < self.remaining() <= MAX_REVIEW, "expired-or-stopped")

    def _guard(self):
        self._authority()
        _check(last_input() == self.native.tick, "intervening-input")

    def _record(self, decision):
        self.decision = decision
        self.log.append(dict(sequence=self.last.report["sequence"], now=time.monotonic(), **decision))
        _check(decision["action"] != "halt", decision["reason"])
        return decision

    def _next(self, *, pending=False):
        self.last = self.stream.next()
        if self._arrival_verify is not None:
            self._arrival_verify(self.last.frame)
        hit = self.stream.hits(self.last) if self.release is not None and self.hit is None else None
        awaiting = bool(not pending and self.decision and self.decision["action"] == "release-motion")
        decision = self.policy.update(self.last.report, self.last.frame, started_at=self.last.started_at,
                                      sampled_at=self.last.sampled_at, now=time.monotonic(),
                                      preflight_pending=pending, awaiting_release=awaiting,
                                      stop=self.stop.is_set(), hit=hit)
        self._record(decision)
        if hit is not None:
            self.hit = hit

    def _drain(self, *, preflight=False):
        while not self.stream.caught_up(self.last):
            self._next(pending=preflight)

    def _pin(self, receipt, completed, *, preflight=False):
        self._drain(preflight=preflight)
        self._fresh = (completed, receipt)
        self.lease.check()
        self._guard()
        # The sampler keeps running during identity and foreground checks.
        # Include those rows in this same request, before deciding on it.
        self._drain(preflight=preflight)

    def _monitor_open(self, deadline):
        return deadline is None or (time.monotonic() < deadline and self.remaining() > 1.5)

    def observe(self, *, deadline=None):
        """Handle any observed interruption. Never send a travel key here."""
        self._guard()
        self._drain()
        if self.decision["action"] not in ("release-motion", "preflight") or not self.defend:
            return self.decision
        _check(self.release is None and self.stream.hazardous and self.stop.movement_file.is_file(),
               "missing-motion-interrupt")
        if not self.policy.directed_attack or not _ready(self.last.frame, True):
            return self.decision
        ident = self.last.frame.get("targetId")
        key = 0 if ident is None else int(ident[1:], 16)
        if not self._monitor_open(deadline):
            return self.decision
        ready = self.native.call(f"ready {self.native.tick} {key}")
        completed = time.monotonic()
        self._pin(ready, completed, preflight=True)
        candidate = self._record(self.policy.released(ready, now=time.monotonic(), stop=self.stop.is_set()))
        if candidate["action"] != "strike":
            return candidate
        approved = self.last

        def before_strike():
            self.stream.require_current(approved)
            self._authority()
            _check(self._monitor_open(deadline), "monitor-expired-during-preflight")

        self._guard()
        result = self.native.call("strike " + str(candidate["attackTicksCandidate"]), before_strike=before_strike)
        self.release = time.monotonic()
        self._record(self.policy.receipt(result, now=self.release, stop=self.stop.is_set()))
        self.stream.mark_release(self.release, candidate["abilityId"])
        return self.decision

    def idle_check(self, *, monitoring=False, deadline=None):
        """Also require an independent current idle bracket before each movement."""
        _check(self.motion_finish is None, "motion-window-finished")
        if (self.observe(deadline=deadline)["action"] != "watch" or self.stream.hazardous
                or self.stop.movement_file.exists()):
            if monitoring:
                return None
            raise MotionInterrupted("active-hazard")
        if monitoring and not self._monitor_open(deadline):
            return None
        native = self.native.call("idle "+str(self.native.tick))
        completed = time.monotonic()
        self._pin(native, completed)
        if monitoring and (self.stream.hazardous or self.stop.movement_file.exists()):
            return native
        if (self.decision["action"] != "watch" or self.stream.hazardous
                or self.stop.movement_file.exists()):
            raise MotionInterrupted("motion-interrupted")
        p = self.last.frame["player"]
        _check(self.last.report["health"] == self.maximum and p["level"] == 45
               and p["calling"] == "warrior" and not self.last.frame.get("targetId")
               and _ready(self.last.frame, True), "not-ready-for-guarded-motion")
        return native

    def finish_motion(self):
        """Close healthy motion at a consumed source boundary while standby is still available."""
        self._guard()
        _check(self.defend and self.motion_finish is None and self.release is None, "invalid-motion-finish")
        requested = self.stream.finish_after_idle(self.last)
        while self.last.started_at <= requested:
            self._guard()
            if self.stream.hazardous or self.stop.movement_file.exists():
                return  # MotionGate.check drains the hazard and handles defense.
            self._next()
        self._guard()
        if self.stream.hazardous or self.stop.movement_file.exists():
            return
        self.stream.require_current(self.last)
        _check(self.decision["action"] == "watch", "unresolved-motion-finish")
        self.motion_finish = dict(requestedAt=requested, sequence=self.last.report["sequence"])

    def finish_after_arrival(self, seconds, verify_position, *, turn=False):
        """Retain this owner after a verified walking arrival or a settled approach turn."""
        self._guard()
        _check(self.defend and self.motion_finish is None and self.release is None
               and self._arrival_verify is None and callable(verify_position) and type(turn) is bool,
               "invalid-arrival-watch")
        stage = "turn" if turn else "arrival"
        self._arrival_verify = verify_position
        try:
            verify_position(self.last.frame)
            started, begin = time.monotonic(), utc_ticks()
            allowed = arrival_budget(seconds, self.review["reviewTicks"], begin)
            marker = dict(seconds=allowed, startedTicks=begin, endedTicks=begin, nativeChecks=0,
                          startedAt=started, startSequence=self.last.report["sequence"])
            if allowed:
                summary = self.monitor(allowed)
                marker.update(endedTicks=utc_ticks(), nativeChecks=summary["nativeChecks"])
                _check(not summary["hazardous"] and summary["action"] == "watch"
                       and not summary["release"], f"post-{stage}-hazard")
                _check(summary["seconds"] >= allowed, f"post-{stage}-watch-cut-short")
                # One independent final idle. A late hazard revokes success,
                # but must not start a second monitor or a late preflight.
                self.idle_check(deadline=0.)
            self.finish_motion()
            _check(self.motion_finish is not None, f"post-{stage}-hazard-at-close")
            self.motion_finish["postTurnWatch" if turn else "postArrivalWatch"] = marker
            status = ("insufficient-review-time" if not allowed else
                      "clipped" if allowed < seconds else "completed")
            return dict(status=status, requestedSeconds=seconds, **marker)
        except BaseException:
            self.stop.set()
            raise

    def monitor(self, seconds):
        _check(0 < seconds <= MAX_MONITOR, "invalid-duration")
        start = time.monotonic()
        deadline = start+seconds
        checks = 0
        while self._monitor_open(deadline):
            decision = self.observe(deadline=deadline)
            if (decision["action"] == "watch" and not self.stop.movement_file.exists()
                    and time.monotonic()-start >= checks*IDLE_INTERVAL):
                if self.idle_check(monitoring=True, deadline=deadline) is not None:
                    checks += 1
                if self.stream.hazardous:
                    continue
            elif self.hit or decision["action"] == "replan" or (
                    not self.defend and decision["action"] != "watch"):
                break
            if self._monitor_open(deadline):
                self._next()
        # The final read can cross either deadline. Never start another
        # preflight here, even for a just-delivered attack.
        self._guard()
        hazard = self.stream.hazardous or self.stop.movement_file.exists()
        _check(checks or hazard or self.decision["action"] != "watch", "no-monitor-idle-check")
        return dict(samples=len(self.stream.records()), nativeChecks=checks, action=self.decision["action"],
                    reason=self.decision["reason"], release=self.release is not None, hitCandidate=bool(self.hit),
                    hazardous=hazard,
                    seconds=time.monotonic()-start)

    def check_closed(self):
        """Reject a late STOP, failed join or expired review without sending another command."""
        _check(not self.stream.failure and not self.stop.is_set() and not self.stop.stop_file.exists()
               and 0 < self.remaining() <= MAX_REVIEW, "expired-or-stopped-at-close")

    def closed_monitor_result(self, result):
        """Reconcile a standalone summary after the sampler has joined. No more calls to the owner."""
        self.check_closed()
        rows = self.stream.records()
        alert = result["hazardous"] or self.stream.hazardous or self.stop.movement_file.exists()
        summary = dict(result, samples=len(rows), hazardous=alert)
        if result["action"] == "watch":
            if alert:
                summary.update(action="halt", reason="hazard-at-monitor-close")
            else:
                _check(rows and 0 <= time.monotonic()-rows[-1].sampled_at <= MAX_SECONDS,
                       "stale-monitor-close")
        return summary


def terminal_feedback(window):
    """Summarize the joined sampler, including rows never consumed by the owner.

    Never use this historical output to authorize input. Failure can occur
    before a row is appended or during validation of an already appended row.
    """
    stream = getattr(window, "stream", None)
    failure = stream.failure if stream is not None else None
    if not isinstance(failure, str):
        failure = None
    rows = tuple(stream.records()) if stream is not None else ()
    death = failure and failure.removesuffix("-stop-callback-failed") in (
        "survival-stream-dead", "combat-watch-unlatched-player-death")
    if not death:
        death = any(r.report["dead"] is True or r.report["health"] == 0
                    or r.report["counters"]["deathSequence"] or r.report["counters"]["deadSequence"]
                    for r in rows)
    valid = rows if not failure else ()
    last = valid[-1].report if valid else {}
    # A logged strike decision can be vetoed just before dispatch.
    released = (stream is not None and window.release is not None
                and any(d["action"] == "wait-hit" and d["reason"] == "strike-released" for d in window.log))
    hit = window.hit if released and window.hit and window.hit["candidate"] else None
    # Like the policy, exclude both in-flight reads and the first later
    # baseline. No later delta is unknown, never a clean bill of health.
    later = [r for r in valid if r.started_at > window.release][1:] if released else ()
    if failure and not (failure.isascii() and failure.replace("-", "").isalnum()):
        failure = "observation-failed"
    state = dict(feedFailure=failure and failure[:180],
                 lastObservedHealth=last.get("health"), lastObservedMaximum=last.get("healthMax"),
                 lastObservedCombat=last.get("combat"), lastObservedDead=last.get("dead"),
                 playerDeathSignal=True if death else last.get("dead"),
                 nativeAlertObserved=getattr(getattr(window, "native", None), "alert", None) is True,
                 incomingEvents=sum(r.report["incomingCount"] for r in valid) if valid else None,
                 healthLossObserved=any("health-loss" in r.report["newEvents"] for r in valid) if valid else None,
                 strikeReleaseVerified=released, hitCandidate=hit is not None,
                 candidateRecipients=hit["recipientCount"] if hit is not None else None,
                 incomingAfterReleaseBarrier=sum(r.report["incomingCount"] for r in later) if later else None)
    return dict(STOP=True, automaticResume=False, defenseActive=False, survival=state)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", type=Path, required=True, help="Pinned select_physical receipt")
    parser.add_argument("--session-file", type=Path, help="Current survival binding")
    coverage = parser.add_mutually_exclusive_group()
    coverage.add_argument("--coverage-sha256", help="Matched four-band survival scope hint")
    coverage.add_argument("--compact-coverage", action="store_true", help="Use up to eight fixed 8 MiB bands")
    coverage.add_argument("--packed-coverage", action="store_true", help="Use fixed 1 MiB chunks within 64 MiB")
    coverage.add_argument("--publisher-ring", action="store_true", help="Require the RR2Casting publisher ring")
    parser.add_argument("--local-identity-1182", action="store_true",
                        help="Require two fresh local Win32 identity checks per process selection on build 1182")
    parser.add_argument("--unit-key", type=int)
    parser.add_argument("--max-health", type=int)
    parser.add_argument("--native-reader", type=Path)
    parser.add_argument("--review-dir", type=Path, required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--capture", action="store_true", help="Capture the foreground window and exit without input")
    mode.add_argument("--reviewed-image-sha256", help="Digest of a reviewed in-world, chat-closed frame")
    parser.add_argument("--seconds", type=float, default=10)
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--defend", action="store_true",
                        help="Enable one conditional Sweeping Strike on the confirmed top-row 4 binding")
    args = parser.parse_args(argv)
    if args.capture and args.defend:
        parser.error("--capture cannot request defense")
    if args.capture and args.local_identity_1182:
        parser.error("--local-identity-1182 applies only to monitoring")
    if not args.capture and None in (args.session_file, args.unit_key, args.max_health,
                                     args.native_reader, args.output_dir):
        parser.error("Monitoring requires session file, unit key, max health, native reader and output directory")
    controller = None
    try:
        _check(0 < args.seconds <= MAX_MONITOR, "invalid-duration")
        data = _load(args.target.absolute())
        target = data.get("target", data)
        if args.capture:
            print(json.dumps(capture_review(args.review_dir.absolute(), target)))
            return 0
        session = args.session_file.read_text(encoding="ascii").strip()
        review = verified_review(args.review_dir.absolute(), target, args.reviewed_image_sha256)
        controller = DefenseWindow(target, session, args.unit_key, args.max_health, args.output_dir.absolute(),
                                   args.native_reader.absolute(), review, defend=args.defend,
                                   coverage_sha256=args.coverage_sha256, local_1182=args.local_identity_1182,
                                   compact=args.compact_coverage, packed=args.packed_coverage,
                                   **({"ring": True} if args.publisher_ring else {}))
        with controller as active:
            controller = active
            result = active.monitor(args.seconds)
        result = controller.closed_monitor_result(result)
        print(json.dumps(dict(status="ended", **result, **terminal_feedback(controller))))
        return 0 if result["action"] == "watch" and not result["hazardous"] else 3
    except (ValueError, OSError, RuntimeError, KeyError, AttributeError, TypeError, OverflowError) as exc:
        print(json.dumps(dict(status="halted", reason=str(exc)[:180], **terminal_feedback(controller))))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
