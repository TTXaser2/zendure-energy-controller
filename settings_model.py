# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 Eduard Fuchs <info@eduardfuchs.de>

from __future__ import annotations

from typing import Any, Dict, List, Mapping, Optional

from settings_registry import (
    SETTINGS_BY_KEY, Visibility, ApplyClass, Editability, DefaultClass, ResetPolicy,
    Applicability, iter_operational_settings,
)
from settings_help import (CATEGORY_GROUPS, CATEGORY_DESCRIPTIONS, SECTION_ORDER_OVERRIDES, SETTING_ORDER_OVERRIDES, LABEL_OVERRIDES, DEPENDENCY_RULES, HANDBOOK_GLOSSARY, build_category_specs, build_section_specs)
from settings_runtime import SettingsRuntimeManager
from settings_codecs import diagnostic_json_value
from settings_service import ISSUE_MESSAGES

CATEGORY_SPECS = build_category_specs()


def _operational_specs():
    return tuple(iter_operational_settings())


def _applicability_rule(spec: Any) -> Optional[Dict[str, Any]]:
    if spec.applicability is Applicability.PRIMARY_STORAGE_ENABLED:
        return {"key": "SECOND_BATTERY_INTEGRATION_ENABLED", "equals": True}
    return None


def _is_applicable(spec: Any, configured: Mapping[str, Any]) -> bool:
    rule = _applicability_rule(spec)
    if rule is None:
        return True
    return configured.get(rule["key"]) == rule["equals"]


SECTION_SPECS = build_section_specs(tuple(dict.fromkeys((spec.category, spec.section) for spec in _operational_specs())))


def _format_default_value(value: Any, unit: Optional[str]) -> str:
    if value is None:
        return "nicht gesetzt"
    if isinstance(value, bool):
        text = "Ein" if value else "Aus"
    else:
        text = str(value)
    return f"{text}{f' {unit}' if unit else ''}"


def _default_ui_policy(spec: Any) -> Dict[str, Any]:
    if spec.is_secret or spec.editability is not Editability.EDITABLE:
        return {"kind": "none", "meta": spec.default_help if not spec.is_secret else "", "action": None}
    kind = spec.default_class
    if kind is DefaultClass.INSTALLATION:
        return {"kind": "installation", "meta": spec.default_help, "action": None}
    if kind is DefaultClass.LEGACY_INTERNAL:
        return {"kind": "none", "meta": spec.default_help, "action": None}
    if kind is DefaultClass.AUTO_OR_UNSET:
        return {"kind": "auto" if spec.reset_policy is ResetPolicy.AUTO else "clear", "meta": spec.default_help, "action": spec.reset_label, "value": spec.reset_value}
    if kind is DefaultClass.PROFILE_PRESET:
        profile = {"EVCC_STANDARD":"EVCC Standard", "HARVEST_ZEC_STANDARD":"ZEC Standardstrategie", "MANUAL_PROFILE":"Manuelles Profil", "NIGHT_PROFILE":"ZEC Nachtprofil"}.get(spec.profile_id, spec.profile_id or "Profil")
        return {"kind": "profile", "meta": f"Profilwert ({profile}): {_format_default_value(spec.reset_value, spec.unit)} · kein universeller Einzeldefault", "action": spec.reset_label, "value": spec.reset_value}
    if kind is DefaultClass.SAFE_SENTINEL:
        return {"kind": "sentinel", "meta": f"Sicherer Ausgangszustand: {_format_default_value(spec.bootstrap_value, spec.unit)} · kein empfohlener Betriebswert", "action": spec.reset_label, "value": spec.reset_value}
    return {"kind": "default", "meta": f"Produktdefault: {_format_default_value(spec.product_default, spec.unit)}", "action": spec.reset_label, "value": spec.reset_value}


def _safe_value(key: str, value: Any) -> Any:
    spec = SETTINGS_BY_KEY.get(key)
    if spec is not None and spec.is_secret:
        return None
    return diagnostic_json_value(value)


def _description(key: str, spec: Any) -> str:
    return spec.help.short_help


def _handbook_payload(ref: Any) -> Optional[Dict[str, Any]]:
    if ref is None:
        return None
    return {"section_id": ref.section_id, "section_title": ref.section_title, "page": ref.page, "url": f"/manual.pdf#page={ref.page}"}


