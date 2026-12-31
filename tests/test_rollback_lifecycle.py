"""Actual lifecycle, lock and rename boundaries; never touch product paths."""
import hashlib
import json
from pathlib import Path
import subprocess
import tarfile

import pytest
from tools import deployment_contract as dc

ROOT = Path(__file__).resolve().parents[1]
HELPER = ROOT / 'tools/root_artifact_transaction.sh'
TOOL = ROOT / 'tools/deployment_contract.py'


def paths(tmp_path):
    target = tmp_path / 'opt/zendure-controller'
    target.mkdir(parents=True)
    record = tmp_path / 'state/.zec-deployment-state.json'
    record.parent.mkdir()
    return target, record


def record(target, path, phase, **kwargs):
    return dc.record_deployment_phase(record=path, target=target, transaction_id='tx-1',
                                      phase=phase, operation='INSTALL',
                                      package_sha256='a'*64, **kwargs)


def inspect(target, path):
    return dc.inspect_rollback_lifecycle(target=target, record=path)


def test_legacy_inventory_does_not_create_or_remove_files(tmp_path):
    target, path = paths(tmp_path)
    for i in range(5):
        root = target.parent / f'.zec-rollback.fixture{i}'
        root.mkdir()
        (root / 'failed-tree').mkdir()
    result = inspect(target, path)
    assert result['ok'] and result['reason'] == 'LEGACY_ROLLBACK_REVIEW_REQUIRED'
    assert len(result['retained_roots']) == 5 and not path.exists()
    assert len(list(target.parent.glob('.zec-rollback.*'))) == 5


def test_successful_lifecycle_is_compact_and_durable(tmp_path):
    target, path = paths(tmp_path)
    for phase in ('PREPARING', 'PREPARED', 'TREE_MUTATED', 'COMMITTED'):
        assert record(target, path, phase)['ok']
        assert json.loads(path.read_text())['phase'] == phase
        assert path.stat().st_mode & 0o777 == 0o600
        assert inspect(target, path)['ok'] == (phase == 'COMMITTED')
    assert list(path.parent.iterdir()) == [path]
    assert not list(target.parent.glob('.zec-rollback.*'))
    assert dc.record_deployment_phase(record=path, target=target, transaction_id='tx-2',
            phase='PREPARING', operation='INSTALL', package_sha256='b'*64)['ok']


@pytest.mark.parametrize('bad', ['symlink', 'directory', 'invalid', 'mode', 'fifo'])
def test_invalid_journal_blocks_without_rewriting(tmp_path, bad):
    target, path = paths(tmp_path)
    if bad == 'symlink':
        dest = tmp_path / 'outside'; dest.write_text('keep'); path.symlink_to(dest)
    elif bad == 'directory':
        path.mkdir()
    elif bad == 'fifo':
        import os
        os.mkfifo(path, 0o600)
    else:
        path.write_text('not a record'); path.chmod(0o644 if bad == 'mode' else 0o600)
    assert not inspect(target, path)['ok']
    assert not record(target, path, 'PREPARING')['ok']
    if bad == 'symlink':
        assert dest.read_text() == 'keep'


def test_journal_write_failure_preserves_previous_phase(tmp_path, monkeypatch):
    target, path = paths(tmp_path)
    assert record(target, path, 'PREPARING')['ok']
    before = path.read_bytes()
    def fail(*args):
        raise OSError(28, 'fixture ENOSPC')
    monkeypatch.setattr(dc.os, 'replace', fail)
    assert not record(target, path, 'PREPARED')['ok']
    assert path.read_bytes() == before and list(path.parent.iterdir()) == [path]
    assert not inspect(target, path)['ok']


def test_transition_and_backup_identity_cannot_be_skipped(tmp_path):
    target, path = paths(tmp_path)
    assert record(target, path, 'PREPARING')['ok']
    assert not record(target, path, 'COMMITTED')['ok']
    assert record(target, path, 'PREPARED', backup='/fixture.tar.gz', backup_sha256='b'*64, backup_size=5)['ok']
    assert not record(target, path, 'TREE_MUTATED', backup='/fixture.tar.gz', backup_sha256='c'*64, backup_size=5)['ok']
    assert json.loads(path.read_text())['backup']['sha256'] == 'b'*64


