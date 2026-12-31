# SPDX-License-Identifier: AGPL-3.0-or-later
"""F02: current desired/readback comparison must not lag callbacks or expiry."""
import time
from unittest.mock import patch
import pytest
from tests.test_v18_3_wp2_core_readback_qualification import bound,emit,CORE,DEVICE
from tests import test_v12_11_2_rc12_command_contract as rc12
from tests.test_night_care_grid_stale_recovery import Scenario, no_network
from tests.test_p0_neutral_observation_span import clock
from tests.test_p0_issued_http_observation import matching, report_at
from tests.test_v18_3_wp2_integrated_command_transport import send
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
    # The old fixture admitted core registers but fabricated neutral flags.
    # Use real bound worker receipts and the actual confirmed neutral episode.
    # Keep the deliberately stale assertion and all original fault variants.
    a=Scenario();a.healthy();a.stale();a.cycle(198,1190);row=a.cycle(205,1190)
    assert row['mode']=='SAFE_STATE' and row['guard']=='NEUTRALIZATION_CONFIRMED'
    assert a.s.command_effect_confirmed and a.s.command_readback_matches_desired
    t=237 if fault=='expired' else 206
    matching(a.r,100 if fault=='mismatch' else 0,0)
    if fault=='expired':
        # New SOC/AC receipt without new core: old core really expires.
        for prop in ('smartMode','acMode','inputLimit','outputLimit'):
            a.r['properties'].pop(prop)
    a.seq+=1
    report_at(a.c,a.cfg,a.r,t,a.seq,started=t-.1)
    with clock(t):
        if fault=='conflict':send(a.b,'output_limit_state',100)
        snapshot=a.c.sma_energy_meter._snapshot
        snapshot.last_power_w=1190
        snapshot.last_received_epoch=1000+t-.3
        snapshot.last_received_monotonic=t-.3
        a.s.last_sma_battery_update_epoch=1000+t
        a.s.last_sma_battery_update_monotonic=t
        a.s.primary_storage_last_success_monotonic=t
        a.s.command_readback_matches_desired=True  # deliberately obsolete cached assertion
        before=list(a.b.client.publish.call_args_list)
        a.c.run_once(a.cfg)
        assert a.s.current_mode==('HOLD' if fault=='none' else 'SAFE_STATE')
        assert a.s.command_readback_matches_desired is (fault=='none')
        assert a.b.client.publish.call_args_list==before
