# SPDX-License-Identifier: AGPL-3.0-or-later
"""CP103: both status channels display admitted source/age, not transport."""
from unittest.mock import patch

import pytest

from live_status import build_live_status, zendure_source_summary
from tests.test_v18_3_wp2_ac_clock import send, WALL, MONO
from tests.test_v18_3_wp2_mqtt_live_admission import bridge_for
from tests.test_v18_3_wp2_http_reselection import setup
from tests.test_v18_3_wp2_pack_inventory import send as send_property
from tests.test_v12_11_2_rc19_status_diagnostics_stabilization import payload


def mqtt_state(timeout=90, *, complete=True, soc_stamp=MONO):
    bridge, state, cfg = bridge_for()
    cfg.update(ZENDURE_POWER_STALE_TIMEOUT_SECONDS=timeout, SOC_STALE_TIMEOUT_SECONDS=timeout)
    send(bridge, 'grid_input_power', 300)
    if complete:
        send(bridge, 'output_home_power', 0, mono=MONO+1)
    send(bridge, 'battery_soc', 55, mono=soc_stamp)
    return state, cfg


@pytest.mark.parametrize('timeout', [60,90,120])
@pytest.mark.parametrize('jump', [-86400,86400])
@pytest.mark.parametrize('offset,current', [(0.,True),(.001,False)])
def test_actual_live_and_structural_boundary_uses_original_receipts(timeout,jump,offset,current):
    state,cfg=mqtt_state(timeout)
    with patch('time.time',return_value=WALL+jump),patch('time.monotonic',return_value=MONO+timeout+offset):
        live=build_live_status(cfg,state)['zendure']
        structural=payload(cfg,state.snapshot())['zendure']
    assert live['ac_source']==live['soc_source']=='MQTT'
    assert live['fresh'] is live['soc_fresh'] is current
    assert live['power_w']==(300 if current else None)
    assert live['soc_percent']==(55 if current else None)
    assert structural['actual_raw']==(300 if current else None)
    assert structural['soc']==(55 if current else None)
    assert structural['source']==live['source_text']==('MQTT · aktuell' if current else 'Telemetrie nicht aktuell')


def test_missing_ac_direction_is_not_zero_or_current_even_with_valid_soc():
    state,cfg=mqtt_state(90,complete=False)
    with patch('time.time',return_value=WALL+2),patch('time.monotonic',return_value=MONO+2):
        live=build_live_status(cfg,state)['zendure']
        structural=payload(cfg,state.snapshot())['zendure']
    assert not live['fresh'] and not live['valid'] and live['power_w'] is None
    assert live['ac_source']=='UNKNOWN'
    assert live['soc_percent']==55 and live['soc_fresh']
    assert structural['actual_raw'] is None
    assert structural['source']==live['source_text']=='MQTT · teilweise aktuell'


def test_newer_soc_cannot_refresh_older_ac_pair():
    state,cfg=mqtt_state(60,soc_stamp=MONO+59)
    with patch('time.time',return_value=WALL-86400),patch('time.monotonic',return_value=MONO+60.01):
        live=build_live_status(cfg,state)['zendure']
        structural=payload(cfg,state.snapshot())['zendure']
    assert live['soc_fresh'] and not live['fresh']
    assert structural['source']==live['source_text']=='MQTT · teilweise aktuell'


@pytest.mark.parametrize('fallback,source,summary', [(True,'MQTT','MQTT · aktuell'),(False,'Lokale API','HTTP-API · aktuell')])
def test_actual_source_not_shared_label_or_transport(fallback,source,summary):
    _,state,cfg,_,_,_,_=setup(fallback=fallback)
    state.zendure_telemetry_source='misleading shared label'
    state.zendure_local_api_fallback_active=not fallback
    live=build_live_status(cfg,state)['zendure']
    structural=payload(cfg,state.snapshot())['zendure']
    assert live['ac_source']==live['soc_source']==source
    assert structural['source']==live['source_text']==summary


def test_mixed_pair_and_disconnect_preserve_original_receipts():
    _,state,cfg,_,bridge,_,mono=setup()
    send_property(bridge,'HEADUNIT-1','gridInputPower','bad')
    before=(state._soc_received_monotonic,dict(state._power_received_monotonic))
    live=build_live_status(cfg,state)['zendure']
    assert live['ac_source']=='MQTT + Lokale API' and live['soc_source']=='MQTT'
    assert live['source_text']=='HTTP-API + MQTT · aktuell'
    assert payload(cfg,state.snapshot())['zendure']['source']==live['source_text']
    assert (state._soc_received_monotonic,dict(state._power_received_monotonic))==before


def test_unknown_provenance_never_derived_from_generic_status():
    assert zendure_source_summary('UNKNOWN',True,'UNKNOWN',True)=='Quelle unbekannt'
    assert zendure_source_summary('MQTT',False,'Lokale API',False)=='Telemetrie nicht aktuell'
    assert zendure_source_summary('MQTT',True,'Lokale API',False)=='MQTT · teilweise aktuell'
