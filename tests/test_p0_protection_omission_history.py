# SPDX-License-Identifier: AGPL-3.0-or-later
"""D06 physical-goal history is neither an issued command nor an authorization."""
from contextlib import closing
from dataclasses import replace
import json
import pytest
from operational_events import OperationalEventJournal
from protection_execution import ProtectionIncidentSample
from tests.test_battery_care_discharge_floor import care_cfg
from tests.test_p0_neutral_observation_span import clock
from tests.test_p0_issued_http_observation import report_at
from tests.test_v18_3_wp2_integrated_command_transport import setup, emit_mqtt, forbid_real_http
from tests.test_v12_11_2_rc19_status_diagnostics_stabilization import payload as status_payload


def sample(*, stamp=100., soc=11., reserve=40, device='a', source='HTTP',
           unfulfilled=True, reason='MQTT_DISCONNECTED', disposition='BLOCKED', config_hash='a'*16, wall=None):
    return ProtectionIncidentSample(device*64, (source, 1), stamp,
                                    1000+stamp if wall is None else wall, int(stamp), soc, reserve,
                                    unfulfilled, disposition, reason, 30., config_hash)


def journal(tmp_path, state=None):
    return OperationalEventJournal(lambda: {'OPERATIONAL_EVENTS_DB_PATH': str(tmp_path/'journal.sqlite3')}, state)


def rows(conn):
    return [(x[0],x[1],x[2],x[3],json.loads(x[4])) for x in conn.execute(
        "SELECT id,status,started_at,ended_at,detail_json FROM operational_events "
        "WHERE event_type='protection_care_goal_unfulfilled' ORDER BY id")]


def test_omission_with_no_publish_creates_separate_deduplicated_history(tmp_path):
    j=journal(tmp_path)
    with closing(j._connect()) as conn:
        j._observe_protection_omission(conn,sample())
        count=conn.total_changes
        for _ in range(10):
            j._observe_protection_omission(conn,sample())
        assert conn.total_changes==count
        r=rows(conn)
        assert len(r)==1 and r[0][1]=='open' and r[0][2]==1100
        assert r[0][4]['initial_reason']=='MQTT_DISCONNECTED'
        assert r[0][4]['command_authority_confirmed'] is False
        assert 'receipt_monotonic' not in r[0][4]
        assert conn.execute("SELECT count(*) FROM operational_events WHERE event_type='battery_care_emergency_failure'").fetchone()[0]==0


def test_restore_flow_but_not_soc_goal_updates_without_closing(tmp_path):
    j=journal(tmp_path)
    with closing(j._connect()) as conn:
        j._observe_protection_omission(conn,sample())
        j._observe_protection_omission(conn,sample(stamp=104, soc=18, unfulfilled=False,
            disposition='AC_FLOW_OBSERVED',reason='SOC_GOAL_AND_COMMAND_EFFECT_SEPARATE'))
        r=rows(conn)[0]
        assert r[1]=='open' and r[4]['initial_soc']==11
        assert r[4]['last_disposition']=='AC_FLOW_OBSERVED' and r[4]['last_transition_epoch']==1104
        assert r[4]['time_basis']=='wall_history_not_continuous_omission_duration'
        assert r[4]['min_observed_soc']==11


@pytest.mark.parametrize('bad',[None, 'foreign', 'source_change', 'low_soc', 'gap'])
def test_interrupted_recovery_restarts_distinct_receipt_proof(tmp_path,bad):
    j=journal(tmp_path)
    with closing(j._connect()) as conn:
        j._observe_protection_omission(conn,sample())
        high=sample(stamp=105,soc=45,unfulfilled=False)
        j._observe_protection_omission(conn,high)
        interruption={'foreign':replace(high,device_binding='b'*64),
                      'source_change':replace(high,source_context=('MQTT',2)),
                      'low_soc':replace(high,soc=12),
                      'gap':replace(high,receipt_monotonic=150),None:None}[bad]
        j._observe_protection_omission(conn,interruption)
        second=replace(high,receipt_monotonic=151 if bad=='gap' else 109,observed_epoch=1109)
        j._observe_protection_omission(conn,second)
        assert rows(conn)[0][1]=='open'
        j._observe_protection_omission(conn,replace(second,receipt_monotonic=second.receipt_monotonic+4))
        assert rows(conn)[0][1]=='resolved'


