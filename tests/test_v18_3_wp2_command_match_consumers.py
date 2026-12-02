# SPDX-License-Identifier: AGPL-3.0-or-later
"""F02: current desired/readback comparison must not lag callbacks or expiry."""
import time
from unittest.mock import patch
import pytest
from tests.test_v18_3_wp2_core_readback_qualification import bound,emit,CORE,DEVICE
from tests import test_v12_11_2_rc12_command_contract as rc12
from tests import test_v18_0_1_night_care_stale_recovery as night
from tests.test_operation_priority import base_cfg


def controller():
    s=bound();emit(s,CORE)
    c,s,m,cfg=rc12.Rc12CommandContractTests().make_controller(base_cfg(DEVICE_ID=DEVICE),state=s)
    c._publish_signed_target(400,reason='AUTO_CHARGE')
    c._update_command_readback_diagnostics(cfg)
    assert s.command_readback_matches_desired
    return c,s,m,cfg


def test_new_current_mismatch_clears_cached_match_at_callback():
    _,s,_,_=controller();emit(s,dict(inputLimit=500))
    assert not s.command_readback_matches_desired
    assert s.command_readback_mismatch_fields=='INPUT_LIMIT'
    emit(s,dict(inputLimit=400))
    assert s.command_readback_matches_desired


def test_new_desired_target_recomputes_without_waiting_for_cycle_footer():
    c,s,_,_=controller();c._publish_signed_target(500,reason='AUTO_CHARGE')
    assert not s.command_readback_matches_desired
    assert s.command_readback_mismatch_fields=='INPUT_LIMIT'


def test_conflict_and_reject_http_refresh_without_selected_invalidation():
    _,s,_,_=controller();emit(s,dict(inputLimit=500),'Lokale API');emit(s,dict(inputLimit=400))
    assert not s.command_readback_matches_desired
    s.bind_command_readback_context(DEVICE,1,reject_http=True)
    assert s.command_readback_matches_desired


def test_expiry_at_consumer_clears_match_even_without_callback():
    _,s,_,_=controller()
    with patch('state.time.monotonic',return_value=time.monotonic()+31):
        assert not s.readiness_snapshot()['command_readback_matches_desired']
    assert s.command_readback_mismatch_fields=='NOT_EVALUABLE'


@pytest.mark.parametrize('fault',['none','expired','mismatch','conflict'])
def test_night_reserve_recovery_requires_current_bound_zero_readback(fault):
    c,cfg,s,m=night.NightCareStaleRecoveryTests().prepare()
    cfg['DEVICE_ID']=DEVICE
    s.bind_command_readback_context(DEVICE,1)
    batch=c._new_command_batch(0,reason='TEST',explicit_neutralize=True,safety_relevant=True)
    c._record_desired_command_batch(batch,(),forced=False)
    mono=time.monotonic()-(31 if fault=='expired' else 0)
    emit(s,dict(smartMode=1,acMode=batch.ac_mode,inputLimit=100 if fault=='mismatch' else 0,outputLimit=0),mono=mono)
    if fault=='conflict':emit(s,dict(outputLimit=100),'Lokale API')
    with s.lock:
        s.command_neutralization_active=False
        s.command_readback_matches_desired=True  # deliberately obsolete cached assertion
    c.run_once(cfg)
    assert s.current_mode==('HOLD' if fault=='none' else 'SAFE_STATE')
    assert m.commands==[]
