# SPDX-License-Identifier: AGPL-3.0-or-later
"""Run the controller and real bridge against a deterministic local device double."""
import contextlib
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from controller_logic import ZendureController
from mqtt_bridge import MqttBridge
from state import ControllerState
from tests.test_operation_priority import base_cfg, DummyConfigManager, OkShelly, NoopCsv, NoopLogger
from zen_http_command import LocalWriter, binding
from zendure_local_api import ZendureLocalApiWorker, ZendureLocalApiClient, parse_local_api_report


def clock(t):
    scope = contextlib.ExitStack()
    for name, value in (("time", 1000+t), ("monotonic", t), ("monotonic_ns", int(t*1e9)), ("sleep", None)):
        scope.enter_context(patch("time."+name, return_value=value))
    return scope


class CommandPath(unittest.TestCase):
    def setUp(self):
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        directory = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        stack.enter_context(patch("socket.create_connection", side_effect=AssertionError("network forbidden")))
        cfg = base_cfg(ZENDURE_LOCAL_API_ENABLED=True, ZENDURE_LOCAL_API_USE_FOR_TELEMETRY=True,
                       ZENDURE_LOCAL_API_TELEMETRY_FALLBACK_ONLY=False, ZENDURE_LOCAL_IP="192.168.10.10",
                       DEVICE_ID="LAB", MQTT_BROKER="127.0.0.1", MQTT_PORT=1883, MAX_CHARGE_POWER_W=2100,
                       MAX_DISCHARGE_POWER_W=2100, MANUAL_MODE="STOP_HOLD", NIGHT_DISCHARGE_ENABLED=True,
                       NIGHT_START_HOUR=0, NIGHT_END_HOUR=0, NIGHT_START_MINUTE=0, NIGHT_END_MINUTE=0,
                       NIGHT_DISCHARGE_STOP_SOC_PERCENT=25, SECOND_BATTERY_INTEGRATION_ENABLED=False,
                       OPERATIONAL_EVENTS_DB_PATH=str(directory/"test.sqlite3"), MIN_COMMAND_CHANGE_W=50)
        manager = DummyConfigManager(cfg)
        self.cfg = manager.get()
        self.s = ControllerState()
        self.s.command_transport = "HTTP"
        self.s.instance_owner_active = True
        self.s.instance_owner_lock_path = str(directory/"owner.lock")
        with clock(90):
            self.b = MqttBridge(self.s, manager.get, NoopLogger())
            self.b.client.socket = Mock(return_value=object())
            self.b.client.publish = Mock(side_effect=AssertionError("MQTT write"))
            self.b.client.subscribe = Mock()
            self.b.on_connect(self.b.client, None, None, 0)
            self.w = ZendureLocalApiWorker(object.__new__(ZendureLocalApiClient), self.cfg)
            self.c = ZendureController(manager, self.s, self.b, OkShelly(540), NoopCsv(), self.w, NoopLogger())
            self.b.http_writer = LocalWriter(binding(self.cfg))
            self.c._initialize_unresolved_history()
        self.posts = []
        self.pre = {}
        self.readback = {}
        self.seq = 0
        self.device = dict(smartMode=1, acMode=2, dataReady=1, gridState=1, faultLevel=0, is_error=0,
                           outputHomePower=0, gridInputPower=0, inputLimit=0, outputLimit=0, electricLevel=45,
                           inverseMaxPower=2100, chargeMaxLimit=2100, packInputPower=0, outputPackPower=0,
                           gridOffPower=0, gridOffMode=0)
        self.b.http_writer.request = self.wire
        for t in (100,103,106,109):
            self.cycle(t, stop=True)
        self.assertTrue(self.s.command_effect_confirmed)
        self.assertEqual(self.posts, [])

    def report(self, changes):
        self.seq += 1
        return dict(sn="LAB", product="solarFlow2400AC+", timestamp=int(time.time()), messageId=self.seq,
                    properties={**self.device, **changes})

    def wire(self, payload=None):
        if payload is None:
            return self.report(self.readback if self.posts else self.pre)
        self.posts.append(dict(payload))
        self.device.update(payload)

    def cycle(self, t, stop=False, fresh=True):
        with clock(t):
            self.cfg["MANUAL_MODE"] = "STOP_HOLD" if stop else "AUTO"
            if fresh:
                data = parse_local_api_report(self.report({}), self.w.current_config())
                self.w._publish(config_generation=self.w.config_generation, worker_state="IDLE", latest_attempt_ok=True,
                                last_attempt_wall_epoch=1000+t, last_attempt_monotonic=t, last_success_wall_epoch=1000+t,
                                last_success_monotonic=t, last_success_request_started_monotonic=t-0.1,
                                successful_data=data, successful_data_config_generation=self.w.config_generation,
                                data_success_sequence=t, latest_parse_warning_count=0)
            self.c.run_once(self.cfg)
            self.s.update_data_validity_model(self.cfg)
            self.c._update_command_readback_diagnostics(self.cfg)
            self.c.update_command_effect_monitor(self.cfg)
            self.b.client.publish.assert_not_called()

    def test_http_success_without_live_topics(self):
        self.cycle(112)
        self.assertEqual(self.posts, [{"outputLimit":400}])
        self.device["outputHomePower"] = 400
        self.cycle(115)
        self.assertEqual(self.s.command_lifecycle_state, "ACTIVE_EFFECTIVE")

    def test_new_zero_cap_veto(self):
        self.pre["inverseMaxPower"] = 0
        self.cycle(112)
        self.assertEqual(self.posts, [])

    def test_new_night_floor_veto(self):
        self.pre["electricLevel"] = 22
        self.cycle(112)
        self.assertEqual(self.posts, [])

    def test_necessary_reduction_below_minimum_delta(self):
        self.cycle(112)
        self.device.update(inverseMaxPower=380, outputHomePower=400)
        self.cycle(115)
        self.assertEqual(self.posts, [{"outputLimit":400},{"outputLimit":380}])

    def test_stop_after_active_ignores_pre_dispatch_zero(self):
        self.cycle(112)
        self.cycle(115, stop=True, fresh=False)
        self.assertIn({"outputLimit":0}, self.posts)
        self.assertFalse(self.s.command_effect_confirmed)

    def test_local_rejection_can_return_to_observed_neutral(self):
        self.pre["dataReady"] = 0
        self.cycle(112)
        self.assertFalse(self.s.command_last_dispatch_record.receipts[0].attempted)
        self.pre.clear()
        for t in range(115,134,3):
            self.cycle(t, stop=True)
        self.assertEqual(self.posts, [])
        self.assertTrue(self.s.command_effect_confirmed)

    def test_no_broker_no_mqtt_input_required(self):
        self.b.client.socket.return_value = None
        self.s.mqtt_connected = False
        self.cycle(112)
        self.assertEqual(self.posts, [{"outputLimit":400}])

    def test_conflicting_readback_not_accepted(self):
        self.readback.update(acMode=1, inputLimit=500)
        self.cycle(112)
        self.assertTrue(self.s.has_unresolved_write)

    def test_disconnect_and_reconnect_during_http(self):
        def wire(payload=None):
            if payload:
                self.b.on_disconnect(self.b.client, None)
                self.b.client.socket.return_value = None
            return self.wire(payload)
        self.b.http_writer.request = wire
        self.cycle(112)
        self.assertFalse(self.s.has_unresolved_write)
        self.assertEqual(self.posts, [{"outputLimit":400}])
        self.device["outputHomePower"] = 400
        self.cycle(115)
        self.assertEqual(self.s.command_lifecycle_state, "ACTIVE_EFFECTIVE")

    def test_no_fallback_to_mqtt(self):
        self.b.http_writer = None
        self.cycle(112)
        self.assertEqual(self.posts, [])

    def test_optional_broker_not_blocking_start(self):
        with patch.object(self.b.client,"connect_async") as conn, patch.object(self.b.client,"loop_start"):
            self.b.start()
            conn.assert_called_once()

    def test_explicit_broker_policy(self):
        self.cfg["MQTT_DISCONNECTED_SAFE_STATE"] = True
        self.b.on_disconnect(self.b.client, None)
        self.b.client.socket.return_value = None
        self.cycle(112)
        self.assertNotIn({"outputLimit":400}, self.posts)

    def test_settings_precheck_explains_local_veto(self):
        from settings_model import command_diagnostics
        self.pre["dataReady"] = 0
        self.cycle(112)
        with clock(112):
            d = command_diagnostics(self.s.snapshot())
        self.assertIn("noch nicht bereit", d["issue"])
        self.assertFalse(d["attempted"])
        self.assertIsNone(d["accepted_w"])
        self.assertEqual(d["desired_w"], -400)
        self.assertFalse(d["effect"])

    def test_ready_direct_command_without_broker(self):
        from web_ui import build_ready_payload
        self.b.on_disconnect(self.b.client, None)
        self.b.client.socket.return_value = None
        self.cycle(112)
        with clock(112):
            checks = build_ready_payload(self.cfg, self.s.readiness_snapshot())["checks"]
        self.assertTrue(checks["command_path"]["valid"])
        self.assertFalse(checks["mqtt"]["required"])
        self.assertFalse(checks["mqtt"]["connected"])

    def test_operator_reset_is_local_and_durable(self):
        from command_continuity import CommandContinuityAnchor, HttpZeroRecoveryBudget
        path = self.s.instance_owner_lock_path
        anchor = CommandContinuityAnchor(path)
        anchor.record_open(None)
        budget = HttpZeroRecoveryBudget(path)
        budget.path.write_bytes(b"corrupt")
        self.c._unresolved_incident_journal.persist_unresolved_command_write("old",dict(count=1))
        self.s.command_unresolved_write_history = {"state":"OPEN_HISTORY"}
        with clock(110):
            self.c.request_command_reset(self.c.reset_context())
        for t in range(112,131,3):
            self.cycle(t, stop=True)
        self.assertIn("zurückgesetzt", self.s.command_reset_status)
        self.assertEqual(self.posts, [])
        self.assertFalse(self.s.has_unresolved_write)
        self.assertEqual(anchor.load(), (False,None))
        self.assertEqual(budget.load(), {})
        self.assertEqual(self.c._unresolved_incident_journal.load_unresolved_command_history(), (None,None))

    def test_operator_reset_requires_stop_and_new_reports(self):
        with clock(110):
            self.c.request_command_reset(self.c.reset_context())
        self.cycle(130, stop=True, fresh=False)
        self.assertNotIn("zurückgesetzt", self.s.command_reset_status)
        self.cfg["MANUAL_MODE"] = "AUTO"
        with self.assertRaises(ValueError):
            self.c.reset_context()

    def test_reset_api_explicit_once_scoped(self):
        import asyncio
        import json
        from tests.test_v12_11_2_rc20_settings_ui import endpoint, request
        from web_ui import create_app
        manager = self.c.config_manager
        manager.path = Path(self.s.instance_owner_lock_path).parent/"config.json"
        app = create_app(manager, self.s, command_owner=self.c)
        def post(step, data=None, csrf="a"*32):
            path = "/admin/command-reset/"+step
            return asyncio.run(endpoint(app,path,"POST")(request(path, method="POST", body=data, csrf=csrf)))
        self.assertEqual(post("preview",csrf="").status_code,403)
        prev = post("preview")
        t = json.loads(prev.body)["action_token"]
        body = {"action_token":t}
        self.assertEqual(post("commit",body).status_code,422)
        body["confirmation"] = "RESET_LOCAL_COMMANDS"
        self.assertEqual(post("commit",body).status_code,202)
        self.assertEqual(post("commit",body).status_code,409)
        self.assertFalse(self.posts)

    def test_reset_changed_config_rejected(self):
        ctx = self.c.reset_context()
        self.cfg["DEVICE_ID"] = "CHANGED"
        with self.assertRaises(ValueError):
            self.c.request_command_reset(ctx)

    def test_reset_lost_journal_no_release(self):
        self.s.command_unresolved_write_history = {"state":"OPEN_HISTORY"}
        with clock(110):
            self.c.request_command_reset(self.c.reset_context())
        with patch.object(self.c._unresolved_incident_journal, "record_command_reset",side_effect=OSError()):
            for t in (112,115,118,121):
                self.cycle(t,stop=True)
        self.assertTrue(self.s.has_unresolved_write)
        self.assertIn("unvollständig", self.s.command_reset_status)
        self.assertFalse(self.posts)

    def test_device_id_rollback_new_neutral_basis(self):
        self.b.http_writer.last = (1109, 45000)
        self.seq = 0
        for t in (112,115):
            self.cycle(t,stop=True)
            self.assertEqual(self.s.http_report_issue, "SEQUENCE_PENDING")
            self.assertEqual(self.b.http_writer.last, (1109,45000))
        self.cycle(118,stop=True)
        self.assertEqual(self.b.http_writer.last,(1118,3))
        self.assertEqual(self.posts, [])

    def test_duplicate_worker_not_new_evidence(self):
        self.seq -= 1
        self.cycle(112,stop=True)
        self.assertEqual(self.s.http_report_issue,"DUPLICATE_ID")
        self.assertFalse(self.s.zendure_local_api_snapshot_valid)

    def test_bad_read_does_not_consume_id(self):
        before = self.b.http_writer.last
        self.seq = 100000
        self.device["electricLevel"] = 101
        self.cycle(112,stop=True)
        self.assertEqual(self.b.http_writer.last, before)

    def test_no_requalification_on_non_neutral_reports(self):
        self.b.http_writer.last = (1109,45000)
        self.device["outputPackPower"] = 125
        for t in (112,115,118,121):
            self.cycle(t,stop=True)
        self.assertEqual(self.b.http_writer.last,(1109,45000))

    def test_stop_without_smart_mode_does_not_request_activation(self):
        self.device["smartMode"] = 0
        with patch.object(self.b.http_writer,"prepare",wraps=self.b.http_writer.prepare) as prepare:
            self.cycle(112,stop=True)
        self.assertNotIn("smart_mode",[item.args[1] for item in prepare.call_args_list])
        self.assertFalse(self.posts)

    def test_resumed_baseline_can_dispatch_after_hold(self):
        self.b.http_writer.last = (1109,998)
        self.seq = 0
        for t in range(112,134,3):
            self.cycle(t,stop=True)
        self.assertEqual(self.posts,[])
        self.cycle(136)
        self.assertEqual(self.posts,[{"outputLimit":400}])

    def test_smart_zero_one_isolated_then_fresh_power(self):
        self.device["smartMode"] = 0
        for t in (112,115,118):
            self.cycle(t)
        self.assertEqual(self.posts,[{"smartMode":1}])
        for t in (121,124):
            self.cycle(t)
            self.assertEqual(self.posts,[{"smartMode":1}])
        self.cycle(127)
        self.assertEqual(self.posts,[{"smartMode":1},{"outputLimit":400}])

    def test_smart_reversion_without_stable_one_no_repeat(self):
        self.device["smartMode"] = 0
        for t in range(112,181,3):
            self.device["smartMode"] = 0
            self.cycle(t)
        self.assertEqual(self.posts,[{"smartMode":1}])

    def test_smart_already_one_in_final_get_no_write(self):
        self.device["smartMode"] = 0
        self.pre["smartMode"] = 1
        for t in (112,115,118):
            self.cycle(t)
        self.assertFalse(self.posts)

    def test_smart_backup_or_pack_conflict(self):
        self.device.update(smartMode=0,gridOffMode=1,packInputPower=10)
        for t in range(112,145,3):
            self.cycle(t)
        self.assertFalse(self.posts)

    def test_old_three_recovers_only_after_changed_cap_and_delay(self):
        z=self.c
        key="DISCHARGE"
        self.cfg.update(COMMAND_EFFECT_TIMEOUT_SECONDS=10,COMMAND_EFFECT_FORCE_RESEND_SECONDS=15,
                        COMMAND_RESYNC_COOLDOWN_SECONDS=15)
        binding=z._unresolved_binding_digest(z._unresolved_write_binding(self.cfg))
        z._http_zero_budget_anchor.save({key:dict(count=3,binding_sha256=binding)})
        with clock(110):
            z._initialize_http_zero_budget()
        self.cycle(112)
        self.assertEqual(self.posts,[])
        self.device["inverseMaxPower"]=0
        self.cycle(115)
        self.device["inverseMaxPower"]=2100
        for t in (118,121,124):
            self.cycle(t)
            self.assertEqual(self.posts,[])
        self.cycle(127)
        self.assertEqual(self.posts,[{"outputLimit":400}])
        self.assertEqual(z._http_zero_budget_anchor.load()[key]["count"],4)

    def test_smart_attempt_survives_owner_cache_loss_and_time(self):
        self.device["smartMode"] = 0
        for t in (112,115,118):
            self.cycle(t)
        self.assertEqual(self.posts,[{"smartMode":1}])
        self.c._smart_attempt_pending = self.c._smart_window = self.c._smart_last_attempt = None
        for t in range(121,205,3):
            self.device["smartMode"] = 0
            self.cycle(t)
        self.assertTrue(self.s.smart_activation_pending)
        self.assertEqual(self.posts,[{"smartMode":1}])

    def test_smart_rearmed_only_by_stable_one_then_new_zero(self):
        self.device["smartMode"] = 0
        for t in (112,115,118):
            self.cycle(t)
        for t in range(121,181,3):
            self.cycle(t,stop=True)
        self.assertFalse(self.s.smart_activation_pending)
        self.device["smartMode"] = 0
        for t in (181,184,187):
            self.cycle(t)
        self.assertEqual(self.posts,[{"smartMode":1},{"smartMode":1}])
