#!/usr/bin/env python3
"""Offline Care view DOM/HTTP interaction test; Chart scale remains an explicit mock."""
from pathlib import Path
import re,sys
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from graph_ui.page import render_graph_page
from graph_workspace import workspace_manifest
from graph_query_service import GraphQueryService

OUT=Path(sys.argv[1]).resolve() if len(sys.argv)>1 else Path('/tmp/zec_block3_browser')
OUT.mkdir(parents=True,exist_ok=True)
html=render_graph_page('<!doctype html><html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"></head><body class="zec-modern-body">',version_label='18.2-dev')
html=re.sub(r'<script[^>]*src="[^"]+"[^>]*></script>','',html)
html=re.sub(r'<link[^>]*href="/static/[^"]+"[^>]*>','',html)
manifest=workspace_manifest(GraphQueryService(cache_max_entries=0).catalog())
manifest['runtime']={'read_mode':'V3_NATIVE','workspace_ready':True}
chart_stub='''
window.Chart=class {
 static register(...plugins){this.plugins=plugins;}
 constructor(ctx,config){this.canvas=ctx.canvas;this.ctx=ctx;this.data=config.data;this.options=config.options;
  this.canvas.style.width='100%';this.canvas.style.height='100%';this.width=this.canvas.getBoundingClientRect().width;this.height=this.canvas.getBoundingClientRect().height;
  const mn=Number(config.options.scales.x.min),mx=Number(config.options.scales.x.max);
  this.chartArea={left:24,right:this.width-8,top:12,bottom:this.height-20};
  this.scales={x:{min:mn,max:mx,getPixelForValue:v=>24+(v-mn)/(mx-mn)*(this.width-32),getValueForPixel:px=>mn+(px-24)/(this.width-32)*(mx-mn)},
     y:{getPixelForValue:v=>this.height-20-Number(v)/100*(this.height-32)}};
 } draw(){} destroy(){} update(){} resize(){}
};
'''
def check(x,name):
    if not x:raise AssertionError(name)
    print('PASS',name,flush=True)

