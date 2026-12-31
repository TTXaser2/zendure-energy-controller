# SPDX-License-Identifier: AGPL-3.0-or-later
import pytest
from tools import slot_install as ins


def row(i):
    return dict(sn="LAB", product="solarFlow2400AC+", timestamp=100+i, messageId=i,
        properties=dict(acMode=2, smartMode=0, gridState=1, gridOffMode=2, faultLevel=0,
        is_error=0, dataReady=1, electricLevel=40, inputLimit=0,outputLimit=0,
        outputHomePower=0,gridInputPower=0,gridOffPower=0,outputPackPower=0,packInputPower=0))


@pytest.mark.parametrize("change", ["ok","idle","power","stale","wrong","reversed","mixed","offgrid","bool","charging"])
def test_three_reports_before_switch(change):
    rows=[row(i) for i in (0,3,6)]
    last=rows[-1]
    if change=="idle":
        for r in rows:
            r["properties"]["faultLevel"]=2
    if change=="power":
        last["properties"]["outputHomePower"]=1
    if change=="stale":
        last["timestamp"]=14
    if change=="wrong":
        last["sn"]="OTHER"
    if change=="reversed":
        last["messageId"]=1
    if change=="mixed":
        last["properties"]["smartMode"]=1
    if change=="offgrid":
        last["properties"]["gridOffMode"]=1
    if change=="bool":
        last["properties"]["inputLimit"]=False
    if change=="charging":
        last["properties"]["packInputPower"]=20
    def run():
        return ins.neutral_series(iter(rows).__next__,"LAB",lambda _:None,lambda:106)
    if change in ("idle","ok"):
        assert run()
    else:
        with pytest.raises((ins.Hold,ValueError)):
            run()


@pytest.mark.parametrize("key",["ok","current_mode","command_unresolved_write","http_stop_pending",
                                "command_channel_pending","smart_activation_pending","instance_owner_pid",
                                "command_late_effect_guard_active","command_uncertain_mqtt_active",
                                "command_not_effective_active"])
def test_start_is_not_permission(key):
    s=dict(controller_build_id=ins.OLD,instance_owner_pid=81,instance_owner_active=True,
           current_mode="STOP_HOLD",command_unresolved_write=None,
           command_late_effect_guard_active=False,command_uncertain_mqtt_active=False,
           command_not_effective_active=False,
           settings_runtime=dict(config_health="valid",startup_mode="NORMAL",pending_restart=False))
    if key=="ok":
        ins.check_status(s,81,ins.OLD)
    else:
        s[key]=True
        with pytest.raises(ins.Hold):
            ins.check_status(s,81,ins.OLD)


def test_previous_program_requires_complete_pinned_copy(tmp_path, monkeypatch):
    from tools import regular_field_acceptance as field
    root = tmp_path / "zec-programs"
    old = root / ins.OLD
    old.mkdir(parents=True)
    program = root / ins.NEW
    (old / "version.py").write_text(f"APP_BUILD_ID='{ins.OLD}'\n")
    m = old / "V18_5_0_SOURCE_MANIFEST.sha256"
    m.write_text(ins.digest(old / "version.py") + "  ./version.py\n")
    monkeypatch.setitem(ins.hw.SOURCES, "18.5.0", (ins.OLD, ins.digest(m)))
    monkeypatch.setattr(ins.dc, "active_program_root", lambda _: program)
    r = dict(previous_program=str(old), source=dict(version="18.5.0", build_id=ins.OLD),
             operational_release=False, readiness_acceptance="TECHNICAL_STOP_HOLD")
    assert field._check_previous_program(r, program) == 2
    for changes in (dict(previous_program=str(program)), dict(operational_release=True), dict(source=None)):
        with pytest.raises(ins.Hold):
            field._check_previous_program(dict(r, **changes), program)
    (old / "version.py").write_text("changed")
    with pytest.raises(ins.Hold):
        field._check_previous_program(r, program)


@pytest.mark.parametrize("event", ["off", "missing", "normal", "changed", "foreign", "hold", "invalid"])
def test_update_rechecks_evcc_owner(tmp_path, monkeypatch, event):
    cfg = dict(DEVICE_ID="LAB", ZENDURE_LOCAL_IP="192.168.10.10")
    pin = {"missing": None, "off": "OFF", "invalid": "bad-pin"}.get(event, "a"*64)
    if pin is not None:
        file = tmp_path / ".zec-evcc-binding"
        file.write_text("b"*64 if event == "changed" else pin)
        file.chmod(0o600)
    def sample(target, key):
        assert event in ("normal", "foreign", "hold")
        assert target == ("LAB", "192.168.10.10")
        return ("hold" if event == "hold" else "normal", "c"*64 if event == "foreign" else pin)
    monkeypatch.setattr(ins.evcc, "sample", sample)
    if event in ("off", "missing", "normal"):
        ins.check_interlock(tmp_path, cfg, pin)
    else:
        with pytest.raises(ins.Hold):
            ins.check_interlock(tmp_path, cfg, pin)
