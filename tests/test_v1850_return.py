"""Owner-loop regression, no device writes. Times in seconds, device reports synthetic."""
import pytest
from unittest.mock import patch
from command_continuity import SmartActivationMarker
from tests.test_v1850_evcc import rig, step
from settings_model import external_status_message


def test_hold_after_durable_reservation_before_post(rig):
    r = rig
    r.device.update(smartMode=0,gridOffMode=2)
    original = SmartActivationMarker.record_open
    def race(marker, binding):
        result = original(marker, binding)
        r.b.evcc.reject("HOLDDISCHARGE")
        return result
    with patch.object(SmartActivationMarker, "record_open", race):
        for t in range(112, 145, 3):
            step(r,t)
            if r.s.http_command_status == "SMART_CANCELLED_BEFORE_SEND":
                break
    assert not r.posts and r.s.http_command_status == "SMART_CANCELLED_BEFORE_SEND"
    assert not SmartActivationMarker(r.s.instance_owner_lock_path).load()[0]
    for t in range(145, 160, 3):
        step(r,t,"holddischarge")
    assert not r.posts
    for t in range(160, 250, 3):
        step(r,t)
        if r.device["outputLimit"]:
            break
    assert r.posts == [{"smartMode":1},{"outputLimit":400}]


def test_uncertain_smart_never_rearmed_on_return(rig):
    r=rig
    r.device.update(smartMode=0,gridOffMode=2)
    def lost(payload=None):
        if payload:
            r.posts.append(payload)
            raise TimeoutError()
        return r.wire()
    r.b.http_writer.request=lost
    for t in range(112,226,3):
        step(r,t,"holddischarge" if 142<t<160 else "normal")
    assert len(r.posts)==1 and SmartActivationMarker(r.s.instance_owner_lock_path).load()[0]


@pytest.mark.parametrize("prop,value,reason", [
    ("dataReady",0,"REPORT"),("gridOffMode",1,"OFFGRID"),("gridOffMode",3,"OFFGRID"),
    ("faultLevel",2,"DEVICE"),("packInputPower",10,"NEUTRAL")])
@pytest.mark.parametrize("smart",[0,1])
def test_bad_return_then_recovery(rig,prop,value,reason,smart):
    r=rig
    step(r,112,"holddischarge")
    r.device.update(smartMode=smart,gridOffMode=2)
    prior=r.device[prop]
    r.device[prop]=value
    for t in range(115,145,3):
        step(r,t)
    assert not r.posts and r.s.evcc_interlock=="READBACK"
    assert r.s.snapshot()["evcc_readback_reason"]==reason
    assert "ZEC-Leistung ausgesetzt" in external_status_message(r.s.snapshot())
    r.device[prop]=prior
    for t in range(145,205,3):
        step(r,t)
        if r.device["outputLimit"]:
            break
    assert r.s.evcc_readback_reason==""
    assert r.posts==([{"smartMode":1}] if not smart else [])+[{"outputLimit":400}]


def test_300_polls_hold_without_complete_device_evidence(rig):
    r=rig
    for offset in range(0,600,2):
        r.device.update(smartMode=int(24<=offset<181),gridOffMode=2)
        step(r,112+offset,"holddischarge" if 24<=offset<181 else "normal",fresh=False,stop=True)
    assert r.s.evcc_interlock=="READBACK" and r.s.evcc_readback_reason
    for t in range(712,730,3):
        step(r,t,stop=True)
    assert r.s.evcc_interlock=="NORMAL"
    # Even successful GETs cannot confer authority over an unowned register.
    assert r.posts == []


@pytest.mark.parametrize("mode",["hold","holddischarge","charge","discharge"])
def test_late_active_limit_during_hold(rig,mode):
    r=rig
    for t in range(112,124,3):
        step(r,t)
    assert r.posts==[{"outputLimit":400}]
    for t in range(124,175,3):
        if t in (124,136):
            r.device.update(outputHomePower=400,outputLimit=400)
        if t in (130,148):
            r.device.update(outputHomePower=0,outputLimit=0)
        step(r,t,mode)
        if t in (124,136):
            assert not r.s.command_effect_confirmed
        if t in (133,139,145,151):
            assert not r.s.command_effect_confirmed
            assert r.s.http_stop_pending
        if t == 172:
            assert r.s.command_effect_confirmed
    assert r.posts[1:]==[{"outputLimit":0}]
    assert all(list(p.values())==[0] for p in r.posts[1:])
    for t in range(175,193,3):
        step(r,t,stop=True)
    assert r.s.evcc_interlock=="NORMAL"
    assert not any(sum(p.values()) for p in r.posts[1:])


@pytest.mark.parametrize("fault",["start","hold","stale","error"])
def test_inflight_rejected_or_neutralized(rig,fault):
    r=rig
    def in_flight(payload=None):
        if payload and payload.get("outputLimit")==400:
            r.b.evcc.reject(fault.upper())
        return r.wire(payload)
    r.b.http_writer.request=in_flight
    for t in range(112,124,3):
        step(r,t)
    for t in range(124,169,3):
        step(r,t,"holddischarge")
    assert r.posts==[{"outputLimit":400},{"outputLimit":0}]
    assert not any(sum(p.values()) for p in r.posts[1:])


