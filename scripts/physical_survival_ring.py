"""Read the eight retained RR2Casting publications on the pinned 1182 client.

The addon assigns bytes[(sequence-1)%8+1] on every publish. Discover this
array from current, fully decoded frames on the caller's read-only handle.
No saved addresses, global roots, rebinding or moving search after admission.
"""
import hashlib
import struct
import time

from scripts import survival_live as live, telemetry_scope_locator as locator


SLOTS = 8
SLOT = struct.Struct("<II")
HEADER = 16
TAG = 0xFFFFFFFB
SIZE = SLOT.size*SLOTS
MARKER = live.MARKER+b"{"
MAX_AGE = .60


def _require(ok, reason):
    if not ok:
        raise ValueError("survival-wire-ring-"+reason)


def _slots(raw):
    if len(raw) != SIZE:
        return None
    pointers = []
    for ref, tag in SLOT.iter_unpack(raw):
        if tag != TAG or ref < 0x10000 or ref % 8 or ref+HEADER+live.MAX_FRAME_BYTES >= 1 << 32:
            return None
        pointers.append(ref)
    return tuple(pointers) if len(set(pointers)) == SLOTS else None


def _valid_header(raw, length):
    # The allocator/collection fields can change independently of a string.
    return len(raw) == HEADER and raw[5] == 4 and int.from_bytes(raw[12:], "little") == length


def _evidence(samples):
    return {i: (address-HEADER, wire) for i, (wire, _, address) in samples.items()}


def _linked(older, current):
    shared = older.keys() & current.keys()
    return (max(current) >= max(older) and len(shared) >= 2
            and all(current[i] == older[i] for i in shared))


