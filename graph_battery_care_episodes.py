# SPDX-License-Identifier: AGPL-3.0-or-later
"""Read-only, bounded, conservative Battery-Care episode fragments for Graph V3.

Positive Care requests originate ONLY in real completed-cycle journal anchors.
An episode container is a positively supported stage chain (same observed
LIVE run, successive stage_from -> stage_to, increasing controller cycles,
and historically enabled policy). Timing alone NEVER merges episodes.

Stage/command coincidence is descriptive and cannot prove Care caused a
publish; no positive readback, physical effect, success or energy assertion is
constructed by this module.  Graph GAP/retention uncertainty remains visible.
"""
from __future__ import annotations

from typing import Any, Dict, List, Mapping, Optional
import sqlite3

from graph_battery_care_context import care_context_at_ms, care_config_context_segments, _row_at
from graph_battery_care_crossdb import (
    CareCrossDbError, _connect_existing, _has_table, query_care_crossdb,
    MAX_WINDOW_MS,
)

_REQUESTS = frozenset(("PV_PRIORITY_REQUESTED", "GRID_REQUESTED", "EMERGENCY_REQUESTED"))
_TERMINAL = frozenset(("NONE", "STOP_HOLD", "RESERVE_POLICY"))
_MAX_CONFIG_ROWS = 1000
# A PV -> HOLD/NONE -> PV retry can only be linked with additional bounded,
# independently stored SOC evidence.  Time proximity alone is never proof.
_MAX_RETRY_PROBES = 32
_MAX_RETRY_SOC_ROWS = 512
_MAX_SOC_SAMPLE_GAP_MS = 10_000
_SOC_VALID_QUALITY_BIT = 1 << 2  # Graph V3 QUALITY_ZENDURE_SOC_VALID


def _historical_config(graph_path: str, start_ms: int, end_ms: int) -> tuple[List[Dict[str, Any]], str]:
    """Read effective rows, including one predecessor; never create a DB."""
    conn: Optional[sqlite3.Connection] = None
    try:
        conn = _connect_existing(graph_path)
        if conn is None or not _has_table(conn, "graph_config_timeline") or not _has_table(conn, "measurement_meta"):
            return [], "UNKNOWN_HISTORY"
        v = conn.execute("SELECT value FROM measurement_meta WHERE key='schema_version'").fetchone()
        if v is None or str(v[0]) != "3":
            return [], "UNKNOWN_HISTORY"
        before = conn.execute(
            "SELECT * FROM graph_config_timeline WHERE effective_from_ms<=? "
            "ORDER BY effective_from_ms DESC LIMIT 1", (start_ms,),
        ).fetchall()
        during = conn.execute(
            "SELECT * FROM graph_config_timeline WHERE effective_from_ms>? "
            "AND effective_from_ms<=? ORDER BY effective_from_ms LIMIT ?",
            (start_ms, end_ms, _MAX_CONFIG_ROWS + 1),
        ).fetchall()
        if len(during) > _MAX_CONFIG_ROWS:
            return [], "BOUND_EXCEEDED"
        return [dict(row) for row in before + during], "HISTORICAL_ROWS_PRESENT" if before or during else "UNKNOWN_HISTORY"
    except (sqlite3.DatabaseError, OSError, ValueError):
        return [], "UNKNOWN_HISTORY"
    finally:
        if conn is not None:
            conn.close()


