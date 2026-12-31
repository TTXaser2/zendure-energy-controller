# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 Eduard Fuchs <info@eduardfuchs.de>
#
# ZEC-MEASUREMENT-V4 runtime writer. Since V12.13.0 this is the sole productive
# Measurement CSV writer; historical V3 compatibility exists only in offline tools.

import csv
from collections import deque
import hashlib
import json
import math
import os
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Optional, Tuple

from csv_logger import compute_config_control_hash, estimate_retention_hours, measurement_log_mode, resolve_log_target
from control_state_semantics import (
    control_intent as _shared_control_intent,
    derive_control_state,
    map_operating_mode as _shared_map_operating_mode,
    map_target_reason as _shared_map_target_reason,
)
from measurement_v4_contract import (
    EXTENDED_FIELDS,
    P0_PROTECTION_BOOL_FIELDS,
    P0_PROTECTION_NUMBER_FIELDS,
    P0_PROTECTION_TEXT_FIELDS,
    P0_PRE_COMMAND_TRUTH_STANDARD_HEADER,
    P0_PRE_COMMAND_TRUTH_EXTENDED_HEADER,
    P0_PRE_ISSUED_OBSERVATION_STANDARD_HEADER,
    P0_PRE_ISSUED_OBSERVATION_EXTENDED_HEADER,
    v18_3_header_for_profile,
    MISSING_REQUIRED_SOURCE_BITS,
    ROTATION_REASON_VALUES,
    STANDARD_HEADER,
    ZENDURE_MQTT_GROUP_BITS,
    header_for_profile,
    header_hash,
    rc10_header_for_profile,
    rc17_header_for_profile,
    rc16_header_for_profile,
    rc15_header_for_profile,
    rc14_header_for_profile,
    rc13_header_for_profile,
    rc12_header_for_profile,
    rc11_header_for_profile,
)
from command_lifecycle import BatchDispatchRecord, CommandPublishReceipt, DesiredCommandBatch
from version import APP_VERSION
from freshness import mqtt_current_diagnostic_evidence

CONTROL_SNAPSHOT_KEYS = [
    "MAX_CHARGE_POWER_W", "MAX_DISCHARGE_POWER_W", "MIN_SOC_PERCENT", "MAX_SOC_PERCENT",
    "MIN_COMMAND_CHANGE_W", "NIGHT_DISCHARGE_ENABLED", "NIGHT_DISCHARGE_POWER_W",
    "NIGHT_DISCHARGE_START", "NIGHT_DISCHARGE_END", "NIGHT_DISCHARGE_STOP_SOC_PERCENT",
    "NIGHT_START_HOUR", "NIGHT_START_MINUTE", "NIGHT_END_HOUR", "NIGHT_END_MINUTE",
    "CROSS_CHARGE_SIGNIFICANT_W", "SMA_DISCHARGE_BLOCK_W", "CROSS_CHARGE_ENABLED",
    "CROSS_CHARGE_RESERVE_W", "MIN_EFFECTIVE_SURPLUS_FOR_CHARGE_W", "SECOND_BATTERY_ENABLED",
    "SECOND_BATTERY_SOURCE_PROFILE", "SECOND_BATTERY_DISCHARGE_SIGN", "SECOND_BATTERY_STALE_BLOCK_CHARGE",
    "REST_SURPLUS_HARVEST_ENABLED", "HARVEST_FAST_CAPTURE_MODE", "SECOND_BATTERY_MAX_CHARGE_POWER_W",
    "REST_SURPLUS_MIN_EXPORT_W", "REST_SURPLUS_ENTRY_CONFIRM_SECONDS",
    "HARVEST_HIGH_SMA_SOC_ENABLED", "HARVEST_HIGH_SMA_SOC_ENTER_PERCENT",
    "HARVEST_HIGH_SMA_SOC_EXIT_PERCENT", "HARVEST_HIGH_SMA_SOC_MIN_EXPORT_W",
    "HARVEST_HIGH_SMA_SOC_ENTRY_CONFIRM_SECONDS", "HARVEST_HIGH_SMA_SOC_HOLD_SECONDS",
    "HARVEST_SMA_FULL_SOC_PERCENT", "HARVEST_PRIMARY_CHARGE_FLOOR_RATIO",
    "HARVEST_PRIMARY_CHARGE_FLOOR_W", "HARVEST_PRIMARY_CHARGE_RESTART_RATIO",
    "HARVEST_PRIMARY_CHARGE_RESTART_W", "HARVEST_PRIMARY_CHARGE_NEAR_LIMIT_RATIO",
    "HARVEST_PRIMARY_CHARGE_NEAR_LIMIT_W", "HARVEST_HIGH_SMA_SOC_TIME_PROFILE_ENABLED",
    "HARVEST_PRIMARY_CHARGE_TARGET_SHARE_MORNING", "HARVEST_PRIMARY_CHARGE_TARGET_SHARE_MIDDAY",
    "HARVEST_PRIMARY_CHARGE_TARGET_SHARE_AFTERNOON", "HARVEST_CAPACITY_WEIGHTING_MODE",
    "ZENDURE_BATTERY_CAPACITY_KWH",
    "SECOND_BATTERY_CHARGE_SATURATION_MARGIN_W",
    "COMMAND_RESYNC_ON_MQTT_RECOVERY_ALWAYS", "COMMAND_RESYNC_STALE_MIN_SECONDS",
    "COMMAND_RESYNC_STALE_MIN_CYCLES", "COMMAND_RESYNC_COOLDOWN_SECONDS",
    "COMMAND_EFFECT_MIN_TARGET_W", "COMMAND_EFFECT_MIN_W", "COMMAND_EFFECT_TOLERANCE_W",
    "COMMAND_EFFECT_TOLERANCE_PERCENT",
    "COMMAND_EFFECT_TIMEOUT_SECONDS", "COMMAND_NEUTRALIZATION_TIMEOUT_SECONDS",
    "COMMAND_EFFECT_FORCE_RESEND_SECONDS",
    "ZENDURE_COMMAND_STATE_FRESH_SECONDS", "ZENDURE_SMART_MODE_RETRY_SECONDS",
    "ZENDURE_COMMAND_STATE_RETRY_SECONDS",
    "GRID_METER_SOURCE", "SMA_ENERGY_METER_GROUP", "SMA_ENERGY_METER_PORT",
    "SMA_ENERGY_METER_INTERFACE", "SMA_ENERGY_METER_SUSY_ID",
    "SMA_ENERGY_METER_SERIAL", "SMA_ENERGY_METER_STALE_TIMEOUT_SECONDS",
    "SMA_ENERGY_METER_SOCKET_MODE", "SMA_ENERGY_METER_PACKET_GAP_WARN_SECONDS",
]

MQTT_GROUP_ALIASES = {
    "soc": "ZENDURE_SOC",
    "headunit_power": "ZENDURE_HEADUNIT_POWER",
    "pack_data": "ZENDURE_PACK_DATA",
    "packdata": "ZENDURE_PACK_DATA",
    "limit_state": "ZENDURE_LIMIT_STATE",
    "device_state": "ZENDURE_DEVICE_STATE",
    "command_feedback": "ZENDURE_COMMAND_FEEDBACK",
    "command_state": "ZENDURE_COMMAND_FEEDBACK",
    "temperature": "ZENDURE_TEMPERATURES",
    "temperatures": "ZENDURE_TEMPERATURES",
}

MISSING_SOURCE_ALIASES = {
    "grid": "GRID_POWER",
    "grid_power": "GRID_POWER",
    "soc": "ZENDURE_SOC",
    "zendure_soc": "ZENDURE_SOC",
    "mqtt_command_path": "ZENDURE_MQTT_COMMAND_PATH",
    "zendure_actual_power": "ZENDURE_ACTUAL_POWER",
    "second_battery": "SECOND_BATTERY_POWER",
    "second_battery_power": "SECOND_BATTERY_POWER",
    "pv": "PV_POWER",
    "pv_power": "PV_POWER",
    "house": "HOUSE_POWER",
    "house_power": "HOUSE_POWER",
    "config": "CONFIG_CONTROL",
    "config_control": "CONFIG_CONTROL",
}


def _now_utc() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _safe_float(value: Any) -> Optional[float]:
    if value in (None, ""):
        return None
    try:
        return float(value)
    except Exception:
        return None


def _safe_int(value: Any) -> Optional[int]:
    if value in (None, ""):
        return None
    try:
        return int(float(value))
    except Exception:
        return None


def _round1(value: Any) -> Any:
    number = _safe_float(value)
    if number is None:
        return ""
    return round(number, 1)


def _first_non_empty(*values: Any) -> Any:
    for value in values:
        if value not in (None, ""):
            return value
    return ""

def _bool01(value: Any) -> str:
    if value in (None, ""):
        return ""
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered in {"1", "true", "yes", "ja", "on"}:
            return "1"
        if lowered in {"0", "false", "no", "nein", "off"}:
            return "0"
        return ""
    return "1" if bool(value) else "0"


def _json_compact(value: Any) -> str:
    if value in (None, ""):
        return ""
    if isinstance(value, str):
        return value
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


_DISPATCH_TRUTH_VALUES = frozenset({
    "TRUNCATED", "UNBOUND_LOCAL_COUNT", "LOCAL_FAILURE_OR_UNKNOWN",
    "MULTIPLE_OPERATIONS", "SUPPRESSED", "NO_OPERATION", "LOCAL_POWER_ACCEPTED",
    "NO_UNAMBIGUOUS_POWER_OPERATION",
})


def _dispatch_measurement_evidence(row: Dict[str, Any]) -> Tuple[str, str, str]:
    """Project bounded local receipts, never a device ACK or an effect claim.

    Keep original typed payloads, ordering and identities; deliberately omit
    free-form desired reason and any private routing/configuration context.
    Invalid/truncated evidence cannot authorize a scalar issued value.
    """
    session = row.get("command_dispatch_session_id")
    truth = row.get("command_dispatch_truth")
    records = row.get("command_dispatch_records")
    if session is None and truth is None and records is None:
        return "", "", ""  # legacy/unknown, not no operation
    if not isinstance(session, str) or len(session) != 32 or any(c not in "0123456789abcdef" for c in session):
        return "", "INVALID_EVIDENCE", ""
    if not isinstance(truth, str) or truth not in _DISPATCH_TRUTH_VALUES:
        return session, "INVALID_EVIDENCE", ""
    if not isinstance(records, list) or len(records) > 32:
        return session, "INVALID_EVIDENCE", ""
    # Only the actual producer's typed local operation fields are admitted.
    def number(value):
        return type(value) is int and abs(value) <= 2**64 - 1
    def optional_number(value):
        return value is None or number(value)
    projected = []
    try:
        for record in records:
            desired = record["desired"]
            selected = {k: desired[k] for k in ("sequence_id", "intent", "smart_mode", "ac_mode",
                "input_limit_w", "output_limit_w", "signed_target_w", "safety_relevant", "created_epoch")}
            if (selected["intent"] not in ("CHARGE", "DISCHARGE", "NEUTRALIZE", "IDLE")
                    or selected["ac_mode"] not in ("Input mode", "Output mode")
                    or not all(number(selected[k]) for k in ("sequence_id", "smart_mode", "input_limit_w", "output_limit_w", "signed_target_w"))
                    or type(selected["safety_relevant"]) is not bool
                    or type(selected["created_epoch"]) not in (int, float)
                    or not math.isfinite(selected["created_epoch"])):
                raise ValueError("desired")
            dispatch_id = record["dispatch_sequence_id"]
            event_id = record["event_id"]
            kind = record["publish_kind"]
            if (not number(dispatch_id) or not optional_number(event_id)
                    or kind not in ("normal", "resync", "neutralization", "http_counter_stop", "late_effect_guard", "late_effect_guard_resync")):
                raise ValueError("identity")
            receipts = record["receipts"]
            if not isinstance(receipts, (list, tuple)) or not 1 <= len(receipts) <= 4:
                raise ValueError("receipts")
            projected_receipts = []
            for receipt in receipts:
                data = {k: receipt[k] for k in ("field", "value", "status", "attempted", "rc",
                    "started_monotonic_ns", "finished_monotonic_ns", "connection_generation", "headunit_generation", "dispatch_sequence_id")}
                field, value = data["field"], data["value"]
                valid_payload = ((field in ("input_limit", "output_limit") and number(value) and value >= 0)
                    or (field == "smart_mode" and value == "ON")
                    or (field == "ac_mode" and value in ("Input mode", "Output mode")))
                if (not valid_payload or data["status"] not in ("LOCAL_ACCEPTED", "LOCAL_REJECTED", "OUTCOME_UNKNOWN", "SUPPRESSED_IDENTICAL_LOCAL", "SUPPRESSED_MIN_DELTA")
                        or type(data["attempted"]) is not bool or not optional_number(data["rc"])
                        or not all(number(data[k]) for k in ("started_monotonic_ns", "finished_monotonic_ns", "connection_generation", "headunit_generation", "dispatch_sequence_id"))
                        or data["dispatch_sequence_id"] != dispatch_id):
                    raise ValueError("receipt")
                projected_receipts.append(data)
            # Reuse the canonical typed receipt contract; do not persist a
            # conflicting scalar as if it were the payload projection.
            batch = BatchDispatchRecord(DesiredCommandBatch(**selected, reason=""), kind, event_id,
                tuple(CommandPublishReceipt(**item) for item in projected_receipts), dispatch_id)
            if not optional_number(record["signed_issued_w"]) or record["signed_issued_w"] != batch.signed_issued_w:
                raise ValueError("issued")
            projected.append(dict(desired=selected, publish_kind=kind, event_id=event_id,
                dispatch_sequence_id=dispatch_id, signed_issued_w=batch.signed_issued_w, receipts=projected_receipts))
        ids = [rec["dispatch_sequence_id"] for rec in projected]
        if ids != sorted(set(ids)):
            raise ValueError("dispatch ordering")
        if truth == "LOCAL_POWER_ACCEPTED":
            attempted = [rec for rec in projected if any(r["attempted"] for r in rec["receipts"])]
            if (len(attempted) != 1 or any(r["status"] in ("LOCAL_REJECTED", "OUTCOME_UNKNOWN") for rec in projected for r in rec["receipts"])
                    or not number(row.get("command_sent_w")) or attempted[0]["signed_issued_w"] != row.get("command_sent_w")):
                raise ValueError("issued projection")
        if truth == "NO_OPERATION" and projected:
            raise ValueError("unexpected records")
        encoded = json.dumps(projected, ensure_ascii=True, separators=(",", ":"), allow_nan=False) if projected else ""
        if len(encoded) > 65536:
            return session, "TRUNCATED", ""
        return session, truth, encoded
    except (KeyError, TypeError, ValueError, OverflowError):
        return session, "INVALID_EVIDENCE", ""


