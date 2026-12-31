"""Contract checks with offline fixtures. No API credentials, EVCC services or hardware."""
import pytest
from unittest.mock import patch
import evcc_interlock as e
from tests.test_v1850_evcc import paired, rig
from tests.test_v1848_command_path import clock

TARGET=("LAB","192.168.10.10")


def profile():
    live,meters=paired()
    live.update(version="0.321.0",gridConfigured=True,interval=30,grid=dict(power=696))
    live["battery"]["devices"][0].update(modes=['normal','charge','holddischarge','discharge'],power=0)
    return live,meters


@pytest.mark.parametrize("wrapper",[True,False])
@pytest.mark.parametrize("mode",["normal","holddischarge","charge","holdcharge","discharge"])
def test_mode_contract(wrapper,mode):
    live,meters=profile()
    live['batteryMode']=mode
    live["battery"]["devices"].insert(0,dict(name='sma',soc=29,controllable=False))
    form=lambda row: {"result":row} if wrapper else row
    assert e.classify(form(live),form(meters),TARGET)[0]==mode


@pytest.mark.parametrize("field,bad",[
    ("version","0.321.1"),("version","0.321.0-beta"),("batteryMode","hold"),
    ("batteryMode","unknown"),("batteryModeExternal","holddischarge"),
    ("batteryModeExternal",False),("id",None),("id",True),
    ("name","foo"),("controllable",1),("controllable",False),("soc",None),("soc",True),
    ("power","0"),("power",True),("power",float("inf")),("serial","other"),
    ("template","other"),("host","host"),("modes",None),("modes",["normal"]),
    ("modes",["normal","holddischarge","charge","charge"]),
    ("modes",["normal","holddischarge","charge","discharge","holdcharge"])])
def test_bad_contract(field,bad):
    live,meters=profile()
    row=live["battery"]["devices"][0]
    obj=live if field in live or field=='batteryModeExternal' else row if field in row else meters[0]['config']
    obj[field]=bad
    with pytest.raises(e.Invalid): e.classify(live,meters,TARGET)


@pytest.mark.parametrize("source",["config","state"])
def test_duplicate_id(source):
    live,meters=profile()
    (meters if source=="config" else live["battery"]["devices"]).append(dict(id=2,name='other'))
    with pytest.raises(e.Invalid,match='ID'):
        e.classify(live,meters,TARGET)


@pytest.mark.parametrize("bad",[True,0,'false',None,dict(result=False,extra=1)])
def test_bad_config(bad):
    live,meters=profile()
    with patch.object(e,"local_get",side_effect=[meters,bad,live]),pytest.raises(e.Invalid):
        e.sample(TARGET,"")


def test_frozen_site():
    live,meters=profile()
    reader=e.Reader(TARGET,"")
    def fixture(path,key=''):
        return {e.METER_PATH:meters,e.DIRTY_PATH:False,e.STATE_PATH:live}[path]
    with patch.object(e,"local_get",fixture):
        for t in (100,103,106):
            with clock(t):
                assert reader.poll()[0]==e.WAIT_CYCLE
        live["grid"]["power"]=697
        for t in range(109,175,3):
            with clock(t):
                assert reader.poll()[0]=="normal"
        with clock(175):
            assert reader.poll()[0]==e.FROZEN


@pytest.mark.parametrize("dirty",[True,False])
def test_recheck_on_transition(dirty):
    live,meters=profile()
    reader=e.Reader(TARGET,"")
    live["batteryMode"]="holddischarge"
    with patch.object(e,"local_get",side_effect=[meters,False,live]),clock(100):
        assert reader.poll()[0]=='holddischarge'
    live["batteryMode"]="normal"
    live['grid']['power']=700
    with patch.object(e,"local_get",side_effect=[live,meters,dirty,live]),clock(103):
        if dirty:
            with pytest.raises(e.Invalid,match='CONFIG_DIRTY'): reader.poll()
        else:
            assert reader.poll()[0]=='normal'


@pytest.mark.parametrize("key",["bad","evcc_"+"x"*29,"evcc_"+"x"*31,"evcc_"+"x"*30+"\n"])
def test_malformed_key_not_sent(key):
    with patch.object(e.http.client,"HTTPConnection") as conn,pytest.raises(e.Invalid,match="AUTH"):
        e.local_get(e.METER_PATH,key)
    conn.assert_not_called()


def old_budget(r):
    digest=r.c._unresolved_binding_digest(r.c._unresolved_write_binding(r.cfg))
    r.c._http_zero_budget_anchor.save({"DISCHARGE":dict(count=3,binding_sha256=digest)})
    with clock(110):
        r.c._initialize_http_zero_budget()


