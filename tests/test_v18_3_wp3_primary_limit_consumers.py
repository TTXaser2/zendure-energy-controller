from datetime import datetime,timedelta
import os
import time
from pathlib import Path
from contextlib import contextmanager
from graph_core_v3 import connect_graph_core
from graph_core_v3_live import GraphCoreV3LiveSession
from graph_primary_limit_history import LimitObservation
from graph_query_service import GraphQueryService
from graph_history_runtime import _v3_storage_day
from tests.test_v14_graph_evidence_retention_wp5 import _row

MIN=LimitObservation(19,'MODBUS_DISCHARGE_FLOOR','a'*64,1_000_000_000,60_000_000_000)
MAX=LimitObservation(90,'DISPLAY_CONFIG','b'*64)

def write(path,records):
    conn=connect_graph_core(path)
    try:
        rows=[]
        for i,(t,lo,hi) in enumerate(records):
            rows.append(dict(_row(t,i+1),measurement_monotonic_ns=(i+1)*3_000_000_000,primary_soc_percent=55,
                             _graph_primary_limits=(lo,hi,8000)))
        GraphCoreV3LiveSession(run_id=2**62+1).write_batch(conn,str(path),rows)
    finally:conn.close()

def test_minute_overview_status_and_inspector_use_actual_sample_not_bucket_start(tmp_path):
    path=tmp_path/'a5.sqlite3';base=1_782_000_000_000//60000*60000
    first=base+1000;last=base+4000
    write(path,[(first,MIN,MAX),(last,None,MAX)])
    svc=GraphQueryService(cache_max_entries=0)
    p=svc.overview(str(path),base,base+60000,series_ids=['primary_soc_percent'],resolution='1min')
    assert p['timestamps_ms']==[base]
    assert p['primary_limits']['sample_timestamps_ms']==[last]
    assert p['primary_limits']['limits']['MIN']==[None]
    assert p['primary_limits']['limits']['MAX'][0]['value_percent']==90
    point=svc.storage_day_status(str(path),base,base+60000)['points'][0]
    assert point['epoch_ms']==base and point['primary_limits']['sample_epoch_ms']==last
    assert point['primary_limits']['minimum'] is None
    assert point['primary_limits']['maximum']['value_percent']==90
    compat,_=svc.compatibility_points(str(path),base,base+60000);assert compat[0]['primary_limits']==point['primary_limits']
    p=svc.inspector(str(path),first,tolerance_ms=0);assert p['primary_limits']['minimum']['value_percent']==19
    assert svc.inspector(str(path),base+100,tolerance_ms=0)['primary_limits'] is None

def test_no_historical_fallback_and_read_only(tmp_path):
    path=tmp_path/'legacy.sqlite3';base=1_782_000_000_000
    write(path,[(base,None,None)])
    before=path.read_bytes();svc=GraphQueryService(cache_max_entries=0)
    p=svc.storage_day_status(str(path),base-1000,base+60000)['points'][0]['primary_limits']
    assert p['minimum'] is None and p['maximum'] is None
    assert path.read_bytes()==before

@contextmanager
def tz(value):
    prev=os.environ.get('TZ');os.environ['TZ']=value;time.tzset()
    try:yield
    finally:
        if prev is None:os.environ.pop('TZ',None)
        else:os.environ['TZ']=prev
        time.tzset()

def test_autumn_dst_repeated_hour_retains_distinct_sample_evidence(tmp_path):
    with tz('Europe/Berlin'):
        day=datetime(2026,10,25);fold0=datetime(2026,10,25,2,30,fold=0);fold1=datetime(2026,10,25,2,30,fold=1)
        a=int(fold0.timestamp()*1000);b=int(fold1.timestamp()*1000);assert b-a==3600000
        path=tmp_path/'fold.sqlite3';write(path,[(a,MIN,MAX),(b,None,LimitObservation(80,'DISPLAY_CONFIG','b'*64))])
        payload=_v3_storage_day({'MEASUREMENT_DB_PATH':str(path)},day,day+timedelta(days=1),status_fast=True,include_physical_units=False)
        pts=payload['points'];assert len(pts)==2 and pts[0]['minute']==pts[1]['minute']==150
        assert [p['primary_limits']['sample_epoch_ms'] for p in pts]==[a,b]
        assert [p['primary_limits']['maximum']['value_percent'] for p in pts]==[90,80]
        assert pts[0]['primary_limit_sample_time'].endswith('UTC+0200') and pts[1]['primary_limit_sample_time'].endswith('UTC+0100')
