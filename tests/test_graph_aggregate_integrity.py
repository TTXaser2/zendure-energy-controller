"""F09/F10: invalid minute arithmetic must not destroy valid raw evidence."""
from contextlib import closing
import sqlite3

import pytest

from graph_core_v3 import connect_graph_core
from graph_core_v3_live import GraphCoreV3LiveSession
from graph_evidence import RetentionError, purge_highres
from graph_query_service import GraphQueryService
from measurement_db import MeasurementDbWriter
from tools.rebuild_graph_core_v3 import rebuild
from tests.test_v14_graph_evidence_retention_wp5 import _row, _unit, _write_v4

TS = 1782001200000


def rows(sign):
    result = []
    for i, power in enumerate((sign * 5e17, sign * 5e17, -sign * 5e17, 103)):
        unit = dict(_unit(), actual_power_w=power)
        row = _row(TS + i * 3000, i + 1, [unit])
        row.update(grid_power_w=power, pv_power_w=100+i, pv_power_valid=True)
        result.append(row)
    return result


@pytest.mark.parametrize('sign', [1, -1])
@pytest.mark.parametrize('source', ['live', 'rebuild'])
def test_aggregate_overflow_preserves_raw_and_neighbor_series(tmp_path, sign, source):
    path = tmp_path / 'graph.db'
    data = rows(sign)
    if source == 'live':
        with closing(connect_graph_core(path)) as conn:
            session = GraphCoreV3LiveSession()
            assert session.write_batch(conn, str(path), data[:1]) == 1
            assert session.write_batch(conn, str(path), data[1:]) == 3
    else:
        csv = tmp_path / 'measurement.csv'
        _write_v4(csv, data)
        before = csv.read_bytes()
        rebuild([csv], path, progress_every=0)
        assert csv.read_bytes() == before
    with closing(sqlite3.connect(path)) as conn:
        assert conn.execute('select count(*) from measurement_raw').fetchone()[0] == 4
        raw = conn.execute('select grid_power_dw from measurement_raw order by ts_ms').fetchall()
        assert raw == [(sign*5000000000000000000,), (sign*5000000000000000000,), (-sign*5000000000000000000,), (1030,)]
        assert conn.execute('select grid_power_dw_count,grid_power_dw_sum,pv_power_dw_count,pv_power_dw_sum from measurement_1min').fetchone() == (4,None,4,4060)
        entity_id = conn.execute("select entity_id from graph_entities where entity_type='ZENDURE_UNIT'").fetchone()[0]
        assert conn.execute('select count(*) from measurement_entity_raw where entity_id=?',(entity_id,)).fetchone()[0] == 4
        assert conn.execute('select power_dw_count,power_dw_sum,soc_tenths_percent_count from measurement_entity_1min where entity_id=?',(entity_id,)).fetchone() == (4,None,4)
        for entity in (None,entity_id):
            segment = conn.execute("select status,quality from graph_availability_segments where entity_id is ? and series_id=? and resolution='1min' and status='GAP'",(entity,'grid_power_w' if entity is None else 'power_w')).fetchall()
            assert segment == [('GAP','INT64_SUM_OVERFLOW')]
        with pytest.raises(RetentionError,match='RETENTION_LONGTERM_COVERAGE_INCOMPLETE'):
            purge_highres(conn,from_ms=TS,to_ms=TS+9000,operation_id='overflow',reason='TEST',entity_ids=[entity_id])
        assert conn.execute('select count(*) from measurement_raw').fetchone()[0] == 4
        assert conn.execute('select count(*) from graph_retention_ledger').fetchone()[0] == 0
    query=GraphQueryService(cache_max_entries=0)
    evidence=query.evidence(str(path),TS,TS+9000,series_ids=['grid_power_w','pv_power_w'],resolution='1min')['series']
    assert evidence['grid_power_w'][0]['status']=='GAP'
    assert evidence['grid_power_w'][0]['quality']=='INT64_SUM_OVERFLOW'
    assert evidence['pv_power_w'][0]['status']=='AVAILABLE'
    assert query.evidence(str(path),TS,TS+9000,series_ids=['grid_power_w'],resolution='highres')['series']['grid_power_w'][0]['status']=='AVAILABLE'


