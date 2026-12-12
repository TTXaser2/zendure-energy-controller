#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""REL-001: independent delivered-version register and exact installer identity.

This read-only gate must precede private installer delivery and public publication.
It neither grants release approval nor writes the register. A new accepted identity
must be recorded externally and independently reread before delivery; a retry uses
that record without changing it. The caller must pin the authoritative *current*
register SHA, not derive an expected hash from the input it is checking.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import stat
import tempfile
import zipfile

try:
    from . import package_composition as composition
    from . import verify_regular_field_release as field
    from .deployment_contract import verify_source_manifest
except ImportError:  # direct CLI from tools/
    import package_composition as composition
    import verify_regular_field_release as field
    from deployment_contract import verify_source_manifest

SCHEMA = 'ZEC_DELIVERY_IDENTITY_REGISTER_V1'
MAX_REGISTER_BYTES = 1024 * 1024
MAX_PACKAGE_BYTES = 1024 * 1024 * 1024
MAX_MEMBERS = 100000
SHA = re.compile(r'[0-9a-f]{64}\Z')
VERSION = re.compile(r'(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\Z')


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def version_tuple(version):
    require(isinstance(version, str) and len(version) <= 64 and VERSION.fullmatch(version), 'VERSION_INVALID')
    return tuple(map(int, version.split('.')))


def unique_object(pairs):
    obj = {}
    for key, value in pairs:
        require(key not in obj, 'DUPLICATE_JSON_KEY')
        obj[key] = value
    return obj


def validate_record(record):
    require(isinstance(record, dict) and set(record) == {'version', 'build_id', 'installer_sha256', 'installer_bytes', 'external_contract_sha256'}, 'RECORD_SCHEMA_INVALID')
    version = record['version']
    version_tuple(version)
    require(isinstance(record['build_id'], str) and re.fullmatch('v' + re.escape(version) + r'-[0-9]{8}', record['build_id']), 'BUILD_ID_INVALID')
    require(all(isinstance(record[key], str) and SHA.fullmatch(record[key]) for key in ('installer_sha256', 'external_contract_sha256')), 'RECORD_SHA_INVALID')
    require(type(record['installer_bytes']) is int and 0 < record['installer_bytes'] <= MAX_PACKAGE_BYTES, 'RECORD_SIZE_INVALID')
    return record


def load_register(path, expected_sha256):
    path = Path(path)
    require(isinstance(expected_sha256, str) and SHA.fullmatch(expected_sha256), 'REGISTER_PIN_REQUIRED')
    require(stat.S_ISREG(path.lstat().st_mode), 'REGISTER_NOT_REGULAR')
    with path.open('rb') as f:
        raw = f.read(MAX_REGISTER_BYTES + 1)
    require(len(raw) <= MAX_REGISTER_BYTES and hashlib.sha256(raw).hexdigest() == expected_sha256, 'REGISTER_SHA256_MISMATCH')
    register = json.loads(raw.decode('utf-8'), object_pairs_hook=unique_object)
    require(isinstance(register, dict) and set(register) == {'schema', 'records'} and register['schema'] == SCHEMA, 'REGISTER_SCHEMA_INVALID')
    records = register['records']
    require(isinstance(records, list) and bool(records), 'REGISTER_EMPTY_OR_INVALID')
    for record in records:
        validate_record(record)
    versions = [version_tuple(r['version']) for r in records]
    require(versions == sorted(set(versions)), 'REGISTER_NONMONOTONIC_OR_DUPLICATE')
    return register


def compare_identity(register, record, *, intent):
    """No alternate build or differing ZIP/contract under an allocated version."""
    validate_record(record)
    require(intent in ('new', 'retry'), 'DELIVERY_INTENT_INVALID')
    for old in register['records']:
        if old['version'] == record['version']:
            require(old == record, 'VERSION_ALREADY_ALLOCATED_DIFFERENT_BYTES_OR_BUILD')
            require(intent == 'retry', 'ALLOCATED_VERSION_REQUIRES_EXACT_RETRY')
            return 'EXACT_RETRY'
    require(intent == 'new', 'RETRY_IDENTITY_NOT_REGISTERED')
    require(version_tuple(record['version']) > version_tuple(register['records'][-1]['version']), 'VERSION_NOT_ABOVE_LAST_DELIVERED')
    return 'NEW_IDENTITY'


