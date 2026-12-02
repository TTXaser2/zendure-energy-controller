# SPDX-License-Identifier: AGPL-3.0-or-later
"""D07: uncertain journal transitions are barriers, not invisible events."""
from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from graph_battery_care_crossdb import query_care_crossdb
from graph_battery_care_episodes import assemble_care_episodes, query_care_episodes

T = int(datetime(2026, 11, 10, 12, tzinfo=ZoneInfo("Europe/Berlin")).timestamp() * 1000)
START, END = T - 5_000, T + 20_000


def _config():
    return [dict(effective_from_ms=0, config_control_hash="care-policy-unchanged", known=1,
                 care_enabled=1, care_start="10-15", care_end="03-15",
                 care_r=35, care_n=25, care_e=15,
                 care_grid_cap_known=0, care_grid_cap_w=None)]


def _anchor(n, after, before, *, event_type="battery_care_stage_transition", proven=True):
    return dict(anchor_id=f"journal:source:{n}", journal_event_id=n, ts_ms=T + n*1000,
                event_type=event_type, stage_from=before, stage_to=after,
                controller_cycle_id=2*n, stage_anchor_proven=proven,
                request_evidence="OBSERVED" if proven and after.endswith("REQUESTED") else "NOT_EVALUABLE",
                graph_correlation=dict(status="CYCLE_RUN_OBSERVED", run_id=17, entity_id=4,
                                       publish_status="NOT_EVALUABLE", publish_candidates=[]))


def _assemble(*rows):
    return assemble_care_episodes(dict(anchors=list(rows)), _config(), START, END)


@pytest.mark.parametrize("untrusted", [False, True])
def test_intervening_untrusted_or_unsupported_stage_must_break_proven_chain(untrusted):
    first = _anchor(1, "PV_PRIORITY_REQUESTED", "NONE")
    middle = _anchor(2, "GRID_REQUESTED", "PV_PRIORITY_REQUESTED", proven=False) if not untrusted else _anchor(2, "INVALID_STAGE", "PV_PRIORITY_REQUESTED")
    later = _anchor(3, "GRID_REQUESTED", "PV_PRIORITY_REQUESTED")
    result = _assemble(first, middle, later)
    assert len(result["episodes"]) == 2
    assert result["episodes"][0]["outcome"] == "INCOMPLETE_CONTINUITY_NOT_PROVEN"
    assert result["episodes"][0]["continuity"] == "CONTINUITY_NOT_PROVEN"
    assert result["episodes"][0]["phases"][-1]["end_ms"] is None
    assert result["episodes"][1]["phases"][0]["stage_to"] == "GRID_REQUESTED"
    assert result["ancillary_events"][0]["reason"] in (
        "NON_STAGE_OR_UNPROVEN_JOURNAL_ANCHOR", "UNSUPPORTED_STAGE")
    assert result["meta"]["physical_effect_proven"] is False


def test_independent_reserve_notice_does_not_break_real_stage_chain():
    first = _anchor(1, "PV_PRIORITY_REQUESTED", "NONE")
    notice = _anchor(2, "NONE", "PV_PRIORITY_REQUESTED", event_type="battery_care_reserve_reached")
    last = _anchor(3, "GRID_REQUESTED", "PV_PRIORITY_REQUESTED")
    result = _assemble(first, notice, last)
    assert len(result["episodes"]) == 1
    assert len(result["episodes"][0]["phases"]) == 2
    assert len(result["ancillary_events"]) == 1


def test_unproven_stage_between_hold_and_retry_never_merges_previous_episode():
    first = _anchor(1, "PV_PRIORITY_REQUESTED", "NONE")
    hold = _anchor(2, "NONE", "PV_PRIORITY_REQUESTED")
    hold["observed_mode"] = "HOLD"
    uncertain = _anchor(3, "EMERGENCY_REQUESTED", "NONE", proven=False)
    retry = _anchor(4, "PV_PRIORITY_REQUESTED", "NONE")
    proof = {(hold["anchor_id"], retry["anchor_id"]):
             {"status": "VALID_SOC_BELOW_HISTORIC_RESERVE_OBSERVED"}}
    result = assemble_care_episodes(dict(anchors=[first, hold, uncertain, retry]),
                                    _config(), START, END, pv_retry_proofs=proof)
    assert len(result["episodes"]) == 2
    assert result["episodes"][0]["outcome"] == "REQUEST_ENDED_EFFECT_UNPROVEN"
    assert result["episodes"][1]["phases"][0]["stage_to"] == "PV_PRIORITY_REQUESTED"


