"""Reconstructed topology, synthetic direction and SOC. No external I/O."""
from unittest.mock import patch
import pytest
import evcc_interlock as e
from settings_model import external_status_message
from tests.test_battery_care_discharge_floor import care_cfg
from tests.test_v1848_command_path import clock
from tests.test_v1850_evcc import rig
from tests.test_v1850_evcc321 import profile, TARGET


def site(reverse=False):
    live, meters = profile()
    live["interval"] = 10
    other = dict(name="lab-other", controllable=True, soc=29, power=0,
                 modes=["charge", "holddischarge", "normal"])
    live["battery"]["devices"].insert(1 if reverse else 0, other)
    return live, meters


@pytest.mark.parametrize("reverse", [True, False])
@pytest.mark.parametrize("fault", ["ok", "missing", "ambiguous", "wrong_id", "capability"])
def test_profile_321_two_controllable_one_numeric_id(reverse, fault):
    live, meters = site(reverse)
    devices = live["battery"]["devices"]
    selected, other = (devices if reverse else devices[::-1])
    token = e.classify(live, meters, TARGET)[1]
    if fault == "ok":
        devices.reverse()
        assert e.classify(live, meters, TARGET) == ("normal", token)
        return
    if fault == "missing":
        devices.remove(selected)
    if fault == "ambiguous":
        other["name"] = selected["name"]
    if fault == "wrong_id":
        other["id"] = selected.pop("id")
    if fault == "capability":
        selected["modes"] = other["modes"]
    with pytest.raises(e.Invalid):
        e.classify(live, meters, TARGET)


def simulate(r, smart, case):
    live, meters = site()
    token = e.classify(live, meters, TARGET)[1]
    reader = e.Reader(TARGET, "")
    r.b.evcc = e.Interlock(TARGET, pin=token)
    care = case != "night"
    if care:
        r.cfg.update({k:v for k,v in care_cfg().items()
                      if k.startswith("BATTERY_CARE_") or k in
                      ("CROSS_CHARGE_ENABLED", "NIGHT_DISCHARGE_ENABLED", "REST_SURPLUS_HARVEST_ENABLED")})
    r.device.update(smartMode=smart, gridOffMode=2, electricLevel=19 if care else 98)
    def get(path, key=""):
        return {e.STATE_PATH:live,e.METER_PATH:meters,e.DIRTY_PATH:False}[path]
    with patch.object(e, "local_get", get):
        for t in range(112, 220, 3):
            live.update(batteryMode="holddischarge" if t<142 or (case=="rehold" and t>=157) else "normal")
            if case!="frozen" and t>=151:
                live["grid"]["power"]=700+(t-151)//10
            if t>=142:
                if case=="recovered":
                    r.device["electricLevel"]=37
                if case=="fault":
                    r.device["faultLevel"]=2
                if case=="at_reserve":
                    r.pre["electricLevel"]=r.readback["electricLevel"]=40
            with clock(t):
                mode, bound = reader.poll()
                r.b.evcc.observe(mode, bound, t-.1)
            r.cycle(t,stop=case=="stop")
            with clock(t):
                if care and t==112:
                    assert "Notladebedarf" in external_status_message(r.s.snapshot())
                    assert r.c._care_grid_episode.active_level==0
                if t<160:
                    assert not r.posts
                if not r.device["inputLimit"]:
                    assert not r.c._care_grid_live_active
            if r.device["inputLimit"]:
                r.device["gridInputPower"]=r.device["inputLimit"]
            if r.device["outputLimit"]:
                r.device["outputHomePower"]=r.device["outputLimit"]
    return r.posts


@pytest.mark.parametrize("smart", [0,1])
@pytest.mark.parametrize("case", ["night","emergency","recovered","stop","rehold","frozen","fault","at_reserve"])
def test_evcc_321_ten_second_handover(rig,smart,case):
    posts=simulate(rig,smart,case)
    if case=="night":
        assert posts==([{"smartMode":1}] if not smart else [])+[{"outputLimit":400}]
    elif case=="emergency":
        assert posts==([{"smartMode":1}] if not smart else [])+[{"acMode":1},{"inputLimit":250}]
    elif case=="at_reserve":
        assert not any(p.get("inputLimit",0)>0 for p in posts)
    else:
        assert not posts


@pytest.mark.parametrize("reason",["HOLDDISCHARGE","READBACK","AUTH","STALE","NORMAL","OFF"])
def test_care_banner_visible_without_warning_menu(rig,reason):
    from web_ui import build_status_view_payload,build_status_page
    snap=rig.s.snapshot()
    snap.update(evcc_interlock=reason,
                protection_demand_observation=dict(care_threshold_need=dict(level="EMERGENCY")))
    cfg=rig.cfg
    payload=build_status_view_payload(cfg,snap)
    visible=reason not in ("NORMAL","OFF")
    assert ("Notladebedarf" in payload["system"]["evcc_care_alert"])==visible
    banner=build_status_page(cfg,snap).split('id="evccCareAlert"',1)[1].split('</div>',1)[0]
    assert ('hidden' not in banner)==visible
    assert ('role="alert"' in banner)
    snap["protection_demand_observation"]=None
    assert not build_status_view_payload(cfg,snap)["system"]["evcc_care_alert"]


@pytest.mark.parametrize("kind",["pending","fault","late","uncertain","mismatch","unresolved","unbound"])
def test_preparation_never_erases_other_guards(rig,kind):
    r=rig
    from tests.test_v1850_evcc import step
    r.device.update(smartMode=0,gridOffMode=2)
    for t in (112,115,118,121,124,127,130):
        step(r,t,stop=True)
    with clock(130):
        r.cfg["MANUAL_MODE"]="AUTO"
        if kind=="pending":r.c._smart_attempt_pending=True
        if kind=="fault":r.s.http_report_issue="REPORT_FORMAT"
        if kind=="late":r.c._late_effect_guard_active=True
        if kind=="uncertain":r.s.command_uncertain_mqtt_active=True
        if kind=="mismatch":r.s.command_not_effective_active=True
        if kind=="unresolved":r.s.command_continuity_arm_failed=True
        if kind=="unbound":r.b.evcc.reject("BINDING")
        assert not r.c._care_evcc_preparation(r.cfg)
        assert not r.posts
