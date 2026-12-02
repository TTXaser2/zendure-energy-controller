# SPDX-License-Identifier: AGPL-3.0-or-later
"""Exact C1-08/RCV-14/P2-N16 offline negative boundary fixtures."""
from types import SimpleNamespace
from unittest.mock import Mock, patch
import pytest
import requests
from fastapi.testclient import TestClient
from config_manager import ConfigManager
from config_validator import validate_config_semantics
from state import ControllerState
from zendure_local_api import ZendureLocalApiClient
import web_ui
from tests import test_v12_11_2_rc18_async_local_api as f
from tests.test_v18_3_wp2_integrated_command_transport import setup, admit_http, send, accepted_calls, view_payload
from tests.test_v18_3_wp2_exact_degradation_variants import cycle

URL='http://192.0.2.10/properties/report'


def test_all_three_runtime_device_http_read_paths_use_only_report_get(tmp_path):
    cfg=f.base_cfg(**f.api_config(ZENDURE_LOCAL_API_TELEMETRY_FALLBACK_ONLY=False))
    cfg.update(ZENDURE_LOCAL_API_ENABLED=True,HEADLESS_MODE=False)
    mgr=ConfigManager(str(tmp_path/'config.json'))
    response=Mock();response.json.return_value=f.payload()
    def transport(method,url,**kwargs):
        assert method.upper()=='GET' and url==URL
        assert kwargs.get('timeout',0)>0
        return response
    with patch.object(mgr,'get',return_value=cfg),patch.object(requests.sessions.Session,'request',side_effect=transport) as req:
        app=web_ui.create_app(mgr,ControllerState())
        endpoint=next(r.endpoint for r in app.routes if getattr(r,'path',None)=='/zendure-properties')
        api=ZendureLocalApiClient()
        try:
            assert api.fetch_report_once(cfg)['sn']=='HEADUNIT-1'
            assert api.fetch_report(cfg)['sn']=='HEADUNIT-1'
            assert endpoint()['sn']=='HEADUNIT-1'
            issues=validate_config_semantics(cfg,perform_live_checks=True)
            assert not any(i.code in ('ZENDURE_LOCAL_API_UNREACHABLE','ZENDURE_LOCAL_API_INVALID_RESPONSE') for i in issues)
        finally:api.close_session()
    assert req.call_count==4


@pytest.mark.parametrize('method',['POST','PUT','PATCH','DELETE'])
def test_manual_diagnostic_route_denies_device_write_attempt(tmp_path,method):
    cfg=f.base_cfg(**f.api_config());cfg.update(ZENDURE_LOCAL_API_ENABLED=True,HEADLESS_MODE=False)
    mgr=ConfigManager(str(tmp_path/'config.json'));state=ControllerState()
    with patch.object(mgr,'get',return_value=cfg),patch.object(requests.sessions.Session,'request',side_effect=AssertionError('no outbound HTTP')) as req:
        app=web_ui.create_app(mgr,state)
        routes=[r for r in app.routes if getattr(r,'path',None)=='/zendure-properties']
        assert len(routes)==1 and routes[0].methods=={'GET'}
        before=state.snapshot();client=TestClient(app)
        try:
            for path in ('/zendure-properties','/properties/report','/rpc/SetConfig','/zendure-set-config'):
                result=client.request(method,path,json={'method':'SetConfig','params':{'smartMode':1,'inputLimit':999}})
                assert result.status_code in (403,404,405), (path,result.status_code)
        finally:client.close()
        req.assert_not_called()
        after=state.snapshot()
        assert after['mqtt_commands_sent']==before['mqtt_commands_sent']
        assert after['zendure_command_smart_mode']==before['zendure_command_smart_mode']


@pytest.mark.parametrize('bound_soc_present',[True,False])
def test_foreign_sources_do_not_supply_active_soc_or_command_in_actual_cycle(bound_soc_present):
    with patch.object(requests.sessions.Session,'request',side_effect=AssertionError('no outbound HTTP')) as req:
        c,s,cfg,_,b,report=setup(preferred_http=True,rc=4,grid=0)
        if bound_soc_present:send(b,'battery_soc',71)
        report['sn']='FOREIGN-DEVICE'
        admit_http(c,cfg,report)
        for key,value in [('battery_soc',11),('grid_input_power',1234),('output_home_power',0),('smart_mode_state','ON'),('input_limit_state',999)]:
            topic=b.topics()[key].replace(cfg['DEVICE_ID'],'FOREIGN-DEVICE')
            assert topic!=b.topics()[key]
            b.on_message(b.client,None,SimpleNamespace(topic=topic,payload=str(value).encode(),retain=False))
        s.update_zendure_mqtt_status(cfg)
        assert not s.zendure_mqtt_live_confirmed
        assert not s.zendure_local_api_snapshot_valid
        assert not c._command_state_snapshot(cfg)['complete']
        assert s.local_api_soc is None
        # UNKNOWN is an explicit consumer variant, not a fabricated producer claim.
        s.zendure_mqtt_overall_status='ZENDURE_MQTT_UNKNOWN'
        cycle(c,s,cfg)
        if bound_soc_present:
            assert s.battery_soc==71 and s.soc_valid and s.current_mode=='HOLD'
        else:
            assert not s.soc_valid and s.current_mode=='SAFE_STATE'
        assert not s.command_effect_confirmed
        assert not any(t in (b.topics()['input_limit'],b.topics()['output_limit']) and int(v)>0 for t,v,_ in accepted_calls(b))
        req.assert_not_called()
