# SPDX-License-Identifier: AGPL-3.0-or-later
"""F07: bounded independent pack metric observations (non-temperature)."""
from unittest.mock import patch
import pytest
from tests.test_v18_3_wp2_http_identity import make_snapshot
from tests.test_v18_3_wp2_pack_inventory import send, publish_report
from tests.test_v18_3_wp2_mqtt_live_admission import bridge_for
from tests.test_v12_11_2_rc18_async_local_api import payload


def setup(fallback=False):
    c,s,cfg,events=make_snapshot('HEADUNIT-1')
    cfg['ZENDURE_LOCAL_API_TELEMETRY_FALLBACK_ONLY']=fallback
    b,_,_=bridge_for(s,cfg)
    assert c.update_zendure_telemetry_from_local_api_snapshot(cfg)
    return c,s,cfg,b


def metric(s, prop, pack='PACK-1'):
    return s.zendure_pack_property_observations()[pack]['properties'][prop]


def test_http_priority_keeps_raw_mqtt_pack_values_and_original_receipt():
    c,s,cfg,b=setup()
    before=metric(s,'power_w')['selected']['received_monotonic']
    send(b,'PACK-1','power','-321');send(b,'PACK-1','socLevel','70');send(b,'PACK-1','state','ready')
    entry=s.zendure_battery_details['PACK-1']
    assert (entry['power_w'],entry['soc_percent'],entry['state'])==(434,65,'ready')
    assert metric(s,'power_w')['selected']['received_monotonic']==before
    assert metric(s,'power_w')['observations']['MQTT']['value']==-321
    assert metric(s,'soc_percent')['observations']['MQTT']['value']==70
    assert metric(s,'state')['selected']['source']=='MQTT'  # no HTTP state supplied
    snap=s.snapshot()['zendure_pack_property_observations']['PACK-1']
    assert snap['membership']=='HTTP_BOUND' and snap['properties']['power_w']['selected']['source']=='Lokale API'


def test_fallback_priority_independently_selects_only_current_mqtt_property():
    c,s,cfg,b=setup(True)
    send(b,'PACK-1','power','-321')
    assert metric(s,'power_w')['selected']['source']=='MQTT'
    assert metric(s,'soc_percent')['selected']['source']=='Lokale API'
    stamp=metric(s,'power_w')['selected']['received_monotonic']
    cfg['ZENDURE_LOCAL_API_TELEMETRY_FALLBACK_ONLY']=False
    assert c.update_zendure_telemetry_from_local_api_snapshot(cfg)
    assert metric(s,'power_w')['selected']['source']=='Lokale API'
    cfg['ZENDURE_LOCAL_API_TELEMETRY_FALLBACK_ONLY']=True
    assert c.update_zendure_telemetry_from_local_api_snapshot(cfg)
    assert metric(s,'power_w')['selected']['received_monotonic']==stamp


def test_explicit_invalid_http_revokes_own_selected_pack_value_without_renewing_mqtt():
    c,s,cfg,b=setup()
    send(b,'PACK-1','power','-321');send(b,'PACK-1','socLevel','70')
    raw=metric(s,'power_w')['observations']['MQTT']
    report=payload();report['packData'][0]['power']='bad';report['packData'][0]['socLevel']=101
    publish_report(c,report,2);assert c.update_zendure_telemetry_from_local_api_snapshot(cfg)
    assert metric(s,'power_w')['selected']['value']==-321
    assert metric(s,'power_w')['selected']['received_monotonic']==raw['received_monotonic']
    assert metric(s,'soc_percent')['selected']['value']==70
    assert not metric(s,'power_w')['observations']['Lokale API']['valid_value']
    assert not metric(s,'soc_percent')['observations']['Lokale API']['valid_value']


def test_omitted_http_property_preserves_prior_observation_but_null_revokes():
    c,s,cfg,b=setup()
    stamp=metric(s,'power_w')['selected']['received_monotonic']
    report=payload();report['packData'][0].pop('power')
    publish_report(c,report,2);assert c.update_zendure_telemetry_from_local_api_snapshot(cfg)
    assert metric(s,'power_w')['selected']['received_monotonic']==stamp
    report['packData'][0]['power']=None
    publish_report(c,report,3);assert c.update_zendure_telemetry_from_local_api_snapshot(cfg)
    assert metric(s,'power_w')['selected']['value'] is None
    assert metric(s,'power_w')['observations']['Lokale API']['valid_value'] is False


def test_invalid_unselected_mqtt_watermark_fences_older_observation():
    c,s,cfg,b=setup()
    send(b,'PACK-1','socLevel','bad')
    raw=s._pack_metric_raw['PACK-1']['MQTT','soc_percent']
    s.update_zendure_battery_metrics('MQTT',[{'pack_sn':'PACK-1','soc_percent':70}],raw[2],
        received_monotonic=raw[1]-0.01,cfg=cfg,generation=raw[3][-1])
    assert s._pack_metric_raw['PACK-1']['MQTT','soc_percent']==raw
    assert metric(s,'soc_percent')['selected']['source']=='Lokale API'


def test_expiry_selects_mqtt_at_original_age_and_never_extends_temperature_window():
    c,s,cfg,b=setup();stamp=metric(s,'power_w')['selected']['received_monotonic']
    with patch('time.monotonic',return_value=stamp+20):
        send(b,'PACK-1','power','321')
    with patch('time.monotonic',return_value=stamp+31):
        assert c.update_zendure_telemetry_from_local_api_snapshot(cfg)
        assert metric(s,'power_w')['selected']['source']=='MQTT'
        selected=metric(s,'power_w')['selected']
        assert selected['received_monotonic']==stamp+20
        # Non-integral host monotonic base can introduce one float ULP in
        # (stamp+31)-(stamp+20); retain exact receipt and narrow age tolerance.
        assert selected['age_s']==pytest.approx(11,rel=0,abs=1e-9)
        assert metric(s,'soc_percent')['selected']['value'] is None
        assert s.current_battery_temperature_c is not None  # unchanged 120s policy
    with patch('time.monotonic',return_value=stamp+120.001):
        snap=s.snapshot()
        assert snap['current_battery_temperature_c'] is None
        assert metric(s,'power_w')['selected']['value'] is None


def test_complete_inventory_removal_purges_raw_pack_observations():
    c,s,cfg,b=setup();send(b,'PACK-1','power','321')
    report=payload();report['packData']=[]
    publish_report(c,report,2);assert c.update_zendure_telemetry_from_local_api_snapshot(cfg)
    assert 'PACK-1' not in s._pack_metric_raw
    send(b,'PACK-1','power','777')
    assert 'PACK-1' not in s._pack_metric_raw


def test_disconnect_reselects_http_and_clears_mqtt_watermark():
    c,s,cfg,b=setup(True);stamp=metric(s,'power_w')['observations']['Lokale API']['received_monotonic']
    send(b,'PACK-1','power','321');assert metric(s,'power_w')['selected']['source']=='MQTT'
    s.mark_zendure_mqtt_disconnect()
    assert metric(s,'power_w')['selected']['source']=='Lokale API'
    assert metric(s,'power_w')['selected']['received_monotonic']==stamp
    assert metric(s,'power_w')['observations']['MQTT'] is None


def test_unbound_pack_observations_never_attest_membership_and_remain_bounded():
    b,s,cfg=bridge_for()
    for i in range(20):send(b,f'SYNTH-{i}','power','321')
    assert len(s._pack_metric_raw)==8
    assert all(p['membership']=='UNBOUND' for p in s.zendure_pack_property_observations().values())
