# SPDX-License-Identifier: AGPL-3.0-or-later
"""PV/HOLD/PV continuity is source-proof gated, not a timed clustering rule."""
import hashlib
import json
import sqlite3

import pytest

from graph_battery_care_episodes import assemble_care_episodes, query_care_episodes

T = 1794312000000
START, END = T - 10_000, T + 40_000


def _config():
    return dict(effective_from_ms=0, config_control_hash="actual-config", known=1,
                care_enabled=1, care_start="10-15", care_end="03-15",
                care_r=35, care_n=25, care_e=15,
                care_grid_cap_known=0, care_grid_cap_w=None)


def _stage(n, stage, prior, mode, *, run=7, ts=None):
    ts = T + n * 1000 if ts is None else ts
    return dict(anchor_id=f"journal:source:{n}:{ts}", journal_event_id=n,
                event_type="battery_care_stage_transition", ts_ms=ts,
                stage_from=prior, stage_to=stage, stage_anchor_proven=True,
                controller_cycle_id=n * 2, observed_mode=mode,
                request_evidence="OBSERVED" if stage.endswith("REQUESTED") else "NOT_EVALUABLE",
                graph_correlation=dict(status="CYCLE_RUN_OBSERVED", run_id=run,
                                       entity_id=4, publish_status="NOT_EVALUABLE",
                                       publish_candidates=[]))


def _anchors():
    return [_stage(1, "PV_PRIORITY_REQUESTED", "NONE", "CHARGE"),
            _stage(3, "NONE", "PV_PRIORITY_REQUESTED", "HOLD"),
            _stage(6, "PV_PRIORITY_REQUESTED", "NONE", "CHARGE")]


def _assemble(anchors=None, *, proofs=None, barriers=None, rows=None):
    anchors = _anchors() if anchors is None else anchors
    return assemble_care_episodes(dict(anchors=anchors), [_config()] if rows is None else rows,
                                  START, END, history_barriers=barriers, pv_retry_proofs=proofs)


def _proof(anchors=None):
    a = _anchors() if anchors is None else anchors
    return {(a[1]["anchor_id"], a[2]["anchor_id"]):
            dict(status="VALID_SOC_BELOW_HISTORIC_RESERVE_OBSERVED", sample_count=8,
                 source_freshness="NOT_PROVEN_BY_GRAPH_V3", care_causality="NOT_PROVEN")}


def test_no_soc_proof_preserves_two_request_fragments_even_for_short_hold():
    result = _assemble()
    assert len(result["episodes"]) == 2
    assert result["episodes"][0]["outcome"] == "REQUEST_ENDED_EFFECT_UNPROVEN"


def test_positive_soc_proof_can_link_pv_hold_retry_without_claiming_physical_causality():
    result = _assemble(proofs=_proof())
    assert len(result["episodes"]) == 1
    episode = result["episodes"][0]
    assert [phase["stage_to"] for phase in episode["phases"]] == [
        "PV_PRIORITY_REQUESTED", "NONE", "PV_PRIORITY_REQUESTED"]
    assert episode["phases"][1]["phase_kind"] == "PV_HOLD_PAUSE"
    assert episode["phases"][1]["continuity_evidence"]["source_freshness"] == "NOT_PROVEN_BY_GRAPH_V3"
    assert episode["outcome"] == "OPEN_AT_RIGHT_BOUNDARY"
    assert episode["physical_success"] == "NOT_EVALUABLE"
    assert episode["causal_care_energy"] == "NOT_EVALUABLE"


@pytest.mark.parametrize("change", ["different-run", "manual-mode", "ambiguous-stage", "config-change", "graph-gap"])
def test_retry_refuses_unproven_or_interrupted_continuity(change):
    anchors = _anchors()
    rows = [_config()]
    barriers = None
    if change == "different-run":
        anchors[-1]["graph_correlation"]["run_id"] = 8
    if change == "manual-mode":
        anchors[1]["observed_mode"] = "MANUAL"
    if change == "ambiguous-stage":
        anchors[1]["stage_anchor_proven"] = False
    if change == "config-change":
        rows.append(dict(_config(),effective_from_ms=T+4_000,config_control_hash="changed"))
    if change == "graph-gap":
        barriers = [dict(start_ms=T+4_000, end_ms=T+5_000, reason="PURGED_BY_RETENTION")]
    result = _assemble(anchors, proofs=_proof(anchors), barriers=barriers, rows=rows)
    assert len(result["episodes"]) == 2
    assert all(e["physical_success"] == "NOT_EVALUABLE" for e in result["episodes"])


