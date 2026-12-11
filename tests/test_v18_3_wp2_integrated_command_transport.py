# SPDX-License-Identifier: AGPL-3.0-or-later
"""V0.8 WP2 combined command/transport/readback/physical-effect guards.
Actual bridge and controller; all transports synthetic and no external writes.
"""
from types import SimpleNamespace
from unittest.mock import Mock, patch
import time

import pytest
import requests

from mqtt_bridge import MqttBridge
from state import ControllerState
from tests.test_operation_priority import base_cfg, NoopLogger
from tests.test_v18_3_wp2_http_identity import make_snapshot
from tests.test_v12_11_2_rc19_status_diagnostics_stabilization import payload as view_payload
from tests import test_v12_11_2_rc18_async_local_api as f


@pytest.fixture(autouse=True)
def forbid_real_http():
    with patch('requests.sessions.Session.request', side_effect=AssertionError('unexpected HTTP request')) as req:
        yield req
        req.assert_not_called()


def setup(*, preferred_http=True, rc=0, grid=444, level=66):
    cfg = f.base_cfg(**f.api_config(ZENDURE_LOCAL_API_TELEMETRY_FALLBACK_ONLY=not preferred_http),
                     ZENDURE_MQTT_CRITICAL_GROUP_STALE_SECONDS=90)
    report = f.payload(level,grid)
    worker = f.ZendureLocalApiWorker(f.ScriptedClient([report]),cfg)
    state=ControllerState()
    c,s,cfg,events=f.Rc18AsyncLocalApiTests().make_controller_with_worker(worker,cfg,state)
    # Model the production single effective ConfigManager. The old fixture
    # kept a second config dictionary, including a different journal path.
    cfg=c.config_manager.get()
    b=MqttBridge(s,c.config_manager.get,NoopLogger()); c.mqtt=b
    b.client=Mock(); b.client.publish.return_value=SimpleNamespace(rc=rc)
    b.start(); b.on_connect(b.client,None,None,0)
    return c,s,cfg,events,b,report


def admit_http(c,cfg,report,age=0):
    worker=c.zendure_api_worker
    data=f.parse_local_api_report(report,worker.current_config())
    wall,mono=time.time()-age,time.monotonic()-age
    worker._publish(config_generation=worker.config_generation,worker_state='IDLE',latest_attempt_ok=True,
        last_attempt_wall_epoch=wall,last_attempt_monotonic=mono,last_success_wall_epoch=wall,
        last_success_monotonic=mono,successful_data=data,successful_data_config_generation=worker.config_generation,
        data_success_sequence=1,latest_parse_warning_count=len(data.parse_warnings))
    c.update_zendure_telemetry_from_local_api_snapshot(cfg)


def send(b, key, value, retain=False):
    b.on_message(b.client,None,SimpleNamespace(topic=b.topics()[key],payload=str(value).encode(),retain=retain))


def emit_mqtt(b, *, grid=444, soc=71, smart='ON', input_limit=500, retained=False):
    for k,v in [('battery_soc',soc),('grid_input_power',grid),('output_home_power',0),
                ('smart_mode_state',smart),('ac_mode_state','Input mode'),('input_limit_state',input_limit),('output_limit_state',0)]:
        send(b,k,v,retained)


def accepted_calls(b):
    return [(x.args[0],x.args[1],x.kwargs['retain']) for x in b.client.publish.call_args_list]


@pytest.mark.parametrize('rc',[0,4])
def test_http_current_without_critical_mqtt_is_not_effect_or_new_owner(rc):
    c,s,cfg,_,b,report=setup(rc=rc)
    admit_http(c,cfg,report)
    s.update_zendure_mqtt_status(cfg)
    snap=s.snapshot(); assert snap['zendure_soc_source']=='Lokale API' and snap['zendure_ac_source']=='Lokale API'
    assert not s.zendure_mqtt_live_confirmed
    assert c._command_state_snapshot(cfg)['complete']
    s.set_mode('HOLD')
    target=c._publish_signed_target(650,reason='TEST_ACTIVE');c._store_signed_target(target,'TEST','TEST','TEST')
    c.update_command_effect_monitor(cfg)
    calls=accepted_calls(b); assert calls and all(t in {b.topics()[k] for k in ('smart_mode','ac_mode','input_limit','output_limit')} and not retain for t,_,retain in calls)
    assert s.mqtt_commands_sent==(len(calls) if rc==0 else 0)
    assert len(b.last_published_values)==(len({x[0] for x in calls}) if rc==0 else 0)
    expected_effect='COMMAND_TELEMETRY_UNCERTAIN' if rc==0 else 'COMMAND_WRITE_UNRESOLVED'
    assert s.command_effect_category==expected_effect and not s.command_effect_confirmed
    assert s.current_mode=='HOLD'
    diag=view_payload(cfg,s.snapshot())['diag'];assert diag['effect_raw']==expected_effect and diag['effect_tone']!='ok'


