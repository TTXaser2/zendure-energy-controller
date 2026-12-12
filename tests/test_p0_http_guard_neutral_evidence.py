# SPDX-License-Identifier: AGPL-3.0-or-later
"""Post-operation neutral evidence: observations are not queue quiescence."""
import pytest
from tests.test_p0_issued_http_observation import issued, matching, report_at
from tests.test_p0_neutral_observation_span import clock, evaluate
from tests.test_v18_3_wp2_integrated_command_transport import send, forbid_real_http


def guard():
    c,s,cfg,b,r=issued(650)
    with clock(102):
        c._activate_late_effect_guard('CHARGE','DISCHARGE',-500,'TEST')
    rec=s.command_last_accepted_dispatch
    matching(r,0,0);r['properties']['acMode']=rec.desired.ac_mode
    with clock(102):c._store_signed_target(0,'TEST','TEST','TEST')
    return c,s,cfg,b,r


def monitor(c,s,cfg,mono):
    with clock(mono):
        s.update_zendure_mqtt_status(cfg)
        c.update_command_effect_monitor(cfg)


def test_http_stable_neutrality_observed_without_fence_release_or_extra_write():
    c,s,cfg,b,r=guard();before=b.client.publish.call_count
    report_at(c,cfg,r,104,2,started=103);monitor(c,s,cfg,104)
    assert c._late_effect_guard_neutral_observation_count==1
    report_at(c,cfg,r,111,3,started=110);monitor(c,s,cfg,111)
    assert c._late_effect_guard_neutral_observation_count==2
    assert 'Neutralitätsnachweis stabil' in s.command_effect_reason
    assert c._late_effect_guard_active and not s.command_effect_confirmed
    assert b.client.publish.call_count==before
    monitor(c,s,cfg,112)
    assert c._late_effect_guard_neutral_observation_count==2
    assert c._late_effect_guard_active


@pytest.mark.parametrize('started',[None,101,102,105,float('nan')])
def test_request_start_must_postdate_guard_zero(started):
    c,s,cfg,b,r=guard();before=b.client.publish.call_count
    report_at(c,cfg,r,104,2,started=started);monitor(c,s,cfg,104)
    assert c._late_effect_guard_neutral_observation_count==0
    assert c._late_effect_guard_active
    assert b.client.publish.call_count==before


def test_early_distinct_reports_and_elapsed_cache_not_stability():
    c,s,cfg,b,r=guard()
    report_at(c,cfg,r,104,2,started=103);monitor(c,s,cfg,104)
    report_at(c,cfg,r,106,3,started=105);monitor(c,s,cfg,106)
    monitor(c,s,cfg,112)
    assert 'Neutralitätsnachweis stabil' not in s.command_effect_reason
    assert c._late_effect_guard_active and c._late_effect_guard_neutral_observation_count==2
    report_at(c,cfg,r,113,4,started=112);monitor(c,s,cfg,113)
    assert 'Neutralitätsnachweis stabil' in s.command_effect_reason
    assert c._late_effect_guard_active


@pytest.mark.parametrize('case',['worker','foreign','missing_core','power_conflict','unadmitted'])
def test_invalidated_http_group_resets_neutral_window(case):
    c,s,cfg,b,r=guard();report_at(c,cfg,r,104,2,started=103);monitor(c,s,cfg,104)
    assert c._late_effect_guard_neutral_observation_count==1
    if case=='foreign':r['sn']='OTHER'
    if case=='missing_core':r['properties'].pop('outputLimit')
    if case=='power_conflict':
        with clock(109):send(b,'grid_input_power',400)
    report_at(c,cfg,r,111,3,started=110)
    if case=='worker':c.zendure_api_worker.request_stop()
    if case=='unadmitted':c.zendure_api_worker._publish(data_success_sequence=4)
    monitor(c,s,cfg,111)
    assert c._late_effect_guard_active and not s.command_effect_confirmed
    assert c._late_effect_guard_neutral_observation_count==0


