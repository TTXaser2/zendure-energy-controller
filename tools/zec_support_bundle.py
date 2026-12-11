#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Shared secretsafe support-bundle core for ZEC deployment and manual support.

The externally shareable ZIP never contains raw config.json. Installer failures
may collect a pre-rollback snapshot into a persistent work directory and finalize
that same bundle after rollback with the rollback result appended.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.error
import urllib.request
import zipfile
from typing import Any, Mapping, Optional, Sequence

SCRIPT_DIR = Path(__file__).resolve().parent
PACKAGE_ROOT = SCRIPT_DIR.parent
sys.path.insert(0, str(PACKAGE_ROOT))
from tools.deployment_contract import dependency_matrix, effective_local_web_endpoint, read_identity  # noqa:E402
from freshness import mqtt_current_diagnostic_evidence  # noqa:E402

SECRET_TOKENS = ("PASSWORD", "PASSWD", "SECRET", "TOKEN", "API_KEY", "PRIVATE_KEY", "CREDENTIAL")
# Exact producer/config fields, not a substring rule for measurements or
# identity qualification flags. Preserve source, age, membership, generation.
IDENTITY_KEYS = frozenset({
    "device_id", "device_sn", "pack_sn", "sn", "serial", "serial_number",
    "sma_energy_meter_serial", "sma_energy_meter_serial_number",
    "sma_energy_meter_configured_serial", "sma_energy_meter_selected_device_key",
    "device_key",
})
IDENTITY_MAPS = frozenset({"zendure_pack_property_observations", "sma_energy_meter_devices_json"})
RAW_PAYLOAD_KEYS = frozenset({"payload", "raw_payload", "raw_value", "temperature_raw"})
# Only opaque topic inventories need dropping. Group summaries contain no topic IDs.
RAW_TOPIC_KEYS = frozenset({"mqtt_topic_diagnostics", "zendure_mqtt_topics_json", "topic"})
USERNAME_KEYS = frozenset({"mqtt_user", "username", "user_name"})
# HTTP header names are case-insensitive. These fields contain credentials or
# session material even if their values lack a recognizable token prefix.
CREDENTIAL_HEADER_KEYS = frozenset({"authorization", "proxy-authorization", "cookie", "set-cookie"})
HTTP_SNAPSHOT_LIMIT_BYTES = 4 * 1024 * 1024

# Bounded syntax recognition for credentials in collected fstab/mount options,
# journal messages, URLs and serialized error text. Match exact credential
# names (including known namespace prefixes), not arbitrary diagnostic keys.
_TEXT_CREDENTIAL = re.compile(
    r"(?i)(?<![\w.-])(?P<key>[\"']?(?:(?:mqtt|api|http|auth|db|smb|cifs)[_-])?"
    r"(?:password|passwd|pwd|username|user_name|mqtt_user|secret|token|api_key|private_key|access_token|refresh_token)"
    r"[\"']?[ \t]*[:=][ \t]*)"
    r"(?P<value>\"(?:\\.|[^\"\\\r\n])*\"|'(?:\\.|[^'\\\r\n])*'|[^\s,;\"'<>}\]]+)"
)
_HEADER_NAME = r"(?:proxy-authorization|authorization|set-cookie|cookie)"
_TEXT_QUOTED_HEADER = re.compile(
    r"(?i)(?<![\w.-])(?P<key>[\"']?" + _HEADER_NAME + r"[\"']?[ \t]*:[ \t]*)"
    r"(?P<value>\"(?:\\.|[^\"\\\r\n])*\"|'(?:\\.|[^'\\\r\n])*')"
)
# Header-form log entries: redact the entire field value, including multi-part
# Digest credentials and cookie attributes. Keep following independent lines.
_TEXT_RAW_HEADER = re.compile(
    r"(?im)(?<![\w.\-\"'])(?P<key>" + _HEADER_NAME + r"[ \t]*:[ \t]*)[^\r\n]*"
)
# Preserve recognition of Basic/Bearer tokens in quoted/embedded error text,
# where the raw-header-line rule intentionally avoids consuming JSON syntax.
_TEXT_INLINE_AUTH = re.compile(
    r"(?i)(?<![\w.-])((?:proxy-authorization|authorization)[ \t]*:[ \t]*(?:Basic|Bearer)[ \t]+)[^\s,;\"'<>}\]]+"
)
# A header inside a quoted diagnostic message is not a raw header line.
# Consume escaped quotes inside the message, but never the adjacent JSON
# fields. Preserve the existing Basic/Bearer scheme display when present.
_TEXT_QUOTED_HEADER_MESSAGE = re.compile(
    r"(?i)(?P<quote>[\"'])(?P<header>" + _HEADER_NAME + r"[ \t]*:[ \t]*)"
    r"(?P<scheme>(?:Basic|Bearer)[ \t]+)?"
    r"(?P<body>(?:\\.|(?!(?P=quote))[^\\\r\n])*)(?P=quote)"
)
_TEXT_URL_AUTH = re.compile(r"(?i)(\b(?:https?|mqtts?|ftps?|smb)://)[^\s/?#\"'<>]+@")


