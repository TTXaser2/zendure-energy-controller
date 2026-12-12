# ZEC V18.4.3 – UML-Atlas

**AS_BUILT_RELEASE_APPROVED / MANUAL_SOURCE_REVIEW_PASS (nur UML-Atlas) / RELEASE_HOLD.** 26 Blätter im aktuellen Delta gegen CP398 fachlich und visuell durch den Assistenten geprüft (CP404). Kein unabhängiger menschlicher Review, kein Installations-, Produkt-Safety-, Release- oder Feld-PASS. Historische V18.3.0-Reviews bleiben als solche erhalten.

CP371-Delta: ausschließlich `_evaluate_late_effect_guard` im Controller geändert. Blatt 08 bildet den HTTP-Guard-Exit ohne frühere akzeptierte aktive ZEC-Operation ab; andere Blätter bleiben semantisch unverändert. Kein aktiver Publish im Monitor, erneute aktuelle Prüfung in regulärer Regelschleife. Sourcehashbindungen aktualisiert. Keine neue Hardware- oder Releasefreigabe.

CP369: aktuelle Source-/Bildreview auf der unabhängig aus der Bibliothek rückgelesenen CP368-Basis. Vergleich der referenzierten Funktionen gegen hashverifizierten CP288 (AST für einzelne Python-Symbole, Bytevergleich für ganze Dateien). Unveränderte fachliche Teilpfade anhand des vorherigen dokumentierten Reviews und der tatsächlichen Deltas bewertet; kein Anspruch auf eine neue unabhängige Vollprüfung sämtlicher Reglerfunktionen. Alle 26 PNGs visuell auf Layout/Geometrie geprüft, fachlicher Text aus DOT. Blätter 05/08/16/23 nach Korrektur neu gerendert und erneut visuell geprüft. Die konkreten Source-/Renderhashes stehen im Manifest.

