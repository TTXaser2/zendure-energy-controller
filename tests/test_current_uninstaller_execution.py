"""Exercise the actual uninstaller control flow with only isolated path/system fixtures.

No real sudo, systemd, Pi, or device operation is executed. The production shell
source is copied with the fixed absolute fixture paths replaced; its classifiers,
identity checks, backup tool and removal command sequencing remain in use.
"""
import json
import fcntl
from contextlib import ExitStack
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tarfile

import pytest
from tools.deployment_contract import ACTIVE_ARTIFACTS
from tests.test_v18_3_wp5_development_identity import EXPECTED

ROOT = Path(__file__).resolve().parents[1]


def run_fixture(tmp_path, *, version=None, build=None, partial=False,
                internal=False, fault=None, args=('--fresh-install-reset', '--preflight-only')):
    fs = tmp_path / 'fs'
    target = fs / 'opt/zendure-controller'
    download = fs / 'home/pi/Downloads'
    download.mkdir(parents=True)
    target.mkdir(parents=True)
    cfg = b'{"WEB_PORT":8181,"fixture_secret":"synthetic-only"}\n'
    (target / 'config.json').write_bytes(cfg)
    (target / 'version.py').write_text(
        f'APP_VERSION="{version or EXPECTED["version"]}"\n'
        f'APP_BUILD_ID="{build or EXPECTED["build_id"]}"\n')
    for path in ACTIVE_ARTIFACTS[1:]:
        if partial and path.endswith('/zendure-controller-restart'):
            continue
        p = fs / path.lstrip('/')
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text('fixture')
    (target / 'logs').mkdir()
    (target / 'logs/measurement_fixture.csv').write_text('time,power\n1,0\n')
    tools = (target if internal else tmp_path / 'extracted') / 'tools'
    tools.mkdir(parents=True)
    source = (ROOT / 'tools/uninstall_zendure_controller.sh').read_text()
    # Replace fixed absolute paths only; all shell branches remain identical.
    for path in sorted((*ACTIVE_ARTIFACTS, '/home/pi', '/tmp/zec_uninstall_'),
                       key=len, reverse=True):
        replacement = str(fs / path.lstrip('/'))
        source = source.replace(path, replacement)
    (fs / 'tmp').mkdir()
    script = tools / 'uninstall_zendure_controller.sh'
    script.write_text(source)
    for name in ('root_artifact_transaction.sh', 'deployment_contract.py',
                 'backup_zec_user_data.py'):
        (tools / name).symlink_to(ROOT / 'tools' / name)
    stubs = tmp_path / 'bin'
    stubs.mkdir()
    trace = tmp_path / 'sudo.log'
    allowed = [str(fs / p.lstrip('/')) for p in ACTIVE_ARTIFACTS]
    q = shlex.quote
    scripts = {
        'id': '#!/bin/sh\n[ "$1" = "-un" ] && echo pi\n',
        'systemctl': f'''#!/bin/bash
case "$*" in
  *LoadState*) echo loaded ;;
  *ActiveState*) echo {"active" if fault == "active" else "inactive"} ;;
  *MainPID*) echo 0 ;;
  *) exit 99 ;;
esac
''',
        'python3': f'''#!/bin/bash
case "${{1:-}}" in
  */zec_support_bundle.py) exit 0 ;;
  */deployment_contract.py) if [ "${{2:-}}" = classify ]; then exec {q(sys.executable)} "$@" --root {q(str(fs))} --no-active-unit-check; fi ;;
esac
exec {q(sys.executable)} "$@"
''',
        'sudo': f'''#!/bin/bash
printf '%s\\n' "$*" >> {q(str(trace))}
case "$1" in
  systemctl)
    if [[ "$*" == *"disable --now zendure-controller.service"* ]]; then
      {'exit 9' if fault == 'stop' else ':'}
      {f"(umask 077; printf late-incident > {q(str(target / '.zec_command_continuity.json'))})" if fault == 'late_marker' else ':'}
    fi
    exit 0 ;;
  rm) [ "$#" = 3 ] || exit 99; case "$3" in {'|'.join(q(p) for p in allowed)}) exec /bin/rm "$2" -- "$3" ;; esac ;;
esac
exit 99
''',
    }
    for name, body in scripts.items():
        p = stubs / name
        p.write_text(body)
        p.chmod(0o755)
    before = {p.relative_to(fs).as_posix():p.read_bytes()
              for p in fs.rglob('*') if p.is_file() and download not in p.parents}
    with ExitStack() as stack:
        if fault == 'owner_held':
            fh = stack.enter_context((target / 'zendure_controller.instance.lock').open('a+'))
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        result = subprocess.run(['bash', str(script), *args], cwd=tmp_path,
                                env={**os.environ, 'PATH':str(stubs)+':'+os.environ['PATH'],
                                     'PYTHONDONTWRITEBYTECODE':'1', 'PYTHONPATH':str(ROOT)},
                                text=True, capture_output=True, timeout=25)
    after = {p.relative_to(fs).as_posix():p.read_bytes()
             for p in fs.rglob('*') if p.is_file() and download not in p.parents}
    return result, before, after, trace, target, download, cfg