@pytest.mark.parametrize("v",["absent","OFF"])
def test_no_implicit_poll_or_override(rig,tmp_path,v):
    import evcc_interlock as e
    r=rig
    if v=="OFF":
        e.save_pin(tmp_path,v)
    with patch.object(e,"local_get",side_effect=AssertionError):
        r.b.evcc=e.configured(r.cfg,tmp_path)
        assert r.b.evcc is None
        r.cycle(112)
        assert r.posts==[{"outputLimit":400}]
        assert external_status_message(r.s.snapshot())==""


def test_field_restart_no_permission_until_clear(rig):
    r=rig
    r.b.http_writer.last=(1109,45000)
    r.device.update(smartMode=0,gridOffMode=2,faultLevel=2,solarInputPower=0)
    for t,mid in [(112,42),(118,44),(124,50),(130,53)]:
        r.seq=mid-1
        step(r,t,"holddischarge",stop=True)
        if t<124:
            assert r.s.http_report_issue=="SEQUENCE_PENDING"
        else:
            assert r.s.zendure_local_api_snapshot_valid and r.s.soc_valid
            assert not r.s.http_report_issue and r.s.http_device_issue=="FAULT_2_IDLE"
            assert r.s.zendure_command_smart_mode==0 and r.s.zendure_grid_off_mode==2
    for t in range(133,166,3):
        step(r,t)
    assert not r.posts and r.s.evcc_readback_reason=="DEVICE"
    assert "faultLevel 2" in external_status_message(r.s.snapshot())
    r.device["faultLevel"]=0
    for t in range(166,214,3):
        step(r,t)
        if r.device["outputLimit"]:
            break
    assert not r.s.http_device_issue
    assert r.posts==[{"smartMode":1},{"outputLimit":400}]


@pytest.mark.parametrize("prop,value",[
    ("outputHomePower",1),("gridInputPower",1),("inputLimit",1),("outputLimit",1),
    ("gridState",0),("gridOffMode",True),("gridOffMode",1),("gridOffPower",1),
    ("outputPackPower",1),("packInputPower",None),("is_error",1),("dataReady",0),
    ("faultLevel",3),("faultLevel","2"),("gridOffPower",False)])
def test_bad_idle_never_reanchors(rig,prop,value):
    r=rig
    r.b.http_writer.last=(1109,45000)
    r.device.update(smartMode=0,gridOffMode=2,faultLevel=2)
    r.device[prop]=value
    for t in range(112,142,3):
        step(r,t,stop=True)
    assert not r.posts and r.b.http_writer.last==(1109,45000)
    assert not r.s.zendure_local_api_snapshot_valid


@pytest.mark.parametrize("smart",[0,1])
def test_fault_locks_even_without_evcc(rig,smart):
    r=rig
    r.b.evcc=None
    r.device.update(smartMode=smart,gridOffMode=2,faultLevel=2)
    for t in range(112,160,3):
        r.cycle(t)
    assert not r.posts and r.s.soc_valid and r.s.http_device_issue=="FAULT_2_IDLE"


@pytest.mark.parametrize("issue,second,expected",[
    ("FAULT_2_IDLE","FAULT_2_IDLE",True),("DEVICE_FAULT","DEVICE_FAULT",False),
    ("FAULT_2_IDLE","",False),("","DEVICE_FAULT",False)])
def test_standby_device_interlock(issue,second,expected):
    from tests.test_v1849_stabilization import standby,gate
    r,s=standby()
    r["checks"]["command_guards"]["http_device_issue"]=issue
    s["http_device_issue"]=second
    assert gate._neutral_http_exception(r,s) is expected
    assert not r["ready"] and not r["protection"]["http_write_authorized"]


def test_add_veto_when_idle_but_never_disconnect_or_enable(rig,tmp_path):
    import evcc_interlock as e
    from tests.test_v1848_command_path import clock
    from pathlib import Path
    from tests.test_v1850_evcc321 import profile
    r=rig
    r.b.evcc=None
    r.device.update(smartMode=0,gridOffMode=2,faultLevel=2)
    live,meters=profile()
    pin=e.classify(live,meters,e.identity(r.cfg))[1]
    with patch.object(Path,"home",return_value=tmp_path),patch.object(e.Interlock,"start"):
        r.cycle(112,stop=True)
        with clock(112):
            ctx=r.c.evcc_context()
            with pytest.raises(ValueError):
                r.c.request_evcc_change(ctx,"OFF")
            r.c.request_evcc_change(ctx,pin)
        r.cycle(115,stop=True)
        assert e.private_file(tmp_path/".zec-evcc-binding")==pin
        with clock(115):
            with pytest.raises(ValueError):
                r.c.evcc_context()
        assert r.s.current_mode=="STOP_HOLD" and not r.posts
        assert not r.c._smart_evidence(r.cfg)


@pytest.mark.parametrize("version",["0.320.0","0.321.1","0.321.0-alpha",None])
def test_real_reader_version_fence(version):
    import evcc_interlock as e
    from tests.test_v1850_evcc321 import profile,TARGET
    live,meters=profile()
    def get(path,key=""):
        return {e.STATE_PATH:live,e.METER_PATH:meters,e.DIRTY_PATH:False}[path]
    with patch.object(e,"local_get",get):
        reader=e.Reader(TARGET,"")
        reader.poll()
        live["version"]=version
        with pytest.raises(e.Invalid,match="VERSION"):
            reader.poll()
        with pytest.raises(e.Invalid,match="VERSION"):
            e.sample(TARGET,"")
