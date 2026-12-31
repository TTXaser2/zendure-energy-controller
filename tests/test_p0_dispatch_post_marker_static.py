# SPDX-License-Identifier: AGPL-3.0-or-later
"""N06: final active write must not outlive current static readback authority."""

import time
from unittest.mock import patch
import pytest
from tests.test_p0_staged_preparation_dispatch import live, calls
from tests.test_p0_command_integrity_regression import configure, cycle
from tests.test_p0_http_zero_budget_persistence import own
from tests.test_p0_issued_http_observation import matching, report_at
from tests.test_v18_3_wp2_integrated_command_transport import (
    send,
    forbid_real_http as forbid_real_http,
)


@pytest.mark.parametrize("sign", [1, -1])
@pytest.mark.parametrize("change", ["smart", "counterlimit", "unchanged"])
def test_ordinary_dispatch_rechecks_current_static_state_after_owner_marker(
    tmp_path, sign, change
):
    c, s, cfg, b, r = live(sign * 500, sign * 487)
    configure(cfg, sign, 1300)
    own(c, s, cfg, tmp_path)
    active = "input_limit" if sign > 0 else "output_limit"
    counter = "outputLimit" if sign > 0 else "inputLimit"
    countertopic = "output_limit_state" if sign > 0 else "input_limit_state"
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
            matching(r, sign * 500, sign * 487)
            if change == "smart":
                r["properties"]["smartMode"] = 0
            elif change == "counterlimit":
                r["properties"][counter] = 200
            report_at(c, cfg, r, t, 2, started=101.01)
            if change == "smart":
                send(b, "smart_mode_state", "OFF")
            elif change == "counterlimit":
                send(b, countertopic, 200)
            snap = c._command_state_snapshot(cfg)
            if change == "smart":
                assert snap["smart_mode"] == 0, snap
            elif change == "counterlimit":
                assert snap["output_limit_w" if sign > 0 else "input_limit_w"] == 200, (
                    snap
                )
            else:
                assert snap["complete"], snap
            injected.append(change)

        with patch.object(c._command_session_marker, "arm", side_effect=change_state):
            row = cycle(c, s, cfg, 101)
        assert injected == [change]
        if change == "unchanged":
            assert calls(b) == [(active, "1300")]
            assert row["command_sent_w"] == sign * 1300
        else:
            assert not any(k == active and int(v) > 0 for k, v in calls(b)), calls(b)
            assert not s.command_last_dispatch_record.active_limit_accepted
            assert row["command_sent_w"] == ""
        assert row["command_effective_w"] == ""
    finally:
        c.close()
