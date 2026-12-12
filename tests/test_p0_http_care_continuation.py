# SPDX-License-Identifier: AGPL-3.0-or-later
"""D04/D09: retain current Care intention; never retry from pre-write evidence."""
from dataclasses import replace
from types import SimpleNamespace
import pytest
from tests.test_p0_http_unissued_startup_neutral import startup, observe, cycle, calls
from tests.test_p0_issued_http_observation import matching, report_at
from tests.test_p0_neutral_observation_span import clock
from tests.test_v18_3_wp2_integrated_command_transport import send, forbid_real_http


def first_care(soc=11):
    c,s,cfg,b,r=startup()
    r['properties']['electricLevel']=soc
    observe(c,s,cfg,r,102,3); observe(c,s,cfg,r,109,4)
    cycle(c,s,cfg,110)
    if soc==25:
        observe(c,s,cfg,r,114,5); cycle(c,s,cfg,115)
    assert calls(b)==[('input_limit','250')]
    assert s.command_last_accepted_dispatch.active_limit_accepted
    assert not s.zendure_mqtt_live_confirmed
    return c,s,cfg,b,r


@pytest.mark.parametrize('soc,stage,base,seq',[(11,'EMERGENCY_REQUESTED',110,4),(25,'GRID_REQUESTED',115,5)])
def test_actual_auto_care_continues_and_recovers(soc,stage,base,seq):
    c,s,cfg,b,r=first_care(soc)
    original=s.command_last_accepted_dispatch
    b.last_published_values.clear()  # a local cache is not the safety gate
    cycle(c,s,cfg,base+1)
    assert c._care_grid_shadow_decision.stage.value==stage
    assert not s.command_effect_confirmed and s.command_uncertain_mqtt_active
    assert calls(b)==[('input_limit','250')]
    assert s.command_last_accepted_dispatch is original
    assert s.command_resync_count==0
    for elapsed in (4,9,14,19):
        seq+=1
        observe(c,s,cfg,r,base+elapsed,seq)
        if elapsed==14:
            assert s.command_not_effective_active and c._queued_active_resync is None
        if elapsed==19:
            assert c._queued_active_resync[1]=='RESYNC_AFTER_HTTP_ZERO_READBACK'
        cycle(c,s,cfg,base+elapsed+1)
        assert c._care_grid_shadow_decision.stage.value==stage
        assert not s.command_neutralization_active and not s.has_unresolved_write
        assert len(calls(b))==(2 if elapsed==19 else 1)
    assert s.command_resync_count==1
    assert s.command_last_accepted_dispatch.publish_kind=='resync'
    assert not s.command_effect_confirmed
    matching(r,250,250);report_at(c,cfg,r,base+22,seq+1,started=base+21)
    cycle(c,s,cfg,base+23)
    assert s.command_effect_confirmed and not s.command_uncertain_mqtt_active
    assert not s.command_not_effective_active and not s.zendure_mqtt_live_confirmed
    cycle(c,s,cfg,base+24)
    assert calls(b)==[('input_limit','250'),('input_limit','250')]
    assert s.command_effect_confirmed and c._care_grid_shadow_decision.stage.value==stage


def test_pre_dispatch_report_is_no_write_wait_not_effect_or_retry():
    c,s,cfg,b,r=first_care();before=s.command_last_accepted_dispatch
    observe(c,s,cfg,r,112,5,started=109.5)
    cycle(c,s,cfg,113)
    assert s.command_last_accepted_dispatch is before and c._queued_active_resync is None
    assert not s.command_effect_confirmed and len(calls(b))==1
    cycle(c,s,cfg,130)
    assert not c._care_grid_http_continuation
    assert not any(int(v)>0 for k,v in calls(b)[1:] if k in ('input_limit','output_limit'))


