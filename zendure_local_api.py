# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 Eduard Fuchs <info@eduardfuchs.de>
#
# This file is part of Zendure Energy Controller.
# See LICENSE, NOTICE and DISCLAIMER.md for license, attribution and warranty information.

from __future__ import annotations

import math
import threading
import time
from collections import Counter
from contextlib import contextmanager
from dataclasses import dataclass, replace
from decimal import Decimal, InvalidOperation
from typing import Any, Dict, Optional, Tuple

import requests

from measurement import telemetry_int


WORKER_DISABLED = "DISABLED"
WORKER_IDLE = "IDLE"
WORKER_REQUESTING = "REQUESTING"
WORKER_BACKOFF = "BACKOFF"
WORKER_STOPPING = "STOPPING"
WORKER_STOPPED = "STOPPED"


def _safe_int(value: Any, *, minimum=None, maximum=None) -> Optional[int]:
    return telemetry_int(value, minimum=minimum, maximum=maximum)


def _strict_command_int(value: Any, allowed: Optional[Tuple[int, ...]] = None) -> Optional[int]:
    """Read a nonnegative integral command value without rounding/coercion.

    Keep the existing numeric transport range; this is validity, not a device cap.
    Unlike general telemetry conversion, bools and fractional values cannot
    attest to a discrete mode or an exact limit.
    """
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        return None
    try:
        number = Decimal(str(value).strip())
        if (not number.is_finite() or not math.isfinite(float(number))
                or number < 0 or number != number.to_integral_value()):
            return None
        result = int(number)
    except (InvalidOperation, ValueError, TypeError, OverflowError):
        return None
    return result if allowed is None or result in allowed else None


def _strict_command_ac_mode(value: Any) -> Any:
    if isinstance(value, str) and value.strip() in ("Input mode", "Output mode"):
        return value.strip()
    return _strict_command_int(value, (1, 2))


def _safe_float(value: Any) -> Optional[float]:
    if value is None:
        return None
    try:
        return float(value)
    except Exception:
        return None


@dataclass(frozen=True)
class ZendureLocalApiConfigSnapshot:
    generation: int
    use_for_telemetry: bool
    local_ip: str
    poll_interval_s: float
    configured_timeout_s: float
    effective_timeout_s: float
    error_backoff_s: float
    soc_priority: str
    fallback_only: bool
    device_id: str

    @property
    def enabled(self) -> bool:
        return bool(self.use_for_telemetry and self.local_ip)

    @classmethod
    def from_config(cls, config: Dict[str, Any], generation: int) -> "ZendureLocalApiConfigSnapshot":
        configured_timeout = max(0.2, float(config.get("ZENDURE_LOCAL_API_TIMEOUT_SECONDS", 5) or 5))
        timeout_cap = max(0.2, float(config.get("ZENDURE_LOCAL_API_CONTROL_TIMEOUT_CAP_SECONDS", 1.5) or 1.5))
        return cls(
            generation=int(generation),
            use_for_telemetry=bool(config.get("ZENDURE_LOCAL_API_USE_FOR_TELEMETRY", False)),
            local_ip=str(config.get("ZENDURE_LOCAL_IP", "") or "").strip(),
            poll_interval_s=max(1.0, float(config.get("ZENDURE_LOCAL_API_POLL_INTERVAL_SECONDS", 5) or 5)),
            configured_timeout_s=configured_timeout,
            effective_timeout_s=max(0.2, min(configured_timeout, timeout_cap)),
            error_backoff_s=max(0.0, float(config.get("ZENDURE_LOCAL_API_ERROR_BACKOFF_SECONDS", 30) or 0)),
            soc_priority=str(config.get("ZENDURE_LOCAL_API_SOC_PRIORITY", "properties_first") or "properties_first"),
            fallback_only=bool(config.get("ZENDURE_LOCAL_API_TELEMETRY_FALLBACK_ONLY", True)),
            device_id=str(config.get("DEVICE_ID", "") or ""),
        )

    def as_request_config(self) -> Dict[str, Any]:
        return {
            "ZENDURE_LOCAL_IP": self.local_ip,
            "ZENDURE_LOCAL_API_TIMEOUT_SECONDS": self.configured_timeout_s,
            "ZENDURE_LOCAL_API_CONTROL_TIMEOUT_CAP_SECONDS": self.effective_timeout_s,
        }


