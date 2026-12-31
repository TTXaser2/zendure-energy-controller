# SPDX-License-Identifier: AGPL-3.0-or-later
"""CP293: guard stabilization needs new complete, bound receipts, not elapsed cache time."""
from unittest.mock import patch
import pytest
from tests.test_v18_3_wp2_integrated_command_transport import setup, emit_mqtt, send, forbid_real_http
from tests import test_v12_11_2_rc15_command_publish_readback_guard as legacy


def clock(mono, wall=None):
    from contextlib import ExitStack
    stack=ExitStack()
    stack.enter_context(patch('time.monotonic',return_value=float(mono)))
    stack.enter_context(patch('time.monotonic_ns',return_value=int(mono*1e9)))
    stack.enter_context(patch('time.time',return_value=float(wall if wall is not None else 1000+mono)))
    return stack


def live_guard():
    with clock(100):
        c,s,cfg,_,b,_=setup(preferred_http=False,grid=0)
        emit_mqtt(b,grid=0,input_limit=500)
        c._activate_late_effect_guard('DISCHARGE','CHARGE',500,'TEST')
    assert c._late_effect_guard_active
    return c,s,cfg,b


def evaluate(c,cfg,mono,wall=None):
    with clock(mono,wall):
        import time
        now=time.time()
        observation=c._command_power_observation(now,cfg)
        c._evaluate_late_effect_guard(cfg,observation,absolute_tolerance_w=80,actual_text='test',now_epoch=now)


def samples(b,mono,*,core=True,ac=True,wall=None,grid=0):
    with clock(mono,wall):
        if core and ac:
            emit_mqtt(b,grid=grid,input_limit=0)
        elif core:
            for k,v in [('smart_mode_state','ON'),('ac_mode_state','Input mode'),('input_limit_state',0),('output_limit_state',0)]:
                send(b,k,v)
        elif ac:
            send(b,'grid_input_power',grid);send(b,'output_home_power',0)


def test_legacy_two_early_samples_then_cache_cannot_release():
    f=legacy.Rc15CommandPublishReadbackGuardTests()
    c,s,_,cfg=f._activate_guard_for_release_test()
    for mono in (100,102):
        with clock(mono):
            f.set_command_state(s,now=1000+mono,input_limit=0,output_limit=0)
            f.set_observation(s,epoch=1000+mono,signed=0,direction='NEUTRAL')
            c.update_command_effect_monitor(cfg)
    with clock(108):
        c.update_command_effect_monitor(cfg)
    assert c._late_effect_guard_active
    assert c._late_effect_guard_neutral_observation_count==2
    with clock(109):
        f.set_command_state(s,now=1109,input_limit=0,output_limit=0)
        f.set_observation(s,epoch=1109,signed=0,direction='NEUTRAL')
        c.update_command_effect_monitor(cfg)
    assert not c._late_effect_guard_active


def test_live_receipts_not_evaluation_delay_or_wall_clock():
    c,s,cfg,b=live_guard()
    samples(b,101);evaluate(c,cfg,101)
    samples(b,103);evaluate(c,cfg,109,wall=9000)
    assert c._late_effect_guard_active
    assert c._late_effect_guard_neutral_observation_count==2
    evaluate(c,cfg,110,wall=1)
    assert c._late_effect_guard_active
    samples(b,111,wall=10);evaluate(c,cfg,111,wall=10)
    assert not c._late_effect_guard_active


@pytest.mark.parametrize('core,ac',[(True,False),(False,True)])
def test_update_only_core_or_only_power_does_not_count(core,ac):
    c,s,cfg,b=live_guard()
    samples(b,101);evaluate(c,cfg,101)
    samples(b,109,core=core,ac=ac);evaluate(c,cfg,109)
    assert c._late_effect_guard_active
    assert c._late_effect_guard_neutral_observation_count==1
    samples(b,110);evaluate(c,cfg,110)
    assert not c._late_effect_guard_active


def test_reconnect_resets_observation_window():
    c,s,cfg,b=live_guard()
    samples(b,101);evaluate(c,cfg,101)
    with clock(108):
        b.on_disconnect(b.client,None,None,0)
        b.on_connect(b.client,None,None,0)
    samples(b,109);evaluate(c,cfg,109)
    assert c._late_effect_guard_active
    assert c._late_effect_guard_neutral_observation_count==1
    samples(b,116);evaluate(c,cfg,116)
    assert not c._late_effect_guard_active


