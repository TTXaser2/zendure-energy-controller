"""CP437 baseline and future focused F09/F10 regression, synthetic DBs only."""
from contextlib import closing
from datetime import datetime
import sqlite3

import pytest
from starlette.responses import JSONResponse
from graph_core_v3 import (
    INT64_MIN, INT64_MAX, QUALITY_GRID_VALID, QUALITY_PRIMARY_POWER_VALID,
    QUALITY_PRIMARY_SOC_VALID, QUALITY_PV_VALID, QUALITY_HOUSE_VALID,
    QUALITY_CONTROL_GRID_SMOOTHED_VALID, QUALITY_ZENDURE_SOC_VALID,
    encode_scaled, extract_system_sample, connect_graph_core,
)
from graph_core_v3_live import GraphCoreV3LiveSession
from graph_query_service import GraphQueryService, GraphQueryError
from measurement_db import MeasurementDbWriter, ensure_schema, write_points, extract_measurement_point, query_graph_points
from tools.rebuild_graph_core_v3 import rebuild
from tests.test_v14_graph_core_v3_wp1 import _write_v4
from web_ui import _graph_point_from_row

TS = 1782001200000


def row(i=0, value=100, **kw):
    return dict(measurement_epoch_ms=TS+3000*i, grid_power_w=value, grid_power_valid=True,
                zendure_soc_percent=60, zendure_soc_valid=True, cycle_index=i+1, **kw)


@pytest.mark.parametrize('bad', [1e308, -1e308, float('nan'), float('inf'), -float('inf'), True, False, 'invalid', 10**400])
def test_scaled_invalid(bad):
    assert encode_scaled(bad, scale=10) is None


@pytest.mark.parametrize('value,expected', [(0,0), ('-125.5',-1255), (1e9,10**10), ('0',0)])
def test_scaled_valid(value, expected):
    assert encode_scaled(value, scale=10) == expected


@pytest.mark.parametrize('field,flag,bit,column', [
    ('grid_power_w', 'grid_power_valid', QUALITY_GRID_VALID, 'grid_power_dw'),
    ('second_battery_power_w', 'second_battery_power_valid', QUALITY_PRIMARY_POWER_VALID, 'primary_power_dw'),
    ('second_battery_soc_percent', 'second_battery_soc_valid', QUALITY_PRIMARY_SOC_VALID, 'primary_soc_tenths_percent'),
    ('pv_power_w', 'pv_power_valid', QUALITY_PV_VALID, 'pv_power_dw'),
    ('house_power_w', 'house_power_valid', QUALITY_HOUSE_VALID, 'house_power_dw'),
    ('control_grid_power_smoothed_w', 'control_grid_power_smoothed_valid', QUALITY_CONTROL_GRID_SMOOTHED_VALID, 'control_grid_power_smoothed_dw'),
])
def test_invalid_clears_corresponding_bit(field, flag, bit, column):
    item = row()
    item.update({field:float('nan'),flag:True})
    sample = extract_system_sample(item)
    assert sample[column] is None
    assert not sample['quality_flags'] & bit
    assert sample['quality_flags'] & QUALITY_ZENDURE_SOC_VALID
    assert sample['zendure_soc_tenths_percent'] == 600


def test_true_zero_remains_valid():
    sample = extract_system_sample(row(value=0))
    assert sample['grid_power_dw']==0 and sample['quality_flags'] & QUALITY_GRID_VALID


def test_writer_mixed_batch(tmp_path):
    db = str(tmp_path/'mixed.sqlite3')
    writer = MeasurementDbWriter()
    try:
        assert writer._flush(db,[row(0,100)])
        assert writer._flush(db,[row(1,101),row(2,1e308),row(3,103)])
        assert writer.status()['measurement_db_rows_written']==4
    finally:
        writer.close()
    with closing(sqlite3.connect(db)) as conn:
        got=conn.execute('select grid_power_dw,zendure_soc_tenths_percent,quality_flags from measurement_raw order by ts_ms').fetchall()
        assert [x[0] for x in got]==[1000,1010,None,1030]
        assert [x[1] for x in got]==[600]*4
        assert [bool(x[2]&QUALITY_GRID_VALID) for x in got]==[True,True,False,True]
        assert conn.execute('select grid_power_dw_count,grid_power_dw_sum from measurement_1min').fetchone()==(3,3040)
        assert conn.execute('pragma integrity_check').fetchone()==('ok',)


