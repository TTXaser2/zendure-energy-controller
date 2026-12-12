# SPDX-License-Identifier: AGPL-3.0-or-later
"""D09: bounded real Paho QoS0 admissions, no broker/device I/O."""
from unittest.mock import Mock, patch
import paho.mqtt.client as mqtt
from tests.test_p0_paho_qos0_outcomes import bridge
from tests.test_p0_unresolved_history import configured, rows


def blocked_socket(b):
    b.client._sock=Mock()
    b.client._sock.send.side_effect=BlockingIOError()
    b.client._state=mqtt._ConnectionState.MQTT_CS_CONNECTED


def test_bound_reserves_two_zero_reductions_and_no_replay(bridge):
    b=bridge; blocked_socket(b)
    for i in range(6):
        assert b.publish_command_receipt('input_limit',350+i,force=True).accepted
    with patch.object(b.client,'publish',wraps=b.client.publish) as p:
        r=b.publish_command_receipt('input_limit',900,force=True)
        assert r.status=='LOCAL_REJECTED' and not r.attempted and r.rc==int(mqtt.MQTT_ERR_QUEUE_SIZE)
        assert b.state.last_mqtt_command_skipped=='LOCAL_BACKPRESSURE:input_limit'
        p.assert_not_called()
    for f in ('input_limit','output_limit'):
        assert b.publish_command_receipt(f,0,force=True).accepted
    assert len(b._pending_commands)==len(b.client._out_packet)==8
    r=b.publish_command_receipt('input_limit',0,force=True)
    assert r.status=='LOCAL_REJECTED' and not r.attempted
    assert len(b._pending_commands)==len(b.client._out_packet)==8
    # No time-based retirement. No device claim from local transmission.
    b.reconcile_pending_commands(); assert len(b._pending_commands)==8
    b.client._sock.send.side_effect=lambda payload:len(payload)
    assert b.client.loop_write()==0
    b.reconcile_pending_commands()
    assert not b._pending_commands and not b.client.want_write()
    assert not b.state.has_unresolved_write and not b.state.command_effect_confirmed
    assert b.state.mqtt_commands_sent==8


def test_disconnect_promotes_original_receipt_once_and_reconnect_not_permit(bridge):
    b=bridge; b.client.connect_async('192.0.2.1',1883); blocked_socket(b)
    r=b.publish_command_receipt('output_limit',350,force=True)
    assert r.accepted and len(b._pending_commands)==1
    b.on_disconnect(b.client,None)
    pending=b.state.command_unresolved_write
    assert pending.first is r and pending.first_cause=='LOCAL_PENDING_TRANSPORT_LOSS'
    assert pending.binding[0]=='HEADUNIT-TEST' and pending.count==1
    b.reconcile_pending_commands(); b.on_disconnect(b.client,None)
    assert b.state.command_unresolved_write is pending
    assert len(b._pending_commands)==1
    new_sock=Mock();new_sock.send.side_effect=BlockingIOError()
    with patch.object(b.client,'_create_socket',return_value=new_sock):
        b.client.reconnect()
    with patch.object(b,'refresh_subscriptions'):
        b.on_connect(b.client,None,{},0)
    assert not b._pending_commands and b.state.command_unresolved_write is pending
    with patch.object(b.client,'publish',wraps=b.client.publish) as p:
        r2=b.publish_command_receipt('input_limit',350,force=True)
        assert not r2.attempted and r2.status=='LOCAL_REJECTED'
        p.assert_not_called()
    assert b.publish_command_receipt('output_limit',0,force=True).accepted
    assert not b.state.command_effect_confirmed


def test_completed_local_send_not_automatically_fenced_on_disconnect(bridge):
    b=bridge; blocked_socket(b); b.client._sock.send.side_effect=lambda payload:len(payload)
    r=b.publish_command_receipt('input_limit',300,force=True)
    assert r.accepted and not b._pending_commands
    b.on_disconnect(b.client,None)
    assert not b.state.has_unresolved_write and not b.state.command_effect_confirmed


