# SPDX-License-Identifier: AGPL-3.0-or-later
"""Prospective, independent primary-storage limit observations (WP3/A5).

No controller authority; no legacy backfill from today's configuration. The
writer calls this only for accepted live samples, in its own transaction.
Finite observed intervals never extend to the future or across missing
samples. Repeated unchanged values update coverage, not validity onset.
"""
from __future__ import annotations

import math
import re
import sqlite3
from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional

DAY_MS = 86_400_000
MAX_WINDOW_MS = 2 * DAY_MS
MAX_WINDOW_ROWS = 5000
MAX_POINTS = 5000
SOURCES = {"MIN": "MODBUS_DISCHARGE_FLOOR", "MAX": "DISPLAY_CONFIG"}
SCHEMA_SQL = """CREATE TABLE IF NOT EXISTS primary_limit_intervals (
 kind TEXT NOT NULL CHECK(kind IN ('MIN','MAX')), run_id INTEGER NOT NULL,
 start_ms INTEGER NOT NULL, end_ms INTEGER NOT NULL CHECK(end_ms>start_ms AND end_ms-start_ms<=86400000),
 value_percent REAL NOT NULL CHECK(value_percent>=0 AND value_percent<=100),
 source TEXT NOT NULL, binding_sha256 TEXT NOT NULL,
 last_sample_monotonic_ns INTEGER NOT NULL, last_receipt_monotonic_ns INTEGER,
 valid_until_monotonic_ns INTEGER,
 continuity_open INTEGER NOT NULL CHECK(continuity_open IN(0,1)),
 PRIMARY KEY(kind,run_id,start_ms)) WITHOUT ROWID"""
INDEX_SQL = "CREATE INDEX IF NOT EXISTS primary_limit_window_idx ON primary_limit_intervals(kind,start_ms,end_ms)"
WINDOW_SQL = """SELECT kind,run_id,start_ms,end_ms,value_percent,source,binding_sha256
 FROM primary_limit_intervals WHERE kind=? AND start_ms>=? AND start_ms<=? AND end_ms>?
 ORDER BY start_ms,run_id LIMIT ?"""


@dataclass(frozen=True)
class LimitObservation:
    value_percent: float
    source: str
    binding_sha256: str
    receipt_monotonic_ns: Optional[int] = None
    valid_until_monotonic_ns: Optional[int] = None


def ensure_primary_limit_schema(conn: sqlite3.Connection) -> None:
    """Idempotent additive DDL; transaction/commit owned by caller."""
    conn.execute(SCHEMA_SQL)
    conn.execute(INDEX_SQL)
    conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS primary_limit_open_idx ON primary_limit_intervals(kind,run_id) WHERE continuity_open=1")


def _is_int(value) -> bool:
    return type(value) is int and 0 <= value < (1 << 63)


def _valid(kind: str, item: Optional[LimitObservation], mono: int) -> bool:
    if not isinstance(item, LimitObservation) or item.source != SOURCES[kind]:
        return False
    if not isinstance(item.binding_sha256, str) or not re.fullmatch(r"[0-9a-f]{64}", item.binding_sha256):
        return False
    val = item.value_percent
    if type(val) not in (int, float) or not 0 <= val <= 100 or not math.isfinite(val):
        return False
    if kind == "MIN":
        # Freshness and source binding are independently verified by the
        # live capture adapter; this storage layer requires receipt evidence.
        return (val < 100 and _is_int(item.receipt_monotonic_ns) and
                _is_int(item.valid_until_monotonic_ns) and
                item.receipt_monotonic_ns <= mono <= item.valid_until_monotonic_ns)
    return item.receipt_monotonic_ns is None and item.valid_until_monotonic_ns is None


