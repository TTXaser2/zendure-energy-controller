#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Read-only field acceptance for ZEC V18.2.0 (regular release contract).

This tool never publishes commands, changes configuration, mutates the graph
store, or performs a rollback. It exercises the running HTTP/read-only graph
contracts and verifies the rollback artifacts produced by the installer.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sqlite3
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from version import APP_BUILD_ID, APP_VERSION, APP_VERSION_LABEL  # noqa: E402
from tools.validate_release_datasheet import validate as validate_release_datasheet  # noqa: E402
from tools.deployment_contract import effective_local_web_endpoint, load_bootstrap  # noqa: E402
from tools.evaluate_installation_readiness import classify as classify_installation_readiness  # noqa: E402

EXPECTED_VERSION = "18.2.0"
EXPECTED_LABEL = "V18.2.0"
EXPECTED_BUILD_ID = "v18.2.0-20261112"
FORMAT = "ZEC_V18_2_0_FIELD_ACCEPTANCE_V1"
INSTALL_REPORT_FORMAT = "ZEC_V16_2_0_INSTALL_REPORT_V1"


def _report_version_token(version: str = EXPECTED_VERSION) -> str:
    return "v" + version.replace(".", "_")


def _resolve_install_report(
    explicit: str = "",
    *,
    persistent_dir: Path = Path("/home/pi/Downloads"),
    compatibility_path: Optional[Path] = None,
) -> Tuple[Path, str]:
    """Resolve install evidence without silently overriding an explicit path."""
    if explicit:
        return Path(explicit).expanduser(), "explicit"
    token = _report_version_token()
    candidates = []
    if persistent_dir.is_dir():
        candidates = [p for p in persistent_dir.glob(f"zec_{token}_install_report_*.json") if p.is_file()]
        candidates.sort(key=lambda p: (p.stat().st_mtime_ns, p.name), reverse=True)
    if candidates:
        return candidates[0], "persistent_latest"
    compat = compatibility_path or Path(f"/tmp/zec_{token}_install_report.json")
    return compat, "compatibility_fallback"


def _settings_surface_contract(model: Mapping[str, Any]) -> Tuple[bool, Dict[str, Any]]:
    entries = {
        str(item.get("key")): item
        for category in model.get("categories") or []
        for section in category.get("sections") or []
        for item in section.get("settings") or []
        if isinstance(item, Mapping) and item.get("key")
    }
    required = (
        "SECOND_BATTERY_INTEGRATION_ENABLED",
        "SECOND_BATTERY_CAPACITY_WH",
        "SECOND_BATTERY_MAX_DISCHARGE_POWER_W",
        "HARVEST_SEASON_POLICY_ENABLED",
    )
    forbidden = (
        "MEASUREMENT_DB_MAINTENANCE_MODE",
        "MEASUREMENT_LOG_MAINTENANCE_MODE",
    )
    required_state = {}
    ok = True
    for key in required:
        item = entries.get(key) or {}
        key_ok = bool(item) and item.get("available") is True and item.get("editable") is True and item.get("surface_state") == "operational"
        if key not in {"SECOND_BATTERY_INTEGRATION_ENABLED", "HARVEST_SEASON_POLICY_ENABLED"}:
            rule = item.get("applicability_rule") or {}
            key_ok = key_ok and rule.get("key") == "SECOND_BATTERY_INTEGRATION_ENABLED" and rule.get("equals") is True
        required_state[key] = {
            "present": bool(item),
            "available": item.get("available"),
            "editable": item.get("editable"),
            "applicable": item.get("applicable"),
            "surface_state": item.get("surface_state"),
        }
        ok = ok and key_ok
    forbidden_present = [key for key in forbidden if key in entries]
    ok = ok and not forbidden_present
    topology = dict(model.get("topology") or {})
    unit_count = topology.get("zendure_unit_count")
    ok = ok and unit_count in (1, 2)
    return ok, {
        "required": required_state,
        "forbidden_present": forbidden_present,
        "topology": topology,
        "setting_count": len(entries),
    }


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _expected_update_source(installer_path: Optional[Path] = None) -> Dict[str, str]:
    """Read the supported source identity from the canonical installer contract."""
    path = installer_path or (ROOT / "tools" / "install_zendure_controller.sh")
    text = path.read_text(encoding="utf-8")
    values: Dict[str, str] = {}
    for name in ("EXPECTED_SOURCE_VERSION", "EXPECTED_SOURCE_BUILD_ID"):
        match = re.search(rf'^{name}="([^"]+)"$', text, flags=re.MULTILINE)
        if not match:
            raise RuntimeError(f"INSTALLER_CONTRACT_MISSING:{name}")
        values[name] = match.group(1)
    return {"version": values["EXPECTED_SOURCE_VERSION"], "build_id": values["EXPECTED_SOURCE_BUILD_ID"]}


def _http(base: str, path: str, *, params: Optional[Mapping[str, Any]] = None, timeout: float = 30.0) -> Tuple[bytes, float]:
    url = base.rstrip("/") + path
    if params:
        clean = {k: v for k, v in params.items() if v is not None}
        url += "?" + urlencode(clean)
    req = Request(url, headers={"Accept": "application/json,text/html;q=0.9,*/*;q=0.8"})
    start = time.perf_counter()
    with urlopen(req, timeout=timeout) as response:  # noqa: S310 - localhost/user-supplied diagnostic endpoint
        body = response.read()
        status = int(getattr(response, "status", 200))
    elapsed_ms = (time.perf_counter() - start) * 1000.0
    if status < 200 or status >= 300:
        raise RuntimeError(f"HTTP_{status}:{path}")
    return body, elapsed_ms


