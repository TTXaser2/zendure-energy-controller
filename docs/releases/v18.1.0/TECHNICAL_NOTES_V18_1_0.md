# V18.1.0 – technische Release-Notizen (Source-Kandidat)

Basis: verifiziertes CP03 von Block C / V18.0.1-Source-Root. A/B/C-Testläufe wurden lokal bestanden; der finale Source-Freeze muss die aktuellsten 1.178+ anwendbaren Tests erneut ausführen. **Keine reale Pi-Installation.**

## Code- und Sicherheits-Impact

`static/status_v2.js`, `static/status_v2.css`, `status_page_v2.py`, `web_ui.py`, `live_status.py`: reine UI-/Statuszustandskonsistenz. `battery_care_fullsoc_observation.py`, `operational_events.py`: passive SQLite-Beobachtung und statusseitige Aktualisierung. `tools/uninstall_zendure_controller.sh`: extern konfigurierte SQLite-Ereignisdaten mit konsistenter Backup-Transaktion. `tools/install_zendure_controller.sh`, `version.py`, `tools/v18_field_acceptance.py`: Releaseidentität und Preflight. Der bestehende Regler-/Command-Owner bleibt byteidentisch.

## Test- und Persistenzvertrag

Gültiger, frischer 100-%-SOC wird beim erstmaligen Eintritt gespeichert; kein Write je Zyklus; Geräte-ID trennt Historien und veraltete/falsche Daten werden nicht als 100 % interpretiert. Bei Neustart unbekannt/alter SOC bleibt gespeicherter letzter Wert erhalten. Externe SQLite-Backups müssen konsistent sein. G01/G02/G04/K01–K07 einschließlich verzögerter Requests, 320–1769 px und A11y bleiben fokussierte Regressionen. Kein neuer Sensorpoll.
