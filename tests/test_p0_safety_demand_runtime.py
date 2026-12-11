# SPDX-License-Identifier: AGPL-3.0-or-later
"""P0-A2: demand survives controller early returns, never authorizes writes."""
import time
from dataclasses import replace
from datetime import date
import pytest
from battery_care_policy import CareEpisode, CareObservation, CareNeedLevel
from safety_demand import observe_demand
from tests.test_battery_care_discharge_floor import care_cfg
from tests.test_operation_priority import fresh_state, make_controller, FailingShelly, OkShelly


def test_early_mqtt_disconnect_does_not_hide_emergency_or_authorize_charge():
    cfg = care_cfg(MQTT_DISCONNECTED_SAFE_STATE=True)
    state = fresh_state(11)
    state.mqtt_connected = False
    ctrl, state, mqtt, _ = make_controller(cfg, state=state)
    ctrl.run_once(cfg)
    d = state.protection_demand_observation
    assert d.cycle_id == state.loop_counter
    assert d.care_threshold_need.level is CareNeedLevel.EMERGENCY
    assert d.soc_limit_state == 'BELOW_MIN'
    assert d.care_episode_need is None
    assert not any(c[0] == 'input' and c[1] > 0 for c in mqtt.commands)
    assert state.snapshot()['protection_demand_observation']['care_threshold_need']['level'] == 'EMERGENCY'


def test_grid_failure_preserves_care_demand():
    cfg = care_cfg()
    ctrl, state, mqtt, _ = make_controller(cfg, state=fresh_state(11), shelly=FailingShelly())
    ctrl.run_once(cfg)
    assert state.protection_demand_observation.care_threshold_need.level is CareNeedLevel.EMERGENCY
    assert not any(c[0] == 'input' and c[1] > 0 for c in mqtt.commands)


@pytest.mark.parametrize('mode,soc,requested,target', [('FIXED_CHARGE',11,700,90), ('FIXED_DISCHARGE',80,-600,30)])
def test_manual_demand_visible_before_mqtt_gate(mode,soc,requested,target):
    cfg = care_cfg(MANUAL_MODE=mode, MQTT_DISCONNECTED_SAFE_STATE=True)
    state = fresh_state(soc); state.mqtt_connected = False
    ctrl,state,mqtt,_ = make_controller(cfg,state=state)
    ctrl.run_once(cfg)
    d = state.protection_demand_observation
    assert (d.manual_demand,d.manual_requested_signed_w,d.manual_target_soc) == ('REQUIRED',requested,target)
    assert not any(c[0] in ('input','output') and c[1] > 0 for c in mqtt.commands)
    assert not d.care_threshold_need.auto_applicable


def test_stale_after_fresh_does_not_replay_demand_or_clear_it_as_satisfied():
    cfg = care_cfg(MANUAL_MODE='FIXED_CHARGE', MQTT_DISCONNECTED_SAFE_STATE=True)
    state = fresh_state(11); state.mqtt_connected = False
    ctrl,state,mqtt,_ = make_controller(cfg,state=state)
    ctrl.run_once(cfg)
    first = state.protection_demand_observation
    state.last_soc_update_epoch -= 1000
    ctrl.run_once(cfg)
    d = state.protection_demand_observation
    assert d.cycle_id > first.cycle_id
    assert d.soc is None and d.manual_demand == 'UNKNOWN'
    assert d.manual_requested_signed_w == 700 and d.manual_config_bounded_signed_w is None
    assert d.care_threshold_need.level is CareNeedLevel.UNKNOWN


def test_stop_and_care_need_coexist_without_active_care_authority():
    cfg = care_cfg(MANUAL_MODE='STOP_HOLD')
    ctrl,state,mqtt,_=make_controller(cfg,state=fresh_state(11))
    ctrl.run_once(cfg)
    d=state.protection_demand_observation
    assert d.manual_demand == 'NEUTRAL_REQUIRED'
    assert d.care_threshold_need.level is CareNeedLevel.EMERGENCY
    assert not d.care_threshold_need.auto_applicable
    assert not any(c[0] in ('input','output') and c[1]>0 for c in mqtt.commands)


