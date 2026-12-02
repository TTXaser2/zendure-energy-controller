# ZEC V18.2.0 – technischer Release-As-built

**Stand:** 12.11.2026 · `18.2.0 / V18.2.0 / v18.2.0-20261112` · `TECHNICAL_RELEASE_READY / PRODUCTIVE_FIELD_PENDING` (technische Freigabe nur für separat verifiziertes finales Installations-ZIP).

Aktueller V18.2.0-Kandidat mit lokaler Chart.js 4.6.1 UMD, 23 sourcegebundenen UML-Blättern unter `docs/architecture/uml/`, vier unveränderten + fünfter Care-Graph-Untersuchung, begrenzten read-only Graph-V3-Abfragen und getrennten historischen Care-Evidenzstufen. **Die 23-Blatt-UML-Fachreview ist seit CP49 source-/visuell belegt (DOC_UML_RELEASE_GATE=PASS); finale Build-/Installer-/Fresh-extract-Gates und reale Pi-Feldabnahme sind nicht erbracht.** Im Unterschied zur historischen RC1-Dokumentation unten ist die reale Chart.js-Offline-Chromium-Integration auf CP41 bestanden (23 Checks; 390/1280 px).

Der Controller/Command/Safety-Code bleibt byteidentisch zur geschützten CP42-/V18.1.1-Basis.

**CP52 – Release-Integration:** Der bestehende V18.2.0-Installer besitzt Preflight vor Mutation, volles Backup, Supportdiagnose und geschützte Rollbackpfade. Hinzu kommen explizite isolierte Installationszustands-/Backup-/Restore-Vertragsprüfungen; keine reale Pi-Mutation. Die ursprüngliche RC1-Frühsperre ist im aktuellen Release-Sourcekandidaten zur regulären Freigabe vorbereitet; Manifest-/Build-/Datenblatt-Preflight blockiert weiterhin jede produktive Mutation, solange finale Paketnachweise fehlen. Die fünf Care-Evidenzstufen bleiben unverändert; Graph-, Care-, Controller- und Device-Commandproducer werden nicht geändert. Dieser technische Stand ist nicht auf dem produktiven Pi installiert. Alte Abschnitte unten bleiben als historisch datierte RC1-Provenienz stehen und dürfen nicht als aktuelle RC1-Buildidentität gelesen werden.


## Finaler technischer Releaseumfang (CP55/Build-Evidenz)

- Das installierbare Release besitzt ein exaktes Source-Manifest `V18_2_0_SOURCE_MANIFEST.sha256` und maschinenlesbare kanonische Build-Evidenz `validation/V18_2_0_BUILD_EVIDENCE.json`. Installer prüft beides mit Paket-/Lizenz-/Datenblattintegrität **vor** Produktivmutation. Die historische RC1-Frühsperre ist nur für die regulär freigegebene V18.2.0-Paketidentität aufgehoben; der fail-closed Preflight bleibt.
- Der echte lokale Chart.js-4.6.1-UMD-Browserlauf (23 Checks / 390 und 1280 Pixel) ist bereits als CP41-Nachweis gesichert. Der UML-Atlas (23 Blätter) ist source- und bildgeprüft, Datenblatt V18.2.0 in DOCX und PDF render- und versionsgeprüft.
- Beide V18.2.0-Regressionsmodi: jeweils 1.189 geerbte Tests + 1.286 Subtests und 340 aktuelle Tests + 67 Subtests, 0 Fehler. Genau 58 historische RC1-Originalprüfungen in der aktuellen Pytest-Suite sind mit individuellen AST-Hashes und ausgeführten Ersatztests als nicht anwendbar abgegrenzt; **nicht als PASS gezählt**. Historische Originale unverändert.
- Isolierte Installer-, Backup- und Restore-Vertragsprüfung: PASS in temporären Fixtures; **kein echter Systemdienst-, Produktiv-Pi- oder physischer Rollback-Test**. Die gesonderte Feldabnahme des Raspberry Pi 3B+ sowie natürliche Battery-Care-Physik bleiben `FIELD_EVIDENCE_PENDING` / `NOT_EVALUABLE`.
- **Keine Änderungen** an den sieben geschützten Regler-/Safety-/Device-Command-Modulen; geerbene Graph-Producer ohne Eingriff. Vier Bestandsuntersuchungen und die neue fünfte Care-Untersuchung stehen unter der freigegebenen Quellen-/Evidenzbegrenzung.

Die nachstehenden datierten RC1-Abschnitte sind **historische Provenienz** (nicht der aktuelle Freigabestatus) und bleiben vollständig erhalten.

## Historischer RC1-Befund (beibehalten als Provenienz)

# ZEC V18.2.0 RC1 – Source-gebundener As-built (nicht freigegeben)

