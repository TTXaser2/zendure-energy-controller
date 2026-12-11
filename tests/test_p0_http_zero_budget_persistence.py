# SPDX-License-Identifier: AGPL-3.0-or-later
"""D09: private recovery reservation, restart, exact binding, fault evidence."""
import os
import signal
import subprocess
import sys
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from command_continuity import HttpZeroRecoveryBudget
from controller_logic import HTTP_ZERO_RECOVERY_MAX_ATTEMPTS
from tests.test_p0_http_zero_readback_recovery import qualify, sample
from tests.test_p0_staged_preparation_dispatch import live, command, calls, zero_report
from tests.test_p0_issued_http_observation import matching, report_at
from tests.test_p0_neutral_observation_span import clock
from tests.test_v18_3_wp2_integrated_command_transport import forbid_real_http
from tools import backup_zec_user_data, deployment_contract


def own(c,s,cfg,tmp_path,journal='events.sqlite3',stamp=100):
    cfg['OPERATIONAL_EVENTS_DB_PATH']=str(tmp_path/journal)
    s.instance_owner_active=True
    s.instance_owner_lock_path=str(tmp_path/'owner.lock')
    with clock(stamp): c._initialize_unresolved_history()
    return c._http_zero_budget_anchor


def started(tmp_path,sign=1):
    c,s,cfg,b,r=live(sign*500,sign*500)
    cfg.update(MANUAL_MODE='FIXED_CHARGE' if sign>0 else 'FIXED_DISCHARGE',
               MANUAL_FIXED_CHARGE_POWER_W=650, MANUAL_FIXED_DISCHARGE_POWER_W=650,
               MANUAL_FIXED_CHARGE_TARGET_SOC=95, MANUAL_FIXED_DISCHARGE_TARGET_SOC=20,
               NIGHT_DISCHARGE_ENABLED=False, BATTERY_CARE_ENABLED=False,
               COMMAND_EFFECT_TIMEOUT_SECONDS=10, COMMAND_EFFECT_FORCE_RESEND_SECONDS=15,
               COMMAND_RESYNC_COOLDOWN_SECONDS=15, MIN_COMMAND_CHANGE_W=100)
    anchor=own(c,s,cfg,tmp_path)
    command(c,sign*650,101);c._store_signed_target(sign*650,'TEST','TEST','TEST')
    assert s.command_last_accepted_dispatch.active_limit_accepted
    qualify(c,s,cfg,r,sign)
    direction='CHARGE' if sign>0 else 'DISCHARGE'
    assert anchor.load()[direction]['count']==0
    return c,s,cfg,b,r,anchor,direction


@pytest.mark.parametrize('sign',[1,-1])
def test_reservations_survive_clean_restart_and_journal_change(tmp_path,sign):
    c,s,cfg,b,r,anchor,direction=started(tmp_path,sign)
    # Dedupe before bridge preflight does not reserve anything.
    command(c,sign*650,120)
    assert anchor.load()[direction]['count']==0
    # Verify durable slot exists before actual transport call.
    def sent(*a,**kw):
        assert anchor.load()[direction]['count']==1
        return SimpleNamespace(rc=0)
    with patch.object(b.client,'publish',side_effect=sent):
        command(c,sign*750,121)
    assert anchor.load()[direction]['count']==1
    c.close()
    c2,s2,cfg2,b2,r2=live(0,0)
    cfg2.update({k:v for k,v in cfg.items() if k!='OPERATIONAL_EVENTS_DB_PATH'})
    restored=own(c2,s2,cfg2,tmp_path,'new.sqlite3')
    assert restored.load()==anchor.load()
    assert c2._http_zero_recovery_attempts[direction]==(1,100.)
    assert not s2.has_unresolved_write and s2.command_last_dispatch_record is None
    # Fresh zero after restart; cooldown is re-established, not the old clock.
    zero_report(c2,cfg2,r2,101,2,'Input mode' if sign>0 else 'Output mode')
    command(c2,sign*850,102)
    assert not calls(b2)
    zero_report(c2,cfg2,r2,117,3,'Input mode' if sign>0 else 'Output mode')
    command(c2,sign*850,118)
    assert calls(b2)==[('input_limit' if sign>0 else 'output_limit','850')]
    assert restored.load()[direction]['count']==2
    c2.close()


