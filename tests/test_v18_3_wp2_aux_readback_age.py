# SPDX-License-Identifier: AGPL-3.0-or-later
"""F02 auxiliary properties: selected age, qualification and unchanged cap policy."""
import time
from unittest.mock import patch
import pytest
from tests.test_v18_3_wp2_core_readback_qualification import bound,emit,CORE,DEVICE
from tests import test_v12_11_2_rc12_command_contract as rc12
from tests.test_operation_priority import base_cfg
from web_ui import _readback_diagnostics


@pytest.mark.parametrize('offset',[-86400,86400])
def test_selected_aux_age_independent_of_wall_clock(offset):
    s=bound();emit(s,dict(inverseMaxPower=1500,chargeMaxLimit=600,gridOffMode=2),mono=100,epoch=1000)
    snap=s.zendure_command_state_snapshot(now=1000+offset,now_monotonic=130)
    for key in ('inverseMaxPower','chargeMaxLimit','gridOffMode'):
        assert snap['selected_observations'][key]==dict(source='MQTT',age_s=30,qualification='CURRENT')
    snap=s.zendure_command_state_snapshot(now=1000+offset,now_monotonic=130.001)
    assert snap['selected_observations']['chargeMaxLimit']['qualification']=='NOT_CURRENT_OR_UNBOUND'
    assert snap['charge_max_limit_w']==600  # last-known clamp retained, not authority


def test_aux_conflict_does_not_change_core_complete_or_promote_alternative():
    s=bound();emit(s,CORE,mono=100,epoch=1000);emit(s,dict(chargeMaxLimit=900),mono=100,epoch=1000)
    emit(s,dict(chargeMaxLimit=600),'Lokale API',mono=101,epoch=1001)
    snap=s.zendure_command_state_snapshot(now=1002,now_monotonic=102)
    assert snap['complete'] and snap['charge_max_limit_w']==600
    assert snap['selected_observations']['chargeMaxLimit']==dict(source='HTTP',age_s=1,qualification='CONFLICT')
    s.bind_command_readback_context(DEVICE,2)
    snap=s.zendure_command_state_snapshot(now=1002,now_monotonic=102)
    assert snap['charge_max_limit_w'] is None
    assert snap['selected_observations']['chargeMaxLimit']['source']=='UNKNOWN'


@pytest.mark.parametrize('offset',[-86400,86400])
def test_fast_capture_headroom_age_and_final_clamp(offset):
    s=bound();emit(s,dict(chargeMaxLimit=600),mono=100,epoch=1000)
    c,s,_,cfg=rc12.Rc12CommandContractTests().make_controller(base_cfg(DEVICE_ID=DEVICE,MAX_CHARGE_POWER_W=2400),state=s)
    with patch('time.time',return_value=1000+offset),patch('time.monotonic',return_value=130):
        assert c._fast_capture_effective_zendure_limit_w(cfg)==600
    with patch('time.time',return_value=1000+offset),patch('time.monotonic',return_value=130.001):
        assert c._fast_capture_effective_zendure_limit_w(cfg)==2400
        assert c._clamp_signed_target_to_device_limits(1000,cfg)==600


def test_graph_and_snapshot_age_use_original_receipt():
    s=bound();emit(s,dict(inverseMaxPower=1200),mono=100,epoch=1000)
    with patch('time.time',return_value=99999),patch('time.monotonic',return_value=105),patch('time.monotonic_ns',return_value=105_000_000_000):
        assert s.snapshot()['zendure_device_inverse_max_power_age_s']==5
        s.record_graph_point(10)
        assert s.graph_history[-1]['zendure_device_inverse_max_power_age_s']==5
        sel=_readback_diagnostics(s.snapshot())['properties']['inverseMaxPower']['selected']
        assert sel==dict(source='MQTT',age_s=5,qualification='CURRENT')


def test_diagnostic_selected_fields_allowlist():
    selected={'gridOffMode':{'source':'PRIVATE','age_s':-1,'qualification':'PRIVATE'}}
    d=_readback_diagnostics({'zendure_command_selected_observations':selected})
    assert d['properties']['gridOffMode']['selected']==dict(source='UNKNOWN',age_s=None,qualification='NOT_CURRENT_OR_UNBOUND')
