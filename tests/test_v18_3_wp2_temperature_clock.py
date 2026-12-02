# SPDX-License-Identifier: AGPL-3.0-or-later
"""Temperature age uses actual receipt time, never the wall clock."""
import json
from unittest.mock import patch

import pytest
from state import ControllerState
from tests.test_v18_3_wp2_http_identity import make_snapshot


def observe(s, source, wall, mono, value):
    s.update_zendure_battery_metrics(source, [{'pack_sn':'PACK-1','temperature_c':value}],
                                     wall, received_monotonic=mono)


@pytest.mark.parametrize('wall_jump', [-86400, 86400])
@pytest.mark.parametrize('age,expected', [(119.9,40), (120,40), (120.001,None)])
def test_wall_jump_does_not_control_temperature_age(wall_jump, age, expected):
    s = ControllerState()
    with patch('state.time.monotonic', return_value=1000):
        observe(s, 'MQTT', 1700000000, 1000, 40)
    with patch('state.time.monotonic', return_value=1000+age), patch('state.time.time', return_value=1700000000+wall_jump):
        snap=s.snapshot()
    assert snap['current_battery_temperature_c']==expected
    assert snap['highest_battery_temperature_c']==40
    assert len(snap['zendure_pack_temperatures']) == int(expected is not None)
    assert 'received_monotonic' not in json.dumps(snap['zendure_battery_details'])


def test_periodic_fallback_and_expiry_without_messages():
    s=ControllerState()
    with patch('state.time.monotonic',return_value=1000):
        observe(s,'MQTT',1700000000,990,40)
        observe(s,'Lokale API',1700000001,1000,30)
    with patch('state.time.monotonic',return_value=1111):
        s.update_data_validity_model({})
        assert s.current_battery_temperature_c==30
        assert s.zendure_pack_temperatures[0]['source']=='Lokale API'
    with patch('state.time.monotonic_ns',return_value=1121000000000):
        s.record_graph_point(10)
    row=s.graph_history[-1]
    assert row['battery_temperature_c'] is None
    assert json.loads(row['zendure_pack_data_json'])[0]['temperature_c'] is None
    assert s.highest_battery_temperature_c==40


@pytest.mark.parametrize('bad',[None,float('nan'),float('inf'),1001,999])
def test_invalid_or_older_receipt_does_not_replace_current(bad):
    s=ControllerState()
    with patch('state.time.monotonic',return_value=1000):
        observe(s,'MQTT',1700000000,1000,40)
        observe(s,'MQTT',1700000001,bad,70)
        assert s.snapshot()['current_battery_temperature_c']==40


def test_http_snapshot_apply_keeps_original_receipt():
    c,s,cfg,_=make_snapshot('HEADUNIT-1')
    snapshot=c.zendure_api_worker.latest_snapshot()
    mono=snapshot.last_success_monotonic
    with patch.object(s,'update_zendure_battery_metrics', wraps=s.update_zendure_battery_metrics) as apply:
        assert c.update_zendure_telemetry_from_local_api_snapshot(cfg)
    assert apply.call_args.kwargs['received_monotonic']==mono
    assert s.current_battery_temperature_c is not None
    with patch('state.time.monotonic', return_value=mono+120.001):
        assert s.snapshot()['current_battery_temperature_c'] is None


def test_context_invalidation_removes_private_receipt():
    s=ControllerState(); s.bind_command_readback_context('HEADUNIT-1')
    with patch('state.time.monotonic',return_value=1000):
        observe(s,'MQTT',1700000000,1000,40)
        s.mark_zendure_mqtt_disconnect()
    assert not s._pack_temperature_received_monotonic
    assert s.current_battery_temperature_c is None
