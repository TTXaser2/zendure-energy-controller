# SPDX-License-Identifier: AGPL-3.0-or-later
"""Current live recovery evidence must survive until actual dispatch."""
import time

import pytest

from tests.test_p0_foreign_limit_ordering import foreign_limit_fixture
from tests.test_p0_command_integrity_regression import cycle
from tests.test_p0_issued_http_observation import matching, report_at
from tests.test_p0_staged_preparation_dispatch import calls
from tests.test_v18_3_wp2_integrated_command_transport import send, forbid_real_http
from tests.test_p0_neutral_observation_span import clock


@pytest.mark.parametrize('kind', ['MATCHED', 'STOP', 'SOC_LIMIT', 'LOSS',
                                  'LATE_MATCHED', 'LATE_LOSS', 'STILL_MISMATCH'])
@pytest.mark.parametrize('sign', [1, -1])
def test_live_retry_revalidates_current_evidence(sign, kind):
    c, s, cfg, b, report, plant, active, counter = foreign_limit_fixture(
        sign, 'HTTP_MQTT', 600, target=1300)
    cycle(c, s, cfg, 107)

    def observe(t, seq, live=True):
        magnitude = plant[active]
        actual = sign * (magnitude - 13)
        matching(report, sign * magnitude, actual)
        report_at(c, cfg, report, t - .1, seq, started=t - .5)
        if live:
            with clock(t - .05):
                for key, value in [
                    ('battery_soc', report['properties']['electricLevel']),
                    ('grid_input_power', max(0, actual)),
                    ('output_home_power', max(0, -actual)),
                    ('smart_mode_state', 'ON'),
                    ('ac_mode_state', 'Input mode' if sign > 0 else 'Output mode'),
                    ('input_limit_state', max(0, sign * magnitude)),
                    ('output_limit_state', max(0, -sign * magnitude)),
                ]:
                    send(b, key, value)

    for seq, t in enumerate(range(112, 142, 5), 4):
        observe(t, seq, False)
        cycle(c, s, cfg, t)
    observe(142, 10)
    cycle(c, s, cfg, 142)
    assert c._queued_active_resync is not None
    assert c._queued_active_resync[1] == 'RESYNC_AFTER_LONG_STALE'
    if kind == 'MATCHED':
        plant[active] = 1300
    elif kind == 'STOP':
        cfg['MANUAL_MODE'] = 'STOP_HOLD'
    elif kind == 'SOC_LIMIT':
        report['properties']['electricLevel'] = 100 if sign > 0 else 0
    t = 240 if kind == 'LOSS' else 147
    observe(t, 11, kind != 'LOSS')
    if kind in {'LATE_MATCHED', 'LATE_LOSS'}:
        # Fault injection at the existing durable pre-attempt marker. The
        # actual guard, bridge, dispatch receipt and plant are not mocked.
        def marker(_):
            later = 147.1 if kind == 'LATE_MATCHED' else 240
            time.monotonic.return_value = later
            time.monotonic_ns.return_value = int(later * 1e9)
            time.time.return_value = 1000 + later
            if kind == 'LATE_MATCHED':
                plant[active] = 1300
            observe(later, 12, kind == 'LATE_MATCHED')
            return True
        b.command_write_preflight = marker

    row = cycle(c, s, cfg, t)
    expected = [(active, '1300')]
    if kind in {'STOP', 'SOC_LIMIT'}:
        expected += [('input_limit', '0'), ('output_limit', '0')]
    elif kind == 'STILL_MISMATCH':
        expected += [(active, '1300')]
    assert calls(b) == expected
    assert s.command_resync_count == int(kind == 'STILL_MISMATCH')
    assert c._queued_active_resync is None and c._active_resync_in_cycle is None
    assert row['command_effective_w'] == ''
    if kind == 'STILL_MISMATCH':
        assert plant[active] == 1300