| ID | Fachlicher Delta-Abgleich | Bildreview |
|---|---|---|
| 01 | run_once delegiert an _run_once_impl; unabhängiger Bedarf nach Konfig-/MQTT-Gates auch bei deren Abbruch. SAFE_STATE/STOP/HOLD ist kein Wirkungsnachweis. | PASS |
| 02 | Reihenfolge mit vorgelagertem Pending-Abgleich, konfiguriertem MQTT-SAFE_STATE bei lokalem Transportverlust, passiver API-Anwendung und separater Bedarfsermittlung; manuelle Modi vor Nacht/AUTO, Care vor Floor/Harvest/CC. | PASS |
| 03 | handle_charge/Harvest-Arithmetik unverändert; gemeinsame Gerätecap-Klammer und zentraler vorbereitender Command-Owner nach B/O und Cross-Charge; Rückgabewert kein Effekt. | PASS |
| 04 | 10/10 referenzierte Funktions-ASTs identisch zu CP288; Harvest-Entry/Stay/Exit- und Distinct-Token-Semantik unverändert. | PASS |
| 05 | _fast_capture_effective_zendure_limit_w: blocking cap → 0 vor positivem Cap/Config-Fallback; Blatt korrigiert, Overlay-Arithmetik unverändert, zentrale Dispatchgrenzen bleiben. | PASS |
| 06 | AUTO-Cross-Charge-Rechnung unverändert; nur bestehende Care-E-Ausnahme, M-A Festmodus-Gegenfluss rein beobachtend. handle_manual_mode keine neue wirtschaftliche Sperre. | PASS |
| 07 | _publish_command_batch, next_preparation_step und publish_command_receipt: ausstehende/ungeklärte Writes, statische Vorbereitung und aktueller Cap vor aktivem Limit; nur MQTT, Receipt nicht ACK. | PASS |
| 08 | _update_command_effect_monitor und _evaluate_current_http_effect: event-/kontextgebundener aktueller HTTP-Effekt, begrenzter 0/0-Retry; kein Retry bei echtem MQTT-Verlust. Care-No-write-Halten ist keine Wirkung; CP369 präzisiert. | PASS |
| 09 | Controller/State/Graph/Journal/Status-Komponenten mit einzigem MQTT-Writer; Schutzbedarf, persistente Historie und Diagnose ohne neue Command-Autorität; P0 additive Verbraucher. | PASS |
| 10 | handle_manual_mode und beide Festhandler: SOC-Grenzen min(MAX,Ziel)/max(MIN,Ziel), Grid best effort; STOP neutral; M-A Gegenflussdiagnose, keine neue Sperre; Nachtreserve weiter AUTO möglich. | PASS |
| 11 | handle_charge/inkrementelle Rechnung unverändert; aktualisierte zentrale _publish_command_batch-Grenze; kein neuer Overlay- oder Care-Algorithmus. | PASS |
| 12 | handle_discharge/Deadband, MIN/Care-Floor vor wirtschaftlicher Korrektur; neutralisieren und zentraler Command-Owner; historische Soll-/Istgrenze erhalten. | PASS |
| 13 | 8/8 referenzierte Funktions-ASTs identisch zu CP288; Harvest FULL_OR_IDLE und Fast FULL_IDLE bleiben getrennt. | PASS |
| 14 | 8/8 referenzierte Funktions-ASTs identisch zu CP288; Reserve, ExportCapture, B/O-Rechnung unverändert. | PASS |
| 15 | run_once und _publish_command_batch: lokale Prioritäten, M-A und Care-E-Scope; unabhängiger Bedarf auch bei blockierter Ausführung, kein globaler Safety-Bypass. | PASS |
| 16 | run_forever/finish_cycle, NeutralPreparationEvidence.after, HTTP-Mismatch-Window: monotone Receipts getrennt von Epoch-/Incidenthistorie; No-write-Care-Ausnahme für überlappenden GET präzisiert. | PASS |
| 17 | 7/7 referenzierte Funktions-ASTs identisch zu CP288; synthetische Rechnung 600+500=1100, smoothing 725, O=400, B+O=1125; kein Wirkungsbeleg. | PASS |
| 18 | record_graph_point/protection_measurement_values und Measurement-/Graph-Verträge: additive Schutzfelder, unresolved state separat; command_effective_w nicht physischer Messwert. | PASS |
| 19 | 7/7 referenzierte Funktions-ASTs identisch zu CP288; Auswahl StrategicShare/ExportCapture, Zeitprofil und Referenz unverändert. | PASS |
| 20 | 4/4 referenzierte Funktions-ASTs identisch zu CP288; S3 requested/effective und calendar fallback unverändert. | PASS |
| 21 | finish_cycle, _update_protection_execution_diagnostic und build_status_view_payload: Warnung, Zyklusbindung, MQTT-Lokaltransport; Polltakte und reine Read-API erhalten. Keine Schutzwirkungsbehauptung. | PASS |
| 22 | Diff _observe: Grid-Stale-Pfad unverändert, nur command_effect-Transition bei unresolved Write geschützt; 6/4 s, Quell-/Controller-Unterscheidung erhalten. | PASS |
| 23 | Care-Episode-Assembler weiterhin unverändert; _observe_protection_omission getrennt und Command-Follow/Inspector additiv. Original-SOC-Zielabschluss ohne Autoritäts-/Kausalitätsbeweis präzisiert. | PASS |
| 24 | qualify_selected, cap_disposition, NeutralPreparationEvidence und _publish_command_batch: frische gerätegebundene Core-Werte, Konflikt/Null-Cap und Vorbereitung; HTTP nur Read. | PASS |
| 25 | record_graph_point ergänzt Schutzfelder/effect-Kategorie ohne Änderung der Primärlimit-Capture. graph JS additiver Inspector/Request-Fence; historisches MIN/MAX nullable unverändert. | PASS |
| 26 | build_status_view_payload neue P0-Warnungen; status_v2.js zusätzlicher MQTT-Fehlerlabel. Hersteller-SoC-Klassifikation/Devicebindung und Diagnoseprojektion unverändert. | PASS |

Die V18.4.0-Produktabnahme, gesamte Release-QA und physische Feldwirkung sind weiterhin offen. Der frühere Review ist nachfolgend datierte Provenienz.

