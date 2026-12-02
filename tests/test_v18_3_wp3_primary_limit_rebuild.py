import hashlib
import json
import sqlite3
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest
from graph_primary_limit_history import LimitObservation,copy_primary_limit_history,query_primary_limits
from graph_core_v3 import connect_graph_core
from graph_core_v3_live import GraphCoreV3LiveSession
from graph_evidence import purge_highres
from tools.rebuild_graph_core_v3 import rebuild
from tests.test_v14_graph_evidence_retention_wp5 import _row,_write_v4

START=1_782_000_700_000
MIN=LimitObservation(19,'MODBUS_DISCHARGE_FLOOR','a'*64,1_000_000_000,60_000_000_000)
MAX=LimitObservation(90,'DISPLAY_CONFIG','b'*64)

def live(path):
    conn=connect_graph_core(path)
    rows=[dict(_row(START+i*3000,i+1),measurement_monotonic_ns=(i+1)*3_000_000_000,
               _graph_primary_limits=(MIN,MAX,8000)) for i in range(2)]
    GraphCoreV3LiveSession(run_id=2**62+123).write_batch(conn,str(path),rows)
    return conn

def test_rebuild_twice_copies_prospective_history_and_retention_without_resurrection(tmp_path):
    old=tmp_path/'old.sqlite3';conn=live(old)
    try:
        before=query_primary_limits(conn,[START,START+3000]);assert before['limits']['MIN'][0]['value_percent']==19
        purge_highres(conn,from_ms=START,to_ms=START+3000,operation_id='a5-retention',reason='TEST')
    finally:conn.close()
    source=tmp_path/'v4.csv';_write_v4(source,[_row(START),_row(START+3000,2)])
    checksum=hashlib.sha256(old.read_bytes()).hexdigest()
    for i in range(2):
        dest=tmp_path/f'rebuild{i}.sqlite3'
        report=rebuild([source],dest,legacy_db=old,reset=True,progress_every=0)
        assert report['legacy_primary_limit_rows_copied']==2
        with sqlite3.connect(dest) as db:
            assert query_primary_limits(db,[START,START+3000])==before
            assert db.execute('SELECT COUNT(*) FROM measurement_raw').fetchone()[0]==0
            assert db.execute('SELECT DISTINCT continuity_open FROM primary_limit_intervals').fetchall()==[(0,)]
            assert db.execute('SELECT DISTINCT run_id FROM primary_limit_intervals').fetchall()==[(2**62+123,)]
            assert copy_primary_limit_history(old,db)==2
            assert db.execute('SELECT count(*) FROM primary_limit_intervals').fetchone()[0]==2
        db.close()
    assert hashlib.sha256(old.read_bytes()).hexdigest()==checksum

def test_legacy_rebuild_does_not_infer_primary_limits_and_source_is_safe(tmp_path):
    src=tmp_path/'legacy.csv';row=dict(_row(START),primary_discharge_floor_soc_percent=19,primary_discharge_floor_valid=True)
    _write_v4(src,[row]);dest=tmp_path/'legacy.sqlite3'
    result=rebuild([src],dest,progress_every=0);assert result['legacy_primary_limit_rows_copied']==0
    db=sqlite3.connect(dest)
    try:assert query_primary_limits(db,[START])['limits']=={'MIN':[None],'MAX':[None]}
    finally:db.close()
    before=hashlib.sha256(dest.read_bytes()).hexdigest()
    with pytest.raises(ValueError,match='REBUILD_OUTPUT_IS_LEGACY_SOURCE'):rebuild([src],dest,legacy_db=dest,reset=True,progress_every=0)
    assert hashlib.sha256(dest.read_bytes()).hexdigest()==before

def test_wal_live_measurement_backup_contains_a5_committed_data(tmp_path):
    target=tmp_path/'install';target.mkdir();out=tmp_path/'out';dbpath=target/'logs'/'graph.sqlite3';dbpath.parent.mkdir()
    (target/'config.json').write_text(json.dumps({'MEASUREMENT_DB_PATH':'logs/graph.sqlite3'}))
    conn=live(dbpath)
    try:
        assert Path(str(dbpath)+'-wal').exists()
        cmd=[sys.executable,str(Path(__file__).resolve().parents[1]/'tools/backup_zec_user_data.py'),'--target',str(target),'--output-dir',str(out),'--include-measurement-data']
        result=subprocess.run(cmd,capture_output=True,text=True,check=True)
        manifest=json.loads(result.stdout);entry=next(e for e in manifest['files'] if e['archive_path']=='install-root/logs/graph.sqlite3')
        assert entry['backup_method']=='sqlite3_online_backup'
        with tarfile.open(manifest['archive']) as archive:
            assert not any(n.endswith(('graph.sqlite3-wal','graph.sqlite3-shm')) for n in archive.getnames())
            with archive.extractfile(entry['archive_path']) as f:data=f.read()
        assert hashlib.sha256(data).hexdigest()==entry['sha256']
        restored=tmp_path/'restored.sqlite3';restored.write_bytes(data);db=sqlite3.connect(restored)
        try:assert query_primary_limits(db,[START])['limits']['MIN'][0]['value_percent']==19
        finally:db.close()
    finally:conn.close()
