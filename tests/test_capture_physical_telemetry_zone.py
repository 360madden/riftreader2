"""Offline, fake-memory tests for the guarded read-only physical Telemetry zone capture."""
from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from scripts import capture_physical_telemetry_zone as cap
from scripts import replay_physical_telemetry_zone as verify
from tests.test_physical_zone_context import typed_report_1179
from tests.test_replay_physical_telemetry_zone import ZoneEvidenceTests, SELF, ZONE, SESSION

HOST = "RIFT-STATION"
PID = 123
START = 0x13000000
SHA = verify.SHA_1179


def lua(seq, *, player=SELF, zone=ZONE):
    doc = ZoneEvidenceTests.frame(seq)
    doc["playerId"] = f"u{player:016X}"
    doc["playerTelemetry"]["id"] = doc["playerId"]
    doc["playerTelemetry"]["zone"]["id"] = zone
    return verify.PREFIX + json.dumps(doc, separators=(",", ":")).encode() + verify.SUFFIX


class FakeRead:
    def __init__(self, buffer):
        self.buffer = buffer
        self.calls = []

    def read(self, address, size):
        self.calls.append((address, size))
        offset = address - START
        if offset < 0:
            return b""
        return bytes(self.buffer[offset:offset+size])


class FakeProcess:
    def __init__(self, pid):
        self.pid, self.calls = pid, []

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return None

    def read(self, addr, count):
        self.calls.append((addr, count))
        return b""


class PrivateSpanTests(unittest.TestCase):
    def setUp(self):
        self.reader = cap.ReadOnlyWindowsProcess(PID)
        self.reader.handle = 1234
        self.reader.kernel = Mock(spec=["VirtualQueryEx"])
        self.query = self.reader.kernel.VirtualQueryEx
        self.record = dict(baseAddress=START, regionSize=cap.CHUNK, state=0x1000,
                           type=0x20000, protect=0x04)
        self.returned = cap.ctypes.sizeof(cap._MemoryBasicInformation)

        def query(handle, address, output, size):
            self.assertEqual(handle, self.reader.handle)
            self.assertEqual(size, cap.ctypes.sizeof(cap._MemoryBasicInformation))
            info = cap.ctypes.cast(output, cap.ctypes.POINTER(cap._MemoryBasicInformation)).contents
            for key, value in self.record.items():
                setattr(info, key, value)
            return self.returned

        self.query.side_effect = query

    def test_exact_end_and_one_byte_overrun_use_only_one_query_each(self):
        end = START+cap.CHUNK
        for address, length, expected in ((START, cap.CHUNK, True), (end-8, 8, True),
                                          (end-8, 9, False), (end, 1, False), (START-1, 2, False)):
            with self.subTest(address=address, length=length):
                self.query.reset_mock()
                self.assertIs(self.reader.readable_private_span(address, length), expected)
                self.query.assert_called_once()
                self.assertEqual(self.query.call_args.args[1].value, address)

    def test_committed_private_protection_is_rechecked_without_caching(self):
        for protection in (0x02, 0x04, 0x08, 0x20, 0x40, 0x80):
            self.record["protect"] = protection
            self.assertTrue(self.reader.readable_private_span(START, 16))
            self.record["protect"] |= 0x100
            self.assertFalse(self.reader.readable_private_span(START, 16))
        self.record["protect"] = 0x04
        for failure in (dict(protect=1), dict(protect=0x10), dict(state=0x2000),
                        dict(type=0x40000), dict(type=0x1000000), dict(regionSize=0),
                        dict(baseAddress=0), dict(baseAddress=START+1),
                        dict(regionSize=cap.locator.MAX_ADDR)):
            with self.subTest(failure=failure), patch.dict(self.record, failure):
                self.assertFalse(self.reader.readable_private_span(START, 16))

    def test_incomplete_query_or_failed_handle_is_not_permission(self):
        self.returned -= 1
        self.assertFalse(self.reader.readable_private_span(START, 8))
        self.returned = 0
        self.assertFalse(self.reader.readable_private_span(START, 8))
        self.query.side_effect = OSError("unavailable")
        self.assertFalse(self.reader.readable_private_span(START, 8))

    def test_invalid_read_or_closed_handle_never_queries(self):
        for address, length in ((True, 8), (0xFFFF, 16), (float(START), 8), (START, False),
                                (START, 0), (START, cap.CHUNK+1), (cap.locator.MAX_ADDR-8, 8)):
            self.assertFalse(self.reader.readable_private_span(address, length))
        self.reader.handle = None
        self.assertFalse(self.reader.readable_private_span(START, 8))
        self.query.assert_not_called()


