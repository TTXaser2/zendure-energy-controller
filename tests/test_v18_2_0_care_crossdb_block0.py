"""Block-0 acceptance: read-only Cross-DB anchors are not care effect claims."""
import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path

import pytest

from graph_battery_care_crossdb import CareCrossDbError, query_care_crossdb

T0 = 1_784_003_000_000


@contextmanager
def _db(path):
    """Context-managed commit AND explicit SQLite connection close.

    sqlite3.Connection.__exit__ only commits/rolls back; it never closes.
    """
    conn = sqlite3.connect(path)
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def _journal(tmp_path):
    path = tmp_path / "events.sqlite3"
    with _db(path) as c:
        c.execute("CREATE TABLE operational_events (id INTEGER PRIMARY KEY, event_type TEXT, started_at REAL, ended_at REAL, status TEXT, detail_json TEXT)")
        c.execute("CREATE INDEX idx_operational_events_started ON operational_events(started_at DESC)")
    return path


def _graph(tmp_path, *, version="3"):
    path = tmp_path / "graph.sqlite3"
    with _db(path) as c:
        c.execute("CREATE TABLE measurement_meta(key TEXT PRIMARY KEY, value TEXT)")
        c.execute("INSERT INTO measurement_meta VALUES('schema_version',?)", (version,))
        c.execute("CREATE TABLE graph_runs(run_id INTEGER PRIMARY KEY, source TEXT, confidence TEXT)")
        c.execute("CREATE TABLE measurement_raw(ts_ms INTEGER PRIMARY KEY,cycle_index INTEGER,run_id INTEGER)")
        c.execute("CREATE TABLE graph_command_events(event_id INTEGER PRIMARY KEY,ts_ms INTEGER,event_type TEXT,run_id INTEGER,entity_id INTEGER,source_cycle_index INTEGER,publish_event_id INTEGER,readback_matches_desired INTEGER,effect_category TEXT)")
        c.execute("CREATE INDEX idx_graph_command_events_ts ON graph_command_events(ts_ms)")
    return path


def _stage(path, event_id, ts_ms, stage="GRID_REQUESTED", cycle=42, **extra):
    values = {"stage_from": "PV_PRIORITY_REQUESTED", "stage_to": stage, "controller_cycle_id": cycle,
              "source": "distinct_completed_controller_cycles", "requested_power_w": 450,
              "physical_effect_confirmed": False}
    values.update(extra)
    with _db(path) as c:
        c.execute("INSERT INTO operational_events VALUES(?,?,?,?,?,?)",
                  (event_id, "battery_care_stage_transition", ts_ms / 1000, ts_ms / 1000, "resolved", json.dumps(values)))


def _run(path, run_id=555, cycle=42, ts_ms=T0, source="LIVE", entity_id=3, publish=True):
    with _db(path) as c:
        c.execute("INSERT INTO graph_runs VALUES(?,?,?)", (run_id,source,"OBSERVED"))
        c.execute("INSERT INTO measurement_raw VALUES(?,?,?)", (ts_ms,cycle,run_id))
        if publish:
            c.execute("INSERT INTO graph_command_events VALUES(?,?,?,?,?,?,?,?,?)",
                      (77,ts_ms,"PUBLISHED",run_id,entity_id,cycle,2,1,"COMMAND_TARGET_TRACKING_EFFECTIVE"))


def _query(j, g, start=T0-1000, end=T0+5000, limit=250):
    return query_care_crossdb(str(j), str(g), start, end, limit=limit)


def test_exact_completed_cycle_and_live_run_links_evidence_not_causality(tmp_path):
    j, g = _journal(tmp_path), _graph(tmp_path)
    _stage(j, 1, T0+2000)
    _run(g)
    result = _query(j,g)
    a = result["anchors"][0]
    assert a["stage_anchor_proven"] is True
    assert a["request_evidence"] == "OBSERVED"
    assert a["graph_correlation"]["status"] == "CYCLE_RUN_OBSERVED"
    assert a["graph_correlation"]["run_id"] == 555
    assert a["graph_correlation"]["entity_id"] == 3
    assert a["graph_correlation"]["publish_status"] == "OBSERVED_SAME_CYCLE"
    assert a["graph_correlation"]["publish_candidates"][0]["event_id"] == 77
    assert a["graph_correlation"]["publish_causal_attribution"] == "NOT_PROVEN"
    assert a["physical_effect"] == "NOT_EVALUABLE"
    assert a["care_caused_publish"] is False
    assert result["meta"]["read_only"] is True


