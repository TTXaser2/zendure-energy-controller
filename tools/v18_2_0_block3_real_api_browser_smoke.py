#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Build-side Chromium E2E: real ASGI/V3/journal with Chart scale stub.

No production database, Pi or device polling is used. The ASGI lifespan is
intentionally not started. The existing CDN Chart.js isn't present offline:
its scale surface is stubbed, so this is NOT Chart.js visual parity.
"""
from __future__ import annotations

import json
import runpy
import sys
import tempfile
from pathlib import Path
import re

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
OUT = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path('/tmp/zec_v18_2_0_cp13_real_api_browser')
OUT.mkdir(parents=True, exist_ok=True)
fixture_mod = runpy.run_path(str(ROOT / 'tests/test_v18_2_0_care_real_api_integration.py'))

CHART_SCALE_STUB = r'''
window.Chart=class {
 static register(...plugins){this.plugins=plugins;}
 constructor(ctx,config){this.canvas=ctx.canvas;this.ctx=ctx;this.data=config.data;
  this.options=config.options;this.canvas.style.width='100%';this.canvas.style.height='100%';
  this.width=this.canvas.getBoundingClientRect().width;this.height=this.canvas.getBoundingClientRect().height;
  const mn=Number(config.options.scales.x.min),mx=Number(config.options.scales.x.max);
  this.chartArea={left:24,right:this.width-8,top:12,bottom:this.height-20};
  this.scales={x:{min:mn,max:mx,getPixelForValue:v=>24+(v-mn)/(mx-mn)*(this.width-32),
    getValueForPixel:px=>mn+(px-24)/(this.width-32)*(mx-mn)},
    y:{getPixelForValue:v=>this.height-20-Number(v)/100*(this.height-32)}};
 } draw(){} destroy(){} update(){} resize(){}
};
'''


def check(condition: bool, label: str, checks: list[str]):
    if not condition:
        raise AssertionError(label)
    checks.append(label)
    print('PASS', label, flush=True)


with tempfile.TemporaryDirectory(prefix='zec-cp13-real-v3-') as temp:
    client, base, graph_path, journal_path = fixture_mod['build_care_http_fixture'](Path(temp))
    checks = []
    requests = []
    errors = []
    # Chromium is network-isolated in the QA environment. The browser loads
    # the real /graph HTML and production CSS/JS; requests are passed directly
    # to TestClient's actual FastAPI routes. No fake API payloads are returned.
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, executable_path='/usr/bin/chromium', args=['--no-sandbox'])
        page = browser.new_page(viewport={'width':1280,'height':940}, locale='de-DE', timezone_id='Europe/Berlin')
        page.on('pageerror', lambda exc: errors.append(str(exc)))
        html = client.get('/graph').text
        html = re.sub(r'<script[^>]*src="[^"]+"[^>]*></script>', '', html)
        html = re.sub(r'<link[^>]*href="/static/[^"]+"[^>]*>', '', html)
        page.set_content(html, wait_until='domcontentloaded')
        page.add_style_tag(content=(ROOT / 'static/graph_v14_1.css').read_text(encoding='utf-8'))
        def asgi_bridge(source, raw):
            path = str(raw)
            requests.append(path)
            response = client.get(path)
            return {'status': response.status_code,
                    'data': response.json() if response.headers.get('content-type', '').startswith('application/json') else {}}
        page.expose_binding('__zecAsgiRead', asgi_bridge)
        page.add_script_tag(content="""
window.fetch = async path => {
  const response = await window.__zecAsgiRead(String(path));
  return {ok: response.status >= 200 && response.status < 300,
    status: response.status, json: async () => response.data};
};
""")
        page.add_script_tag(content=CHART_SCALE_STUB)
        page.add_script_tag(content=(ROOT / 'static/graph_v14_1.js').read_text(encoding='utf-8'))
        page.wait_for_timeout(1200)
        check(not errors, 'real served graph page JS initialization', checks)
        check(page.locator('[data-gf-investigation]').count() == 5, 'five guided views from real page', checks)
        check(page.locator('[data-gf-investigation="grid"]').get_attribute('class').find('is-active') >= 0,
              'original grid selected by default', checks)
        check(any('/api/graph/v1/overview?' in req for req in requests),
              'browser consumed real Graph V3 overview HTTP', checks)
        page.locator('[data-gf-investigation="care"]').click()
        page.wait_for_timeout(1200)
        check(not errors, 'care view with actual DB-backed HTTP', checks)
        check(page.locator('#gfCarePanel').is_visible(), 'Care panel appears', checks)
        check(any('/api/graph/v1/battery-care-episodes?' in req for req in requests),
              'browser consumed real Cross-DB Care HTTP', checks)
        count = page.locator('#gfCareEpisodeList [data-gf-care-episode]').count()
        check(count == 1, f'one real episode from V3+journal (found {count})', checks)
        text = page.locator('#gfCareEpisodeList').inner_text()
        check('nicht nachgewiesen' in text, 'UI does not invent effect', checks)
        page.locator('#gfCareEpisodeList [data-gf-care-episode]').click()
        page.wait_for_timeout(300)
        check(page.locator('#gfCareInspector').is_visible(), 'real-API episode inspector selected', checks)
        check('nicht kausal nachgewiesen' in page.locator('#gfCareInspector').inner_text(),
              'real-API inspector preserves no-causality contract', checks)
        check(page.locator('#gfCareInspector [data-gf-care-publish="77"]').count() >= 1,
              'same-cycle Publish candidate shown without attribution', checks)
        page.locator('#gfCareInspector [data-gf-care-publish="77"]').click()
        page.wait_for_timeout(350)
        check('#77' in page.locator('#gfCommandBadge').inner_text(),
              'real Command-Follow route loaded', checks)
        check(any('/api/graph/v1/command-follow?' in req for req in requests),
              'actual command-follow HTTP used', checks)
        for width in (390, 1280):
            page.set_viewport_size({'width':width,'height':940})
            page.wait_for_timeout(220)
            check(page.locator('#gfCarePanel').is_visible(), f'Care view responsive {width}px', checks)
            page.screenshot(path=str(OUT / f'care_real_api_{width}.png'), full_page=True)
        page.locator('[data-gf-investigation="grid"]').click()
        page.wait_for_timeout(450)
        check(not page.locator('#gfCarePanel').is_visible(),
              'real-app return to protected grid view', checks)
        check(not errors, 'no uncaught JS errors after selection changes', checks)
        browser.close()

    report = {
        'status': 'PASS', 'checks': len(checks), 'checks_detail': checks,
        'backend': 'real FastAPI TestClient routes + real Graph Core V3 SQLite + real operational journal',
        'browser': 'Chromium real app HTML/CSS/JS; in-process ASGI bridge (network-isolated)',
        'chart_scale': 'STUB; Chart.js CDN not accessible offline',
        'production_pi': 'NOT_TOUCHED', 'release_gate': 'RELEASE_HOLD',
        'requests': requests, 'errors': errors,
    }
    (OUT / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'result':'PASS', 'checks':len(checks), 'request_count':len(requests), 'chart_scale':'STUB'}))
