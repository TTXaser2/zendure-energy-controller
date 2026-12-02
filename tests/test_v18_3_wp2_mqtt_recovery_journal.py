# SPDX-License-Identifier: AGPL-3.0-or-later
"""F06: real state observation -> existing asynchronous journal -> SQLite history."""
import json
from unittest.mock import patch
import pytest
from operational_events import OperationalEventJournal
from tests.test_v18_3_wp2_mqtt_stable_recovery import ready, full, snapshot, cfg


@pytest.fixture
def setup(tmp_path):
    s = ready()
    config = dict(cfg(), OPERATIONAL_EVENTS_DB_PATH=str(tmp_path / 'events.sqlite3'))
    j = OperationalEventJournal(lambda: config, s)
    conn = j._connect()
    try:
        yield s, j, conn
    finally:
        conn.close()


def observe(s, j, conn, t, wall=None):
    w = 1000+t if wall is None else wall
    with patch('time.monotonic', return_value=t), patch('time.time', return_value=w):
        snapshot(s,t,wall=w)
        data = s.snapshot()
        j._observe(conn,data)
    return data


def rows(conn, kind):
    return conn.execute('SELECT status,title,detail,detail_json,occurrence_count,dedupe_key FROM operational_events WHERE event_type=? ORDER BY id', (kind,)).fetchall()


def test_incident_resolution_is_not_stable_and_legacy_display_does_not_overstate(setup):
    s,j,c=setup
    observe(s,j,c,0); observe(s,j,c,5.999)
    assert not rows(c,'zendure_telemetry')
    observe(s,j,c,6)
    opened=rows(c,'zendure_telemetry')[0]
    assert opened[0]=='open'
    assert json.loads(opened[3])['current']['phase']=='NOT_CURRENT'
    full(s,53); observe(s,j,c,53); observe(s,j,c,58.999)
    assert rows(c,'zendure_telemetry')[0][0]=='open'
    observe(s,j,c,59)
    resolved=rows(c,'zendure_telemetry')[0]
    assert resolved[0]=='resolved' and 'separat' in resolved[2]
    evidence=json.loads(resolved[3]); assert evidence['opened']==json.loads(opened[3])
    assert evidence['resolution']['current']['phase']=='RECEIVING'
    assert not rows(c,'zendure_mqtt_recovery')
    # Age 53 -> 84, followed by stale; the ordinary incident reopens.
    observe(s,j,c,106);observe(s,j,c,137);observe(s,j,c,143.001);observe(s,j,c,149.001)
    reopened=rows(c,'zendure_telemetry')
    assert len(reopened)==1 and reopened[0][0]=='open' and reopened[0][4]==2
    assert not rows(c,'zendure_mqtt_recovery')


def test_stable_record_exactly_once_across_worker_restart_and_clock_correction(setup):
    s,j,c=setup
    full(s,1);observe(s,j,c,1);full(s,46);observe(s,j,c,46)
    observe(s,j,c,90.999);assert not rows(c,'zendure_mqtt_recovery')
    d=observe(s,j,c,91);token=d['zendure_mqtt_recovery']['window_id']
    assert len(rows(c,'zendure_mqtt_recovery'))==1
    observe(s,j,c,92,wall=1_000_000)
    j2=OperationalEventJournal(j.config_getter,s)
    observe(s,j2,c,93,wall=1)
    r=rows(c,'zendure_mqtt_recovery');assert len(r)==1 and r[0][4]==1 and r[0][5].endswith(token)
    v=json.loads(r[0][3]);assert v['evidence_stage']=='STABLE_RECOVERY' and v['diagnostic_only']
    assert v['current']['critical_age_s']==45 and v['current']['required_s']==90
    assert v['current']['distinct_group_observations_min2']=={'soc':2,'headunit_power':2}
    assert 'SYNTHETIC-HEAD' not in r[0][3] and 'Gerätewirkung' in r[0][2]


def test_hidden_gap_and_reconnect_generate_new_proof_not_flap_merge(setup):
    s,j,c=setup
    full(s,1);full(s,46);first=observe(s,j,c,91)['zendure_mqtt_recovery']['window_id']
    full(s,137); second=observe(s,j,c,137)['zendure_mqtt_recovery']['window_id']
    assert first!=second and len(rows(c,'zendure_mqtt_recovery'))==1
    full(s,182);observe(s,j,c,227)
    assert len(rows(c,'zendure_mqtt_recovery'))==2
    s.mark_zendure_mqtt_disconnect(1228);observe(s,j,c,228)
    s.mark_zendure_mqtt_connect(1229,now_monotonic=229);full(s,230);observe(s,j,c,230)
    full(s,275);observe(s,j,c,320)
    assert len(rows(c,'zendure_mqtt_recovery'))==3
    assert len({r[5] for r in rows(c,'zendure_mqtt_recovery')})==3


def test_process_restart_does_not_restore_continuity_from_sqlite(setup):
    s,j,c=setup
    full(s,1);full(s,46);observe(s,j,c,91)
    s2=ready();j2=OperationalEventJournal(j.config_getter,s2)
    observe(s2,j2,c,0);full(s2,1);observe(s2,j2,c,1);full(s2,46);observe(s2,j2,c,90.999)
    assert len(rows(c,'zendure_mqtt_recovery'))==1
    observe(s2,j2,c,91);assert len(rows(c,'zendure_mqtt_recovery'))==2


@pytest.mark.parametrize('override',[
    {'mqtt_connected':False}, {'zendure_mqtt_live_confirmed':False},
    {'zendure_mqtt_overall_status':'ZENDURE_MQTT_STALE'},
])
def test_inconsistent_overall_status_does_not_create_proof(setup,override):
    s,j,c=setup;full(s,1);full(s,46)
    with patch('time.monotonic',return_value=91),patch('time.time',return_value=1091):
        snapshot(s,91);d=s.snapshot();d.update(override);j._observe(c,d)
    assert not rows(c,'zendure_mqtt_recovery')


def test_sanitized_context_does_not_export_unrecognized_source_or_group(setup):
    s,j,c=setup;full(s,1);full(s,46)
    with patch('time.monotonic',return_value=91),patch('time.time',return_value=1091):
        snapshot(s,91);d=s.snapshot();d.update(zendure_soc_source='SECRET',zendure_mqtt_stale_critical_groups='SECRET');j._observe(c,d)
    v=json.loads(rows(c,'zendure_mqtt_recovery')[0][3]);assert 'SECRET' not in str(v)
    assert v['current']['soc']['source']=='UNKNOWN' and v['current']['stale_groups']==[]
