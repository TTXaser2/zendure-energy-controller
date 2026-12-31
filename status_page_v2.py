# SPDX-License-Identifier: AGPL-3.0-or-later
"""Standalone V2 status-page renderer.

The page deliberately does not reuse the historical status-card markup.  It
consumes only the compact status view model and dedicated cached graph APIs.
"""

from __future__ import annotations

import html
import json
import math
from typing import Any, Dict, Iterable

from version import APP_VERSION_LABEL


def _e(value: Any) -> str:
    return html.escape("" if value is None else str(value))


def _icon(name: str) -> str:
    paths = {
        "home": '<path d="M3 11.5 12 4l9 7.5"/><path d="M5.5 10.5V20h13v-9.5"/>',
        "graph": '<path d="M4 18V6"/><path d="M4 18h16"/><path d="m6 15 4-5 3 3 5-7"/>',
        "settings": '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.9l.1.1-2.8 2.8-.1-.1a1.7 1.7 0 0 0-1.9-.3 1.7 1.7 0 0 0-1 1.6v.2h-4V21a1.7 1.7 0 0 0-1-1.6 1.7 1.7 0 0 0-1.9.3l-.1.1L4.2 17l.1-.1a1.7 1.7 0 0 0 .3-1.9A1.7 1.7 0 0 0 3 14H2.8v-4H3a1.7 1.7 0 0 0 1.6-1 1.7 1.7 0 0 0-.3-1.9L4.2 7 7 4.2l.1.1a1.7 1.7 0 0 0 1.9.3A1.7 1.7 0 0 0 10 3V2.8h4V3a1.7 1.7 0 0 0 1 1.6 1.7 1.7 0 0 0 1.9-.3l.1-.1L19.8 7l-.1.1a1.7 1.7 0 0 0-.3 1.9 1.7 1.7 0 0 0 1.6 1h.2v4H21a1.7 1.7 0 0 0-1.6 1Z"/>',
        "analysis": '<path d="M4 12h3l2-5 4 10 2-5h5"/>',
        "manual": '<path d="M4 5.5A3.5 3.5 0 0 1 7.5 2H12v18H7.5A3.5 3.5 0 0 0 4 23.5Z"/><path d="M20 5.5A3.5 3.5 0 0 0 16.5 2H12v18h4.5a3.5 3.5 0 0 1 3.5 3.5Z"/>',
        "meter": '<path d="M4 17a8 8 0 1 1 16 0"/><path d="m12 17 4-5"/><path d="M8 17h8"/>',
        "mode": '<path d="M4.5 9A8 8 0 0 1 18 5.5"/><path d="M18 2v4h-4"/><path d="M19.5 15A8 8 0 0 1 6 18.5"/><path d="M6 22v-4h4"/>',
        "battery": '<rect x="3" y="6" width="17" height="12" rx="2"/><path d="M20 10h2v4h-2"/><path d="M7 10h6"/><path d="M10 7v6"/>',
        "primary": '<rect x="3" y="5" width="18" height="13" rx="2"/><path d="M8 21h8"/><path d="M12 18v3"/><path d="M7 9h10"/>',
        "radio": '<path d="M5 9a10 10 0 0 0 0 6"/><path d="M8 11a6 6 0 0 0 0 2"/><path d="M19 9a10 10 0 0 1 0 6"/><path d="M16 11a6 6 0 0 1 0 2"/><circle cx="12" cy="12" r="2"/>',
        "database": '<ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v6c0 1.7 3.6 3 8 3s8-1.3 8-3V5"/><path d="M4 11v6c0 1.7 3.6 3 8 3s8-1.3 8-3v-6"/>',
        "diagnostics": '<path d="M4 18h16"/><path d="M6 15V9"/><path d="M10 15V5"/><path d="M14 15v-3"/><path d="M18 15V7"/>',
        "resources": '<rect x="5" y="5" width="14" height="14" rx="2"/><path d="M9 2v3M15 2v3M9 19v3M15 19v3M2 9h3M2 15h3M19 9h3M19 15h3"/>',
        "events": '<path d="M7 4h10v16H7z"/><path d="M9 8h6M9 12h6M9 16h4"/>',
        "info": '<circle cx="12" cy="12" r="9"/><path d="M12 11v6"/><path d="M12 7h.01"/>',
        "clock": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    }
    body = paths.get(name, paths["info"])
    return f'<svg class="zec-icon" viewBox="0 0 24 24" aria-hidden="true">{body}</svg>'


def _info_button(title: str, text: str, *, extra_attrs: str = "") -> str:
    attrs = f" {extra_attrs.strip()}" if extra_attrs.strip() else ""
    return (
        f'<button type="button" class="zec-info-button" data-info-title="{_e(title)}" '
        f'data-info-text="{_e(text)}" aria-label="Information zu {_e(title)}"{attrs}>{_icon("info")}</button>'
    )


def _ring(key: str, label: str, soc: Any, subtitle: str = "SOC aktuell", tone: str = "ok") -> str:
    try:
        n = float(soc)
        if not math.isfinite(n) or not 0 <= n <= 100:
            raise ValueError("invalid SoC")
        value = n
        shown = f"{round(n):.0f} %"
        valid = True
    except Exception:
        value = 0.0
        shown = "—"
        valid = False
    return f'''
      <div class="zec-soc-block" data-ring-block="{_e(key)}">
        <div class="zec-soc-ring {'is-unknown' if not valid or tone == 'unknown' else ('is-' + tone if tone in ('warn', 'bad') else '')}" data-ring="{_e(key)}" style="--soc:{value:.2f}">
          <div class="zec-soc-ring-inner">
            <strong data-zec="{_e(key)}.soc_text">{_e(shown)}</strong>
            <span>{_e(label)}</span>
          </div>
        </div>
        <div class="zec-soc-caption" data-zec="{_e(key)}.caption">{_e(subtitle)}</div>
      </div>
    '''


