# SPDX-License-Identifier: AGPL-3.0-or-later
"""D05/D09: local drain precedes new neutral evidence, not device ACK."""
from contextlib import contextmanager
from unittest.mock import patch
import paho.mqtt.client as mqtt
import pytest
from tests.test_p0_staged_preparation_dispatch import live, command, calls, zero_report
from tests.test_p0_neutral_observation_span import clock
from tests.test_p0_paho_pending_commands import blocked_socket
from tests.test_p0_paho_qos0_outcomes import bridge, forbid_real_http


@contextmanager
def real_pending(first):
    c,s,cfg,b,r=live(first,first)
    b.client=mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    blocked_socket(b)
    try:
        with patch.object(b.client,'publish',wraps=b.client.publish):
            yield c,s,cfg,b,r
    finally:
        b.client._sock_close()


def drain(b,t):
    with clock(t):
        b.client._sock.send.side_effect=lambda payload:len(payload)
        assert b.client.loop_write()==0
        assert not b.client.want_write()
        assert b.pending_command_observation()==((),float(t))


@pytest.mark.parametrize('first,new,prior,desired',[(500,-650,'Input mode','Output mode'),(-500,650,'Output mode','Input mode')])
def test_pending_reversal_requires_drain_then_new_neutral_and_mode(first,new,prior,desired):
    with real_pending(first) as (c,s,cfg,b,r):
        field='input_limit' if first>0 else 'output_limit'
        command(c,first+100*(1 if first>0 else -1),101)
        assert len(b._pending_commands)==1
        zero_report(c,cfg,r,102,2,prior)
        command(c,new,102.1)
        assert calls(b)==[(field,'600'),('input_limit','0'),('output_limit','0')]
        # Neutral reports before queue completion cannot advance preparation.
        zero_report(c,cfg,r,109,3,prior);command(c,new,109.1)
        assert len(calls(b))==3 and c._preparation_pending
        drain(b,110)
        command(c,new,110.1)
        assert len(calls(b))==3
        zero_report(c,cfg,r,111,4,prior);command(c,new,111.1)
        zero_report(c,cfg,r,118,5,prior);command(c,new,118.1)
        assert calls(b)[-1]==('ac_mode',desired) and len(calls(b))==4
        zero_report(c,cfg,r,120,6,desired);command(c,new,120.1)
        assert calls(b)[-1]==('input_limit' if new>0 else 'output_limit','650')
        assert len(calls(b))==5 and not s.has_unresolved_write


def test_same_direction_pending_updates_are_not_new_neutralization():
    with real_pending(500) as (c,s,cfg,b,r):
        command(c,600,101);command(c,700,102)
        assert calls(b)==[('input_limit','600'),('input_limit','700')]
        assert not c._preparation_pending and not s.has_unresolved_write


def test_stop_does_not_dedupe_neutral_readback_with_active_queue():
    with real_pending(500) as (c,s,cfg,b,r):
        command(c,600,101)
        zero_report(c,cfg,r,102,2)
        with clock(102.1): c._publish_neutralization('STOP',force=True)
        assert calls(b)==[('input_limit','600'),('input_limit','0'),('output_limit','0')]
        assert c._preparation_pending
        zero_report(c,cfg,r,109,3)
        command(c,700,109.1)
        assert len(calls(b))==3
        drain(b,110);command(c,700,110.1)
        assert len(calls(b))==3
        zero_report(c,cfg,r,111,4);command(c,700,111.1)
        zero_report(c,cfg,r,118,5);command(c,700,118.1)
        assert calls(b)[-1]==('input_limit','700') and len(calls(b))==4


def test_bridge_final_admission_keeps_same_direction_and_zero_only(bridge):
    b=bridge;blocked_socket(b)
    assert b.publish_command_receipt('input_limit',350,force=True).accepted
    assert b.publish_command_receipt('input_limit',400,force=True).accepted
    for field,value in [('ac_mode','Output mode'),('output_limit',300),('smart_mode',True)]:
        receipt=b.publish_command_receipt(field,value,force=True)
        assert not receipt.attempted and receipt.status=='LOCAL_REJECTED'
        assert b.state.last_mqtt_command_skipped=='LOCAL_PENDING_TRANSITION:'+field
    assert b.publish_command_receipt('input_limit',0,force=True).accepted
    assert b.publish_command_receipt('output_limit',0,force=True).accepted
    assert not b.publish_command_receipt('input_limit',500,force=True).attempted
    assert len(b._pending_commands)==4


def test_pending_mode_requires_fresh_report_after_local_completion():
    with real_pending(500) as (c,s,cfg,b,r):
        command(c,600,101);zero_report(c,cfg,r,102,2)
        command(c,-650,102.1);drain(b,103)
        zero_report(c,cfg,r,104,3);command(c,-650,104.1)
        b.client._sock.send.side_effect=BlockingIOError()
        zero_report(c,cfg,r,111,4);command(c,-650,111.1)
        assert calls(b)[-1]==('ac_mode','Output mode') and len(b._pending_commands)==1
        zero_report(c,cfg,r,113,5,'Output mode');command(c,-650,113.1)
        assert len(calls(b))==4
        drain(b,114);command(c,-650,114.1)
        assert len(calls(b))==4
        zero_report(c,cfg,r,116,6,'Output mode',started=113.9);command(c,-650,116.1)
        assert len(calls(b))==4
        zero_report(c,cfg,r,118,7,'Output mode',started=117);command(c,-750,118.1)
        assert calls(b)[-1]==('output_limit','750') and len(calls(b))==5


def test_delayed_active_http_observation_needs_post_drain_get():
    from tests.test_p0_issued_http_observation import matching, report_at
    with real_pending(500) as (c,s,cfg,b,r):
        command(c,600,101)
        c._store_signed_target(600,'TEST','TEST','TEST')
        matching(r,600,600)
        report_at(c,cfg,r,103,2,started=102)
        assert s.command_issued_http_observation['readback']=='PENDING'
        with clock(103.1): c.update_command_effect_monitor(cfg)
        assert not s.command_effect_confirmed
        drain(b,104)
        report_at(c,cfg,r,105,3,started=103.9)
        assert s.command_issued_http_observation['readback']=='PENDING'
        report_at(c,cfg,r,107,4,started=106)
        assert s.command_issued_http_observation['readback']=='OBSERVED_MATCH'
        assert not s.command_issued_http_observation['device_ack']


def test_no_duplicate_reduction_pair_at_later_retry_interval():
    with real_pending(500) as (c,s,cfg,b,r):
        command(c,600,101);zero_report(c,cfg,r,102,2)
        command(c,-650,102.1)
        zero_report(c,cfg,r,150,3);command(c,-650,150.1)
        with clock(151): c._publish_neutralization('STOP',force=True)
        assert calls(b)==[('input_limit','600'),('input_limit','0'),('output_limit','0')]
        assert not s.command_effect_confirmed