def _redact_text_credentials(value: str) -> str:
    def redact_assignment(match):
        raw = match.group("value")
        quote = raw[0] if raw[0] in ("\"", "'") else ""
        return match.group("key") + quote + "<redacted-secret>" + quote
    value = _TEXT_QUOTED_HEADER_MESSAGE.sub(
        lambda m: m.group("quote") + m.group("header") + (m.group("scheme") or "")
        + "<redacted-secret>" + m.group("quote"), value)
    value = _TEXT_QUOTED_HEADER.sub(redact_assignment, value)
    value = _TEXT_RAW_HEADER.sub(r"\g<key><redacted-secret>", value)
    value = _TEXT_INLINE_AUTH.sub(r"\1<redacted-secret>", value)
    value = _TEXT_URL_AUTH.sub(r"\1<redacted-secret>@", value)
    return _TEXT_CREDENTIAL.sub(redact_assignment, value)


def _credential_key(key: str) -> bool:
    return key.lower() in USERNAME_KEYS | CREDENTIAL_HEADER_KEYS or any(token in key.upper() for token in SECRET_TOKENS)


class DiagnosticRedaction:
    """Bundle-local aliases, without reversible hashes or raw identity exports.

    Structured producer fields are handled even when config is unavailable.
    Free-text logs are scrubbed of discovered/configured values, recognized
    credential syntax and identity-bearing Zendure topic segments. Arbitrary
    unlabelled log text is not a general-purpose secret scanner.
    """
    def __init__(self, secret_values=()):
        self.secrets = set(str(v) for v in secret_values if v not in (None, ""))
        self.identities = {}

    def alias(self, value):
        if value is None or value == "" or value == "-" or value == "headunit":
            return value
        key = str(value)
        if key not in self.identities:
            self.identities[key] = f"<device-{len(self.identities) + 1:03d}>"
        return self.identities[key]

    def discover(self, value, field=""):
        field = field.lower()
        if field in IDENTITY_KEYS:
            if isinstance(value, (str, int)) and not isinstance(value, bool):
                self.alias(value)
            return
        if _credential_key(field):
            if isinstance(value, str) and value:
                self.secrets.add(value)
            return
        if field in RAW_PAYLOAD_KEYS:
            return
        if isinstance(value, str) and field.endswith("_json"):
            try:
                self.discover(json.loads(value), field)
            except (ValueError, RecursionError):
                pass
        elif isinstance(value, dict):
            if field in IDENTITY_MAPS:
                for key in value:
                    self.alias(key)
            for key, item in value.items():
                self.discover(item, str(key))
        elif isinstance(value, list):
            for item in value:
                self.discover(item)

    def text(self, value):
        value = _redact_text_credentials(value)
        # Match all values in one pass: replacements must never be re-redacted.
        # Short identities are only safe to replace in structured fields;
        # numeric IDs use digit boundaries to avoid corrupting unrelated numbers.
        replacements = {k: v for k, v in self.identities.items() if len(k) >= 3}
        replacements.update({k: "<redacted-secret>" for k in self.secrets if len(k) >= 3})
        if replacements:
            terms = sorted(replacements, key=len, reverse=True)
            pattern = "|".join(r"(?<!\d)" + re.escape(k) + r"(?!\d)" if k.isdigit() else re.escape(k) for k in terms)
            value = re.sub(pattern, lambda m: replacements[m.group(0)], value)
        # Unknown identities in canonical device-specific MQTT topic paths.
        return re.sub(r"(Zendure/(?:sensor|switch|number|select|binary_sensor)/)([^/\s\"'<>]+)(/)",
                      r"\1<redacted-device>\3", value)

    def clean(self, value, field=""):
        field = field.lower()
        if field in IDENTITY_KEYS:
            return self.alias(value) if isinstance(value, (str, int)) and not isinstance(value, bool) else None
        if _credential_key(field):
            if isinstance(value, dict) and set(value) == {"secret_set"} and type(value["secret_set"]) is bool:
                return value
            return {"secret_set": bool(value)}
        if field in RAW_PAYLOAD_KEYS or field in RAW_TOPIC_KEYS:
            return None
        if isinstance(value, str) and field.endswith("_json"):
            try:
                return json.dumps(self.clean(json.loads(value), field), ensure_ascii=False, separators=(",", ":"))
            except (ValueError, RecursionError):
                # Never copy an opaque malformed encoded diagnostic payload.
                return None
        if isinstance(value, dict):
            result = {}
            for key, item in value.items():
                label = self.alias(key) if field in IDENTITY_MAPS else str(key)
                result[label] = self.clean(item, str(key))
            return result
        if isinstance(value, list):
            return [self.clean(item) for item in value]
        if isinstance(value, str):
            return self.text(value)
        return value



def sha256_file(path: Path) -> str:
    h=hashlib.sha256()
    with path.open('rb') as handle:
        for chunk in iter(lambda:handle.read(1024*1024), b''):
            h.update(chunk)
    return h.hexdigest()


