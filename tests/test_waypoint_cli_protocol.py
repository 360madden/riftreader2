from pathlib import Path
import datetime as dt
import json
import os
import threading
import time

import pytest
from scripts import waypoint_cli_protocol as p


def message(server, rid, command='status', deadline=None):
    return dict(version=1, sessionId=server.session_id, host=server.descriptor['host'],
                pid=server.descriptor['pid'], processStart=server.descriptor['processStart'],
                requestId=rid, command=command, arguments={},
                deadlineUtc=(deadline or (p._now() + dt.timedelta(seconds=10))).isoformat())


def submit(server, rid, **kwargs):
    p._write_once(server.path / 'requests' / (rid + '.json'), message(server, rid, **kwargs))


def response(server, rid):
    return p._read(server.path / 'responses' / (rid + '.json'))


def test_discovery_rejects_stale_epoch_and_ambiguous(tmp_path, monkeypatch):
    first = p.LocalSessionServer(root=tmp_path)
    second = p.LocalSessionServer(root=tmp_path)
    with pytest.raises(p.CliError, match='Multiple'):
        p.resolve_session(root=tmp_path)
    monkeypatch.setattr(p, '_process_start', lambda pid: 'different')
    assert p.discover_sessions(root=tmp_path) == []
    first.close()
    second.close()


@pytest.mark.skipif(os.name != 'nt', reason='Windows known folder')
def test_relocated_windows_profile_discovers_new_and_already_running_sessions(tmp_path, monkeypatch):
    known = tmp_path / 'Registered Local Data'
    legacy = tmp_path / 'Old profile data'
    monkeypatch.setattr(p, '_windows_local_app_data', lambda: known)
    monkeypatch.setattr(p, '_legacy_user_data', lambda: legacy)
    monkeypatch.setenv('LOCALAPPDATA', str(tmp_path / 'Packaged app data'))

    modern = p.LocalSessionServer()
    old = p.LocalSessionServer(root=legacy / 'RiftReader2' / 'helpers')
    try:
        assert modern.path.parent == known.resolve() / 'RiftReader2' / 'helpers' / 'waypoints'
        assert p.resolve_session(modern.session_id)['path'] == str(modern.path)
        assert p.resolve_session(old.session_id)['path'] == str(old.path)
        with pytest.raises(p.CliError, match='Multiple'):
            p.resolve_session()
        # An explicit transport root stays isolated from default discovery.
        assert p.discover_sessions(root=legacy / 'RiftReader2' / 'helpers') == [old.descriptor]
        old.close()
        assert p.resolve_session() == modern.descriptor

        def unavailable_profile():
            raise RuntimeError('The launcher did not provide a home directory')

        monkeypatch.setattr(p, '_legacy_user_data', unavailable_profile)
        assert p.resolve_session() == modern.descriptor
    finally:
        modern.close()
        old.close()


@pytest.mark.skipif(os.name != 'nt', reason='Windows known folder')
def test_unavailable_registered_folder_keeps_profile_default(tmp_path, monkeypatch):
    monkeypatch.setattr(p, '_windows_local_app_data', lambda: None)
    monkeypatch.setattr(p, '_legacy_user_data', lambda: tmp_path)
    assert p._root('waypoints', None) == tmp_path.resolve() / 'RiftReader2' / 'helpers' / 'waypoints'


def test_deferred_duplicate_and_completion(tmp_path):
    server = p.LocalSessionServer(root=tmp_path)
    submit(server, 'one')
    calls = []
    def dispatch(op, args, rid):
        calls.append(rid)
        return p.Deferred()
    server.poll(dispatch)
    server.poll(dispatch)
    assert calls == ['one']
    assert (server.path / 'accepted' / 'one.json').exists()
    assert not (server.path / 'responses' / 'one.json').exists()
    assert server.complete('one', {'ok': True, 'data': {'done': True}})
    assert not server.complete('one', {'ok': True})
    assert response(server, 'one')['data'] == {'done': True}


