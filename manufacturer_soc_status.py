# SPDX-License-Identifier: AGPL-3.0-or-later
"""Read-only B1 observation. No command, calibration or power inference.

The field handover reports MQTT ``idle`` and HTTP 0 on 2026-11-12;
no authenticated device/firmware mapping is available in the live MQTT path.
Consequently no token is promoted to NORMAL or CALIBRATING here.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import math
import re

_MAX_PAYLOAD_BYTES = 32
_SMALL_INTEGER = re.compile(r"-?(?:0|[1-9][0-9]{0,2})\Z")
_TOKEN = re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,31}\Z")


def classify_payload(payload: bytes):
    """Return a bounded redacted representation, not an interpreted state.

    Only the specifically documented literal and small integer tokens are
    released. Arbitrary strings, identifiers, JSON and credentials cannot be
    reproduced by this new telemetry consumer or its optional diagnostic tap.
    """
    if not isinstance(payload, bytes) or not 0 < len(payload) <= _MAX_PAYLOAD_BYTES:
        return None, "INVALID", True, None
    try:
        token = payload.decode("ascii").strip()
    except UnicodeError:
        return None, "INVALID", True, None
    if token == "idle":
        return token, "UNMAPPED", False, "FIELD_TOKEN_REPORTED_20261112"
    if _SMALL_INTEGER.fullmatch(token):
        return token, "UNMAPPED", False, None
    if _TOKEN.fullmatch(token):
        return None, "UNMAPPED", True, None
    return None, "INVALID", True, None


def diagnostic_payload(payload: bytes) -> str:
    raw, _, _, _ = classify_payload(payload)
    return raw if raw is not None else "[redacted socStatus]"


@dataclass
class ManufacturerSocStatus:
    """Process-local observation scoped to device and broker, under State.lock."""
    context: tuple | None = field(default=None, repr=False)
    timeout_s: int = 90
    live: tuple | None = field(default=None, repr=False)
    retained_seen: bool = False
    changed_epoch_s: float | None = None
    watermark: float | None = None

    def configure(self, cfg):
        context = (cfg.get("DEVICE_ID"), str(cfg.get("MQTT_BROKER", "")), str(cfg.get("MQTT_PORT", "")))
        if context != self.context:
            self.reset()
            self.context = context
        # Reuse the already configured MQTT observation timeout, not a new
        # control condition or an extra device poll.
        try:
            timeout = int(cfg.get("ZENDURE_MQTT_CRITICAL_GROUP_STALE_SECONDS", cfg.get("ZENDURE_POWER_STALE_TIMEOUT_SECONDS", 90)))
        except (TypeError, ValueError, OverflowError):
            timeout = 0
        self.timeout_s = timeout if 0 < timeout <= 3600 else 0

    def reset(self):
        self.live = None
        self.retained_seen = False
        self.changed_epoch_s = None
        self.watermark = None

    def observe(self, payload, *, retained, epoch_s, receipt, now, connected, connect_receipt):
        if not connected or not self.context or not self.context[0]:
            return False
        if any(not isinstance(v, (int,float)) or isinstance(v,bool) or not math.isfinite(v) for v in (epoch_s, receipt, now)):
            return False
        if receipt < 0 or now < receipt or (connect_receipt is not None and receipt < connect_receipt):
            return False
        if self.watermark is not None and receipt <= self.watermark:
            return False
        self.watermark = receipt
        if retained:
            self.retained_seen = True
            return True
        observation = classify_payload(payload)
        if self.live is None or self.live[0] != observation:
            self.changed_epoch_s = epoch_s
        self.live = (observation, receipt, epoch_s)
        return True

    def snapshot(self, now, connected, bound_device):
        result = {"status": "UNKNOWN", "validity": "MISSING", "source": None,
                  "raw": None, "raw_redacted": False, "fresh": False,
                  "observed_at_epoch_s": None, "age_s": None, "changed_at_epoch_s": None,
                  "mapping_provenance": "NO_VERIFIED_DEVICE_FIRMWARE_MAPPING", "payload_evidence": None,
                  "retained_seen": False, "history_status": "UNKNOWN_HISTORY", "diagnostic_only": True}
        if not self.context or not self.context[0] or self.context[0] != bound_device:
            return result
        if not connected:
            result["validity"] = "DISCONNECTED"
            return result
        result["retained_seen"] = self.retained_seen
        if self.live is None:
            if self.retained_seen:
                result.update(validity="RETAINED_ONLY", source="MQTT")
            return result
        (raw, quality, redacted, evidence), receipt, epoch = self.live
        age = now - receipt
        fresh = math.isfinite(age) and 0 <= age <= self.timeout_s and self.timeout_s > 0
        result.update(validity=quality if fresh else "STALE", source="MQTT", raw=raw,
                      raw_redacted=redacted, fresh=fresh, observed_at_epoch_s=epoch,
                      age_s=round(age, 3) if math.isfinite(age) and age >= 0 else None,
                      changed_at_epoch_s=self.changed_epoch_s, payload_evidence=evidence)
        return result


# This is a diagnostic projection, not a second source of device state. The
# current release has no verified mapping, so even a fresh raw token is UNKNOWN.
_VALIDITIES = {"MISSING", "DISCONNECTED", "RETAINED_ONLY", "STALE", "UNMAPPED", "INVALID"}
_VALIDITY_LABELS = {"MISSING": "Keine Beobachtung", "DISCONNECTED": "Broker getrennt",
                    "RETAINED_ONLY": "Nur Retained", "STALE": "Nicht aktuell",
                    "UNMAPPED": "Mapping unbelegt", "INVALID": "Ungültige Beobachtung"}


def diagnostic_view(snapshot):
    """Bounded public/journal projection. Do not infer a historical series."""
    value = snapshot if isinstance(snapshot, dict) else {}
    quality = value.get("validity")
    if not isinstance(quality, str) or quality not in _VALIDITIES:
        quality = "MISSING"
    raw = value.get("raw")
    raw = raw if isinstance(raw, str) and (raw == "idle" or _SMALL_INTEGER.fullmatch(raw)) else None
    source = "MQTT" if value.get("source") == "MQTT" and quality not in ("MISSING", "DISCONNECTED") else None

    def finite(key):
        item = value.get(key)
        return item if isinstance(item, (int, float)) and not isinstance(item, bool) and 0 <= item <= 253402300799 and math.isfinite(item) else None

    age, epoch = finite("age_s"), finite("observed_at_epoch_s")
    if source != "MQTT" or quality == "RETAINED_ONLY" or epoch is None or age is None:
        raw, age, epoch = None, None, None
        if quality in ("UNMAPPED", "INVALID", "STALE"):
            quality, source = "MISSING", None
    fresh = quality in ("UNMAPPED", "INVALID") and value.get("fresh") is True and epoch is not None
    if quality in ("UNMAPPED", "INVALID") and not fresh:
        quality = "STALE"
    if quality == "INVALID":
        raw = None
    return {"status": "UNKNOWN", "validity": quality, "source": source, "raw": raw,
            "raw_redacted": epoch is not None and raw is None,
            "fresh": fresh, "age_s": age, "observed_at_epoch_s": epoch,
            "mapping_provenance": "NO_VERIFIED_DEVICE_FIRMWARE_MAPPING",
            "payload_evidence": "FIELD_TOKEN_REPORTED_20261112" if raw == "idle" else None,
            "history_status": "UNKNOWN_HISTORY", "diagnostic_only": True,
            "label": "Unbekannt · " + _VALIDITY_LABELS[quality]}