**Status:** `AS_BUILT_RC1_SOURCE_AUDIT / RELEASE_HOLD / NOT_INSTALLABLE` · 12.11.2026.
**Build:** `18.2.0`, Label `V18.2.0`, ID `v18.2.0-20261111-rc1` (`version.py`).
**Vorversion:** V18.1.1, reale allgemeine Feldabnahme vom 07.11.2026. Der aktuelle Pi wurde durch diese Dokumentation nicht verändert.
**Quellenhierarchie:** kanonischer Index `00`, Master-Ledger `05`, Freigabeprozess `01`/`06`; diese As-built ist keine zweite Roadmap.

## Implementierte Erweiterungen des bestehenden Sourcebaums

1. **Battery-Care-Reservejournal:** `operational_events.py` verwendet den realen `state.snapshot()`-Datenvertrag für `zendure_system_signed_power` und `command_effect_state_category`; Readback, gültige Istleistung und Neutralisierungsbeobachtung sind getrennte Bedingungen. Informative offene Journalereignisse werden in `static/status_v2.js` nicht wie Warnungen eingefärbt. Tests: `tests/test_v18_2_0_journal_snapshot_contract.py`.
2. **Historische Care-Policy:** `graph_config_timeline.py` persistiert den Ladeleistungs-Cap mit eigener Known-Semantik. Historisches unbekanntes NULL ist nicht dasselbe wie nachweislich ungesetzter Cap; keine rückwirkende Defaultannahme. `graph_battery_care_context.py` wertet Saison, Zeitzone, DST und Policyhistorie aus. Tests: `tests/test_v18_2_0_care_cap_timeline.py`, `tests/test_v18_2_0_care_context_block0.py`.
3. **Care-Episoden:** `graph_battery_care_crossdb.py` und `graph_battery_care_episodes.py` korrelieren Journal-Stufenwechsel mit Graph V3 ausschließlich bounded/read-only. Zyklus-/Runidentität, Policy, Retention, GAP und Nachweisqualität bestimmen Grenzen. PV-HOLD-Retry setzt zusätzliche gültige SoC-Fortdauer voraus; Quellfrische/Kausalität bleibt unbewiesen. Tests: `test_v18_2_0_care_crossdb_block0.py`, `test_v18_2_0_care_episode_assembly.py`, `test_v18_2_0_care_pv_hold_retry.py`, `test_v18_2_0_care_stage_chain_integrity.py`.
4. **Graph/UI:** Fünfte Untersuchung „Battery Care verstehen“ als Ereignis-/Kontextansicht, nicht als erdichtete numerische Serie. Vier frühere Untersuchungen bleiben. Historischer Inspector, verbesserte Hoverkarten, Markierungsabbruch, Command-Publish-Nachbarn und on-demand Readback/Istleistungsbeobachtung. Sourcepfade `graph_ui/page.py`, `static/graph_v14_1.js/.css`, `graph_query_service.py`, `web_ui.py`. Browser- und API-Tests verwenden teilweise simulierte Chart-Skalierung; **reale Chart.js-Parität offen**. Seit CP35 zeigt die Graphseite fehlende/ungültige Chart.js im Browser explizit an und startet dann keine Graph-API-Abfrage; nachgewiesen ist nur das Fehlverhalten, nicht das echte Chart-Rendering.
5. **RC1-Installer/QA:** `tools/install_zendure_controller.sh` blockiert Installation vor Mutation (`RELEASE_HOLD`, Exit 78), inklusive Preflight/Fresh-Install. `tools/v18_2_field_acceptance.py` prüft versionsgebundene Verträge ohne Feldfreigabe. Historische Originaltests bleiben erhalten; 99 Altfälle einzeln inventarisiert, 93 mit Ersatz-/Anwendbarkeitsentscheidungen, sechs finale Releasefälle offen. RC1-inherente Bestandssuite CP32: je 1.181 Tests + 1.266 Subtests in regular/strict, V18.2.0 Strict: 345 Tests + 47 Subtests. **Nicht** finale Release-QA.

## Beweisgrenzen und unveränderte sicherheitsrelevante Pfade

