# SPDX-License-Identifier: AGPL-3.0-or-later
"""Care display derives only from the retained structured journal, not SOC curves."""
import json
import sqlite3
from datetime import datetime

import pytest
from fastapi.testclient import TestClient
from battery_care_graph_history import care_day_incidents, care_last_interventions
from operational_events import OperationalEventJournal
from state import ControllerState
from config_manager import ConfigManager, DEFAULT_CONFIG
from web_ui import create_app


@pytest.fixture
def journal(tmp_path):
    cfg = dict(DEFAULT_CONFIG, OPERATIONAL_EVENTS_DB_PATH=str(tmp_path / 'events.sqlite3'),
               MEASUREMENT_DB_PATH=str(tmp_path / 'measurements.sqlite3'))
    j = OperationalEventJournal(lambda: cfg, ControllerState())
    conn = j._connect()
    try:
        yield cfg, conn
    finally:
        conn.close()


def event(conn, kind, start, detail, end=None, status='resolved'):
    cur = conn.execute('INSERT INTO operational_events(event_type,severity,title,detail,started_at,ended_at,status,detail_json) VALUES(?,?,?,?,?,?,?,?)',
                       (kind, 'info', 'test', 'text is not proof', start, end, status, json.dumps(detail)))
    conn.commit()
    return cur.lastrowid


def reserve(**kwargs):
    return dict(soc=20, reserve_soc=20, requested_target_w=0, cycle_id=10,
                physical_effect_confirmed=False, **kwargs)


def stage(name, **kwargs):
    values = dict(stage_from='RESERVE_POLICY', stage_to=name, controller_cycle_id=10,
                  requested_power_w=800, physical_effect_confirmed=False,
                  source='distinct_completed_controller_cycles')
    values.update(kwargs)
    return values


def test_last_request_is_separate_from_last_effect(journal):
    cfg, conn = journal
    t = datetime(2026, 12, 11, 9).timestamp()
    confirmed = reserve(measured_power_w=0)
    confirmed['physical_effect_confirmed'] = True
    event(conn, 'battery_care_reserve_reached', t, confirmed, t+10)
    event(conn, 'battery_care_reserve_reached', t+100, reserve(), t+110)
    for i, name in enumerate(('PV_PRIORITY_REQUESTED', 'GRID_REQUESTED', 'EMERGENCY_REQUESTED')):
        event(conn, 'battery_care_stage_transition', t+200+i, stage(name))
    # Later unproven / invalid rows may not overwrite earlier proven data.
    event(conn, 'battery_care_stage_transition', t+500, stage('PV_PRIORITY_REQUESTED', controller_cycle_id=0))
    event(conn, 'battery_care_stage_transition', t+600, stage('GRID_REQUESTED', requested_power_w=0))
    event(conn, 'battery_care_stage_transition', t+700, stage('EMERGENCY_REQUESTED', source='unknown'))
    before = conn.total_changes
    result = care_last_interventions(cfg['OPERATIONAL_EVENTS_DB_PATH'])
    assert result['status'] == 'recorded' and result['truncated'] is False
    assert result['stages']['RESERVE_POLICY'] == {'last_request_epoch': t+100, 'last_effect_epoch': t+10}
    for i, name in enumerate(('PV_PRIORITY_REQUESTED', 'GRID_REQUESTED', 'EMERGENCY_REQUESTED')):
        assert result['stages'][name] == {'last_request_epoch': t+200+i, 'last_effect_epoch': None}
    assert conn.total_changes == before
    assert care_last_interventions(cfg['OPERATIONAL_EVENTS_DB_PATH'],limit=1)['truncated'] is True


def test_marker_families_require_structured_evidence(journal):
    cfg, conn = journal
    t = datetime(2026, 12, 11, 9).timestamp()
    confirmed = reserve(measured_power_w=0)
    confirmed['physical_effect_confirmed'] = True
    proof_id = event(conn, 'battery_care_reserve_reached', t, confirmed, t+60)
    intent_id = event(conn, 'battery_care_reserve_reached', t+120, reserve(), t+180)
    event(conn, 'battery_care_reserve_reached', t+240, {'physical_effect_confirmed': True}, t+250)
    mismatched = dict(confirmed, measured_power_w=900)
    bad_id = event(conn, 'battery_care_reserve_reached', t+300, mismatched, t+360)
    got = care_day_incidents(cfg, '2026-12-11')['items']
    assert [(r['event_id'], r['kind'],r['physical_effect_confirmed']) for r in got] == [
        (proof_id,'reserve_requested',False),(proof_id,'reserve_neutral_confirmed',True),
        (intent_id,'reserve_requested',False),(bad_id,'reserve_requested',False)]


def test_missing_or_legacy_journal_never_creates_database(tmp_path):
    path = tmp_path / 'missing.sqlite3'
    result=care_last_interventions(str(path))
    assert result['status']=='not_recorded' and not path.exists()
    conn=sqlite3.connect(path)
    try:
        conn.execute('CREATE TABLE operational_events(id INTEGER PRIMARY KEY)')
        conn.commit()
    finally:
        conn.close()
    before=path.read_bytes()
    assert care_last_interventions(str(path))['status']=='unavailable'
    assert path.read_bytes()==before


def test_on_demand_endpoint_is_read_only(journal, tmp_path):
    cfg, conn = journal
    p = tmp_path / 'config.json'; p.write_text(json.dumps(cfg))
    manager=ConfigManager(str(p)); manager.load()
    t=datetime(2026,12,11,9).timestamp()
    event(conn, 'battery_care_stage_transition',t,stage('GRID_REQUESTED'))
    client = TestClient(create_app(manager,ControllerState()))
    try:
        response = client.get("/status-care-history")
        assert response.status_code == 200
        assert response.json()["stages"]["GRID_REQUESTED"]["last_request_epoch"] == t
    finally:
        client.close()