def test_restart_does_not_restore_recovery_candidates_or_change_original_reserve(tmp_path):
    j=journal(tmp_path)
    with closing(j._connect()) as conn:
        j._observe_protection_omission(conn,sample())
        j._observe_protection_omission(conn,sample(stamp=105,soc=45,unfulfilled=False))
    j=journal(tmp_path)
    with closing(j._connect()) as conn:
        # New settings and season-off do not change R of the old event.
        j._observe_protection_omission(conn,sample(stamp=200,soc=25,reserve=None,unfulfilled=False,
              disposition='NO_CRITICAL_NEED_OBSERVED',reason='NO_CRITICAL_NEED_OBSERVED',config_hash='b'*16))
        assert rows(conn)[0][1]=='open' and rows(conn)[0][4]['incident_reserve_soc']==40
        first=sample(stamp=205,soc=45,reserve=None,unfulfilled=False,config_hash='b'*16)
        j._observe_protection_omission(conn,first)
        for _ in range(10): j._observe_protection_omission(conn,first)
        assert rows(conn)[0][1]=='open'
        j._observe_protection_omission(conn,replace(first,receipt_monotonic=207))
        assert rows(conn)[0][1]=='open'
        j._observe_protection_omission(conn,replace(first,receipt_monotonic=209,observed_epoch=1209))
        r=rows(conn)[0]
        assert r[1]=='resolved' and r[4]['recovery_reserve_soc']==40
        assert r[4]['recovery_receipt_span_s']==4 and r[4]['command_authority_confirmed'] is False


def test_foreign_device_and_parallel_original_reserves_remain_separate(tmp_path):
    j=journal(tmp_path)
    with closing(j._connect()) as conn:
        j._observe_protection_omission(conn,sample())
        j._observe_protection_omission(conn,sample(stamp=104,reserve=50))
        j._observe_protection_omission(conn,sample(stamp=105,device='b',reserve=30))
        for stamp in (109,113):
            j._observe_protection_omission(conn,sample(stamp=stamp,soc=45,unfulfilled=False))
        assert [r[1] for r in rows(conn)]==['resolved','open','open']
        # A later episode with the same reserve creates a new row.
        j._observe_protection_omission(conn,sample(stamp=117))
        assert len(rows(conn))==4


def test_wall_clock_jump_not_claimed_as_continuous_elapsed_time(tmp_path):
    j=journal(tmp_path)
    with closing(j._connect()) as conn:
        j._observe_protection_omission(conn,sample(wall=9000))
        j._observe_protection_omission(conn,sample(stamp=104,soc=45,unfulfilled=False,wall=8))
        j._observe_protection_omission(conn,sample(stamp=108,soc=45,unfulfilled=False,wall=12))
        r=rows(conn)[0]
        assert r[1]=='resolved' and r[4]['wall_clock_order_valid'] is False
        assert r[4]['recovery_receipt_span_s']==4


def live_http(tmp_path):
    with clock(100):
        c,s,cfg,_,b,r=setup(preferred_http=True,grid=0,level=11)
        c._ensure_command_lifecycle_attrs()
        cfg.update({k:v for k,v in care_cfg(MANUAL_MODE='STOP_HOLD').items()
                    if k.startswith('BATTERY_CARE_') or k=='MANUAL_MODE'})
        cfg['OPERATIONAL_EVENTS_DB_PATH']=str(tmp_path/'journal.sqlite3')
        report_at(c,cfg,r,100,1,started=99)
        c._observe_protection_demand(cfg)
        c._update_protection_execution_diagnostic(cfg)
    return c,s,cfg,b,r


