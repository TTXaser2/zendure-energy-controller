# SPDX-License-Identifier: AGPL-3.0-or-later
"""F02 producer admission: identical gate for raw, selected and cache."""
import pytest
from state import ControllerState
from tests.test_v18_3_wp2_mqtt_live_admission import bridge_for, send


def observe(s, value, at, *, source='MQTT', device='SYNTHETIC-HEAD', generation=None):
    return s.update_zendure_command_property('smartMode', value, source, at + 1000,
        device_id=device, received_monotonic=at, generation=generation)


@pytest.mark.parametrize('at', [99, 100])
def test_old_or_equal_mqtt_does_not_undo_invalidation(at):
    s=ControllerState(); s.bind_command_readback_context('SYNTHETIC-HEAD')
    assert observe(s, 'invalid', 100)
    assert not observe(s, 'ON', at)
    assert s.zendure_command_smart_mode is None
    raw=s._command_readback_evidence.snapshot(101,30)['properties']['smartMode']['sources']['MQTT']
    assert not raw['valid'] and raw['received_epoch']==1100
    assert observe(s, 'ON', 102)
    assert s.zendure_command_smart_mode == 1


@pytest.mark.parametrize('at', [99, 100])
def test_old_or_equal_http_does_not_overwrite_newer_readback(at):
    s=ControllerState(); s.bind_command_readback_context('SYNTHETIC-HEAD', 1)
    assert observe(s, 0, 100, source='Lokale API', generation=1)
    assert not observe(s, 1, at, source='Lokale API', generation=1)
    assert s.zendure_command_smart_mode == 0
    assert s.zendure_command_smart_mode_updated_epoch == 1100
    assert s._command_readback_evidence.snapshot(101,30)['properties']['smartMode']['sources']['HTTP']['value']==0


def test_foreign_mqtt_cannot_change_selected_state():
    s=ControllerState(); s.bind_command_readback_context('SYNTHETIC-HEAD')
    assert observe(s, 0, 100)
    assert not observe(s, 1, 101, device='FOREIGN')
    assert s.zendure_command_smart_mode==0


@pytest.mark.parametrize('at', [float('nan'),float('inf'),-1])
def test_invalid_monotonic_receipt_cannot_authorize(at):
    s=ControllerState(); s.bind_command_readback_context('SYNTHETIC-HEAD')
    assert not observe(s, 1, at)
    assert s.zendure_command_smart_mode is None


def test_same_receipt_mqtt_cannot_restore_bridge_cache():
    b,s,_=bridge_for()
    send(b,'smart_mode_state','OFF',at=99)
    send(b,'smart_mode_state','invalid',at=100)
    send(b,'smart_mode_state','ON',at=100)
    topic=b.topics()['smart_mode']
    assert topic not in b.last_device_readback_values
    assert topic not in b.last_device_readback_epoch_by_topic
    assert s.zendure_command_smart_mode is None
    send(b,'smart_mode_state','ON',at=101)
    assert b.last_device_readback_values[topic]=='ON'
    assert s.zendure_command_smart_mode == 1


def test_alias_readback_uses_property_watermark_not_only_topic():
    b,s,_=bridge_for()
    send(b,'charge_max_limit_number_state','1000',at=100)
    send(b,'charge_max_limit_sensor_state','2000',at=99)
    assert s.zendure_device_charge_max_limit_w==1000
    send(b,'charge_max_limit_sensor_state','3000',at=100)
    assert s.zendure_device_charge_max_limit_w==1000
    send(b,'charge_max_limit_sensor_state','3000',at=101)
    assert s.zendure_device_charge_max_limit_w==3000
