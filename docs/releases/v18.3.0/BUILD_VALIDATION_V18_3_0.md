# V18.3.0 – Validierungsstatus

## Korrekturbuild 01.12.2026 – Deployment/Diagnose

Aktueller Kandidat `v18.3.0-20261201`, externe technische Freigabe und Feldabnahme separat erforderlich. Der zuvor technisch freigegebene Build `v18.3.0-20261127` bleibt unverändert archiviert: reales Update scheiterte ausschließlich am Readiness-Guard TELEMETRY_UNCERTAIN bei bekannter fehlender MQTT-Live-Evidenz; Nutzer bestätigte Wiederherstellung von V18.2.0. Kein Nachweis eines Controllerfehlers. Nutzerfreigabe: eng begrenztes Update-Opt-in `--allow-degraded-telemetry`, mit konsistentem neutralem HTTP-Readback und unveränderter Runtime-Safety; Installations-/Feldwarnung statt fiktiver Ready- oder Wirksamkeitsbestätigung. Einmaliger Rollback mit nachgelagerter rein lesender, redigierter Diagnostik; kein weiterer Restore oder Dienstneustart, Original-Exitcode erhalten. WP4 weiterhin gesperrt. Vorherige QA-Ergebnisse gelten für den jeweiligen Originalbestand, neue Build-QA wird separat gebunden.


**Aktueller Abnahmestand (QA V1.1, 01.12.2026):** Build `v18.3.0-20261127`. Vollständige aktuelle CP277-Dualregression je 2.984 Tests und 1.226 Subtests PASS; isolierte Fresh-/Update-/Rollback-/Uninstaller-Pfade geprüft. V0.8-Scope unverändert, WP4 gesperrt. Die technische Freigabe erfordert exakte final gebundene Artefakte und unabhängigen Readback; Feldstatus und öffentliche Freigabe separat. Die nachfolgenden datierten Zwischenstände sind historische Evidenz und keine gegenwärtigen offenen Pflichten allein aufgrund ihrer damaligen Statusangabe. Der folgende historische Abschnitt ist nicht der aktuelle Release-Freigabestatus.

## Historische Entwicklungs- und Abnahmebelege


**RELEASE_HOLD.** CP183 war extern verifizierter Sourcecheckpoint, kein technischer Release. CP185 rekonstruiert Dokumentationsstand ausschließlich auf CP183; CP184-ZIP nicht verfügbar. Kein berichteter CP183-Testlauf ohne Rohprotokoll als neu verifiziert ausgegeben.

Offen: vollständige reguläre und strenge Regression auf finalem Bestand, A7/Manifest/Fresh-extract/isolierter Installer einschließlich Backup/Rollback, finaler As-built-/Datenblatt-/UML-Paketabgleich, finale Ledger-/Publikationsprüfung, aktuelle Security/Publikation und verbleibende WP1–3-Abnahmepflichten. Feldstatus V18.2.0 FAIL_TOOL_CONTRACT; natürliche Care-Wirkung NOT_EVALUABLE. Kein WP4-Exit.

CP201: vollständiger UML-Gate 26/26 PASS, 19 strenge Vertragsregressionen PASS, Datenblatt-Gate PASS und Architektur-/History-Gate auf vollem Baum mit unabhängig aktivem Master-Ledger PASS. Identity-Readiness weiterhin FAIL ausschließlich SOURCE_MANIFEST_MISSING / BUILD_EVIDENCE_MISSING; keine vollständige Build- oder Feldfreigabe. CP196 korrigierte GET-Mutation im WP2-Datenwahrheitsscope, WP2 832 Tests + 7 Subtests PASS; nachfolgende scoped Safety-/Diagrammregressionen in privater Evidenz.

CP223: 217/228 ursprüngliche negative Einzelergebnisse reconciliiert, elf offen. CP224 WP3: 61/61 Tests je Modus, 26 Abnahmefälle und 9 Kanten reconciliiert. CP225 WP2: 832 Tests + 7 Subtests je Modus, 59 Fälle und 21 Kanten reconciliiert. CP226 WP1/INF: 160 PASS, 8 FAIL je Modus; fünf bereits inventarisierte Originalbefunde und drei neue INF-Testvertragsabweichungen. CP227: 164/164 zusätzliche Tests je Modus PASS, drei neue INF-Abweichungen mit lokalen Ersatzprüfungen; alte Tests unverändert, keine autorisierte Deselektion. WP1 30 Fälle / 8 Kanten und 9 C1-F/INF-Fälle reconciliiert. Kein abschließender Applicability-, Dependency-, Native-Browser-, technischer Build- oder Feld-PASS.

## CP230–CP239: aktueller Nachweisstand