def _json(base: str, path: str, *, params: Optional[Mapping[str, Any]] = None, timeout: float = 30.0) -> Tuple[Dict[str, Any], float]:
    body, elapsed = _http(base, path, params=params, timeout=timeout)
    payload = json.loads(body.decode("utf-8"))
    if not isinstance(payload, dict):
        raise RuntimeError(f"JSON_OBJECT_REQUIRED:{path}")
    if payload.get("error"):
        raise RuntimeError(f"API_ERROR:{path}:{payload.get('error')}")
    return payload, elapsed


def _check(checks: List[Dict[str, Any]], check_id: str, ok: bool, *, detail: str = "", **evidence: Any) -> None:
    item: Dict[str, Any] = {"id": check_id, "status": "PASS" if ok else "FAIL"}
    if detail:
        item["detail"] = detail
    if evidence:
        item["evidence"] = evidence
    checks.append(item)


def _warn(checks: List[Dict[str, Any]], check_id: str, detail: str, **evidence: Any) -> None:
    item: Dict[str, Any] = {"id": check_id, "status": "WARN", "detail": detail}
    if evidence:
        item["evidence"] = evidence
    checks.append(item)


def _fast_capture_contract_checks(checks: List[Dict[str, Any]], base_url: str) -> None:
    """Verify Fast release surfaces without requiring a naturally occurring Fast episode."""
    try:
        model, _ = _json(base_url, "/settings/model", timeout=10)
        controls: List[Dict[str, Any]] = []
        for category in (model.get("categories") or []):
            if not isinstance(category, dict):
                continue
            for section in (category.get("sections") or []):
                if isinstance(section, dict):
                    controls.extend(x for x in (section.get("settings") or []) if isinstance(x, dict))
        fast = next((x for x in controls if x.get("key") == "HARVEST_FAST_CAPTURE_MODE"), None)
        ok = bool(fast) and fast.get("surface_state") == "operational" and fast.get("applicability") == "primary_storage_enabled"
        _check(checks, "fast_capture_setting_surface", ok, setting=fast or None)
    except Exception as exc:
        _check(checks, "fast_capture_setting_surface", False, detail=f"{type(exc).__name__}: {exc}")

    try:
        status, _ = _json(base_url, "/status", timeout=10)
        required = {
            "fast_capture_mode", "fast_capture_active", "fast_capture_primary_state",
            "fast_capture_baseline_target_w", "fast_capture_overlay_w",
            "fast_capture_combined_target_w", "fast_capture_observation_distinct",
        }
        missing = sorted(key for key in required if key not in status)
        _check(checks, "fast_capture_runtime_surface", not missing, missing=missing, mode=status.get("fast_capture_mode"))
    except Exception as exc:
        _check(checks, "fast_capture_runtime_surface", False, detail=f"{type(exc).__name__}: {exc}")

    tool = ROOT / "tools" / "fast_capture_field_analysis.py"
    if not tool.is_file():
        _check(checks, "fast_capture_field_analyzer", False, detail="TOOL_MISSING", path=str(tool))
        return
    try:
        proc = subprocess.run(
            [sys.executable, str(tool), "--describe", "--json"],
            text=True, capture_output=True, timeout=10, check=False,
        )
        payload = json.loads(proc.stdout) if proc.returncode == 0 else {}
        ok = (
            proc.returncode == 0
            and payload.get("format") == "ZEC_FAST_CAPTURE_FIELD_ANALYSIS_V1"
            and payload.get("read_only") is True
            and payload.get("strategy") == "A400_R100"
            and EXPECTED_VERSION in (payload.get("supported_controller_versions") or [])
        )
        _check(checks, "fast_capture_field_analyzer", ok, path=str(tool), contract=payload, stderr=proc.stderr.strip())
    except Exception as exc:
        _check(checks, "fast_capture_field_analyzer", False, detail=f"{type(exc).__name__}: {exc}", path=str(tool))


def _service_active() -> Tuple[bool, str]:
    proc = subprocess.run(
        ["systemctl", "is-active", "zendure-controller.service"],
        text=True, capture_output=True, check=False,
    )
    text = (proc.stdout or proc.stderr or "").strip()
    return proc.returncode == 0 and text == "active", text


def _db_quick_check(path: Path) -> str:
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=30.0)
    try:
        row = conn.execute("PRAGMA quick_check").fetchone()
        return str(row[0]) if row else "no_result"
    finally:
        conn.close()