def _storage_quick_metrics(key: str, payload: Dict[str, Any]) -> str:
    meter_visible = bool(payload.get("power_meter_visible"))
    direction = str(payload.get("power_meter_direction") or "neutral")
    try:
        fill = max(0.0, min(100.0, float(payload.get("power_meter_percent") or 0.0)))
    except Exception:
        fill = 0.0
    meter_label = "Ladeleistung" if direction == "charge" else "Entladeleistung" if direction == "discharge" else "Leistung"
    return f"""
      <div class="zec-storage-quickmetrics">
        <div class="zec-power-meter is-{_e(direction)}" data-zec-row="{_e(key)}.power_meter"{' ' if meter_visible else ' hidden'} style="--power-fill:{fill:.2f}%">
          <div class="zec-power-meter-head"><span data-zec="{_e(key)}.power_meter_label">{meter_label}</span><strong data-zec="{_e(key)}.power_meter_text">{_e(payload.get('power_meter_text'))}</strong></div>
          <div class="zec-power-meter-track"><i></i></div>
        </div>
      </div>
    """


def _storage_remaining_row(key: str, payload: Dict[str, Any]) -> str:
    """Render both independently known headrooms without hiding either line."""
    pair = payload.get("remaining_pair") or {}
    rows = []
    for direction, label in (("charge", "Noch ladbar"), ("discharge", "Noch entladbar")):
        value = (pair.get(direction) or {}).get("text") or "—"
        rows.append(
            f'<div class="zec-detail-row zec-remaining-row" data-zec-row="{_e(key)}.remaining.{direction}">'
            f'<span>{label}</span><strong data-zec="{_e(key)}.remaining_{direction}">{_e(value)}</strong></div>'
        )
    return '<div class="zec-remaining-pair" role="group" aria-label="Restkapazitäten">' + "".join(rows) + '</div>'


def _care_compact(zendure: Dict[str, Any]) -> str:
    care = dict(zendure.get("care") or {})
    visible = bool(care.get("visible"))
    tone = str(care.get("tone") or "unknown")
    if tone not in {"ok", "warn", "bad", "unknown"}:
        tone = "unknown"
    return (
        f'<div class="zec-care-compact is-{tone}" data-zec-care="status" '
        f'role="group" aria-label="Battery-Care-Status"{ "" if visible else " hidden" }>'
        f'<strong data-zec="zendure.care.title"><span aria-hidden="true">{("⚠ " if tone in ("warn", "bad") else "🛡 ")}</span>{"Battery Care · " if care.get("title") == "Schutz aktiv" else ""}{_e(care.get("title"))}</strong>'
        f'<span data-zec="zendure.care.detail">{_e(care.get("detail"))}</span>'
        f'<span class="zec-care-full-soc" data-zec-care-full-soc '
        f'{"" if care.get("full_soc_line") else "hidden"}>{_e(care.get("full_soc_line"))}</span>'
        f'</div>'
    )


def _unit_rows(units: Iterable[Dict[str, Any]]) -> str:
    rows = []
    for idx, unit in enumerate(units, start=1):
        key = f"zendure.units.{idx-1}"
        rows.append(
            f'''<div class="zec-unit-row" data-unit-index="{idx-1}">
              <span class="zec-unit-name" data-zec="{key}.name">{_e(unit.get('name') or f'Unit {idx}')}</span>
              <span data-zec="{key}.detail">{_e(unit.get('detail') or '—')}</span>
            </div>'''
        )
    return "".join(rows)


def _nav(
    analysis_available: bool,
    analysis_port: int,
    *,
    active: str = "status",
    preview_mode: bool = False,
    system_kind: str = "unknown",
) -> str:
    if preview_mode:
        return f'<a class="is-active" href="/">{_icon("home")}<span>Status-Vorschau</span></a>'

    def link(key: str, href: str, icon: str, label: str, *, extra: str = "") -> str:
        active_class = " is-active" if active == key else ""
        return f'<a class="{active_class.strip()}" href="{href}">{_icon(icon)}<span>{label}</span>{extra}</a>'

    status_dot = (
        f'<i id="globalStatusNavDot" class="zec-nav-live-dot {_e(system_kind or "unknown")}" '
        f'aria-label="Aktueller Systemstatus: {_e(system_kind or "unknown")}"></i>'
    )
    links = [
        link("status", "/", "home", "Status", extra=status_dot),
        link("graph", "/graph", "graph", "Graph"),
        link("settings", "/settings", "settings", "Settings"),
    ]
    if analysis_available:
        links.append(
            f'<a class="analysis-service-link" href="#" data-replay-port="{int(analysis_port)}">'
            f'{_icon("analysis")}<span>Analyse-Service</span><i class="zec-nav-live-dot ok"></i></a>'
        )
    links.append(link("manual", "/manual.pdf", "manual", "Handbuch"))
    return "".join(links)


