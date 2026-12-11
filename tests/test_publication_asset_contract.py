# SPDX-License-Identifier: AGPL-3.0-or-later
import hashlib
import json
from pathlib import Path
import shutil
import zipfile

import pytest
from tools import publication_asset_contract as a, delivery_identity_gate as d
from tools.package_composition import canonical_json


def sha(raw): return hashlib.sha256(raw).hexdigest()


def fixture(tmp_path):
    root=tmp_path/'approved';root.mkdir()
    installer=root/'zendure_controller_v19_7_2.zip'
    with zipfile.ZipFile(installer,'w') as z: z.writestr('synthetic.txt','fixture only')
    sidecar=Path(str(installer)+'.sha256');sidecar.write_bytes((sha(installer.read_bytes())+'  '+installer.name+'\n').encode('ascii'))
    notes=root/'RELEASE_NOTES_V19_7_2.md';notes.write_bytes('Synthetische Notizen – keine Freigabe.\n'.encode())
    png=root/'ZEC_V19_7_2_STATUS.png';png.write_bytes(b'synthetic binary fixture\x00')
    rows=[dict(name=p.name,role=role,sha256=sha(p.read_bytes()),size=p.stat().st_size) for p,role in
          ((installer,'installer'),(sidecar,'sidecar'),(notes,'notes'),(png,'screenshot'))]
    rec=dict(version='19.7.2',build_id='v19.7.2-20261208',installer_sha256=rows[0]['sha256'],installer_bytes=rows[0]['size'],external_contract_sha256='e'*64)
    m=dict(schema=a.SCHEMA,repository='fixture/private-test',commit='a'*40,tree='b'*40,tag='v19.7.2',record=rec,notes_sha256=rows[2]['sha256'],assets=rows)
    mp=tmp_path/'manifest.json';mp.write_bytes(canonical_json(m))
    rp=tmp_path/'register.json';rp.write_bytes(canonical_json(dict(schema=d.SCHEMA,records=[rec])))
    s={k:m[k] for k in ('repository','commit','tree','tag')};s.update(release_id=123,draft=True,prerelease=False,body_sha256=m['notes_sha256'],assets_complete=True,assets=[])
    rem=[dict(id=i+1,name=r['name'],state='uploaded',size=r['size'],digest=None) for i,r in enumerate(rows)]
    read=tmp_path/'downloaded';read.mkdir(); files={}
    for r in rem:
        p=read/r['name'];shutil.copyfile(root/r['name'],p);files[r['id']]=p
    kw=dict(manifest_path=mp,manifest_sha256=sha(mp.read_bytes()),register_path=rp,register_sha256=sha(rp.read_bytes()),asset_root=root,snapshot=s,expected_release_id=123)
    return kw,m,rem,files


def attach(kw,files):
    kw['readbacks']=dict(snapshot_sha256=sha(canonical_json(kw['snapshot'])),files=files)


def update_manifest(kw,m):
    p=kw['manifest_path'];p.write_bytes(canonical_json(m));kw['manifest_sha256']=sha(p.read_bytes())


def test_interrupted_upload_exact_resume(tmp_path):
    kw,m,rem,files=fixture(tmp_path);kw['snapshot']['assets']=rem[:2];attach(kw,{i:files[i] for i in (1,2)})
    result=a.reconcile_assets(**kw);assert result['status']=='INCOMPLETE'
    assert [r['action'] for r in result['actions']].count('EXACT_BYTES_MATCH')==2
    assert [r['action'] for r in result['actions']].count('UPLOAD_MISSING_CANDIDATE')==2
    assert not result['publication_authorized'] and not result['remote_write_authorized']
    kw['snapshot']['assets']=rem;attach(kw,files);result=a.reconcile_assets(**kw)
    assert result['status']=='EXACT_BYTES_MATCH_ONLY' and not result['remote_origin_verified']
    assert result['publication_gate']=='NOT_EVALUATED'


def test_missing_assets_wait_for_all_existing_readbacks(tmp_path):
    kw,m,rem,files=fixture(tmp_path);kw['snapshot']['assets']=rem[:2];attach(kw,{1:files[1]})
    r=a.reconcile_assets(**kw);assert not r['existing_readback_complete']
    assert [x['action'] for x in r['actions']].count('MISSING_HOLD_FOR_READBACK')==2
    assert not any(x['action']=='UPLOAD_MISSING_CANDIDATE' for x in r['actions'])


def test_matching_server_digest_not_readback(tmp_path):
    kw,m,rem,files=fixture(tmp_path)
    for r,expected in zip(rem,m['assets']):r['digest']='sha256:'+expected['sha256']
    kw['snapshot']['assets']=rem
    assert all(r['action']=='READBACK_REQUIRED' for r in a.reconcile_assets(**kw)['actions'])


