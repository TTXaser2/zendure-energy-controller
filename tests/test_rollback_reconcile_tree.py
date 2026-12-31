"""Recovery of the exact interrupted rename, without activation or deletion."""
import fcntl
import json
import os
from pathlib import Path
import subprocess

import pytest
from tools import deployment_contract as dc


@pytest.fixture
def interrupted(tmp_path):
    target = tmp_path / 'opt/zendure-controller'
    target.mkdir(parents=True)
    record = tmp_path / 'state/.zec-deployment-state.json'
    record.parent.mkdir()
    stage = target.parent / '.zec-rollback.AbCd1234'
    stage.mkdir(mode=0o700)
    candidate = stage / target.name
    candidate.mkdir()
    rescued = stage / 'failed-tree'
    for tree, content in ((target, 'exclusive failed data'), (candidate, 'old verified tree')):
        (tree / 'data.txt').write_text(content)
        (tree / 'zendure_controller.instance.lock').write_text('original lock contents')
    for phase in ('PREPARING', 'PREPARED', 'TREE_MUTATED', 'ROLLBACK_IN_PROGRESS',
                  'ROLLBACK_EXTRACTING', 'ROLLBACK_RENAME_INTENT'):
        identity = dc._lifecycle_identity(candidate)
        result = dc.record_deployment_phase(
            record=record, target=target, transaction_id='tx-1', phase=phase,
            operation='INSTALL', package_sha256='a'*64,
            stage=str(stage) if phase == 'ROLLBACK_EXTRACTING' else '',
            restore_identity=(f"{identity['device']}:{identity['inode']}"
                              if phase == 'ROLLBACK_RENAME_INTENT' else ''))
        assert result['ok'], result
    return target, record, stage, candidate, rescued


def reconcile(paths, apply=False, transaction_id='tx-1'):
    target, record, *_ = paths
    return dc.reconcile_rollback_tree(target=target, record=record,
                                      transaction_id=transaction_id, apply=apply)


def after_first(paths):
    target, record, stage, candidate, rescued = paths
    target.rename(rescued)


def after_second(paths):
    after_first(paths)
    target, record, stage, candidate, rescued = paths
    candidate.rename(target)


def test_first_rename_interruption_resumes_without_activation(interrupted, monkeypatch):
    target, record, stage, candidate, rescued = interrupted
    after_first(interrupted)
    before = record.read_bytes()
    result = reconcile(interrupted)
    assert result['ok'] and result['action'] == 'RESUME_SECOND_RENAME'
    assert not target.exists() and record.read_bytes() == before
    monkeypatch.setattr(dc, '_verify_recovery_units_stopped', lambda: None)
    result = reconcile(interrupted, True)
    assert result['ok'] and result['phase'] == 'ROLLBACK_TREE_RESTORED'
    assert result['installation_hold'] and not result['activation_authorized']
    assert (target/'data.txt').read_text() == 'old verified tree'
    assert (rescued/'data.txt').read_text() == 'exclusive failed data'
    assert (target/'zendure_controller.instance.lock').read_text() == 'original lock contents'
    assert not candidate.exists()
    data = json.loads(record.read_text())
    assert data['verification'] == '' and data['target_identity'] == data['restore_rename_identity']
    assert not dc.inspect_rollback_lifecycle(target=target, record=record)['ok']
    before = record.read_bytes()
    assert reconcile(interrupted, True)['ok'] and record.read_bytes() == before


def test_second_rename_interruption_records_only_existing_tree(interrupted, monkeypatch):
    target, record, stage, candidate, rescued = interrupted
    after_second(interrupted)
    monkeypatch.setattr(dc, '_verify_recovery_units_stopped', lambda: None)
    inode = target.stat().st_ino
    result = reconcile(interrupted, True)
    assert result['ok'] and result['action'] == 'RECORD_ALREADY_RESTORED'
    assert target.stat().st_ino == inode and (rescued/'data.txt').exists()
    assert json.loads(record.read_text())['verification'] == ''


def test_before_first_rename_remains_held(interrupted):
    target, record, stage, candidate, rescued = interrupted
    before = record.read_bytes()
    assert not reconcile(interrupted)['ok']
    assert not reconcile(interrupted, True)['ok']
    assert record.read_bytes() == before and target.exists() and candidate.exists()


@pytest.mark.parametrize('fault', ['wrong_tx', 'missing_identity', 'wrong_stage', 'wrong_candidate',
                                  'wrong_rescued', 'unexpected_target', 'symlink_target',
                                  'needs_review', 'mount', 'active_unit', 'command_history',
                                  'missing_owner_lock', 'busy_owner', 'busy_deployment'])
