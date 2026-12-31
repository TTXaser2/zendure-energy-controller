# SPDX-License-Identifier: AGPL-3.0-or-later
"""F03: state clock and actual existing mode-lock consumer, no device I/O."""
from unittest.mock import patch
import pytest
from state import ControllerState, SafeStateCause
from tests.test_operation_priority import base_cfg, make_controller


@pytest.mark.parametrize('wall,elapsed,locked', [(4600,1,True),(900,60,False),(1030,30,False),(1029,29,True)])
def test_discharge_mode_lock_uses_elapsed_time_not_wall_clock(wall,elapsed,locked):
    cfg=base_cfg(MODE_CHANGE_LOCK_SECONDS=30, CROSS_CHARGE_ENABLED=False,
                 SECOND_BATTERY_INTEGRATION_ENABLED=False, NIGHT_DISCHARGE_ENABLED=False)
    ctrl,s,mqtt,_=make_controller(cfg)
    ctrl._startup_deadband_neutralized=True
    with patch('state.time.time',return_value=1000),patch('state.time.monotonic',return_value=10):
        s.set_mode('CHARGE')
    with patch('state.time.time',return_value=wall),patch('state.time.monotonic',return_value=10+elapsed):
        s.update_mode_duration()
        assert s.last_mode_duration_seconds == elapsed
        ctrl.handle_discharge(cfg,1000)
    assert ('MODE_CHANGE_LOCK' in s.active_limiters) == locked
    assert any(k=='output' and v>0 for k,v,_ in mqtt.commands) == (not locked)


def test_same_mode_does_not_restart_duration_and_new_mode_resets():
    with patch('state.time.time',return_value=1000),patch('state.time.monotonic',return_value=10):
        s=ControllerState();s.set_mode('CHARGE')
    with patch('state.time.time',return_value=900),patch('state.time.monotonic',return_value=40):
        s.set_mode('CHARGE')
        assert s.last_mode_duration_seconds==30 and s.mode_change_epoch==1000
        s.set_mode('HOLD')
        assert s.last_mode_duration_seconds==0 and s.mode_change_epoch==900
    with patch('state.time.time',return_value=5000),patch('state.time.monotonic',return_value=41):
        s.update_mode_duration()
        assert s.last_mode_duration_seconds==1
        assert s.snapshot()['last_mode_duration_seconds']==1


def test_restart_does_not_inherit_duration_or_old_fault_receipt():
    with patch('state.time.time',return_value=1000),patch('state.time.monotonic',return_value=10):
        first=ControllerState();first.set_mode('SAFE_STATE',safe_state_cause=SafeStateCause.GRID_STALE)
    with patch('state.time.time',return_value=8000),patch('state.time.monotonic',return_value=80):
        first.set_mode('SAFE_STATE',safe_state_cause=SafeStateCause.NIGHT_SOC_STALE)
        assert first.last_mode_duration_seconds==70
        assert first.safe_state_entered_monotonic==80
        assert first.safe_state_cause==SafeStateCause.NIGHT_SOC_STALE
        restarted=ControllerState();restarted.update_mode_duration()
        assert restarted.last_mode_duration_seconds==0
        assert restarted.safe_state_entered_monotonic is None
        assert restarted.current_mode=='STARTUP'
