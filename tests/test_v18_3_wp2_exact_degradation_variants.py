# SPDX-License-Identifier: AGPL-3.0-or-later
"""Original trace variants: actually aged observations, not merely absent topics."""
from unittest.mock import patch

from tests.test_v18_3_wp2_integrated_command_transport import (
    setup, admit_http, emit_mqtt, accepted_calls, view_payload, forbid_real_http,
)


def cycle(c,s,cfg):
    cfg.update(BATTERY_CARE_ENABLED=False,NIGHT_DISCHARGE_ENABLED=False,
               MANUAL_MODE='AUTO',MQTT_DISCONNECTED_SAFE_STATE=False)
    s.set_mode('HOLD'); c.run_once(cfg); s.update_data_validity_model(cfg)
    c.update_command_effect_monitor(cfg)


def test_aged_mqtt_both_critical_groups_http_current_actual_hold():
    with patch('time.monotonic',return_value=1000),patch('time.time',return_value=1800000000):
        c,s,cfg,_,b,report=setup(preferred_http=True,rc=4,grid=0)
        emit_mqtt(b,grid=0)
        s.update_zendure_mqtt_status(cfg)
        assert s.zendure_mqtt_live_confirmed
    with patch('time.monotonic',return_value=1121),patch('time.time',return_value=1800000121):
        admit_http(c,cfg,report);s.update_zendure_mqtt_status(cfg)
        assert s.mqtt_connected and not s.zendure_mqtt_live_confirmed
        assert set(s.zendure_mqtt_stale_critical_groups.split(','))=={'soc','headunit_power'}
        assert s.zendure_mqtt_critical_data_age_s==121
        cycle(c,s,cfg)
        snap=s.snapshot();diag=view_payload(cfg,snap)['diag']
        assert s.current_mode=='HOLD' and s.soc_valid and s.actual_zendure_power_valid
        assert snap['zendure_soc_source']==snap['zendure_ac_source']=='Lokale API'
        assert not s.command_effect_confirmed and diag['effect_tone']!='ok'
        assert s.mqtt_commands_sent==0


def test_aged_mqtt_and_http_both_expired_real_safe_state():
    with patch('time.monotonic',return_value=1000),patch('time.time',return_value=1800000000):
        c,s,cfg,_,b,report=setup(preferred_http=True,grid=444)
        emit_mqtt(b,grid=444);admit_http(c,cfg,report);s.update_zendure_mqtt_status(cfg)
        assert s.zendure_mqtt_live_confirmed
    with patch('time.monotonic',return_value=1150),patch('time.time',return_value=1800000150):
        s.update_zendure_mqtt_status(cfg);cycle(c,s,cfg)
        assert s.current_mode=='SAFE_STATE' and not s.soc_valid
        assert not s.zendure_mqtt_live_confirmed and not s.command_effect_confirmed
        calls=accepted_calls(b)
        assert (b.topics()['input_limit'],'0',False) in calls and (b.topics()['output_limit'],'0',False) in calls
        assert not any(t in (b.topics()['input_limit'],b.topics()['output_limit']) and int(v)>0 for t,v,_ in calls)


def test_soc_only_http_unknown_mqtt_does_not_fake_safe_or_active_limit():
    c,s,cfg,_,b,report=setup(preferred_http=True,rc=4,grid=0)
    report={'sn':report['sn'],'properties':{'electricLevel':66}}
    admit_http(c,cfg,report)
    assert s.battery_soc==66 and not c._command_state_snapshot(cfg)['complete']
    # UNKNOWN is the specified consumer variant, not synthesized by this producer.
    s.zendure_mqtt_overall_status='ZENDURE_MQTT_UNKNOWN'
    cycle(c,s,cfg)
    assert s.current_mode=='HOLD' and s.soc_valid and not s.actual_zendure_power_valid
    assert not s.command_effect_confirmed
    snap=s.snapshot();snap['zendure_mqtt_overall_status']='ZENDURE_MQTT_UNKNOWN'
    diag=view_payload(cfg,snap)['diag']
    assert diag['effect_tone']!='ok'
    assert not any(t in (b.topics()['input_limit'],b.topics()['output_limit']) and int(v)>0 for t,v,_ in accepted_calls(b))


def test_mqtt_fresh_with_actually_expired_http_can_ack_active_limit():
    with patch('time.monotonic',return_value=1000),patch('time.time',return_value=1800000000):
        c,s,cfg,_,b,report=setup(preferred_http=False)
        admit_http(c,cfg,report)
    with patch('time.monotonic',return_value=1150),patch('time.time',return_value=1800000150):
        emit_mqtt(b);c.update_zendure_telemetry_from_local_api_snapshot(cfg);s.update_zendure_mqtt_status(cfg)
        assert s.snapshot()['zendure_soc_source']==s.snapshot()['zendure_ac_source']=='MQTT'
        target=c._publish_signed_target(650,reason='TEST_ACTIVE');c._store_signed_target(target,'TEST','TEST','TEST')
        assert (b.topics()['input_limit'],'650',False) in accepted_calls(b)
        from tests.test_v18_3_wp2_integrated_command_transport import send
        # A subsequent acknowledgement must have a distinct monotonic receipt.
        with patch('time.monotonic',return_value=1151),patch('time.time',return_value=1800000151):
            send(b,'input_limit_state',650)
        assert s.command_readback_matches_desired and not s.command_effect_confirmed
