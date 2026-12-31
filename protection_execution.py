# SPDX-License-Identifier: AGPL-3.0-or-later
"""Live P0-C assessment, strictly observational; no actuator or permit.

A required action and an observed AC flow are not a fulfilled SOC goal.
The critical Care and manual intent assessments remain separate, even when
an explicit STOP or opposite manual intent precludes a Care request.
"""
import math
from dataclasses import dataclass
from typing import Optional
from safety_demand import SafetyDemand
from battery_care_policy import CareNeedLevel


@dataclass(frozen=True)
class ProtectionIncidentSample:
    """Private completed-cycle evidence for the existing journal worker.

    Receipt/context are process-local. Only the redacted device binding and
    wall-clock observations may be persisted; no authority or live age.
    """
    device_binding: str
    source_context: tuple
    receipt_monotonic: float
    observed_epoch: float
    cycle_id: int
    soc: float
    reserve_soc: Optional[int]
    unfulfilled_critical: bool
    disposition: str
    reason: str
    max_age_s: float
    config_control_hash: str



@dataclass(frozen=True)
class ExecutionAssessment:
    status: str
    reason: str
    attention_required: bool


@dataclass(frozen=True)
class ManualCounterflow:
    status: str
    reason: str
    zendure_ac_signed_w: Optional[int]
    primary_signed_w: Optional[float]
    significant_w: int


def assess_manual_counterflow(mode, ac, primary, threshold, *, applicable=True):
    """Observational M-A conflict; never infer direct energy transfer or veto."""
    threshold = max(20, int(threshold))
    def valid(value):
        return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
    if mode not in ('FIXED_CHARGE', 'FIXED_DISCHARGE'):
        return ManualCounterflow('NOT_APPLICABLE', 'NOT_A_FIXED_MODE', None, None, threshold)
    ac = ac if valid(ac) else None
    primary = primary if valid(primary) else None
    if not applicable or ac is None or primary is None:
        return ManualCounterflow('NOT_EVALUABLE', 'CURRENT_POWER_EVIDENCE_INCOMPLETE', ac, primary, threshold)
    opposed = abs(ac) >= threshold and abs(primary) >= threshold and ac * primary < 0
    return ManualCounterflow('OPPOSING_FLOW_OBSERVED' if opposed else 'NO_OPPOSING_FLOW_OBSERVED',
                             'OPPOSITE_OBSERVED_DIRECTIONS' if opposed else 'NO_SIGNIFICANT_OPPOSITE_DIRECTIONS',
                             ac, primary, threshold)


@dataclass(frozen=True)
class ProtectionExecution:
    cycle_id: int
    observed_epoch: float
    demand_epoch: float
    demand_soc: Optional[float]
    demand_current: bool
    critical_care: ExecutionAssessment
    critical_need_seen: bool
    manual: ExecutionAssessment
    observed_ac_signed_w: Optional[int]
    manual_counterflow: ManualCounterflow


