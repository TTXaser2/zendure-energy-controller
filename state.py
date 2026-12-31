# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 Eduard Fuchs <info@eduardfuchs.de>
#
# This file is part of Zendure Energy Controller.
# See LICENSE, NOTICE and DISCLAIMER.md for license, attribution and warranty information.

import hashlib
import json
import math
import threading
import time
import uuid
from collections import deque
from dataclasses import asdict, dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Deque, Dict, List, Optional

from command_readback_evidence import CORE, PROPERTIES, CommandReadbackEvidence, evidence_value
from cross_charge import primary_mqtt_context
from measurement import (derive_zendure_actual_power, grid_power_or_none, parse_grid_power,
                         signed_zendure_target_w, telemetry_int)
from zendure_power_observation import derive_zendure_power_observation
from freshness import DataStatus, MqttRecoveryEvidence, boolean_status, timestamp_status
from manufacturer_soc_status import ManufacturerSocStatus
from translations import limiter_text, mode_label, path_label, technical_limiter_text
from version import APP_VERSION
from safety_demand import SafetyDemand
from protection_execution import (ProtectionExecution, ProtectionIncidentSample, protection_measurement_values,
                                  protection_readiness_observation)
from battery_care_policy import CareNeedLevel
from csv_logger import compute_config_control_hash
from command_lifecycle import BatchDispatchRecord, UnresolvedCommandWrites

# Resource bounds, not telemetry validity or command thresholds. The HTTP
# parser already limits an admitted pack inventory to eight entries. Reserve
# another eight slots for the existing unbound MQTT-only compatibility path.
MAX_HTTP_PACKS = 8
MAX_LEGACY_MQTT_PACKS = 8
MAX_ZENDURE_TOPIC_RECORDS = 200
_PACK_TOPIC_FIELDS = frozenset(("maxTemp", "power", "socLevel", "state"))
_HEADUNIT_TOPIC_FIELDS = {
    "sensor": frozenset(("electricLevel", "gridInputPower", "outputHomePower", "packInputPower",
                         "outputPackPower", "gridOffPower", "solarInputPower", "hyperTmp",
                         "chargeMaxLimit", "gridOffMode", "socStatus")),
    "number": frozenset(("inputLimit", "outputLimit", "inverseMaxPower", "chargeMaxLimit", "gridOffMode")),
    "select": frozenset(("acMode", "gridOffMode")),
    "switch": frozenset(("smartMode",)),
}


def power_flow_meaning(value: float, positive_label: str = "Netzbezug", negative_label: str = "Einspeisung", deadband: float = 1.0) -> str:
    if value > deadband:
        return positive_label
    if value < -deadband:
        return negative_label
    return "nahe 0 W"


def sma_power_meaning(value: float, deadband: float = 1.0) -> str:
    # Darstellungslogik: positive Werte bedeuten Ladung, negative Werte bedeuten Entladung.
    if value > deadband:
        return "Primärspeicher lädt"
    if value < -deadband:
        return "Primärspeicher entlädt"
    return "nahe 0 W"


def primary_usable_soc_percent(raw_soc: Optional[float], discharge_floor_soc: Optional[float]) -> Optional[float]:
    """Normalize raw primary-storage SOC to the currently usable discharge span.

    This is diagnostic only in Block A. It must not replace raw SOC in physical
    state detection or control decisions.
    """
    if raw_soc is None or discharge_floor_soc is None:
        return None
    raw = float(raw_soc)
    floor = float(discharge_floor_soc)
    if not 0.0 <= raw <= 100.0 or not 0.0 <= floor < 100.0:
        return None
    usable = ((raw - floor) / (100.0 - floor)) * 100.0
    return max(0.0, min(100.0, usable))


class SafeStateCause(str, Enum):
    """Current fault identity, never an authority reconstructed from display text."""

    NONE = "NONE"
    UNKNOWN = "UNKNOWN"
    NIGHT_SOC_STALE = "NIGHT_SOC_STALE"
    HTTP_SEQUENCE = "HTTP_SEQUENCE"
    GRID_STALE = "GRID_STALE"


