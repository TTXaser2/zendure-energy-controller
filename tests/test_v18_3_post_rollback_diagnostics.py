"""Post-rollback evidence is bounded, read-only and redacted before publication."""
import json
from types import SimpleNamespace
from unittest.mock import patch
import zipfile

import pytest
from tools import zec_support_bundle as support

EXPECTED={'version':'18.2.0','build_id':'v18.2.0-20261112'}
UNITS=support.ROLLBACK_UNITS
BEFORE={u:i==0 for i,u in enumerate(UNITS)}
SERVICES={u:{'state':'active' if i==0 else 'inactive','observed':True} for i,u in enumerate(UNITS)}
SNAP={'health':{**EXPECTED,'alive':True},'ready':{**EXPECTED,'ready':True}}


@pytest.mark.parametrize('fault,expected',[(None,'ROLLBACK_VERIFIED'),('degraded','ROLLBACK_COMPLETED_WITH_WARNINGS'),('rc','ROLLBACK_FAILED_OR_UNVERIFIED'),('disk','ROLLBACK_FAILED_OR_UNVERIFIED'),('health','ROLLBACK_FAILED_OR_UNVERIFIED'),('ready','ROLLBACK_FAILED_OR_UNVERIFIED'),('service','ROLLBACK_FAILED_OR_UNVERIFIED'),('unobserved','ROLLBACK_FAILED_OR_UNVERIFIED'),('inactive_before','ROLLBACK_COMPLETED_WITH_WARNINGS')])
def test_rollback_verdict(fault,expected):
    import copy
    services=copy.deepcopy(SERVICES);snap=copy.deepcopy(SNAP);before=dict(BEFORE);installed=dict(EXPECTED);rc=0
    if fault=='degraded':snap['ready']['ready']=False
    elif fault=='rc':rc=7
    elif fault=='disk':installed['build_id']='wrong'
    elif fault=='health':snap['health']['alive']=False
    elif fault=='ready':snap['ready']['version']='wrong'
    elif fault=='service':services[UNITS[0]]['state']='inactive'
    elif fault=='unobserved':services[UNITS[0]]['observed']=False
    elif fault=='inactive_before':before[UNITS[0]]=False;services[UNITS[0]]['state']='inactive';snap={}
    assert support.rollback_verification('SUPPORTED_UPDATE',rc,True,EXPECTED,installed,before,services,snap)[0]==expected


@pytest.mark.parametrize('exists,rc,expected',[(False,0,'ROLLBACK_VERIFIED'),(True,0,'ROLLBACK_FAILED_OR_UNVERIFIED'),(False,1,'ROLLBACK_FAILED_OR_UNVERIFIED')])
def test_fresh_rollback_never_invents_prior_runtime(exists,rc,expected):
    services={u:{'state':'unknown','observed':True} for u in UNITS};before={u:False for u in UNITS}
    result,reason=support.rollback_verification('CLEAN_FRESH_INSTALL',rc,exists,EXPECTED,{},before,services,{})
    assert result==expected
    if result=='ROLLBACK_VERIFIED':assert 'NO_PRIOR_RUNTIME' in reason


def test_post_capture_redacted_then_appended_to_existing_support(tmp_path):
    work=tmp_path/'fixture.work';work.mkdir(mode=0o700)
    pre=work/'health.json';pre.write_text('{"version":"18.3.0"}')
    target=tmp_path/'restored';target.mkdir();(target/'version.py').write_text('APP_VERSION="18.2.0"\nAPP_BUILD_ID="v18.2.0-20261112"\nAPP_VERSION_LABEL="V18.2.0"\n')
    (target/'config.json').write_text(json.dumps({'WEB_PORT':8099,'MQTT_PASSWORD':'SYNTHETIC-ROLLBACK-CREDENTIAL'}))
    args=SimpleNamespace(work_dir=str(work),target=str(target),source_version=EXPECTED['version'],source_build_id=EXPECTED['build_id'],
                         install_mode='SUPPORTED_UPDATE',rollback_exit_code=0,since_epoch=123,controller_was_active=1,replay_was_active=0,preview_was_active=0)
    def capture(staged,name,command,timeout):
        assert command[0]=='journalctl' and '@123' in command and timeout==6
        (staged/(name+'.txt')).write_text('MQTT_PASSWORD=SYNTHETIC-ROLLBACK-CREDENTIAL\n')
    snapshot={'health':{**EXPECTED,'alive':True,'Authorization':'SYNTHETIC-ROLLBACK-CREDENTIAL'},'ready':{**EXPECTED,'ready':False}}
    with patch.object(support,'_rollback_service_states',return_value=SERVICES),patch.object(support,'_rollback_runtime_snapshot',return_value=snapshot) as fetch,patch.object(support,'run_capture',side_effect=capture):
        result=support.capture_post_rollback(args)
    assert result=='ROLLBACK_COMPLETED_WITH_WARNINGS'
    fetch.assert_called_once_with('http://127.0.0.1:8099')
    assert pre.read_text()=='{"version":"18.3.0"}'
    archive=support.finalize(work,tmp_path,'update_rollback_completed',0,result)
    with zipfile.ZipFile(archive) as z:
        assert z.testzip() is None
        assert not any(b'SYNTHETIC-ROLLBACK-CREDENTIAL' in z.read(n) for n in z.namelist())
        post=json.loads(z.read('fixture/post_rollback/verification.json'))
        assert post['reason']=='PRIOR_RUNTIME_ALIVE_READINESS_DEGRADED'
        assert post['automatic_repairs_performed'] is False and post['runtime_readiness_verified'] is False
        assert json.loads(z.read('fixture/rollback_result.json'))=={'result':'update_rollback_completed','exit_code':0,'verification':result,'recorded_epoch_s':json.loads(z.read('fixture/rollback_result.json'))['recorded_epoch_s']}
    assert json.loads((target/'config.json').read_text())['MQTT_PASSWORD']=='SYNTHETIC-ROLLBACK-CREDENTIAL'


