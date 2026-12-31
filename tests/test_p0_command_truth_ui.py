# SPDX-License-Identifier: AGPL-3.0-or-later
"""Independent UI oracle: exercise the shipped JS, not a second formatter."""
from pathlib import Path
import subprocess
import shutil
import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.skipif(shutil.which('node') is None, reason='isolated JS runtime unavailable')
@pytest.mark.parametrize('case', ['neutral', 'negative', 'partial', 'legacy', 'unbound', 'anchor', 'truncated', 'mismatch', 'no_receipt', 'incomplete', 'negative-zero'])
def test_command_truth_display(case):
    script = r'''
const fs=require('fs'),vm=require('vm'),assert=require('assert/strict');
const src=fs.readFileSync('static/graph_v14_1.js','utf8');
const c={};vm.createContext(c);
const block=src.slice(src.indexOf('  function localIssuedPower('),src.indexOf('  function pipelineHtml('));
vm.runInContext(block+'\nthis.api={commandTruthRows};',c);
const event={event_id:77,publish_event_id:12,desired_target_w:1300,ts_ms:1700000000000};
const truth={status:'BOUND_LOCAL_ACCEPTED',dispatch_session_id:'session-a',dispatch_sequence_id:8,timestamp_kind:'PUBLISH_EPOCH',desired_target_w:1300,issued_target_w:0,device_ack:false,
 receipt:{event_id:12,dispatch_sequence_id:8,signed_issued_w:0,receipts:[{field:'input_limit',value:0,status:'LOCAL_ACCEPTED',attempted:true},{field:'output_limit',value:0,status:'LOCAL_ACCEPTED',attempted:true}]},
 observations:[{event_id:12,dispatch_sequence_id:8,issued_target_w:0,readback:'OBSERVED_MATCH',physical_tracking:'OBSERVED_MATCH',readback_scope:'NEUTRALIZATION_LIMITS_ONLY',observed_signed_w:0,readback_input_limit_w:0,readback_output_limit_w:0,historical_observation:true,device_ack:false}],observations_truncated:false};
const k=process.argv[1];
if(k==='negative'){truth.issued_target_w=-1300;truth.receipt.signed_issued_w=-1300;truth.receipt.receipts=[{field:'output_limit',value:1300,status:'LOCAL_ACCEPTED',attempted:true}];truth.observations=[];}
if(k==='partial'){truth.status='BOUND_LOCAL_PARTIAL';truth.issued_target_w=null;truth.receipt.signed_issued_w=null;truth.receipt.receipts[1].status='LOCAL_REJECTED';truth.observations=[];}
if(k==='legacy'){truth.status='LEGACY_UNBOUND';truth.receipt=null;truth.issued_target_w=1300;}
if(k==='unbound'){truth.status='UNBOUND';truth.receipt=null;truth.issued_target_w=1300;}
if(k==='anchor')truth.timestamp_kind='MEASUREMENT_ANCHOR';
if(k==='truncated')truth.observations_truncated=true;
if(k==='mismatch')truth.observations[0].dispatch_sequence_id=9;
if(k==='no_receipt')truth.receipt=null;
if(k==='incomplete')truth.receipt.receipts=[];
if(k==='negative-zero'){truth.issued_target_w=-0;truth.receipt.signed_issued_w=-0;}
const rows=Object.fromEntries(c.api.commandTruthRows(truth,event));
assert.match(rows['Gewünschtes Ziel'],/1\.300 W/);
assert.match(rows['Geräte-ACK'],/Nicht nachgewiesen/);
if(['neutral','anchor','truncated','mismatch','negative-zero'].includes(k))assert.equal(rows['Lokal ausgegeben'],'0 W');
if(k==='negative')assert.equal(rows['Lokal ausgegeben'],'-1.300 W');
if(['partial','legacy','unbound','no_receipt','incomplete'].includes(k))assert.match(rows['Lokal ausgegeben'],/Nicht nachgewiesen/);
if(k==='neutral'){assert.match(rows['Historische Istbeobachtung 1'],/0 W/);assert.match(rows['Readback 1'],/beide Limits/);assert.match(rows['Payload 1'],/0 W.*lokal angenommen/);}
if(k==='partial')assert.match(rows['Payload 2'],/lokal abgelehnt/);
if(k==='legacy')assert.match(rows['Dispatch-Evidenz'],/Altdaten/);
if(k==='anchor')assert.match(rows['Zeitbezug'],/Messzeitanker.*kein exakter/);
if(k==='truncated')assert.match(rows['Beobachtungsumfang'],/unvollständig/);
if(k==='mismatch')assert.ok(!('Historische Istbeobachtung 1' in rows));
'''
    r = subprocess.run(['node', '-e', script, case], cwd=ROOT, capture_output=True, text=True, timeout=10)
    assert r.returncode == 0, r.stdout + r.stderr
