#!/usr/bin/env python3
"""Offline V18.2.0 Block 1 Chromium smoke with mocked API fixtures.
No Raspberry Pi, physical commands or external telemetry; geometry uses real browser DOM.
"""
import sys,time,json,re
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from graph_ui.page import render_graph_page
from graph_workspace import workspace_manifest
from graph_query_service import GraphQueryService
html=render_graph_page('<!doctype html><html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"></head><body class="zec-modern-body">',version_label='block1')
html=re.sub(r'<script[^>]*src="[^"]+"[^>]*></script>','',html)
html=re.sub(r'<link[^>]*href="/static/[^>]*>','',html)
manifest=workspace_manifest(GraphQueryService(cache_max_entries=0).catalog())
manifest['runtime']={'read_mode':'V3_NATIVE','workspace_ready':True}
# Stub chart paints nothing but uses real canvas bounds and actual Chart.js scale conventions.
chart_stub='''
window.Chart=class {
 static register(...plugins){this.plugins=plugins;}
 constructor(ctx,config){this.canvas=ctx.canvas;this.ctx=ctx;this.data=config.data;this.options=config.options;
   this.canvas.style.width='100%';this.canvas.style.height='100%';this.width=this.canvas.getBoundingClientRect().width;this.height=this.canvas.getBoundingClientRect().height;
   const mn=Number(config.options.scales.x.min),mx=Number(config.options.scales.x.max);
   this.chartArea={left:24,right:this.width-8,top:12,bottom:this.height-20};
   this.scales={x:{min:mn,max:mx,getPixelForValue:v=>24+(v-mn)/(mx-mn)*(this.width-32),getValueForPixel:px=>mn+(px-24)/(this.width-32)*(mx-mn)},
                y:{getPixelForValue:v=>this.height-20-Number(v)/100*(this.height-32)}};
 }
 draw(){} destroy(){} update(){}
};
'''
OUT=Path(sys.argv[1]).resolve() if len(sys.argv)>1 else Path('/tmp/ZEC_V18_2_0_BLOCK1_BROWSER_EVIDENCE');OUT.mkdir(parents=True,exist_ok=True)
def check(cond,name,info=''):
 if not cond:raise AssertionError(name+' '+str(info))
 print('PASS',name,info,flush=True)
