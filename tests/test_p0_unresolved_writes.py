# SPDX-License-Identifier: AGPL-3.0-or-later
"""D04/D09: explicit ambiguous writes survive newer receipts within runtime."""
from types import SimpleNamespace
import pytest
from tests.test_v18_3_wp2_integrated_command_transport import setup, emit_mqtt, accepted_calls, forbid_real_http
from tests.test_p0_neutral_observation_span import clock, samples, evaluate
from tests.test_p0_issued_http_observation import report_at, matching
from command_lifecycle import CommandPublishReceipt, UnresolvedCommandWrites
from web_ui import build_ready_payload
from tests.test_v12_11_2_rc19_status_diagnostics_stabilization import payload as build_status_view_payload


def start_unknown(target=650, *, preferred_http=False, phase='active'):
    # The old index-based three-publish batch no longer exists. Inject an
    # ambiguous result into the actual active or staged preparation operation.
    from tests.test_p0_staged_preparation_dispatch import live, command, zero_report
    if phase!='active':
        c,s,cfg,b,r=live(-500 if target>0 else 500,-500 if target>0 else 500)
        prior='Output mode' if target>0 else 'Input mode'
        if phase=='mode':
            command(c,target,101)
            zero_report(c,cfg,r,103,2,prior);command(c,target,103.1)
            zero_report(c,cfg,r,110,3,prior)
            b.client.publish.return_value=SimpleNamespace(rc=None)
            assert command(c,target,111)==0
        else:
            vals=[None,0] if phase=='zero_input' else [0,None]
            b.client.publish.side_effect=[SimpleNamespace(rc=x) for x in vals]
            assert command(c,target,101)==0
    else:
        with clock(100):
            c,s,cfg,_,b,r=setup(preferred_http=preferred_http,grid=0)
            cfg=c.config_manager.get();b.config_getter=lambda:cfg
            if preferred_http or target<0:
                matching(r,500 if target>0 else -500,0)
                report_at(c,cfg,r,100,1,started=99)
            else:
                emit_mqtt(b,grid=0,input_limit=0)
        b.client.publish.return_value=SimpleNamespace(rc=None)
        assert command(c,target,101)==0
    b.client.publish.side_effect=None
    b.client.publish.return_value=SimpleNamespace(rc=0)
    assert s.command_unresolved_write is not None
    return c,s,cfg,b,r


@pytest.mark.parametrize('target',[650,-650])
@pytest.mark.parametrize('phase',['zero_input','zero_output','mode','active'])
def test_ambiguous_partial_never_allows_active_retry(target,phase):
    c,s,cfg,b,_=start_unknown(target,phase=phase)
    first=s.command_unresolved_write.first
    b.client.publish.reset_mock()
    now=112 if phase=='mode' else 102
    with clock(now):
        assert c._publish_signed_target(-target,reason='NEW_INTENT')==0
        c._force_resend_signed_target(target,'OLD_RESYNC')
    if phase.startswith('zero'):
        # The independent zero pair just attempted includes an ambiguous
        # write. Do not retry the pair again inside the same retry budget.
        assert accepted_calls(b)==[]
    else:
        assert accepted_calls(b)==[(b.topics()['input_limit'],'0',False),(b.topics()['output_limit'],'0',False)]
        assert s.command_last_dispatch_record.status=='LOCAL_ACCEPTED'
    assert s.command_unresolved_write.first is first
    assert s.command_resync_count==0
    assert not s.command_effect_confirmed
    assert s.command_effect_category=='COMMAND_WRITE_UNRESOLVED'
    assert s.command_state_gate_state=='UNRESOLVED_WRITE'


def test_current_neutral_observation_never_clears_ambiguity_even_after_reconnect():
    c,s,cfg,b,_=start_unknown()
    with clock(102):
        c.update_command_effect_monitor(cfg)
    b.client.publish.reset_mock()
    with clock(103):
        b.on_disconnect(b.client,None,None,0); b.on_connect(b.client,None,None,0)
    samples(b,105);samples(b,113)
    with clock(113):
        c.update_command_effect_monitor(cfg)
        assert c._publish_signed_target(900,reason='LATEST')==0
    assert b.client.publish.call_count==0
    assert s.command_unresolved_write.count==1
    assert not s.command_effect_confirmed
    assert s.command_lifecycle_state=='UNRESOLVED_WRITE'


def test_late_effect_guard_cannot_be_released_by_neutral_span():
    c,s,cfg,b,_=start_unknown()
    with clock(102):
        c._activate_late_effect_guard('CHARGE','DISCHARGE',-650,'TEST')
    samples(b,105);evaluate(c,cfg,105)
    samples(b,113);evaluate(c,cfg,113)
    assert c._late_effect_guard_active
    assert s.command_unresolved_write is not None
    assert not s.command_effect_confirmed


def test_monotonic_retry_independent_of_wall_clock():
    c,s,cfg,b,_=start_unknown()
    b.client.publish.reset_mock()
    with clock(102,wall=10000):
        c.update_command_effect_monitor(cfg)
    assert b.client.publish.call_count==2
    with clock(104,wall=999999):
        c.update_command_effect_monitor(cfg)
    assert b.client.publish.call_count==2
    with clock(133,wall=2):
        c.update_command_effect_monitor(cfg)
    assert b.client.publish.call_count==4