def test_redaction_failure_never_attaches_raw_post_data(tmp_path):
    work=tmp_path/'fixture.work';work.mkdir(mode=0o700);target=tmp_path/'fresh'
    args=SimpleNamespace(work_dir=str(work),target=str(target),source_version=EXPECTED['version'],source_build_id=EXPECTED['build_id'],
                         install_mode='CLEAN_FRESH_INSTALL',rollback_exit_code=0,since_epoch=123,controller_was_active=0,replay_was_active=0,preview_was_active=0)
    with patch.object(support,'_rollback_service_states',return_value={u:{'state':'unknown','observed':True} for u in UNITS}),patch.object(support,'_rollback_runtime_snapshot',side_effect=AssertionError),patch.object(support,'run_capture'),patch.object(support,'sanitize_work_tree',side_effect=RuntimeError('synthetic redaction failure')):
        with pytest.raises(RuntimeError):support.capture_post_rollback(args)
    assert not list(work.iterdir())
    assert sorted(p.name for p in tmp_path.iterdir())==['fixture.work']


def test_fresh_rollback_dangling_target_not_verified(tmp_path):
    work=tmp_path/'fixture.work';work.mkdir(mode=0o700)
    target=tmp_path/'fresh';target.symlink_to(tmp_path/'missing')
    args=SimpleNamespace(work_dir=str(work),target=str(target),source_version=EXPECTED['version'],source_build_id=EXPECTED['build_id'],
                         install_mode='CLEAN_FRESH_INSTALL',rollback_exit_code=0,since_epoch=123,controller_was_active=0,replay_was_active=0,preview_was_active=0)
    with patch.object(support,'_rollback_service_states',return_value={u:{'state':'unknown','observed':True} for u in UNITS}),patch.object(support,'_rollback_runtime_snapshot',side_effect=AssertionError),patch.object(support,'run_capture'):
        assert support.capture_post_rollback(args)=='ROLLBACK_FAILED_OR_UNVERIFIED'
    assert json.loads((work/'post_rollback'/'verification.json').read_text())['target_exists'] is True


@pytest.mark.parametrize('scenario,wanted,attempts',[
    ('late_start','ROLLBACK_VERIFIED',6),
    ('no_response','ROLLBACK_FAILED_OR_UNVERIFIED',90),
    ('restore_failed','ROLLBACK_FAILED_OR_UNVERIFIED',0),
    ('safety_hold','ROLLBACK_FAILED_OR_UNVERIFIED',0),
    ('wrong_disk_identity','ROLLBACK_FAILED_OR_UNVERIFIED',0),
])
def test_rollback_observation_budget_and_fail_closed(tmp_path,scenario,wanted,attempts):
    work=tmp_path/'fixture.work';work.mkdir(mode=0o700)
    target=tmp_path/'restored';target.mkdir()
    build=EXPECTED['build_id'] if scenario!='wrong_disk_identity' else 'wrong'
    (target/'version.py').write_text(f'APP_VERSION="{EXPECTED["version"]}"\nAPP_BUILD_ID="{build}"\n')
    args=SimpleNamespace(work_dir=str(work),target=str(target),source_version=EXPECTED['version'],source_build_id=EXPECTED['build_id'],
                         install_mode='SUPPORTED_UPDATE',rollback_exit_code={'restore_failed':1,'safety_hold':79}.get(scenario,0),
                         since_epoch=123,controller_was_active=1,replay_was_active=0,preview_was_active=0)
    clock=[0.0]; calls=[]
    def fetch(base):
        calls.append(base)
        if scenario=='late_start' and len(calls)==6:
            return SNAP
        return {'health':{'capture_error':'URLError'},'ready':{'capture_error':'URLError'}}
    def advance(seconds):
        assert 0<seconds<=1
        clock[0]+=seconds
    with patch.object(support.time,'monotonic',side_effect=lambda:clock[0]),patch.object(support.time,'sleep',side_effect=advance), \
         patch.object(support,'_rollback_runtime_snapshot',side_effect=fetch),patch.object(support,'_rollback_service_states',return_value=SERVICES), \
         patch.object(support,'run_capture'):
        assert support.capture_post_rollback(args)==wanted
    report=json.loads((work/'post_rollback'/'verification.json').read_text())
    assert len(calls)==report['runtime_observation_attempts']==attempts
    assert report['runtime_observation_elapsed_seconds']==clock[0]
    assert report['runtime_observation_budget_seconds']==90
    assert report['automatic_repairs_performed'] is False
    assert report['runtime_readiness_verified'] is (scenario=='late_start')
