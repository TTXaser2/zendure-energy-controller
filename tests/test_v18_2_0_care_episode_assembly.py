"""Proof-gated Care episodes: no inferred success, no time-only correlation."""
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from graph_battery_care_crossdb import CareCrossDbError
from graph_battery_care_episodes import assemble_care_episodes, query_care_episodes

T = int(datetime(2026, 11, 10, 12, tzinfo=ZoneInfo("Europe/Berlin")).timestamp() * 1000)
START, END = T - 10_000, T + 120_000


def config(ts=0, **extra):
    r = dict(effective_from_ms=ts, config_control_hash="historic-policy-hash", known=1,
             care_enabled=1, care_start="10-15", care_end="03-15",
             care_r=35, care_n=25, care_e=15,
             care_grid_cap_known=0, care_grid_cap_w=None)
    r.update(extra)
    return r


def anchor(event_id, stage, before, *, cycle=None, run=7, ts=None, proven=True,
           event_type="battery_care_stage_transition", pub=None):
    if cycle is None:
        cycle = event_id * 2
    if ts is None:
        ts = T + event_id * 1000
    return dict(
        anchor_id=f"journal:source:{event_id}:{ts}", journal_event_id=event_id,
        event_type=event_type, ts_ms=ts, stage_from=before, stage_to=stage,
        stage_anchor_proven=proven, controller_cycle_id=cycle,
        request_evidence="OBSERVED" if stage.endswith("REQUESTED") and proven else "NOT_EVALUABLE",
        graph_correlation=dict(status="CYCLE_RUN_OBSERVED" if run is not None else "NOT_EVALUABLE",
                               run_id=run, entity_id=4 if run else None,
                               publish_status="OBSERVED_SAME_CYCLE" if pub else "NOT_EVALUABLE",
                               publish_candidates=[{"event_id": pub, "publish_causal_attribution": "NOT_PROVEN"}] if pub else []),
    )


def payload(*anchors, truncated=False):
    return dict(anchors=list(anchors), truncated=truncated,
                left_boundary={"status": "UNKNOWN_HISTORY"},
                journal_coverage="PARTIAL_OBSERVED_EVENTS_ONLY",
                graph_coverage="PARTIAL_OBSERVED_CYCLES_ONLY")


def assemble(*anchors, rows=None, truncated=False):
    return assemble_care_episodes(payload(*anchors, truncated=truncated),
                                  [config()] if rows is None else rows, START, END)


def test_pv_grid_emergency_one_container_with_three_attempts_not_success():
    r = assemble(anchor(1,"PV_PRIORITY_REQUESTED","NONE",pub=31),
                 anchor(2,"GRID_REQUESTED","PV_PRIORITY_REQUESTED",pub=33),
                 anchor(3,"EMERGENCY_REQUESTED","GRID_REQUESTED"),
                 anchor(4,"NONE","EMERGENCY_REQUESTED"))
    assert len(r["episodes"]) == 1
    e = r["episodes"][0]
    assert [p["stage_to"] for p in e["phases"]] == ["PV_PRIORITY_REQUESTED","GRID_REQUESTED","EMERGENCY_REQUESTED"]
    assert e["outcome"] == "REQUEST_ENDED_EFFECT_UNPROVEN"
    assert e["end_ms"] == T + 4000
    assert e["phases"][0]["end_ms"] == T + 2000
    assert e["classification"] == "STAGE_AND_HISTORICAL_POLICY_OBSERVED"
    assert e["phases"][0]["publish_evidence"] == "OBSERVED_SAME_CYCLE"
    assert e["phases"][0]["publish_causality"] == "NOT_PROVEN"
    assert e["phases"][0]["physical_power"] == "NOT_EVALUABLE"
    assert e["physical_success"] == "NOT_EVALUABLE"
    assert r["no_episodes_proven"] is False


def test_stop_hold_interrupts_never_achieved_reserve():
    e = assemble(anchor(1,"GRID_REQUESTED","NONE"),
                 anchor(2,"STOP_HOLD","GRID_REQUESTED"))["episodes"][0]
    assert e["outcome"] == "ABORTED_OR_INTERRUPTED"
    assert e["closure_evidence"]["stage_to"] == "STOP_HOLD"


