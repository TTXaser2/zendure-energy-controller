# SPDX-License-Identifier: AGPL-3.0-or-later
"""F07/F08: real configuration admission, repair and API serialization."""
import json
import math

import pytest
from starlette.responses import JSONResponse

from config_manager import ConfigManager, DEFAULT_CONFIG
from settings_codecs import parse_value
from settings_model import build_settings_model
from settings_registry import SETTINGS_BY_KEY
from settings_runtime import decode_json_object, parse_full_candidate, registry_defaults
from settings_service import SettingsService


def write(path, **values):
    cfg = dict(DEFAULT_CONFIG, DEVICE_ID='SYNTHETIC-DEVICE',
               MQTT_PASSWORD='synthetic-private-secret', CSV_LOG_ENABLED=False,
               FILE_LOG_ENABLED=False, CONTROL_GAIN=0.5,
               MEASUREMENT_DB_PATH=registry_defaults(new_install=True)['MEASUREMENT_DB_PATH'],
               CUSTOM_VALID={'list': [1, 0.25, None, False]})
    cfg.update(values)
    path.write_text(json.dumps(cfg), encoding='utf-8')
    path.chmod(0o600)
    return path.read_bytes()


def load(path):
    manager = ConfigManager(str(path))
    manager.load()
    return manager


def preview(manager, value):
    return SettingsService(manager).preview({'base_revision': manager.cas_revision(),
        'changes': {'CONTROL_GAIN': {'op': 'set', 'value': value}}}, 'session', {})


def model_entry(model, key):
    return next(s for c in model['categories'] for section in c['sections']
                for s in section['settings'] if s['key'] == key)


@pytest.mark.parametrize('bad', [10**400, -(10**400), math.nan, math.inf, -math.inf, '1e400'], ids=['positive-big','negative-big','nan','inf','neg-inf','exponent'])
def test_invalid_float_is_a_blocking_issue(bad):
    result = parse_value(SETTINGS_BY_KEY['CONTROL_GAIN'], bad)
    assert not result.ok and result.issue.blocking


@pytest.mark.parametrize('bad', [10**400, math.nan, math.inf], ids=['big','nan','inf'])
def test_startup_is_diagnostic_and_file_unchanged(tmp_path, bad):
    path = tmp_path/'config.json'
    original = write(path, CONTROL_GAIN=bad)
    m = load(path)
    assert m.status()['config_health'] == 'invalid_startup'
    assert m.startup_mode() == 'CONFIG_ERROR_DIAGNOSTIC_ONLY'
    assert not m.control_allowed()
    assert path.read_bytes() == original
    assert m.status()['typed_config_revision'] == ''


@pytest.mark.parametrize('bad', [10**400, math.nan, math.inf], ids=['big','nan','inf'])
def test_reload_preserves_last_valid_effective_and_exact_bytes(tmp_path, bad):
    path = tmp_path/'config.json'; write(path); m = load(path)
    before = m.get(); revision = m.effective_revision()
    original = write(path, CONTROL_GAIN=bad)
    effective, changed = m.reload_if_needed()
    assert not changed and effective == before and m.effective_revision() == revision
    assert m.status()['config_health'] == 'invalid_runtime'
    assert path.read_bytes() == original
    assert m.control_allowed()


@pytest.mark.parametrize('bad', [10**400, math.nan, math.inf], ids=['big','nan','inf'])
def test_preview_bad_is_blocked_without_file_or_runtime_change(tmp_path, bad):
    path = tmp_path/'config.json'; original = write(path); m = load(path)
    result = preview(m, bad)
    assert result['status'] == 'blocked' and not result['commit_allowed']
    assert not result['preview_id'] and not result['confirmations_required']
    JSONResponse(result)
    assert path.read_bytes() == original and m.get()['CONTROL_GAIN'] == 0.5