def _issued_observation_evidence(row: Dict[str, Any], session: str) -> str:
    """Serialize event transitions, not a held current-effect assertion.

    The enclosing dispatch session identifies process-local sequence IDs. Only
    fixed scalar fields enter the log; unknown/overflow cannot mean success.
    """
    records = row.get("command_issued_observations")
    if records is None:
        return ""
    invalid = json.dumps({"status": "INVALID_EVIDENCE", "records": []}, separators=(",", ":"))
    if not session or not isinstance(records, list) or len(records) > 32:
        return invalid
    overflow = row.get("command_issued_observation_overflow")
    if type(overflow) is not bool:
        return invalid
    def integer(v):
        return type(v) is int and abs(v) <= 2**64 - 1
    def finite(v):
        return type(v) in (int, float) and abs(v) <= 2**64 - 1 and math.isfinite(v)
    required = ("event_id", "dispatch_sequence_id", "connection_generation", "headunit_generation",
        "http_generation", "dispatch_finished_monotonic_ns", "attempted_target_w", "issued_target_w",
        "readback_scope", "readback", "physical_tracking", "reason", "device_ack", "historical_observation")
    report_fields = ("observed_signed_w", "observed_magnitude_w", "readback_smart_mode", "readback_ac_mode",
        "readback_input_limit_w", "readback_output_limit_w", "report_started_monotonic", "report_finished_monotonic",
        "observation_barrier_monotonic", "http_success_sequence", "observed_epoch")
    observed = {"OBSERVED_MATCH", "OBSERVED_DIFFERENT"}
    projected = []
    try:
        for record in records:
            data = {k: record[k] for k in required}
            if not all(integer(data[k]) and data[k] >= 0 for k in ("dispatch_sequence_id", "connection_generation",
                    "headunit_generation", "dispatch_finished_monotonic_ns")) or data["dispatch_sequence_id"] == 0:
                raise ValueError("identity")
            if (not all(data[k] is None or (integer(data[k]) and data[k] >= 0) for k in ("event_id", "http_generation"))
                    or not integer(data["attempted_target_w"])
                    or not (data["issued_target_w"] is None or integer(data["issued_target_w"]))
                    or data["device_ack"] is not False or data["historical_observation"] is not True):
                raise ValueError("identity or claim")
            if (data["readback"] not in observed | {"PENDING", "NOT_EVALUABLE"}
                    or data["physical_tracking"] not in observed | {"NOT_EVALUABLE"}
                    or data["readback_scope"] not in {"NONE", "FULL_ISSUED_STATE", "NEUTRALIZATION_LIMITS_ONLY"}
                    or data["reason"] not in {"POST_DISPATCH_HTTP_OBSERVATION", "AWAITING_POST_DISPATCH_REPORT",
                        "HTTP_NOT_AVAILABLE", "LOCAL_DISPATCH_NOT_COMPLETE", "EVENT_CONTEXT_CHANGED", "SUPERSEDED_BY_ATTEMPT"}):
                raise ValueError("enumeration")
            if data["issued_target_w"] is None:
                if data["readback_scope"] != "NONE" or data["readback"] != "NOT_EVALUABLE":
                    raise ValueError("unknown operation")
            elif data["event_id"] is None or data["readback_scope"] == "NONE" or (
                    data["readback_scope"] == "NEUTRALIZATION_LIMITS_ONLY" and data["issued_target_w"] != 0):
                raise ValueError("operation binding")
            if data["readback"] in observed:
                data.update({k: record[k] for k in report_fields})
                if (data["http_generation"] is None or data["reason"] != "POST_DISPATCH_HTTP_OBSERVATION"
                        or not all(finite(data[k]) for k in ("report_started_monotonic", "report_finished_monotonic",
                            "observation_barrier_monotonic", "observed_epoch"))
                        or not data["dispatch_finished_monotonic_ns"] / 1e9 <= data["observation_barrier_monotonic"] < data["report_started_monotonic"] <= data["report_finished_monotonic"]
                        or not all(integer(data[k]) and data[k] >= 0 for k in ("readback_input_limit_w", "readback_output_limit_w", "http_success_sequence"))
                        or type(data["readback_smart_mode"]) is not int or data["readback_smart_mode"] not in (0, 1)
                        or data["readback_ac_mode"] not in {"Input mode", "Output mode"}
                        or not all(data[k] is None or integer(data[k]) for k in ("observed_signed_w", "observed_magnitude_w"))
                        or (data["physical_tracking"] in observed and data["observed_signed_w"] is None)):
                    raise ValueError("observation")
            elif data["physical_tracking"] != "NOT_EVALUABLE":
                raise ValueError("unqualified tracking")
            projected.append(data)
        return json.dumps({"status": "TRUNCATED" if overflow else "COMPLETE", "records": projected},
                          ensure_ascii=True, separators=(",", ":"), allow_nan=False)
    except (KeyError, TypeError, ValueError, OverflowError):
        return invalid


def _canonical_source(value: Any, *, second_battery: bool = False) -> str:
    raw = str(value or "").strip().upper()
    if second_battery:
        profile = str(value or "").strip().lower()
        if profile == "modbus_template":
            return "SMA"
        if profile == "evcc_standard" or "EVCC" in raw:
            return "EVCC_STANDARD"
        if profile in {"custom", "evcc_custom"}:
            return "EVCC_CUSTOM"
        if "SMA" in raw:
            return "SMA"
        if raw in {"NONE", "DISABLED", ""}:
            return "DISABLED"
        return "UNKNOWN"
    if "UNIMETER" in raw or "UNI-METER" in raw:
        return "UNIMETER"
    if "SHELLY" in raw:
        return "SHELLY"
    if "EVCC" in raw:
        return "EVCC"
    if "SMA" in raw:
        return "SMA"
    if "MQTT" in raw or "ZENDURE" in raw:
        return "ZENDURE_MQTT"
    if raw in {"CONFIG", "DERIVED", "DISABLED"}:
        return raw
    if raw in {"NONE", "", "-"}:
        return "DISABLED"
    return "UNKNOWN"


def _selected_zendure_source(value: Any) -> str:
    # New live producer contract: never infer source from transport or a shared label.
    return {"MQTT": "ZENDURE_MQTT", "Lokale API": "ZENDURE_HTTP",
            "MQTT + Lokale API": "ZENDURE_MIXED"}.get(str(value or ""), "UNKNOWN")


def _csv_list(value: Any) -> List[str]:
    if value in (None, ""):
        return []
    if isinstance(value, (list, tuple, set)):
        return [str(v).strip() for v in value if str(v).strip()]
    return [part.strip() for part in str(value).split(",") if part.strip()]


def _mask_from_names(names: Iterable[str], aliases: Dict[str, str], bits: Dict[str, int]) -> Tuple[int, int]:
    mask = 0
    count = 0
    seen = set()
    for name in names:
        key = aliases.get(str(name).strip().lower(), str(name).strip().upper())
        if key in bits and key not in seen:
            mask |= bits[key]
            count += 1
            seen.add(key)
    return mask, count


def _v4_filename(config: Dict[str, Any]) -> str:
    name = str(config.get("MEASUREMENT_LOG_FILE", "zendure_measurements.csv") or "zendure_measurements.csv")
    if name == "zendure_measurements.csv":
        return "zendure_measurements_v4.csv"
    return name


def _v4_target_config(config: Dict[str, Any]) -> Dict[str, Any]:
    cfg = dict(config)
    cfg["MEASUREMENT_LOG_FILE"] = _v4_filename(config)
    return cfg


def _line_epoch(row: Dict[str, Any]) -> Tuple[str, int]:
    epoch = _safe_float(row.get("epoch_s", row.get("epoch")))
    if epoch is None:
        now = datetime.now(timezone.utc)
        return now.isoformat(timespec="milliseconds").replace("+00:00", "Z"), int(now.timestamp() * 1000)
    dt = datetime.fromtimestamp(epoch, timezone.utc)
    return dt.isoformat(timespec="milliseconds").replace("+00:00", "Z"), int(round(epoch * 1000))


def build_config_snapshot(config: Dict[str, Any]) -> Dict[str, Any]:
    control_parameters: Dict[str, Any] = {}
    for key in CONTROL_SNAPSHOT_KEYS:
        if key in config:
            control_parameters[key] = config.get(key)
    # V4 uses the neutral cross-charge term. Existing installations still carry
    # the legacy SMA_* key; expose the new contract key without changing runtime
    # controller behavior in this RC.
    if "CROSS_CHARGE_SIGNIFICANT_W" not in control_parameters and "SMA_DISCHARGE_BLOCK_W" in control_parameters:
        control_parameters["CROSS_CHARGE_SIGNIFICANT_W"] = control_parameters.get("SMA_DISCHARGE_BLOCK_W")
    # Stable derived HH:MM values for easier later reconstruction.
    if "NIGHT_DISCHARGE_START" not in control_parameters:
        control_parameters["NIGHT_DISCHARGE_START"] = f"{int(config.get('NIGHT_START_HOUR', 0)):02d}:{int(config.get('NIGHT_START_MINUTE', 0)):02d}"
    if "NIGHT_DISCHARGE_END" not in control_parameters:
        control_parameters["NIGHT_DISCHARGE_END"] = f"{int(config.get('NIGHT_END_HOUR', 0)):02d}:{int(config.get('NIGHT_END_MINUTE', 0)):02d}"
    return {
        "config_control_hash": compute_config_control_hash(config),
        "schema_version": 4,
        "controller_version": APP_VERSION,
        "created_time_utc": _now_utc(),
        "source": "runtime_config",
        "control_parameters": control_parameters,
    }