def _help_payload(spec: Any) -> Dict[str, Any]:
    help_spec = spec.help
    example = None
    if help_spec.example is not None:
        example = {
            "title": help_spec.example.title,
            "inputs": list(help_spec.example.inputs),
            "calculation": help_spec.example.calculation,
            "result": help_spec.example.result,
            "interpretation": help_spec.example.interpretation,
        }
    return {
        "level": help_spec.help_level,
        "short": help_spec.short_help,
        "extended": help_spec.extended_help,
        "when": help_spec.when_help,
        "effect_increase": help_spec.effect_increase,
        "effect_decrease": help_spec.effect_decrease,
        "effect_enable": help_spec.effect_enable,
        "effect_disable": help_spec.effect_disable,
        "option_help": [{"value": value, "text": text} for value, text in help_spec.option_help],
        "dependencies": [{"relation": dep.relation, "key": dep.key, "text": dep.text} for dep in help_spec.dependencies],
        "dependency_help": help_spec.dependency_help,
        "override": help_spec.override_help,
        "risk": help_spec.risk_help,
        "example": example,
        "formula": help_spec.formula_text,
        "search_terms": list(help_spec.search_terms),
        "guidance_rule_ids": list(help_spec.guidance_rule_ids),
        "evidence_refs": list(help_spec.evidence_refs),
        "handbook": _handbook_payload(help_spec.handbook_ref),
    }


_HTTP_CAUSES = {
    "SMART_ALREADY_ACTIVE": "Der aktuelle Bericht bestätigt bereits SmartMode 1. Keine Aktivierung erforderlich.",
    "SMART_NOT_NEUTRAL": "Vor der Aktivierung müssen beide Limits, AC-, Pack- und Ersatzstromleistung null und der Ersatzstrommodus aus sein.",
    "INVALID_SOC": "Der gemeldete Ladezustand ist ungültig.",
    "INVALID_CAP": "Die gemeldete Leistungsgrenze ist ungültig.",
    "INVALID_FIELD": "Ein erforderlicher Messwert hat das falsche Datenformat.",
    "INVALID_POWER": "Die gemeldete Leistung ist ungültig.",
    "INVALID_LIMIT": "Ein gemeldetes Leistungslimit liegt außerhalb des zulässigen Bereichs.",
    "AC_MODE": "Die gemeldete AC-Betriebsart ist unbekannt.",
    "HTTP_RESPONSE": "Das Gerät hat den Abruf nicht mit einem gültigen HTTP-Status bestätigt.",
    "HTTP_LENGTH": "Der Gerätebericht überschreitet die zulässige Größe.",
    "DATA_NOT_READY": "Das Gerät meldet, dass seine Daten noch nicht bereit sind.",
    "FAULT_2_IDLE": "Speicher meldet faultLevel 2 bei 0 W. ZEC liest Messwerte. SmartMode und Leistung bleiben gesperrt.",
    "DEVICE_FAULT": "Netzstatus oder Fehleranzeige des Geräts verhindert die Freigabe.",
    "DEVICE_IDENTITY": "Der Gerätebericht passt nicht zur gebundenen Seriennummer oder zum Modell.",
    "DEVICE_BINDING": "Die Einstellungen passen nicht mehr zur Gerätebindung.",
    "SMART_MODE": "Der erforderliche SmartMode 1 ist nicht bestätigt.",
    "SOC": "Der aktuelle Ladestand hat die wirksame Schutzgrenze erreicht.",
    "DEVICE_CAP": "Das Gerät erlaubt aktuell weniger Leistung als angefordert.",
    "CAP": "Die eingestellte Leistungsgrenze ist niedriger als der Sollwert.",
    "OPPOSITE_LIMIT": "In der Gegenrichtung ist noch ein Leistungslimit aktiv.",
    "OPPOSITE_POWER": "Das Gerät arbeitet noch in der Gegenrichtung.",
    "WRONG_AC_MODE": "Die aktuelle AC-Richtung passt nicht zur Anforderung.",
    "NOT_NEUTRAL": "Vor dem Richtungswechsel muss das Gerät neutral sein.",
    "REPORT_CLOCK": "Die Gerätezeit weicht zu weit ab.",
    "REPORT_TIME_REVERSED": "Die Zeit des Geräteberichts ist zurückgesprungen.",
    "SEQUENCE_PENDING": "Die Nachrichten-ID ist zurückgesprungen. ZEC prüft die neue Messfolge.",
    "OVERLAP": "Der Bericht stammt aus einer überlappenden Abfrage. ZEC wartet auf einen neueren Bericht.",
    "DUPLICATE_ID": "Der Bericht wiederholt die letzte Nachrichten-ID.",
    "ID_REVERSED": "Die Nachrichten-ID ist zurückgesprungen.",
    "REPORT_UNREACHABLE": "Der lokale Gerätebericht war nicht erreichbar.",
    "REPORT_FORMAT": "Ein erforderliches Gerätefeld fehlt oder hat ein falsches Format.",
}


