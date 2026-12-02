# SPDX-License-Identifier: AGPL-3.0-or-later
"""F07: independent AC properties, source priority and original observation clocks."""
from contextlib import nullcontext
from unittest.mock import patch
import pytest
from tests.test_v18_3_wp2_http_reselection import setup
from tests.test_v18_3_wp2_pack_inventory import send, publish_report
from tests.test_v12_11_2_rc18_async_local_api import payload


def selected(s, prop):
    return s.zendure_ac_property_observations()[prop]['selected']


def test_http_priority_no_transient_mqtt_override_and_actual_diagnostic():
    c,s,cfg,events,b,wall,mono=setup(fallback=False)
    before=s.zendure_ac_property_observations()
    send(b,'HEADUNIT-1','gridInputPower','0');send(b,'HEADUNIT-1','outputHomePower','550')
    diag=s.snapshot()['zendure_ac_property_observations']
    for prop in ('gridInputPower','outputHomePower'):
        assert diag[prop]['selected']['source']=='Lokale API'
        assert diag[prop]['selected']['received_monotonic']==mono
        assert diag[prop]['observations']['MQTT']['received_monotonic']>mono
        assert diag[prop]['observations']['Lokale API']==before[prop]['observations']['Lokale API'] | {'age_s':diag[prop]['observations']['Lokale API']['age_s']}
    assert s.actual_zendure_system_signed_power==444
    assert not c.update_zendure_telemetry_from_local_api_snapshot(cfg)


@pytest.mark.parametrize('base_mono',[None,4066.123456789,4066.0000000000005])
def test_expired_http_selects_independent_mqtt_without_replay(base_mono):
    with (nullcontext() if base_mono is None else patch('time.monotonic',return_value=base_mono+2)):
        c,s,cfg,events,b,wall,mono=setup(fallback=False)
    with patch('time.monotonic',return_value=mono+20),patch('time.time',return_value=wall+86400):
        send(b,'HEADUNIT-1','gridInputPower','0');send(b,'HEADUNIT-1','outputHomePower','320')
        assert s.actual_zendure_system_signed_power==444
    with patch('time.monotonic',return_value=mono+31),patch('time.time',return_value=wall-86400):
        assert c.update_zendure_telemetry_from_local_api_snapshot(cfg)
        assert s.actual_zendure_system_signed_power==-320
        assert s.selected_ac_power_age()==pytest.approx(11,abs=1e-9,rel=0)
        assert selected(s,'gridInputPower')['received_epoch']==wall+86400
        assert selected(s,'outputHomePower')['received_monotonic']==mono+20
        assert not c.update_zendure_telemetry_from_local_api_snapshot(cfg)
    assert sum(e['event_type']=='local_api_snapshot_applied' for e in events.events)==1


def test_invalid_mqtt_selects_original_http_without_replay():
    c,s,cfg,events,b,wall,mono=setup()
    send(b,'HEADUNIT-1','gridInputPower','bad')
    assert selected(s,'gridInputPower')['source']=='Lokale API'
    assert selected(s,'gridInputPower')['received_monotonic']==mono
    assert selected(s,'outputHomePower')['source']=='MQTT'
    assert s.zendure_ac_property_observations()['gridInputPower']['observations']['MQTT']['valid_value'] is False
    assert s.zendure_power_observation_direction=='CONFLICT'


def test_http_partial_report_retains_independent_omitted_field_without_refresh():
    c,s,cfg,events,b,wall,mono=setup(fallback=False)
    report=payload(66,999);report['properties'].pop('gridInputPower')
    publish_report(c,report,2);assert c.update_zendure_telemetry_from_local_api_snapshot(cfg)
    assert selected(s,'gridInputPower')['value_w']==444
    assert selected(s,'gridInputPower')['received_monotonic']==mono
    assert selected(s,'outputHomePower')['received_monotonic']>mono
    assert s.zendure_ac_property_observations()['gridInputPower']['observations']['Lokale API']['received_monotonic']==mono


def test_invalid_unselected_http_raw_cannot_be_promoted_after_mqtt_loss():
    c,s,cfg,events,b,wall,mono=setup()
    report=payload();report['properties']['gridInputPower']='bad'
    publish_report(c,report,2);assert c.update_zendure_telemetry_from_local_api_snapshot(cfg)
    assert selected(s,'gridInputPower')['source']=='MQTT'
    assert not s.zendure_ac_property_observations()['gridInputPower']['observations']['Lokale API']['valid_value']
    s.mark_zendure_mqtt_disconnect();c.update_zendure_telemetry_from_local_api_snapshot(cfg)
    assert s.selected_ac_power_age() is None
    assert s.zendure_power_observation_signed_w is None


def test_live_policy_change_reuses_raw_receipts_and_disconnect_clears_mqtt_records():
    c,s,cfg,events,b,wall,mono=setup(fallback=False)
    mqtt=s.zendure_ac_property_observations()['outputHomePower']['observations']['MQTT']['received_monotonic']
    cfg['ZENDURE_LOCAL_API_TELEMETRY_FALLBACK_ONLY']=True
    assert c.update_zendure_telemetry_from_local_api_snapshot(cfg)
    assert selected(s,'outputHomePower')['received_monotonic']==mqtt
    cfg['ZENDURE_LOCAL_API_TELEMETRY_FALLBACK_ONLY']=False
    assert c.update_zendure_telemetry_from_local_api_snapshot(cfg)
    assert selected(s,'outputHomePower')['received_monotonic']==mono
    s.mark_zendure_mqtt_disconnect()
    assert s.zendure_ac_property_observations()['outputHomePower']['observations']['MQTT'] is None


def test_older_raw_cannot_replace_invalid_watermark_even_when_other_source_selected():
    c,s,cfg,events,b,wall,mono=setup(fallback=False)
    send(b,'HEADUNIT-1','gridInputPower','bad')
    raw=s._ac_raw_observations['MQTT','gridInputPower']
    s.observe_zendure_ac('MQTT',{'gridInputPower':800},cfg,update_epoch=wall,
        received_monotonic=raw[1]-0.01,generation=raw[3][-1])
    assert s._ac_raw_observations['MQTT','gridInputPower']==raw
    assert selected(s,'gridInputPower')['source']=='Lokale API'


def test_http_context_change_discards_raw_and_uses_current_mqtt():
    c,s,cfg,events,b,wall,mono=setup(fallback=False)
    c.zendure_api_worker.update_config(dict(cfg,ZENDURE_LOCAL_IP='192.0.2.88'))
    assert c.update_zendure_telemetry_from_local_api_snapshot(cfg)
    assert selected(s,'outputHomePower')['source']=='MQTT'
    assert s.zendure_ac_property_observations()['outputHomePower']['observations']['Lokale API'] is None
    assert s.actual_zendure_system_signed_power==-320
