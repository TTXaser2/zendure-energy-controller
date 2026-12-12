# SPDX-License-Identifier: AGPL-3.0-or-later
"""P0-A: immutable, observational demand; never a command permission.

The controller evaluates this even when its existing dispatch path returns
before policy execution. Current thresholds and restored episode context are
separate. No I/O, clock access, config mutation or actuator is owned here.
"""
from dataclasses import dataclass, replace
from math import isfinite
from typing import Optional, Mapping, Any

from battery_care_policy import (CareConfig, CareEpisode, CareNeed,
                                 CareObservation, assess_care_need)


@dataclass(frozen=True)
class SafetyDemand:
    cycle_id: int
    observed_epoch: float
    configuration_usable: bool
    mode: str
    soc: Optional[float]
    soc_sample_id: Optional[str]
    soc_limit_state: str
    care_threshold_need: Optional[CareNeed]
    care_episode_need: Optional[CareNeed]
    manual_demand: str
    manual_requested_signed_w: Optional[int]
    manual_target_soc: Optional[int]
    manual_config_bounded_signed_w: Optional[int]
    manual_reason: str


def _int_range(value, minimum, maximum):
    if type(value) is int and minimum <= value <= maximum:
        return value
    return None


def observe_demand(cfg: Mapping[str, Any], obs: CareObservation, *,
                   cycle_id: int, observed_epoch: float,
                   configuration_usable: bool,
                   known_episode: Optional[CareEpisode]) -> SafetyDemand:
    mode = obs.manual_mode
    soc = obs.soc
    if not (obs.soc_fresh and obs.soc_sample_id and type(soc) in (int, float)
            and 0 <= soc <= 100 and isfinite(soc)):
        soc = None
        obs = replace(obs, soc=None, soc_fresh=False, soc_sample_id=None)
    low = _int_range(cfg.get('MIN_SOC_PERCENT'), 0, 100)
    high = _int_range(cfg.get('MAX_SOC_PERCENT'), 0, 100)
    charge_cap = _int_range(cfg.get('MAX_CHARGE_POWER_W'), 0, 2400)
    discharge_cap = _int_range(cfg.get('MAX_DISCHARGE_POWER_W'), 0, 2400)
    usable = bool(configuration_usable and low is not None and high is not None
                  and low <= high and charge_cap is not None and discharge_cap is not None)
    risk = 'UNKNOWN'
    threshold_need = episode_need = None
    manual_demand = 'NOT_APPLICABLE' if mode == 'AUTO' else 'UNKNOWN'
    requested = target = bounded = None
    reason = 'not_a_fixed_mode' if mode == 'AUTO' else 'invalid_configuration'
    if usable:
        if soc is not None:
            risk = ('BELOW_MIN' if soc < low else 'ABOVE_MAX' if soc > high else
                    'AT_BOTH_LIMITS' if soc == low == high else
                    'AT_MIN' if soc == low else 'AT_MAX' if soc == high else 'WITHIN_LIMITS')
        care = CareConfig(
            enabled=cfg.get('BATTERY_CARE_ENABLED') is True,
            season_start=cfg.get('BATTERY_CARE_SEASON_START_MM_DD'),
            season_end=cfg.get('BATTERY_CARE_SEASON_END_MM_DD'),
            reserve_soc=cfg.get('BATTERY_CARE_RESERVE_SOC_PERCENT'),
            grid_trigger_soc=cfg.get('BATTERY_CARE_GRID_TRIGGER_SOC_PERCENT'),
            emergency_soc=cfg.get('BATTERY_CARE_EMERGENCY_SOC_PERCENT'),
            grid_charge_cap_w=cfg.get('BATTERY_CARE_GRID_CHARGE_MAX_POWER_W'),
        )
        threshold_need = assess_care_need(care, obs, CareEpisode(),
                                          max_charge_w=charge_cap, maximum_soc=high)
        if known_episode is not None:
            episode_need = assess_care_need(care, obs, known_episode,
                                            max_charge_w=charge_cap, maximum_soc=high)
        if mode == 'STOP_HOLD':
            manual_demand, requested, bounded, reason = 'NEUTRAL_REQUIRED', 0, 0, 'explicit_stop'
        elif mode in ('FIXED_CHARGE', 'FIXED_DISCHARGE'):
            charge = mode == 'FIXED_CHARGE'
            prefix = 'MANUAL_FIXED_CHARGE' if charge else 'MANUAL_FIXED_DISCHARGE'
            raw_target = _int_range(cfg.get(prefix + '_TARGET_SOC'), 0, 100)
            raw_power = _int_range(cfg.get(prefix + '_POWER_W'), 0, 2400)
            if raw_target is not None and raw_power is not None:
                sign = 1 if charge else -1
                target = min(high, raw_target) if charge else max(low, raw_target)
                requested = sign * raw_power
                if soc is None:
                    reason = 'soc_unknown'
                elif (charge and soc >= target) or (not charge and soc <= target):
                    manual_demand, bounded, reason = 'NOT_REQUIRED', 0, 'target_observed_reached'
                elif raw_power == 0:
                    manual_demand, bounded, reason = 'NOT_REQUIRED', 0, 'zero_user_request'
                else:
                    bounded = sign * min(raw_power, charge_cap if charge else discharge_cap)
                    manual_demand = 'REQUIRED'
                    reason = 'configuration_power_limit' if bounded != requested else 'requested'
            else:
                reason = 'invalid_fixed_mode_parameters'
        elif mode != 'AUTO':
            reason = 'unknown_mode'
    return SafetyDemand(cycle_id, observed_epoch, usable, mode, soc,
                        obs.soc_sample_id if soc is not None else None, risk,
                        threshold_need, episode_need, manual_demand, requested,
                        target, bounded, reason)