def test_only_matching_positive_effect_durably_clears_budget(tmp_path):
    c,s,cfg,b,r,anchor,direction=started(tmp_path)
    command(c,750,120);c._store_signed_target(750,'TEST','TEST','TEST')
    assert anchor.load()[direction]['count']==1
    matching(r,750,750);report_at(c,cfg,r,122,6,started=121)
    with clock(122):c.update_command_effect_monitor(cfg)
    assert s.command_effect_confirmed and direction not in c._http_zero_recovery_attempts
    assert not anchor.path.exists()
    c.close()


def test_recovery_reservation_sync_failure_is_not_publish_and_keeps_slot(tmp_path):
    c,s,cfg,b,r,anchor,direction=started(tmp_path)
    before=len(calls(b));old=anchor.path.read_bytes()
    with patch.object(anchor,'_sync_directory',side_effect=OSError()),clock(120):
        command(c,750,120)
    assert len(calls(b))==before
    assert c._http_zero_budget_fault and c._http_zero_recovery_attempts[direction][0]==1
    assert s.command_last_dispatch_record.receipts[-1].attempted is False
    assert anchor.path.read_bytes()!=old and anchor.load()[direction]['count']==1
    assert s.command_resync_suppressed_reason=='HTTP_ZERO_RECOVERY_HISTORY_UNAVAILABLE'
    with clock(126):assert c._flush_http_zero_budget()
    assert not c._http_zero_budget_fault and anchor.load()[direction]['count']==1
    c.close()


def test_corruption_blocks_zero_recovery_not_healthy_nonzero_or_safety_zero(tmp_path):
    marker=tmp_path/HttpZeroRecoveryBudget.marker_name;marker.write_bytes(b'broken');marker.chmod(0o600)
    c,s,cfg,b,r=live(500,500);own(c,s,cfg,tmp_path)
    assert c._http_zero_budget_fault and not s.has_unresolved_write
    command(c,650,101);assert calls(b)==[('input_limit','650')]
    zero_report(c,cfg,r,103,2,'Input mode');command(c,750,104)
    assert calls(b)==[('input_limit','650')]
    assert s.command_resync_suppressed_reason=='HTTP_ZERO_RECOVERY_HISTORY_UNAVAILABLE'
    matching(r,650,650);report_at(c,cfg,r,106,3,started=105)
    with clock(107):c._publish_neutralization('TEST_STOP',force=True)
    assert calls(b)[-2:]==[('input_limit','0'),('output_limit','0')]
    assert marker.read_bytes()==b'broken'
    c.close()


def test_exhaustion_restored_without_old_dispatch_and_no_reset_by_time(tmp_path):
    anchor=HttpZeroRecoveryBudget(tmp_path/'owner.lock')
    c,s,cfg,b,r=live(0,0)
    binding=c._unresolved_binding_digest(c._unresolved_write_binding(cfg))
    anchor.save({'CHARGE':{'count':3,'binding_sha256':binding}})
    own(c,s,cfg,tmp_path)
    zero_report(c,cfg,r,2000,2,'Input mode');command(c,650,2001,force=True)
    assert not calls(b) and not s.has_unresolved_write
    assert s.command_last_accepted_dispatch is None
    assert s.command_resync_suppressed_reason=='HTTP_ZERO_RECOVERY_BUDGET_EXHAUSTED'
    assert anchor.load()['CHARGE']['count']==3
    c.close()


def test_private_budget_backup_and_release_exclusion(tmp_path):
    anchor=HttpZeroRecoveryBudget(tmp_path/'owner.lock')
    anchor.save({'CHARGE':{'count':1,'binding_sha256':'a'*64}})
    assert anchor.path in backup_zec_user_data.candidates(tmp_path,False)
    assert anchor.path.stat().st_mode & 0o777==0o600
    assert deployment_contract._release_path_reason(anchor.path.name)=='PRIVATE_COMMAND_CONTINUITY'