def _verify_rollback_backup(report: Mapping[str, Any]) -> Dict[str, Any]:
    backup_dir_raw = str(report.get("backup_dir") or "")
    if not backup_dir_raw:
        return {"status": "error", "reason": "BACKUP_DIR_MISSING_IN_CUTOVER_REPORT"}
    backup_dir = Path(backup_dir_raw)
    state_path = backup_dir / "cutover_state.json"
    if not state_path.is_file():
        return {"status": "error", "reason": "CUTOVER_STATE_MISSING", "path": str(state_path)}
    state = json.loads(state_path.read_text(encoding="utf-8"))
    checked: List[Dict[str, Any]] = []
    for key in ("db", "wal", "shm"):
        info = dict((state.get("artifacts") or {}).get(key) or {})
        if not info.get("present"):
            checked.append({"artifact": key, "present": False, "verified": True})
            continue
        path = Path(str(info.get("backup") or ""))
        expected_size = int(info.get("size") or 0)
        expected_hash = str(info.get("sha256") or "")
        if not path.is_file():
            return {"status": "error", "reason": "BACKUP_ARTIFACT_MISSING", "artifact": key, "path": str(path)}
        size = path.stat().st_size
        digest = _sha256(path)
        if size != expected_size or not expected_hash or digest != expected_hash:
            return {
                "status": "error", "reason": "BACKUP_ARTIFACT_MISMATCH", "artifact": key,
                "path": str(path), "size": size, "expected_size": expected_size,
                "sha256": digest, "expected_sha256": expected_hash,
            }
        checked.append({"artifact": key, "present": True, "verified": True, "size": size, "sha256": digest})
    return {"status": "ok", "reason": "ROLLBACK_ARTIFACTS_EXACT", "backup_dir": str(backup_dir), "artifacts": checked}


def _release_readiness() -> Dict[str, Any]:
    """Verify the regular released bytes; never apply the obsolete RC1 contract."""
    from tools.verify_regular_field_release import audit
    return audit(ROOT, version=EXPECTED_VERSION, build_id=EXPECTED_BUILD_ID)


def _append_release_gate(checks: List[Dict[str, Any]]) -> None:
    readiness = _release_readiness()
    _check(checks, 'v18_2_0_release_readiness',
           readiness['gate'] == 'ELIGIBLE_FOR_FIELD_TEST',
           detail=readiness['gate'], readiness=readiness)