def redact_mapping(data: Mapping[str, Any]) -> dict[str, Any]:
    try:
        from settings_registry import SETTINGS_BY_KEY
    except Exception:
        SETTINGS_BY_KEY={}
    out: dict[str, Any]={}
    for key,value in data.items():
        spec=SETTINGS_BY_KEY.get(key)
        secret=bool(spec is not None and getattr(spec,'is_secret',False)) or _credential_key(str(key))
        out[key]={"secret_set":bool(value)} if secret else value
    return out


def _secret_values_from_config(config_path: Path) -> list[str]:
    if not config_path.is_file():
        return []
    try:
        raw = json.loads(config_path.read_text(encoding="utf-8"))
    except Exception:
        return []
    if not isinstance(raw, dict):
        return []
    try:
        from settings_registry import SETTINGS_BY_KEY
    except Exception:
        SETTINGS_BY_KEY = {}
    values: list[str] = []
    for key, value in raw.items():
        spec = SETTINGS_BY_KEY.get(key)
        secret = bool(spec is not None and getattr(spec, "is_secret", False)) or _credential_key(str(key))
        if secret and value not in (None, ""):
            text = str(value)
            if len(text) >= 3:
                values.append(text)
    return sorted(set(values), key=len, reverse=True)


def redact_text(text: str, secret_values: Sequence[str]) -> str:
    out = text
    for value in secret_values:
        out = out.replace(value, "<redacted-secret>")
    return out


def _iter_diagnostic_jsonl(path):
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            try:
                yield json.loads(line)
            except (ValueError, RecursionError):
                yield {"request_ok": False, "capture_error": "INVALID_DIAGNOSTIC_JSONL"}


def config_for_diagnostic_redaction(path):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except (OSError, ValueError, UnicodeDecodeError, RecursionError):
        return None


def _capture_files(work: Path) -> list[Path]:
    """Inventory the private capture before reading, rewriting or archiving it.

    Do not follow links into runtime/user data. Reject raw config at any depth.
    The collectors own the capture directory; this is not a concurrent-writer
    sandbox or a general-purpose secret scanner.
    """
    if not stat.S_ISDIR(work.lstat().st_mode):
        raise RuntimeError("UNSAFE_SUPPORT_CAPTURE_ROOT")
    files = []
    for path in sorted(work.rglob("*")):
        info = path.lstat()
        if stat.S_ISDIR(info.st_mode):
            continue
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise RuntimeError("UNSAFE_SUPPORT_CAPTURE_ENTRY")
        if path.name.casefold() == "config.json":
            raise RuntimeError("RAW_CONFIG_FORBIDDEN_IN_SUPPORT_BUNDLE")
        files.append(path)
    return files


def sanitize_work_tree(work: Path, secret_values: Sequence[str], config_data=None) -> None:
    files = _capture_files(work)
    context = DiagnosticRedaction(secret_values)
    if isinstance(config_data, dict):
        context.discover(config_data)
    documents = {}
    # Discover all structured identity fields before sanitizing any text/log.
    for path in (p for p in files if p.suffix == ".json"):
        try:
            document = json.loads(path.read_text(encoding="utf-8"))
        except (UnicodeDecodeError, OSError, ValueError, RecursionError):
            document = {"capture_error": "INVALID_DIAGNOSTIC_JSON"}
        documents[path] = document
        context.discover(document)
    # Streaming discovery and rewrite: never load the entire Resync trace.
    jsonl_paths = {path for path in files if path.suffix == ".jsonl"}
    for path in sorted(jsonl_paths):
        for row in _iter_diagnostic_jsonl(path):
            context.discover(row)
    for path in files:
        if path in jsonl_paths:
            temp_name = None
            try:
                with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                                 prefix=".redacted-", delete=False) as handle:
                    temp_name = handle.name
                    for row in _iter_diagnostic_jsonl(path):
                        handle.write(json.dumps(context.clean(row), ensure_ascii=False,
                                                separators=(",", ":")) + "\n")
                os.replace(temp_name, path)
            finally:
                if temp_name is not None:
                    Path(temp_name).unlink(missing_ok=True)
            continue
        if path in documents:
            path.write_text(json.dumps(context.clean(documents[path]), ensure_ascii=False,
                                       indent=2, sort_keys=True) + "\n", encoding="utf-8")
            continue
        try:
            raw = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            # The collectors produce text, not raw binary payloads.
            raise RuntimeError("NON_TEXT_SUPPORT_CAPTURE") from None
        clean = context.text(raw)
        if clean != raw:
            path.write_text(clean, encoding="utf-8")


def write_text(path: Path, text: str) -> None:
    path.write_text(text if text.endswith('\n') else text+'\n', encoding='utf-8')


def run_capture(work: Path, name: str, command: Sequence[str], timeout: int=15) -> None:
    try:
        cp=subprocess.run(command, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=timeout, check=False)
        text=f"Command: {' '.join(command)}\nReturnCode: {cp.returncode}\n\n{cp.stdout or ''}"
    except Exception as exc:
        text=f"Command: {' '.join(command)}\nERROR: {type(exc).__name__}: {exc}\n"
    write_text(work/f'{name}.txt',text)