- `controller_logic.py`, `battery_care_policy.py`, `battery_care_stage_events.py` und der Graph-V3-Producer sind nach den bisherigen CP-Vergleichen gegenüber der freigegebenen Produktbasis geschützt; diese Dokumentation ändert keinen Device-Publish-, Polling- oder Safety-Pfad.
- `TRIGGER_OBSERVED`, `CARE_REQUESTED`, `COMMAND_PUBLISHED`, `DEVICE_READBACK_OBSERVED`, `PHYSICAL_POWER_OBSERVED` sind **fünf getrennte Evidenzstufen**, keine beweisbare Care-Energiebilanz.
- Readback ist nicht physische Wirkung. Gemessene Leistung nach Publish ist ohne exklusive Ursache kein Care-Kausalitätsbeweis. Unknown/stale, GAP/Retention, Restart/Policywechsel bleiben fail-closed.
- Das Netzlade-Cap ist Teil der **historisch dokumentierten Policy**, keine neue Steuerungsanweisung dieses Releases.
- Die 40 fachlichen Abnahmefälle sind noch nicht vollständig final abgenommen; synthetische 48h-Lasttests sind kein Pi-3B+-Hardwarebenchmark. `D07`, `A01`, `P03` weiterhin OPEN_FINDING. Stufe B-Bilanz ausdrücklich DEFERRED.

## Aktuelle Source-Fingerprints (CP37-Quellenabgleich)

| Sourcepfad | SHA256 |
|---|---|
| `controller_logic.py` | `6813d7e865c4604408b1a0a7a4c965f9e45575cac3e3cfe307bf32ca7ec3b930` |
| `battery_care_policy.py` | `b21139941df7257175732b849e715c1843d3eff4ffe1428111884b594680bfc7` |
| `battery_care_stage_events.py` | `aacc519d14a7648a93c96ca5a492183065b40ef8fe973a675af12d7a0b5fb2ae` |
| `graph_battery_care_crossdb.py` | `6a4307dcd60d4095f0b3f59c98e81c3e649ad5b64ec4dc145c3c57bd77f11342` |
| `graph_battery_care_context.py` | `17f3349fd146911798d9fd459bdf1da6c2d169b24bff144e6c2e05a3bd7cdc1c` |
| `graph_battery_care_episodes.py` | `41df8eec9af64326e1bb26aefb93797d9fb46729f632a1311c9e43f4faa72128` |
| `graph_config_timeline.py` | `6d9f1f7e8a0727c58aba829acd5200b1204d992443ed49f038feda1be78678c6` |
| `graph_query_service.py` | `dd003ef4d0c43738264841c9e309ee1e5d5af888f3bb9d55b91b8f599a9f372f` |
| `web_ui.py` | `dc0fd0062490b599d678453593c0d409c1c3c4dcf4d76c10341d3de1dc4a3cf8` |
| `static/graph_v14_1.js` | `219826ae8f058f59626ba132a4b6d7689bd9eda91ec2a8e23f10643172c33c1d` |
| `graph_ui/page.py` | `f3c37bbe961393d75270cd57b4e14960d179fea064b92fcd870c3d63c6085793` |
| `static/graph_v14_1.css` | `11d842199c38abe9ade623624d705d8c58ba855cda40145afc887e157a4f4447` |
| `static/status_v2.js` | `f5c80a8514ed91c756b6f762bfc0e2f5e0b0a59f8e99d4142fae90ccfcf46a3b` |
| `operational_events.py` | `8ab74f4619a7d244d4477f63240ac4e4f3cc61282ad235f7a4f39f89a5cf36b9` |
| `tools/install_zendure_controller.sh` | `56b4277758398a201414dcef67a2532ffa3fe882ee7a9b777c489bbdc1581e43` |

## CP42 – Source-Binding-Review nach lokaler Chart.js-Einbindung und Mobile-Fix (12.11.2026)

`graph_ui/page.py` lädt Chart.js 4.6.1 UMD ausschließlich vom lokal ausgelieferten Pfad `static/vendor/chartjs/chart.umd.min.js`, keine unversionierte Runtime-CDN-Abhängigkeit. Die CSS-Mobilkorrektur in `static/graph_v14_1.css` erhält Klickbarkeit und Darstellung der fünften Untersuchung bei schmaler Bildschirmbreite. Beide neuen SHA256 sind oben auf die tatsächlichen CP41-Dateibytes gebunden. Der echte Offline-Chromium-Test (390/1280 px, reale Graph-V3-/Care-HTTP-Routen, Canvas-Pixelprüfung und unveränderte Test-SQLite) erzielte 23 Checks PASS. Dies ist **A01-Teilnachweis** und noch keine Pi-3B+-Budget-, Datenblatt-/UML-Fach- oder Installerfreigabe. Die alten CP37-Fingerprints bleiben historische Evidenz, werden nicht rückwirkend umgeschrieben.

## Release-Entscheidung

`SOURCE_IMPLEMENTED_PARTIAL / DOCS_RC1_DRAFT / RELEASE_HOLD`. Dieser Text ist ein versionierter RC1-As-built-Entwurf, nicht eine tatsächlich installierte/feldabgenommene V18.2.0. Manuelle Fach-/UML-Review und finale Build-/Installer-/Feldgates stehen aus.
