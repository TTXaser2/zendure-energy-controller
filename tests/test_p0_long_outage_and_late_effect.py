"""Focused isolated checks against CP375; no production I/O."""
from contextlib import closing
from unittest.mock import patch
import paho.mqtt.client as mqtt
from tests.test_p0_http_unissued_startup_neutral import startup, observe, cycle
from tests.test_p0_neutral_observation_span import clock
from tests.test_p0_protection_omission_history import rows
from tests.test_v18_3_wp2_integrated_command_transport import setup, forbid_real_http
from tests.test_battery_care_discharge_floor import care_cfg
from operational_events import OperationalEventJournal
from web_ui import build_ready_payload, build_status_view_payload


def test_S2a_critical_outage_four_days_clock_jump_restart(tmp_path):
    c,s,cfg,b,r=startup()
    b.client=mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    cfg.update(MQTT_DISCONNECTED_SAFE_STATE=True, OPERATIONAL_EVENTS_DB_PATH=str(tmp_path/'journal.sqlite3'))
    s.instance_owner_lock_path=str(tmp_path/'owner.lock')
    j=OperationalEventJournal(lambda:cfg,s)
    try:
        with patch.object(b.client,'publish',wraps=b.client.publish) as p:
            observe(c,s,cfg,r,102,3); observe(c,s,cfg,r,109,4)
            with clock(110):
                c.run_once(cfg); c.finish_cycle(cfg,1110)
                assert s.protection_execution_observation.critical_care.attention_required
                assert s.protection_execution_observation.critical_care.reason=='MQTT_LOCAL_TRANSPORT_UNAVAILABLE'
                with closing(j._connect()) as db:
                    j._observe_protection_worker(db)
                    initial=rows(db)[0]
                    assert initial[1]=='open'
            # Both telemetry sources now have no new receipt for >4 days.
            with clock(366910, wall=500):
                c.run_once(cfg); c.finish_cycle(cfg,500)
                assert not s.soc_valid
                assert s.protection_execution_observation.critical_care.attention_required
                with closing(j._connect()) as db:
                    j._observe_protection_worker(db)
                    assert rows(db)==[initial]
                assert j.finalize_owner_protection_history()
            p.assert_not_called()
        # New controller and journal instance, no inherited live receipts or old intent.
        with clock(10, wall=600):
            c2,s2,cfg2,_,b2,_=setup(preferred_http=True,grid=0,level=11)
            cfg2.update({k:v for k,v in care_cfg().items() if k.startswith('BATTERY_CARE_')})
            cfg2.update(MANUAL_MODE='AUTO', MQTT_DISCONNECTED_SAFE_STATE=True, OPERATIONAL_EVENTS_DB_PATH=str(tmp_path/'journal.sqlite3'))
            s2.instance_owner_lock_path=str(tmp_path/'owner.lock')
            b2.client=mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
            try:
                c2.run_once(cfg2); c2.finish_cycle(cfg2,600)
                assert not s2.soc_valid and not s2.command_effect_confirmed
                assert s2.protection_demand_observation.care_threshold_need.level.value=='UNKNOWN'
                assert s2.protection_demand_observation.care_episode_need is None
                j2=OperationalEventJournal(lambda:cfg2,s2)
                with closing(j2._connect()) as db:
                    j2._observe_protection_worker(db)
                    assert rows(db)==[initial]
                ready=build_ready_payload(cfg2,s2.snapshot())
                assert not ready['ready'] and ready['protection']['goal_status']=='NOT_EVALUABLE'
                assert ready['protection']['http_write_authorized'] is False
                assert s2.mqtt_commands_sent==0
            finally: b2.client._sock_close()
    finally: b.client._sock_close()


def test_S3c_late_active_flow_after_qualified_zero_observation():
    from tests.test_p0_http_guard_neutral_evidence import guard, monitor
    from tests.test_p0_issued_http_observation import matching, report_at
    from tests.test_v18_3_wp2_integrated_command_transport import emit_mqtt
    from tests.test_p0_staged_preparation_dispatch import calls
    c,s,cfg,b,r=guard()
    observe_before=len(calls(b))
    report_at(c,cfg,r,104,2,started=103); monitor(c,s,cfg,104)
    report_at(c,cfg,r,111,3,started=110); monitor(c,s,cfg,111)
    assert c._late_effect_guard_active and c._late_effect_guard_neutral_observation_count==2
    assert len(calls(b))==observe_before
    matching(r,0,400)
    report_at(c,cfg,r,115,4,started=114)
    monitor(c,s,cfg,115)
    assert c._late_effect_guard_active and not s.command_effect_confirmed
    assert c._late_effect_guard_neutral_observation_count==0
    assert len(calls(b))==observe_before  # no new write from HTTP-only uncertainty
    with clock(230):
        emit_mqtt(b,grid=400,input_limit=0)
        s.update_zendure_mqtt_status(cfg)
        s.update_data_validity_model(cfg)
        c.update_command_effect_monitor(cfg)
        assert c._late_effect_guard_active and not s.command_effect_confirmed
        after=calls(b)[observe_before:]
        assert not any(k in ('input_limit','output_limit') and int(v)>0 for k,v in after)
    with clock(231):
        emit_mqtt(b,grid=400,input_limit=0)
        s.update_zendure_mqtt_status(cfg)
        c.update_command_effect_monitor(cfg)
        assert calls(b)[observe_before:]==after
        assert c._late_effect_guard_active


def test_O1_four_day_telemetry_pause_not_dispatch_or_effect_evidence():
    from tests.test_p0_http_guard_neutral_evidence import guard, monitor
    from tests.test_p0_staged_preparation_dispatch import calls
    c,s,cfg,b,r=guard()
    with clock(104):
        c.update_command_effect_monitor(cfg)
        assert c._command_effect_telemetry_pause_epoch==1104
        before=len(calls(b)); event=s.command_publish_event_id
        mismatch_duration=s.command_not_effective_duration_s
    with clock(366902):
        c.update_command_effect_monitor(cfg)
        assert c._late_effect_guard_active and not s.command_effect_confirmed
        assert c._command_effect_telemetry_pause_epoch==1104
        assert s.command_not_effective_duration_s==mismatch_duration
        assert s.command_publish_event_id==event and len(calls(b))==before
        assert 'Wirksamkeit pausiert' in s.command_effect_reason
        assert s.command_late_effect_guard_duration_s==366800
        # Guard elapsed time is separate from the observed-effect timer.
        assert s.command_not_effective_duration_s!=s.command_late_effect_guard_duration_s
