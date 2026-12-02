# SPDX-License-Identifier: AGPL-3.0-or-later
"""CP73: HTTP discrete values and selected-readback invalidation, no device I/O."""
import time

import pytest

from state import ControllerState
from zendure_local_api import ZendureLocalApiConfigSnapshot, parse_local_api_report
from tests import test_v12_11_2_rc18_async_local_api as fixtures
from tests.test_v18_3_wp2_http_identity import make_snapshot

FIELDS = {
    'smartMode': 'smart_mode', 'acMode': 'ac_mode', 'inputLimit': 'input_limit_w',
    'outputLimit': 'output_limit_w', 'inverseMaxPower': 'inverse_max_power_w',
    'chargeMaxLimit': 'charge_max_limit_w', 'gridOffMode': 'grid_off_mode',
}
CORE = dict(smartMode=1, acMode=1, inputLimit=500, outputLimit=0)
AUX = dict(inverseMaxPower=2000, chargeMaxLimit=2400, gridOffMode=2)

@pytest.mark.parametrize('key,raw', [
    ('smartMode', 1.2), ('smartMode', True), ('smartMode', 2), ('smartMode', -1),
    ('acMode', 1.9), ('acMode', True), ('acMode', '3'), ('acMode', ['Input mode']),
    ('inputLimit', 500.9), ('outputLimit', -1), ('inverseMaxPower', float('nan')),
    ('chargeMaxLimit', float('inf')), ('chargeMaxLimit', False), ('gridOffMode', 0.2),
    ('inputLimit', '1e999999'), ('inputLimit', '500.00000000000000000000001'),
    ('outputLimit', {'value': 0}),
])
def test_invalid_raw_command_values_not_coerced(key, raw):
    report = fixtures.payload()
    report['properties'][key] = raw
    data = parse_local_api_report(report, ZendureLocalApiConfigSnapshot.from_config(fixtures.api_config(), 1))
    assert getattr(data, FIELDS[key]) is None
    assert 'invalid_command_property_' + key in data.parse_warnings
    assert data.selected_api_soc == 55

@pytest.mark.parametrize('key,raw,expected', [
    ('smartMode', '1', 1), ('smartMode', 0, 0), ('acMode', ' Input mode ', 'Input mode'),
    ('acMode', '2', 2), ('inputLimit', '500.0', 500), ('outputLimit', 0, 0),
    ('inverseMaxPower', 2000, 2000), ('chargeMaxLimit', 2400, 2400), ('gridOffMode', 2, 2),
])
def test_supported_values_remain_usable(key, raw, expected):
    report = fixtures.payload()
    report['properties'][key] = raw
    data = parse_local_api_report(report, ZendureLocalApiConfigSnapshot.from_config(fixtures.api_config(), 1))
    assert getattr(data, FIELDS[key]) == expected
    assert 'invalid_command_property_' + key not in data.parse_warnings


def emit(s, values, source='Lokale API', device='HEADUNIT-1', generation=1):
    for key, value in values.items():
        s.update_zendure_command_property(key, value, source, time.time(), device_id=device,
                                          received_monotonic=time.monotonic(), generation=generation if source=='Lokale API' else None)


def test_invalid_new_http_report_clears_previously_valid_selected_readback():
    c, s, cfg, _ = make_snapshot('HEADUNIT-1')
    assert c.update_zendure_telemetry_from_local_api_snapshot(cfg)
    assert s.zendure_command_state_snapshot()['complete']
    worker = c.zendure_api_worker
    report = fixtures.payload(66, 444)
    report['properties']['smartMode'] = 1.2
    report['properties'].pop('chargeMaxLimit')
    parsed = parse_local_api_report(report, worker.current_config())
    worker._publish(data_success_sequence=2, successful_data=parsed,
        successful_data_config_generation=worker.config_generation,
        last_success_wall_epoch=time.time(), last_success_monotonic=time.monotonic())
    assert c.update_zendure_telemetry_from_local_api_snapshot(cfg)
    snap = s.zendure_command_state_snapshot()
    assert not snap['complete'] and not snap['flash_protection_active']
    assert snap['smart_mode'] is None and snap['charge_max_limit_w'] is None
    assert snap['input_limit_w'] == 500
    assert s.snapshot()['zendure_command_readback_evidence']['quality'] == 'INCOMPLETE'


def test_generation_change_invalidates_only_selected_http_and_rejects_late_update():
    s = ControllerState(); s.bind_command_readback_context('HEADUNIT-1', 1)
    emit(s, CORE | AUX)
    emit(s, {'inputLimit': 400}, 'MQTT')
    s.bind_command_readback_context('HEADUNIT-1', 2)
    emit(s, CORE | AUX, generation=1)
    snap = s.zendure_command_state_snapshot()
    assert snap['input_limit_w'] == 400 and snap['source'] == 'MQTT'
    assert not snap['complete'] and not snap['flash_protection_active']
    assert snap['smart_mode'] is None and snap['inverse_max_power_w'] is None
    assert snap['charge_max_limit_w'] is None and snap['grid_off_mode'] is None
    emit(s, CORE | AUX, generation=2)
    snap = s.zendure_command_state_snapshot()
    assert not snap['complete'] and snap['flash_protection_active']
    assert snap['input_limit_w'] is None
    assert snap['selected_core_qualification']['inputLimit'] == 'CONFLICT'
    emit(s, {'inputLimit': 500}, 'MQTT')
    assert s.zendure_command_state_snapshot()['complete']


def test_rejected_http_context_cannot_restore_old_values_same_generation():
    s = ControllerState(); s.bind_command_readback_context('HEADUNIT-1', 1)
    emit(s, CORE | AUX)
    s.bind_command_readback_context('HEADUNIT-1', 1, reject_http=True)
    emit(s, CORE | AUX)
    snap = s.zendure_command_state_snapshot()
    assert not snap['complete'] and snap['inverse_max_power_w'] is None
    assert snap['charge_max_limit_w'] is None and snap['grid_off_mode'] is None
    s.bind_command_readback_context('HEADUNIT-1', 1)
    emit(s, CORE | AUX)
    assert s.zendure_command_state_snapshot()['complete']


def test_device_change_clears_selected_values_for_both_sources_and_old_http_update():
    s = ControllerState(); s.bind_command_readback_context('HEADUNIT-1', 1)
    emit(s, CORE, 'MQTT'); emit(s, AUX)
    s.bind_command_readback_context('HEADUNIT-2')
    emit(s, CORE | AUX)
    snap = s.zendure_command_state_snapshot()
    assert not snap['complete'] and snap['smart_mode'] is None
    assert snap['input_limit_w'] is None and snap['inverse_max_power_w'] is None
    assert snap['charge_max_limit_w'] is None
    emit(s, CORE, 'MQTT', device='HEADUNIT-2')
    assert s.zendure_command_state_snapshot()['complete']


def test_missing_http_property_does_not_erase_selected_mqtt_value():
    s = ControllerState(); s.bind_command_readback_context('HEADUNIT-1', 1)
    emit(s, CORE, 'MQTT'); emit(s, {'smartMode': None, 'inputLimit': None})
    snap = s.zendure_command_state_snapshot()
    assert snap['complete'] and snap['flash_protection_active'] and snap['input_limit_w'] == 500