def test_priority_expiry_malformed_and_dispatch_error(tmp_path):
    server = p.LocalSessionServer(root=tmp_path)
    submit(server, 'a')
    submit(server, 'z', command='stop')
    submit(server, 'expired', deadline=p._now() - dt.timedelta(seconds=1))
    p._write_once(server.path / 'requests' / 'bad.json', {'version': 1})
    calls = []
    def dispatch(op, args, rid):
        calls.append(rid)
        if rid == 'a':
            raise RuntimeError('busy')
        return {'ok': True}
    server.poll(dispatch)
    assert calls == ['z', 'a']
    assert response(server, 'expired')['error']['code'] == 'expired'
    assert response(server, 'bad')['error']['code'] == 'invalid-request'
    assert response(server, 'a')['error']['code'] == 'dispatch-error'


def test_client_timeout_after_acceptance_and_no_redispatch(tmp_path):
    server = p.LocalSessionServer(root=tmp_path)
    errors = []
    def client():
        try:
            p.request(server.descriptor, 'move', {}, timeout=.15, request_id='same')
        except p.CliError as exc:
            errors.append(exc.code)
    thread = threading.Thread(target=client)
    thread.start()
    for _ in range(100):
        if (server.path / 'requests' / 'same.json').exists():
            break
        time.sleep(.005)
    server.poll(lambda *args: p.Deferred())
    thread.join()
    assert errors == ['outcome-unknown']
    assert server.complete('same', {'ok': True})
    assert p.request(server.descriptor, 'move', {}, request_id='same')['ok']


@pytest.mark.parametrize('change', [
    None, {'version': True}, {'version': 2}, {'command': 'route.save'},
    {'ok': 'false'}, {'status': []}, {'sessionId': 'other'}, {'requestId': 'other'},
])
def test_client_refuses_malformed_or_mismatched_reply(tmp_path, change):
    server = p.LocalSessionServer(root=tmp_path)
    submit(server, 'one')
    reply = server._envelope('one', 'status', {'ok': True})
    p._write_once(server.path / 'responses' / 'one.json',
                  42 if change is None else {**reply, **change})
    with pytest.raises(p.CliError) as caught:
        p.request(server.descriptor, 'status', {}, request_id='one')
    assert caught.value.code == 'invalid-response'


@pytest.mark.parametrize('change', [
    None, {'host': 'other'}, {'processStart': 'stale'}, {'pid': -1},
    {'requestId': 'other'}, {'version': True}, {'arguments': {'discard': 1}},
])
def test_retry_requires_original_request_and_process_identity(tmp_path, change):
    server = p.LocalSessionServer(root=tmp_path)
    original = message(server, 'one')
    original['arguments'] = {'discard': True}
    p._write_once(server.path / 'requests' / 'one.json',
                  42 if change is None else {**original, **change})
    reply = server._envelope('one', 'status', {'ok': True})
    p._write_once(server.path / 'responses' / 'one.json', reply)
    with pytest.raises(p.CliError) as caught:
        p.request(server.descriptor, 'status', {'discard': True}, request_id='one')
    assert caught.value.code == 'duplicate-request-id'


def test_retry_recovers_original_failure_despite_key_order_and_old_deadline(tmp_path):
    server = p.LocalSessionServer(root=tmp_path)
    old = message(server, 'one', deadline=p._now() - dt.timedelta(seconds=1))
    old['arguments'] = {'item': 1, 'discard': False}
    p._write_once(server.path / 'requests' / 'one.json', old)
    server.poll(lambda *args: pytest.fail('expired request dispatched'))
    reply = p.request(server.descriptor, 'status', {'discard': False, 'item': 1}, request_id='one')
    assert reply['ok'] is False and reply['error']['code'] == 'expired'
    assert p._read(server.path / 'requests' / 'one.json') == old


def test_identity_fields_require_integer_version_and_pid(tmp_path):
    server = p.LocalSessionServer(root=tmp_path)
    for field, invalid in [('version', True), ('pid', float(os.getpid()))]:
        assert not p._valid_descriptor({**server.descriptor, field: invalid}, server.base)
        p._write_once(server.path / 'requests' / (field + '.json'), {**message(server, field), field: invalid})
    server.poll(lambda *args: pytest.fail('invalid request dispatched'))
    for rid in ('version', 'pid'):
        assert response(server, rid)['error']['code'] == 'invalid-request'


