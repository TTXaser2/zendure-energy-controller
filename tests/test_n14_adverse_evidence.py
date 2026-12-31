# SPDX-License-Identifier: AGPL-3.0-or-later
"""N14-02/04/05/08: adverse evidence immediately after a real local Care dispatch.

External reports and the clock are synthetic. No real device or network calls.
The existing fixture runs the real controller, bridge and effect monitor.
"""
from copy import deepcopy
from unittest.mock import patch

import pytest
from controller_logic import ZendureController
from tests import test_n14_night_min_soc_arbitration as n14
from tests.test_p0_neutral_observation_span import clock


def adverse_cycle(kind):
    report_at = n14.report_at
    finish_cycle = ZendureController.finish_cycle
    injected_at = []
    observation = []

    def inject(controller, cfg, report, mono, sequence, *, started=None):
        if controller.state.command_desired_signed_target_w > 0 and not injected_at:
            injected_at.append(mono + .2)
            report = deepcopy(report)
            props = report['properties']
            if kind == 'missing_output_limit':
                props.pop('outputLimit')
            elif kind == 'opposing_output_limit':
                props['outputLimit'] = 300
            elif kind == 'negative_ac':
                props.update(gridInputPower=0, outputHomePower=300)
            elif kind == 'missing_ac':
                props.pop('outputHomePower')
            elif kind == 'foreign_identity':
                report['sn'] = 'OTHER'
            elif kind == 'pre_dispatch_get':
                started = 100
            elif kind == 'reconnect':
                with clock(mono - .1):
                    bridge = controller.mqtt
                    bridge.on_disconnect(bridge.client, None, None, 0)
                    bridge.on_connect(bridge.client, None, None, 0)
            elif kind == 'zero_charge_cap':
                props['chargeMaxLimit'] = 0
            elif kind == 'smart_off':
                props['smartMode'] = 0
        return report_at(controller, cfg, report, mono, sequence, started=started)

    def capture_finish(controller, cfg, epoch):
        result = finish_cycle(controller, cfg, epoch)
        if injected_at and abs(epoch - 1000 - injected_at[0]) < .001:
            state = controller.state
            observation.append(dict(effect_confirmed=state.command_effect_confirmed,
                issued_observation=deepcopy(state.command_issued_http_observation)))
        return result

    with patch.object(n14, 'report_at', inject), patch.object(ZendureController, 'finish_cycle', capture_finish):
        trace = n14.run_scenario(kind, latency=12, duration=39)
    assert len(injected_at) == len(observation) == 1
    assert injected_at[0] == n14.first_positive(trace) + 3
    row = next(r for r in trace if r['t'] == injected_at[0])
    return row, observation[0]


@pytest.mark.parametrize('kind', ['missing_output_limit', 'opposing_output_limit',
    'negative_ac', 'missing_ac', 'foreign_identity', 'reconnect', 'zero_charge_cap', 'smart_off'])
def test_active_night_care_adverse_evidence_never_authorizes_new_positive_write(kind):
    row, observed = adverse_cycle(kind)
    assert not any(k in ('input_limit','output_limit') and int(v)>0 for k,v in row['publishes'])
    assert row['desired_w'] == 0
    assert row['neutral_active']
    # The shadow-stage flag can precede the final directional cap veto.
    if kind != 'zero_charge_cap':
        assert not row['hold_qualified']
    assert not observed['effect_confirmed']
    assert row['attention']
    # Foreign identity invalidates SOC itself; UNKNOWN is not a fulfilled need.
    assert row['need'] == ('UNKNOWN' if kind == 'foreign_identity' else 'EMERGENCY')


def test_pre_dispatch_get_is_only_no_write_wait_in_night_mode():
    row, observed = adverse_cycle('pre_dispatch_get')
    assert row['desired_w'] == 1200 and row['hold_qualified']
    assert row['publishes'] == [] and row['neutral_calls'] == []
    assert row['resync_count'] == 0 and not observed['effect_confirmed']
    assert row['care_execution'] == 'AWAITING_EFFECT' and row['attention']
    assert observed['issued_observation']['readback'] != 'OBSERVED_MATCH'


def test_current_evidence_allows_no_write_wait_without_losing_need():
    row, observed = adverse_cycle('healthy')
    assert row['desired_w'] == 1200 and row['hold_qualified']
    assert row['publishes'] == [] and row['neutral_calls'] == []
    assert row['resync_count'] == 0 and not observed['effect_confirmed']
    assert row['care_execution'] == 'AWAITING_EFFECT' and row['attention']


def test_two_distinct_reserve_samples_end_charge_without_claiming_neutral_effect():
    report_at = n14.report_at
    finish_cycle = ZendureController.finish_cycle
    reserve_samples = []
    evidence = {}

    def inject(controller, cfg, report, mono, sequence, *, started=None):
        # Only enter this scenario after the synthetic AC plant is actually
        # charging; use the episode's frozen target, not a new configuration.
        if report['properties']['gridInputPower'] > 0 and len(reserve_samples) < 2:
            reserve = controller._care_grid_episode.target_reserve_soc
            assert reserve == 20
            report = deepcopy(report)
            report['properties']['electricLevel'] = reserve
            reserve_samples.append(mono + .2)
        return report_at(controller, cfg, report, mono, sequence, started=started)

    def capture_finish(controller, cfg, epoch):
        result = finish_cycle(controller, cfg, epoch)
        evidence[round(epoch-1000, 3)] = controller.state.command_effect_confirmed
        return result

    with patch.object(n14, 'report_at', inject), patch.object(ZendureController, 'finish_cycle', capture_finish):
        trace = n14.run_scenario('reserve_completion', latency=12, duration=39)
    assert len(reserve_samples) == 2 and reserve_samples[1] - reserve_samples[0] == 3
    first, second = [next(r for r in trace if r['t'] == t) for t in reserve_samples]
    assert first['admitted_ac'] == second['admitted_ac'] == 1200
    assert first['soc'] == second['soc'] == 20
    assert first['care_reason'] == 'reserve_recovery_confirmation_pending'
    assert first['desired_w'] == 1200 and first['publishes'] == []
    assert second['desired_w'] == 0 and second['neutral_active']
    assert any(k == 'input_limit' and int(v) == 0 for k,v in second['publishes'])
    assert not evidence[second['t']]
