"""Offline survival ring reader tests. All bytes, bindings and clocks are synthetic."""
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from itertools import count
import struct
import unittest
from unittest.mock import patch

from scripts import physical_survival_wire as scanner
from tests.test_physical_survival_wire import NONCE, PLAYER, START, TARGET, Region, sample


TABLE = 0x1800
TAG = 0xFFFFFFFB


def slot(seq):
    return TABLE+8*((seq-1) % 8)


def frame(seq, **changes):
    return sample(seq, 40.+(seq-10)*.2, **changes)


class Ring(Region):
    def __init__(self):
        self.closed = False
        self.data = bytearray(2*scanner.zone.CHUNK)
        self.next_header = 0x5000
        self.headers = {}
        self.reads = []
        for seq in range(3, 11):
            self.publish(seq)

    def publish(self, seq, **changes):
        # A new string always has a fresh header. Only the overwritten
        # table entry ceases to hold its old generation.
        header = self.next_header
        self.next_header += 0x800
        raw = frame(seq, **changes)
        assert len(raw)+17 < 0x800 and self.next_header+scanner.live.MAX_FRAME_BYTES <= len(self.data)
        self.headers[seq] = header
        self.data[header+5] = 4
        struct.pack_into("<I", self.data, header+12, len(raw))
        self.place(raw+b"\0", header+16)
        struct.pack_into("<II", self.data, slot(seq), START+header, TAG)

    def read(self, address, length):
        self.reads.append((address, length))
        return super().read(address, length)

    def readable_private_span(self, address, length):
        return not self.closed and START <= address < address+length <= START+len(self.data)


