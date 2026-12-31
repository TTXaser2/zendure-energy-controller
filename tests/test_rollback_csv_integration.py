"""One exact offline raw V4 file and manifest entry, no SQLite backfill."""
import csv
import hashlib
import io
import json
from pathlib import Path

import pytest
from measurement_v4_contract import header_for_profile, header_hash
from tools import deployment_contract as dc

NAME = 'zendure_measurements_v4_20261201T124802Z.csv'
MANIFEST = 'zec_measurement_manifest.json'
SNAPSHOTS = 'zec_config_snapshots.json'


def write_json(path, value):
    path.write_text(json.dumps(value), encoding='utf-8')


@pytest.fixture
def data_fixture(tmp_path, monkeypatch):
    target = tmp_path/'opt/zendure-controller'
    stage = target.parent/'.zec-rollback.hQPbXCr2'
    source = stage/'failed-tree/logs'
    active = target/'logs'
    source.mkdir(parents=True)
    active.mkdir(parents=True)
    (target/'zendure_controller.instance.lock').write_text('keep original owner lock')
    (target/'.zec_command_continuity.json').write_text('must be preserved, no activation')
    fields = header_for_profile('standard')
    stream = io.StringIO(newline='')
    writer = csv.DictWriter(stream, fieldnames=fields, delimiter=';')
    writer.writeheader()
    for epoch in (1796129282000, 1796129285000):
        writer.writerow(dict(schema_version='4', measurement_epoch_ms=epoch,
                             config_control_hash='fixture-hash'))
    raw = stream.getvalue().encode('utf-8')
    (source/NAME).write_bytes(raw)
    (source/NAME).chmod(0o640)
    entry = dict(measurement_file_id='mf_fixture', logical_stream_id='ls_fixture',
                 schema_version=4, file_role='primary_measurement', profile='standard',
                 file_name=NAME, relative_path=NAME, header_hash=header_hash(fields),
                 row_count=2, first_measurement_epoch_ms=1796129282000,
                 last_measurement_epoch_ms=1796129285000, closed_time_utc='2026-12-01T12:48:06Z')
    other = dict(entry, file_name='unrelated.csv', relative_path='unrelated.csv',
                 measurement_file_id='mf_other')
    write_json(source/MANIFEST, dict(schema_version=4, files=[entry]))
    write_json(active/MANIFEST, dict(schema_version=4, files=[other], custom='preserved'))
    (active/MANIFEST).chmod(0o640)
    write_json(active/SNAPSHOTS, dict(schema_version=4, snapshots=[{'config_control_hash':'fixture-hash'}]))
    (active/'zec_measurements.sqlite3').write_bytes(b'not accessed')
    (active/'zec_runtime_events.jsonl').write_bytes(b'not accessed')
    monkeypatch.setattr(dc, '_verify_recovery_units_stopped', lambda: None)
    return target, stage, source, active, raw, entry, other


def run(fixture, **kwargs):
    target, stage, source, active, raw, entry, other = fixture
    return dc.rollback_csv_recovery(**dict(target=target, stage=stage, name=NAME,
            expected_sha256=hashlib.sha256(raw).hexdigest(), integrate=True, **kwargs))


def test_real_file_and_manifest_append_preserves_every_other_data_file(data_fixture):
    target, stage, source, active, raw, entry, other = data_fixture
    before = {p.name:p.read_bytes() for p in active.iterdir() if p.name != MANIFEST}
    result = run(data_fixture)
    assert result['ok'], result
    assert result['disposition']=='RAW_AND_MANIFEST_INTEGRATED'
    assert result['production_modified'] and not result['cleanup_authorized']
    assert not result['sqlite_modified'] and not result['journal_modified']
    assert (source/NAME).read_bytes() == (active/NAME).read_bytes() == raw
    assert (active/NAME).stat().st_mtime_ns == (source/NAME).stat().st_mtime_ns
    assert (active/NAME).stat().st_mode & 0o777 == 0o640
    assert json.loads((active/MANIFEST).read_text()) == dict(schema_version=4, files=[other,entry], custom='preserved')
    for name,value in before.items():
        assert (active/name).read_bytes() == value
    assert (target/'.zec_command_continuity.json').read_text() == 'must be preserved, no activation'
    manifest_before = (active/MANIFEST).read_bytes()
    inode_before = (active/NAME).stat().st_ino
    repeat = run(data_fixture)
    assert repeat['ok'] and repeat['disposition']=='ALREADY_INTEGRATED' and not repeat['production_modified']
    assert (active/NAME).stat().st_ino == inode_before
    assert (active/MANIFEST).read_bytes() == manifest_before


@pytest.mark.parametrize('fault', ['missing_config', 'missing_entry', 'wrong_count', 'wrong_header',
                                  'ambiguous_id', 'manifest_conflict', 'raw_conflict',
                                  'nonfinite_metadata', 'active_unit', 'bad_sha'])
def test_integration_conflicts_block_before_any_mutation(data_fixture, monkeypatch, fault):
    target, stage, source, active, raw, entry, other = data_fixture
    if fault == 'missing_config':
        write_json(active/SNAPSHOTS, dict(schema_version=4,snapshots=[]))
    elif fault == 'missing_entry':
        write_json(source/MANIFEST, dict(schema_version=4,files=[]))
    elif fault in ('wrong_count','wrong_header'):
        bad = dict(entry, **({'row_count':3} if fault=='wrong_count' else {'header_hash':'wrong'}))
        write_json(source/MANIFEST, dict(schema_version=4,files=[bad]))
    elif fault == 'ambiguous_id':
        write_json(source/MANIFEST, dict(schema_version=4,files=[entry,dict(other,measurement_file_id=entry['measurement_file_id'])]))
    elif fault == 'manifest_conflict':
        write_json(active/MANIFEST, dict(schema_version=4,files=[dict(entry,row_count=1)]))
    elif fault == 'raw_conflict':
        (active/NAME).write_bytes(b'other contents')
    elif fault == 'nonfinite_metadata':
        write_json(active/MANIFEST, dict(schema_version=4,files=[other],invalid=float('nan')))
    elif fault == 'active_unit':
        def fail():
            raise ValueError('active unit fixture')
        monkeypatch.setattr(dc, '_verify_recovery_units_stopped', fail)
    before = {p.name:p.read_bytes() for p in active.iterdir()}
    result = (dc.rollback_csv_recovery(target=target,stage=stage,name=NAME,integrate=True,expected_sha256='0'*64)
              if fault == 'bad_sha' else run(data_fixture))
    assert not result['ok'] and not result['production_modified'], result
    assert {p.name:p.read_bytes() for p in active.iterdir()} == before
    assert (source/NAME).read_bytes() == raw


def test_interruption_after_raw_publication_can_complete_manifest(data_fixture, monkeypatch):
    target, stage, source, active, raw, entry, other = data_fixture
    before = (active/MANIFEST).read_bytes()
    replace = dc.os.replace
    def fail(*args, **kwargs):
        raise OSError('fixture manifest replacement failure')
    monkeypatch.setattr(dc.os, 'replace', fail)
    result = run(data_fixture)
    assert not result['ok'] and result['production_modified']
    assert result['disposition'] == 'RAW_PRESENT_MANIFEST_PENDING'
    assert (active/NAME).read_bytes() == raw and (active/MANIFEST).read_bytes() == before
    assert (source/NAME).read_bytes() == raw
    monkeypatch.setattr(dc.os, 'replace', replace)
    assert run(data_fixture)['ok']
    assert json.loads((active/MANIFEST).read_text())['files'] == [other,entry]