@pytest.mark.parametrize('bad,display', [(10**400,str(10**400)),(math.nan,'NaN'),(math.inf,'Infinity'),(-math.inf,'-Infinity')], ids=['big','nan','inf','neg-inf'])
def test_diagnostic_model_and_repair_diff_are_serializable(tmp_path, bad, display):
    path = tmp_path/'config.json'; original = write(path, CONTROL_GAIN=bad); m = load(path)
    model = json.loads(JSONResponse(build_settings_model(m,{})).body)
    entry = model_entry(model,'CONTROL_GAIN')
    assert entry['configured'] == display and entry['configured_state'] == 'invalid'
    assert entry['issues'] and any(i['blocking'] for i in entry['issues'])
    assert isinstance(entry['effective'], (int,float)) and math.isfinite(entry['effective'])
    assert 'synthetic-private-secret' not in json.dumps(model)
    assert json.loads(JSONResponse(m.redacted_config()).body)['CONTROL_GAIN'] == display
    service = SettingsService(m)
    response = service.preview({'base_revision':m.cas_revision(),'changes':{'CONTROL_GAIN':{'op':'set','value':0.6}}},'session',{})
    assert response['status'] == 'ready' and response['commit_allowed'], response['issues']
    response = json.loads(JSONResponse(response).body)
    diff = next(d for d in response['diff'] if d['key']=='CONTROL_GAIN')
    assert diff['old'] == display and diff['new'] == 0.6
    assert path.read_bytes() == original
    result = service.commit({'preview_id':response['preview_id'],'confirmations':response['confirmations_required']},'session')
    assert result['status']=='committed'
    saved = json.loads(path.read_text())
    assert saved['CONTROL_GAIN']==0.6 and saved['CUSTOM_VALID']=={'list':[1,0.25,None,False]}
    assert saved['MQTT_PASSWORD']=='synthetic-private-secret'


def test_last_good_waiting_after_overflow(tmp_path):
    path = tmp_path/'config.json'; write(path); m=load(path)
    m.observe_ready(True,now_monotonic=1.0); m.observe_ready(True,now_monotonic=302.0)
    assert m.wait_for_promotion()
    pointer = path.with_name(path.name+'.last-good.current'); old_pointer=pointer.read_bytes()
    original=write(path, CONTROL_GAIN=10**400)
    recovered=load(path)
    assert recovered.startup_mode()=='RECOVERY_LAST_GOOD_WAITING_PREFLIGHT'
    assert not recovered.control_allowed() and recovered.get()['CONTROL_GAIN']==0.5
    assert pointer.read_bytes()==old_pointer and path.read_bytes()==original


def test_unknown_nested_nonfinite_blocks_but_remains_in_raw_source(tmp_path):
    path=tmp_path/'config.json'; original=write(path,CUSTOM_INVALID={'nested':[math.nan]}); m=load(path)
    assert m.status()['config_health']=='invalid_startup'
    assert math.isnan(m.candidate_base_config()['CUSTOM_INVALID']['nested'][0])
    model=json.loads(JSONResponse(build_settings_model(m,{})).body)
    assert 'CUSTOM_INVALID' in model['unknown_keys']
    assert any('CUSTOM_INVALID' in i['keys'] and i['blocking'] for i in model['global_issues'])
    assert preview(m,0.6)['status']=='blocked'
    assert path.read_bytes()==original


def test_unknown_valid_json_is_preserved_in_candidate():
    raw=dict(DEFAULT_CONFIG,DEVICE_ID='SYNTHETIC-DEVICE',CUSTOM={'large_integer':10**400,'array':[0,False,None]})
    result=parse_full_candidate(raw)
    assert result.valid and result.persisted['CUSTOM']==raw['CUSTOM']


@pytest.mark.parametrize('error', [ValueError('conversion limit'), RecursionError('decoder limit')])
def test_decoder_limit_exception_is_controlled(monkeypatch, error):
    # Python 3.9 and 3.13 have different decoder depth/digit limits.
    def fail(_):
        raise error
    monkeypatch.setattr('settings_runtime.json.loads', fail)
    value, issues = decode_json_object(b'{"CUSTOM": 0}')
    assert value is None and issues and issues[0].blocking


