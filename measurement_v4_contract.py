# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 Eduard Fuchs <info@eduardfuchs.de>
#
# ZEC-MEASUREMENT-V4 contract constants.

MEASUREMENT_SCHEMA_NAME = "ZEC-MEASUREMENT-V4"
MEASUREMENT_SCHEMA_VERSION = 4

import hashlib
from typing import Dict, List

STANDARD_HEADER: List[str] = [
    "schema_version",
    "cycle_index",
    "measurement_time_utc",
    "measurement_epoch_ms",
    "cycle_duration_ms",
    "config_control_hash",
    "operating_mode",
    "operating_mode_duration_s",
    "control_intent",
    "control_input_valid",
    "control_missing_required_source_mask",
    "control_missing_required_source_count",
    "safe_state_active",
    "safe_state_reason",
    "night_window_active",
    "control_night_reserve_active",
    "control_night_exit_neutralized",
    "fixed_mode_active",
    "manual_stop_active",
    "grid_power_raw_w",
    "grid_power_w",
    "grid_power_valid",
    "grid_power_fresh",
    "grid_power_age_s",
    "grid_power_source",
    "pv_power_w",
    "pv_power_valid",
    "pv_power_fresh",
    "pv_power_age_s",
    "pv_power_source",
    "house_power_w",
    "house_power_valid",
    "house_power_fresh",
    "house_power_age_s",
    "house_power_source",
    "zendure_unit_count",
    "zendure_power_raw_w",
    "zendure_actual_power_w",
    "zendure_actual_power_valid",
    "zendure_actual_power_fresh",
    "zendure_actual_power_age_s",
    "zendure_actual_power_source",
    "zendure_raw_pack_input_w",
    "zendure_raw_grid_input_w",
    "zendure_raw_output_home_w",
    "zendure_raw_output_pack_w",
    "zendure_raw_grid_off_w",
    "zendure_raw_solar_input_w",
    "zendure_grid_signed_power_w",
    "zendure_battery_signed_power_w",
    "zendure_battery_charge_power_w",
    "zendure_battery_discharge_power_w",
    "zendure_offgrid_power_w",
    "zendure_offgrid_active",
    "zendure_power_balance_residual_w",
    "zendure_soc_raw_percent",
    "zendure_soc_percent",
    "control_soc_percent",
    "zendure_soc_valid",
    "zendure_soc_fresh",
    "zendure_soc_age_s",
    "zendure_soc_source",
    "zendure_headunit_temp_c",
    "zendure_headunit_temp_valid",
    "zendure_headunit_temp_age_s",
    "zendure_headunit_temp_source",
    "zendure_battery_temp_max_c",
    "zendure_battery_temp_min_c",
    "zendure_battery_temp_pack_count",
    "zendure_battery_temp_max_pack_id",
    "zendure_battery_temp_valid",
    "zendure_battery_temp_age_s",
    "zendure_battery_temp_source",
    "zendure_mqtt_status",
    "zendure_mqtt_live_confirmed",
    "zendure_mqtt_critical_data_age_s",
    "zendure_mqtt_missing_group_mask",
    "zendure_mqtt_missing_group_count",
    "zendure_mqtt_stale_group_mask",
    "zendure_mqtt_stale_group_count",
    "zendure_mqtt_retained_only",
    "zendure_mqtt_after_broker_restart",
    "zendure_local_api_snapshot_sequence",
    "zendure_local_api_success_sequence",
    "zendure_local_api_new_success_applied",
    "zendure_local_api_last_success_age_s",
    "zendure_local_api_snapshot_valid",
    "zendure_local_api_snapshot_stale",
    "zendure_local_api_request_duration_ms",
    "zendure_local_api_snapshot_apply_ms",
    "second_battery_power_raw_w",
    "second_battery_power_w",
    "second_battery_power_valid",
    "second_battery_power_fresh",
    "second_battery_power_age_s",
    "second_battery_soc_percent",
    "second_battery_soc_valid",
    "second_battery_soc_fresh",
    "second_battery_soc_age_s",
    "second_battery_source",
    "primary_discharge_floor_supported",
    "primary_discharge_floor_soc_percent",
    "primary_discharge_floor_valid",
    "primary_discharge_floor_fresh",
    "primary_discharge_floor_age_s",
    "primary_discharge_floor_source",
    "primary_usable_soc_percent",
    "primary_usable_soc_valid",
    "scenario_grid_without_zendure_w",
    "scenario_grid_without_zendure_valid",
    "scenario_grid_without_zendure_source",
    "scenario_effective_surplus_w",
    "scenario_effective_surplus_valid",
    "control_grid_power_w",
    "control_grid_power_smoothed_w",
    "control_grid_power_smoothed_valid",
    "control_effective_export_w",
    "control_effective_export_valid",
    "rest_surplus_harvest_active",
    "rest_surplus_harvest_eligible",
    "rest_surplus_harvest_reason",
    "rest_surplus_harvest_block_reason",
    "rest_surplus_harvest_profile",
    "harvest_season_requested",
    "harvest_season_effective",
    "harvest_profile_confirm_s",
    "harvest_s3_applicability",
    "harvest_s3_override_reason",
    "rest_surplus_entry_progress_s",
    "rest_surplus_hold_remaining_s",
    "rest_surplus_exit_reason",
    "second_battery_charge_pressure_w",
    "second_battery_charge_saturation_threshold_w",
    "rest_surplus_export_w",
    "harvest_primary_floor_w",
    "harvest_primary_restart_w",
    "harvest_primary_near_limit_w",
    "harvest_primary_target_share",
    "harvest_primary_required_w",
    "harvest_primary_share_reserve_w",
    "harvest_candidate_raw_w",
    "harvest_candidate_after_primary_w",
    "harvest_target_semantics",
    "harvest_reference_charge_w",
    "harvest_reference_charge_source",
    "harvest_reference_charge_confidence",
    "harvest_reference_charge_age_s",
    "harvest_reference_charge_valid",
    "harvest_reference_fallback_reason",
    "harvest_profile_reserve_w",
    "harvest_candidate_delta_w",
    "harvest_candidate_absolute_w",
    "harvest_input_time_skew_s",
    "harvest_network_target_w",
    "harvest_total_available_charge_w",
    "harvest_primary_share_target_w",
    "harvest_zendure_share_target_w",
    "harvest_export_capture_target_w",
    "harvest_target_selected_by",
    "harvest_calculation_branch",
    "harvest_entry_min_export_w",
    "harvest_command_path_eligible",
    "harvest_command_path_block_reason",
    "harvest_limiter_reason",
    "harvest_capacity_mode",
    "fast_capture_mode",
    "fast_capture_active",
    "fast_capture_primary_state",
    "fast_capture_block_reason",
    "fast_capture_baseline_target_w",
    "fast_capture_desired_overlay_w",
    "fast_capture_overlay_w",
    "fast_capture_combined_target_w",
    "fast_capture_primary_reserve_w",
    "fast_capture_full_idle_progress_s",
    "fast_capture_observation_dt_s",
    "fast_capture_observation_distinct",
    "fast_capture_attack_limited",
    "fast_capture_release_limited",
    "fast_capture_forced_zero_reason",
    "fast_capture_activation_count",
    "fast_capture_forced_zero_count",
    "fast_capture_effective_zendure_limit_w",
    "fast_capture_primary_max_charge_w",
    "primary_remaining_capacity_kwh",
    "zendure_remaining_capacity_kwh",
    "control_deadband_active",
    "control_cross_charge_detected",
    "control_cross_charge_limited",
    "control_mode_change_lock_active",
    "target_raw_w",
    "target_filtered_w",
    "target_step_limited_w",
    "target_limited_w",
    "target_final_w",
    "target_final_reason",
    "target_changed_by_deadband",
    "target_changed_by_smoothing",
    "target_changed_by_step_limit",
    "target_changed_by_soc_limit",
    "target_changed_by_power_limit",
    "target_changed_by_cross_charge",
    "target_changed_by_mode",
    "target_changed_by_safe_state",
    "command_action",
    "command_requested_w",
    "command_sent_w",
    "command_effective_w",
    "command_sent_flag",
    "command_suppressed_reason",
    "command_mqtt_connected",
    "command_mqtt_success",
    "command_delta_w",
    "command_lifecycle_state",
    "command_desired_sequence_id",
    "command_desired_intent",
    "command_desired_smart_mode",
    "command_desired_ac_mode",
    "command_desired_input_limit_w",
    "command_desired_output_limit_w",
    "command_desired_signed_target_w",
    "command_desired_reason",
    "command_desired_safety_relevant",
    "command_publish_event",
    "command_publish_fields",
    "command_publish_event_id",
    "command_publish_epoch_s",
    "command_state_gate_state",
    "command_state_retry_remaining_s",
    "command_neutralization_episode_id",
    "command_readback_matches_desired",
    "command_readback_mismatch_fields",
    "command_late_effect_guard_active",
    "command_late_effect_guard_previous_intent",
    "command_late_effect_guard_pending_intent",
    "command_late_effect_guard_pending_target_w",
    "command_late_effect_guard_duration_s",
    "command_late_effect_guard_reason",
    "command_late_effect_guard_activation_count",
    "command_late_effect_guard_blocked_command_count",
    "command_ac_mode_change_count",
    "physical_power_direction_change_count",
    "charge_acceptance_state",
    "charge_acceptance_reason",
    "command_effect_reference_w",
    "command_effect_category",
    "command_effect_reason",
    "command_effect_confirmed",
    "command_effect_confirmed_time",
    "command_neutralization_active",
    "command_neutralization_reason",
    "command_mismatch_resolution",
    "zendure_command_smart_mode",
    "zendure_command_ac_mode",
    "zendure_command_input_limit_w",
    "zendure_command_output_limit_w",
    "zendure_device_inverse_max_power_w",
    "zendure_device_inverse_max_power_source",
    "zendure_device_inverse_max_power_age_s",
    "zendure_device_charge_max_limit_w",
    "zendure_grid_off_mode",
    "zendure_flash_protection_active",
    "zendure_flash_protection_reason",
    "zendure_command_state_complete",
    "zendure_command_state_reason",
    "zendure_command_state_source",
    "zendure_power_observation_direction",
    "zendure_power_observation_confidence",
    "zendure_power_observation_signed_w",
    "zendure_power_observation_magnitude_w",
    "zendure_power_observation_age_s",
    "zendure_power_observation_reason",
    "command_uncertain_mqtt_active",
    "command_uncertain_mqtt_status",
    "command_not_effective_active",
    "command_not_effective_duration_s",
    "command_resync_count",
    "command_resync_reason",
]