def _history_barriers(graph_path: str, start_ms: int, end_ms: int) -> List[Dict[str, Any]]:
    """Known Graph GAP/retention is a hard split, never interpolated.

    Only explicit negative evidence is a barrier. Missing evidence tables
    mean coverage remains UNKNOWN (already carried in the API response),
    NOT proof that the data was continuous.
    """
    conn: Optional[sqlite3.Connection] = None
    out: List[Dict[str, Any]] = []
    try:
        conn = _connect_existing(graph_path)
        if conn is None:
            return []
        if _has_table(conn, "graph_availability_segments"):
            rows = conn.execute(
                "SELECT from_ms,to_ms,status FROM graph_availability_segments "
                "WHERE resolution IN ('1min','highres') AND entity_id IS NULL "
                "AND series_id IN ('zendure_actual_power_w','zendure_soc_percent') "
                "AND status IN ('GAP','PURGED_BY_RETENTION') "
                "AND from_ms<? AND to_ms>? "
                "ORDER BY from_ms LIMIT 1001", (end_ms,start_ms),
            ).fetchall()
            if len(rows) > 1000:
                return [{"start_ms": start_ms, "end_ms": end_ms, "reason": "EVIDENCE_BARRIER_BUDGET"}]
            out.extend({"start_ms": int(x[0]), "end_ms": int(x[1]), "reason": str(x[2])} for x in rows)
        if _has_table(conn, "graph_retention_ledger"):
            rows = conn.execute(
                "SELECT from_ms,to_ms FROM graph_retention_ledger "
                "WHERE action='PURGE' AND data_class IN ('SYSTEM_HIGHRES','SYSTEM_1MIN') "
                "AND from_ms<? AND to_ms>? ORDER BY from_ms LIMIT 1001", (end_ms,start_ms),
            ).fetchall()
            if len(rows) > 1000:
                return [{"start_ms": start_ms, "end_ms": end_ms, "reason": "RETENTION_BARRIER_BUDGET"}]
            out.extend({"start_ms": int(x[0]), "end_ms": int(x[1]), "reason": "PURGED_BY_RETENTION"} for x in rows)
        return out
    except (sqlite3.DatabaseError, OSError, ValueError):
        return [{"start_ms": start_ms, "end_ms": end_ms, "reason": "EVIDENCE_QUERY_UNAVAILABLE"}]
    finally:
        if conn is not None:
            conn.close()