@pytest.mark.parametrize("invalid_from", [None, "INVALID", 3, True, [], {"stage": "NONE"}])
def test_real_sqlite_invalid_previous_stage_provenance_is_not_confirmed(tmp_path, invalid_from):
    j, g = tmp_path / "journal.sqlite3", tmp_path / "graph.sqlite3"
    con = sqlite3.connect(j)
    try:
        con.execute("CREATE TABLE operational_events (id INTEGER PRIMARY KEY, event_type TEXT, started_at REAL, ended_at REAL, status TEXT, detail_json TEXT)")
        data = dict(stage_from=invalid_from, stage_to="GRID_REQUESTED",
                    controller_cycle_id=42, source="distinct_completed_controller_cycles")
        con.execute("INSERT INTO operational_events VALUES (1,?,?,?,?,?)",
                    ("battery_care_stage_transition", (T+1000)/1000, (T+1000)/1000, "resolved", json.dumps(data)))
        con.commit()
    finally:
        con.close()
    con = sqlite3.connect(g)
    try:
        con.execute("CREATE TABLE measurement_meta(key TEXT PRIMARY KEY,value TEXT)")
        con.execute("INSERT INTO measurement_meta VALUES ('schema_version','3')")
        con.execute("CREATE TABLE graph_runs(run_id INTEGER PRIMARY KEY,source TEXT,confidence TEXT)")
        con.execute("INSERT INTO graph_runs VALUES (17,'LIVE','OBSERVED')")
        con.execute("CREATE TABLE measurement_raw(ts_ms INTEGER PRIMARY KEY,cycle_index INTEGER,run_id INTEGER)")
        con.execute("INSERT INTO measurement_raw VALUES (?,?,?)", (T+1000,42,17))
        con.execute("CREATE TABLE graph_command_events(event_id INTEGER PRIMARY KEY,ts_ms INTEGER,event_type TEXT,run_id INTEGER,entity_id INTEGER,source_cycle_index INTEGER,publish_event_id INTEGER,readback_matches_desired INTEGER,effect_category TEXT)")
        con.commit()
    finally:
        con.close()
    before = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in (j,g)}
    response = query_care_crossdb(str(j), str(g), START, END)
    anchor = response["anchors"][0]
    assert anchor["stage_anchor_proven"] is False
    assert anchor["request_evidence"] == "NOT_EVALUABLE"
    assert anchor["graph_correlation"]["run_id"] is None
    episode_response = query_care_episodes(str(j), str(g), START, END)
    assert not episode_response["episodes"]
    assert episode_response["ancillary_events"][0]["reason"] == "NON_STAGE_OR_UNPROVEN_JOURNAL_ANCHOR"
    assert {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in (j,g)} == before


@pytest.mark.parametrize("invalid_to", [[], {}, 45, None])
def test_corrupt_stage_to_is_bounded_untrusted_data_not_http_crash(tmp_path, invalid_to):
    j, g = tmp_path / "journal.sqlite3", tmp_path / "graph.sqlite3"
    con = sqlite3.connect(j)
    try:
        con.execute("CREATE TABLE operational_events (id INTEGER PRIMARY KEY,event_type TEXT,started_at REAL,ended_at REAL,status TEXT,detail_json TEXT)")
        con.execute("INSERT INTO operational_events VALUES(1,?,?,?,?,?)",
                    ("battery_care_stage_transition", (T+1000)/1000, (T+1000)/1000, "resolved",
                     json.dumps({"stage_from":"NONE","stage_to":invalid_to,"controller_cycle_id":42,
                                 "source":"distinct_completed_controller_cycles"})))
        con.commit()
    finally:
        con.close()
    response = query_care_crossdb(str(j), str(g), START, END)
    assert response["anchors"][0]["stage_anchor_proven"] is False
    assert response["anchors"][0]["request_evidence"] == "NOT_EVALUABLE"
    episode = query_care_episodes(str(j), str(g), START, END)
    assert episode["episodes"] == []
    assert episode["meta"]["physical_effect_proven"] is False