# Fields added by RC11 for the command lifecycle and independent power
# observation.
RC11_COMMAND_LIFECYCLE_FIELDS = {
    "command_lifecycle_state",
    "command_desired_sequence_id",
    "command_desired_intent",
    "command_desired_ac_mode",
    "command_desired_input_limit_w",
    "command_desired_output_limit_w",
    "command_desired_signed_target_w",
    "command_desired_reason",
    "command_desired_safety_relevant",
    "command_publish_event",
    "command_publish_fields",
    "command_effect_confirmed",
    "command_effect_confirmed_time",
    "command_neutralization_active",
    "command_neutralization_reason",
    "zendure_power_observation_direction",
    "zendure_power_observation_confidence",
    "zendure_power_observation_signed_w",
    "zendure_power_observation_magnitude_w",
    "zendure_power_observation_age_s",
    "zendure_power_observation_reason",
    "zendure_raw_pack_input_w",
    "zendure_raw_grid_input_w",
    "zendure_raw_output_home_w",
    "zendure_raw_output_pack_w",
}

# RC13 makes actual publish batches and the command-state gate unambiguous.
RC13_COMMAND_SAFETY_FIELDS = {
    "command_publish_event_id",
    "command_publish_epoch_s",
    "command_state_gate_state",
    "command_state_retry_remaining_s",
    "command_neutralization_episode_id",
}

