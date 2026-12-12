# ZEC V18.4.4 – UML-Atlas

**AS_BUILT_RELEASE_APPROVED / MANUAL_SOURCE_REVIEW_PASS (nur UML-Atlas) / RELEASE_HOLD.** 26 Blätter im aktuellen Delta gegen CP398 fachlich und visuell durch den Assistenten geprüft (CP404). Kein unabhängiger menschlicher Review, kein Installations-, Produkt-Safety-, Release- oder Feld-PASS. Historische V18.3.0-Reviews bleiben als solche erhalten.

Historische Fachbasis CP378 (Delta gegenüber CP288, nicht neuer V18.4.4-Impact): CP371-Delta: ausschließlich `_evaluate_late_effect_guard` im Controller geändert. Blatt 08 bildet den HTTP-Guard-Exit ohne frühere akzeptierte aktive ZEC-Operation ab; andere Blätter bleiben semantisch unverändert. Kein aktiver Publish im Monitor, erneute aktuelle Prüfung in regulärer Regelschleife. Sourcehashbindungen aktualisiert. Keine neue Hardware- oder Releasefreigabe.

- 01: UPDATED – run_once delegiert an _run_once_impl; unabhängiger Bedarf nach Konfig-/MQTT-Gates auch bei deren Abbruch. SAFE_STATE/STOP/HOLD ist kein Wirkungsnachweis.
- 02: UPDATED – Reihenfolge mit vorgelagertem Pending-Abgleich, konfiguriertem MQTT-SAFE_STATE bei lokalem Transportverlust, passiver API-Anwendung und separater Bedarfsermittlung; manuelle Modi vor Nacht/AUTO, Care vor Floor/Harvest/CC.
- 03: UPDATED – handle_charge/Harvest-Arithmetik unverändert; gemeinsame Gerätecap-Klammer und zentraler vorbereitender Command-Owner nach B/O und Cross-Charge; Rückgabewert kein Effekt.
- 04: REVIEWED_UNCHANGED – 10/10 referenzierte Funktions-ASTs identisch zu CP288; Harvest-Entry/Stay/Exit- und Distinct-Token-Semantik unverändert.
- 05: UPDATED – _fast_capture_effective_zendure_limit_w: blocking cap → 0 vor positivem Cap/Config-Fallback; Blatt korrigiert, Overlay-Arithmetik unverändert, zentrale Dispatchgrenzen bleiben.
- 06: UPDATED – AUTO-Cross-Charge-Rechnung unverändert; nur bestehende Care-E-Ausnahme, M-A Festmodus-Gegenfluss rein beobachtend. handle_manual_mode keine neue wirtschaftliche Sperre.
- 07: UPDATED – _publish_command_batch, next_preparation_step und publish_command_receipt: ausstehende/ungeklärte Writes, statische Vorbereitung und aktueller Cap vor aktivem Limit; nur MQTT, Receipt nicht ACK.
- 08: UPDATED – _update_command_effect_monitor und _evaluate_current_http_effect: event-/kontextgebundener aktueller HTTP-Effekt, begrenzter 0/0-Retry; kein Retry bei echtem MQTT-Verlust. Care-No-write-Halten ist keine Wirkung; CP369 präzisiert.
- 09: UPDATED – Controller/State/Graph/Journal/Status-Komponenten mit einzigem MQTT-Writer; Schutzbedarf, persistente Historie und Diagnose ohne neue Command-Autorität; P0 additive Verbraucher.
- 10: UPDATED – handle_manual_mode und beide Festhandler: SOC-Grenzen min(MAX,Ziel)/max(MIN,Ziel), Grid best effort; STOP neutral; M-A Gegenflussdiagnose, keine neue Sperre; Nachtreserve weiter AUTO möglich.
- 11: UPDATED – handle_charge/inkrementelle Rechnung unverändert; aktualisierte zentrale _publish_command_batch-Grenze; kein neuer Overlay- oder Care-Algorithmus.
- 12: UPDATED – handle_discharge/Deadband, MIN/Care-Floor vor wirtschaftlicher Korrektur; neutralisieren und zentraler Command-Owner; historische Soll-/Istgrenze erhalten.
- 13: REVIEWED_UNCHANGED – 8/8 referenzierte Funktions-ASTs identisch zu CP288; Harvest FULL_OR_IDLE und Fast FULL_IDLE bleiben getrennt.
- 14: REVIEWED_UNCHANGED – 8/8 referenzierte Funktions-ASTs identisch zu CP288; Reserve, ExportCapture, B/O-Rechnung unverändert.
- 15: UPDATED – run_once und _publish_command_batch: lokale Prioritäten, M-A und Care-E-Scope; unabhängiger Bedarf auch bei blockierter Ausführung, kein globaler Safety-Bypass.
- 16: UPDATED – run_forever/finish_cycle, NeutralPreparationEvidence.after, HTTP-Mismatch-Window: monotone Receipts getrennt von Epoch-/Incidenthistorie; No-write-Care-Ausnahme für überlappenden GET präzisiert.
- 17: REVIEWED_UNCHANGED – 7/7 referenzierte Funktions-ASTs identisch zu CP288; synthetische Rechnung 600+500=1100, smoothing 725, O=400, B+O=1125; kein Wirkungsbeleg.
- 18: UPDATED – record_graph_point/protection_measurement_values und Measurement-/Graph-Verträge: additive Schutzfelder, unresolved state separat; command_effective_w nicht physischer Messwert.
- 19: REVIEWED_UNCHANGED – 7/7 referenzierte Funktions-ASTs identisch zu CP288; Auswahl StrategicShare/ExportCapture, Zeitprofil und Referenz unverändert.
- 20: REVIEWED_UNCHANGED – 4/4 referenzierte Funktions-ASTs identisch zu CP288; S3 requested/effective und calendar fallback unverändert.
- 21: UPDATED – finish_cycle, _update_protection_execution_diagnostic und build_status_view_payload: Warnung, Zyklusbindung, MQTT-Lokaltransport; Polltakte und reine Read-API erhalten. Keine Schutzwirkungsbehauptung.
- 22: REVIEWED_UNCHANGED – Diff _observe: Grid-Stale-Pfad unverändert, nur command_effect-Transition bei unresolved Write geschützt; 6/4 s, Quell-/Controller-Unterscheidung erhalten.
- 23: UPDATED – Care-Episode-Assembler weiterhin unverändert; _observe_protection_omission getrennt und Command-Follow/Inspector additiv. Original-SOC-Zielabschluss ohne Autoritäts-/Kausalitätsbeweis präzisiert.
- 24: UPDATED – qualify_selected, cap_disposition, NeutralPreparationEvidence und _publish_command_batch: frische gerätegebundene Core-Werte, Konflikt/Null-Cap und Vorbereitung; HTTP nur Read.
- 25: REVIEWED_UNCHANGED – record_graph_point ergänzt Schutzfelder/effect-Kategorie ohne Änderung der Primärlimit-Capture. graph JS additiver Inspector/Request-Fence; historisches MIN/MAX nullable unverändert.
- 26: REVIEWED_UNCHANGED – build_status_view_payload neue P0-Warnungen; status_v2.js zusätzlicher MQTT-Fehlerlabel. Hersteller-SoC-Klassifikation/Devicebindung und Diagnoseprojektion unverändert.

