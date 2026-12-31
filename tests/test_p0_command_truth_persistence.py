# SPDX-License-Identifier: AGPL-3.0-or-later
"""Independent local-payload oracle through the actual CSV writer (no device ACK)."""
import csv
import json
from copy import deepcopy
from types import SimpleNamespace

import pytest
from measurement_v4 import MeasurementV4Logger, build_v4_row
from state import ControllerState
from tests.test_measurement_v4_writer import base_config, base_row
from tests.test_p0_command_integrity_regression import configure, cycle
from tests.test_p0_staged_preparation_dispatch import live, calls, command
from tests.test_p0_neutral_observation_span import clock
from tests.test_v18_3_wp2_integrated_command_transport import forbid_real_http


@pytest.mark.parametrize('profile', ['standard', 'extended'])
@pytest.mark.parametrize('sign', [1, -1])
@pytest.mark.parametrize('case', ['reversal', 'active', 'partial'])
def test_actual_local_payloads_persist_in_both_profiles(tmp_path, profile, sign, case):
    start = sign if case == 'active' else -sign
    c, s, cfg, b, _ = live(start * 1200, start * 1187)
    configure(cfg, sign, 1300)
    cfg.update(base_config(str(tmp_path), profile))
    c.csv_logger = MeasurementV4Logger()
    if case == 'partial':
        b.client.publish.side_effect = [SimpleNamespace(rc=4), SimpleNamespace(rc=0)]
    try:
        cycle(c, s, cfg, 101)
        with clock(102):
            s.record_graph_point(300)
        c.csv_logger.log(cfg, s.graph_history[-1])
    finally:
        c.csv_logger.close()
    file, = tmp_path.glob('*.csv')
    with file.open(newline='') as f:
        first, second = list(csv.DictReader(f, delimiter=';'))
    expected = ([('input_limit' if sign > 0 else 'output_limit', '1300')]
                if case == 'active' else [('input_limit', '0'), ('output_limit', '0')])
    assert calls(b) == expected
    event, = json.loads(first['command_dispatch_records_json'])
    assert [(r['field'], str(r['value'])) for r in event['receipts']] == expected
    assert event['event_id'] == s.graph_history[-2]['command_publish_event_id']
    assert all(r['dispatch_sequence_id'] == event['dispatch_sequence_id'] for r in event['receipts'])
    assert all(type(r['connection_generation']) is int and type(r['headunit_generation']) is int for r in event['receipts'])
    assert first['command_dispatch_session_id'] == second['command_dispatch_session_id']
    assert len(first['command_dispatch_session_id']) == 32
    assert first['command_effective_w'] == second['command_effective_w'] == ''
    if case == 'partial':
        assert first['command_dispatch_truth'] == 'LOCAL_FAILURE_OR_UNKNOWN'
        assert first['command_sent_w'] == '' and event['signed_issued_w'] is None
        assert [r['status'] for r in event['receipts']] == ['OUTCOME_UNKNOWN', 'LOCAL_ACCEPTED']
    else:
        assert first['command_dispatch_truth'] == 'LOCAL_POWER_ACCEPTED'
        assert float(first['command_sent_w']) == (sign * 1300 if case == 'active' else 0)
    assert second['command_dispatch_truth'] == 'NO_OPERATION'
    assert second['command_dispatch_records_json'] == second['command_sent_w'] == ''


def test_multiple_receipts_order_and_invalid_projection(tmp_path):
    c, s, cfg, b, _ = live(500, 500)
    command(c, 650, 101)
    command(c, 800, 102)
    with clock(103):
        s.record_graph_point(300)
    raw = s.graph_history[-1]
    row = build_v4_row(cfg, raw)
    assert calls(b) == [('input_limit', '650'), ('input_limit', '800')]
    assert row['command_dispatch_truth'] == 'MULTIPLE_OPERATIONS'
    assert row['command_sent_w'] == ''
    assert [r['signed_issued_w'] for r in json.loads(row['command_dispatch_records_json'])] == [650, 800]
    # Malformed evidence must not become an accepted scalar or leak free-form context.
    bad = deepcopy(raw)
    bad['command_dispatch_records'][0]['receipts'][0]['value'] = 'PRIVATE_CONTEXT'
    result = build_v4_row(cfg, bad)
    assert result['command_dispatch_truth'] == 'INVALID_EVIDENCE'
    assert result['command_dispatch_records_json'] == result['command_sent_w'] == ''
    too_many = deepcopy(raw)
    too_many['command_dispatch_records'] *= 17
    assert build_v4_row(cfg, too_many)['command_dispatch_truth'] == 'INVALID_EVIDENCE'
    overflow = deepcopy(raw)
    overflow['command_dispatch_truth'] = 'TRUNCATED'
    assert build_v4_row(cfg, overflow)['command_sent_w'] == ''
    assert len(json.loads(build_v4_row(cfg, overflow)['command_dispatch_records_json'])) == 2


def test_unknown_old_row_and_fresh_session_are_distinct(tmp_path):
    old = build_v4_row(base_config(str(tmp_path)), base_row())
    assert old['command_dispatch_truth'] == old['command_dispatch_session_id'] == old['command_dispatch_records_json'] == ''
    a, b = ControllerState(), ControllerState()
    assert a._command_dispatch_session_id != b._command_dispatch_session_id


@pytest.mark.parametrize('profile', ['standard', 'extended'])
def test_replay_profile_uses_actual_extended_fields_not_receipt_json(tmp_path, profile):
    from tools.replay_core import analyze_files
    c, s, cfg, b, _ = live(1200, 1187)
    configure(cfg, 1, 1300)
    cfg.update(base_config(str(tmp_path), profile))
    c.csv_logger = MeasurementV4Logger()
    try:
        cycle(c, s, cfg, 101)
    finally:
        c.csv_logger.close()
    file, = tmp_path.glob('*.csv')
    with file.open(newline='') as f:
        row = next(csv.DictReader(f, delimiter=';'))
    assert json.loads(row['command_dispatch_records_json'])
    result = analyze_files([str(file)])
    assert result['v4_analysis']['profile'] == profile
