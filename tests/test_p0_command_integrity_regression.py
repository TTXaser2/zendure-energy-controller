# SPDX-License-Identifier: AGPL-3.0-or-later
"""Independent safety/product oracle: actual run_once, MQTT payload and V4.

External transport and source observations are synthetic; never claim field effect.
"""
import pytest
from measurement_v4 import build_v4_row
from tests.test_p0_staged_preparation_dispatch import live, calls
from tests.test_p0_issued_http_observation import matching, report_at
from tests.test_p0_neutral_observation_span import clock
from tests.test_v18_3_wp2_integrated_command_transport import send, forbid_real_http


def configure(cfg, sign, goal):
    cfg.update(MANUAL_MODE='FIXED_CHARGE' if sign > 0 else 'FIXED_DISCHARGE',
               MANUAL_FIXED_CHARGE_POWER_W=goal, MANUAL_FIXED_DISCHARGE_POWER_W=goal,
               MAX_CHARGE_POWER_W=2400, MAX_DISCHARGE_POWER_W=2400,
               BATTERY_CARE_ENABLED=False, NIGHT_DISCHARGE_ENABLED=False,
               SECOND_BATTERY_INTEGRATION_ENABLED=False, MIN_COMMAND_CHANGE_W=1)


def cycle(c, s, cfg, t):
    with clock(t):
        c.run_once(cfg)
        c.finish_cycle(cfg, 1000+t)
        return build_v4_row(cfg, s.graph_history[-1])


@pytest.mark.parametrize('sign,limit,goal', [(1,2400,2394),(-1,1200,1194)])
def test_same_direction_dynamic_conflict_does_not_destroy_permissible_flow(sign,limit,goal):
    c,s,cfg,b,r=live(sign*limit,sign*(limit-13))
    configure(cfg, sign, goal)
    with clock(101):
        send(b,'input_limit_state' if sign>0 else 'output_limit_state',100)
        snapshot=c._command_state_snapshot(cfg)
        assert not snapshot['complete']
    first=cycle(c,s,cfg,101)
    first_calls=list(calls(b))
    matching(r,sign*limit,sign*(limit-13))
    report_at(c,cfg,r,135,2,started=134)
    second=cycle(c,s,cfg,136)
    assert float(first['target_final_w']) == sign*goal
    assert float(second['target_final_w']) == sign*goal
    # Independent invariant: no neutral or mode change while permitted
    # same-direction power is present, even while the active limit is uncertain.
    active='input_limit' if sign>0 else 'output_limit'
    assert all(k==active and int(v)>0 for k,v in first_calls), first_calls
    assert all(k==active and int(v)>0 for k,v in calls(b)), calls(b)
    assert not c._preparation_pending


@pytest.mark.parametrize('sign', [1,-1])
def test_real_reversal_preparation_cannot_be_reported_as_active_send(sign):
    c,s,cfg,b,r=live(-sign*1200,-sign*1187)
    configure(cfg,sign,1194)
    row=cycle(c,s,cfg,101)
    assert float(row['target_final_w'])==sign*1194
    assert calls(b)==[('input_limit','0'),('output_limit','0')]
    assert not s.command_last_dispatch_record.active_limit_accepted
    assert row['command_sent_w'] in (0,0.0,'0','0.0'), row
    assert row['command_effective_w'] not in (sign*1194,str(sign*1194)), row


@pytest.mark.parametrize('sign', [1,-1])
def test_active_operation_reports_actual_local_payload_not_physical_effect(sign):
    c,s,cfg,b,r=live(sign*1200,sign*1187)
    configure(cfg,sign,1300)
    row=cycle(c,s,cfg,101)
    active='input_limit' if sign>0 else 'output_limit'
    assert calls(b)==[(active,'1300')]
    assert row['command_sent_w']==sign*1300
    assert row['command_effective_w']==''  # no post-dispatch observation yet
    raw=s.graph_history[-1]
    assert raw['command_dispatch_truth']=='LOCAL_POWER_ACCEPTED'
    rec,=raw['command_dispatch_records']
    assert rec['event_id']==raw['command_publish_event_id']
    receipt,=rec['receipts']
    assert receipt['field']==active and receipt['value']==1300
    assert receipt['status']=='LOCAL_ACCEPTED' and receipt['attempted'] is True
    assert rec['signed_issued_w']==sign*1300
    with clock(102):s.record_graph_point(300)
    second=build_v4_row(cfg,s.graph_history[-1],previous_effective_command_w=sign*1300)
    assert second['command_sent_w']==second['command_effective_w']==''
    assert s.graph_history[-1]['command_dispatch_records']==[]


def test_partial_neutralization_cannot_be_issued_zero_or_effective():
    from types import SimpleNamespace
    c,s,cfg,b,r=live(-1200,-1187)
    configure(cfg,1,1194)
    b.client.publish.side_effect=[SimpleNamespace(rc=4),SimpleNamespace(rc=0)]
    row=cycle(c,s,cfg,101)
    assert calls(b)==[('input_limit','0'),('output_limit','0')]
    assert row['command_sent_w']==row['command_effective_w']==''
    raw=s.graph_history[-1]
    assert raw['command_dispatch_truth']=='LOCAL_FAILURE_OR_UNKNOWN'
    rec,=raw['command_dispatch_records']
    assert rec['signed_issued_w'] is None
    assert [(r['field'],r['value'],r['status']) for r in rec['receipts']]==[
        ('input_limit',0,'OUTCOME_UNKNOWN'),('output_limit',0,'LOCAL_ACCEPTED')]


def test_two_actual_dispatches_are_not_collapsed_to_latest_desired():
    from tests.test_p0_staged_preparation_dispatch import command
    c,s,cfg,b,r=live(500,500)
    command(c,650,101);command(c,800,102)
    assert calls(b)==[('input_limit','650'),('input_limit','800')]
    with clock(103):s.record_graph_point(300)
    raw=s.graph_history[-1]
    assert raw['command_dispatch_truth']=='MULTIPLE_OPERATIONS'
    assert [r['signed_issued_w'] for r in raw['command_dispatch_records']]==[650,800]
    row=build_v4_row(cfg,raw)
    assert row['command_sent_w']==row['command_effective_w']==''
