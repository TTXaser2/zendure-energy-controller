# SPDX-License-Identifier: AGPL-3.0-or-later
"""A01 must not accept absent, corrupted, or simulated Chart.js as a real render."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'tools/v18_2_0_real_chartjs_browser_acceptance.py'


def load_module():
    spec = importlib.util.spec_from_file_location('zec_real_chartjs_gate', SCRIPT)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader
    spec.loader.exec_module(module)
    return module


def invalid_bundle(tmp_path: Path, *, version: str = '4.5.1') -> Path:
    p = tmp_path / 'fake.umd.js'
    # A syntactically invalid *fake*, padded to a plausible minified-bundle size;
    # even the correct local SHA cannot make this count as real canvas rendering.
    p.write_text(f'/*! Chart.js v{version} */\n' + 'this is not executable JavaScript;\n' + ('x' * 105000), encoding='utf-8')
    return p


def run_gate(tmp_path: Path, *args: str):
    out = tmp_path / 'output'
    proc = subprocess.run([sys.executable, str(SCRIPT), '--output-dir', str(out), *args],
                          cwd=ROOT, capture_output=True, text=True, timeout=55)
    return proc, json.loads((out / 'report.json').read_text(encoding='utf-8'))


def test_missing_bundle_fails_closed_before_browser_or_db(tmp_path):
    proc, report = run_gate(tmp_path)
    assert proc.returncode == 78
    assert report['status'] == report['chart_js_browser_smoke'] == 'NOT_EVALUABLE'
    assert report['full_a01_acceptance'] == 'OPEN_FINDING'
    assert report['reason'] == 'CHARTJS_BUNDLE_OR_SHA256_OR_VERSION_MISSING'
    assert not any((tmp_path / 'output').glob('*.sqlite3'))


@pytest.mark.parametrize('sha,version,reason', [
    ('not-a-sha', '4.5.1', 'CHARTJS_SHA256_INVALID'),
    ('0' * 64, 'latest', 'CHARTJS_VERSION_NOT_PINNED_V4'),
    ('0' * 64, '3.9.1', 'CHARTJS_VERSION_NOT_PINNED_V4'),
])
def test_invalid_pin_or_major_rejected(tmp_path, sha, version, reason):
    p = invalid_bundle(tmp_path)
    proc, report = run_gate(tmp_path, '--chartjs', str(p), '--chartjs-sha256', sha,
                            '--expected-version', version)
    assert proc.returncode == 78
    assert report['reason'] == reason
    assert report['status'] == 'NOT_EVALUABLE'


def test_hash_mismatch_and_wrong_version_rejected(tmp_path):
    p = invalid_bundle(tmp_path)
    proc, report = run_gate(tmp_path, '--chartjs', str(p), '--chartjs-sha256', 'f' * 64,
                            '--expected-version', '4.5.1')
    assert proc.returncode == 78 and report['reason'] == 'CHARTJS_SHA256_MISMATCH'
    digest = hashlib.sha256(p.read_bytes()).hexdigest()
    proc, report = run_gate(tmp_path, '--chartjs', str(p), '--chartjs-sha256', digest,
                            '--expected-version', '4.6.1')
    assert proc.returncode == 78 and report['reason'] == 'CHARTJS_BUNDLE_VERSION_HEADER_MISSING'


def test_tiny_scale_stub_cannot_pass_even_with_matching_sha(tmp_path):
    p = tmp_path / 'fake.js'
    p.write_text('window.Chart=class { static register(){} constructor(){} };', encoding='utf-8')
    digest = hashlib.sha256(p.read_bytes()).hexdigest()
    proc, report = run_gate(tmp_path, '--chartjs', str(p), '--chartjs-sha256', digest,
                            '--expected-version', '4.5.1')
    assert proc.returncode == 78 and report['reason'] == 'CHARTJS_BUNDLE_SIZE_IMPLAUSIBLE'


def test_large_version_labelled_fake_never_produces_real_chart_pass(tmp_path):
    p = invalid_bundle(tmp_path)
    digest = hashlib.sha256(p.read_bytes()).hexdigest()
    proc, report = run_gate(tmp_path, '--chartjs', str(p), '--chartjs-sha256', digest,
                            '--expected-version', '4.5.1')
    assert proc.returncode == 1, proc.stdout + proc.stderr
    assert report['status'] == report['chart_js_browser_smoke'] == 'FAIL'
    assert report['full_a01_acceptance'] == 'OPEN_FINDING'
    assert report['release'] == 'RELEASE_HOLD'
    assert not (tmp_path / 'output' / 'chartjs_real_390.png').exists()


def test_real_browser_harness_never_uses_stub_and_keeps_pi_hold():
    s = SCRIPT.read_text(encoding='utf-8')
    assert 'CHART_SCALE_STUB' not in s
    assert "page.add_script_tag(path=str(path))" in s
    assert "Chart.getChart(document.querySelector('#gfPowerChart'))" in s
    assert 'inkPixels' in s
    assert "'pi_3b_performance': 'NOT_EVALUABLE'" in s
    assert "'manual_visual_review': 'PENDING'" in s
    assert "'full_a01_acceptance': 'OPEN_FINDING'" in s
    assert "'release': 'RELEASE_HOLD'" in s


def test_dependency_a01_remains_open_and_lists_real_browser_gate():
    from tools.verify_v18_2_0_chartjs_vendor import audit
    from tests.test_v18_3_wp5_development_identity import EXPECTED
    assert audit(ROOT)['gate']=='PASS'
    assert SCRIPT.is_file()
    installer=(ROOT/'tools/install_zendure_controller.sh').read_text()
    assert EXPECTED['hold_key']+('=1' if EXPECTED['stage']=='HELD' else '=0') in installer
    assert json.loads((ROOT/'docs/ZEC_Technisches_Datenblatt.release.json').read_text())['field_acceptance']=='NOT_EVALUABLE_BEFORE_INSTALLATION'
