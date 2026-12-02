# SPDX-License-Identifier: AGPL-3.0-or-later
"""C1-01: independently enumerated exact MQTT subscription/property contract."""
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest
from tests.test_v18_3_wp2_mqtt_live_admission import bridge_for
from tests.test_operation_priority import base_cfg
from tests import test_v12_11_2_rc12_command_contract as rc12

# key, path relative to Zendure/, property class, property, payload, normalized
ROWS = (
    ('battery_soc','sensor/{head}/electricLevel','soc','electricLevel','62',62),
    ('pack_input_power','sensor/{head}/packInputPower','aux','packInputPower','321',321),
    ('output_home_power','sensor/{head}/outputHomePower','ac','outputHomePower','123',123),
    ('grid_input_power','sensor/{head}/gridInputPower','ac','gridInputPower','456',456),
    ('output_pack_power','sensor/{head}/outputPackPower','aux','outputPackPower','111',111),
    ('grid_off_power','sensor/{head}/gridOffPower','aux','gridOffPower','72',72),
    ('solar_input_power','sensor/{head}/solarInputPower','aux','solarInputPower','240',240),
    ('hyper_tmp','sensor/{head}/hyperTmp','headtemp','temperature_c','32.5',32.5),
    ('smart_mode_state','switch/{head}/smartMode','command','smartMode','ON',1),
    ('ac_mode_state','select/{head}/acMode','command','acMode','Input mode','Input mode'),
    ('input_limit_state','number/{head}/inputLimit','command','inputLimit','400',400),
    ('output_limit_state','number/{head}/outputLimit','command','outputLimit','0',0),
    ('inverse_max_power_state','number/{head}/inverseMaxPower','command','inverseMaxPower','700',700),
    ('charge_max_limit_number_state','number/{head}/chargeMaxLimit','command','chargeMaxLimit','600',600),
    ('charge_max_limit_sensor_state','sensor/{head}/chargeMaxLimit','command','chargeMaxLimit','600',600),
    ('grid_off_mode_number_state','number/{head}/gridOffMode','command','gridOffMode','2',2),
    ('grid_off_mode_select_state','select/{head}/gridOffMode','command','gridOffMode','2',2),
    ('grid_off_mode_sensor_state','sensor/{head}/gridOffMode','command','gridOffMode','2',2),
    ('pack_max_temp_wildcard','sensor/+/maxTemp','pack','temperature_c','31.5',31.5),
    ('pack_power_wildcard','sensor/+/power','pack','power_w','-120',-120),
    ('pack_soc_wildcard','sensor/+/socLevel','pack','soc_percent','61',61),
    ('pack_state_wildcard','sensor/+/state','pack','state','ready','ready'),
)
HEAD='SYNTHETIC-HEAD'; PACK='SYNTHETIC-PACK'; NOW=1000.0

def setup():
    cfg=base_cfg(DEVICE_ID=HEAD, MQTT_BROKER='192.0.2.99', MQTT_PORT=1883,
                 ZENDURE_LOCAL_API_USE_FOR_TELEMETRY=False, ZENDURE_LOCAL_IP='',
                 MQTT_TOPIC_DIAGNOSTIC_ENABLED=False, SECOND_BATTERY_INTEGRATION_ENABLED=False)
    b,s,_=bridge_for(cfg=cfg)
    b.client=Mock()
    return b,s,cfg

def topic(path): return 'Zendure/'+path.format(head=HEAD)

def emit(b, path, value, at=NOW, retained=False):
    with patch('time.monotonic',return_value=at),patch('time.time',return_value=at+10000):
        b.on_message(None,None,SimpleNamespace(topic=topic(path).replace('+',PACK),payload=str(value).encode(),retain=retained))


