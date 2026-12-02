# SPDX-License-Identifier: AGPL-3.0-or-later
"""F06/C34: qualify captured status for support, crash, install and trace."""
import io
import json
from unittest.mock import patch

import pytest
from config_manager import ConfigManager
from tests.test_v18_3_wp2_mqtt_stable_recovery import ready, full, snapshot
from tools import zec_support_bundle as support
import web_ui


@pytest.mark.parametrize('now,expected', [(91, True), (91.001, False)])
def test_real_status_capture_between_controller_ticks(tmp_path, now, expected):
    s = ready(); full(s, 1); snapshot(s, 1)
    app = web_ui.create_app(ConfigManager(str(tmp_path/'config.json')), s)
    route = next(r.endpoint for r in app.routes if getattr(r, 'path', None) == '/status')
    with patch('time.monotonic', return_value=now), patch('time.time', return_value=1000+now):
        data = route()
    work = tmp_path/'capture'; work.mkdir()
    with patch.object(support, 'fetch_diagnostic_json', return_value=data):
        support.http_snapshot(work, 'status', 'http://127.0.0.1:8080/status')
    support.sanitize_work_tree(work, ())
    captured = json.loads((work/'status.json').read_text())
    assert captured['zendure_mqtt_overall_status'] == 'ZENDURE_MQTT_OK'
    assert captured['zendure_mqtt_current_evidence'] is expected
    assert captured['zendure_mqtt_recovery'] == data['zendure_mqtt_recovery']
    assert 'zendure_mqtt_current_evidence' not in data


@pytest.mark.parametrize('data,expected', [({}, None),
    ({'zendure_mqtt_overall_status':'ZENDURE_MQTT_OK'}, None),
    ({'zendure_mqtt_overall_status':'ZENDURE_MQTT_STALE'}, False),
    ({'zendure_mqtt_overall_status':'ZENDURE_MQTT_OK',
      'zendure_mqtt_current_evidence':True}, None)])
def test_status_snapshot_legacy_or_untrusted_evidence(tmp_path, data, expected):
    with patch.object(support.urllib.request, 'urlopen', return_value=io.BytesIO(json.dumps(data).encode())):
        support.http_snapshot(tmp_path, 'status', 'http://127.0.0.1:8080/status')
    captured = json.loads((tmp_path/'status.json').read_text())
    assert captured['zendure_mqtt_current_evidence'] is expected
    assert {k:v for k,v in captured.items() if k != 'zendure_mqtt_current_evidence'} == {k:v for k,v in data.items() if k != 'zendure_mqtt_current_evidence'}


def test_non_status_capture_unchanged(tmp_path):
    data = {'zendure_mqtt_overall_status':'ZENDURE_MQTT_OK'}
    with patch.object(support, 'fetch_diagnostic_json', return_value=data):
        support.http_snapshot(tmp_path, 'ready', 'http://127.0.0.1:8080/ready')
    assert json.loads((tmp_path/'ready.json').read_text()) == data