def render_global_topbar(
    *,
    active: str,
    analysis_available: bool,
    analysis_port: int,
    system: Dict[str, Any] | None = None,
    server_time: str = "",
    preview_mode: bool = False,
) -> str:
    system = dict(system or {})
    kind = str(system.get("kind") or "unknown")
    label = str(system.get("label") or "Status wird geladen")
    warnings = list(system.get("warnings") or [])
    warnings_html = "".join(f"<li>{_e(w)}</li>" for w in warnings) or "<li>Keine aktiven Warnungen oder Fehler.</li>"
    expert = "" if preview_mode else (
        '<details id="expertMenuDetails" class="zec-expert-menu-wrap">'
        '<summary id="expertMenuButton" class="zec-expert-button" aria-label="Expertenmenü öffnen">Experte <span aria-hidden="true">▾</span></summary>'
        '<div id="expertMenu" class="zec-expert-menu"><a href="/mqtt-diagnostics">MQTT Diagnose</a>'
        '<a href="/measurements">Messdaten-CSV</a><a href="/status_old">Alte Statusseite</a>'
        '</div></details>'
    )
    return f'''<header class="zec-topbar">
    <a class="zec-brand" href="/" aria-label="Zur Statusseite"><span class="zec-wordmark">ZENDURE</span><span class="zec-product">Energy Controller</span><span class="zec-brand-divider" aria-hidden="true"></span></a>
    <nav class="zec-main-nav" aria-label="Hauptnavigation">{_nav(analysis_available, analysis_port, active=active, preview_mode=preview_mode, system_kind=kind)}</nav>
    <div class="zec-topbar-right">
      <div class="zec-system-menu-wrap">
        <button id="systemStatusButton" class="zec-system-pill {_e(kind)}" type="button" aria-expanded="false">
          <span class="zec-status-dot"></span><span data-zec="system.label">{_e(label)}</span>
        </button>
        <div id="systemStatusMenu" class="zec-system-menu" hidden>
          <div class="zec-system-menu-title">Systemstatus</div>
          <ul id="systemWarningList">{warnings_html}</ul>
          <a href="/settings#kommunikation">Geräte und Kommunikation · Befehlsweg prüfen</a>
          <div class="zec-system-menu-stand">Stand: <span data-zec="server_time">{_e(server_time)}</span></div>
        </div>
      </div>
      <span class="zec-version-pill">{_e(APP_VERSION_LABEL)}</span>
      <span class="zec-clock">{_icon('clock')}<b id="localClock">{_e(server_time)}</b></span>
      {expert}
    </div>
  </header>'''


def _care_max_soc_help(cfg: Dict[str, Any]) -> str:
    """Optional B01 hint in the existing Zendure information dialog only."""
    try:
        max_soc = float(cfg.get('MAX_SOC_PERCENT', 100))
    except (ValueError, TypeError, OverflowError):
        return ''
    if not 0 <= max_soc < 100:
        return ''
    return (' Bei eingestelltem Max-SoC unter 100 % begrenzt ZEC die reguläre '
            'Volladung. Zendure kann abhängig von Gerät, Firmware und Einstellungen '
            'eine eigene SoC-Kalibrierladung bis 100 % durchführen; dabei ist '
            'auch Netzbezug möglich. ZEC startet dafür keine eigene Kalibrierladung.')


