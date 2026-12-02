# SPDX-License-Identifier: AGPL-3.0-or-later
"""WP2: legacy preflight redaction and settings preference preservation."""
import json
from unittest.mock import Mock, patch

import pytest
import requests

from config_manager import ConfigManager, DEFAULT_CONFIG
from config_validator import validate_config_semantics
from settings_service import SettingsService

SECRET = 'SYNTHETIC-PREFLIGHT-SECRET-127'


def config(**changes):
    return dict(DEFAULT_CONFIG, DEVICE_ID='HEADUNIT-1', MQTT_PASSWORD=SECRET,
                CSV_LOG_ENABLED=False, FILE_LOG_ENABLED=False, **changes)


@pytest.mark.parametrize('exc', [requests.Timeout(SECRET), requests.ConnectionError(SECRET),
                                 requests.HTTPError(SECRET), ValueError('JSON '+SECRET), RuntimeError(SECRET)])
def test_preflight_error_remains_blocking_without_untrusted_text(exc):
    cfg = config(ZENDURE_LOCAL_API_USE_FOR_TELEMETRY=True,
                 ZENDURE_LOCAL_API_TELEMETRY_FALLBACK_ONLY=False,
                 ZENDURE_LOCAL_IP='192.0.2.10')
    with patch('config_validator.requests.get', side_effect=exc) as get, \
         patch('requests.post') as post:
        issues = validate_config_semantics(cfg, perform_live_checks=True)
        get.assert_called_once(); post.assert_not_called()
    issue = next(i for i in issues if i.code == 'ZENDURE_LOCAL_API_UNREACHABLE')
    assert issue.severity == 'ERROR'
    assert SECRET not in json.dumps(issue.as_dict())


def test_preflight_wrong_shape_does_not_expose_endpoint_credentials():
    cfg = config(ZENDURE_LOCAL_API_USE_FOR_TELEMETRY=True,
                 ZENDURE_LOCAL_API_TELEMETRY_FALLBACK_ONLY=False,
                 ZENDURE_LOCAL_IP='user:'+SECRET+'@192.0.2.10')
    response = Mock(); response.json.return_value = {'unexpected': SECRET}
    with patch('config_validator.requests.get', return_value=response) as get:
        issues = validate_config_semantics(cfg, perform_live_checks=True)
        get.assert_called_once()
    issue = next(i for i in issues if i.code == 'ZENDURE_LOCAL_API_INVALID_RESPONSE')
    assert issue.severity == 'ERROR' and SECRET not in json.dumps(issue.as_dict())


@pytest.mark.parametrize('use,fallback,ip', [(False,True,''),(False,False,''),(True,True,''),(True,True,'192.0.2.10')])
def test_mqtt_only_or_fallback_never_requires_preflight(use,fallback,ip):
    cfg = config(ZENDURE_LOCAL_API_USE_FOR_TELEMETRY=use,
                 ZENDURE_LOCAL_API_TELEMETRY_FALLBACK_ONLY=fallback, ZENDURE_LOCAL_IP=ip)
    with patch('config_validator.requests.get') as get, patch('requests.post') as post:
        issues = validate_config_semantics(cfg, perform_live_checks=True)
        get.assert_not_called(); post.assert_not_called()
    assert not any(i.severity == 'ERROR' and i.code.startswith('ZENDURE_LOCAL_API_') for i in issues)


@pytest.mark.parametrize('use,fallback,ip', [(False,True,''),(True,True,'192.0.2.10'),(True,False,'192.0.2.10')])
def test_unrelated_settings_commit_and_reload_preserve_explicit_preferences(tmp_path,use,fallback,ip):
    cfg = config(ZENDURE_LOCAL_API_USE_FOR_TELEMETRY=use,
                 ZENDURE_LOCAL_API_TELEMETRY_FALLBACK_ONLY=fallback, ZENDURE_LOCAL_IP=ip)
    path = tmp_path/'config.json'; path.write_text(json.dumps(cfg)); path.chmod(0o600)
    mgr = ConfigManager(str(path)); mgr.load(); service = SettingsService(mgr)
    before = path.read_bytes()
    with patch('requests.get') as get, patch('requests.post') as post:
        preview = service.preview({'base_revision':mgr.cas_revision(),
                                   'changes':{'DEADBAND_W':{'op':'set','value':90}},
                                   'secrets':{'MQTT_PASSWORD':{'op':'keep'}}},'session',{})
        assert path.read_bytes() == before
        assert preview['status'] == 'ready', preview
        assert SECRET not in json.dumps(preview)
        result = service.commit({'preview_id':preview['preview_id'],
                                 'confirmations':preview['confirmations_required']},'session')
        assert result['status'] == 'committed', result
        get.assert_not_called(); post.assert_not_called()
    new = ConfigManager(str(path)); new.load(); effective = new.get()
    for key in ('ZENDURE_LOCAL_API_USE_FOR_TELEMETRY','ZENDURE_LOCAL_API_TELEMETRY_FALLBACK_ONLY','ZENDURE_LOCAL_IP','MQTT_PASSWORD'):
        assert effective[key] == cfg[key]
