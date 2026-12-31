# SPDX-License-Identifier: AGPL-3.0-or-later
"""Owner-side command transitions. This component has no writer of its own."""
import time
import uuid
from pathlib import Path

from command_continuity import (CommandContinuityAnchor, CommandSessionMarker,
                                HttpZeroRecoveryBudget, SmartActivationMarker)
from command_lifecycle import LOCAL_REJECTED, OUTCOME_UNKNOWN
from mqtt_bridge import MqttBridge
from zendure_local_api import local_api_identity_status


class CommandRecovery:
    """Runs on the controller owner. Admin requests only reserve work for a cycle."""

    def channel_context(self, target):
        from zen_http_command import binding, selected
        from evcc_interlock import private_file
        from freshness import mqtt_current_diagnostic_evidence
        context = self.reset_context()
        cfg, _, current = context[:3]
        st, bridge = self.state, self.mqtt
        if target not in ("HTTP", "MQTT") or target == current:
            raise ValueError("Bitte den anderen Schreibkanal wählen.")
        if (bridge.evcc is not None or st.evcc_interlock != "OFF"
                or private_file(Path.home() / ".zec-evcc-binding") not in (None, "OFF")):
            raise ValueError("EVCC benötigt HTTP. Die bestehende Kopplung bleibt erhalten.")
        if (st.has_unresolved_write or st.http_stop_pending or st.http_report_issue or st.http_device_issue
                or st.command_continuity_arm_failed or self._smart_attempt_pending or st.smart_activation_pending
                or self._late_effect_guard_active or st.command_not_effective_active or st.command_uncertain_mqtt_active
                or self._command_reset_request or getattr(self, "_evcc_change", None)
                or self._http_zero_budget_dirty or not self.soc_is_fresh(cfg)):
            raise ValueError("Offene Schutzprüfung oder unklare Wirkung. Befehlsstatus prüfen.")
        home = Path.home()
        try:
            identity = binding(cfg)
            direct = selected(cfg, home) is not None
        except Exception:
            raise ValueError("Lokale API, Telemetrie, private IP und Gerätebindung prüfen.") from None
        if direct != (current == "HTTP") or direct != (bridge.http_writer is not None):
            raise ValueError("Gespeicherter Kanal und laufender Dienst weichen ab. Bindung prüfen.")
        if (self._unresolved_incident_journal.http_stop_incident(identity["sn"])
                or self._unresolved_incident_journal.load_unresolved_command_history() != (None, None)
                or SmartActivationMarker(context[-1]).load() != (False, None)
                or CommandContinuityAnchor(context[-1]).load() != (False, None)):
            raise ValueError("Altauftrag im Journal. Erst den offenen Vorgang prüfen.")
        if target == "MQTT":
            snap = st.snapshot()
            if st.zendure_command_smart_mode != 1:
                raise ValueError("MQTT kann SmartMode nicht sicher aktivieren. HTTP beibehalten.")
            if mqtt_current_diagnostic_evidence(snap) is not True or not snap.get("mqtt_command_path_valid"):
                raise ValueError("MQTT-Livedaten fehlen. Broker und Geräteverbindung prüfen.")
        group = st.qualified_neutral_receipt_group(cfg, 15, 0, local_reset=True)
        worker = self.zendure_api_worker
        report = worker.latest_snapshot() if worker else None
        data = report.successful_data if report and report.latest_attempt_ok else None
        if (not group or not data or data.device_sn != identity["sn"] or not data.command_stamp
                or not data.command_stamp[2] or data.http_device_issue or data.grid_off_mode not in (0, 2)
                or report.successful_data_config_generation != worker.config_generation
                or self._last_applied_local_api_success_sequence != report.data_success_sequence
                or not report.last_success_monotonic or not 0 <= time.monotonic() - report.last_success_monotonic <= 15
                or data.smart_mode != st.zendure_command_smart_mode
                or direct and (group[0][1][0] != "HTTP" or group[0][2][0] != "Lokale API")):
            raise ValueError("Frische neutrale Rückmeldung beider Leistungsrichtungen abwarten.")
        return context, target, group[0], bridge.command_context()[:3]

    def request_channel(self, expected):
        with self.state.lock:
            if (getattr(self, "_channel_request", None) or self.reset_context() != expected[0]
                    or getattr(self, "_evcc_change", None) or self._command_reset_request):
                raise ValueError("Zustand geändert. Erneut prüfen.")
            self._channel_request = (expected, time.monotonic() + 30)
            self.state.channel_result = "Kanalwechsel wird geprüft. STOP/HOLD beibehalten."

    def _apply_channel(self, cfg):
        from zen_http_command import save_channel
        expected, expiry = self._channel_request
        target = expected[1]
        st = self.state

        def verify():
            if time.monotonic() >= expiry or expected[0][0] != cfg or expected != self.channel_context(target):
                raise ValueError("Zustand geändert. Bitte erneut prüfen.")

        def freeze():
            verify()
            with st.lock:
                if self.reset_context() != expected[0] or st.has_unresolved_write:
                    raise ValueError("Offener Auftrag. Erneut prüfen.")
                st.command_channel_pending = target

        try:
            verify()
            save_channel(cfg, Path.home(), target, freeze)
            st.channel_result = target + " gespeichert. STOP/HOLD beibehalten und Controller neu starten."
        except Exception as exc:
            if st.command_channel_pending:
                st.channel_result = "Speicherstand unklar. STOP/HOLD beibehalten und Kanaldatei prüfen."
            else:
                st.channel_result = "Abgelehnt. " + (str(exc) if type(exc) is ValueError else "Bindung und Journal prüfen.")
        finally:
            self._channel_request = None

    def _evcc_idle_pair_only(self, cfg):
        # Adding a veto to an unpaired controller cannot issue a command.
        # Never use this evidence for removing a veto, resetting or dispatching.
        st = self.state
        if (self.mqtt.evcc is not None or not self.zendure_api_worker
                or st.http_device_issue != "FAULT_2_IDLE"
                or not st.zendure_local_api_snapshot_valid or st.zendure_local_api_snapshot_stale):
            return False
        report = self.zendure_api_worker.latest_snapshot()
        d = report.successful_data
        group = st.qualified_neutral_receipt_group(cfg, 15, 0, local_reset=True)
        return bool(report.latest_attempt_ok and d and d.command_stamp
            and d.device_sn == cfg.get("DEVICE_ID") and d.http_device_issue == "FAULT_2_IDLE"
            and report.successful_data_config_generation == self.zendure_api_worker.config_generation
            and report.data_success_sequence == self._last_applied_local_api_success_sequence
            and d.smart_mode == st.zendure_command_smart_mode == 0
            and st._command_core_source == "Lokale API" and group and group[0][2][0] == "Lokale API"
            and all(t == report.last_success_monotonic for t in group[1]))

    def evcc_context(self):
        context = self.reset_context()
        cfg = context[0]
        if (not self._direct_http() or self.state.has_unresolved_write or self._late_effect_guard_active
                or self._smart_attempt_pending or self._command_reset_request is not None
                or self.state.http_report_issue or not self.soc_is_fresh(cfg)
                or not (self._smart_evidence(cfg) or self._evcc_idle_pair_only(cfg))
                or not self.state.qualified_neutral_receipt_group(cfg, 15, 0, local_reset=True)):
            raise ValueError("STOP/HOLD, HTTP und bestätigte Neutralität erforderlich.")
        return context, self.mqtt.evcc

    def request_evcc_change(self, context, pin):
        with self.state.lock:
            if ((pin == "OFF" and self.mqtt.evcc is None) or
                    getattr(self, "_evcc_change", None) or context != self.evcc_context()):
                raise ValueError("Zustand geändert. Erneut prüfen.")
            self._evcc_change = context, pin

    def _apply_evcc_change(self, cfg):
        from pathlib import Path
        from evcc_interlock import save_pin, configured, Blocked
        expected, pin = self._evcc_change
        try:
            if expected != self.evcc_context() or expected[0][0] != cfg:
                raise ValueError()
            home = Path.home()
            previous = self.mqtt.evcc
            # Even a failed fsync after rename must not leave the live sender unguarded.
            self.mqtt.evcc_generation = None
            self.mqtt.evcc = Blocked(cfg)
            if previous is not None:
                previous.stopped.set()
            save_pin(home, pin)
            replacement = configured(cfg, home)
            if isinstance(replacement, Blocked) or (replacement is None) != (pin == "OFF") or (
                    replacement is not None and replacement.pin != pin):
                raise ValueError()
            if replacement is not None:
                replacement.start()
            self.mqtt.evcc_generation = None
            self.mqtt.evcc = replacement
            self._evcc_opt_out_ramp = replacement is None
            self._evcc_ramp_start = None
            self._smart_window = None
            self._queued_active_resync = None
            self.state.evcc_interlock = "START" if replacement else "OFF"
            self.state.add_event("EVCC · " + self.state.evcc_interlock)
            self.state.evcc_pair_result = "Gespeichert. STOP/HOLD bleibt aktiv."
        except Exception:
            if isinstance(self.mqtt.evcc, Blocked):
                self.state.evcc_interlock = "BINDING_ERROR"
            self.state.evcc_pair_result = "Speichern fehlgeschlagen. STOP/HOLD beibehalten und Bindung prüfen."
        finally:
            self._evcc_change = None

    def _external_veto(self, cfg):
        gate = getattr(self.mqtt, "evcc", None)
        return gate is not None and (not self._direct_http() or
            not gate.permits(cfg, getattr(self.mqtt, "evcc_generation", None)))

    def _return_wait_reason(self, cfg, release):
        """One acquired report for identity, freshness, command and both AC channels."""
        st = self.state
        if st.has_unresolved_write:
            return "WRITE"
        if self._late_effect_guard_active:
            return "LATE"
        worker = self.zendure_api_worker
        report = worker.latest_snapshot() if worker else None
        if not report or not report.latest_attempt_ok or not report.successful_data:
            return "FETCH"
        data = report.successful_data
        if (data.device_sn != cfg.get("DEVICE_ID") or
                report.successful_data_config_generation != worker.config_generation):
            return "IDENTITY"
        if st.http_report_issue or not data.command_stamp:
            return "REPORT"
        if (not st.zendure_local_api_snapshot_valid or st.zendure_local_api_snapshot_stale
                or report.last_success_monotonic is None
                or not 0 <= time.monotonic() - report.last_success_monotonic <= 15):
            return "AGE"
        if (release is None or report.last_success_request_started_monotonic is None
                or not release < report.last_success_request_started_monotonic <= report.last_success_monotonic):
            return "BEFORE"
        if type(data.grid_off_mode) is not int or data.grid_off_mode not in (0, 2):
            return "OFFGRID"
        if data.http_device_issue:
            return "DEVICE"
        if not data.command_stamp[2]:
            return "NEUTRAL"
        if not self.soc_is_fresh(cfg):
            return "SOC"
        if not self._smart_evidence(cfg, report):
            return "CORE"
        group = st.qualified_neutral_receipt_group(cfg, 15, 0, local_reset=True)
        if (not group or group[0][2][0] != "Lokale API"
                or any(t != report.last_success_monotonic for t in group[1])):
            return "POWER"
        return ""

    def _sync_external_owner(self, cfg):
        gate = getattr(self.mqtt, "evcc", None)
        if gate is None:
            return
        reason, epoch, release = gate.status(cfg)
        st = self.state
        st.evcc_readback_reason = ""
        if not self._direct_http():
            reason = "HTTP_REQUIRED"
        elif reason == "READBACK":
            st.evcc_readback_reason = self._return_wait_reason(cfg, release)
            if not st.evcc_readback_reason:
                if gate.confirm(epoch) and gate.permits(cfg, epoch):
                    # One newly witnessed handover. Never clear a durable
                    # reservation, mismatch fence, uncertain write or cooldown.
                    digest = self._unresolved_binding_digest(self._unresolved_write_binding(cfg))
                    for key in tuple(self._http_zero_recovery_attempts):
                        if self._http_zero_budget_bindings.get(key) == digest:
                            self._recovery_ready.add(key)
                reason, epoch, release = gate.status(cfg)
        if st.evcc_interlock != reason:
            st.add_event("EVCC · " + reason)
        st.evcc_interlock = reason
        if reason == "NORMAL":
            if self.mqtt.evcc_generation != epoch:
                self._evcc_ramp_start = None
            self.mqtt.evcc_generation = epoch
            return
        self.mqtt.evcc_generation = None
        st.smart_observed_after_unknown = False
        self._active_resync_in_cycle = self._queued_active_resync = None
        self._smart_window = None
        self._http_zero_mismatch_window = None
        self._recovery_ready.clear()
        st.add_limiter("EXTERNAL_EVCC_OVERRIDE")
        # Withdraw only our own formerly active instruction. Never assert a
        # direction or emulate an external power command during a veto.
        if self._desired_command_batch and self._desired_command_batch.signed_target_w:
            self._publish_neutralization("EXTERNAL_EVCC_OVERRIDE")

    def _observe_external_stop(self, cfg, batch):
        """Keep an EVCC takeover separate from permission to reset a register."""
        if not self._external_veto(cfg):
            return False
        writer = self.mqtt.http_writer
        if not writer.stop_pending and (batch.reason == "EXTERNAL_EVCC_OVERRIDE" or writer.owned_limit):
            writer.require_owned_stop()
            self.state.http_stop_pending = True
            self.state.command_effect_confirmed = False
        return True

    def _wait_for_stop(self, batch):
        self._record_desired_command_batch(batch, (), forced=False, publish_event="COMMAND_STATE_WAITING")
        return ()

    def _owned_stop_field(self, cfg, context, unresolved, local_pending):
        """Identify one still-owned register. Recheck the device again at dispatch."""
        writer = self.mqtt.http_writer
        st = self.state
        if (st.http_report_issue or not st.zendure_local_api_snapshot_valid
                or not st.zendure_local_api_latest_attempt_ok or st.zendure_local_api_snapshot_stale
                or st.zendure_local_api_identity_status != "MATCHED"):
            writer.withdrawal = None
        field = writer.stop_field()
        if (field is None or local_pending or not self._config_control_allowed()
                or not self.mqtt.permits_stop(cfg, writer, field)):
            return None
        if unresolved:
            # An ambiguous write cannot authorize power. In the same live
            # session only, reconcile its register to zero while we control it.
            pending = st.command_unresolved_write
            if (not pending or pending.count != 1 or pending.multiple_bindings
                    or st.command_unresolved_write_history
                    or pending.binding != self._unresolved_write_binding(cfg)
                    or not writer.unconfirmed_limit):
                return None
            receipt = pending.latest
            if (receipt.status != OUTCOME_UNKNOWN or not receipt.attempted
                    or receipt.connection_generation != context[1] or receipt.headunit_generation != context[2]
                    or (receipt.field, receipt.value) != writer.unconfirmed_limit[:2]
                    or field != receipt.field or writer.withdrawal[0] not in (writer.owned_limit, writer.unconfirmed_limit)
                    or writer.last_worker_start is None
                    or writer.last_worker_start <= receipt.finished_monotonic_ns / 1e9):
                return None
            return field
        saved = self._last_active_dispatch_for_fence
        accepted = st.command_last_accepted_dispatch
        if not saved or not accepted:
            return None
        if (saved[2] != accepted.event_id or not accepted.active_limit_accepted
                or saved[1] != self._unresolved_write_binding(cfg)
                or saved[0].headunit_generation != context[2]
                or saved[0].connection_generation != context[1]
                or (saved[0].field, saved[0].value) != writer.owned_limit[:2]):
            return None
        return field

    def _only_smart_unknown(self, cfg):
        """A lost activation reply carries no ZEC power request to withdraw."""
        st = self.state
        pending = st.command_unresolved_write
        return bool(self._direct_http() and pending and pending.count == 1
                    and pending.latest.field == "smart_mode" and pending.latest.attempted
                    and pending.latest.status == OUTCOME_UNKNOWN and not pending.multiple_bindings
                    and pending.binding == self._unresolved_write_binding(cfg)
                    and st.command_unresolved_write_history is None)

    def _smart_evidence(self, cfg, report=None, *, observe_unknown=False):
        st = self.state
        worker = self.zendure_api_worker
        if (not worker or self._late_effect_guard_active or st.http_report_issue
                or st.http_stop_pending or st.zendure_local_api_snapshot_stale
                or (st.has_unresolved_write and not (observe_unknown and self._only_smart_unknown(cfg)))):
            return None
        if report is None:
            report = worker.latest_snapshot()
        data = report.successful_data
        if (not report.latest_attempt_ok or not data or not data.command_stamp or data.http_device_issue
                or data.device_sn != cfg.get("DEVICE_ID") or not st.zendure_local_api_snapshot_valid
                or report.successful_data_config_generation != worker.config_generation
                or report.data_success_sequence != self._last_applied_local_api_success_sequence
                or not st.zendure_command_state_complete or data.smart_mode != st.zendure_command_smart_mode
                or st._command_core_source != "Lokale API"):
            return None
        if observe_unknown:
            receipt = st.command_unresolved_write.latest
            started = report.last_success_request_started_monotonic
            if (data.smart_mode != 1 or not data.command_stamp[2] or data.grid_off_mode not in (0, 2)
                    or started is None or started <= receipt.finished_monotonic_ns / 1e9
                    or receipt.headunit_generation != self.mqtt._headunit_generation
                    or receipt.connection_generation != self.mqtt.command_generation
                    or not self._post_operation_neutral_group(cfg, receipt.finished_monotonic_ns / 1e9,
                                                             0, http_only=True)):
                return None
        if data.smart_mode == 0:
            group = st.qualified_neutral_receipt_group(cfg, 15, 0, local_reset=True)
            if (not data.command_stamp[2] or type(data.grid_off_mode) is not int
                    or data.grid_off_mode not in (0, 2) or not group
                    or group[0][2][0] != "Lokale API" or any(t != report.last_success_monotonic for t in group[1])):
                return None
        return ((data.device_sn, worker.config_generation, data.smart_mode, cfg.get("ZENDURE_LOCAL_IP"), data.grid_off_mode),
                data.command_stamp[:2], report.last_success_monotonic)

    @staticmethod
    def _advance_window(w, evidence):
        key, stamp, mono = evidence
        if not w or w[0] != key or mono - w[2] > 15:
            return (key, stamp, mono, mono, 1)
        if mono > w[2] and stamp[0] > w[1][0] and stamp[1] > w[1][1]:
            return (key, stamp, mono, w[3], w[4]+1)
        return w

    def _cancel_auto_return(self):
        if getattr(self, "_auto_incident", None):
            self._auto_incident = self._auto_window = None
            self.state.command_reset_status = ""

    def _auto_sample(self, cfg):
        st = self.state
        pending, writer, worker, generation = self._auto_incident
        r = pending.latest
        if (cfg.get("MANUAL_MODE") != "AUTO" or self.config_manager.get().get("MANUAL_MODE") != "AUTO"
                or not self._direct_http() or writer is not self.mqtt.http_writer
                or worker is None or worker is not self.zendure_api_worker or worker.config_generation != generation
                or pending is not st.command_unresolved_write or st.command_unresolved_write_history
                or pending.count != 1 or pending.multiple_bindings or pending.binding != self._unresolved_write_binding(cfg)
                or r.headunit_generation != self.mqtt._headunit_generation or r.connection_generation != self.mqtt.command_generation
                or not r.attempted or r.status != OUTCOME_UNKNOWN):
            self._cancel_auto_return()
            return None
        if (writer.stop_pending or st.http_stop_pending or st.http_report_issue or st.http_device_issue
                or st.command_continuity_arm_failed or st.command_channel_pending or self._late_effect_guard_active
                or st.command_not_effective_active or self.mqtt._command_publish_inflight or self.mqtt._pending_commands
                or self._last_persisted_unresolved is not pending or not self._config_control_allowed()
                or not self.soc_is_fresh(cfg) or not self._unresolved_current_neutral(cfg)):
            return None
        barrier = r.finished_monotonic_ns / 1e9
        guard = self.mqtt.evcc
        epoch = None
        if guard:
            reason, epoch, release = guard.status(cfg)
            if reason not in ("NORMAL", "READBACK") or release is None:
                return None
            # READBACK means stable EVCC release. ZEC still needs its own
            # neutral evidence, and normal dispatch always requires NORMAL.
            barrier = max(barrier, release)
        report = worker.latest_snapshot()
        d = report.successful_data
        if (not report.latest_attempt_ok or not d or not d.command_stamp or not d.command_stamp[2]
                or report is not worker.latest_snapshot()
                or d.grid_off_mode not in (0, 2) or d.device_sn != cfg.get("DEVICE_ID")
                or not self._post_operation_neutral_group(cfg, barrier, 0, http_only=True)):
            return None
        return (guard, epoch, d.ac_mode, d.grid_off_mode), d.command_stamp[:2], report.last_success_monotonic

    def _observe_auto_return(self, cfg):
        evidence = self._auto_sample(cfg)
        if not evidence:
            self._auto_window = None
            if self._auto_incident:
                self.state.command_reset_status = "AUTO prüft die Rückmeldung. Bei weiterem Leistungsfluss in der Zendure-App stoppen. Stop/Hold verhindert den Wiederanlauf."
            return
        st = self.state
        st.command_reset_status = "AUTO prüft den Stillstand. Bei stabilen 0 W regelt ZEC selbst weiter. Stop/Hold bricht das ab."
        w = self._auto_window = self._advance_window(self._auto_window, evidence)
        if w[4] < 3 or w[2] - w[3] < 6:
            return
        pending = st.command_unresolved_write
        binding = self._unresolved_binding_digest(pending.binding)

        def retire():
            if self._auto_sample(cfg) != evidence:
                raise ValueError("Observation changed")
            if pending.latest.field == "smart_mode":
                SmartActivationMarker(st.instance_owner_lock_path).retire(binding)
            self._unresolved_continuity_anchor.retire(binding)

        try:
            self._unresolved_incident_journal.resolve_auto_incident(self._unresolved_incident_id, retire)
        except Exception as exc:
            self._cancel_auto_return()
            st.command_reset_status = "Auto-Fortsetzung abgebrochen. Stop/Hold wählen und Befehlsstatus prüfen."
            self.log(f"[AUTO] {type(exc).__name__}")
            return
        self._cancel_auto_return()
        with st.lock:
            if st.command_unresolved_write is not pending:
                return
            st.command_unresolved_write = self._last_persisted_unresolved = self._unresolved_incident_id = None
            st.command_unresolved_persistence = "AVAILABLE"
            self._last_active_dispatch_for_fence = self._issued_http_context = None
            self._desired_command_batch = self._queued_active_resync = self._active_resync_in_cycle = None
            self._unresolved_zero_last_attempt_monotonic = None
            if pending.latest.field == "smart_mode":
                st.smart_activation_pending = self._smart_attempt_pending = False
                st.smart_observed_after_unknown = False
            # No moving average from before the interruption may create demand.
            # Keep original receipt times, history storage and grid source intact.
            st.power_history.clear()
            st.command_reset_status = "Stillstand bestätigt. AUTO berechnet den aktuellen Bedarf."
            st.add_event(st.command_reset_status)

    def _observe_smart_transition(self, cfg):
        st = self.state
        marker = SmartActivationMarker(st.instance_owner_lock_path)
        binding = self._unresolved_binding_digest(self._unresolved_write_binding(cfg))
        try:
            if self._smart_attempt_pending is None:
                self._smart_attempt_pending = marker.load()[0]
            unknown = self._only_smart_unknown(cfg)
            st.smart_observed_after_unknown = False
            evidence = self._smart_evidence(cfg, observe_unknown=unknown)
            if not evidence:
                self._smart_window = None
                return
            key, stamp, mono = evidence
            w = self._smart_window = self._advance_window(self._smart_window, evidence)
            if key[2] == 1 and self._smart_attempt_pending and w[4] >= 3 and mono - w[3] >= 6:
                if unknown:
                    # This observer cannot close an incident or grant power.
                    st.smart_observed_after_unknown = marker.load() == (True, binding)
                    return
                marker.retire(binding)
                self._smart_attempt_pending = False
        except (OSError, ValueError):
            self._smart_attempt_pending = True
            st.http_command_status = "SMART_HISTORY_UNAVAILABLE"

    def _smart_reservation(self, cfg, batch, cooldown):
        w = self._smart_window
        if (not w or w[0][2] != 0 or w[4] < 3 or w[2]-w[3] < 6
                or self._smart_attempt_pending or not batch.signed_target_w
                or self._smart_last_attempt is not None and time.monotonic()-self._smart_last_attempt < cooldown):
            return None
        def current():
            return (self._direct_http() and self._config_control_allowed() and self.config_manager.get() == cfg
                    and cfg.get("MANUAL_MODE") != "STOP_HOLD" and not self.state.has_unresolved_write
                    and not self._late_effect_guard_active and self.soc_is_fresh(cfg)
                    and self._smart_evidence(cfg) == w[:3] and 0 <= time.monotonic()-w[2] <= 15)
        owned = []
        def reserve():
            if not current() or self._smart_attempt_pending:
                return False
            try:
                marker = SmartActivationMarker(self.state.instance_owner_lock_path)
                if marker.load()[0]:
                    self._smart_attempt_pending = True
                    return False
                binding = self._unresolved_binding_digest(self._unresolved_write_binding(cfg))
                if marker.record_open(binding) != binding:
                    raise ValueError("SmartMode binding changed")
                owned.append((marker, binding))
                self._smart_attempt_pending = True
                self.state.smart_activation_pending = True
                self._smart_last_attempt = time.monotonic()
                return current()
            except (OSError, ValueError):
                self._smart_attempt_pending = True
                self.state.http_command_status = "SMART_HISTORY_UNAVAILABLE"
                return False
        def cancel_unsent(receipt, sequence):
            # Only the synchronous rejection for THIS reservation can undo it.
            # A crash, old marker, lost response or attempted POST remains fenced.
            if (len(owned) != 1 or receipt.field != "smart_mode"
                    or receipt.status != LOCAL_REJECTED or receipt.attempted is not False
                    or sequence is None or receipt.dispatch_sequence_id != sequence
                    or not self.state.instance_owner_active):
                return
            marker, binding = owned.pop()
            try:
                marker.retire(binding)
            except (OSError, ValueError):
                self.state.http_command_status = "SMART_HISTORY_UNAVAILABLE"
                return
            self.state.smart_activation_pending = self._smart_attempt_pending = False
            self._smart_window = None
            self.state.http_command_status = "SMART_CANCELLED_BEFORE_SEND"
        return reserve, cancel_unsent

    def reset_context(self):
        cfg = self.config_manager.get()
        st = self.state
        with st.lock:
            if st.command_channel_pending:
                raise ValueError("Kanalwechsel ausstehend. STOP/HOLD beibehalten und Dienst neu starten.")
            if (not st.instance_owner_active or not isinstance(self.mqtt, MqttBridge)
                    or self._unresolved_incident_journal is None or cfg.get("HEADLESS_MODE")
                    or cfg.get("MANUAL_MODE") != "STOP_HOLD" or st.current_mode != "STOP_HOLD"
                    or st.command_desired_signed_target_w != 0 or not self._config_control_allowed()):
                raise ValueError("Zuerst STOP/HOLD speichern und den Halt abwarten.")
            if self.mqtt._pending_commands or self.mqtt._command_publish_inflight:
                raise ValueError("Lokale Übertragung läuft noch. Danach erneut prüfen.")
            return (dict(cfg), st._command_dispatch_session_id, st.command_transport,
                    st.command_unresolved_write, st.command_publish_event_id,
                    self.mqtt._headunit_generation, st.instance_owner_lock_path)

    def request_command_reset(self, expected):
        # The web thread can only enqueue a short-lived request. No device I/O.
        with self.state.lock:
            if (self._command_reset_request is not None or getattr(self, "_channel_request", None) or getattr(self, "_evcc_change", None)
                    or self.reset_context() != expected):
                raise ValueError("Vorgang läuft oder Zustand geändert. Status aktualisieren.")
            self._command_reset_request = (expected, time.monotonic(), None)
            self.state.command_reset_status = "Prüfe neue neutrale Geräteberichte. STOP/HOLD beibehalten."

    def _service_command_reset(self, cfg):
        st = self.state
        expected, start, window = self._command_reset_request
        try:
            if expected != self.reset_context() or cfg != expected[0]:
                raise ValueError()
        except ValueError:
            self._command_reset_request = None
            st.command_reset_status = "Abgebrochen. Betriebsart, Übertragung oder Gerät hat sich geändert."
            return
        if time.monotonic() - start > 90:
            self._command_reset_request = None
            st.command_reset_status = "Keine stabile Neutralität nachgewiesen. Geräteverbindung und beide Leistungsrichtungen prüfen."
            return
        # A local reset can retire old data even at SmartMode 0. No permission
        # for a mode change or a power operation follows from this observation.
        cfg_age = max(5, int(cfg.get("ZENDURE_COMMAND_STATE_FRESH_SECONDS", 30)))
        group = st.qualified_neutral_receipt_group(cfg, cfg_age, 0, local_reset=True)
        if self._direct_http() and (self.mqtt.http_writer.stop_pending or st.http_device_issue
                or st.http_report_issue or st.evcc_interlock not in ("OFF", "NORMAL", "READBACK")):
            group = None
        if group and self._direct_http() and (group[0][1][0] != "HTTP" or group[0][2][0] != "Lokale API"):
            group = None
        if group and (group[0][1][0] == "HTTP" or group[0][2][0] == "Lokale API"):
            worker = self.zendure_api_worker
            report = worker.latest_snapshot() if worker else None
            stamps = (group[1][:4] if group[0][1][0] == "HTTP" else ()) + (
                group[1][4:] if group[0][2][0] == "Lokale API" else ())
            if (not report or not report.latest_attempt_ok or report.successful_data is None
                    or (self._direct_http() and (not report.successful_data.command_stamp
                        or not report.successful_data.command_stamp[2]
                        or report.successful_data.grid_off_mode not in (0, 2)
                        or report.data_success_sequence != self._last_applied_local_api_success_sequence))
                    or report.successful_data_config_generation != worker.config_generation
                    or local_api_identity_status(report.successful_data.device_sn, cfg.get("DEVICE_ID")) != "MATCHED"
                    or (report.last_success_request_started_monotonic or 0) <= start
                    or any(t != report.last_success_monotonic for t in stamps)):
                group = None
        if not group or min(group[1]) <= start:
            self._command_reset_request = (expected, start, None)
            return
        ctx, times = group
        if window is None or ctx != window[0] or any(t < prev or t-prev > 15 for t,prev in zip(times, window[2])):
            window = (ctx, times, times, 1)
        elif all(t > prev for t,prev in zip(times, window[2])):
            window = (ctx, window[1], times, window[3]+1)
        self._command_reset_request = (expected, start, window)
        if window[3] < 3 or min(t-first for t,first in zip(window[2],window[1])) < 6:
            return
        from command_continuity import archive_command_markers
        reset_id = str(uuid.uuid4())
        journal = self._unresolved_incident_journal
        try:
            if self.reset_context() != expected:
                raise ValueError()
            journal.record_command_reset(reset_id)
            archive_command_markers(st.instance_owner_lock_path, reset_id)
            if (self.reset_context() != expected or st.qualified_neutral_receipt_group(cfg, cfg_age, 0, local_reset=True) != group
                    or self._direct_http() and self.zendure_api_worker.latest_snapshot() is not report):
                raise ValueError()
            journal.record_command_reset(reset_id, complete=True)
        except Exception as exc:
            with st.lock:
                st.command_unresolved_write_history = {"state":"RESET_INCOMPLETE", "historical_only":True}
                st.command_unresolved_persistence = "DEGRADED"
                self._unresolved_history_binding = None
                self._command_reset_request = None
                st.command_reset_status = "Reset unvollständig. Lokalen Speicher und Status prüfen, dann erneut anfordern."
            self.log(f"[COMMAND_RESET] {type(exc).__name__}")
            return
        with st.lock:
            self._ensure_command_lifecycle_attrs(new_session=True)
            self._issued_http_context = self._last_persisted_unresolved = None
            self._unresolved_incident_id = self._unresolved_persist_retry_after_monotonic = None
            self._unresolved_history_binding = self._command_session_retry_after = None
            self._unresolved_history_started_monotonic = time.monotonic()
            self._unresolved_continuity_anchor = CommandContinuityAnchor(st.instance_owner_lock_path)
            self._http_zero_budget_anchor = HttpZeroRecoveryBudget(st.instance_owner_lock_path)
            self._command_session_marker = CommandSessionMarker(st.instance_owner_lock_path)
            self._command_session_marker._own_clean_start = True  # all old files archived by this owner
            self._active_resync_in_cycle = None
            self.mqtt.last_published_values.clear()
            self.mqtt.last_published_epoch_by_topic.clear()
            self.mqtt._pending_completed_monotonic = None
            self._clear_command_not_effective_locked()
            st._command_dispatch_session_id = uuid.UUID(reset_id).hex
            st.command_last_dispatch_record = st.command_last_accepted_dispatch = None
            st.command_unresolved_write = st.command_unresolved_write_history = None
            st.command_continuity_arm_failed = st.command_uncertain_mqtt_active = False
            st.command_late_effect_guard_active = st.command_effect_confirmed = False
            st.command_unresolved_persistence = "AVAILABLE"
            st.command_resync_suppressed_reason = ""
            st.command_publish_event_id = 0
            st.http_command_status = "IDLE"
            st.smart_activation_pending = False
            st.smart_observed_after_unknown = False
            st.command_reset_status = "Lokale Sperren zurückgesetzt. STOP/HOLD bleibt aktiv. Gerätewirkung separat prüfen."
            self._command_reset_request = None

