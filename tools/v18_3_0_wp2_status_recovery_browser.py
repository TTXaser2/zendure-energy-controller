#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Offline Chromium, genuine HTML/assets and isolated real ASGI GET routes.
Native loopback navigation is blocked by the execution environment. No real
origin/storage/network, device or broker acceptance is inferred.
"""
import argparse
import json
import re
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from playwright.sync_api import sync_playwright
from fastapi.testclient import TestClient
from config_manager import ConfigManager, DEFAULT_CONFIG
from state import ControllerState
from tests.test_v18_3_wp2_mqtt_stable_recovery import DEVICE, full, send, snapshot
from tests.test_v12_11_2_rc19_status_diagnostics_stabilization import _METRICS
import web_ui


def run(output):
    checks, errors, network = [], [], []
    def check(name, value, detail=None):
        checks.append({'name':name, 'pass':bool(value), 'detail':detail})
        print(('PASS ' if value else 'FAIL ')+name, flush=True)
    with tempfile.TemporaryDirectory(prefix='zec-offline-status-') as tmp, sync_playwright() as pw:
        root = Path(tmp)
        browser = pw.chromium.launch(executable_path='/usr/bin/chromium', args=['--no-sandbox'], headless=True)
        try:
            for mode,width in (('standard',1280),('expert',390)):
                cfg = dict(DEFAULT_CONFIG, DEVICE_ID=DEVICE, HEADLESS_MODE=False,
                           UI_MODE=mode, ZENDURE_LOCAL_API_ENABLED=False,
                           SECOND_BATTERY_INTEGRATION_ENABLED=False,
                           MEASUREMENT_LOG_DIR=str(root/mode),
                           MEASUREMENT_DB_PATH=str(root/mode/'measurements.sqlite3'),
                           OPERATIONAL_EVENTS_DB_PATH=str(root/mode/'events.sqlite3'))
                (root/mode).mkdir(); p=root/mode/'config.json'; p.write_text(json.dumps(cfg))
                manager=ConfigManager(str(p)); manager.load()
                s=ControllerState()
                now=time.monotonic(); s.mark_zendure_mqtt_connect(time.time()-100,now_monotonic=now-100)
                full(s,now-95); full(s,now-45); snapshot(s,now)
                assert s.zendure_mqtt_recovery_snapshot()['stable']
                # Actual ASGI routes with lifespan disabled, no external IO.
                with patch('web_ui.replay_service_available',return_value=False), patch('web_ui.get_system_metrics',return_value=_METRICS):
                    client=TestClient(web_ui.create_app(manager,s))
                    try:
                        initial=client.get('/');assert initial.status_code==200
                        html=re.sub(r'<link[^>]*href="/static/[^>]*>', '', re.sub(r'<script[^>]*src="[^"\n]+"[^>]*></script>', '', initial.text))
                        page=browser.new_page(viewport={'width':width,'height':900},has_touch=width<620,reduced_motion='reduce')
                        page.route('**/*',lambda r:r.abort())
                        page.on('pageerror',lambda e:errors.append(str(e)))
                        def bridge(_,path,method):
                            assert method=='GET' and path.startswith('/') and not path.startswith('//')
                            allowed={'/status-view-data','/status-live-data','/grid-mini-data','/soc-day-data','/storage-soc-day-data'}
                            if path.split('?',1)[0] not in allowed:
                                network.append({'path':path,'status':0,'method':method})
                                return {'status':404,'data':{}}
                            r=client.get(path);network.append({'path':path,'status':r.status_code,'method':method})
                            return {'status':r.status_code,'data':r.json()}
                        try:
                            page.set_content(html,wait_until='domcontentloaded')
                            page.add_style_tag(path=str(ROOT/'static/status_v2.css'))
                            page.expose_binding('__statusBridge',bridge)
                            page.evaluate('''()=>{window.fetch=async (path,opt={})=>{const r=await window.__statusBridge(String(path),opt.method||'GET');return {ok:r.status>=200&&r.status<300,status:r.status,json:async()=>r.data}}}''')
                            page.add_script_tag(path=str(ROOT/'static/status_v2.js'))
                            label=page.locator('[data-zec="diag.mqtt"]');label.wait_for()
                            check(mode+' initial stable',label.inner_text()=='Stabil bestätigt',label.inner_text())
                            button=page.locator('[data-lower="diagnostics"] .zec-info-button')
                            button.scroll_into_view_if_needed()
                            if width<620:button.tap()
                            else:button.press('Enter')
                            pop=page.locator('#zecInfoPopover');body=page.locator('#zecInfoText')
                            pop.wait_for(state='visible');check(mode+' initial recovery detail', 'Stabil bestätigt' in body.inner_text())
                            check(mode+' mobile panel geometry',('is-mobile-panel' in (pop.get_attribute('class') or ''))==(width<620))
                            body.evaluate('(el)=>el.scrollTop=Math.min(100,el.scrollHeight-el.clientHeight)')
                            prior=body.evaluate('(el)=>el.scrollTop')
                            send(s,time.monotonic(),'gridInputPower','bad','headunit_power')
                            assert s.zendure_mqtt_overall_status=='ZENDURE_MQTT_OK'
                            page.wait_for_function('''()=>document.querySelector('[data-zec="diag.mqtt"]').textContent==='Kein aktueller Live-Nachweis' ''',timeout=8000)
                            check(mode+' live compact downgrade',page.locator('[data-chain="mqtt"]').get_attribute('class')!='ok')
                            check(mode+' open detail downgrades without reopen','Kein aktueller Live-Nachweis' in body.inner_text() and 'Stabil bestätigt' not in body.inner_text())
                            check(mode+' detail scroll retained',abs(body.evaluate('(el)=>el.scrollTop')-prior)<=1,prior)
                            full(s,time.monotonic()); snapshot(s,time.monotonic())
                            page.wait_for_function('''()=>document.querySelector('[data-zec="diag.mqtt"]').textContent==='Wiederempfang · Prüfung läuft' ''',timeout=8000)
                            check(mode+' open detail receiving without reopen','Wiederempfang · Prüfung läuft' in body.inner_text() and 'Stabil bestätigt' not in body.inner_text())
                            page.keyboard.press('Escape');check(mode+' Escape dismisses',not pop.is_visible())
                            check(mode+' no horizontal overflow',page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1'))
                        finally:page.close()
                    finally:client.close()
            check('actual status view ASGI',any(x['path'].startswith('/status-view-data') and x['status']==200 for x in network))
            check('no browser write requests',all(x['method']=='GET' for x in network))
            check('no uncaught JS errors',not errors,errors)
        finally:
            browser.close()
            output.write_text(json.dumps({'scope':'offline Chromium genuine HTML/CSS/JS, isolated ASGI via binding, synthetic observations; native origin/storage and hardware NOT_EVALUABLE','checks':checks,'errors':errors,'network':network},ensure_ascii=False,indent=2)+'\n')
    return 0 if checks and all(x['pass'] for x in checks) else 1

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--output',type=Path,required=True)
    sys.exit(run(parser.parse_args().output))
