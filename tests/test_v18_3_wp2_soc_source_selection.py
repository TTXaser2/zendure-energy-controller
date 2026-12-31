# SPDX-License-Identifier: AGPL-3.0-or-later
"""P2-F07: SOC source choice preserves independent admitted observations."""
from unittest.mock import patch

from tests.test_v18_3_wp2_http_identity import make_snapshot
from tests.test_v18_3_wp2_mqtt_live_admission import bridge_for
from tests.test_v18_3_wp2_pack_inventory import publish_report, send
from tests.test_v12_11_2_rc18_async_local_api import payload


def admitted(fallback=False):
    c,s,cfg,events=make_snapshot('HEADUNIT-1')
    cfg['ZENDURE_LOCAL_API_TELEMETRY_FALLBACK_ONLY']=fallback
    b,_,_=bridge_for(s,cfg)
    assert c.update_zendure_telemetry_from_local_api_snapshot(cfg)
    return c,s,cfg,events,b


def test_http_priority_keeps_original_selected_observation_during_mqtt_callbacks():
    c,s,cfg,events,b=admitted()
    before=(s.battery_soc,s.last_soc_update_epoch,s._soc_received_monotonic)
    send(b,'HEADUNIT-1','electricLevel','71');send(b,'HEADUNIT-1','electricLevel','72')
    assert s.mqtt_battery_soc==72 and s._mqtt_soc_received_monotonic is not None
    assert (s.battery_soc,s.last_soc_update_epoch,s._soc_received_monotonic)==before
    assert s._selected_soc_owner=='Lokale API'
    count=len(events.events)
    assert not c.update_zendure_telemetry_from_local_api_snapshot(cfg)
    assert len(events.events)==count


def test_expired_http_report_reselects_original_current_mqtt_without_new_callback():
    # Keep both integer deltas exactly representable even near a float exponent change.
    with patch('time.monotonic',return_value=1024.0):
        c,s,cfg,events,b=admitted()
    stamp=s._api_soc_received_monotonic;wall=s.last_local_api_update_epoch
    with patch('time.monotonic',return_value=stamp+20),patch('time.time',return_value=wall+86400):
        send(b,'HEADUNIT-1','electricLevel','70')
        assert s.battery_soc==66
    original=(s.last_mqtt_soc_update_epoch,s._mqtt_soc_received_monotonic)
    with patch('time.monotonic',return_value=stamp+31),patch('time.time',return_value=wall-86400):
        assert c.update_zendure_telemetry_from_local_api_snapshot(cfg)
        assert s.battery_soc==70 and s._selected_soc_owner=='MQTT'
        assert s.soc_observation_age()==11
        assert not c.update_zendure_telemetry_from_local_api_snapshot(cfg)
    assert (s.last_soc_update_epoch,s._soc_received_monotonic)==original
    assert sum(e['event_type']=='zendure_soc_source_reselected' for e in events.events)==1


def test_invalid_mqtt_soc_reselects_current_http_without_replaying_report():
    c,s,cfg,events,b=admitted(fallback=True)
    original=(s.last_local_api_update_epoch,s._api_soc_received_monotonic)
    send(b,'HEADUNIT-1','electricLevel','71')
    assert s.battery_soc==71 and s._selected_soc_owner=='MQTT'
    send(b,'HEADUNIT-1','electricLevel','100.1')
    assert s.battery_soc==66 and s._selected_soc_owner=='Lokale API'
    assert s.mqtt_battery_soc is None and s.zendure_local_api_fallback_active
    assert (s.last_soc_update_epoch,s._soc_received_monotonic)==original
    assert sum(e['event_type']=='local_api_snapshot_applied' for e in events.events)==1


def test_http_context_loss_reselects_current_mqtt_no_new_measurement():
    c,s,cfg,events,b=admitted()
    send(b,'HEADUNIT-1','electricLevel','75')
    original=(s.last_mqtt_soc_update_epoch,s._mqtt_soc_received_monotonic)
    c.zendure_api_worker.update_config(dict(cfg,ZENDURE_LOCAL_IP='192.0.2.88'))
    assert c.update_zendure_telemetry_from_local_api_snapshot(cfg)
    assert s.battery_soc==75 and s._selected_soc_owner=='MQTT'
    assert s.local_api_soc is None and s._api_soc_context is None
    assert (s.last_soc_update_epoch,s._soc_received_monotonic)==original


def test_callback_does_not_use_http_cache_for_different_endpoint():
    c,s,cfg,events,b=admitted()
    cfg['ZENDURE_LOCAL_IP']='192.0.2.88'
    send(b,'HEADUNIT-1','electricLevel','73')
    assert s.battery_soc==73 and s._selected_soc_owner=='MQTT'


def test_live_priority_change_uses_current_raw_values_not_new_receipts():
    c,s,cfg,events,b=admitted()
    send(b,'HEADUNIT-1','electricLevel','72')
    mqtt_receipt=s._mqtt_soc_received_monotonic;api_receipt=s._api_soc_received_monotonic
    cfg['ZENDURE_LOCAL_API_TELEMETRY_FALLBACK_ONLY']=True
    assert c.update_zendure_telemetry_from_local_api_snapshot(cfg)
    assert s.battery_soc==72 and s._soc_received_monotonic==mqtt_receipt
    cfg['ZENDURE_LOCAL_API_TELEMETRY_FALLBACK_ONLY']=False
    assert c.update_zendure_telemetry_from_local_api_snapshot(cfg)
    assert s.battery_soc==66 and s._soc_received_monotonic==api_receipt


def test_new_report_already_beyond_soc_timeout_not_selected():
    c,s,cfg,_=make_snapshot('HEADUNIT-1');cfg['SOC_STALE_TIMEOUT_SECONDS']=5
    stamp=c.zendure_api_worker.latest_snapshot().last_success_monotonic
    before=s.battery_soc
    with patch('time.monotonic',return_value=stamp+6):
        assert c.update_zendure_telemetry_from_local_api_snapshot(cfg)
    assert s.local_api_soc==66 and s.battery_soc==before
    assert s._selected_soc_owner!='Lokale API'


def test_missing_http_soc_does_not_make_previous_selected_soc_younger():
    c,s,cfg,events,b=admitted()
    before=s._soc_received_monotonic
    report=payload();report['properties'].pop('electricLevel');report['packData'][0].pop('socLevel')
    publish_report(c,report,2)
    assert c.update_zendure_telemetry_from_local_api_snapshot(cfg)
    assert s._soc_received_monotonic==before and s.local_api_soc is None


def test_both_sources_expired_do_not_reselect_older_mqtt():
    c,s,cfg,events,b=admitted();cfg['SOC_STALE_TIMEOUT_SECONDS']=5
    send(b,'HEADUNIT-1','electricLevel','71')
    before=s._soc_received_monotonic;stamp=s._mqtt_soc_received_monotonic
    with patch('time.monotonic',return_value=stamp+6):
        c.update_zendure_telemetry_from_local_api_snapshot(cfg)
        assert s._soc_received_monotonic==before and s._selected_soc_owner=='Lokale API'
        assert not c.soc_is_fresh(cfg)
