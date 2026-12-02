# ZEC V18.2.0 Block 0 – CP04: Historische Care-Policy-Kontexte

**Status:** `DEVELOPMENT_CP04 / SOURCE_DATA_CONTRACT_PARTIAL / NOT_INSTALLABLE / RELEASE_HOLD` (11.11.2026). Der aktuelle reale Feldstand bleibt V18.1.1.

`graph_battery_care_context.py` ist eine reine Interpretation bereits historisierter effektiver Graph-Config-Zeitanker. Es verwendet **nicht** den aktuellen Controller-Default zur Rückdatierung historischer Einstellungen. Validität von `known`, `care_enabled`, historischen R/N/E- und Saisonwerten sowie gesonderte Cap-Provenienz werden einzeln behandelt.

| Historische Beleglage | Kontext | Aussagegrenze |
|---|---|---|
| keine frühere bekannte Config / Legacy `known=false` | `UNKNOWN_CONFIG` | nicht deaktiviert, keine Null-Episode |
| belegtes `care_enabled=false` | `DISABLED` | ohne neue fingierte Stage; gespeicherte echte Events weiterhin separat sichtbar |
| aktiviert, belegte gültige Saison, Datum außerhalb | `OUTSIDE_SEASON` | kein Nachweis einer natürlichen Care-Ladung |
| aktiviert, Saison und R/N/E gültig, Datum innerhalb | `ENABLED_MONITORING` | **nur Policy**, keine bestätigte Anforderung, kein Erfolg |
| aktiviert, aber historische Saison/R/N/E unvollständig | `UNKNOWN_CONFIG` | kein Fallback auf gegenwärtige Settings |

Der Startzeitpunkt ist UTC-Epoch-ms; die Saisonabfrage nutzt explizit `ZoneInfo(timezone_name)` und eine echte lokale Tagesgrenze. Damit sind Jahreswechsel, 23-/25-Stunden-Tage und Zeitumstellung korrekt abgegrenzt. Die Segmente werden bei jeder echten historischen Konfigurationsänderung und lokalen Mitternacht getrennt, sind **keine zusammenhängenden Episoden**. `CARE_REQUESTED`, `SUSPENDED`, Outcome und physische Wirkung werden erst durch spätere eigenständige belegte Stage-/Graph-/Command-Evidenz korreliert.

`tests/test_v18_2_0_care_context_block0.py`: 17 parametrische Szenarien (inkl. Legacy NULL, disabled, Kreuzjahr und DST), PASS. `tests/test_v18_2_0_care_crossdb_block0.py` enthält zusätzlich Prüfung gegen das tatsächliche Graph-Core-V3-Schema und negatives Legacy-Schema. Die vollständige Abnahmematrix (tatsächlich 40 IDs) und Release-/Feldgates bleiben offen.
