# SPDX-License-Identifier: AGPL-3.0-or-later
"""Synthetic release fixtures only; no real release or network access."""
import base64
import hashlib
import json
from pathlib import Path
import subprocess
import zipfile

import pytest
from tools import render_release_notes as n, delivery_identity_gate as d
from tools import release_notes_contract as notes
from tests.test_delivery_identity_gate import V, B, PREV, PB, fixture_record, package

ROOT=Path(__file__).resolve().parents[1]
PNG=base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4nGNwaDjwHwAFBAKAPJ4DgAAAAABJRU5ErkJggg==')


def sha(raw):return hashlib.sha256(raw).hexdigest()
def dump(path,obj):
    path.write_text(json.dumps(obj,ensure_ascii=False,sort_keys=True)+'\n');return sha(path.read_bytes())


def fixture(tmp):
    assets=tmp/'assets';assets.mkdir();public=tmp/'public';public.mkdir()
    archive,contract=package(assets); c=json.loads(contract.read_text()); slug='V'+V.replace('.','_'); prefix='zendure_controller_v'+V.replace('.','_')+'/'
    with zipfile.ZipFile(archive) as z:files={i.filename[len(prefix):]:z.read(i) for i in z.infolist()}
    source=(ROOT/'tools/install_zendure_controller.sh').read_text(); old=notes.installer_contract(source)
    replacements={'EXPECTED_VERSION_ARG':'v'+V.replace('.','_'),'EXPECTED_SOURCE_VERSION':PREV,
                  'EXPECTED_SOURCE_BUILD_ID':PB,'EXPECTED_TARGET_VERSION':V,'EXPECTED_TARGET_BUILD_ID':B,
                  'SOURCE_MANIFEST':slug+'_SOURCE_MANIFEST.sha256'}
    for key,value in replacements.items():source=source.replace(f'{key}="{old[key]}"',f'{key}="{value}"',1)
    oldkey='ZEC_V'+old['version'].replace('.','_')+'_RELEASE_HOLD'
    source=source.replace(oldkey,'ZEC_'+slug+'_RELEASE_HOLD')
    # This synthetic registered release represents an already approved package,
    # not the held development candidate from which the script is copied.
    key='ZEC_'+slug+'_RELEASE_HOLD'
    assert source.count(key+'=1') + source.count(key+'=0') == 1
    source=source.replace(key+'=1',key+'=0',1)
    files['tools/install_zendure_controller.sh']=source.encode()
    for rel in n.DOCUMENTS:
        raw=('Synthetic documentation only '+rel+'\n').encode();files[rel]=raw;target=public/rel;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(raw)
    files['docs/ZEC_Technisches_Datenblatt.release.json']=json.dumps(dict(release_version=V,release_label='V'+V,build_id=B,
            release_hold=False,pdf_sha256=sha(files[n.DOCUMENTS[2]]),docx_sha256=sha(files[n.DOCUMENTS[3]]))).encode()
    manifest=c['contract']['manifest'];files.pop(manifest)
    c['contract']['entry_count']=len(files)
    files[manifest]=''.join(sha(raw)+'  ./'+rel+'\n' for rel,raw in sorted(files.items())).encode()
    c['contract']['manifest_sha256']=sha(files[manifest])
    with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
        for rel,raw in files.items():
            info=zipfile.ZipInfo(prefix+rel);info.create_system=3;info.external_attr=0o100644<<16;z.writestr(info,raw)
    c['contract']['package_sha256']=sha(archive.read_bytes()); cpath=tmp/'contract.json';cpin=dump(cpath,c)
    rec=dict(version=V,build_id=B,installer_sha256=c['contract']['package_sha256'],installer_bytes=archive.stat().st_size,external_contract_sha256=cpin)
    rp=tmp/'register.json';rpin=dump(rp,dict(schema=d.SCHEMA,records=[fixture_record(),rec]))
    (assets/(archive.name+'.sha256')).write_text(rec['installer_sha256']+'  '+archive.name+'\n')
    checks=[dict(id=k,status='PASS') for k in ('release_identity','release_datasheet','health','controller_readiness_acceptance','install_report','rollback_backup_integrity')]
    checks.append(dict(id='regular_release_readiness',status='PASS',readiness=dict(gate='ELIGIBLE_FOR_FIELD_TEST',candidate=dict(version=V,build_id=B),released_package_sha256=rec['installer_sha256'],external_contract_sha256=cpin)))
    checks.append(dict(id='battery_care_physical_effect',status='WARN'))
    field=dict(format='ZEC_'+slug+'_FIELD_ACCEPTANCE_V1',release=dict(version=V,label='V'+V,build_id=B),status='PASS',failure_count=0,warning_count=1,checks=checks,physical_care_effect='NOT_EVALUABLE',physical_manufacturer_calibration='NOT_EVALUABLE',commands_published_by_this_tool=0,configuration_mutations_by_this_tool=0,rollback_execution_by_this_tool=False)
    fp=tmp/'field.json';fpin=dump(fp,field)
    screenshots=[]
    for role in ('status','graph','settings'):
        name='ZEC_'+slug+'_'+role.upper()+'.png';(assets/name).write_bytes(PNG);target=public/'docs/releases'/('v'+V)/'screenshots'/name;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(PNG)
        screenshots.append(dict(name=name,role=role,caption='Synthetische '+role+'-Ansicht',sha256=sha(PNG),size=len(PNG)))
    review=dict(schema=n.SCHEMA,record=rec,repository='fixture/private-test',title='Synthetisches Testpaket',release_date='2026-12-09',field_report_sha256=fpin,manual_version='13.0.2',screenshots=screenshots)
    review.update({k:['Synthetisch geprüfter Text für '+k] for k in n.SECTIONS})
    rev=tmp/'review.json';revpin=dump(rev,review)
    return dict(archive=archive,contract_path=cpath,contract_sha256=cpin,register_path=rp,register_sha256=rpin,version=V,build_id=B,review_path=rev,review_sha256=revpin,field_path=fp,field_sha256=fpin,public_root=public,asset_root=assets)


