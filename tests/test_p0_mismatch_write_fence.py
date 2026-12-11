# SPDX-License-Identifier: AGPL-3.0-or-later
"""D09: locally accepted commands may remain unresolved after a mismatch."""
import json
import pytest
from command_lifecycle import CommandPublishReceipt, UnresolvedCommandWrites
from tests.test_p0_issued_http_observation import issued, matching, report_at
from tests.test_p0_neutral_observation_span import clock, samples, evaluate
from tests.test_p0_unresolved_history import configured, rows
from tests.test_v18_3_wp2_integrated_command_transport import accepted_calls, forbid_real_http


def mismatch(c, target):
    with clock(102):
        c._mark_mismatch(target=target, actual_text='0 W', elapsed_s=90, tolerance_w=80)


@pytest.mark.parametrize('target', [650, -650])
@pytest.mark.parametrize('neutral', [False, True])
def test_actual_mismatch_transition_preserves_receipt_and_blocks_recovery(target, neutral):
    c,s,cfg,b,r=issued(target)
    event_id=s.command_last_accepted_dispatch.event_id
    original=s.command_last_accepted_dispatch.receipts[-1]
    mismatch(c,target)
    with clock(103):
        if neutral:
            c._publish_neutralization('STOP',force=True)
        else:
            assert c._publish_signed_target(-target,reason='REVERSE') == 0
    pending=s.command_unresolved_write
    assert pending is not None and pending.first is original
    assert pending.first.status=='LOCAL_ACCEPTED' and pending.first.rc==0
    assert pending.first_cause=='ACTIVE_MISMATCH_TRANSITION'
    assert pending.mismatch_event_id==event_id
    assert s.command_effect_category=='COMMAND_WRITE_UNRESOLVED'
    assert c._late_effect_guard_active
    b.client.publish.reset_mock()
    matching(r,0,0)
    report_at(c,cfg,r,105,2,started=104)
    evaluate(c,cfg,105)
    report_at(c,cfg,r,113,3,started=112)
    evaluate(c,cfg,113)
    with clock(114):
        assert c._publish_signed_target(-target,reason='NEW') == 0
        assert c._force_resend_signed_target(target,'OLD') is False
    assert s.command_unresolved_write is pending and c._late_effect_guard_active
    assert not s.command_effect_confirmed
    assert all(v=='0' for _,v,_ in accepted_calls(b))


def test_binding_survives_device_reconfiguration():
    c,s,cfg,b,r=issued(650)
    old_binding=c._unresolved_write_binding(cfg)
    mismatch(c,650)
    cfg['DEVICE_ID']='OTHER'
    b.client.publish.reset_mock()
    with clock(103): c._publish_neutralization('STOP',force=True)
    assert s.command_unresolved_write.binding==old_binding
    assert not accepted_calls(b)


def test_mismatch_without_direction_change_does_not_create_fence():
    c,s,cfg,b,r=issued(650)
    mismatch(c,650)
    with clock(103): c._publish_signed_target(700,reason='SAME_DIRECTION')
    assert not s.has_unresolved_write and not c._late_effect_guard_active


def test_persisted_mismatch_cannot_resume_after_restart(tmp_path):
    c,s,cfg,b=configured(tmp_path)
    with clock(101): c._publish_signed_target(650,reason='TEST')
    assert s.command_last_accepted_dispatch.active_limit_accepted
    mismatch(c,650)
    with clock(103): c._publish_neutralization('STOP',force=True)
    data=json.loads(rows(cfg)[0][2])
    assert data['first']['status']=='LOCAL_ACCEPTED' and data['first_cause']=='ACTIVE_MISMATCH_TRANSITION'
    assert s.command_unresolved_persistence=='PERSISTED'
    c2,s2,cfg2,b2=configured(tmp_path)
    assert s2.has_unresolved_write and s2.command_unresolved_write is None
    assert s2.command_unresolved_write_history['historical_only']
    samples(b2,105);samples(b2,113)
    with clock(114): assert c2._publish_signed_target(-650,reason='NEW')==0
    assert all(v=='0' for _,v,_ in accepted_calls(b2))


def test_new_unknown_outcome_preserves_original_cause():
    original=CommandPublishReceipt('input_limit',350,'LOCAL_ACCEPTED',True,0,1,2,1,1)
    pending=UnresolvedCommandWrites.after_mismatch_transition(None,original,('A',),17)
    newer=CommandPublishReceipt('output_limit',0,'OUTCOME_UNKNOWN',True,None,3,4,1,1)
    p=UnresolvedCommandWrites.observe(pending,newer,('A',))
    assert p.first is original and p.latest is newer and p.count==2 and p.mismatch_event_id==17
    assert p.first_cause=='ACTIVE_MISMATCH_TRANSITION' and p.latest_cause=='LOCAL_OUTCOME_UNKNOWN'
    assert UnresolvedCommandWrites.after_mismatch_transition(None,newer,('A',)) is None