def fetch_diagnostic_json(url: str, timeout: float = 5):
    with urllib.request.urlopen(url, timeout=timeout) as response:
        body = response.read(HTTP_SNAPSHOT_LIMIT_BYTES + 1)
    if len(body) > HTTP_SNAPSHOT_LIMIT_BYTES:
        raise ValueError("HTTP_SNAPSHOT_TOO_LARGE")
    try:
        return json.loads(body.decode("utf-8"))
    except (ValueError, UnicodeDecodeError, RecursionError):
        raise ValueError("INVALID_DIAGNOSTIC_JSON") from None


def http_snapshot(work: Path, name: str, url: str) -> None:
    target=work/f'{name}.json'
    try:
        parsed = fetch_diagnostic_json(url)
        if name == "status" and isinstance(parsed, dict):
            # Qualify at capture, not at archive/readback time. Keep the
            # controller classification and raw recovery evidence unchanged.
            parsed = dict(parsed, zendure_mqtt_current_evidence=mqtt_current_diagnostic_evidence(parsed))
        target.write_text(json.dumps(parsed,indent=2,sort_keys=True)+'\n',encoding='utf-8')
    except Exception as exc:
        reason = str(exc) if str(exc) in ("HTTP_SNAPSHOT_TOO_LARGE", "INVALID_DIAGNOSTIC_JSON") else type(exc).__name__
        write_text(work/f'{name}.error.txt',reason)


# /status wire contract: old trace columns are preserved but their names did
# not match the actual status producer. Do not infer validity from values.
RESYNC_STATUS_ALIASES = {
    "operating_mode": "current_mode",
    "actual_zendure_power_w": "zendure_system_signed_power",
    "zendure_mqtt_connected": "mqtt_connected",
    "mqtt_commands_sent_total": "mqtt_commands_sent",
}
RESYNC_STATUS_KEYS = (
    "current_mode", "control_reason", "zendure_target_signed_power",
    "zendure_system_signed_power", "actual_zendure_power_valid", "actual_zendure_power_age_s",
    "actual_zendure_power_validity_reason", "battery_soc", "soc_valid", "soc_validity_reason",
    "last_soc_update_age_seconds", "last_zendure_power_update_age_seconds",
    "mqtt_connected", "zendure_mqtt_overall_status", "zendure_mqtt_status_reason",
    "zendure_mqtt_live_confirmed", "zendure_mqtt_critical_data_age_s",
    "zendure_mqtt_missing_critical_groups", "zendure_mqtt_stale_critical_groups",
    "zendure_mqtt_topic_groups_json", "zendure_mqtt_recovery",
    "zendure_soc_source", "zendure_ac_source", "zendure_soc_property_observations",
    "zendure_ac_property_observations", "zendure_local_api_identity_status",
    "zendure_local_api_snapshot_valid", "zendure_local_api_snapshot_stale",
    "zendure_local_api_fallback_active", "mqtt_command_path_valid", "mqtt_command_path_validity_reason",
    "zendure_command_state_complete", "zendure_command_state_source",
    "zendure_command_selected_observations", "zendure_command_readback_evidence",
    "command_readback_matches_desired", "command_readback_mismatch_fields",
    "command_uncertain_mqtt_active", "command_uncertain_mqtt_status",
    "command_resync_count", "command_resync_last_time", "command_resync_reason",
    "command_resync_suppressed_count", "command_resync_suppressed_last_time",
    "command_resync_suppressed_reason", "command_effect_state_category",
    "command_effect_state_reason", "command_effect_confirmed", "command_effect_confirmed_reason",
    "mqtt_commands_sent", "loop_counter",
    "protection_demand_observation", "protection_execution_observation", "protection_incident_persistence", "protection_history_gap",
    "command_unresolved_persistence", "command_continuity_arm_failed",
)


def project_resync_status(data):
    if not isinstance(data, dict):
        raise ValueError("INVALID_STATUS_SHAPE")
    row = {key: data.get(key) for key in RESYNC_STATUS_KEYS}
    if type(row.get("protection_history_gap")) is not bool:
        row["protection_history_gap"] = None
    # The SOC sample id is a process-local receipt identifier. Historical
    # diagnosis needs the observed demand, not that identifier or any permit.
    demand = row.get("protection_demand_observation")
    row["protection_demand_observation"] = ({key: demand.get(key) for key in (
        "cycle_id", "observed_epoch", "configuration_usable", "mode", "soc", "soc_limit_state",
        "care_threshold_need", "care_episode_need", "manual_demand", "manual_requested_signed_w",
        "manual_target_soc", "manual_config_bounded_signed_w", "manual_reason")}
        if isinstance(demand, dict) else None)
    # Keep the controller-cycle classification for provenance. This additive
    # tri-state describes critical live evidence at the sampled status time,
    # not at archive time, and is neither stable recovery nor command authority.
    row["zendure_mqtt_current_evidence"] = mqtt_current_diagnostic_evidence(data)
    for legacy, current in RESYNC_STATUS_ALIASES.items():
        row[legacy] = data[legacy] if legacy in data else data.get(current)
    return row