---

## Historischer V18.3.0-Nachweis (nicht aktuelle Freigabe)

# V18.3.0 – Source-/Bildreview (CP201)

**AS_BUILT_RELEASE_APPROVED / MANUAL_SOURCE_REVIEW_PASS (nur UML-Atlas) / RELEASE_HOLD.** 26/26 Blätter source- und visuell geprüft durch den Assistenten; kein unabhängiger menschlicher Review behauptet. Keine Software-Release-, Installer- oder Feldfreigabe. Finale Paketprüfung bleibt erforderlich.

| ID | Source | Bild |
|---|---|---|
| 01 | SOURCE_REVIEW_PASS | PASS |
| 02 | SOURCE_REVIEW_PASS | PASS |
| 03 | SOURCE_REVIEW_PASS | PASS |
| 04 | SOURCE_REVIEW_PASS | PASS |
| 05 | SOURCE_REVIEW_PASS | PASS |
| 06 | SOURCE_REVIEW_PASS | PASS |
| 07 | SOURCE_REVIEW_PASS | PASS |
| 08 | SOURCE_REVIEW_PASS | PASS |
| 09 | SOURCE_REVIEW_PASS | PASS |
| 10 | SOURCE_REVIEW_PASS | PASS |
| 11 | SOURCE_REVIEW_PASS | PASS |
| 12 | SOURCE_REVIEW_PASS | PASS |
| 13 | SOURCE_REVIEW_PASS | PASS |
| 14 | SOURCE_REVIEW_PASS | PASS |
| 15 | SOURCE_REVIEW_PASS | PASS |
| 16 | SOURCE_REVIEW_PASS | PASS |
| 17 | SOURCE_REVIEW_PASS | PASS |
| 18 | SOURCE_REVIEW_PASS | PASS |
| 19 | SOURCE_REVIEW_PASS | PASS |
| 20 | SOURCE_REVIEW_PASS | PASS |
| 21 | SOURCE_REVIEW_PASS | PASS |
| 22 | SOURCE_REVIEW_PASS | PASS |
| 23 | SOURCE_REVIEW_PASS | PASS |
| 24 | SOURCE_REVIEW_PASS | PASS |
| 25 | SOURCE_REVIEW_PASS | PASS |
| 26 | SOURCE_REVIEW_PASS | PASS |

CP192: Source- und PNG-Review 07/08/19/20 abgeschlossen; 08 und 19 layoutoptimiert, 07 Systemzielbewertung ausdrücklich getrennt. CP190: 15 strenge Regressionstests PASS.

Die globale Abnahme setzt vollständigen semantischen Abgleich und visuelle QA voraus. Historische Freigabe wird nicht übertragen.

CP195: fachlicher Abgleich 09/21/23; Bildreview der neuen Render ausstehend. Live-GET-Kontextinvalidierung als offener Vertragsbefund in privater Evidenz, keine Runtimeänderung.

CP196: GET-State-Mutation im engen WP2-Datenwahrheitsscope korrigiert; Producer-/Control-Invalidierung unverändert. CP195-Befund historisch erhalten, aktuelle Regression und neue Renderprüfung ausstehend.

CP197: CP196-Regression 177 fokussiert; WP2 832 + 7 Subtests PASS mit PYTHONPATH=.:tests und ResourceWarning=error. Erster Importfehlerlauf als Umgebungsbefund erhalten. Bildreview 09/21/23 bestanden; 01/02/15 Source-Review abgeschlossen, neue Renderprüfung ausstehend.

CP198: CP197 UML-Technik PASS; Safety-/Betriebsartenregression 286 + 63 Subtests PASS. Bildreview 01/15 PASS; 02 Layout-Optimierung; 03/04/05/06 Source-Review abgeschlossen, Bildreview 02–06 ausstehend.

CP199: CP198 Technik PASS; 87 Tests + 13 Subtests PASS. 02 Bildreview PASS; 03–06 präzisierte Terminologie und neu gerendert. 10–14 Source-Review abgeschlossen, neue Renderprüfung 03–06/10–14 offen.

