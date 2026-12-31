# SPDX-License-Identifier: AGPL-3.0-or-later
"""Synthetic local HTTP and controller, no physical access."""
import asyncio
import json
from unittest.mock import patch
from pathlib import Path
import pytest
import evcc_interlock as e
from tests import test_v1848_command_path as lab


def paired():
    return (dict(version="0.320.0",batteryMode="normal",batteryDischargeControl=True,
                 battery=dict(devices=[dict(name="db:2",id=2,soc=98,controllable=True)])),
            [dict(name="db:2",id=2,type="template",config=dict(
                template="zendure-solarflow-battery",serial="LAB",host="192.168.10.10"))])


@pytest.fixture
def rig():
    r=lab.CommandPath()
    try:
        r.setUp()
        r.b.evcc=e.Interlock(e.identity(r.cfg),pin="ok")
        yield r
    finally:
        r.doCleanups()


def step(r,t,mode="normal",**options):
    with lab.clock(t):
        r.b.evcc.observe(mode,"ok",t-0.2)
    r.cycle(t,**options)


@pytest.mark.parametrize("wrapper",[True,False])
@pytest.mark.parametrize("mode",e.MODES)
def test_bound(wrapper,mode):
    a,b=paired()
    a["batteryMode"]=mode
    a["battery"]["devices"].insert(0,dict(name="sma",controllable=False,soc=29))
    form=lambda x: {"result":x} if wrapper else x
    assert e.classify(form(a),form(b),("LAB","192.168.10.10"))[0]==mode


@pytest.mark.parametrize("field,bad",[
    ("version","0.321.1"),("version",None),("batteryMode",""),("batteryMode","NORMAL"),
    ("batteryMode","unknown"),("batteryMode",None),("id",1),("id",True),
    ("name","sma"),("controllable",1),("controllable",False),("soc",None),("soc",True),
    ("soc",-1),("soc",101),("host","192.168.1.1"),("serial","other"),("template","custom")])
def test_unbound(field,bad):
    a,b=paired()
    for d in (a,b[0]["config"],a["battery"]["devices"][0]):
        if field in d:
            d[field]=bad
            break
    with pytest.raises(e.Invalid):
        e.classify(a,b,("LAB","192.168.10.10"))


@pytest.mark.parametrize("which",range(4))
def test_ambiguous(which):
    a,b=paired()
    if which==0:b*=2
    if which==1:a["battery"]["devices"]*=2
    if which==2:a["result"]=dict(a)
    if which==3:b.clear()
    with pytest.raises(e.Invalid):
        e.classify(a,b,("LAB","192.168.10.10"))


@pytest.mark.parametrize("mode",["hold","holddischarge","charge","holdcharge","discharge","invalid"])
def test_hold_then_night(rig,mode):
    r=rig
    for t in range(112,142,3):
        step(r,t,mode)
    assert not r.posts
    assert r.s.current_mode=="NIGHT_DISCHARGE"
    assert not r.s.command_not_effective_active
    for t in (142,145,148):
        step(r,t)
        assert not r.posts
    step(r,151)
    assert r.posts==[{"outputLimit":400}]
    r.device["outputHomePower"]=400
    step(r,154)
    assert r.s.command_lifecycle_state=="ACTIVE_EFFECTIVE"


@pytest.mark.parametrize("off",[0,2])
def test_normal_resets_smart(rig,off):
    r=rig
    step(r,112,"holddischarge")
    r.device.update(smartMode=0,gridOffMode=off)
    for t in range(115,133,3):
        step(r,t)
    assert r.posts==[{"smartMode":1}]
    for t in range(133,148,3):
        step(r,t)
    assert r.posts==[{"smartMode":1},{"outputLimit":400}]


@pytest.mark.parametrize("field,value",[
    ("gridOffPower",1),("gridOffMode",1),("gridOffMode",True),("gridOffMode",3),
    ("outputHomePower",20),("gridInputPower",1),("packInputPower",10),("gridState",0),
    ("outputLimit",1),("inputLimit",1),("faultLevel",2),("is_error",1)])
def test_refuse_activation(rig,field,value):
    r=rig
    r.device.update(smartMode=0,gridOffMode=2)
    r.device[field]=value
    for t in range(112,160,3):
        step(r,t)
    assert not r.posts


def test_veto_during_last_read(rig):
    r=rig
    def race(payload=None):
        if payload is None:r.b.evcc.reject("HOLD")
        return r.wire(payload)
    r.b.http_writer.request=race
    for t in range(112,124,3):
        step(r,t)
    assert not r.posts


def test_stale_after_active(rig):
    r=rig
    for t in range(112,124,3): step(r,t)
    assert r.posts==[{"outputLimit":400}]
    r.cycle(128)
    assert r.s.evcc_interlock=="STALE"
    assert {"outputLimit":0} in r.posts
    for t in range(131,146,3): step(r,t,"hold")
    assert all(list(p.values())==[0] for p in r.posts[1:])


def test_no_release_on_stale_device(rig):
    for t in range(112,151,3): step(rig,t,fresh=False)
    assert not rig.posts