def collect(args: argparse.Namespace) -> Path:
    out=Path(args.output_dir); out.mkdir(parents=True,exist_ok=True)
    if args.work_dir:
        work=Path(args.work_dir); work.mkdir(parents=True,exist_ok=True,mode=0o700)
        info = work.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_mode & 0o077 or any(work.iterdir()):
            raise RuntimeError("SUPPORT_CAPTURE_REQUIRES_EMPTY_PRIVATE_DIRECTORY")
    else:
        stamp=time.strftime('%Y%m%d_%H%M%S')
        safe=''.join(ch if ch.isalnum() or ch in '._-' else '_' for ch in args.label)
        work=out/f'zec_{safe}_support_{stamp}.work'
        work.mkdir(parents=True,exist_ok=False,mode=0o700)
    endpoint=effective_local_web_endpoint(target=args.target)
    metadata={
        'format':'ZEC_SUPPORT_BUNDLE_V1','label':args.label,'stage':args.stage,
        'error_code':args.error_code,'created_epoch_s':time.time(),
        'package_sha256':args.package_sha256,'source_version':args.source_version,
        'source_build_id':args.source_build_id,'target_version':args.target_version,
        'target_build_id':args.target_build_id,'local_web_endpoint':endpoint,
        'raw_config_included':False,
    }
    (work/'bundle_metadata.json').write_text(json.dumps(metadata,indent=2,sort_keys=True)+'\n',encoding='utf-8')
    (work/'dependency_matrix.json').write_text(json.dumps(dependency_matrix(),indent=2,sort_keys=True)+'\n',encoding='utf-8')
    cfg=Path(args.config)
    secret_values=_secret_values_from_config(cfg)
    config_data = None
    if cfg.is_file():
        try:
            raw=json.loads(cfg.read_text(encoding='utf-8'))
            if isinstance(raw,dict):
                config_data = raw
                (work/'config.redacted.json').write_text(json.dumps(redact_mapping(raw),indent=2,sort_keys=True)+'\n',encoding='utf-8')
        except Exception as exc:
            write_text(work/'config_redaction_error.txt',f'{type(exc).__name__}: {exc}')
        cutover=PACKAGE_ROOT/'tools'/'v14_cutover.py'
        if cutover.is_file():
            runtime_root=str(Path(args.target).resolve())
            run_capture(work,'v14_cutover_preflight',[sys.executable,str(cutover),'preflight','--config',str(cfg),'--runtime-root',runtime_root,'--json'],timeout=30)
            run_capture(work,'v14_cutover_verify',[sys.executable,str(cutover),'verify','--config',str(cfg),'--runtime-root',runtime_root,'--json'],timeout=30)
    if args.install_log and Path(args.install_log).is_file():
        try:
            log_text=Path(args.install_log).read_text(encoding='utf-8', errors='replace')
            write_text(work/'installer.log', redact_text(log_text, secret_values))
        except Exception as exc:
            write_text(work/'installer_log_copy_error.txt', f'{type(exc).__name__}: {exc}')
    # Collect the explicit verifier report before rollback/cleanup. It is also
    # covered by the same JSON redaction and private archive boundary as logs.
    manifest_report = getattr(args, 'manifest_report', '')
    if manifest_report and Path(manifest_report).is_file():
        try:
            report = json.loads(Path(manifest_report).read_text(encoding='utf-8'))
            (work/'manifest_failure.json').write_text(json.dumps(report, indent=2, sort_keys=True)+'\n', encoding='utf-8')
        except (OSError, ValueError, RecursionError) as exc:
            write_text(work/'manifest_failure_capture_error.txt', type(exc).__name__)
    version_path=Path(args.target)/'version.py'
    (work/'installed_identity.json').write_text(json.dumps(read_identity(version_path),indent=2,sort_keys=True)+'\n',encoding='utf-8')
    (work/'package_identity.json').write_text(json.dumps(read_identity(PACKAGE_ROOT/'version.py'),indent=2,sort_keys=True)+'\n',encoding='utf-8')
    run_capture(work,'date',['date','-Is'])
    run_capture(work,'uname',['uname','-a'])
    run_capture(work,'uptime',['uptime'])
    run_capture(work,'free',['free','-h'])
    run_capture(work,'df',['df','-hT'])
    run_capture(work,'lsblk',['lsblk','-f'])
    run_capture(work,'findmnt',['findmnt'])
    for unit in ('zendure-controller.service','zendure-replay.service','zendure-status-preview.service','mosquitto.service','evcc.service'):
        run_capture(work,'systemctl_'+unit.replace('.','_'),['systemctl','status',unit,'--no-pager','-l'])
    if args.since_epoch:
        run_capture(work,'controller_journal',['journalctl','-u','zendure-controller.service','--since',f'@{args.since_epoch}','--no-pager','-l'],timeout=25)
    else:
        run_capture(work,'controller_journal',['journalctl','-u','zendure-controller.service','-b','-n','800','--no-pager','-l'],timeout=25)
    run_capture(work,'system_warnings',['journalctl','-p','warning..alert','-b','-n','600','--no-pager','-l'],timeout=25)
    run_capture(work,'kernel_current',['journalctl','-k','-b','-n','900','--no-pager','-l'],timeout=25)
    run_capture(work,'kernel_previous',['journalctl','-k','-b','-1','-n','900','--no-pager','-l'],timeout=25)
    run_capture(work,'system_warnings_previous',['journalctl','-p','warning..alert','-b','-1','-n','900','--no-pager','-l'],timeout=25)
    run_capture(work,'controller_journal_previous',['journalctl','-u','zendure-controller.service','-b','-1','-n','500','--no-pager','-l'],timeout=25)
    run_capture(work,'dmesg_storage_filtered',['bash','-lc',"dmesg -T | egrep -i 'mmc|blk|sda|usb|ext4|vfat|fat|i/o|timeout|blocked|hung|reset|under-voltage|voltage|error|fail|throttled' || true"],timeout=25)
    run_capture(work,'runtime_log_tail',['bash','-lc',f"tail -n 600 {str(Path(args.target)/'logs/zendure_runtime.log')} || true"],timeout=15)
    run_capture(work,'fstab',['bash','-lc','cat /etc/fstab || true'])
    run_capture(work,'boot_cmdline',['bash','-lc','cat /boot/cmdline.txt 2>/dev/null || cat /boot/firmware/cmdline.txt 2>/dev/null || true'])
    run_capture(work,'boot_config',['bash','-lc','cat /boot/config.txt 2>/dev/null || cat /boot/firmware/config.txt 2>/dev/null || true'])
    base=endpoint['base_url']
    for name,path in (('health','/health'),('ready','/ready'),('status','/status'),('graph_runtime','/api/graph/v1/runtime'),('graph_workspace','/api/graph/v1/workspace')):
        http_snapshot(work,name,base+path)
    sanitize_work_tree(work, secret_values, config_data)
    return work


