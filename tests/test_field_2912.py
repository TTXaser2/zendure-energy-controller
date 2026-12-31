# SPDX-License-Identifier: AGPL-3.0-or-later
"""29 Dec 2026. Recreated transitions, not reconstructed device responses."""
from unittest.mock import patch
import pytest
import json
from tests import test_v19_http_recovery as http_fixtures, test_v19_slots as slot_fixtures
from tests.test_v19_http_recovery import lost_activation, lab
from tools import program_slots as slots
from measurement_v4 import _dispatch_measurement_evidence
from zen_http_command import ReportRejected

plant = http_fixtures.plant
tree = slot_fixtures.tree


@pytest.mark.parametrize("field,target,old", [("smartMode",1,0),("outputLimit",101,0),("inputLimit",101,0)])
@pytest.mark.parametrize("misses",[1,2,3,4])
def test_one_post_even_with_old_readback(plant,field,target,old,misses):
    r=plant
    w=r.b.http_writer
    w._activation_off_mode=0
    if field=="inputLimit":
        r.device["acMode"]=1
    replies=[]
    def wire(payload=None):
        if payload is not None:
            return r.wire(payload)
        replies.append(1)
        return r.report({field: old if len(replies)<=misses else target})
    w.request=wire
    with lab.clock(112):
        if misses==4:
            with pytest.raises(ValueError):
                w.write({field:target})
        else:
            w.write({field:target})
    assert r.posts==[{field:target}]
    assert len(replies)==min(4,misses+1)


@pytest.mark.parametrize("problem",["duplicate","reversed","foreign","live","offgrid","fault"])
def test_activation_rejects_bad_evidence(plant,problem):
    r=plant
    w=r.b.http_writer
    w._activation_off_mode=0
    with lab.clock(112):
        w.last=(1112,40)
        a=r.report(dict(smartMode=0))
        b=r.report(dict(smartMode=1))
        a["messageId"]=41
        b["messageId"]=42
        if problem=="duplicate":
            a["messageId"]=40
        elif problem=="reversed":
            a["messageId"]=39
        elif problem=="foreign":
            a["sn"]="wrong"
        else:
            a["properties"][dict(live="outputHomePower",offgrid="gridOffMode",fault="faultLevel")[problem]]=1
        with patch.object(w,"request",side_effect=[None,a,b]) as request:
            if problem=="duplicate":
                w.write({"smartMode":1})
                assert request.call_count==3
            else:
                with pytest.raises(ReportRejected):
                    w.write({"smartMode":1})
                assert request.call_count==2


def test_smart_readback_without_duplicate_activation(plant):
    r=plant
    r.device["smartMode"]=0
    def delayed(payload=None):
        if payload is not None:
            return r.wire(payload)
        if r.posts and not getattr(delayed,'old',False):
            delayed.old=True
            return r.report(dict(smartMode=0))
        return r.wire()
    r.b.http_writer.request=delayed
    for t in (112,115,118):
        r.cycle(t)
    assert r.posts==[{"smartMode":1}]
    assert not r.s.has_unresolved_write
    assert r.w._after_write.is_set()


def test_reset_retains_dispatch_evidence(plant):
    r=plant
    lost_activation(r)
    r.device["smartMode"]=1
    for t in (121,124,127):
        r.cycle(t,stop=True)
    with lab.clock(128):
        r.c.request_command_reset(r.c.reset_context())
    for t in (130,133,136):
        r.cycle(t,stop=True)
    assert not r.s.has_unresolved_write
    with r.s.lock:
        r.s._command_dispatch_since_sample.clear()
    r.cycle(139)
    with r.s.lock:
        count=sum(len(row.accepted_fields) for row in r.s._command_dispatch_since_sample)
        row=r.s._command_dispatch_sample_locked(count)
    sid,truth,serialized=_dispatch_measurement_evidence(row)
    assert len(sid)==32 and truth!="INVALID_EVIDENCE"
    if row["command_dispatch_records"]:
        assert json.loads(serialized)[0]["receipts"]


def test_history_precheck_keeps_service_online(tree):
    root, opts=tree[:2]
    data,db=opts["data"],opts["db"]
    (data/".zec_command_continuity.json.session").touch()
    slots.check_history(data,db,running=True)
    with pytest.raises(slots.Hold):
        slots.check_history(data,db,running=False)
    (data/".zec_command_continuity.json.archive-t5n2xxdd").mkdir()
    with pytest.raises(slots.Hold,match="ACTIVE_OR_UNKNOWN_MARKER"):
        slots.check_history(data,db,running=True)


@pytest.mark.parametrize('change',[{'faultLevel':1},{'inputLimit':300},{'acMode':1},{'gridState':0}])
def test_duplicate_report_cannot_hide_active_conflict(plant,change):
    w=plant.b.http_writer
    with lab.clock(112):
        w.last=(1112,40)
        a=plant.report(change)
        a["messageId"]=40
        with patch.object(w,"request",side_effect=[None,a]) as req:
            with pytest.raises(ReportRejected,match="device fault|readback conflict"):
                w.write({"outputLimit":101})
            assert req.call_count==2


def test_unanswered_limit_then_two_zero_registers_once(plant):
    r=plant
    def lost(payload=None):
        if payload and payload.get("outputLimit",0):
            r.posts.append(payload)
            raise TimeoutError()
        return r.wire(payload)
    r.b.http_writer.request=lost
    for t in range(112,250,3):
        r.cycle(t,stop=t>112)
    assert r.s.has_unresolved_write
    assert r.posts==[{"outputLimit":400},{"inputLimit":0},{"outputLimit":0}]
    assert r.s.command_unresolved_write.first.value==400


def test_window_skips_only_complete_v4_rows(tmp_path):
    import csv
    from datetime import datetime
    from web_ui import _measurement_export_schema, _measurement_export_rows
    names=["schema_version","cycle_index","measurement_time_utc","measurement_epoch_ms","detail"]
    path=tmp_path/"history.csv"
    now=1798557002490
    when=datetime.fromtimestamp(now/1000)
    detail='text'+chr(10)+'4;1;UTC;1798557001000;looks like a row'+chr(10)+'"two"'
    with path.open("w", newline="") as stream:
        writer=csv.writer(stream,delimiter=";")
        writer.writerow(names)
        for i,stamp in enumerate([now-1,now,now,now+1]):
            writer.writerow([4,i,"UTC",stamp,detail if i==2 else "plain"])
    schemas,_=_measurement_export_schema([str(path)])
    rows=list(_measurement_export_rows(schemas,when,when))
    assert [row["detail"] for row in rows]==["plain",detail]
