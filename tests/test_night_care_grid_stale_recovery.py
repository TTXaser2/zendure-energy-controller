# SPDX-License-Identifier: AGPL-3.0-or-later
"""Night/Care stale HOLD recovery with real admission/command/ready consumers.
Original CP406 failing characterization is retained byte-for-byte in CP414.
No device I/O; only external transports, source boundary and clock are fixtures.
"""
from datetime import datetime
from unittest.mock import patch
import time
from state import ControllerState, SafeStateCause
import pytest
from tests.test_p0_staged_preparation_dispatch import live, calls, zero_report
from tests.test_p0_neutral_observation_span import clock
from tests.test_v18_3_wp2_grid_clock import meter
from tests.test_battery_care_discharge_floor import care_cfg
from tests.test_v18_3_wp2_primary_clock import set_primary
from web_ui import build_ready_payload, build_status_view_payload
from live_status import build_live_status
from operational_events import OperationalEventJournal

REASON='SMA Home Manager direkt Netzleistungsdaten nicht aktuell'

class NightClock(datetime):
    @classmethod
    def now(cls, tz=None):
        return cls(2026,12,12,0,14,9,tzinfo=tz)

@pytest.fixture(autouse=True)
def no_network():
    with patch('requests.sessions.Session.request',side_effect=AssertionError('unexpected HTTP request')) as http, \
         patch('socket.socket.connect',side_effect=AssertionError('unexpected socket connect')) as conn, \
         patch('socket.socket.sendto',side_effect=AssertionError('unexpected socket sendto')) as sendto, \
         patch('controller_logic.datetime',NightClock), \
         patch('web_ui.replay_service_available',return_value=False): # independent analysis-service probe isolated
        yield
        http.assert_not_called();conn.assert_not_called();sendto.assert_not_called()

