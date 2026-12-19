"""Synthetic Win32 calls only. Never open a process, file or desktop."""
import ctypes as C
import hashlib
import io
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, call, patch

from scripts import physical_identity_1182 as probe


PID = 42
HWND = 0x123456789
PATH = r"C:\Games\RIFT\rift_x64.exe"
CREATED = 134000000000000123
HOST = "SYNTHETIC"


class Identity1182Tests(unittest.TestCase):
    def setUp(self):
        self.k, self.u = Mock(), Mock()
        self.enterContext(patch.object(probe.socket, "gethostname", return_value=HOST))
        self.enterContext(patch.object(probe, "os", SimpleNamespace(name="nt")))
        # Inject both DLLs before creating the real bindings, even on Windows.
        self.dll = self.enterContext(patch.object(C, "WinDLL", create=True,
                                                 side_effect=lambda name, **kw:
                                                 {"kernel32": self.k, "user32": self.u}[name]))
        self.enterContext(patch.object(C, "WINFUNCTYPE", create=True, new=C.CFUNCTYPE))
        self.enterContext(patch.object(C, "set_last_error", create=True))
        self.error = self.enterContext(patch.object(C, "get_last_error", create=True, return_value=0))
        self.digest = self.enterContext(patch.object(probe, "_digest", return_value=probe.BUILD_1182.lower()))

        self.k.GetComputerNameW.side_effect = lambda dest, size: self.fill(dest, size, HOST)
        self.k.GetDriveTypeW.return_value = 3
        self.k.OpenProcess.side_effect = [81, 82]
        self.k.GetProcessId.return_value = PID
        self.k.WaitForSingleObject.return_value = 258
        self.k.CloseHandle.return_value = 1
        self.k.GetProcessTimes.side_effect = self.times
        self.k.QueryFullProcessImageNameW.side_effect = lambda h, f, dest, size: self.fill(dest, size, PATH)

        # Unrelated, invisible, owned popup, then the unique eligible window.
        self.windows = [1, 2, 3, HWND]
        self.u.EnumWindows.side_effect = lambda visit, ctx: all(visit(w, ctx) for w in self.windows)
        self.u.GetWindowThreadProcessId.side_effect = self.owner
        self.u.IsWindowVisible.side_effect = lambda w: w != 2
        self.u.GetWindow.side_effect = lambda w, kind: HWND if w == 3 else 0

    @staticmethod
    def fill(dest, size, text):
        dest.value = text
        size._obj.value = len(text)
        return 1

    @staticmethod
    def owner(hwnd, ptr):
        ptr._obj.value = PID if hwnd != 1 else PID + 1
        return 77

    @staticmethod
    def times(handle, created, *unused, ticks=CREATED):
        created._obj.dwLowDateTime = ticks & 0xffffffff
        created._obj.dwHighDateTime = ticks >> 32
        return 1

    def blocked(self, reason, host=HOST, pid=PID):
        result = probe.select_physical(host, pid)
        self.assertEqual(result["status"], "blocked")
        self.assertNotIn("target", result)
        self.assertEqual(result["reason"], reason)

    def test_contract_two_fresh_handles_digests_and_window_brackets(self):
        selected = probe.select_physical(HOST.lower(), PID)
        self.assertEqual(selected, dict(status="ready", workflow="physical", targetId="physical-synthetic",
            ownerHost=HOST, target=dict(hostName=HOST, processId=PID, processStartUtcTicks="638911232000000123",
                                       executablePath=PATH, executableSha256=probe.BUILD_1182.lower(), hwnd=HWND)))
        self.assertEqual(self.k.OpenProcess.call_args_list, [call(0x101000, False, PID)] * 2)
        self.assertEqual(self.k.CloseHandle.call_args_list, [call(82), call(81)])
        self.assertEqual(self.k.WaitForSingleObject.call_args_list,
                         [call(h, 0) for h in (81, 82, 82, 81)])
        self.assertEqual(self.digest.call_args_list, [call(PATH), call(PATH)])
        self.assertEqual(self.u.EnumWindows.call_count, 4)
        self.k.OpenProcess.side_effect = [0]
        self.blocked("physical-pid-unavailable")

    def test_explicit_local_arguments_required(self):
        for pid in [None, -1, 0, 2**32, True, 1., "42"]:
            self.blocked("invalid-physical-pid", pid=pid)
        for name in (None, "", "name.invalid"):
            self.blocked("invalid-expected-host", host=name)
        self.blocked("host-mismatch", host="OTHER")
        with patch.object(probe.socket, "gethostname", return_value=None):
            self.blocked("invalid-local-host")
        self.dll.assert_not_called()

    def test_machine_name_is_independent_and_checked_before_open(self):
        self.k.GetComputerNameW.side_effect = lambda d, s: self.fill(d, s, "OTHER")
        self.blocked("identity-host-mismatch")
        self.k.OpenProcess.assert_not_called()

    def test_no_implicit_pid_fallback(self):
        self.k.GetProcessId.return_value = PID + 1
        self.blocked("physical-pid-mismatch")
        self.k.CloseHandle.assert_called_once_with(81)

    def test_bad_executable_paths_never_hashed(self):
        for path in ("Rift_x64.exe", r"\\host\share\rift_x64.exe", r"C:\Games\..\rift_x64.exe",
                     r"C:\Games\other.exe", r"C:\Games\rift_x64.exe:stream"):
            self.k.OpenProcess.side_effect = [81]
            self.k.QueryFullProcessImageNameW.side_effect = lambda h, f, dest, size: self.fill(dest, size, path)
            self.blocked("invalid-executable-path")
        self.digest.assert_not_called()

    def test_network_drive_or_unknown_root_never_hashed(self):
        for kind in (4, 1, 0):
            self.k.GetDriveTypeW.return_value = kind
            self.k.OpenProcess.side_effect = [81]
            self.blocked("nonlocal-executable-drive")
        self.digest.assert_not_called()

    def test_epoch_change_and_null_timestamp(self):
        self.k.GetProcessTimes.side_effect = lambda h, *args: self.times(h, *args, ticks=CREATED + h)
        self.blocked("changed-target")
        self.k.OpenProcess.side_effect = [81]
        self.k.GetProcessTimes.side_effect = lambda *args: self.times(*args, ticks=0)
        self.blocked("invalid-start-time")

    def test_path_change_on_second_open_even_if_hash_equal(self):
        self.k.QueryFullProcessImageNameW.side_effect = lambda h, f, d, s: self.fill(
            d, s, PATH if h == 81 else PATH.replace("Games", "Games2"))
        self.blocked("changed-target")

    def test_build_mismatch_or_file_unavailable(self):
        for digests in (["f"*64], [probe.BUILD_1182.lower(), "f"*64]):
            self.k.OpenProcess.side_effect = [81, 82]
            self.digest.side_effect = digests
            self.blocked("unsupported-game-build")
        self.k.OpenProcess.side_effect = [81]
        self.digest.side_effect = PermissionError("do not include paths")
        self.blocked("game-identity-unavailable")

    def test_window_missing_ambiguous_or_owner_lost(self):
        for windows in ([1, 2, 3], [HWND, HWND + 1]):
            self.k.OpenProcess.side_effect = [81]
            self.windows = windows
            self.blocked("missing-or-ambiguous-window")
        self.k.OpenProcess.side_effect = [81]
        self.u.GetWindowThreadProcessId.side_effect = None
        self.u.GetWindowThreadProcessId.return_value = 0
        self.blocked("window-enumeration-failed")
        self.digest.assert_not_called()

    def test_failed_ownership_query_is_not_evidence_of_unowned_window(self):
        self.error.return_value = 1400
        self.blocked("window-enumeration-failed")

    def test_changed_window_during_digest_and_between_opens(self):
        for handles, reason in [([8, 9], "changed-window"), ([8, 8, 9, 9], "changed-target")]:
            self.k.OpenProcess.side_effect = [81, 82]
            seq = iter(handles)
            self.u.EnumWindows.side_effect = lambda visit, ctx: visit(next(seq), ctx)
            self.blocked(reason)

    def test_process_exit_during_second_check_and_cleanup_failure(self):
        self.k.WaitForSingleObject.side_effect = [258, 258, 258, 0]
        self.blocked("physical-process-exited")
        self.assertEqual(self.k.CloseHandle.call_args_list, [call(82), call(81)])
        self.k.OpenProcess.side_effect = [81, 82]
        self.k.WaitForSingleObject.side_effect = None
        self.k.CloseHandle.side_effect = [0, 1]
        self.blocked("process-handle-close-failed")


class FileDigestTests(unittest.TestCase):
    def test_full_digest_and_change_during_read(self):
        data = b"x" * (2**20 + 123)
        image = Mock()
        original = SimpleNamespace(st_size=len(data), st_mtime_ns=100)
        image.stat.return_value = original
        image.open.side_effect = lambda mode: _Bytes(data)
        fake_os = SimpleNamespace(path=Mock(), fstat=Mock(return_value=original))
        fake_os.path.samestat.return_value = True
        with patch.object(probe, "_local_absolute_path", return_value=image), patch.object(
                probe, "os", fake_os):
            self.assertEqual(probe._digest(PATH), hashlib.sha256(data).hexdigest())
            fake_os.path.samestat.return_value = False
            with self.assertRaisesRegex(ValueError, "changed-executable"):
                probe._digest(PATH)
            fake_os.path.samestat.return_value = True
            image.stat.return_value = SimpleNamespace(st_size=len(data), st_mtime_ns=101)
            with self.assertRaisesRegex(ValueError, "changed-executable"):
                probe._digest(PATH)


class _Bytes(io.BytesIO):
    def fileno(self):
        return 123


if __name__ == "__main__":
    unittest.main()
