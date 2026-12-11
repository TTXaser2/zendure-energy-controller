# SPDX-License-Identifier: AGPL-3.0-or-later
"""Offline, injected HTTP responses; never a GitHub mutation or live proof."""
from copy import deepcopy
from email.message import Message
import io
import json
from pathlib import Path
import urllib.error

import pytest
from tools import publication_readback as p
from tests.test_publication_asset_contract import fixture


class Response(io.BytesIO):
    def __init__(self,body=b'',status=200,headers=None):
        super().__init__(body); self.status=status; self.headers=Message()
        for k,v in (headers or {}).items(): self.headers[k]=v
    def getcode(self): return self.status


class OfflineGitHub:
    def __init__(self,m,rows,root,*,phase='draft',annotated=False,redirect=False,fault=None):
        self.m=m;self.rows=rows;self.root=root;self.phase=phase;self.annotated=annotated;self.redirect=redirect;self.fault=fault
        self.requests=[];self.snapshot_count=0;self.base=p.API+'/repos/'+m['repository'];self.tag=m['tag'];self.commit=m['commit'];self.tree=m['tree']
        self.notes=(root/next(x['name'] for x in m['assets'] if x['role']=='notes')).read_text()
    def _json(self,obj,headers=None):
        b=json.dumps(obj,ensure_ascii=False).encode();return Response(b,headers={'Content-Length':str(len(b)),**(headers or {})})
    def open(self,req,timeout):
        url=req.full_url;headers={k.lower():v for k,v in req.header_items()};self.requests.append((url,headers,req.get_method()))
        assert req.get_method()=='GET' and timeout>0
        if url==self.base+'/git/ref/tags/'+self.tag:
            self.snapshot_count+=1
            obj={'type':'tag','sha':'c'*40} if self.annotated else {'type':'commit','sha':self.commit}
            if self.fault=='tag_drift' and self.snapshot_count>1: obj={'type':'commit','sha':'d'*40}
            if self.fault=='wrong_ref':return self._json({'ref':'refs/tags/other','object':obj})
            return self._json({'ref':'refs/tags/'+self.tag,'object':obj})
        if url==self.base+'/git/tags/'+'c'*40:
            return self._json({'sha':'c'*40,'object':{'type':'tag','sha':'c'*40} if self.fault=='tag_cycle' else {'type':'commit','sha':self.commit}})
        if url==self.base+'/git/commits/'+self.commit:
            return self._json({'sha':self.commit,'tree':{'sha':'d'*40 if self.fault=='wrong_tree' else self.tree}})
        release_route='/releases/123' if self.phase=='draft' else '/releases/tags/'+self.tag
        if url==self.base+release_route:
            rows=deepcopy(self.rows)
            if self.fault=='embedded_drift':rows=rows[:-1]
            return self._json({'id':124 if self.fault=='wrong_release' else 123,'tag_name':self.tag,'body':self.notes+'x' if self.fault=='notes' else self.notes,
                'draft':self.phase=='draft','prerelease':False,'assets':rows})
        if url==self.base+'/releases/123/assets?per_page=100&page=1':
            rows=deepcopy(self.rows)
            if self.fault=='inventory_drift' and self.snapshot_count>1:rows[0]['id']=99
            return self._json(rows,{'Link':'<https://api.github.com/next>; rel="next"'} if self.fault=='pagination' else {})
        for row in self.rows:
            aid=row['id'];name=row['name']
            initial=self.base+'/releases/assets/'+str(aid) if self.phase=='draft' else p.WEB+'/'+self.m['repository']+'/releases/download/'+self.tag+'/'+name
            redirected='https://release-assets.githubusercontent.com/fixture/'+str(aid)+'?signed=secret'
            if url==initial and (self.redirect or self.fault in ('redirect_host','redirect_http','redirect_userinfo','redirect_limit','redirect_api')):
                location={'redirect_host':'https://example.invalid/asset','redirect_http':'http://release-assets.githubusercontent.com/a',
                    'redirect_userinfo':'https://user@release-assets.githubusercontent.com/a','redirect_limit':redirected,'redirect_api':'https://api.github.com/other'}.get(self.fault,redirected)
                # Real urllib raises HTTPError for redirects with NoRedirect.
                r=Response(status=302,headers={'Location':location})
                raise urllib.error.HTTPError(url,302,'redirect',r.headers,r)
            if url in (initial,redirected):
                if self.fault=='redirect_limit':return Response(status=302,headers={'Location':redirected})
                b=(self.root/name).read_bytes()
                if self.fault=='same_size_corrupt':b=bytes([b[0]^1])+b[1:]
                if self.fault=='oversize':b+=b'x'
                if self.fault=='short':b=b[:-1]
                if self.fault=='http_error':return Response(status=403)
                return Response(b,headers={'Content-Length':str(len(b)),'Content-Encoding':'gzip' if self.fault=='encoding' else 'identity'})
        raise AssertionError('unexpected request '+url)


