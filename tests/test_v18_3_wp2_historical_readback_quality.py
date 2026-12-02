# SPDX-License-Identifier: AGPL-3.0-or-later
"""C33: historic register equality is not a qualified new receipt."""
import sqlite3
import pytest
from graph_query_service import GraphQueryService
from tests.test_v14_graph_query_service_wp3 import _row, _v3
from tests.test_v14_graph_inspector_command_follow_wp8 import _event_id
from tests.test_v14_graph_evidence_retention_wp5 import _write_v4
from tools.rebuild_graph_core_v3 import rebuild

START=1784003400000


@pytest.mark.parametrize('path', ['live', 'rebuild'])
def test_readback_false_and_missing_are_distinct_in_live_and_csv(tmp_path, path):
    rows=[]
    for i,(match,complete,source) in enumerate([(True,True,'MQTT'),(False,False,'UNKNOWN'),(None,None,None),(True,True,'MIXED')]):
        row=_row(START+i*3000,seq=i+1,pub=1,target=500)
        row.update(command_readback_matches_desired=match,zendure_command_state_complete=complete,zendure_command_state_source=source)
        rows.append(row)
    if path=='live':
        db=_v3(tmp_path,rows)
    else:
        src=tmp_path/'measurement_v4.csv'; db=tmp_path/'graph.sqlite3'
        _write_v4(src,[{k:'' if v is None else ('1' if v else '0') if isinstance(v,bool) else v for k,v in row.items()} for row in rows])
        rebuild([src],db,reset=True,progress_every=0)
    conn=sqlite3.connect(db)
    try:
        for kind in ('COMMAND_READBACK_MATCH','COMMAND_READBACK_COMPLETENESS'):
            intervals=conn.execute('SELECT start_ms,end_ms,value_code FROM graph_intervals WHERE kind=? ORDER BY start_ms',(kind,)).fetchall()
            assert intervals[:2]==[(START,START+3000,'1'),(START+3000,START+6000,'0')]
            assert intervals[2][0]==START+9000 and intervals[2][2]=='1'
            assert len(intervals)==3
    finally:conn.close()


@pytest.mark.parametrize('complete,match,expected', [(False,False,'RECORDED_INCOMPLETE_OR_MISMATCH'),(True,False,'RECORDED_INCOMPLETE_OR_MISMATCH'),(None,True,'UNKNOWN'),(True,True,'RECORDED_COMPLETE_MATCH')])
def test_numeric_match_is_separate_from_recorded_snapshot(tmp_path,complete,match,expected):
    row=_row(START,target=500)
    row.update(zendure_command_state_complete=complete,command_readback_matches_desired=match,zendure_command_state_source='MQTT')
    db=_v3(tmp_path,[row]); before=db.read_bytes(); svc=GraphQueryService(cache_max_entries=0)
    result=svc.command_follow(str(db),event_id=_event_id(svc,db,START),before_ms=0,after_ms=5000)
    assert result['stages']['readback']['status']=='MATCH_OBSERVED'  # unchanged legacy numeric contract
    assert result['stages']['readback']['evidence_kind']=='NUMERIC_REGISTER_EQUALITY_ONLY'
    snapshot=result['stages']['recorded_readback']
    assert snapshot['status']==expected
    assert snapshot['receipt_after_publish_confirmed'] is False
    assert snapshot['physical_effect_confirmed'] is False
    assert db.read_bytes()==before


def test_later_recorded_complete_match_does_not_inherit_earlier_invalid_timestamp(tmp_path):
    rows=[_row(START,seq=1,pub=1,target=500),_row(START+3000,seq=2,pub=1,target=500)]
    rows[0].update(zendure_command_state_complete=False,command_readback_matches_desired=False)
    rows[1].update(zendure_command_state_complete=True,command_readback_matches_desired=True,zendure_command_state_source='MIXED')
    db=_v3(tmp_path,rows); svc=GraphQueryService(cache_max_entries=0)
    result=svc.command_follow(str(db),event_id=_event_id(svc,db,START),before_ms=0,after_ms=5000)
    assert result['stages']['readback']['matched_ms']==START
    snapshot=result['stages']['recorded_readback']
    assert snapshot['status']=='RECORDED_COMPLETE_MATCH' and snapshot['matched_ms']==START+3000
    assert snapshot['recorded_source']=='MIXED'
    assert snapshot['receipt_after_publish_confirmed'] is False
