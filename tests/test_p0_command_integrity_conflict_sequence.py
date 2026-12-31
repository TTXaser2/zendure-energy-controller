# SPDX-License-Identifier: AGPL-3.0-or-later
"""Independent external plant/transport oracle for repeated same-direction conflict.

The plant follows only actual accepted property writes, never desired targets.
Synthetic reports and time; not physical field evidence.
"""
from types import SimpleNamespace
import pytest
from tests.test_p0_command_integrity_regression import configure, cycle
from tests.test_p0_staged_preparation_dispatch import live, calls, command
from tests.test_p0_issued_http_observation import matching, report_at
from tests.test_p0_neutral_observation_span import clock
from tests.test_v18_3_wp2_integrated_command_transport import send, forbid_real_http


@pytest.mark.parametrize('sign', [1, -1])
def test_current_cycle_resync_during_isolated_conflict_never_invents_preparation(sign):
    c,s,cfg,b,r=live(sign*1200,sign*1187)
    configure(cfg,sign,1300)
    cycle(c,s,cfg,101)
    assert calls(b)==[('input_limit' if sign>0 else 'output_limit','1300')]
    matching(r,sign*1300,sign*1287)
    report_at(c,cfg,r,103,2,started=102)
    with clock(104):
        c._force_resend_signed_target(sign*1300,'RESYNC_AFTER_LONG_STALE')
        assert c._queued_active_resync is not None
        send(b,'input_limit_state' if sign>0 else 'output_limit_state',100)
        assert not c._command_state_snapshot(cfg)['complete']
    before=list(calls(b))
    row=cycle(c,s,cfg,105)
    assert calls(b)==before, calls(b)
    assert not c._preparation_pending
    assert s.command_resync_count==0
    assert c._queued_active_resync is None and c._active_resync_in_cycle is None
    assert row['command_sent_w']==''
    report_at(c,cfg,r,140,3,started=139)
    cfg['MANUAL_FIXED_CHARGE_POWER_W' if sign>0 else 'MANUAL_FIXED_DISCHARGE_POWER_W']=1350
    cycle(c,s,cfg,141)
    assert calls(b)==before+[('input_limit' if sign>0 else 'output_limit','1350')]


@pytest.mark.parametrize('sign', [1,-1])
def test_17_conflicts_with_closed_loop_plant_and_fresh_recovery(sign):
    # The fixture exposes 2400 W charge and 2000 W discharge caps.
    initial=2400 if sign>0 else 2000
    goal=initial-6
    c,s,cfg,b,r=live(sign*initial,sign*(initial-13))
    configure(cfg,sign,goal)
    plant={'input_limit':initial if sign>0 else 0,
           'output_limit':initial if sign<0 else 0,
           'ac_mode':'Input mode' if sign>0 else 'Output mode'}
    active='input_limit' if sign>0 else 'output_limit'
    topics={b.topics()[key]:key for key in plant}
    def apply(topic,payload,**kwargs):
        # External plant changes only on actual writes. No idealized target feedback.
        if topic in topics:
            key=topics[topic]
            plant[key]=str(payload) if key=='ac_mode' else int(payload)
        return SimpleNamespace(rc=0)
    b.client.publish.side_effect=apply
    def plant_report(t,seq):
        magnitude=plant[active]
        actual=sign*max(0,magnitude-13)
        matching(r,sign*magnitude,actual)
        r['properties']['acMode']=plant['ac_mode']
        r['properties']['inputLimit']=plant['input_limit']
        r['properties']['outputLimit']=plant['output_limit']
        report_at(c,cfg,r,t,seq,started=t-0.5)
        return actual
    for n in range(17):
        t=102+n*40
        plant_report(t,2*n+2)
        with clock(t+1):
            send(b,active+'_state',100)
            assert not c._command_state_snapshot(cfg)['complete']
        row=cycle(c,s,cfg,t+1)
        assert row['command_sent_w']==''
        assert not c._preparation_pending
        assert plant[active]>0
        assert plant_report(t+34,2*n+3)*sign>0
        row=cycle(c,s,cfg,t+35)
        assert plant[active]==goal
        assert all(k==active and int(v)>0 for k,v in calls(b)), calls(b)
    # Genuine STOP still physically reduces both properties; not a blind
    # assertion of effect before the external plant reports it.
    cfg['MANUAL_MODE']='STOP_HOLD'
    t=102+17*40
    plant_report(t,36)
    cycle(c,s,cfg,t+1)
    assert plant['input_limit']==plant['output_limit']==0
    assert calls(b)[-2:]==[('input_limit','0'),('output_limit','0')]
