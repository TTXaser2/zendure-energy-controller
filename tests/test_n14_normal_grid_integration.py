# SPDX-License-Identifier: AGPL-3.0-or-later
"""N14-10/11: real run_once/finish_cycle + MQTT receipts, synthetic plant.
No device ACK, real AC effect, runtime performance or flash-write claim.
"""
from contextlib import closing
from datetime import datetime
from unittest.mock import patch

import pytest
from operational_events import OperationalEventJournal
from state import SafeStateCause
from tests.test_night_care_grid_stale_recovery import Scenario
from tests.test_operation_priority import OkShelly, FailingShelly
from tests.test_p0_command_integrity_regression import cycle
from tests.test_p0_issued_http_observation import matching, report_at
from tests.test_p0_neutral_observation_span import clock
from tests.test_p0_staged_preparation_dispatch import live, calls
from tests.test_v18_3_wp2_grid_clock import meter
from web_ui import build_ready_payload, build_status_view_payload


class Calendar(datetime):
    hour_now = 12

    @classmethod
    def now(cls, tz=None):
        return cls(2026, 12, 15, cls.hour_now, 0, tzinfo=tz)


@pytest.fixture(autouse=True)
def isolated(monkeypatch):
    monkeypatch.setattr(Calendar, 'hour_now', 12)
    with patch('controller_logic.datetime', Calendar), \
         patch('web_ui.replay_service_available', return_value=False), \
         patch('requests.sessions.Session.request', side_effect=AssertionError('unexpected HTTP')) as http, \
         patch('socket.socket.connect', side_effect=AssertionError('unexpected socket')) as sock:
        yield
        http.assert_not_called()
        sock.assert_not_called()


class Plant:
    """Independent ideal limit-following AC plant; signed import positive.

    No target/state feedback. The next report and grid balance follow only
    actual locally accepted MQTT payloads. Real firmware may delay or taper.
    """
    def __init__(self, sign, source='shelly_http', initial=500):
        self.c, self.s, self.cfg, self.b, self.r = live(sign*initial, sign*initial)
        self.cfg.update(MANUAL_MODE='AUTO', BATTERY_CARE_ENABLED=False,
            NIGHT_DISCHARGE_ENABLED=False, SECOND_BATTERY_INTEGRATION_ENABLED=False,
            CROSS_CHARGE_ENABLED=False, REST_SURPLUS_HARVEST_ENABLED=False,
            CONTROL_GAIN=0.3, SMOOTHING_FACTOR=1.0, MOVING_AVERAGE_SAMPLES=1,
            DEADBAND_W=150, MIN_COMMAND_CHANGE_W=10, MAX_POWER_STEP_W=150,
            GRID_METER_SOURCE=source)
        self.r['properties']['electricLevel'] = 66
        self.source = source
        self.limit = {'input_limit': max(0, sign*initial), 'output_limit': max(0, -sign*initial)}
        self.mode = 'Input mode' if sign > 0 else 'Output mode'
        self.index = 0
        self.seq = 1
        self.c.csv_logger.log = lambda *_: {}
        self.c.sma_energy_meter = meter(epoch=1100, mono=100, power=0.)

    @property
    def ac(self):
        return self.limit['input_limit'] if self.mode == 'Input mode' else -self.limit['output_limit']

    def step(self, t, underlying_grid, *, actual=None):
        before_ac = self.ac if actual is None else actual
        self.seq += 1
        matching(self.r, self.ac, before_ac)
        self.r['properties'].update(acMode=self.mode,
            inputLimit=self.limit['input_limit'], outputLimit=self.limit['output_limit'])
        report_at(self.c, self.cfg, self.r, t-.2, self.seq, started=t-.4)
        grid = underlying_grid + before_ac
        self.c.shelly.value = grid
        obs = self.c.sma_energy_meter._snapshot
        obs.last_power_w = grid
        obs.last_received_epoch = 1000+t-.1
        obs.last_received_monotonic = t-.1
        before = self.c.shelly.calls
        row = cycle(self.c, self.s, self.cfg, t)
        assert self.c.shelly.calls-before == (1 if self.source == 'shelly_http' else 0)
        assert self.s.raw_grid_power == grid
        new = calls(self.b)[self.index:]
        self.index += len(new)
        for field, value in new:
            if field == 'ac_mode':
                assert self.ac == 0 and before_ac == 0  # mode change requires physical neutrality
                self.mode = value
            elif field in self.limit:
                self.limit[field] = int(value)
            elif field == 'smart_mode':
                pytest.fail('healthy static smartMode does not need a write')
            else:
                pytest.fail(f'unexpected field {field}')
        assert not self.limit['input_limit'] or not self.limit['output_limit']
        # No successful active send or effect can be synthesized from a desired value.
        if not new:
            assert row['command_sent_w'] == ''
        return row, new, grid


