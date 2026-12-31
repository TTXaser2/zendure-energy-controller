(() => {
  'use strict';
  const bootstrap = window.ZEC_BOOTSTRAP || {};
  const $ = (s, root=document) => root.querySelector(s);
  const $$ = (s, root=document) => Array.from(root.querySelectorAll(s));
  const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  const previewScenario = bootstrap.preview?.active ? String(bootstrap.preview?.scenario || '') : '';
  let infoPopoverController = null;
  function apiUrl(path) {
    if (!previewScenario) return path;
    const sep = path.includes('?') ? '&' : '?';
    return `${path}${sep}scenario=${encodeURIComponent(previewScenario)}`;
  }

  function text(path, value) {
    $$(`[data-zec="${path}"]`).forEach(el => {
      el.textContent = value === null || value === undefined || value === '' ? '—' : String(value);
    });
  }
  function setHidden(path, hidden) {
    $$(`[data-zec="${path}"]`).forEach(el => { el.hidden = !!hidden; });
  }
  function number(value) {
    // Number(null), Number('') and Number(false) are zero, not valid telemetry.
    if (value === null || value === undefined || value === '' || typeof value === 'boolean') return null;
    const n = Number(value);
    return Number.isFinite(n) ? n : null;
  }
  function validSoc(value) {
    const n=number(value);
    return n!==null && n>=0 && n<=100 ? n : null;
  }
  function uiDirection(value) {
    const n=number(value);
    if(n===null)return 'neutral';
    const watts=Math.round(n);
    return watts>30?'charge':watts< -30?'discharge':'neutral';
  }
  function nearNeutralText(value) {
    const n=number(value);
    if(n===null)return 'nicht verfügbar';
    const watts=Math.round(n);
    return watts===0?'neutral':Math.abs(watts)<=30?'nahe neutral':watts>0?'lädt':'entlädt';
  }
  function fmtPower(value) {
    const n = number(value);
    if (n === null) return '—';
    const sign = n > 0 ? '+' : n < 0 ? '−' : '';
    const a = Math.abs(n);
    if (a >= 1_000_000_000) return `${sign}${(a / 1_000_000_000).toLocaleString('de-DE',{maximumFractionDigits:2})} GW`;
    if (a >= 1_000_000) return `${sign}${(a / 1_000_000).toLocaleString('de-DE',{maximumFractionDigits:2})} MW`;
    if (a >= 1000) return `${sign}${(a / 1000).toLocaleString('de-DE',{minimumFractionDigits:a < 10000 ? 2 : 1,maximumFractionDigits:a < 10000 ? 2 : 1})} kW`;
    return `${sign}${Math.round(a).toLocaleString('de-DE')} W`;
  }
  function gridDirection(power){
    const n=number(power);
    return n===null?'unknown':n>50?'import':n< -50?'export':'neutral';
  }
  function setGridAppearance(power){
    const el=$('.zec-grid-value');if(!el)return;
    const state=gridDirection(power);
    el.classList.toggle('is-import',state==='import');
    // The former >500-W red mode was a conflicting structural-only rule.
    el.classList.remove('is-import-high');
    el.classList.toggle('is-neutral',state==='neutral');
    el.classList.toggle('is-unknown',state==='unknown');
  }
  function gridDirectionText(power){
    switch(gridDirection(power)){
      case 'import':return 'Bezug aus Netz';
      case 'export':return 'Einspeisung / Export';
      case 'neutral':return 'ausgeglichen';
      default:return 'Messwert nicht aktuell';
    }
  }
  function fmtSoc(value) {
    const n = number(value);
    return n === null ? '—' : `${Math.round(n)} %`;
  }
  function fmtBytes(value) {
    const n=number(value); if(n===null)return '—';
    if(n>=1024**3)return `${(n/1024**3).toLocaleString('de-DE',{maximumFractionDigits:1})} GB`;
    if(n>=1024**2)return `${(n/1024**2).toLocaleString('de-DE',{maximumFractionDigits:0})} MB`;
    if(n>=1024)return `${(n/1024).toLocaleString('de-DE',{maximumFractionDigits:0})} kB`;
    return `${Math.round(n)} B`;
  }
  function fmtDuration(value) {
    const s=number(value); if(s===null)return '—';
    if(s<60)return `${Math.round(s)} s`;
    if(s<3600)return `${Math.floor(s/60)} min ${Math.round(s%60)} s`;
    if(s<86400)return `${Math.floor(s/3600)} h ${Math.floor((s%3600)/60)} min`;
    return `${Math.floor(s/86400)} d ${Math.floor((s%86400)/3600)} h`;
  }
  function fmtMs(value){const n=number(value);return n===null?'—':`${n<100?n.toLocaleString('de-DE',{minimumFractionDigits:1,maximumFractionDigits:1}):Math.round(n).toLocaleString('de-DE')} ms`;}
  function meter(path,value,tone='ok') { const el=$(`[data-meter="${path}"]`); if(!el)return; const n=number(value); el.style.width=`${Math.max(0,Math.min(100,n??0))}%`; el.className=`zec-meter-fill ${tone||'ok'}`; }
  function eventTime(epoch){const d=new Date(Number(epoch)*1000);return d.toLocaleTimeString('de-DE',{hour:'2-digit',minute:'2-digit'});}
  function renderEvents(events){
    const root=$('#operationalEvents'); if(!root)return; const items=Array.isArray(events?.items)?events.items:[];
    const now=new Date(), today=now.toDateString(), yesterday=new Date(now.getFullYear(),now.getMonth(),now.getDate()-1).toDateString();
    const groups={open:[],today:[],yesterday:[]};
    items.forEach(e=>{if(e.status==='open')groups.open.push(e);else{const d=new Date(Number(e.started_at)*1000).toDateString();if(d===today)groups.today.push(e);else if(d===yesterday)groups.yesterday.push(e);}});
    const section=(title,list)=>!list.length?'':`<section class="zec-event-group"><h3>${escapeHtml(title)} <span>· ${list.length} Ereignisgruppe${list.length===1?'':'n'}</span></h3>${list.map(e=>`<article class="zec-event ${escapeHtml(e.severity||'info')}"><div class="zec-event-dot"></div><div><div class="zec-event-head"><time>${e.status==='open'?'seit ':''}${eventTime(e.started_at)}</time><strong>${escapeHtml(e.title)}</strong></div><p>${escapeHtml(e.detail||'')}</p>${Number(e.occurrence_count)>1?`<small>${Number(e.occurrence_count)} Vorkommnisse zusammengefasst</small>`:''}</div></article>`).join('')}</section>`;
    root.innerHTML=section('Offene Ereignisse',groups.open)+section('Heute',groups.today)+section('Gestern',groups.yesterday)||'<div class="zec-empty">Keine Betriebsereignisse für heute und gestern.</div>';
    const restrictions=Array.isArray(events?.technical_restrictions)?events.technical_restrictions.filter(Boolean):[];
    const errors=groups.open.filter(e=>e.severity==='error');
    const warnings=groups.open.filter(e=>e.severity==='warning');
    const footer=$('[data-lower="events"] .zec-card-footer');
    if(footer)setDot(footer,errors.length?'bad':((warnings.length||restrictions.length)?'warn':(groups.open.length?'info':'ok')));
    if(errors.length){
      text('events.footer',`${errors.length} offene Störung${errors.length===1?'':'en'} · ${errors[0].title||'Details oben'}`);
    }else if(warnings.length){
      text('events.footer',`${warnings.length} offene Warnung${warnings.length===1?'':'en'} · ${warnings[0].title||'Details oben'}`);
    }else if(groups.open.length){
      text('events.footer',`${groups.open.length} offene Hinweise`);
    }else if(restrictions.length){
      text('events.footer',`Keine offene Störung · ${restrictions.length} technische Einschränkung${restrictions.length===1?'':'en'}`);
    }else{
      text('events.footer','Keine aktuell offene Betriebsstörung');
    }
  }
  function fmtReason(value) {
    const raw = String(value ?? '').trim();
    if (!raw) return '';
    const labels = {
      AUTO_GRID_EXPORT:'Netzexport wird gespeichert',
      AUTO_GRID_IMPORT:'Netzbezug wird ausgeglichen',
      DEADBAND:'Netzleistung innerhalb Totband',
      REST_SURPLUS_HARVEST:'Restüberschuss wird gespeichert',
      CROSS_CHARGE_REDUCED:'Cross-Charge-Schutz reduziert Leistung',
      CROSS_CHARGE_BLOCKED:'Cross-Charge-Schutz neutralisiert Leistung',
      NIGHT_DISCHARGE:'Nachtfenster aktiv',
      FIXED_CHARGE:'Feste Ladung aktiv',
      FIXED_DISCHARGE:'Feste Entladung aktiv',
      MAX_SOC_LIMIT:'Maximaler SOC erreicht',
      MIN_SOC_LIMIT:'Minimaler SOC erreicht',
      SAFE_STATE:'Schutzmodus aktiv',
      MQTT_DISCONNECTED:'MQTT-Verbindung getrennt',
      MQTT_LOCAL_TRANSPORT_UNAVAILABLE:'Lokaler MQTT-Sendepfad nicht verfügbar',
      ZENDURE_MQTT_STALE:'Zendure-Telemetrie veraltet',
      GRID_STALE:'Netzmessung veraltet',
      SOC_STALE:'SOC veraltet',
      STEP_LIMIT:'Leistungsänderung schrittweise begrenzt',
      SMOOTHING:'Sollwert geglättet',
      MANUAL_STOP:'Manueller Stopp aktiv'
    };
    return labels[raw.toUpperCase()] || raw;
  }
  function setDot(footer, tone) {
    const dot = $('.zec-status-dot', footer);
    if (dot) dot.className = `zec-status-dot ${tone || 'unknown'}`;
  }
  function setRing(key, soc, tone='ok') {
    const ring = $(`[data-ring="${key}"]`);
    if (!ring) return;
    const n = validSoc(soc);
    ring.style.setProperty('--soc', n === null ? 0 : n);
    ring.classList.toggle('is-unknown', n === null || tone === 'unknown');
    ring.classList.toggle('is-warn', tone === 'warn');
    ring.classList.toggle('is-bad', tone === 'bad');
    const value = $('.zec-soc-ring-inner strong', ring);
    if (value) value.textContent = fmtSoc(n);
  }

  function updateSystemMenu(system) {
    if (!system) return;
    const button = $('#systemStatusButton');
    if (button) {
      button.className = `zec-system-pill ${system.kind || 'ok'}`;
      text('system.label', system.label || 'Systemstatus');
    }
    const navDot = $('#globalStatusNavDot');
    if (navDot) {
      const kind = system.kind || 'unknown';
      navDot.className = `zec-nav-live-dot ${kind}`;
      navDot.setAttribute('aria-label', `Aktueller Systemstatus: ${kind}`);
    }
    const list = $('#systemWarningList');
    if (list) {
      const warnings = Array.isArray(system.warnings) ? system.warnings : [];
      list.innerHTML = (warnings.length ? warnings : ['Keine aktiven Warnungen oder Fehler.'])
        .map(item => `<li>${escapeHtml(item)}</li>`).join('');
    }
    const care = $('#evccCareAlert');
    if (care) {
      const message = String(system.evcc_care_alert || '');
      care.hidden = !message;
      if (care.textContent !== message) care.textContent = message;
    }
    const banner = $('#criticalBanner');
    if (banner) banner.hidden = system.kind !== 'bad';
    text('system.critical_text', system.critical_text || 'Regelung ist eingeschränkt.');
  }
  function escapeHtml(v) {
    const d = document.createElement('div'); d.textContent = String(v ?? ''); return d.innerHTML;
  }

  function remainingText(soc, limit, capacity, direction) {
    const measured=validSoc(soc), bound=validSoc(limit);
    if(measured===null || bound===null)return '—';
    const points=Math.max(0,direction==='charge'?bound-measured:measured-bound);
    const cap=number(capacity);
    const kwh=cap!==null && cap>0 ? (points*cap/100).toLocaleString('de-DE',{minimumFractionDigits:2,maximumFractionDigits:2})+' kWh' : '—';
    return `${Math.round(points).toLocaleString('de-DE')} % · ${kwh}`;
  }
  function renderRemainingPair(key, soc, meta) {
    if(!meta)return;
    text(`${key}.remaining_charge`,remainingText(soc,meta.soc_max_percent,meta.capacity_kwh,'charge'));
    text(`${key}.remaining_discharge`,remainingText(soc,meta.soc_min_percent,meta.capacity_kwh,'discharge'));
  }
  function renderPowerMeter(key, power, maxCharge, maxDischarge) {
    const el=$(`[data-zec-row="${key}.power_meter"]`);
    if(!el)return;
    const chargeMax=number(maxCharge),dischargeMax=number(maxDischarge),actual=number(power);
    const direction=uiDirection(actual);
    const availableMax=direction==='charge'?chargeMax:direction==='discharge'?dischargeMax:(chargeMax>0?chargeMax:dischargeMax);
    const canShow=availableMax!==null && availableMax>0;
    // Even a stale or neutral power reading leaves the scale's track visible.
    el.hidden=!canShow;
    el.classList.toggle('is-charge',direction==='charge' && actual!==null);
    el.classList.toggle('is-discharge',direction==='discharge' && actual!==null);
    el.classList.toggle('is-neutral',direction==='neutral' || actual===null);
    const percent=canShow && actual!==null && direction!=='neutral'?100*Math.abs(actual)/availableMax:0;
    el.style.setProperty('--power-fill',`${Math.min(100,Math.max(0,percent))}%`);
    text(`${key}.power_meter_label`,direction==='charge'?'Ladeleistung':direction==='discharge'?'Entladeleistung':'Leistung');
    text(`${key}.power_meter_text`,actual===null?'—':canShow?`${fmtPower(Math.abs(actual))} / ${fmtPower(availableMax)}`:'—');
  }
  function updateStorageMetrics(key,data){
    // Structural snapshots provide capacities and boundaries; live samples
    // independently supply SoC and power without extra hardware polling.
    const pair=data?.remaining_pair||{};
    text(`${key}.remaining_charge`,pair.charge?.text||'—');
    text(`${key}.remaining_discharge`,pair.discharge?.text||'—');
    const limitRow=$(`[data-zec-row="${key}.soc_limit"]`);
    if(limitRow)limitRow.hidden=false;
    renderPowerMeter(key,data?.actual_raw,data?.power_meter_max_charge_w ?? data?.max_charge_w,
                     data?.power_meter_max_discharge_w ?? data?.max_discharge_w);
    // Older status payloads have only a direction-specific max: retain its
    // recorded meter scale until fresh independent telemetry is received.
    const el=$(`[data-zec-row="${key}.power_meter"]`);
    if(el && !data?.power_meter_visible && !data?.max_charge_w && !data?.max_discharge_w)el.hidden=true;
  }

  function applyStatus(p) {
    if (!p) return;
    updateSystemMenu(p.system);
    text('server_time', p.server_time);

    // Structural refresh must never overwrite the latest independent 1-s
    // power/health display (including valid -> stale transitions).
    if(!lastLiveStatus){
      text('grid.value',p.grid?.value);
      text('grid.status',p.grid?.status);
      text('grid.source',p.grid?.source);
      text('grid.freshness_text',p.grid?.freshness_text);
      setGridAppearance(p.grid?.valid===false?null:p.grid?.value_raw);
      const gf=$('[data-card="grid"] .zec-card-footer');if(gf)setDot(gf,p.grid?.source_tone||'unknown');
    }

    text('mode.mode', p.mode?.mode);
    text('mode.text', p.mode?.text);
    text('mode.target_label', p.mode?.target_label || 'Ziel');
    text('mode.target', p.mode?.target);
    text('mode.requested_target', p.mode?.requested_target);
    text('mode.limit_text', p.mode?.limit_text);
    const requestedRow = $('[data-mode-detail="requested"]');
    if (requestedRow) requestedRow.hidden = !p.mode?.requested_target;
    const limitRow = $('[data-mode-detail="limit"]');
    if (limitRow) limitRow.hidden = !p.mode?.limit_text;
    text('mode.reason', p.mode?.reason);
    text('mode.projection', p.mode?.projection || '');
    text('mode.last_change', p.mode?.last_change);
    text('mode.status_text', p.mode?.status_text);
    const mf = $('[data-card="mode"] .zec-card-footer'); if (mf) setDot(mf, p.mode?.tone);

    text('zendure.actual', p.zendure?.actual);
    text('zendure.state', p.zendure?.units?.[0]?.state_text);
    // K05a: the two independent remaining-energy lines are rendered together.
    text('zendure.soc_limit_label', p.zendure?.soc_limit_label);
    text('zendure.soc_limit_text', p.zendure?.soc_limit_text);
    text('zendure.max_soc_text', p.zendure?.max_soc_text);
    updateStorageMetrics('zendure', p.zendure||{});
    const careBox=$('[data-zec-care="status"]');
    if(careBox){
      const care=p.zendure?.care||{};
      careBox.hidden=!care.visible;
      careBox.classList.remove('is-ok','is-warn','is-bad','is-unknown');
      careBox.classList.add(['ok','warn','bad'].includes(care.tone)?`is-${care.tone}`:'is-unknown');
      text('zendure.care.title',`${care.tone==='warn'||care.tone==='bad'?'⚠ ':'🛡 '}${care.title==='Schutz aktiv'?'Battery Care · ':''}${care.title||''}`);
      text('zendure.care.detail',care.detail||'');
      // B01: the age is historical evidence, not an SOC/control claim.
      const lastFull=$('[data-zec-care-full-soc]');
      if(lastFull){ lastFull.hidden=!care.full_soc_line; lastFull.textContent=care.full_soc_line||''; }
    }
    text('zendure.system_soc_text', p.zendure?.system_soc_text);
    text('zendure.source', p.zendure?.source);
    const units = Array.isArray(p.zendure?.units) ? p.zendure.units : [];
    if (units.length <= 1) setRing('zendure', units[0]?.soc ?? p.zendure?.soc, units[0]?.tone || p.zendure?.tone);
    else {
      setRing('zendure_unit_1', units[0]?.soc, units[0]?.tone);
      setRing('zendure_unit_2', units[1]?.soc, units[1]?.tone);
      text('zendure_unit_1.caption', units[0]?.state_text);
      text('zendure_unit_2.caption', units[1]?.state_text);
      units.slice(0,2).forEach((unit, index) => {
        text(`zendure.units.${index}.name`, unit.name || `Unit ${index + 1}`);
        text(`zendure.units.${index}.detail`, unit.detail);
      });
    }
    const zwChip = $('[data-zec-warning="zendure"]');
    const zwText = String(p.zendure?.command_warning || '');
    const zwTitle = String(p.zendure?.command_warning_title || 'Zendure-Warnung');
    if (zwChip) {
      zwChip.hidden = !zwText;
      zwChip.dataset.infoTitle = zwTitle;
      zwChip.dataset.infoText = zwText;
      zwChip.setAttribute('aria-label', `${zwTitle}: Details anzeigen`);
      const shortLabel = zwTitle.replace(/\s+begrenzt$/i,'').trim() || 'Warnung';
      const labelNode = $('[data-zec-warning-label="zendure"]', zwChip); if (labelNode) labelNode.textContent = shortLabel;
      if (infoPopoverController?.isCurrent(zwChip)) { if (zwText) infoPopoverController.refresh(zwChip); else infoPopoverController.close(); }
    }
    const zf = $('[data-card="zendure"] .zec-card-footer'); if (zf) setDot(zf, p.zendure?.tone);

    setRing('primary',p.primary?.soc_valid===false?null:p.primary?.soc,p.primary?.tone);
    text('primary.name', p.primary?.name || 'Primärspeicher');
    text('primary.actual', p.primary?.actual);
    text('primary.status', p.primary?.status);
    text('primary.line', p.primary?.line);
    text('primary.harvest_calculation', p.primary?.harvest_calculation);
    text('primary.source', p.primary?.source);
    text('primary.source_health', p.primary?.source_health);
    text('primary.freshness_text', p.primary?.freshness_text);
    text('primary.discharge_floor_text', p.primary?.discharge_floor_text);
    text('primary.usable_soc_text', p.primary?.usable_soc_text);
    // K05a is shared between primary and Zendure without direction switching.
    text('primary.soc_limit_label', p.primary?.soc_limit_label);
    text('primary.soc_limit_text', p.primary?.soc_limit_text);
    updateStorageMetrics('primary', p.primary||{});
    const primaryExpert=$('[data-storage-expert="primary"]');
    if(primaryExpert){
      primaryExpert.dataset.infoText=[
        'Diese Karte zeigt den konfigurierten Primärspeicher. ZEC steuert ihn nicht direkt. SOC-Grenzen, Restenergie und Leistungsbalken verwenden nur belastbare aktuelle Geräte-/Quellenwerte und konfigurierte technische Fallbacks; sie besitzen keine Reglerwirkung.',
        `Harmonisierung: ${p.primary?.line||'—'}`,
        `Harvest-Rechnung: ${p.primary?.harvest_calculation||'—'}`,
        `Saisonpolicy effektiv: ${p.primary?.season_effective||'legacy_parallel'}`,
        `Saison angefordert: ${p.primary?.season_requested||'—'}`,
        `Tagesprofil: ${p.primary?.day_profile||'default'}, Share primär: ${p.primary?.primary_share??'—'}, Confirm: ${p.primary?.profile_confirm_s??'—'} s`,
        `S3-Wirksamkeit (Rechenzweig): ${p.primary?.s3_applicability||'NOT_APPLICABLE'}, Grund: ${p.primary?.s3_override_reason||'—'}`,
        `Finaler Sollwert (kein physischer Wirkungsnachweis): ${p.primary?.final_command_target_w??'—'} W`,
        `Nutzbarer SOC (normalisiert): ${p.primary?.usable_soc_text||'—'}`,
        `Quellenstatus: ${p.primary?.source_health||'—'}`
      ].join('\n\n');
    }
    const pf = $('[data-card="primary"] .zec-card-footer'); if (pf) setDot(pf, p.primary?.tone);

    text('source.name', p.source?.name);
    text('source.device_line', p.source?.device_line);
    text('source.age_text', p.source?.age_text);
    text('source.packets_text', p.source?.packets_text);
    text('source.auto_text', p.source?.auto_text);
    text('source.rejected_text', p.source?.rejected_text);
    text('source.rejected_count_text', p.source?.rejected_count_text);
    setHidden('source.rejected_text', !p.source?.rejected_text);
    setHidden('source.rejected_count_text', !p.source?.rejected_count_text);
    const sf = $('[data-card="source"] .zec-card-footer'); if (sf) setDot(sf, p.source?.tone);

    ['status','target','db','last_write'].forEach(k => text(`logging.${k}`, p.logging?.[k]));
    text('logging.db_size_text',fmtBytes(p.logging?.db_size_bytes));
    text('logging.queue_text',`${Number(p.logging?.queue_depth||0).toLocaleString('de-DE')} Datensätze`);
    text('logging.fallback_text',p.logging?.fallback_active?`Aktiv · ${p.logging?.fallback_reason||'Ersatzziel'}`:(p.logging?.fallback_count?`Inaktiv · ${p.logging.fallback_count} seit Start`:'Inaktiv'));
    text('logging.used_text',`${fmtBytes(p.logging?.used_bytes)} von ${fmtBytes(p.logging?.total_bytes)}`);
    text('logging.footer',p.logging?.tone==='bad'?'Messdatenspeicherung gestört':(p.logging?.tone==='warn'?'Fallback-Speicher aktiv':'Messdatenspeicherung unauffällig'));
    meter('logging.disk',p.logging?.disk_used_percent,p.logging?.tone); const lf=$('[data-lower="logging"] .zec-card-footer');if(lf)setDot(lf,p.logging?.tone);
    const loggingInfo=$('[data-lower="logging"] .zec-info-button');
    if(loggingInfo){const used=number(p.logging?.used_bytes),free=number(p.logging?.free_bytes),total=number(p.logging?.total_bytes),pct=number(p.logging?.disk_used_percent);loggingInfo.dataset.infoText=[
      'Zeigt CSV-Protokoll, SQLite-Graphspeicher, Speicherziel, Queue und Fallback. Dateisystemdaten werden gecacht im Web-Backend erfasst; der Regelzyklus bleibt unberührt.',
      `Gesamtkapazität: ${fmtBytes(total)}.`,
      `Belegt: ${fmtBytes(used)}${pct===null?'':` · ${pct.toLocaleString('de-DE',{maximumFractionDigits:1})} %`}.`,
      `Frei: ${fmtBytes(free)}.`
    ].join('\n');}

    text('resources.cpu_text',p.resources?.cpu_percent==null?'wird ermittelt …':`${p.resources.cpu_percent.toLocaleString('de-DE',{maximumFractionDigits:1})} %`);
    text('resources.ram_text',`${number(p.resources?.ram_used_percent)?.toLocaleString('de-DE',{maximumFractionDigits:1})??'—'} % · ${fmtBytes(p.resources?.ram_available_bytes)} frei`);
    text('resources.temp_text',p.resources?.temperature_c==null?'—':`${p.resources.temperature_c.toLocaleString('de-DE',{maximumFractionDigits:1})} °C`);
    text('resources.load_text',(p.resources?.load||[]).map(v=>number(v)?.toLocaleString('de-DE',{minimumFractionDigits:2,maximumFractionDigits:2})??'—').join(' / '));
    text('resources.swap_text',p.resources?.swap_total_bytes?`${fmtBytes(p.resources?.swap_used_bytes)} von ${fmtBytes(p.resources?.swap_total_bytes)}`:'Deaktiviert');
    const swapIn=number(p.resources?.swap_in_bytes_per_s),swapOut=number(p.resources?.swap_out_bytes_per_s);
    text('resources.swap_activity_text',swapIn===null||swapOut===null?'wird ermittelt …':`${fmtBytes(swapIn)}/s hinein · ${fmtBytes(swapOut)}/s hinaus`);
    text('resources.uptime_text',fmtDuration(p.resources?.system_uptime_s));
    const th=p.resources?.throttling||{};
    const throttleFresh=p.resources?.throttling_fresh===true;
    const throttleStale=p.resources?.throttling_stale===true;
    const throttleNotes=[];
    if(throttleFresh && th.current?.length)throttleNotes.push(`Aktuell: ${th.current.join(', ')}`);
    else if(throttleStale && th.current?.length)throttleNotes.push(`Zuletzt gemeldet: ${th.current.join(', ')}`);
    if(th.historic?.length)throttleNotes.push(`Seit Systemstart: ${th.historic.join(', ')}`);
    if(!throttleFresh)throttleNotes.push(throttleStale?'Status nicht aktuell':'Status nicht verfügbar');
    text('resources.throttle_text',throttleNotes.join(' · ') || 'Nein');
    meter('resources.cpu',p.resources?.cpu_percent,p.resources?.tone);meter('resources.ram',p.resources?.ram_used_percent,p.resources?.tone);meter('resources.temp',number(p.resources?.temperature_c)==null?0:Math.max(0,Math.min(100,(p.resources.temperature_c-30)/55*100)),p.resources?.tone);
    text('resources.status',p.resources?.status);const rf=$('[data-lower="resources"] .zec-card-footer');if(rf)setDot(rf,p.resources?.tone);

    ['rule','broker','mqtt','api','api_worker_text','api_request_text','api_apply_text','effect','loop_text','analysis'].forEach(k=>text(`diag.${k}`,p.diag?.[k]));
    const manufacturer=p.diag?.manufacturer_soc_status||{};
    text('diag.manufacturer_soc_status',manufacturer.label||'Unbekannt · Keine Beobachtung');
    text('diag.cycle_meta',p.diag?.cycle_meta_text);
    text('diag.sqlite_text',fmtMs(p.diag?.sqlite_ms));
    text('diag.slowest_text',`${p.diag?.slowest_step||'—'} · ${fmtMs(p.diag?.slowest_ms)}`);text('diag.uptime_text',fmtDuration(p.diag?.controller_uptime_s));
    text('diag.resync_text',p.diag?.resync_text||'Keiner seit Controllerstart');
    text('diag.effect_confirmation_text',p.diag?.effect_confirmation_text||'Noch nicht bestätigt');
    text('diag.command_truth_dispatch_text',p.diag?.command_truth_dispatch_text||'Nicht nachgewiesen');
    text('diag.command_truth_observation_text',p.diag?.command_truth_observation_text||'Nicht nachgewiesen');
    text('diag.resync_suppressed_text',p.diag?.resync_suppressed_text||'Keiner seit Controllerstart');
    const phases=Array.isArray(p.diag?.timing_phases)?p.diag.timing_phases:[];
    const phaseClass=key=>`zec-phase-${String(key||'other').replace(/[^a-z0-9_-]/gi,'-')}`;
    const timingRoot=$('#diagTimingTree');
    if(timingRoot){timingRoot.innerHTML=phases.map(row=>`<div class="zec-timing-row ${phaseClass(row.key)}${row.executed===false?' is-not-executed':''}"><span class="zec-timing-label"><i class="zec-timing-key" aria-hidden="true"></i>${escapeHtml(row.label||'Abschnitt')}</span><strong>${row.executed===false?'nicht ausgeführt':escapeHtml(fmtMs(row.ms))}</strong></div>`).join('')||'<div class="zec-empty">Noch keine Teilzeiten erfasst.</div>';}
    const distribution=$('#diagTimingDistribution');
    if(distribution){
      const executedPhases=phases.filter(row=>row.executed!==false&&number(row.ms)!==null&&number(row.ms)>0);
      const total=executedPhases.reduce((sum,row)=>sum+(number(row.ms)||0),0);
      distribution.innerHTML=total>0?executedPhases.map(row=>{const ms=number(row.ms)||0;const pct=100*ms/total;const title=`${row.label||'Abschnitt'}: ${fmtMs(ms)} · ${pct.toLocaleString('de-DE',{minimumFractionDigits:1,maximumFractionDigits:1})} % des aktiven Durchlaufs`;return `<span class="zec-timing-segment ${phaseClass(row.key)}" style="flex-grow:${Math.max(0,ms)}" title="${escapeHtml(title)}" aria-label="${escapeHtml(title)}"></span>`;}).join(''):'';
      distribution.classList.toggle('is-slow',!!p.diag?.cycle_slow_warning);
      distribution.setAttribute('aria-label',p.diag?.cycle_slow_warning?'Zeitverteilung; Slow-Cycle-Warnschwelle überschritten':'Zeitverteilung des letzten aktiven Controller-Durchlaufs');
    }
    const diagInfo=$('[data-lower="diagnostics"] .zec-info-button');
    if(diagInfo){
      const labels={cycle_total_without_sleep_ms:'Aktiver Gesamtdurchlauf',control_decision_ms:'Regelentscheidung',mqtt_command_path_ms:'MQTT-Kommandopfad',measurement_logging_ms:'Logging im Hauptthread',other_cycle_work_ms:'Sonstige Verarbeitung'};
      const stats=[];
      if(p.diag?.timing_stats) Object.entries(labels).forEach(([key,label])=>{const st=p.diag.timing_stats[key];if(st)stats.push({label,value:`Mittel ${fmtMs(st.mean_ms)} · P95 ${fmtMs(st.p95_ms)} · Max ${fmtMs(st.max_ms)} · ${st.samples} Werte`});});
      const lastAttempt=number(p.diag?.api_last_attempt_age_s)===null?'—':`${p.diag?.api_latest_attempt_ok===true?'erfolgreich':(p.diag?.api_latest_attempt_ok===false?'fehlgeschlagen':'offen')} vor ${number(p.diag?.api_last_attempt_age_s).toLocaleString('de-DE',{maximumFractionDigits:1})} s`;
      const lastSuccess=number(p.diag?.api_last_success_age_s)===null?'noch keiner':`vor ${number(p.diag?.api_last_success_age_s).toLocaleString('de-DE',{maximumFractionDigits:1})} s`;
      const ageText=value=>number(value)===null?'Alter unbekannt':`Alter ${number(value).toLocaleString('de-DE',{maximumFractionDigits:3})} s`;
      const selectedText=obs=>`${obs?.source==='UNKNOWN'||!obs?.source?'Quelle unbekannt':obs.source} · ${obs?.current?'aktuell':'nicht aktuell'} · ${ageText(obs?.age_s)}`;
      const recovery=p.diag?.mqtt_recovery||{};
      const recoveryCount=value=>number(value)===null?'unbekannt':(value===2?'mindestens 2':String(value));
      const readback=p.diag?.readback_evidence||{};
      const readbackText=obs=>!obs?'keine Beobachtung':`${obs.value??'ungültig'} · ${obs.retained?'Retained, kein Live-Nachweis':(obs.fresh_observation?'aktuell':(obs.valid?'nicht aktuell':'ungültig'))} · ${ageText(obs.age_s)}${obs.identity_bound?'':' · Identität unbelegt'}`;
      const sections=[
        {title:'Aktueller Regelzyklus',rows:[
          {label:'Aktiver Durchlauf',value:fmtMs(p.diag?.loop_ms)},
          {label:'Zyklus',value:p.diag?.cycle_meta_text||'—'},
          {label:'Slow-Cycle-Warnung',value:`${fmtMs(p.diag?.slow_cycle_warn_ms)} · Diagnosegrenze, keine Deadline`}
        ]},
        ...(stats.length?[{title:'Statistik · jüngste Durchläufe',rows:stats}]:[]),
        {title:'Lokale Zendure-API',rows:[
          {label:'Nutzung',value:p.diag?.api_mode||'—'},
          {label:'Worker',value:p.diag?.api_worker_state||'—'},
          {label:'Letzter Versuch',value:lastAttempt},
          {label:'Letzter Erfolg',value:lastSuccess},
          {label:'Snapshot',value:`${p.diag?.api_snapshot_valid?'gültig':'ungültig'} · ${p.diag?.api_snapshot_stale?'veraltet':'frisch'}`},
          {label:'HTTP-Request',value:`${fmtMs(p.diag?.api_last_request_duration_ms)} · asynchron`},
          {label:'Snapshotübernahme',value:`${fmtMs(p.diag?.api_snapshot_apply_ms)} · synchron`},
          {label:'Fehler / Backoff',value:`${Number(p.diag?.api_consecutive_errors||0)} · ${Number(p.diag?.api_backoff_remaining_s||0).toLocaleString('de-DE',{maximumFractionDigits:1})} s · ${p.diag?.api_error_code||'NONE'}`},
          {label:'Geräteidentität',value:p.diag?.api_identity_status||'UNKNOWN'}
        ]},
        {title:'Selektierte Telemetrie',rows:[
          {label:'SOC',value:selectedText(p.diag?.selected_telemetry?.soc)},
          {label:'AC-Leistung',value:selectedText(p.diag?.selected_telemetry?.ac)},
          {label:'Brokertransport',value:p.diag?.broker||'—'},
          {label:'MQTT-Gerätegruppen',value:p.diag?.mqtt||'—'},
          {label:'Betriebsjournal',value:recovery.incident_text||'Kein Incidentnachweis im Journal'},
          {label:'Commandtransport',value:`${p.diag?.command_transport?.available===true?'verfügbar':'nicht bestätigt verfügbar'} · ${p.diag?.command_transport?.fresh===true?'aktuell':'nicht bestätigt aktuell'} · ${p.diag?.command_transport?.valid===true?'gültig':'Gültigkeit nicht bestätigt'} · ${ageText(p.diag?.command_transport?.age_s)}`},
          {label:'Physische Wirkung',value:p.diag?.effect||'nicht bewertbar'}
        ]},
        {title:'Stabile MQTT-Recovery',rows:[
          {label:'Evidenzstufe',value:recovery.label||'Stabilität nicht belegt'},
          {label:'Beobachtungsalter kritischer Gruppen',value:ageText(recovery.critical_age_s)},
          {label:'Kontinuierlicher Live-Empfang',value:number(recovery.continuous_s)===null?'—':`${number(recovery.continuous_s).toLocaleString('de-DE',{maximumFractionDigits:1})} s`},
          {label:'Erforderliche Dauer / Aktualitätsgrenze',value:number(recovery.required_s)===null?'—':`${recovery.required_s} s`},
          {label:'Unabhängige SOC-Beobachtungen',value:recoveryCount(recovery.distinct_group_observations_min2?.soc)},
          {label:'Unabhängige AC-Gruppenbeobachtungen',value:recoveryCount(recovery.distinct_group_observations_min2?.headunit_power)},
          {label:'Diagnosegrund',value:recovery.reason_text||'Kein belastbarer Nachweis'}
        ],notes:['Incident-Auflösung nach 6 s ist noch kein stabiler Recovery-Nachweis. Der Nachweis benötigt kontinuierlich aktuelle kritische MQTT-Gruppen und mindestens zwei unabhängige Live-Beobachtungen je Gruppe. Kein Nachweis für Command-Freigabe oder physische Gerätewirkung.']},
        {title:'Hersteller-SOC-Status (Beobachtung)',rows:[
          {label:'Normierter Zustand',value:manufacturer.status||'UNKNOWN'},
          {label:'Rohwert',value:manufacturer.raw??(manufacturer.raw_redacted?'redigiert':'—')},
          {label:'Quelle / Gültigkeit',value:`${manufacturer.source||'unbekannt'} · ${manufacturer.validity||'MISSING'}`},
          {label:'Aktualität',value:`${manufacturer.fresh===true?'aktuell':'nicht bestätigt aktuell'} · ${ageText(manufacturer.age_s)}`},
          {label:'Beobachtet am',value:number(manufacturer.observed_at_epoch_s)===null?'—':new Date(manufacturer.observed_at_epoch_s*1000).toLocaleString('de-DE')},
          {label:'Mapping',value:manufacturer.mapping_provenance||'NO_VERIFIED_DEVICE_FIRMWARE_MAPPING'},
          {label:'Rohwertprovenienz',value:manufacturer.payload_evidence||'unbekannt'},
          {label:'Historie',value:manufacturer.history_status||'UNKNOWN_HISTORY'}
        ],notes:['Nur Beobachtung; kein bestätigter Hersteller-Kalibrierzustand oder Nachweis einer AC-Ladung. Keine Änderung der Regelung. Das Journal enthält beobachtete Einzelereignisse, keine lückenlose Historie.']},
        {title:'Geräte-Readback (Diagnose)',rows:[
          {label:'Kern-Readback-Qualität',value:readback.quality||'UNKNOWN'},
          {label:'Aktualitätsgrenze',value:number(readback.max_age_s)===null?'—':`${readback.max_age_s} s`},
          {label:'Konflikte',value:readback.conflicts?.length?readback.conflicts.join(', '):'keine beobachtet'},
          ...Object.entries(readback.properties||{}).map(([key,record])=>({label:key,value:`MQTT: ${readbackText(record.sources?.MQTT)} | HTTP: ${readbackText(record.sources?.HTTP)} | Auswahl: ${record.selected?.source||'UNKNOWN'} · ${{CURRENT:'aktuell',CONFLICT:'widersprüchlich',NOT_CURRENT_OR_UNBOUND:'nicht aktuell / unbelegt'}[record.selected?.qualification]||'unbelegt'} · ${ageText(record.selected?.age_s)}`}))
        ],notes:['Rohbeobachtungen und qualifizierte Auswahl werden getrennt gezeigt. Die Anzeige allein ist keine Command-Freigabe und kein Nachweis physischer Wirkung.']},
        {title:'Produktive Instanz',rows:[
          {label:'Owner',value:p.diag?.instance_owner_active?'aktiv · exklusiv':'nicht bestätigt'},
          {label:'Prozess',value:p.diag?.instance_owner_pid?`PID ${p.diag.instance_owner_pid}`:'—'},
          {label:'Build',value:p.diag?.instance_owner_build_id||'—'}
        ]},
        {title:'Einordnung',notes:[
          'Der farbige Balken zeigt ausschließlich synchrone Teilphasen des letzten aktiven Durchlaufs. SQLite und HTTP-Requests der lokalen API laufen asynchron und sind nicht enthalten.',
          'Beim Zendure-Kommandoabgleich sendet ZEC den aktuell gültigen AC-Modus sowie Lade- und Entladelimits erneut. Der Versand wird getrennt von der anschließend physisch bestätigten Wirkung ausgewiesen. Ein unterdrückter Versuch bedeutet ausdrücklich, dass nichts erneut gesendet wurde.'
        ]}
      ];
      diagInfo.dataset.infoStructured=JSON.stringify({sections});
      diagInfo.dataset.infoText='';
      // Open diagnostic details must use the same snapshot as the compact
      // status row. Refresh in place without resetting the reader's scroll.
      if(infoPopoverController?.isCurrent(diagInfo))infoPopoverController.refresh(diagInfo,{preserveScroll:true});
    }
    const summary=p.diag?.diagnostic_summary||{};
    const chain=summary.chain||{};
    ['rule','mqtt','api','effect'].forEach(k=>{const el=$(`[data-chain="${k}"]`);if(el)el.className=['ok','warn','bad','unknown'].includes(chain[k])?chain[k]:'unknown';});
    const diagTone=['ok','warn','bad','unknown'].includes(summary.tone)?summary.tone:'unknown';const df=$('[data-lower="diagnostics"] .zec-card-footer');if(df)setDot(df,diagTone);text('diag.footer',summary.text||'Diagnose nicht vollständig belegt');
    renderEvents(p.events);
  }

  class PollChannel {
    constructor(url, intervalMs, handler, timeoutMs=2500) {
      this.url=url; this.intervalMs=intervalMs; this.handler=handler; this.timeoutMs=timeoutMs;
      this.timer=null; this.inFlight=false; this.controller=null;
    }
    async run() {
      if (document.visibilityState === 'hidden' || this.inFlight) return;
      this.inFlight=true; this.controller=new AbortController();
      const timeout=setTimeout(()=>this.controller.abort(),this.timeoutMs);
      try {
        const r=await fetch(this.url,{cache:'no-store',signal:this.controller.signal});
        if (!r.ok) throw new Error(`HTTP ${r.status}`);
        await this.handler(await r.json());
      } catch (_) {
        // Existing values intentionally remain visible.  Never replace data by zero.
      } finally {
        clearTimeout(timeout); this.controller=null; this.inFlight=false;
      }
    }
    start(jitter=0) {
      setTimeout(()=>{ this.run(); this.timer=setInterval(()=>this.run(),this.intervalMs); },jitter);
    }
  }

  class CanvasChart {
    constructor(canvas, tooltip) {
      this.canvas=canvas; this.tooltip=tooltip; this.hoverX=null; this.payload=null; this.kind='';
      this.resizeObserver=new ResizeObserver(()=>this.draw()); this.resizeObserver.observe(canvas);
      canvas.addEventListener('mousemove',e=>this.onMove(e));
      canvas.addEventListener('mouseleave',()=>{this.hoverX=null; this.tooltip.hidden=true; this.draw();});
      canvas.addEventListener('touchstart',e=>{if(e.touches[0])this.onMove(e.touches[0]);},{passive:true});
    }
    prepare() {
      const rect=this.canvas.getBoundingClientRect(); const dpr=window.devicePixelRatio||1;
      const w=Math.max(10,Math.floor(rect.width)); const h=Math.max(10,Math.floor(rect.height));
      if(this.canvas.width!==Math.floor(w*dpr)||this.canvas.height!==Math.floor(h*dpr)){
        this.canvas.width=Math.floor(w*dpr); this.canvas.height=Math.floor(h*dpr);
      }
      const ctx=this.canvas.getContext('2d'); ctx.setTransform(dpr,0,0,dpr,0,0); ctx.clearRect(0,0,w,h);
      return {ctx,w,h};
    }
    onMove(e) {
      if(!this.payload)return; const rect=this.canvas.getBoundingClientRect();
      this.hoverX=Math.max(0,Math.min(rect.width,e.clientX-rect.left)); this.draw();
    }
    showTooltip(html,x,y) {
      this.tooltip.innerHTML=html;this.tooltip.hidden=false;
      this.tooltip.dataset.zecFloating='false';
      const wrap=this.canvas.parentElement.getBoundingClientRect(),tip=this.tooltip.getBoundingClientRect(),gap=28,pad=4;
      const rightFits=x+gap+tip.width<=wrap.width-pad,leftFits=x-gap-tip.width>=pad;
      if(rightFits||leftFits){
        const left=rightFits?x+gap:x-gap-tip.width;
        let top=y-tip.height-10;if(top<pad)top=y+12;
        this.tooltip.style.left=`${left}px`;this.tooltip.style.top=`${Math.max(pad,Math.min(top,wrap.height-tip.height-pad))}px`;
        return;
      }
      // Mini status cards are too narrow for a side popup. Float wholly outside
      // the plot (without adding height to a status card or crossing its cursor).
      this.tooltip.dataset.zecFloating='true';
      const viewportWidth=window.innerWidth,viewportHeight=window.innerHeight;
      const left=Math.max(pad,Math.min(wrap.left+(wrap.width-tip.width)/2,viewportWidth-tip.width-pad));
      const above=wrap.top-tip.height-8,below=wrap.bottom+8;
      const useAbove=above>=pad||(below+tip.height>viewportHeight-pad&&above>viewportHeight-below-tip.height);
      this.tooltip.style.left=`${left}px`;
      this.tooltip.style.top=`${Math.max(pad,Math.min(useAbove?above:below,viewportHeight-tip.height-pad))}px`;
    }
  }

  class MiniGridChart extends CanvasChart {
    setData(payload){
      this.payload=payload||{points:[]};this.kind='mini';this.draw();
      const caption=$('#gridMiniCaption');
      if(caption){
        const minutes=Number(this.payload.window_minutes||15);
        const note=this.payload.coverage_partial?' · Ältere Messwerte nicht vollständig verfügbar':'';
        const source=minutes===60?' · Kurve: 1-Min.-Werte (aktuelle Minute ggf. unvollständig)':' · Kurve: einzelne Regler-Messwerte';
        caption.textContent='Minigraph-Update 3 s · Livewert 1 s'+(this.payload.coverage_partial?' · Datenlücke':'');
        const detail=`Minigraph-Update alle 3 s; Livewert-Abfrage alle 1 s. Letzter Verlaufspunkt ist nicht der Livewert. ${minutes} Minuten. ${source}. ${this.payload.coverage_partial?'Unvollständige Datenabdeckung; Messlücken werden nicht überbrückt.':''}`;
        caption.title=detail; caption.setAttribute('aria-label',detail);
      }
    }
    draw(){
      const {ctx,w,h}=this.prepare();const p=this.payload||{};const pts=Array.isArray(p.points)?p.points:[];
      const values=pts.map(row=>number(row.value)).filter(v=>v!==null);
      const from=Number(p.from_ms),to=Number(p.to_ms);
      if(values.length<2||!Number.isFinite(from)||!Number.isFinite(to)||to<=from){
        ctx.fillStyle=css('--zec-muted');ctx.font='11px sans-serif';ctx.fillText('keine ausreichende Verlaufshistorie verfügbar',8,h/2);
        return;
      }
      let lo=Math.min(...values,0),hi=Math.max(...values,0);if(Math.abs(hi-lo)<1)hi=lo+1;
      const pad={l:36,r:8,t:10,b:22},pw=w-pad.l-pad.r,ph=h-pad.t-pad.b;
      const x=ms=>pad.l+(Math.max(from,Math.min(to,ms))-from)/(to-from)*pw;
      const y=v=>pad.t+(1-(v-lo)/(hi-lo))*ph;
      ctx.strokeStyle=css('--zec-card-border');ctx.lineWidth=1;
      [0,.5,1].forEach(f=>{ctx.beginPath();ctx.moveTo(pad.l,pad.t+f*ph);ctx.lineTo(w-pad.r,pad.t+f*ph);ctx.stroke();});
      if(lo<0&&hi>0){ctx.strokeStyle=css('--zec-subtle');ctx.setLineDash([3,3]);ctx.beginPath();ctx.moveTo(pad.l,y(0));ctx.lineTo(w-pad.r,y(0));ctx.stroke();ctx.setLineDash([]);}
      ctx.strokeStyle=css('--zec-green');ctx.lineWidth=2;ctx.beginPath();let previous=null;
      pts.forEach(row=>{
        const value=number(row.value),ms=Number(row.epoch_ms);
        if(value===null||!Number.isFinite(ms)){previous=null;return;}
        const px=x(ms),py=y(value);
        // A missing source interval is a gap, not a line joining unrelated measurements.
        if(!previous||ms-previous> (p.window_minutes===60 ? 125000 : 12000))ctx.moveTo(px,py);
        else ctx.lineTo(px,py);
        previous=ms;
      });ctx.stroke();
      ctx.fillStyle=css('--zec-muted');ctx.font='9px sans-serif';ctx.fillText(fmtPower(hi),0,12);ctx.fillText(fmtPower(lo),0,h-19);
      ctx.fillText(`vor ${Number(p.window_minutes||15)} Min.`,pad.l,h-4);
      ctx.textAlign='right';ctx.fillText('Aktuellster Wert',w-pad.r,h-4);ctx.textAlign='left';
      if(this.hoverX!==null){
        const target=from+(Math.max(pad.l,Math.min(w-pad.r,this.hoverX))-pad.l)/pw*(to-from);
        let nearest=null,dist=Infinity;
        pts.forEach(row=>{const ms=Number(row.epoch_ms),v=number(row.value);if(v===null||!Number.isFinite(ms))return;const d=Math.abs(ms-target);if(d<dist){dist=d;nearest=row;}});
        const tolerance=p.window_minutes===60?75000:12000;
        if(nearest&&dist<=tolerance){const ms=Number(nearest.epoch_ms),v=number(nearest.value),px=x(ms),py=y(v);
          ctx.strokeStyle=css('--zec-blue');ctx.lineWidth=1;ctx.beginPath();ctx.moveTo(px,pad.t);ctx.lineTo(px,h-pad.b);ctx.stroke();
          ctx.fillStyle=css('--zec-blue');ctx.beginPath();ctx.arc(px,py,3.5,0,Math.PI*2);ctx.fill();
          let detail='';
          if(Number(p.window_minutes)===60){
            const begin=Number(nearest.interval_start_ms),end=Number(nearest.interval_end_ms);
            const hhmm=ms=>new Date(ms).toLocaleTimeString('de-DE',{hour:'2-digit',minute:'2-digit'});
            const label=nearest.origin==='graph_v3_1min'?'1-Minuten-Wert aus Graphspeicher':
                        (nearest.origin==='controller_invalid'?'Keine gültigen Originalmessungen':
                        'Mittelwert vorhandener Originalmessungen');
            detail=`<div class="zec-chart-tooltip-row"><span>${escapeHtml(label)}</span><b>${escapeHtml(fmtPower(v))}</b></div>`+
                   `<div class="zec-chart-tooltip-row"><span>Intervall</span><b>${escapeHtml(hhmm(begin)+'–'+hhmm(end))}</b></div>`;
            if(nearest.origin==='controller_minute_mean'){
              detail+=`<div class="zec-chart-tooltip-row"><span>Einzelwerte</span><b>${Number(nearest.sample_count)}</b></div>`;
              detail+=`<div class="zec-chart-tooltip-row"><span>Gemessene Spanne</span><b>${escapeHtml(fmtPower(number(nearest.min_raw_w))+' bis '+fmtPower(number(nearest.max_raw_w)))}</b></div>`;
              const source=(Array.isArray(p.raw_points)?p.raw_points:[]).filter(s=>Number(s.epoch_ms)>=begin&&Number(s.epoch_ms)<end&&number(s.value)!==null);
              if(source.length){const closest=source.reduce((a,b)=>Math.abs(b.epoch_ms-target)<Math.abs(a.epoch_ms-target)?b:a);
                detail+=`<div class="zec-chart-tooltip-row"><span>Originalmessung ${escapeHtml(closest.time||'')}</span><b>${escapeHtml(fmtPower(number(closest.value)))}</b></div>`;}
            }
            if(nearest.partial_interval)detail+='<div>Intervall nur teilweise oder mit ungültigen Messungen verfügbar</div>';
          }else{
            detail=`<div class="zec-chart-tooltip-row"><span>Originalmessung</span><b>${escapeHtml(fmtPower(v))}</b></div>`;
          }
          this.showTooltip(`<strong>${escapeHtml(nearest.time||'')}</strong>${detail}<div class="zec-chart-tooltip-row"><span>Status</span><b>${escapeHtml(nearest.status||'—')}</b></div>`,px,py);
        } else this.tooltip.hidden=true;
      }
    }
  }

  class SocDayChart extends CanvasChart {
    constructor(canvas,tooltip){super(canvas,tooltip);this.mobileDetails=$('#storageSocMobileDetails');this.mobileQuery=window.matchMedia('(max-width:620px)');this.hoverY=null;this.tooltipSide='above';this.mobileQuery.addEventListener?.('change',()=>{if(!this.mobileQuery.matches&&this.mobileDetails)this.mobileDetails.hidden=true;this.draw();});}
    // G02/D1: vertical pointer motion changes only the panel side, never the X-selected sample.
    onMove(e){
      if(!this.payload)return;
      const rect=this.canvas.getBoundingClientRect();
      this.hoverX=Math.max(0,Math.min(rect.width,e.clientX-rect.left));
      this.hoverY=Math.max(0,Math.min(rect.height,e.clientY-rect.top));
      const ratio=rect.height>0?this.hoverY/rect.height:.5;
      if(this.tooltipSide==='above'&&ratio<.42)this.tooltipSide='below';
      else if(this.tooltipSide==='below'&&ratio>.58)this.tooltipSide='above';
      this.draw();
    }
    setData(payload){this.payload=payload||{points:[]};this.kind='soc';this.drawLegend();this.draw();}
    clear(date=''){
      this.hoverX=null;this.hoverY=null;
      if(this.tooltip)this.tooltip.hidden=true;
      if(this.mobileDetails){this.mobileDetails.hidden=true;this.mobileDetails.innerHTML='';}
      this.payload={date,points:[],zendure_unit_count:1,primary_storage_present:true,config_segments:[]};
      this.kind='soc';this.drawLegend();this.draw();
    }
    setCareDetails(enabled){this.careDetails=enabled===true;this.drawLegend();this.draw();}
    careLines(){return Array.isArray(this.payload?.care_graph_lines)?this.payload.care_graph_lines.filter(item=>(item.kind==='configured_seasonal_auto_policy'||item.kind==='configured_seasonal_night_policy')):[];}
    careMarkers(){return this.careDetails&&Array.isArray(this.payload?.care_graph_events?.items)?this.payload.care_graph_events.items:[];}
    showSocDetails(html,x){
      if(this.mobileQuery.matches&&this.mobileDetails){this.tooltip.hidden=true;this.mobileDetails.classList.remove('is-graph-docked');this.mobileDetails.innerHTML=html;this.mobileDetails.hidden=false;return;}
      if(this.mobileDetails){this.mobileDetails.hidden=true;this.mobileDetails.classList.remove('is-graph-docked');}
      this.tooltip.innerHTML=html;this.tooltip.hidden=false;
      const wrap=this.canvas.parentElement.getBoundingClientRect(),tip=this.tooltip.getBoundingClientRect(),gap=28,pad=3;
      const leftMin=Math.max(pad,pad-wrap.left),leftMax=Math.min(wrap.width-tip.width-pad,window.innerWidth-wrap.left-tip.width-pad);
      const right=x+gap,left=x-gap-tip.width;
      const rightFits=right<=leftMax,leftFits=left>=leftMin;
      if(!rightFits&&!leftFits&&this.mobileDetails){
        // 621px+ intermediate viewports: no side fits; keep the selected line clear.
        this.tooltip.hidden=true;this.mobileDetails.classList.add('is-graph-docked');this.mobileDetails.innerHTML=html;this.mobileDetails.hidden=false;return;
      }
      const topMin=Math.max(pad,pad-wrap.top),topMax=Math.min(wrap.height-tip.height-pad,window.innerHeight-wrap.top-tip.height-pad);
      const preferredTop=this.tooltipSide==='above'?pad:wrap.height-tip.height-pad;
      this.tooltip.style.left=`${rightFits?right:left}px`;
      this.tooltip.style.top=`${Math.max(topMin,Math.min(preferredTop,Math.max(topMin,topMax)))}px`;
    }
    series(){
      const p=this.payload||{},colors=[css('--zec-green'),css('--zec-blue'),'#ef5f75'],defs=[];
      const count=Number(p.zendure_unit_count||1);
      if(count>1){
        defs.push({key:'zendure_unit_1_soc',powerKey:'zendure_unit_1_power_w',label:p.unit_labels?.[0]||'Zendure 1',color:colors[0]});
        defs.push({key:'zendure_unit_2_soc',powerKey:'zendure_unit_2_power_w',label:p.unit_labels?.[1]||'Zendure 2',color:colors[1]});
      }else{
        defs.push({key:'zendure_soc',powerKey:'zendure_power_w',label:document.querySelector('.zec-zendure-card .zec-card-title h2')?.textContent?.trim()||'Zendure',color:colors[0]});
      }
      if(p.primary_storage_present!==false)defs.push({key:'primary_soc',powerKey:'primary_power_w',label:p.primary_storage_display_name||document.querySelector('.zec-primary-card .zec-card-title h2')?.textContent?.trim()||'Primärspeicher',color:colors[2]});
      return defs;
    }
    configSegments(){
      const p=this.payload||{};
      if(Array.isArray(p.config_segments)&&p.config_segments.length)return p.config_segments;
      const t=p.thresholds||{},n=p.night_window||{};
      return [{start_minute:0,end_minute:1440,known:true,min_soc:t.min_soc,max_soc:t.max_soc,reserve_soc:t.reserve_soc,night_start:n.start||'',night_end:n.end||''}];
    }
    configAt(minute){return this.configSegments().find(s=>Number(minute)>=Number(s.start_minute||0)&&Number(minute)<Number(s.end_minute??1440))||null;}
    drawLegend(){
      const legend=$('#storageSocLegend');if(!legend)return;
      const p=this.payload||{},segments=this.configSegments();
      const entries=this.series().map(s=>`<span class="zec-legend-item"><i class="zec-legend-line" style="background:${s.color}"></i>${escapeHtml(s.label)}</span>`);
      const qualityKinds=new Set();
      this.series().filter(s=>s.key.startsWith('zendure_')).forEach(s=>(p.points||[]).forEach(pt=>{
        if(validSoc(pt[s.key])!==null)qualityKinds.add(this.socQuality(pt,s.key));
      }));
      if(qualityKinds.has('unknown'))entries.push('<span class="zec-legend-item">○ Zendure-SoC nicht bewertet</span>');
      if(qualityKinds.has('invalid'))entries.push('<span class="zec-legend-item">× Zendure-SoC ungültig</span>');
      const adjacentValues=values=>values.filter((value,index)=>index===0||value!==values[index-1]);
      const uniqueValues=key=>adjacentValues(segments.filter(s=>s.known!==false).map(s=>number(s[key])).filter(v=>v!==null));
      [['max_soc','Max-SOC'],['reserve_soc','Nachtreserve'],['min_soc','Min-SOC']].forEach(([key,label])=>{
        const values=uniqueValues(key);if(!values.length)return;
        const tone=key==='reserve_soc'?'is-reserve':'is-threshold';
        const text=values.map(v=>fmtSoc(v)).join(' → ');
        entries.push(`<span class="zec-legend-item"><i class="zec-legend-line is-dashed ${tone}"></i>${escapeHtml(label)} ${escapeHtml(text)}</span>`);
      });
      const care=this.careLines();
      if(care.length){
        entries.push(`<span class="zec-legend-item"><i class="zec-legend-line is-dashed is-care"></i>Care-Entladeuntergrenze ${escapeHtml(adjacentValues(care.map(item=>fmtSoc(item.effective_discharge_floor_soc))).join(' → '))} (AUTO/Nacht · rekonstruierte Policy)</span>`);
        if(this.careDetails){
          for(const [field,title] of [['grid_trigger_soc','N'],['emergency_soc','E']]){
            entries.push(`<span class="zec-legend-item"><i class="zec-legend-line is-dashed ${field==='emergency_soc'?'is-care-emergency':'is-care-grid'}"></i>Care ${title} ${escapeHtml(adjacentValues(care.map(item=>fmtSoc(item[field]))).join(' → '))}</span>`);
          }
        }
      }
      const markerKinds=new Set(this.careMarkers().map(m=>m.kind));
      for(const [kind,label,tone] of [['stage_transition','Care-Stufenwechsel (Anforderung/Policy, keine Wirkungsbestätigung)','is-care-grid'],['reserve_requested','Reservebegrenzung angefordert','is-care-grid'],['reserve_neutral_confirmed','Entladeschutz: Neutralisierung bestätigt','is-care'],['failure_confirmed','Notladung nicht wirksam','is-care-emergency'],['reserve_recovered','Reserve wiederhergestellt','is-care']]){
        if(markerKinds.has(kind))entries.push(`<span class="zec-legend-item"><i class="zec-legend-line is-dashed ${tone}"></i>${escapeHtml(label)}</span>`);
      }
      if(this.careDetails&&!markerKinds.size)entries.push('<span class="zec-legend-item">Keine belegten Care-Marker im verfügbaren Tagesverlauf</span>');
      const windows=adjacentValues(segments.filter(s=>s.known!==false&&s.night_start&&s.night_end).map(s=>`${s.night_start}–${s.night_end}`));
      if(windows.length)entries.push(`<span class="zec-legend-item"><i class="zec-legend-area"></i>Nachtfenster ${escapeHtml(windows.join(' → '))}</span>`);
      if(segments.some(s=>s.known===false))entries.push('<span class="zec-legend-item">Historische Konfiguration teilweise nicht verfügbar</span>');
      if(p.is_today)entries.push('<span class="zec-legend-item"><i class="zec-legend-line is-now"></i>Jetzt</span>');
      legend.innerHTML=entries.join('');
    }
    socQuality(point,key){
      // Primary-storage evidence has a separate contract; do not borrow
      // Zendure flags for it or change its established display semantics.
      if(!key.startsWith('zendure_'))return 'separate';
      const flag=point[`${key}_valid`];
      return flag===true?'valid':flag===false?'invalid':'unknown';
    }
    socTooltipValue(point,key){
      const value=fmtSoc(point[key]),quality=this.socQuality(point,key);
      return quality==='invalid'?`${value} · ungültig`:quality==='unknown'?`${value} · nicht bewertet`:value;
    }
    drawSocSampleMarker(ctx,point,series,x,y,highlight=false){
      const value=validSoc(point[series.key]),minute=number(point.minute);
      if(value===null||minute===null)return;
      const quality=this.socQuality(point,series.key),px=x(minute),py=y(value),r=highlight?3.5:1.8;
      ctx.strokeStyle=series.color;ctx.fillStyle=series.color;ctx.lineWidth=1;ctx.beginPath();
      if(quality==='invalid'){
        ctx.moveTo(px-r,py-r);ctx.lineTo(px+r,py+r);ctx.moveTo(px-r,py+r);ctx.lineTo(px+r,py-r);ctx.stroke();
      }else{
        ctx.arc(px,py,r,0,Math.PI*2);
        if(quality==='unknown')ctx.stroke();else ctx.fill();
      }
    }
    drawSocSeries(ctx,points,series,x,y,protectedLevels){
      const raw=points.map(pt=>{
        const quality=this.socQuality(pt,series.key);
        return {minute:number(pt.minute),value:quality==='valid'||quality==='separate'?validSoc(pt[series.key]):null};
      });
      this.drawQuantizedSocLine(ctx,raw,series.color,x,y,protectedLevels);
      // Unknown/invalid readings are isolated raw markers, never interpolated
      // or included in the visual quantization reconstruction.
      points.forEach(pt=>{
        const quality=this.socQuality(pt,series.key);
        if(quality==='invalid'||quality==='unknown')this.drawSocSampleMarker(ctx,pt,series,x,y);
      });
    }
    splitSocSegments(rawPoints){
      const segments=[];let current=[];
      rawPoints.forEach(pt=>{
        const valid=pt.value!==null&&pt.minute!==null;
        if(!valid||(current.length&&pt.minute-current.at(-1).minute>3)){if(current.length)segments.push(current);current=[];}
        if(valid)current.push({minute:Number(pt.minute),value:Number(pt.value)});
      });
      if(current.length)segments.push(current);
      return segments;
    }
    reconstructQuantizedSoc(segment, protectedLevels=[]){
      if(segment.length<3)return segment.map(p=>({...p}));
      const groups=[];
      segment.forEach((pt,index)=>{
        const last=groups.at(-1);
        if(last&&last.value===pt.value){last.endIndex=index;last.endMinute=pt.minute;}
        else groups.push({value:pt.value,startIndex:index,endIndex:index,startMinute:pt.minute,endMinute:pt.minute});
      });
      if(groups.length<3)return segment.map(p=>({...p}));
      const protectedSet=new Set(protectedLevels.map(number).filter(v=>v!==null).map(v=>Math.round(v)));
      const isBarrier=g=>{const duration=Math.max(0,g.endMinute-g.startMinute);return duration>=20||((protectedSet.has(Math.round(g.value))||g.value<=0||g.value>=100)&&duration>=8);};
      const display=segment.map(p=>({...p}));
      let i=0;
      while(i<groups.length-1){
        const firstDiff=groups[i+1].value-groups[i].value;
        if(Math.abs(Math.abs(firstDiff)-1)>0.001){i+=1;continue;}
        const direction=Math.sign(firstDiff);let j=i+1;
        while(j<groups.length-1){
          if(isBarrier(groups[j]))break;
          const diff=groups[j+1].value-groups[j].value;
          if(Math.abs(Math.abs(diff)-1)>0.001||Math.sign(diff)!==direction)break;
          j+=1;
        }
        if(j-i+1>=3){
          for(let k=i;k<=j;k+=1){
            const group=groups[k];
            if(isBarrier(group))continue;
            const startValue=k>i?(groups[k-1].value+group.value)/2:group.value;
            const endValue=k<j?(group.value+groups[k+1].value)/2:group.value;
            const span=Math.max(1,group.endMinute-group.startMinute);
            for(let rawIndex=group.startIndex;rawIndex<=group.endIndex;rawIndex+=1){
              const point=display[rawIndex];
              const ratio=Math.max(0,Math.min(1,(point.minute-group.startMinute)/span));
              point.value=startValue+(endValue-startValue)*ratio;
            }
          }
          i=j;
        }else i+=1;
      }
      return display;
    }
    drawQuantizedSocLine(ctx,rawPoints,color,x,y,protectedLevels){
      ctx.strokeStyle=color;ctx.lineWidth=2;
      this.splitSocSegments(rawPoints).forEach(segment=>{
        const points=this.reconstructQuantizedSoc(segment,protectedLevels);
        if(!points.length)return;
        ctx.beginPath();ctx.moveTo(x(points[0].minute),y(points[0].value));
        for(let i=1;i<points.length;i+=1)ctx.lineTo(x(points[i].minute),y(points[i].value));
        if(points.length===1)ctx.lineTo(x(points[0].minute)+.01,y(points[0].value));
        ctx.stroke();
      });
    }
    draw(){
      const {ctx,w,h}=this.prepare(); const p=this.payload||{}; const points=p.points||[]; const pad={l:42,r:12,t:10,b:28};const pw=w-pad.l-pad.r,ph=h-pad.t-pad.b;
      const x=m=>pad.l+(Number(m)/1440)*pw; const y=v=>pad.t+(1-Number(v)/100)*ph;
      ctx.fillStyle=css('--zec-card-bg');ctx.fillRect(0,0,w,h);
      const configSegments=this.configSegments(); const toMin=t=>{const m=String(t||'').match(/^(\d+):(\d+)/);return m?Number(m[1])*60+Number(m[2]):null;};
      ctx.fillStyle=css('--zec-blue-soft');
      configSegments.filter(s=>s.known!==false).forEach(seg=>{
        const ns=toMin(seg.night_start),ne=toMin(seg.night_end),a=Math.max(0,Number(seg.start_minute||0)),b=Math.min(1440,Number(seg.end_minute??1440));
        if(ns===null||ne===null||b<=a)return;
        const intervals=ns>ne?[[0,ne],[ns,1440]]:[[ns,ne]];
        intervals.forEach(([ia,ib])=>{const left=Math.max(a,ia),right=Math.min(b,ib);if(right>left)ctx.fillRect(x(left),pad.t,x(right)-x(left),ph);});
      });
      ctx.strokeStyle=css('--zec-card-border');ctx.lineWidth=1;ctx.fillStyle=css('--zec-muted');ctx.font='10px sans-serif';
      for(let v=0;v<=100;v+=20){const py=y(v);ctx.beginPath();ctx.moveTo(pad.l,py);ctx.lineTo(w-pad.r,py);ctx.stroke();ctx.textAlign='right';ctx.fillText(`${v} %`,pad.l-7,py+3);}
      [0,360,720,1080,1440].forEach(m=>{const px=x(m);ctx.beginPath();ctx.moveTo(px,pad.t);ctx.lineTo(px,h-pad.b);ctx.stroke();ctx.textAlign=m===0?'left':m===1440?'right':'center';ctx.fillText(`${String(Math.floor(m/60)).padStart(2,'0')}:00`,px,h-8);});ctx.textAlign='left';
      configSegments.filter(s=>s.known!==false).forEach(seg=>{[['min_soc','Min-SOC'],['max_soc','Max-SOC'],['reserve_soc','Nachtreserve']].forEach(([key,label])=>{const v=number(seg[key]);if(v===null)return;ctx.strokeStyle=key==='reserve_soc'?css('--zec-amber'):css('--zec-subtle');ctx.setLineDash([5,4]);ctx.beginPath();ctx.moveTo(x(Math.max(0,Number(seg.start_minute||0))),y(v));ctx.lineTo(x(Math.min(1440,Number(seg.end_minute??1440))),y(v));ctx.stroke();ctx.setLineDash([]);});});
      // Policy thresholds are observationally distinct from real SOC samples.
      // Draw only the historical, season-valid config intervals from the server.
      const care=this.careLines();
      care.forEach(item=>{
        const start=Math.max(0,Math.min(1440,Number(item.start_minute)));
        const end=Math.max(0,Math.min(1440,Number(item.end_minute)));
        if(!(end>start))return;
        const rules=[['effective_discharge_floor_soc',css('--zec-green'),[3,5]]];
        if(this.careDetails)rules.push(['grid_trigger_soc',css('--zec-amber'),[3,4]],['emergency_soc',css('--zec-red'),[2,3]]);
        rules.forEach(([key,color,dash])=>{
          const v=number(item[key]);if(v===null||v<0||v>100)return;
          ctx.strokeStyle=color;ctx.globalAlpha=.65;ctx.lineWidth=1;ctx.setLineDash(dash);
          ctx.beginPath();ctx.moveTo(x(start),y(v));ctx.lineTo(x(end),y(v));ctx.stroke();
          ctx.setLineDash([]);ctx.globalAlpha=1;
        });
      });
      for(const marker of this.careMarkers()){
        const minute=number(marker.minute);
        if(minute===null||minute<0||minute>=1440)continue;
        ctx.strokeStyle=marker.kind==='failure_confirmed'?css('--zec-red'):(['stage_transition','reserve_requested'].includes(marker.kind)?css('--zec-amber'):css('--zec-green'));
        ctx.lineWidth=1.5;ctx.setLineDash([3,3]);ctx.beginPath();
        ctx.moveTo(x(minute),pad.t);ctx.lineTo(x(minute),h-pad.b);ctx.stroke();ctx.setLineDash([]);
      }
      const series=this.series();
      const protectedLevels=configSegments.flatMap(s=>[s.min_soc,s.max_soc,s.reserve_soc]).concat([0,100]);
      series.forEach(s=>this.drawSocSeries(ctx,points,s,x,y,protectedLevels));
      if(p.is_today){const now=new Date();const minute=now.getHours()*60+now.getMinutes();ctx.strokeStyle=css('--zec-blue');ctx.setLineDash([2,4]);ctx.beginPath();ctx.moveTo(x(minute),pad.t);ctx.lineTo(x(minute),h-pad.b);ctx.stroke();ctx.setLineDash([]);}
      if(this.hoverX!==null&&points.length){
        const minute=Math.max(0,Math.min(1440,Math.round((this.hoverX-pad.l)/pw*1440)));
        let nearest=points[0],dist=Infinity;
        points.forEach(pt=>{const d=Math.abs(Number(pt.minute)-minute);if(d<dist){dist=d;nearest=pt;}});
        const px=x(nearest.minute);
        ctx.strokeStyle=css('--zec-blue');ctx.lineWidth=1;ctx.beginPath();ctx.moveTo(px,pad.t);ctx.lineTo(px,h-pad.b);ctx.stroke();
        series.forEach(s=>this.drawSocSampleMarker(ctx,nearest,s,x,y,true));
        // G01: name/SoC/power are paired per storage, without implying a Care effect.
        const rows=series.map(s=>`<div class="zec-chart-tooltip-row"><span>${escapeHtml(s.label)}-SoC</span><b>${escapeHtml(this.socTooltipValue(nearest,s.key))}</b></div><div class="zec-chart-tooltip-row"><span>${escapeHtml(s.label)}-Leistung</span><b>${escapeHtml(fmtPower(nearest[s.powerKey]))}</b></div>`).join('');
        const cfgSeg=this.configAt(Number(nearest.minute)),known=cfgSeg&&cfgSeg.known!==false;
        const zendureName=Number(p.zendure_unit_count||1)>1?'Zendure-System':series[0]?.label||'Zendure';
        const zendureLimits=known?`Min ${fmtSoc(cfgSeg.min_soc)} · Max ${fmtSoc(cfgSeg.max_soc)} · Nachtreserve ${fmtSoc(cfgSeg.reserve_soc)}`:'—';
        const primary=series.find(s=>s.key==='primary_soc');
        // A current primary-display maximum must never be misrepresented as a historical limit.
        const primaryLimitText=point=>{
          const evidence=point?.primary_limits||{},low=validSoc(evidence.minimum?.value_percent),high=validSoc(evidence.maximum?.value_percent);
          return `Entladeboden ${low===null?'—':fmtSoc(low)} · Anzeige-Max ${high===null?'—':fmtSoc(high)}`;
        };
        // On the autumn DST fold two different real samples may share the
        // same wall-clock minute. Display each evidence record with its own
        // offset; never select one limit as the truth of both samples.
        const matchingPrimary=points.filter(pt=>Number(pt.minute)===Number(nearest.minute)&&pt.primary_limits?.sample_epoch_ms!=null);
        const primaryLimits=matchingPrimary.length>1?matchingPrimary.map(pt=>`${pt.primary_limit_sample_time||'Messzeit unbekannt'}: ${primaryLimitText(pt)}`).join(' | '):primaryLimitText(nearest);
        const limits=`<div class="zec-chart-tooltip-section">SoC-Grenzen</div><div class="zec-chart-tooltip-row"><span>${escapeHtml(zendureName)}</span><b>${escapeHtml(zendureLimits)}</b></div>${primary?`<div class="zec-chart-tooltip-row"><span>${escapeHtml(primary.label)}</span><b>${escapeHtml(primaryLimits)}</b></div>`:''}`;
        const markers=this.careMarkers().filter(item=>Math.abs(Number(item.minute)-Number(nearest.minute))<=2);
        const careAt=this.careLines().find(item=>Number(nearest.minute)>=Number(item.start_minute)&&Number(nearest.minute)<Number(item.end_minute));
        let careRows='';
        if(markers.length||careAt){
          const failures=markers.filter(item=>item.kind==='failure_confirmed').length;
          const transitions=markers.filter(item=>item.kind==='stage_transition').length;
          const requests=markers.filter(item=>item.kind==='reserve_requested').length;
          const confirmations=markers.filter(item=>item.kind==='reserve_neutral_confirmed').length;
          const eventSummary=failures?`${markers.length} Ereignisse · ${failures} × Ladung nicht wirksam`:
            confirmations?`${markers.length} Ereignisse · Neutralisierung bestätigt`:
            requests?`${markers.length} Ereignisse · Reservebegrenzung angefordert`:
            transitions?`${markers.length} Ereignisse · ${transitions} Anforderungswechsel, Wirkung offen`:
            markers.length?`${markers.length} gespeicherte Care-Ereignisse`:
            `Schutzgrenze ${fmtSoc(careAt.effective_discharge_floor_soc)} (Konfiguration)`;
          // At most two Care lines. Historic measurements do not prove causality.
          careRows=`<div class="zec-chart-tooltip-section">Battery Care</div><div class="zec-chart-tooltip-row${failures?' is-warning':''}"><span>Care-Ereignis</span><b>${escapeHtml(eventSummary)}</b></div><div class="zec-chart-tooltip-row"><span>Zendure-Istleistung</span><b>${escapeHtml(fmtPower(nearest.zendure_power_w))} · Ursache offen</b></div>`;
        }
        // Full marker and journal history remains untouched; no G03 marker grouping.
        this.showSocDetails(`<strong>${escapeHtml(p.date||'')} · ${escapeHtml(nearest.time||'')}</strong>${rows}${limits}${careRows}` ,px);
      }
    }
  }

  const miniChart = new MiniGridChart($('#gridMiniChart'), $('#gridMiniTooltip'));
  const socChart = new SocDayChart($('#storageSocChart'), $('#storageSocTooltip'));
  const careDetailsButton=$('#socCareGraphDetails');
  careDetailsButton?.addEventListener('click',()=>{
    const expanded=careDetailsButton.getAttribute('aria-pressed')!=='true';
    careDetailsButton.setAttribute('aria-pressed',String(expanded));
    socChart.setCareDetails(expanded);
  });

  function setupInfoPopovers(){
    const pop=$('#zecInfoPopover'), title=$('#zecInfoTitle'), body=$('#zecInfoText'), closeButton=$('#zecInfoClose');let current=null;
    const mobileQuery=window.matchMedia('(max-width:620px)');
    let careRequest=null;
    const close=()=>{careRequest?.abort();careRequest=null;pop.hidden=true;pop.classList.remove('is-mobile-panel','is-warning-panel');pop.style.left='';pop.style.top='';current=null;};
    const humanApiMode=value=>({"Fallback-only":"Nur als Rückfallquelle","fallback-only":"Nur als Rückfallquelle","primary":"Primärquelle","disabled":"Deaktiviert"})[String(value||'')]||String(value||'—');
    const humanWorker=value=>({"IDLE":"wartet / inaktiv","RUNNING":"aktiv","BACKOFF":"wartet nach Fehler","DISABLED":"deaktiviert"})[String(value||'').toUpperCase()]||String(value||'—');
    const renderBody=(button)=>{
      body.innerHTML='';
      const raw=button.dataset.infoStructured;
      if(raw){
        try{
          const data=JSON.parse(raw);
          (data.sections||[]).forEach(section=>{
            const block=document.createElement('section');block.className='zec-info-section';
            const h=document.createElement('h4');h.textContent=section.title||'';block.appendChild(h);
            if(Array.isArray(section.rows)&&section.rows.length){const grid=document.createElement('div');grid.className='zec-info-grid';section.rows.forEach(row=>{const l=document.createElement('span');l.textContent=row.label||'';const v=document.createElement('b');let value=row.value||'—';if((row.label||'')==='Nutzung')value=humanApiMode(value);if((row.label||'')==='Worker')value=humanWorker(value);value=String(value).replace(/\bfrisch\b/gi,'aktuell');v.textContent=value;grid.append(l,v);});block.appendChild(grid);}
            (section.notes||[]).forEach(note=>{const n=document.createElement('p');n.className='zec-info-note';n.textContent=String(note).replace(/\bFreshness\b/gi,'Aktualität').replace(/\bfresh\b/gi,'aktuell');block.appendChild(n);});
            body.appendChild(block);
          });
          body.scrollTop=0;
          return;
        }catch(_){/* fallback below */}
      }
      body.textContent=(button.dataset.infoText||'').replace(/\bFreshness\b/gi,'Aktualität').replace(/\bfresh\b/gi,'aktuell');
      body.scrollTop=0;
    };
    const positionDesktop=(button)=>{const r=button.getBoundingClientRect();const pr=pop.getBoundingClientRect();let left=r.right-pr.width;let top=r.bottom+8;if(left<12)left=12;if(left+pr.width>innerWidth-12)left=innerWidth-pr.width-12;if(top+pr.height>innerHeight-12)top=r.top-pr.height-8;pop.style.left=`${Math.max(12,left)}px`;pop.style.top=`${Math.max(12,top)}px`;};
    const loadCareHistory=async(button)=>{
      const request=new AbortController();careRequest=request;
      const section=document.createElement('section');section.className='zec-info-section';
      const heading=document.createElement('h4');heading.textContent='Battery Care · Schutzbilanz';section.appendChild(heading);
      const content=document.createElement('div');content.textContent='Gespeicherte Eingriffe werden gelesen…';content.setAttribute('role','status');section.appendChild(content);body.prepend(section);
      const stamp=value=>typeof value==='number'&&Number.isFinite(value)&&value>0?new Date(value*1000).toLocaleString('de-DE'):'Nicht belegt';
      const timeout=setTimeout(()=>request.abort(),5000);
      try{
        const response=await fetch(apiUrl('/status-care-history'),{cache:'no-store',signal:request.signal});
        if(!response.ok)throw new Error('history unavailable');
        const data=await response.json();
        if(current!==button||careRequest!==request||pop.hidden)return;
        content.textContent='';
        if(data.status!=='recorded'){content.textContent='Gespeicherte Schutz-Historie nicht verfügbar.';return;}
        const names={RESERVE_POLICY:'Entladeschutz',PV_PRIORITY_REQUESTED:'PV-Pflegeladung',GRID_REQUESTED:'Netzpflegeladung',EMERGENCY_REQUESTED:'Notladung'};
        for(const [key,label] of Object.entries(names)){
          const stage=data.stages?.[key]||{};
          const row=document.createElement('div');row.className='zec-info-grid';
          for(const [k,v] of [[label+' · Anforderung',stamp(stage.last_request_epoch)],['Letzte bestätigte Wirkung',stamp(stage.last_effect_epoch)]]){
            const l=document.createElement('span');l.textContent=k;const b=document.createElement('b');b.textContent=v;row.append(l,b);
          }content.appendChild(row);
        }
        const note=document.createElement('p');note.className='zec-info-note';note.textContent='Nur gespeicherte Beobachtungen'+(data.truncated?' (Auszug begrenzt)':'')+'. Nicht belegt bedeutet weder ausgefallen noch nie erfolgt. Ladeanforderungen allein belegen keine Gerätewirkung.';content.appendChild(note);
        if(!mobileQuery.matches)positionDesktop(button);
      }catch(_){if(current===button&&careRequest===request&&!pop.hidden)content.textContent='Gespeicherte Schutz-Historie nicht verfügbar.';}
      finally{clearTimeout(timeout);}
    };
    const open=(button)=>{careRequest?.abort();careRequest=null;current=button;title.textContent=button.dataset.infoTitle||'Information';renderBody(button);pop.hidden=false;pop.classList.toggle('is-mobile-panel',mobileQuery.matches);pop.classList.toggle('is-warning-panel',button.classList.contains('zec-warning-chip'));pop.style.left='';pop.style.top='';if(button.dataset.zecCareHelp==='zendure')loadCareHistory(button);requestAnimationFrame(()=>{body.scrollTop=0;if(!mobileQuery.matches)positionDesktop(button);});};
    $$('.zec-info-button,.zec-warning-chip').forEach(btn=>{btn.addEventListener('click',e=>{e.stopPropagation();current===btn&&!pop.hidden?close():open(btn);});});
    closeButton?.addEventListener('click',e=>{e.stopPropagation();close();});
    document.addEventListener('click',e=>{if(!e.target.closest('.zec-info-button,.zec-warning-chip')&&!e.target.closest('#zecInfoPopover'))close();});
    window.addEventListener('resize',close);
    document.addEventListener('keydown',event=>{if(event.key==='Escape'&&!pop.hidden)close();});
    return {close,refresh:(button,{preserveScroll=false}={})=>{if(current===button&&!pop.hidden){const previousScroll=body.scrollTop;title.textContent=button.dataset.infoTitle||'Information';renderBody(button);if(preserveScroll)body.scrollTop=previousScroll;}},isCurrent:(button)=>current===button&&!pop.hidden};
  }
  function setupMenus(){
    const systemButton=$('#systemStatusButton'), systemMenu=$('#systemStatusMenu');
    if(systemButton&&systemMenu){
      systemButton.addEventListener('click',e=>{e.stopPropagation();const open=systemMenu.hidden;systemMenu.hidden=!open;systemButton.setAttribute('aria-expanded',String(open));const details=$('#expertMenuDetails');if(details)details.open=false;});
    }
    const expertDetails=$('#expertMenuDetails');
    if(expertDetails){
      expertDetails.addEventListener('toggle',()=>{if(expertDetails.open&&systemMenu){systemMenu.hidden=true;if(systemButton)systemButton.setAttribute('aria-expanded','false');}});
      expertDetails.addEventListener('click',e=>e.stopPropagation());
    }
    document.addEventListener('click',()=>{if(systemMenu)systemMenu.hidden=true;if(systemButton)systemButton.setAttribute('aria-expanded','false');if(expertDetails)expertDetails.open=false;});
    document.addEventListener('keydown',e=>{if(e.key==='Escape'){if(systemMenu)systemMenu.hidden=true;if(systemButton)systemButton.setAttribute('aria-expanded','false');if(expertDetails)expertDetails.open=false;}});
    $$('.analysis-service-link').forEach(a=>a.addEventListener('click',e=>{e.preventDefault();location.href=`//${location.hostname}:${a.dataset.replayPort}`;}));
  }
  function startClock(){const el=$('#localClock');const update=()=>{if(el)el.textContent=new Date().toLocaleTimeString('de-DE',{hour:'2-digit',minute:'2-digit',second:'2-digit'});};update();setInterval(update,1000);}

  // Keep each channel monotonic. A delayed 3-s structure response must
  // not overwrite a newer 1-s telemetry sample, and neither may treat a
  // stale/missing value as fresh zero.
  let statusSequence=0;
  let liveSequence=0;
  let lastLiveStatus=null;
  let latestStructure=null;
  function normalStateForLive(key, record, structure) {
    const raw=record?.power_w;
    if(raw===null || raw===undefined || !record?.fresh)return record?.fresh?'nicht verfügbar':'nicht aktuell';
    const watts=Math.round(Number(raw));
    if(!Number.isFinite(watts))return 'nicht verfügbar';
    const soc=validSoc(record?.soc_percent);
    const boundary=number(structure?.soc_max_percent);
    if(key==='primary'){
      if(watts>1500)return 'lädt stark';
      if(watts>30)return 'lädt';
      if(watts< -30)return 'trägt Hauslast';
      return watts===0 && record?.soc_fresh && soc===100?'voll':nearNeutralText(raw);
    }
    if(watts>30)return 'lädt';
    if(watts< -30)return 'entlädt';
    // Full is a measured 100% at actual neutral power, never just a
    // configurable 99%/display-only threshold.
    if(watts===0 && record?.soc_fresh && soc===100)return 'voll';
    if(watts===0 && record?.soc_fresh && soc!==null && boundary!==null && boundary<100 && soc>=boundary)return 'Max-SoC erreicht';
    return nearNeutralText(raw);
  }
  function applyLiveStatus(payload){
    if(!payload)return;
    const seq=number(payload.server_epoch_ms);
    if(seq===null || seq<liveSequence)return;
    liveSequence=seq;
    lastLiveStatus=payload;
    for(const [key,id] of [['grid','grid.value'],['zendure','zendure.actual'],['primary','primary.actual']]){
      const record=payload[key]||{};
      if(key==='primary' && record.present===false)continue;
      const power=record.fresh?number(record.power_w):null;
      text(id,fmtPower(power));
      if(key==='grid'){
        setGridAppearance(power);
        const gf=$('[data-card="grid"] .zec-card-footer');
        if(gf)setDot(gf,record.fresh?'ok':(record.valid?'warn':'unknown'));
        text('grid.freshness_text',record.fresh?`aktuell · ${record.age_s??0} s · ${record.measurement_path||record.source||''}`:`nicht aktuell · ${record.age_s??'—'} s`);
        text('grid.status',gridDirectionText(power));
        continue;
      }
      renderPowerMeter(key,power,record.max_charge_w,record.max_discharge_w);
      if(key==='primary'){
        text('primary.freshness_text',record.fresh?`aktuell · ${record.age_s??0} s`:`nicht aktuell · ${record.age_s??'—'} s`);
        setRing('primary',record.soc_fresh?record.soc_percent:null,record.soc_fresh?(latestStructure?.primary?.tone||'ok'):'unknown');
      }else{
        // In two-unit views, structural SoC is capacity-weighted from both
        // units. A single aggregate live SoC without per-unit freshness must
        // never overwrite that explicitly weighted observation.
        const unitCount=Number(latestStructure?.zendure?.unit_count||1);
        if(unitCount<=1){
          text('zendure.system_soc_text',fmtSoc(record.soc_fresh?record.soc_percent:null));
          // Source attribution follows the same 1-Hz sample as power and SOC.
          if(typeof record.source_text==='string')text('zendure.source',record.source_text);
          setRing('zendure',record.soc_fresh?record.soc_percent:null,record.soc_fresh?(latestStructure?.zendure?.units?.[0]?.tone||'unknown'):'unknown');
          const zf=$('[data-card="zendure"] .zec-card-footer');
          const socCurrent=record.soc_fresh===true && ['MQTT','Lokale API'].includes(record.soc_source);
          const acCurrent=record.fresh===true && ['MQTT','Lokale API','MQTT + Lokale API'].includes(record.ac_source);
          if(zf)setDot(zf,socCurrent&&acCurrent?'ok':(socCurrent||acCurrent?'warn':'unknown'));
        }
      }
      const meta=latestStructure?.[key];
      renderRemainingPair(key,record.soc_fresh?record.soc_percent:null,meta);
      // A high-priority safety/command state from the structural channel is
      // never replaced with a merely diagnostic normal-power label.
      if(key==='zendure'){
        const declared=String(meta?.units?.[0]?.state_text||'');
        const ordinary=['','lädt','entlädt','neutral','nahe neutral','voll','Max-SoC erreicht','nicht aktuell','nicht verfügbar'];
        if(!meta?.command_warning && ordinary.includes(declared) && latestStructure?.mode?.mode!=='SAFE_STATE')
          text('zendure.state',normalStateForLive(key,record,meta));
      }else{
        const declared=String(meta?.status||'');
        const ordinary=['','lädt','lädt stark','trägt Hauslast','neutral','nahe neutral','voll','voll / idle','nicht aktuell','nicht verfügbar'];
        if(ordinary.includes(declared))text('primary.status',normalStateForLive(key,record,meta));
      }
    }
  }
  const statusPoll=new PollChannel(apiUrl('/status-view-data'),3000,p=>{
    const seq=number(p.snapshot_epoch_ms);
    if(seq===null || seq<statusSequence)return;
    statusSequence=seq;
    latestStructure=p;
    applyStatus(p);
    if(lastLiveStatus && liveSequence>=seq)applyLiveStatus(lastLiveStatus);
  },2500);
  const livePoll=new PollChannel(apiUrl('/status-live-data'),1000,p=>applyLiveStatus(p),900);

  let miniWindowMinutes=15;
  const miniPoll=new PollChannel(apiUrl('/grid-mini-data?window_minutes=15'),3000,p=>miniChart.setData(p),2500);
  $$('[data-grid-mini-range]').forEach(button=>button.addEventListener('click',()=>{
    const value=Number(button.dataset.gridMiniRange);
    if(![5,15,60].includes(value)||value===miniWindowMinutes)return;
    miniWindowMinutes=value;
    $$('[data-grid-mini-range]').forEach(item=>item.setAttribute('aria-pressed',String(Number(item.dataset.gridMiniRange)===value)));
    miniPoll.url=apiUrl(`/grid-mini-data?window_minutes=${value}`);
    miniChart.hoverX=null;
    if(miniChart.tooltip)miniChart.tooltip.hidden=true;
    miniPoll.run();
  }));

  let selectedDate=new Date(); let followToday=true; let dayController=null; let dayRequestSequence=0; let lastSocDayRequestedDate=null;
  function setSocDayBusy(mode,label=''){
    const busy=$('#storageSocLoading');if(!busy)return;
    busy.hidden=!mode;busy.classList.toggle('is-background',mode==='background');
    const caption=$('#storageSocLoadingText');if(caption&&mode)caption.textContent=label;
  }
  const dateString=d=>`${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`;
  const socDayCacheKey=date=>`zec:soc-day:cp125-history:${date}`;
  function historyOnlySocDay(payload){
    // A response-local snapshot is never reusable historical evidence.
    const points=(Array.isArray(payload?.points)?payload.points:[]).filter(point=>point&&!point.live);
    return {...payload,points,last_point_at:points.at(-1)?.time||''};
  }
  function readSocDayCache(date){
    try{
      const key=socDayCacheKey(date),raw=sessionStorage.getItem(key);if(!raw)return null;
      const payload=JSON.parse(raw),roleToday=String(date)===dateString(new Date());
      if(String(payload?.date||'')!==String(date)||Boolean(payload?.is_today)!==roleToday){sessionStorage.removeItem(key);return null;}
      return historyOnlySocDay(payload);
    }catch(_){return null;}
  }
  function writeSocDayCache(payload){
    try{if(payload?.date)sessionStorage.setItem(socDayCacheKey(payload.date),JSON.stringify(historyOnlySocDay(payload)));}catch(_){/* cache is only a UX accelerator */}
  }
  const localDateFromString=value=>{const m=String(value||'').match(/^(\d{4})-(\d{2})-(\d{2})$/);return m?new Date(Number(m[1]),Number(m[2])-1,Number(m[3])):null;};
  const dayLabel=d=>d.toLocaleDateString('de-DE',{weekday:'short',day:'2-digit',month:'2-digit',year:'numeric'});
  function syncDateControls(payload={}){
    const ds=dateString(selectedDate), today=dateString(new Date()), picker=$('#socDayPicker');
    $('#socDayLabel').textContent=dayLabel(selectedDate);$('#dayNext').disabled=ds>=today;
    if(picker){picker.value=ds;picker.max=payload.available_to||today;if(payload.available_from)picker.min=payload.available_from;}
  }
  function chooseSocDate(day){
    selectedDate=day;
    followToday=dateString(day)===dateString(new Date());
    refreshSocDay();
  }
  async function refreshSocDay(){
    if(document.visibilityState==='hidden')return;
    if(followToday)selectedDate=new Date();
    const requestId=++dayRequestSequence;
    const requestedDate=dateString(selectedDate);
    if(dayController)dayController.abort();
    const controller=new AbortController();dayController=controller;
    const timeout=setTimeout(()=>controller.abort(),30000);
    const status=$('#storageSocStatus');
    const dateChanged=lastSocDayRequestedDate!==requestedDate;
    lastSocDayRequestedDate=requestedDate;
    syncDateControls();
    const cached=readSocDayCache(requestedDate);
    const visibleSameDate=String(socChart.payload?.date||'')===requestedDate&&(socChart.payload?.points||[]).length>0;
    // Initial/date switch: the established graph spinner; 60-s refresh: a quiet corner badge.
    setSocDayBusy(dateChanged?'foreground':'background',dateChanged?'SOC-Tageskurve wird geladen…':'Aktualisierung…');
    if(cached){
      socChart.setData(cached);
      status.textContent=`Gespeicherter Stand ${cached.last_point_at||'—'} · wird aktualisiert…`;
    }else if(visibleSameDate){
      socChart.setData(historyOnlySocDay(socChart.payload));
      status.textContent=`SOC-Tageskurve ${requestedDate} wird aktualisiert…`;
    }else{
      socChart.clear(requestedDate);
      status.textContent=`SOC-Tageskurve für ${requestedDate} wird geladen…`;
    }
    try{
      const r=await fetch(apiUrl(`/storage-soc-day-data?date=${encodeURIComponent(requestedDate)}`),{cache:'no-store',signal:controller.signal});
      if(!r.ok)throw new Error(`HTTP ${r.status}`);
      const p=await r.json();
      if(requestId!==dayRequestSequence)return;
      if(p?.error)throw new Error(String(p.error));
      if(String(p?.date||'')!==requestedDate)throw new Error(`SOC_DAY_DATE_MISMATCH:${p?.date||'missing'}`);
      syncDateControls(p);socChart.setData(p);writeSocDayCache(p);
      status.textContent=p.is_today?`Stand: ${p.last_point_at||'—'} · aktualisiert alle 60 s · Quelle: ${p.source||'—'} · Cache ${p.cache_status||'—'}`:`${p.complete===false?'Daten unvollständig':'Vollständiger Tag'}: ${p.date} · Quelle: ${p.source||'—'} · Cache ${p.cache_status||'—'}`;
    }catch(e){
      if(requestId!==dayRequestSequence)return;
      const fallback=readSocDayCache(requestedDate);
      if(fallback){
        socChart.setData(fallback);
        status.textContent=e?.name==='AbortError'?`Gespeicherter Stand ${fallback.last_point_at||'—'} · Aktualisierung nach 30 s abgebrochen.`:`Gespeicherter Stand ${fallback.last_point_at||'—'} · Aktualisierung derzeit nicht möglich.`;
      }else{
        socChart.clear(requestedDate);
        status.textContent=e?.name==='AbortError'?`SOC-Tageskurve für ${requestedDate} konnte nicht innerhalb von 30 s geladen werden.`:`SOC-Tageskurve für ${requestedDate} konnte nicht geladen werden.`;
      }
    }finally{
      clearTimeout(timeout);
      if(requestId===dayRequestSequence)setSocDayBusy(null);
      if(dayController===controller)dayController=null;
    }
  }

  $('#dayPrev').addEventListener('click',()=>{const n=new Date(selectedDate);n.setDate(n.getDate()-1);chooseSocDate(n);});
  $('#dayNext').addEventListener('click',()=>{const n=new Date(selectedDate);n.setDate(n.getDate()+1);if(dateString(n)<=dateString(new Date())){chooseSocDate(n);}});
  $('#dayToday').addEventListener('click',()=>{chooseSocDate(new Date());});
  const dayPicker=$('#socDayPicker'),dayPickerButton=$('#socDayPickerButton');if(dayPicker){dayPicker.addEventListener('change',()=>{const chosen=localDateFromString(dayPicker.value);if(chosen&&dateString(chosen)<=dateString(new Date())){chooseSocDate(chosen);}});const openDayPicker=()=>{try{if(typeof dayPicker.showPicker==='function'){dayPicker.showPicker();return;}}catch(_){}try{dayPicker.focus({preventScroll:true});dayPicker.click();}catch(_){dayPicker.focus();}};if(dayPickerButton){dayPickerButton.addEventListener('click',openDayPicker);dayPickerButton.addEventListener('keydown',e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();openDayPicker();}});}}

  infoPopoverController=setupInfoPopovers(); setupMenus(); startClock(); applyStatus(bootstrap);
  statusPoll.start(Math.floor(Math.random()*700)); livePoll.start(Math.floor(Math.random()*600)); miniPoll.start(Math.floor(Math.random()*1000)); refreshSocDay();
  setInterval(()=>{if(followToday)refreshSocDay();},60000);
  document.addEventListener('visibilitychange',()=>{if(document.visibilityState==='visible'){statusPoll.run();miniPoll.run();refreshSocDay();}});
})();