def _db_pair(tmp_path, *, quality_fail=False, soc_reached=False, gap=False):
    j, g = tmp_path/"journal.sqlite3", tmp_path/"graph.sqlite3"
    con = sqlite3.connect(j)
    try:
        con.execute("CREATE TABLE operational_events (id INTEGER PRIMARY KEY,event_type TEXT,started_at REAL,ended_at REAL,status TEXT,detail_json TEXT)")
        for a in _anchors():
            data = dict(stage_from=a["stage_from"],stage_to=a["stage_to"],
                        controller_cycle_id=a["controller_cycle_id"],
                        observed_mode=a["observed_mode"],
                        policy_floor_soc=35,
                        source="distinct_completed_controller_cycles")
            con.execute("INSERT INTO operational_events VALUES(?,?,?,?,?,?)",
                        (a["journal_event_id"], a["event_type"],a["ts_ms"]/1000.,
                         a["ts_ms"]/1000.,"resolved",json.dumps(data)))
        con.commit()
    finally:
        con.close()
    con = sqlite3.connect(g)
    try:
        con.execute("CREATE TABLE measurement_meta (key TEXT PRIMARY KEY,value TEXT)")
        con.execute("INSERT INTO measurement_meta VALUES ('schema_version','3')")
        con.execute("CREATE TABLE graph_runs (run_id INTEGER PRIMARY KEY,source TEXT,confidence TEXT)")
        con.execute("INSERT INTO graph_runs VALUES (7,'LIVE','OBSERVED')")
        con.execute("CREATE TABLE graph_config_timeline (effective_from_ms INTEGER PRIMARY KEY,config_control_hash TEXT,known INTEGER,care_enabled INTEGER,care_start TEXT,care_end TEXT,care_r INTEGER,care_n INTEGER,care_e INTEGER,care_grid_cap_known INTEGER,care_grid_cap_w REAL)")
        con.execute("INSERT INTO graph_config_timeline VALUES (0,'actual-config',1,1,'10-15','03-15',35,25,15,0,NULL)")
        con.execute("CREATE TABLE measurement_raw (ts_ms INTEGER PRIMARY KEY,cycle_index INTEGER,run_id INTEGER,quality_flags INTEGER,zendure_soc_tenths_percent INTEGER)")
        for n in (range(0, 9) if not gap else [0,1,3,4,5]):
            flags = 0 if quality_fail and n == 4 else 4
            soc = 350 if soc_reached and n == 4 else 300
            cycle = {1:2,3:6,6:12}.get(n,0)
            con.execute("INSERT INTO measurement_raw VALUES (?,?,?,?,?)", (T+n*1000,cycle,7,flags,soc))
        con.execute("CREATE TABLE graph_command_events (event_id INTEGER PRIMARY KEY,ts_ms INTEGER,event_type TEXT,run_id INTEGER,entity_id INTEGER,source_cycle_index INTEGER,publish_event_id INTEGER,readback_matches_desired INTEGER,effect_category TEXT)")
        con.commit()
    finally:
        con.close()
    return j, g


@pytest.mark.parametrize("invalid", [None,"quality","reserve","gap"])
def test_sqlite_real_query_can_link_only_verified_soc_trace_and_is_readonly(tmp_path, invalid):
    j,g = _db_pair(tmp_path,quality_fail=invalid=="quality",soc_reached=invalid=="reserve",gap=invalid=="gap")
    digests={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in (j,g)}
    r=query_care_episodes(str(j),str(g),START,END)
    if invalid is None:
        assert len(r["episodes"]) == 1
        assert r["episodes"][0]["phases"][1]["phase_kind"] == "PV_HOLD_PAUSE"
        assert r["episodes"][0]["continuity"].endswith("SOURCE_FRESHNESS_NOT_PROVEN")
    else:
        assert len(r["episodes"]) == 2
    assert r["meta"]["physical_effect_proven"] is False
    assert digests == {p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in (j,g)}
