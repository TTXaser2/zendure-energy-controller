#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Offline Chromium A01 negative evidence: no Chart.js, no fake history/Graph PASS.

This does NOT prove real Chart.js parity. No physical Pi or controller is touched.
"""
from __future__ import annotations
import os
import json
from pathlib import Path
import sys
from playwright.sync_api import sync_playwright
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from graph_ui.page import render_graph_page
OUT = Path(sys.argv[1]).resolve() if len(sys.argv)>1 else Path('/tmp/zec_cp35_missing_chartjs')
OUT.mkdir(parents=True,exist_ok=True)
page_html = render_graph_page('<!doctype html><html lang="de"><head></head><body></body></html>', version_label='V18.2.0')
# Simulate true CDN failure, while loading the unmodified local app script and CSS.
# The browser has NO Chart global, and no real or fake graph API data is provided.
results=[]
with sync_playwright() as pw:
    browser=pw.chromium.launch(headless=True,executable_path=os.environ.get('ZEC_QA_CHROMIUM','/usr/bin/chromium'),args=['--no-sandbox'])
    for width in (320,390,1280):
        browser_errors=[]; graph_requests=[]
        ctx=browser.new_context(viewport={'width':width,'height':850},locale='de-DE')
        page=ctx.new_page()
        page.on('pageerror',lambda exc:browser_errors.append(str(exc)))
        page.route('**/*',lambda route:route.abort()) # no external CDN, API or other HTTP
        page.set_content(page_html,wait_until='domcontentloaded')
        page.add_style_tag(content=(ROOT/'static/graph_v14_1.css').read_text())
        page.evaluate("() => {window.__zecFetchCalls=[];window.fetch=(...args)=>{window.__zecFetchCalls.push(String(args[0]));return Promise.reject(new Error('Unexpected Graph fetch'));};}")
        page.add_script_tag(content=(ROOT/'static/graph_v14_1.js').read_text())
        page.wait_for_timeout(100)
        notice=page.locator('#gfGlobalNotice')
        assert notice.is_visible(),f'missing chart notice invisible at {width}'
        assert 'Chart.js konnte nicht geladen werden' in notice.inner_text()
        assert page.locator('#gfRuntimeBadge').inner_text()=='Diagrammbibliothek fehlt'
        assert page.locator('#gfLoadBadge').inner_text()=='Diagramme nicht verfügbar'
        assert not browser_errors,browser_errors
        graph_requests=page.evaluate("window.__zecFetchCalls.slice()")
        assert not graph_requests,graph_requests
        assert page.locator('[data-gf-investigation]').count()==5
        page.screenshot(path=str(OUT/f'chart_missing_{width}.png'),full_page=True)
        # Negative: invalid Chart-like global must fail closed too.
        page.evaluate("window.Chart = {register: true}")
        page.add_script_tag(content=(ROOT/'static/graph_v14_1.js').read_text())
        assert page.locator('#gfRuntimeBadge').inner_text()=='Diagrammbibliothek fehlt'
        assert not browser_errors,browser_errors
        assert not page.evaluate("window.__zecFetchCalls.length")
        results.append({'width':width,'notice':'PASS','invalid_global':'PASS','errors':[],'fetches':0})
        ctx.close()
    browser.close()
report={'status':'PASS','browser':'Chromium offline with real UI JS and CSS','chart_js':'ABSENT (negative-only test)','chart_js_parity':'NOT_EVALUABLE','pi_3b_performance':'NOT_EVALUABLE','release':'RELEASE_HOLD','checks':results}
(OUT/'report.json').write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n')
print(json.dumps({'result':'PASS','widths':[r['width'] for r in results],'chart_js_parity':'NOT_EVALUABLE'}))
