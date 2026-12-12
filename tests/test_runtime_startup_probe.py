# SPDX-License-Identifier: AGPL-3.0-or-later
"""Autonomous checks for the production-entrypoint preflight contract."""
import ast
import hashlib
from pathlib import Path
import subprocess
import sys

import pytest
from tools.runtime_startup_probe import (ENTRIES, project_sources, service_python_flags,
                                         service_python_environment)

ROOT = Path(__file__).resolve().parents[1]
PROBE = ROOT / 'tools/runtime_startup_probe.py'


def fixture_manifest(root, entries):
    root.mkdir()
    for name, data in entries.items():
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(data, encoding='utf-8')
    manifest = root / 'fixture.sha256'
    manifest.write_text(''.join(hashlib.sha256((root / n).read_bytes()).hexdigest()
                                + '  ./' + n + '\n' for n in sorted(entries)))
    return manifest.name


def test_manifest_projection_does_not_copy_user_data(tmp_path):
    root, dest = tmp_path / 'source', tmp_path / 'isolated'
    entries = {name: '# synthetic entry\n' for name, _ in ENTRIES}
    manifest = fixture_manifest(root, entries)
    (root / 'config.json').write_text('private fixture')
    (root / 'logs').mkdir()
    (root / 'logs/measurements.sqlite3').write_text('private fixture')
    dest.mkdir()
    project_sources(root, manifest, dest)
    assert {p.relative_to(dest).as_posix() for p in dest.rglob('*') if p.is_file()} == set(entries)
    assert (root / 'config.json').read_text() == 'private fixture'


@pytest.mark.parametrize('bad', ['hash', 'config', 'missing', 'traversal'])
def test_probe_projection_fails_closed(tmp_path, bad):
    root, dest = tmp_path / 'source', tmp_path / 'isolated'
    entries = {name: '# synthetic entry\n' for name, _ in ENTRIES}
    if bad == 'config':
        entries['config.json'] = '{}'
    if bad == 'missing':
        entries.pop(ENTRIES[0][0])
    manifest = fixture_manifest(root, entries)
    if bad == 'hash':
        (root / ENTRIES[0][0]).write_text('changed')
    if bad == 'traversal':
        with (root / manifest).open('a') as f:
            f.write('0' * 64 + '  ../escaped.py\n')
    dest.mkdir()
    with pytest.raises(RuntimeError):
        project_sources(root, manifest, dest)


def test_actual_entrypoint_error_is_fatal_even_if_unrelated_smoke_imports_pass(tmp_path):
    # The private historical release is NOT an active regression fixture.
    # A generated import-time failure exercises the same missing start-chain
    # coverage on every Python version, not only Python 3.9.
    root = tmp_path / 'source'
    entries = {name: '# synthetic entry\n' for name, _ in ENTRIES}
    entries.update({'version.py': 'APP_VERSION="1.2.3"\nAPP_BUILD_ID="fixture"\n',
                    'instance_owner.py': 'def acquire_instance_lock(*, build_id): pass\n',
                    'settings_runtime.py': 'def registry_defaults(*, new_install=False): return {}\n',
                    'config_manager.py': 'DEFAULT_CONFIG={}\n',
                    'state.py': 'class ControllerState: pass\n',
                    'web_ui.py': 'def build_health_payload(x): return {}\n',
                    'controller_logic.py': 'raise TypeError("synthetic eager annotation")\n',
                    ENTRIES[0][0]: 'import controller_logic\n'})
    manifest = fixture_manifest(root, entries)
    old_smoke = subprocess.run([sys.executable, '-B', '-c', 'import config_manager, state, web_ui'], cwd=root)
    assert old_smoke.returncode == 0
    result = subprocess.run([sys.executable, '-I', '-B', str(PROBE), '--root', str(root),
                             '--manifest', manifest, '--version', '1.2.3', '--build', 'fixture'],
                            capture_output=True, text=True, timeout=60)
    assert result.returncode != 0
    assert 'synthetic eager annotation' in result.stderr
    assert 'PRODUCTIVE_START_PATH_PREFLIGHT=PASS' not in result.stdout


def test_pending_command_annotation_evaluates_on_python39():
    # Python 3.9 grammar alone accepts int | None. The exact annotation on
    # the dataclass must use runtime-compatible Optional rather than PEP 604.
    tree = ast.parse((ROOT / 'mqtt_bridge.py').read_text(), feature_version=(3, 9))
    cls = next(node for node in tree.body if isinstance(node, ast.ClassDef)
               and node.name == '_LocalPendingCommand')
    ann = next(node.annotation for node in cls.body if isinstance(node, ast.AnnAssign)
               and isinstance(node.target, ast.Name) and node.target.id == 'event_id')
    assert ast.unparse(ann) == 'Optional[int]'
    from mqtt_bridge import _LocalPendingCommand
    from typing import Optional
    assert _LocalPendingCommand.__annotations__['event_id'] == Optional[int]


