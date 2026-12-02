# SPDX-License-Identifier: AGPL-3.0-or-later
"""F07/D13: compact status cannot equate transport, freshness and effect."""
import time
import subprocess
import shutil
from pathlib import Path
from unittest.mock import patch

import pytest
from tests.test_v12_11_2_rc19_status_diagnostics_stabilization import payload
from tests.test_operation_priority import base_cfg
from state import ControllerState
from status_page_v2 import render_status_page_v2

ROOT = Path(__file__).resolve().parents[1]


def view(**updates):
    cfg = base_cfg(ZENDURE_LOCAL_API_ENABLED=False,
                   ZENDURE_LOCAL_API_USE_FOR_TELEMETRY=False, ZENDURE_LOCAL_IP='',
                   STATUS_PRIMARY_STORAGE_PRESENT=False)
    snap = ControllerState().snapshot()
    snap.update(grid_power_valid=True, raw_grid_power=0, current_mode='HOLD',
                last_cycle_completed_epoch=time.time(), last_cycle_total_ms=10,
                battery_soc=50, soc_valid=True, soc_fresh=True,
                last_soc_update_age_seconds=1, zendure_soc_source='MQTT',
                zendure_ac_source='MQTT', zendure_ac_live_admission_seen=True,
                actual_zendure_power_valid=True, actual_zendure_power_age_s=1,
                zendure_system_signed_power=0, mqtt_connected=True,
                zendure_mqtt_live_confirmed=True, zendure_mqtt_overall_status='ZENDURE_MQTT_OK',
                zendure_mqtt_recovery={'phase':'STABLE','stable':True,'diagnostic_only':True,
                    'continuous_s':90,'required_s':90,'critical_age_s':1,
                    'distinct_group_observations_min2':{'soc':2,'headunit_power':2}},
                mqtt_command_path_available=True, mqtt_command_path_fresh=True,
                mqtt_command_path_valid=True, zendure_command_state_complete=True,
                zendure_command_readback_evidence={'quality':'MQTT_COMPLETE','properties':{}},
                command_effect_state_category='COMMAND_IDLE')
    snap.update(updates)
    return cfg,payload(cfg,snap)


@pytest.mark.parametrize('status,expected',[('ZENDURE_MQTT_STALE','bad'),('ZENDURE_MQTT_PARTIAL_STALE','warn'),('ZENDURE_MQTT_RETAINED_ONLY','warn')])
def test_connected_broker_does_not_hide_device_fault(status,expected):
    cfg,p = view(zendure_mqtt_overall_status=status)
    d=p['diag']; summary=d['diagnostic_summary']
    assert d['broker_tone']=='ok' and summary['chain']['mqtt']==expected
    assert summary['tone']==expected and p['system']['kind']!='ok'
    assert p['system']['label']!='Safe-State'
    rendered=render_status_page_v2(cfg,p,analysis_available=True,analysis_port=8090)
    assert f'data-chain="mqtt" class="{expected}"' in rendered
    assert f'data-zec="diag.footer">{summary["text"]}' in rendered


@pytest.mark.parametrize('updates,axis',[({'zendure_soc_source':'UNKNOWN'},'Selektierter SOC'),
    ({'actual_zendure_power_valid':False},'Selektierte AC-Leistung'),
    ({'mqtt_command_path_fresh':False},'Commandtransport'),
    ({'mqtt_command_path_available':False},'Commandtransport'),
    ({'zendure_command_readback_evidence':{'quality':'CONFLICT','properties':{}}},'Command-Readback'),
    ({'command_effect_state_category':'UNRECOGNIZED'},'Kommandowirkung')])
def test_incomplete_independent_axis_never_green(updates,axis):
    _,p=view(**updates)
    assert p['diag']['diagnostic_summary']['tone']!='ok'
    assert any(r.startswith(axis+':') for r in p['diag']['diagnostic_summary']['reasons'])
    assert p['system']['label']!='System OK'
    assert p['system']['kind']!='bad'


def test_mqtt_only_healthy_optional_api_not_required():
    _,p=view(); d=p['diag']
    assert d['diagnostic_summary']['chain']['api']=='unknown'
    assert d['diagnostic_summary']['chain']['effect']=='unknown'  # idle does not prove physical effect
    assert d['diagnostic_summary']['tone']=='ok' and d['diagnostic_summary']['reasons']==[]
    assert p['system']['kind']=='ok'


def test_stopped_http_worker_does_not_lose_stop_status():
    from tests.test_v12_11_2_rc19_status_diagnostics_stabilization import Rc19LocalApiUiTests
    cfg,p=Rc19LocalApiUiTests()._api_payload(zendure_local_api_worker_state='STOPPED')
    d=p['diag']; assert d['api_tone']=='warn'
    assert 'gestoppt' in d['api'] and 'Snapshot aktuell' in d['api']
    assert d['diagnostic_summary']['chain']['api']=='warn'


@pytest.mark.skipif(shutil.which('node') is None,reason='isolated JavaScript runtime unavailable')
def test_actual_js_summary_render_and_legacy_missing_summary():
    script=r'''
const fs=require('fs'),vm=require('vm'),assert=require('assert/strict');
const src=fs.readFileSync('static/status_v2.js','utf8');
const start=src.indexOf('    const summary=p.diag?.diagnostic_summary||{};');assert(start>=0);
const block=src.slice(start,src.indexOf('    renderEvents(p.events);',start));
const els={},footer={};let label='',tone='';
const ctx={$:s=>s.includes('data-lower')?footer:(els[s]??={}),setDot:(el,t)=>{tone=t;},text:(p,v)=>{label=v;}};
vm.createContext(ctx);
vm.runInContext('this.render=function(p){'+block+'};',ctx);
ctx.render({diag:{broker_tone:'ok',mqtt_tone:'bad',diagnostic_summary:{chain:{rule:'ok',mqtt:'bad',api:'unknown',effect:'unknown'},tone:'bad',text:'Controller oder Schnittstelle gestört'}}});
assert.equal(els['[data-chain="mqtt"]'].className,'bad');assert.equal(tone,'bad');assert.match(label,/gestört/);
ctx.render({diag:{rule_tone:'ok',broker_tone:'ok',effect_tone:'ok'}});
assert.equal(tone,'unknown');assert.equal(els['[data-chain="mqtt"]'].className,'unknown');assert.match(label,/nicht vollständig belegt/);
'''
    r=subprocess.run(['node','-e',script],cwd=ROOT,capture_output=True,text=True,timeout=10)
    assert r.returncode==0,r.stdout+r.stderr
