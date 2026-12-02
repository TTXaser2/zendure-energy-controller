# SPDX-License-Identifier: AGPL-3.0-or-later
"""Non-controlling, device-bound last observed *valid* Zendure 100% SOC.

Runs only on already received ControllerState snapshots in the existing journal
worker. It does not request telemetry, affect controller state, alter SOC limits,
or issue a calibration/charge command. A small cursor row is stored in the
operational-events SQLite DB, outside the operational-events retention table.
"""
from __future__ import annotations

from datetime import datetime
import math
import sqlite3
import threading
import time
from typing import Any, Mapping, Optional


class FullSocObservationStore:
    """One transaction per valid entry/exit of 100%, never per sample/poll."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        # Each device key maps to (last_full_epoch, at_full, last_transition_epoch,
        # last_processed_epoch). The last value is intentionally process-local.
        self._cache: dict[str, tuple[Optional[float], bool, float, float]] = {}
        self._prepared = False

    @staticmethod
    def device_key(cfg: Mapping[str, Any]) -> str:
        key = str(cfg.get('DEVICE_ID') or '').strip()
        if not key or len(key) > 256 or key.upper().startswith('REPLACE_WITH_'):
            return ''
        return key

    def prepare(self, conn: sqlite3.Connection) -> None:
        conn.execute('''CREATE TABLE IF NOT EXISTS battery_care_full_soc_observation (
            device_key TEXT PRIMARY KEY,
            last_full_epoch REAL,
            at_full INTEGER NOT NULL CHECK(at_full IN (0,1)),
            transition_sample_epoch REAL NOT NULL CHECK(transition_sample_epoch > 0),
            updated_at REAL NOT NULL,
            CHECK(last_full_epoch IS NULL OR last_full_epoch > 0)
        )''')
        conn.commit()
        self._prepared = True

    def _load(self, conn: sqlite3.Connection, key: str) -> tuple[Optional[float], bool, float, float]:
        with self._lock:
            if key in self._cache:
                return self._cache[key]
        row = conn.execute(
            'SELECT last_full_epoch,at_full,transition_sample_epoch '
            'FROM battery_care_full_soc_observation WHERE device_key=?', (key,)
        ).fetchone()
        if row:
            epoch = float(row[0]) if row[0] is not None else None
            transition = float(row[2])
            value = (epoch, bool(row[1]), transition, transition)
        else:
            value = (None, False, 0.0, 0.0)
        with self._lock:
            # Observation happens on the existing single journal worker.
            return self._cache.setdefault(key, value)

    @staticmethod
    def _valid_sample(snapshot: Mapping[str, Any], now: float) -> Optional[tuple[float, bool]]:
        if snapshot.get('care_soc_fresh') is not True:
            return None
        soc = snapshot.get('care_soc_percent')
        if isinstance(soc, bool) or not isinstance(soc, (int, float)):
            return None
        try:
            soc_value = float(soc)
            sample_id = str(snapshot.get('care_soc_sample_id') or '')
            if not sample_id.startswith('soc:'):
                return None
            epoch = float(sample_id[4:])
        except (TypeError, ValueError, OverflowError):
            return None
        if (not math.isfinite(soc_value) or not 0 <= soc_value <= 100
                or not math.isfinite(epoch) or epoch <= 0 or epoch > now + 3
                or now - epoch > 90):
            return None
        return epoch, soc_value == 100.0

    def observe(self, conn: sqlite3.Connection, cfg: Mapping[str, Any],
                snapshot: Mapping[str, Any], *, now: Optional[float] = None) -> bool:
        """Return True iff a durable 100%-entry or -exit was written.

        Invalid/stale data never constitute leaving 100% and never overwrite
        historical evidence. The initial unknown history stays unknown until a
        fresh actual 100%-sample appears, regardless of Battery Care enablement.
        """
        if not self._prepared:
            return False
        key = self.device_key(cfg)
        if not key:
            return False
        # Restore persisted evidence even if *current* telemetry is absent or
        # stale after restart. Historic observation != fresh live SOC.
        previous_full_epoch, was_full, last_transition, last_processed = self._load(conn, key)
        now_value = time.time() if now is None else float(now)
        sample = self._valid_sample(snapshot, now_value)
        if sample is None:
            return False
        epoch, full = sample
        if epoch <= max(last_transition, last_processed):
            return False
        if full == was_full:
            # Repeated fresh 100% telemetry may last hours: no SQLite writes.
            with self._lock:
                self._cache[key] = (previous_full_epoch, was_full, last_transition, epoch)
            return False
        new_full_epoch = epoch if full else previous_full_epoch
        try:
            conn.execute('''INSERT INTO battery_care_full_soc_observation
                (device_key,last_full_epoch,at_full,transition_sample_epoch,updated_at)
                VALUES(?,?,?,?,?) ON CONFLICT(device_key) DO UPDATE SET
                  last_full_epoch=excluded.last_full_epoch,
                  at_full=excluded.at_full,
                  transition_sample_epoch=excluded.transition_sample_epoch,
                  updated_at=excluded.updated_at''',
                (key, new_full_epoch, 1 if full else 0, epoch, now_value))
            conn.commit()
        except (sqlite3.Error, OSError):
            try:
                conn.rollback()
            except sqlite3.Error:
                pass
            raise
        with self._lock:
            self._cache[key] = (new_full_epoch, full, epoch, epoch)
        return True

    def last_full_epoch(self, device_key: str) -> Optional[float]:
        with self._lock:
            item = self._cache.get(device_key)
        return item[0] if item else None


def full_soc_age_text(observed_epoch: Any, *, now: Optional[float] = None) -> str:
    """Local calendar-day wording; unknown/future/corrupt evidence stays unknown."""
    try:
        epoch = float(observed_epoch)
        current = time.time() if now is None else float(now)
    except (ValueError, TypeError, OverflowError):
        return '100 % SoC zuletzt: —'
    if (not math.isfinite(epoch) or not math.isfinite(current)
            or epoch <= 0 or epoch > current + 3):
        return '100 % SoC zuletzt: —'
    days = (datetime.fromtimestamp(current).date() - datetime.fromtimestamp(epoch).date()).days
    if days < 0:
        return '100 % SoC zuletzt: —'
    if days == 0:
        return '100 % SoC zuletzt: heute'
    if days == 1:
        return '100 % SoC zuletzt: gestern'
    return f'100 % SoC zuletzt vor {days} Tagen'