def test_orphaned_response_is_not_a_success_or_a_new_request(tmp_path):
    server = p.LocalSessionServer(root=tmp_path)
    reply = server._envelope('one', 'status', {'ok': True})
    p._write_once(server.path / 'responses' / 'one.json', reply)
    with pytest.raises(p.CliError) as caught:
        p.request(server.descriptor, 'status', {}, request_id='one')
    assert caught.value.code == 'invalid-response'
    assert not (server.path / 'requests' / 'one.json').exists()


def test_orphaned_acceptance_cannot_rebind_a_pending_result(tmp_path):
    server = p.LocalSessionServer(root=tmp_path)
    original = message(server, 'one', command='route.save')
    original['arguments'] = {'name': 'first'}
    path = server.path / 'requests' / 'one.json'
    p._write_once(path, original)
    server.poll(lambda *args: p.Deferred())
    path.unlink()  # The original work is still pending, but its arguments are lost.

    with pytest.raises(p.CliError) as caught:
        p.request(server.descriptor, 'route.save', {'name': 'second'}, timeout=0, request_id='one')
    assert (caught.value.code, caught.value.exit_code) == ('outcome-unknown', 5)
    assert not path.exists()
    assert server.complete('one', {'ok': True, 'data': {'saved': 'first'}})
    with pytest.raises(p.CliError) as caught:
        p.request(server.descriptor, 'route.save', {'name': 'second'}, timeout=0, request_id='one')
    assert caught.value.code == 'invalid-response'
    assert response(server, 'one')['data']['saved'] == 'first'


def test_retry_with_existing_request_only_reads_the_result(tmp_path, monkeypatch):
    server = p.LocalSessionServer(root=tmp_path)
    submit(server, 'one')
    server.poll(lambda *args: {'ok': True})

    def reject_publication(*args):
        raise AssertionError('A known request must never be published again')

    monkeypatch.setattr(p, '_write_once', reject_publication)
    assert p.request(server.descriptor, 'status', {}, request_id='one')['ok']


def test_acceptance_collision_skips_dispatch_and_keeps_polling(tmp_path, monkeypatch):
    server = p.LocalSessionServer(root=tmp_path)
    for rid in ('existing', 'racing', 'valid'):
        submit(server, rid)
    submit(server, 'expired', deadline=p._now() - dt.timedelta(seconds=1))
    accepted = server.path / 'accepted'
    for rid in ('existing', 'expired'):
        p._write_once(accepted / (rid + '.json'), {'status': 'accepted'})
    publish = p._write_once

    def race(path, value):
        if path == accepted / 'racing.json':
            publish(path, value)
        publish(path, value)

    monkeypatch.setattr(p, '_write_once', race)
    calls = []
    server.poll(lambda op, args, rid: calls.append(rid) or {'ok': True})
    assert calls == ['valid']
    assert response(server, 'valid')['ok'] is True
    for rid in ('existing', 'expired', 'racing'):
        assert not server.complete(rid, {'ok': True})
        assert not (server.path / 'responses' / (rid + '.json')).exists()


def test_malformed_mail_does_not_block_other_requests_or_report_success(tmp_path):
    server = p.LocalSessionServer(root=tmp_path)
    for rid, raw in [('overflow', '{"x":1e999}'), ('duplicate', '{"x":1,"x":2}')]:
        path = server.path / 'requests' / (rid + '.json')
        data = json.dumps(message(server, rid)).replace('"arguments": {}', '"arguments": ' + raw)
        path.write_text(data, encoding='utf-8')
    submit(server, 'valid')
    calls = []
    def dispatch(op, args, rid):
        calls.append(rid)
        return {'ok': 'false'}
    server.poll(dispatch)
    assert calls == ['valid']
    for rid in ('overflow', 'duplicate'):
        assert response(server, rid)['error']['code'] == 'invalid-request'
    assert response(server, 'valid')['ok'] is False
    assert response(server, 'valid')['error']['code'] == 'invalid-dispatch-result'


