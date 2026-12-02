#!/usr/bin/env python3
"""Entirely offline, build-only Playwright/Chromium G01/G02/G03/G04 smoke.

Usage: python tools/v18_1_0_block_b_browser_smoke.py /tmp/zec_block_b_browser
Not an operational Raspberry Pi dependency. No real HTTP or hardware requests.
"""
from __future__ import annotations

import json
import re
import sys
from datetime import date, timedelta
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from web_ui import build_status_view_payload
from status_page_v2 import render_status_page_v2

OUT = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path.cwd()
OUT.mkdir(parents=True, exist_ok=True)
cfg = {
    'MAX_SOC_PERCENT': 99, 'MIN_SOC_PERCENT': 10, 'ZENDURE_BATTERY_CAPACITY_WH': 5000,
    'MAX_CHARGE_POWER_W': 2400, 'MAX_DISCHARGE_POWER_W': 2400,
    'SECOND_BATTERY_INTEGRATION_ENABLED': True,
    'SECOND_BATTERY_DISPLAY_NAME': 'SMA Sunny Island', 'SECOND_BATTERY_CAPACITY_WH': 13000,
    'SECOND_BATTERY_MAX_CHARGE_POWER_W': 2300, 'SECOND_BATTERY_MAX_DISCHARGE_POWER_W': 2600,
}
snap = {
    'battery_soc': 50, 'actual_zendure_system_signed_power': 0,
    'current_mode': 'HOLD', 'target_final_w': 0,
    'soc_valid': True, 'soc_fresh': True, 'last_soc_update_age_seconds': 1,
    'sma_battery_soc': 60, 'sma_battery_display_power': 0,
    'second_battery_data_valid': True, 'second_battery_data_fresh': True,
    'primary_storage_current_discharge_floor_supported': True,
    'primary_storage_current_discharge_floor_soc_percent': 20,
    'primary_storage_current_discharge_floor_valid': True,
    'primary_storage_current_discharge_floor_fresh': True,
}
status = build_status_view_payload(cfg, snap)
html = render_status_page_v2(cfg, status, analysis_available=False, analysis_port=8081)
html = re.sub(r'<link[^>]*href="/static/[^>]*>', '', html)
html = re.sub(r'<script[^>]*src="/static/[^>]*></script>', '', html)

