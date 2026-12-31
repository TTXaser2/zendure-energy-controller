"""Exact approved cleanup of isolated trees; system/process observation mocked."""
import fcntl
import hashlib
import json
import os
import shutil
from pathlib import Path

import pytest
from tools import deployment_contract as dc


@pytest.fixture
def trees(tmp_path, monkeypatch):
    target = tmp_path / 'opt/zendure-controller'
    stage = target.parent / '.zec-rollback.hQPbXCr2'
    record = tmp_path / 'state/.zec-deployment-state.json'
    receipt = tmp_path / 'approval.json'
    record.parent.mkdir()
    (target / 'logs').mkdir(parents=True)
    (target / 'logs/live.csv').write_bytes(b'active measurements')
    (target / 'zendure_controller.instance.lock').touch()
    (stage / 'failed-tree/logs').mkdir(parents=True)
    (stage / 'failed-tree/logs/old.csv').write_bytes(b'dispositioned data')
    (stage / 'failed-tree/zendure_controller.instance.lock').touch()
    other = target.parent / '.zec-rollback.NhXd6uYO'
    other.mkdir()
    (other / 'keep').write_bytes(b'not approved')
    monkeypatch.setattr(dc, '_verify_recovery_units_stopped', lambda: None)
    monkeypatch.setattr(dc, '_verify_no_stage_process_references', lambda *a, **k: None)
    return target, stage, record, receipt, other


def run(trees, **kwargs):
    target, stage, record, _, _ = trees
    return dc.cleanup_disposed_rollback(target=target, stage=stage, record=record, **kwargs)


def approve(trees, **updates):
    preview = run(trees)
    assert preview['ok'], preview
    proof = dict(preview['binding'], format='ZEC_ROLLBACK_CLEANUP_APPROVAL_V1',
                 approval_reference='fixture explicit approval', data_disposition='EXCLUSIVE_DATA_INTEGRATED',
                 data_evidence_sha256='a'*64, recovery_baseline_verified=True,
                 maintenance_quiescence_confirmed=True)
    proof.update(updates)
    receipt = trees[3]
    receipt.write_text(json.dumps(proof)); receipt.chmod(0o600)
    return dict(receipt=receipt, receipt_sha256=hashlib.sha256(receipt.read_bytes()).hexdigest(), apply=True)


def assert_protected(trees):
    target, _, _, _, other = trees
    assert (target / 'logs/live.csv').read_bytes() == b'active measurements'
    assert (target / 'zendure_controller.instance.lock').exists()
    assert (other / 'keep').read_bytes() == b'not approved'


def test_preview_and_exact_legacy_cleanup(trees):
    stage = trees[1]
    preview = run(trees)
    assert preview['ok'] and not preview['deletion_started'] and stage.exists()
    result = run(trees, **approve(trees))
    assert result['ok'] and result['removed'] and not stage.exists()
    assert_protected(trees)
    assert not run(trees, apply=True)['ok']  # absence is not a new successful deletion


@pytest.mark.parametrize('fault', ['missing_receipt','hash','wrong_stage','wrong_target','wrong_tx',
                                  'no_disposition','no_baseline','no_quiescence','changed_content',
                                  'new_file','symlink','hardlink','mount','active_unit','process_ref',
                                  'busy_owner','busy_deployment','unresolved_journal'])
