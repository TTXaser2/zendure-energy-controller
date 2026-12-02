# SPDX-License-Identifier: AGPL-3.0-or-later
from types import SimpleNamespace
from unittest.mock import patch
import pytest
from tests.test_v12_11_2_rc18_async_local_api import NoopLogger
from mqtt_bridge import MqttBridge
from state import ControllerState
from manufacturer_soc_status import classify_payload


def setup():
    cfg={'DEVICE_ID':'HEADUNIT-1','MQTT_BROKER':'test-broker','MQTT_PORT':1883,
         'ZENDURE_LOCAL_API_USE_FOR_TELEMETRY':False, 'ZENDURE_MQTT_CRITICAL_GROUP_STALE_SECONDS':60}
    state=ControllerState();bridge=MqttBridge(state,lambda:cfg,NoopLogger())
    with patch('mqtt_bridge.time.monotonic',return_value=90),patch('mqtt_bridge.time.time',return_value=90):
        bridge.on_connect(bridge.client,None,None,0)
    return bridge,state,cfg


def send(b,value=b'idle',t=100,retain=False,topic=None):
    with patch('mqtt_bridge.time.monotonic',return_value=t),patch('mqtt_bridge.time.time',return_value=t):
        b.on_message(b.client,None,SimpleNamespace(topic=topic or b.topics()['manufacturer_soc_status'],payload=value,retain=retain))


def test_regular_subscription_without_diagnostic_or_http_and_no_control_receipt():
    b,s,cfg=setup()
    with patch.object(b.client,'subscribe') as subscribe,patch.object(b.client,'publish') as publish:
        b.refresh_subscriptions(); subscribe.assert_any_call('Zendure/sensor/HEADUNIT-1/socStatus')
        before=(s.last_mqtt_zendure_sensor_update_epoch,s.zendure_mqtt_last_live_epoch_s,s.battery_soc,s.mqtt_commands_sent)
        send(b); publish.assert_not_called()
    r=s.manufacturer_soc_status_snapshot(101)
    assert r['status']=='UNKNOWN' and r['validity']=='UNMAPPED' and r['source']=='MQTT'
    assert r['raw']=='idle' and r['fresh'] and r['age_s']==1 and r['payload_evidence']=='FIELD_TOKEN_REPORTED_20261112'
    assert r['mapping_provenance']=='NO_VERIFIED_DEVICE_FIRMWARE_MAPPING'
    assert (s.last_mqtt_zendure_sensor_update_epoch,s.zendure_mqtt_last_live_epoch_s,s.battery_soc,s.mqtt_commands_sent)==before
    assert not s.zendure_mqtt_topics
    assert not s.zendure_mqtt_live_confirmed


def test_repeats_distinct_freshness_not_change_and_wall_clock_independent():
    b,s,cfg=setup();send(b,t=100);send(b,t=100,value=b'1');send(b,t=99,value=b'1')
    assert s.manufacturer_soc_status_snapshot(101)['raw']=='idle'
    send(b,t=106);r=s.manufacturer_soc_status_snapshot(107)
    assert r['observed_at_epoch_s']==106 and r['changed_at_epoch_s']==100
    assert s.manufacturer_soc_status_snapshot(166)['fresh']
    r=s.manufacturer_soc_status_snapshot(166.001);assert not r['fresh'] and r['status']=='UNKNOWN' and r['validity']=='STALE'
    assert s.manufacturer_soc_status_snapshot(105)['validity']=='STALE'