def test_installer_uses_actual_service_interpreter_before_mutation_and_after_copy():
    script = (ROOT / 'tools/install_zendure_controller.sh').read_text()
    start = script.index('verify_runtime_readiness_smoke()')
    end = script.index('space_preflight_gate()', start)
    assert '/usr/bin/python3 -I -B -W error::ResourceWarning' in script[start:end]
    assert 'runtime_startup_probe.py' in script[start:end]
    assert script.index('verify_runtime_readiness_smoke "$STAGED_ROOT"') < script.index('INSTALLATION_STARTED=1')
    assert script.index('verify_runtime_readiness_smoke "$TARGET"') > script.index('INSTALLATION_STARTED=1')
    for name, _ in ENTRIES:
        assert any('/usr/bin/python3 /opt/zendure-controller/' + name in p.read_text()
                   for p in (ROOT / 'systemd').glob('*.service'))


def test_child_rejects_non_private_root(tmp_path):
    root = tmp_path / 'not-a-probe-root'
    root.mkdir()
    result = subprocess.run([sys.executable, '-I', '-B', str(PROBE), '--root', str(root),
                             '--child', ENTRIES[0][0], '--version', '1.2.3', '--build', 'fixture'],
                            capture_output=True, text=True, timeout=15)
    assert result.returncode != 0
    assert 'PROBE_CHILD_REQUIRES_PRIVATE_FRESH_PROJECTION' in result.stderr
    assert not list(root.iterdir())


def test_probe_denies_external_mutation_and_network(tmp_path):
    from tempfile import TemporaryDirectory
    outside = tmp_path / 'must-not-write'
    # The audit hook is process-local and irreversible; exercise in a child.
    script = '''from pathlib import Path
import socket, sys
sys.path.insert(0, sys.argv[1])
from tools.runtime_startup_probe import install_io_fence
violations = install_io_fence(Path(sys.argv[2]))
for attempt in (lambda: Path(sys.argv[3]).write_text('unsafe'),
                lambda: socket.socket(socket.AF_INET, socket.SOCK_STREAM)):
    try:
        attempt()
    except PermissionError:
        pass
    else:
        raise AssertionError('unsafe operation permitted')
assert violations == ['open', 'socket.__new__'], violations
'''
    with TemporaryDirectory(prefix='zec-entrypoint-preflight-', dir='/tmp') as root:
        result = subprocess.run([sys.executable, '-I', '-B', '-c', script,
                                 str(ROOT), root, str(outside)],
                                capture_output=True, text=True, timeout=15)
    assert result.returncode == 0, result.stderr
    assert not outside.exists()


def test_actual_current_start_path_isolated_positive(tmp_path):
    """Autonomous public regression; no private archive or historical release."""
    import shutil
    from version import APP_VERSION, APP_BUILD_ID
    root = tmp_path / 'runtime'
    root.mkdir()
    files = list(ROOT.glob('*.py'))
    for directory in ('static', 'graph_ui', 'generated'):
        files.extend(p for p in (ROOT / directory).rglob('*') if p.is_file()
                     and '__pycache__' not in p.parts and p.suffix not in ('.pyc', '.pyo'))
    files.extend(ROOT / 'tools' / name for name in (
        '__init__.py', 'deployment_contract.py', 'replay_core.py', 'replay_report.py',
        'replay_web.py', 'status_preview.py', 'status_preview_scenarios.py',
        'runtime_startup_probe.py'))
    lines = []
    for source in sorted(files):
        rel = source.relative_to(ROOT)
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
        lines.append(hashlib.sha256(target.read_bytes()).hexdigest() + '  ./' + rel.as_posix() + '\n')
    manifest = root / 'fixture.sha256'
    manifest.write_text(''.join(lines))
    result = subprocess.run([sys.executable, '-I', '-B', '-W', 'error::ResourceWarning', str(PROBE),
                             '--root', str(root), '--manifest', manifest.name,
                             '--version', APP_VERSION, '--build', APP_BUILD_ID],
                            capture_output=True, text=True, timeout=180)
    assert result.returncode == 0, result.stdout + '\n' + result.stderr
    assert result.stdout.splitlines().count('PRODUCTIVE_ENTRYPOINT=PASS ZendureController.py CONFIGURED_DISCONNECTED') == 1
    assert all('PRODUCTIVE_ENTRYPOINT=PASS ' + name in result.stdout.splitlines() for name, _ in ENTRIES)
    assert 'PRODUCTIVE_START_PATH_PREFLIGHT=PASS' in result.stdout.splitlines()
    assert not (root / 'config.json').exists() and not (root / 'logs').exists()
    assert all(hashlib.sha256((root / line.split('  ./', 1)[1].strip()).read_bytes()).hexdigest()
               == line.split('  ./', 1)[0] for line in lines)


