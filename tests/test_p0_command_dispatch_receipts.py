# SPDX-License-Identifier: AGPL-3.0-or-later
"""CP292: local transport receipts, not physical acknowledgement."""
from types import SimpleNamespace
from unittest.mock import Mock
import pytest
from mqtt_bridge import MqttBridge
from state import ControllerState
from tests.test_operation_priority import base_cfg, NoopLogger
from tests.test_v18_3_wp2_integrated_command_transport import setup, admit_http, accepted_calls, forbid_real_http


@pytest.mark.parametrize('rc,status', [(0,'LOCAL_ACCEPTED'),(4,'OUTCOME_UNKNOWN'),(7,'OUTCOME_UNKNOWN'),(15,'OUTCOME_UNKNOWN'),(None,'OUTCOME_UNKNOWN'),(False,'OUTCOME_UNKNOWN'),('0','OUTCOME_UNKNOWN'),(0.0,'OUTCOME_UNKNOWN')])
def test_local_rc_explicit(rc,status):
    c,s,cfg,_,b,report=setup()
    b.client.publish.return_value=SimpleNamespace(rc=rc)
    r=b.publish_command_receipt('input_limit',350,force=True)
    assert r.status==status and r.attempted
    assert r.started_monotonic_ns <= r.finished_monotonic_ns
    assert s.mqtt_commands_sent==int(rc==0 and type(rc) is int)
    assert bool(b.last_published_values)==r.accepted


@pytest.mark.parametrize('failure',[None, OSError('synthetic')])
def test_absent_result_or_exception_unknown(failure):
    c,s,cfg,_,b,report=setup()
    b.client.publish.return_value=None
    b.client.publish.side_effect=failure
    r=b.publish_command_receipt('output_limit',350,force=True)
    assert r.status=='OUTCOME_UNKNOWN' and r.attempted
    assert s.mqtt_commands_sent==0 and not b.last_published_values


def test_local_suppression_is_not_new_dispatch():
    c,s,cfg,_,b,report=setup()
    cfg['MIN_COMMAND_CHANGE_W']=50
    assert b.publish_command_receipt('input_limit',350).accepted
    assert b.publish_command_receipt('input_limit',350).status=='SUPPRESSED_IDENTICAL_LOCAL'
    assert b.publish_command_receipt('input_limit',360).status=='SUPPRESSED_MIN_DELTA'
    assert b.publish_command_receipt('input_limit',0).accepted
    assert s.mqtt_commands_sent==2 and b.client.publish.call_count==2


@pytest.mark.parametrize('phase',['zero_input','zero_output','mode','active'])
@pytest.mark.parametrize('target',[650,-650])
@pytest.mark.parametrize('rc',[4,None])
def test_partial_batch_never_continues_after_failure(phase,target,rc):
    # Preserve the old failure matrix at the actual D05 operation boundaries.
    # Independent zero reductions both proceed; no active operation follows.
    from tests.test_p0_staged_preparation_dispatch import live, command, zero_report, calls
    prior='Output mode' if target>0 else 'Input mode'
    c,s,cfg,b,r=live(500 if target>0 else -500,0) if phase=='active' else live(-500 if target>0 else 500,-500 if target>0 else 500)
    if phase in ('zero_input','zero_output'):
        idx=0 if phase=='zero_input' else 1
        results=[0,0];results[idx]=rc
        b.client.publish.side_effect=[SimpleNamespace(rc=x) for x in results]
        command(c,target,101)
        expected=[('input_limit','0'),('output_limit','0')]
        expected_status='PARTIAL_UNKNOWN'
    elif phase=='mode':
        command(c,target,101)
        zero_report(c,cfg,r,103,2,prior);command(c,target,103.1)
        zero_report(c,cfg,r,110,3,prior)
        b.client.publish.return_value=SimpleNamespace(rc=rc)
        command(c,target,111)
        expected=[('input_limit','0'),('output_limit','0'),('ac_mode','Input mode' if target>0 else 'Output mode')]
        expected_status='OUTCOME_UNKNOWN'
    else:
        b.client.publish.return_value=SimpleNamespace(rc=rc)
        command(c,target,101)
        expected=[('input_limit' if target>0 else 'output_limit','650')]
        expected_status='OUTCOME_UNKNOWN'
    rec=s.command_last_dispatch_record
    assert rec is not None and rec.status==expected_status
    assert not rec.active_limit_accepted and calls(b)==expected
    assert s.command_unresolved_write is not None
    assert s.mqtt_commands_sent==(1 if phase.startswith('zero') else 2 if phase=='mode' else 0)
    assert s.snapshot()['command_last_dispatch_record']['active_limit_accepted'] is False
    if phase.startswith('zero'):
        assert len(rec.receipts)==2 and len(rec.accepted_fields)==1 and rec.event_id==1
        assert s.command_last_accepted_dispatch is rec
    else:
        assert len(rec.receipts)==1 and rec.event_id is None and not rec.accepted_fields


def test_generation_change_during_publish_is_unknown():
    c,s,cfg,_,b,report=setup()
    def change(*a,**kw):
        b._connection_generation+=1
        return SimpleNamespace(rc=0)
    b.client.publish.side_effect=change
    r=b.publish_command_receipt('input_limit',350,force=True)
    assert r.status=='OUTCOME_UNKNOWN' and r.attempted
    assert s.mqtt_commands_sent==0 and not b.last_published_values


@pytest.mark.parametrize('change',['device','generation','config'])
def test_batch_context_change_between_operations(change):
    c,s,cfg,_,b,report=setup()
    context=b.command_context()
    assert b.publish_command_receipt('ac_mode','Input mode',force=True,expected_context=context).accepted
    if change=='device':cfg['DEVICE_ID']='OTHER'
    elif change=='generation':b._connection_generation+=1
    else:cfg['MIN_COMMAND_CHANGE_W']=123
    r=b.publish_command_receipt('output_limit',0,force=True,expected_context=context)
    assert r.status=='LOCAL_REJECTED' and not r.attempted
    assert b.client.publish.call_count==1


def test_neutralization_attempts_both_independent_zeros():
    c,s,cfg,_,b,report=setup()
    admit_http(c,cfg,report)
    b.client.publish.return_value=SimpleNamespace(rc=4)
    c._publish_neutralization('TEST_SAFETY',force=True)
    calls=accepted_calls(b)
    assert (b.topics()['input_limit'],'0',False) in calls
    assert (b.topics()['output_limit'],'0',False) in calls
    assert s.command_last_dispatch_record.status=='OUTCOME_UNKNOWN'


def test_accepted_record_preserves_issued_not_new_desired():
    c,s,cfg,_,b,report=setup()
    admit_http(c,cfg,report)
    cfg["MIN_COMMAND_CHANGE_W"]=100
    c._publish_signed_target(650,reason='TEST_ACTIVE')
    rec=s.command_last_accepted_dispatch
    assert rec.active_limit_accepted and rec.desired.signed_target_w==650
    c._publish_signed_target(700,reason='NEW_DESIRED')
    assert s.command_last_accepted_dispatch is rec
    assert s.command_desired_signed_target_w==700
    assert rec.desired.signed_target_w==650
