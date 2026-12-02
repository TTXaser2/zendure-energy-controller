# SPDX-License-Identifier: AGPL-3.0-or-later
"""F06: independent continuity diagnostic, never a command gate."""
from types import SimpleNamespace
from unittest.mock import patch
import pytest
from state import ControllerState
from tests.test_v18_3_wp2_mqtt_live_admission import bridge_for

DEVICE='SYNTHETIC-HEAD'
PROPS=(('electricLevel',50,'soc'),('gridInputPower',0,'headunit_power'),('outputHomePower',0,'headunit_power'))


def cfg(timeout=90):
    return {'DEVICE_ID':DEVICE,'ZENDURE_MQTT_CRITICAL_GROUP_STALE_SECONDS':timeout}


def ready(timeout=90):
    s=ControllerState();s.mark_zendure_mqtt_connect(1000,now_monotonic=0)
    s.update_zendure_mqtt_status(cfg(timeout),now=1000,now_monotonic=0)
    return s


def send(s, t, prop, value, group, timeout=90, device=DEVICE, retained=False, wall=None):
    return s.track_zendure_mqtt_topic(f'Zendure/sensor/{device}/{prop}',str(value),retained,group,
        now=1000+t if wall is None else wall,received_monotonic=t,recovery_context=(DEVICE,timeout))


def full(s,t,timeout=90,**kw):
    for p,v,g in PROPS:send(s,t,p,v,g,timeout,**kw)


def snapshot(s,t,timeout=90,wall=None):
    s.update_zendure_mqtt_status(cfg(timeout),now=1000+t if wall is None else wall,now_monotonic=t)
    return s.zendure_mqtt_recovery_snapshot(t)


@pytest.mark.parametrize('timeout',[60,90,120])
def test_full_continuous_window_two_distinct_observations(timeout):
    s=ready(timeout);full(s,1,timeout)
    assert snapshot(s,1,timeout)['phase']=='RECEIVING'
    assert s.zendure_mqtt_overall_status=='ZENDURE_MQTT_OK'  # unchanged
    full(s,1+timeout/2,timeout)
    assert not snapshot(s,1+timeout-.001,timeout)['stable']
    assert snapshot(s,1+timeout,timeout)['stable']
    assert snapshot(s,1+1.5*timeout+.001,timeout)['phase']=='NOT_CURRENT'


def test_first_complete_short_return_and_retained_not_stable():
    s=ready();full(s,53);full(s,84,retained=True)
    assert snapshot(s,84)['phase']=='RECEIVING'
    assert not snapshot(s,143)['stable']  # one set at exact age limit
    assert snapshot(s,143.001)['phase']=='NOT_CURRENT'


def test_equal_receipt_and_single_ac_direction_do_not_count_second_group():
    s=ready();full(s,1);full(s,1)
    send(s,46,'electricLevel',50,'soc');send(s,46,'gridInputPower',0,'headunit_power')
    r=snapshot(s,91)
    assert not r['stable'] and r['distinct_group_observations_min2']=={'soc':2,'headunit_power':1}
    send(s,91,'outputHomePower',0,'headunit_power')
    assert snapshot(s,91)['stable']


def test_gap_without_periodic_status_restarts_window():
    s=ready();full(s,1);full(s,46)
    assert snapshot(s,91)['stable']
    full(s,137)  # 91s since previous sample, no intermediate poll
    r=snapshot(s,137)
    assert r['phase']=='RECEIVING' and r['continuous_s']==0
    full(s,182);assert snapshot(s,227)['stable']


@pytest.mark.parametrize('fault',['invalid','disconnect','reconnect','device','threshold'])
def test_reset_at_fault_or_context_change(fault):
    s=ready();full(s,1);full(s,46);assert snapshot(s,91)['stable']
    if fault=='invalid':
        send(s,92,'gridInputPower','bad','headunit_power');full(s,93)
    elif fault=='disconnect':s.mark_zendure_mqtt_disconnect(1092)
    elif fault=='reconnect':s.mark_zendure_mqtt_connect(1092,now_monotonic=92);full(s,93)
    elif fault=='device':
        s.bind_command_readback_context(DEVICE);s.bind_command_readback_context('OTHER');s.bind_command_readback_context(DEVICE)
        full(s,93)
    else:
        full(s,93,60)
        assert not snapshot(s,93,60)['stable'];return
    assert not snapshot(s,93)['stable']


def test_foreign_pack_and_retained_cannot_close_window():
    s=ready();full(s,1)
    for t in (46,91):
        full(s,t,device='FOREIGN');send(s,t,'power',100,'headunit_power',device='PACK');full(s,t,retained=True)
    assert not snapshot(s,91)['stable']


@pytest.mark.parametrize('jump',[-86400,86400])
def test_wall_clock_does_not_affect_stability(jump):
    s=ready();full(s,1);full(s,46,wall=1046+jump)
    assert snapshot(s,91,wall=1091-jump)['stable']


def test_actual_bridge_uses_configured_context_without_status_poll():
    b,s,config=bridge_for(cfg=cfg(60));s.mark_zendure_mqtt_connect(1000,now_monotonic=0)
    for t in (1,31):
        with patch('time.monotonic',return_value=t),patch('time.time',return_value=1000+t):
            for k,v in [('battery_soc',50),('grid_input_power',0),('output_home_power',0)]:
                b.on_message(None,None,SimpleNamespace(topic=b.topics()[k],payload=str(v).encode(),retain=False))
    assert snapshot(s,61,60)['stable']
    with patch('time.monotonic',return_value=61):
        d=s.snapshot()['zendure_mqtt_recovery']
    assert d['diagnostic_only'] and d['stable'] and DEVICE not in str(d)
