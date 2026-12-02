# SPDX-License-Identifier: AGPL-3.0-or-later
"""Historically truthful Care policy context from effective Graph Config V3 rows.

A config row documents *configured policy*, never that a command was requested,
received, or physically effective.  This module deliberately neither infers
missing earlier values from live defaults nor infers episodes from SOC changes.
"""
from __future__ import annotations

from datetime import datetime, time, timedelta
import math
from typing import Any, Dict, Iterable, List, Mapping, Optional
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from battery_care_policy import in_care_season, valid_season_boundary

MAX_WINDOW_MS = 48 * 60 * 60 * 1000


def _row_at(rows: Iterable[Mapping[str, Any]], ms: int) -> Optional[Mapping[str, Any]]:
    best = None
    best_ms = None
    for row in rows:
        raw = row.get("effective_from_ms")
        if type(raw) is not int or raw > ms:
            continue
        if best_ms is None or raw >= best_ms:
            best = row
            best_ms = raw
    return best


def _policy_thresholds_valid(row: Mapping[str, Any]) -> bool:
    values = [row.get(k) for k in ("care_r", "care_n", "care_e")]
    if not all(type(v) in (int, float) and math.isfinite(v) and float(v).is_integer() for v in values):
        return False
    r, n, e = map(int, values)
    return 0 <= e < n < r <= 100 and n - e >= 2 and r - n >= 2


def care_context_at_ms(rows: Iterable[Mapping[str, Any]], ts_ms: int, *, timezone_name: str) -> Dict[str, Any]:
    """Classify one historical instant; timestamp and boundaries are UTC epoch-ms.

    Explicit timezone prevents the host's *current* UTC offset from being
    mistakenly applied to winter/summer observations.  A disabled known row
    remains disabled even when its season/threshold fields are incomplete.
    """
    if type(ts_ms) is not int:
        raise ValueError("INVALID_CARE_TIMESTAMP")
    try:
        zone = ZoneInfo(timezone_name)
    except (TypeError, ZoneInfoNotFoundError) as exc:
        raise ValueError("UNKNOWN_CARE_LOCAL_TIMEZONE") from exc
    row = _row_at(rows, ts_ms)
    result: Dict[str, Any] = {
        "state": "UNKNOWN_CONFIG", "timestamp_ms": ts_ms,
        "config_control_hash": None, "config_effective_from_ms": None,
        "cap_w": None, "cap_known": False,
        "physical_effect": "NOT_EVALUABLE", "source": "historical_graph_config_timeline",
        "policy_evidence": "UNKNOWN_HISTORY",
    }
    if row is None or row.get("known") not in (1, True) or not str(row.get("config_control_hash") or ""):
        return result
    result.update(config_control_hash=str(row["config_control_hash"]),
                  config_effective_from_ms=int(row["effective_from_ms"]))
    cap_known = row.get("care_grid_cap_known") in (1, True)
    if cap_known:
        cap = row.get("care_grid_cap_w")
        # Explicit None = known no additional optional cap, not an unknown value.
        if cap is not None and (type(cap) not in (int, float) or not math.isfinite(cap) or not 1 <= cap <= 2400):
            cap_known = False
        else:
            result["cap_w"] = cap
    result["cap_known"] = cap_known
    enabled = row.get("care_enabled")
    if type(enabled) not in (int, bool) or enabled not in (0, 1, False, True):
        return result
    result["policy_evidence"] = "HISTORICAL_CONFIG_OBSERVED"
    if not enabled:
        result["state"] = "DISABLED"
        return result
    start, end = row.get("care_start"), row.get("care_end")
    if not valid_season_boundary(start) or not valid_season_boundary(end):
        result["policy_evidence"] = "INCOMPLETE_HISTORICAL_CONFIG"
        return result
    day = datetime.fromtimestamp(ts_ms/1000, tz=zone).date()
    if not in_care_season(day, start, end):
        result["state"] = "OUTSIDE_SEASON"
        return result
    if not _policy_thresholds_valid(row):
        result["policy_evidence"] = "INCOMPLETE_HISTORICAL_CONFIG"
        return result
    result["state"] = "ENABLED_MONITORING"
    return result


def care_config_context_segments(rows: Iterable[Mapping[str, Any]], start_ms: int, end_ms: int,
                                 *, timezone_name: str, max_segments: int = 100) -> List[Dict[str, Any]]:
    """Split at actual config transitions and *local* midnights (DST-safe).

    These are **policy context** segments only.  They do not assert any Care
    stage or an unbroken episode.  Window length and number of rows are bounded.
    """
    if (type(start_ms) is not int or type(end_ms) is not int or end_ms <= start_ms
            or end_ms-start_ms > MAX_WINDOW_MS or type(max_segments) is not int
            or not 1 <= max_segments <= 100):
        raise ValueError("INVALID_CARE_CONTEXT_WINDOW")
    try:
        zone = ZoneInfo(timezone_name)
    except (TypeError, ZoneInfoNotFoundError) as exc:
        raise ValueError("UNKNOWN_CARE_LOCAL_TIMEZONE") from exc
    available = list(rows)
    # Prevent an already unbounded caller from feeding arbitrary history.
    if len(available) > 1000:
        raise ValueError("CARE_CONTEXT_ROWS_UNBOUNDED")
    boundaries = {start_ms, end_ms}
    for row in available:
        ms = row.get("effective_from_ms")
        if type(ms) is int and start_ms < ms < end_ms:
            boundaries.add(ms)
    local_day = datetime.fromtimestamp(start_ms/1000, zone).date()
    while True:
        local_day += timedelta(days=1)
        midnight = datetime.combine(local_day, time.min, tzinfo=zone)
        ts = int(midnight.timestamp()*1000)
        if ts >= end_ms:
            break
        if ts > start_ms:
            boundaries.add(ts)
    ordered = sorted(boundaries)
    if len(ordered)-1 > max_segments:
        raise ValueError("CARE_CONTEXT_SEGMENT_LIMIT")
    segments: List[Dict[str, Any]] = []
    for left,right in zip(ordered,ordered[1:]):
        context = care_context_at_ms(available, left, timezone_name=timezone_name)
        segments.append({"start_ms":left,"end_ms":right,**context,
                         "continuity":"POLICY_CONTEXT_ONLY_NOT_EPISODE"})
    return segments
