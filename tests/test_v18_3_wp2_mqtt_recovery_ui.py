# SPDX-License-Identifier: AGPL-3.0-or-later
"""F06 consumer: initial HTML, view JSON and actual cache route."""
import json
from pathlib import Path
from unittest.mock import patch
import pytest
import web_ui
from config_manager import ConfigManager
from status_page_v2 import render_status_page_v2
from tests.test_v18_3_wp2_mqtt_stable_recovery import ready, full, snapshot, cfg
from tests.test_v12_11_2_rc19_status_diagnostics_stabilization import _METRICS


def view(s,t,timeout=90,events=(),wall=None,**overrides):
    wall=1000+t if wall is None else wall
    with patch('time.monotonic',return_value=t),patch('time.time',return_value=wall), \
         patch('web_ui.get_system_metrics',return_value=_METRICS),patch('web_ui.replay_service_available',return_value=True):
        snapshot(s,t,timeout,wall=wall);data=s.snapshot();data.update(overrides)
        return web_ui.build_status_view_payload(cfg(timeout),data,events=list(events))


@pytest.mark.parametrize('timeout',[60,90,120])
def test_ui_boundary_and_no_journal_inference(timeout):
    s=ready(timeout);full(s,1,timeout)
    resolved=[{'event_type':'zendure_telemetry','status':'resolved','severity':'warning','title':'Zendure-Telemetrie wieder aktuell'}]
    p=view(s,1,timeout,resolved);d=p['diag']['mqtt_recovery']
    assert d['phase']=='RECEIVING' and d['incident_status']=='RESOLVED' and not d['stable']
    assert p['diag']['mqtt']=='Wiederempfang · Prüfung läuft'
    full(s,1+timeout/2,timeout)
    assert view(s,1+timeout-.001,timeout,resolved)['diag']['mqtt_recovery']['phase']=='RECEIVING'
    p=view(s,1+timeout,timeout,resolved,wall=-80000)
    d=p['diag']['mqtt_recovery'];assert d['stable'] and d['required_s']==timeout
    assert p['diag']['mqtt']=='Stabil bestätigt' and d['diagnostic_only']
    p=view(s,1+1.5*timeout+.001,timeout,resolved,wall=100000)
    assert p['diag']['mqtt_recovery']['phase']=='NOT_CURRENT'
    assert p['diag']['mqtt_recovery']['incident_status']=='RESOLVED'


def test_open_incident_and_stable_proof_remain_separate():
    s=ready();full(s,1);full(s,46)
    ev=[{'event_type':'zendure_telemetry','status':'open','severity':'warning','title':'Zendure-Telemetrie nicht aktuell'}]
    p=view(s,91,events=ev);d=p['diag']['mqtt_recovery']
    assert d['stable'] and d['incident_status']=='OPEN'  # asynchronous journal may lag
    assert p['system']['kind']!='ok'
    assert not p['diag']['command_state_complete']


@pytest.mark.parametrize('bad',[{'mqtt_connected':False},{'zendure_mqtt_live_confirmed':False},{'zendure_mqtt_overall_status':'ZENDURE_MQTT_STALE'}])
def test_inconsistent_live_status_never_positive(bad):
    s=ready();full(s,1);full(s,46)
    d=view(s,91,**bad)['diag']['mqtt_recovery'];assert d['phase']=='NOT_CURRENT' and not d['stable']
    assert 'nicht konsistent' in d['reason_text']


def test_missing_or_malformed_recovery_does_not_leak_tokens_or_claim_stability():
    raw={'phase':'STABLE','stable':True,'diagnostic_only':True,'continuous_s':90,'required_s':90,
         'critical_age_s':float('nan'),'distinct_group_observations_min2':{'soc':2,'headunit_power':2},
         'window_id':'SECRET','reason':'SECRET'}
    s={'mqtt_connected':True,'zendure_mqtt_live_confirmed':True,'zendure_mqtt_overall_status':'ZENDURE_MQTT_OK'}
    for v in (None,raw):
        d=web_ui._mqtt_recovery_diagnostics(dict(s,zendure_mqtt_recovery=v),[])
        assert d['phase']=='UNKNOWN' and d['critical_age_s'] is None and not d['stable']
        assert 'SECRET' not in json.dumps(d)


@pytest.mark.parametrize('mode',['standard','expert'])
def test_initial_render_reuses_existing_status_row(mode):
    s=ready();full(s,1);p=view(s,1)
    html=render_status_page_v2(dict(cfg(),UI_MODE=mode),p,analysis_available=False,analysis_port=8081)
    assert 'data-zec="diag.mqtt">Wiederempfang · Prüfung läuft' in html
    assert '<span>Zendure-MQTT</span>' in html
    script=Path('static/status_v2.js').read_text()
    assert 'Stabile MQTT-Recovery' in script and 'Incident-Auflösung nach 6 s' in script
    assert 'recovery.incident_text' in script


def test_actual_status_route_cache_uses_monotonic_not_wall(tmp_path):
    manager=ConfigManager(str(tmp_path/'config.json'));s=ready();full(s,1);full(s,46)
    app=web_ui.create_app(manager,s)
    route=next(r.endpoint for r in app.routes if getattr(r,'path',None)=='/status-view-data')
    with patch('web_ui.get_system_metrics',return_value=_METRICS),patch('web_ui.replay_service_available',return_value=True),patch('web_ui.read_recent_events',return_value=[]):
        with patch('time.monotonic',return_value=91),patch('time.time',return_value=1091):
            snapshot(s,91);first=route();assert first['diag']['mqtt_recovery']['stable']
        with patch('time.monotonic',return_value=91.5),patch('time.time',return_value=-85000):
            assert route()==first  # existing one-second cache, not wall time
        with patch('time.monotonic',return_value=137),patch('time.time',return_value=-85000):
            snapshot(s,137);assert route()['diag']['mqtt_recovery']['phase']=='NOT_CURRENT'


@pytest.mark.parametrize('status,label',[
    ('ZENDURE_MQTT_PARTIAL_STALE','Teilweise veraltet'),
    ('ZENDURE_MQTT_STALE','Veraltet'),
    ('ZENDURE_MQTT_RETAINED_ONLY','Nur gespeicherte MQTT-Daten'),
    ('ZENDURE_MQTT_AFTER_BROKER_RESTART_NO_LIVE_UPDATES','Keine bestätigten Live-Daten'),
])
def test_existing_failure_category_remains_visible(status,label):
    s=ready();p=view(s,0,zendure_mqtt_overall_status=status)
    assert p['diag']['mqtt']==label
    assert p['diag']['mqtt_recovery']['phase']=='NOT_CURRENT'
