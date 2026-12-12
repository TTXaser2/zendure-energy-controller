# SPDX-License-Identifier: AGPL-3.0-or-later
"""Field regression: selected HTTP telemetry is independent of MQTT receive loss."""
import time
from unittest.mock import patch

import pytest
from state import ControllerState
from status_page_v2 import render_status_page_v2
from tests.test_operation_priority import base_cfg
from tests.test_v12_11_2_rc19_status_diagnostics_stabilization import _METRICS
from web_ui import build_ready_payload, build_status_view_payload
from settings_help import DEPENDENCY_RULES


def view(*, updates=None, config=None, events=()):
    cfg = base_cfg(SECOND_BATTERY_INTEGRATION_ENABLED=False,
                   STATUS_PRIMARY_STORAGE_PRESENT=False,
                   ZENDURE_LOCAL_API_ENABLED=False,
                   ZENDURE_LOCAL_API_USE_FOR_TELEMETRY=True,
                   ZENDURE_LOCAL_API_TELEMETRY_FALLBACK_ONLY=False,
                   ZENDURE_LOCAL_IP='192.0.2.1', MIN_SOC_PERCENT=15, MAX_SOC_PERCENT=99)
    cfg.update(config or {})
    s = ControllerState().snapshot()
    s.update(current_mode='HOLD', grid_power_valid=True, raw_grid_power=1000,
             last_shelly_update_age_seconds=1, battery_soc=20, soc_valid=True,
             soc_fresh=True, last_soc_update_age_seconds=1,
             zendure_soc_source='Lokale API', zendure_ac_source='Lokale API',
             zendure_ac_live_admission_seen=True, actual_zendure_power_valid=True,
             actual_zendure_power_age_s=1, zendure_system_signed_power=0,
             last_cycle_completed_epoch=time.time(), last_cycle_total_ms=10,
             mqtt_connected=True, zendure_mqtt_live_confirmed=False,
             zendure_mqtt_overall_status='ZENDURE_MQTT_STALE',
             zendure_local_api_identity_status='MATCHED',
             zendure_local_api_snapshot_valid=True, zendure_local_api_snapshot_stale=False,
             mqtt_command_path_available=True, mqtt_command_path_fresh=True,
             mqtt_command_path_valid=True, zendure_command_state_complete=True,
             zendure_command_smart_mode=1, zendure_command_ac_mode='Input mode',
             zendure_command_input_limit_w=0, zendure_command_output_limit_w=0,
             command_desired_sequence_id=3, command_readback_matches_desired=True,
             command_lifecycle_state='IDLE', command_effect_state_category='COMMAND_NEUTRALIZATION_CONFIRMED',
             zendure_command_readback_evidence={'quality':'HTTP_COMPLETE','properties':{}},
             settings_runtime={'control_allowed':True})
    s.update(updates or {})
    with patch('web_ui.get_system_metrics', return_value=_METRICS), patch('web_ui.replay_service_available', return_value=True):
        p = build_status_view_payload(cfg,s,events=list(events))
    return cfg,s,p


def test_field_ready_http_is_green_while_mqtt_warns():
    cfg,s,p=view(events=[{'status':'open','severity':'warning','event_type':'zendure_telemetry','title':'Zendure-Telemetrie nicht aktuell'}]*3)
    assert build_ready_payload(cfg,s)['ready']
    assert p['zendure']['tone']=='ok' and p['zendure']['units'][0]['tone']=='ok'
    assert p['zendure']['source']=='HTTP-API · aktuell'
    assert p['mode']['tone']=='ok'
    assert p['diag']['diagnostic_summary']['chain']['mqtt']=='warn'
    assert p['system']['label']=='Warnung 4'
    assert len(p['system']['warnings'])==2
    assert '3 offene Gruppen' in p['system']['warnings'][1]
    assert p['zendure']['command_warning_title']=='MQTT-Live-Daten fehlen'
    assert 'MQTT bleibt der Kommandopfad' in p['zendure']['command_warning']
    html=render_status_page_v2(cfg,p,analysis_available=True,analysis_port=8090)
    assert '● HTTP-API' in html and '● MQTT-Telemetrie' in html


@pytest.mark.parametrize('updates',[{'command_lifecycle_state':'TELEMETRY_UNCERTAIN'},
    {'command_unresolved_write':True}, {'mqtt_command_path_valid':False},
    {'mqtt_connected':False}, {'settings_runtime':{'control_allowed':False}},
    {'command_readback_matches_desired':False}, {'current_mode':'SAFE_STATE'}])
def test_valid_http_does_not_hide_unavailable_control(updates):
    _,_,p=view(updates=updates)
    assert p['mode']['tone']!='ok'
    assert p['diag']['diagnostic_summary']['chain']['mqtt']!='ok'


def test_http_missing_config_and_stale_guidance():
    lost={'soc_valid':False,'actual_zendure_power_valid':False,
          'zendure_soc_source':'UNKNOWN','zendure_ac_source':'UNKNOWN'}
    _,_,p=view(updates=lost,config={'ZENDURE_LOCAL_API_USE_FOR_TELEMETRY':False})
    assert p['zendure']['tone']!='ok' and p['mode']['tone']!='ok'
    assert 'in Settings' in p['zendure']['command_warning'].replace('In Settings','in Settings')
    _,_,p=view(updates=lost)
    assert 'Geräte-IP und Erreichbarkeit prüfen' in p['zendure']['command_warning']


def test_telemetry_configuration_not_hidden_by_diagnostic_switch():
    for key in ('ZENDURE_LOCAL_IP','ZENDURE_LOCAL_API_USE_FOR_TELEMETRY','ZENDURE_LOCAL_API_TIMEOUT_SECONDS'):
        assert key not in DEPENDENCY_RULES
    for key in ('ZENDURE_LOCAL_API_TELEMETRY_FALLBACK_ONLY','ZENDURE_LOCAL_API_POLL_INTERVAL_SECONDS'):
        assert DEPENDENCY_RULES[key]=={'key':'ZENDURE_LOCAL_API_USE_FOR_TELEMETRY','equals':True}
