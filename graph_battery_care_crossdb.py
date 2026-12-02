# SPDX-License-Identifier: AGPL-3.0-or-later
"""Bounded, read-only Battery Care journal / Graph V3 provenance correlation.

This is a *data contract* for the V18.2.0 investigation, not an effect
estimator or a second episode history.  A journal stage is a real completed-
cycle request; a nearby Graph publish remains an independent observation,
NOT proof that Battery Care caused or physically effected the publish.

Never creates/migrates/attaches a DB, never polls hardware, never writes state.
The UI episode assembly and config/season applicability belong to later blocks.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import sqlite3
from typing import Any, Dict, List, Optional, Tuple

MAX_WINDOW_MS = 48 * 60 * 60 * 1000
MAX_EVENTS = 500
MAX_DETAIL_BYTES = 16_384
MAX_NEARBY_SAMPLES = 64
# The journal runs asynchronously (normally every 2 seconds).  The window
# only *locates candidates*; exact cycle identity is mandatory for correlation.
CORRELATION_BEFORE_MS = 12_000
CORRELATION_AFTER_MS = 3_000
_ANCHOR_TYPES = (
    "battery_care_stage_transition", "battery_care_reserve_reached",
    "battery_care_emergency_failure",
)
_VALID_STAGES = frozenset((
    "PV_PRIORITY_REQUESTED", "GRID_REQUESTED", "EMERGENCY_REQUESTED",
    "RESERVE_POLICY", "STOP_HOLD", "NONE",
))


class CareCrossDbError(ValueError):
    """Invalid resource budget or selected time range."""


def _connect_existing(path: str) -> Optional[sqlite3.Connection]:
    if not path or not os.path.isfile(path):
        return None
    # Path.as_uri() quotes spaces, '#' and '?'; mode=ro forbids schema writes.
    try:
        conn = sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True, timeout=0.5)
    except sqlite3.DatabaseError:
        return None
    try:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA query_only=ON")
        conn.execute("PRAGMA busy_timeout=500")
        return conn
    except BaseException:
        conn.close()
        raise


def _has_table(conn: sqlite3.Connection, table: str) -> bool:
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone() is not None


def _detail(raw: Any) -> Dict[str, Any]:
    if not isinstance(raw, str) or len(raw.encode("utf-8")) > MAX_DETAIL_BYTES:
        return {}
    try:
        value = json.loads(raw)
    except (TypeError, ValueError):
        return {}
    return value if isinstance(value, dict) else {}


def _cycle(value: Any) -> Optional[int]:
    return value if type(value) is int and 0 < value < 2**63 else None


def _journal_anchors(conn: sqlite3.Connection, start_ms: int, end_ms: int, limit: int) -> Tuple[List[sqlite3.Row], bool, Optional[sqlite3.Row]]:
    start_s, end_s = start_ms / 1000.0, end_ms / 1000.0
    sql = """SELECT id,event_type,started_at,ended_at,status,detail_json
               FROM operational_events
               WHERE event_type IN (?,?,?) AND started_at>=? AND started_at<=?
               ORDER BY started_at,id LIMIT ?"""
    rows = conn.execute(sql, (*_ANCHOR_TYPES, start_s, end_s, limit + 1)).fetchall()
    # This predecessor is only a *boundary hint*, not proof of continuity.
    prior = conn.execute(
        """SELECT id,event_type,started_at,ended_at,status,detail_json
           FROM operational_events
           WHERE event_type='battery_care_stage_transition' AND started_at<?
           ORDER BY started_at DESC,id DESC LIMIT 1""", (start_s,),
    ).fetchone()
    return rows[:limit], len(rows) > limit, prior


def _graph_match(conn: Optional[sqlite3.Connection], ts_ms: int, cycle: Optional[int]) -> Dict[str, Any]:
    absent = {
        "status": "NOT_EVALUABLE", "run_id": None, "entity_id": None,
        "sample_ts_ms": None, "publish_candidates": [],
        "publish_status": "NOT_EVALUABLE", "publish_causal_attribution": "NOT_PROVEN",
    }
    if conn is None or cycle is None:
        return {**absent, "reason": "GRAPH_MISSING_OR_CYCLE_UNKNOWN"}
    try:
        rows = conn.execute(
        """SELECT m.ts_ms,m.run_id,r.source,r.confidence
           FROM measurement_raw AS m
           JOIN graph_runs AS r ON r.run_id=m.run_id
           WHERE m.ts_ms BETWEEN ? AND ? AND m.cycle_index=?
           ORDER BY m.ts_ms LIMIT ?""",
        (ts_ms - CORRELATION_BEFORE_MS, ts_ms + CORRELATION_AFTER_MS,
         cycle, MAX_NEARBY_SAMPLES + 1),
        ).fetchall()
    except sqlite3.DatabaseError:
        return {**absent, "reason": "GRAPH_SCHEMA_OR_QUERY_UNAVAILABLE"}
    if len(rows) > MAX_NEARBY_SAMPLES:
        return {**absent, "reason": "SAMPLE_WINDOW_LIMIT"}
    # A replay/backfill row or overlapping runs can only be shown as unknown;
    # it must not inherit live process identity from time/cycle coincidence.
    live = [x for x in rows if x["source"] == "LIVE" and x["confidence"] == "OBSERVED"]
    runs = {int(x["run_id"]) for x in live if x["run_id"] is not None}
    if len(runs) != 1 or len(live) != len(rows):
        return {**absent, "reason": "NO_UNIQUE_OBSERVED_LIVE_RUN"}
    run_id = next(iter(runs))
    # Return one observed cycle sample; never infer sequence continuity from it.
    sample_ts = min((int(x["ts_ms"]) for x in live), key=lambda x: abs(x - ts_ms))
    try:
        pub_rows = conn.execute(
        """SELECT event_id,ts_ms,run_id,entity_id,source_cycle_index,
                  publish_event_id,readback_matches_desired,effect_category
           FROM graph_command_events
           WHERE ts_ms BETWEEN ? AND ? AND event_type='PUBLISHED'
                 AND run_id=? AND source_cycle_index=?
           ORDER BY ts_ms,event_id LIMIT ?""",
        (ts_ms - CORRELATION_BEFORE_MS, ts_ms + CORRELATION_AFTER_MS,
         run_id, cycle, MAX_NEARBY_SAMPLES + 1),
        ).fetchall()
    except sqlite3.DatabaseError:
        return {**absent, "status": "CYCLE_RUN_OBSERVED", "run_id": run_id,
                "sample_ts_ms": sample_ts, "reason": "PUBLISH_SCHEMA_OR_QUERY_UNAVAILABLE"}
    if len(pub_rows) > MAX_NEARBY_SAMPLES:
        return {**absent, "status": "CYCLE_RUN_OBSERVED", "run_id": run_id,
                "sample_ts_ms": sample_ts, "reason": "PUBLISH_WINDOW_LIMIT"}
    entity_ids = {int(x["entity_id"]) for x in pub_rows if x["entity_id"] is not None}
    # Multiple entities or missing identity mean *no unique* entity binding.
    entity_id = next(iter(entity_ids)) if len(entity_ids) == 1 and all(x["entity_id"] is not None for x in pub_rows) else None
    candidates = [{
        "event_id": int(x["event_id"]), "ts_ms": int(x["ts_ms"]),
        "run_id": run_id, "entity_id": int(x["entity_id"]) if x["entity_id"] is not None else None,
        "publish_event_id": x["publish_event_id"],
        "readback_recorded": x["readback_matches_desired"],
        "effect_category_recorded": x["effect_category"],
    } for x in pub_rows]
    return {
        "status": "CYCLE_RUN_OBSERVED", "run_id": run_id,
        "sample_ts_ms": sample_ts, "entity_id": entity_id,
        "publish_candidates": candidates,
        "publish_status": "OBSERVED_SAME_CYCLE" if candidates else "NOT_EVALUABLE",
        # No stage->command cause asserted even when sample cycle IDs agree.
        "publish_causal_attribution": "NOT_PROVEN",
        "reason": "EXACT_CYCLE_AND_UNIQUE_LIVE_RUN",
    }


def query_care_crossdb(
    journal_path: str, graph_path: str, start_ms: int, end_ms: int,
    *, limit: int = 250,
) -> Dict[str, Any]:
    """Read bounded journal anchors + independently correlated Graph evidence.

    Legacy/unavailable DBs return explicit uncertainty.  This does not assemble
    complete episodes, infer monitoring coverage, or claim physical success.
    """
    if type(start_ms) is not int or type(end_ms) is not int or end_ms <= start_ms or end_ms - start_ms > MAX_WINDOW_MS:
        raise CareCrossDbError("INVALID_CARE_TIME_WINDOW")
    if type(limit) is not int or limit < 1 or limit > MAX_EVENTS:
        raise CareCrossDbError("INVALID_CARE_EVENT_LIMIT")
    journal = graph = None
    try:
        journal = _connect_existing(journal_path)
        graph = _connect_existing(graph_path)
        try:
            valid_journal = journal is not None and _has_table(journal, "operational_events")
        except sqlite3.DatabaseError:
            valid_journal = False
        graph_tables = ("measurement_meta", "measurement_raw", "graph_runs", "graph_command_events")
        try:
            valid_graph = graph is not None and all(_has_table(graph, t) for t in graph_tables)
            if valid_graph:
                row = graph.execute("SELECT value FROM measurement_meta WHERE key='schema_version'").fetchone()
                valid_graph = row is not None and str(row[0]) == "3"
        except sqlite3.DatabaseError:
            valid_graph = False
        if not valid_graph and graph is not None:
            graph.close()
            graph = None
        if not valid_journal:
            return {
                "contract_version": 1, "anchors": [], "truncated": False,
                "left_boundary": {"status": "UNKNOWN_HISTORY"},
                "journal_coverage": "UNKNOWN_HISTORY", "graph_coverage": "AVAILABLE" if valid_graph else "UNKNOWN_HISTORY",
                "status": "NOT_EVALUABLE", "meta": {"read_only": True, "physical_effect_proven": False},
            }
        assert journal is not None
        try:
            rows, truncated, prior = _journal_anchors(journal, start_ms, end_ms, limit)
        except sqlite3.DatabaseError:
            return {
                "contract_version": 1, "anchors": [], "truncated": False,
                "left_boundary": {"status": "UNKNOWN_HISTORY"},
                "journal_coverage": "UNKNOWN_HISTORY",
                "graph_coverage": "PARTIAL_OBSERVED_CYCLES_ONLY" if valid_graph else "UNKNOWN_HISTORY",
                "status": "NOT_EVALUABLE",
                "meta": {"read_only": True, "physical_effect_proven": False,
                         "reason": "JOURNAL_SCHEMA_OR_QUERY_UNAVAILABLE"},
            }
        source = hashlib.sha256(os.path.abspath(journal_path).encode("utf-8")).hexdigest()[:12]
        anchors: List[Dict[str, Any]] = []
        for row in rows:
            data = _detail(row["detail_json"])
            is_stage = str(row["event_type"]) == "battery_care_stage_transition"
            stage = data.get("stage_to") if is_stage else None
            cycle = _cycle(data.get("controller_cycle_id")) if is_stage else None
            trustworthy = (not is_stage or (type(stage) is str and stage in _VALID_STAGES and
                           type(data.get("stage_from")) is str and data["stage_from"] in _VALID_STAGES and
                           data.get("source") == "distinct_completed_controller_cycles" and cycle is not None))
            ts_ms = round(float(row["started_at"]) * 1000)
            related = _graph_match(graph, ts_ms, cycle) if trustworthy and is_stage else {
                "status": "NOT_EVALUABLE", "reason": "NO_EXPLICIT_CYCLE_IDENTITY",
                "run_id": None, "entity_id": None, "publish_candidates": [],
                "publish_status": "NOT_EVALUABLE", "publish_causal_attribution": "NOT_PROVEN",
            }
            anchors.append({
                "anchor_id": f"journal:{source}:{int(row['id'])}:{ts_ms}",
                "journal_event_id": int(row["id"]), "event_type": str(row["event_type"]),
                "ts_ms": ts_ms, "status": str(row["status"]),
                "stage_from": data.get("stage_from") if is_stage else None,
                "stage_to": stage, "controller_cycle_id": cycle,
                # Original completed-cycle mode, not inferred from the stage.
                "observed_mode": data.get("observed_mode") if is_stage else None,
                "policy_floor_soc": data.get("policy_floor_soc") if is_stage else None,
                "request_evidence": "OBSERVED" if is_stage and trustworthy and stage.endswith("REQUESTED") else "NOT_EVALUABLE",
                "stage_anchor_proven": bool(is_stage and trustworthy),
                "physical_effect": "NOT_EVALUABLE", "care_caused_publish": False,
                "graph_correlation": related,
            })
        prior_data = _detail(prior["detail_json"]) if prior is not None else {}
        left = {
            "status": "POSSIBLE_OPEN_AT_LEFT_BOUNDARY" if prior is not None else "UNKNOWN_HISTORY",
            "last_stage": prior_data.get("stage_to") if prior is not None else None,
            "continuity": "NOT_PROVEN",
            "anchor_event_id": int(prior["id"]) if prior is not None else None,
        }
        return {
            "contract_version": 1, "anchors": anchors, "truncated": truncated,
            "left_boundary": left,
            "journal_coverage": "PARTIAL_OBSERVED_EVENTS_ONLY",
            "graph_coverage": "PARTIAL_OBSERVED_CYCLES_ONLY" if valid_graph else "UNKNOWN_HISTORY",
            "status": "PARTIAL_EVIDENCE" if anchors else "NOT_EVALUABLE",
            "meta": {"read_only": True, "physical_effect_proven": False,
                     "care_energy_attribution": "NOT_EVALUABLE",
                     "episode_assembly": "NOT_IMPLEMENTED_BLOCK0",
                     "bounded_max_window_ms": MAX_WINDOW_MS},
        }
    finally:
        if journal is not None:
            journal.close()
        if graph is not None:
            graph.close()
