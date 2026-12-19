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
from itertools import combinations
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
BAND = 16*MIB
COMPACT_BAND = 8*MIB
PACKED_BAND = MIB
MAX_SCOPE = 64*MIB
MAX_LAYOUT_BANDS = locator.MAX_SCAN_BYTES//BAND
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


def _fingerprint(target, nonce, player, first):
    # A scope hint carries no frame or process address. It may only select a
    # fixed four-band envelope around the current independent discovery.
    payload = json.dumps([target, nonce, player, first, BAND, MAX_SCOPE],
                         sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest().upper()


def _matching_envelopes(seeds, target, nonce, player, hint):
    # Compare only layouts that contain every independently rediscovered
    # seed. This bounded enumeration performs no additional process reads.
    low = max(0, max(seeds)-MAX_LAYOUT_BANDS+1)
    high = min(locator.MAX_ADDR//BAND, min(seeds)+MAX_LAYOUT_BANDS)
    rest = [i for i in range(low, high) if i not in seeds]
    for extra in combinations(rest, 4-len(seeds)):
        slots = sorted(seeds.union(extra))
        width = slots[-1]-slots[0]
        if width < MAX_LAYOUT_BANDS:
            layout = slots[0] if width == 3 else slots
            if _fingerprint(target, nonce, player, layout) == hint:
                yield slots


def _compact_slots(seeds, matches, band_bytes=COMPACT_BAND):
    """Fix the full set of observed bands before the first sample.

    Preserve even a rare publisher and the end of a boundary-spanning
    frame. Use spare slots only for the nearest adjacent boundaries.
    """
    slots = set(seeds)
    distances = {}
    for address, length in matches:
        first, offset = divmod(address, band_bytes)
        last, end = divmod(address+length-1, band_bytes)
        slots.update(range(first, last+1))
        for band, gap in ((first-1, offset), (last+1, band_bytes-end-1)):
            if 0 <= band < locator.MAX_ADDR//band_bytes and band not in slots:
                distances[band] = min(gap, distances.get(band, band_bytes))
    limit = MAX_SCOPE//band_bytes
    _require(len(slots) <= limit, "scope-budget-exceeded")
    for band in sorted(distances, key=lambda k: (distances[k], k)):
        if len(slots) == limit:
            break
        slots.add(band)
    return sorted(slots)


def _locations(reader, nonce, player, start_address, *, metrics=None, target=None, hint=None,
               discovered=None, compact=False, packed=False):
    if metrics is None:
        metrics = {}
    if start_address is not None:
        metrics.update(mode="explicit", spanCount=1, bytesPerScan=MAX_SCOPE)
        return [(start_address, start_address + MAX_SCOPE)]

    # Discovery supplies address candidates only. Discard the survey data.
    matches = []
    band_bytes = PACKED_BAND if packed else COMPACT_BAND if compact else BAND
    limit = MAX_SCOPE//band_bytes

    def validate_at(address):
        if address + live.MAX_FRAME_BYTES >= locator.MAX_ADDR:
            return False
        raw = reader.read(address, live.MAX_FRAME_BYTES)
        match = _decode(raw, nonce, player) if raw.startswith(MARKER) else None
        if match is None:
            return False
        if compact or packed:
            matches.append((address, len(match[0])))
        return True

    # The locator reports at most eight locations. For a fragmented binding
    # verify coarse discovery against every validated match before dividing
    # them into fixed 1 MiB slots. Never truncate to the most frequent slots.
    discovery_bytes = MAX_SCOPE if packed else band_bytes
    survey = locator.discover(reader, marker=MARKER, scan_bytes=discovery_bytes,
                              max_scopes=8 if packed else limit, validate_at=validate_at)
    count = survey["candidateScopeCount"]
    seeds = {zone.canonical_address(value)//discovery_bytes for value in survey["candidateStartAddresses"]}
    if packed:
        _require(count == len(seeds) and seeds == {a//discovery_bytes for a, _ in matches}
                 and len(matches) == survey["validatedMarkerCandidates"], "incomplete-packed-survey")
        seeds = {a//band_bytes for a, _ in matches}
        count = len(seeds)
    metrics.update(mode="packed" if packed else "compact" if compact else "discovered",
                   discoveredBands=count, bandBytes=band_bytes,
                   discoveryExhausted=survey["searchExhausted"])
    _require(0 < count <= limit, "missing-or-ambiguous-scope")
    _require(len(seeds) == count, "missing-or-ambiguous-scope")
    _require(max(seeds)-min(seeds) < locator.MAX_SCAN_BYTES//band_bytes, "scope-budget-exceeded")
    if discovered is not None:
        discovered.update(seeds)

    # Lua may place the next generation across a band boundary even when
    # discovery found no retained frame there. Never grow the window again.
    if compact or packed:
        _require(hint is None and seeds == {a//band_bytes for a, _ in matches}
                 and not survey["shortReads"], "incomplete-packed-survey" if packed else "incomplete-compact-survey")
        bands = _compact_slots(seeds, matches, band_bytes)
    elif hint is None and count == 4 and max(seeds)-min(seeds) > 3:
        # All four slots were positively observed at discovery. Spare budget
        # is zero. A generation in the fifth slot must still stop this stream.
        bands = sorted(seeds)
    elif hint is None:
        bands = sorted({seed+step for seed in seeds for step in (-1, 0, 1)})
    else:
        # A sparse publication can leave both outer allocations empty during
        # a new discovery. Never discard a current seed to fit a prior hint.
        fits = list(_matching_envelopes(seeds, target, nonce, player, hint))
        _require(len(fits) == 1, "changed-scope")
        bands = fits[0]
        metrics.update(mode="rediscovered", coverageSha256=hint)
    regions = reader.readable_private_regions()
    _require(isinstance(regions, (list, tuple)) and len(regions) <= 100000, "invalid-regions")
    spans = []
    covered = set()
    last = 0x10000
    for left, right in regions:
        _require(type(left) is int and type(right) is int and last <= left < right < locator.MAX_ADDR,
                 "invalid-region")
        last = right
        for band in bands:
            begin, end = max(band*band_bytes, left), min((band+1)*band_bytes, right)
            if begin < end:
                covered.add(band)
                if spans and spans[-1][1] == begin:
                    spans[-1] = spans[-1][0], end
                else:
                    spans.append((begin, end))
    total = sum(end-begin for begin, end in spans)
    width = (max(seeds)-min(seeds)+1)*band_bytes
    if not compact and not packed and total > MAX_SCOPE and count >= 3 and width <= MAX_SCOPE:
        # Long-lived bindings can span four bands even with no retained
        # generation in one interior band. Keep the entire envelope, including
        # the interior, and divide any spare budget between adjoining edges.
        # Never discard a seed or follow a moving frame after admission.
        flank = (MAX_SCOPE-width)//2
        lo, hi = min(seeds)*BAND-flank, (max(seeds)+1)*BAND+flank
        spans = [(max(begin, lo), min(end, hi)) for begin, end in spans
                 if begin < hi and end > lo]
        covered = {band for band in bands if any(begin < (band+1)*BAND and end > band*BAND
                                                for begin, end in spans)}
        total = sum(end-begin for begin, end in spans)
        metrics.update(flankBytes=flank)
    metrics.update(readableBands=len(covered), adjacentBands=len(covered-seeds),
                   spanCount=len(spans), bytesPerScan=total)
    _require(seeds <= covered and 0 < len(spans) <= 1024, "invalid-discovered-scope")
    if compact or packed:
        _require(all(any(a <= addr and addr+length <= b for a, b in spans) for addr, length in matches),
                 "lost-discovery-frame")
    _require(total <= MAX_SCOPE, "scope-budget-exceeded")
    return spans


def _scan(reader, spans, nonce, player, deadline, *, metrics=None, band_bytes=BAND):
    generations = {}
    matching_bands = set()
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
                matching_bands.add(location//band_bytes)
                generations[seq] = wire, decoded, location
            tail = block[-(len(MARKER)-1):]
    _require(generations, "matching-frame-unavailable")
    if metrics is not None:
        metrics.update(matchingBands=len(matching_bands), matchingGenerations=len(generations))
    return generations


class SurvivalWire:
    """Retain one read-only process handle. Failed reads invalidate the session."""

    def __init__(self, target, session_id, player_id, start_address=None, *, coverage_sha256=None,
                 local_1182=False, compact=False, packed=False, ring=False):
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
        _require(type(local_1182) is bool, "invalid-identity-option")
        self._local_1182 = local_1182
        self._target = dict(target)
        self._session, self._player = session_id, player_id
        _require(coverage_sha256 is None or start_address is None and type(coverage_sha256) is str
                 and len(coverage_sha256) == 64 and all(c in "0123456789ABCDEF" for c in coverage_sha256),
                 "invalid-coverage-hint")
        _require(type(compact) is bool and (not compact or start_address is None and coverage_sha256 is None),
                 "invalid-compact-option")
        _require(type(packed) is bool and (not packed or not compact and start_address is None
                 and coverage_sha256 is None), "invalid-packed-option")
        _require(type(ring) is bool and (not ring or not (compact or packed)
                 and start_address is None and coverage_sha256 is None), "invalid-ring-option")
        self._use_ring, self._ring = ring, None
        self._packed = packed
        self._compact = compact
        self._hint, self._observed_bands, self._discovered_bands = coverage_sha256, set(), set()
        self._start_address = zone.canonical_address(start_address) if start_address is not None else None
        _require(self._start_address is None or self._start_address + MAX_SCOPE < locator.MAX_ADDR,
                 "scope-out-of-range")
        self._scope = {}
        self._stack = None
        self._active = False
        self._previous = None
        self._last_end = None
        self._count = 0

    @property
    def scope(self):
        """Aggregate coverage only. No process addresses or session identifiers."""
        return dict(self._scope)

    @property
    def coverage_sha256(self):
        """Identify a four-band range visited by advancing generations in this binding."""
        seen = self._observed_bands
        if (self._compact or self._packed or self._use_ring or not self._active or self._start_address is not None
                or self._count < 3 or not seen):
            return None
        width = max(seen)-min(seen)
        if len(seen) == 4 and 3 < width < MAX_LAYOUT_BANDS and self._discovered_bands <= seen:
            layout = sorted(seen)
        elif width == 3 and self._discovered_bands <= set(range(min(seen), max(seen)+1)):
            layout = min(seen)
        else:
            return None
        digest = _fingerprint(self._target, self._session, self._player, layout)
        return digest if self._hint in (None, digest) else None

    def _pin(self):
        target = self._target
        selected = physical_rift.select_for_review(target["hostName"], target["processId"],
                                                   local_1182=self._local_1182)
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
            if self._use_ring:
                from scripts.physical_survival_ring import PublisherRing
                self._ring = PublisherRing(self._reader, lambda raw: _decode(raw, self._session, self._player))
                self._scope = self._ring.locate()
                self._pin()
            else:
                self._spans = _locations(self._reader, self._session, self._player, self._start_address,
                                         metrics=self._scope, target=self._target, hint=self._hint,
                                         discovered=self._discovered_bands, compact=self._compact, packed=self._packed)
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
        metrics = {}
        for attempt in range(1, 33):
            if self._use_ring:
                candidates = self._ring.scan(deadline, metrics)
                if candidates is None:
                    _require(time.monotonic() + .020 <= deadline, "frame-not-advanced")
                    time.sleep(.020)
                    continue
            else:
                candidates = _scan(self._reader, self._spans, self._session, self._player, deadline,
                                   metrics=metrics, band_bytes=self._scope.get("bandBytes", BAND))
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
        if self._use_ring:
            _require(self._reader.readable_private_span(addr, len(wire)), "ring-private-span")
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
        if previous is not None and not (self._compact or self._packed or self._use_ring):
            self._observed_bands.add(addr//BAND)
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
                                     selectedSequence=seq, scans=attempt, scope=self.scope, **metrics),
                    qualification="Relative source timing only. No absolute freshness or combat safety proof.",
                    STOP=True, inputSent=False, focusChanged=False, executionEligible=False)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", required=True, type=Path)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--session-id")
    source.add_argument("--session-file", type=Path, help="Current binding on this host")
    parser.add_argument("--player-id", required=True)
    parser.add_argument("--start-address", help="Explicit 64 MiB window. Otherwise use bounded discovery.")
    parser.add_argument("--coverage-sha256", help="A four-band hint from advancing frames on this binding")
    parser.add_argument("--compact-coverage", action="store_true",
                        help="Discover up to eight fixed 8 MiB bands with no saved scope hint")
    parser.add_argument("--packed-coverage", action="store_true",
                        help="Discover fragmented frames in up to 64 fixed 1 MiB bands")
    parser.add_argument("--publisher-ring", dest="ring", action="store_true",
                        help="Bind and verify the eight live RR2Casting publication slots")
    parser.add_argument("--samples", type=int, default=3)
    parser.add_argument("--survey-coverage", action="store_true",
                        help="Read up to 256 consecutive frames to observe a stable four-band layout")
    args = parser.parse_args(argv)
    consumer = None
    try:
        _require(2 <= args.samples <= (256 if args.survey_coverage else 32), "sample-count")
        with args.target.open("rb") as stream:
            data = stream.read(MIB + 1)
        _require(len(data) <= MIB, "oversized-target")
        config = json.loads(data, object_pairs_hook=live._strict_object)
        target = config.get("target", config)
        samples = []
        session = args.session_id
        if args.session_file is not None:
            with args.session_file.open("rb") as stream:
                raw = stream.read(129)
            _require(len(raw) <= 128, "invalid-session-file")
            session = raw.decode("ascii").strip()
        consumer = SurvivalWire(target, session, args.player_id, args.start_address,
                                coverage_sha256=args.coverage_sha256, compact=args.compact_coverage,
                                packed=args.packed_coverage, ring=args.ring)
        with consumer:
            for _ in range(args.samples):
                report = consumer.snapshot()
                samples.append({key: report[key] for key in
                                ("epoch", "sequence", "frameTime", "baseline", "wireSha256", "acquisition")})
            hint = consumer.coverage_sha256
        print(json.dumps(dict(status="observed-candidate", samples=samples,
                              coverageSha256=hint,
                              inputSent=False, STOP=True, executionEligible=False), allow_nan=False))
    except (OSError, ValueError, TypeError, AttributeError, KeyError, OverflowError, RecursionError) as exc:
        reason = str(exc) if isinstance(exc, ValueError) and str(exc).startswith("survival-wire-") else "invalid-capture"
        print(json.dumps(dict(status="blocked", reason=reason, STOP=True,
                              scope=consumer.scope if consumer is not None else None,
                              inputSent=False, executionEligible=False)))
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