def test_existing_release_path_rejects_pre_write_http_even_if_response_is_later():
    c,s,cfg,b,r=guard();before=b.client.publish.call_count
    report_at(c,cfg,r,135,2,started=101)
    evaluate(c,cfg,135)
    assert c._late_effect_guard_active and c._late_effect_guard_neutral_observation_count==0
    # An unqualified observation of zero is not a confirmed failed write.
    assert b.client.publish.call_count==before
    report_at(c,cfg,r,137,3,started=136);evaluate(c,cfg,137)
    assert c._late_effect_guard_neutral_observation_count==1


def test_observation_only_window_cannot_seed_legacy_release_window():
    c,s,cfg,b,r=guard()
    report_at(c,cfg,r,104,2,started=103);monitor(c,s,cfg,104)
    report_at(c,cfg,r,111,3,started=110);monitor(c,s,cfg,111)
    assert c._late_effect_guard_neutral_observation_count==2
    # Direct call models the established qualified release route. It needs a
    # new stabilization window, not the previous observation-only series.
    evaluate(c,cfg,111)
    assert c._late_effect_guard_active and c._late_effect_guard_neutral_observation_count==1


def deduped_mismatch_guard(sign=1):
    """Reach the guard through ordinary FIXED cycles, without active dispatch."""
    from tests.test_p0_staged_preparation_dispatch import live, calls
    from tests.test_v18_3_wp2_integrated_command_transport import send
    c,s,cfg,b,r=live(sign*650,0)
    cfg.update(MANUAL_MODE='FIXED_CHARGE' if sign>0 else 'FIXED_DISCHARGE',
        MANUAL_FIXED_CHARGE_POWER_W=650,MANUAL_FIXED_DISCHARGE_POWER_W=650,
        MANUAL_FIXED_CHARGE_TARGET_SOC=95,MANUAL_FIXED_DISCHARGE_TARGET_SOC=20,NIGHT_DISCHARGE_ENABLED=False,
        BATTERY_CARE_ENABLED=False,COMMAND_EFFECT_TIMEOUT_SECONDS=10,
        COMMAND_EFFECT_FORCE_RESEND_SECONDS=120)
    for i,t in enumerate((101,106,112)):
        with clock(t):
            for k,v in [('battery_soc',66),('grid_input_power',0),('output_home_power',0),
                        ('smart_mode_state','ON'),('ac_mode_state','Input mode' if sign>0 else 'Output mode'),
                        ('input_limit_state',650 if sign>0 else 0),('output_limit_state',650 if sign<0 else 0)]:
                send(b,k,v)
            report_at(c,cfg,r,t,i+2,started=t-.1)
        fixed_cycle(c,s,cfg,t+.1)
    assert s.command_not_effective_active and calls(b)==[]
    assert c._last_active_dispatch_for_fence is None
    cfg.update(MANUAL_MODE='FIXED_DISCHARGE' if sign>0 else 'FIXED_CHARGE',
               MANUAL_FIXED_DISCHARGE_POWER_W=550,MANUAL_FIXED_CHARGE_POWER_W=550)
    fixed_cycle(c,s,cfg,113)
    assert c._late_effect_guard_active and not s.has_unresolved_write
    assert calls(b)==[('input_limit','0'),('output_limit','0')]
    return c,s,cfg,b,r


def fixed_cycle(c,s,cfg,t):
    with clock(t):
        s.update_zendure_mqtt_status(cfg)
        c.run_once(cfg)
        s.update_data_validity_model(cfg)
        c._update_command_readback_diagnostics(cfg)
        c.update_command_effect_monitor(cfg)