def build_v4_row(config: Dict[str, Any], row: Dict[str, Any], previous_effective_command_w: Optional[float] = None) -> Dict[str, Any]:
    measurement_time_utc, epoch_ms = _line_epoch(row)
    derived_state = derive_control_state(row)
    mode_raw = str(row.get("mode", "UNKNOWN") or "UNKNOWN")
    target_final = derived_state["target_final_w"]
    active_limiters = list(derived_state["active_limiters"])
    control_reason = str(derived_state["control_reason"])
    target_reason = str(derived_state["target_reason"])
    operating_mode = str(derived_state["operating_mode"])
    control_intent = str(derived_state["control_intent"])

    missing_names = _filter_missing_required_sources(_csv_list(row.get("control_missing_required_sources")), config, row)
    missing_mask, missing_count = _mask_from_names(missing_names, MISSING_SOURCE_ALIASES, MISSING_REQUIRED_SOURCE_BITS)

    controller_mqtt_status = _map_mqtt_status(row.get("zendure_mqtt_overall_status"), row)
    mqtt_status, mqtt_live, mqtt_age, missing_mqtt, stale_mqtt = _mqtt_measurement_observation(row, controller_mqtt_status)
    missing_mqtt_mask, missing_mqtt_count = _mask_from_names(missing_mqtt, MQTT_GROUP_ALIASES, ZENDURE_MQTT_GROUP_BITS)
    stale_mqtt_mask, stale_mqtt_count = _mask_from_names(stale_mqtt, MQTT_GROUP_ALIASES, ZENDURE_MQTT_GROUP_BITS)

    command_sent = _bool01(row.get("mqtt_command_sent")) == "1"
    command_required = _bool01(row.get("mqtt_command_required")) == "1"
    mqtt_connected = _bool01(row.get("zendure_mqtt_connected"))
    requested_w = target_final if target_final is not None else ""
    command_action, suppressed_reason = _command_action(row, command_sent, command_required, mqtt_connected, target_final, previous_effective_command_w)
    # A desired watt target and a generic MQTT counter cannot prove the
    # payload, let alone its physical effect. Only the exact cycle receipt
    # projection supplies a locally accepted signed power operation.
    dispatch_session, dispatch_truth, dispatch_records = _dispatch_measurement_evidence(row)
    command_sent_w = (row.get("command_sent_w")
        if dispatch_truth == "LOCAL_POWER_ACCEPTED" else "")
    effective_w: Any = ""  # unknown until qualified event-bound effect is projected
    command_delta: Any = ""
    if target_final is not None and previous_effective_command_w is not None:
        command_delta = round(target_final - previous_effective_command_w, 1)

    cross_charge_detected = (
        _bool01(row.get("cross_charge_guard_active")) == "1"
        or target_reason in {"CROSS_CHARGE_REDUCED", "CROSS_CHARGE_BLOCKED"}
    )
    cross_charge_limited = (
        _bool01(row.get("cross_charge_guard_limited")) == "1"
        or target_reason in {"CROSS_CHARGE_REDUCED", "CROSS_CHARGE_BLOCKED"}
    )

    scenario_without = _safe_float(row.get("scenario_grid_without_zendure_w"))
    effective_surplus = ""
    if scenario_without is not None:
        effective_surplus = max(0.0, -scenario_without)

    pack_info = _temperature_aggregates(row)
    target_raw_stage = _safe_float(row.get("target_raw_w"))
    target_power_stage = _safe_float(row.get("target_after_power_limit_w", row.get("target_after_soc_limits_w", row.get("target_limited_w"))))
    target_filtered_stage = _safe_float(row.get("target_after_smoothing_w", row.get("target_filtered_w")))
    target_step_stage = _safe_float(row.get("target_after_ramp_w", row.get("target_step_limited_w")))
    stage_tolerance_w = 0.5
    power_limiter_names = (
        "CONFIG_MAX_CHARGE_POWER", "CONFIG_MAX_DISCHARGE_POWER",
        "ZENDURE_DEVICE_CHARGE_MAX_LIMIT", "ZENDURE_DEVICE_INVERSE_MAX_POWER",
        "ZENDURE_DEVICE_CHARGE_LIMIT", "ZENDURE_DEVICE_DISCHARGE_LIMIT",
        "MAX_CHARGE", "MAX_DISCHARGE", "POWER_LIMIT",
    )
    power_changed = (
        target_raw_stage is not None and target_power_stage is not None
        and abs(target_power_stage - target_raw_stage) > stage_tolerance_w
    ) or any(name in active_limiters for name in power_limiter_names)
    smoothing_changed = (
        target_power_stage is not None and target_filtered_stage is not None
        and abs(target_filtered_stage - target_power_stage) > stage_tolerance_w
    )
    step_changed = (
        target_filtered_stage is not None and target_step_stage is not None
        and abs(target_step_stage - target_filtered_stage) > stage_tolerance_w
    )

    cycle_duration_ms = _safe_int(row.get("loop_duration_ms"))
    if cycle_duration_ms is None:
        dt_s = _safe_float(row.get("dt_s"))
        cycle_duration_ms = int(round(dt_s * 1000)) if dt_s is not None else None

    v4 = {
        "schema_version": 4,
        "cycle_index": _safe_int(row.get("cycle_id", row.get("loop_counter"))) or "",
        "measurement_time_utc": measurement_time_utc,
        "measurement_epoch_ms": epoch_ms,
        "cycle_duration_ms": cycle_duration_ms if cycle_duration_ms is not None else "",
        "config_control_hash": compute_config_control_hash(config),
        "operating_mode": operating_mode,
        "operating_mode_duration_s": _safe_int(row.get("mode_duration_s")) or "",
        "control_intent": control_intent,
        "control_input_valid": "0" if missing_count else "1",
        "control_missing_required_source_mask": missing_mask,
        "control_missing_required_source_count": missing_count,
        "safe_state_active": "1" if operating_mode == "SAFE_STATE" else "0",
        "safe_state_reason": _safe_state_reason(row, controller_mqtt_status, missing_names, operating_mode),
        "night_window_active": _bool01(row.get("night_discharge_window_active")),
        "control_night_reserve_active": _bool01(row.get("night_discharge_reserve_active")),
        "control_night_exit_neutralized": "1" if target_reason in {"NIGHT_RESERVE_STOP", "NIGHT_WINDOW_ENDED_NEUTRALIZED"} else "0",
        "fixed_mode_active": "1" if operating_mode in {"FIXED_CHARGE", "FIXED_DISCHARGE"} else "0",
        "manual_stop_active": "1" if operating_mode == "STOP_HOLD" else "0",
        "grid_power_raw_w": _round1(row.get("raw_grid_power_w", row.get("raw_grid_power"))),
        "grid_power_w": _round1(row.get("grid_power_w", row.get("grid_power"))),
        "grid_power_valid": _bool01(row.get("grid_power_valid", row.get("grid_valid"))),
        "grid_power_fresh": _bool01(row.get("grid_power_fresh", row.get("grid_fresh"))),
        "grid_power_age_s": _round1(row.get("grid_power_age_s", row.get("raw_grid_age_s"))),
        "grid_power_source": _canonical_source(row.get("raw_grid_source")),
        "pv_power_w": "",
        "pv_power_valid": "",
        "pv_power_fresh": "",
        "pv_power_age_s": "",
        "pv_power_source": "DISABLED",
        "house_power_w": "",
        "house_power_valid": "",
        "house_power_fresh": "",
        "house_power_age_s": "",
        "house_power_source": "DISABLED",
        "zendure_unit_count": _safe_int(row.get("zendure_unit_count")) or 1,
        "zendure_power_raw_w": _round1(row.get("actual_zendure_power_w", row.get("zendure_actual_power_w"))),
        "zendure_actual_power_w": _round1(row.get("actual_zendure_power_w", row.get("zendure_actual_power_w"))),
        "zendure_actual_power_valid": _bool01(row.get("actual_zendure_power_valid")),
        "zendure_actual_power_fresh": _bool01(row.get("actual_zendure_power_valid")),
        "zendure_actual_power_age_s": _round1(row.get("actual_zendure_power_age_s")),
        "zendure_actual_power_source": (_selected_zendure_source(row.get("raw_zendure_ac_source"))
            if "raw_zendure_ac_source" in row else _canonical_source(row.get("zendure_telemetry_source"))),
        "zendure_raw_pack_input_w": _round1(row.get("zendure_raw_pack_input_power_w", row.get("actual_zendure_charge_power"))),
        "zendure_raw_grid_input_w": _round1(row.get("zendure_raw_grid_input_power_w", row.get("actual_zendure_grid_input_power"))),
        "zendure_raw_output_home_w": _round1(row.get("zendure_raw_output_home_power_w", row.get("actual_zendure_discharge_power"))),
        "zendure_raw_output_pack_w": _round1(row.get("zendure_raw_output_pack_power_w", row.get("actual_zendure_output_pack_power"))),
        "zendure_raw_grid_off_w": _round1(row.get("zendure_raw_grid_off_power_w", row.get("actual_zendure_grid_off_power"))),
        "zendure_raw_solar_input_w": _round1(row.get("zendure_raw_solar_input_power_w", row.get("actual_zendure_solar_input_power"))),
        "zendure_grid_signed_power_w": _round1(row.get("zendure_grid_signed_power_w", row.get("actual_zendure_power_w"))),
        "zendure_battery_signed_power_w": _round1(row.get("zendure_battery_signed_power_w")),
        "zendure_battery_charge_power_w": _round1(row.get("zendure_battery_charge_power_w")),
        "zendure_battery_discharge_power_w": _round1(row.get("zendure_battery_discharge_power_w")),
        "zendure_offgrid_power_w": _round1(row.get("zendure_offgrid_power_w")),
        "zendure_offgrid_active": _bool01(row.get("zendure_offgrid_active")),
        "zendure_power_balance_residual_w": _round1(row.get("zendure_power_balance_residual_w")),
        "zendure_soc_raw_percent": _round1(row.get("raw_zendure_soc_percent", row.get("zendure_soc_percent"))),
        "zendure_soc_percent": _round1(row.get("norm_zendure_soc_percent", row.get("zendure_soc_percent"))),
        "control_soc_percent": _round1(row.get("input_soc_used_percent", row.get("zendure_soc_percent"))),
        "zendure_soc_valid": _bool01(row.get("soc_valid")),
        "zendure_soc_fresh": _bool01(row.get("soc_fresh")),
        "zendure_soc_age_s": _round1(row.get("soc_age_s", row.get("raw_zendure_soc_age_s"))),
        "zendure_soc_source": (_selected_zendure_source(row.get("raw_zendure_soc_source"))
            if "raw_zendure_ac_source" in row else _canonical_source(row.get("raw_zendure_soc_source", row.get("zendure_telemetry_source")))),
        "zendure_headunit_temp_c": pack_info.get("headunit_temp_c", ""),
        "zendure_headunit_temp_valid": pack_info.get("headunit_valid", ""),
        "zendure_headunit_temp_age_s": pack_info.get("headunit_age_s", ""),
        "zendure_headunit_temp_source": pack_info.get("headunit_source", "UNKNOWN"),
        "zendure_battery_temp_max_c": pack_info.get("pack_max_temp_c", ""),
        "zendure_battery_temp_min_c": pack_info.get("pack_min_temp_c", ""),
        "zendure_battery_temp_pack_count": pack_info.get("pack_count", ""),
        "zendure_battery_temp_max_pack_id": pack_info.get("max_pack_id", ""),
        "zendure_battery_temp_valid": pack_info.get("pack_valid", ""),
        "zendure_battery_temp_age_s": pack_info.get("pack_age_s", ""),
        "zendure_battery_temp_source": pack_info.get("pack_source", "UNKNOWN"),
        "zendure_mqtt_status": mqtt_status,
        "zendure_mqtt_live_confirmed": _bool01(mqtt_live),
        "zendure_mqtt_critical_data_age_s": _round1(mqtt_age),
        "zendure_mqtt_missing_group_mask": missing_mqtt_mask,
        "zendure_mqtt_missing_group_count": missing_mqtt_count,
        "zendure_mqtt_stale_group_mask": stale_mqtt_mask,
        "zendure_mqtt_stale_group_count": stale_mqtt_count,
        "zendure_mqtt_retained_only": _bool01(row.get("zendure_mqtt_retained_only")),
        "zendure_mqtt_after_broker_restart": _bool01(row.get("zendure_mqtt_after_broker_restart_no_live_updates")),
        "zendure_local_api_snapshot_sequence": _safe_int(row.get("zendure_local_api_snapshot_sequence")) or 0,
        "zendure_local_api_success_sequence": _safe_int(row.get("zendure_local_api_success_sequence")) or 0,
        "zendure_local_api_new_success_applied": _bool01(row.get("zendure_local_api_new_success_applied")),
        "zendure_local_api_last_success_age_s": _round1(row.get("zendure_local_api_last_success_age_s")),
        "zendure_local_api_snapshot_valid": _bool01(row.get("zendure_local_api_snapshot_valid")),
        "zendure_local_api_snapshot_stale": _bool01(row.get("zendure_local_api_snapshot_stale")),
        "zendure_local_api_request_duration_ms": _round1(row.get("zendure_local_api_request_duration_ms")),
        "zendure_local_api_snapshot_apply_ms": _round1(row.get("zendure_local_api_snapshot_apply_ms")),
        "second_battery_power_raw_w": _round1(row.get("raw_second_battery_power_w", row.get("second_battery_raw_power_w"))),
        "second_battery_power_w": _round1(row.get("second_battery_power_w", row.get("norm_second_battery_power_w"))),
        "second_battery_power_valid": _bool01(row.get("second_battery_valid", row.get("second_battery_data_valid"))),
        "second_battery_power_fresh": _bool01(row.get("second_battery_fresh", row.get("second_battery_data_fresh"))),
        "second_battery_power_age_s": _round1(row.get("second_battery_age_s")),
        "second_battery_soc_percent": _round1(row.get("second_battery_soc_percent")),
        "second_battery_soc_valid": _bool01(row.get("second_battery_valid", row.get("second_battery_data_valid"))),
        "second_battery_soc_fresh": _bool01(row.get("second_battery_fresh", row.get("second_battery_data_fresh"))),
        "second_battery_soc_age_s": _round1(row.get("second_battery_age_s")),
        "second_battery_source": _canonical_source(config.get("SECOND_BATTERY_SOURCE_PROFILE", row.get("raw_second_battery_source")), second_battery=True),
        "primary_discharge_floor_supported": _bool01(row.get("primary_discharge_floor_supported")),
        "primary_discharge_floor_soc_percent": _round1(row.get("primary_discharge_floor_soc_percent")),
        "primary_discharge_floor_valid": _bool01(row.get("primary_discharge_floor_valid")),
        "primary_discharge_floor_fresh": _bool01(row.get("primary_discharge_floor_fresh")),
        "primary_discharge_floor_age_s": _round1(row.get("primary_discharge_floor_age_s")),
        "primary_discharge_floor_source": str(row.get("primary_discharge_floor_source") or ""),
        "primary_usable_soc_percent": _round1(row.get("primary_usable_soc_percent")),
        "primary_usable_soc_valid": _bool01(row.get("primary_usable_soc_valid")),
        "scenario_grid_without_zendure_w": _round1(scenario_without),
        "scenario_grid_without_zendure_valid": _bool01(row.get("scenario_reconstruction_valid")),
        "scenario_grid_without_zendure_source": "DERIVED",
        "scenario_effective_surplus_w": _round1(effective_surplus),
        "scenario_effective_surplus_valid": _bool01(row.get("scenario_reconstruction_valid")),
        "control_grid_power_w": _round1(_first_non_empty(row.get("input_grid_power_used_w"), row.get("grid_power_w"), row.get("grid_power"))),
        "control_grid_power_smoothed_w": _round1(_first_non_empty(row.get("norm_grid_power_smoothed_w"), row.get("grid_power_w"), row.get("grid_power"))),
        "control_grid_power_smoothed_valid": _bool01(_first_non_empty(row.get("grid_power_used_for_control"), row.get("input_grid_power_used_for_control"))),
        "control_effective_export_w": _round1(_first_non_empty(row.get("input_effective_export_used_w"), row.get("effective_export_power_w"), row.get("effective_export_power"), effective_surplus)),
        "control_effective_export_valid": _bool01(_first_non_empty(row.get("input_effective_export_used_for_control"), row.get("effective_export_power_used_for_control"), row.get("effective_export_power_valid"), row.get("scenario_reconstruction_valid"))),
        "rest_surplus_harvest_active": _bool01(row.get("rest_surplus_harvest_active")),
        "rest_surplus_harvest_eligible": _bool01(row.get("rest_surplus_harvest_eligible")),
        "rest_surplus_harvest_reason": str(row.get("rest_surplus_harvest_reason", "NONE") or "NONE"),
        "rest_surplus_harvest_block_reason": str(row.get("rest_surplus_harvest_block_reason", "") or ""),
        "rest_surplus_harvest_profile": str(row.get("rest_surplus_harvest_profile", "default") or "default"),
        "harvest_season_requested": str(row.get("harvest_season_requested", "") or ""),
        "harvest_season_effective": str(row.get("harvest_season_effective", "legacy_parallel") or "legacy_parallel"),
        "harvest_profile_confirm_s": _round1(row.get("harvest_profile_confirm_s")),
        "harvest_s3_applicability": str(row.get("harvest_s3_applicability", "NOT_APPLICABLE") or "NOT_APPLICABLE"),
        "harvest_s3_override_reason": str(row.get("harvest_s3_override_reason", "") or ""),
        "rest_surplus_entry_progress_s": _round1(row.get("rest_surplus_entry_progress_s")),
        "rest_surplus_hold_remaining_s": _round1(row.get("rest_surplus_hold_remaining_s")),
        "rest_surplus_exit_reason": str(row.get("rest_surplus_exit_reason", "") or ""),
        "second_battery_charge_pressure_w": _round1(row.get("second_battery_charge_pressure_w")),
        "second_battery_charge_saturation_threshold_w": _round1(row.get("second_battery_charge_saturation_threshold_w")),
        "rest_surplus_export_w": _round1(row.get("rest_surplus_export_w", max(0.0, -(_safe_float(row.get("grid_power_w", row.get("grid_power"))) or 0.0)))),
        "harvest_primary_floor_w": _round1(row.get("harvest_primary_floor_w")),
        "harvest_primary_restart_w": _round1(row.get("harvest_primary_restart_w")),
        "harvest_primary_near_limit_w": _round1(row.get("harvest_primary_near_limit_w")),
        "harvest_primary_target_share": _round1(row.get("harvest_primary_target_share")),
        "harvest_primary_required_w": _round1(row.get("harvest_primary_required_w")),
        "harvest_primary_share_reserve_w": _round1(row.get("harvest_primary_share_reserve_w")),
        "harvest_candidate_raw_w": _round1(row.get("harvest_candidate_raw_w")),
        "harvest_candidate_after_primary_w": _round1(row.get("harvest_candidate_after_primary_w")),
        "harvest_target_semantics": str(row.get("harvest_target_semantics", "NOT_APPLICABLE") or "NOT_APPLICABLE"),
        "harvest_reference_charge_w": _round1(row.get("harvest_reference_charge_w")),
        "harvest_reference_charge_source": str(row.get("harvest_reference_charge_source", "NONE") or "NONE"),
        "harvest_reference_charge_confidence": str(row.get("harvest_reference_charge_confidence", "NONE") or "NONE"),
        "harvest_reference_charge_age_s": _round1(row.get("harvest_reference_charge_age_s")),
        "harvest_reference_charge_valid": _bool01(row.get("harvest_reference_charge_valid")),
        "harvest_reference_fallback_reason": str(row.get("harvest_reference_fallback_reason", "") or ""),
        "harvest_profile_reserve_w": _round1(row.get("harvest_profile_reserve_w")),
        "harvest_candidate_delta_w": _round1(row.get("harvest_candidate_delta_w")),
        "harvest_candidate_absolute_w": _round1(row.get("harvest_candidate_absolute_w")),
        "harvest_input_time_skew_s": _round1(row.get("harvest_input_time_skew_s")),
        "harvest_network_target_w": _round1(row.get("harvest_network_target_w")),
        "harvest_total_available_charge_w": _round1(row.get("harvest_total_available_charge_w")),
        "harvest_primary_share_target_w": _round1(row.get("harvest_primary_share_target_w")),
        "harvest_zendure_share_target_w": _round1(row.get("harvest_zendure_share_target_w")),
        "harvest_export_capture_target_w": _round1(row.get("harvest_export_capture_target_w")),
        "harvest_target_selected_by": str(row.get("harvest_target_selected_by", "NOT_APPLICABLE") or "NOT_APPLICABLE"),
        "harvest_calculation_branch": str(row.get("harvest_calculation_branch", "NOT_APPLICABLE") or "NOT_APPLICABLE"),
        "harvest_entry_min_export_w": _round1(row.get("harvest_entry_min_export_w")),
        "harvest_command_path_eligible": _bool01(row.get("harvest_command_path_eligible")),
        "harvest_command_path_block_reason": str(row.get("harvest_command_path_block_reason", "") or ""),
        "harvest_limiter_reason": str(row.get("harvest_limiter_reason", "") or ""),
        "harvest_capacity_mode": str(row.get("harvest_capacity_mode", "off") or "off"),
        "fast_capture_mode": str(row.get("fast_capture_mode", "off") or "off"),
        "fast_capture_active": _bool01(row.get("fast_capture_active")),
        "fast_capture_primary_state": str(row.get("fast_capture_primary_state", "RESERVE_UNKNOWN") or "RESERVE_UNKNOWN"),
        "fast_capture_block_reason": str(row.get("fast_capture_block_reason", "") or ""),
        "fast_capture_baseline_target_w": _round1(row.get("fast_capture_baseline_target_w")),
        "fast_capture_desired_overlay_w": _round1(row.get("fast_capture_desired_overlay_w")),
        "fast_capture_overlay_w": _round1(row.get("fast_capture_overlay_w")),
        "fast_capture_combined_target_w": _round1(row.get("fast_capture_combined_target_w")),
        "fast_capture_primary_reserve_w": _round1(row.get("fast_capture_primary_reserve_w")),
        "fast_capture_full_idle_progress_s": _round1(row.get("fast_capture_full_idle_progress_s")),
        "fast_capture_observation_dt_s": _round1(row.get("fast_capture_observation_dt_s")),
        "fast_capture_observation_distinct": _bool01(row.get("fast_capture_observation_distinct")),
        "fast_capture_attack_limited": _bool01(row.get("fast_capture_attack_limited")),
        "fast_capture_release_limited": _bool01(row.get("fast_capture_release_limited")),
        "fast_capture_forced_zero_reason": str(row.get("fast_capture_forced_zero_reason", "") or ""),
        "fast_capture_activation_count": _safe_int(row.get("fast_capture_activation_count")) or 0,
        "fast_capture_forced_zero_count": _safe_int(row.get("fast_capture_forced_zero_count")) or 0,
        "fast_capture_effective_zendure_limit_w": _round1(row.get("fast_capture_effective_zendure_limit_w")),
        "fast_capture_primary_max_charge_w": _round1(row.get("fast_capture_primary_max_charge_w")),
        "primary_remaining_capacity_kwh": _round1(row.get("primary_remaining_capacity_kwh")),
        "zendure_remaining_capacity_kwh": _round1(row.get("zendure_remaining_capacity_kwh")),
        "control_deadband_active": _bool01(row.get("deadband_active")),
        "control_cross_charge_detected": "1" if cross_charge_detected else "0",
        "control_cross_charge_limited": "1" if cross_charge_limited else "0",
        "control_mode_change_lock_active": "1" if "MODE_CHANGE" in str(row.get("technical_path", row.get("control_path", ""))).upper() else "0",
        "target_raw_w": _round1(row.get("target_raw_w")),
        "target_filtered_w": _round1(row.get("target_after_smoothing_w", row.get("target_filtered_w"))),
        "target_step_limited_w": _round1(row.get("target_after_ramp_w", row.get("target_step_limited_w"))),
        "target_limited_w": _round1(row.get("target_after_power_limit_w", row.get("target_after_soc_limits_w", row.get("target_limited_w")))),
        "target_final_w": _round1(target_final),
        "target_final_reason": target_reason,
        "target_changed_by_deadband": "1" if "DEADBAND" in control_reason.upper() or _bool01(row.get("deadband_active")) == "1" else "0",
        "target_changed_by_smoothing": "1" if smoothing_changed else "0",
        "target_changed_by_step_limit": "1" if step_changed else "0",
        "target_changed_by_soc_limit": "1" if any(x in active_limiters for x in ("MIN_SOC", "MAX_SOC")) else "0",
        "target_changed_by_power_limit": "1" if power_changed else "0",
        "target_changed_by_cross_charge": "1" if cross_charge_limited else "0",
        "target_changed_by_mode": "1" if operating_mode in {"NIGHT_DISCHARGE", "FIXED_CHARGE", "FIXED_DISCHARGE", "STOP_HOLD"} else "0",
        "target_changed_by_safe_state": "1" if target_reason == "SAFE_STATE" else "0",
        "command_action": command_action,
        "command_requested_w": _round1(requested_w),
        "command_sent_w": _round1(command_sent_w),
        "command_effective_w": _round1(effective_w),
        "command_sent_flag": "1" if command_sent else "0",
        "command_suppressed_reason": suppressed_reason,
        "command_mqtt_connected": mqtt_connected,
        "command_mqtt_success": "1" if command_sent else ("0" if command_action == "FAILED" else ""),
        "command_delta_w": _round1(command_delta),
        "command_lifecycle_state": str(row.get("command_lifecycle_state", "") or ""),
        "command_desired_sequence_id": _safe_int(row.get("command_desired_sequence_id")) or "",
        "command_desired_intent": str(row.get("command_desired_intent", "") or ""),
        "command_desired_smart_mode": _safe_int(row.get("command_desired_smart_mode")) if row.get("command_desired_smart_mode") not in (None, "") else "",
        "command_desired_ac_mode": str(row.get("command_desired_ac_mode", "") or ""),
        "command_desired_input_limit_w": _round1(row.get("command_desired_input_limit_w")),
        "command_desired_output_limit_w": _round1(row.get("command_desired_output_limit_w")),
        "command_desired_signed_target_w": _round1(row.get("command_desired_signed_target_w")),
        "command_desired_reason": str(row.get("command_desired_reason", "") or ""),
        "command_desired_safety_relevant": _bool01(row.get("command_desired_safety_relevant")),
        "command_publish_event": str(row.get("command_publish_event", "") or ""),
        "command_publish_fields": str(row.get("command_publish_fields", "") or ""),
        "command_publish_event_id": _safe_int(row.get("command_publish_event_id")) or 0,
        "command_publish_epoch_s": _round1(row.get("command_publish_epoch_s")),
        "command_state_gate_state": str(row.get("command_state_gate_state", "") or ""),
        "command_state_retry_remaining_s": _round1(row.get("command_state_retry_remaining_s")),
        "command_neutralization_episode_id": _safe_int(row.get("command_neutralization_episode_id")) or 0,
        "command_readback_matches_desired": _bool01(row.get("command_readback_matches_desired")),
        "command_readback_mismatch_fields": str(row.get("command_readback_mismatch_fields", "") or ""),
        "command_late_effect_guard_active": _bool01(row.get("command_late_effect_guard_active")),
        "command_late_effect_guard_previous_intent": str(row.get("command_late_effect_guard_previous_intent", "") or ""),
        "command_late_effect_guard_pending_intent": str(row.get("command_late_effect_guard_pending_intent", "") or ""),
        "command_late_effect_guard_pending_target_w": _round1(row.get("command_late_effect_guard_pending_target_w")),
        "command_late_effect_guard_duration_s": _round1(row.get("command_late_effect_guard_duration_s")),
        "command_late_effect_guard_reason": str(row.get("command_late_effect_guard_reason", "") or ""),
        "command_late_effect_guard_activation_count": _safe_int(row.get("command_late_effect_guard_activation_count")) or 0,
        "command_late_effect_guard_blocked_command_count": _safe_int(row.get("command_late_effect_guard_blocked_command_count")) or 0,
        "command_ac_mode_change_count": _safe_int(row.get("command_ac_mode_change_count")) or 0,
        "physical_power_direction_change_count": _safe_int(row.get("physical_power_direction_change_count")) or 0,
        "charge_acceptance_state": str(row.get("charge_acceptance_state", "") or ""),
        "charge_acceptance_reason": str(row.get("charge_acceptance_reason", "") or ""),
        "command_effect_reference_w": _round1(row.get("command_effect_reference_w")),
        "command_effect_category": str(row.get("command_effect_category", "") or ""),
        "command_effect_reason": str(row.get("command_effect_reason", "") or ""),
        "command_effect_confirmed": _bool01(row.get("command_effect_confirmed")),
        "command_effect_confirmed_time": str(row.get("command_effect_confirmed_time", "") or ""),
        "command_neutralization_active": _bool01(row.get("command_neutralization_active")),
        "command_neutralization_reason": str(row.get("command_neutralization_reason", "") or ""),
        "command_mismatch_resolution": str(row.get("command_mismatch_resolution", "") or ""),
        "zendure_command_smart_mode": _safe_int(row.get("zendure_command_smart_mode")) if row.get("zendure_command_smart_mode") not in (None, "") else "",
        "zendure_command_ac_mode": str(row.get("zendure_command_ac_mode", "") or ""),
        "zendure_command_input_limit_w": _round1(row.get("zendure_command_input_limit_w")),
        "zendure_command_output_limit_w": _round1(row.get("zendure_command_output_limit_w")),
        "zendure_device_inverse_max_power_w": _round1(row.get("zendure_device_inverse_max_power_w")),
        "zendure_device_inverse_max_power_source": str(row.get("zendure_device_inverse_max_power_source", "") or ""),
        "zendure_device_inverse_max_power_age_s": _round1(row.get("zendure_device_inverse_max_power_age_s")),
        "zendure_device_charge_max_limit_w": _round1(row.get("zendure_device_charge_max_limit_w")),
        "zendure_grid_off_mode": _safe_int(row.get("zendure_grid_off_mode")) if row.get("zendure_grid_off_mode") not in (None, "") else "",
        "zendure_flash_protection_active": _bool01(row.get("zendure_flash_protection_active")),
        "zendure_flash_protection_reason": str(row.get("zendure_flash_protection_reason", "") or ""),
        "zendure_command_state_complete": _bool01(row.get("zendure_command_state_complete")),
        "zendure_command_state_reason": str(row.get("zendure_command_state_reason", "") or ""),
        "zendure_command_state_source": str(row.get("zendure_command_state_source", "") or ""),
        "zendure_power_observation_direction": str(row.get("zendure_power_observation_direction", "") or ""),
        "zendure_power_observation_confidence": str(row.get("zendure_power_observation_confidence", "") or ""),
        "zendure_power_observation_signed_w": _round1(row.get("zendure_power_observation_signed_w")),
        "zendure_power_observation_magnitude_w": _round1(row.get("zendure_power_observation_magnitude_w")),
        "zendure_power_observation_age_s": _round1(row.get("zendure_power_observation_age_s")),
        "zendure_power_observation_reason": str(row.get("zendure_power_observation_reason", "") or ""),
        "command_uncertain_mqtt_active": _bool01(row.get("command_uncertain_mqtt_active")),
        "command_uncertain_mqtt_status": str(row.get("command_uncertain_mqtt_status", "") or ""),
        "command_not_effective_active": _bool01(row.get("command_not_effective_active")),
        "command_not_effective_duration_s": _round1(row.get("command_not_effective_duration_s")),
        "command_resync_count": _round1(row.get("command_resync_count")),
        "command_resync_reason": str(row.get("command_resync_reason", "") or ""),
    }
    # Missing new observations (including historical rows) stay unknown.
    for key in P0_PROTECTION_BOOL_FIELDS:
        v4[key] = _bool01(row.get(key))
    for key in P0_PROTECTION_NUMBER_FIELDS:
        number = _safe_float(row.get(key))
        v4[key] = round(number, 1) if number is not None and math.isfinite(number) else ""
    for key in P0_PROTECTION_TEXT_FIELDS:
        v4[key] = str(row.get(key) or "")
    v4.update(command_dispatch_session_id=dispatch_session,
              command_dispatch_truth=dispatch_truth,
              command_dispatch_records_json=dispatch_records,
              command_issued_observations_json=_issued_observation_evidence(row, dispatch_session))
    # Normalize None to empty strings.
    for key in list(v4.keys()):
        if v4[key] is None:
            v4[key] = ""
    return v4


