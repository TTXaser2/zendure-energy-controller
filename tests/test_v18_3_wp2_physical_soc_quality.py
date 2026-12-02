# SPDX-License-Identifier: AGPL-3.0-or-later
"""C33: each physical unit has its own historical SOC evidence."""
from contextlib import closing
from datetime import datetime, timedelta
import sqlite3

import pytest
from graph_core_v3 import connect_graph_core
from graph_core_v3_live import GraphCoreV3LiveSession
from graph_history_runtime import query_storage_day_history
from graph_query_service import GraphQueryService
from tests.test_v14_existing_history_integration_wp6 import _row,_config
from tests.test_v18_3_wp2_v3_soc_quality import TS


def fixture(tmp_path):
    db=tmp_path/'graph.sqlite3'
    rows=[]
    # The aggregate remains valid throughout; A and B are independent.
    scenarios=[[(50,1,70,1),(51,0,71,1)],[(52,None,72,1)],[(0,1,73,None)],[(54,1,74,1),(None,1,75,1)]]
    for minute,samples in enumerate(scenarios):
        for i,(a,av,b,bv) in enumerate(samples):
            units=[{'device_id':'UNIT-A','display_name':'A','soc_percent':a,'soc_valid':av,'actual_power_w':1,'power_valid':1},
                   {'device_id':'UNIT-B','display_name':'B','soc_percent':b,'soc_valid':bv,'actual_power_w':1,'power_valid':1}]
            rows.append(_row(TS+minute*60000+i*3000,len(rows)+1,units=units))
    with closing(connect_graph_core(db)) as conn:
        GraphCoreV3LiveSession(run_id=(1<<62)+123).write_batch(conn,str(db),rows)
    return db


@pytest.mark.parametrize('purged',[False,True])
def test_individual_minute_evidence_not_aggregate_or_other_unit(tmp_path,purged):
    db=fixture(tmp_path)
    if purged:
        with closing(sqlite3.connect(db)) as conn,conn:
            conn.execute('DELETE FROM measurement_entity_raw')
    before=db.read_bytes()
    start=datetime.fromtimestamp(TS/1000).replace(hour=0,minute=0,second=0,microsecond=0)
    for fast in (False,True):
        points=query_storage_day_history(_config(db),start,start+timedelta(days=1),status_fast=fast)['points']
        assert [p['zendure_unit_1_soc'] for p in points]==[51,52,0,54]
        assert [p['zendure_unit_2_soc'] for p in points]==[71,72,73,75]
        assert [p['zendure_unit_1_soc_valid'] for p in points]==[None,None,True,None]
        assert [p['zendure_unit_2_soc_valid'] for p in points]==([None,True,None,None] if purged else [True,True,None,True])
    assert db.read_bytes()==before


def test_opt_in_quality_is_separate_from_original_query_cache(tmp_path):
    db=fixture(tmp_path)
    service=GraphQueryService()
    old=service.entity_overview(str(db),TS,TS+600000,series_ids=['soc_percent'],resolution='1min')
    qualified=service.entity_overview(str(db),TS,TS+600000,series_ids=['soc_percent'],resolution='1min',include_storage_soc_quality=True)
    a=next(x for x in qualified['entities'].values() if x['entity']['source_identity']=='UNIT-A')
    assert a['sample_soc_validity']==[None,None,True,None]
    assert all('sample_soc_validity' not in x for x in old['entities'].values())
    again=service.entity_overview(str(db),TS,TS+600000,series_ids=['soc_percent'],resolution='1min')
    assert all('sample_soc_validity' not in x for x in again['entities'].values())
