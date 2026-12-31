# SPDX-License-Identifier: AGPL-3.0-or-later
"""Independent power samples and real run_once, bridge, parser and journal."""
from unittest.mock import patch

import pytest

from command_continuity import SmartActivationMarker
from settings_model import command_diagnostics
from tests import test_v1848_command_path as lab


@pytest.fixture
def plant():
    rig = lab.CommandPath()
    try:
        rig.setUp()
        yield rig
    finally:
        rig.doCleanups()


def running(r, charge=False):
    r.seq = 396
    run = r.c.run_once

    def fixed(cfg):
        cfg.update(MANUAL_MODE="FIXED_CHARGE", MANUAL_FIXED_CHARGE_POWER_W=400)
        run(cfg)

    r.device["acMode"] = 1 if charge else 2
    with patch.object(r.c, "run_once", fixed if charge else run):
        r.cycle(112)
        r.device["gridInputPower" if charge else "outputHomePower"] = 399
        r.cycle(115)
        r.cycle(118)
    assert r.posts == [{"inputLimit" if charge else "outputLimit": 400}]
    assert r.s.command_effect_confirmed
    assert r.b.http_writer.last[1] > 53


@pytest.mark.parametrize("charge,stop", [(True, True), (False, True), (False, False)])
def test_stop_after_counter_restart(plant, charge, stop):
    r = plant
    running(r, charge)
    for t, mid in [(121, 42), (124, 44), (127, 50)]:
        r.seq = mid - 1
        r.cycle(t, stop=stop)
        if t < 127:
            assert len(r.posts) == 1
        assert not r.s.command_effect_confirmed
    assert r.posts[1:] == [{"inputLimit" if charge else "outputLimit": 0}]
    # Readback of zero while measured flow continues is not a stop.
    r.seq = 52
    r.cycle(130, stop=True)
    assert not r.s.command_effect_confirmed
    assert "Stopp nicht bestätigt" in command_diagnostics(r.s.snapshot())["issue"]
    r.device.update(outputHomePower=0, gridInputPower=0)
    for t in range(133, 152, 3):
        r.cycle(t, stop=True)
    assert r.s.command_effect_confirmed
    assert len(r.posts) == 2


def lost_activation(r):
    r.device["smartMode"] = 0

    def lost(payload=None):
        if payload and "smartMode" in payload:
            r.posts.append(payload)
            raise TimeoutError()
        return r.wire(payload)

    r.b.http_writer.request = lost
    for t in (112, 115, 118):
        r.cycle(t)
    assert r.posts[0] == {"smartMode": 1}
    assert r.s.has_unresolved_write


def test_unknown_activation_delayed_confirmation_and_explicit_close(plant):
    r = plant
    lost_activation(r)
    r.device["smartMode"] = 1
    for t in (121, 124, 127):
        r.cycle(t, stop=True)
    assert r.s.has_unresolved_write
    assert SmartActivationMarker(r.s.instance_owner_lock_path).load()[0]
    assert "SmartMode 1 stabil" in command_diagnostics(r.s.snapshot())["issue"]
    with lab.clock(128):
        r.c.request_command_reset(r.c.reset_context())
    for t in (130, 133, 136):
        r.cycle(t, stop=True)
    assert not r.s.has_unresolved_write
    assert not r.s.smart_activation_pending
    assert r.posts == [{"smartMode": 1}]


@pytest.mark.parametrize("change", [
    {"smartMode": 0}, {"acMode": 1}, {"gridOffMode": 1}, {"gridOffPower": 5},
    {"outputLimit": 401}, {"inputLimit": 1}, {"gridInputPower": 1},
    {"is_error": 1}, {"dataReady": 0}, {"faultLevel": 2}, {"gridState": 0},
])
def test_changed_context_never_authorizes_a_stop(plant, change):
    r = plant
    running(r)
    r.seq = 41
    r.device.update(change)
    for t in range(121, 145, 3):
        r.cycle(t, stop=True)
    assert r.posts == [{"outputLimit": 400}]
    assert not r.s.command_effect_confirmed


@pytest.mark.parametrize("case", ["missing", "duplicate", "changed", "foreign", "overlap"])
def test_a_gap_cannot_complete_the_stop_window(plant, case):
    r = plant
    running(r)
    r.seq = 41
    r.cycle(121, stop=True)
    if case == "duplicate":
        r.seq -= 1
    elif case == "changed":
        r.device["outputLimit"] = 200
    elif case == "overlap":
        r.b.http_writer.last_direct_end = 124
    report = r.report
    if case == "foreign":
        r.report = lambda changes: dict(report(changes), sn="OTHER")
    r.cycle(124, stop=True, fresh=case != "missing")
    r.report = report
    r.device["outputLimit"] = 400
    r.cycle(127, stop=True)
    assert r.posts == [{"outputLimit": 400}]
    assert not r.s.command_effect_confirmed