def publish_resync_archive(work: Path, archive: Path) -> Path:
    """Publish the already redacted private capture as an atomic TAR.GZ.

    Reuse the same file boundary as the support ZIP. Compression errors must
    leave an earlier archive and the capture intact. This does not defend
    against concurrent modifications by an external writer.
    """
    files = _capture_files(work)
    if archive.parent.resolve().is_relative_to(work.resolve()):
        raise RuntimeError("SUPPORT_ARCHIVE_INSIDE_CAPTURE")
    fd, temp_name = tempfile.mkstemp(prefix='.zec-resync-', suffix='.tmp', dir=archive.parent)
    os.close(fd)
    temp = Path(temp_name)
    try:
        with tarfile.open(temp, 'w:gz') as tar:
            tar.add(work, arcname=work.name, recursive=False)
            for path in files:
                tar.add(path, arcname=f'{work.name}/{path.relative_to(work)}', recursive=False)
        os.replace(temp, archive)
    finally:
        temp.unlink(missing_ok=True)
    return archive


ROLLBACK_OBSERVATION_SECONDS = 90
ROLLBACK_RETRY_INTERVAL_SECONDS = 1

ROLLBACK_UNITS = ("zendure-controller.service", "zendure-replay.service", "zendure-status-preview.service")


def _rollback_service_states():
    states = {}
    for unit in ROLLBACK_UNITS:
        try:
            cp = subprocess.run(["systemctl", "is-active", unit], capture_output=True, text=True, timeout=2, check=False)
            value = cp.stdout.strip()
            states[unit] = {"state": value, "returncode": cp.returncode,
                            "observed": (cp.returncode == 0 and value == "active") or (cp.returncode in (3, 4) and value in ("inactive", "unknown", "failed"))}
        except (OSError, subprocess.SubprocessError) as exc:
            states[unit] = {"state": "unverified", "observed": False, "error": type(exc).__name__}
    return states


def _rollback_runtime_snapshot(base):
    snapshots = {}
    for name in ("health", "ready"):
        try:
            parsed = fetch_diagnostic_json(base + "/" + name, timeout=2)
            snapshots[name] = parsed if isinstance(parsed, dict) else {"capture_error": "INVALID_DIAGNOSTIC_SHAPE"}
        except Exception as exc:
            snapshots[name] = {"capture_error": type(exc).__name__}
    return snapshots


def _rollback_identity_matches(payload, expected):
    return (isinstance(payload, dict) and payload.get("version") == expected["version"]
            and payload.get("build_id") == expected["build_id"])


