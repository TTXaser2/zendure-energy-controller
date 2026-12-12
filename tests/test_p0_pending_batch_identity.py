# SPDX-License-Identifier: AGPL-3.0-or-later
"""D05/D06/D09: owner-bound receipt identity across asynchronous loss."""
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import patch
import json
import paho.mqtt.client as mqtt
from command_lifecycle import CommandPublishReceipt, UnresolvedCommandWrites, BatchDispatchRecord
from tests.test_p0_unresolved_history import configured, rows
from tests.test_p0_paho_pending_commands import blocked_socket
from tests.test_p0_neutral_observation_span import clock
from tests.test_v18_3_wp2_integrated_command_transport import emit_mqtt, forbid_real_http


def real_client(b):
    b.client=mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    blocked_socket(b)


def test_two_actual_pending_events_with_identical_desired_sequence(tmp_path):
    c,s,cfg,b=configured(tmp_path);real_client(b)
    try:
        with clock(101): c._publish_signed_target(650,reason='TEST',force=True)
        first=s.command_last_accepted_dispatch
        with clock(102): c._publish_signed_target(650,reason='TEST',force=True)
        latest=s.command_last_accepted_dispatch
        assert first.desired.sequence_id==latest.desired.sequence_id
        assert first.dispatch_sequence_id!=latest.dispatch_sequence_id
        assert first.event_id!=latest.event_id
        assert [x.event_id for x in b._pending_commands]==[first.event_id,latest.event_id]
        b.on_disconnect(b.client,None)
        p=s.command_unresolved_write
        assert p.first is first.receipts[-1] and p.latest is latest.receipts[-1]
        assert (p.first_event_id,p.latest_event_id)==(first.event_id,latest.event_id)
        assert p.count==2 and p.mismatch_event_id is None
        c._reconcile_pending_command_transport()
        data=json.loads(rows(cfg)[0][2]);assert data['first_event_id']==first.event_id
        assert data['latest_event_id']==latest.event_id
        assert data['first']['dispatch_sequence_id']==first.dispatch_sequence_id
        assert data['latest']['dispatch_sequence_id']==latest.dispatch_sequence_id
        assert 'binding' not in s.snapshot()['command_unresolved_write']
        c2,s2,_,_=configured(tmp_path)
        assert s2.has_unresolved_write and s2.command_unresolved_write is None
        assert s2.command_last_dispatch_record is None
    finally:
        b.client._sock_close()


def test_disconnect_before_event_registration_completed_by_owner(tmp_path):
    c,s,cfg,b=configured(tmp_path);real_client(b)
    try:
        original=c._record_desired_command_batch
        def loss(*args,**kwargs):
            b.on_disconnect(b.client,None)
            p=s.command_unresolved_write
            assert p.count==1 and p.first_event_id is None
            return original(*args,**kwargs)
        with patch.object(c,'_record_desired_command_batch',side_effect=loss),clock(101):
            c._publish_signed_target(650,reason='TEST')
        rec=s.command_last_dispatch_record
        p=s.command_unresolved_write
        assert p.count==1 and p.first is rec.receipts[0]
        assert p.first_event_id==p.latest_event_id==rec.event_id
        assert s.command_unresolved_persistence=='PERSISTED'
        data=json.loads(rows(cfg)[0][2]);assert data['first_event_id']==rec.event_id and data['count']==1
        before=rows(cfg);b.bind_pending_batch_event(rec);c._reconcile_pending_command_transport()
        assert rows(cfg)==before
    finally:
        b.client._sock_close()


def test_partial_unknown_persisted_with_original_batch_event(tmp_path):
    c,s,cfg,b=configured(tmp_path)
    with clock(101):
        emit_mqtt(b,grid=500,input_limit=500)
        b.client.publish.side_effect=[SimpleNamespace(rc=4),SimpleNamespace(rc=0)]
        c._publish_neutralization('STOP',force=True)
    rec=s.command_last_dispatch_record
    assert rec.status=='PARTIAL_UNKNOWN' and rec.event_id is not None
    p=s.command_unresolved_write
    assert p.first.status=='OUTCOME_UNKNOWN' and p.first is rec.receipts[0]
    assert p.first_event_id==p.latest_event_id==rec.event_id
    assert p.first.dispatch_sequence_id==rec.dispatch_sequence_id and p.count==1
    assert s.command_unresolved_persistence=='PERSISTED'
    data=json.loads(rows(cfg)[0][2]);assert data['first_event_id']==rec.event_id and data['count']==1


def test_all_unknown_never_gets_later_event_id(tmp_path):
    c,s,cfg,b=configured(tmp_path)
    with clock(101):
        b.client.publish.return_value=SimpleNamespace(rc=None)
        c._publish_signed_target(650,reason='TEST')
    original=s.command_last_dispatch_record
    assert original.event_id is None and original.dispatch_sequence_id is not None
    assert s.command_unresolved_write.first_event_id is None
    with clock(140):
        b.client.publish.return_value=SimpleNamespace(rc=0)
        emit_mqtt(b,grid=500,input_limit=500)
        c._publish_neutralization('STOP',force=True)
    rec=s.command_last_dispatch_record
    assert rec.event_id is not None and rec.dispatch_sequence_id!=original.dispatch_sequence_id
    p=s.command_unresolved_write
    assert p.first is original.receipts[0] and p.first_event_id is None
    assert json.loads(rows(cfg)[0][2])['first_event_id'] is None


def test_equal_but_different_receipt_does_not_bind_event(tmp_path):
    c,s,cfg,b=configured(tmp_path)
    with clock(101):
        b.client.publish.return_value=SimpleNamespace(rc=None)
        c._publish_signed_target(650,reason='TEST')
    record=s.command_last_dispatch_record;p=s.command_unresolved_write
    copied=replace(record.receipts[0])
    assert copied==record.receipts[0] and copied is not record.receipts[0]
    unrelated=replace(record,event_id=999,receipts=(copied,))
    assert p.bind_batch_event(unrelated) is p
    wrong_sequence=replace(record,event_id=999,dispatch_sequence_id=record.dispatch_sequence_id+1)
    assert p.bind_batch_event(wrong_sequence) is p
