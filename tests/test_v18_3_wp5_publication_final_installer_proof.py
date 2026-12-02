# SPDX-License-Identifier: AGPL-3.0-or-later
"""Synthetic fixtures only: final A7/ GH3 build-evidence identity, not release QA."""
import hashlib
import json
from pathlib import Path
import shutil
import pytest
from tools import package_composition as c, publication_tree_contract as g, deployment_contract as d

E='validation/V18_3_0_BUILD_EVIDENCE.json';M='V18_3_0_SOURCE_MANIFEST.sha256';BUILD='synthetic-fixture-only'

def fixture(tmp_path, fault=None):
    root=tmp_path/'source'; root.mkdir(); out=tmp_path/'out';out.mkdir();public=tmp_path/'public';public.mkdir()
    evidence={'format':d.BUILD_EVIDENCE_FORMAT,'release':{'version':'18.3.0','label':'V18.3.0','build_id':BUILD},'status':'PASS','test_file_count':1,'full_regression':{'status':'PASS','tests':1,'subtests':0},'resourcewarning_regression':{'status':'PASS','tests':1,'subtests':0,'warnings_mode':'error::ResourceWarning'}}
    if fault=='negative_evidence':evidence['status']='BLOCKED'
    if fault=='wrong_evidence_version':evidence['release']['version']='18.2.0'
    version='18.2.0' if fault=='wrong_version' else '18.3.0'
    files={'LICENSE':'synthetic license','README.md':'synthetic readme','version.py':f'APP_VERSION = "{version}"\nAPP_VERSION_LABEL = "V18.3.0"\nAPP_BUILD_ID = "{BUILD}"\n','tools/install_zendure_controller.sh':'#!/bin/bash\nZEC_V18_3_0_RELEASE_HOLD='+('1' if fault=='held' else '0')+'\n','tools/deployment_contract.py':'# fixture not executed\n',E:json.dumps(evidence),'runtime.py':'# synthetic runtime\n'}
    for n,v in files.items():
        p=root/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(v);p.chmod(0o755 if n.endswith('.sh') else 0o644)
    assert d.build_source_manifest(root=root,manifest_name=M)['ok']
    if fault=='manifest':(root/M).write_text('bad manifest\n')
    selected=set(files)|{M};(root/'validation/private.log').write_text('synthetic private')
    inv=c.inventory(root);review={'schema':1,'review_id':'synthetic-not-release','scope':'QA_CANDIDATE' if fault=='qa_scope' else 'FINAL_CANDIDATE','version':'18.3.0','build':BUILD,'reference_sha256':'1'*64,'installer_files':{n:inv[n] for n in sorted(selected)}}
    plan=c.create_plan(root,version='18.3.0',build=BUILD,classification={n:{'disposition':'INSTALLER' if n in selected else 'EVIDENCE','reason':'synthetic fixture'} for n in inv},required=selected)
    c.build_archive(root,out,plan,'installer');archive=out/c.archive_name(plan,'installer')
    proof={'plan':plan,'review':review,'expected_review_sha256':hashlib.sha256(c.canonical_json(review)).hexdigest(),'archive_path':archive,'expected_archive_sha256':c.file_sha(archive)}
    for n in selected:
        dst=public/n;dst.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(root/n,dst)
    prior={n:g.blob_identity(public/n) for n in ('README.md','LICENSE')};snap={'head':'1'*40,'tree':g.tree_identity(prior),'truncated':False,'entries':[{'path':n,'oid':v['oid'],'mode':v['mode']} for n,v in prior.items()]}
    return public,snap,selected,proof

def invoke(public,snap,paths,proof):
    reviewed={n:{k:v for k,v in g.blob_identity(public/n).items() if k in ('sha256','size','mode')}|{'reason':'synthetic fixture'} for n in paths}
    return g.plan_delta(public,reviewed,snap,expected_head=snap['head'],expected_tree=snap['tree'],remote_only_dispositions={},final_installer_proof=proof)

def test_exact_final_installer_binding_only(tmp_path):
    public,snap,paths,proof=fixture(tmp_path); result=invoke(public,snap,paths,proof)
    assert result['final_installer_evidence_binding']['identity_check']=='PASS'
    assert result['final_installer_evidence_binding']['release_gate']=='NOT_EVALUATED'
    assert result['remote_write_authorized'] is False
    assert next(r for r in result['changes'] if r['path']==E)['action']=='ADD'
    with pytest.raises(ValueError,match='PRIVATE'):invoke(public,snap,paths,None)

@pytest.mark.parametrize('fault',['qa_scope','negative_evidence','wrong_evidence_version','wrong_version','held','manifest','anchor','review_hash','public_bytes','public_mode','missing_member','private_extra','archive_tamper','review_drift','plan_identity','plan_required'])
def test_final_evidence_bridge_fails_closed(tmp_path,fault):
    public,snap,paths,proof=fixture(tmp_path,fault)
    if fault=='anchor':proof['expected_archive_sha256']='0'*64
    elif fault=='review_hash':proof['expected_review_sha256']='0'*64
    elif fault=='public_bytes':(public/'runtime.py').write_text('changed')
    elif fault=='public_mode':(public/'runtime.py').chmod(0o755)
    elif fault=='missing_member':paths.remove('runtime.py')
    elif fault=='private_extra':
        (public/'validation/private.log').write_text('new private');paths.add('validation/private.log')
    elif fault=='archive_tamper':
        with proof['archive_path'].open('ab') as f:f.write(b'tamper')
    elif fault=='review_drift':
        proof['review']['installer_files']['runtime.py']['sha256']='0'*64
        proof['expected_review_sha256']=hashlib.sha256(c.canonical_json(proof['review'])).hexdigest()
    elif fault=='plan_identity':proof['plan']['build']='other'
    elif fault=='plan_required':proof['plan']['required'].remove('runtime.py')
    with pytest.raises(ValueError):invoke(public,snap,paths,proof)
