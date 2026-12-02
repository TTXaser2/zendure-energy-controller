# SPDX-License-Identifier: AGPL-3.0-or-later
"""Execute the actual canvas consumer in Node with an isolated drawing spy.

No browser/layout/interaction acceptance is inferred from these tests.
"""
from pathlib import Path
import shutil
import subprocess

import pytest

ROOT=Path(__file__).resolve().parents[1]


@pytest.mark.skipif(shutil.which('node') is None, reason='isolated JavaScript runtime unavailable')
def test_quality_breaks_confirmed_soc_segments_and_preserves_raw_markers():
    script=r'''
const fs=require('fs'),vm=require('vm'),assert=require('assert/strict');
const src=fs.readFileSync('static/status_v2.js','utf8');
const block=src.slice(src.indexOf('  class SocDayChart extends CanvasChart'),src.indexOf('  const miniChart = new MiniGridChart'));
const numbers=src.slice(src.indexOf('  function number(value)'),src.indexOf('  function uiDirection(value)'));
const context={CanvasChart:class {},fmtSoc:v=>v==null?'—':`${v} %`};
vm.createContext(context);vm.runInContext(numbers+block+'\nthis.Chart=SocDayChart;',context);
const chart=Object.create(context.Chart.prototype);
const points=[{minute:0,zendure_soc:0,zendure_soc_valid:true},{minute:1,zendure_soc:10,zendure_soc_valid:false},{minute:2,zendure_soc:20},{minute:3,zendure_soc:30,zendure_soc_valid:true},{minute:4,zendure_soc:40,zendure_soc_valid:true}];
const drawn=[],markers=[];
chart.drawQuantizedSocLine=(ctx,raw)=>drawn.push(JSON.parse(JSON.stringify(chart.splitSocSegments(raw))));
chart.drawSocSampleMarker=(ctx,pt,series,x,y)=>markers.push([pt.minute,chart.socQuality(pt,series.key)]);
chart.drawSocSeries({},points,{key:'zendure_soc'},x=>x,y=>y,[]);
assert.deepEqual(drawn,[[[{minute:0,value:0}],[{minute:3,value:30},{minute:4,value:40}]]]);
assert.deepEqual(markers,[[1,'invalid'],[2,'unknown']]);
assert.equal(chart.socTooltipValue(points[1],'zendure_soc'),'10 % · ungültig');
assert.equal(chart.socTooltipValue(points[2],'zendure_soc'),'20 % · nicht bewertet');
assert.equal(chart.socTooltipValue(points[0],'zendure_soc'),'0 %');
assert.equal(chart.socQuality({zendure_soc_valid:true,zendure_unit_1_soc_valid:null},'zendure_unit_1_soc'),'unknown');
assert.equal(chart.socTooltipValue({primary_soc:70},'primary_soc'),'70 %');
// Numeric-looking flag strings are not explicit affirmative evidence.
assert.equal(chart.socQuality({zendure_soc_valid:'true'},'zendure_soc'),'unknown');
'''
    result=subprocess.run(['node','-e',script],cwd=ROOT,capture_output=True,text=True,timeout=10)
    assert result.returncode==0,result.stdout+result.stderr