def test_exact_release_notes_and_bash_binding(tmp_path):
    kw=fixture(tmp_path);raw,report=n.render_release_notes(**kw);body=raw.decode()
    assert report['notes']['sha256']==sha(raw) and report['notes']['size']==len(raw)
    assert report['status']=='NOTES_BYTES_RENDERED' and report['publication_gate']=='NOT_EVALUATED' and not report['remote_write_authorized']
    assert report['field']['status']=='PASS_WITH_WARNINGS' and report['field']['warnings']==1
    assert 'historische Referenz, kein aktuelles Bedienhandbuch' in body and 'NOT_EVALUABLE' in body
    assert f'Build: `{B}`' in body and f'V{PREV}, Build `{PB}`' in body
    assert f'/blob/v{V}/docs/ZEC_Technisches_Datenblatt.pdf' in body
    assert f'raw.githubusercontent.com/fixture/private-test/v{V}/docs/releases/v{V}/screenshots/' in body
    blocks=body.split('```bash\n')[1:];assert len(blocks)==2
    for i,block in enumerate(blocks):
        shell=block.split('```')[0];assert shell.count('--fresh-install')==(1 if i==0 else 0)
        assert subprocess.run(['bash','-n'],input=shell,text=True,capture_output=True).returncode==0
    assert n.render_release_notes(**kw)==(raw,report)
    assert not (kw['asset_root']/report['notes']['name']).exists()


