#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""GH4 private screenshot candidates from exact installer bytes or a WIP tree.

Uses the existing real-ASGI/V3 fixture and local Chart.js browser QA pattern.
No device service, network navigation, product config, install or publication.
Native browser/origin/storage and visual approval remain separate obligations.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import math
import os
from pathlib import Path
import re
import runpy
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch
from urllib.parse import urlsplit

HOST = Path(__file__).resolve().parents[1]
FIXTURE = 'tests/test_v18_2_0_care_real_api_integration.py'
CHART_HELPER = 'tools/v18_2_0_real_chartjs_browser_acceptance.py'
FIXED_TIME = '2026-01-15T12:00:00+01:00'
WIDTH, HEIGHT = 1440, 1000
ROLES = ('status', 'graph', 'settings')
READS = {'/status-view-data','/status-live-data','/grid-mini-data','/storage-soc-day-data','/settings/model'}


def require(ok, reason):
    if not ok: raise ValueError(reason)


def read_path(raw, method):
    require(isinstance(raw,str) and len(raw)<=8192 and method=='GET','SCREENSHOT_READ_ONLY')
    p=urlsplit(raw)
    require(not p.scheme and not p.netloc and not p.fragment and '\\' not in raw and not raw.startswith('//')
            and (p.path in READS or re.fullmatch(r'/api/graph/v1/[a-z][a-z-]+',p.path)), 'SCREENSHOT_ROUTE_DENIED')
    return raw


def file_sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''): h.update(block)
    return h.hexdigest()


