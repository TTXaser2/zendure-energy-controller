# SPDX-License-Identifier: AGPL-3.0-or-later
import contextlib
import json
import sqlite3
import time
import uuid
import pytest
from tools import hotfix_update as up, recover_command as rc
from command_lifecycle import CommandPublishReceipt, UnresolvedCommandWrites
from operational_events import OperationalEventJournal
from state import ControllerState


def payload(n=42):
    owner = dict(active=True,pid=90,build_id=up.APP_BUILD_ID,since_utc='start')
    health = dict(status='ok',alive=True,version=up.APP_VERSION,build_id=up.APP_BUILD_ID,instance_owner=owner)
    settings = dict(startup_mode="NORMAL",config_health="valid",effective_source="primary",pending_restart=False)
    guards = dict(ok=False,unresolved_write=True,continuity_arm_failed=False,lifecycle_state="UNRESOLVED_WRITE")
    checks = dict(controller=dict(consecutive_errors=0),mqtt=dict(ok=True,connected=True),command_guards=guards)
    ready = dict(health,ready=False,status="degraded",checks=checks,failed_checks=["command_guards"],
                 settings_runtime=settings)
    status = dict(zendure_command_input_limit_w=0,zendure_command_output_limit_w=0,
                  zendure_system_signed_power=0,controller_build_id=up.APP_BUILD_ID,instance_owner_pid=90,instance_owner_active=True,
                  instance_owner_build_id=up.APP_BUILD_ID,command_lifecycle_state='UNRESOLVED_WRITE',
                  command_unresolved_write=dict(state='OPEN_HISTORY',historical_only=True,
                      binding_consistent=True,open_incidents=1,journal_id=37953),
                  command_unresolved_persistence='AVAILABLE',loop_counter=n,settings_runtime=settings)
    return health,ready,status,90


def test_separated():
    from tools.evaluate_installation_readiness import classify
    args=payload()
    assert up.protected(*args)==(90,37953,42)
    assert classify(args[1],allow_degraded_telemetry=True)[0]=='REJECT'


@pytest.mark.parametrize('which,key,value',[(0,'alive',False),(0,'build_id','old'),(1,'ready',True),
    (2,'instance_owner_pid',91),(2,'command_unresolved_persistence','DEGRADED'),
    (2,'command_lifecycle_state','OK'),(2,'loop_counter',0),(2,'zendure_command_output_limit_w',1137),
    (2,'zendure_system_signed_power',-150)])
def test_bad_protected(which,key,value):
    args=payload()
    args[which][key]=value
    with pytest.raises(ValueError):
        up.protected(*args)


def device(i):
    return dict(sn="TEST",product="solarFlow2400AC+",timestamp=int(time.time())-9+i,messageId=i,
                properties=dict(inputLimit=0,outputLimit=0,outputHomePower=0,gridInputPower=0,
                 packInputPower=0,outputPackPower=0,faultLevel=0,is_error=0,smartMode=1,dataReady=1,
                 gridState=1,acMode=2,electricLevel=46))


@pytest.mark.parametrize('key', ['inputLimit','outputLimit','outputHomePower','gridInputPower',
                                   'faultLevel','is_error','packInputPower','outputPackPower','sn','timestamp'])
def test_non_neutral(key):
    seq=[device(i) for i in range(3)]
    seq[1].get('properties' if key not in ('sn','timestamp') else 'absent',seq[1])[key]=7
    with pytest.raises(ValueError):
        rc.neutral(dict(DEVICE_ID='TEST'),lambda _:seq.pop(0),lambda _:None)


