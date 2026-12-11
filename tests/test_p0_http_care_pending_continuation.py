# SPDX-License-Identifier: AGPL-3.0-or-later
"""D05/D09: no-write Care wait with exact locally pending QoS0 receipt."""
from contextlib import contextmanager
from unittest.mock import patch
import paho.mqtt.client as mqtt
import pytest
from tests.test_p0_http_unissued_startup_neutral import startup,observe,cycle,calls
from tests.test_p0_issued_http_observation import matching,report_at
from tests.test_p0_neutral_observation_span import clock
from tests.test_p0_paho_pending_commands import blocked_socket
from tests.test_p0_pending_direction_preparation import drain
from tests.test_v18_3_wp2_integrated_command_transport import forbid_real_http


@contextmanager
def pending_care():
    c,s,cfg,b,r=startup()
    b.client=mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    blocked_socket(b)
    try:
        with patch.object(b.client,'publish',wraps=b.client.publish):
            # Rebind the no-write neutral window before the first new GET.
            with clock(101.5):c.update_command_effect_monitor(cfg)
            observe(c,s,cfg,r,102,3);observe(c,s,cfg,r,109,4);cycle(c,s,cfg,110)
            assert calls(b)==[('input_limit','250')]
            assert len(b._pending_commands)==1
            rec=s.command_last_accepted_dispatch
            assert rec.active_limit_accepted and b._pending_commands[0].receipt is rec.receipts[0]
            yield c,s,cfg,b,r
    finally:
        b.client._sock_close()


def test_exact_pending_care_no_write_wait_then_post_drain_get():
    with pending_care() as (c,s,cfg,b,r):
        rec=s.command_last_accepted_dispatch
        cycle(c,s,cfg,111)
        assert c._care_grid_http_continuation and c._care_grid_shadow_decision.stage.value=='EMERGENCY_REQUESTED'
        assert calls(b)==[('input_limit','250')]
        matching(r,250,250);report_at(c,cfg,r,114,5,started=113)
        cycle(c,s,cfg,115)
        assert not s.command_effect_confirmed and c._queued_active_resync is None
        assert s.command_last_accepted_dispatch is rec and len(b._pending_commands)==1
        drain(b,116)
        report_at(c,cfg,r,117,6,started=115.5);cycle(c,s,cfg,118)
        assert not s.command_effect_confirmed  # request straddles completion
        assert calls(b)==[('input_limit','250')]
        report_at(c,cfg,r,120,7,started=119);cycle(c,s,cfg,121)
        assert s.command_effect_confirmed and not s.command_uncertain_mqtt_active
        assert calls(b)==[('input_limit','250')]


def test_pending_age_bound_does_not_discard_packet_or_repeat_active():
    with pending_care() as (c,s,cfg,b,r):
        for t,seq in [(114,5),(119,6),(124,7)]:
            observe(c,s,cfg,r,t,seq);cycle(c,s,cfg,t+1)
            assert calls(b)==[('input_limit','250')]
            assert c._queued_active_resync is None and not s.command_effect_confirmed
        observe(c,s,cfg,r,129,8);cycle(c,s,cfg,130)
        assert not c._care_grid_http_continuation
        assert calls(b)==[('input_limit','250'),('input_limit','0'),('output_limit','0')]
        assert len(b._pending_commands)==3 and c._preparation_pending
        assert not s.command_effect_confirmed


def test_other_locally_accepted_input_does_not_qualify_as_exact_care_wait():
    with pending_care() as (c,s,cfg,b,r):
        with clock(112):assert b.publish_command_receipt('input_limit',350,force=True).accepted
        observe(c,s,cfg,r,114,5);cycle(c,s,cfg,115)
        assert not c._care_grid_http_continuation
        assert calls(b)==[('input_limit','250'),('input_limit','350'),('input_limit','0'),('output_limit','0')]


def test_disconnect_with_exact_pending_keeps_original_incident():
    with pending_care() as (c,s,cfg,b,r):
        receipt=s.command_last_accepted_dispatch.receipts[0]
        with clock(113): b.on_disconnect(b.client,None)
        assert s.has_unresolved_write and s.command_unresolved_write.first is receipt
        observe(c,s,cfg,r,114,5);cycle(c,s,cfg,115)
        assert not c._care_grid_http_continuation and s.has_unresolved_write
        assert c._queued_active_resync is None and not s.command_effect_confirmed
        assert not any(int(v)>0 for k,v in calls(b)[1:] if k in ('input_limit','output_limit'))


def test_stop_during_exact_pending_bypasses_no_write_wait():
    with pending_care() as (c,s,cfg,b,r):
        cfg['MANUAL_MODE']='STOP_HOLD'
        observe(c,s,cfg,r,114,5);cycle(c,s,cfg,115)
        assert calls(b)==[('input_limit','250'),('input_limit','0'),('output_limit','0')]
        assert s.current_mode=='STOP_HOLD' and not s.command_effect_confirmed