# RC14 makes the high-SOC acceptance decision directly reproducible from V4.
RC14_HIGH_SOC_ACCEPTANCE_FIELDS = {
    "charge_acceptance_state",
    "charge_acceptance_reason",
    "command_effect_reference_w",
}

# RC18 moves the local Zendure API out of the synchronous rule cycle and
# records only the eight cycle-relevant snapshot/apply values.
RC18_ASYNC_LOCAL_API_FIELDS = {
    "zendure_local_api_snapshot_sequence",
    "zendure_local_api_success_sequence",
    "zendure_local_api_new_success_applied",
    "zendure_local_api_last_success_age_s",
    "zendure_local_api_snapshot_valid",
    "zendure_local_api_snapshot_stale",
    "zendure_local_api_request_duration_ms",
    "zendure_local_api_snapshot_apply_ms",
}

# RC17 separates strategic share allocation from physical export capture and
# makes the 0-W network target directly reproducible.
RC17_HARVEST_ZERO_GRID_TARGET_FIELDS = {
    "harvest_network_target_w",
    "harvest_total_available_charge_w",
    "harvest_primary_share_target_w",
    "harvest_zendure_share_target_w",
    "harvest_export_capture_target_w",
    "harvest_target_selected_by",
    "harvest_calculation_branch",
    "harvest_entry_min_export_w",
    "harvest_command_path_eligible",
    "harvest_command_path_block_reason",
}