@pytest.mark.parametrize('bad',['review_pin','wrong_record','empty_section','placeholder','arbitrary_link','field_pin','field_identity','field_package','field_contract','field_fail','field_warning_count','field_missing_check','field_duplicate_check','field_physical_claim','field_mutation','missing_image','wrong_image_name','wrong_image_role','image_content','image_repo_drift','missing_doc','doc_drift','sidecar','installer_drift','bad_register'])
def test_fail_closed_before_notes_output(tmp_path,bad):
    kw=fixture(tmp_path);review=json.loads(kw['review_path'].read_text());field=json.loads(kw['field_path'].read_text())
    if bad=='review_pin':kw['review_sha256']='0'*64
    elif bad=='wrong_record':review['record']['build_id']='wrong'
    elif bad=='empty_section':review['changes']=[]
    elif bad=='placeholder':review['changes']=['TODO']
    elif bad=='arbitrary_link':review['description']=['https://example.invalid/']
    elif bad=='field_pin':kw['field_sha256']='0'*64;review['field_report_sha256']='0'*64
    elif bad.startswith('field_'):
        if bad=='field_identity':field['release']['version']='0.0.0'
        elif bad=='field_package':field['checks'][-2]['readiness']['released_package_sha256']='0'*64
        elif bad=='field_contract':field['checks'][-2]['readiness']['external_contract_sha256']='0'*64
        elif bad=='field_fail':field['status']='FAIL'
        elif bad=='field_warning_count':field['warning_count']=0
        elif bad=='field_missing_check':field['checks']=[r for r in field['checks'] if r['id']!='health']
        elif bad=='field_duplicate_check':field['checks'].append(field['checks'][0])
        elif bad=='field_physical_claim':field['physical_care_effect']='PASS'
        elif bad=='field_mutation':field['commands_published_by_this_tool']=1
        kw['field_sha256']=dump(kw['field_path'],field);review['field_report_sha256']=kw['field_sha256']
    elif bad=='missing_image':review['screenshots'].pop()
    elif bad=='wrong_image_name':review['screenshots'][0]['name']='ZEC_V0_0_0_STATUS.png'
    elif bad=='wrong_image_role':review['screenshots'][0]['role']='graph'
    elif bad=='image_content':(kw['asset_root']/review['screenshots'][0]['name']).write_bytes(b'changed')
    elif bad=='image_repo_drift':(kw['public_root']/'docs/releases'/('v'+V)/'screenshots'/review['screenshots'][0]['name']).write_bytes(b'changed')
    elif bad=='missing_doc':(kw['public_root']/n.DOCUMENTS[0]).unlink()
    elif bad=='doc_drift':(kw['public_root']/n.DOCUMENTS[2]).write_bytes(b'changed')
    elif bad=='sidecar':(kw['asset_root']/(kw['archive'].name+'.sha256')).write_text('wrong')
    elif bad=='installer_drift':
        with kw['archive'].open('ab') as f:f.write(b'extra')
    elif bad=='bad_register':kw['register_sha256']='0'*64
    if bad!='review_pin':kw['review_sha256']=dump(kw['review_path'],review)
    with pytest.raises((ValueError,OSError,KeyError)):n.render_release_notes(**kw)
    assert not list(kw['asset_root'].glob('*.md'))


def test_cli_never_overwrites_approved_notes(tmp_path):
    kw=fixture(tmp_path);args=['python','-m','tools.render_release_notes']
    for k,v in kw.items():args.extend(['--'+k.replace('_','-'),str(v)])
    result=subprocess.run(args,cwd=ROOT,text=True,capture_output=True,timeout=20)
    assert result.returncode==0,result.stdout+result.stderr
    report=json.loads(result.stdout);p=kw['asset_root']/report['notes']['name'];raw=p.read_bytes()
    assert sha(raw)==report['notes']['sha256']
    result=subprocess.run(args,cwd=ROOT,text=True,capture_output=True,timeout=20)
    assert result.returncode==1 and p.read_bytes()==raw


