# SPDX-License-Identifier: AGPL-3.0-or-later
"""D06/D09: bounded owner persistence retries and unclear graceful handoff."""
import json
import sqlite3
from unittest.mock import patch
from tests.test_p0_unresolved_history import configured, uncertain, rows
from tests.test_p0_pending_batch_identity import real_client
from tests.test_p0_paho_pending_commands import rows_if_present
from tests.test_p0_neutral_observation_span import clock


def test_failed_persistence_retried_monotonically_without_rearming(tmp_path):
    c,s,cfg,b=configured(tmp_path)
    original=c._unresolved_incident_journal.persist_unresolved_command_write
    with patch.object(c._unresolved_incident_journal,'persist_unresolved_command_write',side_effect=sqlite3.OperationalError()) as writer:
        uncertain(c,b)
        assert writer.call_count==1 and s.command_unresolved_persistence=='DEGRADED'
        for t,wall in [(101,100000),(103,-100),(105.999,999999)]:
            with clock(t,wall): c._mark_unresolved_write()
        assert writer.call_count==1 and c._last_persisted_unresolved is None
    with patch.object(c._unresolved_incident_journal,'persist_unresolved_command_write',wraps=original) as writer:
        with clock(106,0): c._mark_unresolved_write()
        assert writer.call_count==1 and s.command_unresolved_persistence=='PERSISTED'
        assert s.has_unresolved_write and not s.command_effect_confirmed
        before=rows(cfg)
        with clock(200): c._mark_unresolved_write()
        assert writer.call_count==1 and rows(cfg)==before
    c2,s2,_,_=configured(tmp_path)
    assert s2.has_unresolved_write and s2.command_unresolved_write is None


def test_shutdown_persists_original_pending_batch_without_new_publish(tmp_path):
    c,s,cfg,b=configured(tmp_path);real_client(b)
    try:
        with clock(101): c._publish_signed_target(650,reason='TEST')
        rec=s.command_last_dispatch_record
        assert len(b._pending_commands)==1 and not s.has_unresolved_write
        with patch.object(b.client,'publish',wraps=b.client.publish) as writer:
            with clock(102): c.close()
            p=s.command_unresolved_write
            assert p.first is rec.receipts[0] and p.first_event_id==rec.event_id
            assert p.first_cause=='LOCAL_PENDING_OWNER_SHUTDOWN'
            assert s.command_unresolved_persistence=='PERSISTED'
            before=rows(cfg)
            assert not b.publish_command_receipt('input_limit',350,force=True).attempted
            assert not b.publish_command_receipt('input_limit',0,force=True).attempted
            writer.assert_not_called()
            b.on_disconnect(b.client,None)
            c.close()
            assert rows(cfg)==before and p is s.command_unresolved_write
        c2,s2,_,_=configured(tmp_path)
        assert s2.has_unresolved_write and s2.command_unresolved_write is None
        assert json.loads(before[0][2])['first_event_id']==rec.event_id
    finally:b.client._sock_close()


def test_shutdown_completed_local_send_no_new_incident(tmp_path):
    c,s,cfg,b=configured(tmp_path);real_client(b)
    try:
        with clock(101): c._publish_signed_target(650,reason='TEST')
        b.client._sock.send.side_effect=lambda payload:len(payload)
        assert b.client.loop_write()==0
        c.close()
        assert not s.has_unresolved_write and not rows_if_present(cfg)
        assert not s.command_effect_confirmed
    finally:b.client._sock_close()


def test_shutdown_final_persistence_attempt_before_retry_time(tmp_path):
    c,s,cfg,b=configured(tmp_path)
    with patch.object(c._unresolved_incident_journal,'persist_unresolved_command_write',side_effect=sqlite3.OperationalError()):
        uncertain(c,b)
    with clock(102):c.close()
    assert s.has_unresolved_write and s.command_unresolved_persistence=='PERSISTED'
    assert len(rows(cfg))==1
