"""Opt-in, local build 1182 identity selection for an explicit physical PID.

Two independent observations must agree, including fresh executable hashes.
The caller still compares the complete target to its reviewed epoch. This
selection provides no foreground, player, control or movement authority.
"""
from contextlib import contextmanager
import ctypes as C
from ctypes import wintypes as W
import hashlib
import os
from pathlib import PureWindowsPath
import socket

from scripts.observe_physical import _local_absolute_path, valid_host_name
from scripts.summarize_native_vitals_burst import BUILD_1182


def _require(condition, reason):
    if not condition:
        raise ValueError(reason)


class _Windows:
    """Query-only Win32 bindings. No handles or identities survive selection."""

    def __init__(self):
        _require(os.name == "nt", "windows-required")
        k = self.k = C.WinDLL("kernel32", use_last_error=True)
        u = self.u = C.WinDLL("user32", use_last_error=True)
        self.callback = C.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)
        for fn, args, result in (
                (k.GetComputerNameW, [W.LPWSTR, C.POINTER(W.DWORD)], W.BOOL),
                (k.GetDriveTypeW, [W.LPCWSTR], W.UINT),
                (k.OpenProcess, [W.DWORD, W.BOOL, W.DWORD], W.HANDLE),
                (k.CloseHandle, [W.HANDLE], W.BOOL),
                (k.GetProcessId, [W.HANDLE], W.DWORD),
                (k.GetProcessTimes, [W.HANDLE] + [C.POINTER(W.FILETIME)] * 4, W.BOOL),
                (k.QueryFullProcessImageNameW, [W.HANDLE, W.DWORD, W.LPWSTR, C.POINTER(W.DWORD)], W.BOOL),
                (k.WaitForSingleObject, [W.HANDLE, W.DWORD], W.DWORD),
                (u.EnumWindows, [self.callback, W.LPARAM], W.BOOL),
                (u.GetWindowThreadProcessId, [W.HWND, C.POINTER(W.DWORD)], W.DWORD),
                (u.GetWindow, [W.HWND, W.UINT], W.HWND),
                (u.IsWindowVisible, [W.HWND], W.BOOL)):
            fn.argtypes, fn.restype = args, result

    def machine(self):
        name = C.create_unicode_buffer(64)
        size = W.DWORD(len(name))
        _require(self.k.GetComputerNameW(name, C.byref(size)) and size.value == len(name.value)
                 and valid_host_name(name.value), "invalid-machine-name")
        return name.value

    @contextmanager
    def process(self, pid):
        # PROCESS_QUERY_LIMITED_INFORMATION | SYNCHRONIZE
        handle = self.k.OpenProcess(0x1000 | 0x100000, False, pid)
        _require(handle, "physical-pid-unavailable")
        try:
            _require(self.k.GetProcessId(handle) == pid, "physical-pid-mismatch")
            self.alive(handle)
            yield handle
            self.alive(handle)
        finally:
            _require(self.k.CloseHandle(handle), "process-handle-close-failed")

    def alive(self, handle):
        _require(self.k.WaitForSingleObject(handle, 0) == 258, "physical-process-exited")

    def epoch(self, handle):
        times = [W.FILETIME() for _ in range(4)]
        _require(self.k.GetProcessTimes(handle, *(C.byref(t) for t in times)), "start-time-unavailable")
        created = (times[0].dwHighDateTime << 32) | times[0].dwLowDateTime
        ticks = created + 504911232000000000  # FILETIME (1601) to .NET ticks (0001).
        _require(created and ticks <= 3155378975999999999, "invalid-start-time")
        return str(ticks)

    def image(self, handle):
        path = C.create_unicode_buffer(32768)
        size = W.DWORD(len(path))
        _require(self.k.QueryFullProcessImageNameW(handle, 0, path, C.byref(size))
                 and size.value == len(path.value), "image-path-unavailable")
        return path.value

    def window(self, pid):
        # MainWindowHandle uses visible, unowned top-level windows. Refuse
        # multiple eligible windows instead of picking the first one.
        found = []
        failed = False

        @self.callback
        def visit(hwnd, _):
            nonlocal failed
            try:
                owner = W.DWORD()
                _require(self.u.GetWindowThreadProcessId(hwnd, C.byref(owner)), "window-owner-unavailable")
                if owner.value == pid and self.u.IsWindowVisible(hwnd):
                    C.set_last_error(0)
                    parent = self.u.GetWindow(hwnd, 4)  # GW_OWNER
                    if not parent:
                        _require(not C.get_last_error(), "window-ownership-unavailable")
                        found.append(hwnd)
                return True
            except Exception:
                # ctypes cannot propagate callback errors to EnumWindows.
                failed = True
                return False

        _require(self.u.EnumWindows(visit, 0) and not failed, "window-enumeration-failed")
        _require(len(found) == 1 and found[0] > 0, "missing-or-ambiguous-window")
        return found[0]


def _digest(path):
    # Refuse UNC, traversal and reparse points, including ancestor directories.
    image = _local_absolute_path(path, "invalid-executable-path")
    digest = hashlib.sha256()
    with image.open("rb") as stream:
        before = os.fstat(stream.fileno())
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
        after = image.stat()
        _require(os.path.samestat(before, after) and before.st_size == after.st_size
                 and before.st_mtime_ns == after.st_mtime_ns, "changed-executable")
    return digest.hexdigest()


def _observe(api, handle, host, pid):
    machine = api.machine()
    _require(machine.casefold() == host.casefold(), "identity-host-mismatch")
    epoch = api.epoch(handle)
    path = api.image(handle)
    image = PureWindowsPath(path)
    _require(image.is_absolute() and len(image.drive) == 2 and image.name.casefold() == "rift_x64.exe"
             and ".." not in image.parts, "invalid-executable-path")
    # An absolute drive letter may still resolve to a mapped network share.
    _require(api.k.GetDriveTypeW(image.anchor) in (2, 3, 6), "nonlocal-executable-drive")
    hwnd = api.window(pid)
    digest = _digest(path)
    _require(digest == BUILD_1182.lower(), "unsupported-game-build")
    _require(api.window(pid) == hwnd, "changed-window")
    return dict(hostName=machine, processId=pid, processStartUtcTicks=epoch,
                executablePath=path, executableSha256=digest, hwnd=hwnd)


def select_physical(expected_host, physical_pid):
    """Return the physical_rift.select_physical shape, with no PID discovery or fallback."""
    actual = ""
    try:
        local = socket.gethostname()
        _require(valid_host_name(local), "invalid-local-host")
        actual = local
        _require(valid_host_name(expected_host), "invalid-expected-host")
        _require(expected_host.casefold() == actual.casefold(), "host-mismatch")
        _require(type(physical_pid) is int and 0 < physical_pid <= 0xffffffff, "invalid-physical-pid")
        api = _Windows()
        _require(api.machine().casefold() == actual.casefold(), "identity-host-mismatch")
        with api.process(physical_pid) as first:
            target = _observe(api, first, actual, physical_pid)
            # Retain the first handle across a fresh open and independent
            # recheck. Both processes must still be alive on scope exit.
            with api.process(physical_pid) as second:
                repeated = _observe(api, second, actual, physical_pid)
                _require(repeated == target, "changed-target")
        return dict(status="ready", workflow="physical", targetId="physical-" + actual.lower(),
                    ownerHost=actual, target=target)
    except (OSError, ValueError, C.ArgumentError) as exc:
        reason = str(exc) if isinstance(exc, ValueError) else "game-identity-unavailable"
        return dict(status="blocked", workflow="physical", targetId="physical-" + actual.lower(),
                    ownerHost=actual, reason=reason)