def test_configuration_recovery_not_mistaken_for_authorized_intent():
    cfg=care_cfg(MANUAL_MODE='FIXED_CHARGE')
    ctrl,state,mqtt,_=make_controller(cfg,state=fresh_state(11))
    ctrl._config_control_allowed=lambda:False
    ctrl.run_once(cfg)
    d=state.protection_demand_observation
    assert not d.configuration_usable and d.manual_demand=='UNKNOWN'
    assert d.care_threshold_need is None and d.manual_config_bounded_signed_w is None
    assert mqtt.commands==[]


def test_frozen_episode_distinct_from_current_thresholds():
    cfg=care_cfg()
    ctrl,state,mqtt,_=make_controller(cfg,state=fresh_state(45),shelly=OkShelly(0))
    ctrl._care_grid_episode_store.save(CareEpisode(3,50))
    ctrl.run_once(cfg)
    d=state.protection_demand_observation
    assert d.care_threshold_need.level is CareNeedLevel.NONE
    assert d.care_episode_need.level is CareNeedLevel.EMERGENCY
    assert d.care_episode_need.target_reserve_soc==50


@pytest.mark.parametrize('mode,soc,cap,expected,target,reason', [
    ('FIXED_CHARGE',11,400,400,90,'configuration_power_limit'),
    ('FIXED_DISCHARGE',80,400,-400,30,'configuration_power_limit'),
    ('FIXED_CHARGE',11,0,0,90,'configuration_power_limit'),
    ('FIXED_DISCHARGE',80,0,0,30,'configuration_power_limit'),
    ('FIXED_CHARGE',99,400,0,90,'target_observed_reached'),
    ('FIXED_DISCHARGE',15,400,0,30,'target_observed_reached'),
])
def test_manual_configuration_bound_is_not_device_permission(mode,soc,cap,expected,target,reason):
    cfg=care_cfg(MANUAL_MODE=mode, BATTERY_CARE_ENABLED=False)
    cfg['MAX_CHARGE_POWER_W' if mode=='FIXED_CHARGE' else 'MAX_DISCHARGE_POWER_W']=cap
    obs=CareObservation(date(2026,12,7),soc,True,'sample',10.,mode,False)
    d=observe_demand(cfg,obs,cycle_id=1,observed_epoch=10.,configuration_usable=True,known_episode=None)
    assert d.manual_config_bounded_signed_w==expected and d.manual_target_soc==target
    assert d.manual_reason==reason
    assert d.care_episode_need is None


@pytest.mark.parametrize('device_matches', [True, False])
def test_disconnected_writer_still_admits_only_bound_http_soc(device_matches):
    from tests.test_v12_11_2_rc18_async_local_api import api_config, payload, ScriptedClient, wait_until
    from zendure_local_api import ZendureLocalApiWorker
    cfg = care_cfg(MQTT_DISCONNECTED_SAFE_STATE=True, **api_config())
    report = payload(11, grid=0)
    if not device_matches:
        report['sn']='OTHER-DEVICE'
    state=fresh_state(None); state.mqtt_connected=False
    ctrl,state,mqtt,_=make_controller(cfg,state=state)
    worker=ZendureLocalApiWorker(ScriptedClient([report]),cfg)
    ctrl.zendure_api_worker=worker
    worker.start()
    try:
        assert wait_until(lambda: worker.latest_snapshot().data_success_sequence>=1)
        ctrl.run_once(cfg)
        d=state.protection_demand_observation
        assert d.soc == (11 if device_matches else None)
        assert d.care_threshold_need.level is (CareNeedLevel.EMERGENCY if device_matches else CareNeedLevel.UNKNOWN)
        assert not any(c[0] in ('input','output') and c[1]>0 for c in mqtt.commands)
    finally:
        worker.request_stop(); worker.join(2)
        assert not worker.is_alive()


@pytest.mark.parametrize('value', [True, float('nan'), -1, 101, 10**400])
def test_malformed_soc_cannot_create_or_resolve_demand(value):
    cfg=care_cfg(MANUAL_MODE='FIXED_CHARGE')
    obs=CareObservation(date(2026,12,7),value,True,'sample',10.,'FIXED_CHARGE',False)
    d=observe_demand(cfg,obs,cycle_id=1,observed_epoch=10.,configuration_usable=True,known_episode=None)
    assert d.soc is None and d.manual_demand=='UNKNOWN' and d.care_threshold_need.level is CareNeedLevel.UNKNOWN
