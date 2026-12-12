# SPDX-License-Identifier: AGPL-3.0-or-later
"""Autonomous regressions for reproducible-ZIP update/cache collisions.

Small generated trees deliberately have equal-size different source bytes and
identical mtimes. No historical release archive or private field data required.
The actual current shell helpers and rsync flags are exercised, not copies of
an independently implemented update algorithm.
"""
import importlib.util
import os
import py_compile
import re
import shlex
import shutil
import struct
import subprocess
import sys
from pathlib import Path

import pytest
from tools import deployment_contract as dc
from tools.validate_release_datasheet import validate
from tests.test_v18_3_wp5_datasheet_candidate import fixture_docs

ROOT = Path(__file__).resolve().parents[1]
INSTALLER = (ROOT / 'tools/install_zendure_controller.sh').read_text()
STAMP = 315532800


def run(args, cwd=None, *, env=None):
    clean = os.environ.copy()
    for key in ('PYTHONHOME', 'PYTHONPATH', 'PYTHONPYCACHEPREFIX', 'PYTHONOPTIMIZE'):
        clean.pop(key, None)
    clean['PYTHONDONTWRITEBYTECODE'] = '1'
    if env:
        clean.update(env)
    return subprocess.run([str(x) for x in args], cwd=cwd, env=clean,
                          capture_output=True, text=True, timeout=30)


def command_flags():
    match = re.search(r'^  rsync -a [^\n]+--delete \\\n(?:[^\n]*\\\n)*[^\n]*"\$STAGED_ROOT/" "\$TARGET/"$', INSTALLER, re.M)
    assert match, 'actual installer update command missing'
    return shlex.split(match.group().replace('\\\n', ' '))[:-2]


def update_copy(staged, target, *, checksum=True):
    assert shutil.which('rsync'), 'rsync is mandatory for this deployment QA'
    flags = command_flags()
    assert '--checksum' in flags
    if not checksum:
        flags.remove('--checksum')
    result = run(flags + [str(staged) + '/', str(target) + '/'])
    assert result.returncode == 0, result.stderr


def put(root, rel, data):
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(data, encoding='utf-8')
    os.utime(p, (STAMP, STAMP))
    return p


def imported(root):
    result = run([sys.executable, '-B', '-c',
                  'import version, nested.helper; print(version.APP_BUILD_ID, nested.helper.VALUE)'], root)
    assert result.returncode == 0, result.stderr
    return result.stdout.strip()


@pytest.mark.parametrize('mode', [py_compile.PycInvalidationMode.TIMESTAMP,
                                 py_compile.PycInvalidationMode.CHECKED_HASH,
                                 py_compile.PycInvalidationMode.UNCHECKED_HASH])
def test_real_update_warm_cache_modes(tmp_path, mode):
    staged, target = tmp_path / 'stage', tmp_path / 'target'
    for tree, number in ((target, 1), (staged, 2)):
        put(tree, 'version.py', f'APP_VERSION="1.0.{number}"\nAPP_VERSION_LABEL="V1.0.{number}"\nAPP_BUILD_ID="v1.0.{number}-20260101"\n')
        put(tree, 'nested/__init__.py', '')
        put(tree, 'nested/helper.py', f'VALUE={number}\n')
    assert imported(target) == 'v1.0.1-20260101 1'
    # Genuine caches, including optimized variants and an adjacent legacy pyc.
    for rel in ('version.py', 'nested/helper.py', 'nested/__init__.py'):
        for optimize in (0, 1, 2):
            py_compile.compile(str(target / rel), doraise=True, optimize=optimize,
                               invalidation_mode=mode)
    legacy = target / 'legacy.pyc'
    py_compile.compile(str(target / 'nested/helper.py'), cfile=str(legacy), doraise=True)
    keep = {'config.json': 'keep config', 'logs/__pycache__/operator.txt': 'keep logs',
            'config-states/__pycache__/keep.pyc': 'keep user content',
            '.pytest_cache/__pycache__/keep.pyc': 'keep excluded nonprogram cache'}
    for rel, text in keep.items():
        put(target, rel, text)
    # Stage bytecode may exist after preflight but must never be copied.
    py_compile.compile(str(staged / 'version.py'), doraise=True)
    # Two independent negative controls: rsync quick check, then correct source
    # copy with stale caches. Checked-hash bytecode is expected to self-reject.
    update_copy(staged, target, checksum=False)
    assert (target / 'version.py').read_bytes() != (staged / 'version.py').read_bytes()
    update_copy(staged, target)
    assert (target / 'version.py').read_bytes() == (staged / 'version.py').read_bytes()
    assert not legacy.exists()
    if mode == py_compile.PycInvalidationMode.CHECKED_HASH:
        assert imported(target) == 'v1.0.2-20260101 2'
    else:
        assert imported(target) == 'v1.0.1-20260101 1'
    # Actual production cleanup CLI including active directories.
    result = run([sys.executable, ROOT/'tools/deployment_contract.py', 'cleanup-obsolete-caches',
                  '--target', target, '--staged-root', staged, '--apply', '--include-active', '--json'])
    assert result.returncode == 0, result.stdout + result.stderr
    update_copy(staged, target)
    assert dc.cleanup_obsolete_python_caches(target=target, staged_root=staged,
             include_active=True, require_empty=True)['ok']
    assert imported(target) == 'v1.0.2-20260101 2'
    for rel, text in keep.items():
        assert (target / rel).read_text() == text


