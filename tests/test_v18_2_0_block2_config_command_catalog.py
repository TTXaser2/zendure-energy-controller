"""V18.2.0 Block 2: historical Care fields, Free catalog truth and publish neighbors."""
from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from graph_config_timeline import upsert_timeline_entry
from graph_core_v3 import SYSTEM_SERIES_BY_ID, ENTITY_SERIES_BY_ID
from graph_query_service import GraphQueryError, GraphQueryService, canonical_series_catalog
from graph_workspace import workspace_manifest
from tests.test_v14_graph_query_service_wp3 import _row, _v3


def _ids_for(service, db, start):
    conn = sqlite3.connect(db)
    try:
        return conn.execute(
            "SELECT event_id,ts_ms,run_id,entity_id,event_type FROM graph_command_events "
            "WHERE event_type='PUBLISHED' ORDER BY ts_ms,event_id"
        ).fetchall()
    finally:
        conn.close()


def test_neighbors_sorted_by_timestamp_then_event_id_not_numeric_sequence(tmp_path):
    start = 1_784_025_000_000
    db = _v3(tmp_path, [_row(start,seq=1,pub=11), _row(start+3000,seq=2,pub=12)])
    original = _ids_for(None, db, start)
    assert len(original) == 2
    run = original[0][2]
    entity_id = original[0][3]
    # Two intentionally out-of-order IDs at the same timestamp, gaps and an
    # out-of-order later ID. The order of insertion must not matter.
    conn=sqlite3.connect(db)
    try:
        conn.executemany(
            "INSERT INTO graph_command_events(event_id,ts_ms,run_id,entity_id,event_type) VALUES(?,?,?,?,?)",
            [(900,start+1000,run,entity_id,'PUBLISHED'),
             (20,start+1000,run,entity_id,'PUBLISHED'),
             (1000,start+2000,run,entity_id,'PUBLISHED'),
             (9,start+1500,run,entity_id,'DESIRED'),
             (77,start+1000,run,entity_id,'COMMAND_EFFECT')],
        )
        conn.commit()
    finally:
        conn.close()
    service=GraphQueryService(cache_max_entries=0)
    result=service.command_publish_neighbors(str(db),event_id=20,start_ms=start,end_ms=start+5000)
    assert result['previous']['event_id']==original[0][0]
    assert result['next']['event_id']==900
    result=service.command_publish_neighbors(str(db),event_id=900,start_ms=start,end_ms=start+5000)
    assert result['previous']['event_id']==20
    assert result['next']['event_id']==1000
    assert result['meta']['causal_attribution']=='NOT_PROVEN'
    assert result['meta']['read_only'] is True


def test_neighbors_never_cross_run_entity_or_selected_window(tmp_path):
    start=1_784_027_000_000
    db=_v3(tmp_path, [_row(start,seq=1,pub=41),_row(start+3000,seq=2,pub=42)])
    items=_ids_for(None,db,start)
    run=items[0][2]
    original_entity=items[0][3]
    conn=sqlite3.connect(db)
    try:
        conn.execute("INSERT INTO graph_runs(run_id,start_ms,source,confidence) VALUES(?,?,?,?)", (run+1,start,'LIVE','OBSERVED'))
        conn.execute("INSERT INTO graph_entities(stable_id,entity_type) VALUES(?,?)",('test:other','ZENDURE_UNIT'))
        entity=conn.execute("SELECT entity_id FROM graph_entities WHERE stable_id='test:other'").fetchone()[0]
        conn.executemany(
            "INSERT INTO graph_command_events(event_id,ts_ms,run_id,entity_id,event_type) VALUES(?,?,?,?,?)",
            [(909,start+1000,run+1,original_entity,'PUBLISHED'),
             (910,start+1000,run,entity,'PUBLISHED'),
             (911,start+1000,run,original_entity,'CANDIDATE')],
        )
        conn.commit()
    finally:
        conn.close()
    service=GraphQueryService(cache_max_entries=0)
    first=service.command_publish_neighbors(str(db),event_id=items[0][0],start_ms=start,end_ms=start+1500)
    assert first['previous'] is None and first['next'] is None
    with pytest.raises(GraphQueryError,match='OUTSIDE_SELECTED_WINDOW'):
        service.command_publish_neighbors(str(db),event_id=items[1][0],start_ms=start,end_ms=start+1500)
    with pytest.raises(GraphQueryError,match='WINDOW_EXCEEDS_48H'):
        service.command_publish_neighbors(str(db),event_id=items[0][0],start_ms=start,end_ms=start+49*3600_000)
    with pytest.raises(GraphQueryError,match='COMMAND_EVENT_NOT_PUBLISHED'):
        service.command_publish_neighbors(str(db),event_id=911,start_ms=start,end_ms=start+5000)
    with pytest.raises(GraphQueryError,match='UNKNOWN_COMMAND_EVENT'):
        service.command_publish_neighbors(str(db),event_id=987654321,start_ms=start,end_ms=start+5000)


