import sqlite3
import pytest
from graph_primary_limit_history import (DAY_MS, LimitObservation, ensure_primary_limit_schema,
    query_primary_limits, record_primary_limits, WINDOW_SQL, MAX_WINDOW_ROWS)

MIN=LimitObservation(12.5,'MODBUS_DISCHARGE_FLOOR','a'*64,1_000_000_000,30_000_000_000)
MAX=LimitObservation(90,'DISPLAY_CONFIG','b'*64)

@pytest.fixture
def db():
    conn=sqlite3.connect(':memory:')
    try:
        yield conn
    finally:
        conn.close()

def add(db, t, low=MIN, high=MAX, *, run=1, mono=None):
    record_primary_limits(db,run_id=run,ts_ms=t,monotonic_ns=mono if mono is not None else t*1_000_000,
                          minimum=low,maximum=high,max_gap_ms=3000)

def vals(db, times, kind):
    return [x['value_percent'] if x else None for x in query_primary_limits(db,times)['limits'][kind]]

def test_legacy_reads_do_not_create_schema_and_migration_is_idempotent(db):
    assert query_primary_limits(db,[1000])['status']=='UNKNOWN_HISTORY'
    assert db.execute('SELECT count(*) FROM sqlite_master').fetchone()[0]==0
    ensure_primary_limit_schema(db); ensure_primary_limit_schema(db)
    assert vals(db,[1000],'MAX')==[None]

def test_independent_limits_and_no_fabricated_historical_or_future_values(db):
    ensure_primary_limit_schema(db);add(db,1000,None,MAX);add(db,2000,MIN,None)
    assert vals(db,[999,1000,1500,2000,2001],'MIN')==[None,None,None,12.5,None]
    assert vals(db,[999,1000,1500,2000,2001],'MAX')==[None,90,None,None,None]

def test_coalescing_ends_and_restarts_without_extending_unknown_gap(db):
    ensure_primary_limit_schema(db)
    add(db,1000);add(db,2000);add(db,3000,None,MAX);add(db,4000)
    assert db.execute('SELECT count(*) FROM primary_limit_intervals').fetchone()[0]==3
    assert vals(db,[1000,2000,3000,4000,4001],'MIN')==[12.5,12.5,None,12.5,None]
    assert vals(db,[1000,2000,3000,4000,4001],'MAX')==[90,90,90,90,None]
    assert query_primary_limits(db,[2000])['limits']['MIN'][0]['observed_from_ms']==1000

def test_invalid_value_source_receipt_or_binding_is_unknown(db):
    ensure_primary_limit_schema(db)
    for i, invalid in enumerate((LimitObservation(100,MIN.source,MIN.binding_sha256,0),LimitObservation(float('nan'),MIN.source,MIN.binding_sha256,0),LimitObservation(10,'unknown',MIN.binding_sha256,0),LimitObservation(10,MIN.source,'secret',0),LimitObservation(10,MIN.source,MIN.binding_sha256,None),LimitObservation(10,MIN.source,MIN.binding_sha256,9_000_000_000))):
        add(db,1000+i,invalid,None)
    assert db.execute('SELECT count(*) FROM primary_limit_intervals').fetchone()[0]==0

def test_gap_identity_and_run_boundaries(db):
    ensure_primary_limit_schema(db);add(db,1000);add(db,9000);add(db,10000,LimitObservation(12.5,MIN.source,'c'*64,MIN.receipt_monotonic_ns,MIN.valid_until_monotonic_ns));add(db,11000,run=2)
    assert vals(db,[1000,2000,9000,9500,10000,10500,11000],'MIN')==[12.5,None,12.5,None,12.5,None,12.5]

def test_clock_overlap_fails_closed_and_input_order_preserved(db):
    ensure_primary_limit_schema(db);add(db,1000);add(db,2000);add(db,1500,run=2,mono=9_000_000_000)
    assert vals(db,[2000,1500,1000,999],'MIN')==[12.5,None,12.5,None]

def test_atomic_rollback(db):
    ensure_primary_limit_schema(db);db.commit();add(db,1000);db.rollback()
    assert vals(db,[1000],'MIN')==[None]

def test_bounded_query_index_and_budget(db):
    ensure_primary_limit_schema(db)
    plan=db.execute('EXPLAIN QUERY PLAN '+WINDOW_SQL,('MIN',0,10000,1000,5001)).fetchall()
    assert any('SEARCH' in r[-1] and 'primary_limit_window_idx' in r[-1] for r in plan)
    db.executemany('INSERT INTO primary_limit_intervals VALUES(?,?,?,?,?,?,?,?,?,?,?)', [('MIN',i,1000,1001,10,MIN.source,MIN.binding_sha256,1000000000,0,1000000000,0) for i in range(MAX_WINDOW_ROWS+1)])
    p=query_primary_limits(db,[1000]);assert p['status']=='LIMIT_EXCEEDED' and p['limits']['MIN']==[None] and p['limited_kinds']==['MIN']
    with pytest.raises(ValueError):query_primary_limits(db,[0,2*DAY_MS+1])

def test_utc_day_bound_for_long_constant_run(db):
    ensure_primary_limit_schema(db)
    for t in range(1000,DAY_MS+4000,3000):add(db,t,None,MAX)
    assert db.execute("SELECT count(*) FROM primary_limit_intervals WHERE kind='MAX'").fetchone()[0]==2
    assert vals(db,[1000,DAY_MS+1000],'MAX')==[90,90]


def test_new_receipt_after_expiry_does_not_bridge_unobserved_gap(db):
    ensure_primary_limit_schema(db)
    add(db,1000,LimitObservation(10,MIN.source,MIN.binding_sha256,0,1_500_000_000),None)
    add(db,3000,LimitObservation(10,MIN.source,MIN.binding_sha256,2_500_000_000,4_000_000_000),None)
    add(db,5000,LimitObservation(10,MIN.source,MIN.binding_sha256,2_500_000_000,4_000_000_000),None)
    assert vals(db,[1000,2000,3000,4000,5000],'MIN')==[10,None,10,None,None]