def test_service_dependency_context_real_user_site_and_preview(tmp_path, monkeypatch):
    import os
    import pwd
    import json
    from types import SimpleNamespace
    home = tmp_path / 'service_home'
    home.mkdir()
    poison = tmp_path / 'poison'
    poison.mkdir()
    (poison / 'zec_probe_poison.py').write_text('MARKER = True\n')
    monkeypatch.setattr(pwd, 'getpwuid', lambda uid: SimpleNamespace(pw_dir=str(home)))
    monkeypatch.setenv('HOME', str(poison))
    monkeypatch.setenv('PYTHONUSERBASE', str(poison))
    monkeypatch.setenv('PYTHONPATH', str(poison))
    env = service_python_environment()
    assert env['HOME'] == str(home)
    assert not any(key.startswith('PYTHON') for key in env)
    # The lab pytest interpreter can be a venv which disables the user site.
    # Use its actual base interpreter for the service-context subprocess test.
    interpreter = getattr(sys, '_base_executable', sys.executable)
    site_dir = Path(subprocess.check_output([interpreter, '-E', '-B', '-c',
        'import site; print(site.getusersitepackages())'], env=env, text=True).strip())
    assert home in site_dir.parents
    site_dir.mkdir(parents=True)
    (site_dir / 'zec_probe_user_dependency.py').write_text('MARKER = True\n')
    check = """import importlib.util, json, site, sys
spec = importlib.util.find_spec('zec_probe_user_dependency')
print(json.dumps({'user_site': site.ENABLE_USER_SITE,
                  'isolated': bool(sys.flags.isolated),
                  'origin': spec.origin if spec else None,
                  'poison': importlib.util.find_spec('zec_probe_poison') is not None}))
"""
    for entry, _ in ENTRIES:
        result = subprocess.run([interpreter, *service_python_flags(entry), '-c', check],
                                cwd=home, env=env, capture_output=True, text=True, timeout=15)
        assert result.returncode == 0, result.stderr
        data = json.loads(result.stdout)
        assert data['poison'] is False
        preview = entry == ENTRIES[2][0]
        assert data['isolated'] == preview
        assert data['user_site'] is not preview
        assert data['origin'] == (None if preview else str(site_dir / 'zec_probe_user_dependency.py'))
    assert not list(site_dir.rglob('*.pyc'))


def test_startup_import_failure_releases_actual_instance_lock(tmp_path, monkeypatch):
    import builtins
    import ZendureController as entry
    from instance_owner import acquire_instance_lock
    path = str(tmp_path / 'instance.lock')
    owner = acquire_instance_lock(path, build_id='fixture')
    monkeypatch.setattr(entry, 'acquire_instance_lock', lambda **kwargs: owner)
    original_import = builtins.__import__
    def fail_controller_import(name, *args, **kwargs):
        if name == 'controller_logic':
            raise TypeError('synthetic startup import failure')
        return original_import(name, *args, **kwargs)
    monkeypatch.setattr(builtins, '__import__', fail_controller_import)
    with pytest.raises(TypeError, match='synthetic startup import failure'):
        entry.main()
    assert owner.fh.closed
    next_owner = acquire_instance_lock(path, build_id='recovered')
    next_owner.close()


def test_probe_does_not_hide_unraisable_resource_warning(tmp_path, monkeypatch, capsys):
    from tools import runtime_startup_probe as probe
    root = tmp_path / 'fixture'
    manifest = fixture_manifest(root, {name: '# synthetic entry\n' for name, _ in ENTRIES})
    monkeypatch.setattr(sys, 'argv', [str(PROBE), '--root', str(root),
        '--manifest', manifest, '--version', '1.2.3', '--build', 'fixture'])
    def run_with_unraisable(*args, **kwargs):
        return subprocess.CompletedProcess(args[0], 0,
            'PRODUCTIVE_ENTRYPOINT=PASS ZendureController.py\n',
            'Exception ignored in: synthetic destructor\nResourceWarning: unclosed file\n')
    monkeypatch.setattr(subprocess, 'run', run_with_unraisable)
    with pytest.raises(SystemExit, match='PRODUCTIVE_ENTRYPOINT=FAIL ZendureController.py'):
        probe.main()
    captured = capsys.readouterr()
    assert 'ResourceWarning: unclosed file' in captured.err
    assert 'PRODUCTIVE_START_PATH_PREFLIGHT=PASS' not in captured.out