# RC16 makes the SMA_FULL_OR_IDLE absolute-target calculation directly
# reproducible and exposes its independent physical reference/fallback.
RC16_RCB_ABSOLUTE_TARGET_FIELDS = {
    "harvest_target_semantics",
    "harvest_reference_charge_w",
    "harvest_reference_charge_source",
    "harvest_reference_charge_confidence",
    "harvest_reference_charge_age_s",
    "harvest_reference_charge_valid",
    "harvest_reference_fallback_reason",
    "harvest_profile_reserve_w",
    "harvest_candidate_delta_w",
    "harvest_candidate_absolute_w",
    "harvest_input_time_skew_s",
}

# RC15 separates local publish history from read-back and adds the narrowly
# scoped late-effect guard plus measurable wear/reaction counters.
RC15_PUBLISH_READBACK_GUARD_FIELDS = {
    "command_readback_matches_desired",
    "command_readback_mismatch_fields",
    "command_late_effect_guard_active",
    "command_late_effect_guard_previous_intent",
    "command_late_effect_guard_pending_intent",
    "command_late_effect_guard_pending_target_w",
    "command_late_effect_guard_duration_s",
    "command_late_effect_guard_reason",
    "command_late_effect_guard_activation_count",
    "command_late_effect_guard_blocked_command_count",
    "command_ac_mode_change_count",
    "physical_power_direction_change_count",
    "zendure_device_inverse_max_power_source",
    "zendure_device_inverse_max_power_age_s",
}

# RC12 adds the verified smartMode/command read-back contract and separates
# grid-side, battery-side and off-grid power boundaries.
RC12_COMMAND_CONTRACT_FIELDS = {
    "command_desired_smart_mode",
    "command_mismatch_resolution",
    "zendure_command_smart_mode",
    "zendure_command_ac_mode",
    "zendure_command_input_limit_w",
    "zendure_command_output_limit_w",
    "zendure_device_inverse_max_power_w",
    "zendure_device_charge_max_limit_w",
    "zendure_grid_off_mode",
    "zendure_flash_protection_active",
    "zendure_flash_protection_reason",
    "zendure_command_state_complete",
    "zendure_command_state_reason",
    "zendure_command_state_source",
    "zendure_raw_grid_off_w",
    "zendure_raw_solar_input_w",
    "zendure_grid_signed_power_w",
    "zendure_battery_signed_power_w",
    "zendure_battery_charge_power_w",
    "zendure_battery_discharge_power_w",
    "zendure_offgrid_power_w",
    "zendure_offgrid_active",
    "zendure_power_balance_residual_w",
}

