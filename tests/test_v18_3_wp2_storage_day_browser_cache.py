# SPDX-License-Identifier: AGPL-3.0-or-later
"""C33: execute the actual browser-cache code without network or a browser."""
from pathlib import Path
import shutil
import subprocess
from unittest.mock import patch

import pytest
import web_ui
from tests.test_v18_3_wp2_storage_day_cache_live import day_cache, snapshot

ROOT = Path(__file__).resolve().parents[1]


def test_historical_care_projection_never_consumes_ephemeral_live_point(day_cache):
    cfg, query = day_cache
    with patch('battery_care_graph_history.care_day_lines', return_value=[]) as care:
        a=web_ui.build_storage_soc_day_payload(cfg,snapshot(45,1))
        b=web_ui.build_storage_soc_day_payload(cfg,snapshot(46,1))
    assert query.call_count == 1
    assert a['points'][-1]['live'] and b['points'][-1]['live']
    assert care.call_count == 2
    for args in care.call_args_list:
        assert args.args[2] == [{'minute':0,'time':'00:00','zendure_soc':20,'zendure_soc_valid':True}]


@pytest.mark.skipif(shutil.which('node') is None, reason='isolated JavaScript runtime unavailable')
def test_browser_cache_replays_only_history_and_preserves_fresh_response():
    script=r'''
const fs=require('fs'),vm=require('vm'),assert=require('assert/strict');
const src=fs.readFileSync('static/status_v2.js','utf8');
const block=src.slice(src.indexOf('  let selectedDate=new Date();'),src.indexOf("  $('#dayPrev').addEventListener"));
const store=new Map(),seen=[],status={textContent:''};
const context={sessionStorage:{getItem:k=>store.get(k)||null,setItem:(k,v)=>store.set(k,v),removeItem:k=>store.delete(k)},
  document:{visibilityState:'visible'},AbortController,setTimeout:()=>0,clearTimeout:()=>{},
  $:s=>s==='#storageSocStatus'?status:s==='#storageSocLoading'?null:{},apiUrl:s=>s,
  socChart:{payload:null,setData(p){this.payload=p;seen.push(JSON.parse(JSON.stringify(p)));},clear(){this.payload=null;}},
  fetch:async()=>{throw Error('synthetic failure');}};
vm.createContext(context);vm.runInContext(block+'\nthis.api={readSocDayCache,writeSocDayCache,socDayCacheKey,dateString,refreshSocDay};',context);
const api=context.api,date=api.dateString(new Date());
const historical={minute:30,time:'00:30',zendure_soc:40,zendure_soc_valid:true};
const live={minute:31,time:'00:31',zendure_soc:41,zendure_soc_valid:true,live:true};
const response={date,is_today:true,points:[historical,live],last_point_at:'00:31'};
(async()=>{
  api.writeSocDayCache(response);
  const persisted=JSON.parse(store.get(api.socDayCacheKey(date)));
  assert.deepEqual(persisted.points,[historical]);assert.equal(persisted.last_point_at,'00:30');
  assert.equal(response.points.length,2);assert.equal(response.last_point_at,'00:31');
  // A contaminated same-contract entry is also sanitized on read.
  store.set(api.socDayCacheKey(date),JSON.stringify(response));
  assert.deepEqual(JSON.parse(JSON.stringify(api.readSocDayCache(date).points)),[historical]);
  await api.refreshSocDay(); // failure may replay only history
  assert(seen.length>=2);assert(seen.every(p=>p.points.every(x=>!x.live)));
  assert.equal(context.socChart.payload.last_point_at,'00:30');
  // A successful fresh response can display the current point, but never store it.
  context.fetch=async()=>({ok:true,json:async()=>response});
  await api.refreshSocDay();assert.equal(context.socChart.payload.points.at(-1).live,true);
  assert.deepEqual(JSON.parse(store.get(api.socDayCacheKey(date))).points,[historical]);
  // Empty history cannot retain the former live timestamp.
  api.writeSocDayCache({...response,points:[live]});assert.equal(api.readSocDayCache(date).last_point_at,'');
  // A former partial today payload is not a historical cache hit.
  const yesterday=new Date();yesterday.setDate(yesterday.getDate()-1);const old=api.dateString(yesterday);
  store.set(api.socDayCacheKey(old),JSON.stringify({...response,date:old}));assert.equal(api.readSocDayCache(old),null);
})().catch(e=>{console.error(e);process.exitCode=1;});
'''
    result=subprocess.run(['node','-e',script],cwd=ROOT,capture_output=True,text=True,timeout=10)
    assert result.returncode==0,result.stdout+result.stderr
