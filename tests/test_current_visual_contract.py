"""Actual pure JS placement logic in an isolated Node fixture; not native browser evidence."""
from pathlib import Path
import subprocess
ROOT=Path(__file__).resolve().parents[1]

def test_cursor_geometry():
    source=(ROOT/'static/graph_v14_1.js').read_text()
    body=source[source.index('  function placeChartCard('):source.index('  function primaryLimitRows(')]
    script="""const assert=require('node:assert/strict');
const state={hoverYRatio:null},CURSOR_CARD_GAP_PX=28,clamp=(x,a,b)=>Math.max(a,Math.min(b,x));
let mobile=false;const matchMedia=()=>({matches:mobile});const inline={hidden:true,innerHTML:''};const q=()=>inline;
"""+body+"""
const card={id:'gfPowerCursorCard',innerHTML:'payload',getBoundingClientRect:()=>({width:240,height:80}),style:{},dataset:{}};
const chart={width:800,height:300,chartArea:{top:20,bottom:280},scales:{x:{getPixelForValue:x=>x}}};
placeChartCard(card,chart,100);assert.equal(card.dataset.gfSide,'right');assert.equal(card.style.left,'128px');assert.equal(card.hidden,false);
placeChartCard(card,chart,700);assert.equal(card.dataset.gfSide,'left');assert.equal(card.style.left,'432px');assert.equal(inline.hidden,true);
state.hoverYRatio=0;placeChartCard(card,chart,100);assert.equal(card.style.top,'8px');state.hoverYRatio=1;placeChartCard(card,chart,100);assert.equal(card.style.top,'212px');
chart.width=320;placeChartCard(card,chart,160);assert.equal(card.hidden,true);assert.equal(inline.hidden,false);assert.equal(inline.innerHTML,'payload');
chart.width=800;mobile=true;placeChartCard(card,chart,100);assert.equal(card.hidden,true);assert.equal(inline.hidden,false);
mobile=false;placeChartCard(card,chart,100);assert.equal(inline.hidden,true);assert.equal(inline.innerHTML,'');assert.equal(card.hidden,false);
"""
    p=subprocess.run(['node','-e',script],capture_output=True,text=True,timeout=15)
    assert p.returncode==0,p.stderr