---

## Historischer V18.3.0-Nachweis (nicht aktuelle Freigabe)

# V18.3.0 – Source-/Bildreview (CP201)

**AS_BUILT_RELEASE_APPROVED / MANUAL_SOURCE_REVIEW_PASS (nur UML-Atlas) / RELEASE_HOLD.** 26/26 Blätter source- und visuell geprüft durch den Assistenten; kein unabhängiger menschlicher Review behauptet. Keine Software-Release-, Installer- oder Feldfreigabe. Finale Paketprüfung bleibt erforderlich.

- 01: **UPDATED** – Source-review: startup_mode statt erfundenem Modus; HOLD kann Target halten; getrennte Care-/Harvest-/Fast-Ebenen; Richtungsabbau und qualifizierte Nacht-Recovery.
- 02: **UPDATED** – Source-review: vollständige run_once-Reihenfolge einschließlich Care-Grid-Arbitration vor Reserve-/Harvest- und Cross-Charge-Guards sowie Care-Rückkehr bei Deadband/Import.
- 03: **UPDATED** – Source-review: getrennte Low-Surplus-Pfade, physische Referenz/Fallback, S3-Override, isoliertes B, absolute Care-PV vor Fast und Cross-Charge-Neuberechnung.
- 04: **UPDATED** – Source-review: tatsächliche Reason-Priorität, optionale Primary-SOC-Frische, distinct Token-Tupel/Gap, ablaufender Hold und weiter gelatchter Band-Zweig.
- 05: **UPDATED** – Source-review: vollständiges Token-Tupel, A400/R100, kontrollierter Release versus sofortiges Unknown-Zero, kontextgebundener Cap, Care- und CC-Gates.
- 06: **UPDATED** – Source-review: Stale-export-Veto separat von symmetrischer Korrektur, genaue Engage-/Release-Regel, Vorzeichengrenze, drei Aufrufkontexte und enger Notlade-Bypass.
- 07: **UPDATED** – Source-review: Clamp/Late-Effect-Guard, explizites Neutralisieren versus IDLE, aktiver Flash-/Retry-Gate, READY/Dedupe; Resync erneut über Batch-Gate.
- 08: **UPDATED** – Source-review: Command-State-Verifikation vor aktiver Wirkung, originale Live-Beobachtung, Richtungskonflikt, High-SOC-Reklassifikation, Resync ohne Wirkungsbehauptung und getrennte Care-Incident-Recovery.
- 09: **UPDATED** – Source-review: Geräte-/Readback-Bindung, Status-/Historienpfade, B1/B01 und Primary-Limits, Care-Journal/Write-through; Live-GET filtert Kontext-Mismatch ohne State-Invalidierung.
- 10: **UPDATED** – Source-review: Manual-Target-Clamps und Config-Persistenz, feste Nachtreserve vs. AUTO/Care-Floor, Fensterexit und qualifizierte Stale-Recovery.
- 11: **UPDATED** – Source-review: AUTO inkrementell, isoliertes B, getrennte Stale-/Low-Surplus-Pfade, absolute Care-PV vor Fast und CC-Neubewertung.
- 12: **UPDATED** – Source-review: Care-Floor vs. MIN, Richtungsschutz und Mode-Lock, signed Target, CC-Neutralisierung und Command-Return.
- 13: **UPDATED** – Source-review: getrennte Harvest/Fast FULL-Kriterien, unterschiedliche Exportgrößen/Token-Zeitbasis, qualifizierte Referenz, Care-Fast-Arbitration.
- 14: **UPDATED** – Source-review: konfigurierbare Near-Schwelle, S3-Share-Override, Roh- vs. effective_export, Fast-Reserve/Headroom und Care/CC-Override.
- 15: **UPDATED** – Source-review: lokale statt globale Prioritäten, PV vor Grid-Care, persistierter Grid-Dispatch mit enger ökonomischer Ausnahme, absolute PV-Care-Allokation vor Fast und Cross-Charge-Neubewertung von B.
- 16: **UPDATED** – Source-review: getrennte Prozess-, Kalender-, Harvest-/Fast-Receipt- und Care-Zykluszeitachsen; keine physische Wirkung aus Bestätigung.
- 17: **UPDATED** – Source-review: synthetische Methodenrechnung mit expliziten Guards und isolierter Baseline; keine Feld-/Command-Wirkung.
- 18: **UPDATED** – Source-review: Rohtext vs. normalisierte V4-Reasons, Zielstufen-Aliasse, Command- und unabhängige Wirkungsevidenz.
- 19: **UPDATED** – Source-review: alle Harvest-Reasons durch physisches Referenzgate; Season-sma_priority erzwingt ExportCapture; Zeitgrenzen und Fallback sowie Share/Export-Auswahl ohne Wirkungsbehauptung.
- 20: **UPDATED** – Source-review: striktes Opt-in, inklusive Kalendergrenzen inkl. Jahreswechsel, 29. Februar ungültig, Fallback und branch-/referenzgebundene Anwendbarkeit.
- 21: **UPDATED** – Source-review: unabhängige Property-Frische, getrennte Watermarks, Multiunit-SoC, Mini-Zeitfenster und Primary-Limits; read-only GET prüft MQTT-Kontext rein lesend, Producer/Control invalidieren.
- 22: **UPDATED** – Source-review: Diagnose- und Startup-Reconciliation; is_bad=false nicht als neuer physischer Sample-Nachweis bezeichnet.
- 23: **UPDATED** – Source-review: exakte Cycle-/LIVE-Run-Korrelation, historischer Policy- und Barrierenvertrag, PV-HOLD-Retry nur mit gültigem bounded SoC-Trace; Journal-only-Fragmente bei fehlendem Run, keine Ursachen-/Effektaussage.
- 24: **NEW** – Source-review: unabhängige Flash- und Vollständigkeitsprädikate, atomarer Desired-Vergleich, NOT_EVALUABLE getrennt.
- 25: **NEW** – Source-review: unabhängige nullable Grenzen, Sample-/Konfigbindung, Live-Insert, fehlende monotone Zeit, Rebuild ohne Synthese, beide UI-Consumer.
- 26: **NEW** – Source-review: bounded/redacted payload, Prozess-/Verbindungsbindung, UNKNOWN/UNKNOWN_HISTORY und deduplizierte beobachtete Journaländerung.

