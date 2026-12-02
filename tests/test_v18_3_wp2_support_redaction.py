# SPDX-License-Identifier: AGPL-3.0-or-later
"""CP114: bounded exported producer evidence, not raw identifiers."""
import io
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import zipfile

import pytest
from tools import zec_support_bundle as support
from tests.test_v18_3_wp2_http_reselection import setup
from tests.test_v18_3_wp2_pack_inventory import send, publish_report
from tests.test_v12_11_2_rc18_async_local_api import payload


def test_actual_producer_state_export_keeps_independent_axes(tmp_path):
    controller, state, cfg, _, bridge, _, _ = setup(fallback=False)
    report = payload(66, 444)
    report["packData"] = [{"sn":"SYNTHETIC-PACK-PRIVATE-A"}, {"sn":"SYNTHETIC-PACK-PRIVATE-B"}]
    publish_report(controller, report, 2)
    assert controller.update_zendure_telemetry_from_local_api_snapshot(cfg)
    send(bridge, 'SYNTHETIC-PACK-PRIVATE-A', 'socLevel', '75')
    send(bridge, 'SYNTHETIC-PACK-PRIVATE-B', 'socLevel', '64')
    snapshot = state.snapshot()
    # These are actual admitted producer records, not synthetic status flags.
    assert 'SYNTHETIC-PACK-PRIVATE-A' in snapshot['zendure_pack_property_observations']
    assert 'SYNTHETIC-PACK-PRIVATE-B' in snapshot['zendure_pack_property_observations']
    assert snapshot['zendure_soc_source'] == 'Lokale API'
    work = tmp_path / 'support.work'; work.mkdir()
    (work / 'status.json').write_text(json.dumps(snapshot))
    (work / 'ready.json').write_text(json.dumps(state.readiness_snapshot()))
    (work / 'journal.txt').write_text('Zendure/sensor/SYNTHETIC-PACK-PRIVATE-A/socLevel\nZendure/sensor/UNSEEN-SYNTHETIC-DEVICE/power\n')
    (work / 'config.redacted.json').write_text(json.dumps({'DEVICE_ID':cfg['DEVICE_ID']}))
    support.sanitize_work_tree(work, (), cfg)
    cleaned = json.loads((work / 'status.json').read_text())
    for name in ('zendure_soc_property_observations','zendure_ac_property_observations',
                 'zendure_aux_power_property_observations','zendure_command_readback_evidence',
                 'zendure_mqtt_recovery','zendure_soc_source','zendure_ac_source',
                 'mqtt_command_path_valid','command_effect_confirmed'):
        assert cleaned[name] == json.loads(json.dumps(snapshot[name])), name
    pack = cleaned['zendure_pack_property_observations']
    assert len(pack) == len(snapshot['zendure_pack_property_observations'])
    for row in cleaned['zendure_battery_details']:
        if row['pack_sn'] in pack:
            assert row['pack_sn'].startswith('<device-') or row['pack_sn'] == 'headunit'
    assert len(set(pack)) == len(pack)
    archive = support.finalize(work, tmp_path)
    with zipfile.ZipFile(archive) as z:
        assert z.testzip() is None
        contents = b'\n'.join(z.read(n) for n in z.namelist())
        for marker in ('SYNTHETIC-PACK-PRIVATE-A','SYNTHETIC-PACK-PRIVATE-B','UNSEEN-SYNTHETIC-DEVICE',cfg['DEVICE_ID']):
            assert marker.encode() not in contents


def test_nested_and_embedded_identifiers_without_config(tmp_path):
    data = {'sma_energy_meter_serial_number':123456789,
            'sma_energy_meter_selected_device_key':'123456789',
            'sma_energy_meter_selected_device_matched':True,
            'sma_energy_meter_devices_json':json.dumps({'123456789':{'serial_number':123456789,'last_power_w':123456789}}),
            'zendure_battery_details':[{'pack_sn':'X','temperature_raw':'UNTRUSTED-PAYLOAD',
                'temperature_sources':{'MQTT':{'raw_value':'UNTRUSTED-PAYLOAD','temperature_c':21.5}}}],
            'zendure_pack_property_observations':{'X':{'membership':'UNBOUND','properties':{'soc_percent':{'selected':{'current':True,'value':55}}}}},
            'mqtt_topic_diagnostics':[{'topic':'Zendure/sensor/PRIVATE/power','payload':'SECRET-RAW'}],
            'nested':{'MQTT_PASSWORD':'p','username':'u'}, 'unknown_json':'not-json-SECRET'}
    p=tmp_path/'status.json'; p.write_text(json.dumps(data))
    support.sanitize_work_tree(tmp_path, ())
    out=json.loads(p.read_text()); meter=json.loads(out['sma_energy_meter_devices_json'])
    alias=out['sma_energy_meter_serial_number']; assert alias==out['sma_energy_meter_selected_device_key']
    assert meter[alias]['serial_number']==alias
    # A real measurement with identical digits is not an identity field.
    assert meter[alias]['last_power_w']==123456789
    assert out['sma_energy_meter_selected_device_matched'] is True
    pack=out['zendure_battery_details'][0]; assert pack['pack_sn'] in out['zendure_pack_property_observations']
    assert pack['pack_sn']!='X' and pack['temperature_raw'] is None
    assert pack['temperature_sources']['MQTT']=={'raw_value':None,'temperature_c':21.5}
    assert out['nested']=={'MQTT_PASSWORD':{'secret_set':True},'username':{'secret_set':True}}
    assert out['mqtt_topic_diagnostics'] is None and out['unknown_json'] is None
    assert all(x not in p.read_text() for x in ('UNTRUSTED-PAYLOAD','SECRET-RAW','not-json-SECRET'))


@pytest.mark.parametrize('body,reason', [(b'<html>RAW-PRIVATE-DATA</html>','INVALID_DIAGNOSTIC_JSON'),
    (b'x'*1025,'HTTP_SNAPSHOT_TOO_LARGE')])
def test_failed_http_response_not_archived_raw(tmp_path,body,reason):
    with patch.object(support,'HTTP_SNAPSHOT_LIMIT_BYTES',1024), patch.object(support.urllib.request,'urlopen',return_value=io.BytesIO(body)):
        support.http_snapshot(tmp_path,'status','http://synthetic.invalid/status')
    assert list(tmp_path.iterdir())==[tmp_path/'status.error.txt']
    assert (tmp_path/'status.error.txt').read_text().strip()==reason


def test_json_structural_redaction_retains_parseability(tmp_path):
    secret='SYNTHETIC-"quoted"-secret'
    p=tmp_path/'status.json'; p.write_text(json.dumps({'nested':{'password':secret},'last_error':secret,'value':42}))
    support.sanitize_work_tree(tmp_path, [secret])
    assert json.loads(p.read_text())=={'nested':{'password':{'secret_set':True}},'last_error':'<redacted-secret>','value':42}