def test_first_install_setup_scope_is_not_running_controller_acceptance(tmp_path):
    kw=fixture(tmp_path); field=json.loads(kw['field_path'].read_text()); review=json.loads(kw['review_path'].read_text())
    field['phase']='first-install'
    field['checks']=[r for r in field['checks'] if r['id'] not in ('health','controller_readiness_acceptance','install_report','rollback_backup_integrity')]
    field['checks'] += [dict(id=k,status='PASS') for k in ('health_first_install','install_report_first_install','first_install_runtime','first_install_bootstrap')]
    def repin():
        kw['field_sha256']=dump(kw['field_path'],field);review['field_report_sha256']=kw['field_sha256'];kw['review_sha256']=dump(kw['review_path'],review)
    repin();raw,report=n.render_release_notes(**kw);body=raw.decode()
    assert 'Feldbericht zur Ersteinrichtung:' in body and 'Kein Nachweis aktiver Regelung.' in body
    assert 'Allgemeiner Feldbericht:' not in body and report['field']['phase']=='first-install'
    field['checks'].pop();repin()
    with pytest.raises(ValueError):n.render_release_notes(**kw)


def test_renderer_manifest_consumed_by_standard_cli(tmp_path, monkeypatch):
    from io import BytesIO
    from tools import publication_asset_contract as a, publish_prepared_release as pub
    from tools.package_composition import canonical_json
    kw=fixture(tmp_path);raw,report=n.render_release_notes(**kw);(kw['asset_root']/report['notes']['name']).write_bytes(raw)
    manifest=n.assemble_asset_manifest(commit='a'*40,tree='b'*40,**kw);m=json.loads(manifest)
    assert len(m['assets'])==6 and m['notes_sha256']==sha(raw) and m['record']==report['record']
    assert all(r['role']=='screenshot' for r in m['assets'][3:])
    assert m['repository']=='fixture/private-test' and m['tag']=='v'+V
    mp=tmp_path/'manifest.json';mp.write_bytes(manifest)
    snap={k:m[k] for k in ('repository','commit','tree','tag')};snap.update(release_id=123,draft=True,prerelease=False,body_sha256=m['notes_sha256'],assets_complete=True,assets=[])
    a_kw=dict(manifest_path=mp,manifest_sha256=sha(manifest),register_path=kw['register_path'],register_sha256=kw['register_sha256'],asset_root=kw['asset_root'],snapshot=snap,expected_release_id=123)
    # The retained local asset verifier checks the pinned manifest, registered
    # identity, sidecar, CRC and exact local/readback bytes, without GH3 bootstrap.
    assert len(a.reconcile_assets(**a_kw)['actions'])==6
    with pytest.raises(ValueError,match='PUBLICATION_MANIFEST_SHA_MISMATCH'):
        a.reconcile_assets(**dict(a_kw,manifest_sha256='0'*64))
    files={};read=tmp_path/'readbacks';read.mkdir()
    for i,r in enumerate(m['assets'],1):
        snap['assets'].append(dict(id=i,name=r['name'],size=r['size'],state='uploaded',digest='sha256:'+r['sha256']))
        p=read/r['name'];p.write_bytes((kw['asset_root']/r['name']).read_bytes());files[i]=p
    def bind_readbacks():
        a_kw['readbacks']=dict(snapshot_sha256=sha(canonical_json(snap)),files=files)
    bind_readbacks();result=a.reconcile_assets(**a_kw)
    assert result['status']=='EXACT_BYTES_MATCH_ONLY' and not result['publication_authorized'] and not result['remote_origin_verified']
    snap['draft']=False;a_kw['phase']='public';bind_readbacks()
    assert a.reconcile_assets(**a_kw)['status']=='EXACT_BYTES_MATCH_ONLY'

    # Exercise the actual simple CLI's metadata and anonymous byte-readback
    # checks, including the separately pinned external release contract.
    tag=m['tag'];repo=m['repository'];url='https://github.com/'+repo
    monkeypatch.setattr(pub,'REPO',repo);monkeypatch.setattr(pub,'URL',url);monkeypatch.setattr(pub,'API','repos/'+repo)
    asset_bytes={r['name']:files[i].read_bytes() for i,r in enumerate(m['assets'],1)}
    contract_name='V'+V.replace('.','_')+'_EXTERNAL_RELEASE_CONTRACT.json'
    contract=kw['contract_path'].read_bytes();assert sha(contract)==m['record']['external_contract_sha256']
    asset_bytes[contract_name]=contract
    expected={name:dict(sha256=sha(data),bytes=len(data)) for name,data in asset_bytes.items()}
    release=dict(id=123,tag_name=tag,draft=False,prerelease=False,body=raw.decode(),assets=[
        dict(name=name,size=meta['bytes'],state='uploaded',digest='sha256:'+meta['sha256']) for name,meta in expected.items()])
    assert pub.asset_check(release,expected,complete=True)==[]
    prefix=url+'/releases/download/'+tag+'/'
    documents={url+'/blob/'+tag+'/'+rel:(kw['public_root']/rel).read_bytes() for rel in n.DOCUMENTS}
    documents.update({'https://raw.githubusercontent.com/'+repo+'/'+tag+'/'+r['path']:(kw['public_root']/r['path']).read_bytes() for r in report['screenshots']})
    def urlopen(address, *, timeout):
        if address.startswith(prefix): data=asset_bytes[address[len(prefix):]]
        elif address=='https://api.github.com/repos/'+repo+'/releases/tags/'+tag: data=json.dumps(release).encode()
        else: data=documents[address]
        response=BytesIO(data);response.status=200;response.url=address;return response
    monkeypatch.setattr(pub.urllib.request,'urlopen',urlopen)
    assert pub.anonymous_readback(tag,release,expected,raw.decode())==release
    # Metadata remains unchanged; a same-size alteration must fail on bytes.
    name=m['assets'][2]['name'];b=asset_bytes[name];asset_bytes[name]=bytes([b[0]^1])+b[1:]
    assert pub.asset_check(release,expected,complete=True)==[]
    with pytest.raises(ValueError,match='Anonymous asset bytes mismatch'):
        pub.anonymous_readback(tag,release,expected,raw.decode())
    files[3].write_bytes(asset_bytes[name]);bind_readbacks()
    with pytest.raises(ValueError,match='ASSET_BYTES_MISMATCH'):
        a.reconcile_assets(**a_kw)