def _read_pv_retry_proofs(
    graph_path: str, anchors: List[Mapping[str, Any]],
    config_rows: List[Mapping[str, Any]], timezone_name: str,
) -> Dict[tuple[str, str], Dict[str, Any]]:
    """Optional *observational* PV retry linking, not proof of Care causality.

    Only request/HOLD/request triples with the same observed Graph run can
    be candidates.  The actual observation is a bounded scan of V3 raw SOC,
    entirely valid and under the historical reserve across the pause.  V3
    validity does NOT prove the original MQTT SOC freshness; the response
    labels that limitation and never marks physical effect as established.
    """
    stages = [a for a in anchors if a.get("event_type") == "battery_care_stage_transition"
              and a.get("stage_anchor_proven")]
    triples = []
    for previous, middle, resumed in zip(stages, stages[1:], stages[2:]):
        if not (previous.get("stage_to") == "PV_PRIORITY_REQUESTED"
                and middle.get("stage_from") == "PV_PRIORITY_REQUESTED"
                and middle.get("stage_to") == "NONE"
                and middle.get("observed_mode") == "HOLD"
                and resumed.get("stage_from") == "NONE"
                and resumed.get("stage_to") == "PV_PRIORITY_REQUESTED"):
            continue
        previous_graph = previous.get("graph_correlation") or {}
        middle_graph = middle.get("graph_correlation") or {}
        resumed_graph = resumed.get("graph_correlation") or {}
        run = resumed_graph.get("run_id")
        if (type(run) is not int or run <= 0 or
                any(g.get("status") != "CYCLE_RUN_OBSERVED" or g.get("run_id") != run
                    for g in (previous_graph, middle_graph, resumed_graph))):
            continue
        begin, end = middle.get("ts_ms"), resumed.get("ts_ms")
        if type(begin) is not int or type(end) is not int or not begin < end:
            continue
        cx = care_context_at_ms(config_rows, begin, timezone_name=timezone_name)
        cy = care_context_at_ms(config_rows, end, timezone_name=timezone_name)
        historic_row = _row_at(config_rows, begin)
        reserve = historic_row.get("care_r") if historic_row is not None else None
        if (cx["state"] != "ENABLED_MONITORING" or cy["state"] != "ENABLED_MONITORING"
                or not cx["config_control_hash"] or cx["config_control_hash"] != cy["config_control_hash"]
                or type(reserve) not in (int, float) or not 0 < reserve <= 100):
            continue
        if any(type(r.get("effective_from_ms")) is int and begin < r["effective_from_ms"] <= end
               for r in config_rows):
            continue
        triples.append((middle["anchor_id"], resumed["anchor_id"], begin, end, run, reserve))

    if not triples or len(triples) > _MAX_RETRY_PROBES:
        return {}  # No unbounded query fanout; no invented proof.
    conn = None
    proofs = {}
    try:
        conn = _connect_existing(graph_path)
        if conn is None or not _has_table(conn, "measurement_raw"):
            return {}
        for key1, key2, begin, end, run, reserve in triples:
            try:
                raw = conn.execute(
                    "SELECT ts_ms,run_id,quality_flags,zendure_soc_tenths_percent "
                    "FROM measurement_raw WHERE ts_ms>=? AND ts_ms<=? "
                    "ORDER BY ts_ms LIMIT ?",
                    (begin - _MAX_SOC_SAMPLE_GAP_MS, end + _MAX_SOC_SAMPLE_GAP_MS,
                     _MAX_RETRY_SOC_ROWS + 1),
                ).fetchall()
            except sqlite3.DatabaseError:
                return {}
            if len(raw) < 2 or len(raw) > _MAX_RETRY_SOC_ROWS:
                continue
            if (int(raw[0]["ts_ms"]) > begin or int(raw[-1]["ts_ms"]) < end):
                continue  # Must actually bracket the HOLD and next PV stage.
            if any(
                row["run_id"] != run or
                not isinstance(row["quality_flags"], int) or
                not (row["quality_flags"] & _SOC_VALID_QUALITY_BIT) or
                type(row["zendure_soc_tenths_percent"]) is not int or
                not (0 <= row["zendure_soc_tenths_percent"] < reserve * 10)
                for row in raw
            ):
                continue
            if any(int(right["ts_ms"]) - int(left["ts_ms"]) > _MAX_SOC_SAMPLE_GAP_MS
                   for left, right in zip(raw, raw[1:])):
                continue
            proofs[(key1, key2)] = {
                "status": "VALID_SOC_BELOW_HISTORIC_RESERVE_OBSERVED",
                "sample_count": len(raw), "reserve_soc_percent": reserve,
                "first_sample_ms": int(raw[0]["ts_ms"]),
                "last_sample_ms": int(raw[-1]["ts_ms"]),
                "source_freshness": "NOT_PROVEN_BY_GRAPH_V3",
                "care_causality": "NOT_PROVEN",
            }
        return proofs
    except (OSError, ValueError, sqlite3.DatabaseError):
        return {}
    finally:
        if conn is not None:
            conn.close()


def _evidence_levels(source: Mapping[str, Any], *, stage_proven: bool) -> Dict[str, str]:
    """Five independent Care evidence levels; never promote a coincident
    publish to a Care-caused device response.  Per-publish proof is obtained
    separately through the existing read-only command_follow contract.
    """
    candidates = source.get("publish_candidates") or []
    unambiguous_publish = (
        stage_proven and source.get("run_id") is not None
        and source.get("entity_id") is not None
        and source.get("publish_evidence") == "OBSERVED_SAME_CYCLE"
        and len(candidates) == 1 and isinstance(candidates[0], Mapping)
        and type(candidates[0].get("event_id")) is int
        and candidates[0]["event_id"] > 0
    )
    return {
        "TRIGGER_OBSERVED": "OBSERVED" if stage_proven else "UNKNOWN_HISTORY",
        "CARE_REQUESTED": "OBSERVED" if stage_proven and source.get("request_evidence") == "OBSERVED" else "NOT_EVALUABLE",
        "COMMAND_PUBLISHED": "OBSERVED" if unambiguous_publish else "NOT_EVALUABLE",
        "DEVICE_READBACK_OBSERVED": "NOT_EVALUABLE",
        "PHYSICAL_POWER_OBSERVED": "NOT_EVALUABLE",
    }