def _extract_verified_shape(archive, root, version):
    """Bounded private temp extraction; no execution of package code."""
    prefix = 'zendure_controller_v' + version.replace('.', '_') + '/'
    with zipfile.ZipFile(archive) as z:
        entries = z.infolist()
        require(0 < len(entries) <= MAX_MEMBERS, 'PACKAGE_MEMBER_COUNT_INVALID')
        require(sum(i.file_size for i in entries) <= MAX_PACKAGE_BYTES, 'PACKAGE_EXPANSION_LIMIT')
        names = [i.filename for i in entries]
        composition.check_paths(names)
        for i in entries:
            mode = i.external_attr >> 16
            require(i.filename.startswith(prefix) and not i.is_dir() and stat.S_ISREG(mode) and not mode & 0o7000 and not i.flag_bits & 1, 'PACKAGE_NONREGULAR_OR_WRONG_ROOT')
            dest = root / i.filename[len(prefix):]
            dest.parent.mkdir(parents=True, exist_ok=True)
            with z.open(i) as src, dest.open('xb') as dst:
                shutil.copyfileobj(src, dst, length=1024 * 1024)
            dest.chmod(stat.S_IMODE(mode))


def verify_delivery(*, archive, contract_path, contract_sha256, register_path,
                    register_sha256, version, build_id, intent):
    """Check real package SHA, full manifest, existing field identity contract,
    and exact externally pinned register. Never mutates input or allocates version.
    """
    result = {'gate': 'FAIL', 'scope': 'DELIVERY_IDENTITY_ONLY', 'delivery_authorized': False,
              'release_gate': 'NOT_EVALUATED', 'errors': []}
    try:
        register = load_register(register_path, register_sha256)
        archive = Path(archive)
        require(stat.S_ISREG(archive.lstat().st_mode), 'PACKAGE_NOT_REGULAR')
        size = archive.stat().st_size
        require(0 < size <= MAX_PACKAGE_BYTES, 'PACKAGE_SIZE_INVALID')
        sha = composition.file_sha(archive)
        record = validate_record({'version': version, 'build_id': build_id, 'installer_sha256': sha,
            'installer_bytes': size, 'external_contract_sha256': contract_sha256})
        require(archive.name == 'zendure_controller_v' + version.replace('.', '_') + '.zip', 'PACKAGE_NAME_INVALID')
        decision = compare_identity(register, record, intent=intent)
        with tempfile.TemporaryDirectory(prefix='zec-delivery-identity-') as td:
            root = Path(td)
            contract = field.load_external_release_contract(Path(contract_path), expected_sha256=contract_sha256,
                                                           version=version, build_id=build_id, root=root)
            require(contract['package_sha256'] == sha, 'PACKAGE_CONTRACT_SHA256_MISMATCH')
            require(version_tuple(contract['source_version']) < version_tuple(version), 'PACKAGE_SOURCE_VERSION_NOT_OLDER')
            _extract_verified_shape(archive, root, version)
            manifest = verify_source_manifest(root=root, manifest_name=contract['manifest'], require_complete=True)
            require(manifest['ok'], 'PACKAGE_FULL_MANIFEST_MISMATCH')
            verified = field.audit(root, version=version, build_id=build_id,
                                   external_contract=Path(contract_path), external_contract_sha256=contract_sha256)
            require(verified['gate'] == 'ELIGIBLE_FOR_FIELD_TEST', 'PACKAGE_RELEASE_IDENTITY_CONTRACT_FAIL')
            require(composition.file_sha(archive) == sha and archive.stat().st_size == size, 'PACKAGE_CHANGED_DURING_CHECK')
        result.update(gate='PASS', decision=decision, record=record, register_sha256=register_sha256,
                      verified_manifest_entries=verified['verified_manifest_entries'],
                      register_update_required=decision == 'NEW_IDENTITY',
                      proposed_register={'schema': SCHEMA, 'records': register['records'] + [record]}
                          if decision == 'NEW_IDENTITY' else None)
    except (OSError, ValueError, UnicodeError, TypeError, KeyError, RuntimeError, zipfile.BadZipFile) as exc:
        result['errors'].append(str(exc))
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('archive', 'contract-path', 'contract-sha256', 'register-path', 'register-sha256', 'version', 'build-id'):
        p.add_argument('--' + name, required=True)
    p.add_argument('--intent', choices=('new', 'retry'), required=True)
    result = verify_delivery(**vars(p.parse_args()))
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result['gate'] == 'PASS' else 1


if __name__ == '__main__':
    raise SystemExit(main())
