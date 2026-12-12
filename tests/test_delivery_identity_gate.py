"""REL-001 synthetic complete release shape. No real release approval or delivery."""
import hashlib
import json
from pathlib import Path
import stat
import zipfile

import pytest
from tools import delivery_identity_gate as gate

V='18.3.1'; B='v18.3.1-20261208'; PREV='18.3.0'; PB='v18.3.0-20261201'


def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path, obj):
    path.write_text(json.dumps(obj, sort_keys=True)+'\n')
    return path


def fixture_record(version=PREV,build=PB):
    return {'version':version,'build_id':build,'installer_sha256':'a'*64,
            'installer_bytes':123,'external_contract_sha256':'b'*64}


def package(tmp_path, *, version=V, build=B, source=PREV, source_build=PB, fault=None):
    slug='V'+version.replace('.','_'); stem='zendure_controller_v'+version.replace('.','_'); m=slug+'_SOURCE_MANIFEST.sha256'; e='validation/'+slug+'_BUILD_EVIDENCE.json'; key='ZEC_'+slug+'_RELEASE_HOLD'
    suite={'status':'PASS','tests':1,'subtests':0}
    files={'version.py':f'APP_VERSION = "{version}"\nAPP_VERSION_LABEL = "V{version}"\nAPP_BUILD_ID = "{build}"\n'.encode(),
           'tools/install_zendure_controller.sh':(f'{key}={1 if fault=="hold" else 0}\nEXPECTED_TARGET_VERSION="{version}"\nEXPECTED_TARGET_BUILD_ID="{build}"\nEXPECTED_SOURCE_VERSION="{source}"\nEXPECTED_SOURCE_BUILD_ID="{source_build}"\nSOURCE_MANIFEST="{m}"\n').encode(),
           e:json.dumps({'format':'ZEC_BUILD_EVIDENCE_V1','release':{'version':version,'label':'V'+version,'build_id':build},'status':'PASS','test_file_count':1,'full_regression':suite,'resourcewarning_regression':{**suite,'warnings_mode':'error::ResourceWarning'}}).encode(),
           'README.md':b'fixture only'}
    manifest=''.join(hashlib.sha256(data).hexdigest()+'  ./'+name+'\n' for name,data in sorted(files.items())).encode()
    files[m]=manifest
    if fault=='unmanifested': files['other']=b'extra'
    if fault=='tamper': files['README.md']=b'changed'
    if fault=='unsafe': files['../outside']=b'escape'
    archive=tmp_path/(stem+'.zip')
    with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
        for name,data in files.items():
            info=zipfile.ZipInfo(stem+'/'+name);info.create_system=3;info.external_attr=(stat.S_IFREG|0o644)<<16
            z.writestr(info,data)
    contract={'schema':'ZEC_EXTERNAL_RELEASE_CONTRACT_V1','version':version,'build_id':build,'contract':{'manifest':m,'manifest_sha256':hashlib.sha256(manifest).hexdigest(),'entry_count':4,'evidence':e,'hold_key':key,'source_version':source,'source_build_id':source_build,'package_sha256':sha(archive)}}
    c=write(tmp_path/'contract.json',contract)
    return archive,c


def arguments(tmp_path,**kwargs):
    archive,c=package(tmp_path,**kwargs)
    r=write(tmp_path/'register.json',{'schema':gate.SCHEMA,'records':[fixture_record()]})
    return dict(archive=archive,contract_path=c,contract_sha256=sha(c),register_path=r,register_sha256=sha(r),version=kwargs.get('version',V),build_id=kwargs.get('build',B),intent='new')


def test_new_patch_identity_proposed_not_authorized(tmp_path):
    kw=arguments(tmp_path);before={p.name:sha(p) for p in tmp_path.iterdir()}
    result=gate.verify_delivery(**kw)
    assert result['gate']=='PASS',result
    assert result['decision']=='NEW_IDENTITY' and result['register_update_required']
    assert not result['delivery_authorized'] and result['release_gate']=='NOT_EVALUATED'
    assert result['verified_manifest_entries']==4
    assert result['proposed_register']['records'][0]==fixture_record()
    assert result['proposed_register']['records'][1]['installer_sha256']==sha(kw['archive'])
    assert before=={p.name:sha(p) for p in tmp_path.iterdir()}