class SurvivalRingTests(unittest.TestCase):
    def setUp(self):
        self.region = Ring()
        self.open = self.enterContext(patch.object(scanner.zone, "ReadOnlyWindowsProcess",
                                                   return_value=self.region))
        self.enterContext(patch.object(scanner.physical_rift, "select_for_review",
                                       return_value=dict(status="ready", target=TARGET, ownerHost="LEGION")))
        self.enterContext(patch.object(scanner.physical_rift, "is_local_host",
                                       side_effect=lambda name: name == "LEGION"))
        self.seconds = 0.
        ticks = count()
        base = datetime(2026, 12, 19, tzinfo=timezone.utc)
        self.enterContext(patch.object(scanner.zone, "utc", side_effect=lambda: (
            base+timedelta(seconds=self.seconds, microseconds=next(ticks))).isoformat()))
        self.enterContext(patch.object(scanner.time, "monotonic", side_effect=lambda: self.seconds))
        self.sleep = self.enterContext(patch.object(scanner.time, "sleep", side_effect=self.advance))

    def advance(self, delta):
        self.seconds += delta

    def reader(self):
        return scanner.SurvivalWire(TARGET, NONCE, PLAYER, ring=True)

    def test_baseline_is_reread_and_each_wrap_selects_one_new_immutable_wire(self):
        region = self.region
        with patch.object(scanner.locator, "discover", wraps=scanner.locator.discover) as survey, \
                self.reader() as reader:
            region.reads.clear()
            first = reader.snapshot()
            self.assertTrue(first["baseline"])
            self.assertFalse(first["telemetryReady"])
            self.assertEqual(first["sequence"], 10)
            self.assertEqual(first["wire"], frame(10))
            for seq, header in region.headers.items():
                for offset in (slot(seq), header+5, header+16, header+16+len(frame(seq))):
                    self.assertTrue(any(a <= START+offset < a+n for a, n in region.reads),
                                    f"slot {seq} was not fully revisited after discovery")
            self.assertEqual(survey.call_count, 2)
            marker, reference = (c.kwargs["marker"] for c in survey.call_args_list)
            self.assertEqual(marker, scanner.MARKER)
            self.assertTrue(reference.startswith(struct.pack("<I", START+region.headers[10])))
            for seq in range(11, 21):
                self.advance(.2)
                region.publish(seq)
                current = reader.snapshot()
                self.assertFalse(current["baseline"])
                self.assertTrue(current["telemetryReady"])
                self.assertEqual(current["sequence"], seq)
                evidence = current["acquisition"]
                self.assertEqual(evidence["selectedSequence"], seq)
                self.assertEqual(evidence["selectedSlot"], (seq-1) % 8)
                self.assertEqual(evidence["matchingGenerations"], 8)
                hashes = [None]*8
                for retained in range(seq-7, seq+1):
                    hashes[(retained-1) % 8] = sha256(frame(retained)).hexdigest().upper()
                self.assertEqual(evidence["slotFrameSha256"], hashes)
                self.assertEqual(current["wire"], frame(seq))
                self.assertEqual(current["wireSha256"], sha256(frame(seq)).hexdigest().upper())
                self.assertTrue(current["STOP"])
                self.assertFalse(current["inputSent"] or current["executionEligible"])
                self.assertIsNone(reader.coverage_sha256)
            self.assertEqual(survey.call_count, 2)
        self.assertTrue(region.closed)

    def test_repeated_frame_waits_for_next_slot(self):
        def advance_and_publish(delta):
            # Poll only the table until a slot changes. Never deliver a
            # second snapshot of the old generation.
            self.assertEqual(self.region.reads, [(START+TABLE, 64)])
            self.advance(delta)
            self.region.publish(11)
        with self.reader() as reader:
            reader.snapshot()
            self.region.reads.clear()
            self.sleep.side_effect = advance_and_publish
            self.assertEqual(reader.snapshot()["sequence"], 11)
            self.sleep.assert_called_once()

    def test_cross_publication_read_retries_whole_table_then_requires_stability(self):
        for repeat in (False, True):
            region = self.open.return_value = Ring()
            read = region.read
            published = []

            def crossed(address, length):
                raw = read(address, length)
                if address == START+TABLE and length == 64 and (repeat or not published):
                    published.append(11+len(published))
                    region.publish(published[-1])
                return raw

            with self.subTest(repeat=repeat), self.reader() as reader:
                reader.snapshot()
                self.advance(.2)
                with patch.object(region, "read", side_effect=crossed):
                    if repeat:
                        with self.assertRaises(ValueError):
                            reader.snapshot()
                    else:
                        self.assertEqual(reader.snapshot()["wire"], frame(11))
                self.assertTrue(published)

    def test_stalled_source_is_terminal_even_after_another_publication(self):
        with self.reader() as reader:
            reader.snapshot()
            with self.assertRaises(ValueError):
                reader.snapshot()
            self.assertLessEqual(self.seconds, scanner.MAX_SECONDS)
            self.region.publish(11)
            with self.assertRaises(ValueError):
                reader.snapshot()

    def test_duplicate_valid_table_is_ambiguous(self):
        self.region.place(self.region.data[TABLE:TABLE+64], TABLE+128)
        with self.assertRaises(ValueError), self.reader() as reader:
            reader.snapshot()
        self.assertTrue(self.region.closed)

    def test_reclaimed_partial_string_is_no_locator_but_any_invalid_live_slot_stops(self):
        for retained in (False, True):
            region = self.open.return_value = Ring()
            header = region.headers[5] if retained else region.next_header
            raw = frame(5)[:-8]+b"\0garbage"
            region.data[header+5] = 4
            struct.pack_into("<I", region.data, header+12, len(raw))
            region.place(raw+b"\0", header+16)
            with self.subTest(retained=retained):
                if retained:
                    with self.assertRaises(ValueError), self.reader():
                        pass
                else:
                    with self.reader() as reader:
                        self.assertEqual(reader.snapshot()["sequence"], 10)
                        region.publish(11)
                        self.advance(.2)
                        self.assertEqual(reader.snapshot()["sequence"], 11)

    def test_two_slow_surveys_may_span_a_rotation_but_each_link_must_overlap(self):
        original = scanner.locator.discover
        for delay in (4, 7):
            region = self.open.return_value = Ring()

            def advancing(reader, **kwargs):
                result = original(reader, **kwargs)
                if kwargs["marker"] == scanner.MARKER:
                    for seq in range(11, 15):
                        reader.publish(seq)
                else:
                    for seq in range(15, 15+delay):
                        reader.publish(seq)
                return result

            with self.subTest(delay=delay), patch.object(scanner.locator, "discover", advancing):
                if delay == 7:
                    with self.assertRaises(ValueError), self.reader():
                        pass
                else:
                    with self.reader() as reader:
                        baseline = reader.snapshot()
                        self.assertEqual(baseline["sequence"], 18)
                        self.assertTrue(baseline["baseline"])
                        self.assertFalse(baseline["telemetryReady"])

    def test_reader_never_follows_a_reference_outside_a_private_span(self):
        for damage in ("table", "header", "wire"):
            region = self.open.return_value = Ring()
            with self.subTest(damage=damage), self.reader() as reader:
                reader.snapshot()
                region.publish(11)
                ref = START+region.headers[11]
                forbidden = dict(table=START+TABLE+63, header=ref+5, wire=ref+16+len(frame(11)))[damage]
                region.reads.clear()
                with patch.object(region, "readable_private_span",
                                  side_effect=lambda a, n: not a <= forbidden < a+n):
                    with self.assertRaises(ValueError):
                        reader.snapshot()
                self.assertFalse(any(a <= forbidden < a+n for a, n in region.reads))

    def test_discovery_does_not_replace_baseline_validation(self):
        with self.reader() as reader:
            self.region.data[slot(6)+4] ^= 1
            with self.assertRaises(ValueError):
                reader.snapshot()

    def test_all_slots_require_valid_header_wire_tag_and_sequence(self):
        for damage in ("tag", "string", "length", "null", "body", "slot", "wire-ref",
                       "unaligned", "nonce", "epoch", "clock"):
            region = self.open.return_value = Ring()
            header = region.headers[6]
            if damage == "tag":
                region.data[slot(6)+4] ^= 1
            elif damage == "string":
                region.data[header+5] = 3
            elif damage == "length":
                struct.pack_into("<I", region.data, header+12, len(frame(6))+1)
            elif damage == "null":
                region.data[header+16+len(frame(6))] = 1
            elif damage == "body":
                region.data[header+16+len(scanner.MARKER)] = ord("!")
            elif damage == "slot":
                region.place(region.data[slot(5):slot(5)+8], slot(6))
            elif damage == "wire-ref":
                struct.pack_into("<I", region.data, slot(6), START+header+16)
            elif damage == "unaligned":
                bad = 0x3211
                region.place(region.data[header:header+17+len(frame(6))], bad)
                struct.pack_into("<I", region.data, slot(6), START+bad)
            elif damage == "nonce":
                region.publish(6, sessionId="d"*32)
            elif damage == "epoch":
                region.publish(6, epoch=8)
            else:
                region.publish(6, frameTime=40.)
            with self.subTest(damage=damage), self.assertRaises(ValueError), self.reader() as reader:
                reader.snapshot()

    def test_skipped_sequences_and_mutations_after_baseline_are_terminal(self):
        for damage in ("missing", "skipped", "nonce", "tag", "changed"):
            region = self.open.return_value = Ring()
            with self.subTest(damage=damage), self.reader() as reader:
                reader.snapshot()
                self.advance(.2)
                if damage != "missing":
                    region.publish(11, sessionId="a"*32 if damage == "nonce" else NONCE)
                if damage in ("missing", "skipped"):
                    region.publish(12)
                elif damage == "tag":
                    region.data[slot(11)+4] ^= 1
                elif damage == "changed":
                    # Same sequence, same time, same length, still valid JSON.
                    altered = frame(10).replace(b"Defend", b"Change")
                    self.assertNotEqual(altered, frame(10))
                    region.place(altered, region.headers[10]+16)
                with self.assertRaises(ValueError):
                    reader.snapshot()
                with self.assertRaises(ValueError):
                    reader.snapshot()

    def test_ring_is_exclusive_and_requires_boolean_selection(self):
        for options in (dict(ring=1), dict(ring=True, start_address=f"0x{START:X}"),
                        dict(ring=True, coverage_sha256="A"*64),
                        dict(ring=True, compact=True), dict(ring=True, packed=True)):
            with self.subTest(options=options), self.assertRaises(ValueError):
                scanner.SurvivalWire(TARGET, NONCE, PLAYER, **options)
        self.open.assert_not_called()