def test_non_neutrality_resets_window():
    c,s,cfg,b=live_guard()
    samples(b,101);evaluate(c,cfg,101)
    samples(b,105,grid=400);evaluate(c,cfg,105)
    assert c._late_effect_guard_neutral_observation_count==0
    samples(b,109);evaluate(c,cfg,109)
    assert c._late_effect_guard_active
    samples(b,116);evaluate(c,cfg,116)
    assert not c._late_effect_guard_active


def test_pre_write_receipts_do_not_start_window():
    c,s,cfg,b=live_guard()
    evaluate(c,cfg,101)
    assert c._late_effect_guard_active
    assert c._late_effect_guard_neutral_observation_count==0
    samples(b,102);evaluate(c,cfg,102)
    assert c._late_effect_guard_neutral_observation_count==1


def test_stale_core_does_not_qualify_even_with_new_power():
    c,s,cfg,b=live_guard()
    samples(b,101);evaluate(c,cfg,101)
    samples(b,140,core=False);evaluate(c,cfg,140)
    assert c._late_effect_guard_active
    assert c._late_effect_guard_neutral_observation_count==0


def http_samples(c,cfg,report,mono,sequence,*,grid=0,limit=0):
    from tests import test_v12_11_2_rc18_async_local_api as f
    with clock(mono):
        report['properties']['gridInputPower']=grid
        report['properties']['inputLimit']=limit
        worker=c.zendure_api_worker
        data=f.parse_local_api_report(report,worker.current_config())
        worker._publish(config_generation=worker.config_generation,worker_state='IDLE',latest_attempt_ok=True,
            last_attempt_wall_epoch=1000+mono,last_attempt_monotonic=mono,last_success_wall_epoch=1000+mono,
            last_success_monotonic=mono,successful_data=data,successful_data_config_generation=worker.config_generation,
            data_success_sequence=sequence,latest_parse_warning_count=len(data.parse_warnings))
        c.update_zendure_telemetry_from_local_api_snapshot(cfg)


def test_bound_http_group_original_receipts_and_no_legacy_fallback():
    with clock(100):
        c,s,cfg,_,b,report=setup(preferred_http=True,grid=0)
        assert s.qualified_neutral_receipt_group(cfg,30,80) is None
    http_samples(c,cfg,report,101,1)
    with clock(101):
        group=s.qualified_neutral_receipt_group(cfg,30,80)
        assert group is not None and group[1]==(101,)*6
    with clock(104):
        c.update_zendure_telemetry_from_local_api_snapshot(cfg)
        assert s.qualified_neutral_receipt_group(cfg,30,80)==group
    http_samples(c,cfg,report,108,2)
    with clock(108):
        group2=s.qualified_neutral_receipt_group(cfg,30,80)
        assert group2 is not None and group2[0]==group[0] and group2[1]==(108,)*6


def test_http_neutral_group_disallowed_with_fresh_conflicting_mqtt_power():
    with clock(100):
        c,s,cfg,_,b,report=setup(preferred_http=True,grid=0)
    http_samples(c,cfg,report,101,1)
    with clock(102):
        send(b,'grid_input_power',500)
        assert s.qualified_neutral_receipt_group(cfg,30,80) is None


def test_new_zero_write_requires_new_observation_window():
    c,s,cfg,b=live_guard()
    samples(b,101);evaluate(c,cfg,101)
    with clock(108):
        # New actual neutral write (independent existing retry rules govern when
        # the controller may call this); force the retry gate open in fixture.
        c._command_state_verification_signature=''
        c._command_state_verification_monotonic=None
        c._resend_late_effect_guard_neutralization('TEST')
    assert c._late_effect_guard_neutral_observation_count==0
    samples(b,109);evaluate(c,cfg,109)
    assert c._late_effect_guard_active and c._late_effect_guard_neutral_observation_count==1
    samples(b,116);evaluate(c,cfg,116)
    assert not c._late_effect_guard_active