class Scenario:
    def __init__(self):
        self.c,self.s,self.cfg,self.b,self.r=live(0,0)
        self.cfg.update({k:v for k,v in care_cfg(
            NIGHT_DISCHARGE_ENABLED=False,NIGHT_START_HOUR=21,NIGHT_START_MINUTE=30,
            NIGHT_END_HOUR=5,NIGHT_END_MINUTE=30,NIGHT_DISCHARGE_STOP_SOC_PERCENT=35,
            BATTERY_CARE_RESERVE_SOC_PERCENT=20,BATTERY_CARE_GRID_TRIGGER_SOC_PERCENT=15,
            BATTERY_CARE_EMERGENCY_SOC_PERCENT=12,GRID_METER_SOURCE='sma_energy_meter_udp',
            SMA_ENERGY_METER_STALE_TIMEOUT_SECONDS=15,SHELLY_STALE_TIMEOUT_SECONDS=15,
            CROSS_CHARGE_ENABLED=True,SECOND_BATTERY_INTEGRATION_ENABLED=True,
            SECOND_BATTERY_SOURCE_PROFILE='modbus_template',SECOND_BATTERY_STALE_TIMEOUT_SECONDS=30
        ).items() if k.startswith(('BATTERY_CARE_','NIGHT_','GRID_METER_','SMA_ENERGY_METER_',
            'SHELLY_STALE_','CROSS_CHARGE_','SECOND_BATTERY_','REST_SURPLUS_')) or k in {
            'MIN_SOC_PERCENT','MAX_SOC_PERCENT','MANUAL_MODE','DEADBAND_W','MOVING_AVERAGE_SAMPLES'}})
        self.c.sma_energy_meter=meter(epoch=1100,mono=100,power=1195.9)
        self.c.csv_logger.log=lambda cfg,row:{} # isolated measurement sink, no production files
        self.r['properties']['electricLevel']=19
        self.seq=1; self.trace=[]
    def cycle(self,t,grid=None,*,refresh_report=True,actual=0,readback=0,refresh_primary=True,report_started=None):
        if refresh_report:
            self.seq+=1
            # zero_report builds the same immutable worker evidence used by existing P0 QA.
            if actual or readback:
                from tests.test_p0_issued_http_observation import matching, report_at
                matching(self.r,readback,actual)
                report_at(self.c,self.cfg,self.r,t,self.seq,started=t-.1)
            else: zero_report(self.c,self.cfg,self.r,t,self.seq,'Output mode',started=report_started)
        with clock(t):
            if grid is not None:
                m=self.c.sma_energy_meter._snapshot
                m.last_power_w=grid;m.last_received_epoch=1000+t-.3;m.last_received_monotonic=t-.3
            # Controlled normalized Modbus collector boundary (not a raw Modbus wire test).
            s=self.s
            if refresh_primary:
                set_primary(s)
                s.last_sma_battery_update_epoch=1000+t;s.last_sma_battery_update_monotonic=t
                s.primary_storage_last_success_monotonic=t
                s.primary_storage_current_discharge_floor_last_update_monotonic=t
                s.primary_storage_current_discharge_floor_last_update_epoch=1000+t
                s.sma_battery_power=-580;s.sma_battery_soc=26
            self.c.run_once(self.cfg);self.c.finish_cycle(self.cfg,time.time())
            ready=build_ready_payload(self.cfg,s.readiness_snapshot())
            view=build_status_view_payload(self.cfg,s.snapshot(),events=[])
            live_data=build_live_status(self.cfg,s,sma_energy_meter_client=self.c.sma_energy_meter)
            row={'t':t,'mode':s.current_mode,'reason':s.control_reason,'ready':ready['ready'],
                'failed_checks':ready['failed_checks'],'checks':ready['checks'],'live_grid':live_data['grid'],
                'view_mode':view['mode'],'view_system':view['system'],'view_grid':view['grid'],
                'guard':s.command_lifecycle_state,'neutral_active':s.command_neutralization_active,
                'cause':s.safe_state_cause,'target_w':s.current_target_power,'safe_counter':s.safe_state_counter,'active_limiters':list(s.active_limiters),
                'mock_publishes':calls(self.b),'last_error':s.last_error,'last_error_time':s.last_error_time}
            self.trace.append(row);return row
    def healthy(self,night=True):
        for t in (101,109,116):row=self.cycle(t,1195.9)
        assert row['mode']=='HOLD' and row['ready'] and row['guard']=='NEUTRALIZATION_CONFIRMED',row
        self.cfg['NIGHT_DISCHARGE_ENABLED']=night
        return row
    def stale(self):
        row=self.cycle(197)
        assert row['mode']=='SAFE_STATE' and 'grid_measurement' in row['failed_checks'] and row['reason']==REASON,row
        assert '81 s, Timeout 15 s' in row['last_error']
        assert row['cause'] == SafeStateCause.GRID_STALE
        return row
    def recover(self):
        for t,grid in ((198,1195.9),(205,1190.0),(212,1191.7),(219,1190.0)):row=self.cycle(t,grid)
        return row


def test_01_shm_recovery_preserves_diagnostics_and_history():
    a=Scenario();a.healthy();bad=a.stale();end=a.recover()
    assert end['mode']=='HOLD' and end['reason']!=REASON
    assert end['ready'] and end['failed_checks']==[] and len(end['checks'])==10
    assert end['cause']==SafeStateCause.NONE
    assert end['guard']=='NEUTRALIZATION_CONFIRMED' and not end['neutral_active']
    assert all(end['checks'][k]['ok'] for k in end['checks'] if k!='controller')
    assert end['live_grid']['fresh'] and end['live_grid']['valid'] and end['live_grid']['plausible']
    assert end['view_mode']['mode']=='HOLD' and end['view_mode']['reason']!=REASON
    assert end['view_system']['critical_text']!=REASON and end['view_grid']['valid']
    assert end['checks']['controller']['consecutive_errors']==0
    assert end['safe_counter']==bad['safe_counter'] and end['last_error']==bad['last_error']
    assert end['target_w']==0 and end['mock_publishes']==[]
    assert len({r['live_grid']['sample_epoch'] for r in a.trace[-4:]})==4


def test_02_day_comparison_recovers():
    a=Scenario();a.healthy(night=False);bad=a.stale();end=a.recover()
    assert end['mode']=='HOLD' and end['ready'] and end['guard']=='NEUTRALIZATION_CONFIRMED'
    assert end['last_error']==bad['last_error'] and end['reason']!=REASON
    assert end['target_w']==0 and end['mock_publishes']==[]