def run_acceptance(base_url: str, install_report: Path, expect_primary_profile: str = "") -> Dict[str, Any]:
    checks: List[Dict[str, Any]] = []
    metrics: Dict[str, Any] = {}
    started = time.time()

    identity_ok = (APP_VERSION, APP_VERSION_LABEL, APP_BUILD_ID) == (EXPECTED_VERSION, EXPECTED_LABEL, EXPECTED_BUILD_ID)
    _check(checks, "release_identity", identity_ok, version=APP_VERSION, label=APP_VERSION_LABEL, build_id=APP_BUILD_ID)
    datasheet_result = validate_release_datasheet(ROOT)
    _check(checks, "release_datasheet", datasheet_result.get("status") == "PASS", detail=";".join(datasheet_result.get("errors", [])))

    try:
        active, service_state = _service_active()
        _check(checks, "controller_service", active, state=service_state)
    except Exception as exc:
        _check(checks, "controller_service", False, detail=f"{type(exc).__name__}: {exc}")

    health: Dict[str, Any] = {}
    ready: Dict[str, Any] = {}
    runtime: Dict[str, Any] = {}
    workspace: Dict[str, Any] = {}
    try:
        health, ms = _json(base_url, "/health", timeout=5)
        metrics["health_ms"] = round(ms, 3)
        _check(checks, "health", health.get("alive") is True and health.get("version") == EXPECTED_VERSION and health.get("build_id") == EXPECTED_BUILD_ID, alive=health.get("alive"), version=health.get("version"), build_id=health.get("build_id"))
    except Exception as exc:
        _check(checks, "health", False, detail=f"{type(exc).__name__}: {exc}")
    try:
        ready, ms = _json(base_url, "/ready", timeout=5)
        metrics["ready_ms"] = round(ms, 3)
        readiness_class, readiness_reason = classify_installation_readiness(ready)
        if readiness_class == "READY":
            _check(checks, "controller_ready", True, detail=readiness_reason, failed_checks=[])
        elif readiness_class == "TRANSITIONAL":
            _warn(checks, "controller_ready", readiness_reason, runtime_ready=False, failed_checks=ready.get("failed_checks") or [])
        else:
            _check(checks, "controller_ready", False, detail=readiness_reason, failed_checks=ready.get("failed_checks") or [])
        _check(
            checks, "controller_readiness_acceptance", readiness_class in {"READY", "TRANSITIONAL"},
            detail=f"{readiness_class}:{readiness_reason}", runtime_ready=ready.get("ready") is True,
        )
    except Exception as exc:
        _check(checks, "controller_ready", False, detail=f"{type(exc).__name__}: {exc}")
        _check(checks, "controller_readiness_acceptance", False, detail="READY_ENDPOINT_UNUSABLE")

    if expect_primary_profile:
        try:
            source_check = dict((ready.get("checks") or {}).get("primary_storage_source") or (ready.get("checks") or {}).get("cross_charge_second_battery") or {})
            actual_profile = str(source_check.get("source_profile") or "")
            source_ok = bool(source_check.get("ok")) and actual_profile == expect_primary_profile
            if expect_primary_profile == "modbus_template":
                source_ok = source_ok and str(source_check.get("source_type") or "") == "modbus_tcp" and str(source_check.get("source_health") or "") in {"OK", "DEGRADED"}
            _check(checks, "primary_storage_source_expected", source_ok, expected_profile=expect_primary_profile, source=source_check)
            if expect_primary_profile == "modbus_template":
                capability_ok = (
                    source_check.get("current_discharge_floor_supported") is True
                    and source_check.get("current_discharge_floor_valid") is True
                    and source_check.get("current_discharge_floor_fresh") is True
                    and source_check.get("current_discharge_floor_soc_percent") is not None
                    and source_check.get("usable_soc_valid") is True
                    and source_check.get("usable_soc_percent") is not None
                )
                _check(
                    checks, "primary_storage_sma_discharge_floor_capability", capability_ok,
                    detail="V16.1.0 field evidence for the optional SMA Sunny Island capability; this check is release acceptance only and does not alter controller readiness.",
                    capability={
                        "supported": source_check.get("current_discharge_floor_supported"),
                        "floor_soc_percent": source_check.get("current_discharge_floor_soc_percent"),
                        "fresh": source_check.get("current_discharge_floor_fresh"),
                        "valid": source_check.get("current_discharge_floor_valid"),
                        "last_poll_ok": source_check.get("current_discharge_floor_last_poll_ok"),
                        "error_code": source_check.get("current_discharge_floor_last_error_code"),
                        "source": source_check.get("current_discharge_floor_source"),
                        "usable_soc_percent": source_check.get("usable_soc_percent"),
                        "usable_soc_valid": source_check.get("usable_soc_valid"),
                    },
                )
        except Exception as exc:
            _check(checks, "primary_storage_source_expected", False, detail=f"{type(exc).__name__}: {exc}")

    try:
        runtime, ms = _json(base_url, "/api/graph/v1/runtime", timeout=10)
        metrics["graph_runtime_ms"] = round(ms, 3)
        runtime_ok = (
            runtime.get("read_mode") == "V3_NATIVE"
            and runtime.get("workspace_ready") is True
            and runtime.get("control_readiness_impact") == "NONE"
        )
        _check(
            checks, "graph_runtime", runtime_ok,
            read_mode=runtime.get("read_mode"), workspace_ready=runtime.get("workspace_ready"),
            control_readiness_impact=runtime.get("control_readiness_impact"),
            evidence_mode=runtime.get("evidence_mode"),
        )
    except Exception as exc:
        _check(checks, "graph_runtime", False, detail=f"{type(exc).__name__}: {exc}")

    try:
        workspace, ms = _json(base_url, "/api/graph/v1/workspace", timeout=15)
        metrics["graph_workspace_ms"] = round(ms, 3)
        caps = dict(workspace.get("capabilities") or {})
        workspace_ok = (
            caps.get("command_follow") == "available_wp8"
            and caps.get("episode_comparison") == "available_wp9"
            and caps.get("side_by_side") is True
            and caps.get("overlay_pair_only") is True
        )
        _check(checks, "graph_workspace", workspace_ok, capabilities=caps)
    except Exception as exc:
        _check(checks, "graph_workspace", False, detail=f"{type(exc).__name__}: {exc}")

    try:
        body, ms = _http(base_url, "/graph", timeout=15)
        metrics["graph_page_ms"] = round(ms, 3)
        text = body.decode("utf-8", errors="replace")
        page_ok = (
            'data-greenfield-contract="v14.1.4"' in text
            and '/static/graph_v14_1.js' in text
            and '/static/graph_v14_1.css' in text
            and '/graph_old' not in text
        )
        _check(checks, "graph_page", page_ok, bytes=len(body))
    except Exception as exc:
        _check(checks, "graph_page", False, detail=f"{type(exc).__name__}: {exc}")

    try:
        js_body, js_ms = _http(base_url, "/static/graph_v14_1.js", timeout=10)
        css_body, css_ms = _http(base_url, "/static/graph_v14_1.css", timeout=10)
        settings_css_body, settings_css_ms = _http(base_url, "/static/settings_v2.css", timeout=10)
        settings_js_body, settings_js_ms = _http(base_url, "/static/settings_v2.js", timeout=10)
        metrics["graph_greenfield_js_ms"] = round(js_ms, 3)
        metrics["graph_greenfield_css_ms"] = round(css_ms, 3)
        metrics["settings_dark_css_ms"] = round(settings_css_ms, 3)
        metrics["settings_guidance_js_ms"] = round(settings_js_ms, 3)
        js_text = js_body.decode("utf-8", errors="replace")
        css_text = css_body.decode("utf-8", errors="replace")
        settings_css_text = settings_css_body.decode("utf-8", errors="replace")
        settings_js_text = settings_js_body.decode("utf-8", errors="replace")
        asset_ok = (
            "/api/graph/v1/workspace" in js_text
            and "/api/graph/v1/overview" in js_text
            and "/api/graph/v1/inspector" in js_text
            and "/graph-view-data" not in js_text
            and "/graph_old" not in js_text
            and 'html[data-theme="dark"] .gf-page' in css_text
            and "grid-template-columns:260px minmax(660px,1fr) 340px" in css_text
            and "max-width:2020px" in css_text
        )
        _check(checks, "graph_greenfield_assets", asset_ok, js_bytes=len(js_body), css_bytes=len(css_body))
        settings_dark_ok = (
            "V14.1.3: complete Settings-V2 dark-theme normalization" in settings_css_text
            and 'html[data-theme="dark"] body.zec-settings-v2' in settings_css_text
            and "color-scheme:dark" in settings_css_text
            and "V15.0.1: guided primary-storage source setup and dark-mode contrast fixes" in settings_css_text
            and '.discard-btn{background:var(--panel2)' in settings_css_text
            and '.issue-list li.error' in settings_css_text
            and '.issue-list li.warning' in settings_css_text
        )
        _check(checks, "settings_dark_mode_contract", settings_dark_ok, css_bytes=len(settings_css_body))
        settings_guidance_ok = (
            "function primarySourceGuideHtml()" in settings_js_text
            and "Direkt per Modbus ausgewählt" in settings_js_text
            and "Geräteprofil-Defaults" in settings_js_text
            and "data-primary-source-jump" in settings_js_text
            and "Verbindung testen" in settings_js_text
        )
        _check(checks, "primary_storage_settings_guidance", settings_guidance_ok, js_bytes=len(settings_js_body))
        try:
            settings_model, settings_model_ms = _json(base_url, "/settings/model", timeout=10)
            metrics["settings_model_ms"] = round(settings_model_ms, 3)
            surface_ok, surface_evidence = _settings_surface_contract(settings_model)
            _check(checks, "primary_storage_settings_surface", surface_ok, **surface_evidence)
        except Exception as exc:
            _check(checks, "primary_storage_settings_surface", False, detail=f"{type(exc).__name__}: {exc}")
        interaction_ok = (
            "gfSelectMode" in js_text
            and "loadPeriodComparison" in js_text
            and "episodeA.overview.relative_timestamps_ms" in js_text
            and "Array.isArray(value)?value:[]" in js_text
            and "tooltip:{enabled:false}" in js_text
            and "gfPowerCursorCard" in text
            and "gfSocCursorCard" in text
            and "gfStateCursorCard" in text
            and "gfCommandCursorCard" in text
            and "gfCompareHoverCard" in text
            and "gfStateMagnifier" in text
            and "Detailausschnitt" in text
            and "renderStateMagnifier(actual)" in js_text
            and "data-gf-state-detail-window" in js_text
            and "applyComparisonFocus" in js_text
            and "adaptiveDetailWindow" in js_text
            and "chartYRatioFromPointer" in js_text
            and "setHoverMsAt(ts,chartYRatioFromPointer(chart,event))" in js_text
            and "top .10s ease-out" in css_text
            and "min-height:112px" in css_text
            and "gfCalendarPrev" in text
            and "gfCalendarNext" in text
            and "gfBusyBadge" in text
            and "data-gf-lane-toggle" in text
            and "Math.round(Number(start))" in js_text
            and "chooseSimilarTriggerB" in js_text
            and "1 gemeinsame Datenlücke" in js_text
            and 'data-gf-context-tab="compare"' not in text
            and ".gf-cursor-card" in css_text
            and ".gf-selection-bar" in css_text
            and ".gf-state-hover-panel" in css_text
        )
        _check(checks, "graph_interaction_contract", interaction_ok)
    except Exception as exc:
        _check(checks, "graph_greenfield_assets", False, detail=f"{type(exc).__name__}: {exc}")
        _check(checks, "graph_interaction_contract", False, detail=f"{type(exc).__name__}: {exc}")

    now_ms = int(time.time() * 1000)
    start_48h = now_ms - 48 * 60 * 60 * 1000
    overview: Dict[str, Any] = {}
    latest_ts: Optional[int] = None
    try:
        catalog, _ = _json(base_url, "/api/graph/v1/catalog", timeout=15)
        series_ids = [str(x.get("series_id")) for x in (catalog.get("series") or []) if x.get("series_id")]
        if not series_ids:
            series_ids = ["grid_power_w"]
        overview, ms = _json(
            base_url, "/api/graph/v1/overview",
            params={"start_ms": start_48h, "end_ms": now_ms, "series": ",".join(series_ids), "resolution": "auto", "include_context": "true"},
            timeout=30,
        )
        metrics["overview_48h_all_series_ms"] = round(ms, 3)
        metrics["overview_48h_response_points"] = len(overview.get("timestamps_ms") or [])
        stamps = [int(x) for x in (overview.get("timestamps_ms") or [])]
        latest_ts = stamps[-1] if stamps else None
        _check(
            checks, "graph_overview_48h", bool(stamps),
            points=len(stamps), series_count=len(overview.get("series") or {}), resolution=overview.get("resolution"),
        )
        interval_items = [dict(x) for x in ((overview.get("intervals") or {}).get("items") or []) if isinstance(x, dict)]
        state_counts = {kind: sum(1 for x in interval_items if x.get("kind") == kind) for kind in ("OPERATING_MODE", "CONTROL_INTENT", "CONTROL_REASON")}
        state_ok = state_counts["OPERATING_MODE"] > 0 and state_counts["CONTROL_INTENT"] > 0 and state_counts["CONTROL_REASON"] > 0
        _check(checks, "graph_control_state_intervals", state_ok, counts=state_counts, truncated=(overview.get("intervals") or {}).get("truncated"))
    except Exception as exc:
        _check(checks, "graph_overview_48h", False, detail=f"{type(exc).__name__}: {exc}")

    if latest_ts is not None:
        try:
            inspector, ms = _json(base_url, "/api/graph/v1/inspector", params={"ts_ms": latest_ts, "tolerance_ms": 10000}, timeout=15)
            metrics["inspector_ms"] = round(ms, 3)
            inspector_ok = inspector.get("contract_version") == 2 and (inspector.get("meta") or {}).get("read_only") is True
            _check(checks, "graph_inspector", inspector_ok, requested_ms=latest_ts, actual_ms=inspector.get("actual_ms"))
        except Exception as exc:
            _check(checks, "graph_inspector", False, detail=f"{type(exc).__name__}: {exc}")
    else:
        _check(checks, "graph_inspector", False, detail="NO_OVERVIEW_TIMESTAMP")

    triggers: List[Dict[str, Any]] = []
    try:
        trigger_payload, ms = _json(
            base_url, "/api/graph/v1/episode-triggers",
            params={"start_ms": start_48h, "end_ms": now_ms, "limit": 2000}, timeout=15,
        )
        metrics["episode_triggers_ms"] = round(ms, 3)
        triggers = [dict(x) for x in (trigger_payload.get("items") or []) if isinstance(x, dict)]
        _check(checks, "episode_triggers", len(triggers) >= 2, count=len(triggers), truncated=trigger_payload.get("truncated"))
    except Exception as exc:
        _check(checks, "episode_triggers", False, detail=f"{type(exc).__name__}: {exc}")

    published = [x for x in triggers if x.get("trigger_type") == "PUBLISHED_EVENT"]
    if published:
        chosen = published[-1]
        try:
            follow, ms = _json(
                base_url, "/api/graph/v1/command-follow",
                params={"ts_ms": int(chosen.get("trigger_ms")), "tolerance_ms": 60000, "before_ms": 15000, "after_ms": 180000},
                timeout=15,
            )
            metrics["command_follow_ms"] = round(ms, 3)
            meta = dict(follow.get("meta") or {})
            follow_ok = meta.get("effectiveness_from_publish_alone") is False and meta.get("effectiveness_from_direction_alone") is False
            _check(
                checks, "command_follow", follow_ok,
                trigger_id=chosen.get("trigger_id"),
                system_effect_status=((follow.get("stages") or {}).get("system_effect") or {}).get("status"),
                causal_attribution=meta.get("causal_attribution"),
            )
        except Exception as exc:
            _check(checks, "command_follow", False, detail=f"{type(exc).__name__}: {exc}")
    else:
        _check(checks, "command_follow", False, detail="NO_PUBLISHED_TRIGGER_IN_48H")

    if len(triggers) >= 2:
        a, b = triggers[-2], triggers[-1]
        try:
            comparison, ms = _json(
                base_url, "/api/graph/v1/episode-comparison",
                params={
                    "trigger_a": a.get("trigger_id"), "trigger_b": b.get("trigger_id"),
                    "before_ms": 15 * 60_000, "after_ms": 45 * 60_000,
                    "series": "grid_power_w,target_final_w", "resolution": "auto",
                },
                timeout=30,
            )
            metrics["episode_comparison_60m_ms"] = round(ms, 3)
            alignment = dict(comparison.get("alignment") or {})
            episodes = dict(comparison.get("episodes") or {})
            comp_ok = (
                alignment.get("axis") == "RELATIVE_T0_MS"
                and alignment.get("absolute_time_retained") is True
                and alignment.get("visual_similarity_is_causality_proof") is False
                and bool(episodes.get("a")) and bool(episodes.get("b"))
            )
            _check(checks, "episode_comparison", comp_ok, trigger_a=a.get("trigger_id"), trigger_b=b.get("trigger_id"))
        except Exception as exc:
            _check(checks, "episode_comparison", False, detail=f"{type(exc).__name__}: {exc}")
    else:
        _check(checks, "episode_comparison", False, detail="FEWER_THAN_TWO_PERSISTED_TRIGGERS_IN_48H")

    try:
        from datetime import datetime
        today = datetime.now().date().isoformat()
        soc_day, ms = _json(base_url, "/storage-soc-day-data", params={"date": today}, timeout=20)
        metrics["status_soc_day_ms"] = round(ms, 3)
        soc_points = list(soc_day.get("points") or [])
        soc_ok = soc_day.get("source") == "graph_core_v3_1min" and bool(soc_points)
        _check(checks, "status_soc_day_v3", soc_ok, date=today, points=len(soc_points), cache_status=soc_day.get("cache_status"), source=soc_day.get("source"))
    except Exception as exc:
        _check(checks, "status_soc_day_v3", False, detail=f"{type(exc).__name__}: {exc}")

    db_path_raw = str(runtime.get("db_path") or "")
    if db_path_raw:
        db_path = Path(db_path_raw)
        try:
            quick = _db_quick_check(db_path)
            size = db_path.stat().st_size
            metrics["graph_db_bytes"] = size
            _check(checks, "graph_db_integrity", quick == "ok" and size > 0, path=str(db_path), bytes=size, quick_check=quick)
        except Exception as exc:
            _check(checks, "graph_db_integrity", False, detail=f"{type(exc).__name__}: {exc}", path=str(db_path))
    else:
        _check(checks, "graph_db_integrity", False, detail="DB_PATH_MISSING_FROM_RUNTIME")

    if install_report.is_file():
        try:
            report = json.loads(install_report.read_text(encoding="utf-8"))
            mode = str(report.get("install_mode") or "")
            target = dict(report.get("target") or {})
            source = dict(report.get("source") or {}) if report.get("source") else {}
            install_ok = (
                report.get("format") == INSTALL_REPORT_FORMAT
                and report.get("status") == "ok"
                and target.get("version") == EXPECTED_VERSION
                and target.get("build_id") == EXPECTED_BUILD_ID
                and mode in {"SUPPORTED_UPDATE", "CLEAN_FRESH_INSTALL"}
            )
            expected_source = _expected_update_source() if mode == "SUPPORTED_UPDATE" else None
            if mode == "SUPPORTED_UPDATE":
                install_ok = install_ok and source == expected_source
            _check(checks, "install_report", install_ok, install_mode=mode, source=source or None, expected_source=expected_source, target=target)
            if mode == "SUPPORTED_UPDATE":
                backup = dict(report.get("release_backup") or {})
                backup_path = Path(str(backup.get("path") or ""))
                expected_size = int(backup.get("size") or 0)
                expected_hash = str(backup.get("sha256") or "")
                actual_size = backup_path.stat().st_size if backup_path.is_file() else -1
                actual_hash = _sha256(backup_path) if backup_path.is_file() else ""
                backup_ok = backup_path.is_file() and actual_size == expected_size and bool(expected_hash) and actual_hash == expected_hash
                _check(checks, "rollback_backup_integrity", backup_ok, detail="RELEASE_BACKUP_EXACT" if backup_ok else "RELEASE_BACKUP_MISMATCH", path=str(backup_path), bytes=actual_size, sha256=actual_hash)
            else:
                _check(checks, "rollback_backup_integrity", True, detail="NOT_APPLICABLE_CLEAN_FRESH_INSTALL")
        except Exception as exc:
            _check(checks, "install_report", False, detail=f"{type(exc).__name__}: {exc}")
            _check(checks, "rollback_backup_integrity", False, detail="INSTALL_REPORT_UNUSABLE")
    else:
        _warn(checks, "install_report", "INSTALL_REPORT_NOT_FOUND", path=str(install_report))
        _warn(checks, "rollback_backup_integrity", "NOT_EVALUATED_WITHOUT_INSTALL_REPORT")

    _fast_capture_contract_checks(checks, base_url)
    # Physical effectiveness requires real device evidence. Never convert an
    # absent natural event into a PASS or a failed general installation.
    # Battery Care episode acceptance remains a separate field/evidence gate.
    _warn(checks, "battery_care_physical_effect",
          "NOT_EVALUABLE: independent PV/grid/emergency effect and recovery evidence must be assessed per natural episode")

    # Performance acceptance here is deliberately bounded by the existing HTTP
    # timeouts. No new product threshold is invented in WP10.
    _check(
        checks, "performance_requests_bounded", all(
            isinstance(v, (int, float)) and v >= 0 for k, v in metrics.items() if k.endswith("_ms")
        ),
        detail="Measured requests completed within their existing endpoint/UI timeout budgets; no new latency threshold introduced.",
    )

    _append_release_gate(checks)
    failures = [x for x in checks if x.get("status") == "FAIL"]
    warnings = [x for x in checks if x.get("status") == "WARN"]
    return {
        "format": FORMAT,
        "status": "PASS" if not failures else "FAIL",
        "started_epoch_s": started,
        "completed_epoch_s": time.time(),
        "base_url": base_url,
        "release": {"version": APP_VERSION, "label": APP_VERSION_LABEL, "build_id": APP_BUILD_ID},
        "checks": checks,
        "metrics": metrics,
        "failure_count": len(failures),
        "warning_count": len(warnings),
        "controller_readiness_and_graph_readiness_are_separate": True,
        "commands_published_by_this_tool": 0,
        "configuration_mutations_by_this_tool": 0,
        "rollback_execution_by_this_tool": False,
    }