def test_inspector_includes_nullable_historical_care_without_modifying_classic_rows(tmp_path):
    start=1_784_028_000_000
    db=_v3(tmp_path, [_row(start,pub=101)])
    conn=sqlite3.connect(db)
    try:
        upsert_timeline_entry(conn,start-3000,'cfg-original',overlay={
            'min_soc':10,'max_soc':80,'reserve_soc':20,
            'night_start':'21:30','night_end':'05:30',
            'care_enabled':1,'care_start':'10-15','care_end':'03-15',
            'care_r':20,'care_n':15,'care_e':12,
            'care_grid_cap_w':500,'care_grid_cap_known':1,
        },source='TEST_EFFECTIVE',known=True,commit=False)
        conn.commit()
    finally: conn.close()
    inspector=GraphQueryService(cache_max_entries=0).inspector(str(db),start,tolerance_ms=500)
    config=inspector['config']
    assert config['known']==1 and config['care_enabled']==1
    assert (config['care_r'],config['care_n'],config['care_e'])==(20,15,12)
    assert (config['care_start'],config['care_end'])==('10-15','03-15')
    assert config['care_grid_cap_w']==500 and config['care_grid_cap_known']==1
    assert (config['min_soc'],config['max_soc'],config['reserve_soc'])==(10,80,20)


def test_free_catalog_only_has_physically_persisted_numeric_graph_fields():
    manifest=workspace_manifest(GraphQueryService(cache_max_entries=0).catalog())
    series=manifest['catalog']['series']
    assert len(series)==17 and len(manifest['catalog']['entity_series'])==4
    assert {row['series_id'] for row in series}==set(SYSTEM_SERIES_BY_ID)
    assert {row['series_id'] for row in manifest['catalog']['entity_series']}==set(ENTITY_SERIES_BY_ID)
    assert all(row['unit'] in {'W','%'} for row in series)
    assert all(row['temporal_type'] in {'continuous','target','state_numeric','step'} for row in series)
    ids={row['series_id'] for row in series}
    assert not {'care_stage','care_enabled','control_reason','limiter','care_grid_cap_w','last_full_soc_days'} & ids
    assert manifest['max_selected_series']==18


def test_publish_navigation_api_is_additive_and_uses_v3_service(tmp_path):
    import json
    from config_manager import ConfigManager, DEFAULT_CONFIG
    from state import ControllerState
    from web_ui import create_app

    start=1_784_030_000_000
    db=_v3(tmp_path, [_row(start,seq=1,pub=51),_row(start+3000,seq=2,pub=52)])
    first,second=_ids_for(None,db,start)
    cfg=dict(DEFAULT_CONFIG,MEASUREMENT_DB_ENABLED=True,MEASUREMENT_DB_PATH=str(db))
    path=tmp_path/'config.json'
    path.write_text(json.dumps(cfg),encoding='utf-8')
    manager=ConfigManager(str(path));manager.load()
    app=create_app(manager,ControllerState())
    route=next(route.endpoint for route in app.routes if getattr(route,'path',None)=='/api/graph/v1/command-publish-neighbors')
    result=route(event_id=first[0],start_ms=start,end_ms=start+5000)
    assert result['event_id']==first[0]
    assert result['next']['event_id']==second[0]
    assert result['previous'] is None
    assert result['meta']['effectiveness_from_publish_alone'] is False