def test_live_http_entry_survives_telemetry_loss_before_journal_poll(tmp_path):
    c,s,cfg,b,r=live_http(tmp_path)
    with clock(100):
        current=s.read_protection_incident_sample(cfg)
        assert current is not None and current.unfulfilled_critical and current.reserve_soc==40
        assert current.reason=='EXPLICIT_STOP'
        assert s.pending_protection_incident_entries()==(current,)
        assert 'device_binding' not in s.snapshot()['protection_execution_observation']
    with clock(200):
        assert s.read_protection_incident_sample(cfg) is None
        j=OperationalEventJournal(lambda:cfg,s)
        with closing(j._connect()) as conn:
            j._observe_protection_worker(conn)
            assert rows(conn)[0][1]=='open'
            assert rows(conn)[0][2]==1100
            assert s.pending_protection_incident_entries()==()
            assert s.protection_incident_persistence=='AVAILABLE'
        assert b.client.publish.call_count==0


def test_live_failure_retries_pending_and_warns_without_erasing_need(tmp_path):
    c,s,cfg,b,r=live_http(tmp_path)
    j=OperationalEventJournal(lambda:cfg,s)
    conn=j._connect();conn.close()
    with clock(100):
        j._observe_protection_worker(conn)
        assert s.protection_incident_persistence=='DEGRADED'
        assert len(s.pending_protection_incident_entries())==1
        v=status_payload(cfg,s.snapshot())
        assert any('Schutzvorfall-Historie nicht zuverlässig verfügbar' in w for w in v['system']['warnings'])
        assert any('Kritischer Battery-Care-Bedarf' in w for w in v['system']['warnings'])
        with closing(j._connect()) as good:
            j._observe_protection_worker(good)
            assert rows(good)[0][1]=='open'
            assert s.protection_incident_persistence=='AVAILABLE'
    assert b.client.publish.call_count==0


def test_live_qualified_soc_recovery_with_care_disabled(tmp_path):
    c,s,cfg,b,r=live_http(tmp_path)
    j=OperationalEventJournal(lambda:cfg,s)
    with closing(j._connect()) as conn:
        with clock(100): j._observe_protection_worker(conn)
        cfg['BATTERY_CARE_ENABLED']=False
        for mono,seq in ((104,2),(108,3)):
            with clock(mono):
                r['properties']['electricLevel']=45
                report_at(c,cfg,r,mono,seq,started=mono-1)
                c._observe_protection_demand(cfg);c._update_protection_execution_diagnostic(cfg)
                j._observe_protection_worker(conn)
        assert rows(conn)[0][1]=='resolved'
        assert rows(conn)[0][4]['recovery_reserve_soc']==40
    assert b.client.publish.call_count==0


def test_legacy_or_replaced_device_not_qualified_for_history(tmp_path):
    c,s,cfg,b,r=live_http(tmp_path)
    with clock(100):
        other=dict(cfg,DEVICE_ID='foreign')
        assert s.read_protection_incident_sample(other) is None
        s._selected_soc_owner=None
        assert s.read_protection_incident_sample(cfg) is None
        c._update_protection_execution_diagnostic(cfg)
        assert s._protection_incident_sample is None
        assert len(s.pending_protection_incident_entries())==1


def test_active_latched_emergency_keeps_frozen_reserve(tmp_path):
    from battery_care_policy import CareEpisode
    c,s,cfg,b,r=live_http(tmp_path)
    with clock(100):
        c._care_grid_episode_loaded=True
        c._care_grid_episode=CareEpisode(active_level=3,target_reserve_soc=30)
        c._observe_protection_demand(cfg);c._update_protection_execution_diagnostic(cfg)
        assert s.read_protection_incident_sample(cfg).reserve_soc==30
        assert {x.reserve_soc for x in s.pending_protection_incident_entries()}=={30,40}


def test_current_http_sample_invalidated_if_telemetry_disabled_or_generation_changed(tmp_path):
    c,s,cfg,b,r=live_http(tmp_path)
    with clock(100):
        assert s.read_protection_incident_sample(dict(cfg,ZENDURE_LOCAL_API_USE_FOR_TELEMETRY=False)) is None
        s.bind_command_readback_context(cfg['DEVICE_ID'],s._command_http_generation+1)
        assert s.read_protection_incident_sample(cfg) is None
        assert len(s.pending_protection_incident_entries())==1