V17_FAST_CAPTURE_FIELDS = {
    "fast_capture_mode",
    "fast_capture_active",
    "fast_capture_primary_state",
    "fast_capture_block_reason",
    "fast_capture_baseline_target_w",
    "fast_capture_desired_overlay_w",
    "fast_capture_overlay_w",
    "fast_capture_combined_target_w",
    "fast_capture_primary_reserve_w",
    "fast_capture_full_idle_progress_s",
    "fast_capture_observation_dt_s",
    "fast_capture_observation_distinct",
    "fast_capture_attack_limited",
    "fast_capture_release_limited",
    "fast_capture_forced_zero_reason",
    "fast_capture_activation_count",
    "fast_capture_forced_zero_count",
    "fast_capture_effective_zendure_limit_w",
    "fast_capture_primary_max_charge_w",
}

V16_1_SMA_DISCHARGE_FLOOR_FIELDS = {
    "primary_discharge_floor_supported",
    "primary_discharge_floor_soc_percent",
    "primary_discharge_floor_valid",
    "primary_discharge_floor_fresh",
    "primary_discharge_floor_age_s",
    "primary_discharge_floor_source",
    "primary_usable_soc_percent",
    "primary_usable_soc_valid",
}

# S3 diagnostics are additive to the current V4 schema only.  No historic
# RC format may acquire these fields by accident.
V17_S3_DIAGNOSTIC_FIELDS = {
    "harvest_season_requested", "harvest_season_effective",
    "harvest_profile_confirm_s", "harvest_s3_applicability",
    "harvest_s3_override_reason",
}

# Preserve the exact published V18.3.0 contract and extend only the current
# development header. The earlier protection-only contract stays scalar-only.
V18_3_STANDARD_HEADER: List[str] = list(STANDARD_HEADER)
P0_PROTECTION_BOOL_FIELDS = (
    "protection_demand_configuration_usable", "protection_demand_current",
    "protection_critical_need_seen", "protection_care_attention_required",
    "protection_manual_attention_required",
)
P0_PROTECTION_NUMBER_FIELDS = (
    "protection_demand_soc_percent", "protection_care_threshold_target_soc",
    "protection_care_episode_target_soc", "protection_manual_requested_signed_w",
    "protection_manual_config_bounded_signed_w", "protection_manual_target_soc",
    "protection_observed_ac_signed_w", "protection_manual_counterflow_primary_signed_w",
    "protection_manual_counterflow_significant_w",
)
P0_PROTECTION_TEXT_FIELDS = (
    "protection_demand_mode", "protection_demand_soc_limit_state",
    "protection_care_threshold_need", "protection_care_episode_need",
    "protection_manual_demand", "protection_care_execution_status",
    "protection_care_execution_reason", "protection_manual_execution_status",
    "protection_manual_execution_reason", "protection_manual_counterflow_status",
    "protection_manual_counterflow_reason", "protection_incident_persistence",
)
P0_PROTECTION_FIELDS = list(P0_PROTECTION_BOOL_FIELDS + P0_PROTECTION_NUMBER_FIELDS + P0_PROTECTION_TEXT_FIELDS)
P0_PRE_COMMAND_TRUTH_STANDARD_HEADER = V18_3_STANDARD_HEADER + P0_PROTECTION_FIELDS
# Local dispatch evidence is needed in both logging profiles. The opaque
# session identifier qualifies process-local event and generation counters.
COMMAND_TRUTH_FIELDS = ["command_dispatch_session_id", "command_dispatch_truth",
                        "command_dispatch_records_json"]
P0_PRE_ISSUED_OBSERVATION_STANDARD_HEADER = P0_PRE_COMMAND_TRUTH_STANDARD_HEADER + COMMAND_TRUTH_FIELDS
COMMAND_ISSUED_OBSERVATION_FIELDS = ["command_issued_observations_json"]

