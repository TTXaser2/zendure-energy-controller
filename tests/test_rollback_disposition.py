"""Receipt-bound terminal journal transition; no actual product cleanup."""
import hashlib
import json
import shutil

import pytest
from tools import deployment_contract as dc


@pytest.fixture
def completed_restore(tmp_path):
    target = tmp_path / 'opt/zendure-controller'
    target.mkdir(parents=True)
    record = tmp_path / 'state/.zec-deployment-state.json'
    record.parent.mkdir()
    stage = target.parent / '.zec-rollback.hQPbXCr2'
    stage.mkdir()
    (stage / 'failed-tree').mkdir()
    (stage / 'failed-tree/unique.csv').write_text('fixture only')
    for phase in ('PREPARING','PREPARED','TREE_MUTATED','ROLLBACK_IN_PROGRESS',
                  'ROLLBACK_EXTRACTING','ROLLBACK_RENAME_INTENT','ROLLBACK_TARGET_RESCUED',
                  'ROLLBACK_TREE_RESTORED','ROLLBACK_RESTORED'):
        result = dc.record_deployment_phase(record=record, target=target, transaction_id='tx-1',
                    phase=phase, operation='INSTALL', package_sha256='a'*64,
                    stage=str(stage) if phase == 'ROLLBACK_EXTRACTING' else '',
                    verification='ROLLBACK_VERIFIED' if phase == 'ROLLBACK_RESTORED' else '')
        assert result['ok'], result
    journal = json.loads(record.read_text())
    proof = dict(format='ZEC_ROLLBACK_DISPOSITION_RECEIPT_V1', transaction_id='tx-1',
                 target=str(target), rollback_stage=journal['rollback_stage'],
                 target_identity=journal['target_identity'], cleanup_status='REMOVED_AFTER_APPROVAL',
                 data_disposition='EXCLUSIVE_DATA_INTEGRATED', approval_reference='fixture approval',
                 data_evidence_sha256='b'*64)
    receipt = tmp_path / 'approved_receipt.json'
    return target, record, stage, receipt, proof


def confirm(fixture, **updates):
    target, record, stage, receipt, proof = fixture
    receipt.write_text(json.dumps(dict(proof, **updates)))
    receipt.chmod(0o600)
    return dc.confirm_rollback_disposition(target=target, record=record, receipt=receipt,
                                           receipt_sha256=hashlib.sha256(receipt.read_bytes()).hexdigest())


def test_exact_receipt_after_external_cleanup_allows_next_transaction(completed_restore):
    target, record, stage, receipt, proof = completed_restore
    # Fixture simulates a separately authorized cleanup; implementation never deletes.
    shutil.rmtree(stage)
    result = confirm(completed_restore)
    assert result['ok'] and result['phase']=='ROLLBACK_DISPOSITION_CONFIRMED'
    assert result['evidence_authority']=='EXTERNAL_OPERATOR_ATTESTATION'
    assert not result['production_modified'] and not result['deletes_files']
    assert dc.inspect_rollback_lifecycle(target=target, record=record)['ok']
    before = record.read_bytes()
    assert confirm(completed_restore)['already_confirmed']
    assert record.read_bytes() == before
    assert dc.record_deployment_phase(record=record, target=target, transaction_id='tx-2',
              phase='PREPARING', operation='INSTALL', package_sha256='c'*64)['ok']


def test_present_stage_cannot_be_acknowledged_or_deleted(completed_restore):
    target, record, stage, receipt, proof = completed_restore
    before = record.read_bytes()
    assert not confirm(completed_restore)['ok']
    assert (stage/'failed-tree/unique.csv').read_text()=='fixture only'
    assert record.read_bytes()==before


@pytest.mark.parametrize('updates', [dict(transaction_id='wrong'), dict(target_identity=None),
    dict(rollback_stage={'path':'/wrong','inode':1,'device':1}), dict(approval_reference=''),
    dict(data_disposition='UNKNOWN'), dict(data_evidence_sha256='invalid'),
    dict(cleanup_status='PLANNED')])
def test_wrong_or_incomplete_receipt_preserves_hold(completed_restore, updates):
    target, record, stage, receipt, proof = completed_restore
    shutil.rmtree(stage)
    before=record.read_bytes()
    assert not confirm(completed_restore, **updates)['ok']
    assert record.read_bytes()==before
    assert not dc.inspect_rollback_lifecycle(target=target, record=record)['ok']


def test_mismatched_hash_rejected(completed_restore):
    target, record, stage, receipt, proof = completed_restore
    shutil.rmtree(stage)
    receipt.write_text(json.dumps(proof)); receipt.chmod(0o600)
    assert not dc.confirm_rollback_disposition(target=target, record=record, receipt=receipt,
                                               receipt_sha256='0'*64)['ok']


def test_unverified_interruption_cannot_be_confirmed(completed_restore):
    target, record, stage, receipt, proof = completed_restore
    shutil.rmtree(stage)
    journal=json.loads(record.read_text())
    journal['phase']='ROLLBACK_TARGET_RESCUED';journal['verification']=''
    record.write_text(json.dumps(journal))
    assert not confirm(completed_restore)['ok']
    assert not dc.inspect_rollback_lifecycle(target=target,record=record)['ok']


def test_target_replacement_and_stage_reappearance_block(completed_restore):
    target, record, stage, receipt, proof = completed_restore
    shutil.rmtree(stage)
    assert confirm(completed_restore)['ok']
    stage.mkdir()
    assert not dc.inspect_rollback_lifecycle(target=target,record=record)['ok']
    stage.rmdir()
    target.rename(target.with_name('previous-target'))
    target.mkdir()
    assert not dc.inspect_rollback_lifecycle(target=target,record=record)['ok']


def test_direct_phase_api_cannot_bypass_receipt(completed_restore):
    target, record, stage, receipt, proof = completed_restore
    assert not dc.record_deployment_phase(record=record,target=target,transaction_id='tx-1',
               phase='ROLLBACK_DISPOSITION_CONFIRMED',operation='INSTALL')['ok']