def test_mqtt_source_qualified_but_not_retained_and_not_wrong_broker(tmp_path):
    with clock(100):
        c,s,cfg,_,b,r=setup(preferred_http=False,grid=0,level=11)
        c._ensure_command_lifecycle_attrs()
        cfg.update({k:v for k,v in care_cfg(MANUAL_MODE='STOP_HOLD').items()
                    if k.startswith('BATTERY_CARE_') or k=='MANUAL_MODE'})
        emit_mqtt(b,soc=11,grid=0,retained=True)
        c._observe_protection_demand(cfg);c._update_protection_execution_diagnostic(cfg)
        assert s.read_protection_incident_sample(cfg) is None
    with clock(104):
        emit_mqtt(b,soc=11,grid=0)
        c._observe_protection_demand(cfg);c._update_protection_execution_diagnostic(cfg)
        assert s.read_protection_incident_sample(cfg).unfulfilled_critical
        assert s.read_protection_incident_sample(dict(cfg,MQTT_BROKER='foreign')) is None


def test_changed_journal_path_does_not_ack_pending_on_obsolete_connection(tmp_path):
    c,s,cfg,b,r=live_http(tmp_path)
    j=OperationalEventJournal(lambda:cfg,s)
    with closing(j._connect()) as conn:
        cfg['OPERATIONAL_EVENTS_DB_PATH']=str(tmp_path/'new.sqlite3')
        with clock(100): j._observe_protection_worker(conn)
        assert s.protection_incident_persistence=='DEGRADED'
        assert len(s.pending_protection_incident_entries())==1
        assert rows(conn)==[]


def test_corrupt_existing_incident_does_not_ack_new_pending(tmp_path):
    c,s,cfg,b,r=live_http(tmp_path)
    j=OperationalEventJournal(lambda:cfg,s)
    with closing(j._connect()) as conn:
        entry=s.pending_protection_incident_entries()[0]
        j._record_protection_entry(conn,entry)
        with conn:
            conn.execute("UPDATE operational_events SET detail_json='{}'")
        with clock(100): j._observe_protection_worker(conn)
        assert s.protection_incident_persistence=='DEGRADED'
        assert s.pending_protection_incident_entries()==(entry,)
        assert rows(conn)[0][1]=='open'



def test_owner_finalization_drains_historical_entry_after_telemetry_loss(tmp_path):
    c,s,cfg,b,r=live_http(tmp_path)
    j=OperationalEventJournal(lambda:cfg,s)
    with clock(200):
        assert s.read_protection_incident_sample(cfg) is None
        assert j.finalize_owner_protection_history()
    assert s.pending_protection_incident_entries()==()
    with closing(j._connect()) as conn:
        result=rows(conn)
        assert len(result)==1 and result[0][1]=='open' and result[0][2]==1100
        assert result[0][4]['initial_reason']=='EXPLICIT_STOP'
    j.start()
    assert j._thread is None
    assert b.client.publish.call_count==0


def test_owner_finalization_drains_more_than_one_bounded_batch(tmp_path):
    c,s,cfg,b,r=live_http(tmp_path)
    with s.lock:
        original=s.pending_protection_incident_entries()[0]
        for reserve in range(41,58):
            entry=replace(original,reserve_soc=reserve)
            s._protection_pending_incidents[(entry.device_binding,reserve)]=entry
    j=OperationalEventJournal(lambda:cfg,s)
    assert j.finalize_owner_protection_history()
    assert s.pending_protection_incident_entries()==()
    with closing(j._connect()) as conn:
        assert len(rows(conn))==18 and all(row[1]=='open' for row in rows(conn))


