# SPDX-License-Identifier: AGPL-3.0-or-later
"""C34: actual Resync wrapper, bounded read-only transport, atomic tar publication."""
import json
import os
from pathlib import Path
import shlex
import stat
import subprocess
import sys
import tarfile

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'tools/collect_resync_diagnostics.sh'
ARCHIVE_NAME = 'zec_resync_diag_20261127_103000.tar.gz'

@pytest.fixture
def wrapper(tmp_path):
    assert not (Path('/opt/zendure-controller') / 'tools/deployment_contract.py').is_file(), 'isolated runner required'
    out = tmp_path / 'out'; out.mkdir()
    shims = tmp_path / 'bin'; shims.mkdir()
    runner = tmp_path / 'runner.py'
    runner.write_text('''import io, json, os, sys, time, tarfile, urllib.request
from urllib.parse import urlsplit
import pathlib
root = pathlib.Path(sys.argv[-1]).parent
sys.path.insert(0, str(root))
from tools import zec_support_bundle as support
support.config_for_diagnostic_redaction = lambda path: {'DEVICE_ID': 'SYNTHETIC-HEAD-PRIVATE', 'MQTT_PASSWORD': 'SYNTHETIC-PASS-PRIVATE'}
support._secret_values_from_config = lambda path: ['SYNTHETIC-PASS-PRIVATE']
clock = [0.0]
time.monotonic = lambda: clock[0]
def sleep(n): clock[0] += n
time.sleep = sleep
count = [0]
def fetch(url, timeout=0):
    p = urlsplit(url)
    assert p.hostname == '127.0.0.1'
    if p.path == '/status':
        count[0] += 1
        if count[0] == 2:
            raise ValueError('SYNTHETIC-UNTRUSTED-HTTP-BODY')
        data = {'current_mode': 'HOLD', 'zendure_system_signed_power': 0,
                'mqtt_connected': False, 'soc_valid': True, 'battery_soc': 63,
                'zendure_soc_source': 'Lokale API', 'mqtt_command_path_valid': False,
                'command_effect_confirmed': False, 'zendure_command_readback_evidence': {
                    'smartMode': {'device_id': 'SYNTHETIC-HEAD-PRIVATE', 'valid': True, 'source': 'Lokale API'}},
                'zendure_mqtt_recovery': {'phase': 'NOT_CURRENT', 'stable': False}}
    elif p.path == '/operational-events':
        assert 'include_recovery_evidence=true' in p.query
        data = {'events': [{'device_id': 'SYNTHETIC-HEAD-PRIVATE', 'password': 'SYNTHETIC-PASS-PRIVATE', 'headers': {'Authorization': 'Bearer SYNTHETIC-C34-RESYNC-HEADER'}, 'event': 'RECOVERY'}]}
    else: raise AssertionError('unexpected endpoint')
    return io.BytesIO(json.dumps(data).encode())
urllib.request.urlopen = fetch
if os.environ.get('ZEC_TEST_TAR_FAIL') == '1':
    orig = tarfile.TarFile.add
    def fail(self, *args, **kwargs):
        orig(self, *args, **kwargs)
        raise OSError('synthetic tar write failure')
    tarfile.TarFile.add = fail
source = sys.stdin.read()
sys.argv = ['-'] + sys.argv[1:]
exec(compile(source, 'synthetic resync heredoc', 'exec'), {})
''')
    def shim(name, content):
        path = shims / name; path.write_text('#!/bin/sh\n' + content + '\n'); path.chmod(0o755)
    shim('python3', f'if [ "$1" = "-" ]; then shift; exec {shlex.quote(sys.executable)} {shlex.quote(str(runner))} "$@"; fi\nexec {shlex.quote(sys.executable)} "$@"')
    shim('date', 'printf "20261127_103000\\n"')
    shim('journalctl', '''if [ "${ZEC_TEST_INVALID_LOG:-0}" = 1 ]; then printf '\\377'; else printf 'Zendure/sensor/SYNTHETIC-HEAD-PRIVATE/power SYNTHETIC-PASS-PRIVATE\\n'; fi''')
    for name in ('free', 'swapon', 'vmstat'):
        shim(name, 'printf "synthetic read-only system capture\\n"')
    # CP145 uses the real tar CLI; emulate the same failure as the new Python
    # compression path so the baseline negative test checks archive publication.
    real_tar = subprocess.check_output(['which','tar'], text=True).strip()
    shim('tar', f'''if [ "${{ZEC_TEST_TAR_FAIL:-0}}" = 1 ]; then printf 'partial archive' > "$4"; exit 1; fi
exec {shlex.quote(real_tar)} "$@"''')
    env = dict(os.environ, PATH=str(shims)+os.pathsep+os.environ['PATH'], PYTHONPATH='', PYTHONDONTWRITEBYTECODE='1')
    args = ['bash', str(SCRIPT), '--minutes', '0', '--interval-seconds', '.5', '--output-dir', str(out)]
    # The CLI accepts a leading zero; keep the actual parser intact.
    args[args.index('.5')] = '0.5'
    return args, env, out


