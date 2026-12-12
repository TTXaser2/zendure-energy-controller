# SPDX-License-Identifier: AGPL-3.0-or-later
"""D06/D09: process-abort continuity, no per-command durable write."""
import os
import signal
import subprocess
import sys
from types import SimpleNamespace
from unittest.mock import patch

from command_continuity import ANCHOR_NAME, CommandSessionMarker
from tests.test_p0_command_continuity import owned
from tests.test_p0_pending_batch_identity import real_client
from tests.test_p0_neutral_observation_span import clock
from tests.test_p0_unresolved_history import uncertain
from tests.test_v18_3_wp2_integrated_command_transport import accepted_calls
from web_ui import build_ready_payload, build_status_view_payload


def marker(tmp):
    return tmp/(ANCHOR_NAME+'.session')


def test_first_actual_attempt_armed_then_same_binding_no_rewrite(tmp_path):
    c,s,cfg,b=owned(tmp_path)
    assert not marker(tmp_path).exists()
    def publish(*args,**kwargs):
        assert marker(tmp_path).exists()
        assert CommandSessionMarker(tmp_path/'owner.lock').load()==(True,c._unresolved_binding_digest(c._unresolved_write_binding(cfg)))
        return SimpleNamespace(rc=0)
    b.client.publish.side_effect=publish
    with clock(101): assert c._publish_signed_target(650,reason='TEST')==650
    mtime=marker(tmp_path).stat().st_mtime_ns
    with patch.object(c._command_session_marker,'record_open',wraps=c._command_session_marker.record_open) as writer:
        with clock(102): c._publish_signed_target(800,reason='TEST')
        writer.assert_not_called()
    assert marker(tmp_path).stat().st_mtime_ns==mtime
    c.close()
    assert not marker(tmp_path).exists()
    c2,s2,_,_=owned(tmp_path)
    assert not s2.has_unresolved_write


def test_real_paho_pending_process_sigkill_survives_without_incident(tmp_path):
    # Actual hard process termination, no controller.close(), real Paho with
    # an isolated blocked socket; no physical/network effect is inferred.
    script='''
import os, signal, sys
from pathlib import Path
from tests.test_p0_command_continuity import owned
from tests.test_p0_pending_batch_identity import real_client
from tests.test_p0_neutral_observation_span import clock
from command_continuity import ANCHOR_NAME
p=Path(sys.argv[1]); c,s,cfg,b=owned(p); real_client(b)
with clock(101): c._publish_signed_target(650,reason='TEST')
assert len(b._pending_commands)==1 and not s.has_unresolved_write
assert (p/(ANCHOR_NAME+'.session')).exists()
os.kill(os.getpid(),signal.SIGKILL)
'''
    result=subprocess.run([sys.executable,'-c',script,str(tmp_path)],capture_output=True,timeout=10)
    assert result.returncode==-signal.SIGKILL, result.stderr.decode()
    assert not (tmp_path/ANCHOR_NAME).exists()
    c,s,cfg,b=owned(tmp_path,'replacement.sqlite3')
    assert s.has_unresolved_write and s.command_unresolved_write is None
    assert s.command_unresolved_write_history['state']=='UNCLEAN_OWNER_HISTORY'
    assert s.command_unresolved_write_history['unclean_owner'] is True
    assert s.command_last_dispatch_record is None
    b.client.publish.reset_mock()
    with clock(101): assert c._publish_signed_target(800,reason='NEW')==0
    assert not accepted_calls(b)
    c.close()
    assert marker(tmp_path).exists()  # prior owner evidence never cleared by successor


def test_real_paho_clean_local_drain_no_new_fence(tmp_path):
    c,s,cfg,b=owned(tmp_path); real_client(b)
    try:
        with clock(101): c._publish_signed_target(650,reason='TEST')
        assert marker(tmp_path).exists() and len(b._pending_commands)==1
        b.client._sock.send.side_effect=lambda payload:len(payload)
        assert b.client.loop_write()==0
        c.close()
        assert not marker(tmp_path).exists() and not (tmp_path/ANCHOR_NAME).exists()
        assert not s.has_unresolved_write
    finally:b.client._sock_close()


