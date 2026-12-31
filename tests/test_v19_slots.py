# SPDX-License-Identifier: AGPL-3.0-or-later
import hashlib
import uuid
from unittest.mock import patch
import pytest
from tools import program_slots as slots
from operational_events import OperationalEventJournal

OLD, NEW = 'v18.5.0-20261222', 'v19.0.0-20261229'


@pytest.fixture
def tree(tmp_path):
    data = tmp_path / 'data'
    data.mkdir()
    (data/'zendure_controller.instance.lock').touch()
    db = data/'events.sqlite3'
    journal = OperationalEventJournal(lambda:dict(OPERATIONAL_EVENTS_DB_PATH=str(db)), None)
    journal.http_stop_incident('A', False)
    root = tmp_path / 'versions'
    root.mkdir()
    (root/OLD).mkdir()
    slots.select(root, OLD)
    package = tmp_path/'stage'
    package.mkdir()
    src = package/'version.py'
    src.write_text("APP_BUILD_ID='v19.0.0-20261229'\n")
    manifest = package/'V19_0_0_SOURCE_MANIFEST.sha256'
    manifest.write_text(hashlib.sha256(src.read_bytes()).hexdigest()+'  ./version.py\n')
    slots.stage(root, package, NEW, hashlib.sha256(manifest.read_bytes()).hexdigest())
    return root, dict(data=data, db=db, stopped=lambda:True, neutral=lambda:True, schema="V3", prior_schema="V3"), journal


def health(i):
    return dict(instance_owner=dict(active=True, pid=24, since_utc='startup', build_id=NEW),
                mode='STOP_HOLD', build_id=NEW, cycle_errors=0, completed_cycle=i, alive=True)


def test_archive_is_not_a_release(tree):
    root, opts, journal = tree
    path = opts["data"]/".zec_command_continuity.json.session"
    path.touch()
    assert slots.command_history(opts["data"], opts["db"]) == "ACTIVE_OR_UNKNOWN_MARKER"
    key = str(uuid.uuid4())
    path.rename(path.with_name(path.name+".archived-"+key))
    assert slots.command_history(opts["data"], opts["db"]) == "UNPROVEN_RESET"
    journal.record_command_reset(key)
    assert slots.command_history(opts["data"], opts["db"]) == "OPEN_COMMAND"
    journal.record_command_reset(key, complete=True)
    assert slots.command_history(opts["data"], opts["db"]) == "ARCHIVED_RESET"
    journal.http_stop_incident("A", True)
    with pytest.raises(slots.Hold):
        slots.transition(root, NEW, **opts)
    assert slots.current(root) == OLD


@pytest.mark.parametrize('undo',[True,False])
def test_interrupted_switch(tree, undo):
    root, opts, journal = tree
    real = slots.select
    def crash(*args):
        real(*args)
        raise InterruptedError()
    with patch.object(slots,'select',side_effect=crash), pytest.raises(InterruptedError):
        slots.transition(root, NEW, **opts)
    assert slots.current(root) == NEW
    slots.transition(root, NEW, **opts, rollback=undo)
    if undo:
        assert slots.current(root) == OLD
    else:
        with pytest.raises(slots.Hold):
            slots.commit(root,health(1),health(1))
        assert not slots.commit(root,health(1),health(2))["operational_release"]
    assert (root/OLD).is_dir() and (root/NEW).is_dir()


@pytest.mark.parametrize("reason",["schema","lock","evidence","service","db"])
def test_hold(tree,reason):
    root, opts, journal = tree
    if reason=="schema":
        opts['schema']='new'
    if reason=="lock":
        (opts["data"]/'zendure_controller.instance.lock').unlink()
    if reason=="evidence":
        opts["neutral"]=lambda:False
    if reason=="service":
        opts["stopped"]=lambda:False
    if reason=="db":
        opts["db"]=opts["data"]/'missing.db'
    with pytest.raises((slots.Hold,OSError)):
        slots.transition(root, NEW, **opts)
    assert slots.current(root) == OLD


def test_offline_guard(tree, tmp_path):
    from tools.select_command_channel import offline_guard
    _, opts, _ = tree
    cfg = {"MANUAL_MODE": "STOP_HOLD"}
    def verify():
        offline_guard(opts["data"], opts["db"], cfg, tmp_path)
    verify()
    cfg["MANUAL_MODE"] = "AUTO"
    with pytest.raises(ValueError):
        verify()
    cfg["MANUAL_MODE"] = "STOP_HOLD"
    pin = tmp_path / ".zec-evcc-binding"
    pin.write_text("a" * 64)
    pin.chmod(0o600)
    with pytest.raises(ValueError):
        verify()
    pin.write_text("OFF")
    verify()
    (opts["data"] / ".zec_command_continuity.json.smart_activation").touch()
    with pytest.raises(ValueError):
        verify()


