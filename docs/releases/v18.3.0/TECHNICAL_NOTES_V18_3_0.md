# V18.3.0 – technische Notizen

## Korrekturbuild 01.12.2026 – Deployment/Diagnose

Aktueller Kandidat `v18.3.0-20261201`, externe technische Freigabe und Feldabnahme separat erforderlich. Der zuvor technisch freigegebene Build `v18.3.0-20261127` bleibt unverändert archiviert: reales Update scheiterte ausschließlich am Readiness-Guard TELEMETRY_UNCERTAIN bei bekannter fehlender MQTT-Live-Evidenz; Nutzer bestätigte Wiederherstellung von V18.2.0. Kein Nachweis eines Controllerfehlers. Nutzerfreigabe: eng begrenztes Update-Opt-in `--allow-degraded-telemetry`, mit konsistentem neutralem HTTP-Readback und unveränderter Runtime-Safety; Installations-/Feldwarnung statt fiktiver Ready- oder Wirksamkeitsbestätigung. Einmaliger Rollback mit nachgelagerter rein lesender, redigierter Diagnostik; kein weiterer Restore oder Dienstneustart, Original-Exitcode erhalten. WP4 weiterhin gesperrt. Vorherige QA-Ergebnisse gelten für den jeweiligen Originalbestand, neue Build-QA wird separat gebunden.


**Aktueller Abnahmestand (QA V1.1, 01.12.2026):** Build `v18.3.0-20261127`. Vollständige aktuelle CP277-Dualregression je 2.984 Tests und 1.226 Subtests PASS; isolierte Fresh-/Update-/Rollback-/Uninstaller-Pfade geprüft. V0.8-Scope unverändert, WP4 gesperrt. Die technische Freigabe erfordert exakte final gebundene Artefakte und unabhängigen Readback; Feldstatus und öffentliche Freigabe separat. Die nachfolgenden datierten Zwischenstände sind historische Evidenz und keine gegenwärtigen offenen Pflichten allein aufgrund ihrer damaligen Statusangabe. Der folgende historische Abschnitt ist nicht der aktuelle Release-Freigabestatus.

## Historische Entwicklungs- und Abnahmebelege


- Kandidatenidentität und Updatebasis in `version.py` und `tools/install_zendure_controller.sh`; HOLD bleibt aktiv.
- Drei Archivklassen: schlankes Installerrelease, vollständiger Sourcecheckpoint, privates QA-/History-/Evidenzarchiv. Finale Allowlist und Abhängigkeits-/Größenprüfung ausstehend.
- Extern geankerter Feldvertrag bindet freigegebene ZIP-Identität ohne zirkulären Eigenhash; read-only Feldrunner trennt Tool-/Feld-/Wirkungsbefunde.
- Öffentliche Sicherheitsprüfung, Remote-Recheck und exakter Datei-/Modus-/Binärdelta separate Gates. Keine GitHub-Publikation.

## CP212–CP227: Deployment und QA

- Update-Rollback: lokale Backup-SHA/Größe, separate Extraktion, privater `failed-tree`, Einzeldatei-Staging und Statusprüfung privilegierter Artefakte, explizite Fehlerweitergabe. Keine globale Atomarität. Zusätzlicher Speicherbedarf und manuelle Recovery: siehe Installationsentwurf.
- CP227 prüft isoliert die dynamische Auswahl ausschließlich der drei ZEC-Units, Fehlerpfade und Command-Safety. Keine reale systemd-/Mosquitto-/Pi-Abnahme.
- A7-Mitgliedschaft und Security müssen auf endgültigen Bytes erneut unabhängig geprüft werden.

## CP231 und CP237: begrenzte Korrekturen

