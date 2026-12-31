"""F09/F10: new ingestion and read-only boundary regressions."""
from contextlib import closing
import sqlite3

import pytest
from graph_core_v3 import (INT64_MIN, INT64_MAX, ENTITY_QUALITY_TARGET_VALID,
    ENTITY_QUALITY_READBACK_VALID, _entity_sample_from_unit, connect_graph_core,
    extract_system_sample, safe_int, valid_graph_timestamp)
from graph_core_v3_live import GraphCoreV3LiveSession
from graph_query_service import GraphQueryError, GraphQueryService

TS = 1782001200000


@pytest.mark.parametrize('bad', [True, False, INT64_MIN, INT64_MAX, 10**20, 'nan'])
def test_invalid_timestamp_no_fallback(bad):
    assert extract_system_sample({'measurement_epoch_ms':bad, 'epoch_s':TS/1000}) is None


def test_exact_integer_identity():
    assert safe_int(str(INT64_MAX)) == INT64_MAX
    assert safe_int(9007199254740993) == 9007199254740993
    assert safe_int(2**63) is None
    assert valid_graph_timestamp(TS) == TS
    assert extract_system_sample({'epoch_s':1e308}) is None


def test_entity_target_quality_bound_to_value():
    sample = _entity_sample_from_unit(TS, {'target_valid':True,'target_w':1e308,
        'readback_valid':True,'readback_target_w':False}, run_id=1, cycle_index=1)
    assert sample['target_dw'] is None and sample['readback_target_dw'] is None
    assert not sample['quality_flags'] & (ENTITY_QUALITY_TARGET_VALID | ENTITY_QUALITY_READBACK_VALID)


def test_grid_sparse_quality_does_not_span_contradiction(tmp_path):
    path = str(tmp_path/'live.db')
    with closing(connect_graph_core(path)) as conn:
        session = GraphCoreV3LiveSession(run_id=(1<<62)+500)
        rows = [dict(measurement_epoch_ms=TS+3000*i, grid_power_w=v, grid_power_valid=True,
                     cycle_index=i+1) for i,v in enumerate([100, float('nan'), 0])]
        assert session.write_batch(conn,path,rows)==3
        got = [tuple(x) for x in conn.execute("select start_ms,end_ms,value_code from graph_intervals where kind='GRID_DATA' order by start_ms")]
        assert got[0] == (TS,TS+3000,'VALID')
        assert got[1][0] == TS+6000 and got[1][2]=='VALID'


def test_derived_cursor_and_event_bounds(tmp_path):
    path = str(tmp_path/'db.sqlite3')
    with closing(connect_graph_core(path)):
        pass
    q = GraphQueryService(cache_max_entries=0)
    with pytest.raises(GraphQueryError):
        q.inspector(path, INT64_MAX-60000, tolerance_ms=60000)
    with pytest.raises(GraphQueryError):
        q.command_follow(path,event_id=10**30)
    with pytest.raises(GraphQueryError):
        q.command_publish_neighbors(path,event_id=10**30,start_ms=TS,end_ms=TS+1000)
    with pytest.raises(GraphQueryError):
        q.episode_comparison(path,'event:1000000000000000000000','event:2',before_ms=0,after_ms=1000)
