# SPDX-License-Identifier: AGPL-3.0-or-later
"""CP90: HTTP selection can change without replaying report admission."""
import time
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from tests import test_v12_11_2_rc18_async_local_api as f
from tests.test_v18_3_wp2_mqtt_live_admission import bridge_for
from zendure_local_api import ZendureLocalApiWorker, parse_local_api_report


def setup(*, fallback=True, age=2, partial=False, soc_timeout=90, power_timeout=90):
    cfg = f.base_cfg(**f.api_config(ZENDURE_LOCAL_API_TELEMETRY_FALLBACK_ONLY=fallback),
                     SOC_STALE_TIMEOUT_SECONDS=soc_timeout, ZENDURE_POWER_STALE_TIMEOUT_SECONDS=power_timeout)
    report = f.payload(66, 444)
    if partial:
        report['properties'].pop('outputHomePower')
    worker = ZendureLocalApiWorker(f.ScriptedClient([report]), cfg)
    data = parse_local_api_report(report, worker.current_config())
    wall, mono = time.time()-age, time.monotonic()-age
    worker._publish(config_generation=worker.config_generation, worker_state='IDLE',
        latest_attempt_ok=True, last_attempt_wall_epoch=wall, last_attempt_monotonic=mono,
        last_success_wall_epoch=wall, last_success_monotonic=mono, successful_data=data,
        successful_data_config_generation=worker.config_generation, data_success_sequence=1)
    c, s, cfg, events = f.Rc18AsyncLocalApiTests().make_controller_with_worker(worker, cfg)
    b, _, _ = bridge_for(s,cfg)
    for key, value in [('battery_soc',71),('grid_input_power',0),('output_home_power',320)]:
        b.on_message(None,None,SimpleNamespace(topic=b.topics()[key],payload=str(value).encode(),retain=False))
    assert c.update_zendure_telemetry_from_local_api_snapshot(cfg)
    return c,s,cfg,events,b,wall,mono


def test_reselection_after_disconnect_preserves_receipts_and_no_replay():
    c,s,cfg,events,b,wall,mono=setup()
    assert s.battery_soc==71 and s.actual_zendure_system_signed_power==-320
    s.mark_zendure_mqtt_disconnect()
    s.zendure_local_api_new_success_applied=False
    with patch.object(s,'update_zendure_command_property',wraps=s.update_zendure_command_property) as command, \
         patch.object(s,'update_zendure_battery_metrics',wraps=s.update_zendure_battery_metrics) as pack:
        assert c.update_zendure_telemetry_from_local_api_snapshot(cfg)
        command.assert_not_called(); pack.assert_not_called()
        assert not c.update_zendure_telemetry_from_local_api_snapshot(cfg)
    assert s.battery_soc==66 and s.actual_zendure_system_signed_power==444
    assert s.last_soc_update_epoch==wall and s._soc_received_monotonic==mono
    assert s._power_received_monotonic['actual_zendure_grid_input_power']==mono
    assert s._power_received_monotonic['actual_zendure_discharge_power']==mono
    assert not s.zendure_local_api_new_success_applied
    kinds=[e['event_type'] for e in events.events]
    assert kinds.count('local_api_snapshot_applied')==1
    assert kinds.count('local_api_headunit_reselected')==1


def test_current_mqtt_retained_and_no_duplicate_event():
    c,s,cfg,events,_,_,_=setup()
    count=len(events.events)
    assert not c.update_zendure_telemetry_from_local_api_snapshot(cfg)
    assert s.battery_soc==71 and s.actual_zendure_system_signed_power==-320
    assert len(events.events)==count


@pytest.mark.parametrize('age,soc_timeout,power_timeout,expected_soc,expected_power', [
    (10,5,90,None,444),(10,90,5,66,None),(31,90,90,None,None)])
