# SPDX-License-Identifier: AGPL-3.0-or-later
"""Bound observations qualify the real command snapshot, not a parallel gate."""
import time
import pytest
from state import ControllerState
from tests import test_v12_11_2_rc12_command_contract as rc12
from tests.test_operation_priority import base_cfg

DEVICE='SYNTHETIC-HEAD'
CORE=dict(smartMode=1,acMode='Input mode',inputLimit=400,outputLimit=0)

def emit(s, values, source='MQTT', mono=None, epoch=None, generation=1):
    mono=time.monotonic() if mono is None else mono
    epoch=time.time() if epoch is None else epoch
    for key,value in values.items():
        assert s.update_zendure_command_property(key,value,source,epoch,device_id=DEVICE,
              received_monotonic=mono,generation=generation if source=='Lokale API' else None)

def bound():
    s=ControllerState(); s.bind_command_readback_context(DEVICE,1); return s

@pytest.mark.parametrize('offset',[-86400,86400])
def test_wall_jump_does_not_change_freshness(offset):
    s=bound();emit(s,CORE,mono=100,epoch=1000)
    assert s.zendure_command_state_snapshot(now=1000+offset,now_monotonic=130)['complete']
    snap=s.zendure_command_state_snapshot(now=1000+offset,now_monotonic=130.001)
    assert not snap['complete'] and not snap['flash_protection_active']
    assert snap['smart_mode'] is None

def test_mixed_current_is_complete_but_conflicting_is_not():
    s=bound();emit(s,dict(smartMode=1,acMode='Input mode'),mono=100,epoch=1000)
    emit(s,dict(inputLimit=400,outputLimit=0),'Lokale API',mono=100,epoch=1000)
    snap=s.zendure_command_state_snapshot(now=1001,now_monotonic=101)
    assert snap['complete'] and snap['source']=='MIXED'
    emit(s,dict(inputLimit=600),mono=102,epoch=1002)
    snap=s.zendure_command_state_snapshot(now=1002,now_monotonic=102)
    assert not snap['complete'] and snap['flash_protection_active']
    assert snap['input_limit_w'] is None
    assert snap['selected_core_qualification']['inputLimit']=='CONFLICT'
    emit(s,dict(inputLimit=600),'Lokale API',mono=103,epoch=1003)
    assert s.zendure_command_state_snapshot(now=1003,now_monotonic=103)['complete']

def test_future_receipt_not_current():
    s=bound();emit(s,CORE,mono=100,epoch=1000)
    assert not s.zendure_command_state_snapshot(now=1000,now_monotonic=99)['complete']

def test_configured_age_boundary():
    s=bound();emit(s,CORE,mono=100,epoch=1000)
    assert s.zendure_command_state_snapshot(60,now=1000,now_monotonic=160)['complete']
    assert not s.zendure_command_state_snapshot(60,now=1000,now_monotonic=160.001)['complete']

def test_reconnect_clears_command_match():
    s=bound();emit(s,CORE);s.command_readback_matches_desired=True
    s.invalidate_zendure_command_state()
    assert not s.zendure_command_state_snapshot()['complete']
    assert not s.command_readback_matches_desired

def test_smart_conflict_blocks_active_limits_not_neutralization():
    s=bound();emit(s,CORE);emit(s,dict(smartMode=0),'Lokale API')
    c,s,m,_=rc12.Rc12CommandContractTests().make_controller(base_cfg(DEVICE_ID=DEVICE),state=s)
    c._publish_signed_target(500,reason='AUTO_CHARGE')
    assert not any(k in ('input','output') and v>0 for k,v,_ in m.commands)
    assert not s.zendure_command_state_snapshot()['flash_protection_active']
    m.commands.clear();c._publish_neutralization('TEST_SAFETY',force=True)
    assert any(k=='input' and v==0 for k,v,_ in m.commands)
    assert any(k=='output' and v==0 for k,v,_ in m.commands)
    assert not any(k in ('input','output') and v>0 for k,v,_ in m.commands)

def test_conflicting_limit_retains_existing_rate_limited_full_state():
    s=bound();emit(s,CORE);emit(s,dict(inputLimit=600),'Lokale API')
    c,s,m,_=rc12.Rc12CommandContractTests().make_controller(base_cfg(DEVICE_ID=DEVICE),state=s)
    c._publish_signed_target(500,reason='AUTO_CHARGE')
    first=list(m.commands)
    assert ('input',500,True) in first
    assert ('output',0,True) in first
    c._publish_signed_target(500,reason='AUTO_CHARGE')
    assert m.commands==first
    assert not s.command_readback_matches_desired
