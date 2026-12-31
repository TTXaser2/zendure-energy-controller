# SPDX-License-Identifier: AGPL-3.0-or-later
"""N07/N08: observed nonzero power is not proof of fulfilling a fixed request.
Actual controller, bridge, V4 producer; synthetic external device and clock.
No additional retry authorization or hardware interaction.
"""
import pytest
from tests.test_p0_foreign_limit_ordering import foreign_limit_fixture
from tests.test_p0_command_integrity_regression import cycle
from tests.test_p0_issued_http_observation import matching, report_at
from tests.test_p0_staged_preparation_dispatch import calls
from tests.test_v18_3_wp2_integrated_command_transport import forbid_real_http
from web_ui import build_status_view_payload


@pytest.mark.parametrize('sign', [1, -1])
@pytest.mark.parametrize('foreign', [600, 1200])
def test_persistent_deduped_nonzero_readback_is_not_silently_accepted(sign, foreign, monkeypatch):
    monkeypatch.setattr('web_ui.replay_service_available', lambda cfg: False)
    c, s, cfg, b, r, plant, active, counter = foreign_limit_fixture(
        sign, 'HTTP_MQTT', foreign, target=1300,
        config_updates={"COMMAND_EFFECT_FORCE_RESEND_SECONDS": 300,
                        "COMMAND_RESYNC_COOLDOWN_SECONDS": 300})
    before = [(active, '1300')]
    row = cycle(c, s, cfg, 107)
    assert row['protection_manual_attention_required'] == '1'
    assert row['protection_manual_execution_reason'] == 'DYNAMIC_ACTIVE_LIMIT_READBACK_CONFLICT'
    # The conflicting MQTT receipt expires. Each later GET is distinct and
    # complete. Model the foreign limit, not the desired value.
    for i, t in enumerate(range(112, 312, 5), 1):
        matching(r, sign * plant[active], sign * (plant[active] - 13))
        report_at(c, cfg, r, t - .1, 3 + i, started=t - .5)
        row = cycle(c, s, cfg, t)
        assert calls(b) == before
        assert row['command_sent_w'] == row['command_effective_w'] == ''
        if t < 142:
            continue
        assert row['zendure_command_state_complete'] == '1'
        assert s.protection_execution_observation.observed_ac_signed_w == sign * (foreign - 13)
        if foreign == 600:
            assert row['protection_manual_attention_required'] == '1'
            assert row['protection_manual_execution_status'] == 'AWAITING_EFFECT'
            assert row['protection_manual_execution_reason'] == 'MANUAL_ACTIVE_LIMIT_MISMATCH'
        else:
            # Difference remains within existing 10%/80 W effect tolerance.
            assert row['protection_manual_attention_required'] == '0'
    warnings = build_status_view_payload(cfg, s.snapshot(), events=[])['system']['warnings']
    if foreign == 600:
        assert any('Manueller Auftrag nicht bestätigt' in w and 'Leistungslimit' in w
                   and 'Anlage vor Ort prüfen' in w for w in warnings)
    else:
        assert not any('Manueller Auftrag nicht bestätigt' in w and 'Leistungslimit' in w for w in warnings)
    # Register now agrees, yet actual power still falls short (e.g. physical
    # acceptance). Do not mislabel it as a register mismatch or as effect.
    plant[active] = 1300
    matching(r, sign * 1300, sign * (foreign - 13))
    report_at(c, cfg, r, 313, 50, started=312)
    row = cycle(c, s, cfg, 314)
    assert row['protection_manual_execution_reason'] != 'MANUAL_ACTIVE_LIMIT_MISMATCH'
    assert row['command_effective_w'] == ''
    assert calls(b) == before
    matching(r, sign * 1300, sign * 1287)
    report_at(c, cfg, r, 316, 51, started=315)
    cycle(c, s, cfg, 317)
    assert s.protection_execution_observation.manual.reason != 'MANUAL_ACTIVE_LIMIT_MISMATCH'
    assert calls(b) == before
