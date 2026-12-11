# SPDX-License-Identifier: AGPL-3.0-or-later
"""GH3 local release asset reconciliation. No network, upload or publication.

Pins must come from an independently approved and secured publication manifest,
registered delivery identity, and a trusted adapter's current resolved remote
snapshot. Local readback bytes are NOT proof of their remote origin. The future
adapter must authenticate/capture the draft or anonymous public download, recheck
remote identity before mutations, and record its evidence separately.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import stat
import zipfile

from tools import delivery_identity_gate as delivery
from tools.publication_tree_contract import blob_identity, require
from tools.package_composition import canonical_json, check_paths

SCHEMA = 'ZEC_PUBLICATION_ASSET_MANIFEST_V1'
MAX_MANIFEST = 1024 * 1024
MAX_ASSETS = 64
NAME = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,199}\Z')
REPO = re.compile(r'[A-Za-z0-9_-]+/[A-Za-z0-9_.-]+\Z')
OID = re.compile(r'[0-9a-f]{40}\Z')
SHA = delivery.SHA


def _regular_identity(path, expected):
    actual = blob_identity(path)
    require(actual['size'] == expected['size'] and actual['sha256'] == expected['sha256'],
            'ASSET_BYTES_MISMATCH:'+Path(path).name)
    return actual


def _valid_sha(value):
    return isinstance(value, str) and SHA.fullmatch(value) is not None


def _valid_id(value):
    return type(value) is int and value > 0


def _load_manifest(path, pin):
    require(_valid_sha(pin), 'PUBLICATION_MANIFEST_PIN_REQUIRED')
    path = Path(path)
    require(stat.S_ISREG(path.lstat().st_mode), 'MANIFEST_NOT_REGULAR')
    with path.open('rb') as f:
        raw = f.read(MAX_MANIFEST+1)
    require(len(raw) <= MAX_MANIFEST and hashlib.sha256(raw).hexdigest() == pin,
            'PUBLICATION_MANIFEST_SHA_MISMATCH')
    m = json.loads(raw.decode('utf-8'), object_pairs_hook=delivery.unique_object)
    require(isinstance(m, dict) and set(m) == {'schema','repository','commit','tree','tag','record','notes_sha256','assets'}
            and m['schema'] == SCHEMA, 'PUBLICATION_MANIFEST_SCHEMA')
    require(isinstance(m['repository'],str) and REPO.fullmatch(m['repository'])
            and m['repository'].split('/')[1] not in {'.','..'}, 'REPOSITORY_INVALID')
    require(all(isinstance(m[k], str) and OID.fullmatch(m[k]) for k in ('commit','tree')), 'COMMIT_TREE_INVALID')
    rec = delivery.validate_record(m['record'])
    require(m['tag'] == 'v'+rec['version'] and _valid_sha(m['notes_sha256']), 'TAG_OR_NOTES_INVALID')
    rows = m['assets']
    require(isinstance(rows,list) and 4 <= len(rows) <= MAX_ASSETS, 'ASSET_COUNT_INVALID')
    by_name = {}
    for r in rows:
        require(isinstance(r,dict) and set(r)=={'name','role','sha256','size'},'ASSET_SCHEMA')
        n = r['name']
        require(isinstance(n,str) and NAME.fullmatch(n) and not n.endswith('.') and n not in by_name,
                'ASSET_NAME_INVALID_OR_DUPLICATE')
        require(r['role'] in ('installer','sidecar','notes','screenshot') and _valid_sha(r['sha256'])
                and type(r['size']) is int and 0 < r['size'] <= delivery.MAX_PACKAGE_BYTES,'ASSET_IDENTITY_INVALID')
        by_name[n] = r
    check_paths(by_name)
    for role in ('installer','sidecar','notes'):
        require(sum(r['role']==role for r in rows)==1,'REQUIRED_ASSET_ROLE:'+role)
    screenshots = [r for r in rows if r['role']=='screenshot']
    require(bool(screenshots),'SCREENSHOT_REQUIRED')
    slug=rec['version'].replace('.','_')
    version_token = re.compile(r'(?:^|[_.-])v(?:'+re.escape(slug)+r'|'+re.escape(rec['version'])+r')(?=[_.-])', re.I)
    require(all(r['name'].lower().endswith('.png') and version_token.search(r['name'])
                for r in screenshots),'VERSIONED_SCREENSHOT_REQUIRED')
    installer = next(r for r in rows if r['role']=='installer')
    sidecar = next(r for r in rows if r['role']=='sidecar')
    notes = next(r for r in rows if r['role']=='notes')
    require(installer['name']=='zendure_controller_v'+slug+'.zip'
            and installer['sha256']==rec['installer_sha256'] and installer['size']==rec['installer_bytes'],
            'REGISTERED_INSTALLER_MISMATCH')
    require(sidecar['name']==installer['name']+'.sha256' and notes['name'].endswith('.md')
            and notes['sha256']==m['notes_sha256'], 'SIDECAR_OR_NOTES_IDENTITY_MISMATCH')
    return m, by_name, installer, sidecar


def _verify_zip(path):
    with zipfile.ZipFile(path) as z:
        rows = z.infolist()
        require(0 < len(rows) <= delivery.MAX_MEMBERS and sum(i.file_size for i in rows)<=delivery.MAX_PACKAGE_BYTES,
                'ZIP_EXPANSION_LIMIT')
        require(z.testzip() is None,'ZIP_CRC_FAIL')


def reconcile_assets(*, manifest_path, manifest_sha256, register_path, register_sha256,
                     asset_root, snapshot, expected_release_id, readbacks=None, phase='draft'):
    """Return a local plan or byte-verification result, never permission to write.

    ``snapshot`` is a normalized, complete snapshot of the resolved tag/commit,
    release and assets (not raw GitHub REST JSON). ``readbacks`` maps asset IDs
    to paths from a capture bound to that exact snapshot; no path is derived from
    a server URL. The adapter's authentic origin/HTTP mode and lease checks remain
    mandatory. A missing readback, starter asset, conflict or public omission
    never authorizes delete/overwrite/publish. Inputs are never modified.
    """
    m, desired, installer, sidecar = _load_manifest(manifest_path, manifest_sha256)
    register = delivery.load_register(register_path, register_sha256)
    require(delivery.compare_identity(register,m['record'],intent='retry')=='EXACT_RETRY', 'REGISTERED_DELIVERY_REQUIRED')
    root = Path(asset_root)
    require(root.is_dir() and not root.is_symlink(),'ASSET_ROOT_INVALID')
    for n,r in desired.items():
        _regular_identity(root/n,r)
    expected_sidecar = (installer['sha256']+'  '+installer['name']+'\n').encode('ascii')
    require(sidecar['size']==len(expected_sidecar) and sidecar['sha256']==hashlib.sha256(expected_sidecar).hexdigest(),
            'SIDECAR_CONTENT_MISMATCH')
    _verify_zip(root/installer['name'])
    require(phase in ('draft','public'),'PHASE_INVALID')
    require(_valid_id(expected_release_id),'RELEASE_ID_PIN_REQUIRED')
    keys={'repository','commit','tree','tag','release_id','draft','prerelease','body_sha256','assets_complete','assets'}
    require(isinstance(snapshot,dict) and set(snapshot)==keys,'REMOTE_SNAPSHOT_SCHEMA')
    require(all(snapshot[k]==m[k] for k in ('repository','commit','tree','tag')),'REMOTE_TAG_COMMIT_TREE_DRIFT')
    require(_valid_id(snapshot['release_id']) and snapshot['release_id']==expected_release_id,'REMOTE_RELEASE_ID_DRIFT')
    require(snapshot['draft'] is (phase=='draft') and snapshot['prerelease'] is False,'REMOTE_RELEASE_PHASE_MISMATCH')
    require(snapshot['body_sha256']==m['notes_sha256'],'REMOTE_NOTES_MISMATCH')
    require(snapshot['assets_complete'] is True and isinstance(snapshot['assets'],list)
            and len(snapshot['assets'])<=MAX_ASSETS,'REMOTE_ASSET_INVENTORY_INCOMPLETE')
    remote = {}; ids=set()
    for r in snapshot['assets']:
        require(isinstance(r,dict) and set(r)=={'id','name','size','state','digest'},'REMOTE_ASSET_SCHEMA')
        n=r['name']; aid=r['id']
        require(isinstance(n,str) and n in desired and n not in remote and _valid_id(aid) and aid not in ids,
                'REMOTE_ASSET_UNEXPECTED_OR_DUPLICATE')
        require(r['state']=='uploaded','REMOTE_ASSET_INCOMPLETE:'+n)
        require(type(r['size']) is int and r['size']==desired[n]['size'],'REMOTE_ASSET_SIZE_MISMATCH:'+n)
        require(r['digest'] is None or r['digest']=='sha256:'+desired[n]['sha256'],'REMOTE_ASSET_DIGEST_MISMATCH:'+n)
        remote[n]=r; ids.add(aid)
    snapshot_sha=hashlib.sha256(canonical_json(snapshot)).hexdigest()
    captured={}
    if readbacks is not None:
        require(isinstance(readbacks,dict) and set(readbacks)=={'snapshot_sha256','files'}
                and readbacks['snapshot_sha256']==snapshot_sha and isinstance(readbacks['files'],dict), 'READBACK_SNAPSHOT_MISMATCH')
        captured=readbacks['files']
        require(all(_valid_id(i) and i in ids for i in captured),'READBACK_ASSET_ID_MISMATCH')
    actions=[]
    existing_readback_complete = ids == set(captured)
    for n,r in sorted(desired.items()):
        prior=remote.get(n)
        if prior is None:
            require(phase=='draft','PUBLIC_ASSET_MISSING:'+n)
            actions.append({'name':n,'asset_id':None,'action':'UPLOAD_MISSING_CANDIDATE' if existing_readback_complete else 'MISSING_HOLD_FOR_READBACK'})
        elif prior['id'] not in captured:
            actions.append({'name':n,'asset_id':prior['id'],'action':'READBACK_REQUIRED'})
        else:
            path=Path(captured[prior['id']]); _regular_identity(path,r)
            if r['role']=='installer': _verify_zip(path)
            actions.append({'name':n,'asset_id':prior['id'],'action':'EXACT_BYTES_MATCH'})
    # Input bytes may not drift between verification and result. This is not a
    # server-side lease; adapter must perform its own last-moment checks.
    for n,r in desired.items(): _regular_identity(root/n,r)
    require(blob_identity(manifest_path)['sha256']==manifest_sha256 and blob_identity(register_path)['sha256']==register_sha256,
            'PINNED_INPUT_DRIFT')
    complete=all(a['action']=='EXACT_BYTES_MATCH' for a in actions)
    return {'scope':'LOCAL_ASSET_RECONCILIATION_ONLY','status':'EXACT_BYTES_MATCH_ONLY' if complete else 'INCOMPLETE',
            'phase':phase,'release_id':expected_release_id,'snapshot_sha256':snapshot_sha,
            'manifest_sha256':manifest_sha256,'register_sha256':register_sha256,'actions':actions,
            'existing_readback_complete':existing_readback_complete,
            'remote_origin_verified':False,'remote_write_authorized':False,'publication_authorized':False,
            'publication_gate':'NOT_EVALUATED'}