def png_dimensions(path):
    with Path(path).open('rb') as f: header=f.read(24)
    require(len(header)==24 and header[:16]==b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR','SCREENSHOT_PNG_INVALID')
    return struct.unpack('>II',header[16:])


def candidate_name(version,role,preview):
    require(isinstance(version,str) and re.fullmatch(r'\d+\.\d+\.\d+',version) and role in ROLES,'SCREENSHOT_NAME_INVALID')
    return ('WIP_' if preview else 'ZEC_')+'V'+version.replace('.','_')+'_'+role.upper()+'.png'


def _deny_network(original):
    def guarded(sock,*args,**kwargs):
        require(sock.family not in (socket.AF_INET,socket.AF_INET6),'SCREENSHOT_NETWORK_DENIED')
        return original(sock,*args,**kwargs)
    return guarded


def _worker(root,out,chromium):
    """Private worker; only product imports resolve from the supplied tree."""
    sys.path.insert(0,str(root));os.environ['TZ']='Europe/Berlin';time.tzset()
    from playwright.sync_api import sync_playwright
    from fastapi.testclient import TestClient
    from config_manager import ConfigManager
    from state import ControllerState
    from graph_core_v3 import connect_graph_core,insert_system_sample
    import web_ui
    from version import APP_VERSION_LABEL,APP_VERSION,APP_BUILD_ID
    for module in (web_ui,sys.modules['config_manager'],sys.modules['state'],sys.modules['graph_core_v3'],sys.modules['version']):
        require(Path(module.__file__).resolve().is_relative_to(root),'SCREENSHOT_IMPORT_ORIGIN')
    fixed=dt.datetime.fromisoformat(FIXED_TIME);stamp=fixed.timestamp()
    class FixtureDateTime(dt.datetime):
        @classmethod
        def now(cls,tz=None):return cls.fromtimestamp(stamp,tz)
    history=[dict(epoch_s=stamp-900+3*i,raw_grid_power_w=round(-40+80*math.sin(i/15)),grid_power_valid=True,grid_power_fresh=True) for i in range(300)]
    # The application reads an explicit synthetic snapshot, never a running
    # control loop. Live GETs still use the real scalar-state path.
    observations=dict(battery_soc=63,soc_valid=True,soc_fresh=True,grid_power_valid=True,
        grid_power_fresh=True,grid_power_available=True,grid_power_age_s=0,grid_power_age_seconds=0,
        actual_zendure_power_valid=True,actual_zendure_power_fresh=True,sma_battery_soc=72,
        sma_battery_display_power=420,second_battery_data_valid=True,second_battery_data_fresh=True,
        second_battery_data_available=True,second_battery_data_age_seconds=0,
        primary_storage_current_discharge_floor_supported=True,primary_storage_current_discharge_floor_valid=True,
        primary_storage_current_discharge_floor_fresh=True,primary_storage_current_discharge_floor_soc_percent=20,
        graph_history=history)
    class StateFixture(ControllerState):
        def snapshot(self,**kw):
            d=super().snapshot(**kw);d.update(observations);return d
    # Use the same fixture and actual V3 writer as existing GH4/UI-QA. No
    # changes to the prior fixture or to production code. Extra day points
    # make the status chart representative; they are synthetic observations.
    fixture=runpy.run_path(str(HOST/FIXTURE));helper=runpy.run_path(str(HOST/CHART_HELPER))
    lock=json.loads((root/'static/vendor/chartjs/chartjs.lock.json').read_text())
    require(lock['path']=='static/vendor/chartjs/chart.umd.min.js','SCREENSHOT_CHART_PATH_CHANGED')
    bundle=helper['bundle_contract'](root/lock['path'],lock['sha256'],lock['version'])
    with tempfile.TemporaryDirectory(prefix='zec-gh4-fixture-') as td, \
         patch.object(time,'time',return_value=stamp),patch.object(web_ui,'datetime',FixtureDateTime), \
         patch.object(web_ui,'replay_service_available',return_value=False), \
         patch.object(socket.socket,'connect',_deny_network(socket.socket.connect)), \
         patch.object(socket.socket,'connect_ex',_deny_network(socket.socket.connect_ex)), \
         patch.object(socket.socket,'sendto',_deny_network(socket.socket.sendto)):
        temp=Path(td);baseclient,base,g,j=fixture['build_care_http_fixture'](temp);baseclient.close()
        rows=[];start=int(stamp*1000)-12*3600*1000
        c=connect_graph_core(g)
        try:
            c.execute('UPDATE graph_runs SET start_ms=? WHERE run_id=7',(start,))
            c.execute('UPDATE graph_config_timeline SET effective_from_ms=?',(start,))
            for i in range(720):
                ts=start+i*60000;p=int(400+200*math.sin(i/9))
                row=dict(ts_ms=ts,run_id=7,cycle_index=100+i,quality_flags=255,raw_grid_power_dw=p,
                    grid_power_dw=p,control_grid_power_dw=p,control_grid_power_smoothed_dw=p,
                    zendure_actual_power_dw=9000,zendure_soc_tenths_percent=int(450+180*i/720),
                    primary_power_dw=4200,primary_soc_tenths_percent=int(580+140*i/720),
                    command_desired_target_dw=9500,target_final_dw=9500,pv_power_dw=28000,house_power_dw=15000)
                require(insert_system_sample(c,row),'SCREENSHOT_SAMPLE_INSERT_FAILED');rows.append(row)
            c.commit()
        finally:c.close()
        config=temp/'config.json';cfg=json.loads(config.read_text())
        override=dict(DEVICE_ID='TESTDEVICE',MQTT_BROKER='192.0.2.1',MQTT_USER='',MQTT_PASSWORD='',
            GRID_METER_SOURCE='sma_energy_meter_udp',UI_DARK_MODE=True,UI_MODE='standard',HEADLESS_MODE=False,
            SECOND_BATTERY_INTEGRATION_ENABLED=True,SECOND_BATTERY_SOURCE_PROFILE='modbus_template',
            SECOND_BATTERY_MODBUS_TEMPLATE='sma_sunny_island',SECOND_BATTERY_MODBUS_HOST='192.0.2.2',
            SECOND_BATTERY_DISPLAY_NAME='Primärspeicher (Test)',SECOND_BATTERY_CAPACITY_WH=13000,
            SECOND_BATTERY_MAX_CHARGE_POWER_W=4600,SECOND_BATTERY_MAX_DISCHARGE_POWER_W=4600)
        cfg.update(override,MEASUREMENT_LOG_DIR=str(temp/'logs'),MEASUREMENT_LOG_FALLBACK_DIR=str(temp/'fallback'),FILE_LOG_DIR=str(temp/'logs'))
        config.write_text(json.dumps(cfg));manager=ConfigManager(str(config));manager.load()
        state=StateFixture(startup_epoch=stamp-3600,startup_time=FixtureDateTime.fromtimestamp(stamp-3600),
            battery_soc=63,last_soc_update_epoch=stamp,raw_grid_power=-40,grid_power=-40,grid_power_sample_epoch=stamp,
            actual_zendure_system_signed_power=900,last_zendure_power_update_epoch=stamp,sma_battery_soc=72,
            sma_battery_power=-420,sma_battery_display_power=420,last_sma_battery_update_epoch=stamp,
            primary_storage_source_profile='modbus_template',primary_storage_source_type='modbus',
            current_mode='AUTO_CHARGE',last_input_power=950)
        # Never enter TestClient lifespan: it would start product services.
        client=TestClient(web_ui.create_app(manager,state));errors=[];results={};routes=[]
        cfg_before=file_sha(config)
        try:
            health=client.get('/health').json()
            require(health.get('alive') is True and health.get('version')==APP_VERSION and health.get('build_id')==APP_BUILD_ID
                    and health.get('instance_owner',{}).get('active') is False,'SCREENSHOT_HEALTH_IDENTITY')
            soc=client.get('/storage-soc-day-data?date='+fixed.date().isoformat()).json()
            valid=[p for p in soc.get('points',[]) if p.get('zendure_soc_valid') is True and p.get('zendure_soc') is not None]
            require(soc.get('source')=='graph_core_v3_1min' and not soc.get('error') and len(valid)>=120,'SCREENSHOT_SOC_HISTORY_MISSING')
            with sync_playwright() as pw:
                browser=pw.chromium.launch(executable_path=chromium,headless=True,args=['--no-sandbox','--disable-background-networking','--disable-component-update'])
                try:
                    specs=(('status','/',['status_v2.css'],['status_v2.js']),
                           ('graph','/graph',['status_v2.css','graph_v14_1.css'],['vendor/chartjs/chart.umd.min.js','graph_v14_1.js']),
                           ('settings','/settings',['status_v2.css','settings_v2.css'],['settings_v2.js']))
                    for role,path,css,js in specs:
                        ctx=browser.new_context(viewport={'width':WIDTH,'height':HEIGHT},device_scale_factor=1,locale='de-DE',
                            timezone_id='Europe/Berlin',reduced_motion='reduce',color_scheme='dark')
                        try:
                            page=ctx.new_page();page.clock.set_fixed_time(fixed);page.route('**/*',lambda r:r.abort())
                            page.on('pageerror',lambda e:errors.append(str(e)))
                            response=client.get(path);require(response.status_code==200,'SCREENSHOT_PAGE_HTTP')
                            html=re.sub(r'<script[^>]*src="[^"]+"[^>]*></script>','',response.text)
                            html=re.sub(r'<link[^>]*href="/static/[^"]+"[^>]*>','',html)
                            page.set_content(html,wait_until='domcontentloaded')
                            for f in css:page.add_style_tag(path=str(root/'static'/f))
                            def bridge(_,p,method):
                                read_path(p,method);r=client.get(p);routes.append(dict(role=role,path=urlsplit(p).path,http=r.status_code))
                                return dict(status=r.status_code,data=r.json())
                            page.expose_binding('__zecRead',bridge)
                            # Exactly the existing offline browser-QA bridge;
                            # no claim of native-origin/storage coverage.
                            page.evaluate('''()=>{const store={};Object.defineProperty(window,'localStorage',{configurable:true,value:{getItem:k=>store[k]??null,setItem:(k,v)=>store[k]=String(v),removeItem:k=>delete store[k]}});window.fetch=async(path,opt={})=>{const r=await window.__zecRead(String(path),opt.method||'GET');return {ok:r.status>=200&&r.status<300,status:r.status,json:async()=>r.data,clone(){return this}}}}''')
                            for f in js:page.add_script_tag(path=str(root/'static'/f))
                            if role=='settings':
                                page.evaluate("window.dispatchEvent(new Event('DOMContentLoaded'))")
                                page.locator('.settings-category-sticky h1').wait_for(timeout=15000)
                                require(page.locator('#settingsNav .category-link').count()>0,'SCREENSHOT_SETTINGS_EMPTY')
                            elif role=='graph':
                                page.wait_for_function("()=>window.Chart?.getChart(document.querySelector('#gfPowerChart')) && document.querySelector('#gfBusyBadge').hidden",timeout=30000)
                                require(page.evaluate('Chart.version')==bundle['version'],'SCREENSHOT_CHART_RUNTIME_VERSION')
                                require(page.evaluate("()=>Chart.getChart(document.querySelector('#gfPowerChart')).data.datasets.some(d=>d.data.some(p=>p.y!==null && Number.isFinite(p.y)))"),'SCREENSHOT_GRAPH_DATA_EMPTY')
                            else:
                                page.wait_for_function("()=>document.querySelector('#storageSocStatus').textContent.startsWith('Stand:') && document.querySelector('#storageSocLoading').hidden",timeout=15000)
                                box=page.locator('.zec-soc-day-card').bounding_box();require(box and box['y']>=0 and box['y']+box['height']<=HEIGHT,'SCREENSHOT_STATUS_CHART_CROPPED')
                            page.evaluate('document.fonts.ready');page.wait_for_timeout(300)
                            require(APP_VERSION_LABEL in page.locator('.zec-version-pill, #headerVersion').all_text_contents(),'SCREENSHOT_UI_VERSION_MISMATCH')
                            geom=page.evaluate('''()=>({fonts:document.fonts.status,width:document.documentElement.scrollWidth,viewport:innerWidth,visible:document.visibilityState})''')
                            require(geom['fonts']=='loaded' and geom['width']<=WIDTH+1 and geom['viewport']==WIDTH,'SCREENSHOT_GEOMETRY')
                            if role!='settings':
                                selector='#storageSocChart' if role=='status' else '#gfPowerChart'
                                canvas=page.locator(selector).evaluate('''c=>{const data=c.getContext('2d').getImageData(0,0,c.width,c.height).data;let ink=0;for(let i=3;i<data.length;i+=4)if(data[i]>16)ink++;return {width:c.width,height:c.height,ink}}''')
                                require(canvas['width']>=100 and canvas['height']>=50 and canvas['ink']>=100,'SCREENSHOT_CANVAS_EMPTY');geom['canvas']=canvas
                            require(not errors and all(r['http']==200 for r in routes),'SCREENSHOT_BROWSER_OR_HTTP_FAILURE')
                            f=out/(role+'.png');page.screenshot(path=str(f),full_page=False,animations='disabled')
                            require(png_dimensions(f)==(WIDTH,HEIGHT),'SCREENSHOT_DIMENSIONS')
                            results[role]=dict(sha256=file_sha(f),size=f.stat().st_size,width=WIDTH,height=HEIGHT,geometry=geom)
                        finally:ctx.close()
                finally:browser.close()
        finally:client.close()
        require(file_sha(config)==cfg_before,'SCREENSHOT_CONFIG_MUTATED')
        fixture_digest=hashlib.sha256(json.dumps(dict(time=FIXED_TIME,overrides=override,rows=rows,observations=observations,
                fixture_sha256=file_sha(HOST/FIXTURE),renderer_sha256=file_sha(__file__)),sort_keys=True,separators=(',',':')).encode()).hexdigest()
        report=dict(status='PRIVATE_RENDER_COMPLETE',version=APP_VERSION,build_id=APP_BUILD_ID,fixture_time=FIXED_TIME,
            fixture_sha256=fixture_digest,synthetic=True,viewport=[WIDTH,HEIGHT],dpr=1,locale='de-DE',timezone='Europe/Berlin',theme='dark',
            transport='OFFLINE_ASGI_GET_STORAGE_DOUBLE',native_browser_origin='NOT_EVALUATED',visual_review='PENDING',
            product_lifespan_started=False,device_writes=0,health_identity=dict(version=health['version'],build_id=health['build_id']),
            soc_history_points=len(valid),chartjs=bundle,images=results,routes=routes,errors=errors,publication_gate='NOT_EVALUATED')
        (out/'worker.json').write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n')


def capture(*,preview_root=None,archive=None,contract_path=None,contract_sha256=None,register_path=None,
            register_sha256=None,version=None,build_id=None,output_dir,chromium='/usr/bin/chromium'):
    """Separate final-package candidate identity from explicitly nonrelease previews."""
    from tools import delivery_identity_gate as delivery, package_composition as composition
    preview=preview_root is not None
    require(preview != (archive is not None),'SCREENSHOT_SOURCE_MODE_REQUIRED')
    pins=(contract_path,contract_sha256,register_path,register_sha256,version,build_id)
    require(all(x is None for x in pins) if preview else all(x is not None for x in pins),'SCREENSHOT_RELEASE_PINS_REQUIRED')
    out=Path(output_dir).resolve();require(not out.exists(),'SCREENSHOT_OUTPUT_EXISTS')
    with tempfile.TemporaryDirectory(prefix='zec-gh4-capture-') as td:
        temp=Path(td);record=None
        if preview:
            root=Path(preview_root).resolve();require(root.is_dir(),'SCREENSHOT_PREVIEW_ROOT')
        else:
            src=Path(archive);require(src.is_file() and not src.is_symlink() and 0<src.stat().st_size<=delivery.MAX_PACKAGE_BYTES,'SCREENSHOT_PACKAGE_INVALID')
            local=temp/src.name;shutil.copyfile(src,local)
            verification=delivery.verify_delivery(archive=local,contract_path=contract_path,contract_sha256=contract_sha256,
                    register_path=register_path,register_sha256=register_sha256,version=version,build_id=build_id,intent='retry')
            require(verification['gate']=='PASS' and verification['decision']=='EXACT_RETRY','SCREENSHOT_REGISTERED_PACKAGE_REQUIRED')
            record=verification['record'];root=temp/'extracted';root.mkdir();delivery._extract_verified_shape(local,root,version)
            require(file_sha(local)==record['installer_sha256'],'SCREENSHOT_PACKAGE_DRIFT')
        require(not out.is_relative_to(root),'SCREENSHOT_OUTPUT_INSIDE_SOURCE')
        before=composition.inventory(root);source_sha=hashlib.sha256(composition.canonical_json(before)).hexdigest()
        out.mkdir(parents=True,exist_ok=False)
        # -I avoids ambient PYTHONPATH/user site; -B prevents source-tree cache writes.
        env=dict(os.environ,TZ='Europe/Berlin',HOME=str(temp),PYTHONDONTWRITEBYTECODE='1')
        with (out/'worker.log').open('xb') as log:
            result=subprocess.run([sys.executable,'-I','-B',str(Path(__file__).resolve()),'--worker',str(root),str(out),chromium],
                cwd=temp,env=env,stdout=log,stderr=subprocess.STDOUT,timeout=180)
        require(result.returncode==0,'SCREENSHOT_WORKER_FAILED')
        require(composition.inventory(root)==before,'SCREENSHOT_SOURCE_DRIFT')
        report=json.loads((out/'worker.json').read_text());require(report['status']=='PRIVATE_RENDER_COMPLETE' and set(report['images'])==set(ROLES),'SCREENSHOT_WORKER_RESULT')
        if record is not None:
            require(report['version']==version and report['build_id']==build_id and file_sha(src)==record['installer_sha256'],'SCREENSHOT_FINAL_IDENTITY_DRIFT')
        for role in ROLES:
            p=out/(role+'.png');row=report['images'][role]
            require(file_sha(p)==row['sha256'] and p.stat().st_size==row['size'] and png_dimensions(p)==(WIDTH,HEIGHT),'SCREENSHOT_IMAGE_DRIFT')
            name=candidate_name(report['version'],role,preview);p.rename(out/name);row['name']=name
        report.update(status='WIP_PREVIEW_ONLY' if preview else 'PRIVATE_RELEASE_SCREENSHOT_CANDIDATES',source_inventory_sha256=source_sha,
            source_files=len(before),record=record,release_authorized=False,remote_write_authorized=False)
        (out/'result.json').write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n');return report


def main():
    if len(sys.argv)==5 and sys.argv[1]=='--worker':
        _worker(Path(sys.argv[2]).resolve(),Path(sys.argv[3]),sys.argv[4]);return 0
    sys.path.insert(0,str(HOST))
    p=argparse.ArgumentParser(description=__doc__);mode=p.add_mutually_exclusive_group(required=True)
    mode.add_argument('--preview-root');mode.add_argument('--archive')
    for key in ('contract-path','contract-sha256','register-path','register-sha256','version','build-id'):p.add_argument('--'+key)
    p.add_argument('--output-dir',required=True);p.add_argument('--chromium',default='/usr/bin/chromium')
    try:print(json.dumps(capture(**vars(p.parse_args())),ensure_ascii=False,indent=2));return 0
    except (ValueError,OSError,RuntimeError,subprocess.TimeoutExpired) as e:print(json.dumps(dict(status='SCREENSHOT_HOLD',reason=str(e),publication_gate='NOT_EVALUATED')));return 1


if __name__=='__main__':raise SystemExit(main())
