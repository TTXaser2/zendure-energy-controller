# SPDX-License-Identifier: AGPL-3.0-or-later
"""Exact existing-public retention, not a general private path allowlist."""
from copy import deepcopy
import pytest
from tools import publication_tree_contract as g


def fixture(root):
    paths={'LICENSE':b'license','README.md':b'readme','validation/old.txt':b'historical fixture',
           'CHECKPOINT_old.md':b'old fixture','.gitignore':b'private\n'}
    for n,b in paths.items():
        p=root/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b);p.chmod(0o644)
    entries={n:g.blob_identity(root/n) for n in paths}
    snap={'head':'1'*40,'tree':g.tree_identity(entries),'truncated':False,
          'entries':[{'path':n,'oid':r['oid'],'mode':r['mode']} for n,r in entries.items()]}
    return snap,set(paths)


def review(root,paths):
    return {n:{k:v for k,v in g.blob_identity(root/n).items() if k in ('sha256','size','mode')}
            |{'reason':'synthetic fixture review'} for n in paths}


def plan(root,snap,paths,retention):
    return g.plan_delta(root,review(root,paths),snap,expected_head=snap['head'],
                        expected_tree=snap['tree'],remote_only_dispositions={},
                        retained_baseline_dispositions=retention)


def test_identical_existing_private_named_paths_explicitly_retained(tmp_path):
    snap,paths=fixture(tmp_path);ret={'validation/old.txt':'already public exact blob',
                                    'CHECKPOINT_old.md':'already public exact blob'}
    (tmp_path/'README.md').write_text('new version')
    p=plan(tmp_path,snap,paths,ret)
    rows={r['path']:r for r in p['changes']}
    assert all(rows[n]['action']=='UNCHANGED' and rows[n]['disposition']==ret[n] for n in ret)
    assert rows['README.md']['action']=='CHANGE' and p['remote_write_authorized'] is False
    actual={'head':'2'*40,'tree':p['desired_tree'],'truncated':False,'entries':[
        {'path':n,'oid':g.blob_identity(tmp_path/n)['oid'],'mode':g.blob_identity(tmp_path/n)['mode']} for n in paths]}
    assert g.verify_post_merge(actual,expected_commit='2'*40,plan=p)['publication_gate']=='NOT_EVALUATED'
    with pytest.raises(g.PublicationContractError,match='PRIVATE'):g.local_public_inventory(tmp_path,review(tmp_path,paths))


@pytest.mark.parametrize('fault',['no_retention','new_private','new_with_retention','changed','mode','missing_reason','nonmapping','wrong_snapshot','symlink'])
def test_retention_fail_closed(tmp_path,fault):
    snap,paths=fixture(tmp_path);ret={'validation/old.txt':'old public blob','CHECKPOINT_old.md':'old public blob'}
    if fault=='no_retention':ret.pop('validation/old.txt')
    elif fault in ('new_private','new_with_retention'):
        n='validation/new.txt';(tmp_path/n).write_text('new');paths.add(n)
        if fault=='new_with_retention':ret[n]='not in baseline'
    elif fault=='changed':(tmp_path/'validation/old.txt').write_text('changed')
    elif fault=='mode':(tmp_path/'validation/old.txt').chmod(0o755)
    elif fault=='missing_reason':ret['validation/old.txt']=' '
    elif fault=='nonmapping':ret=['validation/old.txt']
    elif fault=='wrong_snapshot':snap['entries'][0]['oid']='0'*40
    elif fault=='symlink':
        p=tmp_path/'validation/old.txt';p.unlink();p.symlink_to(tmp_path/'README.md')
    with pytest.raises(g.PublicationContractError):plan(tmp_path,snap,paths,ret)


@pytest.mark.parametrize('name',['.git/x','__pycache__/x','validation/.pytest_cache/x'])
def test_volatile_paths_never_retained_even_if_in_snapshot(tmp_path,name):
    snap,paths=fixture(tmp_path);p=tmp_path/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text('fixture');paths.add(name)
    entries={n:g.blob_identity(tmp_path/n) for n in paths}
    snap['tree']=g.tree_identity(entries);snap['entries']=[{'path':n,'oid':r['oid'],'mode':r['mode']} for n,r in entries.items()]
    with pytest.raises(g.PublicationContractError,match='PRIVATE'):
        plan(tmp_path,snap,paths,{n:'synthetic existing' for n in paths})
