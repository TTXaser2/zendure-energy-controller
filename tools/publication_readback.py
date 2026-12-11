# SPDX-License-Identifier: AGPL-3.0-or-later
"""GH3 read-only capture adapter for the pinned publication asset contract.

The CLI makes only HTTPS GET requests, never creates a tag/release or mutates a
remote asset. A successful capture is not publication approval. Public mode is
anonymous even if a token is present in the process environment. Draft tokens
are sent only to api.github.com, never to redirect targets. Evidence contains
no signed redirect URLs or credentials. The caller must secure the evidence.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request

from tools import delivery_identity_gate as delivery
from tools import publication_asset_contract as assets
from tools.package_composition import canonical_json
from tools.publication_tree_contract import require

API = 'https://api.github.com'
WEB = 'https://github.com'
API_VERSION = '2022-11-28'
DOWNLOAD_HOSTS = {'release-assets.githubusercontent.com', 'objects.githubusercontent.com', 'github.com'}
MAX_METADATA = 4 * 1024 * 1024
MAX_REDIRECTS = 3
MAX_TAG_DEPTH = 8
BLOCK = 128 * 1024


class ReadbackError(ValueError):
    pass


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def _host(url):
    if not isinstance(url,str) or not url or any(ord(c)<33 or ord(c)==127 for c in url) or '\\' in url:
        raise ReadbackError('UNSAFE_DOWNLOAD_URL')
    try:
        p=urllib.parse.urlsplit(url)
        if p.scheme!='https' or p.username is not None or p.password is not None or p.port not in (None,443) or p.fragment or not p.hostname:
            raise ReadbackError('UNSAFE_DOWNLOAD_URL')
        return p.hostname
    except ValueError:
        raise ReadbackError('UNSAFE_DOWNLOAD_URL') from None


class GithubReadClient:
    def __init__(self, *, phase, token=None, socket_timeout=20, deadline_seconds=300, opener=None):
        require(phase in ('draft','public'),'PHASE_INVALID')
        require(type(socket_timeout) in (int,float) and 0<socket_timeout<=60 and
                type(deadline_seconds) in (int,float) and 0<deadline_seconds<=1800,'INVALID_TIMEOUT')
        require(phase!='draft' or isinstance(token,str) and bool(token) and all(33<=ord(c)<127 for c in token),
                'DRAFT_TOKEN_REQUIRED')
        self.phase=phase
        self._token=token if phase=='draft' else None
        self._timeout=socket_timeout
        self._deadline=time.monotonic()+deadline_seconds
        self._injected=opener is not None
        self._opener=opener if opener is not None else urllib.request.build_opener(
            urllib.request.ProxyHandler({}), NoRedirect(), urllib.request.HTTPSHandler(context=ssl.create_default_context()))
        self.requests=0

    def _remaining(self):
        remaining=self._deadline-time.monotonic()
        if remaining<=0: raise ReadbackError('CAPTURE_DEADLINE_EXCEEDED')
        return min(self._timeout,remaining)

    @contextmanager
    def response(self, url, *, binary=False):
        initial=_host(url)
        if initial != 'api.github.com' and not (binary and self.phase=='public' and initial=='github.com'):
            raise ReadbackError('INITIAL_ORIGIN_INVALID')
        for hop in range(MAX_REDIRECTS+1):
            host=_host(url)
            if hop and (not binary or host not in DOWNLOAD_HOSTS):
                raise ReadbackError('REDIRECT_ORIGIN_INVALID')
            headers={'Accept':'application/octet-stream' if binary else 'application/vnd.github+json',
                     'User-Agent':'ZEC-Release-Readback/1','Accept-Encoding':'identity'}
            if hop==0 and host=='api.github.com':
                headers['X-GitHub-Api-Version']=API_VERSION
                if self._token is not None: headers['Authorization']='Bearer '+self._token
            req=urllib.request.Request(url,headers=headers,method='GET')
            self.requests+=1
            try:
                resp=self._opener.open(req,timeout=self._remaining())
            except urllib.error.HTTPError as exc:
                # Explicit redirect handling; never log exception URL or body.
                resp=exc
            except (OSError,ValueError,urllib.error.URLError):
                raise ReadbackError('HTTPS_GET_FAILED') from None
            with resp:
                status=resp.getcode()
                if status in (301,302,303,307,308):
                    if not binary or hop==MAX_REDIRECTS:
                        raise ReadbackError('REDIRECT_NOT_ALLOWED_OR_LIMIT')
                    locations=resp.headers.get_all('Location',[])
                    if len(locations)!=1: raise ReadbackError('REDIRECT_LOCATION_INVALID')
                    # No credentials on any redirect; no arbitrary URL supplied by metadata.
                    url=locations[0]
                    continue
                if status!=200: raise ReadbackError('HTTPS_STATUS_'+str(status))
                if resp.headers.get('Content-Encoding','identity').lower()!='identity':
                    raise ReadbackError('ENCODED_RESPONSE_NOT_ALLOWED')
                yield resp
                return
        raise ReadbackError('REDIRECT_LIMIT')

    def _chunks(self, response, limit):
        total=0
        lengths=response.headers.get_all('Content-Length',[])
        if lengths:
            if len(lengths)!=1 or not lengths[0].isdigit() or int(lengths[0])>limit:
                raise ReadbackError('RESPONSE_LENGTH_INVALID')
        while True:
            self._remaining()
            try: block=response.read(min(BLOCK,limit-total+1))
            except (OSError,ValueError): raise ReadbackError('HTTPS_READ_FAILED') from None
            if not block: break
            total+=len(block)
            if total>limit: raise ReadbackError('RESPONSE_SIZE_LIMIT')
            yield block
        if lengths and total!=int(lengths[0]): raise ReadbackError('RESPONSE_LENGTH_MISMATCH')
        self._remaining()

    def metadata(self,path):
        require(isinstance(path,str) and path.startswith('/repos/'),'API_PATH_INVALID')
        with self.response(API+path) as resp:
            # Link header is not followed; the approved asset count is <100.
            link=resp.headers.get('Link','')
            raw=b''.join(self._chunks(resp,MAX_METADATA))
        try: return json.loads(raw.decode('utf-8'),object_pairs_hook=delivery.unique_object),link
        except (ValueError,UnicodeError): raise ReadbackError('INVALID_JSON_METADATA') from None

    def download(self,url,path,expected):
        with self.response(url,binary=True) as resp:
            # Exclusive create, private bytes, never overwrite a prior capture.
            fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
            total=0;h=hashlib.sha256()
            with os.fdopen(fd,'wb') as out:
                for block in self._chunks(resp,expected['size']):
                    out.write(block);h.update(block);total+=len(block)
                out.flush();os.fsync(out.fileno())
            require(total==expected['size'] and h.hexdigest()==expected['sha256'],'REMOTE_DOWNLOAD_BYTES_MISMATCH')
        return {'size':total,'sha256':h.hexdigest()}


def _metadata(client,path):
    obj,_=client.metadata(path)
    require(isinstance(obj,dict),'REMOTE_OBJECT_SCHEMA')
    return obj


def _snapshot(client,m,release_id):
    prefix='/repos/'+m['repository'];tag=m['tag']
    ref=_metadata(client,prefix+'/git/ref/tags/'+tag)
    require(ref.get('ref')=='refs/tags/'+tag,'REMOTE_TAG_REF_MISMATCH')
    obj=ref.get('object');seen=set()
    for _ in range(MAX_TAG_DEPTH+1):
        require(isinstance(obj,dict) and isinstance(obj.get('sha'),str) and assets.OID.fullmatch(obj['sha']),'TAG_OBJECT_SCHEMA')
        oid=obj['sha']
        if obj.get('type')=='commit': break
        require(obj.get('type')=='tag' and oid not in seen and len(seen)<MAX_TAG_DEPTH,'TAG_CHAIN_INVALID')
        seen.add(oid);annotated=_metadata(client,prefix+'/git/tags/'+oid)
        require(annotated.get('sha')==oid,'TAG_OBJECT_ID_DRIFT');obj=annotated.get('object')
    else: raise ReadbackError('TAG_CHAIN_LIMIT')
    require(oid==m['commit'],'REMOTE_TAG_COMMIT_DRIFT')
    commit=_metadata(client,prefix+'/git/commits/'+oid)
    require(commit.get('sha')==oid and isinstance(commit.get('tree'),dict) and commit['tree'].get('sha')==m['tree'],
            'REMOTE_COMMIT_TREE_DRIFT')
    route='/releases/'+str(release_id) if client.phase=='draft' else '/releases/tags/'+tag
    rel=_metadata(client,prefix+route)
    require(type(rel.get('id')) is int and rel['id']==release_id and rel.get('tag_name')==tag and isinstance(rel.get('body'),str),
            'REMOTE_RELEASE_ID_OR_TAG_DRIFT')
    rows,link=client.metadata(prefix+'/releases/'+str(release_id)+'/assets?per_page=100&page=1')
    require(not link and isinstance(rows,list) and len(rows)<=assets.MAX_ASSETS,'REMOTE_ASSET_PAGINATION_OR_LIMIT')
    normalized=[]
    for row in rows:
        require(isinstance(row,dict) and {'id','name','size','state'}<=set(row),'REMOTE_ASSET_SCHEMA')
        normalized.append({k:row.get(k) for k in ('id','name','size','state','digest')})
    # The independent list endpoint is authoritative; embedded release metadata
    # must also agree, otherwise the non-atomic capture cannot be used.
    embedded=rel.get('assets')
    require(isinstance(embedded,list) and len(embedded)==len(rows),'RELEASE_ASSET_INVENTORY_DRIFT')
    for r in embedded: require(isinstance(r,dict) and {'id','name','size','state'}<=set(r),'EMBEDDED_ASSET_SCHEMA')
    def identity(r): return canonical_json({k:r.get(k) for k in ('id','name','size','state','digest')})
    require(sorted(map(identity,embedded))==sorted(map(identity,rows)),'RELEASE_ASSET_INVENTORY_DRIFT')
    return dict(repository=m['repository'],commit=oid,tree=commit['tree']['sha'],tag=tag,release_id=rel['id'],
                draft=rel.get('draft'),prerelease=rel.get('prerelease'),body_sha256=hashlib.sha256(rel['body'].encode('utf-8')).hexdigest(),
                assets_complete=True,assets=sorted(normalized,key=identity))


def capture_release(*, manifest_path, manifest_sha256, register_path, register_sha256, asset_root,
                    expected_release_id, evidence_dir, client):
    """Capture actual GET bytes and independently reconcile, never authorize writes.

    An injected opener is for tests only. A real TLS capture still requires
    external evidence retention, visual/link checks and separate release gates.
    Repeated snapshots detect observable drift, not an atomic server lease.
    """
    m,desired,_,_=assets._load_manifest(manifest_path,manifest_sha256)
    require(assets._valid_id(expected_release_id),'RELEASE_ID_PIN_REQUIRED')
    register=delivery.load_register(register_path,register_sha256)
    require(delivery.compare_identity(register,m['record'],intent='retry')=='EXACT_RETRY','REGISTERED_DELIVERY_REQUIRED')
    dest=Path(evidence_dir);require(dest.parent.is_dir() and not dest.parent.is_symlink(),'EVIDENCE_PARENT_INVALID')
    dest.mkdir(mode=0o700,exist_ok=False)
    params=dict(manifest_path=manifest_path,manifest_sha256=manifest_sha256,register_path=register_path,
                register_sha256=register_sha256,asset_root=asset_root,expected_release_id=expected_release_id,phase=client.phase)
    initial=_snapshot(client,m,expected_release_id)
    # Check metadata, registered assets and approved local bytes before fetching.
    pre=assets.reconcile_assets(snapshot=initial,**params)
    captured={};report_rows=[]
    for row in initial['assets']:
        name=row['name'];aid=row['id'];p=dest/(str(aid)+'-'+name)
        if client.phase=='draft':url=API+'/repos/'+m['repository']+'/releases/assets/'+str(aid)
        else:url=WEB+'/'+m['repository']+'/releases/download/'+m['tag']+'/'+name
        result=client.download(url,p,desired[name]);captured[aid]=p
        report_rows.append(dict(asset_id=aid,name=name,file=p.name,**result))
    final=_snapshot(client,m,expected_release_id)
    require(canonical_json(initial)==canonical_json(final),'REMOTE_SNAPSHOT_DRIFT_DURING_CAPTURE')
    result=assets.reconcile_assets(snapshot=final,readbacks=dict(snapshot_sha256=pre['snapshot_sha256'],files=captured),**params)
    report=dict(schema='ZEC_PUBLICATION_READBACK_EVIDENCE_V1',repository=m['repository'],commit=m['commit'],tree=m['tree'],tag=m['tag'],
                release_id=expected_release_id,phase=client.phase,transport='INJECTED_TEST_TRANSPORT' if client._injected else 'TLS_HTTPS_GET',
                authentication='DRAFT_API_TOKEN' if client.phase=='draft' else 'ANONYMOUS',requests=client.requests,
                asset_readback=report_rows,snapshot_recheck='MATCH',snapshot=final,reconciliation=result,
                remote_write_authorized=False,publication_gate='NOT_EVALUATED')
    # Write only a success capture report after all checks. Signed redirect
    # targets, headers and exception bodies are intentionally never persisted.
    with (dest/'CAPTURE_REPORT.json').open('xb') as f: f.write(canonical_json(report));f.flush();os.fsync(f.fileno())
    return report


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('manifest-path','manifest-sha256','register-path','register-sha256','asset-root','evidence-dir'):
        p.add_argument('--'+n,required=True)
    p.add_argument('--expected-release-id',required=True,type=int)
    p.add_argument('--phase',required=True,choices=('draft','public'))
    kw=vars(p.parse_args());phase=kw.pop('phase')
    try:
        client=GithubReadClient(phase=phase,token=os.environ.get('GITHUB_TOKEN') if phase=='draft' else None)
        report=capture_release(client=client,**kw)
    except (ValueError,OSError,RuntimeError,KeyError,TypeError):
        # Do not expose paths, signed URLs, API response bodies, or tokens in CI logs.
        print(json.dumps({'status':'CAPTURE_FAILED','publication_gate':'NOT_EVALUATED','remote_write_authorized':False}))
        return 1
    print(json.dumps({'status':report['reconciliation']['status'],'publication_gate':'NOT_EVALUATED','remote_write_authorized':False}))
    return 0 if report['reconciliation']['status']=='EXACT_BYTES_MATCH_ONLY' else 2


if __name__=='__main__': raise SystemExit(main())