@pytest.mark.parametrize('source', ['shelly_http', 'sma_energy_meter_udp'])
@pytest.mark.parametrize('sign', [1, -1])
def test_normal_auto_ramp_hold_and_load_step(source, sign):
    a = Plant(sign, source, initial=0)
    active = 'input_limit' if sign > 0 else 'output_limit'
    for i in range(1, 21):
        before = a.ac
        row, new, grid = a.step(100+3*i, -sign*1000)
        assert all(k == active and int(v)>0 for k,v in new)
        assert abs(a.ac-before) <= 150
        if new:
            assert float(row['command_sent_w']) == a.ac
    assert abs(grid) <= 150 and a.s.current_mode == 'HOLD'
    assert a.s.command_effect_confirmed
    previous = list(calls(a.b))
    for i in range(21, 26):
        _, new, grid = a.step(100+3*i, -sign*1000)
        assert not new and abs(grid) <= 150
    assert calls(a.b) == previous
    # A new household/PV imbalance must be acted on in its first cycle.
    before = abs(a.ac)
    row, new, grid = a.step(178, -sign*1500)
    assert len(new) == 1 and new[0][0] == active and before < abs(a.ac) <= before+150
    for i in range(27, 46):
        _, new, grid = a.step(100+3*i, -sign*1500)
        assert all(k == active and int(v)>0 for k,v in new)
    assert abs(grid) <= 150 and a.s.current_mode == 'HOLD'
    with clock(235):
        ready = build_ready_payload(a.cfg, a.s.readiness_snapshot())
        view = build_status_view_payload(a.cfg, a.s.snapshot(), events=[])
    assert ready['ready'] and view['mode']['mode'] == 'HOLD'
    assert a.s.command_effect_confirmed and not a.s.has_unresolved_write


@pytest.mark.parametrize('source', ['shelly_http', 'sma_energy_meter_udp'])
def test_normal_night_exit_and_auto_resume(source):
    a = Plant(-1, source)
    a.cfg.update(NIGHT_DISCHARGE_ENABLED=True, NIGHT_START_HOUR=21, NIGHT_START_MINUTE=0,
        NIGHT_END_HOUR=5, NIGHT_END_MINUTE=0, NIGHT_DISCHARGE_STOP_SOC_PERCENT=35,
        NIGHT_DISCHARGE_POWER_W=400)
    Calendar.hour_now = 1
    for i in range(1, 6):
        _, new, _ = a.step(100+3*i, 400)
        assert a.s.current_mode == 'NIGHT_DISCHARGE' and a.ac == -400
        assert new == ([('output_limit','400')] if i == 1 else [])
    Calendar.hour_now = 12
    row, new, _ = a.step(118, 400)
    assert new == [('input_limit','0'),('output_limit','0')]
    assert float(row['command_sent_w']) == 0 and not a.s.command_effect_confirmed
    for i in range(7, 15):
        _, new, grid = a.step(100+3*i, 400)
        assert all(k == 'output_limit' and int(v)>0 for k,v in new)
    assert abs(grid) <= 150 and a.s.current_mode == 'HOLD' and a.s.command_effect_confirmed


