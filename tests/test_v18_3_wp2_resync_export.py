# SPDX-License-Identifier: AGPL-3.0-or-later
"""CP115: actual status producer -> bounded read-only resync trace."""
import json
from pathlib import Path
from unittest.mock import patch
import subprocess
import sys

import pytest
from config_manager import ConfigManager
from tools import zec_support_bundle as support
from tests.test_v18_3_wp2_mqtt_stable_recovery import ready, full, snapshot
import web_ui


def test_actual_status_route_resync_projection_and_topic_boundary(tmp_path):
    state = ready(); full(state, 1); full(state, 46)
    manager = ConfigManager(str(tmp_path/'config.json'))
    app = web_ui.create_app(manager, state)
    route = next(r.endpoint for r in app.routes if getattr(r, 'path', None) == '/status')
    with patch('time.monotonic', return_value=91), patch('time.time', return_value=1091):
        snapshot(state, 91)
        ordinary = state.snapshot()
        data = route()
        assert 'zendure_mqtt_topic_groups_json' not in ordinary  # opt-in only
        groups = json.loads(data['zendure_mqtt_topic_groups_json'])
        assert groups['soc']['required_fresh'] and groups['headunit_power']['required_fresh']
        assert 'SYNTHETIC-HEAD' not in data['zendure_mqtt_topic_groups_json']
        row = support.project_resync_status(data)
        assert row['operating_mode'] == data['current_mode']
        assert row['actual_zendure_power_w'] == data['zendure_system_signed_power']
        assert row['zendure_mqtt_connected'] is data['mqtt_connected']
        assert row['mqtt_commands_sent_total'] == data['mqtt_commands_sent']
        assert row['zendure_mqtt_recovery']['stable']
        for key in ('zendure_soc_property_observations','zendure_ac_property_observations',
                    'zendure_command_readback_evidence','zendure_command_selected_observations',
                    'command_effect_confirmed','mqtt_command_path_valid'):
            assert row[key] == data[key]
        assert 'zendure_pack_property_observations' not in row  # not needed at trace rate
    with patch('time.monotonic', return_value=136.001), patch('time.time', return_value=-80000):
        snapshot(state, 136.001)
        data = route(); row = support.project_resync_status(data)
        assert not json.loads(row['zendure_mqtt_topic_groups_json'])['headunit_power']['required_fresh']
        assert row['zendure_mqtt_recovery']['phase'] == 'NOT_CURRENT'


def test_aliases_preserve_zero_false_and_explicit_null():
    row = support.project_resync_status({'operating_mode': None, 'current_mode': 'HOLD',
          'zendure_system_signed_power': 0, 'mqtt_connected': False, 'mqtt_commands_sent': 0})
    assert row['operating_mode'] is None
    assert row['actual_zendure_power_w'] == 0 and row['zendure_mqtt_connected'] is False
    assert row['mqtt_commands_sent_total'] == 0 and row['actual_zendure_power_valid'] is None
    assert row['zendure_mqtt_recovery'] is None
    with pytest.raises(ValueError, match='INVALID_STATUS_SHAPE'):
        support.project_resync_status([])


def test_streamed_jsonl_redaction_preserves_rows_and_shared_aliases(tmp_path):
    p=tmp_path/'samples.jsonl'
    p.write_text(json.dumps({'sample':1,'pack_sn':'SYNTHETIC-X','request_ok':True,'power_w':0})+'\n'
                 +'INVALID-RAW-PAYLOAD\n'+json.dumps({'sample':3,'pack_sn':'SYNTHETIC-X','request_ok':True,'password':'a'})+'\n')
    (tmp_path/'status.json').write_text(json.dumps({'pack_sn':'SYNTHETIC-X'}))
    (tmp_path/'journal.txt').write_text('known SYNTHETIC-X and Zendure/sensor/SYNTHETIC-Y/power')
    support.sanitize_work_tree(tmp_path, ())
    rows = [json.loads(line) for line in p.read_text().splitlines()]
    alias=json.loads((tmp_path/'status.json').read_text())['pack_sn']
    assert rows[0] == {'sample':1,'pack_sn':alias,'request_ok':True,'power_w':0}
    assert rows[1] == {'request_ok':False,'capture_error':'INVALID_DIAGNOSTIC_JSONL'}
    assert rows[2]['pack_sn']==alias and rows[2]['password']=={'secret_set':True}
    assert 'INVALID-RAW-PAYLOAD' not in p.read_text()
    assert 'SYNTHETIC-' not in (tmp_path/'journal.txt').read_text()
    assert not list(tmp_path.glob('.redacted-*'))


def test_real_shell_sampler_body_with_mock_transport(tmp_path):
    script = Path('tools/collect_resync_diagnostics.sh')
    text = script.read_text()
    subprocess.run(['bash','-n',str(script)],check=True)
    body = text.split("<<'PYCODE'\n",1)[1].split('\nPYCODE\n',1)[0]
    before_after=[]; clock=[0.0]; calls=[]
    def fetch(url, timeout):
        calls.append((url,timeout)); clock[0] += .1
        if len(calls)==1:
            return {'current_mode':'HOLD','zendure_system_signed_power':0,'mqtt_connected':False}
        raise ValueError('SYNTHETIC-SECRET-RAW-BODY')
    def sleep(n): clock[0] += n
    def event_capture(work, name, url): before_after.append((work,name,url))
    argv=['-',str(tmp_path),'0','.5','http://synthetic.invalid',str(script.resolve().parent)]
    with patch.object(sys,'argv',argv), patch.object(support,'fetch_diagnostic_json',side_effect=fetch), \
         patch.object(support,'http_snapshot',side_effect=event_capture), patch('time.monotonic',side_effect=lambda:clock[0]), \
         patch('time.sleep',side_effect=sleep):
        exec(compile(body,str(script),'exec'),{})
    rows=[json.loads(line) for line in (tmp_path/'status_samples.jsonl').read_text().splitlines()]
    assert len(rows)==2 and rows[0]['request_ok'] is True and rows[0]['actual_zendure_power_w']==0
    assert rows[1]['request_ok'] is False and rows[1]['request_error']=='ValueError'
    assert [e[1] for e in before_after]==['operational_events_before','operational_events_after']
    assert all(e[2].endswith('?days=2&limit=1000&include_recovery_evidence=true') for e in before_after)
    assert calls==[('http://synthetic.invalid/status',3)]*2
    assert 'SYNTHETIC-SECRET' not in (tmp_path/'status_samples.jsonl').read_text()
    assert text.index('sanitize_work_tree(work,') < text.index('publish_resync_archive(work,')