@dataclass(frozen=True)
class ZendurePackSnapshot:
    pack_sn: str
    temperature_c: Optional[float] = None
    temperature_raw: Any = None
    power_w: Optional[int] = None
    soc_percent: Optional[int] = None
    state: Any = None
    present_metric_properties: Tuple[str, ...] = ()


@dataclass(frozen=True)
class ZendureLocalApiSuccessfulData:
    device_sn: str
    electric_level: Optional[int]
    pack_soc_level: Optional[int]
    selected_api_soc: Optional[int]
    pack_input_power_w: Optional[int]
    output_home_power_w: Optional[int]
    grid_input_power_w: Optional[int]
    output_pack_power_w: Optional[int]
    grid_off_power_w: Optional[int]
    solar_input_power_w: Optional[int]
    smart_mode: Optional[int]
    ac_mode: Any
    input_limit_w: Optional[int]
    output_limit_w: Optional[int]
    inverse_max_power_w: Optional[int]
    charge_max_limit_w: Optional[int]
    grid_off_mode: Any
    headunit_temperature_c: Optional[float]
    headunit_temperature_raw: Any
    packs: Tuple[ZendurePackSnapshot, ...]
    parse_warnings: Tuple[str, ...]
    # Only an explicit, fully parsed inventory can prove absence of a pack.
    pack_inventory_complete: bool = False
    # Explicitly present, invalid raw properties are not absent observations.
    invalid_telemetry_properties: Tuple[str, ...] = ()
    # First-pack identity is distinct from an omitted SOC field.
    first_pack_soc_identity: Optional[str] = None
    pack_data_present: bool = False
    command_stamp: Optional[Tuple[int,int,bool]] = None
    command_stamp_error: str = ""
    http_device_issue: str = ""
    http_active_register: Optional[Tuple[str, int, int]] = None


@dataclass(frozen=True)
class ZendureLocalApiSnapshot:
    snapshot_sequence: int = 0
    data_success_sequence: int = 0
    config_generation: int = 0
    worker_state: str = WORKER_DISABLED
    latest_attempt_ok: Optional[bool] = None
    last_attempt_wall_epoch: Optional[float] = None
    last_attempt_monotonic: Optional[float] = None
    last_success_wall_epoch: Optional[float] = None
    last_success_monotonic: Optional[float] = None
    request_duration_ms: Optional[float] = None
    consecutive_error_count: int = 0
    backoff_until_monotonic: Optional[float] = None
    latest_error_code: str = "NONE"
    latest_error_text: str = ""
    latest_parse_warning_count: int = 0
    successful_data: Optional[ZendureLocalApiSuccessfulData] = None
    successful_data_config_generation: int = 0
    # Start of this exact successful report, not the most recent attempt.
    last_success_request_started_monotonic: Optional[float] = None

    def backoff_remaining_s(self, now_monotonic: Optional[float] = None) -> float:
        if self.backoff_until_monotonic is None:
            return 0.0
        now = time.monotonic() if now_monotonic is None else float(now_monotonic)
        return max(0.0, float(self.backoff_until_monotonic) - now)

    @property
    def parse_warning_count(self) -> int:
        return max(0, int(self.latest_parse_warning_count or 0))