def test_public_readback_is_local_only(tmp_path):
    kw,m,rem,files=fixture(tmp_path);kw['phase']='public';kw['snapshot']['draft']=False;kw['snapshot']['assets']=rem;attach(kw,files)
    r=a.reconcile_assets(**kw);assert r['status']=='EXACT_BYTES_MATCH_ONLY' and not r['remote_origin_verified'] and r['publication_gate']=='NOT_EVALUATED'


@pytest.mark.parametrize('fault', ['manifest_pin','register_pin','registered_bytes','commit','tree','tag','repo','release_id','notes','phase','prerelease','truncated','extra','duplicate_name','duplicate_id','starter','size','digest','readback_drift','same_size_readback_drift','readback_snapshot','readback_id','local_drift','public_missing','sidecar','missing_png','wrong_png_version','prefix_png_version','case_collision','symlink'])
def test_fail_closed(tmp_path,fault):
    kw,m,rem,files=fixture(tmp_path);s=kw['snapshot'];s['assets']=rem
    if fault=='manifest_pin':kw['manifest_sha256']='0'*64
    elif fault=='register_pin':kw['register_sha256']='0'*64
    elif fault=='registered_bytes':
        rec=dict(m['record']);rec['external_contract_sha256']='0'*64;p=kw['register_path'];p.write_bytes(canonical_json(dict(schema=d.SCHEMA,records=[rec])));kw['register_sha256']=sha(p.read_bytes())
    elif fault in ('commit','tree'):s[fault]='0'*40
    elif fault=='tag':s['tag']='v19.7.1'
    elif fault=='repo':s['repository']='other/repo'
    elif fault=='release_id':s['release_id']=987
    elif fault=='notes':s['body_sha256']='0'*64
    elif fault=='phase':s['draft']=False
    elif fault=='prerelease':s['prerelease']=True
    elif fault=='truncated':s['assets_complete']=False
    elif fault=='extra':rem.append(dict(rem[0],name='unexpected.zip',id=99))
    elif fault=='duplicate_name':rem.append(dict(rem[0],id=99))
    elif fault=='duplicate_id':rem[1]['id']=rem[0]['id']
    elif fault=='starter':rem[0]['state']='starter'
    elif fault=='size':rem[0]['size']+=1
    elif fault=='digest':rem[0]['digest']='sha256:'+'0'*64
    elif fault=='readback_drift':files[1].write_bytes(b'x')
    elif fault=='same_size_readback_drift':
        raw=files[1].read_bytes();files[1].write_bytes(bytes([raw[0]^1])+raw[1:])
    elif fault=='local_drift':(kw['asset_root']/rem[0]['name']).write_bytes(b'x')
    elif fault=='public_missing':kw['phase']='public';s['draft']=False;rem.pop();files.pop(4)
    elif fault=='sidecar':
        r=m['assets'][1];p=kw['asset_root']/r['name'];p.write_bytes(b'wrong');r.update(size=5,sha256=sha(b'wrong'));update_manifest(kw,m)
    elif fault=='missing_png':m['assets'].pop();update_manifest(kw,m)
    elif fault=='wrong_png_version':m['assets'][3]['name']='ZEC_V19_7_1_STATUS.png';update_manifest(kw,m)
    elif fault=='prefix_png_version':m['assets'][3]['name']='ZEC_V19_7_20_STATUS.png';update_manifest(kw,m)
    elif fault=='case_collision':m['assets'].append(dict(m['assets'][3],name=m['assets'][3]['name'].lower()));update_manifest(kw,m)
    elif fault=='symlink':
        p=kw['asset_root']/rem[0]['name'];p.unlink();p.symlink_to(files[1])
    attach(kw,files)
    if fault=='readback_snapshot':kw['readbacks']['snapshot_sha256']='0'*64
    if fault=='readback_id':kw['readbacks']['files'][99]=files[1]
    with pytest.raises((ValueError,OSError)):a.reconcile_assets(**kw)


def test_invalid_zip_even_when_hashes_match(tmp_path):
    kw,m,rem,files=fixture(tmp_path); r=m['assets'][0];p=kw['asset_root']/r['name'];p.write_bytes(b'not a zip')
    r.update(size=p.stat().st_size,sha256=sha(p.read_bytes()));m['record'].update(installer_bytes=r['size'],installer_sha256=r['sha256'])
    side=m['assets'][1];sp=kw['asset_root']/side['name'];sp.write_bytes((r['sha256']+'  '+r['name']+'\n').encode());side.update(size=sp.stat().st_size,sha256=sha(sp.read_bytes()))
    update_manifest(kw,m);rp=kw['register_path'];rp.write_bytes(canonical_json(dict(schema=d.SCHEMA,records=[m['record']])));kw['register_sha256']=sha(rp.read_bytes())
    with pytest.raises(zipfile.BadZipFile):a.reconcile_assets(**kw)
