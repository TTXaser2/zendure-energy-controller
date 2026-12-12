# SPDX-License-Identifier: AGPL-3.0-or-later
"""D09/D10: proven absent local transport != missing telemetry or device ACK."""
from unittest.mock import Mock, patch
import paho.mqtt.client as mqtt
import pytest
from tests.test_p0_paho_qos0_outcomes import bridge
from tests.test_p0_paho_pending_commands import blocked_socket
from tests.test_p0_http_unissued_startup_neutral import startup, observe, cycle
from tests.test_p0_staged_preparation_dispatch import live
from tests.test_p0_neutral_observation_span import clock
from tests.test_v18_3_wp2_integrated_command_transport import forbid_real_http
from web_ui import build_ready_payload, build_status_view_payload


def test_no_socket_not_masked_by_local_dedupe_and_reconnect_needs_callback(bridge):
    b=bridge; s=b.state
    s.mqtt_connected=True
    b.last_published_values[b.topics()['input_limit']]=250
    with patch.object(b.client,'publish',wraps=b.client.publish) as publish:
        receipt=b.publish_command_receipt('input_limit',250)
        assert receipt.status=='LOCAL_REJECTED' and not receipt.attempted
        assert receipt.rc==int(mqtt.MQTT_ERR_NO_CONN)
        assert s.mqtt_connected and s.mqtt_local_transport_unavailable
        assert not s.mqtt_command_path_valid
        blocked_socket(b)
        assert b.publish_command_receipt('input_limit',350,force=True).status=='LOCAL_REJECTED'
        publish.assert_not_called()
        with patch.object(b,'refresh_subscriptions'):
            b.on_connect(b.client,None,None,0)
        s.update_data_validity_model(b.config_getter())
        assert s.mqtt_command_path_valid and not s.mqtt_local_transport_unavailable
        assert not s.command_effect_confirmed
        assert b.publish_command_receipt('input_limit',350,force=True).accepted
        assert publish.call_count==1
    assert not s.has_unresolved_write


def test_socket_loss_during_preflight_is_local_rejection(bridge):
    b=bridge; blocked_socket(b); b.state.mqtt_connected=True
    def lose_socket(_):
        b.client._sock_close()
        return True
    b.command_write_preflight=lose_socket
    with patch.object(b.client,'publish',wraps=b.client.publish) as publish:
        r=b.publish_command_receipt('input_limit',350,force=True)
    publish.assert_not_called()
    assert r.status=='LOCAL_REJECTED' and not r.attempted and r.rc==int(mqtt.MQTT_ERR_NO_CONN)
    assert b.state.mqtt_local_transport_unavailable and not b.state.has_unresolved_write


@pytest.mark.parametrize('safe',[False,True])
def test_critical_auto_need_visible_with_fresh_http_but_no_local_socket(safe):
    c,s,cfg,b,r=startup()
    b.client=mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    cfg['MQTT_DISCONNECTED_SAFE_STATE']=safe
    try:
        with patch.object(b.client,'publish',wraps=b.client.publish) as publish:
            observe(c,s,cfg,r,102,3); observe(c,s,cfg,r,109,4)
            cycle(c,s,cfg,110)
            with clock(110): c._update_protection_execution_diagnostic(cfg)
            publish.assert_not_called()
        assert s.mqtt_connected and s.soc_valid
        assert not s.mqtt_command_path_valid and s.mqtt_local_transport_unavailable
        assert s.mqtt_command_path_validity_reason=='MQTT_LOCAL_TRANSPORT_UNAVAILABLE'
        assert s.protection_execution_observation.critical_care.reason=='MQTT_LOCAL_TRANSPORT_UNAVAILABLE'
        assert s.protection_execution_observation.critical_care.attention_required
        assert not s.has_unresolved_write and not s.command_effect_confirmed
        if safe: assert s.current_mode=='SAFE_STATE'
        with clock(110):
            snapshot=s.snapshot(); ready=build_ready_payload(cfg,snapshot)
            assert not ready['ready'] and not ready['protection']['mqtt_write_path_available']
            assert ready['protection']['http_write_authorized'] is False
            with patch('web_ui.replay_service_available', return_value=False):
                warnings=build_status_view_payload(cfg,snapshot,events=[])['system']['warnings']
            assert any('Broker und Netzwerk prüfen' in x for x in warnings)
            assert any('Schutzziel offen' in x and 'Anlage vor Ort prüfen' in x for x in warnings)
    finally: b.client._sock_close()


@pytest.mark.parametrize('sign',[1,-1])
def test_fixed_intent_not_dispatched_or_claimed_from_http_alone(sign):
    c,s,cfg,b,r=live(sign*500,sign*500)
    cfg.update(MANUAL_MODE='FIXED_CHARGE' if sign>0 else 'FIXED_DISCHARGE',
        MANUAL_FIXED_CHARGE_POWER_W=650, MANUAL_FIXED_DISCHARGE_POWER_W=650,
        MANUAL_FIXED_CHARGE_TARGET_SOC=95, MANUAL_FIXED_DISCHARGE_TARGET_SOC=20,
        MQTT_DISCONNECTED_SAFE_STATE=False, BATTERY_CARE_ENABLED=False)
    b.client=mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    try:
        with patch.object(b.client,'publish',wraps=b.client.publish) as publish:
            cycle(c,s,cfg,101)
            with clock(101): c._update_protection_execution_diagnostic(cfg)
            publish.assert_not_called()
        assert s.protection_execution_observation.manual.status=='BLOCKED'
        assert s.protection_execution_observation.manual.reason=='MQTT_LOCAL_TRANSPORT_UNAVAILABLE'
        assert not s.command_effect_confirmed and not s.has_unresolved_write
    finally: b.client._sock_close()


def test_pending_loss_retains_unresolved_priority(bridge):
    b=bridge; blocked_socket(b); b.state.mqtt_connected=True
    r=b.publish_command_receipt('input_limit',250,force=True)
    assert r.accepted
    b.client._sock_close()
    b.reconcile_pending_commands()
    assert b.state.mqtt_local_transport_unavailable
    assert b.state.command_unresolved_write.first is r
    assert b.state.has_unresolved_write
    blocked_socket(b)
    with patch.object(b,'refresh_subscriptions'):
        b.on_connect(b.client,None,None,0)
    assert b.state.has_unresolved_write
    assert not b.publish_command_receipt('input_limit',350,force=True).accepted
