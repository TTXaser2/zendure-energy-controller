# SPDX-License-Identifier: AGPL-3.0-or-later
"""CP81: actual AC observation age is independent of wall-clock corrections."""
from types import SimpleNamespace
from unittest.mock import patch
import pytest
from tests.test_v18_3_wp2_mqtt_live_admission import bridge_for
from tests.test_v18_3_wp2_http_identity import make_snapshot
from controller_logic import ZendureController

WALL = 1700000000.
MONO = 1000.

def send(b, key, value, wall=WALL, mono=MONO):
    with patch('mqtt_bridge.time.time',return_value=wall), patch('mqtt_bridge.time.monotonic',return_value=mono):
        b.on_message(None,None,SimpleNamespace(topic=b.topics()[key],payload=str(value).encode(),retain=False))

@pytest.mark.parametrize('jump', [-86400, 86400])
@pytest.mark.parametrize('age,valid', [(15, True),(15.001, False)])
def test_independent_ac_observation_clock(jump, age, valid):
    b,s,cfg=bridge_for(); cfg['ZENDURE_POWER_STALE_TIMEOUT_SECONDS']=60
    send(b,'grid_input_power',0); send(b,'output_home_power',0,mono=MONO+1)
    with patch('state.time.monotonic',return_value=MONO+age), patch('state.time.time',return_value=WALL+jump):
        observation=ZendureController._command_power_observation(SimpleNamespace(state=s),WALL+jump,cfg)
        assert observation['valid'] is valid
        assert observation['direction']==('NEUTRAL' if valid else 'UNKNOWN')
        assert observation['signed']==(0 if valid else None)
        assert observation['source']=='independent_observation'
        assert s.snapshot()['zendure_power_observation_signed_w']==(0 if valid else None)

@pytest.mark.parametrize('age,valid', [(60,True),(60.001,False)])
def test_actual_ac_age_oldest_required_property_not_auxiliary(age,valid):
    b,s,cfg=bridge_for(); cfg['ZENDURE_POWER_STALE_TIMEOUT_SECONDS']=60
    send(b,'grid_input_power',321); send(b,'output_home_power',0,mono=MONO+1)
    send(b,'solar_input_power',400,wall=WALL+86400,mono=MONO+59)
    with patch('state.time.monotonic',return_value=MONO+age), patch('state.time.time',return_value=WALL-86400):
        s.update_data_validity_model(cfg)
        assert ZendureController.zendure_power_is_fresh(SimpleNamespace(state=s),cfg) is valid
        assert s.actual_zendure_power_valid is valid
        assert s.snapshot()['actual_zendure_power_valid'] is valid
        assert s.readiness_snapshot()['actual_zendure_power_valid'] is valid
        assert s.selected_ac_power_age()==pytest.approx(age)

def test_missing_direction_never_becomes_neutral_or_legacy_fallback():
    b,s,cfg=bridge_for(); send(b,'grid_input_power',0); send(b,'solar_input_power',500)
    with patch('state.time.monotonic',return_value=MONO+1),patch('state.time.time',return_value=WALL+1):
        s.update_data_validity_model(cfg)
        obs=ZendureController._command_power_observation(SimpleNamespace(state=s),WALL+1,cfg)
        assert not obs['valid'] and obs['signed'] is None and obs['direction']=='UNKNOWN'
        assert not s.actual_zendure_power_valid

def test_http_original_receipt_and_no_epoch_only_resurrection():
    c,s,cfg,_=make_snapshot('HEADUNIT-1'); snap=c.zendure_api_worker.latest_snapshot()
    m,w=snap.last_success_monotonic,snap.last_success_wall_epoch
    with patch('state.time.monotonic',return_value=m+4), patch('state.time.time',return_value=w-86400):
        assert c.update_zendure_telemetry_from_local_api_snapshot(cfg)
        assert s.selected_ac_power_age()==4
        assert s.power_observation_age()==4
        assert s.last_zendure_power_update_epoch==w
        s.bind_command_readback_context(cfg['DEVICE_ID'],c.zendure_api_worker.config_generation,reject_http=True)
        assert s.selected_ac_power_age() is None
        s.update_zendure_headunit_power('Lokale API',grid_input=0,output_home=0,update_epoch=w)
        assert not c._command_power_observation(w,cfg)['valid']

def test_old_same_source_observation_does_not_replace_newer():
    b,s,cfg=bridge_for(); send(b,'grid_input_power',300,mono=MONO+1);send(b,'output_home_power',0,mono=MONO+1)
    with patch('state.time.monotonic',return_value=MONO+2):
        s.update_zendure_headunit_power('MQTT',grid_input=0,update_epoch=WALL+1000,received_monotonic=MONO)
        assert s.actual_zendure_grid_input_power==300
        assert s.power_observation_age()==1

@pytest.mark.parametrize('bad', [float('nan'),float('inf'),MONO+1])
def test_invalid_live_receipt_not_admitted(bad):
    b,s,_=bridge_for()
    with patch('state.time.monotonic',return_value=MONO):
        s.update_zendure_headunit_power('MQTT',grid_input=0,output_home=0,received_monotonic=bad)
        assert s.selected_ac_power_age() is None
        assert s.last_zendure_power_update_epoch is None
