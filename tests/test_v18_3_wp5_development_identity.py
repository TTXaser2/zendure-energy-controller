"""Current release identity and installer stage; negative cases are isolated fixtures."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest
from tools.release_notes_contract import installer_contract
from tools.verify_release_identity_readiness import python_identity, check

ROOT = Path(__file__).resolve().parents[1]
# Test expectation is maintained independently of version.py and installer bytes.
EXPECTED = json.loads((ROOT / 'tests/fixtures/current_release_qa_expectation.json').read_text())

def identity_expectations():
    return dict(version=EXPECTED['version'], build_id=EXPECTED['build_id'],
                source_version=EXPECTED['update_source_version'], source_build_id=EXPECTED['update_source_build_id'])

def test_candidate_identity_and_hold():
    app = python_identity(ROOT)
    assert app == {'APP_VERSION': EXPECTED['version'], 'APP_VERSION_LABEL': EXPECTED['label'],
                   'APP_BUILD_ID': EXPECTED['build_id']}
    source = (ROOT / 'tools/install_zendure_controller.sh').read_text()
    c = installer_contract(source)
    assert c['EXPECTED_SOURCE_VERSION'] == EXPECTED['update_source_version']
    assert c['EXPECTED_SOURCE_BUILD_ID'] == EXPECTED['update_source_build_id']
    assert c['EXPECTED_TARGET_VERSION'] == EXPECTED['version']
    assert c['EXPECTED_TARGET_BUILD_ID'] == EXPECTED['build_id']
    assert 'validation/' + EXPECTED['label'].replace('.', '_') + '_BUILD_EVIDENCE.json' in source
    stage = EXPECTED['stage']
    assert stage in ('HELD', 'FINAL')
    if stage == 'HELD':
        assert EXPECTED['hold_key'] + '=1\n' in source
        # Only execute this nonmutating early-exit contract while the guard is explicitly held.
        for flags in ([], ['--fresh-install'], ['--preflight-only']):
            result = subprocess.run(['bash', str(ROOT/'tools/install_zendure_controller.sh'), c['EXPECTED_VERSION_ARG'], *flags], capture_output=True, timeout=5)
            assert result.returncode == 78 and b'RELEASE_HOLD' in result.stderr
    else:
        assert EXPECTED['hold_key'] + '=0\n' in source
        result = check(ROOT, **identity_expectations())
        assert result['gate'] == 'PASS', result['errors']
        assert result['installable'] is False  # consistency alone is not release or field acceptance

def identity_fixture(tmp_path):
    for rel in ('version.py', 'tools/install_zendure_controller.sh'):
        dest = tmp_path / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT/rel, dest)
    return tmp_path

def test_candidate_has_no_final_release_evidence(tmp_path):
    # Negative test remains valid even after a legitimate final build exists.
    root = identity_fixture(tmp_path)
    result = check(root, **identity_expectations())
    assert result['gate'] == 'FAIL' and result['installable'] is False
    assert {'SOURCE_MANIFEST_MISSING', 'BUILD_EVIDENCE_MISSING'} <= set(result['errors'])
    assert not any(e.startswith(('RUNTIME_IDENTITY_MISMATCH', 'INSTALLER_IDENTITY_MISMATCH')) for e in result['errors'])

@pytest.mark.parametrize('fault,expected_error', [
    ('runtime_version', 'RUNTIME_IDENTITY_MISMATCH:APP_VERSION'),
    ('runtime_build', 'RUNTIME_IDENTITY_MISMATCH:APP_BUILD_ID'),
    ('installer_target', 'INSTALLER_IDENTITY_MISMATCH:EXPECTED_TARGET_VERSION'),
    ('installer_source', 'INSTALLER_IDENTITY_MISMATCH:EXPECTED_SOURCE_VERSION'),
])
def test_identity_drift_is_rejected(tmp_path, fault, expected_error):
    root = identity_fixture(tmp_path)
    if fault.startswith('runtime_'):
        p = root/'version.py'
        key, old, new = ('APP_VERSION', EXPECTED['version'], '99.0.0') if fault == 'runtime_version' else ('APP_BUILD_ID', EXPECTED['build_id'], 'v99.0.0-20990101')
    else:
        p = root/'tools/install_zendure_controller.sh'
        key, old, new = ('EXPECTED_TARGET_VERSION', EXPECTED['version'], '99.0.0') if fault == 'installer_target' else ('EXPECTED_SOURCE_VERSION', EXPECTED['update_source_version'], '99.0.0')
    content = p.read_text()
    # Python identity uses spaces; shell assignments do not.
    sep = ' = ' if fault.startswith('runtime_') else '='
    token = f'{key}{sep}"{old}"'
    assert token in content
    p.write_text(content.replace(token, f'{key}{sep}"{new}"', 1))
    result = check(root, **identity_expectations())
    assert result['gate'] == 'FAIL' and not result['installable']
    assert expected_error in result['errors']


def test_current_manifest_and_build_proof_paths():
    source = (ROOT / 'tools/install_zendure_controller.sh').read_text()
    current_tag = EXPECTED['label'].replace('.', '_')
    assert f'SOURCE_MANIFEST="{current_tag}_SOURCE_MANIFEST.sha256"' in source
    assert f'validation/{current_tag}_BUILD_EVIDENCE.json' in source
    assert 'verify_build_evidence_at "$STAGED_ROOT"' in source
    assert 'verify_manifest_at "$STAGED_ROOT"' in source
    previous_tag = 'V' + EXPECTED['update_source_version'].replace('.', '_')
    assert f'validation/{previous_tag}_BUILD_EVIDENCE.json' not in source
    assert f'{previous_tag}_SOURCE_MANIFEST.sha256' not in source


def test_current_installer_hold_and_wrong_version_are_nonmutating(tmp_path):
    import os
    installer = ROOT / 'tools/install_zendure_controller.sh'
    updater = ROOT / 'tools/update_zendure_controller.sh'
    source = installer.read_text()
    version_arg = 'v' + EXPECTED['version'].replace('.', '_')
    assert installer_contract(source)['EXPECTED_VERSION_ARG'] == version_arg
    env = os.environ.copy()
    env.pop('BASH_ENV', None)
    env.update(HOME=str(tmp_path), DOWNLOAD_DIR=str(tmp_path),
               PYTHONDONTWRITEBYTECODE='1')
    env[EXPECTED['hold_key']] = '0'  # no external bypass of the development hold
    commands = [(installer, ['v0_0_0'], 2), (updater, ['v0_0_0'], 2)]
    if EXPECTED['stage'] == 'HELD':
        guard = source.index(EXPECTED['hold_key'] + '=1\n')
        exit78 = source.index('exit 78', guard)
        assert source.index('shift || true') < guard < exit78 < source.index('STAMP="$(date')
        assert source.index('mkdir -p "$DOWNLOAD_DIR"') > exit78
        assert f'if [ "${EXPECTED["hold_key"]}" -eq 1 ]' in source
        commands += [(installer, [version_arg, *flags], 78) for flags in
                     ([], ['--preflight-only'], ['--fresh-install'],
                      ['--web-port', '8181'], ['--help'])]
        commands.append((updater, [version_arg], 78))
    for script, args, code in commands:
        result = subprocess.run(['bash', str(script), *args], cwd=tmp_path,
                                env=env, capture_output=True, timeout=8)
        assert result.returncode == code, (script.name, args, result.stderr)
        if code == 78:
            assert b'RELEASE_HOLD' in result.stderr
    assert not list(tmp_path.iterdir())


def test_current_release_document_identity_and_stage():
    result = check(ROOT, **identity_expectations())
    # These are independent candidate identity and document obligations. The
    # final manifest/build evidence remain independently required at freeze.
    permitted = {'SOURCE_MANIFEST_MISSING', 'BUILD_EVIDENCE_MISSING'}
    proof_path = ROOT / ('validation/' + EXPECTED['label'].replace('.', '_') + '_BUILD_EVIDENCE.json')
    if EXPECTED['stage'] == 'HELD' and proof_path.is_file():
        proof = json.loads(proof_path.read_text())
        if proof.get('status') == 'PENDING':
            # A correction build may retain an explicit pending proof in staging.
            # It must never pass the release verifier until real QA is bound.
            assert proof['release'] == {k: EXPECTED[k] for k in ('version', 'label', 'build_id')}
            assert result['gate'] == 'FAIL'
            permitted.update('BUILD_EVIDENCE_CONTRACT_FAIL:BUILD_EVIDENCE_' + suffix for suffix in (
                'STATUS_NOT_PASS', 'TEST_FILE_COUNT_INVALID', 'FULL_REGRESSION_STATUS_NOT_PASS',
                'FULL_REGRESSION_TESTS_INVALID', 'FULL_REGRESSION_SUBTESTS_INVALID',
                'RESOURCEWARNING_REGRESSION_STATUS_NOT_PASS', 'RESOURCEWARNING_REGRESSION_TESTS_INVALID',
                'RESOURCEWARNING_REGRESSION_SUBTESTS_INVALID', 'RESOURCEWARNING_MODE_MISMATCH'))
    assert not [e for e in result['errors'] if e not in permitted], result
    assert result['installable'] is False
    tag = EXPECTED['label'].replace('.', '_')
    guide = (ROOT / f'README_INSTALLATION_{tag}.md').read_text()
    asbuilt = (ROOT / f'docs/architecture/ZEC_{tag}_As_Built.md').read_text()
    assert EXPECTED['build_id'] in guide and EXPECTED['build_id'] in asbuilt
    if EXPECTED['stage'] == 'HELD':
        assert 'RELEASE_HOLD' in guide
    else:
        assert result['gate'] == 'PASS'


def test_current_local_chartjs_vendor():
    from tools.verify_v18_2_0_chartjs_vendor import audit
    assert audit(ROOT)['gate'] == 'PASS'


def test_installer_success_after_verification_and_bash_syntax():
    installer = ROOT / 'tools/install_zendure_controller.sh'
    source = installer.read_text()
    success = source.index('echo "V${EXPECTED_TARGET_VERSION} erfolgreich installiert."')
    assert source.index('verify_build_evidence_at "$STAGED_ROOT"') < success
    assert source.index('verify_manifest_at "$STAGED_ROOT"') < success
    assert subprocess.run(['bash', '-n', str(installer)], capture_output=True, timeout=5).returncode == 0


def test_stale_uml_identity_cannot_pass(tmp_path):
    root = identity_fixture(tmp_path)
    target = root / 'docs/architecture/uml/manifest.json'
    target.parent.mkdir(parents=True)
    data = json.loads((ROOT / 'docs/architecture/uml/manifest.json').read_text())
    data['release'] = 'V' + EXPECTED['update_source_version']
    data['build_id'] = EXPECTED['update_source_build_id']
    target.write_text(json.dumps(data))
    result = check(root, **identity_expectations())
    assert result['gate'] == 'FAIL' and not result['installable']
    assert 'UML_RELEASE_IDENTITY_MISMATCH' in result['errors']
