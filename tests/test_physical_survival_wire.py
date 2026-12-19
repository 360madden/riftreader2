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
            with redirect_stdout(io.StringIO()) as output:
                self.assertEqual(scanner.main(args[:-1]+["33"]), 2)
            self.assertEqual(json.loads(output.getvalue())["status"], "blocked")


if __name__ == "__main__":
    unittest.main()
