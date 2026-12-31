# SPDX-License-Identifier: AGPL-3.0-or-later
"""T01/T02: real dispatch/HTTP observer, independent payload and report oracle."""
import json
from copy import deepcopy

import pytest
from measurement_v4 import build_v4_row
from tests.test_p0_issued_http_observation import issued, matching, report_at
from tests.test_p0_staged_preparation_dispatch import live, calls, command, zero_report
from tests.test_p0_neutral_observation_span import clock
from tests.test_v18_3_wp2_integrated_command_transport import forbid_real_http


@pytest.mark.parametrize('sign', [1, -1])
def test_preparation_readback_bound_to_actual_zero_not_future_target(sign):
    c,s,cfg,b,r=live(-sign*1200,-sign*1187)
    command(c,sign*1300,101)
    assert calls(b)==[('input_limit','0'),('output_limit','0')]
    rec=s.command_last_dispatch_record
    o=s.command_issued_http_observation
    assert o['attempted_target_w']==sign*1300
    assert o['issued_target_w']==0 and o['readback']=='PENDING'
    old_mode='Output mode' if sign>0 else 'Input mode'
    zero_report(c,cfg,r,103,2,old_mode,started=100.5)
    assert s.command_issued_http_observation['readback']=='PENDING'
    zero_report(c,cfg,r,104,3,old_mode,started=103.5)
    o=s.command_issued_http_observation
    assert o['dispatch_sequence_id']==rec.dispatch_sequence_id and o['event_id']==rec.event_id
    assert o['readback']==o['physical_tracking']=='OBSERVED_MATCH'
    assert o['observed_signed_w']==0 and o['readback_ac_mode']==old_mode
    assert o['readback_scope']=='NEUTRALIZATION_LIMITS_ONLY'
    assert o['device_ack'] is False and c._preparation_pending
    assert calls(b)==[('input_limit','0'),('output_limit','0')]


@pytest.mark.parametrize('sign', [1, -1])
def test_observation_survives_following_dispatch_before_measurement(sign):
    c,s,cfg,b,r=issued(sign*650)
    with clock(102):s.record_graph_point(300)
    matching(r,sign*650,sign*648)
    report_at(c,cfg,r,104,2,started=103)
    prior=s.command_last_accepted_dispatch
    command(c,sign*900,105)
    later=s.command_last_dispatch_record
    with clock(106):s.record_graph_point(300)
    raw=s.graph_history[-1]
    row=build_v4_row(cfg,raw)
    envelope=json.loads(row['command_issued_observations_json'])
    assert envelope['status']=='COMPLETE'
    obs=[x for x in envelope['records'] if x['physical_tracking']=='OBSERVED_MATCH']
    assert len(obs)==1
    o=obs[0]
    assert o['dispatch_sequence_id']==prior.dispatch_sequence_id and o['event_id']==prior.event_id
    assert o['issued_target_w']==sign*650 and o['observed_signed_w']==sign*648
    assert o['readback_input_limit_w']==max(0,sign*650)
    assert o['readback_output_limit_w']==max(0,-sign*650)
    assert o['report_started_monotonic']>o['dispatch_finished_monotonic_ns']/1e9
    assert envelope['records'][-1]['dispatch_sequence_id']==later.dispatch_sequence_id
    assert envelope['records'][-1]['readback']=='PENDING'
    assert row['command_effective_w']==''  # historical observation is not live effect
    with clock(107):s.record_graph_point(300)
    assert json.loads(build_v4_row(cfg,s.graph_history[-1])['command_issued_observations_json'])=={'status':'COMPLETE','records':[]}
    bad=deepcopy(raw)
    bad['command_issued_observations'][0]['device_ack']=True
    assert json.loads(build_v4_row(cfg,bad)['command_issued_observations_json'])=={'status':'INVALID_EVIDENCE','records':[]}