class ZendureLocalApiClient:
    """Read-only HTTP transport for the local Zendure API.

    RC18 keeps the historical synchronous methods for the manual diagnostic
    endpoint and regression tests. The live controller uses ``fetch_report_once``
    exclusively from ``ZendureLocalApiWorker``; therefore the transport session
    is never shared between controller and worker threads.
    """

    def __init__(self) -> None:
        self.session = requests.Session()
        # Legacy synchronous scheduling state. The RC18 worker does not use it.
        self.last_poll_epoch: Optional[float] = None
        self.backoff_until_epoch: Optional[float] = None
        self.consecutive_error_count: int = 0

    @staticmethod
    def effective_timeout(config: Dict[str, Any]) -> float:
        configured_timeout = float(config.get("ZENDURE_LOCAL_API_TIMEOUT_SECONDS", 5) or 5)
        timeout_cap = float(config.get("ZENDURE_LOCAL_API_CONTROL_TIMEOUT_CAP_SECONDS", 1.5) or 1.5)
        return max(0.2, min(configured_timeout, timeout_cap))

    def should_poll(self, config: Dict[str, Any]) -> bool:
        if not config.get("ZENDURE_LOCAL_API_USE_FOR_TELEMETRY", False):
            return False
        if not str(config.get("ZENDURE_LOCAL_IP", "")).strip():
            return False
        now = time.time()
        if self.backoff_until_epoch is not None and now < self.backoff_until_epoch:
            return False
        interval = max(1, int(config.get("ZENDURE_LOCAL_API_POLL_INTERVAL_SECONDS", 5)))
        if self.last_poll_epoch is None:
            return True
        return (now - self.last_poll_epoch) >= interval

    def fetch_report_once(self, config: Dict[str, Any]) -> Dict[str, Any]:
        ip = str(config.get("ZENDURE_LOCAL_IP", "") or "").strip()
        if not ip:
            raise RuntimeError("ZENDURE_LOCAL_IP ist leer")
        url = f"http://{ip}/properties/report"
        response = self.session.get(url, timeout=self.effective_timeout(config))
        response.raise_for_status()
        try:
            payload = response.json()
        except Exception as exc:
            raise RuntimeError("Ungültige JSON-Antwort der lokalen API") from None
        if not isinstance(payload, dict):
            raise RuntimeError("Ungültige JSON-Struktur der lokalen API: Objekt erwartet")
        return payload

    def fetch_report(self, config: Dict[str, Any]) -> Dict[str, Any]:
        self.last_poll_epoch = time.time()
        try:
            payload = self.fetch_report_once(config)
        except Exception:
            self._register_failure(config)
            raise
        self.consecutive_error_count = 0
        self.backoff_until_epoch = None
        return payload

    def _register_failure(self, config: Dict[str, Any]) -> None:
        self.consecutive_error_count += 1
        backoff = max(0, int(config.get("ZENDURE_LOCAL_API_ERROR_BACKOFF_SECONDS", 30) or 0))
        if backoff > 0:
            self.backoff_until_epoch = time.time() + backoff

    def recreate_session(self) -> None:
        try:
            self.session.close()
        except Exception:
            pass
        self.session = requests.Session()

    def close_session(self) -> None:
        try:
            self.session.close()
        except Exception:
            pass


