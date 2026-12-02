# ZEC V18.1.1 – 22-Blatt UML Source-/Visualreview

**Stand:** V18.1.1 / `v18.1.1-20261107`; 07.11.2026. 22 Source-Traces und entsprechende DOT/SVG/PNG geprüft. Kein Produkt-/Pi-/physischer Care-Effekt-PASS. Die einzige fachliche Änderung in Diagrammen betrifft 09/21; die übrigen bearbeiteten DOTs tragen nur die neue Releaseidentität. `controller_logic.py` bleibt byteidentisch zur feldabgenommenen V18.1.0-Basis.

| ID | Thema | Entscheidung | Evidenz |
|---|---|---|---|
| 01 | `01_CONTROLLER_STATE_MACHINE` | UPDATED | V18.1.1: only current release label/provenance refreshed; controller/command/safety semantics byte-identical to V18.1.0. Source/Render SHA256: `manifest.json`; `SOURCE_REVIEW_PASS` |
| 02 | `02_CONTROL_CYCLE_ACTIVITY` | UPDATED | V18.1.1: only current release label/provenance refreshed; controller/command/safety semantics byte-identical to V18.1.0. Source/Render SHA256: `manifest.json`; `SOURCE_REVIEW_PASS` |
| 03 | `03_CHARGE_TARGET_PIPELINE` | UPDATED | V18.1.1: only current release label/provenance refreshed; controller/command/safety semantics byte-identical to V18.1.0. Source/Render SHA256: `manifest.json`; `SOURCE_REVIEW_PASS` |
| 04 | `04_HARVEST_STATE_MACHINE` | UPDATED | V18.1.1: only current release label/provenance refreshed; controller/command/safety semantics byte-identical to V18.1.0. Source/Render SHA256: `manifest.json`; `SOURCE_REVIEW_PASS` |
| 05 | `05_FAST_CAPTURE_STATE_MACHINE` | UPDATED | V18.1.1: only current release label/provenance refreshed; controller/command/safety semantics byte-identical to V18.1.0. Source/Render SHA256: `manifest.json`; `SOURCE_REVIEW_PASS` |
| 06 | `06_CROSS_CHARGE_ACTIVITY` | UPDATED | V18.1.1: only current release label/provenance refreshed; controller/command/safety semantics byte-identical to V18.1.0. Source/Render SHA256: `manifest.json`; `SOURCE_REVIEW_PASS` |
| 07 | `07_COMMAND_LIFECYCLE_SEQUENCE` | REVIEWED_UNCHANGED | V18.1.1: DOT/SVG/PNG byteidentisch zur V18.1.0-Basis. Keine neuen Regler-/Safety-/Commandkanten. Source/Render SHA256: `manifest.json`; `SOURCE_REVIEW_PASS` |
| 08 | `08_COMMAND_EFFECT_RECOVERY_STATE` | UPDATED | V18.1.1: only current release label/provenance refreshed; controller/command/safety semantics byte-identical to V18.1.0. Source/Render SHA256: `manifest.json`; `SOURCE_REVIEW_PASS` |
| 09 | `09_COMPONENT_MAP` | UPDATED | V18.1.1: Pi current/historic throttle UI-classifier source-bound; 1-s/3-s and existing B01 read-only observer preserved, controller untouched. Source/Render SHA256: `manifest.json`; `SOURCE_REVIEW_PASS` |
| 10 | `10_DISCHARGE_NIGHT_MANUAL_PATHS` | UPDATED | V18.1.1: only current release label/provenance refreshed; controller/command/safety semantics byte-identical to V18.1.0. Source/Render SHA256: `manifest.json`; `SOURCE_REVIEW_PASS` |
| 11 | `11_AUTO_GRID_EXPORT_DETAIL` | REVIEWED_UNCHANGED | V18.1.1: DOT/SVG/PNG byteidentisch zur V18.1.0-Basis. Keine neuen Regler-/Safety-/Commandkanten. Source/Render SHA256: `manifest.json`; `SOURCE_REVIEW_PASS` |
| 12 | `12_AUTO_GRID_IMPORT_DETAIL` | REVIEWED_UNCHANGED | V18.1.1: DOT/SVG/PNG byteidentisch zur V18.1.0-Basis. Keine neuen Regler-/Safety-/Commandkanten. Source/Render SHA256: `manifest.json`; `SOURCE_REVIEW_PASS` |
| 13 | `13_FULL_OR_IDLE_DEEP_DIVE` | UPDATED | V18.1.1: only current release label/provenance refreshed; controller/command/safety semantics byte-identical to V18.1.0. Source/Render SHA256: `manifest.json`; `SOURCE_REVIEW_PASS` |
| 14 | `14_NEAR_LIMIT_POWER_BALANCE` | UPDATED | V18.1.1: only current release label/provenance refreshed; controller/command/safety semantics byte-identical to V18.1.0. Source/Render SHA256: `manifest.json`; `SOURCE_REVIEW_PASS` |
| 15 | `15_PRIORITY_OVERRIDE_LAYERS` | UPDATED | V18.1.1: only current release label/provenance refreshed; controller/command/safety semantics byte-identical to V18.1.0. Source/Render SHA256: `manifest.json`; `SOURCE_REVIEW_PASS` |
| 16 | `16_TIMING_HYSTERESIS` | UPDATED | V18.1.1: only current release label/provenance refreshed; controller/command/safety semantics byte-identical to V18.1.0. Source/Render SHA256: `manifest.json`; `SOURCE_REVIEW_PASS` |
| 17 | `17_RULE_CYCLE_MICROSCOPE` | REVIEWED_UNCHANGED | V18.1.1: DOT/SVG/PNG byteidentisch zur V18.1.0-Basis. Keine neuen Regler-/Safety-/Commandkanten. Source/Render SHA256: `manifest.json`; `SOURCE_REVIEW_PASS` |
| 18 | `18_REASON_LIMITER_PROVENANCE` | UPDATED | V18.1.1: only current release label/provenance refreshed; controller/command/safety semantics byte-identical to V18.1.0. Source/Render SHA256: `manifest.json`; `SOURCE_REVIEW_PASS` |
| 19 | `19_HIGH_SOC_STRATEGIC_SHARE_TIME_PROFILE` | UPDATED | V18.1.1: only current release label/provenance refreshed; controller/command/safety semantics byte-identical to V18.1.0. Source/Render SHA256: `manifest.json`; `SOURCE_REVIEW_PASS` |
| 20 | `20_S3_POLICY_OPT_IN` | UPDATED | V18.1.1: only current release label/provenance refreshed; controller/command/safety semantics byte-identical to V18.1.0. Source/Render SHA256: `manifest.json`; `SOURCE_REVIEW_PASS` |
| 21 | `21_LIVE_STATUS_VS_CONTROL` | UPDATED | V18.1.1: live/structure grid renderer ownership, source health vs number color, confirmed HOLD reasons; no polling or command changes. Source/Render SHA256: `manifest.json`; `SOURCE_REVIEW_PASS` |
| 22 | `22_GRID_STALE_EVENT` | UPDATED | V18.1.1: only current release label/provenance refreshed; controller/command/safety semantics byte-identical to V18.1.0. Source/Render SHA256: `manifest.json`; `SOURCE_REVIEW_PASS` |

**Abgrenzung:** Neue Pi-Resource-, Grid-Farb- und HOLD-Texte sind ausschließlich Diagnose und Darstellung; kein neues Gerätetelegramm/Controllerkommando. Historische Software-/Hardware-Episoden bleiben als Provenienz, selbst bei Current-Health=OK. Reale V18.1.1-Feldabnahme und natürliche Battery-Care-Physik-Episoden ausstehend.
