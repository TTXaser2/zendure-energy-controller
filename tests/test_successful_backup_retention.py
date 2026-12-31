"""Successful-update backup policy: exact pairs, current commit and stable lock."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest
from tools import deployment_contract as dc


@pytest.fixture
def layout(tmp_path):
    target=tmp_path/'opt/zendure-controller'; target.mkdir(parents=True)
    download=tmp_path/'home/pi/Downloads'; download.mkdir(parents=True)
    record=download.parent/'.zec-deployment-state.json'
    fd=os.open(target.parent,os.O_RDONLY|os.O_DIRECTORY)
    fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
    try:
        yield target,download,record,fd
    finally:
        os.close(fd)


def write_report(path,data):
    path.write_text(json.dumps(data)); path.chmod(0o600)


def make_update(layout,stamp,version='18.4.4',commit=True):
    target,download,record,fd=layout
    archive=download/f'zendure-controller-backup-{stamp}.tar.gz'
    config=download/f'config.pre-v{version}.{stamp}.json'
    report=download/f'zec_v{version.replace(".","_")}_install_report_{stamp}.json'
    archive.write_bytes(('archive '+stamp).encode());archive.chmod(0o600)
    config.write_text('{}');config.chmod(0o600)
    backup={'path':str(archive),'sha256':hashlib.sha256(archive.read_bytes()).hexdigest(),'size':archive.stat().st_size}
    data=dict(format='ZEC_V16_2_0_INSTALL_REPORT_V1',status='ok',install_mode='SUPPORTED_UPDATE',
              target={'version':version,'build_id':f'v{version}-20261215'},
              source={'version':'18.4.3','build_id':'v18.4.3-20261211'},package_sha256='a'*64,
              release_backup=backup,config_backup=str(config),
              backup_file_signatures=dc._successful_backup_pair_signature((archive,config)))
    write_report(report,data)
    phases=['PREPARING','PREPARED','TREE_MUTATED']+(['COMMITTED'] if commit else [])
    for phase in phases:
        result=dc.record_deployment_phase(record=record,target=target,transaction_id=stamp,phase=phase,
                   operation='INSTALL',package_sha256='a'*64,source_build=data['source']['build_id'],
                   target_build=data['target']['build_id'],install_report=str(report),
                   backup=str(archive),backup_sha256=backup['sha256'],backup_size=backup['size'])
        assert result['ok'],result
    return report,archive,config


def retain(layout,report,**kwargs):
    target,download,record,fd=layout
    return dc.retain_successful_update_backups(**dict(target=target,record=record,report=report,download=download,lock_fd=fd,**kwargs))


def test_two_latest_managed_pairs_and_legacy_evidence_preserved(layout):
    target,download,record,fd=layout
    legacy=download/'zendure-controller-backup-20260101_000000.tar.gz';legacy.write_bytes(b'unknown')
    root_snapshot=download/'root-snapshot-fixture';root_snapshot.mkdir()
    (root_snapshot/'keep').write_text('root artifact')
    sets=[]
    for i in range(1,5):
        pair=make_update(layout,f'20261215_00000{i}');sets.append(pair)
        result=retain(layout,pair[0]);assert result['ok'],result
    assert [s[1].exists() for s in sets]==[False,False,True,True]
    assert [s[2].exists() for s in sets]==[False,False,True,True]
    assert all(s[0].exists() for s in sets)
    assert json.loads(sets[0][0].read_text())['managed_backup_retention']['state']=='REMOVED'
    assert legacy.read_bytes()==b'unknown' and (root_snapshot/'keep').read_text()=='root artifact'
    assert retain(layout,sets[-1][0])['removed']==[]


def test_uncommitted_report_never_enrolled(layout):
    report,archive,config=make_update(layout,'20261215_000001',commit=False)
    before=report.read_bytes()
    result=retain(layout,report)
    assert not result['ok'] and archive.exists() and config.exists() and report.read_bytes()==before


def test_unmarked_successful_old_report_is_not_disposable(layout):
    old=make_update(layout,'20261215_000001')
    newer=make_update(layout,'20261215_000002'); assert retain(layout,newer[0])['ok']
    latest=make_update(layout,'20261215_000003'); result=retain(layout,latest[0]);assert result['ok']
    assert old[1].exists() and old[2].exists() and result['legacy_reports']==1


@pytest.mark.parametrize('fault',['archive_changed','config_changed','missing_config','hardlink','symlink','wrong_path'])
def test_changed_or_unsafe_old_pair_preserved(layout,fault):
    first=make_update(layout,'20261215_000001');assert retain(layout,first[0])['ok']
    second=make_update(layout,'20261215_000002');assert retain(layout,second[0])['ok']
    third=make_update(layout,'20261215_000003')
    if fault=='archive_changed': first[1].write_bytes(b'changed archive')
    elif fault=='config_changed':first[2].write_text('{"changed":true}')
    elif fault=='missing_config':first[2].unlink()
    elif fault=='hardlink':os.link(first[1],first[1].with_suffix('.other'))
    elif fault=='symlink':
        first[1].unlink();first[1].symlink_to(third[1])
    elif fault=='wrong_path':
        data=json.loads(first[0].read_text());data['release_backup']['path']=str(third[1]);write_report(first[0],data)
    result=retain(layout,third[0]); assert not result['ok'] and result['review_required'],result
    assert first[1].exists() and second[1].exists() and third[1].exists()


def test_wrong_or_conflicting_lock_cannot_prune(layout):
    pair=make_update(layout,'20261215_000001')
    target,download,record,fd=layout
    another=os.open(target.parent,os.O_RDONLY|os.O_DIRECTORY)
    try:
        result=dc.retain_successful_update_backups(target=target,record=record,report=pair[0],download=download,lock_fd=another)
        assert not result['ok'] and pair[1].exists()
    finally:os.close(another)


def test_child_cli_inherits_exact_lock(layout):
    target,download,record,fd=layout
    pair=make_update(layout,'20261215_000001')
    result=subprocess.run([sys.executable,str(Path(dc.__file__)),'retain-successful-update-backups',
        '--target',str(target),'--record',str(record),'--report',str(pair[0]),'--download',str(download),
        '--lock-fd',str(fd),'--json'],pass_fds=(fd,),capture_output=True,text=True,timeout=10)
    assert result.returncode==0,result.stdout+result.stderr
    assert json.loads(result.stdout)['ok']


def test_clock_reversal_and_duplicate_stamp_fail_closed(layout):
    one=make_update(layout,'20261215_000004');assert retain(layout,one[0])['ok']
    two=make_update(layout,'20261215_000003');result=retain(layout,two[0]);assert not result['ok']
    assert one[1].exists() and two[1].exists()
    three=make_update(layout,'20261215_000005')
    duplicate=three[0].with_name(three[0].name.replace('18_4_4','18_4_3'))
    write_report(duplicate,{})
    assert not retain(layout,three[0])['ok']
    assert all(s[1].exists() for s in (one,two,three))


def test_installer_retention_only_after_success_and_not_rollback():
    script=(Path(dc.__file__).parent/'install_zendure_controller.sh').read_text()
    assert script.index('BACKUP_FILE_SIGNATURES="$(python3') < script.index('zec_deployment_record PREPARED')
    assert script.index('zec_deployment_record COMMITTED') < script.index('retain-successful-update-backups')
    assert script.index('trap - ERR EXIT\nif ! zec_deployment_record COMMITTED') < script.index('retain-successful-update-backups')
