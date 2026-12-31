# SPDX-License-Identifier: AGPL-3.0-or-later
"""N07: independent live diagnosis and persistent critical-goal evidence.
Actual controller/bridge/measurement/journal; synthetic external reports and time.
"""
from contextlib import closing
import pytest
from operational_events import OperationalEventJournal
from web_ui import build_status_view_payload
from tests.test_battery_care_discharge_floor import care_cfg
from tests.test_p0_command_integrity_regression import configure, cycle
from tests.test_p0_staged_preparation_dispatch import live, calls
from tests.test_p0_issued_http_observation import matching, report_at
from tests.test_p0_neutral_observation_span import clock
from tests.test_p0_protection_omission_history import rows
from tests.test_v18_3_wp2_integrated_command_transport import send, forbid_real_http


@pytest.mark.parametrize('sign', [1,-1])
@pytest.mark.parametrize('kind', ['CONFLICT','STALE'])
def test_isolated_limit_wait_explains_manual_unavailable_control(sign,kind,monkeypatch):
    # Unrelated Analyse-service availability is an external I/O boundary.
    # All actual status warnings still run through the real producer.
    monkeypatch.setattr('web_ui.replay_service_available',lambda cfg:False)
    c,s,cfg,b,r=live(sign*1200,sign*1187)
    configure(cfg,sign,1300)
    cfg['ZENDURE_COMMAND_STATE_FRESH_SECONDS']=30
    active='input_limit' if sign>0 else 'output_limit'
    prop='inputLimit' if sign>0 else 'outputLimit'
    cycle(c,s,cfg,101)
    matching(r,sign*1300,sign*1287)
    if kind=='CONFLICT':
        report_at(c,cfg,r,103,2,started=102)
        with clock(104): send(b,active+'_state',100)
        t=105
    else:
        with clock(102): send(b,active+'_state',1300)
        r['properties'].pop(prop)
        report_at(c,cfg,r,140,2,started=139)
        t=141
    before=list(calls(b))
    row=cycle(c,s,cfg,t)
    assert calls(b)==before and row['command_sent_w']==''
    obs=s.protection_execution_observation
    assert obs.observed_ac_signed_w==sign*1287  # actual flow, not a verified new command
    assert obs.manual.status=='BLOCKED'
    assert obs.manual.reason=='DYNAMIC_ACTIVE_LIMIT_READBACK_'+kind
    assert obs.manual.attention_required
    assert row['protection_manual_attention_required'] in ('1',1,True)
    assert row['protection_manual_execution_reason']==obs.manual.reason
    warnings=build_status_view_payload(cfg,s.snapshot(),events=[])['system']['warnings']
    assert any('Manueller Auftrag nicht bestätigt' in w and 'Leistungslimit' in w
               and 'Anlage vor Ort prüfen' in w for w in warnings)
    # Fresh complete report, current target only. No stale reason after recovery.
    matching(r,sign*1300,sign*1287)
    report_at(c,cfg,r,t+35,3,started=t+34)
    cfg['MANUAL_FIXED_CHARGE_POWER_W' if sign>0 else 'MANUAL_FIXED_DISCHARGE_POWER_W']=1350
    cycle(c,s,cfg,t+36)
    assert calls(b)==before+[(active,'1350')]
    assert s.protection_execution_observation.manual.reason!=obs.manual.reason


def test_critical_low_soc_conflict_escalates_and_persists_without_retry_storm(tmp_path):
    c,s,cfg,b,r=live(1200,1187)
    configure(cfg,1,1300)
    cfg.update({k:v for k,v in care_cfg().items() if k.startswith('BATTERY_CARE_')})
    cfg['OPERATIONAL_EVENTS_DB_PATH']=str(tmp_path/'journal.sqlite3')
    s.instance_owner_lock_path=str(tmp_path/'owner.lock')
    r['properties']['electricLevel']=11;r['packData'][0]['socLevel']=10
    report_at(c,cfg,r,100.5,2,started=100.1)
    cycle(c,s,cfg,101)
    before=list(calls(b))
    assert before==[('input_limit','1300')]
    j=OperationalEventJournal(lambda:cfg,s)
    with closing(j._connect()) as db:
        for n in range(10):
            t=105+n*40
            matching(r,1300,1287)
            report_at(c,cfg,r,t-2,n+3,started=t-3)
            with clock(t-1): send(b,'input_limit_state',100)
            cycle(c,s,cfg,t)
            assert calls(b)==before
            obs=s.protection_execution_observation
            assert obs.critical_care.attention_required and obs.manual.attention_required
            assert obs.critical_care.reason=='DYNAMIC_ACTIVE_LIMIT_READBACK_CONFLICT'
            assert obs.observed_ac_signed_w==1287
            with clock(t): j._observe_protection_worker(db)
            history=rows(db)
            assert len(history)==1 and history[0][1]=='open'
            assert history[0][4]['initial_reason']=='DYNAMIC_ACTIVE_LIMIT_READBACK_CONFLICT'
        # The safe current command can be issued only after fresh complete
        # evidence; the original protection reserve is not thereby attained.
        t+=35
        matching(r,1300,1287);report_at(c,cfg,r,t,13,started=t-1)
        cfg['MANUAL_FIXED_CHARGE_POWER_W']=1350
        cycle(c,s,cfg,t+1)
        assert calls(b)==before+[('input_limit','1350')]
        with clock(t+1): j._observe_protection_worker(db)
        assert len(rows(db))==1 and rows(db)[0][1]=='open'
