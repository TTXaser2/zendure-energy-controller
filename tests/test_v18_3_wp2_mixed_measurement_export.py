# SPDX-License-Identifier: AGPL-3.0-or-later
"""C31/C33: actual CSV export across historical schema boundaries."""
import csv
import io
import json
import os
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
import pytest
from config_manager import ConfigManager
from state import ControllerState
from web_ui import create_app

TS = 1782001200000


def write_csv(path, fields, rows, delimiter=';'):
    with path.open('w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fields, delimiter=delimiter)
        writer.writeheader()
        writer.writerows(rows)


def export(tmp_path, paths, params=None):
    mgr = ConfigManager(str(tmp_path / 'config.json'))
    # No service lifespan or production paths: execute real read-only ASGI route.
    with patch('web_ui._measurement_csv_files', return_value=[str(p) for p in paths]), patch.object(mgr, 'get', return_value={'HEADLESS_MODE': False}):
        client = TestClient(create_app(mgr, ControllerState()))
        try:
            return client.get('/measurements/export.csv', params=params or {})
        finally:
            client.close()


def test_mixed_schema_export_retains_later_provenance_and_legacy_unknown(tmp_path):
    old = tmp_path / 'old.csv'; new = tmp_path / 'new.csv'
    write_csv(old, ['measurement_epoch_ms','zendure_soc_percent','zendure_actual_power_w'], [dict(measurement_epoch_ms=TS, zendure_soc_percent=63, zendure_actual_power_w=-200)], ',')
    fields=['measurement_epoch_ms','zendure_soc_percent','zendure_actual_power_w','zendure_soc_valid','zendure_soc_source','zendure_actual_power_valid','zendure_actual_power_source','diagnostic_json']
    data=json.dumps({'groups':['soc','headunit_power'],'value':'a;b,c'})
    write_csv(new, fields, [dict(measurement_epoch_ms=TS+1000, zendure_soc_percent=64, zendure_actual_power_w=0,zendure_soc_valid='1',zendure_soc_source='LOCAL_API',zendure_actual_power_valid='0',zendure_actual_power_source='MQTT',diagnostic_json=data)])
    before = [p.read_bytes() for p in (old,new)]
    result=export(tmp_path,[old,new]);assert result.status_code==200
    reader=csv.DictReader(io.StringIO(result.text),delimiter=';');rows=list(reader)
    assert reader.fieldnames==fields
    assert rows[0]['zendure_soc_valid']==rows[0]['zendure_soc_source']==rows[0]['zendure_actual_power_valid']==''
    assert rows[1]['zendure_soc_valid']=='1' and rows[1]['zendure_soc_source']=='LOCAL_API'
    assert rows[1]['zendure_actual_power_valid']=='0' and rows[1]['zendure_actual_power_source']=='MQTT'
    assert rows[1]['zendure_actual_power_w']=='0' and rows[1]['diagnostic_json']==data
    assert [p.read_bytes() for p in (old,new)]==before
    assert result.headers['content-disposition']=='attachment; filename=zec_measurements_export.csv'


def test_legacy_semicolon_header_not_determined_by_json_content(tmp_path):
    path=tmp_path/'extended.csv'
    data=json.dumps({'observations':list(range(300))})
    write_csv(path,['measurement_epoch_ms','diagnostic_json'],[dict(measurement_epoch_ms=TS,diagnostic_json=data)])
    result=export(tmp_path,[path]);assert result.status_code==200
    assert list(csv.DictReader(io.StringIO(result.text),delimiter=';'))==[{'measurement_epoch_ms':str(TS),'diagnostic_json':data}]


def test_same_schema_export_preserves_header_values_and_order(tmp_path):
    path=tmp_path/'old.csv'; fields=['measurement_epoch_ms','soc','soc_valid']
    write_csv(path,fields,[dict(measurement_epoch_ms=TS,soc=0,soc_valid=0),dict(measurement_epoch_ms=TS+1000,soc=0,soc_valid='')])
    response=export(tmp_path,[path]);assert response.status_code==200
    reader=csv.DictReader(io.StringIO(response.text),delimiter=';');assert reader.fieldnames==fields
    assert [r['soc_valid'] for r in reader]==['0','']


def test_no_rows_still_returns_404(tmp_path):
    path=tmp_path/'empty.csv';write_csv(path,['measurement_epoch_ms','soc'],[])
    assert export(tmp_path,[path]).status_code==404


def test_date_filter_and_no_row_schema_do_not_invent_values(tmp_path):
    from datetime import datetime
    old = tmp_path/'old.csv'; new = tmp_path/'new.csv'; empty = tmp_path/'empty.csv'
    write_csv(old, ['measurement_epoch_ms','soc'], [dict(measurement_epoch_ms=TS,soc=50)])
    write_csv(new, ['measurement_epoch_ms','soc','soc_valid','zendure_soc_source'], [dict(measurement_epoch_ms=TS+1000,soc=51,soc_valid=0,zendure_soc_source='MQTT')])
    write_csv(empty, ['measurement_epoch_ms','soc','future_optional_column'], [])
    start = datetime.fromtimestamp((TS+1000)/1000).isoformat()
    result = export(tmp_path,[old,new,empty],{'start':start});assert result.status_code==200
    rows=list(csv.DictReader(io.StringIO(result.text),delimiter=';'))
    assert rows==[{'measurement_epoch_ms':str(TS+1000),'soc':'51','soc_valid':'0','zendure_soc_source':'MQTT','future_optional_column':''}]


def test_chunk_iterator_is_lazy_and_does_not_materialize_history():
    from web_ui import _measurement_export_chunks, _MEASUREMENT_EXPORT_CHUNK_CHARS
    consumed = 0
    def history():
        nonlocal consumed
        for n in range(100_000):
            consumed += 1
            yield {'a':str(n),'b':'x'*100}
    rows = history()
    try:
        chunks = _measurement_export_chunks(['a','b'], {'a':'first','b':'value'},rows)
        first=next(chunks)
        assert 0 < consumed < 1000
        assert len(first) <= _MEASUREMENT_EXPORT_CHUNK_CHARS+256
        assert first.startswith('a;b\r\nfirst;value\r\n')
        chunks.close()
    finally:
        rows.close()


@pytest.mark.parametrize('disconnect_at',['start','body'])
def test_stream_disconnect_closes_preopened_row_iterator(disconnect_at):
    import asyncio
    from starlette.requests import ClientDisconnect
    from web_ui import _MeasurementExportResponse
    closed = []
    def rows():
        try:
            yield {'a':'first'}
            yield {'a':'second'}
        finally:
            closed.append(True)
    iterator = rows();first=next(iterator)
    response = _MeasurementExportResponse(['a'],first,iterator)
    async def send(message):
        if message['type'] == f'http.response.{disconnect_at}':
            raise OSError('synthetic disconnect')
    async def receive():
        raise AssertionError('not used in ASGI 2.4')
    with pytest.raises(ClientDisconnect):
        asyncio.run(response({'type':'http','asgi':{'spec_version':'2.4'}},receive,send))
    assert closed == [True]


def test_changed_source_header_is_not_silently_reinterpreted(tmp_path):
    from web_ui import _measurement_export_schema,_measurement_export_rows
    p=tmp_path/'change.csv'
    write_csv(p,['measurement_epoch_ms','soc'],[dict(measurement_epoch_ms=TS,soc=50)])
    schemas,fields=_measurement_export_schema([str(p)])
    write_csv(p,['measurement_epoch_ms','source'],[dict(measurement_epoch_ms=TS,source='MQTT')])
    with pytest.raises(RuntimeError,match='MEASUREMENT_EXPORT_SOURCE_HEADER_CHANGED'):
        list(_measurement_export_rows(schemas,None,None))
