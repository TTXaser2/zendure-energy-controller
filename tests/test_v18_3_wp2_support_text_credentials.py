# SPDX-License-Identifier: AGPL-3.0-or-later
"""C34: recognized credentials outside ZEC config in shareable captures."""
import json
import zipfile

import pytest
from tools import zec_support_bundle as support


@pytest.mark.parametrize('text,secret', [
    ('//server/share /mnt/zec cifs username=external-user,password=external-password,vers=3.0 0 0', 'external-password'),
    ('password="external password with spaces" next=ok', 'external password with spaces'),
    ("passwd='external \\'quoted\\' password' next=ok", "external \\'quoted\\' password"),
    ('MQTT_PASSWORD=p', 'MQTT_PASSWORD=p'),
    ('Authorization: Bearer SYNTHETIC-UNKNOWN-BEARER', 'SYNTHETIC-UNKNOWN-BEARER'),
    ('authorization: Basic SYNTHETIC-UNKNOWN-BASIC', 'SYNTHETIC-UNKNOWN-BASIC'),
    ('http://external-user:external-pass@192.0.2.5:8080/status', 'external-pass'),
    ('mqtts://external-user:external-pass@192.0.2.5:8883', 'external-user'),
    ('{"api_key":"SYNTHETIC-UNKNOWN-KEY"}', 'SYNTHETIC-UNKNOWN-KEY'),
])
def test_recognized_free_text_credential_without_config(text, secret):
    cleaned = support.DiagnosticRedaction().text(text)
    assert secret not in cleaned
    assert '<redacted-secret>' in cleaned


def test_preserve_noncredential_diagnostics():
    line = 'mqtt_connected=true secret_set=true password_set=false token_count=7 serial=12 actual_power_w=-2400 192.0.2.5 http://192.0.2.5:8080/status'
    assert support.DiagnosticRedaction().text(line) == line


def test_shareable_capture_redacts_non_zec_mount_and_structured_error(tmp_path):
    work = tmp_path / 'capture.work'; work.mkdir(mode=0o700)
    (work / 'fstab.txt').write_text('//server/share /mnt/zec cifs username=EXTERNAL-USER,password=EXTERNAL-PASS,vers=3.0 0 0\n')
    (work / 'status.json').write_text(json.dumps({'last_error':'Authorization: Bearer EXTERNAL-TOKEN', 'actual_zendure_power_w':-2400, 'mqtt_connected':False}))
    support.sanitize_work_tree(work, ())
    out = support.finalize(work, tmp_path)
    with zipfile.ZipFile(out) as z:
        assert z.testzip() is None
        fstab = z.read('capture/fstab.txt').decode()
        assert 'EXTERNAL-USER' not in fstab and 'EXTERNAL-PASS' not in fstab
        assert '//server/share /mnt/zec cifs' in fstab and 'vers=3.0 0 0' in fstab
        status = json.loads(z.read('capture/status.json'))
        assert 'EXTERNAL-TOKEN' not in status['last_error']
        assert status['actual_zendure_power_w'] == -2400 and status['mqtt_connected'] is False


@pytest.mark.parametrize('name', ['Authorization', 'aUtHoRiZaTiOn', 'Proxy-Authorization', 'Cookie', 'Set-Cookie'])
def test_credential_headers_in_structured_and_embedded_json_without_config(tmp_path, name):
    value = 'SYNTHETIC-C34-HEADER-VALUE'
    embedded = json.dumps({name: value, 'power_w': -2400})
    work = tmp_path / 'headers.work'; work.mkdir(mode=0o700)
    (work / 'status.json').write_text(json.dumps({
        'headers': {name: value, 'Content-Type': 'application/json'},
        'last_error': embedded,
        'actual_zendure_power_w': -2400,
    }))
    (work / 'trace.jsonl').write_text(json.dumps({'headers': {name: value}, 'valid': True}) + '\n')
    (work / 'journal.txt').write_text(embedded + '\n' + name + ': ' + value + '\nnext=ok\n')
    support.sanitize_work_tree(work, ())
    out = support.finalize(work, tmp_path)
    with zipfile.ZipFile(out) as z:
        assert z.testzip() is None
        assert all(value.encode() not in z.read(n) for n in z.namelist())
        status = json.loads(z.read('headers/status.json'))
        assert status['headers'] == {name: {'secret_set': True}, 'Content-Type': 'application/json'}
        assert json.loads(status['last_error']) == {name: '<redacted-secret>', 'power_w': -2400}
        assert status['actual_zendure_power_w'] == -2400
        assert json.loads(z.read('headers/trace.jsonl')) == {'headers': {name: {'secret_set': True}}, 'valid': True}
        lines = z.read('headers/journal.txt').decode().splitlines()
        assert json.loads(lines[0]) == {name: '<redacted-secret>', 'power_w': -2400}
        assert lines[1:] == [name + ': <redacted-secret>', 'next=ok']


@pytest.mark.parametrize('line', [
    'Proxy-Authorization: Basic SYNTHETIC-C34-PROXY',
    'Authorization: Digest username="example", response="SYNTHETIC-C34-DIGEST"',
    'Cookie: session=SYNTHETIC-C34-COOKIE; other=SYNTHETIC-C34-OTHER',
    'Set-Cookie: session=SYNTHETIC-C34-COOKIE; Path=/; HttpOnly',
])
def test_complete_raw_credential_header_redacted(line):
    assert support.DiagnosticRedaction().text(line + '\nnext=ok') == line.split(':')[0] + ': <redacted-secret>\nnext=ok'


def test_header_similar_diagnostics_preserved():
    line = 'authorization_status: UNKNOWN\nproxy-authorization-age: 5\ncookie_count: 7\nContent-Type: application/json'
    assert support.DiagnosticRedaction().text(line) == line


def test_quoted_header_message_preserves_previous_inline_token_redaction():
    line = '{"last_error":"Authorization: Bearer SYNTHETIC-C34-INLINE","power_w":42}'
    assert json.loads(support.DiagnosticRedaction().text(line)) == {
        'last_error': 'Authorization: Bearer <redacted-secret>', 'power_w': 42,
    }


@pytest.mark.parametrize('message', [
    'Authorization: Digest username="example", response="SYNTHETIC-C34-EMBEDDED-DIGEST"',
    'Proxy-Authorization: Digest response="SYNTHETIC-C34-EMBEDDED-DIGEST"',
    'Cookie: session=SYNTHETIC-C34-EMBEDDED-COOKIE; other=value',
    'Set-Cookie: session=SYNTHETIC-C34-EMBEDDED-COOKIE; Path=/',
])
def test_quoted_header_message_remains_valid_json_and_redacts_complete_value(tmp_path, message):
    work = tmp_path / 'embedded.work'; work.mkdir(mode=0o700)
    data = json.dumps({'last_error': message, 'power_w': 42})
    (work / 'journal.txt').write_text(data + '\nnext=ok\n')
    (work / 'status.json').write_text(json.dumps({'last_error': data, 'valid': False}))
    support.sanitize_work_tree(work, ())
    archive = support.finalize(work, tmp_path)
    expected = {'last_error': message.split(':')[0] + ': <redacted-secret>', 'power_w': 42}
    with zipfile.ZipFile(archive) as z:
        assert all(b'SYNTHETIC-C34-EMBEDDED-' not in z.read(n) for n in z.namelist())
        lines = z.read('embedded/journal.txt').decode().splitlines()
        assert json.loads(lines[0]) == expected and lines[1:] == ['next=ok']
        status = json.loads(z.read('embedded/status.json'))
        assert json.loads(status['last_error']) == expected and status['valid'] is False
