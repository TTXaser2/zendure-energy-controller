"""Selective rollback CSV rescue never grants cleanup or mutates production."""
import fcntl
import hashlib
import os
from pathlib import Path
import subprocess
import sys

import pytest
from tools import deployment_contract as dc

NAME = 'zendure_measurements_v4_20261201T124802Z.csv'
DATA = b'schema_version;timestamp_utc;grid_power_w\n4;2026-12-01T12:48:02Z;0\n'
DIGEST = hashlib.sha256(DATA).hexdigest()


@pytest.fixture
def trees(tmp_path):
    target = tmp_path / 'opt/zendure-controller'
    stage = target.parent / '.zec-rollback.hQPbXCr2'
    source = stage / 'failed-tree/logs'
    active = target / 'logs'
    output = tmp_path / 'rescue'
    source.mkdir(parents=True)
    active.mkdir(parents=True)
    output.mkdir(mode=0o700)
    (source / NAME).write_bytes(DATA)
    (source / 'zec_measurements.sqlite3').write_bytes(b'never read')
    return target, stage, source, active, output


def run(trees, **kwargs):
    target, stage, _, _, _ = trees
    return dc.rollback_csv_recovery(**dict(target=target, stage=stage, name=NAME, **kwargs))


def test_missing_preview_and_exact_extraction(trees):
    target, stage, source, active, output = trees
    report = run(trees)
    assert report['ok'] and report['disposition'] == 'MISSING_FROM_ACTIVE'
    assert report['source_sha256'] == DIGEST
    assert not list(active.iterdir()) and not list(output.iterdir())
    result = run(trees, destination=output, expected_sha256=DIGEST)
    assert result['ok'] and result['disposition'] == 'EXTRACTED_FOR_REVIEW'
    assert (output / NAME).read_bytes() == DATA
    assert (output / NAME).stat().st_mode & 0o777 == 0o600
    assert (source / NAME).read_bytes() == DATA and not list(active.iterdir())
    assert not result['cleanup_authorized'] and not result['production_modified']
    assert sorted(p.name for p in output.iterdir()) == [NAME]


@pytest.mark.parametrize('content,disposition', [(DATA, 'BYTE_IDENTICAL'), (b'x' * len(DATA), 'CONTENT_CONFLICT')])
def test_identical_and_conflicting_active_files_never_overwritten(trees, content, disposition):
    _, _, _, active, output = trees
    path = active / NAME
    path.write_bytes(content)
    assert run(trees)['disposition'] == disposition
    assert not run(trees, destination=output, expected_sha256=DIGEST)['ok']
    assert path.read_bytes() == content and not list(output.iterdir())


@pytest.mark.parametrize('expected', ['', 'a'*64])
def test_requires_matching_digest(trees, expected):
    assert not run(trees, destination=trees[-1], expected_sha256=expected)['ok']
    assert not list(trees[-1].iterdir())


def test_existing_output_cannot_be_replaced(trees):
    output = trees[-1]
    (output / NAME).write_bytes(b'keep')
    assert not run(trees, destination=output, expected_sha256=DIGEST)['ok']
    assert (output / NAME).read_bytes() == b'keep'
    assert list(output.iterdir()) == [output / NAME]


@pytest.mark.parametrize('location,kind', [('source','symlink'), ('source','hardlink'), ('source','fifo'), ('source','oversized'), ('active','symlink'), ('active','hardlink')])
def test_unsafe_input_rejected(trees, location, kind):
    _, _, source, active, output = trees
    path = (source if location == 'source' else active) / NAME
    if path.exists():
        path.unlink()
    other = output / 'outside'
    other.write_bytes(DATA)
    if kind == 'symlink':
        path.symlink_to(other)
    elif kind == 'hardlink':
        os.link(other, path)
    elif kind == 'fifo':
        os.mkfifo(path)
    else:
        with path.open('wb') as fh:
            fh.truncate(dc.ROLLBACK_CSV_LIMIT + 1)
    assert not run(trees)['ok']
    assert other.read_bytes() == DATA


def test_parent_lock_conflict(trees):
    fd = os.open(trees[0].parent, os.O_RDONLY | os.O_DIRECTORY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        assert not run(trees)['ok']
    finally:
        os.close(fd)


@pytest.mark.parametrize('kind', ['live', 'root', 'nonprivate', 'symlink'])
def test_destination_restrictions(trees, kind):
    target, stage, source, active, output = trees
    if kind == 'live':
        dest = active
    elif kind == 'root':
        dest = stage
    elif kind == 'nonprivate':
        output.chmod(0o755)
        dest = output
    else:
        dest = output.parent / 'alias'
        dest.symlink_to(output, target_is_directory=True)
    assert not run(trees, destination=dest, expected_sha256=DIGEST)['ok']
    assert not list(active.iterdir()) and not list(output.iterdir())


def test_cli_readonly_actual_invocation(trees):
    import json
    target, stage, _, active, output = trees
    tool = Path(dc.__file__)
    result = subprocess.run([sys.executable, str(tool), 'rollback-csv-recovery', '--target', str(target),
                             '--stage', str(stage), '--name', NAME, '--json'], capture_output=True, text=True, timeout=10)
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)['source_sha256'] == DIGEST
    assert not list(active.iterdir()) and not list(output.iterdir())


def test_no_traversal_or_wrong_root(trees):
    target, stage, *_ = trees
    assert not dc.rollback_csv_recovery(target=target, stage=stage, name='../'+NAME)['ok']
    assert not dc.rollback_csv_recovery(target=target, stage=target, name=NAME)['ok']


def test_mount_aliases_rejected(trees, monkeypatch):
    import io
    import builtins
    target, stage, _, _, output = trees
    original_open = builtins.open
    def mounted(path, *args, **kwargs):
        if str(path) == '/proc/self/mountinfo':
            return io.StringIO(f'50 20 8:1 /opt {output.parent} rw - ext4 /dev/x rw\n')
        return original_open(path, *args, **kwargs)
    monkeypatch.setattr(builtins, 'open', mounted)
    assert not run(trees, destination=output, expected_sha256=DIGEST)['ok']
    assert not list(output.iterdir())


def test_source_changed_during_extraction(trees, monkeypatch):
    source, output = trees[2], trees[-1]
    original_fsync = os.fsync
    def mutate(fd):
        original_fsync(fd)
        (source / NAME).write_bytes(DATA + b'new')
    monkeypatch.setattr(os, 'fsync', mutate)
    assert not run(trees, destination=output, expected_sha256=DIGEST)['ok']
    assert not list(output.iterdir())
