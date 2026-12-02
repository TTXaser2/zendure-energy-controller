# SPDX-License-Identifier: AGPL-3.0-or-later
"""WP2 F01/F05: device-bound critical MQTT receipt/diagnostic contract.
No hardware connections, no claims of command effect or stable recovery.
"""
import json
import unittest
from unittest.mock import patch

from state import ControllerState


class CriticalGroupsTests(unittest.TestCase):
    def setUp(self):
        self.state = ControllerState()
        self.cfg = {"DEVICE_ID": "synthetic-headunit", "ZENDURE_MQTT_CRITICAL_GROUP_STALE_SECONDS": 60}
        self.state.mark_zendure_mqtt_connect(0, now_monotonic=0)

    def send(self, prop, value, now, group="headunit_power", device="synthetic-headunit", retain=False):
        self.state.track_zendure_mqtt_topic(f"Zendure/sensor/{device}/{prop}", value, retain, group, now=now, received_monotonic=now)

    def full(self, now=1):
        self.send("electricLevel", "50", now, group="soc")
        self.send("gridInputPower", "0", now)
        self.send("outputHomePower", "0", now)

    def status(self, now):
        self.state.update_zendure_mqtt_status(self.cfg, now=now, now_monotonic=now)
        return self.state.zendure_mqtt_overall_status

    def groups(self, now):
        with patch("state.time.monotonic", return_value=now):
            return json.loads(self.state.zendure_mqtt_topic_groups_json())

    def test_full_device_bound_ac_pair(self):
        self.full()
        self.assertEqual(self.status(2), "ZENDURE_MQTT_OK")
        self.assertEqual(self.groups(2)["headunit_power"]["required_fresh_count"], 2)

    def test_pack_or_foreign_power_does_not_mask_old_ac(self):
        self.full()
        self.send("electricLevel", "50", 100, group="soc")
        self.send("power", "250", 100, group="pack_power_unbound", device="synthetic-pack")
        # Even if an old caller incorrectly labels foreign samples, the state rejects the label.
        self.send("power", "250", 100, device="foreign")
        self.send("gridInputPower", "250", 100, device="foreign")
        self.assertEqual(self.status(101), "ZENDURE_MQTT_PARTIAL_STALE")
        self.assertEqual(self.state.zendure_mqtt_stale_critical_groups, "headunit_power")
        self.assertEqual(self.groups(101)["headunit_power"]["age_s"], 100)

    def test_only_one_ac_direction_plus_auxiliary_is_not_complete(self):
        self.send("electricLevel", "50", 1, group="soc")
        self.send("gridInputPower", "0", 1)
        self.send("solarInputPower", "100", 1)
        self.assertNotEqual(self.status(2), "ZENDURE_MQTT_OK")
        self.assertFalse(self.groups(2)["headunit_power"]["required_complete"])

    def test_fresh_solar_and_one_ac_direction_cannot_hide_stale_other(self):
        self.full()
        self.send("electricLevel", "50", 100, group="soc")
        self.send("gridInputPower", "250", 100)
        self.send("solarInputPower", "300", 100)
        self.assertEqual(self.status(101), "ZENDURE_MQTT_PARTIAL_STALE")
        self.assertEqual(self.groups(101)["headunit_power"]["required_fresh_count"], 1)

    def test_invalid_latest_required_value_not_fresh(self):
        for invalid in ("nan", "inf", "broken", "-1"):
            with self.subTest(invalid=invalid):
                self.full()
                self.send("gridInputPower", invalid, 2)
                self.assertNotEqual(self.status(3), "ZENDURE_MQTT_OK")
                self.assertFalse(self.groups(3)["headunit_power"]["required_fresh"])
        self.full(4)
        self.send("electricLevel", "101", 5, group="soc")
        self.assertEqual(self.status(6), "ZENDURE_MQTT_PARTIAL_STALE")

    def test_device_switch_excludes_old_headunit(self):
        self.full()
        self.assertEqual(self.status(2), "ZENDURE_MQTT_OK")
        self.cfg["DEVICE_ID"] = "new-headunit"
        self.assertNotEqual(self.status(3), "ZENDURE_MQTT_OK")
        self.assertNotIn("headunit_power", self.groups(3))

    def test_no_configured_identity_never_ok(self):
        self.full()
        self.cfg.pop("DEVICE_ID")
        self.assertNotEqual(self.status(2), "ZENDURE_MQTT_OK")

    def test_configured_thresholds_json_and_status_boundary(self):
        for limit in (60, 90, 120):
            with self.subTest(limit=limit):
                self.full()
                self.cfg["ZENDURE_MQTT_CRITICAL_GROUP_STALE_SECONDS"] = limit
                self.assertEqual(self.status(1+limit), "ZENDURE_MQTT_OK")
                self.assertTrue(self.groups(1+limit)["headunit_power"]["required_fresh"])
                self.assertNotEqual(self.status(1+limit+0.1), "ZENDURE_MQTT_OK")
                self.assertFalse(self.groups(1+limit+0.1)["headunit_power"]["required_fresh"])

    def test_fallback_timeout_when_critical_not_configured(self):
        self.full()
        self.cfg.pop("ZENDURE_MQTT_CRITICAL_GROUP_STALE_SECONDS")
        self.cfg["ZENDURE_POWER_STALE_TIMEOUT_SECONDS"] = 120
        self.assertEqual(self.status(110), "ZENDURE_MQTT_OK")
        self.assertTrue(self.groups(110)["headunit_power"]["required_fresh"])

    def test_topic_classifier_no_suffix_alias(self):
        # Exercise actual bridge method without creating or connecting a client.
        from mqtt_bridge import MqttBridge
        bridge = object.__new__(MqttBridge)
        topics = bridge.topics(self.cfg)
        self.assertEqual(bridge.zendure_topic_group(topics["grid_input_power"], topics), "headunit_power")
        self.assertEqual(bridge.zendure_topic_group("Zendure/sensor/synthetic-pack/power", topics), "pack_power_unbound")
        self.assertEqual(bridge.zendure_topic_group("Zendure/unrelated/power", topics), "optional_diagnostics")
        self.assertEqual(bridge.zendure_topic_group("Zendure/sensor/foreign/gridInputPower", topics), "optional_diagnostics")
