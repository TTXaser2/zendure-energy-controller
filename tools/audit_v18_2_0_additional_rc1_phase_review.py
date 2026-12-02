#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Verify all individually reconciled old RC1-only current-build exclusions.

Original test methods are retained byte-for-byte (AST) and their regular
replacement methods must exist. The original FAIL/ERROR is never a PASS.
"""
from __future__ import annotations
import ast,hashlib,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
MANIFEST='validation/V18_2_0_ADDITIONAL_RC1_PHASE_REVIEW.json'

def sha_method(root:Path,ident:str)->str:
 parts=ident.split('::')
 if len(parts) not in (2,3):raise ValueError('BAD_TEST_ID')
 p=Path(parts[0])
 if p.is_absolute() or '..' in p.parts or not str(p).startswith('tests/test_v18_2_0_'):
  raise ValueError('UNSAFE_TEST_REF')
 nodes=ast.parse((root/p).read_text(encoding='utf8')).body
 if len(parts)==3:nodes=next(n for n in nodes if isinstance(n,ast.ClassDef) and n.name==parts[1]).body
 fn=next(n for n in nodes if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==parts[-1])
 return hashlib.sha256(ast.dump(fn,include_attributes=False).encode()).hexdigest()

def audit(root:Path=ROOT, *, data=None)->dict:
 root=Path(root)
 if data is None:
  try:data=json.loads((root/MANIFEST).read_text())
  except (ValueError,OSError):return {'gate':'FAIL','errors':['MISSING_MANIFEST']}
 errors=[]
 if (data.get('schema')!='ZEC_V18_2_0_ADDITIONAL_RC1_TO_REGULAR_APPLICABILITY_V1'
     or data.get('release')!='18.2.0' or data.get('build_id')!='v18.2.0-20261112'
     or data.get('excluded_original_count')!=32 or data.get('originals_preserved') is not True
     or data.get('not_counted_as_pass') is not True or data.get('field_status')!='FIELD_PENDING'
     or data.get('replacements_required') is not True):errors.append('HEADER_OR_SCOPE_INVALID')
 records=data.get('records',[]); ids=[]; repls=[]
 if not isinstance(records,list) or len(records)!=32:errors.append('REVIEW_COUNT_NOT_32');records=[]
 for rec in records:
  try:
   src=rec['original_test_id'];dst=rec['current_replacement_test_id']; ids.append(src);repls.append(dst)
   if rec['original_retained_unchanged'] is not True:raise ValueError('HISTORICAL_ORIGINAL_NOT_PRESERVED')
   if rec['disposition']!='RC1_HOLD_OR_PRE_PROMOTION_ASSERTION_SUPERSEDED_BY_REGULAR_BUILD':raise ValueError('INVALID_SCOPE')
   if len(rec['reason'])<160:raise ValueError('REASON_INSUFFICIENT')
   if sha_method(root,src)!=rec['original_ast_sha256']:raise ValueError('ORIGINAL_AST_DRIFT')
   if not sha_method(root,dst):raise ValueError('REPLACEMENT_MISSING')
  except (KeyError,TypeError,ValueError,StopIteration,SyntaxError,OSError,IndexError) as exc:
   errors.append('BROKEN_REPLACEMENT:'+str(rec.get('original_test_id'))+':'+str(exc))
 if len(ids)!=len(set(ids)):errors.append('DUPLICATE_TEST_ID')
 if len(set(repls))<5:errors.append('INSUFFICIENT_DISTINCT_CURRENT_REPLACEMENTS')
 return {'gate':'PASS' if not errors else 'FAIL','reviewed_originals':len(ids),
         'distinct_replacements':len(set(repls)), 'not_passed_historical_originals':len(ids),
         'errors':errors}
if __name__=='__main__':
 result=audit();print(json.dumps(result,indent=2));raise SystemExit(0 if result['gate']=='PASS' else 2)