def record_primary_limits(conn: sqlite3.Connection, *, run_id: int, ts_ms: int,
                          monotonic_ns: int, minimum: Optional[LimitObservation],
                          maximum: Optional[LimitObservation], max_gap_ms: int) -> None:
    """Store independent qualified observations, or end their continuity.

    max_gap_ms is a conservative capture-adapter policy (not a control
    setting); wall and monotonic elapsed times must agree within 1 second.
    The caller must supply an accepted, newly inserted live sample only.
    No commit, backfill, settings lookup or transport operation here.
    """
    if not (_is_int(run_id) and _is_int(ts_ms) and ts_ms < (1 << 63)-1 and
            _is_int(monotonic_ns) and type(max_gap_ms) is int and 0 < max_gap_ms <= DAY_MS):
        raise ValueError("INVALID_PRIMARY_LIMIT_SAMPLE_CONTEXT")
    for kind, item in (("MIN", minimum), ("MAX", maximum)):
        # Use most recent observation in monotonic capture order, including
        # across a wall clock rollback. Do not rely on start_ms for recency.
        # Normally exactly one open interval exists per run and kind.
        prior = conn.execute(
            """SELECT start_ms,end_ms,value_percent,source,binding_sha256,
                      last_sample_monotonic_ns,last_receipt_monotonic_ns,valid_until_monotonic_ns
                 FROM primary_limit_intervals
                WHERE kind=? AND run_id=? AND continuity_open=1
                ORDER BY last_sample_monotonic_ns DESC LIMIT 2""", (kind,run_id)).fetchall()
        good = _valid(kind, item, monotonic_ns)
        if good and len(prior)==1:
            start,end,value,source,binding,last_mono,last_receipt,previous_deadline=prior[0]
            wall_delta=ts_ms-(end-1)
            mono_delta=(monotonic_ns-last_mono)/1e6
            receipt_order=(kind=="MAX" or last_receipt<=item.receipt_monotonic_ns<=previous_deadline)
            if (0<wall_delta<=max_gap_ms and 0<mono_delta<=max_gap_ms and
                    abs(wall_delta-mono_delta)<=1000 and ts_ms+1-start<=DAY_MS and
                    value==item.value_percent and source==item.source and binding==item.binding_sha256 and receipt_order):
                conn.execute("""UPDATE primary_limit_intervals SET end_ms=?,last_sample_monotonic_ns=?,last_receipt_monotonic_ns=?,valid_until_monotonic_ns=?
                                WHERE kind=? AND run_id=? AND start_ms=?""",
                             (ts_ms+1,monotonic_ns,item.receipt_monotonic_ns,item.valid_until_monotonic_ns,kind,run_id,start))
                continue
        if prior:
            conn.execute("UPDATE primary_limit_intervals SET continuity_open=0 WHERE kind=? AND run_id=? AND continuity_open=1",(kind,run_id))
        if good:
            # Conflicting duplicate sample key is an invariant violation, not
            # an opportunity to overwrite or reinterpret historical evidence.
            conn.execute("INSERT INTO primary_limit_intervals VALUES(?,?,?,?,?,?,?,?,?,?,1)",
                         (kind,run_id,ts_ms,ts_ms+1,item.value_percent,item.source,item.binding_sha256,monotonic_ns,item.receipt_monotonic_ns,item.valid_until_monotonic_ns))


