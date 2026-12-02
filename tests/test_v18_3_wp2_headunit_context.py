# SPDX-License-Identifier: AGPL-3.0-or-later
"""CP75: selected headunit observations must not outlive their context."""
import time
from types import SimpleNamespace
from unittest.mock import patch

from tests.test_v18_3_wp2_mqtt_live_admission import bridge_for, send
from tests.test_v18_3_wp2_http_identity import make_snapshot


def test_http_generation_change_discards_selected_soc_and_ac():
    c, s, cfg, _ = make_snapshot('HEADUNIT-1')
    assert c.update_zendure_telemetry_from_local_api_snapshot(cfg)
    assert s.battery_soc == 66 and s.last_zendure_power_update_epoch is not None
    c.zendure_api_worker.update_config(dict(cfg, ZENDURE_LOCAL_IP='192.0.2.99'))
    c.update_zendure_telemetry_from_local_api_snapshot(cfg)
    assert s.battery_soc is None and s.local_api_soc is None
    assert s.last_soc_update_epoch is None
    assert s.last_zendure_power_update_epoch is None
    assert s.zendure_power_observation_signed_w is None
    assert not s.actual_zendure_power_valid
    assert not c.soc_is_fresh(cfg)


def test_rejected_http_context_preserves_independent_mqtt_soc_and_ac():
    c, s, cfg, _ = make_snapshot('HEADUNIT-1')
    assert c.update_zendure_telemetry_from_local_api_snapshot(cfg)
    b, _, _ = bridge_for(s, cfg)
    now = time.time()
    for key, value in [('battery_soc', 71), ('grid_input_power', 0), ('output_home_power', 320)]:
        send(b, key, value, at=now)
    with patch('state.time.monotonic', return_value=now):
        s.bind_command_readback_context(cfg['DEVICE_ID'], c.zendure_api_worker.config_generation, reject_http=True)
    assert s.battery_soc == 71 and s.mqtt_battery_soc == 71
    assert s.local_api_soc is None
    assert s.actual_zendure_grid_input_update_epoch == now
    assert s.actual_zendure_output_home_update_epoch == now
    assert s.zendure_power_observation_signed_w == -320
    assert s.last_zendure_power_update_epoch == now


def test_reconnect_invalidates_mqtt_soc_and_requires_new_ac_pair():
    b,s,_ = bridge_for()
    now = time.time()
    for key, value in [('battery_soc', 50), ('grid_input_power', 0), ('output_home_power', 0)]:
        send(b,key,value,at=now)
    s.mark_zendure_mqtt_connect(now+1)
    assert s.battery_soc is None and s.last_mqtt_soc_update_epoch is None
    assert s.zendure_power_observation_direction == 'UNKNOWN'
    assert s.zendure_power_observation_updated_epoch is None
    send(b,'solar_input_power', 300, at=now+2)
    send(b,'grid_input_power', 0, at=now+3)
    assert s.last_zendure_power_update_epoch is None
    assert s.zendure_power_observation_signed_w is None
    send(b,'output_home_power', 0, retained=True, at=now+4)
    assert s.zendure_power_observation_signed_w is None
    send(b,'output_home_power', 0, at=now+5)
    assert s.zendure_power_observation_direction == 'NEUTRAL'
    assert s.last_zendure_power_update_epoch == now+5


def test_reconnect_preserves_http_owned_headunit_values():
    c,s,cfg,_ = make_snapshot('HEADUNIT-1')
    assert c.update_zendure_telemetry_from_local_api_snapshot(cfg)
    before = (s.battery_soc,s.last_soc_update_epoch,s.last_zendure_power_update_epoch,s.actual_zendure_system_signed_power)
    s.mark_zendure_mqtt_connect()
    assert (s.battery_soc,s.last_soc_update_epoch,s.last_zendure_power_update_epoch,s.actual_zendure_system_signed_power) == before


def test_device_switch_and_switch_back_do_not_reuse_selected_values():
    b,s,cfg = bridge_for()
    now = time.time()
    for key,value in [('battery_soc',50),('grid_input_power',200),('output_home_power',0)]:
        send(b,key,value,at=now)
    cfg['DEVICE_ID'] = 'HEADUNIT-2'
    send(b,'battery_soc',61,at=now+1)
    assert s.battery_soc == 61
    assert s.actual_zendure_grid_input_update_epoch is None
    cfg['DEVICE_ID'] = 'HEADUNIT-1'
    send(b,'solar_input_power',10,at=now+2)
    assert s.battery_soc is None and s.last_zendure_power_update_epoch is None
    s.update_zendure_mqtt_status(cfg,now=now+2)
    assert not s.zendure_mqtt_live_confirmed


def test_old_callback_config_is_rejected():
    b,s,cfg = bridge_for()
    topic = b.topics()['battery_soc']
    with patch.object(b,'config_getter',side_effect=[dict(cfg),dict(cfg,DEVICE_ID='HEADUNIT-2')]):
        b.on_message(None,None,SimpleNamespace(topic=topic,payload=b'42',retain=False))
    assert s.battery_soc is None
    assert topic not in s.zendure_mqtt_topics


def test_partial_invalidation_does_not_recover_on_stale_companion():
    b,s,_=bridge_for()
    now=time.time()
    send(b,'grid_input_power',0,at=now-30)
    with patch('state.time.monotonic',return_value=now-30):
        s.update_zendure_headunit_power('Lokale API', output_home=0,update_epoch=now-30,received_monotonic=now-30)
    with patch('state.time.monotonic',return_value=now):
        s.bind_command_readback_context('HEADUNIT-1',1,reject_http=True)
    # HTTP direction was invalidated; the surviving MQTT direction is stale.
    send(b,'output_home_power',0,at=now)
    assert s.zendure_power_observation_signed_w is None
    assert s.last_zendure_power_update_epoch is None
    send(b,'grid_input_power',0,at=now+1)
    assert s.zendure_power_observation_direction=='NEUTRAL'
