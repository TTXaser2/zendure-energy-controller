# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 Eduard Fuchs <info@eduardfuchs.de>
#
# This file is part of Zendure Energy Controller.
# See LICENSE, NOTICE and DISCLAIMER.md for license, attribution and warranty information.

import time
from datetime import datetime
from typing import Any, Callable, Dict, Optional

import paho.mqtt.client as mqtt

from state import ControllerState
from command_readback_evidence import evidence_value
from app_logger import RotatingAppLogger
from zendure_local_api import zendure_temp_to_celsius
from cross_charge import (
    parse_second_battery_value,
    primary_mqtt_context,
    second_battery_mqtt_source_enabled,
    second_battery_subscription_topics,
    second_battery_topics,
)
from mqtt_topic_filter import mqtt_diagnostic_should_capture, mqtt_topic_matches_filter
from manufacturer_soc_status import diagnostic_payload as manufacturer_diagnostic_payload


class MqttBridge:
    def __init__(self, state: ControllerState, config_getter: Callable[[], Dict[str, Any]], app_logger: Optional[RotatingAppLogger] = None) -> None:
        self.state = state
        self.config_getter = config_getter
        self.client = self._build_client()
        # RC15: local publish history and device read-back are different facts.
        # Keep a compatibility alias for older tests/integrations, but never
        # update this cache from state topics.
        self.last_published_values: Dict[str, Any] = {}
        self.last_published_epoch_by_topic: Dict[str, float] = {}
        self.last_device_readback_values: Dict[str, Any] = {}
        self.last_device_readback_epoch_by_topic: Dict[str, float] = {}
        self.last_sent_values = self.last_published_values
        self._readback_cache_device = None
        self._connected_once = False
        # State-lock protected, process-local admission generations. These
        # fence callbacks that started before an observed context transition.
        self._connection_generation = 0
        self._connection_active = False
        self._transport_endpoint = None
        self._headunit_context = None
        self._headunit_generation = 0
        self._primary_context = None
        self._primary_generation = 0
        self._observation_context_initialized = False
        # Immutable ingress token also covers callbacks waiting for State.lock.
        self._callback_generation_token = (0, 0, 0)
        self.app_logger = app_logger or RotatingAppLogger()

        self.client.on_message = self.on_message
        self.client.on_connect = self.on_connect
        self.client.on_disconnect = self.on_disconnect


    def log(self, message: str) -> None:
        cfg = self.config_getter()
        if cfg.get("DEBUG", False):
            print(message)
        self.app_logger.log(cfg, message)

    def _build_client(self):
        try:
            return mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
        except Exception:
            return mqtt.Client()

    def topics(self, config: Optional[Dict[str, Any]] = None) -> Dict[str, str]:
        cfg = config or self.config_getter()
        device_id = cfg["DEVICE_ID"]
        second_topics = second_battery_topics(cfg)
        return {
            "output_limit": f"Zendure/number/{device_id}/outputLimit/set",
            "output_limit_state": f"Zendure/number/{device_id}/outputLimit",
            "input_limit": f"Zendure/number/{device_id}/inputLimit/set",
            "input_limit_state": f"Zendure/number/{device_id}/inputLimit",
            "ac_mode": f"Zendure/select/{device_id}/acMode/set",
            "ac_mode_state": f"Zendure/select/{device_id}/acMode",
            "smart_mode": f"Zendure/switch/{device_id}/smartMode/set",
            "smart_mode_state": f"Zendure/switch/{device_id}/smartMode",
            "inverse_max_power_state": f"Zendure/number/{device_id}/inverseMaxPower",
            "charge_max_limit_number_state": f"Zendure/number/{device_id}/chargeMaxLimit",
            "charge_max_limit_sensor_state": f"Zendure/sensor/{device_id}/chargeMaxLimit",
            "grid_off_mode_number_state": f"Zendure/number/{device_id}/gridOffMode",
            "grid_off_mode_select_state": f"Zendure/select/{device_id}/gridOffMode",
            "grid_off_mode_sensor_state": f"Zendure/sensor/{device_id}/gridOffMode",
            "battery_soc": f"Zendure/sensor/{device_id}/electricLevel",
            "manufacturer_soc_status": f"Zendure/sensor/{device_id}/socStatus",
            "pack_input_power": f"Zendure/sensor/{device_id}/packInputPower",
            "output_home_power": f"Zendure/sensor/{device_id}/outputHomePower",
            "grid_input_power": f"Zendure/sensor/{device_id}/gridInputPower",
            "output_pack_power": f"Zendure/sensor/{device_id}/outputPackPower",
            "grid_off_power": f"Zendure/sensor/{device_id}/gridOffPower",
            "solar_input_power": f"Zendure/sensor/{device_id}/solarInputPower",
            "hyper_tmp": f"Zendure/sensor/{device_id}/hyperTmp",
            "pack_max_temp_wildcard": "Zendure/sensor/+/maxTemp",
            "pack_power_wildcard": "Zendure/sensor/+/power",
            "pack_soc_wildcard": "Zendure/sensor/+/socLevel",
            "pack_state_wildcard": "Zendure/sensor/+/state",
            "second_battery_power": second_topics.get("power", ""),
            "second_battery_soc": second_topics.get("soc", ""),
            "second_battery_capacity": second_topics.get("capacity", ""),
        }

    @staticmethod
    def _broker_endpoint(cfg):
        return (str(cfg.get("MQTT_BROKER", "")), str(cfg.get("MQTT_PORT", "")))

    def _sync_observation_context_locked(self, cfg):
        """Observe config transitions even if no matching message arrives."""
        endpoint = self._broker_endpoint(cfg)
        headunit = (cfg.get("DEVICE_ID"), endpoint)
        primary = primary_mqtt_context(cfg)
        initialized = self._observation_context_initialized
        if not initialized or headunit != self._headunit_context:
            old = self._headunit_context
            self._headunit_context = headunit
            self._headunit_generation += 1
            self.last_device_readback_values.clear()
            self.last_device_readback_epoch_by_topic.clear()
            self._readback_cache_device = cfg.get("DEVICE_ID")
            self.state.bind_command_readback_context(cfg.get("DEVICE_ID"))
            if initialized and old[1] != endpoint:
                # A different transport cannot attest to this MQTT context,
                # even for an unchanged headunit identity. Keep independent HTTP.
                self.state._invalidate_selected_command_properties_locked("MQTT")
                self.state._command_readback_evidence.invalidate("MQTT")
                self.state._invalidate_selected_headunit_telemetry_locked("MQTT")
                self.state._invalidate_pack_metrics_locked("MQTT")
                self.state._reset_mqtt_live_receipts_locked()
        if not initialized or primary != self._primary_context:
            if initialized:
                self.state.invalidate_primary_mqtt_observations()
            self.state.sync_primary_mqtt_context(cfg)
            self._primary_context = primary
            self._primary_generation += 1
        self.state.configure_manufacturer_soc_status(cfg)
        self._observation_context_initialized = True
        self._update_callback_generation_token_locked()

    def _update_callback_generation_token_locked(self):
        self._callback_generation_token = (self._connection_generation,
            self._headunit_generation, self._primary_generation)

    def _callback_client_current_locked(self, client, cfg):
        # Paho always supplies the client; None is reserved for existing
        # direct in-process fixtures. Never treat it as a real connection.
        if client is None:
            return True
        return (client is self.client and self._connection_active
                and self._transport_endpoint == self._broker_endpoint(cfg))

    @staticmethod
    def _connect_succeeded(reason_code):
        if reason_code is None:
            return True  # historical callback fixtures
        failure = getattr(reason_code, "is_failure", None)
        if failure is not None:
            return not bool(failure)
        try:
            return int(getattr(reason_code, "value", reason_code)) == 0
        except (TypeError, ValueError):
            return False

    def start(self) -> None:
        cfg = dict(self.config_getter())
        with self.state.lock:
            self._transport_endpoint = self._broker_endpoint(cfg)
            self._sync_observation_context_locked(cfg)
        if cfg.get("MQTT_USER"):
            self.client.username_pw_set(cfg.get("MQTT_USER"), cfg.get("MQTT_PASSWORD", ""))

        self.client.connect(cfg["MQTT_BROKER"], int(cfg["MQTT_PORT"]), 60)
        self.client.loop_start()
        self.refresh_subscriptions()

    def refresh_subscriptions(self) -> None:
        with self.state.lock:
            cfg = dict(self.config_getter())
            self._sync_observation_context_locked(cfg)
        topics = self.topics(cfg)
        for key in (
            "battery_soc", "pack_input_power", "output_home_power", "grid_input_power",
            "output_pack_power", "grid_off_power", "solar_input_power", "hyper_tmp",
            "smart_mode_state", "ac_mode_state", "input_limit_state", "output_limit_state",
            "inverse_max_power_state", "charge_max_limit_number_state",
            "charge_max_limit_sensor_state", "grid_off_mode_number_state",
            "grid_off_mode_select_state", "grid_off_mode_sensor_state",
            "pack_max_temp_wildcard", "pack_power_wildcard", "pack_soc_wildcard", "pack_state_wildcard",
        ):
            self.client.subscribe(topics[key])

        if (isinstance(cfg.get("DEVICE_ID"), str) and cfg["DEVICE_ID"].strip()
                and not any(c in cfg["DEVICE_ID"] for c in "/+#\x00")):
            self.client.subscribe(topics["manufacturer_soc_status"])

        if second_battery_mqtt_source_enabled(cfg):
            for topic in sorted(second_battery_subscription_topics(cfg)):
                self.client.subscribe(topic)

        if cfg.get("MQTT_TOPIC_DIAGNOSTIC_ENABLED", False):
            diagnostic_filter = str(cfg.get("MQTT_TOPIC_DIAGNOSTIC_FILTER", "Zendure/#")).strip()
            if diagnostic_filter:
                self.client.subscribe(diagnostic_filter)

    def on_connect(self, client, userdata, flags, reason_code=None, properties=None):
        with self.state.lock:
            if client is not None and client is not self.client:
                return
            cfg = dict(self.config_getter())
            self._sync_observation_context_locked(cfg)
            self._connection_generation += 1
            self._update_callback_generation_token_locked()
            if self._transport_endpoint is None:
                self._transport_endpoint = self._broker_endpoint(cfg)
            self._connection_active = (self._connect_succeeded(reason_code)
                and self._transport_endpoint == self._broker_endpoint(cfg))
            self.last_device_readback_values.clear()
            self.last_device_readback_epoch_by_topic.clear()
            if self._connection_active:
                self.state.mark_zendure_mqtt_connect(time.time())
            else:
                self.state.mark_zendure_mqtt_disconnect(time.time())
            self.state.invalidate_primary_mqtt_observations()
            connected = self._connection_active
        if connected:
            self.refresh_subscriptions()
            self.log("[MQTT] Verbunden")
        else:
            self.log("[MQTT] Verbindungsaufbau nicht bestätigt")

    def on_disconnect(self, client, userdata, flags=None, reason_code=None, properties=None):
        with self.state.lock:
            if client is not None and client is not self.client:
                return
            self._connection_generation += 1
            self._update_callback_generation_token_locked()
            self._connection_active = False
            self.last_device_readback_values.clear()
            self.last_device_readback_epoch_by_topic.clear()
            self.state.mark_zendure_mqtt_disconnect(time.time())
            self.state.invalidate_primary_mqtt_observations()
        self.log("[MQTT] Verbindung getrennt")

    def zendure_topic_group(self, topic: str, topics: Dict[str, str]) -> str:
        if topic == topics.get("battery_soc"):
            return "soc"
        if topic in {
            topics.get("pack_input_power"), topics.get("output_home_power"), topics.get("grid_input_power"),
            topics.get("output_pack_power"), topics.get("grid_off_power"), topics.get("solar_input_power"),
        }:
            return "headunit_power"
        if mqtt_topic_matches_filter("Zendure/sensor/+/power", topic):
            # A wildcard delivery does not establish pack membership or headunit identity.
            return "pack_power_unbound"
        if topic in {
            topics.get("smart_mode_state"), topics.get("ac_mode_state"), topics.get("input_limit_state"),
            topics.get("output_limit_state"), topics.get("inverse_max_power_state"),
            topics.get("charge_max_limit_number_state"), topics.get("charge_max_limit_sensor_state"),
            topics.get("grid_off_mode_number_state"), topics.get("grid_off_mode_select_state"),
            topics.get("grid_off_mode_sensor_state"),
        }:
            return "command_state"
        if topic.endswith("/socLevel"):
            return "pack_soc"
        if topic.endswith("/maxTemp") or topic == topics.get("hyper_tmp"):
            return "temperature"
        if topic.endswith("/state"):
            return "device_state"
        return "optional_diagnostics"

    def on_message(self, client, userdata, msg) -> None:
        ingress = self._callback_generation_token
        received_monotonic = time.monotonic()
        now = time.time()
        now_text = datetime.fromtimestamp(now).strftime("%H:%M:%S")
        topic = msg.topic
        with self.state.lock:
            if client is not None and client is not self.client:
                return
            cfg = dict(self.config_getter())
            # A callback already waiting for this lock when another thread
            # changed the context must not acquire its successor generation.
            if (ingress[0] != self._connection_generation
                    or (topic.startswith("Zendure/") and ingress[1] != self._headunit_generation)
                    or (topic in second_battery_subscription_topics(cfg) and ingress[2] != self._primary_generation)):
                return
            self._sync_observation_context_locked(cfg)
            if not self._callback_client_current_locked(client, cfg):
                return
            if (client is not None and self.state._zendure_mqtt_connect_monotonic is not None
                    and received_monotonic < self.state._zendure_mqtt_connect_monotonic):
                return
            generation = self._connection_generation
            headunit_generation = self._headunit_generation
            primary_generation = self._primary_generation
        topics = self.topics(cfg)
        # The new producer is separately bounded; even the optional wildcard
        # tap must not expose arbitrary socStatus strings or malformed bytes.
        manufacturer_topic = mqtt_topic_matches_filter("Zendure/sensor/+/socStatus", topic)
        diagnostic_payload = manufacturer_diagnostic_payload(msg.payload) if manufacturer_topic else None
        # An explicitly configured legacy primary MQTT mapping must keep its
        # original parser input, even in the unusual case of topic overlap.
        primary_overlap = (second_battery_mqtt_source_enabled(cfg)
                           and topic in second_battery_subscription_topics(cfg))
        payload = (diagnostic_payload if manufacturer_topic and not primary_overlap
                   else msg.payload.decode(errors="replace").strip())
        retain = bool(getattr(msg, "retain", False))
        if mqtt_diagnostic_should_capture(cfg, topic):
            try:
                limit = int(cfg.get("MQTT_TOPIC_DIAGNOSTIC_HISTORY_LIMIT", 200))
                diagnostic_filter = str(cfg.get("MQTT_TOPIC_DIAGNOSTIC_FILTER", "Zendure/#")).strip()
                view_mode = str(cfg.get("MQTT_TOPIC_DIAGNOSTIC_VIEW_MODE", "filtered")).strip().lower()
                self.state.add_mqtt_diagnostic(
                    topic,
                    diagnostic_payload if manufacturer_topic else payload,
                    limit,
                    diagnostic_filter=diagnostic_filter,
                    diagnostic_view_mode=view_mode,
                    diagnostic_filter_matched=mqtt_topic_matches_filter(diagnostic_filter, topic),
                )
            except Exception:
                pass

        try:
            with self.state.lock:
                current_cfg = dict(self.config_getter())
                self._sync_observation_context_locked(current_cfg)
                if (generation != self._connection_generation
                        or not self._callback_client_current_locked(client, current_cfg)):
                    return
                if topic.startswith("Zendure/") and headunit_generation != self._headunit_generation:
                    return
                if topic == topics["manufacturer_soc_status"]:
                    # Same ingress and generation fences as other headunit
                    # observations, but no critical-group or command evidence.
                    self.state.bind_command_readback_context(current_cfg.get("DEVICE_ID"))
                    self.state.observe_manufacturer_soc_status(msg.payload, current_cfg,
                        retained=retain, epoch_s=now, receipt=received_monotonic)
                    if not primary_overlap:
                        return
                # A retained delivery is transport/diagnostic evidence, not a
                # new device measurement. Exact command topics still enter the
                # observation layer, but never the selected state or cache.
                command_topics = {
                    topics["smart_mode_state"]: ("smartMode", "smart_mode"),
                    topics["ac_mode_state"]: ("acMode", "ac_mode"),
                    topics["input_limit_state"]: ("inputLimit", "input_limit"),
                    topics["output_limit_state"]: ("outputLimit", "output_limit"),
                    topics["inverse_max_power_state"]: ("inverseMaxPower", None),
                    topics["charge_max_limit_number_state"]: ("chargeMaxLimit", None),
                    topics["charge_max_limit_sensor_state"]: ("chargeMaxLimit", None),
                    topics["grid_off_mode_number_state"]: ("gridOffMode", None),
                    topics["grid_off_mode_select_state"]: ("gridOffMode", None),
                    topics["grid_off_mode_sensor_state"]: ("gridOffMode", None),
                }
                if topic.startswith("Zendure/"):
                    # State may have independently observed an HTTP identity
                    # transition since the last bridge context synchronization.
                    self.state.bind_command_readback_context(current_cfg.get("DEVICE_ID"))
                    # The diagnostic admission watermark must also fence the
                    # actual selected-state and command cache updates.
                    if not self.state.track_zendure_mqtt_topic(topic, payload, retain,
                            self.zendure_topic_group(topic, topics), now=now,
                            received_monotonic=received_monotonic,
                            recovery_context=self.state.mqtt_recovery_context(current_cfg)):
                        return
                if topic in command_topics:
                    name, cache_key = command_topics[topic]
                    admitted = self.state.update_zendure_command_property(name, payload, "MQTT", now,
                        device_id=cfg.get("DEVICE_ID"), retained=retain, received_monotonic=received_monotonic)
                    if cache_key is not None and admitted:
                        cache_topic = topics[cache_key]
                        valid = evidence_value(name, payload, self.state._normalize_zendure_command_property(name, payload))
                        if valid is None:
                            self.last_device_readback_values.pop(cache_topic, None)
                            self.last_device_readback_epoch_by_topic.pop(cache_topic, None)
                        else:
                            self.last_device_readback_values[cache_topic] = ("ON" if valid == 1 else "OFF") if name == "smartMode" else valid
                            self.last_device_readback_epoch_by_topic[cache_topic] = now
                    return

                # Limit the admission change to Zendure's existing consumers;
                # unrelated primary-storage MQTT contracts remain untouched.
                if retain and topic.startswith("Zendure/sensor/") and self.zendure_topic_group(topic, topics) != "optional_diagnostics":
                    return
                if topic.startswith("Zendure/sensor/") and not retain:
                    self.state.mark_zendure_mqtt_sensor(now, now_text)

                if topic == topics["battery_soc"]:
                    accepted = self.state.observe_mqtt_soc(payload, current_cfg, update_epoch=now,
                        received_monotonic=received_monotonic, generation=(generation, headunit_generation))
                    if accepted and self.state.mqtt_battery_soc is not None and current_cfg.get("LOG_SOC", False):
                        self.log(f"[SOC] Zendure MQTT: {self.state.mqtt_battery_soc} %")

                elif topic == topics["pack_input_power"]:
                    self.state.observe_zendure_aux_power("MQTT", {"packInputPower": payload}, current_cfg,
                        update_epoch=now, received_monotonic=received_monotonic, generation=(generation, headunit_generation))

                elif topic == topics["output_home_power"]:
                    self.state.observe_zendure_ac("MQTT", {"outputHomePower": payload}, current_cfg,
                        update_epoch=now, received_monotonic=received_monotonic,
                        generation=(generation, headunit_generation))

                elif topic == topics["grid_input_power"]:
                    self.state.observe_zendure_ac("MQTT", {"gridInputPower": payload}, current_cfg,
                        update_epoch=now, received_monotonic=received_monotonic,
                        generation=(generation, headunit_generation))

                elif topic == topics["output_pack_power"]:
                    self.state.observe_zendure_aux_power("MQTT", {"outputPackPower": payload}, current_cfg,
                        update_epoch=now, received_monotonic=received_monotonic, generation=(generation, headunit_generation))

                elif topic == topics["grid_off_power"]:
                    self.state.observe_zendure_aux_power("MQTT", {"gridOffPower": payload}, current_cfg,
                        update_epoch=now, received_monotonic=received_monotonic, generation=(generation, headunit_generation))

                elif topic == topics["solar_input_power"]:
                    self.state.observe_zendure_aux_power("MQTT", {"solarInputPower": payload}, current_cfg,
                        update_epoch=now, received_monotonic=received_monotonic, generation=(generation, headunit_generation))

                elif topic == topics["hyper_tmp"]:
                    temp = zendure_temp_to_celsius(payload)
                    self.state.update_zendure_battery_metrics("MQTT", [{"pack_sn": cfg.get("DEVICE_ID", "headunit"), "temperature_c": temp, "temperature_raw": payload}],
                        update_epoch=now, received_monotonic=received_monotonic, cfg=current_cfg, generation=(generation, headunit_generation))

                elif mqtt_topic_matches_filter("Zendure/sensor/+/maxTemp", topic) and bool(topic.split("/")[2].strip()) and topic.split("/")[2] != cfg.get("DEVICE_ID"):
                    parts = topic.split("/")
                    pack_sn = parts[-2] if len(parts) >= 3 else "unknown"
                    temp = zendure_temp_to_celsius(payload)
                    self.state.update_zendure_battery_metrics("MQTT", [{"pack_sn": pack_sn, "temperature_c": temp, "temperature_raw": payload}],
                        update_epoch=now, received_monotonic=received_monotonic, cfg=current_cfg, generation=(generation, headunit_generation))

                elif mqtt_topic_matches_filter("Zendure/sensor/+/power", topic) and bool(topic.split("/")[2].strip()) and topic.split("/")[2] != cfg.get("DEVICE_ID"):
                    parts = topic.split("/")
                    pack_sn = parts[-2] if len(parts) >= 3 else "unknown"
                    self.state.update_zendure_battery_metrics("MQTT", [{"pack_sn": pack_sn, "power_w": payload}], update_epoch=now, received_monotonic=received_monotonic,
                        cfg=current_cfg, generation=(generation, headunit_generation))

                elif mqtt_topic_matches_filter("Zendure/sensor/+/socLevel", topic) and bool(topic.split("/")[2].strip()) and topic.split("/")[2] != cfg.get("DEVICE_ID"):
                    parts = topic.split("/")
                    pack_sn = parts[-2] if len(parts) >= 3 else "unknown"
                    self.state.update_zendure_battery_metrics("MQTT", [{"pack_sn": pack_sn, "soc_percent": payload}], update_epoch=now, received_monotonic=received_monotonic,
                        cfg=current_cfg, generation=(generation, headunit_generation))

                elif mqtt_topic_matches_filter("Zendure/sensor/+/state", topic) and bool(topic.split("/")[2].strip()) and topic.split("/")[2] != cfg.get("DEVICE_ID"):
                    parts = topic.split("/")
                    pack_sn = parts[-2] if len(parts) >= 3 else "unknown"
                    self.state.update_zendure_battery_metrics("MQTT", [{"pack_sn": pack_sn, "state": payload}], update_epoch=now, received_monotonic=received_monotonic,
                        cfg=current_cfg, generation=(generation, headunit_generation))

                elif second_battery_mqtt_source_enabled(cfg):
                    context = primary_mqtt_context(cfg)
                    if (retain or primary_generation != self._primary_generation
                            or context != primary_mqtt_context(current_cfg)):
                        return
                    values = {kind: parse_second_battery_value(kind, payload, cfg)
                              for kind, mapped in second_battery_topics(cfg).items()
                              if mapped and topic == mapped}
                    if values:
                        self._apply_primary_mqtt(values, context, now, now_text, received_monotonic)

        except Exception as exc:
            # Untrusted exception text may contain a payload or credential.
            # Keep a bounded diagnostic class/group, not the raw topic/serial.
            group = self.zendure_topic_group(topic, topics)
            reason = "INVALID_VALUE" if isinstance(exc, (ValueError, TypeError, OverflowError)) else "PROCESSING_ERROR"
            self.state.set_error(f"MQTT parse error: {group} ({reason})")
            self.log(f"[MQTT] Verarbeitung fehlgeschlagen: {group} ({reason})")

    def _apply_primary_mqtt(self, values, context, now, now_text, received_monotonic):
        with self.state.lock:
            s = self.state
            if context is None or context != primary_mqtt_context(self.config_getter()):
                return
            if s._mqtt_observation_age(time.monotonic(), received_monotonic) is None:
                return
            if (s.primary_storage_source_type != "mqtt" or s._primary_mqtt_context != context):
                s.primary_storage_source_type = "mqtt"
                s.invalidate_primary_mqtt_observations()
                s._primary_mqtt_context = context
                s.primary_storage_source_profile = context[0]
                s.primary_storage_template_id = ""
                s.primary_storage_endpoint = "MQTT"
                s.primary_storage_unit_id = None
                # A Modbus-only capability cannot survive a source change.
                s.primary_storage_current_discharge_floor_supported = False
                s.primary_storage_current_discharge_floor_soc_percent = None
                s.primary_storage_current_discharge_floor_source = ""
                s.primary_storage_current_discharge_floor_last_poll_ok = None
                s.primary_storage_current_discharge_floor_last_error_code = ""
                s.primary_storage_current_discharge_floor_last_update_epoch = None
                s.primary_storage_current_discharge_floor_last_update_monotonic = None
                s.primary_storage_current_discharge_floor_age_seconds = None
                s.primary_storage_current_discharge_floor_fresh = False
                s.primary_storage_current_discharge_floor_valid = False
                s.primary_storage_usable_soc_percent = None
                s.primary_storage_usable_soc_valid = False
            for kind, value in values.items():
                previous = s._primary_mqtt_receipts.get(kind)
                # A delayed or duplicate receipt must not rewrite newer evidence.
                if previous is not None and received_monotonic <= previous[0]:
                    continue
                if value is None:
                    # Preserve a per-property rejection watermark, without a valid age.
                    s._primary_mqtt_receipts[kind] = (received_monotonic, now, False)
                else:
                    s._primary_mqtt_receipts[kind] = (received_monotonic, now, True)
                if kind == "soc":
                    s.sma_battery_soc = value
                elif kind == "capacity":
                    s.sma_battery_capacity_kwh = value
                elif kind == "power":
                    s.primary_storage_last_attempt_epoch = now
                    s.primary_storage_last_attempt_monotonic = received_monotonic
                    s.primary_storage_last_poll_ok = value is not None
                    if value is None:
                        s.last_sma_battery_update_epoch = None
                        s.last_sma_battery_update_monotonic = None
                        s.last_sma_battery_update_time = "-"
                        s.primary_storage_data_available = s.evcc_data_available = False
                        s.second_battery_data_available = s.second_battery_data_fresh = s.second_battery_data_valid = False
                        s.second_battery_data_used_for_control = False
                        s.second_battery_data_age_seconds = None
                        s.second_battery_validity_reason = "SECOND_BATTERY_MISSING"
                        s.primary_storage_source_health = "DEGRADED"
                        s.primary_storage_last_error_code = "MQTT_POWER_INVALID"
                        continue
                    s.sma_battery_power = float(value)
                    s.evcc_data_available = s.primary_storage_data_available = True
                    s.last_sma_battery_update_epoch = now
                    s.last_sma_battery_update_monotonic = received_monotonic
                    s.last_sma_battery_update_time = now_text
                    s.primary_storage_source_health = "OK"
                    s.primary_storage_last_success_epoch = now
                    s.primary_storage_last_success_monotonic = received_monotonic
                    s.primary_storage_consecutive_failures = 0
                    s.primary_storage_last_error_code = ""

    def publish(self, topic: str, value: Any, force: bool = False, numeric: bool = True) -> bool:
        cfg = self.config_getter()
        min_change = int(cfg.get("MIN_COMMAND_CHANGE_W", 0))
        old = self.last_published_values.get(topic)

        if not force and old is not None:
            if numeric:
                try:
                    numeric_value = float(value)
                    numeric_old = float(old)
                    if numeric_value == numeric_old:
                        with self.state.lock:
                            self.state.last_mqtt_command_skipped = f"{topic.split('/')[-2]} -> {value}"
                        return False
                    if abs(numeric_value - numeric_old) < min_change and numeric_value != 0.0:
                        with self.state.lock:
                            self.state.last_mqtt_command_skipped = f"{topic.split('/')[-2]} -> {value}"
                        return False
                except Exception:
                    pass
            elif str(value) == str(old):
                return False

        if cfg.get("LOG_MQTT", False):
            self.log(f"[MQTT] {topic} -> {value}")

        try:
            result = self.client.publish(topic, str(value), retain=False)
        except Exception as exc:
            with self.state.lock:
                self.state.last_mqtt_command_skipped = f"PUBLISH_FAILED:{topic.split('/')[-2]} -> {value}"
            property_name = topic.split('/')[-2]
            safe_property = property_name if property_name in {"smartMode", "acMode", "inputLimit", "outputLimit"} else "command"
            self.log(f"[MQTT] Publish-Ausnahme: {safe_property} (PUBLISH_ERROR)")
            return False
        # Paho returns MQTTMessageInfo with rc=MQTT_ERR_SUCCESS on local
        # acceptance. Historical test doubles often return None; preserve that
        # compatibility while refusing to advance publish history on an explicit
        # non-zero rc.
        rc = getattr(result, "rc", 0)
        try:
            rc_code = int(rc)
            publish_ok = rc_code == int(getattr(mqtt, "MQTT_ERR_SUCCESS", 0))
        except Exception:
            rc_code = "UNKNOWN"
            publish_ok = not bool(rc)
        if not publish_ok:
            with self.state.lock:
                self.state.last_mqtt_command_skipped = f"PUBLISH_FAILED:{topic.split('/')[-2]} -> {value}"
            property_name = topic.split('/')[-2]
            safe_property = property_name if property_name in {"smartMode", "acMode", "inputLimit", "outputLimit"} else "command"
            self.log(f"[MQTT] Publish fehlgeschlagen rc={rc_code}: {safe_property}")
            return False

        previous = self.last_published_values.get(topic)
        self.last_published_values[topic] = value
        self.last_published_epoch_by_topic[topic] = time.time()
        with self.state.lock:
            self.state.last_mqtt_command = f"{topic.split('/')[-2]} -> {value}"
            self.state.mqtt_commands_sent += 1
            if topic == self.topics(cfg)["ac_mode"] and previous is not None and str(previous) != str(value):
                self.state.command_ac_mode_change_count += 1
        return True

    def set_smart_mode(self, enabled: bool = True, force: bool = False) -> bool:
        # Hardware-safety invariant: the dynamic ZEC runtime may only enable
        # volatile Smart Mode. Disabling it would allow subsequent high-frequency
        # limit changes to become persistent flash writes and could also interfere
        # with an active off-grid/backup load. A future administrative release
        # action must use a separate, explicit path rather than this runtime setter.
        if not bool(enabled):
            raise ValueError("ZEC runtime darf smartMode nicht deaktivieren")
        return self.publish(self.topics()["smart_mode"], "ON", force=force, numeric=False)

    def set_ac_mode(self, mode: str, force: bool = False) -> bool:
        return self.publish(self.topics()["ac_mode"], mode, force=force, numeric=False)

    def set_input_limit(self, watts: int, force: bool = False) -> bool:
        return self.publish(self.topics()["input_limit"], int(watts), force=force, numeric=True)

    def set_output_limit(self, watts: int, force: bool = False) -> bool:
        return self.publish(self.topics()["output_limit"], int(watts), force=force, numeric=True)