def assess_execution(demand: SafetyDemand, *, observed_epoch: float,
                     demand_current: bool, common_blocker: Optional[str],
                     preparing: bool, charge_blocker: Optional[str],
                     discharge_blocker: Optional[str],
                     observed_ac_signed_w: Optional[int],
                     previous_critical_need_seen: bool = False,
                     primary_signed_w: Optional[float] = None,
                     counterflow_threshold_w: int = 80,
                     counterflow_applicable: bool = True,
                     manual_active_limit_mismatch: bool = False) -> ProtectionExecution:
    """Use facts from one completed cycle. Never infer success from a target."""
    needs = (demand.care_threshold_need, demand.care_episode_need)
    critical = any(n is not None and n.level == CareNeedLevel.EMERGENCY for n in needs)
    care_unknown = (not demand.configuration_usable or any(
        n is not None and n.level == CareNeedLevel.UNKNOWN for n in needs))

    def evaluate(sign, blocker, urgent):
        if not demand_current:
            return ExecutionAssessment('NOT_EVALUABLE', 'SOC_OBSERVATION_CHANGED_OR_STALE', True)
        if common_blocker or blocker:
            return ExecutionAssessment('BLOCKED', common_blocker or blocker, True)
        if preparing:
            return ExecutionAssessment('PREPARING', 'COMMAND_PREPARATION', urgent)
        if observed_ac_signed_w is not None and observed_ac_signed_w * sign > 0:
            return ExecutionAssessment('AC_FLOW_OBSERVED', 'SOC_GOAL_AND_COMMAND_EFFECT_SEPARATE', False)
        return ExecutionAssessment('AWAITING_EFFECT', 'NO_QUALIFIED_REQUESTED_DIRECTION', urgent)

    if critical:
        if not demand_current:
            care = ExecutionAssessment('NOT_EVALUABLE', 'SOC_OBSERVATION_CHANGED_OR_STALE', True)
        elif demand.mode == 'STOP_HOLD':
            care = ExecutionAssessment('BLOCKED', 'EXPLICIT_STOP', True)
        elif demand.mode == 'FIXED_DISCHARGE':
            care = ExecutionAssessment('BLOCKED', 'OPPOSITE_MANUAL_INTENT', True)
        elif demand.mode == 'FIXED_CHARGE' and demand.manual_demand != 'REQUIRED':
            care = ExecutionAssessment('BLOCKED', 'MANUAL_CHARGE_NOT_REQUIRED', True)
        else:
            care = evaluate(1, charge_blocker, True)
    elif previous_critical_need_seen and (care_unknown or not demand_current):
        care = ExecutionAssessment('NOT_EVALUABLE', 'PREVIOUS_CRITICAL_NEED_NOT_REASSESSED', True)
    else:
        care = ExecutionAssessment('NOT_EVALUABLE' if care_unknown or not demand_current else 'NO_CRITICAL_NEED_OBSERVED',
                                   'CARE_OR_SOC_UNKNOWN' if care_unknown or not demand_current else 'NO_CRITICAL_NEED_OBSERVED', False)
    if demand.mode not in ('FIXED_CHARGE', 'FIXED_DISCHARGE'):
        manual = ExecutionAssessment('NOT_APPLICABLE', 'NOT_A_FIXED_MODE', False)
    elif demand.manual_demand == 'UNKNOWN' or not demand_current:
        manual = ExecutionAssessment('NOT_EVALUABLE', 'SOC_OR_INTENT_UNKNOWN', True)
    elif demand.manual_demand == 'NOT_REQUIRED':
        manual = ExecutionAssessment('NOT_REQUIRED', 'TARGET_REACHED_OR_ZERO_REQUEST', False)
    elif demand.manual_demand == 'REQUIRED':
        charge = demand.mode == 'FIXED_CHARGE'
        blocker = charge_blocker if charge else discharge_blocker
        if demand.manual_config_bounded_signed_w == 0:
            blocker = 'CONFIGURED_POWER_LIMIT_ZERO'
        manual = evaluate(1 if charge else -1, blocker, False)
        # A same-direction flow does not fulfil a materially different fixed
        # power request. Only the current-cycle qualified readback diagnostic
        # may establish this specific discrepancy; do not infer it from flow.
        if manual.status == 'AC_FLOW_OBSERVED' and manual_active_limit_mismatch:
            manual = ExecutionAssessment('AWAITING_EFFECT', 'MANUAL_ACTIVE_LIMIT_MISMATCH', True)
    else:
        manual = ExecutionAssessment('NOT_EVALUABLE', 'SOC_OR_INTENT_UNKNOWN', True)
    return ProtectionExecution(demand.cycle_id, observed_epoch, demand.observed_epoch,
                               demand.soc, demand_current, care,
                               critical or (previous_critical_need_seen and (care_unknown or not demand_current)),
                               manual, observed_ac_signed_w,
                               assess_manual_counterflow(demand.mode, observed_ac_signed_w, primary_signed_w,
                                   counterflow_threshold_w, applicable=counterflow_applicable))


