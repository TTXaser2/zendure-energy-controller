# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 Eduard Fuchs <info@eduardfuchs.de>
#
# This file is part of Zendure Energy Controller.
# See LICENSE, NOTICE and DISCLAIMER.md for license, attribution and warranty information.

"""Small freshness/validity helpers for external controller data.

The controller deliberately keeps this model lightweight: it does not decide the
control mode. It gives every cycle a consistent vocabulary for diagnostics,
CSV/graph output and tests: available, fresh, valid, used_for_control and a
machine-readable reason.
"""

import time
import math
import uuid
from dataclasses import dataclass
from typing import Any, Dict, Optional


@dataclass(frozen=True)
class DataStatus:
    name: str
    available: bool
    fresh: bool
    valid: bool
    used_for_control: bool = False
    age_s: Optional[int] = None
    reason: str = "OK"

    def as_prefixed_dict(self, prefix: str) -> Dict[str, Any]:
        return {
            f"{prefix}_available": self.available,
            f"{prefix}_fresh": self.fresh,
            f"{prefix}_valid": self.valid,
            f"{prefix}_used_for_control": self.used_for_control,
            f"{prefix}_age_s": self.age_s,
            f"{prefix}_reason": self.reason,
        }


def age_seconds(last_update_epoch: Optional[float], now_epoch: Optional[float] = None) -> Optional[int]:
    if last_update_epoch is None:
        return None
    now = time.time() if now_epoch is None else float(now_epoch)
    try:
        return max(0, int(now - float(last_update_epoch)))
    except Exception:
        return None


def timestamp_status(
    name: str,
    last_update_epoch: Optional[float],
    timeout_seconds: Any,
    *,
    has_value: bool = True,
    used_for_control: bool = False,
    now_epoch: Optional[float] = None,
    missing_reason: Optional[str] = None,
    stale_reason: Optional[str] = None,
) -> DataStatus:
    """Evaluate data freshness from a timestamp and timeout.

    `has_value` handles sources where a timestamp exists only after a successful
    update but the actual value can still be missing or invalid. A value is valid
    exactly when it is available and fresh.
    """
    now = time.time() if now_epoch is None else float(now_epoch)
    try:
        timeout = float(timeout_seconds)
    except Exception:
        timeout = 0.0

    age = age_seconds(last_update_epoch, now)
    available = bool(has_value) and last_update_epoch is not None
    fresh = bool(available and age is not None and age <= timeout)
    valid = bool(available and fresh)

    if not available:
        reason = missing_reason or f"{name.upper()}_MISSING"
    elif not fresh:
        reason = stale_reason or f"{name.upper()}_STALE"
    else:
        reason = "OK"

    return DataStatus(
        name=name,
        available=available,
        fresh=fresh,
        valid=valid,
        used_for_control=bool(used_for_control),
        age_s=age,
        reason=reason,
    )


def boolean_status(
    name: str,
    value: Any,
    *,
    used_for_control: bool = False,
    ok_reason: str = "OK",
    false_reason: Optional[str] = None,
) -> DataStatus:
    valid = bool(value)
    return DataStatus(
        name=name,
        available=True,
        fresh=valid,
        valid=valid,
        used_for_control=bool(used_for_control),
        age_s=None,
        reason=ok_reason if valid else (false_reason or f"{name.upper()}_INVALID"),
    )