def external_care_conflict(s):
    if s.get("evcc_interlock", "OFF") in ("OFF", "NORMAL"):
        return False
    demand = s.get("protection_demand_observation") or {}
    return any((demand.get(key) or {}).get("level") == "EMERGENCY"
               for key in ("care_threshold_need", "care_episode_need"))


def external_status_message(s):
    """Use only allowlisted explanations. A reserve need is not an issued command."""
    code = s.get("evcc_interlock", "OFF")
    if code in ("OFF", "NORMAL"):
        return ""
    detail = {
        "AUTH": "Zugriff auf die Gerätekonfiguration fehlt. Lokale EVCC-Anmeldung prüfen.",
        "VERSION": "Die Kopplung erfordert EVCC 0.321.0.",
        "BINDING": "Zuordnung zum Speicher nicht bestätigt.",
        "BINDING_ERROR": "Gespeicherte Gerätebindung prüfen.",
        "IDENTITY": "Gerätekennung oder Adresse stimmt nicht überein.",
        "HTTP_REQUIRED": "Für die Übergabe ist der HTTP-Schreibkanal erforderlich.",
        "HOLD": "EVCC hält den Speicher gesperrt.",
        "HOLDDISCHARGE": "EVCC sperrt die Entladung.",
        "HOLDCHARGE": "EVCC sperrt die Ladung.",
        "CHARGE": "EVCC fordert eine Ladung an.",
        "DISCHARGE": "EVCC fordert eine Entladung an.",
        "STALE": "Aktuelle EVCC-Daten fehlen.",
        "CYCLE_STALE": "Der Messzyklus liefert keinen Fortschritt.",
        "WAIT_CYCLE": "Warte auf den nächsten EVCC-Messzyklus.",
        "STABILIZING": "Warte auf stabilen Normalbetrieb von EVCC.",
        "READBACK": "Warte auf neue, neutrale Rückmeldung des Speichers.",
    }.get(code, "Übergabe noch nicht bestätigt.")
    if code == "READBACK":
        detail = {
            "WRITE": "Die Wirkung eines früheren Schreibvorgangs ist ungeklärt.",
            "LATE": "Eine verzögerte Gerätewirkung wird noch geprüft.",
            "FETCH": "Der letzte lokale HTTP-Abruf des Speichers war erfolglos.",
            "IDENTITY": "Die Geräterückmeldung passt nicht zur aktiven Bindung.",
            "REPORT": _HTTP_CAUSES.get(s.get("http_report_issue"), "Der Gerätebericht ist ungültig."),
            "AGE": "Ein gültiger aktueller HTTP-Bericht fehlt.",
            "BEFORE": "Warte auf einen neuen HTTP-Abruf nach der EVCC-Rückgabe.",
            "OFFGRID": "Der Ersatzstrommodus ist aktiv oder unklar.",
            "DEVICE": _HTTP_CAUSES.get(s.get("http_device_issue"), "Gerätestatus prüfen."),
            "NEUTRAL": "Nullleistung, Nulllimits oder störungsfreier Netzbetrieb fehlen im Bericht.",
            "SOC": "Der Ladezustand ist nicht aktuell.",
            "CORE": "SmartMode, Richtung oder Limits sind noch nicht gemeinsam bestätigt.",
            "POWER": "Einheitliche Rückmeldung über 0 W auf beiden AC-Kanälen fehlt.",
        }.get(s.get("evcc_readback_reason"), detail)
    if external_care_conflict(s):
        return ("Notladebedarf bei EVCC-Sperre. Speicher vor Ort prüfen. " + detail
                + " ZEC prüft den Bedarf nach der Rückgabe erneut.")
    return "ZEC-Leistung ausgesetzt. " + detail


