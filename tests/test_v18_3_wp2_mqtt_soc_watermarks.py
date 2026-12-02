# SPDX-License-Identifier: AGPL-3.0-or-later
"""F07/F04: invalid SOC is a raw observation, never a fresh usable value."""
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from tests.test_v18_3_wp2_mqtt_live_admission import bridge_for
from tests.test_v18_3_wp2_soc_source_selection import admitted


def deliver(b, value, mono, wall, retained=False):
    with patch('time.monotonic', return_value=mono), patch('time.time', return_value=wall):
        b.on_message(None, None, SimpleNamespace(topic=b.topics()['battery_soc'],
            payload=str(value).encode(), retain=retained))


def raw(s, mono):
    return s.zendure_soc_property_observations(mono)['mqtt']


@pytest.mark.parametrize('invalid', ['bad', '101', 'nan'])
def test_equal_older_and_retained_cannot_undo_invalid_live_soc(invalid):
    b,s,cfg=bridge_for()
    deliver(b, 45, 100, 1000)
    deliver(b, invalid, 101, 1001)
    assert s.battery_soc is None and s.mqtt_battery_soc is None
    before=raw(s, 101)
    assert before['age_s']==0 and before['received_epoch']==1001
    assert before['generation'] is not None and not before['valid_value'] and not before['current']
    for receipt, retained in [(100.9,False),(101,False),(102,True)]:
        deliver(b, 75, receipt, 99999, retained)
        assert s.battery_soc is None
        assert raw(s, 103)==dict(before,age_s=2)
        topic=s.zendure_mqtt_topics[b.topics()['battery_soc']]
        assert not topic['last_live_payload_valid']
        assert topic['last_live_received_at']==1001
    deliver(b, 75, 104, 1004)
    assert s.battery_soc==75 and raw(s,104)['current']
    assert s.last_soc_update_epoch==1004


def test_new_same_value_is_independent_but_equal_receipt_is_not():
    b,s,cfg=bridge_for()
    deliver(b, 45, 100, 1000)
    deliver(b, 55, 100, 2000)
    assert s.battery_soc==45 and s.last_soc_update_epoch==1000
    deliver(b, 45, 101, 900)
    assert s.battery_soc==45 and s.last_soc_update_epoch==900
    assert s._soc_received_monotonic==101
    assert raw(s,101)['received_epoch']==900


def test_direct_admitted_observation_watermark_and_future_receipt_guard():
    b,s,cfg=bridge_for()
    deliver(b,'bad',100,1000)
    generation=raw(s,100)['generation']
    with patch('time.monotonic',return_value=101):
        for receipt in (99,100,102,float('nan')):
            assert not s.observe_mqtt_soc('50',cfg,update_epoch=1000,
                received_monotonic=receipt,generation=generation)
    assert s.battery_soc is None and raw(s,101)['received_epoch']==1000


def test_invalid_mqtt_fallback_preserves_http_receipt_and_raw_watermark():
    c,s,cfg,events,b=admitted(fallback=True)
    stamp,wall=s._soc_received_monotonic,s.last_soc_update_epoch
    deliver(b,70,stamp+1,wall+1)
    assert s.battery_soc==70
    deliver(b,'bad',stamp+2,wall+2)
    assert s.battery_soc==66 and s._soc_received_monotonic==stamp
    assert not raw(s,stamp+2)['current']
    deliver(b,71,stamp+2,wall+3)
    assert s.battery_soc==66 and s._soc_received_monotonic==stamp
    deliver(b,71,stamp+3,wall+3)
    assert s.battery_soc==71 and s._soc_received_monotonic==stamp+3


def test_http_priority_keeps_selected_receipt_but_invalid_mqtt_is_diagnosable():
    c,s,cfg,events,b=admitted()
    stamp,wall=s._soc_received_monotonic,s.last_soc_update_epoch
    deliver(b,70,stamp+1,wall+1)
    deliver(b,'bad',stamp+2,wall+2)
    assert s.battery_soc==66 and s._soc_received_monotonic==stamp
    assert raw(s,stamp+3)['age_s']==1 and not raw(s,stamp+3)['valid_value']
    assert not raw(s,stamp+3)['current']
    assert 'HEADUNIT-1' not in str(raw(s,stamp+3))


@pytest.mark.parametrize('key,value',[('MQTT_BROKER','synthetic-new-broker'),('DEVICE_ID','HEADUNIT-2')])
def test_observed_context_roundtrip_cannot_reselect_old_mqtt(key,value):
    b,s,cfg=bridge_for()
    deliver(b,60,100,1000)
    with patch('time.monotonic',return_value=101),patch('time.time',return_value=1001):
        s.reselect_zendure_soc(dict(cfg,**{key:value}))
        assert s.battery_soc is None and s._mqtt_soc_observation is None
        s.reselect_zendure_soc(cfg)
        assert s.battery_soc is None and not raw(s,101)['current']
    deliver(b,61,102,1002)
    assert s.battery_soc==61


def test_disconnect_reconnect_and_retained_only_clear_raw_watermark():
    b,s,cfg=bridge_for()
    with patch('time.monotonic',return_value=90),patch('time.time',return_value=990):
        b.on_connect(b.client,None,None,0)
    deliver(b,'bad',100,1000)
    old=raw(s,100)['generation']
    with patch('time.monotonic',return_value=101),patch('time.time',return_value=1001):
        b.on_disconnect(b.client,None)
    assert raw(s,101)['generation'] is None and s._mqtt_soc_observation is None
    with patch('time.monotonic',return_value=102),patch('time.time',return_value=1002):
        b.on_connect(b.client,None,None,0)
    deliver(b,60,103,1003,True)
    assert s.battery_soc is None and raw(s,103)['generation'] is None
    deliver(b,60,104,1004)
    assert s.battery_soc==60 and raw(s,104)['generation']!=old


def test_existing_fractional_soc_normalization_is_unchanged():
    b,s,cfg=bridge_for()
    deliver(b,'50.5',100,1000)
    assert s.battery_soc==50 and raw(s,100)['valid_value']
