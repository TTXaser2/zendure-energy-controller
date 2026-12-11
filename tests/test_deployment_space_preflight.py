"""DEP-003: all destinations/fixtures isolated; no sudo or actual service changes."""
from pathlib import Path
import hashlib
import json
import os
import re
import subprocess
import sys
import zipfile

import pytest
from tools import deployment_contract as dc

M = dc.SPACE_MIB
ROOT = Path(__file__).resolve().parents[1]


def location(device, free, inodes=100000):
    return lambda path: (path, device, 4096, free, inodes)


def test_same_device_demand_cumulative(monkeypatch, tmp_path):
    monkeypatch.setattr(dc, '_space_location', location(1, 200*M))
    one = [('backup', tmp_path/'downloads', 50*M, 1)]
    two = [('restore', tmp_path/'opt', 50*M, 1)]
    assert dc._space_budget(one)['ok'] and dc._space_budget(two)['ok']
    result = dc._space_budget(one+two)
    assert not result['ok'] and len(result['devices']) == 1
    assert len(result['devices'][0]['items']) == 2


def test_distinct_devices_and_lower_observed_capacity(monkeypatch, tmp_path):
    a,b,c = (tmp_path/name for name in ('a','b','c'))
    monkeypatch.setattr(dc, '_space_location', lambda p: (p, 2 if p==b else 1,4096,190*M if p==c else 200*M,100000))
    assert dc._space_budget([('a',a,50*M,1),('b',b,50*M,1)])['ok']
    result=dc._space_budget([('a',a,50*M,1),('c',c,15*M,1)])
    assert not result['ok'] and result['devices'][0]['available_bytes']==190*M


def test_inode_shortage(monkeypatch,tmp_path):
    monkeypatch.setattr(dc,'_space_location',location(1, 2**40, 100))
    assert not dc._space_budget([('copy',tmp_path,0,100)])['ok']


def snapshot(path):
    return {str(p.relative_to(path)): (hashlib.sha256(p.read_bytes()).hexdigest(),p.stat().st_mode)
            for p in path.rglob('*') if p.is_file()}


def inputs(tmp_path):
    stage=tmp_path/'stage'; staged=stage/'root'; staged.mkdir(parents=True)
    (staged/'version.py').write_text('new')
    target=tmp_path/'opt'/'zec'; target.mkdir(parents=True)
    (target/'config.json').write_text('{}'); (target/'db.sqlite3').write_bytes(b'db')
    download=tmp_path/'downloads'; download.mkdir()
    root_artifact=tmp_path/'etc'/'service'; root_artifact.parent.mkdir(); root_artifact.write_text('old')
    return dict(phase='transaction',stage=stage,staged_root=staged,target=target,mode=dc.STATE_SUPPORTED_UPDATE,
                download=download,root_backup=tmp_path/'var'/'backup',root_artifacts=[root_artifact],graph_db=target/'db.sqlite3')


def test_update_transaction_actual_tree_read_only(monkeypatch,tmp_path):
    kw=inputs(tmp_path); before=snapshot(tmp_path)
    monkeypatch.setattr(dc,'_space_location',location(7, 2**40))
    result=dc.installation_space_preflight(**kw)
    assert result['ok'],result
    items=result['devices'][0]['items']; purposes={i['purpose'] for i in items}
    assert {'complete_backup_tar_and_config','complete_rollback_sibling_tree','install_copy_compile_runtime','root_artifact_backup','root_artifact_install_restore'} <= purposes
    assert result['devices'][0]['required_bytes']==sum(i['bytes'] for i in items)
    assert snapshot(tmp_path)==before and not kw['root_backup'].exists()


def test_separate_external_graph_mount(monkeypatch,tmp_path):
    kw=inputs(tmp_path); db=tmp_path/'external'/'history.db';db.parent.mkdir();db.write_bytes(b'old')
    kw['graph_db']=db
    monkeypatch.setattr(dc,'_space_location',lambda p:(p,2 if p==db.parent else 1,4096,2**40,100000))
    r=dc.installation_space_preflight(**kw)
    assert r['ok'] and len(r['devices'])==2
    assert r['devices'][1]['items'][0]['purpose']=='external_graph_runtime_headroom'


def test_fresh_no_update_backup(monkeypatch,tmp_path):
    kw=inputs(tmp_path); target=kw['target']; (target/'config.json').unlink(); (target/'db.sqlite3').unlink(); target.rmdir()
    kw.update(mode=dc.STATE_CLEAN_FRESH_INSTALL,graph_db=None)
    monkeypatch.setattr(dc,'_space_location',location(1,2**40))
    r=dc.installation_space_preflight(**kw)
    assert r['ok'] and not target.exists()
    assert not any(i['purpose'].startswith('complete_') for i in r['devices'][0]['items'])


