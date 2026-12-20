"""Independent, ordered observation of one physical RR2SURV1 binding.

Use as a single-use context with one foreground consumer. Call next() in order
and require_current(row) immediately before acting on a non-baseline sample.
Callbacks must signal external stops promptly, without blocking or re-entering
the stream. A hazard releases movement once. Death or failure ends the stream.
records() is audit only and contains private wire bytes and identifiers.

After independently verifying a key release, mark_release(host_monotonic,
ability_id). The first read begun strictly later supplies the source barrier.
hits(row) returns a candidate at most once per release, never key causality.
Host read times cannot certify the time the game originally produced a frame.

allow_sparse=True retains observations with explicitly accounted missing player
flags. Their uncertainty remains visible. Absence of a hazard never establishes
life or combat state. Movement needs its own independent native observations.
"""
from __future__ import annotations

from contextlib import ExitStack, contextmanager
from copy import deepcopy
from dataclasses import dataclass
import hashlib
import math
import threading
import time

from scripts.physical_combat_watch import (
    CombatWatch, SWEEP_NAME, WINDOW, _ability, _identity, player_detail_matches,
    recent_baseline_attack, sparse_observation,
)
from scripts.physical_survival_wire import SurvivalWire, MAX_SECONDS, MAX_SKEW


class StreamError(ValueError):
    pass


@dataclass(frozen=True)
class Observation:
    started_at: float
    sampled_at: float
    receipt: dict
    report: dict

    @property
    def frame(self):
        return self.receipt["snapshot"]


class _Source:
    """Tap exactly the receipt accepted by CombatWatch.poll, without a second read."""

    def __init__(self, reader):
        self.reader = reader

    def snapshot(self):
        self.start = time.monotonic()
        self.receipt = self.reader.snapshot()
        self.end = time.monotonic()
        return self.receipt


_lock = threading.Lock()
_active = set()
_used = set()


def _require(ok, reason):
    if not ok:
        raise StreamError("survival-stream-" + reason)


def _valid(value):
    return type(value) in (float, int) and math.isfinite(value) and value >= 0