def test_live_timestamp_reject_count_and_run_end(tmp_path):
    path = str(tmp_path/'graph.db')
    writer = MeasurementDbWriter()
    try:
        data = rows(1)[:1]
        data[0]['grid_power_w']=100
        invalid = dict(data[0], measurement_epoch_ms='invalid', cycle_id=99)
        assert writer._flush(path, [data[0],invalid])
        status = writer.status()
        assert status['measurement_db_rows_written']==1
        assert status['measurement_db_rows_rejected_invalid_timestamp']==1
        assert status['measurement_db_rows_dropped']==1
        assert 'INVALID_TIMESTAMP' in status['measurement_db_reason']
        with closing(sqlite3.connect(path)) as conn:
            assert conn.execute('select last_cycle_index,end_ms from graph_runs').fetchone()==(1,TS)
        previous_success=status['measurement_db_last_success_epoch_s']
        assert writer._flush(path,[invalid])
        status=writer.status()
        assert status['measurement_db_rows_rejected_invalid_timestamp']==2
        assert status['measurement_db_last_success_epoch_s']==previous_success
        assert status['measurement_db_status']=='skipped'
        with closing(sqlite3.connect(path)) as conn:
            assert conn.execute('select count(*) from measurement_raw').fetchone()[0]==1
            assert conn.execute('select last_cycle_index,end_ms from graph_runs').fetchone()==(1,TS)
    finally:
        writer.close()


def test_entity_only_overflow_does_not_authorize_retention(tmp_path):
    path=tmp_path/'graph.db'
    data=rows(1)
    for i,row in enumerate(data):
        row['grid_power_w']=100+i
    with closing(connect_graph_core(path)) as conn:
        assert GraphCoreV3LiveSession().write_batch(conn,str(path),data)==4
        entity_id,stable_id=conn.execute("select entity_id,stable_id from graph_entities where entity_type='ZENDURE_UNIT'").fetchone()
        with pytest.raises(RetentionError,match='RETENTION_LONGTERM_COVERAGE_INCOMPLETE'):
            purge_highres(conn,from_ms=TS,to_ms=TS+9000,operation_id='entity-overflow',reason='TEST',entity_ids=[entity_id])
        assert conn.execute('select count(*) from measurement_entity_raw').fetchone()[0]==4
        assert conn.execute('select count(*) from measurement_raw').fetchone()[0]==4
    query=GraphQueryService(cache_max_entries=0)
    result=query.entity_overview(str(path),TS,TS+9000,stable_ids=[stable_id],series_ids=['power_w','soc_percent'],resolution='1min')['entities'][stable_id]['series']
    assert result['power_w']==[None]
    assert result['soc_percent']==[51.0]
    assert query.overview(str(path),TS,TS+9000,series_ids=['grid_power_w'],resolution='1min')['series']['grid_power_w']==[101.5]


def test_overflow_rebuild_conflicts_with_prior_retention(tmp_path):
    old=tmp_path/'old.db'
    data=rows(1)
    with closing(connect_graph_core(old)) as conn:
        normal=[_row(TS+i*3000,i+1,[_unit()]) for i in range(4)]
        GraphCoreV3LiveSession().write_batch(conn,str(old),normal)
        purge_highres(conn,from_ms=TS,to_ms=TS+9000,operation_id='prior',reason='TEST')
    source=tmp_path/'new.csv';_write_v4(source,data)
    before=source.read_bytes();old_before=old.read_bytes()
    with pytest.raises(RetentionError,match='RETENTION_REPLAY_AGGREGATE_OVERFLOW'):
        rebuild([source],tmp_path/'candidate.db',legacy_db=old,progress_every=0)
    assert source.read_bytes()==before
    assert old.read_bytes()==old_before


def test_enqueue_invalid_timestamp_is_explicitly_counted(tmp_path):
    writer=MeasurementDbWriter()
    try:
        result=writer.enqueue({'MEASUREMENT_DB_ENABLED':True,'MEASUREMENT_DB_PATH':str(tmp_path/'graph.db')}, {'measurement_epoch_ms':'invalid'})
        assert result['measurement_db_rows_rejected_invalid_timestamp']==1
        assert result['measurement_db_rows_dropped']==1
        assert 'INVALID_TIMESTAMP' in result['measurement_db_reason']
        assert not (tmp_path/'graph.db').exists()
    finally:
        writer.close()
