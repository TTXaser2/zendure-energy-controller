# SPDX-License-Identifier: AGPL-3.0-or-later
"""C33: never use a minute-wide OR flag as individual SOC evidence."""
import sqlite3
from contextlib import closing

import pytest
from graph_core_v3 import connect_graph_core
from graph_core_v3_live import GraphCoreV3LiveSession
from graph_query_service import GraphQueryService
from tests.test_v14_graph_evidence_retention_wp5 import _row

TS=1782001200000


def build(tmp_path, scenarios):
    db=tmp_path/'graph.sqlite3'
    rows=[]
    for minute, samples in enumerate(scenarios):
        for index,(value,valid) in enumerate(samples):
            row=_row(TS+minute*60000+index*3000,len(rows)+1)
            row['zendure_soc_percent']=value
            row['soc_valid']=valid
            rows.append(row)
    with closing(connect_graph_core(db)) as conn:
        GraphCoreV3LiveSession(run_id=(1<<62)+120).write_batch(conn,str(db),rows)
    return db


def query(db, fast=False):
    service=GraphQueryService(cache_max_entries=0)
    if fast:
        return service.storage_day_status(str(db),TS,TS+600000)['points']
    return service.compatibility_points(str(db),TS,TS+600000)[0]


@pytest.mark.parametrize('fast',[False,True])
def test_actual_last_sample_not_minute_or_flag(tmp_path,fast):
    scenarios=[[(60,True),(61,False)],[(62,True),(63,None)],[(64,False),(65,True)],[(66,True),(None,True)],[(67,False)],[(0,True)]]
    db=build(tmp_path,scenarios)
    points=query(db,fast)
    assert [p['soc'] for p in points]==[61,63,65,66,67,0]
    assert [p['soc_valid'] for p in points]==[False,None,True,None,False,True]
    assert [p['data_status'] for p in points]==['ungültig','nicht bewertet','gültig','nicht bewertet','ungültig','gültig']


@pytest.mark.parametrize('fast',[False,True])
def test_retained_minute_without_raw_no_new_positive_assertion(tmp_path,fast):
    db=build(tmp_path,[[(60,True),(61,None)],[(62,True),(63,True)],[(64,True)],[(65,False)]])
    with closing(sqlite3.connect(db)) as conn, conn:
        conn.execute('DELETE FROM measurement_raw')
    before=db.read_bytes()
    points=query(db,fast)
    assert [p['soc'] for p in points]==[61,63,64,65]
    assert [p['soc_valid'] for p in points]==[None,None,True,False]
    assert db.read_bytes()==before


@pytest.mark.parametrize('fast',[False,True])
def test_old_open_valid_interval_cannot_override_negative_raw_bit(tmp_path,fast):
    db=build(tmp_path,[[(60,True),(61,None)]])
    with closing(sqlite3.connect(db)) as conn, conn:
        conn.execute("UPDATE graph_intervals SET end_ms=NULL WHERE kind='ZENDURE_SOC_DATA' AND value_code='VALID'")
    points=query(db,fast)
    assert points[0]['soc']==61
    assert points[0]['soc_valid'] is None
