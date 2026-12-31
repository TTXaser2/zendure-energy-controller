# SPDX-License-Identifier: AGPL-3.0-or-later
"""T01–T03: actual graph SQLite writer and CSV reconstruction preserve command truth."""
import csv
import json
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest
from graph_core_v3 import connect_graph_core
from graph_core_v3_live import GraphCoreV3LiveSession
from graph_query_service import GraphQueryService
from measurement_db import extract_measurement_point
from measurement_v4 import MeasurementV4Logger
from tests.test_measurement_v4_writer import base_config
from tests.test_p0_staged_preparation_dispatch import live, command, calls, zero_report
from tests.test_p0_neutral_observation_span import clock
from tests.test_v18_3_wp2_integrated_command_transport import forbid_real_http
from tests.test_v14_graph_query_service_wp3 import _row
from tools.rebuild_graph_core_v3 import rebuild


def persist(tmp_path, rows, cfg, source):
    db=tmp_path/'graph.sqlite3'
    if source=='live':
        conn=connect_graph_core(db)
        try:
            session=GraphCoreV3LiveSession(run_id=7001)
            session.write_batch(conn,str(db),rows)
            # Same persisted samples must not duplicate the evidence.
            session.write_batch(conn,str(db),rows)
        finally:
            conn.close()
    else:
        cfg.update(base_config(str(tmp_path),'standard'))
        logger=MeasurementV4Logger()
        try:
            for row in rows:
                logger.log(cfg,row)
        finally:
            logger.close()
        rebuild(list(tmp_path.glob('*.csv')),db,progress_every=0)
    return db


def published(db):
    with closing(sqlite3.connect(db)) as conn:
        conn.row_factory=sqlite3.Row
        return [dict(r) for r in conn.execute("SELECT * FROM graph_command_events WHERE event_type='PUBLISHED' ORDER BY event_id")]


@pytest.mark.parametrize('source',['live','csv'])
@pytest.mark.parametrize('sign',[1,-1])
def test_preparation_zero_graph_evidence_not_future_active_goal(tmp_path,source,sign):
    c,s,cfg,b,r=live(-sign*1200,-sign*1187)
    command(c,sign*1300,101)
    assert calls(b)==[('input_limit','0'),('output_limit','0')]
    with clock(102):s.record_graph_point(300)
    zero_report(c,cfg,r,104,2,'Output mode' if sign>0 else 'Input mode',started=103)
    with clock(105):s.record_graph_point(300)
    db=persist(tmp_path,list(s.graph_history),cfg,source)
    event,=published(db)
    assert event['desired_target_dw']==sign*13000
    assert event['issued_target_dw']==0 and event['command_truth_status']=='BOUND_LOCAL_ACCEPTED'
    rec=json.loads(event['command_truth_json'])
    assert [(x['field'],x['value']) for x in rec['receipts']]==[('input_limit',0),('output_limit',0)]
    follow=GraphQueryService(cache_max_entries=0).command_follow(str(db),event_id=event['event_id'],before_ms=0,after_ms=10000)
    truth=follow['command_truth']
    assert truth['issued_target_w']==0 and truth['desired_target_w']==sign*1300
    assert truth['status']=='BOUND_LOCAL_ACCEPTED'
    assert any(o['readback']==o['physical_tracking']=='OBSERVED_MATCH' and o['issued_target_w']==0 for o in truth['observations'])
    assert follow['stages']['tracking']['reference_kind']=='ACTUAL_LOCAL_ISSUED'
    assert follow['stages']['direction_reaction']['status']=='NOT_EVALUABLE'


@pytest.mark.parametrize('source',['live','csv'])
def test_two_actual_dispatches_same_sample_are_not_collapsed(tmp_path,source):
    c,s,cfg,b,r=live(500,500)
    command(c,650,101);command(c,800,102)
    assert calls(b)==[('input_limit','650'),('input_limit','800')]
    with clock(103):s.record_graph_point(300)
    db=persist(tmp_path,list(s.graph_history),cfg,source)
    events=published(db)
    assert len(events)==2
    assert [r['issued_target_dw'] for r in events]==[6500,8000]
    assert events[0]['command_timestamp_kind']=='MEASUREMENT_ANCHOR'
    assert events[1]['command_timestamp_kind']=='PUBLISH_EPOCH'
    assert events[0]['dispatch_sequence_id']<events[1]['dispatch_sequence_id']
    assert events[0]['dispatch_session_id']==events[1]['dispatch_session_id']


