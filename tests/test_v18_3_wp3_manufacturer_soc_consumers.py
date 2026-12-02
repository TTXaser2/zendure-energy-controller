# SPDX-License-Identifier: AGPL-3.0-or-later
"""B1 diagnostic consumers; no fixture asserts real calibration or AC effect."""
import json
from pathlib import Path
from unittest.mock import patch
import pytest
from tests.test_v18_3_wp3_manufacturer_soc_status import setup, send
from tests.test_v12_11_2_rc19_status_diagnostics_stabilization import _METRICS
from manufacturer_soc_status import diagnostic_view
from operational_events import OperationalEventJournal
from status_page_v2 import render_status_page_v2
import web_ui


def snapshot(state, t):
    with patch('time.monotonic', return_value=t), patch('time.time', return_value=t):
        return state.snapshot()


def view(cfg, snap):
    with patch('web_ui.get_system_metrics',return_value=_METRICS),patch('web_ui.replay_service_available',return_value=True),patch('web_ui.time.time',return_value=101):
        return web_ui.build_status_view_payload(cfg,snap,events=[])


@pytest.mark.parametrize('mode',['standard','expert'])
def test_view_from_real_mqtt_state_and_initial_html(mode):
    bridge,state,cfg=setup();send(bridge)
    snap=snapshot(state,101);p=view(cfg,snap);d=p['diag']['manufacturer_soc_status']
    assert d['raw']=='idle' and d['status']=='UNKNOWN' and d['fresh'] and d['age_s']==1
    assert d['observed_at_epoch_s']==100 and d['source']=='MQTT' and d['validity']=='UNMAPPED'
    assert d['history_status']=='UNKNOWN_HISTORY' and d['diagnostic_only']
    assert d['mapping_provenance']=='NO_VERIFIED_DEVICE_FIRMWARE_MAPPING'
    assert d['payload_evidence']=='FIELD_TOKEN_REPORTED_20261112'
    html=render_status_page_v2(dict(cfg,UI_MODE=mode),p,analysis_available=False,analysis_port=8081)
    assert 'data-zec="diag.manufacturer_soc_status">Unbekannt · Mapping unbelegt' in html
    baseline=view(cfg,dict(snap,manufacturer_soc_status=None))
    # Only the explicitly introduced diagnostic field may differ.
    for k in ('system','grid','mode','zendure','primary','events'):
        assert p[k]==baseline[k],k
    assert {k:v for k,v in p['diag'].items() if k!='manufacturer_soc_status'}=={k:v for k,v in baseline['diag'].items() if k!='manufacturer_soc_status'}


def test_journal_only_actual_observations_no_repeat_no_warning(tmp_path):
    bridge,state,cfg=setup();cfg['OPERATIONAL_EVENTS_DB_PATH']=str(tmp_path/'events.sqlite3')
    journal=OperationalEventJournal(lambda:cfg,state);conn=journal._connect()
    def observe(t):
        with patch('time.monotonic',return_value=t),patch('time.time',return_value=t):
            journal._observe_manufacturer_soc_status(conn,state.snapshot())
    try:
        observe(95);send(bridge,t=100,retain=True);observe(101)
        assert conn.execute('SELECT count(*) FROM operational_events').fetchone()[0]==0
        send(bridge,t=102);observe(103);observe(104);send(bridge,t=105);observe(106)
        send(bridge,b'password=do-not-export',t=107);observe(108);observe(109);observe(168);observe(169)
        rows=conn.execute('SELECT severity,status,detail,detail_json FROM operational_events ORDER BY id').fetchall()
        assert len(rows)==3
        assert all(x[0:2]==('info','resolved') for x in rows)
        assert 'do-not-export' not in str(rows)
        values=[json.loads(x[3]) for x in rows]
        assert [v['validity'] for v in values]==['UNMAPPED','INVALID','STALE']
        assert [v['observed_at_epoch_s'] for v in values]==[102,107,107]
        assert all(v['history_status']=='UNKNOWN_HISTORY' and v['status']=='UNKNOWN' for v in values)
        assert values[0]['evidence_kind']=='FIRST_OBSERVATION_IN_RUN'
        assert all(v['evidence_kind']=='OBSERVATION_CHANGE' for v in values[1:])
        with patch('time.time',return_value=169):
            listed=journal.list_recent()
        assert len(listed)==3 and all(x['event_type']=='manufacturer_soc_observation' for x in listed)
    finally:
        conn.close()


