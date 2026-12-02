"""V18.2.0 Block 0: proof-bound historical optional Care grid charge cap."""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from graph_config_timeline import (
    backfill_entries, build_day_segments, ensure_graph_config_schema,
    overlay_from_parameters, query_timeline_rows, record_runtime_config,
)


@contextmanager
def _open_db(path):
    conn = sqlite3.connect(path)
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def _db(tmp_path):
    return tmp_path / "measurement.sqlite3"


def _config(db):
    return {"MEASUREMENT_DB_ENABLED": True, "MEASUREMENT_DB_PATH": str(db)}


def _day():
    return datetime(2026, 1, 5)


def _stamp():
    return int(_day().timestamp() * 1000)


def _old_schema(conn):
    conn.execute('''CREATE TABLE graph_config_timeline (
        effective_from_ms INTEGER PRIMARY KEY,config_control_hash TEXT NOT NULL,
        known INTEGER NOT NULL,min_soc REAL,max_soc REAL,reserve_soc REAL,
        night_start TEXT,night_end TEXT,source TEXT NOT NULL,
        care_enabled INTEGER,care_start TEXT,care_end TEXT,care_r REAL,care_n REAL,care_e REAL)''')


def test_pre_cap_migration_never_backdates_modern_optional_setting(tmp_path):
    db = _db(tmp_path)
    with _open_db(db) as conn:
        _old_schema(conn)
        conn.execute('''INSERT INTO graph_config_timeline
            (effective_from_ms,config_control_hash,known,min_soc,source,care_enabled,care_r)
            VALUES (?, 'historical', 1, 10, 'legacy', 1, 20)''', (_stamp(),))
        ensure_graph_config_schema(conn)
        ensure_graph_config_schema(conn)  # idempotent / no replay rewrite
        assert conn.execute("SELECT care_grid_cap_w,care_grid_cap_known FROM graph_config_timeline").fetchone() == (None, 0)
        assert conn.execute("SELECT value FROM measurement_meta WHERE key='graph_config_timeline_version'").fetchone()[0] == '2'
    rows,meta = query_timeline_rows(_config(db),_day(),_day()+timedelta(days=1))
    assert meta['timeline_status']=='hit'
    assert rows[0]['known'] is True  # other historical limits still known
    assert rows[0]['care_grid_cap_w'] is None
    assert rows[0]['care_grid_cap_known'] is False


def test_unmigrated_db_is_read_only_and_reports_cap_unknown(tmp_path):
    db = _db(tmp_path)
    with _open_db(db) as conn:
        _old_schema(conn)
        conn.execute('''INSERT INTO graph_config_timeline
            (effective_from_ms,config_control_hash,known,min_soc,source)
            VALUES (?, 'historical', 1, 10, 'legacy')''', (_stamp(),))
    rows,_=query_timeline_rows(_config(db),_day(),_day()+timedelta(days=1))
    assert rows[0]['care_grid_cap_known'] is False
    with _open_db(db) as conn:
        assert 'care_grid_cap_w' not in [r[1] for r in conn.execute('PRAGMA table_info(graph_config_timeline)')]


@pytest.mark.parametrize('cap,known,watts', [
    (None, True, None), (300, True, 300.0), (500.5, True, 500.5),
    (0, False, None), (True, False, None), ("500", False, None),
    (float('nan'), False, None), (2401, False, None),
])
def test_proven_cap_requires_exact_historical_key_value(cap, known, watts):
    overlay=overlay_from_parameters({'BATTERY_CARE_GRID_CHARGE_MAX_POWER_W':cap})
    assert bool(overlay['care_grid_cap_known']) is known
    assert overlay['care_grid_cap_w']==watts


def test_missing_cap_key_is_unknown_not_explicit_unlimited():
    ov=overlay_from_parameters({'BATTERY_CARE_ENABLED':True,'MIN_SOC_PERCENT':10})
    assert ov['care_grid_cap_known']==0
    assert ov['care_grid_cap_w'] is None


def test_cap_only_change_causes_distinct_historical_segments(tmp_path):
    db=_db(tmp_path)
    base={'MIN_SOC_PERCENT':10,'BATTERY_CARE_ENABLED':True,
          'BATTERY_CARE_GRID_CHARGE_MAX_POWER_W':300}
    with _open_db(db) as conn:
        assert record_runtime_config(conn,_stamp(),base)
        assert not record_runtime_config(conn,_stamp(),base)
        assert record_runtime_config(conn,_stamp()+60000,dict(base,BATTERY_CARE_GRID_CHARGE_MAX_POWER_W=None))
        assert record_runtime_config(conn,_stamp()+120000,dict(base,BATTERY_CARE_GRID_CHARGE_MAX_POWER_W=700))
    seg, _ = build_day_segments(_config(db),_day(),_day()+timedelta(days=1))
    assert len(seg)==3
    assert [x['care_grid_cap_w'] for x in seg]==[300,None,700]
    assert [x['care_grid_cap_known'] for x in seg]==[True,True,True]
    assert [x['start_minute'] for x in seg]==[0,1,2]


def test_hash_bound_legacy_backfill_keeps_cap_unknown_until_proven(tmp_path):
    db=_db(tmp_path)
    with _open_db(db) as conn:
        old={'BATTERY_CARE_ENABLED':True, 'BATTERY_CARE_GRID_TRIGGER_SOC_PERCENT':17}
        new=dict(old,BATTERY_CARE_GRID_CHARGE_MAX_POWER_W=500)
        result=backfill_entries(conn,[(_stamp(),'a'),(_stamp()+1000,'b')],{'a':old,'b':new})
        assert result['entries_inserted']==2
        result2=backfill_entries(conn,[(_stamp(),'a'),(_stamp()+1000,'b')],{'a':old,'b':new})
        assert result2['entries_inserted']==0
    seg,_ = build_day_segments(_config(db),_day(),_day()+timedelta(days=1))
    assert seg[0]['care_grid_cap_known'] is False
    assert seg[0]['care_grid_cap_w'] is None
    assert seg[1]['care_grid_cap_known'] is True
    assert seg[1]['care_grid_cap_w'] == 500
