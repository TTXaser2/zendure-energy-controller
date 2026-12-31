# SPDX-License-Identifier: AGPL-3.0-or-later
"""F02/F04: real admission/validity consumers; transports and clocks isolated."""
import json
import time
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest
from live_shelly_sampler import LiveShellySampler
from live_status import build_live_status
from measurement import GridPowerRejected, parse_grid_power
from shelly_client import ShellyClient
from state import ControllerState
from tests.test_operation_priority import base_cfg, make_controller, OkShelly
from tests.test_v18_3_wp2_ac_clock import MONO, WALL
from tests.test_v18_3_wp2_sma_filter import setup, packet, read


def http_fixture():
    cfg = base_cfg(SHELLY_IP='fixture.invalid', GRID_METER_SOURCE='shelly_http',
                   MOVING_AVERAGE_SAMPLES=3, SHELLY_STALE_TIMEOUT_SECONDS=15)
    client = ShellyClient()
    client.session.close()
    client.session = Mock()
    ctrl, state, mqtt, _ = make_controller(cfg, shelly=client)
    return cfg, client, ctrl, state, mqtt


def sample(cfg, client, ctrl, state, value, offset, for_control=False):
    response = Mock()
    response.json.return_value = {'em:0': {'total_act_power': value}}
    client.session.get.return_value = response
    with patch('state.time.time', return_value=WALL+offset), patch('state.time.monotonic', return_value=MONO+offset):
        result = ctrl.read_grid_power(cfg, for_control=for_control)
        state.update_data_validity_model(cfg)
    return result


@pytest.mark.parametrize('bad', ['NaN', float('nan'), True, False, 'Infinity', '-Infinity', 10**400, None, 'wrong'])
def test_invalid_http_does_not_poison_history_or_renew_receipt(bad):
    cfg, client, ctrl, state, mqtt = http_fixture()
    assert sample(cfg, client, ctrl, state, 100, 0, True)
    assert not sample(cfg, client, ctrl, state, bad, 1)
    assert list(state.power_history) == [100.]
    assert state.grid_power_sample_monotonic == MONO
    assert state.raw_grid_power == state.grid_power == 100.
    assert state.grid_power_valid and not state.grid_power_used_for_control
    assert state.grid_last_rejected_code == 'GRID_INVALID_NUMERIC'
    assert state.grid_last_rejected_value_w is None
    assert state.grid_rejected_count_since_start == 1
    assert sample(cfg, client, ctrl, state, 200, 2, True)
    assert list(state.power_history) == [100., 200.]
    assert state.grid_power == 150.
    assert state.grid_power_sample_monotonic == MONO+2
    assert not mqtt.commands


@pytest.mark.parametrize('value', [0, '-125.5', 30000, -30000])
def test_valid_shelly_formats_and_zero(value):
    cfg, client, ctrl, state, _ = http_fixture()
    assert sample(cfg, client, ctrl, state, value, 0, True)
    assert state.grid_power == float(value)
    assert state.grid_power_valid and state.grid_power_used_for_control


@pytest.mark.parametrize('bad', [float('nan'), True, False, float('inf'), -30001.])
def test_sma_raw_boundary_and_following_valid_snapshot(bad):
    cfg, ctrl, state = setup()
    assert read(ctrl, cfg, 0, for_control=True)
    packet(ctrl, 1, bad)
    assert not read(ctrl, cfg, 1)
    assert list(state.power_history) == [100.]
    assert state.grid_power_sample_monotonic == MONO
    packet(ctrl, 2, 200.)
    assert read(ctrl, cfg, 2)
    assert list(state.power_history) == [100., 200.]
    assert state.grid_power == 150.


def test_first_invalid_never_qualifies_and_cannot_fabricate_zero_receipt():
    cfg, client, ctrl, state, _ = http_fixture()
    assert not sample(cfg, client, ctrl, state, 'NaN', 0, True)
    assert not state.grid_power_valid and not state.grid_power_used_for_control
    assert not state.grid_power_available
    assert state.grid_power_sample_monotonic is None
    assert not state.power_history
    assert state.snapshot()['grid_last_rejected_code'] == 'GRID_INVALID_NUMERIC'
    json.dumps(state.snapshot(), allow_nan=False)


def test_finite_outlier_has_typed_rejection_and_preserves_receipt():
    cfg, client, ctrl, state, _ = http_fixture()
    assert sample(cfg, client, ctrl, state, 100, 0, True)
    assert not sample(cfg, client, ctrl, state, 30001, 1)
    assert state.grid_last_rejected_code == 'GRID_OUT_OF_RANGE'
    assert state.grid_last_rejected_value_w == 30001.
    assert state.grid_power_sample_monotonic == MONO
    assert list(state.power_history) == [100.]


def test_error_text_cannot_classify_non_numeric_transport_failure():
    cfg, _, ctrl, state, _ = http_fixture()
    ctrl.shelly.read_grid_power = Mock(side_effect=RuntimeError('unplausibel'))
    assert not ctrl.read_grid_power(cfg, for_control=False)
    assert state.grid_rejected_count_since_start == 0
    assert state.grid_last_rejected_code == ''
    ctrl.shelly.read_grid_power = Mock(side_effect=GridPowerRejected('GRID_INVALID_NUMERIC', 'message changed'))
    assert not ctrl.read_grid_power(cfg, for_control=False)
    assert state.grid_rejected_count_since_start == 1
    assert state.grid_last_rejected_code == 'GRID_INVALID_NUMERIC'


