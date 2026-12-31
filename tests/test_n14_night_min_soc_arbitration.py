# SPDX-License-Identifier: AGPL-3.0-or-later
"""N14 regression: actual controller + bridge, synthetic MQTT/HTTP I/O only.
No device acknowledgement, actual battery operation or firmware simulation is claimed.
The product under test is selected by PYTHONPATH and the current directory.
"""
from datetime import datetime
from unittest.mock import patch
import pytest
from command_continuity import HttpZeroRecoveryBudget
from tests.test_p0_http_unissued_startup_neutral import startup, calls
from tests.test_p0_issued_http_observation import matching, report_at
from tests.test_p0_neutral_observation_span import clock

class NightDate(datetime):
    @classmethod
    def now(cls, tz=None):
        return cls(2026, 12, 14, 1, 18, tzinfo=tz)

def run_scenario(name, *, night=True, latency=12, duration=117, mode='AUTO',
                 no_effect=False, readback_zero=False, stop_after=None,
                 max_after=None):
    c, s, cfg, b, report = startup()
    cfg.update(NIGHT_DISCHARGE_ENABLED=night, NIGHT_START_HOUR=20,
        NIGHT_START_MINUTE=0, NIGHT_END_HOUR=5, NIGHT_END_MINUTE=0,
        NIGHT_DISCHARGE_STOP_SOC_PERCENT=35, MIN_SOC_PERCENT=15,
        BATTERY_CARE_RESERVE_SOC_PERCENT=20, BATTERY_CARE_GRID_TRIGGER_SOC_PERCENT=15,
        BATTERY_CARE_EMERGENCY_SOC_PERCENT=12, BATTERY_CARE_GRID_CHARGE_MAX_POWER_W=1200,
        MAX_CHARGE_POWER_W=2400, MANUAL_MODE=mode,
        MANUAL_FIXED_CHARGE_POWER_W=2000, MANUAL_FIXED_CHARGE_TARGET_SOC=20,
        MANUAL_CHARGE_AFTER_TARGET='AUTO')
    # Deliberately use the existing complete HTTP/real bridge fixture; primary
    # integration is not modeled as a prerequisite to this counterexample.
    # The mock device admits accepted local sends to its register immediately,
    # with independent, parameterized delay before simulated AC effect.
    report['properties']['electricLevel'] = 9
    target = 0
    accepted_at = None
    first_charge = None
    trace = []
    sequence = 2
    c.csv_logger.log = lambda *_: {}  # no product data paths on the host
    with patch('controller_logic.datetime', NightDate), patch(
        'requests.sessions.Session.request', side_effect=AssertionError('unexpected network I/O')) as network, patch.object(
        c, '_publish_neutralization', wraps=c._publish_neutralization) as neutral_calls:
        for t in range(102, 102 + duration, 3):
            sequence += 1
            elapsed = None if first_charge is None else t - first_charge
            if stop_after is not None and elapsed is not None and elapsed >= stop_after:
                cfg['MANUAL_MODE'] = 'STOP_HOLD'
            if max_after is not None and elapsed is not None and elapsed >= max_after:
                report['properties']['electricLevel'] = cfg['MAX_SOC_PERCENT']
            actual = target if (target > 0 and accepted_at is not None and t - accepted_at >= latency and not no_effect) else 0
            matching(report, 0 if readback_zero else target, actual)
            report['properties']['acMode'] = 'Input mode'
            # Synthetic positive grid import is consistent with the AC load;
            # no PV surplus is intended to change the care target.
            c.shelly.value = 100 + actual
            report_at(c, cfg, report, t - .2, sequence, started=t - .4)
            before = len(calls(b)); nb = neutral_calls.call_count
            with clock(t):
                c.run_once(cfg)
                c.finish_cycle(cfg, 1000+t)
            new = calls(b)[before:]
            for field, value in new:
                if field == 'input_limit':
                    value = int(value)
                    if value > 0 and first_charge is None:
                        first_charge = t
                    if value != target:
                        target = value
                        accepted_at = t if value else None
            d = s.protection_demand_observation
            ex = s.protection_execution_observation
            rec = s.command_last_accepted_dispatch
            trace.append(dict(t=t, soc=s.battery_soc, mode=s.current_mode,
                need=d.care_episode_need.level.value if d and d.care_episode_need else None,
                care_stage=getattr(getattr(c._care_grid_shadow_decision,'stage',None),'value',None),
                care_reason=getattr(c._care_grid_shadow_decision,'reason',None),
                live_mqtt=s.zendure_mqtt_live_confirmed, grid=s.raw_grid_power,
                actual_simulated_w=actual, admitted_ac=ex.observed_ac_signed_w if ex else None,
                target_simulated_w=target, desired_w=s.command_desired_signed_target_w,
                publishes=new, event_id=s.command_publish_event_id,
                dispatch_reason=rec.desired.reason if rec else None,
                neutral_calls=[str(x.args[0]) for x in neutral_calls.call_args_list[nb:]],
                neutral_active=s.command_neutralization_active,
                neutral_reason=s.command_neutralization_reason, gate=s.command_state_gate_state,
                path=s.technical_control_path, effect=s.command_effect_category,
                hold_qualified=c._care_grid_http_continuation,
                care_execution=ex.critical_care.status if ex else None,
                attention=ex.critical_care.attention_required if ex else None,
                resync_count=s.command_resync_count,
                unresolved=s.has_unresolved_write))
        network.assert_not_called()
    return trace