with sync_playwright() as pw:
    browser = pw.chromium.launch(headless=True, executable_path='/usr/bin/chromium', args=['--no-sandbox'])
    page = browser.new_page(viewport={'width': 1280, 'height': 900}, device_scale_factor=1, has_touch=True)
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.set_content(html, wait_until='domcontentloaded')
    page.add_style_tag(content=(ROOT / 'static/status_v2.css').read_text())
    page.evaluate('''(status) => {
        window.__blockBStatus = status;
        window.__socDelayMs = 800;
        window.__socCallCount = 0;
        window.__socPayload = (day) => ({
          date: day, is_today: day === (new Date().getFullYear()+'-'+String(new Date().getMonth()+1).padStart(2,'0')+'-'+String(new Date().getDate()).padStart(2,'0')),
          points: [
           {minute:0,time:'00:00',zendure_soc:45,primary_soc:50,zendure_power_w:0,primary_power_w:0},
           {minute:480,time:'08:00',zendure_soc:19,primary_soc:29,zendure_power_w:269,primary_power_w:1470},
           {minute:960,time:'16:00',zendure_soc:64,primary_soc:85,zendure_power_w:100,primary_power_w:300}
          ],
          unit_labels:['Zendure'], primary_storage_present:true, primary_storage_display_name:'SMA Sunny Island',
          zendure_unit_count:1,source:'offline-test',complete:true,
          config_segments:[{start_minute:0,end_minute:1440,known:true,min_soc:15,max_soc:99,reserve_soc:35,night_start:'21:30',night_end:'05:30'}],
          care_graph_lines:[{kind:'configured_seasonal_auto_policy',start_minute:0,end_minute:1440,effective_discharge_floor_soc:17}],
          care_graph_events:{items:Array.from({length:45},(_,i)=>({minute:480,event_id:i+1,kind:i===1?'failure_confirmed':'stage_transition',stage_from:'NONE',stage_to:'PV_PRIORITY_REQUESTED'}))},
          last_point_at:'16:00',cache_status:'hit'
        });
        window.fetch = async (url,{signal}={}) => {
          const path=String(url);
          if(path.startsWith('/storage-soc-day-data')){
            window.__socCallCount += 1;
            const query = new URL('http://example.invalid'+path);
            const day=query.searchParams.get('date');
            const delay=window.__socDelayMs;
            await new Promise((resolve,reject)=>{
              const timer=setTimeout(resolve,delay);
              signal?.addEventListener('abort',()=>{clearTimeout(timer);const error=new Error('Aborted');error.name='AbortError';reject(error);},{once:true});
            });
            return {ok:true,status:200,json:async()=>window.__socPayload(day)};
          }
          if(path.startsWith('/status-view-data'))return {ok:true,status:200,json:async()=>window.__blockBStatus};
          if(path.startsWith('/status-live-data'))return {ok:true,status:200,json:async()=>({})};
          if(path.startsWith('/grid-mini-data'))return {ok:true,status:200,json:async()=>({points:[],window_minutes:15})};
          return {ok:true,status:200,json:async()=>({})};
        };
    }''', status)
    page.add_script_tag(content=(ROOT / 'static/status_v2.js').read_text())
    def check(name, ok):
        print(('PASS' if ok else 'FAIL'), name, flush=True)
        if not ok:
            raise AssertionError(name)

    page.wait_for_timeout(120)
    check('G04 foreground spinner during initial load', page.locator('#storageSocLoading').is_visible())
    check('G04 spinner uses a circular indicator', page.locator('.zec-soc-spinner').count()==1)
    page.wait_for_function("document.querySelector('#storageSocLoading').hidden")
    check('G04 no lingering busy state', page.locator('#storageSocLoading').is_hidden())
    check('G04 one initial SOC API request', page.evaluate('window.__socCallCount') == 1)
    page.locator('#socCareGraphDetails').click()

    canvas = page.locator('#storageSocChart'); box=canvas.bounding_box()
    def move_at_y_fraction(frac):
        # X=480 minute for full-day scale, independent of pointer Y.
        canvas.hover(position={'x':42+(box['width']-54)/3,'y':box['height']*frac})
        page.wait_for_timeout(100)
    move_at_y_fraction(.90)
    tooltip=page.locator('#storageSocTooltip')
    check('G01 desktop tooltip present', tooltip.is_visible())
    first=tooltip.inner_text()
    check('G01 time and paired SOC/Power', '08:00' in first and '-SoC' in first and '-Leistung' in first)
    check('G01 dynamic primary name', 'SMA Sunny Island-SoC' in first and 'SMA Sunny Island-Leistung' in first)
    check('G01 historical primary limit remains unknown', 'SoC-Grenzen' in first and 'SMA Sunny Island\n—' in first)
    check('G01 Night reserve uses canonical label', 'Nachtreserve 35 %' in first)
    check('G01 45 Care events summarized without 45 entries', '45 Ereignisse' in first and 'Ladung nicht wirksam' in first and 'Gespeichertes Ereignis #' not in first)
    check('G01 warning preserved', tooltip.locator('.zec-chart-tooltip-row.is-warning').count()==1)
    check('G01 maximum two Care rows', tooltip.locator('.zec-chart-tooltip-section').count()==2 and tooltip.locator('.zec-chart-tooltip-section').last.evaluate('(el)=>{let n=0;while(el=el.nextElementSibling)n++;return n}')==2)
    top_above=float(tooltip.evaluate('el=>parseFloat(el.style.top)'))
    move_at_y_fraction(.10)
    second=tooltip.inner_text()
    top_below=float(tooltip.evaluate('el=>parseFloat(el.style.top)'))
    check('G02 selected X timestamp unchanged on vertical motion', '08:00' in second and '08:00' in first)
    check('G02 mouse-top tooltip moves below', top_below > top_above+15)
    move_at_y_fraction(.52)
    check('G02 hysteresis prevents switch at midpoint', float(tooltip.evaluate('el=>parseFloat(el.style.top)'))==top_below)
    move_at_y_fraction(.95)
    check('G02 return to above after hysteresis', float(tooltip.evaluate('el=>parseFloat(el.style.top)'))<top_below-15)
    rect=tooltip.bounding_box()
    check('G02 viewport clamp',rect['x']>=-1 and rect['y']>=-1 and rect['x']+rect['width']<=1281 and rect['y']+rect['height']<=901)
    page.screenshot(path=str(OUT/'BLOCK_B_G01_G02_1280.png'),full_page=True)

    # G04: date change has foreground spinner and old responses cannot win.
    page.evaluate('window.__socDelayMs=500')
    page.locator('#dayPrev').click()
    page.wait_for_timeout(100)
    check('G04 date change spinner appears', page.locator('#storageSocLoading').is_visible() and not page.locator('#storageSocLoading').evaluate('(el)=>el.classList.contains("is-background")'))
    page.wait_for_function("document.querySelector('#storageSocLoading').hidden")
    check('G04 spinner stops at date completion',page.locator('#storageSocLoading').is_hidden())
    # A same-date update is deliberately unobtrusive, with no curve removal.
    page.locator('#dayPrev').click()
    page.wait_for_function("document.querySelector('#storageSocLoading').hidden")
    page.evaluate('window.__socDelayMs=500')
    page.locator('#dayToday').click()
    page.wait_for_function("document.querySelector('#storageSocLoading').hidden")
    page.locator('#dayToday').click()
    page.wait_for_timeout(100)
    check('G04 same-day refresh is a small corner indicator',page.locator('#storageSocLoading').evaluate('(el)=>el.classList.contains("is-background")'))
    check('G04 previously rendered data remain during refresh',page.evaluate('document.querySelector("#storageSocChart").width>0'))
    page.wait_for_function("document.querySelector('#storageSocLoading').hidden")

    for width in (320,375,390,430,1280,1769):
        page.set_viewport_size({'width':width,'height':844})
        page.wait_for_timeout(650)
        overflow=page.evaluate('document.documentElement.scrollWidth-window.innerWidth')
        check(f'G02/G01 responsive viewport {width} no body overflow',overflow<=2)
    page.set_viewport_size({'width':390,'height':844})
    canvas=page.locator('#storageSocChart');box=canvas.bounding_box()
    canvas.tap(position={'x':42+(box['width']-54)/3,'y':box['height']*.8})
    page.wait_for_timeout(100)
    check('G02 mobile M1 displays inline details',page.locator('#storageSocMobileDetails').is_visible())
    check('G02 mobile floating tooltip hidden',page.locator('#storageSocTooltip').is_hidden())
    page.screenshot(path=str(OUT/'BLOCK_B_G01_G02_390.png'),full_page=True)
    check('no runtime JS exceptions',not errors)
    print('RESULT: BLOCK_B_BROWSER_PASS',flush=True)
    browser.close()
