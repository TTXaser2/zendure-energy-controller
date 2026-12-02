# SPDX-License-Identifier: AGPL-3.0-or-later
"""F07: independent battery/off-grid/solar power properties without AC authority."""
from contextlib import nullcontext
from unittest.mock import patch
from types import SimpleNamespace
import pytest
from tests.test_v18_3_wp2_http_reselection import setup
from tests.test_v18_3_wp2_pack_inventory import send, publish_report
from tests.test_v12_11_2_rc18_async_local_api import payload


def metric(s, prop):
    return s.zendure_aux_power_property_observations()[prop]


@pytest.mark.parametrize('prop,expected', [('packInputPower',434),('outputPackPower',0),
    ('gridOffPower',0),('solarInputPower',0)])
def test_aux_http_priority_cannot_be_overwritten_by_live_mqtt(prop,expected):
    c,s,cfg,events,b,wall,mono=setup(fallback=False)
    ac_stamp=s.selected_ac_power_age(now_monotonic=mono+3)
    send(b,'HEADUNIT-1',prop,'888')
    m=metric(s,prop)
    assert m['selected']['source']=='Lokale API' and m['selected']['value_w']==expected
    assert m['selected']['received_monotonic']==mono
    assert m['observations']['MQTT']['value_w']==888
    assert m['observations']['MQTT']['generation'] is not None
    assert s.selected_ac_power_age(now_monotonic=mono+3)==ac_stamp
    assert s.actual_zendure_system_signed_power==444
    assert set(s.zendure_ac_property_observations())=={'gridInputPower','outputHomePower'}


def test_individual_fallback_no_global_ac_preference_or_receipt_replay():
    c,s,cfg,events,b,wall,mono=setup(fallback=True)
    assert s.actual_zendure_system_signed_power==-320  # MQTT AC is current
    assert metric(s,'packInputPower')['selected']['source']=='Lokale API'  # no MQTT aux yet
    send(b,'HEADUNIT-1','packInputPower','777')
    mqtt=metric(s,'packInputPower')['selected']
    assert mqtt['source']=='MQTT' and mqtt['value_w']==777
    assert metric(s,'solarInputPower')['selected']['source']=='Lokale API'
    cfg['ZENDURE_LOCAL_API_TELEMETRY_FALLBACK_ONLY']=False
    assert c.update_zendure_telemetry_from_local_api_snapshot(cfg)
    assert metric(s,'packInputPower')['selected']['received_monotonic']==mono
    cfg['ZENDURE_LOCAL_API_TELEMETRY_FALLBACK_ONLY']=True
    assert c.update_zendure_telemetry_from_local_api_snapshot(cfg)
    assert metric(s,'packInputPower')['selected']['received_monotonic']==mqtt['received_monotonic']


def test_partial_report_preserves_observation_and_null_revokes_own_source():
    c,s,cfg,events,b,wall,mono=setup(fallback=False)
    send(b,'HEADUNIT-1','solarInputPower','432')
    mqtt=metric(s,'solarInputPower')['observations']['MQTT']
    report=payload();report['properties'].pop('solarInputPower')
    publish_report(c,report,2);assert c.update_zendure_telemetry_from_local_api_snapshot(cfg)
    assert metric(s,'solarInputPower')['selected']['received_monotonic']==mono
    report['properties']['solarInputPower']=None
    publish_report(c,report,3);assert c.update_zendure_telemetry_from_local_api_snapshot(cfg)
    m=metric(s,'solarInputPower');assert not m['observations']['Lokale API']['valid_value']
    assert m['selected']['source']=='MQTT' and m['selected']['received_monotonic']==mqtt['received_monotonic']
    assert s.actual_zendure_solar_input_power==432


def test_invalid_mqtt_and_older_or_equal_watermark_cannot_recreate_valid_value():
    c,s,cfg,events,b,wall,mono=setup(fallback=True)
    send(b,'HEADUNIT-1','gridOffPower','500');send(b,'HEADUNIT-1','gridOffPower','bad')
    invalid=s._aux_power_raw_observations['MQTT','gridOffPower']
    for dt in (-0.01,0):
        s.observe_zendure_aux_power('MQTT',{'gridOffPower':800},cfg,update_epoch=wall,
            received_monotonic=invalid[1]+dt,generation=invalid[3][-1])
        assert s._aux_power_raw_observations['MQTT','gridOffPower']==invalid
    assert metric(s,'gridOffPower')['selected']['source']=='Lokale API'
    b.on_message(None,None,SimpleNamespace(topic='Zendure/sensor/HEADUNIT-1/gridOffPower',payload=b'900',retain=True))
    assert s._aux_power_raw_observations['MQTT','gridOffPower']==invalid


@pytest.mark.parametrize('base_mono',[None,4066.123456789,4066.0000000000005])
def test_expired_http_falls_back_without_refreshing_ac_receipt(base_mono):
    with (nullcontext() if base_mono is None else patch('time.monotonic',return_value=base_mono+2)):
        c,s,cfg,events,b,wall,mono=setup(fallback=False)
    with patch('time.monotonic',return_value=mono+20):
        send(b,'HEADUNIT-1','outputPackPower','555')
    with patch('time.monotonic',return_value=mono+31):
        c.update_zendure_telemetry_from_local_api_snapshot(cfg)
        m=metric(s,'outputPackPower')
        assert m['selected']['source']=='MQTT' and m['selected']['age_s']==pytest.approx(11,abs=1e-9,rel=0)
        assert not m['observations']['Lokale API']['current']
        assert s.zendure_power_observation_signed_w is None
        assert s.power_observation_age() is None


def test_context_change_discards_independent_aux_and_never_promotes_rejected_http():
    c,s,cfg,events,b,wall,mono=setup(fallback=False)
    send(b,'HEADUNIT-1','packInputPower','654')
    c.zendure_api_worker.update_config(dict(cfg,ZENDURE_LOCAL_IP='192.0.2.88'))
    assert c.update_zendure_telemetry_from_local_api_snapshot(cfg)
    assert metric(s,'packInputPower')['observations']['Lokale API'] is None
    assert metric(s,'packInputPower')['selected']['value_w']==654
    s.mark_zendure_mqtt_disconnect()
    assert not s._aux_power_raw_observations


def test_auxiliary_power_cannot_restore_missing_ac_pair_or_prove_neutrality():
    c,s,cfg,events,b,wall,mono=setup(fallback=False,partial=True)
    s.mark_zendure_mqtt_disconnect()
    c.update_zendure_telemetry_from_local_api_snapshot(cfg)
    send(b,'HEADUNIT-1','outputPackPower','1000');send(b,'HEADUNIT-1','gridOffPower','1000')
    assert metric(s,'outputPackPower')['selected']['current']
    assert s.selected_ac_power_age() is None
    assert s.zendure_power_observation_signed_w is None
    assert s.power_observation_age() is None
    assert s.last_zendure_power_update_epoch is None
    assert s._headunit_context_requires_ac_pair
