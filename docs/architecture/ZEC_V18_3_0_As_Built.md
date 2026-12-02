# ZEC V18.3.0 – As-built

## Korrekturbuild 01.12.2026 – Deployment/Diagnose

Aktueller Kandidat `v18.3.0-20261201`, externe technische Freigabe und Feldabnahme separat erforderlich. Der zuvor technisch freigegebene Build `v18.3.0-20261127` bleibt unverändert archiviert: reales Update scheiterte ausschließlich am Readiness-Guard TELEMETRY_UNCERTAIN bei bekannter fehlender MQTT-Live-Evidenz; Nutzer bestätigte Wiederherstellung von V18.2.0. Kein Nachweis eines Controllerfehlers. Nutzerfreigabe: eng begrenztes Update-Opt-in `--allow-degraded-telemetry`, mit konsistentem neutralem HTTP-Readback und unveränderter Runtime-Safety; Installations-/Feldwarnung statt fiktiver Ready- oder Wirksamkeitsbestätigung. Einmaliger Rollback mit nachgelagerter rein lesender, redigierter Diagnostik; kein weiterer Restore oder Dienstneustart, Original-Exitcode erhalten. WP4 weiterhin gesperrt. Vorherige QA-Ergebnisse gelten für den jeweiligen Originalbestand, neue Build-QA wird separat gebunden.


**Aktueller Abnahmestand (QA V1.1, 01.12.2026):** Build `v18.3.0-20261127`. Vollständige aktuelle CP277-Dualregression je 2.984 Tests und 1.226 Subtests PASS; isolierte Fresh-/Update-/Rollback-/Uninstaller-Pfade geprüft. V0.8-Scope unverändert, WP4 gesperrt. Die technische Freigabe erfordert exakte final gebundene Artefakte und unabhängigen Readback; Feldstatus und öffentliche Freigabe separat. Die nachfolgenden datierten Zwischenstände sind historische Evidenz und keine gegenwärtigen offenen Pflichten allein aufgrund ihrer damaligen Statusangabe. Der folgende historische Abschnitt ist nicht der aktuelle Release-Freigabestatus.

## Historische Entwicklungs- und Abnahmebelege


**Build:** `v18.3.0-20261127`. As-built-Staging, UML-Einzelreview abgeschlossen; finale Paketprüfung offen. V18.2.0 ist Ausgangsbasis, nicht pauschal aktueller Nachweis.

| Bereich | Source-Einstieg | Entwicklungsgrenze |
|---|---|---|
| Steuerung, Safety, Command-Owner | `controller_logic.py`, `command_lifecycle.py`, `command_readback_evidence.py` | Keine neue WP4-/RPC-/SetConfig-Steuerfreigabe; bestehende S3-, MIN_SOC-, Cross-Charge- und Readback-Verträge. |
| Messpfade | `primary_storage_source.py`, `primary_storage_modbus.py`, `live_status.py` | Bestehende EVCC-Primärspeicher-Beobachtung nicht Interlock; 1000-ms-Livestatus und Reglerzyklus getrennt; OBIS-Parser Bestandsvertrag. |
| UI und Diagnose | `web_ui.py`, `status_page_v2.py`, `settings_registry.py` | WP1/WP2 scoped QA; native Browser-/Feldrestpflichten offen. |
| Hersteller-SoC und Primärlimits | `manufacturer_soc_status.py`, `primary_limit_capture.py`, `graph_primary_limit_history.py`, `graph_query_service.py` | Beobachtung und Provenienz, keine B2-Arbitration; unbelegte Mappingwerte UNKNOWN. |
| Paket und Feldvertrag | `tools/package_composition.py`, `tools/verify_regular_field_release.py`, `tools/regular_field_acceptance.py` | Installer-HOLD und externe Hashbindung; keine Installation oder Feldwirkung. |