class ZendureLocalApiWorker:
    """Single-threaded, latest-only worker for ``/properties/report``.

    The worker performs HTTP and parsing only. It never writes ControllerState,
    publishes MQTT commands or performs controller decisions.
    """

    def __init__(self, client: ZendureLocalApiClient, config: Dict[str, Any]) -> None:
        self._client = client
        self._config_lock = threading.Lock()
        self._snapshot_lock = threading.Lock()
        self._config = ZendureLocalApiConfigSnapshot.from_config(config, generation=1)
        initial_state = WORKER_IDLE if self._config.enabled else WORKER_DISABLED
        self._snapshot = ZendureLocalApiSnapshot(
            config_generation=self._config.generation,
            worker_state=initial_state,
        )
        self._stop = threading.Event()
        self._wake = threading.Event()
        self._after_write = threading.Event()
        self._thread: Optional[threading.Thread] = None

    @property
    def config_generation(self) -> int:
        with self._config_lock:
            return self._config.generation

    def current_config(self) -> ZendureLocalApiConfigSnapshot:
        with self._config_lock:
            return self._config

    @contextmanager
    def admission_context(self):
        """Fence an in-memory consumer commit against config/stop changes.

        The caller must not perform network or file I/O while holding this
        guard. No request is ever performed under the config lock.
        """
        with self._config_lock:
            yield self._config, not self._stop.is_set()

    def start(self) -> None:
        with self._config_lock:
            if self._thread is not None and self._thread.is_alive():
                return
            # Restart after an unexpected termination also revokes the old
            # report context. Normal stop already advanced the generation.
            if self._thread is not None and not self._stop.is_set():
                self._config = replace(self._config, generation=self._config.generation + 1)
            self._stop.clear()
            self._wake.clear()
            self._thread = threading.Thread(
                target=self._run,
                name="zec-zendure-local-api",
                daemon=True,
            )
            self._thread.start()

    def is_alive(self) -> bool:
        return bool(self._thread is not None and self._thread.is_alive())

    def request_stop(self) -> None:
        with self._config_lock:
            if not self._stop.is_set():
                self._stop.set()
                self._config = replace(self._config, generation=self._config.generation + 1)
        self._wake.set()

    def join(self, timeout: Optional[float] = None) -> None:
        if self._thread is not None:
            self._thread.join(timeout=timeout)

    def join_timeout_s(self) -> float:
        cfg = self.current_config()
        return max(1.0, min(3.0, float(cfg.effective_timeout_s) + 0.75))

    def update_config(self, config: Dict[str, Any]) -> int:
        with self._config_lock:
            current = self._config
            candidate = ZendureLocalApiConfigSnapshot.from_config(config, generation=current.generation)
            if replace(candidate, generation=0) == replace(current, generation=0):
                return current.generation
            self._config = replace(candidate, generation=current.generation + 1)
            generation = self._config.generation
        self._wake.set()
        return generation

    def refresh_after_write(self) -> None:
        """Coalesce requests for a report that starts after the last operation."""
        self._after_write.set()
        self._wake.set()

    def latest_snapshot(self) -> ZendureLocalApiSnapshot:
        with self._snapshot_lock:
            return self._snapshot

    def _publish(self, **changes: Any) -> ZendureLocalApiSnapshot:
        with self._snapshot_lock:
            current = self._snapshot
            changes["snapshot_sequence"] = current.snapshot_sequence + 1
            self._snapshot = replace(current, **changes)
            return self._snapshot

    def _get_config(self) -> ZendureLocalApiConfigSnapshot:
        with self._config_lock:
            return self._config

    def _wait(self, timeout_s: float) -> None:
        if timeout_s <= 0:
            return
        self._wake.wait(timeout=max(0.01, float(timeout_s)))
        self._wake.clear()

    def _run(self) -> None:
        cfg = self._get_config()
        active_generation = cfg.generation
        active_ip = cfg.local_ip
        next_poll_monotonic = time.monotonic()
        self._publish(
            config_generation=cfg.generation,
            worker_state=WORKER_IDLE if cfg.enabled else WORKER_DISABLED,
            latest_error_code="NONE",
            latest_error_text="",
        )
        try:
            while not self._stop.is_set():
                cfg = self._get_config()
                if cfg.generation != active_generation:
                    if cfg.local_ip != active_ip:
                        self._client.recreate_session()
                    active_generation = cfg.generation
                    active_ip = cfg.local_ip
                    next_poll_monotonic = time.monotonic()

                if not cfg.enabled:
                    snap = self.latest_snapshot()
                    if snap.worker_state != WORKER_DISABLED or snap.config_generation != cfg.generation:
                        self._publish(
                            config_generation=cfg.generation,
                            worker_state=WORKER_DISABLED,
                            latest_error_code="NONE",
                            latest_error_text="",
                            backoff_until_monotonic=None,
                        )
                    self._wait(1.0)
                    continue

                now_monotonic = time.monotonic()
                snap = self.latest_snapshot()
                backoff_until = snap.backoff_until_monotonic
                if backoff_until is not None and now_monotonic < backoff_until:
                    if snap.worker_state != WORKER_BACKOFF:
                        self._publish(worker_state=WORKER_BACKOFF, config_generation=cfg.generation)
                    self._wait(min(1.0, backoff_until - now_monotonic))
                    continue

                # Respect disabled state, backoff and shutdown even after a write.
                if self._after_write.is_set():
                    self._after_write.clear()
                    next_poll_monotonic = now_monotonic
                if now_monotonic < next_poll_monotonic:
                    if snap.worker_state not in {WORKER_IDLE, WORKER_BACKOFF}:
                        self._publish(worker_state=WORKER_IDLE, config_generation=cfg.generation)
                    self._wait(min(1.0, next_poll_monotonic - now_monotonic))
                    continue

                request_cfg = cfg
                request_generation = cfg.generation
                self._publish(worker_state=WORKER_REQUESTING, config_generation=request_generation)
                started_wall = time.time()
                started_monotonic = time.monotonic()
                try:
                    payload = self._client.fetch_report_once(request_cfg.as_request_config())
                    parsed = parse_local_api_report(payload, request_cfg)
                    finished_wall = time.time()
                    finished_monotonic = time.monotonic()
                    duration_ms = (finished_monotonic - started_monotonic) * 1000.0
                    with self._config_lock:
                        current_cfg = self._config
                        if current_cfg.generation != request_generation:
                            self._publish(
                                config_generation=current_cfg.generation,
                                worker_state=WORKER_IDLE if current_cfg.enabled else WORKER_DISABLED,
                                latest_attempt_ok=False,
                                last_attempt_wall_epoch=finished_wall,
                                last_attempt_monotonic=finished_monotonic,
                                request_duration_ms=duration_ms,
                                latest_error_code="SUPERSEDED_CONFIG",
                                latest_error_text="Ergebnis wegen neuer Configgeneration verworfen.",
                                latest_parse_warning_count=0,
                                backoff_until_monotonic=None,
                            )
                            next_poll_monotonic = finished_monotonic
                            continue
                        prior = self.latest_snapshot()
                        self._publish(
                            config_generation=request_generation,
                            worker_state=WORKER_IDLE,
                            latest_attempt_ok=True,
                            last_attempt_wall_epoch=finished_wall,
                            last_attempt_monotonic=finished_monotonic,
                            last_success_wall_epoch=finished_wall,
                            last_success_monotonic=finished_monotonic,
                            last_success_request_started_monotonic=started_monotonic,
                            request_duration_ms=duration_ms,
                            consecutive_error_count=0,
                            backoff_until_monotonic=None,
                            latest_error_code="NONE",
                            latest_error_text="",
                            latest_parse_warning_count=len(parsed.parse_warnings),
                            successful_data=parsed,
                            successful_data_config_generation=request_generation,
                            data_success_sequence=prior.data_success_sequence + 1,
                        )
                        next_poll_monotonic = finished_monotonic + request_cfg.poll_interval_s
                except Exception as exc:
                    finished_wall = time.time()
                    finished_monotonic = time.monotonic()
                    duration_ms = (finished_monotonic - started_monotonic) * 1000.0
                    with self._config_lock:
                        current_cfg = self._config
                        if current_cfg.generation != request_generation:
                            self._publish(
                                config_generation=current_cfg.generation,
                                worker_state=WORKER_IDLE if current_cfg.enabled else WORKER_DISABLED,
                                latest_attempt_ok=False,
                                last_attempt_wall_epoch=finished_wall,
                                last_attempt_monotonic=finished_monotonic,
                                request_duration_ms=duration_ms,
                                latest_error_code="SUPERSEDED_CONFIG",
                                latest_error_text="Fehler eines veralteten Requests verworfen.",
                                latest_parse_warning_count=0,
                                backoff_until_monotonic=None,
                            )
                            next_poll_monotonic = finished_monotonic
                            continue
                        prior = self.latest_snapshot()
                        errors = prior.consecutive_error_count + 1
                        backoff_until = (
                            finished_monotonic + request_cfg.error_backoff_s
                            if request_cfg.error_backoff_s > 0
                            else None
                        )
                        self._publish(
                            config_generation=request_generation,
                            worker_state=WORKER_BACKOFF if backoff_until is not None else WORKER_IDLE,
                            latest_attempt_ok=False,
                            last_attempt_wall_epoch=finished_wall,
                            last_attempt_monotonic=finished_monotonic,
                            request_duration_ms=duration_ms,
                            consecutive_error_count=errors,
                            backoff_until_monotonic=backoff_until,
                            latest_error_code=classify_local_api_error(exc),
                            latest_error_text=local_api_error_description(classify_local_api_error(exc)),
                            latest_parse_warning_count=0,
                        )
                        next_poll_monotonic = finished_monotonic + request_cfg.poll_interval_s
        finally:
            self._publish(worker_state=WORKER_STOPPING)
            self._client.close_session()
            self._publish(worker_state=WORKER_STOPPED)


