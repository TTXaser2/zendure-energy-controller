# SPDX-License-Identifier: AGPL-3.0-or-later
"""D04/D09: bounded same-direction recovery from complete neutral HTTP readback.

Actual controller and MqttBridge, synthetic transports. No hardware effect claim.
"""
from types import SimpleNamespace
import pytest
from tests.test_p0_staged_preparation_dispatch import live, command, calls, zero_report
from tests.test_p0_neutral_observation_span import clock
from tests.test_p0_issued_http_observation import matching, report_at
from tests.test_v18_3_wp2_integrated_command_transport import send, forbid_real_http


def start(sign=1, **changes):
    c,s,cfg,b,r=live(sign*500,sign*500)
    cfg.update(MANUAL_MODE='FIXED_CHARGE' if sign>0 else 'FIXED_DISCHARGE',
               MANUAL_FIXED_CHARGE_POWER_W=650, MANUAL_FIXED_DISCHARGE_POWER_W=650,
               MANUAL_FIXED_CHARGE_TARGET_SOC=95, MANUAL_FIXED_DISCHARGE_TARGET_SOC=20,
               NIGHT_DISCHARGE_ENABLED=False, BATTERY_CARE_ENABLED=False,
               COMMAND_EFFECT_TIMEOUT_SECONDS=10, COMMAND_EFFECT_FORCE_RESEND_SECONDS=15,
               COMMAND_RESYNC_COOLDOWN_SECONDS=15, MIN_COMMAND_CHANGE_W=100)
    cfg.update(changes)
    command(c,sign*650,101)
    c._store_signed_target(sign*650,'TEST','TEST','TEST')
    assert s.command_last_accepted_dispatch.active_limit_accepted
    return c,s,cfg,b,r


def monitor(c,s,cfg,t,wall=None):
    with clock(t,wall):
        s.update_zendure_mqtt_status(cfg)
        c.update_command_effect_monitor(cfg)


def sample(c,s,cfg,r,t,seq,sign=1,*,started=None):
    zero_report(c,cfg,r,t,seq,'Input mode' if sign>0 else 'Output mode',started=started)
    monitor(c,s,cfg,t)


def qualify(c,s,cfg,r,sign=1):
    for t,seq in [(104,2),(109,3),(114,4),(119,5)]:
        sample(c,s,cfg,r,t,seq,sign)


@pytest.mark.parametrize('sign',[1,-1])
def test_exact_qualified_zero_readback_recovers_current_fixed_mode(sign):
    c,s,cfg,b,r=start(sign);before=calls(b)
    sample(c,s,cfg,r,104,2,sign)
    sample(c,s,cfg,r,109,3,sign)
    assert s.command_effect_category=='COMMAND_PENDING'
    assert c._queued_active_resync is None
    sample(c,s,cfg,r,114,4,sign)
    assert s.command_not_effective_active and not s.command_effect_confirmed
    assert c._queued_active_resync is None
    sample(c,s,cfg,r,119,5,sign)
    assert c._queued_active_resync[1]=='RESYNC_AFTER_HTTP_ZERO_READBACK'
    assert calls(b)==before and not s.zendure_mqtt_live_confirmed
    with clock(120): c.run_once(cfg)
    assert calls(b)==before+[('input_limit' if sign>0 else 'output_limit','650')]
    assert s.command_last_accepted_dispatch.publish_kind=='resync'
    assert s.command_resync_count==1 and not s.command_effect_confirmed
    assert not s.has_unresolved_write
    matching(r,sign*650,sign*650);report_at(c,cfg,r,122,6,started=121)
    monitor(c,s,cfg,122)
    assert s.command_effect_confirmed and not s.command_not_effective_active
    assert not s.zendure_mqtt_live_confirmed


def test_no_wall_clock_or_cached_report_extends_window():
    c,s,cfg,b,r=start();sample(c,s,cfg,r,104,2)
    monitor(c,s,cfg,118,wall=900000)
    assert c._queued_active_resync is None
    assert not s.command_not_effective_active
    assert c._http_zero_mismatch_window[1:3]==(104.,104.)
    # Gap beyond admitted AC freshness starts a new window.
    sample(c,s,cfg,r,120,3)
    assert c._http_zero_mismatch_window[1:3]==(120.,120.)


@pytest.mark.parametrize('kind',['missing','conflict','prewrite','foreign','nonzero_register','wrong_mode','smart_off','power_nonzero'])
def test_unqualified_evidence_cannot_extend_window(kind):
    c,s,cfg,b,r=start();sample(c,s,cfg,r,104,2)
    matching(r,0,0)
    if kind=='missing': r['properties'].pop('outputHomePower')
    if kind=='conflict':
        with clock(108):send(b,'output_limit_state',400)
    if kind=='foreign':r['sn']='OTHER'
    if kind=='nonzero_register':r['properties']['inputLimit']=650
    if kind=='wrong_mode':r['properties']['acMode']='Output mode'
    if kind=='smart_off':r['properties']['smartMode']=0
    if kind=='power_nonzero':r['properties']['gridInputPower']=300
    report_at(c,cfg,r,109,3,started=100 if kind=='prewrite' else 108.5)
    monitor(c,s,cfg,109)
    assert c._http_zero_mismatch_window is None
    assert c._queued_active_resync is None
    assert not s.command_effect_confirmed
    assert len(calls(b))==1


@pytest.mark.parametrize('kind',['matched','expired','stop','soc_limit','config','disconnect','unknown'])
def test_request_revalidated_before_current_decision(kind):
    c,s,cfg,b,r=start();qualify(c,s,cfg,r)
    assert c._queued_active_resync is not None
    if kind=='matched':
        matching(r,650,650);report_at(c,cfg,r,120,6,started=119.5)
    elif kind=='stop': cfg['MANUAL_MODE']='STOP_HOLD'
    elif kind=='soc_limit':
        r['properties']['electricLevel']=100
        report_at(c,cfg,r,120,6,started=119.5)
    elif kind=='config': cfg['MIN_COMMAND_CHANGE_W']=101
    elif kind=='disconnect':
        with clock(120):b.on_disconnect(b.client,None,None,0)
        cfg['MQTT_DISCONNECTED_SAFE_STATE']=True
    elif kind=='unknown':
        b.client.publish.return_value=SimpleNamespace(rc=None)
        command(c,900,120)
        assert s.has_unresolved_write
    before=len(calls(b))
    with clock(140 if kind=='expired' else 121): c.run_once(cfg)
    assert s.command_resync_count==0
    assert c._queued_active_resync is None and c._active_resync_in_cycle is None
    if kind!='config':
        assert all(k not in {'input_limit','output_limit'} or int(v)==0 for k,v in calls(b)[before:])


def test_confirmed_http_mismatch_keeps_existing_unresolved_fence_on_stop():
    c,s,cfg,b,r=start();qualify(c,s,cfg,r)
    rec=s.command_last_accepted_dispatch
    with clock(120): c._publish_neutralization('STOP',force=True)
    assert s.has_unresolved_write and c._late_effect_guard_active
    assert s.command_unresolved_write.mismatch_event_id==rec.event_id
    assert c._queued_active_resync is None or c._active_resync_in_cycle is None
