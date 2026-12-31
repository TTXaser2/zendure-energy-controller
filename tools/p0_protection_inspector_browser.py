# SPDX-License-Identifier: AGPL-3.0-or-later
"""P0-C real Chromium, production UI/Chart.js, isolated real Graph V3 ASGI.
No external network, devices or productive files. Storage is an explicit test double.
"""
from __future__ import annotations
import argparse
from contextlib import closing
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
import runpy
import sqlite3
import sys
import tempfile
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from graph_core_v3 import encode_protection_sample, insert_system_sample
from measurement_v4_contract import P0_PROTECTION_FIELDS
from playwright.sync_api import sync_playwright


def run():
    fixture = runpy.run_path(str(ROOT / 'tests/test_v18_2_0_care_real_api_integration.py'))
    lock = json.loads((ROOT / 'static/vendor/chartjs/chartjs.lock.json').read_text())
    sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
    assert sha(ROOT / lock['path']) == lock['sha256']
    checks, errors, requests = [], [], []
    def check(condition, name):
        assert condition, name
        checks.append(name)
    with tempfile.TemporaryDirectory(prefix='zec-p0-inspector-') as tmp:
        client, base, db, journal = fixture['build_care_http_fixture'](Path(tmp))
        try:
            observed, absent, flow, legacy = base + 3000, base + 6000, base + 9000, base + 1000
            # Distinct exact raw samples, no invented history or device access.
            from tests.test_p0_protection_graph_history import observations
            values = observations()
            values['protection_manual_counterflow_status'] = 'OPPOSING_FLOW_OBSERVED'
            values['protection_manual_counterflow_reason'] = 'OPPOSITE_OBSERVED_DIRECTIONS'
            fields = encode_protection_sample(values)
            with closing(sqlite3.connect(db)) as conn, conn:
                sql = 'UPDATE measurement_raw SET ' + ','.join(f'{key}=?' for key in fields) + ' WHERE ts_ms=?'
                conn.execute(sql, (*fields.values(), observed))
                sample = dict(values, protection_care_execution_status='AC_FLOW_OBSERVED', protection_care_attention_required=False)
                fields = encode_protection_sample(sample)
                conn.execute(sql, (*fields.values(), flow))
                # Synthetic persisted receipt and observation, queried via the real V3 API.
                receipt = {"event_id": 77, "dispatch_sequence_id": 1, "signed_issued_w": 0,
                           "receipts": [{"field": field, "value": 0, "status": "LOCAL_ACCEPTED", "attempted": True}
                                        for field in ("input_limit", "output_limit")]}
                observation = {"event_id": 77, "dispatch_sequence_id": 1, "issued_target_w": 0,
                               "historical_observation": True, "device_ack": False,
                               "readback_scope": "NEUTRALIZATION_LIMITS_ONLY", "readback": "OBSERVED_MATCH",
                               "physical_tracking": "OBSERVED_MATCH", "observed_signed_w": 0,
                               "readback_input_limit_w": 0, "readback_output_limit_w": 0}
                conn.execute("UPDATE graph_command_events SET publish_event_id=77,desired_target_dw=13000,"
                             "issued_target_dw=0,dispatch_session_id='fixture',dispatch_sequence_id=1,"
                             "command_truth_status='BOUND_LOCAL_ACCEPTED',command_timestamp_kind='PUBLISH_EPOCH',"
                             "command_truth_json=?,command_evidence_key='DISPATCH' WHERE event_id=77", (json.dumps(receipt),))
                conn.execute("INSERT INTO graph_command_events(event_id,ts_ms,run_id,entity_id,event_type,publish_event_id,"
                             "dispatch_session_id,dispatch_sequence_id,command_truth_json,command_evidence_key) "
                             "VALUES(79,?,7,1,'ISSUED_HTTP_OBSERVATION',77,'fixture',1,?,'observation')",
                             (absent,json.dumps(observation)))
                conn.execute("UPDATE measurement_raw SET command_publish_event_id=77 WHERE ts_ms=?", (observed,))
                # CP470 separates receipt-bound dispatch order from legacy order.
                # A partial second operation belongs to the same dispatch session;
                # the earlier legacy row must be inspected separately, never reached via Previous.
                partial = {"event_id": 78, "dispatch_sequence_id": 2, "signed_issued_w": None,
                           "receipts": [{"field": "input_limit", "value": 650,
                                         "status": "LOCAL_REJECTED", "attempted": True}]}
                conn.execute("INSERT INTO graph_command_events(event_id,ts_ms,run_id,entity_id,event_type,publish_event_id,desired_target_dw,"
                             "dispatch_session_id,dispatch_sequence_id,command_truth_status,command_timestamp_kind,command_truth_json,command_evidence_key) "
                             "VALUES(78,?,7,1,'PUBLISHED',78,6500,'fixture',2,'BOUND_LOCAL_PARTIAL','PUBLISH_EPOCH',?,'DISPATCH')", (flow,json.dumps(partial)))
                conn.execute("UPDATE measurement_raw SET command_publish_event_id=78 WHERE ts_ms=?", (flow,))
                insert_system_sample(conn, {"ts_ms": legacy, "run_id": 7, "cycle_index": 1,
                                           "quality_flags": 7, "grid_power_dw": -250,
                                           "zendure_actual_power_dw": 0, "zendure_soc_tenths_percent": 200,
                                           "command_desired_target_dw": 0})
                conn.execute("INSERT INTO graph_command_events(event_id,ts_ms,run_id,entity_id,event_type,publish_event_id,desired_target_dw) VALUES(80,?,7,1,'PUBLISHED',80,0)", (legacy,))
                conn.execute("UPDATE measurement_raw SET command_publish_event_id=80 WHERE ts_ms=?", (legacy,))
            before = [sha(db), sha(journal)]
            payload = client.get(f'/api/graph/v1/inspector?ts_ms={observed}&tolerance_ms=0').json()
            check(payload['protection_observation']['sample_ms'] == observed, 'real API exact sample')
            check(set(payload['protection_observation']['values']) == set(P0_PROTECTION_FIELDS), '26 fields in API')
            # Real API independently confirms both navigation scopes before DOM checks.
            nav_url = lambda eid: f'/api/graph/v1/command-publish-neighbors?event_id={eid}&start_ms={base-1000}&end_ms={flow+1000}'
            a, b, old = (client.get(nav_url(eid)).json() for eid in (77,78,80))
            check(a['meta']['order_scope']=='BOUND_DISPATCH_SESSION' and a['next']['event_id']==78, 'bound API next')
            check(b['previous']['event_id']==77 and b['next'] is None, 'bound API cannot cross to legacy')
            check(old['meta']['order_scope']=='LEGACY_TIMESTAMP_ORDER' and old['previous'] is None and old['next'] is None, 'legacy API cannot cross into bound session')
            follow_url = lambda eid: f'/api/graph/v1/command-follow?event_id={eid}&before_ms=15000&after_ms=180000'
            first_follow, legacy_follow = (client.get(follow_url(eid)).json() for eid in (77,80))
            check(observed in first_follow['timeline']['timestamps_ms'] and absent in first_follow['timeline']['timestamps_ms'] and flow not in first_follow['timeline']['timestamps_ms'], 'bound follow censored at next publish')
            check(legacy_follow['timeline']['timestamps_ms']==[legacy], 'legacy follow has exactly one raw sample')
            html = client.get('/graph').text
            html = re.sub(r'<script[^>]*src="[^"]+"[^>]*></script>', '', html)
            html = re.sub(r'<link[^>]*href="/static/[^"]+"[^>]*>', '', html)
            with sync_playwright() as pw:
                browser = pw.chromium.launch(executable_path='/usr/bin/chromium', headless=True, args=['--no-sandbox'])
                try:
                    for width in (1280, 390, 320):
                        ctx = browser.new_context(viewport={'width': width, 'height': 940}, locale='de-DE', timezone_id='Europe/Berlin', has_touch=width<760)
                        page = ctx.new_page(); page.on('pageerror', lambda e: errors.append(str(e)))
                        page.route('**/*', lambda route: route.abort())
                        page.set_content(html, wait_until='domcontentloaded')
                        for css in ('status_v2.css', 'graph_v14_1.css'):
                            page.add_style_tag(path=str(ROOT/'static'/css))
                        def bridge(_source, raw):
                            path = str(raw)
                            assert path.startswith('/api/graph/v1/'), path
                            requests.append(path); r = client.get(path)
                            return {'status':r.status_code,'data':r.json()}
                        page.expose_binding('__zecAsgiRead', bridge)
                        page.evaluate('''() => {const store={};Object.defineProperty(window,'localStorage',{configurable:true,value:{getItem:k=>store[k]??null,setItem:(k,v)=>{store[k]=String(v)}}});window.fetch=async p=>{const r=await window.__zecAsgiRead(String(p));return {ok:r.status>=200&&r.status<300,status:r.status,json:async()=>r.data};};}''')
                        page.add_script_tag(path=str(ROOT/lock['path']))
                        page.add_script_tag(path=str(ROOT/'static/graph_v14_1.js'))
                        page.wait_for_function("() => window.Chart?.getChart(document.querySelector('#gfPowerChart')) && document.querySelector('#gfBusyBadge').hidden", timeout=30000)
                        check(page.evaluate('Chart.version') == lock['version'], f'{width}: pinned Chart.js')
                        page.locator('#gfCustomToggle').click()
                        # One or two minutes: distinguish adjacent 3-s samples.
                        zone = ZoneInfo('Europe/Berlin')
                        start = (base//60000)*60000
                        end = ((flow//60000)+1)*60000
                        fmt=lambda ms: datetime.fromtimestamp(ms/1000,zone).strftime('%Y-%m-%dT%H:%M')
                        page.locator('#gfFrom').fill(fmt(start));page.locator('#gfTo').fill(fmt(end))
                        page.locator('#gfApplyRange').click()
                        page.wait_for_function("() => document.querySelector('#gfBusyBadge').hidden && window.Chart?.getChart(document.querySelector('#gfPowerChart'))",timeout=30000)
                        def click_cursor(ts):
                            if width<760 and page.locator('#gfContextPanel').is_visible():
                                page.locator('#gfCloseContext').click()
                            page.locator('#gfPowerChart').scroll_into_view_if_needed()
                            # Real app pointer event routed through its canvas handler.
                            page.evaluate('''ts=>{const c=document.querySelector('#gfPowerChart'),ch=Chart.getChart(c),r=c.getBoundingClientRect();const x=r.left+ch.scales.x.getPixelForValue(ts)*r.width/ch.width;c.dispatchEvent(new PointerEvent('pointerup',{bubbles:true,clientX:x,clientY:r.top+r.height/2,pointerType:'mouse'}));}''',ts)
                        def select(ts):
                            click_cursor(ts)
                            page.wait_for_function("() => document.querySelector('#gfInspectorTime').textContent!=='lädt…'",timeout=15000)
                            page.wait_for_function("() => !document.querySelector('#gfInspectorContent').hidden",timeout=15000)
                        select(observed)
                        root = page.locator('#gfInspectorProtection')
                        check('Blockiert' in root.inner_text() and 'Gegenläufige Leistung beobachtet' in root.inner_text(),f'{width}: recorded historical status')
                        check('kein Live-Alarm' in root.inner_text() and 'belegt weder Command-Wirkung' in root.inner_text(), f'{width}: no false efficacy or alarm claim')
                        details=page.locator('#gfInspectorProtectionDetails');details.locator('summary').click()
                        fields_ui=page.locator('#gfInspectorProtectionFields')
                        check(fields_ui.locator('.gf-kv').count()==26,f'{width}: all 26 fields')
                        check('−300,5 W' in fields_ui.inner_text() or '-300,5 W' in fields_ui.inner_text(),f'{width}: signed decimal power')
                        check('0 W' in fields_ui.inner_text() and 'Nein' in fields_ui.inner_text(),f'{width}: explicit zero and false')
                        check(fields_ui.evaluate('el=>el.scrollWidth<=el.clientWidth+1'),f'{width}: no horizontal overflow')
                        select(absent)
                        check('Keine Schutzbeobachtung' in root.inner_text() and not details.is_visible(),f'{width}: no stale detail from preceding sample')
                        select(flow)
                        check('Leistungsfluss in Sollrichtung beobachtet' in root.inner_text() and 'belegt weder Command-Wirkung' in root.inner_text(),f'{width}: observed flow not efficacy')
                        # Real follow, with next publish censoring and a fresh
                        # cursor handler when navigating to a different event.
                        select(observed)
                        inspector_truth=page.locator('#gfInspectorCommandTruth')
                        inspector_truth.locator('xpath=..').locator('summary').click()
                        check(inspector_truth.locator('.gf-kv').filter(has_text='Gewünschtes Ziel').locator('b').inner_text()=='1.300 W', f'{width}: inspector desired remains distinct')
                        check(inspector_truth.locator('.gf-kv').filter(has_text='Lokal ausgegeben').locator('b').inner_text()=='0 W', f'{width}: inspector actual zero')
                        check('kein Live-/Kausalnachweis' in inspector_truth.inner_text(), f'{width}: historical observation explicit')
                        page.locator('#gfFollowLinked').click()
                        page.wait_for_function("() => document.querySelector('#gfCommandBadge').textContent==='#77' && !document.querySelector('#gfCommandNext').disabled",timeout=15000)
                        command_truth=page.locator('#gfCommandTruth')
                        check(command_truth.locator('.gf-kv').filter(has_text='Lokal ausgegeben').locator('b').inner_text()=='0 W',f'{width}: follow actual zero')
                        check('1.300 W' in command_truth.inner_text() and 'beide Limits' in command_truth.inner_text() and 'Nicht nachgewiesen' in command_truth.inner_text(),f'{width}: desired, limit observation and no device ACK')
                        check(command_truth.evaluate('el=>el.scrollWidth<=el.clientWidth+1'),f'{width}: truth panel fits viewport')
                        follow_root=page.locator('#gfCommandProtection')
                        def follow_cursor(ts):
                            page.locator('#gfCommandChart').scroll_into_view_if_needed()
                            page.evaluate('''ts=>{const c=document.querySelector('#gfCommandChart'),ch=Chart.getChart(c),r=c.getBoundingClientRect();const x=r.left+ch.scales.x.getPixelForValue(ts)*r.width/ch.width;c.dispatchEvent(new PointerEvent('pointermove',{bubbles:true,clientX:x,clientY:r.top+r.height/2,pointerType:'mouse'}));}''',ts)
                        follow_cursor(observed)
                        check('Blockiert' in follow_root.inner_text() and 'kein Nachweis der Wirkung dieses Publish' in follow_root.inner_text(),f'{width}: follow actual observation not causality')
                        follow_cursor(absent)
                        check('Keine Schutzbeobachtung' in follow_root.inner_text() and 'Blockiert' not in follow_root.inner_text(),f'{width}: follow missing point not filled')
                        page.locator('#gfCommandNext').click()
                        page.wait_for_function("() => document.querySelector('#gfCommandBadge').textContent==='#78' && !document.querySelector('#gfCommandPrevious').disabled",timeout=15000)
                        check(command_truth.locator('.gf-kv').filter(has_text='Lokal ausgegeben').locator('b').inner_text()=='Nicht nachgewiesen',f'{width}: partial operation does not inherit zero or issue proof')
                        check('lokal abgelehnt' in command_truth.inner_text() and 'Payload 2' not in command_truth.inner_text() and 'Historische Istbeobachtung 1' not in command_truth.inner_text(),f'{width}: no stale receipt or observation after navigation')
                        check(page.locator('#gfCommandNext').is_disabled(),f'{width}: bound navigation stops before legacy')
                        follow_cursor(flow)
                        check('Leistungsfluss in Sollrichtung beobachtet' in follow_root.inner_text(),f'{width}: follow navigation updates cursor data')
                        page.locator('#gfCommandPrevious').click()
                        page.wait_for_function("() => document.querySelector('#gfCommandBadge').textContent==='#77' && !document.querySelector('#gfCommandNext').disabled",timeout=15000)
                        follow_cursor(observed)
                        check('Blockiert' in follow_root.inner_text() and 'Leistungsfluss in Sollrichtung beobachtet' not in follow_root.inner_text(),f'{width}: reverse navigation does not reuse stale closure')
                        # Select the separate legacy event through its own sample.
                        select(legacy)
                        page.locator('#gfFollowLinked').click()
                        page.wait_for_function("() => document.querySelector('#gfCommandBadge').textContent==='#80' && document.querySelector('#gfCommandPosition').textContent.includes('historische Zeitordnung')", timeout=15000)
                        check('Altdaten' in command_truth.inner_text() and command_truth.locator('.gf-kv').filter(has_text='Lokal ausgegeben').locator('b').inner_text()=='Nicht nachgewiesen',f'{width}: legacy does not inherit zero or issue proof')
                        check('Payload 1' not in command_truth.inner_text() and page.locator('#gfCommandPrevious').is_disabled() and page.locator('#gfCommandNext').is_disabled(),f'{width}: legacy has no bound receipts or cross-scope navigation')
                        check(page.evaluate('''ts=>{const ch=Chart.getChart(document.querySelector('#gfCommandChart'));return ch.scales.x.min<ts&&ch.scales.x.max>ts&&Number.isFinite(ch.scales.x.getPixelForValue(ts))&&ch.data.datasets.every(d=>d.data.length===1&&d.data[0].x===ts&&d.pointRadius>0)}''',legacy),f'{width}: single raw sample has finite visual domain and no synthetic points')
                        follow_cursor(legacy)
                        check('Keine Schutzbeobachtung' in follow_root.inner_text() and 'Cursor über' not in follow_root.inner_text(),f'{width}: single point cursor does not fabricate observation')
                        if width == 1280:
                            # Same shared inspector across all five investigations;
                            # use real views/queries, not a mocked protection payload.
                            check(page.locator('[data-gf-investigation]').count() == 5, 'five investigation views preserved')
                            for view in ('storage','control','free','care','grid'):
                                page.locator(f'[data-gf-investigation="{view}"]').click()
                                page.wait_for_function("() => document.querySelector('#gfBusyBadge').hidden && window.Chart?.getChart(document.querySelector('#gfPowerChart'))",timeout=30000)
                                check(page.locator('#gfInspectorContent').is_hidden(), f'{view}: previous inspector hidden on view change')
                                select(observed)
                                check('Blockiert' in root.inner_text(),f'{view}: same recorded protection observation')
                                select(absent)
                                check('Keine Schutzbeobachtung' in root.inner_text(),f'{view}: missing observation stays missing')
                            # Delay only the response to the next actual Inspector GET.
                            page.evaluate('''() => {const realFetch=window.fetch;window.__holdNextInspector=false;window.__heldInspectorReady=false;window.fetch=async (p,...args)=>{const hold=window.__holdNextInspector&&String(p).includes('/inspector?');if(hold)window.__holdNextInspector=false;const response=await realFetch(p,...args);if(hold){await new Promise(resolve=>{window.__releaseInspector=resolve;window.__heldInspectorReady=true;});}return response;};}''')
                            def hold_inspector(ts):
                                page.evaluate('() => {window.__heldInspectorReady=false;window.__holdNextInspector=true;}')
                                click_cursor(ts)
                                page.wait_for_function('() => window.__heldInspectorReady===true',timeout=15000)
                            def release_inspector():
                                page.evaluate('''async () => {window.__releaseInspector();await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)));}''')
                            hold_inspector(observed)
                            select(absent)
                            release_inspector()
                            check('Keine Schutzbeobachtung' in root.inner_text() and 'Blockiert' not in root.inner_text(), 'out-of-order old response cannot overwrite newer sample')
                            hold_inspector(observed)
                            page.locator('[data-gf-investigation="free"]').click()
                            page.wait_for_function("() => document.querySelector('#gfBusyBadge').hidden",timeout=30000)
                            release_inspector()
                            check(page.locator('#gfInspectorContent').is_hidden(), 'pending old response cannot reopen inspector in new view')
                        ctx.close()
                finally: browser.close()
            check(not errors, f'no JavaScript exceptions: {errors}')
            check(before==[sha(db),sha(journal)],'read-only DB hashes unchanged')
        finally: client.close()
    return {'status':'PASS','checks':checks,'requests':len(requests),'js_errors':errors,'browser':'Chromium, pinned Chart.js, real production HTML/CSS/JS and ASGI GET routes, isolated DB; not native iOS or native HTTP origin','production':'NOT_TOUCHED','field':'NOT_EVALUABLE','release':'RELEASE_HOLD'}


if __name__ == '__main__':
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--output',type=Path,required=True);args=ap.parse_args()
    report=run();args.output.write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n');print(f"PASS: {len(report['checks'])} checks")
