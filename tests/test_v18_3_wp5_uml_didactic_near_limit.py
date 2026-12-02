"""Synthetic method-level arithmetic for UML sheet 17; no publish or field proof."""
from unittest.mock import patch
from tests.test_v17_0_0_fast_capture_core import fast_cfg, make_controller, make_fast_ready

def test_uml_near_limit_example():
    for mode, expected in (("shadow", 725), ("active", 1125)):
        cfg = fast_cfg(mode=mode, SECOND_BATTERY_MAX_CHARGE_POWER_W=3000)
        c, s = make_controller(cfg)
        make_fast_ready(s, primary_soc=70, primary_power=2900)
        with s.lock:
            s.last_shelly_update_epoch = s.grid_power_sample_epoch
            s.zendure_power_observation_direction = "CHARGE"
            s.zendure_power_observation_signed_w = 600
            s.rest_surplus_harvest_reason = "SMA_NEAR_LIMIT"
            s.rest_surplus_harvest_active = True
            s.last_input_power = 600
        raw = c._rest_surplus_charge_pressure_target(cfg, -500, 600)
        assert raw["reference_valid"] and raw["target"] == 1100
        assert raw["target_semantics"] == "ABSOLUTE_EXPORT_CAPTURE"
        b = c.limit_power_step(600, c.smooth_transition(600, min(raw["target"], 2400), cfg), cfg)
        assert b == 725
        c._fast_capture_prepare_mode(cfg)
        with patch.object(c, "_fast_capture_observation_timing", return_value=(True, 1.0, False)):
            t = c._fast_capture_step(cfg, -500, b)
        assert s.fast_capture_primary_state == "NEAR_LIMIT"
        assert s.fast_capture_primary_reserve_w == 100
        assert s.fast_capture_overlay_w == 400
        assert s.fast_capture_combined_target_w == 1125
        assert s.fast_capture_baseline_target_w == 725
        assert t == expected
        cc = c._apply_symmetric_cross_charge_limit(cfg, t)
        assert cc["target"] == expected and not cc["active"]
