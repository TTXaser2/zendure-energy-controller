# ZEC V18.1.0 – UML-Source-/Visualreview

**Datum:** 07.11.2026. **Release-Source:** V18.1.0 / `v18.1.0-20261107`. **Status:** `MANUAL_SOURCE_REVIEW_PASS` für die Dokumentation, **kein** Produkt-/Feld-PASS.

Controller `controller_logic.py` ist zur realen V18.0.1-Releasebasis byteidentisch (SHA256 im UML-Manifest). Für die 22 bekannten Diagramme wurde die V18.0.1-Source-Traceability gegen den neuen Baum und die B01-/Graph-/Status-Deltas differenziell überprüft. 09 und 21 wurden fachlich erweitert. Zusätzlich wurden 17 Diagrammquellen für releasekonsistente Versions-/Provenienzlabels aktualisiert; die restlichen Diagramme bleiben fachlich und dateiseitig unverändert. Alle 22 Artefakt-Sets liegen mit Source-/Render-Hash im Manifest vor. Alle betroffenen DOTs wurden per Graphviz frisch gerendert und gemeinsam mit den unveränderten Blättern visuell geprüft; ältere V18.0.1-Reviews bleiben historische Provenienz.

| ID | Thema | V18.1.0-Reviewentscheidung | Ergebnis |
|---|---|---|---|
| 01 | 01_CONTROLLER_STATE_MACHINE | UPDATED (nur Versions-/Provenienzlabel) – Regler-/Safety-/Commandzweige bleiben zu V18.0.1 unverändert; keine neuen Steuerkanten. | `SOURCE_REVIEW_PASS` |
| 02 | 02_CONTROL_CYCLE_ACTIVITY | UPDATED (nur Versions-/Provenienzlabel) – Regler-/Safety-/Commandzweige bleiben zu V18.0.1 unverändert; keine neuen Steuerkanten. | `SOURCE_REVIEW_PASS` |
| 03 | 03_CHARGE_TARGET_PIPELINE | UPDATED (nur Versions-/Provenienzlabel) – Regler-/Safety-/Commandzweige bleiben zu V18.0.1 unverändert; keine neuen Steuerkanten. | `SOURCE_REVIEW_PASS` |
| 04 | 04_HARVEST_STATE_MACHINE | UPDATED (nur Versions-/Provenienzlabel) – Regler-/Safety-/Commandzweige bleiben zu V18.0.1 unverändert; keine neuen Steuerkanten. | `SOURCE_REVIEW_PASS` |
| 05 | 05_FAST_CAPTURE_STATE_MACHINE | UPDATED (nur Versions-/Provenienzlabel) – Regler-/Safety-/Commandzweige bleiben zu V18.0.1 unverändert; keine neuen Steuerkanten. | `SOURCE_REVIEW_PASS` |
| 06 | 06_CROSS_CHARGE_ACTIVITY | UPDATED (nur Versions-/Provenienzlabel) – Regler-/Safety-/Commandzweige bleiben zu V18.0.1 unverändert; keine neuen Steuerkanten. | `SOURCE_REVIEW_PASS` |
| 07 | 07_COMMAND_LIFECYCLE_SEQUENCE | REVIEWED_UNCHANGED – Regler-/Safety-/Commandzweige bleiben zu V18.0.1 unverändert; additive UI-/B01-Ebene hat keinen neuen Eingriffspfad. | `SOURCE_REVIEW_PASS` |
| 08 | 08_COMMAND_EFFECT_RECOVERY_STATE | UPDATED (nur Versions-/Provenienzlabel) – Regler-/Safety-/Commandzweige bleiben zu V18.0.1 unverändert; keine neuen Steuerkanten. | `SOURCE_REVIEW_PASS` |
| 09 | 09_COMPONENT_MAP | UPDATED – B01-SoC-Beobachter/SQLite sowie bestehendes Statusjournal sourcegebunden; ausschließlich read-only Datenfluss. | `SOURCE_REVIEW_PASS` |
| 10 | 10_DISCHARGE_NIGHT_MANUAL_PATHS | UPDATED (nur Versions-/Provenienzlabel) – Regler-/Safety-/Commandzweige bleiben zu V18.0.1 unverändert; keine neuen Steuerkanten. | `SOURCE_REVIEW_PASS` |
| 11 | 11_AUTO_GRID_EXPORT_DETAIL | REVIEWED_UNCHANGED – Regler-/Safety-/Commandzweige bleiben zu V18.0.1 unverändert; additive UI-/B01-Ebene hat keinen neuen Eingriffspfad. | `SOURCE_REVIEW_PASS` |
| 12 | 12_AUTO_GRID_IMPORT_DETAIL | REVIEWED_UNCHANGED – Regler-/Safety-/Commandzweige bleiben zu V18.0.1 unverändert; additive UI-/B01-Ebene hat keinen neuen Eingriffspfad. | `SOURCE_REVIEW_PASS` |
| 13 | 13_FULL_OR_IDLE_DEEP_DIVE | UPDATED (nur Versions-/Provenienzlabel) – Regler-/Safety-/Commandzweige bleiben zu V18.0.1 unverändert; keine neuen Steuerkanten. | `SOURCE_REVIEW_PASS` |
| 14 | 14_NEAR_LIMIT_POWER_BALANCE | UPDATED (nur Versions-/Provenienzlabel) – Regler-/Safety-/Commandzweige bleiben zu V18.0.1 unverändert; keine neuen Steuerkanten. | `SOURCE_REVIEW_PASS` |
| 15 | 15_PRIORITY_OVERRIDE_LAYERS | UPDATED (nur Versions-/Provenienzlabel) – Regler-/Safety-/Commandzweige bleiben zu V18.0.1 unverändert; keine neuen Steuerkanten. | `SOURCE_REVIEW_PASS` |
| 16 | 16_TIMING_HYSTERESIS | UPDATED (nur Versions-/Provenienzlabel) – Regler-/Safety-/Commandzweige bleiben zu V18.0.1 unverändert; keine neuen Steuerkanten. | `SOURCE_REVIEW_PASS` |
| 17 | 17_RULE_CYCLE_MICROSCOPE | REVIEWED_UNCHANGED – Regler-/Safety-/Commandzweige bleiben zu V18.0.1 unverändert; additive UI-/B01-Ebene hat keinen neuen Eingriffspfad. | `SOURCE_REVIEW_PASS` |
| 18 | 18_REASON_LIMITER_PROVENANCE | UPDATED (nur Versions-/Provenienzlabel) – Regler-/Safety-/Commandzweige bleiben zu V18.0.1 unverändert; keine neuen Steuerkanten. | `SOURCE_REVIEW_PASS` |
| 19 | 19_HIGH_SOC_STRATEGIC_SHARE_TIME_PROFILE | UPDATED (nur Versions-/Provenienzlabel) – Regler-/Safety-/Commandzweige bleiben zu V18.0.1 unverändert; keine neuen Steuerkanten. | `SOURCE_REVIEW_PASS` |
| 20 | 20_S3_POLICY_OPT_IN | UPDATED (nur Versions-/Provenienzlabel) – Regler-/Safety-/Commandzweige bleiben zu V18.0.1 unverändert; keine neuen Steuerkanten. | `SOURCE_REVIEW_PASS` |
| 21 | 21_LIVE_STATUS_VS_CONTROL | UPDATED – asynchrone 1-s-/3-s-UI-Snapshots, G01/G02/G04, Marker-G03 unverändert, B01-Anzeige ohne neue Hardwareprobe. | `SOURCE_REVIEW_PASS` |
| 22 | 22_GRID_STALE_EVENT | UPDATED (nur Versions-/Provenienzlabel) – Regler-/Safety-/Commandzweige bleiben zu V18.0.1 unverändert; keine neuen Steuerkanten. | `SOURCE_REVIEW_PASS` |

**Feldgrenzen:** Zwei historische V18.0.0-Reserve-Neutralisierungen sind keine universelle V18.1.0-physische Wirkungsbestätigung. Echte Netzpflege-/Notlade-, Fast-Capture- und Recovery-Episoden bleiben separat offen. Herstellerkalibrierung ist nicht Teil des Controllers. Keine zusätzliche B02-Strategie und keine G03-Markergruppierung.