def test_03_stale_cache_not_relabelled_fresh():
    a=Scenario();a.healthy();a.stale();row=a.cycle(198,1195.9);stamp=row['live_grid']['sample_epoch']
    row=a.cycle(205);assert row['live_grid']['sample_epoch']==stamp
    row=a.cycle(214)
    assert not row['live_grid']['fresh'] and row['mode']=='SAFE_STATE' and 'grid_measurement' in row['failed_checks']
    assert row['target_w']==0 and not any(k in ('input_limit','output_limit') and int(v)>0 for k,v in row['mock_publishes'])


def test_04_invalid_grid_remains_unready():
    a=Scenario();a.healthy();a.stale();row=a.cycle(198,40000)
    assert row['mode']=='SAFE_STATE' and not row['live_grid']['valid'] and 'grid_measurement' in row['failed_checks']
    assert row['target_w']==0


def test_05_missing_neutral_confirmation_not_a_recovery():
    a=Scenario();a.healthy();a.stale();row=a.cycle(198,1195.9)
    assert row['neutral_active'] and row['guard']!='NEUTRALIZATION_CONFIRMED'
    row=a.cycle(205,1190,refresh_report=False)
    assert row['mode']=='SAFE_STATE' and row['neutral_active'] and row['target_w']==0


def test_06_stop_hold_never_reopens_output():
    a=Scenario();a.healthy();a.stale();a.cfg['MANUAL_MODE']='STOP_HOLD';end=a.recover()
    assert end['mode']=='STOP_HOLD' and end['target_w']==0
    assert not any(k in ('input_limit','output_limit') and int(v)>0 for k,v in end['mock_publishes'])


def test_07_grid_incident_resolve_separate_from_mode(tmp_path):
    a=Scenario();a.healthy();a.cfg['OPERATIONAL_EVENTS_DB_PATH']=str(tmp_path/'journal.sqlite3')
    j=OperationalEventJournal(lambda:a.cfg,a.s,sma_energy_meter_client=a.c.sma_energy_meter)
    db=j._connect()
    try:
        a.stale()
        with clock(197):j._observe(db,a.s.snapshot())
        a.cycle(204)
        with clock(204):j._observe(db,a.s.snapshot())
        opened=db.execute("select status from operational_events where event_type='grid_telemetry_stale'").fetchall()
        assert opened==[('open',)]
        a.cycle(205,1195.9)
        with clock(205):j._observe(db,a.s.snapshot())
        row=a.cycle(212,1190)
        with clock(212):j._observe(db,a.s.snapshot())
        resolved=db.execute("select status from operational_events where event_type='grid_telemetry_stale'").fetchall()
        # The incident closes independently. The final-cycle effect monitor
        # has only just confirmed neutrality; the next cycle can exit.
        assert resolved==[('resolved',)] and row['mode']=='SAFE_STATE'
        assert row['guard']=='NEUTRALIZATION_CONFIRMED' and not row['neutral_active']
        previous=row['mock_publishes']
        row=a.cycle(219,1190)
        with clock(219):j._observe(db,a.s.snapshot())
        assert row['mode']=='HOLD' and row['ready'] and row['mock_publishes']==previous
        assert db.execute("select status from operational_events where event_type='grid_telemetry_stale'").fetchall()==[('resolved',)]
    finally:db.close()


def test_08_intended_shm_recovery_contract():
    """Exact original target assertion; red on CP406, must become green."""
    a=Scenario();a.healthy();a.stale();end=a.recover()
    assert end['guard']=='NEUTRALIZATION_CONFIRMED'
    assert all(v['ok'] for k,v in end['checks'].items() if k!='controller')
    assert end['mode']=='HOLD', 'Known recovery defect: healthy and neutral but latched SAFE_STATE'
    assert end['ready'] and end['reason']!=REASON and end['target_w']==0


def test_09_active_late_effect_guard_is_not_a_recovery():
    a=Scenario();a.healthy();a.stale()
    with clock(197.5):a.c._activate_late_effect_guard('DISCHARGE','CHARGE',250,'SYNTHETIC_GUARD')
    row=a.cycle(198,1195.9,actual=300)
    assert row['mode']=='SAFE_STATE' and row['target_w']==0
    assert row['checks']['command_guards']['late_effect_guard_active']
    assert not row['checks']['command_guards']['ok']
    assert not any(k in ('input_limit','output_limit') and int(v)>0 for k,v in row['mock_publishes'])