def test_crash_after_durable_reservation_before_publish(tmp_path):
    # Crash inside actual transport invocation, after persisted reservation.
    # The successor retains the count and separate unclean-owner history.
    script='''
import os,signal,sys
from pathlib import Path
from tests.test_p0_http_zero_budget_persistence import started
from tests.test_p0_staged_preparation_dispatch import command
c,s,cfg,b,r,anchor,direction=started(Path(sys.argv[1]))
def crash(*a,**kw):
    assert anchor.load()[direction]['count']==1
    os.kill(os.getpid(),signal.SIGKILL)
b.client.publish.side_effect=crash
command(c,750,120)
'''
    proc=subprocess.run([sys.executable,'-c',script,str(tmp_path)],capture_output=True,timeout=10)
    assert proc.returncode==-signal.SIGKILL,proc.stderr.decode()
    c,s,cfg,b,r=live(0,0);anchor=own(c,s,cfg,tmp_path,'new.sqlite3')
    assert anchor.load()['CHARGE']['count']==1
    assert s.has_unresolved_write and s.command_last_accepted_dispatch is None
    assert s.command_unresolved_write_history['state']=='UNCLEAN_OWNER_HISTORY'
    c.close()


def test_changed_soc_during_reservation_never_sends_old_intent(tmp_path):
    c,s,cfg,b,r,anchor,direction=started(tmp_path)
    before=len(calls(b));save=anchor.save
    def changed(entries):
        save(entries)
        with s.lock:
            s.battery_soc=100
    with patch.object(anchor,'save',side_effect=changed):
        command(c,750,120)
    assert len(calls(b))==before
    assert anchor.load()[direction]['count']==1
    assert not s.command_last_dispatch_record.receipts[-1].attempted
    c.close()


def test_changed_binding_positive_effect_does_not_clear_old_budget(tmp_path):
    c,s,cfg,b,r=live(500,500)
    anchor=HttpZeroRecoveryBudget(tmp_path/'owner.lock')
    anchor.save({'CHARGE':{'count':2,'binding_sha256':'a'*64}})
    own(c,s,cfg,tmp_path)
    command(c,650,101);c._store_signed_target(650,'TEST','TEST','TEST')
    matching(r,650,650);report_at(c,cfg,r,104,2,started=103)
    with clock(104):c.update_command_effect_monitor(cfg)
    assert s.command_effect_confirmed
    assert anchor.load()['CHARGE']=={'count':2,'binding_sha256':'a'*64}
    c.close()


def test_failed_clear_remains_counted_until_durable(tmp_path):
    c,s,cfg,b,r,anchor,direction=started(tmp_path)
    command(c,750,120);c._store_signed_target(750,'TEST','TEST','TEST')
    matching(r,750,750);report_at(c,cfg,r,122,6,started=121)
    with patch.object(anchor,'save',side_effect=OSError()),clock(122):
        c.update_command_effect_monitor(cfg)
    assert s.command_effect_confirmed and c._http_zero_budget_fault
    assert anchor.load()[direction]['count']==1
    assert c._http_zero_recovery_attempts[direction][0]==1
    with clock(128):assert c._flush_http_zero_budget()
    assert not anchor.path.exists() and not c._http_zero_budget_fault
    c.close()


def test_no_healthy_cyclic_budget_io(tmp_path):
    c,s,cfg,b,r=live(500,500);anchor=own(c,s,cfg,tmp_path)
    with patch.object(anchor,'save',wraps=anchor.save) as save:
        command(c,650,101);c._store_signed_target(650,'TEST','TEST','TEST')
        matching(r,650,650);report_at(c,cfg,r,104,2,started=103)
        with clock(104):c.update_command_effect_monitor(cfg)
        with clock(105):c.update_command_effect_monitor(cfg)
        c.close()
        save.assert_not_called()
    assert not anchor.path.exists()
