# SPDX-License-Identifier: AGPL-3.0-or-later
"""C33: explicit SOC validity is independent of a retained numeric value."""
from contextlib import closing
from datetime import datetime
import sqlite3
from unittest.mock import patch

import pytest
from measurement_db import extract_measurement_point, ensure_schema, write_points, query_graph_points
from web_ui import _graph_point_from_row, build_soc_day_payload

TS = 1782001200000


@pytest.mark.parametrize('flags,value,expected,status', [
    ({'zendure_soc_valid':'0'}, 71, 0, 'ungültig'),
    ({'soc_valid':False}, 71, 0, 'ungültig'),
    ({'zendure_soc_valid':'false','soc_valid':True}, 71, 0, 'ungültig'),
    ({'zendure_soc_valid':'1'}, 0, 1, 'gültig'),
    ({'zendure_soc_valid':'true'}, None, None, 'nicht bewertet'),
    ({'zendure_soc_valid':'0'}, None, 0, 'ungültig'),
    ({'zendure_soc_valid':''}, 71, None, 'nicht bewertet'),
    ({}, 71, None, 'nicht bewertet'),
    ({'zendure_soc_valid':'unrecognized'}, 71, None, 'nicht bewertet'),
])
def test_legacy_import_and_csv_adapter(flags,value,expected,status):
    row={'measurement_epoch_ms':TS,'zendure_soc_percent':value,**flags}
    db=extract_measurement_point(row)
    csv=_graph_point_from_row(row)
    assert db['soc_percent']==csv['soc']==value
    assert db['soc_valid']==expected
    assert db['data_status']==csv['data_status']==status
    assert csv['soc_valid'] is (None if expected is None else bool(expected))


def test_v2_read_only_preserves_explicit_invalid_and_unknown(tmp_path):
    path=tmp_path/'legacy.sqlite3'
    with closing(sqlite3.connect(path)) as conn, conn:
        ensure_schema(conn)
        rows=[extract_measurement_point({'measurement_epoch_ms':TS+i*60000,'zendure_soc_percent':71,**flags}) for i,flags in enumerate([{'zendure_soc_valid':False},{},{'zendure_soc_valid':True},{'zendure_soc_valid':False}])]
        write_points(conn,rows)
        # Reproduce already persisted historical contradiction, without rewriting
        # it when the current read-only adapter is queried.
        conn.execute("UPDATE measurement_1min SET data_status_last='gültig' WHERE bucket_start_ms=?",(TS,))
        conn.execute("UPDATE measurement_1min SET data_status_last='nicht bewertet',soc_valid_last=0,soc_last_percent=NULL WHERE bucket_start_ms=?",(TS+180000,))
    before=path.read_bytes()
    points,meta=query_graph_points({'MEASUREMENT_DB_PATH':str(path)},datetime.fromtimestamp(TS/1000),datetime.fromtimestamp((TS+200000)/1000))
    assert meta['db_backend']=='v2'
    assert [p['data_status'] for p in points]==['ungültig','nicht bewertet','gültig','nicht bewertet']
    assert [p['soc_valid'] for p in points]==[False,None,True,None]
    assert path.read_bytes()==before


@pytest.mark.parametrize('source',['sqlite','csv'])
def test_legacy_day_bootstrap_never_promotes_unknown(source):
    today=datetime.now().replace(hour=0,minute=0,second=0,microsecond=0)
    rows=[_graph_point_from_row({'measurement_epoch_ms':int(today.timestamp()*1000)+i*60000,'zendure_soc_percent':71,**flag}) for i,flag in enumerate([{'zendure_soc_valid':False},{},{'zendure_soc_valid':True}])]
    with patch('web_ui._soc_day_cache',{}), patch('web_ui.query_graph_points',return_value=(rows if source=='sqlite' else [],{})), patch('web_ui._graph_points_from_measurements',return_value=rows):
        result=build_soc_day_payload({}, {})
    assert [p['valid'] for p in result['points']]==[False,False,True]
    assert [p['data_status'] for p in result['points']]==['ungültig','nicht bewertet','gültig']


PROVENANCE_FIELDS = ('zendure_actual_power_source', 'zendure_soc_source', 'zendure_actual_power_valid')


def _provenance(point):
    return tuple(point.get(key) for key in PROVENANCE_FIELDS)