def build_extended_values(row: Dict[str, Any], v4_row: Dict[str, Any]) -> Dict[str, str]:
    pack_json, headunit_json = _temperature_jsons(row, v4_row)
    mqtt_json = _mqtt_group_status_json(row, v4_row)
    return {
        "zendure_pack_temperatures_json": _json_compact(pack_json) if pack_json else "",
        "zendure_headunit_temperatures_json": _json_compact(headunit_json) if headunit_json else "",
        "zendure_mqtt_group_status_json": _json_compact(mqtt_json) if mqtt_json else "",
    }


def _filter_missing_required_sources(names: List[str], config: Dict[str, Any], row: Dict[str, Any]) -> List[str]:
    """Keep missing-required diagnostics aligned with the V4 contract.

    A stale/missing second battery is only a hard required-source problem when
    the current control path really depends on it. If the stale-block option is
    disabled and no cross-charge guard is active, AUTO must remain diagnosable
    without turning the whole input model invalid just because optional SMA/EVCC
    telemetry is stale.
    """
    filtered: List[str] = []
    stale_block = bool(config.get("SECOND_BATTERY_STALE_BLOCK_CHARGE", config.get("EVCC_STALE_BLOCK_CHARGE", True)))
    cross_charge_active = _bool01(row.get("cross_charge_guard_active")) == "1"
    for name in names:
        canonical = MISSING_SOURCE_ALIASES.get(str(name).strip().lower(), str(name).strip().upper())
        if canonical == "SECOND_BATTERY_POWER" and not stale_block and not cross_charge_active:
            continue
        filtered.append(name)
    return filtered


