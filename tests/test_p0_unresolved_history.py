# SPDX-License-Identifier: AGPL-3.0-or-later
"""D06: open write-uncertainty history is not a restart permit."""
import json
from contextlib import closing
import sqlite3
from types import SimpleNamespace
from unittest.mock import patch

from operational_events import OperationalEventJournal
from tests.test_v18_3_wp2_integrated_command_transport import setup, emit_mqtt, accepted_calls, forbid_real_http
from tests.test_p0_neutral_observation_span import clock, samples


def configured(tmp_path):
    with clock(100):
        c,s,cfg,_,b,r=setup(preferred_http=False,grid=0)
        cfg=c.config_manager.get()
        cfg['OPERATIONAL_EVENTS_DB_PATH']=str(tmp_path/'events.sqlite3')
        b.config_getter=lambda:cfg
        c._initialize_unresolved_history()
        emit_mqtt(b,grid=0,input_limit=0)
    return c,s,cfg,b


def uncertain(c,b):
    with clock(101):
        b.client.publish.return_value=SimpleNamespace(rc=None)
        assert c._publish_signed_target(650,reason='TEST')==0
        b.client.publish.return_value=SimpleNamespace(rc=0)


def rows(cfg):
    with closing(sqlite3.connect(cfg['OPERATIONAL_EVENTS_DB_PATH'])) as conn:
        return conn.execute("SELECT id,status,detail_json,occurrence_count FROM operational_events WHERE event_type='command_write_unresolved'").fetchall()


def test_first_start_without_history_does_not_create_database(tmp_path):
    c,s,cfg,b=configured(tmp_path)
    assert not s.has_unresolved_write
    assert s.command_unresolved_persistence=='AVAILABLE'
    assert not (tmp_path/'events.sqlite3').exists()


def test_unknown_persisted_and_restored_without_rehydrating_receipts(tmp_path):
    c,s,cfg,b=configured(tmp_path)
    uncertain(c,b)
    assert s.command_unresolved_persistence=='PERSISTED'
    before=rows(cfg)
    assert len(before)==1 and before[0][1]=='open'
    data=json.loads(before[0][2]); assert data['time_basis']=='historical_monotonic_session_only'
    assert data['first']['status']=='OUTCOME_UNKNOWN'
    assert len(data['binding_sha256'])==64 and 'binding' not in data
    c2,s2,_,b2=configured(tmp_path)
    assert s2.has_unresolved_write and s2.command_unresolved_write is None
    assert s2.snapshot()['command_unresolved_write']['historical_only']
    assert s2.command_last_dispatch_record is None
    assert not s2.command_effect_confirmed
    b2.client.publish.reset_mock()
    samples(b2,105);samples(b2,113)
    with clock(113):
        c2.update_command_effect_monitor(c2.config_manager.get())
        assert c2._publish_signed_target(800,reason='NEW')==0
        c2._force_resend_signed_target(-700,'OLD')
        c2._publish_neutralization('STOP',force=True)
    assert not accepted_calls(b2)
    assert rows(cfg)==before
    assert s2.command_effect_category=='COMMAND_WRITE_UNRESOLVED'


def test_updates_same_incident_only_on_unknown_transition(tmp_path):
    c,s,cfg,b=configured(tmp_path); uncertain(c,b)
    before=rows(cfg); assert len(before)==1
    with clock(102):
        b.client.publish.return_value=SimpleNamespace(rc=None)
        c.update_command_effect_monitor(cfg)
    after=rows(cfg); assert len(after)==1 and after[0][0]==before[0][0]
    assert after[0][3]>before[0][3]
    with clock(103):c.update_command_effect_monitor(cfg)
    assert rows(cfg)==after


def test_failed_persist_does_not_clear_runtime_fence(tmp_path):
    c,s,cfg,b=configured(tmp_path)
    with patch.object(c._unresolved_incident_journal,'persist_unresolved_command_write',side_effect=sqlite3.OperationalError('private path')):
        uncertain(c,b)
    assert s.has_unresolved_write and s.command_unresolved_persistence=='DEGRADED'
    assert 'private path' not in s.command_effect_reason
    assert 'Vorfallpersistenz eingeschränkt' in s.command_effect_reason
    assert not s.command_effect_confirmed


def test_existing_corrupt_history_visible_and_no_active_replay(tmp_path):
    (tmp_path/'events.sqlite3').write_bytes(b'not sqlite')
    c,s,cfg,b=configured(tmp_path)
    assert s.command_unresolved_persistence=='DEGRADED'
    assert s.snapshot()['command_unresolved_write']['state']=='HISTORY_UNAVAILABLE'
    with clock(101): assert c._publish_signed_target(900,reason='NEW')==0
    assert not accepted_calls(b)


def test_journal_never_closes_prior_effect_incident_on_uncertainty(tmp_path):
    c,s,cfg,b=configured(tmp_path)
    j=OperationalEventJournal(lambda:cfg,s)
    conn=j._connect()
    try:
        j._add(conn,'command_effect','error','old mismatch','old',dedupe_key='command_effect',open_event=True)
        uncertain(c,b)
        j._observe(conn,s.snapshot())
        assert conn.execute("SELECT status FROM operational_events WHERE event_type='command_effect'").fetchall()==[('open',)]
        assert conn.execute("SELECT status FROM operational_events WHERE event_type='command_write_unresolved'").fetchall()==[('open',)]
    finally:conn.close()
