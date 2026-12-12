# SPDX-License-Identifier: AGPL-3.0-or-later
"""Exercise the real Settings UI adapter, not a second implementation."""
from pathlib import Path
import shutil
import subprocess
import pytest

ROOT = Path(__file__).resolve().parents[1]

@pytest.mark.skipif(shutil.which('node') is None, reason='isolated JS runtime unavailable')
def test_telemetry_strategy_draft_mapping_and_guards():
    script = r'''
const fs=require('fs'),vm=require('vm'),assert=require('assert/strict');
const src=fs.readFileSync('static/settings_v2.js','utf8');
const block=src.slice(src.indexOf('  const TELEMETRY_USE ='),src.indexOf('  function settingHtml(s)'));
const use='ZENDURE_LOCAL_API_USE_FOR_TELEMETRY', fallback='ZENDURE_LOCAL_API_TELEMETRY_FALLBACK_ONLY';
const specs={[use]:{key:use,configured:false,effective:false,editable:true,value_type:'bool'},[fallback]:{key:fallback,configured:false,effective:false,editable:true,value_type:'bool'}};
const app={draft:new Map(),preview:{old:true}};
const c={app,settingByKey:k=>specs[k],applicabilityVisible:s=>s.applicable!==false,same:(a,b)=>a===b,clearValidationIssuesForKeys:()=>{},validateSingleSetting:()=>[],addValidationIssue:()=>{},scheduleRenderAfterInput:()=>{},requestAnimationFrame:()=>{}};
vm.createContext(c);vm.runInContext(block+'\nthis.api={telemetryMode,setTelemetryStrategy};',c);
const {telemetryMode,setTelemetryStrategy}=c.api;
assert.equal(telemetryMode(false,true),'mqtt');assert.equal(telemetryMode(false,false),'mqtt');
assert.equal(telemetryMode(true,true),'fallback');assert.equal(telemetryMode(true,false),'http');assert.equal(telemetryMode(true,null),'');
setTelemetryStrategy('http');assert.deepEqual([...app.draft],[[use,true]]);assert.equal(app.preview,null);
setTelemetryStrategy('fallback');assert.deepEqual([...app.draft],[[use,true],[fallback,true]]);
setTelemetryStrategy('mqtt');assert.deepEqual([...app.draft],[[fallback,true]]); // preserves explicitly changed inactive preference
setTelemetryStrategy('http');assert.deepEqual([...app.draft],[[use,true]]);
setTelemetryStrategy('mqtt');assert.deepEqual([...app.draft],[]); // no silent reset
specs[fallback].editable=false;setTelemetryStrategy('fallback');assert.equal(app.draft.size,0);
specs[fallback].editable=true;specs[fallback].available=false;setTelemetryStrategy('http');assert.equal(app.draft.size,0);
specs[fallback].available=true;specs[fallback].applicable=false;setTelemetryStrategy('http');assert.equal(app.draft.size,0);
specs[fallback].applicable=true;setTelemetryStrategy('http-write');assert.equal(app.draft.size,0);
assert.equal(specs[use].configured,false);assert.equal(specs[fallback].configured,false);
'''
    result = subprocess.run(['node', '-e', script], cwd=ROOT, capture_output=True, text=True, timeout=10)
    assert result.returncode == 0, result.stdout + result.stderr
