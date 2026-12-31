# SPDX-License-Identifier: AGPL-3.0-or-later
"""F05: elapsed time is independent of wall-clock jumps; no device I/O."""
from unittest.mock import patch
import pytest
from command_lifecycle import (
    COMMAND_GATE_SAFETY_NEUTRALIZATION, COMMAND_GATE_WAIT_SMART_MODE,
    COMMAND_GATE_WAIT_FULL_STATE, INTENT_NEUTRALIZE, INTENT_CHARGE,
    INTENT_DISCHARGE,
)
from tests.test_operation_priority import base_cfg
from tests import test_v12_11_2_rc13_command_safety_followup as legacy


def clock(wall, mono):
    from contextlib import ExitStack
    stack = ExitStack()
    stack.enter_context(patch('time.time', return_value=wall))
    stack.enter_context(patch('time.monotonic', return_value=mono))
    return stack


@pytest.mark.parametrize('wall,elapsed,permitted', [(4600,1,False), (900,60,True),
                                                   (1029,29,False), (1030,30,True)])
def test_actual_safety_neutralization_retries_only_after_elapsed_window(wall,elapsed,permitted):
    cfg = base_cfg(ZENDURE_COMMAND_STATE_RETRY_SECONDS=30)
    fixture = legacy.Rc13CommandSafetyFollowupTests()
    with clock(1000,10):
        c,s,mqtt,_ = fixture.make_controller(cfg)
        c._publish_neutralization('MIN_SOC_LIMIT', ac_mode='Output mode')
        first = list(mqtt.commands)
        assert len(first)==4
    with clock(wall,10+elapsed):
        c._publish_neutralization('SAFE_STATE', ac_mode='Output mode')
        assert (len(mqtt.commands)>len(first)) is permitted
        assert mqtt.commands[:len(first)]==first
        assert s.command_state_retry_remaining_s == (30 if permitted else 30-elapsed)


@pytest.mark.parametrize('phase,intent', [(COMMAND_GATE_WAIT_SMART_MODE,INTENT_CHARGE),
                                         (COMMAND_GATE_WAIT_FULL_STATE,INTENT_DISCHARGE),
                                         (COMMAND_GATE_SAFETY_NEUTRALIZATION,INTENT_NEUTRALIZE)])
def test_shared_retry_gate_handles_monotonic_zero_and_boundary(phase,intent):
    c,s,_,_=legacy.Rc13CommandSafetyFollowupTests().make_controller()
    with clock(1000,0):
        assert c._gate_retry_allowed(phase,intent,retry_s=30,now=1000)
        c._set_command_state_gate(phase,retry_s=30,now=1000)
        assert s.command_state_retry_remaining_s==30
    with clock(9000,29):
        assert not c._gate_retry_allowed(phase,intent,retry_s=30,now=9000)
        c._set_command_state_gate(phase,retry_s=30,now=9000)
        assert s.command_state_retry_remaining_s==1
    with clock(900,30):
        assert c._gate_retry_allowed(phase,intent,retry_s=30,now=900)


def test_signature_change_and_restart_keep_existing_gate_semantics():
    fixture=legacy.Rc13CommandSafetyFollowupTests()
    c,s,_,_=fixture.make_controller()
    with clock(1000,10):
        assert c._gate_retry_allowed(COMMAND_GATE_WAIT_SMART_MODE,INTENT_CHARGE,retry_s=30,now=1000)
        assert not c._gate_retry_allowed(COMMAND_GATE_WAIT_SMART_MODE,INTENT_CHARGE,retry_s=30,now=1000)
        assert c._gate_retry_allowed(COMMAND_GATE_WAIT_FULL_STATE,INTENT_CHARGE,retry_s=30,now=1000)
        assert c._gate_retry_allowed(COMMAND_GATE_WAIT_FULL_STATE,INTENT_DISCHARGE,retry_s=30,now=1000)
        assert c._gate_retry_allowed(COMMAND_GATE_SAFETY_NEUTRALIZATION,INTENT_NEUTRALIZE,retry_s=30,now=1000)
        assert not c._gate_retry_allowed(COMMAND_GATE_SAFETY_NEUTRALIZATION,INTENT_NEUTRALIZE,retry_s=30,now=1000)
        restarted,state,_,_=fixture.make_controller()
        assert restarted._command_state_verification_monotonic is None
        assert state.command_state_retry_remaining_s==0
        assert restarted._command_state_verification_signature==''


def test_confirmed_neutral_state_resets_gate_without_additional_write():
    fixture=legacy.Rc13CommandSafetyFollowupTests()
    with clock(1000,10):
        c,s,mqtt,cfg=fixture.make_controller()
        fixture.set_command_state(s,smart=1,ac='Output mode',output_limit=400)
        fixture.set_live_power(s)
        c._publish_neutralization('MIN_SOC_LIMIT',ac_mode='Output mode')
        assert c._command_state_verification_monotonic==10
        first=list(mqtt.commands)
    with clock(1001,11):
        fixture.set_command_state(s,smart=1,ac='Output mode',output_limit=0)
        c.update_command_effect_monitor(cfg)
        c._publish_neutralization('SAFE_STATE',ac_mode='Output mode')
        assert mqtt.commands==first
        assert c._command_state_verification_signature==''
        assert c._command_state_verification_monotonic is None
        assert s.command_state_retry_remaining_s==0
