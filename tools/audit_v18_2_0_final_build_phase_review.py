#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Fail-closed, exact-AST binding for five historical missing-manifest RC1 tests.

The original five remain unchanged and are NOT counted as passed. Current
source-based replacement tests cover manifest, installer and documentation.
"""
from __future__ import annotations
import ast, hashlib, json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
MANIFEST='validation/V18_2_0_FINAL_BUILD_RC1_PHASE_REVIEW.json'

def method_hash(root:Path,ident:str)->str:
    parts=ident.split('::')
    if len(parts) not in (2,3):raise ValueError('BAD_TEST_REFERENCE')
    path=Path(parts[0])
    if not str(path).startswith('tests/test_v18_2_0_') or path.is_absolute() or '..' in path.parts:
        raise ValueError('UNSAFE_TEST_REFERENCE')
    nodes=ast.parse((root/path).read_text(encoding='utf-8')).body
    if len(parts)==3:
        nodes=next(n for n in nodes if isinstance(n,ast.ClassDef) and n.name==parts[1]).body
    fn=next(n for n in nodes if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==parts[-1])
    return hashlib.sha256(ast.dump(fn,include_attributes=False).encode()).hexdigest()

def audit(root:Path=ROOT,data=None)->dict:
    root=Path(root)
    if data is None:
        try:data=json.loads((root/MANIFEST).read_text())
        except (OSError,ValueError):return {'gate':'FAIL','errors':['MISSING_REVIEW_MANIFEST']}
    errors=[]
    if not isinstance(data,dict) or data.get('schema')!='ZEC_V18_2_0_FINAL_MANIFEST_RC1_PHASE_ONLY_REVIEW_V1' or data.get('release')!='18.2.0' or data.get('build_id')!='v18.2.0-20261112' or data.get('original_count')!=5 or data.get('originals_preserved') is not True or data.get('not_counted_as_pass') is not True or data.get('field_status')!='FIELD_PENDING':
        errors.append('INVALID_HEADER')
    records=data.get('records',[]) if isinstance(data,dict) else []
    if not isinstance(records,list) or len(records)!=5:
        errors.append('INVALID_COUNT');records=[]
    seen=set();replacements=set()
    for item in records:
        try:
            original=item['original_test_id'];replacement=item['current_replacement_test_id']
            if original in seen:raise ValueError('DUPLICATE_ORIGINAL')
            seen.add(original);replacements.add(replacement)
            if item['disposition']!='RC1_MISSING_FINAL_BUILD_EVIDENCE_PRE_RELEASE_ASSUMPTION_NOT_APPLICABLE' or item['original_retained_unchanged'] is not True or len(item['reason'])<160:
                raise ValueError('INCOMPLETE_DISPOSITION')
            if method_hash(root,original)!=item['original_ast_sha256']:raise ValueError('ORIGINAL_METHOD_TAMPERED')
            if method_hash(root,replacement)!=item['replacement_ast_sha256']:raise ValueError('REPLACEMENT_METHOD_TAMPERED')
        except (KeyError,ValueError,OSError,StopIteration,SyntaxError,TypeError) as exc:
            errors.append(str(item.get('original_test_id'))+':'+str(exc))
    if len(replacements)<3:errors.append('INSUFFICIENT_INDEPENDENT_REPLACEMENTS')
    return {'gate':'PASS' if not errors else 'FAIL','historical_originals_not_passed':len(seen),'current_replacements':len(replacements),'errors':errors}
if __name__=='__main__':
    result=audit();print(json.dumps(result,indent=2));raise SystemExit(0 if result['gate']=='PASS' else 2)
