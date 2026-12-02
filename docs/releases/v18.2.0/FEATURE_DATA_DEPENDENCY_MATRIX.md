# V18.2.0 – FEATURE_DATA_DEPENDENCY_GATE (Block 0, CP04, WIP)

**Historische Momentaufnahme (CP04):** Die unten genannten 23 Kanten / 7 offenen Einträge sind der damalige Bearbeitungsstand. **Aktueller CP15-Stand:** 25 Kanten, 3 offene D07/A01/P03. Verbindliches laufendes Inventar: `FEATURE_DATA_DEPENDENCY_EDGES.json`, lesbar unter `FEATURE_DATA_DEPENDENCY_MATRIX_CP15_CURRENT.md`. Keine Freigabe.

**Gate:** `WIP/NOT_PASSED`; parallel maschinenlesbare `FEATURE_DATA_DEPENDENCY_EDGES.json` (23 Kanten, 7 verbleibende `OPEN_FINDING`) und `tools/verify_feature_data_dependency_gate.py`; vor Freeze müssen **alle** tatsächlichen Kanten dispositioniert und durch Tests/Sourcebelege abgedeckt sein. `OPEN_FINDING` bedeutet noch zu schließen und ist **keine Freigabe**. Master-Ledger `05` bleibt alleinige Autorität. Quelle der Matrix: V18.1.1 reale Sources und fachlich freigegebener V18.2.0-Scope.

| Producer / Source | Datenvertrag / Consumer | Disposition CP01 | Nachweis oder offener Exit |
|---|---|---|---|
| `state.py::ControllerState.snapshot` | `zendure_system_signed_power` signed W / `operational_events.py::_observe_care_reserve_reached` | ADAPTED | `tests/test_v18_2_0_journal_snapshot_contract.py`: echter Snapshot; kein erdichtetes 0 W |
| `state.py::ControllerState.snapshot` | `command_effect_state_category` / Reservejournal | ADAPTED | Echtes Snapshot-Integrationstest bestätigt Quelle; Readback und Effect separat |
| `state.py` / `operational_events.py` | Validität, 30 W, Readback, 0-W-Request / `operational_events` | ALREADY_COMPATIBLE | `tests/test_v18_0_1_care_reserve_journal.py`, `tests/test_v18_2_0_journal_snapshot_contract.py`; No-Safety-Change |
| `operational_events.py` | offene Severity=info / `static/status_v2.js` Footerpunkt | ADAPTED | Source/Test: rein informativ blau, Warnung orange, Error rot |
| `battery_care_stage_events.py` / `operational_events.py` | completed cycle Stage / historischer Care-Korrelator | ADAPTED | `graph_battery_care_crossdb.py`, `tests/test_v18_2_0_care_crossdb_block0.py`; exakter completed-cycle-Anker, Episode-Assembly weiter offen |
| Betriebsjournal SQLite/WAL | timestamp/run/entity / Graph Core V3 Query | ADAPTED | 48h/500 Events bounded read-only; exakte Cycle/Live-Run-Korrelation, fehlende Entity=unknown; `tests/test_v18_2_0_care_crossdb_block0.py`; vollständige Episode weiterhin offen |
| `graph_query_service.command_follow` | PUBLISHED, Readback, Effect / Episodenkorrelator | OPEN_FINDING | CP03 liefert nur gleichzyklische Publish-Kandidaten, KEINEN Care-Kausalbeleg; noch Command-Follow-Einzelwirkung und Zensierung nachführen |
| `settings_registry.py` | Grid-Cap nullable 1–2400 W / `graph_config_timeline` | ADAPTED | `graph_config_timeline._historical_care_grid_cap`; 26 historische Config-Tests, keine Settingsmutation |
| `settings_registry.py` | übrige Care-Settings R/N/E, Saison, enabled / historischer Care-Inspector | OPEN_FINDING | `ZEC-BL-GRAPH-BATCARE-CONFIG-001`; Rendering und saisonale Semantik folgen |
| `graph_config_timeline.py` | Nullable Legacy-Cap, separates `cap_known`, V3-Config-Segmente | ADAPTED | `tests/test_v18_2_0_care_cap_timeline.py`, Migration/Backfill/Query read-only; Graph-Inspector-UI noch OPEN_FINDING |
| `graph_config_timeline.py` + `battery_care_policy.py` | Historischer Config/Season-/DST-Kontext | ADAPTED | `graph_battery_care_context.py`, `tests/test_v18_2_0_care_context_block0.py`: unknown/off/outside/monitoring, echte lokale Mitternacht, 23/25-h-Tage; NICHT Episode/physische Wirkung |
| `csv_logger.compute_config_control_hash` | historisch hashgebundene Original-Snapshots / Config-Timeline | ALREADY_COMPATIBLE | V18.1.1-Hash umfasst Cap bereits; `test_all_seven_care_keys_change_control_hash`; kein Default-Retrofit |
| Graph V3 retention/coverage/gap | Episode boundaries, uninstrumented/unknown, graph GAPS | OPEN_FINDING | `ZEC-BL-GRAPH-BATCARE-EPISODES-001`; no retention revival, no synthetic continuity |
| `graph_core_v3.py` echte Serien | `graph_workspace.py` / Freies Lagebild / 18-Limit | OPEN_FINDING | `ZEC-BL-GRAPH-BATCARE-CATALOG-001`; kategorische Care-Stages keine fiktiven Kurven |
| `static/graph_v14_1.js` / CSS / `graph_ui/page.py` | vier Presets, stabile Hovergeometrie, Bereichsmarkierung, Inline-Cursorwerte | ADAPTED | `tools/v18_2_0_block1_graph_browser_smoke.py`; reale Browsergeometrie mit mock-Zeitskala; Full-Graph-Parität vor Freeze weiterhin Pflicht |
| `static/status_v2.js` / CSS | Mini-/SoC-Day Tooltip 28px / Desktop-Mobil | ADAPTED | `tools/v18_2_0_block1_status_browser_smoke.py`; Off-Plot-Fallback ohne Statuskarten-Höhenzuwachs, kein Zusatzpoll |
| Graph Command Publish Store | Vorheriger/Nächster PUBLISHED `(ts_ms,event_id)` | OPEN_FINDING | `ZEC-BL-GRAPH-COMMAND-SEQUENCE-001`; Kontextgleichheit, Race/Keyboard |
| `web_ui.py` / GraphAPI | autorisierte read-only Care Queries / Browser | OPEN_FINDING | `ZEC-BL-GRAPH-BATCARE-EPISODES-001`; timeout/size/security/negative scenarios |
| `docs/architecture/uml` / Datenblatt | reale V18.2.0-As-built & Sourcehash | OPEN_FINDING | `ZEC-BL-PROC-FEATURE-DATA-DEPENDENCY-001`; DOCX/PDF/UML vor Release |
| geschützte `controller_logic.py`/Command/Polling | alle Care-/Graph-/Journal-Consumer | INTENTIONALLY_UNCHANGED | protected byte SHA256 check CP01; Safety/Command keine neue Implementierungsautorität |

**Wichtige Negativfälle vor Freeze:** Care nie aktiviert, unbekannte Config, Saison-off, Stale, fehlendes Readback/Publish, Restart, Doppelzeitstempel, Gap/Retention, alte NULL-Cap-Rows, offene Randepisoden, Device-/Runwechsel, konkurrierender Ladeanlass und Legacy-Historienmigration. Neu eingeführte Consumer dürfen die Status-/Graph-/Settings-/Analytikpfade nicht ungeprüft übergehen.