def _map_operating_mode(mode: str, *, target_reason: str = "", row: Optional[Dict[str, Any]] = None) -> str:
    return _shared_map_operating_mode(mode, target_reason=target_reason, row=row)


def _control_intent(operating_mode: str, target_final: Optional[float]) -> str:
    return _shared_control_intent(operating_mode, target_final)

def _map_mqtt_status(value: Any, row: Dict[str, Any]) -> str:
    raw = str(value or "").upper()
    if "AFTER_BROKER_RESTART" in raw:
        return "ZENDURE_MQTT_NO_LIVE"
    if raw in {"ZENDURE_MQTT_OK", "ZENDURE_MQTT_STALE", "ZENDURE_MQTT_PARTIAL_STALE", "ZENDURE_MQTT_RETAINED_ONLY", "ZENDURE_MQTT_NO_LIVE", "ZENDURE_MQTT_UNKNOWN"}:
        return raw
    if raw == "OK":
        return "ZENDURE_MQTT_OK"
    if raw == "STALE":
        return "ZENDURE_MQTT_STALE"
    if bool(row.get("zendure_mqtt_after_broker_restart_no_live_updates")):
        return "ZENDURE_MQTT_NO_LIVE"
    if bool(row.get("zendure_mqtt_partial_stale")):
        return "ZENDURE_MQTT_PARTIAL_STALE"
    if bool(row.get("zendure_mqtt_retained_only")):
        return "ZENDURE_MQTT_RETAINED_ONLY"
    return "ZENDURE_MQTT_UNKNOWN"


def _map_target_reason(reason: str, operating_mode: str, target_final: Optional[float], active_limiters: List[str], row: Dict[str, Any]) -> str:
    return _shared_map_target_reason(reason, operating_mode, target_final, active_limiters, row)

def _safe_state_reason(row: Dict[str, Any], mqtt_status: str, missing_names: List[str], operating_mode: str) -> str:
    if operating_mode != "SAFE_STATE":
        return ""
    lowered = {name.lower() for name in missing_names}
    if "soc" in lowered or "zendure_soc" in lowered:
        return "SOC_MISSING"
    if mqtt_status == "ZENDURE_MQTT_NO_LIVE":
        return "ZENDURE_MQTT_NO_LIVE"
    if mqtt_status in {"ZENDURE_MQTT_STALE", "ZENDURE_MQTT_PARTIAL_STALE"}:
        return "ZENDURE_MQTT_STALE"
    if _bool01(row.get("zendure_mqtt_connected")) == "0":
        return "MQTT_DISCONNECTED"
    return "UNKNOWN"


def _command_action(row: Dict[str, Any], sent: bool, required: bool, mqtt_connected: str, target_final: Optional[float] = None, previous_effective_command_w: Optional[float] = None) -> Tuple[str, str]:
    if sent:
        return "SENT", ""
    skip = str(row.get("mqtt_command_skip_reason", row.get("mqtt_last_command_skipped", "")) or "").upper()
    if required and mqtt_connected == "0":
        return "FAILED", ""
    if not required:
        return "NOT_REQUIRED", ""
    if "MIN" in skip and "COMMAND" in skip:
        return "SUPPRESSED", "MIN_COMMAND_CHANGE"
    if "NO_CHANGE" in skip or "KEIN" in skip or "NO CHANGE" in skip:
        return "SUPPRESSED", "NO_CHANGE"
    if "DEADBAND" in skip:
        return "SUPPRESSED", "DEADBAND"
    if "SAFE" in skip:
        return "SUPPRESSED", "SAFE_STATE"
    if "MISSING" in skip or "REQUIRED" in skip:
        return "SUPPRESSED", "MISSING_REQUIRED_SOURCE"
    if skip and skip != "-":
        # Legacy MQTT skip text often only contains the topic and target value
        # (e.g. "inputLimit -> 0") after publish() suppresses a repeated value.
        # That is a no-change suppression, not an unknown diagnostic reason.
        if "->" in skip:
            return "SUPPRESSED", "NO_CHANGE"
        if target_final is not None and previous_effective_command_w is not None and abs(float(target_final) - float(previous_effective_command_w)) < 0.0001:
            return "SUPPRESSED", "NO_CHANGE"
        return "SUPPRESSED", "UNKNOWN"
    return "SUPPRESSED", "NO_CHANGE"


def _parse_pack_details(row: Dict[str, Any]) -> List[Dict[str, Any]]:
    raw = row.get("zendure_pack_data_json")
    if not raw:
        return []
    try:
        data = json.loads(raw) if isinstance(raw, str) else raw
        return data if isinstance(data, list) else []
    except Exception:
        return []


def _is_headunit_id(pack_id: str) -> bool:
    raw = str(pack_id or "").lower()
    return raw == "headunit" or raw.startswith("hec")