def test_context_change_fences_pending_without_rebinding(bridge):
    b=bridge;blocked_socket(b)
    r=b.publish_command_receipt('input_limit',300,force=True)
    cfg=b.config_getter();cfg['DEVICE_ID']='OTHER-TEST'
    b.reconcile_pending_commands()
    p=b.state.command_unresolved_write
    assert p.first is r and p.binding[0]=='HEADUNIT-TEST'
    assert not b.publish_command_receipt('input_limit',450,force=True).attempted
    assert not b.publish_command_receipt('input_limit',0,force=True).attempted


def test_unknown_attempts_still_consume_capacity_until_reconnect(bridge):
    b=bridge;blocked_socket(b)
    with patch.object(b.client,'publish',side_effect=OSError('synthetic unknown')) as p:
        for f in ['input_limit']*6:
            r=b.publish_command_receipt(f,400,force=True)
            assert r.status=='OUTCOME_UNKNOWN' and r.attempted
        assert not b.publish_command_receipt('input_limit',400,force=True).attempted
        assert p.call_count==6
        for f in ('input_limit','output_limit'):
            assert b.publish_command_receipt(f,0,force=True).attempted
        assert not b.publish_command_receipt('output_limit',0,force=True).attempted
        assert p.call_count==8
    assert len(b._pending_commands)==8


def test_async_loss_is_persisted_by_controller_owner_once(tmp_path):
    c,s,cfg,b=configured(tmp_path)
    b.client=mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    b.client.on_disconnect=b.on_disconnect
    blocked_socket(b)
    try:
        r=b.publish_command_receipt('input_limit',300,force=True)
        assert r.accepted
        b.on_disconnect(b.client,None)
        p=s.command_unresolved_write
        assert p.first is r and not rows_if_present(cfg)
        assert s.command_unresolved_persistence=="PENDING_OWNER_PERSISTENCE"
        c._reconcile_pending_command_transport()
        before=rows(cfg)
        assert len(before)==1 and before[0][1]=='open'
        assert s.command_unresolved_persistence=='PERSISTED'
        assert s.command_effect_category=='COMMAND_WRITE_UNRESOLVED'
        c._reconcile_pending_command_transport()
        assert rows(cfg)==before
    finally:
        b.client._sock_close()


def rows_if_present(cfg):
    from pathlib import Path
    return rows(cfg) if Path(cfg['OPERATIONAL_EVENTS_DB_PATH']).exists() else []


def test_missing_socket_without_callback_promotes_pending(bridge):
    b=bridge;blocked_socket(b)
    r=b.publish_command_receipt('input_limit',350,force=True)
    b.client._sock_close()
    b.reconcile_pending_commands()
    assert b.state.command_unresolved_write.first is r
    assert b.state.command_unresolved_write.count==1
    assert len(b._pending_commands)==1


def test_async_rc_loss_without_callback_promotes_pending(bridge):
    b=bridge;blocked_socket(b)
    r=b.publish_command_receipt('output_limit',350,force=True)
    b.client._out_packet[0]['info'].rc=mqtt.MQTT_ERR_CONN_LOST
    b.reconcile_pending_commands()
    assert b.state.command_unresolved_write.first is r
    assert b.state.command_unresolved_write.count==1


def test_persist_during_newer_callback_does_not_claim_latest_persisted(tmp_path):
    c,s,cfg,b=configured(tmp_path)
    b.client=mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    blocked_socket(b)
    try:
        assert b.publish_command_receipt('input_limit',300,force=True).accepted
        b.on_disconnect(b.client,None)
        assert b.publish_command_receipt('output_limit',0,force=True).accepted
        original=c._unresolved_incident_journal.persist_unresolved_command_write
        def new_loss(*args,**kwargs):
            b.on_disconnect(b.client,None)
            return original(*args,**kwargs)
        with patch.object(c._unresolved_incident_journal,'persist_unresolved_command_write',side_effect=new_loss):
            c._mark_unresolved_write()
        assert s.command_unresolved_write.count==2
        assert s.command_unresolved_persistence=='PENDING_OWNER_PERSISTENCE'
        c._mark_unresolved_write()
        assert s.command_unresolved_persistence=='PERSISTED'
        assert len(rows(cfg))==1
    finally:
        b.client._sock_close()
