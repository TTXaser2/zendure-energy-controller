# SPDX-License-Identifier: AGPL-3.0-or-later
"""C33: bounded compatibility projection and actual retention quality."""
from contextlib import closing

import pytest
from graph_core_v3 import connect_graph_core
from graph_evidence import purge_highres
from graph_query_service import GraphQueryService
from tests.test_v18_3_wp2_v3_soc_quality import build, query, TS


def test_projection_avoids_rescanning_and_copying_columns(monkeypatch):
    n = 2881
    timestamps = [TS + i * 60000 for i in range(n)]
    reads = [0]
    copies = [0]
    class Interval(dict):
        def __getitem__(self, key):
            if key == 'start_ms': reads[0] += 1
            return super().__getitem__(key)
    class Column(list):
        def __iter__(self):
            copies[0] += 1
            return super().__iter__()
    items = []
    for t in timestamps:
        for k,v in [('OPERATING_MODE','HOLD'),('CONTROL_REASON','TEST'),('LIMITER','CROSS_CHARGE')]:
            items.append(Interval(kind=k,start_ms=t,end_ms=t+60000,value_code=v))
    payload = dict(timestamps_ms=timestamps, sample_timestamps_ms=timestamps,
                   series={'zendure_soc_percent':Column([60]*n)}, sample_soc_validity=[True]*n,
                   intervals={'items':items})
    service=GraphQueryService(cache_max_entries=0)
    monkeypatch.setattr(service,'overview',lambda *a,**kw:payload)
    points,_=service.compatibility_points('no-db',timestamps[0],timestamps[-1])
    assert len(points)==n and all(p['soc']==60 and p['cross_charge_limited'] for p in points)
    assert reads[0] <= 3*(len(items)+n)
    assert copies[0] <= 1


def test_projection_preserves_overlap_and_half_open_boundaries(monkeypatch):
    times=[TS+1000,TS+2000,TS+3000,TS+4000,TS+5000]
    items=[dict(kind=k,start_ms=TS+a,end_ms=None if b is None else TS+b,value_code=v)
           for k,a,b,v in [('OPERATING_MODE',0,None,'HOLD'),('LIMITER',0,4000,'CROSS_CHARGE'),
                           ('OPERATING_MODE',1000,3000,'SAFE_STATE'),('LIMITER',1000,5000,'CROSS_CHARGE'),
                           ('LIMITER',2000,4000,'NIGHT_RESERVE_SOC'),('OPERATING_MODE',2000,3000,'NIGHT_DISCHARGE')]]
    s=GraphQueryService(cache_max_entries=0)
    monkeypatch.setattr(s,'overview',lambda *a,**kw:dict(timestamps_ms=times,series={},intervals={'items':items}))
    pts,_=s.compatibility_points('no-db',TS,TS+6000)
    assert [p['mode'] for p in pts]==['SAFE_STATE','NIGHT_DISCHARGE','HOLD','HOLD','HOLD']
    assert [p['cross_charge_limited'] for p in pts]==[True,True,True,True,False]
    assert [p['night_reserve_active'] for p in pts]==[False,True,True,False,False]


@pytest.mark.parametrize('fast',[False,True])
def test_real_retention_keeps_unknown_and_explicit_negative_distinct(tmp_path,fast):
    db=build(tmp_path,[[(60,True),(61,None)],[(62,True),(63,True)],[(64,True)],[(65,False)]])
    with closing(connect_graph_core(db)) as conn:
        r=purge_highres(conn,from_ms=TS,to_ms=TS+4*60000-1,operation_id='CP141-actual-purge',reason='SYNTHETIC_TEST')
        assert r['system_rows_deleted']==6
        assert conn.execute('SELECT COUNT(*) FROM measurement_raw').fetchone()[0]==0
        assert conn.execute('SELECT COUNT(*) FROM measurement_1min').fetchone()[0]==4
        assert conn.execute('SELECT COUNT(*) FROM graph_retention_ledger').fetchone()[0]==1
    before=db.read_bytes()
    points=query(db,fast)
    assert [p['soc'] for p in points]==[61,63,64,65]
    assert [p['soc_valid'] for p in points]==[None,None,True,False]
    assert db.read_bytes()==before