@pytest.mark.parametrize('sign',[1,-1])
def test_deduped_mismatch_guard_can_exit_on_http_only_and_current_fixed_intent(sign):
    from tests.test_p0_staged_preparation_dispatch import calls,zero_report
    c,s,cfg,b,r=deduped_mismatch_guard(sign)
    mode='Input mode' if sign>0 else 'Output mode'
    zero_report(c,cfg,r,220,6,mode);fixed_cycle(c,s,cfg,220.1)
    zero_report(c,cfg,r,223,7,mode);fixed_cycle(c,s,cfg,223.1)
    fixed_cycle(c,s,cfg,227)  # elapsed cached report must not release
    assert c._late_effect_guard_active and len(calls(b))==2
    zero_report(c,cfg,r,228,8,mode);fixed_cycle(c,s,cfg,228.1)
    assert not c._late_effect_guard_active and not s.zendure_mqtt_live_confirmed
    assert len(calls(b))==2  # monitor did not replay the stored target
    cfg['MANUAL_MODE']='FIXED_CHARGE' if sign>0 else 'FIXED_DISCHARGE'  # supersede old pending intent
    cfg['MANUAL_FIXED_CHARGE_POWER_W']=cfg['MANUAL_FIXED_DISCHARGE_POWER_W']=450
    zero_report(c,cfg,r,229,9,mode);fixed_cycle(c,s,cfg,229.1)
    zero_report(c,cfg,r,236,10,mode);fixed_cycle(c,s,cfg,236.1)
    assert calls(b)[-1]==('input_limit' if sign>0 else 'output_limit','450')
    assert all(k!=('output_limit' if sign>0 else 'input_limit') or v=='0' for k,v in calls(b))
    assert not s.has_unresolved_write


@pytest.mark.parametrize('fault',['socket','pending_unknown','stop'])
def test_deduped_mismatch_guard_http_stability_does_not_authorize_unsafe_write(fault):
    from tests.test_p0_staged_preparation_dispatch import calls,zero_report
    from types import SimpleNamespace
    c,s,cfg,b,r=deduped_mismatch_guard()
    zero_report(c,cfg,r,220,6,'Input mode');fixed_cycle(c,s,cfg,220.1)
    if fault=='socket':
        # Actual socket observation, not a fictional failed device ACK.
        import paho.mqtt.client as mqtt
        b.client=mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    elif fault=='pending_unknown':
        with clock(222):
            b.client.publish.return_value=SimpleNamespace(rc=None)
            c._resend_late_effect_guard_neutralization('TEST_UNKNOWN_ZERO')
        assert s.has_unresolved_write
    else:
        cfg['MANUAL_MODE']='STOP_HOLD'
    zero_report(c,cfg,r,228,7,'Input mode')
    try:
        fixed_cycle(c,s,cfg,228.1)
        if fault!='socket':
            assert all(k not in {'input_limit','output_limit'} or int(v)==0 for k,v in calls(b))
        if fault in {'socket','pending_unknown'}:
            assert c._late_effect_guard_active
        if fault=='pending_unknown':
            assert s.has_unresolved_write
        if fault=='stop':
            zero_report(c,cfg,r,236,8,'Input mode');fixed_cycle(c,s,cfg,236.1)
            assert all(k not in {'input_limit','output_limit'} or int(v)==0 for k,v in calls(b))
    finally:
        if fault=='socket': b.client._sock_close()


