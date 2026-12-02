# SPDX-License-Identifier: AGPL-3.0-or-later
"""F02 observation layer; no authority is inferred from diagnostic quality."""
import json
import time
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from command_readback_evidence import CORE, PROPERTIES, CommandReadbackEvidence
from state import ControllerState
from tests.test_v18_3_wp2_http_identity import make_snapshot
from mqtt_bridge import MqttBridge

VALUES = dict(smartMode=1, acMode='Input mode', inputLimit=500, outputLimit=0,
              inverseMaxPower=2000, chargeMaxLimit=2400, gridOffMode=0)


def setup():
    e = CommandReadbackEvidence()
    e.bind('SYNTHETIC-HEAD', 1)
    return e


def send(e, key, source='MQTT', *, t=100, device='SYNTHETIC-HEAD', retained=False, generation=None, value=None):
    raw = VALUES[key] if value is None else value
    normal = ControllerState._normalize_zendure_command_property(key, raw)
    e.observe(key, source, raw, normal, device, 5000, t, retained,
              generation if generation is not None else (1 if source == 'HTTP' else None))


def test_mixed_is_not_homogeneous():
    e = setup()
    for key in CORE[:2]: send(e, key)
    for key in CORE[2:]: send(e, key, 'HTTP')
    assert e.snapshot(101, 30)['quality'] == 'MIXED'


def test_complete_both_and_conflicting_update():
    e = setup()
    for key in PROPERTIES:
        send(e, key); send(e, key, 'HTTP')
    assert e.snapshot(101, 30)['quality'] == 'BOTH_COMPLETE_AGREE'
    send(e, 'smartMode', 'HTTP', t=102, value=0)
    snap = e.snapshot(103, 30)
    assert snap['quality'] == 'CONFLICT' and snap['conflicts'] == ['smartMode']
    assert 'SYNTHETIC-HEAD' not in json.dumps(snap)


def test_retained_never_counts_as_fresh_observation():
    e = setup()
    for key in CORE: send(e, key, retained=True)
    assert e.snapshot(101, 30)['quality'] == 'INCOMPLETE'
    for key in CORE: send(e, key, t=102)
    assert e.snapshot(103, 30)['quality'] == 'MQTT_COMPLETE'


def test_boundary_late_and_future():
    e = setup()
    for key in CORE: send(e, key)
    send(e, 'inputLimit', t=99, value=0)
    assert e.snapshot(130, 30)['properties']['inputLimit']['sources']['MQTT']['value'] == 500
    assert e.snapshot(130, 30)['quality'] == 'MQTT_COMPLETE'
    assert e.snapshot(130.001, 30)['quality'] == 'INCOMPLETE'
    assert e.snapshot(99, 30)['quality'] == 'INCOMPLETE'


@pytest.mark.parametrize('key,raw', [('smartMode', '7'), ('smartMode', '1.2'), ('acMode','1.9'),
                                    ('inputLimit','nan'), ('outputLimit',-1), ('chargeMaxLimit','1.2')])
def test_invalid_raw_not_fresh(key, raw):
    e = setup(); send(e, key, value=raw)
    assert not e.snapshot(101,30)['properties'][key]['sources']['MQTT']['valid']


def test_device_generation_and_bounded_inventory():
    e = setup()
    for key in PROPERTIES: send(e,key); send(e,key,'HTTP')
    send(e,'smartMode','HTTP',device='FOREIGN',value=0)
    assert e.snapshot(101,30)['quality'] == 'BOTH_COMPLETE_AGREE'
    e.bind('SYNTHETIC-HEAD',2)
    send(e,'smartMode','HTTP',generation=1)
    assert e.snapshot(101,30)['quality'] == 'MQTT_COMPLETE'
    assert all('HTTP' not in x['sources'] for x in e.snapshot(101,30)['properties'].values())
    e.bind('NEW-HEAD',2)
    assert e.snapshot(101,30)['quality'] == 'INCOMPLETE'
    assert not e._records


def test_http_apply_actual_controller_and_generation_change():
    c,s,cfg,_ = make_snapshot('HEADUNIT-1')
    assert c.update_zendure_telemetry_from_local_api_snapshot(cfg)
    assert s.snapshot()['zendure_command_readback_evidence']['quality'] == 'HTTP_COMPLETE'
    # Even on duplicate snapshot, changed configured device invalidates diagnostic records.
    c.update_zendure_telemetry_from_local_api_snapshot(dict(cfg,DEVICE_ID='NEW-HEAD'))
    assert s.snapshot()['zendure_command_readback_evidence']['quality'] == 'INCOMPLETE'


def test_mqtt_bridge_callback_and_reconnect():
    s=ControllerState(); cfg={'DEVICE_ID':'SYNTHETIC-HEAD'}
    bridge=MqttBridge(s,lambda:cfg)
    topics=bridge.topics(cfg)
    for key,raw in [('smart_mode_state','ON'),('ac_mode_state','Input mode'),('input_limit_state','500'),('output_limit_state','0')]:
        bridge.on_message(None,None,SimpleNamespace(topic=topics[key],payload=raw.encode(),retain=True))
    assert s.snapshot()['zendure_command_readback_evidence']['quality']=='INCOMPLETE'
    # CP74 supersedes the diagnostic-only CP72 assertion: retained is not a selected value.
    assert not s.zendure_command_state_snapshot()['complete']
    for key,raw in [('smart_mode_state','ON'),('ac_mode_state','Input mode'),('input_limit_state','500'),('output_limit_state','0')]:
        bridge.on_message(None,None,SimpleNamespace(topic=topics[key],payload=raw.encode(),retain=False))
    assert s.snapshot()['zendure_command_readback_evidence']['quality']=='MQTT_COMPLETE'
    bridge.on_message(None,None,SimpleNamespace(topic='Zendure/switch/FOREIGN/smartMode',payload=b'OFF',retain=False))
    assert s.snapshot()['zendure_command_readback_evidence']['quality']=='MQTT_COMPLETE'
    s.mark_zendure_mqtt_disconnect(); s.mark_zendure_mqtt_connect()
    assert s.snapshot()['zendure_command_readback_evidence']['quality']=='INCOMPLETE'
