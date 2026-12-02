# ZEC V18.1.1 – As-built UI-/Diagnose-Deltas

**Source-Basis:** V18.1.0, Build `v18.1.0-20261107`. **Neuer Build:** V18.1.1 / `v18.1.1-20261107`. **Gates:** Entwicklungsstand, technischer Build-PASS noch offen.

## Ressourcenkarte Raspberry Pi
`system_metrics.py` unterscheidet `current` und `historic`; keine Änderung am Polling oder Firmwarezugriff. `web_ui.py::_resource_health_view` verwendet ausschließlich aktuelle Flags plus unveränderte CPU-/RAM-Schwellen für die aktuelle Statusampel. Historische Flags bleiben sichtbar. Fehlende/stale Hardwaredaten erzeugen keinen Gesundstatus. Frontend bestätigt getrennte Geschichte/Gesundheit ohne neue Statuszeilen.

## Gridfarbe/Quellenfrische
Einheitliche Darstellung in `static/status_v2.js`; Leistungsvorzeichen und Betrag bestimmen nur Zahlfarbe (Bezug Orange >50 W, Export Grün <-50 W, sonst neutral). Quellstatus bestimmt eigenen Punkt. Der 3-s-Strukturpfad überschreibt nach erstem 1-s-Snapshot nicht die Live-Gridkarte. Keine geänderten Pollingintervalle.

## HOLD/Begründung
`web_ui.py` priorisiert aktuell belegte Begrenzungsgründe. `Zielbereich erreicht` setzt belegte aktuelle Deadband-Situation voraus. Kein generisches „Netzleistung nahe 0 W“ allein aus HOLD. Diagnose-/UI-Only; tatsächliche Regelentscheidung und Hardwarebefehle bleiben unverändert.

**Evidenz:** `tests/test_v18_1_1_rpi_throttle_status.py`, `tests/test_v18_1_1_grid_hold_status.py`, `tools/v18_1_1_ui_browser_smoke.py`. Vollständiger Release-Build, Installer-/Backup/Feld-PASS und Battery-Care-Physik separat nachzuweisen.