def test_fallback_only_prefers_mqtt_soc_ac_but_exposes_http_readback_source():
    c,s,cfg,_,b,report=setup(preferred_http=False)
    # HTTP first, then actual non-retained MQTT SOC/AC without the command properties.
    admit_http(c,cfg,report)
    for k,v in [('battery_soc',71),('grid_input_power',123),('output_home_power',0)]:send(b,k,v)
    c.update_zendure_telemetry_from_local_api_snapshot(cfg);s.update_zendure_mqtt_status(cfg)
    snap=s.snapshot(); assert snap['zendure_soc_source']=='MQTT' and snap['zendure_ac_source']=='MQTT'
    assert s.battery_soc==71 and s.actual_zendure_system_signed_power==123
    assert snap['zendure_command_readback_evidence']['quality']=='HTTP_COMPLETE'
    assert c._command_state_snapshot(cfg)['source']=='Lokale API'
    # Conflicting smartMode from bound MQTT cannot authorize a new nonzero limit.
    send(b,'smart_mode_state','OFF');target=c._publish_signed_target(650,reason='TEST_ACTIVE')
    c._store_signed_target(target,'TEST','TEST','TEST');c.update_command_effect_monitor(cfg)
    assert not any(t in (b.topics()['input_limit'],b.topics()['output_limit']) and int(v)>0 for t,v,_ in accepted_calls(b))
    assert not s.command_effect_confirmed and not s.command_readback_matches_desired
    b.client.publish.reset_mock();c._publish_neutralization('TEST_SAFETY',force=True)
    calls=accepted_calls(b);assert (b.topics()['input_limit'],'0',False) in calls and (b.topics()['output_limit'],'0',False) in calls


def test_mqtt_only_command_transport_works_with_http_unavailable():
    c,s,cfg,_,b,report=setup(preferred_http=False)
    # Failed worker attempt, no successful HTTP data.
    c.zendure_api_worker._publish(worker_state='BACKOFF',latest_attempt_ok=False,latest_error_code='CONNECTION_ERROR',last_attempt_monotonic=time.monotonic(),last_attempt_wall_epoch=time.time())
    emit_mqtt(b);c.update_zendure_telemetry_from_local_api_snapshot(cfg);s.update_zendure_mqtt_status(cfg)
    assert s.zendure_mqtt_overall_status=='ZENDURE_MQTT_OK' and s.zendure_mqtt_live_confirmed
    assert c._command_state_snapshot(cfg)['complete']
    assert s.snapshot()['zendure_soc_source']=='MQTT' and s.snapshot()['zendure_ac_source']=='MQTT'
    target=c._publish_signed_target(650,reason='TEST_ACTIVE');c._store_signed_target(target,'TEST','TEST','TEST')
    assert (b.topics()['input_limit'],'650',False) in accepted_calls(b)
    assert s.mqtt_commands_sent>0
    assert not s.command_readback_matches_desired
    send(b,'input_limit_state',650)
    assert s.command_readback_matches_desired
    assert not s.command_effect_confirmed