def query_primary_limits(conn: sqlite3.Connection, timestamps_ms: Iterable[int]) -> Dict[str, object]:
    """Bounded read-only lookup for actual persisted sample timestamps.

    Missing schema, no evidence, overlaps or row-budget exhaustion are not
    silently turned into a zero, current configuration, or positive limit.
    The caller must not pass invented bucket-start timestamps for samples.
    """
    points: List[int] = []
    for value in timestamps_ms:
        if len(points)>=MAX_POINTS or not _is_int(value):
            raise ValueError("INVALID_PRIMARY_LIMIT_QUERY_POINTS")
        points.append(value)
    result = {"MIN": [None]*len(points), "MAX": [None]*len(points)}
    if not points:
        return {"status":"EMPTY", "limits":result}
    low, high=min(points),max(points)
    if high-low>MAX_WINDOW_MS:
        raise ValueError("PRIMARY_LIMIT_WINDOW_EXCEEDS_48H")
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='primary_limit_intervals'").fetchone():
        return {"status":"UNKNOWN_HISTORY", "limits":result}
    ordered=sorted(enumerate(points),key=lambda x:x[1])
    exhausted=[]
    for kind in SOURCES:
        rows=conn.execute(WINDOW_SQL,(kind,low-DAY_MS+1,high,low,MAX_WINDOW_ROWS+1)).fetchall()
        if len(rows)>MAX_WINDOW_ROWS:
            exhausted.append(kind)
            continue
        active=[]; offset=0
        for index, ts in ordered:
            active=[r for r in active if r[3]>ts]
            while offset<len(rows) and rows[offset][2]<=ts:
                row=rows[offset];offset+=1
                if row[3]>ts:
                    active.append(row)
            if len(active)!=1:
                continue
            row=active[0]
            # Binding digest and internal run ID are stored evidence but not
            # returned to public UI. Effective-from is observation time.
            result[kind][index]={"value_percent":row[4],"source":row[5],"observed_from_ms":row[2],"observed_through_ms":row[3]-1}
    return {"status":"LIMIT_EXCEEDED" if exhausted else "OK", "limited_kinds":exhausted, "limits":result}


def copy_primary_limit_history(source_path, dest: sqlite3.Connection) -> int:
    """Copy existing prospective evidence, never synthesize it from CSV.

    Explicit offline rebuild source only. Read-only source, bounded streaming,
    original run/binding/times preserved. Closed coverage is never extended
    by a future live session; conflicting destination evidence fails closed.
    Caller owns destination transaction.
    """
    from contextlib import closing
    from pathlib import Path
    if not source_path:
        return 0
    columns = ('kind','run_id','start_ms','end_ms','value_percent','source','binding_sha256',
               'last_sample_monotonic_ns','last_receipt_monotonic_ns','valid_until_monotonic_ns','continuity_open')
    ensure_primary_limit_schema(dest)
    count = 0
    with closing(sqlite3.connect(Path(source_path).resolve().as_uri()+'?mode=ro', uri=True, timeout=30)) as src:
        src.execute('PRAGMA query_only=ON')
        if not src.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='primary_limit_intervals'").fetchone():
            return 0
        actual = {r[1] for r in src.execute('PRAGMA table_info(primary_limit_intervals)')}
        if not set(columns).issubset(actual):
            raise ValueError('PRIMARY_LIMIT_HISTORY_SCHEMA_MISMATCH')
        cur = src.execute(f"SELECT {','.join(columns)} FROM primary_limit_intervals ORDER BY kind,run_id,start_ms")
        for row in cur:
            kind,run,start,end,value,source,binding,mono,receipt,deadline,opened = row
            if (kind not in SOURCES or not all(_is_int(v) for v in (run,start,end,mono))
                    or not 0 < end-start <= DAY_MS or opened not in (0,1)
                    or not _valid(kind,LimitObservation(value,source,binding,receipt,deadline),mono)):
                raise ValueError('PRIMARY_LIMIT_HISTORY_INVALID_EVIDENCE')
            copied = (*row[:-1],0)
            dest.execute(f"INSERT INTO primary_limit_intervals({','.join(columns)}) VALUES({','.join('?' for _ in columns)}) ON CONFLICT(kind,run_id,start_ms) DO NOTHING",copied)
            existing=dest.execute(f"SELECT {','.join(columns)} FROM primary_limit_intervals WHERE kind=? AND run_id=? AND start_ms=?",(kind,run,start)).fetchone()
            if existing is None or tuple(existing)!=copied:
                raise ValueError('PRIMARY_LIMIT_HISTORY_CONFLICT')
            count+=1
    return count