@pytest.mark.parametrize("smart,old",[(0,False),(1,False),(0,True),(1,True)])
def test_field_handover_321(rig,smart,old):
    r=rig
    r.device.update(smartMode=smart,gridOffMode=2,electricLevel=98)
    if old:
        old_budget(r)
    live,meters=profile()
    target=e.identity(r.cfg)
    token=e.classify(live,meters,target)[1]
    reader=e.Reader(target,"")
    r.b.evcc=e.Interlock(target,pin=token)
    def getter(path,key=""):
        return {e.STATE_PATH:live,e.METER_PATH:meters,e.DIRTY_PATH:False}[path]
    with patch.object(e,"local_get",getter):
        for t in range(112,318,3):
            live['batteryMode']="holddischarge" if t<142 else "normal"
            if t>=154:
                live['grid']['power']=700+(t-154)//30
            with clock(t):
                mode,pin=reader.poll()
                r.b.evcc.observe(mode,pin,t-.2)
            r.cycle(t)
            if 142<=t<154:
                assert r.s.evcc_interlock=="WAIT_CYCLE"
            if t<=160:
                assert not r.posts
            if r.device["outputLimit"]:
                r.device['outputHomePower']=r.device['outputLimit']
    assert r.posts==([{"smartMode":1}] if smart==0 else [])+[{"outputLimit":400}]
    assert r.s.command_lifecycle_state=="ACTIVE_EFFECTIVE"


@pytest.mark.parametrize("fault",["api","binding","slow","timegap","othermode","stale",
                                   "restart","regression","unbound_wait","frozen"])
def test_discontinuity_never_renews_a_spent_slot(rig,fault):
    r=rig
    old_budget(r)
    for t in range(112,322,3):
        with clock(t):
            g=r.b.evcc
            if t==112:
                g.observe("holddischarge","ok",t-.2)
            elif t==115:
                g.observe(e.WAIT_CYCLE,"ok",t-.2)
            elif t==118:
                if fault=="api":g.reject("API")
                if fault=="binding":g.observe("normal","other",t-.2)
                if fault=="slow":g.observe("normal","ok",t-2.1)
                if fault=="othermode":g.observe("charge","ok",t-.2)
                if fault=="stale":g.reject("STALE")
                if fault=="restart":r.b.evcc=e.Interlock(TARGET,pin="ok")
                if fault=="regression":g.observe("normal","ok",114.8)
                if fault=="unbound_wait":g.observe(e.WAIT_CYCLE,"unknown",t-.2)
                if fault=="frozen":g.observe(e.FROZEN,"ok",t-.2)
                # timegap skips the sample. The next one must break continuity.
            else:
                g.observe("normal","ok",t-.2)
        r.cycle(t)
    assert r.s.evcc_interlock=="NORMAL"
    assert not r.posts
    assert r.s.command_resync_suppressed_reason=="COMMAND_RECOVERY_WAIT_CHANGE"


def test_recovery_proof_consumed_once_only():
    g=e.Interlock(TARGET,pin="ok")
    for t,m in [(112,"holddischarge"),(115,e.WAIT_CYCLE),(118,"normal"),
                (121,"normal"),(124,"normal")]:
        with clock(t):
            g.observe(m,"ok",t-.2)
    with clock(124):
        assert not g.confirm(g.generation-1)
        assert g.confirm(g.generation)
        assert not g.confirm(g.generation)


@pytest.mark.parametrize("reason,word", [
    ("OFF", ""), ("NORMAL", ""), ("AUTH", "Zugriff"), ("HOLDDISCHARGE", "Entladung"),
    ("WAIT_CYCLE", "Messzyklus"), ("CYCLE_STALE", "Fortschritt"), ("READBACK", "neutrale"),
    ("STABILIZING", "Normalbetrieb"), ("UNTRUSTED", "Übergabe")])
def test_evcc_diagnostics(reason, word):
    from settings_model import command_diagnostics
    from battery_care_policy import CareNeedLevel
    s = dict(evcc_interlock=reason)
    d = command_diagnostics(s)["evcc_detail"]
    assert bool(d) == bool(word) and word in d and "UNTRUSTED" not in d
    assert "Notladebedarf" not in d
    for key in ("care_episode_need", "care_threshold_need"):
        s["protection_demand_observation"] = {key:dict(level=CareNeedLevel.EMERGENCY)}
        d = command_diagnostics(s)["evcc_detail"]
        assert ("Notladebedarf" in d) == bool(word)
