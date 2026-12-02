#!/usr/bin/env python3
"""Build-only, entirely offline K01–K07 browser smoke (requires Playwright+Chromium).

Usage: python3 tools/v18_1_0_block_a_browser_smoke.py /tmp/zec-browser-evidence
Not a Pi runtime/install dependency. All test transport is in-memory.
"""
from pathlib import Path
from urllib.parse import urlsplit
import time, copy, json, sys, re
from playwright.sync_api import sync_playwright
R=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(R))
from web_ui import build_status_view_payload
from status_page_v2 import render_status_page_v2
OUT=Path(sys.argv[1]).resolve() if len(sys.argv)>1 else Path.cwd()
OUT.mkdir(parents=True, exist_ok=True)
cfg={'MAX_SOC_PERCENT':99,'MIN_SOC_PERCENT':10,'ZENDURE_BATTERY_CAPACITY_WH':5000,
     'MAX_CHARGE_POWER_W':2400,'MAX_DISCHARGE_POWER_W':2400,'SECOND_BATTERY_INTEGRATION_ENABLED':True,
     'SECOND_BATTERY_DISPLAY_NAME':'SMA Sunny Island',
     'SECOND_BATTERY_CAPACITY_WH':13000,'SECOND_BATTERY_MAX_CHARGE_POWER_W':2300,
     'SECOND_BATTERY_MAX_DISCHARGE_POWER_W':2600,'SECOND_BATTERY_DISPLAY_MAX_SOC_PERCENT':80,'UI_MODE':'standard'}
snap={'battery_soc':50,'actual_zendure_system_signed_power':0,'current_mode':'HOLD','target_final_w':0,
      'soc_valid':True,'soc_fresh':True,'last_soc_update_age_seconds':1,
      'sma_battery_soc':60,'sma_battery_display_power':0,'second_battery_data_valid':True,
      'second_battery_data_fresh':True,'primary_storage_current_discharge_floor_supported':True,
      'primary_storage_current_discharge_floor_soc_percent':20,'primary_storage_current_discharge_floor_valid':True,
      'primary_storage_current_discharge_floor_fresh':True}
status=build_status_view_payload(cfg,snap)
state={
 'status':status,
 'live':{'server_epoch_ms':int(time.time()*1000)+100000,
         'grid':{'power_w':0,'fresh':True,'age_s':0,'max_charge_w':2400,'max_discharge_w':2400},
         'primary':{'present':True,'power_w':None,'soc_percent':0,'soc_fresh':True,'fresh':False,'age_s':50,'max_charge_w':2300,'max_discharge_w':2600},
         'zendure':{'power_w':None,'soc_percent':None,'soc_fresh':False,'fresh':False,'age_s':50,'max_charge_w':2400,'max_discharge_w':2400}},
 'logs':[]}

def route(req):
    path=urlsplit(req.request.url).path
    state['logs'].append(path)
    if path=='/':
        html=render_status_page_v2(cfg,state['status'],analysis_available=False,analysis_port=8081)
        req.fulfill(body=html,content_type='text/html; charset=utf-8');return
    if path.startswith('/static/'):
        f=R/path.lstrip('/')
        if f.exists() and f.is_file():
            req.fulfill(body=f.read_bytes(),content_type=('text/javascript' if f.suffix=='.js' else 'text/css' if f.suffix=='.css' else 'application/octet-stream'));return
    if path=='/status-view-data':
        req.fulfill(body=json.dumps(state['status']),content_type='application/json');return
    if path=='/status-live-data':
        state['live']['server_epoch_ms']+=100
        req.fulfill(body=json.dumps(state['live']),content_type='application/json');return
    req.fulfill(status=404,body='{}',content_type='application/json')