def test_absent_or_unknown_policy_never_promoted_to_proven_episode():
    for rows in ([], [config(known=0)], [config(care_enabled=None)],
                 [config(care_enabled=0)], [config(care_start="05-01", care_end="09-30")]):
        r = assemble(anchor(1,"GRID_REQUESTED","NONE"), rows=rows)
        assert not r["episodes"]
        assert r["unverified_anchors"][0]["reason"] == "HISTORICAL_POLICY_NOT_PROVEN_ACTIVE"
        assert r["meta"]["physical_effect_proven"] is False


def test_policy_change_fails_closed_and_does_not_backdate():
    r = assemble(anchor(1,"PV_PRIORITY_REQUESTED","NONE"),
                 anchor(2,"GRID_REQUESTED","PV_PRIORITY_REQUESTED"),
                 rows=[config(), config(ts=T+1500, config_control_hash="next-hash")])
    assert len(r["episodes"]) == 2
    assert r["episodes"][0]["outcome"] == "INCOMPLETE_CONTINUITY_NOT_PROVEN"
    assert r["episodes"][1]["config_control_hash"] == "next-hash"


def test_disabled_mid_episode_is_not_success_or_still_open():
    r = assemble(anchor(1,"GRID_REQUESTED","NONE"),
                 anchor(2,"EMERGENCY_REQUESTED","GRID_REQUESTED"),
                 rows=[config(), config(ts=T+1500, care_enabled=0, config_control_hash="disabled")])
    assert r["episodes"][0]["outcome"] == "INCOMPLETE_POLICY_CHANGED_OR_UNKNOWN"
    assert len(r["unverified_anchors"]) == 1


def test_different_run_prevents_merge_even_if_stage_and_time_match():
    r = assemble(anchor(1,"PV_PRIORITY_REQUESTED","NONE",run=7),
                 anchor(2,"GRID_REQUESTED","PV_PRIORITY_REQUESTED",run=8))
    assert len(r["episodes"]) == 2
    assert r["episodes"][0]["outcome"] == "INCOMPLETE_CONTINUITY_NOT_PROVEN"


def test_missing_run_does_not_merge_by_time_or_stage_chain():
    r = assemble(anchor(1,"PV_PRIORITY_REQUESTED","NONE",run=None),
                 anchor(2,"GRID_REQUESTED","PV_PRIORITY_REQUESTED",run=None))
    assert len(r["episodes"]) == 2
    assert all(e["classification"] == "JOURNAL_STAGE_ONLY_RUN_UNVERIFIED" for e in r["episodes"])


def test_cycle_reset_is_not_run_continuity():
    r = assemble(anchor(1,"PV_PRIORITY_REQUESTED","NONE",cycle=800),
                 anchor(2,"GRID_REQUESTED","PV_PRIORITY_REQUESTED",cycle=2))
    assert len(r["episodes"]) == 2


def test_stage_chain_mismatch_prevents_time_only_merge():
    r = assemble(anchor(1,"PV_PRIORITY_REQUESTED","NONE"),
                 anchor(2,"GRID_REQUESTED","NONE"))
    assert len(r["episodes"]) == 2


def test_terminal_without_evidenced_request_not_synthetic_episode():
    r = assemble(anchor(1,"NONE","GRID_REQUESTED"))
    assert r["episodes"] == []
    assert r["ancillary_events"][0]["reason"] == "TERMINAL_WITHOUT_PROVEN_PRECEDING_REQUEST"


def test_reserve_reached_event_is_not_backfilled_as_stage_or_effect():
    r = assemble(anchor(1,"battery_care_reserve_reached","NONE",event_type="battery_care_reserve_reached"))
    assert not r["episodes"]
    assert len(r["ancillary_events"]) == 1
    assert r["meta"]["causal_care_energy"] == "NOT_EVALUABLE"


def test_unproven_stage_is_not_confirmed_anchor():
    r = assemble(anchor(1,"GRID_REQUESTED","NONE",proven=False))
    assert r["episodes"] == []
    assert len(r["ancillary_events"]) == 1


def test_same_timestamp_is_stably_ordered_by_journal_id():
    r = assemble(anchor(8,"GRID_REQUESTED","PV_PRIORITY_REQUESTED",ts=T+2000),
                 anchor(2,"PV_PRIORITY_REQUESTED","NONE",ts=T+2000))
    assert [x["stage_to"] for x in r["episodes"][0]["phases"]] == ["PV_PRIORITY_REQUESTED","GRID_REQUESTED"]


