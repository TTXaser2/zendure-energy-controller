#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""A2/A3 browser regression on real Graph HTML, local Chart.js and isolated ASGI/SQLite.
No external network, device writes or productive database. Fault injection is confined
 to the browser's overview fetch. 200% zoom viewport equivalent is not OS/browser zoom.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import runpy
import re
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
PREFIX = 'zec:graph:v14.1.3:layout:'
KEYS = ('grid','storage','control','free','care')
BASE = ['power','soc','state','comparison']
LEGACY = {
    'grid': {'order':['state','power','comparison','soc'],'collapsed':['comparison']},
    'storage': {'order':['soc','comparison','power','state'],'collapsed':[]},
    'control': {'order':['state','soc','power','comparison'],'collapsed':[]},
    'free': {'order':['comparison','power','soc','state'],'collapsed':[]},
    'care': {'order':['comparison','soc','power','state'],'collapsed':['soc']},
}


def run(out: Path, chromium: str):
    from playwright.sync_api import sync_playwright
    sys.path.insert(0, str(ROOT))
    from tools.v18_2_0_real_chartjs_browser_acceptance import bundle_contract, sha256_file
    fixture = runpy.run_path(str(ROOT/'tests/test_v18_2_0_care_real_api_integration.py'))
    lock = json.loads((ROOT/'static/vendor/chartjs/chartjs.lock.json').read_text())
    bundle = bundle_contract(ROOT/lock['path'], lock['sha256'], lock['version'])
    checks, errors, requests = [], [], []
    def check(condition, name):
        if not condition:
            raise AssertionError(name)
        checks.append(name)
    with tempfile.TemporaryDirectory(prefix='zec-wp1-graph-') as tmp:
        client, _, graph_db, journal_db = fixture['build_care_http_fixture'](Path(tmp)/'active')
        inactive, _, inactive_graph, inactive_journal = fixture['build_care_http_fixture'](Path(tmp)/'inactive', stage_count=0, active=False)
        html = client.get('/graph').text
        inactive_html = inactive.get('/graph').text
        before = [sha256_file(p) for p in (graph_db,journal_db,inactive_graph,inactive_journal)]
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=chromium, headless=True, args=['--no-sandbox'])
            def setup(width, *, layouts=None, touch=False, denied=False, disabled=False, dpr=1):
                ctx = browser.new_context(viewport={'width':width,'height':900}, locale='de-DE', timezone_id='Europe/Berlin', has_touch=touch, device_scale_factor=dpr)
                # The build sandbox blocks browser navigations, including loopback.
                # Real DOM and chart rendering, actual ASGI GETs via binding; an
                # explicit Storage contract double provides deterministic reopen fixtures.
                page=ctx.new_page(); page.on('pageerror',lambda e:errors.append(str(e)))
                active_client=inactive if disabled else client
                page.route('**/*',lambda r:r.abort())
                source=inactive_html if disabled else html
                source=re.sub(r'<script[^>]*src="[^"]+"[^>]*></script>','',source)
                source=re.sub(r'<link[^>]*href="/static/[^"]+"[^>]*>','',source)
                page.set_content(source,wait_until='domcontentloaded')
                for css in ('status_v2.css','graph_v14_1.css'):
                    page.add_style_tag(path=str(ROOT/'static'/css))
                def bridge(_source,raw):
                    path=str(raw)
                    if not path.startswith('/api/graph/v1/'): raise ValueError('GRAPH_HTTP_ONLY')
                    requests.append(path);response=active_client.get(path)
                    return {'status':response.status_code,'data':response.json()}
                page.expose_binding('__zecAsgiRead',bridge)
                page.evaluate(f'''() => {{
                    const values={json.dumps(layouts or {})}, data={{}};
                    for(const [key,value] of Object.entries(values))data[{json.dumps(PREFIX)}+key]=typeof value==='string'?value:JSON.stringify(value);
                    Object.defineProperty(window,'localStorage',{{configurable:true,value:{{getItem(k){{if({str(denied).lower()})throw Error('denied');return data[k]??null;}},setItem(k,v){{if({str(denied).lower()})throw Error('denied');data[k]=String(v);}}}}}});
                    window.__overviewDelay=0;window.__overviewFail=false;
                    window.fetch=async path=>{{if(String(path).startsWith('/api/graph/v1/overview?')){{if(window.__overviewDelay)await new Promise(r=>setTimeout(r,window.__overviewDelay));if(window.__overviewFail)throw Error('injected overview failure');}}const r=await window.__zecAsgiRead(String(path));return {{ok:r.status>=200&&r.status<300,status:r.status,json:async()=>r.data}};}};
                }}''')
                page.add_script_tag(path=str(ROOT/lock['path']))
                page.add_script_tag(path=str(ROOT/'static/graph_v14_1.js'))
                page.wait_for_function("() => window.Chart?.getChart(document.querySelector('#gfPowerChart')) && document.querySelector('#gfBusyBadge').hidden", timeout=30000)
                return ctx,page
            def order(page):
                return page.locator('[data-gf-lane]:not([hidden])').evaluate_all('(els)=>els.map(e=>e.dataset.gfLane)')
            def idle(page):
                page.locator('#gfBusyBadge').wait_for(state='hidden',timeout=30000)
            def choose(page,kind,touch=False):
                button=page.locator(f'[data-gf-investigation="{kind}"]')
                (button.tap if touch else button.click)();idle(page)
            def care_ready(page):
                page.locator('#gfCareEpisodeList [data-gf-care-episode]').first.wait_for(state='attached',timeout=30000)
            def storage(page,key):
                return page.evaluate('(k)=>localStorage.getItem(k)',PREFIX+key)
            def toolbar(page,tag):
                data=page.locator('.gf-toolbar-status').evaluate('''el=>{const area=el.getBoundingClientRect(),items=[...el.children].filter(x=>!x.hidden);return {width:area.width,scrollWidth:el.scrollWidth,clientWidth:el.clientWidth,items:items.map(x=>{const b=x.getBoundingClientRect(),style=getComputedStyle(x);return {id:x.id,text:x.textContent,contained:b.left>=area.left-1&&b.right<=area.right+1,scroll:x.scrollWidth<=x.clientWidth+1&&x.scrollHeight<=x.clientHeight+1,wrap:style.textOverflow!=='ellipsis',viewport:b.left>=-1&&b.right<=innerWidth+1}})}}''')
                check(data['scrollWidth']<=data['clientWidth']+1 and all(x['contained'] and x['scroll'] and x['wrap'] and x['viewport'] for x in data['items']),f'{tag}: full badge geometry {data}')
                ids={x['id'] for x in data['items']}
                check({'gfRuntimeBadge','gfRangeBadge','gfLoadBadge'}<=ids,f'{tag}: distinct runtime/range/load')
                return data
            try:
                ctx,page=setup(1280,layouts=LEGACY)
                check(page.evaluate('Chart.version')==bundle['version'],'real Chart.js pinned version')
                old={key:storage(page,key) for key in KEYS[:4]}
                check(order(page)==LEGACY['grid']['order'],'A2-03 grid legacy order')
                check(not page.locator('#gfCarePanel').is_visible(),'A2-07 care initially hidden')
                choose(page,'care');care_ready(page)
                expected=LEGACY['care']['order']+['care']
                check(order(page)==expected,'A2-03 migrated four-lane order, append care')
                check(json.loads(storage(page,'care'))['order']==expected,'P2-N12 migration persisted')
                up=page.locator('#gfCarePanel [data-gf-lane-move="up"]'); down=page.locator('#gfCarePanel [data-gf-lane-move="down"]'); toggle=page.locator('#gfCarePanel [data-gf-lane-toggle]')
                check(down.get_attribute('aria-disabled')=='true','A2-01 last edge disabled')
                down.press('Enter');check(order(page)==expected,'A2-01 last edge guarded')
                for _ in range(4): up.press('Enter')
                check(order(page)==['care']+LEGACY['care']['order'],'A2-01 keyboard to first')
                check(up.evaluate('el=>document.activeElement===el') and up.get_attribute('aria-disabled')=='true','A2-06 focus retained at boundary')
                down.click();check(order(page)==['comparison','care','soc','power','state'],'A2-01 pointer down')
                toggle.press('Space');check(not page.locator('#gfCareBody').is_visible() and toggle.get_attribute('aria-expanded')=='false' and toggle.get_attribute('aria-controls')=='gfCareBody' and toggle.evaluate('el=>document.activeElement===el'),'A2-02 collapse and focus')
                stored=storage(page,'care')
                for key in KEYS[:4]:
                    choose(page,key);check(order(page)==LEGACY[key]['order'] and not page.locator('#gfCarePanel').is_visible(),f'A2-04 {key} order independent')
                check({key:storage(page,key) for key in KEYS[:4]}==old,'A2-03 old storage bytes preserved')
                choose(page,'care');check(storage(page,'care')==stored and not page.locator('#gfCareBody').is_visible(),'A2-04 switch persisted')
                reopen={key:storage(page,key) for key in KEYS};ctx.close();ctx,page=setup(1280,layouts=reopen);choose(page,'care');care_ready(page)
                toggle=page.locator('#gfCarePanel [data-gf-lane-toggle]')
                check(order(page)==['comparison','care','soc','power','state'] and not page.locator('#gfCareBody').is_visible(),'A2-04 reload persisted')
                toggle.press('Enter');check(page.locator('#gfCareBody').is_visible() and toggle.get_attribute('aria-expanded')=='true','A2-02 reopen')
                check('nicht nachgewiesen' in page.locator('#gfCareEpisodeList').inner_text(),'A2-07 no causal claim')
                page.locator('#gfCareEpisodeList [data-gf-care-episode]').first.click();check(page.locator('#gfCareInspector').is_visible(),'A2-07 existing inspector')
                page.locator('#gfResetLayout').click();check(order(page)==['power','soc','state','care','comparison'],'A2-04 reset own default')
                check({key:storage(page,key) for key in KEYS[:4]}==old,'A2-04 reset untouched other keys')
                ctx.close()
                for width in (320,375,390,430,768,1280,1680,1920):
                    ctx,page=setup(width,touch=width<760,layouts={'care':{'order':['power','care','care','unknown','soc'],'collapsed':['unknown','care','care']}})
                    choose(page,'care',touch=width<760);care_ready(page)
                    check(order(page)==['power','care','soc','state','comparison'],'A2-05 dedup/unknown '+str(width))
                    toggle=page.locator('#gfCarePanel [data-gf-lane-toggle]');check(not page.locator('#gfCareBody').is_visible(),'A2-05 collapsed dedup '+str(width))
                    (toggle.tap if width<760 else toggle.click)();check(page.locator('#gfCareBody').is_visible(),'A2-06 open '+str(width))
                    up=page.locator('#gfCarePanel [data-gf-lane-move="up"]'); (up.tap if width<760 else up.click)();check(order(page)[0]=='care','A2-06 move '+str(width))
                    page.evaluate('window.__overviewDelay=1300')
                    preset=page.locator('[data-gf-calendar-preset="last_two_complete_days"]');(preset.tap if width<760 else preset.click)()
                    page.locator('#gfBusyBadge').wait_for(state='visible');check('Vorgestern & Gestern' in page.locator('#gfRangeBadge').inner_text(),'A3-03 range independent '+str(width))
                    toolbar(page,f'A3 busy {width}');page.locator('.gf-analysis-toolbar').screenshot(path=str(out/f'toolbar_busy_{width}.png'))
                    ax=page.locator('.gf-toolbar-status').aria_snapshot();check('Vorgestern & Gestern' in ax and 'V3_NATIVE' in ax and 'geladen' in ax,'A3-04 accessibility tree '+str(width))
                    idle(page);toolbar(page,f'A3 idle {width}');check(not page.locator('#gfBusyBadge').is_visible(),'A3-03 busy clears '+str(width))
                    page.evaluate('window.__overviewFail=true'); page.locator('#gfRefresh').click();page.locator('#gfLoadBadge').wait_for(state='visible');page.wait_for_function("document.querySelector('#gfLoadBadge').textContent==='Fehler'")
                    check(not page.locator('#gfBusyBadge').is_visible() and page.locator('#gfGlobalNotice').is_visible(),'A3-03 error without stuck busy '+str(width))
                    toolbar(page,f'A3 error {width}');ctx.close()
                ctx,page=setup(390,layouts={'care':'{broken json'});choose(page,'care');care_ready(page);check(order(page)==['power','soc','state','care','comparison'],'A2-05 malformed storage fallback');ctx.close()
                ctx,page=setup(390,denied=True);choose(page,'care');care_ready(page);page.locator('#gfCarePanel [data-gf-lane-move="up"]').click();chosen=order(page);choose(page,'grid');choose(page,'care');check(order(page)==chosen,'A2-05 storage denied session fallback');ctx.close()
                ctx,page=setup(640,dpr=2);choose(page,'care');care_ready(page);page.locator('#gfCarePanel [data-gf-lane-toggle]').press('Enter');check(not page.locator('#gfCareBody').is_visible(),'A2-06 1280px/200% effective viewport equivalent');toolbar(page,'A3-04 1280px/200% effective viewport equivalent');ctx.close()
                ctx,page=setup(390,disabled=True);check(not page.locator('#gfCarePanel').is_visible(),'A2-07 disabled policy default view');choose(page,'care');page.wait_for_function("document.querySelector('#gfCareEpisodeList').textContent.includes('Keine belegte Care-Episode')");check(page.locator('#gfCareEpisodeList [data-gf-care-episode]').count()==0,'A2-07 no phantom episodes');ctx.close()
            finally:
                browser.close()
        check(before==[sha256_file(p) for p in (graph_db,journal_db,inactive_graph,inactive_journal)],'read-only SQLite hashes')
        check(not errors,f'no JS errors: {errors}')
        client.close();inactive.close()
    return {'status':'PASS','checks':checks,'requests':len(requests),'javascript_errors':errors,'chartjs':bundle,'storage':'explicit browser Storage API contract double; native persistent reload pending','zoom':'effective viewport equivalent only; true browser zoom/physical iOS pending','field':'NOT_EVALUABLE','release':'RELEASE_HOLD'}


def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--output-dir',type=Path,required=True);ap.add_argument('--chromium',default='/usr/bin/chromium');args=ap.parse_args();args.output_dir.mkdir(parents=True,exist_ok=True)
    result=run(args.output_dir,args.chromium);(args.output_dir/'report.json').write_text(json.dumps(result,indent=2,ensure_ascii=False)+'\n');print(f"{result['status']}: {len(result['checks'])} checks")

if __name__=='__main__': main()
