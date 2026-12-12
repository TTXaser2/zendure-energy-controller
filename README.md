# Zendure Energy Controller – V18.4.4

**Finale Paketstufe – externe technische Freigabe erforderlich.**

V18.4.4 / `v18.4.4-20261211` · FINAL_STAGING. Updatebasis V18.4.3 / `v18.4.3-20261211` (Feldbericht 11.12.2026 15:42 MEZ FULL_READY).

- Statusfarben getrennt nach tatsächlich ausgewählter gültiger SoC-/Leistungstelemetrie, MQTT-Gerätedaten, Readiness und Commandwirkung. HTTP-API eindeutig benannt. MQTT-Stale bleibt als eigene Warnung sichtbar; keine Grünfärbung echter Safety-/Commandfehler. Warnungsgruppenzähler im Popup erläutert.
- Battery-Care-Schutzbilanz im vorhandenen Info-Popup, On-demand read-only aus bestehendem Journal; letzte Anforderung und letzte bestätigte Wirkung separat. Unvollständige Historie bleibt unbekannt. Tagesgraph unterscheidet strukturierte Reserve-Anforderung, bestätigte Neutralisierung, Stage-Wechsel und Notladevorfall/Recovery. Keine rückwirkende Care-Kausalität aus SoC-Kurven.
- Telemetriestrategie: Nur MQTT / MQTT bevorzugt mit HTTP-Fallback / HTTP bevorzugt. Bestehende Keys, Werte, Defaults, Preview-/Commit-Pfad und Expertenparameter bleiben; Diagnose separat. Fehlende HTTP-Ersatztelemetrie erhält kontextspezifische Hilfe. MQTT bleibt einziger Commandowner, keine HTTP-Writes.
- Regler-, Safety-, Command- und Recoverylogik gegenüber V18.4.3 unverändert. Kein Eingriff in bestehende Messdaten, keine Schema-/Migrationsänderung für dieses Delta. Physische Schutzwirkung aller Ladeepisoden weiterhin separat FIELD_PENDING.

CP400 fokussierte QA 118 Tests + 26 Subtests und Browser 45/45; CP402 fokussierte QA 90 Tests + 394 Subtests und Browser 21/21 bestanden. CP405: autonome Dualregression je 3.902 Tests + 1.226 Subtests bestanden. Exakte finale Paketabnahme und technische Freigabe separat erforderlich. Keine Installation aus dem Checkpoint.

- [Installation](README_INSTALLATION_V18_4_4.md)
- [Dokumentationsindex](docs/INDEX.md)
- [UML-Atlas](docs/architecture/uml/INDEX.md)
- [As-built](docs/architecture/ZEC_V18_4_4_As_Built.md)
- [Releaseumfang](docs/releases/v18.4.4/RELEASE_INFO_V18_4_4.md)
