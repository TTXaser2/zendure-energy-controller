# V18.2.0 Block 3 – CP10: On-demand unabhängige Command-Evidenz im Care-Inspector

**Status:** `SOURCE_IMPLEMENTED_PARTIAL / STRICT_FOCUSED_PASS / BROWSER_FOCUSED_PASS / RELEASE_HOLD`. Basis ist der unabhängig extern gesicherte CP09; nur additive Änderungen an `static/graph_v14_1.js` und dessen CSS, Browserfixtures, Ledger und Datenvertragsdokumentation. Keine Controller-, Safety-, Polling-, Journal-, Graph-Core- oder Command-Publisher-Änderung.

## Evidenzkette – strikt getrennt

1. Der Care-Phasenanker bleibt eine echte `distinct_completed_controller_cycles`-Anforderung, nicht ein publizierter Command.
2. Publishes werden nur als persistierte, zyklus-/runverwandte **Kandidaten** angeboten. Eine zeitlich oder zyklisch passende Command-ID beweist keine Battery-Care-Ursache.
3. Der Nutzer kann für einen Publish-Kandidaten `Readback / Ist ansehen` wählen. Erst dann erfolgt **eine** bestehende `GET /api/graph/v1/command-follow`-Abfrage mit `event_id`, `before_ms=10000`, `after_ms=60000` und clientseitigem 15-s-Timeout. Nicht automatisch für alle Episoden oder Publishes ausführen (Pi-Budget).
4. Der zurückgegebene `event.event_id` muss dem ausgewählten persistierten Publish entsprechen, und `stages.publish.status=OBSERVED` sein. Sonst: `NICHT AUSWERTBAR`.
5. Aus `stages.readback.status` wird `PREEXISTING_MATCH` ausdrücklich als **bereits vor Publish passend** angezeigt, `MATCH_OBSERVED` lediglich als anschließend beobachtete Zielgleichheit. `stages.direction_reaction` trennt ebenso `PREEXISTING_DIRECTION` von `OBSERVED_AFTER_PUBLISH`. `controller_assessment` ist lediglich gespeicherte Controller-Bewertung, kein unabhängiger Kausalbeleg. `stages.system_effect`, `evidence_quality`, `window.censored_by_next_publish` und `window.same_timestamp_publish_ambiguity` erscheinen sichtbar getrennt.
6. `Care-Kausalität = NICHT NACHGEWIESEN`, auch bei Readback-Match oder Richtungserfolg. Kein zusätzlicher Energiegewinn oder Care-Physik-PASS. Bei Viewwechsel, neuer Episodenauswahl oder neuem Zeitfenster werden verspätete Antworten verworfen. Unbekannte/mangelnde Daten bleiben `NOT_EVALUABLE`.

## Testevidenz und offene Grenzen

- `tools/v18_2_0_block3_care_browser_smoke.py`: Chromium-DOM/CSS mit simuliertem Chart-Zeitmaßstab, 390/1280px, kein ungefragter Folgequery, User-Click-Budget 1, Readback/Power preexisting, gleiche Zeitstempel und Folge-Publish-Zensierung, fehlerhafte Event-ID, verspätete HTTP-Antwort, Default-/vier Bestandsansichten, empty care.
- Strenger pytest-Fokus über echte SQLite/HTTP-Care-/Graph-Bausteine und Dependency-Gate: **83 bestanden, keine Warnung**.
- Es erfolgt weiterhin **keine vollständige unabhängige physische Battery-Care-Wirkungskorrelation**. Die tatsächliche V3-/Chart.js-End-to-End- und 40-Fälle-Releasetestserie sowie `DOCX/PDF/UML`, Pi-Budgetmessungen und Produkt-/Feld-Freigaben bleiben `D07`, `A01`, `P03 = OPEN_FINDING / RELEASE_HOLD`. Stage B verbleibt `DEFERRED`.
