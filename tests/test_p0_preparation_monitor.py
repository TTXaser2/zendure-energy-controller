# SPDX-License-Identifier: AGPL-3.0-or-later
"""D05/D09: effect monitor does not issue or time out an unsent active target."""
import pytest
from tests.test_p0_staged_preparation_dispatch import live, command, calls, zero_report
from tests.test_p0_neutral_observation_span import clock

@pytest.mark.parametrize('first,new', [(500,-650),(-500,650)])
def test_pending_preparation_is_not_mismatch_or_reconnect_resync(first,new):
    c,s,cfg,b,r=live(first,first)
    command(c,new,101)
    c._store_signed_target(new,'TEST','TEST','TEST')
    assert c._preparation_pending
    c._last_zendure_mqtt_status='ZENDURE_MQTT_STALE'
    c._mqtt_uncertain_had_hard_loss=True
    s.zendure_mqtt_overall_status='ZENDURE_MQTT_OK'
    s.zendure_mqtt_live_confirmed=True
    before=calls(b)
    for t in (102,250,450):
        with clock(t): c.update_command_effect_monitor(cfg)
        assert s.command_effect_category=='COMMAND_STATE_VERIFYING'
        assert not s.command_effect_confirmed
        assert not s.command_not_effective_active
        assert calls(b)==before
        assert s.command_resync_count==0
    assert c._command_effect_telemetry_pause_epoch==1102


def test_pending_preparation_preserves_existing_mismatch():
    c,s,cfg,b,r=live();command(c,-650,101)
    c._store_signed_target(-650,'TEST','TEST','TEST')
    s.command_not_effective_active=True
    s.command_not_effective_since_epoch=1000
    s.command_not_effective_reason='prior confirmed mismatch'
    with clock(102): c.update_command_effect_monitor(cfg)
    assert s.command_not_effective_active
    assert s.command_not_effective_since_epoch==1000
    assert s.command_not_effective_reason=='prior confirmed mismatch'
    assert not s.command_effect_confirmed

@pytest.mark.parametrize('old', [650,-650])
def test_no_active_resync_without_current_intent(old):
    c,s,cfg,b,r=live()
    with clock(101): assert c._force_resend_signed_target(old,'OLD') is False
    assert calls(b)==[]
    assert s.command_resync_count==0
    assert s.command_resync_suppressed_reason=='RESYNC_REQUIRES_CURRENT_PREPARED_INTENT'


def test_historical_target_does_not_replace_current_intent():
    c,s,cfg,b,r=live();command(c,650,101)
    before=calls(b)
    with clock(102): assert c._force_resend_signed_target(-900,'OLD') is False
    assert calls(b)==before
    assert s.command_desired_signed_target_w==650
    assert s.command_resync_count==0


def test_monitor_preparation_does_not_consume_stop_neutralization():
    c,s,cfg,b,r=live();command(c,-650,101)
    cfg['MANUAL_MODE']='STOP_HOLD'
    with clock(102):
        c._publish_neutralization('STOP',force=True)
        c._store_signed_target(0,'STOP','STOP','STOP')
    assert s.command_neutralization_active
    with clock(103): c.update_command_effect_monitor(cfg)
    assert s.command_desired_intent=='NEUTRALIZE'
    assert 'aktive Leistungsanforderung noch nicht gesendet' not in s.command_effect_reason
    assert all(k!='ac_mode' and (k=='smart_mode' or int(v)==0) for k,v in calls(b))
