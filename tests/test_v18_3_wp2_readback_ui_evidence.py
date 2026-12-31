# SPDX-License-Identifier: AGPL-3.0-or-later
"""Execute the actual graph consumer with synthetic historical snapshots."""
from pathlib import Path
import shutil
import subprocess
import pytest
ROOT=Path(__file__).resolve().parents[1]


@pytest.mark.skipif(shutil.which('node') is None, reason='isolated JS runtime unavailable')
@pytest.mark.parametrize('case', ['legacy','negative','positive','preexisting','same-ms','late','labels','legacy-issued-unknown','preparation-zero','anchor'])
def test_care_readback_evidence_contract(case):
    script=r'''
const fs=require('fs'),vm=require('vm'),assert=require('assert/strict');
const src=fs.readFileSync('static/graph_v14_1.js','utf8');
const helper=src.slice(src.indexOf('  function localIssuedPower('),src.indexOf('  function pipelineHtml('));
const block=helper+'\n'+src.slice(src.indexOf('  function careReadbackLabel('),src.indexOf('  async function loadCarePublishEvidence('));
const c={};vm.createContext(c);vm.runInContext(block+'\nthis.api={careReadbackLabel,carePhysicalObservation};',c);
const t=1700000000000;
const d={event:{ts_ms:t,desired_target_w:0,publish_event_id:7},command_truth:{status:'BOUND_LOCAL_ACCEPTED',dispatch_session_id:'a',dispatch_sequence_id:5,timestamp_kind:'PUBLISH_EPOCH',issued_target_w:0,receipt:{event_id:7,dispatch_sequence_id:5,signed_issued_w:0,receipts:[{field:'input_limit',value:0,status:'LOCAL_ACCEPTED',attempted:true},{field:'output_limit',value:0,status:'LOCAL_ACCEPTED',attempted:true}]} },window:{to_ms:t+60000},evidence_quality:'AVAILABLE',
  stages:{readback:{status:'MATCH_OBSERVED',matched_ms:t+500},recorded_readback:{status:'RECORDED_COMPLETE_MATCH',matched_ms:t+500,recorded_complete:true,recorded_match:true,evidence_kind:'PERSISTED_SNAPSHOT_FLAGS_ONLY',receipt_after_publish_confirmed:false,physical_effect_confirmed:false}},
  timeline:{timestamps_ms:[t-1000,t+1000,t+2000],quality_flags:[2,2,2],series:{zendure_actual_power_w:[-220,0,2]}}};
const testcase=process.argv[1],s=d.stages.recorded_readback;
if(testcase==='legacy-issued-unknown')delete d.command_truth;
if(testcase==='preparation-zero')d.event.desired_target_w=1300;
if(testcase==='anchor')d.command_truth.timestamp_kind='MEASUREMENT_ANCHOR';
if(testcase==='legacy')delete d.stages.recorded_readback;
if(testcase==='negative'){s.status='RECORDED_INCOMPLETE_OR_MISMATCH';s.recorded_complete=false;}
if(testcase==='preexisting'){s.status='PREEXISTING_COMPLETE_MATCH';s.matched_ms=t-500;}
if(testcase==='same-ms')s.matched_ms=t;
if(testcase==='late')s.matched_ms=t+3000;
if(testcase==='labels'){
 assert.match(c.api.careReadbackLabel('MATCH_OBSERVED'),/Numerische/);
 assert.match(c.api.careReadbackLabel('MATCH_OBSERVED'),/kein Empfangsnachweis/);
}else if(['positive','preparation-zero'].includes(testcase))assert.match(c.api.carePhysicalObservation(d),/Valide 0-W-Istleistung/);
else assert.match(c.api.carePhysicalObservation(d),/^NICHT AUSWERTBAR/);
'''
    r=subprocess.run(['node','-e',script,case],cwd=ROOT,capture_output=True,text=True,timeout=10)
    assert r.returncode==0,r.stdout+r.stderr
