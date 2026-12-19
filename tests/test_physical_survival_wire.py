"""Offline RR2SURV1 scanner tests using a synthetic readable region only."""
from contextlib import redirect_stdout
import hashlib
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts import physical_survival_wire as scanner
from tests.test_survival_live import NONCE, PLAYER, frame, wire


TARGET = dict(hostName="LEGION", processId=123, processStartUtcTicks="456",
              executablePath="fake.exe", executableSha256=scanner.BUILD_1182.lower(), hwnd=7)
START = 0x2000000
CHUNK = scanner.zone.CHUNK


def sample(seq=10, clock=40., **override):
    data = frame(seq, clock)
    data.update(addonVersion="0.5.1")
    data.update(override)
    return wire(data).split(b"\0")[0]


class Region:
    def __init__(self):
        self.closed = False
        self.data = bytearray(2*CHUNK)
        self.index = CHUNK - 3  # Split the marker over adjacent chunks.
        self.place(sample())

    def place(self, raw, index=None):
        i = self.index if index is None else index
        self.data[i:i+len(raw)] = raw

    def readable_private_regions(self):
        return [(START, START + len(self.data))]

    def read(self, address, length):
        offset = address-START
        if self.closed or offset < 0 or offset+length > len(self.data) or length > CHUNK:
            raise AssertionError("read outside admitted synthetic scope")
        return bytes(self.data[offset:offset+length])

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.closed = True


class Bands(Region):
    """Sparse map. All slots are readable, but only the middle starts populated."""
    width = scanner.BAND

    def __init__(self):
        super().__init__()
        self.slots = {START+i*self.width: bytearray(len(self.data)) for i in range(-1, 3)}
        self.slots[START] = self.data

    def readable_private_regions(self):
        return [(key, key+len(data)) for key, data in self.slots.items()]

    def read(self, address, length):
        base = address//self.width*self.width
        self.data = self.slots[base]
        return super().read(address-base+START, length)

    def publish(self, band, raw):
        self.data = self.slots[START+band*self.width]
        self.place(raw)