@pytest.mark.parametrize('bad', [float('nan'), float('inf'), True])
def test_state_filter_defensive_boundary(bad):
    state = ControllerState()
    assert state.update_power_history(100, 3) == 100.
    with pytest.raises(GridPowerRejected):
        state.update_power_history(bad, 3, source='shelly_http')
    assert list(state.power_history) == [100.]
    assert state._grid_filter_context is None


def test_nonfinite_mean_does_not_mutate_history():
    state = ControllerState()
    assert state.update_power_history(1e308, 3) == 1e308
    with pytest.raises(GridPowerRejected):
        state.update_power_history(1e308, 3)
    assert list(state.power_history) == [1e308]


@pytest.mark.parametrize('bad', [float('nan'), float('inf'), True])
def test_state_validity_does_not_equate_receipt_with_numeric_validity(bad):
    cfg, client, ctrl, state, _ = http_fixture()
    assert sample(cfg, client, ctrl, state, 100, 0, True)
    state.grid_power = bad
    with patch('state.time.time', return_value=WALL+1), patch('state.time.monotonic', return_value=MONO+1):
        state.update_data_validity_model(cfg)
    assert state.grid_power_fresh and not state.grid_power_valid
    assert not state.grid_power_used_for_control
    assert state.grid_power_validity_reason == 'GRID_INVALID_NUMERIC'


def test_failed_attempt_cannot_be_promoted_by_stale_technical_path_at_finish():
    cfg, client, ctrl, state, _ = http_fixture()
    assert sample(cfg, client, ctrl, state, 100, 0, True)
    assert not sample(cfg, client, ctrl, state, 'NaN', 1)
    state.technical_control_path = 'GRID -> CHARGE_CONTROL -> INPUT'
    ctrl.csv_logger.log = lambda cfg, row: {}
    with patch('state.time.time', return_value=WALL+1), patch('state.time.monotonic', return_value=MONO+1):
        ctrl.finish_cycle(cfg, WALL+1)
    assert not state.grid_power_used_for_control
    assert not state.effective_export_power_used_for_control
    row = state.snapshot()['graph_history'][-1]
    assert not row['grid_power_used_for_control']
    assert row['raw_grid_power_w'] == 100.
    assert row['grid_power_valid']
    json.dumps(row, allow_nan=False)


@pytest.mark.parametrize('mode,night,expected', [('STOP_HOLD',False,'STOP_HOLD'),
    ('FIXED_CHARGE',False,'MANUAL_FIXED_CHARGE'), ('FIXED_DISCHARGE',False,'MANUAL_FIXED_DISCHARGE'),
    ('AUTO',True,'NIGHT_DISCHARGE')])
def test_invalid_display_measurement_preserves_independent_modes(mode, night, expected):
    cfg = base_cfg(MANUAL_MODE=mode, NIGHT_DISCHARGE_ENABLED=night, GRID_METER_SOURCE='shelly_http')
    ctrl, state, mqtt, shelly = make_controller(cfg, shelly=OkShelly(float('nan')))
    ctrl.is_night_discharge_active = lambda _: night
    ctrl.run_once(cfg)
    assert state.current_mode == expected
    assert not state.grid_power_used_for_control and not state.grid_power_valid
    assert not state.power_history
    assert shelly.calls == 1


def test_auto_first_invalid_does_not_issue_active_power():
    cfg = base_cfg(MANUAL_MODE='AUTO', NIGHT_DISCHARGE_ENABLED=False, GRID_METER_SOURCE='shelly_http')
    ctrl, state, mqtt, shelly = make_controller(cfg, shelly=OkShelly(float('nan')))
    ctrl.is_night_discharge_active = lambda _: False
    ctrl.run_once(cfg)
    assert state.current_mode == 'SAFE_STATE'
    assert not state.grid_power_used_for_control and not state.grid_power_valid
    assert not any(cmd[0] in ('input','output') and cmd[1] > 0 for cmd in mqtt.commands)
    assert shelly.calls == 1


@pytest.mark.parametrize('bad', [True, float('nan'), float('inf'), 10**400, 30001])
def test_read_only_sampler_does_not_replace_valid_value_on_rejection(bad):
    session = Mock()
    responses = []
    for value in (100, bad):
        response = Mock()
        response.json.return_value = {'em:0': {'total_act_power': value}}
        responses.append(response)
    session.get.side_effect = responses
    sampler = LiveShellySampler(lambda: {'SHELLY_IP': 'fixture.invalid'}, session=session)
    sampler._stop = Mock()
    sampler._stop.is_set.side_effect = [False, False, True]
    with patch('live_shelly_sampler.time.time', return_value=WALL):
        sampler._run()
    reading = sampler.snapshot()
    assert reading.last_power_w == 100. and reading.last_received_epoch == WALL
    assert reading.last_error == 'GridPowerRejected'
    assert session.get.call_count == 2


@pytest.mark.parametrize('bad', [True, float('nan'), float('inf'), 10**400])
def test_live_projection_rejects_bad_sma_value_without_control_mutation(bad):
    state = ControllerState()
    meter = SimpleNamespace(snapshot=lambda: SimpleNamespace(last_power_w=bad,last_received_epoch=time.time()))
    cfg = {'GRID_METER_SOURCE':'sma_energy_meter_udp'}
    result = build_live_status(cfg, state, sma_energy_meter_client=meter)['grid']
    assert result['power_w'] is None and not result['valid'] and not result['fresh']
    assert not state.power_history and state.grid_power_sample_monotonic is None
    json.dumps(result, allow_nan=False)


def test_live_missing_controller_sample_is_not_valid_zero():
    result = build_live_status({}, ControllerState())['grid']
    assert result['power_w'] is None and result['last_value_w'] is None and not result['valid']