def rollback_verification(mode, rollback_rc, target_exists, expected, installed, before_active, services, snapshots):
    """Verify observed restoration only; never start services or repair a rollback."""
    failed = "ROLLBACK_FAILED_OR_UNVERIFIED"
    if rollback_rc != 0:
        return failed, "RESTORE_COMMAND_FAILED"
    if mode not in ("SUPPORTED_UPDATE", "CLEAN_FRESH_INSTALL"):
        return failed, "UNKNOWN_INSTALL_MODE"
    for unit in ROLLBACK_UNITS:
        observation = services.get(unit, {})
        wanted = before_active.get(unit)
        if observation.get("observed") is not True or type(wanted) is not bool:
            return failed, "SERVICE_STATE_UNVERIFIED"
        if wanted and observation.get("state") != "active":
            return failed, "PREVIOUS_SERVICE_NOT_ACTIVE"
        if not wanted and observation.get("state") not in ("inactive", "unknown"):
            return failed, "UNEXPECTED_SERVICE_STATE"
    if mode == "CLEAN_FRESH_INSTALL":
        if target_exists or any(before_active.values()):
            return failed, "CLEAN_FRESH_STATE_NOT_RESTORED"
        return "ROLLBACK_VERIFIED", "CLEAN_FRESH_STATE_RESTORED_NO_PRIOR_RUNTIME"
    if not target_exists or not _rollback_identity_matches(installed, expected):
        return failed, "RESTORED_DISK_IDENTITY_MISMATCH"
    if not before_active[ROLLBACK_UNITS[0]]:
        return "ROLLBACK_COMPLETED_WITH_WARNINGS", "PRIOR_CONTROLLER_INACTIVE_RUNTIME_NOT_TESTED"
    health, ready = snapshots.get("health", {}), snapshots.get("ready", {})
    if not _rollback_identity_matches(health, expected) or health.get("alive") is not True:
        return failed, "RESTORED_HEALTH_NOT_CONFIRMED"
    if not _rollback_identity_matches(ready, expected) or type(ready.get("ready")) is not bool:
        return failed, "RESTORED_READINESS_UNVERIFIED"
    if ready["ready"] is False:
        return "ROLLBACK_COMPLETED_WITH_WARNINGS", "PRIOR_RUNTIME_ALIVE_READINESS_DEGRADED"
    return "ROLLBACK_VERIFIED", "PRIOR_RUNTIME_IDENTITY_HEALTH_READY_CONFIRMED"


def capture_post_rollback(args):
    """Append bounded, read-only, sanitized evidence after restore, not before.

    Use a private staging directory outside the support work tree: even a
    timeout or redaction failure cannot publish unredacted post-rollback files.
    """
    work = Path(args.work_dir)
    _capture_files(work)
    if work.stat().st_mode & 0o077:
        raise RuntimeError("POST_ROLLBACK_REQUIRES_PRIVATE_DIRECTORY")
    target = Path(args.target)
    cfg = target / "config.json"
    expected = {"version": args.source_version, "build_id": args.source_build_id}
    before_active = dict(zip(ROLLBACK_UNITS, (bool(args.controller_was_active), bool(args.replay_was_active), bool(args.preview_was_active))))
    installed = read_identity(target / "version.py")
    endpoint = effective_local_web_endpoint(target=str(target))
    snapshots = {}
    attempts = 0
    started = time.monotonic()
    deadline = started + ROLLBACK_OBSERVATION_SECONDS
    # The shell additionally bounds the whole capture (including redaction).
    # Do not delay a failed restore or safety hold; only observe an actually
    # restored prior runtime. A valid degraded snapshot remains a warning.
    if (args.rollback_exit_code == 0 and args.install_mode == "SUPPORTED_UPDATE"
            and before_active[ROLLBACK_UNITS[0]] and _rollback_identity_matches(installed, expected)):
        while time.monotonic() < deadline:
            attempts += 1
            snapshots = _rollback_runtime_snapshot(endpoint["base_url"])
            health, ready = snapshots.get("health", {}), snapshots.get("ready", {})
            if (_rollback_identity_matches(health, expected) and health.get("alive") is True
                    and _rollback_identity_matches(ready, expected) and type(ready.get("ready")) is bool):
                break
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            time.sleep(min(ROLLBACK_RETRY_INTERVAL_SECONDS, remaining))
    observation_elapsed = time.monotonic() - started
    services = _rollback_service_states()
    result, reason = rollback_verification(args.install_mode, args.rollback_exit_code, target.exists() or target.is_symlink(), expected, installed, before_active, services, snapshots)
    report = {"format": "ZEC_POST_ROLLBACK_DIAGNOSTICS_V1", "verification": result, "reason": reason,
              "rollback_exit_code": args.rollback_exit_code, "install_mode": args.install_mode,
              "expected_previous_identity": expected if args.install_mode == "SUPPORTED_UPDATE" else None,
              "installed_identity": installed, "target_exists": target.exists() or target.is_symlink(),
              "previous_service_activity": before_active, "observed_service_states": services,
              "local_web_endpoint": endpoint, "recorded_epoch_s": time.time(),
              "runtime_readiness_verified": result == "ROLLBACK_VERIFIED" and args.install_mode == "SUPPORTED_UPDATE",
              "automatic_repairs_performed": False,
              "runtime_observation_attempts": attempts,
              "runtime_observation_budget_seconds": ROLLBACK_OBSERVATION_SECONDS,
              "runtime_observation_elapsed_seconds": round(observation_elapsed, 3)}
    with tempfile.TemporaryDirectory(prefix=".zec-post-rollback-", dir=work.parent) as temp:
        staged = Path(temp)
        for name, value in (("verification", report), *snapshots.items()):
            write_text(staged / (name + ".json"), json.dumps(value, indent=2, sort_keys=True))
        run_capture(staged, "controller_journal", ["journalctl", "-u", ROLLBACK_UNITS[0], "--since", f"@{args.since_epoch}", "--no-pager", "-n", "200", "-l"], timeout=6)
        sanitize_work_tree(staged, _secret_values_from_config(cfg), config_for_diagnostic_redaction(cfg))
        # Move only the sanitized directory into the eventual support archive.
        destination = work / "post_rollback"
        if destination.exists() or destination.is_symlink():
            raise RuntimeError("POST_ROLLBACK_CAPTURE_ALREADY_EXISTS")
        os.rename(staged, destination)
    return result


