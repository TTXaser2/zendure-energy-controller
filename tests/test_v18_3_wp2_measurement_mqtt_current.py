# SPDX-License-Identifier: AGPL-3.0-or-later
"""C33: capture-time MQTT group diagnostics must not preserve expired OK."""
import json
from unittest.mock import patch
import pytest
from measurement_v4 import build_v4_row, build_extended_values
from tests.test_v18_3_wp2_mqtt_stable_recovery import ready,full,snapshot,send,cfg
from tests.test_measurement_v4_writer import base_row


def capture(s,t):
    with patch('time.monotonic',return_value=t),patch('time.monotonic_ns',return_value=int(t*1e9)),patch('time.time',return_value=1000+t):
        s.record_graph_point(10)
    raw=s.graph_history[-1]
    v=build_v4_row(cfg(),raw)
    return raw,v,json.loads(build_extended_values(raw,v)['zendure_mqtt_group_status_json'])

@pytest.mark.parametrize('partial',[False,True])
def test_expired_without_controller_tick_is_not_persisted_as_ok(partial):
    s=ready();full(s,1);snapshot(s,1)
    if partial:send(s,50,'electricLevel',51,'soc')
    raw,v,ext=capture(s,92)
    assert raw['zendure_mqtt_overall_status']=='ZENDURE_MQTT_OK'
    assert v['zendure_mqtt_status']==('ZENDURE_MQTT_PARTIAL_STALE' if partial else 'ZENDURE_MQTT_STALE')
    assert v['zendure_mqtt_live_confirmed']=='0' and v['zendure_mqtt_critical_data_age_s']==91
    assert v['zendure_mqtt_stale_group_count']==(1 if partial else 2)
    assert ext['overall_status']==v['zendure_mqtt_status'] and ext['live_confirmed'] is False
    assert {g['group_id']:g['status'] for g in ext['groups']}['ZENDURE_SOC']==('OK' if partial else 'STALE')


def test_fresh_boundary_and_previous_controller_cause_are_distinct():
    s=ready();full(s,1);snapshot(s,1)
    _,v,_=capture(s,91);assert v['zendure_mqtt_status']=='ZENDURE_MQTT_OK' and v['zendure_mqtt_critical_data_age_s']==90
    raw,_,_=capture(s,92); raw=dict(raw,mode='SAFE_STATE',control_missing_required_sources='')
    v=build_v4_row(cfg(),raw);assert v['zendure_mqtt_status']=='ZENDURE_MQTT_STALE'
    assert v['safe_state_reason']=='UNKNOWN'  # cached OK was not the decision cause


def test_legacy_row_preserves_existing_contract():
    raw=base_row();raw.update(zendure_mqtt_overall_status='ZENDURE_MQTT_OK',zendure_mqtt_live_confirmed=True,zendure_mqtt_critical_data_age_s=4)
    assert 'zendure_mqtt_recovery' not in raw
    v=build_v4_row({},raw);assert v['zendure_mqtt_status']=='ZENDURE_MQTT_OK' and v['zendure_mqtt_live_confirmed']=='1' and v['zendure_mqtt_critical_data_age_s']==4
