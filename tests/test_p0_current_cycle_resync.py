# SPDX-License-Identifier: AGPL-3.0-or-later
"""D09: monitor requests, current controller cycle owns an active retry."""
import pytest
from tests.test_p0_staged_preparation_dispatch import live, command, calls
from tests.test_p0_neutral_observation_span import clock
from tests.test_p0_issued_http_observation import matching, report_at


def manual(sign=1, power=800):
    c,s,cfg,b,r=live(sign*500,sign*500)
    mode='FIXED_CHARGE' if sign>0 else 'FIXED_DISCHARGE'
    cfg.update(MANUAL_MODE=mode, MANUAL_FIXED_CHARGE_POWER_W=power,
               MANUAL_FIXED_DISCHARGE_POWER_W=power, MANUAL_FIXED_CHARGE_TARGET_SOC=95,
               MANUAL_FIXED_DISCHARGE_TARGET_SOC=20, NIGHT_DISCHARGE_ENABLED=False,
               BATTERY_CARE_ENABLED=False)
    command(c,sign*650,101)
    c._store_signed_target(sign*650,'TEST','TEST','TEST')
    return c,s,cfg,b,r


@pytest.mark.parametrize('sign',[1,-1])
def test_active_retry_recomputed_by_next_manual_cycle(sign):
    c,s,cfg,b,r=manual(sign)
    before=calls(b)
    with clock(102): assert c._force_resend_signed_target(sign*650,'TEST_RETRY') is False
    assert calls(b)==before and s.command_resync_count==0
    assert c._queued_active_resync is not None
    matching(r,sign*650,sign*650);report_at(c,cfg,r,104,2,started=103)
    with clock(105): c.run_once(cfg)
    assert calls(b)[-1]==('input_limit' if sign>0 else 'output_limit','800')
    assert len(calls(b))==len(before)+1
    assert s.command_last_dispatch_record.desired.signed_target_w==sign*800
    assert s.command_last_dispatch_record.publish_kind=='resync'
    assert s.command_resync_count==1 and s.command_resync_reason=='TEST_RETRY'
    assert c._queued_active_resync is None and c._active_resync_in_cycle is None


@pytest.mark.parametrize('change',['STOP','SOC_LIMIT','CONFIG','DISCONNECT'])
def test_retry_cannot_override_new_stop_protection_or_context(change):
    c,s,cfg,b,r=manual(1,650)
    with clock(102): c._force_resend_signed_target(650,'OLD')
    assert c._queued_active_resync is not None
    if change=='STOP': cfg['MANUAL_MODE']='STOP_HOLD'
    elif change=='SOC_LIMIT': r['properties']['electricLevel']=100
    elif change=='CONFIG': cfg['MIN_COMMAND_CHANGE_W']+=1
    elif change=='DISCONNECT':
        with clock(103): b.on_disconnect(b.client,None,None,0)
        cfg['MQTT_DISCONNECTED_SAFE_STATE']=True
    matching(r,650,650);report_at(c,cfg,r,104,2,started=103.5)
    before=len(calls(b))
    with clock(105): c.run_once(cfg)
    assert s.command_resync_count==0
    assert c._queued_active_resync is None and c._active_resync_in_cycle is None
    assert all(k not in {'input_limit','output_limit'} or int(v)==0 for k,v in calls(b)[before:])


def test_retry_discarded_when_next_cycle_fails_before_current_decision(monkeypatch):
    c,s,cfg,b,r=manual(1,650)
    with clock(102): c._force_resend_signed_target(650,'OLD')
    original=c._run_once_impl
    def fail(_): raise RuntimeError('synthetic early error')
    monkeypatch.setattr(c,'_run_once_impl',fail)
    with clock(103), pytest.raises(RuntimeError): c.run_once(cfg)
    assert c._queued_active_resync is None and c._active_resync_in_cycle is None
    monkeypatch.setattr(c,'_run_once_impl',original)
    matching(r,650,650);report_at(c,cfg,r,104,2,started=103.5)
    before=calls(b)
    with clock(105): c.run_once(cfg)
    assert s.command_resync_count==0 and calls(b)==before


def test_hold_retry_rechecks_current_soc_and_uses_same_owner():
    c,s,cfg,b,r=live(500,500)
    cfg.update(MANUAL_MODE='AUTO',BATTERY_CARE_ENABLED=False,NIGHT_DISCHARGE_ENABLED=False)
    command(c,650,101);c._store_signed_target(650,'TEST','TEST','TEST')
    before=calls(b)
    with clock(102): c._force_resend_signed_target(650,'HOLD_RETRY')
    matching(r,650,650);report_at(c,cfg,r,104,2,started=103)
    with clock(105): c.run_once(cfg)
    assert s.current_mode=='HOLD'
    assert calls(b)==before+[('input_limit','650')]
    assert s.command_resync_count==1


def test_neutralization_invalidates_pending_request_before_next_cycle():
    c,s,cfg,b,r=manual(1,650)
    with clock(102): c._force_resend_signed_target(650,'OLD')
    assert c._queued_active_resync is not None
    with clock(103): c._publish_neutralization('NEW_SAFETY_INTENT',force=True)
    assert c._queued_active_resync is None
    assert s.command_resync_count==0
    assert calls(b)[-2:]==[('input_limit','0'),('output_limit','0')]


@pytest.mark.parametrize('sign,level',[(1,100),(-1,5)])
def test_hold_retry_at_soc_boundary_neutralizes(sign,level):
    c,s,cfg,b,r=live(sign*500,sign*500)
    cfg.update(MANUAL_MODE='AUTO',BATTERY_CARE_ENABLED=False,NIGHT_DISCHARGE_ENABLED=False)
    command(c,sign*650,101);c._store_signed_target(sign*650,'TEST','TEST','TEST')
    with clock(102): c._force_resend_signed_target(sign*650,'OLD')
    matching(r,sign*650,sign*650);r['properties']['electricLevel']=level
    report_at(c,cfg,r,104,2,started=103)
    before=len(calls(b))
    with clock(105): c.run_once(cfg)
    assert s.command_resync_count==0
    assert s.command_desired_intent=='NEUTRALIZE'
    assert all(int(v)==0 for k,v in calls(b)[before:] if k in {'input_limit','output_limit'})
    assert c._active_resync_in_cycle is None
