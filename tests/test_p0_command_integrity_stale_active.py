# SPDX-License-Identifier: AGPL-3.0-or-later
"""Dynamic observation loss is not evidence of a direction change."""
import pytest
from tests.test_p0_command_integrity_regression import configure, cycle
from tests.test_p0_staged_preparation_dispatch import live, calls
from tests.test_p0_issued_http_observation import matching, report_at
from tests.test_p0_neutral_observation_span import clock
from tests.test_v18_3_wp2_integrated_command_transport import send, forbid_real_http


@pytest.mark.parametrize('sign',[1,-1])
@pytest.mark.parametrize('retained',[False,True])
def test_bound_stale_active_limit_with_current_static_and_power(sign,retained):
    c,s,cfg,b,r=live(sign*1200,sign*1187)
    configure(cfg,sign,1300)
    cfg['ZENDURE_COMMAND_STATE_FRESH_SECONDS']=30
    active='input_limit' if sign>0 else 'output_limit'
    property_name='inputLimit' if sign>0 else 'outputLimit'
    cycle(c,s,cfg,101)
    with clock(102): send(b,active+'_state',1300)
    matching(r,sign*1300,sign*1287)
    r['properties'].pop(property_name)
    report_at(c,cfg,r,140,2,started=139)
    if retained:
        with clock(140.5): send(b,active+'_state',50,retain=True)
    with clock(141):
        snap=c._command_state_snapshot(cfg)
        assert snap['selected_core_qualification'][property_name]=='NOT_CURRENT_OR_UNBOUND'
        assert snap['selected_observations'][property_name]['age_s']>30
        assert all(v=='CURRENT' for k,v in snap['selected_core_qualification'].items() if k!=property_name)
    before=list(calls(b))
    row=cycle(c,s,cfg,141)
    assert calls(b)==before
    assert not c._preparation_pending
    assert row['command_sent_w']==''
    matching(r,sign*1300,sign*1287)
    report_at(c,cfg,r,143,3,started=142)
    cfg['MANUAL_FIXED_CHARGE_POWER_W' if sign>0 else 'MANUAL_FIXED_DISCHARGE_POWER_W']=1350
    cycle(c,s,cfg,144)
    assert calls(b)==before+[(active,'1350')]
