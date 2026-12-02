#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""A01: run real Chromium/Chart.js v4 UI against actual read-only Graph HTTP.

Only an externally supplied and SHA256-pinned genuine Chart.js UMD bundle
qualifies. In particular, the existing scale-stub browser tests NEVER satisfy
this contract. The script does not install software or access a production DB.

Example (on a development/QA host, NOT the running Pi):
  python tools/v18_2_0_real_chartjs_browser_acceptance.py \\
    --chartjs /path/to/chart.umd.min.js --chartjs-sha256 SHA256 \\
    --expected-version 4.5.1 --output-dir /tmp/zec-real-chart

A successful result is a build-host browser integration observation, NOT a
Pi-3B+ hardware/field pass and NOT a V18.2.0 release approval.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import runpy
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as fp:
        for block in iter(lambda: fp.read(131072), b''):
            h.update(block)
    return h.hexdigest()


def bundle_contract(path: Path | None, expected_sha: str | None, version: str | None) -> dict:
    """Cheap fail-closed byte gate before a browser or test-DB is created."""
    if not path or not expected_sha or not version:
        raise ValueError('CHARTJS_BUNDLE_OR_SHA256_OR_VERSION_MISSING')
    if not re.fullmatch(r'[0-9a-fA-F]{64}', expected_sha):
        raise ValueError('CHARTJS_SHA256_INVALID')
    if not re.fullmatch(r'4\.\d+\.\d+', version):
        raise ValueError('CHARTJS_VERSION_NOT_PINNED_V4')
    if not path.is_file() or path.is_symlink():
        raise ValueError('CHARTJS_BUNDLE_UNAVAILABLE')
    size = path.stat().st_size
    if not (100_000 <= size <= 2_000_000):
        raise ValueError('CHARTJS_BUNDLE_SIZE_IMPLAUSIBLE')
    digest = sha256_file(path)
    if digest.lower() != expected_sha.lower():
        raise ValueError('CHARTJS_SHA256_MISMATCH')
    # Provenance sanity only: the real evidence is the executed canvas render.
    prefix = path.open('rb').read(4096).decode('utf-8', errors='replace')
    if not re.search(r'Chart\.js\s+v' + re.escape(version) + r'\b', prefix):
        raise ValueError('CHARTJS_BUNDLE_VERSION_HEADER_MISSING')
    return {'version': version, 'sha256': digest, 'size_bytes': size, 'filename': path.name}


