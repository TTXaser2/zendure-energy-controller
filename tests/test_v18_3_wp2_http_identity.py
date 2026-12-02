"""Offline P2-F03: reported device identity is not configuration or HTTP health."""
import time
from unittest.mock import patch

import pytest

from tests import test_v12_11_2_rc18_async_local_api as fixtures
from zendure_local_api import (
    ZendureLocalApiConfigSnapshot, ZendureLocalApiWorker,
    local_api_identity_status, parse_local_api_report,
)


@pytest.mark.parametrize('raw, expected, status', [
    ('HEADUNIT-1', 'HEADUNIT-1', 'MATCHED'),
    ('HEADUNIT-2', 'HEADUNIT-1', 'DEVICE_ID_MISMATCH'),
    ('headunit-1', 'HEADUNIT-1', 'DEVICE_ID_MISMATCH'),
    (' HEADUNIT-1 ', 'HEADUNIT-1', 'DEVICE_ID_MISMATCH'),
    ('', 'HEADUNIT-1', 'REPORTED_ID_MISSING_OR_INVALID'),
    (None, 'HEADUNIT-1', 'REPORTED_ID_MISSING_OR_INVALID'),
    (123, '123', 'REPORTED_ID_MISSING_OR_INVALID'),
    ('HEADUNIT-1', '', 'EXPECTED_ID_MISSING'),
])
def test_identity_status(raw, expected, status):
    assert local_api_identity_status(raw, expected) == status


@pytest.mark.parametrize('raw', [None, '', ' ', 123, ['HEADUNIT-1'], {'sn': 'HEADUNIT-1'}])
def test_parser_does_not_synthesize_identity(raw):
    cfg = ZendureLocalApiConfigSnapshot.from_config(fixtures.api_config(), 1)
    report = fixtures.payload()
    if raw is None:
        report.pop('sn')
    else:
        report['sn'] = raw
    parsed = parse_local_api_report(report, cfg)
    assert parsed.device_sn == (raw if isinstance(raw, str) else '')
    assert 'identity_reported_id_missing_or_invalid' in parsed.parse_warnings
    assert parsed.selected_api_soc == 55  # available for untrusted diagnostics only


def make_snapshot(raw, *, expected='HEADUNIT-1', generation_offset=0, apply_id=None):
    cfg = fixtures.base_cfg(**fixtures.api_config(DEVICE_ID=expected,
        ZENDURE_LOCAL_API_TELEMETRY_FALLBACK_ONLY=False))
    report = fixtures.payload(66, 444)
    if raw is None:
        report.pop('sn')
    else:
        report['sn'] = raw
    worker = ZendureLocalApiWorker(fixtures.ScriptedClient([report]), cfg)
    parsed = parse_local_api_report(report, worker.current_config())
    wall, mono = time.time(), time.monotonic()
    worker._publish(config_generation=worker.config_generation, worker_state='IDLE',
        latest_attempt_ok=True, last_attempt_wall_epoch=wall, last_attempt_monotonic=mono,
        last_success_wall_epoch=wall, last_success_monotonic=mono,
        successful_data=parsed, successful_data_config_generation=worker.config_generation+generation_offset,
        data_success_sequence=1, latest_parse_warning_count=len(parsed.parse_warnings))
    if apply_id is not None:
        cfg = dict(cfg, DEVICE_ID=apply_id)
    state = fixtures.fresh_state(80)
    controller, state, cfg, events = fixtures.Rc18AsyncLocalApiTests().make_controller_with_worker(worker, cfg, state)
    return controller, state, cfg, events


@pytest.mark.parametrize('raw, expected, offset, apply_id, reason', [
    (None, 'HEADUNIT-1', 0, None, 'REPORTED_ID_MISSING_OR_INVALID'),
    ('HEADUNIT-2', 'HEADUNIT-1', 0, None, 'DEVICE_ID_MISMATCH'),
    (123, '123', 0, None, 'REPORTED_ID_MISSING_OR_INVALID'),
    ('HEADUNIT-1', '', 0, None, 'EXPECTED_ID_MISSING'),
    ('HEADUNIT-1', 'HEADUNIT-1', -1, None, 'MATCHED'),
    ('HEADUNIT-1', 'HEADUNIT-1', 0, 'HEADUNIT-2', 'DEVICE_ID_MISMATCH'),
])
def test_rejected_snapshot_never_reaches_active_consumers(raw, expected, offset, apply_id, reason):
    c, s, cfg, events = make_snapshot(raw, expected=expected, generation_offset=offset, apply_id=apply_id)
    old_soc_time = s.last_soc_update_epoch
    with patch.object(s, 'update_zendure_command_property', wraps=s.update_zendure_command_property) as command, \
         patch.object(s, 'update_zendure_headunit_power', wraps=s.update_zendure_headunit_power) as power, \
         patch.object(s, 'update_zendure_battery_metrics', wraps=s.update_zendure_battery_metrics) as packs:
        assert c.update_zendure_telemetry_from_local_api_snapshot(cfg)
        command.assert_not_called(); power.assert_not_called(); packs.assert_not_called()
    assert s.battery_soc == 80 and s.last_soc_update_epoch == old_soc_time
    assert s.local_api_soc is None and s.last_local_api_update_epoch is None
    assert s.zendure_local_api_latest_attempt_ok is True
    assert not s.zendure_local_api_snapshot_valid and s.zendure_local_api_snapshot_stale
    assert s.zendure_local_api_identity_status == reason
    assert s.snapshot()['zendure_local_api_identity_status'] == reason
    assert not s.zendure_local_api_new_success_applied
    assert not any(e['event_type'] == 'local_api_snapshot_applied' for e in events.events)
    assert not c.update_zendure_telemetry_from_local_api_snapshot(cfg)


def test_matched_snapshot_preserves_http_priority_and_command_path():
    c, s, cfg, events = make_snapshot('HEADUNIT-1')
    assert c.update_zendure_telemetry_from_local_api_snapshot(cfg)
    assert s.zendure_local_api_snapshot_valid and not s.zendure_local_api_snapshot_stale
    assert s.zendure_local_api_identity_status == 'MATCHED'
    assert s.battery_soc == s.local_api_soc == 66
    assert s.actual_zendure_system_signed_power == 444
    assert s.zendure_command_smart_mode == 1
    assert s.zendure_command_input_limit_w == 500
    assert s.zendure_local_api_new_success_applied
    assert any(e['event_type'] == 'local_api_snapshot_applied' for e in events.events)
    assert not c.update_zendure_telemetry_from_local_api_snapshot(cfg)