@pytest.fixture
def incident(tmp_path):
    cfg=dict(DEVICE_ID='TEST',MQTT_BROKER='localhost',MQTT_PORT=1883,OPERATIONAL_EVENTS_DB_PATH=str(tmp_path/'journal'))
    binding=('TEST',('localhost','1883'))
    anchor=rc.CommandContinuityAnchor(tmp_path/rc.LOCK)
    session=rc.CommandSessionMarker(tmp_path/rc.LOCK)
    val=rc.digest(json.dumps(binding).encode())
    anchor.record_open(val)
    journal=OperationalEventJournal(lambda:cfg,ControllerState())
    receipt=CommandPublishReceipt('output_limit',1137,'LOCAL_ACCEPTED',True,0,10,20,1,1,dispatch_sequence_id=760)
    entry=UnresolvedCommandWrites.after_mismatch_transition(None,receipt,binding,110).as_dict()
    entry.update(binding_sha256=val,incident_id=str(uuid.uuid4()))
    journal.persist_unresolved_command_write(entry["incident_id"],entry)
    with contextlib.closing(sqlite3.connect(journal.path())) as conn:
        yield conn,cfg,anchor,session


def test_close_once(incident):
    summary,_=rc.inspect(*incident)
    rows=[device(i) for i in range(3)]
    out=rc.disposition(*incident,summary,b'simulated device receipt','DEVICE_ABORTED',lambda:None,
                       lambda cfg:rc.neutral(cfg,lambda _:rows.pop(0),lambda _:None))
    assert json.loads((out/'original.json').read_bytes())['first']['value']==1137
    assert (out/'retired.marker').read_bytes()==(out/'anchor.json').read_bytes()
    assert incident[2].load()==(False,None)
    assert incident[0].execute('select status from operational_events').fetchone()==('resolved',)
    with pytest.raises(ValueError):
        rc.inspect(*incident)


@pytest.mark.parametrize('case',['owner','wrong_device','wrong_incident','no_proof','wrong_decision','multiple','unclean','power','db_failure'])
def test_fail_closed(incident,case):
    conn,cfg,anchor,session=incident
    summary,_=rc.inspect(*incident)
    if case=='wrong_device':cfg['DEVICE_ID']='OTHER'
    if case=='wrong_incident':summary['journal_id']+=1
    if case=='multiple':
        conn.execute("UPDATE operational_events SET occurrence_count=2")
    if case=='unclean':session.arm(summary['binding'])
    if case=='db_failure':
        conn.execute("CREATE TRIGGER fail BEFORE UPDATE ON operational_events BEGIN SELECT RAISE(FAIL,'blocked'); END")
    conn.commit()
    def recheck():
        if case=='owner':raise ValueError('owner appeared')
    seq=[device(i) for i in range(3)]
    if case=='power':seq[1]['properties']['outputHomePower']=200
    with pytest.raises((ValueError,sqlite3.Error)):
        rc.disposition(*incident,summary,b'' if case=='no_proof' else b'fixture',
                       'TIMEOUT' if case=='wrong_decision' else 'DEVICE_ABORTED',recheck,
                       lambda cfg:rc.neutral(cfg,lambda _:seq.pop(0),lambda _:None))
    assert anchor.load()[0]
    assert conn.execute('select status from operational_events').fetchone()==('open',)

def test_inherited_identity(tmp_path):
    cfg = dict(DEVICE_ID='TEST',MQTT_BROKER='localhost',MQTT_PORT=1883)
    path=tmp_path/'config.json'
    path.write_text(json.dumps(cfg))
    value=rc.digest(json.dumps(('TEST',('localhost','1883'))).encode())
    rc.CommandContinuityAnchor(tmp_path/rc.LOCK).record_open(value)
    assert up.anchor(tmp_path)==value
    for field in cfg:
        path.write_text(json.dumps(dict(cfg,**{field:'OTHER'})))
        with pytest.raises(ValueError):
            up.anchor(tmp_path)


def test_absent_and_false_limits():
    for key in ('zendure_command_input_limit_w','zendure_command_output_limit_w','zendure_system_signed_power'):
        args=payload()
        del args[2][key]
        with pytest.raises(ValueError):
            up.protected(*args)
        args[2][key]=False
        with pytest.raises(ValueError):
            up.protected(*args)
