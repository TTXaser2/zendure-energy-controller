# SPDX-License-Identifier: AGPL-3.0-or-later
"""D06/D09: only current, bound safety zero after a restart; never replay."""
from types import SimpleNamespace
from unittest.mock import patch
import pytest
from operational_events import OperationalEventJournal
from tests.test_v18_3_wp2_integrated_command_transport import setup, emit_mqtt, send, accepted_calls, forbid_real_http
from tests.test_p0_neutral_observation_span import clock, samples
from tests.test_p0_issued_http_observation import report_at, matching
from tests.test_p0_unresolved_history import configured, uncertain, rows


def history(tmp_path, *, preferred_http=False):
    c,s,cfg,b=configured(tmp_path); uncertain(c,b)
    with clock(100):
        c2,s2,_,_,b2,r=setup(preferred_http=preferred_http,grid=0)
        cfg2=c2.config_manager.get(); cfg2['OPERATIONAL_EVENTS_DB_PATH']=cfg['OPERATIONAL_EVENTS_DB_PATH']
        b2.config_getter=lambda:cfg2
        c2._initialize_unresolved_history()
    assert s2.has_unresolved_write and s2.command_unresolved_write is None
    return c2,s2,cfg2,b2,r


def zero_calls(b):
    return [(b.topics()['input_limit'],'0',False),(b.topics()['output_limit'],'0',False)]


def test_current_binding_allows_only_zero_then_current_neutral_suppresses(tmp_path):
    c,s,cfg,b,_=history(tmp_path)
    with clock(101): c.update_command_effect_monitor(cfg)
    assert not accepted_calls(b)
    with clock(102): emit_mqtt(b,grid=600,input_limit=600)
    with clock(103):
        c.update_command_effect_monitor(cfg)
        assert c._publish_signed_target(900,reason='NEW')==0
    assert accepted_calls(b)==zero_calls(b)
    samples(b,105)
    with clock(150): samples(b,150); c.update_command_effect_monitor(cfg)
    assert accepted_calls(b)==zero_calls(b)
    assert s.has_unresolved_write and not s.command_effect_confirmed
    assert s.command_unresolved_write is None and len(rows(cfg))==1
    assert 'binding_sha256' not in s.snapshot()['command_unresolved_write']


@pytest.mark.parametrize('key,value',[('DEVICE_ID','different-device'),('MQTT_BROKER','different-broker'),('MQTT_PORT',1884)])
def test_changed_binding_cannot_route_historical_zero(tmp_path,key,value):
    c,s,cfg,b,_=history(tmp_path); cfg[key]=value
    with clock(102): emit_mqtt(b,grid=500,input_limit=500)
    with clock(103): c._publish_neutralization('STOP',force=True)
    assert not accepted_calls(b) and s.has_unresolved_write


def test_retained_or_pre_start_observation_not_identity_proof(tmp_path):
    c,s,cfg,b,_=history(tmp_path)
    with clock(100): emit_mqtt(b,grid=500,input_limit=500)
    with clock(101): c.update_command_effect_monitor(cfg)
    with clock(102): emit_mqtt(b,grid=500,input_limit=500,retained=True)
    with clock(103): c.update_command_effect_monitor(cfg)
    assert not accepted_calls(b)


def test_current_single_bound_mqtt_property_allows_reduction_only(tmp_path):
    c,s,cfg,b,_=history(tmp_path)
    with clock(102): send(b,'input_limit_state',500)
    with clock(103): c.update_command_effect_monitor(cfg)
    assert accepted_calls(b)==zero_calls(b)
    assert s.has_unresolved_write and not s.command_effect_confirmed


@pytest.mark.parametrize('started,expected',[(99,False),(100,False),(None,False),(101,True)])
def test_http_get_must_start_after_history_initialization(tmp_path,started,expected):
    c,s,cfg,b,r=history(tmp_path,preferred_http=True)
    matching(r,650,650)
    report_at(c,cfg,r,102,1,started=started)
    with clock(103): c.update_command_effect_monitor(cfg)
    assert accepted_calls(b)==(zero_calls(b) if expected else [])
    assert s.has_unresolved_write and not s.command_effect_confirmed


def test_multiple_consistent_incidents_can_neutralize(tmp_path):
    c,s,cfg,b,_=history(tmp_path)
    with clock(102): emit_mqtt(b,grid=600,input_limit=600)
    with clock(103):
        b.client.publish.return_value=SimpleNamespace(rc=None)
        c.update_command_effect_monitor(cfg)
    assert len(rows(cfg))==2
    c2,s2,cfg2,b2=configured(tmp_path)
    assert s2.snapshot()['command_unresolved_write']['open_incidents']==2
    with clock(102): emit_mqtt(b2,grid=600,input_limit=600)
    with clock(103): c2.update_command_effect_monitor(cfg2)
    assert accepted_calls(b2)==zero_calls(b2)
    assert s2.has_unresolved_write


def test_disagreeing_history_cannot_route(tmp_path):
    c,s,cfg,b=configured(tmp_path); uncertain(c,b)
    j=OperationalEventJournal(lambda:cfg,s)
    j.persist_unresolved_command_write('other',dict(binding_sha256='0'*64,count=1,multiple_bindings=False))
    c2,s2,cfg2,b2=configured(tmp_path)
    assert not s2.snapshot()['command_unresolved_write']['binding_consistent']
    with clock(102):emit_mqtt(b2,grid=500,input_limit=500)
    with clock(103):c2.update_command_effect_monitor(cfg2)
    assert not accepted_calls(b2) and s2.has_unresolved_write


def test_config_recovery_no_write(tmp_path):
    c,s,cfg,b,_=history(tmp_path)
    with clock(102):emit_mqtt(b,grid=500,input_limit=500)
    with patch.object(c,'_config_control_allowed',return_value=False),clock(103):
        c.update_command_effect_monitor(cfg)
    assert not accepted_calls(b)


def test_configuration_race_before_historical_publish_rejected(tmp_path):
    c,s,cfg,b,_=history(tmp_path)
    with clock(102): emit_mqtt(b,grid=500,input_limit=500)
    original=b.publish_command_receipt
    def changed(*args,**kwargs):
        cfg['DEVICE_ID']='changed-after-qualification'
        return original(*args,**kwargs)
    with patch.object(b,'publish_command_receipt',side_effect=changed),clock(103):
        c.update_command_effect_monitor(cfg)
    assert not accepted_calls(b) and s.has_unresolved_write
    assert s.command_last_dispatch_record.status=='LOCAL_REJECTED'