[UML-Atlas](uml/INDEX.md) enthält 26 V18.3.0-gebundene Blätter mit Source-SHA und technischem Gate; alle 26 sind semantisch und visuell durch den Assistenten geprüft. Kein unabhängiger menschlicher Review und keine Feldfreigabe behauptet. Historische Herkunft und Freigabestatus sind getrennt dokumentiert. Tabelle ist Source-Einstieg, kein vollständiger As-built-Nachweis. Endgültige Beschreibung gegen finalen Tree und Trace-Matrix prüfen.

## Deployment-Recovery-Nachtrag CP212–CP227

`tools/install_zendure_controller.sh` und `tools/root_artifact_transaction.sh`: bedingte Update-Restauration mit SHA-/Größenprüfung des Backups, privatem Extraktions-Staging, Umbenennen des Zielbaums und gesonderter Root-Artefakt-Wiederherstellung. Explizite Fehlermeldung statt unbedingter Erfolgsmeldung; Starts zuvor aktiver ZEC-Units erst nach erfolgreicher Recovery-Sequenz. Keine globale Mehrdatei-Atomarität, keine neue Command-Authority. Lokale Fehlerfixtures und Dienstscope CP227 bestanden, reale Plattform- und Readiness-Evidenz offen.

## CP231–CP239: Diagnose- und Settings-Reconciliation

`tools/install_zendure_controller.sh`: getrennte Evidenz für Installationsfehler und tatsächlichen Rollback-Returncode; kein Rollback ergibt keinen numerischen Rollback-Status. `static/settings_v2.css`: ausschließlich Layout-Scope, mobile Grid-Trennung, inhaltsabhängige Zeilen und begrenzte vertikale Scrollbereiche bei kurzen Viewports. Bestehende Save-Bar-Höhenmessung und Settings-Commit-Logik bleiben unverändert. Lokale Fehlerfixtures und offline Chromium-Nachweise liegen vor, native Browser-/Plattformabnahme offen. CP239 prüfte den vorläufigen Paketbaum, nicht den finalen freigegebenen Build.

## CP261–CP267: Read-only-Journal und Diagnoseexport

Der read-only Journalpfad (`operational_events.py`, `web_ui.py`) darf bei GET keine Datenbank erzeugen oder verändern. Der gemeinsame Support-Redaktor (`tools/zec_support_bundle.py`) wird von bestehenden Support-, Trace- und Resync-Pfaden verwendet; CP267 behandelt Authentifizierungs-/Sessionheader in strukturierten und erkannten freien Textdarstellungen zusätzlich als vertrauliche Werte. Keine zusätzliche Geräteabfrage, kein Command-Owner, kein Schemawechsel. Der Redaktor ist kein allgemeiner Scanner für beliebige unlabelled Geheimnisse. Native Browser-/System-, finale Paket- und Security-Evidenz bleibt separat offen.

## CP269–CP271: Statusgeometrie und historische Datenwahrheit

Status-Speicherwerte dürfen bei engen Kartenbreiten bedarfsgerecht umbrechen; Inhalt, Safety- und Warnsemantik bleiben unverändert. Legacy-CSV-Leser und Reason-Backfill verwenden die begrenzte Kopfzeile zur Trennzeichenerkennung, nicht JSON-Nutzdaten. `measurement_db.py`, `web_ui.py`, `graph_history_runtime.py` erhalten aufgezeichnete AC-Quelle, SOC-Quelle und AC-Gültigkeit getrennt; V2 ergänzt drei nullable Felder je Raw-/Minutentabelle ohne Altzeilen-Backfill. Read-only-Leser akzeptieren unveränderte Altschemas. Minutenwerte behalten bestehende Last-written-Semantik; bei verspäteter Einfügung wird die neue Provenienz nicht fälschlich dem Maximalzeitstempel zugeordnet. V3-Quellenintervalle, Primärlimit- und Regler-/Commandpfade unverändert. Supportredaktion berücksichtigt eingebettete JSON-Header und erhält benachbarte Diagnosedaten; kein allgemeiner Scanner beliebiger unmarkierter Geheimnisse.