class PublisherRing:
    def __init__(self, reader, decode):
        self.reader, self.decode = reader, decode
        self.table = self.previous = self.discovery = None
        self._lengths = {}
        self._accepted = None

    def _private(self, address, length):
        _require(self.reader.readable_private_span(address, length), "private-span")
        return self.reader.read(address, length)

    def _survey(self, marker, validate):
        result = locator.discover(self.reader, marker=marker, scan_bytes=64*1024*1024,
                                  validate_at=validate, max_scopes=8)
        _require(not result["shortReads"] and result["markerHits"] < locator.MAX_CHECKS, "discovery")
        return result["searchExhausted"]

    def locate(self):
        _require(self.table is None, "changed")
        observed = {}

        def frame_at(address):
            base = address-HEADER
            if base < 0x10000 or base % 8 or address+live.MAX_FRAME_BYTES >= 1 << 32:
                return False
            # Bound the entire candidate string at once when possible.
            bounded = self.reader.readable_private_span(base, HEADER+live.MAX_FRAME_BYTES+1)
            if not bounded and not self.reader.readable_private_span(base, HEADER):
                return False
            header = self.reader.read(base, HEADER)
            length = int.from_bytes(header[12:], "little")
            if not _valid_header(header, length) or not 0 < length <= live.MAX_FRAME_BYTES:
                return False
            # A reclaimed buffer can retain the marker and nonce after the
            # original string is gone. Require an intact string boundary to
            # seed discovery. The table itself always verifies every slot.
            block = self.reader.read(address, length+1) if bounded else self._private(address, length+1)
            _require(len(block) == length+1, "discovery")
            if block.find(b"\0") != length:
                return False
            raw = block[:-1]
            match = self.decode(raw) if raw.startswith(MARKER) else None
            if match is None:
                return False
            wire, data = match
            if not _valid_header(self.reader.read(base, HEADER), len(wire)) or wire != raw:
                return False
            seq = data["frame"]["sequence"]
            _require(seq not in observed or observed[seq] == (base, wire), "ambiguous")
            observed[seq] = (base, wire)
            return True

        frames = self._survey(MARKER, frame_at)
        _require(len(observed) >= SLOTS, "source-unavailable")
        seq = max(observed)
        _require(all(i in observed for i in range(seq-SLOTS+1, seq+1)), "source-unavailable")
        newest = observed[seq][0]
        candidates = {}

        def reference_at(address):
            base = address-((seq-1) % SLOTS)*SLOT.size
            if base < 0x10000 or base % SLOT.size:
                return False
            if not self.reader.readable_private_span(base, SIZE):
                return False
            refs = _slots(self.reader.read(base, SIZE))
            if not refs or refs[(seq-1) % SLOTS] != newest:
                return False
            # Publication may advance during the two bounded surveys.
            if sum(refs[(i-1) % SLOTS] == observed[i][0] for i in range(seq-SLOTS+1, seq+1)) < 2:
                return False
            # Validate the overlap at the hit. The remainder of the bounded
            # duplicate search may itself take several publication intervals.
            current, _ = self._read(time.monotonic()+MAX_AGE, table=base)
            evidence = _evidence(current)
            _require(_linked(observed, evidence), "source-unavailable")
            candidates[base] = evidence
            _require(len(candidates) == 1, "ambiguous")
            return True

        references = self._survey(newest.to_bytes(4, "little"), reference_at)
        _require(candidates, "source-unavailable")
        self.table, = candidates
        current, _ = self._read(time.monotonic()+MAX_AGE)
        self.discovery = _evidence(current)
        _require(_linked(candidates[self.table], self.discovery), "source-unavailable")
        # Discovery is never a sample. The first snapshot must read all slots again.
        return dict(mode="publisher-ring", slotCount=SLOTS, slotBytes=SLOT.size,
                    frameByteLimit=live.MAX_FRAME_BYTES, frameSearchExhausted=frames,
                    ringSearchExhausted=references)

    def _read(self, deadline, *, table=None, initial=None):
        table = self.table if table is None else table
        # A single complete publication can straddle this read. Discard the
        # entire torn read and require a stable table on the next attempt.
        for _ in range(2):
            _require(time.monotonic() <= deadline, "unstable")
            before = initial if initial is not None else self._private(table, SIZE)
            initial = None
            refs = _slots(before)
            _require(refs is not None, "layout")
            samples = {}
            hashes = []
            for i, ref in enumerate(refs):
                length = self._lengths.get(ref)
                if length is None:
                    header = self._private(ref, HEADER)
                    length = int.from_bytes(header[12:], "little")
                    _require(_valid_header(header, length) and 0 < length <= live.MAX_FRAME_BYTES, "layout")
                    raw = self._private(ref+HEADER, length+1)
                else:
                    # Reuse only the read size. Recheck the entire allocation,
                    # including the header and terminator, on every rotation.
                    block = self._private(ref, HEADER+length+1)
                    _require(_valid_header(block[:HEADER], length), "layout")
                    raw = block[HEADER:]
                _require(len(raw) == length+1 and raw[-1] == 0 and raw.startswith(MARKER)
                         and raw[:-1].endswith(live.SUFFIX), "frame")
                match = self.decode(raw[:-1])
                _require(match is not None and match[0] == raw[:-1], "frame")
                wire, decoded = match
                sequence = decoded["frame"]["sequence"]
                _require((sequence-1) % SLOTS == i, "sequence")
                samples[sequence] = wire, decoded, ref+HEADER
                hashes.append(hashlib.sha256(wire).hexdigest().upper())
            if self._private(table, SIZE) != before:
                continue
            high = max(samples)
            _require(high >= SLOTS and min(samples) == high-SLOTS+1, "sequence")
            ordered = [samples[q][1]["frame"] for q in sorted(samples)]
            _require(all(a["epoch"] == b["epoch"] and 0 < b["frameTime"]-a["frameTime"] <= MAX_AGE
                         for a, b in zip(ordered, ordered[1:])), "sequence")
            _require(time.monotonic() <= deadline, "unstable")
            self._lengths = {a-HEADER: len(w) for w, _, a in samples.values()}
            if table == self.table:
                self._accepted = before
            return samples, tuple(hashes)
        raise ValueError("survival-wire-ring-unstable")

    def scan(self, deadline, metrics):
        initial = self._private(self.table, SIZE)
        if self.previous is not None and initial == self._accepted:
            return None
        samples, hashes = self._read(deadline, initial=initial)
        high = max(samples)
        slot = (high-1) % SLOTS
        state = tuple((samples[i][2], hashes[(i-1) % SLOTS]) for i in sorted(samples))
        if self.previous is not None:
            prior, saved = self.previous
            _require((high == prior and state == saved) or
                     (high == prior+1 and state[:-1] == saved[1:]), "changed")
        else:
            _require(_linked(self.discovery, _evidence(samples)), "changed")
            self.discovery = None
        self.previous = high, state
        metrics.update(matchingGenerations=SLOTS, slotFrameSha256=list(hashes), selectedSlot=slot)
        return samples
