# SPDX-License-Identifier: AGPL-3.0-or-later
"""CP84: original receipt tokens and grid-age consumers, offline only."""
from unittest.mock import patch
import pytest
from tests.test_v18_3_wp2_ac_clock import send, WALL, MONO
from tests.test_v18_3_wp2_mqtt_live_admission import bridge_for
from tests.test_v18_3_wp2_soc_clock import mqtt_soc
from tests.test_v18_3_wp2_grid_clock import meter
from tests.test_operation_priority import base_cfg, make_controller, OkShelly, fresh_state
from tests.test_battery_care_discharge_floor import care_cfg
from tests.test_battery_care_grid_observation import source
from tests import test_battery_care_grid_shadow_runtime as care_grid_runtime
from tests import test_v17_0_0_fast_capture_core as fast
from battery_care_grid_observation import observe_grid_policy
from controller_logic import allocate_care_pv


@pytest.mark.parametrize('stamp,valid', [(85., True), (84.999, False), (None, False), (101., False), (float('nan'), False)])
def test_care_grid_admission_boundary(stamp, valid):
    obs = observe_grid_policy(source(now_epoch=86401., grid_epoch=1., soc_epoch=86400.,
        device_power_epoch=86400., monotonic_s=100., grid_received_monotonic=stamp,
        grid_live_admitted=True))
    assert obs.grid_fresh is valid
    assert obs.safety_ready is valid


def test_care_soc_sample_id_wall_independent():
    a = observe_grid_policy(source(soc_received_monotonic=9., soc_epoch=999., monotonic_s=10.))
    b = observe_grid_policy(source(soc_received_monotonic=9., soc_epoch=-86000., monotonic_s=11.))
    c = observe_grid_policy(source(soc_received_monotonic=10., soc_epoch=999., monotonic_s=11.))
    assert a.soc_fresh and b.soc_fresh and c.soc_fresh
    assert a.soc_sample_id == b.soc_sample_id != c.soc_sample_id


def test_cached_sma_receipt_same_token_and_distinct_new_packet():
    cfg=base_cfg(GRID_METER_SOURCE='sma_energy_meter_udp', SMA_ENERGY_METER_STALE_TIMEOUT_SECONDS=15)
    ctrl,s,_,_=make_controller(cfg); ctrl.sma_energy_meter=meter()
    with patch('state.time.monotonic',return_value=MONO+3), patch('state.time.time',return_value=WALL):
        assert ctrl.read_grid_power(cfg,for_control=False)
        token=s.observation_sample_token('grid')
    with patch('state.time.monotonic',return_value=MONO+5), patch('state.time.time',return_value=WALL+86400):
        assert ctrl.read_grid_power(cfg,for_control=False)
        assert s.observation_sample_token('grid') == token
        ctrl.sma_energy_meter=meter(mono=MONO+4,epoch=WALL)
        assert ctrl.read_grid_power(cfg,for_control=False)
        assert s.observation_sample_token('grid') != token
        s.grid_power_sample_monotonic=None
        assert s.observation_sample_token('grid') is None


def test_fast_capture_actual_token_dedupes_wall_change_and_missing_live_receipt():
    b,s,_=bridge_for(); cfg=base_cfg(DEVICE_ID='HEADUNIT-1')
    ctrl,s,_,_=make_controller(cfg,state=s,shelly=OkShelly(-500))
    mqtt_soc(b,WALL,MONO); send(b,'grid_input_power',0,wall=WALL,mono=MONO)
    send(b,'output_home_power',0,wall=WALL,mono=MONO+1)
    with patch('state.time.monotonic',return_value=MONO+2), patch('state.time.time',return_value=WALL):
        assert ctrl.read_grid_power(cfg,for_control=False)
        s.last_sma_battery_update_epoch=WALL
        assert ctrl._fast_capture_observation_timing()[0]
    with patch('state.time.monotonic',return_value=MONO+3), patch('state.time.time',return_value=WALL+86400):
        s.grid_power_sample_epoch += 86400
        s.last_soc_update_epoch += 86400
        s.zendure_power_observation_updated_epoch += 86400
        assert not ctrl._fast_capture_observation_timing()[0]
    # New SOC receipt despite identical epoch advances the sample token.
    mqtt_soc(b,WALL+86400,MONO+4)
    with patch('state.time.monotonic',return_value=MONO+5):
        assert ctrl._fast_capture_observation_timing()[0]
        s.grid_power_sample_monotonic=None
        assert not ctrl._fast_capture_observation_timing()[0]


@pytest.mark.parametrize('age,valid', [(15., True), (15.001, False)])
def test_actual_care_grid_and_pv_consumers(age,valid,tmp_path):
    cfg=care_cfg(OPERATIONAL_EVENTS_DB_PATH=str(tmp_path/'events.sqlite3'))
    ctrl,s,mqtt,cfg=care_grid_runtime.CareGridShadowRuntime().make(cfg=cfg)
    b,_,_=bridge_for(s)
    send(b,'grid_input_power',0,wall=WALL,mono=MONO)
    send(b,'output_home_power',0,wall=WALL,mono=MONO+1)
    with s.lock:
        s.grid_power_sample_epoch=WALL
        s.grid_power_sample_monotonic=MONO
        s._grid_live_admission_seen=True
        s.raw_grid_power=-500
        s.last_soc_update_epoch=WALL+86400
    with patch('state.time.monotonic',return_value=MONO+age), patch('state.time.time',return_value=WALL+86400), \
         patch('controller_logic.observe_grid_policy',wraps=observe_grid_policy) as observe, \
         patch('controller_logic.allocate_care_pv',wraps=allocate_care_pv) as allocate, \
         patch.object(ctrl,'_battery_care_reserve_soc',return_value=40), \
         patch.object(ctrl,'_fast_capture_command_ready',return_value=(True,'')):
        ctrl._battery_care_grid_shadow_step(cfg)
        i=observe.call_args.args[0]
        assert i.grid_live_admitted and i.grid_received_monotonic==MONO
        assert observe_grid_policy(i).grid_fresh is valid
        ctrl._battery_care_pv_shadow_step(cfg)
        pv=allocate.call_args.args[0]
        assert pv.grid_fresh is valid
        assert pv.grid_sample=='mono:'+float(MONO).hex()
        assert mqtt.commands==[]


def test_fast_capture_live_grid_age_not_wall_age():
    cfg=fast.fast_cfg(SHELLY_STALE_TIMEOUT_SECONDS=15)
    ctrl,s=fast.make_controller(cfg); fast.make_fast_ready(s)
    now=s.grid_power_sample_epoch
    with s.lock:
        s._grid_live_admission_seen=True
        s.grid_power_sample_monotonic=MONO
        s.grid_power_sample_epoch=now-86400
    with patch('state.time.monotonic',return_value=MONO+15):
        ctrl._fast_capture_step(cfg,-500.,400)
        assert s.fast_capture_block_reason!='GRID_STALE_OR_INVALID'
    with patch('state.time.monotonic',return_value=MONO+15.001):
        s.grid_power_sample_epoch=now
        ctrl._fast_capture_step(cfg,-500.,400)
        assert s.fast_capture_block_reason=='GRID_STALE_OR_INVALID'
