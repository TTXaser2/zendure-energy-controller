# SPDX-License-Identifier: AGPL-3.0-or-later
"""Current release identity/manifest contracts, with isolated synthetic proof.
No historical development archive or physical/installation PASS is an input.
"""
import hashlib
import json
from pathlib import Path
import shutil
import stat
import subprocess
import sys

import pytest
from tools import deployment_contract as dc
from tools.verify_release_identity_readiness import check
from tests.test_v18_3_wp5_development_identity import EXPECTED, identity_expectations, identity_fixture

ROOT = Path(__file__).resolve().parents[1]
TAG = EXPECTED['label'].replace('.', '_')
MANIFEST = TAG + '_SOURCE_MANIFEST.sha256'
EVIDENCE = 'validation/' + TAG + '_BUILD_EVIDENCE.json'


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def audit(root, **overrides):
    return check(root, **dict(identity_expectations(), **overrides))


def snapshot(root):
    return {p.relative_to(root).as_posix(): (digest(p), stat.S_IMODE(p.stat().st_mode))
            for p in root.rglob('*') if p.is_file()}


def proof():
    # Synthetic format fixture, not actual release QA evidence.
    return {'format': 'ZEC_BUILD_EVIDENCE_V1', 'status': 'PASS',
            'release': {k: EXPECTED[k] for k in ('version', 'label', 'build_id')},
            'test_file_count': 2,
            'full_regression': {'status': 'PASS', 'tests': 3, 'subtests': 1},
            'resourcewarning_regression': {'status': 'PASS', 'tests': 3, 'subtests': 1,
                                            'warnings_mode': 'error::ResourceWarning'}}


def write_proof(root, payload):
    p = root / EVIDENCE
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(payload))


@pytest.fixture
def candidate(tmp_path):
    root = identity_fixture(tmp_path)
    for name in ('README.md', 'README_INSTALLATION.md', 'docs/INDEX.md',
                 f'README_INSTALLATION_{TAG}.md',
                 f'docs/architecture/ZEC_{TAG}_As_Built.md',
                 *(f'docs/releases/v{EXPECTED["version"]}/{prefix}_{TAG}.md'
                   for prefix in ('RELEASE_INFO', 'TECHNICAL_NOTES', 'BUILD_VALIDATION')),
                 'docs/ZEC_Technisches_Datenblatt.release.json',
                 'docs/ZEC_Technisches_Datenblatt.pdf', 'docs/ZEC_Technisches_Datenblatt.docx',
                 'docs/architecture/uml/manifest.json', 'tools/regular_field_acceptance.py'):
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / name, target)
    write_proof(root, proof())
    assert dc.build_source_manifest(root=root, manifest_name=MANIFEST)['ok']
    return root


def test_complete_synthetic_identity_is_not_installation_approval(candidate):
    before = snapshot(candidate)
    out = audit(candidate)
    assert out['gate'] == 'PASS', out['errors']
    assert out['scope'] == 'RELEASE_IDENTITY_CONSISTENCY_ONLY' and out['installable'] is False
    assert snapshot(candidate) == before


