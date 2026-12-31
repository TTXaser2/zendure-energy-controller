# SPDX-License-Identifier: AGPL-3.0-or-later
import asyncio
import json
from pathlib import Path
from unittest.mock import patch

import pytest
from tests import test_v19_http_recovery as _plant_fixtures
from tests.test_v19_http_recovery import lab
from tests.test_v12_11_2_rc20_settings_ui import endpoint, request
from zen_http_command import save_channel, selected
from web_ui import create_app
plant = _plant_fixtures.plant


@pytest.fixture
def stopped(plant, tmp_path):
    r = plant
    with patch.object(Path, 'home', return_value=tmp_path), lab.clock(110):
        save_channel(r.cfg, tmp_path, "HTTP", lambda: None)
        yield r


def test_no_mqtt_with_evcc_or_absent_live_data(stopped):
    r = stopped
    with pytest.raises(ValueError, match="MQTT-Livedaten"):
        r.c.channel_context("MQTT")
    r.b.evcc = object()
    with pytest.raises(ValueError, match="EVCC"):
        r.c.channel_context("MQTT")
    assert selected(r.cfg, Path.home()) and not r.posts


@pytest.mark.parametrize("reason", ["late", "pending", "evcc", "shutdown", "reset", "changed", "failed", "ok"])
def test_endpoint_single_use_and_cycle_recheck(stopped, reason):
    r = stopped
    r.c.config_manager.path = str(Path.home() / "config.json")
    app = create_app(r.c.config_manager, r.s, command_owner=r.c)
    path = "/admin/command-channel/{step}"
    handler = endpoint(app, path, "POST")

    def send(step, body, session="a"*40):
        return asyncio.run(handler(step, request(path, method="POST", body=body, csrf=session)))

    with patch("freshness.mqtt_current_diagnostic_evidence", return_value=True):
        assert send("preview", {"target":"MQTT"}, "").status_code == 403
        p = send("preview", {"target":"MQTT"})
        assert p.status_code == 200, p.body
        body = dict(action_token=json.loads(p.body)["action_token"], confirmation="CHANGE_CHANNEL")
        assert send("commit", body).status_code == 202
        assert send("commit", body).status_code == 409
        if reason == "late":
            r.c._late_effect_guard_active = True
        if reason == "pending":
            r.s.http_stop_pending = True
        if reason == "evcc":
            r.b.evcc = object()
        if reason == "shutdown":
            r.s.instance_owner_active = False
        if reason == "reset":
            r.c._command_reset_request = object()
        if reason == "changed":
            r.cfg["DEVICE_ID"] = "FOREIGN"
        if reason == "failed":
            with patch("os.fsync", side_effect=OSError()):
                r.c._apply_channel(r.cfg)
        else:
            r.c._apply_channel(r.cfg)
        r.cfg["DEVICE_ID"] = "LAB"
        assert not r.posts and r.b.http_writer and r.s.command_transport == "HTTP"
        if reason == "ok":
            assert not selected(r.cfg, Path.home()) and r.s.command_channel_pending == "MQTT", r.s.channel_result
            r.cycle(112)
            assert not r.posts and not r.b.client.publish.called
        elif reason == "failed":
            assert selected(r.cfg, Path.home()) and "unklar" in r.s.channel_result
            assert r.s.command_channel_pending and "gespeichert" not in r.s.channel_result
        else:
            assert selected(r.cfg, Path.home()) and not r.s.command_channel_pending