class CaptureTests(unittest.TestCase):
    def setUp(self):
        # Keep fake acquisitions independent of the host reader registration.
        self.enterContext(patch.dict("os.environ", {
            "RR2_PHYSICAL_TOOLS_ROOT": "debug", "RR2_NATIVE_READER": "",
        }))
        self.target = {"hostName":HOST,"processId":PID,
                       "processStartUtcTicks":"638000000000000001",
                       "executableSha256":SHA,"executablePath":r"C:\Games\RIFT\rift_x64.exe","hwnd":123}
        self.selection = {"status":"ready","ownerHost":HOST,"target":self.target}

    def test_32_bit_python_refuses_before_loading_process_apis(self):
        with patch.object(cap.sys, "platform", "win32"), \
                patch.object(cap.ctypes, "sizeof", return_value=4), \
                patch.object(cap.ctypes, "WinDLL", create=True) as load_kernel:
            self.assertFalse(cap.supports_readonly_windows_process())
            with self.assertRaisesRegex(OSError, "requires 64-bit Python on Windows"):
                cap.ReadOnlyWindowsProcess(PID).__enter__()
        load_kernel.assert_not_called()

    def test_canonical_bounds_reject_before_process_inspection(self):
        with patch.object(cap.socket, "gethostname", return_value=HOST), \
             patch.object(cap.physical_rift, "select_physical") as select:
            for invalid in ("0x0","0x1000","0X13000000","0x013000000","0x1300000a",
                            "0xgarbage","0x7FFFFFFFFFFF"):
                with self.subTest(start=invalid), self.assertRaises(ValueError):
                    cap.admission(PID, invalid, cap.CHUNK, 0)
            for size in (0,cap.CHUNK-1,128*1024*1024+cap.CHUNK,True):
                with self.subTest(size=size), self.assertRaises(ValueError):
                    cap.admission(PID,"0x13000000",size,0)
            select.assert_not_called()

    def test_exact_1179_admission_and_wrong_build_refusal(self):
        with patch.object(cap.socket, "gethostname", return_value=HOST), \
             patch.object(cap.physical_rift,"select_physical",return_value=self.selection):
            self.assertEqual(cap.admission(PID,"0x13000000",cap.CHUNK,600)[1],START)
            self.selection["target"]["executableSha256"] = verify.SHA_1182.lower()
            self.assertEqual(cap.admission(PID,"0x13000000",cap.CHUNK,600)[1],START)

        other = deepcopy(self.selection)
        other["target"]["executableSha256"] = "F" * 64
        with patch.object(cap.socket, "gethostname", return_value=HOST), \
             patch.object(cap.physical_rift,"select_physical",return_value=other):
            with self.assertRaisesRegex(ValueError,"physical-epoch-or-build-unavailable"):
                cap.admission(PID,"0x13000000",cap.CHUNK,0)

    def test_an_explicit_nonlocal_host_refuses_before_selecting_process(self):
        with patch.object(cap.socket, "gethostname", return_value=HOST), \
             patch.object(cap.physical_rift, "select_physical") as select:
            with self.assertRaisesRegex(ValueError, "wrong-host"):
                cap.admission(PID, "0x13000000", cap.CHUNK, 0, expected_host="OTHER-PC")
        select.assert_not_called()

    def test_bounded_scan_keeps_wire_hashes_and_source_metadata(self):
        data=bytearray(cap.CHUNK + 64*1024)
        first, second=lua(1),lua(2)
        data[300:300+len(first)]=first
        data[10_000:10_000+len(second)]=second
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/"pass-01"
            fake=FakeRead(data)
            row=cap.scan(fake,path,start=START,scan_bytes=cap.CHUNK,
                         expected_player=f"u{SELF:016X}")
            self.assertEqual(row["hits"],2)
            self.assertEqual(row["readBytes"],cap.CHUNK)
            self.assertEqual(row["failedChunks"],0)
            self.assertEqual([x["seq"] for x in row["frames"]],[1,2])
            for rec in row["frames"]:
                wire=Path(rec["wire"]).read_bytes()
                self.assertEqual(verify.digest(wire),rec["sha"])
                self.assertEqual(rec["zoneId"],ZONE)
            self.assertEqual(fake.calls[0],(START,cap.CHUNK))
            self.assertEqual(len(fake.calls),3)

    def test_scan_refuses_unknown_player_without_claiming_source(self):
        data=bytearray(cap.CHUNK + 64*1024)
        wire=lua(1,player=98765)
        data[300:300+len(wire)]=wire
        with TemporaryDirectory() as tmp:
            result=cap.scan(FakeRead(data),Path(tmp)/"pass",start=START,
                            scan_bytes=cap.CHUNK,expected_player=f"u{SELF:016X}")
            self.assertEqual(result["hits"],1)
            self.assertEqual(result["frames"][0]["error"],"schema-or-player-zone")

    def test_scan_keeps_sha_pinned_excluded_other_publisher_epoch(self):
        old = json.loads(lua(8)[len(verify.PREFIX):-len(verify.SUFFIX)])
        old["epoch"] = 57
        stale = (verify.PREFIX + json.dumps(old, separators=(",", ":")).encode()
                 + verify.SUFFIX)
        current = [lua(3), lua(4)]
        data = bytearray(cap.CHUNK)
        for offset, wire in zip((512, 8192, 16384),
                                (stale, *current)):
            data[offset:offset+len(wire)] = wire
        with TemporaryDirectory() as tmp:
            result = cap.scan(
                FakeRead(data), Path(tmp)/"pass", start=START,
                scan_bytes=cap.CHUNK,
                expected_player=f"u{SELF:016X}",
                selected_publisher={"sessionId": SESSION, "epoch": 1})
            self.assertEqual(result["hits"], 3)
            self.assertEqual(result["excludedSourceFrameCount"], 1)
            excluded = result["frames"][0]
            self.assertEqual(excluded["error"], "nonselected-publisher-generation")
            self.assertEqual(excluded["epoch"], 57)
            self.assertEqual(
                verify.digest(Path(excluded["wire"]).read_bytes()),
                excluded["excludedSha256"])
            self.assertNotIn("sha", excluded)
            for row in result["frames"][1:]:
                self.assertEqual(row["epoch"], 1)
                self.assertIn("sha", row)

    def test_scan_invalid_generation_rejects_before_directory_creation(self):
        with TemporaryDirectory() as tmp:
            for bad in ({"sessionId": SESSION, "epoch": True},
                        {"sessionId": "wrong", "epoch": 1},
                        {"sessionId": SESSION},
                        []):
                location = Path(tmp)/"not-created"
                with self.subTest(value=bad), self.assertRaisesRegex(
                        ValueError, "invalid-selected-publisher-generation"):
                    cap.scan(FakeProcess(123), location, start=START,
                             scan_bytes=cap.CHUNK, expected_player=f"u{SELF:016X}",
                             selected_publisher=bad)
                self.assertFalse(location.exists())

    def _fake_native(self, selection, kind, output):
        self.assertEqual(kind,"zone-context")
        row=typed_report_1179()
        row["observation"]["selfKey"]=SELF
        row["observation"]["identity"]["processId"]=PID
        row["observation"]["identity"]["processStartUtcTicks"]=int(self.target["processStartUtcTicks"])
        row["observation"]["identity"]["executableSha256"]=SHA
        row["observation"]["identity"]["executablePath"]=self.target["executablePath"]
        Path(output).write_text(json.dumps(row),encoding="utf-8")
        from scripts import physical_rift
        return {"status":"complete","target":selection["target"],"nativeRead":kind,
                "nativeOutput":str(output),
                "nativeSourceSha256":verify.digest(Path(output).read_bytes()),
                "nativeValues":physical_rift._native_values("zone-context",row)}

    def test_collect_brackets_two_scans_and_only_claims_after_source_replay(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)/"result"
            calls=[]
            def scan(reader,folder,**kwargs):
                folder.mkdir()
                n=len(calls)+1
                calls.append((n,kwargs))
                values=(1,2) if n==1 else (2,3)
                return {"startedAtUtc":f"2026-11-20T10:50:{n+10:02d}Z",
                        "completedAtUtc":f"2026-11-20T10:50:{n+10:02d}.5Z",
                        "readBytes":cap.CHUNK,"failedChunks":0,"hits":2,
                        "frames":[{"addr":f"0x{START+x:x}","seq":x,
                                   "epoch":1,"session":SESSION,
                                   "clock":float(x),"zoneId":ZONE,
                                   "wire":str(folder/f"frame-{i:02d}.wire"),
                                   "sha":f"{x:064X}"} for i,x in enumerate(values,1)]}
            with (patch.object(cap.socket,"gethostname",return_value=HOST),
                  patch.object(cap.physical_rift,"select_physical",return_value=self.selection) as select,
                  patch.object(cap.physical_rift,"read_native",side_effect=self._fake_native) as native,
                  patch.object(cap,"scan",side_effect=scan),
                  patch.object(cap.verify,"replay",return_value={"status":"matching-candidates"}) as verify_call,
                  patch.object(cap.time,"sleep") as sleep):
                path,report=cap.collect(PID,root,start_address="0x13000000",
                                        scan_bytes=cap.CHUNK,gap_ms=600,
                                        reader_factory=FakeProcess)
            self.assertEqual(report["status"],"matching-candidates")
            self.assertEqual(report["newSourceSequenceCount"],1)
            self.assertEqual(len(calls),2)
            self.assertEqual(native.call_count,2)
            self.assertEqual(select.call_count,5)
            verify_call.assert_called_once_with(path)
            sleep.assert_called_once_with(0.6)
            self.assertEqual(json.loads(path.read_text()),report)

    def test_relative_cli_output_matches_native_absolute_output_contract(self):
        with TemporaryDirectory() as tmp:
            project_root = Path(tmp)
            (project_root / "artifacts").mkdir()
            relative = Path("artifacts") / "target-capture"

            def native(selection, kind, *, output):
                # physical_rift.read_native resolves relative outputs under ROOT.
                actual = Path(output)
                if not actual.is_absolute():
                    actual = project_root / actual
                return self._fake_native(selection, kind, actual)

            with (patch.object(cap, "ROOT", project_root),
                  patch.object(cap.socket, "gethostname", return_value=HOST),
                  patch.object(cap.physical_rift, "select_physical", return_value=self.selection),
                  patch.object(cap.physical_rift, "read_native", side_effect=native) as reader):
                path, report = cap.collect(PID, relative, scan_bytes=cap.CHUNK,
                                           gap_ms=0, reader_factory=FakeProcess)
            self.assertEqual(path, project_root / relative / "summary.json")
            self.assertEqual(reader.call_count, 2)
            self.assertEqual(report["status"], "unqualified")  # No Lua frames in fake memory.
            self.assertTrue((path.parent / "native-before.json").is_file())
            self.assertTrue((path.parent / "native-after.json").is_file())

    def test_changed_process_early_refuses_second_scan(self):
        old, new = self.selection, deepcopy(self.selection)
        new["target"]["processStartUtcTicks"] = "9999"
        with TemporaryDirectory() as tmp, \
             patch.object(cap.socket,"gethostname",return_value=HOST), \
             patch.object(cap.physical_rift,"select_physical",side_effect=[old,new]), \
             patch.object(cap.physical_rift,"read_native",side_effect=self._fake_native) as native, \
             patch.object(cap,"scan") as scan:
            with self.assertRaisesRegex(ValueError,"changed-process-before-scan"):
                cap.collect(PID,Path(tmp)/"test",scan_bytes=cap.CHUNK,gap_ms=0)
            native.assert_called_once()
            scan.assert_not_called()

    def test_missing_frames_never_call_replay_or_claim_success(self):
        with TemporaryDirectory() as tmp, \
             patch.object(cap.socket,"gethostname",return_value=HOST), \
             patch.object(cap.physical_rift,"select_physical",return_value=self.selection), \
             patch.object(cap.physical_rift,"read_native",side_effect=self._fake_native), \
             patch.object(cap.verify,"replay") as verify_call:
            path,report=cap.collect(PID,Path(tmp)/"out",scan_bytes=cap.CHUNK,gap_ms=0,
                                    reader_factory=FakeProcess)
            self.assertEqual(report["status"],"unqualified")
            verify_call.assert_not_called()
            self.assertTrue(path.is_file())


if __name__=="__main__":
    unittest.main()
