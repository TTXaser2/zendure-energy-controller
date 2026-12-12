# SPDX-License-Identifier: AGPL-3.0-or-later
"""Private diagnostic continuity is not positive authority or a command fence."""
from contextlib import closing
from dataclasses import replace
import json
from pathlib import Path
import tarfile
from types import SimpleNamespace
import pytest
from operational_events import OperationalEventJournal
from protection_history_anchor import ProtectionHistoryAnchor, NAME, ID, key_for
from tests.test_p0_protection_omission_history import sample, rows, live_http, clock
from tools import backup_zec_user_data as backup, deployment_contract as deployment
from tools import package_composition as composition, publication_tree_contract as publication


def owner(tmp_path):
    cfg = {'OPERATIONAL_EVENTS_DB_PATH': str(tmp_path/'old.sqlite3')}
    state = SimpleNamespace(instance_owner_lock_path=str(tmp_path/'owner.lock'))
    return cfg, state, OperationalEventJournal(lambda: cfg, state)


def test_original_open_history_rehydrated_after_restart_and_path_switch(tmp_path):
    cfg, state, j = owner(tmp_path)
    with closing(j._connect()) as db:
        j._sync_protection_anchor(db)
        j._record_protection_entry(db, sample())
        previous = rows(db)[0]
    path = tmp_path/NAME
    assert path.stat().st_mode & 0o777 == 0o600
    original_bytes = path.read_bytes()
    cfg['OPERATIONAL_EVENTS_DB_PATH'] = str(tmp_path/'new.sqlite3')
    j = OperationalEventJournal(lambda: cfg, state)
    with closing(j._connect()) as db:
        j._sync_protection_anchor(db)
        new = rows(db)[0]
        assert new[1:] == previous[1:]
        assert new[4]['initial_soc'] == 11 and new[4]['incident_reserve_soc'] == 40
        assert new[4]['command_authority_confirmed'] is False
        assert not j._protection_recovery_candidates
        j._record_protection_entry(db, sample(stamp=200, soc=12))
        assert rows(db) == [new]
    assert path.read_bytes() == original_bytes


def test_legacy_open_adoption_preserves_initial_observation_and_progress(tmp_path):
    cfg, state, j = owner(tmp_path)
    legacy = OperationalEventJournal(lambda:cfg, None)
    with closing(legacy._connect()) as db:
        legacy._observe_protection_omission(db,sample())
        legacy._observe_protection_omission(db,sample(stamp=104,soc=9))
        before=rows(db)[0][4]
        assert ID not in before
        j._sync_protection_anchor(db)
        after=rows(db)[0][4]
        assert {k:v for k,v in after.items() if k != ID} == before
        assert j._owner_protection_anchor().records()[key_for(after)][ID] == after[ID]


def test_closure_on_replacement_path_not_reopened_in_old_db(tmp_path):
    cfg, state, j = owner(tmp_path)
    old = cfg['OPERATIONAL_EVENTS_DB_PATH']
    with closing(j._connect()) as db:
        j._sync_protection_anchor(db)
        j._record_protection_entry(db, sample())
        old_identity = rows(db)[0][4][ID]
    cfg['OPERATIONAL_EVENTS_DB_PATH'] = str(tmp_path/'new.sqlite3')
    with closing(j._connect()) as db:
        j._sync_protection_anchor(db)
        j._observe_protection_omission(db,sample(stamp=105,soc=45,unfulfilled=False))
        assert rows(db)[0][1]=='open'
        j._observe_protection_omission(db,sample(stamp=109,soc=45,unfulfilled=False))
        assert rows(db)[0][1]=='resolved'
    a=j._owner_protection_anchor()
    assert not a.records() and old_identity in a.closed_records()
    cfg['OPERATIONAL_EVENTS_DB_PATH']=old
    j=OperationalEventJournal(lambda:cfg,state)
    with closing(j._connect()) as db:
        j._sync_protection_anchor(db)
        result=rows(db)
        assert len(result)==1 and result[0][1]=='resolved' and result[0][4][ID]==old_identity
        j._record_protection_entry(db,sample(stamp=120))
        assert rows(db)[1][1]=='open' and rows(db)[1][4][ID]!=old_identity
    # Retention: do not recreate an absent closed row in a third DB.
    cfg['OPERATIONAL_EVENTS_DB_PATH']=str(tmp_path/'third.sqlite3')
    with closing(j._connect()) as db:
        j._sync_protection_anchor(db)
        assert len(rows(db))==1 and rows(db)[0][1]=='open' and rows(db)[0][4][ID]!=old_identity


