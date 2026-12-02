#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Read-only verification of immutable, released ZEC bytes on a running installation.

The release-package gate remains separate: it requires an exact clean tree.
Runtime config, databases, logs and caches are not release manifest entries.
Do not treat this verification as physical or general field acceptance.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import stat
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.deployment_contract import (  # noqa: E402
    _read_source_manifest, read_identity, verify_build_evidence,
    verify_source_manifest,
)

# Independent CP58 / published V18.2.0 release anchor.  A manifest hash
# must not be obtained from the manifest being checked or from runtime health.
# V18.3.0 has no approved release contract yet; WP5 must establish its own
# independently distributed manifest anchor and actual final release gate.
RELEASE_CONTRACTS = {
    ("18.2.0", "v18.2.0-20261112"): {
        "manifest": "V18_2_0_SOURCE_MANIFEST.sha256",
        "manifest_sha256": "74a80473ca2592226f18bdc0ce895e03711ca679c17b6ffa101a0cae49431105",
        "entry_count": 1706,
        "evidence": "validation/V18_2_0_BUILD_EVIDENCE.json",
        "hold_key": "ZEC_V18_2_0_RC1_RELEASE_HOLD",
        "source_version": "18.1.1",
        "source_build_id": "v18.1.1-20261107",
        "package_sha256": "a6c4d54301759cceffc0e0a82d932ef75d231a6a53d5f539d0340b47b394fa9d",
    },
}


def _unique_json_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("DUPLICATE_RELEASE_CONTRACT_KEY")
        result[key] = value
    return result


def load_external_release_contract(path: Path, *, expected_sha256: str,
                                   version: str, build_id: str, root: Path) -> dict:
    """Load independently distributed, exact-release identity, not target self-trust.

    The expected SHA256 is supplied from the externally secured release record.
    A matching hash establishes byte identity, not user authorization or field PASS.
    The contract must live outside the installed tree and outside the installer ZIP.
    """
    match = re.fullmatch(r'(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)', version)
    if not match or tuple(map(int, match.groups())) < (18, 3, 0):
        raise ValueError('EXTERNAL_RELEASE_VERSION_UNSUPPORTED')
    if not re.fullmatch(r'v' + re.escape(version) + r'-[0-9]{8}', build_id):
        raise ValueError('EXTERNAL_RELEASE_BUILD_INVALID')
    if not isinstance(expected_sha256, str) or not re.fullmatch(r'[0-9a-f]{64}', expected_sha256):
        raise ValueError('EXTERNAL_RELEASE_SHA256_REQUIRED')
    path = Path(path)
    if not stat.S_ISREG(path.lstat().st_mode) or path.resolve().is_relative_to(Path(root).resolve()):
        raise ValueError('EXTERNAL_RELEASE_CONTRACT_NOT_INDEPENDENT')
    with path.open('rb') as handle:
        raw = handle.read(16385)
    if len(raw) > 16384 or hashlib.sha256(raw).hexdigest() != expected_sha256:
        raise ValueError('EXTERNAL_RELEASE_CONTRACT_SHA256_MISMATCH')
    data = json.loads(raw.decode('utf-8'), object_pairs_hook=_unique_json_object)
    if not isinstance(data, dict) or set(data) != {'schema', 'version', 'build_id', 'contract'} or data['schema'] != 'ZEC_EXTERNAL_RELEASE_CONTRACT_V1' or data['version'] != version or data['build_id'] != build_id:
        raise ValueError('EXTERNAL_RELEASE_CONTRACT_IDENTITY_MISMATCH')
    contract = data['contract']
    if not isinstance(contract, dict) or set(contract) != {'manifest', 'manifest_sha256', 'entry_count', 'evidence', 'hold_key', 'source_version', 'source_build_id', 'package_sha256'}:
        raise ValueError('EXTERNAL_RELEASE_CONTRACT_SCHEMA')
    upper = 'V' + version.replace('.', '_')
    if (contract['manifest'] != upper + '_SOURCE_MANIFEST.sha256'
            or contract['evidence'] != 'validation/' + upper + '_BUILD_EVIDENCE.json'
            or contract['hold_key'] != 'ZEC_' + upper + '_RELEASE_HOLD'):
        raise ValueError('EXTERNAL_RELEASE_CONTRACT_PATH_OR_GUARD_INVALID')
    if any(not isinstance(contract[k], str) or not re.fullmatch(r'[0-9a-f]{64}', contract[k]) for k in ('manifest_sha256', 'package_sha256')):
        raise ValueError('EXTERNAL_RELEASE_CONTRACT_HASH_INVALID')
    if type(contract['entry_count']) is not int or not 1 <= contract['entry_count'] <= 100000:
        raise ValueError('EXTERNAL_RELEASE_CONTRACT_COUNT_INVALID')
    source = contract['source_version']
    if not isinstance(source, str) or not re.fullmatch(r'(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)', source) or not isinstance(contract['source_build_id'], str) or not re.fullmatch(r'v' + re.escape(source) + r'-[0-9]{8}', contract['source_build_id']):
        raise ValueError('EXTERNAL_RELEASE_CONTRACT_SOURCE_INVALID')
    return contract