CP192: PNG-Review 07/08/19/20 bestanden; kompaktes Layout 08/19.

CP195: fachlicher Abgleich 09/21/23; Bildreview der neuen Render ausstehend. Live-GET-Kontextinvalidierung als offener Vertragsbefund in privater Evidenz, keine Runtimeänderung.

CP196: GET-State-Mutation im engen WP2-Datenwahrheitsscope korrigiert; Producer-/Control-Invalidierung unverändert. CP195-Befund historisch erhalten, aktuelle Regression und neue Renderprüfung ausstehend.

CP197: CP196-Regression 177 fokussiert; WP2 832 + 7 Subtests PASS mit PYTHONPATH=.:tests und ResourceWarning=error. Erster Importfehlerlauf als Umgebungsbefund erhalten. Bildreview 09/21/23 bestanden; 01/02/15 Source-Review abgeschlossen, neue Renderprüfung ausstehend.

CP198: CP197 UML-Technik PASS; Safety-/Betriebsartenregression 286 + 63 Subtests PASS. Bildreview 01/15 PASS; 02 Layout-Optimierung; 03/04/05/06 Source-Review abgeschlossen, Bildreview 02–06 ausstehend.

CP199: CP198 Technik PASS; 87 Tests + 13 Subtests PASS. 02 Bildreview PASS; 03–06 präzisierte Terminologie und neu gerendert. 10–14 Source-Review abgeschlossen, neue Renderprüfung 03–06/10–14 offen.

