# SPDX-License-Identifier: AGPL-3.0-or-later
"""P0-C: raw sample evidence, live/rebuild parity, legacy and retention."""
import csv
from contextlib import closing
import sqlite3

from graph_core_v3 import (PROTECTION_RAW_COLUMNS, connect_graph_core,
                           decode_protection_sample, encode_protection_sample)
from graph_core_v3_live import GraphCoreV3LiveSession
from graph_evidence import purge_highres
from graph_query_service import GraphQueryService
from measurement_v4_contract import (P0_PROTECTION_BOOL_FIELDS,
                                     P0_PROTECTION_FIELDS,
                                     P0_PROTECTION_NUMBER_FIELDS,
                                     P0_PROTECTION_TEXT_FIELDS)
from tools.rebuild_graph_core_v3 import rebuild

TS = 1_782_000_000_000


def observations():
    return {
        **dict.fromkeys(P0_PROTECTION_BOOL_FIELDS, False),
        **dict.fromkeys(P0_PROTECTION_NUMBER_FIELDS, 0),
        **dict.fromkeys(P0_PROTECTION_TEXT_FIELDS, 'UNKNOWN'),
        'protection_demand_mode': 'FIXED_DISCHARGE',
        'protection_manual_requested_signed_w': -300.5,
        'protection_manual_execution_status': 'BLOCKED',
        'protection_manual_execution_reason': 'LATE_EFFECT_GUARD',
        'protection_manual_attention_required': True,
        'protection_incident_persistence': 'DEGRADED',
    }


def row(ts, cycle, **extra):
    return {'measurement_epoch_ms': ts, 'cycle_index': cycle,
            'grid_power_w': 120, 'grid_power_valid': True, **extra}


def live(path, rows):
    conn = connect_graph_core(path)
    try:
        return GraphCoreV3LiveSession().write_batch(conn, str(path), rows)
    finally:
        conn.close()


def inspect(path, ts):
    return GraphQueryService().inspector(str(path), ts, series_ids=['grid_power_w'], tolerance_ms=0)['protection_observation']