def run_browser(path: Path, bundle: dict, out: Path) -> dict:
    from playwright.sync_api import sync_playwright

    sys.path.insert(0, str(ROOT))
    fixture = runpy.run_path(str(ROOT / 'tests/test_v18_2_0_care_real_api_integration.py'))
    checks: list[str] = []
    errors: list[str] = []
    requests: list[str] = []

    def check(condition: bool, name: str) -> None:
        if not condition:
            raise AssertionError(name)
        checks.append(name)

    with tempfile.TemporaryDirectory(prefix='zec-chartjs-v4-e2e-') as temp:
        client, _, graph_db, journal_db = fixture['build_care_http_fixture'](Path(temp))
        # GET /graph is a legacy Status/journal reader which may set WAL header.
        # Read the actual HTML first; compare DB bytes only across new Graph API GETs.
        html = client.get('/graph').text
        graph_before = sha256_file(graph_db)
        journal_before = sha256_file(journal_db)
        html = re.sub(r'<script[^>]*src="[^"]+"[^>]*></script>', '', html)
        html = re.sub(r'<link[^>]*href="/static/[^"]+"[^>]*>', '', html)
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True, executable_path='/usr/bin/chromium', args=['--no-sandbox'])
            try:
                for width in (390, 1280):
                    ctx = browser.new_context(viewport={'width': width, 'height': 940}, locale='de-DE', timezone_id='Europe/Berlin')
                    try:
                        page = ctx.new_page()
                        page.on('pageerror', lambda exc: errors.append(str(exc)))
                        page.route('**/*', lambda route: route.abort())  # browser cannot fetch a CDN
                        page.set_content(html, wait_until='domcontentloaded')
                        page.add_style_tag(content=(ROOT / 'static/graph_v14_1.css').read_text('utf-8'))

                        def bridge(_source, raw):
                            url = str(raw)
                            if not url.startswith('/api/graph/v1/'):
                                raise ValueError('GRAPH_HTTP_ONLY')
                            requests.append(url)
                            response = client.get(url)
                            return {'status': response.status_code, 'data': response.json()}

                        page.expose_binding('__zecAsgiRead', bridge)
                        page.add_script_tag(content='''window.fetch=async path=>{
                          const r=await window.__zecAsgiRead(String(path));
                          return {ok:r.status>=200&&r.status<300,status:r.status,json:async()=>r.data};};''')
                        # Load actual supplied bytes, not an emulated Chart constructor.
                        page.add_script_tag(path=str(path))
                        metadata = page.evaluate('''() => {
                          const C=window.Chart;
                          return {version:String(C?.version||''),registry:!!C?.registry?.controllers?.get,
                            getChart:typeof C?.getChart==='function',register:typeof C?.register==='function'};
                        }''')
                        check(metadata['version'] == bundle['version'], f'Chart.js exact runtime version {width}px')
                        check(metadata['registry'] and metadata['getChart'] and metadata['register'], f'real Chart.js v4 API {width}px')
                        check(bool(page.evaluate("() => !!Chart.registry.controllers.get('line')")), f'Chart.js line controller registered {width}px')
                        page.add_script_tag(content=(ROOT / 'static/graph_v14_1.js').read_text('utf-8'))
                        # Wait for actual V3/journal HTTP and real canvas creation.
                        page.wait_for_function("() => !!window.Chart.getChart(document.querySelector('#gfPowerChart'))", timeout=25000)
                        page.wait_for_timeout(450)
                        check(not errors, f'no uncaught JS errors on grid {width}px')
                        details = page.evaluate('''() => {
                          const canvas=document.querySelector('#gfPowerChart'),chart=Chart.getChart(canvas);
                          const pixels=canvas.getContext('2d').getImageData(0,0,canvas.width,canvas.height).data;
                          let ink=0;for(let i=3;i<pixels.length;i+=4)if(pixels[i]>16)ink++;
                          return {type:chart?.config?.type,points:chart?.data?.datasets?.reduce((a,d)=>a+d.data.length,0)||0,
                           hasScales:!!chart?.scales?.x?.getValueForPixel&&!!chart?.scales?.y?.getPixelForValue,
                           canvasWidth:canvas.width,canvasHeight:canvas.height,inkPixels:ink,
                           chartError:document.querySelector('#gfRuntimeBadge')?.textContent};
                        }''')
                        check(details['type'] == 'line' and details['points'] >= 2, f'real V3 power points in chart {width}px')
                        check(details['hasScales'] and details['canvasWidth'] >= 100 and details['canvasHeight'] >= 50,
                              f'actual Chart.js scales and canvas {width}px')
                        check(details['inkPixels'] >= 100, f'actual nonempty canvas pixel render {width}px')
                        check('Diagrammbibliothek fehlt' not in details['chartError'], f'no missing-library warning {width}px')
                        page.locator('[data-gf-investigation="care"]').click()
                        page.wait_for_function("() => document.querySelectorAll('#gfCareEpisodeList [data-gf-care-episode]').length===1", timeout=25000)
                        check(page.locator('#gfCarePanel').is_visible(), f'Care fifth investigation rendered {width}px')
                        check('nicht nachgewiesen' in page.locator('#gfCareEpisodeList').inner_text(), f'Care no-causality semantics {width}px')
                        page.screenshot(path=str(out / f'chartjs_real_{width}.png'), full_page=True)
                    finally:
                        ctx.close()
            finally:
                browser.close()
        check(any('/api/graph/v1/overview?' in p for p in requests), 'actual V3 overview HTTP used')
        check(any('/api/graph/v1/battery-care-episodes?' in p for p in requests), 'actual cross-DB Care HTTP used')
        check((sha256_file(graph_db), sha256_file(journal_db)) == (graph_before, journal_before),
              'Graph API/real-browser read-only SQLite bytes')
    return {'status': 'PASS', 'chart_js_browser_smoke': 'PASS', 'checks': checks,
            'chart_js': bundle, 'requests': requests, 'javascript_errors': errors,
            'backend': 'real FastAPI TestClient and isolated V3+journal SQLite',
            'canvas': 'real Chart.js v4 UMD in offline Chromium; no chart scale stub',
            'pi_3b_performance': 'NOT_EVALUABLE', 'manual_visual_review': 'PENDING',
            'full_a01_acceptance': 'OPEN_FINDING', 'release': 'RELEASE_HOLD'}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--chartjs', type=Path)
    parser.add_argument('--chartjs-sha256')
    parser.add_argument('--expected-version')
    parser.add_argument('--output-dir', type=Path, required=True)
    opts = parser.parse_args(argv)
    out = opts.output_dir.resolve()
    out.mkdir(parents=True, exist_ok=True)
    report: dict = {'status': 'NOT_EVALUABLE', 'chart_js_browser_smoke': 'NOT_EVALUABLE',
                    'full_a01_acceptance': 'OPEN_FINDING', 'pi_3b_performance': 'NOT_EVALUABLE',
                    'release': 'RELEASE_HOLD'}
    exit_code = 78
    try:
        bundle = bundle_contract(opts.chartjs, opts.chartjs_sha256, opts.expected_version)
    except (ValueError, OSError) as exc:
        report['reason'] = str(exc)
    else:
        try:
            report = run_browser(opts.chartjs, bundle, out)
            exit_code = 0
        except Exception as exc:
            # A failed real-browser check is NOT an absent-evidence success.
            report.update(status='FAIL', chart_js_browser_smoke='FAIL',
                          reason=f'{type(exc).__name__}: {exc}', chart_js=bundle)
            exit_code = 1
    (out / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'status': report['status'], 'reason': report.get('reason'),
                      'chart_js_browser_smoke': report['chart_js_browser_smoke'],
                      'full_a01_acceptance': report['full_a01_acceptance'],
                      'release': report['release']}))
    return exit_code


if __name__ == '__main__':
    raise SystemExit(main())