with sync_playwright() as p:
    browser=p.chromium.launch(headless=True,executable_path='/usr/bin/chromium',args=['--no-sandbox'])
    page=browser.new_page(viewport={'width':390,'height':844},device_scale_factor=1)
    errors=[]
    page.on('pageerror',lambda err:errors.append(str(err)))
    html=render_status_page_v2(cfg,status,analysis_available=False,analysis_port=8081)
    # Browser test is entirely offline: no localhost or network navigation.
    html=re.sub(r'<link[^>]*href="/static/[^>]*>', '', html)
    html=re.sub(r'<script[^>]*src="/static/[^>]*></script>', '', html)
    page.set_content(html,wait_until='domcontentloaded')
    page.add_style_tag(content=(R/'static/status_v2.css').read_text())
    page.evaluate("""(data) => {
        window.__testStatus = data.status;
        window.__testLive = data.live;
        window.fetch=async (url) => {
            const path=String(url);
            let response={};
            if(path.startsWith('/status-view-data')) response=window.__testStatus;
            else if(path.startsWith('/status-live-data')) { window.__testLive.server_epoch_ms+=100; response=window.__testLive; }
            else if(path.startsWith('/grid-mini-data')) response={points:[],window_minutes:15,minutes:15};
            else if(path.startsWith('/storage-soc-day-data')) response={date:new Date().toISOString().slice(0,10),points:[],is_today:true,source:'test'};
            return {ok:true,status:200,json:async()=>JSON.parse(JSON.stringify(response))};
        };
    }""",state)
    page.add_script_tag(content=(R/'static/status_v2.js').read_text())
    page.wait_for_timeout(1100)
    def v(path):
        return page.locator('[data-zec="'+path+'"]').first.inner_text()
    def check(m,condition):
        print(('PASS' if condition else 'FAIL'),m)
        if not condition:raise AssertionError(m)
    print('polls',state['logs'][:12]); print('errors',errors[:3])
    check('K01 false SOC never 0',page.locator('[data-ring="zendure"] .zec-soc-ring-inner strong').inner_text()=='—')
    check('K01 primary real SOC zero',page.locator('[data-ring="primary"] .zec-soc-ring-inner strong').inner_text()=='0 %')
    check('K05a primary charge and discharge both',v('primary.remaining_charge').startswith('80 %') and v('primary.remaining_discharge').startswith('0 %'))
    check('K05a Zendure unknown both',v('zendure.remaining_charge')=='—' and v('zendure.remaining_discharge')=='—')
    check('K02 stale actual is unknown',v('zendure.actual')=='—' and v('primary.actual')=='—')
    check('K05b neutral track present',page.locator('[data-zec-row="zendure.power_meter"]').is_visible())
    # positive/negative/neutral live transitions with no structure update
    state['live']['zendure'].update(power_w=0,fresh=True,soc_percent=99,soc_fresh=True,age_s=0)
    state['live']['primary'].update(power_w=0,fresh=True,soc_percent=80,soc_fresh=True,age_s=0)
    page.evaluate('(live)=>{live.server_epoch_ms=Math.max(window.__testLive.server_epoch_ms+100000,Date.now()+100000);window.__testLive=live;}',state['live'])
    page.wait_for_timeout(1200)
    print('limited actual:',repr(v('zendure.state')),page.locator('[data-ring="zendure"] .zec-soc-ring-inner strong').inner_text())
    check('K07 limited 99 is not full',v('zendure.state')=='Max-SoC erreicht')
    check('K07 primary display upper=80 not full',v('primary.status')=='neutral')
    state['live']['zendure']['soc_percent']=100
    page.evaluate('(live)=>{live.server_epoch_ms=Math.max(window.__testLive.server_epoch_ms+100000,Date.now()+100000);window.__testLive=live;}',state['live'])
    page.wait_for_timeout(1200)
    print('K07 measured actual:',repr(v('zendure.state')), 'ring:',page.locator('[data-ring="zendure"] .zec-soc-ring-inner strong').inner_text())
    check('K07 measured full',v('zendure.state')=='voll')
    for watts,expected,status_word in [(30,'neutral','nahe neutral'),(31,'charge','lädt'),(-31,'discharge','entlädt'),(0,'neutral','voll')]:
        state['live']['zendure']['power_w']=watts
        page.evaluate('(live)=>{live.server_epoch_ms=Math.max(window.__testLive.server_epoch_ms+100000,Date.now()+100000);window.__testLive=live;}',state['live'])
        page.wait_for_timeout(1200)
        meter=page.locator('[data-zec-row="zendure.power_meter"]')
        check(f'K05b direction {watts}',meter.evaluate('(el) => el.classList.contains("is-"+"'+expected+'")'))
        print('state',watts,repr(v('zendure.state')),'expected',status_word)
        check(f'K03 status {watts}',v('zendure.state')==status_word)
    # K06: an older live response must never override a newer observation.
    page.evaluate('''() => { window.__testLive.server_epoch_ms=1; window.__testLive.zendure.power_w=1500; }''')
    page.wait_for_timeout(1150)
    check('K06 old live response ignored',v('zendure.actual')=='0 W' and v('zendure.state')=='voll')
    # K06: a late but older structural HTTP response cannot re-age the cards.
    page.evaluate('''() => {
      window.__testStatus.snapshot_epoch_ms=1;
      window.__testStatus.zendure.actual='-1999 W';
      window.__testStatus.zendure.units[0].state_text='entlädt';
    }''')
    page.wait_for_timeout(3150)
    check('K06 older structure cannot overwrite fresh cards',v('zendure.actual')=='0 W' and v('zendure.state')=='voll')
    # CSS + responsive: no page-level horizontal overflow
    for w in (320,375,390,430,1280,1769):
        page.set_viewport_size({'width':w,'height':844})
        page.wait_for_timeout(100)
        overflow=page.evaluate('document.documentElement.scrollWidth-window.innerWidth')
        check(f'width {w} horizontal overflow <= 2px',overflow<=2)
    page.set_viewport_size({'width':390,'height':844})
    page.screenshot(path=str(OUT/'BLOCK_A_BROWSER_390.png'),full_page=True)
    page.set_viewport_size({'width':1280,'height':900})
    page.screenshot(path=str(OUT/'BLOCK_A_BROWSER_1280.png'),full_page=True)
    check('runtime pageerrors',not errors)
    print('RESULT: BROWSER BLOCK A PASS')
    browser.close()
