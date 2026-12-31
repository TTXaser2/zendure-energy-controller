# SPDX-License-Identifier: AGPL-3.0-or-later
"""Reproduce the observed limits, with explicit alternative device responses."""
import pytest

from tests import test_v1850_evcc as evcc_lab
from tests.test_v1850_evcc import step, lab

rig = evcc_lab.rig


def run_curve(r, key, fault):
    charge = key == "inputLimit"
    power = "gridInputPower" if charge else "outputHomePower"
    r.device["acMode"] = 1 if charge else 2
    run = r.c.run_once

    def request(cfg):
        if cfg["MANUAL_MODE"] != "STOP_HOLD":
            mode = "FIXED_CHARGE" if charge else "FIXED_DISCHARGE"
            cfg["MANUAL_MODE"] = mode
            cfg["MANUAL_" + mode + "_POWER_W"] = 484 if lab.time.monotonic() < 133 else 547
        run(cfg)

    def wire(payload=None):
        if payload == {key: 547}:
            r.wire(payload)
            if fault == "previous":
                r.device[key] = 484
            if fault == "counter":
                r.seq = 1
            if fault not in ("busy", "read_timeout"):
                raise TimeoutError()
        elif payload is None and r.device[key] == 547 and not getattr(wire, "missed", False):
            wire.missed = True
            if fault == "busy":
                return r.report({"dataReady": 0})
            if fault == "read_timeout":
                raise TimeoutError()
            return r.wire()
        else:
            return r.wire(payload)

    r.c.run_once = request
    r.b.http_writer.request = wire
    for t in range(112, 134, 3):
        r.device[power] = r.device[key]
        step(r, t)
    assert r.posts[-2:] == [{key: 484}, {key: 547}]
    r.device[power] = 539 if r.device[key] == 547 else 484
    return power


@pytest.mark.parametrize("key", ["inputLimit", "outputLimit"])
@pytest.mark.parametrize("fault", ["lost", "previous", "counter"])
@pytest.mark.parametrize("manual", [False, True])
def test_one_stop_for_live_ambiguous_limit(rig, key, fault, manual):
    r = rig
    power = run_curve(r, key, fault)
    assert r.s.has_unresolved_write
    for t in (136, 139, 142):
        step(r, t, stop=manual)
        assert not r.s.command_effect_confirmed
        if fault == "counter" and t < 142:
            assert len(r.posts) == 3
    assert r.posts[3:] == [{key: 0}]
    assert r.s.has_unresolved_write and r.s.http_stop_pending
    r.device[power] = 0
    for t in range(145, 180, 3):
        step(r, t, stop=True)
    assert not r.s.http_stop_pending
    assert r.s.has_unresolved_write
    assert r.posts[3:] == [{key: 0}]


@pytest.mark.parametrize("change", ["other", "mode", "preflight", "hold", "stale", "generation", "fault"])
def test_no_foreign_stop(rig, change):
    r = rig
    run_curve(r, "outputLimit", "lost")
    if change == "other":
        r.device.update(outputLimit=590)
    if change == "mode":
        r.device.update(outputLimit=0, outputHomePower=0, acMode=1, inputLimit=547, gridInputPower=539)
    if change == "preflight":
        r.readback.update(outputLimit=600)
    if change == "generation":
        r.b._headunit_generation += 1
    if change == "fault":
        r.device["faultLevel"] = 1
    for t in range(136, 154, 3):
        step(r, t, "hold" if change == "hold" else "normal", fresh=change != "stale")
    assert len(r.posts) == 3 and r.s.has_unresolved_write


@pytest.mark.parametrize("fault", ["busy", "read_timeout"])
def test_transient_read_does_not_repeat_write(rig, fault):
    run_curve(rig, "outputLimit", fault)
    assert not rig.s.has_unresolved_write
    assert len(rig.posts) == 3


def test_lost_first_command_while_power_flows(rig):
    r = rig

    def lost(payload=None):
        answer = r.wire(payload)
        if payload == {"outputLimit": 400}:
            r.device["outputHomePower"] = 398
            raise TimeoutError()
        return answer

    r.b.http_writer.request = lost
    for t in range(112, 137, 3):
        step(r, t)
    assert r.posts == [{"outputLimit": 400}, {"outputLimit": 0}]
    assert r.s.has_unresolved_write and not r.s.command_effect_confirmed


def test_stable_evcc_return_can_stop_before_power_release(rig):
    r = rig
    run_curve(r, "outputLimit", "lost")
    step(r, 136, "hold")
    for t in (139, 142, 145):
        step(r, t)
        assert not r.posts[3:]
    assert r.s.evcc_interlock == "READBACK" and r.s.evcc_readback_reason == "WRITE"
    step(r, 148)
    assert r.posts[3:] == [{"outputLimit": 0}]
    assert r.s.evcc_interlock == "READBACK" and r.s.has_unresolved_write


def test_evcc_retakes_during_final_read(rig):
    r = rig
    run_curve(r, "outputLimit", "lost")
    wire = r.b.http_writer.request

    def change(payload=None):
        if payload is None:
            r.b.evcc.observe("hold", "ok", 135.9)
        return wire(payload)

    r.b.http_writer.request = change
    step(r, 136)
    assert not r.posts[3:]


