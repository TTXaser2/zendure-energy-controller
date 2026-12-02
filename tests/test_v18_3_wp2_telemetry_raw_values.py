# SPDX-License-Identifier: AGPL-3.0-or-later
"""P2-F01/F07: raw numeric validity shared by MQTT and HTTP."""
import json
import time
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from measurement import telemetry_int
from tests.test_v12_11_2_rc18_async_local_api import api_config, payload
from tests.test_v18_3_wp2_http_identity import make_snapshot
from tests.test_v18_3_wp2_mqtt_live_admission import bridge_for
from tests.test_v18_3_wp2_pack_inventory import publish_report, send
from zendure_local_api import ZendureLocalApiConfigSnapshot, parse_local_api_report, zendure_temp_to_celsius


@pytest.mark.parametrize('value',[True,False,None,{},[],float('inf'),float('nan'),'NaN','Infinity','bad',-0.1,100.1])
def test_soc_raw_validation_before_truncation(value):
    assert telemetry_int(value,minimum=0,maximum=100) is None
    cfg=ZendureLocalApiConfigSnapshot.from_config(api_config(),1)
    report=payload();report['properties']['electricLevel']=value;report['packData'][0]['socLevel']=value
    data=parse_local_api_report(report,cfg)
    assert data.electric_level is None and data.pack_soc_level is None and data.selected_api_soc is None
    assert data.packs[0].soc_percent is None
    assert set(data.invalid_telemetry_properties)=={'electricLevel','packSoc'}


@pytest.mark.parametrize('value', [0,100,'55.9',55.9,' 55 '])
def test_valid_measurement_keeps_legacy_integer_conversion(value):
    assert telemetry_int(value,minimum=0,maximum=100)==int(float(value))


@pytest.mark.parametrize('value',['-0.1','100.1','nan','inf','true','bad'])
def test_invalid_mqtt_soc_revokes_only_soc(value):
    b,s,cfg=bridge_for();send(b,'HEADUNIT-1','electricLevel','60')
    send(b,'HEADUNIT-1','gridInputPower','0');send(b,'HEADUNIT-1','outputHomePower','0')
    assert s.battery_soc==60
    send(b,'HEADUNIT-1','electricLevel',value)
    assert s.battery_soc is None and s.mqtt_battery_soc is None
    assert s.soc_observation_age() is None and not s.soc_valid
    assert s.selected_ac_power_age() is not None
    info=json.loads(s.zendure_mqtt_topics_json())['Zendure/sensor/HEADUNIT-1/electricLevel']
    assert not info['last_live_payload_valid']


@pytest.mark.parametrize('value',['-0.1','-1','inf','nan','false','bad'])
def test_invalid_ac_direction_does_not_attest_zero_or_renew_other_direction(value):
    b,s,cfg=bridge_for();send(b,'HEADUNIT-1','gridInputPower','0');send(b,'HEADUNIT-1','outputHomePower','0')
    before=s._power_received_monotonic['actual_zendure_discharge_power']
    assert s.zendure_power_observation_direction=='NEUTRAL'
    send(b,'HEADUNIT-1','gridInputPower',value)
    assert s.selected_ac_power_age() is None
    assert s.zendure_power_observation_direction=='UNKNOWN'
    assert s.zendure_power_observation_signed_w is None
    assert s._power_received_monotonic['actual_zendure_discharge_power']==before
    assert not s.zendure_mqtt_topics['Zendure/sensor/HEADUNIT-1/gridInputPower']['last_live_payload_valid']


def test_invalid_mqtt_does_not_revoke_independent_selected_http():
    c,s,cfg,_=make_snapshot('HEADUNIT-1'); assert c.update_zendure_telemetry_from_local_api_snapshot(cfg)
    b,_,_=bridge_for(s,cfg);before=(s._soc_received_monotonic,s._power_received_monotonic.copy())
    send(b,'HEADUNIT-1','electricLevel','-1');send(b,'HEADUNIT-1','gridInputPower','-1')
    assert s.battery_soc==66 and s.actual_zendure_grid_input_power==444
    assert (s._soc_received_monotonic,s._power_received_monotonic)==before