- Recovery-Diagnostik: `rollback_result.json` protokolliert den tatsächlichen Rollback-Rückgabecode (0 bzw. ungleich 0); ohne Rollback `null`. Der ursprüngliche Installer-Exit-Code bleibt separat erhalten. Lokale Fehlerfixtures sind kein realer Pi-Readiness-Nachweis.
- Settings-Header und Save-Bar: flexible Zeilen und umbrechende Beschriftungen, eigene mobile Grid-Flächen für Suche und Konfigurationsstände, CSS-Freihaltung entsprechend der vorhandenen Höhenmessung. Bei kurzen Viewports begrenzte vertikal scrollbare Bedienelementbereiche mit nicht schrumpfenden Grid-Zeilen. Keine Änderung der Settings-Persistenz, API, JavaScript-Handler oder Command-Authority. CP238 offline Geometrie-/Interaktions-QA PASS; native Abnahmepflichten bleiben offen.
- CP239 prüfte den vorläufigen 237-Dateien-Bestand; das finale Release benötigt eine neue exakte Manifest-, Paket- und Security-Bindung.

## CP261–CP267: aktueller QA-/Security-Stand

- CP261 korrigiert den read-only Betriebsjournallesepfad; CP262 isoliert Testdaten. CP264 verwendet echte Paho-MQTT 2.1.0; CP265/266 trennen aktuelle Testpflichten von historischen Entwicklungsarchiven. CP266-Dualregression auf der verifizierten 1.172-Dateien-Projektion je 2.942 Tests + 1.226 Subtests PASS, keine Aussage über native oder finale Releaseabnahme.
- CP267 korrigiert die Behandlung der vier exakten, case-insensitiven Credential-Header in `tools/zec_support_bundle.py` für JSON/JSONL und erkannte Textsyntax. Support-ZIP und Resync-TAR.GZ werden über die bestehenden Pfade geprüft. 79 Export-/Support-/Trace- und 48 Deployment-Tests je regulär/streng PASS auf der unabhängig zurückgelesenen CP267-Kopie. Synthetische Inhalte; keine echte Credentials-/Geräte-/Brokerverbindung. Nicht als genereller Secret-Scanner für beliebige unlabelled Texte verstehen.
- Der aktive Master-Ledger-Snapshot enthält den Freigabenachtrag zum QA-V1.0-Vertrag und die CP266-Nachträge; der alte Snapshot bleibt vollständig erhalten. Die öffentliche Security-Klassifikation des endgültigen Snapshots ist offen.

## CP269–CP271: begrenzte Abschlusskorrekturen

- Status-Speicherkarten: Kollision und Überlauf der vorhandenen Textwerte behoben; 32 zusätzliche Geometrieprüfungen, CP269 59 Tests + 9 Subtests je Modus. Kein neuer Karteninhalt.
- CP270: Legacy-CSV-Import und Reason-Backfill erkennen Semikolon/Komma/Tab anhand maximal 65.536 Zeichen der Kopfzeile. Gemeinsamer Redaktor schützt auch eingebettete Digest-/Cookie-Header in JSON-Fehlermeldungen, ohne benachbarte Diagnosefelder zu beschädigen. 224 Tests + 4 Subtests je Modus.
- CP271: field-spezifische AC-/SOC-Provenienz und AC-Gültigkeit über Legacy-CSV/V2 und Status-Day-API erhalten. Nullable V2-Erweiterung ohne historische Umdeutung; fehlende oder nicht zuordenbare Belege bleiben unbekannt. 182 Tests je Modus. Keine neue Command-Authority. Diese Impact-Belege sind kein finaler Gesamtlauf.


## QA V1.1 (freigegeben 30.11.2026)

Die technische Vorabnahme erfolgt mit aktueller autonomer Dualregression, Offline-Chromium, isolierten Installer-/Rollbackfixtures und finalen Paket-/Security-/Dokumentgates. Reale Systemintegration und Feldverifikation folgen bei der regulären Pi-Installation des technisch freigegebenen exakten Kandidaten. Keine zusätzliche Testinstallation als Routinepflicht; reale native Prüfungen bleiben ausdrücklich nicht als ausgeführt behauptet. Öffentliche Freigabe folgt der Feldverifizierung. RELEASE_HOLD bleibt bis zum technischen Exit aktiv; WP4 BLOCKED.
