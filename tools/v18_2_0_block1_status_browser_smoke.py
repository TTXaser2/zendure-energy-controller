#!/usr/bin/env python3
"""Offline V18.2.0 Block 1 Chromium smoke with mocked API fixtures.
No Raspberry Pi, physical commands or external telemetry; geometry uses real browser DOM.
"""
import re,sys,time
from pathlib import Path
from unittest.mock import patch
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from web_ui import build_status_view_payload
from status_page_v2 import render_status_page_v2
CFG={'MAX_SOC_PERCENT':99,'MIN_SOC_PERCENT':20,'ZENDURE_BATTERY_CAPACITY_WH':5300,'MAX_CHARGE_POWER_W':2400,'MAX_DISCHARGE_POWER_W':2400,'UI_MODE':'standard'}
with patch('web_ui.get_system_metrics',return_value={'cpu_percent':12,'ram_used_percent':28,'ram_available_bytes':500_000_000,'temperature_c':43,'throttling':{'available':True,'raw':'0x0','current':[],'historic':[]},'captured_epoch':time.time(),'load':[0.1,0.2,0.3]}),patch('web_ui.replay_service_available',return_value=True):
 payload=build_status_view_payload(CFG,{'current_mode':'HOLD','control_reason':'DEADBAND','target_final_reason':'DEADBAND','active_limiters':[],'grid_power_valid':True,'raw_grid_power':120,'grid_power_age_seconds':1,'zendure_target_signed_power':0,'battery_soc':20,'soc_fresh':True,'soc_valid':True,'last_soc_update_age_seconds':1,'actual_zendure_system_signed_power':0},events=[])
html=render_status_page_v2(CFG,payload,analysis_available=False,analysis_port=8081)
html=re.sub(r'<script[^>]*src="/static/[^"]*"[^>]*></script>','',html)
html=re.sub(r'<link[^>]*href="/static/[^"]*"[^>]*>','',html)
OUT=Path(sys.argv[1]).resolve() if len(sys.argv)>1 else Path('/tmp/ZEC_V18_2_0_BLOCK1_BROWSER_EVIDENCE');OUT.mkdir(parents=True,exist_ok=True)
base=int(time.time()*1000)
grid={'from_ms':base-600_000,'to_ms':base,'window_minutes':15,'points':[{'epoch_ms':base-600_000+i*3000,'value':-150+i*5,'time':'12:00','status':'aktuell'} for i in range(201)]}
soc={'date':time.strftime('%Y-%m-%d'),'points':[{'minute':i,'zendure_soc':20+(i/30),'zendure_power_w':0,'primary_soc':60,'primary_power_w':0} for i in range(0,1440,30)],'config_segments':[],'zendure_unit_count':1,'primary_storage_present':True,'is_today':False}
with sync_playwright() as pw:
 b=pw.chromium.launch(headless=True,executable_path='/usr/bin/chromium',args=['--no-sandbox'])
 p=b.new_page(viewport={'width':390,'height':900});err=[];p.on('pageerror',lambda e:err.append(str(e)))
 p.set_content(html,wait_until='domcontentloaded')
 p.add_style_tag(content='[hidden]{display:none!important} '+(ROOT/'static/status_v2.css').read_text())
 p.evaluate('''([initial,grid,soc])=>{
   window._st=initial;window._grid=grid;window._soc=soc;
   window.fetch=async url=>{url=String(url);if(url.includes('grid-mini-data'))return {ok:true,json:async()=>window._grid};if(url.includes('storage-soc-day-data'))return {ok:true,json:async()=>window._soc};if(url.includes('status-live-data'))return {ok:true,json:async()=>({server_epoch_ms:Date.now()+1000,grid:{power_w:120,valid:true,fresh:true,age_s:.1},zendure:{power_w:0,soc_percent:20,soc_fresh:true,valid:true},primary:{present:false}})};if(url.includes('status-view-data'))return {ok:true,json:async()=>window._st};return {ok:true,json:async()=>({})};};
 }''',[payload,grid,soc])
 p.add_script_tag(content=(ROOT/'static/status_v2.js').read_text())
 p.wait_for_timeout(1800)
 def check(cond,name,info=''):
  print(('PASS ' if cond else 'FAIL ')+name+' '+str(info),flush=True)
  if not cond:raise AssertionError(name+' '+str(info))
 for width in [390,1280,1769]:
  p.set_viewport_size({'width':width,'height':900});p.wait_for_timeout(100)
  c=p.locator('#gridMiniChart');c.scroll_into_view_if_needed();rect=c.bounding_box();before_height=p.locator('.zec-grid-card').bounding_box()['height']
  p.mouse.move(rect['x']+rect['width']*.47,rect['y']+rect['height']*.5);p.wait_for_timeout(100)
  tip=p.locator('#gridMiniTooltip')
  check(tip.is_visible(),f'minigraph hover visible {width}')
  check(abs(p.locator('.zec-grid-card').bounding_box()['height']-before_height)<1,f'minigraph causes no status card height change {width}')
  data=p.evaluate('''()=>{const tip=document.querySelector('#gridMiniTooltip'),w=document.querySelector('#gridMiniChart').parentElement.getBoundingClientRect(),t=tip.getBoundingClientRect();return {float:tip.dataset.zecFloating,w:{top:w.top,bottom:w.bottom,left:w.left,right:w.right},t:{top:t.top,bottom:t.bottom,left:t.left,right:t.right}};}''')
  check(data['float']=='true' or (data['t']['right']<=data['w']['left'] or data['t']['left']>=data['w']['right']),f'minigraph off plot {width}',data)
  check(data['t']['bottom']<=data['w']['top'] or data['t']['top']>=data['w']['bottom'] or data['t']['right']<=data['w']['left'] or data['t']['left']>=data['w']['right'],f'minigraph no cursor overlap {width}')
  if width==390:check(p.locator('.zec-grid-card').bounding_box()['height']>0,'status card still rendered')
  # Status day graph: at mobile existing inline, on desktop 28px side unless narrow.
  day=p.locator('#storageSocChart');day.scroll_into_view_if_needed();dr=day.bounding_box()
  if dr:
   p.mouse.move(dr['x']+dr['width']*.85,dr['y']+dr['height']*.3);p.wait_for_timeout(100)
   t=p.locator('#storageSocTooltip');inline=p.locator('#storageSocMobileDetails')
   check(t.is_visible() or inline.is_visible(),f'SoC details visible {width}')
   if width>620 and t.is_visible():
    info=p.evaluate('''()=>{const c=document.querySelector('#storageSocTooltip'),r=document.querySelector('#storageSocChart').parentElement.getBoundingClientRect(),t=c.getBoundingClientRect();return {r:{left:r.left,right:r.right},t:{left:t.left,right:t.right}};}''')
    # Popup inside chart - horizontal x of nearest quantized sample may vary.
    check(info['t']['left']>=info['r']['left']-2 and info['t']['right']<=info['r']['right']+2,f'SoC tooltip within viewport {width}',info)
  if width in (390,1280):p.screenshot(path=str(OUT/f'status_block1_{width}.png'),full_page=True)
 check(not err,'status browser no JS errors',err)
 b.close()
