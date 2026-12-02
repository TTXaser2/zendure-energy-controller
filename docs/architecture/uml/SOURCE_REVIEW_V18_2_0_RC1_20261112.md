# V18.2.0 RC1 – UML-Sourceimpact und offener Fachreview

**Stand:** 12.11.2026; `REVIEW_DRAFT / NOT_RELEASE_APPROVED`. Die 22 vorhandenen Atlas-DOT/SVG/PNG sind weiterhin der freigegebene V18.1.1-Atlas mit dessen Manifest. **Dessen V18.1.1-Identität und historische Review-Freigabe dürfen nicht auf V18.2.0 umetikettiert werden.**

Die V18.2.0-Änderungen erweitern historische Graph-/Betriebsjournal-Consumer, nicht Controller-, Safety- und Geräte-Command-Owner. Zur transparenten Reviewvorbereitung ist ein separates neues Datenfluss-Diagramm unter `docs/releases/v18.2.0/Care_Graph_Evidence_RC1.dot` erstellt; dieses ist **kein** neues offiziell freigegebenes Atlasblatt. Der `DOC_UML_RELEASE_GATE` bleibt bis zum vollständigen, manuell fachlich geprüften V18.2.0-Atlas gesperrt.

| Blatt | Thema | Vorläufige V18.2.0-Impactentscheidung |
|---|---|---|
| 01 | `01_CONTROLLER_STATE_MACHINE` | REVALIDATION_REQUIRED (Altblatt bleibt unverändert, V18.2.0-Bezug noch offen) |
| 02 | `02_CONTROL_CYCLE_ACTIVITY` | REVALIDATION_REQUIRED (Altblatt bleibt unverändert, V18.2.0-Bezug noch offen) |
| 03 | `03_CHARGE_TARGET_PIPELINE` | REVALIDATION_REQUIRED (Altblatt bleibt unverändert, V18.2.0-Bezug noch offen) |
| 04 | `04_HARVEST_STATE_MACHINE` | REVALIDATION_REQUIRED (Altblatt bleibt unverändert, V18.2.0-Bezug noch offen) |
| 05 | `05_FAST_CAPTURE_STATE_MACHINE` | REVALIDATION_REQUIRED (Altblatt bleibt unverändert, V18.2.0-Bezug noch offen) |
| 06 | `06_CROSS_CHARGE_ACTIVITY` | REVALIDATION_REQUIRED (Altblatt bleibt unverändert, V18.2.0-Bezug noch offen) |
| 07 | `07_COMMAND_LIFECYCLE_SEQUENCE` | REVALIDATION_REQUIRED (Altblatt bleibt unverändert, V18.2.0-Bezug noch offen) |
| 08 | `08_COMMAND_EFFECT_RECOVERY_STATE` | REVALIDATION_REQUIRED (Altblatt bleibt unverändert, V18.2.0-Bezug noch offen) |
| 09 | `09_COMPONENT_MAP` | SOURCE_REVIEW_REQUIRED (UI/Consumer/Diagnose-Datenfluss) |
| 10 | `10_DISCHARGE_NIGHT_MANUAL_PATHS` | REVALIDATION_REQUIRED (Altblatt bleibt unverändert, V18.2.0-Bezug noch offen) |
| 11 | `11_AUTO_GRID_EXPORT_DETAIL` | REVALIDATION_REQUIRED (Altblatt bleibt unverändert, V18.2.0-Bezug noch offen) |
| 12 | `12_AUTO_GRID_IMPORT_DETAIL` | REVALIDATION_REQUIRED (Altblatt bleibt unverändert, V18.2.0-Bezug noch offen) |
| 13 | `13_FULL_OR_IDLE_DEEP_DIVE` | REVALIDATION_REQUIRED (Altblatt bleibt unverändert, V18.2.0-Bezug noch offen) |
| 14 | `14_NEAR_LIMIT_POWER_BALANCE` | REVALIDATION_REQUIRED (Altblatt bleibt unverändert, V18.2.0-Bezug noch offen) |
| 15 | `15_PRIORITY_OVERRIDE_LAYERS` | REVALIDATION_REQUIRED (Altblatt bleibt unverändert, V18.2.0-Bezug noch offen) |
| 16 | `16_TIMING_HYSTERESIS` | REVALIDATION_REQUIRED (Altblatt bleibt unverändert, V18.2.0-Bezug noch offen) |
| 17 | `17_RULE_CYCLE_MICROSCOPE` | REVALIDATION_REQUIRED (Altblatt bleibt unverändert, V18.2.0-Bezug noch offen) |
| 18 | `18_REASON_LIMITER_PROVENANCE` | REVALIDATION_REQUIRED (Altblatt bleibt unverändert, V18.2.0-Bezug noch offen) |
| 19 | `19_HIGH_SOC_STRATEGIC_SHARE_TIME_PROFILE` | REVALIDATION_REQUIRED (Altblatt bleibt unverändert, V18.2.0-Bezug noch offen) |
| 20 | `20_S3_POLICY_OPT_IN` | REVALIDATION_REQUIRED (Altblatt bleibt unverändert, V18.2.0-Bezug noch offen) |
| 21 | `21_LIVE_STATUS_VS_CONTROL` | SOURCE_REVIEW_REQUIRED (UI/Consumer/Diagnose-Datenfluss) |
| 22 | `22_GRID_STALE_EVENT` | REVALIDATION_REQUIRED (Altblatt bleibt unverändert, V18.2.0-Bezug noch offen) |

## Offene Freigabeschritte

1. Alle 22 kanonischen DOT/SVG/PNG-Source-Traces gegen den finalen V18.2.0-Releasebaum reviewen und versionieren; keine alte Freigabe fortschreiben.
2. `manifest.json`, `CHANGE_IMPACT.md`, `RELEASE_TRACEABILITY.md`, `INDEX.md`/HTML, relevante Handbuchlinks und Render-SHA256 mit finalem Build abgleichen.
3. Vollständiges `tools/verify_uml_release.py`-Gate inklusive manueller **fachlicher** Visualprüfung ausführen. Technischer DOT-Render allein reicht nicht.
4. `D07/A01/P03` und Pi-/Chart.js-/Feld-Reviews separat offen halten.
