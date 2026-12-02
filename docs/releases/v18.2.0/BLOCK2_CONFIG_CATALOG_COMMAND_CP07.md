# ZEC V18.2.0 Block 2 – historischer Care-Inspector, Freies Lagebild, Publish-Navigation

**Status:** `SOURCE_IMPLEMENTED / FOCUSED_TEST_PASS / RELEASE_HOLD`; produktives V18.1.1 bleibt unberührt. Die zugrunde liegende Fachfreigabe 08.11.2026 umfasst ausschließlich additive read-only UI-/Diagnosefunktionen.

## Historische Care-Config

`graph_query_service.inspector()` liefert die historische `graph_config_timeline`-Zeile zum Cursorzeitpunkt. `static/graph_v14_1.js::historicalCareRows()` zeigt in einer getrennten Gruppe Aktivierung, Saison, R/N/E und Netzlade-Cap. Für `known=false` oder fehlende Rows ist Aktivierung **unbekannt**, nicht ausgeschaltet. `care_grid_cap_known=false` ergibt „historisch unbekannt“, `true+NULL` hingegen „kein Cap hinterlegt“. Migrations- und Quellenkontext bleiben durch die vorherige CP02-Source erhalten. Es erfolgt weder aktuelle Settings-Rückfüllung noch ein zusätzlicher Sensorpoll. Die alten Min-/Max-/Nachtzeilen bleiben in derselben Reihenfolge unverändert.

## Freies Lagebild: vollständiger katalogbezogener Producer-/Consumer-Audit

Kanonische Daten-Source: `graph_core_v3.py::SYSTEM_SERIES/ENTITY_SERIES` mit persistierten SQLite-Roh-/1min-Spalten; Producer `graph_core_v3_live.py`, Query `graph_query_service.py::catalog/overview` und UI `graph_workspace.py::_decorate_catalog` / `static/graph_v14_1.js::renderSeriesPicker`. Das maschinenlesbare Ergebnis steht in `FREIES_LAGEBILD_CATALOG_AUDIT.json`, Test in `tests/test_v18_2_0_block2_config_command_catalog.py` und ausführbarer Prüfer in `tools/v18_2_0_block2_catalog_audit.py`.

| Klasse | Inventarergebnis | Entscheidung |
|---|---|---|
| System-Nummerik | 17 V3-Serien, W / %, persistierte Skalierung 0.1 W bzw. 0.1 %-Punkte | Alle bereits im vorhandenen Katalog, kein zweiter Serienpfad |
| Entity-Nummerik | 4 V3-Serien (Istleistung, SoC, Ziel, Readback) | Via historisch vorhandener Entity-Provenienz; keine Geräteexistenz aus Catalog alleine behaupten |
| Care-Aktivierung/Saison/R/N/E/Cap | `graph_config_timeline` – historisierte Konfiguration, keine Zeitreihe kontinuierlicher physischer Messung | Inspector/Kontext, keine Pseudolinie |
| Care-Stufen/Reserve-Incidents | `operational_events` und Stage-Transitions, episodische Ereignisse | fünfte Care-Untersuchung/Spur nach Block 3, nicht Freies-Metrik |
| CONTROL_REASON, LIMITER, COMMAND_EFFECT, Mode, Intent | Kategorische Graph-V3-Intervalle | Bestehende Zustandsspuren/Inspector; keine Ordinal-Zahlenlinien |
| B01 Volladungsbeobachtung / Echtzeitdiagnose | nicht als historisierte `SYSTEM_SERIES` belegt | keine zurückdatierte numerische Kurve |
| Weitere Runtime-Settings/Guards und optionaler Geräte-Readback | nur dort graphbar, wo V3 tatsächlich numerisch historisiert und Quality/Entity gebunden ist | keine neuen Katalogelemente aus reinen Snapshotfeldern |

V3-Katalog-Metadaten beweisen nicht, dass der gewählte Zeitraum über `AVAILABLE`-Coverage verfügt. Bestehender 48-h-/18-Serien-/Evidence-/Retention-Vertrag bleibt unverändert. Ein auditierter **nicht hinzugefügter** Care-Serienkanal ist fachlich korrekt, kein fehlendes Feature.

## Publish-Navigation

Neue ausschließlich lesende `GraphQueryService.command_publish_neighbors()` und GET `/api/graph/v1/command-publish-neighbors`. Im bis 48 h begrenzten aktiven Zeitfenster werden nur persistierte `PUBLISHED`-Einträge derselben Run-ID und Entity-ID akzeptiert. Sortierung strikt `(ts_ms,event_id)`; IDs dürfen Lücken oder Zeitumordnung enthalten. Fehlender Run, ungültiges Ereignis oder Ereignis außerhalb der Auswahl führen zu fachlich definierten Fehlern. `NULL`-Entity wird als eigene exakte Identitätsklasse behandelt (keine Vermischung). Zwei SQL-Nachbarschaftsabfragen `LIMIT 1` statt Historienvollscan; WAL-lesend mit bestehendem V3-Conn-Vertrag. Navigation lädt weiterhin den unveränderten `command_follow(event_id=...)`-Renderer. Das Ergebnis macht explizit **keinen** Wirkungs-/Care-Kausalitätsnachweis. JS-Requestgeneration schützt gegen verspätete Antworten, bei einem anderen Untersuchungszeitraum wird die Navigation invalidiert, Vor-/Zurück-Tasten einschließlich Tastatur und Disabled-Grenzen sind geprüft.

## Fokussierte Evidenz und Restprüfungen

`tests/test_v18_2_0_block2_config_command_catalog.py`: 5 Python-Tests für reale V3-Schemafixtures, HTTP-Route, Kontextgrenzen, identische Timestamps/ID-Lücken, Config-NULL und Katalogsemantik. `tools/v18_2_0_block2_browser_smoke.py`: echter Chromium-DOM-/CSS-Test bei 1280/390 px mit Mock-Zeitskala und synthetischen APIs, inkl. Race-Response und Keyboard. Browserbelege in `docs/releases/v18.2.0/browser_evidence/`. Original-Graph-Chart.js-Line-Provenienz, 200%-Schrift/A11y/Touch, 40-Fälle-Abnahme und beide vollständigen Gesamtregressionen sind noch `PENDING`; daher kein Release-PASS.

**Protected Bytehash:** `controller_logic.py`, `state.py`, Battery-Care-Policy, Hardware-/Modbus-/MQTT-/Command-Publisher bleiben gegenüber V18.1.1 unverändert. Genauere Dateihashes werden beim CP07-Checkpoint referenziert.
