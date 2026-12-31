/* SPDX-License-Identifier: AGPL-3.0-or-later */
/* V15.0.2 graph interaction follow-up layer. Consumes only /api/graph/v1/* contracts. */
(() => {
  'use strict';

  const q = (selector, root=document) => root.querySelector(selector);
  const qa = (selector, root=document) => Array.from(root.querySelectorAll(selector));
  const MAX_WINDOW_MS = 48 * 60 * 60 * 1000;
  const DAY_MS = 24 * 60 * 60 * 1000;
  const MAX_DETAIL_HALF_MS = 5*60000;
  const CURSOR_CARD_GAP_PX = 28; // V18.2.0: left/right, never clamp across the cursor line.
  const PRESETS = {'2h':2*3600000, '6h':6*3600000, '24h':24*3600000, '48h':48*3600000};
  const INVESTIGATIONS = {
    grid:{label:'Netzregelung verstehen',power:['grid_power_w','zendure_actual_power_w','primary_power_w','target_final_w'],soc:['zendure_soc_percent','primary_soc_percent'],order:['power','soc','state','comparison'],titles:{power:'Leistungsfluss & Regelziel',soc:'SOC & historische Grenzen',state:'Zustände & Ereignisse'}},
    storage:{label:'Speicher verstehen',power:['zendure_actual_power_w','primary_power_w'],soc:['zendure_soc_percent','primary_soc_percent'],order:['soc','power','state','comparison'],titles:{power:'Speicherleistungen',soc:'Speicher-SOC & historische Grenzen',state:'Speicherzustände & Ereignisse'}},
    control:{label:'Regelentscheidung verfolgen',power:['grid_power_w','control_grid_power_w','control_grid_power_smoothed_w','target_raw_w','target_limited_w','target_filtered_w','target_step_limited_w','target_final_w'],soc:['zendure_soc_percent','primary_soc_percent'],order:['power','state','soc','comparison'],titles:{power:'Zielwertpipeline & Netzreaktion',soc:'SOC im Regelkontext',state:'Regelzustände & Ereignisse'}},
    free:{label:'Freies Lagebild',power:['grid_power_w','zendure_actual_power_w','primary_power_w'],soc:['zendure_soc_percent','primary_soc_percent'],order:['power','soc','state','comparison'],titles:{power:'Freies Leistungsbild',soc:'Freies SOC-Bild',state:'Zustände & Ereignisse'}},
    care:{label:'Battery Care verstehen',power:['grid_power_w','zendure_actual_power_w','target_final_w','primary_power_w'],soc:['zendure_soc_percent','primary_soc_percent'],order:['power','soc','state','care','comparison'],titles:{power:'Care-Kontext: Netz, Istleistung & Sollziel',soc:'SOC & historische Care-Grenzen',state:'Controllerzustände & Ereignisse'}}
  };
  const COLOR_VARS = {
    grid_power_w:'--gf-series-grid',raw_grid_power_w:'--gf-series-grid',control_grid_power_w:'--gf-series-control',control_grid_power_smoothed_w:'--gf-series-control',
    zendure_actual_power_w:'--gf-series-zendure',primary_power_w:'--gf-series-primary',target_raw_w:'--gf-series-target-raw',target_limited_w:'--gf-series-target-limited',
    target_filtered_w:'--gf-series-target-filtered',target_step_limited_w:'--gf-series-target-step',target_final_w:'--gf-series-target-final',command_desired_target_w:'--gf-series-target-final',
    command_readback_target_w:'--gf-series-control',zendure_soc_percent:'--gf-series-soc-z',primary_soc_percent:'--gf-series-soc-p'
  };
  const SERIES_DASH = {control_grid_power_smoothed_w:[2,4],target_raw_w:[2,3],target_limited_w:[9,4],target_filtered_w:[8,3,2,3],target_step_limited_w:[4,3],command_desired_target_w:[6,3],command_readback_target_w:[3,3]};
  const SERIES_WIDTH = {target_final_w:2.2,command_desired_target_w:2.0};
  function seriesDash(id){return SERIES_DASH[id]||undefined;}
  function seriesWidth(id){return SERIES_WIDTH[id]||lineWidth();}
  const INFO_TEXT = {
    workspace:'Alle Hauptspuren verwenden dieselbe Zeitachse. Zeitraum, Auswahl, Cursor und Vergleich sind voneinander getrennte Werkzeuge: Zoomen verändert eine markierte Auswahl nicht.',
    cursor:'Bewege die Maus über Leistung, SOC oder Zustände. Derselbe Zeitpunkt wird synchron in allen Hauptspuren markiert und mit einer passenden Wertekarte erklärt. Ein Klick lädt zusätzlich den historischen Regler-Inspector.',
    selection:'Aktiviere „Bereich markieren“ und ziehe im Leistungs- oder SOC-Graphen. Die Auswahl bleibt als fachlicher Untersuchungsbereich erhalten, auch wenn du anschließend darauf zoomst.',
    states:'Die Bänder zeigen persistierte Controllerzustände auf derselben Zeitachse: Modus, Intent und Grund. Schmale Abschnitte werden nicht künstlich verbreitert.',
    comparison:'„Zeiträume“ vergleicht zwei frei gewählte Zeitfenster oder Tage. „Episoden t=0“ richtet zwei persistierte Ereignisse an ihrem jeweiligen Triggerzeitpunkt t=0 aus. Beides kann nebeneinander oder relativ überlagert werden.',
    evidence:'Evidence beschreibt den sichtbaren Zeitraum: AVAILABLE = Daten vorhanden, GAP = echte Lücke, NOT_INSTRUMENTED = damals nicht erfasst, PURGED_BY_RETENTION = bewusst durch Retention entfernt. Gemeinsame Lücken mehrerer Reihen werden zusammengefasst; es werden keine fehlenden Werte interpoliert.',
    command:'Command-Follow zeigt den Verlauf rund um einen persistierten Publish. Der Marker zeigt den aufgezeichneten Publish-Zeitpunkt oder einen ausdrücklich gekennzeichneten Messzeitanker. Hover zeigt Soll, Readback, Istleistung und Netzreaktion synchron; zeitliche Reihenfolge allein ist kein Wirksamkeitsnachweis.'
  };

  const state = {
    manifest:null,runtime:null,investigation:'grid',preset:'24h',calendarPreset:null,calendarOffsetDays:0,custom:null,selected:new Set(),
    overview:null,coverage:null,evidence:null,charts:{},cursorMs:null,hoverMs:null,hoverYRatio:null,
    selection:null,selectionDraft:null,selectionMode:false,drag:null,
    triggers:[],comparison:null,comparisonKind:'periods',comparisonMode:'side',compareHoverRelMs:null,compareFocusSeries:null,
    loading:false,reloadPending:false,hoverFrame:null,freeReloadTimer:null,freeLoading:false,freeReloadPending:false,pendingLabel:'',
    laneOrder:[],collapsed:new Set(),commandHoverMs:null,similarTriggerSignature:null,inspectorRequestSeq:0,commandRequestSeq:0,commandNeighbors:null,commandEventId:null,
    careEpisodes:null,careRequestSeq:0,careProofSeq:0,careSelected:null
  };

  function css(name){return getComputedStyle(q('.gf-page')).getPropertyValue(name).trim();}
  function lineWidth(){return matchMedia('(max-width:760px)').matches?1.1:1.35;}
  function esc(value){return String(value??'').replace(/[&<>'"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;',"'":'&#39;','"':'&quot;'}[c]));}
  function clamp(value,min,max){return Math.max(min,Math.min(max,value));}
  function localDateTimeValue(ms){const d=new Date(ms),pad=n=>String(n).padStart(2,'0');return `${d.getFullYear()}-${pad(d.getMonth()+1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;}
  function fmtTime(ms){return new Date(Number(ms)).toLocaleString('de-DE',{day:'2-digit',month:'2-digit',year:'numeric',hour:'2-digit',minute:'2-digit',second:'2-digit'});}
  function fmtShortTime(ms){const d=new Date(Number(ms));return d.toLocaleDateString('de-DE',{day:'2-digit',month:'2-digit'})+' '+d.toLocaleTimeString('de-DE',{hour:'2-digit',minute:'2-digit'});}
  function fmtValue(value,unit=''){if(value===null||value===undefined||Number.isNaN(Number(value)))return '—';const n=Number(value),digits=Math.abs(n)>=100?0:(Math.abs(n)>=10?1:2);return n.toLocaleString('de-DE',{maximumFractionDigits:digits})+(unit?` ${unit}`:'');}
  function fmtDuration(ms){const sec=Math.max(0,Math.round(Number(ms)/1000));if(sec<60)return `${sec} s`;const min=Math.round(sec/60);if(min<60)return `${min} min`;const h=min/60;return `${h.toLocaleString('de-DE',{maximumFractionDigits:1})} h`;}
  function catalog(){return state.manifest?.catalog?.series||[];}
  function spec(id){return catalog().find(item=>item.series_id===id)||{series_id:id,label:id,unit:''};}
  function label(id){return spec(id).label||id;}
  function unit(id){return spec(id).unit||'';}
  function color(id){return css(COLOR_VARS[id]||'--gf-accent');}
  function showNotice(text,kind='warn'){const el=q('#gfGlobalNotice');if(!text){el.hidden=true;el.textContent='';return;}el.hidden=false;el.textContent=text;el.dataset.kind=kind;}
  async function api(url,timeoutMs=30000){const ctrl=new AbortController(),timer=setTimeout(()=>ctrl.abort(),timeoutMs);try{const response=await fetch(url,{cache:'no-store',signal:ctrl.signal});const body=await response.json();if(!response.ok||body?.error)throw new Error(body?.error||`HTTP ${response.status}`);return body;}finally{clearTimeout(timer);}}

  function localMidnight(ms=Date.now()){const d=new Date(ms);d.setHours(0,0,0,0);return d.getTime();}
  function shiftLocalDays(ms,days){const d=new Date(ms);d.setDate(d.getDate()+Number(days));return d.getTime();}
  function calendarRange(id){const today=localMidnight(),now=Date.now(),yesterday=shiftLocalDays(today,-1),twoDaysAgo=shiftLocalDays(today,-2);let base=null;if(id==='today')base={start:today,end:now,label:'Heute',calendar:true};else if(id==='yesterday')base={start:yesterday,end:today,label:'Gestern',calendar:true,complete:true};else if(id==='today_yesterday')base={start:yesterday,end:now,label:'Heute & Gestern',calendar:true};else if(id==='last_two_complete_days')base={start:twoDaysAgo,end:today,label:'Vorgestern & Gestern',calendar:true,complete:true};if(!base)return null;const offset=Number(state.calendarOffsetDays||0);if(offset){base={...base,start:shiftLocalDays(base.start,offset),end:shiftLocalDays(base.end,offset),label:`${base.label} · ${offset} Tag${Math.abs(offset)===1?'':'e'}`};}return base;}
  function currentRange(){if(state.custom)return state.custom;if(state.calendarPreset){const range=calendarRange(state.calendarPreset);if(range)return range;}const end=Date.now(),windowMs=PRESETS[state.preset]||PRESETS['24h'];return {start:end-windowMs,end,label:state.preset,rolling:true};}
  function rangeSummaryLabel(){if(state.custom)return state.custom.label||'benutzerdefiniert';if(state.calendarPreset)return calendarRange(state.calendarPreset)?.label||state.calendarPreset;return state.preset;}
  function syncRangeInputs(){const range=currentRange();q('#gfFrom').value=localDateTimeValue(range.start);q('#gfTo').value=localDateTimeValue(range.end);}
  function clearTimePresetButtons(){qa('[data-gf-preset],[data-gf-calendar-preset]').forEach(button=>button.classList.remove('is-active'));}
  function setCustomRange(start,end,labelText='benutzerdefiniert'){state.custom={start:Math.round(Number(start)),end:Math.round(Number(end)),label:labelText};state.calendarPreset=null;state.calendarOffsetDays=0;clearTimePresetButtons();q('#gfCustomToggle').classList.add('is-active');syncRangeInputs();updateCalendarNavigation();renderInvestigations();}
  function setPreset(id){state.preset=id;state.calendarPreset=null;state.calendarOffsetDays=0;state.custom=null;state.pendingLabel=`Zeitraum ${id} wird geladen…`;clearTimePresetButtons();qa('[data-gf-preset]').forEach(button=>button.classList.toggle('is-active',button.dataset.gfPreset===id));q('#gfCustomToggle').classList.remove('is-active');q('#gfCustomRange').hidden=true;syncRangeInputs();updateCalendarNavigation();renderInvestigations();loadAll(true);}
  function setCalendarPreset(id){state.calendarOffsetDays=0;state.calendarPreset=id;const range=calendarRange(id);if(!range)return;state.custom=null;state.pendingLabel=`${range.label} wird geladen…`;clearTimePresetButtons();qa('[data-gf-calendar-preset]').forEach(button=>button.classList.toggle('is-active',button.dataset.gfCalendarPreset===id));q('#gfCustomToggle').classList.remove('is-active');q('#gfCustomRange').hidden=true;syncRangeInputs();updateCalendarNavigation();renderInvestigations();loadAll(true);}
  function updateCalendarNavigation(){const prev=q('#gfCalendarPrev'),next=q('#gfCalendarNext'),active=Boolean(state.calendarPreset&&!state.custom);if(prev)prev.disabled=!active;if(next)next.disabled=!active||Number(state.calendarOffsetDays||0)>=0;}
  function shiftCalendarWindow(days){if(!state.calendarPreset)return;const nextOffset=Number(state.calendarOffsetDays||0)+Number(days);if(nextOffset>0)return;state.calendarOffsetDays=nextOffset;const range=calendarRange(state.calendarPreset);state.pendingLabel=`${range?.label||'Kalenderfenster'} wird geladen…`;syncRangeInputs();updateCalendarNavigation();renderInvestigations();loadAll(true);}
  function selectedSeries(){const base=INVESTIGATIONS[state.investigation]||INVESTIGATIONS.grid;if(state.investigation==='free'&&state.selected.size)return Array.from(state.selected);return Array.from(new Set([...base.power,...base.soc]));}
  function selectedPower(){return selectedSeries().filter(id=>unit(id)!=='%'&&!id.endsWith('_soc_percent'));}
  function selectedSoc(){return selectedSeries().filter(id=>unit(id)==='%'||id.endsWith('_soc_percent'));}

  // Keep the existing per-investigation storage keys. The investigation's
  // own default order is also its allow-list (Care is never a hidden slot).
  const laneStorageKey=kind=>`zec:graph:v14.1.3:layout:${kind}`;
  const laneSessionLayouts=new Map();
  function defaultLaneLayout(kind=state.investigation){return {order:[...(INVESTIGATIONS[kind]||INVESTIGATIONS.grid).order],collapsed:[]};}
  function normalizeLaneLayout(kind,parsed){
    const defaults=defaultLaneLayout(kind),allowed=defaults.order;
    const known=value=>Array.isArray(value)?[...new Set(value.filter(id=>allowed.includes(id)))]:[];
    const order=known(parsed?.order);
    return {order:[...order,...allowed.filter(id=>!order.includes(id))],collapsed:known(parsed?.collapsed)};
  }
  function persistLaneLayout(kind,layout){
    laneSessionLayouts.set(kind,layout);
    try{localStorage.setItem(laneStorageKey(kind),JSON.stringify(layout));}catch(_){/* session fallback if storage is denied */}
  }
  function readLaneLayout(kind=state.investigation){
    if(laneSessionLayouts.has(kind))return laneSessionLayouts.get(kind);
    try{
      const raw=localStorage.getItem(laneStorageKey(kind));
      if(!raw)return defaultLaneLayout(kind);
      const parsed=JSON.parse(raw),layout=normalizeLaneLayout(kind,parsed);
      // Migrate only the currently opened Care view, without touching the four old views.
      if(kind==='care'&&JSON.stringify(parsed)!==JSON.stringify(layout))persistLaneLayout(kind,layout);
      return layout;
    }catch(_){return defaultLaneLayout(kind);}
  }
  function writeLaneLayout(){persistLaneLayout(state.investigation,{order:[...state.laneOrder],collapsed:Array.from(state.collapsed)});}
  function applyLaneLayout({reset=false}={}){
    const layout=reset?defaultLaneLayout():readLaneLayout();
    state.laneOrder=[...layout.order];state.collapsed=new Set(layout.collapsed);
    const workspace=q('.gf-temporal-workspace'),focused=document.activeElement;
    const lanes=qa('[data-gf-lane]',workspace),byId=new Map(lanes.map(lane=>[lane.dataset.gfLane,lane]));
    const active=state.laneOrder.map(id=>byId.get(id)).filter(Boolean);
    // DOM order (not CSS order) follows visual/tab order. Hidden lanes stay out of the active sequence.
    [...active,...lanes.filter(lane=>!active.includes(lane))].forEach((lane,index)=>{
      if(workspace.children[index]!==lane)workspace.insertBefore(lane,workspace.children[index]||null);
    });
    lanes.forEach(lane=>{
      const id=lane.dataset.gfLane,index=state.laneOrder.indexOf(id),collapsed=state.collapsed.has(id);
      const body=q('.gf-lane-body',lane),button=q('[data-gf-lane-toggle]',lane);
      const name=id==='care'?'Battery Care':(q('h2',lane)?.textContent||id);
      lane.hidden=index<0;
      lane.classList.toggle('is-collapsed',collapsed);
      if(body){if(!body.id)body.id=`gfLaneBody-${id}`;body.hidden=collapsed;}
      if(button){button.textContent=collapsed?'▸':'▾';button.setAttribute('aria-expanded',String(!collapsed));button.setAttribute('aria-label',`${name} ${collapsed?'ausklappen':'einklappen'}`);if(body)button.setAttribute('aria-controls',body.id);}
      qa('[data-gf-lane-move]',lane).forEach(move=>{
        const up=move.dataset.gfLaneMove==='up',blocked=index<0||(up?index===0:index===state.laneOrder.length-1);
        move.setAttribute('aria-label',`${name} nach ${up?'oben':'unten'}`);
        // Keep focus on the moved control even when it reaches an edge; the handler enforces the boundary.
        move.setAttribute('aria-disabled',String(blocked));
      });
    });
    if(focused&&workspace.contains(focused)&&!focused.closest('[hidden]')&&document.activeElement!==focused)focused.focus({preventScroll:true});
    if(reset)writeLaneLayout();
  }
  function moveLane(id,delta){const idx=state.laneOrder.indexOf(id),next=idx+delta;if(idx<0||next<0||next>=state.laneOrder.length)return;[state.laneOrder[idx],state.laneOrder[next]]=[state.laneOrder[next],state.laneOrder[idx]];writeLaneLayout();applyLaneLayout();if(document.activeElement?.closest(`[data-gf-lane="${id}"]`))document.activeElement.scrollIntoView({block:'nearest',inline:'nearest'});}
  function toggleLane(id){if(!state.laneOrder.includes(id))return;if(state.collapsed.has(id))state.collapsed.delete(id);else state.collapsed.add(id);writeLaneLayout();applyLaneLayout();if(!state.collapsed.has(id)){requestAnimationFrame(()=>{state.charts.power?.resize();state.charts.soc?.resize();if(state.comparison)Object.keys(state.charts).filter(k=>k.startsWith('compare')).forEach(k=>state.charts[k]?.resize());});}}
  function renderWorkspaceTitles(){const titles=INVESTIGATIONS[state.investigation]?.titles||INVESTIGATIONS.grid.titles;q('#gfPowerTitle').textContent=titles.power;q('#gfSocTitle').textContent=titles.soc;q('#gfStateTitle').textContent=titles.state;q('#gfPowerKicker').textContent=state.investigation==='control'?'Regelung':state.investigation==='storage'?'Speicher':'Leistung';q('#gfSocKicker').textContent='Speicher';q('#gfStateKicker').textContent='Controller';}
  function resetInspectorContext(){state.inspectorRequestSeq++;state.commandRequestSeq++;state.commandEventId=null;state.commandNeighbors=null;state.cursorMs=null;state.hoverMs=null;q('#gfInspectorTime').textContent='kein Punkt gewählt';q('#gfInspectorEmpty').hidden=false;q('#gfInspectorEmpty').textContent='Klicke in einen Graphen oder eine Zustandsspur. Alle Lanes bleiben dabei zeitlich synchron.';q('#gfInspectorContent').hidden=true;q('#gfCommandEmpty').hidden=false;q('#gfCommandContent').hidden=true;q('#gfCommandBadge').textContent='kein Command';destroyChart('command');}
  function setToolbarBusy(active,text='Ansicht wird geladen…'){const badge=q('#gfBusyBadge');if(badge){badge.hidden=!active;if(active)q('#gfBusyText').textContent=text;}}
  function setBusy(active,text='Ansicht wird geladen…'){setToolbarBusy(active,text);qa('[data-gf-lane]').forEach(lane=>{lane.classList.toggle('is-loading',active);const busy=q('.gf-lane-busy',lane);if(busy){busy.hidden=!active;const label=q('span:last-child',busy);if(label&&active)label.textContent=text;}});}
  function setLaneBusy(id,active,text='wird geladen…'){const lane=q(`[data-gf-lane="${id}"]`);if(!lane)return;lane.classList.toggle('is-loading',active);const busy=q('.gf-lane-busy',lane);if(busy){busy.hidden=!active;const label=q('span:last-child',busy);if(label&&active)label.textContent=text;}}
  function sameTimeline(a,b){if(!Array.isArray(a)||!Array.isArray(b)||a.length!==b.length)return false;if(!a.length)return true;for(let i=0;i<a.length;i++){if(Number(a[i])!==Number(b[i]))return false;}return true;}
  async function reloadFreeSelection(){if(state.investigation!=='free'||!state.overview){setBusy(false);return loadAll(true);}if(state.loading){state.reloadPending=true;return;}if(state.freeLoading){state.freeReloadPending=true;return;}const ids=selectedSeries(),loaded=state.overview.series||{},added=ids.filter(id=>!(id in loaded));if(!added.length){renderMainCharts();renderQuality();renderInvestigations();setToolbarBusy(false);setLaneBusy('power',false);setLaneBusy('soc',false);return;}state.freeLoading=true;const text=`${added.length} Datenreihe${added.length===1?'':'n'} wird nachgeladen…`;setToolbarBusy(true,text);setLaneBusy('power',true,text);setLaneBusy('soc',true,text);const range=currentRange(),params=new URLSearchParams({start_ms:String(Math.round(range.start)),end_ms:String(Math.round(range.end)),series:added.join(','),resolution:'auto',include_context:'false'}),evidenceResolution=range.end-range.start<=2*3600000?'highres':'1min';try{const [overview,coverage,evidence]=await Promise.all([api('/api/graph/v1/overview?'+params.toString(),30000),api('/api/graph/v1/coverage?series='+encodeURIComponent(added.join(',')),20000),api(`/api/graph/v1/evidence?start_ms=${Math.round(range.start)}&end_ms=${Math.round(range.end)}&resolution=${evidenceResolution}&series=${encodeURIComponent(added.join(','))}`,20000)]);if(!sameTimeline(state.overview.timestamps_ms||[],overview.timestamps_ms||[])){state.pendingLabel='Freies Lagebild wird vollständig synchronisiert…';await loadAll(true);return;}state.overview={...state.overview,series:{...(state.overview.series||{}),...(overview.series||{})}};state.coverage={...(state.coverage||{}),series:{...(state.coverage?.series||{}),...(coverage.series||{})}};state.evidence={...(state.evidence||{}),series:{...(state.evidence?.series||{}),...(evidence.series||{})}};renderMainCharts();renderQuality();renderInvestigations();q('#gfLoadBadge').textContent=`${state.overview.meta?.row_count||state.overview.timestamps_ms?.length||0} Punkte · ${state.overview.resolution||'—'} · inkrementell +${added.length}`;}catch(error){showNotice('Datenreihe konnte nicht inkrementell geladen werden: '+error.message,'bad');state.pendingLabel='Freies Lagebild wird vollständig geladen…';await loadAll(true);}finally{state.freeLoading=false;setToolbarBusy(false);setLaneBusy('power',false);setLaneBusy('soc',false);if(state.freeReloadPending){state.freeReloadPending=false;scheduleFreeReload();}}}
  function scheduleFreeReload(){clearTimeout(state.freeReloadTimer);setToolbarBusy(true,'Datenreihen werden geladen…');setLaneBusy('power',true,'Datenreihen werden geladen…');setLaneBusy('soc',true,'Datenreihen werden geladen…');state.freeReloadTimer=setTimeout(()=>{state.freeReloadTimer=null;reloadFreeSelection();},250);}

  function renderInvestigations(){qa('[data-gf-investigation]').forEach(button=>button.classList.toggle('is-active',button.dataset.gfInvestigation===state.investigation));q('#gfFreeSeries').hidden=state.investigation!=='free';q('#gfCarePanel').hidden=state.investigation!=='care';q('#gfCareInspector').hidden=state.investigation!=='care'||state.careSelected===null;q('#gfRangeBadge').textContent=`Zeitraum: ${rangeSummaryLabel()}`;q('#gfViewSummary').textContent=`${INVESTIGATIONS[state.investigation].label} · ${rangeSummaryLabel()}`;renderWorkspaceTitles();}
  function renderSeriesPicker(){const needle=q('#gfSeriesSearch').value.trim().toLowerCase(),chosen=state.selected;const rows=catalog().filter(item=>!needle||`${item.label} ${item.series_id}`.toLowerCase().includes(needle)).map(item=>`<label class="gf-series-option"><input type="checkbox" data-gf-series="${esc(item.series_id)}" ${chosen.has(item.series_id)?'checked':''}><span>${esc(item.label)}<small>${esc(item.series_id)} · ${esc(item.unit||'')}</small></span></label>`).join('');q('#gfSeriesList').innerHTML=rows||'<div class="gf-help">Keine passende Reihe.</div>';qa('[data-gf-series]').forEach(input=>input.addEventListener('change',()=>{if(input.checked)state.selected.add(input.dataset.gfSeries);else state.selected.delete(input.dataset.gfSeries);scheduleFreeReload();}));}

  function activeCursorMs(){return Number.isFinite(state.hoverMs)?state.hoverMs:state.cursorMs;}
  function adaptiveDetailWindow(range,ts){const start=Number(range?.start),end=Number(range?.end),cursor=Number(ts),span=end-start;if(!Number.isFinite(start)||!Number.isFinite(end)||!Number.isFinite(cursor)||span<=0)return null;const width=Math.min(MAX_DETAIL_HALF_MS*2,span*.5);if(!(width>0))return null;let left=cursor-width/2,right=cursor+width/2;if(left<start){right+=start-left;left=start;}if(right>end){left-=right-end;right=end;}left=Math.max(start,left);right=Math.min(end,right);return right>left?{start:left,end:right,width:right-left}:null;}
  function nearestIndex(values,target){if(!values?.length)return -1;let lo=0,hi=values.length-1;while(lo<hi){const mid=Math.floor((lo+hi)/2);if(Number(values[mid])<target)lo=mid+1;else hi=mid;}if(lo===0)return 0;const prev=lo-1;return Math.abs(Number(values[lo])-target)<Math.abs(Number(values[prev])-target)?lo:prev;}
  function evidenceGapAtSegments(segments,target){const ts=Number(target);if(!Number.isFinite(ts)||!Array.isArray(segments))return null;return segments.find(segment=>{const status=String(segment?.status||'UNKNOWN_EVIDENCE'),from=Number(segment?.from_ms),to=Number(segment?.to_ms);return status!=='AVAILABLE'&&Number.isFinite(from)&&Number.isFinite(to)&&ts>=from&&ts<=to;})||null;}
  function evidenceGapLabel(segment){const status=String(segment?.status||'UNKNOWN_EVIDENCE');return status==='GAP'?'Datenlücke':status==='NOT_INSTRUMENTED'?'Nicht instrumentiert':status==='PURGED_BY_RETENTION'?'Durch Retention entfernt':'Evidenz unklar';}
  function nearestDatasetPoint(dataset,target){if(evidenceGapAtSegments(dataset?.gfEvidenceSegments||[],target))return null;const points=dataset?.data||[];if(!points.length)return null;let lo=0,hi=points.length-1;while(lo<hi){const mid=Math.floor((lo+hi)/2);if(Number(points[mid].x)<target)lo=mid+1;else hi=mid;}const candidates=[points[lo],points[Math.max(0,lo-1)]].filter(Boolean).filter(p=>p.y!==null&&p.y!==undefined&&Number.isFinite(Number(p.y)));if(!candidates.length)return null;return candidates.sort((a,b)=>Math.abs(Number(a.x)-target)-Math.abs(Number(b.x)-target))[0];}

  const syncPlugin={
    id:'gfSyncOverlay',
    beforeDatasetsDraw(chart,_args,options){
      if(!options?.enabled||!chart.scales?.x)return;
      const range=currentRange(),selection=state.selectionDraft||state.selection;
      if(selection){
        const leftMs=Math.max(range.start,Math.min(selection.start,selection.end)),rightMs=Math.min(range.end,Math.max(selection.start,selection.end));
        if(rightMs>leftMs){const x1=chart.scales.x.getPixelForValue(leftMs),x2=chart.scales.x.getPixelForValue(rightMs),ctx=chart.ctx;ctx.save();ctx.fillStyle=css('--gf-selection-fill');ctx.fillRect(x1,chart.chartArea.top,x2-x1,chart.chartArea.bottom-chart.chartArea.top);ctx.restore();}
      }
    },
    afterDatasetsDraw(chart,_args,options){
      if(!options?.enabled||!chart.scales?.x)return;const ts=activeCursorMs();if(!Number.isFinite(ts))return;const x=chart.scales.x.getPixelForValue(ts);if(!Number.isFinite(x)||x<chart.chartArea.left||x>chart.chartArea.right)return;const ctx=chart.ctx;ctx.save();ctx.strokeStyle=css('--gf-cursor');ctx.lineWidth=1;ctx.globalAlpha=.8;ctx.beginPath();ctx.moveTo(x,chart.chartArea.top);ctx.lineTo(x,chart.chartArea.bottom);ctx.stroke();ctx.globalAlpha=1;for(const dataset of chart.data.datasets||[]){const point=nearestDatasetPoint(dataset,ts);if(!point)continue;const y=chart.scales.y.getPixelForValue(point.y);if(!Number.isFinite(y)||y<chart.chartArea.top||y>chart.chartArea.bottom)continue;ctx.fillStyle=dataset.borderColor||css('--gf-accent');ctx.beginPath();ctx.arc(x,y,3.4,0,Math.PI*2);ctx.fill();ctx.strokeStyle=css('--gf-panel');ctx.lineWidth=1.4;ctx.stroke();}ctx.restore();
    }
  };
  const compareCursorPlugin={
    id:'gfCompareCursor',
    afterDatasetsDraw(chart,_args,options){if(!options?.enabled||!chart.scales?.x)return;const meta=chart.$gfCompareMeta||{},ctx=chart.ctx;ctx.save();if(state.comparison?.kind==='episodes'&&chart.scales.x.min<=0&&chart.scales.x.max>=0){const zero=chart.scales.x.getPixelForValue(0);ctx.strokeStyle=css('--gf-series-target');ctx.lineWidth=1.2;ctx.globalAlpha=.65;ctx.setLineDash([4,4]);ctx.beginPath();ctx.moveTo(zero,chart.chartArea.top);ctx.lineTo(zero,chart.chartArea.bottom);ctx.stroke();}ctx.setLineDash([]);if(Number.isFinite(state.compareHoverRelMs)){const value=meta.domain==='absolute'?Number(meta.source?.range?.start||0)+state.compareHoverRelMs:state.compareHoverRelMs,x=chart.scales.x.getPixelForValue(value);if(Number.isFinite(x)&&x>=chart.chartArea.left&&x<=chart.chartArea.right){ctx.strokeStyle=css('--gf-cursor');ctx.lineWidth=1;ctx.globalAlpha=.82;ctx.beginPath();ctx.moveTo(x,chart.chartArea.top);ctx.lineTo(x,chart.chartArea.bottom);ctx.stroke();ctx.globalAlpha=1;for(const dataset of chart.data.datasets||[]){const point=nearestDatasetPoint(dataset,value);if(!point)continue;const y=chart.scales.y.getPixelForValue(point.y);if(!Number.isFinite(y)||y<chart.chartArea.top||y>chart.chartArea.bottom)continue;ctx.fillStyle=dataset.borderColor||css('--gf-accent');ctx.beginPath();ctx.arc(x,y,3,0,Math.PI*2);ctx.fill();ctx.strokeStyle=css('--gf-panel');ctx.lineWidth=1.2;ctx.stroke();}}}ctx.restore();}
  };
  const localCursorPlugin={id:'gfLocalCursor',afterDatasetsDraw(chart,_args,options){if(!options?.enabled||!chart.scales?.x)return;const ctx=chart.ctx;ctx.save();if(Number.isFinite(chart.$gfPublishMs)){const px=chart.scales.x.getPixelForValue(chart.$gfPublishMs);if(Number.isFinite(px)&&px>=chart.chartArea.left&&px<=chart.chartArea.right){ctx.strokeStyle=css('--gf-series-target');ctx.lineWidth=1.2;ctx.setLineDash([5,4]);ctx.globalAlpha=.9;ctx.beginPath();ctx.moveTo(px,chart.chartArea.top);ctx.lineTo(px,chart.chartArea.bottom);ctx.stroke();}}ctx.setLineDash([]);if(Number.isFinite(chart.$gfLocalCursorMs)){const x=chart.scales.x.getPixelForValue(chart.$gfLocalCursorMs);if(Number.isFinite(x)&&x>=chart.chartArea.left&&x<=chart.chartArea.right){ctx.strokeStyle=css('--gf-cursor');ctx.lineWidth=1;ctx.globalAlpha=.82;ctx.beginPath();ctx.moveTo(x,chart.chartArea.top);ctx.lineTo(x,chart.chartArea.bottom);ctx.stroke();}}ctx.restore();}};
  if(typeof window.Chart?.register === 'function')window.Chart.register(syncPlugin,compareCursorPlugin,localCursorPlugin);

  function destroyChart(key){if(state.charts[key]){state.charts[key].destroy();delete state.charts[key];}}
  function baseOptions(range,yTitle,pct=false,{sync=false,relative=false,legend=false}={}){
    return {
      animation:false,responsive:true,maintainAspectRatio:false,normalized:true,parsing:false,
      interaction:{mode:'nearest',intersect:false},
      plugins:{legend:{display:legend,labels:{color:css('--gf-muted'),boxWidth:14,boxHeight:2,font:{size:10}}},tooltip:{enabled:false},gfSyncOverlay:{enabled:sync},gfCompareCursor:{enabled:false},gfLocalCursor:{enabled:false}},
      scales:{
        x:{type:'linear',min:range.start,max:range.end,ticks:{color:css('--gf-muted'),maxRotation:0,maxTicksLimit:7,callback:value=>relative?`${Number(value)>=0?'+':''}${Math.round(Number(value)/60000)}m`:fmtShortTime(value)},grid:{color:css('--gf-grid')}},
        y:{min:pct?0:undefined,max:pct?100:undefined,title:{display:true,text:yTitle,color:css('--gf-muted')},ticks:{color:css('--gf-muted'),callback:pct?(value=>value+' %'):undefined},grid:{color:css('--gf-grid')}}
      }
    };
  }
  function gapAwareData(timestamps,values,evidence=[]){const data=(timestamps||[]).map((x,index)=>({x:Number(x),y:values?.[index]??null}));if(data.length<2||!Array.isArray(evidence)||!evidence.length)return data;const valid=data.filter(point=>Number.isFinite(point.x)&&point.y!==null&&point.y!==undefined&&Number.isFinite(Number(point.y)));if(valid.length<2)return data;const first=valid[0].x,last=valid[valid.length-1].x,breaks=[];for(const segment of evidence){const status=String(segment?.status||'UNKNOWN_EVIDENCE');if(status==='AVAILABLE')continue;const from=Number(segment?.from_ms),to=Number(segment?.to_ms);if(!Number.isFinite(from)||!Number.isFinite(to)||to<first||from>last)continue;const hasBefore=valid.some(point=>point.x<from),hasAfter=valid.some(point=>point.x>to);if(!hasBefore||!hasAfter)continue;const x=Math.max(from,first);if(!breaks.some(point=>point.x===x))breaks.push({x,y:null,gfEvidenceGap:status});}if(!breaks.length)return data;return [...data,...breaks].sort((a,b)=>a.x-b.x||(a.gfEvidenceGap?1:0)-(b.gfEvidenceGap?1:0));}
  function lineDataset(id,timestamps,values,options={}){const evidence=options.evidenceSegments||[],data=gapAwareData(timestamps,values,evidence);return {label:options.label||label(id),gfSeriesId:id,gfEvidenceSegments:evidence,data,borderColor:options.color||color(id),backgroundColor:'transparent',borderWidth:options.width||seriesWidth(id),pointRadius:0,pointHoverRadius:0,pointHitRadius:14,spanGaps:false,tension:0,borderDash:options.dash||seriesDash(id),stepped:options.stepped||false};}
  function hasValues(dataset){return (dataset?.data||[]).some(point=>point.y!==null&&point.y!==undefined&&Number.isFinite(Number(point.y)));}
  function renderLegend(target,datasets){q(target).innerHTML=(datasets||[]).filter(hasValues).map(dataset=>{const dash=Array.isArray(dataset.borderDash)&&dataset.borderDash.length?` stroke-dasharray="${esc(dataset.borderDash.join(' '))}"`:'';return `<span class="gf-legend-item"><svg class="gf-legend-line" viewBox="0 0 22 4" aria-hidden="true"><line x1="1" y1="2" x2="21" y2="2" stroke="${esc(dataset.borderColor)}" stroke-width="2"${dash}/></svg>${esc(dataset.label)}</span>`;}).join('');}
  function renderChart(key,canvasId,emptyId,datasets,options,{main=false}={}){const usable=(datasets||[]).filter(hasValues),canvas=q(canvasId),empty=emptyId?q(emptyId):null;if(canvas)canvas.hidden=!usable.length;if(empty)empty.hidden=!!usable.length;destroyChart(key);if(!usable.length||!canvas)return;state.charts[key]=new Chart(canvas.getContext('2d'),{type:'line',data:{datasets:usable},options});if(main)bindMainCanvasInteractions(canvas,key);}

  function configStepDatasets(rows,range){const defs=[['max_soc','Max-SOC','--gf-series-threshold',[6,5]],['reserve_soc','Nachtreserve','--gf-series-reserve',[5,5]],['min_soc','Min-SOC','--gf-series-threshold',[3,4]]],ordered=(rows||[]).slice().sort((a,b)=>Number(a.effective_from_ms)-Number(b.effective_from_ms));return defs.map(([key,name,colorVar,dash])=>{const points=[];for(let index=0;index<ordered.length;index++){const row=ordered[index],start=Math.max(range.start,Number(row.effective_from_ms||range.start)),end=Math.min(range.end,index+1<ordered.length?Number(ordered[index+1].effective_from_ms):range.end),value=row.known===0?null:row[key];if(end<range.start||start>range.end)continue;points.push({x:start,y:value==null?null:Number(value)},{x:end,y:value==null?null:Number(value)});}return {label:name,data:points,borderColor:css(colorVar),backgroundColor:'transparent',borderWidth:1,pointRadius:0,pointHitRadius:8,borderDash:dash,spanGaps:false,tension:0,stepped:'after'};});}

  function renderMainCharts(){const payload=state.overview;if(!payload)return;const range=currentRange(),timestamps=payload.timestamps_ms||[],series=payload.series||{};const power=selectedPower().map(id=>lineDataset(id,timestamps,series[id]||[],{evidenceSegments:evidenceSegments(id)}));renderLegend('#gfPowerLegend',power);renderChart('power','#gfPowerChart','#gfPowerEmpty',power,baseOptions(range,'Leistung / Ziel (W)',false,{sync:true}),{main:true});const soc=selectedSoc().map(id=>lineDataset(id,timestamps,series[id]||[],{evidenceSegments:evidenceSegments(id)})),thresholds=configStepDatasets(payload.config_timeline||[],range);renderLegend('#gfSocLegend',[...soc,...thresholds]);renderChart('soc','#gfSocChart','#gfSocEmpty',[...soc,...thresholds],baseOptions(range,'SOC (%)',true,{sync:true}),{main:true});renderStateTimeline(payload,range);redrawSynchronizedOverlays();}

  function intervalRows(payload,kind){return (payload.intervals?.items||[]).filter(item=>item.kind===kind);}
  function activeStateAt(payload,kind,ts){const rows=intervalRows(payload,kind).filter(row=>Number(row.start_ms)<=ts&&(row.end_ms==null||Number(row.end_ms)>=ts));return rows.length?rows[rows.length-1].value_code:null;}
  function stateTrackHtml(payload,kind,name,klass,range,{mini=false}={}){const segments=intervalRows(payload,kind).map(item=>{const start=Math.max(range.start,Number(item.start_ms)),end=Math.min(range.end,Number(item.end_ms??range.end));if(end<=start)return '';const left=(start-range.start)/(range.end-range.start)*100,width=(end-start)/(range.end-range.start)*100;return `<span class="gf-state-segment ${klass}${mini?' mini':''}" title="${esc(item.value_code)}" aria-label="${esc(name)}: ${esc(item.value_code)}" style="left:${left}%;width:${Math.max(width,mini?.5:.15)}%">${esc(item.value_code)}</span>`;}).join('');return `<div class="gf-state-row${mini?' gf-state-row-mini':''}"><div class="gf-state-label">${name}</div><div class="gf-state-track">${segments}${mini?'<span class="gf-mini-center" aria-hidden="true"></span>':'<span class="gf-state-detail-window" data-gf-state-detail-window hidden></span><span class="gf-state-selection" data-gf-state-selection hidden></span><span class="gf-state-cursor" data-gf-state-cursor hidden></span>'}</div></div>`;}
  function stateAxisHtml(range){const count=5,ticks=Array.from({length:count},(_,index)=>{const ratio=index/(count-1),ts=range.start+(range.end-range.start)*ratio;return `<span style="left:${ratio*100}%">${esc(fmtShortTime(ts))}</span>`;}).join('');return `<div class="gf-state-axis-row" aria-label="Zeitachse Zustände und Ereignisse"><div></div><div class="gf-state-axis">${ticks}</div></div>`;}
  function renderStateTimeline(payload,range){const root=q('#gfStateTimeline'),kinds=[['OPERATING_MODE','Modus','mode'],['CONTROL_INTENT','Intent','intent'],['CONTROL_REASON','Grund','reason']],eventItems=(payload.command_events?.items||[]).filter(item=>item.event_type==='PUBLISHED');const stateRows=kinds.map(([kind,name,klass])=>{const base=stateTrackHtml(payload,kind,name,klass,range);return base.replaceAll('class="gf-state-segment ',`data-gf-state-ts="${range.start}" class="gf-state-segment `);}).join('');const commandMarkers=eventItems.map(event=>{const ts=Number(event.ts_ms);if(ts<range.start||ts>range.end)return '';const left=(ts-range.start)/(range.end-range.start)*100;return `<button type="button" class="gf-event-marker" data-gf-command-event="${esc(event.event_id)}" data-gf-state-ts="${ts}" style="left:${left}%" aria-label="Publish ${esc(event.event_id)}"></button>`;}).join('');const commandRow=`<div class="gf-state-row gf-command-row"><div class="gf-state-label">Commands</div><div class="gf-state-track">${commandMarkers}<span class="gf-state-selection" data-gf-state-selection hidden></span><span class="gf-state-cursor" data-gf-state-cursor hidden></span></div></div>`;root.innerHTML=stateRows+commandRow+stateAxisHtml(range);qa('[data-gf-command-event]').forEach(element=>element.addEventListener('click',()=>{const ts=Number(element.dataset.gfStateTs);if(Number.isFinite(ts))selectCursor(ts);const eventId=Number(element.dataset.gfCommandEvent);if(Number.isFinite(eventId)&&eventId>0)loadCommand(eventId);}));qa('.gf-state-segment',root).forEach(element=>element.addEventListener('click',event=>{event.preventDefault();const track=element.closest('.gf-state-track'),rect=track?.getBoundingClientRect();if(!rect)return;const pointerX=event.clientX||rect.left;const ts=range.start+(pointerX-rect.left)/rect.width*(range.end-range.start);selectCursor(clamp(ts,range.start,range.end));}));bindStateHover(root);updateStateOverlays();}
  function renderStateMagnifier(ts){const panel=q('#gfStateHoverPanel'),root=q('#gfStateMagnifier'),payload=state.overview;if(!panel||!root)return;panel.hidden=false;if(!payload||!Number.isFinite(ts)){root.innerHTML='<div class="gf-state-magnifier-title"><strong>Detailausschnitt</strong><span>Zoom um den Cursor</span></div><div class="gf-state-magnifier-empty">Cursor über Leistung, SOC oder Zustände bewegen.</div>';return;}const mini=adaptiveDetailWindow(currentRange(),ts);if(!mini)return;root.innerHTML=`<div class="gf-state-magnifier-title"><strong>Detailausschnitt</strong><span>${esc(fmtShortTime(mini.start))} – ${esc(fmtShortTime(mini.end))}</span></div>${stateTrackHtml(payload,'OPERATING_MODE','Modus','mode',mini,{mini:true})}${stateTrackHtml(payload,'CONTROL_INTENT','Intent','intent',mini,{mini:true})}${stateTrackHtml(payload,'CONTROL_REASON','Grund','reason',mini,{mini:true})}`;}


  function redrawSynchronizedOverlays(){['power','soc'].forEach(key=>state.charts[key]?.draw());updateStateOverlays();updateCursorCards();}
  function updateStateOverlays(){const range=currentRange(),ts=activeCursorMs(),selection=state.selectionDraft||state.selection;qa('[data-gf-state-cursor]').forEach(element=>{if(!Number.isFinite(ts)||ts<range.start||ts>range.end){element.hidden=true;return;}element.hidden=false;element.style.left=((ts-range.start)/(range.end-range.start)*100)+'%';});qa('[data-gf-state-detail-window]').forEach(element=>{const detail=Number.isFinite(ts)&&ts>=range.start&&ts<=range.end?adaptiveDetailWindow(range,ts):null;if(!detail){element.hidden=true;return;}element.hidden=false;element.style.left=((detail.start-range.start)/(range.end-range.start)*100)+'%';element.style.width=((detail.end-detail.start)/(range.end-range.start)*100)+'%';});qa('[data-gf-state-selection]').forEach(element=>{if(!selection){element.hidden=true;return;}const start=Math.max(range.start,Math.min(selection.start,selection.end)),end=Math.min(range.end,Math.max(selection.start,selection.end));if(end<=start){element.hidden=true;return;}element.hidden=false;element.style.left=((start-range.start)/(range.end-range.start)*100)+'%';element.style.width=((end-start)/(range.end-range.start)*100)+'%';});}

  function chartTimeFromPointer(chart,event){if(!chart?.scales?.x)return null;const rect=chart.canvas.getBoundingClientRect(),x=(event.clientX-rect.left)*(chart.width/rect.width),value=chart.scales.x.getValueForPixel(x);return Number.isFinite(value)?clamp(value,currentRange().start,currentRange().end):null;}
  function chartYRatioFromPointer(chart,event){if(!chart?.chartArea)return null;const rect=chart.canvas.getBoundingClientRect(),y=(event.clientY-rect.top)*(chart.height/rect.height),top=chart.chartArea.top,bottom=chart.chartArea.bottom;if(!Number.isFinite(y)||!(bottom>top))return null;return clamp((y-top)/(bottom-top),0,1);}
  function cancelSelectionDrag(pointerId=null){
    if(!state.drag||(pointerId!==null&&state.drag.pointerId!==pointerId))return;
    const drag=state.drag;state.drag=null;state.selectionDraft=null;
    if(drag.canvas?.hasPointerCapture?.(drag.pointerId))drag.canvas.releasePointerCapture(drag.pointerId);
    redrawSynchronizedOverlays();
  }
  function bindMainCanvasInteractions(canvas,key){
    if(canvas.dataset.gfInteractionBound)return;canvas.dataset.gfInteractionBound='1';
    canvas.addEventListener('pointermove',event=>{
      const chart=state.charts[key],ts=chartTimeFromPointer(chart,event);
      if(!Number.isFinite(ts))return;
      if(state.selectionMode){
        if(state.drag?.pointerId===event.pointerId){state.selectionDraft={start:state.drag.startMs,end:ts};redrawSynchronizedOverlays();}
        return; // No floating cards while selecting, including before pointerdown.
      }
      setHoverMsAt(ts,chartYRatioFromPointer(chart,event));
    });
    canvas.addEventListener('pointerleave',()=>{if(!state.drag)clearHover();});
    canvas.addEventListener('pointerdown',event=>{
      if(!state.selectionMode||event.button>0||state.drag)return;
      const chart=state.charts[key],ts=chartTimeFromPointer(chart,event);
      if(!Number.isFinite(ts))return;
      event.preventDefault();
      state.drag={pointerId:event.pointerId,startMs:ts,startX:event.clientX,canvas};
      canvas.setPointerCapture?.(event.pointerId);
      state.selectionDraft={start:ts,end:ts};redrawSynchronizedOverlays();
    });
    canvas.addEventListener('pointerup',event=>{
      if(state.selectionMode&&state.drag?.pointerId===event.pointerId){
        const chart=state.charts[key],drag=state.drag,ts=chartTimeFromPointer(chart,event)??drag.startMs;
        const wide=Math.abs(event.clientX-drag.startX)>=8;
        state.drag=null;state.selectionDraft=null;
        if(canvas.hasPointerCapture?.(event.pointerId))canvas.releasePointerCapture(event.pointerId);
        if(wide){state.selection={start:Math.min(drag.startMs,ts),end:Math.max(drag.startMs,ts)};renderSelectionBar();}
        else selectCursor(ts);
        redrawSynchronizedOverlays();return;
      }
      if(!state.selectionMode){const chart=state.charts[key],ts=chartTimeFromPointer(chart,event);if(Number.isFinite(ts))selectCursor(ts);}
    });
    canvas.addEventListener('pointercancel',event=>cancelSelectionDrag(event.pointerId));
    canvas.addEventListener('lostpointercapture',event=>cancelSelectionDrag(event.pointerId));
  }
  function bindStateHover(root){root.onpointermove=event=>{if(state.selectionMode)return;const track=event.target.closest('.gf-state-track')||q('.gf-state-track',root);if(!track)return;const rect=track.getBoundingClientRect();if(event.clientX<rect.left||event.clientX>rect.right)return;const range=currentRange(),ts=range.start+(event.clientX-rect.left)/rect.width*(range.end-range.start);setHoverMsAt(ts,.5);};root.onpointerleave=()=>clearHover();}
  function setHoverMs(ts){setHoverMsAt(ts,null);}
  function setHoverMsAt(ts,yRatio=null){if(state.selectionMode||state.drag||!Number.isFinite(ts))return;state.hoverMs=Math.round(ts);if(Number.isFinite(yRatio))state.hoverYRatio=clamp(Number(yRatio),0,1);if(state.hoverFrame)return;state.hoverFrame=requestAnimationFrame(()=>{state.hoverFrame=null;redrawSynchronizedOverlays();});}
  function clearHover(){state.hoverMs=null;state.hoverYRatio=null;redrawSynchronizedOverlays();}

  function configAt(ts){const rows=(state.overview?.config_timeline||[]).slice().sort((a,b)=>Number(a.effective_from_ms)-Number(b.effective_from_ms));let current=null;for(const row of rows){if(Number(row.effective_from_ms)<=ts)current=row;else break;}return current;}
  function historicalCareRows(config){
    // A legacy unknown row is never reconstructed from current Settings.
    const known=config&&[true,1,'1'].includes(config.known);
    const enabled=known&&config.care_enabled!=null?(Number(config.care_enabled)===1?'aktiviert':Number(config.care_enabled)===0?'deaktiviert':'unbekannt'):'unbekannt';
    const seasonDate=value=>{if(typeof value!=='string'||!/^\d{2}-\d{2}$/.test(value))return '—';const [month,day]=value.split('-').map(Number);return month>=1&&month<=12&&day>=1&&day<=31?`${String(day).padStart(2,'0')}.${String(month).padStart(2,'0')}.`:'—';};
    const rawSeason=known&&config.care_start!=null&&config.care_end!=null;
    const season=rawSeason?`${seasonDate(config.care_start)} – ${seasonDate(config.care_end)}`:'—';
    const pct=value=>known&&value!=null&&Number.isFinite(Number(value))?fmtValue(value,'%'):'—';
    const capKnown=known&&[true,1,'1'].includes(config.care_grid_cap_known);
    const cap=capKnown?(config.care_grid_cap_w==null?'kein Cap hinterlegt':fmtValue(config.care_grid_cap_w,'W')):'— (historisch unbekannt)';
    const rows=[['Care-Aktivierung',enabled],['Care-Saison',season],['Schutzreserve R',pct(config?.care_r)],['Netzpflege N',pct(config?.care_n)],['Notladung E',pct(config?.care_e)],['Netzlade-Cap',cap]];
    if(known&&config.source)rows.push(['Config-Herkunft',config.source]);
    return rows;
  }
  function seriesEvidenceGapAt(id,ts){return evidenceGapAtSegments(evidenceSegments(id),ts);}
  function commonEvidenceGapAt(ids,ts){const unique=Array.from(new Set((ids||[]).filter(Boolean)));if(!unique.length)return null;const gaps=unique.map(id=>seriesEvidenceGapAt(id,ts));if(gaps.some(gap=>!gap))return null;const statuses=Array.from(new Set(gaps.map(gap=>String(gap.status||'UNKNOWN_EVIDENCE'))));return {status:statuses.length===1?statuses[0]:'UNKNOWN_EVIDENCE',from_ms:Math.max(...gaps.map(gap=>Number(gap.from_ms))),to_ms:Math.min(...gaps.map(gap=>Number(gap.to_ms))),series:unique};}
  function cursorRows(ids,index,ts){const series=state.overview?.series||{};return ids.map(id=>({id,value:series[id]?.[index],gap:seriesEvidenceGapAt(id,ts)})).filter(item=>!item.gap&&item.value!==null&&item.value!==undefined&&Number.isFinite(Number(item.value)));}
  function cursorCardHtml(ts,rows,extraRows=[]){return `<strong>${esc(fmtTime(ts))}</strong>${rows.map(item=>`<div class="gf-cursor-row"><span><i style="background:${esc(color(item.id))}"></i>${esc(label(item.id))}</span><b>${esc(fmtValue(item.value,unit(item.id)))}</b></div>`).join('')}${extraRows.map(([name,value])=>`<div class="gf-cursor-row"><span>${esc(name)}</span><b>${esc(value)}</b></div>`).join('')}`;}
  function cursorGapHtml(ts,gap){return cursorCardHtml(ts,[],[['Evidence',evidenceGapLabel(gap)],['Messwert','—']]);}
  function clearInlineCursorCards(){qa('[data-gf-cursor-inline]').forEach(el=>{el.hidden=true;el.innerHTML='';});}
  function placeChartCard(card,chart,ts,{top=10,gap=CURSOR_CARD_GAP_PX}={}){
    if(!card||!chart)return;
    const x=chart.scales.x.getPixelForValue(ts),margin=8;
    const rect=card.getBoundingClientRect(),width=rect.width||240,height=rect.height||80;
    const inline=q(`#${card.id.replace('CursorCard','CursorInline')}`);
    const rightFits=x+gap+width<=chart.width-margin;
    const leftFits=x-gap-width>=margin;
    const dock=matchMedia('(max-width:760px)').matches||(!rightFits&&!leftFits);
    if(dock&&inline){card.hidden=true;inline.innerHTML=card.innerHTML;inline.hidden=false;return;}
    if(inline){inline.hidden=true;inline.innerHTML='';}
    const side=rightFits||!leftFits?'right':'left',left=side==='right'?x+gap:x-gap-width;
    let resolvedTop=top;
    if(Number.isFinite(state.hoverYRatio)&&chart.chartArea){const center=chart.chartArea.top+state.hoverYRatio*(chart.chartArea.bottom-chart.chartArea.top);resolvedTop=clamp(center-height/2,margin,Math.max(margin,chart.height-height-margin));}
    card.hidden=false;card.dataset.gfSide=side;card.style.left=`${left}px`;card.style.top=`${resolvedTop}px`;
  }
  function primaryLimitRows(item,{details=false}={}){
    const v=item||{},low=v.minimum,high=v.maximum;
    const fmt=entry=>entry?.value_percent==null?'—':fmtValue(entry.value_percent,'%');
    const rows=[['Primärspeicher · Entladeboden',fmt(low)],['Primärspeicher · Anzeige-Max',fmt(high)]];
    if(details){rows.push(['Entladeboden · Quelle / ab',low?`Modbus · ${fmtTime(low.observed_from_ms)}`:'nicht historisiert'],['Anzeige-Max · Quelle / ab',high?`Anzeige-Konfiguration · ${fmtTime(high.observed_from_ms)}`:'nicht historisiert']);}
    if(v.sample_epoch_ms!=null)rows.push(['Primärgrenzen · Messzeit',fmtTime(v.sample_epoch_ms)]);
    return rows;
  }
  function updateCursorCards(){const ts=activeCursorMs(),payload=state.overview,timestamps=payload?.timestamps_ms||[];const cards=[q('#gfPowerCursorCard'),q('#gfSocCursorCard'),q('#gfStateCursorCard')];if(state.selectionMode||state.drag||!Number.isFinite(ts)||!timestamps.length){cards.forEach(card=>{if(card)card.hidden=true;});clearInlineCursorCards();renderStateMagnifier(null);return;}clearInlineCursorCards();const powerIds=selectedPower(),socIds=selectedSoc(),powerGap=commonEvidenceGapAt(powerIds,ts),socGap=commonEvidenceGapAt(socIds,ts),allGap=commonEvidenceGapAt([...powerIds,...socIds],ts),index=nearestIndex(timestamps,ts),actual=Number(timestamps[index]);const powerRows=cursorRows(powerIds,index,ts),socRows=cursorRows(socIds,index,ts);const cfg=configAt(actual),thresholdRows=cfg?[['Grenzen',`Min ${fmtValue(cfg.min_soc,'%')} · Max ${fmtValue(cfg.max_soc,'%')} · Reserve ${fmtValue(cfg.reserve_soc,'%')}`]]:[];if(socIds.includes('primary_soc_percent')&&!seriesEvidenceGapAt('primary_soc_percent',ts)){const h=payload.primary_limits||{};thresholdRows.push(...primaryLimitRows({minimum:h.limits?.MIN?.[index],maximum:h.limits?.MAX?.[index],sample_epoch_ms:h.sample_timestamps_ms?.[index]}));}const powerCard=q('#gfPowerCursorCard'),socCard=q('#gfSocCursorCard'),stateCard=q('#gfStateCursorCard');if(powerGap&&state.charts.power){powerCard.innerHTML=cursorGapHtml(ts,powerGap);powerCard.hidden=false;placeChartCard(powerCard,state.charts.power,ts);}else if(powerRows.length&&state.charts.power){powerCard.innerHTML=cursorCardHtml(actual,powerRows);powerCard.hidden=false;placeChartCard(powerCard,state.charts.power,actual);}else powerCard.hidden=true;if(socGap&&state.charts.soc){socCard.innerHTML=cursorGapHtml(ts,socGap);socCard.hidden=false;placeChartCard(socCard,state.charts.soc,ts);}else if(socRows.length&&state.charts.soc){socCard.innerHTML=cursorCardHtml(actual,socRows,thresholdRows);socCard.hidden=false;placeChartCard(socCard,state.charts.soc,actual);}else socCard.hidden=true;if(allGap){stateCard.innerHTML=cursorGapHtml(ts,allGap);stateCard.hidden=false;renderStateMagnifier(null);return;}const states=[['Modus',activeStateAt(payload,'OPERATING_MODE',actual)||'—'],['Intent',activeStateAt(payload,'CONTROL_INTENT',actual)||'—'],['Grund',activeStateAt(payload,'CONTROL_REASON',actual)||'—']];stateCard.innerHTML=cursorCardHtml(actual,[],states);stateCard.hidden=false;renderStateMagnifier(actual);}

  function setSelectionMode(enabled){
    const next=Boolean(enabled);
    if(state.drag)cancelSelectionDrag();
    state.selectionMode=next;
    state.hoverMs=null;state.hoverYRatio=null;
    q('#gfSelectMode').classList.toggle('is-active',next);
    q('#gfSelectMode').setAttribute('aria-pressed',String(next));
    q('.gf-page').classList.toggle('gf-selection-mode',next);
    redrawSynchronizedOverlays();
  }
  function renderSelectionBar(){const bar=q('#gfSelectionBar');if(!state.selection){bar.hidden=true;return;}bar.hidden=false;q('#gfSelectionSummary').textContent=`${fmtTime(state.selection.start)} – ${fmtTime(state.selection.end)} · ${fmtDuration(state.selection.end-state.selection.start)}`;}
  function clearSelection(){state.selection=null;state.selectionDraft=null;renderSelectionBar();redrawSynchronizedOverlays();}
  function zoomSelection(){if(!state.selection)return;setCustomRange(state.selection.start,state.selection.end,'Auswahl');q('#gfCustomRange').hidden=true;loadAll(true);}
  function compareSelection(){if(!state.selection)return;const duration=state.selection.end-state.selection.start;state.comparisonKind='periods';renderComparisonMode();q('#gfPeriodAFrom').value=localDateTimeValue(state.selection.start);q('#gfPeriodATo').value=localDateTimeValue(state.selection.end);q('#gfPeriodBFrom').value=localDateTimeValue(state.selection.start-DAY_MS);q('#gfPeriodBTo').value=localDateTimeValue(state.selection.start-DAY_MS+duration);q('#gfComparisonArea').scrollIntoView({behavior:'smooth',block:'start'});}

  function coverageEntry(id){return state.coverage?.series?.[id]||{};}
  function evidenceSegments(id){const value=state.evidence?.series?.[id];return Array.isArray(value)?value:[];}
  function evidenceSummary(id){const segments=evidenceSegments(id),durationBy={};for(const segment of segments){const status=String(segment.status||'UNKNOWN_EVIDENCE'),duration=Math.max(0,Number(segment.to_ms)-Number(segment.from_ms)+1);durationBy[status]=(durationBy[status]||0)+duration;}const parts=[];if(durationBy.GAP)parts.push(`Lücke ${fmtDuration(durationBy.GAP)}`);if(durationBy.NOT_INSTRUMENTED)parts.push(`nicht instrumentiert ${fmtDuration(durationBy.NOT_INSTRUMENTED)}`);if(durationBy.PURGED_BY_RETENTION)parts.push(`Retention ${fmtDuration(durationBy.PURGED_BY_RETENTION)}`);if(durationBy.UNKNOWN_EVIDENCE)parts.push(`unklar ${fmtDuration(durationBy.UNKNOWN_EVIDENCE)}`);if(!parts.length&&durationBy.AVAILABLE)return {label:'vollständig',klass:'ok',details:'Evidence: AVAILABLE'};if(parts.length)return {label:parts.join(' · '),klass:'warn',details:`Evidence-Segmente: ${segments.length}`};return {label:'kein Evidenznachweis',klass:'neutral',details:'Keine Evidence-Segmente im sichtbaren Zeitraum'};}
  function evidenceGroups(ids){const map=new Map();for(const id of ids){for(const segment of evidenceSegments(id)){const status=String(segment.status||'UNKNOWN_EVIDENCE');if(status==='AVAILABLE')continue;const from=Math.round(Number(segment.from_ms)),to=Math.round(Number(segment.to_ms));const key=`${status}:${from}:${to}`;if(!map.has(key))map.set(key,{status,from_ms:from,to_ms:to,series:[]});map.get(key).series.push(id);}}return Array.from(map.values()).sort((a,b)=>a.from_ms-b.from_ms);}
  function evidenceGroupLabel(group){const duration=Math.max(0,group.to_ms-group.from_ms+1),status=group.status==='GAP'?'Datenlücke':group.status==='NOT_INSTRUMENTED'?'Nicht instrumentiert':group.status==='PURGED_BY_RETENTION'?'Retention':'Unklare Evidenz';return `${status} · ${fmtDuration(duration)}`;}
  function renderQuality(){const ids=selectedSeries();let available=0;const groups=evidenceGroups(ids);const affected=new Map();groups.forEach((group,index)=>group.series.forEach(id=>{if(!affected.has(id))affected.set(id,[]);affected.get(id).push(index);}));const rows=ids.map(id=>{const coverage=coverageEntry(id),has=Boolean(coverage.available||coverage.from_ms!=null||evidenceSegments(id).some(segment=>segment.status==='AVAILABLE')),refs=affected.get(id)||[];if(has)available++;const pill=refs.length?`betroffen von ${refs.length} Hinweis${refs.length===1?'':'en'}`:'vollständig';return `<div class="gf-quality-item"><div class="gf-quality-top"><strong>${esc(label(id))}</strong><span class="gf-quality-pill ${refs.length?'warn':'ok'}">${esc(pill)}</span></div><div>${has?'Coverage vorhanden':'Keine Werte im Bestand'} · Evidence-Segmente: ${evidenceSegments(id).length}</div></div>`;}).join('');q('#gfQualityContent').innerHTML=rows||'<div class="gf-context-empty">Keine Reihen gewählt.</div>';q('#gfQualitySummary').innerHTML=groups.length?groups.map((group,index)=>`<button type="button" class="gf-quality-group" data-gf-quality-group="${index}"><strong>${esc(evidenceGroupLabel(group))}</strong><span>${esc(fmtTime(group.from_ms))} – ${esc(fmtTime(group.to_ms))} · betrifft ${group.series.length}/${ids.length} Reihen · betroffen: ${esc(group.series.map(label).join(', '))}</span></button>`).join(''):'<div class="gf-quality-ok">Keine Datenlücken oder Instrumentierungshinweise im sichtbaren Zeitraum.</div>';let summaryText=`${available}/${ids.length} Reihen verfügbar`;if(groups.length===1&&groups[0].status==='GAP'&&groups[0].series.length===ids.length)summaryText+=` · 1 gemeinsame Datenlücke · ${fmtDuration(groups[0].to_ms-groups[0].from_ms+1)}`;else if(groups.length)summaryText+=` · ${groups.length} Hinweis${groups.length===1?'':'e'}`;q('#gfCoverageSummary').innerHTML=`<button type="button" class="gf-badge gf-quality-open ${groups.length?'warn':'ok'}" data-gf-open-quality>${esc(summaryText)}</button>`;q('[data-gf-open-quality]')?.addEventListener('click',()=>openContext('quality',true));}

  function kvRows(rows){return rows.map(([name,value])=>`<div class="gf-kv"><span>${esc(name)}</span><b>${esc(value)}</b></div>`).join('');}
  // Historical command truth is independent of the requested target and of
  // the sample's current controller assessment. Zero is a valid local value.
  function localIssuedPower(truth,event){
    const rec=truth?.receipt;
    if(truth?.status!=='BOUND_LOCAL_ACCEPTED'||!truth.dispatch_session_id||
       !Number.isSafeInteger(truth.dispatch_sequence_id)||!Number.isSafeInteger(event?.publish_event_id)||
       rec?.event_id!==event.publish_event_id||rec?.dispatch_sequence_id!==truth.dispatch_sequence_id||
       !Array.isArray(rec.receipts)||!rec.receipts.some(r=>r?.attempted===true&&r.status==='LOCAL_ACCEPTED'&&['input_limit','output_limit'].includes(r.field))||
       rec.receipts.some(r=>['LOCAL_REJECTED','OUTCOME_UNKNOWN'].includes(r?.status))||
       !Number.isFinite(truth.issued_target_w)||rec.signed_issued_w!==truth.issued_target_w)return null;
    return truth.issued_target_w;
  }
  function commandTruthRows(truth,event={}){
    const watts=v=>typeof v==='number'&&Number.isFinite(v)?`${(v===0?0:v).toLocaleString('de-DE',{maximumFractionDigits:1})} W`:'Nicht nachgewiesen';
    const status=truth?.status||'LEGACY_UNBOUND',rec=truth?.receipt;
    const local=localIssuedPower(truth,event);
    const bound=Boolean(truth?.dispatch_session_id&&Number.isSafeInteger(truth.dispatch_sequence_id)&&
      Number.isSafeInteger(event.publish_event_id)&&rec?.event_id===event.publish_event_id&&rec?.dispatch_sequence_id===truth.dispatch_sequence_id&&
      Array.isArray(rec.receipts)&&rec.receipts.length&&['BOUND_LOCAL_ACCEPTED','BOUND_LOCAL_PARTIAL'].includes(status));
    const qualification=status==='LEGACY_UNBOUND'?'Altdaten: tatsächliche Ausgabe nicht rekonstruierbar':
      bound?(status==='BOUND_LOCAL_PARTIAL'?'Teiloperation / lokales Ergebnis unvollständig':'Lokal angenommene Operation belegt'):'Keine vollständig gebundene Dispatch-Evidenz';
    const rows=[['Gewünschtes Ziel',watts(truth?.desired_target_w??event.desired_target_w)],['Lokal ausgegeben',watts(local)],['Dispatch-Evidenz',qualification],
      ['Zeitbezug',truth?.timestamp_kind==='PUBLISH_EPOCH'?'Aufgezeichneter Publish-Zeitpunkt':truth?.timestamp_kind==='MEASUREMENT_ANCHOR'?'Messzeitanker – kein exakter Publish-Zeitpunkt':'Historischer Zeitbezug nicht qualifiziert'],
      ['Geräte-ACK','Nicht nachgewiesen']];
    if(!bound)return rows;
    rows.push(['Dispatch-Sequenz',String(truth.dispatch_sequence_id)]);
    const fields={input_limit:'Ladelimit',output_limit:'Entladelimit',smart_mode:'SmartMode',ac_mode:'AC-Modus'};
    const statuses={LOCAL_ACCEPTED:'lokal angenommen',LOCAL_REJECTED:'lokal abgelehnt',OUTCOME_UNKNOWN:'Ergebnis unbekannt',SUPPRESSED_IDENTICAL_LOCAL:'identisch, nicht gesendet',SUPPRESSED_MIN_DELTA:'unter Mindeständerung, nicht gesendet'};
    rec.receipts.forEach((r,i)=>rows.push([`Payload ${i+1}`,`${fields[r?.field]||'Property'}: ${typeof r?.value==='number'?watts(r.value):String(r?.value??'—')} · ${statuses[r?.status]||'Ergebnis unbekannt'}`]));
    const observations=(Array.isArray(truth.observations)?truth.observations:[]).filter(o=>o?.historical_observation===true&&o.device_ack===false&&o.event_id===event.publish_event_id&&o.dispatch_sequence_id===truth.dispatch_sequence_id&&local!==null&&o.issued_target_w===local);
    const observationStatus=v=>v==='OBSERVED_MATCH'?'Übereinstimmung beobachtet':v==='OBSERVED_DIFFERENT'?'Abweichung beobachtet':v==='PENDING'?'ausstehend':'nicht auswertbar';
    rows.push(['Beobachtungsumfang',truth.observations_truncated?'unvollständig (begrenzte Evidenzabfrage)':observations.length?`${observations.length} historische Beobachtung(en)`:'Keine qualifizierte Ereignisbeobachtung']);
    observations.forEach((o,i)=>{
      const n=i+1,scope=o.readback_scope==='NEUTRALIZATION_LIMITS_ONLY'?'beide Limits (kein zukünftiger Modusnachweis)':o.readback_scope==='FULL_ISSUED_STATE'?'ausgegebener Zustand':'kein qualifizierter Registerumfang';
      rows.push([`Readback ${n}`,`${observationStatus(o.readback)} · ${scope}`]);
      if(['OBSERVED_MATCH','OBSERVED_DIFFERENT'].includes(o.readback))rows.push([`Register ${n}`,`Input ${watts(o.readback_input_limit_w)} · Output ${watts(o.readback_output_limit_w)}`]);
      if(['OBSERVED_MATCH','OBSERVED_DIFFERENT'].includes(o.physical_tracking)&&Number.isFinite(o.observed_signed_w))rows.push([`Historische Istbeobachtung ${n}`,`${watts(o.observed_signed_w)} · ${observationStatus(o.physical_tracking)} (kein Live-/Kausalnachweis)`]);
    });
    return rows;
  }
  function pipelineHtml(values){const stages=['target_raw_w','target_limited_w','target_filtered_w','target_step_limited_w','target_final_w','command_desired_target_w','command_readback_target_w'].filter(id=>id in values);let previous=null;return stages.map((id,index)=>{const raw=values[id],numeric=raw===null||raw===undefined?null:Number(raw),delta=previous!==null&&Number.isFinite(previous)&&Number.isFinite(numeric)?numeric-previous:null,deltaText=delta===null?'':(Math.abs(delta)<.05?'unverändert':`Δ ${fmtValue(delta,unit(id))}`),changed=delta!==null&&Math.abs(delta)>=.05;const html=`<div class="gf-pipeline-step ${changed?'is-changed':''}"><span class="gf-pipeline-index">${index+1}</span><span class="gf-pipeline-label">${esc(label(id))}</span><b>${esc(fmtValue(raw,unit(id)))}</b>${deltaText?`<small>${esc(deltaText)}</small>`:''}</div>`;if(Number.isFinite(numeric))previous=numeric;return html;}).join('');}
  function stateValues(payload,kind){return (payload.active_states?.[kind]||[]).map(item=>item.value_code).filter(Boolean);}
  function renderInspectorGap(ts,gap){q('#gfInspectorTime').textContent=`${fmtTime(ts)} · ${evidenceGapLabel(gap)}`;q('#gfInspectorEmpty').hidden=false;q('#gfInspectorContent').hidden=true;q('#gfInspectorEmpty').textContent=`${evidenceGapLabel(gap)}: Für diesen Zeitpunkt liegen keine bestätigten Messwerte vor. Es wird kein benachbarter Messpunkt als Ersatz angezeigt.`;}
  async function selectCursor(ts){
    const requestSeq=++state.inspectorRequestSeq,requestedMs=Number(ts);state.cursorMs=requestedMs;redrawSynchronizedOverlays();openContext('inspector',true);
    const isCurrent=()=>requestSeq===state.inspectorRequestSeq&&state.cursorMs===requestedMs;
    const gap=commonEvidenceGapAt(selectedSeries(),requestedMs);if(gap){renderInspectorGap(requestedMs,gap);return;}
    q('#gfInspectorTime').textContent='lädt…';q('#gfInspectorEmpty').hidden=false;q('#gfInspectorContent').hidden=true;q('#gfInspectorEmpty').textContent='Messpunkt wird geladen…';
    try{const tolerance=Number(state.manifest?.inspector?.default_tolerance_ms||10000),payload=await api(`/api/graph/v1/inspector?ts_ms=${Math.round(requestedMs)}&tolerance_ms=${tolerance}`,15000);if(isCurrent())renderInspector(payload);}
    catch(error){if(!isCurrent())return;q('#gfInspectorEmpty').hidden=false;q('#gfInspectorContent').hidden=true;q('#gfInspectorEmpty').textContent='Inspector konnte nicht geladen werden: '+error.message;q('#gfInspectorTime').textContent='Fehler';}
  }
  const protectionLabels=Object.freeze({
    UNKNOWN:'Unbekannt',NOT_EVALUABLE:'Nicht beurteilbar',NOT_APPLICABLE:'Nicht anwendbar',NONE:'Kein Bedarf',RESERVE:'Reservebedarf',REGULAR:'Regulärer Ladebedarf',EMERGENCY:'Notladebedarf',
    AUTO:'Automatik',STOP_HOLD:'Manueller Stopp',FIXED_CHARGE:'Feste Ladung',FIXED_DISCHARGE:'Feste Entladung',REQUIRED:'Erforderlich',NOT_REQUIRED:'Nicht erforderlich',NEUTRAL_REQUIRED:'Neutralisierung erforderlich',
    BELOW_MIN:'Unter Mindest-SOC',ABOVE_MAX:'Über Maximal-SOC',AT_MIN:'Am Mindest-SOC',AT_MAX:'Am Maximal-SOC',AT_BOTH_LIMITS:'An beiden SOC-Grenzen',WITHIN_LIMITS:'Innerhalb der SOC-Grenzen',
    BLOCKED:'Blockiert',PREPARING:'Ausführung wird vorbereitet',AC_FLOW_OBSERVED:'Leistungsfluss in Sollrichtung beobachtet',AWAITING_EFFECT:'Wirkung noch nicht belegt',NO_CRITICAL_NEED_OBSERVED:'Kein kritischer Bedarf beobachtet',
    OPPOSING_FLOW_OBSERVED:'Gegenläufige Leistung beobachtet',NO_OPPOSING_FLOW_OBSERVED:'Keine signifikante Gegenläufigkeit beobachtet',
    MANUAL_ACTIVE_LIMIT_MISMATCH:'Rückgelesenes Leistungslimit und Istleistung weichen erheblich vom Festauftrag ab',
    SOC_OBSERVATION_CHANGED_OR_STALE:'SOC-Beobachtung geändert oder veraltet',EXPLICIT_STOP:'Manueller Stopp',OPPOSITE_MANUAL_INTENT:'Gegenläufiger manueller Auftrag',MANUAL_CHARGE_NOT_REQUIRED:'Manuelle Ladung nicht erforderlich',COMMAND_PREPARATION:'Command-Vorbereitung',SOC_GOAL_AND_COMMAND_EFFECT_SEPARATE:'SOC-Ziel und Command-Wirkung getrennt zu prüfen',NO_QUALIFIED_REQUESTED_DIRECTION:'Keine qualifizierte Leistung in Sollrichtung',PREVIOUS_CRITICAL_NEED_NOT_REASSESSED:'Früherer kritischer Bedarf nicht neu bewertet',CARE_OR_SOC_UNKNOWN:'Care-Bedarf oder SOC unbekannt',NOT_A_FIXED_MODE:'Kein Festmodus',SOC_OR_INTENT_UNKNOWN:'SOC oder Auftrag unbekannt',TARGET_REACHED_OR_ZERO_REQUEST:'Ziel erreicht oder 0 W angefordert',
    CONFIGURATION_UNAVAILABLE:'Konfiguration nicht verfügbar',UNRESOLVED_WRITE:'Ausgang eines früheren Schreibversuchs unklar',COMMAND_CONTINUITY_UNAVAILABLE:'Safety-Persistenz nicht verfügbar',HTTP_ZERO_RECOVERY_BUDGET_EXHAUSTED:'Recovery-Versuchsbudget ausgeschöpft',HTTP_ZERO_RECOVERY_HISTORY_UNAVAILABLE:'Recovery-Versuchshistorie nicht verfügbar',MQTT_DISCONNECTED:'MQTT nicht verbunden',MQTT_LOCAL_TRANSPORT_UNAVAILABLE:'Lokaler MQTT-Sendepfad nicht verfügbar',LATE_EFFECT_GUARD:'Schutz gegen verspätete Command-Wirkung aktiv',SAFE_STATE:'Sicherheitszustand',MQTT_COMMAND_PATH_UNAVAILABLE:'MQTT-Steuerpfad nicht verfügbar',DEVICE_POWER_CAP_BLOCKED:'Geräteleistungsgrenze sperrt',CONFIGURED_POWER_LIMIT_ZERO:'Konfigurierte Leistungsgrenze 0 W',CURRENT_POWER_EVIDENCE_INCOMPLETE:'Leistungsbeobachtung unvollständig',OPPOSITE_OBSERVED_DIRECTIONS:'Gegenläufige Leistungsrichtungen beobachtet',NO_SIGNIFICANT_OPPOSITE_DIRECTIONS:'Keine signifikant gegenläufigen Richtungen beobachtet',DEGRADED:'Beeinträchtigt',NOT_CHECKED:'Nicht geprüft',AVAILABLE:'Verfügbar'
  });
  const protectionFields=[
    ['demand_configuration_usable','Konfiguration verwendbar','bool'],['demand_current','Bedarfsbeobachtung zum Messzeitpunkt aktuell','bool'],['critical_need_seen','Kritischer Bedarf erkannt','bool'],['care_attention_required','Care-Handlungsbedarf gemeldet','bool'],['manual_attention_required','Festmodus-Handlungsbedarf gemeldet','bool'],
    ['demand_soc_percent','SOC der Bedarfsbewertung','%'],['care_threshold_target_soc','Care-Schwellenziel','%'],['care_episode_target_soc','Care-Episodenziel','%'],['manual_requested_signed_w','Manuell angeforderte Leistung','W'],['manual_config_bounded_signed_w','Durch Konfiguration begrenzte Anforderung','W'],['manual_target_soc','Manuelles SOC-Ziel','%'],['observed_ac_signed_w','Beobachtete AC-Leistung','W'],['manual_counterflow_primary_signed_w','Beobachtete Primärspeicherleistung','W'],['manual_counterflow_significant_w','Gegenfluss-Signifikanzschwelle','W'],
    ['demand_mode','Modus der Bedarfsbewertung','code'],['demand_soc_limit_state','SOC-Grenzzustand','code'],['care_threshold_need','Care-Bedarf nach Schwellen','code'],['care_episode_need','Care-Bedarf der Episode','code'],['manual_demand','Manueller Bedarf','code'],['care_execution_status','Care-Ausführung','code'],['care_execution_reason','Grund der Care-Ausführung','code'],['manual_execution_status','Festmodus-Ausführung','code'],['manual_execution_reason','Grund der Festmodus-Ausführung','code'],['manual_counterflow_status','Gegenläufigkeit','code'],['manual_counterflow_reason','Grund der Gegenflussbewertung','code'],['incident_persistence','Persistenzstatus Schutzvorfall','code']
  ];
  function protectionValue(value,type){
    if(type==='bool')return value===true?'Ja':value===false?'Nein':'— (nicht erfasst)';
    if(type==='code')return typeof value==='string'&&value?Object.hasOwn(protectionLabels,value)?`${protectionLabels[value]} (${value})`:`Technischer Zustand: ${value}`:'— (nicht erfasst)';
    return typeof value==='number'&&Number.isFinite(value)?`${value.toLocaleString('de-DE',{maximumFractionDigits:1})} ${type}`:'— (nicht erfasst)';
  }
  function renderProtectionObservation(payload){
    const root=q('#gfInspectorProtection'),details=q('#gfInspectorProtectionDetails'),fields=q('#gfInspectorProtectionFields');
    const obs=payload.protection_observation,actual=payload.actual_ms;
    const values=obs?.scope==='RECORDED_RAW_SAMPLE_ONLY'&&Number.isSafeInteger(actual)&&obs.sample_ms===actual&&obs.values&&typeof obs.values==='object'?obs.values:null;
    const recorded=values&&protectionFields.some(([id])=>values['protection_'+id]!=null);
    details.hidden=!recorded;fields.innerHTML='';
    if(!recorded){details.open=false;root.textContent='Keine Schutzbeobachtung für diesen Messpunkt erfasst.';return;}
    const get=(id,type='code')=>protectionValue(values['protection_'+id],type);
    root.innerHTML=kvRows([['Care-Ausführung',get('care_execution_status')],['Festmodus-Ausführung',get('manual_execution_status')],['Gegenläufigkeit',get('manual_counterflow_status')],['Care-Handlungsbedarf gemeldet',get('care_attention_required','bool')],['Festmodus-Handlungsbedarf gemeldet',get('manual_attention_required','bool')]])+'<p class="gf-help">Aufzeichnung am Messpunkt, kein Live-Alarm. Leistungsfluss allein belegt weder Command-Wirkung noch Zielerreichung oder direkten Energieübertrag zwischen den Speichern.</p>';
    fields.innerHTML=kvRows(protectionFields.map(([id,label,type])=>[label,get(id,type)]));
  }
  function renderInspector(payload){const values=payload.values||{},actual=payload.actual_ms===null||payload.actual_ms===undefined?NaN:Number(payload.actual_ms);q('#gfInspectorTime').textContent=Number.isFinite(actual)?fmtTime(actual):'kein Punkt';q('#gfInspectorEmpty').hidden=true;q('#gfInspectorContent').hidden=false;renderProtectionObservation(payload);const measurements=['grid_power_w','raw_grid_power_w','control_grid_power_w','control_grid_power_smoothed_w','zendure_actual_power_w','primary_power_w','zendure_soc_percent','primary_soc_percent'].filter(id=>id in values).map(id=>[label(id),fmtValue(values[id],unit(id))]);q('#gfInspectorMeasurements').innerHTML=kvRows(measurements);q('#gfInspectorPipeline').innerHTML=pipelineHtml(values);q('#gfInspectorStates').innerHTML=kvRows([['Modus',stateValues(payload,'OPERATING_MODE').join(', ')||'—'],['Intent',stateValues(payload,'CONTROL_INTENT').join(', ')||'—'],['Grund',stateValues(payload,'CONTROL_REASON').join(', ')||'—'],['Limiter',stateValues(payload,'LIMITER').join(', ')||'—'],['Command Effect',stateValues(payload,'COMMAND_EFFECT').join(', ')||'—']]);const config=payload.config||{};q('#gfInspectorConfig').innerHTML=kvRows([['Gültig ab',config.effective_from_ms?fmtTime(config.effective_from_ms):'—'],['Min-SOC',config.min_soc==null?'—':config.min_soc+' %'],['Max-SOC',config.max_soc==null?'—':config.max_soc+' %'],['Nachtreserve',config.reserve_soc==null?'—':config.reserve_soc+' %'],['Nachtfenster',(config.night_start||'—')+' – '+(config.night_end||'—')]])+'<div class="gf-care-config-heading">Battery Care · historische Config</div>'+kvRows(historicalCareRows(config))+'<div class="gf-care-config-heading">Primärspeicher · historische Grenzen</div>'+kvRows(primaryLimitRows(payload.primary_limits,{details:true}));q('#gfInspectorEntities').innerHTML=(payload.entities||[]).map(entity=>{const valuesText=Object.entries(entity.values||{}).filter(([,value])=>value!=null).slice(0,4).map(([id,value])=>`${id}=${fmtValue(value)}`).join(' · ');return `<div class="gf-kv"><span>${esc(entity.display_name||entity.source_identity||entity.stable_id)}</span><b>${esc(valuesText||'keine Punktwerte')}</b></div>`;}).join('')||'<div class="gf-help">Keine Entity am Cursor.</div>';const linked=payload.linked_command_event;q('#gfInspectorCommandTruth').innerHTML=linked?kvRows(commandTruthRows(payload.linked_command_truth,linked))+'<p class="gf-help">Historisch zugeordnetes Ereignis, keine aktuelle Leistungsgarantie.</p>':'<div class="gf-help">Kein Dispatch am Messpunkt eindeutig zugeordnet.</div>';q('#gfInspectorCommandLink').innerHTML=linked?.event_id?`<button type="button" class="gf-button full" id="gfFollowLinked">Command #${esc(linked.event_id)} verfolgen</button>`:'<div class="gf-help">Kein persistierter Publish direkt korreliert.</div>';if(linked?.event_id)q('#gfFollowLinked').addEventListener('click',()=>loadCommand(Number(linked.event_id)));}

  function renderCommandNavigation(){
    const previous=q('#gfCommandPrevious'),next=q('#gfCommandNext'),position=q('#gfCommandPosition');
    const info=state.commandNeighbors,ready=Boolean(info&&state.commandEventId===info.event_id);
    previous.disabled=!ready||!info.previous;
    next.disabled=!ready||!info.next;
    position.textContent=ready?`Publish #${info.event_id} · ${info.previous?'← verfügbar':'Anfang'} / ${info.next?'→ verfügbar':'Ende'} · ${info.meta?.order_scope==='BOUND_DISPATCH_SESSION'?'gleicher Run, Entity und Dispatch-Sitzung':info.meta?.order_scope==='LEGACY_TIMESTAMP_ORDER'?'gleicher Run und dieselbe Entity · historische Zeitordnung':'gleicher Run und dieselbe Entity'}`:'Keine weitere persistierte Publish-Aufzeichnung im Zeitraum';
  }
  function navigateCommand(direction){
    const info=state.commandNeighbors;
    if(!info||state.commandEventId!==info.event_id)return;
    const item=direction==='previous'?info.previous:info.next;
    if(item&&Number.isSafeInteger(Number(item.event_id)))loadCommand(Number(item.event_id));
  }
  async function loadCommand(eventId){
    const token=++state.commandRequestSeq;
    state.commandEventId=null;state.commandNeighbors=null;
    openContext('command',true);q('#gfCommandBadge').textContent='lädt…';q('#gfCommandContent').hidden=true;renderCommandNavigation();
    const range=currentRange(),config=state.manifest?.command_follow||{};
    try{
      const payload=await api(`/api/graph/v1/command-follow?event_id=${encodeURIComponent(eventId)}&before_ms=${config.default_before_ms||15000}&after_ms=${config.default_after_ms||180000}`,20000);
      if(token!==state.commandRequestSeq)return;
      // Preserve the existing Command-Follow detailrenderer. The canonical V3
      // API returns `event`/`stages`/`window`; historical UI fixtures return
      // `publish_event`/`diagnosis`. Adapt at the boundary, never infer effect.
      const publishEvent=payload.publish_event||payload.event||null;
      if(publishEvent && (Number(publishEvent.event_id)!==Number(eventId)||
          (publishEvent.event_type && String(publishEvent.event_type).toUpperCase()!=='PUBLISHED'))){
        throw new Error('COMMAND_PUBLISH_IDENTITY_MISMATCH');
      }
      const canonicalStages=payload.stages||{};
      const followDisplay={...payload,
        publish_event:publishEvent,
        diagnosis:payload.diagnosis||payload.summary||{
          direction_status:canonicalStages.direction_reaction?.status||'NOT_EVALUABLE',
          tracking_status:canonicalStages.tracking?.status||'NOT_EVALUABLE',
          system_effect_status:canonicalStages.system_effect?.status||'NOT_EVALUABLE',
        },
        censored_by_next_publish:payload.censored_by_next_publish??
          payload.window?.censored_by_next_publish??false,
      };
      state.commandEventId=Number(publishEvent?.event_id??eventId);
      renderCommand(followDisplay);
      // Navigation is ancillary. Failure never falsifies the existing follow.
      try{
        const nav=await api(`/api/graph/v1/command-publish-neighbors?event_id=${encodeURIComponent(state.commandEventId)}&start_ms=${Math.round(range.start)}&end_ms=${Math.round(range.end)}`,15000);
        if(token!==state.commandRequestSeq)return;
        if(Number(nav.event_id)===state.commandEventId)state.commandNeighbors=nav;
      }catch(error){if(token===state.commandRequestSeq){q('#gfCommandPosition').textContent='Publish-Navigation nicht verfügbar ('+error.message+')';}}
      if(token===state.commandRequestSeq&&state.commandNeighbors)renderCommandNavigation();
    }catch(error){
      if(token!==state.commandRequestSeq)return;
      q('#gfCommandEmpty').hidden=false;q('#gfCommandContent').hidden=true;
      q('#gfCommandEmpty').textContent='Command-Follow konnte nicht geladen werden: '+error.message;
      q('#gfCommandBadge').textContent='Fehler';renderCommandNavigation();
    }
  }
  function renderCommandProtection(payload,ts){
    const root=q('#gfCommandProtection');if(!root)return;
    const timeline=payload.timeline||{},obs=timeline.protection_observation,points=timeline.timestamps_ms||[];
    const unavailable='Keine Schutzbeobachtung für den ausgewählten Rohmesspunkt erfasst.';
    root.textContent=Number.isFinite(ts)?unavailable:'Cursor über den Mini-Graph bewegen, um den aufgezeichneten Rohmesspunkt zu sehen.';
    if(!Number.isFinite(ts)||obs?.scope!=='RECORDED_RAW_SAMPLE_ONLY'||obs.format!=='columnar_v1'||!Array.isArray(points)||!points.length)return;
    ts=Math.round(ts);
    // Select a real point only, using the existing inspector tolerance; do not
    // borrow a populated field from a neighboring point or fill missing data.
    let lo=0,hi=points.length-1;while(lo<hi){const mid=Math.floor((lo+hi)/2);if(points[mid]<ts)lo=mid+1;else hi=mid;}
    const index=lo>0&&Math.abs(points[lo-1]-ts)<=Math.abs(points[lo]-ts)?lo-1:lo,actual=points[index];
    const tolerance=Number(state.manifest?.inspector?.default_tolerance_ms??10000);
    if(!Number.isSafeInteger(actual)||!Number.isFinite(tolerance)||tolerance<0||Math.abs(actual-ts)>tolerance)return;
    const gaps=['command_desired_target_w','command_readback_target_w','zendure_actual_power_w','grid_power_w'].map(id=>evidenceGapAtSegments(payload.evidence?.[id]||[],ts));
    if(gaps.every(Boolean)&&actual!==ts)return;
    const get=(id,type='code')=>{const column=obs.values?.['protection_'+id];return protectionValue(Array.isArray(column)&&column.length===points.length?column[index]:null,type);};
    if(!protectionFields.some(([id])=>{const column=obs.values?.['protection_'+id];return Array.isArray(column)&&column.length===points.length&&column[index]!=null;})){root.textContent=`${fmtTime(actual)} · ${unavailable}`;return;}
    root.innerHTML=kvRows([['Aufgezeichneter Messpunkt',fmtTime(actual)],['Care-Ausführung',get('care_execution_status')],['Festmodus-Ausführung',get('manual_execution_status')],['Gegenläufigkeit',get('manual_counterflow_status')],['Care-Handlungsbedarf gemeldet',get('care_attention_required','bool')],['Festmodus-Handlungsbedarf gemeldet',get('manual_attention_required','bool')]])+'<p class="gf-help">Historischer Messpunkt im Follow-Fenster, kein Live-Alarm und kein Nachweis der Wirkung dieses Publish.</p>';
  }
  function renderCommand(payload){q('#gfCommandEmpty').hidden=true;q('#gfCommandContent').hidden=false;q('#gfCommandBadge').textContent=`#${payload.publish_event?.event_id||payload.event_id||'—'}`;const diagnosis=payload.diagnosis||payload.summary||{};q('#gfCommandTruth').innerHTML=kvRows(commandTruthRows(payload.command_truth,payload.publish_event||payload.event||{}));const ref=payload.stages?.tracking?.reference_kind,reference=ref==='ACTUAL_LOCAL_ISSUED'?'Tatsächliche lokale Ausgabe':ref==='LEGACY_DESIRED_ONLY'?'Historischer Sollvergleich – Ausgabe unbekannt':'Keine qualifizierte Ausgabereferenz';q('#gfCommandSummary').innerHTML=kvRows([['Publish',payload.publish_event?.event_type||'PUBLISHED'],['Vergleichsreferenz',reference],['Richtungsreaktion',diagnosis.direction_status||payload.direction_status||'—'],['Tracking',diagnosis.tracking_status||payload.tracking_status||'—'],['Numerische Registerübereinstimmung',careReadbackLabel(payload.stages?.readback?.status)],['Historische Command-State-Bewertung',recordedReadbackLabel(payload.stages?.recorded_readback)],['Ereignisgebundener Readback','Siehe Dispatch-Evidenz; Snapshotvergleich allein ist kein Empfangsnachweis'],['Systemwirkung',diagnosis.system_effect_status||payload.system_effect_status||'NOT_EVALUABLE'],['Zensiert',payload.window?.publish_order_time_ambiguous?'Zeitliche Dispatch-Abgrenzung nicht belegt':payload.censored_by_next_publish||payload.window?.censored_by_run_boundary?'ja':'nein'],['Run-Grenze',payload.window?.censored_by_run_boundary?'Auswertung auf eigenen Run begrenzt':'—']]);const timeline=payload.timeline||{},timestamps=timeline.timestamps_ms||[],series=timeline.series||{},commandIds=['command_desired_target_w','command_readback_target_w','zendure_actual_power_w','grid_power_w'],datasets=commandIds.map(id=>lineDataset(id,timestamps,series[id]||[],{evidenceSegments:payload.evidence?.[id]||[]})).filter(hasValues);destroyChart('command');renderLegend('#gfCommandLegend',datasets);const canvas=q('#gfCommandChart'),card=q('#gfCommandCursorCard');const renderCommandValues=(ts=null)=>{renderCommandProtection(payload,ts);if(!card)return;const current=state.charts.command,datasetMap=new Map((current?.data.datasets||[]).map(dataset=>[dataset.gfSeriesId,dataset]));const rows=commandIds.map(id=>{const dataset=datasetMap.get(id),point=Number.isFinite(ts)&&dataset?nearestDatasetPoint(dataset,ts):null;return [label(id),point?fmtValue(point.y,'W'):'—',dataset?.borderColor||color(id)];});card.innerHTML=`<div class="gf-command-values-head"><strong>Cursorwerte</strong><span>${Number.isFinite(ts)?esc(fmtTime(ts)):'Cursor über den Mini-Graph bewegen.'}</span></div>${rows.map(([name,value,c])=>`<div class="gf-cursor-row"><span><i style="background:${esc(c)}"></i>${esc(name)}</span><b>${esc(value)}</b></div>`).join('')}`;};canvas.$gfRenderCommandValues=renderCommandValues;renderCommandValues();if(datasets.length&&timestamps.length){const min=Math.min(...timestamps),max=Math.max(...timestamps),single=min===max;/* Visual domain only: never extend the recorded evidence window. */const options=baseOptions({start:single?min-500:min,end:single?max+500:max},'W',false,{legend:false});if(single)datasets.forEach(dataset=>{dataset.pointRadius=3;});canvas.hidden=false;options.plugins.gfLocalCursor.enabled=true;options.scales.x.ticks.maxTicksLimit=4;state.charts.command=new Chart(canvas.getContext('2d'),{type:'line',data:{datasets},options});const chart=state.charts.command;chart.$gfPublishMs=payload.command_truth?.timestamp_kind==='PUBLISH_EPOCH'?Number(payload.publish_event?.ts_ms??payload.publish_event?.timestamp_ms??payload.publish_ts_ms):null;if(!canvas.dataset.gfCommandHoverBound){canvas.dataset.gfCommandHoverBound='1';canvas.addEventListener('pointermove',event=>{const current=state.charts.command;if(!current?.scales?.x)return;const rect=canvas.getBoundingClientRect(),x=(event.clientX-rect.left)*(current.width/rect.width),ts=current.scales.x.getValueForPixel(x);if(!Number.isFinite(ts))return;current.$gfLocalCursorMs=ts;current.draw();canvas.$gfRenderCommandValues?.(ts);});canvas.addEventListener('pointerleave',()=>{const current=state.charts.command;if(current){current.$gfLocalCursorMs=null;current.draw();}canvas.$gfRenderCommandValues?.();});}}else{canvas.hidden=true;q('#gfCommandLegend').innerHTML='';renderCommandValues();}q('#gfCommandEvidence').textContent='Publish und gleiche Richtung allein gelten nicht als Wirksamkeitsnachweis. Systemwirkung bleibt ohne branchenspezifischen historischen Zielvertrag NOT_EVALUABLE.';}
  function triggerText(trigger){if(!trigger)return '—';const type=trigger.trigger_type==='PUBLISHED_EVENT'?`Publish #${trigger.event_id||'—'}`:`${trigger.interval_kind||'Intervall'} → ${trigger.value_code||'—'}`;return `${fmtTime(trigger.trigger_ms)} · ${type}`;}
  function triggerKind(trigger){return trigger?.trigger_type==='PUBLISHED_EVENT'?'PUBLISH':String(trigger?.interval_kind||'INTERVALL');}
  function triggerSignature(trigger){return trigger?.trigger_type==='PUBLISHED_EVENT'?'PUBLISH':`${triggerKind(trigger)}:${String(trigger?.value_code||'')}`;}
  function filteredTriggers(){const needle=String(q('#gfTriggerSearch')?.value||'').trim().toLowerCase(),kind=String(q('#gfTriggerKindFilter')?.value||'ALL');return state.triggers.filter(trigger=>(kind==='ALL'||triggerKind(trigger)===kind)&&(!needle||triggerText(trigger).toLowerCase().includes(needle)));}
  function renderTriggerOptions({preserve=true}={}){const a=q('#gfTriggerA'),b=q('#gfTriggerB'),prevA=preserve?a.value:'',prevB=preserve?b.value:'',items=filteredTriggers(),options=items.map(trigger=>`<option value="${esc(trigger.trigger_id)}">${esc(triggerText(trigger))}</option>`).join('');a.innerHTML=options;b.innerHTML=options;if(prevA&&items.some(t=>t.trigger_id===prevA))a.value=prevA;if(prevB&&items.some(t=>t.trigger_id===prevB))b.value=prevB;if(!a.value&&items[0])a.value=items[0].trigger_id;if((!b.value||b.value===a.value)&&items.length>1)b.value=items.find(t=>t.trigger_id!==a.value)?.trigger_id||items[1].trigger_id;q('#gfTriggerBadge').textContent=`${items.length}/${state.triggers.length} Trigger sichtbar`;}
  function chooseSimilarTriggerB(){const aId=q('#gfTriggerA').value,a=state.triggers.find(t=>t.trigger_id===aId);if(!a)return;const signature=triggerSignature(a),candidate=state.triggers.find(t=>t.trigger_id!==aId&&triggerSignature(t)===signature);if(candidate){const kind=triggerKind(a);q('#gfTriggerKindFilter').value=Array.from(q('#gfTriggerKindFilter').options).some(o=>o.value===kind)?kind:'ALL';q('#gfTriggerSearch').value='';renderTriggerOptions({preserve:false});q('#gfTriggerA').value=aId;if(Array.from(q('#gfTriggerB').options).some(o=>o.value===candidate.trigger_id))q('#gfTriggerB').value=candidate.trigger_id;}else showNotice('Für Episode A wurde im aktuellen Zeitraum kein weiterer Trigger desselben Typs und Werts gefunden.');}
  async function loadTriggers(range){try{const limit=Number(state.manifest?.episode_comparison?.trigger_limit||500),payload=await api(`/api/graph/v1/episode-triggers?start_ms=${range.start}&end_ms=${range.end}&limit=${limit}`,20000);state.triggers=payload.items||[];const kinds=Array.from(new Set(state.triggers.map(triggerKind))).sort(),filter=q('#gfTriggerKindFilter'),previous=filter.value;filter.innerHTML='<option value="ALL">Alle Trigger</option>'+kinds.map(kind=>`<option value="${esc(kind)}">${esc(kind)}</option>`).join('');filter.value=kinds.includes(previous)?previous:'ALL';renderTriggerOptions({preserve:false});if(payload.truncated)q('#gfTriggerBadge').textContent+=` · Quelle ${payload.items?.length||0}+`; }catch(_error){state.triggers=[];q('#gfTriggerBadge').textContent='Triggerfehler';q('#gfTriggerA').innerHTML='';q('#gfTriggerB').innerHTML='';}}

  function validRangeFromInputs(fromSelector,toSelector){const start=new Date(q(fromSelector).value).getTime(),end=new Date(q(toSelector).value).getTime();if(!Number.isFinite(start)||!Number.isFinite(end)||end<=start||end-start>MAX_WINDOW_MS)return null;return {start,end};}
  function setPeriodInputs(prefix,range){q(`#gfPeriod${prefix}From`).value=localDateTimeValue(range.start);q(`#gfPeriod${prefix}To`).value=localDateTimeValue(range.end);}
  function syncComparisonPeriodDefaults(){const range=currentRange();setPeriodInputs('A',range);setPeriodInputs('B',{start:range.start-DAY_MS,end:range.end-DAY_MS});}
  function renderComparisonMode(){const periods=state.comparisonKind==='periods';q('#gfComparePeriodsMode').classList.toggle('is-active',periods);q('#gfCompareEpisodesMode').classList.toggle('is-active',!periods);q('#gfPeriodCompareControls').hidden=!periods;q('#gfEpisodeCompareControls').hidden=periods;}
  function setComparisonDisplay(mode){state.comparisonMode=mode;q('#gfCompareSide').classList.toggle('is-active',mode==='side');q('#gfCompareOverlay').classList.toggle('is-active',mode==='overlay');if(state.comparison)renderComparison();}

  async function loadPeriodComparison(){const a=validRangeFromInputs('#gfPeriodAFrom','#gfPeriodATo'),b=validRangeFromInputs('#gfPeriodBFrom','#gfPeriodBTo');if(!a||!b){showNotice('Beide Vergleichszeiträume müssen gültig und jeweils maximal 48 Stunden lang sein.');return;}showNotice('');setLaneBusy('comparison',true,'Zeitraumvergleich wird geladen…');q('#gfComparisonEmpty').textContent='Vergleich wird geladen…';q('#gfComparisonEmpty').hidden=false;const ids=selectedSeries(),makeQuery=range=>new URLSearchParams({start_ms:String(range.start),end_ms:String(range.end),series:ids.join(','),resolution:'auto',include_context:'false'});try{const evidenceQuery=range=>{const resolution=range.end-range.start<=2*3600000?'highres':'1min';return `/api/graph/v1/evidence?start_ms=${Math.round(range.start)}&end_ms=${Math.round(range.end)}&resolution=${resolution}&series=${encodeURIComponent(ids.join(','))}`;};const [overviewA,overviewB,evidenceA,evidenceB]=await Promise.all([api('/api/graph/v1/overview?'+makeQuery(a).toString(),30000),api('/api/graph/v1/overview?'+makeQuery(b).toString(),30000),api(evidenceQuery(a),20000),api(evidenceQuery(b),20000)]);state.comparison={kind:'periods',a:{range:a,overview:overviewA,evidence:evidenceA,caption:`A · ${fmtTime(a.start)} – ${fmtTime(a.end)}`,timeline:'absolute'},b:{range:b,overview:overviewB,evidence:evidenceB,caption:`B · ${fmtTime(b.start)} – ${fmtTime(b.end)}`,timeline:'absolute'}};renderComparison();}catch(error){q('#gfComparisonEmpty').hidden=false;q('#gfComparisonEmpty').textContent='Zeitraumvergleich konnte nicht geladen werden: '+error.message;}finally{setLaneBusy('comparison',false);}}
  async function loadEpisodeComparison(){const triggerA=q('#gfTriggerA').value,triggerB=q('#gfTriggerB').value;if(!triggerA||!triggerB||triggerA===triggerB){showNotice('Für den Episodenvergleich zwei unterschiedliche persistierte Trigger wählen.');return;}const before=Math.max(0,Number(q('#gfBeforeMin').value||0))*60000,after=Math.max(1,Number(q('#gfAfterMin').value||1))*60000;if(before+after>MAX_WINDOW_MS){showNotice('Das Episodenfenster darf maximal 48 Stunden umfassen.');return;}showNotice('');setLaneBusy('comparison',true,'Episodenvergleich wird geladen…');q('#gfComparisonEmpty').textContent='Episodenvergleich wird geladen…';q('#gfComparisonEmpty').hidden=false;try{const ids=selectedSeries(),params=new URLSearchParams({trigger_a:triggerA,trigger_b:triggerB,before_ms:String(before),after_ms:String(after),series:(ids.length?ids:['grid_power_w']).join(','),resolution:'auto'}),payload=await api('/api/graph/v1/episode-comparison?'+params.toString(),30000);const episodeA=payload.episodes?.a,episodeB=payload.episodes?.b;if(!episodeA?.overview||!episodeB?.overview)throw new Error('EPISODE_OVERVIEW_MISSING');state.comparison={kind:'episodes',a:{range:{start:-before,end:after},overview:{...episodeA.overview,timestamps_ms:episodeA.overview.relative_timestamps_ms||[]},evidence:episodeA.evidence,evidenceOffsetMs:Number(episodeA.window?.t0_ms||0),caption:triggerText(episodeA.trigger),timeline:'relative'},b:{range:{start:-before,end:after},overview:{...episodeB.overview,timestamps_ms:episodeB.overview.relative_timestamps_ms||[]},evidence:episodeB.evidence,evidenceOffsetMs:Number(episodeB.window?.t0_ms||0),caption:triggerText(episodeB.trigger),timeline:'relative'}};renderComparison();}catch(error){q('#gfComparisonEmpty').hidden=false;q('#gfComparisonEmpty').textContent='Episodenvergleich konnte nicht geladen werden: '+error.message;}finally{setLaneBusy('comparison',false);}}

  function comparisonEvidenceSegments(source,id,{domain='absolute'}={}){const segments=source.evidence?.series?.[id]||[];if(!segments.length)return [];if(source.timeline==='relative'){const offset=Number(source.evidenceOffsetMs||0);return segments.map(segment=>({...segment,from_ms:Number(segment.from_ms)-offset,to_ms:Number(segment.to_ms)-offset}));}if(domain==='relative'){const offset=Number(source.range.start);return segments.map(segment=>({...segment,from_ms:Number(segment.from_ms)-offset,to_ms:Number(segment.to_ms)-offset}));}return segments;}
  function comparisonDatasets(source,ids,{domain='absolute',tag='',dashTag=false}={}){const overview=source.overview||{},raw=(overview.timestamps_ms||[]).map(Number),timestamps=source.timeline==='relative'?raw:(domain==='relative'?raw.map(value=>value-Number(source.range.start)):raw);return ids.map(id=>lineDataset(id,timestamps,overview.series?.[id]||[],{label:tag?`${tag} · ${label(id)}`:label(id),dash:dashTag?[8,4]:seriesDash(id),color:color(id),evidenceSegments:comparisonEvidenceSegments(source,id,{domain})}));}
  function compareRelativeLabel(ms){const sign=ms<0?'−':ms>0?'+':'';const abs=Math.abs(ms),minutes=abs/60000;if(Math.abs(minutes-Math.round(minutes))<.02)return `${sign}${Math.round(minutes)} min`;return `${sign}${minutes.toLocaleString('de-DE',{maximumFractionDigits:1})} min`;}
  function comparisonValue(source,id,relMs){const gaps=comparisonEvidenceSegments(source,id,{domain:'relative'});if(evidenceGapAtSegments(gaps,relMs))return null;const timestamps=(source.overview?.timestamps_ms||[]).map(Number),target=source.timeline==='relative'?relMs:Number(source.range.start)+relMs,index=nearestIndex(timestamps,target),value=source.overview?.series?.[id]?.[index];return value===null||value===undefined||!Number.isFinite(Number(value))?null:Number(value);}
  function isLocalMidnight(ms){const d=new Date(Number(ms));return d.getHours()===0&&d.getMinutes()===0&&d.getSeconds()===0&&d.getMilliseconds()===0;}
  function isSingleWholeCalendarDay(range){if(!range||!isLocalMidnight(range.start)||!isLocalMidnight(range.end))return false;const next=shiftLocalDays(range.start,1);return Number(next)===Number(range.end);}
  function clockTick(value,range,{relative=false}={}){const n=Number(value);if(relative){const duration=Number(range.end)-Number(range.start);if(Math.abs(n-duration)<1000)return '24:00';const hours=Math.round(n/3600000);return `${String(hours).padStart(2,'0')}:00`;}if(Math.abs(n-Number(range.end))<1000)return '24:00';return new Date(n).toLocaleTimeString('de-DE',{hour:'2-digit',minute:'2-digit'});}
  function applyComparisonFocus(){const focus=state.compareFocusSeries;Object.keys(state.charts).filter(key=>key.startsWith('compare')).forEach(key=>{const chart=state.charts[key];if(!chart)return;(chart.data.datasets||[]).forEach(dataset=>{const match=!focus||dataset.gfSeriesId===focus;dataset.borderWidth=focus?(match?2.6:.65):seriesWidth(dataset.gfSeriesId);});chart.draw();});}
  function renderCompareHoverCard(){const card=q('#gfCompareHoverCard'),cmp=state.comparison;if(!card)return;if(!cmp){card.innerHTML='<div class="gf-compare-hover-placeholder"><strong>A / B / Δ</strong><span>Nach dem Laden eines Vergleichs bleiben die synchronen Vergleichswerte hier sichtbar.</span></div>';return;}const rel=state.compareHoverRelMs,ids=[...selectedPower(),...selectedSoc()],active=Number.isFinite(rel);const rows=ids.map(id=>{const a=active?comparisonValue(cmp.a,id,rel):null,b=active?comparisonValue(cmp.b,id,rel):null,u=unit(id),delta=a!=null&&b!=null?a-b:null;return `<div class="gf-compare-hover-row" data-gf-compare-series="${esc(id)}" tabindex="0"><span><i style="background:${esc(color(id))}"></i>${esc(label(id))}</span><b>${esc(fmtValue(a,u))}</b><b>${esc(fmtValue(b,u))}</b><b>${esc(fmtValue(delta,u))}</b></div>`;}).join('');const heading=active?(cmp.kind==='episodes'?`t=${compareRelativeLabel(rel)}`:`+${fmtDuration(rel)} relativ zum Start`):'Cursor über einen Vergleichsgraphen bewegen';card.innerHTML=`<div class="gf-compare-hover-head"><strong>${esc(heading)}</strong><span>A</span><span>B</span><span>Δ A−B</span></div>${rows}`;qa('[data-gf-compare-series]',card).forEach(row=>{const focus=()=>{state.compareFocusSeries=row.dataset.gfCompareSeries;applyComparisonFocus();};const clear=()=>{state.compareFocusSeries=null;applyComparisonFocus();};row.addEventListener('pointerenter',focus);row.addEventListener('pointerleave',clear);row.addEventListener('focus',focus);row.addEventListener('blur',clear);});}
  function bindComparisonCanvas(canvas,key){if(canvas.dataset.gfCompareHoverBound)return;canvas.dataset.gfCompareHoverBound='1';canvas.addEventListener('pointermove',event=>{const chart=state.charts[key],meta=chart?.$gfCompareMeta;if(!chart?.scales?.x||!meta)return;const rect=canvas.getBoundingClientRect(),x=(event.clientX-rect.left)*(chart.width/rect.width),value=chart.scales.x.getValueForPixel(x),rel=meta.domain==='absolute'?value-Number(meta.source.range.start):value;if(!Number.isFinite(rel))return;state.compareHoverRelMs=rel;Object.keys(state.charts).filter(k=>k.startsWith('compare')).forEach(k=>state.charts[k]?.draw());renderCompareHoverCard();});canvas.addEventListener('pointerleave',()=>{state.compareHoverRelMs=null;Object.keys(state.charts).filter(k=>k.startsWith('compare')).forEach(k=>state.charts[k]?.draw());renderCompareHoverCard();});}
  function comparisonChart(key,canvasId,datasets,range,yTitle,pct=false,{domain='absolute',source=null}={}){destroyChart(key);const usable=datasets.filter(hasValues),canvas=q(canvasId);if(!usable.length){canvas.hidden=true;return;}canvas.hidden=false;const options=baseOptions(range,yTitle,pct,{relative:domain==='relative',legend:true});options.plugins.gfCompareCursor.enabled=true;if(state.comparison?.kind==='episodes')options.scales.x.ticks.callback=value=>Number(value)===0?'t=0':compareRelativeLabel(Number(value));else if(source&&isSingleWholeCalendarDay(source.range)){options.scales.x.ticks.stepSize=6*3600000;options.scales.x.ticks.maxTicksLimit=5;options.scales.x.ticks.callback=value=>clockTick(value,domain==='relative'?{start:0,end:source.range.end-source.range.start}:source.range,{relative:domain==='relative'});}state.charts[key]=new Chart(canvas.getContext('2d'),{type:'line',data:{datasets:usable},options});state.charts[key].$gfCompareMeta={domain,source};bindComparisonCanvas(canvas,key);}
  function destroyComparisonCharts(){state.compareHoverRelMs=null;state.compareFocusSeries=null;['comparePowerA','compareSocA','comparePowerB','compareSocB','comparePowerOverlay','compareSocOverlay'].forEach(destroyChart);renderCompareHoverCard();}
  function renderComparison(){if(!state.comparison)return;destroyComparisonCharts();const a=state.comparison.a,b=state.comparison.b,powerIds=selectedPower(),socIds=selectedSoc(),episodes=state.comparison.kind==='episodes';q('#gfComparisonEmpty').hidden=true;q('#gfCompareCaptionA').textContent=a.caption;q('#gfCompareCaptionB').textContent=b.caption;const side=state.comparisonMode==='side';q('#gfCompareSideView').hidden=!side;q('#gfCompareOverlayView').hidden=side;if(side){const domain=episodes?'relative':'absolute';comparisonChart('comparePowerA','#gfComparePowerA',comparisonDatasets(a,powerIds,{domain}),a.range,'W',false,{domain,source:a});comparisonChart('compareSocA','#gfCompareSocA',comparisonDatasets(a,socIds,{domain}),a.range,'SOC (%)',true,{domain,source:a});comparisonChart('comparePowerB','#gfComparePowerB',comparisonDatasets(b,powerIds,{domain}),b.range,'W',false,{domain,source:b});comparisonChart('compareSocB','#gfCompareSocB',comparisonDatasets(b,socIds,{domain}),b.range,'SOC (%)',true,{domain,source:b});}else{const relativeRange=episodes?{start:Math.min(a.range.start,b.range.start),end:Math.max(a.range.end,b.range.end)}:{start:0,end:Math.max(a.range.end-a.range.start,b.range.end-b.range.start)},power=[...comparisonDatasets(a,powerIds,{domain:'relative',tag:'A'}),...comparisonDatasets(b,powerIds,{domain:'relative',tag:'B',dashTag:true})],soc=[...comparisonDatasets(a,socIds,{domain:'relative',tag:'A'}),...comparisonDatasets(b,socIds,{domain:'relative',tag:'B',dashTag:true})];comparisonChart('comparePowerOverlay','#gfComparePowerOverlay',power,relativeRange,'W',false,{domain:'relative',source:a});comparisonChart('compareSocOverlay','#gfCompareSocOverlay',soc,relativeRange,'SOC (%)',true,{domain:'relative',source:a});}renderCompareHoverCard();}

  function openContext(tab='inspector',mobile=false){qa('[data-gf-context-tab]').forEach(button=>button.classList.toggle('is-active',button.dataset.gfContextTab===tab));qa('[data-gf-context-body]').forEach(body=>body.classList.toggle('is-active',body.dataset.gfContextBody===tab));if(mobile&&matchMedia('(max-width:760px)').matches)q('#gfContextPanel').classList.add('is-open');}


  const CARE_STAGE_LABELS={PV_PRIORITY_REQUESTED:'PV-Vorrang angefordert',GRID_REQUESTED:'Netzpflege angefordert',EMERGENCY_REQUESTED:'Notladung angefordert',RESERVE_POLICY:'Reserve geschützt',STOP_HOLD:'Unterbrochen',NONE:'Anforderung beendet'};
  const CARE_CONTEXT_LABELS={UNKNOWN_CONFIG:'Historische Battery-Care-Konfiguration unbekannt',DISABLED:'Battery Care deaktiviert',OUTSIDE_SEASON:'Außerhalb der Battery-Care-Saison',ENABLED_MONITORING:'Care aktiv: Überwachungsbetrieb (keine Wirkung daraus ableitbar)'};
  function carePhaseLabel(phase){
    return phase?.phase_kind==='PV_HOLD_PAUSE' ? 'PV-Pause im HOLD (SoC-Verlauf, Quellenfrische offen)' : careStageLabel(phase?.stage_to);
  }
  function careStageLabel(stage){return CARE_STAGE_LABELS[stage]||'Care-Stufe unbekannt';}
  function careReadbackLabel(status){
    if(status==='MATCH_OBSERVED')return 'Numerische Zielregisterübereinstimmung im Publish-Fenster (kein Empfangsnachweis)';
    if(status==='PREEXISTING_MATCH')return 'Numerische Zielregister bereits vor Publish passend (kein Empfangsnachweis)';
    return status==='NO_MATCH_OBSERVED'?'Keine Übereinstimmung im beobachteten Fenster':'Nicht auswertbar';
  }
  function recordedReadbackLabel(snapshot){
    const status=snapshot?.status;
    const note=' · gespeicherter Snapshot, kein neuer Empfangsnachweis';
    if(status==='RECORDED_COMPLETE_MATCH')return 'Vollständig und übereinstimmend gespeichert'+note;
    if(status==='PREEXISTING_COMPLETE_MATCH')return 'Bereits vor Publish vollständig und übereinstimmend gespeichert'+note;
    if(status==='RECORDED_INCOMPLETE_OR_MISMATCH')return 'Unvollständigkeit oder Abweichung gespeichert'+note;
    return 'Nicht auswertbar · historische Flags fehlen oder sind nicht eindeutig';
  }
  function carePowerLabel(status){
    if(status==='OBSERVED_AFTER_PUBLISH')return 'Istleistungsrichtung nach Publish beobachtet, Ursache unbewiesen';
    if(status==='PREEXISTING_DIRECTION')return 'Istleistungsrichtung bereits vor Publish vorhanden';
    return status==='NO_OBSERVATION'?'Keine passende Istleistungsrichtung im Fenster beobachtet':'Nicht auswertbar';
  }
  // Conservative on-demand observation against the existing V3 Command-Follow
  // columnar history. It never diagnoses Care-caused energy or episode success.
  function carePhysicalObservation(details){
    const none=reason=>`NICHT AUSWERTBAR · ${reason}`;
    const event=details?.event||{},window=details?.window||{},stages=details?.stages||{};
    const history=details?.timeline||{},series=history.series||{};
    const ts=history.timestamps_ms||[],actual=series.zendure_actual_power_w||[];
    const quality=history.quality_flags||[];
    const eventTs=Number(event.ts_ms),target=localIssuedPower(details?.command_truth,event);
    if(target===null||details.command_truth.timestamp_kind!=='PUBLISH_EPOCH')return none('tatsächliche lokale Ausgabe oder exakter Publish-Zeitbezug nicht belegt');
    if(details?.evidence_quality!=='AVAILABLE')return none('Messabdeckung nicht vollständig belegt');
    if(window.same_timestamp_publish_ambiguity)return none('Folge-Publish mit gleichem Zeitstempel');
    if(window.publish_order_time_ambiguous)return none('zeitliche Abgrenzung der Dispatches nicht belegt');
    if(!Number.isSafeInteger(eventTs)||!Number.isFinite(target)||!Array.isArray(ts)||!Array.isArray(actual)||
       !Array.isArray(quality)||ts.length!==actual.length||ts.length!==quality.length)
      return none('unvollständiger Zeitreihen-, Qualitäts- oder Sollwertvertrag');
    const recorded=stages.recorded_readback;
    if(recorded?.status!=='RECORDED_COMPLETE_MATCH'||recorded.recorded_complete!==true||recorded.recorded_match!==true||recorded.evidence_kind!=='PERSISTED_SNAPSHOT_FLAGS_ONLY')
      return none('kein vollständiger übereinstimmender Snapshot nach Publish belegt');
    const readbackMs=recorded.matched_ms,endMs=Number(window.to_ms);
    if(!Number.isSafeInteger(readbackMs)||readbackMs<=eventTs||!Number.isSafeInteger(endMs)||endMs<eventTs)
      return none('Snapshot nicht nachweislich nach Publish gespeichert oder Zensurzeitpunkt fehlt');
    if(target!==0&&target<=0)return none('kein Lade- oder Neutralisierungsziel');
    // Require an independent, recent pre-publish measurement. A previously
    // neutral/charging battery does not become a new effect of this publish.
    const before=ts.map((t,i)=>({i,t:Number(t),v:actual[i],q:quality[i]}))
      .filter(p=>Number.isSafeInteger(p.t)&&p.t<eventTs&&eventTs-p.t<=10000)
      .sort((a,b)=>a.t-b.t);
    const lastBefore=before[before.length-1];
    // An invalid row closer to the publish invalidates the apparent baseline.
    if(!lastBefore||!Number.isInteger(lastBefore.q)||(lastBefore.q&2)===0||
       typeof lastBefore.v!=='number'||!Number.isFinite(lastBefore.v))
      return none('frischer vorheriger Istwert fehlt oder ist ungültig');
    const baseline=lastBefore.v,neutral=target===0;
    if(neutral&&Math.abs(baseline)<=30)return '0-W-Istleistung bereits vor Publish beobachtet · keine neue Neutralisierung belegt';
    if(!neutral&&baseline>30)return 'Ladung bereits vor Publish beobachtet · keine neue Ladewirkung belegt';
    // V3 quality bit 1<<1 confirms Zendure power *validity*. Historical
    // origin freshness beyond those recorded timestamps is not inferred.
    const observed=ts.map((t,i)=>({i,t:Number(t),v:actual[i],q:quality[i]}))
      .filter(p=>Number.isSafeInteger(p.t)&&p.t>eventTs&&p.t<=endMs&&
        Number.isInteger(p.q)&&(p.q&2)!==0&&typeof p.v==='number'&&Number.isFinite(p.v))
      .sort((a,b)=>a.t-b.t);
    // Two distinct fresh observations close to one another, in the same
    // uncensored window, with a recorded complete matching snapshot no later than the
    // second observation. No integration, interpolation, or causal inference.
    for(let i=1;i<observed.length;i++){
      const a=observed[i-1],b=observed[i];
      if(b.i!==a.i+1||b.t<=a.t||b.t-a.t>10000||readbackMs>b.t)continue;
      const matches=v=>neutral?Math.abs(v)<=30:v>30;
      if(matches(a.v)&&matches(b.v)){
        const delay=Math.max(0,a.t-eventTs);
        return neutral?
          `Valide 0-W-Istleistung nach Publish beobachtet (ab +${delay} ms) · keine Care-Kausalität`:
          `Valide positive Lade-Istleistung nach Publish beobachtet (ab +${delay} ms) · kein Care-Mehrertrag`;
      }
    }
    return none('keine zwei zusammenhängenden passenden Istmessungen im zensierten Fenster');
  }

  async function loadCarePublishEvidence(button){
    const eventId=Number(button.dataset.gfCareProofRequest);
    if(!Number.isSafeInteger(eventId)||eventId<=0||state.investigation!=='care'||state.careSelected===null)return;
    const box=button.closest('.gf-care-publish-row')?.querySelector('[data-gf-care-proof-result]');
    if(!box)return;
    const seq=++state.careProofSeq,careRequest=state.careRequestSeq,selected=state.careSelected;
    button.disabled=true;box.textContent='Unabhängige Command-Follow-Evidenz laden…';
    try{
      // On-demand, at most one bounded 60-s V3 Command-Follow query per click.
      // This is NOT a causal Battery-Care estimator or an additional poll.
      const details=await api(`/api/graph/v1/command-follow?event_id=${eventId}&before_ms=10000&after_ms=60000`,15000);
      if(seq!==state.careProofSeq||careRequest!==state.careRequestSeq||state.careSelected!==selected||state.investigation!=='care'||!box.isConnected)return;
      if(Number(details?.event?.event_id)!==eventId||details?.stages?.publish?.status!=='OBSERVED'){
        box.textContent='Command-Evidenz nicht eindeutig zuordenbar: NICHT AUSWERTBAR.';return;
      }
      const stage=details.stages,readback=stage.readback||{},power=stage.direction_reaction||{},assessment=stage.controller_assessment||{},window=details.window||{};
      const rows=[['Publizierter Command',`#${eventId} · PUBLISHED belegt`],
        ['Numerische Registerübereinstimmung',careReadbackLabel(readback.status)],
        ['Historische Command-State-Bewertung',recordedReadbackLabel(stage.recorded_readback)],
        ['Ereignisgebundener Readback','Siehe Dispatch-Evidenz'],
        ['Gemessene Istleistungsrichtung',carePowerLabel(power.status)],
        ['Unabhängige Istbeobachtung',carePhysicalObservation(details)],
        ['Controller-Effect-Historie',`${assessment.status||'UNKNOWN'} (nur gespeicherte Controllerbewertung)`],
        ['Systemwirkung',stage.system_effect?.status||'NOT_EVALUABLE'],
        ['Evidenzabdeckung',details.evidence_quality||'UNKNOWN'],
        ['Folge-Publish',window.same_timestamp_publish_ambiguity?'gleicher Zeitstempel – Zuordnung unbestimmt':window.publish_order_time_ambiguous?'zeitliche Dispatch-Abgrenzung nicht belegt':window.censored_by_next_publish?'Wirkungsfenster beim Folge-Publish zensiert':'keine Zensierung im Abfragefenster'],
        ['Run-Grenze',window.censored_by_run_boundary?'Auswertung auf eigenen Run begrenzt':'keine Run-Grenze im Fenster'],
        ['Care-Kausalität','NICHT NACHGEWIESEN']];
      box.innerHTML=kvRows(commandTruthRows(details.command_truth,details.event))+kvRows(rows);
    }catch(_error){
      if(seq===state.careProofSeq&&careRequest===state.careRequestSeq&&state.careSelected===selected&&state.investigation==='care'&&box.isConnected)
        box.textContent='Command-Follow-Evidenz nicht verfügbar: NICHT AUSWERTBAR.';
    }finally{if(box.isConnected)button.disabled=false;}
  }
  function renderCareEpisodeDetail(index){
    state.careProofSeq++;
    if(state.investigation!=='care')return;
    const episode=state.careEpisodes?.episodes?.[index],panel=q('#gfCareInspector'),body=q('#gfCareInspectorBody');
    state.careSelected=episode?index:null;panel.hidden=!episode;
    if(!episode){body.innerHTML='';return;}
    const rows=[['Beginn',fmtTime(episode.start_ms)],['Ende',episode.end_ms?fmtTime(episode.end_ms):'offen / rechts zensiert'],
      ['Ergebnis',episode.outcome],['Kontinuität',episode.continuity],['Historischer Config-Hash',episode.config_control_hash||'—'],
      ['Graph-Run',episode.run_id??'nicht zugeordnet'],['Gerät/Entity',episode.entity_id??'nicht eindeutig'],
      ['Physische Care-Wirkung',episode.physical_success],['Zusätzliche Care-Energie','nicht kausal nachgewiesen']];
    const attempts=(episode.phases||[]).map((phase,i)=>{
      const candidates=(phase.publish_candidates||[]).map(item=>`<div class="gf-care-publish-row"><button type="button" class="gf-button compact secondary" data-gf-care-publish="${esc(item.event_id)}" aria-label="Publish ${esc(item.event_id)} mit Command-Follow untersuchen">Publish #${esc(item.event_id)} untersuchen</button><button type="button" class="gf-button compact secondary" data-gf-care-proof-request="${esc(item.event_id)}" aria-label="Readback und Istleistung für Publish ${esc(item.event_id)} lesen">Readback / Ist ansehen</button><div class="gf-care-proof-result" data-gf-care-proof-result role="status" aria-live="polite"></div></div>`).join('');
      const levels=phase.evidence_levels||{},proofLabel=(key,fallback)=>esc(levels[key]||fallback||'NOT_EVALUABLE');
      return `<div class="gf-care-attempt"><strong>${i+1}. ${esc(carePhaseLabel(phase))}</strong><small>${esc(fmtTime(phase.ts_ms))} · Anlass ${proofLabel('TRIGGER_OBSERVED','UNKNOWN_HISTORY')} · Anforderung ${proofLabel('CARE_REQUESTED',phase.request_evidence)} · Publish ${proofLabel('COMMAND_PUBLISHED','NOT_EVALUABLE')} · Readback ${proofLabel('DEVICE_READBACK_OBSERVED',phase.device_readback)} · Istleistung ${proofLabel('PHYSICAL_POWER_OBSERVED',phase.physical_power)}</small>${candidates||'<small>Kein eindeutig zugeordneter Publish dokumentiert.</small>'}</div>`;
    }).join('');
    body.innerHTML=kvRows(rows)+`<div class="gf-care-proof-warning">Publish-Kandidaten sind <strong>keine</strong> Care-Kausalbestätigung. Fehlende Readback-/Leistungsdaten sind NICHT AUSWERTBAR, nicht fehlgeschlagene Gerätewirkung.</div>${attempts}`;
    qa('[data-gf-care-publish]',body).forEach(btn=>btn.addEventListener('click',()=>loadCommand(Number(btn.dataset.gfCarePublish))));
    qa('[data-gf-care-proof-request]',body).forEach(btn=>btn.addEventListener('click',()=>loadCarePublishEvidence(btn)));
    qa('[data-gf-care-episode]').forEach(button=>button.setAttribute('aria-pressed',String(Number(button.dataset.gfCareEpisode)===index)));
    selectCursor(episode.start_ms);openContext('inspector',true);
  }
  function renderCareEpisodes(){
    const data=state.careEpisodes,root=q('#gfCareEpisodeList'),track=q('#gfCarePhaseTrack'),summary=q('#gfCareContext'),badge=q('#gfCareStatus');
    if(state.investigation!=='care'||!data)return;
    const range=currentRange(),contexts=data.contexts||[],episodes=data.episodes||[];
    const states=Array.from(new Set(contexts.map(s=>s.state)));
    const texts=states.map(k=>CARE_CONTEXT_LABELS[k]||k);
    summary.textContent=(texts.join(' · ')||'Historische Konfiguration unbekannt')+` · Journalabdeckung: ${data.journal_coverage||'UNKNOWN_HISTORY'} · Graphabdeckung: ${data.graph_coverage||'UNKNOWN_HISTORY'}`;
    badge.textContent=data.truncated?'Teilweise Daten / gekürzt':`${episodes.length} beobachtete Fragmente`;
    if(!episodes.length){root.innerHTML='<div class="gf-context-empty">Keine belegte Care-Episode in den verfügbaren Ereignissen. Dies ist weder der Beweis für 0 Eingriffe noch für einen vollständig überwachten Zeitraum.</div>';track.innerHTML='';renderCareEpisodeDetail(-1);return;}
    const asPosition=ms=>clamp((Number(ms)-range.start)/(range.end-range.start)*100,0,100);
    track.innerHTML=episodes.flatMap((episode,i)=>(episode.phases||[]).map(phase=>{
      const end=phase.end_ms??Math.min(range.end,Number(phase.ts_ms)+120000);
      const left=asPosition(phase.ts_ms),width=Math.max(.35,asPosition(end)-left);
      return `<button type="button" class="gf-care-phase" data-care-stage="${esc(phase.stage_to)}" data-gf-care-episode="${i}" style="left:${left}%;width:${width}%" title="${esc(carePhaseLabel(phase))} · ${esc(fmtShortTime(phase.ts_ms))}" aria-label="${esc(carePhaseLabel(phase))} · ${esc(fmtTime(phase.ts_ms))}"></button>`;
    })).join('');
    root.innerHTML=episodes.map((episode,i)=>{
      const stages=(episode.phases||[]).map(phase=>carePhaseLabel(phase)).join(' → ');
      return `<button type="button" class="gf-care-episode" data-gf-care-episode="${i}" aria-pressed="false"><strong>${esc(fmtShortTime(episode.start_ms))} · ${esc(stages)}</strong><span>${esc(episode.outcome)} · ${esc(episode.classification)} · Wirkung nicht nachgewiesen</span></button>`;
    }).join('');
    qa('[data-gf-care-episode]').forEach(el=>el.addEventListener('click',()=>renderCareEpisodeDetail(Number(el.dataset.gfCareEpisode))));
  }
  async function loadCareEpisodes(range){
    state.careProofSeq++;
    const token=++state.careRequestSeq;
    state.careEpisodes=null;state.careSelected=null;q('#gfCareInspector').hidden=true;
    q('#gfCareStatus').textContent='Care-Historie laden…';q('#gfCareContext').textContent='Historischer Policy-Kontext wird geladen…';q('#gfCareEpisodeList').textContent='';q('#gfCarePhaseTrack').textContent='';
    const query=new URLSearchParams({start_ms:String(Math.round(range.start)),end_ms:String(Math.round(range.end)),limit:'250'});
    try{
      const result=await api('/api/graph/v1/battery-care-episodes?'+query,20000);
      if(token!==state.careRequestSeq||state.investigation!=='care')return;
      state.careEpisodes=result;renderCareEpisodes();
    }catch(error){
      if(token!==state.careRequestSeq||state.investigation!=='care')return;
      q('#gfCareStatus').textContent='nicht auswertbar';q('#gfCareContext').textContent='Historische Care-Evidenz konnte nicht geladen werden.';
      q('#gfCareEpisodeList').textContent='Care-Episodenabfrage nicht verfügbar: '+error.message;
    }
  }

  async function loadAll(_force=false){if(!state.manifest||!state.runtime)return;state.careProofSeq++;state.careRequestSeq++;state.commandRequestSeq++;state.commandEventId=null;state.commandNeighbors=null;renderCommandNavigation();if(state.loading){state.reloadPending=true;return;}const range=currentRange();if(range.end<=range.start||range.end-range.start>MAX_WINDOW_MS){setBusy(false);q('#gfLoadBadge').textContent='Ungültiger Zeitraum';showNotice('Ungültiger Zeitraum. Interaktive Ansichten sind auf maximal 48 Stunden begrenzt.');return;}if(state.runtime.read_mode!=='V3_NATIVE'||!state.runtime.workspace_ready){setBusy(false);q('#gfLoadBadge').textContent='Daten nicht verfügbar';showNotice(`Graph Core V3 ist nicht bereit (${state.runtime.read_mode||'UNAVAILABLE'}).`,'bad');return;}state.loading=true;const busyText=state.pendingLabel||`${INVESTIGATIONS[state.investigation].label} wird geladen…`;state.pendingLabel='';setBusy(true,busyText);showNotice('');q('#gfLoadBadge').textContent='Daten werden geladen…';const ids=selectedSeries(),params=new URLSearchParams({start_ms:String(Math.round(range.start)),end_ms:String(Math.round(range.end)),series:ids.join(','),resolution:'auto',include_context:'true'}),evidenceResolution=range.end-range.start<=2*3600000?'highres':'1min';try{const [overview,coverage,evidence]=await Promise.all([api('/api/graph/v1/overview?'+params.toString(),30000),api('/api/graph/v1/coverage?series='+encodeURIComponent(ids.join(',')),20000),api(`/api/graph/v1/evidence?start_ms=${Math.round(range.start)}&end_ms=${Math.round(range.end)}&resolution=${evidenceResolution}&series=${encodeURIComponent(ids.join(','))}`,20000)]);state.overview=overview;state.coverage=coverage;state.evidence=evidence;renderMainCharts();renderQuality();renderInvestigations();loadTriggers(range);if(state.investigation==='care')loadCareEpisodes(range);q('#gfLoadBadge').textContent=`${overview.meta?.row_count||0} Punkte · ${overview.resolution||'—'} · Cache ${overview.meta?.cache||'—'}`;}catch(error){q('#gfLoadBadge').textContent='Fehler';showNotice('Graphdaten konnten nicht geladen werden: '+error.message,'bad');}finally{state.loading=false;setBusy(false);if(state.reloadPending){state.reloadPending=false;queueMicrotask(()=>loadAll(true));}}}

  function initInfoPopovers(){const popover=q('#gfInfoPopover');function show(button){const text=INFO_TEXT[button.dataset.gfInfo];if(!text)return;popover.textContent=text;popover.hidden=false;const rect=button.getBoundingClientRect(),pageRect=q('.gf-page').getBoundingClientRect(),width=300,left=clamp(rect.left-pageRect.left+rect.width+8,8,Math.max(8,pageRect.width-width-8));popover.style.left=`${left}px`;popover.style.top=`${rect.bottom-pageRect.top+8}px`;}function hide(){popover.hidden=true;}qa('[data-gf-info]').forEach(button=>{button.addEventListener('mouseenter',()=>show(button));button.addEventListener('mouseleave',hide);button.addEventListener('focus',()=>show(button));button.addEventListener('blur',hide);button.addEventListener('click',event=>{event.stopPropagation();if(!popover.hidden&&popover.dataset.owner===button.dataset.gfInfo){hide();popover.dataset.owner='';}else{show(button);popover.dataset.owner=button.dataset.gfInfo;}});});document.addEventListener('click',event=>{if(!event.target.closest('[data-gf-info]'))hide();});}

  // A01: an unavailable CDN charting dependency must never look like a healthy
  // or merely empty history. This is a UI-only fail-closed guard; no new API
  // polls, controller commands or artificial series are introduced.
  function chartDependencyAvailable(){
    return typeof window.Chart === 'function' && typeof window.Chart.register === 'function';
  }
  function markMissingChartDependency(){
    q('#gfRuntimeBadge').textContent='Diagrammbibliothek fehlt';
    q('#gfRuntimeBadge').className='gf-badge bad';
    q('#gfLoadBadge').textContent='Diagramme nicht verfügbar';
    showNotice('Graph-Darstellung nicht verfügbar: Chart.js konnte nicht geladen werden. Bitte Netzwerk-/CDN-Zugriff prüfen und die Seite erneut laden. Es werden keine Diagrammdaten ausgewertet.','bad');
  }
  async function init(){if(!chartDependencyAvailable()){markMissingChartDependency();return;}try{state.manifest=await api('/api/graph/v1/workspace',15000);state.runtime=state.manifest.runtime||await api('/api/graph/v1/runtime',10000);q('#gfRuntimeBadge').textContent=state.runtime.read_mode||'UNAVAILABLE';q('#gfRuntimeBadge').className='gf-badge '+(state.runtime.read_mode==='V3_NATIVE'&&state.runtime.workspace_ready?'ok':'warn');state.selected=new Set([...INVESTIGATIONS.grid.power,...INVESTIGATIONS.grid.soc]);renderSeriesPicker();renderInvestigations();applyLaneLayout();syncRangeInputs();syncComparisonPeriodDefaults();renderComparisonMode();renderSelectionBar();updateCalendarNavigation();renderStateMagnifier(null);renderCompareHoverCard();initInfoPopovers();await loadAll(true);}catch(error){q('#gfRuntimeBadge').textContent='nicht verfügbar';q('#gfRuntimeBadge').className='gf-badge bad';showNotice('Graph-Workspace konnte nicht initialisiert werden: '+error.message,'bad');}}

  q('#gfCommandPrevious').addEventListener('click',()=>navigateCommand('previous'));
  q('#gfCommandNext').addEventListener('click',()=>navigateCommand('next'));
  qa('[data-gf-investigation]').forEach(button=>button.addEventListener('click',()=>{const next=button.dataset.gfInvestigation;if(next===state.investigation)return;if(state.selectionMode)setSelectionMode(false);state.careProofSeq++;state.careRequestSeq++;state.careSelected=null;state.careEpisodes=null;state.investigation=next;state.pendingLabel=`${INVESTIGATIONS[next].label} wird geladen…`;setBusy(true,state.pendingLabel);if(state.investigation!=='free')state.selected=new Set([...INVESTIGATIONS[state.investigation].power,...INVESTIGATIONS[state.investigation].soc]);resetInspectorContext();renderInvestigations();applyLaneLayout();renderSeriesPicker();loadAll(true);}));
  qa('[data-gf-preset]').forEach(button=>button.addEventListener('click',()=>setPreset(button.dataset.gfPreset)));
  qa('[data-gf-calendar-preset]').forEach(button=>button.addEventListener('click',()=>setCalendarPreset(button.dataset.gfCalendarPreset)));
  q('#gfCalendarPrev').addEventListener('click',()=>shiftCalendarWindow(-1));q('#gfCalendarNext').addEventListener('click',()=>shiftCalendarWindow(1));
  q('#gfCustomToggle').addEventListener('click',()=>{q('#gfCustomRange').hidden=!q('#gfCustomRange').hidden;if(!q('#gfCustomRange').hidden)syncRangeInputs();});
  q('#gfApplyRange').addEventListener('click',()=>{const range=validRangeFromInputs('#gfFrom','#gfTo');if(!range){showNotice('Bitte einen gültigen Zeitraum bis maximal 48 Stunden wählen.');return;}setCustomRange(range.start,range.end);q('#gfCustomRange').hidden=true;loadAll(true);});
  q('#gfRefresh').addEventListener('click',()=>loadAll(true));
  q('#gfSelectMode').addEventListener('click',()=>setSelectionMode(!state.selectionMode));
  document.addEventListener('keydown',event=>{if(event.key==='Escape'&&(state.drag||state.selectionMode)){event.preventDefault();if(state.drag)cancelSelectionDrag();else setSelectionMode(false);}});
  q('#gfZoomSelection').addEventListener('click',zoomSelection);q('#gfCompareSelection').addEventListener('click',compareSelection);q('#gfClearSelection').addEventListener('click',clearSelection);
  q('#gfSeriesSearch').addEventListener('input',renderSeriesPicker);
  qa('[data-gf-context-tab]').forEach(button=>button.addEventListener('click',()=>openContext(button.dataset.gfContextTab,false)));
  q('#gfMobileContextButton').addEventListener('click',()=>q('#gfContextPanel').classList.add('is-open'));q('#gfCloseContext').addEventListener('click',()=>q('#gfContextPanel').classList.remove('is-open'));
  q('#gfComparePeriodsMode').addEventListener('click',()=>{state.comparisonKind='periods';renderComparisonMode();});q('#gfCompareEpisodesMode').addEventListener('click',()=>{state.comparisonKind='episodes';renderComparisonMode();});
  q('#gfCompareSide').addEventListener('click',()=>setComparisonDisplay('side'));q('#gfCompareOverlay').addEventListener('click',()=>setComparisonDisplay('overlay'));
  q('#gfPeriodCurrentToA').addEventListener('click',()=>setPeriodInputs('A',currentRange()));q('#gfPeriodPreviousDay').addEventListener('click',()=>{const a=validRangeFromInputs('#gfPeriodAFrom','#gfPeriodATo');if(a)setPeriodInputs('B',{start:a.start-DAY_MS,end:a.end-DAY_MS});});q('#gfLoadPeriodComparison').addEventListener('click',loadPeriodComparison);q('#gfLoadEpisodeComparison').addEventListener('click',loadEpisodeComparison);
  q('#gfTriggerSearch').addEventListener('input',()=>renderTriggerOptions());q('#gfTriggerKindFilter').addEventListener('change',()=>renderTriggerOptions());q('#gfSimilarTriggerB').addEventListener('click',chooseSimilarTriggerB);
  qa('[data-gf-lane]').forEach(lane=>{q('[data-gf-lane-toggle]',lane)?.addEventListener('click',()=>toggleLane(lane.dataset.gfLane));qa('[data-gf-lane-move]',lane).forEach(button=>button.addEventListener('click',()=>moveLane(lane.dataset.gfLane,button.dataset.gfLaneMove==='up'?-1:1)));});q('#gfResetLayout').addEventListener('click',()=>applyLaneLayout({reset:true}));
  document.addEventListener('visibilitychange',()=>{const calendarLive=Number(state.calendarOffsetDays||0)===0&&(state.calendarPreset==='today'||state.calendarPreset==='today_yesterday');if(document.visibilityState==='visible'&&((!state.calendarPreset&&state.preset!=='48h')||calendarLive))loadAll(false);});
  let resizeTimer=null;window.addEventListener('resize',()=>{clearTimeout(resizeTimer);resizeTimer=setTimeout(()=>{if(state.overview)renderMainCharts();if(state.comparison)renderComparison();},120);});

  init();
})();