def test_stable_parent_lock_survives_target_rename(tmp_path):
    target, _ = paths(tmp_path)
    script = '''source "$1"; zec_acquire_deployment_lock "$2" || exit 7
mv "$2" "$2.old"
bash -c 'source "$1"; unset ZEC_DEPLOYMENT_FD; zec_acquire_deployment_lock "$2"' _ "$1" "$2" && exit 8
exit 0
'''
    result = subprocess.run(['bash','-c',script,'_',str(HELPER),str(target)], capture_output=True, timeout=5)
    assert result.returncode == 0, result.stderr
    result = subprocess.run(['bash','-c','source "$1"; zec_acquire_deployment_lock "$2"','_',str(HELPER),str(target)], capture_output=True, timeout=5)
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize('interruption', ['none', 'after_first', 'after_second'])
def test_actual_rollback_rename_lifecycle(tmp_path, interruption):
    target, path = paths(tmp_path)
    (target/'exclusive.csv').write_text('time,power\n1,0\n')
    base = tmp_path/'source'/target.name; base.mkdir(parents=True)
    (base/'version.py').write_text('APP_VERSION="18.4.4"\n')
    (base/'config.json').write_text('{}')
    archive = tmp_path/'verified.tar.gz'
    with tarfile.open(archive, 'w:gz') as tf:
        tf.add(base, arcname=target.name)
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    script = '''source "$1"; ZEC_ROOT_DIRECT=1; TARGET="$2"
ZEC_DEPLOYMENT_TOOL="$3"; ZEC_DEPLOYMENT_RECORD="$4"; BACKUP="$5"; BACKUP_SHA256="$6"; BACKUP_SIZE="$7"
ZEC_DEPLOYMENT_TXID=tx-1; ZEC_DEPLOYMENT_OPERATION=INSTALL; PACKAGE_SHA256=$(printf 'a%.0s' {1..64}); fault="$8"
zec_acquire_deployment_lock "$TARGET"
zec_deployment_record PREPARING
zec_deployment_record PREPARED
zec_deployment_record TREE_MUTATED
zec_deployment_record ROLLBACK_IN_PROGRESS
zec_root_run(){
  if [ "$1" = mv ]; then
    command "$@" || return
    if { [ "$fault" = after_first ] && [ "$3" = "$TARGET" ]; } || { [ "$fault" = after_second ] && [ "$4" = "$TARGET" ]; }; then kill -KILL "$BASHPID"; fi
  else command "$@"; fi
}
zec_restore_installation_tree "$TARGET" "$BACKUP" "$BACKUP_SHA256" "$BACKUP_SIZE"
zec_deployment_record ROLLBACK_RESTORED "" ROLLBACK_VERIFIED
'''
    result = subprocess.run(['bash','-c',script,'_',str(HELPER),str(target),str(TOOL),str(path),str(archive),digest,str(archive.stat().st_size),interruption],capture_output=True, text=True, timeout=45)
    data = json.loads(path.read_text())
    stage = Path(data['rollback_stage']['path'])
    assert (stage/'failed-tree/exclusive.csv').read_text() == 'time,power\n1,0\n'
    assert data['rescue_rename_identity'] == dc._lifecycle_identity(stage/'failed-tree')
    assert data['restore_rename_identity'] == dc._lifecycle_identity(
        stage/target.name if interruption == 'after_first' else target)
    assert not inspect(target,path)['ok']
    assert not dc.record_deployment_phase(record=path, target=target, transaction_id='tx-2', phase='PREPARING', operation='INSTALL', package_sha256='b'*64)['ok']
    if interruption == 'after_first':
        assert result.returncode == -9 and not target.exists() and (stage/target.name/'config.json').exists()
        assert data['phase'] == 'ROLLBACK_RENAME_INTENT'
    else:
        assert (target/'config.json').read_text() == '{}'
        assert data['phase'] == ('ROLLBACK_RESTORED' if interruption == 'none' else 'ROLLBACK_TARGET_RESCUED')
        assert result.returncode == (0 if interruption == 'none' else -9), result.stderr


def test_fresh_rollback_preserves_exclusive_data_without_copy(tmp_path):
    target, path = paths(tmp_path)
    (target/'exclusive.csv').write_text('fresh data')
    inode = target.stat().st_ino
    script = '''source "$1"; ZEC_ROOT_DIRECT=1; TARGET="$2"
ZEC_DEPLOYMENT_TOOL="$3"; ZEC_DEPLOYMENT_RECORD="$4"
ZEC_DEPLOYMENT_TXID=tx-1; ZEC_DEPLOYMENT_OPERATION=INSTALL; PACKAGE_SHA256=$(printf 'a%.0s' {1..64})
zec_acquire_deployment_lock "$TARGET"
zec_deployment_record PREPARING
zec_deployment_record PREPARED
zec_deployment_record TREE_MUTATED
zec_deployment_record ROLLBACK_IN_PROGRESS
zec_retain_failed_fresh_tree "$TARGET"
zec_deployment_record ROLLBACK_RESTORED "" ROLLBACK_VERIFIED
'''
    result = subprocess.run(['bash','-c',script,'_',str(HELPER),str(target),str(TOOL),str(path)],capture_output=True,text=True,timeout=45)
    assert result.returncode == 0, result.stderr
    data = json.loads(path.read_text()); stage = Path(data['rollback_stage']['path'])
    assert data['phase'] == 'ROLLBACK_RESTORED' and not target.exists()
    assert (stage/'failed-tree').stat().st_ino == inode
    assert (stage/'failed-tree/exclusive.csv').read_text() == 'fresh data'
    gate = inspect(target, path)
    assert not gate['ok'] and gate['recovery']['rollback_stage'] == data['rollback_stage']