def test_legacy_protected_db_path_remains_blocked_in_diagnostic_repair(tmp_path):
    path=tmp_path/'config.json'; original=write(path,CONTROL_GAIN=math.nan,MEASUREMENT_DB_PATH=''); m=load(path)
    result=preview(m,0.6)
    assert result['status']=='blocked' and not result['commit_allowed']
    assert any(i['code']=='PROTECTED_ACTION_REQUIRED' and 'MEASUREMENT_DB_PATH' in i['keys'] for i in result['issues'])
    assert path.read_bytes()==original and not m.control_allowed()


def test_integer_string_conversion_limit_is_controlled():
    result=parse_value(SETTINGS_BY_KEY['MQTT_PORT'],'9'*5000)
    assert not result.ok and result.issue.blocking


def test_settings_http_model_and_repair_preview(tmp_path):
    from fastapi.testclient import TestClient
    from state import ControllerState
    from web_ui import create_app
    path=tmp_path/'config.json'; original=write(path,CONTROL_GAIN=math.nan); m=load(path)
    # No lifespan/background workers, no network/physical device operations.
    client=TestClient(create_app(m,ControllerState()))
    try:
        response=client.get('/settings/model')
        assert response.status_code==200
        model=response.json(); entry=model_entry(model,'CONTROL_GAIN')
        assert entry['configured']=='NaN' and entry['configured_state']=='invalid'
        csrf=model['csrf_token']
        assert client.get('/config').json()['configured']['CONTROL_GAIN']=='NaN'
        data={'base_revision':m.cas_revision(),'changes':{'CONTROL_GAIN':{'op':'set','value':0.6}}}
        assert client.post('/settings/preview',json=data).status_code==403
        response=client.post('/settings/preview',json=data,headers={'origin':'http://testserver','x-csrf-token':csrf})
        assert response.status_code==200, response.text
        repair=response.json(); assert repair['commit_allowed']
        assert next(d for d in repair['diff'] if d['key']=='CONTROL_GAIN')['old']=='NaN'
        assert 'synthetic-private-secret' not in response.text
        assert path.read_bytes()==original and not m.control_allowed()
        bad={'base_revision':m.cas_revision(),'changes':{'CONTROL_GAIN':{'op':'set','value':10**400}}}
        response=client.post('/settings/preview',json=bad,headers={'origin':'http://testserver','x-csrf-token':csrf})
        assert response.status_code==422 and response.json()['status']=='blocked'
    finally:
        client.close()


def test_repair_after_invalid_runtime_keeps_cas_and_preserves_unknown(tmp_path):
    path=tmp_path/'config.json'; write(path); m=load(path)
    original=write(path,CONTROL_GAIN=math.nan); m.reload_if_needed()
    svc=SettingsService(m)
    ready=svc.preview({'base_revision':m.cas_revision(),'changes':{'CONTROL_GAIN':{'op':'set','value':0.6}}},'session',{})
    assert ready['commit_allowed'] and next(d for d in ready['diff'] if d['key']=='CONTROL_GAIN')['old']=='NaN'
    assert path.read_bytes()==original
    path.write_bytes(original+b'\n')
    with pytest.raises(RuntimeError,match='CONFIG_REVISION_CONFLICT'):
        svc.commit({'preview_id':ready['preview_id'],'confirmations':ready['confirmations_required']},'session')
    assert path.read_bytes()==original+b'\n' and m.get()['CONTROL_GAIN']==0.5


def test_persistence_encoding_failure_never_has_valid_candidate_revision(monkeypatch):
    def fail(_):
        raise ValueError('synthetic encoding failure')
    monkeypatch.setattr('settings_runtime.pretty_json_bytes',fail)
    result=parse_full_candidate(dict(DEFAULT_CONFIG,DEVICE_ID='SYNTHETIC-DEVICE'))
    assert not result.valid and result.typed_revision==''
    assert any(i.code=='CONFIG_JSON_INVALID' and i.blocking for i in result.issues)
