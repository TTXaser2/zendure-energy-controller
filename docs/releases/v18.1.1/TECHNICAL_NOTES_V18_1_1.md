# V18.1.1 – Technische Source-Notizen

Nur `web_ui.py`, `static/status_v2.js`, `status_page_v2.py`, scoped `static/status_v2.css` und additive Tests/Release-Verträge betroffen. Backend bewertet Ressourcen-/HOLD-Reasons mit belegten aktuellen Daten; Client vereinheitlicht Gridfarbe und legt den 1-s-Renderer als Eigentümer der Live-Darstellung fest. `system_metrics.py`-Polling, `controller_logic.py`, Hardwarekommandos und Battery-Care-Arbitration unverändert. UI-Browser-Smoke: `tools/v18_1_1_ui_browser_smoke.py`; Vertragstests: `tests/test_v18_1_1_{rpi_throttle_status,grid_hold_status}.py`.

Aktueller Entwicklungsstatus: Source integriert, finale Package-/Feldabnahme ausstehend. V18.1.0-Quellen und -Testassertions bleiben als Provenienz erhalten.
