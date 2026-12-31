# SPDX-License-Identifier: AGPL-3.0-or-later
"""An uncertain observation history is not a command fence or an incident."""
from contextlib import closing
import os
from pathlib import Path
import signal
import subprocess
import sys
from unittest.mock import patch
import pytest
from operational_events import OperationalEventJournal
from protection_history_anchor import ProtectionHistoryCoverage, NAME
from state import ControllerState
from tests.test_p0_protection_omission_history import live_http, rows, clock
from tests.test_p0_command_continuity import owned
from tests.test_v18_3_wp2_integrated_command_transport import accepted_calls
from tools import backup_zec_user_data as backup
from tools.zec_support_bundle import project_resync_status
from web_ui import build_ready_payload, build_status_view_payload


def journal(tmp_path):
    cfg={'OPERATIONAL_EVENTS_DB_PATH':str(tmp_path/'journal.sqlite3')}
    s=ControllerState();s.instance_owner_lock_path=str(tmp_path/'owner.lock')
    return cfg,s,OperationalEventJournal(lambda:cfg,s)


def marker(tmp_path):
    return tmp_path/ProtectionHistoryCoverage.marker_name


def test_clean_diagnostic_session_and_healthy_command_are_independent(tmp_path):
    c,s,cfg,b=owned(tmp_path)
    j=OperationalEventJournal(lambda:cfg,s)
    assert j.begin_owner_protection_coverage()
    assert marker(tmp_path).stat().st_mode & 0o777==0o600
    assert s.protection_history_gap is False and not s.has_unresolved_write
    with clock(101): assert c._publish_signed_target(650,reason='TEST')==650
    assert accepted_calls(b)
    c.close()
    assert j.finalize_owner_protection_history()
    assert not marker(tmp_path).exists()
    cfg,s,j=journal(tmp_path)
    assert j.begin_owner_protection_coverage() and s.protection_history_gap is False
    assert j.finalize_owner_protection_history()


def test_actual_sigkill_before_first_worker_does_not_fabricate_incident(tmp_path):
    script='''
import os, signal, sys
from pathlib import Path
from operational_events import OperationalEventJournal
from state import ControllerState
from tests.test_p0_protection_omission_history import sample
from protection_history_anchor import ProtectionHistoryCoverage, NAME
p=Path(sys.argv[1]); s=ControllerState(); s.instance_owner_lock_path=str(p/'owner.lock')
j=OperationalEventJournal(lambda: {'OPERATIONAL_EVENTS_DB_PATH':str(p/'journal.sqlite3')},s)
assert j.begin_owner_protection_coverage()
e=sample(); s._protection_pending_incidents[(e.device_binding,e.reserve_soc)]=e
assert (p/ProtectionHistoryCoverage.marker_name).exists()
assert not (p/NAME).exists() and j._thread is None
os.kill(os.getpid(),signal.SIGKILL)
'''
    result=subprocess.run([sys.executable,'-c',script,str(tmp_path)],capture_output=True,timeout=10)
    assert result.returncode==-signal.SIGKILL,result.stderr.decode()
    cfg,s,j=journal(tmp_path)
    assert not j.begin_owner_protection_coverage()
    assert s.protection_history_gap is True and not s.has_unresolved_write
    assert not s.pending_protection_incident_entries()
    with closing(j._connect()) as db:
        j._observe_protection_worker(db)
        assert rows(db)==[]
    assert s.protection_incident_persistence=='DEGRADED'
    assert j.finalize_owner_protection_history()
    assert marker(tmp_path).exists() # successor cannot certify missing history


def test_possible_history_gap_does_not_deny_healthy_active_publish(tmp_path):
    cfg,s,j=journal(tmp_path)
    assert j.begin_owner_protection_coverage()  # prior owner left marker
    c,s,cfg,b=owned(tmp_path)
    j=OperationalEventJournal(lambda:cfg,s)
    # owned() creates telemetry at t=100. Compare the complete checks at
    # one observation time, independent of how long journal I/O takes.
    with clock(100):
        before=build_ready_payload(cfg,s.readiness_snapshot())
    assert not j.begin_owner_protection_coverage()
    with clock(100):
        after=build_ready_payload(cfg,s.readiness_snapshot())
    assert before['ready']==after['ready'] and before['checks']==after['checks']
    assert before['proof_revision']==after['proof_revision']
    assert after['protection']['history_gap_possible'] is True
    assert after['protection']['goal_status']=='NOT_EVALUABLE'
    assert not s.has_unresolved_write
    with clock(101): assert c._publish_signed_target(650,reason='TEST')==650
    assert accepted_calls(b)
    c.close(); assert j.finalize_owner_protection_history()


