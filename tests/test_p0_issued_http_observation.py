# SPDX-License-Identifier: AGPL-3.0-or-later
"""D03/D04: observation of a locally issued event, not an ACK or permit."""
from types import SimpleNamespace
import pytest
from tests.test_v18_3_wp2_integrated_command_transport import setup, send, forbid_real_http
from tests.test_p0_neutral_observation_span import clock
from tests import test_v12_11_2_rc18_async_local_api as f
from zendure_local_api import ZendureLocalApiWorker


def report_at(c,cfg,report,mono,sequence,*,started=None):
    with clock(mono):
        worker=c.zendure_api_worker
        data=f.parse_local_api_report(report,worker.current_config())
        worker._publish(config_generation=worker.config_generation,worker_state='IDLE',latest_attempt_ok=True,
            last_attempt_wall_epoch=1000+mono,last_attempt_monotonic=mono,last_success_wall_epoch=1000+mono,
            last_success_monotonic=mono,last_success_request_started_monotonic=started,
            successful_data=data,successful_data_config_generation=worker.config_generation,
            data_success_sequence=sequence,latest_parse_warning_count=len(data.parse_warnings))
        c.update_zendure_telemetry_from_local_api_snapshot(cfg)


def issued(target=650):
    with clock(100):
        c,s,cfg,_,b,r=setup(preferred_http=True,grid=0)
        # Both adapter and controller see the same effective configuration.
        cfg=c.config_manager.get();b.config_getter=lambda:cfg
        cfg['MIN_COMMAND_CHANGE_W']=100
        matching(r, 500 if target>0 else -500, 0)
        report_at(c,cfg,r,100,1,started=99)
        s.set_mode('HOLD')
    with clock(101):
        c._publish_signed_target(target,reason='TEST')
    assert s.command_last_accepted_dispatch.active_limit_accepted
    return c,s,cfg,b,r


def matching(r,target=650,actual=648):
    r['properties'].update(smartMode=1,acMode='Input mode' if target>0 else 'Output mode',
        inputLimit=max(0,target),outputLimit=max(0,-target),gridInputPower=max(0,actual),outputHomePower=max(0,-actual))


@pytest.mark.parametrize('target,actual',[(650,648),(-650,-648)])
def test_issued_observation_independent_of_later_desired(target,actual):
    c,s,cfg,b,r=issued(target)
    with clock(102):
        c._publish_signed_target(target+(50 if target>0 else -50),reason='NEW_DESIRED')
    assert s.command_desired_signed_target_w!=target
    assert s.command_last_accepted_dispatch.desired.signed_target_w==target
    matching(r,target,actual)
    report_at(c,cfg,r,104,2,started=103)
    o=s.snapshot()['command_issued_http_observation']
    assert o['readback']==o['physical_tracking']=='OBSERVED_MATCH'
    assert o['issued_target_w']==target and o['observed_signed_w']==actual
    assert o['device_ack'] is False and o['historical_observation'] is True
    assert not s.command_effect_confirmed and not s.command_readback_matches_desired
    assert not c._late_effect_guard_active


@pytest.mark.parametrize('started',[None,100,101,105,float('nan')])
def test_request_start_after_dispatch_required(started):
    c,s,cfg,b,r=issued();matching(r)
    report_at(c,cfg,r,104,2,started=started)
    assert s.command_issued_http_observation['readback']=='PENDING'
    report_at(c,cfg,r,106,3,started=105)
    assert s.command_issued_http_observation['readback']=='OBSERVED_MATCH'


def test_missing_core_not_qualified():
    c,s,cfg,b,r=issued();matching(r);r['properties'].pop('outputLimit')
    report_at(c,cfg,r,104,2,started=103)
    assert s.command_issued_http_observation['readback']=='PENDING'


def test_missing_power_not_observed_zero():
    c,s,cfg,b,r=issued();matching(r);r['properties'].pop('outputHomePower')
    report_at(c,cfg,r,104,2,started=103)
    o=s.command_issued_http_observation
    assert o['readback']=='OBSERVED_MATCH' and o['physical_tracking']=='NOT_EVALUABLE'
    assert o['observed_signed_w'] is None


def test_fresh_core_conflict_not_qualified():
    c,s,cfg,b,r=issued();matching(r)
    with clock(103):send(b,'input_limit_state',999)
    report_at(c,cfg,r,104,2,started=103.5)
    assert s.command_issued_http_observation['readback']=='PENDING'


def test_fresh_ac_conflict_not_qualified():
    c,s,cfg,b,r=issued();matching(r)
    with clock(103):send(b,'output_home_power',400)
    report_at(c,cfg,r,104,2,started=103.5)
    assert s.command_issued_http_observation['physical_tracking']=='NOT_EVALUABLE'


def test_later_unknown_attempt_censors_earlier_event():
    c,s,cfg,b,r=issued();matching(r)
    with clock(102):
        b.client.publish.return_value=SimpleNamespace(rc=None)
        c._publish_signed_target(900,reason='UNKNOWN_NEXT')
    assert s.command_last_dispatch_record.status=='OUTCOME_UNKNOWN'
    report_at(c,cfg,r,104,2,started=103)
    assert s.command_issued_http_observation['readback']=='NOT_EVALUABLE'
    assert s.command_issued_http_observation['event_id'] is None