def test_actual_resync_wrapper_archive_preserves_evidence(wrapper):
    args, env, out = wrapper
    result = subprocess.run(args, env=env, capture_output=True, text=True, timeout=15)
    assert result.returncode == 0, result.stderr
    archive = out / ARCHIVE_NAME
    assert stat.S_IMODE(archive.stat().st_mode) == 0o600
    with tarfile.open(archive, 'r:gz') as tar:
        files = {Path(m.name).name: tar.extractfile(m).read() for m in tar.getmembers() if m.isfile()}
    assert set(files) == {'operational_events_before.json', 'operational_events_after.json', 'status_samples.jsonl', 'controller_journal.txt', 'system_snapshot.txt'}
    rows = [json.loads(line) for line in files['status_samples.jsonl'].splitlines()]
    assert len(rows) == 2 and rows[0]['request_ok'] is True and rows[1]['request_ok'] is False
    row = rows[0]
    assert row['actual_zendure_power_w'] == 0 and row['soc_valid'] is True
    assert row['zendure_soc_source'] == 'Lokale API' and row['mqtt_command_path_valid'] is False
    assert row['command_effect_confirmed'] is False and row['zendure_mqtt_recovery']['stable'] is False
    alias = row['zendure_command_readback_evidence']['smartMode']['device_id']
    for name in ('operational_events_before.json', 'operational_events_after.json'):
        event = json.loads(files[name])['events'][0]
        assert event['device_id'] == alias
        assert event['headers'] == {'Authorization': {'secret_set': True}}
    assert all(b'SYNTHETIC-C34-RESYNC-HEADER' not in b for b in files.values())
    assert all(b'SYNTHETIC-HEAD-PRIVATE' not in b and b'SYNTHETIC-PASS-PRIVATE' not in b and b'SYNTHETIC-UNTRUSTED-HTTP-BODY' not in b for b in files.values())
    assert sorted(p.name for p in out.iterdir()) == [ARCHIVE_NAME]


@pytest.mark.parametrize('existing', [False, True])
def test_actual_resync_wrapper_compression_failure_is_atomic(wrapper, existing):
    args, env, out = wrapper
    archive = out / ARCHIVE_NAME
    if existing:
        archive.write_bytes(b'previous complete archive')
    env['ZEC_TEST_TAR_FAIL'] = '1'
    result = subprocess.run(args, env=env, capture_output=True, text=True, timeout=15)
    assert result.returncode != 0
    if existing:
        assert archive.read_bytes() == b'previous complete archive'
    else:
        assert not archive.exists()
    # The private capture is retained for diagnosis, not published or lost.
    work = out / ARCHIVE_NAME.removesuffix('.tar.gz')
    assert work.is_dir() and stat.S_IMODE(work.stat().st_mode) == 0o700
    assert not list(out.glob('.zec-resync-*'))
    assert b'SYNTHETIC-PASS-PRIVATE' not in (work/'controller_journal.txt').read_bytes()


def test_actual_resync_wrapper_redaction_failure_no_archive(wrapper):
    args, env, out = wrapper
    env['ZEC_TEST_INVALID_LOG'] = '1'
    result = subprocess.run(args, env=env, capture_output=True, text=True, timeout=15)
    assert result.returncode != 0
    assert not list(out.glob('*.tar.gz'))
    work = out / ARCHIVE_NAME.removesuffix('.tar.gz')
    assert stat.S_IMODE(work.stat().st_mode) == 0o700