def test_matching_register_without_power_never_proves_effect_or_forces_retry():
    c,s,cfg,b,r=first_care()
    for t,seq in [(114,5),(119,6),(124,7),(129,8)]:
        matching(r,250,0);report_at(c,cfg,r,t,seq,started=t-.5)
        cycle(c,s,cfg,t+1)
        assert not s.command_effect_confirmed and c._queued_active_resync is None
        assert c._care_grid_shadow_decision.stage.value=='EMERGENCY_REQUESTED'
    assert calls(b)==[('input_limit','250')]


@pytest.mark.parametrize('kind',['missing','foreign','conflict','wrong_mode','smart_off','opposite','different_limit','excess_power','config','disconnected','foreign_pending','persistence'])
def test_missing_or_changed_safety_evidence_never_retains_or_resends(kind,monkeypatch):
    c,s,cfg,b,r=first_care();matching(r,0,0)
    if kind=='missing':r['properties'].pop('outputHomePower')
    if kind=='foreign':r['sn']='OTHER'
    if kind=='conflict':
        with clock(113):send(b,'output_limit_state',400)
    if kind=='wrong_mode':r['properties']['acMode']='Output mode'
    if kind=='smart_off':r['properties']['smartMode']=0
    if kind=='opposite':matching(r,0,-300);r['properties']['acMode']='Input mode'
    if kind=='different_limit':r['properties']['inputLimit']=350
    if kind=='excess_power':matching(r,250,550)
    if kind=='config':cfg['MIN_COMMAND_CHANGE_W']+=1
    if kind=='disconnected':
        with clock(113): b.on_disconnect(b.client,None,None,0)
        cfg['MQTT_DISCONNECTED_SAFE_STATE']=True
    if kind=='foreign_pending':
        rec=s.command_last_accepted_dispatch
        # Equal direction is insufficient: this is not the actual issued receipt.
        other=replace(rec.receipts[0],value=350)
        monkeypatch.setattr(b,'pending_command_observation',lambda: ((other,),None))
    if kind=='persistence':s.command_continuity_arm_failed=True
    report_at(c,cfg,r,114,5,started=113.5)
    cycle(c,s,cfg,115)
    assert not c._care_grid_http_continuation
    assert not any(int(v)>0 for k,v in calls(b)[1:] if k in ('input_limit','output_limit'))


def qualified_retry():
    c,s,cfg,b,r=first_care()
    for t,seq in [(114,5),(119,6),(124,7),(129,8)]:
        observe(c,s,cfg,r,t,seq)
        if t!=129: cycle(c,s,cfg,t+1)
    assert c._queued_active_resync is not None
    return c,s,cfg,b,r


@pytest.mark.parametrize('kind',['stop','reserve','hard_max','new_cap','unknown','recheck_race','new_match'])
def test_queued_retry_revalidates_current_intent_and_bounds(kind,monkeypatch):
    c,s,cfg,b,r=qualified_retry()
    if kind=='stop':cfg['MANUAL_MODE']='STOP_HOLD'
    if kind in {'reserve','hard_max'}:
        r['properties']['electricLevel']=40 if kind=='reserve' else 100
        report_at(c,cfg,r,129.5,9,started=129.1)
    if kind=='new_cap':
        r['properties']['chargeMaxLimit']=100
        report_at(c,cfg,r,129.5,9,started=129.1)
    if kind=='unknown':
        b.client.publish.return_value=SimpleNamespace(rc=None)
        with clock(129.5):c._publish_signed_target(900,reason='TEST')
        assert s.has_unresolved_write
    if kind=='recheck_race':
        original=c._active_resync_eligible; count=0
        def changed(*a,**kw):
            nonlocal count
            count+=1
            return original(*a,**kw) if count==1 else False
        monkeypatch.setattr(c,'_active_resync_eligible',changed)
        b.last_published_values.clear()
    if kind=='new_match':
        matching(r,250,250);report_at(c,cfg,r,129.5,9,started=129.1)
    before=len(calls(b))
    cycle(c,s,cfg,130)
    assert s.command_resync_count==0
    assert not any(int(v)>0 for k,v in calls(b)[before:] if k in ('input_limit','output_limit'))
    assert c._active_resync_in_cycle is None
    if kind=='hard_max':assert not c._care_grid_live_active