- CP230: unselektierte Rohregression des CP229-Bestands, je Modus 3.160 Testfälle / 4.468 JUnit-Einzelresultate (4.236 PASS, 193 FAIL, 39 ERROR). Kein Release-PASS. Seitdem Recovery-Diagnose und Settings-CSS geändert; erneute vollständige anwendbare Regression offen.
- CP232: korrigierter Rollback-Diagnosevertrag 84/84 sowie Dokumentation/UML/Ledger 19/19 je Modus PASS. Historische Originalprovenienz CP29/CP33/CP42 wiedergewonnen. 221/228 Originalbefunde reconciliiert, sieben offene Nachweise; sechs zusätzliche CP230-Abweichungen separat ersatzgebunden. Keine endgültige Deselektion.
- CP238: genehmigte Korrektur ausschließlich in `static/settings_v2.css`; 60/60 isolierte Chromium-Geometrieprüfungen und 33/33 Interaktionen PASS. Je Python-Modus 156 PASS, zwei historische Identitäts-FAIL, 1.043 bestandene Subtests. CSS-Schriftgrößenemulation ist kein nativer Browserzoom. Native HTTP-Origin, tatsächlicher 200-%-Zoom, Safari und Assistenztechnik weiterhin offen.
- CP239: 237/237 Installerpfade und 15/15 exakte Manifest-/HOLD-Negativprüfungen PASS; je Modus 87 PASS, ein historischer Identitäts-FAIL. Integrität von 228 Originalmethoden und 732 expliziten Ersatzbindungen geprüft (keine erneute Testausführung). Gepinnter Gitleaks 8.30.1 im QA-Paket: zwei einzeln klassifizierte Registry-Fehlalarme, keine bestätigten Secrets. Kein finaler Public-Repository-Security-PASS.

Alle 295 Abnahmefälle und 64 Dependency-Kanten bleiben im privaten Register erhalten. RELEASE_HOLD, WP4 BLOCKED, finale Build-/Feld-/Publikationspflichten offen.

## CP261–CP267: aktuelle Releaseautonomie und Korrektur

Die früheren Phasenberichte oben bleiben Provenienz. Maßgeblicher aktueller QA-Vertrag ist V1.0, freigegeben 29.11.2026. CP266: vollständige aktuelle Dualregression auf 1.172-Dateien-Projektion mit echter Paho 2.1.0, je 2.942 Tests + 1.226 Subtests PASS, identische Collection, keine Fehler/Skips/Deselektion, unveränderter Sourcebestand. Nicht die finale öffentliche Sourcebasis und keine komplett neu installierte Dependencyumgebung. CP267: Credential-Header-Redaktionsfehler korrigiert; je 79 Export-/Support-/Trace- und 48 Deploymenttests regulär/streng PASS auf unabhängigem Library-Readback. Die gesamte CP266-Suite wird nicht als CP267-Vollregression ausgegeben.

Native Chromium-Navigation in der vorhandenen Umgebung administrativ blockiert; Systemd-/Broker-Installation nicht nachgewiesen. Finaler Sourcefreeze, Abhängigkeits-/Autonomie-/Paket-/Security-/Releasegates offen. RELEASE_HOLD, WP4 BLOCKED. Keine produktive Installation oder GitHub-Publikation.

## CP269–CP271: fachliche und technische Restabnahme

CP269 offline Chromium: Status/Settings 155/155, Recovery 21/21, Graph-Responsivität 105/105; 59 Tests + 9 Subtests regulär/streng. CP270 C33/C34: 224 + 4 Subtests je Modus auf unabhängigem Library-Readback. CP271 C31: 182 Tests je Modus, identische Collection und unveränderter Sourcebestand. 18 ASGI-Prüfungen auf frisch extrahiertem held QA-Paket bestanden; 237 Installationspfade, zweimal byteidentisch, keine Installation. CP271-Dokumentationsprüfung hat die erwarteten sechs veralteten UML-Sourcehashes (09/21/23/25/26) erkannt: 88 PASS, 2 FAIL und 13 Setup-ERROR; Rebind CP272 nach fachlichem Abgleich, erneuter Gate-Lauf erforderlich. Native HTTP-Origin/Storage, tatsächlicher Zoom, Safari/AT/physischer Touch, echte System-/Installationsabnahme, vollständige finale Traceability und Releasegates bleiben offen. RELEASE_HOLD, WP4 BLOCKED.


## QA V1.1 (freigegeben 30.11.2026)

Die technische Vorabnahme erfolgt mit aktueller autonomer Dualregression, Offline-Chromium, isolierten Installer-/Rollbackfixtures und finalen Paket-/Security-/Dokumentgates. Reale Systemintegration und Feldverifikation folgen bei der regulären Pi-Installation des technisch freigegebenen exakten Kandidaten. Keine zusätzliche Testinstallation als Routinepflicht; reale native Prüfungen bleiben ausdrücklich nicht als ausgeführt behauptet. Öffentliche Freigabe folgt der Feldverifizierung. RELEASE_HOLD bleibt bis zum technischen Exit aktiv; WP4 BLOCKED.