def test_duplicate_anchor_id_is_not_duplicate_episode():
    a = anchor(1,"GRID_REQUESTED","NONE")
    assert len(assemble(a,a)["episodes"]) == 1


def test_no_data_and_left_boundary_remain_evidence_unknown():
    r = assemble()
    assert r["episodes"] == []
    assert r["no_episodes_proven"] is False
    assert r["journal_coverage"] == "PARTIAL_OBSERVED_EVENTS_ONLY"
    r = assemble_care_episodes(payload(), [config()], START, END)
    assert r["left_boundary"]["status"] == "UNKNOWN_HISTORY"


def test_truncation_propagates_and_does_not_claim_complete_count():
    r = assemble(anchor(1,"GRID_REQUESTED","NONE"), truncated=True)
    assert r["truncated"] is True
    assert r["meta"]["episode_count_is_complete"] is False


def test_unknown_cap_and_known_no_cap_preserved_without_fabrication():
    a=anchor(1,"GRID_REQUESTED","NONE")
    r=assemble(a)["episodes"][0]["phases"][0]
    assert r["cap_known"] is False
    r=assemble(a,rows=[config(care_grid_cap_known=1,care_grid_cap_w=None)])["episodes"][0]["phases"][0]
    assert r["cap_known"] is True and r["cap_w"] is None


def test_missing_both_dbs_never_creates_file_or_zero_episode_claim(tmp_path):
    j,g=tmp_path/"journal.sqlite3",tmp_path/"graph.sqlite3"
    r=query_care_episodes(str(j),str(g),START,END)
    assert r["episodes"] == [] and r["historical_config_coverage"] == "UNKNOWN_HISTORY"
    assert r["no_episodes_proven"] is False
    assert not j.exists() and not g.exists()


@pytest.mark.parametrize("start,end", [(T,T),(T+1,T),(T,T+48*3600*1000+1)])
def test_reject_invalid_window(start,end):
    with pytest.raises(CareCrossDbError):
        assemble_care_episodes(payload(),[config()],start,end)


def test_reject_unbounded_anchors_and_config_rows():
    with pytest.raises(CareCrossDbError):
        assemble_care_episodes(payload(*[anchor(i,"GRID_REQUESTED","NONE") for i in range(1,503)]),[config()],START,END)
    with pytest.raises(CareCrossDbError):
        assemble_care_episodes(payload(),[config(ts=i) for i in range(1002)],START,END)


def test_known_graph_gap_is_barrier_even_with_matching_run_and_stages():
    p=payload(anchor(1,"PV_PRIORITY_REQUESTED","NONE"),
              anchor(2,"GRID_REQUESTED","PV_PRIORITY_REQUESTED"))
    r=assemble_care_episodes(p,[config()],START,END,history_barriers=[
        {"start_ms":T+1250,"end_ms":T+1750,"reason":"GAP"}])
    assert len(r["episodes"]) == 2
    assert r["episodes"][0]["outcome"] == "INCOMPLETE_CONTINUITY_NOT_PROVEN"
    assert r["explicit_history_barriers"][0]["reason"] == "GAP"


def test_intermediate_policy_change_even_if_later_hash_same_is_a_split():
    p=payload(anchor(1,"PV_PRIORITY_REQUESTED","NONE"),
              anchor(3,"GRID_REQUESTED","PV_PRIORITY_REQUESTED"))
    rows=[config(),config(ts=T+1800,config_control_hash="temporary"),
          config(ts=T+2500,config_control_hash="historic-policy-hash")]
    r=assemble_care_episodes(p,rows,START,END)
    assert len(r["episodes"]) == 2
    assert r["episodes"][0]["outcome"] == "INCOMPLETE_CONTINUITY_NOT_PROVEN"


def test_crossing_care_season_boundary_splits_even_without_setting_change():
    boundary=int(datetime(2026,11,11,0,tzinfo=ZoneInfo('Europe/Berlin')).timestamp()*1000)
    p=payload(anchor(1,'PV_PRIORITY_REQUESTED','NONE',ts=boundary-2000),
              anchor(2,'GRID_REQUESTED','PV_PRIORITY_REQUESTED',ts=boundary+2000))
    rows=[config(care_start='11-10',care_end='11-10')]
    r=assemble_care_episodes(p,rows,boundary-5000,boundary+5000)
    assert len(r['episodes'])==1
    assert r['episodes'][0]['outcome']=='INCOMPLETE_POLICY_CHANGED_OR_UNKNOWN'
    assert len(r['unverified_anchors'])==1


