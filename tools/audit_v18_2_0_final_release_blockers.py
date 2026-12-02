#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Read-only audit of the six actual final-release test blockers, no mock PASS.

Never turns a completed candidate unit test into a field/release approval.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

ROOT=Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0,str(ROOT))

from tools.audit_v18_2_0_rc1_docs_holds import check as docs_check
from tools.audit_v18_2_0_test_applicability import evaluate, discover_identifiers

REVIEW=ROOT/'validation/V18_2_0_RELEASE_APPLICABILITY_REVIEW.json'
BASE=ROOT/'validation/V18_1_1_RELEASE_APPLICABILITY.json'
# Stable source IDs from inherited exclusions, NOT dynamically accepted categories.
FINAL_CASES={
 82: ('CURRENT_DATASHEET_SOURCE_BINDING',
      'Fachlich und technisch korrektes V18.2.0-DOCX/PDF mit aktueller Release- und Source-SHA-Bindung'),
 85: ('INSTALLER_ACTUALLY_RELEASED',
      'Finale Build-Evidenz und Installationsfreigabe, durchgeführte Preflight-/Backup-/Rollback-Abnahme'),
 94: ('DATASHEET_CURRENT_IDENTITY_AND_BYTES',
      'V18.2.0-DOCX/PDF in Freigabequalität, gegen finale Version und SHA256 geprüft'),
 95: ('UML_SOURCE_REVIEW',
      'Sourcegebundene V18.2.0-UML/Manifest und echte manuelle fachliche Freigabe'),
 97: ('AS_BUILT_INSTALLATION_AND_README',
      'V18.2.0-As-built, README, Installeranleitung und Releaseunterlagen zur finalen Kandidatenidentität'),
 99: ('FINAL_SOURCE_MANIFEST_AND_BUILD',
      'V18.2.0-Source-Manifest und finaler Buildnachweis gegen echte vollständige Release-Testläufe'),
}


def audit(root: Path=ROOT, *, records: list[dict[str,Any]] | None=None,
          inventory: dict[str,Any] | None=None) -> dict[str,Any]:
    root=Path(root)
    review=json.loads((root/'validation/V18_2_0_RELEASE_APPLICABILITY_REVIEW.json').read_text())
    if records is not None:review['records']=records
    base_path=root/'validation/V18_1_1_RELEASE_APPLICABILITY.json'
    base=json.loads(base_path.read_text())
    if inventory is None:
        # On a copied staging tree the discoverable test inventory is exact only
        # if its actual source/tests are present; callers cannot inject approval.
        ids=discover_identifiers(root) if root.resolve()==ROOT.resolve() else {
            x['source'] for x in base['excluded']}
        inventory=evaluate(review,base,source_sha256=hashlib.sha256(base_path.read_bytes()).hexdigest(),available_ids=ids)
    original=base['excluded']
    expected={original[i-1]['source']: (i,*FINAL_CASES[i]) for i in FINAL_CASES}
    actual=[x.get('source') for x in review['records'] if isinstance(x,dict) and x.get('review')=='PENDING_INDEPENDENT_V18_2_0_APPLICABILITY']
    errors=list(inventory.get('errors',[]))
    if (len(review['records'])!=99 or set(actual)!=set(expected) or len(actual)!=6 or
            [x.get('source') for x in review['records']] != [x['source'] for x in original]):
        errors.append('SIX_RELEASE_CASES_MUST_BE_RECONCILED_INDIVIDUALLY')
    docs=docs_check(root)
    current_data=(root/'docs/ZEC_Technisches_Datenblatt.release.json')
    ds={} if not current_data.is_file() else json.loads(current_data.read_text())
    uml_path=root/'docs/architecture/uml/manifest.json'
    uml={} if not uml_path.is_file() else json.loads(uml_path.read_text())
    installer=(root/'tools/install_zendure_controller.sh').read_text()
    final_manifest=root/'V18_2_0_SOURCE_MANIFEST.sha256'
    build=root/'validation/V18_2_0_BUILD_EVIDENCE.json'
    source_manifest_status='MISSING' if not final_manifest.is_file() else 'PRESENT_UNREVIEWED'
    build_status='MISSING' if not build.is_file() else 'PRESENT_UNREVIEWED'
    if build.is_file():
        try:
            build_doc=json.loads(build.read_text())
            build_status=str(build_doc.get('status','UNSPECIFIED'))
        except (ValueError,OSError):build_status='INVALID'
    installed_guard='ZEC_V18_2_0_RC1_RELEASE_HOLD=1' in installer
    state={
        82: {'datasheet_release':ds.get('release_version'), 'current_source_binding':docs['gate'],
             'reason':'DATASHEET_RELEASE_IDENTITY_MISMATCH'},
        85: {'installer_early_hold':installed_guard,'final_build_status':build_status,
             'reason':'RC1_NOT_INSTALLABLE'},
        94: {'docx_pdf_release':ds.get('release_label'),'current_datasheet_gate':docs['gate'],
             'reason':'V18_2_FINAL_DATASHEET_UNAVAILABLE'},
        95: {'uml_release':uml.get('release'),'uml_build':uml.get('build_id'),
             'reason':'V18_2_FINAL_UML_MANUAL_REVIEW_UNAVAILABLE'},
        97: {'asbuilt_exists':(root/'docs/architecture/ZEC_V18_2_0_As_Built.md').is_file(),
             'versioned_readme_exists':(root/'README_INSTALLATION_V18_2_0.md').is_file(),
             'reason':'V18_2_RC1_DRAFTS_PRESENT_FINAL_REVIEW_PENDING'},
        99: {'source_manifest':source_manifest_status,'final_build_status':build_status,
             'reason':'FINAL_SOURCE_MANIFEST_AND_BUILD_EVIDENCE_MISSING'},
    }
    result=[]
    for i,(code,required) in FINAL_CASES.items():
        legacy=original[i-1]
        result.append({'legacy_index':i,'legacy_source':legacy['source'],
                       'status':'RELEASE_EVIDENCE_PENDING', 'gate':'RELEASE_HOLD',
                       'code':code,'required_evidence':required,'observed':state[i]})
    return {'schema':'ZEC_V18_2_0_OPEN_RELEASE_TESTS_V1','release':'18.2.0',
            'inventory_gate':inventory['inventory_gate'], 'inventory_reviewed':inventory['reviewed'],
            'inventory_pending':inventory['pending_review'], 'blocked_release_cases':result,
            'unresolved_overarching_gates':['D07','A01','P03'],
            'gate':'RELEASE_HOLD','installable':False,'physical_care_effect_pass':False,
            'errors':sorted(set(errors))}


def main()->int:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path)
    args=parser.parse_args()
    result=audit()
    text=json.dumps(result,ensure_ascii=False,indent=2)+'\n'
    if args.output:
        args.output.parent.mkdir(parents=True,exist_ok=True);args.output.write_text(text)
    print(text)
    return 0 if result['inventory_gate']=='PASS' and not result['errors'] else 2

if __name__=='__main__':
    raise SystemExit(main())