def test_retained_and_wrong_identity_cannot_establish_or_overwrite_live_state():
    b,s,cfg=setup();send(b,retain=True);r=s.manufacturer_soc_status_snapshot(101)
    assert r['validity']=='RETAINED_ONLY' and not r['fresh'] and r['raw'] is None
    send(b,t=102,topic='Zendure/sensor/OTHER/socStatus');assert s.manufacturer_soc_status_snapshot(103)['validity']=='RETAINED_ONLY'
    send(b,t=104);send(b,b'1',t=105,retain=True);assert s.manufacturer_soc_status_snapshot(106)['raw']=='idle'
    with patch('mqtt_bridge.time.monotonic',return_value=110):b.on_disconnect(b.client,None)
    assert s.manufacturer_soc_status_snapshot(111)['validity']=='DISCONNECTED'
    with patch('mqtt_bridge.time.monotonic',return_value=112):b.on_connect(b.client,None,None,0)
    send(b,retain=True,t=113);assert s.manufacturer_soc_status_snapshot(114)['validity']=='RETAINED_ONLY'


def test_identity_broker_and_timeout_reconfiguration():
    b,s,cfg=setup();send(b);cfg['DEVICE_ID']='HEADUNIT-2';s.update_zendure_mqtt_status(cfg,now_monotonic=101)
    assert s.manufacturer_soc_status_snapshot(101)['raw'] is None
    cfg['DEVICE_ID']='HEADUNIT-1';b.refresh_subscriptions();assert s.manufacturer_soc_status_snapshot(102)['raw'] is None
    send(b,t=103);assert s.manufacturer_soc_status_snapshot(104)['raw']=='idle'
    cfg['ZENDURE_MQTT_CRITICAL_GROUP_STALE_SECONDS']=10;s.update_zendure_mqtt_status(cfg,now_monotonic=114)
    assert s.manufacturer_soc_status_snapshot(114)['validity']=='STALE'
    cfg['MQTT_BROKER']='other-broker';b.refresh_subscriptions();assert s.manufacturer_soc_status_snapshot(115)['raw'] is None
    send(b,t=116);assert s.manufacturer_soc_status_snapshot(117)['raw'] is None


@pytest.mark.parametrize('value,raw,quality',[(b'idle','idle','UNMAPPED'),(b'0','0','UNMAPPED'),(b'1','1','UNMAPPED'),(b'active',None,'UNMAPPED'),(b'password=secret',None,'INVALID'),(b'{"token":"secret"}',None,'INVALID'),(b'\xff',None,'INVALID'),(b'x'*33,None,'INVALID'),(b'',None,'INVALID')])
def test_payloads_fail_closed_and_bounded(value,raw,quality):
    b,s,cfg=setup();send(b,t=100);send(b,value,t=101);r=s.manufacturer_soc_status_snapshot(102)
    assert r['status']=='UNKNOWN' and r['raw']==raw and r['validity']==quality and r['fresh']
    assert r['raw_redacted']==(raw is None)


def test_optional_diagnostic_tap_redacts_manufacturer_payload():
    b,s,cfg=setup();cfg.update(MQTT_TOPIC_DIAGNOSTIC_ENABLED=True,MQTT_TOPIC_DIAGNOSTIC_FILTER='Zendure/#')
    send(b,b'password=secret')
    assert list(s.mqtt_topic_diagnostics)[-1]['payload']=='[redacted socStatus]'
    assert s.manufacturer_soc_status_snapshot(101)['raw'] is None


def test_explicit_legacy_primary_mapping_keeps_original_parser_input():
    b,s,cfg=setup();cfg.update(SECOND_BATTERY_INTEGRATION_ENABLED=True,SECOND_BATTERY_SOURCE_PROFILE='custom',
        SECOND_BATTERY_POWER_TOPIC=b.topics()['manufacturer_soc_status'],SECOND_BATTERY_POWER_PAYLOAD_TYPE='json',
        SECOND_BATTERY_POWER_JSON_PATH='power')
    b.refresh_subscriptions()
    with patch.object(b,'_apply_primary_mqtt') as apply:
        send(b,b'{"power":1245}',t=100)
        assert apply.call_args.args[0]=={'power':1245.0}
    assert s.manufacturer_soc_status_snapshot(101)['validity']=='INVALID'