def test_uncertain_cleanup_preserves_data(trees, monkeypatch, fault):
    target, stage, record, _, _ = trees
    args = approve(trees)
    fd = None
    if fault == 'missing_receipt':
        args = {'apply':True}
    elif fault == 'hash':
        args['receipt_sha256']='0'*64
    elif fault == 'wrong_stage':
        args=approve(trees, rollback_stage={'path':str(trees[-1]),'device':0,'inode':0})
    elif fault == 'wrong_target':
        args=approve(trees, target_identity=None)
    elif fault == 'wrong_tx':
        args=approve(trees, transaction_id='unknown')
    elif fault == 'no_disposition':
        args=approve(trees, data_disposition='UNKNOWN')
    elif fault == 'no_baseline':
        args=approve(trees, recovery_baseline_verified=False)
    elif fault == 'no_quiescence':
        args=approve(trees, maintenance_quiescence_confirmed=False)
    elif fault == 'changed_content':
        (stage/'failed-tree/logs/old.csv').write_bytes(b'changed')
    elif fault == 'new_file':
        (stage/'failed-tree/new').touch()
    elif fault == 'symlink':
        (stage/'failed-tree/link').symlink_to(target, target_is_directory=True)
    elif fault == 'hardlink':
        os.link(target/'logs/live.csv',stage/'failed-tree/link')
    elif fault in ('mount','active_unit','process_ref'):
        name={'mount':'_check_rollback_mounts','active_unit':'_verify_recovery_units_stopped',
              'process_ref':'_verify_no_stage_process_references'}[fault]
        def fail(*a, **k): raise ValueError('fixture '+fault)
        monkeypatch.setattr(dc, name, fail)
    elif fault in ('busy_owner','busy_deployment'):
        fd=os.open(target/'zendure_controller.instance.lock' if fault=='busy_owner' else target.parent,os.O_RDONLY)
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
    elif fault=='unresolved_journal':
        assert dc.record_deployment_phase(record=record,target=target,transaction_id='tx',
                    phase='PREPARING',operation='INSTALL',package_sha256='a'*64)['ok']
    try:
        result=run(trees, **args)
        assert not result['ok'] and not result['deletion_started'], result
        assert (stage/'failed-tree/logs/old.csv').exists()
        assert_protected(trees)
    finally:
        if fd is not None: os.close(fd)


def test_managed_restore_cleanup_keeps_hold_until_confirmation(trees):
    target, stage, record, receipt, _ = trees
    for phase in ('PREPARING','PREPARED','TREE_MUTATED','ROLLBACK_IN_PROGRESS','ROLLBACK_EXTRACTING',
                  'ROLLBACK_RENAME_INTENT','ROLLBACK_TARGET_RESCUED','ROLLBACK_TREE_RESTORED','ROLLBACK_RESTORED'):
        result=dc.record_deployment_phase(record=record,target=target,transaction_id='tx',phase=phase,
                  operation='INSTALL',package_sha256='a'*64,stage=str(stage) if phase=='ROLLBACK_EXTRACTING' else '',
                  verification='ROLLBACK_VERIFIED' if phase=='ROLLBACK_RESTORED' else '')
        assert result['ok'], result
    journal=json.loads(record.read_text())
    args=approve(trees)
    result=run(trees,**args)
    assert result['ok'] and result['managed'] and result['next_required']=='ROLLBACK_CONFIRM_DISPOSITION'
    assert json.loads(record.read_text())==journal
    assert not dc.inspect_rollback_lifecycle(target=target,record=record)['ok']
    proof=dict(format='ZEC_ROLLBACK_DISPOSITION_RECEIPT_V1',transaction_id='tx',target=str(target),
              rollback_stage=journal['rollback_stage'],target_identity=journal['target_identity'],
              cleanup_status='REMOVED_AFTER_APPROVAL',data_disposition='EXCLUSIVE_DATA_INTEGRATED',
              approval_reference='fixture approval',data_evidence_sha256='a'*64)
    receipt.write_text(json.dumps(proof))
    assert dc.confirm_rollback_disposition(target=target,record=record,receipt=receipt,
                   receipt_sha256=hashlib.sha256(receipt.read_bytes()).hexdigest())['ok']
    assert dc.inspect_rollback_lifecycle(target=target,record=record)['ok']
    assert_protected(trees)


def test_interrupted_removal_requires_review_and_changed_receipt_is_not_replayed(trees,monkeypatch):
    args=approve(trees)
    def interrupted(path):
        (path/'failed-tree/logs/old.csv').unlink()
        raise OSError('fixture interrupted cleanup')
    monkeypatch.setattr(dc.shutil,'rmtree',interrupted)
    # The monkeypatched function needs the same capability flag as the stdlib function.
    interrupted.avoids_symlink_attacks=True
    result=run(trees,**args)
    assert not result['ok'] and result['deletion_started'] and not result['removed']
    assert result['next_required']=='REVIEW_PARTIAL_OR_UNVERIFIED_REMOVAL'
    assert not run(trees,**args)['deletion_started']
    assert_protected(trees)