class WireTests(unittest.TestCase):
    def setUp(self):
        self.region = Region()
        self.open = self.enterContext(patch.object(scanner.zone, "ReadOnlyWindowsProcess",
                                                   return_value=self.region))
        self.pin = self.enterContext(patch.object(
            scanner.physical_rift, "select_physical", return_value=dict(
                status="ready", target=TARGET, ownerHost="LEGION")))
        self.enterContext(patch.object(scanner.physical_rift, "is_local_host",
                                       side_effect=lambda name: name == "LEGION"))
        self.seconds = 0.
        self.enterContext(patch.object(scanner.time, "monotonic", side_effect=lambda: self.seconds))
        self.sleep = self.enterContext(patch.object(scanner.time, "sleep", side_effect=self.advance))

    def advance(self, delta):
        self.seconds += delta

    def consumer(self):
        return scanner.SurvivalWire(TARGET, NONCE, PLAYER)

    def test_cross_chunk_baseline_and_advancement_need_no_selection(self):
        old = sample(sessionId="c"*32)
        self.region.place(old, 20)
        with self.consumer() as reader:
            first = reader.snapshot()
            self.assertTrue(first["baseline"])
            self.assertFalse(first["telemetryReady"])
            self.assertEqual(first["wire"], sample())
            self.assertEqual(first["wireSha256"], hashlib.sha256(sample()).hexdigest().upper())
            self.assertIsNone(first["snapshot"]["targetId"])
            first["snapshot"]["frameTime"] = 1000
            first["target"]["processId"] = 0
            self.region.place(sample(11, 40.2), 4000)
            self.advance(.2)
            new = reader.snapshot()
            self.assertTrue(new["telemetryReady"])
            self.assertEqual(new["target"], TARGET)
            self.assertEqual(new["acquisition"]["selectedSequence"], 11)
            self.assertTrue(new["STOP"])
            self.assertFalse(new["executionEligible"] or new["inputSent"])
        self.assertTrue(self.region.closed)
        self.assertEqual(self.pin.call_count, 3)
        with self.assertRaises(ValueError):
            reader.snapshot()
        with self.assertRaises(ValueError):
            reader.__enter__()

    def test_waits_bounded_time_for_next_frame(self):
        def publish(delta):
            self.advance(delta)
            self.region.place(sample(11, 40.2))
        self.sleep.side_effect = publish
        with self.consumer() as reader:
            reader.snapshot()
            self.assertEqual(reader.snapshot()["acquisition"]["scans"], 2)

    def test_late_publication_on_either_neighbor_preserves_sequence_without_expanding_again(self):
        region = self.open.return_value = Bands()
        with self.consumer() as reader:
            baseline = reader.snapshot()
            self.assertEqual(baseline["sequence"], 10)
            metrics = baseline["acquisition"]["scope"]
            self.assertEqual(metrics, dict(mode="discovered", discoveredBands=1,
                                           bandBytes=scanner.BAND, discoveryExhausted=False,
                                           readableBands=3, adjacentBands=2, spanCount=3,
                                           bytesPerScan=6*CHUNK))
            self.assertEqual(baseline["acquisition"]["matchingBands"], 1)
            metrics.clear()
            for n, band in enumerate((-1, 1, 0), 1):
                region.publish(band, sample(10+n, 40+.2*n))
                self.advance(.2)
                row = reader.snapshot()
                self.assertEqual(row["sequence"], 10+n)
                self.assertEqual(row["acquisition"]["scope"]["spanCount"], 3)
                self.assertEqual(row["acquisition"]["matchingBands"], min(1+n, 3))
            region.publish(2, sample(14, 40.8))
            with self.assertRaisesRegex(ValueError, "not-advanced"):
                reader.snapshot()

    def test_late_neighbor_cannot_hide_conflict_gap_or_mixed_epoch(self):
        for raw, error in ((sample(10, 40.01), "conflicting-generation"),
                           (sample(12, 40.4), "sequence-gap"),
                           (sample(11, 40.2, epoch=8), "mixed-epoch")):
            region = self.open.return_value = Bands()
            with self.subTest(error=error), self.consumer() as reader:
                reader.snapshot()
                region.publish(-1, raw)
                self.advance(.2)
                with self.assertRaisesRegex(ValueError, error):
                    reader.snapshot()

    def test_rediscovery_restores_proven_span_but_never_trusts_a_prior_sample(self):
        region = self.open.return_value = Bands()
        region.publish(1, sample())
        with self.consumer() as reader:
            reader.snapshot()
            self.assertIsNone(reader.coverage_sha256)
            for i, band in enumerate((-1, 2), 1):
                region.publish(band, sample(10+i, 40+.2*i))
                self.advance(.2)
                reader.snapshot()
            hint = reader.coverage_sha256
            self.assertRegex(hint, r"^[0-9A-F]{64}$")
        region = self.open.return_value = Bands()
        region.publish(1, sample())
        region.slots[START].clear()
        region.slots[START] = bytearray(2*CHUNK)
        with scanner.SurvivalWire(TARGET, NONCE, PLAYER, coverage_sha256=hint) as reader:
            baseline = reader.snapshot()
            self.assertTrue(baseline["baseline"])
            self.assertIsNone(reader.coverage_sha256)
            self.assertEqual(reader.scope["mode"], "rediscovered")
            self.assertEqual(reader.scope["discoveredBands"], 1)
            self.assertEqual(reader.scope["readableBands"], 4)
            region.publish(-1, sample(11, 40.2))
            self.advance(.2)
            self.assertEqual(reader.snapshot()["sequence"], 11)
            region.publish(2, sample(13, 40.6))
            with self.assertRaisesRegex(ValueError, "sequence-gap"):
                reader.snapshot()
            self.assertIsNone(reader.coverage_sha256)

    def test_hint_cannot_suppress_a_seed_or_cross_client_or_binding(self):
        b = START//scanner.BAND
        for hint in (scanner._fingerprint(TARGET, NONCE, PLAYER, b+1),
                     scanner._fingerprint(TARGET, "0"*32, PLAYER, b),
                     scanner._fingerprint(dict(TARGET, hwnd=8), NONCE, PLAYER, b)):
            self.open.return_value = Bands()
            with self.subTest(hint=hint), self.assertRaisesRegex(ValueError, "changed-scope"):
                with scanner.SurvivalWire(TARGET, NONCE, PLAYER, coverage_sha256=hint):
                    self.fail("accepted foreign or excluding hint")
        for address, hint in [(None, "x"), (f"0x{START:X}", "A"*64)]:
            with self.assertRaisesRegex(ValueError, "invalid-coverage-hint"):
                scanner.SurvivalWire(TARGET, NONCE, PLAYER, address, coverage_sha256=hint)

    def test_four_noncontiguous_marker_slots_need_all_positive_frames_and_never_chase_a_gap(self):
        def fake_map():
            region = self.open.return_value = Bands()
            region.slots[START+3*scanner.BAND] = bytearray(len(region.data))
            return region
        region = fake_map()
        for band in (-1, 2, 3):
            region.publish(band, sample())
        with self.consumer() as reader:
            self.assertEqual(reader.scope["readableBands"], 4)
            reader.snapshot()
            for i, band in enumerate((-1, 3, 0, 2), 1):
                region.publish(band, sample(10+i, 40+.2*i))
                self.advance(.2)
                reader.snapshot()
                if i < 4:
                    self.assertIsNone(reader.coverage_sha256)
            hint = reader.coverage_sha256
            self.assertRegex(hint, r"^[0-9A-F]{64}$")
        region = fake_map()
        with scanner.SurvivalWire(TARGET, NONCE, PLAYER, coverage_sha256=hint) as reader:
            self.assertEqual(reader.scope["discoveredBands"], 1)
            self.assertEqual(reader.scope["readableBands"], 4)
            reader.snapshot()
            region.publish(1, sample(11, 40.2))
            region.publish(3, sample(12, 40.4))
            with self.assertRaisesRegex(ValueError, "sequence-gap"):
                reader.snapshot()
        region = fake_map()
        region.publish(1, sample(11, 40.2))
        with self.assertRaisesRegex(ValueError, "changed-scope"):
            with scanner.SurvivalWire(TARGET, NONCE, PLAYER, coverage_sha256=hint):
                self.fail("omitted current seed")

    def test_four_observed_slots_can_span_multiple_holes_with_no_extra_reads(self):
        # Long-lived 1182 observations spread to offsets 0,3,4,5. No single
        # contiguous 64 MiB range can contain all newly validated sources.
        b = scanner.BAND
        def layout():
            region = self.open.return_value = Bands()
            for i in (3, 4, 5):
                region.slots[START+i*b] = bytearray(len(region.data))
            return region
        region = layout()
        for i in (3, 4, 5):
            region.publish(i, sample())
        with self.consumer() as reader:
            self.assertEqual(reader.scope["readableBands"], 4)
            self.assertEqual(reader.scope["adjacentBands"], 0)
            self.assertEqual(reader.scope["bytesPerScan"], 8*CHUNK)
            reader.snapshot()
            for n, band in enumerate((0, 3, 5, 4), 1):
                region.publish(band, sample(10+n, 40+n*.2))
                self.advance(.2)
                reader.snapshot()
                if n < 4:
                    self.assertIsNone(reader.coverage_sha256)
            hint = reader.coverage_sha256
            self.assertRegex(hint, "^[A-F0-9]{64}$")
        region = layout()
        with scanner.SurvivalWire(TARGET, NONCE, PLAYER, coverage_sha256=hint) as reader:
            self.assertEqual(reader.scope["readableBands"], 4)
            self.assertTrue(reader.snapshot()["baseline"])
            region.publish(1, sample(11, 40.2))
            region.publish(5, sample(12, 40.4))
            with self.assertRaisesRegex(ValueError, "sequence-gap"):
                reader.snapshot()
        region = layout()
        region.publish(2, sample())
        with self.assertRaisesRegex(ValueError, "changed-scope"), \
                scanner.SurvivalWire(TARGET, NONCE, PLAYER, coverage_sha256=hint):
            self.fail("suppressed a current marker in an old gap")

    def test_sparse_slots_never_span_more_than_the_discovery_budget(self):
        region = self.open.return_value = Bands()
        region.slots[START+scanner.locator.MAX_SCAN_BYTES] = bytearray(len(region.data))
        for i in (1, 2, scanner.locator.MAX_SCAN_BYTES//scanner.BAND):
            region.publish(i, sample())
        with self.assertRaisesRegex(ValueError, "scope-budget-exceeded"), self.consumer():
            self.fail("unbounded layout")

    def test_packed_layout_preserves_all_frames_exceeding_the_eight_band_limit(self):
        class Packed(Bands):
            width = scanner.PACKED_BAND
        region = self.open.return_value = Packed()
        for i in range(8, 89, 8):
            region.slots[START+i*region.width] = bytearray(len(region.data))
            region.publish(i, sample())
        with scanner.SurvivalWire(TARGET, NONCE, PLAYER, packed=True) as reader:
            self.assertEqual(reader.scope["mode"], "packed")
            self.assertEqual(reader.scope["discoveredBands"], 12)
            self.assertEqual(reader.scope["bandBytes"], scanner.MIB)
            self.assertLessEqual(reader.scope["bytesPerScan"], scanner.MAX_SCOPE)
            self.assertEqual(reader.snapshot()["acquisition"]["matchingBands"], 12)
            layout = reader.scope
            for i in range(1, 12):
                region.publish(i*8, sample(10+i, 40+i*.2))
                self.advance(.2)
                self.assertEqual(reader.snapshot()["sequence"], 10+i)
                self.assertEqual(reader.scope, layout)
            self.assertIsNone(reader.coverage_sha256)
            region.publish(0, sample(23, 42.6))
            with self.assertRaisesRegex(ValueError, "sequence-gap"):
                reader.snapshot()

    def test_packed_layout_never_discards_a_band_or_accepts_an_address_hint(self):
        for options in (dict(packed=1), dict(packed=True, compact=True),
                        dict(packed=True, coverage_sha256="A"*64), dict(packed=True, start_address="0x2000000")):
            with self.assertRaisesRegex(ValueError, "packed-option"):
                scanner.SurvivalWire(TARGET, NONCE, PLAYER, **options)

        class Packed(Bands):
            width = scanner.PACKED_BAND
        region = self.open.return_value = Packed()
        for i in range(65):
            region.slots[START+i*region.width] = bytearray(len(region.data))
            region.publish(i, sample())
        with self.assertRaisesRegex(ValueError, "ambiguous-scope"), \
                scanner.SurvivalWire(TARGET, NONCE, PLAYER, packed=True):
            self.fail("the 65th populated band must block the read")
        width = scanner.PACKED_BAND
        with self.assertRaisesRegex(ValueError, "scope-budget-exceeded"):
            scanner._compact_slots(set(range(64)), [(64*width-3, 10)], width)

    def test_dropped_packed_discovery_witness_or_short_read_is_terminal(self):
        original = scanner.locator.discover
        for replace in (dict(validatedMarkerCandidates=2), dict(shortReads=1),
                        dict(candidateStartAddresses=[])):
            def survey(*args, **kwargs):
                return dict(original(*args, **kwargs), **replace)
            self.region.closed = False
            with patch.object(scanner.locator, "discover", side_effect=survey), \
                    self.assertRaisesRegex(ValueError, "incomplete-packed-survey"), \
                    scanner.SurvivalWire(TARGET, NONCE, PLAYER, packed=True):
                self.fail("discovery evidence was incomplete")

    def test_compact_slots_watch_all_five_allocations_and_never_slide(self):
        class Compact(Bands):
            width = 8*scanner.MIB
        region = self.open.return_value = Compact()
        for i in range(3, 13):
            region.slots[START+i*region.width] = bytearray(len(region.data))
        # Eight half-bands spread over six full ones.
        occupied = [0, 1, 4, 6, 7, 8, 9, 10]
        for i in occupied:
            region.publish(i, sample())
        with scanner.SurvivalWire(TARGET, NONCE, PLAYER, compact=True) as reader:
            self.assertEqual(reader.scope["bandBytes"], region.width)
            self.assertEqual(reader.scope["mode"], "compact")
            self.assertEqual(reader.scope["readableBands"], 8)
            self.assertEqual(reader.scope["bytesPerScan"], 16*CHUNK)
            self.assertEqual(reader.snapshot()["acquisition"]["matchingBands"], 8)
            for n, i in enumerate(occupied, 1):
                region.publish(i, sample(10+n, 40+n*.2))
                self.advance(.2)
                self.assertEqual(reader.snapshot()["sequence"], 10+n)
                self.assertIsNone(reader.coverage_sha256)
            region.publish(2, sample(19, 41.8))
            region.publish(0, sample(20, 42.))
            with self.assertRaisesRegex(ValueError, "sequence-gap"):
                reader.snapshot()
        region.closed = False
        with self.assertRaisesRegex(ValueError, "ambiguous-scope"), \
                scanner.SurvivalWire(TARGET, NONCE, PLAYER, compact=True):
            self.fail("nine populated slots must never be pruned")

    def test_compact_admission_keeps_byte_budget_and_has_no_hint_or_explicit_address(self):
        for options in (dict(compact=1), dict(compact=True, start_address=f"0x{START:X}"),
                        dict(compact=True, coverage_sha256="A"*64)):
            with self.assertRaises(ValueError):
                scanner.SurvivalWire(TARGET, NONCE, PLAYER, **options)
        region = self.open.return_value = Bands()
        for i in range(3, 6):
            region.slots[START+i*scanner.BAND] = bytearray(len(region.data))
        for i in range(1, 6):
            region.publish(i, sample())
        with patch.object(region, "readable_private_regions", side_effect=[
                region.readable_private_regions(), [(0x10000, START+7*scanner.BAND)]]):
            with scanner.SurvivalWire(TARGET, NONCE, PLAYER, compact=True) as reader:
                self.assertEqual(reader.scope["discoveredBands"], 6)
                self.assertEqual(reader.scope["readableBands"], 8)
                self.assertEqual(reader.scope["bytesPerScan"], scanner.MAX_SCOPE)
                self.assertTrue(all(any(a <= k < b for a, b in reader._spans)
                                    for k in range(START, START+6*scanner.BAND, scanner.BAND)))

    def test_compact_frame_straddling_a_boundary_needs_both_slots(self):
        b = scanner.COMPACT_BAND
        match = (10*b-20, 80)
        self.assertIn(10, scanner._compact_slots({9}, [match]))
        with self.assertRaisesRegex(ValueError, "scope-budget-exceeded"):
            scanner._compact_slots(set(range(2, 10)), [match])
        region = self.open.return_value = Bands()
        with patch.object(region, "readable_private_regions", side_effect=[
                region.readable_private_regions(), [(START, START+CHUNK)]]):
            with self.assertRaisesRegex(ValueError, "lost-discovery-frame"), \
                    scanner.SurvivalWire(TARGET, NONCE, PLAYER, compact=True):
                self.fail("truncated validated frame")

    def test_identical_generation_copies_count_all_matching_bands(self):
        region = self.open.return_value = Bands()
        with self.consumer() as reader:
            region.publish(-1, sample())
            metrics = reader.snapshot()["acquisition"]
            self.assertEqual(metrics["matchingBands"], 2)
            self.assertEqual(metrics["matchingGenerations"], 1)

    def test_overlap_is_counted_once_and_coverage_cannot_exceed_64_mib(self):
        for second, expected in ((1, 4), (2, 5)):
            region = self.open.return_value = Bands()
            region.publish(second, sample(11, 40.2))
            sparse = region.readable_private_regions()
            continuous = [(START-scanner.BAND, START), (START, START+4*scanner.BAND)]
            with self.subTest(second=second), patch.object(
                    region, "readable_private_regions", side_effect=[sparse, continuous]):
                reader = self.consumer()
                if second == 1:
                    with reader:
                        self.assertEqual(reader._spans, [(START-scanner.BAND, START+3*scanner.BAND)])
                else:
                    with self.assertRaisesRegex(ValueError, "scope-budget-exceeded"), reader:
                        self.fail("over-budget scope accepted")
                self.assertTrue(region.closed)
                self.assertEqual(reader.scope["spanCount"], 1)
                self.assertEqual(reader.scope["bytesPerScan"], expected*scanner.BAND)
                self.assertEqual(reader.scope["discoveredBands"], 2)

    def test_three_contiguous_seeds_keep_every_seed_and_both_edges_under_budget(self):
        region = self.open.return_value = Bands()
        region.publish(1, sample(11, 40.2))
        region.publish(2, sample(12, 40.4))
        b = scanner.BAND
        with patch.object(region, "readable_private_regions", side_effect=[
                region.readable_private_regions(), [(START-b, START+4*b)]]):
            with self.consumer() as reader:
                self.assertEqual(reader._spans, [(START-b//2, START+3*b+b//2)])
                self.assertEqual(reader.scope["bytesPerScan"], 64*1024*1024)
                self.assertEqual(reader.scope["flankBytes"], b//2)
                self.assertEqual(reader.scope["adjacentBands"], 2)

    def test_full_four_band_span_preserves_sparse_interior_but_not_outer_neighbors(self):
        b = scanner.BAND
        for occupied in ((-1, 0, 2), (-1, 0, 1, 2), (-1, 0, 3)):
            region = self.open.return_value = Bands()
            region.slots[START+3*b] = bytearray(len(region.data))
            for band in occupied:
                region.publish(band, sample())
            with self.subTest(occupied=occupied), patch.object(
                    region, "readable_private_regions", side_effect=[
                        region.readable_private_regions(), [(0x10000, START+5*b)]]):
                reader = self.consumer()
                if occupied[-1] == 3:
                    with self.assertRaisesRegex(ValueError, "scope-budget-exceeded"), reader:
                        self.fail("five-band envelope accepted")
                else:
                    with reader:
                        self.assertEqual(reader._spans, [(START-b, START+3*b)])
                        self.assertEqual(reader.scope["bytesPerScan"], 64*1024*1024)
                        self.assertEqual(reader.scope["flankBytes"], 0)
                        self.assertEqual(reader.scope["adjacentBands"], 4-len(occupied))

    def test_discovery_still_rejects_more_than_four_independent_seeds(self):
        region = self.open.return_value = Bands()
        region.slots[START+3*scanner.BAND] = bytearray(len(region.data))
        for band in range(-1, 4):
            region.publish(band, sample())
        with self.assertRaisesRegex(ValueError, "missing-or-ambiguous-scope"), self.consumer():
            self.fail("too many discovered bands")

    def test_duplicate_forever_vetoes_and_cannot_reactivate(self):
        with self.consumer() as reader:
            reader.snapshot()
            with self.assertRaisesRegex(ValueError, "not-advanced"):
                reader.snapshot()
            self.assertLessEqual(self.seconds, scanner.MAX_SECONDS)
            self.region.place(sample(11, 40.2))
            with self.assertRaisesRegex(ValueError, "invalidated"):
                reader.snapshot()

    def test_newest_does_not_hide_gaps_invalid_identity_or_regression(self):
        for raw in (sample(11, 40.), sample(11, 42.), sample(10, 40.1),
                    sample(12, 40.4), sample(11, 40.2, epoch=8),
                    sample(11, 40.2, playerId="u0000000000000001"),
                    sample(11, 40.2, status="unavailable"),
                    sample(11, 40.2, addonVersion="unknown"),
                    sample(11, 40.2, player=dict(id="u0000000000000002"))):
            with self.subTest(frame=hashlib.sha256(raw).hexdigest()):
                self.region = self.open.return_value = Region()
                with self.consumer() as reader:
                    reader.snapshot()
                    self.region.place(raw, 50)
                    self.advance(.2)
                    with self.assertRaises(ValueError):
                        reader.snapshot()

    def test_gap_even_if_all_intermediate_frames_remain_in_memory(self):
        with self.consumer() as reader:
            reader.snapshot()
            self.region.place(sample(11, 40.2), 50)
            self.region.place(sample(12, 40.4), 5000)
            self.advance(.4)
            with self.assertRaisesRegex(ValueError, "sequence-gap"):
                reader.snapshot()

    def test_late_consumer_and_slow_source_fail(self):
        with self.consumer() as reader:
            reader.snapshot()
            self.advance(.61)
            with self.assertRaisesRegex(ValueError, "host-gap"):
                reader.snapshot()
        self.region = self.open.return_value = Region()
        with self.consumer() as reader:
            reader.snapshot()
            self.region.place(sample(11, 40.01))
            self.advance(.4)
            with self.assertRaisesRegex(ValueError, "clock-drift"):
                reader.snapshot()

    def test_utc_window_cannot_replay_even_when_source_would_advance(self):
        with self.consumer() as reader:
            first = reader.snapshot()
            self.region.place(sample(11, 40.2))
            self.advance(.2)
            with patch.object(scanner.zone, "utc", return_value=first["acquisition"]["hostReadStartedUtc"]):
                with self.assertRaisesRegex(ValueError, "host-clock-regressed"):
                    reader.snapshot()

    def test_bad_owner_or_noncanonical_scope_does_not_read(self):
        for target in (dict(TARGET, processId=True), dict(TARGET, executableSha256="a"*64),
                       dict(TARGET, hostName="OTHER")):
            with self.subTest(target=target), self.assertRaises(ValueError):
                scanner.SurvivalWire(target, NONCE, PLAYER)
        for nonce, player in (("x", PLAYER), (NONCE, "u"+"0"*16)):
            with self.assertRaises(ValueError):
                scanner.SurvivalWire(TARGET, nonce, player)
        self.open.assert_not_called()
        with self.assertRaises(ValueError):
            with scanner.SurvivalWire(TARGET, NONCE, PLAYER, "0x00123"):
                self.fail("bad scope accepted")
        self.open.assert_not_called()

    def test_explicit_scope_is_bounded_without_discovery(self):
        self.region.data = bytearray(64*scanner.MIB)
        self.region.place(sample())
        with patch.object(scanner.locator, "discover") as discovery:
            with scanner.SurvivalWire(TARGET, NONCE, PLAYER, f"0x{START:X}") as reader:
                self.assertEqual(reader.snapshot()["sequence"], 10)
                self.assertEqual(reader._spans, [(START, START + 64*scanner.MIB)])
                self.assertEqual(reader.scope, dict(mode="explicit", spanCount=1,
                                                   bytesPerScan=64*scanner.MIB))
        discovery.assert_not_called()

    def test_wrong_nonce_never_admitted_as_a_baseline(self):
        self.region.place(sample(sessionId="c"*32))
        with self.assertRaisesRegex(ValueError, "missing-or-ambiguous-scope"):
            with self.consumer():
                self.fail("wrong nonce admitted")
        self.assertTrue(self.region.closed)

    def test_build_rechecked_before_exposing_reader_and_at_close(self):
        good = self.pin.return_value
        other = dict(good, target=dict(TARGET, processStartUtcTicks="555"))
        self.pin.side_effect = [good, other]
        with patch.object(self.region, "read") as read:
            with self.assertRaisesRegex(ValueError, "target-changed"):
                with self.consumer():
                    self.fail("changed target admitted")
            read.assert_not_called()
        self.assertTrue(self.region.closed)
        self.region = self.open.return_value = Region()
        self.pin.side_effect = [good, good, other]
        with self.assertRaisesRegex(ValueError, "target-changed"):
            with self.consumer() as reader:
                reader.snapshot()
        self.assertTrue(self.region.closed)

    def test_incomplete_scope_or_mutated_wire_never_returns_a_frame(self):
        with self.consumer() as reader:
            with patch.object(self.region, "read", return_value=b""):
                with self.assertRaisesRegex(ValueError, "short-read"):
                    reader.snapshot()
        self.region = self.open.return_value = Region()
        with self.consumer() as reader:
            original = self.region.read
            def changed(address, size):
                return b"x"*size if size == len(sample()) else original(address, size)
            with patch.object(self.region, "read", side_effect=changed):
                with self.assertRaisesRegex(ValueError, "wire-changed"):
                    reader.snapshot()

    def test_cli_reports_timing_and_digest_without_nonce(self):
        with TemporaryDirectory() as temp:
            path = Path(temp)/"target.json"
            path.write_text(json.dumps(dict(target=TARGET)), encoding="ascii")
            def emit(delta):
                self.advance(.2)
                self.region.place(sample(11, 40.2))
            self.sleep.side_effect = emit
            args = ["--target", str(path), "--session-id", NONCE, "--player-id", PLAYER, "--samples", "2"]
            with redirect_stdout(io.StringIO()) as output:
                self.assertEqual(scanner.main(args), 0)
            self.assertNotIn(NONCE, output.getvalue())
            self.assertNotIn(PLAYER, output.getvalue())
            result = json.loads(output.getvalue())
            self.assertEqual([s["sequence"] for s in result["samples"]], [10, 11])
            self.assertEqual(result["samples"][0]["acquisition"]["scope"]["bytesPerScan"], 2*CHUNK)
            self.assertNotIn(f"0x{START:X}", output.getvalue())
            self.region = self.open.return_value = Region()
            self.sleep.side_effect = self.advance
            with redirect_stdout(io.StringIO()) as output:
                self.assertEqual(scanner.main(args), 2)
            blocked = json.loads(output.getvalue())
            self.assertEqual(blocked["reason"], "survival-wire-frame-not-advanced")
            self.assertEqual(blocked["scope"]["spanCount"], 1)
            self.assertNotIn(f"0x{START:X}", output.getvalue())
            self.assertNotIn(NONCE, output.getvalue())
            with redirect_stdout(io.StringIO()) as output:
                self.assertEqual(scanner.main(args[:-1]+["33"]), 2)
            self.assertEqual(json.loads(output.getvalue())["status"], "blocked")

    def test_long_read_only_survey_uses_private_session_file_and_rejects_oversize(self):
        with TemporaryDirectory() as temp:
            path, session = Path(temp)/"target.json", Path(temp)/"nonce"
            path.write_text(json.dumps(TARGET), encoding="ascii")
            session.write_text(NONCE, encoding="ascii")
            def publish(_):
                self.advance(.2)
                self.region.place(sample(10+round(self.seconds*5), 40+self.seconds))
            self.sleep.side_effect = publish
            args = ["--target", str(path), "--session-file", str(session), "--player-id", PLAYER,
                    "--samples", "33", "--survey-coverage"]
            with redirect_stdout(io.StringIO()) as output:
                self.assertEqual(scanner.main(args), 0)
            self.assertEqual(len(json.loads(output.getvalue())["samples"]), 33)
            self.assertNotIn(NONCE, output.getvalue())
            session.write_text(NONCE+" "*100, encoding="ascii")
            with redirect_stdout(io.StringIO()) as output:
                self.assertEqual(scanner.main(args), 2)
            self.assertEqual(json.loads(output.getvalue())["reason"], "survival-wire-invalid-session-file")

    def test_cli_captures_discovered_hint_before_close_and_prints_after_check(self):
        with TemporaryDirectory() as temp:
            path = Path(temp)/"target.json"
            path.write_text(json.dumps(TARGET), encoding="ascii")
            region = self.open.return_value = Bands()
            region.publish(1, sample())
            def emit(_):
                self.advance(.2)
                if self.seconds < .3:
                    region.publish(-1, sample(11, 40.2))
                else:
                    region.publish(2, sample(12, 40.4))
            self.sleep.side_effect = emit
            args = ["--target", str(path), "--session-id", NONCE, "--player-id", PLAYER, "--samples", "3"]
            with redirect_stdout(io.StringIO()) as output:
                self.assertEqual(scanner.main(args), 0)
            self.assertTrue(region.closed)
            self.assertEqual(self.pin.call_count, 3)
            self.assertEqual(json.loads(output.getvalue())["coverageSha256"],
                             scanner._fingerprint(TARGET, NONCE, PLAYER, START//scanner.BAND-1))


if __name__ == "__main__":
    unittest.main()