@pytest.mark.parametrize('fault',['statvfs','mountinfo','tree','unknown_graph','target_symlink'])
def test_estimation_failure_is_closed(monkeypatch,tmp_path,fault):
    kw=inputs(tmp_path)
    def fail(*a,**k): raise OSError('fixture IO failure')
    if fault=='statvfs': monkeypatch.setattr(dc,'_space_location',fail)
    elif fault=='mountinfo': monkeypatch.setattr(dc,'_space_reject_mounts',fail)
    elif fault=='tree': monkeypatch.setattr(dc,'_space_tree',fail)
    elif fault=='unknown_graph': kw['graph_db']=None
    else: kw['target']=tmp_path/'symlink';kw['target'].symlink_to(tmp_path/'opt'/'zec',target_is_directory=True)
    before=snapshot(tmp_path);r=dc.installation_space_preflight(**kw)
    assert not r['ok'] and r['error'].startswith('CAPACITY_NOT_ESTABLISHED:')
    assert snapshot(tmp_path)==before


def test_zip_estimate_uncompressed_and_implicit_dirs(monkeypatch,tmp_path):
    z=tmp_path/'payload.zip'
    with zipfile.ZipFile(z,'w',zipfile.ZIP_DEFLATED) as a: a.writestr('root/sub/file',b'0'*M)
    assert dc._space_zip(z)==(M,3)
    monkeypatch.setattr(dc,'_space_location',location(1,2**40))
    r=dc.installation_space_preflight(phase='stage',stage=tmp_path/'staging',archive=z)
    assert r['ok'] and not (tmp_path/'staging').exists()
    assert r['devices'][0]['required_bytes']>=3*M


@pytest.mark.parametrize('member',['../escape','/absolute','root\\bad'])
def test_reject_unsafe_zip_member(tmp_path,member):
    z=tmp_path/'payload.zip'
    with zipfile.ZipFile(z,'w') as a: a.writestr(member,b'x')
    assert not dc.installation_space_preflight(phase='stage',stage=tmp_path/'stage',archive=z)['ok']


def test_invalid_zip_and_existing_stage(tmp_path):
    z=tmp_path/'payload.zip'; z.write_bytes(b'invalid')
    assert not dc.installation_space_preflight(phase='stage',stage=tmp_path/'stage',archive=z)['ok']
    stage=tmp_path/'stage';stage.mkdir();(stage/'keep').write_text('keep')
    assert not dc.installation_space_preflight(phase='stage',stage=stage,archive=z)['ok']
    assert (stage/'keep').read_text()=='keep'


def test_actual_location_uses_existing_ancestor(tmp_path):
    p,dev,block,free,inodes=dc._space_location(tmp_path/'missing'/'nested')
    assert p==tmp_path.resolve() and dev==tmp_path.stat().st_dev and block>0 and free>=0


def test_shell_gate_failure_exits_before_mutation_and_no_large_support(tmp_path):
    source=(ROOT/'tools/install_zendure_controller.sh').read_text()
    function=re.search(r'^space_preflight_gate\(\) \{\n.*?^}',source,re.M|re.S).group(0)
    # Force CLI to return fail using a corrupt ZIP. Test real shell gate only.
    z=tmp_path/'bad.zip';z.write_bytes(b'bad')
    script='set -Eeuo pipefail\ncleanup_stage() { echo cleanup; }\n'+function+'\nspace_preflight_gate "$1" space-preflight --phase stage --stage "$2" --archive "$3"\necho MUTATION\n'
    p=subprocess.run(['bash','-c',script,'_',str(ROOT/'tools/deployment_contract.py'),str(tmp_path/'stage'),str(z)],capture_output=True,text=True,timeout=10)
    assert p.returncode==1 and 'STORAGE_PREFLIGHT=FAIL' in p.stdout and 'PRODUCTIVE_CHANGES=NONE' in p.stdout
    assert 'MUTATION' not in p.stdout and not (tmp_path/'stage').exists()
    assert source.index('space_preflight_gate "$SCRIPT_DIR/deployment_contract.py"') < source.index('unzip -q "$ZIP"')
    assert source.index('space_preflight_gate "$STAGED_ROOT/tools/deployment_contract.py"') < source.index('echo "PREFLIGHT_RESULT=PASS"') < source.index('zec_backup_root_artifacts "$ROOT_ARTIFACT_BACKUP"')
