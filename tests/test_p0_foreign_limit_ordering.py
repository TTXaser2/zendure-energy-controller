# SPDX-License-Identifier: AGPL-3.0-or-later
"""N05/N08/N09: actual controller + bridge, foreign device state in an isolated plant.

Only actual local accepted payloads or an explicitly modeled external app change
alter the plant. No second ZEC publisher, hardware access, or guard mocks.
The two delivery orders are exhaustive for these two independent observations,
not a claim about all asynchronous interleavings.
"""
from types import SimpleNamespace

import pytest

from tests.test_p0_command_integrity_regression import configure, cycle
from tests.test_p0_issued_http_observation import matching, report_at
from tests.test_p0_neutral_observation_span import clock
from tests.test_p0_staged_preparation_dispatch import calls, live
from tests.test_v18_3_wp2_integrated_command_transport import forbid_real_http, send


def foreign_limit_fixture(sign, ordering, foreign, *, target=1400, adverse=None, config_updates=None, owner_setup=None):
    c, s, cfg, b, report = live(sign * 1200, sign * 1187)
    # The productive bridge reads the current effective ConfigManager even
    # after manual SOC completion atomically replaces the config snapshot.
    b.config_getter = c.config_manager.get
    configure(cfg, sign, 1300)
    if config_updates:
        cfg.update(config_updates)
    if owner_setup:
        owner_setup(c, s, cfg)
    active = 'input_limit' if sign > 0 else 'output_limit'
    counter = 'output_limit' if sign > 0 else 'input_limit'
    target_key = 'MANUAL_FIXED_CHARGE_POWER_W' if sign > 0 else 'MANUAL_FIXED_DISCHARGE_POWER_W'
    plant = {active: 1200, counter: 0}
    topics = {b.topics()[key]: key for key in plant}

    def apply(topic, payload, **kwargs):
        if topic in topics:
            plant[topics[topic]] = int(payload)
        return SimpleNamespace(rc=0)

    b.client.publish.side_effect = apply
    first = cycle(c, s, cfg, 101)
    assert calls(b) == [(active, '1300')]
    assert first['command_sent_w'] == sign * 1300
    matching(report, sign * plant[active], sign * (plant[active] - 13))
    report_at(c, cfg, report, 103, 2, started=102)
    # External device change: no local receipt and no fake device ACK.
    plant[active] = foreign
    cfg[target_key] = target
    if adverse == 'OTHER_CONFIG':
        cfg['MIN_COMMAND_CHANGE_W'] += 1
    elif adverse == 'STOP':
        cfg['MANUAL_MODE'] = 'STOP_HOLD'
    elif adverse == 'COUNTER_LIMIT':
        plant[counter] = 200
    matching(report, sign * foreign, sign * (foreign - 13))
    report['properties']['outputLimit' if sign > 0 else 'inputLimit'] = plant[counter]
    if ordering == 'HTTP_MQTT':
        report_at(c, cfg, report, 105, 3, started=104)
        with clock(106):
            send(b, active + '_state', 1300)
    else:
        with clock(104):
            send(b, active + '_state', 1300)
        report_at(c, cfg, report, 105, 3, started=104.5)
    with clock(107):
        snapshot = c._command_state_snapshot(cfg)
        assert not snapshot['complete']
        assert snapshot['selected_core_qualification']['inputLimit' if sign > 0 else 'outputLimit'] == 'CONFLICT'
    return c, s, cfg, b, report, plant, active, counter


@pytest.mark.parametrize('sign', [1, -1])
@pytest.mark.parametrize('ordering', ['HTTP_MQTT', 'MQTT_HTTP'])
@pytest.mark.parametrize('foreign', [1200, 1350])
def test_permissible_foreign_limit_and_fixed_power_increase_wait_then_use_current_target(sign, ordering, foreign):
    c, s, cfg, b, report, plant, active, counter = foreign_limit_fixture(sign, ordering, foreign)
    before = [(active, '1300')]
    row = cycle(c, s, cfg, 107)
    assert calls(b) == before
    assert plant[active] == foreign and plant[counter] == 0
    assert row['command_sent_w'] == '' and row['command_effective_w'] == ''
    assert not c._preparation_pending and not s.command_effect_confirmed
    # Duplicate unchanged observation during the conflict does not authorize a write.
    row = cycle(c, s, cfg, 108)
    assert calls(b) == before and row['command_sent_w'] == ''
    # Only a genuinely new qualifying observation after conflict expiry allows
    # the current (not previously accepted) 1400 W request to be dispatched.
    matching(report, sign * plant[active], sign * (plant[active] - 13))
    report_at(c, cfg, report, 140, 4, started=139)
    row = cycle(c, s, cfg, 141)
    assert calls(b) == before + [(active, '1400')]
    assert plant[active] == 1400 and plant[counter] == 0
    assert row['command_sent_w'] == sign * 1400
    assert row['command_effective_w'] == ''  # no new post-dispatch observation yet
    assert not s.command_effect_confirmed


@pytest.mark.parametrize('sign', [1, -1])
@pytest.mark.parametrize('adverse', ['LOWER_TARGET', 'OTHER_CONFIG', 'COUNTER_LIMIT', 'STOP'])
def test_foreign_limit_does_not_bypass_lower_target_other_config_or_safety(sign, adverse):
    # A reduction to 1250 leaves actual 1187 W below the new bound, but the
    # conflicting previously issued 1300 W limit may still apply. No exception.
    target = 1250 if adverse == 'LOWER_TARGET' else 1400
    c, s, cfg, b, report, plant, active, counter = foreign_limit_fixture(
        sign, 'HTTP_MQTT', 1200, target=target, adverse=adverse)
    row = cycle(c, s, cfg, 107)
    assert calls(b) == [(active, '1300'), ('input_limit', '0'), ('output_limit', '0')]
    assert plant[active] == plant[counter] == 0
    assert row['command_sent_w'] == 0
    assert row['command_effective_w'] == '' and not s.command_effect_confirmed