def first_positive(trace):
    return next(x['t'] for x in trace if any(k=='input_limit' and int(v)>0 for k,v in x['publishes']))

def active_rows(trace):
    start = first_positive(trace)
    return [x for x in trace if x['t'] >= start]

def short_pairs(trace):
    ops=[(x['t'],int(v)) for x in trace for k,v in x['publishes'] if k=='input_limit']
    return [(t1,t2) for (t1,v1),(t2,v2) in zip(ops,ops[1:]) if v1>0 and v2==0 and t2-t1==3]

@pytest.mark.parametrize('latency',[12,15])
def test_n14_01_night_care_must_not_cancel_permitted_charge(latency):
    trace = run_scenario('night_red_'+str(latency),latency=latency,duration=117)
    rows=active_rows(trace)
    assert all(x['soc']==9 and not x['live_mqtt'] and x['need']=='EMERGENCY' for x in rows)
    # Intended behavior: no neutralization just because MIN_SOC prohibits discharge.
    assert not short_pairs(trace), 'unexpected 3-second charge/zero pairs: '+str(short_pairs(trace))
    assert any(x['admitted_ac'] and x['admitted_ac']>0 for x in rows)

@pytest.mark.parametrize('latency',[12,15])
def test_n14_01_day_control_same_delay(latency):
    trace=run_scenario('day_control_'+str(latency),night=False,latency=latency,duration=45)
    rows=active_rows(trace)
    assert not short_pairs(trace)
    assert any(x['admitted_ac']==1200 for x in rows)
    assert all(not x['live_mqtt'] for x in rows)

@pytest.mark.parametrize('night',[False,True])
@pytest.mark.parametrize('zero_readback',[False,True])
def test_n14_03_long_no_effect_is_not_success(zero_readback,night):
    trace=run_scenario('long_no_effect_'+str(zero_readback),night=night,no_effect=True,
                       readback_zero=zero_readback,duration=294)
    rows=active_rows(trace)
    assert rows[-1]['t']-rows[0]['t']>=258
    assert all(x['admitted_ac']==0 and x['attention'] and x['need']=='EMERGENCY' for x in rows)
    assert all(x['effect']!='COMMAND_TARGET_TRACKING_EFFECTIVE' for x in rows)
    # Existing zero-readback recovery may retry with qualified evidence, but
    # a matching active register without AC effect cannot authorize that retry.
    if not zero_readback:
        assert all(x['resync_count']==0 for x in rows)
    else:
        assert rows[-1]['resync_count'] <= 1  # Unchanged evidence cannot authorize another retry.

@pytest.mark.parametrize('night',[False,True])
@pytest.mark.parametrize('kind',['stop','hard_max'])
def test_n14_05_actual_stop_or_max_can_neutralize(kind,night):
    trace=run_scenario('negative_'+kind,night=night,duration=42,
                       stop_after=3 if kind=='stop' else None,
                       max_after=3 if kind=='hard_max' else None)
    start=first_positive(trace)
    row=next(x for x in trace if x['t']==start+3)
    assert any(k=='input_limit' and int(v)==0 for k,v in row['publishes'])
    assert not any(k=='input_limit' and int(v)>0 for x in trace if x['t']>start for k,v in x['publishes'])