def test_real_sqlite_readonly_integrates_stage_policy_and_retention_barrier(tmp_path):
    import sqlite3,json
    j,g=tmp_path/'journal.sqlite3',tmp_path/'graph.sqlite3'
    jc=sqlite3.connect(j)
    try:
        jc.execute('CREATE TABLE operational_events (id INTEGER PRIMARY KEY,event_type TEXT,started_at REAL,ended_at REAL,status TEXT,detail_json TEXT)')
        for n,stage,before in [(1,'PV_PRIORITY_REQUESTED','NONE'),(2,'GRID_REQUESTED','PV_PRIORITY_REQUESTED')]:
            d=dict(stage_from=before,stage_to=stage,controller_cycle_id=n*2,
                   source='distinct_completed_controller_cycles')
            jc.execute('INSERT INTO operational_events VALUES(?,?,?,?,?,?)',
                       (n,'battery_care_stage_transition',(T+n*1000)/1000,None,'resolved',json.dumps(d)))
        jc.commit()
    finally:
        jc.close()
    gc=sqlite3.connect(g)
    try:
        gc.execute('CREATE TABLE measurement_meta(key TEXT PRIMARY KEY,value TEXT)')
        gc.execute("INSERT INTO measurement_meta VALUES('schema_version','3')")
        gc.execute('CREATE TABLE graph_config_timeline(effective_from_ms INTEGER PRIMARY KEY,config_control_hash TEXT,known INTEGER,care_enabled INTEGER,care_start TEXT,care_end TEXT,care_r INTEGER,care_n INTEGER,care_e INTEGER,care_grid_cap_known INTEGER,care_grid_cap_w REAL)')
        gc.execute('INSERT INTO graph_config_timeline VALUES(?,?,?,?,?,?,?,?,?,?,?)',
                   (0,'historic-policy-hash',1,1,'10-15','03-15',35,25,15,0,None))
        gc.execute('CREATE TABLE graph_runs(run_id INTEGER PRIMARY KEY,source TEXT,confidence TEXT)')
        gc.execute("INSERT INTO graph_runs VALUES(7,'LIVE','OBSERVED')")
        gc.execute('CREATE TABLE measurement_raw(ts_ms INTEGER PRIMARY KEY,cycle_index INTEGER,run_id INTEGER)')
        for n in (1,2): gc.execute('INSERT INTO measurement_raw VALUES(?,?,?)',(T+n*1000,n*2,7))
        gc.execute('CREATE TABLE graph_command_events(event_id INTEGER PRIMARY KEY,ts_ms INTEGER,event_type TEXT,run_id INTEGER,entity_id INTEGER,source_cycle_index INTEGER,publish_event_id INTEGER,readback_matches_desired INTEGER,effect_category TEXT)')
        gc.execute('CREATE TABLE graph_availability_segments(series_id TEXT,entity_id INTEGER,resolution TEXT,from_ms INTEGER,to_ms INTEGER,status TEXT)')
        gc.execute('INSERT INTO graph_availability_segments VALUES(?,?,?,?,?,?)',
                   ('zendure_soc_percent',None,'1min',T+1200,T+1800,'GAP'))
        gc.commit()
    finally:
        gc.close()
    r=query_care_episodes(str(j),str(g),START,END)
    assert r['historical_config_coverage']=='HISTORICAL_ROWS_PRESENT'
    assert len(r['episodes'])==2
    assert r['episodes'][0]['classification']=='STAGE_AND_HISTORICAL_POLICY_OBSERVED'
    assert r['episodes'][0]['outcome']=='INCOMPLETE_CONTINUITY_NOT_PROVEN'
    assert r['explicit_history_barriers'][0]['reason']=='GAP'
    assert r['meta']['read_only'] is True


def test_incompatible_legacy_config_table_is_not_trusted(tmp_path):
    import sqlite3
    g=tmp_path/'graph.sqlite3'; c=sqlite3.connect(g)
    try:
        c.execute('CREATE TABLE measurement_meta(key TEXT PRIMARY KEY,value TEXT)')
        c.execute("INSERT INTO measurement_meta VALUES('schema_version','2')")
        c.execute('CREATE TABLE graph_config_timeline(effective_from_ms INTEGER PRIMARY KEY,known INTEGER,config_control_hash TEXT,care_enabled INTEGER)')
        c.execute("INSERT INTO graph_config_timeline VALUES(0,1,'hash',1)")
        c.commit()
    finally: c.close()
    r=query_care_episodes(str(tmp_path/'absent.sqlite3'),str(g),START,END)
    assert r['historical_config_coverage']=='UNKNOWN_HISTORY'
    assert r['episodes']==[]


