#!/usr/bin/env python3
"""Offline browser B01 status card: persistent-age presentation only.

No Raspberry Pi, database, hardware or network access. Playwright/Chromium is
build-only and never becomes an installation prerequisite.
"""
from __future__ import annotations

import re
import sys
import time
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from web_ui import build_status_view_payload
from status_page_v2 import render_status_page_v2

OUT=Path(sys.argv[1]).resolve() if len(sys.argv)>1 else Path.cwd()
OUT.mkdir(parents=True,exist_ok=True)
CFG={'BATTERY_CARE_ENABLED':True,'MAX_SOC_PERCENT':99,
     'MIN_SOC_PERCENT':10,'MAX_CHARGE_POWER_W':2400,
     'MAX_DISCHARGE_POWER_W':2400,'UI_MODE':'standard'}
SNAP={'current_mode':'AUTO','battery_soc':78,
      'soc_valid':True,'soc_fresh':True,'last_soc_update_age_seconds':1,
      'actual_zendure_system_signed_power':0,
      'care_in_season':True,'care_policy_valid':True,
      'care_effective_discharge_floor_soc':20}
NOW=time.time()
expected='100 % SoC zuletzt vor 2 Tagen'
payload=build_status_view_payload(CFG,SNAP,
    full_soc_observed_epoch=NOW-2*86400)
assert payload['zendure']['care']['full_soc_line']==expected
html=render_status_page_v2(CFG,payload,analysis_available=False,analysis_port=8081)
html=re.sub(r'<link[^>]*href="/static/[^>]*>','',html)
html=re.sub(r'<script[^>]*src="/static/[^>]*></script>','',html)

def check(name,ok):
 print(('PASS' if ok else 'FAIL'),name,flush=True)
 if not ok:raise AssertionError(name)

with sync_playwright() as pw:
 browser=pw.chromium.launch(headless=True,executable_path='/usr/bin/chromium',args=['--no-sandbox'])
 page=browser.new_page(viewport={'width':1280,'height':900})
 errors=[]
 page.on('pageerror',lambda e:errors.append(str(e)))
 page.set_content(html,wait_until='domcontentloaded')
 page.add_style_tag(content=(ROOT/'static/status_v2.css').read_text())
 page.evaluate('''(status)=>{
   window.__careStatus=status;
   window.fetch=async (url)=>{
     if(String(url).includes('status-view-data'))return {ok:true,json:async()=>window.__careStatus};
     if(String(url).includes('status-live-data'))return {ok:true,json:async()=>({})};
     if(String(url).includes('grid-mini-data'))return {ok:true,json:async()=>({points:[]})};
     if(String(url).includes('storage-soc-day-data'))return {ok:true,json:async()=>({points:[],date:'2026-11-06'})};
     return {ok:true,json:async()=>({})};
   };
 }''',payload)
 page.add_script_tag(content=(ROOT/'static/status_v2.js').read_text())
 label=page.locator('[data-zec-care-full-soc]')
 check('B01 first render correct age',label.is_visible() and label.inner_text()==expected)
 check('B01 Max-SoC under 100 helper exists in existing dialog',
       'ZEC startet dafür keine eigene Kalibrierladung' in page.content())
 page.wait_for_timeout(3400)
 check('B01 3-s structural refresh remains stable',label.is_visible() and label.inner_text()==expected)
 for width in (320,375,390,430,1280,1769):
  page.set_viewport_size({'width':width,'height':844})
  page.wait_for_timeout(80)
  overflow=page.evaluate('document.documentElement.scrollWidth-window.innerWidth')
  check(f'B01 viewport {width} no horizontal overflow',overflow<=2)
  if width in (390,1280):page.screenshot(path=str(OUT/f'BLOCK_C_B01_{width}.png'),full_page=True)
 # No time is inferred for unknown history, and care-off hides the row.
 unknown=build_status_view_payload(CFG,SNAP,full_soc_observed_epoch=None)
 page.evaluate('(x)=>{window.__careStatus=x}',unknown)
 page.wait_for_timeout(3500)
 check('B01 unknown history renders dash',label.is_visible() and '—' in label.inner_text())
 disabled=dict(CFG,BATTERY_CARE_ENABLED=False)
 off=build_status_view_payload(disabled,dict(SNAP,care_in_season=False),full_soc_observed_epoch=NOW)
 page.evaluate('(x)=>{window.__careStatus=x}',off)
 page.wait_for_timeout(3500)
 check('B01 disabled Care hides full-SOC line',label.is_hidden())
 check('B01 no JS runtime errors',not errors)
 browser.close()
