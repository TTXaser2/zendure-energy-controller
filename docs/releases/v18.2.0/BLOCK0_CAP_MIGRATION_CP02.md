# ZEC V18.2.0 Block 0 – CP02: historische Care-Ladecap-Provenienz

**Status:** `DEVELOPMENT_CP02 / NOT_INSTALLABLE / ENGINEERING_IN_PROGRESS`. Keine Regler-/Safety-/Polling-/Commandpfadänderungen. V18.1.1 bleibt die reale Feldbasis.

## Zwei Datenwahrheiten sauber unterscheiden

`known` der **gesamten** `graph_config_timeline` gibt Auskunft über den rekonstruierbaren Config-Snapshot und dessen restliche Felder. Es ist **nicht** automatisch der historisch belegte Care-Netzlade-Cap. Neue Tabelleigenschaften in `graph_config_timeline.py`:

| Feld | Typ | Semantik |
|---|---|---|
| `care_grid_cap_w` | `REAL NULL` | Ein historisch belegter, endlicher gültiger Cap in W; NULL kann einen *ausdrücklich* beobachteten unlimitierten optionalen Wert oder eine unbekannte Historie bedeuten |
| `care_grid_cap_known` | `INTEGER NOT NULL DEFAULT 0` | Nur 1, wenn Originalsnapshot den effektiven Parameter ausdrücklich enthielt, einschließlich `None` für optional unbegrenzt; 0 bei Legacy/ohne Originalbeleg |

**Normativer Datenvertrag:** `known=0` → keine cap-bezogene Aussage; `known=1, cap=NULL` → nachweislich keine optionale Cap-Einstellung; `known=1, cap=500` → historisch dokumentiert 500 W (nicht zwingend real umgesetzt). `BATTERY_CARE_ENABLED=0` ist zulässig und macht den historischen Cap nicht zu einem Care-Wirkungsbeweis. Die Zeitachse wird in Epoch-ms geführt und bei fehlender Historie nicht rückwirkend mit aktuellen Settings überlagert.

## Migration, Backfill und Consumer

`ensure_graph_config_schema` erweitert vorhandene Tabellen per `ALTER` idempotent, erhält Pre-Care/Pre-Cap Rows und aktualisiert lediglich `measurement_meta.graph_config_timeline_version=2`. `overlay_from_parameters` akzeptiert nur vorhandene Snapshot-Schlüssel mit gültigem numerischem Parameter (1–2400 W) oder explizitem `None`; Strings, boolesche oder ungültige Werte werden als historisch unbekannt markiert. `backfill_entries` verwertet ausschließlich echte Hash/Parameter-Snapshot-Bindungen, keine aktiven heutigen Defaults. Die bestehenden allgemeinen SoC-Grenzen behalten ihre bisherigen Felder und Semantik. `query_timeline_rows` bleibt read-only und kann auch nicht migrierte Alt-DBs lesen, ohne deren Schema zu verändern. Neue Consumerfelder werden aus Source-Provenienz vollständig serialisiert; Inspector-Rendering folgt in UI-Block 2.

**Verifikation:** `tests/test_v18_2_0_care_cap_timeline.py` + historische V13-/Care-Provenienztests: 26 Python-Tests, 12 parametrische Subtests PASS. Legacy-Datei und zweimalige Schema-Migration, fehlender historischer Parameter, explizites `None`, reale W-Werte, rein cap-basierte Segmente, Idempotenz, query-only read, Live-Defaults nicht rückdatiert.

**Offene Abnahme:** vollumfängliche V18.2.0-Regression, Field/Installer, Graph-V3-Parität, Cross-DB-Query, zusätzliche Feature-Data-Matrix-Consumer. Keine V18.2.0-Releasereife behaupten.
