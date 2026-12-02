# SPDX-License-Identifier: AGPL-3.0-or-later
"""SDK-08/C34: untrusted HTTP error bodies must not escape into UI/status."""
import json
from unittest.mock import Mock, patch

import pytest
import requests

from tests.test_v12_11_2_rc18_async_local_api import (
    ScriptedClient, api_config, base_cfg, wait_until,
)
from tests import test_v12_11_2_rc18_async_local_api as fixtures
from zendure_local_api import ZendureLocalApiWorker
from config_manager import ConfigManager
from state import ControllerState
import web_ui

SECRET = 'SYNTHETIC-PRIVATE-HTTP-ERROR-9876'


@pytest.mark.parametrize('exc,code', [
    (requests.Timeout(SECRET), 'TIMEOUT'),
    (requests.ConnectionError(SECRET), 'CONNECTION_ERROR'),
    (requests.HTTPError(SECRET), 'HTTP_ERROR'),
    (ValueError('JSON ' + SECRET), 'JSON_ERROR'),
    (RuntimeError(SECRET), 'REQUEST_ERROR'),
])
def test_worker_error_is_safe_through_controller_and_status(exc, code):
    cfg = base_cfg(**api_config())
    worker = ZendureLocalApiWorker(ScriptedClient([exc]), cfg)
    controller, state, cfg, events = fixtures.Rc18AsyncLocalApiTests().make_controller_with_worker(worker, cfg)
    worker.start()
    try:
        assert wait_until(lambda: worker.latest_snapshot().latest_attempt_ok is False)
        snapshot = worker.latest_snapshot()
        assert snapshot.latest_error_code == code
        assert snapshot.latest_error_text and SECRET not in snapshot.latest_error_text
        controller.update_zendure_telemetry_from_local_api_snapshot(cfg)
        data = state.snapshot()
        assert data['zendure_local_api_latest_error_code'] == code
        assert SECRET not in json.dumps(data, default=str)
        assert SECRET not in json.dumps(events.events, default=str)
    finally:
        worker.request_stop(); worker.join(2)


def route(tmp_path, enabled=True):
    mgr = ConfigManager(str(tmp_path/'config.json'))
    cfg = dict(mgr.get(), ZENDURE_LOCAL_API_ENABLED=enabled,
               ZENDURE_LOCAL_IP='192.0.2.10', HEADLESS_MODE=False)
    with patch.object(mgr, 'get', return_value=cfg):
        app = web_ui.create_app(mgr, ControllerState())
    endpoint = next(r.endpoint for r in app.routes if getattr(r, 'path', None) == '/zendure-properties')
    return mgr, cfg, endpoint


@pytest.mark.parametrize('kind,code', [('body','JSON_ERROR'), ('array','JSON_ERROR'),
                                       ('timeout','TIMEOUT'), ('http','HTTP_ERROR')])
def test_manual_diagnostic_never_returns_untrusted_error_body(tmp_path, kind, code):
    mgr,cfg,endpoint = route(tmp_path)
    response = Mock(); response.text = SECRET
    if kind == 'body': response.json.side_effect = ValueError(SECRET)
    elif kind == 'array': response.json.return_value = [SECRET]
    elif kind == 'http': response.raise_for_status.side_effect = requests.HTTPError(SECRET)
    get_kwargs = {'side_effect': requests.Timeout(SECRET)} if kind == 'timeout' else {'return_value': response}
    with patch.object(mgr,'get',return_value=cfg), patch.object(web_ui.requests,'get',**get_kwargs) as get, \
         patch.object(web_ui.requests,'post',side_effect=AssertionError('no writes')):
        result = endpoint()
    get.assert_called_once_with('http://192.0.2.10/properties/report', timeout=cfg['ZENDURE_LOCAL_API_TIMEOUT_SECONDS'])
    assert result['error_code'] == code and result['error']
    assert SECRET not in json.dumps(result)
    assert 'text' not in result


def test_manual_report_preserves_diagnostic_measurements_but_not_credentials(tmp_path):
    mgr,cfg,endpoint=route(tmp_path)
    report={'sn':'SYNTHETIC-HEAD','properties':{'electricLevel':0,'smartMode':1},
            'nested':[{'mqttPassword':SECRET,'username':SECRET,'api_key':SECRET,'power':0}]}
    response=Mock(); response.json.return_value=report
    with patch.object(mgr,'get',return_value=cfg), patch.object(web_ui.requests,'get',return_value=response):
        result=endpoint()
    assert result['sn']==report['sn'] and result['properties']==report['properties']
    assert result['nested'][0]['power']==0
    assert SECRET not in json.dumps(result)
    assert report['nested'][0]['mqttPassword']==SECRET


def test_disabled_manual_diagnostic_does_not_request(tmp_path):
    mgr,cfg,endpoint=route(tmp_path,False)
    with patch.object(mgr,'get',return_value=cfg), patch.object(web_ui.requests,'get',side_effect=AssertionError('disabled')):
        assert endpoint()['enabled'] is False
