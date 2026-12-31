# SPDX-License-Identifier: AGPL-3.0-or-later
"""D08 directional caps: unknown does not mean zero, zero cannot be ignored."""
from types import SimpleNamespace
import pytest
from command_readback_evidence import CommandReadbackEvidence
from tests.test_v18_3_wp2_core_readback_qualification import bound,emit,CORE,DEVICE
from tests.test_p0_neutral_observation_span import clock
from tests.test_p0_issued_http_observation import report_at,issued,matching
from tests.test_v18_3_wp2_integrated_command_transport import setup,send,accepted_calls,forbid_real_http
from tests import test_v12_11_2_rc12_command_contract as rc12
from tests.test_operation_priority import base_cfg


@pytest.mark.parametrize('key,other', [('chargeMaxLimit','inverseMaxPower'),('inverseMaxPower','chargeMaxLimit')])
def test_unknown_zero_and_recovery_per_direction(key,other):
    s=bound();emit(s,{other:500},mono=100,epoch=1000)
    def cap(mono):return s.zendure_command_state_snapshot(now=1000+mono-100,now_monotonic=mono)['device_cap_dispositions'][key]
    assert cap(100)==dict(state='CAP_UNKNOWN_OPTIONAL',bound_w=None,blocking=False)
    emit(s,{key:0},mono=101,epoch=1001)
    assert cap(101)==dict(state='CAP_ZERO_UNQUALIFIED',bound_w=0,blocking=True)
    assert cap(150)['state']=='CAP_LAST_KNOWN_ZERO_UNRESOLVED'
    emit(s,{key:None},'Lokale API',mono=151,epoch=1051)
    assert cap(151)['blocking']
    s.invalidate_zendure_command_state()
    assert cap(152)['blocking']
    emit(s,{key:350},'Lokale API',mono=153,epoch=1053)
    assert cap(153)==dict(state='CAP_CURRENT_POSITIVE',bound_w=350,blocking=False)
    assert cap(185)==dict(state='CAP_UNKNOWN_CONSERVATIVE_BOUND',bound_w=350,blocking=False)


@pytest.mark.parametrize('key', ['chargeMaxLimit','inverseMaxPower'])
def test_conflicting_current_caps_are_direction_specific(key):
    s=bound();emit(s,{key:800},mono=100,epoch=1000)
    emit(s,{key:500},'Lokale API',mono=101,epoch=1001)
    cap=s.zendure_command_state_snapshot(now=1002,now_monotonic=102)['device_cap_dispositions'][key]
    assert cap==dict(state='CAP_CONFLICT',bound_w=0,blocking=True)


def test_pre_zero_positive_cache_does_not_resolve_missing_zero():
    e=CommandReadbackEvidence();e.bind(DEVICE,1)
    assert e.observe('chargeMaxLimit','HTTP',900,900,DEVICE,1000,100,generation=1)
    assert e.observe('chargeMaxLimit','MQTT',0,0,DEVICE,1001,101)
    e.invalidate('MQTT')
    assert e.cap_disposition('chargeMaxLimit','HTTP',900,1000,102,30)['blocking']
    assert e.observe('chargeMaxLimit','HTTP',900,900,DEVICE,1003,103,generation=1)
    assert not e.cap_disposition('chargeMaxLimit','HTTP',900,1003,103,30)['blocking']


def test_retained_zero_not_live_restriction():
    e=CommandReadbackEvidence();e.bind(DEVICE,1)
    assert e.observe('chargeMaxLimit','MQTT',0,0,DEVICE,1000,100,retained=True)
    assert e.cap_disposition('chargeMaxLimit',None,None,None,101,30)['state']=='CAP_UNKNOWN_OPTIONAL'


def test_identity_switch_does_not_reuse_prior_zero():
    s=bound();emit(s,{'chargeMaxLimit':0},mono=100,epoch=1000)
    s.bind_command_readback_context('OTHER',2)
    assert s.zendure_command_state_snapshot(now=1001,now_monotonic=101)['device_cap_dispositions']['chargeMaxLimit']['state']=='CAP_UNKNOWN_OPTIONAL'


@pytest.mark.parametrize('target,key,field', [(650,'chargeMaxLimit','input_limit'),(-650,'inverseMaxPower','output_limit')])
def test_actual_zero_cap_commands_neutralize_not_idle(target,key,field):
    with clock(100):
        c,s,cfg,_,b,r=setup(preferred_http=True,grid=0)
        cfg=c.config_manager.get();b.config_getter=lambda:cfg
        r['properties'][key]=0
        report_at(c,cfg,r,100,1,started=99)
    with clock(101):
        result=c._publish_signed_target(target,reason='TEST')
        assert c._fixed_mode_power_limit_reason(target,result,cfg).endswith('CAP_ZERO_UNQUALIFIED')
    assert result==0 and s.command_desired_intent=='NEUTRALIZE'
    assert not any(t in (b.topics()['input_limit'],b.topics()['output_limit']) and int(v)>0 for t,v,_ in accepted_calls(b))
    assert (b.topics()['input_limit'],'0',False) in accepted_calls(b)
    assert (b.topics()['output_limit'],'0',False) in accepted_calls(b)
    assert s.command_effect_confirmed is False


