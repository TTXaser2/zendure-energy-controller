"""Synthetic independent release identity; never a final V18.3.0 release."""
import hashlib
import json
import pytest
from tools import verify_regular_field_release as gate

V='18.3.0'; B='v18.3.0-20261127'; M='V18_3_0_SOURCE_MANIFEST.sha256'; E='validation/V18_3_0_BUILD_EVIDENCE.json'

def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()

@pytest.fixture
def release(tmp_path):
    r=tmp_path/'installed';(r/'tools').mkdir(parents=True);(r/'validation').mkdir()
    (r/'version.py').write_text(f'APP_VERSION = "{V}"\nAPP_VERSION_LABEL = "V{V}"\nAPP_BUILD_ID = "{B}"\n')
    (r/'tools/install_zendure_controller.sh').write_text('ZEC_V18_3_0_RELEASE_HOLD=0\n'+f'EXPECTED_TARGET_VERSION="{V}"\nEXPECTED_TARGET_BUILD_ID="{B}"\nEXPECTED_SOURCE_VERSION="18.2.0"\nEXPECTED_SOURCE_BUILD_ID="v18.2.0-20261112"\nSOURCE_MANIFEST="{M}"\n')
    suite={'status':'PASS','tests':1,'subtests':0}
    (r/E).write_text(json.dumps({'format':'ZEC_BUILD_EVIDENCE_V1','release':{'version':V,'label':'V'+V,'build_id':B},'status':'PASS','test_file_count':1,'full_regression':suite,'resourcewarning_regression':{**suite,'warnings_mode':'error::ResourceWarning'}}))
    (r/'README.md').write_text('Synthetic immutable file')
    paths=sorted(p for p in r.rglob('*') if p.is_file())
    (r/M).write_text(''.join(f'{sha(p)}  ./{p.relative_to(r).as_posix()}\n' for p in paths))
    c={'schema':'ZEC_EXTERNAL_RELEASE_CONTRACT_V1','version':V,'build_id':B,'contract':{'manifest':M,'manifest_sha256':sha(r/M),'entry_count':len(paths),'evidence':E,'hold_key':'ZEC_V18_3_0_RELEASE_HOLD','source_version':'18.2.0','source_build_id':'v18.2.0-20261112','package_sha256':'a'*64}}
    p=tmp_path/'release_contract.json';p.write_text(json.dumps(c));return r,p,c

def audit(r,p,digest):return gate.audit(r,version=V,build_id=B,external_contract=p,external_contract_sha256=digest)

def test_explicit_external_anchor_only(release):
    r,p,c=release;(r/'config.json').write_text('unmanifested mutable fixture')
    assert gate.audit(r,version=V,build_id=B)['gate']=='RELEASE_HOLD'
    result=audit(r,p,sha(p));assert result['gate']=='ELIGIBLE_FOR_FIELD_TEST';assert result['verified_manifest_entries']==4;assert result['physical_care_effect']=='NOT_EVALUABLE'
    assert result['released_package_sha256']=='a'*64 and result['external_contract_sha256']==sha(p)

@pytest.mark.parametrize('fault',['missing_hash','wrong_hash','inside','symlink','wrong_version','wrong_build','wrong_manifest','wrong_guard','bad_entry_count','duplicate_key','legacy_override'])
def test_external_contract_fail_closed(release,fault):
    r,p,c=release;digest=sha(p)
    if fault=='missing_hash':digest=None
    elif fault=='wrong_hash':digest='b'*64
    elif fault=='inside':p2=r/'release_contract.json';p2.write_bytes(p.read_bytes());p=p2
    elif fault=='symlink':p2=p.parent/'alias';p2.symlink_to(p);p=p2
    elif fault=='duplicate_key':p.write_text(p.read_text().replace('"version":', '"version":"18.3.0","version":',1));digest=sha(p)
    elif fault=='legacy_override':
        assert gate.audit(r,version='18.2.0',build_id='v18.2.0-20261112',external_contract=p,external_contract_sha256=digest)['gate']=='RELEASE_HOLD';return
    else:
        if fault=='wrong_version':c['version']='18.4.0'
        elif fault=='wrong_build':c['build_id']='v18.3.0-20261126'
        elif fault=='wrong_manifest':c['contract']['manifest']='../manifest'
        elif fault=='wrong_guard':c['contract']['hold_key']='arbitrary'
        elif fault=='bad_entry_count':c['contract']['entry_count']=True
        p.write_text(json.dumps(c));digest=sha(p)
    assert audit(r,p,digest)['gate']=='RELEASE_HOLD'

@pytest.mark.parametrize('fault',['tampered_self_rehashed','unmanifested_evidence','hold','wrong_source'])
def test_release_payload_gate(release,fault):
    r,p,c=release;digest=sha(p)
    if fault=='tampered_self_rehashed':
        (r/'README.md').write_text('modified');(r/M).write_text('\n'.join(sha(r/'README.md')+'  ./README.md' if line.endswith('./README.md') else line for line in (r/M).read_text().splitlines())+'\n')
    else:
        if fault=='unmanifested_evidence':(r/M).write_text('\n'.join(line for line in (r/M).read_text().splitlines() if not line.endswith(E))+'\n');c['contract']['entry_count']-=1
        else:
            installer=r/'tools/install_zendure_controller.sh';text=installer.read_text();installer.write_text(text.replace('RELEASE_HOLD=0','RELEASE_HOLD=1') if fault=='hold' else text.replace('EXPECTED_SOURCE_VERSION="18.2.0"','EXPECTED_SOURCE_VERSION="18.1.1"'))
            (r/M).write_text('\n'.join(sha(installer)+'  ./tools/install_zendure_controller.sh' if line.endswith('./tools/install_zendure_controller.sh') else line for line in (r/M).read_text().splitlines())+'\n')
        c['contract']['manifest_sha256']=sha(r/M);p.write_text(json.dumps(c));digest=sha(p)
    assert audit(r,p,digest)['gate']=='RELEASE_HOLD'
