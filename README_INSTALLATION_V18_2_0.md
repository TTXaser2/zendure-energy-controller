# ZEC V18.2.0 – Installationsanleitung (technisches Release)


**Releaseidentität:** `18.2.0 / V18.2.0 / v18.2.0-20261112` · `TECHNICAL_RELEASE_READY` (nur nach verifiziertem, unverändertem Paket-SHA256 und finalem Fresh-Extract-/Library-Gate). **Feldstatus:** `NOT_INSTALLED / PRODUCTIVE_FIELD_PENDING` – produktiver Raspberry Pi weiterhin V18.1.1 laut letzter realer Feldevidenz. Das technische Release ersetzt keine Installation und keinen Pi-/Battery-Care-Wirkungsnachweis. **Nicht** die Entwicklungscheckpoints CP51–CP56 installieren, ausschließlich das separat technisch freigegebene Release-ZIP.

## Installationsablauf für das separat freigegebene Release-ZIP

1. Das als installierbar ausgewiesene Paket `zendure_controller_v18_2_0.zip` herunterladen und dessen **veröffentlichten SHA256** sowie `unzip -t` prüfen. Ein Checkpoint-ZIP ist niemals ein Installationspaket.
2. Auf dem Raspberry Pi 3B+ die Release-Datei nach `/home/pi/Downloads` übertragen, im gleichen Download-Verzeichnis einmal frisch entpacken (`unzip -q zendure_controller_v18_2_0.zip`).
3. Erst nach nachgewiesener technischer Freigabe und expliziter Installationsentscheidung den regulären Installer einmal starten: `bash zendure_controller_v18_2_0/tools/install_zendure_controller.sh v18_2_0`. Der Installer enthält vor jeder produktiven Änderung vollständiges SHA-/Manifest-, Build-, Abhängigkeits- und Datenblatt-Preflight, erzeugt ein Rollback-Backup und führt den anschließenden Readiness-Test durch.
4. Bei vorhandener regulärer V18.1.1-Installation wird nur `SUPPORTED_UPDATE` unterstützt. Neue unkonfigurierte Installationen erfordern ausdrücklich `--fresh-install` und müssen den separaten Fresh-Install-Vertrag erfüllen.
5. Nach echtem Update die read-only V18.2.0-Feldabnahme aus dem installierten Paket ausführen und das persistente Installerprotokoll, Backup sowie Feld-JSON sichern. Physische Care-Netzpflege-/Notlade-/Recoveryereignisse niemals künstlich erzeugen, nur natürliche Ereignisse nach gesonderter Quellen-/Wirkungsgrenze bewerten.

**Zentrale Safety:** Fehlgeschlagene Preflights dürfen keine Geräte-/Produktivmutation auslösen. Bei Installationsfehlern werden persistente Supportevidenz und, falls bereits begonnen, Rollback erstellt. Einstellungen und Messhistorie bleiben bei einem unterstützten Update erhalten.

**Quellen:** `01_ZEC_PROJECT_RULES.md`, `06_ZEC_RELEASE_AND_HANDOVER_PROCESS.md`, `docs/ZEC_Master_Backlog.md`. Chart.js 4.6.1 ist lokal gebündelt, kein Download beim Installer.

## Abgrenzung der technischen Abnahme

Vor Freigabe wird auf isoliertem Build-Host die tatsächliche V18.2.0-Paketstruktur frisch entpackt,
Source-Manifest und maschinenlesbare Build-Evidenz geprüft sowie der Installer im
mutationsfreien Quell-/Fixturevertrag geprüft. Backup-/Restore-Fixtures erfolgen nur
unter temporären Testpfaden, nicht auf dem produktiven Raspberry Pi. Ein solcher
Fixture-Test ist **kein** realer Installations-, Backup- oder Rollback-Feldnachweis.

Die reale Installation erfolgt erst nach technischer Freigabe und ausdrücklicher
Nutzerentscheidung auf dem Pi; danach folgen Feldabnahme und natürliche
Battery-Care-Beobachtung. Keiner dieser späteren Feldnachweise wird im Build erfunden.

Für die Feldabnahme aus dem installierten Paket:
`tools/v18_2_field_acceptance.py` (mit passender `--install-report`-Referenz).

## V18.2.0 – technische Build-Evidenz und Sicherung

Die vollständige reguläre und strenge aktuelle Regression ist mit jeweils **1.189 geerbten Tests / 1.286 Subtests** und **340 aktuellen V18.2.0-Tests / 67 Subtests** dokumentiert; **58 im CP55-Source-QA-Lauf und weitere fünf beim CP56-Freeze einzeln sourcegebundene historische RC1-Prüfungen sind explizit nicht anwendbar und nicht als PASS gerechnet**. Buildnachweis: `validation/V18_2_0_BUILD_EVIDENCE.json`, Logbelege unter `validation/V18_2_0_RELEASE_QA/`. Die eigenständige Installer-Abnahme prüft Source-/Vor-Mutation-/Backup-/Rollback-Semantik einschließlich vollständiger Wiederherstellung in isolierten Fixtures, ausdrücklich nicht auf dem produktiven Pi.

Bei Updatefehler gilt der eingebaute automatische Sicherungs-/Recoverypfad; manuelle Recovery nur nach Prüfung des vom Installer erzeugten persistenten Logs, Installationsreports, Backup-Pfads und exakten Backup-SHA256. Frühere `RELEASE_HOLD`-Vorgaben in historisch mitgelieferten RC1-Dokumenten gelten nur für diese damaligen unveröffentlichten RC1-Builds und nicht für die jetzige Release-ID.