def classify_local_api_error(exc: Exception) -> str:
    if isinstance(exc, requests.Timeout):
        return "TIMEOUT"
    if isinstance(exc, requests.ConnectionError):
        return "CONNECTION_ERROR"
    if isinstance(exc, requests.HTTPError):
        return "HTTP_ERROR"
    text = str(exc).lower()
    if "json" in text:
        return "JSON_ERROR"
    return "REQUEST_ERROR"


def local_api_error_description(code: str) -> str:
    """Public diagnostics never carry arbitrary exception or response text."""
    return {
        "TIMEOUT": "Zeitüberschreitung der lokalen API.",
        "CONNECTION_ERROR": "Verbindung zur lokalen API fehlgeschlagen.",
        "HTTP_ERROR": "Lokale API meldet einen HTTP-Fehler.",
        "JSON_ERROR": "Ungültige JSON-Antwort der lokalen API.",
        "REQUEST_ERROR": "Abruf der lokalen API fehlgeschlagen.",
    }.get(code, "Abruf der lokalen API fehlgeschlagen.")


def redact_local_api_diagnostic_report(value: Any) -> Any:
    """Manual local report: keep measurements/identities, suppress credential fields.

    Not a general-purpose free-text secret scanner or public export contract.
    """
    if isinstance(value, dict):
        result = {}
        for key, item in value.items():
            normalized = str(key).lower().replace("_", "").replace("-", "")
            if normalized in {"username", "mqttuser", "user", "pwd", "auth", "authorization"} or any(
                token in normalized for token in ("password", "passwd", "secret", "token", "apikey", "privatekey", "credential")
            ):
                result[key] = None
            else:
                result[key] = redact_local_api_diagnostic_report(item)
        return result
    if isinstance(value, list):
        return [redact_local_api_diagnostic_report(item) for item in value]
    return value