def test_older_budget_needs_real_transition(rig):
    r=rig
    digest=r.c._unresolved_binding_digest(r.c._unresolved_write_binding(r.cfg))
    r.c._http_zero_budget_anchor.save({"DISCHARGE":dict(count=3,binding_sha256=digest)})
    with lab.clock(110): r.c._initialize_http_zero_budget()
    for t in range(112,310,3):step(r,t)
    assert r.posts==[]
    step(r,310,"holddischarge")
    for t in range(313,334,3):step(r,t)
    assert r.posts==[{"outputLimit":400}]


def test_disable_quiet(tmp_path):
    with patch.object(e,"local_get",side_effect=AssertionError()):
        assert e.configured({},tmp_path) is None
        e.save_pin(tmp_path,"OFF")
        assert e.configured({},tmp_path) is None


def test_root_errors():
    for raw in [b'{"batteryMode":"normal","batteryMode":"hold"}',b'{"x":NaN}']:
        with pytest.raises(e.Invalid): e.decode(raw)


def test_preview_only_stop(rig,tmp_path):
    from tests.test_v12_11_2_rc20_settings_ui import endpoint, request
    from web_ui import create_app
    r=rig
    manager=r.c.config_manager
    manager.path=tmp_path/"config.json"
    app=create_app(manager,r.s,command_owner=r.c)
    def post(step,data,csrf="a"*32):
        path="/admin/evcc/{step}"
        return asyncio.run(endpoint(app,path,"POST")(step,request(path,method="POST",body=data,csrf=csrf)))
    with lab.clock(110),patch.object(Path,"home",return_value=tmp_path):
        assert post("preview",dict(enable=False),"").status_code==403
        p=post("preview",dict(enable=False))
        assert p.status_code==200,p.body
        token=json.loads(p.body)["action_token"]
        data=dict(action_token=token,confirmation="EVCC_BINDING")
        assert post("commit",data).status_code==202
        assert post("commit",data).status_code==409
        r.cycle(112,stop=True)
        assert r.b.evcc is None
        assert not r.posts


def test_repeated_hold_is_one_change(rig):
    gate=rig.b.evcc
    step(rig,112,"hold")
    first=gate.generation
    with lab.clock(114):
        gate.observe("hold","ok",113.9)
        assert gate.generation==first
        gate.reject("API")
        assert gate.generation!=first


@pytest.mark.parametrize("kind",["mode","symlink","empty","invalid","badkey"])
def test_corrupt_pairing_is_a_veto(tmp_path,kind):
    path=tmp_path/".zec-evcc-binding"
    e.save_pin(tmp_path,"a"*64)
    if kind=="mode":path.chmod(0o644)
    if kind=="symlink":
        path.unlink()
        path.symlink_to(tmp_path/"broken")
    if kind=="empty":path.write_bytes(b"")
    if kind=="invalid":path.write_bytes(b"x")
    if kind=="badkey":(tmp_path/".zec-evcc-key").write_bytes(b"\xff")
    cfg=dict(DEVICE_ID="a",ZENDURE_LOCAL_IP="b")
    gate=e.configured(cfg,tmp_path)
    gate.start()
    assert gate.status(cfg)[0]=="BINDING_ERROR"
    assert not gate.permits(cfg,gate.generation)
    gate.close()


def test_manual_fixed_handover(rig):
    r=rig
    run=r.c.run_once
    def manual(cfg):
        cfg.update(MANUAL_MODE="FIXED_DISCHARGE",MANUAL_FIXED_DISCHARGE_POWER_W=1000,
                   MANUAL_FIXED_DISCHARGE_TARGET_SOC=20)
        run(cfg)
    with patch.object(r.c,"run_once",manual):
        for t in range(112,142,3): step(r,t,"holddischarge")
        assert r.s.current_mode=="MANUAL_FIXED_DISCHARGE"
        assert not r.posts
        for t in range(142,181,3):
            step(r,t)
            r.device["outputHomePower"]=r.device["outputLimit"]
        assert r.posts[0]=={"outputLimit":400}
        assert r.posts[-1]=={"outputLimit":1000}


def test_required_neutralization_never_suppressed(rig):
    step(rig,112,"hold")
    with patch.object(rig.c,"_publish_neutralization") as neutral,lab.clock(113):
        rig.c._publish_signed_target(-700,force=True)
        neutral.assert_not_called()
        rig.c._publish_signed_target(0,force_zero=True,reason="SAFETY")
        neutral.assert_called_once_with("SAFETY",force=False)


def test_dropped_sample_does_not_restore_permit(rig):
    for t in (112,115,118,121): step(rig,t)
    g=rig.b.evcc
    old=g.generation
    with lab.clock(122):
        assert g.permits(rig.cfg,old)
        g.reject("API")
        assert not g.permits(rig.cfg,old)
    for t in (125,128,131):
        with lab.clock(t):
            g.observe("normal","ok",t-0.1)
            assert not g.permits(rig.cfg,old)
    assert g.reason=="READBACK"


@pytest.mark.parametrize("code",[301,302,307,308,401,403,500])
def test_local_status_never_redirects_or_retries(code):
    with patch.object(e.http.client,"HTTPConnection") as factory:
        c=factory.return_value
        c.getresponse.return_value.status=code
        with pytest.raises(e.Invalid):
            e.local_get("/api/state")
        factory.assert_called_once_with("127.0.0.1",7070,timeout=1.0)
        assert c.request.call_count==1 and c.request.call_args.args[0]=="GET"
        c.close.assert_called_once()