@pytest.mark.parametrize('source', ['shelly_http', 'sma_energy_meter_udp'])
def test_stale_recovery_journal_and_localized_reason(source, tmp_path):
    # Use the established Care-reserve HOLD scenario and actual journal.
    Calendar.hour_now = 1
    a = Scenario()
    a.cfg['GRID_METER_SOURCE'] = source
    a.cfg['OPERATIONAL_EVENTS_DB_PATH'] = str(tmp_path/'journal.sqlite3')
    a.c.shelly = OkShelly(1190)
    j = OperationalEventJournal(lambda:a.cfg, a.s, sma_energy_meter_client=a.c.sma_energy_meter)
    with closing(j._connect()) as db:
        a.healthy()
        if source == 'shelly_http':
            a.c.shelly = FailingShelly()
        bad = a.cycle(197)
        assert bad['mode'] == 'SAFE_STATE' and bad['cause'] == SafeStateCause.GRID_STALE
        assert not bad['ready'] and 'grid_measurement' in bad['failed_checks']
        for t in (197,204):
            if t == 204:
                a.cycle(t)
            with clock(t): j._observe(db,a.s.snapshot())
        last_fault = a.trace[-1]['last_error']
        query = "select status from operational_events where event_type='grid_telemetry_stale'"
        assert db.execute(query).fetchall() == [('open',)]
        a.c.shelly = OkShelly(1190)
        a.s.control_reason = 'localized or unrelated diagnostic text'
        for t in (205,212,219,226):
            row = a.cycle(t,1190)
            with clock(t): j._observe(db,a.s.snapshot())
        assert row['mode'] == 'HOLD' and row['cause'] == SafeStateCause.NONE
        assert row['ready'] and row['failed_checks'] == []
        assert row['mock_publishes'] == [] and row['last_error'] == last_fault
        assert db.execute(query).fetchall() == [('resolved',)]


@pytest.mark.parametrize('source', ['shelly_http', 'sma_energy_meter_udp'])
@pytest.mark.parametrize('surplus', [0, 800])
def test_night_exit_old_ac_export_must_not_repeat_zero_pair(source, surplus):
    a = Plant(-1, source)
    a.cfg.update(NIGHT_DISCHARGE_ENABLED=True, NIGHT_START_HOUR=21, NIGHT_START_MINUTE=0,
        NIGHT_END_HOUR=5, NIGHT_END_MINUTE=0, NIGHT_DISCHARGE_STOP_SOC_PERCENT=35,
        NIGHT_DISCHARGE_POWER_W=400)
    Calendar.hour_now = 1
    for i in range(1, 6):
        a.step(100+3*i, 400)
    Calendar.hour_now = 12
    row, new, grid = a.step(118, -surplus)
    # Old night discharge contributes -400 W to the export. Even genuine
    # surplus cannot authorize a mode switch before qualified neutralization.
    assert grid == -400-surplus
    assert new == [('input_limit','0'),('output_limit','0')], new
    assert float(row['command_sent_w']) == 0
    assert not a.s.command_effect_confirmed
    # Device registers already say zero while real AC effect lags. The old
    # explicit neutral operation remains the current intent, not a new charge.
    for t in (121,124):
        row, new, grid = a.step(t, -surplus, actual=-400)
        assert not new and not a.s.command_effect_confirmed
        assert a.s.command_desired_intent == 'NEUTRALIZE'
        assert a.s.command_neutralization_active and a.s.current_target_power == 0
    row, new, grid = a.step(127, -surplus)
    assert not new and a.s.command_effect_confirmed
    assert not a.s.command_neutralization_active
    for t in range(130,166,3):
        row, new, grid = a.step(t, -surplus)
        assert all((k == 'ac_mode' and v == 'Input mode') or (k == 'input_limit' and int(v)>0) for k,v in new)
    assert a.s.current_mode == 'HOLD' and a.s.command_effect_confirmed
    assert abs(grid) <= 150
    if surplus:
        assert a.ac > 0 and calls(a.b).count(('ac_mode','Input mode')) == 1
    else:
        assert a.ac == 0 and calls(a.b) == [('output_limit','400'),('input_limit','0'),('output_limit','0')]