def test_expiry_is_independent(age,soc_timeout,power_timeout,expected_soc,expected_power):
    c,s,cfg,_,_,_,mono=setup(age=2,soc_timeout=soc_timeout,power_timeout=power_timeout)
    s.mark_zendure_mqtt_disconnect()
    with patch('time.monotonic',return_value=mono+age):
        c.update_zendure_telemetry_from_local_api_snapshot(cfg)
    assert s.battery_soc==expected_soc
    if expected_power is None:
        assert s.last_zendure_power_update_epoch is None
    else:
        assert s.actual_zendure_system_signed_power==expected_power


def test_expired_15s_effect_is_not_recreated_by_reselection():
    # Use an exactly representable origin. At a binary exponent boundary
    # (real uptime near 2048 s), (mono + 20) - mono need not equal 20.
    with patch('time.monotonic',return_value=2040.0):
        c,s,cfg,_,_,_,mono=setup()
        s.mark_zendure_mqtt_disconnect()
    assert mono == 2038.0
    with patch('time.monotonic',return_value=mono+20):
        assert c.update_zendure_telemetry_from_local_api_snapshot(cfg)
        assert s.selected_ac_power_age()==20
        assert s.zendure_power_observation_signed_w is None


def test_partial_http_report_cannot_restore_ac_pair():
    c,s,cfg,_,_,_,_=setup(partial=True)
    s.mark_zendure_mqtt_disconnect()
    assert c.update_zendure_telemetry_from_local_api_snapshot(cfg)
    assert s.battery_soc==66 and s.last_zendure_power_update_epoch is None


def test_current_mqtt_direction_preserved_when_other_direction_missing():
    c,s,cfg,_,b,_,mono=setup()
    s.mark_zendure_mqtt_disconnect()
    b.on_message(None,None,SimpleNamespace(topic=b.topics()['output_home_power'],payload=b'0',retain=False))
    newer=s._power_received_monotonic['actual_zendure_discharge_power']
    assert c.update_zendure_telemetry_from_local_api_snapshot(cfg)
    assert s._power_received_monotonic['actual_zendure_discharge_power']==newer
    assert s._power_received_monotonic['actual_zendure_grid_input_power']==mono
    assert s._selected_power_owners['actual_zendure_discharge_power']=='MQTT'


@pytest.mark.parametrize('kind',['generation','device_roundtrip','identity_rejection'])
def test_revoked_cache_cannot_reappear(kind):
    c,s,cfg,_,_,_,_=setup()
    s.mark_zendure_mqtt_disconnect()
    if kind=='generation':
        c.zendure_api_worker.update_config(dict(cfg,ZENDURE_LOCAL_IP='192.0.2.99'))
    elif kind=='device_roundtrip':
        s.bind_command_readback_context('HEADUNIT-2')
        s.bind_command_readback_context('HEADUNIT-1')
    else:
        s.bind_command_readback_context('HEADUNIT-1',c.zendure_api_worker.config_generation,reject_http=True)
    c.update_zendure_telemetry_from_local_api_snapshot(cfg)
    assert s.battery_soc is None and s.last_zendure_power_update_epoch is None


def test_new_failed_attempt_can_reselect_existing_success_without_replay():
    c,s,cfg,events,_,_,_=setup()
    s.mark_zendure_mqtt_disconnect()
    c.zendure_api_worker._publish(latest_attempt_ok=False,last_attempt_monotonic=time.monotonic(),
        last_attempt_wall_epoch=time.time(),latest_error_code='TIMEOUT')
    assert c.update_zendure_telemetry_from_local_api_snapshot(cfg)
    assert s.battery_soc==66
    assert [e['event_type'] for e in events.events].count('local_api_snapshot_applied')==1


def test_http_priority_remains_selected_after_live_mqtt_update():
    c,s,cfg,_,b,_,_=setup(fallback=False)
    b.on_message(None,None,SimpleNamespace(topic=b.topics()['battery_soc'],payload=b'71',retain=False))
    assert s.battery_soc==66  # no transient displacement before the next cycle
    assert s.mqtt_battery_soc==71  # raw independent observation is retained
    assert not c.update_zendure_telemetry_from_local_api_snapshot(cfg)
    assert s.battery_soc==66
