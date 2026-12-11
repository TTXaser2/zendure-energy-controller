# SPDX-License-Identifier: AGPL-3.0-or-later
"""Synthetic future version; no actual product version or publication approval."""
import hashlib
import json
from pathlib import Path
import shutil
import pytest
from tools import package_composition as c, publication_tree_contract as g, deployment_contract as d, delivery_identity_gate as delivery


def fixture(tmp_path, *, version='19.7.2', fault=None):
    build='v'+version+'-20261208'; prev='18.3.0'; prev_build='v18.3.0-20261201'
    slug='V'+version.replace('.','_'); evidence='validation/'+slug+'_BUILD_EVIDENCE.json'; manifest=slug+'_SOURCE_MANIFEST.sha256'; hold='ZEC_'+slug+'_RELEASE_HOLD'
    root=tmp_path/'source';root.mkdir();out=tmp_path/'out';out.mkdir();public=tmp_path/'public';public.mkdir()
    suite={'status':'PASS','tests':1,'subtests':0}
    ev={'format':d.BUILD_EVIDENCE_FORMAT,'release':{'version':version,'label':'V'+version,'build_id':build},'status':'PASS','test_file_count':1,'full_regression':suite,'resourcewarning_regression':{**suite,'warnings_mode':'error::ResourceWarning'}}
    if fault=='wrong_evidence':ev['release']['version']=prev
    if fault=='old_hold':hold='ZEC_V18_3_0_RELEASE_HOLD'
    files={'LICENSE':'synthetic license','README.md':'synthetic readme','version.py':f'APP_VERSION = "{version}"\nAPP_VERSION_LABEL = "V{version}"\nAPP_BUILD_ID = "{build}"\n',
           'tools/install_zendure_controller.sh':f'#!/bin/bash\n{hold}=0\nEXPECTED_TARGET_VERSION="{version}"\nEXPECTED_TARGET_BUILD_ID="{build}"\nEXPECTED_SOURCE_VERSION="{prev}"\nEXPECTED_SOURCE_BUILD_ID="{prev_build}"\nSOURCE_MANIFEST="{manifest}"\n',
           'tools/deployment_contract.py':'# synthetic fixture only\n',evidence:json.dumps(ev),'runtime.py':'# synthetic runtime\n'}
    for n,v in files.items():
        p=root/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(v);p.chmod(0o755 if n.endswith('.sh') else 0o644)
    assert d.build_source_manifest(root=root,manifest_name=manifest)['ok'];selected=set(files)|{manifest}
    (root/'validation/private.log').write_text('private synthetic fixture');inv=c.inventory(root)
    review={'schema':1,'review_id':'synthetic-future-version','scope':'FINAL_CANDIDATE','version':version,'build':build,'reference_sha256':'1'*64,'installer_files':{n:inv[n] for n in selected}}
    plan=c.create_plan(root,version=version,build=build,classification={n:{'disposition':'INSTALLER' if n in selected else 'EVIDENCE','reason':'synthetic'} for n in inv},required=selected)
    c.build_archive(root,out,plan,'installer');archive=out/c.archive_name(plan,'installer');sha=c.file_sha(archive)
    proof={'plan':plan,'review':review,'expected_review_sha256':hashlib.sha256(c.canonical_json(review)).hexdigest(),'archive_path':archive,'expected_archive_sha256':sha}
    for n in selected:
        dst=public/n;dst.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(root/n,dst)
    prior={n:g.blob_identity(public/n) for n in ('LICENSE','README.md')}
    snap={'head':'1'*40,'tree':g.tree_identity(prior),'truncated':False,'entries':[{'path':n,'oid':v['oid'],'mode':v['mode']} for n,v in prior.items()]}
    reviewed={n:{k:v for k,v in g.blob_identity(public/n).items() if k in ('sha256','size','mode')}|{'reason':'synthetic public review'} for n in selected}
    contract_path=tmp_path/'contract.json';contract_path.write_text(json.dumps({'schema':'ZEC_EXTERNAL_RELEASE_CONTRACT_V1','version':version,'build_id':build,'contract':{'manifest':manifest,'manifest_sha256':c.file_sha(root/manifest),'entry_count':len(files),'evidence':evidence,'hold_key':'ZEC_'+slug+'_RELEASE_HOLD','source_version':prev,'source_build_id':prev_build,'package_sha256':sha}}))
    record={'version':version,'build_id':build,'installer_sha256':sha,'installer_bytes':archive.stat().st_size,'external_contract_sha256':c.file_sha(contract_path)}
    old={'version':prev,'build_id':prev_build,'installer_sha256':'a'*64,'installer_bytes':123,'external_contract_sha256':'b'*64}
    register_path=tmp_path/'register.json';register_path.write_text(json.dumps({'schema':delivery.SCHEMA,'records':[old,record]}))
    return dict(root=public,reviewed=reviewed,snapshot=snap,expected_head=snap['head'],expected_tree=snap['tree'],remote_only_dispositions={},final_installer_proof=proof,contract_path=contract_path,contract_sha256=c.file_sha(contract_path),register_path=register_path,register_sha256=c.file_sha(register_path))


def test_registered_future_version_exact_tree_plan(tmp_path):
    kw=fixture(tmp_path);p=g.plan_registered_delivery_delta(**kw)
    b=p['delivery_identity_binding'];assert b['decision']=='EXACT_RETRY' and b['record']['version']=='19.7.2'
    assert b['record']['installer_sha256']==p['final_installer_evidence_binding']['installer_sha256']
    assert p['final_installer_evidence_binding']['path']=='validation/V19_7_2_BUILD_EVIDENCE.json'
    assert not p['remote_write_authorized'] and p['status']=='LOCAL_PLAN_ONLY'
    snap={'head':'2'*40,'tree':p['desired_tree'],'truncated':False,'entries':[{'path':r['path'],'oid':r['after']['oid'],'mode':r['after']['mode']} for r in p['changes'] if r['after']]}
    assert g.verify_post_merge(snap,expected_commit='2'*40,plan=p)['publication_gate']=='NOT_EVALUATED'


@pytest.mark.parametrize('fault',['wrong_evidence','old_hold','unregistered','registered_bytes','register_pin','contract_pin','proof_pin','archive_drift','public_drift','remote_drift','private_extra'])
def test_registered_publication_fail_closed(tmp_path,fault):
    kw=fixture(tmp_path,fault=fault);proof=kw['final_installer_proof']
    if fault in ('unregistered','registered_bytes'):
        p=kw['register_path'];r=json.loads(p.read_text())
        if fault=='unregistered':r['records'].pop()
        else:r['records'][-1]['installer_sha256']='0'*64
        p.write_text(json.dumps(r));kw['register_sha256']=c.file_sha(p)
    elif fault=='register_pin':kw['register_sha256']='0'*64
    elif fault=='contract_pin':kw['contract_sha256']='0'*64
    elif fault=='proof_pin':proof['expected_archive_sha256']='0'*64
    elif fault=='archive_drift':
        with proof['archive_path'].open('ab') as f:f.write(b'tamper')
    elif fault=='public_drift':(kw['root']/'runtime.py').write_text('changed')
    elif fault=='remote_drift':kw['expected_head']='9'*40
    elif fault=='private_extra':
        n='validation/private.log';(kw['root']/n).write_text('private');kw['reviewed'][n]={k:v for k,v in g.blob_identity(kw['root']/n).items() if k in ('sha256','size','mode')}|{'reason':'synthetic'}
    with pytest.raises(ValueError):g.plan_registered_delivery_delta(**kw)