@pytest.mark.parametrize('previous_sign',[-1,1])
def test_fixed_target_guard_diagnosis_is_not_a_power_cap(previous_sign,tmp_path):
    """O5: actual blocked fixed-mode cycle, not an artificial status fixture."""
    from tests.test_p0_staged_preparation_dispatch import calls,zero_report
    from tests.test_v12_11_2_rc19_status_diagnostics_stabilization import payload as status_payload
    from measurement_v4 import MeasurementV4Logger
    from tests.test_measurement_v4_writer import base_config
    import csv
    c,s,cfg,b,r=deduped_mismatch_guard(previous_sign)
    cfg.update(base_config(str(tmp_path)))
    cfg.update(MANUAL_MODE='FIXED_CHARGE' if previous_sign<0 else 'FIXED_DISCHARGE',
               MANUAL_FIXED_CHARGE_POWER_W=800,MANUAL_FIXED_DISCHARGE_POWER_W=800,
               MANUAL_FIXED_CHARGE_TARGET_SOC=95,MANUAL_FIXED_DISCHARGE_TARGET_SOC=20)
    r['properties']['electricLevel']=11 if previous_sign<0 else 66
    zero_report(c,cfg,r,220,6,'Output mode' if previous_sign<0 else 'Input mode')
    before=calls(b); c.csv_logger=MeasurementV4Logger()
    try:
        with clock(220.1):
            c.run_once(cfg);c.finish_cycle(cfg,1220.1);v=s.snapshot()
    finally:c.csv_logger.close()
    assert calls(b)==before and c._late_effect_guard_active
    assert v['target_power_limit_reason']=='LATE_EFFECT_GUARD'
    assert 'blocked (LATE_EFFECT_GUARD)' in v['last_control_action']
    mode=status_payload(cfg,v)['mode']
    assert mode['limit_reason']=='LATE_EFFECT_GUARD'
    assert mode['limit_text']=='Steuerung gesperrt: Neutralisierungsprüfung noch offen'
    assert mode['target_label']=='Aktuelles Ziel' and mode['target_raw']==0
    assert s.graph_history[-1]['protection_manual_execution_reason']=='LATE_EFFECT_GUARD'
    files=list(tmp_path.glob('*.csv')); assert len(files)==1
    with files[0].open(newline='') as f: row=next(csv.DictReader(f,delimiter=';'))
    assert row['protection_manual_execution_reason']=='LATE_EFFECT_GUARD'
    assert float(row["protection_manual_requested_signed_w"])==-previous_sign*800
    assert row['protection_manual_execution_status']=='BLOCKED'
    assert not s.command_not_effective_active


def test_critical_care_guard_omission_before_new_mismatch_timer(tmp_path):
    """M5b: a real guard blocks a new E episode even before a new timeout."""
    from contextlib import closing
    from operational_events import OperationalEventJournal
    from tests.test_p0_protection_omission_history import rows,status_payload
    from tests.test_battery_care_discharge_floor import care_cfg
    from tests.test_p0_staged_preparation_dispatch import calls,zero_report
    c,s,cfg,b,r=deduped_mismatch_guard(-1)
    cfg.update({k:v for k,v in care_cfg().items() if k.startswith('BATTERY_CARE_')})
    cfg.update(MANUAL_MODE='AUTO',OPERATIONAL_EVENTS_DB_PATH=str(tmp_path/'journal.sqlite3'))
    r['properties']['electricLevel']=11
    zero_report(c,cfg,r,220,6,'Output mode')
    before=calls(b)
    with clock(220.1):
        c.run_once(cfg);c.finish_cycle(cfg,1220.1);v=s.snapshot()
    assert calls(b)==before and c._late_effect_guard_active
    assert not s.command_not_effective_active
    assert c._command_tracking_mismatch_start_epoch is None
    assert s.graph_history[-1]['protection_care_execution_reason']=='LATE_EFFECT_GUARD'
    assert s.graph_history[-1]['protection_care_attention_required']
    assert len(s.pending_protection_incident_entries())==1
    assert any('Kritischer Battery-Care-Bedarf' in w for w in status_payload(cfg,v)['system']['warnings'])
    j=OperationalEventJournal(lambda:cfg,s)
    with closing(j._connect()) as db:
        j._observe_protection_worker(db)
        incident=rows(db)
    assert len(incident)==1 and incident[0][1]=='open'
    assert incident[0][4]['initial_reason']=='LATE_EFFECT_GUARD'
    assert incident[0][4]['incident_reserve_soc']==40
    assert incident[0][4]['command_authority_confirmed'] is False
