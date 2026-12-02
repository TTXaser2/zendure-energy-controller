# SPDX-License-Identifier: AGPL-3.0-or-later
import hashlib
from pathlib import Path
import subprocess
from copy import deepcopy
import pytest
from tools import publication_tree_contract as g


def git(root,*args):
    return subprocess.check_output(['git','-C',str(root),*args],stderr=subprocess.STDOUT).decode().strip()


def make_tree(root):
    root.mkdir();git(root,'init','-q')
    for path,content in {'LICENSE':b'license','README.md':b'readme','delete.bin':b'\x00\xff','mode.sh':b'echo test\n','a/z':b'z','a.c':b'c','binary.dat':b'\x00\x01\x80'}.items():
        p=root/path;p.parent.mkdir(exist_ok=True,parents=True);p.write_bytes(content);p.chmod(0o644)
    git(root,'add','.');tree=git(root,'write-tree')
    raw=subprocess.check_output(['git','-C',str(root),'ls-tree','-r','-z',tree]);entries=[]
    for record in raw.split(b'\0'):
        if not record:continue
        meta,path=record.split(b'\t',1);mode,kind,oid=meta.decode().split();assert kind=='blob'
        entries.append({'path':path.decode(),'oid':oid,'mode':mode})
    # A synthetic parent marker is explicit; this is not the remote reconciliation.
    snap={'head':'1'*40,'tree':tree,'truncated':False,'entries':entries}
    return snap


def review(root,paths):
    out={}
    for n in paths:
        p=root/n;out[n]={'sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'size':p.stat().st_size,
                         'mode':'100755' if p.stat().st_mode&0o100 else '100644','reason':'synthetic approved path'}
    return out


def plan(root,snap,reviewed,dispositions=None):
    return g.plan_delta(root,reviewed,snap,expected_head=snap['head'],expected_tree=snap['tree'],remote_only_dispositions=dispositions or {})


def test_git_tree_identity_binary_mode_delete_and_merge(tmp_path):
    root=tmp_path/'repo';snap=make_tree(root)
    original=g.verify_snapshot(snap,expected_head=snap['head'],expected_tree=snap['tree']);assert g.tree_identity(original)==git(root,'write-tree')
    (root/'mode.sh').chmod(0o755);(root/'binary.dat').write_bytes(b'\x00changed\xff');(root/'delete.bin').unlink();(root/'new.txt').write_text('new')
    paths=(set(original)-{'delete.bin'})|{'new.txt'};p=plan(root,snap,review(root,paths),{'delete.bin':'private evidence preserved in external archive; fixture'})
    changes={x['path']:x for x in p['changes']};assert changes['mode.sh']['action']=='CHANGE' and changes['mode.sh']['before']['oid']==changes['mode.sh']['after']['oid']
    assert changes['binary.dat']['action']=='CHANGE' and changes['binary.dat']['before']['oid']!=changes['binary.dat']['after']['oid']
    assert changes['delete.bin']['action']=='DELETE' and changes['new.txt']['action']=='ADD' and changes['LICENSE']['action']=='UNCHANGED'
    git(root,'add','-A');actual_tree=git(root,'write-tree');assert p['desired_tree']==actual_tree and not p['remote_write_authorized']
    merge={'head':'2'*40,'tree':actual_tree,'truncated':False,'entries':[{'path':n,'oid':g.blob_identity(root/n)['oid'],'mode':g.blob_identity(root/n)['mode']} for n in paths]}
    assert g.verify_post_merge(merge,expected_commit='2'*40,plan=p)['publication_gate']=='NOT_EVALUATED'
    with pytest.raises(g.PublicationContractError):g.verify_post_merge(merge,expected_commit='3'*40,plan=p)


@pytest.mark.parametrize('fault',['truncated','missing','duplicate','mode','oid','drift','symlink'])
def test_remote_snapshot_fail_closed(tmp_path,fault):
    root=tmp_path/'repo';snap=make_tree(root);head=snap['head'];tree=snap['tree'];x=deepcopy(snap)
    if fault=='truncated':x['truncated']=True
    elif fault=='missing':x['entries'].pop()
    elif fault=='duplicate':x['entries'].append(x['entries'][0])
    elif fault=='mode':x['entries'][0]['mode']='100755'
    elif fault=='oid':x['entries'][0]['oid']='0'*40
    elif fault=='drift':x['head']='2'*40
    elif fault=='symlink':x['entries'][0]['mode']='120000'
    with pytest.raises((g.PublicationContractError,ValueError)):g.verify_snapshot(x,expected_head=head,expected_tree=tree)


def test_no_unreviewed_delete_metadata_removal_or_drift(tmp_path):
    root=tmp_path/'repo';snap=make_tree(root);paths={x['path'] for x in snap['entries']};r=review(root,paths)
    with pytest.raises(g.PublicationContractError,match='DISPOSITION'):plan(root,snap,review(root,paths-{'delete.bin'}))
    with pytest.raises(g.PublicationContractError,match='METADATA'):plan(root,snap,review(root,paths-{'LICENSE'}),{'LICENSE':'bad'})
    (root/'README.md').write_text('drift')
    with pytest.raises(g.PublicationContractError,match='DRIFT'):plan(root,snap,r)


def test_private_and_symlink_paths_are_never_silent_public_entries(tmp_path):
    root=tmp_path/'repo';snap=make_tree(root);paths={x['path'] for x in snap['entries']};(root/'validation').mkdir();(root/'validation'/'x').write_text('private fixture')
    with pytest.raises(g.PublicationContractError,match='PRIVATE'):plan(root,snap,review(root,paths|{'validation/x'}))
    (root/'alias').symlink_to(root/'a',target_is_directory=True)
    with pytest.raises(g.PublicationContractError,match='SYMLINK_ANCESTOR'):plan(root,snap,review(root,paths|{'alias/z'}))


def test_blob_identity_ignores_legitimate_read_atime(tmp_path):
    import os
    p=tmp_path/'file';p.write_bytes(b'\x00byte content');os.utime(p,ns=(1000000000,p.stat().st_mtime_ns))
    actual=g.blob_identity(p)
    assert actual['oid']==g.git_object_id('blob',b'\x00byte content')
    assert actual['sha256']==hashlib.sha256(b'\x00byte content').hexdigest()
