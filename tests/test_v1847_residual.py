# SPDX-License-Identifier: AGPL-3.0-or-later
import time
import pytest
from tests.test_operation_priority import base_cfg, make_controller, OkShelly
from tests.test_v12_10_rc6_cross_charge import state_with_second_battery


def plant(grid=1270, primary=570, **options):
    cfg = base_cfg(MANUAL_MODE="AUTO", NIGHT_DISCHARGE_ENABLED=False,
                   CROSS_CHARGE_ENABLED=True, SECOND_BATTERY_DISCHARGE_SIGN=1,
                   CROSS_CHARGE_SIGNIFICANT_W=80, CONTROL_GAIN=0.3,
                   SMOOTHING_FACTOR=0.25, MAX_POWER_STEP_W=150,
                   MAX_DISCHARGE_POWER_W=2400, DEADBAND_W=20, MODE_CHANGE_LOCK_SECONDS=0)
    cfg.update(options)
    state = state_with_second_battery(primary, soc=45)
    controller, state, _, _ = make_controller(cfg, state=state, shelly=OkShelly(grid))
    return controller, state, cfg


def observe(s, output, age=0):
    s.actual_zendure_power_valid = True
    s.zendure_power_observation_updated_epoch = time.time() - age
    s.zendure_power_observation_signed_w = -output
    s.zendure_power_observation_direction = "DISCHARGE" if output else "NEUTRAL"


def test_first_step_and_subsequent_cycles():
    c,s,cfg = plant()
    c.run_once(cfg)
    assert s.last_output_power == 52 and s.current_mode == "DISCHARGE"
    c.run_once(cfg)
    assert 52 < s.last_output_power <= 150


def test_closed_loop_household_only():
    c,s,cfg = plant()
    delivered = 0
    for _ in range(120):
        observe(s,delivered)
        c.handle_discharge(cfg,1270-delivered)
        assert delivered <= s.last_output_power <= min(delivered+150,700)
        delivered = s.last_output_power
    assert 685 <= delivered <= 700


@pytest.mark.parametrize('grid,age,expected',[(570,0,350),(300,0,80),(200,0,0),(570,30,0)])
def test_load_drop_and_stale(grid,age,expected):
    c,s,cfg = plant()
    s.last_output_power = 350
    observe(s,350,age)
    c.handle_discharge(cfg,grid)
    assert s.last_output_power == expected


def test_no_credit_for_unobserved_output():
    c,s,cfg=plant()
    s.last_output_power = 700
    observe(s,0)
    c.handle_discharge(cfg,630)
    assert s.last_output_power == 60
