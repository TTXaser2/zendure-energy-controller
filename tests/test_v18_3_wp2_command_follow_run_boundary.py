# SPDX-License-Identifier: AGPL-3.0-or-later
"""C31/C33: never attribute a different controller run to a historical publish."""
import sqlite3
from graph_core_v3 import connect_graph_core
from graph_core_v3_live import GraphCoreV3LiveSession
from graph_query_service import GraphQueryService
from tests.test_v14_graph_query_service_wp3 import _row

START=1784003600000


def _two_runs(tmp_path, first, second):
    db=tmp_path/'graph.sqlite3';conn=connect_graph_core(db)
    try:
        GraphCoreV3LiveSession(run_id=10001).write_batch(conn,str(db),[first])
        GraphCoreV3LiveSession(run_id=10002).write_batch(conn,str(db),[second])
    finally:conn.close()
    return db


def _follow(db, run_id):
    conn=sqlite3.connect(db)
    try: event_id=conn.execute("SELECT event_id FROM graph_command_events WHERE run_id=? AND event_type='PUBLISHED'",(run_id,)).fetchone()[0]
    finally:conn.close()
    before=db.read_bytes()
    result=GraphQueryService(cache_max_entries=0).command_follow(str(db),event_id=event_id,before_ms=10000,after_ms=10000)
    assert db.read_bytes()==before
    return result


def test_follow_stops_before_next_run_not_just_next_publish(tmp_path):
    a=_row(START,seq=1,pub=1,target=500)
    a.update(actual_zendure_power_valid=False,zendure_command_input_limit_w=None,command_effect_category='COMMAND_PENDING',zendure_command_state_complete=False,command_readback_matches_desired=False)
    b=_row(START+3000,seq=1,pub=1,target=500)
    b.update(actual_zendure_power_valid=True,zendure_actual_power_w=500,zendure_command_state_complete=True,command_readback_matches_desired=True,command_effect_category='COMMAND_TARGET_TRACKING_EFFECTIVE')
    r=_follow(_two_runs(tmp_path,a,b),10001)
    assert r['window']['censored_by_run_boundary'] is True
    assert r['window']['to_ms']==START+2999
    assert r['timeline']['timestamps_ms']==[START]
    assert r['stages']['direction_reaction']['status']=='NOT_EVALUABLE'
    assert r['stages']['tracking']['sample_count']==0
    assert r['stages']['readback']['status']=='NO_MATCH_OBSERVED'
    assert r['stages']['recorded_readback']['status']=='RECORDED_INCOMPLETE_OR_MISMATCH'
    assert r['stages']['controller_assessment']['status']=='PENDING_RECORDED'


def test_prior_run_is_not_prepublish_baseline(tmp_path):
    a=_row(START-3000,seq=1,pub=1,target=500)
    b=_row(START,seq=1,pub=1,target=500)
    r=_follow(_two_runs(tmp_path,a,b),10002)
    assert r['timeline']['timestamps_ms']==[START]
    assert r['stages']['direction_reaction']['status']=='OBSERVED_AFTER_PUBLISH'
    assert r['stages']['readback']['status']=='MATCH_OBSERVED'


def test_foreign_entity_controller_effect_not_assigned_to_publish(tmp_path):
    a=_row(START,seq=1,pub=1,target=500);a['command_effect_category']='COMMAND_PENDING'
    b=_row(START+12000,seq=1,pub=1,target=500)
    db=_two_runs(tmp_path,a,b);conn=sqlite3.connect(db)
    try:
        conn.execute("INSERT INTO graph_intervals(kind,run_id,entity_id,start_ms,end_ms,value_code,source,quality) VALUES('COMMAND_EFFECT',10001,999999,?,?, 'COMMAND_MISMATCH_CONFIRMED','TEST','OBSERVED')",(START,START+1000));conn.commit()
    finally:conn.close()
    r=_follow(db,10001)
    assert r['stages']['controller_assessment']['status']=='PENDING_RECORDED'
    assert 'COMMAND_MISMATCH_CONFIRMED' not in r['stages']['controller_assessment']['categories']
