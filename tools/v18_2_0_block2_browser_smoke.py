#!/usr/bin/env python3
"""Block2 offline Chromium DOM/interaction test against actual Graph JS and simulated V3 API.

Chart geometry and query data are fixtures; never presented as a Pi/physics test.
"""
import json
import re
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from graph_ui.page import render_graph_page
from graph_workspace import workspace_manifest
from graph_query_service import GraphQueryService

OUT=Path(sys.argv[1]).resolve() if len(sys.argv)>1 else Path('/tmp/zec_v18_2_0_block2_browser')
OUT.mkdir(parents=True,exist_ok=True)
html=render_graph_page('<!doctype html><html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"></head><body class="zec-modern-body">',version_label='18.2.0-dev')
html=re.sub(r'<script[^>]*src="[^"]+"[^>]*></script>','',html)
html=re.sub(r'<link[^>]*href="/static/[^"]+"[^>]*>','',html)
manifest=workspace_manifest(GraphQueryService(cache_max_entries=0).catalog())
manifest['runtime']={'read_mode':'V3_NATIVE','workspace_ready':True}
chart_stub='''
window.Chart=class {
 static register(...plugins){this.plugins=plugins;}
 constructor(ctx,config){this.canvas=ctx.canvas;this.ctx=ctx;this.data=config.data;this.options=config.options;
   this.canvas.style.width='100%';this.canvas.style.height='100%';
   this.width=this.canvas.getBoundingClientRect().width;this.height=this.canvas.getBoundingClientRect().height;
   const mn=Number(config.options.scales.x.min),mx=Number(config.options.scales.x.max);
   this.chartArea={left:24,right:this.width-8,top:12,bottom:this.height-20};
   this.scales={x:{min:mn,max:mx,getPixelForValue:v=>24+(v-mn)/(mx-mn)*(this.width-32),getValueForPixel:px=>mn+(px-24)/(this.width-32)*(mx-mn)},
                y:{getPixelForValue:v=>this.height-20-Number(v)/100*(this.height-32)}};
 }
 draw(){} destroy(){} update(){}
};
'''

def check(cond,name,info=''):
    if not cond: raise AssertionError(f'{name} / {info}')
    print('PASS',name,info,flush=True)

