# SPDX-License-Identifier: AGPL-3.0-or-later
"""CP83: original grid receipt and coherent cross-source correlation."""
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from tests.test_v18_3_wp2_ac_clock import send, WALL, MONO
from tests.test_v18_3_wp2_mqtt_live_admission import bridge_for
from tests.test_operation_priority import base_cfg, make_controller, OkShelly
from controller_logic import ZendureController
from sma_energy_meter import SmaEnergyMeterClient, SmaEnergyMeterSnapshot


def meter(epoch=WALL, mono=MONO, power=-300.):
    c = SmaEnergyMeterClient()
    c.ensure_started = lambda cfg: None
    c._snapshot = SmaEnergyMeterSnapshot(last_power_w=power,
        last_received_epoch=epoch, last_received_monotonic=mono)
    return c


@pytest.mark.parametrize('jump', [-86400, 86400])
@pytest.mark.parametrize('age,valid', [(15., True), (15.001, False)])
def test_actual_sma_snapshot_receipt(jump, age, valid):
    c = meter()
    with patch('sma_energy_meter.time.time', return_value=WALL+jump), patch('sma_energy_meter.time.monotonic', return_value=MONO+age):
        if valid:
            obs = c.read_grid_observation({'SMA_ENERGY_METER_STALE_TIMEOUT_SECONDS':15})
            assert (obs.last_power_w, obs.last_received_epoch, obs.last_received_monotonic) == (-300., WALL, MONO)
            assert c.read_grid_power({}) == -300.
        else:
            with pytest.raises(RuntimeError, match='nicht aktuell'):
                c.read_grid_observation({'SMA_ENERGY_METER_STALE_TIMEOUT_SECONDS':15})


@pytest.mark.parametrize('stamp', [None, float('nan'), float('inf'), MONO+1])
def test_sma_rejects_unproven_receipts(stamp):
    c = meter(mono=stamp)
    with patch('sma_energy_meter.time.monotonic', return_value=MONO):
        with pytest.raises(RuntimeError, match='Empfangszeit'):
            c.read_grid_observation({})


def test_actual_controller_reads_one_sma_snapshot_and_does_not_renew_packet():
    cfg = base_cfg(GRID_METER_SOURCE='sma_energy_meter_udp', SMA_ENERGY_METER_STALE_TIMEOUT_SECONDS=15, SHELLY_STALE_TIMEOUT_SECONDS=90)
    ctrl, s, _, _ = make_controller(cfg)
    ctrl.sma_energy_meter = meter()
    with patch.object(ctrl.sma_energy_meter, 'snapshot', wraps=ctrl.sma_energy_meter.snapshot) as snapshot:
        for age in (3., 14., 15.):
            with patch('state.time.monotonic', return_value=MONO+age), patch('state.time.time', return_value=WALL+86400):
                assert ctrl.read_grid_power(cfg, for_control=False)
                assert s.raw_grid_power == -300.
                assert s.grid_power_sample_epoch == WALL
                assert s.grid_power_sample_monotonic == MONO
                assert s.grid_observation_age() == age
                s.update_data_validity_model(cfg)
                assert s.grid_power_valid
                assert s.grid_power_age_seconds == int(age)
        assert snapshot.call_count == 3
    with patch('state.time.monotonic', return_value=MONO+15.001), patch('state.time.time', return_value=WALL-86400):
        assert not ctrl.read_grid_power(cfg, for_control=False)
        s.update_data_validity_model(cfg)
        assert not s.grid_power_valid
        assert s.grid_observation_age() == pytest.approx(15.001)


@pytest.mark.parametrize('jump', [-86400, 86400])
def test_shelly_receipt_and_harvest_correlation_ignore_wall_jump(jump):
    b,s,_ = bridge_for()
    cfg = base_cfg(DEVICE_ID='HEADUNIT-1', GRID_METER_SOURCE='shelly_http', SHELLY_STALE_TIMEOUT_SECONDS=15)
    ctrl,s,_,_ = make_controller(cfg, state=s, shelly=OkShelly(-500))
    send(b,'grid_input_power',300,wall=WALL,mono=MONO)
    send(b,'output_home_power',0,wall=WALL,mono=MONO+1)
    with patch('state.time.time',return_value=WALL+jump),patch('state.time.monotonic',return_value=MONO+5):
        assert ctrl.read_grid_power(cfg,for_control=False)
        s.update_data_validity_model(cfg)
        ref=ctrl._harvest_physical_reference(cfg,WALL+jump)
        assert s.grid_power_sample_epoch == WALL+jump
        assert s.grid_power_sample_monotonic == MONO+5
        assert ref['valid'] and ref['charge_w']==300
        assert ref['input_time_skew_s']==5
        assert s.snapshot()['last_shelly_update_age_seconds']==0


def test_harvest_rejects_actual_skew_despite_matching_wall_epochs():
    b,s,_ = bridge_for()
    cfg = base_cfg(DEVICE_ID='HEADUNIT-1', GRID_METER_SOURCE='sma_energy_meter_udp', SMA_ENERGY_METER_STALE_TIMEOUT_SECONDS=60)
    ctrl,s,_,_ = make_controller(cfg, state=s)
    ctrl.sma_energy_meter = meter(mono=MONO-20)
    send(b,'grid_input_power',300,wall=WALL,mono=MONO)
    send(b,'output_home_power',0,wall=WALL,mono=MONO+1)
    with patch('state.time.monotonic',return_value=MONO+2),patch('state.time.time',return_value=WALL):
        assert ctrl.read_grid_power(cfg,for_control=False)
        ref=ctrl._harvest_physical_reference(cfg,WALL)
        assert not ref['valid'] and ref['fallback_reason']=='INPUT_TIME_SKEW'
        assert ref['input_time_skew_s']==20
        # Once admitted, a missing receipt is not renewed by an epoch.
        s.grid_power_sample_monotonic=None
        assert ctrl._harvest_physical_reference(cfg,WALL)['fallback_reason']=='GRID_SOURCE_INVALID'
