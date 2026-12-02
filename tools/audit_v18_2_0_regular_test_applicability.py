#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Explicit provenance-bound RC1-only assertions superseded by the regular build.

The original tests are deliberately kept *unchanged*. Their RC1-only assertions
are NOT reclassified as passed. Individually bound regular-build replacement
checks remain mandatory, and six genuinely open release cases remain on HOLD.
"""
from __future__ import annotations
import argparse, ast, hashlib, json, re
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
PATH='validation/V18_2_0_REGULAR_BUILD_RC1_TEST_APPLICABILITY.json'
REPLACEMENT='tests/test_v18_2_0_regular_release_contracts.py'


def method_sha(path:Path,method:str,cls:str|None)->str:
    nodes=ast.parse(path.read_text(encoding='utf8')).body
    if cls:
        nodes=next(n for n in nodes if isinstance(n,ast.ClassDef) and n.name==cls).body
    fn=next(n for n in nodes if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==method)
    return hashlib.sha256(ast.dump(fn,include_attributes=False).encode()).hexdigest()


def audit(root:Path=ROOT,*, manifest:dict|None=None)->dict:
    root=Path(root)
    errors=[]
    if manifest is None:
        try:manifest=json.loads((root/PATH).read_text(encoding='utf8'))
        except (ValueError,OSError) as exc:
            return {'gate':'FAIL','errors':['MISSING_OR_INVALID_MANIFEST:'+str(exc)],'release_gate':'RELEASE_HOLD'}
    if (manifest.get('schema')!='ZEC_V18_2_0_RC1_TO_REGULAR_TEST_APPLICABILITY_V1'
        or manifest.get('release')!='18.2.0' or manifest.get('build_id')!='v18.2.0-20261112'
        or manifest.get('expected_phase_only')!=26 or manifest.get('historical_tests_unchanged') is not True
        or manifest.get('full_release_pass') is not False or manifest.get('release_gate')!='RELEASE_HOLD'):
        errors.append('MANIFEST_IDENTITY_OR_GATE_INVALID')
    version=(root/'version.py').read_text(encoding='utf8')
    if 'APP_BUILD_ID = "v18.2.0-20261112"' not in version:errors.append('ACTIVE_BUILD_NOT_REGULAR')
    records=manifest.get('records')
    if not isinstance(records,list) or len(records)!=26:
        errors.append('EXACT_26_HISTORICAL_ORIGINALS_REQUIRED')
        records=records if isinstance(records,list) else []
    ids=[];repls=[]
    for rec in records:
        try:
            ident=rec['original_test_id']; path=rec['original_source']; ids.append(ident)
            names=ident.split('::'); cls=names[1] if len(names)==3 else None; method=names[-1]
            assert len(names) in (2,3) and names[0]==path
            assert path.startswith('tests/test_v18_2_0_') and '..' not in Path(path).parts
            assert method_sha(root/path,method,cls)==rec['original_ast_sha256']
            assert rec['original_is_preserved'] is True
            assert rec['status']=='RC1_PHASE_ONLY_NOT_APPLICABLE_TO_REGULAR_20261112_BUILD'
            assert len(rec['reason'])>=100
            repl=rec['replacement_test_id']; repls.append(repl)
            rfile,*rname=repl.split('::')
            assert rfile==REPLACEMENT and len(rname)==1
            assert method_sha(root/rfile,rname[0],None)
        except (KeyError,TypeError,ValueError,SyntaxError,StopIteration,OSError,AssertionError,IndexError) as exc:
            errors.append('SOURCE_OR_REPLACEMENT_DRIFT:'+str(rec.get('original_test_id')))
    if len(set(ids))!=26:errors.append('DUPLICATE_OR_MISSING_TEST_IDS')
    if len(set(repls))<5:errors.append('INSUFFICIENT_REPLACEMENT_COVERAGE')
    # Fail closed if a source chooses to exclude a final-safety gate or live-care test.
    if any(re.search(r'(?i)(safety|controller|care_(?:episode|stage)|final_release_gate)',x) and not x.endswith('::test_no_mixed_purpose_or_safety_test_is_silently_closed') and not x.endswith('::test_rc1_installer_readonly_safety_contract_and_noninstallable_state') for x in ids):
        errors.append('INVALID_SCOPE_FOR_PHASE_ONLY_EXCLUSION')
    return {'gate':'PASS' if not errors else 'FAIL','original_rc1_only':len(ids),
            'unique_current_replacements':len(set(repls)), 'original_tests_remain_unchanged':not errors,
            'excluded_ids':ids, 'errors':errors,'release_gate':'RELEASE_HOLD', 'not_a_release_approval':True}


def main()->int:
    p=argparse.ArgumentParser(); p.add_argument('--root',type=Path,default=ROOT);p.add_argument('--json',action='store_true')
    a=p.parse_args();r=audit(a.root)
    print(json.dumps(r,ensure_ascii=False,indent=2))
    return 0 if r['gate']=='PASS' else 3
if __name__=='__main__':raise SystemExit(main())