@pytest.mark.parametrize('flags,power,expected', [
    ({'zendure_actual_power_source':'ZENDURE_HTTP','zendure_soc_source':'ZENDURE_MQTT','zendure_actual_power_valid':'1'}, 0, ('ZENDURE_HTTP','ZENDURE_MQTT',True)),
    ({'zendure_actual_power_source':'ZENDURE_MQTT','zendure_soc_source':'ZENDURE_HTTP','zendure_actual_power_valid':'0'}, 321, ('ZENDURE_MQTT','ZENDURE_HTTP',False)),
    ({'zendure_actual_power_source':'ZENDURE_MIXED','zendure_soc_source':'UNKNOWN','zendure_actual_power_valid':'true'}, None, ('ZENDURE_MIXED','UNKNOWN',None)),
    ({'zendure_telemetry_source':'ZENDURE_MQTT','raw_grid_source':'SHELLY'}, 321, (None,None,None)),
    ({'zendure_actual_power_source':'arbitrary text','zendure_soc_source':'SHELLY','zendure_actual_power_valid':'invalid'}, None, (None,None,False)),
])
def test_legacy_sources_are_independent_recorded_evidence(flags,power,expected):
    row={'measurement_epoch_ms':TS,'zendure_actual_power_w':power,'zendure_soc_percent':65,**flags}
    assert _provenance(extract_measurement_point(row))==expected
    assert _provenance(_graph_point_from_row(row))==expected


def test_v2_provenance_roundtrip_and_out_of_order(tmp_path):
    path=tmp_path/'legacy.sqlite3'
    base={'measurement_epoch_ms':TS,'zendure_actual_power_w':0,'zendure_soc_percent':65,
          'zendure_soc_valid':'1','zendure_actual_power_valid':'1','zendure_actual_power_source':'ZENDURE_MQTT','zendure_soc_source':'ZENDURE_HTTP'}
    later={**base,'measurement_epoch_ms':TS+1000,'zendure_actual_power_source':'ZENDURE_HTTP','zendure_soc_source':'ZENDURE_MQTT','zendure_actual_power_valid':'0'}
    missing={**base,'measurement_epoch_ms':TS+60000,'zendure_actual_power_source':'','zendure_soc_source':'','zendure_actual_power_valid':''}
    with closing(sqlite3.connect(path)) as conn, conn:
        ensure_schema(conn)
        write_points(conn,[extract_measurement_point(row) for row in (base,later,missing)])
    cfg={'MEASUREMENT_DB_PATH':str(path)}
    start,end=datetime.fromtimestamp(TS/1000),datetime.fromtimestamp((TS+119000)/1000)
    before=path.read_bytes()
    points,_=query_graph_points(cfg,start,end)
    assert [_provenance(p) for p in points]==[('ZENDURE_HTTP','ZENDURE_MQTT',False),(None,None,None)]
    assert path.read_bytes()==before
    with closing(sqlite3.connect(path)) as conn, conn:
        write_points(conn,[extract_measurement_point(base)])
        assert conn.execute('SELECT zendure_actual_power_source,zendure_soc_source,zendure_actual_power_valid FROM measurement_raw WHERE ts_ms=?',(TS,)).fetchone()==('ZENDURE_MQTT','ZENDURE_HTTP',1)
    points,_=query_graph_points(cfg,start,end)
    assert _provenance(points[0])==(None,None,None)


def test_v2_old_schema_read_and_nullable_upgrade(tmp_path):
    path=tmp_path/'legacy.sqlite3'
    with closing(sqlite3.connect(path)) as conn, conn:
        ensure_schema(conn)
        write_points(conn,[extract_measurement_point({'measurement_epoch_ms':TS,'zendure_actual_power_w':42,'zendure_soc_percent':71,'zendure_soc_valid':'1'})])
        for table,suffix in [('measurement_raw',''),('measurement_1min','_last')]:
            for field in PROVENANCE_FIELDS:
                conn.execute(f'ALTER TABLE {table} DROP COLUMN {field}{suffix}')
    before=path.read_bytes()
    cfg={'MEASUREMENT_DB_PATH':str(path)}
    start,end=datetime.fromtimestamp(TS/1000),datetime.fromtimestamp((TS+59000)/1000)
    points,_=query_graph_points(cfg,start,end)
    assert _provenance(points[0])==(None,None,None)
    assert points[0]['zendure_actual_power_w']==42
    assert path.read_bytes()==before
    with closing(sqlite3.connect(path)) as conn, conn:
        ensure_schema(conn)
        assert conn.execute('SELECT zendure_actual_power_source,zendure_soc_source,zendure_actual_power_valid FROM measurement_raw').fetchone()==(None,None,None)
    points,_=query_graph_points(cfg,start,end)
    assert _provenance(points[0])==(None,None,None)
    assert points[0]['soc_valid'] is True