# Derived export-only column; original V4 header and raw scalars stay intact.
COMMAND_EXPORT_EVIDENCE_FIELD = "command_export_evidence_status"
COMMAND_EXPORT_SOURCE_FIELDS = frozenset(COMMAND_TRUTH_FIELDS + COMMAND_ISSUED_OBSERVATION_FIELDS + [
    "command_sent_w", "command_effective_w", "command_desired_signed_target_w", "command_publish_event_id",
])


def command_export_evidence_status(row, source_fields):
    """Classify presence only. RECORDED_UNVALIDATED never asserts effect."""
    fields = set(source_fields)
    required = set(COMMAND_TRUTH_FIELDS)
    if not fields.intersection(required | set(COMMAND_ISSUED_OBSERVATION_FIELDS)):
        return "LEGACY_UNBOUND" if fields.intersection(COMMAND_EXPORT_SOURCE_FIELDS) else "NOT_INSTRUMENTED"
    if not required.issubset(fields):
        return "INCOMPLETE_INSTRUMENTED_SCHEMA"
    if not row.get("command_dispatch_session_id") or not row.get("command_dispatch_truth"):
        return "MISSING_EVIDENCE"
    return "RECORDED_UNVALIDATED"

STANDARD_HEADER = P0_PRE_ISSUED_OBSERVATION_STANDARD_HEADER + COMMAND_ISSUED_OBSERVATION_FIELDS

# Historical RC header contracts must stay byte/column compatible.  New
# V16.1 diagnostic capability fields and V17 Fast Capture evidence belong only
# to the current V4 header and must not leak into reconstructed RC17-and-earlier schemas.
RC17_STANDARD_HEADER: List[str] = [
    field for field in V18_3_STANDARD_HEADER
    if field not in RC18_ASYNC_LOCAL_API_FIELDS
    and field not in V16_1_SMA_DISCHARGE_FLOOR_FIELDS
    and field not in V17_FAST_CAPTURE_FIELDS
    and field not in V17_S3_DIAGNOSTIC_FIELDS
]
RC16_STANDARD_HEADER: List[str] = [
    field for field in RC17_STANDARD_HEADER if field not in RC17_HARVEST_ZERO_GRID_TARGET_FIELDS
]
RC15_STANDARD_HEADER: List[str] = [
    field for field in RC16_STANDARD_HEADER if field not in RC16_RCB_ABSOLUTE_TARGET_FIELDS
]
RC14_STANDARD_HEADER: List[str] = [
    field for field in RC15_STANDARD_HEADER if field not in RC15_PUBLISH_READBACK_GUARD_FIELDS
]
RC13_STANDARD_HEADER: List[str] = [
    field for field in RC14_STANDARD_HEADER if field not in RC14_HIGH_SOC_ACCEPTANCE_FIELDS
]
RC12_STANDARD_HEADER: List[str] = [
    field for field in RC13_STANDARD_HEADER if field not in RC13_COMMAND_SAFETY_FIELDS
]
RC11_STANDARD_HEADER: List[str] = [
    field for field in RC12_STANDARD_HEADER if field not in RC12_COMMAND_CONTRACT_FIELDS
]
RC10_STANDARD_HEADER: List[str] = [
    field for field in RC11_STANDARD_HEADER if field not in RC11_COMMAND_LIFECYCLE_FIELDS
]

EXTENDED_FIELDS: List[str] = [
    "zendure_pack_temperatures_json",
    "zendure_headunit_temperatures_json",
    "zendure_mqtt_group_status_json",
]