def test_retained_invalid_soc_and_power_do_not_revoke_live():
    b,s,cfg=bridge_for();send(b,'HEADUNIT-1','electricLevel','60');send(b,'HEADUNIT-1','gridInputPower','0');send(b,'HEADUNIT-1','outputHomePower','0')
    for prop in ('electricLevel','gridInputPower'):
        b.on_message(None,None,SimpleNamespace(topic=f'Zendure/sensor/HEADUNIT-1/{prop}',payload=b'-1',retain=True))
    assert s.battery_soc==60 and s.zendure_power_observation_direction=='NEUTRAL'


def test_explicit_invalid_http_values_revoke_only_http_properties():
    c,s,cfg,_=make_snapshot('HEADUNIT-1'); assert c.update_zendure_telemetry_from_local_api_snapshot(cfg)
    report=payload();report['properties']['electricLevel']=True;report['packData'][0]['socLevel']=100.1
    report['properties']['gridInputPower']=-0.1
    publish_report(c,report,2);assert c.update_zendure_telemetry_from_local_api_snapshot(cfg)
    assert s.battery_soc is None and s.local_api_soc is None
    assert s.selected_ac_power_age() is None and s.zendure_power_observation_direction=='UNKNOWN'
    assert s.actual_zendure_output_home_update_epoch is not None
    assert s.zendure_local_api_snapshot_valid  # report identity separate from validity of individual measurements


def test_missing_http_property_does_not_renew_or_revoke_existing_observation():
    c,s,cfg,_=make_snapshot('HEADUNIT-1');assert c.update_zendure_telemetry_from_local_api_snapshot(cfg)
    before=s._power_received_monotonic['actual_zendure_grid_input_power']
    report=payload();report['properties'].pop('gridInputPower')
    publish_report(c,report,2);assert c.update_zendure_telemetry_from_local_api_snapshot(cfg)
    assert s.actual_zendure_grid_input_power==444
    assert s._power_received_monotonic['actual_zendure_grid_input_power']==before


def test_invalid_http_does_not_revoke_independent_mqtt_values():
    c,s,cfg,_=make_snapshot('HEADUNIT-1');assert c.update_zendure_telemetry_from_local_api_snapshot(cfg)
    b,_,_=bridge_for(s,cfg);send(b,'HEADUNIT-1','electricLevel','70');send(b,'HEADUNIT-1','gridInputPower','10')
    report=payload();report['properties']['electricLevel']='bad';report['packData'][0]['socLevel']=-1;report['properties']['gridInputPower']='bad'
    publish_report(c,report,2);assert c.update_zendure_telemetry_from_local_api_snapshot(cfg)
    assert s.battery_soc==70 and s.actual_zendure_grid_input_power==10


def test_older_invalid_same_source_power_does_not_revoke_newer():
    b,s,cfg=bridge_for();send(b,'HEADUNIT-1','gridInputPower','30');send(b,'HEADUNIT-1','outputHomePower','0')
    prev=s._power_received_monotonic['actual_zendure_grid_input_power']
    s.update_zendure_headunit_power('MQTT',grid_input='-1',received_monotonic=prev-1)
    assert s.actual_zendure_grid_input_power==30 and s._power_received_monotonic['actual_zendure_grid_input_power']==prev


def test_pack_signed_power_preserved_and_invalid_soc_not_truncated_into_range():
    b,s,cfg=bridge_for();send(b,'PACK-1','power','-12.9');send(b,'PACK-1','socLevel','100.1')
    assert s.zendure_battery_details['PACK-1']['power_w']==-12
    assert s.zendure_battery_details['PACK-1']['soc_percent'] is None
    report=payload();report['packData'][0].update(power=-12.9,socLevel=-0.1)
    data=parse_local_api_report(report,ZendureLocalApiConfigSnapshot.from_config(api_config(),1))
    assert data.packs[0].power_w==-12 and data.packs[0].soc_percent is None
    assert zendure_temp_to_celsius(True) is None


def test_parser_soc_fallback_uses_independently_valid_source():
    report=payload();report['properties']['electricLevel']=False;report['packData'][0]['socLevel']=42
    cfg=ZendureLocalApiConfigSnapshot.from_config(api_config(),1)
    data=parse_local_api_report(report,cfg)
    assert data.selected_api_soc==42 and data.electric_level is None
    assert data.invalid_telemetry_properties==('electricLevel',)
