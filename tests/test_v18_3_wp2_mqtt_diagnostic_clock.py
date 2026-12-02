# SPDX-License-Identifier: AGPL-3.0-or-later
"""CP78: wall-clock corrections must not change MQTT diagnostic validity."""
import json
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from tests.test_v18_3_wp2_mqtt_live_admission import bridge_for
from state import ControllerState

CFG = {'DEVICE_ID': 'SYNTHETIC-HEAD', 'ZENDURE_MQTT_CRITICAL_GROUP_STALE_SECONDS': 60,
       'ZENDURE_MQTT_AFTER_RESTART_GRACE_SECONDS': 10}


def send(s, prop, value, mono, wall, retain=False):
    group = 'soc' if prop == 'electricLevel' else 'headunit_power'
    s.track_zendure_mqtt_topic('Zendure/sensor/SYNTHETIC-HEAD/'+prop, str(value), retain, group,
                              now=wall, received_monotonic=mono)


def full(s, mono=100, wall=1_000_000, retain=False):
    for prop, val in [('electricLevel', 50), ('gridInputPower', 0), ('outputHomePower', 0)]:
        send(s, prop, val, mono, wall, retain)


def status(s, mono, wall):
    with patch('state.time.time', return_value=wall), patch('state.time.monotonic', return_value=mono):
        s.update_zendure_mqtt_status(CFG)
        return json.loads(s.zendure_mqtt_topic_groups_json()), s.zendure_mqtt_overall_status


def ready():
    s = ControllerState()
    s.mark_zendure_mqtt_connect(999_990, now_monotonic=90)
    full(s)
    return s


@pytest.mark.parametrize('jump', [-86400, 86400])
def test_wall_clock_jump_neither_extends_nor_shortens_live_window(jump):
    s = ready()
    g, result = status(s, 160, 1_000_060 + jump)
    assert result == 'ZENDURE_MQTT_OK'
    assert g['headunit_power']['age_s'] == 60
    assert s.zendure_mqtt_critical_data_age_s == 60
    g, result = status(s, 160.001, 1_000_060 + jump)
    assert result != 'ZENDURE_MQTT_OK'
    assert not g['headunit_power']['required_fresh']


def test_oldest_required_live_receipt_not_smallest_wall_timestamp():
    s = ready()
    send(s, 'outputHomePower', 0, 110, 900_000)
    g, _ = status(s, 115, 900_005)
    assert g['headunit_power']['age_s'] == 15
    assert g['headunit_power']['last_received_at'] == 1_000_000
    assert g['headunit_power']['last_delivery_at'] == 1_000_000


def test_retained_delivery_and_payload_change_ages_independent_of_live():
    s = ready()
    send(s, 'gridInputPower', 123, 155, 900_000, True)
    g, _ = status(s, 161, 2_000_000)
    assert not g['headunit_power']['required_fresh']
    info = json.loads(s.zendure_mqtt_topics_json())['Zendure/sensor/SYNTHETIC-HEAD/gridInputPower']
    assert info['age_s'] == 6 and info['payload_changed_age_s'] == 6
    assert info['last_live_received_at'] == 1_000_000
    assert 'monotonic' not in json.dumps(info)


@pytest.mark.parametrize('jump', [-86400, 86400])
def test_reconnect_grace_uses_existing_integer_boundary_on_monotonic_clock(jump):
    s = ControllerState(); s.mark_zendure_mqtt_connect(1000000, now_monotonic=100)
    full(s, 101, 1000001, True)
    assert status(s, 110.99, 1000010 + jump)[1] == 'ZENDURE_MQTT_RETAINED_ONLY'
    assert status(s, 111, 1000011 + jump)[1] == 'ZENDURE_MQTT_AFTER_BROKER_RESTART_NO_LIVE_UPDATES'


def test_disconnect_invalidates_live_evidence_without_erasing_wall_delivery():
    s = ready(); s.mark_zendure_mqtt_disconnect(1_000_001)
    g, result = status(s, 101, 1_000_001)
    assert result == 'ZENDURE_MQTT_STALE'
    assert not g['headunit_power']['required_fresh'] and not g['soc']['live_confirmed']
    assert g['headunit_power']['last_delivery_at'] == 1_000_000


def test_late_receipt_and_preconnect_receipt_cannot_reconfirm_diagnostic():
    s = ready()
    send(s, 'gridInputPower', -1, 99, 1_000_100)
    assert status(s, 101, 1_000_100)[1] == 'ZENDURE_MQTT_OK'
    s.mark_zendure_mqtt_connect(1_000_110, now_monotonic=110)
    full(s, 109, 1_000_111)
    assert status(s, 111, 1_000_111)[1] != 'ZENDURE_MQTT_OK'
    full(s, 112, 1_000_112)
    assert status(s, 113, 1_000_113)[1] == 'ZENDURE_MQTT_OK'


def test_missing_or_future_monotonic_receipt_cannot_prove_current_group():
    s = ready()
    assert status(s, 99, 1_000_100)[1] != 'ZENDURE_MQTT_OK'
    s._zendure_mqtt_topic_receipts.clear()
    g, result = status(s, 101, 1_000_001)
    assert result != 'ZENDURE_MQTT_OK' and g['headunit_power']['age_s'] is None


def test_actual_bridge_callback_forwards_independent_monotonic_clock():
    b, s, cfg = bridge_for(cfg=dict(CFG))
    with patch('state.time.monotonic', return_value=90):
        s.mark_zendure_mqtt_connect(999990)
    for k, v in [('battery_soc', 50), ('grid_input_power', 0), ('output_home_power', 0)]:
        with patch('mqtt_bridge.time.time', return_value=1_000_000), patch('mqtt_bridge.time.monotonic', return_value=100):
            b.on_message(None, None, SimpleNamespace(topic=b.topics()[k], payload=str(v).encode(), retain=False))
    assert status(s, 159, 2_000_000)[1] == 'ZENDURE_MQTT_OK'
    assert status(s, 161, 900_000)[1] != 'ZENDURE_MQTT_OK'
