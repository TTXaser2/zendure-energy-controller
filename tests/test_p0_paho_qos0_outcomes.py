# SPDX-License-Identifier: AGPL-3.0-or-later
"""Pinned real Paho 2.1.0; synthetic sockets only, no broker/device I/O."""
from importlib.metadata import version
from unittest.mock import Mock, patch
import paho.mqtt.client as mqtt
import pytest
from mqtt_bridge import MqttBridge
from state import ControllerState
from tests.test_operation_priority import base_cfg, NoopLogger
from tests.test_v18_3_wp2_integrated_command_transport import forbid_real_http


@pytest.fixture
def bridge():
    assert version('paho-mqtt')=='2.1.0'
    cfg=base_cfg(DEVICE_ID='HEADUNIT-TEST',MQTT_BROKER='192.0.2.1',MQTT_PORT=1883)
    with patch('socket.create_connection',side_effect=AssertionError('network forbidden')) as connect:
        b=MqttBridge(ControllerState(),lambda:cfg,NoopLogger())
        try:
            yield b
        finally:
            b.client._sock_close()
            connect.assert_not_called()


def test_known_absent_socket_is_pre_attempt_rejection(bridge):
    with patch.object(bridge.client,'publish',wraps=bridge.client.publish) as publish:
        r=bridge.publish_command_receipt('input_limit',350,force=True)
    publish.assert_not_called()
    assert not r.attempted and r.status=='LOCAL_REJECTED' and r.rc==int(mqtt.MQTT_ERR_NO_CONN)
    assert not bridge.client.want_write()


def test_partial_write_then_socket_failure_is_outcome_unknown(bridge):
    client=bridge.client
    sock=Mock();sock.send.side_effect=[2,OSError('synthetic socket loss')]
    # Exercise actual Paho packet serialization, _packet_write and RC handler;
    # only the socket and its I/O are synthetic.
    client._sock=sock
    client._state=mqtt._ConnectionState.MQTT_CS_CONNECTED
    r=bridge.publish_command_receipt('input_limit',350,force=True)
    assert r.attempted and r.status=='OUTCOME_UNKNOWN' and r.rc==int(mqtt.MQTT_ERR_CONN_LOST)
    assert sock.send.call_count==2 and client._out_packet[0]['pos']==2
    assert bridge.state.mqtt_commands_sent==0 and not bridge.last_published_values


def test_socket_loss_between_enqueue_and_loop_write_is_unknown(bridge):
    client=bridge.client
    client._sock=Mock()
    original=client.loop_write
    def lose_socket():
        client._sock_close()
        return original()
    with patch.object(client,'loop_write',side_effect=lose_socket):
        r=bridge.publish_command_receipt('output_limit',350,force=True)
    assert r.attempted and r.status=='OUTCOME_UNKNOWN' and r.rc==int(mqtt.MQTT_ERR_NO_CONN)
    assert client.want_write() and client._out_packet[0]['pos']==0


def test_success_can_mean_only_local_queue_and_reconnect_discards_it(bridge):
    client=bridge.client
    client.connect_async('192.0.2.1',1883)
    client._sock=Mock();client._sock.send.side_effect=BlockingIOError()
    client._state=mqtt._ConnectionState.MQTT_CS_CONNECTED
    r=bridge.publish_command_receipt('output_limit',350,force=True)
    assert r.accepted and r.rc==0 and client.want_write()
    packet=client._out_packet[0];info=packet['info']
    assert not info.is_published()
    new_sock=Mock();new_sock.send.side_effect=BlockingIOError()
    with patch.object(client,'_create_socket',return_value=new_sock):
        client.reconnect()
    assert info.rc==mqtt.MQTT_ERR_CONN_LOST
    assert all(p['info'] is not info for p in client._out_packet)
    # No claim about already-forwarded packets, the broker, or device effect.
    assert not bridge.state.command_effect_confirmed