@pytest.mark.parametrize('obstacle', ['noncache', 'nested', 'symlink', 'file', 'dangling'])
def test_active_cache_unsafe_content_blocks_entire_cleanup(tmp_path, obstacle):
    target, staged = tmp_path / 'target', tmp_path / 'stage'
    staged.mkdir()
    safe = put(target, 'safe/__pycache__/cached.pyc', 'safe')
    cache = target/'active/__pycache__'
    cache.parent.mkdir()
    (staged/'active').mkdir()
    if obstacle == 'symlink':
        cache.symlink_to(safe.parent, target_is_directory=True)
    elif obstacle == 'dangling':
        cache.symlink_to(tmp_path/'absent', target_is_directory=True)
    elif obstacle == 'file':
        cache.write_text('operator data')
    else:
        cache.mkdir()
        if obstacle == 'nested':
            (cache/'nested').mkdir()
        else:
            (cache/'note.txt').write_text('operator data')
    result = dc.cleanup_obsolete_python_caches(target=target, staged_root=staged,
                                               include_active=True, apply=True)
    assert not result['ok'] and result['blocked'] and result['removed'] == []
    assert safe.read_text() == 'safe'
    assert cache.exists() or cache.is_symlink()


def test_post_copy_barrier_detects_survivors_and_is_read_only(tmp_path):
    target, staged = tmp_path/'target', tmp_path/'stage'
    staged.mkdir()
    cache = put(target, '__pycache__/old.pyc', 'old cache')
    adjacent = put(target, 'legacy.pyc', 'legacy cache')
    result = dc.cleanup_obsolete_python_caches(target=target, staged_root=staged,
                                               include_active=True, require_empty=True)
    assert not result['ok'] and {x['reason'] for x in result['blocked']} == {
        'CACHE_PRESENT_AFTER_COPY', 'ADJACENT_BYTECODE_PRESENT'}
    assert cache.exists() and adjacent.exists()


def test_datasheet_uses_requested_source_identity_not_import(tmp_path, monkeypatch):
    fixture_docs(tmp_path)
    import version
    monkeypatch.setattr(version, 'APP_VERSION', '0.0.0')
    monkeypatch.setattr(version, 'APP_BUILD_ID', 'v0.0.0-20000101')
    monkeypatch.setattr(version, 'APP_VERSION_LABEL', 'V0.0.0')
    assert validate(tmp_path)['status'] == 'PASS'
    p = tmp_path/'version.py'
    p.write_text(p.read_text() + '\nAPP_VERSION="0.0.0"\n')
    assert validate(tmp_path)['errors'] == ['SOURCE_IDENTITY_INVALID:ValueError']
    p.unlink()
    assert validate(tmp_path)['errors'] == ['SOURCE_IDENTITY_INVALID:FileNotFoundError']


