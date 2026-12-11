#!/usr/bin/env python3
"""Classify post-install /ready payloads without weakening runtime readiness."""
from __future__ import annotations

import argparse
import ast
import math
import re
import json
import sys
from pathlib import Path
from typing import Any, Mapping


def _read_release_identity() -> tuple[str, str]:
    """Read the expected runtime identity from the release tree's version.py.

    The installer and runtime both deploy this exact version.py. Keeping the
    post-install readiness evaluator bound to that file prevents a stale,
    separately maintained version/build constant from rejecting a healthy
    target release.
    """
    version_path = Path(__file__).resolve().parents[1] / "version.py"
    tree = ast.parse(version_path.read_text(encoding="utf-8"), filename=str(version_path))
    values: dict[str, str] = {}
    for node in tree.body:
        if not isinstance(node, ast.Assign) or len(node.targets) != 1:
            continue
        target = node.targets[0]
        if not isinstance(target, ast.Name) or target.id not in {"APP_VERSION", "APP_BUILD_ID"}:
            continue
        if isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
            values[target.id] = node.value.value
    version = values.get("APP_VERSION", "")
    build_id = values.get("APP_BUILD_ID", "")
    if not version or not build_id:
        raise RuntimeError(f"release identity missing in {version_path}")
    return version, build_id


EXPECTED_VERSION, EXPECTED_BUILD_ID = _read_release_identity()

_REQUIRED_HEALTHY_CHECKS = (
    "mqtt",
    "grid_measurement",
    "zendure_soc",
    "cross_charge_second_battery",
    "command_path",
    "command_state",
    "zendure_power_telemetry",
    "controller",
)
_ALLOWED_TRANSITIONAL_FAILURES = {"command_readback", "command_guards"}
_ALLOWED_LIMIT_MISMATCHES = {"INPUT_LIMIT", "OUTPUT_LIMIT"}
_ALLOWED_TRANSITIONAL_LIFECYCLES = {
    "IDLE",
    "COMMAND_STATE_VERIFYING",
    "ACTIVE_OBSERVING",
    "ACTIVE_BELOW_DIAGNOSTIC_THRESHOLD",
    "ACTIVE_EFFECTIVE",
    "ACTIVE_ACCEPTANCE_VERIFYING",
    "ACTIVE_ACCEPTANCE_LIMITED",
    "NEUTRALIZATION_OBSERVING",
    "NEUTRALIZATION_CONFIRMED",
    "RECOVERED",
}


def _nonnegative_number(value):
    return type(value) in (int, float) and math.isfinite(value) and value >= 0