@pytest.mark.parametrize('invalid',['missing','foreign','retained'])
def test_untrusted_observations_never_enable_dynamic_limits(invalid):
    c,s,cfg,_,b,report=setup()
    if invalid=='missing':report.pop('sn')
    if invalid=='foreign':report['sn']='FOREIGN'
    if invalid=='retained':
        report.pop('sn');emit_mqtt(b,retained=True)
    admit_http(c,cfg,report);s.update_zendure_mqtt_status(cfg)
    assert not c._command_state_snapshot(cfg)['complete']
    assert not s.zendure_mqtt_live_confirmed
    target=c._publish_signed_target(650,reason='TEST_ACTIVE');c._store_signed_target(target,'TEST','TEST','TEST');c.update_command_effect_monitor(cfg)
    assert not any(t in (b.topics()['input_limit'],b.topics()['output_limit']) and int(v)>0 for t,v,_ in accepted_calls(b))
    assert not s.command_effect_confirmed
    assert not s.command_readback_matches_desired


def test_explicit_broker_port_failure_is_not_retried_with_different_port_or_gateway():
    cfg=base_cfg(DEVICE_ID='HEADUNIT-1',MQTT_BROKER='192.0.2.99',MQTT_PORT=8883)
    s=ControllerState();b=MqttBridge(s,lambda:cfg,NoopLogger());b.client=Mock();b.client.connect.side_effect=OSError('synthetic broker unavailable')
    with pytest.raises(OSError):b.start()
    b.client.connect.assert_called_once_with('192.0.2.99',8883,60)
    b.client.loop_start.assert_not_called();b.client.publish.assert_not_called()
    assert not s.mqtt_connected


def test_actual_auto_cycle_http_current_mqtt_critical_stale_is_not_fake_safe_state():
    c,s,cfg,_,b,report=setup(preferred_http=True,rc=4,grid=0)
    cfg.update(BATTERY_CARE_ENABLED=False,NIGHT_DISCHARGE_ENABLED=False,MANUAL_MODE='AUTO',MQTT_DISCONNECTED_SAFE_STATE=False)
    admit_http(c,cfg,report);s.update_zendure_mqtt_status(cfg)
    s.set_mode('HOLD')
    c.run_once(cfg);s.update_data_validity_model(cfg);c.update_command_effect_monitor(cfg)
    assert s.current_mode=='HOLD' and s.soc_valid and s.actual_zendure_power_valid
    assert not s.zendure_mqtt_live_confirmed and not s.command_effect_confirmed
    assert s.command_effect_category=='COMMAND_WRITE_UNRESOLVED'
    assert s.has_unresolved_write
    assert s.mqtt_commands_sent==0


def test_actual_auto_cycle_both_sources_stale_requires_real_safety_zero():
    c,s,cfg,_,b,report=setup(preferred_http=True,grid=444)
    cfg.update(BATTERY_CARE_ENABLED=False,NIGHT_DISCHARGE_ENABLED=False,MANUAL_MODE='AUTO',MQTT_DISCONNECTED_SAFE_STATE=False)
    admit_http(c,cfg,report,age=150);s.update_zendure_mqtt_status(cfg)
    s.set_mode('HOLD');c.run_once(cfg);s.update_data_validity_model(cfg);c.update_command_effect_monitor(cfg)
    assert s.current_mode=='SAFE_STATE' and 'SOC_STALE' in s.active_limiters and not s.soc_valid
    assert not s.command_effect_confirmed
    calls=accepted_calls(b)
    assert (b.topics()['input_limit'],'0',False) in calls and (b.topics()['output_limit'],'0',False) in calls
    assert not any(t in (b.topics()['input_limit'],b.topics()['output_limit']) and int(v)>0 for t,v,_ in calls)


def test_live_neutralization_is_not_active_tracking_in_status():
    c,s,cfg,_,b,report=setup(preferred_http=False,grid=0)
    emit_mqtt(b,grid=0,input_limit=0)
    send(b,'pack_input_power',400);send(b,'grid_off_power',400);send(b,'output_pack_power',0)
    s.update_zendure_mqtt_status(cfg);s.update_data_validity_model(cfg)
    c._publish_neutralization('TEST_SAFETY',force=True);c.update_command_effect_monitor(cfg)
    assert s.command_effect_category=='COMMAND_NEUTRALIZATION_CONFIRMED' and s.command_effect_confirmed
    diag=view_payload(cfg,s.snapshot())['diag']
    assert diag['effect_raw']=='COMMAND_NEUTRALIZATION_CONFIRMED'
    assert diag['effect']=='Neutralisierung bestätigt'
