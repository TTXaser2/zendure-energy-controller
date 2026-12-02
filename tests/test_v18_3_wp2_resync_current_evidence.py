# SPDX-License-Identifier: AGPL-3.0-or-later
"""C34: trace export distinguishes cycle classification from sample evidence."""
import json
from unittest.mock import patch
import pytest
from tests.test_v18_3_wp2_mqtt_stable_recovery import ready, full, snapshot
from config_manager import ConfigManager
from tools import zec_support_bundle as support
import web_ui

@pytest.mark.parametrize('sample_time,expected', [(91, True), (91.001, False)])
def test_actual_status_sample_without_controller_tick(tmp_path, sample_time, expected):
    s = ready(); full(s, 1); snapshot(s, 1)
    app = web_ui.create_app(ConfigManager(str(tmp_path/'config.json')), s)
    route = next(r.endpoint for r in app.routes if getattr(r, 'path', None) == '/status')
    with patch('time.monotonic', return_value=sample_time), patch('time.time', return_value=1000+sample_time):
        data = route()
    row = support.project_resync_status(data)
    assert row['zendure_mqtt_overall_status'] == 'ZENDURE_MQTT_OK'
    assert row['zendure_mqtt_current_evidence'] is expected
    assert row['zendure_mqtt_recovery'] == data['zendure_mqtt_recovery']
    work = tmp_path/'trace'; work.mkdir()
    p = work/'status_samples.jsonl'; p.write_text(json.dumps(row)+'\n')
    support.sanitize_work_tree(work, ())
    assert json.loads(p.read_text())['zendure_mqtt_current_evidence'] is expected

@pytest.mark.parametrize('data,expected', [({}, None),
    ({'zendure_mqtt_overall_status':'ZENDURE_MQTT_OK'}, None),
    ({'zendure_mqtt_overall_status':'ZENDURE_MQTT_OK','zendure_mqtt_recovery':'invalid'}, None),
    ({'zendure_mqtt_overall_status':'ZENDURE_MQTT_STALE'}, False)])
def test_missing_or_negative_evidence_remains_distinct(data, expected):
    row = support.project_resync_status(data)
    assert row['zendure_mqtt_current_evidence'] is expected
    assert row['zendure_mqtt_overall_status'] == data.get('zendure_mqtt_overall_status')