CP200: CP199 Technik PASS; 72 Tests + 16 Subtests PASS. 03–06/10–14 Bildreview PASS; 16–18 Source-Review abgeschlossen; neue Renderprüfung offen.

CP201: CP200 Technik PASS; 16 Tests + 5 Subtests PASS. 16–18 Bildreview PASS. 26/26 Source- und Bildreview vollständig, mit SHA-Bindung; frühere Zwischenstände oben bleiben historische Provenienz. Review durch Assistenten, keine unabhängige menschliche Auditbehauptung. Vollständiger Gate-Lauf nach Checkpoint.

CP272: gezielter Source-Review der durch CP271 betroffenen 09/21/23/25/26. 09 und 21: bestehende Writer-/Query-/UI-Einstiegspunkte und Live-/History-Trennung bleiben korrekt; zusätzliche Legacy-Provenienzpfade in der Source-Trace ergänzt. 23: keine Änderung an Care-Episoden/Run-Barrieren. 25: Primärgrenzen, Capture/Continuity und V3-Persistenz unverändert. 26: Herstellerstatus/Journal/Mapping unverändert. Alle DOT-, SVG- und PNG-Dateien byteidentisch; bestehender Bildreview gilt für dieselben Artefakte. Keine neue visuelle oder unabhängige menschliche Prüfung behauptet.

CP373: Festmodus-Diagnose O5 präzisiert: blockierter aktiver Auftrag durch Late-Effect-Guard erhält expliziten Grund statt POWER_LIMIT; echte Null-Caps, Command-Fence und Dispatch unverändert. Betroffene Quellbindungen 01, 02, 03, 04, 05, 06, 07, 08, 09, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 23, 24, 26. Die vorhandenen Diagramme bilden Schutzsperre, Target-/Limiter-Provenienz und getrennte Wirkung weiterhin korrekt ab (insbesondere 10/18/21); DOT/SVG/PNG bleiben byteidentisch. Kein neuer physischer Wirkungs- oder menschlicher Reviewnachweis.


CP385: V18.4.2-Identitätsdelta; referenzierte Source-Dateihashes unverändert gegenüber CP378, keine neue Reglersemantik. CP378-Review bleibt fachliche Basis. Finale Produkt-/Feldabnahme offen.


CP392: V18.4.3 gegenüber V18.4.2 – alle 26 Diagrammsemantiken REVIEWED_UNCHANGED; ausschließlich Versionslabel geändert. Blätter 07/09/21/26: einzige referenzierte Sourceänderung ist die Python-3.9-kompatible Annotation in mqtt_bridge.py, keine Änderung der Funktionskörper. Alle übrigen Source-Hashes identisch. SVG-Render bytegenau bis auf Label; PNG-Basis reproduziert, neue Render identischer Geometrie, Pixeldelta ausschließlich im Titel. Fachliche und visuelle CP378-Reviewbasis bleibt; kein Produkt-/Feld-/Release-PASS. Neue Installer-Startpfadprüfung im aktuellen As-built dokumentiert. RELEASE_HOLD.


CP403: V18.4.4 UI-/Care-/Settings-Delta; aktuelle Source-/Renderprüfung ausstehend. Historische Reviews sind keine neue Freigabe.


CP404: V18.4.4 gegenüber CP398. 09/18/21/23/26: unabhängige Messwert-/Transportbewertung, Readiness, Journalabfrage on demand und getrennte Reserve-/Stage-/Notlade-Marker; Settingswahl bildet bestehende Booleans ab. 25: Primärgrenzen unverändert. Kein Eingriff in Regelung, Writer, Safety, Evidenzkausalität. 26/26 frühere PNGs reproduziert; 21 ausschließlich Versionslabel, 5 geänderte Blätter visuell geprüft. Zusätzliche Source-Bindungen für Popup, Marker und Settings ergänzt. Assistenzreview, kein unabhängiger menschlicher Audit; RELEASE_HOLD, keine Produkt-/Feldfreigabe.