@pytest.mark.parametrize('which', ['current', 'predecessor'])
def test_exact_release_uninstaller_preflight_is_mutation_free(tmp_path, which):
    v = EXPECTED['version'] if which == 'current' else EXPECTED['update_source_version']
    b = EXPECTED['build_id'] if which == 'current' else EXPECTED['update_source_build_id']
    p, before, after, trace, *_ = run_fixture(tmp_path, version=v, build=b)
    assert p.returncode == 0, p.stdout + p.stderr
    assert 'PREFLIGHT_RESULT=PASS' in p.stdout and 'PRODUCTIVE_CHANGES=NONE' in p.stdout
    assert before == after and not trace.exists()


@pytest.mark.parametrize('fault', ['wrong_build', 'partial', 'internal'])
def test_uninstaller_refuses_unsafe_or_unknown_installation(tmp_path, fault):
    p, before, after, trace, *_ = run_fixture(
        tmp_path, build='v18.3.0-20990101' if fault == 'wrong_build' else None,
        partial=fault == 'partial', internal=fault == 'internal',
        args=('--fresh-install-reset', '--yes'))
    assert p.returncode != 0, p.stdout
    assert before == after and not trace.exists()


@pytest.mark.parametrize('include', [False, True])
def test_actual_fresh_reset_backup_and_clean_classifier(tmp_path, include):
    args = ('--fresh-install-reset', '--yes') + (('--include-measurement-data',) if include else ())
    p, _, _, trace, target, download, cfg = run_fixture(tmp_path, args=args)
    assert p.returncode == 0, p.stdout + p.stderr
    assert 'CLEAN_FRESH_INSTALL_STATE=yes' in p.stdout and not target.exists()
    assert all('mosquitto' not in line and 'evcc' not in line for line in trace.read_text().splitlines())
    archive, = download.glob('zec_user_data_backup_*.tar.gz')
    manifest, = download.glob('zec_user_data_backup_*.manifest.json')
    meta = json.loads(manifest.read_text())
    assert meta['include_measurement_data'] is include
    assert archive.stat().st_mode & 0o777 == 0o600
    with tarfile.open(archive, 'r:gz') as tar:
        assert tar.extractfile('install-root/config.json').read() == cfg
        assert ('install-root/logs/measurement_fixture.csv' in tar.getnames()) is include


@pytest.mark.parametrize('fault', ['stop', 'active', 'owner_held'])
def test_removal_fails_closed_before_backup_without_quiescence(tmp_path, fault):
    p, _, _, trace, target, download, _ = run_fixture(tmp_path, fault=fault, args=('--fresh-install-reset', '--yes'))
    assert p.returncode != 0, p.stdout + p.stderr
    assert target.exists() and (target / 'config.json').exists()
    assert not list(download.glob('zec_user_data_backup_*.tar.gz'))
    assert not any(line.startswith('rm ') for line in trace.read_text().splitlines())
    assert 'FINAL_BACKUP_QUIESCENCE' not in p.stdout


@pytest.mark.parametrize('backup', [True, False])
def test_shutdown_marker_preserved_and_prevents_destructive_reset(tmp_path, backup):
    args = ('--fresh-install-reset', '--yes')
    if not backup:
        args += ('--no-user-data-backup', '--confirm-no-user-data-backup')
    p, _, _, trace, target, download, _ = run_fixture(tmp_path, fault='late_marker', args=args)
    assert p.returncode != 0, p.stdout + p.stderr
    assert 'UNINSTALL_SAFETY_HOLD' in p.stdout
    assert (target / '.zec_command_continuity.json').read_bytes() == b'late-incident'
    assert not any(line.startswith('rm ') for line in trace.read_text().splitlines())
    if backup:
        archive, = download.glob('zec_user_data_backup_*.tar.gz')
        with tarfile.open(archive, 'r:gz') as tar:
            assert tar.extractfile('install-root/.zec_command_continuity.json').read() == b'late-incident'
    else:
        assert not list(download.glob('zec_user_data_backup_*.tar.gz'))
