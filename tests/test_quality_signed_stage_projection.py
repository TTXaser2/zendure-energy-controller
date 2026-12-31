# SPDX-License-Identifier: AGPL-3.0-or-later
"""Regression of duplicate stage keys found by Ruff; stable signed dispatch only."""
import pytest
from graph_core_v3 import extract_system_sample
from measurement_v4 import build_v4_row
from state import ControllerState
from tests.test_p0_command_integrity_regression import configure, cycle
from tests.test_p0_staged_preparation_dispatch import live, calls
from tests.test_p0_neutral_observation_span import clock
from tests.test_v18_3_wp2_integrated_command_transport import forbid_real_http


@pytest.mark.parametrize('sign', [1, -1])
def test_actual_fixed_cycle_has_consistent_signed_pipeline(sign):
    controller, state, cfg, bridge, _ = live(sign * 1200, sign * 1187)
    configure(cfg, sign, 1300)
    v4 = cycle(controller, state, cfg, 101)
    raw = state.graph_history[-1]
    with clock(101):
        status = state.snapshot()
    expected = sign * 1300
    assert calls(bridge) == [('input_limit' if sign > 0 else 'output_limit', '1300')]
    assert raw['target_after_smoothing'] == raw['target_after_ramp'] == 1300
    assert status['target_after_smoothing_w'] == status['target_after_ramp_w'] == expected
    assert raw['target_after_smoothing_w'] == raw['target_after_ramp_w'] == expected
    assert v4['target_filtered_w'] == v4['target_step_limited_w'] == expected
    assert v4['target_changed_by_smoothing'] == v4['target_changed_by_step_limit'] == '0'
    assert v4['target_final_w'] == v4['command_sent_w'] == expected
    assert v4['command_effective_w'] == ''  # local acceptance is not physical effect


@pytest.mark.parametrize('sign', [1, -1])
def test_distinct_stage_magnitudes_reach_graph_without_sign_inversion(sign):
    state = ControllerState()
    state.last_input_power = 900 if sign > 0 else 0
    state.last_output_power = 900 if sign < 0 else 0
    state.last_target_before_smoothing = 1200
    state.last_target_after_power_limit = 1200
    state.last_target_after_smoothing = 1100
    state.last_target_after_ramp = 900
    with clock(101):
        state.record_graph_point(10)
        status = state.snapshot()
    raw = state.graph_history[-1]
    v4 = build_v4_row({}, raw)
    assert raw['target_after_smoothing'] == 1100
    assert raw['target_after_ramp'] == 900
    assert raw['target_after_smoothing_w'] == status['target_after_smoothing_w'] == sign * 1100
    assert raw['target_after_ramp_w'] == status['target_after_ramp_w'] == sign * 900
    assert v4['target_filtered_w'] == sign * 1100
    assert v4['target_step_limited_w'] == sign * 900
    assert v4['target_changed_by_smoothing'] == v4['target_changed_by_step_limit'] == '1'
    for source in (raw, v4):
        sample = extract_system_sample(source)
        assert sample['target_filtered_dw'] == sign * 11000
        assert sample['target_step_limited_dw'] == sign * 9000