def protection_measurement_values(demand, execution, cycle_id, persistence):
    """Flat, cycle-bound observations; no device/receipt identity or authorization."""
    row = {"protection_incident_persistence": persistence}
    if demand is None or demand.cycle_id != cycle_id:
        return row
    threshold, episode = demand.care_threshold_need, demand.care_episode_need
    row.update({
        "protection_demand_configuration_usable": demand.configuration_usable,
        "protection_demand_mode": demand.mode,
        "protection_demand_soc_percent": demand.soc,
        "protection_demand_soc_limit_state": demand.soc_limit_state,
        "protection_care_threshold_need": threshold.level.value if threshold is not None else None,
        "protection_care_threshold_target_soc": threshold.target_reserve_soc if threshold is not None else None,
        "protection_care_episode_need": episode.level.value if episode is not None else None,
        "protection_care_episode_target_soc": episode.target_reserve_soc if episode is not None else None,
        "protection_manual_demand": demand.manual_demand,
        "protection_manual_requested_signed_w": demand.manual_requested_signed_w,
        "protection_manual_config_bounded_signed_w": demand.manual_config_bounded_signed_w,
        "protection_manual_target_soc": demand.manual_target_soc,
    })
    if (execution is None or execution.cycle_id != cycle_id
            or execution.demand_epoch != demand.observed_epoch):
        return row
    care, manual, flow = execution.critical_care, execution.manual, execution.manual_counterflow
    row.update({
        "protection_demand_current": execution.demand_current,
        "protection_critical_need_seen": execution.critical_need_seen,
        "protection_care_execution_status": care.status,
        "protection_care_execution_reason": care.reason,
        "protection_care_attention_required": care.attention_required,
        "protection_manual_execution_status": manual.status,
        "protection_manual_execution_reason": manual.reason,
        "protection_manual_attention_required": manual.attention_required,
        "protection_observed_ac_signed_w": execution.observed_ac_signed_w,
        "protection_manual_counterflow_status": flow.status,
        "protection_manual_counterflow_reason": flow.reason,
        "protection_manual_counterflow_primary_signed_w": flow.primary_signed_w,
        "protection_manual_counterflow_significant_w": flow.significant_w,
    })
    return row


def protection_readiness_observation(execution, cycle_id, persistence, *, history_gap=None):
    """Bounded completed-cycle diagnostics, not a current permit or safety proof.

    Readiness may be sampled during the following cycle. The scope and age
    in cycles remain explicit; neither a fresh telemetry read nor wall time
    can re-qualify an older assessment. No device or receipt identity leaves
    this projection.
    """
    result = {
        'scope': 'DIAGNOSTIC_ONLY', 'goal_status': 'NOT_EVALUABLE',
        'persistence': persistence, 'history_gap_possible': history_gap if type(history_gap) is bool else None,
        'observation': None,
    }
    if execution is None or not 0 <= cycle_id - execution.cycle_id <= 1:
        return result
    def assessment(value):
        return {'status': value.status, 'reason': value.reason,
                'attention_required': value.attention_required}
    result['observation'] = {
        'scope': 'RECORDED_COMPLETED_CYCLE',
        'cycle_id': execution.cycle_id,
        'age_cycles': cycle_id - execution.cycle_id,
        'observed_epoch': execution.observed_epoch,
        'demand_current_at_observation': execution.demand_current,
        'critical_need_seen': execution.critical_need_seen,
        'critical_care': assessment(execution.critical_care),
        'manual': assessment(execution.manual),
        'observed_ac_signed_w': execution.observed_ac_signed_w,
        'manual_counterflow_status': execution.manual_counterflow.status,
    }
    return result