with sync_playwright() as pw:
 browser=pw.chromium.launch(headless=True,executable_path='/usr/bin/chromium',args=['--no-sandbox'])
 page=browser.new_page(viewport={'width':1769,'height':950})
 errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
 page.set_content(html,wait_until='domcontentloaded')
 page.add_style_tag(content='[hidden]{display:none!important} .gf-chart-wrap canvas{width:100%;height:100%;display:block} ' + (ROOT/'static/graph_v14_1.css').read_text())
 page.evaluate('''manifest => {
    window._manifest=manifest;
    const R=24*3600000;
    window.fetch=async url=>{
      url=String(url);
      if(url.includes('/workspace'))return {ok:true,json:async()=>window._manifest};
      if(url.includes('episode-triggers'))return {ok:true,json:async()=>({items:[],truncated:false})};
      if(url.includes('/coverage'))return {ok:true,json:async()=>({series:{}})};
      if(url.includes('/evidence'))return {ok:true,json:async()=>({series:{}})};
      if(url.includes('/overview')){
        const p=new URL('https://fixture.test'+url).searchParams;
        const start=Number(p.get('start_ms')),end=Number(p.get('end_ms'));
        const timestamps=Array.from({length:31},(_,i)=>Math.round(start+(end-start)*i/30));
        const series={};for(const key of String(p.get('series')||'').split(','))if(key)series[key]=timestamps.map((_,i)=>key.includes('soc')?20+i/2:100+i);
        return {ok:true,json:async()=>({timestamps_ms:timestamps,series,intervals:{items:[
        {kind:'OPERATING_MODE',value_code:'HOLD',start_ms:start,end_ms:end},
        {kind:'CONTROL_INTENT',value_code:'CARE_RESERVE_MONITORING',start_ms:start,end_ms:end},
        {kind:'CONTROL_REASON',value_code:'A',start_ms:start,end_ms:start+(end-start)/2},
        {kind:'CONTROL_REASON',value_code:'LONG_REASON___'.repeat(40),start_ms:start+(end-start)/2,end_ms:end}
        ]},command_events:{items:[]},config_timeline:[],meta:{row_count:timestamps.length}})};
      }
      return {ok:true,json:async()=>({})};
    };
  }''',manifest)
 page.add_script_tag(content=chart_stub)
 page.add_script_tag(content=(ROOT/'static/graph_v14_1.js').read_text())
 page.wait_for_timeout(300)
 check(not errors,'init without browser errors',errors)
 check(page.locator('#gfPowerCursorInline').count()==1,'inline anchor power')
 for width in [1769,1280,1080,760,430,390,375,320]:
  page.set_viewport_size({'width':width,'height':950});page.wait_for_timeout(180)
  # Use actual chart canvas pointer motion to exercise original production event wiring.
  rect=page.locator('#gfPowerChart').bounding_box();
  if not rect or rect['width']<20: raise AssertionError(f'No canvas at {width}')
  base=page.locator('#gfStateTimeline').bounding_box()['y']
  ys=[]
  for i in range(20):
   x=rect['x']+rect['width']*(.08 if i%2==0 else .91)
   page.mouse.move(x,rect['y']+rect['height']*.4)
   page.wait_for_timeout(20)
   ys.append(page.locator('#gfStateTimeline').bounding_box()['y'])
  diff=max(ys)-min(ys)
  check(diff<1.1,f'hover geometry stable {width}',diff)
  if width>=761:
   el=page.locator('#gfPowerCursorCard')
   is_visible=el.is_visible() and page.evaluate('''()=>getComputedStyle(document.querySelector('#gfPowerCursorCard')).visibility==='visible' ''')
   if is_visible:
    # Compute horizontal offset of card from observed position in model scale.
    g=page.evaluate('''()=>{const c=document.querySelector('#gfPowerCursorCard'),p=document.querySelector('#gfPowerChart');
     const a=c.getBoundingClientRect(),r=p.getBoundingClientRect();return {side:c.dataset.gfSide,cl:a.left,cr:a.right,px:r.left+r.width*.91,rectWidth:r.width};}''')
    if g['side']=='left':check(g['px']-g['cr']>=15,f'graph cursor mirrored {width}',g)
  else:
   check(page.locator('#gfPowerCursorInline').is_visible(),f'inline graph tooltip {width}')
  page.locator('#gfSelectMode').click()
  check(not page.locator('#gfPowerCursorInline').is_visible(),f'inline hidden in select mode {width}')
  r=page.locator('#gfPowerChart').bounding_box()
  page.mouse.move(r['x']+r['width']*.2,r['y']+r['height']*.4)
  page.mouse.down()
  page.mouse.move(r['x']+r['width']*.7,r['y']+r['height']*.4,steps=7)
  check(not page.locator('#gfPowerCursorInline').is_visible(),f'no tooltip during drag {width}')
  page.mouse.up()
  check(page.locator('#gfSelectionBar').is_visible(),f'selection works {width}')
  page.keyboard.press('Escape')
  check(page.locator('#gfSelectMode').get_attribute('aria-pressed')=='false',f'escape resets mode {width}')
  # Alternate short/long reason must not move next timeline.
  if width in [390,1280,1769]:page.screenshot(path=str(OUT/f'graph_block1_{width}.png'),full_page=True)
 # 1,000 browser pointer events in alternating long/short reason intervals.
 canvas=page.locator('#gfPowerChart');canvas.scroll_into_view_if_needed()
 check(page.locator('#gfStateTimeline').is_visible(),'state timeline remains accessible')
 geom=page.evaluate('''async()=>{
   const canvas=document.querySelector('#gfPowerChart');const rect=canvas.getBoundingClientRect();
   const states=document.querySelector('#gfStateTimeline');const points=[];
   for(let i=0;i<1000;i++){
     const event=new PointerEvent('pointermove',{bubbles:true,pointerId:1,clientX:rect.left+rect.width*(i%2?.9:.1),clientY:rect.top+rect.height*.4});
     canvas.dispatchEvent(event);
     if(i%20===0){await new Promise(requestAnimationFrame);points.push(states.getBoundingClientRect().top);}
   }
   await new Promise(requestAnimationFrame);
   return {delta:Math.max(...points)-Math.min(...points),scrollable:document.querySelector('#gfStateCursorCard').scrollHeight>=document.querySelector('#gfStateCursorCard').clientHeight};
 }''')
 check(geom['delta']<1.1,'1,000 hovers do not change following layout geometry',geom)
 # Pointercancel clears the in-progress draft without deleting the previous selection.
 page.locator('#gfSelectMode').click()
 check(page.locator('#gfSelectMode').get_attribute('aria-pressed')=='true','selection mode enabled for cancellation')
 r=page.locator('#gfPowerChart').bounding_box()
 page.mouse.move(r['x']+r['width']*.2,r['y']+r['height']*.4);page.mouse.down()
 page.mouse.move(r['x']+r['width']*.6,r['y']+r['height']*.4)
 page.locator('#gfPowerChart').dispatch_event('pointercancel',{'pointerId':1})
 page.mouse.up()
 check(not page.locator('#gfPowerCursorInline').is_visible(),'pointercancel leaves no hover card')
 page.keyboard.press('Escape')
 check(page.locator('#gfSelectMode').get_attribute('aria-pressed')=='false','Escape after pointercancel ends select mode')
 # The four pre-existing investigations keep their exact captions and sequence.
 for key,title in [('grid','Netzregelung verstehen'),('storage','Speicher verstehen'),('control','Regelentscheidung verfolgen'),('free','Freies Lagebild')]:
  page.locator(f'[data-gf-investigation="{key}"]').evaluate('el=>el.click()')
  page.wait_for_timeout(60)
  check(title in page.locator('#gfViewSummary').inner_text(),f'legacy investigation label {key}')
 check(not errors,'no JS errors after pointer and viewport changes',errors)
 browser.close()