def audit(root: Path, *, version: str, build_id: str, external_contract: Path | None = None,
          external_contract_sha256: str | None = None) -> dict:
    """Check an explicitly expected release, not whatever version.py claims.

    Immutable manifest membership is pinned independently for the supported
    release. No arbitrary target-tree Python is imported or executed.
    """
    root = Path(root).resolve()
    errors: list[dict] = []
    result = {
        "schema": "ZEC_REGULAR_FIELD_RELEASE_CONTRACT_V1",
        "candidate": {"version": version, "build_id": build_id},
        "gate": "RELEASE_HOLD", "installer_release_hold": None,
        "installable": False, "physical_care_effect": "NOT_EVALUABLE",
        "mutations": 0, "commands": 0, "rollback_executed": False,
        "readiness_errors": errors, "verified_manifest_entries": 0,
        "scope": "IMMUTABLE_RELEASE_FILES_ONLY_NOT_PACKAGE_HYGIENE_OR_FIELD_EFFECT",
    }

    def error(path: str, reason: str) -> None:
        errors.append({"path": path, "reason": reason})

    contract = RELEASE_CONTRACTS.get((version, build_id))
    if external_contract is not None or external_contract_sha256 is not None:
        if contract is not None or external_contract is None or external_contract_sha256 is None:
            error("release_contract", "EXTERNAL_RELEASE_CONTRACT_NOT_ALLOWED_OR_INCOMPLETE")
            return result
        try:
            contract = load_external_release_contract(external_contract, expected_sha256=external_contract_sha256,
                                                      version=version, build_id=build_id, root=root)
        except (OSError, ValueError, UnicodeError, TypeError) as exc:
            error("release_contract", str(exc) if isinstance(exc, ValueError) and re.fullmatch(r'[A-Z0-9_]+', str(exc)) else "EXTERNAL_RELEASE_CONTRACT_READ_OR_PARSE_ERROR")
            return result
        result['external_contract_sha256'] = external_contract_sha256
    if contract is None:
        error("version.py", "UNSUPPORTED_OR_UNRELEASED_BUILD_CONTRACT")
        return result
    manifest = contract["manifest"]
    manifest_path = root / manifest
    try:
        if not manifest_path.is_file() or manifest_path.is_symlink():
            error(manifest, "MANIFEST_MISSING_OR_NOT_REGULAR")
            return result
        if hashlib.sha256(manifest_path.read_bytes()).hexdigest() != contract["manifest_sha256"]:
            error(manifest, "TRUSTED_MANIFEST_SHA256_MISMATCH")
            return result
        entries, parse_errors = _read_source_manifest(root, manifest)
        errors.extend(parse_errors)
        if len(entries) != contract["entry_count"]:
            error(manifest, "TRUSTED_MANIFEST_ENTRY_COUNT_MISMATCH")
        if external_contract is not None and not {'version.py', 'tools/install_zendure_controller.sh', contract['evidence']} <= {rel for _, rel in entries}:
            error(manifest, 'REQUIRED_RELEASE_MANIFEST_MEMBERS_MISSING')
        # Reject symlinked ancestors as well as symlinked files. A manifest
        # entry must be satisfied by an actual file in this installation.
        for _, rel in entries:
            path = root / rel
            if any(p.is_symlink() for p in (path, *path.parents) if p != root and root in p.parents):
                error(rel, "MANIFEST_PATH_SYMLINK")
        if errors:
            return result
        identity = read_identity(root / "version.py")
        if identity != {"version": version, "label": "V" + version, "build_id": build_id}:
            error("version.py", "RELEASE_IDENTITY_MISMATCH")
        installer = "tools/install_zendure_controller.sh"
        text = (root / installer).read_text(encoding="utf-8")
        key = contract["hold_key"]
        hold = re.findall(rf"^{re.escape(key)}=(\d+)$", text, flags=re.MULTILINE)
        result["installer_release_hold"] = hold != ["0"]
        if hold != ["0"]:
            error(installer, "INSTALLER_RELEASE_HOLD_OR_INVALID_GUARD")
        for name, expected in {
            "EXPECTED_TARGET_VERSION": version, "EXPECTED_TARGET_BUILD_ID": build_id,
            "EXPECTED_SOURCE_VERSION": contract["source_version"],
            "EXPECTED_SOURCE_BUILD_ID": contract["source_build_id"],
            "SOURCE_MANIFEST": manifest,
        }.items():
            if re.findall(rf'^{name}="([^\"]+)"$', text, flags=re.MULTILINE) != [expected]:
                error(installer, "INSTALLER_CONTRACT_MISMATCH:" + name)
        verified = verify_source_manifest(root=root, manifest_name=manifest, installed_tree=True)
        errors.extend(verified["errors"])
        result["verified_manifest_entries"] = verified["checked_count"]
        if not verified["ok"]:
            error(manifest, "IMMUTABLE_RELEASE_FILES_NOT_VERIFIED")
        evidence = verify_build_evidence(root=root, evidence_name=contract["evidence"],
                                         expected_version=version, expected_label="V" + version,
                                         expected_build=build_id)
        errors.extend(evidence["errors"])
        if not evidence["ok"]:
            error(contract["evidence"], "FINAL_BUILD_EVIDENCE_NOT_VERIFIED")
        if not errors:
            result.update(gate="ELIGIBLE_FOR_FIELD_TEST", installable=None,
                          trusted_manifest_sha256=contract["manifest_sha256"],
                          released_package_sha256=contract["package_sha256"])
    except (OSError, ValueError, UnicodeError) as exc:
        error("release_contract", "READ_OR_PARSE_ERROR:" + type(exc).__name__)
    return result


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, required=True)
    p.add_argument("--version", required=True)
    p.add_argument("--build-id", required=True)
    p.add_argument("--external-contract", type=Path, help="Independently distributed exact-release JSON, outside installation")
    p.add_argument("--external-contract-sha256", help="Trusted SHA256 from externally secured release record")
    args = p.parse_args()
    result = audit(args.root, version=args.version, build_id=args.build_id,
                   external_contract=args.external_contract, external_contract_sha256=args.external_contract_sha256)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["gate"] == "ELIGIBLE_FOR_FIELD_TEST" else 78


if __name__ == "__main__":
    raise SystemExit(main())