with sync_playwright() as pw:
    browser=pw.chromium.launch(headless=True,executable_path='/usr/bin/chromium',args=['--no-sandbox'])
    page=browser.new_page(viewport={'width':1280,'height':940})
    errors=[]
    page.on('pageerror',lambda err:errors.append(str(err)))
    page.set_content(html,wait_until='domcontentloaded')
    page.add_style_tag(content='[hidden]{display:none!important} .gf-chart-wrap canvas{width:100%;height:100%;display:block} '+(ROOT/'static/graph_v14_1.css').read_text())
    page.evaluate('''manifest=>{
      window.fixtureManifest=manifest;window.emptyCare=false;window.careDelay=0;window.queries=[];
      const response=value=>({ok:true,json:async()=>value});
      window.fetch=async raw=>{
        const url=String(raw),u=new URL('https://fixture.example'+url),p=u.searchParams;
        if(url.includes('/workspace'))return response(window.fixtureManifest);
        if(url.includes('/episode-triggers'))return response({items:[],truncated:false});
        if(url.includes('/coverage'))return response({series:{}});
        if(url.includes('/evidence'))return response({series:{}});
        if(url.includes('/battery-care-episodes')){
          window.queries.push('care');
          if(window.careDelay)await new Promise(resolve=>setTimeout(resolve,window.careDelay));
          const start=Number(p.get('start_ms')),end=Number(p.get('end_ms'));
          const ts=start+Math.min(60_000,(end-start)/10);
          const phase={ts_ms:ts,end_ms:ts+45_000,stage_to:'GRID_REQUESTED',request_evidence:'OBSERVED',publish_evidence:'OBSERVED_SAME_CYCLE',
            publish_candidates:[{event_id:123}],device_readback:'NOT_EVALUABLE',physical_power:'NOT_EVALUABLE'};
          return response({episodes:window.emptyCare?[]:[{start_ms:ts,end_ms:null,outcome:'OPEN_AT_RIGHT_BOUNDARY',classification:'STAGE_AND_HISTORICAL_POLICY_OBSERVED',
            continuity:'CONTINUITY_NOT_PROVEN',run_id:17,entity_id:3,config_control_hash:'fixture-hash',physical_success:'NOT_EVALUABLE',phases:[phase]}],
            contexts:[{state:'ENABLED_MONITORING'}],journal_coverage:'PARTIAL_OBSERVED_EVENTS_ONLY',graph_coverage:'PARTIAL_OBSERVED_CYCLES_ONLY',truncated:false});
        }
        if(url.includes('/command-follow')){
          window.queries.push('follow:'+p.get('before_ms'));
          if(p.get('before_ms')==='10000'){
            if(window.proofDelay)await new Promise(resolve=>setTimeout(resolve,window.proofDelay));
            if(window.physicalCase){
              const c=window.physicalCase,t=1_700_000_000_000;
              const samples=c.samples||[-220,2,0],times=c.times||[t-1000,t+1000,t+2000],issued=c.target??0;
              const receipts=issued===0?[{field:'input_limit',value:0,status:'LOCAL_ACCEPTED',attempted:true},{field:'output_limit',value:0,status:'LOCAL_ACCEPTED',attempted:true}]:[{field:'input_limit',value:issued,status:'LOCAL_ACCEPTED',attempted:true}];
              return response({event:{event_id:Number(p.get('event_id')),event_type:'PUBLISHED',ts_ms:t,
                  desired_target_w:c.desired??issued,publish_event_id:7},
                command_truth:c.legacyIssued?undefined:{status:'BOUND_LOCAL_ACCEPTED',dispatch_session_id:'fixture',dispatch_sequence_id:5,timestamp_kind:'PUBLISH_EPOCH',issued_target_w:issued,receipt:{event_id:7,dispatch_sequence_id:5,signed_issued_w:issued,receipts}},
                stages:{publish:{status:'OBSERVED'},readback:{status:c.readback||'MATCH_OBSERVED',matched_ms:c.readbackMs??t+500},
                  recorded_readback:c.noSnapshot?undefined:{status:c.recordedStatus||(c.readback==='NO_MATCH_OBSERVED'?'RECORDED_INCOMPLETE_OR_MISMATCH':'RECORDED_COMPLETE_MATCH'),matched_ms:c.readbackMs??t+500,recorded_complete:c.readback!=='NO_MATCH_OBSERVED',recorded_match:c.readback!=='NO_MATCH_OBSERVED',evidence_kind:'PERSISTED_SNAPSHOT_FLAGS_ONLY',receipt_after_publish_confirmed:false,physical_effect_confirmed:false},
                  direction_reaction:{status:'NOT_EVALUABLE'},controller_assessment:{status:'UNKNOWN'},
                  system_effect:{status:'NOT_EVALUABLE'}},
                window:{to_ms:c.to_ms||t+60000,censored_by_next_publish:!!c.censored,
                  same_timestamp_publish_ambiguity:!!c.sameTimestamp},
                evidence_quality:c.quality||'AVAILABLE',
                timeline:{timestamps_ms:times,quality_flags:c.flags||[2,2,2],series:{zendure_actual_power_w:samples}}});
            }
            return response({event:{event_id:window.proofMismatch?999:Number(p.get('event_id'))},
              stages:{publish:{status:'OBSERVED'},readback:{status:'PREEXISTING_MATCH'},
                direction_reaction:{status:'PREEXISTING_DIRECTION'},
                controller_assessment:{status:'TARGET_TRACKING_RECORDED'},
                system_effect:{status:'NOT_EVALUABLE'}},
              window:{censored_by_next_publish:true,same_timestamp_publish_ambiguity:true},
              evidence_quality:'PARTIAL_OR_GAPPED'});
          }
          return response({publish_event:{event_id:Number(p.get('event_id')),event_type:'PUBLISHED',ts_ms:Date.now()-10000},
            diagnosis:{system_effect_status:'NOT_EVALUABLE'},timeline:{timestamps_ms:[],series:{}},censored_by_next_publish:false});
        }
        if(url.includes('/command-publish-neighbors'))return response({event_id:Number(p.get('event_id')),previous:null,next:null});
        if(url.includes('/inspector'))return response({actual_ms:Number(p.get('ts_ms')),values:{grid_power_w:0,zendure_soc_percent:20},
          config:{known:1,care_enabled:1,care_start:'10-15',care_end:'03-15',care_r:35,care_n:25,care_e:15,care_grid_cap_known:0},active_states:{},entities:[]});
        if(url.includes('/overview')){
          const start=Number(p.get('start_ms')),end=Number(p.get('end_ms'));
          const timestamps=Array.from({length:16},(_,i)=>Math.round(start+(end-start)*i/15));
          const series={};for(const key of String(p.get('series')||'').split(','))if(key)series[key]=timestamps.map((_,i)=>key.includes('soc')?20+i/4:50+i);
          return response({timestamps_ms:timestamps,series,intervals:{items:[]},command_events:{items:[]},config_timeline:[],meta:{row_count:16}});
        }
        return response({});
      };
    }''',manifest)
    page.add_script_tag(content=chart_stub)
    page.add_script_tag(content=(ROOT/'static/graph_v14_1.js').read_text())
    page.wait_for_timeout(250)
    check(len(errors)==0,'boot without JS exceptions')
    check(page.locator('[data-gf-investigation]').count()==5,'five guided investigations; four preserved')
    check(not page.locator('#gfCarePanel').is_visible(),'fifth-care panel hidden in default grid')
    check(page.locator('[data-gf-investigation="grid"]').get_attribute('class').find('is-active')>=0,'original grid remains default')
    page.locator('[data-gf-investigation="care"]').click()
    page.wait_for_timeout(300)
    check(page.locator('#gfCarePanel').is_visible(),'care panel visible only when selected')
    check(page.locator('#gfCareEpisodeList [data-gf-care-episode]').count()==1,'real episode item displayed')
    check(page.locator('#gfCarePhaseTrack [data-gf-care-episode]').count()==1,'phase location drawn on timeline')
    check('nicht nachgewiesen' in page.locator('#gfCareEpisodeList').inner_text(),'physical effect not invented')
    page.locator('#gfCareEpisodeList [data-gf-care-episode]').click()
    page.wait_for_timeout(260)
    check(page.locator('#gfCareInspector').is_visible(),'episode evidence in right inspector')
    check('nicht kausal nachgewiesen' in page.locator('#gfCareInspector').inner_text(),'no invented Care energy')
    check(page.evaluate('()=>window.queries.filter(q=>q.startsWith("follow:")).length')==0,'no automatic command-follow scan')
    page.locator('#gfCareInspector [data-gf-care-proof-request="123"]').click()
    page.wait_for_timeout(180)
    proof=page.locator('#gfCareInspector [data-gf-care-proof-result]').inner_text()
    check('bereits vor Publish passend' in proof,'preexisting readback is not post-Publish proof')
    check('bereits vor Publish vorhanden' in proof,'preexisting power direction is not post-Publish effect')
    check('gleicher Zeitstempel' in proof,'same timestamp censorship stays visible')
    check('NICHT NACHGEWIESEN' in proof,'Care attribution never invented by command-follow')
    check(page.evaluate('()=>window.queries.filter(q=>q.startsWith("follow:")).length')==1,'one bounded on-demand evidence lookup')
    # Physical observations are independent *measurements*, never care-caused
    # energy or a successful Care episode. Distinct sample, freshness, readback,
    # coverage and same-ms/next-publish censorship must all be enforced.
    cases=[
      ('neutral',{},'Valide 0-W-Istleistung nach Publish beobachtet'),
      ('preparation-zero',{'desired':1300},'Valide 0-W-Istleistung nach Publish beobachtet'),
      ('legacy-issued-unknown',{'legacyIssued':True},'tatsächliche lokale Ausgabe oder exakter Publish-Zeitbezug nicht belegt'),
      ('preexisting',{'samples':[0,1,0]},'bereits vor Publish beobachtet'),
      ('gap',{'quality':'PARTIAL_OR_GAPPED'},'Messabdeckung nicht vollständig'),
      ('invalid-after',{'flags':[2,0,2]},'keine zwei zusammenhängenden'),
      ('invalid-before',{'flags':[0,2,2]},'frischer vorheriger Istwert fehlt'),
      ('last-before-invalid',{'times':[1_700_000_000_000-5000,1_700_000_000_000-1000,1_700_000_000_000+1000,1_700_000_000_000+2000],
         'samples':[-220,-180,2,0],'flags':[2,0,2,2]},'frischer vorheriger Istwert fehlt'),
      ('invalid-middle',{'times':[1_700_000_000_000-1000,1_700_000_000_000+1000,1_700_000_000_000+1500,1_700_000_000_000+2000],
         'samples':[-220,2,155,0],'flags':[2,2,0,2]},'keine zwei zusammenhängenden'),
      ('same-ms-readback',{'readbackMs':1_700_000_000_000},'Snapshot nicht nachweislich nach Publish'),
      ('missing-quality',{'flags':[2]},'unvollständiger Zeitreihen-'),
      ('same-ts',{'sameTimestamp':True},'gleichem Zeitstempel'),
      ('no-readback',{'readback':'NO_MATCH_OBSERVED'},'kein vollständiger übereinstimmender Snapshot'),
      ('legacy-numeric-match',{'noSnapshot':True},'kein vollständiger übereinstimmender Snapshot'),
      ('one-sample',{'samples':[-220,2,75]},'keine zwei zusammenhängenden'),
      ('stale-pre',{'times':[1_700_000_000_000-12000,1_700_000_000_000+1000,1_700_000_000_000+2000]},'frischer vorheriger Istwert fehlt'),
      ('late-gap',{'times':[1_700_000_000_000-1000,1_700_000_000_000+1000,1_700_000_000_000+15000]},'keine zwei zusammenhängenden'),
      ('too-late-readback',{'readbackMs':1_700_000_000_000+9000},'keine zwei zusammenhängenden'),
      ('next-publish',{'to_ms':1_700_000_000_000+1200},'keine zwei zusammenhängenden'),
      ('charging',{'target':270,'samples':[0,275,280]},'Valide positive Lade-Istleistung nach Publish beobachtet'),
      ('previous-charging',{'target':270,'samples':[250,275,280]},'Ladung bereits vor Publish beobachtet'),
    ]
    for case,fixture,expected in cases:
        page.evaluate('(c)=>{window.physicalCase=c;}',fixture)
        page.locator('#gfCareInspector [data-gf-care-proof-request="123"]').click()
        page.wait_for_timeout(70)
        result=page.locator('#gfCareInspector [data-gf-care-proof-result]').inner_text()
        check(expected in result,f'care independent actual observation: {case}')
        check('Care-Kausalität' in result and 'NICHT NACHGEWIESEN' in result,f'care causality never invented: {case}')
    page.evaluate('()=>{window.physicalCase=null;}')
    page.evaluate('()=>window.proofMismatch=true')
    page.locator('#gfCareInspector [data-gf-care-proof-request="123"]').click()
    page.wait_for_timeout(110)
    check('nicht eindeutig' in page.locator('#gfCareInspector [data-gf-care-proof-result]').inner_text(),'wrong publish event identity rejected')
    page.evaluate('()=>{window.proofMismatch=false;window.proofDelay=220;}')
    page.locator('#gfCareInspector [data-gf-care-proof-request="123"]').click()
    page.locator('[data-gf-investigation="grid"]').click()
    page.wait_for_timeout(320)
    check(not page.locator('#gfCarePanel').is_visible(),'inflight command proof cannot reopen care view')
    page.locator('[data-gf-investigation="care"]').click()
    page.wait_for_timeout(300)
    page.locator('#gfCareEpisodeList [data-gf-care-episode]').click()
    page.wait_for_timeout(120)
    page.locator('#gfCareInspector [data-gf-care-publish="123"]').click()
    page.wait_for_timeout(160)
    check(page.locator('#gfCommandBadge').inner_text()=='#123','published candidate opens existing Command-Follow')
    for width in (390,1280):
        page.set_viewport_size({'width':width,'height':930});page.wait_for_timeout(150)
        check(page.locator('#gfCarePanel').is_visible(),f'care panel visible at {width}')
        check(page.locator('#gfCareEpisodeList').evaluate('(el)=>el.scrollWidth<=el.clientWidth+2'),f'no care list horizontal overflow at {width}')
        page.screenshot(path=str(OUT/f'care_{width}.png'),full_page=True)
    # Explicit empty-history informational state, never a fabricated zero-success claim.
    page.evaluate('()=>window.emptyCare=true')
    page.locator('#gfRefresh').click();page.wait_for_timeout(250)
    check('weder der Beweis für 0 Eingriffe' in page.locator('#gfCareEpisodeList').inner_text(),'empty Care never zero-success')
    page.evaluate('()=>{window.careDelay=220;window.emptyCare=false;}')
    page.locator('#gfRefresh').click()
    page.locator('[data-gf-investigation="grid"]').click()
    page.wait_for_timeout(350)
    check(not page.locator('#gfCarePanel').is_visible() and not page.locator('#gfCareInspector').is_visible(),'late Care API response cannot contaminate old view')
    check(len(errors)==0,'all browser interactions without JS errors')
    browser.close()
