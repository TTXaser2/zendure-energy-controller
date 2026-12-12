# SPDX-License-Identifier: AGPL-3.0-or-later
"""P0-A1: independently observed Care need, not write authority."""
from dataclasses import replace
from datetime import date
import pytest
from battery_care_policy import (CareConfig, CareEpisode, CareNeedLevel,
                                 CareStage, assess_care_need, decide_care)
from battery_care_grid_observation import observe_grid_policy
from tests.test_battery_care_grid_observation import source

CFG = CareConfig(True, '10-01', '03-31', 20, 15, 12, 300)


def decision(inputs, cfg=CFG, prev=CareEpisode()):
    return decide_care(cfg, observe_grid_policy(inputs), prev,
                       normal_min_soc=15, max_charge_w=2400, maximum_soc=99)


@pytest.mark.parametrize('change', [dict(command_ready=False), dict(grid_valid=False),
    dict(device_power_valid=False), dict(device_power_direction='CONFLICT'),
    dict(grid_epoch=900.), dict(device_power_epoch=900.)])
def test_emergency_need_survives_execution_gate(change):
    # Regression of 03.12. field scenario, using synthetic source observations.
    d = decision(source(soc=11, **change))
    assert d.need.level is CareNeedLevel.EMERGENCY
    assert d.need.observed_soc == 11
    assert d.need.target_reserve_soc == 20
    assert d.need.auto_applicable
    assert d.stage is CareStage.PAUSED
    assert d.requested_charge_w == 0
    assert not d.allow_emergency_cross_charge_exception
    assert d.episode == CareEpisode()


@pytest.mark.parametrize('mode', ['STOP_HOLD', 'FIXED_CHARGE', 'FIXED_DISCHARGE'])
def test_manual_exclusion_does_not_hide_risk_or_authorize_care(mode):
    d = decision(source(soc=11, manual_mode=mode))
    assert d.need.level is CareNeedLevel.EMERGENCY
    assert not d.need.auto_applicable
    assert d.requested_charge_w == 0
    assert not d.allow_emergency_cross_charge_exception
    assert d.episode == CareEpisode()


@pytest.mark.parametrize('soc,level', [(0,'EMERGENCY'), (12,'EMERGENCY'),
    (13,'REGULAR'), (15,'REGULAR'), (16,'RESERVE'), (19,'RESERVE'), (20,'NONE'), (100,'NONE')])
def test_thresholds_are_independent_of_command_ready(soc, level):
    a = decision(source(soc=soc, command_ready=False))
    b = decision(source(soc=soc, command_ready=True))
    assert a.need == b.need
    assert a.need.level.value == level
    assert a.requested_charge_w == 0


@pytest.mark.parametrize('change', [dict(soc=None),dict(soc_epoch=900.),
    dict(soc_epoch=1100.),dict(soc=-1),dict(soc=101),dict(soc=True),dict(soc=float('nan'))])
def test_invalid_or_stale_soc_is_unknown_in_observation(change):
    obs = observe_grid_policy(source(**change))
    need = assess_care_need(CFG, obs, CareEpisode(), max_charge_w=2400, maximum_soc=99)
    assert need.level is CareNeedLevel.UNKNOWN
    assert need.observed_soc is None


def test_missing_sample_id_is_unknown():
    obs = replace(observe_grid_policy(source(soc=11)), soc_sample_id=None)
    assert assess_care_need(CFG, obs, CareEpisode(), max_charge_w=2400).level is CareNeedLevel.UNKNOWN


def test_disabled_invalid_and_outside_season_are_distinct():
    assert decision(source(soc=11), CareConfig()).need.level is CareNeedLevel.NOT_APPLICABLE
    assert decision(source(soc=11), CareConfig(enabled=True)).need.level is CareNeedLevel.UNKNOWN
    assert decision(source(soc=11, today=date(2026,7,1))).need.level is CareNeedLevel.NOT_APPLICABLE


def test_existing_emergency_preserves_original_reserve_and_no_mutation():
    prev = CareEpisode(3, 25, 'old', 1., 2, 0)
    d = decision(source(soc=22, today=date(2027,4,1), command_ready=False), prev=prev)
    assert d.need.level is CareNeedLevel.EMERGENCY
    assert d.need.target_reserve_soc == 25
    assert d.need.existing_episode_level == 3
    assert d.episode is prev
    assert d.requested_charge_w == 0
    assert not d.allow_emergency_cross_charge_exception


def test_at_reserve_observed_is_not_episode_completion():
    prev = CareEpisode(3, 20, 'old')
    d = decision(source(soc=20), prev=prev)
    assert d.need.level is CareNeedLevel.NONE
    assert d.need.existing_episode_level == 3
    assert d.episode.active_level == 3  # existing confirmation unchanged
    assert d.stage is CareStage.EMERGENCY_REQUESTED