def test_failed_persist_on_shutdown_retains_session_marker(tmp_path):
    c,s,cfg,b=owned(tmp_path);real_client(b)
    try:
        with clock(101): c._publish_signed_target(650,reason='TEST')
        with patch.object(c._unresolved_continuity_anchor,'record_open',side_effect=OSError()), \
             patch.object(c._unresolved_incident_journal,'persist_unresolved_command_write',side_effect=OSError()):
            c.close()
        assert marker(tmp_path).exists() and s.has_unresolved_write
        assert s.command_unresolved_persistence=='DEGRADED'
        c2,s2,_,_=owned(tmp_path,'new.sqlite3')
        assert s2.has_unresolved_write and s2.command_unresolved_write_history['unclean_owner']
    finally:b.client._sock_close()


def test_clean_shutdown_with_durable_incident_retains_open_anchor(tmp_path):
    c,s,cfg,b=owned(tmp_path);uncertain(c,b)
    assert marker(tmp_path).exists() and (tmp_path/ANCHOR_NAME).exists()
    c.close()
    assert not marker(tmp_path).exists() and (tmp_path/ANCHOR_NAME).exists()
    c2,s2,_,_=owned(tmp_path,'replacement.sqlite3')
    assert s2.has_unresolved_write and s2.command_unresolved_write_history['state']=='OPEN_HISTORY'


def test_pre_attempt_disk_failure_rejects_active_without_false_receipt(tmp_path):
    c,s,cfg,b=owned(tmp_path)
    with patch.object(c._command_session_marker,'arm',side_effect=OSError()) as arm:
        b.client.publish.reset_mock()
        with clock(101): r=b.publish_command_receipt('input_limit',500,force=True)
        assert r.status=='LOCAL_REJECTED' and not r.attempted
        assert not s.has_unresolved_write and s.command_continuity_arm_failed
        assert not accepted_calls(b)
        with clock(104): r=b.publish_command_receipt('ac_mode','Output mode',force=True)
        assert not r.attempted and arm.call_count==1
        ready=build_ready_payload(cfg,s.readiness_snapshot())
        assert not ready['checks']['command_guards']['ok']
        assert ready['checks']['command_guards']['continuity_arm_failed']
        assert any('Safety-Persistenz nicht verfügbar' in w for w in build_status_view_payload(cfg,s.snapshot(),events=[])['system']['warnings'])
    with clock(106): r=b.publish_command_receipt('input_limit',500,force=True)
    assert r.accepted and not s.command_continuity_arm_failed


def test_independent_zero_reduction_retained_during_disk_failure(tmp_path):
    c,s,cfg,b=owned(tmp_path);real_client(b)
    try:
        with patch.object(c._command_session_marker,'arm',side_effect=OSError()),clock(101):
            r=b.publish_command_receipt('input_limit',0,force=True)
        assert r.accepted and s.command_continuity_arm_failed
        assert not marker(tmp_path).exists()
    finally:b.client._sock_close()


def test_changed_context_during_arm_never_reaches_paho(tmp_path):
    c,s,cfg,b=owned(tmp_path);real_client(b)
    original=c._command_session_marker.arm
    try:
        def changed(binding):
            original(binding)
            cfg['DEVICE_ID']='OTHER'
        with patch.object(c._command_session_marker,'arm',side_effect=changed), \
             patch.object(b.client,'publish',wraps=b.client.publish) as p,clock(101):
            r=b.publish_command_receipt('input_limit',500,force=True)
            assert r.status=='LOCAL_REJECTED' and not r.attempted
            p.assert_not_called()
        assert marker(tmp_path).exists()
    finally:b.client._sock_close()


def test_binding_change_in_session_conservatively_unknown(tmp_path):
    m=CommandSessionMarker(tmp_path/'owner.lock');assert m.observe_startup()==(False,None)
    m.arm('a'*64);m.arm('b'*64);m.arm('a'*64)
    assert m.load()==(True,None)
    other=CommandSessionMarker(tmp_path/'owner.lock');assert other.observe_startup()==(True,None)
    other.arm('a'*64);other.finish_clean_owner()
    assert m.load()==(True,None)
