# SPDX-License-Identifier: AGPL-3.0-or-later
"""Exercise the standalone 7D projection against the actual Graph producer."""
import csv
import io
import json
from contextlib import closing
from datetime import datetime
import sqlite3
import zipfile

import pytest
from graph_core_v3 import (connect_graph_core, SYSTEM_SERIES_BY_ID,
                           QUALITY_GRID_VALID, QUALITY_ZENDURE_POWER_VALID,
                           QUALITY_ZENDURE_SOC_VALID, QUALITY_PRIMARY_POWER_VALID,
                           QUALITY_PRIMARY_SOC_VALID)
from graph_core_v3_live import GraphCoreV3LiveSession
from measurement_v4_contract import P0_PROTECTION_FIELDS
from tools import zec_battery_care_7d_readonly as bc
from version import APP_BUILD_ID, APP_VERSION

TS = int(datetime.fromisoformat('2026-12-03T08:00:00+01:00').timestamp() * 1000)


def sample(ts, cycle, power, **extras):
    return {'measurement_epoch_ms': ts, 'cycle_index': cycle,
            'zendure_soc_percent': 12.3, 'zendure_soc_valid': True,
            'zendure_actual_power_w': power, 'zendure_actual_power_valid': True,
            'grid_power_w': -123.4, 'grid_power_valid': True,
            'second_battery_power_w': -50.5, 'second_battery_power_valid': True,
            'second_battery_soc_percent': 60.5, 'second_battery_soc_valid': True,
            'target_final_w': 321.1, 'target_final_reason': 'BATTERY_CARE_RESERVE',
            'operating_mode': 'FIXED_CHARGE', 'grid_power_source': 'SMA_SPEEDWIRE',
            'zendure_actual_power_source': 'HTTP', 'zendure_soc_source': 'HTTP',
            'second_battery_source': 'MODBUS',
            '_graph_config_hash': 'hash-current', '_graph_config_overlay': {
                'care_enabled': 1, 'care_start': '10-15', 'care_end': '03-15',
                'care_r': 20, 'care_n': 15, 'care_e': 12}, **extras}


def make_db(tmp_path, rows, *, other_run=None):
    db = tmp_path / 'graph.sqlite3'
    with closing(connect_graph_core(db)) as conn:
        assert GraphCoreV3LiveSession(run_id=1234).write_batch(conn, str(db), rows) == len(rows)
        if other_run:
            assert GraphCoreV3LiveSession(run_id=1235).write_batch(conn, str(db), other_run) == len(other_run)
    return db


def run_export(tmp_path, db):
    out = tmp_path / 'out'
    before = db.read_bytes()
    assert bc.main(['--root', str(tmp_path), '--db', str(db), '--output-dir', str(out),
                    '--from','2026-12-03T07:59', '--until','2026-12-03T08:05']) == 0
    assert db.read_bytes() == before
    with zipfile.ZipFile(next(out.glob('*.zip'))) as z:
        assert z.testzip() is None
        def get(name):
            return z.read(next(n for n in z.namelist() if n.endswith('/'+name))).decode()
        report = json.loads(get('report.json'))
        raw = list(csv.DictReader(io.StringIO(get('sqlite_graph_points.csv'))))
        daily = list(csv.DictReader(io.StringIO(get('daily_summary.csv'))))
        v4 = list(csv.DictReader(io.StringIO(get('v4_command_and_effect_points.csv'))))
    return report, raw, daily, v4