def command_diagnostics(s):
    """Read-only projection. Keep the last operation separate from current telemetry."""
    record = s.get("command_last_dispatch_record") or {}
    receipts = record.get("receipts") or ()
    attempted = any(r.get("attempted") for r in receipts)
    http = s.get("command_transport") == "HTTP"
    result = str(s.get("http_command_status") or "") if http else ""
    issue = None
    if http and s.get("http_stop_pending"):
        issue = "Stopp nicht bestätigt. Zendure-App prüfen. Lädt oder entlädt der Speicher noch, dort stoppen. ZEC auf Stop/Hold lassen."
    elif s.get("command_unresolved_write") and str(s.get("command_reset_status")).startswith("AUTO prüft"):
        issue = s["command_reset_status"]
    elif s.get("command_unresolved_write"):
        detail = "SmartMode 1 stabil beobachtet. " if s.get("smart_observed_after_unknown") else ""
        issue = (detail + "Ein früherer Schreibvorgang ist ungeklärt. Aktive Leistung bleibt gesperrt. "
                 "Gerät prüfen und erst bei bestätigtem Stillstand in STOP/HOLD lokal zurücksetzen.")
    elif s.get("command_resync_suppressed_reason") == "HTTP_ZERO_RECOVERY_HISTORY_UNAVAILABLE" or result == "SMART_HISTORY_UNAVAILABLE":
        issue = "Die lokale Befehlshistorie ist nicht lesbar. Speicher prüfen und nach Klärung in STOP/HOLD zurücksetzen."
    elif s.get("command_resync_suppressed_reason") == "COMMAND_RECOVERY_WAIT_CHANGE" and not s.get("command_effect_confirmed"):
        issue = "Die Ursache besteht fort. ZEC wartet auf eine neue Gerätefreigabe. Ein lokaler Reset ist in STOP/HOLD möglich."
    elif http and s.get("http_report_issue"):
        issue = _HTTP_CAUSES.get(s["http_report_issue"], "Der aktuelle HTTP-Bericht ist ungültig.")
    elif http and s.get("http_device_issue"):
        issue = _HTTP_CAUSES.get(s["http_device_issue"], "Gerätestatus prüfen.")
    elif s.get("smart_activation_pending"):
        issue = "SmartMode wurde reserviert. ZEC wartet auf drei neue Bestätigungen der 1. Kein zweiter Versuch bei unklarem Ausgang."
    elif s.get("command_late_effect_guard_active"):
        issue = "ZEC prüft eine mögliche verzögerte Wirkung."
    elif not s.get("zendure_command_state_complete"):
        issue = "Die aktuelle Geräterückmeldung ist unvollständig."
    elif http and s.get("current_mode") == "STOP_HOLD" and s.get("zendure_command_smart_mode") == 0:
        issue = "STOP/HOLD ist aktiv. SmartMode ist aus. ZEC aktiviert ihn in diesem Modus nicht. Leistungsbefehle bleiben gesperrt."
    elif result.startswith("PRECHECK_FAILED_") and not s.get("command_readback_matches_desired"):
        issue = "Letzte Vorprüfung vor dem Senden. " + _HTTP_CAUSES.get(result[16:], "Der Gerätebericht bestand die Prüfung nicht.")
    elif s.get("zendure_command_smart_mode") != 1:
        issue = (_HTTP_CAUSES["SMART_MODE"] if http else
                 "SmartMode 1 ist nicht bestätigt. MQTT kann die sichere Aktivierung nicht direkt prüfen. Gerätemodus vor Ort klären.")
    elif not http and not s.get("mqtt_command_path_valid"):
        issue = "Der MQTT-Schreibkanal ist nicht verfügbar."
    return dict(mode=s.get("current_mode"), actual_w=s.get("zendure_system_signed_power") if s.get("actual_zendure_power_valid") and not s.get("http_report_issue") else None,
                evcc=s.get("evcc_interlock", "OFF"), evcc_detail=external_status_message(s), pairing=s.get("evcc_pair_result", ""),
                channel_pending=s.get("command_channel_pending"), channel_result=s.get("channel_result"),
                reset_status=s.get("command_reset_status"), transport=s.get("command_transport"), broker=bool(s.get("mqtt_connected")),
                desired_w=s.get("command_desired_signed_target_w"),
                attempted=attempted if record else None, accepted_w=record.get("signed_issued_w"),
                readback=s.get("command_readback_matches_desired") if s.get("zendure_command_state_complete") else None,
                effect=bool(s.get("command_effect_confirmed") and s.get("actual_zendure_power_valid")
                            and not s.get("http_stop_pending") and not s.get("command_unresolved_write")),
                smart=s.get("zendure_command_smart_mode") if s.get("zendure_command_state_complete") else None,
                issue=issue, detail=result, gate=s.get("command_state_gate_state"),
                last_status=record.get("status"), lifecycle=s.get("command_lifecycle_state"),
                unresolved=bool(s.get("command_unresolved_write")))


