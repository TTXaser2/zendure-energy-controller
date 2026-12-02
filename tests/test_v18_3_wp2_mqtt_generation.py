# SPDX-License-Identifier: AGPL-3.0-or-later
"""CP92: MQTT ingress generation and active-consumer receipt fence."""
import threading
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from unittest.mock import patch
import pytest
from tests.test_v18_3_wp2_mqtt_live_admission import bridge_for,send
from tests.test_v18_3_wp2_primary_mqtt_properties import setup


def message(b,key,payload,client=None):
    b.on_message(b.client if client is None else client,None,
        SimpleNamespace(topic=b.topics()[key],payload=str(payload).encode(),retain=False))


def connect(b):
    b.on_connect(b.client,None,None,0)


def test_real_callback_requires_successful_own_connection():
    import paho.mqtt.client as mqtt
    b,s,cfg=bridge_for()
    assert isinstance(b.client, mqtt.Client)
    assert b.client.callback_api_version == mqtt.CallbackAPIVersion.VERSION2
    assert b.client.on_connect == b.on_connect
    assert b.client.on_message == b.on_message
    assert b.client.on_disconnect == b.on_disconnect
    def receipt(value, client=None):
        msg = mqtt.MQTTMessage(topic=b.topics()['battery_soc'].encode())
        msg.payload = str(value).encode()
        msg.retain = False
        b.client.on_message(b.client if client is None else client, None, msg)
    receipt(50)
    assert s.battery_soc is None
    flags = mqtt.ConnectFlags(session_present=False)
    b.client.on_connect(b.client,None,flags,mqtt.ReasonCode(mqtt.PacketTypes.CONNACK,'Not authorized'),None)
    receipt(50)
    assert s.battery_soc is None and not s.mqtt_connected
    # Synthetic callback invocation with genuine Paho types, no socket/broker.
    b.client.on_connect(b.client,None,flags,mqtt.ReasonCode(mqtt.PacketTypes.CONNACK,'Success'),None)
    assert s.mqtt_connected
    receipt(51)
    assert s.battery_soc==51
    foreign=mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    receipt(52,foreign)
    disconnect_flags = mqtt.DisconnectFlags(is_disconnect_packet_from_server=False)
    code = mqtt.ReasonCode(mqtt.PacketTypes.DISCONNECT,'Normal disconnection')
    b.client.on_disconnect(foreign,None,disconnect_flags,code,None)
    assert s.battery_soc==51 and s.mqtt_connected
    b.client.on_disconnect(b.client,None,disconnect_flags,code,None)
    receipt(53)
    assert s.battery_soc is None and not s.mqtt_connected


def test_disconnected_real_paho_publish_cannot_advance_command_history():
    import paho.mqtt.client as mqtt
    b,s,_=bridge_for()
    assert isinstance(b.client,mqtt.Client) and not b.client.is_connected()
    assert b.set_output_limit(200,force=True) is False
    assert not b.last_published_values and not b.last_published_epoch_by_topic
    assert s.mqtt_commands_sent == 0
    assert 'PUBLISH_FAILED' in s.last_mqtt_command_skipped


class HeldPayload:
    def __init__(self,entered,release,text):
        self.entered,self.release,self.text=entered,release,text
    def decode(self,errors='replace'):
        self.entered.set()
        assert self.release.wait(3)
        return self.text


@pytest.mark.parametrize('key,old,new,read',[
    ('battery_soc','40','70',lambda b,s:s.battery_soc),
    ('input_limit_state','100','200',lambda b,s:s.zendure_command_input_limit_w),
    ('second_battery_power','100','200',lambda b,s:s.sma_battery_power),
])
def test_callback_paused_before_commit_cannot_cross_reconnect(key,old,new,read):
    b,s,cfg=setup()
    connect(b)
    entered,release=threading.Event(),threading.Event()
    msg=SimpleNamespace(topic=b.topics()[key],payload=HeldPayload(entered,release,old),retain=False)
    with ThreadPoolExecutor(max_workers=1) as pool:
        future=pool.submit(b.on_message,b.client,None,msg)
        try:
            assert entered.wait(2)
            b.on_disconnect(b.client,None); connect(b)
            message(b,key,new)
            before=read(b,s)
            if key=='second_battery_power':
                assert before is not None
            else:
                assert before==int(new)
        finally:
            release.set()
        future.result(2)
    assert read(b,s)==before
    if key=='input_limit_state':
        assert b.last_device_readback_values[b.topics()['input_limit']]==200


def test_observed_device_roundtrip_while_callback_decodes():
    b,s,cfg=bridge_for(); connect(b)
    entered,release=threading.Event(),threading.Event()
    msg=SimpleNamespace(topic=b.topics()['battery_soc'],payload=HeldPayload(entered,release,'40'),retain=False)
    with ThreadPoolExecutor(max_workers=1) as pool:
        future=pool.submit(b.on_message,b.client,None,msg)
        try:
            assert entered.wait(2)
            cfg['DEVICE_ID']='HEADUNIT-2'; b.refresh_subscriptions()
            cfg['DEVICE_ID']='HEADUNIT-1'; b.refresh_subscriptions()
        finally: release.set()
        future.result(2)
    assert s.battery_soc is None
    message(b,'battery_soc','70'); assert s.battery_soc==70


