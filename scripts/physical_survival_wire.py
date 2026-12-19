"""Observe RR2SURV1 on a pinned local build 1182 process, without input.

Supply the full select_physical target in --target (or a receipt containing
target). Each new binding needs a new nonce. Baseline is never fresh evidence.
CLI output omits the nonce, raw wires, identities and addresses. For in-memory
consumers use SurvivalWire(...).snapshot() inside the context manager.
"""
from __future__ import annotations

import argparse
from contextlib import ExitStack
import hashlib
import json
from pathlib import Path
import sys
import time

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import capture_physical_telemetry_zone as zone
from scripts import physical_rift, survival_live as live, telemetry_scope_locator as locator
from scripts.summarize_native_vitals_burst import BUILD_1182

MARKER = live.MARKER + b"{"
MIB = 1024 * 1024
MAX_SECONDS = .60
MAX_SKEW = .35
MAX_MARKERS = 256


def _require(condition, reason):
    if not condition:
        raise ValueError("survival-wire-" + reason)


def _decode(raw, nonce, player):
    # Lua retains old immutable strings. An unrelated binding cannot supply
    # data. Any corrupt, mismatched or unsupported frame for ours is a veto.
    end = raw.find(live.SUFFIX)
    wire = raw if end < 0 else raw[:end + len(live.SUFFIX)]
    if nonce.encode("ascii") not in wire:
        return None
    try:
        decoded = live.decode_frame(wire, nonce, player)
    except live.SurvivalLiveError as exc:
        raise ValueError("survival-wire-" + str(exc)) from exc
    frame = decoded["frame"]
    _require(frame["status"] == "observed" and frame.get("eventScope") == "selected-or-self/1"
             and str(frame["player"].get("id", player)).casefold() == player.casefold(),
             "player-or-frame-unavailable")
    return wire, decoded


def _locations(reader, nonce, player, start_address):
    if start_address is not None:
        return [(start_address, start_address + 64*MIB)]

    # Discovery supplies address candidates only. Discard the survey data.
    def validate_at(address):
        if address + live.MAX_FRAME_BYTES >= locator.MAX_ADDR:
            return False
        raw = reader.read(address, live.MAX_FRAME_BYTES)
        return raw.startswith(MARKER) and _decode(raw, nonce, player) is not None

    width = 16*MIB
    survey = locator.discover(reader, marker=MARKER, scan_bytes=width, validate_at=validate_at)
    _require(0 < survey["candidateScopeCount"] <= 4, "missing-or-ambiguous-scope")
    starts = [zone.canonical_address(value) for value in survey["candidateStartAddresses"]]
    regions = reader.readable_private_regions()
    spans = []
    for start in starts:
        for left, right in regions:
            begin, end = max(start, left), min(start + width, right)
            if begin < end:
                if spans and spans[-1][1] == begin:
                    spans[-1] = spans[-1][0], end
                else:
                    spans.append((begin, end))
    _require(0 < len(spans) <= 1024, "invalid-discovered-scope")
    return spans


def _scan(reader, spans, nonce, player, deadline):
    generations = {}
    epoch = None
    hits = 0
    for begin, end in spans:
        tail = b""
        for address in range(begin, end, zone.CHUNK):
            _require(time.monotonic() <= deadline, "scan-timeout")
            size = min(end-address, zone.CHUNK)
            block = reader.read(address, size)
            _require(type(block) is bytes and len(block) == size, "short-read")
            raw = tail + block
            offset = 0
            while True:
                index = raw.find(MARKER, offset)
                if index < 0:
                    break
                hits += 1
                _require(hits <= MAX_MARKERS, "marker-budget-exceeded")
                offset = index + len(MARKER)
                location = address - len(tail) + index
                # A frame can cross a chunk boundary. Keep the re-read inside
                # the admitted range, including at the last partial chunk.
                length = min(live.MAX_FRAME_BYTES, end-location)
                data = reader.read(location, length)
                _require(len(data) == length and data.startswith(MARKER), "marker-changed")
                candidate = _decode(data, nonce, player)
                if candidate is None:
                    continue
                wire, decoded = candidate
                frame = decoded["frame"]
                _require(epoch is None or frame["epoch"] == epoch, "mixed-epoch")
                epoch = frame["epoch"]
                seq = frame["sequence"]
                _require(seq not in generations or generations[seq][0] == wire,
                         "conflicting-generation")
                generations[seq] = wire, decoded, location
            tail = block[-(len(MARKER)-1):]
    _require(generations, "matching-frame-unavailable")
    return generations


