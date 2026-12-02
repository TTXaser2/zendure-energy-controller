# V18.2.0 Block 0 – CP03: Cross-DB-Anker, Provenienz und maschinelles Feature-Data-Gate

**Status:** `DEVELOPMENT_CP03 / READ_ONLY_BACKEND_WIP / RELEASE_HOLD / NOT_INSTALLABLE` (11.11.2026). Vorgänger: bibliotheksgesichertes CP02 auf veröffentlichter V18.1.1-Basis.

## Vertrauensgrenze

- Betriebsjournal-Events `battery_care_stage_transition` stammen von unabhängig bestätigten abgeschlossenen Controllerzyklen. Nur dann `stage_anchor_proven=true` und bei REQUESTED `request_evidence=OBSERVED`.
- Graph Core V3 beobachtet denselben Cycle in `measurement_raw.cycle_index` mit `graph_runs.source=LIVE` und `confidence=OBSERVED`. Die innerhalb eines begrenzten zeitlichen Suchfensters eindeutige Kombination aus Cycle und Run ermöglicht einen **identifizierten Beobachtungskontext**, keine per Zeitabstand allein behauptete Identität. Offline-V4-Runs, konkurrierende Runs, Quell-Gaps oder fehlende Cycle-ID bleiben `NOT_EVALUABLE`.
- `graph_command_events.PUBLISHED` im **gleichen** Cycle/Run kann angezeigt werden, aber `publish_causal_attribution=NOT_PROVEN` und `care_caused_publish=false`, selbst bei passendem Sollwert oder Readback. Einzel-Command-Effekt, Geräte-Readback und physische Wirkung müssen die vorhandene `GraphQueryService.command_follow()`-Evidence verwenden und dessen Folge-Publish-Zensierung respektieren (noch Folgeblock).
- Fehlende Journal- oder V3-Dateien, Legacy-Schema und leere Fenster sind `UNKNOWN_HISTORY`/`NOT_EVALUABLE`. Ein vor dem Fenster liegender Stagewechsel ist `POSSIBLE_OPEN_AT_LEFT_BOUNDARY`, niemals nachgewiesene Kontinuität. Keine Episode oder 0-Erfolge aus Abwesenheit von Events erfinden.
- Beide SQLite-Dateien ausschließlich mit `mode=ro`, `query_only=ON`, kurzer Busy-Frist und begrenzten indexfähigen Zeitfensterabfragen öffnen; keine DB-Erstellung, Attach, PRAGMA WAL-Schreibmutation, neue Hardwarepolls, Commands oder Controlleränderung. 48 h maximal, 500 Journaleinträge maximal, 64 korrelierende Samples bzw. Publishes je Anker; explizite Überlaufkennzeichnung; fehlende Graphen schaden dem Regler nicht.
- Keine Synthese einer Care-Energiebilanz, kein automatischer Abschluss `TARGET_OBSERVED_REACHED`, keine unbewiesene Run-/Devicekontinuität.

## Dauerhaftes Feature-Daten-Abhängigkeits-Gate

`FEATURE_DATA_DEPENDENCY_EDGES.json` führt 21 ausdrücklich inventarisierte Producer-/Consumerkanten mit Source-/Testrefs und bei Open Findings stabiler Ledger-ID. Das read-only CLI `tools/verify_feature_data_dependency_gate.py` prüft Identitäten, Dispositionen, tatsächliche File-Referenzen, Testbelege und No-Drop-Zuordnung. Default ist Release-Modus (`exit 2` bei Offenheit oder Unreviewed). Der explizite `--allow-open`-Modus erlaubt lediglich eine strukturell gültige **WIP-Inspektion** mit `gate=FAIL` im Report; niemals einen behaupteten PASS.

## Abnahme und offene Arbeit

`tests/test_v18_2_0_care_crossdb_block0.py`: 21 Negativ-/Positivfälle u. a. Cycletreffer, Replay, Mehrdeutigkeit, Zeitstempelgleichheit, Linkszensierung, Limit, WAL, Missing, Null und Fake-Stage. `tests/test_v18_2_0_feature_dependency_gate.py`: 10 Fälle zu fail-closed, ungültigen Tests, Pfadtraversal, Open Findings, Ledger-IDs und releasegebundener Matrix. Beide fokussiert PASS. Ältere Journal-/Config-Tests und protected-source-Bytevergleich am CP03-Checkpoint separat dokumentieren.

**Weiter erforderlich:** echte historische Policy-/Season-Applicability, Reconciliation von Retention/GAP, Episode-Container und Teilphasen mit Outcome-/Readback-Folgenachweisen, API/Frontend, Katalog-/View-Parität, Ressourcen-/Browser-/Vollregression. Alle 40 Fälle der Original-Abnahmematrix bleiben Release-Pflicht. V18.1.1 bleibt Produktivbasis; keine Pi-Mutation.