def test_callback_waiting_for_state_lock_cannot_acquire_new_generation():
    b,s,cfg=bridge_for(); connect(b)
    entered=threading.Event()
    topic=b.topics()['battery_soc']
    class Msg:
        payload=b'40'; retain=False
        @property
        def topic(self):
            entered.set()
            return topic
    with ThreadPoolExecutor(max_workers=1) as pool:
        with s.lock:
            future=pool.submit(b.on_message,b.client,None,Msg())
            assert entered.wait(2)
            cfg['DEVICE_ID']='HEADUNIT-2'; b.refresh_subscriptions()
            cfg['DEVICE_ID']='HEADUNIT-1'; b.refresh_subscriptions()
        future.result(2)
    assert s.battery_soc is None


def test_primary_mapping_roundtrip_invalidates_without_new_messages():
    b,s,cfg=setup('custom',SECOND_BATTERY_POWER_TOPIC='synthetic/power',
        SECOND_BATTERY_POWER_PAYLOAD_TYPE='json',SECOND_BATTERY_POWER_JSON_PATH='a')
    connect(b); message(b,'second_battery_power','{"a":100,"b":200}')
    assert s.last_sma_battery_update_monotonic is not None
    entered,release=threading.Event(),threading.Event()
    msg=SimpleNamespace(topic=b.topics()['second_battery_power'],payload=HeldPayload(entered,release,'{"a":999}'),retain=False)
    with ThreadPoolExecutor(max_workers=1) as pool:
        future=pool.submit(b.on_message,b.client,None,msg)
        try:
            assert entered.wait(2)
            cfg['SECOND_BATTERY_POWER_JSON_PATH']='b'; b.refresh_subscriptions()
            cfg['SECOND_BATTERY_POWER_JSON_PATH']='a'; b.refresh_subscriptions()
        finally: release.set()
        future.result(2)
    assert s.last_sma_battery_update_monotonic is None
    message(b,'second_battery_power','{"a":200}')
    assert s.last_sma_battery_update_monotonic is not None


def test_unrelated_mapping_change_preserves_current_headunit():
    b,s,cfg=setup(); connect(b)
    message(b,'battery_soc',70); message(b,'second_battery_power',100)
    old=s._soc_received_monotonic
    cfg['SECOND_BATTERY_EVCC_BASE_TOPIC']='synthetic/other'; b.refresh_subscriptions()
    assert s.battery_soc==70 and s._soc_received_monotonic==old
    assert s.last_sma_battery_update_monotonic is None
    message(b,'second_battery_power',150)
    old_primary=s.last_sma_battery_update_monotonic
    cfg['DEVICE_ID']='HEADUNIT-2'; b.refresh_subscriptions()
    assert s.battery_soc is None
    assert s.last_sma_battery_update_monotonic==old_primary


def test_old_broker_connection_cannot_attest_new_endpoint():
    b,s,cfg=setup(); connect(b); message(b,'battery_soc',70)
    cfg['MQTT_BROKER']='192.0.2.99'; b.refresh_subscriptions()
    assert s.battery_soc is None
    message(b,'battery_soc',80)
    assert s.battery_soc is None
    b.on_disconnect(b.client,None); connect(b)
    assert not s.mqtt_connected
    message(b,'battery_soc',81)
    assert s.battery_soc is None


@pytest.mark.parametrize('key,latest,older,read',[
    ('battery_soc',70,40,lambda b,s:s.battery_soc),
    ('input_limit_state',200,100,lambda b,s:s.zendure_command_input_limit_w),
    ('grid_input_power',200,100,lambda b,s:s.actual_zendure_grid_input_power),
])
def test_diagnostic_receipt_rejection_fences_active_values(key,latest,older,read):
    b,s,_=bridge_for()
    send(b,key,latest,at=110); send(b,key,older,at=100)
    assert read(b,s)==latest
    if key=='input_limit_state':
        assert b.last_device_readback_values[b.topics()['input_limit']]==latest
    assert s.zendure_mqtt_topics[b.topics()[key]]['message_count']==1


def test_delayed_pack_receipt_does_not_replace_current_pack_property():
    b,s,_=bridge_for()
    for timestamp,value in [(110,200),(100,100)]:
        with patch('time.monotonic',return_value=timestamp),patch('time.time',return_value=timestamp):
            b.on_message(None,None,SimpleNamespace(topic='Zendure/sensor/SYNTHETIC-PACK/power',payload=str(value).encode(),retain=False))
    assert s.zendure_battery_details['SYNTHETIC-PACK']['power_w']==200


def test_preconnect_receipt_cannot_attest_primary_observation():
    b,s,cfg=setup()
    with patch('time.monotonic',return_value=100): connect(b)
    with patch('time.monotonic',return_value=99): message(b,'second_battery_power',100)
    assert s.last_sma_battery_update_monotonic is None
    with patch('time.monotonic',return_value=101): message(b,'second_battery_power',100)
    assert s.last_sma_battery_update_monotonic==101


def test_current_mqtt_context_rebinds_after_independent_state_identity_change():
    b,s,cfg=bridge_for(); connect(b); message(b,'battery_soc',70)
    s.bind_command_readback_context('HEADUNIT-2',2,reject_http=True)
    assert s.battery_soc is None
    message(b,'battery_soc',71); message(b,'smart_mode_state','ON')
    assert s._command_bound_device=='HEADUNIT-1' and s.battery_soc==71
    assert s._command_readback_evidence.snapshot(__import__('time').monotonic(),30)['properties']['smartMode']['sources']['MQTT']['value']==1
