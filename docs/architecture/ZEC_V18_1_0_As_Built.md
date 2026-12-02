# ZEC V18.1.0 – Sourcegebundenes As-built

**Version:** V18.1.0 / `v18.1.0-20261107`. **Betriebs-/Feldautorität:** weiterhin reale V18.0.1, solange keine eigene V18.1.0-Feldabnahme vorliegt. **Dokumentstatus:** `AS_BUILT / SOURCE_DEVELOPED / TECHNICAL_RELEASE_PENDING`.

## Bestehende unveränderte Controllerautorität

- `controller_logic.py` bleibt byteidentisch zum V18.0.1-Releasekern. Regeltakt ca. 3 s, ein einziger Command-Owner; Stale/SAFE_STATE, STOP, SOC-/BMS-/Hardwarelimits, Cross-Charge, Command-Readback/Recovery und Nacht-/Care-R-Semantik unverändert.
- SMA-Speedwire/OBIS- oder Shelly-kompatibler HTTP-Netzpfad; Primärspeicher-Profile `evcc_standard`, `custom` MQTT und `modbus_template`; S3 High-SOC-Saisonopt-in, Fast-Capture und Battery-Care-Regelpfade unverändert. Die zweite Zendure-Einheit bleibt statusseitig darstellbar, ohne eigenständige zweite produktive Steuerung.

## K01–K07: Statusdatenwahrheit

Frontend `static/status_v2.js`/`.css`, `status_page_v2.py`, `web_ui.py` und `live_status.py`: Fehlende/stale SoC-Werte sind `—`, nicht künstlich 0. Leistung und SoC besitzen getrennte Gültigkeit. Eine echte aktuelle Nullleistung wird nur ohne höhere Schutzmeldung als `neutral` ausgegeben. Beide richtungsspezifischen Restgrößen sind gleichzeitig darstellbar. Grüne Lade- und orange Entladebalken wachsen links nach rechts; die UI-Neutralzone ±30 W bezieht sich auf **gerundete angezeigte** Istleistung und beeinflusst keinen Regler-Deadband. Der 1-s-Livesnapshot darf 3-s-Strukturinformationen ergänzen, aber niemals neuere Sourcewerte mit älteren Antworten überschreiben.

## G01/G02/G04: SoC-Tagesgraph

Kompakter Tooltip mit dynamischen Speichernamen, SoC und Leistung, belastbaren historischen SoC-Grenzen, Nachtreserve und höchstens zwei Care-Aussagen ohne falsche physische Bestätigung. Desktop-D1-Positionierung weicht bei gleichbleibendem X-Messpunkt abhängig von vertikaler Cursorposition mit Hysterese aus; Mobil-M1 zeigt Inline-Inhalte. Kleine Ladeanzeige nutzt bestehenden Graph-Spinner und trennt Initial-/Datumswechsel von unauffälliger Hintergrundaktualisierung. **G03 unverändert:** historische Ereignismarker, Event-IDs und zugrunde liegende Journalinformationen werden nicht gelöscht oder gruppiert.

## B01: passive, persistente Zendure-Volladungsbeobachtung

`battery_care_fullsoc_observation.py::FullSocObservationStore` registriert ausschließlich frische, valide 100-%-Zendure-SoC-Übergänge. Der vorhandene asynchrone `operational_events.py`-Worker übernimmt den nicht-blockierenden Beobachtungsweg; die SQLite-Ereignisdatenbank hält einen gerätegebundenen letzten gültigen Zeitstempel, auch bei Care ausgeschaltet. Das UI (`web_ui.py`, `static/status_v2.js`) zeigt nur bei aktivem Battery Care `100 % SoC zuletzt vor X Tagen`, bei unbekannter Historie `—`. Bei Max-SoC <100 % enthält der bestehende Settings-/Care-Infobereich einen sachlichen Hinweis; `socStatus` ist nur bei real vorhandener read-only Telemetrie optional und wird nicht durch einen Hardwarepoll gewonnen. Keine neue Lade-/Kalibrierstrategie, kein neuer Netzladebefehl, keine Garantie über das BMS-Verhalten.

Bestehende JSON-/Settingskonfigurationen werden weder um neue Reglerdefaults ergänzt noch automatisch aktiviert. Der persistente Zeitstempel wird mittels SQLite-Backup/Restore einschließlich externer Ereignisdatenbank und WAL konsistent erhalten. Uninstaller und Installer bewahren bestehende Nutzdaten ohne Datenverlust. DB-Ausfälle dürfen die Reglerlaufzeit nicht blockieren.

## Release- und Evidenzstatus

Der Installer ist ausschließlich für V18.0.1 / `v18.0.1-20261102` → V18.1.0 vorgesehen, Fresh Install explizit. Der falsche literal festgelegte V18.0.0-Erfolgstext ist an die richtige Zielversion gebunden. Offene natürliche Battery-Care-/Fast-Capture-/Recovery-Feldwirksamkeit wird nicht als PASS bezeichnet. UML-Atlas unter `docs/architecture/uml/`; aktueller Backlog-Snapshot unter `docs/ZEC_Master_Backlog.md`, die kanonische Projektquelle `05` bleibt alleinige Roadmapautorität.
