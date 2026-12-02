#!/usr/bin/env python3
"""V18.1.1 offline browser contract: grid 1s/3s, truthful HOLD, Pi resource latch.

Build-only test, no host, Pi, telemetry source, or controller commands used.
"""
import json,re,sys,time
from pathlib import Path
from unittest.mock import patch
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tests import test_operation_priority
from web_ui import build_status_view_payload
from status_page_v2 import render_status_page_v2
OUT=Path(sys.argv[1]).resolve() if len(sys.argv)>1 else Path('/mnt/data/ZEC_V18_1_1_BROWSER_EVIDENCE')
OUT.mkdir(parents=True,exist_ok=True)
CFG={'MAX_SOC_PERCENT':99,'MIN_SOC_PERCENT':20,'ZENDURE_BATTERY_CAPACITY_WH':5300,
     'MAX_CHARGE_POWER_W':2400,'MAX_DISCHARGE_POWER_W':2400,'UI_MODE':'standard'}

def status(*,power=585,throttle_raw=0x50000):
    raw=int(throttle_raw)
    th={'available':True,'raw':hex(raw),
        'current':[label for bit,label in {0:'Unterspannung',1:'Frequenz begrenzt',2:'Drosselung aktiv',3:'Temperaturlimit aktiv'}.items() if raw&(1<<bit)],
        'historic':[label for bit,label in {16:'Unterspannung',17:'Frequenz begrenzt',18:'Drosselung',19:'Temperaturlimit'}.items() if raw&(1<<bit)]}
    metrics={'cpu_percent':12,'ram_used_percent':28,'ram_available_bytes':500_000_000,'temperature_c':43,
             'throttling':th,'captured_epoch':time.time(),'load':[0.1,0.2,0.3]}
    snap={'current_mode':'HOLD','control_reason':'DEADBAND','target_final_reason':'DEADBAND','active_limiters':['MIN_SOC'],
          'grid_power_valid':True,'raw_grid_power':power,'grid_power_age_seconds':1,
          'zendure_target_signed_power':0,'battery_soc':18,'soc_fresh':True,'soc_valid':True,
          'last_soc_update_age_seconds':1,'actual_zendure_system_signed_power':0}
    with patch('web_ui.get_system_metrics',return_value=metrics),patch('web_ui.replay_service_available',return_value=True):
        return build_status_view_payload(CFG,snap,events=[])

p1=status(); assert p1['resources']['tone']=='ok' and p1['mode']['reason']=='SoC-Untergrenze erreicht'
html=render_status_page_v2(CFG,p1,analysis_available=False,analysis_port=8081)
html=re.sub(r'<link[^>]*href="/static/[^>]*>','',html)
html=re.sub(r'<script[^>]*src="/static/[^>]*></script>','',html)
base_live={'server_epoch_ms':int(time.time()*1000)+10000,'grid':{'power_w':585,'fresh':True,'valid':True,'age_s':0.1,'measurement_path':'sma_udp_receiver'},
           'zendure':{'power_w':0,'fresh':True,'soc_fresh':True,'soc_percent':18},'primary':{'present':False}}
checks=[]
def check(name,passed):
  checks.append({'name':name,'pass':bool(passed)})
  print(('PASS' if passed else 'FAIL')+' '+name,flush=True)
  if not passed:raise AssertionError(name)