def test_exact_retry_after_external_register_update(tmp_path):
    kw=arguments(tmp_path);first=gate.verify_delivery(**kw);assert first['gate']=='PASS',first
    write(kw['register_path'],first['proposed_register']);kw['register_sha256']=sha(kw['register_path'])
    assert gate.verify_delivery(**kw)['gate']=='FAIL'
    kw['intent']='retry';result=gate.verify_delivery(**kw)
    assert result['gate']=='PASS' and result['decision']=='EXACT_RETRY' and result['proposed_register'] is None
    # Same version and build, but any different bytes: fail.
    with kw['archive'].open('ab') as f:f.write(b'extra')
    assert gate.verify_delivery(**kw)['errors']==['VERSION_ALREADY_ALLOCATED_DIFFERENT_BYTES_OR_BUILD']


@pytest.mark.parametrize('version,build',[(PREV,PB),(PREV,'v18.3.0-20261208'),('18.2.9','v18.2.9-20261208')])
def test_version_not_new_or_build_only_rejected(tmp_path,version,build):
    kw=arguments(tmp_path,version=version,build=build,source='18.2.0',source_build='v18.2.0-20261112')
    assert gate.verify_delivery(**kw)['gate']=='FAIL'


@pytest.mark.parametrize('fault',['hold','unmanifested','tamper','unsafe'])
def test_real_zip_content_gate(tmp_path,fault):
    kw=arguments(tmp_path,fault=fault)
    r=gate.verify_delivery(**kw);assert r['gate']=='FAIL',r
    assert not r['delivery_authorized']


@pytest.mark.parametrize('fault',['register_pin','register_duplicate','register_out_of_order','register_empty','register_json_duplicate','contract_pin','contract_package_sha','source_version','retry_unregistered','invalid_build','package_name'])
def test_fail_closed_inputs(tmp_path,fault):
    kw=arguments(tmp_path)
    if fault=='register_pin':kw['register_sha256']='0'*64
    elif fault.startswith('register_'):
        p=kw['register_path'];d=json.loads(p.read_text())
        if fault=='register_duplicate':d['records']*=2
        elif fault=='register_empty':d['records']=[]
        elif fault=='register_out_of_order':d['records'].append(fixture_record('18.2.0','v18.2.0-20261112'))
        if fault=='register_json_duplicate':p.write_text('{"schema":"'+gate.SCHEMA+'","schema":"'+gate.SCHEMA+'","records":[]}')
        else:write(p,d)
        kw['register_sha256']=sha(p)
    elif fault=='contract_pin':kw['contract_sha256']='0'*64
    elif fault in ('contract_package_sha','source_version'):
        p=kw['contract_path'];d=json.loads(p.read_text())
        if fault=='contract_package_sha':d['contract']['package_sha256']='0'*64
        else:d['contract'].update(source_version=V,source_build_id=B)
        write(p,d);kw['contract_sha256']=sha(p)
    elif fault=='retry_unregistered':kw['intent']='retry'
    elif fault=='invalid_build':kw['build_id']='v18.3.0-20261208'
    elif fault=='package_name':p=kw['archive'];q=p.with_name('wrong.zip');p.rename(q);kw['archive']=q
    assert gate.verify_delivery(**kw)['gate']=='FAIL'


def test_numeric_version_order_and_retry_old_known_identity():
    old=fixture_record('18.9.9','v18.9.9-20261201');new=fixture_record('18.10.0','v18.10.0-20261208');new['installer_sha256']='c'*64
    assert gate.compare_identity({'records':[old]},new,intent='new')=='NEW_IDENTITY'
    assert gate.compare_identity({'records':[old,new]},old,intent='retry')=='EXACT_RETRY'