def test_time_only_publish_does_not_match_other_cycle(tmp_path):
    j, g = _journal(tmp_path), _graph(tmp_path)
    _stage(j, 1, T0+1000, cycle=42)
    _run(g,cycle=41)
    a = _query(j,g)["anchors"][0]
    assert a["graph_correlation"]["reason"] == "NO_UNIQUE_OBSERVED_LIVE_RUN"
    assert a["graph_correlation"]["publish_candidates"] == []


def test_replay_not_assumed_to_be_original_controller_run(tmp_path):
    j, g = _journal(tmp_path), _graph(tmp_path)
    _stage(j, 1, T0+1000)
    _run(g,source="V4_BACKFILL")
    assert _query(j,g)["anchors"][0]["graph_correlation"]["status"] == "NOT_EVALUABLE"


def test_ambiguous_runs_and_run_restart_do_not_merge(tmp_path):
    j, g = _journal(tmp_path), _graph(tmp_path)
    _stage(j, 1, T0+500)
    _run(g)
    with _db(g) as c:
        c.execute("INSERT INTO graph_runs VALUES(666,'LIVE','OBSERVED')")
        c.execute("INSERT INTO measurement_raw VALUES(?,?,?)", (T0+1000,42,666))
    assert _query(j,g)["anchors"][0]["graph_correlation"]["reason"] == "NO_UNIQUE_OBSERVED_LIVE_RUN"


def test_unknown_snapshot_provenance_rejects_stage_confirmation(tmp_path):
    j, g = _journal(tmp_path), _graph(tmp_path)
    _stage(j, 1, T0+1000, source="shadow_model")
    _run(g)
    a = _query(j,g)["anchors"][0]
    assert a["stage_anchor_proven"] is False
    assert a["graph_correlation"]["status"] == "NOT_EVALUABLE"


def test_no_cycle_id_can_never_confirm_run(tmp_path):
    j, g = _journal(tmp_path), _graph(tmp_path)
    _stage(j, 1, T0+1000, cycle=None)
    _run(g)
    assert _query(j,g)["anchors"][0]["request_evidence"] == "NOT_EVALUABLE"


def test_stop_and_none_are_stage_anchors_but_not_new_requests(tmp_path):
    j,g = _journal(tmp_path), _graph(tmp_path)
    _stage(j, 1, T0+1000, stage="NONE")
    a = _query(j,g)["anchors"][0]
    assert a["stage_anchor_proven"] is True
    assert a["request_evidence"] == "NOT_EVALUABLE"


def test_first_seen_stage_before_window_only_boundary_hint(tmp_path):
    j,g = _journal(tmp_path), _graph(tmp_path)
    _stage(j, 1, T0-4000, stage="PV_PRIORITY_REQUESTED")
    _stage(j, 2, T0+2000, stage="GRID_REQUESTED")
    result = _query(j,g)
    assert len(result["anchors"]) == 1
    assert result["left_boundary"] == {"status":"POSSIBLE_OPEN_AT_LEFT_BOUNDARY", "last_stage":"PV_PRIORITY_REQUESTED", "continuity":"NOT_PROVEN", "anchor_event_id":1}


def test_same_timestamp_events_are_ordered_by_persistent_event_id(tmp_path):
    j,g = _journal(tmp_path), _graph(tmp_path)
    _stage(j, 9, T0+1000, stage="PV_PRIORITY_REQUESTED")
    _stage(j, 2, T0+1000, stage="GRID_REQUESTED")
    assert [a["journal_event_id"] for a in _query(j,g)["anchors"]] == [2,9]


def test_limit_is_explicit_truncated_and_never_zero_episode_count(tmp_path):
    j,g = _journal(tmp_path), _graph(tmp_path)
    for i in range(1,5):
        _stage(j, i, T0+i*1000)
    payload = _query(j,g,limit=2)
    assert payload["truncated"] is True
    assert len(payload["anchors"]) == 2
    assert payload["journal_coverage"] == "PARTIAL_OBSERVED_EVENTS_ONLY"


def test_missing_journal_or_graph_is_unknown_not_disabled(tmp_path):
    j,g = tmp_path/"none-events.sqlite3", tmp_path/"none-graph.sqlite3"
    result = _query(j,g)
    assert result["status"] == "NOT_EVALUABLE"
    assert result["journal_coverage"] == "UNKNOWN_HISTORY"
    assert not j.exists() and not g.exists()
    j = _journal(tmp_path)
    _stage(j, 1, T0+1000)
    result = _query(j,g)
    assert len(result["anchors"]) == 1
    assert result["anchors"][0]["graph_correlation"]["status"] == "NOT_EVALUABLE"
    assert not g.exists()


