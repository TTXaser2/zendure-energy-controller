#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Offline Chromium: real UI and settings registry; isolated ASGI settings writes only.
Status values are synthetic UI fixtures, not hardware evidence. No network or Pi.
"""
import argparse, copy, hashlib, json, re, sys, tempfile, zipfile
from pathlib import Path
from unittest.mock import patch
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from playwright.sync_api import sync_playwright
from fastapi.testclient import TestClient
from config_manager import ConfigManager, DEFAULT_CONFIG
from state import ControllerState
from web_ui import build_status_view_payload, create_app, build_settings_page
from status_page_v2 import render_status_page_v2
from tests.test_v16_2_0_status_ui_field_acceptance import _cfg, _snap


def run(out, baseline):
    out.mkdir(parents=True, exist_ok=True)
    checks, errors, geometry, requests = [], [], [], []
    def check(ok, name, details=None):
        checks.append({'name':name,'pass':bool(ok),'details':details})
        print(('PASS ' if ok else 'FAIL ')+name, flush=True)
    def clean(html):
        return re.sub(r'<link[^>]*href="/static/[^>]*>', '', re.sub(r'<script[^>]*src="[^"\n]+"[^>]*></script>', '', html))
    def mount(page, html, styles):
        page.route('**/*', lambda r:r.abort())
        page.on('pageerror', lambda e:errors.append(str(e)))
        page.set_content(clean(html), wait_until='domcontentloaded')
        for css in styles: page.add_style_tag(content=css)
    css=(ROOT/'static/status_v2.css').read_text()
    with zipfile.ZipFile(baseline) as z:
        oldcss=z.read(next(n for n in z.namelist() if n.endswith('/static/status_v2.css'))).decode()
    with tempfile.TemporaryDirectory(prefix='zec-wp1-settings-') as tmp, sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path='/usr/bin/chromium',headless=True,args=['--no-sandbox'])
        try:
            for mode in ('standard','expert'):
                cfg=_cfg(UI_MODE=mode);snap=_snap()
                payload=build_status_view_payload(cfg,snap)
                payload['zendure']['command_warning']='Synthetische Warnung für Browserprüfung.\nReadback fehlt; die Gerätewirkung ist nicht bestätigt.'
                payload['zendure']['command_warning_title']='Warnung 2'
                payload['mode']['reason']='Mehrzeiliger synthetischer Betriebsgrund zur geometrischen Prüfung bei ausstehendem Readback'
                html=render_status_page_v2(cfg,payload,analysis_available=False,analysis_port=8081)
                page=browser.new_page(viewport={'width':1280,'height':900},has_touch=True,reduced_motion='reduce')
                mount(page,html,[oldcss]);
                def measure():
                    return page.locator('.zec-main-grid > .zec-card').evaluate_all('''els=>els.map(e=>{const r=e.getBoundingClientRect(),f=e.querySelector('footer').getBoundingClientRect();return {card:e.dataset.card,top:r.top,bottom:r.bottom,height:r.height,footer:f.bottom<=r.bottom+1&&f.top>=r.top,scroll:e.scrollHeight<=e.clientHeight+2}})''')
                def measure_storage_text():
                    # Text ranges, not just row/card boxes: grid children can
                    # paint outside their own columns or collide with each other.
                    return page.evaluate("""()=>{
                        const rows=[];
                        const textRects=e=>{const r=document.createRange();r.selectNodeContents(e);return Array.from(r.getClientRects()).filter(x=>x.width>0&&x.height>0)};
                        for(const row of document.querySelectorAll('.zec-storage-details .zec-detail-row')){
                            const a=row.querySelector(':scope > span'),b=row.querySelector(':scope > strong');
                            if(!a||!b||!row.getClientRects().length)continue;
                            const box=row.getBoundingClientRect(),card=row.closest('[data-card]'),cb=card.getBoundingClientRect();
                            const labels=textRects(a),values=textRects(b);
                            const overflow=[...labels,...values].some(r=>r.left<box.left-1||r.right>box.right+1||r.top<box.top-1||r.bottom>box.bottom+1||r.left<cb.left-1||r.right>cb.right+1);
                            const collision=labels.some(x=>values.some(y=>Math.min(x.right,y.right)-Math.max(x.left,y.left)>1&&Math.min(x.bottom,y.bottom)-Math.max(x.top,y.top)>1));
                            rows.push({card:card.dataset.card,label:a.textContent,value:b.textContent,overflow,collision});
                        }
                        return rows;
                    }""")
                def check_storage_text(tag):
                    rows=measure_storage_text()
                    check(len(rows)==10 and {r['card'] for r in rows}=={'zendure','primary'} and not any(r['overflow'] or r['collision'] for r in rows),f'UIH {mode} {tag} storage metric text contained and disjoint',rows)
                before=measure();geometry.append({'mode':mode,'old':before})
                page.add_style_tag(content=css[len(oldcss):] if css.startswith(oldcss) else css)
                for width in (1121,1280,1450,1451,1700,1701,1769,1920,320,375,390,430,768,1120):
                    page.set_viewport_size({'width':width,'height':900});page.wait_for_timeout(80)
                    m=measure();geometry.append({'mode':mode,'width':width,'new':m})
                    if width>=1121:check(max(x['bottom'] for x in m)-min(x['bottom'] for x in m)<=1,f'UIH-01 {mode} {width} row bottom',m)
                    check(all(x['footer'] for x in m),f'UIH-02 {mode} {width} footer contained',m)
                    check_storage_text(str(width))
                    if width in (1280,390):page.screenshot(path=str(out/f'status_{mode}_{width}.png'),full_page=True)
                # Exercise the original runtime warning control with synthetic data
                # and the genuine status JS. No real command or device call.
                page.evaluate("""p=>{window.__status=p;Object.defineProperty(window,'localStorage',{value:{getItem:()=>null,setItem:()=>{}}});window.fetch=async path=>{const u=String(path);const v=u.startsWith('/status-view-data')?{...window.__status,snapshot_epoch_ms:Date.now()}:u.startsWith('/status-live-data')?{server_epoch_ms:Date.now(),grid:{fresh:true,power_w:80},zendure:{fresh:true,soc_fresh:true,power_w:0,soc_percent:50},primary:{present:true,fresh:true,soc_fresh:true,power_w:0,soc_percent:60}}:u.startsWith('/grid-mini-data')?{points:[]}:{};return {ok:true,status:200,json:async()=>v}}}""",payload)
                page.add_script_tag(path=str(ROOT/'static/status_v2.js'))
                chip=page.locator('[data-zec-warning="zendure"]');pop=page.locator('#zecInfoPopover')
                for width in (1280,390):
                    page.set_viewport_size({'width':width,'height':900});page.wait_for_timeout(100);chip.scroll_into_view_if_needed()
                    prior=measure()
                    if width==390:chip.tap()
                    else:chip.press('Enter')
                    check(pop.is_visible() and ('is-mobile-panel' in (pop.get_attribute('class') or ''))==(width==390),f'UIH-02 {mode} {width} warning detail opens')
                    check([x['height'] for x in prior]==[x['height'] for x in measure()],f'UIH-02 {mode} {width} warning popover height neutral')
                    page.keyboard.press('Escape');check(not pop.is_visible(),f'UIH-02 {mode} {width} escape closes')
                page.set_viewport_size({'width':1280,'height':900})
                normal=copy.deepcopy(payload);normal['zendure']['command_warning']='';normal['mode']['reason']='Zielbereich erreicht'
                page.evaluate('p=>window.__status=p',normal);chip.wait_for(state='hidden',timeout=6000)
                m=measure();check(max(x['bottom'] for x in m)-min(x['bottom'] for x in m)<=1,f'UIH-01 {mode} runtime warning cleared');check_storage_text('warning cleared')
                page.evaluate('p=>window.__status=p',payload);chip.wait_for(state='visible',timeout=6000)
                m=measure();check(max(x['bottom'] for x in m)-min(x['bottom'] for x in m)<=1,f'UIH-01 {mode} runtime warning restored');check_storage_text('warning restored')
                page.close()
            # Actual registry model, isolated settings endpoints. No lifespan or device publisher.
            config=Path(tmp)/'config.json'; cfg=dict(DEFAULT_CONFIG, DEVICE_ID='TESTDEVICE',HEADLESS_MODE=False,OPERATIONAL_EVENTS_DB_PATH=str(Path(tmp)/'events.sqlite3'),MEASUREMENT_DB_PATH=str(Path(tmp)/'measurements.sqlite3'))
            config.write_text(json.dumps(cfg)); manager=ConfigManager(str(config));manager.load()
            client=TestClient(create_app(manager,ControllerState()))
            page=browser.new_page(viewport={'width':1280,'height':900},has_touch=True,reduced_motion='reduce')
            mount(page,build_settings_page(manager.get()),[css,(ROOT/'static/settings_v2.css').read_text()])
            def bridge(_,path,method,body,headers):
                if (method,path) not in {('GET','/settings/model'),('GET','/status-view-data'),('POST','/settings/preview'),('POST','/settings/commit')}:
                    raise ValueError('unexpected endpoint '+method+' '+path)
                requests.append({'method':method,'path':path})
                response=client.request(method,path,json=json.loads(body) if body else None,headers={'Origin':'http://testserver',**headers})
                return {'status':response.status_code,'data':response.json()}
            page.expose_binding('__settingsBridge',bridge)
            page.evaluate('''()=>{const data={};Object.defineProperty(window,'localStorage',{value:{getItem:k=>data[k]??null,setItem:(k,v)=>data[k]=String(v)}});window.fetch=async (path,opt={})=>{const r=await window.__settingsBridge(String(path),opt.method||'GET',opt.body||null,opt.headers||{});return {ok:r.status>=200&&r.status<300,status:r.status,json:async()=>r.data,clone(){return this}}}}''')
            page.add_script_tag(path=str(ROOT/'static/settings_v2.js'));page.evaluate("window.dispatchEvent(new Event('DOMContentLoaded'))")
            page.locator('.settings-category-sticky h1').wait_for(timeout=15000)
            def cat(name):
                if page.viewport_size['width']<=820:page.locator('#mobileMenu').click()
                page.locator('#settingsNav .category-link').filter(has_text=name).first.click()
                page.wait_for_timeout(100)
            def nav_contract():
                return page.evaluate('''()=>{const secs=[...document.querySelectorAll('.category-panel .section-block[id]')],sel=document.querySelector('#settingsSectionJump');return {sections:secs.map(s=>({id:s.id,name:s.querySelector('h2').textContent})),options:sel?[...sel.options].map(o=>({id:o.value,name:o.textContent})):[],unique:new Set(secs.map(s=>s.id)).size===secs.length}}''')
            for mode in ('standard','expert'):
                page.locator(f'[data-mode="{mode}"]').click();cat('Schnittstellen & Datenquellen')
                for width in (320,375,390,430,768,1280,1769):
                    page.set_viewport_size({'width':width,'height':900});page.wait_for_timeout(100)
                    d=nav_contract();check(d['unique'] and d['options']==(d['sections'] if len(d['sections'])>1 else []),f'UIN-01 {mode} {width} exact visible registry order',d)
                    if len(d['options'])>1:
                        dest=d['options'][-1]['id'];page.locator('#settingsSectionJump').select_option(dest);page.locator('#settingsSectionGo').press('Enter');page.wait_for_timeout(100)
                        g=page.evaluate('''id=>{const main=document.querySelector('.settings-main'),head=document.querySelector('.settings-category-sticky'),h=document.getElementById(id+'-title'),a=main.getBoundingClientRect(),b=head.getBoundingClientRect(),c=h.getBoundingClientRect();return {sticky:b.top>=a.top-1&&b.top<=a.top+17,heading:c.top>=b.bottom-1&&c.bottom<=a.bottom,focus:document.activeElement===h,overflow:main.scrollWidth<=main.clientWidth+1}}''',dest)
                        check(all(g.values()),f'UIN-02 {mode} {width} jump geometry and focus',g)
                    if width in (320,1280):page.screenshot(path=str(out/f'settings_{mode}_{width}.png'))
                page.set_viewport_size({'width':1280,'height':900})
                for name in page.locator('#settingsNav .category-link').evaluate_all("els=>els.map(e=>e.children[1].textContent)"):
                    cat(name);d=nav_contract();check(d['unique'] and d['options']==(d['sections'] if len(d['sections'])>1 else []),f'UIN-01 {mode} {name} visibility',{'count':len(d['sections'])})
            check(not any(x['method']=='POST' for x in requests),'UIN-03 navigation made no write calls')
            # Search routing, dirty draft, mobile drawer, native help and real
            # isolated preview/commit (no product config or running service).
            page.locator('[data-mode="expert"]').click();cat('AUTO-Regelung')
            page.locator('#openSearch').click();page.locator('#settingsSearch').fill('DEADBAND_W')
            page.locator('[data-result="DEADBAND_W"]').click();page.wait_for_timeout(300)
            field=page.locator('[data-setting="DEADBAND_W"]');field.wait_for()
            check(field.evaluate("e=>{const a=e.getBoundingClientRect(),b=document.querySelector('.settings-category-sticky').getBoundingClientRect();return a.top>=b.bottom-1}"),'UIN-03 search field below sticky header')
            initial=manager.get()['DEADBAND_W'];new=95 if initial!=95 else 96
            control=field.locator('[data-key="DEADBAND_W"]');control.fill(str(new));control.press('Tab');page.wait_for_timeout(150)
            check(page.locator('#reviewChanges').is_enabled() and manager.get()['DEADBAND_W']==initial,'UIN-04 change remains draft, config unchanged')
            cat('Schnittstellen & Datenquellen');page.locator('#settingsSectionJump').select_option(index=1);page.locator('#settingsSectionGo').click();page.wait_for_timeout(80)
            page.set_viewport_size({'width':390,'height':900});cat('AUTO-Regelung')
            field=page.locator('[data-setting="DEADBAND_W"]');check(field.locator('[data-key="DEADBAND_W"]').input_value()==str(new),'UIN-04 category and mobile drawer preserved draft')
            page.locator('.settings-category-sticky [data-help-category]').click()
            check(page.locator('#helpModal').is_visible(),'UIN-03 category help still opens');page.keyboard.press('Escape')
            check(not page.locator('#helpModal').is_visible(),'UIN-03 category help closes')
            page.locator('#reviewChanges').click();page.locator('#previewModal.open').wait_for(timeout=10000)
            check(manager.get()['DEADBAND_W']==initial,'UIN-04 preview does not commit')
            page.locator('#previewBack').click();check(page.locator('#reviewChanges').is_enabled(),'UIN-04 closing preview retains draft')
            page.locator('#reviewChanges').click();page.locator('#previewModal.open').wait_for(timeout=10000)
            for confirmation in page.locator('[data-confirm]').all():confirmation.check()
            page.locator('#commitChanges').click();page.wait_for_function("()=>!document.querySelector('#previewModal').classList.contains('open') && document.querySelector('#reviewChanges').disabled",timeout=10000)
            check(manager.get()['DEADBAND_W']==new,'UIN-04 explicit isolated commit updates intended key only')
            check(sum(x['path']=='/settings/commit' for x in requests)==1,'UIN-04 exactly one explicit commit')
            page.close();check(not errors,'no JS errors',errors)
        finally:
            browser.close()
            (out/'result.json').write_text(json.dumps({'checks':checks,'geometry':geometry,'requests':requests,'errors':errors,'scope':'synthetic status HTML geometry; settings real registry and isolated ASGI transport; storage double; not field QA'},ensure_ascii=False,indent=2))
    return 0 if checks and all(c['pass'] for c in checks) else 1

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);p.add_argument('--baseline',type=Path,required=True);a=p.parse_args();sys.exit(run(a.output,a.baseline))