def write_csv(path, rows):
    fields = ['measurement_epoch_ms', 'cycle_index', 'grid_power_w', 'grid_power_valid'] + P0_PROTECTION_FIELDS
    with path.open('w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fields, delimiter=';')
        writer.writeheader()
        writer.writerows(rows)


def test_exact_live_sample_and_unknown_neighbor(tmp_path):
    path = tmp_path / 'graph.sqlite'
    values = observations()
    assert live(path, [row(TS, 1, **values), row(TS + 3000, 2)]) == 2
    actual = inspect(path, TS)
    assert actual == {'sample_ms': TS, 'values': values, 'scope': 'RECORDED_RAW_SAMPLE_ONLY'}
    assert set(inspect(path, TS + 3000)['values']) == set(P0_PROTECTION_FIELDS)
    assert all(v is None for v in inspect(path, TS + 3000)['values'].values())
    assert inspect(path, TS + 1000)['sample_ms'] is None
    assert all(v is None for v in inspect(path, TS + 1000)['values'].values())


def test_no_duplicate_rewrite(tmp_path):
    path = tmp_path / 'graph.sqlite'
    assert live(path, [row(TS, 1, **observations())]) == 1
    assert live(path, [row(TS, 1, protection_manual_requested_signed_w=999)]) == 0
    assert inspect(path, TS)['values'] == observations()


def test_old_v3_readonly_and_additive_migration(tmp_path):
    path = tmp_path / 'old.sqlite'
    assert live(path, [row(TS, 1)]) == 1
    with closing(sqlite3.connect(path)) as conn, conn:
        for column in PROTECTION_RAW_COLUMNS:
            conn.execute(f'ALTER TABLE measurement_raw DROP COLUMN {column}')
    original = path.read_bytes()
    assert all(v is None for v in inspect(path, TS)['values'].values())
    assert path.read_bytes() == original
    assert live(path, [row(TS + 3000, 2, **observations())]) == 1
    assert all(v is None for v in inspect(path, TS)['values'].values())
    assert inspect(path, TS + 3000)['values'] == observations()
    with closing(sqlite3.connect(path)) as conn, conn:
        assert conn.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'


def test_live_csv_rebuild_parity_and_legacy(tmp_path):
    values = observations()
    rows = [row(TS, 1), row(TS + 3000, 2, **values)]
    direct, rebuilt = tmp_path / 'live.sqlite', tmp_path / 'rebuild.sqlite'
    assert live(direct, rows) == 2
    src = tmp_path / 'v4.csv'
    write_csv(src, rows)
    rebuild([src], rebuilt, progress_every=0)
    assert inspect(rebuilt, TS) == inspect(direct, TS)
    assert inspect(rebuilt, TS + 3000) == inspect(direct, TS + 3000)


def test_invalid_values_do_not_become_observations():
    values = decode_protection_sample(encode_protection_sample({
        'protection_demand_current': 'bad',
        'protection_critical_need_seen': '0',
        'protection_manual_requested_signed_w': float('nan'),
        'protection_manual_config_bounded_signed_w': 1e308,
        'protection_manual_target_soc': True,
        'protection_observed_ac_signed_w': 0,
        'protection_manual_execution_reason': 'arbitrary text/secret',
    }))
    assert values['protection_critical_need_seen'] is False
    assert values['protection_observed_ac_signed_w'] == 0
    assert all(v is None for k, v in values.items() if k not in {
        'protection_critical_need_seen', 'protection_observed_ac_signed_w'})


def test_retention_and_rebuild_do_not_resurrect_protection(tmp_path):
    path, rebuilt = tmp_path / 'live.sqlite', tmp_path / 'rebuild.sqlite'
    rows = [row(TS, 1, **observations()), row(TS + 60000, 2)]
    assert live(path, rows) == 2
    conn = connect_graph_core(path)
    try:
        purge_highres(conn, from_ms=TS, to_ms=TS, operation_id='p0-test', reason='TEST')
    finally:
        conn.close()
    assert inspect(path, TS)['sample_ms'] is None
    src = tmp_path / 'v4.csv'
    write_csv(src, rows)
    rebuild([src], rebuilt, legacy_db=path, progress_every=0)
    assert inspect(rebuilt, TS)['sample_ms'] is None
    assert all(v is None for v in inspect(rebuilt, TS)['values'].values())


def _follow_fixture(path, *, legacy=False):
    from tests.test_v14_graph_query_service_wp3 import _row
    first = _row(TS, seq=1, pub=1)
    first.update(observations())
    # Repeated publish id on next cycle is the same command, not a new event.
    second = _row(TS+3000, seq=2, pub=1)
    second['command_publish_epoch_s'] = TS/1000
    third = _row(TS+6000, seq=3, pub=2)
    third.update(observations(), protection_manual_requested_signed_w=999)
    conn = connect_graph_core(path)
    try:
        session = GraphCoreV3LiveSession(run_id=10001)
        session.write_batch(conn, str(path), [first, second, third])
        event = conn.execute("SELECT event_id FROM graph_command_events WHERE event_type='PUBLISHED' ORDER BY ts_ms,event_id LIMIT 1").fetchone()[0]
        if legacy:
            with conn:
                for column in PROTECTION_RAW_COLUMNS:
                    conn.execute(f'ALTER TABLE measurement_raw DROP COLUMN {column}')
    finally:
        conn.close()
    return event


def test_follow_protection_is_aligned_and_censored(tmp_path):
    path = tmp_path / 'follow.sqlite'
    event = _follow_fixture(path)
    before = path.read_bytes()
    payload = GraphQueryService().command_follow(str(path), event_id=event, before_ms=0, after_ms=15000)
    timeline = payload['timeline']
    assert payload['window']['censored_by_next_publish'] is True
    assert timeline['timestamps_ms'] == [TS, TS+3000]
    obs = timeline['protection_observation']
    assert obs['scope'] == 'RECORDED_RAW_SAMPLE_ONLY'
    assert obs['format'] == 'columnar_v1'
    assert obs['values'] == {key: [value, None] for key, value in observations().items()}
    assert path.read_bytes() == before
    assert payload['meta']['effectiveness_from_publish_alone'] is False
    assert payload['meta']['effectiveness_from_direction_alone'] is False


def test_follow_legacy_schema_stays_readonly_and_unknown(tmp_path):
    path = tmp_path / 'legacy.sqlite'
    event = _follow_fixture(path, legacy=True)
    before = path.read_bytes()
    timeline = GraphQueryService().command_follow(str(path), event_id=event, before_ms=0, after_ms=15000)['timeline']
    assert timeline['timestamps_ms'] == [TS, TS+3000]
    assert timeline['protection_observation']['values'] == {key: [None, None] for key in P0_PROTECTION_FIELDS}
    assert path.read_bytes() == before


def test_follow_protection_respects_retention(tmp_path):
    path = tmp_path / 'follow.sqlite'
    event = _follow_fixture(path)
    conn = connect_graph_core(path)
    try:
        purge_highres(conn, from_ms=TS, to_ms=TS, operation_id='p0-follow', reason='TEST')
    finally:
        conn.close()
    timeline = GraphQueryService().command_follow(str(path), event_id=event, before_ms=0, after_ms=15000)['timeline']
    assert timeline['timestamps_ms'] == [TS+3000]
    assert timeline['protection_observation']['values'] == {key: [None] for key in P0_PROTECTION_FIELDS}
