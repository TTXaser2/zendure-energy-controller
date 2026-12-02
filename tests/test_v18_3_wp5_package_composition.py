# SPDX-License-Identifier: AGPL-3.0-or-later
"""Local synthetic archive contract; no product release build or publish."""
from copy import deepcopy
import hashlib
import os
from pathlib import Path
import zipfile
import pytest
from tools import package_composition as c


def tree(root):
    root.mkdir()
    content={'version.py':b'version = "18.3.0"','tools/install_zendure_controller.sh':b'#!/bin/sh\nexit 0',
             'runtime.py':b'print("fixture")','static/vendor/chart.js':b'// fixture chart',
             'docs/architecture/uml/manifest.json':b'{"fixture":true}', 'docs/ZEC_Technisches_Datenblatt.pdf':b'fixture doc',
             'validation/original.log':b'original evidence', 'tests/test_runtime.py':b'# synthetic test',
             'docs/history/old.png':b'old synthetic diagram'}
    for n,b in content.items():
        p=root/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b);p.chmod(0o755 if n.endswith('.sh') else 0o644)
    return {n:{'disposition':'EVIDENCE' if n.startswith(('validation/','tests/','docs/history/')) else 'INSTALLER',
               'reason':'Original evidence retained' if n.startswith(('validation/','tests/','docs/history/')) else 'Reviewed fixture dependency'} for n in content}


def plan(root, classification, **kwargs):
    required=['version.py','tools/install_zendure_controller.sh','runtime.py','static/vendor/chart.js','docs/architecture/uml/manifest.json','docs/ZEC_Technisches_Datenblatt.pdf']
    return c.create_plan(root,version='18.3.0',build='fixture-v18.3.0',classification=classification,required=required,**kwargs)


def test_three_archives_independent_reproducibility_and_exact_index(tmp_path):
    a=tmp_path/'a';b=tmp_path/'b';cl=tree(a);tree(b)
    for p in b.rglob('*'):
        if p.is_file():os.utime(p,(1234567890,1234567890))
    pa,pb=plan(a,cl),plan(b,cl);assert pa==pb
    oa=tmp_path/'outa';ob=tmp_path/'outb';oa.mkdir();ob.mkdir()
    for k in c.CLASSES:
        ca=c.build_archive(a,oa,pa,k);cb=c.build_archive(b,ob,pb,k);assert ca==cb
    index=c.build_index(oa,pa);h=hashlib.sha256(c.canonical_json(index)).hexdigest();assert c.verify_index(oa,pa,index,expected_index_sha256=h)['release_gate']=='NOT_EVALUATED'
    assert index['archives']['source']['members']==9 and index['archives']['installer']['members']==6 and index['archives']['evidence']['members']==3
    with zipfile.ZipFile(oa/c.archive_name(pa,'source')) as z:
        assert all(z.read(c.archive_root(pa,'source')+'/'+n)==(a/n).read_bytes() for n in cl)
    (oa/c.archive_name(pa,'evidence')).unlink()
    with pytest.raises(c.CompositionError):c.verify_index(oa,pa,index,expected_index_sha256=h)


def test_unclassified_missing_private_and_required_paths(tmp_path):
    a=tmp_path/'a';cl=tree(a);(a/'unexpected.png').write_bytes(b'new')
    with pytest.raises(c.CompositionError,match='CLASSIFICATION_MISMATCH'):plan(a,cl)
    (a/'unexpected.png').unlink();q=deepcopy(cl);q['validation/original.log']['disposition']='INSTALLER'
    with pytest.raises(c.CompositionError,match='PRIVATE_OR_VOLATILE'):plan(a,q)
    q=deepcopy(cl);q['runtime.py']['disposition']='EVIDENCE'
    with pytest.raises(c.CompositionError,match='REQUIRED_DEPENDENCY'):plan(a,q)
    (a/'docs/ZEC_Technisches_Datenblatt.pdf').unlink()
    with pytest.raises(c.CompositionError,match='CLASSIFICATION_MISMATCH'):plan(a,cl)


