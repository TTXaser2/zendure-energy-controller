# SPDX-License-Identifier: AGPL-3.0-or-later
"""C31: readiness reports AC provenance independently without a new gate."""
from unittest.mock import patch
from fastapi.testclient import TestClient
import pytest
from config_manager import ConfigManager
from tests.test_v18_3_wp2_http_reselection import setup
from tests.test_v18_3_wp2_pack_inventory import send
from web_ui import create_app, build_ready_payload


@pytest.mark.parametrize('fallback,mixed,source',[(True,False,'MQTT'),(False,False,'Lokale API'),(True,True,'MQTT + Lokale API')])
def test_actual_ready_endpoint_keeps_selected_ac_provenance(tmp_path,fallback,mixed,source):
    _,state,cfg,_,bridge,_,_=setup(fallback=fallback)
    cfg.update(OPERATIONAL_EVENTS_DB_PATH=str(tmp_path/"events.sqlite3"),
               MEASUREMENT_LOG_STORAGE_TARGET="internal_sd",
               MEASUREMENT_LOG_DIR=str(tmp_path/"measurements"),
               MEASUREMENT_LOG_FALLBACK_DIR=str(tmp_path/"fallback"))
    if mixed: send(bridge,'HEADUNIT-1','gridInputPower','bad')
    state.zendure_telemetry_source='WRONG_SHARED_LABEL'
    mgr=ConfigManager(str(tmp_path/'config.json'))
    with patch.object(mgr,'get',return_value=cfg):
        with TestClient(create_app(mgr,state)) as client:
            r=client.get('/ready'); assert r.status_code==200
    body=r.json(); check=body['checks']['zendure_power_telemetry']
    assert check['source']==source
    assert check['ok'] is True
    assert body['checks']['zendure_soc']['source']==('MQTT' if fallback else 'Lokale API')


def test_unknown_ac_does_not_borrow_soc_or_generic_source_or_change_gate():
    base={'zendure_soc_source':'MQTT','zendure_telemetry_source':'Lokale API','actual_zendure_power_valid':True}
    a=build_ready_payload({},base);b=build_ready_payload({},dict(base,zendure_ac_source='Lokale API'))
    assert a['checks']['zendure_power_telemetry']['source']=='UNKNOWN'
    assert b['checks']['zendure_power_telemetry']['source']=='Lokale API'
    assert a['ready']==b['ready'] and a['failed_checks']==b['failed_checks']
    assert a['checks']['zendure_power_telemetry']['ok'] is True


def test_stale_ac_retains_source_but_not_positive_check():
    _,state,cfg,_,_,_,mono=setup(fallback=False)
    with patch('time.monotonic',return_value=mono+121):
        check=build_ready_payload(cfg,state.readiness_snapshot())['checks']['zendure_power_telemetry']
    assert check['source']=='Lokale API' and check['ok'] is False
