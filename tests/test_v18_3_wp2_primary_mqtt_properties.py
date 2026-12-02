# SPDX-License-Identifier: AGPL-3.0-or-later
"""CP88 independent primary-storage MQTT property observations."""
from types import SimpleNamespace
from unittest.mock import patch
import pytest
from config_manager import DEFAULT_CONFIG
from cross_charge import parse_second_battery_value
from live_status import build_live_status
from tests.test_v18_3_wp2_mqtt_live_admission import bridge_for, send
from tests.test_operation_priority import make_controller
from tests.test_v18_3_wp2_primary_clock import set_primary


def setup(profile='evcc_standard', **overrides):
    cfg = dict(DEFAULT_CONFIG, DEVICE_ID='SYNTHETIC-HEADUNIT',
               SECOND_BATTERY_INTEGRATION_ENABLED=True,
               SECOND_BATTERY_SOURCE_PROFILE=profile,
               SECOND_BATTERY_STALE_TIMEOUT_SECONDS=30,
               CROSS_CHARGE_ENABLED=True)
    cfg.update(overrides)
    return bridge_for(cfg=cfg)


def test_optional_properties_do_not_create_power_observation():
    b,s,cfg=setup()
    send(b,'second_battery_soc',80,at=100)
    send(b,'second_battery_capacity',12,at=101)
    with patch('state.time.monotonic',return_value=102):
        s.update_data_validity_model(cfg)
        assert not s.primary_storage_data_available
        assert not s.second_battery_data_valid
        assert s.primary_observation_age() is None
        assert s.primary_property_age('soc')==2
        assert s.primary_property_age('capacity')==1
        live=build_live_status(cfg,s)['primary']
        assert live['soc_fresh'] and not live['fresh']


@pytest.mark.parametrize('kind,value',[('soc',99),('capacity',15)])
def test_optional_updates_never_extend_power(kind,value):
    b,s,cfg=setup(); send(b,'second_battery_power',-200,at=100)
    send(b,'second_battery_'+kind,value,at=131)
    with patch('state.time.monotonic',return_value=131):
        s.update_data_validity_model(cfg)
        assert s.primary_observation_age()==31
        assert s.primary_storage_last_success_monotonic==100
        assert not s.second_battery_data_valid
        assert not build_live_status(cfg,s)['primary']['fresh']
        assert s.observation_sample_token('primary')=='mono:'+float(100).hex()


def test_power_only_custom_profile_remains_valid():
    b,s,cfg=setup('custom',SECOND_BATTERY_POWER_TOPIC='synthetic/power',SECOND_BATTERY_SOC_TOPIC='',SECOND_BATTERY_CAPACITY_TOPIC='')
    send(b,'second_battery_power',500,at=100)
    c,s,_,_=make_controller(cfg,state=s)
    with patch('state.time.monotonic',return_value=130):
        s.update_data_validity_model(cfg)
        assert c.second_battery_data_is_fresh(cfg)
        assert s.second_battery_data_valid
        assert not build_live_status(cfg,s)['primary']['soc_fresh']


def test_new_power_does_not_extend_soc_or_capacity():
    b,s,cfg=setup(); send(b,'second_battery_soc',99,at=100); send(b,'second_battery_capacity',12,at=100)
    send(b,'second_battery_power',500,at=131)
    c,s,_,_=make_controller(cfg,state=s)
    with patch('state.time.monotonic',return_value=131):
        s.update_data_validity_model(cfg)
        assert s.second_battery_data_valid
        assert s.primary_property_value('soc',30) is None
        assert s.primary_property_value('capacity',30) is None
        assert not build_live_status(cfg,s)['primary']['soc_fresh']
        c._update_harvest_capacity_diagnostics(cfg)
        assert s.primary_remaining_capacity_kwh is None


@pytest.mark.parametrize('key,value',[('power',0),('soc',50),('capacity',10)])
def test_retained_never_creates_or_updates_property(key,value):
    b,s,cfg=setup(); send(b,'second_battery_'+key,value,True,at=100)
    assert not s._primary_mqtt_receipts
    send(b,'second_battery_'+key,value,at=101)
    before=dict(s._primary_mqtt_receipts)
    send(b,'second_battery_'+key,value,True,at=140)
    assert s._primary_mqtt_receipts==before


