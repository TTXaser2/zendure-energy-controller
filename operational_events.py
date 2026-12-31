# SPDX-License-Identifier: AGPL-3.0-or-later
"""Persistent, bounded operational event journal for the status UI.

Routine observation runs asynchronously outside the controller loop. Only
a confirmed Battery-Care emergency command-effect failure is written through
immediately using a short-timeout SQLite connection. Event state is diagnostic
and never participates in command authorization or suppression.
"""
from __future__ import annotations

import json
import math
import os
import sqlite3
import threading
import time
from contextlib import closing
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from measurement_db import resolve_measurement_db_path
from freshness import mqtt_current_diagnostic_evidence, standalone_http_telemetry, broker_required as needs_broker
from manufacturer_soc_status import diagnostic_view as manufacturer_soc_diagnostic_view
from battery_care_stage_events import observed_care_stage, stage_label
from battery_care_fullsoc_observation import FullSocObservationStore
from protection_execution import ProtectionIncidentSample
from protection_history_anchor import (ProtectionHistoryAnchor, ProtectionHistoryCoverage, ID as PROTECTION_HISTORY_ID,
    key_for as protection_history_key, original as protection_original,
    closure as protection_closure, MAX_ENTRIES as PROTECTION_HISTORY_MAX)


_SENTINEL = object()
_FLAP_EVENT_TYPES = {"mqtt", "zendure_telemetry", "command_effect", "measurement_logging"}
_FLAP_COMPACT_WINDOW_S = 30 * 60