def _neutral_http_exception(payload, status):
    """Only the explicitly opted-in, observed neutral HTTP/MQTT-degraded case.

    This is installation acceptance, not proof of command effect or runtime
    readiness. A missing, contradictory or stale observation fails closed.
    """
    if not isinstance(status, Mapping) or payload.get("ready") is not False or payload.get("status") != "degraded":
        return False
    checks = payload.get("checks")
    if not isinstance(checks, Mapping) or payload.get("failed_checks") != ["command_guards"]:
        return False
    required = (set(_REQUIRED_HEALTHY_CHECKS) - {"cross_charge_second_battery"}) | {"command_readback", "command_guards"}
    if not required <= checks.keys() or any(not isinstance(c, Mapping) or c.get("ok") is not (k != "command_guards") for k,c in checks.items()):
        return False
    mqtt, soc, power, command, readback, guards, controller, path = (checks[k] for k in (
        "mqtt", "zendure_soc", "zendure_power_telemetry", "command_state", "command_readback", "command_guards", "controller", "command_path"))
    if mqtt.get("connected") is not True or any(path.get(k) is not True for k in ("available", "fresh", "valid")):
        return False
    if any(c.get("source") != "Lokale API" for c in (soc, power, command)):
        return False
    if any(not _nonnegative_number(c.get("age_seconds")) for c in (soc, power)) or not _nonnegative_number(soc.get("timeout_seconds")) or soc["age_seconds"] > soc["timeout_seconds"]:
        return False
    if not (_nonnegative_number(soc.get("soc_percent")) and soc["soc_percent"] <= 100):
        return False
    if command.get("complete") is not True or command.get("static_invariant_ok") is not True or type(command.get("smart_mode")) is not int or command["smart_mode"] != 1 or command.get("ac_mode") not in ("Input mode", "Output mode"):
        return False
    if any(not _nonnegative_number(command.get(k)) or command[k] != 0 for k in ("input_limit_w", "output_limit_w")):
        return False
    seq = readback.get("desired_sequence_id")
    if type(seq) is not int or seq <= 0 or readback.get("matches_desired") is not True or readback.get("mismatch_fields") != "NONE":
        return False
    if any(guards.get(k) is not False for k in ("uncertain_mqtt_active", "not_effective_active", "late_effect_guard_active")) or guards.get("lifecycle_state") != "TELEMETRY_UNCERTAIN" or guards.get("effect_category") != "COMMAND_TELEMETRY_UNCERTAIN":
        return False
    if controller.get("mode") != "HOLD" or type(controller.get("consecutive_errors")) is not int or controller["consecutive_errors"] != 0:
        return False
    settings = payload.get("settings_runtime") or {}
    owner = payload.get("instance_owner") or {}
    if not isinstance(settings, Mapping) or settings.get("startup_mode") != "NORMAL" or settings.get("config_health") != "valid" or settings.get("pending_restart") is not False:
        return False
    if not isinstance(owner, Mapping) or owner.get("active") is not True or owner.get("build_id") != EXPECTED_BUILD_ID or type(owner.get("pid")) is not int or owner["pid"] <= 0 or not owner.get("since_utc"):
        return False
    if (status.get("instance_owner_active") is not True
            or status.get("instance_owner_pid") != owner["pid"]
            or status.get("instance_owner_build_id") != EXPECTED_BUILD_ID
            or status.get("instance_owner_since_utc") != owner["since_utc"]
            or status.get("command_desired_sequence_id") != seq):
        return False
    if not isinstance(payload.get("proof_revision"), str) or not re.fullmatch(r"[0-9a-f]{64}", payload["proof_revision"]):
        return False
    counters = payload.get("proof_counters")
    if not isinstance(counters, Mapping) or any(type(counters.get(k)) is not int or counters[k] < 0 or status.get(s) != counters[k] for k, s in (
        ("safe_state_counter", "safe_state_counter"), ("command_resync_count", "command_resync_count"),
        ("late_guard_activation_count", "command_late_effect_guard_activation_count"))):
        return False
    if any(status.get(k) is not False for k in ("command_uncertain_mqtt_active", "command_not_effective_active", "command_late_effect_guard_active")):
        return False
    if type(status.get("consecutive_errors")) is not int or status["consecutive_errors"] != 0:
        return False
    if status.get("zendure_command_state_complete") is not True or status.get("zendure_command_smart_mode") != 1 or status.get("zendure_command_ac_mode") != command["ac_mode"]:
        return False
    if any(not _nonnegative_number(status.get(k)) or status[k] != 0 for k in (
        "zendure_command_input_limit_w", "zendure_command_output_limit_w",
        "command_desired_input_limit_w", "command_desired_output_limit_w", "command_desired_signed_target_w")):
        return False
    if (not _nonnegative_number(status.get("actual_zendure_power_age_s"))
            or not _nonnegative_number(status.get("last_soc_update_age_seconds"))
            or status["last_soc_update_age_seconds"] > soc["timeout_seconds"]):
        return False
    if status.get("zendure_mqtt_live_confirmed") is not False or status.get("mqtt_connected") is not True or status.get("zendure_mqtt_overall_status") not in {
        "ZENDURE_MQTT_STALE", "ZENDURE_MQTT_PARTIAL_STALE", "ZENDURE_MQTT_RETAINED_ONLY", "ZENDURE_MQTT_AFTER_BROKER_RESTART_NO_LIVE_UPDATES"
    } or not (status.get("zendure_mqtt_missing_critical_groups") or status.get("zendure_mqtt_stale_critical_groups")):
        return False
    if status.get("current_mode") != "HOLD" or status.get("command_lifecycle_state") != "TELEMETRY_UNCERTAIN" or status.get("command_effect_state_category") != "COMMAND_TELEMETRY_UNCERTAIN" or status.get("command_readback_matches_desired") is not True or status.get("command_readback_mismatch_fields") != "NONE":
        return False
    if status.get("actual_zendure_power_valid") is not True or status.get("soc_valid") is not True or any(status.get(k) != "Lokale API" for k in ("zendure_ac_source", "zendure_soc_source", "zendure_command_state_source")):
        return False
    if any(not _nonnegative_number(status.get(k)) or status[k] != 0 for k in ("zendure_target_signed_power", "zendure_system_signed_power")):
        return False
    return True