def test_auto_without_manual_power_override(rig):
    r = rig
    r.cfg["NIGHT_DISCHARGE_ENABLED"] = False
    r.c.shelly.value = 624
    attempted = []

    def lost(payload=None):
        result = r.wire(payload)
        if payload and payload.get("outputLimit") and len(r.posts) == 2:
            attempted.append(payload["outputLimit"])
            r.seq = 1
            raise TimeoutError()
        return result

    r.b.http_writer.request = lost
    for t in range(112, 152, 3):
        r.device["outputHomePower"] = r.device["outputLimit"]
        step(r, t)
        if 127 <= t < 151:
            assert r.s.has_unresolved_write
    assert attempted and len(r.posts) == 3
    assert r.posts[-1] == {"outputLimit": 0} and not r.s.has_unresolved_write
    assert r.device["outputHomePower"] == 0


@pytest.mark.parametrize("fault", ["reset", "missing", "always_missing", "foreign", "bad_soc", "device_fault"])
def test_finish_read_budget_only_on_transient_failure(rig, fault):
    from zen_http_command import ReportRejected
    r = rig
    reads = []

    def wire(payload=None):
        if payload is not None:
            return r.wire(payload)
        reads.append(1)
        row = r.report({})
        if len(reads) == 1 or fault == "always_missing":
            if fault == "reset":
                raise ConnectionResetError()
            if fault == "bad_soc":
                row["properties"]["electricLevel"] = 101
            else:
                del row["properties"]["electricLevel"]
            if fault == "foreign":
                row["sn"] = "FOREIGN"
            if fault == "device_fault":
                row["properties"]["faultLevel"] = 1
        return row

    writer = r.b.http_writer
    writer.request = wire
    with lab.clock(112):
        if fault in ("reset", "missing"):
            writer.write({"outputLimit": 547})
            assert len(reads) == 2
        else:
            with pytest.raises((ReportRejected, KeyError)):
                writer.write({"outputLimit": 547})
            assert len(reads) == (4 if fault == "always_missing" else 1)
    assert r.posts == [{"outputLimit": 547}]


def auto_lost(r):
    r.cfg["NIGHT_DISCHARGE_ENABLED"] = False
    r.c.shelly.value = 624
    def wire(payload=None):
        answer = r.wire(payload)
        if payload and payload.get("outputLimit") and len(r.posts) == 2:
            raise TimeoutError()
        return answer
    r.b.http_writer.request = wire
    for t in range(112, 166, 3):
        r.device["outputHomePower"] = r.device["outputLimit"]
        step(r, t)
        if r.s.has_unresolved_write:
            return t
    pytest.fail("no uncertain write")


@pytest.mark.parametrize("change", ["none", "hold", "stop", "stale", "live", "generation", "fault", "journal"])
def test_auto_resume_after_measured_stop(rig, change):
    r = rig
    start = auto_lost(r)
    old = r.posts[1]
    r.device["outputHomePower"] = r.device["outputLimit"]
    step(r, start + 3)
    assert r.posts[-1] == {"outputLimit": 0}
    r.c.shelly.value = 0
    if change == "generation":
        r.b._headunit_generation += 1
    if change == "journal":
        r.c._unresolved_incident_journal.persist_unresolved_command_write("other", dict(count=1))
    for delta in range(6, 46, 3):
        if change != "live":
            r.device["outputHomePower"] = 0
        if change == "fault":
            r.device["faultLevel"] = 1
        step(r, start+delta, "hold" if change == "hold" and delta < 20 else "normal",
             stop=change == "stop" and delta == 9, fresh=change != "stale")
        if delta < 12 or (change == "hold" and delta < 30):
            assert r.s.has_unresolved_write
    assert old not in r.posts[2:]
    assert not any(p.get("outputLimit", 0) for p in r.posts[2:])
    if change in ("none", "hold"):
        assert not r.s.has_unresolved_write
        assert r.c._unresolved_incident_journal.load_unresolved_command_history() == (None, None)
        assert not r.c._unresolved_continuity_anchor.load()[0]
        r.c.shelly.value = 1210
        for delta in range(48, 69, 3):
            step(r, start+delta)
        assert any(p.get("outputLimit") for p in r.posts[3:])
    else:
        assert r.s.has_unresolved_write


def test_auto_lost_smart_activation(rig):
    r = rig
    r.device["smartMode"] = 0

    def wire(payload=None):
        answer = r.wire(payload)
        if payload and "smartMode" in payload:
            raise TimeoutError()
        return answer

    r.b.http_writer.request = wire
    seen = False
    for t in range(112, 163, 3):
        step(r, t)
        seen |= r.s.has_unresolved_write
    assert seen and not r.s.has_unresolved_write
    assert r.posts.count({"smartMode": 1}) == 1
    assert any(p.get("outputLimit") for p in r.posts)


def test_auto_charge_measured_stop(rig):
    r = rig
    r.cfg["NIGHT_DISCHARGE_ENABLED"] = False
    r.device["acMode"] = 1
    r.c.shelly.value = -1200
    lost = []

    def wire(payload=None):
        answer = r.wire(payload)
        if payload and payload.get("inputLimit") and not lost:
            lost.append(payload)
            raise TimeoutError()
        return answer

    r.b.http_writer.request = wire
    for t in range(112, 181, 3):
        r.device["gridInputPower"] = r.device["inputLimit"]
        step(r, t)
    assert lost and not r.s.has_unresolved_write
    zero = r.posts.index({"inputLimit": 0}, r.posts.index(lost[0]) + 1)
    assert any(p.get("inputLimit") for p in r.posts[zero+1:])
