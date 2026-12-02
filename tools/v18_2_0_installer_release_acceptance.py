#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Isolated V18.2.0 deployment safety contract acceptance; NO Pi mutations.

Tests actual release installer source structure and exercises package-independent
backups, root helper transactions and installation-state classification in
private temporary roots. Isolated simulation cannot substitute a real Pi restore.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import os
import subprocess
import tarfile
import tempfile
import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path: sys.path.insert(0,str(ROOT))
from tools import deployment_contract as dc

ROOT=Path(__file__).resolve().parents[1]
BUILD='v18.2.0-20261112'

def audit(root:Path=ROOT, *, require_unlocked:bool=False)->dict:
    root=Path(root)
    ins=root/'tools/install_zendure_controller.sh'
    helper=root/'tools/root_artifact_transaction.sh'
    errors=[]
    checks={}
    if not ins.is_file() or not helper.is_file():
        return {'gate':'FAIL','errors':['INSTALLER_OR_ROOT_HELPER_MISSING'],'checks':{}}
    s=ins.read_text(encoding='utf-8')
    h=helper.read_text(encoding='utf-8')
    def record(key,ok):
        checks[key]='PASS' if ok else 'FAIL'
        if not ok:errors.append(key)
    guards={
        'exact_identities':all(x in s for x in (
            'EXPECTED_SOURCE_VERSION="18.1.1"','EXPECTED_SOURCE_BUILD_ID="v18.1.1-20261107"',
            'EXPECTED_TARGET_VERSION="18.2.0"',f'EXPECTED_TARGET_BUILD_ID="{BUILD}"')),
        'preflight_order': 'package_preflight\nsystem_dependency_preflight\nclassify_mode\nmode_specific_preflight\n' in s,
        'manifest_build_dependency':all(x in s for x in (
            'verify_manifest_at "$STAGED_ROOT"','verify_build_evidence_at "$STAGED_ROOT"',
            'verify_release_tree_hygiene_at "$STAGED_ROOT"','verify_runtime_readiness_smoke "$STAGED_ROOT"')),
        'preflight_no_product_mutation':0<=s.find('PREFLIGHT_RESULT=PASS')<s.find('INSTALLATION_STARTED=1') and
            0<=s.find('SAFE_TO_INSTALL=yes')<s.find('INSTALLATION_STARTED=1'),
        'backup_before_rsync':0<=s.find('sudo tar -czf "$BACKUP" zendure-controller')<s.find('rsync -a --delete'),
        'fail_rollback':all(x in s for x in (
            'start_support_capture "pre_rollback"', 'rollback_update', 'rollback_fresh',
            'finalize_support_capture "$rollback_result" "$code"',
            'sudo tar -xzf "$BACKUP" -C /opt',
            'zec_restore_root_artifacts "$ROOT_ARTIFACT_BACKUP"')),
        'preserve_user_data':all(x in s for x in (
            "--exclude 'config.json'", "--exclude 'config.json.last-good*'",
            "--exclude 'logs/'", "--exclude 'config-states/'", "--exclude '*.sqlite3'")),
        'single_owner_traps':all(x in s for x in (
            '"$BASHPID" != "$MAIN_BASHPID"', 'ROLLBACK_STARTED=1',
            "trap 'on_error $? $LINENO' ERR", "trap 'on_error $? $LINENO' EXIT")),
        'fresh_install_explicit':all(x in s for x in (
            'AMBIGUOUS_OR_PARTIAL_INSTALL', 'CLEAN_FRESH_INSTALL',
            'if [ "$INSTALL_MODE" = "CLEAN_FRESH_INSTALL" ] && [ "$FRESH_ASSERT" -ne 1 ]; then',
            'if [ "$WEB_PORT_EXPLICIT" -eq 1 ] && [ "$INSTALL_MODE" != "CLEAN_FRESH_INSTALL" ]; then')),
        'field_gate_separated':'tools/v18_2_field_acceptance.py' in (root/'README_INSTALLATION_V18_2_0.md').read_text(),
    }
    if require_unlocked:
        guards['released_guard']='ZEC_V18_2_0_RC1_RELEASE_HOLD=0' in s and 'ZEC_V18_2_0_RC1_RELEASE_HOLD=1' not in s
    for key,value in guards.items():record(key,value)
    for script in (ins,helper,root/'tools/update_zendure_controller.sh',root/'tools/uninstall_zendure_controller.sh'):
        p=subprocess.run(['bash','-n',str(script)],capture_output=True,timeout=6)
        record('bash_syntax:'+script.name,p.returncode==0)
    with tempfile.TemporaryDirectory(prefix='zec_v18_2_installer_contract_') as tmp:
        sandbox=Path(tmp)
        sim=sandbox/'simroot'
        clean=dc.classify_installation(root=str(sim),check_active_units=False)
        record('fresh_classification',clean['state']==dc.STATE_CLEAN_FRESH_INSTALL)
        target=sim/'opt/zendure-controller'; target.mkdir(parents=True)
        (target/'version.py').write_text('APP_VERSION="18.1.1"\nAPP_BUILD_ID="v18.1.1-20261107"\n')
        (target/'config.json').write_bytes(b'{"WEB_PORT":8181,"preserve":true}\n')
        (target/'logs').mkdir()
        (target/'logs/evidence.txt').write_bytes(b'important history sample\n')
        (sim/'etc/systemd/system').mkdir(parents=True)
        (sim/'etc/systemd/system/zendure-controller.service').write_text('historic')
        (sim/'usr/local/sbin').mkdir(parents=True)
        (sim/'usr/local/sbin/zendure-controller-restart').write_text('historic')
        (sim/'etc/sudoers.d').mkdir(parents=True)
        (sim/'etc/sudoers.d/zendure-controller').write_text('historic')
        supported=dc.classify_installation(root=str(sim),expected_update_version='18.1.1',
            expected_update_build='v18.1.1-20261107',check_active_units=False)
        record('supported_update_classification',supported['state']==dc.STATE_SUPPORTED_UPDATE)
        backup=sandbox/'rollback-backup.tar.gz'
        original={(p.relative_to(target).as_posix()):p.read_bytes() for p in target.rglob('*') if p.is_file()}
        with tarfile.open(backup,'w:gz') as tar:tar.add(target,arcname='zendure-controller')
        (target/'config.json').write_text('overwritten')
        (target/'logs/evidence.txt').unlink()
        with tarfile.open(backup,'r:gz') as tar:
            for member in tar.getmembers():
                dest=(target.parent/member.name).resolve()
                if not dest.is_relative_to(target.parent.resolve()):raise ValueError('UNSAFE_TAR_FIXTURE')
            import shutil
            shutil.rmtree(target)
            tar.extractall(target.parent,filter='data')
        after={(p.relative_to(target).as_posix()):p.read_bytes() for p in target.rglob('*') if p.is_file()}
        record('isolated_complete_rollback_exact',after==original)
        (target/'config.json').unlink()
        partial=dc.classify_installation(root=str(sim),expected_update_version='18.1.1',
            expected_update_build='v18.1.1-20261107',check_active_units=False)
        record('partial_fail_closed',partial['state']==dc.STATE_AMBIGUOUS)
        # Exercise the *actual* privileged artifact helper only on sandbox paths.
        dummy1=sandbox/'privileged'/'one.conf';dummy2=sandbox/'privileged'/'absent.conf'
        dummy1.parent.mkdir(parents=True)
        dummy1.write_bytes(b'original privileged fixture')
        cmd='source "$1"; zec_backup_root_artifacts "$2" "$3" "$4"; printf wrong >"$3"; printf wrong >"$4"; zec_restore_root_artifacts "$2" "$3" "$4"'
        result=subprocess.run(['bash','-c',cmd,'-',str(helper),str(sandbox/'rootbackup'),str(dummy1),str(dummy2)],
            env={**os.environ,'ZEC_ROOT_DIRECT':'1'},capture_output=True,text=True,timeout=10)
        record('root_artifact_backup_restore_exact',result.returncode==0 and
               dummy1.read_bytes()==b'original privileged fixture' and not dummy2.exists())
        record('port_bounds',dc.validate_web_port(8181)==8181)
    return {'schema':'ZEC_V18_2_0_INSTALLER_ISOLATED_ACCEPTANCE_V1',
        'gate':'PASS' if not errors else 'FAIL','errors':errors,'checks':checks,
        'installer_sha256':hashlib.sha256(ins.read_bytes()).hexdigest(),
        'scope':'ISOLATED_FIXTURE_AND_SOURCE_CONTRACT_NO_REAL_SYSTEMD_OR_PI',
        'real_pi_installation':'NOT_PERFORMED','physical_rollback':'NOT_PERFORMED'}

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--require-unlocked',action='store_true');p.add_argument('--output',type=Path)
    args=p.parse_args();j=audit(ROOT,require_unlocked=args.require_unlocked)
    out=json.dumps(j,ensure_ascii=False,indent=2)+'\n'
    if args.output:args.output.write_text(out)
    print(out);raise SystemExit(0 if j['gate']=='PASS' else 2)
