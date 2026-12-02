# SPDX-License-Identifier: AGPL-3.0-or-later
"""CP82: AC consumers use original receipt age, not wall-clock age."""
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from tests.test_v18_3_wp2_ac_clock import send, WALL, MONO
from tests.test_v18_3_wp2_mqtt_live_admission import bridge_for
from tests.test_battery_care_grid_observation import source
from tests import test_battery_care_grid_shadow_runtime as care_grid_runtime
from tests.test_battery_care_discharge_floor import care_cfg
from tests.test_operation_priority import make_controller, fresh_state, OkShelly
from battery_care_grid_observation import observe_grid_policy
from controller_logic import ZendureController


@pytest.mark.parametrize('jump', [-86400, 86400])
@pytest.mark.parametrize('age,valid', [(15., True), (15.001, False)])
def test_fast_capture_uses_oldest_ac_receipt(jump, age, valid):
    bridge, state, _ = bridge_for()
    send(bridge, 'grid_input_power', 0)
    send(bridge, 'output_home_power', 0, mono=MONO+1)
    with patch('state.time.time', return_value=WALL+jump), patch('state.time.monotonic', return_value=MONO+age):
        assert ZendureController._fast_capture_zendure_power_fresh(SimpleNamespace(state=state)) is valid


@pytest.mark.parametrize('stamp,valid', [(85., True), (84.999, False), (101., False), (None, False), (float('nan'), False)])
def test_care_grid_adapter_requires_valid_monotonic_ac_receipt(stamp, valid):
    obs = observe_grid_policy(source(now_epoch=86401., grid_epoch=86400., soc_epoch=86400.,
        monotonic_s=100., device_power_epoch=1., device_power_received_monotonic=stamp,
        device_power_live_admitted=True))
    assert obs.zendure_power_fresh is valid
    assert obs.safety_ready is valid


@pytest.mark.parametrize('age,valid', [(15., True), (15.001, False)])
def test_actual_care_grid_adapter_receives_live_ac_clock(age, valid, tmp_path):
    cfg = care_cfg(OPERATIONAL_EVENTS_DB_PATH=str(tmp_path / "events.sqlite3"))
    ctrl, state, mqtt, cfg = care_grid_runtime.CareGridShadowRuntime().make(cfg=cfg)
    bridge, _, _ = bridge_for(state)
    send(bridge, 'grid_input_power', 0)
    send(bridge, 'output_home_power', 0, mono=MONO+1)
    now = WALL+86400
    with state.lock:
        state.grid_power_sample_epoch = now
        state.last_soc_update_epoch = now
    with patch('state.time.time', return_value=now), patch('state.time.monotonic', return_value=MONO+age), \
            patch('controller_logic.observe_grid_policy', wraps=observe_grid_policy) as observe:
        ctrl._battery_care_grid_shadow_step(cfg)
        i = observe.call_args.args[0]
        assert i.device_power_live_admitted
        assert observe_grid_policy(i).zendure_power_fresh is valid
        assert mqtt.commands == []


@pytest.mark.parametrize('age,valid', [(15., True), (15.001, False)])
def test_actual_care_pv_shadow_uses_live_receipt(age, valid):
    cfg = care_cfg()
    ctrl, state, mqtt, _ = make_controller(cfg, state=fresh_state(20), shelly=OkShelly(0))
    bridge, _, _ = bridge_for(state)
    send(bridge, 'grid_input_power', 0)
    send(bridge, 'output_home_power', 0, mono=MONO+1)
    now = WALL+86400
    with state.lock:
        state.battery_soc = 20
        state.grid_power_valid = True
        state.grid_power_sample_epoch = now
        state.raw_grid_power = -500
    from controller_logic import allocate_care_pv
    with patch('state.time.time', return_value=now), patch('state.time.monotonic', return_value=MONO+age), \
            patch.object(ctrl, '_battery_care_reserve_soc', return_value=40), \
            patch.object(ctrl, '_fast_capture_command_ready', return_value=(True, '')), \
            patch('controller_logic.allocate_care_pv', wraps=allocate_care_pv) as allocate:
        ctrl._battery_care_pv_shadow_step(cfg)
        assert allocate.call_args.args[0].zendure_fresh is valid
        assert mqtt.commands == []


@pytest.mark.parametrize('age,valid', [(15., True), (15.001, False)])
def test_harvest_rejects_old_ac_pair_despite_epoch_correlation(age, valid):
    bridge, state, cfg = bridge_for()
    send(bridge, 'grid_input_power', 300)
    send(bridge, 'output_home_power', 0, mono=MONO+1)
    with state.lock:
        state.grid_power_valid = True
        state.last_shelly_update_epoch = WALL
    # Wall-clock readings correlate but elapsed monotonic age governs AC.
    with patch('state.time.time', return_value=WALL), patch('state.time.monotonic', return_value=MONO+age):
        ref = ZendureController._harvest_physical_reference(SimpleNamespace(state=state), cfg, WALL)
        assert ref['valid'] is valid
        if valid:
            assert ref['charge_w'] == 300
            assert ref['age_s'] == age