with sync_playwright() as pw:
 b=pw.chromium.launch(headless=True,executable_path='/usr/bin/chromium',args=['--no-sandbox'])
 page=b.new_page(viewport={'width':390,'height':844})
 errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
 page.set_content(html,wait_until='domcontentloaded')
 page.add_style_tag(content=(ROOT/'static/status_v2.css').read_text())
 page.evaluate('''([s,l]) => {
   window.__status=s;window.__live=l;
   window.fetch=async(url)=>{
     const path=String(url);
     if(path.startsWith('/status-view-data'))return{ok:true,json:async()=>window.__status};
     if(path.startsWith('/status-live-data')){window.__live.server_epoch_ms+=2000;return{ok:true,json:async()=>window.__live};}
     if(path.startsWith('/grid-mini-data'))return{ok:true,json:async()=>({points:[],window_minutes:15})};
     if(path.startsWith('/storage-soc-day-data'))return{ok:true,json:async()=>({date:'2026-11-07',points:[]})};
     return {ok:true,json:async()=>({})};
   }
 }''',[p1,base_live])
 page.add_script_tag(content=(ROOT/'static/status_v2.js').read_text())
 grid=page.locator('.zec-grid-value')
 dot=page.locator('[data-card="grid"] .zec-card-footer .zec-status-dot')
 rd=page.locator('[data-lower="resources"] .zec-card-footer .zec-status-dot')
 check('First-paint grid +585 orange',grid.evaluate("x=>x.classList.contains('is-import') && !x.classList.contains('is-import-high')"))
 check('First-paint grid source green',dot.evaluate("x=>x.classList.contains('ok')"))
 check('HOLD limiter reason',page.locator('[data-zec="mode.reason"]').inner_text()=='SoC-Untergrenze erreicht')
 check('HOLD headline not false neutral',page.locator('[data-zec="mode.text"]').inner_text()!='Zielbereich erreicht')
 check('Historic-only resources blue',rd.evaluate("x=>x.classList.contains('ok')"))
 check('Historic throttle visible', 'Seit Systemstart: Unterspannung, Drosselung' in page.locator('[data-zec="resources.throttle_text"]').inner_text())
 page.wait_for_timeout(3700)
 check('1s vs 3s orange stable',grid.evaluate("x=>x.classList.contains('is-import') && !x.classList.contains('is-import-high')") and dot.evaluate("x=>x.classList.contains('ok')"))
 page.evaluate('''()=>{window.__live.grid.power_w=-800}''');page.wait_for_timeout(1250)
 check('Export green',grid.evaluate("x=>!x.classList.contains('is-import')&&!x.classList.contains('is-neutral')&&!x.classList.contains('is-unknown')") and dot.evaluate("x=>x.classList.contains('ok')"))
 page.evaluate('''()=>{window.__live.grid.power_w=0}''');page.wait_for_timeout(1250)
 check('Neutral value not green or orange',grid.evaluate("x=>x.classList.contains('is-neutral')") and dot.evaluate("x=>x.classList.contains('ok')"))
 page.evaluate('''()=>{window.__live.grid.fresh=false;window.__live.grid.valid=true;window.__live.grid.age_s=35}''');page.wait_for_timeout(1250)
 check('Stale source warn and grid unknown',grid.evaluate("x=>x.classList.contains('is-unknown')") and dot.evaluate("x=>x.classList.contains('warn')"))
 # New fresh structural response must not repaint an already stale live card.
 page.evaluate('(s)=>{window.__status=s}',status(power=585,throttle_raw=0x50005));page.wait_for_timeout(3150)
 check('Structure cannot overwrite newer stale live state',grid.evaluate("x=>x.classList.contains('is-unknown')"))
 check('Current Pi throttle red and historic both retained',rd.evaluate("x=>x.classList.contains('bad')") and 'Seit Systemstart:' in page.locator('[data-zec="resources.throttle_text"]').inner_text() and 'Aktuell:' in page.locator('[data-zec="resources.throttle_text"]').inner_text())
 for width in (320,375,390,430,1280,1769):
   page.set_viewport_size({'width':width,'height':844});page.wait_for_timeout(50)
   check(f'no horizontal overflow {width}',page.evaluate('document.documentElement.scrollWidth-window.innerWidth')<=2)
   if width in (390,1280):page.screenshot(path=str(OUT/f'V18_1_1_{width}.png'),full_page=True)
 check('No JS runtime errors',not errors)
 b.close()
(OUT/'V18_1_1_BROWSER_SMOKE.json').write_text(json.dumps({'status':'PASS','checks':checks},ensure_ascii=False,indent=2)+'\n')
