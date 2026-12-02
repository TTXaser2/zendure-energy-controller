# SPDX-License-Identifier: AGPL-3.0-or-later
"""CP87: exact primary observation ages and consumer clock consistency."""
from unittest.mock import patch
import pytest
from state import ControllerState
from live_status import build_live_status
from tests.test_v15_0_0_primary_storage_control_freshness import _cfg
from tests.test_operation_priority import make_controller
from tests.test_battery_care_grid_observation import source
from tests.test_battery_care_discharge_floor import care_cfg
from tests import test_battery_care_grid_shadow_runtime as care_runtime
from battery_care_grid_observation import observe_grid_policy
from controller_logic import allocate_care_pv

WALL = 1_700_000_000.
MONO = 100.


def set_primary(s):
    s.primary_storage_source_profile = 'modbus_template'
    s.primary_storage_source_type = 'modbus_tcp'
    s.primary_storage_data_available = True
    s.sma_battery_power = -100.
    s.sma_battery_soc = 20.
    s.last_sma_battery_update_epoch = WALL
    s.last_sma_battery_update_monotonic = MONO
    s.primary_storage_last_success_monotonic = MONO
    s.primary_storage_current_discharge_floor_supported = True
    s.primary_storage_current_discharge_floor_soc_percent = 25.
    s.primary_storage_current_discharge_floor_last_update_epoch = WALL
    s.primary_storage_current_discharge_floor_last_update_monotonic = MONO
    s.second_battery_data_valid = s.second_battery_data_fresh = True
    s.primary_storage_current_discharge_floor_valid = s.primary_storage_current_discharge_floor_fresh = True


@pytest.mark.parametrize('jump', [-86400., 86400.])
@pytest.mark.parametrize('age,valid', [(30., True), (30.001, False)])
def test_primary_control_model_live_status_exact_boundary(jump, age, valid):
    s = ControllerState(); set_primary(s)
    cfg = _cfg(); c,s,_,_ = make_controller(cfg,state=s)
    with patch('state.time.monotonic',return_value=MONO+age), patch('state.time.time',return_value=WALL+jump):
        assert c.second_battery_data_is_fresh(cfg) is valid
        c.update_second_battery_display_metrics(cfg)
        assert s.second_battery_data_valid is valid
        s.update_data_validity_model(cfg)
        assert s.second_battery_data_valid is valid
        assert s.primary_storage_current_discharge_floor_valid is valid
        assert build_live_status(cfg,s)['primary']['fresh'] is valid
        assert s.readiness_snapshot()['last_sma_battery_update_age_seconds']==30
        assert s.snapshot()['last_sma_battery_update_age_seconds']==30


@pytest.mark.parametrize('stamp', [None, float('nan'), float('inf'), 101., True])
def test_invalid_receipt_no_wall_fallback(stamp):
    s=ControllerState(); set_primary(s); cfg=_cfg()
    s.last_sma_battery_update_monotonic=stamp
    s.primary_storage_current_discharge_floor_last_update_monotonic=stamp
    with patch('state.time.monotonic',return_value=100.), patch('state.time.time',return_value=WALL):
        s.update_data_validity_model(cfg)
        assert not s.second_battery_data_valid
        assert not s.primary_storage_current_discharge_floor_valid
        assert s.primary_observation_age() is None
        assert s.observation_sample_token('primary') is None
        assert not build_live_status(cfg,s)['primary']['fresh']
        assert s.readiness_snapshot()['last_sma_battery_update_age_seconds'] is None


def test_independent_optional_floor_clock_and_no_refresh_by_mandatory_poll():
    s=ControllerState(); set_primary(s); cfg=_cfg()
    s.last_sma_battery_update_monotonic=131.
    s.primary_storage_last_success_monotonic=131.
    with patch('state.time.monotonic',return_value=131.), patch('state.time.time',return_value=WALL):
        s.update_data_validity_model(cfg)
        assert s.second_battery_data_valid
        assert not s.primary_storage_current_discharge_floor_valid
        assert not s.primary_storage_usable_soc_valid


@pytest.mark.parametrize('age,valid',[(15.,True),(15.001,False)])
def test_actual_care_consumers(age,valid,tmp_path):
    cfg=care_cfg(SECOND_BATTERY_INTEGRATION_ENABLED=True, SECOND_BATTERY_SOURCE_PROFILE='modbus_template',
                 OPERATIONAL_EVENTS_DB_PATH=str(tmp_path/'events.sqlite3'))
    c,s,mqtt,cfg=care_runtime.CareGridShadowRuntime().make(cfg=cfg)
    set_primary(s)
    with patch('state.time.monotonic',return_value=MONO+age), patch('state.time.time',return_value=WALL+86400), \
            patch('controller_logic.observe_grid_policy',wraps=observe_grid_policy) as observe, \
            patch('controller_logic.allocate_care_pv',wraps=allocate_care_pv) as allocate, \
            patch.object(c,'_battery_care_reserve_soc',return_value=40), \
            patch.object(c,'_fast_capture_command_ready',return_value=(True,'')):
        c._battery_care_grid_shadow_step(cfg)
        i=observe.call_args.args[0]
        assert i.primary_received_monotonic==MONO and i.primary_floor_received_monotonic==MONO
        obs=observe_grid_policy(i)
        assert obs.primary_power_fresh is valid
        assert obs.primary_floor_fresh
        c._battery_care_pv_shadow_step(cfg)
        assert allocate.call_args.args[0].primary_fresh is valid
        assert allocate.call_args.args[0].primary_sample=='mono:'+MONO.hex()
        assert not mqtt.commands


@pytest.mark.parametrize('stamp,valid', [(70.,True),(69.999,False),(None,False),(101.,False),(float('nan'),False),(True,False)])
def test_grid_policy_floor_clock_independence(stamp,valid):
    obs=observe_grid_policy(source(now_epoch=WALL+86400,monotonic_s=100.,
        primary_integrated=True,primary_power_w=0.,primary_soc=20.,primary_valid=True,
        primary_epoch=WALL,primary_received_monotonic=100.,primary_live_admitted=True,
        primary_floor_supported=True,primary_floor_soc=25.,primary_floor_valid=True,
        primary_floor_epoch=WALL,primary_floor_received_monotonic=stamp))
    assert obs.primary_power_fresh
    assert obs.primary_floor_fresh is valid


def test_primary_sample_token_wall_independent():
    s=ControllerState(); set_primary(s)
    with patch('state.time.monotonic',return_value=MONO+1):
        first=s.observation_sample_token('primary')
        s.last_sma_battery_update_epoch += 86400
        assert s.observation_sample_token('primary')==first
        s.last_sma_battery_update_monotonic+=.5
        assert s.observation_sample_token('primary')!=first