def test_10_shared_shelly_branch_recovers():
    from tests.test_operation_priority import OkShelly,FailingShelly
    a=Scenario();a.cfg['GRID_METER_SOURCE']='shelly_http';a.c.shelly=OkShelly(1190)
    a.healthy();a.c.shelly=FailingShelly();bad=a.cycle(197)
    reason='Shelly-kompatible HTTP-Quelle Netzleistungsdaten nicht aktuell'
    assert bad['mode']=='SAFE_STATE' and bad['reason']==reason and bad['cause']==SafeStateCause.GRID_STALE
    a.c.shelly=OkShelly(1190);end=a.recover()
    assert end['mode']=='HOLD' and end['reason']!=reason and end['ready'] and end['failed_checks']==[]
    assert end['guard']=='NEUTRALIZATION_CONFIRMED' and end['target_w']==0


@pytest.mark.parametrize('text',[REASON,'Grid telemetry stale','changed diagnostic text',''])
def test_technical_cause_independent_of_display_text(text):
    a=Scenario();a.healthy();bad=a.stale()
    a.s.control_reason=text
    end=a.recover()
    assert end['mode']=='HOLD' and end['ready'] and end['cause']==SafeStateCause.NONE
    assert end['last_error']==bad['last_error'] and end['mock_publishes']==bad['mock_publishes']


@pytest.mark.parametrize('text',[REASON,'Nachtmodus blockiert: Zendure SOC fehlt oder ist veraltet'])
def test_unknown_or_replaced_cause_cannot_use_old_display_text(text):
    a=Scenario();a.healthy();a.stale()
    with clock(197.5):
        a.c.safe_state('Other fault')
    assert a.s.safe_state_cause==SafeStateCause.UNKNOWN
    a.s.control_reason=text
    end=a.recover()
    assert end['mode']=='SAFE_STATE' and end['cause']==SafeStateCause.UNKNOWN
    assert not end['ready'] and end['target_w']==0


def test_new_fault_and_exit_reset_cause_even_when_mode_unchanged():
    s=ControllerState()
    assert s.safe_state_cause==SafeStateCause.NONE and s.safe_state_entered_monotonic is None
    with clock(100):s.set_mode('SAFE_STATE',safe_state_cause=SafeStateCause.GRID_STALE)
    with clock(101):s.set_mode('SAFE_STATE',safe_state_cause=SafeStateCause.NIGHT_SOC_STALE)
    assert s.safe_state_cause==SafeStateCause.NIGHT_SOC_STALE and s.safe_state_entered_monotonic==101
    with clock(102):s.set_mode('SAFE_STATE')
    assert s.safe_state_cause==SafeStateCause.UNKNOWN and s.safe_state_entered_monotonic==102
    with clock(103):s.set_mode('STOP_HOLD')
    assert s.safe_state_cause==SafeStateCause.NONE and s.safe_state_entered_monotonic is None
    s.set_mode('SAFE_STATE')
    assert s.safe_state_cause==SafeStateCause.UNKNOWN


def test_old_grid_receipt_cannot_clear_fault_even_if_timeout_extended():
    a=Scenario();a.healthy();a.stale();a.cfg['SMA_ENERGY_METER_STALE_TIMEOUT_SECONDS']=120
    for t in (198,205,212):
        row=a.cycle(t)
        assert row['mode']=='SAFE_STATE' and row['cause']==SafeStateCause.GRID_STALE
    a.cfg['SMA_ENERGY_METER_STALE_TIMEOUT_SECONDS']=15
    assert a.cycle(219,1190)['mode']=='HOLD'


def test_required_primary_must_be_current():
    a=Scenario();a.healthy();a.stale()
    a.s.last_sma_battery_update_monotonic=150
    a.s.primary_storage_last_success_monotonic=150
    for t in (198,205,212):
        row=a.cycle(t,1190,refresh_primary=False)
        assert row['mode']=='SAFE_STATE' and row['target_w']==0
    assert a.cycle(219,1190)['mode']=='HOLD'


