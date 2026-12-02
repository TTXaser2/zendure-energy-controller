"""A1: current immutable release proof, separate from runtime field effects."""
import hashlib
import json
from pathlib import Path

import pytest

from tools import verify_regular_field_release as gate
from tools import v18_2_field_acceptance as field

VERSION, BUILD = '18.2.0', 'v18.2.0-20261112'
MANIFEST = 'V18_2_0_SOURCE_MANIFEST.sha256'
EVIDENCE = 'validation/V18_2_0_BUILD_EVIDENCE.json'


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def check(root, version=VERSION, build_id=BUILD):
    return gate.audit(root, version=version, build_id=build_id)


def reasons(result):
    return {entry['reason'] for entry in result['readiness_errors']}


@pytest.fixture
def released(tmp_path, monkeypatch):
    """Synthetic immutable release with an independently supplied trust anchor."""
    root = tmp_path / 'release'
    (root / 'tools').mkdir(parents=True)
    (root / 'validation').mkdir()
    (root / 'version.py').write_text(f'APP_VERSION = "{VERSION}"\nAPP_VERSION_LABEL = "V{VERSION}"\nAPP_BUILD_ID = "{BUILD}"\n')
    (root / 'tools/install_zendure_controller.sh').write_text(
        'ZEC_V18_2_0_RC1_RELEASE_HOLD=0\n'
        f'EXPECTED_TARGET_VERSION="{VERSION}"\nEXPECTED_TARGET_BUILD_ID="{BUILD}"\n'
        'EXPECTED_SOURCE_VERSION="18.1.1"\nEXPECTED_SOURCE_BUILD_ID="v18.1.1-20261107"\n'
        f'SOURCE_MANIFEST="{MANIFEST}"\n')
    suite = {'status': 'PASS', 'tests': 1, 'subtests': 0}
    (root / EVIDENCE).write_text(json.dumps({
        'format': 'ZEC_BUILD_EVIDENCE_V1', 'release': {'version': VERSION, 'label': 'V'+VERSION, 'build_id': BUILD},
        'status': 'PASS', 'test_file_count': 1, 'full_regression': suite,
        'resourcewarning_regression': {**suite, 'warnings_mode': 'error::ResourceWarning'},
    }))
    (root / 'README.md').write_text('Actual current release documentation; no RC1 document assumption.')
    files = sorted(p for p in root.rglob('*') if p.is_file())
    (root / MANIFEST).write_text(''.join(f'{digest(p)}  ./{p.relative_to(root).as_posix()}\n' for p in files))
    contract = {**gate.RELEASE_CONTRACTS[(VERSION, BUILD)], 'manifest_sha256': digest(root / MANIFEST), 'entry_count': len(files)}
    monkeypatch.setitem(gate.RELEASE_CONTRACTS, (VERSION, BUILD), contract)
    return root


def test_regular_release_and_runtime_data_are_separate(released):
    (released / 'config.json').write_text('synthetic runtime config, deliberately not read')
    (released / 'zec_measurements.sqlite3').write_bytes(b'synthetic runtime database')
    (released / '__pycache__').mkdir()
    (released / '__pycache__/version.pyc').write_bytes(b'synthetic cache')
    result = check(released)
    assert result['gate'] == 'ELIGIBLE_FOR_FIELD_TEST'
    assert result['verified_manifest_entries'] == 4
    assert result['physical_care_effect'] == 'NOT_EVALUABLE'
    assert result['installable'] is None
    assert result['commands'] == result['mutations'] == 0


@pytest.mark.parametrize('file', ['README.md', EVIDENCE, 'version.py', 'tools/install_zendure_controller.sh'])
def test_missing_required_manifest_file_fails_closed(released, file):
    (released / file).unlink()
    assert check(released)['gate'] == 'RELEASE_HOLD'


def test_self_rehashed_manifest_cannot_override_trust(released):
    (released / 'README.md').write_text('tampered')
    old = (released / MANIFEST).read_text().splitlines()
    (released / MANIFEST).write_text('\n'.join(digest(released / 'README.md')+'  ./README.md' if line.endswith('./README.md') else line for line in old)+'\n')
    result = check(released)
    assert result['gate'] == 'RELEASE_HOLD'
    assert 'TRUSTED_MANIFEST_SHA256_MISMATCH' in reasons(result)


def test_installer_hold_and_wrong_identity(released):
    p = released / 'tools/install_zendure_controller.sh'
    p.write_text(p.read_text().replace('RELEASE_HOLD=0', 'RELEASE_HOLD=1'))
    (released / 'version.py').write_text('APP_VERSION = "18.3.0"\n')
    result = check(released)
    assert result['gate'] == 'RELEASE_HOLD'
    assert result['installer_release_hold'] is True
    assert 'RELEASE_IDENTITY_MISMATCH' in reasons(result)
    assert 'SHA256_MISMATCH' in reasons(result)


def test_unreleased_identity_cannot_pass(released):
    for version, build in ((VERSION, 'v18.2.0-20261111-rc1'), ('18.3.0', 'v18.3.0-development')):
        result = check(released, version, build)
        assert result['gate'] == 'RELEASE_HOLD'
        assert 'UNSUPPORTED_OR_UNRELEASED_BUILD_CONTRACT' in reasons(result)


def test_symlinked_manifest_ancestor_is_rejected(released):
    p = released / 'validation'
    moved = released.parent / 'outside'
    p.rename(moved)
    p.symlink_to(moved, target_is_directory=True)
    result = check(released)
    assert result['gate'] == 'RELEASE_HOLD'
    assert 'MANIFEST_PATH_SYMLINK' in reasons(result)


def test_field_runner_delegates_to_regular_gate(released, monkeypatch):
    monkeypatch.setattr(field, 'ROOT', released)
    checks = []
    field._append_release_gate(checks)
    assert checks[0]['status'] == 'PASS'
    (released / 'README.md').write_text('changed')
    checks = []
    field._append_release_gate(checks)
    assert checks[0]['status'] == 'FAIL'
    assert checks[0]['detail'] == 'RELEASE_HOLD'
