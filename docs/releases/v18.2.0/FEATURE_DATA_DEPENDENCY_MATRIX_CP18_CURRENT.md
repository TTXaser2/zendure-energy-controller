# ZEC V18.2.0 – Feature-Data-Dependency-Matrix CP18

**Status:** RELEASE_HOLD. 27 Kanten, drei offen (D07/A01/P03).

| Kante | Producer → Consumer | Disposition | Beleg |
|---|---|---|---|
| `J01` | ControllerState.snapshot → OperationalEventJournal reserve power | `ADAPTED` | Source: state.py; operational_events.py; Test: tests/test_v18_2_0_journal_snapshot_contract.py |
| `J02` | ControllerState.snapshot → OperationalEventJournal command effect | `ADAPTED` | Source: state.py; operational_events.py; Test: tests/test_v18_2_0_journal_snapshot_contract.py |
| `J03` | Reserve event journal → Status info/warning marker | `ADAPTED` | Source: operational_events.py; static/status_v2.js; Test: tests/test_v18_2_0_journal_snapshot_contract.py |
| `C01` | SettingsRegistry effective Care Cap → Graph config timeline store | `ADAPTED` | Source: settings_registry.py; graph_config_timeline.py; Test: tests/test_v18_2_0_care_cap_timeline.py |
| `C02` | Config hash and original parameter snapshot → Graph config timeline backfill | `ALREADY_COMPATIBLE` | Source: csv_logger.py; graph_config_timeline.py; Test: tests/test_v18_2_0_care_cap_timeline.py |
| `D01` | Care completed cycle journal → Read-only cross-DB anchor inventory | `ADAPTED` | Source: battery_care_stage_events.py; operational_events.py; graph_battery_care_crossdb.py; Test: tests/test_v18_2_0_care_crossdb_block0.py |
| `D02` | Graph V3 LIVE cycles and run ids → Read-only journal cycle correlation | `ADAPTED` | Source: graph_core_v3_live.py; graph_core_v3.py; graph_battery_care_crossdb.py; Test: tests/test_v18_2_0_care_crossdb_block0.py |
| `D03` | Graph command PUBLISHED events → Care query candidate evidence | `ADAPTED` | Source: graph_query_service.py; graph_battery_care_crossdb.py; Test: tests/test_v18_2_0_care_crossdb_block0.py |
| `D04` | Graph/journal WAL stores → Bounded read-only inspection | `ADAPTED` | Source: operational_events.py; graph_battery_care_crossdb.py; Test: tests/test_v18_2_0_care_crossdb_block0.py |
| `D05` | Graph retention/GAP/coverage → Care episode continuity | `ADAPTED` | Source: graph_evidence.py; graph_battery_care_crossdb.py; graph_battery_care_episodes.py; Test: tests/test_v18_2_0_care_episode_assembly.py |
| `D06` | Historical Care Config + Season → Care Inspector | `ADAPTED` | Source: graph_config_timeline.py; static/graph_v14_1.js; Test: tests/test_v18_2_0_block2_config_command_catalog.py; tools/v18_2_0_block2_browser_smoke.py |
| `D07` | Historical Care Stages → Fifth Battery Care investigation | `OPEN_FINDING` | Source: battery_care_stage_events.py; graph_battery_care_episodes.py; graph_ui/page.py; static/graph_v14_1.js; static/graph_v14_1.css; Test: tests/test_v18_2_0_care_episode_assembly.py; tools/v18_2_0_block3_care_browser_smoke.py; docs/releases/v18.2.0/CP11_CARE_INDEPENDENT_POWER_OBSERVATION_20261111.md; docs/releases/v18.2.0/CP12_CARE_OBSERVATION_VALIDITY_BOUNDARY_20261111.md |
| `D11` | Graph V3 command_follow persisted publish/readback/effect/censored window → Care Inspector on-demand per-candidate independent command evidence | `ADAPTED` | Source: graph_query_service.py; static/graph_v14_1.js; static/graph_v14_1.css; Test: tests/test_v18_2_0_block2_config_command_catalog.py; tools/v18_2_0_block3_care_browser_smoke.py |
| `D08` | Core V3 catalog and numeric columns → Freies Lagebild | `ALREADY_COMPATIBLE` | Source: graph_core_v3.py; graph_query_service.py; graph_workspace.py; static/graph_v14_1.js; Test: tests/test_v18_2_0_block2_config_command_catalog.py; tools/v18_2_0_block2_catalog_audit.py |
| `U01` | Graph viewport hover/selection → Four preserved investigation layouts | `ADAPTED` | Source: graph_ui/page.py; static/graph_v14_1.css; static/graph_v14_1.js; Test: tools/v18_2_0_block1_graph_browser_smoke.py |
| `U02` | Graph/state hover text → State magnifier fixed geometry | `ADAPTED` | Source: graph_ui/page.py; static/graph_v14_1.css; static/graph_v14_1.js; Test: tools/v18_2_0_block1_graph_browser_smoke.py |
| `U03` | Status and Graph cursor charts → Tooltip 28px target gap | `ADAPTED` | Source: static/graph_v14_1.css; static/graph_v14_1.js; static/status_v2.css; static/status_v2.js; Test: tools/v18_2_0_block1_graph_browser_smoke.py; tools/v18_2_0_block1_status_browser_smoke.py |
| `C03` | Graph Command publishes → Previous/next event navigation | `ADAPTED` | Source: graph_query_service.py; web_ui.py; graph_ui/page.py; static/graph_v14_1.js; Test: tests/test_v18_2_0_block2_config_command_catalog.py; tools/v18_2_0_block2_browser_smoke.py |
| `A01` | Graph/Care query → Graph API / HTTP/auth/cache | `OPEN_FINDING` | Source: web_ui.py; graph_battery_care_crossdb.py; graph_battery_care_episodes.py; static/graph_v14_1.js; Test: tests/test_v18_2_0_care_episode_assembly.py; tools/v18_2_0_block3_care_browser_smoke.py; tests/test_v18_2_0_care_real_api_integration.py; tools/v18_2_0_block3_real_api_browser_smoke.py |
| `P01` | Feature-data matrix and release process → Release dependency gate | `ADAPTED` | Source: tools/verify_feature_data_dependency_gate.py; docs/releases/v18.2.0/FEATURE_DATA_DEPENDENCY_MATRIX.md; Test: tests/test_v18_2_0_feature_dependency_gate.py |
| `P02` | Protected controller/safety/poll/command sources → V18.2.0 read-only development | `INTENTIONALLY_UNCHANGED` | Source: controller_logic.py; graph_core_v3.py; Test: tests/test_v18_2_0_care_crossdb_block0.py |
| `P03` | Release documentation + UML → V18.2.0 As-built artifacts | `OPEN_FINDING` | Source: docs/INDEX.md; version.py; Test: nicht vorhanden / offen |
| `D09` | graph_config_timeline historical effective rows → graph_battery_care_context policy-at-instant | `ADAPTED` | Source: graph_config_timeline.py; graph_battery_care_context.py; Test: tests/test_v18_2_0_care_context_block0.py |
| `D10` | historical local season MM-DD and timezone → bounded historic policy context segments | `ADAPTED` | Source: battery_care_policy.py; graph_battery_care_context.py; Test: tests/test_v18_2_0_care_context_block0.py |
| `C04` | Graph V3 canonical command_follow event/stages/window → Existing Command-Follow detailrenderer via boundary adapter | `ADAPTED` | Source: graph_query_service.py; static/graph_v14_1.js; Test: tests/test_v18_2_0_care_real_api_integration.py; tools/v18_2_0_block3_real_api_browser_smoke.py |
| `D12` | Battery Care stage journal mode/cycle + Graph V3 SOC validity/history + historical R → Read-only PV/HOLD/PV episode retry correlator and Care phase renderer | `ADAPTED` | Source: operational_events.py; graph_battery_care_crossdb.py; graph_battery_care_episodes.py; graph_battery_care_context.py; static/graph_v14_1.js; Test: tests/test_v18_2_0_care_pv_hold_retry.py; tests/test_v18_2_0_care_episode_assembly.py |

| `D13` | completed-cycle `stage_from` / `stage_to` / `source` → fail-closed Cross-DB-Episodenkette, korruptes JSON | `ADAPTED` | Source: operational_events.py; graph_battery_care_crossdb.py; graph_battery_care_episodes.py; Test: tests/test_v18_2_0_care_stage_chain_integrity.py; tests/test_v18_2_0_care_crossdb_block0.py; tests/test_v18_2_0_care_episode_assembly.py |

D07: Phase-Evidenz und vollständige Quellenfrische offen. A01: echte Chart.js-/Pi-Ressourcenprüfung offen. P03: Release-Dokumentation offen.
CP17-SoC-Validität ist keine Source-Freshness- oder kausale Care-Energie-Bestätigung.
