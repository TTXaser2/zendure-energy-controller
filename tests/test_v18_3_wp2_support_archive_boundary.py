# SPDX-License-Identifier: AGPL-3.0-or-later
"""C34: no raw config, external links or partial public archive."""
import json
import os
import stat
import zipfile
from unittest.mock import patch

import pytest
from tools import zec_support_bundle as support


@pytest.mark.parametrize('kind', ['nested_config', 'symlink', 'hardlink', 'dirlink'])
def test_capture_inventory_rejects_unsafe_entries_before_redaction_or_zip(tmp_path, kind):
    work = tmp_path / 'capture.work'; work.mkdir(mode=0o700)
    outside = tmp_path / 'outside.txt'; outside.write_text('SYNTHETIC-PRIVATE-SECRET')
    (work / 'status.json').write_text(json.dumps({'battery_soc': 72, 'soc_valid': True}))
    if kind == 'nested_config':
        nested = work / 'nested'; nested.mkdir()
        (nested / 'config.json').write_text(json.dumps({'MQTT_PASSWORD':'SYNTHETIC-PRIVATE-SECRET'}))
    elif kind == 'symlink':
        (work / 'external.txt').symlink_to(outside)
    elif kind == 'hardlink':
        os.link(outside, work / 'external.txt')
    else:
        (work / 'external-dir').symlink_to(tmp_path, target_is_directory=True)
    before = outside.read_bytes()
    with pytest.raises(RuntimeError):
        support.sanitize_work_tree(work, ['SYNTHETIC-PRIVATE-SECRET'])
    assert outside.read_bytes() == before
    with pytest.raises(RuntimeError):
        support.finalize(work, tmp_path)
    assert not list(tmp_path.glob('*.zip'))
    assert outside.read_bytes() == before


def test_finalize_failure_preserves_previous_archive_and_no_partial_zip(tmp_path):
    work = tmp_path / 'capture.work'; work.mkdir(mode=0o700)
    (work / 'status.json').write_text('{"soc_valid":true}')
    existing = support.finalize(work, tmp_path)
    original = existing.read_bytes()
    original_write = zipfile.ZipFile.write
    def fail_write(self, filename, *args, **kwargs):
        original_write(self, filename, *args, **kwargs)
        raise OSError('synthetic storage failure')
    with patch.object(zipfile.ZipFile, 'write', fail_write), pytest.raises(OSError):
        support.finalize(work, tmp_path)
    assert existing.read_bytes() == original
    assert sorted(p.name for p in tmp_path.iterdir()) == ['capture.work', 'capture.zip']


def test_finalize_output_cannot_be_inside_capture(tmp_path):
    work = tmp_path / 'capture.work'; work.mkdir(mode=0o700)
    (work / 'status.json').write_text('{}')
    with pytest.raises(RuntimeError):
        support.finalize(work, work)
    assert not list(work.glob('*.zip'))


def test_private_atomic_finalize_preserves_rollback_evidence(tmp_path):
    work = tmp_path / 'capture.work'; work.mkdir(mode=0o700)
    (work / 'status.json').write_text('{"battery_soc":72,"soc_valid":true}')
    archive = support.finalize(work, tmp_path, 'update_rollback_completed', 42)
    assert stat.S_IMODE(archive.stat().st_mode) == 0o600
    with zipfile.ZipFile(archive) as z:
        assert z.testzip() is None
        assert json.loads(z.read('capture/status.json'))['battery_soc'] == 72
        assert json.loads(z.read('capture/rollback_result.json'))['exit_code'] == 42
    # A repeated finalization must not embed a sidecar referring to an older ZIP.
    archive = support.finalize(work, tmp_path)
    with zipfile.ZipFile(archive) as z:
        assert 'capture/archive_sha256.txt' not in z.namelist()
