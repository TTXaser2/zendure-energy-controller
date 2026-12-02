# SPDX-License-Identifier: AGPL-3.0-or-later
"""C31: actual producer receipt/identity and bounded group evidence in V4."""
import json
from unittest.mock import patch

from measurement_v4 import build_v4_row, build_extended_values
from tests.test_measurement_v4_writer import base_row
from tests.test_v18_3_wp2_pack_source_selection import setup, metric
from tests.test_v18_3_wp2_pack_inventory import send
from tests.test_v18_3_wp2_mqtt_live_admission import bridge_for, send as send_at


def project(s,cfg,mono):
    with patch('time.monotonic_ns',return_value=int(mono*1e9)), patch('time.monotonic',return_value=mono):
        s.record_graph_point(10)
    row=s.graph_history[-1]
    v4=build_v4_row(cfg,row)
    return v4, {k:json.loads(v) for k,v in build_extended_values(row,v4).items() if v}


def test_http_temperature_provenance_and_explicit_headunit_identity():
    _,s,cfg,b=setup()
    stamp=metric(s,'temperature_c')['selected']['received_monotonic']
    v,x=project(s,cfg,stamp+12)
    assert v['zendure_headunit_temp_source']==v['zendure_battery_temp_source']=='ZENDURE_HTTP'
    assert v['zendure_headunit_temp_valid']==v['zendure_battery_temp_valid']=='1'
    assert v['zendure_battery_temp_age_s']==12
    assert x['zendure_headunit_temperatures_json']['max_sensor_id']=='HEADUNIT-1'
    assert x['zendure_pack_temperatures_json']['packs'][0]['source']=='ZENDURE_HTTP'


def test_mixed_temperature_receipts_and_expiry():
    _,s,cfg,b=setup(); stamp=metric(s,'temperature_c')['selected']['received_monotonic']
    with patch('time.monotonic',return_value=stamp+20):
        send(b,'PACK-1','maxTemp','55')
    v,x=project(s,cfg,stamp+30)
    assert v['zendure_headunit_temp_age_s']==30
    assert v['zendure_battery_temp_age_s']==10
    assert v['zendure_headunit_temp_source']=='ZENDURE_HTTP'
    assert v['zendure_battery_temp_source']=='ZENDURE_MQTT'
    v,_=project(s,cfg,stamp+141)
    assert v['zendure_headunit_temp_valid']==v['zendure_battery_temp_valid']=='0'
    assert v['zendure_battery_temp_source']=='UNKNOWN'
    assert v['zendure_battery_temp_age_s']==''


def test_legacy_numeric_temperature_does_not_create_source_age_or_validity():
    row=base_row(); row['actual_zendure_power_age_s']=1
    v=build_v4_row({},row); x=build_extended_values(row,v)
    assert v['zendure_headunit_temp_c']==61.4
    assert v['zendure_headunit_temp_source']=='UNKNOWN'
    assert v['zendure_headunit_temp_valid']==v['zendure_headunit_temp_age_s']==''
    assert json.loads(x['zendure_pack_temperatures_json'])['valid'] is None


def groups(v,x):
    return {g['group_id']:g for g in x['zendure_mqtt_group_status_json']['groups']}


def test_absent_optional_groups_not_invented_from_critical_success():
    b,s,cfg=bridge_for(); s.mark_zendure_mqtt_connect(90,now_monotonic=90)
    for k,v in [('battery_soc',50),('grid_input_power',0),('output_home_power',0)]: send_at(b,k,v,at=100)
    s.update_zendure_mqtt_status(cfg,now_monotonic=101)
    v,x=project(s,cfg,101); g=groups(v,x)
    assert g['ZENDURE_SOC']['status']=='OK' and g['ZENDURE_SOC']['age_s']==1
    assert g['ZENDURE_HEADUNIT_POWER']['live_confirmed'] is True
    assert g['ZENDURE_PACK_DATA']['status']=='UNKNOWN'
    assert g['ZENDURE_PACK_DATA']['valid'] is None


def test_retained_only_critical_group_is_not_live_or_valid():
    b,s,cfg=bridge_for(); s.mark_zendure_mqtt_connect(90,now_monotonic=90)
    send_at(b,'battery_soc',50,retained=True,at=100)
    s.update_zendure_mqtt_status(cfg,now_monotonic=101)
    v,x=project(s,cfg,101); g=groups(v,x)
    assert g['ZENDURE_SOC']['status']=='RETAINED_ONLY'
    assert g['ZENDURE_SOC']['retained'] is True
    assert g['ZENDURE_SOC']['fresh'] is False
    assert g['ZENDURE_SOC']['live_confirmed'] is False
    assert g['ZENDURE_HEADUNIT_POWER']['status']=='MISSING'


def test_legacy_empty_masks_not_positive_group_evidence():
    row=base_row(); v=build_v4_row({},row)
    x={k:json.loads(v) for k,v in build_extended_values(row,v).items() if v}
    g=groups(v,x)
    assert all(e['status']=='UNKNOWN' and e['live_confirmed'] is None for e in g.values())
