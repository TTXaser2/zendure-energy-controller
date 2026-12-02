#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Read-only structural safety audit for the non-installable V18.2.0 RC1 installer.

No deployment/backup/rollback is executed. PASS establishes source-level
contracts and early-hold behavior only, never Pi readiness or recovery success.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
REQUIRED_EXCLUDES = (
    "--exclude 'config.json'", "--exclude 'config.json.last-good*'",
    "--exclude 'logs/'", "--exclude 'config-states/'", "--exclude '*.sqlite3'",
    "--exclude 'zec_config_snapshots.json'", "--exclude 'zec_runtime_events.jsonl*'",
)


def _function(content: str, name: str) -> str:
    match = re.search(r'^' + re.escape(name) + r'\(\)\s*\{\s*$', content, re.M)
    if match is None:
        return ''
    close = re.search(r'^}\s*$', content[match.end():], re.M)
    return content[match.end():match.end() + close.start()] if close else ''


def audit(root: Path = ROOT, *, execute_hold: bool = False) -> dict:
    root = Path(root)
    paths = {name: root / filename for name, filename in {
        'installer': 'tools/install_zendure_controller.sh',
        'version': 'version.py',
        'root_transaction': 'tools/root_artifact_transaction.sh',
        'update_wrapper': 'tools/update_zendure_controller.sh',
    }.items()}
    errors: list[str] = []
    sha = {}
    for key, path in paths.items():
        if not path.is_file() or path.is_symlink():
            errors.append('MISSING_OR_SYMLINKED_SOURCE:' + key)
        else:
            sha[key] = hashlib.sha256(path.read_bytes()).hexdigest()
    if errors:
        return {'gate': 'FAIL', 'errors': errors, 'scope': 'STRUCTURAL_NOT_EXECUTED', 'hashes': sha}

    s = paths['installer'].read_text(encoding='utf-8')
    v = paths['version'].read_text(encoding='utf-8')
    helper = paths['root_transaction'].read_text(encoding='utf-8')
    wrapper = paths['update_wrapper'].read_text(encoding='utf-8')
    if not re.search(r'^APP_VERSION\s*=\s*[\'\"]18\.2\.0[\'\"]', v, re.M):
        errors.append('RC1_ROOT_IDENTITY_MISMATCH')
    for text in ('EXPECTED_VERSION_ARG="v18_2_0"',
                 'EXPECTED_SOURCE_VERSION="18.1.1"',
                 'EXPECTED_SOURCE_BUILD_ID="v18.1.1-20261107"',
                 'EXPECTED_TARGET_VERSION="18.2.0"',
                 'EXPECTED_TARGET_BUILD_ID="v18.2.0-20261111-rc1"'):
        if text not in s:
            errors.append('RC1_TARGET_OR_SOURCE_IDENTITY_MISMATCH:' + text)
    # The source is allowed to declare functions after the hold; none are
    # reachable by actual RC1 execution. Checking its location ensures that
    # no CLI variation proceeds as far as log creation or deployment.
    hold = s.find('ZEC_V18_2_0_RC1_RELEASE_HOLD=1')
    exit78 = s.find('exit 78', hold)
    first_mutation = s.find('mkdir -p "$DOWNLOAD_DIR"')
    if (not s.startswith('#!/usr/bin/env bash') or 'set -Eeuo pipefail' not in s[:500]
            or hold == -1 or exit78 < hold or first_mutation < 0
            or not (hold < exit78 < first_mutation)
            or 'if [ "$ZEC_V18_2_0_RC1_RELEASE_HOLD" -eq 1 ]; then' not in s[hold:exit78]):
        errors.append('RC1_NONBYPASSABLE_EARLY_HOLD_INVALID')
    if not all(x in wrapper for x in ('install_zendure_controller.sh', '"$@"')):
        errors.append('UPDATE_WRAPPER_TARGET_INVALID')
    blocks = {name: _function(s, name) for name in (
        'package_preflight', 'system_dependency_preflight', 'classify_mode',
        'mode_specific_preflight', 'rollback_update', 'rollback_fresh',
        'on_error', 'verify_build_evidence_at', 'start_support_capture',
        'finalize_support_capture', 'restore_previous_services')}
    for name, block in blocks.items():
        if not block:
            errors.append('INSTALLER_FUNCTION_MISSING:' + name)
    order = ('package_preflight\nsystem_dependency_preflight\nclassify_mode\n'
             'mode_specific_preflight\n')
    invocation = s.find(order)
    mutation = s.find('INSTALLATION_STARTED=1', invocation) if invocation >= 0 else -1
    preflight = s[invocation:mutation] if invocation >= 0 and mutation >= 0 else ''
    if invocation < 0 or mutation < invocation or not all(x in preflight for x in (
            'PREFLIGHT_RESULT=PASS', 'SAFE_TO_INSTALL=yes',
            'if [ "$PREFLIGHT_ONLY" -eq 1 ]; then', 'exit 0')):
        errors.append('PREFLIGHT_INVOCATION_ORDER_INVALID')
    if not all(x in blocks['package_preflight'] for x in (
            'verify_manifest_at "$STAGED_ROOT"',
            'verify_build_evidence_at "$STAGED_ROOT"',
            'verify_runtime_readiness_smoke "$STAGED_ROOT"')):
        errors.append('PACKAGE_PREDEPLOY_VERIFICATION_INCOMPLETE')
    if not all(x in blocks['classify_mode'] for x in (
            'AMBIGUOUS_OR_PARTIAL_INSTALL', 'CLEAN_FRESH_INSTALL',
            'if [ "$INSTALL_MODE" = "CLEAN_FRESH_INSTALL" ] && [ "$FRESH_ASSERT" -ne 1 ]; then',
            'if [ "$FRESH_ASSERT" -eq 1 ] && [ "$INSTALL_MODE" != "CLEAN_FRESH_INSTALL" ]; then',
            'if [ "$WEB_PORT_EXPLICIT" -eq 1 ] && [ "$INSTALL_MODE" != "CLEAN_FRESH_INSTALL" ]; then')):
        errors.append('FRESH_INSTALL_MODE_GUARD_MISSING')
    if 'port-check' not in blocks['mode_specific_preflight']:
        errors.append('WEB_PORT_PREFLIGHT_MISSING')
    payload = s[mutation:] if mutation >= 0 else ''
    full_backup = payload.find('sudo tar -czf "$BACKUP" zendure-controller')
    deploy = payload.find('rsync -a --delete')
    if (full_backup < 0 or deploy < 0 or full_backup > deploy
            or 'BACKUP_CREATED=1' not in payload[full_backup:deploy]
            or 'zec_backup_root_artifacts "$ROOT_ARTIFACT_BACKUP"' not in payload[:deploy]):
        errors.append('UPDATE_FULL_BACKUP_BEFORE_DEPLOY_MISSING')
    for item in REQUIRED_EXCLUDES:
        if item not in payload:
            errors.append('USER_DATA_PRESERVATION_EXCLUDE_MISSING:' + item)
    if not all(x in blocks['rollback_update'] for x in (
            'sudo tar -xzf "$BACKUP" -C /opt',
            'zec_restore_root_artifacts "$ROOT_ARTIFACT_BACKUP"',
            'restore_previous_services')) or not all(x in helper for x in (
            'zec_backup_root_artifacts()', 'zec_restore_root_artifacts()')):
        errors.append('UPDATE_ROOT_AND_SERVICE_ROLLBACK_INCOMPLETE')
    if not all(x in blocks['rollback_fresh'] for x in (
            'sudo rm -rf "$TARGET"', 'zec_restore_root_artifacts "$ROOT_ARTIFACT_BACKUP"',
            'sudo systemctl disable --now zendure-controller.service')):
        errors.append('FRESH_ROLLBACK_INCOMPLETE')
    if not all(x in blocks['on_error'] for x in (
            'start_support_capture "pre_rollback" "RC_${code}_LINE_${line}"',
            'finalize_support_capture "$rollback_result" "$code"',
            'ROLLBACK_STARTED=1', '"$BASHPID" != "$MAIN_BASHPID"')) or not all(
            x in s for x in ("trap 'on_error $? $LINENO' ERR",
                           "trap 'on_error $? $LINENO' EXIT")):
        errors.append('DIAGNOSTICS_AND_SINGLE_OWNER_ROLLBACK_MISSING')
    for key in ('installer', 'update_wrapper'):
        p = subprocess.run(['bash', '-n', str(paths[key])], capture_output=True, timeout=5)
        if p.returncode:
            errors.append('BASH_SYNTAX_INVALID:' + key)
    hold_results = []
    if execute_hold and not errors:
        for args in (('v18_2_0',), ('v18_2_0','--preflight-only'),
                     ('v18_2_0','--fresh-install'), ('v18_2_0','--web-port','9800'),
                     ('v18_2_0','--help')):
            p = subprocess.run(['bash', str(paths['installer']), *args],
                               capture_output=True, text=True, timeout=5)
            hold_results.append({'arguments': args, 'returncode': p.returncode})
            if p.returncode != 78 or 'RELEASE_HOLD' not in p.stderr:
                errors.append('RC1_HOLD_EXECUTION_MISMATCH:' + '/'.join(args))
    return {'gate':'PASS' if not errors else 'FAIL', 'errors':errors,
            'scope':'STATIC_INSTALLER_RECOVERY_SOURCE_AND_EARLY_HOLD_ONLY',
            'physical_rollback_executed':False, 'real_pi_verified':False,
            'hashes':sha, 'hold_results':hold_results}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output', type=Path)
    p.add_argument('--execute-hold', action='store_true')
    args=p.parse_args()
    result=audit(execute_hold=args.execute_hold)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps(result, indent=2))
    return 0 if result['gate']=='PASS' else 2

if __name__ == '__main__':
    raise SystemExit(main())