class SurvivalStream:
    def __init__(self, target, session_id, player_id, start_address=None, *,
                 on_hazard=None, on_failure=None, allow_sparse=False, coverage_sha256=None,
                 local_1182=False, compact=False, packed=False, ring=False):
        _require(type(allow_sparse) is bool, "invalid-sparse-option")
        _require(type(ring) is bool and (not ring or compact is False and packed is False
                 and coverage_sha256 is None and start_address is None), "invalid-ring-option")
        _require(type(packed) is bool and (not packed or compact is False
                 and coverage_sha256 is None and start_address is None), "invalid-packed-option")
        self._allow_sparse = allow_sparse
        options = dict(coverage_sha256=coverage_sha256, local_1182=local_1182, compact=compact)
        if packed:
            options["packed"] = True
        if ring:
            options["ring"] = True
        self._reader = SurvivalWire(target, session_id, player_id, start_address, **options)
        self._watch = CombatWatch(target, session_id, player_id)
        # Replay delivered generations independently, so a receipt arriving
        # after later samples cannot move the caller's hit boundary forward.
        self._delivered = CombatWatch(target, session_id, player_id)
        self._identity = _identity(target)[:2]
        self._binding = hashlib.sha256(session_id.encode("ascii")).digest()
        _require(all(fn is None or callable(fn) for fn in (on_hazard, on_failure)), "bad-callback")
        self._hazard, self._failure = on_hazard, on_failure
        self._condition = threading.Condition()
        self._closing = threading.Event()
        self._owner = self._error = self._thread = self._last = None
        self._rows = []
        self._count = self._ready = 0
        self._alerted = False
        self._finish_after = None
        self._release = self._marker = self._ability = None

    @property
    def failure(self):
        with self._condition:
            return self._error

    @property
    def hazardous(self):
        with self._condition:
            return self._alerted or self._error is not None

    def records(self):
        with self._condition:
            rows = tuple(self._rows)
        return deepcopy(rows)

    def _fail(self, reason):
        with self._condition:
            if self._error:
                return
            self._error = reason or "survival-stream-failure"
            self._closing.set()
            self._condition.notify_all()
        if self._failure:
            try:
                self._failure(self._error)
            except Exception:
                with self._condition:
                    self._error += "-stop-callback-failed"

    def __enter__(self):
        _require(self._owner is None, "single-use")
        self._owner = threading.get_ident()
        try:
            with ExitStack() as stack:
                with _lock:
                    _require(self._identity not in _active, "already-active")
                    _require(self._binding not in _used, "binding-reused")
                    _active.add(self._identity)
                    _used.add(self._binding)
                stack.callback(self._unregister)
                source = _Source(stack.enter_context(self._reader))
                self._thread = threading.Thread(target=self._run, args=(source,),
                                                name="rr2-survival")
                self._thread.start()
                self._resources = stack.pop_all()
        except Exception as exc:
            self._fail(str(exc))
            raise
        return self

    def _unregister(self):
        with _lock:
            _active.remove(self._identity)

    def __exit__(self, kind, exc, tb):
        self._closing.set()
        self._thread.join()
        try:
            self._resources.__exit__(kind, exc, tb)
        except Exception as err:
            self._fail(str(err))
            raise
        if kind is None and self.failure:
            raise StreamError(self.failure)

    def _run(self, source):
        try:
            while not self._closing.is_set():
                report = self._watch.poll(source)
                row = Observation(source.start, source.end, source.receipt, report)
                with self._condition:
                    self._rows.append(row)
                    self._validate(row)
                    alert = not self._alerted and (report["alert"] or recent_baseline_attack(report)
                                                   or report["combat"]
                                                   or report["health"] < report["healthMax"])
                    if alert:
                        self._alerted = True
                if alert and self._hazard:
                    self._hazard(deepcopy(row))
                with self._condition:
                    self._ready += 1
                    self._condition.notify_all()
                    # Only a whole read begun after the final idle check can
                    # end a healthy stream. Keep sampling through an encounter
                    # so the active owner can still verify a defensive action.
                    if (self._finish_after is not None and row.started_at > self._finish_after
                            and not self._alerted):
                        return
        except BaseException as exc:
            self._fail(str(exc) or type(exc).__name__)

    def _validate(self, row):
        r = row.report
        _require(r["dead"] is not True and r["health"] != 0 and not r["counters"]["deathSequence"]
                 and not r["counters"]["deadSequence"], "dead")
        if self._allow_sparse:
            # Also pin fully populated reports, which bypass sparse_observation.
            _require(player_detail_matches(row.frame), "player-unavailable")
        _require(r["outgoingAvailable"] and (not r["uncertain"]
                 or self._allow_sparse and sparse_observation(row.frame, r)), "uncertain")
        _require(0 <= time.monotonic()-row.started_at <= MAX_SECONDS, "slow-read")
        first = self._rows[0]
        if first is not row:
            prev = self._rows[-2]
            _require(r["skippedFrames"] == 0 and prev.sampled_at <= row.started_at
                     and 0 < row.sampled_at-prev.sampled_at <= MAX_SECONDS
                     and 0 < r["frameTime"]-prev.report["frameTime"] <= MAX_SECONDS, "gap")
            _require(abs((row.sampled_at-first.sampled_at) -
                         (r["frameTime"]-first.report["frameTime"])) <= MAX_SKEW, "clock-drift")
            _require(r["healthMax"] == first.report["healthMax"], "maximum-health-changed")

    @contextmanager
    def _guarded(self):
        try:
            with self._condition:
                self._check()
                yield
        except Exception as exc:
            if not self._closing.is_set():
                self._fail(str(exc))
            raise

    def _check(self):
        if self._error:
            raise StreamError(self._error)
        _require(self._owner == threading.get_ident() and not self._closing.is_set(), "inactive")

    def pending(self):
        with self._guarded():
            return len(self._rows)-self._count

    def _fresh(self, row):
        _require(row is self._last and row is not None and row == self._rows[self._count-1],
                 "wrong-observation")
        _require(0 <= time.monotonic()-row.sampled_at <= MAX_SECONDS, "stale")

    def next(self, timeout=MAX_SECONDS):
        """Deliver every generation exactly once. A stale backlog terminates observation."""
        with self._guarded():
            _require(_valid(timeout) and timeout > 0, "invalid-timeout")
            ok = self._condition.wait_for(lambda: self._error or self._count < self._ready,
                                          timeout=timeout)
            self._check()
            _require(ok, "timeout")
            row = self._rows[self._count]
            replay = self._delivered.observe(row.receipt["wire"], target=row.receipt["target"])
            _require(replay == row.report, "replay-mismatch")
            if (self._release is not None and self._marker is None
                    and row.started_at > self._release):
                self._marker = self._delivered.mark()
            self._count += 1
            self._last = deepcopy(row)
            self._fresh(self._last)
            return self._last

    def require_current(self, row):
        """Reject an old, changed, non-delivered or baseline record."""
        with self._guarded():
            self._fresh(row)
            _require(self._count == len(self._rows) and not row.report["baseline"], "not-current")

    def finish_after_idle(self, row):
        """Request one complete post-idle read. Pending rows still require delivery."""
        with self._guarded():
            self._fresh(row)
            _require(self._finish_after is None and not row.report["baseline"] and self._release is None,
                     "invalid-finish")
            self._finish_after = time.monotonic()
            return self._finish_after

    def caught_up(self, row):
        """Atomically check freshness and backlog while draining, before any dispatch."""
        with self._guarded():
            self._fresh(row)
            _require(not row.report["baseline"], "not-current")
            return self._count == len(self._rows)

    def mark_release(self, released_at, ability_id):
        """Use the observed release receipt time before consuming any buffered rows."""
        with self._guarded():
            self._fresh(self._last)
            _require(self._release is None and not self._last.report["baseline"]
                     and _valid(released_at) and self._last.sampled_at < released_at <= time.monotonic()
                     and _ability(ability_id, SWEEP_NAME), "invalid-release")
            self._release, self._ability = released_at, ability_id

    def hits(self, row):
        with self._guarded():
            self._fresh(row)
            if self._release is None:
                return None
            _require(time.monotonic()-self._release <= WINDOW, "release-expired")
            if self._marker is None or self._count != len(self._rows):
                return None
            hit = self._delivered.hits(self._marker, ability_id=self._ability,
                                       allow_sparse=self._allow_sparse)
            if not hit["candidate"]:
                return None
            self._marker = self._release = None
            return hit
