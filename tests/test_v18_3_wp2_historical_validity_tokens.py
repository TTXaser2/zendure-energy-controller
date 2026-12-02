# SPDX-License-Identifier: AGPL-3.0-or-later
"""C31/C33: malformed Zendure validity is neither positive nor negative proof."""
from contextlib import closing
import json
import sqlite3

import pytest
from graph_core_v3 import (connect_graph_core, QUALITY_ZENDURE_POWER_VALID,
                           QUALITY_ZENDURE_SOC_VALID, ENTITY_QUALITY_POWER_VALID,
                           ENTITY_QUALITY_SOC_VALID)
from graph_core_v3_live import GraphCoreV3LiveSession
from graph_query_service import GraphQueryService
from tools.rebuild_graph_core_v3 import rebuild
from tests.test_v14_graph_evidence_retention_wp5 import _row, _unit, _write_v4

TS = 1782001200000


@pytest.mark.parametrize('path',['live','rebuild'])
def test_invalid_or_unrecognized_tokens_never_invent_quality(tmp_path, path):
    # A new minute for each observation gives one representative raw sample.
    # Use strings shared by CSV and in-memory ingestion; numeric malformed
    # flags are exercised separately in the live entity/aggregate test.
    tokens = ['1','UNKNOWN','0','1.0','0.0','2','valid','invalid','']
    expected = [True,None,False,True,False,None,True,False,None]
    rows=[]
    for i, token in enumerate(tokens):
        row=_row(TS+i*60000,i+1)
        row['soc_valid']=token; row['actual_zendure_power_valid']=token
        row['zendure_soc_percent']=55+i
        rows.append(row)
    db=tmp_path/'graph.sqlite3'
    if path=='live':
        with closing(connect_graph_core(db)) as conn:
            GraphCoreV3LiveSession(run_id=(1<<62)+155).write_batch(conn,str(db),rows)
    else:
        src=tmp_path/'measurement.csv';_write_v4(src,rows)
        rebuild([src],db,reset=True,progress_every=0)
    before=db.read_bytes()
    with closing(sqlite3.connect(db)) as conn:
        flags=conn.execute('SELECT quality_flags FROM measurement_raw ORDER BY ts_ms').fetchall()
        for bit in (QUALITY_ZENDURE_SOC_VALID,QUALITY_ZENDURE_POWER_VALID):
            assert [bool(x[0]&bit) for x in flags]==[x is True for x in expected]
        for kind in ('ZENDURE_SOC_DATA','ZENDURE_POWER_DATA'):
            intervals=conn.execute('SELECT start_ms,end_ms,value_code FROM graph_intervals WHERE kind=? ORDER BY start_ms',(kind,)).fetchall()
            for i,value in enumerate(expected):
                ts=TS+i*60000
                codes=[code for start,end,code in intervals if start<=ts and (end is None or ts<end)]
                assert codes==([] if value is None else ['VALID' if value else 'INVALID']), (kind,tokens[i],codes)
    svc=GraphQueryService(cache_max_entries=0)
    points=svc.storage_day_status(str(db),TS,TS+600000)['points']
    assert [p['soc_valid'] for p in points]==expected
    assert [p['soc'] for p in points]==list(range(55,64))
    assert db.read_bytes()==before


@pytest.mark.parametrize('value',[2,-1,float('nan'),float('inf'),1.5,{},'unrecognized'])
def test_malformed_numeric_and_entity_validity_cannot_be_positive(tmp_path,value):
    unit=_unit('SYNTHETIC-UNIT');unit['soc_valid']=value;unit['power_valid']=value
    row=_row(TS,1,units=[unit]);row['soc_valid']=value;row['actual_zendure_power_valid']=value
    db=tmp_path/'graph.sqlite3'
    with closing(connect_graph_core(db)) as conn:
        GraphCoreV3LiveSession(run_id=(1<<62)+156).write_batch(conn,str(db),[row])
        system=conn.execute('SELECT quality_flags FROM measurement_raw').fetchone()[0]
        entity=conn.execute('SELECT quality_flags FROM measurement_entity_raw').fetchone()[0]
        assert not system&(QUALITY_ZENDURE_POWER_VALID|QUALITY_ZENDURE_SOC_VALID)
        assert not entity&(ENTITY_QUALITY_POWER_VALID|ENTITY_QUALITY_SOC_VALID)
        assert not conn.execute("SELECT 1 FROM graph_intervals WHERE kind IN ('ZENDURE_SOC_DATA','ZENDURE_POWER_DATA')").fetchone()
