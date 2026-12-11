# SPDX-License-Identifier: AGPL-3.0-or-later
"""D04: no-write neutral startup is a current state, not an issued effect."""
import pytest
from tests.test_battery_care_discharge_floor import care_cfg
from tests.test_p0_staged_preparation_dispatch import live, calls, zero_report, command
from tests.test_p0_neutral_observation_span import clock
from tests.test_p0_issued_http_observation import report_at
from tests.test_v18_3_wp2_integrated_command_transport import send, forbid_real_http


def startup():
    c,s,cfg,b,r=live(0,0)
    cfg.update({k:v for k,v in care_cfg().items() if k.startswith('BATTERY_CARE_')})
    cfg.update(MANUAL_MODE='AUTO', NIGHT_DISCHARGE_ENABLED=False,
               COMMAND_EFFECT_TIMEOUT_SECONDS=10,COMMAND_EFFECT_FORCE_RESEND_SECONDS=15,
               COMMAND_RESYNC_COOLDOWN_SECONDS=15, MIN_COMMAND_CHANGE_W=100,
               REST_SURPLUS_HARVEST_ENABLED=False,CROSS_CHARGE_ENABLED=False)
    r['properties']['electricLevel']=11
    zero_report(c,cfg,r,100.8,2,'Input mode')
    cycle(c,s,cfg,101)
    assert s.command_neutralization_active and calls(b)==[]
    assert s.command_last_dispatch_record is None
    return c,s,cfg,b,r


def cycle(c,s,cfg,t):
    with clock(t):
        c.run_once(cfg)
        s.update_data_validity_model(cfg)
        c._update_command_readback_diagnostics(cfg)
        c.update_command_effect_monitor(cfg)


def observe(c,s,cfg,r,t,seq,*,started=None):
    zero_report(c,cfg,r,t,seq,'Input mode',started=started)
    with clock(t):
        s.update_data_validity_model(cfg)
        c._update_command_readback_diagnostics(cfg)
        c.update_command_effect_monitor(cfg)


def test_actual_auto_care_first_publish_after_neutral_startup_dedupe():
    c,s,cfg,b,r=startup()
    observe(c,s,cfg,r,102,3)
    assert not s.command_effect_confirmed and calls(b)==[]
    with clock(108.5): c.update_command_effect_monitor(cfg)
    assert s.command_neutralization_active and calls(b)==[]  # cached report
    observe(c,s,cfg,r,109,4)
    assert not s.command_neutralization_active and s.command_effect_confirmed
    assert 'kein Gerätekommando gesendet' in s.command_effect_reason
    assert s.command_publish_event_id==0 and s.command_last_accepted_dispatch is None
    assert not s.zendure_mqtt_live_confirmed
    cycle(c,s,cfg,110)
    assert c._care_grid_shadow_decision.stage.value=='EMERGENCY_REQUESTED'
    assert calls(b)==[('input_limit','250')]
    assert s.command_last_accepted_dispatch.active_limit_accepted
    assert not s.command_effect_confirmed


@pytest.mark.parametrize('bad',['old_get','conflict','missing','foreign','nonzero','wrong_mode','smart_off','gap'])
def test_bad_report_cannot_complete_no_write_neutral_window(bad):
    c,s,cfg,b,r=startup()
    observe(c,s,cfg,r,102,3)
    if bad=='old_get':
        observe(c,s,cfg,r,109,4,started=100.9)
    elif bad=='gap':
        observe(c,s,cfg,r,120,4)
    else:
        if bad=='conflict':
            with clock(108): send(b,'output_limit_state',400)
        if bad=='missing': r['properties'].pop('outputHomePower')
        if bad=='foreign': r['sn']='OTHER'
        if bad=='nonzero': r['properties']['inputLimit']=250
        if bad=='wrong_mode': r['properties']['acMode']='Output mode'
        if bad=='smart_off': r['properties']['smartMode']=0
        report_at(c,cfg,r,109,4,started=108.5)
        with clock(109): c.update_command_effect_monitor(cfg)
    assert s.command_neutralization_active and not s.command_effect_confirmed
    assert calls(b)==[]


def test_context_change_restarts_window():
    c,s,cfg,b,r=startup();observe(c,s,cfg,r,102,3)
    cfg['MIN_COMMAND_CHANGE_W']=101
    observe(c,s,cfg,r,109,4)
    assert s.command_neutralization_active and not s.command_effect_confirmed
    assert calls(b)==[]


def test_prior_dispatch_record_excludes_startup_path():
    c,s,cfg,b,r=startup();observe(c,s,cfg,r,102,3)
    command(c,250,103)
    assert s.command_last_dispatch_record is not None
    # A subsequent neutral intent cannot be confirmed by this no-write path.
    with clock(104): c._publish_neutralization('TEST',force=True)
    assert not c._confirm_unissued_startup_neutral_http(cfg,0,'NEUTRALIZE',1100)


def test_stale_evidence_reopens_pending_not_write_permission():
    c,s,cfg,b,r=startup();observe(c,s,cfg,r,102,3);observe(c,s,cfg,r,109,4)
    assert s.command_effect_confirmed
    with clock(150): c.update_command_effect_monitor(cfg)
    assert s.command_neutralization_active and not s.command_effect_confirmed
    assert calls(b)==[]


def test_critical_care_with_partial_mqtt_and_missing_grid_remains_visible():
    """S1a: combined real controller failure path, fresh HTTP and low SOC."""
    from tests.test_operation_priority import FailingShelly
    from tests.test_v12_11_2_rc19_status_diagnostics_stabilization import payload as status_payload
    c,s,cfg,b,r=startup()
    c.shelly=FailingShelly();cfg['SAFE_STATE_ON_SHELLY_ERROR']=True
    observe(c,s,cfg,r,102,3);observe(c,s,cfg,r,109,4)
    with clock(109.1):send(b,'battery_soc',11)
    with clock(110):
        c.run_once(cfg);c.finish_cycle(cfg,1110);v=s.snapshot()
    assert c.shelly.calls==1 and not v['grid_power_valid']
    assert v['current_mode']=='SAFE_STATE' and not v['zendure_mqtt_live_confirmed']
    assert calls(b)==[]
    row=s.graph_history[-1]
    assert row['protection_care_threshold_need']=='EMERGENCY'
    assert row['protection_care_execution_status']=='BLOCKED'
    assert row['protection_care_execution_reason']=='SAFE_STATE'
    assert row['protection_care_attention_required']
    assert any('Kritischer Battery-Care-Bedarf' in w for w in status_payload(cfg,v)['system']['warnings'])
