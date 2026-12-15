"""Local, file-backed request transport for an already running waypoint helper."""
from __future__ import annotations

import ctypes
import datetime as dt
import json
import math
import os
from pathlib import Path
import re
import socket
import time
import uuid

VERSION = 1
# A 500-point measured route can legitimately exceed the former 256 KiB cap
# when route list/edit responses include point provenance. Keep transport bounded
# while leaving room for the largest admitted route and its response envelope.
MAX_BYTES = 2 * 1024 * 1024
MAX_PER_POLL = 16
_ID = re.compile(r'^[A-Za-z0-9_-]{1,80}$')


class CliError(Exception):
    def __init__(self, code, message, hint=None, exit_code=1):
        super().__init__(message)
        self.code, self.message, self.hint, self.exit_code = code, message, hint, exit_code


class Deferred:
    """Dispatcher will call complete after an asynchronous operation finishes."""


def _host():
    return socket.gethostname().upper()


def _process_start(pid):
    """Return a stable process-creation token, or None when it cannot be checked."""
    try:
        if os.name == 'nt':
            from ctypes import wintypes
            kernel = ctypes.WinDLL('kernel32', use_last_error=True)
            kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
            kernel.OpenProcess.restype = wintypes.HANDLE
            kernel.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(wintypes.FILETIME)] * 4
            kernel.CloseHandle.argtypes = [wintypes.HANDLE]
            handle = kernel.OpenProcess(0x1000, False, pid)
            if not handle:
                return None
            try:
                creation, exit_time, kernel_time, user_time = (wintypes.FILETIME() for _ in range(4))
                if not kernel.GetProcessTimes(handle, ctypes.byref(creation), ctypes.byref(exit_time), ctypes.byref(kernel_time), ctypes.byref(user_time)):
                    return None
                return str((creation.dwHighDateTime << 32) | creation.dwLowDateTime)
            finally:
                kernel.CloseHandle(handle)
        return Path(f'/proc/{pid}/stat').read_text().rsplit(')', 1)[1].split()[19]
    except (OSError, ValueError, IndexError):
        return None


def _windows_local_drive(folder):
    if not re.fullmatch(r'[A-Za-z]:\\', folder.anchor):
        return False
    try:
        get_drive_type = ctypes.WinDLL('kernel32').GetDriveTypeW
        get_drive_type.argtypes = (ctypes.c_wchar_p,)
        get_drive_type.restype = ctypes.c_uint
        return get_drive_type(folder.anchor) in (2, 3, 6)
    except (AttributeError, OSError):
        return False


def _windows_local_app_data():
    from ctypes import wintypes

    try:
        get_folder = ctypes.WinDLL('shell32').SHGetKnownFolderPath
        get_folder.argtypes = (ctypes.c_void_p, wintypes.DWORD, wintypes.HANDLE,
                               ctypes.POINTER(ctypes.c_void_p))
        get_folder.restype = ctypes.c_long
        free = ctypes.WinDLL('ole32').CoTaskMemFree
        free.argtypes = (ctypes.c_void_p,)
        free.restype = None
    except (AttributeError, OSError):
        return None

    folder_id = (ctypes.c_uint32 * 4).from_buffer_copy(
        uuid.UUID('F1B32785-6FBA-4FCF-9D55-7B8E7F157091').bytes_le)
    location = ctypes.c_void_p()
    # KF_FLAG_NO_PACKAGE_REDIRECTION | KF_FLAG_DONT_VERIFY keeps packaged
    # launchers on the shared profile path and avoids touching the folder.
    try:
        if get_folder(ctypes.byref(folder_id), 0x14000, None, ctypes.byref(location)) != 0 or not location:
            return None
        folder = Path(ctypes.wstring_at(location))
        return folder if _windows_local_drive(folder) else None
    finally:
        if location:
            free(location)


def _legacy_user_data():
    return Path.home() / ('AppData/Local' if os.name == 'nt' else '.local/share')