class MqttRecoveryEvidence:
    """Bounded diagnostic continuity proof for the existing critical groups.

    Serialized by ControllerState.lock. The AC group needs independent live
    receipts for both directions. Neither this state nor its count authorizes
    commands, changes a polling deadline or resolves the existing incident.
    """
    required = {"electricLevel": "soc", "gridInputPower": "headunit_power",
                "outputHomePower": "headunit_power"}

    def __init__(self):
        self.device = ""
        self.timeout_s = 90
        self.latest = {}
        self.since = None
        self.window_id = None
        self.counts = {}
        self.reason = "NO_CONTINUOUS_LIVE_EVIDENCE"

    def break_window(self, reason):
        self.since = None
        self.window_id = None
        self.counts.clear()
        self.reason = reason

    def reset(self, reason="CONTEXT_RESET"):
        self.latest.clear()
        self.break_window(reason)

    def configure(self, device, timeout_s):
        device = str(device or "").strip()
        if (device, timeout_s) != (self.device, self.timeout_s):
            self.reset("CONTEXT_CHANGED")
            self.device, self.timeout_s = device, timeout_s

    def _current(self, now, connected):
        return bool(connected and self.device and self.timeout_s > 0
                    and all(key in self.latest and self.latest[key][1]
                            and 0 <= now - self.latest[key][0] <= self.timeout_s
                            for key in self.required))

    def observe(self, topic, group, valid, receipt, retained, connected):
        prefix = f"Zendure/sensor/{self.device}/"
        if not self.device or not topic.startswith(prefix) or retained:
            return
        prop = topic[len(prefix):]
        if self.required.get(prop) != group:
            return
        if not connected:
            self.reset("DISCONNECTED")
            return
        old = self.latest.get(prop)
        if old is not None and receipt <= old[0]:
            # Equal deliveries never increase distinct counts; a contradictory
            # invalid delivery cannot be used to certify continuity either.
            if receipt == old[0] and not valid:
                self.latest[prop] = (receipt, False)
                self.break_window("INVALID_REQUIRED_PROPERTY")
            return
        # Detect a gap even if no controller tick occurred during the gap.
        if self.since is not None and not self._current(receipt, connected):
            self.break_window("CRITICAL_GROUP_GAP")
        self.latest[prop] = (receipt, bool(valid))
        if not self._current(receipt, connected):
            self.break_window("INVALID_REQUIRED_PROPERTY" if not valid else "CRITICAL_GROUP_NOT_CURRENT")
            return
        if self.since is None:
            self.since = receipt
            # Opaque per-window identity; not a device identifier or wall clock.
            self.window_id = uuid.uuid4().hex
            self.counts = {key: 1 for key in self.required}
        else:
            self.counts[prop] = min(2, self.counts.get(prop, 0) + 1)
        self.reason = "CONTINUOUS_LIVE_OBSERVATION"

    def snapshot(self, now, connected):
        if not self._current(now, connected) or (self.since is not None and now < self.since):
            self.break_window("DISCONNECTED" if not connected else "CRITICAL_GROUP_NOT_CURRENT")
        elapsed = now - self.since if self.since is not None else 0.0
        counts = {"soc": self.counts.get("electricLevel", 0),
                  "headunit_power": min(self.counts.get("gridInputPower", 0), self.counts.get("outputHomePower", 0))}
        stable = self.since is not None and elapsed >= self.timeout_s and min(counts.values()) >= 2
        phase = "STABLE" if stable else "RECEIVING" if self.since is not None else "NOT_CURRENT"
        ages = [now - self.latest[k][0] for k in self.required if k in self.latest]
        critical_age = max(ages) if len(ages) == len(self.required) and min(ages) >= 0 else None
        return {"phase": phase, "stable": stable, "continuous_s": elapsed,
                "window_id": self.window_id, "critical_age_s": critical_age,
                "required_s": self.timeout_s, "distinct_group_observations_min2": counts,
                "reason": "STABLE_LIVE_WINDOW" if stable else self.reason,
                "diagnostic_only": True}


def mqtt_current_diagnostic_evidence(snapshot):
    """Tri-state current critical MQTT evidence, diagnostic-only.

    Cached controller classification is necessary, not sufficient. Require the
    bounded live observation window at the snapshot's monotonic time. Unknown
    is not a recovery; do not turn continuity proof into command authority.
    """
    status = snapshot.get("zendure_mqtt_overall_status")
    if status in ("ZENDURE_MQTT_STALE", "ZENDURE_MQTT_PARTIAL_STALE",
                  "ZENDURE_MQTT_RETAINED_ONLY", "ZENDURE_MQTT_AFTER_BROKER_RESTART_NO_LIVE_UPDATES"):
        return False
    if status != "ZENDURE_MQTT_OK":
        return None
    raw = snapshot.get("zendure_mqtt_recovery")
    if not isinstance(raw, dict) or raw.get("diagnostic_only") is not True:
        return None
    if raw.get("phase") == "NOT_CURRENT" or snapshot.get("mqtt_connected") is False or snapshot.get("zendure_mqtt_live_confirmed") is False:
        return False
    if snapshot.get("mqtt_connected") is not True or snapshot.get("zendure_mqtt_live_confirmed") is not True:
        return None
    for key in ("zendure_mqtt_missing_critical_groups", "zendure_mqtt_stale_critical_groups"):
        if any(g in str(snapshot.get(key) or "").split(",") for g in ("soc", "headunit_power")):
            return False
    def number(v):
        return type(v) in (int, float) and math.isfinite(v) and v >= 0
    age, limit = raw.get("critical_age_s"), raw.get("required_s")
    if not number(age) or not number(limit) or limit <= 0:
        return None
    if age > limit:
        return False
    counts = raw.get("distinct_group_observations_min2")
    if not isinstance(counts, dict) or not all(type(counts.get(g)) is int and counts[g] in (1, 2) for g in ("soc", "headunit_power")):
        return None
    return True if raw.get("phase") in ("RECEIVING", "STABLE") else None


def broker_required(cfg, snapshot):
    from primary_storage_source import primary_storage_integration_enabled, primary_storage_source_profile
    return (snapshot.get("command_transport") != "HTTP" or bool(cfg.get("MQTT_DISCONNECTED_SAFE_STATE"))
            or (primary_storage_integration_enabled(cfg) and primary_storage_source_profile(cfg) != "modbus_template"))


def standalone_http_telemetry(s):
    """Only replaces optional MQTT groups in presentation and incident admission."""
    return (s.get("command_transport") == "HTTP"
            and s.get("zendure_local_api_identity_status") == "MATCHED"
            and s.get("zendure_local_api_snapshot_stale") is False
            and s.get("zendure_soc_source") == s.get("zendure_ac_source") == "Lokale API"
            and s.get("zendure_command_state_source") in ("HTTP", "Lokale API")
            and all(s.get(k) is True for k in ("zendure_local_api_latest_attempt_ok",
                    "zendure_local_api_snapshot_valid", "zendure_command_state_complete",
                    "soc_valid", "actual_zendure_power_valid"))
            and not any(s.get(k) for k in ("http_stop_pending", "http_report_issue", "http_device_issue"))
            and not (s.get("zendure_command_readback_evidence") or {}).get("conflicts"))