@pytest.mark.parametrize('bad',['commit','tree','missing_notes','changed_notes','image_drift','notes_symlink','review_changed'])
def test_manifest_assembly_rejects_drift(tmp_path,bad):
    kw=fixture(tmp_path);raw,r=n.render_release_notes(**kw);p=kw['asset_root']/r['notes']['name'];p.write_bytes(raw)
    target=dict(commit='a'*40,tree='b'*40)
    if bad in ('commit','tree'):target[bad]='not-an-oid'
    elif bad=='missing_notes':p.unlink()
    elif bad=='changed_notes':p.write_bytes(bytes([raw[0]^1])+raw[1:])
    elif bad=='image_drift':(kw['asset_root']/r['screenshots'][0]['name']).write_bytes(b'drift')
    elif bad=='notes_symlink':
        dest=tmp_path/'other.md';dest.write_bytes(raw);p.unlink();p.symlink_to(dest)
    elif bad=='review_changed':
        review=json.loads(kw['review_path'].read_text());review['title']='Anderer geprüfter Titel';kw['review_sha256']=dump(kw['review_path'],review)
    with pytest.raises((ValueError,OSError)):n.assemble_asset_manifest(**target,**kw)


def test_manifest_cli_emits_existing_contract_without_writes(tmp_path):
    kw=fixture(tmp_path);raw,r=n.render_release_notes(**kw);(kw['asset_root']/r['notes']['name']).write_bytes(raw)
    args=['python','-m','tools.render_release_notes','--manifest-only','--commit','a'*40,'--tree','b'*40]
    for k,v in kw.items():args.extend(['--'+k.replace('_','-'),str(v)])
    before={p.name:sha(p.read_bytes()) for p in kw['asset_root'].iterdir()};result=subprocess.run(args,cwd=ROOT,capture_output=True,timeout=20)
    assert result.returncode==0 and result.stdout==n.assemble_asset_manifest(commit='a'*40,tree='b'*40,**kw)
    assert before=={p.name:sha(p.read_bytes()) for p in kw['asset_root'].iterdir()}