@pytest.mark.parametrize('target,key', [(650,'chargeMaxLimit'),(-650,'inverseMaxPower')])
def test_old_resync_cannot_bypass_new_zero_cap(target,key):
    c,s,cfg,b,r=issued(target)
    matching(r,target,target);r['properties'][key]=0
    report_at(c,cfg,r,104,2,started=103)
    b.client.publish.reset_mock()
    with clock(140):
        # Fresh zero after retry window and active command state from same report.
        report_at(c,cfg,r,140,3,started=139)
        c._force_resend_signed_target(target,'TEST_CAP_CHANGED')
    assert s.command_desired_signed_target_w==0
    assert s.command_desired_intent=='NEUTRALIZE'
    assert not any(t in (b.topics()['input_limit'],b.topics()['output_limit']) and int(v)>0 for t,v,_ in accepted_calls(b))


def test_cap_change_between_batch_operations_no_active_publish():
    from tests.test_p0_staged_preparation_dispatch import live, command, zero_report
    c,s,cfg,b,r=live(-500,-500)
    command(c,650,101)
    zero_report(c,cfg,r,103,2,'Output mode');command(c,650,103.1)
    zero_report(c,cfg,r,110,3,'Output mode')
    def on_publish(*args,**kwargs):
        if args[0]==b.topics()['ac_mode']:
            with clock(111):send(b,'charge_max_limit_number_state',0)
        return SimpleNamespace(rc=0)
    b.client.publish.side_effect=on_publish
    command(c,650,111)
    rec=s.command_last_dispatch_record
    assert rec.accepted_fields==('ac_mode',) and not rec.active_limit_accepted
    zero_report(c,cfg,r,114,4,'Input mode')
    assert command(c,650,115)==0
    assert s.command_desired_intent=='NEUTRALIZE'
    assert not any(t==b.topics()['input_limit'] and int(v)>0 for t,v,_ in accepted_calls(b))


def test_cap_change_immediately_before_active_dispatch(monkeypatch):
    from tests.test_p0_staged_preparation_dispatch import live, command
    c,s,cfg,b,r=live(500,500)
    original=c._clamp_signed_target_to_device_limits
    injected=False
    def clamp(target,config):
        nonlocal injected
        # First calculation and initial authorization see positive cap. Inject
        # a current zero only at the single actual active dispatch recheck.
        import inspect
        if inspect.currentframe().f_back.f_code is c._send_command_field.__func__.__code__ and not injected:
            injected=True
            send(b,'charge_max_limit_number_state',0)
        return original(target,config)
    monkeypatch.setattr(c,'_clamp_signed_target_to_device_limits',clamp)
    command(c,650,101)
    assert injected and 'DEVICE_CAP_CHANGED_BEFORE_DISPATCH' in s.active_limiters
    assert s.command_last_dispatch_record.status=='LOCAL_REJECTED'
    assert not s.command_last_dispatch_record.active_limit_accepted
    assert not any(t==b.topics()['input_limit'] and int(v)>0 for t,v,_ in accepted_calls(b))


def test_fast_capture_zero_and_conflict_do_not_claim_headroom():
    c,s,cfg,b,r=issued();r['properties']['chargeMaxLimit']=0
    report_at(c,cfg,r,104,2,started=103)
    with clock(104):assert c._fast_capture_effective_zendure_limit_w(cfg)==0


def test_invalid_raw_does_not_invent_zero():
    e=CommandReadbackEvidence();e.bind(DEVICE,1)
    assert e.observe('chargeMaxLimit','MQTT',False,0,DEVICE,1000,100)
    assert e.cap_disposition('chargeMaxLimit',None,None,None,101,30)['state']=='CAP_UNKNOWN_OPTIONAL'


@pytest.mark.parametrize('target,key,field', [(650,'chargeMaxLimit','charge_max_limit_number_state'),(-650,'inverseMaxPower','inverse_max_power_state')])
def test_actual_cap_conflict_blocks_only_relevant_active_direction(target,key,field):
    with clock(100):
        c,s,cfg,_,b,r=setup(preferred_http=True,grid=0)
        cfg=c.config_manager.get();b.config_getter=lambda:cfg
        report_at(c,cfg,r,100,1,started=99)
    with clock(101):
        send(b,field,500)
        assert c._clamp_signed_target_to_device_limits(-target,cfg)==-target
        assert c._publish_signed_target(target,reason='TEST')==0
    assert s.command_desired_intent=='NEUTRALIZE'
    assert not any(t in (b.topics()['input_limit'],b.topics()['output_limit']) and int(v)>0 for t,v,_ in accepted_calls(b))


def test_optional_missing_cap_preserves_existing_config_bound():
    c,s,cfg,b,r=issued();r['properties'].pop('chargeMaxLimit')
    report_at(c,cfg,r,104,2,started=103)
    with clock(104):
        assert c._clamp_signed_target_to_device_limits(650,cfg)==650


def test_cap_public_reason_not_generic_power_limit():
    from web_ui import _power_limit_public_text
    assert 'Laden gesperrt' in _power_limit_public_text('ZENDURE_CHARGE_CAP_ZERO_UNQUALIFIED')
    assert 'widersprüchliche' in _power_limit_public_text('ZENDURE_DISCHARGE_CAP_CONFLICT')
