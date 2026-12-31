# SPDX-License-Identifier: AGPL-3.0-or-later
"""D05 integration: actual controller + bridge, synthetic MQTT/HTTP only."""
from types import SimpleNamespace
import pytest
from tests.test_v18_3_wp2_integrated_command_transport import setup, accepted_calls, forbid_real_http
from tests.test_p0_issued_http_observation import matching, report_at
from tests.test_p0_neutral_observation_span import clock


def live(target=500, actual=500):
    with clock(100):
        c,s,cfg,_,b,r=setup(preferred_http=True,grid=0)
        cfg=c.config_manager.get();b.config_getter=lambda:cfg
        matching(r,target,actual)
        report_at(c,cfg,r,100,1,started=99)
        s.set_mode('HOLD')
    return c,s,cfg,b,r


def command(c, target, t, **kw):
    with clock(t):
        return c._publish_signed_target(target,reason='TEST',**kw)


def calls(b):
    topics=b.topics()
    return [(next(k for k in ('ac_mode','input_limit','output_limit','smart_mode') if topics[k]==topic),v)
            for topic,v,retain in accepted_calls(b) if not retain]


def zero_report(c,cfg,r,t,seq,mode='Input mode',started=None):
    matching(r,0,0);r['properties']['acMode']=mode
    report_at(c,cfg,r,t,seq,started=t-0.1 if started is None else started)


@pytest.mark.parametrize('target,actual', [(500,500),(-500,-500)])
def test_healthy_direction_updates_only_volatile_active_limit(target,actual):
    c,s,cfg,b,r=live(target,actual)
    goal=650 if target>0 else -650
    command(c,goal,101)
    assert calls(b)==[('input_limit' if goal>0 else 'output_limit','650')]
    assert s.command_last_dispatch_record.active_limit_accepted
    command(c,goal+100*(1 if goal>0 else -1),102)
    assert len(calls(b))==2
    assert all(int(v)>0 for _,v in calls(b))


@pytest.mark.parametrize('first,new,prior,desired',[(500,-650,'Input mode','Output mode'),(-500,650,'Output mode','Input mode')])
def test_reversal_zero_stable_mode_then_new_readback_and_latest_target(first,new,prior,desired):
    c,s,cfg,b,r=live(first,first)
    command(c,new,101)
    assert calls(b)==[('input_limit','0'),('output_limit','0')]
    assert not s.command_last_dispatch_record.active_limit_accepted
    assert s.command_issued_http_observation['issued_target_w'] == 0
    assert s.command_issued_http_observation['attempted_target_w'] == new
    assert s.command_issued_http_observation['readback_scope'] == 'NEUTRALIZATION_LIMITS_ONLY'
    zero_report(c,cfg,r,103,2,prior)
    command(c,new,103.1)
    command(c,new,110)  # cache age alone cannot complete stability
    assert len(calls(b))==2
    zero_report(c,cfg,r,110.5,3,prior)
    command(c,new,111)
    assert calls(b)[-1]==('ac_mode',desired) and len(calls(b))==3
    assert not s.command_last_dispatch_record.active_limit_accepted
    zero_report(c,cfg,r,112,4,desired,started=110.9)
    command(c,new,112.1)
    assert len(calls(b))==3  # pre-operation GET cannot authorize active
    zero_report(c,cfg,r,114,5,desired,started=113)
    updated=new+100*(1 if new>0 else -1)
    command(c,updated,114.1)
    assert calls(b)[-1]==('input_limit' if new>0 else 'output_limit','750')
    assert len(calls(b))==4
    assert s.command_last_dispatch_record.active_limit_accepted
    assert s.command_last_dispatch_record.desired.signed_target_w==updated


def test_zero_failure_does_not_send_mode_or_active_and_is_rate_limited():
    c,s,cfg,b,r=live()
    b.client.publish.side_effect=[SimpleNamespace(rc=4),SimpleNamespace(rc=0)]
    command(c,-650,101)
    assert calls(b)==[('input_limit','0'),('output_limit','0')]
    assert s.command_last_dispatch_record.status=='PARTIAL_UNKNOWN'
    assert not s.command_last_dispatch_record.active_limit_accepted
    command(c,-700,102)
    assert len(calls(b))==2


def test_ambiguous_mode_failure_cannot_resume_from_neutral_observation():
    c,s,cfg,b,r=live()
    command(c,-650,101)
    zero_report(c,cfg,r,103,2);command(c,-650,103.1)
    zero_report(c,cfg,r,110,3);b.client.publish.return_value=SimpleNamespace(rc=4)
    command(c,-650,111)
    assert calls(b)[-1]==('ac_mode','Output mode')
    assert s.command_last_dispatch_record.status=='OUTCOME_UNKNOWN'
    assert s.has_unresolved_write
    zero_report(c,cfg,r,113,4);command(c,-650,113.1)
    zero_report(c,cfg,r,120,5);command(c,-650,120.1)
    assert len(calls(b))==3


def test_stop_during_preparation_does_not_change_mode_or_replay():
    c,s,cfg,b,r=live();command(c,-650,101)
    cfg['MANUAL_MODE']='STOP_HOLD'
    zero_report(c,cfg,r,103,2);command(c,-650,104)
    assert len(calls(b))==2
    with clock(105): c._publish_neutralization('STOP',force=True)
    assert all(k!='ac_mode' and (k=='smart_mode' or int(v)==0) for k,v in calls(b))


def test_resync_preparation_not_counted_as_active_send():
    c,s,cfg,b,r=live()
    command(c,-650,101)
    with clock(102): assert c._force_resend_signed_target(-650,'TEST') is False
    assert calls(b)==[('input_limit','0'),('output_limit','0')]
    assert s.command_resync_count==0
    assert not s.command_last_dispatch_record.active_limit_accepted


def test_non_neutral_after_mode_breaks_observation_continuity():
    c,s,cfg,b,r=live();command(c,-650,101)
    zero_report(c,cfg,r,103,2);command(c,-650,103.1)
    zero_report(c,cfg,r,110,3);command(c,-650,111)
    assert calls(b)[-1]==('ac_mode','Output mode')
    matching(r,-500,-400);report_at(c,cfg,r,113,4,started=112)
    command(c,-650,113.1)
    assert len(calls(b))==3
    zero_report(c,cfg,r,115,5,'Output mode');command(c,-650,115.1)
    assert len(calls(b))==3
    zero_report(c,cfg,r,122,6,'Output mode');command(c,-650,122.1)
    assert calls(b)[-1]==('output_limit','650')


def test_mode_candidate_rechecked_before_send(monkeypatch):
    c,s,cfg,b,r=live();command(c,-650,101)
    zero_report(c,cfg,r,103,2);command(c,-650,103.1)
    zero_report(c,cfg,r,110,3)
    original=s.qualified_neutral_preparation_evidence
    count=0
    def lose(*args,**kwargs):
        nonlocal count
        count+=1
        return original(*args,**kwargs) if count==1 else None
    monkeypatch.setattr(s,'qualified_neutral_preparation_evidence',lose)
    command(c,-650,111)
    assert calls(b)==[('input_limit','0'),('output_limit','0')]


def test_independent_configuration_mismatch_rejects_all_active_steps():
    c,s,cfg,b,r=live(500,500)
    different=dict(cfg);different['MIN_COMMAND_CHANGE_W']+=1
    b.config_getter=lambda:different
    command(c,650,101)
    assert calls(b)==[]
    assert s.command_last_dispatch_record is None
    assert s.command_effect_confirmed is False