def test_contract_parity():
    assert tuple(P0_PROTECTION_FIELDS) == bc.P0_PROTECTION_FIELDS
    for dest, series in {'soc_percent':'zendure_soc_percent', 'zendure_target_power_w':'target_final_w',
                         'zendure_actual_power_w':'zendure_actual_power_w', 'grid_power_w':'grid_power_w',
                         'primary_soc_percent':'primary_soc_percent', 'primary_power_w':'primary_power_w'}.items():
        spec = SYSTEM_SERIES_BY_ID[series]
        assert bc.V3_NUMERIC_COLUMNS[dest] == spec.column
        assert spec.scale == 10
    for field, mask in {'grid_valid': QUALITY_GRID_VALID, 'zendure_actual_power_valid': QUALITY_ZENDURE_POWER_VALID,
                        'soc_valid': QUALITY_ZENDURE_SOC_VALID, 'primary_power_valid': QUALITY_PRIMARY_POWER_VALID,
                        'primary_soc_valid': QUALITY_PRIMARY_SOC_VALID}.items():
        assert (1 << bc.V3_VALIDITY_BITS[field][0]) == mask


def test_actual_v3_scaling_provenance_and_invalid_intervals(tmp_path):
    first = sample(TS, 1, 1200.5, protection_manual_requested_signed_w=-321.1,
                   protection_manual_attention_required=False,
                   protection_manual_execution_status='BLOCKED')
    second = sample(TS+3000, 2, 9999, zendure_actual_power_valid=False, grid_power_valid=False)
    third = sample(TS+6000, 3, 0, grid_power_w=0)
    fourth = sample(TS+9000, 4, None)
    db = make_db(tmp_path, [first, second, third, fourth])
    report, raw, daily, _ = run_export(tmp_path, db)
    assert report['sqlite_core_usable']
    assert report['sqlite_graph']['sqlite_backend'] == 'V3_SCALED_RAW'
    assert report['controller_expected'] is None
    assert report['sqlite_graph']['recorded_run_identity_available_rows'] == 4
    assert raw[0]['app_version'] == APP_VERSION
    assert raw[0]['build_id'] == APP_BUILD_ID
    assert raw[0]['run_id'] == '1234'
    assert raw[0]['config_provenance'] == 'KNOWN_TIMELINE_AT_SAMPLE'
    assert raw[0]['config_control_hash'] == 'hash-current'
    assert raw[0]['care_r_hist'] == '20.0'
    assert raw[0]['mode'] == 'FIXED_CHARGE'
    assert raw[0]['control_reason'] == 'BATTERY_CARE_RESERVE'
    assert raw[0]['grid_power_source'] == 'SMA_SPEEDWIRE'
    assert raw[0]['zendure_actual_power_source'] == 'HTTP'
    assert raw[0]['zendure_soc_source'] == 'HTTP'
    assert raw[0]['second_battery_source'] == 'MODBUS'
    assert float(raw[0]['soc_percent']) == 12.3
    assert float(raw[0]['zendure_actual_power_w']) == 1200.5
    assert float(raw[0]['zendure_target_power_w']) == 321.1
    assert float(raw[0]['grid_power_w']) == -123.4
    assert float(raw[0]['primary_power_w']) == -50.5
    assert raw[0]['protection_manual_attention_required'] == 'False'
    assert raw[0]['protection_manual_requested_signed_w'] == '-321.1'
    assert raw[1]['protection_manual_attention_required'] == ''
    assert raw[1]['zendure_actual_power_valid'] == 'False'
    assert raw[2]['zendure_actual_power_w'] == '0.0'
    assert raw[3]['zendure_actual_power_w'] == raw[3]['zendure_actual_power_valid'] == ''
    assert daily[0]['date'] == '2026-12-03'
    assert daily[0]['source'] == 'V3_SCALED_RAW'
    assert float(daily[0]['valid_power_interval_s']) == 6
    assert float(daily[0]['observed_charge_kwh']) == pytest.approx(1200.5*3/3600000, abs=.00005)
    assert float(daily[0]['observed_discharge_kwh']) == 0
    assert float(daily[0]['valid_grid_interval_s']) == 6
    assert float(daily[0]['soc_below_r_s']) == 9


