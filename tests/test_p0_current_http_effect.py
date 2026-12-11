# SPDX-License-Identifier: AGPL-3.0-or-later
"""D04: exact current effect from HTTP; no guard or unknown-write release."""
from types import SimpleNamespace
import pytest
from tests.test_p0_issued_http_observation import issued, matching, report_at
from tests.test_p0_neutral_observation_span import clock
from tests.test_v18_3_wp2_integrated_command_transport import send, forbid_real_http


def monitor(c,s,cfg,target,mono):
    with clock(mono):
        c._store_signed_target(target,'TEST','TEST','TEST')
        s.update_zendure_mqtt_status(cfg)
        c.update_command_effect_monitor(cfg)


@pytest.mark.parametrize('target,actual', [(650,648),(-650,-648)])
def test_current_http_match_confirms_ac_effect_not_mqtt_health(target,actual):
    c,s,cfg,b,r=issued(target);matching(r,target,actual)
    report_at(c,cfg,r,104,2,started=103)
    before=b.client.publish.call_count
    monitor(c,s,cfg,target,104)
    assert s.command_effect_confirmed
    assert s.command_effect_category=='COMMAND_TARGET_TRACKING_EFFECTIVE'
    assert 'Lokale API' in s.command_effect_reason
    assert not s.zendure_mqtt_live_confirmed
    assert s.command_issued_http_observation['device_ack'] is False
    assert b.client.publish.call_count==before
    assert not s.command_uncertain_mqtt_active


def test_http_neutralization_requires_issued_zero_and_matches():
    c,s,cfg,b,r=issued()
    with clock(102): c._publish_neutralization('TEST',force=True)
    rec=s.command_last_accepted_dispatch
    matching(r,0,0);r['properties']['acMode']=rec.desired.ac_mode
    report_at(c,cfg,r,105,2,started=104)
    before=b.client.publish.call_count
    monitor(c,s,cfg,0,105)
    assert s.command_effect_confirmed
    assert s.command_effect_category=='COMMAND_NEUTRALIZATION_CONFIRMED'
    assert b.client.publish.call_count==before


@pytest.mark.parametrize('case',['old_request','wrong_limit','wrong_power','missing_power','ac_conflict','expired','worker_change','new_desired','foreign','guard','unknown','unadmitted'])
def test_bad_or_historical_report_never_confirms_current_effect(case):
    c,s,cfg,b,r=issued();matching(r)
    if case=='wrong_limit':r['properties']['inputLimit']=500
    if case=='wrong_power':r['properties']['gridInputPower']=0
    if case=='missing_power':r['properties'].pop('outputHomePower')
    if case=='foreign':r['sn']='OTHER'
    if case=='ac_conflict':
        with clock(103):send(b,'output_home_power',400)
    report_at(c,cfg,r,104,2,started=100 if case=='old_request' else 103)
    if case=='worker_change':c.zendure_api_worker.request_stop()
    if case=='new_desired':
        with clock(105):c._publish_signed_target(700,reason='NEW_DESIRED')
    if case=='guard':c._late_effect_guard_active=True
    if case=='unknown':
        with clock(105):
            b.client.publish.return_value=SimpleNamespace(rc=None)
            c._publish_signed_target(900,reason='UNKNOWN_NEXT')
    if case=='unadmitted':
        worker=c.zendure_api_worker
        worker._publish(data_success_sequence=3)
    monitor(c,s,cfg,700 if case=='new_desired' else 650,125 if case=='expired' else 106)
    assert not s.command_effect_confirmed
    if case=='guard':assert c._late_effect_guard_active
    if case=='unknown':assert s.has_unresolved_write


def test_historical_match_is_not_live_after_new_mismatching_report():
    c,s,cfg,b,r=issued();matching(r)
    report_at(c,cfg,r,104,2,started=103)
    monitor(c,s,cfg,650,104);assert s.command_effect_confirmed
    matching(r,500,0);report_at(c,cfg,r,108,3,started=107)
    assert s.command_issued_http_observation['physical_tracking']=='OBSERVED_MATCH'
    monitor(c,s,cfg,650,108)
    assert not s.command_effect_confirmed
    assert s.command_effect_category=='COMMAND_TELEMETRY_UNCERTAIN'


@pytest.mark.parametrize('case',['config','mqtt_reconnect','prep','stop','smartmode','mixed_core','unconfirmed_neutral'])
def test_other_context_and_safety_states_do_not_qualify(case):
    c,s,cfg,b,r=issued();matching(r)
    if case=='smartmode':r['properties']['smartMode']=0
    if case=='mixed_core':
        with clock(103):send(b,'input_limit_state',999)
    report_at(c,cfg,r,104,2,started=103.5)
    if case=='config': cfg['MIN_COMMAND_CHANGE_W']=101
    if case=='mqtt_reconnect':
        with clock(105):b.on_disconnect(b.client,None,None,0);b.on_connect(b.client,None,None,0)
    if case=='prep':c._preparation_pending=True
    if case=='stop':s.set_mode('STOP_HOLD')
    if case=='unconfirmed_neutral':s.command_neutralization_active=True
    monitor(c,s,cfg,650,106)
    assert not s.command_effect_confirmed


def test_small_active_target_not_effective_below_diagnostic_threshold():
    c,s,cfg,b,r=issued(50);matching(r,50,50)
    report_at(c,cfg,r,104,2,started=103)
    monitor(c,s,cfg,50,104)
    assert not s.command_effect_confirmed


def test_neutralization_requires_both_observed_zero_limits():
    c,s,cfg,b,r=issued()
    with clock(102): c._publish_neutralization('TEST',force=True)
    rec=s.command_last_accepted_dispatch
    matching(r,0,0);r['properties']['acMode']=rec.desired.ac_mode
    r['properties']['inputLimit']=650
    report_at(c,cfg,r,105,2,started=104)
    monitor(c,s,cfg,0,105)
    assert not s.command_effect_confirmed and s.command_neutralization_active
