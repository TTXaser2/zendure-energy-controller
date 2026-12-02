# SPDX-License-Identifier: AGPL-3.0-or-later
"""Check local URL and fail-closed dependency policy without pretending UMD is present."""
from pathlib import Path
from tools.verify_v18_2_0_chartjs_vendor import audit
from graph_ui.page import render_graph_page

ROOT=Path(__file__).resolve().parents[1]

def test_graph_uses_local_chartjs_and_no_cdn():
    html=render_graph_page('<html><head></head><body></body></html>',version_label='18.2.0')
    assert '/static/vendor/chartjs/chart.umd.min.js?v=4.6.1' in html
    assert 'cdn.jsdelivr' not in html

def test_missing_vendor_fails_closed_until_authentic_umd_is_supplied(tmp_path):
    (tmp_path/'static/vendor/chartjs').mkdir(parents=True)
    (tmp_path/'graph_ui').mkdir()
    (tmp_path/'graph_ui/page.py').write_text((ROOT/'graph_ui/page.py').read_text())
    (tmp_path/'static/vendor/chartjs/chartjs.lock.json').write_bytes((ROOT/'static/vendor/chartjs/chartjs.lock.json').read_bytes())
    (tmp_path/'static/vendor/chartjs/LICENSE.chartjs.txt').write_bytes((ROOT/'static/vendor/chartjs/LICENSE.chartjs.txt').read_bytes())
    result=audit(tmp_path)
    assert result['gate']=='FAIL'
    assert 'UMD_BUNDLE_MISSING' in result['errors']
    assert result['release']=='RELEASE_HOLD'

def test_esm_file_is_rejected_even_if_lock_hash_claims_correct(tmp_path):
    import json,hashlib
    vendor=tmp_path/'static/vendor/chartjs';vendor.mkdir(parents=True)
    (tmp_path/'graph_ui').mkdir()
    (tmp_path/'graph_ui/page.py').write_text((ROOT/'graph_ui/page.py').read_text())
    (vendor/'LICENSE.chartjs.txt').write_bytes((ROOT/'static/vendor/chartjs/LICENSE.chartjs.txt').read_bytes())
    esm=b'/*! Chart.js v4.6.1 */\nimport {color} from "./chunks/index.js";\n' + b'x'*130000
    (vendor/'chart.umd.min.js').write_bytes(esm)
    doc=json.loads((ROOT/'static/vendor/chartjs/chartjs.lock.json').read_text())
    doc['sha256']=hashlib.sha256(esm).hexdigest()
    (vendor/'chartjs.lock.json').write_text(json.dumps(doc))
    result=audit(tmp_path)
    assert result['gate']=='FAIL'
    assert 'ES_MODULE_NOT_UMD' in result['errors']
