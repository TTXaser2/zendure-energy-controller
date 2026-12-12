# SPDX-License-Identifier: AGPL-3.0-or-later
"""M-A: observed opposing flow is diagnostic only; no new input requirement."""
import time
import pytest
from protection_execution import assess_manual_counterflow
from cross_charge import primary_mqtt_context
from tests.test_p0_issued_http_observation import issued, matching, report_at
from tests.test_p0_neutral_observation_span import clock
from web_ui import build_status_view_payload

@pytest.mark.parametrize('mode,ac,primary,expected',[
    ('FIXED_CHARGE',800,-1000,'OPPOSING_FLOW_OBSERVED'),
    ('FIXED_DISCHARGE',-800,1000,'OPPOSING_FLOW_OBSERVED'),
    ('FIXED_CHARGE',-800,1000,'OPPOSING_FLOW_OBSERVED'),
    ('FIXED_DISCHARGE',800,-1000,'OPPOSING_FLOW_OBSERVED'),
    ('FIXED_CHARGE',800,1000,'NO_OPPOSING_FLOW_OBSERVED'),
    ('FIXED_CHARGE',0,-1000,'NO_OPPOSING_FLOW_OBSERVED'),
    ('FIXED_CHARGE',79,-1000,'NO_OPPOSING_FLOW_OBSERVED'),
    ('FIXED_CHARGE',800,-79,'NO_OPPOSING_FLOW_OBSERVED'),
    ('FIXED_CHARGE',None,-1000,'NOT_EVALUABLE'),
    ('FIXED_CHARGE',800,None,'NOT_EVALUABLE'),
    ('FIXED_CHARGE',800,float('nan'),'NOT_EVALUABLE'),
    ('AUTO',800,-1000,'NOT_APPLICABLE'),
    ('STOP_HOLD',800,-1000,'NOT_APPLICABLE')])
def test_observed_power_only(mode,ac,primary,expected):
    assert assess_manual_counterflow(mode,ac,primary,80).status==expected


def configured(target=650, *, native=False):
    c,s,cfg,b,r=issued(target)
    cfg.update(MANUAL_MODE='FIXED_CHARGE' if target>0 else 'FIXED_DISCHARGE',
               MANUAL_FIXED_DISCHARGE_TARGET_SOC=0, SECOND_BATTERY_INTEGRATION_ENABLED=True,
               CROSS_CHARGE_ENABLED=False, SECOND_BATTERY_SOURCE_PROFILE='modbus_template' if native else 'evcc_standard',
               SECOND_BATTERY_DISCHARGE_SIGN=1, CROSS_CHARGE_SIGNIFICANT_W=80,
               SECOND_BATTERY_STALE_TIMEOUT_SECONDS=5)
    matching(r,target,target);report_at(c,cfg,r,104,2,started=103)
    if native:
        cfg.update(SECOND_BATTERY_MODBUS_HOST='test-primary', SECOND_BATTERY_MODBUS_PORT=502, SECOND_BATTERY_MODBUS_UNIT_ID=3)
        s._primary_modbus_generation=1;s.primary_storage_source_type='modbus_tcp';s.primary_storage_source_profile='modbus_template'
        s.primary_storage_template_id='sma_sunny_island';s.primary_storage_endpoint='test-primary:502';s.primary_storage_unit_id=3
        s.sma_battery_power=1000 if target>0 else -1000
        s.last_sma_battery_update_monotonic=104;s.primary_storage_data_available=True
    else:
        with clock(104):
            b._apply_primary_mqtt({'power':1000 if target>0 else -1000},primary_mqtt_context(cfg),1104,'test',104)
    with clock(104):
        s.update_data_validity_model(cfg);c._observe_protection_demand(cfg)
    return c,s,cfg,b

@pytest.mark.parametrize('target,native',[(650,False),(-650,False),(650,True),(-650,True)])
def test_runtime_counterflow_no_dispatch_or_arbitration_change(target,native):
    c,s,cfg,b=configured(target,native=native)
    with clock(104):
        before=b.client.publish.call_count
        c._update_protection_execution_diagnostic(cfg)
        assert b.client.publish.call_count==before
        r=s.protection_execution_observation
        assert r.manual_counterflow.status=='OPPOSING_FLOW_OBSERVED'
        assert r.manual_counterflow.primary_signed_w==(-1000 if target>0 else 1000)
        assert r.manual.status=='AC_FLOW_OBSERVED'
        assert not s.second_battery_data_used_for_control
        snap=s.snapshot();assert snap['protection_execution_observation']['manual_counterflow']['status']=='OPPOSING_FLOW_OBSERVED'
        warnings=build_status_view_payload(cfg,snap,events=[])['system']['warnings']
        assert any('Festmodus: gegenläufige Speicherleistung beobachtet' in w for w in warnings)
    with clock(110):
        c._update_protection_execution_diagnostic(cfg)
        assert s.protection_execution_observation.manual_counterflow.status=='NOT_EVALUABLE'

@pytest.mark.parametrize('fault',['disabled','topic','missing_receipt','future','wrong_profile','mode_change','modbus_endpoint'])
def test_unqualified_primary_or_old_mode_never_claims_counterflow(fault):
    c,s,cfg,b=configured(native=fault=='modbus_endpoint')
    if fault=='disabled':cfg['SECOND_BATTERY_INTEGRATION_ENABLED']=False
    if fault=='topic':cfg['SECOND_BATTERY_EVCC_BASE_TOPIC']='other'
    if fault=='missing_receipt':s._primary_mqtt_receipts.clear()
    if fault=='future':s.last_sma_battery_update_monotonic=105
    if fault=='wrong_profile':s.primary_storage_source_profile='custom'
    if fault=='mode_change':cfg['MANUAL_MODE']='AUTO'
    if fault=='modbus_endpoint':cfg['SECOND_BATTERY_MODBUS_HOST']='another-device'
    with clock(104):
        c._update_protection_execution_diagnostic(cfg)
        assert s.protection_execution_observation.manual_counterflow.status=='NOT_EVALUABLE'


def test_alternative_current_ac_direction_conflict_not_warning():
    from tests.test_v18_3_wp2_integrated_command_transport import send
    c,s,cfg,b=configured()
    with clock(105):
        send(b,'output_home_power',400)
        c._update_protection_execution_diagnostic(cfg)
        assert s.protection_execution_observation.manual_counterflow.status=='NOT_EVALUABLE'

@pytest.mark.parametrize('mode,soc,power,expected',[('FIXED_CHARGE',40,1000,('input',700,False)),('FIXED_DISCHARGE',80,-1000,('output',600,False))])
def test_manual_dispatch_same_with_opposing_or_absent_primary(mode,soc,power,expected):
    from tests.test_operation_priority import base_cfg, fresh_state, make_controller
    sent=[]
    for available in (False,True):
        cfg=base_cfg(MANUAL_MODE=mode,SECOND_BATTERY_INTEGRATION_ENABLED=True,CROSS_CHARGE_ENABLED=True)
        s=fresh_state(soc)
        if available:
            s.sma_battery_power=power;s.last_sma_battery_update_monotonic=time.monotonic()
            s.last_sma_battery_update_epoch=time.time();s.primary_storage_data_available=True
        c,s,b,_=make_controller(cfg,state=s)
        c.run_once(cfg);c.finish_cycle(cfg,time.time())
        assert expected in b.commands
        sent.append(b.commands)
    assert sent[0]==sent[1]