@pytest.mark.parametrize('fault,reason', [
    ('blocked', 'BUILD_EVIDENCE_STATUS_NOT_PASS'),
    ('zero_files', 'BUILD_EVIDENCE_TEST_FILE_COUNT_INVALID'),
    ('test_count', 'BUILD_EVIDENCE_TEST_COUNT_MISMATCH'),
    ('subtest_count', 'BUILD_EVIDENCE_SUBTEST_COUNT_MISMATCH'),
    ('warning_mode', 'BUILD_EVIDENCE_RESOURCEWARNING_MODE_MISMATCH'),
    ('wrong_build', 'BUILD_EVIDENCE_RELEASE_BUILD_ID_MISMATCH'),
    ('strict_failed', 'BUILD_EVIDENCE_RESOURCEWARNING_REGRESSION_STATUS_NOT_PASS'),
])
def test_bad_current_build_proof_rejected(candidate, fault, reason):
    data = proof()
    if fault == 'blocked': data['status'] = 'BLOCKED'
    elif fault == 'zero_files': data['test_file_count'] = 0
    elif fault == 'test_count': data['resourcewarning_regression']['tests'] += 1
    elif fault == 'subtest_count': data['resourcewarning_regression']['subtests'] += 1
    elif fault == 'warning_mode': data['resourcewarning_regression']['warnings_mode'] = 'default'
    elif fault == 'wrong_build': data['release']['build_id'] = EXPECTED['update_source_build_id']
    elif fault == 'strict_failed': data['resourcewarning_regression']['status'] = 'FAIL'
    write_proof(candidate, data)
    out = audit(candidate)
    assert out['gate'] == 'FAIL' and out['installable'] is False
    assert 'BUILD_EVIDENCE_CONTRACT_FAIL:' + reason in out['errors']


def test_manifest_detects_current_controller_mutation(tmp_path):
    target = tmp_path / 'controller_logic.py'
    shutil.copy2(ROOT / target.name, target)
    assert dc.build_source_manifest(root=tmp_path, manifest_name=MANIFEST)['ok']
    target.write_bytes(target.read_bytes() + b'\n# synthetic unauthorized mutation\n')
    assert not dc.verify_source_manifest(root=tmp_path, manifest_name=MANIFEST)['ok']


def test_missing_current_release_document_fails_closed(candidate):
    rel = f'docs/releases/v{EXPECTED["version"]}/BUILD_VALIDATION_{TAG}.md'
    (candidate / rel).unlink()
    result = audit(candidate)
    assert result['gate'] == 'FAIL' and not result['installable']
    assert 'RELEASE_DOCUMENT_MISSING:' + rel in result['errors']


def test_pending_manual_review_blocks_identity(candidate):
    p = candidate/'docs/architecture/uml/manifest.json'
    data = json.loads(p.read_text())
    data['review_gate'] = 'PENDING'
    p.write_text(json.dumps(data))
    out = audit(candidate)
    assert out['gate'] == 'FAIL' and not out['installable']
    assert 'UML_MANUAL_REVIEW_PENDING' in out['errors']


def test_inconsistent_candidate_or_source_identity_rejected(candidate):
    out = audit(candidate, build_id=EXPECTED['update_source_build_id'])
    assert {'CANDIDATE_BUILD_INVALID', 'RELEASE_IDENTITY_NOT_NEW'} <= set(out['errors'])
    assert out['gate'] == 'FAIL' and not out['installable']


def test_absent_inputs_not_inferred(tmp_path):
    shutil.copy2(ROOT/'version.py', tmp_path/'version.py')
    out = audit(tmp_path)
    assert out['gate'] == 'FAIL' and not out['installable']
    assert {'INSTALLER_IDENTITY_UNREADABLE:FileNotFoundError', 'SOURCE_MANIFEST_MISSING',
            'BUILD_EVIDENCE_MISSING', 'DATASHEET_RELEASE_METADATA_MISSING',
            'UML_MANIFEST_MISSING'} <= set(out['errors'])


def test_readonly_cli_reports_failure_as_json(tmp_path):
    root = identity_fixture(tmp_path)
    before = snapshot(root)
    a = identity_expectations()
    result = subprocess.run([sys.executable, str(ROOT/'tools/verify_release_identity_readiness.py'),
                              '--root', str(root), '--candidate-version', a['version'],
                              '--candidate-build', a['build_id'], '--source-version', a['source_version'],
                              '--source-build', a['source_build_id'], '--json'],
                             capture_output=True, text=True, timeout=10)
    assert result.returncode == 1
    out = json.loads(result.stdout)
    assert out['gate'] == 'FAIL' and not out['installable']
    assert 'SOURCE_MANIFEST_MISSING' in out['errors']
    assert snapshot(root) == before
