# SPDX-License-Identifier: AGPL-3.0-or-later
"""N06/N14: current SOC must still permit a nonzero write after owner fsync.

Actual control cycle, durable owner marker, bridge and V4. Only external
reports/transport and time are synthetic. No real device or network action.
"""

import time
from unittest.mock import patch

import pytest
from tests.test_n14_night_min_soc_arbitration import NightDate
from tests.test_p0_command_integrity_regression import configure, cycle
from tests.test_p0_http_zero_budget_persistence import own
from tests.test_p0_issued_http_observation import matching, report_at
from tests.test_p0_staged_preparation_dispatch import calls, live
from tests.test_v18_3_wp2_integrated_command_transport import (
    forbid_real_http as forbid_real_http,
    send,
)


@pytest.mark.parametrize("sign", [1, -1])
@pytest.mark.parametrize("change", ["hard", "fixed_target", "stale", "unchanged", "permitted_change"])
def test_active_dispatch_new_soc_at_marker(tmp_path, sign, change):
    c, s, cfg, b, r = live(sign * 500, sign * 487)
    configure(cfg, sign, 1300)
    cfg.update(
        MIN_SOC_PERCENT=15,
        MAX_SOC_PERCENT=95,
        MANUAL_FIXED_CHARGE_TARGET_SOC=80,
        MANUAL_FIXED_DISCHARGE_TARGET_SOC=20,
        MANUAL_CHARGE_AFTER_TARGET="STOP_HOLD",
        MANUAL_DISCHARGE_AFTER_TARGET="STOP_HOLD",
        SOC_STALE_TIMEOUT_SECONDS=5,
    )
    own(c, s, cfg, tmp_path)
    active = "input_limit" if sign > 0 else "output_limit"
    old_soc = s.battery_soc
    arm = c._command_session_marker.arm
    injected = []
    try:

        def change_state(binding):
            arm(binding)
            if injected:
                return
            t = 107.1 if change == "stale" else 101.1
            time.monotonic.return_value = t
            time.monotonic_ns.return_value = int(t * 1e9)
            time.time.return_value = 1000 + t
            if change == "stale":
                assert not c.soc_is_fresh(cfg)
                assert c._command_state_snapshot(cfg)["complete"]
                injected.append(change)
                return
            matching(r, sign * 500, sign * 487)
            soc = {
                "hard": 95 if sign > 0 else 15,
                "fixed_target": 80 if sign > 0 else 20,
                "unchanged": old_soc,
                "permitted_change": old_soc + sign,
            }[change]
            r["properties"]["electricLevel"] = soc
            report_at(c, cfg, r, t, 2, started=101.01)
            send(b, "battery_soc", soc)
            assert s.battery_soc == soc and c.soc_is_fresh(cfg)
            injected.append(change)

        with patch.object(c._command_session_marker, "arm", side_effect=change_state):
            row = cycle(c, s, cfg, 101)
        assert injected == [change]
        if change in {"unchanged", "permitted_change"}:
            assert calls(b) == [(active, "1300")]
            assert row["command_sent_w"] == sign * 1300
        else:
            assert not any(k == active and int(v) > 0 for k, v in calls(b)), calls(b)
            assert not s.command_last_dispatch_record.active_limit_accepted
            assert row["command_sent_w"] == ""
            # Revoked new write is not a physical stop. The next normal cycle
            # must use the existing independent zero/neutralization path.
            following = cycle(c, s, cfg, 108)
            assert ("input_limit", "0") in calls(b)
            assert ("output_limit", "0") in calls(b)
            assert all(int(v) == 0 for k, v in calls(b) if k in {"input_limit", "output_limit"})
            assert following["command_effective_w"] == ""
        assert row["command_effective_w"] == ""
    finally:
        c.close()


@pytest.mark.parametrize("scenario", ["auto_min", "care_reserve", "night_reserve"])
@pytest.mark.parametrize("crossed", [True, False])
def test_automatic_discharge_soc_floor_at_marker(tmp_path, scenario, crossed):
    c, s, cfg, b, r = live(-500, -487)
    configure(cfg, -1, 1300)
    cfg.update(
        MANUAL_MODE="AUTO",
        MIN_SOC_PERCENT=15,
        MAX_SOC_PERCENT=95,
        DEADBAND_W=50,
        CONTROL_GAIN=0.3,
        MAX_POWER_STEP_W=400,
        SMOOTHING_FACTOR=1.0,
        MOVING_AVERAGE_SAMPLES=1,
        NIGHT_DISCHARGE_ENABLED=scenario == "night_reserve",
        NIGHT_START_HOUR=20,
        NIGHT_START_MINUTE=0,
        NIGHT_END_HOUR=5,
        NIGHT_END_MINUTE=0,
        NIGHT_DISCHARGE_POWER_W=1300,
        NIGHT_DISCHARGE_STOP_SOC_PERCENT=35,
        BATTERY_CARE_ENABLED=scenario == "care_reserve",
        BATTERY_CARE_RESERVE_SOC_PERCENT=40,
        BATTERY_CARE_GRID_TRIGGER_SOC_PERCENT=30,
        BATTERY_CARE_EMERGENCY_SOC_PERCENT=20,
        BATTERY_CARE_GRID_CHARGE_MAX_POWER_W=1200,
        BATTERY_CARE_SEASON_START_MM_DD="01-01",
        BATTERY_CARE_SEASON_END_MM_DD="12-31",
    )
    c.shelly.value = 1400
    own(c, s, cfg, tmp_path)
    boundary = {"auto_min": 15, "care_reserve": 40, "night_reserve": 35}[scenario]
    arm = c._command_session_marker.arm
    injected = []
    try:

        def change_state(binding):
            arm(binding)
            if injected:
                return
            t = 101.1
            time.monotonic.return_value = t
            time.monotonic_ns.return_value = int(t * 1e9)
            time.time.return_value = 1000 + t
            matching(r, -500, -487)
            soc = boundary if crossed else boundary + 1
            r["properties"]["electricLevel"] = soc
            report_at(c, cfg, r, t, 2, started=101.01)
            send(b, "battery_soc", soc)
            assert s.battery_soc == soc and c.soc_is_fresh(cfg)
            injected.append(soc)

        with patch("controller_logic.datetime", NightDate), patch.object(
            c._command_session_marker, "arm", side_effect=change_state
        ):
            row = cycle(c, s, cfg, 101)
        assert injected == [boundary if crossed else boundary + 1]
        assert s.command_last_dispatch_record.desired.intent == "DISCHARGE"
        if crossed:
            assert not any(k == "output_limit" and int(v) > 0 for k, v in calls(b))
            assert not s.command_last_dispatch_record.active_limit_accepted
            assert row["command_sent_w"] == ""
        else:
            assert any(k == "output_limit" and int(v) > 0 for k, v in calls(b))
            assert s.command_last_dispatch_record.active_limit_accepted
        assert row["command_effective_w"] == ""
    finally:
        c.close()
