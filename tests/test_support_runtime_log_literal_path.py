# SPDX-License-Identifier: AGPL-3.0-or-later
"""Support collection must treat operator-selected target as literal data."""

import pytest
from tools import zec_support_bundle as support


@pytest.mark.parametrize('name', ['ordinary', 'with spaces', 'literal $HOME [data]'])
def test_runtime_log_tail_literal_target(tmp_path, monkeypatch, name):
    target = tmp_path / name
    logs = target / 'logs'
    logs.mkdir(parents=True)
    log = logs / 'zendure_runtime.log'
    log.write_text(''.join(f'fixture-line-{i:04d}\n' for i in range(610)))
    work = tmp_path / 'capture'
    real_capture = support.run_capture

    def isolated_capture(directory, label, command, timeout=15):
        if label == 'runtime_log_tail':
            real_capture(directory, label, command, timeout=timeout)

    monkeypatch.setattr(support, 'run_capture', isolated_capture)
    monkeypatch.setattr(support, 'http_snapshot', lambda *args: None)
    monkeypatch.setattr(support, 'dependency_matrix', lambda: {})
    monkeypatch.setattr(support, 'effective_local_web_endpoint',
                        lambda **kwargs: {'base_url': 'http://127.0.0.1:8080'})
    assert support.main(['collect', '--target', str(target), '--config',
                         str(target / 'absent.json'), '--output-dir', str(tmp_path),
                         '--work-dir', str(work), '--defer-finalize']) == 0
    report = (work / 'runtime_log_tail.txt').read_text()
    assert 'ReturnCode: 0\n' in report
    assert report.split('\n\n', 1)[1] == ''.join(
        f'fixture-line-{i:04d}\n' for i in range(10, 610))


def test_missing_runtime_log_is_diagnostic_not_collection_failure(tmp_path, monkeypatch):
    target = tmp_path / 'absent target'
    work = tmp_path / 'capture'
    real_capture = support.run_capture

    def isolated_capture(directory, label, command, timeout=15):
        if label == 'runtime_log_tail':
            real_capture(directory, label, command, timeout=timeout)

    monkeypatch.setattr(support, 'run_capture', isolated_capture)
    monkeypatch.setattr(support, 'http_snapshot', lambda *args: None)
    monkeypatch.setattr(support, 'dependency_matrix', lambda: {})
    monkeypatch.setattr(support, 'effective_local_web_endpoint',
                        lambda **kwargs: {'base_url': 'http://127.0.0.1:8080'})
    assert support.main(['collect', '--target', str(target), '--config',
                         str(target / 'absent.json'), '--output-dir', str(tmp_path),
                         '--work-dir', str(work), '--defer-finalize']) == 0
    report = (work / 'runtime_log_tail.txt').read_text()
    assert 'ReturnCode: 1\n' in report
    assert 'zendure_runtime.log' in report
