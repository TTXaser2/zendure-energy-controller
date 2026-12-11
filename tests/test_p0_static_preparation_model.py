# SPDX-License-Identifier: AGPL-3.0-or-later
"""D05: pure next-step plan and actual bound neutral evidence, no writes."""
import pytest
from command_lifecycle import DesiredCommandBatch
from command_preparation import NeutralPreparationEvidence, next_preparation_step
from tests.test_v18_3_wp2_integrated_command_transport import setup, emit_mqtt, forbid_real_http
from tests.test_p0_neutral_observation_span import clock, samples
from tests.test_p0_issued_http_observation import report_at, matching


def batch(intent='CHARGE'):
    mode='Input mode' if intent=='CHARGE' else 'Output mode'
    signed=500 if intent=='CHARGE' else -500 if intent=='DISCHARGE' else 0
    return DesiredCommandBatch(1,intent,1,mode,max(0,signed),max(0,-signed),signed,'TEST',False,0)


def decision(b=None,**kwargs):
    params=dict(unresolved=False,flash_protected=True,static_matches=True,neutral_required=False,
                neutral=None,barrier=100,now=110)
    params.update(kwargs)
    return next_preparation_step(b or batch(),**params)


@pytest.mark.parametrize('intent',['CHARGE','DISCHARGE'])
def test_healthy_same_direction_no_artificial_neutral(intent):
    assert decision(batch(intent)).active_candidate
    assert decision(batch(intent),unresolved=True).step=='BLOCKED'
    assert decision(batch(intent),flash_protected=False).step=='WAIT_SMART_MODE'
    assert decision(batch(intent),static_matches=False).step=='NEUTRALIZE_OR_OBSERVE'
    assert decision(batch(intent),neutral_required=True).step=='NEUTRALIZE_OR_OBSERVE'


def test_no_active_step_for_nonactive_intent():
    assert decision(batch('NEUTRALIZE')).step=='NO_ACTIVE_STEP'


@pytest.mark.parametrize('intent,prior_mode',[('CHARGE','Output mode'),('DISCHARGE','Input mode')])
def test_mode_only_after_current_neutral_then_observe(intent,prior_mode):
    b=batch(intent); n=NeutralPreparationEvidence(prior_mode,(105,)*6,False,False)
    assert decision(b,static_matches=False,neutral_required=True,neutral=n).step=='SET_AC_MODE_ONLY'
    n=NeutralPreparationEvidence(b.ac_mode,(105,)*6,False,False)
    assert decision(b,static_matches=False,neutral_required=True,neutral=n).step=='OBSERVE_STATIC'
    assert decision(b,static_matches=True,neutral_required=True,neutral=n).active_candidate
    # A cached pre-mode-write observation cannot permit active dispatch.
    assert not decision(b,neutral_required=True,neutral=n,barrier=106).active_candidate


@pytest.mark.parametrize('stamps',[(100,)*6,(101,101,101,101,99,101),(111,)*6,(float('nan'),)*6,(105,)*5])
def test_stale_mixed_future_invalid_or_incomplete_timing(stamps):
    n=NeutralPreparationEvidence('Input mode',stamps,False,False)
    assert not decision(neutral_required=True,neutral=n).active_candidate


@pytest.mark.parametrize('started,finished,expected',[(99,105,False),(100,105,False),(101,105,True),
    (106,105,False),(101,104,False),(None,105,False),(float('nan'),105,False)])
def test_http_request_temporal_contract(started,finished,expected):
    n=NeutralPreparationEvidence('Input mode',(105,)*6,True,True)
    assert decision(neutral_required=True,neutral=n,http_started=started,http_finished=finished).active_candidate is expected


def test_actual_mqtt_neutral_evidence_returns_actual_mode_not_desired():
    with clock(100): c,s,cfg,_,b,_=setup(preferred_http=False,grid=0); cfg=c.config_manager.get();b.config_getter=lambda:cfg
    samples(b,105)
    with clock(106):
        n=s.qualified_neutral_preparation_evidence(cfg,30,80)
        assert n is not None and n.ac_mode=='Input mode' and n.receipt_times==(105.,)*6
        assert decision(batch('DISCHARGE'),static_matches=False,neutral_required=True,neutral=n,now=106).step=='SET_AC_MODE_ONLY'
    assert b.client.publish.call_count==0
    with clock(107): emit_mqtt(b,grid=300,input_limit=0)
    with clock(108): assert s.qualified_neutral_preparation_evidence(cfg,30,80) is None


def test_actual_http_evidence_bound_to_single_report():
    with clock(100): c,s,cfg,_,b,r=setup(preferred_http=True,grid=0);cfg=c.config_manager.get();b.config_getter=lambda:cfg
    matching(r,0,0); report_at(c,cfg,r,105,1,started=101)
    with clock(106):
        n=s.qualified_neutral_preparation_evidence(cfg,30,80)
        assert n is not None and n.ac_mode=='Output mode' and n.core_http and n.power_http
        assert decision(batch('DISCHARGE'),neutral_required=True,neutral=n,now=106,http_started=101,http_finished=105).active_candidate
        assert not decision(batch('DISCHARGE'),neutral_required=True,neutral=n,now=106,http_started=99,http_finished=105).active_candidate
    assert b.client.publish.call_count==0
