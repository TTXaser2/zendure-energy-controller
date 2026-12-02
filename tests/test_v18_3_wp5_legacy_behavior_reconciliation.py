# SPDX-License-Identifier: AGPL-3.0-or-later
"""Preserve historical timing/data-age contracts with current observation clocks.
No hardware access, no claims of physical response or release authorization.
"""
from unittest.mock import patch

from tests.test_v12_10_rc9_rest_surplus import cfg_rc9, make
from tests.test_v18_3_wp2_mqtt_diagnostic_clock import ready, status, send, CFG
from state import ControllerState


def test_harvest_30_second_confirmation_with_cycle_stable_monotonic_clock():
    cfg = cfg_rc9()
    controller, state, mqtt = make(cfg)
    # A fake clock remains constant for all readers within a cycle. Unlike a
    # ten-value side_effect list, it cannot expire when additional diagnostics
    # read the clock. Keep original expected charge and time boundary intact.
    for i in range(10):
        with patch('controller_logic.time.monotonic', return_value=100 + 3*i):
            controller.run_once(cfg)
        if i < 9:
            assert not state.rest_surplus_harvest_active
            assert state.last_input_power == 0
            assert state.rest_surplus_entry_progress_s == 3*(i+1)
            assert not any(c[0]=='input' and c[1]>0 for c in mqtt.commands)
    assert state.rest_surplus_harvest_active
    assert state.rest_surplus_entry_progress_s == 30
    assert state.last_input_power == 100
    assert 'REST_SURPLUS_HARVEST' in state.active_limiters
    assert 'Restüberschuss-Ernte' in state.control_reason
    assert ('input', 100, False) in mqtt.commands


def test_zero_age_is_fresh_only_for_complete_device_bound_groups():
    s = ready()
    g, result = status(s, 100, 1_000_000)
    assert result == 'ZENDURE_MQTT_OK'
    assert s.zendure_mqtt_stale_critical_groups == ''
    assert s.zendure_mqtt_critical_data_age_s == 0
    assert g['headunit_power']['required_fresh_count'] == 2
    assert g['headunit_power']['age_s'] == 0
    # The legacy fixture contained only one AC direction, no configured
    # device identity and no admitted monotonic receipt. That must not prove
    # current power even at an apparent zero age.
    incomplete = ControllerState()
    incomplete.mark_zendure_mqtt_connect(999990, now_monotonic=90)
    send(incomplete, 'electricLevel', 50, 100, 1_000_000)
    send(incomplete, 'outputHomePower', 0, 100, 1_000_000)
    groups, incomplete_status = status(incomplete, 100, 1_000_000)
    assert incomplete_status != 'ZENDURE_MQTT_OK'
    assert not groups['headunit_power']['required_complete']
    with patch('state.time.monotonic', return_value=100):
        s.update_zendure_mqtt_status({k:v for k,v in CFG.items() if k!='DEVICE_ID'})
        assert s.zendure_mqtt_overall_status != 'ZENDURE_MQTT_OK'