class OperationalEventJournal:
    def __init__(self, config_getter, state, *, sma_energy_meter_client=None, shelly_sampler=None) -> None:
        self.config_getter = config_getter
        self.state = state
        self.sma_energy_meter_client = sma_energy_meter_client
        self.shelly_sampler = shelly_sampler
        self._stop = threading.Event()
        self._worker_lifecycle = threading.Lock()
        self._owner_finalizing = False
        self._thread: Optional[threading.Thread] = None
        self._previous: Dict[str, Any] = {}
        self._stable_candidates: Dict[str, Dict[str, Any]] = {}
        self._last_mqtt_recovery_window = None
        # Deliberately process-local: restart must re-confirm fresh distinct SOC
        # samples, while the incident itself remains persistent in SQLite.
        self._care_recovery_candidates: Dict[int, Dict[str, Any]] = {}
        self._protection_recovery_candidates: Dict[int, Dict[str, Any]] = {}
        self._protection_recovery_binding = None
        self._protection_anchor = None
        self._protection_anchor_connection = None
        self._protection_coverage = None
        self._protection_coverage_started = False
        self._protection_coverage_armed = False
        self._care_stage_candidate: Optional[Dict[str, Any]] = None
        self._care_stage_schema_ready = False
        # B01: read-only observation, using the journal's existing 2-s worker
        # and existing SQLite file. No new device polls or controller calls.
        self._full_soc_store = FullSocObservationStore()

    def path(self) -> str:
        cfg = self.config_getter()
        explicit = str(cfg.get("OPERATIONAL_EVENTS_DB_PATH", "") or "").strip()
        if explicit:
            return os.path.abspath(explicit)
        if os.environ.get("ZEC_INSTALLER_PREFLIGHT") == "1":
            return os.path.join(
                "/tmp", f"zec-installer-preflight-{os.getpid()}",
                "zec_operational_events.sqlite3",
            )
        base = resolve_measurement_db_path(cfg)
        return os.path.join(os.path.dirname(base), "zec_operational_events.sqlite3")

    def _connect(self, *, urgent: bool = False) -> sqlite3.Connection:
        path = self.path()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        conn = sqlite3.connect(path, timeout=0.2 if urgent else 1.0)
        try:
            conn.execute("PRAGMA journal_mode=WAL")
            # The rare confirmed emergency failure is written through with
            # FULL durability; routine polling remains NORMAL and asynchronous.
            conn.execute("PRAGMA synchronous=FULL" if urgent else "PRAGMA synchronous=NORMAL")
            conn.execute(
                """
              CREATE TABLE IF NOT EXISTS operational_events(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                event_type TEXT NOT NULL,
                severity TEXT NOT NULL,
                title TEXT NOT NULL,
                detail TEXT NOT NULL,
                started_at REAL NOT NULL,
                ended_at REAL,
                status TEXT NOT NULL,
                dedupe_key TEXT,
                detail_json TEXT,
                occurrence_count INTEGER NOT NULL DEFAULT 1
              )
            """
            )
            conn.execute("CREATE INDEX IF NOT EXISTS idx_operational_events_started ON operational_events(started_at DESC)")
            conn.commit()
            return conn
        except Exception:
            conn.close()
            raise

    def start(self) -> None:
        with self._worker_lifecycle:
            if self._owner_finalizing or (self._thread and self._thread.is_alive()):
                return
            self._stop.clear()
            self._thread = threading.Thread(target=self._run, name="zec-operational-events", daemon=True)
            self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        thread = self._thread
        if thread is not None and thread is not threading.current_thread():
            try:
                thread.join(timeout=3.0)
            except Exception:
                pass
            if not thread.is_alive():
                self._thread = None

    def _ensure_owner_protection_coverage(self) -> bool:
        """Only startup or existing worker (after startup), never control I/O."""
        if self._protection_coverage_armed:
            return not bool(self.state.protection_history_gap)
        try:
            owner_path = self.state.instance_owner_lock_path
            if self._protection_coverage is None:
                self._protection_coverage = ProtectionHistoryCoverage(owner_path)
            elif self._protection_coverage.path.parent != Path(owner_path).parent:
                raise ValueError("Protection owner path changed")
            clean = self._protection_coverage.begin(known_gap=self.state.protection_history_gap is True)
            self._protection_coverage_armed = True
            self.state.set_protection_history_gap(not clean)
            return clean
        except Exception:
            # Diagnostic persistence must never deny a safe protection action.
            self.state.set_protection_history_gap(True)
            return False

    def begin_owner_protection_coverage(self) -> bool:
        """Called by the main owner before starting the web worker/control loop."""
        self._protection_coverage_started = True
        return self._ensure_owner_protection_coverage()

    def finalize_owner_protection_history(self) -> bool:
        complete = self._drain_owner_protection_history()
        if not self._protection_coverage_started:
            return complete
        if not complete:
            self.state.set_protection_history_gap(True)
        # Never contend with the existing worker on a failed join.
        if self._thread is not None and self._thread.is_alive():
            return False
        if not self._protection_coverage_armed:
            self._ensure_owner_protection_coverage()
        if not complete or not self._protection_coverage_armed:
            return False
        # A previous uncertain session or a lost initial arm cannot be
        # declared complete just because this session drained its queue.
        if self.state.protection_history_gap is not True:
            try:
                self._protection_coverage.finish_clean_owner()
            except Exception:
                self.state.set_protection_history_gap(True)
                return False
        return True

    def _drain_owner_protection_history(self) -> bool:
        """Drain completed critical entries before the owner lock is released.

        Only after the control loop has exited. No current-sample evaluation,
        no recovery closure, no replay of a command. Stop the normal consumer
        first; a failed join or storage operation must not acknowledge entries.
        The monotonic budget is checked between I/O calls (not a hard fsync
        timeout). This is a graceful-shutdown improvement, not crash recovery.
        """
        with self._worker_lifecycle:
            self._owner_finalizing = True
        self.stop()
        setter = getattr(self.state, "set_protection_incident_persistence", None)
        pending = getattr(self.state, "pending_protection_incident_entries", None)
        if not callable(setter) or not callable(pending):
            return False
        try:
            if self._thread is not None and self._thread.is_alive():
                raise RuntimeError("Protection journal worker still running")
            if not pending():
                return not bool(getattr(self.state, "_protection_pending_overflow", False))
            deadline = time.monotonic() + 3.0
            expected_path = os.path.realpath(self.path())
            with closing(self._connect(urgent=True)) as conn:
                actual_path = next((r[2] for r in conn.execute("PRAGMA database_list") if r[1] == "main"), "")
                def check_path():
                    if (not actual_path or os.path.realpath(actual_path) != expected_path
                            or os.path.realpath(self.path()) != expected_path):
                        raise ValueError("Journal path changed during owner finalization")
                check_path()
                try:
                    self._sync_protection_anchor(conn)
                except Exception:
                    # Even a corrupted/unavailable private anchor must not
                    # suppress the independent ordinary journal observation.
                    # Bound this one pass and leave every item unacknowledged.
                    for entry in pending(limit=128):
                        if time.monotonic() >= deadline:
                            break
                        check_path()
                        self._record_protection_entry(conn, entry, use_anchor=False)
                    raise
                count = 0
                while True:
                    entries = pending()
                    if not entries:
                        break
                    for entry in entries:
                        if count >= 128 or time.monotonic() >= deadline:
                            raise TimeoutError("Protection finalization budget exhausted")
                        check_path()
                        self._record_protection_entry(conn, entry)
                        check_path()
                        self.state.acknowledge_protection_incident_entry(entry)
                        count += 1
            # Do not infer restored full history availability from this drain.
            if getattr(self.state, "_protection_pending_overflow", False):
                raise ValueError("Protection history overflow")
            return True
        except Exception:
            # Only after successful join: no second concurrent anchor writer.
            if self._thread is None or not self._thread.is_alive():
                try:
                    self._retain_pending_without_journal()
                except Exception:
                    pass
            setter("DEGRADED")
            return False

    def record_admin_action(self, action: str, detail: str, values: Optional[Dict[str, Any]] = None) -> None:
        """Persist one explicit administrative action outside the control loop."""
        try:
            conn = self._connect()
            try:
                self._add(
                    conn,
                    "admin_action",
                    "info",
                    str(action),
                    str(detail),
                    dedupe_key="",
                    open_event=False,
                    values=values or {},
                    dedupe_window_s=0.0,
                )
            finally:
                conn.close()
        except Exception:
            # The audit journal is diagnostic. An unavailable journal must not
            # make an otherwise authorized admin action unsafe or half-applied.
            return

    def _add(
        self,
        conn: sqlite3.Connection,
        event_type: str,
        severity: str,
        title: str,
        detail: str,
        *,
        dedupe_key: str = "",
        open_event: bool = False,
        values: Optional[Dict[str, Any]] = None,
        dedupe_window_s: float = 30.0,
    ) -> None:
        """Insert or safely merge a diagnostic event.

        A repeated open incident may reopen a recently resolved row. When that
        happens all semantic fields are updated together (title, severity,
        status and end time). This prevents the RC5 contradiction where a row
        titled "wieder aktuell" could later contain a new stale reason while
        still remaining resolved.
        """
        now = time.time()
        encoded_values = json.dumps(values or {}, ensure_ascii=False)
        if dedupe_key and dedupe_window_s > 0:
            recent = conn.execute(
                """
                SELECT id,started_at,status,occurrence_count
                FROM operational_events
                WHERE dedupe_key=?
                ORDER BY id DESC
                LIMIT 1
                """,
                (dedupe_key,),
            ).fetchone()
            if recent and now - float(recent[1]) < float(dedupe_window_s):
                if open_event:
                    reopened_started_at = now if str(recent[2]) != "open" else float(recent[1])
                    conn.execute(
                        """
                        UPDATE operational_events
                        SET event_type=?,severity=?,title=?,detail=?,started_at=?,ended_at=NULL,
                            status='open',detail_json=?,occurrence_count=?
                        WHERE id=?
                        """,
                        (
                            event_type,
                            severity,
                            title,
                            detail,
                            reopened_started_at,
                            encoded_values,
                            int(recent[3]) + 1,
                            recent[0],
                        ),
                    )
                else:
                    conn.execute(
                        """
                        UPDATE operational_events
                        SET event_type=?,severity=?,title=?,detail=?,ended_at=?,
                            status='resolved',detail_json=?,occurrence_count=?
                        WHERE id=?
                        """,
                        (
                            event_type,
                            severity,
                            title,
                            detail,
                            now,
                            encoded_values,
                            int(recent[3]) + 1,
                            recent[0],
                        ),
                    )
                conn.commit()
                return
        conn.execute(
            """
            INSERT INTO operational_events(
              event_type,severity,title,detail,started_at,ended_at,status,
              dedupe_key,detail_json
            ) VALUES(?,?,?,?,?,?,?,?,?)
            """,
            (
                event_type,
                severity,
                title,
                detail,
                now,
                None if open_event else now,
                "open" if open_event else "resolved",
                dedupe_key,
                encoded_values,
            ),
        )
        conn.commit()
        conn.execute(
            """
            DELETE FROM operational_events
            WHERE id IN (
              SELECT id FROM operational_events
              WHERE status='resolved'
              ORDER BY started_at DESC
              LIMIT -1 OFFSET 10000
            )
            """
        )
        conn.commit()

    def _resolve(self, conn: sqlite3.Connection, dedupe_key: str, title: str, detail: str, *, values=None) -> None:
        """Resolve every stale open row for one live incident key.

        Older releases could leave more than one row open across restarts and
        used inconsistent or empty dedupe keys. A verified healthy live state
        therefore closes the complete canonical event-type family as well as
        the current key, so history cannot masquerade as an active fault.
        """
        now = time.time()
        if values is not None:
            # Preserve the entry evidence when resolving a current incident.
            with conn:
                rows = conn.execute(
                    "SELECT id,detail_json FROM operational_events WHERE status='open' AND (dedupe_key=? OR event_type=?)",
                    (dedupe_key, dedupe_key),
                ).fetchall()
                for event_id, raw in rows:
                    try:
                        opened = json.loads(raw or "{}")
                    except (ValueError, TypeError):
                        opened = None  # legacy malformed evidence is not reconstructed
                    conn.execute(
                        "UPDATE operational_events SET ended_at=?,status='resolved',title=?,detail=?,detail_json=? WHERE id=?",
                        (now, title, detail, json.dumps({"opened": opened, "resolution": values}, ensure_ascii=False), event_id),
                    )
            return
        cursor = conn.execute(
            """
            UPDATE operational_events
            SET ended_at=?,status='resolved',title=?,detail=?
            WHERE status='open' AND (dedupe_key=? OR event_type=?)
            """,
            (now, title, detail, dedupe_key, dedupe_key),
        )
        if cursor.rowcount:
            conn.commit()

    def _transition(
        self,
        conn: sqlite3.Connection,
        key: str,
        value: Any,
        bad_values,
        title_bad: str,
        title_ok: str,
        detail_bad,
        *,
        detail_ok: str = "Zustand wieder normal.",
        severity: str = "warning",
        dedupe_window_s: float = _FLAP_COMPACT_WINDOW_S,
    ) -> None:
        old = self._previous.get(key, _SENTINEL)
        self._previous[key] = value
        if old is _SENTINEL:
            if value in bad_values:
                self._add(
                    conn, key, severity, title_bad, detail_bad(value),
                    dedupe_key=key, open_event=True, dedupe_window_s=dedupe_window_s,
                )
            else:
                self._resolve(conn, key, title_ok, detail_ok)
            return
        if old == value:
            return
        was_bad = old in bad_values
        is_bad = value in bad_values
        if is_bad and not was_bad:
            self._add(
                conn,
                key,
                severity,
                title_bad,
                detail_bad(value),
                dedupe_key=key,
                open_event=True,
                dedupe_window_s=dedupe_window_s,
            )
        elif is_bad and was_bad:
            # Different technical bad states belong to the same open incident.
            self._add(
                conn,
                key,
                severity,
                title_bad,
                detail_bad(value),
                dedupe_key=key,
                open_event=True,
                dedupe_window_s=dedupe_window_s,
            )
        elif was_bad and not is_bad:
            self._resolve(conn, key, title_ok, detail_ok)

    def _stable_incident(
        self,
        conn: sqlite3.Connection,
        key: str,
        is_bad: bool,
        *,
        title_bad: str,
        title_ok: str,
        detail_bad: str,
        detail_ok: str,
        severity: str = "warning",
        bad_stable_s: float = 6.0,
        ok_stable_s: float = 6.0,
        values=None,
    ) -> None:
        """Journal only a diagnosis state that remains stable for a short window.

        This observer-side debounce is diagnostic only.  It never feeds back into
        control, MQTT resync eligibility or command deduplication.
        """
        now = time.monotonic()
        stable_key = f"stable:{key}"
        old = self._previous.get(stable_key, _SENTINEL)
        if old is _SENTINEL:
            # A bad state already present when the observer starts must not be
            # silently treated as a healthy baseline.  Start a candidate from
            # an assumed healthy state and open it only after the same bounded
            # stability window.  A short startup flap therefore still creates
            # no event, while a persistent incident becomes visible and keeps
            # the journal/footer consistent with the current diagnosis.
            if bool(is_bad):
                self._previous[stable_key] = False
                self._stable_candidates[key] = {
                    "value": True,
                    "since": now,
                    "detail": detail_bad,
                    "before": values.get("before") if values is not None else None,
                }
            else:
                # Start from an assumed prior incident so a continuously healthy
                # live state can reconcile stale open rows after the same bounded
                # recovery window used during normal operation.
                self._previous[stable_key] = True
                self._stable_candidates[key] = {
                    "value": False,
                    "since": now,
                    "detail": detail_bad,
                    "before": values.get("before") if values is not None else None,
                }
            return
        if bool(old) == bool(is_bad):
            self._stable_candidates.pop(key, None)
            return
        candidate = self._stable_candidates.get(key)
        if not candidate or bool(candidate.get("value")) != bool(is_bad):
            self._stable_candidates[key] = {"value": bool(is_bad), "since": now, "detail": detail_bad,
                                            "before": values.get("before") if values is not None else None}
            return
        candidate["detail"] = detail_bad
        threshold = bad_stable_s if is_bad else ok_stable_s
        if now - float(candidate.get("since") if candidate.get("since") is not None else now) < threshold:
            return
        self._previous[stable_key] = bool(is_bad)
        self._stable_candidates.pop(key, None)
        evidence = ({"before": candidate.get("before"), "current": values.get("current")}
                    if values is not None else None)
        if is_bad:
            self._add(
                conn, key, severity, title_bad, str(candidate.get("detail") or detail_bad),
                dedupe_key=key, open_event=True, dedupe_window_s=_FLAP_COMPACT_WINDOW_S,
                values=evidence,
            )
        else:
            self._resolve(conn, key, title_ok, detail_ok, values=evidence)

    @staticmethod
    def _mqtt_recovery_context(s):
        """Bounded, sanitized diagnostic evidence; no raw IDs, topics or payloads."""
        r = s.get("zendure_mqtt_recovery")
        r = r if isinstance(r, dict) else {}
        def age(v):
            return v if type(v) in (int, float) and math.isfinite(v) and v >= 0 else None
        def source(v):
            return v if v in ("MQTT", "Lokale API", "MQTT + Lokale API") else "UNKNOWN"
        def groups(v):
            return [g for g in ("soc", "headunit_power") if g in str(v or "").split(",")]
        quality = s.get("zendure_command_readback_evidence")
        quality = quality.get("quality") if isinstance(quality, dict) else None
        if quality not in ("INCOMPLETE", "MIXED", "CONFLICT", "MQTT_COMPLETE", "HTTP_COMPLETE", "BOTH_COMPLETE_AGREE"):
            quality = "UNKNOWN"
        phase = r.get("phase")
        phase = phase if phase in ("NOT_CURRENT", "RECEIVING", "STABLE") else "UNKNOWN"
        counts = r.get("distinct_group_observations_min2")
        counts = counts if isinstance(counts, dict) else {}
        return {"phase": phase, "critical_age_s": age(r.get("critical_age_s")),
                "required_s": age(r.get("required_s")), "continuous_s": age(r.get("continuous_s")),
                "distinct_group_observations_min2": {g: counts.get(g) if type(counts.get(g)) is int and 0 <= counts[g] <= 2 else None
                                                    for g in ("soc", "headunit_power")},
                "missing_groups": groups(s.get("zendure_mqtt_missing_critical_groups")),
                "stale_groups": groups(s.get("zendure_mqtt_stale_critical_groups")),
                "soc": {"source": source(s.get("zendure_soc_source")), "age_s": age(s.get("last_soc_update_age_seconds")),
                        "valid": s.get("soc_valid") is True},
                "ac": {"source": source(s.get("zendure_ac_source")), "age_s": age(s.get("last_zendure_power_update_age_seconds")),
                       "valid": s.get("actual_zendure_power_valid") is True},
                "fallback_active": s.get("zendure_local_api_fallback_active") is True,
                "broker_connected": s.get("mqtt_connected") is True,
                "command_transport_valid": s.get("mqtt_command_path_valid") is True,
                "readback_quality": quality,
                "command_state_complete": s.get("zendure_command_state_complete") is True,
                "physical_effect_confirmed": s.get("command_effect_confirmed") is True}

    def _observe_mqtt_stable_recovery(self, conn, s, context):
        """One historic proof per continuous window, independent of incident resolution.

        Startup requires new live evidence too. The exact opaque token, not an
        epoch or a snapshot count, deduplicates even across journal-worker restart.
        """
        r = s.get("zendure_mqtt_recovery")
        if not isinstance(r, dict) or r.get("stable") is not True or r.get("diagnostic_only") is not True:
            return
        if context["phase"] != "STABLE" or mqtt_current_diagnostic_evidence(s) is not True:
            return
        token = r.get("window_id")
        if not isinstance(token, str) or len(token) != 32 or any(c not in "0123456789abcdef" for c in token):
            return
        if token == self._last_mqtt_recovery_window:
            return
        duration, required, critical_age = (context[k] for k in ("continuous_s", "required_s", "critical_age_s"))
        if (duration is None or required is None or required <= 0 or duration < required
                or critical_age is None or critical_age > required
                or any(v != 2 for v in context["distinct_group_observations_min2"].values())):
            return
        now = time.time()
        key = "zendure_mqtt_stable:" + token
        values = {"evidence_stage": "STABLE_RECOVERY", "diagnostic_only": True, "current": context}
        # A single SQL insertion with exact-key predicate, not time-based merging.
        # Existing incident rows and their 6-second debounce are untouched.
        with conn:
            conn.execute("""INSERT INTO operational_events(event_type,severity,title,detail,started_at,ended_at,status,dedupe_key,detail_json)
                SELECT 'zendure_mqtt_recovery','info','Zendure-MQTT: stabile Live-Datenversorgung bestätigt',?,?,?,?,?,?
                WHERE NOT EXISTS (SELECT 1 FROM operational_events WHERE dedupe_key=?)""",
                (f"Kritische MQTT-Gruppen mindestens {required:g} s durchgehend aktuell; mindestens zwei unabhängige Live-Beobachtungen je Gruppe. Kein Nachweis einer Command-Freigabe oder Gerätewirkung.",
                 now, now, "resolved", key, json.dumps(values, ensure_ascii=False), key))
            conn.execute("""DELETE FROM operational_events WHERE id IN (SELECT id FROM operational_events
                WHERE status='resolved' ORDER BY started_at DESC LIMIT -1 OFFSET 10000)""")
        self._last_mqtt_recovery_window = token

    @staticmethod
    def _public_resync_reason(reason: str) -> str:
        value = str(reason or "").strip().upper()
        labels = {
            "RESYNC_AFTER_RECONNECT": "nach Wiederherstellung der MQTT-Verbindung",
            "RESYNC_AFTER_LONG_STALE": "nach längerer Phase veralteter Telemetriedaten",
            "RESYNC_SUPPRESSED_COOLDOWN": "wegen laufender Cooldown-Zeit nicht erneut gesendet",
        }
        if value.startswith("RESYNC_AFTER_CONFIRMED_MISMATCH"):
            return "nach bestätigter Abweichung zwischen Sollwert und Gerätewirkung"
        return labels.get(value, str(reason or "Kommunikationsunsicherheit"))

    @staticmethod
    def _care_failure_key(failure_id: str) -> str:
        # New events use an identity-specific key. Older CP18/19 rows used
        # only the event type; they remain discoverable below.
        return "battery_care_emergency_failure:" + failure_id

    @classmethod
    def _care_find_failure(cls, conn: sqlite3.Connection, failure_id: str):
        """Return the durable event for *this* ID, including legacy CP18/19.

        JSON is parsed only for historical rows without an identity-specific
        key, avoiding a runtime dependency on SQLite's optional JSON1 module.
        """
        row = conn.execute(
            "SELECT id,status,detail_json FROM operational_events "
            "WHERE event_type='battery_care_emergency_failure' AND dedupe_key=? "
            "ORDER BY id DESC LIMIT 1", (cls._care_failure_key(failure_id),),
        ).fetchone()
        if row is not None:
            return row
        for historical in conn.execute(
            "SELECT id,status,detail_json FROM operational_events "
            "WHERE event_type='battery_care_emergency_failure' "
            "AND (dedupe_key='battery_care_emergency_failure' OR dedupe_key IS NULL OR dedupe_key='')"
        ):
            try:
                values = json.loads(historical[2] or '{}')
                if isinstance(values, dict) and values.get('failure_event_id') == failure_id:
                    return historical
            except (ValueError, TypeError, AttributeError):
                continue
        return None

    def persist_unresolved_command_write(self, incident_id: str, values: Dict[str, Any]) -> None:
        """Record an open command-uncertainty incident on transition only.

        Use the existing short-timeout, FULL-durability journal connection.
        No old receipt or timestamp can authorize a command after restart.
        The incident is never resolved by the routine journal observer.
        """
        key = "command_write_unresolved:" + incident_id
        encoded = json.dumps(values, ensure_ascii=False, allow_nan=False)
        conn = self._connect(urgent=True)
        try:
            with conn:
                conn.execute("BEGIN IMMEDIATE")
                row = conn.execute(
                    "SELECT id,status FROM operational_events WHERE event_type=? AND dedupe_key=?",
                    ("command_write_unresolved", key)).fetchone()
                if row is None:
                    conn.execute("""INSERT INTO operational_events
                        (event_type,severity,title,detail,started_at,status,dedupe_key,detail_json,occurrence_count)
                        VALUES(?,?,?,?,?,'open',?,?,?)""",
                        ("command_write_unresolved", "error", "Gerätekommando ungeklärt",
                         "Aktive Steuerung nicht verfügbar; sichere Klärung erforderlich.",
                         time.time(), key, encoded, values["count"]))
                elif row[1] == "open":
                    conn.execute("UPDATE operational_events SET detail_json=?,occurrence_count=? WHERE id=?",
                                 (encoded, values["count"], row[0]))
                else:
                    raise ValueError("Unresolved incident ID was already closed")
        finally:
            conn.close()

    def http_stop_incident(self, device: str, pending: Optional[bool] = None) -> bool:
        """Only alarm state survives restart. A report counter is never restored."""
        import hashlib
        key = "http_stop:" + hashlib.sha256(device.encode()).hexdigest()
        if pending is None and not Path(self.path()).exists():
            return False
        conn = self._connect(urgent=True)
        try:
            with conn:
                existing = conn.execute(
                    "SELECT 1 FROM operational_events WHERE event_type='http_stop' "
                    "AND dedupe_key=? AND status='open' LIMIT 1", (key,)).fetchone()
                if pending is None or bool(existing) == pending:
                    return bool(existing)
                if pending:
                    conn.execute("""INSERT INTO operational_events
                        (event_type,severity,title,detail,started_at,status,dedupe_key,detail_json)
                        VALUES('http_stop','error','Stopp nicht bestätigt',
                        'Messfolge unterbrochen. Speicher und tatsächliche Leistung prüfen.',?,'open',?,'{}')""",
                        (time.time(), key))
                else:
                    conn.execute("""UPDATE operational_events SET status='resolved',ended_at=?,
                        detail='Neue Messfolge zeigt beide Limits und Leistung bei null. Keine Gerätequittung.'
                        WHERE event_type='http_stop' AND dedupe_key=? AND status='open'""", (time.time(), key))
                return pending
        finally:
            conn.close()

    def resolve_auto_incident(self, incident_id, retire):
        """End only this live alarm. Keep original receipts and all other history."""
        conn = self._connect(urgent=True)
        try:
            with conn:
                conn.execute("BEGIN IMMEDIATE")
                key = "command_write_unresolved:" + incident_id
                rows = conn.execute("SELECT dedupe_key FROM operational_events "
                                    "WHERE event_type='command_write_unresolved' AND status='open'").fetchall()
                if len(rows) != 1 or rows[0][0] != key:
                    raise ValueError("Incident changed")
                retire()
                conn.execute("""UPDATE operational_events SET status='resolved',ended_at=?,
                    detail='Stillstand mehrfach gemessen. AUTO bewertet neu. Frühere Wirkung ungeklärt.'
                    WHERE event_type='command_write_unresolved' AND dedupe_key=? AND status='open'""",
                    (time.time(), key))
        finally:
            conn.close()

    def record_command_reset(self, key, *, complete=False):
        """Open a crash fence before moving any markers. Never rewrite original evidence."""
        conn = self._connect(urgent=True)
        try:
            with conn:
                conn.execute("BEGIN IMMEDIATE")
                now = time.time()
                if not complete:
                    conn.execute("""INSERT INTO operational_events
                        (event_type,severity,title,detail,started_at,status,dedupe_key,detail_json)
                        VALUES('command_write_unresolved','warning','Lokaler Reset begonnen',
                        'Vorgang bis zum Abschluss gesperrt.',?,'open',?,'{}')""", (now, key))
                else:
                    if not conn.execute("SELECT id FROM operational_events WHERE dedupe_key=? AND status='open'",
                                        (key,)).fetchone():
                        raise RuntimeError("Missing reset transaction")
                    conn.execute("""UPDATE operational_events SET status='resolved',ended_at=?,
                        detail='Lokal durch Benutzer zurückgesetzt. Frühere Gerätewirkung bleibt ungeklärt.'
                        WHERE event_type='command_write_unresolved' AND status='open'""", (now,))
                    conn.execute("""UPDATE operational_events SET event_type='command_reset',
                        title='Lokale Befehlshistorie zurückgesetzt' WHERE dedupe_key=?""", (key,))
        finally:
            conn.close()

    def load_unresolved_command_history(self) -> tuple[Optional[Dict[str, Any]], Optional[str]]:
        """Startup-only, streaming history read; private binding separate from view.

        All open incidents must agree on one valid binding before a historical
        safety-zero path may even consider current device evidence.
        """
        path = Path(self.path())
        try:
            path.stat()
        except FileNotFoundError:
            return None, None
        conn = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=0.2)
        try:
            if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='operational_events'").fetchone():
                return None, None
            newest = None
            count = 0
            binding = None
            consistent = True
            for row in conn.execute("""SELECT id,started_at,detail_json FROM operational_events
                WHERE event_type=? AND status='open' ORDER BY id DESC""", ("command_write_unresolved",)):
                values = json.loads(row[2] or '{}')
                if not isinstance(values, dict):
                    raise ValueError("Invalid incident history")
                candidate = values.get("binding_sha256")
                valid = (isinstance(candidate, str) and len(candidate) == 64
                         and all(c in "0123456789abcdef" for c in candidate)
                         and values.get("multiple_bindings") is False)
                if not valid or (count and candidate != binding):
                    consistent = False
                if newest is None:
                    newest = row[:2]
                    binding = candidate if valid else None
                count += 1
            if newest is None:
                return None, None
            # No old receipt, source timestamp or intent is restored.
            return ({"state": "OPEN_HISTORY", "journal_id": newest[0],
                     "started_at": newest[1], "open_incidents": count,
                     "historical_only": True, "requires_current_qualification": True,
                     "binding_consistent": consistent}, binding if consistent else None)
        finally:
            conn.close()

    def _owner_protection_anchor(self):
        # Only the actual owner supplies its absolute lock path. Read-only and
        # legacy isolated fixtures never create a second runtime writer.
        owner_path = getattr(self.state, "instance_owner_lock_path", "")
        if not owner_path:
            return None
        if self._protection_anchor is None:
            self._protection_anchor = ProtectionHistoryAnchor(owner_path)
        elif self._protection_anchor.path.parent != Path(owner_path).parent:
            raise ValueError("Protection owner path changed")
        return self._protection_anchor

    @staticmethod
    def _original_protection_values(sample):
        return {"device_binding_sha256": sample.device_binding,
                "incident_reserve_soc": sample.reserve_soc,
                "first_observed_epoch": sample.observed_epoch,
                "initial_soc": sample.soc,
                "initial_config_control_hash": sample.config_control_hash,
                "initial_disposition": sample.disposition,
                "initial_reason": sample.reason}

    @staticmethod
    def _insert_protection_entry(conn, original_values):
        # Only durable original observations, never a reconstructed live sample.
        values = dict(original_values)
        reserve = values["incident_reserve_soc"]
        key = protection_history_key(values)
        values.update(last_config_control_hash=values["initial_config_control_hash"],
                      last_disposition=values["initial_disposition"],
                      last_reason=values["initial_reason"],
                      last_transition_epoch=values["first_observed_epoch"],
                      min_observed_soc=values["initial_soc"],
                      time_basis="wall_history_not_continuous_omission_duration",
                      command_authority_confirmed=False)
        event_type = "protection_care_goal_unfulfilled"
        with conn:
            conn.execute("""INSERT INTO operational_events
                (event_type,severity,title,detail,started_at,status,dedupe_key,detail_json)
                SELECT ?,?,?,?,?, 'open',?,? WHERE NOT EXISTS (
                  SELECT 1 FROM operational_events WHERE event_type=? AND dedupe_key=? AND status='open')""",
                (event_type, "error", "Battery Care: Schutzbedarf nicht erfüllt",
                 f"Ursprüngliche Schutzreserve {reserve} % noch nicht erreicht. Ausführbarkeit und Gerätewirkung separat prüfen.",
                 values["first_observed_epoch"], key, json.dumps(values, allow_nan=False), event_type, key))

    @staticmethod
    def _attach_protection_identity(conn, row_id, values, anchored):
        if values.get(PROTECTION_HISTORY_ID) == anchored[PROTECTION_HISTORY_ID]:
            return
        values = dict(values, **{PROTECTION_HISTORY_ID: anchored[PROTECTION_HISTORY_ID]})
        with conn:
            conn.execute("UPDATE operational_events SET detail_json=? WHERE id=? AND status='open'",
                         (json.dumps(values, allow_nan=False), row_id))

    def _sync_protection_anchor(self, conn):
        """Reconcile only original open entries once per journal connection.

        The private anchor is written before acknowledgments. Never import
        process-local SOC evidence or infer a new recovery from old records.
        An exact already-resolved SQL episode may finish interrupted retirement.
        """
        anchor = self._owner_protection_anchor()
        if anchor is None or self._protection_anchor_connection is conn:
            return
        anchor.load()
        self._protection_recovery_candidates.clear()
        self._protection_recovery_binding = None
        event_type = "protection_care_goal_unfulfilled"
        rows = conn.execute("""SELECT id,dedupe_key,detail_json FROM operational_events
            WHERE event_type=? AND status='open' LIMIT ?""",
            (event_type, PROTECTION_HISTORY_MAX + 1)).fetchall()
        if len(rows) > PROTECTION_HISTORY_MAX:
            raise ValueError("Protection history capacity exhausted")
        seen = set()
        for row_id, key, encoded in rows:
            values = json.loads(encoded or "{}")
            if key != protection_history_key(values) or key in seen:
                raise ValueError("Conflicting protection journal history")
            closed = anchor.closed_records()
            identity = values.get(PROTECTION_HISTORY_ID)
            if identity in closed:
                # A return to a previous DB may expose its pre-closure row.
                # Only the exact incident receives its historic closure. Never
                # insert a missing closed row (no retention revival).
                prior = closed[identity]
                if protection_original(prior) != protection_original(values):
                    raise ValueError("Conflicting historical protection closure")
                values.update(protection_closure(prior))
                self._close_protection_row(conn, row_id, values)
                continue
            if identity is None and any(protection_original(v) == protection_original(values)
                                        for v in closed.values()):
                raise ValueError("Legacy protection row lacks exact closure identity")
            seen.add(key)
            anchored = anchor.ensure(values)
            self._attach_protection_identity(conn, row_id, values, anchored)
        for key, values in anchor.records().items():
            if key in seen:
                continue
            # A crash after SQL closure but before removing the anchor must
            # not recreate the exact already resolved incident in this DB.
            closed = conn.execute("""SELECT detail_json FROM operational_events
                WHERE event_type=? AND dedupe_key=? AND status='resolved'
                  AND instr(detail_json,?)>0 LIMIT 2""",
                (event_type, key, values[PROTECTION_HISTORY_ID])).fetchall()
            if closed:
                if len(closed) != 1:
                    raise ValueError("Ambiguous protection closure")
                resolved = json.loads(closed[0][0])
                if (resolved.get(PROTECTION_HISTORY_ID) != values[PROTECTION_HISTORY_ID]
                        or protection_original(resolved) != protection_original(values)):
                    raise ValueError("Invalid protection closure evidence")
                protection_closure(resolved)
                anchor.retire(resolved)
            else:
                self._insert_protection_entry(conn, values)
        self._protection_anchor_connection = conn

    def _record_protection_entry(self, conn, sample: ProtectionIncidentSample, *, use_anchor=True):
        """Retain completed-cycle evidence, without advancing recovery."""
        if not sample.unfulfilled_critical or sample.reserve_soc is None:
            return
        values = self._original_protection_values(sample)
        key = protection_history_key(values)
        existing = conn.execute("""SELECT id,detail_json FROM operational_events
            WHERE event_type=? AND dedupe_key=? AND status='open' LIMIT 2""",
            ("protection_care_goal_unfulfilled", key)).fetchall()
        if len(existing) > 1:
            raise ValueError("Duplicate open protection incident")
        if existing:
            row_id, encoded = existing[0]
            values = json.loads(encoded or "{}")
            if protection_history_key(values) != key:
                raise ValueError("Invalid existing protection incident")
        try:
            anchor = self._owner_protection_anchor() if use_anchor else None
            if anchor is not None:
                anchored = anchor.ensure(values, allow_existing=not existing)
                if existing:
                    self._attach_protection_identity(conn, row_id, values, anchored)
                else:
                    values = anchored
        except Exception:
            # Keep the independent ordinary journal evidence even if the
            # continuity anchor is broken. Caller must not acknowledge.
            if not existing:
                self._insert_protection_entry(conn, values)
            raise
        if not existing:
            self._insert_protection_entry(conn, values)

    def _retain_pending_without_journal(self):
        """Best effort during DB outage, never acknowledge the queue here."""
        anchor = self._owner_protection_anchor()
        if anchor is not None:
            for entry in self.state.pending_protection_incident_entries(limit=128):
                if entry.unfulfilled_critical and entry.reserve_soc is not None:
                    anchor.ensure(self._original_protection_values(entry), allow_existing=True)

    @staticmethod
    def _close_protection_row(conn, row_id, values):
        reserve = values["incident_reserve_soc"]
        with conn:
            conn.execute("""UPDATE operational_events SET status='resolved',ended_at=?,title=?,detail=?,detail_json=?
                WHERE id=? AND status='open'""",
                (values["resolved_epoch"], "Battery Care: ursprüngliche Schutzreserve erreicht",
                 f"Schutzreserve {reserve} % mit unterschiedlichen aktuellen SOC-Beobachtungen bestätigt. Keine Aussage über die Command-Recovery.",
                 json.dumps(values, allow_nan=False), row_id))

    def _observe_protection_omission(self, conn, sample: Optional[ProtectionIncidentSample]):
        """Independent physical-goal history, even if no command was issued.

        Only the existing asynchronous journal worker calls this method. The
        original reserve and physical device binding are immutable. Repeated
        snapshots perform no writes. A closure says the original SOC goal was
        observed, not that ZEC restored command authority or caused charging.
        """
        candidates = self._protection_recovery_candidates
        if sample is None:
            candidates.clear()
            self._protection_recovery_binding = None
            return
        binding = sample.device_binding
        if self._protection_recovery_binding != binding:
            candidates.clear()
            self._protection_recovery_binding = binding
        event_type = "protection_care_goal_unfulfilled"
        prefix = "protection_care_goal:" + binding + ":"
        self._record_protection_entry(conn, sample)
        # At most 101 distinct reserve keys per physical device under this
        # writer contract. Stream rows; don't load other device histories.
        active_ids = set()
        rows = conn.execute("""SELECT id,detail_json FROM operational_events
                WHERE event_type=? AND status='open' AND dedupe_key LIKE ? ORDER BY id LIMIT 102""",
                (event_type, prefix + "%")).fetchall()
        if len(rows) > 101:
            raise ValueError("Protection incident inventory exceeds device bound")
        for row_id, encoded in rows:
            active_ids.add(row_id)
            values = json.loads(encoded or "{}")
            reserve = values.get("incident_reserve_soc") if isinstance(values, dict) else None
            if (not isinstance(values, dict) or values.get("device_binding_sha256") != binding
                    or type(reserve) is not int or not 0 <= reserve <= 100):
                # Malformed open history is not proof of recovery.
                raise ValueError("Invalid protection incident history")
            changed = False
            if sample.soc < values["min_observed_soc"]:
                values["min_observed_soc"] = sample.soc
                changed = True
            if (sample.disposition, sample.reason, sample.config_control_hash) != (values["last_disposition"], values["last_reason"], values["last_config_control_hash"]):
                values.update(last_disposition=sample.disposition, last_reason=sample.reason,
                              last_transition_epoch=sample.observed_epoch, last_config_control_hash=sample.config_control_hash)
                changed = True
            if sample.soc < reserve:
                candidates.pop(row_id, None)
            else:
                # Actual receipt span (not observer wall time), two different
                # observations from a stable admitted source context. Gap or
                # context change restarts the proof; no candidates from disk.
                c = candidates.get(row_id)
                stamp = sample.receipt_monotonic
                if (c is None or c["context"] != sample.source_context
                        or stamp < c["last"] or stamp - c["last"] > sample.max_age_s):
                    c = {"context": sample.source_context, "first": stamp, "last": stamp, "count": 1}
                    candidates[row_id] = c
                elif stamp > c["last"]:
                    c["last"] = stamp
                    c["count"] += 1
                if c["count"] >= 2 and c["last"] - c["first"] >= 3.0:
                    values.update(recovery_soc=sample.soc, recovery_reserve_soc=reserve,
                                  recovery_observation_count=c["count"],
                                  recovery_receipt_span_s=c["last"] - c["first"],
                                  resolved_epoch=sample.observed_epoch,
                                  wall_clock_order_valid=sample.observed_epoch >= values["first_observed_epoch"],
                                  recovery_kind="ORIGINAL_SOC_GOAL_OBSERVED")
                    self._close_protection_row(conn, row_id, values)
                    anchor = self._owner_protection_anchor()
                    if anchor is not None:
                        anchor.retire(values)
                    candidates.pop(row_id, None)
                    continue
            if changed:
                with conn:
                    conn.execute("UPDATE operational_events SET detail_json=? WHERE id=? AND status='open'",
                                 (json.dumps(values, allow_nan=False), row_id))
        for row_id in tuple(candidates):
            if row_id not in active_ids:
                candidates.pop(row_id, None)

    def _observe_protection_worker(self, conn):
        """Separate best-effort journal consumer, no controller-loop DB I/O."""
        setter = getattr(self.state, "set_protection_incident_persistence", None)
        if not callable(setter):
            return
        try:
            actual_db = next((r[2] for r in conn.execute("PRAGMA database_list") if r[1] == "main"), "")
            def check_path():
                if not actual_db or os.path.realpath(actual_db) != os.path.realpath(self.path()):
                    raise ValueError("Journal path changed")
            check_path()
            try:
                self._sync_protection_anchor(conn)
            except Exception:
                # Preserve new evidence in the ordinary journal independently
                # of a damaged anchor. No acknowledgment or recovery closure.
                for entry in self.state.pending_protection_incident_entries():
                    check_path()
                    self._record_protection_entry(conn, entry, use_anchor=False)
                raise
            for entry in self.state.pending_protection_incident_entries():
                check_path()
                self._record_protection_entry(conn, entry)
                check_path()
                self.state.acknowledge_protection_incident_entry(entry)
            sample = self.state.read_protection_incident_sample(self.config_getter())
            if sample is None:
                conn.execute("SELECT id FROM operational_events LIMIT 1").fetchone()
            check_path()
            self._observe_protection_omission(conn, sample)
            check_path()
        except Exception:
            self._protection_anchor_connection = None
            self._protection_recovery_candidates.clear()
            try:
                conn.rollback()
            except sqlite3.Error:
                pass
            try:
                self._retain_pending_without_journal()
            except Exception:
                pass
            setter("DEGRADED")
        else:
            setter("AVAILABLE")

    def persist_confirmed_emergency_failure(self, snapshot: Dict[str, Any]) -> bool:
        """Durably write one independently confirmed emergency failure ID.

        A second emergency episode remains independent of any older open
        incident; neither ACK nor a mere publish authorizes writing. The
        routine event observer still owns SOC-based recovery for every ID.
        """
        if snapshot.get("care_emergency_failure_confirmed") is not True:
            return False
        failure_id = str(snapshot.get("care_emergency_failure_event_id") or "").strip()
        reserve = snapshot.get("care_emergency_incident_reserve_soc")
        if (not failure_id or len(failure_id) > 160 or type(reserve) is not int
                or not 0 <= reserve <= 100):
            return False
        conn = self._connect(urgent=True)
        try:
            self._observe_battery_care_incident(conn, snapshot)
            row = self._care_find_failure(conn, failure_id)
            if row is None:
                return False
            try:
                values = json.loads(row[2] or '{}')
                # A reused failure ID with a different reserve is a conflict,
                # never evidence that this new episode was persisted.
                return (isinstance(values, dict)
                        and values.get('failure_event_id') == failure_id
                        and type(values.get('incident_reserve_soc')) is int
                        and values['incident_reserve_soc'] == reserve)
            except (ValueError, TypeError, AttributeError):
                return False
        finally:
            conn.close()

    def _observe_battery_care_incident(self, conn: sqlite3.Connection, snapshot: Dict[str, Any]) -> None:
        """Serialize confirmed-failure insertion across urgent/background writers."""
        if snapshot.get("care_emergency_failure_confirmed") is True:
            with conn:
                conn.execute("BEGIN IMMEDIATE")
                self._observe_battery_care_incident_inner(conn, snapshot)
        else:
            self._observe_battery_care_incident_inner(conn, snapshot)

    def _observe_battery_care_incident_inner(self, conn: sqlite3.Connection, snapshot: Dict[str, Any]) -> None:
        """Independently persist and recover *each* open emergency incident.

        Every row retains its own immutable incident reserve, event ID and
        separate process-local distinct-SOC candidate. One incident can close
        while another remains open at a higher reserve. Restart never carries
        tentative candidate samples to the new observer process.
        """
        event_type = "battery_care_emergency_failure"
        failed = snapshot.get("care_emergency_failure_confirmed") is True
        soc = snapshot.get("care_soc_percent")
        valid_soc = (isinstance(soc, (int, float)) and not isinstance(soc, bool)
                     and math.isfinite(float(soc)) and 0 <= soc <= 100)
        soc_fresh = snapshot.get("care_soc_fresh") is True
        sample_id = str(snapshot.get("care_soc_sample_id") or "").strip()

        if failed:
            failure_id = str(snapshot.get("care_emergency_failure_event_id") or "").strip()
            reserve = snapshot.get("care_emergency_incident_reserve_soc")
            if (failure_id and len(failure_id) <= 160 and type(reserve) is int
                    and 0 <= reserve <= 100 and self._care_find_failure(conn, failure_id) is None):
                reason = str(snapshot.get("care_emergency_failure_reason") or "Ladeanforderung ohne bestätigte Wirkung")[:400]
                values = {
                    "episode_id": str(snapshot.get("care_episode_id") or "")[:100],
                    "failure_event_id": failure_id,
                    "incident_reserve_soc": reserve,
                    "initial_failure_reason": reason,
                    "first_failure_epoch": time.time(),
                    "min_observed_soc": float(soc) if valid_soc and soc_fresh else None,
                    "charging_restored": False,
                    "recovery_observation_count": 0,
                }
                # Identity-based dedupe key, not the shared event family. Do
                # not coalesce/reopen another episode, resolved or still open.
                self._add(
                    conn, event_type, "error", "Battery Care: Notladung nicht erfolgreich",
                    f"Notladeanforderung nicht wirksam; Schutzreserve {reserve} % noch nicht wiederhergestellt. " + reason,
                    dedupe_key=self._care_failure_key(failure_id), open_event=True,
                    values=values, dedupe_window_s=0.0,
                )

        rows = conn.execute(
            "SELECT id,detail_json FROM operational_events "
            "WHERE event_type=? AND status='open' ORDER BY id", (event_type,),
        ).fetchall()
        active_ids = {int(row[0]) for row in rows}
        for row_id in list(self._care_recovery_candidates):
            if row_id not in active_ids:
                self._care_recovery_candidates.pop(row_id, None)

        for raw_id, encoded in rows:
            row_id = int(raw_id)
            try:
                values = json.loads(encoded or "{}")
                if not isinstance(values, dict):
                    values = {}
            except (ValueError, TypeError):
                values = {}
            reserve = values.get("incident_reserve_soc")
            if type(reserve) is not int or not 0 <= reserve <= 100:
                self._care_recovery_candidates.pop(row_id, None)
                continue
            modified = False
            if valid_soc and soc_fresh:
                minimum = values.get("min_observed_soc")
                if minimum is None or float(soc) < float(minimum):
                    values["min_observed_soc"] = float(soc)
                    modified = True
            if snapshot.get("care_physical_charge_confirmed") is True and not values.get("charging_restored"):
                values["charging_restored"] = True
                values["charging_restored_epoch"] = time.time()
                modified = True

            if not (valid_soc and soc_fresh and sample_id and float(soc) >= reserve):
                self._care_recovery_candidates.pop(row_id, None)
                if modified:
                    label = (f"Ladung wiederhergestellt – Schutzreserve {reserve} % noch nicht erreicht."
                             if values.get("charging_restored") else
                             f"Schutzreserve {reserve} % noch nicht wiederhergestellt.")
                    conn.execute(
                        "UPDATE operational_events SET detail=?,detail_json=? WHERE id=? AND status='open'",
                        (label, json.dumps(values, ensure_ascii=False), row_id),
                    )
                    conn.commit()
                continue

            now = time.monotonic()
            c = self._care_recovery_candidates.get(row_id)
            if c is None or now < c.get("started_mono", now):
                c = {"started_mono": now, "count": 0, "last_id": None}
                self._care_recovery_candidates[row_id] = c
            if sample_id != c.get("last_id"):
                c["count"] += 1
                c["last_id"] = sample_id
            if c["count"] >= 2 and now - c["started_mono"] >= 3.0:
                values["recovery_observation_count"] = c["count"]
                values["recovery_reserve_soc"] = reserve
                values["recovery_soc"] = float(soc)
                values["resolved_epoch"] = time.time()
                conn.execute(
                    """UPDATE operational_events SET ended_at=?,status='resolved',
                           title=?,detail=?,detail_json=? WHERE id=? AND status='open'""",
                    (time.time(), "Battery Care: Schutzreserve wiederhergestellt",
                     f"Schutzreserve {reserve} % mit unabhängigen frischen SOC-Proben bestätigt.",
                     json.dumps(values, ensure_ascii=False), row_id),
                )
                conn.commit()
                self._care_recovery_candidates.pop(row_id, None)
            elif modified:
                conn.execute(
                    "UPDATE operational_events SET detail_json=? WHERE id=? AND status='open'",
                    (json.dumps(values, ensure_ascii=False), row_id),
                )
                conn.commit()

    def _observe_battery_care_stage(self, conn: sqlite3.Connection, snapshot: Dict[str, Any]) -> None:
        """Persist confirmed *dispatch/policy* transitions, never inferred effect.

        Two different completed controller cycles must agree. SQLite's stable
        cursor suppresses duplicate entry markers after journal/process restart.
        The transition row and cursor advance in one short transaction; a DB
        failure does not advance the process-local confirmation candidate.
        """
        stage = observed_care_stage(snapshot)
        if stage is None:
            return
        cycle = int(snapshot["loop_counter"])
        floor_raw = snapshot.get("care_effective_discharge_floor_soc") if snapshot.get("care_policy_valid") is True else None
        floor = (float(floor_raw) if isinstance(floor_raw, (int, float))
                 and not isinstance(floor_raw, bool) and math.isfinite(float(floor_raw))
                 and 0 <= float(floor_raw) <= 100 else None)
        candidate = self._care_stage_candidate
        if candidate is None or candidate["stage"] != stage or candidate["floor"] != floor:
            self._care_stage_candidate = {"stage": stage, "floor": floor, "cycle": cycle, "count": 1}
            return
        if cycle == candidate["cycle"]:
            return  # polling same control cycle is NOT independent evidence
        if cycle < candidate["cycle"]:
            self._care_stage_candidate = {"stage": stage, "floor": floor, "cycle": cycle, "count": 1}
            return
        candidate["cycle"] = cycle
        candidate["count"] += 1
        if candidate["count"] < 2:
            return
        if not self._care_stage_schema_ready:
            conn.execute("""CREATE TABLE IF NOT EXISTS battery_care_stage_cursor (
                            id INTEGER PRIMARY KEY CHECK(id=1), stage TEXT NOT NULL,
                            last_event_id INTEGER, changed_at REAL NOT NULL,
                            floor_soc REAL)""")
            conn.commit()
            self._care_stage_schema_ready = True
        with conn:
            conn.execute("BEGIN IMMEDIATE")
            stored = conn.execute("SELECT stage,floor_soc FROM battery_care_stage_cursor WHERE id=1").fetchone()
            before = str(stored[0]) if stored else "NONE"
            previous_floor = float(stored[1]) if stored and stored[1] is not None else None
            if (before == stage and previous_floor == floor) or (stored is None and stage in ("NONE", "STOP_HOLD")):
                return
            # Only record real policy/dispatch changes, not a generic STOP
            # that occurred before Battery Care had ever been active.
            values = {
                "stage_from": before, "stage_to": stage,
                "floor_from_soc": previous_floor, "floor_to_soc": floor,
                "controller_cycle_id": cycle,
                "observed_mode": str(snapshot.get("current_mode") or "")[:50],
                "requested_power_w": (int(snapshot["care_dispatched_target_w"])
                                      if stage.endswith("REQUESTED") else 0),
                "policy_floor_soc": (float(snapshot["care_effective_discharge_floor_soc"])
                                     if snapshot.get("care_policy_valid") is True and
                                     isinstance(snapshot.get("care_effective_discharge_floor_soc"), (int, float))
                                     and not isinstance(snapshot.get("care_effective_discharge_floor_soc"), bool)
                                     else None),
                "source": "distinct_completed_controller_cycles",
                "physical_effect_confirmed": False,
            }
            now = time.time()
            title = "Battery Care: Stufenwechsel"
            detail = (f"Wirksame Policy-Untergrenze {previous_floor:g} → {floor:g} % (keine Hardwarebestätigung)"
                      if before == stage and floor is not None and previous_floor is not None else
                      f"{stage_label(before)} → {stage_label(stage)} (Regleranforderung, nicht Gerätewirkung)")
            cur = conn.execute("""INSERT INTO operational_events (
                              event_type,severity,title,detail,started_at,ended_at,status,dedupe_key,detail_json)
                              VALUES (?,?,?,?,?,?,?,?,?)""",
                              ("battery_care_stage_transition", "info", title, detail,
                               now, now, "resolved", "", json.dumps(values, ensure_ascii=False)))
            conn.execute("""INSERT INTO battery_care_stage_cursor(id,stage,last_event_id,changed_at,floor_soc)
                            VALUES(1,?,?,?,?) ON CONFLICT(id) DO UPDATE SET
                            stage=excluded.stage,last_event_id=excluded.last_event_id,
                            changed_at=excluded.changed_at,floor_soc=excluded.floor_soc""",
                         (stage, int(cur.lastrowid), now, floor))

    def _observe_care_reserve_reached(self, conn: sqlite3.Connection, s: Dict[str, Any]) -> None:
        """Journal one natural Care-reserve episode, not every controller poll.

        This is deliberately diagnostic and runs on the background observer.
        Request (0 W target) and independent neutral confirmation are distinct.
        SQLite cursor makes dedupe survive web worker restarts. No commands.
        """
        soc = s.get("battery_soc")
        floor = s.get("care_effective_discharge_floor_soc")
        valid = (s.get("care_policy_valid") is True
                 and type(soc) in (int, float) and type(floor) in (int, float)
                 and math.isfinite(soc) and math.isfinite(floor)
                 and float(soc) <= float(floor)
                 and str(s.get("current_mode") or "") != "SAFE_STATE"
                 and int(s.get("command_desired_signed_target_w") or 0) == 0
                 and (str(s.get("target_power_limit_reason") or "") == "BATTERY_CARE_RESERVE"
                      or "BATTERY_CARE_RESERVE" in (s.get("active_limiters") or [])))
        conn.execute("""CREATE TABLE IF NOT EXISTS battery_care_reserve_cursor (
                     id INTEGER PRIMARY KEY CHECK(id=1), active INTEGER NOT NULL,
                     event_id INTEGER, confirmed INTEGER NOT NULL DEFAULT 0,
                     last_cycle INTEGER NOT NULL DEFAULT 0)""")
        cursor = conn.execute("SELECT active,event_id,confirmed,last_cycle FROM battery_care_reserve_cursor WHERE id=1").fetchone()
        active, event_id, confirmed, last_cycle = cursor if cursor else (0, None, 0, 0)
        cycle = int(s.get("care_completed_cycle_id") or 0)
        # The observer is polled more often than the control loop. Never treat
        # repeated snapshots of one cycle as independent events.
        if cycle <= 0 or (valid and not active and cycle <= last_cycle):
            return
        if not valid:
            if active:
                with conn:
                    if not confirmed and event_id is not None:
                        conn.execute("UPDATE operational_events SET detail=?,ended_at=?,status='resolved' WHERE id=?",
                                     ("Reserve-Policy beendet; neutrale Gerätewirkung im Beobachtungsfenster nicht bestätigt.",time.time(),event_id))
                    conn.execute("UPDATE battery_care_reserve_cursor SET active=0,confirmed=0,last_cycle=? WHERE id=1",(cycle,))
            return
        # Consume the public ControllerState.snapshot() contract.  The former
        # internal attribute name is not exported and permanently prevented
        # journal confirmation despite valid independent 0-W observations.
        actual_w = s.get("zendure_system_signed_power")
        physically_neutral = (
            s.get("command_readback_matches_desired") is True
            and s.get("actual_zendure_power_valid") is True
            and type(actual_w) in (int, float) and math.isfinite(actual_w)
            and abs(float(actual_w)) <= 30
            and (str(s.get("command_effect_state_category") or "") == "COMMAND_NEUTRALIZATION_CONFIRMED"
                 or s.get("command_effect_confirmed") is True)
        )
        now = time.time()
        if not active:
            with conn:
                cur = conn.execute("""INSERT INTO operational_events(
                    event_type,severity,title,detail,started_at,status,dedupe_key,detail_json)
                    VALUES (?,?,?,?,?,?,?,?)""",
                    ("battery_care_reserve_reached", "info", "Battery Care: Schutzreserve erreicht",
                     "0-W-Reservebegrenzung angefordert; physische Neutralisierung noch nicht bestätigt.",
                     now,"open","",json.dumps({"soc":soc,"reserve_soc":floor,
                     "requested_target_w":0,"physical_effect_confirmed":False,"cycle_id":cycle})))
                event_id=int(cur.lastrowid)
                conn.execute("""INSERT INTO battery_care_reserve_cursor(id,active,event_id,confirmed,last_cycle)
                         VALUES (1,1,?,0,?) ON CONFLICT(id) DO UPDATE SET
                         active=1,event_id=excluded.event_id,confirmed=0,last_cycle=excluded.last_cycle""",
                         (event_id,cycle))
            confirmed = 0
        if physically_neutral and not confirmed and event_id is not None:
            with conn:
                conn.execute("""UPDATE operational_events SET detail=?,detail_json=?,ended_at=?,status='resolved'
                                 WHERE id=? AND status='open'""",
                             ("Geräteleistung 0 W und Command-Readback bestätigt.",
                              json.dumps({"soc":soc,"reserve_soc":floor,"requested_target_w":0,
                                          "physical_effect_confirmed":True,"measured_power_w":actual_w,
                                          "cycle_id":cycle}), now,event_id))
                conn.execute("UPDATE battery_care_reserve_cursor SET confirmed=1,last_cycle=? WHERE id=1",(cycle,))

    def _observe_manufacturer_soc_status(self, conn, snapshot):
        """Sample the existing snapshot; never manufacture a calibration episode.

        Process-local dedupe deliberately does not join different runs or infer
        an earlier state on restart. A first actual live observation is an
        anchor, not a transition from an invented historical state.
        """
        view = manufacturer_soc_diagnostic_view(snapshot.get("manufacturer_soc_status"))
        key = (view["status"], view["validity"], view["source"], view["raw"], view["raw_redacted"])
        previous = self._previous.get("manufacturer_soc_status")
        if key == previous or (previous is None and not view["fresh"]):
            return
        evidence_kind = "FIRST_OBSERVATION_IN_RUN" if previous is None else "OBSERVATION_CHANGE"
        detail = view["label"] + " · Quelle: " + (view["source"] or "unbekannt")
        if view["raw"] is not None:
            detail += " · Rohwert: " + view["raw"]
        elif view["raw_redacted"]:
            detail += " · Rohwert redigiert"
        detail += " · Kein Nachweis einer Kalibrierung oder Gerätewirkung."
        self._add(conn, "manufacturer_soc_observation", "info", "Hersteller-SOC-Status: Beobachtung",
                  detail, values=dict(view, evidence_kind=evidence_kind), dedupe_window_s=0.0)
        self._previous["manufacturer_soc_status"] = key

    def _observe(self, conn: sqlite3.Connection, s: Dict[str, Any]) -> None:
        self._observe_care_reserve_reached(conn, s)
        self._observe_battery_care_incident(conn, s)
        self._observe_battery_care_stage(conn, s)
        mode = str(s.get("current_mode") or "")
        old_mode = self._previous.get("mode")
        self._previous["mode"] = mode
        if old_mode and old_mode != mode:
            # Mode changes are individually meaningful and are not flap-merged.
            self._add(conn, "mode", "info", "Betriebsmodus geändert", f"{old_mode} → {mode}")

        mqtt = bool(s.get("mqtt_connected"))
        cfg = self.config_getter()
        required = needs_broker(cfg, s)
        old_mqtt = self._previous.get("mqtt_connected") if required == self._previous.get("broker_required") else None
        self._previous["broker_required"] = required
        self._previous["mqtt_connected"] = mqtt
        if not required and not mqtt:
            pass  # Keep open incidents until actual recovery.
        elif old_mqtt is None:
            if mqtt:
                self._resolve(
                    conn, "mqtt", "MQTT-Verbindung wiederhergestellt",
                    "Brokerverbindung ist wieder aktiv.",
                )
            else:
                self._add(
                    conn, "mqtt", "error", "MQTT-Verbindung getrennt",
                    "Keine Verbindung zum MQTT-Broker.", dedupe_key="mqtt",
                    open_event=True, dedupe_window_s=_FLAP_COMPACT_WINDOW_S,
                )
        elif old_mqtt != mqtt:
            if not mqtt:
                self._add(
                    conn,
                    "mqtt",
                    "error",
                    "MQTT-Verbindung getrennt",
                    "Keine Verbindung zum MQTT-Broker.",
                    dedupe_key="mqtt",
                    open_event=True,
                    dedupe_window_s=_FLAP_COMPACT_WINDOW_S,
                )
            else:
                self._resolve(
                    conn,
                    "mqtt",
                    "MQTT-Verbindung wiederhergestellt",
                    "Brokerverbindung ist wieder aktiv.",
                )

        # A frozen control-loop grid sample is an operational incident even if
        # the SMA receiver remains healthy. Never depend on run_once to report it.
        meter_source = str(cfg.get("GRID_METER_SOURCE") or "shelly_http")
        timeout_s = float(cfg.get("SMA_ENERGY_METER_STALE_TIMEOUT_SECONDS", 15) if meter_source == "sma_energy_meter_udp" else cfg.get("SHELLY_STALE_TIMEOUT_SECONDS", 15) or 15)
        age_s = s.get("grid_power_age_seconds")
        # On startup / source replacement there may never have been a valid
        # grid sample.  A missing timestamp must not suppress incidents for
        # hours.  Only report once the configured source had time to become
        # available; the observer's existing hysteresis handles debounce.
        no_sample = age_s is None and s.get("grid_power_valid") is False
        startup_epoch = s.get("startup_epoch", getattr(self.state, "startup_epoch", None))
        startup_age_s = None
        try:
            if startup_epoch is not None:
                startup_age_s = max(0.0, time.time() - float(startup_epoch))
        except (TypeError, ValueError, OverflowError):
            pass
        no_sample_overdue = bool(no_sample and startup_age_s is not None and startup_age_s > timeout_s)
        try:
            bad_grid = (age_s is not None and float(age_s) > timeout_s) or no_sample_overdue
        except (ValueError, TypeError, OverflowError):
            bad_grid = no_sample_overdue
        controller_path = "GRID_NEVER_RECEIVED" if no_sample_overdue else "CONTROLLER_PROCESSING_OR_SOURCE_STALE"
        if bad_grid and meter_source == "sma_energy_meter_udp" and self.sma_energy_meter_client is not None:
            try:
                source_epoch = self.sma_energy_meter_client.snapshot().last_received_epoch
                if source_epoch is not None:
                    source_age_s = max(0.0, time.time() - float(source_epoch))
                    controller_path = "CONTROLLER_PROCESSING_STALE" if source_age_s <= timeout_s else "SMA_SOURCE_STALE"
            except Exception:
                controller_path = "SMA_SOURCE_STATUS_UNKNOWN"
        elif bad_grid and meter_source == "shelly_http" and self.shelly_sampler is not None:
            try:
                source_epoch = self.shelly_sampler.snapshot().last_received_epoch
                if source_epoch is not None:
                    source_age_s = max(0.0, time.time() - float(source_epoch))
                    controller_path = "CONTROLLER_PROCESSING_STALE" if source_age_s <= timeout_s else "SHELLY_SOURCE_STALE"
            except Exception:
                controller_path = "SHELLY_SOURCE_STATUS_UNKNOWN"
        reason = str(s.get("grid_power_validity_reason") or "GRID_STALE")
        # Older/unit snapshots without a grid field are NOT an active grid
        # incident. Avoid a synthetic event or extra debounce clocks.
        if age_s is not None or no_sample_overdue or "stable:grid_telemetry_stale" in self._previous:
            age_label = f"{age_s} s alt" if age_s is not None else "nie empfangen (Quelle überfällig)"
            self._stable_incident(
                conn, "grid_telemetry_stale", bool(bad_grid),
                title_bad="Netzleistungsdaten nicht aktuell",
                title_ok="Netzleistungsdaten wieder aktuell",
                detail_bad=f"Netzleistung {age_label}; Quelle {meter_source}; Diagnose {controller_path}; Zustand {mode}; Grund {reason}",
                detail_ok="Controller-Netzleistungsdaten werden wieder innerhalb des zulässigen Zeitfensters aktualisiert.",
                severity="error", bad_stable_s=6.0, ok_stable_s=4.0,
            )

        tele = str(s.get("zendure_mqtt_overall_status") or "")
        context = self._mqtt_recovery_context(s)
        previous_context = self._previous.get("zendure_telemetry_context")
        current = mqtt_current_diagnostic_evidence(s)
        if current is None or (current is not True and standalone_http_telemetry(s)):
            # Missing or contradictory evidence cannot complete either debounce.
            self._stable_candidates.pop("zendure_telemetry", None)
        else:
            detail = ("Kein aktueller Live-Nachweis aus kritischen Zendure-MQTT-Gruppen."
                      if not current and tele == "ZENDURE_MQTT_OK"
                      else str(s.get("zendure_mqtt_status_reason") or tele))
            self._stable_incident(
                conn,
                "zendure_telemetry",
                not current,
                title_bad="Zendure-Telemetrie nicht aktuell",
                title_ok="Zendure-Telemetrie wieder aktuell",
                detail_bad=detail,
                detail_ok="Datenversorgung wieder aktuell (Incident-Auflösung nach 6 s); stabile MQTT-Recovery wird separat nachgewiesen.",
                severity="warning",
                bad_stable_s=6.0,
                ok_stable_s=6.0,
                values={"before": previous_context, "current": context},
            )
        self._previous["zendure_telemetry_context"] = context
        self._observe_mqtt_stable_recovery(conn, s, context)

        effect = str(s.get("command_effect_state_category") or s.get("command_effect_category") or "")
        # Telemetry can become uncertain after a mismatch was already confirmed.
        # The open physical-effect incident must remain open until a later
        # independent observation confirms recovery; loss of observability is
        # not recovery.
        if bool(s.get("command_not_effective_active")) and effect not in {
            "COMMAND_MISMATCH_CONFIRMED",
            "COMMAND_NEUTRALIZATION_MISMATCH",
            "COMMAND_RECOVERY_VERIFYING",
        }:
            effect = "COMMAND_MISMATCH_CONFIRMED"
        bad_effect = {
            "not_effective", "command_not_effective", "uncertain",
            "COMMAND_MISMATCH_CONFIRMED", "COMMAND_NEUTRALIZATION_MISMATCH",
            "COMMAND_RECOVERY_VERIFYING",
        }
        mismatch_resolution = str(s.get("command_mismatch_resolution") or "")
        if mismatch_resolution == "MISMATCH_SUPERSEDED_BY_SAFETY_NEUTRALIZATION":
            command_title_ok = "Zendure-Mismatch durch Schutzneutralisierung beendet"
            command_detail_ok = "Der vorherige Lade-/Entladeintent wurde nicht als wiederhergestellt gewertet; ein neuer sicherheitsrelevanter 0-W-Intent hat ihn abgelöst."
        elif mismatch_resolution == "MISMATCH_ABORTED_BY_INTENT_CHANGE":
            command_title_ok = "Zendure-Mismatch durch Intentwechsel beendet"
            command_detail_ok = "Der vorherige Intent wurde legitim abgelöst und nicht als physisch wiederhergestellt gewertet."
        elif mismatch_resolution == "MISMATCH_RECLASSIFIED_AS_CHARGE_ACCEPTANCE_LIMITED":
            command_title_ok = "Zendure-Mismatch als Ladeannahmebegrenzung reklassifiziert"
            command_detail_ok = "Laderichtung und Batterieladung sind bestätigt; die reduzierte Leistung wird als High-SOC-/BMS-Ladeannahmebegrenzung bewertet."
        else:
            command_title_ok = "Zendure-Kommandowirkung wiederhergestellt"
            command_detail_ok = "Die physische Gerätewirkung wurde wieder bestätigt."
        if not s.get("command_unresolved_write"):
            self._transition(
                conn,
                "command_effect",
                effect,
                bad_effect,
                "Zendure-Kommando nicht wirksam",
                command_title_ok,
                lambda v: str(s.get("command_not_effective_reason") or s.get("command_effect_reason") or v),
                detail_ok=command_detail_ok,
                severity="error",
                dedupe_window_s=_FLAP_COMPACT_WINDOW_S,
            )

        log_status = str(s.get("measurement_log_status") or "")
        self._transition(
            conn,
            "measurement_logging",
            log_status,
            {"error", "fallback"},
            "Messdaten-Logging eingeschränkt",
            "Messdaten-Logging wiederhergestellt",
            lambda v: str(s.get("measurement_log_status_reason") or v),
            detail_ok="Messdatenspeicherung arbeitet wieder über das reguläre Ziel.",
            severity="warning",
            dedupe_window_s=_FLAP_COMPACT_WINDOW_S,
        )

    @staticmethod
    def _normalise_row(row: Dict[str, Any]) -> Dict[str, Any]:
        """Repair RC5 semantic display contradictions without rewriting history."""
        item = dict(row)
        event_type = str(item.get("event_type") or "")
        status = str(item.get("status") or "")
        detail = str(item.get("detail") or "")
        if event_type == "zendure_telemetry":
            if status == "open":
                item["title"] = "Zendure-Telemetrie nicht aktuell"
            else:
                item["title"] = "Zendure-Telemetrie wieder aktuell"
                # Older rows can attest only that the incident was closed.
                # Preserve original details as historical text, not a current
                # or continuous-live assertion. New qualified text is unchanged.
                if detail != "Datenversorgung wieder aktuell (Incident-Auflösung nach 6 s); stabile MQTT-Recovery wird separat nachgewiesen.":
                    item["detail"] = "Incident historisch als aufgelöst protokolliert; stabile MQTT-Recovery nicht daraus ableitbar."
                    if detail:
                        item["detail"] += f" · Original: {detail}"
        elif event_type == "mqtt":
            item["title"] = "MQTT-Verbindung getrennt" if status == "open" else "MQTT-Verbindung wiederhergestellt"
        elif event_type == "command_effect":
            if status == "open":
                item["title"] = "Zendure-Kommando nicht wirksam"
            elif not str(item.get("title") or "").strip():
                item["title"] = "Zendure-Kommandowirkung wiederhergestellt"
        elif event_type == "measurement_logging":
            item["title"] = "Messdaten-Logging eingeschränkt" if status == "open" else "Messdaten-Logging wiederhergestellt"
        return item

    @staticmethod
    def _compact_for_display(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Collapse RC5 flap rows into one readable incident per 30-minute window."""
        compacted: List[Dict[str, Any]] = []
        by_key: Dict[tuple, int] = {}
        for raw in rows:
            row = OperationalEventJournal._normalise_row(raw)
            event_type = str(row.get("event_type") or "")
            status = str(row.get("status") or "")
            if event_type not in _FLAP_EVENT_TYPES:
                compacted.append(row)
                continue
            key = (event_type, status)
            existing_index = by_key.get(key)
            if existing_index is not None:
                existing = compacted[existing_index]
                newest = float(existing.get("started_at") or 0)
                current = float(row.get("started_at") or 0)
                if newest - current <= _FLAP_COMPACT_WINDOW_S:
                    existing["occurrence_count"] = int(existing.get("occurrence_count") or 1) + int(row.get("occurrence_count") or 1)
                    continue
            by_key[key] = len(compacted)
            compacted.append(row)
        return compacted

    def full_soc_last_epoch(self, cfg: Dict[str, Any]) -> Optional[float]:
        """Cached, device-bound historical observation; no HTTP-path DB I/O."""
        return self._full_soc_store.last_full_epoch(FullSocObservationStore.device_key(cfg))

    def _run(self) -> None:
        conn: Optional[sqlite3.Connection] = None
        startup_recorded = False
        try:
            while not self._stop.is_set():
                if self._protection_coverage_started and not self._protection_coverage_armed:
                    self._ensure_owner_protection_coverage()
                try:
                    if conn is not None:
                        actual = next((r[2] for r in conn.execute("PRAGMA database_list") if r[1] == "main"), "")
                        if not actual or os.path.realpath(actual) != os.path.realpath(self.path()):
                            conn.close()
                            conn = None
                    if conn is None:
                        self._protection_anchor_connection = None
                        self._previous.clear()
                        self._stable_candidates.clear()
                        self._last_mqtt_recovery_window = None
                        self._care_recovery_candidates.clear()
                        self._protection_recovery_candidates.clear()
                        self._protection_recovery_binding = None
                        self._care_stage_candidate = None
                        self._care_stage_schema_ready = False
                        self._full_soc_store = FullSocObservationStore()
                        conn = self._connect()
                        try:
                            self._full_soc_store.prepare(conn)
                        except (sqlite3.Error, OSError):
                            try:
                                conn.rollback()
                            except sqlite3.Error:
                                pass
                        if not startup_recorded:
                            self._add(conn, "controller_start", "info",
                                      "Controller-Weboberfläche gestartet",
                                      datetime.now().strftime("Start am %d.%m.%Y um %H:%M:%S"),
                                      dedupe_key="controller_start")
                            startup_recorded = True
                    # Protection evidence is independent of the status snapshot.
                    self._observe_protection_worker(conn)
                    try:
                        snapshot = self.state.snapshot()
                    except Exception:
                        snapshot = None
                    if snapshot is not None:
                        try:
                            self._full_soc_store.observe(conn, self.config_getter(), snapshot)
                        except Exception:
                            pass
                        try:
                            self._observe(conn, snapshot)
                        except Exception:
                            pass
                        try:
                            self._observe_manufacturer_soc_status(conn, snapshot)
                        except Exception:
                            try:
                                conn.rollback()
                            except sqlite3.Error:
                                pass
                except Exception:
                    if conn is not None:
                        try:
                            conn.close()
                        except Exception:
                            pass
                        conn = None
                    self._protection_anchor_connection = None
                    try:
                        self._retain_pending_without_journal()
                    except Exception:
                        pass
                    setter = getattr(self.state, "set_protection_incident_persistence", None)
                    if callable(setter):
                        setter("DEGRADED")
                if self._stop.wait(2.0):
                    break
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass

    @staticmethod
    def _historical_recovery_context(value):
        """Allowlisted stored evidence, never re-evaluate against today's state.

        Missing/invalid historical fields remain unknown, not false or current.
        No arbitrary strings, serials, topics, or dedupe tokens are exported.
        """
        if not isinstance(value, dict) or not any(k in value for k in ("phase", "soc", "ac")):
            return None
        def choice(v, allowed):
            return v if isinstance(v, str) and v in allowed else None
        def number(v):
            return v if type(v) in (float, int) and 0 <= v <= 1e15 else None
        def flag(v):
            return v if type(v) is bool else None
        def observation(v):
            if not isinstance(v, dict):
                return None
            return {"source": choice(v.get("source"), ("MQTT", "Lokale API", "MQTT + Lokale API", "UNKNOWN")),
                    "age_s": number(v.get("age_s")), "valid": flag(v.get("valid"))}
        def groups(v):
            return [g for g in ("soc", "headunit_power") if g in v] if isinstance(v, list) else None
        counts = value.get("distinct_group_observations_min2")
        return {
            "phase": choice(value.get("phase"), ("NOT_CURRENT", "RECEIVING", "STABLE", "UNKNOWN")),
            **{k: number(value.get(k)) for k in ("critical_age_s", "required_s", "continuous_s")},
            "distinct_group_observations_min2": {g: counts.get(g) if type(counts.get(g)) is int and 0 <= counts[g] <= 2 else None
                                                  for g in ("soc", "headunit_power")} if isinstance(counts, dict) else None,
            "missing_groups": groups(value.get("missing_groups")), "stale_groups": groups(value.get("stale_groups")),
            "soc": observation(value.get("soc")), "ac": observation(value.get("ac")),
            **{k: flag(value.get(k)) for k in ("fallback_active", "broker_connected", "command_transport_valid",
                                              "command_state_complete", "physical_effect_confirmed")},
            "readback_quality": choice(value.get("readback_quality"), ("UNKNOWN", "INCOMPLETE", "MIXED", "CONFLICT",
                                                                          "MQTT_COMPLETE", "HTTP_COMPLETE", "BOTH_COMPLETE_AGREE")),
        }

    @classmethod
    def _project_recovery_evidence(cls, event_type, raw):
        def pair(v):
            if not isinstance(v, dict):
                return None
            before = cls._historical_recovery_context(v.get("before"))
            current = cls._historical_recovery_context(v.get("current"))
            return {"before": before, "current": current} if before is not None or current is not None else None
        try:
            values = json.loads(raw) if raw is not None else None
        except (ValueError, TypeError, RecursionError):
            return None
        if not isinstance(values, dict):
            return None
        if event_type == "zendure_mqtt_recovery":
            current = cls._historical_recovery_context(values.get("current"))
            if values.get("evidence_stage") == "STABLE_RECOVERY" and values.get("diagnostic_only") is True and current is not None:
                return {"evidence_stage": "STABLE_RECOVERY", "diagnostic_only": True, "current": current}
            return None
        if "opened" in values or "resolution" in values:
            opened, resolution = pair(values.get("opened")), pair(values.get("resolution"))
            return {"opened": opened, "resolution": resolution} if opened is not None or resolution is not None else None
        return pair(values)

    def list_recovery_evidence(self, days: int = 2, limit: int = 250) -> Dict[str, Any]:
        """Optional read-only projection of persisted F06 rows, without display compaction.

        Not an event reconstruction: the existing incident lifecycle and retention
        can already have merged or removed older evidence. Never create a new DB
        or migrate a legacy DB just for this optional export.
        """
        days, limit = max(1, min(days, 90)), max(1, min(limit, 250))
        conn = None
        try:
            conn = sqlite3.connect(Path(self.path()).as_uri() + "?mode=ro", uri=True, timeout=1.0)
            rows = conn.execute("""
                SELECT id,event_type,started_at,ended_at,status,occurrence_count,
                       CASE WHEN length(detail_json)<=16384 THEN detail_json ELSE NULL END
                FROM operational_events
                WHERE event_type IN ('zendure_telemetry','zendure_mqtt_recovery')
                  AND (started_at>=? OR status='open')
                ORDER BY started_at DESC,id DESC LIMIT ?
            """, (time.time() - days * 86400, limit + 1)).fetchall()
            items = []
            for event_id, event_type, start, end, status, count, raw in rows[:limit]:
                evidence = self._project_recovery_evidence(event_type, raw)
                items.append({"id": event_id, "event_type": event_type, "started_at": start,
                              "ended_at": end, "status": status if status in ("open", "resolved") else None,
                              "occurrence_count": count, "evidence": evidence,
                              "evidence_status": "STORED" if evidence is not None else "UNAVAILABLE"})
            return {"status": "OK", "limit": limit, "truncated": len(rows) > limit, "items": items}
        except (sqlite3.Error, OSError, ValueError):
            return {"status": "UNAVAILABLE", "limit": limit, "truncated": None, "items": []}
        finally:
            if conn is not None:
                conn.close()

    def list_recent(self, days: int = 2, limit: int = 250) -> List[Dict[str, Any]]:
        # Status/diagnostic GETs must not initialize or migrate the journal.
        # The existing journal writer owns database initialization.
        conn: Optional[sqlite3.Connection] = None
        try:
            conn = sqlite3.connect(Path(self.path()).as_uri() + "?mode=ro", uri=True, timeout=1.0)
            since = time.time() - max(1, days) * 86400
            rows = conn.execute(
                """
                SELECT id,event_type,severity,title,detail,started_at,ended_at,status,occurrence_count
                FROM operational_events
                WHERE started_at>=? OR status='open'
                ORDER BY CASE WHEN status='open' THEN 0 ELSE 1 END, started_at DESC
                LIMIT ?
                """,
                (since, limit),
            ).fetchall()
            keys = [
                "id",
                "event_type",
                "severity",
                "title",
                "detail",
                "started_at",
                "ended_at",
                "status",
                "occurrence_count",
            ]
            items = [dict(zip(keys, row)) for row in rows]
            return self._compact_for_display(items)
        except Exception:
            return []
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass


def read_recent_events(config: Dict[str, Any], days: int = 2, limit: int = 250) -> List[Dict[str, Any]]:
    class _Dummy:
        def snapshot(self):
            return {}

    journal = OperationalEventJournal(lambda: config, _Dummy())
    return journal.list_recent(days=days, limit=limit)
