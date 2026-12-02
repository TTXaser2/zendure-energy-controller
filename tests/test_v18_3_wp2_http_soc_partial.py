# SPDX-License-Identifier: AGPL-3.0-or-later
"""F07: report receipt is not an independent SOC property receipt."""
from unittest.mock import patch
import pytest
from tests.test_v18_3_wp2_soc_source_selection import admitted
from tests.test_v18_3_wp2_http_identity import make_snapshot
from tests.test_v18_3_wp2_pack_inventory import publish_report, send
from tests.test_v12_11_2_rc18_async_local_api import payload
from tests.test_v18_3_wp2_mqtt_live_admission import bridge_for


def report_at(c, cfg, report, seq, mono, wall):
    with patch('time.monotonic', return_value=mono), patch('time.time', return_value=wall):
        publish_report(c, report, seq)
        assert c.update_zendure_telemetry_from_local_api_snapshot(cfg)


@pytest.mark.parametrize('receipt', [2047.9999999999998, 4096.0])
def test_partial_report_retains_older_preferred_electric_level_not_new_pack_soc(receipt):
    # CP103 reproduced the binary floating-point rounding boundary on both
    # CP102 and CP103. Preserve exact receipt assertions and all product limits.
    with patch('time.monotonic',return_value=receipt):
        c,s,cfg,_,b=admitted()
    mono,wall=s._soc_received_monotonic,s.last_soc_update_epoch
    report=payload(50); report['properties'].pop('electricLevel')
    report_at(c,cfg,report,2,mono+5,wall+5)
    assert s.local_api_soc==49  # latest report, NOT the selected independent observation
    assert s.battery_soc==66 and s._soc_received_monotonic==mono and s.last_soc_update_epoch==wall
    d=s.zendure_soc_property_observations(mono+5)
    assert d['http']['electricLevel']['age_s']==pytest.approx(5,rel=0,abs=1e-9) and d['http']['packSoc']['age_s']==0
    assert d['selected']['property']=='electricLevel'
    with patch('time.monotonic',return_value=mono+31), patch('time.time',return_value=wall+31):
        assert c.update_zendure_telemetry_from_local_api_snapshot(cfg)
        assert s.battery_soc==49 and s._soc_received_monotonic==mono+5
        assert s.zendure_soc_property_observations()['selected']['property']=='packSoc'


def test_omitted_report_soc_remains_available_after_mqtt_disconnect():
    c,s,cfg,_,b=admitted(fallback=True)
    mono,wall=s._soc_received_monotonic,s.last_soc_update_epoch
    with patch('time.monotonic',return_value=mono+1),patch('time.time',return_value=wall+1):
        send(b,'HEADUNIT-1','electricLevel','73')
    report=payload(); report['properties'].pop('electricLevel');report.pop('packData')
    report_at(c,cfg,report,2,mono+5,wall+5)
    assert s.local_api_soc is None and s.battery_soc==73
    with patch('time.monotonic',return_value=mono+6),patch('time.time',return_value=wall+6):
        s.mark_zendure_mqtt_disconnect()
        assert c.update_zendure_telemetry_from_local_api_snapshot(cfg)
    assert s.battery_soc==66 and s._soc_received_monotonic==mono and s.last_soc_update_epoch==wall


def test_explicit_invalid_replaces_only_own_property_and_retains_other_receipt():
    c,s,cfg,_,b=admitted()
    mono,wall=s._soc_received_monotonic,s.last_soc_update_epoch
    report=payload();report['properties']['electricLevel']=None;report.pop('packData')
    report_at(c,cfg,report,2,mono+5,wall+5)
    assert s.battery_soc==65 and s._soc_received_monotonic==mono
    d=s.zendure_soc_property_observations(mono+5)
    assert d['http']['electricLevel']['value'] is None and not d['http']['electricLevel']['current']
    assert d['selected']['property']=='packSoc'


@pytest.mark.parametrize('packs',[[], [{'sn':'PACK-2'}], [{'sn':'PACK-1'},{'sn':'PACK-1'}], None])
def test_new_or_invalid_explicit_first_pack_cannot_reuse_old_pack_soc(packs):
    c,s,cfg,_,b=admitted()
    mono,wall=s._soc_received_monotonic,s.last_soc_update_epoch
    report=payload();report['properties']['electricLevel']=None;report['packData']=packs
    report_at(c,cfg,report,2,mono+5,wall+5)
    assert s.battery_soc is None
    assert not s.zendure_soc_property_observations(mono+5)['http']['packSoc']['current']


def test_same_pack_missing_soc_retains_original_receipt():
    c,s,cfg,_,b=admitted(); mono,wall=s._soc_received_monotonic,s.last_soc_update_epoch
    report=payload();report['properties']['electricLevel']=None;report['packData'][0].pop('socLevel')
    report_at(c,cfg,report,2,mono+5,wall+5)
    assert s.battery_soc==65 and s._soc_received_monotonic==mono


def test_old_or_equal_property_receipt_cannot_reverse_explicit_invalidation():
    c,s,cfg,_,b=admitted();mono,wall=s._soc_received_monotonic,s.last_soc_update_epoch
    report=payload(); report['properties']['electricLevel']=None;report['packData']=[]
    report_at(c,cfg,report,2,mono+5,wall+5)
    data=c.zendure_api_worker.latest_snapshot().successful_data
    from zendure_local_api import parse_local_api_report
    valid=parse_local_api_report(payload(77),c.zendure_api_worker.current_config())
    with patch('time.monotonic',return_value=mono+6):
        for receipt in (mono+4,mono+5):
            s.observe_http_soc(valid,cfg,update_epoch=wall+4,received_monotonic=receipt,generation=c.zendure_api_worker.config_generation)
            assert not s.reselect_zendure_soc(cfg)
            assert s.battery_soc is None
    assert s.zendure_soc_property_observations(mono+6)['http']['electricLevel']['value'] is None


def test_observed_context_change_cannot_reuse_raw_soc_on_return():
    c,s,cfg,_,b=admitted()
    assert s._http_soc_observations
    s.reselect_zendure_soc(dict(cfg,ZENDURE_LOCAL_IP='192.0.2.99'))
    assert not s._http_soc_observations and s.battery_soc is None
    s.reselect_zendure_soc(cfg)
    assert s.battery_soc is None


def test_soc_consumer_source_does_not_follow_aux_power_label():
    c,s,cfg,_,b=admitted()
    s.zendure_telemetry_source='MQTT'
    snap=s.snapshot()
    assert snap['zendure_soc_source']=='Lokale API'
    assert s.readiness_snapshot()['zendure_soc_source']=='Lokale API'
    from web_ui import current_signals_payload, build_ready_payload
    signals=current_signals_payload(snap)
    assert next(x for x in signals if x['signal']=='SOC')['source']=='Lokale API'
    assert build_ready_payload(cfg,s.readiness_snapshot())['checks']['zendure_soc']['source']=='Lokale API'