def run(tmp_path,*,phase='draft',annotated=False,redirect=False,fault=None,partial=False):
    kw,m,rows,_=fixture(tmp_path);kw.pop('snapshot')
    if partial:rows=rows[:2]
    if fault=='starter':rows[0]['state']='starter'
    fake=OfflineGitHub(m,rows,kw['asset_root'],phase=phase,annotated=annotated,redirect=redirect,fault=fault)
    client=p.GithubReadClient(phase=phase,token='synthetic-secret',opener=fake)
    kw.update(evidence_dir=tmp_path/'capture',client=client)
    return kw,fake


@pytest.mark.parametrize('phase,redirect,annotated',[('draft',False,False),('draft',True,True),('public',False,True),('public',True,False)])
def test_exact_capture_and_credentials(tmp_path,phase,redirect,annotated):
    kw,fake=run(tmp_path,phase=phase,redirect=redirect,annotated=annotated)
    r=p.capture_release(**kw);assert r['reconciliation']['status']=='EXACT_BYTES_MATCH_ONLY'
    assert r['transport']=='INJECTED_TEST_TRANSPORT' and r['publication_gate']=='NOT_EVALUATED' and not r['remote_write_authorized']
    assert r['snapshot_recheck']=='MATCH' and len(r['asset_readback'])==4 and fake.snapshot_count==2
    for url,h,method in fake.requests:
        assert method=='GET'
        if phase=='draft' and url.startswith(p.API+'/'):assert h['authorization']=='Bearer synthetic-secret'
        else:assert 'authorization' not in h
    report=kw['evidence_dir']/'CAPTURE_REPORT.json';raw=report.read_bytes();assert b'synthetic-secret' not in raw and b'signed=secret' not in raw
    for row in r['asset_readback']:
        path=kw['evidence_dir']/row['file'];assert path.stat().st_mode&0o777==0o600


def test_partial_draft_resume(tmp_path):
    kw,fake=run(tmp_path,partial=True,redirect=True);r=p.capture_release(**kw)
    assert r['reconciliation']['status']=='INCOMPLETE' and r['reconciliation']['existing_readback_complete']
    assert [a['action'] for a in r['reconciliation']['actions']].count('UPLOAD_MISSING_CANDIDATE')==2
    assert len(r['asset_readback'])==2


@pytest.mark.parametrize('fault',['wrong_ref','tag_cycle','wrong_tree','wrong_release','notes','pagination','embedded_drift','tag_drift','inventory_drift','redirect_host','redirect_http','redirect_userinfo','redirect_limit','redirect_api','same_size_corrupt','oversize','short','http_error','encoding','starter'])
def test_fail_closed(tmp_path,fault):
    kw,fake=run(tmp_path,fault=fault,annotated=fault=='tag_cycle')
    with pytest.raises((ValueError,OSError)):p.capture_release(**kw)
    assert not (kw['evidence_dir']/'CAPTURE_REPORT.json').exists()
    assert all(url.startswith((p.API+'/',p.WEB+'/', 'https://release-assets.githubusercontent.com/')) for url,_,_ in fake.requests)
    assert all('authorization' not in h for url,h,_ in fake.requests if not url.startswith(p.API+'/'))


def test_public_missing_asset_no_download(tmp_path):
    kw,fake=run(tmp_path,phase='public',partial=True)
    with pytest.raises(ValueError):p.capture_release(**kw)
    assert not any('/releases/download/' in url for url,_,_ in fake.requests)


def test_existing_capture_never_overwritten(tmp_path):
    kw,fake=run(tmp_path);kw['evidence_dir'].mkdir();sentinel=kw['evidence_dir']/'sentinel';sentinel.write_text('keep')
    with pytest.raises(FileExistsError):p.capture_release(**kw)
    assert sentinel.read_text()=='keep' and not fake.requests


def test_no_draft_token():
    with pytest.raises(ValueError):p.GithubReadClient(phase='draft',token=None)
