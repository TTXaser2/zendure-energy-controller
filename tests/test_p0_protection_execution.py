# SPDX-License-Identifier: AGPL-3.0-or-later
"""Live protection diagnosis never authorizes or sends a command."""
import time
from datetime import date
import pytest
from battery_care_policy import CareObservation
from protection_execution import assess_execution
from safety_demand import observe_demand
from tests.test_battery_care_discharge_floor import care_cfg
from tests.test_operation_priority import fresh_state, make_controller
from web_ui import build_status_view_payload


def demand(mode='AUTO', soc=11, **changes):
    cfg=care_cfg(MANUAL_MODE=mode, **changes)
    return observe_demand(cfg, CareObservation(date(2026,12,7),soc,soc is not None,'sample',10.,mode,False),
                          cycle_id=7,observed_epoch=10.,configuration_usable=True,known_episode=None)


def assess(d, **kwargs):
    params=dict(observed_epoch=11.,demand_current=True,common_blocker=None,preparing=False,
                charge_blocker=None,discharge_blocker=None,observed_ac_signed_w=None)
    params.update(kwargs)
    return assess_execution(d,**params)


@pytest.mark.parametrize('blocker',['UNRESOLVED_WRITE','MQTT_DISCONNECTED','LATE_EFFECT_GUARD','SAFE_STATE','CONFIGURATION_UNAVAILABLE'])
def test_critical_demand_not_hidden_by_blocker_or_observed_flow(blocker):
    result=assess(demand(),common_blocker=blocker,observed_ac_signed_w=250)
    assert result.critical_care.status=='BLOCKED'
    assert result.critical_care.reason==blocker and result.critical_care.attention_required
    assert result.observed_ac_signed_w==250


@pytest.mark.parametrize('mode,reason',[('STOP_HOLD','EXPLICIT_STOP'),('FIXED_DISCHARGE','OPPOSITE_MANUAL_INTENT')])
def test_authority_conflict_does_not_hide_critical_soc(mode,reason):
    r=assess(demand(mode))
    assert r.critical_care.reason==reason and r.critical_care.attention_required


@pytest.mark.parametrize('mode,soc,direction',[('FIXED_CHARGE',11,1),('FIXED_DISCHARGE',80,-1)])
def test_manual_demand_has_separate_direction_and_status(mode,soc,direction):
    d=demand(mode,soc)
    r=assess(d,observed_ac_signed_w=direction*250)
    assert r.manual.status=='AC_FLOW_OBSERVED'
    assert r.manual.reason=='SOC_GOAL_AND_COMMAND_EFFECT_SEPARATE'
    assert assess(d,observed_ac_signed_w=-direction*250).manual.status=='AWAITING_EFFECT'
    assert assess(d,preparing=True).manual.status=='PREPARING'
    assert assess(d,common_blocker='LATE_EFFECT_GUARD').manual.attention_required


def test_unknown_and_new_sample_do_not_resolve_old_critical_need():
    r=assess(demand(),demand_current=False,observed_ac_signed_w=250)
    assert r.critical_care.status=='NOT_EVALUABLE' and r.critical_care.attention_required
    r=assess(demand('FIXED_CHARGE',None),demand_current=False)
    assert r.manual.status=='NOT_EVALUABLE' and r.manual.attention_required


def test_regular_and_reserve_not_mislabeled_as_emergency():
    for soc in (25,35,80):
        r=assess(demand(soc=soc))
        assert r.critical_care.status=='NO_CRITICAL_NEED_OBSERVED'
        assert not r.critical_care.attention_required


def test_zero_config_cap_blocks_manual_intent_not_target_reached():
    r=assess(demand('FIXED_CHARGE',50,MAX_CHARGE_POWER_W=0,BATTERY_CARE_ENABLED=False))
    assert r.manual.status=='BLOCKED' and r.manual.reason=='CONFIGURED_POWER_LIMIT_ZERO'
    assert assess(demand('FIXED_CHARGE',95)).manual.status=='NOT_REQUIRED'