def assemble_care_episodes(
    crossdb: Mapping[str, Any], config_rows: List[Mapping[str, Any]],
    start_ms: int, end_ms: int, *, timezone_name: str = "Europe/Berlin",
    history_barriers: Optional[List[Mapping[str, Any]]] = None,
    pv_retry_proofs: Optional[Mapping[tuple[str, str], Mapping[str, Any]]] = None,
) -> Dict[str, Any]:
    """Deterministic assembly from *bounded* real anchors; never infer effects.

    An uncorrelated stage remains a visible isolated fragment. Confirmed
    container continuity requires a positively observed run AND a matching
    stage transition. No maximum time gap ever *creates* continuity.
    """
    if (type(start_ms) is not int or type(end_ms) is not int or
            not start_ms < end_ms or end_ms - start_ms > MAX_WINDOW_MS):
        raise CareCrossDbError("INVALID_CARE_EPISODE_WINDOW")
    anchors = list(crossdb.get("anchors") or [])
    if len(anchors) > 500 or len(config_rows) > _MAX_CONFIG_ROWS + 1 or len(history_barriers or []) > 2001:
        raise CareCrossDbError("UNBOUNDED_CARE_EPISODE_INPUT")
    # Segment context is separate from episode state, including DST boundaries.
    context_segments = care_config_context_segments(
        config_rows, start_ms, end_ms, timezone_name=timezone_name,
    )
    episodes: List[Dict[str, Any]] = []
    unverified: List[Dict[str, Any]] = []
    ancillary: List[Dict[str, Any]] = []
    current: Optional[Dict[str, Any]] = None
    last_anchor: Optional[Mapping[str, Any]] = None
    last_context_hash: Optional[str] = None
    seen_ids = set()
    pending_pv_retry: Optional[Dict[str, Any]] = None

    for a in sorted(anchors, key=lambda item: (item["ts_ms"], item["journal_event_id"])):
        anchor_id = a.get("anchor_id")
        if not anchor_id or anchor_id in seen_ids:
            continue
        seen_ids.add(anchor_id)
        ts_ms = a["ts_ms"]
        context = care_context_at_ms(config_rows, ts_ms, timezone_name=timezone_name)
        graph = a.get("graph_correlation") or {}
        stage = a.get("stage_to")
        proven = bool(a.get("stage_anchor_proven"))
        run = graph.get("run_id") if graph.get("status") == "CYCLE_RUN_OBSERVED" else None
        cfg_hash = context["config_control_hash"]
        source = {
            "anchor_id": anchor_id, "journal_event_id": a["journal_event_id"],
            "ts_ms": ts_ms, "event_type": a.get("event_type"), "stage_from": a.get("stage_from"),
            "stage_to": stage, "controller_cycle_id": a.get("controller_cycle_id"),
            "run_id": run, "entity_id": graph.get("entity_id"),
            "observed_mode": a.get("observed_mode"),
            "policy_state": context["state"], "config_control_hash": cfg_hash,
            "config_effective_from_ms": context["config_effective_from_ms"],
            "cap_known": context["cap_known"], "cap_w": context["cap_w"],
            "request_evidence": a.get("request_evidence", "NOT_EVALUABLE"),
            "publish_evidence": graph.get("publish_status", "NOT_EVALUABLE"),
            "publish_candidates": graph.get("publish_candidates") or [],
            "publish_causality": "NOT_PROVEN", "device_readback": "NOT_EVALUABLE",
            "physical_power": "NOT_EVALUABLE", "care_extra_energy": "NOT_EVALUABLE",
            "continuity": "NOT_PROVEN",
        }
        source["evidence_levels"] = _evidence_levels(
            source, stage_proven=(proven and
                                  a.get("event_type") == "battery_care_stage_transition" and
                                  context["state"] == "ENABLED_MONITORING")
        )
        source["evidence_causality"] = "NOT_PROVEN"
        # Status and reserve journal events lack the completed-cycle stage
        # contract. Never assign them to the nearest episode by timestamp.
        if a.get("event_type") != "battery_care_stage_transition" or not proven:
            if a.get("event_type") == "battery_care_stage_transition":
                # Even an untrusted intermediate stage is positive evidence of a
                # possible transition.  It must break the previously asserted
                # stage chain, rather than let two later valid anchors silently
                # bridge over an unknown/unproven controller transition.
                pending_pv_retry = None
                if current is not None:
                    current["outcome"] = "INCOMPLETE_CONTINUITY_NOT_PROVEN"
                    current["continuity"] = "CONTINUITY_NOT_PROVEN"
                current = None
                last_anchor = None
                last_context_hash = None
            ancillary.append({**source, "reason": "NON_STAGE_OR_UNPROVEN_JOURNAL_ANCHOR"})
            # Unrelated journal notices do not establish, nor destroy, stage continuity.
            continue
        if stage in _REQUESTS and context["state"] != "ENABLED_MONITORING":
            pending_pv_retry = None
            if current is not None:
                current["outcome"] = "INCOMPLETE_POLICY_CHANGED_OR_UNKNOWN"
                current["continuity"] = "CONTINUITY_NOT_PROVEN"
            current = None
            last_anchor = None
            unverified.append({**source, "reason": "HISTORICAL_POLICY_NOT_PROVEN_ACTIVE"})
            continue
        if stage not in _REQUESTS and stage not in _TERMINAL:
            pending_pv_retry = None
            if current is not None:
                current["outcome"] = "INCOMPLETE_CONTINUITY_NOT_PROVEN"
                current["continuity"] = "CONTINUITY_NOT_PROVEN"
            current = None
            last_anchor = None
            last_context_hash = None
            ancillary.append({**source, "reason": "UNSUPPORTED_STAGE"})
            continue
        if current is not None and last_anchor is not None:
            last_graph = last_anchor.get("graph_correlation") or {}
            last_ts = int(last_anchor["ts_ms"])
            explicit_gap = any(
                int(b["start_ms"]) < ts_ms and int(b["end_ms"]) > last_ts
                for b in (history_barriers or [])
            )
            intervening_config = any(
                last_ts < r.get("effective_from_ms", -1) <= ts_ms
                for r in config_rows if type(r.get("effective_from_ms")) is int
            )
            crossed_noncare = any(
                seg["start_ms"] < ts_ms and seg["end_ms"] > last_ts and
                seg["state"] != "ENABLED_MONITORING"
                for seg in context_segments
            )
            # This is *structural* stage-chain evidence, not full sampling
            # coverage. Missing graph run or policy change breaks the chain.
            chain = (
                not explicit_gap and not intervening_config and not crossed_noncare and
                run is not None and run == current["run_id"] and
                last_graph.get("status") == "CYCLE_RUN_OBSERVED" and
                a.get("stage_from") == last_anchor.get("stage_to") and
                isinstance(a.get("controller_cycle_id"), int) and
                isinstance(last_anchor.get("controller_cycle_id"), int) and
                a["controller_cycle_id"] > last_anchor["controller_cycle_id"] and
                cfg_hash == last_context_hash and
                context["state"] == "ENABLED_MONITORING"
            )
            if chain:
                current["phases"][-1]["end_ms"] = ts_ms
                current["phases"][-1]["end_evidence"] = "NEXT_STAGE_TRANSITION_OBSERVED"
                if stage in _REQUESTS:
                    source["continuity"] = "STAGE_CHAIN_OBSERVED_COVERAGE_NOT_PROVEN"
                    current["phases"].append({**source, "end_ms": None,
                                              "end_evidence": "NOT_EVALUABLE"})
                    last_anchor = a
                else:
                    current["end_ms"] = ts_ms
                    current["end_anchor_id"] = anchor_id
                    current["outcome"] = ("ABORTED_OR_INTERRUPTED" if stage == "STOP_HOLD"
                                          else "REQUEST_ENDED_EFFECT_UNPROVEN")
                    current["closure_evidence"] = source
                    # A resolved PV->HOLD transition is a *candidate* pause,
                    # not proof of a finished underlying reserve occasion.
                    pending_pv_retry = ({"episode": current, "last_request": last_anchor,
                                         "hold": a, "hold_source": source}
                                        if stage == "NONE"
                                        and last_anchor.get("stage_to") == "PV_PRIORITY_REQUESTED"
                                        and a.get("observed_mode") == "HOLD" else None)
                    current = None
                    last_anchor = None
                continue
            # A gap, conflict or restart is not a completed episode.
            current["outcome"] = "INCOMPLETE_CONTINUITY_NOT_PROVEN"
            current["continuity"] = "CONTINUITY_NOT_PROVEN"
            current = None
            last_anchor = None
        if stage in _REQUESTS:
            # An intervening NONE in HOLD does not *always* end the same PV
            # occasion.  Only a positive independent below-reserve SOC trace
            # plus exact stage/run/config provenance can link a retry.  The
            # merged container still states source freshness and causality
            # are NOT proven; there is no physical success attribution.
            if pending_pv_retry is not None:
                pend = pending_pv_retry
                pending_pv_retry = None
                hold = pend["hold"]
                previous = pend["last_request"]
                episode = pend["episode"]
                proof = (pv_retry_proofs or {}).get((hold["anchor_id"], anchor_id))
                has_barrier = any(
                    int(b["start_ms"]) < ts_ms and int(b["end_ms"]) > int(previous["ts_ms"])
                    for b in (history_barriers or [])
                )
                config_changed = any(
                    type(r.get("effective_from_ms")) is int
                    and int(previous["ts_ms"]) < r["effective_from_ms"] <= ts_ms
                    for r in config_rows
                )
                if (stage == "PV_PRIORITY_REQUESTED" and a.get("stage_from") == "NONE"
                        and proof is not None
                        and proof.get("status") == "VALID_SOC_BELOW_HISTORIC_RESERVE_OBSERVED"
                        and not has_barrier and not config_changed
                        and run is not None and run == episode["run_id"]
                        and (hold.get("graph_correlation") or {}).get("run_id") == run
                        and graph.get("status") == "CYCLE_RUN_OBSERVED"
                        and (hold.get("graph_correlation") or {}).get("status") == "CYCLE_RUN_OBSERVED"
                        and cfg_hash == episode["config_control_hash"]
                        and context["state"] == "ENABLED_MONITORING"
                        and isinstance(a.get("controller_cycle_id"), int)
                        and isinstance(hold.get("controller_cycle_id"), int)
                        and isinstance(previous.get("controller_cycle_id"), int)
                        and a["controller_cycle_id"] > hold["controller_cycle_id"] > previous["controller_cycle_id"]):
                    episode["end_ms"] = None
                    episode["end_anchor_id"] = None
                    episode["outcome"] = "OPEN_AT_RIGHT_BOUNDARY"
                    episode["closure_evidence"] = None
                    episode["continuity"] = "PV_RETRY_VALID_SOC_TRACE_SOURCE_FRESHNESS_NOT_PROVEN"
                    paused = {**pend["hold_source"], "phase_kind": "PV_HOLD_PAUSE",
                              "end_ms": ts_ms, "end_evidence": "NEXT_PV_STAGE_OBSERVED",
                              "continuity_evidence": dict(proof)}
                    episode["phases"].append(paused)
                    source["continuity"] = "PV_RETRY_VALID_SOC_TRACE_SOURCE_FRESHNESS_NOT_PROVEN"
                    episode["phases"].append({**source, "end_ms": None,
                                              "end_evidence": "NOT_EVALUABLE"})
                    current = episode
                    last_anchor = a
                    last_context_hash = cfg_hash
                    continue
            # The journal does not record run/entity directly; an ambiguous
            # Graph join may corroborate the request, never fabricate run ID.
            episode = {
                "episode_id": "care:" + anchor_id,
                "start_ms": ts_ms, "end_ms": None, "run_id": run,
                "entity_id": graph.get("entity_id"),
                "config_control_hash": cfg_hash,
                "classification": ("STAGE_AND_HISTORICAL_POLICY_OBSERVED" if run is not None
                                   else "JOURNAL_STAGE_ONLY_RUN_UNVERIFIED"),
                "continuity": "CONTINUITY_NOT_PROVEN",
                "outcome": "OPEN_AT_RIGHT_BOUNDARY",
                "closure_evidence": None,
                "phases": [{**source, "end_ms": None, "end_evidence": "NOT_EVALUABLE"}],
                "causal_care_energy": "NOT_EVALUABLE",
                "physical_success": "NOT_EVALUABLE",
            }
            episodes.append(episode)
            current = episode
            last_anchor = a
            last_context_hash = cfg_hash
        else:
            pending_pv_retry = None
            ancillary.append({**source, "reason": "TERMINAL_WITHOUT_PROVEN_PRECEDING_REQUEST"})

    return {
        "contract_version": 1, "window": {"start_ms": start_ms, "end_ms": end_ms},
        "contexts": context_segments, "episodes": episodes,
        "unverified_anchors": unverified, "ancillary_events": ancillary,
        "left_boundary": crossdb.get("left_boundary") or {"status": "UNKNOWN_HISTORY"},
        "journal_coverage": crossdb.get("journal_coverage", "UNKNOWN_HISTORY"),
        "graph_coverage": crossdb.get("graph_coverage", "UNKNOWN_HISTORY"),
        "truncated": bool(crossdb.get("truncated")),
        "explicit_history_barriers": [dict(b) for b in (history_barriers or [])],
        "no_episodes_proven": False,  # absent anchors + partial coverage != zero episodes
        "meta": {"read_only": True, "physical_effect_proven": False,
                 "causal_care_energy": "NOT_EVALUABLE",
                 "continuity_basis": "EXPLICIT_STAGE_CHAIN_OR_PV_RETRY_WITH_BOUNDED_SOC_TRACE",
                 "episode_count_is_complete": False},
    }


def query_care_episodes(journal_path: str, graph_path: str,
                        start_ms: int, end_ms: int, *, limit: int = 250,
                        timezone_name: str = "Europe/Berlin") -> Dict[str, Any]:
    """Bounded GET path; no migrations, schema writes or hardware access."""
    crossdb = query_care_crossdb(journal_path, graph_path, start_ms, end_ms, limit=limit)
    config_rows, config_coverage = _historical_config(graph_path, start_ms, end_ms)
    barriers = _history_barriers(graph_path, start_ms, end_ms)
    retry_proofs = _read_pv_retry_proofs(
        graph_path, list(crossdb.get("anchors") or []), config_rows, timezone_name,
    ) if config_coverage == "HISTORICAL_ROWS_PRESENT" and not crossdb.get("truncated") else {}
    try:
        result = assemble_care_episodes(crossdb, config_rows, start_ms, end_ms,
                                        timezone_name=timezone_name, history_barriers=barriers,
                                        pv_retry_proofs=retry_proofs)
    except ValueError as exc:
        raise CareCrossDbError(str(exc)) from exc
    result["historical_config_coverage"] = config_coverage
    if config_coverage == "BOUND_EXCEEDED":
        result["truncated"] = True
    return result
