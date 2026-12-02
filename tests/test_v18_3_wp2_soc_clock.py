# SPDX-License-Identifier: AGPL-3.0-or-later
"""SOC actual observation age across admission, control, status and Care."""
from types import SimpleNamespace
from unittest.mock import patch
import pytest
from controller_logic import ZendureController
from tests.test_v18_3_wp2_mqtt_live_admission import bridge_for
from tests.test_v18_3_wp2_http_identity import make_snapshot
from tests.test_battery_care_grid_observation import source
from battery_care_grid_observation import observe_grid_policy


def mqtt_soc(b, wall, mono, value=55):
    with patch('mqtt_bridge.time.time', return_value=wall), patch('mqtt_bridge.time.monotonic', return_value=mono):
        b.on_message(None, None, SimpleNamespace(topic=b.topics()['battery_soc'], payload=str(value).encode(), retain=False))


@pytest.mark.parametrize('jump', [-86400, 86400])
@pytest.mark.parametrize('age,valid', [(59.9,True), (60,True), (60.001,False)])
def test_mqtt_soc_control_status_and_graph(jump, age, valid):
    b,s,cfg=bridge_for(); cfg['SOC_STALE_TIMEOUT_SECONDS']=60
    wall=1700000000.; mono=1000.
    mqtt_soc(b, wall, mono)
    c=SimpleNamespace(state=s)
    with patch('state.time.time', return_value=wall+jump), patch('state.time.monotonic', return_value=mono+age), patch('state.time.monotonic_ns', return_value=round((mono+age)*1e9)):
        s.update_data_validity_model(cfg)
        assert ZendureController.soc_is_fresh(c,cfg) is valid
        assert ZendureController.mqtt_soc_is_fresh(c,cfg) is valid
        assert s.soc_valid is valid
        snap=s.snapshot(); ready=s.readiness_snapshot()
        assert snap['last_soc_update_age_seconds']==ready['last_soc_update_age_seconds']==int(age)
        assert snap['last_mqtt_soc_update_age_seconds']==int(age)
        assert snap['care_soc_fresh'] is valid
        s.record_graph_point(10)
        assert s.graph_history[-1]['soc_valid'] is valid
        assert s.graph_history[-1]['soc_age_s']==int(age)
    assert s.last_soc_update_epoch==wall


def test_expiry_without_new_message_or_control_cycle():
    b,s,cfg=bridge_for(); cfg['SOC_STALE_TIMEOUT_SECONDS']=5
    mqtt_soc(b,1700000000,1000)
    with patch('state.time.monotonic',return_value=1005.001):
        assert not s.snapshot()['soc_valid']
        assert not s.readiness_snapshot()['soc_valid']


@pytest.mark.parametrize('jump', [-86400, 86400])
def test_http_original_receipt_and_context_loss(jump):
    c,s,cfg,_=make_snapshot('HEADUNIT-1'); cfg['SOC_STALE_TIMEOUT_SECONDS']=10
    snap=c.zendure_api_worker.latest_snapshot(); mono=snap.last_success_monotonic; wall=snap.last_success_wall_epoch
    with patch('state.time.monotonic',return_value=mono+4), patch('state.time.time',return_value=wall+jump):
        assert c.update_zendure_telemetry_from_local_api_snapshot(cfg)
        assert s.last_soc_update_epoch==wall
        assert s.snapshot()['last_soc_update_age_seconds']==4
        assert s.snapshot()['last_local_api_update_age_seconds']==4
        assert c.soc_is_fresh(cfg)
    with patch('state.time.monotonic',return_value=mono+10.001), patch('state.time.time',return_value=wall+jump):
        assert not c.soc_is_fresh(cfg)
        assert not s.snapshot()['soc_valid']
    s.bind_command_readback_context(cfg['DEVICE_ID'],c.zendure_api_worker.config_generation,reject_http=True)
    assert s._soc_received_monotonic is None and s._api_soc_received_monotonic is None
    assert s.soc_observation_age() is None


def test_http_fallback_uses_actual_mqtt_age_not_wall_age():
    c,s,cfg,_=make_snapshot('HEADUNIT-1'); cfg.update(ZENDURE_LOCAL_API_TELEMETRY_FALLBACK_ONLY=True,SOC_STALE_TIMEOUT_SECONDS=5)
    snap=c.zendure_api_worker.latest_snapshot(); mono=snap.last_success_monotonic; wall=snap.last_success_wall_epoch
    b,_,_=bridge_for(s,cfg)
    mqtt_soc(b,wall+10000,mono-10,80)
    with patch('state.time.monotonic',return_value=mono+1), patch('state.time.time',return_value=wall):
        assert not c.mqtt_soc_is_fresh(cfg)
        assert c.update_zendure_telemetry_from_local_api_snapshot(cfg)
        assert s.battery_soc==66 and s.zendure_local_api_fallback_active


@pytest.mark.parametrize('offset', [1, float('nan'), float('inf')])
def test_invalid_http_receipt_cannot_admit_soc(offset):
    c,s,cfg,_=make_snapshot('HEADUNIT-1'); worker=c.zendure_api_worker
    mono=worker.latest_snapshot().last_success_monotonic
    worker._publish(last_success_monotonic=mono+offset)
    with patch('state.time.monotonic',return_value=mono):
        assert c.update_zendure_telemetry_from_local_api_snapshot(cfg)
        assert s.battery_soc==80 and s.local_api_soc is None
        assert s.zendure_local_api_snapshot_stale


@pytest.mark.parametrize('age,valid', [(90,True),(90.001,False),(-1,False)])
def test_care_observation_monotonic_age(age,valid):
    obs=observe_grid_policy(source(soc_epoch=999999.,now_epoch=1000.,soc_received_monotonic=100.,monotonic_s=100.+age))
    assert obs.soc_fresh is valid
    assert obs.soc_sample_id==('SOC:mono:' + float(100.).hex() if valid else None)
