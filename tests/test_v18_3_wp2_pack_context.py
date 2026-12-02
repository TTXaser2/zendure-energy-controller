# SPDX-License-Identifier: AGPL-3.0-or-later
"""Selected pack metrics cannot survive the loss of their source context."""
import time
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from tests.test_v18_3_wp2_http_identity import make_snapshot
from tests.test_v18_3_wp2_mqtt_live_admission import bridge_for
from tests.test_v12_11_2_rc18_async_local_api import api_config, payload
from zendure_local_api import ZendureLocalApiConfigSnapshot, parse_local_api_report
from state import ControllerState


def test_http_generation_change_removes_pack_and_headunit_temperature():
    c,s,cfg,_ = make_snapshot('HEADUNIT-1')
    assert c.update_zendure_telemetry_from_local_api_snapshot(cfg)
    assert s.zendure_battery_details['PACK-1']['soc_percent'] == 65
    assert s.current_battery_temperature_c is not None
    peak = s.highest_battery_temperature_c
    c.zendure_api_worker.update_config(dict(cfg, ZENDURE_LOCAL_IP='192.0.2.99'))
    c.update_zendure_telemetry_from_local_api_snapshot(cfg)
    assert not s.zendure_battery_details
    assert not s.zendure_pack_temperatures
    assert s.current_battery_temperature_c is None
    assert s.highest_battery_temperature_c == peak


def test_http_reject_preserves_independent_mqtt_properties():
    c,s,cfg,_ = make_snapshot('HEADUNIT-1')
    assert c.update_zendure_telemetry_from_local_api_snapshot(cfg)
    b,_,_=bridge_for(s,cfg)
    for prop,value in [('power','123'),('state','live')]:
        b.on_message(None,None,SimpleNamespace(topic=f'Zendure/sensor/PACK-1/{prop}',payload=value.encode(),retain=False))
    assert s.zendure_battery_details['PACK-1']['power_w']==434  # preferred HTTP remains selected
    assert s.zendure_pack_property_observations()['PACK-1']['properties']['power_w']['observations']['MQTT']['value']==123
    s.bind_command_readback_context('HEADUNIT-1', c.zendure_api_worker.config_generation, reject_http=True)
    e = s.zendure_battery_details['PACK-1']
    assert (e['power_w'],e['power_source'],e['state'],e['state_source']) == (123,'MQTT','live','MQTT')
    assert e['soc_percent'] is None and e['temperature_c'] is None
    assert not e['temperature_sources']


@pytest.mark.parametrize('age,expected', [(20,30.0),(120,30.0),(121,None),(-1,None)])
def test_reconnect_temperature_fallback_only_if_fresh(age, expected):
    s=ControllerState(); now=1000
    # Independent wall and monotonic clock fixtures; original assertions unchanged.
    with patch('state.time.monotonic', return_value=now):
        s.update_zendure_battery_metrics('Lokale API',[{'pack_sn':'PACK-1','temperature_c':30,'soc_percent':60}],now-age, received_monotonic=now-age)
        s.update_zendure_battery_metrics('MQTT',[{'pack_sn':'PACK-1','temperature_c':40,'power_w':12,'state':'on'}],now-1, received_monotonic=now-1)
        s.mark_zendure_mqtt_connect(now)
    e=s.zendure_battery_details['PACK-1']
    assert e['soc_percent']==60 and e['soc_source']=='Lokale API'
    assert e['state'] is None and e['power_w'] is None
    assert e['temperature_c']==expected and s.current_battery_temperature_c==expected
    assert 'MQTT' not in e['temperature_sources']


def test_device_switch_discards_all_pack_records_no_aba_revival():
    s=ControllerState();s.bind_command_readback_context('HEADUNIT-1')
    s.update_zendure_battery_metrics('MQTT',[{'pack_sn':'PACK-1','temperature_c':40,'power_w':0}])
    s.update_zendure_battery_metrics('Lokale API',[{'pack_sn':'PACK-2','soc_percent':70}])
    s.bind_command_readback_context('HEADUNIT-2');s.bind_command_readback_context('HEADUNIT-1')
    assert s.zendure_battery_details == {} and s.zendure_pack_temperatures == []
    assert s.current_battery_temperature_c is None


@pytest.mark.parametrize('sn',[None,'',' ',' PACK-1 ',12,True,'HEADUNIT-1'])
def test_http_pack_parser_rejects_synthetic_or_colliding_identity(sn):
    cfg=ZendureLocalApiConfigSnapshot.from_config(api_config(ZENDURE_LOCAL_API_SOC_PRIORITY='pack_first'),1)
    report=payload(); report['packData']=[{'sn':sn,'socLevel':20,'maxTemp':3000}]
    parsed=parse_local_api_report(report,cfg)
    assert parsed.packs == () and parsed.pack_soc_level is None
    assert parsed.selected_api_soc==55
    assert 'pack_1_identity_missing_invalid_or_duplicate' in parsed.parse_warnings


def test_duplicate_pack_identity_does_not_supply_pack_soc():
    cfg=ZendureLocalApiConfigSnapshot.from_config(api_config(ZENDURE_LOCAL_API_SOC_PRIORITY='pack_first'),1)
    report=payload(); report['packData']=[{'sn':'PACK-1','socLevel':20},{'sn':'PACK-1','socLevel':80},{'sn':'PACK-2','socLevel':90}]
    parsed=parse_local_api_report(report,cfg)
    assert [p.pack_sn for p in parsed.packs]==['PACK-2']
    assert parsed.pack_soc_level is None and parsed.selected_api_soc==55


@pytest.mark.parametrize('topic',['Zendure/sensor//power','Zendure/sensor/EXTRA/PACK-1/power','Zendure/sensor/EXTRA/PACK-1/maxTemp','Zendure/sensor/EXTRA/PACK-1/socLevel','Zendure/sensor/EXTRA/PACK-1/state'])
def test_malformed_mqtt_pack_topic_is_not_admitted(topic):
    b,s,_=bridge_for()
    b.on_message(None,None,SimpleNamespace(topic=topic,payload=b'50',retain=False))
    assert not s.zendure_battery_details


def test_mqtt_only_pack_live_observation_and_disconnect():
    b,s,_=bridge_for(); now=time.time()
    for suffix,value in [('power','0'),('socLevel','55'),('maxTemp','3000'),('state','ready')]:
        b.on_message(None,None,SimpleNamespace(topic='Zendure/sensor/PACK-1/'+suffix,payload=value.encode(),retain=False))
    e=s.zendure_battery_details['PACK-1']
    assert e['power_w']==0 and e['soc_percent']==55 and e['state']=='ready'
    assert e['temperature_source']=='MQTT' and e['soc_source']=='MQTT'
    s.mark_zendure_mqtt_disconnect(now+1)
    assert not s.zendure_battery_details and s.current_battery_temperature_c is None