EXTENDED_HEADER: List[str] = STANDARD_HEADER + EXTENDED_FIELDS
P0_PRE_COMMAND_TRUTH_EXTENDED_HEADER = P0_PRE_COMMAND_TRUTH_STANDARD_HEADER + EXTENDED_FIELDS
P0_PRE_ISSUED_OBSERVATION_EXTENDED_HEADER = P0_PRE_ISSUED_OBSERVATION_STANDARD_HEADER + EXTENDED_FIELDS
V18_3_EXTENDED_HEADER: List[str] = V18_3_STANDARD_HEADER + EXTENDED_FIELDS
RC17_EXTENDED_HEADER: List[str] = RC17_STANDARD_HEADER + EXTENDED_FIELDS
RC16_EXTENDED_HEADER: List[str] = RC16_STANDARD_HEADER + EXTENDED_FIELDS
RC15_EXTENDED_HEADER: List[str] = RC15_STANDARD_HEADER + EXTENDED_FIELDS
RC14_EXTENDED_HEADER: List[str] = RC14_STANDARD_HEADER + EXTENDED_FIELDS
RC13_EXTENDED_HEADER: List[str] = RC13_STANDARD_HEADER + EXTENDED_FIELDS
RC12_EXTENDED_HEADER: List[str] = RC12_STANDARD_HEADER + EXTENDED_FIELDS
RC11_EXTENDED_HEADER: List[str] = RC11_STANDARD_HEADER + EXTENDED_FIELDS
RC10_EXTENDED_HEADER: List[str] = RC10_STANDARD_HEADER + EXTENDED_FIELDS

OPERATING_MODE_VALUES = {
    "AUTO", "HOLD", "HOLD_DEADBAND", "NIGHT_DISCHARGE", "FIXED_CHARGE",
    "FIXED_DISCHARGE", "STOP_HOLD", "SAFE_STATE", "UNKNOWN",
}

CONTROL_INTENT_VALUES = {"CHARGE", "DISCHARGE", "NEUTRAL", "HOLD", "SAFE", "UNKNOWN"}

TARGET_FINAL_REASON_VALUES = {
    "AUTO_GRID_IMPORT", "AUTO_GRID_EXPORT", "DEADBAND", "NIGHT_BASE_DISCHARGE",
    "NIGHT_RESERVE_STOP", "NIGHT_WINDOW_ENDED_NEUTRALIZED", "FIXED_CHARGE",
    "FIXED_DISCHARGE", "MANUAL_STOP", "MIN_SOC_LIMIT", "MAX_SOC_LIMIT",
    "MAX_CHARGE_POWER_LIMIT", "MAX_DISCHARGE_POWER_LIMIT", "STEP_LIMIT", "SMOOTHING",
    "CROSS_CHARGE_REDUCED", "CROSS_CHARGE_BLOCKED", "REST_SURPLUS_HARVEST", "MISSING_REQUIRED_SOURCE",
    "GRID_STALE", "SOC_STALE", "ZENDURE_MQTT_STALE", "MQTT_DISCONNECTED",
    "SAFE_STATE", "UNKNOWN",
}

COMMAND_ACTION_VALUES = {"SENT", "SUPPRESSED", "FAILED", "NOT_REQUIRED", "UNKNOWN"}
COMMAND_SUPPRESSED_REASON_VALUES = {
    "NO_CHANGE", "MIN_COMMAND_CHANGE", "DEADBAND", "MODE_HOLD", "MQTT_DISCONNECTED",
    "INVALID_TARGET", "SAFE_STATE", "MISSING_REQUIRED_SOURCE", "UNKNOWN",
}

SOURCE_VALUES = {"SHELLY", "UNIMETER", "EVCC", "SMA", "ZENDURE_MQTT", "ZENDURE_HTTP", "ZENDURE_MIXED", "DERIVED", "CONFIG", "DISABLED", "UNKNOWN"}
SECOND_BATTERY_SOURCE_VALUES = {"EVCC_STANDARD", "EVCC_CUSTOM", "SMA", "DISABLED", "UNKNOWN"}

ZENDURE_MQTT_STATUS_VALUES = {
    "ZENDURE_MQTT_OK", "ZENDURE_MQTT_STALE", "ZENDURE_MQTT_PARTIAL_STALE",
    "ZENDURE_MQTT_RETAINED_ONLY", "ZENDURE_MQTT_NO_LIVE", "ZENDURE_MQTT_UNKNOWN",
}