def test_connection_generation_change_invalidates_event_window():
    c,s,cfg,b,r=issued();matching(r)
    with clock(102):
        b.on_disconnect(b.client,None,None,0);b.on_connect(b.client,None,None,0)
    report_at(c,cfg,r,104,2,started=103)
    assert s.command_issued_http_observation['readback']=='NOT_EVALUABLE'
    assert s.command_issued_http_observation['reason']=='EVENT_CONTEXT_CHANGED'


def test_new_observation_of_mismatch_is_not_failure_or_guard():
    c,s,cfg,b,r=issued();matching(r,500,0)
    report_at(c,cfg,r,104,2,started=103)
    assert s.command_issued_http_observation['readback']=='OBSERVED_DIFFERENT'
    assert s.command_issued_http_observation['physical_tracking']=='OBSERVED_DIFFERENT'
    assert not c._late_effect_guard_active
    matching(r);report_at(c,cfg,r,106,3,started=105)
    assert s.command_issued_http_observation['readback']=='OBSERVED_MATCH'
    old=s.command_issued_http_observation.copy()
    matching(r,500,0);report_at(c,cfg,r,108,4,started=107)
    assert s.command_issued_http_observation==old


def test_real_worker_retains_success_request_start_across_failure():
    import requests,time
    client=f.ScriptedClient([f.payload(),requests.Timeout('synthetic')])
    worker=ZendureLocalApiWorker(client,f.api_config())
    worker.start()
    try:
        assert f.wait_until(lambda:worker.latest_snapshot().data_success_sequence>=1)
        first=worker.latest_snapshot()
        assert first.last_success_request_started_monotonic is not None
        assert first.last_success_request_started_monotonic<=first.last_success_monotonic
        assert f.wait_until(lambda:worker.latest_snapshot().latest_attempt_ok is False,timeout=3)
        later=worker.latest_snapshot()
        assert later.data_success_sequence==first.data_success_sequence
        assert later.last_success_request_started_monotonic==first.last_success_request_started_monotonic
        assert later.last_attempt_monotonic>later.last_success_monotonic
    finally:
        worker.request_stop();worker.join(2)


def test_smart_mode_only_attempt_not_issued_power():
    with clock(100):
        c,s,cfg,_,b,r=setup(preferred_http=True,grid=0)
        cfg=c.config_manager.get();b.config_getter=lambda:cfg
        r['properties']['smartMode']=0
        report_at(c,cfg,r,100,1,started=99)
    with clock(101):c._publish_signed_target(650,reason='TEST')
    # MQTT does not have a bound final GET. Never send or invent an issuance.
    b.client.publish.assert_not_called()
    assert s.command_issued_http_observation is None
    matching(r);report_at(c,cfg,r,104,2,started=103)
    assert s.command_issued_http_observation is None
    # Exercise the actual isolated HTTP activation and its independent receipt.
    from tests.test_v1848_command_path import CommandPath
    t = CommandPath()
    try:
        t.setUp()
        t.device["smartMode"] = 0
        for now in (112,115,118):
            t.cycle(now)
        assert t.posts == [{"smartMode":1}]
        o=t.s.command_issued_http_observation
        assert o["attempted_target_w"]==-400 and o["issued_target_w"] is None
        assert o["readback"]=="NOT_EVALUABLE" and o["reason"]=="LOCAL_DISPATCH_NOT_COMPLETE"
        t.cycle(121)
        assert t.s.command_issued_http_observation==o and t.posts==[{"smartMode":1}]
    finally:
        t.doCleanups()


def test_qualified_neutral_readback_and_physical_observation_not_guard_release():
    c,s,cfg,b,r=issued()
    with clock(102):c._publish_neutralization('TEST_SAFETY',force=True)
    rec=s.command_last_accepted_dispatch
    assert {'input_limit','output_limit'}.issubset(rec.accepted_fields)
    matching(r,0,0);r['properties']['acMode']=rec.desired.ac_mode
    report_at(c,cfg,r,105,2,started=104)
    assert s.command_issued_http_observation['readback']=='OBSERVED_MATCH'
    assert s.command_issued_http_observation['physical_tracking']=='OBSERVED_MATCH'
    assert not s.command_effect_confirmed


def test_foreign_report_cannot_qualify_event():
    c,s,cfg,b,r=issued();matching(r);r['sn']='OTHER'
    report_at(c,cfg,r,104,2,started=103)
    assert s.command_issued_http_observation['readback']=='PENDING'


def test_config_change_censors_pending_window():
    c,s,cfg,b,r=issued();matching(r)
    cfg['MIN_COMMAND_CHANGE_W']=123
    report_at(c,cfg,r,104,2,started=103)
    assert s.command_issued_http_observation['readback']=='NOT_EVALUABLE'
    cfg['MIN_COMMAND_CHANGE_W']=100
    report_at(c,cfg,r,106,3,started=105)
    assert s.command_issued_http_observation['reason']=='EVENT_CONTEXT_CHANGED'