@pytest.mark.parametrize('key,bad',[('power','nan'),('power','inf'),('soc',101),('soc',-1),('capacity',-1)])
def test_invalid_and_delayed_properties_do_not_grant_validity(key,bad):
    b,s,cfg=setup(); send(b,'second_battery_'+key,10,at=100)
    send(b,'second_battery_'+key,bad,at=110)
    send(b,'second_battery_'+key,10,at=105)
    with patch('state.time.monotonic',return_value=111):
        assert s.primary_property_age(key) is None
        if key=='power': assert not s.primary_storage_data_available
    send(b,'second_battery_'+key,10,at=112)
    assert s.primary_property_age(key,now_monotonic=112)==0


def test_shared_json_topic_admits_all_independent_properties():
    b,s,cfg=setup('custom',SECOND_BATTERY_POWER_TOPIC='synthetic/combined',SECOND_BATTERY_SOC_TOPIC='synthetic/combined',
                  SECOND_BATTERY_CAPACITY_TOPIC='synthetic/combined', SECOND_BATTERY_POWER_PAYLOAD_TYPE='json',
                  SECOND_BATTERY_SOC_PAYLOAD_TYPE='json',SECOND_BATTERY_CAPACITY_PAYLOAD_TYPE='json',
                  SECOND_BATTERY_POWER_JSON_PATH='p',SECOND_BATTERY_SOC_JSON_PATH='s',SECOND_BATTERY_CAPACITY_JSON_PATH='c')
    send(b,'second_battery_power','{"p":500,"s":60,"c":12}',at=100)
    assert set(s._primary_mqtt_receipts)=={'power','soc','capacity'}
    assert s.sma_battery_soc==60
    send(b,'second_battery_power','{"p":501,"s":true,"c":12}',at=101)
    assert s.primary_property_age('soc',now_monotonic=101) is None
    assert s.primary_property_age('power',now_monotonic=101)==0


def test_context_change_invalidates_prior_properties_before_next_power():
    b,s,cfg=setup(); send(b,'second_battery_power',500,at=100); send(b,'second_battery_soc',80,at=101)
    cfg['SECOND_BATTERY_EVCC_BASE_TOPIC']='synthetic/other'
    with patch('state.time.monotonic',return_value=102):
        # GET rejects old-context values without changing shared state.
        before = (s.sma_battery_soc, s._primary_mqtt_context, dict(s._primary_mqtt_receipts))
        view = build_live_status(cfg,s)['primary']
        assert not view['fresh'] and not view['soc_fresh']
        assert not view['source_matches_config']
        assert view['last_value_w'] is None and view['age_s'] is None and view['soc_age_s'] is None
        assert (s.sma_battery_soc, s._primary_mqtt_context, s._primary_mqtt_receipts) == before
        # The existing control/validity path still invalidates before use.
        s.update_data_validity_model(cfg)
        assert s.sma_battery_soc is None
        assert not s.second_battery_data_valid
    send(b,'second_battery_soc',40,at=103)
    assert s.primary_observation_age(now_monotonic=103) is None


def test_mqtt_disconnect_invalidates_mqtt_but_not_native():
    b,s,cfg=setup(); send(b,'second_battery_power',500,at=100); send(b,'second_battery_soc',80,at=101)
    b.on_disconnect(None,None)
    assert s.last_sma_battery_update_monotonic is None
    assert s.sma_battery_soc is None
    set_primary(s); b.on_disconnect(None,None)
    assert s.last_sma_battery_update_monotonic==100
    assert s.sma_battery_soc==20


def test_exact_soc_age_and_independent_system_clock():
    b,s,cfg=setup(); send(b,'second_battery_soc',80,at=100); send(b,'second_battery_power',500,at=130)
    for wall in (100-86400,100+86400):
        with patch('state.time.time',return_value=wall), patch('state.time.monotonic',return_value=130):
            assert build_live_status(cfg,s)['primary']['soc_fresh']
        with patch('state.time.time',return_value=wall), patch('state.time.monotonic',return_value=130.001):
            assert not build_live_status(cfg,s)['primary']['soc_fresh']
