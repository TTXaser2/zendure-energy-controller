# SPDX-License-Identifier: AGPL-3.0-or-later
"""N06: ordinary active dispatch must not outlive a new device cap at owner fsync.
Use real controller cycle, bridge, admitted MQTT data and actual durable marker.
No device I/O; no mocked guard or local acceptance derived from target.
"""
import time
from unittest.mock import patch
import pytest
from tests.test_p0_staged_preparation_dispatch import live, calls
from tests.test_p0_command_integrity_regression import configure, cycle
from tests.test_p0_http_zero_budget_persistence import own
from tests.test_p0_issued_http_observation import matching, report_at
from tests.test_v18_3_wp2_integrated_command_transport import send, forbid_real_http

@pytest.mark.parametrize('sign',[1,-1])
@pytest.mark.parametrize('cap',[0,800,1800])
def test_ordinary_dispatch_rechecks_current_device_cap_after_owner_marker(tmp_path,sign,cap):
    c,s,cfg,b,r=live(sign*500,sign*487)
    configure(cfg,sign,1300)
    own(c,s,cfg,tmp_path)
    active='input_limit' if sign>0 else 'output_limit'
    prop='chargeMaxLimit' if sign>0 else 'inverseMaxPower'
    topic='charge_max_limit_number_state' if sign>0 else 'inverse_max_power_state'
    arm=c._command_session_marker.arm
    injected=[]
    try:
        def change(binding):
            arm(binding)
            if not injected:
                # Current device cap changes after actual durable marker,
                # before the real bridge invokes its synthetic Paho boundary.
                t=101.1
                time.monotonic.return_value=t
                time.monotonic_ns.return_value=int(t*1e9)
                time.time.return_value=1000+t
                r['properties'][prop]=cap
                matching(r,sign*500,sign*487)
                report_at(c,cfg,r,t,2,started=101.01)
                send(b,topic,cap)
                disposition=c._command_state_snapshot(cfg)['device_cap_dispositions'][prop]
                assert disposition['bound_w']==cap, disposition
                injected.append(cap)
        with patch.object(c._command_session_marker,'arm',side_effect=change):
            row=cycle(c,s,cfg,101)
        assert injected==[cap]
        if cap>=1300:
            assert calls(b)==[(active,'1300')]
            assert row['command_sent_w']==sign*1300
        else:
            assert not any(k==active and int(v)>cap for k,v in calls(b)),calls(b)
            assert not s.command_last_dispatch_record.active_limit_accepted
            assert row['command_sent_w']==''
            assert 'DEVICE_CAP_CHANGED_BEFORE_DISPATCH' in s.active_limiters
        assert row['command_effective_w']==''
        matching(r,sign*500,sign*487)
        report_at(c,cfg,r,104,3,started=103)
        cycle(c,s,cfg,105)
        if cap==0:
            assert ('input_limit','0') in calls(b) and ('output_limit','0') in calls(b)
        if cap==800:
            assert (active,'800') in calls(b)
        assert all(k!=active or int(v)<=cap for k,v in calls(b))
    finally:
        c.close()
