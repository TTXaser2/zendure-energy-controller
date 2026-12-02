# V18.2.0 Block 3 / CP08 – konservativer Care-Episodenkern

**Status:** SOURCE_IMPLEMENTED_PARTIAL; kein Produkt-/Feld-/Release-PASS. Quelle: freigegebene V18.2.0-Fachspezifikation vom 08.11.2026, CP07 V18.2.0 auf V18.1.1. `05` bleibt Master-Ledger, vier vorhandene Graphuntersuchungen bleiben unverändert. Stage B ausdrücklich DEFERRED.

## Datenpfad

Read-only `/api/graph/v1/battery-care-episodes?start_ms=&end_ms=&limit=` → `graph_battery_care_episodes.query_care_episodes()` → bounded `query_care_crossdb()` aus CP03 sowie historische V3-Config-/Coverage-Lesefunktionen; niemals Controller-/Command-/Modbus-/MQTT-/Poll-Consumer. Zeitfenster höchstens 48h, Eventlimit 1–500, höchstens 1000 Config-Einträge und je 1000 Graph-Availability-/Retention-Barriers (bei Überschreitung fail-closed). GET erstellt keine DB und führt keine Migration aus. Bei fehlender DB: `UNKNOWN_HISTORY`, niemals `0 bestätigte Episoden`.

## Episodenbeweise

- Start nur aus `stage_anchor_proven`, einer echten `*_REQUESTED`-Transition und `ENABLED_MONITORING` am historischen Zeitpunkt. Bei unbekannter/inaktiver Policy wird ein nachgewiesener Journalevent separat als unbestätigter Anker gezeigt, nicht erfunden/gelöscht.
- Ein Container vereint echte PV→GRID→EMERGENCY-Teilversuche nur bei identischem beobachtetem LIVE-Run, streng aufsteigendem Controller-Cycle, passender Stufenkette, stabiler historischer Konfiguration und ohne bekannte Coverage-/Retention-GAP-Barriere. Konfigwechsel selbst beim Zwischenwechsel und anschließender Rückkehr zum vorigen Hash ist ein expliziter Split.
- `NONE`/`RESERVE_POLICY` beendet die beobachtete Anforderung **ohne Erfolgsnachweis**. `STOP_HOLD` = unterbrochen. Fehlende Continuity = INCOMPLETE; Auswahl rechts/links zensiert.
- `PUBLISHED` im selben Controller-Cycle bleibt Kandidat mit `publish_causality=NOT_PROVEN`. Kommandowirkung, Readback, positive Istleistung und kausale Care-Energie werden im neuen Backend nicht behauptet; diese Evidenzkette benötigt den kommenden Inspector-/Einzel-Command-Drilldown.
- Evidenz-/Retention-Wahrheit: nur **bekannte** Graph-GAP-/PURGE-Intervalle sind harte Trennstellen. Fehlende Instrumentierung beweist keine Abdeckung; `CONTINUITY_NOT_PROVEN` bleibt für jeden Fragment-Container sichtbar. Kein „0 Erfolgsrate“/„0 Wh“.

## Tests / offene Folgearbeit

`tests/test_v18_2_0_care_episode_assembly.py` deckt mindestens 28 Fälle inkl. synthetischer Journal/V3-WAL-/Saison-/GAP-Konzepte ab. Kein Live-Pi-Eingriff, keine Einspeisung künstlicher Care-Events in die produktive DB. Die 5. UI-Untersuchung mit Phasenspur, Listen- und Inspectorintegration, Readback-/Effect-Zensierung, 40-falliger Abnahmematrix, voller Chart.js-/A11y-Parität und DOCX/PDF/UML ist weiterer freigegebener Block-3/4-Scope, vor Release zwingend erforderlich. `FEATURE_DATA_DEPENDENCY_GATE` bleibt bis dahin FAIL/RELEASE_HOLD.