class SurvivalWire:
    """Retain one read-only process handle. Failed reads invalidate the session."""

    def __init__(self, target, session_id, player_id, start_address=None):
        _require(isinstance(target, dict)
                 and physical_rift.valid_host_name(target.get("hostName"))
                 and physical_rift.is_local_host(target["hostName"])
                 and type(target.get("processId")) is int and 0 < target["processId"] < 2**31
                 and isinstance(target.get("processStartUtcTicks"), str)
                 and target["processStartUtcTicks"].isascii()
                 and target["processStartUtcTicks"].isdecimal()
                 and 0 < int(target["processStartUtcTicks"]) < 2**63
                 and str(target.get("executableSha256")).upper() == BUILD_1182
                 and type(target.get("hwnd")) is int and target["hwnd"] >= 0
                 and isinstance(target.get("executablePath"), str) and target["executablePath"],
                 "invalid-target")
        _require(isinstance(session_id, str) and live.NONCE.fullmatch(session_id), "invalid-session")
        _require(isinstance(player_id, str) and live.UNIT.fullmatch(player_id)
                 and int(player_id[1:], 16), "invalid-player")
        self._target = dict(target)
        self._session, self._player = session_id, player_id
        self._start_address = zone.canonical_address(start_address) if start_address is not None else None
        _require(self._start_address is None or self._start_address + 64*MIB < locator.MAX_ADDR,
                 "scope-out-of-range")
        self._stack = None
        self._active = False
        self._previous = None
        self._last_end = None
        self._count = 0

    def _pin(self):
        target = self._target
        selected = physical_rift.select_physical(target["hostName"], target["processId"])
        _require(selected.get("status") == "ready"
                 and selected.get("ownerHost") == target["hostName"]
                 and selected.get("target") == target, "target-changed")

    def __enter__(self):
        _require(self._stack is None, "single-use-context")
        self._pin()
        with ExitStack() as stack:
            self._reader = stack.enter_context(zone.ReadOnlyWindowsProcess(self._target["processId"]))
            # Recheck the PID after opening, before even the locator can read.
            # The retained kernel handle cannot follow PID reuse.
            self._pin()
            self._spans = _locations(self._reader, self._session, self._player, self._start_address)
            self._stack = stack.pop_all()
        self._active = True
        return self

    def __exit__(self, kind, *_):
        self._active = False
        self._stack.close()
        if kind is None:
            self._pin()

    def snapshot(self):
        """Read a baseline, then require the immediately following source frame."""
        _require(self._active, "closed-or-invalidated")
        self._active = False
        started = time.monotonic()
        begin = zone.utc()
        tick = physical_rift._utc_tick_order_key
        _require(self._last_end is None or self._last_end < tick(begin), "host-clock-regressed")
        previous = self._previous
        _require(self._count < 256, "session-budget-exceeded")
        if previous is not None:
            _require(0 <= started - self._last_host <= MAX_SECONDS, "host-gap")
        deadline = started + MAX_SECONDS
        for attempt in range(1, 33):
            candidates = _scan(self._reader, self._spans, self._session, self._player, deadline)
            seq = max(candidates)
            wire, decoded, addr = candidates[seq]
            frame = decoded["frame"]
            epoch, clock = frame["epoch"], frame["frameTime"]
            if previous is None:
                break
            prior_epoch, prior_seq, prior_clock, prior_wire = previous
            _require(epoch == prior_epoch, "epoch-changed")
            _require(prior_seq not in candidates or candidates[prior_seq][0] == prior_wire,
                     "previous-generation-changed")
            if seq == prior_seq:
                _require(time.monotonic() + .020 <= deadline, "frame-not-advanced")
                time.sleep(.020)
                continue
            _require(seq == prior_seq + 1, "sequence-gap-or-regression")
            _require(0 < clock - prior_clock <= MAX_SECONDS, "source-clock-gap-or-regression")
            break
        else:
            raise ValueError("survival-wire-frame-not-advanced")
        _require(self._reader.read(addr, len(wire)) == wire, "wire-changed")
        completed = zone.utc()
        finished = time.monotonic()
        _require(started <= finished <= deadline and tick(begin) < tick(completed),
                 "acquisition-window")
        if previous is None:
            self._first_host, self._first_clock = finished, clock
        else:
            _require(0 < finished - self._last_host <= MAX_SECONDS, "host-gap")
            skew = (finished - self._first_host) - (clock - self._first_clock)
            _require(abs(skew) <= MAX_SKEW, "relative-clock-drift")
        self._previous = epoch, seq, clock, wire
        self._last_end = tick(completed)
        self._last_host = finished
        self._count += 1
        self._active = True
        return dict(schema="rr2.physical-survival-wire/1", wire=wire,
                    wireSha256=hashlib.sha256(wire).hexdigest().upper(),
                    frameSha256=decoded["frameSha256"], snapshot=frame,
                    target=dict(self._target), sessionId=self._session, playerId=self._player,
                    epoch=epoch, sequence=seq, frameTime=clock,
                    baseline=previous is None, telemetryReady=previous is not None,
                    acquisition=dict(hostReadStartedUtc=begin, hostReadCompletedUtc=completed,
                                     utcTimingScope="host-read-window-not-lua-production-time",
                                     elapsedMilliseconds=(finished-started)*1000,
                                     selectedSequence=seq, scans=attempt),
                    qualification="Relative source timing only. No absolute freshness or combat safety proof.",
                    STOP=True, inputSent=False, focusChanged=False, executionEligible=False)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", required=True, type=Path)
    parser.add_argument("--session-id", required=True)
    parser.add_argument("--player-id", required=True)
    parser.add_argument("--start-address", help="Explicit 64 MiB window. Otherwise use bounded discovery.")
    parser.add_argument("--samples", type=int, default=3)
    args = parser.parse_args(argv)
    try:
        _require(2 <= args.samples <= 32, "sample-count")
        with args.target.open("rb") as stream:
            data = stream.read(MIB + 1)
        _require(len(data) <= MIB, "oversized-target")
        config = json.loads(data, object_pairs_hook=live._strict_object)
        target = config.get("target", config)
        samples = []
        with SurvivalWire(target, args.session_id, args.player_id, args.start_address) as consumer:
            for _ in range(args.samples):
                report = consumer.snapshot()
                samples.append({key: report[key] for key in
                                ("epoch", "sequence", "frameTime", "baseline", "wireSha256", "acquisition")})
        print(json.dumps(dict(status="observed-candidate", samples=samples,
                              inputSent=False, STOP=True, executionEligible=False), allow_nan=False))
    except (OSError, ValueError, TypeError, AttributeError, KeyError, OverflowError, RecursionError) as exc:
        reason = str(exc) if isinstance(exc, ValueError) and str(exc).startswith("survival-wire-") else "invalid-capture"
        print(json.dumps(dict(status="blocked", reason=reason, STOP=True,
                              inputSent=False, executionEligible=False)))
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