@pytest.mark.parametrize('change',['device','broker','port'])
def test_auto_recovery_never_redirects_old_operation(change):
    c,s,cfg,b,_=start_unknown()
    key={'device':'DEVICE_ID','broker':'MQTT_BROKER','port':'MQTT_PORT'}[change]
    cfg[key]=8888 if change=='port' else 'NEW_BINDING'
    b.client.publish.reset_mock()
    with clock(102):
        c.update_command_effect_monitor(cfg)
        assert c._publish_signed_target(900,reason='NEW')==0
    assert b.client.publish.call_count==0
    assert s.command_unresolved_write is not None


@pytest.mark.parametrize('started,expect_suppression',[(100.5,False),(103,True),(None,False)])
def test_http_neutral_suppression_requires_post_write_get_start(started,expect_suppression):
    c,s,cfg,b,r=start_unknown(preferred_http=True)
    matching(r,0,0)
    # The helper's zero direction uses Output mode; both limits zero and SM1.
    report_at(c,cfg,r,104,2,started=started)
    b.client.publish.reset_mock()
    with clock(104):
        c.update_command_effect_monitor(cfg)
    assert b.client.publish.call_count==(0 if expect_suppression else 2)
    assert s.command_unresolved_write is not None
    assert not s.command_effect_confirmed


def test_explicit_rejections_and_nonattempted_receipts_not_ambiguity():
    r=CommandPublishReceipt('input_limit',350,'LOCAL_REJECTED',True,4,1,2,1,1)
    assert UnresolvedCommandWrites.observe(None,r,('A',)) is None
    r=CommandPublishReceipt('input_limit',350,'OUTCOME_UNKNOWN',False,None,1,2,1,1)
    assert UnresolvedCommandWrites.observe(None,r,('A',)) is None


def test_bounded_history_survives_more_unknowns_without_exposing_binding():
    prev=None
    for i in range(1000):
        r=CommandPublishReceipt('input_limit',i,'OUTCOME_UNKNOWN',True,None,i,i+1,1,1)
        prev=UnresolvedCommandWrites.observe(prev,r,('PRIVATE_DEVICE','PRIVATE_BROKER'))
    assert prev.count==1000 and prev.first.value==0 and prev.latest.value==999
    assert 'PRIVATE' not in str(prev.as_dict()) and 'PRIVATE' not in repr(prev)


def test_readiness_and_status_do_not_hide_ambiguity():
    c,s,cfg,b,_=start_unknown()
    snap=s.snapshot(); assert snap['command_unresolved_write']['state']=='UNRESOLVED_WRITE'
    assert 'binding' not in snap['command_unresolved_write']
    ready=build_ready_payload(cfg,s.readiness_snapshot())
    assert not ready['checks']['command_guards']['ok']
    assert ready['checks']['command_guards']['unresolved_write']
    payload=build_status_view_payload(cfg,snap)
    assert payload['diag']['effect_tone']=='bad'
    assert 'ungeklärt' in payload['zendure']['command_warning']
    assert payload['system']['label']!='System OK'


def test_first_unknown_smartmode_neutral_batch_does_not_send_mode_or_duplicate_zeros():
    with clock(100):
        c,s,cfg,_,b,r=setup(preferred_http=False,grid=0)
        cfg=c.config_manager.get();b.config_getter=lambda:cfg
        emit_mqtt(b,grid=0,input_limit=0,smart='OFF')
    with clock(101):
        b.client.publish.side_effect=[SimpleNamespace(rc=None),SimpleNamespace(rc=0),SimpleNamespace(rc=0)]
        c._publish_neutralization('TEST_SAFETY',force=True)
        b.client.publish.side_effect=None
        b.client.publish.return_value=SimpleNamespace(rc=0)
    # STOP never requests a static write. The first dynamic zero is
    # ambiguous and the independent opposite reduction is still attempted.
    assert accepted_calls(b)==[(b.topics()['input_limit'],'0',False),(b.topics()['output_limit'],'0',False)]
    with clock(102): c.update_command_effect_monitor(cfg)
    assert b.client.publish.call_count==2
    assert s.command_unresolved_write.first.field=='input_limit'


def test_fixed_reason_is_not_generic_power_limit():
    c,s,cfg,b,_=start_unknown()
    assert c._fixed_mode_power_limit_reason(900,0,cfg)=='UNRESOLVED_WRITE'
    assert c._fixed_mode_power_limit_reason(-900,0,cfg)=='UNRESOLVED_WRITE'


@pytest.mark.parametrize('ready_flag',[True,False])
def test_installer_rejects_even_inconsistent_ready_claim(ready_flag):
    from tools.evaluate_installation_readiness import classify
    from tests.test_v12_12_2_installer_readiness_acceptance import V12122InstallerReadinessAcceptanceTests
    payload=V12122InstallerReadinessAcceptanceTests().base_payload()
    payload['ready']=ready_flag
    payload['checks']['command_guards']['unresolved_write']=True
    assert classify(payload,allow_degraded_telemetry=True)==('REJECT','UNRESOLVED_WRITE')
