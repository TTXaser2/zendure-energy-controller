# SPDX-License-Identifier: AGPL-3.0-or-later
"""CP74: retained transport evidence must not become an active observation."""
from types import SimpleNamespace
from unittest.mock import patch
import pytest
from tests.test_v18_3_wp2_http_identity import make_snapshot
from tests.test_v12_11_2_rc18_async_local_api import NoopLogger
from mqtt_bridge import MqttBridge
from state import ControllerState


def bridge_for(state=None, cfg=None):
    state = ControllerState() if state is None else state
    cfg = {'DEVICE_ID': 'HEADUNIT-1'} if cfg is None else cfg
    return MqttBridge(state, lambda: cfg, NoopLogger()), state, cfg


def send(b, key, value, retained=False, at=100):
    with patch('mqtt_bridge.time.time', return_value=at), patch('mqtt_bridge.time.monotonic', return_value=at):
        b.on_message(None, None, SimpleNamespace(topic=b.topics()[key], payload=str(value).encode(), retain=retained))


def test_retained_soc_cannot_displace_http_selected_value_or_fallback():
    c, s, cfg, _ = make_snapshot('HEADUNIT-1')
    assert c.update_zendure_telemetry_from_local_api_snapshot(cfg)
    b, _, _ = bridge_for(s, cfg)
    before = (s.battery_soc, s.last_soc_update_epoch, s.last_mqtt_soc_update_epoch,
              s.zendure_telemetry_source, s.zendure_local_api_fallback_active)
    send(b, 'battery_soc', 12, True)
    assert (s.battery_soc, s.last_soc_update_epoch, s.last_mqtt_soc_update_epoch,
            s.zendure_telemetry_source, s.zendure_local_api_fallback_active) == before
    assert s.zendure_mqtt_topics[b.topics()['battery_soc']]['retain_flag']


@pytest.mark.parametrize('key', ['pack_input_power', 'output_home_power', 'grid_input_power',
                                 'output_pack_power', 'grid_off_power', 'solar_input_power', 'hyper_tmp'])
def test_retained_headunit_does_not_call_active_consumers(key):
    b,s,_=bridge_for()
    with patch.object(s,'update_zendure_headunit_power',wraps=s.update_zendure_headunit_power) as p, \
         patch.object(s,'update_zendure_temperature',wraps=s.update_zendure_temperature) as t:
        send(b,key,55,True)
        p.assert_not_called(); t.assert_not_called()
    assert s.last_zendure_power_update_epoch is None


@pytest.mark.parametrize('suffix', ['power','socLevel','maxTemp','state'])
def test_retained_pack_does_not_call_active_consumers(suffix):
    b,s,_=bridge_for()
    with patch.object(s,'update_zendure_battery_metrics',wraps=s.update_zendure_battery_metrics) as p, \
         patch.object(s,'update_zendure_temperature',wraps=s.update_zendure_temperature) as t:
        b.on_message(None,None,SimpleNamespace(topic='Zendure/sensor/SYNTHETIC-PACK/'+suffix,payload=b'50',retain=True))
        p.assert_not_called(); t.assert_not_called()


def test_same_payload_live_refreshes_but_retained_does_not():
    b,s,cfg=bridge_for(); cfg['ZENDURE_MQTT_CRITICAL_GROUP_STALE_SECONDS']=60
    s.mark_zendure_mqtt_connect(90, now_monotonic=90)
    for k,v in [('battery_soc',50),('grid_input_power',0),('output_home_power',0)]: send(b,k,v,at=100)
    for k,v in [('battery_soc',50),('grid_input_power',0),('output_home_power',0)]: send(b,k,v,True,at=165)
    s.update_zendure_mqtt_status(cfg,now=166, now_monotonic=166)
    assert s.zendure_mqtt_overall_status!='ZENDURE_MQTT_OK'
    assert not s.zendure_mqtt_live_confirmed
    assert s.last_mqtt_soc_update_epoch==100
    for k,v in [('battery_soc',50),('grid_input_power',0),('output_home_power',0)]: send(b,k,v,at=167)
    s.update_zendure_mqtt_status(cfg,now=168, now_monotonic=168)
    assert s.zendure_mqtt_overall_status=='ZENDURE_MQTT_OK'
    assert s.last_mqtt_soc_update_epoch==167
    info=s.zendure_mqtt_topics[b.topics()['battery_soc']]
    assert info['last_payload_changed_at']==100 and info['last_live_received_at']==167


def test_reconnect_retained_cannot_recreate_live_group():
    b,s,cfg=bridge_for(); s.mark_zendure_mqtt_connect(90, now_monotonic=90)
    for k,v in [('battery_soc',50),('grid_input_power',0),('output_home_power',0)]: send(b,k,v,at=100)
    s.mark_zendure_mqtt_connect(101, now_monotonic=101)
    for k,v in [('battery_soc',50),('grid_input_power',0),('output_home_power',0)]: send(b,k,v,True,at=102)
    s.update_zendure_mqtt_status(cfg,now=103, now_monotonic=103)
    assert s.zendure_mqtt_overall_status=='ZENDURE_MQTT_RETAINED_ONLY'
    assert not s.zendure_mqtt_live_confirmed


@pytest.mark.parametrize('key,good,bad,cache', [('smart_mode_state','ON','1.2','smart_mode'),
    ('ac_mode_state','Input mode','1.9','ac_mode'),('input_limit_state','500','500.9','input_limit'),
    ('output_limit_state','0','-1','output_limit')])
def test_invalid_live_command_invalidates_only_own_selected_value_and_cache(key,good,bad,cache):
    b,s,_=bridge_for(); send(b,key,good)
    cache_topic=b.topics()[cache]
    assert cache_topic in b.last_device_readback_values
    send(b,key,bad,at=101)
    assert cache_topic not in b.last_device_readback_values
    assert cache_topic not in b.last_device_readback_epoch_by_topic
    assert not s.zendure_command_state_snapshot(now=101)['complete']
    if key=='smart_mode_state': assert not s.zendure_command_state_snapshot(now=101)['flash_protection_active']


def test_retained_command_does_not_replace_live_cache_or_selected_state():
    b,s,_=bridge_for(); send(b,'smart_mode_state','ON',at=100)
    send(b,'smart_mode_state','OFF',True,at=101)
    assert s.zendure_command_smart_mode==1
    assert s.zendure_command_smart_mode_updated_epoch==100
    assert b.last_device_readback_values[b.topics()['smart_mode']]=='ON'
    assert b.last_device_readback_epoch_by_topic[b.topics()['smart_mode']]==100
    assert s._command_readback_evidence.snapshot(102,30)['properties']['smartMode']['sources']['MQTT']['value']==1


def test_invalid_mqtt_does_not_erase_http_owned_command():
    c,s,cfg,_=make_snapshot('HEADUNIT-1'); assert c.update_zendure_telemetry_from_local_api_snapshot(cfg)
    b,_,_=bridge_for(s,cfg); old=s.zendure_command_smart_mode_updated_epoch
    send(b,'smart_mode_state','1.2')
    assert s.zendure_command_smart_mode==1 and s.zendure_command_smart_mode_updated_epoch==old


def test_reconnect_bridge_cache_cleared_without_touching_publish_history():
    b,s,_=bridge_for(); send(b,'smart_mode_state','ON')
    topic=b.topics()['smart_mode']; b.last_published_values[topic]='ON'
    b.on_disconnect(None,None)
    assert not b.last_device_readback_values and not b.last_device_readback_epoch_by_topic
    assert b.last_published_values[topic]=='ON'