def test_old_schema_not_v3_is_untrusted(tmp_path):
    j,g = _journal(tmp_path), _graph(tmp_path,version="2")
    _stage(j, 1, T0+1000)
    assert _query(j,g)["graph_coverage"] == "UNKNOWN_HISTORY"


def test_journal_wal_commit_visible_without_writer_shutdown(tmp_path):
    j,g = _journal(tmp_path), _graph(tmp_path)
    writer = sqlite3.connect(j)
    try:
        writer.execute("PRAGMA journal_mode=WAL")
        writer.execute("INSERT INTO operational_events VALUES(1,'battery_care_reserve_reached',?,?,?,?)",
                       ((T0+1000)/1000, (T0+1000)/1000, "open", json.dumps({"requested_target_w":0})))
        writer.commit()
        result = _query(j,g)
        a = result["anchors"][0]
        assert a["event_type"] == "battery_care_reserve_reached"
        assert a["physical_effect"] == "NOT_EVALUABLE"
    finally:
        writer.close()


@pytest.mark.parametrize("start,end,limit",[(T0,T0,250),(T0+10,T0,250),(T0,T0+48*60*60*1000+1,250),(T0,T0+1000,0),(T0,T0+1000,501),(True,T0+1000,250)])
def test_unbounded_or_invalid_queries_rejected(tmp_path,start,end,limit):
    with pytest.raises(CareCrossDbError):
        _query(tmp_path/"a", tmp_path/"b",start,end,limit)


def test_graph_publish_in_different_entity_does_not_imply_care_attribution(tmp_path):
    j,g = _journal(tmp_path), _graph(tmp_path)
    _stage(j,1,T0+1000)
    _run(g,entity_id=999)
    a = _query(j,g)["anchors"][0]
    assert a["graph_correlation"]["entity_id"] == 999
    assert a["care_caused_publish"] is False
    assert a["graph_correlation"]["publish_causal_attribution"] == "NOT_PROVEN"


def test_empty_journal_not_automatically_healthy_monitoring(tmp_path):
    j,g = _journal(tmp_path), _graph(tmp_path)
    result = _query(j,g)
    assert result["anchors"] == []
    assert result["status"] == "NOT_EVALUABLE"
    assert result["journal_coverage"] == "PARTIAL_OBSERVED_EVENTS_ONLY"


def test_crossdb_query_works_against_real_graph_core_v3_schema(tmp_path):
    """Unlike minimal schemas, this uses the actual release schema creator."""
    from graph_core_v3 import connect_graph_core
    j = _journal(tmp_path)
    _stage(j, 10, T0+2000, cycle=77)
    g = tmp_path / 'real_v3.sqlite3'
    conn = connect_graph_core(g)
    try:
        conn.execute("INSERT INTO graph_runs(run_id,start_ms,end_ms,source,confidence) VALUES(555,?,?,?,?)",
                     (T0, T0+3000, 'LIVE', 'OBSERVED'))
        conn.execute("INSERT INTO measurement_raw(ts_ms,cycle_index,run_id) VALUES(?,?,?)",(T0,77,555))
        conn.execute("INSERT INTO graph_command_events(ts_ms,run_id,entity_id,event_type,source_cycle_index,publish_event_id) VALUES(?,?,?,'PUBLISHED',?,?)",
                     (T0,555,None,77,4))
        conn.commit()
    finally:
        conn.close()
    result = _query(j,g)
    assert result['anchors'][0]['graph_correlation']['status']=='CYCLE_RUN_OBSERVED'
    assert result['anchors'][0]['graph_correlation']['publish_status']=='OBSERVED_SAME_CYCLE'
    assert result['anchors'][0]['graph_correlation']['entity_id'] is None
    assert result['anchors'][0]['care_caused_publish'] is False


def test_legacy_graph_missing_required_columns_fails_closed(tmp_path):
    j,g = _journal(tmp_path),_graph(tmp_path)
    _stage(j,1,T0+1000)
    _run(g)
    with _db(g) as c:
        c.execute('ALTER TABLE measurement_raw RENAME TO old_measurement_raw')
        c.execute('CREATE TABLE measurement_raw(ts_ms INTEGER PRIMARY KEY,run_id INTEGER)')
        c.execute('INSERT INTO measurement_raw VALUES(?,?)',(T0,555))
    result = _query(j,g)
    assert result['anchors'][0]['graph_correlation']['status']=='NOT_EVALUABLE'
    assert result['anchors'][0]['graph_correlation']['reason']=='GRAPH_SCHEMA_OR_QUERY_UNAVAILABLE'
