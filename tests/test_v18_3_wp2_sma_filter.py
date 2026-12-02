# SPDX-License-Identifier: AGPL-3.0-or-later
"""CP85: selected grid filter weights admitted SMA observations once."""
from unittest.mock import patch

import pytest
from tests.test_operation_priority import base_cfg, make_controller, OkShelly
from tests.test_v18_3_wp2_grid_clock import meter
from tests.test_v18_3_wp2_ac_clock import MONO, WALL


def setup(samples=3):
    cfg = base_cfg(GRID_METER_SOURCE='sma_energy_meter_udp',
                   SMA_ENERGY_METER_STALE_TIMEOUT_SECONDS=15,
                   MOVING_AVERAGE_SAMPLES=samples)
    ctrl, state, _, _ = make_controller(cfg, shelly=OkShelly(900))
    ctrl.sma_energy_meter = meter(power=100.)
    ctrl.sma_energy_meter._snapshot.selected_device_key = 'synthetic-meter-a'
    return cfg, ctrl, state


def read(ctrl, cfg, age, *, for_control=False, jump=0):
    with patch('state.time.monotonic', return_value=MONO+age), patch('state.time.time', return_value=WALL+age+jump):
        return ctrl.read_grid_power(cfg, for_control=for_control)


def packet(ctrl, delta, power, key='synthetic-meter-a'):
    snap = ctrl.sma_energy_meter._snapshot
    snap.last_received_monotonic = MONO+delta
    snap.last_received_epoch = WALL  # identical wall stamps are deliberate
    snap.last_power_w = power
    snap.selected_device_key = key


@pytest.mark.parametrize('jump', [-86400, 86400])
def test_repeated_snapshot_control_and_display_weight_once(jump):
    cfg, ctrl, s = setup()
    assert read(ctrl, cfg, 1, for_control=True)
    packet(ctrl, 2, 400.)
    assert read(ctrl, cfg, 3)
    for age in (4, 5, 6, 7):
        assert read(ctrl, cfg, age, for_control=age%2==0, jump=jump)
        assert list(s.power_history)==[100., 400.]
        assert s.grid_power==250.
        assert s.raw_grid_power==400.
        assert s.grid_power_sample_monotonic==MONO+2
        assert s.grid_power_age_seconds==age-2
    packet(ctrl, 8, 400.)  # new observation, identical payload
    assert read(ctrl, cfg, 8)
    assert list(s.power_history)==[100.,400.,400.]
    assert s.grid_power==300.
    packet(ctrl, 9, -200.)
    assert read(ctrl, cfg, 9)
    assert list(s.power_history)==[400.,400.,-200.]
    assert s.grid_power==200.


def test_resize_on_cached_snapshot_does_not_append():
    cfg, ctrl, s = setup()
    assert read(ctrl,cfg,0)
    packet(ctrl,1,200.)
    assert read(ctrl,cfg,1)
    packet(ctrl,2,600.)
    assert read(ctrl,cfg,2)
    cfg['MOVING_AVERAGE_SAMPLES']=2
    assert read(ctrl,cfg,3)
    assert list(s.power_history)==[200.,600.]
    assert s.grid_power==400.
    cfg['MOVING_AVERAGE_SAMPLES']=5
    assert read(ctrl,cfg,4)
    assert list(s.power_history)==[200.,600.]
    assert s.grid_power==400.


@pytest.mark.parametrize('delta,value', [(0,999.),(-1,100.)])
def test_conflicting_or_older_same_context_does_not_modify_filter(delta,value):
    cfg,ctrl,s=setup()
    assert read(ctrl,cfg,0)
    packet(ctrl,delta,value)
    assert not read(ctrl,cfg,1)
    assert list(s.power_history)==[100.]
    assert s.raw_grid_power==s.grid_power==100.
    assert s.grid_power_sample_monotonic==MONO


def test_filter_resets_on_admitted_source_and_selected_device_change():
    cfg,ctrl,s=setup()
    assert read(ctrl,cfg,0)
    packet(ctrl,1,400.,'synthetic-meter-b')
    assert read(ctrl,cfg,1)
    assert list(s.power_history)==[400.]
    cfg['GRID_METER_SOURCE']='shelly_http'
    assert read(ctrl,cfg,2)
    assert list(s.power_history)==[900.]
    assert read(ctrl,cfg,3)
    assert list(s.power_history)==[900.,900.]
    cfg['GRID_METER_SOURCE']='sma_energy_meter_udp'
    packet(ctrl,4,-200.)
    assert read(ctrl,cfg,4)
    assert list(s.power_history)==[-200.]
    assert s.grid_power==-200.


def test_timeout_and_rejected_power_leave_filter_unchanged():
    cfg,ctrl,s=setup()
    assert read(ctrl,cfg,0)
    assert not read(ctrl,cfg,15.001)
    assert list(s.power_history)==[100.]
    packet(ctrl,16,100000.)
    assert not read(ctrl,cfg,16)
    assert list(s.power_history)==[100.]
    packet(ctrl,17,300.)
    assert read(ctrl,cfg,17)
    assert list(s.power_history)==[100.,300.]
    assert s.grid_power==200.


def test_legacy_direct_updates_remain_sample_based():
    _,_,s=setup()
    assert s.update_power_history(100.,2)==100.
    assert s.update_power_history(300.,2)==200.
    assert s.update_power_history(300.,2)==300.