@pytest.mark.parametrize("case", ["ok", "changed", "badpid", "stuck", "neutral", "interrupted", "partial_back"])
def test_services(tree, case):
    from tools.hotfix_update import UNITS
    root, opts, _ = tree
    data = opts["data"]
    saved = root/OLD
    saved.rmdir()
    (data/"version.py").write_text(f"APP_BUILD_ID='{OLD}'\n")
    m = data/"V18_5_0_SOURCE_MANIFEST.sha256"
    m.write_text(hashlib.sha256((data/"version.py").read_bytes()).hexdigest()+'  ./version.py\n')
    digest = hashlib.sha256(m.read_bytes()).hexdigest()
    pins = {OLD:digest, NEW:hashlib.sha256((root/NEW/"V19_0_0_SOURCE_MANIFEST.sha256").read_bytes()).hexdigest()}
    slots.retain_installed(root,data,OLD,digest)
    assert sorted(p.name for p in saved.iterdir()) == [m.name,"version.py"]
    class Services:
        route_id = OLD
        active = set(UNITS[:2])
        fault = case
        def state(self,name):
            return dict(active=name in self.active, pid=24 if name in self.active else 0, autostart="enabled")
        def stop(self,names):
            self.active.difference_update(names)
        def start(self,name):
            self.active.add(name)
        def preflight(self,version):
            return version == OLD
        def neutral(self):
            return self.fault != "neutral"
        def route(self,version,previous):
            if self.fault=="interrupted" or self.fault=="partial_back" and version==OLD:
                raise InterruptedError()
            self.route_id = version
        def routed(self,version):
            return version==self.route_id
        def observe(self):
            a,b = health(1),health(1 if self.fault in ("stuck","partial_back") else 2)
            if self.fault=="badpid":
                for sample in (a,b):
                    sample["instance_owner"]["pid"]=25
            return a,b
    host = Services()
    def apply(undo=False):
        return slots.service_transition(root,data,opts['db'],OLD,NEW,pins,host,"V3","V3",rollback=undo)
    if case=="changed":
        (root/NEW/"version.py").write_text("wrong")
    if case!="ok":
        with pytest.raises((slots.Hold,InterruptedError)):
            apply()
        if case in ("changed","neutral"):
            assert slots.current(root)==OLD
            assert bool(host.active)==(case=="changed")
            return
        assert not host.active
        if case=="partial_back":
            with pytest.raises(InterruptedError):
                apply(True)
        host.fault=None
        if case!="interrupted":
            assert apply(True)["phase"]=="REVERTED"
            assert not host.active and host.routed(OLD)
            return
    assert apply()["phase"]=="COMMITTED"
    assert apply()["operational_release"] is False
    assert host.active == set(UNITS[:2]) and host.routed(NEW)
    for problem in ("stuck", "badpid"):
        host.fault = problem
        with pytest.raises(slots.Hold):
            apply()
    host.fault = None
    host.active.remove(UNITS[1])
    with pytest.raises(slots.Hold):
        apply()


def test_service_units_preserve_data_and_resource_limits():
    from pathlib import Path
    from tools.hotfix_update import UNITS
    root = Path(__file__).resolve().parents[1]
    for unit in UNITS:
        text = slots.service_unit(root, unit, Path("/opt/zendure-controller"),Path("/opt/zec-programs")).decode()
        original=(root/"systemd"/unit).read_text()
        assert text.replace("Environment=ZEC_PROGRAM_SLOT=1\n","").replace(
            "-B /opt/zec-programs/current/","/opt/zendure-controller/")==original


@pytest.mark.parametrize("fault", ["ok", "pointer", "unconfirmed", "modified", "partial", "undelivered", "rollback"])
def test_active_program_identity(tmp_path, fault):
    import json
    from tools import deployment_contract as dc
    data = tmp_path / "opt" / "zendure-controller"
    root = data.parent / "zec-programs"
    data.mkdir(parents=True)
    assert dc.active_program_root(data) == data
    pins = {}
    for build in (OLD, NEW):
        directory = root / build
        directory.mkdir(parents=True)
        version = directory / "version.py"
        version.write_text(f"APP_BUILD_ID='{build}'\n")
        manifest = directory / (build.split("-")[0].upper().replace(".","_")+"_SOURCE_MANIFEST.sha256")
        manifest.write_text(hashlib.sha256(version.read_bytes()).hexdigest()+"  ./version.py\n")
        pins[build]=hashlib.sha256(manifest.read_bytes()).hexdigest()
        if build == OLD:
            (data/version.name).write_bytes(version.read_bytes())
            (data/manifest.name).write_bytes(manifest.read_bytes())
    active = OLD if fault=="rollback" else NEW
    slots.select(root, OLD if fault=="pointer" else active)
    tx=dict(previous=OLD,target=NEW,schema="v3",active=active,
            phase="REVERTED" if fault=="rollback" else "COMMITTED")
    if fault=="unconfirmed":
        tx["phase"]="TESTING"
    if fault=="modified":
        (root/NEW/"version.py").write_text("wrong")
    if fault!="partial":
        (root/"transaction.json").write_text(json.dumps(tx))
    plan=dict(schema="v3",previous=OLD,pins=pins,routed=None if fault=="undelivered" else active)
    (root/("services-"+NEW+".json")).write_text(json.dumps(plan))
    if fault in ("ok","rollback"):
        assert dc.active_program_root(data)==(data if fault=="rollback" else root/NEW)
        assert dc.classify_installation(root=str(tmp_path))["identity"]["build_id"]==active
    else:
        with pytest.raises((OSError,ValueError)):
            dc.active_program_root(data)
        assert dc.classify_installation(root=str(tmp_path))["reason"]=="SLOT_IDENTITY_UNCONFIRMED"