SAFE_STATE_REASON_VALUES = {
    "MQTT_DISCONNECTED", "SOC_MISSING", "SOC_STALE", "GRID_REQUIRED_BUT_MISSING",
    "GRID_REQUIRED_BUT_STALE", "ZENDURE_MQTT_NO_LIVE", "ZENDURE_MQTT_STALE",
    "COMMAND_PATH_UNAVAILABLE", "CONFIG_INVALID", "COMMAND_FAILED", "UNKNOWN",
}

FILE_ROLE_VALUES = {"primary_measurement", "fallback_measurement", "rotated_measurement", "export_copy", "unknown"}
ROTATION_REASON_VALUES = {
    "SERVICE_START", "PROFILE_CHANGED", "HEADER_CHANGED", "SIZE_LIMIT", "TIME_ROTATION",
    "MANUAL_ROTATION", "FALLBACK_ENTER", "FALLBACK_RECOVERED", "UNKNOWN",
}

MISSING_REQUIRED_SOURCE_BITS: Dict[str, int] = {
    "GRID_POWER": 1,
    "ZENDURE_SOC": 2,
    "ZENDURE_MQTT_COMMAND_PATH": 4,
    "ZENDURE_ACTUAL_POWER": 8,
    "SECOND_BATTERY_POWER": 16,
    "PV_POWER": 32,
    "HOUSE_POWER": 64,
    "CONFIG_CONTROL": 128,
}

ZENDURE_MQTT_GROUP_BITS: Dict[str, int] = {
    "ZENDURE_SOC": 1,
    "ZENDURE_HEADUNIT_POWER": 2,
    "ZENDURE_PACK_DATA": 4,
    "ZENDURE_LIMIT_STATE": 8,
    "ZENDURE_DEVICE_STATE": 16,
    "ZENDURE_COMMAND_FEEDBACK": 32,
    "ZENDURE_TEMPERATURES": 64,
}

EXTENDED_GROUP_STATUS_VALUES = {"OK", "MISSING", "STALE", "RETAINED_ONLY", "NO_LIVE", "UNKNOWN"}


def header_for_profile(profile: str) -> List[str]:
    return EXTENDED_HEADER if str(profile).lower() == "extended" else STANDARD_HEADER


def v18_3_header_for_profile(profile: str) -> List[str]:
    return V18_3_EXTENDED_HEADER if str(profile).lower() == "extended" else V18_3_STANDARD_HEADER


def rc17_header_for_profile(profile: str) -> List[str]:
    return RC17_EXTENDED_HEADER if str(profile).lower() == "extended" else RC17_STANDARD_HEADER


def rc16_header_for_profile(profile: str) -> List[str]:
    return RC16_EXTENDED_HEADER if str(profile).lower() == "extended" else RC16_STANDARD_HEADER


def rc15_header_for_profile(profile: str) -> List[str]:
    return RC15_EXTENDED_HEADER if str(profile).lower() == "extended" else RC15_STANDARD_HEADER


def rc14_header_for_profile(profile: str) -> List[str]:
    return RC14_EXTENDED_HEADER if str(profile).lower() == "extended" else RC14_STANDARD_HEADER


def rc13_header_for_profile(profile: str) -> List[str]:
    return RC13_EXTENDED_HEADER if str(profile).lower() == "extended" else RC13_STANDARD_HEADER


def rc12_header_for_profile(profile: str) -> List[str]:
    return RC12_EXTENDED_HEADER if str(profile).lower() == "extended" else RC12_STANDARD_HEADER


def rc11_header_for_profile(profile: str) -> List[str]:
    return RC11_EXTENDED_HEADER if str(profile).lower() == "extended" else RC11_STANDARD_HEADER


def rc10_header_for_profile(profile: str) -> List[str]:
    return RC10_EXTENDED_HEADER if str(profile).lower() == "extended" else RC10_STANDARD_HEADER


def header_hash(fields: List[str]) -> str:
    line = ";".join(fields)
    return hashlib.sha256(line.encode("utf-8")).hexdigest()[:16]