def test_uncertain_or_busy_recovery_preserves_trees(interrupted, monkeypatch, fault):
    target, record, stage, candidate, rescued = interrupted
    after_first(interrupted)
    monkeypatch.setattr(dc, '_verify_recovery_units_stopped', lambda: None)
    tx = 'tx-1'
    fd = None
    if fault == 'wrong_tx':
        tx = 'wrong'
    elif fault in ('missing_identity', 'needs_review'):
        data = json.loads(record.read_text())
        if fault == 'missing_identity':
            data.pop('restore_rename_identity')
        else:
            data['phase'] = 'NEEDS_REVIEW'
        record.write_text(json.dumps(data))
    elif fault in ('wrong_stage', 'wrong_candidate', 'wrong_rescued'):
        path = {'wrong_stage': stage, 'wrong_candidate': candidate, 'wrong_rescued': rescued}[fault]
        path.rename(path.with_name(path.name + '.other'))
        path.mkdir()
    elif fault == 'unexpected_target':
        target.mkdir()
    elif fault == 'symlink_target':
        target.symlink_to(candidate, target_is_directory=True)
    elif fault == 'mount':
        def fail(*args, **kwargs):
            raise ValueError('fixture mount')
        monkeypatch.setattr(dc, '_check_rollback_mounts', fail)
    elif fault == 'active_unit':
        def fail():
            raise ValueError('fixture active unit')
        monkeypatch.setattr(dc, '_verify_recovery_units_stopped', fail)
    elif fault == 'command_history':
        (rescued/'.ZEC_COMMAND_CONTINUITY.JSON.tmp').write_text('negative evidence')
    elif fault == 'missing_owner_lock':
        (candidate/'zendure_controller.instance.lock').unlink()
    elif fault in ('busy_owner', 'busy_deployment'):
        path = candidate/'zendure_controller.instance.lock' if fault == 'busy_owner' else target.parent
        fd = os.open(path, os.O_RDONLY)
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    before = record.read_bytes()
    try:
        assert not reconcile(interrupted, True, tx)['ok']
        assert record.read_bytes() == before
    finally:
        if fd is not None:
            os.close(fd)


def test_failed_second_rename_recoverable(interrupted, monkeypatch):
    target, record, stage, candidate, rescued = interrupted
    after_first(interrupted)
    monkeypatch.setattr(dc, '_verify_recovery_units_stopped', lambda: None)
    original_run = dc.subprocess.run
    def fail(*args, **kwargs):
        raise subprocess.CalledProcessError(1, args[0])
    monkeypatch.setattr(dc.subprocess, 'run', fail)
    assert not reconcile(interrupted, True)['ok']
    assert json.loads(record.read_text())['phase'] == 'ROLLBACK_TARGET_RESCUED'
    assert not target.exists() and candidate.exists() and rescued.exists()
    monkeypatch.setattr(dc.subprocess, 'run', original_run)
    assert reconcile(interrupted, True)['ok']


def test_journal_owner_preserved_by_privileged_recovery(interrupted, monkeypatch):
    if os.getuid() != 0:
        pytest.skip('root fixture for original nonroot journal ownership')
    target, record, stage, candidate, rescued = interrupted
    after_first(interrupted)
    os.chown(record.parent, 12345, 12345)
    os.chown(record, 12345, 12345)
    monkeypatch.setattr(dc, '_verify_recovery_units_stopped', lambda: None)
    assert reconcile(interrupted, True)['ok']
    assert (record.stat().st_uid, record.stat().st_gid) == (12345, 12345)
    assert record.stat().st_mode & 0o777 == 0o600


def test_negative_evidence_written_just_before_owner_lock_is_observed(interrupted, monkeypatch):
    target, record, stage, candidate, rescued = interrupted
    after_first(interrupted)
    monkeypatch.setattr(dc, '_verify_recovery_units_stopped', lambda: None)
    original_flock = fcntl.flock
    def last_owner_write(fd, operation):
        path = os.readlink(f'/proc/self/fd/{fd}')
        if path == str(rescued/'zendure_controller.instance.lock'):
            (rescued/'.zec_command_continuity.json').write_text('last owner evidence')
        return original_flock(fd, operation)
    monkeypatch.setattr(fcntl, 'flock', last_owner_write)
    before = record.read_bytes()
    result = reconcile(interrupted, True)
    assert not result['ok'] and 'command history' in result['reason']
    assert not target.exists() and record.read_bytes() == before
    assert (rescued/'.zec_command_continuity.json').read_text() == 'last owner evidence'
