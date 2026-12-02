"""V18.2.0: real snapshot→journal integration regression for Care reserve neutralization."""
from __future__ import annotations
from contextlib import closing

import json
import sqlite3
from pathlib import Path

from operational_events import OperationalEventJournal
from state import ControllerState


def _snapshot(*, confirmed: bool, power: int = 0, valid: bool = True, cycle: int = 1):
    state = ControllerState()
    state.care_completed_cycle_id = cycle
    state.care_policy_valid = True
    state.care_effective_discharge_floor_soc = 20
    state.battery_soc = 20
    state.current_mode = "HOLD"
    state.target_power_limit_reason = "BATTERY_CARE_RESERVE"
    state.command_desired_signed_target_w = 0
    state.command_readback_matches_desired = confirmed
    state.actual_zendure_power_valid = valid
    state.actual_zendure_system_signed_power = power
    state.command_effect_category = (
        "COMMAND_NEUTRALIZATION_CONFIRMED" if confirmed else "COMMAND_NEUTRALIZATION_OBSERVING"
    )
    return state.snapshot()


def test_snapshot_exports_actual_power_under_public_name_only():
    data = _snapshot(confirmed=True)
    assert data["zendure_system_signed_power"] == 0
    assert "actual_zendure_system_signed_power" not in data
    assert data["command_effect_state_category"] == "COMMAND_NEUTRALIZATION_CONFIRMED"
    assert "command_effect_category" not in data


def test_real_snapshot_resolves_request_after_independent_neutrality(tmp_path: Path):
    config = {"OPERATIONAL_EVENTS_DB_PATH": str(tmp_path / "journal.db")}
    journal = OperationalEventJournal(lambda: config, ControllerState())
    with closing(journal._connect()) as conn:
        journal._observe_care_reserve_reached(conn, _snapshot(confirmed=False, power=-600))
        journal._observe_care_reserve_reached(conn, _snapshot(confirmed=True, power=0, cycle=2))
        rows = conn.execute(
            "SELECT status,detail_json FROM operational_events WHERE event_type='battery_care_reserve_reached'"
        ).fetchall()
    assert len(rows) == 1
    assert rows[0][0] == "resolved"
    assert json.loads(rows[0][1])["physical_effect_confirmed"] is True


def test_missing_or_stale_or_nonzero_actual_never_fakes_neutrality(tmp_path: Path):
    config = {"OPERATIONAL_EVENTS_DB_PATH": str(tmp_path / "journal.db")}
    journal = OperationalEventJournal(lambda: config, ControllerState())
    with closing(journal._connect()) as conn:
        journal._observe_care_reserve_reached(conn, _snapshot(confirmed=False, power=-600))
        # All three cases are deliberately insufficient to confirm physical neutrality.
        journal._observe_care_reserve_reached(conn, _snapshot(confirmed=True, valid=False, cycle=2))
        journal._observe_care_reserve_reached(conn, _snapshot(confirmed=True, power=70, cycle=3))
        missing = _snapshot(confirmed=True, cycle=4)
        missing.pop("zendure_system_signed_power")
        journal._observe_care_reserve_reached(conn, missing)
        rows = conn.execute(
            "SELECT status,detail_json FROM operational_events WHERE event_type='battery_care_reserve_reached'"
        ).fetchall()
    assert len(rows) == 1
    assert rows[0][0] == "open"
    assert json.loads(rows[0][1])["physical_effect_confirmed"] is False


def test_info_only_event_shows_blue_but_true_warnings_stay_orange():
    root = Path(__file__).resolve().parents[1]
    js = (root / "static/status_v2.js").read_text()
    css = (root / "static/status_v2.css").read_text()
    assert "(warnings.length||restrictions.length)?'warn'" in js
    assert "(groups.open.length?'info':'ok')" in js
    assert ".zec-status-dot.info{background:var(--zec-blue)" in css
