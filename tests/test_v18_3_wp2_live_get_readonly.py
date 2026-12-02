# SPDX-License-Identifier: AGPL-3.0-or-later
"""Live status GET rejects mismatched bindings but never owns invalidation."""
from copy import deepcopy
from unittest.mock import patch
import pytest
from live_status import build_live_status
from tests.test_v18_3_wp2_primary_mqtt_properties import setup, send
from tests.test_operation_priority import make_controller


def primary_state(state):
    """Compare exact selected observations, trust and control-use flags."""
    with state.lock:
        return deepcopy({k: v for k,v in vars(state).items()
                         if k.startswith(('primary_storage_', 'second_battery_', 'sma_battery_',
                                          'last_sma_battery_', '_primary_mqtt_', 'evcc_data_'))})


def assert_hidden(view):
    assert not view['source_matches_config']
    assert not view['fresh'] and not view['soc_fresh'] and not view['valid']
    for key in ('power_w','last_value_w','soc_percent','age_s','soc_age_s'):
        assert view[key] is None, key


@pytest.mark.parametrize('change', [
    {'SECOND_BATTERY_EVCC_BASE_TOPIC': 'synthetic/reconfigured'},
    {'MQTT_BROKER': 'synthetic-broker'},
    {'SECOND_BATTERY_DISCHARGE_SIGN': -1},
    {'SECOND_BATTERY_POWER_UNIT': 'kW'},
    {'SECOND_BATTERY_INTEGRATION_ENABLED': False},
    {'SECOND_BATTERY_SOURCE_PROFILE': 'modbus_template'},
])
def test_context_mismatch_is_fail_closed_without_state_mutation(change):
    b,s,cfg=setup(); send(b,'second_battery_power',500,at=100); send(b,'second_battery_soc',80,at=101)
    changed=dict(cfg,**change)
    before=primary_state(s)
    with patch('state.time.monotonic',return_value=102), \
         patch.object(s,'sync_primary_mqtt_context', wraps=s.sync_primary_mqtt_context) as sync:
        for _ in range(3):
            assert_hidden(build_live_status(changed,s)['primary'])
            assert primary_state(s)==before
        current=build_live_status(cfg,s)['primary']
        assert current['source_matches_config'] and current['fresh'] and current['soc_fresh']
        assert current['soc_percent']==80
        sync.assert_not_called()
    assert primary_state(s)==before


def test_delayed_get_cannot_roll_back_new_producer_binding():
    b,s,cfg=setup(); send(b,'second_battery_power',500,at=100); send(b,'second_battery_soc',80,at=101)
    old=dict(cfg); cfg['SECOND_BATTERY_EVCC_BASE_TOPIC']='synthetic/new'
    send(b,'second_battery_power',700,at=105); send(b,'second_battery_soc',55,at=106)
    before=primary_state(s)
    with patch('state.time.monotonic',return_value=107):
        assert_hidden(build_live_status(old,s)['primary'])
        current=build_live_status(cfg,s)['primary']
        assert current['fresh'] and current['soc_fresh'] and current['soc_percent']==55
        assert primary_state(s)==before


def test_control_invalidation_does_not_depend_on_get():
    b,s,cfg=setup(); send(b,'second_battery_power',500,at=100); send(b,'second_battery_soc',80,at=101)
    controller,s,_,_=make_controller(cfg,state=s)
    cfg['SECOND_BATTERY_EVCC_BASE_TOPIC']='synthetic/changed'
    with patch('state.time.monotonic',return_value=102):
        assert not controller.second_battery_data_is_fresh(cfg)
        assert not s._primary_mqtt_receipts and s.sma_battery_soc is None
        assert not s.second_battery_data_valid
    send(b,'second_battery_soc',40,at=103)
    with patch('state.time.monotonic',return_value=104):
        view=build_live_status(cfg,s)['primary']
        assert not view['fresh'] and view['soc_fresh'] and view['soc_percent']==40