def finalize(work: Path, output_dir: Path, rollback_result: str='', rollback_exit_code: Optional[int]=None, rollback_verification_result: str='') -> Path:
    _capture_files(work)
    if output_dir.resolve().is_relative_to(work.resolve()):
        raise RuntimeError("SUPPORT_ARCHIVE_INSIDE_CAPTURE")
    if rollback_result or rollback_exit_code is not None:
        payload={'result':rollback_result or 'not_applicable','exit_code':rollback_exit_code,'recorded_epoch_s':time.time()}
        if rollback_verification_result:
            payload['verification'] = rollback_verification_result
        (work/'rollback_result.json').write_text(json.dumps(payload,indent=2,sort_keys=True)+'\n',encoding='utf-8')
    files = _capture_files(work)
    output_dir.mkdir(parents=True,exist_ok=True)
    name=work.name[:-5] if work.name.endswith('.work') else work.name
    archive=output_dir/f'{name}.zip'
    # mkstemp creates a 0600 file; publish only a complete ZIP and preserve an
    # earlier successful archive if compression fails. The archive's own hash
    # is external evidence, never an embedded stale hash of a previous ZIP.
    fd, temp_name = tempfile.mkstemp(prefix='.zec-support-', suffix='.tmp', dir=output_dir)
    os.close(fd)
    temp = Path(temp_name)
    try:
        with zipfile.ZipFile(temp,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as zf:
            for path in files:
                if path != work/'archive_sha256.txt':
                    zf.write(path,arcname=f'{name}/{path.relative_to(work)}')
        os.replace(temp, archive)
    finally:
        temp.unlink(missing_ok=True)
    write_text(work/'archive_sha256.txt',sha256_file(archive))
    return archive


def main(argv: Optional[Sequence[str]]=None) -> int:
    ap=argparse.ArgumentParser()
    sub=ap.add_subparsers(dest='cmd',required=True)
    c=sub.add_parser('collect')
    c.add_argument('--label',default='manual')
    c.add_argument('--output-dir',default='/home/pi/Downloads')
    c.add_argument('--work-dir',default='')
    c.add_argument('--target',default='/opt/zendure-controller')
    c.add_argument('--config',default='/opt/zendure-controller/config.json')
    c.add_argument('--install-log',default='')
    c.add_argument('--manifest-report',default='')
    c.add_argument('--since-epoch',default='')
    c.add_argument('--stage',default='manual_support')
    c.add_argument('--error-code',default='')
    c.add_argument('--package-sha256',default='')
    c.add_argument('--source-version',default='')
    c.add_argument('--source-build-id',default='')
    c.add_argument('--target-version',default='')
    c.add_argument('--target-build-id',default='')
    c.add_argument('--defer-finalize',action='store_true')
    f=sub.add_parser('finalize')
    f.add_argument('--work-dir',required=True)
    f.add_argument('--output-dir',default='/home/pi/Downloads')
    f.add_argument('--rollback-result',default='')
    f.add_argument('--rollback-exit-code',type=int)
    f.add_argument('--rollback-verification',default='')
    post=sub.add_parser('post-rollback')
    post.add_argument('--work-dir',required=True)
    post.add_argument('--target',required=True)
    post.add_argument('--install-mode',required=True,choices=('SUPPORTED_UPDATE','CLEAN_FRESH_INSTALL'))
    post.add_argument('--rollback-exit-code',required=True,type=int)
    post.add_argument('--source-version',required=True)
    post.add_argument('--source-build-id',required=True)
    post.add_argument('--since-epoch',required=True,type=int)
    for flag in ('controller-was-active','replay-was-active','preview-was-active'):
        post.add_argument('--'+flag,required=True,type=int,choices=(0,1))
    args=ap.parse_args(argv)
    if args.cmd=='collect':
        work=collect(args)
        if args.defer_finalize:
            print(work)
        else:
            archive=finalize(work,Path(args.output_dir))
            print(archive)
    elif args.cmd=='post-rollback':
        print(capture_post_rollback(args))
    else:
        archive=finalize(Path(args.work_dir),Path(args.output_dir),args.rollback_result,args.rollback_exit_code,args.rollback_verification)
        print(archive)
    return 0
if __name__=='__main__': raise SystemExit(main())