def test_preflight_changed_after_qualification(plant):
    r = plant
    running(r)
    r.seq = 41
    r.readback["outputLimit"] = 600
    for t in range(121, 151, 3):
        r.cycle(t, stop=True)
    assert r.posts == [{"outputLimit": 400}]
    assert r.c._unresolved_incident_journal.http_stop_incident("LAB")


def test_stopped_power_is_independent_of_register_and_incident_survives_restart(plant):
    r = plant
    running(r)
    r.seq = 41
    for t in range(121, 145, 3):
        r.cycle(t, stop=True)
    journal = r.c._unresolved_incident_journal
    assert journal.http_stop_incident("LAB") and not journal.http_stop_incident("OTHER")
    assert not r.s.command_effect_confirmed
    r.b.http_writer = lab.LocalWriter(lab.binding(r.cfg))
    r.b.http_writer.request = r.wire
    r.c._sync_stop_incident(startup=True)
    assert r.b.http_writer.stop_pending and not r.b.http_writer.owned_limit
    r.device.update(outputHomePower=0)
    for t in (145, 148, 151):
        r.cycle(t, stop=True)
    assert not journal.http_stop_incident("LAB")
    assert r.posts == [{"outputLimit": 400}, {"outputLimit": 0}]


@pytest.mark.parametrize("case", ["stale", "foreign", "fault", "power", "wrong_id", "late"])
def test_unknown_smart_not_closed_by_bad_evidence(plant, case):
    r = plant
    lost_activation(r)
    r.device["smartMode"] = 1
    if case == "power":
        r.device["outputHomePower"] = 10
    if case == "fault":
        r.device["faultLevel"] = 2
    if case == "late":
        r.c._late_effect_guard_active = True
    if case == "foreign":
        report = r.report
        r.report = lambda changes: dict(report(changes), sn="OTHER")
    for t in (121, 124, 127):
        if case == "wrong_id":
            r.seq = 0
        r.cycle(t, fresh=case != "stale", stop=True)
    assert not r.s.smart_observed_after_unknown
    assert r.s.has_unresolved_write
    assert r.posts == [{"smartMode": 1}]


def test_unowned_active_register_blocks_withdrawal(plant):
    r = plant
    r.b.http_writer.last = (1109, 400)
    r.device.update(outputHomePower=399, outputLimit=400)
    r.seq = 41
    for t in range(112, 142, 3):
        r.cycle(t, stop=True)
    assert not r.posts and r.s.http_stop_pending and not r.s.command_effect_confirmed


def test_recompute_after_neutral_recovery(plant):
    r = plant
    running(r)
    r.seq = 41
    for t in range(121, 133, 3):
        r.cycle(t)
    r.device["outputHomePower"] = 0
    r.cfg["NIGHT_DISCHARGE_POWER_W"] = 275
    for t in (133, 136):
        r.cycle(t)
    assert r.posts == [{"outputLimit": 400}, {"outputLimit": 0}]
    r.cycle(139)
    assert r.posts[-1] == {"outputLimit": 275}


def test_pending_stop_visible_and_blocks_readiness():
    from tests.test_v18_4_4_status_transport_roles import view, build_ready_payload
    cfg, s, p = view(config={"ZENDURE_LOCAL_API_ENABLED": True}, updates={
        "command_transport": "HTTP", "http_stop_pending": True, "instance_owner_active": True,
        "zendure_command_state_source": "Lokale API"})
    assert not build_ready_payload(cfg, s)["checks"]["command_guards"]["ok"]
    assert p["system"]["kind"] == "bad"
    assert p["zendure"]["command_warning_title"] == "Stopp nicht bestätigt"


@pytest.mark.parametrize("role", ["http", "mqtt", "missing", "conflict", "critical"])
def test_optional_mqtt_keeps_history_and_errors(role):
    from tests.test_v18_4_4_status_transport_roles import view
    title = "Historische MQTT-Gruppen"
    _, _, p = view(config={"ZENDURE_LOCAL_API_ENABLED": True}, updates={
        "command_transport": "MQTT" if role == "mqtt" else "HTTP", "instance_owner_active": True,
        "zendure_command_state_source": "Lokale API", "zendure_local_api_latest_attempt_ok": role != "missing",
        "zendure_command_state_complete": role != "conflict"},
        events=[dict(status="open", severity="error" if role == "critical" else "warning",
                     event_type="zendure_telemetry", title=title)] * 7)
    assert (title in str(p["system"]["warnings"])) == (role != "http")
    assert p["diag"]["diagnostic_summary"]["chain"]["mqtt"] != "ok"
