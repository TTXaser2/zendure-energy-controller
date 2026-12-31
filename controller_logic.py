# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 Eduard Fuchs <info@eduardfuchs.de>
#
# This file is part of Zendure Energy Controller.
# See LICENSE, NOTICE and DISCLAIMER.md for license, attribution and warranty information.

import time
import math
import uuid
import hashlib
import sqlite3
import json
from contextlib import nullcontext
from datetime import datetime
from typing import Any, Dict, NamedTuple, Optional, Tuple

from config_manager import ConfigManager
from battery_care_policy import (CareConfig, CareEpisode, CareDecision, CareStage, CareObservation,
                                 decide_care, in_care_season)
from battery_care_grid_observation import GridInputs, observe_grid_policy
from battery_care_episode_store import CareEpisodeStore, CareEpisodePersistenceError
from operational_events import OperationalEventJournal
from command_continuity import CommandContinuityAnchor, CommandSessionMarker, HttpZeroRecoveryBudget
from battery_care_pv_allocation import PvSnapshot, PvMemory, allocate_care_pv
from csv_logger import CsvRotatingLogger
from app_logger import RotatingAppLogger
from mqtt_bridge import MqttBridge
from command_recovery import CommandRecovery
from shelly_client import ShellyClient
from sma_energy_meter import SmaEnergyMeterClient
from measurement import (GridPowerRejected, classify_charge_acceptance,
                         grid_power_or_none, parse_grid_power)
from command_lifecycle import (
    DesiredCommandBatch,
    BatchDispatchRecord,
    CommandPublishReceipt,
    UnresolvedCommandWrites,
    LOCAL_REJECTED,
    INTENT_CHARGE,
    INTENT_DISCHARGE,
    INTENT_IDLE,
    INTENT_NEUTRALIZE,
    COMMAND_GATE_UNPROTECTED,
    COMMAND_GATE_WAIT_SMART_MODE,
    COMMAND_GATE_WAIT_FULL_STATE,
    COMMAND_GATE_READY,
    COMMAND_GATE_SAFETY_NEUTRALIZATION,
    intent_for_signed_target,
)
from command_preparation import next_preparation_step
from state import ControllerState, SafeStateCause
from safety_demand import observe_demand
from protection_execution import assess_execution
from zendure_local_api import (
    ZendureLocalApiClient,
    ZendureLocalApiWorker,
    local_api_identity_status,
    WORKER_BACKOFF,
    WORKER_DISABLED,
    WORKER_IDLE,
    WORKER_REQUESTING,
    WORKER_STOPPED,
    WORKER_STOPPING,
)
from cross_charge import cross_charge_enabled, normalize_discharge_power_w, display_power_w, primary_mqtt_context
from primary_storage_modbus import get_primary_storage_template, resolve_modbus_endpoint
from primary_storage_source import (
    PROFILE_MODBUS_TEMPLATE,
    primary_storage_integration_enabled,
    primary_storage_source_profile,
)



FAST_CAPTURE_ATTACK_W_PER_S = 400.0
FAST_CAPTURE_RELEASE_W_PER_S = 100.0
FAST_CAPTURE_MIN_EXPORT_W = 100.0
FAST_CAPTURE_IMPORT_ABORT_W = 100.0
FAST_CAPTURE_FULL_SOC_PERCENT = 99.0
FAST_CAPTURE_IDLE_POWER_W = 100.0
FAST_CAPTURE_FULL_IDLE_CONFIRM_S = 15.0
FAST_CAPTURE_NEAR_LIMIT_MARGIN_W = 150.0
FAST_CAPTURE_MAX_OBSERVATION_GAP_S = 10.0
FAST_CAPTURE_ZENDURE_POWER_MAX_AGE_S = 15.0


class _DispatchAttempt(NamedTuple):
    """One generation-bound delivery attempt. Lists are private until recording."""
    context: Optional[tuple]
    sequence: int
    receipts: list
    published: list


class ZendureController(CommandRecovery):
    def __init__(
        self,
        config_manager: ConfigManager,
        state: ControllerState,
        mqtt_bridge: MqttBridge,
        shelly_client: ShellyClient,
        csv_logger: CsvRotatingLogger,
        zendure_api_client: ZendureLocalApiClient,
        app_logger: RotatingAppLogger = None,
        sma_energy_meter_client: Optional[SmaEnergyMeterClient] = None,
    ) -> None:
        self.config_manager = config_manager
        self.state = state
        self.mqtt = mqtt_bridge
        self.shelly = shelly_client
        self.sma_energy_meter = sma_energy_meter_client or SmaEnergyMeterClient()
        self.csv_logger = csv_logger
        self.zendure_api = zendure_api_client
        if isinstance(zendure_api_client, ZendureLocalApiWorker):
            self.zendure_api_worker = zendure_api_client
        elif isinstance(zendure_api_client, ZendureLocalApiClient):
            self.zendure_api_worker = ZendureLocalApiWorker(zendure_api_client, config_manager.get())
        else:
            # Historical unit-test doubles do not provide a worker transport.
            # Their controller paths remain deterministic and local-API-free.
            self.zendure_api_worker = None
        self._last_seen_local_api_snapshot_sequence: int = 0
        self._last_applied_local_api_success_sequence: int = 0
        self._last_seen_local_api_attempt_monotonic: Optional[float] = None
        self._last_local_api_worker_state: str = WORKER_DISABLED
        self.app_logger = app_logger or RotatingAppLogger()
        self._running = True
        self._cycle_timing_parts: Dict[str, int] = {}
        # After a controller/service restart the Zendure inverter may still obey
        # a previously sent limit, while the in-memory command state starts at
        # 0 W.  If the first AUTO decision falls into HOLD/DEADBAND, publish one
        # explicit neutral command so UI, state and physical device cannot drift.
        self._startup_deadband_neutralized = False
        self._last_sma_diag_log_epoch = 0.0
        self._last_sma_diag_key = None
        self._last_sma_large_gap_epoch = None
        self._last_zendure_mqtt_status = ""
        self._mqtt_uncertain_since_epoch: Optional[float] = None
        self._mqtt_uncertain_cycles: int = 0
        self._mqtt_uncertain_had_hard_loss: bool = False
        self._last_resync_signature: str = ""
        self._last_resync_epoch: float = 0.0
        # RC11 command lifecycle.  The legacy target fields remain for test and
        # analysis compatibility, but timer continuity is now intent based.
        self._command_effect_watch_target: int = 0
        self._command_effect_watch_start_epoch: Optional[float] = None
        self._command_effect_watch_intent: str = INTENT_IDLE
        self._command_tracking_mismatch_start_epoch: Optional[float] = None
        self._command_effect_telemetry_pause_epoch: Optional[float] = None
        self._command_effect_last_resend_epoch: float = 0.0
        self._neutralization_last_resend_epoch: float = 0.0
        self._last_command_effect_log_epoch: float = 0.0
        self._command_sequence_id: int = 0
        self._desired_command_batch: Optional[DesiredCommandBatch] = None
        self._last_non_neutral_ac_mode: str = "Output mode"
        self._command_state_verification_signature: str = ""
        self._command_state_verification_monotonic: Optional[float] = None
        self._neutralization_physical_signature: str = ""
        self._neutralization_confirmed_signature: str = ""
        self._command_effect_last_charge_soc: Optional[float] = None
        # RC14 high-SOC charge-acceptance episode state.  The fields are
        # intentionally scalar so the Pi never accumulates an unbounded sample
        # history.  They are reset whenever the charge intent/static command
        # contract no longer applies.
        self._charge_acceptance_zero_since_epoch: Optional[float] = None
        self._charge_acceptance_zero_cycles: int = 0
        self._charge_acceptance_last_positive_w: Optional[int] = None
        self._charge_acceptance_taper_steps: int = 0
        self._last_published_intent: str = INTENT_IDLE
        # RC15 late-effect guard. A confirmed active-command mismatch may leave a
        # device-side command queued or delayed. Before neutral/opposite intent is
        # allowed, establish 0/0 read-back plus independent physical neutrality.
        self._late_effect_guard_active: bool = False
        self._late_effect_guard_previous_intent: str = INTENT_IDLE
        self._late_effect_guard_pending_intent: str = INTENT_IDLE
        self._late_effect_guard_pending_target_w: int = 0
        self._late_effect_guard_pending_reason: str = ""
        self._late_effect_guard_started_monotonic: Optional[float] = None
        self._late_effect_guard_first_neutral_monotonic: Optional[float] = None
        self._late_effect_guard_neutral_observation_count: int = 0
        self._late_effect_guard_last_observation_signature: str = ""
        self._late_effect_guard_receipt_context = None
        self._late_effect_guard_last_receipts = None
        self._late_effect_guard_last_neutral_monotonic = None
        self._last_physical_non_neutral_direction: str = ""
        # V12.12.2 Harvest time contract: elapsed monotonic time advances only
        # on distinct fresh source observations. Wall-clock changes never affect it.
        self._harvest_last_observation_token: Optional[tuple] = None
        self._harvest_last_observation_monotonic: Optional[float] = None
        # V17 Fast Capture has an independent distinct/fresh timeline. Harvest
        # persistence cannot be reused because its eligibility/reset contract is
        # deliberately different.
        self._fast_capture_last_observation_token: Optional[tuple] = None
        self._fast_capture_last_observation_monotonic: Optional[float] = None
        self._fast_capture_last_mode: str = "off"
        self._fast_capture_return_to_baseline_pending: bool = False
        # PV observation stays diagnostic. Only handle_charge may promote its
        # bounded absolute candidate via the EXISTING safety/command owner.
        self._care_pv_shadow_memory = PvMemory()
        self._care_pv_live_active: bool = False
        self._care_pv_return_to_baseline_pending: bool = False
        self._care_pv_baseline_target_w: int = 0
        # Read-only source-validated grid policy shadow. No grid charging
        # commands are issued by this state until the full command/episode
        # and persistent restart gates have been implemented and tested.
        self._care_grid_episode = CareEpisode()
        self._care_grid_shadow_decision: Optional[CareDecision] = None
        self._care_grid_live_active: bool = False
        self._care_grid_http_continuation = False
        # Read-only incident correlation with the EXISTING command-effect owner.
        # Failure evidence stays latched until the operational event observer
        # persists it; a new episode only creates a new identity on an actual
        # newly confirmed effect failure, never on a repeated MQTT publish.
        self._care_failure_episode_token: Optional[Tuple[int, int]] = None
        self._care_emergency_episode_generation: int = 0
        self._care_emergency_episode_live: bool = False
        # Lazily opened only on independently confirmed emergency failure.
        # No event-database work is performed during normal control cycles.
        self._care_incident_write_through_journal = None
        self._command_reset_request = None
        self._unresolved_incident_journal = None
        self._unresolved_continuity_anchor = None
        self._command_session_marker = None
        self._command_session_retry_after = None
        self._unresolved_incident_id = None
        self._last_persisted_unresolved = None
        self._unresolved_persist_retry_after_monotonic = None
        self._unresolved_history_binding = None
        self._unresolved_history_started_monotonic = None
        # SQLite episode latch in the EXISTING operational-events DB. No
        # additional command owner; no SOC timer/source confirmation is saved.
        # Some historical, control-only test doubles intentionally pass no
        # ConfigManager at construction. Battery Care remains inert there;
        # only a real configured Care cycle may read or write the latch.
        self._care_grid_episode_store = CareEpisodeStore(
            self.config_manager.get if self.config_manager is not None else (lambda: {})
        )
        self._care_grid_episode_loaded = False
        self._care_grid_episode_signature = None
        self._care_grid_persistence_ready = False
        self._care_grid_disabled_checked = False
        self._care_grid_clear_failed = False

    def log(self, message: str) -> None:
        cfg = self.config_manager.get()
        if cfg.get("DEBUG", False):
            print(message)
        self.app_logger.log(cfg, message)

    def _write_local_api_runtime_event(self, cfg: Dict[str, Any], event_type: str, values: Dict[str, Any]) -> None:
        writer = getattr(self.csv_logger, "write_runtime_event", None)
        if not callable(writer):
            return
        event = {"event_type": event_type}
        event.update(values)
        try:
            writer(cfg, event)
        except Exception:
            # Runtime events are diagnostic only and must never affect control.
            pass

    def _timed_phase(self, name: str, func, *args, **kwargs):
        started = time.perf_counter_ns()
        try:
            return func(*args, **kwargs)
        finally:
            elapsed_ms = (time.perf_counter_ns() - started) / 1_000_000.0
            self._cycle_timing_parts[name] = float(self._cycle_timing_parts.get(name, 0.0)) + elapsed_ms

    def _timed_local_api_phase(self, cfg: Dict[str, Any]):
        """Compatibility alias for the RC18 snapshot-apply phase."""
        return self._timed_local_api_snapshot_apply_phase(cfg)

    def _timed_local_api_snapshot_apply_phase(self, cfg: Dict[str, Any]):
        """Apply a new immutable worker snapshot without waiting for HTTP I/O."""
        started = time.perf_counter_ns()
        processed = self.update_zendure_telemetry_from_local_api_snapshot(cfg)
        if not processed:
            self._cycle_timing_parts.pop("zendure_local_api_snapshot_apply_ms", None)
            return False
        elapsed_ms = (time.perf_counter_ns() - started) / 1_000_000.0
        self._cycle_timing_parts["zendure_local_api_snapshot_apply_ms"] = float(
            self._cycle_timing_parts.get("zendure_local_api_snapshot_apply_ms", 0.0)
        ) + elapsed_ms
        with self.state.lock:
            self.state.zendure_local_api_snapshot_apply_ms = elapsed_ms
        return True

    def _timed_control_phase(self, func, *args, **kwargs):
        """Measure controller decision work excluding actual MQTT setter calls.

        MQTT setters are measured independently.  Subtracting their nested time
        keeps the visible "Regelentscheidung" value non-overlapping without
        changing the existing handler/control flow.
        """
        mqtt_before = float(self._cycle_timing_parts.get("mqtt_command_path_ms", 0.0))
        started = time.perf_counter_ns()
        try:
            return func(*args, **kwargs)
        finally:
            total_ms = (time.perf_counter_ns() - started) / 1_000_000.0
            mqtt_after = float(self._cycle_timing_parts.get("mqtt_command_path_ms", 0.0))
            exclusive_ms = max(0.0, total_ms - max(0.0, mqtt_after - mqtt_before))
            self._cycle_timing_parts["control_decision_ms"] = float(
                self._cycle_timing_parts.get("control_decision_ms", 0.0)
            ) + exclusive_ms

    def _timed_command_effect_phase(self, func, *args, **kwargs):
        mqtt_before = float(self._cycle_timing_parts.get("mqtt_command_path_ms", 0.0))
        started = time.perf_counter_ns()
        try:
            return func(*args, **kwargs)
        finally:
            total_ms = (time.perf_counter_ns() - started) / 1_000_000.0
            mqtt_after = float(self._cycle_timing_parts.get("mqtt_command_path_ms", 0.0))
            exclusive_ms = max(0.0, total_ms - max(0.0, mqtt_after - mqtt_before))
            self._cycle_timing_parts["command_effect_monitor_ms"] = float(
                self._cycle_timing_parts.get("command_effect_monitor_ms", 0.0)
            ) + exclusive_ms

    def _timed_mqtt_setter(self, func, *args, **kwargs):
        return self._timed_phase("mqtt_command_path_ms", func, *args, **kwargs)

    @staticmethod
    def _publish_result(value: Any) -> bool:
        # Real MqttBridge setters return bool in RC11.  Older test doubles return
        # None; treat that as an attempted publish to preserve compatibility.
        return True if value is None else bool(value)

    def _mqtt_set_smart_mode(self, enabled: bool = True, force: bool = False) -> bool:
        setter = getattr(self.mqtt, "set_smart_mode", None)
        if setter is None:
            # Compatibility path for historical unit-test doubles. Production
            # MqttBridge always implements the verified smartMode contract.
            return False
        try:
            result = self._timed_mqtt_setter(setter, enabled, force=force)
        except TypeError:
            result = self._timed_mqtt_setter(setter, enabled)
        return self._publish_result(result)

    def _mqtt_set_ac_mode(self, mode: str, force: bool = False) -> bool:
        try:
            result = self._timed_mqtt_setter(self.mqtt.set_ac_mode, mode, force=force)
        except TypeError:
            result = self._timed_mqtt_setter(self.mqtt.set_ac_mode, mode)
        return self._publish_result(result)

    def _mqtt_set_input_limit(self, watts: int, force: bool = False) -> bool:
        try:
            result = self._timed_mqtt_setter(self.mqtt.set_input_limit, watts, force=force)
        except TypeError:
            result = self._timed_mqtt_setter(self.mqtt.set_input_limit, watts)
        return self._publish_result(result)

    def _mqtt_set_output_limit(self, watts: int, force: bool = False) -> bool:
        try:
            result = self._timed_mqtt_setter(self.mqtt.set_output_limit, watts, force=force)
        except TypeError:
            result = self._timed_mqtt_setter(self.mqtt.set_output_limit, watts)
        return self._publish_result(result)

    def _ensure_command_lifecycle_attrs(self, *, new_session=False) -> None:
        defaults = {
            "_command_effect_watch_target": 0,
            "_command_effect_watch_start_epoch": None,
            "_command_effect_watch_intent": INTENT_IDLE,
            "_command_tracking_mismatch_start_epoch": None,
            "_command_effect_telemetry_pause_epoch": None,
            "_command_effect_last_resend_epoch": 0.0,
            "_neutralization_last_resend_epoch": 0.0,
            "_last_command_effect_log_epoch": 0.0,
            "_command_sequence_id": 0,
            "_command_dispatch_sequence_id": 0,
            "_desired_command_batch": None,
            "_last_non_neutral_ac_mode": "Output mode",
            "_unresolved_zero_last_attempt_monotonic": None,
            "_last_active_dispatch_for_fence": None,
            "_preparation_context": None,
            "_preparation_barrier": None,
            "_preparation_last_attempt": None,
            "_preparation_last_kind": None,
            "_preparation_last_active_mode": None,
            "_preparation_neutral_first": None,
            "_preparation_neutral_last": None,
            "_preparation_receipt_context": None,
            "_preparation_mode_sent": None,
            "_preparation_pending": False,
            "_queued_active_resync": None,
            "_http_zero_mismatch_window": None,
            "_startup_neutral_http_window": None,
            "_smart_window": None,
            "_smart_attempt_pending": None,
            "_smart_last_attempt": None,
            "_recovery_block_seen": {},
            "_recovery_ready": set(),
            "_http_zero_retry_last_monotonic": None,
            "_http_zero_recovery_attempts": {},
            "_http_zero_recovery_notified": set(),
            "_http_zero_budget_anchor": None,
            "_http_zero_budget_bindings": {},
            "_http_zero_budget_resets": set(),
            "_http_zero_budget_dirty": False,
            "_http_zero_budget_fault": False,
            "_http_zero_budget_load_failed": False,
            "_http_zero_budget_retry_after": None,
            "_http_zero_budget_blocked_intent": None,
            "_active_resync_in_cycle": None,
            "_command_state_verification_signature": "",
            "_command_state_verification_monotonic": None,
            "_neutralization_physical_signature": "",
            "_neutralization_confirmed_signature": "",
            "_command_effect_last_charge_soc": None,
            "_charge_acceptance_zero_since_epoch": None,
            "_charge_acceptance_zero_cycles": 0,
            "_charge_acceptance_last_positive_w": None,
            "_charge_acceptance_taper_steps": 0,
            "_last_published_intent": INTENT_IDLE,
            "_late_effect_guard_active": False,
            "_late_effect_guard_previous_intent": INTENT_IDLE,
            "_late_effect_guard_pending_intent": INTENT_IDLE,
            "_late_effect_guard_pending_target_w": 0,
            "_late_effect_guard_pending_reason": "",
            "_late_effect_guard_started_monotonic": None,
            "_late_effect_guard_first_neutral_monotonic": None,
            "_late_effect_guard_neutral_observation_count": 0,
            "_late_effect_guard_last_observation_signature": "",
            "_late_effect_guard_receipt_context": None,
            "_late_effect_guard_last_receipts": None,
            "_late_effect_guard_last_neutral_monotonic": None,
            "_last_physical_non_neutral_direction": "",
            "_last_resync_signature": "",
            "_last_resync_epoch": 0.0,
            "_last_zendure_mqtt_status": "",
            "_mqtt_uncertain_since_epoch": None,
            "_mqtt_uncertain_cycles": 0,
            "_mqtt_uncertain_had_hard_loss": False,
        }
        for name, value in defaults.items():
            if new_session or not hasattr(self, name):
                setattr(self, name, value)

    def _reset_charge_acceptance_episode(self) -> None:
        self._charge_acceptance_zero_since_epoch = None
        self._charge_acceptance_zero_cycles = 0
        self._charge_acceptance_last_positive_w = None
        self._charge_acceptance_taper_steps = 0
        with self.state.lock:
            self.state.command_effect_reference_w = 0

    def _unresolved_active_command_mismatch(self) -> bool:
        """Return True only for an active mismatch that can still take effect late."""
        with self.state.lock:
            if self.state.command_not_effective_active:
                return True
            lifecycle = str(self.state.command_lifecycle_state or "")
            resync_reason = str(self.state.command_resync_reason or "")
        return bool(
            lifecycle == "RECOVERY_VERIFYING"
            and resync_reason.startswith("RESYNC_AFTER_CONFIRMED_MISMATCH")
        )

    def _set_late_effect_pending(self, intent: str, target_w: int, reason: str) -> None:
        self._late_effect_guard_pending_intent = str(intent or INTENT_IDLE)
        self._late_effect_guard_pending_target_w = int(target_w or 0)
        self._late_effect_guard_pending_reason = str(reason or "")
        with self.state.lock:
            self.state.command_late_effect_guard_pending_intent = self._late_effect_guard_pending_intent
            self.state.command_late_effect_guard_pending_target_w = self._late_effect_guard_pending_target_w

    def _reset_late_effect_neutral_confirmation(self) -> None:
        self._late_effect_guard_first_neutral_monotonic = None
        self._late_effect_guard_neutral_observation_count = 0
        self._late_effect_guard_last_observation_signature = ""
        self._late_effect_guard_receipt_context = None
        self._late_effect_guard_last_receipts = None
        self._late_effect_guard_last_neutral_monotonic = None

    def _late_effect_guard_duration_s(self) -> float:
        if not self._late_effect_guard_active or self._late_effect_guard_started_monotonic is None:
            return 0.0
        return max(0.0, time.monotonic() - float(self._late_effect_guard_started_monotonic))

    def _update_late_effect_guard_state(self, *, reason: Optional[str] = None) -> None:
        with self.state.lock:
            self.state.command_late_effect_guard_active = bool(self._late_effect_guard_active)
            self.state.command_late_effect_guard_previous_intent = (
                self._late_effect_guard_previous_intent if self._late_effect_guard_active else ""
            )
            self.state.command_late_effect_guard_pending_intent = (
                self._late_effect_guard_pending_intent if self._late_effect_guard_active else ""
            )
            self.state.command_late_effect_guard_pending_target_w = (
                int(self._late_effect_guard_pending_target_w) if self._late_effect_guard_active else 0
            )
            self.state.command_late_effect_guard_duration_s = round(self._late_effect_guard_duration_s(), 1)
            if reason is not None:
                self.state.command_late_effect_guard_reason = str(reason)
            elif not self._late_effect_guard_active:
                self.state.command_late_effect_guard_reason = ""

    def _ensure_late_effect_guard_neutralization(self) -> None:
        """Send only volatile zero limits; retain the current AC mode."""
        neutral = self._new_command_batch(
            0,
            reason="LATE_EFFECT_GUARD_NEUTRALIZATION",
            explicit_neutralize=True,
            ac_mode=self._last_non_neutral_ac_mode,
            safety_relevant=True,
        )
        self._publish_command_batch(
            neutral,
            force=True,
            publish_kind="late_effect_guard",
        )
        self._startup_deadband_neutralized = True

    def _activate_late_effect_guard(self, previous_intent: str, pending_intent: str, target_w: int, reason: str) -> None:
        self._late_effect_guard_active = True
        self._late_effect_guard_previous_intent = str(previous_intent)
        self._late_effect_guard_started_monotonic = time.monotonic()
        self._reset_late_effect_neutral_confirmation()
        self._set_late_effect_pending(pending_intent, target_w, reason)
        with self.state.lock:
            self.state.command_late_effect_guard_activation_count += 1
            self.state.command_lifecycle_state = "LATE_EFFECT_NEUTRALIZING"
            self.state.command_effect_category = "COMMAND_NEUTRALIZATION_PENDING"
            self.state.command_effect_confirmed = False
        self._update_late_effect_guard_state(
            reason=(
                f"Unaufgelöster {previous_intent}-Mismatch: sicherer 0/0-Zustand wird vor "
                f"Folgeintent {pending_intent} bestätigt."
            )
        )
        self.state.add_event(
            f"Late-Effect-Guard aktiviert: {previous_intent} -> {pending_intent}"
        )
        self._ensure_late_effect_guard_neutralization()
        self._mark_unresolved_write()

    def _late_effect_guard_blocks(self, requested_intent: str, target_w: int, reason: str) -> bool:
        """Activate/maintain the guard and retain only the latest follow-up intent."""
        self._ensure_command_lifecycle_attrs()
        requested_intent = str(requested_intent or INTENT_IDLE)
        if self._late_effect_guard_active:
            self._set_late_effect_pending(requested_intent, target_w, reason)
            if requested_intent in {INTENT_CHARGE, INTENT_DISCHARGE}:
                with self.state.lock:
                    self.state.command_late_effect_guard_blocked_command_count += 1
            self._update_late_effect_guard_state()
            return True

        previous = self._desired_command_batch
        if previous is None or previous.intent not in {INTENT_CHARGE, INTENT_DISCHARGE}:
            return False
        if requested_intent == previous.intent:
            return False
        if requested_intent not in {INTENT_NEUTRALIZE, INTENT_CHARGE, INTENT_DISCHARGE}:
            return False
        if not self._unresolved_active_command_mismatch():
            return False

        # D09: a real, locally accepted active limit followed by a confirmed
        # mismatch and a neutral/opposite intent is a relevant unresolved
        # operation. Preserve the original receipt and routing binding before
        # any zero operation overwrites the last accepted batch. A neutral
        # readback does not establish that the earlier operation has finished.
        if isinstance(self.mqtt, MqttBridge):
            with self.state.lock:
                saved = self._last_active_dispatch_for_fence
                old = self.state.command_unresolved_write
                pending = (UnresolvedCommandWrites.after_mismatch_transition(old, *saved)
                           if saved is not None and old is None else old)
                self.state.command_unresolved_write = pending
            if pending is not old:
                self._persist_unresolved_transition(pending)
                self.state.add_event("Aktives Gerätekommando nach Mismatch ungeklärt; sichere Klärung erforderlich.")
        self._activate_late_effect_guard(
            previous.intent,
            requested_intent,
            target_w,
            reason,
        )
        if requested_intent in {INTENT_CHARGE, INTENT_DISCHARGE}:
            with self.state.lock:
                self.state.command_late_effect_guard_blocked_command_count += 1
        return True

    def _release_late_effect_guard(self, observation_text: str) -> None:
        duration = self._late_effect_guard_duration_s()
        previous_intent = self._late_effect_guard_previous_intent
        self._late_effect_guard_active = False
        self._late_effect_guard_previous_intent = INTENT_IDLE
        self._late_effect_guard_started_monotonic = None
        self._reset_late_effect_neutral_confirmation()
        with self.state.lock:
            self._clear_command_not_effective_locked()
            self.state.command_mismatch_resolution = "LATE_EFFECT_GUARD_RELEASED"
            self.state.command_neutralization_active = False
            self.state.command_neutralization_since_epoch = None
            self.state.command_neutralization_since_time = "-"
            self.state.command_lifecycle_state = "LATE_EFFECT_GUARD_RELEASED"
            self.state.command_effect_category = "COMMAND_NEUTRALIZATION_CONFIRMED"
            self.state.command_effect_reason = (
                f"Late-Effect-Guard nach {duration:.1f} s freigegeben; 0/0-Readback und "
                f"physische Neutralität ({observation_text}) stabil bestätigt."
            )
            self.state.command_effect_confirmed = True
            self.state.command_effect_confirmed_time = datetime.now().strftime("%H:%M:%S")
            self.state.command_effect_confirmed_reason = self.state.command_effect_reason
            self.state.command_late_effect_guard_duration_s = round(duration, 1)
        self._update_late_effect_guard_state(reason="")
        self.state.add_event(
            f"Late-Effect-Guard freigegeben: vorheriger Intent {previous_intent}, Dauer {duration:.1f} s"
        )

    def _resend_late_effect_guard_neutralization(self, reason: str) -> None:
        self._reset_late_effect_neutral_confirmation()
        neutral = self._new_command_batch(
            0,
            reason="LATE_EFFECT_GUARD_NEUTRALIZATION",
            explicit_neutralize=True,
            ac_mode=self._last_non_neutral_ac_mode,
            safety_relevant=True,
        )
        self._publish_command_batch(
            neutral,
            force=True,
            publish_kind="late_effect_guard_resync",
        )
        now_text = datetime.now().strftime("%H:%M:%S")
        with self.state.lock:
            self.state.command_resync_count += 1
            self.state.command_resync_last_time = now_text
            self.state.command_resync_reason = str(reason)
            self.state.command_lifecycle_state = "LATE_EFFECT_NEUTRALIZING"
            self.state.command_effect_category = "COMMAND_RECOVERY_VERIFYING"
            self.state.command_effect_reason = (
                "Late-Effect-Guard: 0-W-Neutralisierung erneut gesendet; Readback und physische Wirkung werden weiter geprüft."
            )
        self.state.add_event(f"Late-Effect-Guard Neutralisierungs-Resync: {reason}")
        self.log(f"[COMMAND_RESYNC] target=0W reason={reason}")

    def _post_operation_neutral_group(self, cfg, barrier, tolerance, *, http_only=False):
        """Qualify existing neutral evidence against operation and worker fences.

        The return value describes observations only; never queue quiescence.
        MQTT-only observations preserve their existing receipt contract. HTTP
        components require the exact admitted post-operation GET (start AND end).
        """
        max_age = max(5, int(cfg.get("ZENDURE_COMMAND_STATE_FRESH_SECONDS", 30) or 30))
        with self.state.lock:
            evidence = self.state.qualified_neutral_preparation_evidence(cfg, max_age, tolerance)
            if evidence is None or (http_only and not (evidence.core_http and evidence.power_http)):
                return None
            if not (evidence.core_http or evidence.power_http):
                return ((evidence.receipt_context, evidence.receipt_times)
                    if evidence.after(barrier, now=time.monotonic(), http_started=None, http_finished=None)
                    else None)
            worker = self.zendure_api_worker
            if worker is None:
                return None
            with worker.admission_context() as (worker_cfg, accepting):
                report = worker.latest_snapshot()
                if (not accepting or not worker_cfg.enabled or worker is not self.zendure_api_worker
                        or not cfg.get("ZENDURE_LOCAL_API_USE_FOR_TELEMETRY", False)
                        or worker_cfg.device_id != cfg.get("DEVICE_ID")
                        or worker_cfg.local_ip != str(cfg.get("ZENDURE_LOCAL_IP", "") or "").strip()
                        or worker_cfg.soc_priority != str(cfg.get("ZENDURE_LOCAL_API_SOC_PRIORITY", "properties_first") or "properties_first")
                        or worker_cfg.generation != self.state._command_http_generation
                        or report.worker_state in (WORKER_DISABLED, WORKER_STOPPING, WORKER_STOPPED)
                        or report.successful_data is None
                        or report.successful_data_config_generation != worker_cfg.generation
                        or report.data_success_sequence != self._last_applied_local_api_success_sequence
                        or local_api_identity_status(report.successful_data.device_sn, cfg.get("DEVICE_ID")) != "MATCHED"):
                    return None
                if not evidence.after(barrier, now=time.monotonic(),
                        http_started=report.last_success_request_started_monotonic,
                        http_finished=report.last_success_monotonic):
                    return None
                if http_only:
                    core, power = self.state.qualified_http_event_evidence(cfg, report, max_age, tolerance)
                    if (core is None or power is None or core["smartMode"] != 1
                            or core["inputLimit"] != 0 or core["outputLimit"] != 0
                            or power["signed_power_w"] is None or power["magnitude_w"] > tolerance):
                        return None
                return evidence.receipt_context, evidence.receipt_times

    def _evaluate_late_effect_guard(
        self,
        cfg: Dict[str, Any],
        observation: Dict[str, Any],
        *,
        absolute_tolerance_w: int,
        actual_text: str,
        now_epoch: float,
        observation_only: bool = False,
    ) -> bool:
        """Require distinct complete neutral observations spanning the minimum time.

        HTTP-only neutrality can release a guard with no prior accepted active
        ZEC operation in this owner session and no unresolved or pending write.
        Otherwise it is observation only, never proof of device queue drain.
        """
        if not self._late_effect_guard_active:
            return False
        with self.state.lock:
            unresolved = self.state.has_unresolved_write
        if unresolved:
            self._recover_unresolved_write(cfg)
            return True

        snapshot = self._command_state_snapshot(cfg)
        readback_zero = bool(
            snapshot.get("complete")
            and snapshot.get("smart_mode") == 1
            and snapshot.get("input_limit_w") == 0
            and snapshot.get("output_limit_w") == 0
        )
        direction = str(observation.get("direction") or "UNKNOWN")
        magnitude = int(observation.get("magnitude") or 0)
        physical_neutral = bool(
            observation.get("valid")
            and direction != "CONFLICT"
            and magnitude <= int(absolute_tolerance_w)
        )

        duration_s = self._late_effect_guard_duration_s()
        with self.state.lock:
            self.state.command_late_effect_guard_duration_s = round(duration_s, 1)
            self.state.command_neutralization_active = True
            if self.state.command_neutralization_since_epoch is None:
                self.state.command_neutralization_since_epoch = now_epoch
                self.state.command_neutralization_since_time = datetime.now().strftime("%H:%M:%S")
            power_epoch = (
                self.state.zendure_power_observation_updated_epoch
                if self.state.zendure_power_observation_updated_epoch is not None
                else self.state.last_zendure_power_update_epoch
            )

        live = isinstance(self.mqtt, MqttBridge)
        group = None
        barrier = self._late_effect_guard_started_monotonic or 0.0
        if live:
            local_pending, local_completed = self.mqtt.pending_command_observation()
            if self.state.has_unresolved_write:
                self._recover_unresolved_write(cfg)
                return True
            if local_completed is not None:
                barrier = max(barrier, local_completed)
            with self.state.lock:
                # Bind to the original receipts and the latest attempted write,
                # including a locally unknown outcome. Receipt order alone is
                # not an event ACK (HTTP request-start qualification follows).
                for record in (self.state.command_last_dispatch_record, self.state.command_last_accepted_dispatch):
                    if record is not None:
                        for receipt in record.receipts:
                            if receipt.attempted:
                                barrier = max(barrier, receipt.finished_monotonic_ns / 1e9)
                if readback_zero and physical_neutral and not local_pending:
                    group = self._post_operation_neutral_group(cfg, barrier,
                        absolute_tolerance_w, http_only=observation_only)
            if group is None:
                if observation_only:
                    self._reset_late_effect_neutral_confirmation()
                    return False  # caller retains the ordinary uncertain path
                if readback_zero and physical_neutral:
                    # Current neutral values with missing event provenance are
                    # not a confirmed mismatch and do not justify another zero.
                    self._reset_late_effect_neutral_confirmation()
                    reason = "Neutraler Zustand beobachtet; neuer qualifizierter Nachweis nach dem letzten Kommando fehlt."
                    with self.state.lock:
                        self.state.command_effect_confirmed = False
                        self.state.command_lifecycle_state = "LATE_EFFECT_NEUTRALIZING"
                        self.state.command_effect_category = "COMMAND_NEUTRALIZATION_PENDING"
                        self.state.command_effect_reason = reason
                    self._update_late_effect_guard_state(reason=reason)
                    return True
                readback_zero = False
        elif readback_zero and physical_neutral:
            # Unbound historical unit-test adapter only; no runtime authority.
            with self.state.lock:
                core_epochs = tuple(getattr(self.state, self.state._command_property_mapping()[key][1])
                                    for key in ("smartMode", "acMode", "inputLimit", "outputLimit"))
            if power_epoch is not None and all(x is not None for x in core_epochs):
                group = (("LEGACY_FIXTURE",), core_epochs + (power_epoch,))

        if readback_zero and physical_neutral and group is not None:
            context, receipts = group
            context = ("OBSERVATION_ONLY", context) if observation_only else context
            if context != self._late_effect_guard_receipt_context or (
                    live and self._late_effect_guard_last_receipts is not None
                    and min(self._late_effect_guard_last_receipts) <= barrier):
                self._reset_late_effect_neutral_confirmation()
                self._late_effect_guard_receipt_context = context
            previous_receipts = self._late_effect_guard_last_receipts
            if previous_receipts is not None and any(a < b for a,b in zip(receipts, previous_receipts)):
                self._reset_late_effect_neutral_confirmation()
                self._late_effect_guard_receipt_context = context
                previous_receipts = None
            distinct = previous_receipts is None or all(a > b for a,b in zip(receipts, previous_receipts))
            if distinct:
                now_mono = time.monotonic()
                self._late_effect_guard_last_receipts = receipts
                if self._late_effect_guard_first_neutral_monotonic is None:
                    self._late_effect_guard_first_neutral_monotonic = max(receipts) if live else now_mono
                    self._late_effect_guard_neutral_observation_count = 1
                else:
                    self._late_effect_guard_neutral_observation_count += 1
                self._late_effect_guard_last_neutral_monotonic = min(receipts) if live else now_mono
            stable_elapsed_s = (
                max(0.0, self._late_effect_guard_last_neutral_monotonic - self._late_effect_guard_first_neutral_monotonic)
                if self._late_effect_guard_first_neutral_monotonic is not None
                and self._late_effect_guard_last_neutral_monotonic is not None else 0.0
            )
            if observation_only:
                stable = self._late_effect_guard_neutral_observation_count >= 2 and stable_elapsed_s >= 6.0
                # A deduplicated active target can develop a physical mismatch
                # without ZEC ever having issued active power. D09 allows a
                # qualified guard exit in that case, not when a previous active
                # operation could still take effect. Recheck local transport,
                # continuity and the same neutral evidence under the state lock.
                if stable and distinct and live and self._last_active_dispatch_for_fence is None:
                    with self.state.lock:
                        transport = self.mqtt.command_context()
                        pending, completed = self.mqtt.pending_command_observation()
                        if (transport[3] == cfg and not pending
                                and (completed is None or completed <= barrier)
                                and not self.state.has_unresolved_write
                                and not self.state.command_continuity_arm_failed
                                and self._writer_connected()
                                and self._config_control_allowed()
                                and self._post_operation_neutral_group(cfg, barrier,
                                    absolute_tolerance_w, http_only=True) == group):
                            # Neutrality only. The next normal controller cycle
                            # must compute and qualify the current intent anew.
                            self._neutralization_confirmed_signature = self._neutralization_physical_signature
                            self._release_late_effect_guard(actual_text)
                            return True
                reason = (f"Lokale API: 0/0 und AC-Neutralität beobachtet; "
                          f"{self._late_effect_guard_neutral_observation_count} Beobachtungen, "
                          f"{stable_elapsed_s:.1f} s Nachweiszeit. "
                          + ("Neutralitätsnachweis stabil; ausstehende Kommandos müssen separat geklärt werden."
                             if stable else "Neutralitätsnachweis wird weiter geprüft."))
                with self.state.lock:
                    self.state.command_lifecycle_state = "LATE_EFFECT_NEUTRAL_STABILIZING"
                    self.state.command_effect_category = "COMMAND_NEUTRALIZATION_PENDING"
                    self.state.command_effect_reason = reason
                    self.state.command_effect_confirmed = False
                self._update_late_effect_guard_state(reason=reason)
                return True
            if distinct and self._late_effect_guard_neutral_observation_count >= 2 and stable_elapsed_s >= 6.0:
                self._neutralization_confirmed_signature = self._neutralization_physical_signature
                self._release_late_effect_guard(actual_text)
                return True

            with self.state.lock:
                self._clear_command_not_effective_locked()
                self.state.command_lifecycle_state = "LATE_EFFECT_NEUTRAL_STABILIZING"
                self.state.command_effect_category = "COMMAND_NEUTRALIZATION_PENDING"
                self.state.command_effect_reason = (
                    f"Late-Effect-Guard: 0/0 und {actual_text} bestätigt; "
                    f"{self._late_effect_guard_neutral_observation_count}/2 frische Beobachtungen, "
                    f"{stable_elapsed_s:.1f}/6.0 s stabil."
                )
                self.state.command_effect_confirmed = False
            self._update_late_effect_guard_state()
            return True

        self._reset_late_effect_neutral_confirmation()
        reason_parts = []
        if not readback_zero:
            reason_parts.append("0/0-Readback noch nicht frisch bestätigt")
        if not physical_neutral:
            reason_parts.append(f"physische Neutralität fehlt ({actual_text}, Richtung {direction})")
        reason_text = "; ".join(reason_parts) or "Neutralitätsnachweis ausstehend"
        with self.state.lock:
            self.state.command_lifecycle_state = "LATE_EFFECT_NEUTRALIZING"
            self.state.command_effect_category = "COMMAND_NEUTRALIZATION_PENDING"
            self.state.command_effect_reason = f"Late-Effect-Guard: {reason_text}."
            self.state.command_effect_confirmed = False
        self._update_late_effect_guard_state(reason=reason_text)

        timeout_s = max(5, int(cfg.get("COMMAND_NEUTRALIZATION_TIMEOUT_SECONDS", 30) or 30))
        if duration_s >= timeout_s:
            self._mark_mismatch(
                target=0,
                actual_text=actual_text,
                elapsed_s=int(duration_s),
                tolerance_w=absolute_tolerance_w,
                neutral=True,
            )
            retry_s = max(5, int(cfg.get("COMMAND_RESYNC_COOLDOWN_SECONDS", 120) or 120))
            if now_epoch - self._neutralization_last_resend_epoch >= retry_s:
                if self._resync_permitted(0, "RESYNC_AFTER_LATE_EFFECT_GUARD_MISMATCH", cfg, confirmed_mismatch=True):
                    self._resend_late_effect_guard_neutralization(
                        f"RESYNC_AFTER_LATE_EFFECT_GUARD_MISMATCH_{int(duration_s)}s"
                    )
                    self._neutralization_last_resend_epoch = now_epoch
        return True

    def _update_command_readback_diagnostics(self, cfg: Dict[str, Any]) -> None:
        # Bound live comparisons are owned by State under its observation lock.
        # The legacy diagnostic path remains for non-bound callers.
        max_age_s = max(5, int(cfg.get("ZENDURE_COMMAND_STATE_FRESH_SECONDS", 30) or 30))
        with self.state.lock:
            self.state.bind_command_readback_context(cfg.get("DEVICE_ID"))
            if self.state.refresh_bound_command_match(max_age_s):
                return
            self._update_legacy_command_readback_diagnostics(cfg)

    def _update_legacy_command_readback_diagnostics(self, cfg: Dict[str, Any]) -> None:
        batch = self._desired_command_batch
        if batch is None or batch.intent == INTENT_IDLE:
            matches = False
            code = "NOT_EVALUABLE"
        else:
            snapshot = self._command_state_snapshot(cfg)
            if not snapshot.get("complete"):
                matches = False
                code = "NOT_EVALUABLE"
            else:
                mismatches = []
                if snapshot.get("smart_mode") != batch.smart_mode:
                    mismatches.append("SMART_MODE")
                if snapshot.get("ac_mode") != batch.ac_mode:
                    mismatches.append("AC_MODE")
                if int(snapshot.get("input_limit_w") or 0) != int(batch.input_limit_w):
                    mismatches.append("INPUT_LIMIT")
                if int(snapshot.get("output_limit_w") or 0) != int(batch.output_limit_w):
                    mismatches.append("OUTPUT_LIMIT")
                matches = not mismatches
                code = "NONE" if matches else mismatches[0] if len(mismatches) == 1 else "MULTIPLE"
        with self.state.lock:
            self.state.command_readback_matches_desired = bool(matches)
            self.state.command_readback_mismatch_fields = code

    def _confirmed_charge_reference(self, cfg: Dict[str, Any], target_w: int) -> Tuple[int, Dict[str, Any]]:
        """Return the fresh, statically confirmed charge reference for RC14.

        The volatile controller target and the device read-back may legitimately
        differ for a few seconds under cloud-driven regulation.  Acceptance
        classification therefore confirms only the static command invariants
        and uses the smaller positive value as the physically acknowledged
        reference.  No requested direction is used to reinterpret telemetry.
        """
        snapshot = self._command_state_snapshot(cfg)
        target = max(0, int(target_w or 0))
        readback = max(0, int(snapshot.get("input_limit_w") or 0))
        min_target_w = max(1, int(cfg.get("COMMAND_EFFECT_MIN_TARGET_W", 120) or 120))
        static_confirmed = bool(
            target > 0
            and snapshot.get("complete")
            and snapshot.get("smart_mode") == 1
            and snapshot.get("ac_mode") == "Input mode"
            and int(snapshot.get("output_limit_w") or 0) == 0
            and readback >= min_target_w
        )
        reference = min(target, readback) if static_confirmed else 0
        with self.state.lock:
            self.state.command_effect_reference_w = int(reference)
        return int(reference), snapshot

    def request_stop(self) -> None:
        self._running = False
        if self.zendure_api_worker is not None:
            self.zendure_api_worker.request_stop()

    def close(self) -> None:
        # Main calls close after the single owner loop exits and before the
        # instance flock is released. Record an unclear handoff, never send
        # a final active command or wait for device completion on shutdown.
        if isinstance(self.mqtt, MqttBridge):
            self.mqtt.prepare_owner_shutdown()
            self._mark_unresolved_write(force_persist=True)
            self._flush_http_zero_budget(force=True)
            self._finish_command_session()
        if self.zendure_api_worker is not None:
            try:
                self.zendure_api_worker.request_stop()
                self.zendure_api_worker.join(timeout=self.zendure_api_worker.join_timeout_s())
                if self.zendure_api_worker.is_alive():
                    self.log("[LOCAL_API] Worker konnte innerhalb des Join-Timeouts nicht vollständig beendet werden.")
                elif self._last_local_api_worker_state != WORKER_STOPPED:
                    final_snapshot = self.zendure_api_worker.latest_snapshot()
                    self._write_local_api_runtime_event(self.config_manager.get(), "local_api_worker_stopped", {
                        "snapshot_sequence": final_snapshot.snapshot_sequence,
                        "success_sequence": final_snapshot.data_success_sequence,
                    })
                    self._last_local_api_worker_state = WORKER_STOPPED
            except Exception as exc:
                self.log(f"[LOCAL_API] Fehler beim Beenden des Workers: {exc}")
        try:
            self.csv_logger.close()
        except Exception:
            pass
        try:
            self.sma_energy_meter.stop()
        except Exception:
            pass

    def run_forever(self) -> None:
        self._initialize_unresolved_history()
        if self.zendure_api_worker is not None:
            self.zendure_api_worker.start()
            self._write_local_api_runtime_event(self.config_manager.get(), "local_api_worker_started", {
                "worker_config_generation": self.zendure_api_worker.config_generation,
            })
        self.log("[CTRL] Hauptschleife gestartet")
        while self._running:
            loop_start = time.time()
            loop_perf_start = time.perf_counter_ns()
            self._cycle_timing_parts = {}
            reload_started = time.perf_counter_ns()
            cfg, changed = self.config_manager.reload_if_needed()
            self._cycle_timing_parts["config_reload_ms"] = (time.perf_counter_ns() - reload_started) / 1_000_000.0
            if changed:
                self.log("[CONFIG] Änderung geladen")
                self._timed_phase("mqtt_refresh_subscriptions_ms", self.mqtt.refresh_subscriptions)
                if self.zendure_api_worker is not None:
                    previous_generation = self.zendure_api_worker.config_generation
                    generation = self.zendure_api_worker.update_config(cfg)
                    if generation != previous_generation:
                        self._write_local_api_runtime_event(cfg, "local_api_config_generation_changed", {
                            "previous_generation": previous_generation,
                            "worker_config_generation": generation,
                        })

            run_once_started = time.perf_counter_ns()
            try:
                self.run_once(cfg)
                with self.state.lock:
                    self.state.consecutive_errors = 0
            except Exception as exc:
                with self.state.lock:
                    self.state.consecutive_errors += 1
                self.state.set_error(str(exc))
                self.log(f"[ERROR] {exc}")
                if (
                    self._config_control_allowed()
                    and self.state.consecutive_errors >= cfg.get("MAX_CONSECUTIVE_ERRORS", 5)
                ):
                    self.safe_state("Zu viele Fehler in Folge")
            finally:
                self._cycle_timing_parts["run_once_ms"] = (time.perf_counter_ns() - run_once_started) / 1_000_000.0

            finish_started = time.perf_counter_ns()
            self.finish_cycle(cfg, loop_start)
            self._cycle_timing_parts["finish_cycle_ms"] = (time.perf_counter_ns() - finish_started) / 1_000_000.0
            self._observe_settings_ready(cfg)
            total_ms = (time.perf_counter_ns() - loop_perf_start) / 1_000_000.0
            self._cycle_timing_parts["cycle_total_without_sleep_ms"] = total_ms
            leaf_keys = (
                "config_reload_ms", "mqtt_refresh_subscriptions_ms",
                "zendure_local_api_snapshot_apply_ms", "sma_energy_meter_ms",
                "grid_control_read_ms", "grid_display_read_ms",
                "cycle_display_metrics_ms", "cross_charge_metrics_ms",
                "control_decision_ms", "mqtt_command_path_ms",
                "command_effect_monitor_ms", "charge_acceptance_diag_ms",
                "graph_snapshot_ms", "measurement_logging_ms",
            )
            attributed_ms = sum(float(self._cycle_timing_parts.get(key, 0.0)) for key in leaf_keys)
            self._cycle_timing_parts["other_cycle_work_ms"] = max(0.0, total_ms - attributed_ms)
            # A residual is useful for completeness of the hierarchy, but it
            # is not a directly measured phase and must therefore never be
            # presented as the "slowest measured section".
            measured_parts = {
                key: float(self._cycle_timing_parts.get(key, 0.0))
                for key in leaf_keys
                if float(self._cycle_timing_parts.get(key, 0.0)) > 0.0
            }
            slowest = max(measured_parts.items(), key=lambda item: item[1]) if measured_parts else ("none", 0)
            self.state.set_cycle_timing(self._cycle_timing_parts, slowest[0], float(slowest[1]), total_ms)
            warn_ms = int(cfg.get("SLOW_CYCLE_WARN_MS", 5000))
            detail_ms = int(cfg.get("TIMING_DETAIL_LOG_MS", 2000))
            if total_ms >= warn_ms:
                self.log(f"[TIMING] slow_cycle total_ms={total_ms} slowest={slowest[0]}:{slowest[1]}ms details={self._cycle_timing_parts}")
            elif detail_ms > 0 and total_ms >= detail_ms:
                self.log(f"[TIMING] cycle_detail total_ms={total_ms} slowest={slowest[0]}:{slowest[1]}ms details={self._cycle_timing_parts}")
            time.sleep(float(cfg.get("INTERVAL_SECONDS", 2)))

    def _config_control_allowed(self) -> bool:
        checker = getattr(self.config_manager, "control_allowed", None)
        return bool(checker()) if callable(checker) else True

    def _config_startup_mode(self) -> str:
        getter = getattr(self.config_manager, "startup_mode", None)
        return str(getter()) if callable(getter) else "NORMAL"

    def _run_config_recovery_preflight(self, cfg: Dict[str, Any]) -> None:
        """Refresh passive observations while configuration recovery is waiting.

        Startup recovery must never manufacture a device command merely to prove
        readiness.  This path therefore performs only the same bounded telemetry
        and display refreshes used by normal cycles, and leaves the MQTT command
        path completely untouched.
        """
        startup_mode = self._config_startup_mode()
        self._reset_rest_surplus_harvest("CONFIG_RECOVERY_PREFLIGHT")
        self._timed_local_api_snapshot_apply_phase(cfg)
        self._timed_phase("sma_energy_meter_ms", self.update_sma_energy_meter_status, cfg)
        self._timed_phase("cycle_display_metrics_ms", self.update_cycle_display_metrics, cfg)
        self._timed_phase("grid_display_read_ms", self.refresh_grid_power_for_display, cfg)
        with self.state.lock:
            self.state.current_target_power = 0
            self.state.last_target_before_smoothing = 0
            self.state.last_target_after_power_limit = 0
            self.state.target_power_limit_reason = "NONE"
            self.state.last_target_after_smoothing = 0
            self.state.last_target_after_ramp = 0
            self.state.control_reason = startup_mode
            self.state.technical_control_path = "CONFIG_RECOVERY_PREFLIGHT"
            self.state.last_control_action = "Konfigurations-Recovery: nur passive Prüfung, keine Gerätekommandos"
        self.state.set_mode(startup_mode)

    def _observe_settings_ready(self, cfg: Dict[str, Any]) -> None:
        """Feed the configuration state machine from the existing readiness model."""
        try:
            # Local import avoids a module cycle and reuses the exact machine
            # readiness semantics exposed by /ready.
            from web_ui import build_ready_payload

            ready_payload = build_ready_payload(cfg, self.state.readiness_snapshot(cfg.get("ZENDURE_COMMAND_STATE_FRESH_SECONDS", 30)))
            observer = getattr(self.config_manager, "observe_ready", None)
            if not callable(observer):
                return
            try:
                result = observer(bool(ready_payload.get("ready")), proof_revision=str(ready_payload.get("proof_revision") or ""))
            except TypeError:
                # Compatibility for deliberately small test doubles and older
                # external ConfigManager adapters.
                result = observer(bool(ready_payload.get("ready")))
            if result.get("promotion_scheduled"):
                self.log("[CONFIG] Last-Good-Promotion asynchron eingeplant")
            if result.get("promoted"):
                self.log("[CONFIG] Last-Good nach stabilem Ready atomar gefördert")
        except Exception as exc:
            # Last-Good observation is diagnostic/recovery infrastructure and
            # must never make an otherwise healthy control cycle fail.
            self.log(f"[CONFIG] Ready-/Last-Good-Beobachtung fehlgeschlagen: {type(exc).__name__}")

    def _observe_protection_demand(self, cfg: Dict[str, Any], *, configuration_usable=True) -> None:
        """Capture the admitted SOC and intent without consulting dispatch gates.

        The snapshot is diagnostic only; it cannot start an episode, grant
        authority, release a guard or publish. Unloaded episode context is None,
        never an inferred empty persisted latch. No network or database reads.
        """
        with self.state.lock:
            now, mono = time.time(), time.monotonic()
            soc = self.state.battery_soc
            age = self.state.soc_observation_age(now_epoch=now, now_monotonic=mono)
            try:
                fresh = bool(age is not None and 0 <= age <= float(cfg.get("SOC_STALE_TIMEOUT_SECONDS", 90)))
            except (TypeError, ValueError, OverflowError):
                fresh = False
            receipt = self.state._soc_received_monotonic
            stamp = self.state.last_soc_update_epoch
            sample_id = (f"SOC:mono:{float(receipt).hex()}" if receipt is not None else
                         f"SOC:{stamp}" if stamp is not None else None)
            obs = CareObservation(datetime.fromtimestamp(now).date(), soc, fresh, sample_id,
                                  mono, str(cfg.get("MANUAL_MODE", "AUTO")), False)
            known_episode = (self._care_grid_episode if not self._care_grid_clear_failed and
                             (self._care_grid_episode_loaded or self._care_grid_disabled_checked)
                             else None)
            self.state.protection_demand_observation = observe_demand(
                cfg, obs, cycle_id=self.state.loop_counter, observed_epoch=now,
                configuration_usable=configuration_usable, known_episode=known_episode)

    def run_once(self, cfg: Dict[str, Any]) -> None:
        # An active retry is a one-cycle request, not stored wattage or a
        # publish authorization. The current regular control decision owns it.
        self._ensure_command_lifecycle_attrs()
        self._reconcile_pending_command_transport()
        if cfg.get("MANUAL_MODE") != "AUTO":
            self._cancel_auto_return()
        if (getattr(self, "_command_reset_request", None) is not None
                and cfg.get("MANUAL_MODE") != "STOP_HOLD"):
            self._command_reset_request = None
            self.state.command_reset_status = "Reset abgebrochen, STOP/HOLD wurde verlassen."
        request = self._queued_active_resync
        self._queued_active_resync = None
        self._active_resync_in_cycle = request
        # A deferred MIN_SOC action is local to this decision cycle. It is
        # not a retained charging permit, including on an exceptional exit.
        self._night_min_charge_recheck_pending = False
        try:
            self._run_once_impl(cfg)
        except Exception:
            if self._night_min_charge_recheck_pending:
                self._hold_night_min_soc()
            raise
        finally:
            self._night_min_charge_recheck_pending = False
            self._active_resync_in_cycle = None
            if self._direct_http():
                self._sync_stop_incident()

    def _run_once_impl(self, cfg: Dict[str, Any]) -> None:
        now = time.time()
        with self.state.lock:
            if "DEVICE_ID" in cfg:
                self.state.bind_command_readback_context(cfg.get("DEVICE_ID"))
            self.state.loop_counter += 1
            self.state.reset_active_limiters()
            self.state.update_mode_duration()
            # Per-cycle contract flags are recalculated in finish_cycle().
            # Reset them here so early-return paths cannot keep stale
            # "used_for_control" information from the previous cycle.
            self.state.grid_power_used_for_control = False
            self.state.effective_export_power_used_for_control = False
            self.state.soc_used_for_control = False
            self.state.mqtt_command_path_used_for_control = False
            self.state.second_battery_data_used_for_control = False
            self.state.control_required_sources = []
            self.state.control_missing_required_sources = []
            self.state.control_data_quality = "not_evaluated"
            self.state.zendure_local_api_new_success_applied = False
            self.state.zendure_local_api_request_duration_ms = None
            self.state.zendure_local_api_snapshot_apply_ms = None
            # Clear before any early return (config, MQTT, safety, STOP).
            self.state.protection_demand_observation = None
            # Retain the last completed diagnostic while this cycle is running.
            self.state.care_policy_valid = False
            self.state.care_in_season = False
            self.state.care_effective_discharge_floor_soc = None
            self.state.care_dispatched_stage = ""
            self.state.care_dispatched_target_w = 0
            # Read-only PV proposals are never retained as effective status
            # across early returns, SAFE_STATE, STOP, or stale-grid branches.
            self.state.care_pv_shadow_candidate_w = 0
            self.state.care_pv_shadow_extra_w = 0
            self.state.care_pv_shadow_reason = "NOT_EVALUATED"
            self.state.care_pv_shadow_balance_w = None
        if (cfg.get("MANUAL_MODE", "AUTO") != "AUTO"
                or self._battery_care_reserve_soc(cfg) is None):
            self._care_pv_shadow_memory = PvMemory()
            # With care disabled there is no new Care command. A previous
            # positive Care request must not be used as AUTO baseline later.
            if self._care_pv_live_active:
                self._care_pv_return_to_baseline_pending = True
            self._care_pv_live_active = False
        # Manual STOP/explicit Care-Off must never leave the old in-RAM
        # episode authoritative. The persistent latch is cleared by the grid
        # shadow step once the source/safety path reaches it; until then NO
        # new Care grid request is eligible.
        if (cfg.get("BATTERY_CARE_ENABLED") is not True
                or cfg.get("MANUAL_MODE", "AUTO") != "AUTO"):
            self._battery_care_clear_latch_for_explicit_stop()
            self._care_grid_shadow_decision = None
            self._care_grid_persistence_ready = False
        else:
            self._care_grid_disabled_checked = False

        if not self._config_control_allowed():
            self._run_config_recovery_preflight(cfg)
            self._observe_protection_demand(cfg, configuration_usable=False)
            return

        if cfg.get("MQTT_DISCONNECTED_SAFE_STATE", False) and (
                not self.state.mqtt_connected or self.state.mqtt_local_transport_unavailable):
            reason = ("MQTT_LOCAL_TRANSPORT_UNAVAILABLE" if self.state.mqtt_connected
                      else "MQTT_DISCONNECTED")
            self._reset_rest_surplus_harvest(reason)
            self.state.add_limiter(reason)
            self.safe_state("Lokaler MQTT-Sendepfad nicht verfügbar" if self.state.mqtt_connected else "MQTT getrennt")
            # Keep the existing neutralization decision unchanged, but admit
            # passive worker evidence even while the writer is disconnected.
            # This does not start a device request or grant command authority.
            self._timed_local_api_snapshot_apply_phase(cfg)
            self._observe_protection_demand(cfg)
            return

        # SOC-/Zendure-Telemetrie darf vor fest vorgegebenen Betriebsarten aktualisiert
        # werden, weil diese Betriebsarten ohne Netzanschlusspunktmessung funktionieren.
        # Grid/Shelly-kompatible HTTP-/SMA-Daten werden für die Statusseite in festen Modi zusätzlich
        # best-effort aktualisiert, aber nicht als Pflichtquelle für diese Modi benutzt.
        self._timed_local_api_snapshot_apply_phase(cfg)
        if getattr(self, "_channel_request", None):
            self._apply_channel(cfg)
        if getattr(self, "_evcc_change", None):
            self._apply_evcc_change(cfg)
        self._sync_external_owner(cfg)
        if getattr(self, "_auto_incident", None):
            self._observe_auto_return(cfg)
        if self._direct_http() and not self._external_veto(cfg):
            self._observe_smart_transition(cfg)
            self.state.smart_activation_pending = bool(self._smart_attempt_pending)
        if self._http_zero_recovery_attempts:
            self._observe_recovery_change(cfg)
            if self._external_veto(cfg):
                self._recovery_ready.clear()
        if getattr(self, "_command_reset_request", None) is not None:
            self._service_command_reset(cfg)
        self._observe_protection_demand(cfg)
        self._timed_phase("sma_energy_meter_ms", self.update_sma_energy_meter_status, cfg)
        # Per-cycle housekeeping: display/CSV metrics that are derived from
        # asynchronous MQTT/API raw values must be refreshed before any early
        # return path (manual modes, night mode, safe-state). Cross-charge
        # control metrics remain AUTO/grid-dependent and are refreshed later
        # after a valid grid measurement.
        self._timed_phase("cycle_display_metrics_ms", self.update_cycle_display_metrics, cfg)

        if (self._direct_http() and self.mqtt.http_writer.stop_pending
                and cfg.get("MANUAL_MODE") != "STOP_HOLD"):
            self.safe_state("Stopp nicht bestätigt. Gerätebericht und Leistung prüfen.",
                            cause=SafeStateCause.HTTP_SEQUENCE)
            return
        night_active = self.is_night_discharge_active(cfg)
        if not night_active:
            night_exit_neutralized = self.neutralize_ended_night_discharge_if_needed()
            if not night_exit_neutralized:
                self.state.reset_night_discharge_stop_reason()

        fast_mode = self._fast_capture_prepare_mode(cfg)
        manual_mode = str(cfg.get("MANUAL_MODE", "AUTO"))
        # The settings UI displays an effective SOC limit ONLY after the real
        # controller confirms a valid, in-season AUTO/NIGHT policy with fresh
        # SOC. Manual STOP/fixed modes must never advertise Care protection.
        care_reserve = self._battery_care_reserve_soc(cfg)
        care_floor_eligible = bool(manual_mode == "AUTO" and care_reserve is not None
                                   and self.soc_is_fresh(cfg))
        with self.state.lock:
            self.state.care_policy_valid = care_floor_eligible
            self.state.care_in_season = care_floor_eligible
            self.state.care_effective_discharge_floor_soc = (
                max(int(cfg["MIN_SOC_PERCENT"]), care_reserve) if care_floor_eligible else None
            )
        if manual_mode != "AUTO":
            self._fast_capture_force_zero("NON_AUTO_MODE")
            self._reset_rest_surplus_harvest("MODE_CHANGED")
            self._timed_phase("grid_display_read_ms", self.refresh_grid_power_for_display, cfg)
            self._timed_control_phase(self.handle_manual_mode, cfg, manual_mode)
            self._care_grid_live_active = False
            return

        if night_active:
            self._fast_capture_force_zero("NIGHT_MODE")
            self._reset_rest_surplus_harvest("MODE_CHANGED")
            if not self.soc_is_fresh(cfg):
                self._timed_phase("grid_display_read_ms", self.refresh_grid_power_for_display, cfg)
                self.state.add_limiter("SOC_STALE")
                self.safe_state("Nachtmodus blockiert: Zendure SOC fehlt oder ist veraltet",
                                cause=SafeStateCause.NIGHT_SOC_STALE)
                return
            if self.night_reserve_soc_reached(cfg):
                # Der Nachtmodus-Reserve-SOC pausiert nur die feste Nacht-Basisentladung.
                # Danach darf die normale AUTO-Regelung im selben Nachtfenster weiterlaufen,
                # damit Lastspitzen bis zum globalen MIN_SOC abgefangen werden können.
                if not self.pause_fixed_night_discharge_for_reserve_soc(cfg):
                    return
            else:
                self._timed_phase("grid_display_read_ms", self.refresh_grid_power_for_display, cfg)
                self._timed_control_phase(self.handle_night_mode, cfg)
                return

        if not self.soc_is_fresh(cfg):
            self.state.add_limiter("SOC_STALE")
            self.safe_state("Zendure SOC fehlt oder ist veraltet")
            return

        if not self._timed_phase("grid_control_read_ms", self.read_grid_power, cfg):
            return
        self._timed_phase("cycle_display_metrics_ms", self.update_cycle_display_metrics, cfg)
        self._timed_phase("cross_charge_metrics_ms", self.update_cross_charge_control_metrics, cfg)

        grid_power = self.state.grid_power
        # Experimental stage-1 candidate: independent evidence and bounded
        # arithmetic only. Live command authority is NOT connected.
        self._battery_care_pv_shadow_step(cfg)
        self._battery_care_grid_shadow_step(cfg)
        # The existing policy path may have restored a frozen reserve. Refresh
        # the observational record; this does not change dispatch eligibility.
        self._observe_protection_demand(cfg)
        if self._battery_care_grid_dispatch(cfg):
            return
        # A just-ended fixed night discharge can still contribute its old
        # AC output to the measured export. Do not reinterpret that sample
        # as an ordinary AUTO charge request while its explicit zero operation
        # is still being verified. Keep that neutral intent, including its
        # existing retry/uncertainty monitor; no second preparation zero, no
        # mode write, and no active authorization. Care and manual priorities
        # above are unchanged; normal AUTO reevaluates fresh demand once the
        # existing neutralization contract is satisfied.
        if isinstance(self.mqtt, MqttBridge) and grid_power < -float(cfg["DEADBAND_W"]):
            with self.state.lock:
                if (self.state.current_mode == "HOLD"
                        and self.state.command_desired_intent == INTENT_NEUTRALIZE
                        and self.state.command_neutralization_active
                        and self.state.command_neutralization_reason == "NIGHT_WINDOW_ENDED"):
                    self.state.control_reason = "Nachtfenster beendet: Neutralisierung vor AUTO-Ladung wird geprüft"
                    self.state.technical_control_path = "GRID -> NIGHT_MODE -> WINDOW_ENDED -> HOLD"
                    self.state.last_control_action = "NIGHT_WINDOW_ENDED -> WAIT_NEUTRALIZATION"
                    return
        if night_active:
            with self.state.lock:
                night_soc = self.state.battery_soc
            if night_soc is not None and night_soc <= int(cfg["MIN_SOC_PERCENT"]):
                self._fast_capture_force_zero("NIGHT_MIN_SOC")
                self.state.add_limiter("MIN_SOC")
                if grid_power >= -float(cfg["DEADBAND_W"]):
                    # No grid Care dispatch and no ordinary export-charge
                    # path: a deferred positive intent is no longer justified.
                    # Do not issue a redundant neutralization for the path
                    # that already neutralized possible discharge above.
                    if self._night_min_charge_recheck_pending:
                        self._hold_night_min_soc()
                    return
        # The SOC floor is checked BEFORE any branch that may retain an older
        # discharge command (cross-charge, Fast Capture, or deadband HOLD).
        # Clearing an already active discharge is a safety neutralization, not
        # a new independent Battery Care command owner. Charging may resume
        # through the normal AUTO path on the next fresh grid observation.
        with self.state.lock:
            care_soc = self.state.battery_soc
            existing_output = int(self.state.last_output_power or 0)
        care_floor = self._battery_care_reserve_soc(cfg)
        if care_floor is not None and care_soc is not None and care_soc <= care_floor and existing_output > 0:
            self.state.add_limiter("BATTERY_CARE_RESERVE")
            self.soc_limit_hold(
                "Battery Care: geschützte saisonale Reserve erreicht",
                "BATTERY_CARE_RESERVE",
                technical_path="AUTO -> BATTERY_CARE_RESERVE -> HOLD",
            )
            return
        # Unlike the legacy NIGHT reserve, the activated Care reserve must
        # NOT reopen AUTO household discharge for grid import.  At this point
        # any previous NIGHT output has already been neutralized above (or by
        # the active-output guard).  Preserve the distinct export path so a
        # real PV surplus can still charge through the original command owner.
        if (night_active and care_floor is not None and care_soc is not None
                and care_soc <= care_floor and grid_power >= -float(cfg["DEADBAND_W"])):
            self.state.add_limiter("BATTERY_CARE_RESERVE")
            self._recover_night_care_stale_hold(cfg)
            return
        self.update_rest_surplus_harvest_state(cfg, grid_power)

        # AUTO import has its own absolute AC headroom calculation. Applying
        # the generic HOLD correction first would subtract the same SMA load
        # on every cycle, including when Zendure serves only household demand.
        with self.state.lock:
            import_dispatch = (grid_power > cfg["DEADBAND_W"]
                               and self.state.last_input_power == 0
                               and self.state.last_output_power > 0
                               and not self._care_pv_live_active
                               and not self._care_pv_return_to_baseline_pending
                               and not self._fast_capture_return_to_baseline_pending
                               and not self.state.fast_capture_overlay_w)
        if not import_dispatch and self.cross_charge_guard_corrects_existing_target(cfg):
            self._fast_capture_force_zero("CROSS_CHARGE_ACTIVE")
            return

        # Never reverse directly from a live Fast charge overlay into discharge.
        # First remove/release O while preserving B; normal AUTO may choose the
        # opposite direction on the following cycle.
        with self.state.lock:
            fast_overlay = int(self.state.fast_capture_overlay_w or 0)
        if (
            (fast_mode == "active" and fast_overlay > 0)
            or self._fast_capture_return_to_baseline_pending
        ):
            if grid_power > FAST_CAPTURE_IMPORT_ABORT_W:
                self._fast_capture_force_zero("GRID_IMPORT_ABORT")
                self._timed_control_phase(self.handle_charge, cfg, grid_power)
                return
            if grid_power >= -FAST_CAPTURE_MIN_EXPORT_W:
                self._timed_control_phase(self.handle_charge, cfg, grid_power)
                return

        if abs(grid_power) <= cfg["DEADBAND_W"]:
            # Battery Care can reclaim actually observed primary PV charging
            # even at zero export. Never invent a PV opportunity from intent.
            # A previous Care target MUST also return to the isolated ordinary
            # AUTO baseline, otherwise deadband HOLD could latch that target.
            if (self.state.care_pv_shadow_extra_w > 0
                    or self._care_pv_live_active
                    or self._care_pv_return_to_baseline_pending
                    or self._care_grid_live_active):
                self._timed_control_phase(self.handle_charge, cfg, grid_power)
                return
            # High-SOC/Parallel-Harvest darf im Deadband weiter allokieren:
            # Wenn der Primärspeicher stark lädt, aber am Netzanschlusspunkt schon
            # nahe 0 W erreicht ist, soll Zendure kontrolliert Ladeleistung
            # übernehmen dürfen, statt in HOLD bei einem alten Ziel zu verharren.
            if self._rest_surplus_is_active() and bool(cfg.get("HARVEST_HIGH_SMA_SOC_ENABLED", True)):
                self._timed_control_phase(self.handle_charge, cfg, grid_power)
                return
            self._timed_control_phase(self.handle_deadband, cfg)
            return

        if grid_power > 0:
            if self._care_pv_live_active or self._care_pv_return_to_baseline_pending:
                # The PV-only import guard has already vetoed additional Care
                # power. Use the standard charge/command path to withdraw it;
                # do not accidentally preserve the old Care target in HOLD or
                # switch directly to opposite discharge intent.
                self._timed_control_phase(self.handle_charge, cfg, grid_power)
                return
            self._timed_control_phase(self.handle_discharge, cfg, grid_power)
            return

        self._timed_control_phase(self.handle_charge, cfg, grid_power)

    def _battery_care_pv_shadow_step(self, cfg: Dict[str, Any]) -> None:
        """Observe an absolute PV candidate without changing control or commands.

        Disabled/out-of-season requests cost no extra source/network reads. All
        timestamps come from existing collectors, never from our command intent.
        A proposal is NOT proof that the hardware charged or that PV was saved.
        """
        floor = self._battery_care_reserve_soc(cfg)
        with self.state.lock:
            soc = self.state.battery_soc
        eligible = bool(floor is not None and soc is not None and soc < floor
                        and cfg.get("MANUAL_MODE", "AUTO") == "AUTO")
        if not eligible:
            self._care_pv_shadow_memory = PvMemory()
            with self.state.lock:
                self.state.care_pv_shadow_candidate_w = 0
                self.state.care_pv_shadow_extra_w = 0
                self.state.care_pv_shadow_reason = "CARE_NOT_ELIGIBLE"
                self.state.care_pv_shadow_balance_w = None
            return
        from primary_storage_source import primary_storage_integration_enabled
        integrated = bool(primary_storage_integration_enabled(cfg))
        command_ready, _ = self._fast_capture_command_ready()
        now = time.time()
        now_monotonic = time.monotonic()
        with self.state.lock:
            self.state._refresh_admitted_power_status_locked(now, now_monotonic)
            grid_epoch = self.state.grid_power_sample_epoch
            grid_age = (self.state.grid_observation_age(now_epoch=now, now_monotonic=now_monotonic)
                        if self.state._grid_live_admission_seen else
                        self.state._mqtt_observation_age(now, grid_epoch))
            grid_token = self.state.observation_sample_token("grid", now_monotonic=now_monotonic)
            ac_token = self.state.observation_sample_token("ac", now_monotonic=now_monotonic)
            zendure_age = self.state.power_observation_age(now_epoch=now, now_monotonic=now_monotonic)
            primary_age = self.state.primary_observation_age(now_epoch=now, now_monotonic=now_monotonic)
            primary_token = self.state.observation_sample_token("primary", now_monotonic=now_monotonic)
            direction = str(self.state.zendure_power_observation_direction or "UNKNOWN").upper()
            signed = self.state.zendure_power_observation_signed_w
            # AC-grid physical neutrality/charge; never infer from sent target.
            independent = bool(self.state.actual_zendure_power_valid
                               and direction in {"CHARGE", "NEUTRAL"} and signed is not None)
            observation = PvSnapshot(
                monotonic_s=now_monotonic,
                grid_w=self.state.raw_grid_power, grid_sample=grid_token,
                zendure_signed_w=signed, zendure_sample=ac_token,
                primary_integrated=integrated,
                primary_signed_w=self.state.sma_battery_display_power if integrated else None,
                primary_sample=primary_token if integrated else None,
                grid_fresh=bool(self.state.grid_power_valid and grid_age is not None and grid_age <= 15),
                zendure_fresh=bool(independent and zendure_age is not None
                                   and zendure_age <= 15),
                primary_fresh=bool(not integrated or
                                   (self.state.second_battery_data_valid and primary_age is not None
                                    and primary_age <= 15)),
                direction_independent=independent,
                command_ready=command_ready,
            )
            # Isolation: published B+Care (or B+Fast) is NEVER the next B.
            baseline = (self._care_pv_baseline_target_w
                        if (self._care_pv_live_active or self._care_pv_return_to_baseline_pending or self._care_grid_live_active)
                        else max(0, int(self.state.last_input_power or 0)
                                 - (int(self.state.fast_capture_overlay_w or 0)
                                    if self._fast_capture_last_mode == "active" else 0)))
        proposal = allocate_care_pv(
            observation, self._care_pv_shadow_memory,
            care_eligible=True, normal_baseline_w=baseline,
            max_charge_w=self._fast_capture_effective_zendure_limit_w(cfg),
        )
        self._care_pv_shadow_memory = proposal.memory
        with self.state.lock:
            self.state.care_pv_shadow_candidate_w = proposal.absolute_target_w
            self.state.care_pv_shadow_extra_w = proposal.care_extra_w
            self.state.care_pv_shadow_reason = proposal.reason
            self.state.care_pv_shadow_balance_w = proposal.pv_balance_estimate_w

    def _battery_care_clear_latch_for_explicit_stop(self) -> None:
        """Clear an old grid latch even if STOP returns before sensor reads.

        A disabled fresh install with no events DB never creates one. On an
        actual clearing I/O failure, keep refusing a new grid request until
        the original DB becomes writable again.
        """
        if self._care_grid_disabled_checked and not self._care_grid_clear_failed:
            return
        try:
            if (self._care_grid_episode_loaded and self._care_grid_episode_signature is not None
                    or self._care_grid_episode_store.exists()):
                self._care_grid_episode_store.save(CareEpisode())
            self._care_grid_episode = CareEpisode()
            self._care_emergency_episode_live = False
            self._care_grid_episode_signature = None
            self._care_grid_episode_loaded = False
            self._care_grid_disabled_checked = True
            self._care_grid_clear_failed = False
        except (CareEpisodePersistenceError, OSError):
            self._care_grid_disabled_checked = False
            self._care_grid_clear_failed = True

    def _battery_care_persist_episode(self, episode: CareEpisode) -> None:
        """Persist a changed grid latch BEFORE promoting its command intent."""
        new_signature = CareEpisodeStore.signature(episode)
        if new_signature != self._care_grid_episode_signature:
            self._care_grid_episode_store.save(episode)
            self._care_grid_episode_signature = new_signature
        if episode.active_level == 3:
            if not self._care_emergency_episode_live:
                self._care_emergency_episode_generation += 1
                self._care_emergency_episode_live = True
        else:
            self._care_emergency_episode_live = False
        self._care_grid_episode = episode
        self._care_grid_persistence_ready = True

    def _care_evcc_preparation(self, cfg):
        """May a fresh emergency request enter the existing static preparation?

        Never acknowledge a write here. Only the normal sender may activate
        SmartMode, prepare a direction and subsequently issue a power limit.
        """
        st = self.state
        if (getattr(self.mqtt, "evcc", None) is None or self._external_veto(cfg)
                or self._care_grid_live_active or not self._direct_http()
                or cfg.get("MANUAL_MODE") != "AUTO" or not self._config_control_allowed()
                or st.command_continuity_arm_failed or st.command_not_effective_active
                or st.command_late_effect_guard_active or st.command_uncertain_mqtt_active
                or not self.soc_is_fresh(cfg) or self.mqtt.pending_command_observation()[0]):
            return False
        evidence = self._smart_evidence(cfg)
        if not evidence or not st.qualified_neutral_receipt_group(cfg, 15, 0, local_reset=True):
            return False
        smart = evidence[0][2]
        if st.command_neutralization_active:
            # At startup a rejected zero pair with SmartMode off is not an
            # attempted write. Retain every fence for any actual operation.
            rec = st.command_last_dispatch_record
            if (smart != 0 or st.command_publish_event_id or st.command_last_accepted_dispatch
                    or self._last_active_dispatch_for_fence or self._preparation_pending
                    or not rec or rec.desired.intent != INTENT_NEUTRALIZE or not rec.receipts
                    or any(r.attempted or r.status != LOCAL_REJECTED for r in rec.receipts)):
                return False
        if smart == 0:
            return not self._smart_attempt_pending
        return bool(smart == 1 and st.zendure_flash_protection_active
                    and st.command_state_gate_state in (COMMAND_GATE_WAIT_SMART_MODE,
                                                        COMMAND_GATE_WAIT_FULL_STATE)
                    and self._desired_command_batch is not None
                    and self._desired_command_batch.reason == "BATTERY_CARE_EMERGENCY")

    def _battery_care_grid_shadow_step(self, cfg: Dict[str, Any]) -> None:
        """Evaluate source-backed grid/urgent-care intent, WITHOUT issuing it.

        The existing command pipeline remains the ONLY command owner. This
        deliberately never publishes MQTT; no grid authority or real charging
        effectiveness can be inferred from the shadow decision.
        """
        # Restore the stored reserve before considering new grid authority.
        # DB/readback errors must never silently reset the episode to today's
        # possibly lower R or allow a new emergency command.
        self._care_grid_persistence_ready = False
        self._care_grid_http_continuation = False
        if cfg.get("BATTERY_CARE_ENABLED") is not True:
            self._battery_care_clear_latch_for_explicit_stop()
            self._care_grid_shadow_decision = None
            return
        if self._care_grid_clear_failed:
            self._care_grid_shadow_decision = None
            return
        try:
            if not self._care_grid_episode_loaded:
                self._care_grid_episode = self._care_grid_episode_store.load()
                self._care_grid_episode_signature = CareEpisodeStore.signature(self._care_grid_episode)
                self._care_grid_episode_loaded = True
        except CareEpisodePersistenceError:
            self._care_grid_shadow_decision = None
            return
        try:
            care = CareConfig(
                enabled=True,
                season_start=cfg.get("BATTERY_CARE_SEASON_START_MM_DD"),
                season_end=cfg.get("BATTERY_CARE_SEASON_END_MM_DD"),
                reserve_soc=cfg.get("BATTERY_CARE_RESERVE_SOC_PERCENT"),
                grid_trigger_soc=cfg.get("BATTERY_CARE_GRID_TRIGGER_SOC_PERCENT"),
                emergency_soc=cfg.get("BATTERY_CARE_EMERGENCY_SOC_PERCENT"),
                grid_charge_cap_w=cfg.get("BATTERY_CARE_GRID_CHARGE_MAX_POWER_W"),
            )
            if care.validate(int(cfg["MAX_SOC_PERCENT"]), int(cfg["MAX_CHARGE_POWER_W"])):
                self._care_grid_shadow_decision = None
                self._battery_care_persist_episode(CareEpisode())
                return
            command_ready, _ = self._harvest_command_path_diagnostics()
            with self.state.lock:
                mqtt_uncertain = self.state.command_uncertain_mqtt_active
                live = self.state.zendure_mqtt_live_confirmed
                command_ready = bool(command_ready
                    and not self.state.command_neutralization_active
                    and not self.state.command_late_effect_guard_active)
            if command_ready and self._care_grid_live_active and not live and isinstance(self.mqtt, MqttBridge):
                # A locally accepted Care request can remain the current
                # intention while independent HTTP evidence is evaluated.
                # This is not a new dispatch permit or a device ACK.
                self._care_grid_http_continuation = self._care_http_hold_eligible(cfg)
                command_ready = self._care_grid_http_continuation
            else:
                command_ready = bool(command_ready and not mqtt_uncertain)
            # Deliberately not checking cross_charge_guard_latched above:
            # it is an ECONOMIC guard bypassed only by later fully-authorized
            # emergency dispatch; device/SmartMode/safety gates still apply.
            integrated = bool(primary_storage_integration_enabled(cfg))
            now = time.time()
            now_monotonic = time.monotonic()
            with self.state.lock:
                self.state._refresh_admitted_power_status_locked(now, now_monotonic)
                readings = GridInputs(
                    today=datetime.now().date(), now_epoch=now,
                    monotonic_s=now_monotonic,
                    manual_mode=str(cfg.get("MANUAL_MODE", "AUTO")),
                    soc=(self.state.battery_soc if not self.state._selected_soc_owner
                         or self.state._soc_received_monotonic is not None else None),
                    soc_epoch=self.state.last_soc_update_epoch,
                    soc_timeout_s=float(cfg.get("SOC_STALE_TIMEOUT_SECONDS", 90)),
                    soc_received_monotonic=self.state._soc_received_monotonic,
                    grid_w=self.state.raw_grid_power,
                    grid_epoch=self.state.grid_power_sample_epoch,
                    grid_received_monotonic=self.state.grid_power_sample_monotonic,
                    grid_live_admitted=self.state._grid_live_admission_seen,
                    grid_valid=bool(self.state.grid_power_valid),
                    device_power_w=self.state.zendure_power_observation_signed_w,
                    device_power_epoch=self.state.zendure_power_observation_updated_epoch,
                    device_power_received_monotonic=self.state._power_observation_received_monotonic,
                    device_power_live_admitted=self.state._power_live_admission_seen,
                    device_power_valid=bool(self.state.actual_zendure_power_valid),
                    device_power_direction=str(self.state.zendure_power_observation_direction or "UNKNOWN"),
                    command_ready=command_ready,
                    primary_integrated=integrated,
                    primary_power_w=self.state.sma_battery_display_power if integrated else None,
                    primary_soc=self.state.primary_property_value("soc", 15, now_monotonic=now_monotonic) if integrated else None,
                    primary_epoch=self.state.last_sma_battery_update_epoch if integrated else None,
                    primary_received_monotonic=self.state.last_sma_battery_update_monotonic,
                    primary_floor_received_monotonic=self.state.primary_storage_current_discharge_floor_last_update_monotonic,
                    primary_live_admitted=self.state.primary_storage_last_success_monotonic is not None,
                    primary_valid=bool(self.state.second_battery_data_valid and
                                       self.state.second_battery_data_fresh),
                    primary_floor_supported=bool(self.state.primary_storage_current_discharge_floor_supported),
                    primary_floor_soc=self.state.primary_storage_current_discharge_floor_soc_percent,
                    primary_floor_epoch=self.state.primary_storage_current_discharge_floor_last_update_epoch,
                    primary_floor_valid=bool(self.state.primary_storage_current_discharge_floor_valid and
                                             self.state.primary_storage_current_discharge_floor_fresh),
                )
            # A veto cannot start a grid episode or bank a future emergency
            # charge. Preserve the existing reserve latch, not a watt request.
            if self._external_veto(cfg):
                self._care_grid_http_continuation = False
                self._care_grid_shadow_decision = None
                return
            obs = observe_grid_policy(readings)
            if (not command_ready and obs.soc_fresh and obs.soc is not None
                    and obs.grid_fresh and obs.zendure_power_fresh
                    and (obs.soc <= care.emergency_soc or self._care_grid_episode.active_level == 3)
                    and self._care_evcc_preparation(cfg)):
                from dataclasses import replace
                # Only propose preparation. Re-run the same source and
                # freshness policy; never force a positive safety result.
                obs = observe_grid_policy(replace(readings, command_ready=True))
            decision = decide_care(
                care, obs, self._care_grid_episode,
                normal_min_soc=int(cfg["MIN_SOC_PERCENT"]),
                max_charge_w=int(cfg["MAX_CHARGE_POWER_W"]),
                maximum_soc=int(cfg["MAX_SOC_PERCENT"]),
            )
            self._battery_care_persist_episode(decision.episode)
            # Do not start a new charge while a second reserve observation
            # is pending after EVCC has returned authority.
            if (getattr(self.mqtt, "evcc", None) is not None and not self._care_grid_live_active
                    and decision.reason == "reserve_recovery_confirmation_pending"):
                self._care_grid_shadow_decision = None
                return
            self._care_grid_shadow_decision = decision
        except (ValueError, TypeError, OverflowError, KeyError, CareEpisodePersistenceError):
            # No shadow error can create or retain an active charge command.
            self._care_grid_shadow_decision = None

    def _battery_care_grid_dispatch(self, cfg: Dict[str, Any]) -> bool:
        """One-owner grid-care command arbitration (never a second publisher).

        PV redistribution remains preferable when independently available;
        stage-3's cross-charge bypass is economic ONLY. This development
        branch is not release-qualified without restart/incident/physical QA.
        """
        decision = (self._care_grid_shadow_decision
                    if self._care_grid_persistence_ready else None)
        grid_intent = bool(decision is not None and
                           decision.stage in (CareStage.GRID_REQUESTED,
                                              CareStage.EMERGENCY_REQUESTED) and
                           decision.requested_charge_w > 0)
        # Stage 1 uses the standard absolute-target charge handler. An active
        # grid request must not commandeer PV power already known to be useful.
        with self.state.lock:
            pv_extra = int(self.state.care_pv_shadow_extra_w or 0)
            existing_output = int(self.state.last_output_power or 0)
        if grid_intent and pv_extra > 0:
            return False

        if not grid_intent:
            if not self._care_grid_live_active:
                return False
            # A grid-care episode ended or lost eligibility. Its last command
            # cannot leak into ordinary AUTO/HOLD; neutralize via the same
            # effect/readback/late-guard owner before normal AUTO can resume.
            signed = self._publish_signed_target(0, force_zero=True,
                                                  reason="BATTERY_CARE_GRID_EXIT")
            with self.state.lock:
                self.state.last_input_power = max(0, int(signed))
                self.state.last_output_power = max(0, -int(signed))
                self.state.current_target_power = abs(int(signed))
                self.state.last_target_after_ramp = abs(int(signed))
                self.state.control_reason = "Battery Care: Netzladeepisode beendet oder pausiert"
                self.state.technical_control_path = "BATTERY_CARE -> GRID_EXIT -> NEUTRAL"
                self.state.last_control_action = "GRID_CARE_EXIT -> 0 W angefordert"
            self.state.set_mode("HOLD")
            self._care_grid_live_active = False
            return True

        if existing_output > 0:
            # Never directly reverse from discharge to grid charge. Existing
            # neutralization/late-effect guards remain authoritative.
            self._publish_signed_target(0, force_zero=True,
                                        reason="BATTERY_CARE_GRID_DIRECTION_NEUTRALIZE")
            with self.state.lock:
                self.state.last_output_power = 0
                self.state.last_input_power = 0
                self.state.current_target_power = 0
                self.state.control_reason = "Battery Care: Richtungswechsel wird neutralisiert"
                self.state.technical_control_path = "BATTERY_CARE -> NEUTRALIZE_BEFORE_GRID_CHARGE"
            self.state.set_mode("HOLD")
            return True

        target = min(int(decision.requested_charge_w),
                     self._fast_capture_effective_zendure_limit_w(cfg))
        if target <= 0:
            # A changed device/BMS limit must not leave yesterday's Care
            # input command active. The publisher retains its own guards.
            with self.state.lock:
                previously_charging = self.state.last_input_power > 0
            if self._care_grid_live_active or previously_charging:
                self._publish_signed_target(0, force_zero=True,
                                            reason="BATTERY_CARE_GRID_DEVICE_CAP_STOP")
                with self.state.lock:
                    self.state.last_input_power = 0
                    self.state.current_target_power = 0
                self._care_grid_live_active = False
            return True
        if not decision.allow_emergency_cross_charge_exception:
            corrected = self._apply_symmetric_cross_charge_limit(cfg, target)
            target = int(corrected.get("target", 0))
            if target <= 0:
                # Economic veto applies without exception to regular care.
                with self.state.lock:
                    previously_charging = bool(self.state.last_input_power > 0)
                if self._care_grid_live_active or previously_charging:
                    self._publish_signed_target(0, force_zero=True,
                                                reason="BATTERY_CARE_GRID_CROSS_CHARGE_STOP")
                    with self.state.lock:
                        self.state.last_input_power = 0
                        self.state.last_output_power = 0
                        self.state.current_target_power = 0
                    self.state.set_mode("HOLD")
                    self._care_grid_live_active = False
                return True
        self._fast_capture_force_zero("BATTERY_CARE_GRID_CHARGE")
        # No active PV or Fast target can be inherited as next AUTO baseline.
        self._care_pv_live_active = False
        self._care_pv_baseline_target_w = 0
        self._care_pv_return_to_baseline_pending = True
        care_reason = ("BATTERY_CARE_EMERGENCY" if decision.allow_emergency_cross_charge_exception
                       else "BATTERY_CARE_GRID_MAINTENANCE")
        held_http = False
        # The owner sync separately withdraws our previous command. Do not
        # count the old HTTP target as accepted while a handover is pending.
        blocked_external = self._external_veto(cfg)
        preparing = False
        if blocked_external:
            sent = 0
            self.state.add_limiter("EXTERNAL_EVCC_OVERRIDE")
        elif self._care_grid_http_continuation:
            # Keep only the exact current accepted target. Changed limits or
            # lost qualification must not inherit the earlier intent/permit.
            with self.state.lock:
                soc = self.state.battery_soc
            if (target != self._current_signed_target() or not self.soc_is_fresh(cfg)
                    or soc is None or soc >= int(cfg["MAX_SOC_PERCENT"])
                    or self._clamp_signed_target_to_device_limits(target, cfg) != target
                    or not self._care_http_hold_eligible(cfg)):
                sent = self._publish_signed_target(0, force_zero=True,
                                                  reason="BATTERY_CARE_HTTP_CONTINUATION_STOP")
            else:
                request = self._active_resync_in_cycle
                reserve = decision.episode.target_reserve_soc
                if (request is not None and request[1] == "RESYNC_AFTER_HTTP_ZERO_READBACK"
                        and reserve is not None and soc < reserve
                        and self._active_resync_eligible(INTENT_CHARGE, cfg)):
                    sent = self._publish_signed_target(target, reason=care_reason,
                                                       require_active_resync=True)
                else:
                    # No publisher call: even a lost local dedupe cache cannot
                    # generate a new write before the evidence window permits it.
                    sent = target
                    held_http = True
        else:
            before = self.state.command_last_dispatch_record
            sent = self._publish_signed_target(target, reason=care_reason)
            if getattr(self.mqtt, "evcc", None) is not None and self._direct_http():
                receipt = self.state.command_last_dispatch_record
                if not receipt or receipt is before or not receipt.active_limit_accepted:
                    # An intent or a static mode operation is not a live charge.
                    preparing = True
                    sent = 0
        self._care_grid_live_active = bool(sent > 0)
        with self.state.lock:
            self.state.last_input_power = max(0, int(sent))
            self.state.last_output_power = max(0, -int(sent))
            self.state.current_target_power = abs(int(sent))
            self.state.last_target_before_smoothing = target
            self.state.last_target_after_power_limit = target
            self.state.last_target_after_smoothing = target
            self.state.last_target_after_ramp = abs(int(sent))
            self.state.control_reason = (
                "Battery Care: Notladung angefordert" if decision.allow_emergency_cross_charge_exception
                else "Battery Care: geregelte Netzpflege angefordert"
            )
            self.state.technical_control_path = (
                "BATTERY_CARE -> EMERGENCY -> COMMAND_OWNER" if decision.allow_emergency_cross_charge_exception
                else "BATTERY_CARE -> GRID_MAINTENANCE -> CROSS_CHARGE -> COMMAND_OWNER"
            )
            self.state.last_control_action = (f"CARE_GRID_REQUEST -> {sent} W (ohne neuen Publish)"
                                              if held_http else f"CARE_GRID_REQUEST -> {sent} W")
            if preparing:
                self.state.control_reason = "Netzladung wartet auf bestätigte Gerätebereitschaft."
                self.state.last_control_action = "CARE_GRID_PREPARING"
            if blocked_external:
                self.state.care_dispatched_stage = ""
                self.state.care_dispatched_target_w = 0
                self.state.control_reason = (
                    "Notladebedarf bei EVCC-Sperre. Speicher vor Ort prüfen."
                    if decision.allow_emergency_cross_charge_exception else
                    "Netzpflege wartet auf Übergabe durch EVCC.")
                self.state.last_control_action = "CARE_GRID_EXTERNAL_VETO"
            # Distinguish an issued command from an effect/readback observation.
            if sent > 0:
                self.state.care_dispatched_stage = (
                    "EMERGENCY_REQUESTED" if decision.allow_emergency_cross_charge_exception
                    else "GRID_REQUESTED"
                )
                self.state.care_dispatched_target_w = int(sent)
        self.state.set_mode("CHARGE" if sent > 0 else "HOLD")
        return True

    @staticmethod
    def _grid_config_context(cfg: Dict[str, Any]) -> tuple:
        source = str(cfg.get("GRID_METER_SOURCE", "shelly_http") or "shelly_http")
        if source == "sma_energy_meter_udp":
            return (source, *SmaEnergyMeterClient.configuration_key(cfg))
        return (source, str(cfg.get("SHELLY_IP", "") or ""))

    def update_sma_energy_meter_status(self, cfg: Dict[str, Any]) -> None:
        """Keep the passive SMA direct source listener and status snapshot current."""
        context = self._grid_config_context(cfg)
        self.state.bind_grid_context(context)
        try:
            self.sma_energy_meter.ensure_started(cfg)
            snap = self.sma_energy_meter.snapshot()
            with self.state.lock:
                if context[0] == "sma_energy_meter_udp":
                    self.state.bind_grid_context(context, snap.generation)
                self.state.sma_energy_meter_enabled = snap.enabled
                self.state.sma_energy_meter_running = snap.running
                self.state.sma_energy_meter_power_w = grid_power_or_none(snap.last_power_w)
                self.state.sma_energy_meter_consumption_power_w = grid_power_or_none(snap.last_consumption_power_w)
                self.state.sma_energy_meter_feedin_power_w = grid_power_or_none(snap.last_feedin_power_w)
                self.state.sma_energy_meter_last_epoch = snap.last_received_epoch
                self.state.sma_energy_meter_susy_id = snap.last_susy_id
                self.state.sma_energy_meter_serial_number = snap.last_serial_number
                self.state.sma_energy_meter_packet_count = snap.packet_count
                self.state.sma_energy_meter_decode_count = snap.decode_count
                self.state.sma_energy_meter_ignored_count = snap.ignored_count
                self.state.sma_energy_meter_error_count = snap.error_count
                self.state.sma_energy_meter_last_error = snap.last_error
                self.state.sma_energy_meter_group = snap.configured_group
                self.state.sma_energy_meter_port = snap.configured_port
                self.state.sma_energy_meter_interface = snap.configured_interface
                self.state.sma_energy_meter_resolved_interface_ip = snap.resolved_interface_ip
                self.state.sma_energy_meter_configured_susy_id = snap.configured_susy_id
                self.state.sma_energy_meter_configured_serial = snap.configured_serial
                self.state.sma_energy_meter_selected_device_key = snap.selected_device_key
                self.state.sma_energy_meter_selected_device_matched = snap.selected_device_matched
                self.state.sma_energy_meter_detected_device_count = snap.detected_device_count
                self.state.sma_energy_meter_devices_json = snap.devices_json
                self.state.sma_energy_meter_socket_mode = snap.configured_socket_mode
                self.state.sma_energy_meter_effective_socket_mode = snap.effective_socket_mode
                self.state.sma_energy_meter_bind_address = snap.bind_address
                self.state.sma_energy_meter_bind_mode = snap.bind_mode
                self.state.sma_energy_meter_reuseaddr_enabled = snap.reuseaddr_enabled
                self.state.sma_energy_meter_reuseport_requested = snap.reuseport_requested
                self.state.sma_energy_meter_reuseport_supported = snap.reuseport_supported
                self.state.sma_energy_meter_reuseport_enabled = snap.reuseport_enabled
                self.state.sma_energy_meter_reuseport_error = snap.reuseport_error
                self.state.sma_energy_meter_multicast_if_set = snap.multicast_if_set
                self.state.sma_energy_meter_packet_rate_per_min = snap.packet_rate_per_min
                self.state.sma_energy_meter_packet_gap_warn_s = snap.packet_gap_warn_s
                self.state.sma_energy_meter_last_packet_gap_s = snap.last_packet_gap_s
                self.state.sma_energy_meter_max_packet_gap_s = snap.max_packet_gap_s
                self.state.sma_energy_meter_last_large_gap_s = snap.last_large_gap_s
                self.state.sma_energy_meter_last_large_gap_age_seconds = (
                    max(0, int(time.time() - snap.last_large_gap_epoch)) if snap.last_large_gap_epoch is not None else None
                )
            self._log_sma_diagnostics_if_needed(cfg, snap)
        except Exception as exc:
            with self.state.lock:
                self.state.sma_energy_meter_error_count += 1
                self.state.sma_energy_meter_last_error = str(exc)

    def _log_sma_diagnostics_if_needed(self, cfg: Dict[str, Any], snap) -> None:
        """Write compact SMA coexistence diagnostics to runtime log when enabled.

        Requires FILE_LOG_ENABLED=true to persist in zendure_runtime.log. DEBUG=true
        additionally mirrors the line to stdout via self.log().
        """
        if not snap.enabled:
            return
        if not cfg.get("SMA_ENERGY_METER_LOG_DIAGNOSTICS", False):
            return
        now = time.time()
        interval_s = max(10, int(cfg.get("SMA_ENERGY_METER_LOG_INTERVAL_SECONDS", 60) or 60))
        diag_key = (
            snap.enabled, snap.running, snap.configured_socket_mode, snap.effective_socket_mode,
            snap.bind_address, snap.bind_mode, snap.reuseport_enabled, snap.resolved_interface_ip,
            snap.configured_serial, snap.configured_susy_id,
        )
        gap_epoch = snap.last_large_gap_epoch
        should_log = False
        if diag_key != self._last_sma_diag_key:
            should_log = True
            self._last_sma_diag_key = diag_key
        if gap_epoch is not None and gap_epoch != self._last_sma_large_gap_epoch:
            should_log = True
            self._last_sma_large_gap_epoch = gap_epoch
        if now - float(self._last_sma_diag_log_epoch or 0.0) >= interval_s:
            should_log = True
        if not should_log:
            return
        self._last_sma_diag_log_epoch = now
        age = snap.age_s
        parts = [
            "[SMA_DIAG]",
            f"enabled={int(bool(snap.enabled))}",
            f"running={int(bool(snap.running))}",
            f"source={cfg.get('GRID_METER_SOURCE', '')}",
            f"socket_mode={snap.configured_socket_mode}",
            f"effective_socket_mode={snap.effective_socket_mode}",
            f"bind={snap.bind_address or '-'}:{snap.configured_port}",
            f"bind_mode={snap.bind_mode or '-'}",
            f"group={snap.configured_group}",
            f"iface={snap.configured_interface or '-'}",
            f"iface_ip={snap.resolved_interface_ip or '-'}",
            f"reuseaddr={int(bool(snap.reuseaddr_enabled))}",
            f"reuseport_requested={int(bool(snap.reuseport_requested))}",
            f"reuseport_supported={int(bool(snap.reuseport_supported))}",
            f"reuseport_enabled={int(bool(snap.reuseport_enabled))}",
            f"multicast_if={int(bool(snap.multicast_if_set))}",
            f"packets={snap.packet_count}",
            f"decoded={snap.decode_count}",
            f"ignored={snap.ignored_count}",
            f"errors={snap.error_count}",
            f"rate_per_min={snap.packet_rate_per_min}",
            f"age_s={age if age is not None else '-'}",
            f"last_gap_s={snap.last_packet_gap_s if snap.last_packet_gap_s is not None else '-'}",
            f"max_gap_s={snap.max_packet_gap_s if snap.max_packet_gap_s is not None else '-'}",
            f"large_gap_s={snap.last_large_gap_s if snap.last_large_gap_s is not None else '-'}",
            f"selected={snap.selected_device_key or '-'}",
            f"detected_devices={snap.detected_device_count}",
            f"last_error={str(snap.last_error).replace(' ', '_')}",
        ]
        if snap.reuseport_error:
            parts.append(f"reuseport_error={str(snap.reuseport_error).replace(' ', '_')}")
        self.log(" ".join(parts))

    def read_grid_power(self, cfg: Dict[str, Any], *, for_control: bool = True) -> bool:
        """Read the configured grid power source.

        Default remains the Shelly-compatible HTTP source.  RC2 adds an optional direct SMA
        Energy Meter / Sunny Home Manager UDP source.  The direct SMA listener
        is cached/asynchronous, so this read never waits for a fresh UDP packet.

        for_control=True keeps the historical AUTO safety behavior: stale grid
        data may move AUTO into Safe-State. for_control=False is a best-effort
        telemetry refresh for UI/CSV/status in modes that deliberately do not
        require grid data, e.g. fixed night discharge or STOP/HOLD. A display
        refresh must never stop those modes.
        """
        source = str(cfg.get("GRID_METER_SOURCE", "shelly_http") or "shelly_http")
        if source == "sma_energy_meter_udp":
            source_label = "SMA Home Manager direkt"
            source_display = "SMA Home Manager direkt (UDP)"
        else:
            source_label = "Shelly-kompatible HTTP-Quelle"
            source_display = "Shelly-kompatible HTTP-Quelle"
        context = self._grid_config_context(cfg)
        self.state.bind_grid_context(context)
        stale_timeout_key = "SMA_ENERGY_METER_STALE_TIMEOUT_SECONDS" if source == "sma_energy_meter_udp" else "SHELLY_STALE_TIMEOUT_SECONDS"
        limiter_code = "SMA_GRID_STALE" if source == "sma_energy_meter_udp" else "SHELLY_STALE"
        try:
            if source == "sma_energy_meter_udp":
                observation = self.sma_energy_meter.read_grid_observation(cfg)
                self.state.bind_grid_context(context, observation.generation)
                raw = observation.last_power_w
                source_sample_epoch = observation.last_received_epoch
                source_sample_monotonic = observation.last_received_monotonic
            else:
                raw = self.shelly.read_grid_power(cfg)
                source_sample_monotonic = time.monotonic()
                source_sample_epoch = time.time()
            receipt_age = self.state._mqtt_observation_age(time.monotonic(), source_sample_monotonic)
            if receipt_age is None:
                raise RuntimeError("Netzleistungsdaten: ungültige monotone Empfangszeit")
            plausibility_limit = float(cfg.get("GRID_POWER_PLAUSIBILITY_MAX_ABS_W", 30000) or 30000)
            raw = parse_grid_power(raw, maximum_abs_w=plausibility_limit)
            # Prepare the original receipt before any filter/state mutation.
            source_sample_epoch = float(source_sample_epoch)
            now = time.time()
            now_text = datetime.now().strftime("%H:%M:%S")
            guard = (self.sma_energy_meter.observation_guard(observation)
                     if source == "sma_energy_meter_udp" else nullcontext())
            with guard, self.state.lock:
                smoothed = self.state.update_power_history(
                    raw, int(cfg["MOVING_AVERAGE_SAMPLES"]), source=source,
                    device_key=observation.selected_device_key if source == "sma_energy_meter_udp" else "",
                    received_monotonic=source_sample_monotonic,
                )
                self.state.raw_grid_power = raw
                self.state.grid_power = smoothed
                self.state.current_rule_deviation = round(smoothed, 1)
                self.state.last_shelly_update_epoch = now
                self.state.grid_power_sample_epoch = source_sample_epoch
                self.state.grid_power_sample_monotonic = source_sample_monotonic
                self.state._grid_live_admission_seen = True
                self.state.last_shelly_update_time = now_text
                self.state.grid_meter_source = source
                self.state.raw_grid_source = source_display
                self.state.grid_power_valid = True
                self.state.grid_power_used_for_control = bool(for_control)
                self.state.grid_power_age_seconds = int(receipt_age)
                self.state.grid_power_validity_reason = "OK"
            if cfg.get("LOG_VALUES", False):
                suffix = "Regelung" if for_control else "Anzeige"
                self.log(f"[GRID/{suffix}/{source_label}] Rohwert: {raw:.1f} W | Mittelwert: {smoothed:.1f} W")
            return True
        except Exception as exc:
            if source == "sma_energy_meter_udp":
                self.state.bind_grid_context(context, getattr(self.sma_energy_meter, "generation", None))
            self.state.set_error(f"{source_label} Fehler: {exc}")
            with self.state.lock:
                self.state.grid_meter_source = source
                self.state.raw_grid_source = source_display
                self.state.grid_power_used_for_control = False
                age = self.state.grid_observation_age()
                self.state.grid_power_age_seconds = int(age) if age is not None else None
                if isinstance(exc, GridPowerRejected):
                    self.state.grid_rejected_count_since_start += 1
                    self.state.grid_last_rejected_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                    self.state.grid_last_rejected_code = exc.code
                    self.state.grid_last_rejected_reason = (
                        "unplausibler Messwert" if exc.code == "GRID_OUT_OF_RANGE"
                        else "ungültiger numerischer Messwert")
                    self.state.grid_last_rejected_value_w = exc.value_w
                    self.state.grid_power_validity_reason = str(exc)
                else:
                    self.state.grid_power_validity_reason = f"{source_label} nicht aktuell"
            with self.state.lock:
                grid_age = self.state.grid_observation_age()
            if not for_control:
                return False
            if cfg.get("SAFE_STATE_ON_SHELLY_ERROR", True):
                if grid_age is None or grid_age > cfg.get(stale_timeout_key, 15):
                    self.state.add_limiter(limiter_code)
                    self.safe_state(f"{source_label} Netzleistungsdaten nicht aktuell",
                                    cause=SafeStateCause.GRID_STALE)
                    return False
            raise

    def refresh_grid_power_for_display(self, cfg: Dict[str, Any]) -> bool:
        """Best-effort grid telemetry refresh for status/CSV.

        This is intentionally separate from the AUTO control read. It keeps the
        status page alive in fixed night discharge and STOP/HOLD, but a failed
        read must not make those modes depend on grid data.
        """
        return self.read_grid_power(cfg, for_control=False)


    def mqtt_soc_is_fresh(self, cfg: Dict[str, Any]) -> bool:
        with self.state.lock:
            soc = self.state.mqtt_battery_soc
            age = self.state.soc_observation_age("MQTT")
        return soc is not None and age is not None and age <= cfg.get("SOC_STALE_TIMEOUT_SECONDS", 90)

    def zendure_power_is_fresh(self, cfg: Dict[str, Any]) -> bool:
        age = self.state.selected_ac_power_age()
        return age is not None and age <= cfg.get("ZENDURE_POWER_STALE_TIMEOUT_SECONDS", 90)

    def update_zendure_telemetry_from_local_api(self, cfg: Dict[str, Any]) -> None:
        """Compatibility wrapper for the RC18 immutable snapshot apply."""
        self.update_zendure_telemetry_from_local_api_snapshot(cfg)

    def update_zendure_telemetry_from_local_api_snapshot(self, cfg: Dict[str, Any]) -> bool:
        """Apply at most one new worker snapshot in the controller thread.

        The method performs no network I/O and never waits for the worker. It
        returns ``True`` for a new worker snapshot/attempt or a changed selection.
        """
        worker = self.zendure_api_worker
        if worker is None:
            return False

        # State -> worker-config -> immutable snapshot. The HTTP worker never
        # acquires State. Queue diagnostics and flush only after both locks.
        events = []
        with self.state.lock, worker.admission_context() as (worker_cfg, accepting):
            snapshot = worker.latest_snapshot()
            processed = self._apply_local_api_snapshot_locked(cfg, snapshot, worker_cfg, accepting, events)
        for event_type, values in events:
            self._write_local_api_runtime_event(cfg, event_type, values)
        return processed

    def _apply_local_api_snapshot_locked(self, cfg, snapshot, worker_cfg, accepting, events):
        """Commit report/selection atomically under the state and worker-config guards."""
        def emit(event_type, values):
            events.append((event_type, values))

        current_generation = worker_cfg.generation
        now_monotonic = time.monotonic()
        stale_after_s = max(
            30.0,
            3.0 * max(1.0, float(cfg.get("ZENDURE_LOCAL_API_POLL_INTERVAL_SECONDS", 5) or 5)),
        )
        success_age_s = (
            now_monotonic - float(snapshot.last_success_monotonic)
            if snapshot.last_success_monotonic is not None else None
        )
        # Generation alone cannot prove that a report belongs to our Zendure.
        # Check the actual reported identity again at the point of consumption.
        identity_status = (
            local_api_identity_status(snapshot.successful_data.device_sn, cfg.get("DEVICE_ID"))
            if snapshot.successful_data is not None else "NO_REPORT"
        )
        generation_valid = bool(
            accepting and worker_cfg.enabled
            and snapshot.worker_state not in (WORKER_DISABLED, WORKER_STOPPING, WORKER_STOPPED)
            and cfg.get("ZENDURE_LOCAL_API_USE_FOR_TELEMETRY", False)
            and worker_cfg.device_id == cfg.get("DEVICE_ID")
            and worker_cfg.local_ip == str(cfg.get("ZENDURE_LOCAL_IP", "") or "").strip()
            and worker_cfg.soc_priority == str(cfg.get("ZENDURE_LOCAL_API_SOC_PRIORITY", "properties_first") or "properties_first")
            and snapshot.successful_data is not None
            and snapshot.successful_data_config_generation == current_generation
        )
        snapshot_valid = generation_valid and identity_status == "MATCHED"
        try:
            wall_receipt = float(snapshot.last_success_wall_epoch)
            datetime.fromtimestamp(wall_receipt)
        except (TypeError, ValueError, OverflowError, OSError):
            wall_receipt = None
        snapshot_stale = bool(
            not snapshot_valid
            or wall_receipt is None
            or success_age_s is None
            or not math.isfinite(success_age_s)
            or not 0 <= success_age_s <= stale_after_s
        )

        if self._direct_http() and (not snapshot_valid or snapshot_stale or not snapshot.latest_attempt_ok):
            writer = self.mqtt.http_writer
            writer.candidate = writer.withdrawal = None
            if identity_status == "MISMATCH" or not generation_valid:
                writer.owned_limit = writer.unconfirmed_limit = None
        if snapshot_valid and not snapshot_stale and self._direct_http():
            # Re-reading the worker snapshot must never grow a sequence.
            writer = self.mqtt.http_writer
            key = (worker_cfg.generation, snapshot.data_success_sequence)
            previous, issue = getattr(self, "_http_worker_admission", (None, None))
            if (not snapshot.latest_attempt_ok or
                    previous is not None and previous[0] != worker_cfg.generation):
                writer.candidate = writer.withdrawal = None
            if previous is not None and previous[0] != worker_cfg.generation:
                writer.owned_limit = writer.unconfirmed_limit = None
            if key != previous and snapshot.latest_attempt_ok:
                issue = None
                from zen_http_command import ReportRejected, precheck_reason
                try:
                    writer.observe_worker(snapshot.successful_data, snapshot.last_success_request_started_monotonic,
                                          snapshot.last_success_monotonic)
                except ReportRejected as exc:
                    issue = precheck_reason(exc)
                self._http_worker_admission = (key, issue)
            if not snapshot.latest_attempt_ok and writer.stop_pending:
                issue = "REPORT_UNREACHABLE"
            if issue and issue != "SEQUENCE_PENDING":
                writer.candidate = writer.withdrawal = None
            self.state.http_report_issue = issue or ""
            self.state.http_stop_pending = writer.stop_pending
            if not issue:
                self.state.http_device_issue = snapshot.successful_data.http_device_issue
            if issue:
                snapshot_valid = False
        with self.state.lock:
            self.state.bind_command_readback_context(cfg.get("DEVICE_ID"), current_generation,
                reject_http=not snapshot_valid)
            self.state.zendure_local_api_worker_state = snapshot.worker_state
            self.state.zendure_local_api_worker_config_generation = current_generation
            self.state.zendure_local_api_snapshot_sequence = snapshot.snapshot_sequence
            self.state.zendure_local_api_success_sequence = snapshot.data_success_sequence
            self.state.zendure_local_api_latest_attempt_ok = snapshot.latest_attempt_ok
            self.state.zendure_local_api_last_attempt_epoch = snapshot.last_attempt_wall_epoch
            self.state.zendure_local_api_last_attempt_monotonic = snapshot.last_attempt_monotonic
            self.state.zendure_local_api_last_success_epoch = snapshot.last_success_wall_epoch
            self.state.zendure_local_api_last_success_monotonic = snapshot.last_success_monotonic
            self.state.zendure_local_api_snapshot_valid = snapshot_valid
            self.state.zendure_local_api_identity_status = identity_status
            self.state.zendure_local_api_snapshot_stale = snapshot_stale
            self.state.zendure_local_api_snapshot_stale_after_s = stale_after_s
            self.state.zendure_local_api_last_request_duration_ms = snapshot.request_duration_ms
            self.state.zendure_local_api_consecutive_errors = snapshot.consecutive_error_count
            self.state.zendure_local_api_backoff_remaining_s = snapshot.backoff_remaining_s(now_monotonic)
            self.state.zendure_local_api_latest_error_code = snapshot.latest_error_code
            self.state.zendure_local_api_parse_warning_count = snapshot.parse_warning_count

        if snapshot.snapshot_sequence == self._last_seen_local_api_snapshot_sequence:
            return self._reselect_admitted_http_headunit(cfg, snapshot, current_generation, snapshot_valid and not snapshot_stale, emit)
        self._last_seen_local_api_snapshot_sequence = snapshot.snapshot_sequence

        previous_worker_state = self._last_local_api_worker_state
        self._last_local_api_worker_state = snapshot.worker_state
        if snapshot.worker_state == WORKER_BACKOFF and previous_worker_state != WORKER_BACKOFF:
            emit("local_api_backoff_entered", {
                "snapshot_sequence": snapshot.snapshot_sequence,
                "success_sequence": snapshot.data_success_sequence,
                "backoff_remaining_s": round(snapshot.backoff_remaining_s(now_monotonic), 3),
                "error_code": snapshot.latest_error_code,
            })
        elif previous_worker_state == WORKER_BACKOFF and snapshot.worker_state != WORKER_BACKOFF:
            emit("local_api_backoff_left", {
                "snapshot_sequence": snapshot.snapshot_sequence,
                "success_sequence": snapshot.data_success_sequence,
            })
        if snapshot.worker_state == WORKER_STOPPED and previous_worker_state != WORKER_STOPPED:
            emit("local_api_worker_stopped", {
                "snapshot_sequence": snapshot.snapshot_sequence,
            })

        attempt_is_new = bool(
            snapshot.last_attempt_monotonic is not None
            and snapshot.last_attempt_monotonic != self._last_seen_local_api_attempt_monotonic
        )
        if attempt_is_new:
            self._last_seen_local_api_attempt_monotonic = snapshot.last_attempt_monotonic
            with self.state.lock:
                self.state.zendure_local_api_request_duration_ms = snapshot.request_duration_ms
            attempt_event = {
                "snapshot_sequence": snapshot.snapshot_sequence,
                "success_sequence": snapshot.data_success_sequence,
                "worker_config_generation": snapshot.config_generation,
                "identity_status": identity_status,
                "attempt_ok": snapshot.latest_attempt_ok,
                "request_duration_ms": None if snapshot.request_duration_ms is None else round(snapshot.request_duration_ms, 3),
                "consecutive_errors": snapshot.consecutive_error_count,
                "backoff_remaining_s": round(snapshot.backoff_remaining_s(now_monotonic), 3),
                "error_code": snapshot.latest_error_code,
                "parse_warning_count": snapshot.parse_warning_count,
            }
            emit("local_api_attempt_completed", attempt_event)
            if snapshot.latest_error_code == "SUPERSEDED_CONFIG":
                emit("local_api_snapshot_discarded_generation_mismatch", attempt_event)
            elif snapshot.latest_attempt_ok is False:
                emit("local_api_worker_error", attempt_event)
            if snapshot.parse_warning_count:
                emit("local_api_parse_warning", attempt_event)

            with self.state.lock:
                if snapshot.latest_attempt_ok:
                    self.state.last_local_api_error = (
                        "none" if identity_status == "MATCHED" else "HTTP_IDENTITY_" + identity_status
                    )
                    self.state.last_local_api_error_time = (
                        "-" if identity_status == "MATCHED" else datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                    )
                elif snapshot.latest_error_code != "SUPERSEDED_CONFIG":
                    self.state.last_local_api_error = snapshot.latest_error_text or snapshot.latest_error_code
                    if snapshot.last_attempt_wall_epoch is not None:
                        self.state.last_local_api_error_time = datetime.fromtimestamp(
                            snapshot.last_attempt_wall_epoch
                        ).strftime("%Y-%m-%d %H:%M:%S")

        # A rejected identity must not reach ANY active SOC, power, pack or
        # command property update below. Transport success remains separate.
        if snapshot.data_success_sequence <= self._last_applied_local_api_success_sequence:
            self._reselect_admitted_http_headunit(cfg, snapshot, current_generation, snapshot_valid and not snapshot_stale, emit)
            return True
        if (
            not snapshot_valid
            or snapshot_stale
            or snapshot.successful_data is None
        ):
            self.state.reselect_zendure_soc(cfg, http_eligible=False, now_monotonic=now_monotonic)
            self.state.reselect_zendure_ac(cfg, http_eligible=False, now_monotonic=now_monotonic)
            self.state.reselect_zendure_aux_power(cfg, http_eligible=False, now_monotonic=now_monotonic)
            self.state.reselect_zendure_pack_properties(cfg, now_monotonic=now_monotonic)
            return True

        data = snapshot.successful_data
        # Explicit malformed observations revoke only their own selected-source
        # property. Missing fields retain their original observation age.
        invalid = set(data.invalid_telemetry_properties)
        success_epoch = wall_receipt
        success_text = datetime.fromtimestamp(success_epoch).strftime("%H:%M:%S")

        command_properties = {
            "smartMode": data.smart_mode,
            "acMode": data.ac_mode,
            "inputLimit": data.input_limit_w,
            "outputLimit": data.output_limit_w,
            "inverseMaxPower": data.inverse_max_power_w,
            "chargeMaxLimit": data.charge_max_limit_w,
            "gridOffMode": data.grid_off_mode,
        }
        for property_name, value in command_properties.items():
            self.state.update_zendure_command_property(property_name, value, "Lokale API", success_epoch,
                device_id=data.device_sn, received_monotonic=snapshot.last_success_monotonic,
                generation=current_generation)

        self.state.update_http_pack_inventory(data.device_sn, current_generation,
            (p.pack_sn for p in data.packs), complete=data.pack_inventory_complete,
            received_monotonic=snapshot.last_success_monotonic, timeout_s=stale_after_s)
        pack_metrics = []
        if data.headunit_temperature_c is not None or "hyperTmp" in invalid:
            pack_metrics.append({
                "pack_sn": data.device_sn or str(cfg.get("DEVICE_ID", "headunit")),
                "temperature_c": data.headunit_temperature_c,
                "temperature_raw": data.headunit_temperature_raw,
            })
        for pack in data.packs:
            item: Dict[str, Any] = {"pack_sn": pack.pack_sn}
            if pack.temperature_c is not None or "maxTemp" in pack.present_metric_properties:
                item["temperature_c"] = pack.temperature_c
                item["temperature_raw"] = pack.temperature_raw
            if "power" in pack.present_metric_properties or pack.power_w is not None:
                item["power_w"] = pack.power_w
            if "socLevel" in pack.present_metric_properties or pack.soc_percent is not None:
                item["soc_percent"] = pack.soc_percent
            if "state" in pack.present_metric_properties or pack.state is not None:
                item["state"] = pack.state
            pack_metrics.append(item)

        fallback_only = bool(cfg.get("ZENDURE_LOCAL_API_TELEMETRY_FALLBACK_ONLY", True))
        with self.state.lock:
            self.state.local_api_electric_level = data.electric_level
            self.state.local_api_pack_soc_level = data.pack_soc_level
            self.state.local_api_soc = data.selected_api_soc
            self.state._api_soc_received_monotonic = snapshot.last_success_monotonic
            self.state._api_soc_context = self.state.http_soc_context(cfg, current_generation)
            self.state.last_local_api_update_epoch = success_epoch
            self.state.last_local_api_update_time = success_text
            self.state.last_local_api_error = "none"
            self.state.last_local_api_error_time = "-"
            self.state.zendure_local_api_new_success_applied = True

            self.state.observe_http_soc(data, cfg, update_epoch=success_epoch,
                received_monotonic=snapshot.last_success_monotonic, generation=current_generation)
            self.state.reselect_zendure_soc(cfg, http_eligible=True, now_monotonic=now_monotonic)
            use_api_as_active_soc = bool(data.selected_api_soc is not None
                and self.state._selected_soc_owner == "Lokale API"
                and self.state._soc_received_monotonic == snapshot.last_success_monotonic)

        ac_values = {prop: value for prop, value in (
            ("gridInputPower", data.grid_input_power_w), ("outputHomePower", data.output_home_power_w))
            if value is not None or prop in invalid}
        # Always admit both raw sources, even when the other source is selected.
        self.state.observe_zendure_ac("Lokale API", ac_values, cfg, update_epoch=success_epoch,
            received_monotonic=snapshot.last_success_monotonic, generation=current_generation)
        aux_values = {prop: value for prop, value in (
            ("packInputPower", data.pack_input_power_w), ("outputPackPower", data.output_pack_power_w),
            ("gridOffPower", data.grid_off_power_w), ("solarInputPower", data.solar_input_power_w))
            if value is not None or prop in invalid}
        self.state.observe_zendure_aux_power("Lokale API", aux_values, cfg, update_epoch=success_epoch,
            received_monotonic=snapshot.last_success_monotonic, generation=current_generation)
        if not use_api_as_active_soc and not fallback_only and any(
                self.state._selected_power_owners.get(attr) == "Lokale API"
                for attr, _ in self.state._headunit_power_fields()):
            self.state.zendure_telemetry_source = "Lokale API"

        ac_http_selected = any(self.state._selected_power_owners.get(attr) == "Lokale API"
            for attr, _ in self.state._ac_property_fields().values())
        if use_api_as_active_soc and fallback_only:
            self.state.add_limiter("ZENDURE_API_FALLBACK")
        if pack_metrics:
            self.state.update_zendure_battery_metrics("Lokale API", pack_metrics, update_epoch=success_epoch,
                received_monotonic=snapshot.last_success_monotonic, cfg=cfg, generation=current_generation)
        self.state.reselect_zendure_pack_properties(cfg, now_monotonic=now_monotonic)

        self._observe_issued_http_report(cfg, snapshot)
        self._last_applied_local_api_success_sequence = snapshot.data_success_sequence
        emit("local_api_snapshot_applied", {
            "snapshot_sequence": snapshot.snapshot_sequence,
            "success_sequence": snapshot.data_success_sequence,
            "worker_config_generation": snapshot.successful_data_config_generation,
            "success_epoch": success_epoch,
            "soc_fallback_active": bool(use_api_as_active_soc and fallback_only),
            "power_fallback_active": bool(ac_http_selected and fallback_only),
        })
        return True

    def _observe_issued_http_report(self, cfg, snapshot):
        """Observe the latest attempted event from a new admitted GET only.

        Does not authorize recovery, acknowledge a device command, modify the
        current desired-state comparison or call any transport. An intervening
        actual write (even unknown/rejected) censors the older event window.
        """
        context = getattr(self, "_issued_http_context", None)
        if context is None:
            return
        rec, transport, worker, generation = context
        with self.state.lock:
            if (rec.status != "LOCAL_ACCEPTED" or rec.event_id is None or transport is None
                    or not isinstance(self.mqtt, MqttBridge) or worker is not self.zendure_api_worker
                    or snapshot.successful_data_config_generation != generation
                    or self.mqtt.client is not transport[0]
                    or self.mqtt.command_generation != transport[1]
                    or self.mqtt._headunit_generation != transport[2] or cfg != transport[3]
                    or self.state.command_last_accepted_dispatch is not rec):
                # Permanently close this observation window on an observed
                # context change. Previously recorded evidence stays historical.
                self._issued_http_context = None
                previous = self.state.command_issued_http_observation or {}
                if previous.get("event_id") == rec.event_id and previous.get("readback") == "PENDING":
                    self.state.record_command_issued_observation(dict(previous,
                        readback="NOT_EVALUABLE", reason="EVENT_CONTEXT_CHANGED"))
                return
            # A local Paho acceptance can precede actual socket transmission.
            local_pending, local_completed = self.mqtt.pending_command_observation()
            if local_pending or self.state.has_unresolved_write:
                return
            # Qualify the actual accepted power operation, not the requested
            # target. A preparation zero pair is NOT the future active target.
            batch = rec.desired
            issued = rec.signed_issued_w
            if issued is None:
                return
            preparation_zero = issued == 0 and batch.intent != INTENT_NEUTRALIZE
            started = snapshot.last_success_request_started_monotonic
            finished = snapshot.last_success_monotonic
            barrier = max(r.finished_monotonic_ns for r in rec.receipts if r.attempted) / 1e9
            if local_completed is not None:
                barrier = max(barrier, local_completed)
            if (started is None or finished is None or not math.isfinite(started)
                    or not math.isfinite(finished) or not barrier < started <= finished <= time.monotonic()):
                return
            max_age = max(5, int(cfg.get("ZENDURE_COMMAND_STATE_FRESH_SECONDS", 30) or 30))
            abs_tolerance = max(10, int(cfg.get("COMMAND_EFFECT_TOLERANCE_W", 80) or 80))
            pct = max(0.0, float(cfg.get("COMMAND_EFFECT_TOLERANCE_PERCENT", 10) or 0.0))
            tolerance = max(abs_tolerance, int(round(abs(issued) * pct / 100.0)))
            core, power = self.state.qualified_http_event_evidence(cfg, snapshot, max_age, tolerance)
            if core is None:
                return
            # Preparation has deliberately not selected the future AC mode.
            # Observe the two zero limits in a valid mode, but do not claim
            # the full desired state or the preparation barrier is satisfied.
            mode_matches = (core["acMode"] in {"Input mode", "Output mode"}
                if preparation_zero else core["acMode"] == batch.ac_mode)
            readback_matches = (core["smartMode"] == 1 and mode_matches
                and core["inputLimit"] == max(0, issued) and core["outputLimit"] == max(0, -issued))
            actual = None if power is None else power["signed_power_w"]
            tracking = "NOT_EVALUABLE"
            if actual is not None:
                if issued == 0:
                    tracking = "OBSERVED_MATCH" if power["magnitude_w"] <= abs_tolerance else "OBSERVED_DIFFERENT"
                elif abs(issued) >= max(0, int(cfg.get("COMMAND_EFFECT_MIN_TARGET_W", 120) or 120)):
                    same_direction = (actual > 0) == (issued > 0) and actual != 0
                    tracking = "OBSERVED_MATCH" if same_direction and abs(actual - issued) <= tolerance else "OBSERVED_DIFFERENT"
            # Preserve the first matching core+tracking observation until the
            # next attempted batch. It is explicitly historical, never live.
            previous = self.state.command_issued_http_observation or {}
            if previous.get("readback") == "OBSERVED_MATCH" and previous.get("physical_tracking") == "OBSERVED_MATCH":
                return
            self.state.record_command_issued_observation(dict(previous,
                readback="OBSERVED_MATCH" if readback_matches else "OBSERVED_DIFFERENT",
                physical_tracking=tracking, observed_signed_w=actual,
                observed_magnitude_w=None if power is None else power["magnitude_w"],
                readback_smart_mode=core["smartMode"], readback_ac_mode=core["acMode"],
                readback_input_limit_w=core["inputLimit"], readback_output_limit_w=core["outputLimit"],
                report_started_monotonic=started, report_finished_monotonic=finished,
                observation_barrier_monotonic=barrier,
                http_success_sequence=snapshot.data_success_sequence,
                observed_epoch=snapshot.last_success_wall_epoch,
                reason="POST_DISPATCH_HTTP_OBSERVATION"))

    def _reselect_admitted_http_headunit(self, cfg, snapshot, generation, eligible, emit):
        """Re-evaluate selection, not report admission. Never refresh old evidence.

        Raw HTTP receipt is revoked by identity/generation invalidation. Only
        a previously admitted, still current report may supply missing SOC/AC.
        No replay of commands, pack metrics, success flags or attempt events.
        """
        data = snapshot.successful_data
        receipt = snapshot.last_success_monotonic
        epoch = snapshot.last_success_wall_epoch
        fallback_only = bool(cfg.get("ZENDURE_LOCAL_API_TELEMETRY_FALLBACK_ONLY", True))
        with self.state.lock:
            state = self.state
            http_current = bool(eligible and data is not None and receipt is not None and epoch is not None
                and snapshot.data_success_sequence == self._last_applied_local_api_success_sequence
                and cfg.get("ZENDURE_LOCAL_API_USE_FOR_TELEMETRY", False)
                and state._command_http_admitted and state._command_bound_device == data.device_sn
                and state._command_http_generation == generation
                and state._api_soc_received_monotonic == receipt and state.last_local_api_update_epoch == epoch)
            now_mono = time.monotonic()
            soc_changed = state.reselect_zendure_soc(cfg, http_eligible=http_current, now_monotonic=now_mono)
            soc_http_changed = soc_changed and state._selected_soc_owner == "Lokale API"
            if soc_changed and not soc_http_changed:
                emit("zendure_soc_source_reselected", {"source": "MQTT", "success_epoch": state.last_soc_update_epoch})
            # AC has its own admitted per-property records; a missing SOC in
            # the latest HTTP report neither authorizes nor suppresses them.
            power_changed = state.reselect_zendure_ac(cfg, http_eligible=eligible, now_monotonic=now_mono)
            auxiliary_changed = state.reselect_zendure_aux_power(cfg, http_eligible=eligible, now_monotonic=now_mono)
            pack_changed = state.reselect_zendure_pack_properties(cfg, now_monotonic=now_mono)
            if soc_http_changed and fallback_only:
                state.add_limiter("ZENDURE_API_FALLBACK")
        if soc_http_changed or power_changed or auxiliary_changed:
            emit("local_api_headunit_reselected", {
                "success_sequence": snapshot.data_success_sequence,
                "worker_config_generation": generation,
                "success_epoch": epoch,
                "soc_reselected": soc_http_changed,
                "ac_reselected": power_changed,
                "auxiliary_reselected": auxiliary_changed,
            })
        return soc_changed or power_changed or auxiliary_changed or pack_changed

    def _primary_storage_age_seconds(self) -> Optional[float]:
        """Exact age for control decisions; round only for presentation."""
        return self.state.primary_observation_age()

    def second_battery_data_is_fresh(self, cfg: Dict[str, Any]) -> bool:
        """Return whether the configured primary-storage snapshot is control-fresh."""
        if not primary_storage_integration_enabled(cfg):
            return False
        self.state.sync_primary_mqtt_context(cfg)
        age_s = self._primary_storage_age_seconds()
        try:
            timeout = float(cfg.get("SECOND_BATTERY_STALE_TIMEOUT_SECONDS", cfg.get("EVCC_STALE_TIMEOUT_SECONDS", 30)) or 30)
        except Exception:
            timeout = 30.0
        return age_s is not None and float(age_s) <= timeout

    def update_second_battery_display_metrics(self, cfg: Dict[str, Any]) -> None:
        """Normalize primary-storage values for UI/CSV/graph independent of AUTO.

        This method intentionally does not calculate Cross-Charge control values.
        It is safe to run in NIGHT_DISCHARGE, FIXED_CHARGE, FIXED_DISCHARGE,
        STOP_HOLD and Safe-State paths because it only derives presentation and
        validity fields from the most recent normalized source snapshot.
        """
        if not primary_storage_integration_enabled(cfg):
            with self.state.lock:
                self.state.sma_battery_discharge_power = 0.0
                self.state.sma_battery_display_power = 0.0
                self.state.second_battery_data_available = False
                self.state.second_battery_data_fresh = False
                self.state.second_battery_data_valid = False
                self.state.second_battery_data_age_seconds = None
                self.state.second_battery_validity_reason = "SECOND_BATTERY_DISABLED"
                self.state.second_battery_data_used_for_control = False
            return

        profile = primary_storage_source_profile(cfg)
        # Native templates already normalize vendor semantics to the canonical
        # ZEC contract: positive = discharge, negative = charge. MQTT profiles
        # retain their existing configurable sign mapping.
        sign = 1 if profile == PROFILE_MODBUS_TEMPLATE else cfg.get(
            "SECOND_BATTERY_DISCHARGE_SIGN", cfg.get("EVCC_SMA_DISCHARGE_SIGN", 1)
        )
        with self.state.lock:
            self.state.sync_primary_mqtt_context(cfg)
            sma_power = self.state.sma_battery_power
            last_epoch = self.state.last_sma_battery_update_epoch
            last_mono = self.state.last_sma_battery_update_monotonic
            source_available = bool(
                self.state.primary_storage_data_available
                or self.state.evcc_data_available
                or last_epoch is not None
                or last_mono is not None
            )

            age_s = self._primary_storage_age_seconds()
            try:
                timeout = float(cfg.get("SECOND_BATTERY_STALE_TIMEOUT_SECONDS", cfg.get("EVCC_STALE_TIMEOUT_SECONDS", 30)) or 30)
            except (ValueError, TypeError, OverflowError):
                timeout = 30.0
            fresh = age_s is not None and age_s <= timeout
            sma_discharge = normalize_discharge_power_w(sma_power, sign)
            sma_display_power = display_power_w(sma_power, sign)

            self.state.sma_battery_discharge_power = sma_discharge
            self.state.sma_battery_display_power = sma_display_power
            self.state.second_battery_data_available = source_available
            self.state.second_battery_data_fresh = fresh
            self.state.second_battery_data_valid = bool(source_available and fresh)
            self.state.second_battery_data_age_seconds = int(age_s) if age_s is not None else None
            if not source_available:
                self.state.second_battery_validity_reason = "SECOND_BATTERY_MISSING"
            elif fresh:
                self.state.second_battery_validity_reason = "OK"
            else:
                self.state.second_battery_validity_reason = "SECOND_BATTERY_STALE"
            # This method only updates display metrics. AUTO/Grid-dependent
            # Cross-Charge code sets this flag to True when it actually uses
            # the values for a control decision.
            self.state.second_battery_data_used_for_control = False

    def update_cross_charge_control_metrics(self, cfg: Dict[str, Any]) -> None:
        """Update AUTO/grid-dependent Cross-Charge metrics.

        Requires a current grid measurement. It must not be called from fixed
        modes or night mode, because those modes deliberately do not depend on
        Shelly-compatible HTTP grid data.
        """
        with self.state.lock:
            grid_power = self.state.grid_power
            sma_discharge = self.state.sma_battery_discharge_power

        if not cross_charge_enabled(cfg):
            effective = max(0, int(-grid_power))
            with self.state.lock:
                self.state.effective_export_power = effective
                self.state.effective_export_power_valid = True
                self.state.effective_export_power_used_for_control = True
                self.state.second_battery_data_used_for_control = False
            return

        evcc_stale = not self.second_battery_data_is_fresh(cfg)
        if evcc_stale:
            self.state.add_limiter("EVCC_STALE")

        export_power = max(0.0, -grid_power)
        if evcc_stale and cfg.get("SECOND_BATTERY_STALE_BLOCK_CHARGE", cfg.get("EVCC_STALE_BLOCK_CHARGE", True)):
            effective = 0
        else:
            # RC6: effective export is the real export candidate. Symmetric
            # Cross-Charge reduction is applied later to the signed Zendure target
            # in both directions. Do not pre-subtract one direction here, otherwise
            # the target would be reduced twice.
            effective = max(0, int(export_power))

        with self.state.lock:
            self.state.effective_export_power = effective
            self.state.effective_export_power_valid = True
            self.state.effective_export_power_used_for_control = True
            self.state.second_battery_data_used_for_control = True

    def update_sma_metrics(self, cfg: Dict[str, Any]) -> None:
        """Backward-compatible wrapper for AUTO/Cross-Charge updates."""
        self.update_second_battery_display_metrics(cfg)
        self._timed_phase("cross_charge_metrics_ms", self.update_cross_charge_control_metrics, cfg)

    def update_cycle_display_metrics(self, cfg: Dict[str, Any]) -> None:
        """Housekeeping for values that must be current on every cycle path."""
        self.update_second_battery_display_metrics(cfg)
        # Capacity diagnostics are presentation/measurement housekeeping, not a
        # Harvest-only control result.  Keep them current in SAFE_STATE,
        # STOP_HOLD, NIGHT and fixed modes as well as AUTO/HOLD.
        self._update_harvest_capacity_diagnostics(cfg)
        self.state.refresh_zendure_headunit_power()

    def mark_grid_not_used_for_control(self) -> None:
        with self.state.lock:
            self.state.grid_power_used_for_control = False

    def soc_is_fresh(self, cfg: Dict[str, Any]) -> bool:
        with self.state.lock:
            soc = self.state.battery_soc
            age = self.state.soc_observation_age()
        return soc is not None and age is not None and age <= cfg.get("SOC_STALE_TIMEOUT_SECONDS", 90)

    def sma_guard_blocks_existing_charge(self, cfg: Dict[str, Any]) -> bool:
        # Backward-compatible method name kept for older tests; RC6 uses the
        # symmetric implementation for both battery-flow directions.
        return self.cross_charge_guard_corrects_existing_target(cfg)


    def _cross_charge_thresholds(self, cfg: Dict[str, Any]) -> tuple:
        try:
            engage = int(float(cfg.get("CROSS_CHARGE_SIGNIFICANT_W", 80)))
        except Exception:
            engage = 80
        engage = max(0, engage)
        release = max(20, int(engage / 2)) if engage > 0 else 0
        return engage, release

    def _apply_symmetric_cross_charge_limit(self, cfg: Dict[str, Any], target_signed_w: int) -> Dict[str, Any]:
        """Return a corrected signed Zendure target for AUTO/HOLD Cross-Charge protection.

        Sign convention: target >0 charges Zendure, target <0 discharges Zendure.
        second_battery_display_power >0 means the second battery charges, <0 discharges.
        The protection reduces a conflicting Zendure target proportionally, but never
        reverses direction by itself.
        """
        original = int(target_signed_w or 0)
        result = {
            "target": original,
            "active": False,
            "limited": False,
            "blocked": False,
            "reason": "",
            "direction": "",
        }

        if not cross_charge_enabled(cfg) or original == 0:
            with self.state.lock:
                self.state.cross_charge_guard_latched = False
                self.state.cross_charge_last_direction = ""
            return result

        with self.state.lock:
            second_power = float(self.state.sma_battery_display_power or 0.0)
            valid = bool(self.state.second_battery_data_valid and self.state.second_battery_data_fresh)
            was_latched = bool(self.state.cross_charge_guard_latched)

        if not valid or second_power == 0 or (second_power * original) >= 0:
            with self.state.lock:
                self.state.cross_charge_guard_latched = False
                self.state.cross_charge_last_direction = ""
            return result

        engage, release = self._cross_charge_thresholds(cfg)
        magnitude = abs(second_power)
        active = magnitude >= engage or (was_latched and magnitude >= release)
        if not active:
            with self.state.lock:
                self.state.cross_charge_guard_latched = False
                self.state.cross_charge_last_direction = ""
            return result

        corrected = original + int(round(second_power))
        if original > 0:
            corrected = max(0, min(original, corrected))
            direction = "SECOND_BATTERY_DISCHARGES_ZENDURE_CHARGES"
            phrase = "Zusatzbatterie entlädt, Zendure-Ladung wird reduziert"
        else:
            corrected = min(0, max(original, corrected))
            direction = "SECOND_BATTERY_CHARGES_ZENDURE_DISCHARGES"
            phrase = "Zusatzbatterie lädt, Zendure-Entladung wird reduziert"

        blocked = corrected == 0
        if blocked:
            phrase = phrase.replace("wird reduziert", "wurde auf 0 W neutralisiert")

        with self.state.lock:
            self.state.cross_charge_guard_latched = True
            self.state.cross_charge_last_direction = direction
        self.state.add_limiter("CROSS_CHARGE")
        result.update({
            "target": int(corrected),
            "active": True,
            "limited": int(corrected) != original,
            "blocked": bool(blocked),
            "primary_charge_w": max(0, int(round(second_power))),
            "reason": "Cross-Charge-Schutz: " + phrase,
            "direction": direction,
        })
        return result

    def _zendure_mqtt_uncertain_for_active_command(self, status: str, live_confirmed: bool) -> bool:
        status = str(status or "").upper()
        return (not live_confirmed) or status in {
            "ZENDURE_MQTT_AFTER_BROKER_RESTART_NO_LIVE_UPDATES",
            "ZENDURE_MQTT_RETAINED_ONLY",
            "ZENDURE_MQTT_STALE",
            "ZENDURE_MQTT_PARTIAL_STALE",
            "ZENDURE_MQTT_NO_LIVE",
            "ZENDURE_MQTT_UNKNOWN",
        }

    def _mark_active_command_mqtt_uncertain(self, signed_target_w: int, status: str, live_confirmed: bool) -> None:
        if int(signed_target_w or 0) == 0:
            return
        if self.state.command_transport == "HTTP":
            return
        if not self._zendure_mqtt_uncertain_for_active_command(status, live_confirmed):
            return
        now = time.time()
        with self.state.lock:
            self.state.command_uncertain_mqtt_active = True
            if self.state.command_uncertain_mqtt_since_epoch is None:
                self.state.command_uncertain_mqtt_since_epoch = now
                self.state.command_uncertain_mqtt_since_time = datetime.now().strftime("%H:%M:%S")
            self.state.command_uncertain_mqtt_status = str(status or "UNKNOWN")
            self.state.command_uncertain_mqtt_target_w = int(signed_target_w or 0)
            self.state.command_uncertain_mqtt_reason = (
                f"Aktiver Sollwert {int(signed_target_w)} W wurde bei unsicherem Zendure-MQTT-Zustand "
                f"({status or 'UNKNOWN'}) gesendet/angefordert. Falls keine Gerätewirkung sichtbar ist: "
                "MQTT in der Zendure-App erneut speichern/aktivieren; ZEC sendet bei Recovery automatisch erneut."
            )

    def _smart_mode_contract_supported(self) -> bool:
        return callable(getattr(self.mqtt, "set_smart_mode", None))

    def _command_state_snapshot(self, cfg: Dict[str, Any]) -> Dict[str, Any]:
        max_age_s = max(5, int(cfg.get("ZENDURE_COMMAND_STATE_FRESH_SECONDS", 30) or 30))
        binder = getattr(self.state, "bind_command_readback_context", None)
        if callable(binder):
            binder(cfg.get("DEVICE_ID"))
        snapshotter = getattr(self.state, "zendure_command_state_snapshot", None)
        if callable(snapshotter):
            return snapshotter(max_age_s=max_age_s)
        return {
            "smart_mode": None,
            "ac_mode": "",
            "input_limit_w": None,
            "output_limit_w": None,
            "inverse_max_power_w": None,
            "charge_max_limit_w": None,
            "flash_protection_active": False,
            "complete": False,
            "reason": "Command-State-Readback nicht verfügbar.",
        }

    @staticmethod
    def _device_cap_for_direction(snapshot, charge):
        key = "chargeMaxLimit" if charge else "inverseMaxPower"
        disposition = snapshot.get("device_cap_dispositions", {}).get(key)
        if disposition is not None:
            return disposition
        # Compatibility for historical test adapters; never turn missing into 0.
        raw = snapshot.get("charge_max_limit_w" if charge else "inverse_max_power_w")
        if type(raw) is int and raw == 0:
            return {"state": "CAP_LAST_KNOWN_ZERO_UNRESOLVED", "bound_w": 0, "blocking": True}
        return {"state": "CAP_UNKNOWN_CONSERVATIVE_BOUND" if type(raw) is int and raw > 0 else "CAP_UNKNOWN_OPTIONAL",
                "bound_w": raw if type(raw) is int and raw > 0 else None, "blocking": False}

    @staticmethod
    def _device_cap_block_reason(charge, disposition):
        return ("ZENDURE_CHARGE_" if charge else "ZENDURE_DISCHARGE_") + disposition["state"]

    def _clamp_signed_target_to_device_limits(self, signed_target_w: int, cfg: Dict[str, Any]) -> int:
        """Restrict an existing request; a cap observation never authorizes it."""
        target = int(signed_target_w or 0)
        if not target:
            return 0
        charge = target > 0
        magnitude = abs(target)
        snapshot = self._command_state_snapshot(cfg)
        disposition = self._device_cap_for_direction(snapshot, charge)
        if disposition["blocking"]:
            self.state.add_limiter(self._device_cap_block_reason(charge, disposition))
            return 0
        config_key = "MAX_CHARGE_POWER_W" if charge else "MAX_DISCHARGE_POWER_W"
        limits = [magnitude, max(0, int(cfg.get(config_key, magnitude) or 0))]
        if disposition["bound_w"] is not None:
            limits.append(disposition["bound_w"])
        clamped = min(limits)
        if clamped != magnitude:
            self.state.add_limiter("ZENDURE_DEVICE_CHARGE_LIMIT" if charge else "ZENDURE_DEVICE_DISCHARGE_LIMIT")
        return clamped if charge else -clamped

    def _fixed_mode_power_limit_reason(
        self,
        signed_requested_w: int,
        signed_applied_w: int,
        cfg: Dict[str, Any],
    ) -> str:
        """Identify the effective cap for a manual fixed target.

        The helper is diagnostic only.  It does not change the already applied
        command and keeps read-only Zendure device caps distinct from config
        limits.
        """
        requested = int(signed_requested_w or 0)
        applied = int(signed_applied_w or 0)
        if requested == 0:
            return "NONE"
        with self.state.lock:
            if self.state.has_unresolved_write:
                return "UNRESOLVED_WRITE"
            if self.state.command_continuity_arm_failed:
                return "COMMAND_CONTINUITY_UNAVAILABLE"
        snapshot = self._command_state_snapshot(cfg)
        disposition = self._device_cap_for_direction(snapshot, requested > 0)
        if disposition["blocking"]:
            return self._device_cap_block_reason(requested > 0, disposition)
        if requested == applied:
            return "NONE"
        # Distinguish a blocked active request from a real zero-power cap.
        config_key = "MAX_CHARGE_POWER_W" if requested > 0 else "MAX_DISCHARGE_POWER_W"
        if (applied == 0 and self._late_effect_guard_active
                and max(0, int(cfg.get(config_key, abs(requested)) or 0)) > 0
                and disposition["bound_w"] != 0):
            return "LATE_EFFECT_GUARD"
        if requested > 0:
            config_cap = max(0, int(cfg.get("MAX_CHARGE_POWER_W", abs(requested)) or 0))
            device_cap = snapshot.get("charge_max_limit_w")
            if device_cap is not None and int(device_cap) > 0 and abs(applied) <= int(device_cap) < abs(requested):
                return "ZENDURE_DEVICE_CHARGE_MAX_LIMIT"
            if config_cap < abs(requested):
                return "CONFIG_MAX_CHARGE_POWER"
        elif requested < 0:
            config_cap = max(0, int(cfg.get("MAX_DISCHARGE_POWER_W", abs(requested)) or 0))
            device_cap = snapshot.get("inverse_max_power_w")
            if device_cap is not None and int(device_cap) > 0 and abs(applied) <= int(device_cap) < abs(requested):
                return "ZENDURE_DEVICE_INVERSE_MAX_POWER"
            if config_cap < abs(requested):
                return "CONFIG_MAX_DISCHARGE_POWER"
        return "POWER_LIMIT"

    @staticmethod
    def _command_state_matches_batch(snapshot: Dict[str, Any], batch: DesiredCommandBatch) -> bool:
        return bool(
            snapshot.get("complete")
            and snapshot.get("smart_mode") == 1
            and snapshot.get("ac_mode") == batch.ac_mode
            and int(snapshot.get("input_limit_w") or 0) == int(batch.input_limit_w)
            and int(snapshot.get("output_limit_w") or 0) == int(batch.output_limit_w)
        )

    @staticmethod
    def _command_static_invariants_match(snapshot: Dict[str, Any], batch: DesiredCommandBatch) -> bool:
        if not snapshot.get("complete") or snapshot.get("smart_mode") != 1:
            return False
        if snapshot.get("ac_mode") != batch.ac_mode:
            return False
        if batch.intent == INTENT_CHARGE:
            return int(snapshot.get("output_limit_w") or 0) == 0
        if batch.intent == INTENT_DISCHARGE:
            return int(snapshot.get("input_limit_w") or 0) == 0
        if batch.intent == INTENT_NEUTRALIZE:
            return int(snapshot.get("input_limit_w") or 0) == 0 and int(snapshot.get("output_limit_w") or 0) == 0
        return False

    def _isolated_active_limit_wait_reason(
        self, snapshot: Dict[str, Any], batch: DesiredCommandBatch, cfg: Dict[str, Any],
    ) -> Optional[str]:
        """Preserve current permissible flow during isolated dynamic uncertainty.

        This is NOT a positive-write authorization. Only an isolated conflict
        or an expired, previously bound selected receipt qualifies. A missing,
        retained-only or unbound active receipt is not a stale bound receipt.
        All static safety properties and independent AC flow must be current.
        """
        if batch.intent not in {INTENT_CHARGE, INTENT_DISCHARGE} or snapshot.get("complete"):
            return None
        charge = batch.intent == INTENT_CHARGE
        active, counter = ("inputLimit", "outputLimit") if charge else ("outputLimit", "inputLimit")
        qualification = snapshot.get("selected_core_qualification", {})
        counter_value = snapshot.get("output_limit_w" if charge else "input_limit_w")
        active_qualification = qualification.get(active)
        if active_qualification == "CONFLICT":
            reason = "CONFLICT"
        elif active_qualification == "NOT_CURRENT_OR_UNBOUND":
            # selected_age() already binds the exact receipt to its current
            # device/source/generation and rejects retained/invalid evidence.
            # Do not use the age of a different (or merely cached) value.
            age = snapshot.get("selected_observations", {}).get(active, {}).get("age_s")
            max_age = max(5, int(cfg.get("ZENDURE_COMMAND_STATE_FRESH_SECONDS", 30) or 30))
            if age is None or not age > max_age:
                return None
            reason = "STALE"
        else:
            return None
        if (any(qualification.get(key) != "CURRENT" for key in ("smartMode", "acMode", counter))
                or not snapshot.get("flash_protection_active")
                or snapshot.get("smart_mode") != 1 or snapshot.get("ac_mode") != batch.ac_mode
                or type(counter_value) is not int or counter_value != 0):
            return None
        with self.state.lock:
            if (self.state.has_unresolved_write or self.state.command_neutralization_active
                    or self.state.command_not_effective_active or not self.state._power_live_admission_seen):
                return None
            age = self.state.selected_ac_power_age(now_epoch=time.time(), now_monotonic=time.monotonic())
            if age is None or not 0 <= age <= 15:
                return None
            observation = self._command_power_observation(time.time(), cfg)
        actual = observation["signed"]
        if (not observation["valid"] or observation["source"] != "independent_observation"
                or observation["confidence"] not in {"HIGH", "MEDIUM"} or actual is None):
            return None
        # Never preserve an observed flow exceeding the current authorised
        # request or device/config cap. A lower required target is not jitter.
        if (0 < actual * (1 if charge else -1) <= abs(batch.signed_target_w)
                and self._clamp_signed_target_to_device_limits(actual, cfg) == actual):
            return reason
        return None

    def _mark_command_state_waiting(self, batch: DesiredCommandBatch, event: str, fields: Tuple[str, ...]) -> None:
        with self.state.lock:
            self.state.command_lifecycle_state = "COMMAND_STATE_VERIFYING"
            self.state.command_effect_category = "COMMAND_STATE_VERIFYING"
            self.state.command_effect_reason = (
                "Zendure-Command-State wird rückgelesen; dynamische Limitänderung wartet auf "
                "bestätigtes smartMode=1 und konsistente Modus-/Gegenlimitwerte."
            )
            self.state.command_effect_confirmed = False
            self.state.command_publish_event = event
            self.state.command_publish_fields = ",".join(fields)
            if fields:
                self.state.command_publish_last_time = datetime.now().strftime("%H:%M:%S")

    def _record_desired_command_batch(
        self,
        batch: DesiredCommandBatch,
        published_fields: Tuple[str, ...],
        *,
        forced: bool,
        publish_event: Optional[str] = None,
    ) -> None:
        self._ensure_command_lifecycle_attrs()
        previous = self._desired_command_batch
        intent_changed = previous is None or previous.intent != batch.intent
        physical_state_changed = bool(
            previous is None
            or previous.intent != batch.intent
            or previous.smart_mode != batch.smart_mode
            or previous.ac_mode != batch.ac_mode
            or previous.input_limit_w != batch.input_limit_w
            or previous.output_limit_w != batch.output_limit_w
            or previous.signed_target_w != batch.signed_target_w
        )
        mismatch_resolution_event = ""

        # A new safety intent supersedes an old mismatch; it is not proof that
        # the old active command recovered.
        with self.state.lock:
            if previous is not None and previous.intent != batch.intent and self.state.command_not_effective_active:
                if self._late_effect_guard_active and batch.intent == INTENT_NEUTRALIZE:
                    resolution = "MISMATCH_HANDOFF_TO_LATE_EFFECT_GUARD"
                    mismatch_resolution_event = "Vorheriger Kommando-Mismatch an Late-Effect-Guard übergeben"
                elif batch.intent == INTENT_NEUTRALIZE and batch.safety_relevant:
                    resolution = "MISMATCH_SUPERSEDED_BY_SAFETY_NEUTRALIZATION"
                    mismatch_resolution_event = "Vorheriger Kommando-Mismatch durch sicherheitsrelevante Neutralisierung beendet"
                else:
                    resolution = "MISMATCH_ABORTED_BY_INTENT_CHANGE"
                    mismatch_resolution_event = "Vorheriger Kommando-Mismatch durch legitimen Intentwechsel beendet"
                self._clear_command_not_effective_locked()
                self.state.command_mismatch_resolution = resolution

        self._desired_command_batch = batch
        if batch.intent in {INTENT_CHARGE, INTENT_DISCHARGE}:
            self._last_non_neutral_ac_mode = batch.ac_mode
            if intent_changed:
                self._command_effect_last_resend_epoch = 0.0

        now_epoch = time.time()
        now_text = datetime.fromtimestamp(now_epoch).strftime("%H:%M:%S")
        neutral_signature = f"{batch.ac_mode}|0|0" if batch.intent == INTENT_NEUTRALIZE else ""
        previous_neutral_signature = (
            f"{previous.ac_mode}|0|0"
            if previous is not None and previous.intent == INTENT_NEUTRALIZE
            else ""
        )
        new_neutral_episode = bool(
            batch.intent == INTENT_NEUTRALIZE
            and batch.safety_relevant
            and neutral_signature != previous_neutral_signature
        )

        cfg = self.config_manager.get() if self.config_manager is not None else {}
        max_age_s = max(5, int(cfg.get("ZENDURE_COMMAND_STATE_FRESH_SECONDS", 30) or 30))
        with self.state.lock:
            self.state.command_desired_sequence_id = batch.sequence_id
            self.state.command_desired_intent = batch.intent
            self.state.command_desired_smart_mode = batch.smart_mode
            self.state.command_desired_ac_mode = batch.ac_mode
            self.state.command_desired_input_limit_w = batch.input_limit_w
            self.state.command_desired_output_limit_w = batch.output_limit_w
            self.state.command_desired_signed_target_w = batch.signed_target_w
            self.state.command_desired_reason = batch.reason
            self.state.command_desired_safety_relevant = batch.safety_relevant
            self.state.refresh_bound_command_match(max_age_s)
            self.state.command_publish_event = publish_event or (
                "FULL_STATE_RESYNC_SENT" if forced and published_fields
                else "COMMAND_BATCH_PUBLISHED" if published_fields
                else "COMMAND_BATCH_DEDUPED"
            )
            self.state.command_publish_fields = ",".join(published_fields)
            if published_fields:
                self.state.command_publish_last_time = now_text
                self.state.command_publish_event_id += 1
                self.state.command_publish_epoch_s = now_epoch
                self.state.command_publish_monotonic_ns = time.monotonic_ns()
            if physical_state_changed or (forced and published_fields):
                self.state.command_effect_confirmed = False

            if batch.intent == INTENT_NEUTRALIZE and batch.safety_relevant:
                # Reasons may change while the physical zero state stays exactly
                # the same. Keep one physical episode and its confirmation.
                confirmed_same_episode = bool(
                    neutral_signature == self._neutralization_confirmed_signature
                    and self.state.command_effect_category == "COMMAND_NEUTRALIZATION_CONFIRMED"
                    and self.state.command_effect_confirmed
                )
                self.state.command_neutralization_reason = batch.reason
                self._neutralization_physical_signature = neutral_signature
                if new_neutral_episode:
                    self.state.command_neutralization_episode_id += 1
                    self._neutralization_confirmed_signature = ""
                    self._neutralization_last_resend_epoch = 0.0
                    self.state.command_neutralization_active = True
                    self.state.command_neutralization_since_epoch = batch.created_epoch
                    self.state.command_neutralization_since_time = now_text
                    self.state.command_lifecycle_state = "NEUTRALIZATION_OBSERVING"
                    self.state.command_effect_category = "COMMAND_NEUTRALIZATION_PENDING"
                    self.state.command_effect_reason = f"Neutralisierung wird auf netzseitige physische Wirkung geprüft: {batch.reason}."
                elif not confirmed_same_episode:
                    self.state.command_neutralization_active = True
                    if self.state.command_neutralization_since_epoch is None:
                        self.state.command_neutralization_since_epoch = batch.created_epoch
                        self.state.command_neutralization_since_time = now_text
                # A confirmed same physical episode remains confirmed and is not
                # reopened merely because MIN_SOC becomes SAFE_STATE, etc.
            elif batch.intent in {INTENT_CHARGE, INTENT_DISCHARGE}:
                self._neutralization_physical_signature = ""
                self._neutralization_confirmed_signature = ""
                self.state.command_neutralization_active = False
                self.state.command_neutralization_since_epoch = None
                self.state.command_neutralization_since_time = "-"
                self.state.command_neutralization_reason = ""

        if mismatch_resolution_event:
            self.state.add_event(mismatch_resolution_event)

    def _set_command_state_gate(self, gate_state: str, *, retry_s: int = 0, now: Optional[float] = None) -> None:
        # ``now`` remains the callers' wall-clock timestamp. Retry duration
        # is exclusively process-local and cannot inherit an old session.
        last = self._command_state_verification_monotonic
        remaining = 0.0
        if retry_s > 0 and last is not None:
            elapsed = max(0.0, time.monotonic() - last)
            remaining = max(0.0, float(retry_s) - elapsed)
        with self.state.lock:
            self.state.command_state_gate_state = str(gate_state)
            self.state.command_state_retry_remaining_s = round(remaining, 1)

    def _gate_retry_allowed(self, phase: str, intent: str, *, retry_s: int, now: float) -> bool:
        # Exact watt changes are deliberately excluded. A cloud-driven sequence
        # +1800 -> +2100 -> +1950 W remains one CHARGE gate episode.
        signature = f"{phase}|{intent}"
        mono = time.monotonic()
        last = self._command_state_verification_monotonic
        allowed = bool(
            self._command_state_verification_signature != signature
            or (last is not None and mono - last >= retry_s)
        )
        if allowed:
            self._command_state_verification_signature = signature
            self._command_state_verification_monotonic = mono
        return allowed

    def _initialize_unresolved_history(self) -> None:
        """Before the first productive control cycle; no old intent replay."""
        if self._unresolved_incident_journal is not None:
            return
        self._initialize_http_zero_budget()
        self._unresolved_incident_journal = OperationalEventJournal(self.config_manager.get, self.state)
        self._unresolved_history_started_monotonic = time.monotonic()
        try:
            # The productive instance lock has a stable, absolute host path.
            # Test/preview controllers without ownership never open that path.
            unclean, session_binding = False, None
            if self.state.instance_owner_active:
                self.mqtt.command_write_preflight = self._arm_command_session
                self._unresolved_continuity_anchor = CommandContinuityAnchor(self.state.instance_owner_lock_path)
                self._command_session_marker = CommandSessionMarker(self.state.instance_owner_lock_path)
                unclean, session_binding = self._command_session_marker.observe_startup()
            anchor = self._unresolved_continuity_anchor
            history, self._unresolved_history_binding = self._unresolved_incident_journal.load_unresolved_command_history()
            if anchor is not None:
                known, binding = anchor.load()
                if history is not None:
                    # Adopt the legacy journal on first upgrade; merge rather
                    # than overwrite a different historical device binding.
                    self._unresolved_history_binding = anchor.record_open(self._unresolved_history_binding)
                    history["binding_consistent"] = self._unresolved_history_binding is not None
                elif known:
                    # No invented journal ID, timestamp or incident count.
                    history = {"state": "OPEN_HISTORY", "historical_only": True,
                               "requires_current_qualification": True,
                               "binding_consistent": binding is not None}
                    self._unresolved_history_binding = binding
            if unclean:
                if history is None:
                    history = {"state": "UNCLEAN_OWNER_HISTORY", "historical_only": True,
                               "requires_current_qualification": True,
                               "binding_consistent": session_binding is not None}
                    self._unresolved_history_binding = session_binding
                else:
                    if self._unresolved_history_binding != session_binding:
                        self._unresolved_history_binding = None
                    history["binding_consistent"] = self._unresolved_history_binding is not None
                history["unclean_owner"] = True
            disposition = "AVAILABLE"
        except Exception as exc:
            # Do not silently resume if an existing journal cannot establish
            # whether an unresolved write survived the restart.
            self._unresolved_history_binding = None
            history = {"state": "HISTORY_UNAVAILABLE", "historical_only": True,
                       "requires_current_qualification": True}
            disposition = "DEGRADED"
            self.log(f"[COMMAND_HISTORY] Startprüfung nicht möglich: {type(exc).__name__}")
        with self.state.lock:
            self.state.command_unresolved_write_history = history
            self.state.command_unresolved_persistence = disposition
        self._mark_unresolved_write()
        if self._direct_http():
            self._sync_stop_incident(startup=True)

    def _sync_stop_incident(self, *, startup=False):
        """One durable transition per incident. Never import an old write permit."""
        journal = self._unresolved_incident_journal
        writer = self.mqtt.http_writer
        if journal is None or not self.state.instance_owner_active:
            return
        saved = getattr(self, "_stop_incident_open", False)
        if not startup and saved == writer.stop_pending:
            return
        try:
            if startup:
                writer.stop_pending = journal.http_stop_incident(writer.identity["sn"])
            else:
                journal.http_stop_incident(writer.identity["sn"], writer.stop_pending)
            self._stop_incident_open = writer.stop_pending
            self.state.http_stop_pending = writer.stop_pending
        except (OSError, sqlite3.Error, ValueError) as exc:
            self.log(f"[HTTP_STOP] Journal nicht verfügbar: {type(exc).__name__}")
            writer.stop_pending = self.state.http_stop_pending = True
            self._stop_incident_open = None

    def _arm_command_session(self, cfg) -> bool:
        """Owner pre-attempt persistence; never manufacture a receipt or permit."""
        mono = time.monotonic()
        if self._command_session_retry_after is not None and mono < self._command_session_retry_after:
            return False
        try:
            if self._command_session_marker is None:
                raise RuntimeError("Command session marker unavailable")
            self._command_session_marker.arm(self._unresolved_binding_digest(self._unresolved_write_binding(cfg)))
        except Exception as exc:
            self._command_session_retry_after = mono + 5.0
            with self.state.lock:
                self.state.command_continuity_arm_failed = True
            self.log(f"[COMMAND_HISTORY] Vorabpersistenz nicht möglich: {type(exc).__name__}")
            return False
        self._command_session_retry_after = None
        with self.state.lock:
            self.state.command_continuity_arm_failed = False
        return True

    def _finish_command_session(self) -> None:
        marker = self._command_session_marker
        if marker is None:
            return
        with self.state.lock:
            pending = self.state.command_unresolved_write
            complete = (not self.state.http_stop_pending and not self.state.command_continuity_arm_failed and
                        not self._http_zero_budget_dirty and
                        (pending is None or pending is self._last_persisted_unresolved))
        if complete:
            try:
                marker.finish_clean_owner()
            except Exception as exc:
                self.log(f"[COMMAND_HISTORY] Sitzungsabschluss nicht möglich: {type(exc).__name__}")

    def _persist_unresolved_transition(self, pending, *, force=False) -> None:
        """Rare explicit unknown-write transition, never a per-cycle write."""
        journal = self._unresolved_incident_journal
        if journal is None:
            return  # isolated historical unit fixtures do not open live paths
        if pending is getattr(self, "_last_persisted_unresolved", None):
            return
        retry_after = getattr(self, "_unresolved_persist_retry_after_monotonic", None)
        if not force and retry_after is not None and time.monotonic() < retry_after:
            with self.state.lock:
                self.state.command_unresolved_persistence = "DEGRADED"
            return
        if self._unresolved_incident_id is None:
            self._unresolved_incident_id = str(uuid.uuid4())
        try:
            values = pending.as_dict()
            values.update(incident_id=self._unresolved_incident_id,
                          binding_sha256=self._unresolved_binding_digest(pending.binding),
                          time_basis="historical_monotonic_session_only", updated_wall_epoch=time.time())
            # Independent marker first; even if either persistence target
            # fails, attempt the other. The owner retry budget remains bounded.
            anchor_error = None
            anchor = self._unresolved_continuity_anchor
            if anchor is not None:
                try:
                    anchor.record_open(None if pending.multiple_bindings else values["binding_sha256"])
                except Exception as exc:
                    anchor_error = exc
            journal.persist_unresolved_command_write(self._unresolved_incident_id, values)
            if anchor_error is not None:
                raise anchor_error
            self._last_persisted_unresolved = pending
            self._unresolved_persist_retry_after_monotonic = None
            disposition = "PERSISTED"
        except Exception as exc:
            # Bound retries (including newer evidence during an outage).
            # A persistence timer is not a command/recovery permit.
            self._unresolved_persist_retry_after_monotonic = time.monotonic() + 5.0
            disposition = "DEGRADED"
            self.log(f"[COMMAND_HISTORY] Persistenz fehlgeschlagen: {type(exc).__name__}")
        with self.state.lock:
            # A callback may have appended newer evidence during the database
            # write. Do not label that newer incident snapshot as persisted.
            self.state.command_unresolved_persistence = (disposition if disposition == "DEGRADED"
                or self.state.command_unresolved_write is pending else "PENDING_OWNER_PERSISTENCE")

    def _direct_http(self):
        return (self.state.command_transport == "HTTP" and self.state.instance_owner_active
                and isinstance(self.mqtt, MqttBridge) and self.mqtt.http_writer is not None)

    def _writer_connected(self):
        return self._direct_http() or (self.state.command_transport == "MQTT"
            and self.state.mqtt_connected and not self.state.mqtt_local_transport_unavailable)

    def _reconcile_pending_command_transport(self):
        if isinstance(self.mqtt, MqttBridge):
            self.mqtt.reconcile_pending_commands()
            self._mark_unresolved_write()

    def _mark_unresolved_write(self, *, force_persist=False) -> None:
        """Expose missing authority to resume; no claim of neutral hardware."""
        # MQTT callbacks only set the in-memory incident. The single command
        # owner persists its latest bounded evidence, never the network thread.
        with self.state.lock:
            pending = self.state.command_unresolved_write
        if pending is not None and pending is not getattr(self, "_last_persisted_unresolved", None):
            self._persist_unresolved_transition(pending, force=force_persist)
        with self.state.lock:
            if not self.state.has_unresolved_write:
                return
            self.state.command_state_gate_state = "UNRESOLVED_WRITE"
            self.state.command_lifecycle_state = "UNRESOLVED_WRITE"
            self.state.command_effect_category = "COMMAND_WRITE_UNRESOLVED"
            self.state.command_effect_confirmed = False
            self.state.command_effect_reason = (
                "Ausgang eines Gerätekommandos ungeklärt. Aktive Steuerung nicht verfügbar; "
                "Neutralität allein schließt verspätete Ausführung nicht aus. "
                "Anlage vor Ort prüfen und Herstellersteuerung nur bei gesichert exklusiver Autorität nutzen."
            )
            if self.state.command_unresolved_write_history is not None:
                self.state.command_effect_reason = (
                    "Offener Gerätekommando-Vorfall aus früherem Betrieb oder nicht lesbare Historie. "
                    "Keine aktuelle Freigabe; Anlage vor Ort prüfen.")
            if self.state.command_unresolved_persistence == "DEGRADED":
                self.state.command_effect_reason += " Vorfallpersistenz eingeschränkt."
            self.state.add_limiter("UNRESOLVED_WRITE")

    @staticmethod
    def _unresolved_write_binding(cfg):
        return (cfg.get("DEVICE_ID"), MqttBridge._broker_endpoint(cfg))

    @staticmethod
    def _unresolved_binding_digest(binding):
        return hashlib.sha256(json.dumps(binding, ensure_ascii=True).encode()).hexdigest()

    def _historical_zero_binding_current(self, cfg, transport_context, snapshot):
        """History cannot route a command. Qualify the current writer and identity.

        One current, non-retained, bound core observation after startup is
        sufficient for the existing reduction-only exception, not for active
        control. An HTTP observation must come from a GET started after startup.
        """
        barrier = self._unresolved_history_started_monotonic
        digest = self._unresolved_history_binding
        if (barrier is None or digest is None or transport_context is None
                or not self._config_control_allowed() or not cfg.get("DEVICE_ID")
                or transport_context[3] != cfg
                or digest != self._unresolved_binding_digest(self._unresolved_write_binding(cfg))):
            return False
        mono = time.monotonic()
        worker = self.zendure_api_worker
        report = worker.latest_snapshot() if worker is not None else None
        for key in ("smartMode", "acMode", "inputLimit", "outputLimit"):
            obs = snapshot.get("selected_observations", {}).get(key, {})
            age = obs.get("age_s")
            if obs.get("qualification") != "CURRENT" or age is None or not barrier < mono - age <= mono:
                continue
            if obs.get("source") == "MQTT":
                return True
            if obs.get("source") == "HTTP" and report is not None:
                started, finished = report.last_success_request_started_monotonic, report.last_success_monotonic
                if (started is not None and finished is not None and barrier < started <= finished <= mono
                        and abs((mono - age) - finished) < 1e-6
                        and report.successful_data_config_generation == worker.config_generation):
                    return True
        return False

    def _unresolved_current_neutral(self, cfg):
        """Current qualified zero AFTER relevant operations; suppression only."""
        local_pending, local_completed = (self.mqtt.pending_command_observation()
            if isinstance(self.mqtt, MqttBridge) else ((), None))
        if local_pending:
            return False
        max_age = max(5, int(cfg.get("ZENDURE_COMMAND_STATE_FRESH_SECONDS", 30) or 30))
        tolerance = max(10, int(cfg.get("COMMAND_EFFECT_TOLERANCE_W", 80) or 80))
        worker = self.zendure_api_worker
        http = worker.latest_snapshot() if worker is not None else None
        with self.state.lock:
            unresolved = self.state.command_unresolved_write
            if unresolved is None:
                if self.state.command_unresolved_write_history is None or self._unresolved_history_started_monotonic is None:
                    return False
                barrier = self._unresolved_history_started_monotonic
            else:
                barrier = unresolved.latest.finished_monotonic_ns / 1e9
            if local_completed is not None:
                barrier = max(barrier, local_completed)
            for record in (self.state.command_last_dispatch_record, self.state.command_last_accepted_dispatch):
                if record is not None:
                    for receipt in record.receipts:
                        if receipt.attempted:
                            barrier = max(barrier, receipt.finished_monotonic_ns / 1e9)
            group = self.state.qualified_neutral_receipt_group(cfg, max_age, tolerance)
            if group is None or min(group[1]) <= barrier:
                return False
            # A GET started before the operation cannot support even this
            # non-authorizing suppression decision, regardless of arrival time.
            core_http = group[0][1][0] == "HTTP"
            ac_http = group[0][2][0] == "Lokale API"
            if core_http or ac_http:
                if http is None or http.last_success_request_started_monotonic is None:
                    return False
                started, finished = http.last_success_request_started_monotonic, http.last_success_monotonic
                if finished is None or not barrier < started <= finished <= time.monotonic():
                    return False
                stamps = (group[1][:4] if core_http else ()) + (group[1][4:] if ac_http else ())
                if any(stamp != finished for stamp in stamps):
                    return False
            return True

    def _recover_unresolved_write(self, cfg: Dict[str, Any]) -> None:
        """Use only the existing safety-zero path, never replay a nonzero intent.

        A single reading cannot resume power. AUTO recovery is evaluated
        separately at the start of the next cycle.
        """
        with self.state.lock:
            pending = self.state.command_unresolved_write
            history = self.state.command_unresolved_write_history
            connected = self._writer_connected()
        self._mark_unresolved_write()
        if pending is None and history is None:
            return
        if (not connected or (pending is not None and (pending.multiple_bindings
                or pending.binding != self._unresolved_write_binding(cfg)))):
            # Never redirect a previous device's recovery to a new endpoint.
            return
        neutral = self._new_command_batch(0, reason="UNRESOLVED_WRITE_NEUTRALIZATION",
            explicit_neutralize=True, ac_mode=self._last_non_neutral_ac_mode, safety_relevant=True)
        self._publish_command_batch(neutral, force=True, publish_kind="late_effect_guard")
        self._mark_unresolved_write()

    @staticmethod
    def _pending_reductions_cover_active(receipts):
        """Two locally accepted reductions ordered after every pending active packet.

        This avoids duplicate queue entries, not device-effect confirmation.
        """
        active = [r for r in receipts if r.field in {"input_limit", "output_limit"}
                  and type(r.value) is int and r.value > 0]
        if not active:
            return False
        last_index = max(i for i, r in enumerate(receipts) if r in active)
        return {r.field for r in receipts[last_index + 1:] if r.accepted
                and r.field in {"input_limit", "output_limit"} and r.value == 0} == {
                    "input_limit", "output_limit"}

    def _dispatch_soc_boundary(self, current_cfg, signed, batch):
        """One effective limit for both telemetry and final device report."""
        manual_mode = current_cfg.get("MANUAL_MODE", "AUTO")
        if signed > 0:
            boundary = int(current_cfg.get("MAX_SOC_PERCENT", 100))
            if manual_mode == "FIXED_CHARGE":
                boundary = min(boundary, int(current_cfg.get("MANUAL_FIXED_CHARGE_TARGET_SOC", boundary)))
            elif (getattr(self.mqtt, "evcc", None) is not None and
                  batch.reason.removeprefix("DEVICE_CAP_REVALIDATED:") in
                  ("BATTERY_CARE_EMERGENCY", "BATTERY_CARE_GRID_MAINTENANCE")):
                reserve = self._care_grid_episode.target_reserve_soc
                boundary = min(boundary, reserve if type(reserve) is int else 0)
        else:
            boundary = int(current_cfg.get("MIN_SOC_PERCENT", 15))
            if manual_mode == "FIXED_DISCHARGE":
                boundary = max(boundary, int(current_cfg.get("MANUAL_FIXED_DISCHARGE_TARGET_SOC", boundary)))
            elif manual_mode == "AUTO":
                boundary = self._effective_auto_min_soc(current_cfg)
                if batch.reason.removeprefix("DEVICE_CAP_REVALIDATED:") == "NIGHT_DISCHARGE":
                    stop_soc = self._effective_night_stop_soc(current_cfg)
                    if stop_soc is not None:
                        boundary = max(boundary, stop_soc)
        return boundary

    def _required_reduction(self, cfg, signed):
        charge = signed > 0
        snapshot = self._command_state_snapshot(cfg)
        current = snapshot.get("input_limit_w" if charge else "output_limit_w")
        if type(current) is not int or current <= abs(signed):
            return False
        return abs(self._clamp_signed_target_to_device_limits(current if charge else -current, cfg)) < current

    def _send_command_field(self, attempt, batch, field, value, forced, attempt_preflight):
        """Apply the last device and ownership checks before each individual write."""
        transport_context, dispatch_sequence_id, receipts, published = attempt
        # Real bridge always supplies explicit RC-based outcomes. Only
        # historical in-process test doubles use the old bool setters.
        if isinstance(self.mqtt, MqttBridge):
            if field in {"input_limit", "output_limit"} and int(value) > 0:
                current_cfg = self.config_manager.get() if self.config_manager is not None else {}
                signed = int(value) if field == "input_limit" else -int(value)
                if self._clamp_signed_target_to_device_limits(signed, current_cfg) != signed:
                    # Cap changed during the non-atomic sequence. Do not send
                    # this active limit. Subsequent cycle evaluates current
                    # demand and safe neutralization, not this old target.
                    now_ns = time.monotonic_ns()
                    receipts.append(CommandPublishReceipt(field, value, LOCAL_REJECTED, False, None,
                        now_ns, now_ns, transport_context[1], transport_context[2], dispatch_sequence_id))
                    self.state.add_limiter("DEVICE_CAP_CHANGED_BEFORE_DISPATCH")
                    return False
                prior_preflight = attempt_preflight

                def active_state_allows_dispatch():
                    current_cfg = self.config_manager.get() if self.config_manager is not None else {}
                    if self._clamp_signed_target_to_device_limits(signed, current_cfg) != signed:
                        self.state.add_limiter("DEVICE_CAP_CHANGED_BEFORE_DISPATCH")
                        return False
                    snapshot = self._command_state_snapshot(current_cfg)
                    if (not snapshot.get("flash_protection_active")
                            or not self._command_static_invariants_match(snapshot, batch)):
                        self.state.add_limiter("COMMAND_STATIC_STATE_CHANGED_BEFORE_DISPATCH")
                        return False
                    # Use the current selected SOC, not the cycle's earlier
                    # value. A durable marker can outlive a hard limit or
                    # the active fixed-mode target. Do not replay that intent.
                    with self.state.lock:
                        soc = self.state.battery_soc
                        soc_fresh = self.soc_is_fresh(current_cfg)
                    if not soc_fresh or soc is None:
                        self.state.add_limiter("SOC_STALE")
                        return False
                    boundary = self._dispatch_soc_boundary(current_cfg, signed, batch)
                    allowed = soc < boundary if signed > 0 else soc > boundary
                    if not allowed:
                        self.state.add_limiter("SOC_LIMIT_CHANGED_BEFORE_DISPATCH")
                        return False
                    return True

                def active_preflight():
                    # The durable owner marker and optional retry budget
                    # reservation can block. Recheck after each boundary.
                    if not active_state_allows_dispatch():
                        return False
                    if prior_preflight is None:
                        return True
                    return prior_preflight() and active_state_allows_dispatch()

                attempt_preflight = active_preflight
                forced = forced or self._required_reduction(current_cfg, signed)
            preflight_args = {} if attempt_preflight is None else {"attempt_preflight": attempt_preflight}
            if (self.mqtt.http_writer is not None and field in {"input_limit", "output_limit"}
                    and int(value) > 0):
                preflight_args["soc_boundary"] = self._dispatch_soc_boundary(current_cfg, signed, batch)
            receipt = self._timed_mqtt_setter(
                self.mqtt.publish_command_receipt, field, value, force=forced,
                expected_context=transport_context, dispatch_sequence_id=dispatch_sequence_id, **preflight_args)
            receipts.append(receipt)
            with self.state.lock:
                old_unresolved = self.state.command_unresolved_write
                self.state.command_unresolved_write = UnresolvedCommandWrites.observe(old_unresolved, receipt,
                    self._unresolved_write_binding(transport_context[3]))
                new_unresolved = self.state.command_unresolved_write
            if (new_unresolved is not None and field in {"input_limit", "output_limit"}
                    and value == 0 and receipt.attempted):
                self._unresolved_zero_last_attempt_monotonic = receipt.finished_monotonic_ns / 1e9
            if new_unresolved is not old_unresolved:
                self._persist_unresolved_transition(new_unresolved)
                if old_unresolved is None and self._direct_http() and transport_context[3].get("MANUAL_MODE") == "AUTO":
                    self._auto_incident = (new_unresolved, self.mqtt.http_writer,
                                           self.zendure_api_worker, self.state._command_http_generation)
                    self._auto_window = None
            if old_unresolved is None and new_unresolved is not None:
                self.state.add_event("Gerätekommando ungeklärt: aktive Steuerung bis zur sicheren Klärung gesperrt.")
            accepted = receipt.accepted
        else:
            accepted = getattr(self, "_mqtt_set_" + field)(value, force=forced)
        if accepted:
            published.append(field)
        return accepted

    def _record_command_attempt(self, attempt, batch, worker, http_generation, publish_kind, event, forced):
        """Keep the per-write receipts and aggregate observation on one attempt."""
        transport_context, dispatch_sequence_id, receipts, published = attempt
        if receipts and any(r.failed for r in receipts):
            unknown = any(r.status == "OUTCOME_UNKNOWN" for r in receipts)
            event = ("COMMAND_BATCH_PARTIAL_UNKNOWN" if published and unknown else
                     "COMMAND_BATCH_PARTIAL" if published else
                     "COMMAND_BATCH_OUTCOME_UNKNOWN" if unknown else "COMMAND_BATCH_REJECTED")
        # Hold the state lock across legacy event identity and immutable
        # operation record publication; status cannot observe half a batch.
        with self.state.lock:
            self._record_desired_command_batch(batch, tuple(published), forced=forced,
                                               publish_event=event)
            if receipts:
                rec = BatchDispatchRecord(batch, publish_kind,
                    self.state.command_publish_event_id if published else None,
                    tuple(receipts), dispatch_sequence_id)
                self.state.command_last_dispatch_record = rec
                self.state.capture_command_dispatch(rec)
                # Bind to this exact record, including losses observed by
                # the network callback before event registration.
                self.mqtt.bind_pending_batch_event(rec)
                attempts = [r.finished_monotonic_ns / 1e9 for r in receipts if r.attempted
                            and (getattr(self, "_preparation_pending", False)
                                 or (batch.intent in {INTENT_CHARGE, INTENT_DISCHARGE}
                                     and (r.field in {"smart_mode", "ac_mode"} or r.value == 0)))]
                if attempts and not rec.active_limit_accepted:
                    self._preparation_pending = True
                    self._preparation_barrier = max(attempts)
                    self._preparation_neutral_first = None
                    self._preparation_neutral_last = None
                    self._preparation_receipt_context = None
                outstanding, completed = self.mqtt.pending_command_observation()
                if (batch.intent == INTENT_NEUTRALIZE and (outstanding or (
                        completed is not None and any(r.attempted and
                            completed >= r.started_monotonic_ns / 1e9 for r in receipts)))):
                    self._preparation_pending = True
                    self._preparation_mode_sent = None
                    self._preparation_neutral_first = None
                    self._preparation_neutral_last = None
                    self._preparation_receipt_context = None
                if rec.active_limit_accepted:
                    self._preparation_last_active_mode = batch.ac_mode
                    active_field = "input_limit" if batch.intent == INTENT_CHARGE else "output_limit"
                    active_receipt = next(r for r in rec.receipts if r.field == active_field
                        and r.accepted and type(r.value) is int and r.value == abs(batch.signed_target_w))
                    self._last_active_dispatch_for_fence = (
                        active_receipt, self._unresolved_write_binding(transport_context[3]), rec.event_id)
                if published:
                    self.state.command_last_accepted_dispatch = rec
                if any(r.attempted for r in receipts):
                    issued = rec.signed_issued_w
                    power_issued = issued is not None
                    evaluable = power_issued and worker is not None and http_generation is not None
                    previous_observation = self.state.command_issued_http_observation or {}
                    if previous_observation.get("readback") == "PENDING":
                        self.state.record_command_issued_observation(dict(previous_observation,
                            readback="NOT_EVALUABLE", reason="SUPERSEDED_BY_ATTEMPT"))
                    self._issued_http_context = (rec, transport_context, worker, http_generation) if evaluable else None
                    self.state.record_command_issued_observation({
                        "event_id": rec.event_id, "dispatch_sequence_id": dispatch_sequence_id,
                        "connection_generation": transport_context[1], "headunit_generation": transport_context[2],
                        "http_generation": http_generation,
                        "dispatch_finished_monotonic_ns": max(r.finished_monotonic_ns for r in receipts if r.attempted),
                        "attempted_target_w": batch.signed_target_w, "issued_target_w": issued,
                        "readback_scope": ("NEUTRALIZATION_LIMITS_ONLY" if issued == 0 and batch.intent != INTENT_NEUTRALIZE
                                           else "FULL_ISSUED_STATE" if power_issued else "NONE"),
                        "readback": "PENDING" if evaluable else "NOT_EVALUABLE",
                        "physical_tracking": "NOT_EVALUABLE",
                        "reason": ("AWAITING_POST_DISPATCH_REPORT" if evaluable else
                                   "HTTP_NOT_AVAILABLE" if power_issued else "LOCAL_DISPATCH_NOT_COMPLETE"),
                        "device_ack": False, "historical_observation": True,
                    })
        # A concurrent worker GET may predate the final validation GET. Never
        # promote that old report or the writer's readback to a power sample.
        if (isinstance(worker, ZendureLocalApiWorker) and self._direct_http()
                and any(r.attempted for r in receipts)):
            worker.refresh_after_write()
        self._mark_unresolved_write()
        return event

    def _publish_command_batch(
        self,
        batch: DesiredCommandBatch,
        *,
        force: bool = False,
        publish_kind: str = "normal",
        required_context=None,
        active_retry_check=None,
        strict_active_retry=False,
    ) -> Tuple[str, ...]:
        """Publish the minimum safe Zendure command set (RC13 contract).

        Non-neutral dynamic control is impossible until smartMode=1 is freshly
        read back. A single, intent-based gate enforces the retry interval even
        when the exact watt target changes every controller cycle. Safety zero
        commands remain possible, but at most once per retry window until their
        read-back/effect is confirmed.
        """
        cfg = self.config_manager.get() if self.config_manager is not None else {}
        self._ensure_command_lifecycle_attrs()
        self._reconcile_pending_command_transport()
        with self.state.lock:
            unresolved = self.state.has_unresolved_write
        if (batch.intent in {INTENT_CHARGE, INTENT_DISCHARGE} and self._direct_http()
                and self.state.http_device_issue and not unresolved):
            self.state.add_limiter("HTTP_DEVICE_GUARD")
            return tuple()
        if batch.intent in {INTENT_CHARGE, INTENT_DISCHARGE} and self._external_veto(cfg):
            self.state.add_limiter("EXTERNAL_EVCC_OVERRIDE")
            return tuple()
        if unresolved and batch.intent in {INTENT_CHARGE, INTENT_DISCHARGE}:
            # Keep current intent separate from the safety zero operation. No
            # active publish (including resync) can bypass this common gate.
            self._recover_unresolved_write(cfg)
            self._mark_unresolved_write()
            return tuple()
        if unresolved and batch.intent == INTENT_NEUTRALIZE:
            publish_kind = "late_effect_guard"
        if batch.intent in {INTENT_CHARGE, INTENT_DISCHARGE}:
            bounded = self._clamp_signed_target_to_device_limits(batch.signed_target_w, cfg)
            if bounded != batch.signed_target_w:
                if strict_active_retry and bounded != 0:
                    return tuple()
                batch = self._new_command_batch(bounded,
                    reason="DEVICE_CAP_REVALIDATED:" + batch.reason,
                    explicit_neutralize=bounded == 0, safety_relevant=bounded == 0)
                if batch.intent == INTENT_NEUTRALIZE:
                    publish_kind = "neutralization"
        if batch.intent not in {INTENT_CHARGE, INTENT_DISCHARGE}:
            self._queued_active_resync = None
            self._active_resync_in_cycle = None
        local_pending, local_completed = (self.mqtt.pending_command_observation()
            if isinstance(self.mqtt, MqttBridge) else ((), None))
        active_field = {INTENT_CHARGE: "input_limit", INTENT_DISCHARGE: "output_limit"}.get(batch.intent)
        pending_transition = bool(local_pending and (active_field is None or
            self.mqtt.pending_conflicts_with_active(local_pending, active_field)))
        if pending_transition:
            self._preparation_pending = True
            self._preparation_neutral_first = None
            self._preparation_neutral_last = None
            self._preparation_receipt_context = None
            if batch.intent == INTENT_NEUTRALIZE:
                self._preparation_mode_sent = None
        published = []
        smart_supported = self._smart_mode_contract_supported()

        receipts = []
        # Distinct dispatch-attempt identity even when identical desired state
        # reuses its sequence ID or all receipts are rejected/unknown.
        self._command_dispatch_sequence_id += 1
        dispatch_sequence_id = self._command_dispatch_sequence_id
        transport_context = self.mqtt.command_context() if isinstance(self.mqtt, MqttBridge) else None
        if required_context is not None and (transport_context != required_context
                or cfg != required_context[3] or unresolved or local_pending
                or batch.intent != INTENT_NEUTRALIZE):
            return tuple()
        # Observe the HTTP generation at dispatch, never infer it from a later
        # report. This private reference is bounded to one attempted batch.
        worker = self.zendure_api_worker
        http_generation = worker.config_generation if worker is not None else None

        attempt = _DispatchAttempt(transport_context, dispatch_sequence_id, receipts, published)

        def send(field, value, *, forced, attempt_preflight=None):
            return self._send_command_field(attempt, batch, field, value, forced, attempt_preflight)

        def record(event, *, forced):
            return self._record_command_attempt(attempt, batch, worker, http_generation, publish_kind, event, forced)

        # Compatibility path for historical test doubles only.
        if not smart_supported:
            if unresolved:
                return tuple()  # legacy adapters cannot qualify recovery routing
            if batch.intent == INTENT_CHARGE:
                if self._mqtt_set_ac_mode(batch.ac_mode, force=force): published.append("ac_mode")
                if self._mqtt_set_output_limit(0, force=force): published.append("output_limit")
                if self._mqtt_set_input_limit(batch.input_limit_w, force=force): published.append("input_limit")
            elif batch.intent == INTENT_DISCHARGE:
                if self._mqtt_set_ac_mode(batch.ac_mode, force=force): published.append("ac_mode")
                if self._mqtt_set_input_limit(0, force=force): published.append("input_limit")
                if self._mqtt_set_output_limit(batch.output_limit_w, force=force): published.append("output_limit")
            elif batch.intent == INTENT_NEUTRALIZE:
                if publish_kind not in {"late_effect_guard", "late_effect_guard_resync"} and self._mqtt_set_ac_mode(batch.ac_mode, force=force):
                    published.append("ac_mode")
                if self._mqtt_set_input_limit(0, force=force): published.append("input_limit")
                if self._mqtt_set_output_limit(0, force=force): published.append("output_limit")
            event = (
                "FULL_STATE_RESYNC_SENT" if publish_kind == "resync" and published
                else "LATE_EFFECT_GUARD_NEUTRALIZATION_RESYNC_SENT" if publish_kind == "late_effect_guard_resync" and published
                else "LATE_EFFECT_GUARD_NEUTRALIZATION_SENT" if publish_kind == "late_effect_guard" and published
                else "FULL_STATE_NEUTRALIZATION_SENT" if publish_kind == "neutralization" and published
                else None
            )
            self._record_desired_command_batch(batch, tuple(published), forced=force, publish_event=event)
            return tuple(published)

        snapshot = self._command_state_snapshot(cfg)
        previous = self._desired_command_batch
        intent_changed = previous is None or previous.intent != batch.intent
        # Safety zero never needs a new direction. Use actual qualified mode
        # for the neutral desired record, without asserting a mode change.
        if (isinstance(self.mqtt, MqttBridge) and batch.intent == INTENT_NEUTRALIZE
                and snapshot.get("ac_mode") in {"Input mode", "Output mode"}
                and snapshot["ac_mode"] != batch.ac_mode):
            batch = self._new_command_batch(0, reason=batch.reason, explicit_neutralize=True,
                ac_mode=snapshot["ac_mode"], safety_relevant=batch.safety_relevant)
        now = time.time()
        retry_s = max(5, int(cfg.get("ZENDURE_COMMAND_STATE_RETRY_SECONDS", 30) or 30))
        smart_retry_s = max(5, int(cfg.get("ZENDURE_SMART_MODE_RETRY_SECONDS", retry_s) or retry_s))
        flash_active = bool(snapshot.get("flash_protection_active") and snapshot.get("smart_mode") == 1)
        complete = bool(snapshot.get("complete"))
        state_matches = self._command_state_matches_batch(snapshot, batch)
        static_matches = self._command_static_invariants_match(snapshot, batch)
        if required_context is not None and not (flash_active and complete and state_matches):
            return tuple()
        # A nonzero HTTP retry grants one active-limit operation only. It
        # cannot open static preparation or acquire another write authority.
        if (strict_active_retry and batch.intent in {INTENT_CHARGE, INTENT_DISCHARGE}
                and (local_pending or not flash_active or not static_matches
                     or active_retry_check is None or not active_retry_check(batch))):
            return tuple()

        def publish_full_state(*, include_smart: bool, event: str, include_ac_mode: bool = True) -> Tuple[str, ...]:
            if include_smart:
                send("smart_mode", True, forced=True)
            with self.state.lock:
                write_unknown = self.state.has_unresolved_write
            mode_accepted = not include_ac_mode or (not write_unknown and send("ac_mode", batch.ac_mode, forced=True))
            if batch.intent == INTENT_CHARGE:
                # Local acceptance is only a prerequisite for the existing
                # batch; qualified device-state sequencing follows in P0-B.
                if mode_accepted and send("output_limit", 0, forced=True):
                    send("input_limit", batch.input_limit_w, forced=True)
            elif batch.intent == INTENT_DISCHARGE:
                if mode_accepted and send("input_limit", 0, forced=True):
                    send("output_limit", batch.output_limit_w, forced=True)
            else:
                # Independent reductions to zero must both be attempted even
                # after a failed first reduction. No active limit follows.
                send("input_limit", 0, forced=True)
                send("output_limit", 0, forced=True)
            record(event, forced=force)
            return tuple(published)

        # Safety neutralisation is the only write path allowed before fresh flash
        # protection. It is strictly rate-limited and never changes off-grid mode.
        if batch.intent == INTENT_NEUTRALIZE:
            if self._direct_http():
                external = self._observe_external_stop(cfg, batch)
                if self.mqtt.http_writer.stop_pending:
                    self._set_command_state_gate(COMMAND_GATE_SAFETY_NEUTRALIZATION, now=now)
                    field = self._owned_stop_field(cfg, transport_context, unresolved, local_pending)
                    if field is None:
                        return self._wait_for_stop(batch)
                    publish_kind = "http_counter_stop"
                    send(field, 0, forced=True)
                    record("HTTP_COUNTER_STOP", forced=True)
                    return tuple(published)
                if external:
                    return self._wait_for_stop(batch)
            if unresolved and self._only_smart_unknown(cfg):
                self._record_desired_command_batch(batch, tuple(), forced=False,
                                                   publish_event="COMMAND_STATE_WAITING")
                self._mark_unresolved_write()
                return tuple()
            if unresolved:
                self._ensure_command_lifecycle_attrs()
                mono = time.monotonic()
                last = self._unresolved_zero_last_attempt_monotonic
                if (self._unresolved_current_neutral(cfg)
                        or (last is not None and mono - last < retry_s)):
                    self._mark_unresolved_write()
                    return tuple()
                with self.state.lock:
                    connected = self._writer_connected()
                    pending = self.state.command_unresolved_write
                    history = self.state.command_unresolved_write_history
                if (not connected or transport_context is None or transport_context[3] != cfg
                        or (pending is not None and (pending.multiple_bindings
                        or pending.binding != self._unresolved_write_binding(cfg)))
                        or (history is not None and not self._historical_zero_binding_current(cfg, transport_context, snapshot))
                        or (pending is None and history is None)):
                    self._mark_unresolved_write()
                    return tuple()
                self._unresolved_zero_last_attempt_monotonic = mono
                result = publish_full_state(include_smart=False, include_ac_mode=False,
                                            event="UNRESOLVED_WRITE_NEUTRALIZATION_SENT")
                self._mark_unresolved_write()
                return result
            # A confirmed physical mismatch must remain recovery-capable even
            # when the command read-back already says 0/0. In that case the
            # resync deliberately republishes the full neutral state.
            pending_nonzero = any(r.field in {"input_limit", "output_limit"}
                and type(r.value) is int and r.value > 0 for r in local_pending)
            # Keep safety intent and observation pending rather than creating
            # another zero pair while a complete ordered pair is still queued.
            if pending_nonzero and self._pending_reductions_cover_active(local_pending):
                self._set_command_state_gate(COMMAND_GATE_SAFETY_NEUTRALIZATION, now=now)
                self._record_desired_command_batch(batch, tuple(), forced=False,
                    publish_event="COMMAND_STATE_WAITING")
                return tuple()
            if state_matches and self._last_active_dispatch_for_fence is not None:
                # A pre-command zero cannot cancel the first safety reduction.
                active = self._last_active_dispatch_for_fence[0]
                barrier = active.finished_monotonic_ns / 1e9
                tolerance = max(10, int(cfg.get("COMMAND_EFFECT_TOLERANCE_W", 80) or 80))
                state_matches = self._post_operation_neutral_group(cfg, barrier, tolerance) is not None
            if state_matches and not pending_nonzero and publish_kind not in {"resync", "late_effect_guard", "late_effect_guard_resync"}:
                self._set_command_state_gate(COMMAND_GATE_READY, now=now)
                self._command_state_verification_signature = ""
                self._command_state_verification_monotonic = None
                self._record_desired_command_batch(
                    batch, tuple(), forced=False,
                    publish_event="NEUTRALIZATION_REASON_UPDATED" if previous and previous.intent == INTENT_NEUTRALIZE and previous.reason != batch.reason else "COMMAND_BATCH_DEDUPED",
                )
                return tuple()

            phase = COMMAND_GATE_SAFETY_NEUTRALIZATION
            can_retry = self._gate_retry_allowed(phase, INTENT_NEUTRALIZE, retry_s=retry_s, now=now)
            self._set_command_state_gate(phase, retry_s=retry_s, now=now)
            if not can_retry:
                self._record_desired_command_batch(batch, tuple(), forced=False, publish_event="COMMAND_STATE_WAITING")
                return tuple()

            event = (
                "FULL_STATE_RESYNC_SENT" if publish_kind == "resync"
                else "LATE_EFFECT_GUARD_NEUTRALIZATION_RESYNC_SENT" if publish_kind == "late_effect_guard_resync"
                else "LATE_EFFECT_GUARD_NEUTRALIZATION_SENT" if publish_kind == "late_effect_guard"
                else "FULL_STATE_NEUTRALIZATION_SENT"
            )
            result = publish_full_state(
                include_smart=not flash_active and not isinstance(self.mqtt, MqttBridge),
                include_ac_mode=(not isinstance(self.mqtt, MqttBridge)
                                 and publish_kind not in {"late_effect_guard", "late_effect_guard_resync"}),
                event=event,
            )
            self._set_command_state_gate(phase, retry_s=retry_s, now=now)
            self._mark_unresolved_write()
            return result

        if batch.intent not in {INTENT_CHARGE, INTENT_DISCHARGE}:
            self._set_command_state_gate(COMMAND_GATE_UNPROTECTED, now=now)
            self._record_desired_command_batch(batch, tuple(), forced=False, publish_event="COMMAND_BATCH_DEDUPED")
            return tuple()

        if isinstance(self.mqtt, MqttBridge):
            manual = str(cfg.get("MANUAL_MODE", "AUTO"))
            if (transport_context is None or transport_context[3] != cfg
                    or not self._config_control_allowed() or self._late_effect_guard_active
                    or manual == "STOP_HOLD"
                    or (manual == "FIXED_CHARGE" and batch.intent != INTENT_CHARGE)
                    or (manual == "FIXED_DISCHARGE" and batch.intent != INTENT_DISCHARGE)):
                self._set_command_state_gate(COMMAND_GATE_WAIT_FULL_STATE, now=now)
                event = record("COMMAND_STATE_WAITING", forced=False)
                self._mark_command_state_waiting(batch, event, tuple())
                return tuple()

        # Hard gate: stale smartMode=1 is not sufficient. Only a fresh read-back
        # may unlock active limits, including force/resync paths.
        if not flash_active:
            phase = COMMAND_GATE_WAIT_SMART_MODE
            if self._direct_http():
                reserve = self._smart_reservation(cfg, batch, smart_retry_s)
                if reserve and not local_pending:
                    preflight, cancel = reserve
                    send("smart_mode", True, forced=True, attempt_preflight=preflight)
                    if receipts:
                        cancel(receipts[-1], dispatch_sequence_id)
            elif not isinstance(self.mqtt, MqttBridge) and self._gate_retry_allowed(
                    phase, batch.intent, retry_s=smart_retry_s, now=now):
                # Isolated legacy adapters only. MQTT lacks the bound final
                # device report needed to authorize the one-shot operation.
                send("smart_mode", True, forced=True)
            self._set_command_state_gate(phase, retry_s=smart_retry_s, now=now)
            event = "SMART_MODE_ENABLE_SENT" if published else "COMMAND_STATE_WAITING"
            event = record(event, forced=False)
            self._mark_command_state_waiting(batch, event, tuple(published))
            self._mark_unresolved_write()
            return tuple(published)

        if isinstance(self.mqtt, MqttBridge):
            # D05: one owner, one preparation step. Local acceptance of a
            # static write is not a device readback. The legacy bool adapters
            # below are retained for historical isolated tests only.
            self._ensure_command_lifecycle_attrs()
            mono = time.monotonic()
            max_age = max(5, int(cfg.get("ZENDURE_COMMAND_STATE_FRESH_SECONDS", 30) or 30))
            tolerance = max(10, int(cfg.get("COMMAND_EFFECT_TOLERANCE_W", 80) or 80))
            context = (transport_context, worker, http_generation)
            if self._preparation_pending and self._preparation_context not in (None, context):
                self._preparation_barrier = mono
                self._preparation_neutral_first = None
                self._preparation_neutral_last = None
                self._preparation_receipt_context = None
                self._preparation_mode_sent = None
            # A change of only the current fixed-power setting to a higher
            # value is not a new device/session or direction transition. It
            # cannot authorize a write: only the no-write wait below may use
            # this relation, and all current safety/readback/power checks still
            # apply. Reductions or any other config change remain strict.
            wait_context_matches = self._preparation_context in (None, context)
            if (not self._preparation_pending and not wait_context_matches
                    and transport_context is not None):
                old_transport, old_worker, old_http_generation = self._preparation_context
                fixed_mode, power_key = (
                    ("FIXED_CHARGE", "MANUAL_FIXED_CHARGE_POWER_W")
                    if batch.intent == INTENT_CHARGE else
                    ("FIXED_DISCHARGE", "MANUAL_FIXED_DISCHARGE_POWER_W"))
                if (old_transport is not None and old_transport[:3] == transport_context[:3]
                        and old_worker is worker and old_http_generation == http_generation
                        and manual == fixed_mode):
                    old_cfg = old_transport[3]
                    old_power, new_power = old_cfg.get(power_key), cfg.get(power_key)
                    wait_context_matches = bool(
                        type(old_power) is int and type(new_power) is int
                        and 0 < old_power < new_power
                        and dict(old_cfg, **{power_key: new_power}) == cfg)
            # Uncertainty confined to the volatile active register must not
            # manufacture a direction-change episode. Preserve qualified,
            # already permissible physical flow, but do not write until the
            # original complete-state gate is satisfied. Genuine preparation,
            # unresolved/transition operations and safety zero retain priority.
            if (not self._preparation_pending and not pending_transition
                    and wait_context_matches
                    and self._preparation_last_active_mode in (None, batch.ac_mode)
                    and (previous is None or previous.intent == batch.intent)
                    # A retry cannot turn incomplete dynamic readback into
                    # evidence of a required direction change. It is consumed
                    # by the current cycle without sending or replaying it.
                    and publish_kind in {"normal", "resync"}
                    and transport_context is not None and transport_context[3] == cfg
                    and self._config_control_allowed() and not self._late_effect_guard_active
                    and str(cfg.get("MANUAL_MODE", "AUTO")) != "STOP_HOLD"
                    and (wait_reason := self._isolated_active_limit_wait_reason(snapshot, batch, cfg))
                    # An already accepted same-direction local queue is not
                    # a transition, but each pending payload must remain
                    # bound to the current session and within today's limits.
                    # No new writes; lost/unknown/unsafe queue retains safety.
                    and (not local_pending or (
                        all(r.accepted and r.attempted
                            and r.connection_generation == transport_context[1]
                            and r.headunit_generation == transport_context[2]
                            and r.field == active_field and type(r.value) is int
                            and 0 < r.value <= abs(batch.signed_target_w)
                            for r in local_pending)
                        and self._clamp_signed_target_to_device_limits(batch.signed_target_w, cfg)
                            == batch.signed_target_w))):
                self._preparation_context = context
                self._set_command_state_gate(COMMAND_GATE_WAIT_FULL_STATE, retry_s=retry_s, now=now)
                event = record(f"COMMAND_ACTIVE_LIMIT_{wait_reason}_WAIT", forced=False)
                self._mark_command_state_waiting(batch, event, ())
                self.state.add_limiter(f"DYNAMIC_ACTIVE_LIMIT_READBACK_{wait_reason}")
                self._mark_unresolved_write()
                return tuple()
            self._preparation_context = context
            if not static_matches or (self._preparation_last_active_mode is not None
                    and self._preparation_last_active_mode != batch.ac_mode):
                self._preparation_pending = True
            if self._preparation_pending and self._preparation_barrier is None:
                with self.state.lock:
                    records = (self.state.command_last_dispatch_record,
                               self.state.command_last_accepted_dispatch)
                attempts = [r.finished_monotonic_ns / 1e9 for rec in records if rec is not None
                            for r in rec.receipts if r.attempted]
                self._preparation_barrier = max(attempts, default=None)
            if self._preparation_pending and local_completed is not None and (
                    self._preparation_barrier is None or local_completed > self._preparation_barrier):
                self._preparation_barrier = local_completed
                self._preparation_neutral_first = None
                self._preparation_neutral_last = None
                self._preparation_receipt_context = None
            report = worker.latest_snapshot() if worker is not None else None
            http_started = http_finished = None
            if (report is not None
                    and report.successful_data_config_generation == http_generation):
                http_started = report.last_success_request_started_monotonic
                http_finished = report.last_success_monotonic
            with self.state.lock:
                neutral = self.state.qualified_neutral_preparation_evidence(cfg, max_age, tolerance,
                                                                            now_monotonic=mono)
            decision = next_preparation_step(batch, unresolved=self.state.has_unresolved_write,
                flash_protected=flash_active, static_matches=static_matches,
                neutral_required=self._preparation_pending, neutral=neutral,
                barrier=self._preparation_barrier, now=mono,
                http_started=http_started, http_finished=http_finished)

            def wait_preparation(event="COMMAND_STATE_WAITING"):
                self._set_command_state_gate(COMMAND_GATE_WAIT_FULL_STATE, retry_s=retry_s, now=now)
                event = record(event, forced=False)
                self._mark_command_state_waiting(batch, event, tuple(published))
                self._mark_unresolved_write()
                return tuple(published)

            # A qualified nonzero retry is never a preparation authority.
            # Even if the transition gate changes after the earlier snapshot,
            # leave any new preparation to the ordinary current decision.
            if strict_active_retry and (self._preparation_pending or not decision.active_candidate):
                return tuple()
            if (transport_context is None or transport_context[3] != cfg
                    or not self._config_control_allowed() or self._late_effect_guard_active
                    or str(cfg.get("MANUAL_MODE", "AUTO")) == "STOP_HOLD"):
                return wait_preparation()
            if self._preparation_pending and local_pending:
                # An earlier active command can still be queued even though
                # telemetry currently reports 0/0. Request ordered reductions
                # once per existing preparation retry window; do not send a
                # mode change or a new active limit until local drain AND new
                # qualified observations. Never replay a superseded target.
                self._preparation_neutral_first = None
                self._preparation_neutral_last = None
                self._preparation_receipt_context = None
                old_active = [r for r in local_pending if r.field in {"input_limit", "output_limit"}
                    and type(r.value) is int and r.value > 0]
                # Already queued reductions AFTER the old active packet must
                # not be duplicated on each new intent or retry interval.
                last_attempt = self._preparation_last_attempt
                if (old_active and not self._pending_reductions_cover_active(local_pending)
                        and (last_attempt is None or mono - last_attempt >= retry_s)):
                    self._preparation_last_attempt = mono
                    self._preparation_last_kind = "ZERO"
                    self._preparation_mode_sent = None
                    send("input_limit", 0, forced=True)
                    send("output_limit", 0, forced=True)
                result = wait_preparation("COMMAND_PREPARATION_NEUTRALIZATION_SENT" if published else "COMMAND_STATE_WAITING")
                with self.state.lock:
                    if not self.state.has_unresolved_write:
                        self.state.command_effect_reason = (
                            "Richtungs-/Neutralitätswechsel wartet auf lokal ausstehende MQTT-Kommandos; "
                            "anschließend neue qualifizierte Neutralitätsbeobachtung erforderlich.")
                return result
            if self._preparation_pending:
                if decision.step in {"SET_AC_MODE_ONLY", "ACTIVE_CANDIDATE", "OBSERVE_STATIC"}:
                    stamps = neutral.receipt_times
                    if self._preparation_receipt_context != neutral.receipt_context:
                        self._preparation_neutral_first = None
                        self._preparation_neutral_last = None
                        self._preparation_receipt_context = neutral.receipt_context
                    if self._preparation_neutral_first is None:
                        self._preparation_neutral_first = stamps
                    last = self._preparation_neutral_last
                    if last is None or all(a > b for a, b in zip(stamps, last)):
                        self._preparation_neutral_last = stamps
                    # First establish a neutral observation window; after an
                    # accepted mode-only step require a NEW complete report.
                    stable = (self._preparation_mode_sent == batch.ac_mode
                              or (self._preparation_neutral_last is not None
                                  and all(a - b >= 6.0 for a, b in zip(
                                      self._preparation_neutral_last, self._preparation_neutral_first))))
                    if not stable:
                        return wait_preparation()
                else:
                    self._preparation_neutral_first = None
                    self._preparation_neutral_last = None
                    self._preparation_receipt_context = None
                    # A lost/conflicting physical neutral observation breaks
                    # continuity, including after a mode-only operation.
                    if neutral is None:
                        self._preparation_mode_sent = None
            last_attempt = self._preparation_last_attempt
            can_attempt = last_attempt is None or mono - last_attempt >= retry_s
            if decision.step == "NEUTRALIZE_OR_OBSERVE":
                # If current qualified neutral evidence exists but predates a
                # relevant operation, await the next report, not another zero.
                if neutral is not None or not can_attempt:
                    return wait_preparation()
                self._preparation_last_attempt = mono
                self._preparation_last_kind = "ZERO"
                self._preparation_mode_sent = None
                send("input_limit", 0, forced=True)
                send("output_limit", 0, forced=True)
                return wait_preparation("COMMAND_PREPARATION_NEUTRALIZATION_SENT" if published else "COMMAND_STATE_WAITING")
            # Observe SmartMode and the preparation window concurrently.
            # Inhibit both static and active writes until independently stable.
            # Retain the separate zero reduction above.
            if self._direct_http() and self._smart_attempt_pending:
                return wait_preparation()
            if decision.step == "SET_AC_MODE_ONLY":
                # A confirmed neutral state permits this next step, not an
                # active limit. A new complete post-mode observation is needed.
                if self._preparation_last_kind == "MODE" and not can_attempt:
                    return wait_preparation()
                if (self.state.qualified_neutral_preparation_evidence(cfg, max_age, tolerance) != neutral
                        or self.mqtt.command_context() != transport_context
                        or not self._config_control_allowed() or self.state.has_unresolved_write):
                    return wait_preparation()
                self._preparation_last_attempt = mono
                self._preparation_last_kind = "MODE"
                self._preparation_mode_sent = None
                if send("ac_mode", batch.ac_mode, forced=True):
                    self._preparation_mode_sent = batch.ac_mode
                return wait_preparation("COMMAND_PREPARATION_MODE_SENT" if published else "COMMAND_STATE_WAITING")
            if not decision.active_candidate:
                return wait_preparation()
            # Recheck static prerequisites immediately before the single active
            # operation. The bridge also rechecks actual transport/config context.
            fresh = self._command_state_snapshot(cfg)
            if (not self._command_static_invariants_match(fresh, batch)
                    or self.mqtt.command_context() != transport_context
                    or not self._config_control_allowed()
                    or self.state.has_unresolved_write or self._late_effect_guard_active):
                return wait_preparation()
            if self._preparation_pending:
                current_neutral = self.state.qualified_neutral_preparation_evidence(cfg, max_age, tolerance)
                if current_neutral != neutral:
                    return wait_preparation()
            self._preparation_pending = False
            self._preparation_barrier = None
            self._preparation_neutral_first = None
            self._preparation_neutral_last = None
            self._preparation_receipt_context = None
            self._preparation_mode_sent = None
            self._preparation_last_attempt = None
            self._preparation_last_kind = None
            self._command_state_verification_signature = ""
            self._command_state_verification_monotonic = None
            self._set_command_state_gate(COMMAND_GATE_READY, now=now)
            if self._command_state_matches_batch(fresh, batch) and not force:
                record("COMMAND_BATCH_DEDUPED", forced=False)
                return tuple()
            # One recovery per qualified change. Historical counts never set a lifetime limit.
            # Healthy normal nonzero-register updates are not throttled here.
            budget = self._http_zero_recovery_attempts.get(batch.intent)
            if strict_active_retry and (budget is None or (self.state.instance_owner_active
                    and self._http_zero_budget_anchor is None)):
                return tuple()  # no unreserved/nonpersistent nonzero retry
            recovery_attempt = (budget is not None or self._http_zero_budget_fault) and (publish_kind == "resync" or (
                fresh.get("complete") and fresh.get("input_limit_w") == 0
                and fresh.get("output_limit_w") == 0))
            preflight = None
            if recovery_attempt:
                if self._recovery_waiting_for_change(batch.intent):
                    self._explain_recovery_wait(batch.intent)
                    return tuple()  # preserve previous actual dispatch/desired identity
                count, last = budget
                interval = max(10, int(cfg.get("COMMAND_EFFECT_TIMEOUT_SECONDS", 90) or 90),
                               int(cfg.get("COMMAND_EFFECT_FORCE_RESEND_SECONDS", 120) or 120),
                               int(cfg.get("COMMAND_RESYNC_COOLDOWN_SECONDS", 120) or 120))
                if last is not None and time.monotonic() - last < interval:
                    return tuple()
                if self._http_zero_budget_anchor is not None:
                    # Snapshot the decision's evidence identity, not its age
                    # counter, before the bridge can perform either fsync.
                    core_keys = ("smart_mode", "ac_mode", "input_limit_w", "output_limit_w", "grid_off_mode")
                    core_before = tuple(fresh.get(k) for k in core_keys)
                    zero_before = fresh.get("input_limit_w") == fresh.get("output_limit_w") == 0
                    def observation_token():
                        with self.state.lock:
                            st = self.state
                            return (st.battery_soc, st.last_soc_update_epoch, st._soc_received_monotonic,
                                    st.current_mode, st.loop_counter, dict(st._ac_raw_observations),
                                    dict(st._power_received_monotonic), dict(st._command_property_owners))
                    token = observation_token()
                    neutral_before = (self.state.qualified_neutral_preparation_evidence(cfg, max_age, tolerance)
                                      if zero_before else None)
                    def current_evidence_allows():
                        current = self._command_state_snapshot(cfg)
                        return bool(self._config_control_allowed() and self.soc_is_fresh(cfg)
                            and self._command_static_invariants_match(current, batch)
                            and tuple(current.get(k) for k in core_keys) == core_before
                            and (not zero_before or (neutral_before is not None and
                                self.state.qualified_neutral_preparation_evidence(cfg, max_age, tolerance) == neutral_before))
                            and self._clamp_signed_target_to_device_limits(batch.signed_target_w, cfg) == batch.signed_target_w
                            and observation_token() == token)
                    def preflight():
                        if not current_evidence_allows():
                            return False
                        if not self._reserve_http_zero_budget(batch.intent, cfg):
                            return False
                        # Rare durable reservation can delay dispatch. Reject
                        # changed/stale evidence, even if the new value might
                        # still allow a new decision next cycle. The bridge
                        # also revalidates transport generation and fence.
                        return current_evidence_allows()
            if active_retry_check is not None:
                # The durable write marker or budget reservation can delay
                # dispatch. Reuse the bridge's final preflight; it must not
                # turn an expired retry into a forced write.
                budget_preflight = preflight
                def preflight():
                    if not active_retry_check(batch):
                        return False
                    if budget_preflight is None:
                        return True
                    # Only this invocation owns the persisted transition.
                    return budget_preflight() and active_retry_check(batch, budget_reserved=True)
            if batch.intent == INTENT_CHARGE:
                send("input_limit", batch.input_limit_w, forced=force, attempt_preflight=preflight)
            else:
                send("output_limit", batch.output_limit_w, forced=force, attempt_preflight=preflight)
            if recovery_attempt and receipts and receipts[-1].attempted:
                self._recovery_ready.discard(batch.intent)
                self._http_zero_recovery_attempts[batch.intent] = (
                    count + 1, receipts[-1].finished_monotonic_ns / 1e9)
            record("COMMAND_LIMIT_UPDATED" if published else "COMMAND_BATCH_DEDUPED", forced=force)
            return tuple(published)

        # Once smartMode is protected, one full state is allowed per real retry
        # window until all four properties are freshly consistent.
        need_full_state = bool(force or publish_kind == "resync" or intent_changed or not complete or not static_matches)
        if need_full_state:
            phase = COMMAND_GATE_WAIT_FULL_STATE
            can_retry = self._gate_retry_allowed(phase, batch.intent, retry_s=retry_s, now=now)
            if not can_retry:
                self._set_command_state_gate(phase, retry_s=retry_s, now=now)
                self._record_desired_command_batch(batch, tuple(), forced=False, publish_event="COMMAND_STATE_WAITING")
                self._mark_command_state_waiting(batch, "COMMAND_STATE_WAITING", tuple())
                return tuple()
            event = "FULL_STATE_RESYNC_SENT" if publish_kind == "resync" else "FULL_STATE_COMMAND_SENT"
            result = publish_full_state(include_smart=False, event=event)
            self._set_command_state_gate(phase, retry_s=retry_s, now=now)
            self._mark_unresolved_write()
            return result

        # READY: same direction and confirmed static invariants. Only the active
        # volatile limit may change at high frequency.
        self._command_state_verification_signature = ""
        self._command_state_verification_monotonic = None
        self._set_command_state_gate(COMMAND_GATE_READY, now=now)
        if state_matches:
            self._record_desired_command_batch(batch, tuple(), forced=False, publish_event="COMMAND_BATCH_DEDUPED")
            return tuple()
        if batch.intent == INTENT_CHARGE:
            send("input_limit", batch.input_limit_w, forced=False)
        else:
            send("output_limit", batch.output_limit_w, forced=False)
        event = "COMMAND_LIMIT_UPDATED" if published else "COMMAND_BATCH_DEDUPED"
        record(event, forced=False)
        return tuple(published)

    def _new_command_batch(
        self,
        signed_target_w: int,
        *,
        reason: str,
        explicit_neutralize: bool = False,
        ac_mode: Optional[str] = None,
        safety_relevant: bool = False,
    ) -> DesiredCommandBatch:
        signed_target_w = int(signed_target_w or 0)
        if signed_target_w != 0:
            signed_target_w = self._clamp_signed_target_to_device_limits(
                signed_target_w,
                self.config_manager.get() if self.config_manager is not None else {},
            )
            if signed_target_w == 0:
                explicit_neutralize = safety_relevant = True
                reason = "ACTIVE_LIMIT_ZERO:" + str(reason or "ACTIVE_SIGNED_TARGET")
        intent = intent_for_signed_target(signed_target_w, explicit_neutralize=explicit_neutralize)
        if intent == INTENT_CHARGE:
            resolved_mode = "Input mode"
            input_limit = signed_target_w
            output_limit = 0
        elif intent == INTENT_DISCHARGE:
            resolved_mode = "Output mode"
            input_limit = 0
            output_limit = abs(signed_target_w)
        else:
            resolved_mode = ac_mode or self._last_non_neutral_ac_mode or "Output mode"
            input_limit = 0
            output_limit = 0
        resolved_reason = str(reason or "COMMAND_TARGET")
        previous = self._desired_command_batch
        same_desired_state = bool(
            previous is not None
            and previous.intent == intent
            and previous.smart_mode == 1
            and previous.ac_mode == resolved_mode
            and previous.input_limit_w == int(input_limit)
            and previous.output_limit_w == int(output_limit)
            and previous.signed_target_w == signed_target_w
            and previous.reason == resolved_reason
            and previous.safety_relevant == bool(safety_relevant)
        )
        if same_desired_state:
            sequence_id = previous.sequence_id
        else:
            self._command_sequence_id += 1
            sequence_id = self._command_sequence_id
        return DesiredCommandBatch(
            sequence_id=sequence_id,
            intent=intent,
            smart_mode=1,
            ac_mode=resolved_mode,
            input_limit_w=int(input_limit),
            output_limit_w=int(output_limit),
            signed_target_w=signed_target_w,
            reason=resolved_reason,
            safety_relevant=bool(safety_relevant),
            created_epoch=time.time(),
        )

    def _observe_recovery_change(self, cfg):
        """Recognize loss and subsequent restoration, never grant from a timer or changed watts."""
        st = self.state
        if st.has_unresolved_write or self._late_effect_guard_active or not self._config_control_allowed():
            return
        snap = self._command_state_snapshot(cfg)
        if not snap.get("complete") or not self.soc_is_fresh(cfg):
            return
        binding = self._unresolved_binding_digest(self._unresolved_write_binding(cfg))
        for intent in tuple(self._http_zero_recovery_attempts):
            if self._http_zero_budget_bindings.get(intent) != binding:
                continue
            charge = intent == INTENT_CHARGE
            prop = "chargeMaxLimit" if charge else "inverseMaxPower"
            cap = snap.get("charge_max_limit_w" if charge else "inverse_max_power_w")
            fresh = snap.get("selected_observations", {}).get(prop, {}).get("qualification") == "CURRENT"
            if snap.get("smart_mode") == 0 or (fresh and cap == 0):
                self._recovery_ready.discard(intent)
                self._recovery_block_seen[intent] = ("SMART" if snap.get("smart_mode") == 0 else "CAP", binding)
                continue
            prior = self._recovery_block_seen.get(intent)
            if not prior or prior[1] != binding or not snap.get("flash_protection_active"):
                continue
            if prior[0] == "CAP" and not (fresh and cap and cap > 0):
                continue
            if self._direct_http() and (self._smart_attempt_pending or st.http_report_issue):
                continue
            if st.qualified_neutral_receipt_group(cfg, 15, 0) is not None:
                self._recovery_ready.add(intent)
                self._recovery_block_seen.pop(intent, None)

    def _initialize_http_zero_budget(self):
        self._ensure_command_lifecycle_attrs()
        if not self.state.instance_owner_active:
            return
        try:
            self._http_zero_budget_anchor = HttpZeroRecoveryBudget(self.state.instance_owner_lock_path)
            entries = self._http_zero_budget_anchor.load()
            # Never restore monotonic timestamps or old command intent. A
            # conservative new-session cooldown applies to consumed slots.
            self._http_zero_recovery_attempts = {k: (v["count"], time.monotonic())
                                                   for k, v in entries.items()}
            self._http_zero_budget_bindings = {k: v["binding_sha256"] for k, v in entries.items()}
        except Exception as exc:
            self._http_zero_budget_load_failed = self._http_zero_budget_fault = True
            self.log(f"[RECOVERY_HISTORY] Historie nicht verfügbar: {type(exc).__name__}")

    def _flush_http_zero_budget(self, *, force=False):
        # Called by the owner outside State.lock and worker admission locks.
        # Only episode transitions/reservations, not healthy cyclic writes.
        self._ensure_command_lifecycle_attrs()
        anchor = self._http_zero_budget_anchor
        if anchor is None or self._http_zero_budget_load_failed:
            return not self._http_zero_budget_fault
        if not self._http_zero_budget_dirty:
            return not self._http_zero_budget_fault
        retry = self._http_zero_budget_retry_after
        if not force and retry is not None and time.monotonic() < retry:
            return False
        resets = self._http_zero_budget_resets.copy()
        entries = {k: {"count": v[0], "binding_sha256": self._http_zero_budget_bindings.get(k)}
                   for k, v in self._http_zero_recovery_attempts.items() if k not in resets}
        try:
            anchor.save(entries)
        except Exception as exc:
            self._http_zero_budget_fault = True
            self._http_zero_budget_retry_after = time.monotonic() + 5.0
            self.log(f"[RECOVERY_HISTORY] Persistenz fehlgeschlagen: {type(exc).__name__}")
            return False
        for k in resets:
            self._recovery_ready.discard(k)
            self._recovery_block_seen.pop(k, None)
            self._http_zero_recovery_attempts.pop(k, None)
            self._http_zero_budget_bindings.pop(k, None)
            self._http_zero_recovery_notified.discard(k)
        self._http_zero_budget_resets.clear()
        self._http_zero_budget_dirty = self._http_zero_budget_fault = False
        self._http_zero_budget_retry_after = None
        return True

    def _reserve_http_zero_budget(self, intent, cfg):
        if self._recovery_waiting_for_change(intent):
            return False
        count, _ = self._http_zero_recovery_attempts[intent]
        # A slot is a reservation, not a claim that the packet was sent. Do not
        # refund an ambiguous fsync/context-change/crash window. No such slot
        # is taken for dedupe/backpressure before the bridge preflight.
        binding = self._unresolved_binding_digest(self._unresolved_write_binding(cfg))
        if self._http_zero_budget_bindings.get(intent) != binding:
            self._http_zero_budget_bindings[intent] = None
        self._http_zero_budget_resets.discard(intent)
        self._recovery_ready.discard(intent)
        self._http_zero_recovery_attempts[intent] = (count + 1, time.monotonic())
        self._http_zero_budget_dirty = True
        if not self._flush_http_zero_budget():
            self._explain_recovery_wait(intent)
            return False
        return True

    def _recovery_waiting_for_change(self, intent: str) -> bool:
        # A first qualified mismatch is fresh evidence. After a reservation
        # only a new observed change or explicit reset can start another retry.
        entry = self._http_zero_recovery_attempts.get(intent)
        return self._http_zero_budget_fault or (entry is not None and entry[1] is not None
                                               and intent not in self._recovery_ready)

    def _http_zero_recovery_block_reason(self):
        return ("HTTP_ZERO_RECOVERY_HISTORY_UNAVAILABLE" if self._http_zero_budget_fault
                else "COMMAND_RECOVERY_WAIT_CHANGE")

    def _explain_recovery_wait(self, intent: str) -> None:
        # Diagnostic only. Do not invent a write incident or retire a packet.
        # In particular, keep the already admitted Safety-0-W path available.
        text = (("Lokale Versuchshistorie nicht lesbar. " if self._http_zero_budget_fault else
                 "Die Ursache hat sich noch nicht nachweislich geändert. ") +
                "Anlage vor Ort prüfen. In STOP/HOLD lassen sich die lokalen Sperren in den Settings zurücksetzen.")
        with self.state.lock:
            if intent not in self._http_zero_recovery_notified:
                self._http_zero_recovery_notified.add(intent)
                self.state.command_resync_suppressed_count += 1
                self.state.command_resync_suppressed_last_time = datetime.now().strftime("%H:%M:%S")
            self._http_zero_budget_blocked_intent = intent
            self.state.command_resync_suppressed_reason = self._http_zero_recovery_block_reason()
            if self.state.command_not_effective_active:
                if text not in self.state.command_not_effective_reason:
                    self.state.command_not_effective_reason += " " + text
                self.state.command_effect_reason = self.state.command_not_effective_reason
            self.state.add_limiter(self._http_zero_recovery_block_reason())

    @staticmethod
    def _live_recovery_request(request) -> bool:
        return bool(request is not None and (
            request[1] in {"RESYNC_AFTER_RECONNECT", "RESYNC_AFTER_LONG_STALE"}
            or request[1].startswith("RESYNC_AFTER_CONFIRMED_MISMATCH_")))

    def _active_resync_eligible(self, intent: str, cfg: Dict[str, Any],
                                batch: Optional[DesiredCommandBatch] = None,
                                *, request=None, budget_reserved=False) -> bool:
        if request is None:
            request = self._active_resync_in_cycle
        if request is None or not isinstance(self.mqtt, MqttBridge):
            return False
        wanted, _, context, worker, generation, cycle = request
        with self.state.lock:
            valid_cycle = (self.state.loop_counter == cycle + 1 and not self.state.has_unresolved_write
                           and self.state.mqtt_connected and not self.state.mqtt_local_transport_unavailable)
        eligible = bool(valid_cycle and intent == wanted and intent in {INTENT_CHARGE, INTENT_DISCHARGE}
                    and self._config_control_allowed() and not self._preparation_pending
                    and not self._late_effect_guard_active and self.soc_is_fresh(cfg)
                    and self.mqtt.command_context() == context and context[3] == cfg
                    and worker is self.zendure_api_worker
                    and (worker is None or generation == worker.config_generation))
        if eligible and (self._http_zero_budget_fault or (not budget_reserved
                and self._recovery_waiting_for_change(intent))):
            return False
        if eligible and request[1] == "RESYNC_AFTER_HTTP_NONZERO_READBACK":
            return bool(batch is not None and batch.signed_target_w == self._current_signed_target()
                        and batch.reason == ("MANUAL_FIXED_CHARGE" if intent == INTENT_CHARGE
                                             else "MANUAL_FIXED_DISCHARGE")
                        and self._evaluate_current_http_effect(cfg, batch.signed_target_w, intent,
                            time.time(), retry_check=True, retry_reason=request[1],
                            budget_reserved=budget_reserved))
        if eligible and request[1] == "RESYNC_AFTER_HTTP_ZERO_READBACK":
            # Never force an old retry if a newer report now matches, the
            # report expired, or its event/transport context was superseded.
            return self._evaluate_current_http_effect(cfg, self._current_signed_target(),
                                                      intent, time.time(), retry_check=True)
        if eligible and self._live_recovery_request(request):
            # Monitor admission is not a lease on live evidence. Recompute
            # monotonic group freshness in the current controller cycle; a
            # connected broker or the previous cycle's OK flag is insufficient.
            self.state.update_zendure_mqtt_status(cfg)
            with self.state.lock:
                live = (self.state.zendure_mqtt_overall_status == "ZENDURE_MQTT_OK"
                        and self.state.zendure_mqtt_live_confirmed)
            observation = self._command_power_observation(time.time(), cfg)
            if not live or not observation["valid"]:
                return False
            # If fresh state and independent physical tracking already agree,
            # do not bypass normal dedupe merely because recovery was queued.
            if (batch is not None and observation["source"] == "independent_observation"
                    and observation["confidence"] in {"HIGH", "MEDIUM"}
                    and observation["signed"] is not None
                    and self._command_state_matches_batch(self._command_state_snapshot(cfg), batch)):
                tolerance = max(10, int(cfg.get("COMMAND_EFFECT_TOLERANCE_W", 80) or 80),
                                int(round(abs(batch.signed_target_w) * max(0.0, float(
                                    cfg.get("COMMAND_EFFECT_TOLERANCE_PERCENT", 10) or 0.0)) / 100.0)))
                if abs(observation["signed"] - batch.signed_target_w) <= tolerance:
                    return False
        return eligible

    def _publish_signed_target(
        self,
        signed_target_w: int,
        *,
        force_zero: bool = False,
        force: bool = False,
        reason: str = "",
        require_active_resync: bool = False,
    ) -> int:
        signed_target_w = int(signed_target_w or 0)
        coupled = getattr(self.mqtt, "evcc", None) is not None
        if coupled and self._external_veto(self.config_manager.get()):
            self.state.add_limiter("EXTERNAL_EVCC_OVERRIDE")
            if not signed_target_w and force_zero:
                self._publish_neutralization(reason or "EVCC_SAFETY_ZERO", force=force)
            return 0
        if signed_target_w and (coupled or getattr(self, "_evcc_opt_out_ramp", False)):
            now = time.monotonic()
            if getattr(self, "_evcc_ramp_start", None) is None:
                self._evcc_ramp_start = now
            elapsed = max(0, now - self._evcc_ramp_start)
            bound = 400 + int(elapsed // 5) * 400
            signed_target_w = max(-bound, min(bound, signed_target_w))
            if bound >= 2400:
                self._evcc_opt_out_ramp = False
        originally_active = signed_target_w != 0
        if originally_active:
            current_cfg = self.config_manager.get() if self.config_manager is not None else {}
            original_target = signed_target_w
            signed_target_w = self._clamp_signed_target_to_device_limits(signed_target_w, current_cfg)
            if require_active_resync and signed_target_w != original_target:
                # The narrow continuation cannot reissue an older larger
                # setpoint or turn a changed cap into a new active request.
                signed_target_w = 0
            if signed_target_w == 0:
                force_zero = True  # Safety 0/0, not an idle/no-write outcome.
                reason = "ACTIVE_LIMIT_ZERO:" + str(reason or "ACTIVE_SIGNED_TARGET")
        requested_intent = intent_for_signed_target(
            signed_target_w,
            explicit_neutralize=(signed_target_w == 0),
        )
        resolved_reason = reason or ("ACTIVE_SIGNED_TARGET" if signed_target_w else "NEUTRAL_TARGET")
        if self._late_effect_guard_blocks(requested_intent, signed_target_w, resolved_reason):
            return 0
        with self.state.lock:
            mqtt_status = self.state.zendure_mqtt_overall_status
            live_confirmed = bool(self.state.zendure_mqtt_live_confirmed)
        self._mark_active_command_mqtt_uncertain(signed_target_w, mqtt_status, live_confirmed)
        explicit_neutralize = signed_target_w == 0 and (force_zero or force)
        previous = self._desired_command_batch
        same_neutral_episode = bool(
            explicit_neutralize
            and previous is not None
            and previous.intent == INTENT_NEUTRALIZE
            and previous.input_limit_w == 0
            and previous.output_limit_w == 0
        )
        batch = self._new_command_batch(
            signed_target_w,
            reason=resolved_reason,
            explicit_neutralize=explicit_neutralize,
            safety_relevant=explicit_neutralize,
        )
        if batch.intent != INTENT_IDLE:
            current_cfg = self.config_manager.get() if self.config_manager is not None else {}
            request = self._active_resync_in_cycle
            retry = self._active_resync_eligible(batch.intent, current_cfg, batch)
            # Consume on the first current decision, including neutralization
            # or changed intent. Never carry the previous request to a second
            # decision or to a later cycle.
            self._active_resync_in_cycle = None
            if require_active_resync and batch.intent in {INTENT_CHARGE, INTENT_DISCHARGE} and not retry:
                # A revalidation race cannot fall through to an ordinary
                # active publish. Do not replace the original desired event.
                return self._current_signed_target() if not self.state.has_unresolved_write else 0
            publish_kind = ("resync" if retry else
                            "neutralization" if batch.intent == INTENT_NEUTRALIZE else "normal")
            retry_check_args = {}
            if retry and (self._live_recovery_request(request)
                          or request[1] == "RESYNC_AFTER_HTTP_NONZERO_READBACK"):
                def current_retry_allows(current_batch, *, budget_reserved=False):
                    return bool(self._active_resync_eligible(
                        current_batch.intent, current_cfg, current_batch, request=request,
                        budget_reserved=budget_reserved)
                        and self._command_static_invariants_match(
                            self._command_state_snapshot(current_cfg), current_batch)
                        and self._clamp_signed_target_to_device_limits(
                            current_batch.signed_target_w, current_cfg) == current_batch.signed_target_w)
                retry_check_args["active_retry_check"] = current_retry_allows
                if request[1] == "RESYNC_AFTER_HTTP_NONZERO_READBACK":
                    retry_check_args["strict_active_retry"] = True
            fields = self._publish_command_batch(
                batch,
                force=(retry or force or (force_zero and not same_neutral_episode)),
                publish_kind=publish_kind,
                **retry_check_args,
            )
            if retry:
                with self.state.lock:
                    rec = self.state.command_last_dispatch_record
                    executed = bool(fields and not self.state.has_unresolved_write and rec is not None
                                    and rec.active_limit_accepted and rec.publish_kind == "resync")
                if executed:
                    self._record_successful_resync(rec.desired.signed_target_w, request[1])
            with self.state.lock:
                if self.state.has_unresolved_write:
                    return 0
            # This remains the recorded desired target, not a local send or
            # effect receipt. A final cap revalidation may have reduced it.
            if self._desired_command_batch is not None:
                return int(self._desired_command_batch.signed_target_w)
        return int(batch.signed_target_w)

    def _publish_neutralization(
        self,
        reason: str,
        *,
        ac_mode: Optional[str] = None,
        force: Optional[bool] = None,
    ) -> None:
        self._queued_active_resync = None
        self._active_resync_in_cycle = None
        if self._late_effect_guard_blocks(INTENT_NEUTRALIZE, 0, reason):
            self._startup_deadband_neutralized = True
            return
        previous = self._desired_command_batch
        new_episode = not (
            previous is not None
            and previous.intent == INTENT_NEUTRALIZE
            and previous.input_limit_w == 0
            and previous.output_limit_w == 0
            and previous.ac_mode == (ac_mode or self._last_non_neutral_ac_mode or "Output mode")
        )
        batch = self._new_command_batch(
            0,
            reason=reason,
            explicit_neutralize=True,
            ac_mode=ac_mode,
            safety_relevant=True,
        )
        self._publish_command_batch(
            batch,
            force=(new_episode if force is None else bool(force)),
            publish_kind="neutralization",
        )
        # Any explicit safety neutralisation also satisfies the restart-only
        # deadband guard; do not send a second physical zero batch in the same
        # transition cycle.
        self._startup_deadband_neutralized = True

    def _force_resend_signed_target(self, signed_target_w: int, reason: str) -> bool:
        signed_target_w = int(signed_target_w or 0)
        with self.state.lock:
            unresolved = self.state.has_unresolved_write
        if unresolved:
            self._recover_unresolved_write(self.config_manager.get() if self.config_manager is not None else {})
            return False
        desired = self._desired_command_batch
        if isinstance(self.mqtt, MqttBridge) and signed_target_w != 0:
            # A monitor may not construct a new active intent from a historical
            # target or advance a preparation outside the normal control path.
            if (desired is None or desired.signed_target_w != signed_target_w
                    or self._preparation_pending or self._late_effect_guard_active):
                with self.state.lock:
                    self.state.command_resync_suppressed_count += 1
                    self.state.command_resync_suppressed_last_time = datetime.now().strftime("%H:%M:%S")
                    self.state.command_resync_suppressed_reason = "RESYNC_REQUIRES_CURRENT_PREPARED_INTENT"
                return False
            cfg = self.config_manager.get() if self.config_manager is not None else {}
            context = self.mqtt.command_context()
            if (context[3] != cfg or not self._config_control_allowed()
                    or self.mqtt.observe_local_command_transport()):
                return False
            if self._clamp_signed_target_to_device_limits(signed_target_w, cfg) == 0:
                # A known zero cap is safety neutralization, never an active
                # retry. Build an explicit zero batch, not an old active one.
                self._queued_active_resync = None
                zero = self._new_command_batch(0, reason="ACTIVE_LIMIT_ZERO:RESYNC_REVALIDATED",
                                               explicit_neutralize=True, safety_relevant=True)
                self._publish_command_batch(zero, force=True, publish_kind="neutralization")
                return False
            if self._recovery_waiting_for_change(desired.intent):
                self._explain_recovery_wait(desired.intent)
                return False
            worker = self.zendure_api_worker
            with self.state.lock:
                cycle = self.state.loop_counter
            self._queued_active_resync = (desired.intent, str(reason or "COMMAND_RESYNC"),
                                          context, worker, worker.config_generation if worker else None, cycle)
            return False  # request only; no active write in the monitor
        if desired is None or desired.signed_target_w != signed_target_w:
            if signed_target_w == 0:
                desired = self._new_command_batch(
                    0,
                    reason="RECOVERY_NEUTRALIZATION",
                    explicit_neutralize=True,
                    ac_mode=self._last_non_neutral_ac_mode,
                    safety_relevant=True,
                )
            else:
                desired = self._new_command_batch(signed_target_w, reason="RECOVERY_ACTIVE_TARGET")
        fields = self._publish_command_batch(desired, force=True, publish_kind="resync")
        with self.state.lock:
            if self.state.has_unresolved_write:
                return False
            if isinstance(self.mqtt, MqttBridge):
                rec = self.state.command_last_dispatch_record
                if not fields or rec is None or (desired.intent in {INTENT_CHARGE, INTENT_DISCHARGE}
                        and not rec.active_limit_accepted) or (desired.intent == INTENT_NEUTRALIZE
                        and not {"input_limit", "output_limit"}.issubset(rec.accepted_fields)):
                    return False  # preparation is not an active resync
        self._record_successful_resync(signed_target_w, reason)
        return True

    def _record_successful_resync(self, signed_target_w: int, reason: str) -> None:
        now_text = datetime.now().strftime("%H:%M:%S")
        with self.state.lock:
            self.state.command_resync_count += 1
            self.state.command_resync_last_time = now_text
            self.state.command_resync_reason = str(reason or "COMMAND_RESYNC")
            # Resync sent is not recovery confirmed.  Keep an existing mismatch
            # open until physical telemetry proves the desired state.
            self.state.command_lifecycle_state = "RECOVERY_VERIFYING"
            self.state.command_effect_category = "COMMAND_RECOVERY_VERIFYING"
            self.state.command_effect_reason = (
                "Aktueller Leistungsauftrag erneut lokal publiziert; physische Wirkung wird weiter geprüft."
                if isinstance(self.mqtt, MqttBridge) and signed_target_w != 0 else
                "Kommandoabgleich ausgeführt; physische Wirkung wird weiter geprüft."
            )
        self.state.add_event(f"Zendure Command-Resync ausgeführt: {signed_target_w} W ({reason})")
        self.log(f"[COMMAND_RESYNC] target={signed_target_w}W reason={reason}")

    def _current_signed_target(self) -> int:
        with self.state.lock:
            if self.state.last_input_power > 0 and self.state.last_output_power <= 0:
                return int(self.state.last_input_power)
            if self.state.last_output_power > 0 and self.state.last_input_power <= 0:
                return -int(self.state.last_output_power)
        return 0

    def _hard_mqtt_loss_status(self, status: str) -> bool:
        status = str(status or "").upper()
        return status in {
            "ZENDURE_MQTT_NO_LIVE",
            "ZENDURE_MQTT_RETAINED_ONLY",
            "ZENDURE_MQTT_AFTER_BROKER_RESTART_NO_LIVE_UPDATES",
            "ZENDURE_MQTT_UNKNOWN",
        }

    def _clear_command_not_effective_locked(self) -> None:
        self.state.command_not_effective_active = False
        self.state.command_not_effective_since_epoch = None
        self.state.command_not_effective_since_time = "-"
        self.state.command_not_effective_duration_s = 0
        self.state.command_not_effective_reason = ""
        if "COMMAND_NOT_EFFECTIVE" in self.state.active_limiters:
            self.state.active_limiters = [x for x in self.state.active_limiters if x != "COMMAND_NOT_EFFECTIVE"]
            self.state.last_limit_reason = ", ".join(self.state.active_limiters) if self.state.active_limiters else "none"

    def _set_command_effect_state(self, category: str, reason: str, lifecycle: Optional[str] = None) -> None:
        with self.state.lock:
            self.state.command_effect_category = str(category or "")
            self.state.command_effect_reason = str(reason or "")
            if lifecycle:
                self.state.command_lifecycle_state = str(lifecycle)

    def _resync_permitted(self, target: int, reason: str, cfg: Dict[str, Any], *, confirmed_mismatch: bool = False) -> bool:
        """Deduplicate only redundant resyncs, never required recovery."""
        self._ensure_command_lifecycle_attrs()
        now = time.time()
        cooldown_s = max(0, int(cfg.get("COMMAND_RESYNC_COOLDOWN_SECONDS", 120) or 0))
        desired_signature = self._desired_command_batch.signature if self._desired_command_batch is not None else str(int(target))
        signature = f"{desired_signature}|{reason}"
        if cooldown_s > 0 and signature == self._last_resync_signature and (now - self._last_resync_epoch) < cooldown_s:
            if not confirmed_mismatch:
                with self.state.lock:
                    self.state.command_resync_suppressed_count += 1
                    self.state.command_resync_suppressed_last_time = datetime.now().strftime("%H:%M:%S")
                    self.state.command_resync_suppressed_reason = "RESYNC_SUPPRESSED_COOLDOWN"
                return False
            # The caller separately enforces the resend interval. A confirmed
            # mismatch must never become permanently unrecoverable through dedupe.
            return True
        self._last_resync_signature = signature
        self._last_resync_epoch = now
        return True

    def _command_power_observation(self, now: float, cfg: Dict[str, Any]) -> Dict[str, Any]:
        actual_timeout_s = max(1, int(cfg.get("ZENDURE_POWER_STALE_TIMEOUT_SECONDS", 90) or 90))
        with self.state.lock:
            live_power = self.state._power_live_admission_seen
            if live_power:
                self.state._refresh_zendure_headunit_power_locked(now=now)
            obs_epoch = self.state.zendure_power_observation_updated_epoch
            obs_age = self.state.power_observation_age(now_epoch=now)
            obs_signed = self.state.zendure_power_observation_signed_w
            obs_magnitude = int(self.state.zendure_power_observation_magnitude_w or 0)
            obs_direction = str(self.state.zendure_power_observation_direction or "UNKNOWN")
            obs_confidence = str(self.state.zendure_power_observation_confidence or "NONE")
            obs_reason = str(self.state.zendure_power_observation_reason or "")
            legacy_actual = int(self.state.actual_zendure_system_signed_power or 0)
            legacy_valid = bool(self.state.actual_zendure_power_valid and self.state.last_zendure_power_update_epoch is not None)
            legacy_epoch = self.state.last_zendure_power_update_epoch

        if live_power or obs_epoch is not None:
            age_s = obs_age
            return {
                "signed": int(obs_signed) if obs_signed is not None else None,
                "magnitude": obs_magnitude,
                "direction": obs_direction,
                "confidence": obs_confidence,
                "reason": obs_reason,
                "valid": bool(age_s is not None and age_s <= actual_timeout_s and (not live_power or (age_s <= 15 and (obs_signed is not None or obs_direction == "CONFLICT")))),
                "age_s": age_s,
                "source": "independent_observation",
            }

        # Compatibility fallback for old tests and installations before the first
        # raw telemetry refresh.  Production observations supersede it immediately.
        age_s = max(0.0, now - float(legacy_epoch)) if legacy_epoch is not None else None
        return {
            "signed": legacy_actual if legacy_valid else None,
            "magnitude": abs(legacy_actual),
            "direction": "CHARGE" if legacy_actual > 0 else "DISCHARGE" if legacy_actual < 0 else "NEUTRAL",
            "confidence": "LEGACY",
            "reason": "Legacy signed power fallback; independent raw observation not available yet.",
            "valid": bool(legacy_valid and age_s is not None and age_s <= actual_timeout_s),
            "age_s": age_s,
            "source": "legacy_fallback",
        }

    def _resume_effect_timers_after_telemetry_pause(self, now: float) -> None:
        if self._command_effect_telemetry_pause_epoch is None:
            return
        paused_s = max(0.0, now - self._command_effect_telemetry_pause_epoch)
        if self._command_effect_watch_start_epoch is not None:
            self._command_effect_watch_start_epoch += paused_s
        if self._command_tracking_mismatch_start_epoch is not None:
            self._command_tracking_mismatch_start_epoch += paused_s
        with self.state.lock:
            if self.state.command_neutralization_since_epoch is not None:
                self.state.command_neutralization_since_epoch += paused_s
        self._command_effect_telemetry_pause_epoch = None

    def _mark_mismatch_state(self, *, target: int, actual_text: str, elapsed_s: int, tolerance_w: int, neutral: bool = False) -> None:
        now = time.time()
        with self.state.lock:
            self.state.command_mismatch_resolution = ""
            self.state.command_not_effective_active = True
            if self.state.command_not_effective_since_epoch is None:
                start = self.state.command_neutralization_since_epoch if neutral else (
                    self._command_tracking_mismatch_start_epoch or self._command_effect_watch_start_epoch or now
                )
                self.state.command_not_effective_since_epoch = start
                self.state.command_not_effective_since_time = datetime.fromtimestamp(start).strftime("%H:%M:%S")
            self.state.command_not_effective_duration_s = elapsed_s
            if neutral:
                reason = (
                    f"Neutralisierung auf 0 W seit {elapsed_s} s nicht bestätigt; beobachtete Leistung {actual_text}. "
                    "Full-State-Neutralisierung wird recoveryfähig erneut gesendet."
                )
                category = "COMMAND_NEUTRALIZATION_MISMATCH"
            else:
                direction = "Ladung" if target > 0 else "Entladung"
                reason = (
                    f"Soll {target:+d} W ({direction}) wird seit {elapsed_s} s nicht ausreichend verfolgt; "
                    f"Istbeobachtung {actual_text}, Toleranz {tolerance_w} W."
                )
                category = "COMMAND_MISMATCH_CONFIRMED"
            self.state.command_not_effective_reason = reason
            self.state.command_effect_category = category
            self.state.command_effect_reason = reason
            self.state.command_lifecycle_state = "MISMATCH_CONFIRMED"
            self.state.command_effect_confirmed = False
            self.state.add_limiter("COMMAND_NOT_EFFECTIVE")

    def _mark_mismatch(self, *, target: int, actual_text: str, elapsed_s: int, tolerance_w: int, neutral: bool = False) -> None:
        self._mark_mismatch_state(target=target, actual_text=actual_text,
                                  elapsed_s=elapsed_s, tolerance_w=tolerance_w, neutral=neutral)

        # The physical command-effect watchdog (not the dispatcher or ACK)
        # confirms failure. Correlate ONLY a positive emergency command with
        # its immutable episode reserve, while the emergency grid path is
        # still the current command owner. Neutralisation/normal-grid/PV and
        # stale/uncertain observations never open this safety incident.
        if not neutral and target > 0:
            batch = self._desired_command_batch
            episode = self._care_grid_episode
            if (batch is not None and batch.intent == INTENT_CHARGE
                    and batch.reason == "BATTERY_CARE_EMERGENCY"
                    and batch.signed_target_w == target
                    and self._care_grid_live_active
                    and episode.active_level == 3
                    and type(episode.target_reserve_soc) is int):
                with self.state.lock:
                    # A different (later) failure episode gets a new event
                    # identity; repeated command mismatch ticks do not.
                    token = (self._care_emergency_episode_generation,
                             episode.target_reserve_soc)
                    if token != self._care_failure_episode_token:
                        self._care_failure_episode_token = token
                        self.state.care_emergency_failure_event_id = uuid.uuid4().hex
                        self.state.care_emergency_incident_reserve_soc = episode.target_reserve_soc
                        self.state.care_emergency_failure_reason = str(self.state.command_effect_reason)
                        self.state.care_emergency_episode_id = f"emergency-{batch.sequence_id}"
                        self.state.care_emergency_failure_confirmed = True
                        self.state.care_emergency_incident_persisted = False
                        self.state.care_emergency_incident_persistence_error = "PENDING"
                # Do not hold ControllerState.lock during disk I/O. A failed
                # commit is retried on subsequent *confirmed* mismatch ticks,
                # retaining the same event ID and immutable episode reserve.
                with self.state.lock:
                    retry = (self.state.care_emergency_failure_confirmed
                             and not self.state.care_emergency_incident_persisted)
                if retry:
                    snapshot = self.state.snapshot()
                    try:
                        if self._care_incident_write_through_journal is None:
                            self._care_incident_write_through_journal = OperationalEventJournal(
                                self.config_manager.get, self.state)
                        persisted = self._care_incident_write_through_journal.persist_confirmed_emergency_failure(snapshot)
                        error = "" if persisted else "EVENT_NOT_COMMITTED"
                    except Exception as exc:
                        persisted = False
                        error = "EVENT_WRITE_FAILED:" + type(exc).__name__
                    with self.state.lock:
                        if self.state.care_emergency_failure_event_id == snapshot.get("care_emergency_failure_event_id"):
                            self.state.care_emergency_incident_persisted = persisted
                            self.state.care_emergency_incident_persistence_error = error

    def _confirm_unissued_startup_neutral_http(self, cfg, target, intent, now):
        """Current neutral state after a no-write startup dedupe, never an ACK.

        An HTTP decision rejected before any transmission also qualifies.
        Never infer completion of an attempted command from this observation.
        An unresolved write, transition fence, pending operation or changed
        owner/configuration must continue through its own recovery contract.
        """
        worker = self.zendure_api_worker
        if (worker is None or not isinstance(self.mqtt, MqttBridge)
                or target != 0 or intent != INTENT_NEUTRALIZE
                or self._preparation_pending or self._late_effect_guard_active
                or not self._config_control_allowed()):
            self._startup_neutral_http_window = None
            return False
        context = self.mqtt.command_context()
        local_pending, completed = self.mqtt.pending_command_observation()
        external_hold = self._external_veto(cfg)
        with self.state.lock:
            state = self.state
            rec = state.command_last_dispatch_record
            # A single withdrawal is not a full issued 0/0. Observe the
            # current physical state independently, even after AUTO -> STOP.
            withdrawal = (rec is not None and rec.publish_kind == "http_counter_stop"
                          and self._direct_http() and not self.mqtt.http_writer.stop_pending
                          and rec is state.command_last_accepted_dispatch and rec.status == "LOCAL_ACCEPTED"
                          and len(rec.receipts) == 1 and rec.receipts[0].attempted
                          and rec.receipts[0].field in {"input_limit", "output_limit"}
                          and rec.receipts[0].value == 0 and rec.receipts[0].headunit_generation == context[2]
                          and rec.receipts[0].connection_generation == context[1])
            # External hold intentionally suppresses further publishes. After
            # our one-register withdrawal, observe physical neutrality even
            # while the write gate stays closed. Never infer dispatch authority.
            observing_hold = (withdrawal and external_hold
                              and state.command_state_gate_state == COMMAND_GATE_SAFETY_NEUTRALIZATION
                              and state.command_publish_event == "COMMAND_STATE_WAITING")
            unissued = (rec is not None and state.command_transport == "HTTP"
                        and bool(rec.receipts) and all(r.status == LOCAL_REJECTED and not r.attempted
                                                       for r in rec.receipts))
            batch = self._desired_command_batch
            if (context[3] != cfg or local_pending or completed is not None
                    or not self._writer_connected()
                    or state.has_unresolved_write or state.command_continuity_arm_failed
                    or (not withdrawal and (
                        (rec is not None and not unissued)
                        or state.command_last_accepted_dispatch is not None
                        or state.command_publish_event_id != 0
                        or self._last_active_dispatch_for_fence is not None))
                    or state.command_not_effective_active
                    or state.command_uncertain_mqtt_active
                    or (not observing_hold and (
                        state.command_state_gate_state != COMMAND_GATE_READY
                        or state.command_publish_event not in {
                            "COMMAND_BATCH_DEDUPED", "NEUTRALIZATION_REASON_UPDATED"}))
                    or batch is None or batch.intent != INTENT_NEUTRALIZE
                    or not batch.safety_relevant or batch.signed_target_w != 0
                    or state.command_desired_intent != INTENT_NEUTRALIZE
                    or state.command_desired_signed_target_w != 0):
                self._startup_neutral_http_window = None
                return False
            key = (context, worker, worker.config_generation,
                   state.command_neutralization_episode_id, batch.ac_mode, rec if withdrawal else None)
            window = self._startup_neutral_http_window
            if window is None or window[0] != key:
                window = (key, time.monotonic(), None, None, None)
            _, barrier, receipt_context, first, last = window
            tolerance = max(10, int(cfg.get("COMMAND_EFFECT_TOLERANCE_W", 80) or 80))
            group = self._post_operation_neutral_group(cfg, barrier, 0 if withdrawal else tolerance, http_only=True)
            if (group is None or self._command_state_snapshot(cfg).get("ac_mode") != batch.ac_mode
                    or self.mqtt.command_context() != context
                    or worker is not self.zendure_api_worker or worker.config_generation != key[2]
                    or state.has_unresolved_write):
                receipt_context = first = last = None
            else:
                observed_context, stamps = group
                gap = min(15.0, float(cfg.get("ZENDURE_POWER_STALE_TIMEOUT_SECONDS", 90)),
                          state.zendure_local_api_snapshot_stale_after_s)
                if (receipt_context != observed_context or last is None
                        or any(a < b or a - b > gap for a, b in zip(stamps, last))):
                    receipt_context, first, last = observed_context, stamps, stamps
                elif all(a > b for a, b in zip(stamps, last)):
                    last = stamps
                elif stamps != last:
                    first = last = stamps
            self._startup_neutral_http_window = (key, barrier, receipt_context, first, last)
            stable = first is not None and last is not None and all(
                a - b >= 6.0 for a, b in zip(last, first))
            if not stable:
                state.command_neutralization_active = True
                state.command_effect_confirmed = False
                self._neutralization_confirmed_signature = ""
                self._set_command_effect_state("COMMAND_NEUTRALIZATION_PENDING",
                    ("Lokale API: Rücknahme wird am Leistungsfluss geprüft." if withdrawal else
                     "Lokale API: neutraler Ausgangszustand ohne Publish wird durch neue Beobachtungen geprüft."),
                    "NEUTRALIZATION_OBSERVING")
                return True
            state.command_neutralization_active = False
            state.command_neutralization_since_epoch = None
            state.command_neutralization_since_time = "-"
            self._neutralization_confirmed_signature = self._neutralization_physical_signature
            self._set_command_effect_state("COMMAND_NEUTRALIZATION_CONFIRMED",
                ("Lokale API: Nach Rücknahme sind beide Limits und AC-Leistungen stabil null."
                 if withdrawal else "Lokale API: vorhandener neutraler Ausgangszustand (0/0 und AC-Neutralität) "
                 "stabil beobachtet; kein Gerätekommando gesendet."), "NEUTRALIZATION_CONFIRMED")
            if not state.command_effect_confirmed:
                state.command_effect_confirmed_time = datetime.now().strftime("%H:%M:%S")
            state.command_effect_confirmed = True  # observed neutral STATE, not a publish effect/ACK
            state.command_effect_confirmed_reason = state.command_effect_reason
            return True

    def _confirm_current_http_effect(self, cfg, target, intent, now):
        handled = self._evaluate_current_http_effect(cfg, target, intent, now)
        if not handled:
            self._http_zero_mismatch_window = None
        return handled

    def _resume_rejected_neutralization_http(self, cfg, target, intent):
        """Reissue only a current, definitively unattempted safety zero pair.

        A reconnect with qualified neutral HTTP observations is not proof of
        an earlier command effect or queue drain.  Do not clear the neutral
        latch here: the ordinary post-dispatch effect gate must still qualify
        the new operation.  Unknown/partial/pending writes keep their fences.
        """
        if (target != 0 or intent != INTENT_NEUTRALIZE
                or not isinstance(self.mqtt, MqttBridge)
                or self._late_effect_guard_active or self._preparation_pending
                or not self._config_control_allowed()):
            return False
        context = self.mqtt.command_context()
        if context[3] != cfg or self.mqtt.observe_local_command_transport():
            return False
        pending, _ = self.mqtt.pending_command_observation()
        if pending:
            return False
        with self.state.lock:
            state = self.state
            rejected = state.command_last_dispatch_record
            accepted = state.command_last_accepted_dispatch
            saved = self._last_active_dispatch_for_fence
            desired = self._desired_command_batch
            connected_at = state._zendure_mqtt_connect_monotonic
            if (state.has_unresolved_write or not state.mqtt_connected
                    or not state.command_neutralization_active
                    or state.command_desired_intent != INTENT_NEUTRALIZE
                    or state.command_desired_signed_target_w != 0
                    or desired is None or desired.intent != INTENT_NEUTRALIZE
                    or not desired.safety_relevant or desired.signed_target_w != 0
                    or rejected is None or rejected.desired.intent != INTENT_NEUTRALIZE
                    or not rejected.desired.safety_relevant or rejected.event_id is not None
                    or accepted is None or not accepted.active_limit_accepted
                    or saved is None or saved[2] != accepted.event_id
                    or saved[1] != self._unresolved_write_binding(cfg)
                    or saved[0].headunit_generation != context[2]
                    or connected_at is None):
                return False
            receipts = rejected.receipts
            if (not {"input_limit", "output_limit"}.issubset(r.field for r in receipts)
                    or any(r.status != "LOCAL_REJECTED" or r.attempted
                           or r.headunit_generation != context[2]
                           or r.connection_generation >= context[1]
                           or r.finished_monotonic_ns / 1e9 >= connected_at
                           or (r.field in {"input_limit", "output_limit"} and r.value != 0)
                           for r in receipts)):
                return False
        tolerance = max(10, int(cfg.get("COMMAND_EFFECT_TOLERANCE_W", 80) or 80))
        if self._post_operation_neutral_group(cfg, connected_at, tolerance, http_only=True) is None:
            return False
        # Revalidate the transport binding before entering the ordinary
        # rate-limited safety publisher; no active intent is constructed here.
        if self.mqtt.command_context() != context:
            return False
        fields = self._publish_command_batch(desired, force=True, publish_kind="resync",
                                             required_context=context)
        with self.state.lock:
            record = self.state.command_last_dispatch_record
            if (self.state.has_unresolved_write or not fields or record is None
                    or record.status != "LOCAL_ACCEPTED"
                    or not {"input_limit", "output_limit"}.issubset(record.accepted_fields)):
                return False
        self._record_successful_resync(0, "RESYNC_AFTER_REJECTED_NEUTRALIZATION")
        return True

    def _care_http_hold_eligible(self, cfg):
        """Current-state qualification for retaining, never issuing, a Care target."""
        if (not self._care_grid_live_active or self._care_grid_episode.active_level not in (2, 3)
                or cfg.get("MANUAL_MODE") != "AUTO" or not self._config_control_allowed()):
            return False
        with self.state.lock:
            if (not (self._direct_http() or self.state.mqtt_command_path_valid) or self.state.command_neutralization_active
                    or self.state.command_late_effect_guard_active
                    or self.state.command_state_gate_state != COMMAND_GATE_READY):
                return False
        target = self._current_signed_target()
        return target > 0 and self._evaluate_current_http_effect(
            cfg, target, INTENT_CHARGE, time.time(), care_hold_check=True)

    def _evaluate_current_http_effect(self, cfg, target, intent, now, *, retry_check=False,
                                      care_hold_check=False, retry_reason="RESYNC_AFTER_HTTP_ZERO_READBACK",
                                      budget_reserved=False):
        """Current AC observation, not an ACK or fence release.

        Only the exact latest locally accepted power event may qualify. The
        historical issued-observation dictionary is deliberately not consulted.
        Use the established State -> worker-config -> snapshot lock order;
        never reacquire worker.config_generation inside admission_context.
        """
        worker = self.zendure_api_worker
        if worker is None or not isinstance(self.mqtt, MqttBridge):
            return False
        if self.config_manager is not None and cfg != self.config_manager.get():
            return False
        local_pending, local_completed = self.mqtt.pending_command_observation()
        if local_pending and not care_hold_check:
            return False
        with self.state.lock, worker.admission_context() as (worker_cfg, accepting):
            state = self.state
            context = getattr(self, "_issued_http_context", None)
            if (context is None or self._late_effect_guard_active
                    or (self._preparation_pending and intent in {INTENT_CHARGE, INTENT_DISCHARGE})
                    or state.has_unresolved_write or not self._writer_connected()
                    or worker is not self.zendure_api_worker or not accepting
                    or not worker_cfg.enabled or not cfg.get("ZENDURE_LOCAL_API_USE_FOR_TELEMETRY", False)):
                return False
            rec, transport, event_worker, generation = context
            if (transport is None or event_worker is not worker or generation != worker_cfg.generation
                    or rec.status != "LOCAL_ACCEPTED" or rec.event_id is None
                    or state.command_last_accepted_dispatch is not rec
                    or self.mqtt.client is not transport[0]
                    or self.mqtt.command_generation != transport[1]
                    or self.mqtt._headunit_generation != transport[2] or cfg != transport[3]):
                return False
            batch = rec.desired
            if local_pending:
                # No effect/retry while a packet is locally outstanding. Only
                # the exact current Care input operation may qualify for a
                # bounded *no-write* wait. A different/older operation, a
                # reduction or static write remains a transition fence.
                if (not care_hold_check or len(local_pending) != 1
                        or not any(r is local_pending[0] for r in rec.receipts)):
                    return False
                pending = local_pending[0]
                pending_age = time.monotonic() - pending.finished_monotonic_ns / 1e9
                if (not pending.accepted or not pending.attempted
                        or pending.field != "input_limit" or pending.value != target or target <= 0
                        or not 0 <= pending_age <= min(15.0,
                            float(cfg.get("ZENDURE_POWER_STALE_TIMEOUT_SECONDS", 90)),
                            state.zendure_local_api_snapshot_stale_after_s)):
                    return False
            if care_hold_check and (retry_check or intent != INTENT_CHARGE
                    or batch.reason not in {"BATTERY_CARE_EMERGENCY", "BATTERY_CARE_GRID_MAINTENANCE"}
                    or state.command_continuity_arm_failed):
                return False
            if (batch.signed_target_w != target or batch.intent != intent
                    or self._current_signed_target() != target
                    or state.command_desired_signed_target_w != target
                    or state.command_desired_intent != intent
                    or state.command_desired_ac_mode != batch.ac_mode
                    or state.command_desired_smart_mode != batch.smart_mode
                    or state.command_desired_input_limit_w != batch.input_limit_w
                    or state.command_desired_output_limit_w != batch.output_limit_w):
                return False
            if intent in {INTENT_CHARGE, INTENT_DISCHARGE}:
                if (not rec.active_limit_accepted or state.command_neutralization_active
                        or state.current_mode in {"STOP_HOLD", "SAFE_STATE"}
                        or cfg.get("MANUAL_MODE") == "STOP_HOLD"):
                    return False
            elif intent == INTENT_NEUTRALIZE:
                if target != 0 or not {"input_limit", "output_limit"}.issubset(rec.accepted_fields):
                    return False
            else:
                return False
            snapshot = worker.latest_snapshot()
            if (snapshot.worker_state in (WORKER_DISABLED, WORKER_STOPPING, WORKER_STOPPED)
                    or worker_cfg.device_id != cfg.get("DEVICE_ID")
                    or worker_cfg.local_ip != str(cfg.get("ZENDURE_LOCAL_IP", "") or "").strip()
                    or worker_cfg.soc_priority != str(cfg.get("ZENDURE_LOCAL_API_SOC_PRIORITY", "properties_first") or "properties_first")
                    or snapshot.successful_data is None
                    or snapshot.successful_data_config_generation != generation
                    or snapshot.data_success_sequence != self._last_applied_local_api_success_sequence
                    or local_api_identity_status(snapshot.successful_data.device_sn, cfg.get("DEVICE_ID")) != "MATCHED"):
                return False
            started = snapshot.last_success_request_started_monotonic
            finished = snapshot.last_success_monotonic
            barrier = max(r.finished_monotonic_ns for r in rec.receipts if r.attempted) / 1e9
            if local_completed is not None:
                barrier = max(barrier, local_completed)
            mono = time.monotonic()
            if (started is None or finished is None or not math.isfinite(started)
                    or not math.isfinite(finished) or not started <= finished <= mono):
                return False
            if started <= barrier:
                # A fresh pre/overlapping GET may support a bounded no-write
                # wait only; it is NEVER post-operation effect/retry evidence.
                if not care_hold_check or not 0 <= mono - barrier <= min(
                        15.0, float(cfg.get("ZENDURE_POWER_STALE_TIMEOUT_SECONDS", 90)),
                        state.zendure_local_api_snapshot_stale_after_s):
                    return False
            max_age = max(5, int(cfg.get("ZENDURE_COMMAND_STATE_FRESH_SECONDS", 30) or 30))
            absolute = max(10, int(cfg.get("COMMAND_EFFECT_TOLERANCE_W", 80) or 80))
            pct = max(0.0, float(cfg.get("COMMAND_EFFECT_TOLERANCE_PERCENT", 10) or 0.0))
            tolerance = max(absolute, int(round(abs(target) * pct / 100.0)))
            core, power = state.qualified_http_event_evidence(cfg, snapshot, max_age, tolerance)
            if core is None or power is None:
                return False
            # Narrow D09 recovery candidate: the exact current active event
            # still has no active register or AC response, despite a complete,
            # post-operation HTTP report and unchanged static prerequisites.
            # Matching nonzero registers with absent power may be device/BMS
            # acceptance behavior; do not extend the retry policy to that case.
            minimum = max(0, int(cfg.get("COMMAND_EFFECT_MIN_TARGET_W", 120) or 120))
            zero_mismatch = (intent in {INTENT_CHARGE, INTENT_DISCHARGE}
                and abs(target) >= minimum and target != 0
                and core == {"smartMode": 1, "acMode": batch.ac_mode,
                             "inputLimit": 0, "outputLimit": 0}
                and power["direction"] == "NEUTRAL" and power["magnitude_w"] <= absolute)
            if care_hold_check:
                # No effect-state mutation and no retry scheduling in this
                # branch. Only coherent safe current registers and AC flow.
                actual = power["signed_power_w"]
                return bool(zero_mismatch or (
                    core == {"smartMode": 1, "acMode": batch.ac_mode,
                             "inputLimit": batch.input_limit_w, "outputLimit": 0}
                    and power["direction"] in {"CHARGE", "NEUTRAL"}
                    and actual is not None and 0 <= actual <= target + tolerance))
            # CP483: current fixed-mode underexecution with a strictly
            # positive but insufficient volatile register, AND independent
            # coherent same-direction AC power. Do not retry acceptance-only
            # loss, overpower, contrary flow, or an old/changed request.
            fixed_mode = "FIXED_CHARGE" if intent == INTENT_CHARGE else "FIXED_DISCHARGE"
            register = core["inputLimit" if intent == INTENT_CHARGE else "outputLimit"]
            opposite = core["outputLimit" if intent == INTENT_CHARGE else "inputLimit"]
            actual = power["signed_power_w"]
            charge = intent == INTENT_CHARGE
            threshold = max(30, int(cfg.get("COMMAND_EFFECT_MIN_W", 80) or 80))
            soc = state.battery_soc
            soc_limit = (min(int(cfg.get("MAX_SOC_PERCENT", 100)),
                             int(cfg.get("MANUAL_FIXED_CHARGE_TARGET_SOC", cfg.get("MAX_SOC_PERCENT", 100))))
                         if charge else max(int(cfg.get("MIN_SOC_PERCENT", 15)),
                             int(cfg.get("MANUAL_FIXED_DISCHARGE_TARGET_SOC", cfg.get("MIN_SOC_PERCENT", 15)))))
            active_field = "input_limit" if charge else "output_limit"
            nonzero_mismatch = bool(
                intent in {INTENT_CHARGE, INTENT_DISCHARGE} and abs(target) >= minimum and target != 0
                and cfg.get("MANUAL_MODE") == fixed_mode and batch.reason == "MANUAL_" + fixed_mode
                and state.current_mode == "MANUAL_" + fixed_mode
                and not state.command_continuity_arm_failed and self._config_control_allowed()
                and self.soc_is_fresh(cfg) and soc is not None
                and (soc < soc_limit if charge else soc > soc_limit)
                and core["smartMode"] == 1 and core["acMode"] == batch.ac_mode and opposite == 0
                and 0 < register < abs(target) - tolerance
                and actual is not None and power["direction"] == intent
                and threshold <= abs(actual) < abs(target) - tolerance
                and abs(abs(actual) - register) <= tolerance
                and self.mqtt.last_published_values.get(self.mqtt.topics(cfg)[active_field]) == abs(target))
            kind = ("RESYNC_AFTER_HTTP_ZERO_READBACK" if zero_mismatch else
                    "RESYNC_AFTER_HTTP_NONZERO_READBACK" if nonzero_mismatch else None)
            if kind is not None:
                if retry_check and kind != retry_reason:
                    return False
                return self._observe_http_zero_mismatch_locked(cfg, rec, transport, worker,
                    generation, snapshot, target, tolerance, retry_check=retry_check,
                    retry_reason=kind, budget_reserved=budget_reserved,
                    actual_text=(f"{actual:+d} W (Lokale API, Limit {register} W)" if nonzero_mismatch
                                 else "neutral (Lokale API, 0/0)"))
            if retry_check:
                return False
            if core != {"smartMode": 1, "acMode": batch.ac_mode,
                        "inputLimit": batch.input_limit_w, "outputLimit": batch.output_limit_w}:
                return False
            self._http_zero_mismatch_window = None
            actual = power["signed_power_w"]
            if actual is None:
                return False
            if intent == INTENT_NEUTRALIZE:
                if power["magnitude_w"] > absolute:
                    return False
            else:
                minimum = max(0, int(cfg.get("COMMAND_EFFECT_MIN_TARGET_W", 120) or 120))
                threshold = max(30, int(cfg.get("COMMAND_EFFECT_MIN_W", 80) or 80))
                if (abs(target) < minimum or abs(actual) < threshold
                        or (target > 0) != (actual > 0) or abs(actual - target) > tolerance):
                    return False
            # Positive match: clear the mismatch; missing/contradictory HTTP
            # evidence never drives a retry. The ordinary uncertainty path
            # remains intact.
            was_mismatch = bool(state.command_not_effective_active)
            self._resume_effect_timers_after_telemetry_pause(now)
            self._clear_command_not_effective_locked()
            self._reset_charge_acceptance_episode()
            self._command_tracking_mismatch_start_epoch = None
            self._command_effect_watch_start_epoch = None
            if intent == INTENT_NEUTRALIZE:
                state.command_neutralization_active = False
                state.command_neutralization_since_epoch = None
                state.command_neutralization_since_time = "-"
                self._neutralization_confirmed_signature = self._neutralization_physical_signature
                state.command_lifecycle_state = "RECOVERED" if was_mismatch else "NEUTRALIZATION_CONFIRMED"
                state.command_effect_category = "COMMAND_NEUTRALIZATION_CONFIRMED"
                state.command_effect_reason = (f"Lokale API: neutraler AC-Gerätezustand, Leistungsbetrag "
                    f"{power['magnitude_w']} W innerhalb {absolute} W beobachtet.")
                # The exact current, locally accepted zero pair and its
                # post-operation full readback are now qualified. Do not leave
                # Care arbitration stuck in the neutralization-only gate.
                # Preparation and the ordinary active publisher keep their
                # independent transition and safety requirements.
                if (state.command_state_gate_state == COMMAND_GATE_SAFETY_NEUTRALIZATION
                        and not self._preparation_pending and (self._direct_http() or state.mqtt_command_path_valid)
                        and state.zendure_command_state_complete
                        and state.zendure_flash_protection_active):
                    self._set_command_state_gate(COMMAND_GATE_READY, now=now)
            else:
                state.command_lifecycle_state = "RECOVERED" if was_mismatch else "ACTIVE_EFFECTIVE"
                state.command_effect_category = "COMMAND_TARGET_TRACKING_EFFECTIVE"
                state.command_effect_reason = (f"Lokale API: gesendetes und aktuelles Ziel {target:+d} W, "
                    f"AC-Istleistung {actual:+d} W innerhalb {tolerance} W.")
                physical_direction = power["direction"]
                if (self._last_physical_non_neutral_direction
                        and self._last_physical_non_neutral_direction != physical_direction):
                    state.physical_power_direction_change_count += 1
                self._last_physical_non_neutral_direction = physical_direction
                self._command_effect_watch_intent = intent
                self._command_effect_watch_target = target
                # This branch has exact current event/transport binding and
                # post-operation positive AC tracking, unlike a timer or cache.
                if self._http_zero_budget_anchor is None:
                    self._http_zero_recovery_attempts.pop(intent, None)
                    self._http_zero_recovery_notified.discard(intent)
                elif (intent in self._http_zero_recovery_attempts
                      and self._http_zero_budget_bindings.get(intent) ==
                          self._unresolved_binding_digest(self._unresolved_write_binding(cfg))):
                    # Historical positive observation qualifies only its own
                    # binding. Clear after successful persistence, outside locks.
                    self._http_zero_budget_resets.add(intent)
                    self._http_zero_budget_dirty = True
            if not state.command_effect_confirmed:
                state.command_effect_confirmed_time = datetime.now().strftime("%H:%M:%S")
            state.command_effect_confirmed = True
            state.command_effect_confirmed_reason = state.command_effect_reason
            # This flag describes uncertainty of the active command, not MQTT
            # telemetry health; keep the latter and the raw source evidence.
            state.command_uncertain_mqtt_active = False
            state.command_uncertain_mqtt_reason = ""
            state.command_uncertain_mqtt_status = ""
            state.command_uncertain_mqtt_target_w = 0
            state.command_uncertain_mqtt_since_epoch = None
            state.command_uncertain_mqtt_since_time = "-"
        if was_mismatch:
            self.state.add_event("Zendure-AC-Kommandowirkung über lokale API wieder beobachtet")
        return True

    def _observe_http_zero_mismatch_locked(self, cfg, rec, transport, worker,
                                           generation, snapshot, target, tolerance, *, retry_check,
                                           retry_reason="RESYNC_AFTER_HTTP_ZERO_READBACK",
                                           budget_reserved=False, actual_text="neutral (Lokale API, 0/0)"):
        """Bounded, event-bound evidence; the next normal decision owns any retry.

        Caller holds State.lock and the admitted HTTP worker configuration.
        No command, database access or worker-lock reacquisition here.
        """
        state = self.state
        stamp = snapshot.last_success_monotonic
        sequence = snapshot.data_success_sequence
        window = self._http_zero_mismatch_window
        timeout = max(10, int(cfg.get("COMMAND_EFFECT_TIMEOUT_SECONDS", 90) or 90))
        resend = max(timeout, int(cfg.get("COMMAND_EFFECT_FORCE_RESEND_SECONDS", 120) or 120),
                     int(cfg.get("COMMAND_RESYNC_COOLDOWN_SECONDS", 120) or 120))
        # Do not bridge a gap in admitted power observations. Cached reports
        # cannot extend the window, nor can a wall-clock jump.
        max_gap = min(15.0, float(cfg.get("ZENDURE_POWER_STALE_TIMEOUT_SECONDS", 90)),
                      state.zendure_local_api_snapshot_stale_after_s)
        same = (window is not None and window[0] is rec and stamp >= window[2]
                and sequence >= window[3] and stamp - window[2] <= max_gap
                and window[4] == retry_reason)
        if retry_check:
            independent_or_same = same and ((stamp == window[2] and sequence == window[3])
                or (stamp > window[2] and sequence > window[3]))
            return bool(independent_or_same and window[2] - window[1] >= resend
                        and state.command_not_effective_active and not state.has_unresolved_write
                        and not self._http_zero_budget_fault
                        and (budget_reserved or not self._recovery_waiting_for_change(rec.desired.intent)))
        if not same:
            window = (rec, stamp, stamp, sequence, retry_reason)
        elif stamp > window[2] and sequence > window[3]:
            window = (rec, window[1], stamp, sequence, retry_reason)
        elif stamp != window[2] or sequence != window[3]:
            # Neither a changed receipt for the same report nor a new sequence
            # with the same receipt is independent evidence.
            window = (rec, stamp, stamp, sequence, retry_reason)
        self._http_zero_mismatch_window = window
        elapsed = max(0.0, window[2] - window[1])
        if elapsed < timeout:
            state.command_effect_confirmed = False
            if not state.command_not_effective_active:
                state.command_lifecycle_state = "ACTIVE_OBSERVING"
                state.command_effect_category = "COMMAND_PENDING"
                state.command_effect_reason = (
                    f"Lokale API: {actual_text} trotz aktuellem Leistungsauftrag "
                    f"{target:+d} W beobachtet; {elapsed:.1f}/{timeout} s Nachweiszeit.")
            return True
        # This is a qualified current-state mismatch, not causal device ACK.
        # The completed-cycle protection omission observer persists critical
        # unmet demand asynchronously; do not add synchronous legacy incident
        # write-through I/O to this new HTTP monitor route.
        previous_elapsed = state.command_not_effective_duration_s if state.command_not_effective_active else 0
        self._mark_mismatch_state(target=target, actual_text=actual_text,
                                  elapsed_s=max(int(elapsed), previous_elapsed), tolerance_w=tolerance)
        # No reset on changed setpoint, config, reconnect, cache expiry or
        # neutral intent. Only a qualified positive current effect can reset
        # the direction's budget; zero observations are never recovery proof.
        direction = rec.desired.intent
        if direction not in self._http_zero_recovery_attempts:
            self._http_zero_recovery_attempts[direction] = (0, None)
            self._http_zero_budget_bindings[direction] = self._unresolved_binding_digest(self._unresolved_write_binding(cfg))
            self._http_zero_budget_dirty = True
        elif self._http_zero_budget_bindings.get(direction) != self._unresolved_binding_digest(self._unresolved_write_binding(cfg)):
            if self._http_zero_budget_bindings.get(direction) is not None:
                self._http_zero_budget_bindings[direction] = None
                self._http_zero_budget_dirty = True
        if direction in self._http_zero_budget_resets:
            self._http_zero_budget_resets.discard(direction)
            self._http_zero_budget_dirty = True
        if self._recovery_waiting_for_change(rec.desired.intent):
            self._explain_recovery_wait(rec.desired.intent)
            return True
        last_retry = self._http_zero_retry_last_monotonic
        if (elapsed >= resend and (last_retry is None or stamp - last_retry >= resend)
                and self._queued_active_resync is None and self._config_control_allowed()):
            self._http_zero_retry_last_monotonic = stamp
            self._queued_active_resync = (rec.desired.intent, retry_reason,
                                          transport, worker, generation, state.loop_counter)
            state.command_effect_reason += " Aktueller Auftrag wird im nächsten Regelzyklus erneut geprüft."
        return True

    def update_command_effect_monitor(self, cfg: Dict[str, Any]) -> None:
        """Owner wrapper; persist only rare changed negative-history evidence."""
        try:
            self._update_command_effect_monitor(cfg)
        finally:
            if not self._flush_http_zero_budget() and self.state.command_not_effective_active:
                self._explain_recovery_wait(self.state.command_desired_intent)

    def _update_command_effect_monitor(self, cfg: Dict[str, Any]) -> None:
        """Intent-based, neutralisation-aware, non-blocking command monitor."""
        self._ensure_command_lifecycle_attrs()
        self._reconcile_pending_command_transport()
        with self.state.lock:
            unresolved = self.state.has_unresolved_write
        if self._direct_http() and self.mqtt.http_writer.stop_pending:
            self.state.command_effect_confirmed = False
            self._set_command_effect_state("COMMAND_TELEMETRY_UNCERTAIN",
                "Stopp nicht bestätigt. Leistung vor Ort prüfen.")
            return
        if unresolved:
            self._http_zero_mismatch_window = None
            self._recover_unresolved_write(cfg)
            return
        if (self._external_veto(cfg) and not self._late_effect_guard_active
                and not self.state.command_neutralization_active
                and self.state.current_mode not in ("STOP_HOLD", "SAFE_STATE")
                and self.state.command_desired_intent != INTENT_NEUTRALIZE):
            self._http_zero_mismatch_window = None
            self.state.command_effect_confirmed = False
            self._set_command_effect_state("COMMAND_TELEMETRY_UNCERTAIN",
                "EVCC-Vorrang. Keine ZEC-Leistungsfreigabe.")
            return
        target = self._current_signed_target()
        now = time.time()
        with self.state.lock:
            status = str(self.state.zendure_mqtt_overall_status or "")
            live_confirmed = bool(self.state.zendure_mqtt_live_confirmed)
            uncertainty_active = bool(self.state.command_uncertain_mqtt_active)
            neutral_active = bool(self.state.command_neutralization_active)
            desired_intent = str(self.state.command_desired_intent or INTENT_IDLE)

        if desired_intent == INTENT_IDLE:
            desired_intent = intent_for_signed_target(target)
        if desired_intent != INTENT_CHARGE or target <= 0:
            self._reset_charge_acceptance_episode()

        # A pending staged preparation is not an issued active power command.
        # Do not let the effect monitor independently advance its preparation,
        # time out the unsent target, or clear a previously confirmed mismatch.
        # Existing safety neutralization and late-effect recovery retain priority.
        if (isinstance(self.mqtt, MqttBridge) and self._preparation_pending
                and target != 0 and desired_intent in {INTENT_CHARGE, INTENT_DISCHARGE}
                and not neutral_active and not self._late_effect_guard_active):
            self._http_zero_mismatch_window = None
            self._reset_charge_acceptance_episode()
            if self._command_effect_telemetry_pause_epoch is None:
                self._command_effect_telemetry_pause_epoch = now
            with self.state.lock:
                self.state.command_lifecycle_state = "COMMAND_STATE_VERIFYING"
                self.state.command_effect_category = "COMMAND_STATE_VERIFYING"
                self.state.command_effect_reason = (
                    "Leistungsauftrag wartet auf bestätigte Sicherheitsvorbedingungen; "
                    "aktive Leistungsanforderung noch nicht gesendet."
                )
                self.state.command_effect_confirmed = False
            return

        # Production dynamic control is not effect-evaluable until the volatile
        # smartMode contract and the four command-state properties have been
        # freshly read back.  This avoids diagnosing a command which was
        # deliberately held back to protect the device flash. Neutralisation is
        # still observed independently at the grid boundary.
        if desired_intent in {INTENT_CHARGE, INTENT_DISCHARGE} and self._smart_mode_contract_supported():
            command_snapshot = self._command_state_snapshot(cfg)
            if not command_snapshot.get("flash_protection_active") or not command_snapshot.get("complete"):
                self._http_zero_mismatch_window = None
                self._reset_charge_acceptance_episode()
                with self.state.lock:
                    self.state.command_lifecycle_state = "COMMAND_STATE_VERIFYING"
                    self.state.command_effect_category = "COMMAND_STATE_VERIFYING"
                    self.state.command_effect_reason = str(command_snapshot.get("reason") or "Zendure-Command-State wird rückgelesen.")
                    self.state.command_effect_confirmed = False
                return

        if neutral_active or (target == 0 and uncertainty_active):
            desired_intent = INTENT_NEUTRALIZE
            if not neutral_active:
                with self.state.lock:
                    self.state.command_neutralization_active = True
                    self.state.command_neutralization_reason = "UNSICHERER_NEUTRALER_COMMAND_STATE"
                    self.state.command_neutralization_since_epoch = now
                    self.state.command_neutralization_since_time = datetime.now().strftime("%H:%M:%S")

        mqtt_uncertain = self._zendure_mqtt_uncertain_for_active_command(status, live_confirmed)
        hard_loss = self._hard_mqtt_loss_status(status)
        previous_status = self._last_zendure_mqtt_status
        if mqtt_uncertain:
            if self._mqtt_uncertain_since_epoch is None:
                self._mqtt_uncertain_since_epoch = now
                self._mqtt_uncertain_cycles = 0
                self._mqtt_uncertain_had_hard_loss = False
            self._mqtt_uncertain_cycles += 1
            self._mqtt_uncertain_had_hard_loss = self._mqtt_uncertain_had_hard_loss or hard_loss
        uncertainty_duration_s = max(0, int(now - self._mqtt_uncertain_since_epoch)) if self._mqtt_uncertain_since_epoch is not None else 0
        recovered_to_ok = bool(previous_status) and previous_status != "ZENDURE_MQTT_OK" and status == "ZENDURE_MQTT_OK" and live_confirmed
        long_stale_s = max(3, int(cfg.get("COMMAND_RESYNC_STALE_MIN_SECONDS", 30) or 30))
        stale_cycles_min = max(1, int(cfg.get("COMMAND_RESYNC_STALE_MIN_CYCLES", 3) or 3))
        robust_uncertainty = (
            uncertainty_active
            or self._mqtt_uncertain_had_hard_loss
            or uncertainty_duration_s >= long_stale_s
            or self._mqtt_uncertain_cycles >= stale_cycles_min
            or bool(cfg.get("COMMAND_RESYNC_ON_MQTT_RECOVERY_ALWAYS", False))
        )
        recovery_resync_sent = False
        if self.state.command_transport != "HTTP" and desired_intent != INTENT_IDLE and recovered_to_ok and robust_uncertainty:
            reason = "RESYNC_AFTER_RECONNECT" if self._mqtt_uncertain_had_hard_loss else "RESYNC_AFTER_LONG_STALE"
            if self._resync_permitted(target, reason, cfg):
                recovery_resync_sent = self._force_resend_signed_target(target, reason)
                self._command_effect_last_resend_epoch = now
        if recovered_to_ok or not mqtt_uncertain:
            self._mqtt_uncertain_since_epoch = None
            self._mqtt_uncertain_cycles = 0
            self._mqtt_uncertain_had_hard_loss = False
        self._last_zendure_mqtt_status = status

        observation = self._command_power_observation(now, cfg)
        telemetry_valid = bool(status == "ZENDURE_MQTT_OK" and live_confirmed and observation["valid"])
        if not telemetry_valid:
            if self._confirm_current_http_effect(cfg, target, desired_intent, now):
                return
            if self._confirm_unissued_startup_neutral_http(cfg, target, desired_intent, now):
                return
            if self._resume_rejected_neutralization_http(cfg, target, desired_intent):
                return
            if self._late_effect_guard_active and isinstance(self.mqtt, MqttBridge):
                tolerance = max(10, int(cfg.get("COMMAND_EFFECT_TOLERANCE_W", 80) or 80))
                if self._evaluate_late_effect_guard(cfg, observation,
                        absolute_tolerance_w=tolerance, actual_text="Lokale API",
                        now_epoch=now, observation_only=True):
                    return
            self._reset_charge_acceptance_episode()
            if self._command_effect_telemetry_pause_epoch is None:
                self._command_effect_telemetry_pause_epoch = now
            with self.state.lock:
                self.state.command_lifecycle_state = (
                    "LATE_EFFECT_NEUTRALIZING" if self._late_effect_guard_active else "TELEMETRY_UNCERTAIN"
                )
                self.state.command_effect_category = "COMMAND_TELEMETRY_UNCERTAIN"
                self.state.command_effect_reason = (
                    f"{'Late-Effect-Guard wartet; ' if self._late_effect_guard_active else ''}"
                    f"Wirksamkeit pausiert: MQTT={status or 'UNKNOWN'}, live={live_confirmed}, "
                    f"Leistungsbeobachtung={observation['direction']}/{observation['confidence']}."
                )
                self.state.command_effect_confirmed = False
            if self._late_effect_guard_active:
                self._reset_late_effect_neutral_confirmation()
                self._update_late_effect_guard_state(reason="Telemetrie für Neutralitätsnachweis nicht frisch")
            return
        self._http_zero_mismatch_window = None
        self._startup_neutral_http_window = None
        self._resume_effect_timers_after_telemetry_pause(now)

        physical_direction = str(observation.get("direction") or "")
        if physical_direction in {"CHARGE", "DISCHARGE"}:
            if (
                self._last_physical_non_neutral_direction
                and self._last_physical_non_neutral_direction != physical_direction
            ):
                with self.state.lock:
                    self.state.physical_power_direction_change_count += 1
            self._last_physical_non_neutral_direction = physical_direction

        absolute_tolerance_w = max(10, int(cfg.get("COMMAND_EFFECT_TOLERANCE_W", 80) or 80))
        tolerance_percent = max(0.0, float(cfg.get("COMMAND_EFFECT_TOLERANCE_PERCENT", 10) or 0.0))
        tolerance_w = max(absolute_tolerance_w, int(round(abs(target) * tolerance_percent / 100.0)))
        threshold_w = max(30, int(cfg.get("COMMAND_EFFECT_MIN_W", 80) or 80))
        signed_actual = observation["signed"]
        magnitude = int(observation["magnitude"] or 0)
        actual_text = (
            f"{int(signed_actual):+d} W ({observation['confidence']})"
            if signed_actual is not None
            else f"{magnitude} W, Richtung {observation['direction']}"
        )

        if self._evaluate_late_effect_guard(
            cfg,
            observation,
            absolute_tolerance_w=absolute_tolerance_w,
            actual_text=actual_text,
            now_epoch=now,
        ):
            return

        if desired_intent == INTENT_NEUTRALIZE:
            with self.state.lock:
                start_epoch = self.state.command_neutralization_since_epoch
                reason = self.state.command_neutralization_reason or "Neutralisierung"
            if start_epoch is None:
                start_epoch = now
                with self.state.lock:
                    self.state.command_neutralization_since_epoch = now
                    self.state.command_neutralization_since_time = datetime.now().strftime("%H:%M:%S")
            if magnitude <= absolute_tolerance_w:
                if isinstance(self.mqtt, MqttBridge):
                    local_pending, local_completed = self.mqtt.pending_command_observation()
                    if (local_pending or (self._preparation_pending and local_completed is not None
                            and self._post_operation_neutral_group(cfg, local_completed,
                                absolute_tolerance_w) is None)):
                        with self.state.lock:
                            self.state.command_effect_confirmed = False
                            self._set_command_effect_state("COMMAND_NEUTRALIZATION_PENDING",
                                "Neutralleistung beobachtet; lokale MQTT-Operationen oder neuer Nachweis nach lokalem Abschluss stehen aus.",
                                "NEUTRALIZATION_OBSERVING")
                        return
                was_mismatch = bool(self.state.command_not_effective_active)
                with self.state.lock:
                    self._clear_command_not_effective_locked()
                    self.state.command_neutralization_active = False
                    self.state.command_neutralization_since_epoch = None
                    self.state.command_neutralization_since_time = "-"
                    self.state.command_lifecycle_state = "RECOVERED" if was_mismatch else "NEUTRALIZATION_CONFIRMED"
                    self.state.command_effect_category = "COMMAND_NEUTRALIZATION_CONFIRMED"
                    self.state.command_effect_reason = f"Neutraler Gerätezustand mit {actual_text} bestätigt."
                    self.state.command_effect_confirmed = True
                    self.state.command_effect_confirmed_time = datetime.now().strftime("%H:%M:%S")
                    self.state.command_effect_confirmed_reason = self.state.command_effect_reason
                    self._neutralization_confirmed_signature = self._neutralization_physical_signature
                    self.state.command_uncertain_mqtt_active = False
                    self.state.command_uncertain_mqtt_reason = ""
                    self.state.command_uncertain_mqtt_status = ""
                    self.state.command_uncertain_mqtt_target_w = 0
                    self.state.command_uncertain_mqtt_since_epoch = None
                    self.state.command_uncertain_mqtt_since_time = "-"
                if was_mismatch:
                    self.state.add_event("Zendure-Neutralisierung physisch wiederhergestellt")
                return
            elapsed_s = max(0, int(now - float(start_epoch)))
            timeout_s = max(5, int(cfg.get("COMMAND_NEUTRALIZATION_TIMEOUT_SECONDS", 30) or 30))
            if elapsed_s < timeout_s:
                self._set_command_effect_state(
                    "COMMAND_NEUTRALIZATION_PENDING",
                    f"Neutralisierung '{reason}' wird geprüft: {actual_text}; {elapsed_s}/{timeout_s} s.",
                    "NEUTRALIZATION_OBSERVING",
                )
                return
            self._mark_mismatch(target=0, actual_text=actual_text, elapsed_s=elapsed_s, tolerance_w=absolute_tolerance_w, neutral=True)
            retry_s = max(5, int(cfg.get("COMMAND_RESYNC_COOLDOWN_SECONDS", 120) or 120))
            if now - self._neutralization_last_resend_epoch >= retry_s:
                if self._resync_permitted(0, "RESYNC_AFTER_NEUTRALIZATION_MISMATCH", cfg, confirmed_mismatch=True):
                    self._force_resend_signed_target(0, f"RESYNC_AFTER_NEUTRALIZATION_MISMATCH_{elapsed_s}s")
                    self._neutralization_last_resend_epoch = now
            return

        if signed_actual is None and magnitude >= threshold_w:
            self._reset_charge_acceptance_episode()
            if self._command_effect_telemetry_pause_epoch is None:
                self._command_effect_telemetry_pause_epoch = now
            category = (
                "COMMAND_POWER_DIRECTION_CONFLICT"
                if observation["direction"] == "CONFLICT"
                else "COMMAND_POWER_DIRECTION_AMBIGUOUS"
            )
            with self.state.lock:
                # Loss of directional observability is not physical recovery.
                # Preserve any already confirmed mismatch until a later
                # independent observation proves the desired state.
                self.state.command_lifecycle_state = "TELEMETRY_UNCERTAIN"
                self.state.command_effect_category = category
                self.state.command_effect_reason = (
                    f"Leistungsbetrag {magnitude} W ist sichtbar, die physische Richtung ist "
                    f"{observation['direction']} ({observation['reason']}). Die Sollrichtung wird nicht als Beweis verwendet."
                )
                self.state.command_effect_confirmed = False
            return

        if desired_intent not in {INTENT_CHARGE, INTENT_DISCHARGE} or target == 0:
            self._command_effect_watch_intent = INTENT_IDLE
            self._command_effect_watch_target = 0
            self._command_effect_watch_start_epoch = None
            self._command_tracking_mismatch_start_epoch = None
            with self.state.lock:
                self._clear_command_not_effective_locked()
                self.state.command_lifecycle_state = "IDLE"
                self.state.command_effect_category = "COMMAND_IDLE"
                self.state.command_effect_reason = "Kein aktiver Command-Effect-Watch."
                self.state.command_effect_confirmed = False
            return

        min_target_w = max(0, int(cfg.get("COMMAND_EFFECT_MIN_TARGET_W", 120) or 120))
        if abs(target) < min_target_w:
            self._reset_charge_acceptance_episode()
            self._command_effect_watch_intent = desired_intent
            self._command_effect_watch_target = target
            self._command_effect_watch_start_epoch = None
            self._command_tracking_mismatch_start_epoch = None
            with self.state.lock:
                self._clear_command_not_effective_locked()
                self.state.command_lifecycle_state = "ACTIVE_BELOW_DIAGNOSTIC_THRESHOLD"
                self.state.command_effect_category = "COMMAND_BELOW_DIAGNOSTIC_THRESHOLD"
                self.state.command_effect_reason = f"Sollwert {target:+d} W liegt unter der Diagnosegrenze {min_target_w} W; Wirkung nicht belastbar bewertet."
                self.state.command_effect_confirmed = False
            return

        if (
            self._command_effect_watch_intent == INTENT_IDLE
            and self._command_effect_watch_start_epoch is not None
            and self._command_effect_watch_target != 0
            and intent_for_signed_target(self._command_effect_watch_target) == desired_intent
        ):
            self._command_effect_watch_intent = desired_intent

        if desired_intent != self._command_effect_watch_intent:
            self._command_effect_watch_intent = desired_intent
            self._command_effect_watch_start_epoch = now
            self._command_tracking_mismatch_start_epoch = None
            with self.state.lock:
                self._clear_command_not_effective_locked()
                if recovery_resync_sent:
                    self.state.command_lifecycle_state = "RECOVERY_VERIFYING"
                    self.state.command_effect_category = "COMMAND_RECOVERY_VERIFYING"
                    self.state.command_effect_reason = "Full-State-Kommandoabgleich ausgeführt; Richtungsreaktion und Sollwerttracking werden geprüft."
                else:
                    self.state.command_lifecycle_state = "ACTIVE_OBSERVING"
                    self.state.command_effect_category = "COMMAND_PENDING"
                    self.state.command_effect_reason = f"Neuer {desired_intent}-Intent; Reaktionszeit läuft."
        elif self._command_effect_watch_start_epoch is None:
            # Compatibility with tests/old in-memory state that predate the intent field.
            self._command_effect_watch_start_epoch = now
        self._command_effect_watch_target = target

        same_direction = (
            signed_actual is not None
            and ((target > 0 and int(signed_actual) >= threshold_w) or (target < 0 and int(signed_actual) <= -threshold_w))
        )
        tracking = same_direction and abs(int(target) - int(signed_actual)) <= tolerance_w
        if target > 0:
            reference_w, command_snapshot = self._confirmed_charge_reference(cfg, target)
        else:
            reference_w, command_snapshot = 0, self._command_state_snapshot(cfg)
            with self.state.lock:
                self.state.command_effect_reference_w = 0
        timeout_s = max(10, int(cfg.get("COMMAND_EFFECT_TIMEOUT_SECONDS", 90) or 90))
        resend_s = max(timeout_s, int(cfg.get("COMMAND_EFFECT_FORCE_RESEND_SECONDS", 120) or 120))

        if tracking:
            with self.state.lock:
                tracking_soc = self.state.battery_soc
            tracking_high_soc = bool(
                target > 0
                and reference_w >= min_target_w
                and tracking_soc is not None
                and float(tracking_soc) >= float(int(cfg.get("MAX_SOC_PERCENT", 100) or 100) - 10)
            )
            if tracking_high_soc:
                observed_tracking_w = max(0, int(signed_actual or 0))
                previous_positive = self._charge_acceptance_last_positive_w
                if previous_positive is not None and observed_tracking_w <= previous_positive - 10:
                    self._charge_acceptance_taper_steps += 1
                self._charge_acceptance_last_positive_w = observed_tracking_w
                self._charge_acceptance_zero_since_epoch = None
                self._charge_acceptance_zero_cycles = 0
            else:
                self._reset_charge_acceptance_episode()
            was_mismatch = bool(self.state.command_not_effective_active)
            self._command_tracking_mismatch_start_epoch = None
            self._command_effect_watch_start_epoch = None
            with self.state.lock:
                self._clear_command_not_effective_locked()
                self.state.command_uncertain_mqtt_active = False
                self.state.command_uncertain_mqtt_reason = ""
                self.state.command_uncertain_mqtt_status = ""
                self.state.command_uncertain_mqtt_target_w = 0
                self.state.command_uncertain_mqtt_since_epoch = None
                self.state.command_uncertain_mqtt_since_time = "-"
                self.state.command_lifecycle_state = "RECOVERED" if was_mismatch else "ACTIVE_EFFECTIVE"
                self.state.command_effect_category = "COMMAND_TARGET_TRACKING_EFFECTIVE"
                self.state.command_effect_reason = f"Soll {target:+d} W und unabhängige Istbeobachtung {int(signed_actual):+d} W liegen innerhalb {tolerance_w} W."
                confirmation_is_new = not bool(self.state.command_effect_confirmed)
                self.state.command_effect_confirmed = True
                if confirmation_is_new:
                    self.state.command_effect_confirmed_time = datetime.now().strftime("%H:%M:%S")
                self.state.command_effect_confirmed_reason = self.state.command_effect_reason
            if was_mismatch:
                self.state.add_event("Zendure-Kommandowirkung wiederhergestellt")
            return

        # RC14: High-SOC charge acceptance is evaluated against the fresh,
        # statically confirmed device command state.  Exact equality with the
        # latest cloud-driven target is deliberately not required; the smaller
        # of current target and positive read-back limit is the reference.
        with self.state.lock:
            acceptance_state = str(self.state.charge_acceptance_state or "ok")
            acceptance_reason = str(self.state.charge_acceptance_reason or "-")
            battery_charge_w = int(self.state.zendure_battery_charge_power_w or 0)
            battery_discharge_w = int(self.state.zendure_battery_discharge_power_w or 0)
            soc_percent = self.state.battery_soc
            current_grid_power = float(self.state.grid_power or 0.0)
        previous_charge_soc = self._command_effect_last_charge_soc
        soc_non_falling = bool(
            soc_percent is not None
            and (previous_charge_soc is None or float(soc_percent) >= float(previous_charge_soc) - 1.0)
        )
        if target > 0 and soc_percent is not None:
            self._command_effect_last_charge_soc = float(soc_percent)
        elif target <= 0:
            self._command_effect_last_charge_soc = None

        max_soc_percent = int(cfg.get("MAX_SOC_PERCENT", 100) or 100)
        high_soc = bool(
            soc_percent is not None
            and float(soc_percent) >= float(max_soc_percent - 10)
        )
        static_charge_state_confirmed = bool(
            desired_intent == INTENT_CHARGE
            and reference_w >= min_target_w
            and command_snapshot.get("complete")
            and command_snapshot.get("smart_mode") == 1
            and command_snapshot.get("ac_mode") == "Input mode"
            and int(command_snapshot.get("output_limit_w") or 0) == 0
        )
        no_battery_discharge = battery_discharge_w < 20
        no_direction_conflict = observation.get("direction") not in {"DISCHARGE", "CONFLICT"}
        common_acceptance_invariants = bool(
            target > 0
            and high_soc
            and static_charge_state_confirmed
            and soc_non_falling
            and no_battery_discharge
            and no_direction_conflict
            and acceptance_state in {"limited", "not_accepting"}
        )

        observed_charge_w = max(
            0,
            int(signed_actual) if signed_actual is not None and int(signed_actual) > 0 else 0,
            battery_charge_w,
        )
        if common_acceptance_invariants and observed_charge_w >= 20:
            previous_positive = self._charge_acceptance_last_positive_w
            if previous_positive is not None and observed_charge_w <= previous_positive - 10:
                self._charge_acceptance_taper_steps += 1
            self._charge_acceptance_last_positive_w = observed_charge_w
            self._charge_acceptance_zero_since_epoch = None
            self._charge_acceptance_zero_cycles = 0
        elif common_acceptance_invariants and observed_charge_w < 20:
            if self._charge_acceptance_zero_since_epoch is None:
                self._charge_acceptance_zero_since_epoch = now
                self._charge_acceptance_zero_cycles = 1
            else:
                self._charge_acceptance_zero_cycles += 1
        else:
            self._reset_charge_acceptance_episode()

        limited_while_charging = bool(
            common_acceptance_invariants
            and observation.get("direction") == "CHARGE"
            and signed_actual is not None
            and int(signed_actual) >= 20
            and battery_charge_w >= 20
        )

        zero_elapsed_s = (
            max(0.0, now - float(self._charge_acceptance_zero_since_epoch))
            if self._charge_acceptance_zero_since_epoch is not None else 0.0
        )
        at_or_above_max = bool(
            soc_percent is not None and float(soc_percent) >= float(max_soc_percent)
        )
        below_max_independent_support = bool(
            current_grid_power <= -max(80, int(cfg.get("DEADBAND_W", 80) or 80))
            or self._charge_acceptance_taper_steps >= 2
            or zero_elapsed_s >= 10.0
        )
        zero_not_accepting_candidate = bool(
            common_acceptance_invariants
            and observation.get("direction") == "NEUTRAL"
            and observed_charge_w < 20
            and battery_charge_w < 20
            and (
                acceptance_state == "not_accepting"
                or (not at_or_above_max and acceptance_state == "limited" and self._charge_acceptance_taper_steps >= 2)
            )
            and (at_or_above_max or below_max_independent_support)
        )
        zero_not_accepting_confirmed = bool(
            zero_not_accepting_candidate
            and self._charge_acceptance_zero_cycles >= 3
            and zero_elapsed_s >= 6.0
        )

        if zero_not_accepting_candidate and not zero_not_accepting_confirmed:
            # A short, bounded confirmation window prevents a known BMS stop at
            # Max-SOC from entering the 90/120-s mismatch/resync chain.
            self._command_tracking_mismatch_start_epoch = None
            self._command_effect_watch_start_epoch = now
            with self.state.lock:
                self._clear_command_not_effective_locked()
                self.state.command_lifecycle_state = "ACTIVE_ACCEPTANCE_VERIFYING"
                self.state.command_effect_category = "COMMAND_PENDING"
                self.state.command_effect_reason = (
                    f"HIGH_SOC_NOT_ACCEPTING wird bestätigt: Referenz +{reference_w} W, "
                    f"netzseitig {actual_text}, Batterie +{battery_charge_w} W; "
                    f"{self._charge_acceptance_zero_cycles}/3 Zyklen, {zero_elapsed_s:.1f}/6.0 s."
                )
                self.state.command_effect_confirmed = False
            return

        if limited_while_charging or zero_not_accepting_confirmed:
            was_mismatch = bool(self.state.command_not_effective_active)
            self._command_tracking_mismatch_start_epoch = None
            self._command_effect_watch_start_epoch = now
            subtype = "HIGH_SOC_CHARGE_LIMITED" if limited_while_charging else "HIGH_SOC_NOT_ACCEPTING"
            with self.state.lock:
                self._clear_command_not_effective_locked()
                if was_mismatch:
                    self.state.command_mismatch_resolution = "MISMATCH_RECLASSIFIED_AS_CHARGE_ACCEPTANCE_LIMITED"
                self.state.command_lifecycle_state = "ACTIVE_ACCEPTANCE_LIMITED"
                self.state.command_effect_category = "COMMAND_CHARGE_ACCEPTANCE_LIMITED"
                self.state.command_effect_reason = (
                    f"{subtype}: statischer Lade-Command-State und Referenz +{reference_w} W sind bestätigt; "
                    f"netzseitig {actual_text}, Batterie +{battery_charge_w} W. {acceptance_reason}"
                )
                self.state.command_effect_confirmed = False
            if was_mismatch:
                self.state.add_event("Kommando-Mismatch als geräteseitige High-SOC-Ladebegrenzung reklassifiziert")
            return

        if same_direction:
            if self._command_tracking_mismatch_start_epoch is None:
                self._command_tracking_mismatch_start_epoch = now
            mismatch_start = self._command_tracking_mismatch_start_epoch
            elapsed_s = max(0, int(now - float(mismatch_start)))
            if elapsed_s < timeout_s:
                with self.state.lock:
                    self._clear_command_not_effective_locked()
                    self.state.command_lifecycle_state = "ACTIVE_OBSERVING"
                    self.state.command_effect_category = "COMMAND_PARTIALLY_EFFECTIVE"
                    self.state.command_effect_reason = (
                        f"Richtung reagiert, Sollwerttracking noch unzureichend: Soll {target:+d} W, Ist {int(signed_actual):+d} W; "
                        f"{elapsed_s}/{timeout_s} s."
                    )
                    self.state.command_effect_confirmed = False
                return
            self._mark_mismatch(target=target, actual_text=actual_text, elapsed_s=elapsed_s, tolerance_w=tolerance_w)
            mismatch_elapsed = elapsed_s
        else:
            start = self._command_effect_watch_start_epoch or now
            elapsed_s = max(0, int(now - float(start)))
            if elapsed_s < timeout_s:
                with self.state.lock:
                    self._clear_command_not_effective_locked()
                    if recovery_resync_sent:
                        self.state.command_lifecycle_state = "RECOVERY_VERIFYING"
                        self.state.command_effect_category = "COMMAND_RECOVERY_VERIFYING"
                        self.state.command_effect_reason = (
                            f"Full-State-Kommandoabgleich ausgeführt; Soll {target:+d} W, Istbeobachtung {actual_text}; "
                            f"Richtungsreaktion {elapsed_s}/{timeout_s} s ausstehend."
                        )
                    else:
                        self.state.command_lifecycle_state = "ACTIVE_OBSERVING"
                        self.state.command_effect_category = "COMMAND_PENDING"
                        self.state.command_effect_reason = (
                            f"Soll {target:+d} W, Istbeobachtung {actual_text}; Richtungsreaktion {elapsed_s}/{timeout_s} s ausstehend."
                        )
                    self.state.command_effect_confirmed = False
                return
            self._mark_mismatch(target=target, actual_text=actual_text, elapsed_s=elapsed_s, tolerance_w=tolerance_w)
            mismatch_elapsed = elapsed_s

        if now - self._last_command_effect_log_epoch >= 120:
            self._last_command_effect_log_epoch = now
            self.log(f"[COMMAND_EFFECT] category=COMMAND_MISMATCH_CONFIRMED target={target}W actual={actual_text} elapsed_s={mismatch_elapsed} mqtt={status}")

        if mismatch_elapsed >= resend_s and now - self._command_effect_last_resend_epoch >= max(1, resend_s):
            if self._resync_permitted(target, "RESYNC_AFTER_CONFIRMED_MISMATCH", cfg, confirmed_mismatch=True):
                self._force_resend_signed_target(target, f"RESYNC_AFTER_CONFIRMED_MISMATCH_{mismatch_elapsed}s")
                self._command_effect_last_resend_epoch = now

    def _store_signed_target(self, signed_target_w: int, reason: str, path: str, action_prefix: str) -> None:
        signed_target_w = int(signed_target_w or 0)
        input_power = max(0, signed_target_w)
        output_power = max(0, -signed_target_w)
        with self.state.lock:
            self.state.last_input_power = input_power
            self.state.last_output_power = output_power
            self.state.current_target_power = max(input_power, output_power)
            self.state.last_target_after_ramp = max(input_power, output_power)
            self.state.control_reason = reason
            self.state.technical_control_path = path
            self.state.last_control_action = f"{action_prefix} -> {signed_target_w} W"

    def cross_charge_guard_corrects_existing_target(self, cfg: Dict[str, Any]) -> bool:
        """Reduce an already active AUTO/HOLD target when the second battery moves opposite."""
        with self.state.lock:
            if self.state.last_input_power > 0 and self.state.last_output_power <= 0:
                current = int(self.state.last_input_power)
            elif self.state.last_output_power > 0 and self.state.last_input_power <= 0:
                current = -int(self.state.last_output_power)
            else:
                current = 0
        correction = self._apply_symmetric_cross_charge_limit(cfg, current)
        if not correction.get("active") or int(correction.get("target", current)) == current:
            return False
        new_target = int(correction["target"])
        new_target = self._publish_signed_target(new_target, force_zero=(new_target == 0), reason=("CROSS_CHARGE_NEUTRALIZATION" if new_target == 0 else "CROSS_CHARGE_HOLD_CORRECTION"))
        self._store_signed_target(
            new_target,
            correction.get("reason") or "Cross-Charge-Schutz aktiv",
            "GRID -> CROSS_CHARGE -> HOLD_CORRECTED",
            "CROSS_CHARGE",
        )
        self.state.set_mode("HOLD" if new_target == 0 else ("CHARGE" if new_target > 0 else "DISCHARGE"))
        return True


    def _rest_surplus_max_charge_w(self, cfg: Dict[str, Any]) -> Optional[int]:
        value = self._optional_int(cfg.get("SECOND_BATTERY_MAX_CHARGE_POWER_W"))
        return value if value is not None and value > 0 else None

    def _cfg_float(self, cfg: Dict[str, Any], key: str, default: float) -> float:
        try:
            value = cfg.get(key, default)
            if value is None or (isinstance(value, str) and value.strip() == ""):
                return float(default)
            return float(value)
        except Exception:
            return float(default)

    def _cfg_optional_w(self, cfg: Dict[str, Any], key: str) -> Optional[int]:
        value = self._optional_int(cfg.get(key))
        return value if value is not None and value >= 0 else None

    def _profile_clock_minutes(self) -> int:
        now = datetime.now()
        return now.hour * 60 + now.minute

    @staticmethod
    def _s3_clock_minute(value: Any, fallback: int) -> int:
        """S3 validated HH:MM; retain V17 compatible fallback for legacy files."""
        try:
            hour, minute = (int(part) for part in str(value).split(":"))
            if not (0 <= hour <= 23 and 0 <= minute <= 59):
                raise ValueError("invalid clock")
            return hour * 60 + minute
        except (ValueError, TypeError):
            return fallback

    @staticmethod
    def _s3_calendar_parallel(today_mmdd: str, start: str, end: str) -> bool:
        """Inclusive recurring seasonal interval, including windows over New Year."""
        if start <= end:
            return start <= today_mmdd <= end
        return today_mmdd >= start or today_mmdd <= end

    def _s3_season_policy(self, cfg: Dict[str, Any]) -> Dict[str, Any]:
        """Opt-in seasonal policy: pre-S3 installs are ALWAYS legacy parallel."""
        requested = str(cfg.get("HARVEST_SEASON_MODE", "sma_priority") or "sma_priority")
        enabled = cfg.get("HARVEST_SEASON_POLICY_ENABLED") is True
        if not enabled:
            return {"requested": requested, "effective": "legacy_parallel", "enabled": False}
        if requested == "parallel":
            effective = "parallel"
        elif requested == "sma_priority":
            effective = "sma_priority"
        elif requested == "calendar":
            a = str(cfg.get("HARVEST_SEASON_PARALLEL_START_MM_DD") or "")
            b = str(cfg.get("HARVEST_SEASON_PARALLEL_END_MM_DD") or "")
            try:
                from datetime import date
                # Validate strictly: no 29 February boundaries and no malformed month/day.
                if not a or not b or a.endswith("02-29") or b.endswith("02-29"):
                    raise ValueError("missing/invalid seasonal boundary")
                for value in (a, b):
                    if date.fromisoformat(f"2025-{value}").strftime("%m-%d") != value:
                        raise ValueError("invalid seasonal boundary")
                effective = "parallel" if self._s3_calendar_parallel(datetime.now().strftime("%m-%d"), a, b) else "sma_priority"
            except (ValueError, TypeError):
                effective = "invalid_fallback_parallel"
        else:
            effective = "invalid_fallback_parallel"
        return {"requested": requested, "effective": effective, "enabled": enabled}

    def _harvest_time_profile(self, cfg: Dict[str, Any]) -> Dict[str, Any]:
        """S3 time/confirm settings consume existing defaults without silent policy changes."""
        default_share = self._cfg_float(cfg, "HARVEST_PRIMARY_CHARGE_TARGET_SHARE_MIDDAY", 0.50)
        default_confirm = int(cfg.get("HARVEST_HIGH_SMA_SOC_ENTRY_CONFIRM_SECONDS", 30) or 30)
        if not bool(cfg.get("HARVEST_HIGH_SMA_SOC_TIME_PROFILE_ENABLED", True)):
            return {"name": "default", "share": default_share, "reserve_w": 0, "entry_confirm_s": default_confirm}
        defaults = (570, 690, 870, 1080)
        keys = ("HARVEST_HIGH_SMA_SOC_PROFILE_START_TIME", "HARVEST_HIGH_SMA_SOC_PROFILE_MIDDAY_START_TIME", "HARVEST_HIGH_SMA_SOC_PROFILE_AFTERNOON_START_TIME", "HARVEST_HIGH_SMA_SOC_PROFILE_END_TIME")
        bounds = tuple(self._s3_clock_minute(cfg.get(key), fallback) for key, fallback in zip(keys, defaults))
        if not (bounds[0] < bounds[1] < bounds[2] < bounds[3]):
            bounds = defaults
        minutes = self._profile_clock_minutes()
        if bounds[0] <= minutes < bounds[1]:
            return {"name": "morning", "share": self._cfg_float(cfg, "HARVEST_PRIMARY_CHARGE_TARGET_SHARE_MORNING", 0.60), "reserve_w": 0, "entry_confirm_s": int(cfg.get("HARVEST_HIGH_SMA_SOC_ENTRY_CONFIRM_MORNING_SECONDS", 60) or 60)}
        if bounds[1] <= minutes < bounds[2]:
            return {"name": "midday", "share": default_share, "reserve_w": 0, "entry_confirm_s": int(cfg.get("HARVEST_HIGH_SMA_SOC_ENTRY_CONFIRM_MIDDAY_SECONDS", 30) or 30)}
        if bounds[2] <= minutes < bounds[3]:
            return {"name": "afternoon", "share": self._cfg_float(cfg, "HARVEST_PRIMARY_CHARGE_TARGET_SHARE_AFTERNOON", 0.35), "reserve_w": 0, "entry_confirm_s": int(cfg.get("HARVEST_HIGH_SMA_SOC_ENTRY_CONFIRM_AFTERNOON_SECONDS", 15) or 15)}
        return {"name": "default", "share": default_share, "reserve_w": 0, "entry_confirm_s": default_confirm}

    def _primary_threshold_w(self, cfg: Dict[str, Any], absolute_key: str, ratio_key: str, fallback_ratio: float) -> int:
        max_charge = self._rest_surplus_max_charge_w(cfg) or 0
        explicit = self._cfg_optional_w(cfg, absolute_key)
        if explicit is not None and explicit > 0:
            return int(explicit)
        ratio = self._cfg_float(cfg, ratio_key, fallback_ratio)
        return max(0, int(round(max_charge * ratio))) if max_charge > 0 else 0

    def _rest_surplus_thresholds(self, cfg: Dict[str, Any]) -> Dict[str, Any]:
        max_charge = self._rest_surplus_max_charge_w(cfg) or 0
        margin = max(0, int(cfg.get("SECOND_BATTERY_CHARGE_SATURATION_MARGIN_W", 100) or 100))
        min_export = max(1, int(cfg.get("REST_SURPLUS_MIN_EXPORT_W", 80) or 80))
        entry_confirm_s = max(1, int(cfg.get("REST_SURPLUS_ENTRY_CONFIRM_SECONDS", 30) or 30))
        saturation = self._primary_threshold_w(cfg, "HARVEST_PRIMARY_CHARGE_NEAR_LIMIT_W", "HARVEST_PRIMARY_CHARGE_NEAR_LIMIT_RATIO", 0.95)
        if saturation <= 0 and max_charge > 0:
            saturation = max(0, max_charge - margin)
        critical_floor = self._primary_threshold_w(cfg, "HARVEST_PRIMARY_CHARGE_FLOOR_W", "HARVEST_PRIMARY_CHARGE_FLOOR_RATIO", 0.30)
        restart = self._primary_threshold_w(cfg, "HARVEST_PRIMARY_CHARGE_RESTART_W", "HARVEST_PRIMARY_CHARGE_RESTART_RATIO", 0.85)
        high_min_export = max(1, int(cfg.get("HARVEST_HIGH_SMA_SOC_MIN_EXPORT_W", 300) or 300))
        profile = self._harvest_time_profile(cfg)
        high_entry_confirm_s = max(1, int(profile.get("entry_confirm_s") or cfg.get("HARVEST_HIGH_SMA_SOC_ENTRY_CONFIRM_SECONDS", 30) or 30))
        return {
            "max_charge": max_charge,
            "margin": margin,
            "min_export": min_export,
            "entry_confirm_s": entry_confirm_s,
            "saturation": saturation,
            "critical_floor": critical_floor,
            "restart": restart,
            "high_enabled": bool(cfg.get("HARVEST_HIGH_SMA_SOC_ENABLED", True)),
            "high_enter_soc": float(cfg.get("HARVEST_HIGH_SMA_SOC_ENTER_PERCENT", 75) or 75),
            "high_exit_soc": float(cfg.get("HARVEST_HIGH_SMA_SOC_EXIT_PERCENT", 70) or 70),
            "high_min_export": high_min_export,
            "high_entry_confirm_s": high_entry_confirm_s,
            "high_hold_s": max(0, int(cfg.get("HARVEST_HIGH_SMA_SOC_HOLD_SECONDS", 180) or 180)),
            "full_soc": float(cfg.get("HARVEST_SMA_FULL_SOC_PERCENT", 98) or 98),
            "profile": profile,
        }

    def _reset_rest_surplus_harvest(self, reason: str) -> None:
        with self.state.lock:
            self.state.rest_surplus_harvest_active = False
            self.state.rest_surplus_harvest_eligible = False
            self.state.rest_surplus_entry_progress_s = 0.0
            self.state.rest_surplus_hold_remaining_s = 0.0
            self.state.harvest_limiter_reason = ""
            self.state.rest_surplus_exit_reason = str(reason or "")
            self.state.rest_surplus_harvest_reason = "NONE"
            self.state.rest_surplus_harvest_block_reason = str(reason or "")
            self.state.harvest_target_semantics = "NOT_APPLICABLE"
            self.state.harvest_reference_charge_w = 0.0
            self.state.harvest_reference_charge_source = "NONE"
            self.state.harvest_reference_charge_confidence = "NONE"
            self.state.harvest_reference_charge_age_s = None
            self.state.harvest_reference_charge_valid = False
            self.state.harvest_reference_fallback_reason = ""
            self.state.harvest_profile_reserve_w = 0.0
            self.state.harvest_candidate_delta_w = 0.0
            self.state.harvest_candidate_absolute_w = 0.0
            self.state.harvest_input_time_skew_s = None
            self.state.harvest_network_target_w = 0.0
            self.state.harvest_total_available_charge_w = 0.0
            self.state.harvest_primary_share_target_w = 0.0
            self.state.harvest_zendure_share_target_w = 0.0
            self.state.harvest_export_capture_target_w = 0.0
            self.state.harvest_target_selected_by = "NOT_APPLICABLE"
            self.state.harvest_s3_applicability = "NOT_APPLICABLE"
            self.state.harvest_s3_override_reason = ""
            self.state.harvest_calculation_branch = "NOT_APPLICABLE"
            self.state.harvest_entry_min_export_w = 0.0
            self.state.harvest_command_path_eligible = False
            self.state.harvest_command_path_block_reason = ""
        self._harvest_last_observation_token = None
        self._harvest_last_observation_monotonic = None

    def _update_harvest_capacity_diagnostics(self, cfg: Dict[str, Any]) -> None:
        with self.state.lock:
            timeout = cfg.get("SECOND_BATTERY_STALE_TIMEOUT_SECONDS", cfg.get("EVCC_STALE_TIMEOUT_SECONDS", 30)) or 30
            primary_soc = self.state.primary_property_value("soc", timeout)
            primary_capacity = self.state.primary_property_value("capacity", timeout)
            zendure_soc = self.state.battery_soc
        zendure_capacity = 0.0
        try:
            zendure_capacity_wh = cfg.get("ZENDURE_BATTERY_CAPACITY_WH")
            if zendure_capacity_wh not in (None, ""):
                zendure_capacity = max(0.0, float(zendure_capacity_wh) / 1000.0)
        except Exception:
            zendure_capacity = 0.0
        max_soc = self._cfg_float(cfg, "MAX_SOC_PERCENT", 100.0)
        primary_remaining = None
        zendure_remaining = None
        try:
            if primary_capacity is not None and primary_soc is not None:
                primary_remaining = max(0.0, float(primary_capacity) * max(0.0, max_soc - float(primary_soc)) / 100.0)
        except Exception:
            primary_remaining = None
        try:
            if zendure_capacity > 0 and zendure_soc is not None:
                zendure_remaining = max(0.0, float(zendure_capacity) * max(0.0, max_soc - float(zendure_soc)) / 100.0)
        except Exception:
            zendure_remaining = None
        with self.state.lock:
            self.state.harvest_capacity_mode = str(cfg.get("HARVEST_CAPACITY_WEIGHTING_MODE", "diagnostic") or "diagnostic")
            self.state.primary_remaining_capacity_kwh = primary_remaining
            self.state.zendure_remaining_capacity_kwh = zendure_remaining

    def update_rest_surplus_harvest_state(self, cfg: Dict[str, Any], grid_power: float) -> None:
        """Update Entry/Stay diagnostics for Basis- and High-SOC Restüberschuss-Ernte."""
        thresholds = self._rest_surplus_thresholds(cfg)
        profile = thresholds.get("profile") or {}
        season = self._s3_season_policy(cfg)
        export_w = max(0.0, -float(grid_power or 0.0))
        self._update_harvest_capacity_diagnostics(cfg)
        with self.state.lock:
            second_power = float(self.state.sma_battery_display_power or 0.0)
            second_soc = self.state.primary_property_value("soc", cfg.get("SECOND_BATTERY_STALE_TIMEOUT_SECONDS", cfg.get("EVCC_STALE_TIMEOUT_SECONDS", 30)) or 30)
            second_valid = bool(self.state.second_battery_data_valid and self.state.second_battery_data_fresh)
            zendure_soc = self.state.battery_soc
            active = bool(self.state.rest_surplus_harvest_active)
            current_reason = self.state.rest_surplus_harvest_reason or "NONE"
        # RC17: the strategic total T is only valid after an independent
        # Zendure AC reference has been validated in the target calculation.
        # Never substitute last_input_power or another desired/read-back value.
        charge_pressure = 0.0

        with self.state.lock:
            self.state.second_battery_charge_pressure_w = round(charge_pressure, 1)
            self.state.second_battery_charge_saturation_threshold_w = float(thresholds["saturation"])
            self.state.rest_surplus_export_w = round(export_w, 1)
            self.state.harvest_primary_floor_w = float(thresholds["critical_floor"])
            self.state.harvest_primary_restart_w = float(thresholds["restart"])
            self.state.harvest_primary_near_limit_w = float(thresholds["saturation"])
            self.state.harvest_primary_target_share = float(profile.get("share", 0.50) or 0.50)
            self.state.rest_surplus_harvest_profile = str(profile.get("name", "default") or "default")
            self.state.harvest_season_requested = season["requested"]
            self.state.harvest_season_effective = season["effective"]
            self.state.harvest_profile_confirm_s = float(profile.get("entry_confirm_s", 0.0) or 0.0)
            self.state.harvest_target_semantics = "NOT_APPLICABLE"
            self.state.harvest_reference_charge_w = 0.0
            self.state.harvest_reference_charge_source = "NONE"
            self.state.harvest_reference_charge_confidence = "NONE"
            self.state.harvest_reference_charge_age_s = None
            self.state.harvest_reference_charge_valid = False
            self.state.harvest_reference_fallback_reason = ""
            self.state.harvest_profile_reserve_w = 0.0
            self.state.harvest_candidate_delta_w = 0.0
            self.state.harvest_candidate_absolute_w = 0.0
            self.state.harvest_input_time_skew_s = None
            self.state.harvest_network_target_w = 0.0
            self.state.harvest_total_available_charge_w = 0.0
            self.state.harvest_primary_share_target_w = 0.0
            self.state.harvest_zendure_share_target_w = 0.0
            self.state.harvest_export_capture_target_w = 0.0
            self.state.harvest_target_selected_by = "NOT_APPLICABLE"
            self.state.harvest_s3_applicability = "NOT_APPLICABLE"
            self.state.harvest_s3_override_reason = ""
            self.state.harvest_calculation_branch = "NOT_APPLICABLE"
            self.state.harvest_entry_min_export_w = 0.0
            self.state.harvest_command_path_eligible = False
            self.state.harvest_command_path_block_reason = ""

        if not bool(cfg.get("REST_SURPLUS_HARVEST_ENABLED", False)):
            self._reset_rest_surplus_harvest("DISABLED")
            return
        if thresholds["max_charge"] <= 0:
            self._reset_rest_surplus_harvest("MISSING_SECOND_BATTERY_MAX_CHARGE_POWER")
            return
        if not cross_charge_enabled(cfg):
            self._reset_rest_surplus_harvest("CROSS_CHARGE_DISABLED")
            return
        if not second_valid:
            self._reset_rest_surplus_harvest("SECOND_BATTERY_DATA_INVALID")
            return
        if zendure_soc is None or float(zendure_soc) >= float(cfg.get("MAX_SOC_PERCENT", 100)):
            self._reset_rest_surplus_harvest("MAX_SOC_LIMIT")
            return
        if not self.state.mqtt_connected and cfg.get("MQTT_DISCONNECTED_SAFE_STATE", False):
            self._reset_rest_surplus_harvest("MQTT_DISCONNECTED")
            return

        soc_ok = second_soc is not None and float(second_soc) >= float(thresholds["high_enter_soc"])
        soc_stay_ok = second_soc is not None and float(second_soc) >= float(thresholds["high_exit_soc"])
        full_soc = second_soc is not None and float(second_soc) >= float(thresholds["full_soc"])

        near_limit = bool(second_power >= thresholds["saturation"] and export_w >= thresholds["min_export"])
        high_soc_parallel = bool(
            thresholds["high_enabled"]
            and soc_ok
            and (export_w >= thresholds["high_min_export"] or second_power >= thresholds["restart"])
            and second_power >= thresholds["critical_floor"]
        )
        full_or_idle = bool(
            thresholds["high_enabled"]
            and full_soc
            and export_w >= thresholds["high_min_export"]
        )

        eligible_now = bool(near_limit or high_soc_parallel or full_or_idle)
        if full_or_idle:
            reason = "SMA_FULL_OR_IDLE"
        elif near_limit and high_soc_parallel:
            reason = "HIGH_SMA_SOC_SMA_NEAR_LIMIT"
        elif high_soc_parallel:
            reason = "HIGH_SMA_SOC"
        elif near_limit:
            reason = "SMA_NEAR_LIMIT"
        else:
            reason = "NONE"

        entry_confirm_s = thresholds["high_entry_confirm_s"] if reason in {"HIGH_SMA_SOC", "HIGH_SMA_SOC_SMA_NEAR_LIMIT", "SMA_FULL_OR_IDLE"} else thresholds["entry_confirm_s"]
        nominal_step_s = max(1.0, float(cfg.get("INTERVAL_SECONDS", 3) or 3))
        grid_timeout_key = "SMA_ENERGY_METER_STALE_TIMEOUT_SECONDS" if str(cfg.get("GRID_METER_SOURCE", "shelly_http")) == "sma_energy_meter_udp" else "SHELLY_STALE_TIMEOUT_SECONDS"
        continuity_timeout_s = max(1.0, min(
            float(cfg.get(grid_timeout_key, 15) or 15),
            float(cfg.get("SECOND_BATTERY_STALE_TIMEOUT_SECONDS", cfg.get("EVCC_STALE_TIMEOUT_SECONDS", 30)) or 30),
        ))
        now_monotonic = time.monotonic()
        with self.state.lock:
            observation_token = (self.state.observation_sample_token("grid", now_monotonic=now_monotonic),
                                 self.state.observation_sample_token("primary", now_monotonic=now_monotonic))
        observation_complete = observation_token[0] is not None and observation_token[1] is not None
        distinct_observation = observation_complete and observation_token != self._harvest_last_observation_token
        elapsed_observation_s = 0.0
        continuity_broken = False
        if distinct_observation:
            if self._harvest_last_observation_monotonic is None:
                elapsed_observation_s = nominal_step_s
            else:
                elapsed_observation_s = max(0.0, now_monotonic - self._harvest_last_observation_monotonic)
                continuity_broken = elapsed_observation_s > continuity_timeout_s
            self._harvest_last_observation_token = observation_token
            self._harvest_last_observation_monotonic = now_monotonic

        with self.state.lock:
            self.state.rest_surplus_harvest_eligible = eligible_now
            self.state.rest_surplus_harvest_reason = reason if eligible_now or active else "NONE"
            self.state.rest_surplus_harvest_block_reason = "" if eligible_now else ("SOC_BELOW_EXIT" if active and not soc_stay_ok else "NOT_ELIGIBLE")
            if eligible_now:
                if distinct_observation:
                    if continuity_broken:
                        self.state.rest_surplus_entry_progress_s = min(float(entry_confirm_s), nominal_step_s)
                    else:
                        self.state.rest_surplus_entry_progress_s = min(float(entry_confirm_s), float(self.state.rest_surplus_entry_progress_s or 0.0) + elapsed_observation_s)
                self.state.rest_surplus_hold_remaining_s = float(thresholds["high_hold_s"])
                if self.state.rest_surplus_entry_progress_s >= entry_confirm_s:
                    self.state.rest_surplus_harvest_active = True
                    self.state.rest_surplus_exit_reason = ""
                    self.state.rest_surplus_harvest_reason = reason
            elif active and soc_stay_ok and float(self.state.rest_surplus_hold_remaining_s or 0.0) > 0.0:
                # Hold time advances only when a new source observation arrives.
                # A long host/process stall is not credited as a block of many
                # independent observations; the first fresh observation after a
                # broken continuity consumes only one nominal interval.
                if distinct_observation:
                    hold_elapsed_s = nominal_step_s if continuity_broken else elapsed_observation_s
                    self.state.rest_surplus_hold_remaining_s = max(
                        0.0,
                        float(self.state.rest_surplus_hold_remaining_s or 0.0) - hold_elapsed_s,
                    )
                self.state.rest_surplus_harvest_reason = current_reason if current_reason != "NONE" else "EXPORT_HOLD"
                self.state.rest_surplus_harvest_block_reason = "EXPORT_HOLD"
            elif active and not soc_stay_ok:
                self.state.rest_surplus_harvest_active = False
                self.state.rest_surplus_entry_progress_s = 0.0
                self.state.rest_surplus_hold_remaining_s = 0.0
                self.state.harvest_limiter_reason = ""
                self.state.rest_surplus_exit_reason = "HIGH_SMA_SOC_EXIT"
                self.state.rest_surplus_harvest_reason = "NONE"
            elif active:
                if thresholds.get("high_enabled"):
                    self.state.rest_surplus_harvest_reason = current_reason if current_reason != "NONE" else "EXPORT_HOLD"
                    self.state.rest_surplus_harvest_block_reason = "PRIMARY_BAND_LIMIT"
                else:
                    self.state.rest_surplus_harvest_reason = current_reason
                    self.state.rest_surplus_harvest_block_reason = "NOT_ELIGIBLE"
            elif not active:
                if distinct_observation:
                    if continuity_broken:
                        self.state.rest_surplus_entry_progress_s = 0.0
                    else:
                        self.state.rest_surplus_entry_progress_s = max(0.0, float(self.state.rest_surplus_entry_progress_s or 0.0) - elapsed_observation_s)
                self.state.harvest_limiter_reason = ""

    def _rest_surplus_is_active(self) -> bool:
        with self.state.lock:
            return bool(self.state.rest_surplus_harvest_active)


    def _harvest_command_path_diagnostics(self) -> Tuple[bool, str]:
        """Return command-path readiness for diagnostics only.

        RC17 deliberately does not add a second control gate.  The existing
        command pipeline remains authoritative for publish/recovery decisions.
        """
        with self.state.lock:
            mqtt_connected = bool(self.state.mqtt_connected)
            command_path_valid = bool(self.state.mqtt_command_path_valid)
            command_path_reason = str(self.state.mqtt_command_path_validity_reason or "")
            flash_active = bool(self.state.zendure_flash_protection_active)
            flash_reason = str(self.state.zendure_flash_protection_reason or "")
            state_complete = bool(self.state.zendure_command_state_complete)
            state_reason = str(self.state.zendure_command_state_reason or "")
            gate_state = str(self.state.command_state_gate_state or "")

        if self._direct_http():
            command_path_valid = mqtt_connected = True
        if not mqtt_connected:
            return False, "MQTT_DISCONNECTED"
        if not command_path_valid:
            return False, command_path_reason or "MQTT_COMMAND_PATH_INVALID"
        if not flash_active:
            return False, flash_reason or "FLASH_PROTECTION_NOT_CONFIRMED"
        if not state_complete:
            return False, state_reason or "COMMAND_STATE_INCOMPLETE"
        if gate_state not in {"", COMMAND_GATE_READY}:
            return False, gate_state
        return True, ""

    @staticmethod
    def _fast_capture_mode(cfg: Dict[str, Any]) -> str:
        value = str(cfg.get("HARVEST_FAST_CAPTURE_MODE", "off") or "off").strip().lower()
        return value if value in {"off", "shadow", "active"} else "off"

    def _fast_capture_effective_zendure_limit_w(self, cfg: Dict[str, Any]) -> int:
        config_limit = max(0, int(cfg.get("MAX_CHARGE_POWER_W", 0) or 0))
        if config_limit <= 0:
            return 0
        max_age_s = max(5.0, float(cfg.get("ZENDURE_COMMAND_STATE_FRESH_SECONDS", 30) or 30))
        cap = self._device_cap_for_direction(self._command_state_snapshot(cfg), True)
        if cap["blocking"]:
            return 0
        now, mono = time.time(), time.monotonic()
        with self.state.lock:
            device_limit = self.state.zendure_device_charge_max_limit_w
            device_age = self.state._selected_command_observation_age_locked("chargeMaxLimit", now, mono)
        try:
            device_limit = int(device_limit) if device_limit is not None else None
            device_fresh = device_age is not None and device_age <= max_age_s
        except Exception:
            device_limit = None
            device_fresh = False
        if device_fresh and device_limit is not None and device_limit > 0:
            return min(config_limit, device_limit)
        return config_limit

    def _fast_capture_zendure_power_fresh(self) -> bool:
        now, now_monotonic = time.time(), time.monotonic()
        with self.state.lock:
            self.state._refresh_admitted_power_status_locked(now, now_monotonic)
            valid = bool(self.state.actual_zendure_power_valid)
            age = self.state.power_observation_age(now_epoch=now, now_monotonic=now_monotonic)
            direction = str(self.state.zendure_power_observation_direction or "UNKNOWN").upper()
            # Live admission requires complete independent AC evidence. Keep the
            # pre-admission direct-state compatibility used by older callers.
            complete = (not self.state._power_live_admission_seen
                        or (direction in {"CHARGE", "DISCHARGE", "NEUTRAL"}
                            and self.state.zendure_power_observation_signed_w is not None))
        return bool(valid and complete and direction != "CONFLICT"
                    and age is not None and age <= FAST_CAPTURE_ZENDURE_POWER_MAX_AGE_S)

    def _fast_capture_command_ready(self) -> Tuple[bool, str]:
        eligible, reason = self._harvest_command_path_diagnostics()
        if not eligible:
            return False, reason or "COMMAND_PATH_NOT_READY"
        with self.state.lock:
            if self.state.command_uncertain_mqtt_active:
                return False, "COMMAND_UNCERTAIN_MQTT"
            if self.state.command_neutralization_active:
                return False, "COMMAND_NEUTRALIZATION_ACTIVE"
            if self.state.command_late_effect_guard_active:
                return False, "LATE_EFFECT_GUARD_ACTIVE"
            if self.state.cross_charge_guard_latched:
                return False, "CROSS_CHARGE_ACTIVE"
        return True, ""

    def _fast_capture_reset_observation_continuity(self) -> None:
        self._fast_capture_last_observation_token = None
        self._fast_capture_last_observation_monotonic = None
        with self.state.lock:
            self.state.fast_capture_full_idle_progress_s = 0.0
            self.state.fast_capture_observation_dt_s = 0.0
            self.state.fast_capture_observation_distinct = False

    def _fast_capture_force_zero(
        self,
        reason: str,
        *,
        reset_persistence: bool = True,
        count: bool = True,
    ) -> None:
        with self.state.lock:
            had_overlay = int(self.state.fast_capture_overlay_w or 0) > 0
            self.state.fast_capture_active = False
            self.state.fast_capture_desired_overlay_w = 0
            self.state.fast_capture_overlay_w = 0
            self.state.fast_capture_combined_target_w = max(
                0, int(self.state.fast_capture_baseline_target_w or 0)
            )
            self.state.fast_capture_attack_limited = False
            self.state.fast_capture_release_limited = False
            self.state.fast_capture_forced_zero_reason = str(reason or "FAST_CAPTURE_ABORT")
            self.state.fast_capture_block_reason = str(reason or "FAST_CAPTURE_ABORT")
            if had_overlay and count:
                self.state.fast_capture_forced_zero_count += 1
        if reset_persistence:
            self._fast_capture_reset_observation_continuity()

    def _fast_capture_prepare_mode(self, cfg: Dict[str, Any]) -> str:
        mode = self._fast_capture_mode(cfg)
        previous = self._fast_capture_last_mode
        if mode != previous:
            with self.state.lock:
                previous_overlay = int(self.state.fast_capture_overlay_w or 0)
            if previous == "active" and mode != "active" and previous_overlay > 0:
                self._fast_capture_return_to_baseline_pending = True
            self._fast_capture_force_zero(
                "MODE_ACTIVATED" if mode == "active" else "MODE_CHANGED",
                reset_persistence=True,
                count=(previous == "active" and mode != "active"),
            )
            self._fast_capture_last_mode = mode
        with self.state.lock:
            self.state.fast_capture_mode = mode
            if mode == "off":
                self.state.fast_capture_block_reason = "MODE_OFF"
        return mode

    def _fast_capture_observation_timing(self) -> Tuple[bool, float, bool]:
        now_monotonic = time.monotonic()
        with self.state.lock:
            token = (
                self.state.observation_sample_token("grid", now_monotonic=now_monotonic),
                self.state.observation_sample_token("primary", now_monotonic=now_monotonic),
                self.state.observation_sample_token("soc", now_monotonic=now_monotonic),
                self.state.observation_sample_token("ac", now_monotonic=now_monotonic),
            )
        complete = all(value is not None for value in token)
        distinct = bool(complete and token != self._fast_capture_last_observation_token)
        dt_s = 0.0
        continuity_broken = False
        if distinct:
            if self._fast_capture_last_observation_monotonic is not None:
                dt_s = max(0.0, now_monotonic - float(self._fast_capture_last_observation_monotonic))
                continuity_broken = dt_s <= 0.0 or dt_s > FAST_CAPTURE_MAX_OBSERVATION_GAP_S
            self._fast_capture_last_observation_token = token
            self._fast_capture_last_observation_monotonic = now_monotonic
        with self.state.lock:
            self.state.fast_capture_observation_distinct = distinct
            self.state.fast_capture_observation_dt_s = round(dt_s, 3)
        return distinct, dt_s, continuity_broken

    def _fast_capture_step(
        self,
        cfg: Dict[str, Any],
        grid_power: float,
        baseline_target_w: int,
    ) -> int:
        """Return B+O in active mode while keeping the slow baseline B isolated."""
        mode = self._fast_capture_prepare_mode(cfg)
        baseline = max(0, int(baseline_target_w or 0))
        with self.state.lock:
            previous_overlay = max(0, int(self.state.fast_capture_overlay_w or 0))
            previous_primary_state = str(
                self.state.fast_capture_primary_state or "RESERVE_UNKNOWN"
            )
            self.state.fast_capture_baseline_target_w = baseline
            self.state.fast_capture_combined_target_w = baseline
            self.state.fast_capture_forced_zero_reason = ""
            self.state.fast_capture_attack_limited = False
            self.state.fast_capture_release_limited = False

        zendure_limit = self._fast_capture_effective_zendure_limit_w(cfg)
        primary_max_value = self._optional_int(
            cfg.get("SECOND_BATTERY_MAX_CHARGE_POWER_W")
        )
        primary_max = max(0, int(primary_max_value or 0))
        with self.state.lock:
            self.state.fast_capture_effective_zendure_limit_w = zendure_limit
            self.state.fast_capture_primary_max_charge_w = primary_max

        if mode == "off":
            self._fast_capture_force_zero("MODE_OFF", reset_persistence=True, count=False)
            with self.state.lock:
                self.state.fast_capture_baseline_target_w = baseline
                self.state.fast_capture_combined_target_w = baseline
            return baseline

        if not primary_storage_integration_enabled(cfg):
            self._fast_capture_force_zero("PRIMARY_STORAGE_DISABLED")
            return baseline
        if not bool(cfg.get("REST_SURPLUS_HARVEST_ENABLED", False)):
            self._fast_capture_force_zero("HARVEST_DISABLED")
            return baseline
        if not cross_charge_enabled(cfg):
            self._fast_capture_force_zero("CROSS_CHARGE_DISABLED")
            return baseline

        with self.state.lock:
            grid_valid = bool(self.state.grid_power_valid)
            grid_epoch = self.state.grid_power_sample_epoch
            grid_live = self.state._grid_live_admission_seen
            grid_age = self.state.grid_observation_age() if grid_live else None
            primary_valid = bool(
                self.state.second_battery_data_valid and self.state.second_battery_data_fresh
            )
            primary_soc = self.state.primary_property_value("soc", cfg.get("SECOND_BATTERY_STALE_TIMEOUT_SECONDS", cfg.get("EVCC_STALE_TIMEOUT_SECONDS", 30)) or 30)
            primary_power = float(self.state.sma_battery_display_power or 0.0)
            zendure_soc = self.state.battery_soc
        grid_timeout_key = (
            "SMA_ENERGY_METER_STALE_TIMEOUT_SECONDS"
            if str(cfg.get("GRID_METER_SOURCE", "shelly_http")) == "sma_energy_meter_udp"
            else "SHELLY_STALE_TIMEOUT_SECONDS"
        )
        try:
            grid_timeout_s = float(cfg.get(grid_timeout_key, 15) or 15)
            grid_fresh = ((grid_age is not None and grid_age <= grid_timeout_s)
                          if grid_live else (grid_epoch is not None and
                              max(0.0, time.time() - float(grid_epoch)) <= grid_timeout_s))
        except Exception:
            grid_fresh = False

        if not grid_valid or not grid_fresh:
            self._fast_capture_force_zero("GRID_STALE_OR_INVALID")
            return baseline
        if not primary_valid:
            self._fast_capture_force_zero("PRIMARY_STALE_OR_INVALID")
            return baseline
        if zendure_soc is None or not self.soc_is_fresh(cfg):
            self._fast_capture_force_zero("ZENDURE_SOC_STALE")
            return baseline
        if float(zendure_soc) >= float(cfg.get("MAX_SOC_PERCENT", 100)):
            self._fast_capture_force_zero("MAX_SOC_LIMIT")
            return baseline
        if not self._fast_capture_zendure_power_fresh():
            self._fast_capture_force_zero("ZENDURE_POWER_STALE_OR_INVALID")
            return baseline
        command_ready, command_reason = self._fast_capture_command_ready()
        if not command_ready:
            self._fast_capture_force_zero(command_reason or "COMMAND_PATH_NOT_READY")
            return baseline
        if float(grid_power or 0.0) > FAST_CAPTURE_IMPORT_ABORT_W:
            self._fast_capture_force_zero("GRID_IMPORT_ABORT")
            return baseline
        if primary_max <= 0:
            self._fast_capture_force_zero("PRIMARY_MAX_CHARGE_UNKNOWN")
            return baseline
        if zendure_limit <= 0:
            self._fast_capture_force_zero("ZENDURE_CHARGE_LIMIT_UNKNOWN")
            return baseline

        with self.state.lock:
            export_w = float(self.state.effective_export_power or 0.0) if self.state.effective_export_power_valid else 0.0
        export_w = max(0.0, export_w)
        distinct, dt_s, continuity_broken = self._fast_capture_observation_timing()
        if continuity_broken:
            previous_overlay = 0
            with self.state.lock:
                self.state.fast_capture_full_idle_progress_s = 0.0
                self.state.fast_capture_overlay_w = 0

        full_candidate = bool(
            primary_soc is not None
            and float(primary_soc) >= FAST_CAPTURE_FULL_SOC_PERCENT
            and abs(primary_power) <= FAST_CAPTURE_IDLE_POWER_W
            and export_w >= FAST_CAPTURE_MIN_EXPORT_W
        )
        near_candidate = bool(
            primary_power > 0.0
            and primary_power >= float(primary_max) - FAST_CAPTURE_NEAR_LIMIT_MARGIN_W
            and export_w >= FAST_CAPTURE_MIN_EXPORT_W
        )

        with self.state.lock:
            if full_candidate and distinct:
                if continuity_broken or dt_s <= 0.0:
                    self.state.fast_capture_full_idle_progress_s = 0.0
                else:
                    self.state.fast_capture_full_idle_progress_s = min(
                        FAST_CAPTURE_FULL_IDLE_CONFIRM_S,
                        float(self.state.fast_capture_full_idle_progress_s or 0.0) + dt_s,
                    )
            elif not full_candidate:
                self.state.fast_capture_full_idle_progress_s = 0.0
            full_progress = float(self.state.fast_capture_full_idle_progress_s or 0.0)

        if full_candidate and full_progress >= FAST_CAPTURE_FULL_IDLE_CONFIRM_S:
            primary_state = "FULL_IDLE"
            reserve_w = 0
            desired_raw = export_w
            block_reason = ""
        elif near_candidate:
            primary_state = "NEAR_LIMIT"
            reserve_w = max(
                0, int(round(float(primary_max) - max(0.0, primary_power)))
            )
            desired_raw = max(0.0, export_w - float(reserve_w))
            block_reason = ""
        else:
            primary_state = "RESERVE_UNKNOWN"
            reserve_w = 0
            desired_raw = 0.0
            block_reason = "FULL_IDLE_CONFIRMING" if full_candidate else "RESERVE_UNKNOWN"

        # A previously proven FULL_IDLE/NEAR_LIMIT episode may decay with R100
        # when export disappears. This is distinct from RESERVE_UNKNOWN while
        # export is still present, which is an immediate zero by contract.
        controlled_release = bool(
            export_w < FAST_CAPTURE_MIN_EXPORT_W
            and previous_overlay > 0
            and previous_primary_state in {"FULL_IDLE", "NEAR_LIMIT"}
        )
        if controlled_release:
            primary_state = previous_primary_state
            reserve_w = 0
            desired_raw = 0.0
            block_reason = "CONTROLLED_RELEASE_NO_EXPORT"

        headroom_w = max(0, zendure_limit - baseline)
        desired = max(0, min(int(round(desired_raw)), headroom_w))
        with self.state.lock:
            self.state.fast_capture_primary_state = primary_state
            self.state.fast_capture_primary_reserve_w = reserve_w
            self.state.fast_capture_desired_overlay_w = desired
            self.state.fast_capture_block_reason = block_reason

        if primary_state == "RESERVE_UNKNOWN":
            self._fast_capture_force_zero(
                block_reason or "RESERVE_UNKNOWN",
                reset_persistence=False,
            )
            with self.state.lock:
                self.state.fast_capture_primary_state = primary_state
                self.state.fast_capture_baseline_target_w = baseline
                self.state.fast_capture_combined_target_w = baseline
            return baseline

        overlay = previous_overlay
        if distinct:
            if dt_s <= 0.0 or continuity_broken:
                overlay = 0
            elif desired > overlay:
                allowed = max(0, int(FAST_CAPTURE_ATTACK_W_PER_S * dt_s))
                new_overlay = min(desired, overlay + allowed)
                with self.state.lock:
                    self.state.fast_capture_attack_limited = new_overlay < desired
                overlay = new_overlay
            elif desired < overlay:
                allowed = max(0, int(FAST_CAPTURE_RELEASE_W_PER_S * dt_s))
                new_overlay = max(desired, overlay - allowed)
                with self.state.lock:
                    self.state.fast_capture_release_limited = new_overlay > desired
                overlay = new_overlay

        combined = min(zendure_limit, baseline + max(0, overlay))
        effective_overlay = max(0, combined - baseline)
        with self.state.lock:
            was_active = bool(self.state.fast_capture_active)
            self.state.fast_capture_overlay_w = effective_overlay
            self.state.fast_capture_combined_target_w = combined
            self.state.fast_capture_active = bool(mode == "active" and effective_overlay > 0)
            if self.state.fast_capture_active and not was_active:
                self.state.fast_capture_activation_count += 1

        return combined if mode == "active" else baseline

    def _harvest_physical_reference(self, cfg: Dict[str, Any], now: float) -> Dict[str, Any]:
        """Validate the independent Zendure AC grid-port observation.

        The returned charge value is physical evidence only.  Desired target,
        command read-back, pack power, off-grid power and SMA power are never
        accepted as substitutes.
        """
        evidence_max_age_s = 15.0
        now_monotonic = time.monotonic()
        with self.state.lock:
            live_power = self.state._power_live_admission_seen
            if live_power:
                self.state._refresh_admitted_power_status_locked(now, now_monotonic)
            reference_age_s = self.state.power_observation_age(now_epoch=now, now_monotonic=now_monotonic)
            ac_pair_age_s = self.state.selected_ac_power_age(now_epoch=now, now_monotonic=now_monotonic)
            grid_valid = bool(self.state.grid_power_valid)
            grid_epoch = self.state.last_shelly_update_epoch
            obs_epoch = self.state.zendure_power_observation_updated_epoch
            obs_signed = self.state.zendure_power_observation_signed_w
            obs_direction = str(self.state.zendure_power_observation_direction or "UNKNOWN").upper()
            obs_confidence = str(self.state.zendure_power_observation_confidence or "NONE").upper()
            grid_input_epoch = self.state.actual_zendure_grid_input_update_epoch
            output_home_epoch = self.state.actual_zendure_output_home_update_epoch

            grid_age_s = self.state.grid_observation_age(now_epoch=now, now_monotonic=now_monotonic)
            if self.state._grid_live_admission_seen and live_power:
                # Both ages refer to the same monotonic now and original receipts.
                input_time_skew_s = (abs(grid_age_s - reference_age_s)
                                     if grid_age_s is not None and reference_age_s is not None else None)
            else:
                # Compatibility for direct, epoch-only state fixtures. Runtime
                # grid and AC producers both provide monotonic receipts.
                input_time_skew_s = (abs(float(grid_epoch) - float(obs_epoch))
                                     if grid_epoch is not None and obs_epoch is not None else None)
        grid_stale_timeout_s = max(1.0, float(
            cfg.get(
                "SMA_ENERGY_METER_STALE_TIMEOUT_SECONDS"
                if str(cfg.get("GRID_METER_SOURCE", "shelly_http")) == "sma_energy_meter_udp"
                else "SHELLY_STALE_TIMEOUT_SECONDS",
                15,
            ) or 15
        ))

        result = {
            "valid": False,
            "charge_w": 0.0,
            "source": "NONE",
            "confidence": "NONE",
            "age_s": reference_age_s,
            "fallback_reason": "",
            "input_time_skew_s": input_time_skew_s,
        }

        if not grid_valid or grid_epoch is None or grid_age_s is None or grid_age_s > grid_stale_timeout_s:
            result["fallback_reason"] = "GRID_SOURCE_INVALID"
        elif obs_epoch is None:
            result["fallback_reason"] = "REFERENCE_VALUE_MISSING"
        elif reference_age_s is None or reference_age_s > evidence_max_age_s:
            result["fallback_reason"] = "REFERENCE_STALE"
        elif input_time_skew_s is None or input_time_skew_s > evidence_max_age_s:
            result["fallback_reason"] = "INPUT_TIME_SKEW"
        elif obs_direction == "CONFLICT":
            result["fallback_reason"] = "REFERENCE_CONFLICT"
        elif obs_direction == "DISCHARGE":
            result["fallback_reason"] = "REFERENCE_DISCHARGE"
        elif obs_direction == "UNKNOWN":
            result["fallback_reason"] = "REFERENCE_UNKNOWN"
        elif obs_signed is None:
            result["fallback_reason"] = "REFERENCE_VALUE_MISSING"
        elif obs_direction == "CHARGE" and obs_confidence == "HIGH" and float(obs_signed) > 0:
            result.update({
                "valid": True,
                "charge_w": float(obs_signed),
                "source": "ZENDURE_GRID_PORT_OBSERVATION",
                "confidence": "HIGH",
            })
        elif obs_direction == "NEUTRAL" and obs_confidence == "MEDIUM":
            if live_power:
                grid_input_fresh = output_home_fresh = (
                    ac_pair_age_s is not None and ac_pair_age_s <= evidence_max_age_s
                )
            else:
                grid_input_fresh = (
                    grid_input_epoch is not None
                    and 0 <= (now - float(grid_input_epoch)) <= evidence_max_age_s
                )
                output_home_fresh = (
                    output_home_epoch is not None
                    and 0 <= (now - float(output_home_epoch)) <= evidence_max_age_s
                )
            if grid_input_fresh and output_home_fresh:
                result.update({
                    "valid": True,
                    "charge_w": 0.0,
                    "source": "ZENDURE_GRID_PORT_NEUTRAL",
                    "confidence": "MEDIUM",
                })
            else:
                result["fallback_reason"] = "REFERENCE_VALUE_MISSING"
        else:
            result["fallback_reason"] = "REFERENCE_UNKNOWN"
        return result

    def _rest_surplus_charge_pressure_target(self, cfg: Dict[str, Any], grid_power: float, last_input: int) -> Dict[str, Any]:
        """Return the RC17 Harvest target with separated share/capture diagnostics."""
        thresholds = self._rest_surplus_thresholds(cfg)
        profile = thresholds.get("profile") or {}
        season = self._s3_season_policy(cfg)
        export_w = max(0.0, -float(grid_power or 0.0))
        now = time.time()

        with self.state.lock:
            second_power = float(self.state.sma_battery_display_power or 0.0)
            reason = str(self.state.rest_surplus_harvest_reason or "NONE")
            effective_export = float(self.state.effective_export_power or 0.0)

        reference = self._harvest_physical_reference(cfg, now)
        command_path_eligible, command_path_block_reason = self._harvest_command_path_diagnostics()

        target_semantics = "NOT_APPLICABLE"
        target_selected_by = "NOT_APPLICABLE"
        calculation_branch = reason if reason in {
            "SMA_NEAR_LIMIT", "HIGH_SMA_SOC", "HIGH_SMA_SOC_SMA_NEAR_LIMIT",
            "SMA_FULL_OR_IDLE"
        } else ("EXPORT_HOLD_EXPORT_CAPTURE" if reason == "EXPORT_HOLD" else "NOT_APPLICABLE")
        limiter = ""
        fallback_reason = str(reference.get("fallback_reason") or "")
        reference_valid = bool(reference.get("valid"))
        reference_charge_w = float(reference.get("charge_w") or 0.0)
        reference_source = str(reference.get("source") or "NONE")
        reference_confidence = str(reference.get("confidence") or "NONE")
        reference_age_s = reference.get("age_s")
        input_time_skew_s = reference.get("input_time_skew_s")

        share = max(0.0, min(1.0, float(profile.get("share", 0.50) or 0.50)))
        floor_w = float(thresholds.get("critical_floor", 0) or 0)
        restart_w = float(thresholds.get("restart", 0) or 0)
        sma_max_w = float(thresholds.get("max_charge", 0) or 0)
        profile_share_unclamped_w = 0.0
        primary_share_unclamped_w = 0.0
        primary_share_target_w = 0.0
        zendure_share_target_w = 0.0
        export_capture_target_w = 0.0
        total_available_charge_w = 0.0
        candidate_absolute_w = 0.0
        candidate_delta_w = export_w

        if reference_valid:
            sma_charge_w = max(0.0, second_power)
            total_available_charge_w = sma_charge_w + reference_charge_w + export_w
            export_capture_target_w = reference_charge_w + export_w

            if reason in {"HIGH_SMA_SOC", "HIGH_SMA_SOC_SMA_NEAR_LIMIT"} and season["effective"] != "sma_priority":
                profile_share_unclamped_w = share * total_available_charge_w
                primary_share_unclamped_w = max(floor_w, profile_share_unclamped_w)
                primary_share_target_w = min(sma_max_w, primary_share_unclamped_w)
                zendure_share_target_w = max(0.0, total_available_charge_w - primary_share_target_w)
                raw_candidate = max(zendure_share_target_w, export_capture_target_w)
                target_semantics = "ABSOLUTE_SHARE_OR_EXPORT_CAPTURE"
                if abs(zendure_share_target_w - export_capture_target_w) < 0.5:
                    target_selected_by = "BOTH_EQUAL"
                elif zendure_share_target_w > export_capture_target_w:
                    target_selected_by = "STRATEGIC_SHARE"
                else:
                    target_selected_by = "EXPORT_CAPTURE"
                if second_power < floor_w and second_power >= 0:
                    limiter = "PRIMARY_FLOOR_LIMIT"
                elif primary_share_target_w > floor_w:
                    limiter = "PRIMARY_SHARE_LIMIT"
                if reason == "HIGH_SMA_SOC" and restart_w > 0 and second_power < restart_w:
                    limiter = limiter or "PRIMARY_RESTART_WAIT"
            elif reason in {"SMA_NEAR_LIMIT", "SMA_FULL_OR_IDLE", "EXPORT_HOLD"} or (
                reason in {"HIGH_SMA_SOC", "HIGH_SMA_SOC_SMA_NEAR_LIMIT"} and season["effective"] == "sma_priority"
            ):
                raw_candidate = export_capture_target_w
                target_semantics = "ABSOLUTE_EXPORT_CAPTURE"
                target_selected_by = "EXPORT_CAPTURE"
                limiter = "EXPORT_CAPTURE"
            else:
                # Unknown/stale origin reason: keep recovery possible without
                # reusing a desired/read-back value as physical evidence.
                raw_candidate = export_capture_target_w
                target_semantics = "ABSOLUTE_EXPORT_CAPTURE"
                target_selected_by = "EXPORT_CAPTURE"
                calculation_branch = "EXPORT_HOLD_EXPORT_CAPTURE"
                limiter = "EXPORT_CAPTURE"

            candidate_absolute_w = export_capture_target_w
        else:
            raw_candidate = float(last_input or 0) + effective_export * float(cfg.get("CONTROL_GAIN", 0.30) or 0.30)
            target_semantics = "INCREMENTAL_FALLBACK"
            target_selected_by = "INCREMENTAL_FALLBACK"
            calculation_branch = "INCREMENTAL_FALLBACK"
            limiter = "INCREMENTAL_FALLBACK"
            fallback_reason = fallback_reason or "INCREMENTAL_FALLBACK"

        # These labels describe *calculation applicability*, never physical
        # device response or successful final command acceptance.  The
        # established command, export capture and safety layers remain owners.
        high_soc_branch = reason in {"HIGH_SMA_SOC", "HIGH_SMA_SOC_SMA_NEAR_LIMIT"}
        if not high_soc_branch:
            s3_applicability = "NOT_APPLICABLE"
            s3_override_reason = "OUTSIDE_HIGH_SOC_BRANCH"
        elif not reference_valid:
            s3_applicability = "NOT_APPLICABLE"
            s3_override_reason = fallback_reason or "PHYSICAL_REFERENCE_UNAVAILABLE"
        elif season["effective"] == "sma_priority":
            s3_applicability = "OVERRIDDEN"
            s3_override_reason = "SEASON_SMA_PRIORITY_EXPORT_CAPTURE_ONLY"
        elif target_selected_by == "STRATEGIC_SHARE":
            s3_applicability = "APPLIED"
            s3_override_reason = ""
        else:
            s3_applicability = "OVERRIDDEN"
            s3_override_reason = "EXPORT_CAPTURE_PRIORITY"

        candidate = max(0, int(round(raw_candidate)))
        with self.state.lock:
            self.state.second_battery_charge_pressure_w = round(total_available_charge_w, 1)
            self.state.harvest_primary_required_w = round(primary_share_target_w, 1)
            self.state.harvest_primary_share_reserve_w = round(profile_share_unclamped_w, 1)
            self.state.harvest_candidate_raw_w = round(max(0.0, raw_candidate), 1)
            self.state.harvest_candidate_after_primary_w = float(candidate)
            self.state.harvest_target_semantics = target_semantics
            self.state.harvest_reference_charge_w = round(reference_charge_w, 1)
            self.state.harvest_reference_charge_source = reference_source
            self.state.harvest_reference_charge_confidence = reference_confidence
            self.state.harvest_reference_charge_age_s = reference_age_s
            self.state.harvest_reference_charge_valid = reference_valid
            self.state.harvest_reference_fallback_reason = fallback_reason
            self.state.harvest_profile_reserve_w = 0.0
            self.state.harvest_candidate_delta_w = round(candidate_delta_w, 1)
            self.state.harvest_candidate_absolute_w = round(candidate_absolute_w, 1)
            self.state.harvest_input_time_skew_s = input_time_skew_s
            self.state.harvest_limiter_reason = limiter
            self.state.harvest_network_target_w = 0.0
            self.state.harvest_total_available_charge_w = round(total_available_charge_w, 1)
            self.state.harvest_primary_share_target_w = round(primary_share_target_w, 1)
            self.state.harvest_zendure_share_target_w = round(zendure_share_target_w, 1)
            self.state.harvest_export_capture_target_w = round(export_capture_target_w, 1)
            self.state.harvest_target_selected_by = target_selected_by
            self.state.harvest_s3_applicability = s3_applicability
            self.state.harvest_s3_override_reason = s3_override_reason
            self.state.harvest_calculation_branch = calculation_branch
            self.state.harvest_entry_min_export_w = float(
                thresholds.get("high_min_export")
                if reason in {"HIGH_SMA_SOC", "HIGH_SMA_SOC_SMA_NEAR_LIMIT", "SMA_FULL_OR_IDLE"}
                else thresholds.get("min_export", 0)
            )
            self.state.harvest_command_path_eligible = command_path_eligible
            self.state.harvest_command_path_block_reason = command_path_block_reason
        return {
            "target": candidate,
            "reason": reason,
            "charge_pressure_w": total_available_charge_w,
            "primary_required_w": primary_share_target_w,
            "limiter": limiter,
            "target_semantics": target_semantics,
            "target_selected_by": target_selected_by,
            "reference_valid": reference_valid,
            "fallback_reason": fallback_reason,
        }

    def _rest_surplus_should_reduce_in_hold(self, cfg: Dict[str, Any]) -> bool:
        if not self._rest_surplus_is_active():
            return False
        thresholds = self._rest_surplus_thresholds(cfg)
        if thresholds["critical_floor"] <= 0:
            return False
        with self.state.lock:
            second_power = float(self.state.sma_battery_display_power or 0.0)
            last_input = int(self.state.last_input_power or 0)
        return last_input > 0 and second_power < thresholds["critical_floor"]

    def _recover_night_care_stale_hold(self, cfg: Dict[str, Any]) -> None:
        """Status-only exit from the two approved stale causes.

        Called only from the active night/Care reserve import/deadband return.
        Never creates a command, clears a command guard or replays an intent.
        """
        state = self.state
        with state.lock:
            cause = state.safe_state_cause
            if (state.current_mode != "SAFE_STATE"
                    or cause not in (SafeStateCause.NIGHT_SOC_STALE, SafeStateCause.GRID_STALE)):
                return
            if not state.stale_recovery_measurements_current(
                    cfg, primary_required=primary_storage_integration_enabled(cfg)):
                return
            # Reconcile the existing local queue observation (no I/O), then
            # test every relevant guard under the same lock as the transition.
            pending, completed = (self.mqtt.pending_command_observation()
                                  if isinstance(self.mqtt, MqttBridge) else ((), None))
            if (pending or state.has_unresolved_write or state.command_continuity_arm_failed
                    or state.command_unresolved_persistence in {"DEGRADED", "PENDING_OWNER_PERSISTENCE"}
                    or state.command_uncertain_mqtt_active or state.command_not_effective_active
                    or state.command_late_effect_guard_active or self._late_effect_guard_active
                    or state.command_neutralization_active or self._preparation_pending
                    or self._http_zero_budget_fault or self._http_zero_budget_dirty
                    or not self._writer_connected()):
                return
            if (state.command_lifecycle_state not in {"NEUTRALIZATION_CONFIRMED", "RECOVERED"}
                    or state.command_effect_category != "COMMAND_NEUTRALIZATION_CONFIRMED"
                    or not state.command_effect_confirmed
                    or state.command_desired_intent != INTENT_NEUTRALIZE
                    or state.command_desired_sequence_id <= 0
                    or any(v != 0 for v in (state.last_output_power, state.last_input_power,
                                            state.current_target_power, state.command_desired_signed_target_w,
                                            state.command_desired_input_limit_w, state.command_desired_output_limit_w))):
                return
            state.bind_command_readback_context(cfg.get("DEVICE_ID"))
            if not state.refresh_bound_command_match(max(5, int(cfg.get("ZENDURE_COMMAND_STATE_FRESH_SECONDS", 30) or 30))):
                return
            if not state.command_readback_matches_desired:
                return
            # Reuse the qualified six-receipt group and existing HTTP
            # request-start/end fence; require fresh evidence after the fault
            # and any later local operation. 30 W is the existing HOLD-exit
            # tolerance, applied to each AC direction (no net cancellation).
            barrier = state.safe_state_entered_monotonic
            if completed is not None:
                barrier = max(barrier, completed)
            for record in (state.command_last_dispatch_record, state.command_last_accepted_dispatch):
                if record is not None:
                    for receipt in record.receipts:
                        if receipt.attempted:
                            barrier = max(barrier, receipt.finished_monotonic_ns / 1e9)
            if self._post_operation_neutral_group(cfg, barrier, 30) is None:
                return
            state.control_reason = "Battery Care: Schutzreserve erreicht; Nachtentladung bleibt gesperrt"
            state.technical_control_path = "NIGHT_MODE -> BATTERY_CARE_RESERVE -> HOLD"
            state.last_control_action = ("SOC_STALE_RECOVERED -> HOLD 0 W"
                                         if cause == SafeStateCause.NIGHT_SOC_STALE
                                         else "GRID_STALE_RECOVERED -> HOLD 0 W")
            state.current_target_power = 0
            state.target_power_limit_reason = "BATTERY_CARE_RESERVE"
            state.set_mode("HOLD")

    def safe_state(self, reason: str, *, cause: SafeStateCause = SafeStateCause.UNKNOWN) -> None:
        self._fast_capture_force_zero("SAFE_STATE")
        self._reset_rest_surplus_harvest("SAFE_STATE")
        with self.state.lock:
            neutral_mode = "Output mode" if self.state.last_output_power > 0 else ("Input mode" if self.state.last_input_power > 0 else self._last_non_neutral_ac_mode)
        self._publish_neutralization(f"SAFE_STATE:{reason}", ac_mode=neutral_mode)
        with self.state.lock:
            self.state.last_output_power = 0
            self.state.last_input_power = 0
            self.state.current_target_power = 0
            self.state.last_target_before_smoothing = 0
            self.state.last_target_after_power_limit = 0
            self.state.target_power_limit_reason = "NONE"
            self.state.last_target_after_smoothing = 0
            self.state.last_target_after_ramp = 0
            self.state.safe_state_counter += 1
            # SAFE_STATE is never evidence of an actively applied Care policy.
            self.state.care_policy_valid = False
            self.state.care_in_season = False
            self.state.care_effective_discharge_floor_soc = None
            self.state.care_dispatched_stage = ""
            self.state.care_dispatched_target_w = 0
            self.state.control_reason = reason
            self.state.technical_control_path = "SAFE_STATE"
            self.state.last_control_action = "SAFE_STATE -> 0 W"
            self.state.set_mode("SAFE_STATE", safe_state_cause=cause)
        self.state.add_event(f"Safe-State: {reason}")

    def soc_limit_hold(self, reason: str, limiter: str, *, technical_path: str) -> None:
        self._fast_capture_force_zero("SOC_LIMIT")
        """Neutralize at a configured SOC boundary without declaring a fault.

        Reaching MIN_SOC/MAX_SOC is an expected protective operating outcome.  It
        must remain visible through limiter/reason diagnostics, but must not make
        the controller globally unready or inflate the true SAFE_STATE counter.
        """
        self._reset_rest_surplus_harvest(str(limiter or "SOC_LIMIT"))
        with self.state.lock:
            neutral_mode = (
                "Output mode" if self.state.last_output_power > 0
                else ("Input mode" if self.state.last_input_power > 0 else self._last_non_neutral_ac_mode)
            )
        self._publish_neutralization(f"SOC_LIMIT_HOLD:{limiter}:{reason}", ac_mode=neutral_mode)
        with self.state.lock:
            self.state.last_output_power = 0
            self.state.last_input_power = 0
            self.state.current_target_power = 0
            self.state.last_target_before_smoothing = 0
            self.state.last_target_after_power_limit = 0
            self.state.target_power_limit_reason = str(limiter or "SOC_LIMIT")
            self.state.last_target_after_smoothing = 0
            self.state.last_target_after_ramp = 0
            self.state.control_reason = reason
            self.state.technical_control_path = technical_path
            self.state.last_control_action = f"{limiter} -> HOLD 0 W"
        self.state.set_mode("HOLD")

    def handle_manual_mode(self, cfg: Dict[str, Any], manual_mode: str) -> None:
        if manual_mode == "STOP_HOLD":
            self.stop_hold("Manueller Modus Stop/Hold aktiv")
            return

        if manual_mode not in ("FIXED_DISCHARGE", "FIXED_CHARGE"):
            self.state.add_limiter("MANUAL_MODE_INVALID")
            self.stop_hold(f"Unbekannter manueller Modus: {manual_mode}")
            return

        if not self.soc_is_fresh(cfg):
            self.state.add_limiter("SOC_STALE")
            self.safe_state("Manueller Modus blockiert: Zendure SOC fehlt oder ist veraltet")
            return

        if manual_mode == "FIXED_DISCHARGE":
            self.handle_manual_fixed_discharge(cfg)
            return

        self.handle_manual_fixed_charge(cfg)

    def stop_hold(self, reason: str, technical_path: str = "MANUAL -> STOP_HOLD", action: str = "STOP_HOLD -> 0 W") -> None:
        self._fast_capture_force_zero("STOP_HOLD")
        with self.state.lock:
            neutral_mode = "Output mode" if self.state.last_output_power > 0 else ("Input mode" if self.state.last_input_power > 0 else self._last_non_neutral_ac_mode)

        self._publish_neutralization(f"STOP_HOLD:{reason}", ac_mode=neutral_mode)

        with self.state.lock:
            self.state.last_output_power = 0
            self.state.last_input_power = 0
            self.state.current_target_power = 0
            self.state.last_target_before_smoothing = 0
            self.state.last_target_after_power_limit = 0
            self.state.target_power_limit_reason = "NONE"
            self.state.last_target_after_smoothing = 0
            self.state.last_target_after_ramp = 0
            self.state.control_reason = reason
            self.state.technical_control_path = technical_path
            self.state.last_control_action = action

        self.state.set_mode("STOP_HOLD")

    def handle_manual_fixed_discharge(self, cfg: Dict[str, Any]) -> None:
        with self.state.lock:
            soc = self.state.battery_soc

        target_soc = max(
            int(cfg.get("MIN_SOC_PERCENT", 15)),
            int(cfg.get("MANUAL_FIXED_DISCHARGE_TARGET_SOC", cfg.get("MIN_SOC_PERCENT", 15))),
        )

        if soc is None or soc <= target_soc:
            self.complete_manual_mode(
                cfg,
                str(cfg.get("MANUAL_DISCHARGE_AFTER_TARGET", "AUTO")),
                f"Manuelle Entladung beendet: Ziel-SOC {target_soc} % erreicht",
            )
            return

        requested_target = max(0, int(cfg.get("MANUAL_FIXED_DISCHARGE_POWER_W", 0) or 0))
        requested_signed = -requested_target
        applied_signed = self._publish_signed_target(requested_signed, reason="MANUAL_FIXED_DISCHARGE")
        target = max(0, -int(applied_signed))
        power_limit_reason = self._fixed_mode_power_limit_reason(requested_signed, applied_signed, cfg)
        if power_limit_reason != "NONE":
            self.state.add_limiter(power_limit_reason)

        with self.state.lock:
            self.state.last_input_power = 0
            self.state.last_output_power = target
            self.state.current_target_power = target
            self.state.last_target_before_smoothing = requested_target
            self.state.last_target_after_power_limit = target
            self.state.target_power_limit_reason = power_limit_reason
            self.state.last_target_after_smoothing = target
            self.state.last_target_after_ramp = target
            self.state.control_reason = f"Manuelle feste Entladung bis {target_soc} % SOC"
            self.state.technical_control_path = "MANUAL -> FIXED_DISCHARGE -> OUTPUT"
            self.state.last_control_action = (
                f"MANUAL_DISCHARGE requested={requested_target} W -> blocked (LATE_EFFECT_GUARD)"
                if power_limit_reason == "LATE_EFFECT_GUARD" else
                f"MANUAL_DISCHARGE requested={requested_target} W -> applied={target} W"
                if requested_target != target else f"MANUAL_DISCHARGE -> {target} W"
            )

        self.state.set_mode("MANUAL_FIXED_DISCHARGE")
        if cfg.get("LOG_MANUAL", False):
            self.log(f"[MANUAL] Feste Entladung: {target} W bis {target_soc} %")

    def handle_manual_fixed_charge(self, cfg: Dict[str, Any]) -> None:
        with self.state.lock:
            soc = self.state.battery_soc

        target_soc = min(
            int(cfg.get("MAX_SOC_PERCENT", 100)),
            int(cfg.get("MANUAL_FIXED_CHARGE_TARGET_SOC", cfg.get("MAX_SOC_PERCENT", 100))),
        )

        if soc is None or soc >= target_soc:
            self.complete_manual_mode(
                cfg,
                str(cfg.get("MANUAL_CHARGE_AFTER_TARGET", "AUTO")),
                f"Manuelle Beladung beendet: Ziel-SOC {target_soc} % erreicht",
            )
            return

        requested_target = max(0, int(cfg.get("MANUAL_FIXED_CHARGE_POWER_W", 0) or 0))
        requested_signed = requested_target
        applied_signed = self._publish_signed_target(requested_signed, reason="MANUAL_FIXED_CHARGE")
        target = max(0, int(applied_signed))
        power_limit_reason = self._fixed_mode_power_limit_reason(requested_signed, applied_signed, cfg)
        if power_limit_reason != "NONE":
            self.state.add_limiter(power_limit_reason)

        with self.state.lock:
            self.state.last_output_power = 0
            self.state.last_input_power = target
            self.state.current_target_power = target
            self.state.last_target_before_smoothing = requested_target
            self.state.last_target_after_power_limit = target
            self.state.target_power_limit_reason = power_limit_reason
            self.state.last_target_after_smoothing = target
            self.state.last_target_after_ramp = target
            self.state.control_reason = f"Manuelle feste Beladung bis {target_soc} % SOC"
            self.state.technical_control_path = "MANUAL -> FIXED_CHARGE -> INPUT"
            self.state.last_control_action = (
                f"MANUAL_CHARGE requested={requested_target} W -> blocked (LATE_EFFECT_GUARD)"
                if power_limit_reason == "LATE_EFFECT_GUARD" else
                f"MANUAL_CHARGE requested={requested_target} W -> applied={target} W"
                if requested_target != target else f"MANUAL_CHARGE -> {target} W"
            )

        self.state.set_mode("MANUAL_FIXED_CHARGE")
        if cfg.get("LOG_MANUAL", False):
            self.log(f"[MANUAL] Feste Beladung: {target} W bis {target_soc} %")

    def complete_manual_mode(self, cfg: Dict[str, Any], after_target: str, reason: str) -> None:
        next_mode = "STOP_HOLD" if after_target == "STOP_HOLD" else "AUTO"
        persisted = False
        try:
            updater = getattr(self.config_manager, "update_internal_live_setting", None)
            if callable(updater):
                updater("MANUAL_MODE", next_mode)
            else:
                # Compatibility for isolated legacy test doubles.
                new_cfg = dict(cfg)
                new_cfg["MANUAL_MODE"] = next_mode
                self.config_manager.save(new_cfg)
            persisted = True
        except Exception as exc:
            # Never overwrite or repair an externally invalid config file.  The
            # physical target is still neutralised below; persistence can be
            # retried only after the primary config is valid again.
            self.log(f"[CONFIG] Manueller Abschlussmodus nicht persistiert: {type(exc).__name__}")
            self.state.add_event(
                reason + "; Folgemodus konnte wegen des Configzustands nicht gespeichert werden"
            )
        if persisted:
            self.state.add_event(reason)

        if cfg.get("LOG_MANUAL", False):
            suffix = "" if persisted else " (nicht persistiert)"
            self.log(f"[MANUAL] {reason}; nächster Modus: {next_mode}{suffix}")

        if next_mode == "STOP_HOLD":
            self.stop_hold(reason + " -> Stop/Hold")
        else:
            self.stop_hold(reason + " -> Automatik ab nächstem Zyklus")

    def handle_deadband(self, cfg: Optional[Dict[str, Any]] = None) -> None:
        self.state.add_limiter("DEADBAND")
        care_floor = self._battery_care_reserve_soc(cfg) if cfg is not None else None
        if care_floor is not None:
            # HOLD is not a free pass to preserve an existing discharge at R.
            # Only neutralize an actual old output, never publish a new 0-W
            # batch on every unchanged deadband observation.
            with self.state.lock:
                soc = self.state.battery_soc
                output = int(self.state.last_output_power or 0)
            if self.soc_is_fresh(cfg) and soc is not None and soc <= care_floor and output > 0:
                self.state.add_limiter("BATTERY_CARE_RESERVE")
                self.soc_limit_hold(
                    "Battery Care: Entladung im Netz-Totband beendet",
                    "BATTERY_CARE_RESERVE",
                    technical_path="GRID -> DEADBAND -> BATTERY_CARE_RESERVE -> HOLD",
                )
                return
        if cfg is not None and self._rest_surplus_should_reduce_in_hold(cfg):
            self.ramp_down_charge(cfg, "Restüberschuss-Ernte: Primärspeicher-Ladung unter kritischem Bereich, Ladeziel wird reduziert")
            return
        with self.state.lock:
            if self.state.last_input_power > 0 and self.state.last_output_power <= 0:
                signed_target = int(self.state.last_input_power)
            elif self.state.last_output_power > 0 and self.state.last_input_power <= 0:
                signed_target = -int(self.state.last_output_power)
            else:
                signed_target = 0

        correction = self._apply_symmetric_cross_charge_limit(cfg or {}, signed_target) if cfg is not None else {"target": signed_target, "active": False}
        final_signed = int(correction.get("target", signed_target))
        if correction.get("active") and final_signed != signed_target:
            final_signed = self._publish_signed_target(final_signed, force_zero=(final_signed == 0), reason=("CROSS_CHARGE_NEUTRALIZATION" if final_signed == 0 else "DEADBAND_CROSS_CHARGE"))
            reason = correction.get("reason") or "Cross-Charge-Schutz aktiv"
            path = "GRID -> DEADBAND -> CROSS_CHARGE -> HOLD_POWER"
            self._startup_deadband_neutralized = True
        elif (cfg is not None and final_signed != 0
              and self._active_resync_eligible(intent_for_signed_target(final_signed), cfg)):
            # HOLD is a current decision after fresh grid and cross-charge
            # checks, but its old target is not a new unconditional permit.
            with self.state.lock:
                soc = self.state.battery_soc
            if soc is None or not self.soc_is_fresh(cfg):
                self.state.add_limiter("SOC_STALE")
                self.safe_state("Zendure SOC fehlt oder ist veraltet")
                return
            floor = self._effective_auto_min_soc(cfg)
            if final_signed < 0 and soc <= floor:
                self.soc_limit_hold("Entladegrenze erreicht; kein aktiver Resync", "MIN_SOC",
                                    technical_path="GRID -> DEADBAND -> MIN_SOC -> HOLD")
                return
            if final_signed > 0 and soc >= int(cfg["MAX_SOC_PERCENT"]):
                self.soc_limit_hold("Ladegrenze erreicht; kein aktiver Resync", "MAX_SOC",
                                    technical_path="GRID -> DEADBAND -> MAX_SOC -> HOLD")
                return
            final_signed = self._publish_signed_target(final_signed, reason="DEADBAND_HOLD_REEVALUATED")
            reason = "Innerhalb Totzone -> aktuellen Leistungsauftrag erneut geprüft"
            path = "GRID -> DEADBAND -> HOLD_POWER"
        elif final_signed == 0 and not self._startup_deadband_neutralized:
            # RC8 targeted restart guard: one forced neutral 0/0 command in AUTO
            # deadband after service start.  This is deliberately cheap and does
            # not add recurring health checks to the live cycle.
            self._publish_signed_target(0, force_zero=True, reason="STARTUP_DEADBAND_NEUTRALIZATION")
            reason = "Innerhalb Totzone -> Startzustand neutralisiert"
            path = "GRID -> DEADBAND -> STARTUP_NEUTRALIZE -> HOLD_POWER"
            self._startup_deadband_neutralized = True
        else:
            reason = "Innerhalb Totzone -> Leistung halten"
            path = "GRID -> DEADBAND -> HOLD_POWER"

        with self.state.lock:
            self.state.last_input_power = max(0, final_signed)
            self.state.last_output_power = max(0, -final_signed)
            self.state.current_target_power = max(self.state.last_output_power, self.state.last_input_power)
            self.state.last_target_after_ramp = self.state.current_target_power
            self.state.control_reason = reason
            self.state.technical_control_path = path
            self.state.last_control_action = f"HOLD -> {final_signed} W"
        self.state.set_mode("HOLD")

    def _optional_int(self, value: Any) -> Optional[int]:
        if value is None:
            return None
        if isinstance(value, str) and value.strip() == "":
            return None
        try:
            return int(float(value))
        except Exception:
            return None

    def _battery_care_reserve_soc(self, cfg: Dict[str, Any]) -> Optional[int]:
        """Return the opt-in, valid, in-season Care reserve; otherwise no change.

        This method has no command effects and never invents missing settings.
        Calendar evaluation uses the controller's existing local wall-clock day;
        only explicit, validated Care settings can raise the discharge floor.
        """
        if cfg.get("BATTERY_CARE_ENABLED") is not True:
            return None
        care = CareConfig(
            enabled=True,
            season_start=cfg.get("BATTERY_CARE_SEASON_START_MM_DD"),
            season_end=cfg.get("BATTERY_CARE_SEASON_END_MM_DD"),
            reserve_soc=cfg.get("BATTERY_CARE_RESERVE_SOC_PERCENT"),
            grid_trigger_soc=cfg.get("BATTERY_CARE_GRID_TRIGGER_SOC_PERCENT"),
            emergency_soc=cfg.get("BATTERY_CARE_EMERGENCY_SOC_PERCENT"),
            grid_charge_cap_w=cfg.get("BATTERY_CARE_GRID_CHARGE_MAX_POWER_W"),
        )
        try:
            if care.validate(int(cfg["MAX_SOC_PERCENT"]), int(cfg["MAX_CHARGE_POWER_W"])):
                return None
            return (int(care.reserve_soc) if in_care_season(
                datetime.now().date(), care.season_start, care.season_end
            ) else None)
        except (KeyError, TypeError, ValueError, OverflowError):
            return None

    def _effective_auto_min_soc(self, cfg: Dict[str, Any]) -> int:
        configured_min_soc = int(cfg["MIN_SOC_PERCENT"])
        care_reserve = self._battery_care_reserve_soc(cfg)
        return max(configured_min_soc, care_reserve) if care_reserve is not None else configured_min_soc

    def _effective_night_stop_soc(self, cfg: Dict[str, Any]) -> Optional[int]:
        min_soc = int(cfg["MIN_SOC_PERCENT"])
        configured_stop_soc = self._optional_int(cfg.get("NIGHT_DISCHARGE_STOP_SOC_PERCENT"))
        care_reserve = self._battery_care_reserve_soc(cfg)
        candidates = (configured_stop_soc, care_reserve)
        return max(min_soc, *(x for x in candidates if x is not None)) if any(
            x is not None for x in candidates
        ) else None

    def night_reserve_soc_reached(self, cfg: Dict[str, Any]) -> bool:
        with self.state.lock:
            soc = self.state.battery_soc
        effective_stop_soc = self._effective_night_stop_soc(cfg)
        with self.state.lock:
            self.state.night_discharge_stop_soc_percent = effective_stop_soc
        if soc is None:
            return False
        return effective_stop_soc is not None and soc <= effective_stop_soc

    def neutralize_ended_night_discharge_if_needed(self) -> bool:
        """Neutralize a fixed night-discharge target when the night window ends.

        The fixed night-discharge command is an explicit output limit. If the
        time window ends while this command is still the effective command, it
        must be cleared once so HOLD/deadband cannot keep the old discharge
        target alive. After neutralization the AUTO path may continue normally
        in the same cycle and issue a new command if grid conditions require it.
        """
        with self.state.lock:
            previous_mode = self.state.current_mode
            previous_path = self.state.technical_control_path
            previous_output = self.state.last_output_power
        if previous_mode != "NIGHT_DISCHARGE" and previous_path != "NIGHT_MODE -> OUTPUT":
            return False
        if int(previous_output or 0) <= 0:
            return False

        self._publish_neutralization("NIGHT_WINDOW_ENDED", ac_mode="Output mode")
        with self.state.lock:
            self.state.last_input_power = 0
            self.state.last_output_power = 0
            self.state.current_target_power = 0
            self.state.last_target_before_smoothing = 0
            self.state.last_target_after_power_limit = 0
            self.state.target_power_limit_reason = "NONE"
            self.state.last_target_after_smoothing = 0
            self.state.last_target_after_ramp = 0
            self.state.control_reason = "Nachtfenster beendet: feste Nachtentladung neutralisiert"
            self.state.technical_control_path = "NIGHT_MODE -> WINDOW_ENDED -> NEUTRALIZED"
            self.state.last_control_action = "NIGHT_WINDOW_ENDED -> NEUTRALIZE_FIXED_NIGHT_DISCHARGE"
            self.state.night_discharge_stop_reason = "NIGHT_WINDOW_ENDED"
        self.state.set_mode("HOLD")
        return True

    def _night_min_soc_charge_recheck_candidate(self, cfg: Dict[str, Any]) -> bool:
        """May the discharge floor defer 0/0 until this cycle's normal decision?

        Not a charge permit: do not publish, assert effect, refresh timestamps,
        or change an existing command/transport fence here. Both the current
        desired direction and independently qualified observations must exclude
        discharge. Care/PV eligibility and all existing command gates still
        decide whether the positive target may be retained or changed.
        """
        batch = self._desired_command_batch
        if (batch is None or batch.intent != INTENT_CHARGE
                or batch.signed_target_w <= 0 or batch.input_limit_w != batch.signed_target_w
                or batch.output_limit_w != 0 or self._late_effect_guard_active
                or self._preparation_pending):
            return False
        with self.state.lock:
            if (self.state.current_mode not in {"CHARGE", "HOLD"}
                    or self.state.last_input_power != batch.signed_target_w
                    or self.state.last_output_power != 0
                    or self.state.command_desired_sequence_id != batch.sequence_id
                    or self.state.command_desired_intent != INTENT_CHARGE
                    or self.state.command_desired_signed_target_w != batch.signed_target_w
                    or self.state.command_neutralization_active
                    or self.state.command_late_effect_guard_active
                    or self.state.has_unresolved_write
                    or not (self._direct_http() or self.state.mqtt_command_path_valid)
                    or self.state.command_state_gate_state != COMMAND_GATE_READY):
                return False
        snapshot = self._command_state_snapshot(cfg)
        if (not snapshot.get("complete")
                or snapshot.get("selected_core_qualification", {}).get("outputLimit") != "CURRENT"
                or snapshot.get("output_limit_w") != 0):
            return False
        observation = self._command_power_observation(time.time(), cfg)
        return bool(observation["source"] == "independent_observation"
                    and observation["valid"]
                    and observation["direction"] in {"NEUTRAL", "CHARGE"}
                    and observation["signed"] is not None
                    and observation["signed"] >= 0)

    def _hold_night_min_soc(self) -> None:
        self.soc_limit_hold(
            "Nachtmodus pausiert: globaler Mindest-SOC erreicht",
            "MIN_SOC",
            technical_path="NIGHT_MODE -> MIN_SOC -> HOLD",
        )

    def pause_fixed_night_discharge_for_reserve_soc(self, cfg: Dict[str, Any]) -> bool:
        with self.state.lock:
            soc = self.state.battery_soc
            previous_mode = self.state.current_mode
            previous_path = self.state.technical_control_path
        min_soc = int(cfg["MIN_SOC_PERCENT"])
        effective_stop_soc = self._effective_night_stop_soc(cfg)
        with self.state.lock:
            self.state.night_discharge_stop_soc_percent = effective_stop_soc

        if soc is None:
            self.state.add_limiter("SOC_STALE")
            self.safe_state("Nachtmodus blockiert: Zendure SOC fehlt")
            return False
        if soc <= min_soc:
            self.state.add_limiter("MIN_SOC")
            if self._night_min_soc_charge_recheck_candidate(cfg):
                # Preserve the exact current charge intent for the normal
                # Care/PV eligibility decision. No new authorization here.
                self._night_min_charge_recheck_pending = True
            else:
                self._hold_night_min_soc()
            # Only discharge is prohibited. Do not skip the fresh grid read:
            # an independently observed PV export may safely enter AUTO charge.
            return True

        self.state.add_limiter("NIGHT_RESERVE_SOC")
        with self.state.lock:
            self.state.night_discharge_stop_reason = "NIGHT_RESERVE_SOC"

        # Falls unmittelbar zuvor die feste Nachtentladung aktiv war, muss diese
        # einmalig auf 0 W gesetzt werden. Danach läuft der normale AUTO-Zweig weiter
        # und darf bei realem Netzbezug wieder geregelt entladen. In Folgezyklen darf
        # eine bereits laufende AUTO-Entladung nicht wieder auf 0 W zurückgesetzt werden.
        if previous_mode == "NIGHT_DISCHARGE" or previous_path == "NIGHT_MODE -> OUTPUT":
            self._publish_neutralization("NIGHT_RESERVE_SOC", ac_mode="Output mode")
            with self.state.lock:
                self.state.last_input_power = 0
                self.state.last_output_power = 0
                self.state.current_target_power = 0
                self.state.last_target_before_smoothing = 0
                self.state.last_target_after_power_limit = 0
                self.state.target_power_limit_reason = "NONE"
                self.state.last_target_after_smoothing = 0
                self.state.last_target_after_ramp = 0
                self.state.control_reason = f"Feste Nachtentladung pausiert: Reserve-SOC {effective_stop_soc} % erreicht; AUTO-Regelung bleibt aktiv"
                self.state.technical_control_path = "NIGHT_MODE -> RESERVE_SOC -> AUTO"
                self.state.last_control_action = "NIGHT_RESERVE_SOC -> PAUSE_FIXED_NIGHT_DISCHARGE"
            self.state.set_mode("HOLD")

        return True

    def handle_night_mode(self, cfg: Dict[str, Any]) -> None:
        with self.state.lock:
            soc = self.state.battery_soc
        min_soc = int(cfg["MIN_SOC_PERCENT"])
        effective_stop_soc = self._effective_night_stop_soc(cfg)
        with self.state.lock:
            self.state.night_discharge_stop_soc_percent = effective_stop_soc

        if soc is None:
            self.state.add_limiter("SOC_STALE")
            self.safe_state("Nachtmodus blockiert: Zendure SOC fehlt")
            return
        effective_auto_floor = self._effective_auto_min_soc(cfg)
        if soc <= effective_auto_floor:
            care_limit = effective_auto_floor > min_soc and soc > min_soc
            limiter = "BATTERY_CARE_RESERVE" if care_limit else "MIN_SOC"
            self.state.add_limiter(limiter)
            self.soc_limit_hold(
                "Nachtmodus pausiert: geschützte Battery-Care-Reserve erreicht" if care_limit
                else "Nachtmodus pausiert: globaler Mindest-SOC erreicht",
                limiter,
                technical_path=f"NIGHT_MODE -> {limiter} -> HOLD",
            )
            return

        target = int(cfg["NIGHT_DISCHARGE_POWER_W"])
        applied_signed = self._publish_signed_target(-target, reason="NIGHT_DISCHARGE")
        target = max(0, -int(applied_signed))
        with self.state.lock:
            self.state.last_input_power = 0
            self.state.last_output_power = target
            self.state.current_target_power = target
            self.state.last_target_before_smoothing = target
            self.state.last_target_after_power_limit = target
            self.state.target_power_limit_reason = "NONE"
            self.state.last_target_after_smoothing = target
            self.state.last_target_after_ramp = target
            self.state.control_reason = "Nachtmodus aktiv"
            self.state.technical_control_path = "NIGHT_MODE -> OUTPUT"
            self.state.last_control_action = f"NIGHT_DISCHARGE -> {target} W"
            self.state.night_discharge_stop_reason = "none"
        self.state.set_mode("NIGHT_DISCHARGE")

    def handle_discharge(self, cfg: Dict[str, Any], grid_power: float) -> None:
        self._fast_capture_force_zero("DISCHARGE_DIRECTION")
        with self.state.lock:
            soc = self.state.battery_soc
            last_input = self.state.last_input_power
            last_output = self.state.last_output_power
            mode = self.state.current_mode
            mode_duration = self.state.last_mode_duration_seconds

        if soc is None:
            self.state.add_limiter("SOC_STALE")
            self.safe_state("Entladung blockiert: Zendure SOC fehlt")
            return
        effective_floor = self._effective_auto_min_soc(cfg)
        if soc <= effective_floor:
            care_limit = effective_floor > int(cfg["MIN_SOC_PERCENT"]) and soc > int(cfg["MIN_SOC_PERCENT"])
            limiter = "BATTERY_CARE_RESERVE" if care_limit else "MIN_SOC"
            self.state.add_limiter(limiter)
            self.soc_limit_hold(
                "Entladung beendet: geschützte Battery-Care-Reserve erreicht" if care_limit
                else "Entladung beendet: Mindest-SOC erreicht",
                limiter,
                technical_path=f"AUTO -> {limiter} -> HOLD",
            )
            return

        if last_input > 0:
            self.ramp_down_charge(cfg, "Wechsel auf Entladung: Ladeleistung wird erst reduziert")
            return

        if mode == "CHARGE" and mode_duration < cfg.get("MODE_CHANGE_LOCK_SECONDS", 0):
            self.state.add_limiter("MODE_CHANGE_LOCK")
            self.handle_deadband(cfg)
            return

        # At the grid meter both the primary charge and the already
        # delivered AC discharge are included. Only the residual import is
        # incremental. Never credit an unobserved setpoint as delivered power.
        correction = self._apply_symmetric_cross_charge_limit(cfg, -max(1, int(grid_power)))
        ceiling = None
        delta = grid_power
        if correction["active"]:
            with self.state.lock:
                observed = self.state.zendure_power_observation_signed_w
                age = self.state.power_observation_age()
                delivered = 0
                if (self.state.actual_zendure_power_valid and age is not None and 0 <= age <= 5
                        and self.state.zendure_power_observation_direction == "DISCHARGE"
                        and observed is not None and observed < 0):
                    delivered = min(last_output, int(-observed))
                measured_grid = (min(grid_power, self.state.raw_grid_power)
                                 if self.state.grid_power_valid else grid_power)
            delta = measured_grid - correction["primary_charge_w"]
            ceiling = max(0, int(delivered + delta))
        raw_target = last_output + int(delta * cfg.get("CONTROL_GAIN", 0.30))
        target = max(0, min(raw_target, int(cfg["MAX_DISCHARGE_POWER_W"])))
        power_limit_reason = "CONFIG_MAX_DISCHARGE_POWER" if target != max(0, raw_target) else "NONE"
        if power_limit_reason != "NONE":
            self.state.add_limiter(power_limit_reason)
        target_smoothed = self.smooth_transition(last_output, target, cfg)
        target_ramped = self.limit_power_step(last_output, target_smoothed, cfg)

        if ceiling is not None:
            # Drop immediately on a load collapse, even if the downward
            # smoothing/ramp would otherwise keep feeding the primary battery.
            target_ramped = min(target_ramped, ceiling)
            correction["reason"] = (
                f"Cross-Charge-Schutz: SMA-Ladung {correction['primary_charge_w']} W, "
                f"verfügbares Entladelimit {ceiling} W")
        signed_final = -int(target_ramped)

        signed_final = self._publish_signed_target(signed_final, force_zero=(signed_final == 0 and correction.get("active")), reason=("CROSS_CHARGE_NEUTRALIZATION" if signed_final == 0 and correction.get("active") else "AUTO_DISCHARGE"))
        final_output = max(0, -signed_final)

        with self.state.lock:
            self.state.last_input_power = max(0, signed_final)
            self.state.last_output_power = final_output
            self.state.current_target_power = max(self.state.last_input_power, self.state.last_output_power)
            self.state.last_target_before_smoothing = raw_target
            self.state.last_target_after_power_limit = target
            self.state.target_power_limit_reason = power_limit_reason
            self.state.last_target_after_smoothing = target_smoothed
            self.state.last_target_after_ramp = self.state.current_target_power
            self.state.control_reason = correction.get("reason") if correction.get("active") else "Netzbezug erkannt -> Zendure entlädt"
            self.state.technical_control_path = "GRID -> CROSS_CHARGE -> DISCHARGE_CONTROL -> OUTPUT" if correction.get("active") else "GRID -> DISCHARGE_CONTROL -> OUTPUT"
            self.state.last_control_action = f"DISCHARGE -> {signed_final} W"
        self.state.set_mode("HOLD" if signed_final == 0 and correction.get("active") else "DISCHARGE")

        if cfg.get("LOG_CONTROL", False):
            self.log(f"[CTRL] Entladen: raw={raw_target} smooth={target_smoothed} ramp={target_ramped} final={signed_final}")

    def handle_charge(self, cfg: Dict[str, Any], grid_power: float) -> None:
        mode = self._fast_capture_prepare_mode(cfg)
        with self.state.lock:
            soc = self.state.battery_soc
            physical_last_input = int(self.state.last_input_power or 0)
            last_output = int(self.state.last_output_power or 0)
            effective = int(self.state.effective_export_power or 0)
            stored_baseline = int(self.state.fast_capture_baseline_target_w or 0)
            stored_overlay = int(self.state.fast_capture_overlay_w or 0)

        # Active Fast commands B+O. The next slow baseline must continue from B,
        # never from the physically commanded combined target B+O. The same
        # isolated B is used for one cycle when leaving active mode.
        use_isolated_baseline = bool(
            (mode == "active" and stored_overlay > 0)
            or self._fast_capture_return_to_baseline_pending
        )
        last_input = stored_baseline if use_isolated_baseline else physical_last_input
        if self._care_pv_live_active or self._care_pv_return_to_baseline_pending:
            last_input = self._care_pv_baseline_target_w

        if soc is None:
            self._fast_capture_force_zero("ZENDURE_SOC_STALE")
            self.state.add_limiter("SOC_STALE")
            self.safe_state("Ladung blockiert: Zendure SOC fehlt")
            return
        if soc >= cfg["MAX_SOC_PERCENT"]:
            self._fast_capture_force_zero("MAX_SOC_LIMIT")
            self.state.add_limiter("MAX_SOC")
            self.soc_limit_hold(
                "Ladung beendet: Maximal-SOC erreicht",
                "MAX_SOC",
                technical_path="AUTO -> MAX_SOC -> HOLD",
            )
            return

        if last_output > 0:
            self._fast_capture_force_zero("DIRECTION_TRANSITION")
            self.ramp_down_discharge(
                cfg,
                "Wechsel auf Ladung: Entladeleistung wird erst reduziert",
            )
            return

        harvest_active = self._rest_surplus_is_active()
        thresholds = self._rest_surplus_thresholds(cfg)
        export_w = max(0.0, -float(grid_power or 0.0))
        with self.state.lock:
            second_power = float(self.state.sma_battery_display_power or 0.0)
        harvest_near_saturation = bool(
            harvest_active
            and second_power >= thresholds.get("saturation", 0)
            and export_w > 0
        )

        low_surplus = bool(
            not harvest_active
            and effective < cfg.get("MIN_EFFECTIVE_SURPLUS_FOR_CHARGE_W", 150)
        )
        fast_candidate_range = bool(
            mode in {"shadow", "active"}
            and effective >= FAST_CAPTURE_MIN_EXPORT_W
        )
        fast_release_needed = bool(mode == "active" and stored_overlay > 0)

        # Exact V16.2.5 path when Fast cannot matter. Shadow may still calculate
        # diagnostics, but the real command remains the old ramp-down path.
        if (
            low_surplus
            and not fast_candidate_range
            and not fast_release_needed
            and not self._fast_capture_return_to_baseline_pending
            and not self._care_pv_live_active
            and not self._care_pv_return_to_baseline_pending
            and self.state.care_pv_shadow_extra_w <= 0
        ):
            if mode == "shadow":
                step = int(
                    cfg.get(
                        "SMA_GUARD_RAMP_DOWN_W",
                        cfg.get("MAX_POWER_STEP_W", 150),
                    )
                )
                shadow_baseline = max(0, last_input - step)
                self._fast_capture_step(cfg, grid_power, shadow_baseline)
            self.state.add_limiter("LOW_EFFECTIVE_SURPLUS")
            self.ramp_down_charge(
                cfg,
                "Keine sichere PV-Überschussladung nach Zusatzbatterie-/Cross-Charge-Abzug",
            )
            return

        if low_surplus:
            # Preserve V16.2.5 baseline semantics below the 150-W threshold.
            # Only O may still capture a real 100..149-W export.
            step = int(
                cfg.get(
                    "SMA_GUARD_RAMP_DOWN_W",
                    cfg.get("MAX_POWER_STEP_W", 150),
                )
            )
            raw_target = max(0, last_input - step)
            target = raw_target
            target_smoothed = target
            target_ramped = target
            power_limit_reason = "NONE"
            control_reason = "Keine sichere PV-Überschussladung; Baseline wird reduziert"
            self.state.add_limiter("LOW_EFFECTIVE_SURPLUS")
        else:
            if harvest_active:
                self.state.add_limiter("REST_SURPLUS_HARVEST")
                harvest_target = self._rest_surplus_charge_pressure_target(
                    cfg,
                    grid_power,
                    int(last_input or 0),
                )
                harvest_reason = str(harvest_target.get("reason") or "NONE")
                if harvest_reason in {
                    "SMA_NEAR_LIMIT",
                    "HIGH_SMA_SOC",
                    "HIGH_SMA_SOC_SMA_NEAR_LIMIT",
                    "SMA_FULL_OR_IDLE",
                    "EXPORT_HOLD",
                }:
                    raw_target = int(harvest_target.get("target", 0))
                    if raw_target <= 0 and export_w >= thresholds.get("min_export", 80):
                        raw_target = int(harvest_target.get("target", 0))
                        with self.state.lock:
                            self.state.harvest_limiter_reason = "LATCH_RECOVERY"
                    semantics = str(harvest_target.get("target_semantics") or "")
                    selected = str(harvest_target.get("target_selected_by") or "")
                    if semantics == "INCREMENTAL_FALLBACK":
                        control_reason = (
                            f"Restüberschuss-Ernte: {harvest_reason} mit inkrementellem AUTO-Fallback "
                            f"({harvest_target.get('fallback_reason') or 'Referenz unsicher'})"
                        )
                    else:
                        control_reason = (
                            f"Restüberschuss-Ernte: {harvest_reason}, 0-W-Netzziel, "
                            f"Auswahl {selected or 'EXPORT_CAPTURE'}"
                        )
                elif harvest_near_saturation:
                    raw_target = int(harvest_target.get("target", 0))
                    control_reason = (
                        "Restüberschuss-Ernte: Primärspeicher nahe Ladegrenze, 0-W-Netzziel"
                    )
                else:
                    if export_w >= thresholds.get("min_export", 80):
                        raw_target = last_input + int(
                            effective * cfg.get("CONTROL_GAIN", 0.30)
                        )
                        self._reset_rest_surplus_harvest(
                            "LATCH_RECOVERY_TO_AUTO_GRID_EXPORT"
                        )
                        control_reason = (
                            "Restüberschuss-Ernte: Latch-Recovery, AUTO_GRID_EXPORT übernimmt"
                        )
                    else:
                        raw_target = last_input
                        control_reason = (
                            "Restüberschuss-Ernte: Ladeziel wird gehalten; "
                            "kein bestätigter Export-/High-SOC-Grund"
                        )
            else:
                raw_target = last_input + int(
                    effective * cfg.get("CONTROL_GAIN", 0.30)
                )
                control_reason = "PV-Überschuss erkannt -> Zendure lädt"

            target = max(0, min(raw_target, int(cfg["MAX_CHARGE_POWER_W"])))
            power_limit_reason = (
                "CONFIG_MAX_CHARGE_POWER"
                if target != max(0, raw_target)
                else "NONE"
            )
            if power_limit_reason != "NONE":
                self.state.add_limiter(power_limit_reason)
            target_smoothed = self.smooth_transition(last_input, target, cfg)
            target_ramped = self.limit_power_step(last_input, target_smoothed, cfg)

        baseline_target = max(0, int(target_ramped))
        # Stage 1 is an ABSOLUTE PV candidate, not B + another energy claim.
        # Shadow is already gated by independently fresh AC observations,
        # command readiness, distinct samples, SOC/season, and import backoff.
        # The normal baseline is built above, without the prior Care output.
        care_absolute = max(0, int(self.state.care_pv_shadow_candidate_w or 0))
        care_requested = bool(
            self._battery_care_reserve_soc(cfg) is not None
            and soc is not None
            and soc < self._battery_care_reserve_soc(cfg)
            and self.state.care_pv_shadow_extra_w > 0
        )
        care_target = min(int(self._fast_capture_effective_zendure_limit_w(cfg)),
                          max(baseline_target, care_absolute)) if care_requested else baseline_target
        if care_target > baseline_target:
            # Care has already allocated the absolute available power: Fast
            # Capture must not reallocate the same export as B+O.
            self._fast_capture_force_zero("BATTERY_CARE_PV_PRIORITY")
            combined_target = care_target
            self.state.add_limiter("BATTERY_CARE_PV_PRIORITY")
        else:
            combined_target = self._fast_capture_step(
                cfg, grid_power, baseline_target,
            )

        correction = self._apply_symmetric_cross_charge_limit(
            cfg,
            int(combined_target),
        )
        if correction.get("active"):
            # Cross-Charge outranks Fast. Remove O and re-evaluate the existing
            # protection against B only; never leave a hidden residual overlay.
            self._fast_capture_force_zero("CROSS_CHARGE_ACTIVE")
            correction = self._apply_symmetric_cross_charge_limit(
                cfg,
                int(baseline_target),
            )
        signed_final = int(correction.get("target", baseline_target))
        if correction.get("active"):
            # No hidden Care contribution survives Cross-Charge veto.
            care_target = baseline_target

        signed_final = self._publish_signed_target(
            signed_final,
            force_zero=(signed_final == 0 and correction.get("active")),
            reason=(
                "CROSS_CHARGE_NEUTRALIZATION"
                if signed_final == 0 and correction.get("active")
                else "AUTO_CHARGE"
            ),
        )
        final_input = max(0, signed_final)
        self._fast_capture_return_to_baseline_pending = False
        self._care_pv_baseline_target_w = baseline_target
        self._care_pv_live_active = bool(
            not correction.get("active") and care_target > baseline_target
            and final_input > baseline_target
        )
        if self._care_pv_live_active:
            with self.state.lock:
                self.state.care_dispatched_stage = "PV_PRIORITY_REQUESTED"
                self.state.care_dispatched_target_w = int(final_input)
        self._care_pv_return_to_baseline_pending = False
        # Standard PV/Harvest/Fast arbitration has now replaced a former
        # grid-care input; never leave stale grid ownership latched.
        self._care_grid_live_active = False

        with self.state.lock:
            self.state.last_output_power = max(0, -signed_final)
            self.state.last_input_power = final_input
            self.state.current_target_power = max(
                self.state.last_input_power,
                self.state.last_output_power,
            )
            self.state.last_target_before_smoothing = raw_target
            self.state.last_target_after_power_limit = target
            self.state.target_power_limit_reason = power_limit_reason
            self.state.last_target_after_smoothing = target_smoothed
            self.state.last_target_after_ramp = self.state.current_target_power
            self.state.control_reason = (
                correction.get("reason")
                if correction.get("active")
                else control_reason
            )
            if correction.get("active"):
                self.state.technical_control_path = (
                    "GRID -> CROSS_CHARGE -> CHARGE_CONTROL -> INPUT"
                )
            elif self._care_pv_live_active:
                self.state.technical_control_path = (
                    "GRID -> BATTERY_CARE_PV -> CHARGE_CONTROL -> INPUT"
                )
            elif mode == "active" and self.state.fast_capture_overlay_w > 0:
                self.state.technical_control_path = (
                    "GRID -> FAST_CAPTURE -> CHARGE_CONTROL -> INPUT"
                )
            elif harvest_active:
                self.state.technical_control_path = (
                    "GRID -> REST_SURPLUS_HARVEST -> CHARGE_CONTROL -> INPUT"
                )
            else:
                self.state.technical_control_path = "GRID -> CHARGE_CONTROL -> INPUT"
            self.state.last_control_action = f"CHARGE -> {signed_final} W"
        self.state.set_mode(
            "HOLD" if signed_final == 0 and correction.get("active") else "CHARGE"
        )

        if cfg.get("LOG_CONTROL", False):
            self.log(
                f"[CTRL] Laden: effective={effective} raw={raw_target} "
                f"smooth={target_smoothed} ramp={target_ramped} "
                f"fast={self.state.fast_capture_overlay_w} final={signed_final}"
            )

    def ramp_down_charge(self, cfg: Dict[str, Any], reason: str) -> None:
        with self.state.lock:
            last_input = self.state.last_input_power
        step = int(cfg.get("SMA_GUARD_RAMP_DOWN_W", cfg.get("MAX_POWER_STEP_W", 150)))
        target = max(0, last_input - step)
        target = max(0, self._publish_signed_target(target, force_zero=(target == 0), reason="CHARGE_RAMP_DOWN"))
        if self._rest_surplus_is_active():
            self.state.add_limiter("REST_SURPLUS_HARVEST")
            with self.state.lock:
                self.state.rest_surplus_exit_reason = "TARGET_ZERO" if target == 0 else "GRID_IMPORT_REDUCE"
                if target == 0:
                    self.state.rest_surplus_harvest_active = False
                    self.state.rest_surplus_entry_progress_s = 0.0
        with self.state.lock:
            self.state.last_output_power = 0
            self.state.last_input_power = target
            self.state.current_target_power = target
            self.state.last_target_before_smoothing = target
            self.state.last_target_after_power_limit = target
            self.state.target_power_limit_reason = "NONE"
            self.state.last_target_after_smoothing = target
            self.state.last_target_after_ramp = target
            self.state.control_reason = reason
            self.state.technical_control_path = "GRID -> CHARGE_RAMP_DOWN"
            self.state.last_control_action = f"CHARGE_RAMP_DOWN -> {target} W"
        self.state.set_mode("HOLD" if target == 0 else "CHARGE_RAMP_DOWN")

    def ramp_down_discharge(self, cfg: Dict[str, Any], reason: str) -> None:
        with self.state.lock:
            last_output = self.state.last_output_power
        target = max(0, last_output - int(cfg.get("MAX_POWER_STEP_W", 150)))
        applied_signed = self._publish_signed_target(-target, force_zero=(target == 0), reason="DISCHARGE_RAMP_DOWN")
        target = max(0, -int(applied_signed))
        with self.state.lock:
            self.state.last_input_power = 0
            self.state.last_output_power = target
            self.state.current_target_power = target
            self.state.last_target_before_smoothing = target
            self.state.last_target_after_power_limit = target
            self.state.target_power_limit_reason = "NONE"
            self.state.last_target_after_smoothing = target
            self.state.last_target_after_ramp = target
            self.state.control_reason = reason
            self.state.technical_control_path = "GRID -> DISCHARGE_RAMP_DOWN"
            self.state.last_control_action = f"DISCHARGE_RAMP_DOWN -> {target} W"
        self.state.set_mode("HOLD" if target == 0 else "DISCHARGE_RAMP_DOWN")

    def smooth_transition(self, old_value: int, target_value: int, cfg: Dict[str, Any]) -> int:
        factor = float(cfg.get("SMOOTHING_FACTOR", 0.25))
        return int((old_value * (1 - factor)) + (target_value * factor))

    def limit_power_step(self, old_value: int, new_value: int, cfg: Dict[str, Any]) -> int:
        diff = new_value - old_value
        max_step = int(cfg.get("MAX_POWER_STEP_W", 150))
        if abs(diff) <= max_step:
            return new_value
        self.state.add_limiter("RAMP_LIMIT")
        return old_value + max_step if diff > 0 else old_value - max_step

    def is_night_discharge_active(self, cfg: Dict[str, Any]) -> bool:
        if not cfg.get("NIGHT_DISCHARGE_ENABLED", False):
            return False
        now = datetime.now()
        start = now.replace(hour=int(cfg["NIGHT_START_HOUR"]), minute=int(cfg["NIGHT_START_MINUTE"]), second=0, microsecond=0)
        end = now.replace(hour=int(cfg["NIGHT_END_HOUR"]), minute=int(cfg["NIGHT_END_MINUTE"]), second=0, microsecond=0)
        if end <= start:
            return now >= start or now <= end
        return start <= now <= end

    def determine_cycle_required_sources(self, cfg: Dict[str, Any]) -> list:
        """Return data sources required by the current mode/path.

        This is a diagnostic contract, not a second control algorithm. The mode
        handlers still perform the actual safety decisions. The returned list is
        used by the freshness/validity model to make the final decision path
        auditable in UI, CSV and tests.
        """
        with self.state.lock:
            mode = self.state.current_mode
            path = self.state.technical_control_path
            active_limiters = set(self.state.active_limiters)
            action = self.state.last_control_action

        required = []

        def require(source: str) -> None:
            if source not in required:
                required.append(source)

        if path.startswith("GRID") or "SHELLY_STALE" in active_limiters:
            require("grid")

        if (
            mode in {
                "CHARGE", "DISCHARGE", "CHARGE_RAMP_DOWN", "DISCHARGE_RAMP_DOWN",
                "BLOCKED_BY_SMA", "NIGHT_DISCHARGE", "MANUAL_FIXED_CHARGE",
                "MANUAL_FIXED_DISCHARGE",
            }
            or "SOC_STALE" in active_limiters
            or "MIN_SOC" in active_limiters
            or "MAX_SOC" in active_limiters
            or "NIGHT_RESERVE_SOC" in active_limiters
        ):
            require("soc")

        command_modes = {
            "SAFE_STATE", "STOP_HOLD", "CHARGE", "DISCHARGE", "CHARGE_RAMP_DOWN",
            "DISCHARGE_RAMP_DOWN", "BLOCKED_BY_SMA", "NIGHT_DISCHARGE",
            "MANUAL_FIXED_CHARGE", "MANUAL_FIXED_DISCHARGE",
        }
        if cfg.get("MQTT_DISCONNECTED_SAFE_STATE", False) or mode in command_modes:
            require("mqtt_command_path")

        if cross_charge_enabled(cfg) and (
            "REST_SURPLUS_HARVEST" in path
            or "CROSS_CHARGE" in path
            or "EVCC_STALE" in active_limiters
            or "SMA_DISCHARGE" in active_limiters
        ):
            require("second_battery")

        return required

    def update_charge_acceptance_diagnostic(self, cfg: Dict[str, Any]) -> None:
        target_w = max(0, int(self.state.last_input_power or 0))
        reference_w, _ = self._confirmed_charge_reference(cfg, target_w)
        result = classify_charge_acceptance(
            soc_percent=self.state.battery_soc,
            max_soc_percent=cfg.get("MAX_SOC_PERCENT", 100),
            target_charge_w=reference_w or target_w,
            actual_charge_w=self.state.zendure_battery_charge_power_w,
            grid_power_w=self.state.grid_power,
            min_effective_target_w=max(1, int(cfg.get("COMMAND_EFFECT_MIN_TARGET_W", 120) or 120)),
            export_threshold_w=max(80, int(cfg.get("DEADBAND_W", 80))),
        )
        with self.state.lock:
            self.state.charge_acceptance_state = result.get("state", "ok")
            self.state.charge_acceptance_reason = result.get("reason", "-")


    def _format_measurement_fallback_event(self, status: Dict[str, Any]) -> str:
        """Format a compact runtime-log line for measurement storage fallback events.

        This is operational logger diagnostics, intentionally kept out of the
        schema-neutral internal controller snapshot used by Measurement V4.
        """
        parts = [
            "[MEASUREMENT_LOG] fallback_to_sd",
            f"count={status.get('measurement_fallback_count_since_start', '')}",
            f"primary_path={status.get('measurement_primary_path', '')}",
            f"mountpoint={status.get('measurement_primary_mountpoint', '')}",
            f"exists={status.get('measurement_primary_exists', '')}",
            f"is_mount={status.get('measurement_primary_is_mount', '')}",
            f"writable={status.get('measurement_primary_writable', '')}",
            f"free_mb={status.get('measurement_primary_free_mb', '')}",
            f"failure_reason={status.get('measurement_primary_failure_reason', '')}",
            f"exception={status.get('measurement_primary_exception', '')}",
            f"fallback_path={status.get('measurement_log_path', '')}",
        ]
        return " ".join(str(part).replace("\n", " ") for part in parts)

    def _manual_counterflow_ac_qualified_locked(self, cfg, mono):
        """Require a coherent admitted AC pair without current direction conflict."""
        st = self.state
        if not st._command_bound_device or st._command_bound_device != cfg.get("DEVICE_ID"):
            return False
        limit = min(15.0, float(cfg.get("ZENDURE_POWER_STALE_TIMEOUT_SECONDS", 90)))
        if not math.isfinite(limit) or limit <= 0:
            return False
        def current(source, prop):
            record = st._ac_raw_observations.get((source, prop))
            if record is None or record[0] is None:
                return None
            age_limit = limit
            if source == "Lokale API":
                if (not cfg.get("ZENDURE_LOCAL_API_USE_FOR_TELEMETRY", False)
                        or not st._command_http_admitted or not st.zendure_local_api_snapshot_valid
                        or record[3] != st.http_soc_context(cfg, st._command_http_generation)):
                    return None
                age_limit = min(age_limit, st.zendure_local_api_snapshot_stale_after_s)
            elif source != "MQTT" or record[3][:3] != st._ac_mqtt_context(cfg):
                return None
            age = st._mqtt_observation_age(mono, record[1])
            return record if age is not None and age <= age_limit else None
        contexts = []
        for prop, (attr, epoch_attr) in st._ac_property_fields().items():
            source = st._selected_power_owners.get(attr)
            record = current(source, prop)
            if (record is None or record[1] != st._power_received_monotonic.get(attr)
                    or record[0] != getattr(st, attr) or record[2] != getattr(st, epoch_attr)):
                return False
            alternative = current("Lokale API" if source == "MQTT" else "MQTT", prop)
            if alternative is not None and (alternative[0] >= 20) != (record[0] >= 20):
                return False
            contexts.append((source, record[3]))
        return len(contexts) == 2 and contexts[0] == contexts[1]

    def _manual_counterflow_primary_locked(self, cfg, now, mono):
        """Read admitted primary power only, not the derived display cache."""
        st = self.state
        if not primary_storage_integration_enabled(cfg) or not st.primary_storage_data_available:
            return None
        profile = primary_storage_source_profile(cfg)
        if st.primary_storage_source_profile != profile or st.last_sma_battery_update_monotonic is None:
            return None
        try:
            if profile == PROFILE_MODBUS_TEMPLATE:
                template = get_primary_storage_template(cfg.get("SECOND_BATTERY_MODBUS_TEMPLATE", "sma_sunny_island"))
                host, port, unit = resolve_modbus_endpoint(cfg, template)
                if (st.primary_storage_source_type != "modbus_tcp" or st._primary_modbus_generation <= 0
                        or st.primary_storage_template_id != template.template_id
                        or st.primary_storage_endpoint != f"{host}:{port}" or st.primary_storage_unit_id != unit):
                    return None
                sign = 1
            else:
                context = primary_mqtt_context(cfg)
                receipt = st._primary_mqtt_receipts.get("power")
                if (st.primary_storage_source_type != "mqtt" or context is None
                        or st._primary_mqtt_context != context or not st.mqtt_connected
                        or receipt is None or not receipt[2] or receipt[0] != st.last_sma_battery_update_monotonic):
                    return None
                sign = float(cfg.get("SECOND_BATTERY_DISCHARGE_SIGN", cfg.get("EVCC_SMA_DISCHARGE_SIGN", 1)))
                if sign not in (-1, 1):
                    return None
            age = st.primary_observation_age(now_epoch=now, now_monotonic=mono)
            timeout = float(cfg.get("SECOND_BATTERY_STALE_TIMEOUT_SECONDS", cfg.get("EVCC_STALE_TIMEOUT_SECONDS", 30)) or 30)
            power = st.sma_battery_power
            if (age is None or not math.isfinite(timeout) or not 0 <= age <= timeout
                    or isinstance(power, bool) or not isinstance(power, (int, float)) or not math.isfinite(power)):
                return None
            return -power * sign
        except (ValueError, TypeError, OverflowError):
            return None

    def _update_protection_execution_diagnostic(self, cfg: Dict[str, Any]) -> None:
        """Publish live diagnostic facts only, never modify the dispatch path."""
        allowed = self._config_control_allowed()
        if isinstance(self.mqtt, MqttBridge):
            self.mqtt.observe_local_command_transport()
        with self.state.lock:
            st = self.state
            demand = st.protection_demand_observation
            if demand is None or demand.cycle_id != st.loop_counter:
                st.protection_execution_observation = None
                st._protection_incident_sample = None
                return
            now, mono = time.time(), time.monotonic()
            age = st.soc_observation_age(now_epoch=now, now_monotonic=mono)
            receipt = st._soc_received_monotonic
            stamp = st.last_soc_update_epoch
            sample_id = (f"SOC:mono:{float(receipt).hex()}" if receipt is not None else
                         f"SOC:{stamp}" if stamp is not None else None)
            try:
                current = bool(demand.soc is not None and demand.soc_sample_id == sample_id
                               and demand.soc == st.battery_soc and demand.mode == str(cfg.get("MANUAL_MODE", "AUTO"))
                               and age is not None and 0 <= age <= float(cfg.get("SOC_STALE_TIMEOUT_SECONDS", 90)))
            except (TypeError, ValueError, OverflowError):
                current = False
            blocker = ("CONFIGURATION_UNAVAILABLE" if not allowed or not demand.configuration_usable else
                       "UNRESOLVED_WRITE" if st.has_unresolved_write else
                       "COMMAND_CONTINUITY_UNAVAILABLE" if st.command_continuity_arm_failed else
                       "MQTT_DISCONNECTED" if not self._direct_http() and not st.mqtt_connected else
                       "MQTT_LOCAL_TRANSPORT_UNAVAILABLE" if not self._direct_http() and st.mqtt_local_transport_unavailable else
                       "LATE_EFFECT_GUARD" if self._late_effect_guard_active else
                       "SAFE_STATE" if st.current_mode == "SAFE_STATE" else
                       "EXTERNAL_EVCC_OVERRIDE" if self._external_veto(cfg) else
                       "MQTT_COMMAND_PATH_UNAVAILABLE" if not self._direct_http() and not st.mqtt_command_path_valid else None)
            def directional_blocker(charge):
                direction = INTENT_CHARGE if charge else INTENT_DISCHARGE
                budget_blocked_now = (self._http_zero_budget_blocked_intent == direction
                    and self._http_zero_recovery_block_reason() in st.active_limiters)
                if ((budget_blocked_now or (st.command_not_effective_active and st.command_desired_intent == direction))
                        and self._recovery_waiting_for_change(direction)
                        and ac is not None and (ac * (1 if charge else -1) <= 0
                            or (budget_blocked_now and manual_limit_mismatch
                                and demand.mode == ("FIXED_CHARGE" if charge else "FIXED_DISCHARGE")))):
                    return self._http_zero_recovery_block_reason()
                prefix = "ZENDURE_CHARGE_CAP_" if charge else "ZENDURE_DISCHARGE_CAP_"
                if any(str(x).startswith(prefix) for x in st.active_limiters):
                    return "DEVICE_POWER_CAP_BLOCKED"
                key = "MAX_CHARGE_POWER_W" if charge else "MAX_DISCHARGE_POWER_W"
                if cfg.get(key) == 0:
                    return "CONFIGURED_POWER_LIMIT_ZERO"
                # This cycle's isolated dynamic-limit wait is a lack of
                # control authority, not a direction-change preparation.
                # Keep the independent observed AC flow as a separate fact.
                # Never reuse an earlier cycle's limiter as a new blocker.
                if (st.command_state_gate_state == COMMAND_GATE_WAIT_FULL_STATE
                        and st.command_desired_intent == direction):
                    for reason in ("DYNAMIC_ACTIVE_LIMIT_READBACK_CONFLICT",
                                   "DYNAMIC_ACTIVE_LIMIT_READBACK_STALE"):
                        if reason in st.active_limiters:
                            return reason
                return None
            # Both AC properties must be current; no legacy or pack-power
            # substitution, nor success inferred from an old effect flag.
            ac = None
            ac_age = st.selected_ac_power_age(now_epoch=now, now_monotonic=mono)
            if (demand.configuration_usable and st._power_live_admission_seen
                    and ac_age is not None and 0 <= ac_age <= 15):
                obs = self._command_power_observation(now, cfg)
                if (obs["valid"] and obs["source"] == "independent_observation"
                        and obs["confidence"] in {"HIGH", "MEDIUM"}):
                    ac = obs["signed"]
            counterflow_applicable = bool(allowed and demand.configuration_usable
                and demand.mode == str(cfg.get("MANUAL_MODE", "AUTO"))
                and (demand.mode not in {"FIXED_CHARGE", "FIXED_DISCHARGE"}
                     or self._manual_counterflow_ac_qualified_locked(cfg, mono)))
            primary = (self._manual_counterflow_primary_locked(cfg, now, mono)
                       if counterflow_applicable and demand.mode in {"FIXED_CHARGE", "FIXED_DISCHARGE"} else None)
            # Diagnostic only: a deduped current fixed request can remain
            # materially different from freshly qualified active-limit and AC
            # observations. Do not equate any nonzero flow with fulfilment.
            # Do not broaden retry authority or infer a physical acceptance
            # failure when the requested register already matches.
            manual_limit_mismatch = False
            desired = self._desired_command_batch
            if (isinstance(self.mqtt, MqttBridge) and current and blocker is None
                    and demand.manual_demand == "REQUIRED" and desired is not None
                    and demand.mode in {"FIXED_CHARGE", "FIXED_DISCHARGE"}
                    and desired.reason == "MANUAL_" + demand.mode
                    and st.current_mode == desired.reason
                    and desired.signed_target_w == self._current_signed_target()
                    and desired.sequence_id == st.command_desired_sequence_id
                    and desired.intent == st.command_desired_intent
                    and st.command_state_gate_state == COMMAND_GATE_READY
                    and st.command_publish_event == "COMMAND_BATCH_DEDUPED"
                    and not self._preparation_pending and not st.command_neutralization_active
                    and st._command_bound_device == cfg.get("DEVICE_ID")
                    and ac is not None and ac * desired.signed_target_w > 0):
                target = desired.signed_target_w
                tolerance = max(10, int(cfg.get("COMMAND_EFFECT_TOLERANCE_W", 80) or 80),
                                int(round(abs(target) * max(0.0, float(cfg.get("COMMAND_EFFECT_TOLERANCE_PERCENT", 10) or 0.0)) / 100.0)))
                max_age = max(5, int(cfg.get("ZENDURE_COMMAND_STATE_FRESH_SECONDS", 30) or 30))
                if st.refresh_bound_command_match(max_age) and st.zendure_command_state_complete:
                    active_field = "INPUT_LIMIT" if target > 0 else "OUTPUT_LIMIT"
                    limit = (st.zendure_command_input_limit_w if target > 0
                             else st.zendure_command_output_limit_w)
                    manual_limit_mismatch = bool(
                        st.command_readback_mismatch_fields == active_field
                        and type(limit) is int and limit > 0
                        and abs(limit - abs(target)) > tolerance and abs(ac - target) > tolerance)
            previous = st.protection_execution_observation
            st.protection_execution_observation = assess_execution(
                demand, observed_epoch=now, demand_current=current,
                common_blocker=blocker, preparing=bool(self._preparation_pending or
                    st.command_state_gate_state in {COMMAND_GATE_WAIT_SMART_MODE, COMMAND_GATE_WAIT_FULL_STATE}),
                charge_blocker=directional_blocker(True), discharge_blocker=directional_blocker(False),
                observed_ac_signed_w=ac,
                previous_critical_need_seen=bool(previous and previous.critical_need_seen),
                primary_signed_w=primary, counterflow_threshold_w=self._cross_charge_thresholds(cfg)[0],
                counterflow_applicable=counterflow_applicable,
                manual_active_limit_mismatch=manual_limit_mismatch)
            st.capture_protection_incident_sample(cfg, mono)

    def finish_cycle(self, cfg: Dict[str, Any], loop_start: float) -> None:
        with self.state.lock:
            self.state.last_loop_duration_ms = round((time.time() - loop_start) * 1000.0, 3)
            self.state.last_limit_reason = ", ".join(self.state.active_limiters) if self.state.active_limiters else "none"
            path = self.state.technical_control_path
            path_tokens = {
                token.strip().upper()
                for token in str(path or "").split("->")
                if token.strip()
            }
            mode = self.state.current_mode
            # A stale technical path is not evidence that this cycle admitted
            # a grid observation. Preserve the actual admission decision.
            self.state.grid_power_used_for_control = (
                self.state.grid_power_used_for_control and path.startswith("GRID"))
            self.state.effective_export_power_used_for_control = self.state.grid_power_used_for_control and (
                "CHARGE_CONTROL" in path_tokens
                or "CROSS_CHARGE" in path_tokens
                or "REST_SURPLUS_HARVEST" in path_tokens
            )
            self.state.soc_used_for_control = (
                mode in {
                    "CHARGE", "DISCHARGE", "CHARGE_RAMP_DOWN", "DISCHARGE_RAMP_DOWN",
                    "BLOCKED_BY_SMA", "NIGHT_DISCHARGE", "MANUAL_FIXED_CHARGE",
                    "MANUAL_FIXED_DISCHARGE",
                }
                or any(limiter in self.state.active_limiters for limiter in ("SOC_STALE", "MIN_SOC", "MAX_SOC"))
            )
            command_modes = {
                "SAFE_STATE", "STOP_HOLD", "CHARGE", "DISCHARGE", "CHARGE_RAMP_DOWN",
                "DISCHARGE_RAMP_DOWN", "BLOCKED_BY_SMA", "NIGHT_DISCHARGE",
                "MANUAL_FIXED_CHARGE", "MANUAL_FIXED_DISCHARGE",
            }
            self.state.mqtt_command_path_used_for_control = mode in command_modes
            if not self.state.grid_power_used_for_control:
                self.state.effective_export_power_valid = False

        self._timed_phase("cycle_display_metrics_ms", self.update_cycle_display_metrics, cfg)
        required_sources = self.determine_cycle_required_sources(cfg)
        self.state.set_control_source_requirements(required_sources)
        if isinstance(self.mqtt, MqttBridge):
            self.mqtt.observe_local_command_transport()
        self.state.update_data_validity_model(cfg)
        self._update_command_readback_diagnostics(cfg)
        if self._config_control_allowed():
            self._update_late_effect_guard_state()
        self._timed_phase("charge_acceptance_diag_ms", self.update_charge_acceptance_diagnostic, cfg)
        if self._config_control_allowed():
            self._timed_command_effect_phase(self.update_command_effect_monitor, cfg)
        self._update_protection_execution_diagnostic(cfg)
        self._timed_phase("graph_snapshot_ms", self.state.record_graph_point, int(cfg.get("GRAPH_HISTORY_LIMIT", 300)))
        try:
            last_row = self.state.snapshot()["graph_history"][-1]
            log_status = self._timed_phase("measurement_logging_ms", self.csv_logger.log, cfg, last_row)
            if log_status.get("measurement_fallback_event"):
                self.app_logger.log(cfg, self._format_measurement_fallback_event(log_status))
            self.state.set_measurement_log_status(log_status)
        except Exception as exc:
            self.state.set_error(f"Messdaten-Logging pausiert: {exc}")
            self.state.set_measurement_log_status({
                "measurement_log_status": "error",
                "measurement_log_status_reason": str(exc),
            })
