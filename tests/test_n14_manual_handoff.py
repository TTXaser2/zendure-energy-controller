# SPDX-License-Identifier: AGPL-3.0-or-later
"""N14-07/08: complete manual intent lifecycle through actual controller/bridge.

External transport and independent register/AC observations are synthetic.
Local publish acceptance is not a device acknowledgement or field effect.
"""
import json
import pytest
from tests.test_p0_staged_preparation_dispatch import live, calls, zero_report
from tests.test_p0_command_integrity_regression import configure, cycle
from tests.test_p0_issued_http_observation import matching, report_at
from tests.test_v18_3_wp2_integrated_command_transport import forbid_real_http


def start(sign):
    c,s,cfg,b,r=live(sign*500,sign*500)
    b.config_getter=c.config_manager.get
    configure(cfg,sign,2000)
    cfg.update(MANUAL_FIXED_CHARGE_TARGET_SOC=20,
        MANUAL_FIXED_DISCHARGE_TARGET_SOC=20,
        MANUAL_CHARGE_AFTER_TARGET='AUTO', MANUAL_DISCHARGE_AFTER_TARGET='AUTO',
        COMMAND_EFFECT_TIMEOUT_SECONDS=10, COMMAND_EFFECT_FORCE_RESEND_SECONDS=15,
        COMMAND_RESYNC_COOLDOWN_SECONDS=15)
    r['properties']['electricLevel']=17 if sign>0 else 40
    report_at(c,cfg,r,100.8,2,started=100.5)
    active='input_limit' if sign>0 else 'output_limit'
    row=cycle(c,s,cfg,101)
    assert calls(b)==[(active,'2000')]
    assert row['command_sent_w']==sign*2000 and row['command_effective_w']==''
    first=s.command_last_accepted_dispatch
    for t,seq in [(104,3),(109,4),(114,5),(119,6)]:
        zero_report(c,cfg,r,t,seq,'Input mode' if sign>0 else 'Output mode')
        cycle(c,s,cfg,t+.1)
        assert calls(b)==[(active,'2000')]
        assert not s.command_effect_confirmed and s.command_resync_count==0
        assert bool(c._queued_active_resync)==(t==119)
    assert c._queued_active_resync[1]=='RESYNC_AFTER_HTTP_ZERO_READBACK'
    return c,s,cfg,b,r,active,first


def accept_retry(c,s,cfg,b,r,sign,active,first):
    row=cycle(c,s,cfg,120)
    assert calls(b)==[(active,'2000'),(active,'2000')]
    retry=s.command_last_accepted_dispatch
    assert retry.event_id!=first.event_id and retry.publish_kind=='resync'
    assert s.command_resync_count==1 and not s.command_effect_confirmed
    assert row['command_sent_w']==sign*2000 and row['command_effective_w']==''
    # Model independent report after the observed local payload, not the
    # controller's desired target or its effectiveness state.
    delivered=sign*int(calls(b)[-1][1])
    matching(r,delivered,delivered)
    report_at(c,cfg,r,122,7,started=121)
    row=cycle(c,s,cfg,122.1)
    assert s.command_effect_confirmed
    obs=s.command_issued_http_observation
    assert obs['event_id']==retry.event_id and obs['device_ack'] is False
    assert obs['readback']==obs['physical_tracking']=='OBSERVED_MATCH'
    assert obs['issued_target_w']==obs['observed_signed_w']==sign*2000
    assert json.loads(row['command_issued_observations_json'])['records'][-1]==obs
    return retry


@pytest.mark.parametrize('sign',[1,-1])
@pytest.mark.parametrize('end',['target','changed_target','stop'])
def test_n14_07_08_resync_then_target_or_stop(sign,end):
    c,s,cfg,b,r,active,first=start(sign)
    retry=accept_retry(c,s,cfg,b,r,sign,active,first)
    if end=='target':
        r['properties']['electricLevel']=20
    elif end=='changed_target':
        cfg['MANUAL_FIXED_CHARGE_TARGET_SOC' if sign>0 else 'MANUAL_FIXED_DISCHARGE_TARGET_SOC']=17 if sign>0 else 40
    else:
        cfg['MANUAL_MODE']='STOP_HOLD'
    c.shelly.value=0
    report_at(c,cfg,r,125,8,started=124)
    row=cycle(c,s,cfg,125.1)
    cfg=c.config_manager.get()
    expected=[(active,'2000'),(active,'2000'),('input_limit','0'),('output_limit','0')]
    assert calls(b)==expected
    assert cfg['MANUAL_MODE']==('STOP_HOLD' if end=='stop' else 'AUTO')
    assert s.current_mode=='STOP_HOLD' and c._queued_active_resync is None
    assert row['command_sent_w']==0 and row['command_effective_w']==''
    neutral=s.command_last_accepted_dispatch
    assert neutral.event_id not in (first.event_id,retry.event_id)
    assert not s.command_effect_confirmed
    # Both registers have reached zero, but simulated AC has not. This must
    # not be reported as effective neutralization or as a device ACK.
    matching(r,0,sign*300)
    r['properties']['acMode']='Input mode' if sign>0 else 'Output mode'
    report_at(c,cfg,r,128,9,started=127)
    row=cycle(c,s,cfg,128.1)
    obs=json.loads(row['command_issued_observations_json'])['records'][-1]
    assert obs['event_id']==neutral.event_id and obs['readback']=='OBSERVED_MATCH'
    assert obs['physical_tracking']=='OBSERVED_DIFFERENT'
    assert obs['observed_signed_w']==sign*300 and obs['device_ack'] is False
    assert not s.command_effect_confirmed and calls(b)==expected
    zero_report(c,cfg,r,131,10,'Input mode' if sign>0 else 'Output mode',started=130)
    row=cycle(c,s,cfg,131.1)
    obs=json.loads(row['command_issued_observations_json'])['records'][-1]
    assert obs['event_id']==neutral.event_id and obs['readback']==obs['physical_tracking']=='OBSERVED_MATCH'
    assert obs['observed_signed_w']==0 and obs['device_ack'] is False
    assert s.command_effect_confirmed and calls(b)==expected


@pytest.mark.parametrize('sign',[1,-1])
@pytest.mark.parametrize('when',['queued','effective'])
def test_n14_07_auto_handoff_does_not_replay_manual_resync(sign,when):
    c,s,cfg,b,r,active,first=start(sign)
    if when=='effective':
        accept_retry(c,s,cfg,b,r,sign,active,first)
    before=calls(b)
    cfg['MANUAL_MODE']='AUTO'
    c.shelly.value=0
    t=120 if when=='queued' else 125.1
    cycle(c,s,cfg,t)
    # Zero-grid AUTO is HOLD by existing policy; it is not an implicit STOP.
    # Handoff must neither replay a stale retry nor claim an effective zero.
    assert s.current_mode=='HOLD' and calls(b)==before
    assert c._queued_active_resync is None and c._active_resync_in_cycle is None
    assert s.command_resync_count==(0 if when=='queued' else 1)
    assert not s.command_effect_confirmed
