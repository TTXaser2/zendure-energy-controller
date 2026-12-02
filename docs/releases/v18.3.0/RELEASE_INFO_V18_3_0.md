# V18.3.0 – Releaseumfang

## Korrekturbuild 01.12.2026 – Deployment/Diagnose

Aktueller Kandidat `v18.3.0-20261201`, externe technische Freigabe und Feldabnahme separat erforderlich. Der zuvor technisch freigegebene Build `v18.3.0-20261127` bleibt unverändert archiviert: reales Update scheiterte ausschließlich am Readiness-Guard TELEMETRY_UNCERTAIN bei bekannter fehlender MQTT-Live-Evidenz; Nutzer bestätigte Wiederherstellung von V18.2.0. Kein Nachweis eines Controllerfehlers. Nutzerfreigabe: eng begrenztes Update-Opt-in `--allow-degraded-telemetry`, mit konsistentem neutralem HTTP-Readback und unveränderter Runtime-Safety; Installations-/Feldwarnung statt fiktiver Ready- oder Wirksamkeitsbestätigung. Einmaliger Rollback mit nachgelagerter rein lesender, redigierter Diagnostik; kein weiterer Restore oder Dienstneustart, Original-Exitcode erhalten. WP4 weiterhin gesperrt. Vorherige QA-Ergebnisse gelten für den jeweiligen Originalbestand, neue Build-QA wird separat gebunden.


**Aktueller Abnahmestand (QA V1.1, 01.12.2026):** Build `v18.3.0-20261127`. Vollständige aktuelle CP277-Dualregression je 2.984 Tests und 1.226 Subtests PASS; isolierte Fresh-/Update-/Rollback-/Uninstaller-Pfade geprüft. V0.8-Scope unverändert, WP4 gesperrt. Die technische Freigabe erfordert exakte final gebundene Artefakte und unabhängigen Readback; Feldstatus und öffentliche Freigabe separat. Die nachfolgenden datierten Zwischenstände sind historische Evidenz und keine gegenwärtigen offenen Pflichten allein aufgrund ihrer damaligen Statusangabe. Der folgende historische Abschnitt ist nicht der aktuelle Release-Freigabestatus.

## Historische Entwicklungs- und Abnahmebelege


Kandidat `v18.3.0-20261127`; RELEASE_HOLD. Letztes reales Produkt: V18.2.0. WP1 UI/Settings, WP2 Kommunikations-/Diagnosepfade, WP3 Graph-/Herstellerbeobachtung, WP5 Paketierung/Releaseevidenz im genehmigten V0.8-Scope. WP4 gesperrt; C2/B2 und zusätzliche RPC-/SetConfig-/HEMS-Funktionen zurückgestellt. Keine vollständige Abnahme oder Publikation. Endgültige deutsche Release Notes, Hardware-/Voraussetzungen und Screenshots gegen freigegebenen Bestand erstellen.

## Zusätzliche freigegebene Korrekturen im Kandidaten

- Robusterer Update-Rollback mit Prüfung des lokalen Backups, separatem Staging, erhaltener privater Recovery-Kopie und korrekter Unterscheidung zwischen Installationsfehler und Rollback-Ergebnis.
- Settings-Header und Save-Bar: bessere Umbrüche und Erreichbarkeit auf schmalen und kurzen Bildschirmen sowie bei vergrößerter Schrift. Keine Änderung an Settings-Commit-Semantik oder Regelungs-/Kommunikationspfaden durch diese Layoutkorrektur.

Lokale QA dokumentiert in den technischen Notizen und im Validierungsstatus; native Browser-, finale Release- und Feldabnahme nicht behauptet.

## Diagnose- und QA-Nachtrag 30.11.2026

- Der gemeinsame Support-/Trace-/Resync-Redaktor schützt jetzt zusätzlich strukturierte HTTP-Authentifizierungs- und Sessionheader (Authorization, Proxy-Authorization, Cookie, Set-Cookie) sowie erkannte eingebettete und rohe Headerwerte. Unabhängige Mess-/Source-/Validitätsdiagnosen bleiben erhalten. Keine Änderung der Regelung oder Gerätekommunikation.
- Die aktuelle Software-QA verwendet keine historischen Entwicklungsarchive als Laufzeitvoraussetzung. Technische Releaseabnahme, native Browser-/Systemprüfungen und finale Paket-/Securityprüfung bleiben offen.

## Weitere Abschlusskorrekturen

- Verbesserter Umbruch bestehender Speicherwert-Beschriftungen und Werte in engen Statuskarten.
- Robustere Verarbeitung historischer CSV-Dateien mit JSON-Diagnosefeldern; gespeicherte AC-/SOC-Herkunft und AC-Gültigkeit bleiben auch in Legacy-Lesepfaden unterscheidbar. Alte Daten ohne Beleg bleiben unbekannt.
- Zusätzliche Redaktion eingebetteter HTTP-Authentifizierungs-/Cookie-Header bei Erhalt der JSON-Diagnosestruktur.


## QA V1.1 (freigegeben 30.11.2026)

Die technische Vorabnahme erfolgt mit aktueller autonomer Dualregression, Offline-Chromium, isolierten Installer-/Rollbackfixtures und finalen Paket-/Security-/Dokumentgates. Reale Systemintegration und Feldverifikation folgen bei der regulären Pi-Installation des technisch freigegebenen exakten Kandidaten. Keine zusätzliche Testinstallation als Routinepflicht; reale native Prüfungen bleiben ausdrücklich nicht als ausgeführt behauptet. Öffentliche Freigabe folgt der Feldverifizierung. RELEASE_HOLD bleibt bis zum technischen Exit aktiv; WP4 BLOCKED.
