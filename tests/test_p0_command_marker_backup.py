# SPDX-License-Identifier: AGPL-3.0-or-later
"""Private restore snapshots and negative release path contracts."""
import hashlib
import json
import os
import tarfile
from pathlib import Path
from unittest.mock import patch

import pytest
from command_continuity import CommandContinuityAnchor, CommandSessionMarker
from tools import backup_zec_user_data as backup, deployment_contract as deployment
from tools import package_composition as composition, publication_tree_contract as publication


def test_private_marker_backup_is_exact_and_measurement_independent(tmp_path, monkeypatch, capsys):
    root = tmp_path / 'root'; root.mkdir()
    owner = root / 'owner.lock'
    names = (CommandContinuityAnchor.marker_name, CommandSessionMarker.marker_name)
    assert backup.COMMAND_MARKERS == names
    # Preserve even invalid but bounded private evidence; restore must not
    # reinterpret corruption as an empty history.
    raw = {names[0]: b'{"synthetic":"open"}\n', names[1]: b'corrupt marker'}
    for name, data in raw.items():
        path = root / name; path.write_bytes(data); path.chmod(0o600)
    (root / (names[0] + '.tmp')).write_bytes(b'temporary')
    monkeypatch.setattr('sys.argv', ['backup', '--target', str(root), '--output-dir', str(tmp_path / 'out')])
    assert backup.main() == 0
    report = json.loads(capsys.readouterr().out)
    assert Path(report['archive']).stat().st_mode & 0o777 == 0o600
    assert not report['include_measurement_data']
    with tarfile.open(report['archive']) as tf:
        assert set(tf.getnames()) == {'install-root/' + n for n in names}
        for entry in report['files']:
            name = Path(entry['source']).name
            data = tf.extractfile(entry['archive_path']).read()
            assert data == raw[name]
            assert entry['sha256'] == hashlib.sha256(data).hexdigest()
            assert entry['backup_method'] == 'command_marker_descriptor_snapshot'
            assert tf.getmember(entry['archive_path']).mode == 0o600


@pytest.mark.parametrize('bad', ['symlink', 'dangling', 'directory', 'mode', 'oversize', 'fifo'])
def test_unsafe_marker_cannot_be_silently_omitted(tmp_path, bad):
    p = tmp_path / backup.COMMAND_MARKERS[0]
    if bad == 'symlink':
        q = tmp_path / 'target'; q.write_bytes(b'private'); p.symlink_to(q)
    elif bad == 'dangling': p.symlink_to(tmp_path / 'missing')
    elif bad == 'directory': p.mkdir()
    elif bad == 'fifo': os.mkfifo(p, 0o600)
    else:
        p.write_bytes(b'x' * (4097 if bad == 'oversize' else 1)); p.chmod(0o644 if bad == 'mode' else 0o600)
    with pytest.raises(ValueError, match='Unsafe command continuity'):
        backup.candidates(tmp_path, False)


def test_marker_replaced_during_snapshot_hashes_archived_bytes(tmp_path):
    p = tmp_path / backup.COMMAND_MARKERS[0]; p.write_bytes(b'original'); p.chmod(0o600)
    archive = tmp_path / 'test.tar'
    with tarfile.open(archive, 'w') as tf:
        add = tf.addfile
        def replace_then_add(meta, stream):
            q = tmp_path / 'next'; q.write_bytes(b'changed'); q.chmod(0o600); q.replace(p)
            return add(meta, stream)
        with patch.object(tf, 'addfile', side_effect=replace_then_add):
            entry = backup.snapshot_command_marker(p, tf, 'marker')
    with tarfile.open(archive) as tf:
        assert tf.extractfile('marker').read() == b'original'
    assert entry['sha256'] == hashlib.sha256(b'original').hexdigest()
    assert p.read_bytes() == b'changed'


@pytest.mark.parametrize('name', [backup.COMMAND_MARKERS[0], backup.COMMAND_MARKERS[1],
                                 'nested/' + backup.COMMAND_MARKERS[0] + '.temp',
                                 'nested/' + backup.COMMAND_MARKERS[1].upper()])
def test_all_release_and_public_tree_gates_reject_marker_paths(tmp_path, name):
    p = tmp_path / name; p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(b'private')
    assert deployment._release_path_reason(name) == 'PRIVATE_COMMAND_CONTINUITY'
    with pytest.raises(composition.CompositionError, match='PRIVATE_COMMAND_CONTINUITY'):
        composition.inventory(tmp_path)
    reviewed = {name: {'sha256': hashlib.sha256(b'private').hexdigest(), 'size': 7,
                       'mode': '100644', 'reason': 'incorrectly approved'}}
    with pytest.raises(publication.PublicationContractError, match='PRIVATE_COMMAND_CONTINUITY'):
        publication.local_public_inventory(tmp_path, reviewed)
    for disposition in ('INSTALLER', 'EVIDENCE'):
        plan = {'schema': 1, 'version': '18.3.0', 'build': 'test',
                'environment': composition.compression_environment(), 'required': [],
                'duplicate_exceptions': [], 'files': {name: {'disposition': disposition}}}
        with pytest.raises(composition.CompositionError, match='PRIVATE_COMMAND_CONTINUITY'):
            composition.validate_plan(plan)