def test_legacy_not_backfilled_from_desired_or_effective(tmp_path):
    row=_row(1784000000000,pub=5,target=1300)
    row.update(command_sent_w=1300,command_effective_w=1300)
    db=persist(tmp_path,[row],{},'live')
    event,=published(db)
    assert event['issued_target_dw'] is None
    assert event['command_truth_status']=='LEGACY_UNBOUND'
    follow=GraphQueryService(cache_max_entries=0).command_follow(str(db),event_id=event['event_id'],before_ms=0,after_ms=5000)
    assert follow['command_truth']['status']=='LEGACY_UNBOUND'
    assert follow['command_truth']['issued_target_w'] is None
    assert follow['stages']['tracking']['reference_kind']=='LEGACY_DESIRED_ONLY'
    v2=extract_measurement_point({'measurement_epoch_ms':1784000000000,'command_effective_w':1300})
    assert v2['zendure_target_power_w'] is None


@pytest.mark.parametrize('source',['live','csv'])
def test_bound_navigation_follows_dispatch_order_not_measurement_anchor(tmp_path,source):
    c,s,cfg,b,r=live(500,500)
    command(c,650,101);command(c,800,102)
    assert calls(b)==[('input_limit','650'),('input_limit','800')]
    with clock(103):s.record_graph_point(300)
    db=persist(tmp_path,list(s.graph_history),cfg,source)
    first,last=published(db)
    assert first['ts_ms']>last['ts_ms']  # Upper bound, not an earlier publish time.
    service=GraphQueryService(cache_max_entries=0)
    start,end=last['ts_ms']-10000,first['ts_ms']+10000
    before=db.read_bytes()
    a=service.command_publish_neighbors(str(db),event_id=first['event_id'],start_ms=start,end_ms=end)
    z=service.command_publish_neighbors(str(db),event_id=last['event_id'],start_ms=start,end_ms=end)
    assert a['previous'] is None and a['next']['event_id']==last['event_id']
    assert z['previous']['event_id']==first['event_id'] and z['next'] is None
    assert a['meta']['sort']==['dispatch_sequence_id','event_id']
    f=service.command_follow(str(db),event_id=first['event_id'],before_ms=0,after_ms=10000)
    assert f['window']['next_publish_event_id']==last['event_id']
    assert f['window']['publish_order_time_ambiguous'] is True
    assert f['stages']['tracking']['sample_count']==0
    assert f['stages']['recorded_readback']['status']=='UNKNOWN'
    g=service.command_follow(str(db),event_id=last['event_id'],before_ms=0,after_ms=10000)
    assert g['window']['next_publish_event_id'] is None
    assert g['window']['censored_by_next_publish'] is False
    assert g['stages']['tracking']['reference_kind']=='ACTUAL_LOCAL_ISSUED'
    assert db.read_bytes()==before


@pytest.mark.parametrize('source',['live','csv'])
def test_next_dispatch_without_exact_time_cannot_qualify_prior_power(tmp_path,source):
    c,s,cfg,b,r=live(500,500)
    command(c,650,101)
    with clock(102):s.record_graph_point(300)
    command(c,800,103);command(c,950,104)
    assert calls(b)==[('input_limit','650'),('input_limit','800'),('input_limit','950')]
    with clock(105):s.record_graph_point(300)
    db=persist(tmp_path,list(s.graph_history),cfg,source)
    first,middle,last=published(db)
    assert first['command_timestamp_kind']=='PUBLISH_EPOCH'
    assert middle['command_timestamp_kind']=='MEASUREMENT_ANCHOR'
    assert middle['ts_ms']>last['ts_ms']
    f=GraphQueryService(cache_max_entries=0).command_follow(str(db),event_id=first['event_id'],before_ms=0,after_ms=10000)
    assert f['window']['next_publish_event_id']==middle['event_id']
    assert f['window']['publish_order_time_ambiguous'] is True
    assert f['window']['censored_by_next_publish'] is True
    assert f['stages']['tracking']['sample_count']==0
    assert f['stages']['recorded_readback']['status']=='UNKNOWN'
    assert f['stages']['controller_assessment']['status']=='UNKNOWN'