def test_http_started_before_fault_cannot_support_exit():
    a=Scenario();a.healthy();a.stale();a.cycle(198,1190);a.cycle(205,1190)
    row=a.cycle(212,1190,report_started=196.9)
    assert row['mode']=='SAFE_STATE' and row['target_w']==0
    # The rejected request resets the existing observation window, not just
    # the presentation gate. Two fresh reports span the existing six seconds.
    first=a.cycle(219,1190)
    assert first['mode']=='SAFE_STATE' and first['neutral_active']
    confirmed=a.cycle(226,1190)
    assert confirmed['mode']=='SAFE_STATE' and confirmed['guard']=='NEUTRALIZATION_CONFIRMED'
    end=a.cycle(233,1190)
    assert end['mode']=='HOLD' and end['ready'] and end['mock_publishes']==[]


@pytest.mark.parametrize('actual,readback',[(300,0),(0,300)])
def test_non_neutral_current_evidence_blocks_exit(actual,readback):
    a=Scenario();a.healthy();a.stale();a.cycle(198,1190);a.cycle(205,1190)
    row=a.cycle(212,1190,actual=actual,readback=readback)
    assert row['mode']=='SAFE_STATE' and row['target_w']==0
    assert not any(k in ('input_limit','output_limit') and int(v)>0 for k,v in row['mock_publishes'])


@pytest.mark.parametrize('text',['Nachtmodus blockiert: Zendure SOC fehlt oder ist veraltet','SOC stale',''])
def test_night_soc_stale_real_admission_recovers(text):
    a=Scenario();a.healthy()
    row=a.cycle(220,1190,refresh_report=False)
    assert row['mode']=='SAFE_STATE' and row['cause']==SafeStateCause.NIGHT_SOC_STALE
    a.s.control_reason=text
    for t in (221,228,235,242):
        previous=calls(a.b)
        row=a.cycle(t,1190)
        if row['mode']=='HOLD':
            assert row['ready'] and row['cause']==SafeStateCause.NONE and row['target_w']==0
            assert row['mock_publishes']==previous
            break
    else:pytest.fail('qualified SOC recovery did not exit SAFE_STATE')
    assert not any(k in ('input_limit','output_limit') and int(v)>0 for k,v in calls(a.b))


def test_repeated_stale_reenters_safe_state():
    a=Scenario();a.healthy();a.stale();assert a.recover()['mode']=='HOLD'
    row=a.cycle(300)
    assert row['mode']=='SAFE_STATE' and row['cause']==SafeStateCause.GRID_STALE
    assert not row['ready'] and row['target_w']==0


@pytest.mark.parametrize('attr,value',[
    ('command_unresolved_write_history',{'state':'OPEN_HISTORY'}),
    ('command_continuity_arm_failed',True),
    ('command_unresolved_persistence','DEGRADED'),
    ('command_uncertain_mqtt_active',True),
    ('command_not_effective_active',True),
    ('command_neutralization_active',True),
    ('command_late_effect_guard_active',True),
    ('command_desired_signed_target_w',None),
    ('command_desired_input_limit_w',None),
    ('last_input_power',None),
    ('command_effect_confirmed',False),
])
def test_single_guard_or_missing_zero_blocks_otherwise_qualified_exit(attr,value):
    a=Scenario();a.healthy();a.stale();a.cycle(198,1190);row=a.cycle(205,1190)
    assert row['mode']=='SAFE_STATE' and row['guard']=='NEUTRALIZATION_CONFIRMED'
    with clock(206):
        assert a.c.read_grid_power(a.cfg)
        assert a.s.stale_recovery_measurements_current(a.cfg,primary_required=True)
        assert a.c._post_operation_neutral_group(a.cfg,a.s.safe_state_entered_monotonic,30) is not None
        original=getattr(a.s,attr);setattr(a.s,attr,value)
        before=calls(a.b);a.c._recover_night_care_stale_hold(a.cfg)
        assert a.s.current_mode=='SAFE_STATE' and calls(a.b)==before
        setattr(a.s,attr,original)
        a.c._recover_night_care_stale_hold(a.cfg)
        assert a.s.current_mode=='HOLD' and calls(a.b)==before
