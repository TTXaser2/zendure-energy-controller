#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Run V18.2.0 regular-build applicable inherited suite; no release PASS.

99 V18.1.1 historical exclusions are separately revalidated (93/99 reviewed;
6 genuinely pending release requirements). Seven *additional* V18.1.1-only
release tests are source-fingerprinted and bound to real V18.2.0 pytest tests.
Both sets stay present. A separate exact and source-hashed 26-RC1-only
manifest binds original tests to regular-build replacements. Release remains HOLD.
"""
from __future__ import annotations
import argparse, ast, hashlib, json, os, sys, unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
for path in (ROOT,ROOT/'tools',ROOT/'tests'):
    if str(path) not in sys.path: sys.path.insert(0,str(path))
CONTRACT=ROOT/'validation/V18_2_0_CP32_SEVEN_INHERITED_RELEASE_ASSERTIONS.json'


def method_sha(file: Path, method: str, cls: str|None=None) -> str:
    tree=ast.parse(file.read_text(encoding='utf-8'))
    nodes=tree.body
    if cls:
        nodes=next(n for n in nodes if isinstance(n,ast.ClassDef) and n.name==cls).body
    fn=next(n for n in nodes if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==method)
    return hashlib.sha256(ast.dump(fn,include_attributes=False).encode()).hexdigest()


def audit_seven(data: dict, root: Path=ROOT) -> dict:
    errors=[]; reviewed=[]
    if data.get('schema')!='ZEC_V18_2_0_INHERITED_SEVEN_APPLICABILITY_V1' or data.get('release')!='18.2.0':
        errors.append('SCHEMA_OR_RELEASE_MISMATCH')
    records=data.get('records')
    if not isinstance(records,list) or len(records)!=7 or data.get('expected_original_tests')!=7:
        errors.append('INVENTORY_COUNT')
        records=records if isinstance(records,list) else []
    ids=[]
    for rec in records:
        if not isinstance(rec,dict):errors.append('INVALID_RECORD');continue
        try:
            oid=rec['original_test_id'];ids.append(oid)
            for key in ('original_source','replacement_source'):
                path=Path(rec[key]);
                if path.is_absolute() or '..' in path.parts or path.parts[0]!='tests':raise ValueError('UNSAFE_SOURCE_PATH')
            opath=root/rec['original_source'];rpath=root/rec['replacement_source']
            assert oid=='tests.'+Path(rec['original_source']).stem+'.'+rec['original_class']+'.'+rec['original_method']
            assert opath.is_file() and rpath.is_file()
            assert method_sha(opath,rec['original_method'],rec['original_class'])==rec['original_method_sha256']
            assert method_sha(rpath,rec['replacement_function'])==rec['replacement_method_sha256']
            assert rec['final_release_evidence']=='RELEASE_HOLD'
            assert rec['current_rc1_test']=='PYTEST_SEPARATE'
            assert len(rec['rationale'])>=35
            reviewed.append(oid)
        except (KeyError,TypeError,ValueError,SyntaxError,StopIteration,AssertionError,OSError,IndexError) as exc:
            errors.append('INVALID_METHOD_BINDING:'+str(rec.get('original_test_id')))
    if len(set(ids))!=len(ids):errors.append('DUPLICATE_TEST_ID')
    if data.get('final_release_status')!='RELEASE_HOLD' or data.get('original_test_bodies_preserved') is not True:
        errors.append('ILLEGAL_RELEASE_CLAIM')
    return {'inventory_gate':'PASS' if not errors else 'FAIL','errors':errors,'reviewed_seven':len(reviewed),
            'excluded_candidate_only_ids':reviewed,'release_gate':'RELEASE_HOLD'}


def flatten(s):
    for test in s:
        if isinstance(test,unittest.TestSuite):yield from flatten(test)
        else:yield test

class Counter(unittest.TextTestResult):
    def __init__(self,*a,**kw):super().__init__(*a,**kw);self.subtests=0
    def addSubTest(self,test,subtest,err):
        self.subtests+=1
        return super().addSubTest(test,subtest,err)


def run(argv=None):
    pa=argparse.ArgumentParser(description=__doc__)
    pa.add_argument('--shards',type=int,default=1)
    pa.add_argument('--index',type=int,default=0)
    pa.add_argument('--audit-only',action='store_true')
    pa.add_argument('--output',type=Path)
    args=pa.parse_args(argv)
    if args.shards<1 or not 0<=args.index<args.shards:pa.error('invalid sharding')
    os.chdir(ROOT)
    data=json.loads(CONTRACT.read_text())
    audit=audit_seven(data)
    if audit['inventory_gate']!='PASS':
        print('V18_2_0_SEVEN_AUDIT='+json.dumps(audit));return 3
    from tools.audit_v18_2_0_test_applicability import evaluate, discover_identifiers
    legacy_path=ROOT/'validation/V18_1_1_RELEASE_APPLICABILITY.json'
    legacy=json.loads(legacy_path.read_text())
    review=json.loads((ROOT/'validation/V18_2_0_RELEASE_APPLICABILITY_REVIEW.json').read_text())
    review_result=evaluate(review,legacy,source_sha256=hashlib.sha256(legacy_path.read_bytes()).hexdigest(),available_ids=discover_identifiers())
    if review_result['inventory_gate']!='PASS' or review_result['pending_review']!=6:
        print('V18_2_0_HISTORICAL_REVIEW_INVALID='+json.dumps(review_result));return 3
    from tools.audit_v18_2_0_regular_test_applicability import audit as rc1_phase_audit, PATH as RC1_PHASE_PATH
    phase=rc1_phase_audit(ROOT)
    if phase['gate']!='PASS' or phase['original_rc1_only']!=26:
        print('REGULAR_BUILD_RC1_APPLICABILITY_INVALID='+json.dumps(phase));return 3
    phase_data=json.loads((ROOT/RC1_PHASE_PATH).read_text(encoding='utf8'))
    phase_ids=set()
    for rec in phase_data['records']:
        pieces=rec['original_test_id'].split('::')
        if len(pieces)==3:
            phase_ids.add('tests.'+Path(pieces[0]).stem+'.'+pieces[1]+'.'+pieces[2])
    if len(phase_ids)!=6:
        print('REGULAR_BUILD_UNITTEST_PHASE_INVENTORY_DRIFT',len(phase_ids));return 3
    if args.audit_only:
        result={'status':'PASS','audit_seven':audit,'historical_review':{'reviewed':review_result['reviewed'],'pending':review_result['pending_review']},'rc1_phase_only':{'reviewed':26,'unittest_originals':6},'release_gate':'RELEASE_HOLD'}
        if args.output:args.output.write_text(json.dumps(result,indent=2)+'\n')
        print('V18_2_0_APPLICABLE_INHERITED_AUDIT='+json.dumps(result));return 0
    legacy_ids={x['source'] for x in legacy['excluded']}
    seven={x['original_test_id'] for x in data['records']}
    suite=unittest.defaultTestLoader.discover(str(ROOT/'tests'),pattern='test_*.py',top_level_dir=str(ROOT))
    selected=[];omitted_legacy=[];omitted_seven=[];omitted_rc1=[]
    for test in flatten(suite):
        fullname=test.__class__.__module__+'.'+test.__class__.__name__+'.'+test._testMethodName
        normalized=fullname.removeprefix('tests.')
        if fullname in legacy_ids or normalized in legacy_ids:
            omitted_legacy.append(normalized)
        elif fullname in seven or 'tests.'+normalized in seven:
            omitted_seven.append(fullname)
        elif fullname in phase_ids:
            omitted_rc1.append(fullname)
        else:selected.append(test)
    if len(omitted_legacy)!=99 or len(set(omitted_legacy))!=99 or len(omitted_seven)!=7 or len(set(omitted_seven))!=7 or len(omitted_rc1)!=6 or set(omitted_rc1)!=phase_ids:
        print('INHERITED_TEST_CONTRACT_DRIFT',len(omitted_legacy),len(omitted_seven),len(omitted_rc1));return 3
    total=len(selected)
    tests=selected[args.index::args.shards]
    result=unittest.TextTestRunner(verbosity=1,resultclass=Counter).run(unittest.TestSuite(tests))
    report={'scope':'V18_2_0_REGULAR_APPLICABLE_INHERITED_TESTS','status':'PASS' if result.wasSuccessful() else 'FAIL',
            'total_candidate_applicable_tests':total,'tests':result.testsRun,'subtests':result.subtests,'errors':len(result.errors),
            'failures':len(result.failures),'shards':args.shards,'index':args.index,
            'old_99_inherited_tests_excluded_under_individual_review':99,'old_seven_release_only_excluded_under_individual_review':7,
            'old_26_rc1_phase_only_originals_preserved':26,
            'unittest_phase_only_omitted_with_source_and_replacements':6,
            'v18_2_0_pytest_tests_separate':'REQUIRED','release_gate':'RELEASE_HOLD',
            'warnings_mode':'error::ResourceWarning' if 'error::ResourceWarning' in sys.warnoptions else 'default'}
    if args.output:args.output.write_text(json.dumps(report,indent=2)+'\n')
    print('V18_2_0_REGULAR_APPLICABLE_QA='+json.dumps(report))
    return 0 if result.wasSuccessful() else 1

if __name__=='__main__':raise SystemExit(run())