def test_mailbox_decoder_recursion_is_a_bad_message(tmp_path, monkeypatch):
    path = tmp_path / 'mail.json'
    path.write_text('{}')
    def exhausted_decoder(*args, **kwargs):
        raise RecursionError
    monkeypatch.setattr(json, 'loads', exhausted_decoder)
    with pytest.raises(ValueError, match='nested'):
        p._read(path)


def test_wrong_identity_and_nonfinite_are_rejected(tmp_path):
    server = p.LocalSessionServer(root=tmp_path)
    bad = message(server, 'wrong')
    bad['processStart'] = 'stale'
    p._write_once(server.path / 'requests' / 'wrong.json', bad)
    (server.path / 'requests' / 'nan.json').write_text('{"arguments":{"x":NaN}}')
    server.poll(lambda *args: pytest.fail('invalid request dispatched'))
    assert response(server, 'wrong')['error']['code'] == 'invalid-request'
    assert response(server, 'nan')['error']['code'] == 'invalid-request'


def test_unpaired_command_surrogates_do_not_interrupt_mailbox_poll(tmp_path):
    server = p.LocalSessionServer(root=tmp_path)
    for rid, command in [('a', '\ud800'), ('b', 'bad\udfff'), ('valid', 'note-\U0001f9ed')]:
        path = server.path / 'requests' / (rid + '.json')
        path.write_text(json.dumps(message(server, rid, command)), encoding='utf-8')
    calls = []
    server.poll(lambda op, args, rid: calls.append(op) or {'ok': True})
    assert calls == ['note-\U0001f9ed']
    for rid in ('a', 'b'):
        assert response(server, rid)['error']['code'] == 'invalid-request'
        assert not (server.path / 'accepted' / (rid + '.json')).exists()
    assert response(server, 'valid')['ok']
    assert not server.pending


def test_busy_result_and_poll_limit(tmp_path):
    server = p.LocalSessionServer(root=tmp_path)
    for i in range(p.MAX_PER_POLL + 1):
        submit(server, f'r{i:02}')
    server.poll(lambda *args: {'ok': False, 'status': 'busy', 'error': {'code': 'busy'}})
    assert len(list((server.path / 'responses').glob('*.json'))) == p.MAX_PER_POLL
    assert response(server, 'r00')['status'] == 'busy'


def test_transport_accepts_maximum_measured_route_response_but_stays_bounded(tmp_path):
    identity = {'runtimeIdentity': {'machine': 'AMD-DESKTOP',
                'gameBuildSha256': 'a' * 64, 'unitKey': '18446744073709551615'}}
    points = [[('Point ' + str(i)).ljust(80, 'x'), float(i), float(i)] for i in range(500)]
    measurements = [
        {'version': 1, 'kind': 'native-loaded-unit-position',
         'position': {'x': point[1], 'y': 800.0, 'z': point[2]},
         'identity': identity, 'source': 'C:/work/riftreader2/artifacts/' + 's' * 220,
         'observedAtUtc': '2026-11-13T23:16:00.123456+00:00',
         'subjectKey': '18446744073709551615', 'entityAddressDecimal': '140737488355320',
         'sourceSha256': 'b' * 64, 'qualification': 'q' * 160}
        for point in points]
    result = {'document': {'waypoints': points, 'heights': [800.0] * 500,
                           'pointMeasurements': measurements},
              'points': [{'number': i + 1, 'name': point[0], 'x': point[1], 'z': point[2]}
                         for i, point in enumerate(points)]}
    path = tmp_path / 'large-response.json'
    p._write_once(path, result)
    assert path.stat().st_size > 262144
    assert p._read(path) == result
    with pytest.raises(ValueError, match='message too large'):
        p._write_once(tmp_path / 'too-large.json', {'value': 'x' * p.MAX_BYTES})
