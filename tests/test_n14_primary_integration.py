# SPDX-License-Identifier: AGPL-3.0-or-later
"""N14-06: actual control, primary source adapters and care policy.
Only device replies are synthetic; no hardware/network or device ACK claimed.
"""
import time
from unittest.mock import patch
import pytest
from tests import test_n14_night_min_soc_arbitration as n14
from tests.test_p0_neutral_observation_span import clock
from tests.test_v18_3_wp2_integrated_command_transport import send
from tests.test_v15_0_0_primary_storage_modbus import FakeClient
from primary_storage_modbus import PrimaryStorageModbusWorker
from controller_logic import ZendureController
from copy import deepcopy

class PrimaryPlant(FakeClient):
    power=0
    def read_registers(self, fc, address, count):
        if address==30775:
            self.request_count += 1
            raw=self.power & 0xffffffff
            return (raw>>16,raw&0xffff)
        if address==30845:
            self.request_count+=1
            return (0,19)
        return super().read_registers(fc,address,count)

def primary_trace(level, power, *, change_after_charge=False, stale=False, cap_stop=False, profile='modbus_template'):
    original_start=n14.startup
    original_report=n14.report_at
    original_finish=ZendureController.finish_cycle
    extra=[]; workers=[]; plant=[]; first=[]
    requested_power=[power]
    def factory(*args,**kwargs):
        obj=PrimaryPlant(*args,**kwargs);obj.power=requested_power[0];plant.append(obj);return obj
    def start():
        c,s,cfg,b,r=original_start()
        cfg.update(SECOND_BATTERY_INTEGRATION_ENABLED=True,SECOND_BATTERY_SOURCE_PROFILE=profile,
            SECOND_BATTERY_DISCHARGE_SIGN=1,CROSS_CHARGE_ENABLED=True,SECOND_BATTERY_STALE_TIMEOUT_SECONDS=30,
            SECOND_BATTERY_MODBUS_HOST='192.0.2.10',SECOND_BATTERY_MODBUS_PORT=502,
            SECOND_BATTERY_MODBUS_UNIT_ID=3,SECOND_BATTERY_MODBUS_TEMPLATE='sma_sunny_island')
        if profile=='modbus_template':
            with clock(101):
                workers.append(PrimaryStorageModbusWorker(s,cfg,client_factory=factory,
                    monotonic_fn=lambda:time.monotonic(),wall_time_fn=lambda:time.time()))
        return c,s,cfg,b,r
    def report(c,cfg,r,mono,seq,*,started=None):
        if c.state.command_desired_signed_target_w>0 and not first:first.append(mono)
        raw=1000 if change_after_charge and first else power
        v=deepcopy(r);v['properties']['electricLevel']=level
        if cap_stop and first:
            v['properties']['chargeMaxLimit']=0
        with clock(mono):
            if not (stale and first):
                if workers:
                    requested_power[0]=raw
                    if plant: plant[0].power=raw
                    workers[0].poll_once()
                else:
                    send(c.mqtt,'second_battery_power',raw)
                    send(c.mqtt,'second_battery_soc',19)
        return original_report(c,cfg,v,mono,seq,started=started)
    def finish(c,cfg,epoch):
        result=original_finish(c,cfg,epoch);s=c.state;d=c._care_grid_shadow_decision
        extra.append(dict(primary_valid=s.second_battery_data_valid,primary_w=s.sma_battery_display_power,
            primary_profile=s.primary_storage_source_profile, exception=bool(d and d.allow_emergency_cross_charge_exception),
            primary_floor=s.primary_storage_current_discharge_floor_soc_percent,
            reason=getattr(d,'reason',None),command_effect_confirmed=s.command_effect_confirmed))
        return result
    try:
        with patch.object(n14,'startup',start),patch.object(n14,'report_at',report),patch.object(ZendureController,'finish_cycle',finish):
            rows=n14.run_scenario('primary_'+profile,duration=45)
        return [dict(row,**e) for row,e in zip(rows,extra)]
    finally:
        for w in workers:w.stop()