def render_status_page_v2(
    cfg: Dict[str, Any],
    payload: Dict[str, Any],
    *,
    analysis_available: bool,
    analysis_port: int,
) -> str:
    payload = dict(payload or {})
    for key in ("system", "grid", "mode", "zendure", "primary", "source"):
        payload.setdefault(key, {})
    payload.setdefault("logging", {})
    payload.setdefault("resources", {})
    payload.setdefault("diag", {})
    payload.setdefault("events", {"items": [], "open_count": 0})
    dark = bool(cfg.get("UI_DARK_MODE", False))
    theme = "dark" if dark else "light"
    expert_mode = str(cfg.get("UI_MODE") or "standard").strip().lower() == "expert"
    topology = dict(payload.get("topology") or {})
    primary_present = bool(topology.get("primary_storage_present", payload.get("primary", {}).get("present", True)))
    preview = dict(payload.get("preview") or {})
    preview_mode = bool(preview.get("active"))
    units = list(payload.get("zendure", {}).get("units") or [])[:2]
    if not units:
        units = [{"name": "Zendure", "soc": payload.get("zendure", {}).get("soc"), "detail": "—"}]

    if len(units) == 1:
        unit = units[0]
        zendure_body = f'''
          <div class="zec-storage-layout zec-storage-layout-single">
            <div class="zec-storage-visual">
              {_ring('zendure', 'Zendure', unit.get('soc'), unit.get('caption') or 'SOC aktuell', unit.get('tone','unknown'))}
              {_storage_quick_metrics('zendure', payload['zendure'])}
            </div>
            <div class="zec-storage-details">
              <div class="zec-detail-row zec-actual-row"><span>Istleistung</span><strong data-zec="zendure.actual">{_e(payload['zendure'].get('actual'))}</strong></div>
              <div class="zec-detail-row"><span>Zustand</span><strong data-zec="zendure.state">{_e(unit.get('state_text') or '—')}</strong></div>
              <div class="zec-detail-row" data-zec-row="zendure.soc_limit"><span data-zec="zendure.soc_limit_label">{_e(payload['zendure'].get('soc_limit_label'))}</span><strong data-zec="zendure.soc_limit_text">{_e(payload['zendure'].get('soc_limit_text'))}</strong></div>
              {_storage_remaining_row('zendure', payload['zendure'])}
              {_care_compact(payload['zendure'])}
            </div>
          </div>
        '''
    else:
        zendure_body = f'''
          <div class="zec-dual-rings">
            {_ring('zendure_unit_1', units[0].get('name') or 'Unit 1', units[0].get('soc'), units[0].get('state_text') or '—', units[0].get('tone','unknown'))}
            {_ring('zendure_unit_2', units[1].get('name') or 'Unit 2', units[1].get('soc'), units[1].get('state_text') or '—', units[1].get('tone','unknown'))}
          </div>
          <div class="zec-system-summary">
            <span>System-SOC</span><strong data-zec="zendure.system_soc_text">{_e(payload['zendure'].get('system_soc_text'))}</strong>
            <span>Ist gesamt</span><strong data-zec="zendure.actual">{_e(payload['zendure'].get('actual'))}</strong>
          </div>
          <div class="zec-dual-system-metrics" role="group" aria-label="Zendure-Systemleistung und Restkapazitäten">
            {_storage_quick_metrics('zendure', payload['zendure'])}
            {_storage_remaining_row('zendure', payload['zendure'])}
          </div>
          <div class="zec-unit-list">{_unit_rows(units)}</div>
          {_care_compact(payload['zendure'])}
        '''

    primary_card = ""
    if primary_present:
        primary_name = payload['primary'].get('name') or 'Primärspeicher'
        primary_info_text = (
            "Diese Karte zeigt den konfigurierten Primärspeicher. ZEC steuert ihn nicht direkt. "
            "SOC-Grenzen, Restenergie und Leistungsbalken verwenden nur belastbare aktuelle Geräte-/Quellenwerte "
            "und konfigurierte technische Fallbacks; sie besitzen keine Reglerwirkung."
        )
        primary_info_attrs = ""
        if expert_mode:
            primary_info_text += (
                f"\n\nHarmonisierung: {payload['primary'].get('line') or '—'}"
                f"\nHarvest-Rechnung: {payload['primary'].get('harvest_calculation') or '—'}"
                f"\nNutzbarer SOC (normalisiert): {payload['primary'].get('usable_soc_text') or '—'}"
                f"\nQuellenstatus: {payload['primary'].get('source_health') or '—'}"
            )
            primary_info_attrs = 'data-storage-expert="primary"'
        primary_expert_block = ""
        primary_card_class = "zec-card zec-primary-card"
        if expert_mode:
            primary_card_class += " has-expert-details"
            primary_expert_block = f'''
        <section class="zec-storage-expert-details" data-zec-expert-details="primary" aria-label="Strategie und Diagnose Primärspeicher">
          <div><span>Harmonisierung</span><strong data-zec="primary.line">{_e(payload['primary'].get('line') or '—')}</strong></div>
          <div><span>Harvest / Strategie</span><strong data-zec="primary.harvest_calculation">{_e(payload['primary'].get('harvest_calculation') or '—')}</strong></div>
          <div><span>Nutzbarer SOC · Diagnose</span><strong data-zec="primary.usable_soc_text">{_e(payload['primary'].get('usable_soc_text') or '—')}</strong></div>
          <div><span>Quellenstatus</span><strong data-zec="primary.source_health">{_e(payload['primary'].get('source_health') or '—')}</strong></div>
        </section>
            '''
        primary_card = f'''
      <article class="{primary_card_class}" data-card="primary">
        <header class="zec-card-header"><div class="zec-card-title">{_icon('primary')}<h2 data-zec="primary.name">{_e(primary_name)}</h2></div>{_info_button(str(primary_name), primary_info_text, extra_attrs=primary_info_attrs)}</header>
        <div class="zec-storage-layout zec-storage-layout-single">
          <div class="zec-storage-visual">
            {_ring('primary', str(primary_name), payload['primary'].get('soc') if payload['primary'].get('soc_valid', True) else None, 'SOC aktuell')}
            {_storage_quick_metrics('primary', payload['primary'])}
          </div>
          <div class="zec-storage-details">
            <div class="zec-detail-row zec-actual-row"><span>Istleistung</span><strong data-zec="primary.actual">{_e(payload['primary'].get('actual'))}</strong></div>
            <div class="zec-detail-row"><span>Zustand</span><strong data-zec="primary.status">{_e(payload['primary'].get('status'))}</strong></div>
            <div class="zec-detail-row" data-zec-row="primary.soc_limit"><span data-zec="primary.soc_limit_label">{_e(payload['primary'].get('soc_limit_label'))}</span><strong data-zec="primary.soc_limit_text">{_e(payload['primary'].get('soc_limit_text'))}</strong></div>
            {_storage_remaining_row('primary', payload['primary'])}
          </div>
        </div>
        {primary_expert_block}
        <footer class="zec-card-footer"><span class="zec-status-dot { _e(payload['primary'].get('tone','ok')) }"></span><span><b data-zec="primary.source">{_e(payload['primary'].get('source'))}</b> · <span data-zec="primary.freshness_text">{_e(payload['primary'].get('freshness_text'))}</span></span></footer>
      </article>
        '''

    preview_banner = ""
    if preview_mode:
        current = str(preview.get("scenario") or "")
        scenario_links = []
        for item in list(preview.get("scenarios") or []):
            if not isinstance(item, dict):
                continue
            key = str(item.get("key") or "")
            label = str(item.get("label") or key)
            active = " is-active" if key == current else ""
            scenario_links.append(f'<a class="zec-preview-scenario{active}" href="/?scenario={_e(key)}">{_e(label)}</a>')
        preview_banner = f'''
  <div class="zec-preview-banner" role="status">
    <div><strong>UI-VORSCHAU</strong><span>Simulierte Speicher- und Statusdaten · keine Steuerwirkung</span></div>
    <nav aria-label="Vorschau-Szenario">{"".join(scenario_links)}</nav>
  </div>
        '''

    warnings = list(payload.get("system", {}).get("warnings") or [])
    warnings_html = "".join(f"<li>{_e(w)}</li>" for w in warnings) or "<li>Keine aktiven Warnungen oder Fehler.</li>"
    bootstrap = json.dumps(payload, ensure_ascii=False).replace("</", "<" + "\\/")
    body_class = "zec-status-v2 is-preview" if preview_mode else "zec-status-v2"

    return f'''<!doctype html>
<html lang="de" data-theme="{theme}">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <title>Zendure Energy Controller – Status</title>
  <link rel="icon" href="/favicon.svg" type="image/svg+xml">
  <link rel="apple-touch-icon" sizes="180x180" href="/apple-touch-icon.png">
  <link rel="stylesheet" href="/static/status_v2.css?v={_e(APP_VERSION_LABEL)}">
</head>
<body class="{body_class}">
  {render_global_topbar(active='status', analysis_available=analysis_available, analysis_port=analysis_port, system=payload.get('system'), server_time=str(payload.get('server_time') or ''), preview_mode=preview_mode)}
  {preview_banner}

  <div id="criticalBanner" class="zec-critical-banner" {'hidden' if payload['system'].get('kind') != 'bad' else ''}>
    <strong>Schutzmodus aktiv.</strong> <span data-zec="system.critical_text">{_e(payload['system'].get('critical_text') or 'Regelung ist eingeschränkt.')}</span>
  </div>

  <div id="evccCareAlert" class="zec-care-alert" role="alert" aria-atomic="true" {'hidden' if not payload['system'].get('evcc_care_alert') else ''}>{_e(payload['system'].get('evcc_care_alert') or '')}</div>
  <main class="zec-page-shell">
    <section class="zec-main-grid{' is-no-primary' if not primary_present else ''}" aria-label="Aktueller Systemstatus" data-primary-storage-present="{'true' if primary_present else 'false'}">
      <article class="zec-card zec-grid-card" data-card="grid">
        <header class="zec-card-header"><div class="zec-card-title">{_icon('meter')}<h2>Netzleistung</h2></div>{_info_button('Netzleistung','Diese Karte zeigt den aktuellen ungefilterten Netzleistungswert am Netzanschlusspunkt. Negative Werte bedeuten Einspeisung/Export, positive Werte Netzbezug. Der Minigraph zeigt die zeitlich eingeordneten historischen Netzleistungsmessungen, getrennt vom sekündlichen Livewert. Zeitraum 5, 15 oder 60 Minuten; Verlaufsanzeige alle 3 Sekunden aktualisiert. Fehlen ältere Messpunkte, wird der verfügbare Zeitraum angezeigt.')}</header>
        <div class="zec-card-center">
          <div class="zec-grid-value" data-zec="grid.value">{_e(payload['grid'].get('value'))}</div>
          <div class="zec-grid-state" data-zec="grid.status">{_e(payload['grid'].get('status'))}</div>
        </div>
        <div class="zec-mini-chart-controls" role="group" aria-label="Zeitraum des Netzleistungsverlaufs">
          <span>Verlauf</span><div class="zec-mini-range-buttons">
            <button type="button" data-grid-mini-range="5" aria-pressed="false">5 Min.</button>
            <button type="button" data-grid-mini-range="15" aria-pressed="true">15 Min.</button>
            <button type="button" data-grid-mini-range="60" aria-pressed="false">60 Min.</button>
          </div>
        </div>
        <div class="zec-mini-chart-wrap"><canvas id="gridMiniChart" aria-label="Zeitlich korrekter Netzleistungsverlauf mit Messlücken"></canvas><div id="gridMiniTooltip" class="zec-chart-tooltip" hidden></div></div>
        <div class="zec-mini-chart-caption" id="gridMiniCaption" aria-live="polite">Minigraph-Update 3 s · Livewert 1 s</div>
        <footer class="zec-card-footer"><span class="zec-status-dot { _e(payload['grid'].get('source_tone','unknown')) }"></span><span>Quelle: <b data-zec="grid.source">{_e(payload['grid'].get('source'))}</b> · <span data-zec="grid.freshness_text">{_e(payload['grid'].get('freshness_text'))}</span></span></footer>
      </article>

      <article class="zec-card zec-mode-card" data-card="mode">
        <header class="zec-card-header"><div class="zec-card-title">{_icon('mode')}<h2>Betriebsmodus</h2></div>{_info_button('Betriebsmodus','Diese Karte zeigt die aktuelle Entscheidung des zentralen ZEC-Reglers. Der Zielwert beschreibt Laden, Entladen oder Neutralbetrieb. Nacht- und Fixed-Modi zeigen zusätzlich Prognose, Ziel-SOC und Folgemodus.')}</header>
        <div class="zec-mode-main">
          <div class="zec-mode-name" data-zec="mode.mode">{_e(payload['mode'].get('mode'))}</div>
          <div class="zec-mode-public" data-zec="mode.text">{_e(payload['mode'].get('text'))}</div>
        </div>
        <div class="zec-mode-details">
          <div class="zec-mode-row"><span data-zec="mode.target_label">{_e(payload['mode'].get('target_label') or 'Ziel')}</span><strong data-zec="mode.target">{_e(payload['mode'].get('target'))}</strong></div>
          <div class="zec-mode-row" data-mode-detail="requested" {'hidden' if not payload['mode'].get('requested_target') else ''}><span>Angefordert</span><strong data-zec="mode.requested_target">{_e(payload['mode'].get('requested_target'))}</strong></div>
          <div class="zec-mode-row" data-mode-detail="limit" {'hidden' if not payload['mode'].get('limit_text') else ''}><span>Begrenzung</span><strong data-zec="mode.limit_text">{_e(payload['mode'].get('limit_text'))}</strong></div>
          <div class="zec-mode-row"><span>Grund</span><strong data-zec="mode.reason">{_e(payload['mode'].get('reason'))}</strong></div>
          <div class="zec-mode-projection" data-zec="mode.projection">{_e(payload['mode'].get('projection'))}</div>
          <div class="zec-mode-row zec-last-change"><span>Letzte Änderung</span><strong data-zec="mode.last_change">{_e(payload['mode'].get('last_change'))}</strong></div>
        </div>
        <footer class="zec-card-footer"><span class="zec-status-dot { _e(payload['mode'].get('tone','ok')) }"></span><span data-zec="mode.status_text">{_e(payload['mode'].get('status_text'))}</span></footer>
      </article>

      <article class="zec-card zec-zendure-card" data-card="zendure">
        <header class="zec-card-header"><div class="zec-card-title">{_icon('battery')}<h2>{'Zendure-System' if len(units)>1 else 'Zendure / Batterie'}</h2></div><div class="zec-card-actions"><button type="button" class="zec-warning-chip" data-zec-warning="zendure" data-info-title="{_e(payload['zendure'].get('command_warning_title') or 'Zendure-Warnung')}" data-info-text="{_e(payload['zendure'].get('command_warning'))}" aria-haspopup="dialog" aria-controls="zecInfoPopover" aria-label="Aktive Zendure-Warnung anzeigen" {'hidden' if not payload['zendure'].get('command_warning') else ''}><span class="zec-warning-dot" aria-hidden="true"></span><span data-zec-warning-label="zendure">{_e(payload['zendure'].get('command_warning_title') or 'Warnung')}</span></button>{_info_button('Zendure / Batterie','Diese Karte zeigt SOC und tatsächliche Leistung des Zendure-Speichers. Bei zwei Headunits werden beide Units separat dargestellt; beide folgen weiterhin dem gemeinsamen systemischen Operating Mode. Battery Care: Der saisonale Reserveschutz wird nur bei gültiger Konfiguration, frischem SOC und automatischer Regelung aktiv. Eine angeforderte PV-, Netzpflege- oder Notladung ist keine gemessene Wirkung. STOP/HOLD setzt die Care-Regelung aus.'+_care_max_soc_help(cfg),extra_attrs='data-zec-care-help="zendure"')}</div></header>
        {zendure_body}
        <footer class="zec-card-footer"><span class="zec-status-dot { _e(payload['zendure'].get('tone','ok')) }"></span><span>Telemetrie: <b data-zec="zendure.source">{_e(payload['zendure'].get('source'))}</b></span></footer>
      </article>

      {primary_card}

      <article class="zec-card zec-source-card" data-card="source">
        <header class="zec-card-header"><div class="zec-card-title">{_icon('radio')}<h2>Netzleistungsquelle</h2></div>{_info_button('Netzleistungsquelle','Diese Karte zeigt die aktive Netzleistungsquelle, deren Aktualität und ob mehrere erkannte SMA-Geräte korrekt auf das konfigurierte Zielgerät gefiltert werden. Alte verworfene Einzelmesswerte ändern den aktuellen Quellenstatus nicht.')}</header>
        <div class="zec-source-name" data-zec="source.name">{_e(payload['source'].get('name'))}</div>
        <div class="zec-source-device" data-zec="source.device_line">{_e(payload['source'].get('device_line'))}</div>
        <dl class="zec-key-values">
          <div><dt>Letztes Paket</dt><dd data-zec="source.age_text">{_e(payload['source'].get('age_text'))}</dd></div>
          <div><dt>Pakete</dt><dd data-zec="source.packets_text">{_e(payload['source'].get('packets_text'))}</dd></div>
        </dl>
        <div class="zec-rejected-event" data-zec="source.rejected_text" {'hidden' if not payload['source'].get('rejected_text') else ''}>{_e(payload['source'].get('rejected_text'))}</div>
        <div class="zec-rejected-count" data-zec="source.rejected_count_text" {'hidden' if not payload['source'].get('rejected_count_text') else ''}>{_e(payload['source'].get('rejected_count_text'))}</div>
        <footer class="zec-card-footer"><span class="zec-status-dot { _e(payload['source'].get('tone','ok')) }"></span><span data-zec="source.auto_text">{_e(payload['source'].get('auto_text'))}</span></footer>
      </article>
    </section>

    <section class="zec-wide-card zec-soc-day-card">
      <header class="zec-wide-header">
        <div><div class="zec-card-title">{_icon('graph')}<h2>Speicher-SOC Tagesgraph</h2></div></div>
        <div class="zec-day-nav"><button id="socCareGraphDetails" type="button" aria-pressed="false" aria-label="Battery-Care-Expertenlinien und Ereignismarker einblenden">Care-Details</button><button id="dayPrev" type="button">‹ Zurück</button><button id="dayToday" type="button">Heute</button><button id="dayNext" type="button">Vor ›</button><span class="zec-day-picker-wrap"><button id="socDayPickerButton" class="zec-day-picker-button" type="button" aria-label="Datum direkt auswählen"><strong id="socDayLabel"></strong></button><input id="socDayPicker" class="zec-day-picker-input" type="date" aria-label="Datum des Speicher-SOC-Tagesgraphen auswählen"></span></div>
      </header>
      <div class="zec-day-chart-wrap"><canvas id="storageSocChart" aria-label="Speicher-SOC im Tagesverlauf"></canvas><div id="storageSocTooltip" class="zec-chart-tooltip" role="tooltip" hidden></div><div id="storageSocLoading" class="zec-soc-loading" role="status" aria-live="polite" hidden><span class="zec-soc-spinner" aria-hidden="true"></span><span id="storageSocLoadingText">SOC-Tageskurve wird geladen…</span></div></div>
      <div id="storageSocMobileDetails" class="zec-chart-mobile-details" hidden aria-live="polite"></div>
      <div id="storageSocLegend" class="zec-chart-legend"></div>
      <div id="storageSocStatus" class="zec-chart-status">SOC-Daten werden geladen…</div>
    </section>

    <section class="zec-lower-grid">
      <article class="zec-lower-card" data-lower="logging">
        <header class="zec-card-header"><div class="zec-card-title">{_icon('database')}<h2>Messdaten / Logging</h2></div>{_info_button('Messdaten / Logging','Zeigt CSV-Protokoll, SQLite-Graphspeicher, Speicherziel, Queue, Fallback sowie belegten und freien Speicher. Dateisystemdaten werden ausschließlich gecacht im Web-Backend erfasst; der Regelzyklus bleibt unberührt.')}</header>
        <div class="zec-health-rows">
          <div><span>CSV-Protokoll</span><strong data-zec="logging.status">{_e(payload['logging'].get('status'))}</strong></div>
          <div><span>SQLite-Graphspeicher</span><strong data-zec="logging.db">{_e(payload['logging'].get('db'))}</strong></div>
          <div><span>Speicherziel</span><strong data-zec="logging.target">{_e(payload['logging'].get('target'))}</strong></div>
          <div><span>DB-Datei</span><strong data-zec="logging.db_name">{_e(payload['logging'].get('db_name'))}</strong></div>
          <div><span>DB-Größe</span><strong data-zec="logging.db_size_text">—</strong></div>
          <div><span>Queue</span><strong data-zec="logging.queue_text">—</strong></div>
          <div><span>Letzter DB-Schreibvorgang</span><strong data-zec="logging.last_write">{_e(payload['logging'].get('last_write'))}</strong></div>
          <div><span>Fallback</span><strong data-zec="logging.fallback_text">—</strong></div>
          <div><span>Belegter Speicher</span><strong data-zec="logging.used_text">—</strong></div>
        </div>
        <div class="zec-meter"><div class="zec-meter-fill" data-meter="logging.disk"></div></div>
        <footer class="zec-card-footer"><span class="zec-status-dot {_e(payload['logging'].get('tone','ok'))}"></span><span data-zec="logging.footer">Messdatenspeicherung wird bewertet</span></footer>
      </article>

      <article class="zec-lower-card" data-lower="resources">
        <header class="zec-card-header"><div class="zec-card-title">{_icon('resources')}<h2>Systemressourcen</h2></div>{_info_button('Systemressourcen','CPU zeigt die Gesamtauslastung aller Kerne. RAM wird Linux-korrekt über MemAvailable bewertet. Systemlast (1/5/15 Min.) ist auf dem Vierkern-Pi bei etwa 4,0 vollständig ausgelastet. Historische Throttling-Bits sind Hinweise, aktuelle Bits sind Störungen.')}</header>
        <div class="zec-resource-block"><div class="zec-resource-label"><span>CPU-Auslastung</span><strong data-zec="resources.cpu_text">—</strong></div><div class="zec-meter"><div class="zec-meter-fill" data-meter="resources.cpu"></div></div></div>
        <div class="zec-resource-block"><div class="zec-resource-label"><span>RAM-Auslastung</span><strong data-zec="resources.ram_text">—</strong></div><div class="zec-meter"><div class="zec-meter-fill" data-meter="resources.ram"></div></div></div>
        <div class="zec-resource-block"><div class="zec-resource-label"><span>CPU-Temperatur</span><strong data-zec="resources.temp_text">—</strong></div><div class="zec-meter"><div class="zec-meter-fill" data-meter="resources.temp"></div></div></div>
        <div class="zec-health-rows compact">
          <div><span>Systemlast (1/5/15 Min.)</span><strong data-zec="resources.load_text">—</strong></div>
          <div><span>Swap-Nutzung</span><strong data-zec="resources.swap_text">—</strong></div>
          <div><span>Swap-Aktivität</span><strong data-zec="resources.swap_activity_text">wird ermittelt …</strong></div>
          <div><span>Systemlaufzeit</span><strong data-zec="resources.uptime_text">—</strong></div>
          <div><span>Throttling / Unterspannung</span><strong data-zec="resources.throttle_text">—</strong></div>
        </div>
        <footer class="zec-card-footer"><span class="zec-status-dot {_e(payload['resources'].get('tone','unknown'))}"></span><span data-zec="resources.status">{_e(payload['resources'].get('status'))}</span></footer>
      </article>

      <article class="zec-lower-card" data-lower="diagnostics">
        <header class="zec-card-header"><div class="zec-card-title">{_icon('diagnostics')}<h2>Controller &amp; Schnittstellen</h2></div>{_info_button('Controller & Schnittstellen','Zeigt den zuletzt abgeschlossenen aktiven Gesamtdurchlauf und dessen wesentliche Abschnitte. Mittelwert, P95 und Maximum der jüngsten begrenzt gespeicherten Durchläufe stehen im Info-Pop-over. Der Zendure-Kommandoabgleich sendet AC-Modus sowie Lade-/Entladelimits nach Kommunikationsunsicherheit erneut.')}</header>
        <div class="zec-health-chain"><span data-chain="rule" class="{_e((payload['diag'].get('diagnostic_summary') or {}).get('chain',{}).get('rule','unknown'))}">● Regelung</span><span data-chain="mqtt" class="{_e((payload['diag'].get('diagnostic_summary') or {}).get('chain',{}).get('mqtt','unknown'))}">● MQTT-Telemetrie</span><span data-chain="api" class="{_e((payload['diag'].get('diagnostic_summary') or {}).get('chain',{}).get('api','unknown'))}">● HTTP-API</span><span data-chain="effect" class="{_e((payload['diag'].get('diagnostic_summary') or {}).get('chain',{}).get('effect','unknown'))}">● Wirkung</span></div>
        <div class="zec-health-rows">
          <div><span>Regelzyklus</span><strong data-zec="diag.rule">{_e(payload['diag'].get('rule'))}</strong></div>
          <div><span>MQTT-Broker</span><strong data-zec="diag.broker">{_e(payload['diag'].get('broker'))}</strong></div>
          <div><span>Zendure-MQTT</span><strong data-zec="diag.mqtt">{_e(payload['diag'].get('mqtt'))}</strong></div>
          <div><span>Hersteller-SOC-Status</span><strong data-zec="diag.manufacturer_soc_status">{_e((payload['diag'].get('manufacturer_soc_status') or {}).get('label', 'Unbekannt · Keine Beobachtung'))}</strong></div>
          <div><span>Lokale HTTP-API</span><strong data-zec="diag.api">{_e(payload['diag'].get('api'))}</strong></div>
          <div><span>HTTP-Hintergrundworker</span><strong data-zec="diag.api_worker_text">{_e(payload['diag'].get('api_worker_text'))}</strong></div>
          <div><span>Kommandowirkung</span><strong data-zec="diag.effect">{_e(payload['diag'].get('effect'))}</strong></div>
          <div><span>Flash-Schutz</span><strong data-zec="diag.flash_protection">{_e(payload['diag'].get('flash_protection'))}</strong></div>
          <div><span>Offgrid-Last</span><strong data-zec="diag.offgrid_text">{_e(payload['diag'].get('offgrid_text'))}</strong></div>
        </div>
        <div class="zec-timing-title">Durchlaufzeiten – letzter Durchlauf</div>
        <div class="zec-timing-total"><span>Aktiver Gesamtdurchlauf <small>ohne Wartezeit / Sleep</small></span><strong data-zec="diag.loop_text">{_e(payload['diag'].get('loop_text'))}</strong></div>
        <div id="diagTimingTree" class="zec-timing-tree"></div>
        <div class="zec-cycle-meta" data-zec="diag.cycle_meta">{_e(payload['diag'].get('cycle_meta_text') or '—')}</div>
        <div id="diagTimingDistribution" class="zec-timing-distribution" role="img" aria-label="Zeitverteilung des letzten aktiven Controller-Durchlaufs"></div>
        <div class="zec-health-rows compact zec-async-timing">
          <div><span>Zendure HTTP-API, asynchron</span><strong data-zec="diag.api_request_text">{_e(payload['diag'].get('api_request_text') or '—')}</strong></div>
          <div><span>HTTP-Snapshotübernahme, synchron</span><strong data-zec="diag.api_apply_text">{_e(payload['diag'].get('api_apply_text') or '—')}</strong></div>
          <div><span>SQLite-Schreiben, asynchron</span><strong data-zec="diag.sqlite_text">—</strong></div>
          <div><span>Langsamster erfasster Teilabschnitt</span><strong data-zec="diag.slowest_text">{_e(payload['diag'].get('slowest_step') or '—')} · {_e(payload['diag'].get('slowest_ms') if payload['diag'].get('slowest_ms') is not None else '—')} ms</strong></div>
        </div>
        <div class="zec-health-rows compact">
          <div><span>Analyse / Replay</span><strong data-zec="diag.analysis">{_e(payload['diag'].get('analysis'))}</strong></div>
          <div><span>Controller-Laufzeit</span><strong data-zec="diag.uptime_text">—</strong></div>
          <div class="zec-full-row"><span>Letzter veranlasster Zendure-Kommandoabgleich</span><strong data-zec="diag.resync_text">{_e(payload['diag'].get('resync_text'))}</strong></div>
          <div class="zec-full-row"><span>Controllerbewertung des Abgleichs</span><strong data-zec="diag.effect_confirmation_text">{_e(payload['diag'].get('effect_confirmation_text'))}</strong></div>
          <div class="zec-full-row"><span>Letzte lokale Operation</span><strong data-zec="diag.command_truth_dispatch_text">{_e(payload['diag'].get('command_truth_dispatch_text') or 'Nicht nachgewiesen')}</strong></div>
          <div class="zec-full-row"><span>Gebundene historische Beobachtung</span><strong data-zec="diag.command_truth_observation_text">{_e(payload['diag'].get('command_truth_observation_text') or 'Nicht nachgewiesen')}</strong></div>
          <div class="zec-full-row"><span>Letzter unterdrückter Abgleichversuch</span><strong data-zec="diag.resync_suppressed_text">{_e(payload['diag'].get('resync_suppressed_text'))}</strong></div>
        </div>
        <footer class="zec-card-footer"><span class="zec-status-dot {_e((payload['diag'].get('diagnostic_summary') or {}).get('tone','unknown'))}"></span><span data-zec="diag.footer">{_e((payload['diag'].get('diagnostic_summary') or {}).get('text','Diagnose nicht vollständig belegt'))}</span></footer>
      </article>

      <article class="zec-lower-card zec-events-card" data-lower="events">
        <header class="zec-card-header"><div class="zec-card-title">{_icon('events')}<h2>Betriebsereignisse</h2></div>{_info_button('Betriebsereignisse','Persistentes Betriebsjournal relevanter Zustandswechsel. Es zeigt keine Rohlogs und keinen Regelzyklus-Spam. Offene Ereignisse stehen zuerst, danach Heute und Gestern. Das Journal beeinflusst keine Regelentscheidung und keinen Kommandoabgleich.')}</header>
        <div class="zec-events-scroll" id="operationalEvents"><div class="zec-empty">Ereignisse werden geladen…</div></div>
        <footer class="zec-card-footer"><span class="zec-status-dot unknown"></span><span data-zec="events.footer">Ereignisstatus wird bewertet</span></footer>
      </article>
    </section>
  </main>

  <div id="zecInfoPopover" class="zec-info-popover" hidden><div class="zec-info-popover-head"><strong id="zecInfoTitle"></strong><button id="zecInfoClose" class="zec-info-popover-close" type="button" aria-label="Information schließen">×</button></div><div id="zecInfoText" class="zec-info-popover-body"></div></div>
  <script>window.ZEC_BOOTSTRAP={bootstrap};</script>
  <script src="/static/status_v2.js?v={_e(APP_VERSION_LABEL)}"></script>
</body>
</html>'''
