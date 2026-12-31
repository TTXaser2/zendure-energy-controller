# SPDX-License-Identifier: AGPL-3.0-or-later
"""T01–T03: real dispatch snapshots and historical exports must not infer effect."""
import csv
import io
import json
from copy import deepcopy
from types import SimpleNamespace

import pytest
from measurement_v4 import MeasurementV4Logger
from status_page_v2 import render_status_page_v2
from tests.test_measurement_v4_writer import base_config
from tests.test_p0_staged_preparation_dispatch import live, command, calls, zero_report
from tests.test_p0_neutral_observation_span import clock
from tests.test_v18_3_wp2_integrated_command_transport import forbid_real_http
from tests.test_v12_11_2_rc19_status_diagnostics_stabilization import payload
from tests.test_v18_3_wp2_mixed_measurement_export import write_csv, export
from tools import zec_battery_care_7d_readonly as extract


@pytest.mark.parametrize('sign',[1,-1])
def test_status_actual_neutralization_separate_from_desired_and_historical_observation(sign):
    c,s,cfg,b,r=live(-sign*1200,-sign*1187)
    command(c,sign*1300,101)
    assert calls(b)==[('input_limit','0'),('output_limit','0')]
    zero_report(c,cfg,r,104,2,'Output mode' if sign>0 else 'Input mode',started=103)
    with clock(105): snap=s.snapshot()
    p=payload(cfg,snap); truth=p['diag']['command_truth']
    assert truth['desired_target_w']==sign*1300
    assert truth['attempted_target_w']==sign*1300
    assert truth['issued_target_w']==0
    assert [(r['field'],r['value'],r['status']) for r in truth['receipts']]==[('input_limit',0,'LOCAL_ACCEPTED'),('output_limit',0,'LOCAL_ACCEPTED')]
    assert truth['observation']['issued_target_w']==truth['observation']['observed_signed_w']==0
    assert truth['observation']['historical_observation'] is True
    assert truth['device_ack'] is False
    html=render_status_page_v2(cfg,p,analysis_available=True,analysis_port=8090)
    assert 'data-zec="diag.command_truth_dispatch_text"' in html and 'data-zec="diag.command_truth_observation_text"' in html
    assert '0 W' in p['diag']['command_truth_dispatch_text']
    # Old observation must never be attached to a different operation.
    wrong=deepcopy(snap);wrong['command_issued_http_observation']['dispatch_sequence_id']+=1
    bad=payload(cfg,wrong)['diag']['command_truth'];assert bad['observation'] is None


@pytest.mark.parametrize('sign',[1,-1])
def test_status_partial_and_legacy_no_fabricated_signed_power(sign):
    c,s,cfg,b,r=live(-sign*1200,-sign*1187)
    b.client.publish.side_effect=[SimpleNamespace(rc=4),SimpleNamespace(rc=0)]
    command(c,sign*1300,101)
    with clock(102): snap=s.snapshot()
    p=payload(cfg,snap)['diag'];truth=p['command_truth']
    assert truth['issued_target_w'] is None and truth['observation'] is None
    assert any(r['status']=='OUTCOME_UNKNOWN' for r in truth['receipts'])
    legacy=deepcopy(snap);legacy.pop('command_last_dispatch_record',None);legacy.pop('command_dispatch_session_id',None)
    legacy['command_effect_confirmed']=True
    result=payload(cfg,legacy)['diag']['command_truth']
    assert result['issued_target_w'] is None and result['receipts']==[] and result['observation'] is None


def test_export_retains_legacy_raw_scalars_but_labels_unbound_and_current_receipts(tmp_path):
    c,s,cfg,b,r=live(-1200,-1187)
    command(c,1300,101)
    zero_report(c,cfg,r,104,2,'Output mode',started=103)
    with clock(105):s.record_graph_point(300)
    cfg.update(base_config(str(tmp_path),'standard'))
    logger=MeasurementV4Logger()
    try:logger.log(cfg,s.graph_history[-1])
    finally:logger.close()
    new,=tmp_path.glob('*.csv')
    with new.open(newline='') as fh: current=next(csv.DictReader(fh,delimiter=';'))
    old=tmp_path/'legacy.csv'
    fields=['schema_version','measurement_epoch_ms','zendure_soc_percent','command_sent_w','command_effective_w']
    write_csv(old,fields,[dict(schema_version=4,measurement_epoch_ms=int(current['measurement_epoch_ms'])-1000,zendure_soc_percent=10,command_sent_w=1300,command_effective_w=1300)])
    before=[p.read_bytes() for p in (old,new)]
    response=export(tmp_path,[old,new]);assert response.status_code==200
    reader=csv.DictReader(io.StringIO(response.text),delimiter=';');legacy,fresh=list(reader)
    assert legacy['command_export_evidence_status']=='LEGACY_UNBOUND'
    assert legacy['command_sent_w']==legacy['command_effective_w']=='1300'
    assert fresh['command_export_evidence_status']=='RECORDED_UNVALIDATED'
    assert fresh['command_sent_w']=='0.0' and fresh['command_effective_w']==''
    for key in ('command_dispatch_records_json','command_issued_observations_json'):
        assert fresh[key]==current[key] and json.loads(fresh[key])
    dest=tmp_path/'analysis.csv';extract.export_v4([old,new],dest,0,int(current['measurement_epoch_ms'])+1000,[])
    with dest.open(newline='') as fh: analysis=list(csv.DictReader(fh))
    for expected,actual in zip((legacy,fresh),analysis):
        for field in ('command_sent_w','command_effective_w','command_export_evidence_status','command_dispatch_records_json','command_issued_observations_json'):
            assert actual[field]==expected[field]
    assert [p.read_bytes() for p in (old,new)]==before
    only_old=export(tmp_path,[old]);assert only_old.status_code==200
    assert next(csv.DictReader(io.StringIO(only_old.text),delimiter=';'))['command_export_evidence_status']=='LEGACY_UNBOUND'


@pytest.mark.parametrize('row,fields,expected', [
    ({}, ['measurement_epoch_ms'], 'NOT_INSTRUMENTED'),
    ({'command_sent_w':'0'}, ['command_sent_w'], 'LEGACY_UNBOUND'),
    ({'command_dispatch_truth':'LOCAL_POWER_ACCEPTED'}, ['command_dispatch_truth'], 'INCOMPLETE_INSTRUMENTED_SCHEMA'),
    ({}, ['command_dispatch_session_id','command_dispatch_truth','command_dispatch_records_json'], 'MISSING_EVIDENCE'),
    ({'command_dispatch_session_id':'abc','command_dispatch_truth':'INVALID_EVIDENCE'},
     ['command_dispatch_session_id','command_dispatch_truth','command_dispatch_records_json'], 'RECORDED_UNVALIDATED'),
])
def test_raw_export_presence_classifier_parity(row,fields,expected):
    from measurement_v4_contract import command_export_evidence_status
    assert command_export_evidence_status(row,fields)==expected
    assert extract.command_export_evidence_status(row,fields)==expected


@pytest.mark.parametrize('key',['connection_generation','headunit_generation','dispatch_finished_monotonic_ns','issued_target_w'])
def test_status_does_not_bind_different_observation_identity(key):
    c,s,cfg,b,r=live(-1200,-1187)
    command(c,1300,101)
    zero_report(c,cfg,r,104,2,'Output mode',started=103)
    with clock(105): snap=s.snapshot()
    snap['command_issued_http_observation'][key]+=1
    truth=payload(cfg,snap)['diag']['command_truth']
    assert truth['issued_target_w']==0 and truth['observation'] is None