@pytest.mark.parametrize('profile', ['modbus_template', 'evcc_standard'])
def test_emergency_economic_exception_keeps_current_charge(profile):
    trace = primary_trace(9, 1000, profile=profile)
    rows = n14.active_rows(trace)
    assert all(r['primary_valid'] and r['primary_w'] == -1000 for r in rows)
    assert all(r['exception'] and r['need'] == 'EMERGENCY' and r['desired_w'] == 1200 for r in rows)
    assert sum(k == 'input_limit' and int(v)>0 for r in rows for k,v in r['publishes']) == 1
    assert not n14.short_pairs(trace)
    assert all(not r['live_mqtt'] for r in rows)
    assert any(r['admitted_ac'] == 1200 for r in rows)
    assert not any(k == 'output_limit' and int(v)>0 for r in rows for k,v in r['publishes'])


@pytest.mark.parametrize('profile', ['modbus_template', 'evcc_standard'])
def test_regular_care_cannot_use_emergency_exception(profile):
    rows = primary_trace(13, 1000, profile=profile)
    assert all(r['primary_valid'] and r['primary_w'] == -1000 for r in rows)
    assert all(not r['exception'] and r['desired_w'] == 0 for r in rows)
    assert any(r['reason'] == 'primary_conditions_wait' for r in rows)
    assert not any(k in ('input_limit','output_limit') and int(v)>0 for r in rows for k,v in r['publishes'])


@pytest.mark.parametrize('profile', ['modbus_template', 'evcc_standard'])
def test_regular_care_at_neutral_primary_remains_eligible(profile):
    trace=primary_trace(13,0,profile=profile)
    rows=n14.active_rows(trace)
    assert all(r['primary_valid'] and r['primary_w'] == 0 for r in rows)
    assert all(not r['exception'] and r['desired_w'] == 1200 for r in rows)
    assert any(r['admitted_ac'] == 1200 for r in rows)
    assert not n14.short_pairs(trace)


@pytest.mark.parametrize('profile', ['modbus_template', 'evcc_standard'])
def test_regular_charge_stops_on_new_opposing_primary_flow(profile):
    trace=primary_trace(13,0,change_after_charge=True,profile=profile)
    rows=n14.active_rows(trace)
    first,following=rows[:2]
    assert first['desired_w'] == 1200 and not first['exception']
    assert following['primary_valid'] and following['primary_w'] == -1000
    assert following['desired_w'] == 0 and following['neutral_active']
    assert ('input_limit','0') in following['publishes']
    assert not any(k in ('input_limit','output_limit') and int(v)>0 for r in rows[1:] for k,v in r['publishes'])


@pytest.mark.parametrize('profile', ['modbus_template', 'evcc_standard'])
def test_regular_charge_loses_eligibility_when_primary_receipt_expires(profile):
    trace=primary_trace(13,0,stale=True,profile=profile)
    rows=n14.active_rows(trace)
    stop=next(r for r in rows[1:] if r['desired_w']==0)
    # The Care policy has its own existing 15 s receipt limit. No new timeout.
    assert stop['t']-rows[0]['t'] == 15
    assert stop['reason'] == 'primary_conditions_wait' and stop['neutral_active']
    assert ('input_limit','0') in stop['publishes']
    assert not any(k in ('input_limit','output_limit') and int(v)>0 for r in rows if r['t']>=stop['t'] for k,v in r['publishes'])


@pytest.mark.parametrize('profile', ['modbus_template', 'evcc_standard'])
def test_emergency_exception_never_overrides_zero_device_charge_cap(profile):
    trace=primary_trace(9,1000,cap_stop=True,profile=profile)
    rows=n14.active_rows(trace)
    assert rows[0]['exception'] and rows[0]['desired_w']==1200
    assert rows[1]['desired_w']==0 and rows[1]['neutral_active']
    assert ('input_limit','0') in rows[1]['publishes']
    assert not any(k in ('input_limit','output_limit') and int(v)>0 for r in rows[1:] for k,v in r['publishes'])