def test_rebuild_mixed_csv(tmp_path):
    source=tmp_path/'v4.csv'
    db=tmp_path/'rebuilt.sqlite3'
    items=[dict(row(i,v),schema_version=4) for i,v in enumerate([101,1e308,103])]
    _write_v4(source,items)
    before=source.read_bytes()
    report=rebuild([source],db,progress_every=0)
    assert report['rows_imported']==3 and report['invalid_numeric_fields']['grid_power_w']==1
    assert source.read_bytes()==before
    with closing(sqlite3.connect(db)) as conn:
        assert conn.execute('select grid_power_dw from measurement_raw order by ts_ms').fetchall()==[(1010,),(None,),(1030,)]
        assert conn.execute('select grid_power_dw_count,grid_power_dw_sum from measurement_1min').fetchone()==(2,2040)


def test_legacy_v2_historical_inf_readonly(tmp_path):
    db=tmp_path/'legacy.sqlite3'
    with closing(sqlite3.connect(db)) as conn:
        conn.row_factory=sqlite3.Row
        ensure_schema(conn)
        write_points(conn,[extract_measurement_point(row(0,0))])
        # Represent historical data already written by the old codec.
        conn.execute('update measurement_1min set grid_avg_w=?,grid_min_w=?,grid_max_w=?',(float('inf'),)*3)
        conn.commit()
    before=db.read_bytes()
    pts,meta=query_graph_points({'MEASUREMENT_DB_PATH':str(db)},datetime.fromtimestamp(TS/1000),datetime.fromtimestamp((TS+60000)/1000))
    assert db.read_bytes()==before
    assert len(pts)==1 and meta['db_status']=='hit'
    assert pts[0]['grid_power_w'] is None
    assert JSONResponse(pts).status_code==200


@pytest.mark.parametrize('adapter', [extract_measurement_point,_graph_point_from_row])
def test_legacy_adapters_nonfinite(adapter):
    value=adapter(row(0,'inf'))
    assert value['grid_power_w'] is None
    assert JSONResponse(value).status_code==200


@pytest.mark.parametrize('method', ['overview','entity_overview','config_timeline','compatibility_points','storage_day_status','evidence','episode_triggers'])
def test_query_rejects_out_of_sqlite_range(tmp_path, method):
    db=tmp_path/'v3.sqlite3'
    with closing(connect_graph_core(db)):
        pass
    q=GraphQueryService(cache_max_entries=0)
    before=db.read_bytes()
    with pytest.raises(GraphQueryError):
        getattr(q,method)(str(db),10**20,10**20+1000)
    assert db.read_bytes()==before


def test_inspector_rejects_out_of_sqlite_range(tmp_path):
    db=tmp_path/'v3.sqlite3'
    with closing(connect_graph_core(db)):
        pass
    with pytest.raises(GraphQueryError):
        GraphQueryService(cache_max_entries=0).inspector(str(db),10**20)


def test_actual_sqlite_failure_rolls_back(tmp_path):
    db=tmp_path/'v3.sqlite3'
    with closing(connect_graph_core(db)) as conn:
        session=GraphCoreV3LiveSession(run_id=(1<<62)+500)
        assert session.write_batch(conn,str(db),[row(0,100)])==1
        conn.execute(f"CREATE TRIGGER reject_third BEFORE INSERT ON measurement_raw WHEN NEW.ts_ms={TS+6000} BEGIN SELECT RAISE(ABORT,'test_write_failure'); END")
        conn.commit()
        with pytest.raises(sqlite3.IntegrityError,match='test_write_failure'):
            session.write_batch(conn,str(db),[row(1,101),row(2,102)])
        assert [tuple(r) for r in conn.execute('select grid_power_dw from measurement_raw')]==[(1000,)]
        conn.execute('drop trigger reject_third'); conn.commit()
        assert session.write_batch(conn,str(db),[row(1,101),row(2,102)])==2
        assert [tuple(r) for r in conn.execute('select grid_power_dw from measurement_raw order by ts_ms')]==[(1000,),(1010,),(1020,)]