@pytest.mark.parametrize('mode,soc,expected',[('AUTO',11,'MQTT_DISCONNECTED'),('STOP_HOLD',11,'EXPLICIT_STOP'),('FIXED_CHARGE',11,'MQTT_DISCONNECTED'),('FIXED_DISCHARGE',80,'MQTT_DISCONNECTED')])
def test_completed_cycle_status_and_warning_without_new_publish(mode,soc,expected):
    cfg=care_cfg(MANUAL_MODE=mode,MQTT_DISCONNECTED_SAFE_STATE=True)
    s=fresh_state(soc);s.mqtt_connected=False
    c,s,mqtt,_=make_controller(cfg,state=s)
    c.csv_logger.log=lambda *_: {}
    c.run_once(cfg);c.finish_cycle(cfg,time.time())
    result=s.protection_execution_observation
    assert result.cycle_id==s.loop_counter
    assessment=result.manual if mode.startswith('FIXED') else result.critical_care
    assert assessment.status=='BLOCKED' and assessment.reason==expected
    assert result.observed_ac_signed_w is None
    before=list(mqtt.commands)
    c._update_protection_execution_diagnostic(cfg)
    assert before==mqtt.commands
    snapshot=s.snapshot()
    payload=build_status_view_payload(cfg,snapshot,events=[])
    assert any('Anlage vor Ort prüfen' in x for x in payload['system']['warnings'])
    snapshot['loop_counter']+=1
    assert any('Letzter abgeschlossener Zyklus:' in x for x in build_status_view_payload(cfg,snapshot,events=[])['system']['warnings'])
    snapshot['loop_counter']+=1
    assert not any('Kritischer Battery-Care-Bedarf: Schutzziel offen' in x or 'Manueller Auftrag nicht bestätigt' in x
                   for x in build_status_view_payload(cfg,snapshot,events=[])['system']['warnings'])


def test_changed_soc_between_demand_and_finish_is_not_a_resolution():
    cfg=care_cfg(MQTT_DISCONNECTED_SAFE_STATE=True)
    s=fresh_state(11);s.mqtt_connected=False
    c,s,mqtt,_=make_controller(cfg,state=s)
    c.run_once(cfg)
    s.battery_soc=80;s.last_soc_update_epoch=time.time()
    c._update_protection_execution_diagnostic(cfg)
    r=s.protection_execution_observation
    assert not r.demand_current and r.critical_care.status=='NOT_EVALUABLE'
    assert r.critical_care.attention_required


def test_previous_critical_need_retained_in_next_unknown_cycle():
    cfg=care_cfg(MQTT_DISCONNECTED_SAFE_STATE=True)
    s=fresh_state(11);s.mqtt_connected=False
    c,s,mqtt,_=make_controller(cfg,state=s)
    c.csv_logger.log=lambda *_: {}
    c.run_once(cfg);c.finish_cycle(cfg,time.time())
    previous=s.protection_execution_observation
    assert previous.critical_need_seen
    s.last_soc_update_epoch=time.time()-1000
    c.run_once(cfg)
    assert s.snapshot()['protection_execution_observation']['cycle_id']==previous.cycle_id
    c.finish_cycle(cfg,time.time())
    r=s.protection_execution_observation
    assert r.critical_need_seen and r.critical_care.attention_required
    assert r.critical_care.reason=='PREVIOUS_CRITICAL_NEED_NOT_REASSESSED'
    s.battery_soc=80;s.last_soc_update_epoch=time.time()
    c.run_once(cfg);c.finish_cycle(cfg,time.time())
    r=s.protection_execution_observation
    assert not r.critical_need_seen and r.critical_care.status=='NO_CRITICAL_NEED_OBSERVED'


@pytest.mark.parametrize('target,actual', [(650,648),(-650,-648)])
def test_runtime_current_live_ac_flow_not_sollwert_or_device_ack(target,actual):
    from tests.test_p0_issued_http_observation import issued, matching, report_at
    from tests.test_p0_neutral_observation_span import clock
    c,s,cfg,b,r=issued(target)
    matching(r,target,actual)
    report_at(c,cfg,r,104,2,started=103)
    with clock(104):
        cfg['MANUAL_MODE']='FIXED_CHARGE' if target>0 else 'FIXED_DISCHARGE'
        cfg['MANUAL_FIXED_DISCHARGE_TARGET_SOC']=0
        s.update_data_validity_model(cfg)
        c._observe_protection_demand(cfg)
        before=b.client.publish.call_count
        c._update_protection_execution_diagnostic(cfg)
        assert b.client.publish.call_count==before
        result=s.protection_execution_observation
        assert result.observed_ac_signed_w==actual
        assert not s.command_effect_confirmed
        assert result.manual.status=='AC_FLOW_OBSERVED'
    with clock(125):
        c._update_protection_execution_diagnostic(cfg)
        assert s.protection_execution_observation.observed_ac_signed_w is None