def test_corrupt_prior_session_is_preserved_and_gap_sticky(tmp_path):
    p=marker(tmp_path);p.write_bytes(b'broken');p.chmod(0o600)
    cfg,s,j=journal(tmp_path)
    assert not j.begin_owner_protection_coverage()
    s.set_protection_incident_persistence('AVAILABLE')
    assert s.protection_incident_persistence=='DEGRADED' and s.protection_history_gap is True
    assert not j.finalize_owner_protection_history()
    assert p.read_bytes()==b'broken' and not s.has_unresolved_write


def test_failed_initial_arm_then_retry_cannot_claim_clean_history(tmp_path,monkeypatch):
    cfg,s,j=journal(tmp_path)
    original=ProtectionHistoryCoverage.record_open
    def fail(*args,**kwargs): raise OSError('synthetic')
    monkeypatch.setattr(ProtectionHistoryCoverage,'record_open',fail)
    assert not j.begin_owner_protection_coverage()
    assert not marker(tmp_path).exists() and s.protection_history_gap is True
    monkeypatch.setattr(ProtectionHistoryCoverage,'record_open',original)
    assert not j._ensure_owner_protection_coverage()
    assert marker(tmp_path).exists()
    assert j.finalize_owner_protection_history()
    assert marker(tmp_path).exists()


def test_final_drain_removes_current_coverage_but_preserves_original_event(tmp_path):
    c,s,cfg,b,r=live_http(tmp_path);s.instance_owner_lock_path=str(tmp_path/'owner.lock')
    j=OperationalEventJournal(lambda:cfg,s)
    assert j.begin_owner_protection_coverage()
    with clock(200): assert j.finalize_owner_protection_history()
    assert not marker(tmp_path).exists() and (tmp_path/NAME).exists()
    with closing(j._connect()) as db: assert rows(db)[0][1]=='open'
    assert b.client.publish.call_count==0


def test_failed_drain_keeps_coverage_even_if_anchor_saves_pending(tmp_path,monkeypatch):
    c,s,cfg,b,r=live_http(tmp_path);s.instance_owner_lock_path=str(tmp_path/'owner.lock')
    j=OperationalEventJournal(lambda:cfg,s);assert j.begin_owner_protection_coverage()
    monkeypatch.setattr(j,'_connect',lambda **kw: (_ for _ in ()).throw(OSError('synthetic')))
    assert not j.finalize_owner_protection_history()
    assert marker(tmp_path).exists() and (tmp_path/NAME).exists()
    assert s.protection_history_gap is True and s.protection_incident_persistence=='DEGRADED'
    assert s.pending_protection_incident_entries() and not s.has_unresolved_write


def test_failed_join_never_rearms_from_finalizer(tmp_path):
    cfg,s,j=journal(tmp_path)
    assert j.begin_owner_protection_coverage()
    class Running:
        def is_alive(self): return True
        def join(self,timeout): pass
    j._thread=Running()
    with patch.object(j._protection_coverage,'finish_clean_owner') as finish:
        assert not j.finalize_owner_protection_history()
        finish.assert_not_called()
    assert marker(tmp_path).exists() and s.protection_history_gap is True


def test_gap_diagnostic_and_private_backup_without_new_raw_identity(tmp_path):
    cfg,s,j=journal(tmp_path)
    assert j.begin_owner_protection_coverage()
    s.set_protection_history_gap(True)
    snapshot=s.snapshot();ready=build_ready_payload(cfg,s.readiness_snapshot())
    assert ready['protection']['history_gap_possible'] is True
    assert ready['protection']['persistence']=='DEGRADED'
    assert any('Aufzeichnung möglicherweise unterbrochen' in w for w in build_status_view_payload(cfg,snapshot,events=[])['system']['warnings'])
    assert project_resync_status(snapshot)['protection_history_gap'] is True
    assert project_resync_status({'protection_history_gap':'private'})['protection_history_gap'] is None
    assert marker(tmp_path) in backup.candidates(tmp_path,False)
    assert j.finalize_owner_protection_history() and marker(tmp_path).exists()


def test_main_arms_before_worker_and_controller_loop():
    main=(Path(__file__).resolve().parents[1]/'ZendureController.py').read_text()
    assert main.index('begin_owner_protection_coverage()') < main.index('web_thread.start()') < main.index('controller.run_forever()')
