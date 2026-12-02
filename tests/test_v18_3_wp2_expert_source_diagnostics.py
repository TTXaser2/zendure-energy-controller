# SPDX-License-Identifier: AGPL-3.0-or-later
"""CP104: actual selected telemetry and independent readback diagnostics."""
import json
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from tests.test_v18_3_wp2_http_reselection import setup
from tests.test_v18_3_wp2_pack_inventory import send
from tests.test_v12_11_2_rc19_status_diagnostics_stabilization import payload, Rc19LocalApiUiTests
from command_readback_evidence import PROPERTIES
from web_ui import _readback_diagnostics


@pytest.mark.parametrize('fallback,source,selected,description', [
    (True,'MQTT',[], 'MQTT ist Primärquelle'),
    (False,'Lokale API',['soc','ac'], 'API liefert aktive Telemetrie'),
])
def test_actual_producer_selection_not_generic_label(fallback,source,selected,description):
    _,s,cfg,_,_,_,_=setup(fallback=fallback)
    s.zendure_telemetry_source='unbelegtes Sammellabel'
    s.zendure_local_api_fallback_active=not fallback
    result=payload(cfg,s.snapshot())['diag']
    assert result['api_selected_current']==selected
    assert result['api_identity_status']=='MATCHED'
    assert description in result['api']
    assert all(d['source']==source and d['current'] and d['age_s'] is not None for d in result['selected_telemetry'].values())


def test_mixed_ac_does_not_claim_all_api_telemetry():
    _,s,cfg,_,b,_,_=setup()
    send(b,'HEADUNIT-1','gridInputPower','bad')
    result=payload(cfg,s.snapshot())['diag']
    assert result['selected_telemetry']['ac']['source']=='MQTT + Lokale API'
    assert result['selected_telemetry']['soc']['source']=='MQTT'
    assert result['api_selected_current']==['ac']
    assert 'API liefert Teile der aktiven Telemetrie' in result['api']


def test_worker_and_legacy_flag_do_not_prove_selected_source():
    _, result=Rc19LocalApiUiTests()._api_payload(
        zendure_telemetry_source='LOCAL_API',zendure_local_api_fallback_active=True,
        zendure_soc_source='UNKNOWN',zendure_ac_source='UNKNOWN',
        actual_zendure_power_valid=False,soc_valid=False)
    d=result['diag']
    assert d['api_snapshot_valid'] and not d['api_snapshot_stale']
    assert d['api_selected_current']==[]
    assert d['api']=='Snapshot aktuell · Keine aktuelle Auswahl belegt'
    assert all(not obs['current'] for obs in d['selected_telemetry'].values())


def test_stale_provenance_is_not_current_api_selection():
    _,s,cfg,_,_,_,mono=setup(fallback=False)
    with patch('time.monotonic',return_value=mono+120):
        d=payload(cfg,s.snapshot())['diag']
    assert d['selected_telemetry']['soc']['source']=='Lokale API'
    assert not d['selected_telemetry']['soc']['current']
    assert not d['selected_telemetry']['ac']['current']
    assert d['api_selected_current']==[]


def test_readback_diagnostic_conflict_separate_from_legacy_gate_and_effect():
    _,s,cfg,_,b,_,_=setup()
    # Actual HTTP snapshot supplies smartMode=1. A distinct live MQTT
    # readback supplies contradictory smartMode=0, not a device command.
    b.on_message(None,None,SimpleNamespace(topic=b.topics()['smart_mode_state'],payload=b'OFF',retain=False))
    snap=s.snapshot(); d=payload(cfg,snap)['diag']; r=d['readback_evidence']
    assert r['diagnostic_only'] is True and r['quality']=='CONFLICT'
    assert 'smartMode' in r['conflicts']
    assert r['properties']['smartMode']['sources']['MQTT']['value']==0
    assert r['properties']['smartMode']['sources']['HTTP']['value']==1
    assert set(r['properties'])==set(PROPERTIES)
    assert d['command_state_complete']==bool(snap['zendure_command_state_complete'])
    assert d['command_transport']['valid']==snap['mqtt_command_path_valid']
    assert d['effect_raw']==(snap.get('command_effect_state_category') or snap.get('command_effect_category') or '')
    assert 'HEADUNIT-1' not in json.dumps(r)


def test_missing_readback_diagnostics_and_unrecognized_properties_fail_closed():
    missing=_readback_diagnostics({})
    assert missing['quality']=='UNKNOWN' and missing['diagnostic_only']
    assert all(not row['sources'] for row in missing['properties'].values())
    malformed=_readback_diagnostics({'zendure_command_readback_evidence':{
        'quality':'SENSITIVE-IDENTITY','properties':{'private-device':{'sources':{'MQTT':{'value':'SECRET'}}},
        'inputLimit':{'sources':{'MQTT':{'value':'SENSITIVE-IDENTITY','valid':True,'fresh_observation':True,'age_s':1}}}}}})
    assert malformed['quality']=='UNKNOWN'
    assert not malformed['properties']['inputLimit']['sources']['MQTT']['valid']
    assert 'SENSITIVE-IDENTITY' not in json.dumps(malformed) and 'SECRET' not in json.dumps(malformed)