def observe(s, kind, prop, at):
    with patch('time.monotonic',return_value=at),patch('time.time',return_value=at+10000):
        snap=s.snapshot()
        if kind=='soc':
            raw=snap['zendure_soc_property_observations']['mqtt']; selected=snap['zendure_soc_property_observations']['selected']
            return raw['value'], raw['valid_value'], raw['age_s'], selected['source'], selected['value'], selected['current']
        if kind in ('ac','aux'):
            m=snap['zendure_ac_property_observations' if kind=='ac' else 'zendure_aux_power_property_observations'][prop]
            raw=m['observations']['MQTT']; sel=m['selected']
            return raw['value_w'], raw['valid_value'], raw['age_s'], sel['source'], sel['value_w'], sel['current']
        if kind=='command':
            raw=snap['zendure_command_readback_evidence']['properties'][prop]['sources']['MQTT']; sel=snap['zendure_command_selected_observations'][prop]
            value=getattr(s,s._command_property_mapping()[prop][0])
            return raw['value'],raw['valid'],raw['age_s'],sel['source'],value,sel['qualification']=='CURRENT'
        m=snap['zendure_pack_property_observations'][HEAD if kind=='headtemp' else PACK]
        assert m['membership']==('HEADUNIT' if kind=='headtemp' else 'UNBOUND')
        raw=m['properties'][prop]['observations']['MQTT'];sel=m['properties'][prop]['selected']
        return raw['value'],raw['valid_value'],raw['age_s'],sel['source'],sel['value'],sel['current']


@pytest.mark.parametrize('key,path,kind,prop,payload,expected',ROWS,ids=[r[0] for r in ROWS])
def test_each_subscribed_zendure_property_reaches_independent_selected_consumer(key,path,kind,prop,payload,expected):
    b,s,cfg=setup()
    assert b.topics()[key]==topic(path)
    emit(b,path,payload)
    assert observe(s,kind,prop,NOW+1)==(expected,True,1,'MQTT',expected,True)
    # A later retained delivery must not renew the selected live receipt.
    emit(b,path,payload,NOW+2,retained=True)
    assert observe(s,kind,prop,NOW+3)[3:]==('MQTT',expected,True)
    if kind!='command':
        assert observe(s,kind,prop,NOW+3)[2]==3
    # The receive path is not a sender.
    b.client.publish.assert_not_called()


def test_actual_start_only_configured_broker_and_exact_subscription_set():
    b,s,cfg=setup(); b.start()
    b.client.connect.assert_called_once_with('192.0.2.99',1883,60)
    b.client.loop_start.assert_called_once()
    subscribed=[c.args[0] for c in b.client.subscribe.call_args_list]
    # V0.8 B1 explicitly adds one independent, exact headunit topic;
    # all previously inventoried WP2 properties and the no-write guard remain.
    expected={topic(r[1]) for r in ROWS}|{topic('sensor/{head}/socStatus')}
    assert len(subscribed)==len(set(subscribed))==len(ROWS)+1
    assert set(subscribed)==expected
    assert not any(t.endswith('/set') for t in subscribed)
    b.client.publish.assert_not_called()


def test_mqtt_only_full_consumer_state_and_device_caps():
    b,s,cfg=setup()
    for i,(_,path,_,_,payload,_) in enumerate(ROWS): emit(b,path,payload,NOW+i/8)
    with patch('time.monotonic',return_value=NOW+3),patch('time.time',return_value=NOW+10003):
        c,_,_,_=rc12.Rc12CommandContractTests().make_controller(cfg,state=s,mqtt=b)
        s.update_data_validity_model(cfg)
        assert s.battery_soc==62 and s.soc_valid
        assert s.actual_zendure_grid_input_power==456 and s.actual_zendure_discharge_power==123
        assert s.actual_zendure_power_valid
        assert s.actual_zendure_system_signed_power==333
        assert s.zendure_battery_charge_power_w==111 and s.zendure_battery_discharge_power_w==321
        assert s.zendure_offgrid_power_w==72 and s.actual_zendure_solar_input_power==240
        assert s.current_battery_temperature_c==32.5
        q=c._command_state_snapshot(cfg)
        assert q['complete'] and q['source']=='MQTT' and q['flash_protection_active']
        assert q['input_limit_w']==400 and q['output_limit_w']==0 and q['grid_off_mode']==2
        assert c._clamp_signed_target_to_device_limits(1200,cfg)==600
        assert c._clamp_signed_target_to_device_limits(-1200,cfg)==-700
        assert c._fast_capture_effective_zendure_limit_w(cfg)==600
        assert s.zendure_pack_property_observations()[PACK]['membership']=='UNBOUND'
        assert s.snapshot()['zendure_soc_source']=='MQTT' and s.snapshot()['zendure_ac_source']=='MQTT'
    b.client.publish.assert_not_called()