def build_settings_model(
    manager: SettingsRuntimeManager,
    state_snapshot: Optional[Mapping[str, Any]] = None,
    *,
    csrf_token: str = "",
) -> Dict[str, Any]:
    configured = manager.get_configured()
    effective = manager.get()
    status = manager.status()
    inherited = set(status.get("inherited_default_keys") or [])
    pending = set(status.get("pending_restart_keys") or [])
    issue_by_key: Dict[str, List[Dict[str, Any]]] = {}
    for issue in status.get("issues") or []:
        issue = dict(issue)
        issue["message"] = ISSUE_MESSAGES.get(issue.get("message_id") or issue.get("code"), issue.get("code"))
        keys = issue.get("keys") or ["__global__"]
        for key in keys:
            issue_by_key.setdefault(key, []).append(issue)
        if any(key != "__global__" and key not in SETTINGS_BY_KEY for key in keys):
            issue_by_key.setdefault("__global__", []).append(issue)

    categories: Dict[str, Dict[str, Any]] = {}
    for spec in _operational_specs():
        category_spec = CATEGORY_SPECS.get(spec.category)
        category = categories.setdefault(spec.category, {
            "name": spec.category,
            "group": CATEGORY_GROUPS.get(spec.category, "D. Daten, System & Diagnose"),
            "description": CATEGORY_DESCRIPTIONS.get(spec.category, ""),
            "help": category_spec.help_text if category_spec else CATEGORY_DESCRIPTIONS.get(spec.category, ""),
            "handbook": _handbook_payload(category_spec.handbook_ref) if category_spec else None,
            "sections": {},
            "setting_count": 0,
        })
        section_spec = SECTION_SPECS.get((spec.category, spec.section))
        section = category["sections"].setdefault(spec.section, {
            "name": spec.section,
            "help": section_spec.help_text if section_spec else "",
            "handbook": _handbook_payload(section_spec.handbook_ref) if section_spec else None,
            "settings": [],
        })
        configured_value = configured.get(spec.key, spec.default_new_install)
        effective_value = effective.get(spec.key, spec.default_new_install)
        available = True
        applicable = _is_applicable(spec, configured)
        editable = bool(
            spec.editability is Editability.EDITABLE
            and spec.apply_class not in (ApplyClass.PROTECTED_ACTION, ApplyClass.READ_ONLY, ApplyClass.MIGRATION_ONLY)
        )
        entry = {
            "key": spec.key,
            "label": LABEL_OVERRIDES.get(spec.key, spec.label),
            "description": _description(spec.key, spec),
            "help": _help_payload(spec),
            "value_type": spec.value_type.value,
            "codec_id": spec.codec_id,
            "configured": _safe_value(spec.key, configured_value),
            "effective": _safe_value(spec.key, effective_value),
            "configured_state": "secret_set" if spec.is_secret and bool(configured_value) else ("secret_not_set" if spec.is_secret else ("invalid" if any(
                issue.get("blocking") and str(issue.get("code", "")).startswith("PARSE_")
                for issue in issue_by_key.get(spec.key, [])
            ) else "configured")),
            "secret_set": bool(configured_value) if spec.is_secret else False,
            "default": None if spec.is_secret or spec.reset_policy is ResetPolicy.NONE else spec.reset_value,
            "bootstrap_value": None if spec.is_secret else spec.bootstrap_value,
            "product_default": None if spec.is_secret else spec.product_default,
            "default_class": spec.default_class.value,
            "reset_policy": spec.reset_policy.value,
            "required_first_install": spec.required_first_install,
            "profile_id": spec.profile_id,
            "default_ui": _default_ui_policy(spec),
            "default_state": "set" if spec.is_secret and bool(spec.default_new_install) else ("not_set" if spec.is_secret else None),
            "minimum": spec.minimum,
            "maximum": spec.maximum,
            "unit": spec.unit,
            "options": [{"value": value, "label": label} for value, label in spec.options],
            "visibility": spec.visibility.value,
            "expert": spec.visibility is not Visibility.STANDARD,
            "protected": spec.visibility is Visibility.PROTECTED_EXPERT,
            "editable": editable,
            "available": available,
            "applicable": applicable,
            "applicability": spec.applicability.value,
            "applicability_rule": _applicability_rule(spec),
            "surface_state": spec.surface_state.value,
            "apply_class": spec.apply_class.value,
            "apply_text": spec.apply_text,
            "risk": spec.risk,
            "dependency_keys": list(spec.dependency_keys),
            "dependency_rule": DEPENDENCY_RULES.get(spec.key),
            "validation_text": spec.validation_text,
            "validator_ids": list(spec.validator_ids),
            "inherited_default": spec.key in inherited,
            "pending_restart": spec.key in pending,
            "configured_differs_effective": configured_value != effective_value,
            "issues": issue_by_key.get(spec.key, []),
            "config_key_visible": spec.visibility is not Visibility.STANDARD,
            "release_stage": spec.release_stage,
            "ui_order": SETTING_ORDER_OVERRIDES.get(spec.key, 10000 + spec.order),
            "lifecycle": spec.lifecycle,
            "portability_class": spec.portability_class.value,
            "portable_profile": spec.portability_class.value == "portable_profile",
        }
        section["settings"].append(entry)
        category["setting_count"] += 1

    category_list = []
    for category in categories.values():
        section_order = {name: idx for idx, name in enumerate(SECTION_ORDER_OVERRIDES.get(category["name"], ()), start=1)}
        sections = list(category["sections"].values())
        for section in sections:
            section["settings"].sort(key=lambda item: (item.get("ui_order", 10000), item.get("key", "")))
        sections.sort(key=lambda section: (section_order.get(section["name"], 10000), section["name"]))
        for section in sections:
            for item in section["settings"]:
                item.pop("ui_order", None)
        category["sections"] = sections
        category_list.append(category)

    return {
        "schema": "ZEC-SETTINGS-MODEL-V1",
        "command": command_diagnostics(state_snapshot or {}),
        "controller_version": manager.app_version,
        "csrf_token": csrf_token,
        "base_revision": getattr(manager, "cas_revision", manager.configured_revision)(),
        "configured_revision": manager.configured_revision(),
        "typed_revision": manager.typed_config_revision(),
        "effective_revision": manager.effective_revision(),
        "status": status,
        "categories": category_list,
        "glossary": _handbook_payload(HANDBOOK_GLOSSARY),
        "global_issues": issue_by_key.get("__global__", []),
        "unknown_keys": sorted(key for key in configured if key not in SETTINGS_BY_KEY),
        "capabilities": {
            "preview_commit": True,
            "restart_action": bool(effective.get("WEB_SERVICE_RESTART_ENABLED", False)),
            "storage_probe": True,
            "last_good_pointer_repair": bool(status.get("last_good_store_repair_required")),
            "config_states": True,
            "config_import_export": True,
            "portable_profiles": True,
        },
        "topology": {
            "zendure_unit_count": max(1, min(2, len((state_snapshot or {}).get("zendure_battery_details") or []))) if isinstance((state_snapshot or {}).get("zendure_battery_details"), list) else 1,
            "primary_storage_enabled": bool(configured.get("SECOND_BATTERY_INTEGRATION_ENABLED", False)),
        },
        "runtime": {
            "current_mode": (state_snapshot or {}).get("current_mode"),
            "ready": (state_snapshot or {}).get("ready"),
            "battery_soc": (state_snapshot or {}).get("battery_soc"),
            "interval_seconds": effective.get("INTERVAL_SECONDS"),
        },
    }