def test_actual_compile_and_import_helpers_use_checked_hashes(tmp_path):
    source = put(tmp_path, 'version.py', 'APP_VERSION="1.0.1"\nAPP_VERSION_LABEL="V1.0.1"\nAPP_BUILD_ID="v1.0.1-20260101"\n')
    helper = put(tmp_path, 'tools/helper.py', 'VALUE=1\n')
    nested = put(tmp_path, 'graph_ui/nested/helper.py', 'VALUE=1\n')
    manifest = 'V18_4_2_SOURCE_MANIFEST.sha256'
    assert dc.build_source_manifest(root=tmp_path, manifest_name=manifest)['ok']
    user_source = put(tmp_path, 'logs/operator.py', 'VALUE=2\n')
    functions = INSTALLER[INSTALLER.index('verify_import_identity_at() {'):
                          INSTALLER.index('verify_runtime_readiness_smoke() {')]
    script = ('set -euo pipefail\n' + functions + '\nEXPECTED_TARGET_VERSION="1.0.1"\n'
              'EXPECTED_TARGET_BUILD_ID="v1.0.1-20260101"\n'
              f'SOURCE_MANIFEST={manifest}\n'
              'compile_release_python_at "$1"\nverify_import_identity_at "$1"\n')
    result = run(['bash','-c',script,'fixture',tmp_path])
    assert result.returncode == 0, result.stdout + result.stderr
    for p in (source, helper, nested):
        cache = Path(importlib.util.cache_from_source(str(p)))
        assert struct.unpack('<I', cache.read_bytes()[4:8])[0] == 3
    assert not Path(importlib.util.cache_from_source(str(user_source))).exists()
    assert "PYTHON_CHECKED_HASH_COMPILE=PASS count=3" in result.stdout
    # Hash-based invalidation on equal-length, equal-mtime source edits.
    put(tmp_path, 'version.py', source.read_text().replace('1.0.1', '1.0.2'))
    mismatch = run(['bash','-c',functions + '\nEXPECTED_TARGET_VERSION="1.0.1"\nEXPECTED_TARGET_BUILD_ID="v1.0.1-20260101"\nverify_import_identity_at "$1"', 'fixture', tmp_path])
    assert mismatch.returncode != 0 and 'PYTHON_IMPORT_IDENTITY_MISMATCH' in mismatch.stderr


def test_installer_order_prevents_execution_before_cache_barrier():
    update = INSTALLER[INSTALLER.index('echo "Stoppe bestehende ZEC-Dienste..."'):
                       INSTALLER.index('echo "Erzeuge saubere')]
    tokens = ['stop_update_services','BACKUP_CREATED=1','--apply --json --include-active',
              'rsync -a --checksum --delete','verify_manifest_at "$TARGET"',
              '--include-active --require-empty --json','verify_import_identity_at "$TARGET"',
              'python3 tools/migrate_config_to_current.py']
    positions = [update.index(t) for t in tokens]
    assert positions == sorted(positions)
    fresh = INSTALLER[INSTALLER.index('echo "Erzeuge saubere'):
                      INSTALLER.index('rm -rf "$TARGET/Tools"')]
    assert fresh.index('--require-empty') < fresh.index('bootstrap-write')
    assert 'unset PYTHONPYCACHEPREFIX PYTHONHOME PYTHONPATH PYTHONOPTIMIZE' in INSTALLER
    assert 'export PYTHONDONTWRITEBYTECODE=1' in INSTALLER


def test_read_only_cache_preflight_precedes_product_mutation(tmp_path):
    staged, target = tmp_path/'stage', tmp_path/'target'
    staged.mkdir()
    cache = put(target, '__pycache__/version.pyc', 'old cache')
    report = dc.cleanup_obsolete_python_caches(target=target, staged_root=staged,
                                               include_active=True)
    assert report['ok'] and report['removed'] == [] and cache.exists()
    put(target, '__pycache__/operator.txt', 'preserve')
    report = dc.cleanup_obsolete_python_caches(target=target, staged_root=staged,
                                               include_active=True)
    assert not report['ok'] and report['removed'] == [] and cache.exists()
    preflight = INSTALLER[INSTALLER.index('mode_specific_preflight() {'):
                          INSTALLER.index('if systemctl is-active --quiet zendure-controller.service; then CONTROLLER_WAS_ACTIVE')]
    assert '--include-active --json' in preflight and '--apply' not in preflight
    assert preflight.index('PYTHON_CACHE_PREFLIGHT=PASS') < preflight.index('echo "PREFLIGHT_RESULT=PASS"')