CP200: CP199 Technik PASS; 72 Tests + 16 Subtests PASS. 03–06/10–14 Bildreview PASS; 16–18 Source-Review abgeschlossen; neue Renderprüfung offen.

CP201: CP200 Technik PASS; 16 Tests + 5 Subtests PASS. 16–18 Bildreview PASS. 26/26 Source- und Bildreview vollständig, mit SHA-Bindung; frühere Zwischenstände oben bleiben historische Provenienz. Review durch Assistenten, keine unabhängige menschliche Auditbehauptung. Vollständiger Gate-Lauf nach Checkpoint.

CP261: Read-only event projection list_recent corrected; journal writer, controller, observer and stage/recovery semantics unchanged. Source references 08/09/16/21/22/23/26 reviewed; DOT and rendered bytes unchanged, only operational_events.py hash rebound. No new independent human review asserted.

CP272: gezielter Source-Review der durch CP271 betroffenen 09/21/23/25/26. 09 und 21: bestehende Writer-/Query-/UI-Einstiegspunkte und Live-/History-Trennung bleiben korrekt; zusätzliche Legacy-Provenienzpfade in der Source-Trace ergänzt. 23: keine Änderung an Care-Episoden/Run-Barrieren. 25: Primärgrenzen, Capture/Continuity und V3-Persistenz unverändert. 26: Herstellerstatus/Journal/Mapping unverändert. Alle DOT-, SVG- und PNG-Dateien byteidentisch; bestehender Bildreview gilt für dieselben Artefakte. Keine neue visuelle oder unabhängige menschliche Prüfung behauptet.

CP373: Festmodus-Diagnose O5 präzisiert: blockierter aktiver Auftrag durch Late-Effect-Guard erhält expliziten Grund statt POWER_LIMIT; echte Null-Caps, Command-Fence und Dispatch unverändert. Betroffene Quellbindungen 01, 02, 03, 04, 05, 06, 07, 08, 09, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 23, 24, 26. Die vorhandenen Diagramme bilden Schutzsperre, Target-/Limiter-Provenienz und getrennte Wirkung weiterhin korrekt ab (insbesondere 10/18/21); DOT/SVG/PNG bleiben byteidentisch. Kein neuer physischer Wirkungs- oder menschlicher Reviewnachweis.


CP385: V18.4.2-Identitätsdelta; referenzierte Source-Dateihashes unverändert gegenüber CP378, keine neue Reglersemantik. CP378-Review bleibt fachliche Basis. Finale Produkt-/Feldabnahme offen.


CP392: V18.4.3 gegenüber V18.4.2 – alle 26 Diagrammsemantiken REVIEWED_UNCHANGED; ausschließlich Versionslabel geändert. Blätter 07/09/21/26: einzige referenzierte Sourceänderung ist die Python-3.9-kompatible Annotation in mqtt_bridge.py, keine Änderung der Funktionskörper. Alle übrigen Source-Hashes identisch. SVG-Render bytegenau bis auf Label; PNG-Basis reproduziert, neue Render identischer Geometrie, Pixeldelta ausschließlich im Titel. Fachliche und visuelle CP378-Reviewbasis bleibt; kein Produkt-/Feld-/Release-PASS. Neue Installer-Startpfadprüfung im aktuellen As-built dokumentiert. RELEASE_HOLD.


CP404: V18.4.4 gegenüber CP398. 09/18/21/23/26: unabhängige Messwert-/Transportbewertung, Readiness, Journalabfrage on demand und getrennte Reserve-/Stage-/Notlade-Marker; Settingswahl bildet bestehende Booleans ab. 25: Primärgrenzen unverändert. Kein Eingriff in Regelung, Writer, Safety, Evidenzkausalität. 26/26 frühere PNGs reproduziert; 21 ausschließlich Versionslabel, 5 geänderte Blätter visuell geprüft. Zusätzliche Source-Bindungen für Popup, Marker und Settings ergänzt. Assistenzreview, kein unabhängiger menschlicher Audit; RELEASE_HOLD, keine Produkt-/Feldfreigabe.