def classify(payload: Mapping[str, Any], *, allow_degraded_telemetry=False, status_payload=None) -> tuple[str, str]:
    """Return READY, TRANSITIONAL, DEGRADED_TELEMETRY (opt-in), or REJECT."""
    if payload.get("version") != EXPECTED_VERSION or payload.get("build_id") != EXPECTED_BUILD_ID:
        return "REJECT", "IDENTITY"
    guards = (payload.get("checks") or {}).get("command_guards", {}) if isinstance(payload.get("checks"), Mapping) else {}
    if ((isinstance(guards, Mapping) and guards.get("unresolved_write") is True)
            or (isinstance(status_payload, Mapping) and status_payload.get("command_unresolved_write"))):
        return "REJECT", "UNRESOLVED_WRITE"
    if payload.get("ready") is True:
        return "READY", "FULL_READY"

    if allow_degraded_telemetry and _neutral_http_exception(payload, status_payload):
        return "DEGRADED_TELEMETRY", "HTTP_NEUTRAL_MQTT_UNCONFIRMED"

    checks = payload.get("checks")
    if not isinstance(checks, Mapping):
        return "REJECT", "CHECKS_MISSING"
    for name in _REQUIRED_HEALTHY_CHECKS:
        check = checks.get(name)
        if not isinstance(check, Mapping) or check.get("ok") is not True:
            return "REJECT", f"CRITICAL_CHECK_{name.upper()}"

    controller = checks["controller"]
    if controller.get("mode") == "SAFE_STATE":
        return "REJECT", "CONTROLLER_SAFE_STATE"
    if int(controller.get("consecutive_errors") or 0) != 0:
        return "REJECT", "CONTROLLER_ERRORS"

    command_state = checks["command_state"]
    if command_state.get("complete") is not True or command_state.get("static_invariant_ok") is not True:
        return "REJECT", "COMMAND_STATE_INCOMPLETE"

    failed_checks = set(payload.get("failed_checks") or [])
    if not failed_checks.issubset(_ALLOWED_TRANSITIONAL_FAILURES):
        return "REJECT", "UNSAFE_FAILED_CHECKS"

    readback = checks.get("command_readback") or {}
    mismatch_fields = {
        item.strip()
        for item in str(readback.get("mismatch_fields") or "").split(",")
        if item.strip() and item.strip() != "NONE"
    }
    if not mismatch_fields.issubset(_ALLOWED_LIMIT_MISMATCHES):
        return "REJECT", "NON_LIMIT_COMMAND_MISMATCH"

    guards = checks.get("command_guards") or {}
    if guards.get("not_effective_active") is True:
        return "REJECT", "COMMAND_NOT_EFFECTIVE"
    if guards.get("late_effect_guard_active") is True:
        return "REJECT", "LATE_EFFECT_GUARD"
    lifecycle = str(guards.get("lifecycle_state") or "")
    if lifecycle not in _ALLOWED_TRANSITIONAL_LIFECYCLES:
        return "REJECT", "UNSAFE_COMMAND_LIFECYCLE"

    return "TRANSITIONAL", "LIMIT_READBACK_CONVERGENCE"


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("ready_json")
    parser.add_argument("--allow-degraded-telemetry", action="store_true")
    parser.add_argument("--status-json")
    args = parser.parse_args(argv[1:])
    try:
        payload = json.loads(Path(args.ready_json).read_text(encoding="utf-8"))
        status = json.loads(Path(args.status_json).read_text(encoding="utf-8")) if args.status_json else None
        classification, reason = classify(payload, allow_degraded_telemetry=args.allow_degraded_telemetry, status_payload=status)
        if classification == "DEGRADED_TELEMETRY":
            # Include instance/command/proof identity in the consecutive-streak key.
            owner = payload["instance_owner"]
            key = [owner["pid"], owner["since_utc"], payload["checks"]["command_readback"]["desired_sequence_id"], payload["proof_revision"]]
            import hashlib
            reason += ":" + hashlib.sha256(json.dumps(key, sort_keys=True).encode()).hexdigest()
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
        print(f"REJECT:PAYLOAD_ERROR:{type(exc).__name__}")
        return 0
    print(f"{classification}:{reason}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