with sync_playwright() as pw:
    browser=pw.chromium.launch(headless=True,executable_path='/usr/bin/chromium',args=['--no-sandbox'])
    page=browser.new_page(viewport={'width':1280,'height':980})
    errors=[]
    page.on('pageerror',lambda error: errors.append(str(error)))
    page.set_content(html,wait_until='domcontentloaded')
    page.add_style_tag(content='[hidden]{display:none!important} .gf-chart-wrap canvas{width:100%;height:100%;display:block} '+(ROOT/'static/graph_v14_1.css').read_text())
    page.evaluate('''manifest => {
      window.fixtureManifest=manifest;
      window.fixtureHistory=[
        {known:0,care_enabled:null,care_start:null,care_end:null,care_r:null,care_n:null,care_e:null,care_grid_cap_known:0,care_grid_cap_w:null},
        {known:1,care_enabled:0,care_start:'10-15',care_end:'03-15',care_r:20,care_n:15,care_e:12,care_grid_cap_known:0,care_grid_cap_w:null},
        {known:1,care_enabled:1,care_start:'10-15',care_end:'03-15',care_r:20,care_n:15,care_e:12,care_grid_cap_known:1,care_grid_cap_w:500},
        {known:1,care_enabled:1,care_start:'10-15',care_end:'03-15',care_r:20,care_n:15,care_e:12,care_grid_cap_known:1,care_grid_cap_w:null},
      ];
      window.selectedHistory=0;window.commandDelay=0;window.commandRequests=[];
      const makeResponse=v=>({ok:true,json:async()=>v});
      window.fetch=async url=>{
        url=String(url);const req=new URL('https://fixture.example'+url),qs=req.searchParams;
        if(url.includes('/workspace'))return makeResponse(window.fixtureManifest);
        if(url.includes('episode-triggers'))return makeResponse({items:[],truncated:false});
        if(url.includes('/coverage'))return makeResponse({series:{}});
        if(url.includes('/evidence'))return makeResponse({series:{}});
        if(url.includes('command-publish-neighbors')){
          const eventId=Number(qs.get('event_id'));
          return makeResponse({event_id:eventId,previous:eventId===300?{event_id:100,ts_ms:Date.now()-12e5}:null,
            next:eventId===100?{event_id:300,ts_ms:Date.now()-11e5}:null});
        }
        if(url.includes('/command-follow')){
          const eventId=Number(qs.get('event_id'));window.commandRequests.push(eventId);
          if(eventId===100&&window.commandDelay)await new Promise(resolve=>setTimeout(resolve,window.commandDelay));
          return makeResponse({publish_event:{event_id:eventId,ts_ms:Date.now()-12e5,event_type:'PUBLISHED'},
            diagnosis:{direction_status:'NOT_EVALUABLE',tracking_status:'NOT_EVALUABLE',system_effect_status:'NOT_EVALUABLE'},
            timeline:{timestamps_ms:[],series:{}},censored_by_next_publish:false});
        }
        if(url.includes('/inspector')){
          const c=window.fixtureHistory[window.selectedHistory];
          return makeResponse({actual_ms:Number(qs.get('ts_ms')),values:{grid_power_w:0,zendure_soc_percent:19},
            config:{effective_from_ms:Number(qs.get('ts_ms'))-5000,min_soc:10,max_soc:80,reserve_soc:20,
              night_start:'21:30',night_end:'05:30',source:'V3_CONFIG',...c},active_states:{},entities:[],linked_command_event:null});
        }
        if(url.includes('/overview')){
          const start=Number(qs.get('start_ms')),end=Number(qs.get('end_ms'));
          const timestamps=Array.from({length:11},(_,i)=>Math.round(start+(end-start)*i/10));
          const series={};for(const key of String(qs.get('series')||'').split(','))if(key)series[key]=timestamps.map((_,i)=>key.includes('soc')?20+i/2:100+i);
          return makeResponse({timestamps_ms:timestamps,series,intervals:{items:[]},
            command_events:{items:[{event_id:100,event_type:'PUBLISHED',ts_ms:start+100000},{event_id:300,event_type:'PUBLISHED',ts_ms:start+200000}]},
            config_timeline:[],meta:{row_count:timestamps.length}});
        }
        return makeResponse({});
      };
    }''',manifest)
    page.add_script_tag(content=chart_stub)
    page.add_script_tag(content=(ROOT/'static/graph_v14_1.js').read_text())
    page.wait_for_timeout(400)
    check(not errors,'boot without browser exception',errors)
    check(page.locator('[data-gf-command-event]').count()==2,'two command markers drawn')

    # Real canvas click invokes existing inspector API rendering; historic NULL must not become OFF.
    for i,expected in enumerate(['unbekannt','deaktiviert','aktiviert','aktiviert']):
        page.evaluate('''i=>window.selectedHistory=i''',i)
        canvas=page.locator('#gfPowerChart')
        canvas.scroll_into_view_if_needed()
        rect=canvas.bounding_box()
        page.mouse.click(rect['x']+rect['width']*.5,rect['y']+rect['height']*.5)
        page.wait_for_timeout(300)
        text=page.locator('#gfInspectorConfig').text_content()
        check('Battery Care · historische Config' in text,f'care group visible {i}')
        check('Care-Aktivierung' in text and expected in text,f'historical enabled state {i}',text[:110])
        check('Min-SOC' in text and 'Nachtreserve' in text and 'Nachtfenster' in text,'original inspector rows intact')
        if i==0: check('— (historisch unbekannt)' in text,'legacy cap remains unknown')
        if i==1: check('— (historisch unbekannt)' in text,'known disabled but cap unknown')
        if i==2: check('500 W' in text,'proven cap shown')
        if i==3: check('kein Cap hinterlegt' in text,'explicit proven None cap distinguished')

    # Open a published command through the real persisted marker click, then navigate.
    page.evaluate('''()=>document.querySelector('[data-gf-command-event="100"]').click()''')
    page.wait_for_timeout(200)
    check(page.locator('#gfCommandBadge').text_content()=='#100','original Command-Follow renderer unchanged')
    check(page.locator('#gfCommandPrevious').is_disabled(),'first publish previous disabled')
    check(page.locator('#gfCommandNext').is_enabled(),'next publish enabled')
    page.locator('#gfCommandNext').click()
    page.wait_for_timeout(130)
    check(page.locator('#gfCommandBadge').text_content()=='#300','navigate to next publish')
    check(page.locator('#gfCommandNext').is_disabled(),'last publish next disabled')
    check(page.locator('#gfCommandPrevious').is_enabled(),'previous publish enabled')
    page.locator('#gfCommandPrevious').focus()
    page.keyboard.press('Enter')
    page.wait_for_timeout(130)
    check(page.locator('#gfCommandBadge').text_content()=='#100','keyboard previous publish')
    # Rapid marker selection: delayed older HTTP result may not overwrite newer.
    page.evaluate('''()=>window.commandDelay=280''')
    page.evaluate('''()=>document.querySelector('[data-gf-command-event="100"]').click()''')
    page.evaluate('''()=>document.querySelector('[data-gf-command-event="300"]').click()''')
    page.wait_for_timeout(450)
    check(page.locator('#gfCommandBadge').text_content()=='#300','stale command HTTP response ignored')
    page.screenshot(path=str(OUT/'block2_command_inspector_1280.png'),full_page=True)
    page.set_viewport_size({'width':390,'height':920})
    page.wait_for_timeout(150)
    check(page.locator('#gfCommandPrevious').count()==1 and page.locator('#gfCommandNext').count()==1,'mobile nav remains available')
    page.screenshot(path=str(OUT/'block2_command_mobile_390.png'),full_page=True)
    check(not errors,'browser error-free after navigation',errors)
    browser.close()
