# ZEC V18.2.0 – Block 0 / CP01: Architektur- und Datenvertrag (WIP)

**Status:** `DEVELOPMENT_CP01 / NOT_INSTALLABLE / ENGINEERING_IN_PROGRESS`, 10.11.2026. Technische Ausgangsbasis: unverändertes V18.1.1-Release (`v18.1.1-20261107`), SHA256 `6818ae65e8c89ad85e0065246138f6b8ca2619960b292957cff43c584fb74a47`.

## Bewiesener Runtime-Vertragsbruch und Korrektur

`state.py::ControllerState.snapshot()` exportiert die tatsächlich beobachtete signierte Zendure-Systemleistung unter `zendure_system_signed_power`, und die Command-Effect-Kategorie unter `command_effect_state_category`. `operational_events.py::_observe_care_reserve_reached()` las bis V18.1.1 stattdessen zwei interne Feldnamen ohne Export. Beide Fehler verhinderten den Abschluss einer neutralisierten Battery-Care-Reserve-Episode in der Journal-Datenbank. CP01 korrigiert ausschließlich die beiden Consumer-Lookups. Das Producer-/Controller-/Safety-/Commandverhalten bleibt byteidentisch; Readback, gültige Leistungsbeobachtung, 30-W-Diagnoseschwelle und bestätigter Command-Effect bleiben kumulative Voraussetzungen. Ein Timeout, eine Policy-Deaktivierung oder ein stabiler SOC allein beweist keine historische physische Neutralisierung.

`tests/test_v18_2_0_journal_snapshot_contract.py` prüft die Producer-API direkt mit einem echten `ControllerState.snapshot()`; `tests/test_v18_0_1_care_reserve_journal.py` nutzt zusätzlich jetzt die real exportierten Namen. Das UI zeigt ungelöste rein informative Einträge mit blauem Punkt und behält ihre Offenheit; orange bleibt für Warnungen bzw. technische Einschränkungen erhalten.

## Daten-/Episode-Architektur – noch nicht vollständig implementiert

- `operational_events.py` erzeugt `battery_care_stage_transition` aus mindestens zwei *distinct completed cycles*. `detail_json` enthält `controller_cycle_id`, Stage, Anforderung, lokale Policydaten und ausdrücklich `physical_effect_confirmed=false`. Es ist ein Anforderungsanker, kein Gerätewirkungsnachweis.
- `graph_query_service.py` verwendet Graph-Core-V3-Tabellen (`graph_command_events`, `graph_config_timeline`, `graph_runs`, `measurement_raw`/`measurement_1min`) mit eigener persistenter Historie. Betriebsjournal und Graph-V3 haben getrennte SQLite-/WAL-Grenzen. Time-only Matching allein kann kein Publish einer Stage sicher zuordnen.
- Historisches Care-Cap (`BATTERY_CARE_GRID_CHARGE_MAX_POWER_W`) ist in `graph_config_timeline.py` noch nicht einzeln historisiert. In Block 0 folgt additive nullable Migration, individuelle Feld-Provenienz und NULL-Legacy-Test; keine rückwirkenden Defaultwerte.
- Neue Episode-IDs benötigen reale Stage-/Run-/Entity-Provenienz, linke/rechte Zensierung, Interruption/GAP/Retention-Status und eindeutige Unterphasen. `REQUESTED`, `PUBLISHED`, `READBACK`, `PHYSICAL_OBSERVED` und `SUCCESS` sind unterschiedliche Evidenzstufen. Ohne eindeutige Verbindung `NOT_EVALUABLE`/`CONTINUITY_NOT_PROVEN`; keine kausal erfundenen Energiesummen.
- Ressourcen: maximal 48 h Auswahl, 18 echte numerische Reihen; read-only begrenzte SQL-Fenster, deterministische `(ts_ms,event_id)`-Sortierung; keine unbounded Full-DB-Materialisierung auf Pi 3B+, keine neue Hardware-Pollrate. Settings-/Graph-/Status-/Freies-Lagebild-Consumer werden explizit im Dependency-Gate verfolgt.

## Grenzen und Nachweise

**Abnahmematrix:** Tatsächlich 40 IDs (BC 24, CMD 5, UX 5, DEP 6), auch wenn die historische Freigabedokumentation von 36 Fällen spricht. Alle 40 sind bis Freeze zu überprüfen. Die vier alten Graph-Presets bleiben geschützt, Stufe B ist `DEFERRED`, keine Controller-/Regler-/Command-/Safety-Änderung. CP01 implementiert noch **nicht** den vollständigen Config-/Cross-DB-/Episode-Code; `FEATURE_DATA_DEPENDENCY_GATE` bleibt WIP. Kein Source-Freeze, Installer oder Pi-Feldauftrag.