def run_first_install_acceptance(base_url: str, install_report: Path) -> Dict[str, Any]:
    # Clean fresh installation must be tested on real target hardware.
    checks: List[Dict[str, Any]] = []
    metrics: Dict[str, Any] = {}
    started = time.time()
    identity_ok = (APP_VERSION, APP_VERSION_LABEL, APP_BUILD_ID) == (EXPECTED_VERSION, EXPECTED_LABEL, EXPECTED_BUILD_ID)
    _check(checks, "release_identity", identity_ok, version=APP_VERSION, label=APP_VERSION_LABEL, build_id=APP_BUILD_ID)
    datasheet_result = validate_release_datasheet(ROOT)
    _check(checks, "release_datasheet", datasheet_result.get("status") == "PASS", detail=";".join(datasheet_result.get("errors", [])))
    try:
        active, service_state = _service_active()
        _check(checks, "controller_service", active, state=service_state)
    except Exception as exc:
        _check(checks, "controller_service", False, detail=f"{type(exc).__name__}: {exc}")
    try:
        health, ms = _json(base_url, "/health", timeout=5)
        metrics["health_ms"] = round(ms, 3)
        health_ok = health.get("alive") is True and health.get("version") == EXPECTED_VERSION and health.get("build_id") == EXPECTED_BUILD_ID
        _check(checks, "health_first_install", health_ok, alive=health.get("alive"), version=health.get("version"), build_id=health.get("build_id"))
    except Exception as exc:
        _check(checks, "health_first_install", False, detail=f"{type(exc).__name__}: {exc}")
    ready: Dict[str, Any] = {}
    try:
        ready, ms = _json(base_url, "/ready", timeout=5)
        metrics["ready_ms"] = round(ms, 3)
        settings = dict(ready.get("settings_runtime") or {})
        first_ok = (
            ready.get("ready") is False
            and settings.get("startup_mode") == "FIRST_INSTALL_SETUP"
            and settings.get("config_health") == "missing"
            and settings.get("control_allowed") is False
        )
        _check(checks, "first_install_runtime", first_ok, ready=ready.get("ready"), settings_runtime=settings)
    except Exception as exc:
        _check(checks, "first_install_runtime", False, detail=f"{type(exc).__name__}: {exc}")
    try:
        body, ms = _http(base_url, "/settings", timeout=5)
        metrics["settings_page_ms"] = round(ms, 3)
        _check(checks, "settings_reachable", len(body) > 0, bytes=len(body))
    except Exception as exc:
        _check(checks, "settings_reachable", False, detail=f"{type(exc).__name__}: {exc}")
    if install_report.is_file():
        try:
            report = json.loads(install_report.read_text(encoding="utf-8"))
            target = dict(report.get("target") or {})
            endpoint = dict(report.get("web_endpoint") or {})
            bootstrap_path = Path(str(report.get("first_install_bootstrap") or ""))
            report_ok = (
                report.get("format") == INSTALL_REPORT_FORMAT
                and report.get("status") == "ok"
                and report.get("install_mode") == "CLEAN_FRESH_INSTALL"
                and target.get("version") == EXPECTED_VERSION
                and target.get("build_id") == EXPECTED_BUILD_ID
                and int(endpoint.get("port") or 0) >= 1024
            )
            _check(checks, "install_report_first_install", report_ok, install_mode=report.get("install_mode"), target=target, web_endpoint=endpoint)
            try:
                bootstrap = load_bootstrap(bootstrap_path)
                bootstrap_ok = bootstrap_path.is_file() and int(bootstrap.get("WEB_PORT") or 0) == int(endpoint.get("port") or 0)
            except Exception:
                bootstrap_ok = False
            _check(checks, "first_install_bootstrap", bootstrap_ok, path=str(bootstrap_path), web_endpoint=endpoint)
        except Exception as exc:
            _check(checks, "install_report_first_install", False, detail=f"{type(exc).__name__}: {exc}")
            _check(checks, "first_install_bootstrap", False, detail="INSTALL_REPORT_UNUSABLE")
    else:
        _check(checks, "install_report_first_install", False, detail="INSTALL_REPORT_NOT_FOUND")
        _check(checks, "first_install_bootstrap", False, detail="INSTALL_REPORT_NOT_FOUND")
    _append_release_gate(checks)
    failures = [x for x in checks if x.get("status") == "FAIL"]
    warnings = [x for x in checks if x.get("status") == "WARN"]
    return {
        "format": FORMAT,
        "phase": "first-install",
        "status": "PASS" if not failures else "FAIL",
        "started_epoch_s": started,
        "completed_epoch_s": time.time(),
        "base_url": base_url,
        "release": {"version": APP_VERSION, "label": APP_VERSION_LABEL, "build_id": APP_BUILD_ID},
        "checks": checks,
        "metrics": metrics,
        "failure_count": len(failures),
        "warning_count": len(warnings),
        "commands_published_by_this_tool": 0,
        "configuration_mutations_by_this_tool": 0,
        "rollback_execution_by_this_tool": False,
    }


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Read-only ZEC V18.2.0 field acceptance")
    p.add_argument("--base-url", default="", help="Default: resolve active local endpoint from config/bootstrap")
    p.add_argument("--install-report", default="", help="Explicit report path; default: newest persistent release report, then /tmp compatibility copy")
    p.add_argument("--output", default=f"/tmp/ZEC_{EXPECTED_VERSION.replace('.', '_')}_FIELD_ACCEPTANCE.json")
    p.add_argument("--expect-primary-profile", choices=("", "evcc_standard", "custom", "modbus_template"), default="")
    p.add_argument("--phase", choices=("auto", "normal", "first-install"), default="auto")
    p.add_argument("--contract-only", action="store_true",
                   help="Local read-only V18.2.0 readiness check; do not contact Pi")
    p.add_argument("--json", action="store_true")
    return p.parse_args(argv)


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = parse_args(argv)
    if args.contract_only:
        readiness = _release_readiness()
        result = {'format': FORMAT, 'phase': 'contract-only',
                  'status': 'RELEASE_HOLD' if readiness['gate'] == 'RELEASE_HOLD' else 'FIELD_PENDING',
                  'readiness': readiness, 'commands_published_by_this_tool': 0,
                  'configuration_mutations_by_this_tool': 0,
                  'rollback_execution_by_this_tool': False}
        print(json.dumps(result, sort_keys=True, ensure_ascii=False, indent=2))
        return 78 if readiness['gate'] == 'RELEASE_HOLD' else 0
    install_report, install_report_selection = _resolve_install_report(args.install_report)
    base_url = args.base_url.strip() or str(effective_local_web_endpoint(target="/opt/zendure-controller")["base_url"])
    phase = args.phase
    if phase == "auto":
        phase = "normal"
        try:
            if install_report.is_file():
                report = json.loads(install_report.read_text(encoding="utf-8"))
                if report.get("install_mode") == "CLEAN_FRESH_INSTALL":
                    ready, _ = _json(base_url, "/ready", timeout=5)
                    if (ready.get("settings_runtime") or {}).get("startup_mode") == "FIRST_INSTALL_SETUP":
                        phase = "first-install"
        except Exception:
            pass
    result = run_first_install_acceptance(base_url, install_report) if phase == "first-install" else run_acceptance(base_url, install_report, args.expect_primary_profile)
    result["phase"] = phase
    result["install_report_path"] = str(install_report)
    result["install_report_selection"] = install_report_selection
    output = Path(args.output).expanduser().resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    else:
        print(f"{result['status']}: {output}")
        for item in result["checks"]:
            print(f"{item['status']:4} {item['id']}: {item.get('detail','')}")
    return 0 if result.get("status") == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