def test_owner_finalization_storage_failure_retains_pending(tmp_path,monkeypatch):
    c,s,cfg,b,r=live_http(tmp_path)
    j=OperationalEventJournal(lambda:cfg,s)
    def unavailable(**kwargs):
        raise OSError('synthetic unavailable storage')
    monkeypatch.setattr(j,'_connect',unavailable)
    assert not j.finalize_owner_protection_history()
    assert len(s.pending_protection_incident_entries())==1
    assert s.protection_incident_persistence=='DEGRADED'


def test_owner_finalization_path_change_after_commit_does_not_ack(tmp_path,monkeypatch):
    c,s,cfg,b,r=live_http(tmp_path)
    j=OperationalEventJournal(lambda:cfg,s)
    original_path=cfg['OPERATIONAL_EVENTS_DB_PATH']
    original=j._record_protection_entry
    def record(conn,entry):
        original(conn,entry)
        cfg['OPERATIONAL_EVENTS_DB_PATH']=str(tmp_path/'changed.sqlite3')
    monkeypatch.setattr(j,'_record_protection_entry',record)
    assert not j.finalize_owner_protection_history()
    assert len(s.pending_protection_incident_entries())==1
    assert s.protection_incident_persistence=='DEGRADED'
    assert not (tmp_path/'changed.sqlite3').exists()
    import sqlite3
    with closing(sqlite3.connect(original_path)) as conn:
        assert len(rows(conn))==1 and rows(conn)[0][1]=='open'


def test_owner_finalization_does_not_start_second_worker_or_open_storage_on_failed_join(tmp_path,monkeypatch):
    c,s,cfg,b,r=live_http(tmp_path)
    j=OperationalEventJournal(lambda:cfg,s)
    class StillRunning:
        def is_alive(self): return True
        def join(self,timeout): pass
    j._thread=StillRunning()
    def forbidden(**kwargs):
        pytest.fail('must not open a second journal writer on failed join')
    monkeypatch.setattr(j,'_connect',forbidden)
    assert not j.finalize_owner_protection_history()
    assert s.protection_incident_persistence=='DEGRADED'
    assert len(s.pending_protection_incident_entries())==1
    j.start()
    assert isinstance(j._thread,StillRunning)


def test_main_finalization_is_before_owner_release_and_uses_existing_journal():
    from pathlib import Path
    root=Path(__file__).resolve().parents[1]
    main=(root/'ZendureController.py').read_text()
    assert main.index('controller.close()') < main.index('app.state.operational_event_journal.finalize_owner_protection_history()') < main.index('instance_lock.close()')
    web=(root/'web_ui.py').read_text()
    assert 'app.state.operational_event_journal = event_journal' in web


def test_owner_finalization_stops_real_worker_and_rejects_late_start(tmp_path):
    c,s,cfg,b,r=live_http(tmp_path)
    j=OperationalEventJournal(lambda:cfg,s)
    j.start()
    worker=j._thread
    assert worker is not None
    assert j.finalize_owner_protection_history()
    assert not worker.is_alive()
    assert j._thread is None
    j.start()
    assert j._thread is None
    with closing(j._connect()) as conn:
        assert len(rows(conn))==1 and rows(conn)[0][1]=='open'
    assert b.client.publish.call_count==0


def test_owner_finalization_budget_exhaustion_preserves_unwritten_entries(tmp_path,monkeypatch):
    c,s,cfg,b,r=live_http(tmp_path)
    with s.lock:
        original=s.pending_protection_incident_entries()[0]
        second=replace(original,reserve_soc=41)
        s._protection_pending_incidents[(second.device_binding,41)]=second
    j=OperationalEventJournal(lambda:cfg,s)
    import operational_events
    times=iter([10.,11.,14.])
    monkeypatch.setattr(operational_events.time,'monotonic',lambda:next(times,14.))
    assert not j.finalize_owner_protection_history()
    assert s.pending_protection_incident_entries()==(second,)
    assert s.protection_incident_persistence=='DEGRADED'
    with closing(j._connect()) as conn:
        assert len(rows(conn))==1 and rows(conn)[0][4]['incident_reserve_soc']==40
