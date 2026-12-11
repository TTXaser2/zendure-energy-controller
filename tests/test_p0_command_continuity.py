# SPDX-License-Identifier: AGPL-3.0-or-later
"""D06/D09: preserve recognized negative evidence across measurement paths."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3
from unittest.mock import patch

import pytest
from command_continuity import ANCHOR_NAME, CommandContinuityAnchor
from tests.test_p0_neutral_observation_span import clock
from tests.test_p0_unresolved_history import configured, uncertain, rows
from tests.test_v18_3_wp2_integrated_command_transport import setup, emit_mqtt, accepted_calls
from tools.deployment_contract import _release_path_reason


def owned(tmp_path, journal="events.sqlite3"):
    with clock(100):
        c,s,cfg,_,b,_=setup(preferred_http=False,grid=0)
        cfg['OPERATIONAL_EVENTS_DB_PATH']=str(tmp_path/journal)
        s.instance_owner_active=True
        s.instance_owner_lock_path=str(tmp_path/'owner.lock')
        c._initialize_unresolved_history()
        emit_mqtt(b,grid=0,input_limit=0)
    return c,s,cfg,b


def test_known_open_survives_missing_replacement_journal(tmp_path):
    c,s,cfg,b=owned(tmp_path); uncertain(c,b)
    assert s.command_unresolved_persistence=='PERSISTED'
    original=Path(cfg['OPERATIONAL_EVENTS_DB_PATH']).read_bytes()
    marker=tmp_path/ANCHOR_NAME
    assert marker.stat().st_mode & 0o777==0o600
    assert set(json.loads(marker.read_text()))=={'schema','state','binding_sha256','sha256'}
    c2,s2,cfg2,b2=owned(tmp_path,'replacement.sqlite3')
    assert s2.has_unresolved_write and s2.command_unresolved_write is None
    assert s2.command_unresolved_write_history['historical_only']
    assert 'journal_id' not in s2.command_unresolved_write_history
    assert 'open_incidents' not in s2.command_unresolved_write_history
    assert s2.command_last_dispatch_record is None
    assert c2._unresolved_history_binding==c._unresolved_binding_digest(s.command_unresolved_write.binding)
    b2.client.publish.reset_mock()
    with clock(101): assert c2._publish_signed_target(900,reason='NEW')==0
    assert not accepted_calls(b2)
    assert not Path(cfg2['OPERATIONAL_EVENTS_DB_PATH']).exists()
    assert Path(cfg['OPERATIONAL_EVENTS_DB_PATH']).read_bytes()==original


def test_legacy_adoption_and_healthy_start(tmp_path):
    c,s,cfg,b=owned(tmp_path)
    assert not s.has_unresolved_write and not (tmp_path/ANCHOR_NAME).exists()
    assert not Path(cfg['OPERATIONAL_EVENTS_DB_PATH']).exists()
    legacy,ls,lc,lb=configured(tmp_path); uncertain(legacy,lb)
    c2,s2,_,_=owned(tmp_path)
    assert s2.has_unresolved_write and (tmp_path/ANCHOR_NAME).exists()
    assert s2.command_unresolved_write_history['open_incidents']==1
    old=(tmp_path/ANCHOR_NAME).stat().st_mtime_ns
    c3,s3,_,_=owned(tmp_path)
    assert s3.has_unresolved_write and (tmp_path/ANCHOR_NAME).stat().st_mtime_ns==old


def test_marker_persisted_even_if_detailed_journal_fails(tmp_path):
    c,s,cfg,b=owned(tmp_path)
    with patch.object(c._unresolved_incident_journal,'persist_unresolved_command_write',side_effect=sqlite3.OperationalError()):
        uncertain(c,b)
    assert s.has_unresolved_write and s.command_unresolved_persistence=='DEGRADED'
    assert (tmp_path/ANCHOR_NAME).exists()
    c2,s2,_,_=owned(tmp_path,'replacement.sqlite3')
    assert s2.has_unresolved_write


def test_journal_persisted_even_if_marker_fails_and_retry(tmp_path):
    c,s,cfg,b=owned(tmp_path)
    with patch.object(c._unresolved_continuity_anchor,'record_open',side_effect=OSError()):
        uncertain(c,b)
    assert s.command_unresolved_persistence=='DEGRADED' and len(rows(cfg))==1
    assert not (tmp_path/ANCHOR_NAME).exists()
    with clock(106): c._mark_unresolved_write()
    assert s.command_unresolved_persistence=='PERSISTED' and len(rows(cfg))==1
    assert (tmp_path/ANCHOR_NAME).exists()


def test_conflicting_bindings_are_sticky_and_never_routed(tmp_path):
    anchor=CommandContinuityAnchor(tmp_path/'owner.lock')
    assert anchor.record_open('a'*64)=='a'*64
    assert anchor.record_open('b'*64) is None
    assert anchor.record_open('a'*64) is None
    c,s,_,b=owned(tmp_path)
    assert s.has_unresolved_write and c._unresolved_history_binding is None
    assert not s.command_unresolved_write_history['binding_consistent']
    b.client.publish.reset_mock()
    with clock(101): c._publish_neutralization('STOP',force=True)
    assert not accepted_calls(b)


@pytest.mark.parametrize('bad',['malformed','oversize','symlink','wrong_mode','checksum'])
def test_corruption_never_looks_empty_or_gets_overwritten(tmp_path,bad):
    p=tmp_path/ANCHOR_NAME
    if bad=='symlink':
        target=tmp_path/'target';target.write_text('{}');p.symlink_to(target)
    elif bad=='checksum':
        CommandContinuityAnchor(tmp_path/'owner.lock').record_open('a'*64)
        record=json.loads(p.read_text());record['binding_sha256']='b'*64;p.write_text(json.dumps(record))
    else:
        p.write_bytes(b'{' if bad!='oversize' else b' '*4097);p.chmod(0o644 if bad=='wrong_mode' else 0o600)
    before=p.read_bytes()
    c,s,_,b=owned(tmp_path)
    assert s.has_unresolved_write and s.command_unresolved_persistence=='DEGRADED'
    assert s.command_unresolved_write_history['state']=='HISTORY_UNAVAILABLE'
    assert c._unresolved_history_binding is None
    with pytest.raises((OSError,ValueError)): c._unresolved_continuity_anchor.record_open('c'*64)
    assert p.read_bytes()==before


def test_failed_directory_sync_retried_even_if_rename_succeeded(tmp_path):
    anchor=CommandContinuityAnchor(tmp_path/'owner.lock')
    with patch.object(anchor,'_sync_directory',side_effect=OSError()):
        with pytest.raises(OSError): anchor.record_open('a'*64)
    assert anchor.load()==(True,'a'*64)
    with patch.object(anchor,'_sync_directory',wraps=anchor._sync_directory) as sync:
        anchor.record_open('a'*64); anchor.record_open('a'*64)
        assert sync.call_count==1


def test_installer_preserves_and_release_gate_rejects_runtime_marker():
    source=Path('tools/install_zendure_controller.sh').read_text()
    assert "--exclude '.zec_command_continuity.json'" in source
    assert "--exclude '.zec_command_continuity.json.*'" in source
    assert _release_path_reason(ANCHOR_NAME)=='PRIVATE_COMMAND_CONTINUITY'
    assert _release_path_reason(ANCHOR_NAME+'.tmp')=='PRIVATE_COMMAND_CONTINUITY'