def test_sql_closure_before_anchor_failure_reconciled_without_duplicate(tmp_path,monkeypatch):
    cfg,state,j=owner(tmp_path)
    with closing(j._connect()) as db:
        j._sync_protection_anchor(db)
        j._record_protection_entry(db,sample())
        a=j._owner_protection_anchor()
        monkeypatch.setattr(a,'retire',lambda values: (_ for _ in ()).throw(OSError('synthetic')))
        j._observe_protection_omission(db,sample(stamp=105,soc=45,unfulfilled=False))
        with pytest.raises(OSError):
            j._observe_protection_omission(db,sample(stamp=109,soc=45,unfulfilled=False))
        assert rows(db)[0][1]=='resolved' and a.records()
    j=OperationalEventJournal(lambda:cfg,state)
    with closing(j._connect()) as db:
        j._sync_protection_anchor(db)
        assert len(rows(db))==1 and rows(db)[0][1]=='resolved'
        assert not j._owner_protection_anchor().records()


def test_anchor_corruption_retains_ordinary_sql_and_pending_without_commands(tmp_path):
    c,s,cfg,b,r=live_http(tmp_path)
    s.instance_owner_lock_path=str(tmp_path/'owner.lock')
    path=tmp_path/NAME; path.write_bytes(b'broken'); path.chmod(0o600)
    j=OperationalEventJournal(lambda:cfg,s)
    with closing(j._connect()) as db, clock(100):
        j._observe_protection_worker(db)
        assert len(rows(db))==1
        assert s.pending_protection_incident_entries()
        assert s.protection_incident_persistence=='DEGRADED'
    assert path.read_bytes()==b'broken' and b.client.publish.call_count==0
    assert not (tmp_path/'.zec_command_continuity.json').exists()


def test_sql_outage_retains_all_pending_originals_independently(tmp_path,monkeypatch):
    c,s,cfg,b,r=live_http(tmp_path)
    s.instance_owner_lock_path=str(tmp_path/'owner.lock')
    with s.lock:
        first=s.pending_protection_incident_entries()[0]
        for reserve in range(41,52):
            entry=replace(first,reserve_soc=reserve)
            s._protection_pending_incidents[(entry.device_binding,reserve)]=entry
    j=OperationalEventJournal(lambda:cfg,s)
    monkeypatch.setattr(j,'_connect',lambda **kw: (_ for _ in ()).throw(OSError('synthetic')))
    assert not j.finalize_owner_protection_history()
    assert len(ProtectionHistoryAnchor(s.instance_owner_lock_path).load())==12
    assert len(s.pending_protection_incident_entries(limit=128))==12
    assert s.protection_incident_persistence=='DEGRADED'
    assert b.client.publish.call_count==0
    # independent process-like journal object, no pending memory required
    cfg['OPERATIONAL_EVENTS_DB_PATH']=str(tmp_path/'replacement.sqlite3')
    j=OperationalEventJournal(lambda:cfg,SimpleNamespace(instance_owner_lock_path=s.instance_owner_lock_path))
    with closing(j._connect()) as db:
        j._sync_protection_anchor(db)
        assert len(rows(db))==12


def test_failed_directory_fsync_not_acknowledged_and_corrupt_reload_not_overwritten(tmp_path,monkeypatch):
    cfg,state,j=owner(tmp_path); a=j._owner_protection_anchor()
    values=j._original_protection_values(sample())
    original_sync=a._sync_directory
    monkeypatch.setattr(a,'_sync_directory',lambda: (_ for _ in ()).throw(OSError('synthetic')))
    with pytest.raises(OSError): a.ensure(values)
    with pytest.raises(OSError): a.ensure(values)
    monkeypatch.setattr(a,'_sync_directory',original_sync)
    result=a.ensure(values)
    assert result[ID]
    a.path.write_bytes(b'corrupt')
    with pytest.raises(ValueError): a.load()
    with pytest.raises(ValueError): a.ensure(j._original_protection_values(sample(reserve=41)))
    assert a.path.read_bytes()==b'corrupt'


def test_missing_previously_present_anchor_is_not_empty(tmp_path):
    cfg,state,j=owner(tmp_path); a=j._owner_protection_anchor()
    a.ensure(j._original_protection_values(sample()))
    a.path.unlink()  # isolated fault injection only
    with pytest.raises(ValueError,match='Previously present'): a.load()
    with pytest.raises(ValueError,match='Previously present'): a.ensure(j._original_protection_values(sample(reserve=41)))