def _temperature_entries(row: Dict[str, Any]) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Use selected-property evidence, not the AC clock or transport label."""
    headunit, packs = [], []
    details = _parse_pack_details(row)
    for item in details:
        if not isinstance(item, dict):
            continue
        pack_id = str(item.get("pack_sn") or item.get("pack_id") or item.get("sn") or "")
        temp = _safe_float(item.get("temperature_c"))
        if temp is None or not math.isfinite(temp):
            continue
        head = (item.get("pack_membership") == "HEADUNIT" if "pack_membership" in item
                else _is_headunit_id(pack_id))
        age = _safe_float(item.get("temperature_age_s"))
        age = round(age, 1) if age is not None and math.isfinite(age) and age >= 0 else None
        source = _selected_zendure_source(item.get("temperature_source"))
        valid = item.get("temperature_valid")
        if not isinstance(valid, bool):
            valid = None
        if valid is True and (age is None or source == "UNKNOWN"):
            valid = None
        entry = {"sensor_id" if head else "pack_id": pack_id or ("headunit_main" if head else f"pack_{len(packs)+1}"),
                 "label": "Headunit main" if head else pack_id,
                 "temp_c": round(temp, 1), "valid": valid, "age_s": age, "source": source}
        if "pack_membership" in item:
            entry["pack_membership"] = item["pack_membership"]
        (headunit if head else packs).append(entry)
    if not details:
        temp = _safe_float(row.get("raw_zendure_battery_temperature_c"))
        if temp is not None and math.isfinite(temp):
            headunit.append({"sensor_id": "headunit_main", "label": "Headunit main", "temp_c": round(temp, 1),
                             "valid": None, "age_s": None, "source": "UNKNOWN"})
    return headunit, packs


def _temperature_summary(entries: List[Dict[str, Any]]) -> Dict[str, Any]:
    if not entries:
        return {"valid": "0", "source": "UNKNOWN", "age_s": None}
    sources = {e["source"] for e in entries}
    source = (next(iter(sources)) if len(sources) == 1 else
              "ZENDURE_MIXED" if sources <= {"ZENDURE_HTTP", "ZENDURE_MQTT"} else "UNKNOWN")
    valid = "0" if any(e["valid"] is False for e in entries) else "1" if all(e["valid"] is True for e in entries) else ""
    age = max(e["age_s"] for e in entries) if all(e["age_s"] is not None for e in entries) else None
    return {"valid": valid, "source": source, "age_s": age}


def _temperature_aggregates(row: Dict[str, Any]) -> Dict[str, Any]:
    headunit, packs = _temperature_entries(row)
    result = {f"{prefix}_{key}": value for prefix, entries in (("headunit", headunit), ("pack", packs))
              for key, value in _temperature_summary(entries).items()}
    if headunit:
        result["headunit_temp_c"] = max(e["temp_c"] for e in headunit)
    result["pack_count"] = len(packs)
    if packs:
        maximum = max(packs, key=lambda e: e["temp_c"])
        result.update(pack_max_temp_c=maximum["temp_c"], pack_min_temp_c=min(e["temp_c"] for e in packs),
                      max_pack_id=maximum["pack_id"])
    return result


def _temperature_jsons(row: Dict[str, Any], v4: Dict[str, Any]) -> Tuple[Optional[Dict[str, Any]], Optional[Dict[str, Any]]]:
    sensors, packs = _temperature_entries(row)
    def summary(entries):
        info = _temperature_summary(entries)
        info["valid"] = {"0": False, "1": True}.get(info["valid"])
        return info
    pack_json = dict(summary(packs), pack_count=len(packs),
        max_temp_c=_safe_float(v4.get("zendure_battery_temp_max_c")),
        min_temp_c=_safe_float(v4.get("zendure_battery_temp_min_c")),
        max_pack_id=v4.get("zendure_battery_temp_max_pack_id"), packs=packs) if packs else None
    headunit_json = dict(summary(sensors), max_temp_c=_safe_float(v4.get("zendure_headunit_temp_c")),
        max_sensor_id=max(sensors, key=lambda e: e["temp_c"])["sensor_id"], sensors=sensors) if sensors else None
    return pack_json, headunit_json


def _observed_mqtt_groups(row):
    raw = row.get("zendure_mqtt_topic_groups_json")
    try:
        decoded = json.loads(raw) if isinstance(raw, str) else raw
        if isinstance(decoded, dict):
            return {MQTT_GROUP_ALIASES.get(k, k): v for k, v in decoded.items() if isinstance(v, dict)}
    except (ValueError, TypeError, RecursionError):
        pass
    return None


def _mqtt_measurement_observation(row, controller_status):
    """Qualify new producer rows at capture, never reinterpret old V4 input.

    Keep the cycle's status separately for historical control reason. The
    diagnostic record must not retain a positive classification after expiry.
    """
    missing = _csv_list(row.get("zendure_mqtt_missing_critical_groups"))
    stale = _csv_list(row.get("zendure_mqtt_stale_critical_groups"))
    live = row.get("zendure_mqtt_live_confirmed")
    age = row.get("zendure_mqtt_critical_data_age_s")
    if "zendure_mqtt_recovery" not in row:
        return controller_status, live, age, missing, stale
    raw = row.get("zendure_mqtt_recovery")
    age = raw.get("critical_age_s") if isinstance(raw, dict) else None
    if type(age) not in (int, float) or not math.isfinite(age) or age < 0:
        age = None
    observed = _observed_mqtt_groups(row)
    critical = ("ZENDURE_SOC", "ZENDURE_HEADUNIT_POWER")
    current_groups = set()
    if observed is not None:
        missing = [g for g in critical if g not in observed]
        stale = [g for g in critical if g in observed and observed[g].get("required_fresh") is False]
        current_groups = {g for g in critical if observed.get(g, {}).get("required_fresh") is True}
    current = mqtt_current_diagnostic_evidence(dict(row, mqtt_connected=row.get("zendure_mqtt_connected")))
    if controller_status == "ZENDURE_MQTT_OK":
        if current is False or stale or missing:
            controller_status = "ZENDURE_MQTT_PARTIAL_STALE" if current_groups and len(current_groups) < 2 else "ZENDURE_MQTT_STALE"
            live = False
        elif current is not True or len(current_groups) != 2:
            controller_status, live = "ZENDURE_MQTT_UNKNOWN", None
        else:
            live = True
    return controller_status, live, age, missing, stale


def _mqtt_group_status_json(row: Dict[str, Any], v4: Dict[str, Any]) -> Dict[str, Any]:
    missing = set(_mask_names_from_mask(_safe_int(v4.get("zendure_mqtt_missing_group_mask")) or 0, ZENDURE_MQTT_GROUP_BITS))
    stale = set(_mask_names_from_mask(_safe_int(v4.get("zendure_mqtt_stale_group_mask")) or 0, ZENDURE_MQTT_GROUP_BITS))
    observed = _observed_mqtt_groups(row) or {}
    groups = []
    for group_id in ZENDURE_MQTT_GROUP_BITS:
        info = observed.get(group_id, {})
        critical = group_id in {"ZENDURE_SOC", "ZENDURE_HEADUNIT_POWER"}
        qualified = critical and isinstance(info.get("required_fresh"), bool)
        retained = info.get("retained_only") if isinstance(info.get("retained_only"), bool) else None
        live = info.get("live_confirmed") if qualified else None
        fresh = info.get("required_fresh") if qualified else None
        # Optional group counts are delivery diagnostics, not property validity.
        status = "UNKNOWN"
        if fresh is True:
            status = "OK"
        elif retained is True:
            status = "RETAINED_ONLY"
        elif group_id in missing:
            status = "MISSING"
        elif group_id in stale or qualified:
            status = "STALE"
        valid = fresh if qualified else False if status == "MISSING" else None
        groups.append({
            "group_id": group_id, "status": status, "age_s": _safe_float(info.get("age_s")),
            "fresh": fresh if qualified else False if status in {"MISSING", "STALE", "RETAINED_ONLY"} else None,
            "valid": valid, "missing": group_id in missing, "stale": group_id in stale,
            "retained": retained, "live_confirmed": live,
            **{k: info[k] for k in ("topic_count", "fresh_topic_count", "required_topic_count",
                "required_received_count", "required_live_received_count", "required_fresh_count") if k in info},
        })
    return {
        "overall_status": v4.get("zendure_mqtt_status"),
        "live_confirmed": ({"1": True, "0": False}.get(_bool01(v4.get("zendure_mqtt_live_confirmed")))
                           if "zendure_mqtt_recovery" in row else _bool01(v4.get("zendure_mqtt_live_confirmed")) == "1"),
        **({"controller_status_at_cycle": _map_mqtt_status(row.get("zendure_mqtt_overall_status"), row)}
           if "zendure_mqtt_recovery" in row else {}),
        "critical_data_age_s": _safe_float(v4.get("zendure_mqtt_critical_data_age_s")),
        "missing_group_count": _safe_int(v4.get("zendure_mqtt_missing_group_count")) or 0,
        "stale_group_count": _safe_int(v4.get("zendure_mqtt_stale_group_count")) or 0,
        "retained_only": _bool01(v4.get("zendure_mqtt_retained_only")) == "1",
        "after_broker_restart": _bool01(v4.get("zendure_mqtt_after_broker_restart")) == "1",
        "groups": groups,
    }


def _mask_names_from_mask(mask: int, bits: Dict[str, int]) -> List[str]:
    return [name for name, bit in bits.items() if mask & bit]


class RuntimeEventWriter:
    def __init__(self) -> None:
        self._last_event_signature = ""

    def path_for(self, directory: str) -> str:
        return os.path.join(directory, "zec_runtime_events.jsonl")

    def write(self, directory: str, event: Dict[str, Any]) -> None:
        os.makedirs(directory, exist_ok=True)
        payload = dict(event)
        payload["event_time_utc"] = payload.get("event_time_utc") or _now_utc()
        payload["event_type"] = payload.get("event_type") or "unknown"
        with open(self.path_for(directory), "a", encoding="utf-8") as f:
            f.write(json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n")


class ConfigSnapshotStore:
    def __init__(self) -> None:
        self._cache: Dict[str, Dict[str, Any]] = {}
        self._known_hashes: Dict[str, set] = {}

    def path_for(self, directory: str) -> str:
        return os.path.join(directory, "zec_config_snapshots.json")

    def ensure_snapshot(self, directory: str, config: Dict[str, Any]) -> str:
        os.makedirs(directory, exist_ok=True)
        path = self.path_for(directory)
        snapshot = build_config_snapshot(config)
        config_hash = str(snapshot["config_control_hash"])
        data = self._load(path)
        snapshots = data.setdefault("snapshots", [])
        changed = False
        existing = next((item for item in snapshots if isinstance(item, dict) and str(item.get("config_control_hash")) == config_hash), None)
        if existing is None:
            snapshots.append(snapshot)
            changed = True
        else:
            changed = self._backfill_existing_snapshot(existing, snapshot) or changed
        if changed:
            self._atomic_write(path, data)
            self._cache[path] = data
            self._known_hashes[path] = {str(item.get("config_control_hash")) for item in data.get("snapshots", []) if isinstance(item, dict)}
        else:
            self._known_hashes.setdefault(path, {str(item.get("config_control_hash")) for item in snapshots if isinstance(item, dict)})
        return config_hash

    def _load(self, path: str) -> Dict[str, Any]:
        if path in self._cache:
            return self._cache[path]
        data: Dict[str, Any] = {"schema_version": 4, "snapshots": []}
        if os.path.exists(path) and os.path.getsize(path) > 0:
            with open(path, "r", encoding="utf-8") as f:
                loaded = json.load(f)
            if isinstance(loaded, dict):
                loaded.setdefault("schema_version", 4)
                loaded.setdefault("snapshots", [])
                data = loaded
        self._cache[path] = data
        self._known_hashes[path] = {str(item.get("config_control_hash")) for item in data.get("snapshots", []) if isinstance(item, dict)}
        return data

    def _backfill_existing_snapshot(self, existing: Dict[str, Any], snapshot: Dict[str, Any]) -> bool:
        changed = False
        params = existing.setdefault("control_parameters", {})
        new_params = snapshot.get("control_parameters", {}) if isinstance(snapshot.get("control_parameters"), dict) else {}
        if "CROSS_CHARGE_SIGNIFICANT_W" not in params:
            if "CROSS_CHARGE_SIGNIFICANT_W" in new_params:
                params["CROSS_CHARGE_SIGNIFICANT_W"] = new_params["CROSS_CHARGE_SIGNIFICANT_W"]
                changed = True
            elif "SMA_DISCHARGE_BLOCK_W" in params:
                params["CROSS_CHARGE_SIGNIFICANT_W"] = params.get("SMA_DISCHARGE_BLOCK_W")
                changed = True
        # Preserve original created_time_utc, but keep runtime/controller version and
        # newly introduced rule parameters current for diagnostics. The config hash
        # deliberately remains the hash of rule-relevant config values.
        for key in ("schema_version", "source"):
            if key not in existing and key in snapshot:
                existing[key] = snapshot[key]
                changed = True
        if existing.get("controller_version") != snapshot.get("controller_version"):
            existing["controller_version"] = snapshot.get("controller_version")
            existing["updated_time_utc"] = _now_utc()
            changed = True
        for key, value in new_params.items():
            if key not in params:
                params[key] = value
                changed = True
        return changed

    def _atomic_write(self, path: str, data: Dict[str, Any]) -> None:
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, sort_keys=True, indent=2)
            f.write("\n")
        os.replace(tmp, path)


class ManifestStore:
    def path_for(self, directory: str) -> str:
        return os.path.join(directory, "zec_measurement_manifest.json")

    def load(self, path: str) -> Dict[str, Any]:
        if os.path.exists(path) and os.path.getsize(path) > 0:
            with open(path, "r", encoding="utf-8") as f:
                loaded = json.load(f)
            if isinstance(loaded, dict):
                loaded.setdefault("schema_version", 4)
                loaded.setdefault("files", [])
                return loaded
        return {"schema_version": 4, "files": []}

    def update_file(self, directory: str, entry_update: Dict[str, Any]) -> Dict[str, Any]:
        os.makedirs(directory, exist_ok=True)
        path = self.path_for(directory)
        data = self.load(path)
        files = data.setdefault("files", [])
        file_id = str(entry_update["measurement_file_id"])
        entry = next((item for item in files if isinstance(item, dict) and item.get("measurement_file_id") == file_id), None)
        if entry is None:
            entry = {}
            files.append(entry)
        elif entry.get("created_time_utc"):
            entry_update = dict(entry_update)
            entry_update["created_time_utc"] = entry.get("created_time_utc")
        entry.update(entry_update)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, sort_keys=True, indent=2)
            f.write("\n")
        os.replace(tmp, path)
        return entry


class MeasurementV4Logger:
    def __init__(self) -> None:
        self._fh = None
        self._writer = None
        self._open_path: Optional[str] = None
        self._rows_since_flush = 0
        self._last_flush_epoch = 0.0
        self._file_ids: Dict[str, str] = {}
        self._logical_stream_id = f"ls_{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}_{uuid.uuid4().hex[:8]}"
        self._row_counts: Dict[str, int] = {}
        self._first_epoch_ms: Dict[str, int] = {}
        self._last_epoch_ms: Dict[str, int] = {}
        self._last_effective_command_w: Optional[float] = None
        self._validated_paths: Dict[str, str] = {}
        self._manifest = ManifestStore()
        self._snapshots = ConfigSnapshotStore()
        self._runtime = RuntimeEventWriter()
        # RC18 runtime diagnostics are staged in memory and flushed inside the
        # already existing Measurement-V4 write phase. This prevents API worker
        # status events from adding a separate path-resolution/file-I/O phase to
        # the time-critical controller decision path.
        self._pending_runtime_events = deque(maxlen=64)
        self._last_runtime_directory: Optional[str] = None
        self._fallback_active_previous = False
        self._fallback_counter_since_start = 0
        self._last_fallback_time = ""
        self._last_fallback_reason = ""
        self._last_fallback_signature = ""
        self._session_suffix = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        self._session_path_map: Dict[str, str] = {}
        self._manifest_registered_paths: set = set()
        self._manifest_last_write_epoch: Dict[str, float] = {}
        self._manifest_last_row_count: Dict[str, int] = {}
        self._manifest_meta: Dict[str, Dict[str, Any]] = {}
        self._pending_rotation_reason: Dict[str, str] = {}

    def close(self) -> None:
        if self._last_runtime_directory:
            self._flush_pending_runtime_events(self._last_runtime_directory)
        open_path = self._open_path
        if self._fh is not None:
            try:
                self._fh.flush()
            except Exception:
                pass
        if open_path:
            try:
                self._finalize_manifest(open_path)
            except Exception:
                pass
        if self._fh is not None:
            try:
                self._fh.close()
            except Exception:
                pass
        self._fh = None
        self._writer = None
        self._open_path = None
        self._rows_since_flush = 0

    def log(self, config: Dict[str, Any], row: Dict[str, Any]) -> Dict[str, Any]:
        mode = measurement_log_mode(config)
        if mode == "off":
            return self._disabled_status("MEASUREMENT_LOG_MODE=off")
        profile = "extended" if mode == "extended" else "standard"
        cfg = _v4_target_config(config)
        target_info = self._resolve_target_info(cfg)
        path = str(target_info.get("path") or "")
        directory = os.path.dirname(path)
        os.makedirs(directory, exist_ok=True)
        self._last_runtime_directory = directory
        self._flush_pending_runtime_events(directory)
        free_mb = self._free_disk_mb(directory)
        min_free = int(config.get("MEASUREMENT_LOG_MIN_FREE_DISK_MB", 500))
        if free_mb is not None and free_mb < min_free:
            return self.status(config, "paused_disk_low", f"Freier Speicher unter {min_free} MB", path=path, free_mb=free_mb, target_info=target_info)

        upgraded_path = self._schema_upgrade_path_if_needed(path, profile)
        if upgraded_path != path:
            path = upgraded_path
            directory = os.path.dirname(path)
            target_info = dict(target_info)
            target_info["path"] = path
            os.makedirs(directory, exist_ok=True)
            free_mb = self._free_disk_mb(directory)

        schema_error = self._active_file_schema_error(path, profile)
        if schema_error:
            return self.status(config, "paused_invalid_schema", schema_error, path=path, free_mb=free_mb, target_info=target_info)

        try:
            config_hash = self._snapshots.ensure_snapshot(directory, cfg)
        except Exception as exc:
            self._runtime_best_effort(directory, {"event_type": "config_snapshot_write_failed", "failure_reason": str(exc), "resolved_primary_file_path": target_info.get("primary_path", ""), "resolved_mountpoint": target_info.get("primary_mountpoint", ""), "fallback_path": target_info.get("fallback_path", "")})
            return self.status(config, "paused_config_snapshot_error", f"Config-Snapshot konnte nicht geschrieben werden: {exc}", path=path, free_mb=free_mb, target_info=target_info)

        v4_row = build_v4_row(cfg, row, previous_effective_command_w=self._last_effective_command_w)
        v4_row["config_control_hash"] = config_hash
        if profile == "extended":
            v4_row.update(build_extended_values(row, v4_row))
        fields = header_for_profile(profile)
        row_epoch = _safe_int(v4_row.get("measurement_epoch_ms")) or 0

        fallback_event = self._update_fallback_state(target_info)
        rotated_path = self._rotate_if_needed(cfg, path, fallback_active=bool(target_info.get("fallback_active")))
        if rotated_path != path:
            path = rotated_path
            directory = os.path.dirname(path)
            target_info = dict(target_info)
            target_info["path"] = path
            os.makedirs(directory, exist_ok=True)
            free_mb = self._free_disk_mb(directory)
        file_id = self._file_id_for_path(path)
        if path not in self._row_counts:
            self._row_counts[path] = 0
        if path not in self._first_epoch_ms:
            self._first_epoch_ms[path] = row_epoch
        self._last_epoch_ms[path] = row_epoch
        rotation_reason = self._pending_rotation_reason.pop(path, "")
        if not rotation_reason:
            if fallback_event:
                rotation_reason = "FALLBACK_ENTER" if target_info.get("fallback_active") else "FALLBACK_RECOVERED"
            else:
                rotation_reason = "SERVICE_START"

        try:
            self._register_manifest_file(directory, path, profile, fields, file_id, row_epoch, target_info, rotation_reason=rotation_reason)
        except Exception as exc:
            self._runtime_best_effort(directory, {"event_type": "manifest_write_failed", "failure_reason": str(exc), "measurement_file_id": file_id, "logical_stream_id": self._logical_stream_id, "resolved_primary_file_path": target_info.get("primary_path", ""), "resolved_mountpoint": target_info.get("primary_mountpoint", ""), "fallback_path": target_info.get("fallback_path", "")})
            return self.status(config, "paused_manifest_error", f"Manifest konnte nicht geschrieben werden: {exc}", path=path, free_mb=free_mb, target_info=target_info)

        writer = self._get_writer(path, fields)
        writer.writerow({field: self._serialize(v4_row.get(field, "")) for field in fields})
        self._rows_since_flush += 1
        flushed = self._flush_if_due(config)
        self._row_counts[path] = self._row_counts.get(path, 0) + 1
        self._last_effective_command_w = _safe_float(v4_row.get("command_effective_w"))

        try:
            self._update_manifest_if_due(config, path, row_epoch, force=(self._row_counts.get(path, 0) == 1 or flushed))
        except Exception as exc:
            # The row is already written; surface the problem immediately.
            self._runtime_best_effort(directory, {"event_type": "manifest_write_failed", "failure_reason": str(exc), "measurement_file_id": file_id, "logical_stream_id": self._logical_stream_id})

        if fallback_event:
            event_type = "fallback_enter" if target_info.get("fallback_active") else "fallback_recovered"
            self._runtime_best_effort(directory, {
                "event_type": event_type,
                "measurement_file_id": file_id,
                "logical_stream_id": self._logical_stream_id,
                "resolved_primary_file_path": target_info.get("primary_path", ""),
                "resolved_mountpoint": target_info.get("primary_mountpoint", ""),
                "failure_reason": target_info.get("primary_failure_reason", ""),
                "fallback_path": target_info.get("fallback_path", ""),
            })

        status = "active_fallback_sd" if target_info.get("fallback_active") else "active"
        reason = "SD-Fallback aktiv; V4-Measurement schreibt begrenzt auf SD." if target_info.get("fallback_active") else "OK"
        return self.status(config, status, reason, path=path, free_mb=free_mb, row_size_bytes=self._serialized_row_length(v4_row, fields), target_info=target_info, fallback_event=fallback_event)

    def status(self, config: Dict[str, Any], status: str, reason: str, *, path: Optional[str] = None, free_mb: Optional[int] = None, row_size_bytes: Optional[int] = None, target_info: Optional[Dict[str, Any]] = None, fallback_event: bool = False) -> Dict[str, Any]:
        cfg = _v4_target_config(config)
        target_info = target_info or self._resolve_target_info(cfg)
        path = path or str(target_info.get("path") or "")
        current_size = os.path.getsize(path) if path and os.path.exists(path) else 0
        return {
            "measurement_log_status": status,
            "measurement_log_status_reason": reason,
            "measurement_estimated_retention_hours": estimate_retention_hours(config, row_size_bytes),
            "measurement_current_file_size_bytes": current_size,
            "measurement_free_disk_mb": free_mb if free_mb is not None else self._free_disk_mb(os.path.dirname(path) if path else "."),
            "measurement_log_path": path,
            "measurement_log_target_type": target_info.get("target_type", ""),
            "measurement_log_active_target_type": target_info.get("active_target_type", ""),
            "measurement_fallback_active": bool(target_info.get("fallback_active")),
            "measurement_fallback_event": bool(fallback_event),
            "measurement_fallback_count_since_start": self._fallback_counter_since_start,
            "measurement_last_fallback_time": self._last_fallback_time,
            "measurement_last_fallback_reason": self._last_fallback_reason,
            "measurement_primary_path": target_info.get("primary_path", ""),
            "measurement_primary_mountpoint": target_info.get("primary_mountpoint", ""),
            "measurement_primary_exists": target_info.get("primary_exists", ""),
            "measurement_primary_is_mount": target_info.get("primary_is_mount", ""),
            "measurement_primary_writable": target_info.get("primary_writable", ""),
            "measurement_primary_free_mb": target_info.get("primary_free_mb", ""),
            "measurement_primary_failure_reason": target_info.get("primary_failure_reason", ""),
            "measurement_primary_exception": target_info.get("primary_exception", ""),
        }

    def _disabled_status(self, reason: str) -> Dict[str, Any]:
        # Logging=off must be a hard bypass: no path resolution, disk stat, manifest,
        # snapshot or retention calculation in the regulator cycle.
        return {
            "measurement_log_status": "disabled",
            "measurement_log_status_reason": reason,
            "measurement_estimated_retention_hours": "",
            "measurement_current_file_size_bytes": 0,
            "measurement_free_disk_mb": "",
            "measurement_log_path": self._open_path or "",
            "measurement_log_target_type": "",
            "measurement_log_active_target_type": "",
            "measurement_fallback_active": False,
            "measurement_fallback_event": False,
            "measurement_fallback_count_since_start": self._fallback_counter_since_start,
            "measurement_last_fallback_time": self._last_fallback_time,
            "measurement_last_fallback_reason": self._last_fallback_reason,
        }

    def get_current_path(self, config: Dict[str, Any]) -> str:
        if measurement_log_mode(config) == "off":
            return self._open_path or ""
        return str(self._resolve_target_info(_v4_target_config(config)).get("path") or "")

    def _resolve_target_info(self, config: Dict[str, Any]) -> Dict[str, Any]:
        target_info = resolve_log_target(config, allow_fallback=True)
        base_path = str(target_info.get("path") or "")
        if not base_path:
            return target_info
        session_path = self._session_path_for(base_path)
        if session_path != base_path:
            target_info = dict(target_info)
            target_info["path"] = session_path
        return target_info

    def _session_path_for(self, base_path: str) -> str:
        if base_path in self._session_path_map:
            return self._session_path_map[base_path]
        path = base_path
        filename = os.path.basename(base_path)
        # RC8: never write a V4 runtime session into the unsuffixed base file.
        # The RC7 investigation showed a dangerous split-brain condition where
        # the manifest referenced a timestamped session file while the physical
        # data was no longer present after restart/package handling.  A fresh,
        # explicit session file for every service start keeps manifest entries
        # and physical files one-to-one and prevents accidental truncation or
        # reuse of zendure_measurements_v4.csv.
        if filename == "zendure_measurements_v4.csv":
            stem, ext = os.path.splitext(filename)
            path = os.path.join(os.path.dirname(base_path), f"{stem}_{self._session_suffix}{ext}")
            if os.path.exists(path):
                path = os.path.join(os.path.dirname(base_path), f"{stem}_{self._session_suffix}_{uuid.uuid4().hex[:6]}{ext}")
        self._session_path_map[base_path] = path
        return path

    def _register_manifest_file(self, directory: str, path: str, profile: str, fields: List[str], file_id: str, row_epoch: int, target_info: Dict[str, Any], rotation_reason: str) -> None:
        if path in self._manifest_registered_paths:
            return
        self._manifest_meta[path] = {
            "directory": directory,
            "profile": profile,
            "fields": fields,
            "file_id": file_id,
            "target_info": dict(target_info),
            "rotation_reason": rotation_reason,
        }
        self._ensure_manifest_entry(directory, path, profile, fields, file_id, row_epoch, target_info, rotation_reason, closed_time_utc="")
        self._manifest_registered_paths.add(path)
        self._manifest_last_write_epoch[path] = __import__("time").time()
        self._manifest_last_row_count[path] = self._row_counts.get(path, 0)

    def _update_manifest_if_due(self, config: Dict[str, Any], path: str, row_epoch: int, *, force: bool = False) -> None:
        if path not in self._manifest_meta:
            return
        import time
        rows_every = max(1, int(config.get("MEASUREMENT_V4_MANIFEST_UPDATE_EVERY_ROWS", 25)))
        seconds_every = max(5.0, float(config.get("MEASUREMENT_V4_MANIFEST_UPDATE_EVERY_SECONDS", 30)))
        row_count = self._row_counts.get(path, 0)
        last_rows = self._manifest_last_row_count.get(path, 0)
        last_time = self._manifest_last_write_epoch.get(path, 0.0)
        now = time.time()
        if not force and (row_count - last_rows) < rows_every and (now - last_time) < seconds_every:
            return
        self._update_manifest(path, force=True, row_epoch=row_epoch)

    def _update_manifest(self, path: str, *, force: bool = False, row_epoch: Optional[int] = None) -> None:
        if path not in self._manifest_meta:
            return
        meta = self._manifest_meta[path]
        if row_epoch is None:
            row_epoch = self._last_epoch_ms.get(path, self._first_epoch_ms.get(path, 0))
        self._ensure_manifest_entry(
            meta["directory"],
            path,
            meta["profile"],
            meta["fields"],
            meta["file_id"],
            int(row_epoch or 0),
            meta["target_info"],
            meta["rotation_reason"],
        )
        self._manifest_last_write_epoch[path] = __import__("time").time()
        self._manifest_last_row_count[path] = self._row_counts.get(path, 0)

    def _finalize_manifest(self, path: str) -> None:
        """Persist the exact in-memory final row count and mark a clean close.

        No file scan is performed here; the writer-owned counter is the source
        of truth for cleanly closed files. A hard process death cannot execute
        this path, leaving ``closed_time_utc`` empty by design.
        """
        if path not in self._manifest_meta:
            return
        meta = self._manifest_meta[path]
        row_epoch = self._last_epoch_ms.get(path, self._first_epoch_ms.get(path, 0))
        self._ensure_manifest_entry(
            meta["directory"], path, meta["profile"], meta["fields"],
            meta["file_id"], int(row_epoch or 0), meta["target_info"],
            meta["rotation_reason"], closed_time_utc=_now_utc(),
        )
        self._manifest_last_write_epoch[path] = __import__("time").time()
        self._manifest_last_row_count[path] = self._row_counts.get(path, 0)
        self._runtime_best_effort(meta["directory"], {
            "event_type": "logging_file_closed",
            "measurement_file_id": meta["file_id"],
            "logical_stream_id": self._logical_stream_id,
            "row_count": self._row_counts.get(path, 0),
        })

    def _file_id_for_path(self, path: str) -> str:
        if path not in self._file_ids:
            digest = hashlib.sha256(path.encode("utf-8")).hexdigest()[:8]
            self._file_ids[path] = f"mf_{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}_{digest}"
            self._runtime_best_effort(os.path.dirname(path), {"event_type": "logging_file_opened", "measurement_file_id": self._file_ids[path], "logical_stream_id": self._logical_stream_id})
        return self._file_ids[path]

    def _ensure_manifest_entry(self, directory: str, path: str, profile: str, fields: List[str], file_id: str, row_epoch: int, target_info: Dict[str, Any], rotation_reason: str, *, closed_time_utc: Optional[str] = None) -> None:
        relative = os.path.relpath(path, directory)
        count = self._row_counts.get(path, 0)
        first_epoch = self._first_epoch_ms.get(path, row_epoch)
        file_role = "fallback_measurement" if target_info.get("fallback_active") else "primary_measurement"
        reason = rotation_reason if rotation_reason in ROTATION_REASON_VALUES else "UNKNOWN"
        entry = {
            "measurement_file_id": file_id,
            "logical_stream_id": self._logical_stream_id,
            "file_role": file_role,
            "profile": profile,
            "schema_version": 4,
            "file_name": os.path.basename(path),
            "relative_path": relative,
            "header_hash": header_hash(fields),
            "first_measurement_epoch_ms": first_epoch,
            "last_measurement_epoch_ms": row_epoch,
            "row_count": count,
            "rotation_reason": reason,
            "created_time_utc": _now_utc(),
        }
        if closed_time_utc is not None:
            entry["closed_time_utc"] = closed_time_utc
        self._manifest.update_file(directory, entry)

    def _get_writer(self, path: str, fields: List[str]):
        write_header = not os.path.exists(path) or os.path.getsize(path) == 0
        if self._fh is None or self._open_path != path or self._fh.closed:
            self.close()
            self._fh = open(path, "a", newline="", encoding="utf-8")
            self._writer = csv.DictWriter(self._fh, fieldnames=fields, extrasaction="ignore", delimiter=";")
            self._open_path = path
            self._last_flush_epoch = __import__("time").time()
            if write_header:
                self._writer.writerow({field: field for field in fields})
        return self._writer

    def _flush_if_due(self, config: Dict[str, Any]) -> bool:
        if self._fh is None:
            return False
        import time
        max_rows = max(1, int(config.get("MEASUREMENT_LOG_FLUSH_EVERY_ROWS", 100)))
        max_seconds = max(1.0, float(config.get("MEASUREMENT_LOG_FLUSH_EVERY_SECONDS", 60)))
        now = time.time()
        if self._rows_since_flush >= max_rows or (now - self._last_flush_epoch) >= max_seconds:
            self._fh.flush()
            self._rows_since_flush = 0
            self._last_flush_epoch = now
            return True
        return False

    def _serialize(self, value: Any) -> Any:
        if value is None:
            return ""
        if isinstance(value, bool):
            return "1" if value else "0"
        return value

    def _serialized_row_length(self, row: Dict[str, Any], fields: List[str]) -> int:
        import io
        buffer = io.StringIO()
        writer = csv.DictWriter(buffer, fieldnames=fields, extrasaction="ignore", delimiter=";")
        writer.writerow({field: self._serialize(row.get(field, "")) for field in fields})
        return len(buffer.getvalue().encode("utf-8"))

    def _schema_upgrade_path_if_needed(self, path: str, profile: str) -> str:
        """Keep older V4 files immutable and continue in the additive P0 file."""
        if not os.path.exists(path) or os.path.getsize(path) == 0:
            return path
        try:
            with open(path, "r", encoding="utf-8", errors="replace", newline="") as f:
                first = f.readline().strip()
        except Exception:
            return path
        fields = [part.strip() for part in first.split(";")]
        previous_contract = ""
        previous_p0 = (P0_PRE_COMMAND_TRUTH_EXTENDED_HEADER if profile == "extended"
                       else P0_PRE_COMMAND_TRUTH_STANDARD_HEADER)
        previous_receipts = (P0_PRE_ISSUED_OBSERVATION_EXTENDED_HEADER if profile == "extended"
                             else P0_PRE_ISSUED_OBSERVATION_STANDARD_HEADER)
        if fields == previous_receipts:
            previous_contract = "ZEC-MEASUREMENT-V4-P0-LOCAL-RECEIPTS"
        elif fields == previous_p0:
            previous_contract = "ZEC-MEASUREMENT-V4-P0"
        elif fields == v18_3_header_for_profile(profile):
            previous_contract = "ZEC-MEASUREMENT-V4-V18.3"
        elif fields == rc17_header_for_profile(profile):
            previous_contract = "ZEC-MEASUREMENT-V4-RC17"
        elif fields == rc16_header_for_profile(profile):
            previous_contract = "ZEC-MEASUREMENT-V4-RC16"
        elif fields == rc15_header_for_profile(profile):
            previous_contract = "ZEC-MEASUREMENT-V4-RC15"
        elif fields == rc14_header_for_profile(profile):
            previous_contract = "ZEC-MEASUREMENT-V4-RC14"
        elif fields == rc13_header_for_profile(profile):
            previous_contract = "ZEC-MEASUREMENT-V4-RC13"
        elif fields == rc12_header_for_profile(profile):
            previous_contract = "ZEC-MEASUREMENT-V4-RC12"
        elif fields == rc11_header_for_profile(profile):
            previous_contract = "ZEC-MEASUREMENT-V4-RC11"
        elif fields == rc10_header_for_profile(profile):
            previous_contract = "ZEC-MEASUREMENT-V4-RC10"
        else:
            return path

        if self._open_path == path:
            self.close()
        directory = os.path.dirname(path)
        filename = os.path.basename(path)
        stem, ext = os.path.splitext(filename)
        new_path = os.path.join(directory, f"{stem}_schema_p0_{self._session_suffix}{ext}")
        if os.path.exists(new_path):
            new_path = os.path.join(directory, f"{stem}_schema_p0_{self._session_suffix}_{uuid.uuid4().hex[:6]}{ext}")
        for base, mapped in list(self._session_path_map.items()):
            if mapped == path:
                self._session_path_map[base] = new_path
        self._pending_rotation_reason[new_path] = "HEADER_CHANGED"
        self._runtime_best_effort(directory, {
            "event_type": "logging_file_rotated",
            "logical_stream_id": self._logical_stream_id,
            "previous_path": path,
            "new_path": new_path,
            "rotation_reason": "HEADER_CHANGED",
            "previous_contract": previous_contract,
            "new_contract": "ZEC-MEASUREMENT-V4-P0-COMMAND-TRUTH",
        })
        return new_path

    def _active_file_schema_error(self, path: str, profile: str) -> str:
        if not os.path.exists(path) or os.path.getsize(path) == 0:
            self._validated_paths.pop(path, None)
            return ""
        expected = header_for_profile(profile)
        if self._validated_paths.get(path) == profile:
            return ""
        try:
            with open(path, "r", encoding="utf-8", errors="replace", newline="") as f:
                first = f.readline().strip()
        except Exception as exc:
            return f"Aktive V4-Messdatei konnte nicht geprüft werden: {exc}"
        fields = [part.strip() for part in first.split(";")]
        if fields == expected:
            self._validated_paths[path] = profile
            return ""
        return "Messdaten-Logging pausiert: vorhandene Datei entspricht nicht dem gültigen ZEC-MEASUREMENT-V4-Header. Datei prüfen/löschen oder neuen Dateinamen wählen."

    def _rotate_if_needed(self, config: Dict[str, Any], path: str, *, fallback_active: bool = False) -> str:
        if fallback_active:
            max_bytes = int(config.get("MEASUREMENT_LOG_FALLBACK_MAX_BYTES", 10_000_000))
        else:
            max_bytes = int(config.get("MEASUREMENT_LOG_MAX_BYTES", 25_000_000))
        if not os.path.exists(path) or os.path.getsize(path) < max_bytes:
            return path

        if self._open_path == path:
            self.close()

        directory = os.path.dirname(path)
        filename = os.path.basename(path)
        _stem, ext = os.path.splitext(filename)
        # V4 rotation is manifest-led: never create hidden _1/_2 files that are
        # not registered as physical measurement files. Use a fresh short name
        # instead of appending timestamps to already rotated filenames.
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        stem = "zendure_measurements_v4" if filename.startswith("zendure_measurements_v4") else _stem
        new_path = os.path.join(directory, f"{stem}_{stamp}{ext}")
        if os.path.exists(new_path):
            new_path = os.path.join(directory, f"{stem}_{stamp}_{uuid.uuid4().hex[:6]}{ext}")
        for base, mapped in list(self._session_path_map.items()):
            if mapped == path:
                self._session_path_map[base] = new_path
        self._pending_rotation_reason[new_path] = "SIZE_LIMIT"
        self._runtime_best_effort(directory, {
            "event_type": "logging_file_rotated",
            "logical_stream_id": self._logical_stream_id,
            "previous_path": path,
            "new_path": new_path,
            "rotation_reason": "SIZE_LIMIT",
        })
        return new_path

    def _backup_path(self, path: str, index: int) -> str:
        directory = os.path.dirname(path)
        filename = os.path.basename(path)
        stem, ext = os.path.splitext(filename)
        return os.path.join(directory, f"{stem}_{index}{ext}")

    def _free_disk_mb(self, directory: str) -> Optional[int]:
        try:
            os.makedirs(directory, exist_ok=True)
            usage = os.statvfs(directory)
            return int((usage.f_bavail * usage.f_frsize) / 1024 / 1024)
        except Exception:
            return None

    def write_runtime_event(self, config: Dict[str, Any], event: Dict[str, Any]) -> None:
        """Stage one bounded diagnostic event for the next V4 logging phase.

        No path lookup or file operation is performed here. The config argument
        is retained for the public logger hook and future event metadata, but the
        active target is deliberately resolved only by ``log()``.
        """
        self._pending_runtime_events.append(dict(event))

    def _flush_pending_runtime_events(self, directory: str) -> None:
        while self._pending_runtime_events:
            event = self._pending_runtime_events[0]
            try:
                self._runtime.write(directory, event)
            except Exception:
                break
            self._pending_runtime_events.popleft()

    def _runtime_best_effort(self, directory: str, event: Dict[str, Any]) -> None:
        try:
            self._runtime.write(directory, event)
        except Exception:
            pass

    def _update_fallback_state(self, target_info: Dict[str, Any]) -> bool:
        fallback_active = bool(target_info.get("fallback_active"))
        signature = f"{target_info.get('primary_path')}|{target_info.get('primary_failure_reason')}|{target_info.get('primary_exception')}|{fallback_active}"
        event = False
        if fallback_active:
            if (not self._fallback_active_previous) or signature != self._last_fallback_signature:
                event = True
                self._fallback_counter_since_start += 1
                self._last_fallback_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                self._last_fallback_reason = str(target_info.get("primary_failure_reason") or "fallback_active")
                self._last_fallback_signature = signature
        elif self._fallback_active_previous:
            event = True
            self._last_fallback_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            self._last_fallback_reason = "fallback_recovered"
        self._fallback_active_previous = fallback_active
        return event
