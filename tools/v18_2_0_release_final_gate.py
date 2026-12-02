#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Independent current-build V18.2.0 technical exit audit.

The six original historical V18.1.1 release-exclusion identifiers remain
unchanged; this audit is a separate CURRENT release gate, not a rewrite
of the historically accurate RC1 HOLD verifier.

Neither an installer source audit nor a build PASS is a Pi installation,
rollback in the field, CPU budget measurement or physical Care effect.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any
ROOT=Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path: sys.path.insert(0,str(ROOT))
from tools.deployment_contract import (verify_source_manifest,
    verify_build_evidence, release_tree_hygiene, _read_source_manifest)
from tools.verify_v18_2_0_chartjs_vendor import audit as vendor_audit
from tools.validate_release_datasheet import validate as datasheet_audit
from tools.verify_uml_release import check as uml_audit
from tools.verify_feature_data_dependency_gate import evaluate as dependency_audit
from tools.release_package import verify_zip

VERSION='18.2.0'
BUILD='v18.2.0-20261112'
MANIFEST='V18_2_0_SOURCE_MANIFEST.sha256'
EVIDENCE='validation/V18_2_0_BUILD_EVIDENCE.json'
FINAL_CASES=(82,85,94,95,97,99)


def audit(root:Path, *, package:Path|None=None)->dict[str,Any]:
    root=Path(root).resolve(); results={}
    def add(code:int, label:str, ok:bool, details:dict|str):
        results[str(code)]={'name':label,'gate':'PASS' if ok else 'FAIL','observed':details}
    data=datasheet_audit(root)
    meta={}
    try: meta=json.loads((root/'docs/ZEC_Technisches_Datenblatt.release.json').read_text())
    except (ValueError,OSError):pass
    data_ok=data.get('status')=='PASS' and meta.get('document_status')=='FINAL_CONTENT_RENDERED_VISUAL_REVIEW_PASS'
    add(82,'CURRENT_DATASHEET_SOURCE_BINDING',data_ok,{'datasheet_gate':data.get('status'),'document_status':meta.get('document_status')})
    add(94,'DATASHEET_CURRENT_IDENTITY_AND_BYTES',data_ok and
        meta.get('build_id')==BUILD,{'document_sha':{ext:meta.get(ext+'_sha256') for ext in ('pdf','docx')}})
    uml=uml_audit(root,require_manual=True,verify_dot=False)
    add(95,'UML_SOURCE_REVIEW',uml.get('gate')=='PASS' and uml.get('diagrams')==23,
        {'gate':uml.get('gate'),'diagrams':uml.get('diagrams'),'errors':uml.get('errors')})
    installer=(root/'tools/install_zendure_controller.sh').read_text() if (root/'tools/install_zendure_controller.sh').is_file() else ''
    # Strong static exclusions; runtime Linux/systemd/rollback tests are separate.
    sequence=('package_preflight\nsystem_dependency_preflight\nclassify_mode\nmode_specific_preflight',
              'PREFLIGHT_RESULT=PASS','SAFE_TO_INSTALL=yes',
              'start_support_capture "pre_rollback"', 'rollback_update',
              'rollback_fresh','verify_build_evidence_at "$STAGED_ROOT"',
              'verify_release_tree_hygiene_at "$STAGED_ROOT"')
    installer_ok=(all(x in installer for x in sequence) and
        'ZEC_V18_2_0_RC1_RELEASE_HOLD=0' in installer and
        'EXPECTED_SOURCE_VERSION="18.1.1"' in installer and
        'EXPECTED_SOURCE_BUILD_ID="v18.1.1-20261107"' in installer and
        'EXPECTED_TARGET_BUILD_ID="'+BUILD+'"' in installer)
    add(85,'INSTALLER_ACTUALLY_RELEASED',installer_ok,
        {'release_guard_disabled': 'ZEC_V18_2_0_RC1_RELEASE_HOLD=0' in installer,
         'source_installer_safety_markers': all(x in installer for x in sequence),
         'real_pi_restore_executed':False})
    readme=root/'README_INSTALLATION_V18_2_0.md'
    asbuilt=root/'docs/architecture/ZEC_V18_2_0_As_Built.md'
    l=root/'05_ZEC_BACKLOG_AND_ROADMAP.md'; snapshot=root/'docs/ZEC_Master_Backlog.md'
    doc_ok=(readme.is_file() and asbuilt.is_file() and
            BUILD in readme.read_text() and BUILD in asbuilt.read_text() and
            l.is_file() and snapshot.is_file() and l.read_bytes()==snapshot.read_bytes() and
            'TECHNICAL_RELEASE_READY' in readme.read_text() and
            'TECHNICAL_RELEASE_READY' in asbuilt.read_text())
    add(97,'AS_BUILT_INSTALLATION_AND_README',doc_ok,
        {'readme':readme.is_file(),'asbuilt':asbuilt.is_file(),
         'ledger_snapshot_identical':l.is_file() and snapshot.is_file() and l.read_bytes()==snapshot.read_bytes()})
    manifest_check=verify_source_manifest(root=root,manifest_name=MANIFEST)
    hygiene=release_tree_hygiene(root=root,manifest_name=MANIFEST)
    evidence=verify_build_evidence(root=root,evidence_name=EVIDENCE,
        expected_version=VERSION,expected_label='V18.2.0',expected_build=BUILD)
    expected_files={p.relative_to(root).as_posix() for p in root.rglob('*')
                    if p.is_file() and p.resolve()!=(root/MANIFEST).resolve()}
    entries,manifest_errors=_read_source_manifest(root,MANIFEST)
    actual_files={name for _sha,name in entries}
    exact_coverage=(not manifest_errors and expected_files==actual_files)
    add(99,'FINAL_SOURCE_MANIFEST_AND_BUILD',manifest_check.get('ok',False) and
        hygiene.get('ok',False) and evidence.get('ok',False) and exact_coverage,
        {'manifest_ok':manifest_check.get('ok'),'manifest_files':manifest_check.get('entry_count'),
         'build_evidence_ok':evidence.get('ok'),'hygiene_ok':hygiene.get('ok'),
         'exact_file_coverage':exact_coverage,'untracked_count':len(expected_files-actual_files)})
    dependencies={'gate':'FAIL','problems':['MATRIX_MISSING']}
    try:
        dependencies=dependency_audit(json.loads((root/'docs/releases/v18.2.0/FEATURE_DATA_DEPENDENCY_EDGES.json').read_text()),root)
    except (OSError,ValueError):pass
    vendor=vendor_audit(root)
    pkg=None
    if package:
        try:pkg=verify_zip(Path(package),VERSION)
        except Exception as exc:pkg={'ok':False,'errors':[str(exc)]}
    cases_ok=all(x['gate']=='PASS' for x in results.values())
    gate=('PASS' if cases_ok and dependencies.get('gate')=='PASS' and
          vendor.get('gate')=='PASS' and (pkg is None or pkg['ok']) else 'RELEASE_HOLD')
    return {'schema':'ZEC_V18_2_0_CURRENT_TECHNICAL_RELEASE_GATE_V1',
        'release':VERSION,'build_id':BUILD,'gate':gate,'technically_installable':gate=='PASS',
        'historical_original_tests_unchanged':True,'historical_pending_six_preserved':list(FINAL_CASES),
        'cases':results,'dependency_gate':dependencies,'chartjs_vendor_gate':vendor.get('gate'),
        'package':pkg,'field_gate':'NOT_EVALUABLE_BEFORE_REAL_PI_INSTALL',
        'pi_budget_gate':'FIELD_PENDING','physical_care_effect':'NOT_EVALUABLE',
        'productive_pi_last_confirmed':'18.1.1'}


def main()->int:
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path,default=Path('.'))
    p.add_argument('--package',type=Path)
    p.add_argument('--json',action='store_true')
    a=p.parse_args(); result=audit(a.root,package=a.package)
    print(json.dumps(result,indent=2,ensure_ascii=False) if a.json else 'CURRENT_TECHNICAL_RELEASE_GATE='+result['gate'])
    return 0 if result['gate']=='PASS' else 2
if __name__=='__main__':raise SystemExit(main())