def test_private_protection_backup_exact_and_mode(tmp_path):
    p=tmp_path/NAME; raw=b'x'*5000; p.write_bytes(raw); p.chmod(0o600)
    assert p in backup.candidates(tmp_path,False)
    with tarfile.open(tmp_path/'archive.tar','w') as archive:
        report=backup.snapshot_command_marker(p,archive,NAME)
    with tarfile.open(tmp_path/'archive.tar') as archive:
        assert archive.extractfile(NAME).read()==raw and archive.getmember(NAME).mode==0o600
    assert report['size']==len(raw)


@pytest.mark.parametrize('name',[NAME,'nested/'+NAME.upper()+'.tmp'])
def test_private_protection_release_exclusion(tmp_path,name):
    import hashlib
    p=tmp_path/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b'private')
    assert deployment._release_path_reason(name)=='PRIVATE_PROTECTION_HISTORY'
    with pytest.raises(composition.CompositionError,match='PRIVATE_PROTECTION_HISTORY'):
        composition.inventory(tmp_path)
    reviewed={name:{'sha256':hashlib.sha256(b'private').hexdigest(),'size':7,'mode':'100644','reason':'bad'}}
    with pytest.raises(publication.PublicationContractError,match='PRIVATE_PROTECTION_HISTORY'):
        publication.local_public_inventory(tmp_path,reviewed)


def test_real_worker_retries_unavailable_sql_and_rehydrates_on_live_switch(tmp_path):
    import time
    import sqlite3
    from state import ControllerState
    state=ControllerState()
    state.instance_owner_lock_path=str(tmp_path/'owner.lock')
    original=sample()
    with state.lock:
        state._protection_pending_incidents[(original.device_binding,original.reserve_soc)]=original
    # A missing parent isn't sufficient: SQLite creates it. A regular file
    # where a directory is expected provides a deterministic storage outage.
    blocked=tmp_path/'blocked'; blocked.write_bytes(b'not a directory')
    cfg={'OPERATIONAL_EVENTS_DB_PATH':str(blocked/'journal.sqlite3')}
    j=OperationalEventJournal(lambda:cfg,state)
    def wait_for(predicate):
        deadline=time.monotonic()+8
        while time.monotonic()<deadline:
            if predicate(): return
            time.sleep(.025)
        pytest.fail('worker condition not reached')
    j.start()
    try:
        wait_for(lambda: (tmp_path/NAME).is_file() and state.protection_incident_persistence=='DEGRADED')
        assert state.pending_protection_incident_entries()==(original,)
        cfg['OPERATIONAL_EVENTS_DB_PATH']=str(tmp_path/'good.sqlite3')
        wait_for(lambda: state.protection_incident_persistence=='AVAILABLE' and not state.pending_protection_incident_entries())
        with closing(sqlite3.connect(cfg['OPERATIONAL_EVENTS_DB_PATH'])) as db:
            initial=rows(db)[0]
        cfg['OPERATIONAL_EVENTS_DB_PATH']=str(tmp_path/'replacement.sqlite3')
        def restored():
            if not Path(cfg['OPERATIONAL_EVENTS_DB_PATH']).exists(): return False
            try:
                with closing(sqlite3.connect(cfg['OPERATIONAL_EVENTS_DB_PATH'],timeout=.1)) as db:
                    return bool(rows(db))
            except sqlite3.Error: return False
        wait_for(restored)
        with closing(sqlite3.connect(cfg['OPERATIONAL_EVENTS_DB_PATH'])) as db:
            assert rows(db)[0][1:]==initial[1:]
    finally:
        j.stop()
    assert j._thread is None


def test_shutdown_with_corrupt_anchor_still_keeps_sql_evidence(tmp_path):
    c,s,cfg,b,r=live_http(tmp_path)
    s.instance_owner_lock_path=str(tmp_path/'owner.lock')
    p=tmp_path/NAME;p.write_bytes(b'corrupt');p.chmod(0o600)
    j=OperationalEventJournal(lambda:cfg,s)
    assert not j.finalize_owner_protection_history()
    with closing(j._connect()) as db:
        assert len(rows(db))==1 and rows(db)[0][1]=='open'
    assert s.pending_protection_incident_entries()
    assert p.read_bytes()==b'corrupt'
    assert b.client.publish.call_count==0