def test_duplicate_hash_exception_exact_paths_and_no_blanket_allowance(tmp_path):
    a=tmp_path/'a';cl=tree(a);p=a/'copy.py';p.write_bytes((a/'runtime.py').read_bytes());cl['copy.py']={'disposition':'INSTALLER','reason':'fixture'}
    with pytest.raises(c.CompositionError,match='INSTALLER_DUPLICATES'):plan(a,cl)
    e={'sha256':c.file_sha(p),'paths':['copy.py','runtime.py'],'reason':'fixture explicit identical dependency'}
    assert plan(a,cl,duplicate_exceptions=[e])
    e['paths'].append('version.py')
    with pytest.raises(c.CompositionError,match='INSTALLER_DUPLICATES'):plan(a,cl,duplicate_exceptions=[e])


@pytest.mark.parametrize('mutation',['content','mode','extra','symlink'])
def test_tree_drift_fails_before_zip(tmp_path,mutation):
    a=tmp_path/'a';cl=tree(a);p=plan(a,cl);out=tmp_path/'out';out.mkdir()
    if mutation=='content':(a/'runtime.py').write_bytes(b'drift')
    elif mutation=='mode':(a/'runtime.py').chmod(0o755)
    elif mutation=='extra':(a/'extra').write_bytes(b'x')
    else:(a/'alias').symlink_to(a/'runtime.py')
    with pytest.raises(c.CompositionError):c.build_archive(a,out,p,'installer')
    assert not list(out.iterdir())


@pytest.mark.parametrize('name',['../bad','/absolute','bad\\path','a//b','a/./b','a/../b','x:ads','x\x00','a.','e\u0301'])
def test_unsafe_paths(name):
    with pytest.raises(c.CompositionError):c.safe_path(name)


@pytest.mark.parametrize('names',[['A.py','a.py'],['A/x','a/y'],['a','a/b'],['x','x']])
def test_collisions(names):
    with pytest.raises(c.CompositionError):c.check_paths(names)


def test_corruption_wrong_name_index_and_non_clobber(tmp_path):
    a=tmp_path/'a';cl=tree(a);p=plan(a,cl);out=tmp_path/'out';out.mkdir()
    for k in c.CLASSES:c.build_archive(a,out,p,k)
    i=c.build_index(out,p);h=hashlib.sha256(c.canonical_json(i)).hexdigest()
    target=out/c.archive_name(p,'installer');old=target.read_bytes()
    with pytest.raises(c.CompositionError,match='ARCHIVE_ALREADY_EXISTS'):c.build_archive(a,out,p,'installer')
    assert target.read_bytes()==old
    with pytest.raises(c.CompositionError,match='EXTERNAL_INDEX_HASH_MISMATCH'):c.verify_index(out,p,i,expected_index_sha256='0'*64)
    target.write_bytes(old[:40]);
    with pytest.raises(c.CompositionError):c.verify_index(out,p,i,expected_index_sha256=h)
    target.write_bytes(old)
    target.rename(out/'wrong.zip')
    with pytest.raises(c.CompositionError):c.verify_index(out,p,i,expected_index_sha256=h)


def test_size_growth_never_automatic_release_pass():
    assert c.size_review(101,100,explanation='fixture')['status']=='GROWTH_REVIEW_REQUIRED'
    assert c.size_review(99,100)['release_gate']=='NOT_EVALUATED'


def test_classification_cannot_override_inventory_and_dot_not_path(tmp_path):
    a=tmp_path/'a';cl=tree(a);cl['runtime.py']['sha256']='0'*64
    with pytest.raises(c.CompositionError,match='CLASSIFICATION_ENTRY_SCHEMA'):plan(a,cl)
    with pytest.raises(c.CompositionError):c.safe_path('.')


def test_exact_current_build_evidence_exception_only(tmp_path):
    a=tmp_path/'a';cl=tree(a);n='validation/V18_3_0_BUILD_EVIDENCE.json';(a/n).write_text('synthetic current build evidence')
    cl[n]={'disposition':'INSTALLER','reason':'Exact current installer preflight input'}
    assert plan(a,cl)
    n='validation/V18_2_0_BUILD_EVIDENCE.json';(a/n).write_text('old evidence');cl[n]={'disposition':'INSTALLER','reason':'old'}
    with pytest.raises(c.CompositionError,match='PRIVATE_OR_VOLATILE'):plan(a,cl)


def test_legacy_builder_cannot_bypass_a7(tmp_path):
    from tools import release_package
    a=tmp_path/'a';tree(a);out=tmp_path/'no-release.zip'
    result=release_package.build(a,out,'18.3.0')
    assert result['errors']==['A7_EXPLICIT_COMPOSITION_PLAN_REQUIRED'] and not result['ok']
    assert not out.exists()