def test_run_boundary_and_unknown_policy(tmp_path):
    first = sample(TS, 1, -500, target_final_w=0, _graph_config_hash='', _graph_config_overlay=None)
    second = sample(TS+3000, 1, 0, _graph_config_hash='', _graph_config_overlay=None)
    db = make_db(tmp_path, [first], other_run=[second])
    report, raw, daily, _ = run_export(tmp_path, db)
    assert report['sqlite_graph']['reserve_graph_candidates'] == {'RUN_BOUNDARY_BEFORE_CONCLUSION': 1}
    assert all(r['care_enabled_hist'] == r['care_r_hist'] == '' for r in raw)
    assert daily[0]['observed_charge_kwh'] == daily[0]['observed_discharge_kwh'] == ''
    assert daily[0]['soc_below_r_s'] == ''
    assert float(daily[0]['observed_interval_s']) == 0


def test_legacy_v3_columns_and_v4_fallback_date(tmp_path):
    db = make_db(tmp_path, [sample(TS, 1, None), sample(TS+3000, 2, None)])
    with closing(sqlite3.connect(db)) as conn, conn:
        for field in P0_PROTECTION_FIELDS:
            col = field + '_x10' if field in bc.P0_PROTECTION_NUMBER_FIELDS else field
            conn.execute(f'ALTER TABLE measurement_raw DROP COLUMN {col}')
    logs = tmp_path/'logs'; logs.mkdir()
    with (logs/'zendure_measurements_v4_20261203T070000Z.csv').open('w', newline='') as f:
        fields = ['schema_version','measurement_epoch_ms','zendure_soc_percent','zendure_soc_valid','zendure_soc_fresh',
                  'zendure_actual_power_w','zendure_actual_power_valid','zendure_actual_power_fresh',
                  'config_control_hash','protection_manual_attention_required','protection_manual_requested_signed_w']
        w = csv.DictWriter(f, fieldnames=fields, delimiter=';'); w.writeheader()
        for i in range(2):
            w.writerow(dict(schema_version=4,measurement_epoch_ms=TS+3000*i,zendure_soc_percent=10,
                            zendure_soc_valid=1,zendure_soc_fresh=1,zendure_actual_power_w=900,
                            zendure_actual_power_valid=1,zendure_actual_power_fresh=1,config_control_hash='different',
                            protection_manual_attention_required=0,protection_manual_requested_signed_w=0))
    report, raw, daily, v4 = run_export(tmp_path, db)
    assert not report['sqlite_core_usable']
    assert report['daily_recalculation']['daily_source'] == 'V4_VALID_FRESH'
    assert all(r[f] == '' for r in raw for f in P0_PROTECTION_FIELDS)
    assert daily[0]['date'] == '2026-12-03'
    assert daily[0]['soc_below_r_s'] == ''
    assert v4[0]['protection_manual_attention_required'] == 'False'
    assert v4[0]['protection_manual_requested_signed_w'] == '0.0'


def test_v2_native_watts_no_scale_and_invalid_power(tmp_path):
    db = tmp_path/'legacy.sqlite'
    with closing(sqlite3.connect(db)) as conn, conn:
        conn.execute('CREATE TABLE measurement_raw(ts_ms INTEGER PRIMARY KEY, soc_percent REAL, soc_valid INTEGER, grid_power_w REAL, grid_valid INTEGER, zendure_actual_power_w REAL, zendure_actual_power_valid INTEGER)')
        for i, val, flag in [(0, 321.5, 1), (1, 9999, 0), (2, 0, 1)]:
            conn.execute('INSERT INTO measurement_raw VALUES(?,?,?,?,?,?,?)',(TS+i*3000,50,1,100,1,val,flag))
    report, raw, daily, _ = run_export(tmp_path, db)
    assert report['sqlite_graph']['sqlite_backend'] == 'V2_LEGACY_RAW'
    assert raw[0]['zendure_actual_power_w'] == '321.5'
    assert raw[1]['zendure_actual_power_valid'] == 'False'
    assert float(daily[0]['valid_power_interval_s']) == 3
    assert float(daily[0]['observed_charge_kwh']) == pytest.approx(321.5*3/3600000, abs=.00005)