def _root(helper, root):
    if not _ID.fullmatch(helper):
        raise CliError('invalid-helper', 'Invalid helper name')
    if root is not None:
        return (Path(root) / helper).resolve()
    user_data = _windows_local_app_data() if os.name == 'nt' else None
    if user_data is None:
        user_data = _legacy_user_data()
        if os.name == 'nt' and not _windows_local_drive(user_data):
            raise CliError('session-profile-not-local', 'The Windows profile has no local session directory')
    return (user_data / 'RiftReader2' / 'helpers' / helper).resolve()


def _valid_id(value):
    return isinstance(value, str) and _ID.fullmatch(value) is not None


def _finite_number(token):
    value = float(token)
    if not math.isfinite(value):
        raise ValueError('nonfinite number')
    return value


def _unique_object(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError('duplicate JSON key')
    return obj


def _read(path):
    size = path.stat().st_size
    if size > MAX_BYTES:
        raise ValueError('message too large')
    with path.open('rb') as stream:
        raw = stream.read(size + 1)
    if len(raw) != size:
        raise ValueError('message size changed')
    try:
        return json.loads(raw, parse_constant=_finite_number, parse_float=_finite_number,
                          object_pairs_hook=_unique_object)
    except RecursionError as exc:
        raise ValueError('message too deeply nested') from exc


def _write_once(path, value):
    raw = json.dumps(value, allow_nan=False, separators=(',', ':'), ensure_ascii=False).encode('utf-8')
    if len(raw) > MAX_BYTES:
        raise ValueError('message too large')
    temp = path.with_name('.' + uuid.uuid4().hex + '.tmp')
    try:
        with temp.open('xb') as stream:
            stream.write(raw)
        os.link(temp, path)  # atomic publication, never replace an existing message
    finally:
        temp.unlink(missing_ok=True)


def _now():
    return dt.datetime.now(dt.timezone.utc)


def _valid_descriptor(d, base):
    try:
        sid = d['sessionId']
        path = Path(d['path'])
        return (type(d['version']) is int and d['version'] == VERSION and _valid_id(sid) and d['host'] == _host()
                and path.resolve() == (base / sid).resolve() and path.parent.resolve() == base
                and type(d['pid']) is int and d['pid'] > 0
                and d['processStart'] is not None and _process_start(d['pid']) == d['processStart'])
    except (KeyError, TypeError, ValueError, OSError):
        return False


def discover_sessions(helper='waypoints', root=None):
    base = _root(helper, root)
    bases = [base]
    if root is None and os.name == 'nt':
        registered_data = _windows_local_app_data()
        try:
            legacy_data = _legacy_user_data()
        except RuntimeError:
            legacy_data = None
        if (registered_data is not None and legacy_data is not None
                and registered_data != legacy_data and _windows_local_drive(legacy_data)):
            # An older helper may still be running under the profile default.
            legacy_base = (legacy_data / 'RiftReader2' / 'helpers' / helper).resolve()
            if legacy_base != base:
                bases.append(legacy_base)
    found = []
    for base in bases:
        try:
            for child in base.iterdir():
                try:
                    if not child.is_dir() or child.is_symlink():
                        continue
                    descriptor = _read(child / 'session.json')
                    if _valid_descriptor(descriptor, base):
                        found.append(descriptor)
                except (OSError, ValueError, TypeError):
                    continue
        except OSError:
            continue
    return sorted(found, key=lambda item: item['sessionId'])


def resolve_session(session_id=None, helper='waypoints', root=None):
    sessions = discover_sessions(helper, root)
    if session_id is not None:
        sessions = [item for item in sessions if item['sessionId'] == session_id]
    if not sessions:
        raise CliError('session-not-found', 'No live waypoint helper session found', exit_code=3)
    if len(sessions) != 1:
        raise CliError('ambiguous-session', 'Multiple waypoint helper sessions are running', 'Specify a session ID', exit_code=3)
    return sessions[0]


def _matches_request_identity(msg, session, rid):
    return (isinstance(msg, dict) and type(msg.get('version')) is int and msg['version'] == VERSION
            and type(msg.get('pid')) is int and msg.get('requestId') == rid
            and all(msg.get(key) == session[key] for key in ('sessionId', 'host', 'pid', 'processStart')))


def request(session, operation, args, timeout=10, request_id=None):
    rid = request_id or uuid.uuid4().hex
    if not _valid_id(rid) or not isinstance(operation, str) or not operation or not isinstance(args, dict):
        raise CliError('invalid-request', 'Invalid request ID, operation, or arguments')
    try:
        path = Path(session['path'])
        if not _valid_descriptor(session, path.parent.resolve()):
            raise CliError('stale-session', 'Helper session identity is no longer valid', exit_code=3)
        deadline = _now() + dt.timedelta(seconds=timeout)
        message = {'version': VERSION, 'sessionId': session['sessionId'], 'host': session['host'],
                   'pid': session['pid'], 'processStart': session['processStart'], 'requestId': rid,
                   'command': operation, 'arguments': args, 'deadlineUtc': deadline.isoformat()}
        request_path = path / 'requests' / (rid + '.json')
        response = path / 'responses' / (rid + '.json')
        acceptance = path / 'accepted' / (rid + '.json')
        existing = request_path.exists()
        if not existing:
            if response.exists():
                raise CliError('invalid-response', 'Response has no matching original request')
            # A deferred operation can still complete. Recreating its lost
            # request would bind that result to potentially different arguments.
            if acceptance.exists():
                raise CliError('outcome-unknown', f'Request {rid} was accepted but the original request is missing',
                               'Use the request ID to inspect status', exit_code=5)
            try:
                _write_once(request_path, message)
            except FileExistsError:
                existing = True  # Another client published first.
        if existing:
            # A retry stays read-only even if the file disappears after lookup.
            old = _read(request_path)
            # Only recover a prior result for identical work. JSON comparison
            # distinguishes boolean flags from 1 and 0 while ignoring key order.
            if (not _matches_request_identity(old, session, rid) or old.get('command') != operation
                    or json.dumps(old.get('arguments'), sort_keys=True) != json.dumps(args, sort_keys=True)):
                raise CliError('duplicate-request-id', 'Request ID already belongs to a different request')
        until = time.monotonic() + timeout
        while True:
            if response.exists():
                result = _read(response)
                if (not isinstance(result, dict) or type(result.get('version')) is not int
                        or result['version'] != VERSION or result.get('command') != operation
                        or result.get('requestId') != rid or result.get('sessionId') != session['sessionId']
                        or type(result.get('ok')) is not bool or not isinstance(result.get('status'), str)
                        or not result['status']):
                    raise CliError('invalid-response', 'Malformed response or request identity mismatch')
                return result
            if time.monotonic() >= until:
                accepted = acceptance.exists()
                raise CliError('outcome-unknown', f'Request {rid} timed out; outcome is unknown' + (' after acceptance' if accepted else ''), 'Use the request ID to inspect status', exit_code=5)
            time.sleep(min(0.05, max(0, until - time.monotonic())))
    except CliError:
        raise
    except (OSError, ValueError, TypeError, OverflowError, RecursionError) as exc:
        raise CliError('transport-error', f'Local transport failed: {exc}') from exc


class LocalSessionServer:
    def __init__(self, helper='waypoints', root=None, launch_token=None):
        self.base = _root(helper, root)
        self.base.mkdir(parents=True, exist_ok=True)
        self.session_id = uuid.uuid4().hex
        self.path = self.base / self.session_id
        self.path.mkdir()
        for name in ('requests', 'accepted', 'responses'):
            (self.path / name).mkdir()
        start = _process_start(os.getpid())
        if start is None:
            raise CliError('process-identity-unavailable', 'Cannot establish helper process identity')
        self.descriptor = {'version': VERSION, 'sessionId': self.session_id, 'host': _host(),
                           'pid': os.getpid(), 'processStart': start, 'path': str(self.path)}
        if launch_token is not None:
            if not _valid_id(launch_token):
                raise CliError('invalid-launch-token', 'Invalid launch token')
            self.descriptor['launchToken'] = launch_token
        _write_once(self.path / 'session.json', self.descriptor)
        self.pending = {}
        self.seen = set()
        self.closed = False

    def _envelope(self, rid, command, result):
        if (not isinstance(result, dict) or type(result.get('ok')) is not bool
                or ('status' in result and (not isinstance(result['status'], str) or not result['status']))):
            result = {'ok': False, 'status': 'error', 'error': {'code': 'invalid-dispatch-result', 'message': 'Dispatcher returned an invalid result'}}
        return {'version': VERSION, 'ok': result['ok'], 'status': result.get('status', 'completed' if result['ok'] else 'error'),
                'sessionId': self.session_id, 'requestId': rid, 'command': command,
                'target': result.get('target'),
                'data': result.get('data'), 'error': result.get('error')}

    def complete(self, request_id, result):
        if request_id not in self.pending:
            return False
        command = self.pending[request_id]
        try:
            _write_once(self.path / 'responses' / (request_id + '.json'), self._envelope(request_id, command, result))
        except (TypeError, ValueError, RecursionError):
            _write_once(self.path / 'responses' / (request_id + '.json'), self._envelope(request_id, command, {'ok': False, 'status': 'error', 'error': {'code': 'invalid-dispatch-result', 'message': 'Dispatcher result is not valid bounded JSON'}}))
        del self.pending[request_id]
        return True

    def poll(self, dispatch):
        if self.closed:
            return
        candidates = []
        for path in (self.path / 'requests').glob('*.json'):
            rid = path.stem
            if (not _valid_id(rid) or rid in self.seen or (self.path / 'responses' / path.name).exists()
                    or (self.path / 'accepted' / path.name).exists()):
                continue
            try:
                msg = _read(path)
                if not isinstance(msg, dict):
                    raise ValueError('request must be an object')
            except (OSError, ValueError, TypeError):
                msg = {}
            candidates.append((0 if str(msg.get('command', '')).lower() == 'stop' else 1, path.name, rid, msg))
        for _, _, rid, msg in sorted(candidates)[:MAX_PER_POLL]:
            self.seen.add(rid)
            cmd = msg.get('command')
            # JSON accepts lone surrogate escapes. Never dispatch or echo them,
            # since even the error response must be encodable as UTF-8.
            if not isinstance(cmd, str) or re.search(r'[\ud800-\udfff]', cmd):
                cmd = None
            error = None
            try:
                if (not _matches_request_identity(msg, self.descriptor, rid) or
                    not cmd or not isinstance(msg.get('arguments'), dict)):
                    raise ValueError('Malformed request or session identity mismatch')
                deadline = dt.datetime.fromisoformat(msg['deadlineUtc'])
                if deadline.tzinfo is None or deadline <= _now():
                    error = ('expired', 'Request deadline has expired')
            except (KeyError, TypeError, ValueError):
                error = ('invalid-request', 'Malformed request or session identity mismatch')
            self.pending[rid] = cmd
            if error:
                self.complete(rid, {'ok': False, 'status': 'error', 'error': {'code': error[0], 'message': error[1]}})
                continue
            try:
                _write_once(self.path / 'accepted' / (rid + '.json'),
                            {'version': VERSION, 'sessionId': self.session_id, 'requestId': rid, 'status': 'accepted'})
            except FileExistsError:
                # Acceptance raced the scan. Leave the original owner to reply.
                del self.pending[rid]
                continue
            try:
                result = dispatch(cmd, msg['arguments'], rid)
                if not isinstance(result, Deferred):
                    self.complete(rid, result)
            except Exception as exc:
                self.complete(rid, {'ok': False, 'status': 'error', 'error': {'code': 'dispatch-error', 'message': str(exc)}})

    def close(self):
        self.closed = True
        (self.path / 'session.json').unlink(missing_ok=True)