def test_reconnect_restart_and_purged_history_not_reconstructed(tmp_path):
    bridge,state,cfg=setup();cfg['OPERATIONAL_EVENTS_DB_PATH']=str(tmp_path/'events.sqlite3')
    journal=OperationalEventJournal(lambda:cfg,state);conn=journal._connect()
    try:
        send(bridge);journal._observe_manufacturer_soc_status(conn,snapshot(state,101))
        with patch('time.monotonic',return_value=102):bridge.on_disconnect(bridge.client,None)
        journal._observe_manufacturer_soc_status(conn,snapshot(state,103))
        assert conn.execute('SELECT count(*) FROM operational_events').fetchone()[0]==2
        conn.execute('DELETE FROM operational_events');conn.commit()
        new_journal=OperationalEventJournal(lambda:cfg,state)
        new_journal._observe_manufacturer_soc_status(conn,snapshot(state,104))
        assert conn.execute('SELECT count(*) FROM operational_events').fetchone()[0]==0
        assert diagnostic_view(snapshot(state,104)['manufacturer_soc_status'])['history_status']=='UNKNOWN_HISTORY'
    finally:conn.close()


@pytest.mark.parametrize('bad',[None,{}, {'validity':[]}, {'source':'HTTP','raw':'0','validity':'UNMAPPED','fresh':True,'age_s':1,'observed_at_epoch_s':1}, {'source':'MQTT','raw':'idle','validity':'UNMAPPED','fresh':True,'age_s':float('nan'),'observed_at_epoch_s':1}, {'source':'MQTT','raw':'idle','validity':'UNMAPPED','fresh':True,'age_s':10**500,'observed_at_epoch_s':1}])
def test_unknown_or_malformed_snapshot_never_invents_evidence(bad):
    d=diagnostic_view(bad)
    assert d['status']=='UNKNOWN' and not d['fresh'] and d['raw'] is None
    assert d['history_status']=='UNKNOWN_HISTORY'


def test_support_and_graph_boundaries(tmp_path):
    # Existing support route captures the original bounded /status observation;
    # no new measurement column or interpolation is authorized for B1.
    from tools import zec_support_bundle as support
    bridge,state,cfg=setup();send(bridge)
    data=snapshot(state,101)
    assert data['manufacturer_soc_status']['history_status']=='UNKNOWN_HISTORY'
    with patch.object(support,'fetch_diagnostic_json',return_value=data):
        support.http_snapshot(tmp_path,'status','http://synthetic.invalid/status')
    assert json.loads((tmp_path/'status.json').read_text())['manufacturer_soc_status']==data['manufacturer_soc_status']
    assert 'manufacturer_soc_status' not in support.RESYNC_STATUS_ALIASES
    for path in ('measurement_db.py','graph_query_service.py','graph_evidence.py','csv_logger.py'):
        assert 'manufacturer_soc_status' not in Path(path).read_text()



def test_actual_status_routes_from_existing_snapshot(tmp_path):
    from config_manager import ConfigManager
    bridge,state,cfg=setup();send(bridge)
    manager=ConfigManager(str(tmp_path/'config.json'))
    app=web_ui.create_app(manager,state)
    route=lambda path:next(r.endpoint for r in app.routes if getattr(r,'path',None)==path)
    with patch('time.monotonic',return_value=101),patch('time.time',return_value=101), \
         patch('web_ui.get_system_metrics',return_value=_METRICS),patch('web_ui.replay_service_available',return_value=True), \
         patch('web_ui.read_recent_events',return_value=[]):
        raw=route('/status')()['manufacturer_soc_status']
        current=route('/status-view-data')()['diag']['manufacturer_soc_status']
        assert current==diagnostic_view(raw)
        assert raw['raw']=='idle' and current['status']=='UNKNOWN'
    with patch('time.monotonic',return_value=162),patch('time.time',return_value=162), \
         patch('web_ui.get_system_metrics',return_value=_METRICS),patch('web_ui.replay_service_available',return_value=True), \
         patch('web_ui.read_recent_events',return_value=[]):
        stale=route('/status-view-data')()['diag']['manufacturer_soc_status']
        assert stale['validity']=='STALE' and stale['raw']=='idle' and not stale['fresh']
