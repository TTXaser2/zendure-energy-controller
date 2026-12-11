#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""GH3 local Git inventory/delta verification. No remote access or mutation.

A complete flattened tree is verified by reconstructing its Git root object ID.
An API 'truncated=false' flag alone is not sufficient. The expected HEAD/tree
must originate in the actual approved reconciliation, not a synthetic fixture.
The caller still needs the exact public security/release authorization gates.
"""
from __future__ import annotations
import hashlib
import os
from pathlib import Path, PurePosixPath
import re
import stat
import tempfile
import zipfile
import shutil
from tools import package_composition as composition, package_review_contract as review_contract, deployment_contract as deployment
from tools import delivery_identity_gate as delivery
from tools.package_composition import check_paths, safe_path, canonical_json, file_sha

OID=re.compile(r'[0-9a-f]{40}\Z')
SHA=re.compile(r'[0-9a-f]{64}\Z')
MODES={'100644','100755'}


class PublicationContractError(ValueError):
    pass


def require(ok, msg):
    if not ok:
        raise PublicationContractError(msg)


def git_object_id(kind, data):
    return hashlib.sha1(f'{kind} {len(data)}\0'.encode()+data).hexdigest()


def blob_identity(path):
    path=Path(path); st=path.lstat()
    require(stat.S_ISREG(st.st_mode) and not stat.S_IMODE(st.st_mode)&0o7000,'UNSUPPORTED_FILE_MODE')
    size=st.st_size; h=hashlib.sha1(f'blob {size}\0'.encode()); s=hashlib.sha256(); total=0
    # atime can legitimately change on read; identity/metadata mutations cannot.
    def fingerprint(info):
        return (info.st_dev,info.st_ino,info.st_mode,info.st_size,info.st_mtime_ns,info.st_ctime_ns)
    with os.fdopen(os.open(path,os.O_RDONLY|os.O_NOFOLLOW),'rb') as handle:
        require(fingerprint(os.fstat(handle.fileno()))==fingerprint(st),'FILE_CHANGED_BEFORE_READ')
        for block in iter(lambda:handle.read(1024*1024),b''):
            h.update(block);s.update(block);total+=len(block)
        require(fingerprint(os.fstat(handle.fileno()))==fingerprint(st),'FILE_CHANGED_DURING_READ')
    require(total==size and fingerprint(path.lstat())==fingerprint(st),'FILE_CHANGED_DURING_READ')
    return {'oid':h.hexdigest(),'sha256':s.hexdigest(),'size':size,
            'mode':'100755' if st.st_mode&stat.S_IXUSR else '100644'}


def flatten_remote(entries):
    require(isinstance(entries,list),'REMOTE_ENTRIES_NOT_LIST')
    out={}
    for e in entries:
        require(isinstance(e,dict) and set(e)=={'path','oid','mode'},'REMOTE_ENTRY_SCHEMA')
        path=e['path'];safe_path(path)
        require(path not in out and isinstance(e['oid'],str) and OID.fullmatch(e['oid'])
                and e['mode'] in MODES,'REMOTE_DUPLICATE_OR_UNSUPPORTED_ENTRY:'+path)
        out[path]={'oid':e['oid'],'mode':e['mode']}
    check_paths(out)
    return out


def tree_identity(entries):
    """Git SHA-1 tree identity including modes, nested paths and bytewise ordering."""
    check_paths(entries); root={}
    for rel,entry in entries.items():
        require(entry['mode'] in MODES and OID.fullmatch(entry['oid']),'INVALID_BLOB_ENTRY')
        parts=PurePosixPath(rel).parts; node=root
        for part in parts[:-1]:node=node.setdefault(part,{})
        node[parts[-1]]=(entry['mode'],entry['oid'])
    def digest(node):
        rows=[]
        for name,value in node.items():
            n=name.encode('utf-8')
            if isinstance(value,dict):
                mode,oid='40000',digest(value);key=n+b'/'
            else:
                mode,oid=value;key=n
            rows.append((key,mode.encode()+b' '+n+b'\0'+bytes.fromhex(oid)))
        return git_object_id('tree',b''.join(row for _,row in sorted(rows)))
    return digest(root)


def verify_snapshot(snapshot, *, expected_head, expected_tree):
    require(isinstance(snapshot,dict) and set(snapshot)=={'head','tree','truncated','entries'},'REMOTE_SNAPSHOT_SCHEMA')
    require(OID.fullmatch(expected_head) and OID.fullmatch(expected_tree),'EXPECTED_BASE_INVALID')
    require(snapshot['head']==expected_head and snapshot['tree']==expected_tree,'REMOTE_HEAD_OR_TREE_DRIFT')
    require(snapshot['truncated'] is False,'REMOTE_TREE_TRUNCATED')
    entries=flatten_remote(snapshot['entries'])
    require(tree_identity(entries)==expected_tree,'REMOTE_TREE_INVENTORY_INCOMPLETE_OR_WRONG')
    return entries


def local_public_inventory(root, reviewed):
    """Only explicitly reviewed public paths; no recursive private tree import.

    Each row must bind exact bytes, size, filesystem mode and a classification
    reason. This is an identity check, not a substitute for security scanning.
    """
    return _local_public_inventory(root, reviewed, retained={})


def _local_public_inventory(root, reviewed, *, retained, final_evidence_path=None):
    root=Path(root);require(root.is_dir() and not root.is_symlink(),'ROOT_INVALID');check_paths(reviewed)
    result={}
    for rel,meta in sorted(reviewed.items()):
        require(isinstance(meta,dict) and set(meta)=={'sha256','size','mode','reason'},'PUBLIC_REVIEW_SCHEMA:'+rel)
        require(isinstance(meta['sha256'],str) and SHA.fullmatch(meta['sha256']) and type(meta['size']) is int and meta['size']>=0
                and meta['mode'] in MODES and isinstance(meta['reason'],str) and meta['reason'].strip(),'PUBLIC_REVIEW_INVALID:'+rel)
        require(not composition.private_command_marker_path(rel), 'PRIVATE_COMMAND_CONTINUITY:'+rel)
        require(not composition.private_protection_history_path(rel), 'PRIVATE_PROTECTION_HISTORY:'+rel)
        parts=PurePosixPath(rel).parts
        require(not any(p.casefold() in {'.git','__pycache__','.pytest_cache'} for p in parts),
                'PRIVATE_OR_VOLATILE_PUBLIC_PATH:'+rel)
        historical_private_name=(parts[0].casefold() in {'validation','checkpoints'}
                                 or re.search(r'(^|/)(?:CP[0-9]+_|CHECKPOINT).*',rel,re.I))
        require(not historical_private_name or rel in retained or rel == final_evidence_path, 'PRIVATE_OR_VOLATILE_PUBLIC_PATH:'+rel)
        p=root
        for part in parts[:-1]:
            p=p/part;require(stat.S_ISDIR(p.lstat().st_mode),'PUBLIC_SYMLINK_ANCESTOR:'+rel)
        actual=blob_identity(root/rel)
        require(all(actual[k]==meta[k] for k in ('sha256','size','mode')),'PUBLIC_REVIEW_DRIFT:'+rel)
        if rel in retained:
            require(all(actual[k]==retained[rel][k] for k in ('oid','mode')),
                    'RETAINED_BASELINE_DRIFT:'+rel)
        result[rel]=dict(actual,reason=meta['reason'])
    return result


def _verify_final_installer_proof(proof, reviewed):
    """Narrow GH3 bridge for exact versioned final installer build evidence only.

    The supplied anchors must originate in independently approved A7 review and
    exact installer bytes. Local consistency cannot establish authentic QA,
    public security, release authorization or remote write authority.
    """
    require(isinstance(proof, dict) and set(proof) == {
        'plan', 'review', 'expected_review_sha256', 'archive_path', 'expected_archive_sha256'
    }, 'FINAL_INSTALLER_PROOF_SCHEMA')
    plan, review = proof['plan'], proof['review']
    expected = review_contract.validate_review(review, expected_review_sha256=proof['expected_review_sha256'])
    require(review['scope']=='FINAL_CANDIDATE' and delivery.version_tuple(review['version']) >= (18,3,0), 'FINAL_INSTALLER_SCOPE_REQUIRED')
    version=review['version']; label='V'+version; slug=label.replace('.','_')
    composition.validate_plan(plan)
    require((plan['version'],plan['build']) == (review['version'],review['build']), 'FINAL_INSTALLER_IDENTITY_MISMATCH')
    selected = composition.members(plan, 'installer')
    require(set(selected)==set(expected)==set(plan['required']), 'FINAL_INSTALLER_MEMBERSHIP_MISMATCH')
    require(all(expected[n]=={k:selected[n][k] for k in ('sha256','size','mode')} for n in expected), 'FINAL_INSTALLER_REVIEW_DRIFT')
    require(set(expected)<=set(reviewed), 'FINAL_INSTALLER_PUBLIC_MEMBERS_MISSING')
    for n,e in expected.items():
        meta=reviewed[n]
        mode='100755' if composition.member_mode(e,'installer')==0o755 else '100644'
        require(isinstance(meta,dict) and all(meta.get(k)==v for k,v in {'sha256':e['sha256'],'size':e['size'],'mode':mode}.items()),
                'FINAL_INSTALLER_PUBLIC_IDENTITY_MISMATCH:'+n)
    path=Path(proof['archive_path']); anchor=proof['expected_archive_sha256']
    require(isinstance(anchor,str) and SHA.fullmatch(anchor), 'FINAL_INSTALLER_ARCHIVE_ANCHOR_INVALID')
    require(blob_identity(path)['sha256']==anchor, 'FINAL_INSTALLER_ARCHIVE_HASH_MISMATCH')
    # Work on a private immutable-by-convention snapshot; never extract unverified
    # names or execute an installer. The existing A7 verifier checks ZIP metadata,
    # exact membership, every byte and CRC before the manifest is evaluated.
    evidence='validation/'+slug+'_BUILD_EVIDENCE.json'; manifest=slug+'_SOURCE_MANIFEST.sha256'
    with tempfile.TemporaryDirectory(prefix='zec-final-installer-proof-') as tmp:
        base=Path(tmp); copy=base/'installer.zip'; shutil.copyfile(path,copy)
        require(file_sha(copy)==anchor, 'FINAL_INSTALLER_ARCHIVE_COPY_DRIFT')
        verified=composition.verify_archive(copy,plan,'installer')
        require(verified['sha256']==anchor, 'FINAL_INSTALLER_ARCHIVE_HASH_MISMATCH')
        extracted=base/'root';extracted.mkdir();prefix=composition.archive_root(plan,'installer')+'/'
        with zipfile.ZipFile(copy) as z:
            for n in expected:
                target=extracted/n;target.parent.mkdir(parents=True,exist_ok=True)
                with z.open(prefix+n) as src,target.open('wb') as dst:shutil.copyfileobj(src,dst)
                target.chmod(composition.member_mode(expected[n],'installer'))
        require(deployment.read_identity(extracted/'version.py')=={'version':version,'label':label,'build_id':review['build']}, 'FINAL_INSTALLER_VERSION_MISMATCH')
        installer=(extracted/'tools/install_zendure_controller.sh').read_text(encoding='utf-8')
        require(re.findall(r'^ZEC_'+re.escape(slug)+r'_RELEASE_HOLD=(.*)$',installer,re.M)==['0'], 'FINAL_INSTALLER_RELEASE_HOLD')
        require(deployment.verify_complete_source_manifest(root=extracted,manifest_name=manifest)['ok'], 'FINAL_INSTALLER_MANIFEST_INVALID')
        require(deployment.verify_build_evidence(root=extracted,evidence_name=evidence,expected_version=version,expected_label=label,expected_build=review['build'])['ok'], 'FINAL_INSTALLER_BUILD_EVIDENCE_INVALID')
    return evidence, {'path':evidence,'review_sha256':proof['expected_review_sha256'],'installer_sha256':anchor,'plan_sha256':composition.plan_sha(plan),'identity_check':'PASS','release_gate':'NOT_EVALUATED'}


def plan_delta(root, reviewed, snapshot, *, expected_head, expected_tree, remote_only_dispositions,
               retained_baseline_dispositions=None, final_installer_proof=None):
    """Plan exact local tree; explicit legacy retention permits only existing identical blobs/modes.

    Only the exact final versioned installer build-evidence member may be added
    through the separately pinned A7 proof. No other new private evidence is admitted.
    Retention does not certify public security
    or authorize uploading a blob; the caller must scan and approve the final tree.
    """
    remote=verify_snapshot(snapshot,expected_head=expected_head,expected_tree=expected_tree)
    retention={} if retained_baseline_dispositions is None else retained_baseline_dispositions
    require(isinstance(retention,dict) and set(retention)<=set(remote)&set(reviewed),
            'RETAINED_BASELINE_DISPOSITION_MISMATCH')
    require(all(isinstance(reason,str) and reason.strip() for reason in retention.values()),
            'RETAINED_BASELINE_REASON_REQUIRED')
    evidence_path, proof_result = (None, None) if final_installer_proof is None else _verify_final_installer_proof(final_installer_proof, reviewed)
    local=_local_public_inventory(root,reviewed,retained={p:remote[p] for p in retention},final_evidence_path=evidence_path)
    require({'LICENSE','README.md'}<=set(local),'REQUIRED_REPOSITORY_METADATA_MISSING')
    removed=set(remote)-set(local)
    require(isinstance(remote_only_dispositions,dict) and set(remote_only_dispositions)==removed,'REMOTE_ONLY_DISPOSITION_MISMATCH')
    for path,reason in remote_only_dispositions.items():
        require(isinstance(reason,str) and reason.strip(),'REMOTE_DELETE_REASON_REQUIRED:'+path)
    changes=[]
    for path in sorted(set(remote)|set(local)):
        old=remote.get(path);new=local.get(path)
        if old is None:action='ADD'
        elif new is None:action='DELETE'
        elif old['oid']==new['oid'] and old['mode']==new['mode']:action='UNCHANGED'
        else:action='CHANGE'
        changes.append({'path':path,'action':action,'before':old,'after':new,
                        'disposition':remote_only_dispositions[path] if action=='DELETE' else retention.get(path,new['reason'])})
    result={'schema':1,'status':'LOCAL_PLAN_ONLY','expected_parent':expected_head,'expected_base_tree':expected_tree,
            'desired_tree':tree_identity(local),'changes':changes,'remote_write_authorized':False}
    if proof_result is not None:result['final_installer_evidence_binding']=proof_result
    return result


def plan_registered_delivery_delta(root, reviewed, snapshot, *, expected_head, expected_tree,
                                   remote_only_dispositions, retained_baseline_dispositions=None,
                                   final_installer_proof, contract_path, contract_sha256,
                                   register_path, register_sha256):
    """REL-001/GH3: compose exact registered delivery + A7 + Git tree identity.

    This is a local pre-publication identity plan, not approval, not security
    scanning, not proof of a server lease, and not a remote write. The register
    and contract pins must come from the independent secured current record.
    Publication cannot allocate a version or substitute a new installer.
    """
    require(isinstance(final_installer_proof,dict), 'FINAL_INSTALLER_PROOF_REQUIRED')
    review=final_installer_proof.get('review')
    require(isinstance(review,dict), 'FINAL_INSTALLER_REVIEW_REQUIRED')
    review_contract.validate_review(review, expected_review_sha256=final_installer_proof.get('expected_review_sha256'))
    result=delivery.verify_delivery(archive=final_installer_proof.get('archive_path'),
        contract_path=contract_path, contract_sha256=contract_sha256,
        register_path=register_path, register_sha256=register_sha256,
        version=review['version'], build_id=review['build'], intent='retry')
    require(result['gate']=='PASS' and result['decision']=='EXACT_RETRY', 'REGISTERED_DELIVERY_REQUIRED')
    record=result['record']
    require(record['installer_sha256']==final_installer_proof.get('expected_archive_sha256'),
            'REGISTERED_INSTALLER_PROOF_MISMATCH')
    plan=plan_delta(root,reviewed,snapshot,expected_head=expected_head,expected_tree=expected_tree,
                    remote_only_dispositions=remote_only_dispositions,
                    retained_baseline_dispositions=retained_baseline_dispositions,
                    final_installer_proof=final_installer_proof)
    require(plan['final_installer_evidence_binding']['installer_sha256']==record['installer_sha256'],
            'REGISTERED_INSTALLER_PROOF_MISMATCH')
    # Detect accidental changes between the two independent checks. No claim
    # of atomic server-side transfer; the uploader must recheck exact bytes.
    require(blob_identity(final_installer_proof['archive_path'])['sha256']==record['installer_sha256']
            and blob_identity(register_path)['sha256']==register_sha256
            and blob_identity(contract_path)['sha256']==contract_sha256, 'REGISTERED_INPUT_DRIFT')
    plan['delivery_identity_binding']={'decision':'EXACT_RETRY','record':record,
        'register_sha256':register_sha256,'verified_manifest_entries':result['verified_manifest_entries']}
    return plan


def verify_post_merge(snapshot, *, expected_commit, plan):
    """Checks actual merged tree, never asserts authorization or performs write."""
    require(plan.get('status')=='LOCAL_PLAN_ONLY' and not plan.get('remote_write_authorized'),'PLAN_SCHEMA')
    actual=verify_snapshot(snapshot,expected_head=expected_commit,expected_tree=plan['desired_tree'])
    desired={row['path']:{k:row['after'][k] for k in ('oid','mode')} for row in plan['changes'] if row['after'] is not None}
    require(actual==desired,'MERGED_TREE_DIFFERS_FROM_REVIEWED_INVENTORY')
    return {'status':'TREE_IDENTITY_MATCH_ONLY','commit':expected_commit,'tree':plan['desired_tree'],
            'plan_sha256':hashlib.sha256(canonical_json(plan)).hexdigest(),'publication_gate':'NOT_EVALUATED'}