def local_api_identity_status(received_sn: Any, expected_device_id: Any) -> str:
    """Validate the self-reported SN against the explicit configured identity.

    A configured address or expected identifier is not an identity observation.
    Status codes deliberately contain no serial numbers or payload contents.
    """
    if not isinstance(expected_device_id, str) or not expected_device_id.strip():
        return "EXPECTED_ID_MISSING"
    if not isinstance(received_sn, str) or not received_sn.strip():
        return "REPORTED_ID_MISSING_OR_INVALID"
    if received_sn != expected_device_id:
        return "DEVICE_ID_MISMATCH"
    return "MATCHED"


def parse_local_api_report(
    report: Dict[str, Any],
    config: ZendureLocalApiConfigSnapshot,
) -> ZendureLocalApiSuccessfulData:
    warnings = []
    props = report.get("properties", {}) if isinstance(report, dict) else {}
    if not isinstance(props, dict):
        warnings.append("properties_not_object")
        props = {}
    inventory_present = isinstance(report, dict) and isinstance(report.get("packData"), list)
    pack_data = report.get("packData", []) if isinstance(report, dict) else []
    if not isinstance(pack_data, list):
        warnings.append("packData_not_list")
        pack_data = []
    raw_headunit_sn = report.get("sn") if isinstance(report, dict) else None
    def pack_identity(pack):
        sn = pack.get("sn") if isinstance(pack, dict) else None
        return sn if (isinstance(sn, str) and sn.strip() and sn == sn.strip()
                      and sn != raw_headunit_sn and not any(c in sn for c in "/+#\x00")) else None
    # Check the full received inventory for ambiguity, not only the first 8 rows.
    identity_counts = Counter(sn for pack in pack_data if (sn := pack_identity(pack)) is not None)
    first_pack = pack_data[0] if pack_data and isinstance(pack_data[0], dict) else {}
    first_sn = pack_identity(first_pack)

    electric_level = _safe_int(props.get("electricLevel"), minimum=0, maximum=100)
    pack_soc = _safe_int(first_pack.get("socLevel"), minimum=0, maximum=100) if first_sn and identity_counts[first_sn] == 1 else None
    if config.soc_priority == "pack_first":
        api_soc = pack_soc if pack_soc is not None else electric_level
    else:
        api_soc = electric_level if electric_level is not None else pack_soc

    parsed_packs = []
    for idx, pack in enumerate(pack_data[:8]):
        if not isinstance(pack, dict):
            warnings.append(f"pack_{idx+1}_not_object")
            continue
        sn = pack_identity(pack)
        if sn is None or identity_counts[sn] != 1:
            warnings.append(f"pack_{idx+1}_identity_missing_invalid_or_duplicate")
            continue
        parsed_packs.append(ZendurePackSnapshot(
            pack_sn=sn,
            temperature_c=zendure_temp_to_celsius(pack.get("maxTemp")),
            temperature_raw=pack.get("maxTemp"),
            power_w=_safe_int(pack.get("power")),
            soc_percent=_safe_int(pack.get("socLevel"), minimum=0, maximum=100),
            state=pack.get("state"),
            present_metric_properties=tuple(key for key in ("power", "socLevel", "state", "maxTemp") if key in pack),
        ))
    if len(pack_data) > 8:
        warnings.append("pack_limit_8_applied")

    raw_sn = report.get("sn") if isinstance(report, dict) else None
    device_sn = raw_sn if isinstance(raw_sn, str) else ""
    identity = local_api_identity_status(device_sn, config.device_id)
    if identity != "MATCHED":
        warnings.insert(0, "identity_" + identity.lower())
    power = {key: _safe_int(props.get(key), minimum=0) for key in (
        "packInputPower", "outputHomePower", "gridInputPower", "outputPackPower", "gridOffPower", "solarInputPower")}
    invalid_telemetry = [key for key, value in power.items() if key in props and value is None]
    if "hyperTmp" in props and zendure_temp_to_celsius(props["hyperTmp"]) is None:
        invalid_telemetry.append("hyperTmp")
    if "electricLevel" in props and electric_level is None:
        invalid_telemetry.append("electricLevel")
    if "socLevel" in first_pack and pack_soc is None:
        invalid_telemetry.append("packSoc")
    warnings.extend("invalid_telemetry_property_" + key for key in invalid_telemetry)
    command = {
        "smartMode": _strict_command_int(props.get("smartMode"), (0, 1)),
        "acMode": _strict_command_ac_mode(props.get("acMode")),
        "inputLimit": _strict_command_int(props.get("inputLimit")),
        "outputLimit": _strict_command_int(props.get("outputLimit")),
        "inverseMaxPower": _strict_command_int(props.get("inverseMaxPower")),
        "chargeMaxLimit": _strict_command_int(props.get("chargeMaxLimit")),
        "gridOffMode": _strict_command_int(props.get("gridOffMode")),
    }
    for key, value in command.items():
        if key in props and props[key] is not None and value is None:
            warnings.append("invalid_command_property_" + key)
    warnings = tuple(str(item)[:160] for item in warnings[:16])
    from zen_http_command import command_stamp, precheck_reason, device_issue, active_register
    stamp, error = None, ""
    try:
        stamp = command_stamp(report, config.device_id)
    except (ValueError, KeyError, TypeError) as exc:
        error = precheck_reason(exc)
    return ZendureLocalApiSuccessfulData(
        device_sn=device_sn, command_stamp=stamp, command_stamp_error=error,
        http_device_issue=device_issue(props) if stamp else "",
        http_active_register=active_register(props) if stamp else None,
        electric_level=electric_level,
        pack_soc_level=pack_soc,
        selected_api_soc=api_soc,
        pack_input_power_w=power["packInputPower"],
        output_home_power_w=power["outputHomePower"],
        grid_input_power_w=power["gridInputPower"],
        output_pack_power_w=power["outputPackPower"],
        grid_off_power_w=power["gridOffPower"],
        solar_input_power_w=power["solarInputPower"],
        smart_mode=command["smartMode"],
        ac_mode=command["acMode"],
        input_limit_w=command["inputLimit"],
        output_limit_w=command["outputLimit"],
        inverse_max_power_w=command["inverseMaxPower"],
        charge_max_limit_w=command["chargeMaxLimit"],
        grid_off_mode=command["gridOffMode"],
        headunit_temperature_c=zendure_temp_to_celsius(props.get("hyperTmp")),
        headunit_temperature_raw=props.get("hyperTmp"),
        packs=tuple(parsed_packs),
        parse_warnings=warnings,
        pack_inventory_complete=inventory_present and len(parsed_packs) == len(pack_data),
        invalid_telemetry_properties=tuple(invalid_telemetry),
        first_pack_soc_identity=first_sn if first_sn and identity_counts[first_sn] == 1 else None,
        pack_data_present=isinstance(report, dict) and "packData" in report,
    )


def zendure_temp_to_celsius(value: Any) -> Optional[float]:
    """Normalize Zendure temperature values to Celsius."""
    if value is None or isinstance(value, bool) or not isinstance(value, (int, float, str)):
        return None
    try:
        raw = float(value)
    except Exception:
        return None
    if -40.0 <= raw <= 120.0:
        return round(raw, 1)
    if 250.0 <= raw <= 400.0:
        return round(raw - 273.15, 1)
    if 2500.0 <= raw <= 4000.0:
        return round((raw / 10.0) - 273.15, 1)
    return None
