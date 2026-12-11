# SPDX-License-Identifier: AGPL-3.0-or-later
"""D09: bounded active attempts following a qualified HTTP zero mismatch."""
import pytest
from controller_logic import HTTP_ZERO_RECOVERY_MAX_ATTEMPTS
from tests.test_p0_http_care_continuation import first_care
from tests.test_p0_http_unissued_startup_neutral import observe, cycle, calls
from tests.test_p0_http_zero_readback_recovery import start, qualify, sample
from tests.test_p0_staged_preparation_dispatch import command
from tests.test_p0_issued_http_observation import matching, report_at
from tests.test_p0_neutral_observation_span import clock
from tests.test_v18_3_wp2_integrated_command_transport import forbid_real_http


def test_persistent_care_zero_state_exhausts_actual_retries_without_new_writes():
    c,s,cfg,b,r=first_care();base=110;seq=4
    for attempt in range(HTTP_ZERO_RECOVERY_MAX_ATTEMPTS+1):
        for elapsed in (4,9,14,19):
            seq+=1
            observe(c,s,cfg,r,base+elapsed,seq)
            cycle(c,s,cfg,base+elapsed+1)
        base+=20
        assert c._http_zero_recovery_attempts['CHARGE'][0]==min(attempt+1,HTTP_ZERO_RECOVERY_MAX_ATTEMPTS)
        assert len(calls(b))==1+min(attempt+1,HTTP_ZERO_RECOVERY_MAX_ATTEMPTS)
    assert s.command_not_effective_active and not s.command_effect_confirmed
    assert s.command_resync_count==HTTP_ZERO_RECOVERY_MAX_ATTEMPTS
    assert s.command_resync_suppressed_reason=='HTTP_ZERO_RECOVERY_BUDGET_EXHAUSTED'
    assert 'Anlage vor Ort prüfen' in s.command_not_effective_reason
    assert c._queued_active_resync is None and not s.has_unresolved_write
    assert c._care_grid_shadow_decision.stage.value=='EMERGENCY_REQUESTED'
    # Subsequent true current effect (not inferred from retry exhaustion) can
    # resolve this direction's budget; it is not a device delivery ACK.
    matching(r,250,250);report_at(c,cfg,r,base+2,seq+1,started=base+1)
    cycle(c,s,cfg,base+3)
    assert s.command_effect_confirmed and 'CHARGE' not in c._http_zero_recovery_attempts


@pytest.mark.parametrize('sign',[1,-1])
def test_changed_wattage_and_normal_zero_state_dispatch_share_budget(sign):
    c,s,cfg,b,r=start(sign);qualify(c,s,cfg,r,sign)
    direction='CHARGE' if sign>0 else 'DISCHARGE'
    before=len(calls(b))
    # This is not a monitor resync; changed watts are not a fresh budget.
    command(c,sign*750,120)
    assert c._http_zero_recovery_attempts[direction]==(1,120.)
    command(c,sign*850,121)
    assert len(calls(b))==before+1
    for t,seq,target in [(136,6,850),(152,7,950)]:
        sample(c,s,cfg,r,t-1,seq,sign)
        command(c,sign*target,t)
        c._store_signed_target(sign*target,'TEST','TEST','TEST')
    assert c._http_zero_recovery_attempts[direction][0]==HTTP_ZERO_RECOVERY_MAX_ATTEMPTS
    previous=s.command_last_accepted_dispatch
    b.last_published_values.clear()
    sample(c,s,cfg,r,168,8,sign)
    command(c,sign*1050,169,force=True)
    assert s.command_last_accepted_dispatch is previous
    assert len(calls(b))==before+HTTP_ZERO_RECOVERY_MAX_ATTEMPTS
    assert s.command_resync_suppressed_reason=='HTTP_ZERO_RECOVERY_BUDGET_EXHAUSTED'
    # Budget never consumes the independent 0-W safety reduction.
    matching(r,sign*950,sign*950);report_at(c,cfg,r,170,9,started=169.5)
    with clock(171): c._publish_neutralization('TEST_STOP',force=True)
    assert calls(b)[-2:]==[('input_limit','0'),('output_limit','0')]


def test_no_attempted_receipt_does_not_spend_budget():
    c,s,cfg,b,r=start();qualify(c,s,cfg,r)
    with clock(120):
        # Same target dedupe is not a transport attempt.
        command(c,650,120)
    assert c._http_zero_recovery_attempts['CHARGE']==(0,None)