@dataclass
class ControllerState:
    startup_epoch: float = field(default_factory=time.time)
    startup_time: datetime = field(default_factory=datetime.now)
    lock: threading.RLock = field(default_factory=threading.RLock, repr=False)

    # Leistung / Regelung
    raw_grid_power: float = 0.0
    grid_power: float = 0.0
    current_rule_deviation: float = 0.0
    effective_export_power: int = 0
    effective_export_power_valid: bool = False
    effective_export_power_used_for_control: bool = False
    grid_power_available: bool = False
    grid_power_fresh: bool = False
    grid_power_valid: bool = False
    grid_power_used_for_control: bool = False
    grid_power_age_seconds: Optional[int] = None
    grid_power_validity_reason: str = "GRID_MISSING"
    grid_meter_source: str = "shelly_http"
    raw_grid_source: str = "Shelly-kompatible HTTP-Quelle"
    grid_rejected_count_since_start: int = 0
    grid_last_rejected_time: str = "-"
    grid_last_rejected_reason: str = ""
    grid_last_rejected_code: str = ""
    grid_last_rejected_value_w: Optional[float] = None
    last_input_power: int = 0
    last_output_power: int = 0
    # Zendure Headunit/System-Istleistung. Historisch wurden packInputPower
    # und outputHomePower direkt als "Laden/Entladen" dargestellt. In der
    # Praxis ist für die tatsächlich an der Headunit erreichte Ladeleistung
    # insbesondere gridInputPower relevant; daher führen wir die Rohsensoren
    # separat und berechnen daraus eine konsistente Systemleistung:
    # positiv = Ladung, negativ = Entladung.
    actual_zendure_charge_power: int = 0
    actual_zendure_discharge_power: int = 0
    actual_zendure_grid_input_power: int = 0
    actual_zendure_output_pack_power: int = 0
    actual_zendure_grid_off_power: int = 0
    actual_zendure_solar_input_power: int = 0
    actual_zendure_pack_input_update_epoch: Optional[float] = None
    actual_zendure_output_home_update_epoch: Optional[float] = None
    actual_zendure_grid_input_update_epoch: Optional[float] = None
    actual_zendure_output_pack_update_epoch: Optional[float] = None
    actual_zendure_grid_off_update_epoch: Optional[float] = None
    actual_zendure_solar_input_update_epoch: Optional[float] = None
    # Grid-connected AC effect used by control/scenario reconstruction.
    actual_zendure_system_charge_power: int = 0
    actual_zendure_system_discharge_power: int = 0
    actual_zendure_system_signed_power: int = 0
    # Orthogonal electrical boundaries introduced by RC12.
    zendure_grid_signed_power_w: int = 0
    zendure_grid_import_power_w: int = 0
    zendure_grid_output_power_w: int = 0
    zendure_battery_signed_power_w: int = 0
    zendure_battery_charge_power_w: int = 0
    zendure_battery_discharge_power_w: int = 0
    zendure_offgrid_power_w: int = 0
    zendure_offgrid_active: bool = False
    zendure_power_balance_residual_w: int = 0
    # Independent physical-direction observation.  Unlike the legacy signed
    # value above, this model never uses the requested limit as sole direction
    # evidence.  Ambiguous packInputPower remains directionally unknown while
    # its magnitude can still prove that a 0-W neutralisation has not worked.
    zendure_power_observation_direction: str = "UNKNOWN"
    zendure_power_observation_confidence: str = "NONE"
    zendure_power_observation_signed_w: Optional[int] = None
    zendure_power_observation_magnitude_w: int = 0
    zendure_power_observation_reason: str = "Noch keine unabhängige Leistungsbeobachtung."
    zendure_power_observation_updated_epoch: Optional[float] = None
    current_target_power: int = 0
    # CP10: truthful per-controller-cycle Battery Care discharge boundary.
    # These are NOT inferred from a settings switch or browser polling.
    protection_demand_observation: Optional[SafetyDemand] = None
    protection_execution_observation: Optional[ProtectionExecution] = None
    _protection_incident_sample: Optional[ProtectionIncidentSample] = field(default=None, repr=False)
    protection_incident_persistence: str = "NOT_CHECKED"
    protection_history_gap: Optional[bool] = None
    _protection_pending_incidents: Dict[tuple, ProtectionIncidentSample] = field(default_factory=dict, repr=False)
    _protection_pending_overflow: bool = field(default=False, repr=False)
    care_policy_valid: bool = False
    care_in_season: bool = False
    care_effective_discharge_floor_soc: Optional[int] = None
    # Only the central command owner may set this per-cycle dispatched intent.
    # It is not evidence that the battery physically accepted a charge.
    care_dispatched_stage: str = ""
    care_dispatched_target_w: int = 0
    # An unresolved Care failure remains flagged for the asynchronous,
    # persistent OperationalEventJournal. No command authority is derived
    # from these diagnostic fields.
    care_emergency_failure_confirmed: bool = False
    care_emergency_failure_event_id: str = ""
    care_emergency_failure_reason: str = ""
    care_emergency_incident_reserve_soc: Optional[int] = None
    care_emergency_episode_id: str = ""
    care_emergency_incident_persisted: bool = False
    care_emergency_incident_persistence_error: str = ""
    # Read-only CP12 PV candidate, not a published Care command/effect.
    care_pv_shadow_candidate_w: int = 0
    care_pv_shadow_extra_w: int = 0
    care_pv_shadow_reason: str = "CARE_NOT_ELIGIBLE"
    care_pv_shadow_balance_w: Optional[int] = None
    zendure_target_signed_power: int = 0
    last_target_before_smoothing: int = 0
    last_target_after_power_limit: int = 0
    target_power_limit_reason: str = "NONE"
    last_target_after_smoothing: int = 0
    last_target_after_ramp: int = 0
    cross_charge_guard_latched: bool = False
    cross_charge_last_direction: str = ""

    # V17 Fast Capture A400/R100. Baseline and overlay stay separate so the
    # fast export-capture increment can never feed back into the strategic/AUTO
    # baseline on the following cycle.
    fast_capture_mode: str = "off"
    fast_capture_active: bool = False
    fast_capture_primary_state: str = "RESERVE_UNKNOWN"
    fast_capture_block_reason: str = "MODE_OFF"
    fast_capture_baseline_target_w: int = 0
    fast_capture_desired_overlay_w: int = 0
    fast_capture_overlay_w: int = 0
    fast_capture_combined_target_w: int = 0
    fast_capture_primary_reserve_w: int = 0
    fast_capture_full_idle_progress_s: float = 0.0
    fast_capture_observation_dt_s: float = 0.0
    fast_capture_observation_distinct: bool = False
    fast_capture_attack_limited: bool = False
    fast_capture_release_limited: bool = False
    fast_capture_forced_zero_reason: str = ""
    fast_capture_activation_count: int = 0
    fast_capture_forced_zero_count: int = 0
    fast_capture_effective_zendure_limit_w: int = 0
    fast_capture_primary_max_charge_w: int = 0

    # Restüberschuss-Ernte: zustandsbehaftete Diagnosefelder.
    # Der Modus darf nur in AUTO laden, startet erst nach bestätigtem
    # SMA-Ladelimit+Export-Zustand und bleibt danach bewusst großzügig aktiv,
    # solange er dem System nicht schadet.
    rest_surplus_harvest_active: bool = False
    rest_surplus_harvest_eligible: bool = False
    rest_surplus_entry_progress_s: float = 0.0
    rest_surplus_exit_reason: str = ""
    rest_surplus_harvest_reason: str = "NONE"
    rest_surplus_harvest_block_reason: str = ""
    rest_surplus_harvest_profile: str = "default"
    harvest_season_requested: str = ""
    harvest_season_effective: str = "legacy_parallel"
    harvest_profile_confirm_s: float = 0.0
    harvest_s3_applicability: str = "NOT_APPLICABLE"
    harvest_s3_override_reason: str = ""
    rest_surplus_hold_remaining_s: float = 0.0
    rest_surplus_export_w: float = 0.0
    second_battery_charge_pressure_w: float = 0.0
    second_battery_charge_saturation_threshold_w: float = 0.0
    harvest_primary_floor_w: float = 0.0
    harvest_primary_restart_w: float = 0.0
    harvest_primary_near_limit_w: float = 0.0
    harvest_primary_target_share: float = 0.0
    harvest_primary_required_w: float = 0.0
    harvest_primary_share_reserve_w: float = 0.0
    harvest_candidate_raw_w: float = 0.0
    harvest_candidate_after_primary_w: float = 0.0
    # RC16 / RC-B: make the SMA_FULL_OR_IDLE absolute-target calculation
    # reproducible without conflating a delta, a physical observation and an
    # absolute controller target.
    harvest_target_semantics: str = "NOT_APPLICABLE"
    harvest_reference_charge_w: float = 0.0
    harvest_reference_charge_source: str = "NONE"
    harvest_reference_charge_confidence: str = "NONE"
    harvest_reference_charge_age_s: Optional[float] = None
    harvest_reference_charge_valid: bool = False
    harvest_reference_fallback_reason: str = ""
    harvest_profile_reserve_w: float = 0.0
    harvest_candidate_delta_w: float = 0.0
    harvest_candidate_absolute_w: float = 0.0
    harvest_input_time_skew_s: Optional[float] = None
    # RC17: explicit 0-W network target and separated strategic/capture paths.
    harvest_network_target_w: float = 0.0
    harvest_total_available_charge_w: float = 0.0
    harvest_primary_share_target_w: float = 0.0
    harvest_zendure_share_target_w: float = 0.0
    harvest_export_capture_target_w: float = 0.0
    harvest_target_selected_by: str = "NOT_APPLICABLE"
    harvest_calculation_branch: str = "NOT_APPLICABLE"
    harvest_entry_min_export_w: float = 0.0
    harvest_command_path_eligible: bool = False
    harvest_command_path_block_reason: str = ""
    harvest_limiter_reason: str = ""
    harvest_capacity_mode: str = "off"
    primary_remaining_capacity_kwh: Optional[float] = None
    zendure_remaining_capacity_kwh: Optional[float] = None

    # Modus / Diagnose
    current_mode: str = "STARTUP"
    safe_state_cause: SafeStateCause = SafeStateCause.NONE
    safe_state_entered_monotonic: Optional[float] = None
    previous_mode: str = "STARTUP"
    mode_change_epoch: float = field(default_factory=time.time)
    mode_change_monotonic: float = field(default_factory=lambda: time.monotonic())
    last_mode_change_time: str = "-"
    last_mode_duration_seconds: int = 0
    control_reason: str = "Systemstart"
    technical_control_path: str = "-"
    active_limiters: List[str] = field(default_factory=list)
    last_control_action: str = "-"
    last_limit_reason: str = "-"
    charge_acceptance_state: str = "ok"
    charge_acceptance_reason: str = "Keine relevante Ladeanforderung."

    # Kommunikation
    command_transport: str = "MQTT"
    command_channel_pending: str = ""
    channel_result: str = ""
    evcc_pair_result: str = ""
    evcc_interlock: str = "OFF"
    evcc_readback_reason: str = ""
    http_command_status: str = "IDLE"
    http_report_issue: str = ""
    http_stop_pending: bool = False
    smart_observed_after_unknown: bool = False
    http_device_issue: str = ""
    http_command_count: int = 0
    command_reset_status: str = ""
    smart_activation_pending: bool = False
    mqtt_connected: bool = False
    last_mqtt_command: str = "-"
    last_mqtt_command_skipped: str = "-"
    mqtt_commands_sent: int = 0
    # RC3: Command-Lifecycle-Diagnose.  Ein erfolgreicher MQTT-Publish belegt
    # nur, dass der Broker die Nachricht angenommen hat; er belegt nicht, dass
    # die Zendure-Headunit den Befehl wirksam übernommen hat.  Diese Felder
    # machen unsichere Sends nach Restore/Broker-Neustart und ausbleibende
    # Gerätewirkung für UI/V4/Analyse sichtbar.
    command_uncertain_mqtt_active: bool = False
    command_uncertain_mqtt_since_epoch: Optional[float] = None
    command_uncertain_mqtt_since_time: str = "-"
    command_uncertain_mqtt_status: str = ""
    command_uncertain_mqtt_target_w: int = 0
    command_uncertain_mqtt_reason: str = ""
    command_resync_count: int = 0
    command_resync_last_time: str = "-"
    command_resync_reason: str = ""
    command_resync_suppressed_count: int = 0
    command_resync_suppressed_last_time: str = "-"
    command_resync_suppressed_reason: str = ""
    command_effect_category: str = "COMMAND_IDLE"
    command_effect_reason: str = "Kein aktiver Command-Effect-Watch."
    command_effect_reference_w: int = 0
    command_lifecycle_state: str = "IDLE"
    command_desired_sequence_id: int = 0
    command_desired_intent: str = "IDLE"
    command_desired_smart_mode: int = 1
    command_desired_ac_mode: str = ""
    command_desired_input_limit_w: int = 0
    command_desired_output_limit_w: int = 0
    command_desired_signed_target_w: int = 0
    command_desired_reason: str = ""
    command_desired_safety_relevant: bool = False
    command_unresolved_write: Optional[UnresolvedCommandWrites] = None
    # Historical incident is deliberately separate from current receipt data.
    command_unresolved_write_history: Optional[Dict[str, Any]] = None
    command_unresolved_persistence: str = "NOT_INITIALIZED"
    command_continuity_arm_failed: bool = False
    command_last_dispatch_record: Optional[BatchDispatchRecord] = None
    command_last_accepted_dispatch: Optional[BatchDispatchRecord] = None
    # Bounded observation buffer since the last graph sample. This is not a
    # command queue and never participates in dispatch authorization.
    _command_dispatch_since_sample: List[BatchDispatchRecord] = field(default_factory=list, repr=False)
    _command_dispatch_sample_overflow: bool = False
    _command_dispatch_session_id: str = field(default_factory=lambda: uuid.uuid4().hex, init=False, repr=False)
    # Historical single-event observation; never a current permit or device ACK.
    command_issued_http_observation: Optional[dict] = None
    _command_issued_observations_since_sample: List[dict] = field(default_factory=list, repr=False)
    _command_issued_observation_overflow: bool = False
    command_publish_event: str = ""
    command_publish_last_time: str = "-"
    command_publish_fields: str = ""
    # RC13: Last-event snapshot fields above are made unambiguous by a
    # monotonically increasing event id and the epoch of the actual logical
    # publish batch. Follow-up measurement rows keep the same id/epoch.
    command_publish_event_id: int = 0
    command_publish_epoch_s: Optional[float] = None
    command_publish_monotonic_ns: Optional[int] = None
    command_state_gate_state: str = "UNPROTECTED"
    command_state_retry_remaining_s: float = 0.0
    command_neutralization_episode_id: int = 0
    # RC15: read-back is evaluated independently from local publish history.
    command_readback_matches_desired: bool = False
    command_readback_mismatch_fields: str = "NOT_EVALUABLE"
    command_late_effect_guard_active: bool = False
    command_late_effect_guard_previous_intent: str = ""
    command_late_effect_guard_pending_intent: str = ""
    command_late_effect_guard_pending_target_w: int = 0
    command_late_effect_guard_duration_s: float = 0.0
    command_late_effect_guard_reason: str = ""
    command_late_effect_guard_activation_count: int = 0
    command_late_effect_guard_blocked_command_count: int = 0
    command_ac_mode_change_count: int = 0
    physical_power_direction_change_count: int = 0
    # Read-back of the complete Zendure command state.  Dynamic limit writes are
    # allowed only while smartMode=1 is fresh and the static command invariants
    # (AC mode and inactive limit) are confirmed.
    zendure_command_smart_mode: Optional[int] = None
    zendure_command_ac_mode: str = ""
    zendure_command_input_limit_w: Optional[int] = None
    zendure_command_output_limit_w: Optional[int] = None
    zendure_device_inverse_max_power_w: Optional[int] = None
    zendure_device_inverse_max_power_source: str = ""
    zendure_device_charge_max_limit_w: Optional[int] = None
    zendure_grid_off_mode: Optional[int] = None
    zendure_command_state_updated_epoch: Optional[float] = None
    zendure_command_smart_mode_updated_epoch: Optional[float] = None
    zendure_command_ac_mode_updated_epoch: Optional[float] = None
    zendure_command_input_limit_updated_epoch: Optional[float] = None
    zendure_command_output_limit_updated_epoch: Optional[float] = None
    zendure_device_inverse_max_power_updated_epoch: Optional[float] = None
    zendure_device_charge_max_limit_updated_epoch: Optional[float] = None
    zendure_grid_off_mode_updated_epoch: Optional[float] = None
    zendure_command_state_source: str = ""
    _command_readback_evidence: CommandReadbackEvidence = field(default_factory=CommandReadbackEvidence, repr=False)
    _command_readback_max_age_s: float = 30.0
    _command_readback_live_admission_seen: bool = field(default=False, repr=False)
    _command_core_qualification: Dict[str, str] = field(default_factory=dict, repr=False)
    _command_core_source: str = field(default="UNKNOWN", repr=False)
    _command_property_owners: Dict[str, str] = field(default_factory=dict, repr=False)
    _command_bound_device: Optional[str] = field(default=None, repr=False)
    _command_http_generation: Optional[int] = field(default=None, repr=False)
    _command_http_admitted: bool = field(default=False, repr=False)
    # Selected headunit values have independent owners; the historical UI
    # telemetry_source label is not a reliable per-property ownership record.
    _selected_soc_owner: str = field(default="", repr=False)
    _soc_received_monotonic: Optional[float] = field(default=None, repr=False)
    _mqtt_soc_received_monotonic: Optional[float] = field(default=None, repr=False)
    # Bounded raw live observation, including the last invalid receipt.
    _mqtt_soc_observation: Optional[tuple] = field(default=None, repr=False)
    _api_soc_received_monotonic: Optional[float] = field(default=None, repr=False)
    _api_soc_context: Optional[tuple] = field(default=None, repr=False)
    # Two independent HTTP SOC properties, not the latest report timestamp.
    _http_soc_observations: Dict[str, tuple] = field(default_factory=dict, repr=False)
    _http_soc_eligible: bool = field(default=False, repr=False)
    _selected_http_soc_property: str = field(default="", repr=False)
    _soc_timeout_seconds: float = field(default=90, repr=False)
    _selected_power_owners: Dict[str, str] = field(default_factory=dict, repr=False)
    # Bounded independent AC observations, including invalid watermarks.
    # (source, property) -> (normalized value or None, receipt, wall, context).
    _ac_raw_observations: Dict[tuple, tuple] = field(default_factory=dict, repr=False)
    _aux_power_raw_observations: Dict[tuple, tuple] = field(default_factory=dict, repr=False)
    _aux_power_http_eligible: bool = field(default=False, repr=False)
    _power_received_monotonic: Dict[str, float] = field(default_factory=dict, repr=False)
    _power_live_admission_seen: bool = field(default=False, repr=False)
    _power_observation_received_monotonic: Optional[float] = field(default=None, repr=False)
    _power_timeout_seconds: float = field(default=90, repr=False)
    _headunit_context_requires_ac_pair: bool = field(default=False, repr=False)
    zendure_flash_protection_active: bool = False
    zendure_flash_protection_reason: str = "smartMode noch nicht bestätigt."
    zendure_command_state_complete: bool = False
    zendure_command_state_reason: str = "Command-State noch nicht vollständig rückgelesen."
    command_effect_confirmed: bool = False
    command_effect_confirmed_time: str = "-"
    command_effect_confirmed_reason: str = ""
    command_neutralization_active: bool = False
    command_neutralization_since_epoch: Optional[float] = None
    command_neutralization_since_time: str = "-"
    command_neutralization_reason: str = ""
    command_not_effective_active: bool = False
    command_not_effective_since_epoch: Optional[float] = None
    command_not_effective_since_time: str = "-"
    command_not_effective_duration_s: int = 0
    command_not_effective_reason: str = ""
    command_mismatch_resolution: str = ""
    consecutive_errors: int = 0
    last_error: str = "none"
    last_error_time: str = "-"
    safe_state_counter: int = 0
    controller_started_epoch: float = field(default_factory=time.time)
    last_cycle_completed_epoch: Optional[float] = None
    last_loop_duration_ms: float = 0.0
    last_cycle_total_ms: float = 0.0
    last_cycle_slowest_step: str = "none"
    last_cycle_slowest_step_ms: float = 0.0
    last_cycle_timing_json: str = "{}"
    last_cycle_timing_stats_json: str = "{}"
    cycle_timing_history: Deque[Dict[str, float]] = field(default_factory=lambda: deque(maxlen=60), repr=False)
    loop_counter: int = 0
    care_completed_cycle_id: int = 0
    last_record_epoch: Optional[float] = None
    last_record_mqtt_commands_sent: int = 0

    # Zeitstempel / Staleness
    last_shelly_update_epoch: Optional[float] = None
    grid_power_sample_epoch: Optional[float] = None
    grid_power_sample_monotonic: Optional[float] = None
    _grid_live_admission_seen: bool = False
    _grid_config_context: Optional[tuple] = field(default=None, repr=False)
    _grid_listener_generation: Optional[int] = field(default=None, repr=False)
    last_shelly_update_time: str = "-"
    last_soc_update_epoch: Optional[float] = None
    last_soc_update_time: str = "-"
    last_mqtt_soc_update_epoch: Optional[float] = None
    last_mqtt_soc_update_time: str = "-"
    last_mqtt_zendure_sensor_update_epoch: Optional[float] = None
    last_mqtt_zendure_sensor_update_time: str = "-"
    last_local_api_update_epoch: Optional[float] = None
    last_local_api_update_time: str = "-"
    last_local_api_error: str = "none"
    last_local_api_error_time: str = "-"
    last_sma_battery_update_epoch: Optional[float] = None
    # V15 native primary-storage sources use monotonic time as the control
    # freshness authority while preserving wall-clock time for UI/history.
    last_sma_battery_update_monotonic: Optional[float] = None
    last_sma_battery_update_time: str = "-"
    _primary_modbus_generation: int = field(default=0, repr=False)
    _primary_mqtt_context: Optional[tuple] = field(default=None, repr=False)
    _primary_mqtt_receipts: Dict[str, tuple] = field(default_factory=dict, repr=False)
    primary_storage_data_available: bool = False
    primary_storage_source_profile: str = ""
    primary_storage_source_type: str = ""
    primary_storage_template_id: str = ""
    primary_storage_endpoint: str = ""
    primary_storage_unit_id: Optional[int] = None
    primary_storage_source_health: str = "STARTING"
    primary_storage_last_poll_ok: Optional[bool] = None
    primary_storage_last_attempt_epoch: Optional[float] = None
    primary_storage_last_attempt_monotonic: Optional[float] = None
    primary_storage_last_success_epoch: Optional[float] = None
    primary_storage_last_success_monotonic: Optional[float] = None
    primary_storage_consecutive_failures: int = 0
    primary_storage_connect_count: int = 0
    primary_storage_request_count: int = 0
    primary_storage_error_count: int = 0
    primary_storage_request_duration_ms: Optional[float] = None
    primary_storage_last_error_code: str = ""
    # Optional device-profile capability. For V16.1.0 only the SMA Sunny Island
    # template implements current_discharge_floor_soc via read-only Modbus.
    primary_storage_current_discharge_floor_supported: bool = False
    primary_storage_current_discharge_floor_soc_percent: Optional[float] = None
    primary_storage_current_discharge_floor_source: str = ""
    primary_storage_current_discharge_floor_last_poll_ok: Optional[bool] = None
    primary_storage_current_discharge_floor_last_error_code: str = ""
    primary_storage_current_discharge_floor_last_update_epoch: Optional[float] = None
    primary_storage_current_discharge_floor_last_update_monotonic: Optional[float] = None
    primary_storage_current_discharge_floor_age_seconds: Optional[int] = None
    primary_storage_current_discharge_floor_fresh: bool = False
    primary_storage_current_discharge_floor_valid: bool = False
    primary_storage_usable_soc_percent: Optional[float] = None
    primary_storage_usable_soc_valid: bool = False
    last_zendure_power_update_epoch: Optional[float] = None
    last_zendure_power_update_time: str = "-"

    # V12.12.2 productive single-owner diagnostics. The authoritative ownership
    # is the kernel flock; these fields only expose the active owner to health/UI.
    instance_owner_active: bool = False
    instance_owner_pid: Optional[int] = None
    instance_owner_build_id: str = ""
    instance_owner_since_utc: str = ""
    instance_owner_lock_path: str = ""

    # Batterie-Werte
    battery_soc: Optional[int] = None
    mqtt_battery_soc: Optional[int] = None
    local_api_soc: Optional[int] = None
    local_api_electric_level: Optional[int] = None
    local_api_pack_soc_level: Optional[int] = None
    zendure_telemetry_source: str = "none"
    zendure_local_api_fallback_active: bool = False
    # RC18 asynchronous local-API worker diagnostics. Monotonic timestamps are
    # retained only in memory; wall-clock values are used for display/logging.
    zendure_local_api_worker_state: str = "DISABLED"
    zendure_local_api_worker_config_generation: int = 0
    zendure_local_api_snapshot_sequence: int = 0
    zendure_local_api_success_sequence: int = 0
    zendure_local_api_new_success_applied: bool = False
    zendure_local_api_latest_attempt_ok: Optional[bool] = None
    zendure_local_api_last_attempt_epoch: Optional[float] = None
    zendure_local_api_last_attempt_monotonic: Optional[float] = None
    zendure_local_api_last_success_epoch: Optional[float] = None
    zendure_local_api_last_success_monotonic: Optional[float] = None
    zendure_local_api_snapshot_valid: bool = False
    zendure_local_api_identity_status: str = "NO_REPORT"
    zendure_local_api_snapshot_stale: bool = True
    zendure_local_api_snapshot_stale_after_s: float = 30.0
    zendure_local_api_request_duration_ms: Optional[float] = None
    zendure_local_api_last_request_duration_ms: Optional[float] = None
    zendure_local_api_snapshot_apply_ms: Optional[float] = None
    zendure_local_api_consecutive_errors: int = 0
    zendure_local_api_backoff_remaining_s: float = 0.0
    zendure_local_api_latest_error_code: str = "NONE"
    zendure_local_api_parse_warning_count: int = 0
    sma_battery_power: float = 0.0
    # Normierte Darstellungsleistung: positiv = Laden, negativ = Entladen.
    sma_battery_display_power: float = 0.0
    sma_battery_soc: Optional[float] = None
    sma_battery_capacity_kwh: Optional[float] = None
    sma_battery_discharge_power: float = 0.0
    second_battery_data_available: bool = False
    second_battery_data_fresh: bool = False
    second_battery_data_valid: bool = False
    second_battery_data_used_for_control: bool = False
    second_battery_data_age_seconds: Optional[int] = None
    second_battery_validity_reason: str = "SECOND_BATTERY_MISSING"
    evcc_data_available: bool = False

    # Direkte SMA Energy Meter / Sunny Home Manager Netzleistungsquelle
    sma_energy_meter_enabled: bool = False
    sma_energy_meter_running: bool = False
    sma_energy_meter_power_w: Optional[float] = None
    sma_energy_meter_consumption_power_w: Optional[float] = None
    sma_energy_meter_feedin_power_w: Optional[float] = None
    sma_energy_meter_last_epoch: Optional[float] = None
    sma_energy_meter_susy_id: Optional[int] = None
    sma_energy_meter_serial_number: Optional[int] = None
    sma_energy_meter_packet_count: int = 0
    sma_energy_meter_decode_count: int = 0
    sma_energy_meter_ignored_count: int = 0
    sma_energy_meter_error_count: int = 0
    sma_energy_meter_last_error: str = "none"
    sma_energy_meter_group: str = "239.12.255.254"
    sma_energy_meter_port: int = 9522
    sma_energy_meter_interface: str = ""
    sma_energy_meter_resolved_interface_ip: str = ""
    sma_energy_meter_configured_susy_id: str = ""
    sma_energy_meter_configured_serial: str = ""
    sma_energy_meter_selected_device_key: str = ""
    sma_energy_meter_selected_device_matched: bool = False
    sma_energy_meter_detected_device_count: int = 0
    sma_energy_meter_devices_json: str = "{}"
    sma_energy_meter_socket_mode: str = "group_bind"
    sma_energy_meter_effective_socket_mode: str = "group_bind"
    sma_energy_meter_bind_address: str = ""
    sma_energy_meter_bind_mode: str = ""
    sma_energy_meter_reuseaddr_enabled: bool = False
    sma_energy_meter_reuseport_requested: bool = False
    sma_energy_meter_reuseport_supported: bool = False
    sma_energy_meter_reuseport_enabled: bool = False
    sma_energy_meter_reuseport_error: str = ""
    sma_energy_meter_multicast_if_set: bool = False
    sma_energy_meter_packet_rate_per_min: float = 0.0
    sma_energy_meter_packet_gap_warn_s: float = 5.0
    sma_energy_meter_last_packet_gap_s: Optional[float] = None
    sma_energy_meter_max_packet_gap_s: Optional[float] = None
    sma_energy_meter_last_large_gap_s: Optional[float] = None
    sma_energy_meter_last_large_gap_age_seconds: Optional[int] = None

    # Einheitliches Freshness-/Validitätsmodell pro Regelzyklus.
    # Diese Felder ändern nicht die Regellogik selbst, sondern machen sichtbar,
    # welche externen Daten vorhanden, frisch, gültig und tatsächlich für die
    # Regelentscheidung genutzt wurden.
    soc_available: bool = False
    soc_fresh: bool = False
    soc_valid: bool = False
    soc_used_for_control: bool = False
    soc_age_seconds: Optional[int] = None
    soc_validity_reason: str = "SOC_MISSING"
    # A negative local Paho observation is independent of the last CONNACK.
    # Only the bridge may clear it on a newly confirmed connection.
    mqtt_local_transport_unavailable: bool = False
    mqtt_command_path_available: bool = True
    mqtt_command_path_fresh: bool = False
    mqtt_command_path_valid: bool = False
    mqtt_command_path_used_for_control: bool = False
    mqtt_command_path_age_seconds: Optional[int] = None
    mqtt_command_path_validity_reason: str = "MQTT_DISCONNECTED"
    control_required_sources: List[str] = field(default_factory=list)
    control_missing_required_sources: List[str] = field(default_factory=list)
    control_data_quality: str = "not_evaluated"

    # Nachtmodus Reserve-/Stop-SOC. Der Stop-SOC ist eine laufende Untergrenze:
    # bei SOC <= Stop-SOC wird gestoppt, bei SOC > Stop-SOC darf im gleichen
    # Nachtfenster wieder entladen werden. Kein Latch, keine Hysterese.
    night_discharge_stop_soc_percent: Optional[int] = None
    night_discharge_stop_reason: str = "none"

    # Zendure Akkutemperaturen
    current_battery_temperature_c: Optional[float] = None
    highest_battery_temperature_c: Optional[float] = None
    highest_battery_temperature_time: str = "-"
    lowest_battery_temperature_c: Optional[float] = None
    lowest_battery_temperature_time: str = "-"
    zendure_pack_temperatures: List[Dict[str, Any]] = field(default_factory=list)
    zendure_battery_details: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    _pack_temperature_received_monotonic: Dict[str, Dict[str, float]] = field(default_factory=dict, repr=False)
    _pack_temperature_context: Dict[str, Dict[str, tuple]] = field(default_factory=dict, repr=False)
    # Bound to the same admitted pack rows as the existing inventory.
    # Per row: (source, property) -> (value or invalid, monotonic, epoch, context).
    _pack_metric_raw: Dict[str, Dict[tuple, tuple]] = field(default_factory=dict, repr=False)
    _pack_metric_fallback_only: bool = True
    _pack_metric_soc_timeout: float = 90
    _pack_metric_power_timeout: float = 90
    _pack_metric_http_enabled: bool = False
    _pack_metric_http_context: Optional[tuple] = None
    _pack_metric_mqtt_context: Optional[tuple] = None
    _http_pack_ids: frozenset = field(default_factory=frozenset, repr=False)
    _http_pack_inventory_complete: bool = False
    _http_pack_inventory_receipt: Optional[float] = None
    _http_pack_inventory_timeout: float = 0.0
    zendure_pack_inventory_rejected_count: int = 0
    zendure_mqtt_topic_inventory_evictions: int = 0

    # Historien
    power_history: Deque[float] = field(default_factory=lambda: deque(maxlen=5))
    _grid_filter_context: Optional[tuple] = field(default=None, repr=False)
    _grid_filter_last_receipt: Optional[float] = field(default=None, repr=False)
    _grid_filter_last_value: Optional[float] = field(default=None, repr=False)
    graph_history: Deque[Dict[str, Any]] = field(default_factory=lambda: deque(maxlen=300))
    event_history: Deque[Dict[str, Any]] = field(default_factory=lambda: deque(maxlen=50))
    mqtt_topic_diagnostics: Deque[Dict[str, Any]] = field(default_factory=lambda: deque(maxlen=200))

    # Interner Controller-Snapshot: Zendure MQTT Live-/Retained-/Partial-Stale-Diagnose.
    zendure_mqtt_connect_epoch: Optional[float] = None
    zendure_mqtt_disconnect_epoch: Optional[float] = None
    zendure_mqtt_topics: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    _zendure_mqtt_topic_receipts: Dict[str, Dict[str, float]] = field(default_factory=dict, repr=False)
    _zendure_mqtt_connect_monotonic: Optional[float] = None
    _zendure_mqtt_diagnostic_device_id: str = ""
    _zendure_mqtt_diagnostic_timeout_s: int = 90
    _zendure_mqtt_recovery_evidence: MqttRecoveryEvidence = field(default_factory=MqttRecoveryEvidence, repr=False)
    _manufacturer_soc_status: ManufacturerSocStatus = field(default_factory=ManufacturerSocStatus, repr=False)
    zendure_mqtt_overall_status: str = "ZENDURE_MQTT_STALE"
    zendure_mqtt_status_reason: str = "Noch keine Zendure-MQTT-Daten empfangen."
    zendure_mqtt_live_confirmed: bool = False
    zendure_mqtt_retained_only: bool = False
    zendure_mqtt_partial_stale: bool = False
    zendure_mqtt_after_broker_restart_no_live_updates: bool = False
    zendure_mqtt_critical_data_age_s: Optional[int] = None
    zendure_mqtt_last_live_epoch_s: Optional[float] = None
    zendure_mqtt_last_received_epoch_s: Optional[float] = None
    zendure_mqtt_missing_critical_groups: str = ""
    zendure_mqtt_stale_critical_groups: str = ""

    # Interner Controller-Snapshot: Logging darf die Regelung nie blockieren.
    measurement_log_status: str = "disabled"
    measurement_log_status_reason: str = "Messdaten-Logging aus."
    measurement_estimated_retention_hours: Optional[float] = None
    measurement_current_file_size_bytes: int = 0
    measurement_free_disk_mb: Optional[int] = None
    measurement_log_path: str = ""
    measurement_log_target_type: str = ""
    measurement_log_active_target_type: str = ""
    measurement_fallback_active: bool = False
    measurement_fallback_count_since_start: int = 0
    measurement_last_fallback_time: str = ""
    measurement_last_fallback_reason: str = ""

    # RC17: SQLite Graph-/Measurement-Store, parallel zu CSV/V4.
    measurement_db_status: str = "idle"
    measurement_db_reason: str = "Noch kein DB-Schreibversuch."
    measurement_db_path: str = ""
    measurement_db_queue_depth: int = 0
    measurement_db_queue_capacity: int = 5000
    measurement_db_backend: str = ""
    measurement_db_schema_version: Any = None
    measurement_db_storage_encoding: str = ""
    measurement_db_run_id: Any = None
    measurement_db_last_write_epoch_s: Any = ""
    measurement_db_last_write_duration_ms: Any = None
    measurement_db_prepare_duration_ms: Any = None
    measurement_db_error: str = ""
    measurement_db_last_error: str = ""
    measurement_db_last_error_epoch_s: Any = ""
    measurement_db_consecutive_failures: int = 0
    measurement_db_last_success_epoch_s: Any = ""
    measurement_db_write_stale: bool = False
    measurement_db_rows_written: int = 0
    measurement_db_rows_dropped: int = 0
    measurement_db_rows_rejected_invalid_timestamp: int = 0
    measurement_db_size_bytes: int = 0

    # Interner Controller-Snapshot: Istleistungs-Freshness.
    actual_zendure_power_valid: bool = False
    actual_zendure_power_age_s: Optional[int] = None
    actual_zendure_power_validity_reason: str = "ZENDURE_POWER_MISSING"

    def set_mode(self, new_mode: str, *, safe_state_cause: SafeStateCause = SafeStateCause.UNKNOWN) -> None:
        with self.lock:
            if new_mode == "SAFE_STATE":
                # A subsequent fault can replace the cause even while the mode
                # is unchanged. No historical text or persisted permit survives.
                self.safe_state_cause = (safe_state_cause if isinstance(safe_state_cause, SafeStateCause)
                                         and safe_state_cause != SafeStateCause.NONE else SafeStateCause.UNKNOWN)
                self.safe_state_entered_monotonic = time.monotonic()
            else:
                self.safe_state_cause = SafeStateCause.NONE
                self.safe_state_entered_monotonic = None
            if new_mode != self.current_mode:
                self.previous_mode = self.current_mode
                self.current_mode = new_mode
                self.mode_change_epoch = time.time()
                self.mode_change_monotonic = time.monotonic()
                self.last_mode_change_time = datetime.now().strftime("%H:%M:%S")
                self.add_event(f"Moduswechsel: {self.previous_mode} -> {new_mode}")
            self.last_mode_duration_seconds = int(max(0.0, time.monotonic() - self.mode_change_monotonic))

    def stale_recovery_measurements_current(self, cfg: Dict[str, Any], *, primary_required: bool) -> bool:
        """Fresh independent observations for the narrow night/Care HOLD exit.

        Use admitted receipts, not legacy epoch-only fixtures or overall /ready.
        The fault receipt is a fence, not a new delay or freshness threshold.
        Caller holds the state lock through the final mode transition.
        """
        with self.lock:
            now, mono = time.time(), time.monotonic()
            fence = self.safe_state_entered_monotonic
            if fence is None or not math.isfinite(fence) or fence > mono:
                return False
            grid_timeout = cfg.get("SMA_ENERGY_METER_STALE_TIMEOUT_SECONDS",
                                   cfg.get("SHELLY_STALE_TIMEOUT_SECONDS", 15)) if (
                cfg.get("GRID_METER_SOURCE") == "sma_energy_meter_udp") else cfg.get("SHELLY_STALE_TIMEOUT_SECONDS", 15)
            grid_age = self.grid_observation_age(now_epoch=now, now_monotonic=mono)
            soc = self._soc_status_locked(cfg.get("SOC_STALE_TIMEOUT_SECONDS", 90), now, mono)
            try:
                grid_ok = (self._grid_live_admission_seen and self.grid_power_valid
                           and self.grid_power_used_for_control and grid_age is not None
                           and grid_age <= float(grid_timeout or 15)
                           and math.isfinite(self.raw_grid_power) and math.isfinite(self.grid_power))
                soc_ok = (soc.valid and self._selected_soc_source_locked() != "UNKNOWN"
                          and 0 <= self.battery_soc <= 100)
                if not grid_ok or not soc_ok:
                    return False
                if (self.safe_state_cause == SafeStateCause.GRID_STALE
                        and not self.grid_power_sample_monotonic > fence):
                    return False
                if (self.safe_state_cause == SafeStateCause.NIGHT_SOC_STALE
                        and not self._soc_received_monotonic > fence):
                    return False
                if primary_required:
                    self.sync_primary_mqtt_context(cfg)
                    primary = self._primary_observation_status_locked(
                        cfg.get("SECOND_BATTERY_STALE_TIMEOUT_SECONDS", cfg.get("EVCC_STALE_TIMEOUT_SECONDS", 30)),
                        now, mono)
                    if (not primary.valid or self.last_sma_battery_update_monotonic is None
                            or not math.isfinite(self.sma_battery_power)):
                        return False
            except (TypeError, ValueError, OverflowError):
                return False
            return True

    def update_mode_duration(self) -> None:
        with self.lock:
            self.last_mode_duration_seconds = int(max(0.0, time.monotonic() - self.mode_change_monotonic))

    def add_event(self, text: str) -> None:
        with self.lock:
            timestamp = datetime.now().strftime("%H:%M:%S")
            if self.event_history and self.event_history[-1].get("text") == text:
                self.event_history[-1]["time"] = timestamp
                self.event_history[-1]["count"] = int(self.event_history[-1].get("count", 1)) + 1
                return
            self.event_history.append({"time": timestamp, "text": text, "count": 1})

    def add_mqtt_diagnostic(
        self,
        topic: str,
        payload: str,
        limit: int = 200,
        *,
        diagnostic_filter: str = "",
        diagnostic_view_mode: str = "filtered",
        diagnostic_filter_matched: bool = False,
    ) -> None:
        with self.lock:
            if self.mqtt_topic_diagnostics.maxlen != limit:
                self.mqtt_topic_diagnostics = deque(self.mqtt_topic_diagnostics, maxlen=limit)
            self.mqtt_topic_diagnostics.append({
                "date": datetime.now().strftime("%Y-%m-%d"),
                "timestamp": datetime.now().strftime("%H:%M:%S"),
                "topic": topic,
                "payload": payload[:500],
                "diagnostic_filter": diagnostic_filter,
                "diagnostic_view_mode": diagnostic_view_mode,
                "diagnostic_filter_matched": bool(diagnostic_filter_matched),
            })

    def clear_mqtt_diagnostics(self) -> int:
        """Clear buffered MQTT diagnostic rows and return the removed row count."""
        with self.lock:
            removed = len(self.mqtt_topic_diagnostics)
            self.mqtt_topic_diagnostics.clear()
            return removed

    @staticmethod
    def _mqtt_observation_age(now_monotonic: float, receipt: Optional[float]) -> Optional[float]:
        if receipt is None or not math.isfinite(receipt) or not math.isfinite(now_monotonic):
            return None
        age = now_monotonic - receipt
        return age if age >= 0 else None

    def _reset_mqtt_live_receipts_locked(self) -> None:
        self._zendure_mqtt_recovery_evidence.reset()
        self._manufacturer_soc_status.reset()
        for info in self.zendure_mqtt_topics.values():
            info["live_confirmed"] = False
            info["last_live_received_at"] = None
            info["last_live_payload_valid"] = False
        for receipts in self._zendure_mqtt_topic_receipts.values():
            receipts.pop("live", None)
        self.zendure_mqtt_live_confirmed = False

    def mark_zendure_mqtt_connect(self, now: Optional[float] = None, *, now_monotonic: Optional[float] = None) -> None:
        """Mark MQTT reconnect and reset per-connection live confirmation."""
        with self.lock:
            ts = now if now is not None else time.time()
            self.mqtt_connected = True
            self.zendure_mqtt_connect_epoch = ts
            self._zendure_mqtt_connect_monotonic = time.monotonic() if now_monotonic is None else now_monotonic
            self.zendure_mqtt_disconnect_epoch = None
            for info in self.zendure_mqtt_topics.values():
                info["message_count_since_connect"] = 0
                info["non_retained_seen_count_since_connect"] = 0
                info["retain_seen_count_since_connect"] = 0
            self._reset_mqtt_live_receipts_locked()
            self.zendure_mqtt_retained_only = False
            self.zendure_mqtt_partial_stale = False
            self.zendure_mqtt_after_broker_restart_no_live_updates = False
            self._invalidate_selected_headunit_telemetry_locked("MQTT")
            self._invalidate_pack_metrics_locked("MQTT", now_epoch=now)
            self._invalidate_broker_readback("MQTT-Verbindung neu aufgebaut")

    def mark_zendure_mqtt_disconnect(self, now: Optional[float] = None) -> None:
        with self.lock:
            self.mqtt_connected = False
            self.zendure_mqtt_disconnect_epoch = now if now is not None else time.time()
            self._reset_mqtt_live_receipts_locked()
            self._zendure_mqtt_connect_monotonic = None
            self._invalidate_selected_headunit_telemetry_locked("MQTT")
            self._invalidate_pack_metrics_locked("MQTT", now_epoch=now)
            self._invalidate_broker_readback("MQTT-Verbindung getrennt")

    def _mqtt_topic_reserved_locked(self, topic: str) -> bool:
        parts = topic.split("/")
        if len(parts) != 4 or parts[0] != "Zendure":
            return False
        _, kind, identity, prop = parts
        device = self._command_bound_device or self._zendure_mqtt_diagnostic_device_id
        return bool((identity == device and prop in _HEADUNIT_TOPIC_FIELDS.get(kind, ()))
                    or (kind == "sensor" and identity in self.zendure_battery_details
                        and prop in _PACK_TOPIC_FIELDS))

    def _reserve_mqtt_topic_record_locked(self, topic: str) -> bool:
        if topic in self.zendure_mqtt_topics or len(self.zendure_mqtt_topics) < MAX_ZENDURE_TOPIC_RECORDS:
            return True
        # Evict only optional diagnostic records, never a required headunit
        # or active pack receipt/watermark. Both dictionaries share one budget.
        optional = (k for k in self.zendure_mqtt_topics if not self._mqtt_topic_reserved_locked(k))
        victim = min(optional, key=lambda k: self._zendure_mqtt_topic_receipts.get(k, {}).get("received", -math.inf), default=None)
        if victim is None:
            return False
        self.zendure_mqtt_topics.pop(victim, None)
        self._zendure_mqtt_topic_receipts.pop(victim, None)
        self.zendure_mqtt_topic_inventory_evictions += 1
        return True

    @staticmethod
    def mqtt_recovery_context(cfg):
        return (str(cfg.get("DEVICE_ID") or "").strip(),
                int(cfg.get("ZENDURE_MQTT_CRITICAL_GROUP_STALE_SECONDS", cfg.get("ZENDURE_POWER_STALE_TIMEOUT_SECONDS", 90))))

    def track_zendure_mqtt_topic(self, topic: str, payload: str, retain: bool, group: str, now: Optional[float] = None, *, received_monotonic: Optional[float] = None, recovery_context=None) -> bool:
        """Track delivery/live change; return whether receipt may reach active consumers."""
        if not topic.startswith("Zendure/"):
            return False
        now_epoch = now if now is not None else time.time()
        receipt = time.monotonic() if received_monotonic is None else received_monotonic
        if not math.isfinite(receipt) or receipt < 0:
            return False
        digest = hashlib.sha256(str(payload).encode("utf-8", errors="replace")).hexdigest()[:16]
        with self.lock:
            # Reject delayed pre-connect observations and older per-topic receipts.
            if self._zendure_mqtt_connect_monotonic is not None and receipt < self._zendure_mqtt_connect_monotonic:
                return False
            if not self._reserve_mqtt_topic_record_locked(topic):
                return False
            receipts = self._zendure_mqtt_topic_receipts.setdefault(topic, {})
            if "received" in receipts and receipt < receipts["received"]:
                return False
            # A same-receipt SOC delivery is not a distinct live observation.
            # Keep diagnostic validity consistent with the active SOC watermark.
            if group == "soc" and not retain and "live" in receipts and receipt <= receipts["live"]:
                return False
            receipts["received"] = receipt
            info = self.zendure_mqtt_topics.get(topic, {
                "topic": topic,
                "topic_group": group,
                "first_received_at": None,
                "last_received_at": None,
                "age_s": None,
                "message_count": 0,
                "message_count_since_connect": 0,
                "last_payload_hash": None,
                "last_payload_changed_at": None,
                "payload_changed_age_s": None,
                "retain_flag": False,
                "retain_seen_count": 0,
                "retain_seen_count_since_connect": 0,
                "non_retained_seen_count": 0,
                "non_retained_seen_count_since_connect": 0,
                "live_confirmed": False,
            })
            if info.get("first_received_at") is None:
                info["first_received_at"] = round(now_epoch, 3)
            info["topic_group"] = group
            # Receipt and validity are separate; malformed critical samples are
            # not evidence that an AC or SOC property is usable.
            if group in {"soc", "headunit_power"}:
                info["payload_valid"] = telemetry_int(payload, minimum=0, maximum=100 if group == "soc" else None) is not None
            info["last_received_at"] = round(now_epoch, 3)
            info["message_count"] = int(info.get("message_count") or 0) + 1
            info["message_count_since_connect"] = int(info.get("message_count_since_connect") or 0) + 1
            info["retain_flag"] = bool(retain)
            if retain:
                info["retain_seen_count"] = int(info.get("retain_seen_count") or 0) + 1
                info["retain_seen_count_since_connect"] = int(info.get("retain_seen_count_since_connect") or 0) + 1
            else:
                info["non_retained_seen_count"] = int(info.get("non_retained_seen_count") or 0) + 1
                info["non_retained_seen_count_since_connect"] = int(info.get("non_retained_seen_count_since_connect") or 0) + 1
                info["live_confirmed"] = True
                info["last_live_received_at"] = now_epoch
                receipts["live"] = receipt
                info["last_live_payload_valid"] = info.get("payload_valid", True)
                self.zendure_mqtt_last_live_epoch_s = round(now_epoch, 3)
            if info.get("last_payload_hash") != digest:
                info["last_payload_hash"] = digest
                info["last_payload_changed_at"] = round(now_epoch, 3)
                receipts["changed"] = receipt
            self.zendure_mqtt_topics[topic] = info
            self.zendure_mqtt_last_received_epoch_s = round(now_epoch, 3)
            if recovery_context is not None:
                self._zendure_mqtt_recovery_evidence.configure(*recovery_context)
            else:
                self._zendure_mqtt_recovery_evidence.configure(
                    self._command_bound_device or self._zendure_mqtt_diagnostic_device_id,
                    self._zendure_mqtt_diagnostic_timeout_s)
            self._zendure_mqtt_recovery_evidence.observe(topic, group,
                info.get("last_live_payload_valid", False), receipt, retain, self.mqtt_connected)
            return True

    def configure_manufacturer_soc_status(self, cfg):
        with self.lock:
            self._manufacturer_soc_status.configure(cfg)

    def observe_manufacturer_soc_status(self, payload, cfg, *, retained, epoch_s, receipt):
        with self.lock:
            self._manufacturer_soc_status.configure(cfg)
            if self._command_bound_device != cfg.get("DEVICE_ID"):
                return False
            return self._manufacturer_soc_status.observe(payload, retained=retained,
                epoch_s=epoch_s, receipt=receipt, now=time.monotonic(), connected=self.mqtt_connected,
                connect_receipt=self._zendure_mqtt_connect_monotonic)

    def manufacturer_soc_status_snapshot(self, now_monotonic=None):
        with self.lock:
            return self._manufacturer_soc_status.snapshot(
                time.monotonic() if now_monotonic is None else now_monotonic,
                self.mqtt_connected, self._command_bound_device)

    def zendure_mqtt_recovery_snapshot(self, now_monotonic=None):
        with self.lock:
            return self._zendure_mqtt_recovery_evidence.snapshot(
                time.monotonic() if now_monotonic is None else now_monotonic, self.mqtt_connected)

    def _zendure_mqtt_group_summary_locked(self, now_monotonic: float, timeout_s: int) -> Dict[str, Dict[str, Any]]:
        groups: Dict[str, Dict[str, Any]] = {}
        newest_delivery: Dict[str, float] = {}
        device = self._zendure_mqtt_diagnostic_device_id
        prefix = f"Zendure/sensor/{device}/"
        required = {
            "soc": (prefix + "electricLevel",),
            "headunit_power": (prefix + "gridInputPower", prefix + "outputHomePower"),
        } if device else {"soc": (), "headunit_power": ()}
        headunit_topics = {prefix + name for name in (
            "gridInputPower", "outputHomePower", "packInputPower", "outputPackPower",
            "gridOffPower", "solarInputPower",
        )} if device else set()
        for topic, raw_info in self.zendure_mqtt_topics.items():
            info = dict(raw_info)
            group = str(info.get("topic_group") or "other")
            parts = topic.split("/")
            if len(parts) == 4 and parts[:2] == ["Zendure", "sensor"] and parts[3] in _PACK_TOPIC_FIELDS:
                membership = self._pack_membership_locked(parts[2], now_monotonic)
                info["pack_membership"] = membership
                if parts[3] == "power":
                    group = "pack_power" if membership == "HTTP_BOUND" else "pack_power_unbound"
            # Do not trust an old classification after a configuration change,
            # nor a caller-supplied group label for another device.
            if group == "soc" and topic not in required["soc"]:
                group = "optional_diagnostics"
            elif group == "headunit_power" and topic not in headunit_topics:
                group = "optional_diagnostics"
            last_received = info.get("last_received_at")
            receipts = self._zendure_mqtt_topic_receipts.get(topic, {})
            delivery_age = self._mqtt_observation_age(now_monotonic, receipts.get("received"))
            change_age = self._mqtt_observation_age(now_monotonic, receipts.get("changed"))
            age_s = int(delivery_age) if delivery_age is not None else None
            info["age_s"] = age_s
            info["payload_changed_age_s"] = int(change_age) if change_age is not None else None
            self.zendure_mqtt_topics[topic] = info
            g = groups.setdefault(group, {
                "topic_group": group,
                "topic_count": 0,
                "fresh_topic_count": 0,
                "live_confirmed": False,
                "retained_only": False,
                "last_received_at": None,
                "age_s": None,
                "topics": [],
            })
            g["topic_count"] += 1
            if (delivery_age is not None and delivery_age <= timeout_s and info.get("payload_valid", True)):
                g["fresh_topic_count"] += 1
            if bool(info.get("live_confirmed")):
                g["live_confirmed"] = True
            if int(info.get("message_count_since_connect") or 0) > 0 and int(info.get("non_retained_seen_count_since_connect") or 0) == 0:
                g["retained_only"] = True
            if delivery_age is not None and receipts["received"] >= newest_delivery.get(group, -math.inf):
                newest_delivery[group] = receipts["received"]
                g["last_received_at"] = last_received
                g["age_s"] = age_s
            g["topics"].append(topic)
        # The AC boundary needs both directions; a recent auxiliary headunit
        # property or a single direction cannot certify the whole group.
        for group, expected in required.items():
            if group not in groups:
                continue
            g = groups[group]
            records = [self.zendure_mqtt_topics.get(topic) for topic in expected]
            records = [r if r and r.get("topic_group") == group else None for r in records]
            # Pair wall-clock display timestamps with their actual monotonic
            # receipts. A wall-clock adjustment cannot reorder observations.
            deliveries = []
            received = []
            valid_count = 0
            for topic, record in zip(expected, records):
                if record is None:
                    continue
                receipts = self._zendure_mqtt_topic_receipts.get(topic, {})
                delivery_age = self._mqtt_observation_age(now_monotonic, receipts.get("received"))
                live_age = self._mqtt_observation_age(now_monotonic, receipts.get("live"))
                if delivery_age is not None and record.get("last_received_at") is not None:
                    deliveries.append((delivery_age, record["last_received_at"]))
                if live_age is not None and record.get("last_live_received_at") is not None:
                    received.append((live_age, record["last_live_received_at"]))
                    valid_count += bool(record.get("last_live_payload_valid") and live_age <= timeout_s)
            g["last_delivery_at"] = max(deliveries, key=lambda pair: pair[0])[1] if expected and len(deliveries) == len(expected) else None
            complete = bool(expected) and len(received) == len(expected)
            g["required_topic_count"] = len(expected)
            g["required_received_count"] = len(deliveries)
            g["required_live_received_count"] = len(received)
            g["required_fresh_count"] = valid_count
            g["required_complete"] = complete
            g["required_fresh"] = complete and valid_count == len(expected) and self.mqtt_connected
            oldest_live = max(received, key=lambda pair: pair[0]) if complete else None
            g["last_received_at"] = oldest_live[1] if oldest_live else None
            g["age_s"] = int(oldest_live[0]) if oldest_live else None
            g["live_seen_since_connect"] = complete and all(bool(r and r.get("live_confirmed")) for r in records)
            g["live_confirmed"] = g["required_fresh"]
            g["retained_only"] = any(bool(r and r.get("message_count_since_connect")
                and not r.get("non_retained_seen_count_since_connect")) for r in records)
        return groups

    def update_zendure_mqtt_status(self, cfg: Dict[str, Any], now: Optional[float] = None, *, now_monotonic: Optional[float] = None) -> None:
        # `now` is retained for callers; wall time is not an age authority.
        mono = time.monotonic() if now_monotonic is None else now_monotonic
        device, timeout_s = self.mqtt_recovery_context(cfg)
        grace_s = int(cfg.get("ZENDURE_MQTT_AFTER_RESTART_GRACE_SECONDS", min(timeout_s, 90)))
        required_groups = {"soc", "headunit_power"}
        with self.lock:
            self._zendure_mqtt_diagnostic_device_id = device
            self._zendure_mqtt_diagnostic_timeout_s = timeout_s
            self._manufacturer_soc_status.configure(cfg)
            self._zendure_mqtt_recovery_evidence.configure(device, timeout_s)
            groups = self._zendure_mqtt_group_summary_locked(mono, timeout_s)
            missing = sorted(g for g in required_groups if g not in groups)
            stale = sorted(
                group for group, info in groups.items()
                if group in required_groups and not info.get("required_fresh", False)
            )
            live_groups = {group for group, info in groups.items() if group in required_groups and bool(info.get("live_confirmed"))}
            seen_live_groups = {group for group, info in groups.items() if group in required_groups and info.get("live_seen_since_connect")}
            retained_only_groups = {group for group, info in groups.items() if group in required_groups and bool(info.get("retained_only"))}
            last_critical_ages = [int(info.get("age_s")) for group, info in groups.items() if group in required_groups and info.get("age_s") is not None]
            self.zendure_mqtt_critical_data_age_s = max(last_critical_ages) if last_critical_ages else None
            self.zendure_mqtt_missing_critical_groups = ",".join(missing)
            self.zendure_mqtt_stale_critical_groups = ",".join(stale)
            self.zendure_mqtt_live_confirmed = required_groups.issubset(live_groups)
            self.zendure_mqtt_retained_only = bool(retained_only_groups) and not self.zendure_mqtt_live_confirmed
            self.zendure_mqtt_partial_stale = bool(stale) and bool(groups) and not set(stale).issuperset(required_groups)

            connect_age = self._mqtt_observation_age(mono, self._zendure_mqtt_connect_monotonic)
            if connect_age is not None:
                connect_age = int(connect_age)  # preserve existing integer grace boundary
            self.zendure_mqtt_after_broker_restart_no_live_updates = (
                bool(self.mqtt_connected)
                and connect_age is not None
                and connect_age > grace_s
                and not required_groups.issubset(seen_live_groups)
            )

            if not self.mqtt_connected:
                status = "ZENDURE_MQTT_STALE"
                reason = "MQTT nicht verbunden."
            elif self.zendure_mqtt_after_broker_restart_no_live_updates:
                status = "ZENDURE_MQTT_AFTER_BROKER_RESTART_NO_LIVE_UPDATES"
                reason = "Nach MQTT-Reconnect/Broker-Neustart keine nicht-retained Live-Werte aus kritischen Zendure-Gruppen."
            elif self.zendure_mqtt_retained_only:
                status = "ZENDURE_MQTT_RETAINED_ONLY"
                reason = "Kritische Zendure-Daten seit Reconnect nur als retained empfangen."
            elif missing or stale:
                status = "ZENDURE_MQTT_PARTIAL_STALE" if groups and not set(stale + missing).issuperset(required_groups) else "ZENDURE_MQTT_STALE"
                reason = "Fehlende/stale kritische Gruppen: " + ",".join(sorted(set(missing + stale)))
            else:
                status = "ZENDURE_MQTT_OK"
                reason = "Kritische Zendure-MQTT-Gruppen aktuell und Live-Empfang bestätigt."
            self.zendure_mqtt_overall_status = status
            self.zendure_mqtt_status_reason = reason
            if status != "ZENDURE_MQTT_OK":
                self._zendure_mqtt_recovery_evidence.break_window("CRITICAL_GROUP_NOT_CURRENT")
            self.zendure_mqtt_recovery_snapshot(mono)

    def zendure_mqtt_topic_groups_json(self, now_monotonic=None) -> str:
        with self.lock:
            mono = time.monotonic() if now_monotonic is None else now_monotonic
            groups = self._zendure_mqtt_group_summary_locked(mono, self._zendure_mqtt_diagnostic_timeout_s)
            compact = {k: {kk: vv for kk, vv in v.items() if kk != "topics"} for k, v in groups.items()}
            return json.dumps(compact, ensure_ascii=False, sort_keys=True, separators=(",", ":"))

    def zendure_mqtt_topics_json(self) -> str:
        with self.lock:
            mono = time.monotonic()
            topics = {key: dict(info) for key, info in self.zendure_mqtt_topics.items()}
            for topic, info in topics.items():
                parts = topic.split("/")
                if len(parts) == 4 and parts[:2] == ["Zendure", "sensor"] and parts[3] in _PACK_TOPIC_FIELDS:
                    info["pack_membership"] = self._pack_membership_locked(parts[2], mono)
            return json.dumps(topics, ensure_ascii=False, sort_keys=True, separators=(",", ":"))

    def set_cycle_timing(self, timing_parts: Dict[str, Any], slowest_step: str, slowest_step_ms: float, total_ms: float) -> None:
        with self.lock:
            clean: Dict[str, float] = {}
            for key, value in (timing_parts or {}).items():
                try:
                    clean[str(key)] = round(float(value), 3)
                except Exception:
                    continue
            self.last_cycle_total_ms = round(float(total_ms or 0), 3)
            self.last_cycle_slowest_step = str(slowest_step or "none")
            self.last_cycle_slowest_step_ms = round(float(slowest_step_ms or 0), 3)
            self.last_cycle_completed_epoch = time.time()
            self.care_completed_cycle_id = self.loop_counter
            self.last_cycle_timing_json = json.dumps(clean, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
            self.cycle_timing_history.append(dict(clean))
            stats: Dict[str, Dict[str, float]] = {}
            all_keys = sorted({key for item in self.cycle_timing_history for key in item})
            for key in all_keys:
                values = sorted(float(item[key]) for item in self.cycle_timing_history if key in item)
                if not values:
                    continue
                count = len(values)
                p95_index = max(0, min(count - 1, int((count * 0.95) + 0.999999) - 1))
                stats[key] = {
                    "samples": count,
                    "mean_ms": round(sum(values) / count, 3),
                    "p95_ms": round(values[p95_index], 3),
                    "max_ms": round(values[-1], 3),
                }
            self.last_cycle_timing_stats_json = json.dumps(stats, ensure_ascii=False, sort_keys=True, separators=(",", ":"))

    def set_measurement_log_status(self, status: Dict[str, Any]) -> None:
        with self.lock:
            self.measurement_log_status = str(status.get("measurement_log_status", self.measurement_log_status))
            self.measurement_log_status_reason = str(status.get("measurement_log_status_reason", self.measurement_log_status_reason))
            self.measurement_estimated_retention_hours = status.get("measurement_estimated_retention_hours", self.measurement_estimated_retention_hours)
            try:
                self.measurement_current_file_size_bytes = int(status.get("measurement_current_file_size_bytes", self.measurement_current_file_size_bytes) or 0)
            except Exception:
                pass
            self.measurement_free_disk_mb = status.get("measurement_free_disk_mb", self.measurement_free_disk_mb)
            self.measurement_log_path = str(status.get("measurement_log_path", self.measurement_log_path) or "")
            self.measurement_log_target_type = str(status.get("measurement_log_target_type", self.measurement_log_target_type) or "")
            self.measurement_log_active_target_type = str(status.get("measurement_log_active_target_type", self.measurement_log_active_target_type) or "")
            self.measurement_fallback_active = bool(status.get("measurement_fallback_active", self.measurement_fallback_active))
            try:
                self.measurement_fallback_count_since_start = int(status.get("measurement_fallback_count_since_start", self.measurement_fallback_count_since_start) or 0)
            except Exception:
                pass
            self.measurement_last_fallback_time = str(status.get("measurement_last_fallback_time", self.measurement_last_fallback_time) or "")
            self.measurement_last_fallback_reason = str(status.get("measurement_last_fallback_reason", self.measurement_last_fallback_reason) or "")
            self.measurement_db_status = str(status.get("measurement_db_status", self.measurement_db_status) or "")
            self.measurement_db_reason = str(status.get("measurement_db_reason", self.measurement_db_reason) or "")
            self.measurement_db_path = str(status.get("measurement_db_path", self.measurement_db_path) or "")
            try:
                self.measurement_db_queue_depth = int(status.get("measurement_db_queue_depth", self.measurement_db_queue_depth) or 0)
            except Exception:
                pass
            try:
                self.measurement_db_queue_capacity = int(status.get("measurement_db_queue_capacity", self.measurement_db_queue_capacity) or self.measurement_db_queue_capacity)
            except Exception:
                pass
            self.measurement_db_backend = str(status.get("measurement_db_backend", self.measurement_db_backend) or "")
            self.measurement_db_schema_version = status.get("measurement_db_schema_version", self.measurement_db_schema_version)
            self.measurement_db_storage_encoding = str(status.get("measurement_db_storage_encoding", self.measurement_db_storage_encoding) or "")
            self.measurement_db_run_id = status.get("measurement_db_run_id", self.measurement_db_run_id)
            self.measurement_db_last_write_epoch_s = status.get("measurement_db_last_write_epoch_s", self.measurement_db_last_write_epoch_s)
            self.measurement_db_last_write_duration_ms = status.get("measurement_db_last_write_duration_ms", self.measurement_db_last_write_duration_ms)
            self.measurement_db_prepare_duration_ms = status.get("measurement_db_prepare_duration_ms", self.measurement_db_prepare_duration_ms)
            self.measurement_db_error = str(status.get("measurement_db_error", self.measurement_db_error) or "")
            self.measurement_db_last_error = str(status.get("measurement_db_last_error", self.measurement_db_last_error) or "")
            self.measurement_db_last_error_epoch_s = status.get("measurement_db_last_error_epoch_s", self.measurement_db_last_error_epoch_s)
            self.measurement_db_last_success_epoch_s = status.get("measurement_db_last_success_epoch_s", self.measurement_db_last_success_epoch_s)
            self.measurement_db_write_stale = bool(status.get("measurement_db_write_stale", self.measurement_db_write_stale))
            try:
                self.measurement_db_consecutive_failures = int(status.get("measurement_db_consecutive_failures", self.measurement_db_consecutive_failures) or 0)
            except Exception:
                pass
            try:
                self.measurement_db_rows_written = int(status.get("measurement_db_rows_written", self.measurement_db_rows_written) or 0)
            except Exception:
                pass
            try:
                self.measurement_db_rows_dropped = int(status.get("measurement_db_rows_dropped", self.measurement_db_rows_dropped) or 0)
                self.measurement_db_rows_rejected_invalid_timestamp = int(status.get("measurement_db_rows_rejected_invalid_timestamp", self.measurement_db_rows_rejected_invalid_timestamp) or 0)
            except Exception:
                pass
            try:
                self.measurement_db_size_bytes = int(status.get("measurement_db_size_bytes", self.measurement_db_size_bytes) or 0)
            except Exception:
                pass

    def set_error(self, message: str) -> None:
        with self.lock:
            self.last_error = message
            self.last_error_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    def mark_zendure_mqtt_sensor(self, now: float, now_text: str) -> None:
        with self.lock:
            self.last_mqtt_zendure_sensor_update_epoch = now
            self.last_mqtt_zendure_sensor_update_time = now_text

    def _http_pack_inventory_current_locked(self, now_monotonic: float) -> bool:
        age = self._mqtt_observation_age(now_monotonic, self._http_pack_inventory_receipt)
        return bool(self._command_http_admitted and age is not None and age <= self._http_pack_inventory_timeout)

    def _pack_membership_locked(self, pack_sn: str, now_monotonic: float) -> str:
        if pack_sn == self._command_bound_device:
            return "HEADUNIT"
        if self._http_pack_inventory_current_locked(now_monotonic):
            if pack_sn in self._http_pack_ids:
                return "HTTP_BOUND"
            if self._http_pack_inventory_complete:
                return "NOT_IN_HTTP_INVENTORY"
        return "UNBOUND"

    def _remove_pack_record_locked(self, pack_sn: str) -> None:
        self.zendure_battery_details.pop(pack_sn, None)
        self._pack_temperature_received_monotonic.pop(pack_sn, None)
        self._pack_temperature_context.pop(pack_sn, None)
        self._pack_metric_raw.pop(pack_sn, None)

    def update_http_pack_inventory(self, device_id: str, generation: int, pack_ids, *,
                                   complete: bool, received_monotonic: float, timeout_s: float) -> None:
        """Accept membership only from an admitted identity-bound HTTP report."""
        with self.lock:
            now = time.monotonic()
            age = self._mqtt_observation_age(now, received_monotonic)
            if (not self._command_http_admitted or device_id != self._command_bound_device
                    or generation != self._command_http_generation or age is None
                    or age > timeout_s or (self._http_pack_inventory_receipt is not None
                                           and received_monotonic < self._http_pack_inventory_receipt)):
                return
            ids = tuple(pack_ids)
            if len(ids) > MAX_HTTP_PACKS or len(set(ids)) != len(ids) or device_id in ids:
                return
            self._http_pack_ids = frozenset(ids)
            self._http_pack_inventory_complete = bool(complete)
            self._http_pack_inventory_receipt = received_monotonic
            self._http_pack_inventory_timeout = timeout_s
            if complete:
                for sn in list(self.zendure_battery_details):
                    if sn != device_id and sn not in self._http_pack_ids:
                        self._remove_pack_record_locked(sn)
            self._refresh_pack_temperatures_locked(time.time(), now_monotonic=now)

    def _clear_http_pack_inventory_locked(self) -> None:
        self._http_pack_ids = frozenset()
        self._http_pack_inventory_complete = False
        self._http_pack_inventory_receipt = None
        self._http_pack_inventory_timeout = 0.0

    def _admit_pack_record_locked(self, pack_sn: str, source: str, now_monotonic: float) -> bool:
        membership = self._pack_membership_locked(pack_sn, now_monotonic)
        if membership == "NOT_IN_HTTP_INVENTORY":
            return False
        if pack_sn in self.zendure_battery_details or membership == "HEADUNIT":
            return True
        # The headunit has a reserved slot. An unbound wildcard must never
        # evict an already observed pack or exhaust slots for a verified report.
        others = [sn for sn in self.zendure_battery_details if sn != self._command_bound_device]
        if source == "MQTT" and membership != "HTTP_BOUND":
            return sum(self._pack_membership_locked(sn, now_monotonic) != "HTTP_BOUND" for sn in others) < MAX_LEGACY_MQTT_PACKS
        if len(others) < MAX_HTTP_PACKS + MAX_LEGACY_MQTT_PACKS:
            return True
        if membership == "HTTP_BOUND":
            for sn in others:
                if self._pack_membership_locked(sn, now_monotonic) != "HTTP_BOUND":
                    self._remove_pack_record_locked(sn)
                    return True
        return False

    @staticmethod
    def _pack_metric_fields():
        return {"power_w": "power_source", "soc_percent": "soc_source", "state": "state_source"}

    def _configure_pack_metric_selection_locked(self, cfg):
        self._pack_metric_fallback_only = bool(cfg.get("ZENDURE_LOCAL_API_TELEMETRY_FALLBACK_ONLY", True))
        self._pack_metric_soc_timeout = float(cfg.get("SOC_STALE_TIMEOUT_SECONDS", 90))
        self._pack_metric_power_timeout = float(cfg.get("ZENDURE_POWER_STALE_TIMEOUT_SECONDS", 90))
        self._pack_metric_http_enabled = bool(cfg.get("ZENDURE_LOCAL_API_USE_FOR_TELEMETRY", False))
        self._pack_metric_http_context = self.http_soc_context(cfg, self._command_http_generation)
        self._pack_metric_mqtt_context = self._ac_mqtt_context(cfg)
        for sn, contexts in self._pack_temperature_context.items():
            entry = self.zendure_battery_details[sn]
            for source, context in tuple(contexts.items()):
                matches = (context == self._pack_metric_http_context if source == "Lokale API"
                           else context[:3] == self._pack_metric_mqtt_context)
                if not matches:
                    del contexts[source]
                    self._pack_temperature_received_monotonic.get(sn, {}).pop(source, None)
                    entry["temperature_sources"].pop(source, None)
        for sn, records in self._pack_metric_raw.items():
            entry = self.zendure_battery_details[sn]
            for key, record in tuple(records.items()):
                source, prop = key
                matches = (record[3] == self._pack_metric_http_context if source == "Lokale API"
                           else record[3][:3] == self._pack_metric_mqtt_context)
                if not matches:
                    del records[key]
                    owner = self._pack_metric_fields()[prop]
                    if entry.get(owner) == source:
                        entry[prop] = None
                        entry[owner] = "-"

    def _pack_metric_candidate_locked(self, records, source, prop, mono):
        record = records.get((source, prop))
        if record is None or record[0] is None:
            return None
        age = self._mqtt_observation_age(mono, record[1])
        # Pack state is diagnostic only; use the existing general power
        # observation limit for its display, not a new control/safety gate.
        limit = self._pack_metric_soc_timeout if prop == "soc_percent" else self._pack_metric_power_timeout
        if source == "Lokale API":
            if not (self._pack_metric_http_enabled and self._command_http_admitted
                    and self.zendure_local_api_snapshot_valid and record[3] == self._pack_metric_http_context):
                return None
            limit = min(limit, self.zendure_local_api_snapshot_stale_after_s)
        elif record[3][:3] != self._pack_metric_mqtt_context:
            return None
        return record if age is not None and age <= limit else None

    def _select_pack_metrics_locked(self, entry, mono):
        records = self._pack_metric_raw.get(entry["pack_sn"], {})
        changed = False
        for prop, owner in self._pack_metric_fields().items():
            if not any((src, prop) in records for src in ("MQTT", "Lokale API")):
                continue  # legacy direct callers have no admitted producer record
            mqtt = self._pack_metric_candidate_locked(records, "MQTT", prop, mono)
            api = self._pack_metric_candidate_locked(records, "Lokale API", prop, mono)
            if api is not None and (not self._pack_metric_fallback_only or mqtt is None):
                source, record = "Lokale API", api
            elif mqtt is not None:
                source, record = "MQTT", mqtt
            else:
                source, record = "-", None
            value = record[0] if record is not None else None
            if entry.get(prop) != value or entry.get(owner) != source:
                entry[prop] = value
                entry[owner] = source
                changed = True
        return changed

    def reselect_zendure_pack_properties(self, cfg, *, now_monotonic=None):
        """Re-evaluate pack observations without report replay or age renewal."""
        with self.lock:
            mono = time.monotonic() if now_monotonic is None else now_monotonic
            fields = dict(self._pack_metric_fields(), temperature_c="temperature_source")
            before = [(sn, tuple((entry.get(prop), entry.get(owner)) for prop, owner in fields.items()))
                      for sn, entry in self.zendure_battery_details.items()]
            self._configure_pack_metric_selection_locked(cfg)
            self._refresh_pack_temperatures_locked(time.time(), now_monotonic=mono)
            after = [(sn, tuple((entry.get(prop), entry.get(owner)) for prop, owner in fields.items()))
                     for sn, entry in self.zendure_battery_details.items()]
            return before != after

    def zendure_pack_property_observations(self, now_monotonic=None):
        """Independent source values/ages; keep process-local receipts out of history rows."""
        with self.lock:
            mono = time.monotonic() if now_monotonic is None else now_monotonic
            result = {}
            for sn in sorted(self._pack_metric_raw.keys() | self._pack_temperature_received_monotonic.keys()):
                records = self._pack_metric_raw.get(sn, {})
                entry = self.zendure_battery_details[sn]
                metrics = {}
                for prop, owner in self._pack_metric_fields().items():
                    observations = {}
                    for source in ("MQTT", "Lokale API"):
                        record = records.get((source, prop))
                        if record is None:
                            observations[source] = None
                            continue
                        value, receipt, epoch, context = record
                        observations[source] = {"value": value, "valid_value": value is not None,
                            "received_monotonic": receipt, "received_epoch": epoch,
                            "generation": context[-1], "age_s": self._mqtt_observation_age(mono, receipt),
                            "current": self._pack_metric_candidate_locked(records, source, prop, mono) is not None}
                    source = entry.get(owner, "-")
                    selected = observations.get(source)
                    metrics[prop] = {"observations": observations, "selected": {
                        "source": source, "value": entry.get(prop),
                        "received_monotonic": selected["received_monotonic"] if selected else None,
                        "received_epoch": selected["received_epoch"] if selected else None,
                        "age_s": selected["age_s"] if selected else None,
                        "current": bool(selected and selected["current"])}}
                observations = {}
                for source in ("MQTT", "Lokale API"):
                    info = entry.get("temperature_sources", {}).get(source)
                    receipt = self._pack_temperature_received_monotonic.get(sn, {}).get(source)
                    if info is None or receipt is None:
                        observations[source] = None
                        continue
                    context = self._pack_temperature_context.get(sn, {}).get(source)
                    age = self._mqtt_observation_age(mono, receipt)
                    value = info.get("temperature_c")
                    observations[source] = {"value": value, "valid_value": value is not None,
                        "received_monotonic": receipt, "received_epoch": info.get("update_epoch"),
                        "generation": context[-1] if context is not None else None, "age_s": age,
                        "current": value is not None and age is not None and age <= 120}
                source = entry.get("temperature_source", "-")
                selected = observations.get(source)
                metrics["temperature_c"] = {"observations": observations, "selected": {
                    "source": source, "value": entry.get("temperature_c"),
                    "received_monotonic": selected["received_monotonic"] if selected else None,
                    "received_epoch": selected["received_epoch"] if selected else None,
                    "age_s": selected["age_s"] if selected else None,
                    "current": bool(selected and selected["current"])}}
                result[sn] = {"membership": self._pack_membership_locked(sn, mono), "properties": metrics}
            return result

    def _select_pack_temperature_locked(self, entry: Dict[str, Any], now_monotonic: float) -> None:
        sources = entry.get("temperature_sources") or {}
        receipts = self._pack_temperature_received_monotonic.get(entry.get("pack_sn"), {})
        fresh = {name: info for name, info in sources.items()
                 if info.get("temperature_c") is not None and name in receipts
                 and 0 <= now_monotonic - receipts[name] <= 120}
        selected = "MQTT" if "MQTT" in fresh else max(
            fresh, key=lambda name: receipts[name], default=None)
        info = fresh.get(selected, {})
        entry["temperature_c"] = info.get("temperature_c")
        entry["temperature_source"] = selected or "-"
        entry["temperature_raw"] = info.get("raw_value")
        entry["temperature_update_time"] = info.get("update_time", "-")

    def _refresh_pack_temperatures_locked(self, now_epoch: float, *, now_monotonic: Optional[float] = None, record_extrema: bool = False) -> None:
        now_text = datetime.fromtimestamp(now_epoch).strftime("%Y-%m-%d %H:%M:%S")
        mono = time.monotonic() if now_monotonic is None else now_monotonic
        for entry in self.zendure_battery_details.values():
            entry["pack_membership"] = self._pack_membership_locked(entry["pack_sn"], mono)
            self._select_pack_temperature_locked(entry, mono)
            self._select_pack_metrics_locked(entry, mono)
        def sort_key(e):
            sn = str(e.get("pack_sn", ""))
            return ("0" if sn == "headunit" or sn == self._command_bound_device or sn.startswith("HEC") else "1") + sn
        details = sorted(self.zendure_battery_details.values(), key=sort_key)
        self.zendure_pack_temperatures = [
            {"pack_sn": e.get("pack_sn"), "temperature_c": e.get("temperature_c"),
             "pack_membership": e.get("pack_membership", "UNBOUND"),
             "source": e.get("temperature_source"), "temperature_raw": e.get("temperature_raw"),
             "temperature_sources": e.get("temperature_sources", {}),
             "highest_temperature_c": e.get("highest_temperature_c"),
             "highest_temperature_time": e.get("highest_temperature_time"),
             "lowest_temperature_c": e.get("lowest_temperature_c"),
             "lowest_temperature_time": e.get("lowest_temperature_time")}
            for e in details if e.get("temperature_c") is not None]
        values = [e["temperature_c"] for e in details if e.get("temperature_c") is not None]
        self.current_battery_temperature_c = max(values, default=None)
        if values and record_extrema:
            if self.highest_battery_temperature_c is None or max(values) > self.highest_battery_temperature_c:
                self.highest_battery_temperature_c = max(values)
                self.highest_battery_temperature_time = now_text
            if self.lowest_battery_temperature_c is None or min(values) < self.lowest_battery_temperature_c:
                self.lowest_battery_temperature_c = min(values)
                self.lowest_battery_temperature_time = now_text

    def _invalidate_pack_metrics_locked(self, source: Optional[str] = None, *, now_epoch: Optional[float] = None) -> None:
        """Remove active observations of an obsolete context, not persisted history."""
        now = time.time() if now_epoch is None else now_epoch
        mono = time.monotonic()
        if source is None or source == "Lokale API":
            self._clear_http_pack_inventory_locked()
        if source is None:
            self.zendure_battery_details.clear()
            self._pack_temperature_received_monotonic.clear()
            self._pack_temperature_context.clear()
            self._pack_metric_raw.clear()
        else:
            for sn, entry in list(self.zendure_battery_details.items()):
                sources = entry.get("temperature_sources") or {}
                sources.pop(source, None)
                receipts = self._pack_temperature_received_monotonic.get(sn, {})
                receipts.pop(source, None)
                contexts = self._pack_temperature_context.get(sn, {})
                contexts.pop(source, None)
                if not contexts:
                    self._pack_temperature_context.pop(sn, None)
                if not receipts:
                    self._pack_temperature_received_monotonic.pop(sn, None)
                entry["temperature_sources"] = sources
                for prop, owner in (("power_w", "power_source"), ("soc_percent", "soc_source"), ("state", "state_source")):
                    if entry.get(owner) == source:
                        entry[prop] = None
                        entry[owner] = "-"
                records = self._pack_metric_raw.get(sn, {})
                for key in tuple(records):
                    if key[0] == source:
                        del records[key]
                # Only independently current surviving observations can be selected.
                self._select_pack_metrics_locked(entry, mono)
                self._select_pack_temperature_locked(entry, mono)
                remaining = [entry.get(k) for k in ("temperature_c", "power_w", "soc_percent", "state")]
                if not any(v is not None for v in remaining) and not sources and not records:
                    self._remove_pack_record_locked(sn)
                elif entry.get("data_source") == source:
                    # Legacy aggregate label cannot attest to a surviving value.
                    entry["data_source"] = "-"
                    entry["last_update_time"] = "-"
        self._refresh_pack_temperatures_locked(now, now_monotonic=mono)

    def update_zendure_battery_metrics(self, source: str, battery_metrics: List[Dict[str, Any]], update_epoch: Optional[float] = None, *, received_monotonic: Optional[float] = None, cfg=None, generation=None) -> None:
        """Merge pack observations; an unbound MQTT-only row remains explicitly unbound."""
        with self.lock:
            now_epoch = time.time() if update_epoch is None else float(update_epoch)
            now_text = datetime.fromtimestamp(now_epoch).strftime("%Y-%m-%d %H:%M:%S")
            now_monotonic = time.monotonic()
            # Historical wall timestamps are not evidence of elapsed time.
            # An explicitly dated producer must also supply its receipt clock.
            receipt = now_monotonic if update_epoch is None and received_monotonic is None else received_monotonic
            producer = cfg is not None
            context = None
            if producer:
                if self._command_bound_device != cfg.get("DEVICE_ID") or self._mqtt_observation_age(now_monotonic, receipt) is None:
                    return
                if source == "Lokale API":
                    if not self._command_http_admitted or generation != self._command_http_generation:
                        return
                    context = self.http_soc_context(cfg, generation)
                elif source == "MQTT":
                    context = self._ac_mqtt_context(cfg) + (generation,)
                else:
                    return
                self._configure_pack_metric_selection_locked(cfg)
            updated = False
            for item in battery_metrics:
                pack_sn = item.get("pack_sn") or item.get("sn")
                if (not isinstance(pack_sn, str) or not pack_sn.strip() or pack_sn != pack_sn.strip()
                        or any(c in pack_sn for c in "/+#\x00")):
                    continue
                if not self._admit_pack_record_locked(pack_sn, source, now_monotonic):
                    self.zendure_pack_inventory_rejected_count += 1
                    continue
                entry = self.zendure_battery_details.get(pack_sn, {
                    "pack_sn": pack_sn, "temperature_c": None, "temperature_source": "-",
                    "temperature_raw": None, "temperature_update_time": "-", "temperature_sources": {},
                    "power_w": None, "power_source": "-", "soc_percent": None, "soc_source": "-",
                    "state": None, "state_source": "-", "data_source": source, "last_update_time": "-",
                    "highest_temperature_c": None, "highest_temperature_time": "-",
                    "lowest_temperature_c": None, "lowest_temperature_time": "-",
                })
                admitted = False
                if "temperature_c" in item:
                    previous = self._pack_temperature_received_monotonic.get(pack_sn, {}).get(source)
                    if (self._mqtt_observation_age(now_monotonic, receipt) is not None
                            and (previous is None or receipt > previous)):
                        # An explicitly invalid observation revokes only its own source.
                        # Keep its receipt as a watermark so older data cannot resurrect it.
                        value = item["temperature_c"]
                        try:
                            temp = round(float(value), 1) if not isinstance(value, bool) else None
                            if temp is not None and not math.isfinite(temp):
                                temp = None
                        except (ValueError, TypeError, OverflowError):
                            temp = None
                        raw = item.get("temperature_raw", item.get("raw_value", value))
                        if (not isinstance(raw, (str, int, float, bool))
                                or (isinstance(raw, str) and len(raw) > 128)
                                or (isinstance(raw, float) and not math.isfinite(raw))):
                            raw = None
                        self._pack_temperature_received_monotonic.setdefault(pack_sn, {})[source] = receipt
                        if producer:
                            self._pack_temperature_context.setdefault(pack_sn, {})[source] = context
                        entry["temperature_sources"][source] = {
                            "temperature_c": temp, "raw_value": raw,
                            "update_time": now_text, "update_epoch": now_epoch}
                        self._select_pack_temperature_locked(entry, now_monotonic)
                        selected = entry["temperature_c"]
                        if selected is not None:
                            for name, comparison in (("highest", lambda a,b: a>b), ("lowest", lambda a,b: a<b)):
                                key = name + "_temperature_c"
                                if entry.get(key) is None or comparison(selected, entry[key]):
                                    entry[key] = selected
                                    entry[name + "_temperature_time"] = now_text
                        admitted = True
                if producer:
                    for prop in self._pack_metric_fields():
                        if prop not in item:
                            continue
                        records = self._pack_metric_raw.setdefault(pack_sn, {})
                        key = (source, prop)
                        previous = records.get(key)
                        if previous is not None and receipt <= previous[1]:
                            continue
                        raw = item[prop]
                        if prop == "state":
                            value = str(raw) if isinstance(raw, (str, int, float, bool)) and str(raw).strip() and len(str(raw)) <= 128 else None
                            if isinstance(raw, float) and not math.isfinite(raw):
                                value = None
                        else:
                            value = telemetry_int(raw, minimum=0 if prop == "soc_percent" else None,
                                                  maximum=100 if prop == "soc_percent" else None)
                        records[key] = (value, receipt, now_epoch, context)
                        admitted = True  # invalid observations also have a watermark
                    self._select_pack_metrics_locked(entry, now_monotonic)
                else:
                    for prop, owner in (("power_w", "power_source"), ("soc_percent", "soc_source")):
                        value = telemetry_int(item.get(prop), minimum=0 if prop == "soc_percent" else None,
                                              maximum=100 if prop == "soc_percent" else None)
                        if value is not None:
                            entry[prop] = value
                            entry[owner] = source
                            admitted = True
                    if item.get("state") is not None:
                        entry["state"] = str(item["state"])
                        entry["state_source"] = source
                        admitted = True
                if admitted:
                    entry["data_source"] = source
                    entry["last_update_time"] = now_text
                    self.zendure_battery_details[pack_sn] = entry
                    updated = True
            if updated:
                self._refresh_pack_temperatures_locked(now_epoch, now_monotonic=now_monotonic, record_extrema=True)

    def update_zendure_temperature(self, source: str, pack_temperatures: List[Dict[str, Any]], *, received_monotonic: Optional[float] = None) -> None:
        self.update_zendure_battery_metrics(source, pack_temperatures, received_monotonic=received_monotonic)

    @staticmethod
    def _normalize_zendure_command_property(name: str, value: Any) -> Any:
        key = str(name or "")
        if key == "smartMode":
            if isinstance(value, str):
                text = value.strip().upper()
                if text == "ON":
                    return 1
                if text == "OFF":
                    return 0
            try:
                return 1 if int(float(value)) == 1 else 0
            except Exception:
                return None
        if key == "acMode":
            if isinstance(value, str):
                text = value.strip()
                if text in {"Input mode", "Output mode"}:
                    return text
                try:
                    value = int(float(text))
                except Exception:
                    return ""
            try:
                numeric = int(value)
            except Exception:
                return ""
            return "Input mode" if numeric == 1 else "Output mode" if numeric == 2 else ""
        if key in {"inputLimit", "outputLimit", "inverseMaxPower", "chargeMaxLimit", "gridOffMode"}:
            try:
                return int(round(float(value)))
            except Exception:
                return None
        return value

    @staticmethod
    def _command_property_mapping() -> Dict[str, tuple]:
        return {
            "smartMode": ("zendure_command_smart_mode", "zendure_command_smart_mode_updated_epoch"),
            "acMode": ("zendure_command_ac_mode", "zendure_command_ac_mode_updated_epoch"),
            "inputLimit": ("zendure_command_input_limit_w", "zendure_command_input_limit_updated_epoch"),
            "outputLimit": ("zendure_command_output_limit_w", "zendure_command_output_limit_updated_epoch"),
            "inverseMaxPower": ("zendure_device_inverse_max_power_w", "zendure_device_inverse_max_power_updated_epoch"),
            "chargeMaxLimit": ("zendure_device_charge_max_limit_w", "zendure_device_charge_max_limit_updated_epoch"),
            "gridOffMode": ("zendure_grid_off_mode", "zendure_grid_off_mode_updated_epoch"),
        }

    def _invalidate_selected_command_properties_locked(self, source: Optional[str] = None, key: Optional[str] = None) -> None:
        """Forget selected values, never promote an unverified fallback source."""
        changed = False
        for name, (value_attr, epoch_attr) in self._command_property_mapping().items():
            if key is not None and name != key:
                continue
            if source is not None and self._command_property_owners.get(name) != source:
                continue
            setattr(self, value_attr, "" if name == "acMode" else None)
            setattr(self, epoch_attr, None)
            self._command_property_owners.pop(name, None)
            if name == "inverseMaxPower":
                self.zendure_device_inverse_max_power_source = ""
            changed = True
        if changed:
            remaining = [(getattr(self, epoch_attr), self._command_property_owners[name])
                         for name, (_, epoch_attr) in self._command_property_mapping().items()
                         if name in self._command_property_owners and getattr(self, epoch_attr) is not None]
            latest = max(remaining, default=(None, ""))
            self.zendure_command_state_updated_epoch, self.zendure_command_state_source = latest
            self._refresh_zendure_command_state_locked(max_age_s=self._command_readback_max_age_s)

    @staticmethod
    def _headunit_power_fields():
        return (
            ("actual_zendure_charge_power", "actual_zendure_pack_input_update_epoch"),
            ("actual_zendure_discharge_power", "actual_zendure_output_home_update_epoch"),
            ("actual_zendure_grid_input_power", "actual_zendure_grid_input_update_epoch"),
            ("actual_zendure_output_pack_power", "actual_zendure_output_pack_update_epoch"),
            ("actual_zendure_grid_off_power", "actual_zendure_grid_off_update_epoch"),
            ("actual_zendure_solar_input_power", "actual_zendure_solar_input_update_epoch"),
        )

    def _invalidate_selected_headunit_telemetry_locked(self, source=None):
        """Discard obsolete selected headunit observations, not historical records.

        Called under state.lock. Do not resurrect a previous cache on source
        loss. Independent observations from the other source are retained.
        """
        if source in (None, "MQTT"):
            self._mqtt_soc_observation = None
            self.mqtt_battery_soc = None
            self._mqtt_soc_received_monotonic = None
            self.last_mqtt_soc_update_epoch = None
            self.last_mqtt_soc_update_time = "-"
            self.last_mqtt_zendure_sensor_update_epoch = None
            self.last_mqtt_zendure_sensor_update_time = "-"
        if source in (None, "Lokale API"):
            self.local_api_soc = None
            self.local_api_electric_level = None
            self.local_api_pack_soc_level = None
            self._api_soc_received_monotonic = None
            self._api_soc_context = None
            self._http_soc_observations.clear()
            self._http_soc_eligible = False
            self.last_local_api_update_epoch = None
            self.last_local_api_update_time = "-"
        for records in (self._ac_raw_observations, self._aux_power_raw_observations):
            for key in tuple(records):
                if source is None or key[0] == source:
                    del records[key]
        self._invalidate_selected_soc_locked(source)
        self._invalidate_selected_power_fields_locked(source)

    def _invalidate_selected_soc_locked(self, source=None):
        if source is None or self._selected_soc_owner == source:
            self.battery_soc = None
            self._soc_received_monotonic = None
            self.last_soc_update_epoch = None
            self.last_soc_update_time = "-"
            self._selected_soc_owner = ""
            self._selected_http_soc_property = ""
            self.zendure_telemetry_source = "none"
            self.zendure_local_api_fallback_active = False
            self.soc_available = self.soc_fresh = self.soc_valid = self.soc_used_for_control = False
            self.soc_age_seconds = None
            self.soc_validity_reason = "SOC_MISSING"

    def invalidate_mqtt_soc_observation(self):
        """Invalid explicit live SOC revokes only the MQTT SOC observation."""
        with self.lock:
            self.mqtt_battery_soc = None
            self._mqtt_soc_received_monotonic = None
            self.last_mqtt_soc_update_epoch = None
            self.last_mqtt_soc_update_time = "-"
            self._invalidate_selected_soc_locked("MQTT")

    def observe_mqtt_soc(self, raw, cfg, *, update_epoch, received_monotonic, generation):
        """Record admitted non-retained MQTT SOC, including invalid watermarks.

        The bridge holds its connection/headunit generation fence. Missing or
        retained deliveries never enter this path. The legacy raw fields keep
        their valid-value semantics; the record keeps the actual receipt even
        when the payload is invalid.
        """
        with self.lock:
            mono = time.monotonic()
            if (self._command_bound_device != cfg.get("DEVICE_ID")
                    or not self._command_bound_device
                    or self._mqtt_observation_age(mono, received_monotonic) is None):
                return False
            context = self._ac_mqtt_context(cfg) + (generation,)
            previous = self._mqtt_soc_observation
            if previous is not None and received_monotonic <= previous[1]:
                return False
            value = telemetry_int(raw, minimum=0, maximum=100)
            self._mqtt_soc_observation = (value, received_monotonic, update_epoch, context)
            if value is None:
                self.invalidate_mqtt_soc_observation()
            else:
                self.mqtt_battery_soc = value
                self._mqtt_soc_received_monotonic = received_monotonic
                self.last_mqtt_soc_update_epoch = update_epoch
                self.last_mqtt_soc_update_time = datetime.fromtimestamp(update_epoch).strftime("%H:%M:%S")
            self.reselect_zendure_soc(cfg, now_epoch=update_epoch, now_monotonic=mono)
            return True

    def _invalidate_selected_power_fields_locked(self, source=None, fields=None):
        changed = False
        for value_attr, epoch_attr in self._headunit_power_fields():
            if fields is not None and value_attr not in fields:
                continue
            if source is not None and self._selected_power_owners.get(value_attr) != source:
                continue
            setattr(self, value_attr, 0)
            setattr(self, epoch_attr, None)
            self._selected_power_owners.pop(value_attr, None)
            self._power_received_monotonic.pop(value_attr, None)
            changed = True
            if value_attr in ("actual_zendure_grid_input_power", "actual_zendure_discharge_power"):
                self._headunit_context_requires_ac_pair = True
        if changed:
            epochs = [getattr(self, e) for _, e in self._headunit_power_fields() if getattr(self, e) is not None]
            self.last_zendure_power_update_epoch = max(epochs, default=None)
            self.last_zendure_power_update_time = (datetime.fromtimestamp(self.last_zendure_power_update_epoch).strftime("%H:%M:%S")
                if self.last_zendure_power_update_epoch is not None else "-")
            self._refresh_zendure_headunit_power_locked()

    def bind_command_readback_context(self, device_id: Any, http_generation: Optional[int] = None, *, reject_http: bool = False) -> None:
        with self.lock:
            device = device_id if isinstance(device_id, str) and device_id.strip() else None
            if self._command_bound_device is not None and device != self._command_bound_device:
                self._invalidate_selected_command_properties_locked()
                self._invalidate_selected_headunit_telemetry_locked()
                self._invalidate_pack_metrics_locked()
                self._command_http_admitted = False
                # Prevent A -> B -> A from reusing A's pre-switch live evidence.
                self._reset_mqtt_live_receipts_locked()
            self._command_bound_device = device
            generation_changed = (http_generation is not None and self._command_http_generation is not None
                                  and http_generation != self._command_http_generation)
            if http_generation is not None:
                self._command_http_generation = http_generation
                self._command_http_admitted = bool(device and not reject_http)
            if reject_http:
                self._command_http_admitted = False
            self._command_readback_evidence.bind(device, http_generation)
            if reject_http or generation_changed:
                self._invalidate_selected_command_properties_locked("Lokale API")
                self._invalidate_selected_headunit_telemetry_locked("Lokale API")
                self._invalidate_pack_metrics_locked("Lokale API")
            if reject_http:
                self._command_readback_evidence.invalidate("HTTP")
            if self._command_readback_live_admission_seen:
                self._refresh_zendure_command_state_locked(max_age_s=self._command_readback_max_age_s)

    def update_zendure_command_property(self, name: str, value: Any, source: str, now: Optional[float] = None, *, device_id: Optional[str] = None, retained: bool = False, received_monotonic: Optional[float] = None, generation: Optional[int] = None) -> bool:
        """Admit readback once; return whether a live observation reached consumers.

        Invalid live observations are admitted (and invalidate their own value);
        rejected or retained observations must not update the bridge cache.
        """
        key = str(name or "")
        normalized = self._normalize_zendure_command_property(key, value)
        epoch = time.time() if now is None else float(now)
        target = self._command_property_mapping().get(key)
        if target is None:
            return False
        with self.lock:
            if source == "Lokale API" and device_id is not None:
                # CP69 report admission is supplemented by a state-local fence;
                # never accept an observation for a context that has been replaced.
                if (not self._command_http_admitted or device_id != self._command_bound_device
                        or generation is None or generation != self._command_http_generation):
                    return False
            if device_id is not None or received_monotonic is not None:
                self._command_readback_live_admission_seen = True
                if device_id is None or received_monotonic is None:
                    return False
                admitted = self._command_readback_evidence.observe(
                    key, {"MQTT": "MQTT", "Lokale API": "HTTP"}.get(source, ""),
                    value, normalized, device_id, epoch, received_monotonic, retained, generation)
                if not admitted:
                    return False
            if source == "MQTT" and retained:
                return False  # diagnostic delivery only; never refresh selected state
            if source == "MQTT" and device_id is not None:
                normalized = evidence_value(key, value, normalized)
                if normalized is None:
                    self._invalidate_selected_command_properties_locked(source, key)
                    self._refresh_zendure_command_state_locked(max_age_s=self._command_readback_max_age_s)
                    return True
            if normalized is None or (key == "acMode" and not normalized):
                if source == "Lokale API" and device_id is not None:
                    # A missing/invalid new HTTP property cannot keep the old
                    # HTTP-owned value looking current; independent MQTT is kept.
                    self._invalidate_selected_command_properties_locked(source, key)
                    self._refresh_zendure_command_state_locked(max_age_s=self._command_readback_max_age_s)
                return True
            setattr(self, target[0], normalized)
            setattr(self, target[1], epoch)
            self._command_property_owners[key] = source
            if key == "inverseMaxPower":
                self.zendure_device_inverse_max_power_source = str(source or "UNKNOWN")
            self.zendure_command_state_updated_epoch = epoch
            self.zendure_command_state_source = str(source or "UNKNOWN")
            self._refresh_zendure_command_state_locked(epoch, max_age_s=self._command_readback_max_age_s)
            return True

    def _refresh_zendure_command_state_locked(self, now: Optional[float] = None, max_age_s: float = 30.0, *, now_monotonic: Optional[float] = None) -> None:
        epoch = time.time() if now is None else float(now)
        max_age = max(1.0, float(max_age_s))

        def fresh(value: Any, updated: Optional[float]) -> bool:
            return value is not None and updated is not None and (epoch - float(updated)) <= max_age

        smart_fresh = fresh(self.zendure_command_smart_mode, self.zendure_command_smart_mode_updated_epoch)
        ac_fresh = bool(self.zendure_command_ac_mode) and fresh(self.zendure_command_ac_mode, self.zendure_command_ac_mode_updated_epoch)
        input_fresh = fresh(self.zendure_command_input_limit_w, self.zendure_command_input_limit_updated_epoch)
        output_fresh = fresh(self.zendure_command_output_limit_w, self.zendure_command_output_limit_updated_epoch)
        if self._command_readback_live_admission_seen:
            mono = time.monotonic() if now_monotonic is None else now_monotonic
            sources = set()
            qualification = {}
            for key in CORE:
                value_attr, epoch_attr = self._command_property_mapping()[key]
                owner = self._command_property_owners.get(key, "")
                source = {"MQTT": "MQTT", "Lokale API": "HTTP"}.get(owner)
                qualification[key] = self._command_readback_evidence.qualify_selected(
                    key, source, getattr(self, value_attr), getattr(self, epoch_attr), mono, max_age)
                if qualification[key] == "CURRENT":
                    sources.add(owner)
            self._command_core_qualification = qualification
            self._command_core_source = (next(iter(sources)) if len(sources) == 1
                                         else "MIXED" if sources else "UNKNOWN")
            smart_fresh, ac_fresh, input_fresh, output_fresh = (
                qualification[key] == "CURRENT" for key in CORE)
        self.zendure_flash_protection_active = bool(smart_fresh and self.zendure_command_smart_mode == 1)
        if self.zendure_flash_protection_active:
            self.zendure_flash_protection_reason = "smartMode=1 frisch rückgelesen; dynamische Änderungen werden nicht in Flash geschrieben."
        elif self._command_readback_live_admission_seen and self._command_core_qualification.get("smartMode") == "CONFLICT":
            self.zendure_flash_protection_reason = "Widersprüchliche aktuelle smartMode-Rücklesungen; dynamische Leistungsbefehle gesperrt."
        elif smart_fresh:
            self.zendure_flash_protection_reason = "smartMode=0 rückgelesen; dynamische Leistungsbefehle sind bis zur Aktivierung gesperrt."
        else:
            self.zendure_flash_protection_reason = "smartMode nicht frisch bestätigt; dynamische Leistungsbefehle sind bis zur Rücklesung gesperrt."
        self.zendure_command_state_complete = bool(smart_fresh and ac_fresh and input_fresh and output_fresh)
        if self.zendure_command_state_complete:
            self.zendure_command_state_reason = "smartMode, acMode, inputLimit und outputLimit frisch rückgelesen."
        else:
            missing = []
            if not smart_fresh:
                missing.append("smartMode")
            if not ac_fresh:
                missing.append("acMode")
            if not input_fresh:
                missing.append("inputLimit")
            if not output_fresh:
                missing.append("outputLimit")
            conflicts = [k for k in missing if self._command_core_qualification.get(k) == "CONFLICT"]
            self.zendure_command_state_reason = "Nicht aktuell bestätigt: " + ", ".join(missing)
            if conflicts:
                self.zendure_command_state_reason += "; widersprüchlich: " + ", ".join(conflicts)
        if self._command_readback_live_admission_seen:
            self._refresh_bound_command_match_locked()

    def _refresh_bound_command_match_locked(self) -> None:
        # Match the recorded desired batch and qualified readback atomically.
        # A matching register set is not a publish acknowledgement or effect.
        if (not self.zendure_command_state_complete
                or self.command_desired_sequence_id <= 0
                or self.command_desired_intent == "IDLE"):
            self.command_readback_matches_desired = False
            self.command_readback_mismatch_fields = "NOT_EVALUABLE"
            return
        fields = (("SMART_MODE", self.zendure_command_smart_mode, self.command_desired_smart_mode),
                  ("AC_MODE", self.zendure_command_ac_mode, self.command_desired_ac_mode),
                  ("INPUT_LIMIT", self.zendure_command_input_limit_w, self.command_desired_input_limit_w),
                  ("OUTPUT_LIMIT", self.zendure_command_output_limit_w, self.command_desired_output_limit_w))
        mismatches = [name for name, actual, desired in fields if actual != desired]
        self.command_readback_matches_desired = not mismatches
        self.command_readback_mismatch_fields = ("NONE" if not mismatches else
                                                mismatches[0] if len(mismatches) == 1 else "MULTIPLE")

    def refresh_bound_command_match(self, max_age_s: float) -> bool:
        """Refresh the live comparison; legacy unbound diagnostic callers stay separate."""
        with self.lock:
            if not self._command_readback_live_admission_seen:
                return False
            self._command_readback_max_age_s = max(1.0, float(max_age_s))
            self._refresh_zendure_command_state_locked(max_age_s=self._command_readback_max_age_s)
            return True

    def _selected_command_observation_age_locked(self, key, now_epoch, now_monotonic):
        value_attr, epoch_attr = self._command_property_mapping()[key]
        value, epoch = getattr(self, value_attr), getattr(self, epoch_attr)
        if self._command_readback_live_admission_seen:
            source = {"MQTT": "MQTT", "Lokale API": "HTTP"}.get(self._command_property_owners.get(key))
            return self._command_readback_evidence.selected_age(key, source, value, epoch, now_monotonic)
        # Keep historical direct-state diagnostic callers compatible.
        return max(0.0, now_epoch - float(epoch)) if value is not None and epoch is not None else None

    def _selected_command_observations_locked(self, now_epoch, now_monotonic, max_age_s):
        result = {}
        for key in PROPERTIES:
            value_attr, epoch_attr = self._command_property_mapping()[key]
            value, epoch = getattr(self, value_attr), getattr(self, epoch_attr)
            source = {"MQTT": "MQTT", "Lokale API": "HTTP"}.get(self._command_property_owners.get(key))
            age = self._selected_command_observation_age_locked(key, now_epoch, now_monotonic)
            qualification = (self._command_readback_evidence.qualify_selected(
                key, source, value, epoch, now_monotonic, max_age_s)
                if self._command_readback_live_admission_seen else "NOT_CURRENT_OR_UNBOUND")
            result[key] = {"source": source or "UNKNOWN", "age_s": age,
                           "qualification": qualification}
        return result

    def _qualified_command_core_value_locked(self, key):
        value_attr, _ = self._command_property_mapping()[key]
        if self._command_readback_live_admission_seen and self._command_core_qualification.get(key) != "CURRENT":
            return "" if key == "acMode" else None
        return getattr(self, value_attr)

    def _qualified_command_source_locked(self):
        return self._command_core_source if self._command_readback_live_admission_seen else self.zendure_command_state_source

    def _directional_device_cap_locked(self, key, mono, max_age_s):
        attr, epoch_attr = self._command_property_mapping()[key]
        owner = {"MQTT": "MQTT", "Lokale API": "HTTP"}.get(self._command_property_owners.get(key))
        return self._command_readback_evidence.cap_disposition(
            key, owner, getattr(self, attr), getattr(self, epoch_attr), mono, max_age_s)

    def zendure_command_state_snapshot(self, max_age_s: float = 30.0, now: Optional[float] = None, *, now_monotonic: Optional[float] = None) -> Dict[str, Any]:
        with self.lock:
            epoch = time.time() if now is None else float(now)
            self._command_readback_max_age_s = max(1.0, float(max_age_s))
            self._refresh_zendure_command_state_locked(epoch, max_age_s=max_age_s, now_monotonic=now_monotonic)
            return {
                "smart_mode": self._qualified_command_core_value_locked("smartMode"),
                "ac_mode": self._qualified_command_core_value_locked("acMode"),
                "input_limit_w": self._qualified_command_core_value_locked("inputLimit"),
                "output_limit_w": self._qualified_command_core_value_locked("outputLimit"),
                "inverse_max_power_w": self.zendure_device_inverse_max_power_w,
                "inverse_max_power_source": self.zendure_device_inverse_max_power_source,
                "inverse_max_power_updated_epoch": self.zendure_device_inverse_max_power_updated_epoch,
                "charge_max_limit_w": self.zendure_device_charge_max_limit_w,
                "grid_off_mode": self.zendure_grid_off_mode,
                "device_cap_dispositions": {
                    k: self._directional_device_cap_locked(k, time.monotonic() if now_monotonic is None else now_monotonic, max_age_s)
                    for k in ("chargeMaxLimit", "inverseMaxPower")},
                "flash_protection_active": self.zendure_flash_protection_active,
                "complete": self.zendure_command_state_complete,
                "reason": self.zendure_command_state_reason,
                "source": self._qualified_command_source_locked(),
                "selected_core_qualification": dict(self._command_core_qualification),
                "selected_observations": self._selected_command_observations_locked(
                    epoch, time.monotonic() if now_monotonic is None else now_monotonic, max_age_s),
            }

    def qualified_http_event_evidence(self, cfg, snapshot, max_age_s, tolerance_w):
        """Qualify the exact admitted report, not a stitched or refreshed cache.

        Return core and independent AC observations separately. No permission
        or causal device-ACK follows from an observation.
        """
        with self.lock:
            mono = time.monotonic()
            stamp = snapshot.last_success_monotonic
            age = self._mqtt_observation_age(mono, stamp)
            if (not self._command_http_admitted or not self.zendure_local_api_snapshot_valid
                    or self.zendure_local_api_snapshot_stale or not self._command_readback_live_admission_seen
                    or self._command_bound_device != cfg.get("DEVICE_ID")
                    or snapshot.successful_data_config_generation != self._command_http_generation
                    or age is None or age > min(max_age_s, self.zendure_local_api_snapshot_stale_after_s)):
                return None, None
            self._refresh_zendure_command_state_locked(max_age_s=max_age_s, now_monotonic=mono)
            core = {}
            for key in CORE:
                attr, epoch_attr = self._command_property_mapping()[key]
                if self._command_property_owners.get(key) != "Lokale API":
                    return None, None
                obs = self._command_readback_evidence.qualified_selected_receipt(
                    key, "HTTP", getattr(self, attr), getattr(self, epoch_attr), mono, max_age_s)
                if (obs is None or obs.received_monotonic != stamp
                        or obs.generation != snapshot.successful_data_config_generation):
                    return None, None
                core[key] = obs.value
            # Both AC directions must originate from the same admitted GET.
            # Missing/invalid raw properties cannot become observed zero.
            power = {}
            ac_age_limit = min(15.0, float(cfg.get("ZENDURE_POWER_STALE_TIMEOUT_SECONDS", 90)))
            if age > ac_age_limit:
                return core, None
            for prop, (attr, epoch_attr) in self._ac_property_fields().items():
                record = self._ac_raw_observations.get(("Lokale API", prop))
                if (record is None or record[0] is None or record[1] != stamp
                        or record[3] != self.http_soc_context(cfg, self._command_http_generation)
                        or self._selected_power_owners.get(attr) != "Lokale API"
                        or self._power_received_monotonic.get(attr) != stamp
                        or record[0] != getattr(self, attr) or record[2] != getattr(self, epoch_attr)):
                    return core, None
                other = self._ac_raw_observations.get(("MQTT", prop))
                if other is not None and other[0] is not None and other[3][:3] == self._ac_mqtt_context(cfg):
                    other_age = self._mqtt_observation_age(mono, other[1])
                    # Reject meaningful disagreement (including contrary flow),
                    # not harmless quantisation differences. A stale alternative
                    # is not independent current contradiction.
                    if other_age is not None and other_age <= ac_age_limit and (
                            abs(other[0] - record[0]) > tolerance_w
                            or (other[0] >= 20) != (record[0] >= 20)):
                        return core, None
                power[prop] = record[0]
            return core, derive_zendure_power_observation(
                grid_input=power["gridInputPower"], output_home=power["outputHomePower"])

    def qualified_neutral_receipt_group(self, cfg, max_age_s, tolerance_w, *, now_monotonic=None, local_reset=False):
        """Atomic current-state receipt group; not proof of command causality.

        Use exactly the existing selected core and AC evidence. Each group
        must have one coherent source/generation, and both AC directions
        must be freshly observed. No legacy epoch-only input can qualify.
        """
        with self.lock:
            mono = time.monotonic() if now_monotonic is None else now_monotonic
            if (not self._command_readback_live_admission_seen or not self._power_live_admission_seen
                    or not self._command_bound_device or self._command_bound_device != cfg.get("DEVICE_ID")):
                return None
            self._refresh_zendure_command_state_locked(max_age_s=max_age_s, now_monotonic=mono)
            if not (self.zendure_command_state_complete and (self.zendure_command_smart_mode == 1
                    or (local_reset and self.zendure_command_smart_mode == 0))
                    and self.zendure_command_input_limit_w == 0 and self.zendure_command_output_limit_w == 0):
                return None
            receipts, core_context, ac_context = [], [], []
            for key in CORE:
                attr, epoch_attr = self._command_property_mapping()[key]
                source = {"MQTT": "MQTT", "Lokale API": "HTTP"}.get(self._command_property_owners.get(key))
                obs = self._command_readback_evidence.qualified_selected_receipt(
                    key, source, getattr(self, attr), getattr(self, epoch_attr), mono, max_age_s)
                if obs is None:
                    return None
                receipts.append(obs.received_monotonic)
                core_context.append((source, obs.generation))
            if len(set(core_context)) != 1:
                return None
            ac_limit = min(15.0, float(cfg.get("ZENDURE_POWER_STALE_TIMEOUT_SECONDS", 90)))

            def current_ac(source, prop):
                record = self._ac_raw_observations.get((source, prop))
                if record is None or record[0] is None:
                    return None
                limit = ac_limit
                if source == "Lokale API":
                    if (not cfg.get("ZENDURE_LOCAL_API_USE_FOR_TELEMETRY", False)
                            or not self._command_http_admitted or not self.zendure_local_api_snapshot_valid
                            or record[3] != self.http_soc_context(cfg, self._command_http_generation)):
                        return None
                    limit = min(limit, self.zendure_local_api_snapshot_stale_after_s)
                elif source != "MQTT" or record[3][:3] != self._ac_mqtt_context(cfg):
                    return None
                age = self._mqtt_observation_age(mono, record[1])
                return record if age is not None and age <= limit else None

            for prop, (attr, epoch_attr) in self._ac_property_fields().items():
                source = self._selected_power_owners.get(attr)
                record = current_ac(source, prop)
                if (record is None or record[1] != self._power_received_monotonic.get(attr)
                        or record[0] != getattr(self, attr) or record[2] != getattr(self, epoch_attr)
                        or record[0] > tolerance_w):
                    return None
                # Independent fresh non-neutral observation must not be hidden
                # by source preference. A stale alternative is not a conflict.
                alternative = current_ac("Lokale API" if source == "MQTT" else "MQTT", prop)
                if alternative is not None and alternative[0] > tolerance_w:
                    return None
                receipts.append(record[1])
                ac_context.append((source, record[3]))
            if ac_context[0] != ac_context[1]:
                return None
            return ((self._command_bound_device, core_context[0], ac_context[0]), tuple(receipts))

    def qualified_neutral_preparation_evidence(self, cfg, max_age_s, tolerance_w, *, now_monotonic=None):
        """Get neutral receipt group and actual AC mode atomically.

        Reuse the canonical selected evidence path. The result is a current
        observation, not permission to dispatch or proof of queue drain.
        """
        from command_preparation import NeutralPreparationEvidence
        with self.lock:
            group = self.qualified_neutral_receipt_group(
                cfg, max_age_s, tolerance_w, now_monotonic=now_monotonic)
            if group is None:
                return None
            return NeutralPreparationEvidence(
                self._qualified_command_core_value_locked("acMode"), tuple(group[1]),
                group[0][1][0] == "HTTP", group[0][2][0] == "Lokale API", group[0])

    def _invalidate_broker_readback(self, reason):
        if self.command_transport == "HTTP" and self._command_core_source == "Lokale API":
            self._command_readback_evidence.invalidate("MQTT")
        else:
            self.invalidate_zendure_command_state(reason)

    def invalidate_zendure_command_state(self, reason: str = "MQTT reconnect") -> None:
        """Require fresh read-back before incremental dynamic control resumes."""
        with self.lock:
            self._command_readback_evidence.invalidate()
            self.zendure_command_smart_mode_updated_epoch = None
            self.zendure_command_ac_mode_updated_epoch = None
            self.zendure_command_input_limit_updated_epoch = None
            self.zendure_command_output_limit_updated_epoch = None
            self.zendure_command_state_updated_epoch = None
            self.zendure_flash_protection_active = False
            self.zendure_flash_protection_reason = f"{reason}: smartMode muss neu bestätigt werden."
            self.zendure_command_state_complete = False
            if self._command_readback_live_admission_seen:
                self._command_core_qualification = {}
                self._command_core_source = "UNKNOWN"
                self.command_readback_matches_desired = False
                self.command_readback_mismatch_fields = "NOT_EVALUABLE"
            self.zendure_command_state_reason = f"{reason}: vollständiger Command-State muss neu rückgelesen werden."

    @staticmethod
    def _ac_property_fields():
        return {
            "gridInputPower": ("actual_zendure_grid_input_power", "actual_zendure_grid_input_update_epoch"),
            "outputHomePower": ("actual_zendure_discharge_power", "actual_zendure_output_home_update_epoch"),
        }

    @staticmethod
    def _aux_power_property_fields():
        return {
            "packInputPower": ("actual_zendure_charge_power", "actual_zendure_pack_input_update_epoch"),
            "outputPackPower": ("actual_zendure_output_pack_power", "actual_zendure_output_pack_update_epoch"),
            "gridOffPower": ("actual_zendure_grid_off_power", "actual_zendure_grid_off_update_epoch"),
            "solarInputPower": ("actual_zendure_solar_input_power", "actual_zendure_solar_input_update_epoch"),
        }

    @staticmethod
    def _ac_mqtt_context(cfg):
        return (cfg.get("DEVICE_ID"), str(cfg.get("MQTT_BROKER", "")), str(cfg.get("MQTT_PORT", "")))

    def observe_zendure_ac(self, source, observations, cfg, *, update_epoch, received_monotonic, generation):
        return self._observe_zendure_power_properties(source, observations, cfg, update_epoch=update_epoch,
            received_monotonic=received_monotonic, generation=generation, auxiliary=False)

    def observe_zendure_aux_power(self, source, observations, cfg, *, update_epoch, received_monotonic, generation):
        return self._observe_zendure_power_properties(source, observations, cfg, update_epoch=update_epoch,
            received_monotonic=received_monotonic, generation=generation, auxiliary=True)

    def _observe_zendure_power_properties(self, source, observations, cfg, *, update_epoch,
                                           received_monotonic, generation, auxiliary):
        """Admit an actual producer observation; omitted properties are untouched.

        Invalid observations advance only their own raw watermark. Selection is
        separate from admission, and never synthesizes a new receipt. The bridge
        and HTTP worker hold their existing generation fences while calling us.
        """
        with self.lock:
            mono = time.monotonic()
            if self._mqtt_observation_age(mono, received_monotonic) is None:
                return False
            if self._command_bound_device != cfg.get("DEVICE_ID"):
                return False
            if source == "Lokale API":
                if not self._command_http_admitted or generation != self._command_http_generation:
                    return False
                context = self.http_soc_context(cfg, generation)
            elif source == "MQTT":
                context = self._ac_mqtt_context(cfg) + (generation,)
                self._power_live_admission_seen = True
            else:
                return False
            fields = self._aux_power_property_fields() if auxiliary else self._ac_property_fields()
            records = self._aux_power_raw_observations if auxiliary else self._ac_raw_observations
            for prop, raw in observations.items():
                if prop not in fields:
                    continue
                key = (source, prop)
                previous = records.get(key)
                if previous is not None and received_monotonic <= previous[1]:
                    continue
                value = telemetry_int(raw, minimum=0)
                records[key] = (value, received_monotonic, update_epoch, context)
                if value is None:
                    self._invalidate_selected_power_fields_locked(source, {fields[prop][0]})
            return self._reselect_zendure_power_properties(cfg, now_monotonic=mono, auxiliary=auxiliary)

    def reselect_zendure_ac(self, cfg, *, http_eligible=True, now_monotonic=None):
        return self._reselect_zendure_power_properties(cfg, http_eligible=http_eligible,
            now_monotonic=now_monotonic, auxiliary=False)

    def reselect_zendure_aux_power(self, cfg, *, http_eligible=True, now_monotonic=None):
        return self._reselect_zendure_power_properties(cfg, http_eligible=http_eligible,
            now_monotonic=now_monotonic, auxiliary=True)

    def _reselect_zendure_power_properties(self, cfg, *, http_eligible=True, now_monotonic=None, auxiliary):
        """Choose current independent power properties using existing source policy.

        HTTP recovery still requires a complete current pair before promoting an
        unselected HTTP direction; an already selected direction can be updated
        independently. Both directions are separately required for effect proof.
        Auxiliary battery/off-grid/solar properties have no AC-pair authority.
        """
        with self.lock:
            mono = time.monotonic() if now_monotonic is None else now_monotonic
            wall = time.time()
            timeout = float(cfg.get("ZENDURE_POWER_STALE_TIMEOUT_SECONDS", 90))
            self._power_timeout_seconds = timeout
            fallback = bool(cfg.get("ZENDURE_LOCAL_API_TELEMETRY_FALLBACK_ONLY", True))
            fields = self._aux_power_property_fields() if auxiliary else self._ac_property_fields()
            records = self._aux_power_raw_observations if auxiliary else self._ac_raw_observations
            http_context = self.http_soc_context(cfg, self._command_http_generation)
            mqtt_context = self._ac_mqtt_context(cfg)
            http_allowed = bool(http_eligible and cfg.get("ZENDURE_LOCAL_API_USE_FOR_TELEMETRY", False)
                and self._command_http_admitted and self.zendure_local_api_snapshot_valid
                and self._command_bound_device == cfg.get("DEVICE_ID"))
            if auxiliary:
                self._aux_power_http_eligible = http_allowed
            # An observed endpoint/device change may not leave an old cache
            # eligible on a later A -> B -> A callback before the worker runs.
            for key, record in tuple(records.items()):
                source, prop = key
                matches = (record[3] == http_context if source == "Lokale API"
                           else record[3][:3] == mqtt_context)
                if not matches:
                    del records[key]
                    self._invalidate_selected_power_fields_locked(source, {fields[prop][0]})

            def candidate(source, prop):
                record = records.get((source, prop))
                if record is None or record[0] is None:
                    return None
                age = self._mqtt_observation_age(mono, record[1])
                limit = timeout
                if source == "Lokale API":
                    if not http_allowed:
                        return None
                    limit = min(timeout, self.zendure_local_api_snapshot_stale_after_s)
                return record if age is not None and age <= limit else None

            # Preserve legacy ownerless fixture compatibility without promoting
            # epoch-only data to a producer observation.
            legacy_age = self.selected_ac_power_age(now_epoch=wall, now_monotonic=mono)
            if fallback and not self._power_live_admission_seen and legacy_age is not None and legacy_age <= timeout:
                return False
            http_pair = not auxiliary and all(candidate("Lokale API", prop) is not None for prop in fields)
            changed = False
            for prop, (attr, epoch_attr) in fields.items():
                mqtt = candidate("MQTT", prop)
                api = candidate("Lokale API", prop)
                if not auxiliary and api is not None and not http_pair and self._selected_power_owners.get(attr) != "Lokale API":
                    api = None
                if api is not None and (not fallback or mqtt is None):
                    source, record = "Lokale API", api
                elif mqtt is not None:
                    source, record = "MQTT", mqtt
                else:
                    continue
                value, receipt, epoch, _ = record
                if (self._selected_power_owners.get(attr) == source
                        and self._power_received_monotonic.get(attr) == receipt
                        and getattr(self, attr) == value and getattr(self, epoch_attr) == epoch):
                    continue
                setattr(self, attr, value)
                setattr(self, epoch_attr, epoch)
                self._selected_power_owners[attr] = source
                self._power_received_monotonic[attr] = receipt
                self._power_live_admission_seen = True
                changed = True
            if changed:
                if not auxiliary and self._headunit_context_requires_ac_pair and all(
                        self._power_field_current_locked(attr, getattr(self, epoch_attr), 15.0, wall, mono)
                        for attr, epoch_attr in fields.values()):
                    self._headunit_context_requires_ac_pair = False
                # Pick the latest original selected receipt, not the reselection
                # time or max wall clock (wall may have jumped).
                observed = [(self._power_received_monotonic[attr], getattr(self, epoch_attr))
                            for attr, epoch_attr in self._headunit_power_fields()
                            if attr in self._power_received_monotonic and getattr(self, epoch_attr) is not None]
                self.last_zendure_power_update_epoch = max(observed)[1] if observed else None
                self.last_zendure_power_update_time = (datetime.fromtimestamp(self.last_zendure_power_update_epoch).strftime("%H:%M:%S")
                    if self.last_zendure_power_update_epoch is not None else "-")
                self._refresh_zendure_headunit_power_locked(now=wall, now_monotonic=mono)
            return changed

    def zendure_ac_property_observations(self, now_monotonic=None):
        """Additive diagnostic view; no source replay or authority from this read."""
        with self.lock:
            mono = time.monotonic() if now_monotonic is None else now_monotonic
            result = {}
            for prop, (attr, epoch_attr) in self._ac_property_fields().items():
                sources = {}
                for source in ("MQTT", "Lokale API"):
                    record = self._ac_raw_observations.get((source, prop))
                    if record is None:
                        sources[source] = None
                        continue
                    value, receipt, epoch, context = record
                    age = self._mqtt_observation_age(mono, receipt)
                    sources[source] = {"value_w": value, "valid_value": value is not None,
                        "received_monotonic": receipt, "received_epoch": epoch, "age_s": age,
                        "generation": context[-1]}
                receipt = self._power_received_monotonic.get(attr)
                age = self._mqtt_observation_age(mono, receipt)
                result[prop] = {"observations": sources, "selected": {
                    "source": self._selected_power_owners.get(attr),
                    "value_w": getattr(self, attr) if getattr(self, epoch_attr) is not None else None,
                    "received_monotonic": receipt, "received_epoch": getattr(self, epoch_attr),
                    "age_s": age, "current": age is not None and age <= self._power_timeout_seconds}}
            return result

    def zendure_aux_power_property_observations(self, now_monotonic=None):
        """Bounded raw and selected auxiliary evidence, never AC-effect proof."""
        with self.lock:
            mono = time.monotonic() if now_monotonic is None else now_monotonic
            result = {}
            for prop, (attr, epoch_attr) in self._aux_power_property_fields().items():
                sources = {}
                for source in ("MQTT", "Lokale API"):
                    record = self._aux_power_raw_observations.get((source, prop))
                    if record is None:
                        sources[source] = None
                        continue
                    value, receipt, epoch, context = record
                    age = self._mqtt_observation_age(mono, receipt)
                    limit = self._power_timeout_seconds
                    allowed = True
                    if source == "Lokale API":
                        limit = min(limit, self.zendure_local_api_snapshot_stale_after_s)
                        allowed = self._aux_power_http_eligible and self._command_http_admitted and self.zendure_local_api_snapshot_valid
                    sources[source] = {"value_w": value, "valid_value": value is not None,
                        "received_monotonic": receipt, "received_epoch": epoch, "age_s": age,
                        "generation": context[-1], "current": bool(allowed and value is not None
                            and age is not None and age <= limit)}
                source = self._selected_power_owners.get(attr)
                receipt = self._power_received_monotonic.get(attr)
                selected = sources.get(source)
                result[prop] = {"observations": sources, "selected": {
                    "source": source, "value_w": getattr(self, attr) if getattr(self, epoch_attr) is not None else None,
                    "received_monotonic": receipt, "received_epoch": getattr(self, epoch_attr),
                    "age_s": self._mqtt_observation_age(mono, receipt),
                    "current": bool(selected and selected["current"] and selected["received_monotonic"] == receipt)}}
            return result

    def update_zendure_headunit_power(self, source: str, pack_input: Any = None, output_home: Any = None, grid_input: Any = None, output_pack: Any = None, grid_off: Any = None, solar_input: Any = None, update_epoch: Optional[float] = None, *, received_monotonic: Optional[float] = None) -> None:
        """Update and separate Zendure grid, battery and off-grid power flows.

        The compatibility field ``actual_zendure_system_signed_power`` now
        describes only the grid-connected AC port: positive means AC import via
        ``gridInputPower`` and negative means export via ``outputHomePower``.
        Battery charge/discharge (``outputPackPower``/``packInputPower``) and
        ``gridOffPower`` remain orthogonal so an off-grid load cannot masquerade
        as house export or failed grid-side neutralisation.
        """
        with self.lock:
            def to_int(value: Any) -> Optional[int]:
                if value is None:
                    return None
                try:
                    return int(float(value))
                except Exception:
                    return None

            raw_values = (pack_input, output_home, grid_input, output_pack, grid_off, solar_input)
            now = time.time() if update_epoch is None else float(update_epoch)
            now_mono = time.monotonic()
            if received_monotonic is not None:
                self._power_live_admission_seen = True
                if self._mqtt_observation_age(now_mono, received_monotonic) is None:
                    return
                values = [telemetry_int(value, minimum=0) for value in raw_values]
                invalid_fields = set()
                # Never let an older or unrelated invalid sample revoke a newer
                # independent observation. None is omitted; invalid raw MQTT
                # payload is explicit. HTTP handles explicit invalid separately.
                for i, (attr, _) in enumerate(self._headunit_power_fields()):
                    previous = self._power_received_monotonic.get(attr)
                    if previous is not None and self._selected_power_owners.get(attr) == source and received_monotonic < previous:
                        values[i] = None
                        continue
                    if raw_values[i] is not None and values[i] is None:
                        invalid_fields.add(attr)
                if invalid_fields:
                    self._invalidate_selected_power_fields_locked(source, invalid_fields)
            else:
                # Legacy direct callers have no live admission authority.
                values = [to_int(value) for value in raw_values]
            pi, oh, gi, op, go, si = values
            if pi is not None:
                self.actual_zendure_charge_power = pi
                self.actual_zendure_pack_input_update_epoch = now
            if oh is not None:
                self.actual_zendure_discharge_power = oh
                self.actual_zendure_output_home_update_epoch = now
            if gi is not None:
                self.actual_zendure_grid_input_power = gi
                self.actual_zendure_grid_input_update_epoch = now
            if op is not None:
                self.actual_zendure_output_pack_power = op
                self.actual_zendure_output_pack_update_epoch = now
            if go is not None:
                self.actual_zendure_grid_off_power = go
                self.actual_zendure_grid_off_update_epoch = now
            if si is not None:
                self.actual_zendure_solar_input_power = si
                self.actual_zendure_solar_input_update_epoch = now

            for (value_attr, _), value in zip(self._headunit_power_fields(), (pi, oh, gi, op, go, si)):
                if value is not None:
                    self._selected_power_owners[value_attr] = source
                    if received_monotonic is not None:
                        self._power_received_monotonic[value_attr] = received_monotonic
                    else:
                        self._power_received_monotonic.pop(value_attr, None)
            if self._headunit_context_requires_ac_pair and (
                self.actual_zendure_grid_input_update_epoch is not None
                and self.actual_zendure_output_home_update_epoch is not None
                and self._power_field_current_locked("actual_zendure_grid_input_power", self.actual_zendure_grid_input_update_epoch, 15.0, now, now_mono)
                and self._power_field_current_locked("actual_zendure_discharge_power", self.actual_zendure_output_home_update_epoch, 15.0, now, now_mono)
            ):
                self._headunit_context_requires_ac_pair = False
            if any(v is not None for v in (pi, oh, gi, op, go, si)):
                self.last_zendure_power_update_epoch = now
                self.last_zendure_power_update_time = datetime.fromtimestamp(now).strftime("%H:%M:%S")
            self._refresh_zendure_headunit_power_locked(now=now, now_monotonic=now_mono)

    def _power_field_current_locked(self, attr, epoch, timeout, now_epoch, now_monotonic):
        receipt = self._power_received_monotonic.get(attr)
        if epoch is None:
            return False
        if receipt is not None:
            age = self._mqtt_observation_age(now_monotonic, receipt)
        elif self._power_live_admission_seen:
            # Epoch-only compatibility must not become live evidence.
            return False
        else:
            age = self._mqtt_observation_age(now_epoch, epoch)
        return age is not None and age <= timeout

    def power_observation_age(self, *, now_epoch=None, now_monotonic=None):
        """Independent AC evidence age; no wall-clock fallback after live admission."""
        with self.lock:
            if self._power_live_admission_seen:
                return self._mqtt_observation_age(time.monotonic() if now_monotonic is None else now_monotonic,
                                                  self._power_observation_received_monotonic)
            return self._mqtt_observation_age(time.time() if now_epoch is None else now_epoch,
                                              self.zendure_power_observation_updated_epoch)

    def _selected_ac_source_locked(self) -> str:
        """Provenance of the selected AC pair, independent of its current validity."""
        owners = set()
        for attr, epoch_attr in self._ac_property_fields().values():
            owner = self._selected_power_owners.get(attr)
            if (owner not in ("MQTT", "Lokale API")
                    or self._power_received_monotonic.get(attr) is None
                    or getattr(self, epoch_attr) is None):
                return "UNKNOWN"
            owners.add(owner)
        return "MQTT + Lokale API" if len(owners) == 2 else next(iter(owners), "UNKNOWN")

    def _selected_soc_source_locked(self) -> str:
        if (self.battery_soc is not None and self._soc_received_monotonic is not None
                and self._selected_soc_owner in ("MQTT", "Lokale API")):
            return self._selected_soc_owner
        return "UNKNOWN"

    def selected_ac_power_age(self, *, now_epoch=None, now_monotonic=None):
        with self.lock:
            if self._power_live_admission_seen:
                receipts = [self._power_received_monotonic.get(attr) for attr in
                            ("actual_zendure_grid_input_power", "actual_zendure_discharge_power")]
                ages = [self._mqtt_observation_age(time.monotonic() if now_monotonic is None else now_monotonic, r) for r in receipts]
                return max(ages) if all(a is not None for a in ages) else None
            return self._mqtt_observation_age(time.time() if now_epoch is None else now_epoch,
                                              self.last_zendure_power_update_epoch)

    def _refresh_zendure_headunit_power_locked(self, now: Optional[float] = None, now_monotonic: Optional[float] = None) -> None:
        now = time.time() if now is None else float(now)
        now_monotonic = time.monotonic() if now_monotonic is None else now_monotonic
        derived = derive_zendure_actual_power(
            pack_input=self.actual_zendure_charge_power,
            output_home=self.actual_zendure_discharge_power,
            grid_input=self.actual_zendure_grid_input_power,
            output_pack=self.actual_zendure_output_pack_power,
            requested_input_limit=self.last_input_power,
            requested_output_limit=self.last_output_power,
        )
        self.actual_zendure_system_charge_power = derived["charge_power_w"]
        self.actual_zendure_system_discharge_power = derived["discharge_power_w"]
        self.actual_zendure_system_signed_power = derived["signed_power_w"]
        self.zendure_grid_import_power_w = derived["charge_power_w"]
        self.zendure_grid_output_power_w = derived["discharge_power_w"]
        self.zendure_grid_signed_power_w = derived["signed_power_w"]
        self.zendure_battery_charge_power_w = derived["battery_charge_power_w"]
        self.zendure_battery_discharge_power_w = derived["battery_discharge_power_w"]
        self.zendure_battery_signed_power_w = derived["battery_signed_power_w"]
        self.zendure_offgrid_power_w = max(0, int(self.actual_zendure_grid_off_power or 0))

        # Raw Zendure topics do not necessarily arrive in the same MQTT packet.
        # Never let an old non-zero explicit sensor determine the direction of a
        # fresh packInputPower sample.  Fifteen seconds is deliberately shorter
        # than the general power-stale timeout; ambiguous data stays ambiguous
        # instead of being made certain by a stale companion topic.
        evidence_max_age_s = 15.0

        def fresh_value(attr, epoch_attr):
            return getattr(self, attr) if self._power_field_current_locked(
                attr, getattr(self, epoch_attr), evidence_max_age_s, now, now_monotonic) else None

        observation_inputs = {name: fresh_value(attr, epoch_attr) for name, (attr, epoch_attr) in zip(
            ("pack_input", "output_home", "grid_input", "output_pack", "grid_off", "solar_input"),
            self._headunit_power_fields())}
        observation = derive_zendure_power_observation(**observation_inputs)
        source_epochs = [
            epoch for value, epoch in (
                (observation_inputs["pack_input"], self.actual_zendure_pack_input_update_epoch),
                (observation_inputs["output_home"], self.actual_zendure_output_home_update_epoch),
                (observation_inputs["grid_input"], self.actual_zendure_grid_input_update_epoch),
                (observation_inputs["output_pack"], self.actual_zendure_output_pack_update_epoch),
                (observation_inputs["grid_off"], self.actual_zendure_grid_off_update_epoch),
                (observation_inputs["solar_input"], self.actual_zendure_solar_input_update_epoch),
            ) if value is not None and epoch is not None
        ]
        direction = str(observation["direction"])
        # Command-effect direction belongs to the grid-connected AC boundary.
        # Battery/off-grid flows are orthogonal and therefore cannot make a
        # neutral grid command look ineffective.
        if direction == "CHARGE":
            observation_epoch = self.actual_zendure_grid_input_update_epoch
        elif direction == "DISCHARGE":
            observation_epoch = self.actual_zendure_output_home_update_epoch
        elif direction == "CONFLICT":
            epochs = [
                epoch for value, epoch in (
                    (observation_inputs["grid_input"], self.actual_zendure_grid_input_update_epoch),
                    (observation_inputs["output_home"], self.actual_zendure_output_home_update_epoch),
                ) if value is not None and abs(int(value)) >= 20 and epoch is not None
            ]
            observation_epoch = min(epochs) if epochs else None
        else:
            grid_epochs = [
                epoch for value, epoch in (
                    (observation_inputs["grid_input"], self.actual_zendure_grid_input_update_epoch),
                    (observation_inputs["output_home"], self.actual_zendure_output_home_update_epoch),
                ) if value is not None and epoch is not None
            ]
            observation_epoch = max(grid_epochs) if grid_epochs else (max(source_epochs) if source_epochs else None)
        self.zendure_power_observation_direction = direction
        self.zendure_power_observation_confidence = str(observation["confidence"])
        self.zendure_power_observation_signed_w = observation["signed_power_w"]
        self.zendure_power_observation_magnitude_w = int(observation["magnitude_w"] or 0)
        self.zendure_power_observation_reason = str(observation["reason"])
        self.zendure_power_observation_updated_epoch = observation_epoch
        self._power_observation_received_monotonic = None
        if self._power_live_admission_seen:
            # Both AC directions are needed to establish the actual net direction.
            # Use the older receipt (not max wall time or an auxiliary update).
            if observation_inputs["grid_input"] is not None and observation_inputs["output_home"] is not None:
                self._power_observation_received_monotonic = min(
                    self._power_received_monotonic["actual_zendure_grid_input_power"],
                    self._power_received_monotonic["actual_zendure_discharge_power"])
            else:
                self.zendure_power_observation_direction = "UNKNOWN"
                self.zendure_power_observation_confidence = "NONE"
                self.zendure_power_observation_signed_w = None
                self.zendure_power_observation_updated_epoch = None
                self.zendure_power_observation_reason = "AC-Leistung: keine vollständige aktuelle Beobachtung beider Richtungen."
        self.zendure_battery_signed_power_w = int(observation.get("battery_signed_power_w") or 0)
        self.zendure_battery_charge_power_w = int(observation.get("battery_charge_power_w") or 0)
        self.zendure_battery_discharge_power_w = int(observation.get("battery_discharge_power_w") or 0)
        self.zendure_offgrid_power_w = int(observation.get("offgrid_power_w") or 0)
        self.zendure_offgrid_active = bool(observation.get("offgrid_active"))
        self.zendure_power_balance_residual_w = int(observation.get("power_balance_residual_w") or 0)
        if self._headunit_context_requires_ac_pair:
            # Missing directions are not observed zero. Neither a retained
            # auxiliary field nor a surviving one-sided AC sample can prove
            # neutralisation after an identity/source-context invalidation.
            self.zendure_power_observation_direction = "UNKNOWN"
            self.zendure_power_observation_confidence = "NONE"
            self.zendure_power_observation_signed_w = None
            self.zendure_power_observation_updated_epoch = None
            self._power_observation_received_monotonic = None
            self.zendure_power_observation_reason = "AC-Telemetrie nach Kontextwechsel unvollständig."
            self.last_zendure_power_update_epoch = None
            self.last_zendure_power_update_time = "-"
            self.actual_zendure_power_valid = False
            self.actual_zendure_power_age_s = None
            self.actual_zendure_power_validity_reason = "ZENDURE_POWER_MISSING"

    def refresh_zendure_headunit_power(self) -> None:
        """Recalculate Zendure actual power from the latest raw sensors and limits.

        MQTT/API raw sensors can arrive before a later control decision changes
        requested input/output limits. Recalculate once per control cycle so UI,
        graph and CSV do not show a stale sign after mode changes.
        """
        with self.lock:
            self._refresh_zendure_headunit_power_locked()

    def reset_active_limiters(self) -> None:
        with self.lock:
            self.active_limiters = []
            self.last_limit_reason = "none"

    def reset_night_discharge_stop_reason(self) -> None:
        with self.lock:
            if self.night_discharge_stop_reason != "none":
                self.night_discharge_stop_reason = "none"

    def add_limiter(self, limiter: str) -> None:
        with self.lock:
            if limiter not in self.active_limiters:
                self.active_limiters.append(limiter)
            self.last_limit_reason = ", ".join(self.active_limiters) if self.active_limiters else "none"

    def set_control_source_requirements(self, required_sources: List[str]) -> None:
        """Store the data sources required by the selected mode/path."""
        with self.lock:
            ordered: List[str] = []
            for source in required_sources:
                source_name = str(source).strip()
                if source_name and source_name not in ordered:
                    ordered.append(source_name)
            self.control_required_sources = ordered

    def bind_grid_context(self, context: tuple, generation: Optional[int] = None) -> None:
        """Invalidate selected grid observation before a changed context is used."""
        with self.lock:
            changed = (self._grid_config_context is not None and
                       self._grid_config_context != context)
            if changed:
                self._grid_listener_generation = None
            if (generation is not None and self._grid_listener_generation is not None
                    and generation != self._grid_listener_generation):
                changed = True
            self._grid_config_context = context
            if generation is not None:
                self._grid_listener_generation = generation
            if changed:
                self._grid_live_admission_seen = True
                self.grid_power_sample_epoch = None
                self.grid_power_sample_monotonic = None
                self.last_shelly_update_epoch = None
                self.last_shelly_update_time = "-"
                self.grid_power_valid = False
                self.grid_power_used_for_control = False
                self.grid_power_age_seconds = None
                self.grid_power_validity_reason = "GRID_CONTEXT_CHANGED"
                self.power_history.clear()
                self._grid_filter_context = None
                self._grid_filter_last_receipt = None
                self._grid_filter_last_value = None

    def grid_observation_age(self, *, now_epoch=None, now_monotonic=None) -> Optional[float]:
        """Age of original grid receipt; never renew it by reading cached UDP data."""
        with self.lock:
            if self._grid_live_admission_seen:
                return self._mqtt_observation_age(
                    time.monotonic() if now_monotonic is None else now_monotonic,
                    self.grid_power_sample_monotonic)
            return self._mqtt_observation_age(
                time.time() if now_epoch is None else now_epoch,
                self.last_shelly_update_epoch)

    def invalidate_primary_mqtt_observations(self) -> None:
        """Invalidate the selected MQTT context, never a native Modbus sample."""
        with self.lock:
            if self.primary_storage_source_type != "mqtt":
                return
            self._primary_mqtt_receipts.clear()
            self.last_sma_battery_update_epoch = None
            self.last_sma_battery_update_monotonic = None
            self.last_sma_battery_update_time = "-"
            self.primary_storage_last_success_epoch = None
            self.primary_storage_last_success_monotonic = None
            self.primary_storage_data_available = self.evcc_data_available = False
            self.second_battery_data_available = self.second_battery_data_fresh = self.second_battery_data_valid = False
            self.second_battery_data_used_for_control = False
            self.second_battery_data_age_seconds = None
            self.second_battery_validity_reason = "SECOND_BATTERY_MISSING"
            self.primary_storage_source_health = "STARTING"
            self.primary_storage_last_poll_ok = None
            self.sma_battery_soc = self.sma_battery_capacity_kwh = None

    def sync_primary_mqtt_context(self, cfg) -> None:
        with self.lock:
            if self.primary_storage_source_type == "mqtt" and self._primary_mqtt_context is not None:
                if self._primary_mqtt_context != primary_mqtt_context(cfg):
                    self.invalidate_primary_mqtt_observations()
                    self._primary_mqtt_context = primary_mqtt_context(cfg)

    def primary_property_age(self, kind, *, now_epoch=None, now_monotonic=None) -> Optional[float]:
        """Independent MQTT property age; native/legacy snapshots retain their contract."""
        with self.lock:
            if kind not in ("power", "soc", "capacity"):
                raise ValueError("Unknown primary property")
            if self.primary_storage_source_type == "mqtt" and self._primary_mqtt_context is not None:
                receipt = self._primary_mqtt_receipts.get(kind)
                return self._mqtt_observation_age(time.monotonic() if now_monotonic is None else now_monotonic,
                                                  receipt[0] if receipt is not None and receipt[2] else None)
            return self.primary_observation_age(now_epoch=now_epoch, now_monotonic=now_monotonic)

    def primary_property_value(self, kind, timeout, *, now_monotonic=None):
        """Do not let an old optional MQTT property authorize SOC-dependent control."""
        with self.lock:
            value = getattr(self, {"soc": "sma_battery_soc", "capacity": "sma_battery_capacity_kwh"}[kind])
            if self.primary_storage_source_type == "mqtt" and self._primary_mqtt_context is not None:
                age = self.primary_property_age(kind, now_monotonic=now_monotonic)
                if age is None or age > float(timeout):
                    return None
            return value

    def primary_observation_age(self, *, floor=False, now_epoch=None, now_monotonic=None) -> Optional[float]:
        """Original primary receipt age, with independent discharge-floor clock.

        A missing live receipt must not fall back to a wall-clock timestamp.
        The successful producer receipt is also a marker of the live path.
        Epoch-only direct-state callers remain supported.
        """
        with self.lock:
            receipt = (self.primary_storage_current_discharge_floor_last_update_monotonic
                       if floor else self.last_sma_battery_update_monotonic)
            epoch = (self.primary_storage_current_discharge_floor_last_update_epoch
                     if floor else self.last_sma_battery_update_epoch)
            live = receipt is not None or self.primary_storage_last_success_monotonic is not None
            stamp = receipt if live else epoch
            now = ((time.monotonic() if now_monotonic is None else now_monotonic) if live
                   else (time.time() if now_epoch is None else now_epoch))
            try:
                if stamp is None or isinstance(stamp, bool):
                    return None
                age = float(now) - float(stamp)
                return age if math.isfinite(age) and age >= 0 else None
            except (TypeError, ValueError, OverflowError):
                return None

    def _primary_observation_status_locked(self, timeout, now_epoch, now_monotonic, *, floor=False, enabled=True):
        age = self.primary_observation_age(floor=floor, now_epoch=now_epoch, now_monotonic=now_monotonic)
        if floor:
            name = "primary_storage_current_discharge_floor"
            available = bool(enabled and self.primary_storage_current_discharge_floor_soc_percent is not None
                             and (self.primary_storage_current_discharge_floor_last_update_monotonic is not None
                                  or self.primary_storage_current_discharge_floor_last_update_epoch is not None))
            missing = "PRIMARY_DISCHARGE_FLOOR_MISSING" if enabled else "PRIMARY_DISCHARGE_FLOOR_UNSUPPORTED"
            stale = "PRIMARY_DISCHARGE_FLOOR_STALE"
        else:
            name = "second_battery"
            available = bool(enabled and (self.last_sma_battery_update_monotonic is not None
                                          or self.last_sma_battery_update_epoch is not None))
            missing = "SECOND_BATTERY_MISSING" if enabled else "SECOND_BATTERY_DISABLED"
            stale = "SECOND_BATTERY_STALE"
        try:
            valid = bool(available and age is not None and age <= float(timeout))
        except (TypeError, ValueError, OverflowError):
            valid = False
        return DataStatus(name, available, valid, valid,
                          False if floor else self.second_battery_data_used_for_control,
                          int(age) if age is not None and enabled else None,
                          "OK" if valid else stale if available else missing)

    def observation_sample_token(self, kind: str, *, now_monotonic=None) -> Optional[str]:
        """Identify an admitted sample by its original receipt, never wall time.

        Legacy direct-state fixtures retain their epoch token.  For AC the
        older required receipt is conservative: a one-sided update alone
        cannot advance the token while the other direction remains older.
        Tokens are process-local, not persistent event identifiers.
        """
        with self.lock:
            if kind == "grid":
                live, receipt, epoch = (self._grid_live_admission_seen,
                    self.grid_power_sample_monotonic, self.grid_power_sample_epoch)
            elif kind == "soc":
                live, receipt, epoch = (bool(self._selected_soc_owner),
                    self._soc_received_monotonic, self.last_soc_update_epoch)
            elif kind == "primary":
                live, receipt, epoch = (self.primary_storage_last_success_monotonic is not None,
                    self.last_sma_battery_update_monotonic, self.last_sma_battery_update_epoch)
                if live or receipt is not None:
                    if self.primary_observation_age(now_monotonic=now_monotonic) is None:
                        return None
                    return "mono:" + float(receipt).hex()
            elif kind == "ac":
                live, receipt, epoch = (self._power_live_admission_seen,
                    self._power_observation_received_monotonic,
                    self.zendure_power_observation_updated_epoch)
            else:
                raise ValueError("Unknown observation kind")
            if live or receipt is not None:
                now = time.monotonic() if now_monotonic is None else now_monotonic
                if self._mqtt_observation_age(now, receipt) is None:
                    return None
                return "mono:" + float(receipt).hex()
            return str(epoch) if epoch is not None else None

    def soc_observation_age(self, source: str = "selected", *, now_epoch=None, now_monotonic=None) -> Optional[float]:
        """Actual observation age; the live producers always supply monotonic receipts.

        Epoch-only, ownerless state is supported for legacy in-process callers
        and historical offline fixtures, never for an admitted live sample.
        """
        with self.lock:
            if source == "selected":
                receipt, epoch = self._soc_received_monotonic, self.last_soc_update_epoch
                require_receipt = bool(self._selected_soc_owner)
            elif source == "MQTT":
                receipt, epoch = self._mqtt_soc_received_monotonic, self.last_mqtt_soc_update_epoch
                require_receipt = self._selected_soc_owner == "MQTT"
            elif source == "Lokale API":
                receipt, epoch = self._api_soc_received_monotonic, self.last_local_api_update_epoch
                require_receipt = self._selected_soc_owner == "Lokale API"
            else:
                raise ValueError("Unknown SOC source")
            if epoch is None or (require_receipt and receipt is None):
                return None
            if receipt is not None:
                now = time.monotonic() if now_monotonic is None else now_monotonic
                stamp = receipt
            else:
                now = time.time() if now_epoch is None else now_epoch
                stamp = epoch
            try:
                age = float(now) - float(stamp)
                return age if math.isfinite(age) and age >= 0 else None
            except (TypeError, ValueError, OverflowError):
                return None

    @staticmethod
    def http_soc_context(cfg, generation):
        return (cfg.get("DEVICE_ID"), str(cfg.get("ZENDURE_LOCAL_IP", "") or "").strip(),
                str(cfg.get("ZENDURE_LOCAL_API_SOC_PRIORITY", "properties_first") or "properties_first"), generation)

    def observe_http_soc(self, data, cfg, *, update_epoch, received_monotonic, generation):
        """Admit two bounded HTTP SOC observations; missing is not invalid.

        Legacy local_api_* fields describe the latest report, whereas these
        records retain actual property receipts. First-pack fallback is tied
        to the positively observed first pack, never another pack's cache.
        """
        with self.lock:
            if (not self._command_http_admitted or generation != self._command_http_generation
                    or self._command_bound_device != data.device_sn
                    or data.device_sn != cfg.get("DEVICE_ID")
                    or self._mqtt_observation_age(time.monotonic(), received_monotonic) is None):
                return
            context = self.http_soc_context(cfg, generation)
            records = self._http_soc_observations
            for prop, record in tuple(records.items()):
                if record[3] != context:
                    del records[prop]
                    if self._selected_http_soc_property == prop:
                        self._invalidate_selected_soc_locked("Lokale API")
            invalid = set(data.invalid_telemetry_properties)
            values = {}
            if data.electric_level is not None or "electricLevel" in invalid:
                values["electricLevel"] = (data.electric_level, None)
            previous_pack = records.get("packSoc")
            pack_id = data.first_pack_soc_identity
            if data.pack_soc_level is not None or "packSoc" in invalid:
                values["packSoc"] = (data.pack_soc_level if pack_id else None, pack_id)
            elif data.pack_data_present and (not pack_id or previous_pack is not None and previous_pack[4] != pack_id):
                values["packSoc"] = (None, pack_id)
            for prop, (value, identity) in values.items():
                previous = records.get(prop)
                if previous is not None and received_monotonic <= previous[1]:
                    continue
                records[prop] = (value, received_monotonic, update_epoch, context, identity)
                if value is None and self._selected_http_soc_property == prop:
                    self._invalidate_selected_soc_locked("Lokale API")

    def _qualified_protection_soc_locked(self, cfg, now):
        """Use admitted producer receipts, never legacy SOC or configured ID alone."""
        device = cfg.get("DEVICE_ID")
        if (not isinstance(device, str) or not device.strip() or len(device) > 256
                or device.upper().startswith("REPLACE_WITH_")
                or device != self._command_bound_device):
            return None
        source = self._selected_soc_source_locked()
        receipt = self._soc_received_monotonic
        if source == "MQTT":
            record = self._mqtt_soc_observation
            if (not self.mqtt_connected or record is None
                    or record[3][:-1] != self._ac_mqtt_context(cfg)
                    or self._zendure_mqtt_connect_monotonic is None
                    or record[1] < self._zendure_mqtt_connect_monotonic):
                return None
            context = (source, record[3], self._zendure_mqtt_connect_monotonic)
        elif source == "Lokale API":
            record = self._http_soc_observations.get(self._selected_http_soc_property)
            if (cfg.get("ZENDURE_LOCAL_API_USE_FOR_TELEMETRY") is not True
                    or not self._http_soc_eligible or not self._command_http_admitted
                    or not self.zendure_local_api_snapshot_valid or record is None
                    or record[3] != self.http_soc_context(cfg, self._command_http_generation)
                    or record[3] != self._api_soc_context):
                return None
            context = (source, record[3], self._selected_http_soc_property, record[4])
        else:
            return None
        try:
            max_age = min(float(cfg.get("SOC_STALE_TIMEOUT_SECONDS", 90)), float(self._soc_timeout_seconds))
            if source == "Lokale API":
                max_age = min(max_age, float(self.zendure_local_api_snapshot_stale_after_s))
            age = now - receipt
            if (record[0] != self.battery_soc or record[1] != receipt
                    or record[2] != self.last_soc_update_epoch
                    or type(record[0]) not in (int, float) or not 0 <= record[0] <= 100
                    or not math.isfinite(age) or not math.isfinite(max_age)
                    or not 0 <= age <= max_age):
                return None
        except (TypeError, ValueError, OverflowError):
            return None
        return hashlib.sha256(device.encode("utf-8")).hexdigest(), context, receipt, max_age

    def capture_protection_incident_sample(self, cfg, now_monotonic):
        """Capture completed-cycle diagnostic evidence; no I/O or permit."""
        with self.lock:
            self._protection_incident_sample = None
            execution, demand = self.protection_execution_observation, self.protection_demand_observation
            if (execution is None or demand is None or not execution.demand_current
                    or execution.cycle_id != demand.cycle_id or demand.cycle_id != self.loop_counter):
                return
            qualified = self._qualified_protection_soc_locked(cfg, now_monotonic)
            if qualified is None:
                return
            binding, context, receipt, max_age = qualified
            # Only original critical thresholds / latched R may create an incident.
            # Reassessment of unknown historic need is not a new low-SOC observation.
            # A latched emergency episode retains its original R; a later
            # settings edit must not redefine that existing protection goal.
            reserve = next((n.target_reserve_soc for n in (demand.care_episode_need, demand.care_threshold_need)
                            if n is not None and n.level == CareNeedLevel.EMERGENCY
                            and type(n.target_reserve_soc) is int and 0 <= n.target_reserve_soc <= 100), None)
            care = execution.critical_care
            try:
                config_hash = compute_config_control_hash(cfg)
            except (TypeError, ValueError, UnicodeError, OverflowError):
                self._protection_pending_overflow = True  # known evidence could not be retained
                self.protection_incident_persistence = "DEGRADED"
                return
            self._protection_incident_sample = ProtectionIncidentSample(
                binding, context, receipt, execution.observed_epoch, demand.cycle_id,
                float(demand.soc), reserve, reserve is not None and care.attention_required,
                care.status, care.reason, max_age, config_hash)
            sample = self._protection_incident_sample
            if sample.unfulfilled_critical:
                key = (sample.device_binding, sample.reserve_soc)
                if key not in self._protection_pending_incidents:
                    if len(self._protection_pending_incidents) < 128:
                        self._protection_pending_incidents[key] = sample
                    else:
                        self._protection_pending_overflow = True
                        self.protection_incident_persistence = "DEGRADED"

    def read_protection_incident_sample(self, cfg):
        """Journal-only current evidence. No private identity enters public status."""
        with self.lock:
            sample = self._protection_incident_sample
            if sample is None or not 0 <= self.loop_counter - sample.cycle_id <= 1:
                return None
            qualified = self._qualified_protection_soc_locked(cfg, time.monotonic())
            if qualified is None or qualified[:3] != (sample.device_binding, sample.source_context, sample.receipt_monotonic):
                return None
            if self.battery_soc != sample.soc:
                return None
            return sample

    def pending_protection_incident_entries(self, limit=8):
        """Historical entry evidence survives loss of current telemetry in this process."""
        with self.lock:
            return tuple(list(self._protection_pending_incidents.values())[:max(1, min(128, limit))])

    def acknowledge_protection_incident_entry(self, sample):
        with self.lock:
            key = (sample.device_binding, sample.reserve_soc)
            if self._protection_pending_incidents.get(key) is sample:
                self._protection_pending_incidents.pop(key)

    def set_protection_history_gap(self, possible_gap):
        with self.lock:
            self.protection_history_gap = bool(self.protection_history_gap is True or possible_gap)
            if self.protection_history_gap:
                self.protection_incident_persistence = "DEGRADED"

    def set_protection_incident_persistence(self, disposition):
        with self.lock:
            self.protection_incident_persistence = ("DEGRADED" if self._protection_pending_overflow
                or self.protection_history_gap is True else disposition)

    def zendure_soc_property_observations(self, now_monotonic=None):
        """Additive, identity-redacted diagnostic view of independently timed SOC."""
        with self.lock:
            mono = time.monotonic() if now_monotonic is None else now_monotonic
            limit = min(self._soc_timeout_seconds, self.zendure_local_api_snapshot_stale_after_s)
            http = {}
            for prop, record in self._http_soc_observations.items():
                age = self._mqtt_observation_age(mono, record[1])
                http[prop] = {"value": record[0], "age_s": age, "generation": record[3][-1],
                    "current": bool(record[0] is not None and age is not None and age <= limit
                        and self._http_soc_eligible and self._command_http_admitted
                        and self.zendure_local_api_snapshot_valid and record[3] == self._api_soc_context)}
            mqtt_record = self._mqtt_soc_observation
            mqtt_age = (self._mqtt_observation_age(mono, mqtt_record[1]) if mqtt_record is not None
                        else self.soc_observation_age("MQTT", now_monotonic=mono))
            selected_age = self.soc_observation_age(now_monotonic=mono)
            return {"http": http, "mqtt": {"value": self.mqtt_battery_soc, "age_s": mqtt_age,
                    "received_epoch": mqtt_record[2] if mqtt_record is not None else None,
                    "generation": mqtt_record[3][-1] if mqtt_record is not None else None,
                    "valid_value": bool(mqtt_record is not None and mqtt_record[0] is not None),
                    "current": bool(self.mqtt_battery_soc is not None and mqtt_age is not None
                        and mqtt_age <= self._soc_timeout_seconds and self._mqtt_soc_received_monotonic is not None)},
                "selected": {"source": self._selected_soc_owner or None,
                    "property": self._selected_http_soc_property or ("electricLevel" if self._selected_soc_owner == "MQTT" else None),
                    "value": self.battery_soc, "age_s": selected_age,
                    "current": bool(self.battery_soc is not None and selected_age is not None
                        and selected_age <= self._soc_timeout_seconds)}}

    def reselect_zendure_soc(self, cfg, *, http_eligible=True, now_epoch=None, now_monotonic=None) -> bool:
        """Select independently admitted source observations without replaying them.

        Actual live observations need their original receipt and admitted
        identity/context. The historical ownerless MQTT fixture can prevent
        fallback (legacy compatibility), but cannot manufacture a live sample.
        """
        with self.lock:
            mono = time.monotonic() if now_monotonic is None else now_monotonic
            epoch = time.time() if now_epoch is None else now_epoch
            timeout = float(cfg.get("SOC_STALE_TIMEOUT_SECONDS", 90))
            self._soc_timeout_seconds = timeout
            fallback_only = bool(cfg.get("ZENDURE_LOCAL_API_TELEMETRY_FALLBACK_ONLY", True))
            mqtt_record = self._mqtt_soc_observation
            if mqtt_record is not None and mqtt_record[3][:3] != self._ac_mqtt_context(cfg):
                # Controller-observed endpoint/device changes invalidate the
                # old raw candidate even before a new MQTT callback arrives.
                self._mqtt_soc_observation = None
                self.invalidate_mqtt_soc_observation()
            mqtt_age = self.soc_observation_age("MQTT", now_epoch=epoch, now_monotonic=mono)
            mqtt_current = (self.mqtt_battery_soc is not None and mqtt_age is not None and mqtt_age <= timeout)
            context = self.http_soc_context(cfg, self._command_http_generation)
            for prop, record in tuple(self._http_soc_observations.items()):
                if record[3] != context:
                    del self._http_soc_observations[prop]
                    if self._selected_http_soc_property == prop:
                        self._invalidate_selected_soc_locked("Lokale API")
            api_allowed = bool(http_eligible and cfg.get("ZENDURE_LOCAL_API_USE_FOR_TELEMETRY", False)
                and self._command_http_admitted and self.zendure_local_api_snapshot_valid
                and self._command_bound_device == cfg.get("DEVICE_ID")
                and self._api_soc_context == context)
            self._http_soc_eligible = api_allowed
            api_prop, api_record = "", None
            order = ("packSoc", "electricLevel") if context[2] == "pack_first" else ("electricLevel", "packSoc")
            if api_allowed:
                for prop in order:
                    record = self._http_soc_observations.get(prop)
                    age = self._mqtt_observation_age(mono, record[1]) if record else None
                    if record and record[0] is not None and age is not None and age <= min(timeout, self.zendure_local_api_snapshot_stale_after_s):
                        api_prop, api_record = prop, record
                        break
            if api_record is not None and (not fallback_only or not mqtt_current):
                source, value, stamp, wall = ("Lokale API", *api_record[:3])
            elif mqtt_current and self._mqtt_soc_received_monotonic is not None:
                source, value, stamp, wall = ("MQTT", self.mqtt_battery_soc,
                    self._mqtt_soc_received_monotonic, self.last_mqtt_soc_update_epoch)
                api_prop = ""
            else:
                return False
            if (self._selected_soc_owner == source and self._soc_received_monotonic == stamp
                    and self.battery_soc == value and self.last_soc_update_epoch == wall
                    and self._selected_http_soc_property == api_prop):
                self.zendure_local_api_fallback_active = source == "Lokale API" and fallback_only
                return False
            self._selected_http_soc_property = api_prop
            self.battery_soc = value
            self._selected_soc_owner = source
            self._soc_received_monotonic = stamp
            self.last_soc_update_epoch = wall
            self.last_soc_update_time = datetime.fromtimestamp(wall).strftime("%H:%M:%S")
            self.zendure_telemetry_source = source
            self.zendure_local_api_fallback_active = source == "Lokale API" and fallback_only
            return True

    def _soc_status_locked(self, timeout, now_epoch, now_monotonic):
        age = self.soc_observation_age(now_epoch=now_epoch, now_monotonic=now_monotonic)
        available = self.battery_soc is not None and self.last_soc_update_epoch is not None
        try:
            valid = bool(available and age is not None and age <= float(timeout))
        except (ValueError, TypeError, OverflowError):
            valid = False
        return DataStatus("soc", available, valid, valid, self.soc_used_for_control,
                          int(age) if age is not None else None,
                          "OK" if valid else "SOC_STALE" if available else "SOC_MISSING")

    def _refresh_admitted_soc_status_locked(self, now_epoch, now_monotonic):
        # Only refresh live producer-owned state here. Legacy offline callers
        # may supply their own validity flags; the normal control cycle still
        # evaluates those through update_data_validity_model.
        if not self._selected_soc_owner:
            return
        status = self._soc_status_locked(self._soc_timeout_seconds, now_epoch, now_monotonic)
        self.soc_available = status.available
        self.soc_fresh = status.fresh
        self.soc_valid = status.valid
        self.soc_age_seconds = status.age_s
        self.soc_validity_reason = status.reason

    def _admitted_power_status_locked(self, now_epoch, now_monotonic):
        age = self.selected_ac_power_age(now_epoch=now_epoch, now_monotonic=now_monotonic)
        available = all(attr in self._power_received_monotonic for attr in
                        ("actual_zendure_grid_input_power", "actual_zendure_discharge_power"))
        try:
            valid = bool(available and age is not None and age <= float(self._power_timeout_seconds))
        except (TypeError, ValueError, OverflowError):
            valid = False
        return DataStatus("zendure_power", available, valid, valid, False,
                          int(age) if age is not None else None,
                          "OK" if valid else "ZENDURE_POWER_STALE" if available else "ZENDURE_POWER_MISSING")

    def _refresh_admitted_power_status_locked(self, now_epoch, now_monotonic):
        if not self._power_live_admission_seen:
            return
        self._refresh_zendure_headunit_power_locked(now=now_epoch, now_monotonic=now_monotonic)
        status = self._admitted_power_status_locked(now_epoch, now_monotonic)
        self.actual_zendure_power_valid = status.valid
        self.actual_zendure_power_age_s = status.age_s
        self.actual_zendure_power_validity_reason = status.reason

    def update_data_validity_model(self, cfg: Dict[str, Any]) -> None:
        """Refresh per-cycle freshness/validity fields for external data.

        This is intentionally diagnostic/contract logic: existing mode handlers
        still decide whether to Safe-State, hold, charge or discharge. The model
        makes those decisions auditable for UI, graph, CSV and tests.
        """
        now_epoch = time.time()
        with self.lock:
            self.sync_primary_mqtt_context(cfg)
            self._refresh_pack_temperatures_locked(now_epoch)
            grid_timeout = cfg.get("SMA_ENERGY_METER_STALE_TIMEOUT_SECONDS", cfg.get("SHELLY_STALE_TIMEOUT_SECONDS", 15)) if str(cfg.get("GRID_METER_SOURCE", "shelly_http")) == "sma_energy_meter_udp" else cfg.get("SHELLY_STALE_TIMEOUT_SECONDS", 15)
            grid_age = self.grid_observation_age(now_epoch=now_epoch)
            grid_available = self.last_shelly_update_epoch is not None
            grid_current = bool(grid_available and grid_age is not None and grid_age <= float(grid_timeout or 15))
            grid_numeric = all(
                isinstance(value, (int, float)) and grid_power_or_none(value) is not None
                for value in (self.raw_grid_power, self.grid_power))
            grid_valid = grid_current and grid_numeric
            if not grid_valid:
                self.grid_power_used_for_control = False
            grid_status = DataStatus("grid", grid_available, grid_current, grid_valid,
                                     self.grid_power_used_for_control,
                                     int(grid_age) if grid_age is not None else None,
                                     "OK" if grid_valid else "GRID_INVALID_NUMERIC" if grid_current
                                     else "GRID_STALE" if grid_available else "GRID_MISSING")
            self._soc_timeout_seconds = cfg.get("SOC_STALE_TIMEOUT_SECONDS", 90)
            soc_status = self._soc_status_locked(self._soc_timeout_seconds, now_epoch, time.monotonic())
            mqtt_status = boolean_status(
                "mqtt_command_path",
                self.mqtt_connected and not self.mqtt_local_transport_unavailable,
                used_for_control=self.mqtt_command_path_used_for_control,
                false_reason=("MQTT_LOCAL_TRANSPORT_UNAVAILABLE"
                    if self.mqtt_connected and self.mqtt_local_transport_unavailable else "MQTT_DISCONNECTED"),
            )
            integration_enabled = bool(cfg.get(
                "SECOND_BATTERY_INTEGRATION_ENABLED",
                cfg.get("CROSS_CHARGE_ENABLED", cfg.get("EVCC_ENABLED", False)),
            ))
            second_status = self._primary_observation_status_locked(
                cfg.get("SECOND_BATTERY_STALE_TIMEOUT_SECONDS", cfg.get("EVCC_STALE_TIMEOUT_SECONDS", 30)),
                now_epoch, time.monotonic(), enabled=integration_enabled)
            self._power_timeout_seconds = cfg.get("ZENDURE_POWER_STALE_TIMEOUT_SECONDS", 90)
            if self._power_live_admission_seen:
                power_now_monotonic = time.monotonic()
                self._refresh_zendure_headunit_power_locked(now=now_epoch, now_monotonic=power_now_monotonic)
                zendure_power_status = self._admitted_power_status_locked(now_epoch, power_now_monotonic)
            else:
                zendure_power_status = timestamp_status(
                    "zendure_power",
                    self.last_zendure_power_update_epoch,
                    cfg.get("ZENDURE_POWER_STALE_TIMEOUT_SECONDS", 90),
                    has_value=self.last_zendure_power_update_epoch is not None,
                    used_for_control=False,
                    now_epoch=now_epoch,
                    missing_reason="ZENDURE_POWER_MISSING",
                    stale_reason="ZENDURE_POWER_STALE",
                )

            self.grid_power_available = grid_status.available
            self.grid_power_fresh = grid_status.fresh
            self.grid_power_valid = grid_status.valid
            self.grid_power_age_seconds = grid_status.age_s
            self.grid_power_validity_reason = grid_status.reason

            self.soc_available = soc_status.available
            self.soc_fresh = soc_status.fresh
            self.soc_valid = soc_status.valid
            self.soc_age_seconds = soc_status.age_s
            self.soc_validity_reason = soc_status.reason

            self.mqtt_command_path_available = mqtt_status.available
            self.mqtt_command_path_fresh = mqtt_status.fresh
            self.mqtt_command_path_valid = mqtt_status.valid
            self.mqtt_command_path_age_seconds = mqtt_status.age_s
            self.mqtt_command_path_validity_reason = mqtt_status.reason

            self.second_battery_data_available = second_status.available
            self.second_battery_data_fresh = second_status.fresh
            self.second_battery_data_valid = second_status.valid
            self.second_battery_data_age_seconds = second_status.age_s
            self.second_battery_validity_reason = second_status.reason

            floor_supported = bool(
                self.primary_storage_current_discharge_floor_supported
                and self.primary_storage_source_profile == "modbus_template"
            )
            floor_timeout = float(cfg.get("SECOND_BATTERY_STALE_TIMEOUT_SECONDS", cfg.get("EVCC_STALE_TIMEOUT_SECONDS", 30)) or 30)
            floor_status = self._primary_observation_status_locked(
                floor_timeout, now_epoch, time.monotonic(), floor=True, enabled=floor_supported)
            floor_value = self.primary_storage_current_discharge_floor_soc_percent
            floor_range_ok = bool(floor_value is not None and 0.0 <= float(floor_value) < 100.0)
            self.primary_storage_current_discharge_floor_age_seconds = floor_status.age_s
            self.primary_storage_current_discharge_floor_fresh = bool(floor_supported and floor_status.fresh)
            self.primary_storage_current_discharge_floor_valid = bool(floor_supported and floor_status.valid and floor_range_ok)
            usable_soc = primary_usable_soc_percent(self.sma_battery_soc, floor_value)
            self.primary_storage_usable_soc_valid = bool(
                self.primary_storage_current_discharge_floor_valid
                and second_status.valid
                and usable_soc is not None
            )
            self.primary_storage_usable_soc_percent = usable_soc if self.primary_storage_usable_soc_valid else None
            if integration_enabled:
                if not second_status.available:
                    self.primary_storage_source_health = "STARTING"
                elif not second_status.fresh:
                    self.primary_storage_source_health = "STALE"
                elif self.primary_storage_last_poll_ok is False:
                    self.primary_storage_source_health = "DEGRADED"
                else:
                    self.primary_storage_source_health = "OK"
            self.actual_zendure_power_valid = zendure_power_status.valid
            self.actual_zendure_power_age_s = zendure_power_status.age_s
            self.actual_zendure_power_validity_reason = zendure_power_status.reason

            source_status = {
                "grid": grid_status,
                "soc": soc_status,
                "mqtt_command_path": mqtt_status,
                "second_battery": second_status,
            }
            self.control_missing_required_sources = [
                source for source in self.control_required_sources
                if source_status.get(source) is not None and not source_status[source].valid
            ]
            self.control_data_quality = "ok" if not self.control_missing_required_sources else "missing_required_data"

        self.update_zendure_mqtt_status(cfg)

    def update_power_history(self, value: float, samples: int, *,
                             source: Optional[str] = None,
                             device_key: str = "",
                             received_monotonic: Optional[float] = None) -> float:
        """Weight each admitted SMA snapshot once, not once per control read.

        Shelly reads are independent HTTP transactions. The legacy direct-call
        path keeps its append semantics. Context changes must not blend samples
        from different grid sources or selected SMA devices.
        """
        value = parse_grid_power(value)
        with self.lock:
            if samples <= 0:
                raise ValueError("MOVING_AVERAGE_SAMPLES must be positive")
            context = (source, device_key) if source is not None else None
            is_sma = source == "sma_energy_meter_udp"
            same_context = context == self._grid_filter_context
            duplicate = False
            if is_sma:
                if self._mqtt_observation_age(time.monotonic(), received_monotonic) is None:
                    raise ValueError("SMA-Netzfilter: ungültige monotone Empfangszeit")
                if same_context and self._grid_filter_last_receipt is not None:
                    if received_monotonic < self._grid_filter_last_receipt:
                        raise ValueError("SMA-Netzfilter: überholte Beobachtung")
                    duplicate = received_monotonic == self._grid_filter_last_receipt
                    if duplicate and value != self._grid_filter_last_value:
                        raise ValueError("SMA-Netzfilter: widersprüchliche Beobachtung")
            # Validate the prospective mean before committing any change. An
            # overflow or invalid candidate must not poison the existing window.
            candidate = deque(self.power_history if same_context else (), maxlen=samples)
            append = not duplicate or not candidate
            if append:
                candidate.append(value)
            smoothed = parse_grid_power(sum(candidate) / len(candidate))
            self.power_history = candidate
            if not same_context:
                self._grid_filter_last_receipt = None
                self._grid_filter_last_value = None
                self._grid_filter_context = context
            if is_sma and append:
                self._grid_filter_last_receipt = received_monotonic
                self._grid_filter_last_value = value
            return smoothed

    def ensure_graph_limit(self, limit: int) -> None:
        with self.lock:
            if self.graph_history.maxlen != limit:
                self.graph_history = deque(self.graph_history, maxlen=limit)

    def _local_api_snapshot_diagnostic_locked(self, now_monotonic: float):
        """Qualify the last admitted report at this observation instant.

        Read-only projection: the controller owns admission, reselection and
        its latched stale flag. Reading status or history must not renew or
        resurrect an expired report. Compare before display rounding.
        """
        age = self._mqtt_observation_age(now_monotonic, self.zendure_local_api_last_success_monotonic)
        limit = self.zendure_local_api_snapshot_stale_after_s
        current = (self.zendure_local_api_snapshot_valid
                   and not self.zendure_local_api_snapshot_stale
                   and age is not None and math.isfinite(limit) and 0 <= age <= limit)
        return (round(age, 3) if age is not None else None, not current)

    def capture_command_dispatch(self, record: BatchDispatchRecord) -> None:
        """Keep exact immutable receipt records until the next sample."""
        with self.lock:
            if len(self._command_dispatch_since_sample) >= 32:
                self._command_dispatch_sample_overflow = True
            else:
                self._command_dispatch_since_sample.append(record)

    def record_command_issued_observation(self, observation: dict) -> None:
        """Preserve event transitions before a later dispatch replaces status.

        Observation only; flat scalar evidence, not a command/recovery queue.
        """
        with self.lock:
            if observation == self.command_issued_http_observation:
                return
            self.command_issued_http_observation = dict(observation)
            if len(self._command_issued_observations_since_sample) >= 32:
                self._command_issued_observation_overflow = True
            else:
                self._command_issued_observations_since_sample.append(dict(observation))

    def _command_dispatch_sample_locked(self, accepted_count: int) -> Dict[str, Any]:
        records = tuple(self._command_dispatch_since_sample)
        overflow = self._command_dispatch_sample_overflow
        accepted = sum(len(rec.accepted_fields) for rec in records)
        attempted = [rec for rec in records if any(r.attempted for r in rec.receipts)]
        issued = None
        if overflow:
            disposition = "TRUNCATED"
        elif accepted != accepted_count:
            disposition = "UNBOUND_LOCAL_COUNT"
        elif any(r.failed for rec in records for r in rec.receipts):
            disposition = "LOCAL_FAILURE_OR_UNKNOWN"
        elif len(attempted) > 1:
            disposition = "MULTIPLE_OPERATIONS"
        elif not attempted:
            disposition = "SUPPRESSED" if records else "NO_OPERATION"
        else:
            issued = attempted[0].signed_issued_w
            disposition = "LOCAL_POWER_ACCEPTED" if issued is not None else "NO_UNAMBIGUOUS_POWER_OPERATION"
        return {
            "command_dispatch_session_id": self._command_dispatch_session_id,
            "command_dispatch_truth": disposition,
            "command_dispatch_records": [rec.as_dict() for rec in records],
            "command_issued_observations": [dict(o) for o in self._command_issued_observations_since_sample],
            "command_issued_observation_overflow": self._command_issued_observation_overflow,
            "command_sent_w": issued,
            # Local acceptance is never current physical effectiveness. The
            # event-bound observation is exposed separately, not carried as W.
            "command_effective_w": None,
            "command_issued_http_observation": (dict(self.command_issued_http_observation)
                if self.command_issued_http_observation is not None else None),
        }

    def record_graph_point(self, graph_limit: int) -> None:
        with self.lock:
            self.ensure_graph_limit(graph_limit)
            now_dt = datetime.now()
            now_epoch = time.time()
            now_monotonic_ns = time.monotonic_ns()
            api_success_age, api_snapshot_stale = self._local_api_snapshot_diagnostic_locked(now_monotonic_ns / 1e9)
            self._refresh_pack_temperatures_locked(now_epoch, now_monotonic=now_monotonic_ns / 1e9)
            self._refresh_admitted_soc_status_locked(now_epoch, now_monotonic_ns / 1e9)
            self._refresh_admitted_power_status_locked(now_epoch, now_monotonic_ns / 1e9)
            if self._command_readback_live_admission_seen:
                self._refresh_zendure_command_state_locked(now_epoch, self._command_readback_max_age_s, now_monotonic=now_monotonic_ns / 1e9)
            if self.last_record_epoch is None:
                dt_s = 0.0
            else:
                dt_s = max(0.0, now_epoch - self.last_record_epoch)
            self.last_record_epoch = now_epoch
            active_limiters = list(self.active_limiters)
            target_signed = signed_zendure_target_w(self.last_input_power, self.last_output_power)
            self.zendure_target_signed_power = target_signed
            mqtt_commands_in_cycle = max(0, int(self.mqtt_commands_sent) - int(self.last_record_mqtt_commands_sent))
            self.last_record_mqtt_commands_sent = int(self.mqtt_commands_sent)

            def signed_stage(value: Any) -> int:
                try:
                    magnitude = int(float(value or 0))
                except Exception:
                    magnitude = 0
                if self.last_output_power > 0 and self.last_input_power <= 0:
                    return -abs(magnitude)
                return abs(magnitude) if self.last_input_power > 0 else magnitude

            scenario_valid = bool(self.grid_power_valid and self.actual_zendure_power_valid)
            scenario_without_zendure = round(float(self.grid_power) - float(self.actual_zendure_system_signed_power), 1)
            scenario_reason = "OK" if scenario_valid else "GRID_OR_ZENDURE_ACTUAL_INVALID"
            target_error = target_signed - int(self.actual_zendure_system_signed_power or 0)
            command_sent = mqtt_commands_in_cycle > 0
            command_required = bool(self.mqtt_command_path_used_for_control)
            # Publish activity and physical effect are independent dimensions.
            # A cycle without a new publish must not erase an open mismatch, and
            # a resync cycle must not replace MISMATCH/RECOVERY_VERIFYING with
            # "no_command" or "not_evaluable".
            effect_category = str(self.command_effect_category or "")
            effect_reason = str(self.command_effect_reason or "")
            if not effect_category:
                if command_sent:
                    effect_category = "COMMAND_PENDING"
                    effect_reason = "Kommando gesendet; physische Wirkung wird über Folgezyklen bewertet."
                elif command_required:
                    effect_category = "COMMAND_IDLE"
                    effect_reason = self.last_mqtt_command_skipped or "Kein neues MQTT-Kommando erforderlich; bestehender Sollzustand bleibt aktiv."
                else:
                    effect_category = "COMMAND_IDLE"
                    effect_reason = "Kein aktiver Command-Effect-Watch."
            if self.command_uncertain_mqtt_active and effect_category not in {
                "COMMAND_MISMATCH_CONFIRMED",
                "COMMAND_NEUTRALIZATION_MISMATCH",
                "COMMAND_RECOVERY_VERIFYING",
            }:
                effect_category = "COMMAND_TELEMETRY_UNCERTAIN"
                effect_reason = self.command_uncertain_mqtt_reason or "Aktiver Sollwert wurde bei unsicherem Zendure-MQTT-Zustand gesendet."
            if self.command_not_effective_active and effect_category not in {
                "COMMAND_RECOVERY_VERIFYING",
                "COMMAND_NEUTRALIZATION_MISMATCH",
            }:
                effect_category = "COMMAND_MISMATCH_CONFIRMED"
                effect_reason = self.command_not_effective_reason or "Aktiver Sollwert zeigt keine erkennbare Gerätewirkung."

            if self.has_unresolved_write:
                effect_category = "COMMAND_WRITE_UNRESOLVED"
                effect_reason = "Ausstehendes Gerätekommando nicht sicher geklärt; aktive Steuerung nicht verfügbar."

            effect_valid = effect_category in {
                "COMMAND_TARGET_TRACKING_EFFECTIVE",
                "COMMAND_NEUTRALIZATION_CONFIRMED",
            }

            unit = {
                "unit_id": "primary",
                "target_w": target_signed,
                "actual_power_w": self.actual_zendure_system_signed_power,
                "soc_percent": self.battery_soc,
                "freshness": self.zendure_mqtt_overall_status,
                "command_path_valid": self.mqtt_command_path_valid,
            }

            # History receives only relative temperature ages, never process-local clocks.
            temperature_details = []
            for entry in self.zendure_battery_details.values():
                item = dict(entry)
                receipt = self._pack_temperature_received_monotonic.get(entry["pack_sn"], {}).get(entry.get("temperature_source"))
                age = self._mqtt_observation_age(now_monotonic_ns / 1e9, receipt)
                item["temperature_age_s"] = age
                item["temperature_valid"] = entry.get("temperature_c") is not None and age is not None and age <= 120
                temperature_details.append(item)

            row = {
                # Schema / Zeitbasis
                "controller_version": APP_VERSION,
                "date": now_dt.strftime("%Y-%m-%d"),
                "timestamp": now_dt.strftime("%H:%M:%S"),
                "datetime_local": now_dt.strftime("%Y-%m-%d %H:%M:%S"),
                "epoch": round(now_epoch, 3),
                "dt_s": round(dt_s, 3),
                "measurement_profile": "standard",
                "controller_version_label": f"V{APP_VERSION}",
                "cycle_id": self.loop_counter,
                "epoch_s": round(now_epoch, 3),
                "measurement_monotonic_ns": now_monotonic_ns,

                # Messwerte / signierte Hauptwerte
                "raw_grid_power_w": round(self.raw_grid_power, 1),
                "raw_grid_power_meaning": power_flow_meaning(self.raw_grid_power, "Netzbezug", "Einspeisung"),
                "grid_power_w": round(self.grid_power, 1),
                "grid_power_meaning": power_flow_meaning(self.grid_power, "Netzbezug", "Einspeisung"),
                "grid_power_available": self.grid_power_available,
                "grid_power_fresh": self.grid_power_fresh,
                "grid_power_valid": self.grid_power_valid,
                "grid_power_used_for_control": self.grid_power_used_for_control,
                "grid_power_age_s": self.grid_power_age_seconds,
                "grid_power_validity_reason": self.grid_power_validity_reason,
                "raw_grid_source": self.raw_grid_source,
                "raw_grid_age_s": self.grid_power_age_seconds,
                "raw_zendure_soc_percent": self.battery_soc,
                "raw_zendure_soc_source": self._selected_soc_source_locked(),
                "raw_zendure_ac_source": self._selected_ac_source_locked(),
                "raw_zendure_soc_age_s": self.soc_age_seconds,
                "raw_zendure_battery_temperature_c": self.current_battery_temperature_c,
                "raw_second_battery_power_w": round(self.sma_battery_power, 1),
                "raw_second_battery_soc_percent": self.sma_battery_soc,
                "raw_second_battery_capacity_kwh": self.sma_battery_capacity_kwh,
                "primary_discharge_floor_supported": self.primary_storage_current_discharge_floor_supported,
                "primary_discharge_floor_soc_percent": self.primary_storage_current_discharge_floor_soc_percent,
                "primary_discharge_floor_valid": self.primary_storage_current_discharge_floor_valid,
                "primary_discharge_floor_fresh": self.primary_storage_current_discharge_floor_fresh,
                "primary_discharge_floor_age_s": self.primary_storage_current_discharge_floor_age_seconds,
                "primary_discharge_floor_source": self.primary_storage_current_discharge_floor_source,
                "primary_usable_soc_percent": self.primary_storage_usable_soc_percent,
                "primary_usable_soc_valid": self.primary_storage_usable_soc_valid,
                "raw_second_battery_source": (
                    "SMA" if self.primary_storage_source_profile == "modbus_template" and self.primary_storage_data_available
                    else ("EVCC/SMA" if (self.primary_storage_data_available or self.evcc_data_available) else "none")
                ),
                "raw_second_battery_age_s": self.second_battery_data_age_seconds,
                "norm_grid_power_w": round(self.grid_power, 1),
                "norm_grid_power_smoothed_w": round(self.grid_power, 1),
                "norm_zendure_soc_percent": self.battery_soc,
                "norm_zendure_actual_power_w": self.actual_zendure_system_signed_power,
                "norm_zendure_actual_charge_power_w": self.actual_zendure_system_charge_power,
                "norm_zendure_actual_discharge_power_w": self.actual_zendure_system_discharge_power,
                "norm_second_battery_power_w": round(self.sma_battery_display_power, 1),
                "norm_second_battery_discharge_power_w": round(self.sma_battery_discharge_power, 1),
                "norm_effective_export_power_w": self.effective_export_power,
                "input_grid_power_used_w": round(self.grid_power, 1) if self.grid_power_used_for_control else "",
                "input_grid_power_used_for_control": self.grid_power_used_for_control,
                "input_soc_used_percent": self.battery_soc if self.soc_used_for_control else "",
                "input_soc_used_for_control": self.soc_used_for_control,
                "input_effective_export_used_w": self.effective_export_power if self.effective_export_power_used_for_control else "",
                "input_effective_export_used_for_control": self.effective_export_power_used_for_control,
                "input_second_battery_power_used_w": round(self.sma_battery_display_power, 1) if self.second_battery_data_used_for_control else "",
                "input_second_battery_used_for_control": self.second_battery_data_used_for_control,
                "input_mqtt_command_path_used_for_control": self.mqtt_command_path_used_for_control,
                "zendure_target_power_w": target_signed,
                "zendure_actual_power_w": self.actual_zendure_system_signed_power,
                "second_battery_power_w": round(self.sma_battery_display_power, 1),
                "second_battery_power_meaning": sma_power_meaning(self.sma_battery_display_power),

                # Kompatibilitäts-/UI-Aliasse im RAM-Graphen
                "raw_grid_power": round(self.raw_grid_power, 1),
                "grid_power": round(self.grid_power, 1),
                "charge_power": self.last_input_power,
                "discharge_power": self.last_output_power,
                "zendure_system_signed_power": self.actual_zendure_system_signed_power,
                "sma_battery_display_power": round(self.sma_battery_display_power, 1),
                "sma_battery_power": round(self.sma_battery_power, 1),

                # Zendure Rohsensoren / Diagnose
                "zendure_raw_grid_input_power_w": self.actual_zendure_grid_input_power,
                "zendure_raw_pack_input_power_w": self.actual_zendure_charge_power,
                "zendure_raw_output_home_power_w": self.actual_zendure_discharge_power,
                "zendure_raw_output_pack_power_w": self.actual_zendure_output_pack_power,
                "zendure_raw_grid_off_power_w": self.actual_zendure_grid_off_power,
                "zendure_raw_solar_input_power_w": self.actual_zendure_solar_input_power,
                "zendure_grid_signed_power_w": self.zendure_grid_signed_power_w,
                "zendure_grid_import_power_w": self.zendure_grid_import_power_w,
                "zendure_grid_output_power_w": self.zendure_grid_output_power_w,
                "zendure_battery_signed_power_w": self.zendure_battery_signed_power_w,
                "zendure_battery_charge_power_w": self.zendure_battery_charge_power_w,
                "zendure_battery_discharge_power_w": self.zendure_battery_discharge_power_w,
                "zendure_offgrid_power_w": self.zendure_offgrid_power_w,
                "zendure_offgrid_active": self.zendure_offgrid_active,
                "zendure_power_balance_residual_w": self.zendure_power_balance_residual_w,
                "zendure_actual_charge_power_w": self.actual_zendure_system_charge_power,
                "zendure_actual_discharge_power_w": self.actual_zendure_system_discharge_power,
                "actual_zendure_charge_power": self.actual_zendure_charge_power,
                "actual_zendure_discharge_power": self.actual_zendure_discharge_power,
                "actual_zendure_grid_input_power": self.actual_zendure_grid_input_power,
                "actual_zendure_output_pack_power": self.actual_zendure_output_pack_power,
                "zendure_pack_power": self.actual_zendure_charge_power,
                "zendure_ac_home_power": self.actual_zendure_discharge_power,
                "zendure_telemetry_source": self.zendure_telemetry_source,
                "zendure_api_fallback_active": self.zendure_local_api_fallback_active,
                "zendure_local_api_snapshot_sequence": self.zendure_local_api_snapshot_sequence,
                "zendure_local_api_success_sequence": self.zendure_local_api_success_sequence,
                "zendure_local_api_new_success_applied": self.zendure_local_api_new_success_applied,
                "zendure_local_api_last_success_age_s": api_success_age,
                "zendure_local_api_snapshot_valid": self.zendure_local_api_snapshot_valid,
                "zendure_local_api_identity_status": self.zendure_local_api_identity_status,
                "zendure_local_api_snapshot_stale": api_snapshot_stale,
                "zendure_local_api_request_duration_ms": self.zendure_local_api_request_duration_ms,
                "zendure_local_api_snapshot_apply_ms": self.zendure_local_api_snapshot_apply_ms,
                "battery_temperature_c": self.current_battery_temperature_c,

                # Zweitbatterie / Cross-Charge
                "second_battery_raw_power_w": round(self.sma_battery_power, 1),
                "second_battery_discharge_power_w": round(self.sma_battery_discharge_power, 1),
                "second_battery_data_available": self.second_battery_data_available,
                "second_battery_data_fresh": self.second_battery_data_fresh,
                "second_battery_data_valid": self.second_battery_data_valid,
                "second_battery_used_for_control": self.second_battery_data_used_for_control,
                "second_battery_age_s": self.second_battery_data_age_seconds,
                "second_battery_validity_reason": self.second_battery_validity_reason,
                "second_battery_available": self.second_battery_data_available,
                "second_battery_fresh": self.second_battery_data_fresh,
                "second_battery_valid": self.second_battery_data_valid,
                "scenario_grid_without_zendure_w": scenario_without_zendure,
                "scenario_removed_zendure_power_w": self.actual_zendure_system_signed_power,
                "scenario_reconstruction_valid": scenario_valid,
                "scenario_reconstruction_reason": scenario_reason,
                "scenario_includes_sma_effect": True,
                "scenario_includes_evcc_effect": True,
                "second_battery_soc_percent": self.sma_battery_soc,
                "second_battery_capacity_kwh": self.sma_battery_capacity_kwh,
                "sma_battery_power_meaning": sma_power_meaning(self.sma_battery_display_power),
                "sma_battery_discharge_power": round(self.sma_battery_discharge_power, 1),
                "effective_export_power_w": self.effective_export_power,
                "effective_export_power": self.effective_export_power,
                "effective_export_power_valid": self.effective_export_power_valid,
                "effective_export_power_used_for_control": self.effective_export_power_used_for_control,
                "effective_export_meaning": "Für Zendure-Ladung verfügbarer Überschuss nach Zusatzbatterie-Abzug und Sicherheitsreserve",
                "rest_surplus_harvest_active": self.rest_surplus_harvest_active,
                "rest_surplus_harvest_eligible": self.rest_surplus_harvest_eligible,
                "rest_surplus_harvest_reason": self.rest_surplus_harvest_reason,
                "rest_surplus_harvest_block_reason": self.rest_surplus_harvest_block_reason,
                "rest_surplus_harvest_profile": self.rest_surplus_harvest_profile,
                "harvest_season_requested": self.harvest_season_requested,
                "harvest_season_effective": self.harvest_season_effective,
                "harvest_profile_confirm_s": self.harvest_profile_confirm_s,
                "harvest_s3_applicability": self.harvest_s3_applicability,
                "harvest_s3_override_reason": self.harvest_s3_override_reason,
                "rest_surplus_entry_progress_s": round(float(self.rest_surplus_entry_progress_s or 0.0), 1),
                "rest_surplus_hold_remaining_s": round(float(self.rest_surplus_hold_remaining_s or 0.0), 1),
                "rest_surplus_exit_reason": self.rest_surplus_exit_reason,
                "second_battery_charge_pressure_w": round(float(self.second_battery_charge_pressure_w or 0.0), 1),
                "second_battery_charge_saturation_threshold_w": round(float(self.second_battery_charge_saturation_threshold_w or 0.0), 1),
                "rest_surplus_export_w": round(float(self.rest_surplus_export_w or 0.0), 1),
                "harvest_primary_floor_w": round(float(self.harvest_primary_floor_w or 0.0), 1),
                "harvest_primary_restart_w": round(float(self.harvest_primary_restart_w or 0.0), 1),
                "harvest_primary_near_limit_w": round(float(self.harvest_primary_near_limit_w or 0.0), 1),
                "harvest_primary_target_share": round(float(self.harvest_primary_target_share or 0.0), 3),
                "harvest_primary_required_w": round(float(self.harvest_primary_required_w or 0.0), 1),
                "harvest_primary_share_reserve_w": round(float(self.harvest_primary_share_reserve_w or 0.0), 1),
                "harvest_candidate_raw_w": round(float(self.harvest_candidate_raw_w or 0.0), 1),
                "harvest_candidate_after_primary_w": round(float(self.harvest_candidate_after_primary_w or 0.0), 1),
                "harvest_target_semantics": self.harvest_target_semantics,
                "harvest_reference_charge_w": round(float(self.harvest_reference_charge_w or 0.0), 1),
                "harvest_reference_charge_source": self.harvest_reference_charge_source,
                "harvest_reference_charge_confidence": self.harvest_reference_charge_confidence,
                "harvest_reference_charge_age_s": (
                    None if self.harvest_reference_charge_age_s is None
                    else round(float(self.harvest_reference_charge_age_s), 1)
                ),
                "harvest_reference_charge_valid": self.harvest_reference_charge_valid,
                "harvest_reference_fallback_reason": self.harvest_reference_fallback_reason,
                "harvest_profile_reserve_w": round(float(self.harvest_profile_reserve_w or 0.0), 1),
                "harvest_candidate_delta_w": round(float(self.harvest_candidate_delta_w or 0.0), 1),
                "harvest_candidate_absolute_w": round(float(self.harvest_candidate_absolute_w or 0.0), 1),
                "harvest_input_time_skew_s": (
                    None if self.harvest_input_time_skew_s is None
                    else round(float(self.harvest_input_time_skew_s), 1)
                ),
                "harvest_network_target_w": round(float(self.harvest_network_target_w or 0.0), 1),
                "harvest_total_available_charge_w": round(float(self.harvest_total_available_charge_w or 0.0), 1),
                "harvest_primary_share_target_w": round(float(self.harvest_primary_share_target_w or 0.0), 1),
                "harvest_zendure_share_target_w": round(float(self.harvest_zendure_share_target_w or 0.0), 1),
                "harvest_export_capture_target_w": round(float(self.harvest_export_capture_target_w or 0.0), 1),
                "harvest_target_selected_by": self.harvest_target_selected_by,
                "harvest_calculation_branch": self.harvest_calculation_branch,
                "harvest_entry_min_export_w": round(float(self.harvest_entry_min_export_w or 0.0), 1),
                "harvest_command_path_eligible": self.harvest_command_path_eligible,
                "harvest_command_path_block_reason": self.harvest_command_path_block_reason,
                "harvest_limiter_reason": self.harvest_limiter_reason,
                "harvest_capacity_mode": self.harvest_capacity_mode,
                "primary_remaining_capacity_kwh": None if self.primary_remaining_capacity_kwh is None else round(float(self.primary_remaining_capacity_kwh), 3),
                "zendure_remaining_capacity_kwh": None if self.zendure_remaining_capacity_kwh is None else round(float(self.zendure_remaining_capacity_kwh), 3),

                # SOC / Modus / Reglerpfad
                "zendure_soc_percent": self.battery_soc,
                "soc_available": self.soc_available,
                "soc_fresh": self.soc_fresh,
                "soc_valid": self.soc_valid,
                "soc_used_for_control": self.soc_used_for_control,
                "soc_age_s": self.soc_age_seconds,
                "soc_validity_reason": self.soc_validity_reason,
                "mqtt_command_path_valid": self.mqtt_command_path_valid,
                "mqtt_command_path_used_for_control": self.mqtt_command_path_used_for_control,
                "mqtt_command_path_validity_reason": self.mqtt_command_path_validity_reason,
                "mqtt_command_path_available": self.mqtt_command_path_available,
                "mqtt_command_path_fresh": self.mqtt_command_path_fresh,
                "mqtt_command_path_age_s": self.mqtt_command_path_age_seconds,
                "control_required_sources": ",".join(self.control_required_sources),
                "control_missing_required_sources": ",".join(self.control_missing_required_sources),
                "control_data_quality": self.control_data_quality,
                "soc": self.battery_soc,
                "sma_soc": self.sma_battery_soc,
                "mode": self.current_mode,
                "mode_label": mode_label(self.current_mode),
                "previous_mode": self.previous_mode,
                "mode_duration_s": self.last_mode_duration_seconds,
                "control_path": self.technical_control_path,
                "control_path_label": path_label(self.technical_control_path),
                "deadband_active": self.current_mode in {"HOLD", "HOLD_DEADBAND"} or "DEADBAND" in self.technical_control_path,
                "cross_charge_guard_active": "CROSS_CHARGE" in self.technical_control_path or any(x in active_limiters for x in ("CROSS_CHARGE", "SMA_DISCHARGE")),
                "cross_charge_guard_limited": "CROSS_CHARGE" in self.technical_control_path or any(x in active_limiters for x in ("CROSS_CHARGE", "SMA_DISCHARGE")),
                "night_discharge_window_active": self.current_mode == "NIGHT_DISCHARGE" or self.night_discharge_stop_reason != "none",
                "night_discharge_base_active": self.current_mode == "NIGHT_DISCHARGE",
                "night_discharge_reserve_active": "NIGHT_RESERVE_SOC" in active_limiters or self.night_discharge_stop_reason != "none",
                "min_soc_limiter_active": "MIN_SOC" in active_limiters,
                "max_soc_limiter_active": "MAX_SOC" in active_limiters,
                "safe_state_active": self.current_mode == "SAFE_STATE",
                "target_limiters_summary": technical_limiter_text(active_limiters),
                "target_raw_w": signed_stage(self.last_target_before_smoothing),
                "target_after_deadband_w": signed_stage(self.last_target_before_smoothing),
                "target_after_cross_charge_w": target_signed,
                "target_after_power_limit_w": signed_stage(self.last_target_after_power_limit),
                "target_after_soc_limits_w": signed_stage(self.last_target_after_power_limit),
                "target_power_limit_reason": self.target_power_limit_reason,
                "target_after_smoothing_w": signed_stage(self.last_target_after_smoothing),
                "target_after_ramp_w": signed_stage(self.last_target_after_ramp),
                "target_final_w": target_signed,
                "target_final_reason": self.control_reason,

                # Fast Capture A400/R100 - cycle-exact Measurement-V4 evidence bridge
                "fast_capture_mode": self.fast_capture_mode,
                "fast_capture_active": self.fast_capture_active,
                "fast_capture_primary_state": self.fast_capture_primary_state,
                "fast_capture_block_reason": self.fast_capture_block_reason,
                "fast_capture_baseline_target_w": self.fast_capture_baseline_target_w,
                "fast_capture_desired_overlay_w": self.fast_capture_desired_overlay_w,
                "fast_capture_overlay_w": self.fast_capture_overlay_w,
                "fast_capture_combined_target_w": self.fast_capture_combined_target_w,
                "fast_capture_primary_reserve_w": self.fast_capture_primary_reserve_w,
                "fast_capture_full_idle_progress_s": self.fast_capture_full_idle_progress_s,
                "fast_capture_observation_dt_s": self.fast_capture_observation_dt_s,
                "fast_capture_observation_distinct": self.fast_capture_observation_distinct,
                "fast_capture_attack_limited": self.fast_capture_attack_limited,
                "fast_capture_release_limited": self.fast_capture_release_limited,
                "fast_capture_forced_zero_reason": self.fast_capture_forced_zero_reason,
                "fast_capture_activation_count": self.fast_capture_activation_count,
                "fast_capture_forced_zero_count": self.fast_capture_forced_zero_count,
                "fast_capture_effective_zendure_limit_w": self.fast_capture_effective_zendure_limit_w,
                "fast_capture_primary_max_charge_w": self.fast_capture_primary_max_charge_w,
                "target_before_smoothing_w": self.last_target_before_smoothing,
                "target_before_smoothing": self.last_target_before_smoothing,
                "target_after_smoothing": self.last_target_after_smoothing,
                "target_after_ramp": self.last_target_after_ramp,
                "control_action": self.last_control_action,
                "limit_reason": self.last_limit_reason,
                "limit_label": limiter_text(active_limiters),
                "technical_limiters": technical_limiter_text(active_limiters),
                "technical_path": self.technical_control_path,
                "technical_path_label": path_label(self.technical_control_path),
                "control_reason": self.control_reason,
                "night_discharge_stop_soc_percent": self.night_discharge_stop_soc_percent,
                "night_discharge_stop_reason": self.night_discharge_stop_reason,

                # MQTT-Kommandodynamik / Diagnose
                "mqtt_command_required": command_required,
                "mqtt_command_sent": command_sent,
                "mqtt_command_skipped": (not command_sent) and bool(self.last_mqtt_command_skipped and self.last_mqtt_command_skipped != "-"),
                "mqtt_command_skip_reason": self.last_mqtt_command_skipped,
                "mqtt_command_signed_target_w": target_signed,
                "mqtt_command_input_limit_w": self.last_input_power,
                "mqtt_command_output_limit_w": self.last_output_power,
                "mqtt_command_result": "sent" if command_sent else "skipped_or_not_required",
                "mqtt_command_sequence": self.mqtt_commands_sent,
                "zendure_mqtt_overall_status": self.zendure_mqtt_overall_status,
                "zendure_mqtt_status_reason": self.zendure_mqtt_status_reason,
                "zendure_mqtt_connected": self.mqtt_connected,
                "zendure_mqtt_live_confirmed": self.zendure_mqtt_live_confirmed,
                "zendure_mqtt_retained_only": self.zendure_mqtt_retained_only,
                "zendure_mqtt_partial_stale": self.zendure_mqtt_partial_stale,
                "zendure_mqtt_after_broker_restart_no_live_updates": self.zendure_mqtt_after_broker_restart_no_live_updates,
                "zendure_mqtt_critical_data_age_s": self.zendure_mqtt_critical_data_age_s,
                "zendure_mqtt_recovery": self.zendure_mqtt_recovery_snapshot(now_monotonic_ns / 1e9),
                "zendure_mqtt_last_live_epoch_s": self.zendure_mqtt_last_live_epoch_s,
                "zendure_mqtt_last_received_epoch_s": self.zendure_mqtt_last_received_epoch_s,
                "zendure_mqtt_missing_critical_groups": self.zendure_mqtt_missing_critical_groups,
                "zendure_mqtt_stale_critical_groups": self.zendure_mqtt_stale_critical_groups,
                "mqtt_commands_sent_total": self.mqtt_commands_sent,
                "mqtt_commands_sent_in_cycle": mqtt_commands_in_cycle,
                "mqtt_last_command": self.last_mqtt_command,
                "mqtt_last_command_skipped": self.last_mqtt_command_skipped,
                "last_mqtt_command": self.last_mqtt_command,
                "last_mqtt_command_skipped": self.last_mqtt_command_skipped,
                "command_uncertain_mqtt_active": self.command_uncertain_mqtt_active,
                "command_uncertain_mqtt_since_time": self.command_uncertain_mqtt_since_time,
                "command_uncertain_mqtt_status": self.command_uncertain_mqtt_status,
                "command_uncertain_mqtt_target_w": self.command_uncertain_mqtt_target_w,
                "command_uncertain_mqtt_reason": self.command_uncertain_mqtt_reason,
                "command_resync_count": self.command_resync_count,
                "command_resync_last_time": self.command_resync_last_time,
                "command_resync_reason": self.command_resync_reason,
                "command_resync_suppressed_count": self.command_resync_suppressed_count,
                "command_resync_suppressed_last_time": self.command_resync_suppressed_last_time,
                "command_resync_suppressed_reason": self.command_resync_suppressed_reason,
                "command_effect_state_category": self.command_effect_category,
                "command_effect_state_reason": self.command_effect_reason,
                "command_effect_reference_w": self.command_effect_reference_w,
                "command_lifecycle_state": self.command_lifecycle_state,
                "command_desired_sequence_id": self.command_desired_sequence_id,
                "command_desired_intent": self.command_desired_intent,
                "command_desired_smart_mode": self.command_desired_smart_mode,
                "command_desired_ac_mode": self.command_desired_ac_mode,
                "command_desired_input_limit_w": self.command_desired_input_limit_w,
                "command_desired_output_limit_w": self.command_desired_output_limit_w,
                "command_desired_signed_target_w": self.command_desired_signed_target_w,
                "command_desired_reason": self.command_desired_reason,
                "command_desired_safety_relevant": self.command_desired_safety_relevant,
                "command_publish_event": self.command_publish_event,
                "command_publish_last_time": self.command_publish_last_time,
                "command_publish_fields": self.command_publish_fields,
                "command_publish_event_id": self.command_publish_event_id,
                "command_publish_epoch_s": self.command_publish_epoch_s,
                "command_publish_monotonic_ns": self.command_publish_monotonic_ns,
                "command_state_gate_state": self.command_state_gate_state,
                "command_state_retry_remaining_s": self.command_state_retry_remaining_s,
                "command_neutralization_episode_id": self.command_neutralization_episode_id,
                "command_readback_matches_desired": self.command_readback_matches_desired,
                "command_readback_mismatch_fields": self.command_readback_mismatch_fields,
                "command_late_effect_guard_active": self.command_late_effect_guard_active,
                "command_late_effect_guard_previous_intent": self.command_late_effect_guard_previous_intent,
                "command_late_effect_guard_pending_intent": self.command_late_effect_guard_pending_intent,
                "command_late_effect_guard_pending_target_w": self.command_late_effect_guard_pending_target_w,
                "command_late_effect_guard_duration_s": self.command_late_effect_guard_duration_s,
                "command_late_effect_guard_reason": self.command_late_effect_guard_reason,
                "command_late_effect_guard_activation_count": self.command_late_effect_guard_activation_count,
                "command_late_effect_guard_blocked_command_count": self.command_late_effect_guard_blocked_command_count,
                "command_ac_mode_change_count": self.command_ac_mode_change_count,
                "physical_power_direction_change_count": self.physical_power_direction_change_count,
                "command_effect_confirmed": self.command_effect_confirmed,
                "command_effect_confirmed_time": self.command_effect_confirmed_time,
                "command_effect_confirmed_reason": self.command_effect_confirmed_reason,
                "command_neutralization_active": self.command_neutralization_active,
                "command_neutralization_since_time": self.command_neutralization_since_time,
                "command_neutralization_reason": self.command_neutralization_reason,
                "command_mismatch_resolution": self.command_mismatch_resolution,
                "zendure_command_smart_mode": self._qualified_command_core_value_locked("smartMode"),
                "zendure_command_ac_mode": self._qualified_command_core_value_locked("acMode"),
                "zendure_command_input_limit_w": self._qualified_command_core_value_locked("inputLimit"),
                "zendure_command_output_limit_w": self._qualified_command_core_value_locked("outputLimit"),
                "zendure_device_inverse_max_power_w": self.zendure_device_inverse_max_power_w,
                "zendure_device_inverse_max_power_source": self.zendure_device_inverse_max_power_source,
                "zendure_device_inverse_max_power_age_s": (
                    round(age, 1) if (age := self._selected_command_observation_age_locked(
                        "inverseMaxPower", now_epoch, now_monotonic_ns / 1e9)) is not None else ""
                ),
                "zendure_device_charge_max_limit_w": self.zendure_device_charge_max_limit_w,
                "zendure_grid_off_mode": self.zendure_grid_off_mode,
                "zendure_flash_protection_active": self.zendure_flash_protection_active,
                "zendure_flash_protection_reason": self.zendure_flash_protection_reason,
                "zendure_command_state_complete": self.zendure_command_state_complete,
                "zendure_command_state_reason": self.zendure_command_state_reason,
                "zendure_command_state_source": self._qualified_command_source_locked(),
                "zendure_power_observation_direction": self.zendure_power_observation_direction,
                "zendure_power_observation_confidence": self.zendure_power_observation_confidence,
                "zendure_power_observation_signed_w": self.zendure_power_observation_signed_w,
                "zendure_power_observation_magnitude_w": self.zendure_power_observation_magnitude_w,
                "zendure_power_observation_age_s": (
                    round(age, 1) if (age := self.power_observation_age(now_epoch=now_epoch, now_monotonic=now_monotonic_ns / 1e9)) is not None else ""
                ),
                "zendure_power_observation_reason": self.zendure_power_observation_reason,
                "controller_started_epoch": self.controller_started_epoch,
                "last_cycle_completed_epoch": self.last_cycle_completed_epoch,
                "loop_duration_ms": self.last_loop_duration_ms,
                "cycle_total_without_sleep_ms": self.last_cycle_total_ms,
                "cycle_slowest_step": self.last_cycle_slowest_step,
                "cycle_slowest_step_ms": self.last_cycle_slowest_step_ms,
                "cycle_timing_json": self.last_cycle_timing_json,
                "cycle_timing_stats_json": self.last_cycle_timing_stats_json,
                "loop_counter": self.loop_counter,
                "last_error": self.last_error,
                "last_error_time": self.last_error_time,

                # High-SOC-Ladeannahme-Diagnose
                "charge_acceptance_state": self.charge_acceptance_state,
                "charge_acceptance_reason": self.charge_acceptance_reason,
                "actual_zendure_power_w": self.actual_zendure_system_signed_power,
                "actual_zendure_power_valid": self.actual_zendure_power_valid,
                "actual_zendure_power_age_s": self.actual_zendure_power_age_s,
                "actual_target_error_w": target_error,
                "actual_target_error_abs_w": abs(target_error),
                "command_effect_valid": effect_valid,
                "command_effect_category": effect_category,
                "command_effect_reason": effect_reason,
                "command_not_effective_active": self.command_not_effective_active,
                "command_not_effective_since_time": self.command_not_effective_since_time,
                "command_not_effective_duration_s": self.command_not_effective_duration_s,
                "command_not_effective_reason": self.command_not_effective_reason,
                "measurement_log_status": self.measurement_log_status,
                "measurement_log_status_reason": self.measurement_log_status_reason,
                "measurement_estimated_retention_hours": self.measurement_estimated_retention_hours,
                "measurement_current_file_size_bytes": self.measurement_current_file_size_bytes,
                "measurement_free_disk_mb": self.measurement_free_disk_mb,
                "measurement_log_path": self.measurement_log_path,
                "measurement_log_target_type": self.measurement_log_target_type,
                "measurement_log_active_target_type": self.measurement_log_active_target_type,
                "measurement_fallback_active": self.measurement_fallback_active,
                "measurement_fallback_count_since_start": self.measurement_fallback_count_since_start,
                "measurement_last_fallback_time": self.measurement_last_fallback_time,
                "measurement_last_fallback_reason": self.measurement_last_fallback_reason,
                "measurement_db_status": self.measurement_db_status,
                "measurement_db_reason": self.measurement_db_reason,
                "measurement_db_path": self.measurement_db_path,
                "measurement_db_queue_depth": self.measurement_db_queue_depth,
                "measurement_db_queue_capacity": self.measurement_db_queue_capacity,
                "measurement_db_backend": self.measurement_db_backend,
                "measurement_db_schema_version": self.measurement_db_schema_version,
                "measurement_db_storage_encoding": self.measurement_db_storage_encoding,
                "measurement_db_run_id": self.measurement_db_run_id,
                "measurement_db_last_write_epoch_s": self.measurement_db_last_write_epoch_s,
                "measurement_db_last_write_duration_ms": self.measurement_db_last_write_duration_ms,
                "measurement_db_prepare_duration_ms": self.measurement_db_prepare_duration_ms,
                "measurement_db_error": self.measurement_db_error,
                "measurement_db_last_error": self.measurement_db_last_error,
                "measurement_db_last_error_epoch_s": self.measurement_db_last_error_epoch_s,
                "measurement_db_consecutive_failures": self.measurement_db_consecutive_failures,
                "measurement_db_last_success_epoch_s": self.measurement_db_last_success_epoch_s,
                "measurement_db_write_stale": self.measurement_db_write_stale,
                "measurement_db_rows_written": self.measurement_db_rows_written,
                "measurement_db_rows_dropped": self.measurement_db_rows_dropped,
                "measurement_db_rows_rejected_invalid_timestamp": self.measurement_db_rows_rejected_invalid_timestamp,
                "measurement_db_size_bytes": self.measurement_db_size_bytes,
                "zendure_unit_count": 1,
                "zendure_aggregate_target_w": target_signed,
                "zendure_aggregate_actual_power_w": self.actual_zendure_system_signed_power,
                "zendure_aggregate_soc_percent": self.battery_soc,
                "zendure_aggregate_capacity_kwh": "",
                "zendure_aggregate_freshness": self.zendure_mqtt_overall_status,
                "zendure_units_json": json.dumps([unit], ensure_ascii=False, sort_keys=True, separators=(",", ":")),
                "target_limiters_json": json.dumps(active_limiters, ensure_ascii=False, sort_keys=True, separators=(",", ":")),
                "control_decision_json": json.dumps({"mode": self.current_mode, "path": self.technical_control_path, "action": self.last_control_action, "reason": self.control_reason}, ensure_ascii=False, sort_keys=True, separators=(",", ":")),
                "freshness_details_json": json.dumps({"grid": self.grid_power_validity_reason, "soc": self.soc_validity_reason, "mqtt_command_path": self.mqtt_command_path_validity_reason, "second_battery": self.second_battery_validity_reason, "zendure_power": self.actual_zendure_power_validity_reason}, ensure_ascii=False, sort_keys=True, separators=(",", ":")),
                "zendure_pack_data_json": json.dumps(temperature_details, ensure_ascii=False, sort_keys=True, separators=(",", ":")),
                "zendure_mqtt_topic_groups_json": self.zendure_mqtt_topic_groups_json(now_monotonic_ns / 1e9),
                "zendure_mqtt_topics_json": self.zendure_mqtt_topics_json(),
            }
            # A5: observation-only provenance captured under this same lock.
            # The effective config is independently joined at DB enqueue.
            from primary_limit_capture import capture_primary_limit_context
            primary_limit_capture = capture_primary_limit_context(self, now_monotonic_ns)
            if primary_limit_capture is not None:
                row["_primary_limit_capture"] = primary_limit_capture
            row.update(protection_measurement_values(self.protection_demand_observation,
                self.protection_execution_observation, self.loop_counter, self.protection_incident_persistence))
            row.update(self._command_dispatch_sample_locked(mqtt_commands_in_cycle))
            self.graph_history.append(row)
            self._command_dispatch_since_sample.clear()
            self._command_dispatch_sample_overflow = False
            self._command_issued_observations_since_sample.clear()
            self._command_issued_observation_overflow = False

    def readiness_snapshot(self, command_state_max_age_s: float = 30.0) -> Dict[str, Any]:
        """Return the bounded subset required by /ready and config recovery.

        The control loop calls this every cycle for Stable-Ready observation;
        unlike ``snapshot()`` it never copies graph/event histories or builds
        large diagnostic JSON structures.
        """
        with self.lock:
            now_epoch = time.time()
            now_monotonic = time.monotonic()
            self._refresh_admitted_soc_status_locked(now_epoch, now_monotonic)
            self._refresh_admitted_power_status_locked(now_epoch, now_monotonic)

            def age_seconds(epoch_value: Optional[float]) -> Optional[int]:
                if epoch_value is None:
                    return None
                return max(0, int(now_epoch - epoch_value))

            def soc_age_display(source: str) -> Optional[int]:
                age = self.soc_observation_age(source, now_epoch=now_epoch, now_monotonic=now_monotonic)
                return int(age) if age is not None else None

            def primary_storage_age_seconds() -> Optional[int]:
                age = self.primary_observation_age(now_epoch=now_epoch, now_monotonic=now_monotonic)
                return int(age) if age is not None else None

            # Qualify against the same monotone observation clock.
            self._refresh_zendure_command_state_locked(now_epoch, max_age_s=command_state_max_age_s, now_monotonic=now_monotonic)
            return {
                "completed_cycle": self.care_completed_cycle_id,
                "completed_epoch": self.last_cycle_completed_epoch,
                "uptime_seconds": int(now_epoch - self.startup_epoch),
                "command_channel_pending": self.command_channel_pending,
                "channel_result": self.channel_result,
                "evcc_pair_result": self.evcc_pair_result,
                "evcc_interlock": self.evcc_interlock,
                "evcc_readback_reason": self.evcc_readback_reason,
                "command_transport": self.command_transport,
                "http_command_status": self.http_command_status,
                "http_report_issue": self.http_report_issue,
                "http_stop_pending": self.http_stop_pending,
                "smart_observed_after_unknown": self.smart_observed_after_unknown,
                "http_device_issue": self.http_device_issue,
                "http_command_count": self.http_command_count,
                "command_reset_status": self.command_reset_status,
                "smart_activation_pending": self.smart_activation_pending,
                "instance_owner_active": self.instance_owner_active,
                "instance_owner_pid": self.instance_owner_pid,
                "instance_owner_build_id": self.instance_owner_build_id,
                "instance_owner_since_utc": self.instance_owner_since_utc,
                "instance_owner_lock_path": self.instance_owner_lock_path,
                "mqtt_connected": self.mqtt_connected,
                "last_shelly_update_age_seconds": int(grid_age) if (grid_age := self.grid_observation_age(now_epoch=now_epoch, now_monotonic=now_monotonic)) is not None else None,
                "grid_power_valid": self.grid_power_valid,
                "grid_power_validity_reason": self.grid_power_validity_reason,
                "battery_soc": self.battery_soc,
                "last_soc_update_age_seconds": soc_age_display("selected"),
                "zendure_soc_source": self._selected_soc_source_locked(),
                "zendure_ac_source": self._selected_ac_source_locked(),
                "zendure_ac_live_admission_seen": self._power_live_admission_seen,
                "soc_valid": self.soc_valid,
                "soc_validity_reason": self.soc_validity_reason,
                "zendure_telemetry_source": self.zendure_telemetry_source,
                "zendure_local_api_fallback_active": self.zendure_local_api_fallback_active,
                "last_sma_battery_update_age_seconds": primary_storage_age_seconds(),
                "second_battery_valid": self.second_battery_data_valid,
                "second_battery_validity_reason": self.second_battery_validity_reason,
                "primary_storage_data_available": self.primary_storage_data_available,
                "primary_storage_source_profile": self.primary_storage_source_profile,
                "primary_storage_source_type": self.primary_storage_source_type,
                "primary_storage_template_id": self.primary_storage_template_id,
                "primary_storage_endpoint": self.primary_storage_endpoint,
                "primary_storage_unit_id": self.primary_storage_unit_id,
                "primary_storage_source_health": self.primary_storage_source_health,
                "primary_storage_last_poll_ok": self.primary_storage_last_poll_ok,
                "primary_storage_current_discharge_floor_supported": self.primary_storage_current_discharge_floor_supported,
                "primary_storage_current_discharge_floor_soc_percent": self.primary_storage_current_discharge_floor_soc_percent,
                "primary_storage_current_discharge_floor_source": self.primary_storage_current_discharge_floor_source,
                "primary_storage_current_discharge_floor_last_poll_ok": self.primary_storage_current_discharge_floor_last_poll_ok,
                "primary_storage_current_discharge_floor_last_error_code": self.primary_storage_current_discharge_floor_last_error_code,
                "primary_storage_current_discharge_floor_age_seconds": self.primary_storage_current_discharge_floor_age_seconds,
                "primary_storage_current_discharge_floor_fresh": self.primary_storage_current_discharge_floor_fresh,
                "primary_storage_current_discharge_floor_valid": self.primary_storage_current_discharge_floor_valid,
                "primary_storage_usable_soc_percent": self.primary_storage_usable_soc_percent,
                "primary_storage_usable_soc_valid": self.primary_storage_usable_soc_valid,
                "mqtt_command_path_available": self.mqtt_command_path_available,
                "mqtt_command_path_fresh": self.mqtt_command_path_fresh,
                "mqtt_command_path_valid": self.mqtt_command_path_valid,
                "mqtt_command_path_age_seconds": self.mqtt_command_path_age_seconds,
                "mqtt_command_path_validity_reason": self.mqtt_command_path_validity_reason,
                "actual_zendure_power_valid": self.actual_zendure_power_valid,
                "actual_zendure_power_age_s": self.actual_zendure_power_age_s,
                "actual_zendure_power_validity_reason": self.actual_zendure_power_validity_reason,
                "zendure_command_state_complete": self.zendure_command_state_complete,
                "zendure_command_state_reason": self.zendure_command_state_reason,
                "zendure_command_state_source": self._qualified_command_source_locked(),
                "zendure_command_smart_mode": self._qualified_command_core_value_locked("smartMode"),
                "zendure_command_ac_mode": self._qualified_command_core_value_locked("acMode"),
                "zendure_command_input_limit_w": self._qualified_command_core_value_locked("inputLimit"),
                "zendure_command_output_limit_w": self._qualified_command_core_value_locked("outputLimit"),
                "command_desired_sequence_id": self.command_desired_sequence_id,
                "command_desired_ac_mode": self.command_desired_ac_mode,
                "command_desired_input_limit_w": self.command_desired_input_limit_w,
                "command_desired_output_limit_w": self.command_desired_output_limit_w,
                "command_readback_matches_desired": self.command_readback_matches_desired,
                "command_readback_mismatch_fields": self.command_readback_mismatch_fields,
                "command_uncertain_mqtt_active": self.command_uncertain_mqtt_active,
                "command_not_effective_active": self.command_not_effective_active,
                "command_late_effect_guard_active": self.command_late_effect_guard_active,
                "command_unresolved_write": self.has_unresolved_write,
                "command_unresolved_persistence": self.command_unresolved_persistence,
                "command_continuity_arm_failed": self.command_continuity_arm_failed,
                "protection_readiness_observation": protection_readiness_observation(
                    self.protection_execution_observation, self.loop_counter, self.protection_incident_persistence,
                    history_gap=self.protection_history_gap),
                "command_lifecycle_state": self.command_lifecycle_state,
                "command_effect_category": self.command_effect_category,
                "command_resync_count": self.command_resync_count,
                "command_late_effect_guard_activation_count": self.command_late_effect_guard_activation_count,
                "safe_state_counter": self.safe_state_counter,
                "current_mode": self.current_mode,
                "consecutive_errors": self.consecutive_errors,
                "last_error": self.last_error,
                "last_error_time": self.last_error_time,
            }

    @property
    def has_unresolved_write(self) -> bool:
        return self.command_unresolved_write is not None or self.command_unresolved_write_history is not None

    def snapshot(self, *, include_mqtt_topic_groups: bool = False) -> Dict[str, Any]:
        with self.lock:
            now_epoch = time.time()
            now_monotonic = time.monotonic()
            api_success_age, api_snapshot_stale = self._local_api_snapshot_diagnostic_locked(now_monotonic)
            self._refresh_pack_temperatures_locked(now_epoch, now_monotonic=now_monotonic)
            self._refresh_admitted_soc_status_locked(now_epoch, now_monotonic)
            self._refresh_admitted_power_status_locked(now_epoch, now_monotonic)
            if self._command_readback_live_admission_seen:
                self._refresh_zendure_command_state_locked(now_epoch, self._command_readback_max_age_s, now_monotonic=now_monotonic)
            selected_soc_age = self.soc_observation_age(now_epoch=now_epoch, now_monotonic=now_monotonic)

            def age_seconds(epoch_value: Optional[float]) -> Optional[int]:
                if epoch_value is None:
                    return None
                return max(0, int(now_epoch - epoch_value))

            def soc_age_display(source: str) -> Optional[int]:
                age = self.soc_observation_age(source, now_epoch=now_epoch, now_monotonic=now_monotonic)
                return int(age) if age is not None else None

            def primary_storage_age_seconds() -> Optional[int]:
                age = self.primary_observation_age(now_epoch=now_epoch, now_monotonic=now_monotonic)
                return int(age) if age is not None else None

            def signed_target_stage(value: Any) -> int:
                try:
                    magnitude = abs(int(float(value or 0)))
                except Exception:
                    magnitude = 0
                if self.last_output_power > 0 and self.last_input_power <= 0:
                    return -magnitude
                if self.last_input_power > 0 and self.last_output_power <= 0:
                    return magnitude
                return 0 if magnitude == 0 else int(value or 0)

            current_signed_target = signed_zendure_target_w(
                self.last_input_power,
                self.last_output_power,
            )

            return {
                "uptime_seconds": int(now_epoch - self.startup_epoch),
                "command_channel_pending": self.command_channel_pending,
                "channel_result": self.channel_result,
                "evcc_pair_result": self.evcc_pair_result,
                "evcc_interlock": self.evcc_interlock,
                "evcc_readback_reason": self.evcc_readback_reason,
                "command_transport": self.command_transport,
                "http_command_status": self.http_command_status,
                "http_report_issue": self.http_report_issue,
                "http_stop_pending": self.http_stop_pending,
                "smart_observed_after_unknown": self.smart_observed_after_unknown,
                "http_device_issue": self.http_device_issue,
                "http_command_count": self.http_command_count,
                "command_reset_status": self.command_reset_status,
                "smart_activation_pending": self.smart_activation_pending,
                "instance_owner_active": self.instance_owner_active,
                "instance_owner_pid": self.instance_owner_pid,
                "instance_owner_build_id": self.instance_owner_build_id,
                "instance_owner_since_utc": self.instance_owner_since_utc,
                "instance_owner_lock_path": self.instance_owner_lock_path,
                "raw_grid_power": self.raw_grid_power,
                "grid_power": self.grid_power,
                "current_rule_deviation": self.current_rule_deviation,
                "effective_export_power": self.effective_export_power,
                "effective_export_power_valid": self.effective_export_power_valid,
                "effective_export_power_used_for_control": self.effective_export_power_used_for_control,
                "grid_power_available": self.grid_power_available,
                "grid_power_fresh": self.grid_power_fresh,
                "grid_power_valid": self.grid_power_valid,
                "grid_power_used_for_control": self.grid_power_used_for_control,
                "grid_power_age_seconds": self.grid_power_age_seconds,
                "grid_power_validity_reason": self.grid_power_validity_reason,
                "grid_meter_source": self.grid_meter_source,
                "raw_grid_source": self.raw_grid_source,
                "grid_rejected_count_since_start": self.grid_rejected_count_since_start,
                "grid_last_rejected_time": self.grid_last_rejected_time,
                "grid_last_rejected_reason": self.grid_last_rejected_reason,
                "grid_last_rejected_code": self.grid_last_rejected_code,
                "grid_last_rejected_value_w": self.grid_last_rejected_value_w,
                "last_input_power": self.last_input_power,
                "last_output_power": self.last_output_power,
                "actual_zendure_charge_power": self.actual_zendure_charge_power,
                "actual_zendure_discharge_power": self.actual_zendure_discharge_power,
                "actual_zendure_grid_input_power": self.actual_zendure_grid_input_power,
                "actual_zendure_output_pack_power": self.actual_zendure_output_pack_power,
                "actual_zendure_grid_off_power": self.actual_zendure_grid_off_power,
                "actual_zendure_solar_input_power": self.actual_zendure_solar_input_power,
                "zendure_grid_signed_power_w": self.zendure_grid_signed_power_w,
                "zendure_grid_import_power_w": self.zendure_grid_import_power_w,
                "zendure_grid_output_power_w": self.zendure_grid_output_power_w,
                "zendure_battery_signed_power_w": self.zendure_battery_signed_power_w,
                "zendure_battery_charge_power_w": self.zendure_battery_charge_power_w,
                "zendure_battery_discharge_power_w": self.zendure_battery_discharge_power_w,
                "zendure_offgrid_power_w": self.zendure_offgrid_power_w,
                "zendure_offgrid_active": self.zendure_offgrid_active,
                "zendure_power_balance_residual_w": self.zendure_power_balance_residual_w,
                "zendure_system_charge_power": self.actual_zendure_system_charge_power,
                "zendure_system_discharge_power": self.actual_zendure_system_discharge_power,
                "zendure_system_signed_power": self.actual_zendure_system_signed_power,
                "actual_zendure_power_valid": self.actual_zendure_power_valid,
                "actual_zendure_power_age_s": self.actual_zendure_power_age_s,
                "actual_zendure_power_validity_reason": self.actual_zendure_power_validity_reason,
                "current_target_power": self.current_target_power,
                "protection_demand_observation": (asdict(self.protection_demand_observation)
                    if self.protection_demand_observation is not None else None),
                "protection_execution_observation": (asdict(self.protection_execution_observation)
                    if self.protection_execution_observation is not None
                    and 0 <= self.loop_counter - self.protection_execution_observation.cycle_id <= 1 else None),
                "protection_incident_persistence": self.protection_incident_persistence,
                "protection_history_gap": self.protection_history_gap,
                "care_policy_valid": self.care_policy_valid,
                "care_in_season": self.care_in_season,
                "care_effective_discharge_floor_soc": self.care_effective_discharge_floor_soc,
                "care_completed_cycle_id": self.care_completed_cycle_id,
                "loop_counter": self.loop_counter,
                "care_dispatched_stage": self.care_dispatched_stage,
                "care_dispatched_target_w": self.care_dispatched_target_w,
                "care_emergency_failure_confirmed": self.care_emergency_failure_confirmed,
                "care_emergency_failure_event_id": self.care_emergency_failure_event_id,
                "care_emergency_failure_reason": self.care_emergency_failure_reason,
                "care_emergency_incident_reserve_soc": self.care_emergency_incident_reserve_soc,
                "care_episode_id": self.care_emergency_episode_id,
                "care_emergency_incident_persisted": self.care_emergency_incident_persisted,
                "care_emergency_incident_persistence_error": self.care_emergency_incident_persistence_error,
                # Only actual source-ingestion epoch distinguishes SOC samples;
                # snapshots of the same stored sample reuse exactly this ID.
                "care_soc_percent": self.battery_soc,
                "care_soc_fresh": bool(self.soc_fresh and self.soc_valid and
                                         selected_soc_age is not None and selected_soc_age <= 90),
                "care_soc_sample_id": (f"soc:{self.last_soc_update_epoch:.6f}"
                                       if self.last_soc_update_epoch is not None else ""),
                "care_physical_charge_confirmed": bool(
                    self.zendure_power_observation_direction == "CHARGE"
                    and self.zendure_power_observation_confidence == "HIGH"
                    and self.zendure_power_observation_signed_w is not None
                    and self.zendure_power_observation_signed_w >= 20
                    and self.zendure_power_observation_updated_epoch is not None
                    and (effect_age := self.power_observation_age(now_epoch=now_epoch, now_monotonic=now_monotonic)) is not None and effect_age <= 30
                    and self.zendure_battery_charge_power_w >= 20
                    and self.actual_zendure_output_pack_update_epoch is not None
                    and self._power_field_current_locked("actual_zendure_output_pack_power", self.actual_zendure_output_pack_update_epoch, 30, now_epoch, now_monotonic)
                ),
                "care_pv_shadow_candidate_w": self.care_pv_shadow_candidate_w,
                "care_pv_shadow_extra_w": self.care_pv_shadow_extra_w,
                "care_pv_shadow_reason": self.care_pv_shadow_reason,
                "care_pv_shadow_balance_w": self.care_pv_shadow_balance_w,
                "fast_capture_mode": self.fast_capture_mode,
                "fast_capture_active": self.fast_capture_active,
                "fast_capture_primary_state": self.fast_capture_primary_state,
                "fast_capture_block_reason": self.fast_capture_block_reason,
                "fast_capture_baseline_target_w": self.fast_capture_baseline_target_w,
                "fast_capture_desired_overlay_w": self.fast_capture_desired_overlay_w,
                "fast_capture_overlay_w": self.fast_capture_overlay_w,
                "fast_capture_combined_target_w": self.fast_capture_combined_target_w,
                "fast_capture_primary_reserve_w": self.fast_capture_primary_reserve_w,
                "fast_capture_full_idle_progress_s": self.fast_capture_full_idle_progress_s,
                "fast_capture_observation_dt_s": self.fast_capture_observation_dt_s,
                "fast_capture_observation_distinct": self.fast_capture_observation_distinct,
                "fast_capture_attack_limited": self.fast_capture_attack_limited,
                "fast_capture_release_limited": self.fast_capture_release_limited,
                "fast_capture_forced_zero_reason": self.fast_capture_forced_zero_reason,
                "fast_capture_activation_count": self.fast_capture_activation_count,
                "fast_capture_forced_zero_count": self.fast_capture_forced_zero_count,
                "fast_capture_effective_zendure_limit_w": self.fast_capture_effective_zendure_limit_w,
                "fast_capture_primary_max_charge_w": self.fast_capture_primary_max_charge_w,
                "zendure_target_signed_power": current_signed_target,
                "target_raw_w": signed_target_stage(self.last_target_before_smoothing),
                "target_after_power_limit_w": signed_target_stage(self.last_target_after_power_limit),
                "target_after_smoothing_w": signed_target_stage(self.last_target_after_smoothing),
                "target_after_ramp_w": signed_target_stage(self.last_target_after_ramp),
                "target_final_w": current_signed_target,
                "last_target_before_smoothing": self.last_target_before_smoothing,
                "last_target_after_power_limit": self.last_target_after_power_limit,
                "target_power_limit_reason": self.target_power_limit_reason,
                "last_target_after_smoothing": self.last_target_after_smoothing,
                "last_target_after_ramp": self.last_target_after_ramp,
                "current_mode": self.current_mode,
                "previous_mode": self.previous_mode,
                "last_mode_change_time": self.last_mode_change_time,
                "last_mode_duration_seconds": self.last_mode_duration_seconds,
                "control_reason": self.control_reason,
                "technical_control_path": self.technical_control_path,
                "active_limiters": list(self.active_limiters),
                "last_control_action": self.last_control_action,
                "last_limit_reason": self.last_limit_reason,
                "charge_acceptance_state": self.charge_acceptance_state,
                "charge_acceptance_reason": self.charge_acceptance_reason,
                "mqtt_connected": self.mqtt_connected,
                "zendure_mqtt_overall_status": self.zendure_mqtt_overall_status,
                "zendure_mqtt_status_reason": self.zendure_mqtt_status_reason,
                "zendure_mqtt_live_confirmed": self.zendure_mqtt_live_confirmed,
                "zendure_mqtt_retained_only": self.zendure_mqtt_retained_only,
                "zendure_mqtt_partial_stale": self.zendure_mqtt_partial_stale,
                "zendure_mqtt_after_broker_restart_no_live_updates": self.zendure_mqtt_after_broker_restart_no_live_updates,
                "zendure_mqtt_critical_data_age_s": self.zendure_mqtt_critical_data_age_s,
                "zendure_mqtt_recovery": self.zendure_mqtt_recovery_snapshot(now_monotonic),
                "manufacturer_soc_status": self.manufacturer_soc_status_snapshot(now_monotonic),
                "zendure_mqtt_missing_critical_groups": self.zendure_mqtt_missing_critical_groups,
                "zendure_mqtt_stale_critical_groups": self.zendure_mqtt_stale_critical_groups,
                "last_mqtt_command": self.last_mqtt_command,
                "last_mqtt_command_skipped": self.last_mqtt_command_skipped,
                "mqtt_commands_sent": self.mqtt_commands_sent,
                "command_uncertain_mqtt_active": self.command_uncertain_mqtt_active,
                "command_uncertain_mqtt_since_time": self.command_uncertain_mqtt_since_time,
                "command_uncertain_mqtt_status": self.command_uncertain_mqtt_status,
                "command_uncertain_mqtt_target_w": self.command_uncertain_mqtt_target_w,
                "command_uncertain_mqtt_reason": self.command_uncertain_mqtt_reason,
                "command_resync_count": self.command_resync_count,
                "command_resync_last_time": self.command_resync_last_time,
                "command_resync_reason": self.command_resync_reason,
                "command_resync_suppressed_count": self.command_resync_suppressed_count,
                "command_resync_suppressed_last_time": self.command_resync_suppressed_last_time,
                "command_resync_suppressed_reason": self.command_resync_suppressed_reason,
                "command_effect_state_category": self.command_effect_category,
                "command_effect_state_reason": self.command_effect_reason,
                "command_effect_reference_w": self.command_effect_reference_w,
                "command_lifecycle_state": self.command_lifecycle_state,
                "command_desired_sequence_id": self.command_desired_sequence_id,
                "command_desired_intent": self.command_desired_intent,
                "command_desired_smart_mode": self.command_desired_smart_mode,
                "command_desired_ac_mode": self.command_desired_ac_mode,
                "command_desired_input_limit_w": self.command_desired_input_limit_w,
                "command_desired_output_limit_w": self.command_desired_output_limit_w,
                "command_desired_signed_target_w": self.command_desired_signed_target_w,
                "command_desired_reason": self.command_desired_reason,
                "command_desired_safety_relevant": self.command_desired_safety_relevant,
                "command_unresolved_write": (self.command_unresolved_write.as_dict()
                    if self.command_unresolved_write is not None else (dict(self.command_unresolved_write_history)
                    if self.command_unresolved_write_history is not None else None)),
                "command_unresolved_persistence": self.command_unresolved_persistence,
                "command_continuity_arm_failed": self.command_continuity_arm_failed,
                "command_dispatch_session_id": self._command_dispatch_session_id,
                "command_last_dispatch_record": (self.command_last_dispatch_record.as_dict()
                    if self.command_last_dispatch_record is not None else None),
                "command_last_accepted_dispatch": (self.command_last_accepted_dispatch.as_dict()
                    if self.command_last_accepted_dispatch is not None else None),
                "command_issued_http_observation": (dict(self.command_issued_http_observation)
                    if self.command_issued_http_observation is not None else None),
                "command_device_cap_dispositions": {
                    k: self._directional_device_cap_locked(k, time.monotonic(), self._command_readback_max_age_s)
                    for k in ("chargeMaxLimit", "inverseMaxPower")},
                "command_publish_event": self.command_publish_event,
                "command_publish_last_time": self.command_publish_last_time,
                "command_publish_fields": self.command_publish_fields,
                "command_publish_event_id": self.command_publish_event_id,
                "command_publish_epoch_s": self.command_publish_epoch_s,
                "command_publish_monotonic_ns": self.command_publish_monotonic_ns,
                "command_state_gate_state": self.command_state_gate_state,
                "command_state_retry_remaining_s": self.command_state_retry_remaining_s,
                "command_neutralization_episode_id": self.command_neutralization_episode_id,
                "command_readback_matches_desired": self.command_readback_matches_desired,
                "command_readback_mismatch_fields": self.command_readback_mismatch_fields,
                "command_late_effect_guard_active": self.command_late_effect_guard_active,
                "command_late_effect_guard_previous_intent": self.command_late_effect_guard_previous_intent,
                "command_late_effect_guard_pending_intent": self.command_late_effect_guard_pending_intent,
                "command_late_effect_guard_pending_target_w": self.command_late_effect_guard_pending_target_w,
                "command_late_effect_guard_duration_s": self.command_late_effect_guard_duration_s,
                "command_late_effect_guard_reason": self.command_late_effect_guard_reason,
                "command_late_effect_guard_activation_count": self.command_late_effect_guard_activation_count,
                "command_late_effect_guard_blocked_command_count": self.command_late_effect_guard_blocked_command_count,
                "command_ac_mode_change_count": self.command_ac_mode_change_count,
                "physical_power_direction_change_count": self.physical_power_direction_change_count,
                "command_effect_confirmed": self.command_effect_confirmed,
                "command_effect_confirmed_time": self.command_effect_confirmed_time,
                "command_effect_confirmed_reason": self.command_effect_confirmed_reason,
                "command_neutralization_active": self.command_neutralization_active,
                "command_neutralization_since_time": self.command_neutralization_since_time,
                "command_neutralization_reason": self.command_neutralization_reason,
                "command_mismatch_resolution": self.command_mismatch_resolution,
                "zendure_command_smart_mode": self._qualified_command_core_value_locked("smartMode"),
                "zendure_command_ac_mode": self._qualified_command_core_value_locked("acMode"),
                "zendure_command_input_limit_w": self._qualified_command_core_value_locked("inputLimit"),
                "zendure_command_output_limit_w": self._qualified_command_core_value_locked("outputLimit"),
                "zendure_device_inverse_max_power_w": self.zendure_device_inverse_max_power_w,
                "zendure_device_inverse_max_power_source": self.zendure_device_inverse_max_power_source,
                "zendure_device_inverse_max_power_age_s": (
                    int(age) if (age := self._selected_command_observation_age_locked(
                        "inverseMaxPower", now_epoch, now_monotonic)) is not None else None),
                "zendure_device_charge_max_limit_w": self.zendure_device_charge_max_limit_w,
                "zendure_grid_off_mode": self.zendure_grid_off_mode,
                "zendure_flash_protection_active": self.zendure_flash_protection_active,
                "zendure_flash_protection_reason": self.zendure_flash_protection_reason,
                "zendure_command_state_complete": self.zendure_command_state_complete,
                "zendure_command_state_reason": self.zendure_command_state_reason,
                "zendure_command_state_source": self._qualified_command_source_locked(),
                "zendure_command_selected_core_qualification": dict(self._command_core_qualification),
                "zendure_command_selected_observations": self._selected_command_observations_locked(
                    now_epoch, now_monotonic, self._command_readback_max_age_s),
                "zendure_command_readback_evidence": self._command_readback_evidence.snapshot(
                    now_monotonic, self._command_readback_max_age_s),
                "zendure_ac_property_observations": self.zendure_ac_property_observations(now_monotonic),
                "zendure_aux_power_property_observations": self.zendure_aux_power_property_observations(now_monotonic),
                "zendure_power_observation_direction": self.zendure_power_observation_direction,
                "zendure_power_observation_confidence": self.zendure_power_observation_confidence,
                "zendure_power_observation_signed_w": self.zendure_power_observation_signed_w,
                "zendure_power_observation_magnitude_w": self.zendure_power_observation_magnitude_w,
                "zendure_power_observation_age_s": int(age) if (age := self.power_observation_age(now_epoch=now_epoch, now_monotonic=now_monotonic)) is not None else None,
                "zendure_power_observation_reason": self.zendure_power_observation_reason,
                "command_not_effective_active": self.command_not_effective_active,
                "command_not_effective_since_time": self.command_not_effective_since_time,
                "command_not_effective_duration_s": self.command_not_effective_duration_s,
                "command_not_effective_reason": self.command_not_effective_reason,
                "consecutive_errors": self.consecutive_errors,
                "last_error": self.last_error,
                "last_error_time": self.last_error_time,
                "measurement_log_status": self.measurement_log_status,
                "measurement_log_status_reason": self.measurement_log_status_reason,
                "measurement_estimated_retention_hours": self.measurement_estimated_retention_hours,
                "measurement_current_file_size_bytes": self.measurement_current_file_size_bytes,
                "measurement_free_disk_mb": self.measurement_free_disk_mb,
                "measurement_log_path": self.measurement_log_path,
                "measurement_log_target_type": self.measurement_log_target_type,
                "measurement_log_active_target_type": self.measurement_log_active_target_type,
                "measurement_fallback_active": self.measurement_fallback_active,
                "measurement_fallback_count_since_start": self.measurement_fallback_count_since_start,
                "measurement_last_fallback_time": self.measurement_last_fallback_time,
                "measurement_last_fallback_reason": self.measurement_last_fallback_reason,
                "measurement_db_status": self.measurement_db_status,
                "measurement_db_reason": self.measurement_db_reason,
                "measurement_db_path": self.measurement_db_path,
                "measurement_db_queue_depth": self.measurement_db_queue_depth,
                "measurement_db_queue_capacity": self.measurement_db_queue_capacity,
                "measurement_db_backend": self.measurement_db_backend,
                "measurement_db_schema_version": self.measurement_db_schema_version,
                "measurement_db_storage_encoding": self.measurement_db_storage_encoding,
                "measurement_db_run_id": self.measurement_db_run_id,
                "measurement_db_last_write_epoch_s": self.measurement_db_last_write_epoch_s,
                "measurement_db_last_write_duration_ms": self.measurement_db_last_write_duration_ms,
                "measurement_db_prepare_duration_ms": self.measurement_db_prepare_duration_ms,
                "measurement_db_error": self.measurement_db_error,
                "measurement_db_last_error": self.measurement_db_last_error,
                "measurement_db_last_error_epoch_s": self.measurement_db_last_error_epoch_s,
                "measurement_db_consecutive_failures": self.measurement_db_consecutive_failures,
                "measurement_db_last_success_epoch_s": self.measurement_db_last_success_epoch_s,
                "measurement_db_write_stale": self.measurement_db_write_stale,
                "measurement_db_rows_written": self.measurement_db_rows_written,
                "measurement_db_rows_dropped": self.measurement_db_rows_dropped,
                "measurement_db_rows_rejected_invalid_timestamp": self.measurement_db_rows_rejected_invalid_timestamp,
                "measurement_db_size_bytes": self.measurement_db_size_bytes,
                "safe_state_counter": self.safe_state_counter,
                "controller_started_epoch": self.controller_started_epoch,
                "last_cycle_completed_epoch": self.last_cycle_completed_epoch,
                "last_loop_duration_ms": self.last_loop_duration_ms,
                "last_cycle_total_ms": self.last_cycle_total_ms,
                "last_cycle_slowest_step": self.last_cycle_slowest_step,
                "last_cycle_slowest_step_ms": self.last_cycle_slowest_step_ms,
                "last_cycle_timing_json": self.last_cycle_timing_json,
                "last_cycle_timing_stats_json": self.last_cycle_timing_stats_json,
                "last_shelly_update_time": self.last_shelly_update_time,
                "last_shelly_update_age_seconds": int(grid_age) if (grid_age := self.grid_observation_age(now_epoch=now_epoch, now_monotonic=now_monotonic)) is not None else None,
                "last_soc_update_time": self.last_soc_update_time,
                "last_soc_update_age_seconds": soc_age_display("selected"),
                "zendure_soc_source": self._selected_soc_source_locked(),
                "zendure_ac_source": self._selected_ac_source_locked(),
                "zendure_ac_live_admission_seen": self._power_live_admission_seen,
                "last_mqtt_soc_update_time": self.last_mqtt_soc_update_time,
                "last_mqtt_soc_update_age_seconds": soc_age_display("MQTT"),
                "last_mqtt_zendure_sensor_update_time": self.last_mqtt_zendure_sensor_update_time,
                "last_mqtt_zendure_sensor_update_age_seconds": age_seconds(self.last_mqtt_zendure_sensor_update_epoch),
                "last_local_api_update_time": self.last_local_api_update_time,
                "last_local_api_update_age_seconds": soc_age_display("Lokale API"),
                "last_local_api_error": self.last_local_api_error,
                "last_local_api_error_time": self.last_local_api_error_time,
                "zendure_local_api_worker_state": self.zendure_local_api_worker_state,
                "zendure_local_api_worker_config_generation": self.zendure_local_api_worker_config_generation,
                "zendure_local_api_snapshot_sequence": self.zendure_local_api_snapshot_sequence,
                "zendure_local_api_success_sequence": self.zendure_local_api_success_sequence,
                "zendure_local_api_new_success_applied": self.zendure_local_api_new_success_applied,
                "zendure_local_api_latest_attempt_ok": self.zendure_local_api_latest_attempt_ok,
                "zendure_local_api_last_attempt_time": (
                    datetime.fromtimestamp(self.zendure_local_api_last_attempt_epoch).strftime("%Y-%m-%d %H:%M:%S")
                    if self.zendure_local_api_last_attempt_epoch is not None else "-"
                ),
                "zendure_local_api_last_attempt_age_s": (
                    round(max(0.0, time.monotonic() - self.zendure_local_api_last_attempt_monotonic), 3)
                    if self.zendure_local_api_last_attempt_monotonic is not None else None
                ),
                "zendure_local_api_last_success_time": (
                    datetime.fromtimestamp(self.zendure_local_api_last_success_epoch).strftime("%Y-%m-%d %H:%M:%S")
                    if self.zendure_local_api_last_success_epoch is not None else "-"
                ),
                "zendure_local_api_last_success_age_s": api_success_age,
                "zendure_local_api_snapshot_valid": self.zendure_local_api_snapshot_valid,
                "zendure_local_api_identity_status": self.zendure_local_api_identity_status,
                "zendure_local_api_snapshot_stale": api_snapshot_stale,
                "zendure_local_api_snapshot_stale_after_s": self.zendure_local_api_snapshot_stale_after_s,
                "zendure_local_api_request_duration_ms": self.zendure_local_api_last_request_duration_ms,
                "zendure_local_api_snapshot_apply_ms": self.zendure_local_api_snapshot_apply_ms,
                "zendure_local_api_consecutive_errors": self.zendure_local_api_consecutive_errors,
                "zendure_local_api_backoff_remaining_s": self.zendure_local_api_backoff_remaining_s,
                "zendure_local_api_latest_error_code": self.zendure_local_api_latest_error_code,
                "zendure_local_api_parse_warning_count": self.zendure_local_api_parse_warning_count,
                "last_sma_battery_update_time": self.last_sma_battery_update_time,
                "last_sma_battery_update_age_seconds": primary_storage_age_seconds(),
                "primary_storage_data_available": self.primary_storage_data_available,
                "primary_storage_source_profile": self.primary_storage_source_profile,
                "primary_storage_source_type": self.primary_storage_source_type,
                "primary_storage_template_id": self.primary_storage_template_id,
                "primary_storage_endpoint": self.primary_storage_endpoint,
                "primary_storage_unit_id": self.primary_storage_unit_id,
                "primary_storage_source_health": self.primary_storage_source_health,
                "primary_storage_last_poll_ok": self.primary_storage_last_poll_ok,
                "primary_storage_last_attempt_epoch": self.primary_storage_last_attempt_epoch,
                "primary_storage_last_success_epoch": self.primary_storage_last_success_epoch,
                "primary_storage_consecutive_failures": self.primary_storage_consecutive_failures,
                "primary_storage_connect_count": self.primary_storage_connect_count,
                "primary_storage_request_count": self.primary_storage_request_count,
                "primary_storage_error_count": self.primary_storage_error_count,
                "primary_storage_request_duration_ms": self.primary_storage_request_duration_ms,
                "primary_storage_last_error_code": self.primary_storage_last_error_code,
                "primary_storage_current_discharge_floor_supported": self.primary_storage_current_discharge_floor_supported,
                "primary_storage_current_discharge_floor_soc_percent": self.primary_storage_current_discharge_floor_soc_percent,
                "primary_storage_current_discharge_floor_source": self.primary_storage_current_discharge_floor_source,
                "primary_storage_current_discharge_floor_last_poll_ok": self.primary_storage_current_discharge_floor_last_poll_ok,
                "primary_storage_current_discharge_floor_last_error_code": self.primary_storage_current_discharge_floor_last_error_code,
                "primary_storage_current_discharge_floor_age_seconds": self.primary_storage_current_discharge_floor_age_seconds,
                "primary_storage_current_discharge_floor_fresh": self.primary_storage_current_discharge_floor_fresh,
                "primary_storage_current_discharge_floor_valid": self.primary_storage_current_discharge_floor_valid,
                "primary_storage_usable_soc_percent": self.primary_storage_usable_soc_percent,
                "primary_storage_usable_soc_valid": self.primary_storage_usable_soc_valid,
                "last_zendure_power_update_time": self.last_zendure_power_update_time,
                "last_zendure_power_update_age_seconds": int(age) if (age := self.selected_ac_power_age(now_epoch=now_epoch, now_monotonic=now_monotonic)) is not None else None,
                "battery_soc": self.battery_soc,
                "soc_available": self.soc_available,
                "soc_fresh": self.soc_fresh,
                "soc_valid": self.soc_valid,
                "soc_used_for_control": self.soc_used_for_control,
                "soc_age_seconds": self.soc_age_seconds,
                "soc_validity_reason": self.soc_validity_reason,
                "mqtt_command_path_available": self.mqtt_command_path_available,
                "mqtt_command_path_fresh": self.mqtt_command_path_fresh,
                "mqtt_command_path_valid": self.mqtt_command_path_valid,
                "mqtt_command_path_used_for_control": self.mqtt_command_path_used_for_control,
                "mqtt_command_path_age_seconds": self.mqtt_command_path_age_seconds,
                "mqtt_command_path_validity_reason": self.mqtt_command_path_validity_reason,
                "control_required_sources": list(self.control_required_sources),
                "control_missing_required_sources": list(self.control_missing_required_sources),
                "control_data_quality": self.control_data_quality,
                "night_discharge_stop_soc_percent": self.night_discharge_stop_soc_percent,
                "night_discharge_stop_reason": self.night_discharge_stop_reason,
                "mqtt_battery_soc": self.mqtt_battery_soc,
                "local_api_soc": self.local_api_soc,
                "zendure_soc_property_observations": self.zendure_soc_property_observations(now_monotonic),
                "local_api_electric_level": self.local_api_electric_level,
                "local_api_pack_soc_level": self.local_api_pack_soc_level,
                "zendure_telemetry_source": self.zendure_telemetry_source,
                "zendure_local_api_fallback_active": self.zendure_local_api_fallback_active,
                "current_battery_temperature_c": self.current_battery_temperature_c,
                "highest_battery_temperature_c": self.highest_battery_temperature_c,
                "highest_battery_temperature_time": self.highest_battery_temperature_time,
                "lowest_battery_temperature_c": self.lowest_battery_temperature_c,
                "lowest_battery_temperature_time": self.lowest_battery_temperature_time,
                "zendure_pack_temperatures": list(self.zendure_pack_temperatures),
                "zendure_battery_details": list(self.zendure_battery_details.values()),
                "zendure_pack_property_observations": self.zendure_pack_property_observations(now_monotonic),
                "zendure_http_pack_inventory_current": self._http_pack_inventory_current_locked(now_monotonic),
                "zendure_http_pack_inventory_complete": self._http_pack_inventory_complete and self._http_pack_inventory_current_locked(now_monotonic),
                "zendure_pack_inventory_rejected_count": self.zendure_pack_inventory_rejected_count,
                "zendure_mqtt_topic_inventory_evictions": self.zendure_mqtt_topic_inventory_evictions,
                "sma_battery_power": self.sma_battery_power,
                "sma_battery_display_power": self.sma_battery_display_power,
                "sma_battery_soc": self.sma_battery_soc,
                "sma_battery_capacity_kwh": self.sma_battery_capacity_kwh,
                "sma_battery_discharge_power": self.sma_battery_discharge_power,
                "second_battery_data_available": self.second_battery_data_available,
                "second_battery_data_fresh": self.second_battery_data_fresh,
                "second_battery_data_valid": self.second_battery_data_valid,
                "second_battery_data_used_for_control": self.second_battery_data_used_for_control,
                "second_battery_data_age_seconds": self.second_battery_data_age_seconds,
                "second_battery_validity_reason": self.second_battery_validity_reason,
                "evcc_data_available": self.evcc_data_available,
                "sma_energy_meter_enabled": self.sma_energy_meter_enabled,
                "sma_energy_meter_running": self.sma_energy_meter_running,
                "sma_energy_meter_power_w": self.sma_energy_meter_power_w,
                "sma_energy_meter_consumption_power_w": self.sma_energy_meter_consumption_power_w,
                "sma_energy_meter_feedin_power_w": self.sma_energy_meter_feedin_power_w,
                "sma_energy_meter_last_update_age_seconds": age_seconds(self.sma_energy_meter_last_epoch),
                "sma_energy_meter_susy_id": self.sma_energy_meter_susy_id,
                "sma_energy_meter_serial_number": self.sma_energy_meter_serial_number,
                "sma_energy_meter_packet_count": self.sma_energy_meter_packet_count,
                "sma_energy_meter_decode_count": self.sma_energy_meter_decode_count,
                "sma_energy_meter_ignored_count": self.sma_energy_meter_ignored_count,
                "sma_energy_meter_error_count": self.sma_energy_meter_error_count,
                "sma_energy_meter_last_error": self.sma_energy_meter_last_error,
                "sma_energy_meter_group": self.sma_energy_meter_group,
                "sma_energy_meter_port": self.sma_energy_meter_port,
                "sma_energy_meter_interface": self.sma_energy_meter_interface,
                "sma_energy_meter_resolved_interface_ip": self.sma_energy_meter_resolved_interface_ip,
                "sma_energy_meter_configured_susy_id": self.sma_energy_meter_configured_susy_id,
                "sma_energy_meter_configured_serial": self.sma_energy_meter_configured_serial,
                "sma_energy_meter_selected_device_key": self.sma_energy_meter_selected_device_key,
                "sma_energy_meter_selected_device_matched": self.sma_energy_meter_selected_device_matched,
                "sma_energy_meter_detected_device_count": self.sma_energy_meter_detected_device_count,
                "sma_energy_meter_devices_json": self.sma_energy_meter_devices_json,
                "sma_energy_meter_socket_mode": self.sma_energy_meter_socket_mode,
                "sma_energy_meter_effective_socket_mode": self.sma_energy_meter_effective_socket_mode,
                "sma_energy_meter_bind_address": self.sma_energy_meter_bind_address,
                "sma_energy_meter_bind_mode": self.sma_energy_meter_bind_mode,
                "sma_energy_meter_reuseaddr_enabled": self.sma_energy_meter_reuseaddr_enabled,
                "sma_energy_meter_reuseport_requested": self.sma_energy_meter_reuseport_requested,
                "sma_energy_meter_reuseport_supported": self.sma_energy_meter_reuseport_supported,
                "sma_energy_meter_reuseport_enabled": self.sma_energy_meter_reuseport_enabled,
                "sma_energy_meter_reuseport_error": self.sma_energy_meter_reuseport_error,
                "sma_energy_meter_multicast_if_set": self.sma_energy_meter_multicast_if_set,
                "sma_energy_meter_packet_rate_per_min": self.sma_energy_meter_packet_rate_per_min,
                "sma_energy_meter_packet_gap_warn_s": self.sma_energy_meter_packet_gap_warn_s,
                "sma_energy_meter_last_packet_gap_s": self.sma_energy_meter_last_packet_gap_s,
                "sma_energy_meter_max_packet_gap_s": self.sma_energy_meter_max_packet_gap_s,
                "sma_energy_meter_last_large_gap_s": self.sma_energy_meter_last_large_gap_s,
                "sma_energy_meter_last_large_gap_age_seconds": self.sma_energy_meter_last_large_gap_age_seconds,
                "rest_surplus_harvest_active": self.rest_surplus_harvest_active,
                "rest_surplus_harvest_eligible": self.rest_surplus_harvest_eligible,
                "rest_surplus_harvest_reason": self.rest_surplus_harvest_reason,
                "rest_surplus_harvest_block_reason": self.rest_surplus_harvest_block_reason,
                "rest_surplus_harvest_profile": self.rest_surplus_harvest_profile,
                "harvest_season_requested": self.harvest_season_requested,
                "harvest_season_effective": self.harvest_season_effective,
                "harvest_profile_confirm_s": self.harvest_profile_confirm_s,
                "harvest_s3_applicability": self.harvest_s3_applicability,
                "harvest_s3_override_reason": self.harvest_s3_override_reason,
                "rest_surplus_entry_progress_s": round(float(self.rest_surplus_entry_progress_s or 0.0), 1),
                "rest_surplus_hold_remaining_s": round(float(self.rest_surplus_hold_remaining_s or 0.0), 1),
                "rest_surplus_exit_reason": self.rest_surplus_exit_reason,
                "second_battery_charge_pressure_w": round(float(self.second_battery_charge_pressure_w or 0.0), 1),
                "second_battery_charge_saturation_threshold_w": round(float(self.second_battery_charge_saturation_threshold_w or 0.0), 1),
                "rest_surplus_export_w": round(float(self.rest_surplus_export_w or 0.0), 1),
                "harvest_primary_floor_w": round(float(self.harvest_primary_floor_w or 0.0), 1),
                "harvest_primary_restart_w": round(float(self.harvest_primary_restart_w or 0.0), 1),
                "harvest_primary_near_limit_w": round(float(self.harvest_primary_near_limit_w or 0.0), 1),
                "harvest_primary_target_share": round(float(self.harvest_primary_target_share or 0.0), 3),
                "harvest_primary_required_w": round(float(self.harvest_primary_required_w or 0.0), 1),
                "harvest_primary_share_reserve_w": round(float(self.harvest_primary_share_reserve_w or 0.0), 1),
                "harvest_candidate_raw_w": round(float(self.harvest_candidate_raw_w or 0.0), 1),
                "harvest_candidate_after_primary_w": round(float(self.harvest_candidate_after_primary_w or 0.0), 1),
                "harvest_target_semantics": self.harvest_target_semantics,
                "harvest_reference_charge_w": round(float(self.harvest_reference_charge_w or 0.0), 1),
                "harvest_reference_charge_source": self.harvest_reference_charge_source,
                "harvest_reference_charge_confidence": self.harvest_reference_charge_confidence,
                "harvest_reference_charge_age_s": (
                    None if self.harvest_reference_charge_age_s is None
                    else round(float(self.harvest_reference_charge_age_s), 1)
                ),
                "harvest_reference_charge_valid": self.harvest_reference_charge_valid,
                "harvest_reference_fallback_reason": self.harvest_reference_fallback_reason,
                "harvest_profile_reserve_w": round(float(self.harvest_profile_reserve_w or 0.0), 1),
                "harvest_candidate_delta_w": round(float(self.harvest_candidate_delta_w or 0.0), 1),
                "harvest_candidate_absolute_w": round(float(self.harvest_candidate_absolute_w or 0.0), 1),
                "harvest_input_time_skew_s": (
                    None if self.harvest_input_time_skew_s is None
                    else round(float(self.harvest_input_time_skew_s), 1)
                ),
                "harvest_network_target_w": round(float(self.harvest_network_target_w or 0.0), 1),
                "harvest_total_available_charge_w": round(float(self.harvest_total_available_charge_w or 0.0), 1),
                "harvest_primary_share_target_w": round(float(self.harvest_primary_share_target_w or 0.0), 1),
                "harvest_zendure_share_target_w": round(float(self.harvest_zendure_share_target_w or 0.0), 1),
                "harvest_export_capture_target_w": round(float(self.harvest_export_capture_target_w or 0.0), 1),
                "harvest_target_selected_by": self.harvest_target_selected_by,
                "harvest_calculation_branch": self.harvest_calculation_branch,
                "harvest_entry_min_export_w": round(float(self.harvest_entry_min_export_w or 0.0), 1),
                "harvest_command_path_eligible": self.harvest_command_path_eligible,
                "harvest_command_path_block_reason": self.harvest_command_path_block_reason,
                "harvest_limiter_reason": self.harvest_limiter_reason,
                "harvest_capacity_mode": self.harvest_capacity_mode,
                "primary_remaining_capacity_kwh": None if self.primary_remaining_capacity_kwh is None else round(float(self.primary_remaining_capacity_kwh), 3),
                "zendure_remaining_capacity_kwh": None if self.zendure_remaining_capacity_kwh is None else round(float(self.zendure_remaining_capacity_kwh), 3),
                **({"zendure_mqtt_topic_groups_json": self.zendure_mqtt_topic_groups_json(now_monotonic)}
                   if include_mqtt_topic_groups else {}),
                "graph_history": list(self.graph_history),
                "event_history": list(self.event_history),
                "mqtt_topic_diagnostics": list(self.mqtt_topic_diagnostics),
            }
