# SPDX-License-Identifier: AGPL-3.0-or-later
"""C31/C33: legacy graph and inventory CSV consumers preserve source records."""
import csv
import json
import pytest
from datetime import datetime
from measurement_v4_contract import EXTENDED_HEADER
from web_ui import _read_csv_rows, _read_csv_tail_rows, _graph_point_from_row, _inventory_entry_from_scan

TS=1782001200000


def test_real_extended_header_tail_preserves_all_fields(tmp_path):
    p=tmp_path/'measurement.csv'
    row={k:'' for k in EXTENDED_HEADER}
    row.update(measurement_epoch_ms=str(TS), zendure_soc_percent='64', zendure_soc_valid='1', target_final_w='-230', zendure_actual_power_w='0', zendure_actual_power_valid='1', zendure_actual_power_source='ZENDURE_HTTP', zendure_soc_source='ZENDURE_MQTT')
    row[EXTENDED_HEADER[-1]]='late field evidence'
    with p.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,EXTENDED_HEADER,delimiter=';');w.writeheader();w.writerow(row)
    assert len(p.read_text(encoding='utf-8-sig').splitlines()[0])>4096
    rows=list(_read_csv_tail_rows(str(p),datetime.fromtimestamp(TS/1000),None))
    assert rows==[row]
    point=_graph_point_from_row(rows[0])
    assert point['soc_valid'] is True
    assert (point['zendure_actual_power_source'],point['zendure_soc_source'],point['zendure_actual_power_valid'])==('ZENDURE_HTTP','ZENDURE_MQTT',True)
    from tools.import_measurements_to_db import import_files
    from measurement_db import query_graph_points
    db=tmp_path/'legacy.sqlite3'
    assert import_files([p],db,batch_size=2,progress_every=0)['rows_imported']==1
    start=datetime.fromtimestamp(TS/1000)
    points,_=query_graph_points({'MEASUREMENT_DB_PATH':str(db)},start,start)
    assert (points[0]['zendure_actual_power_source'],points[0]['zendure_soc_source'],points[0]['zendure_actual_power_valid'])==('ZENDURE_HTTP','ZENDURE_MQTT',True)


def test_inventory_and_graph_reader_use_header_not_json(tmp_path):
    p=tmp_path/'measurement.csv';data=json.dumps(list(range(300)))
    with p.open('w',encoding='utf-8',newline='') as f:
        w=csv.writer(f,delimiter=';');w.writerow(['measurement_epoch_ms','diagnostic_json']);w.writerow([TS,data])
    expected={'measurement_epoch_ms':str(TS),'diagnostic_json':data}
    assert list(_read_csv_rows(str(p)))==[expected]
    assert list(_read_csv_tail_rows(str(p),None,None))==[expected]
    assert _inventory_entry_from_scan(str(p),100)['row_count']==1


def test_tail_byte_offset_inside_utf8_character(tmp_path):
    p=tmp_path/'measurement.csv'; header=b'measurement_epoch_ms;diagnostic\n'
    # First row is larger than the entire requested tail. Force its offset
    # to land on the second byte of a UTF-8 character; later row is complete.
    last=f'{TS+1000};fresh\n'.encode()
    old=f'{TS};'.encode()+('ä'*40000).encode()+b'\n'
    content=header+old+last
    cap=65536
    if content[len(content)-cap] != 0xa4:
        old=old[:-1]+b'x\n';content=header+old+last
    assert content[len(content)-cap]==0xa4
    p.write_bytes(content)
    assert list(_read_csv_tail_rows(str(p),None,None,cap,cap))==[{'measurement_epoch_ms':str(TS+1000),'diagnostic':'fresh'}]


def test_tail_exact_record_boundary_keeps_first_record(tmp_path):
    p=tmp_path/'measurement.csv'; header=b'measurement_epoch_ms;diagnostic\n'
    last=f'{TS};'.encode()+b'x'*(65536-len(f'{TS};'.encode())-1)+b'\n'
    assert len(last)==65536
    p.write_bytes(header+f'{TS-1000};old\n'.encode()+last)
    rows=list(_read_csv_tail_rows(str(p),None,None,65536,65536))
    assert len(rows)==1 and rows[0]['measurement_epoch_ms']==str(TS)


def test_tail_preserves_legacy_comma_and_explicit_zero(tmp_path):
    p=tmp_path/'measurement.csv';p.write_text(f'measurement_epoch_ms,soc,soc_valid\n{TS},0,0\n',encoding='utf-8')
    expected={'measurement_epoch_ms':str(TS),'soc':'0','soc_valid':'0'}
    assert list(_read_csv_rows(str(p)))==[expected]
    assert list(_read_csv_tail_rows(str(p),None,None))==[expected]


@pytest.mark.parametrize('delimiter', [';', ',', '\t'])
def test_legacy_import_and_reason_backfill_use_header_not_diagnostic_payload(tmp_path, delimiter):
    """Actual legacy import and reason extraction must agree on wide V4 rows."""
    import csv
    import json
    import sqlite3
    from contextlib import closing
    from tools.import_measurements_to_db import import_files
    from tools.backfill_measurement_reasons import iter_csv_points
    path = tmp_path / 'measurement.csv'
    with path.open('w', encoding='utf-8-sig', newline='') as f:
        writer = csv.writer(f, delimiter=delimiter)
        writer.writerow(['measurement_epoch_ms', 'zendure_soc_percent', 'zendure_soc_valid',
                         'control_reason', 'diagnostic_json'])
        writer.writerow([1782001200000, 60, '', 'UNKNOWN_QUALITY', json.dumps({'properties': ['a,b;c'] * 100})])
        writer.writerow([1782001260000, 61, 0, 'INVALID_QUALITY', '{}'])
        writer.writerow([1782001320000, 62, 1, 'VALID_QUALITY', '{}'])
    before = path.read_bytes()
    db = tmp_path / 'legacy.sqlite3'
    report = import_files([path], db, batch_size=2, progress_every=0)
    assert report['rows_seen'] == report['rows_imported'] == 3
    assert report['rows_skipped'] == 0
    with closing(sqlite3.connect(db)) as conn:
        assert conn.execute('SELECT soc_percent,soc_valid,control_reason FROM measurement_raw ORDER BY ts_ms').fetchall() == [
            (60.0, None, 'UNKNOWN_QUALITY'), (61.0, 0, 'INVALID_QUALITY'), (62.0, 1, 'VALID_QUALITY')]
    points = [point for _, point in iter_csv_points([path])]
    assert [point['soc_valid'] for point in points] == [None, 0, 1]
    assert [point['control_reason'] for point in points] == ['UNKNOWN_QUALITY', 'INVALID_QUALITY', 'VALID_QUALITY']
    assert path.read_bytes() == before