def test_graph_route_is_additive_read_only_and_rejects_unbounded_range(tmp_path):
    import json
    from config_manager import ConfigManager, DEFAULT_CONFIG
    from state import ControllerState
    from web_ui import create_app
    j,g=tmp_path/'journal.sqlite3',tmp_path/'graph.sqlite3'
    cfg=dict(DEFAULT_CONFIG,MEASUREMENT_DB_ENABLED=True,MEASUREMENT_DB_PATH=str(g),
             OPERATIONAL_EVENTS_DB_PATH=str(j))
    p=tmp_path/'config.json';p.write_text(json.dumps(cfg))
    manager=ConfigManager(str(p)); manager.load()
    app=create_app(manager,ControllerState())
    route=next(x.endpoint for x in app.routes if getattr(x,'path',None)=='/api/graph/v1/battery-care-episodes')
    result=route(start_ms=START,end_ms=END,limit=20)
    assert result['episodes']==[] and result['no_episodes_proven'] is False
    assert not j.exists() and not g.exists()
    bad=route(start_ms=START,end_ms=START+49*3600*1000,limit=20)
    assert bad.status_code == 409
    bad=route(start_ms=START,end_ms=END,limit=501)
    assert bad.status_code == 409


def test_five_independent_evidence_levels_single_same_cycle_publish_is_not_care_effect():
    phase = assemble(anchor(1, "GRID_REQUESTED", "NONE", pub=31))["episodes"][0]["phases"][0]
    levels = phase["evidence_levels"]
    assert set(levels) == {
        "TRIGGER_OBSERVED", "CARE_REQUESTED", "COMMAND_PUBLISHED",
        "DEVICE_READBACK_OBSERVED", "PHYSICAL_POWER_OBSERVED",
    }
    assert levels["TRIGGER_OBSERVED"] == "OBSERVED"
    assert levels["CARE_REQUESTED"] == "OBSERVED"
    assert levels["COMMAND_PUBLISHED"] == "OBSERVED"
    assert levels["DEVICE_READBACK_OBSERVED"] == "NOT_EVALUABLE"
    assert levels["PHYSICAL_POWER_OBSERVED"] == "NOT_EVALUABLE"
    assert phase["evidence_causality"] == "NOT_PROVEN"
    assert phase["publish_causality"] == "NOT_PROVEN"


def test_ambiguous_same_cycle_publishes_do_not_pass_unambiguous_evidence_level():
    a = anchor(1, "PV_PRIORITY_REQUESTED", "NONE", pub=31)
    a["graph_correlation"]["publish_candidates"].append({"event_id": 32})
    phase = assemble(a)["episodes"][0]["phases"][0]
    assert len(phase["publish_candidates"]) == 2
    assert phase["publish_evidence"] == "OBSERVED_SAME_CYCLE"
    assert phase["evidence_levels"]["COMMAND_PUBLISHED"] == "NOT_EVALUABLE"
    assert phase["evidence_levels"]["DEVICE_READBACK_OBSERVED"] == "NOT_EVALUABLE"


def test_missing_run_does_not_make_command_evidence_observed():
    a = anchor(1, "EMERGENCY_REQUESTED", "NONE", pub=31, run=None)
    phase = assemble(a)["episodes"][0]["phases"][0]
    assert phase["evidence_levels"]["TRIGGER_OBSERVED"] == "OBSERVED"
    assert phase["evidence_levels"]["COMMAND_PUBLISHED"] == "NOT_EVALUABLE"


def test_unknown_policy_keeps_trigger_unverified_even_with_real_stage_and_publish():
    a = anchor(1, "GRID_REQUESTED", "NONE", pub=31)
    unknown = assemble(a, rows=[config(known=0)])
    phase = unknown["unverified_anchors"][0]
    assert phase["evidence_levels"]["TRIGGER_OBSERVED"] == "UNKNOWN_HISTORY"
    assert phase["evidence_levels"]["CARE_REQUESTED"] == "NOT_EVALUABLE"
    assert phase["evidence_levels"]["COMMAND_PUBLISHED"] == "NOT_EVALUABLE"
