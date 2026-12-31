# V18.4.5 – Snapshot der kanonischen Projektquelle 05

FINAL_STAGING. Additive vorgeschlagene Fortschreibung; aktive 05 alleinige Autorität. Private Objektkennungen redigiert.

# ZEC – Persistentes Master-Ledger & Roadmap

## 16.12.2026 – Engineering-Richtlinie V1.0 und Kapazitätsincident CP504

Fortschreibung `ZEC-BL-PROC-CHKPT-LIBRARY-001`: projektübergreifende Richtlinie V1.0 vom Nutzer freigegeben, vollständiges Original gemäß 00, verbindliche Prozessintegration 01/06. CP504-Quota-Fehler durch konkret genehmigte CP497/498-Papierkorbverschiebung und erfolgreichen vollständigen CP504-Readback behoben; tatsächliche freie Quote nicht messbar. Neue geplante Retention CP480–496 nach konkreter Freigabe; keine Löschung erfolgt in dieser Revision. Geschützte CP499–504, CP479, Produkt-/Rollbackanker und sämtliche Originale/Belege bleiben. Bestehende Ledger-IDs und fachliche Pflichten unverändert; dies ist keine Schließung eines Produkt- oder Releaseblockers.

`ZEC-BL-QA-CODE-QUALITY-001`, `ZEC-BL-DEP-PY39-RUNTIME-001`, `ZEC-BL-QA-DEP-ENTRYPOINT-001`: CP503 natives Python 3.9.2/aarch64 Startpfad-PASS am exakt gesperrten V18.4.5-Kandidaten, 105 Dateihashes gebunden, historische V18.4.2-Negativkontrolle PASS; keine Feldinstallation. Externe Tool-/Securitypflichten offen; CP504 Werkzeugbeschaffung vorbereitet, 18/18 Tests; tatsächliche Akquisition/Analysen offen. Vollständige fachliche Pflichtmatrix und finale Paket-/Feld-/Publikationsfreigabe weiterhin offen. CP498 Dualregression je 4.497 + 1.226 Subtests bleibt gültiger Beleg ihres geprüften Stands; CP498/497 ZIPs in Papierkorb, vollständige Inhalte in CP503/504. Keine fiktive Gesamtfreigabe.


## Aktueller Nutzerentscheid 11.12.2026 – dritter Feldvorfall, Fortsetzung V18.4.3 ab CP387

V18.4.2 Feldinstallation FAIL; private technische Freigabe durch reale neue Evidenz überholt, keine erneute Installation oder Publikation. Die beiden bisherigen Fehlerklassen (rsync und alter Bytecode) sind im realen V18.4.2-Installationsablauf behoben nachgewiesen. CP387 bleibt unveränderte Sourcebasis. Nutzerauftrag: Python-3.9-Kompatibilität wiederherstellen, produktiven Startpfad qualifizieren, V18.4.3 regulär fertigstellen; Pi-Modernisierung separat nach Wiederherstellung eines funktionsfähigen ZEC. Keine neue Funktion, keine Scope-Erweiterung, keine Readiness-Lockerung. Alle älteren Statusangaben sind insoweit datierte Provenienz.

### ZEC-BL-DEP-PY39-RUNTIME-001 – Laufzeitkompatibilität (Releaseblocker)
**Status: OPEN / FIELD_ROOT_CAUSE_CONFIRMED.** V18.4.2: 21 TypeError-Tracebacks; `mqtt_bridge.py:45` eager `event_id: int | None = None` unter Python 3.9.2. Minimalfix `Optional[int]` (Import vorhanden), noch nicht umgesetzt. Audit sämtlicher ausgelieferter Python-Dateien auf Syntax, Laufzeit-Annotationen, APIs, Abhängigkeiten und reale Eintrittspfade; nicht allein AST/Compile. Originalincident CP387, SHA256 `407fbfc716ce7acae8443416fffa5c27b212ef9353231f859d60bfc454c9f33f`, Library `[private Bibliotheksreferenz in kanonischer Quelle erhalten]`.

### ZEC-BL-QA-DEP-ENTRYPOINT-001 – vollständiger produktiver Startpfad (Releaseblocker)
**Status: OPEN / QA_GAP_CONFIRMED.** Vor Dienststopp mutationsfreier Preflight mit realer produktiver Importkette, tatsächlicher Zielinterpreter und deklarierten Abhängigkeiten. Native Python-3.9-Qualifikation mit produktivem Einstieg in isolierter Umgebung, synthetischen Inputs, kontrollierten I/O-Grenzen, kein Zugriff auf produktive Daten, keine Gerätewrites. Reale Initialisierung und Health/Ready-Vertrag nachweisen; simulierte Grenzen offenlegen. Exakte V18.4.2 als private Negativkontrolle, korrigierter Kandidat als Positivkontrolle; autonome öffentliche Regression mit kleinen unabhängigen Fixtures, keine privaten Archive als Testabhängigkeit. Alle bestehenden QA-, Warm-Update-, Rollback-, Manifest-, Safety-, Dokument-, Security- und Releasepflichten bleiben. Native Qualifikation CP386 bleibt für Kopie/Cache gültig, nicht für vollständige Runtime.

### ZEC-BL-PLATFORM-MODERNIZATION-001 – Pi-/Python-Modernisierung
**Status: DEFERRED / SPEC_NEEDED.** Eigenständiger Wartungsblock erst nach wieder funktionsfähigem ZEC; Python 3.10 behebt den konkreten Ausdruck, ist aber keine sinnvolle langfristige Zielversion. Python 3.13 als zu prüfende Option, keine Festlegung neuer Mindestversion. Systeminterpreter, apt-Abhängigkeiten, systemd, Mosquitto/EVCC, Backup-/Full-Image-Recovery und Wiederherstellung prüfen. Kein Auftrag zur aktuellen OS-Migration oder zum Austausch von /usr/bin/python3. Nutzerentscheidung über Zielplattform und Supportgrenzen vor Umsetzung.

**Fortschreibung bestehender sieben Incident-IDs:** ZEC-BL-DEP-RSYNC-CONTENT-001 und ZEC-BL-DEP-BYTECODE-INTEGRITY-001: SOURCE_IMPLEMENTED / FIELD_STAGE_PASS; ZEC-BL-DIAG-DEP-SOURCE-IDENTITY-001: FIELD_STAGE_PASS; ZEC-BL-QA-DEP-UPDATE-COLLISION-001 und ZEC-BL-QA-DEP-WARM-UPDATE-001: isolierte finale QA und native Kopier-/Cachequalifikation PASS, neuer Runtime-Scope separat offen; ZEC-BL-DIAG-DEP-MANIFEST-001 und ZEC-BL-DEP-ROLLBACK-OBSERVATION-001: implementiert, beobachtete Rollbacks/Diagnostik erhalten, vollständige aktuelle Feld-/Releasepflichten offen. Keine pauschale Schließung. SAFE_STATE der V18.3.0 bleibt offener Betriebsbefund; physische Wirkung NOT_EVALUABLE. DEP-003, REL-001, P0, 7D-Exporter und alle bisherigen Restpflichten bleiben erhalten.


## Verbindliche Incident-Fortschreibung 10.12.2026 – V18.4.2 (CP384)

V18.4.1 (CP382) technisch vorabgenommen (3860 Tests + 1226 Subtests je Modus), reales Update nach bestandener Kopier-/Manifestprüfung am Datenblatt-Verifier abgebrochen. Registrierte Auslieferungsbytes bleiben unverändert, keine Publikation. V18.3.0 bleibt produktiv/öffentlich. Der Nutzer genehmigte das fokussierte Deployment-Audit und V18.4.2. Feld- und Laborbeweis: `version.py` V18.4.1, alte V18.3.0-Build-ID in Python-3.9-Timestamp-PYC (Flags 0, identische Mtime und 358 Bytes). Keine neue Reglersemantik. CP384 vollständig extern gesichert; 40 fokussierte strikte Tests und 10 isolierte Warm-/Fresh-/Rollback-Transaktionen unter Python 3.13.5 PASS; native 3.9 und finale QA/Feld/Pub offen. Incident-Archiv `[private Bibliotheksreferenz in kanonischer Quelle erhalten]` (SHA256 `9e539d8293d61b465a40941f923fb4c7a220fe4c163b2ef900ee9920db3de096`); Feldbestätigung `[private Bibliotheksreferenz in kanonischer Quelle erhalten]` (SHA256 `8d4da0efbcf40e7196912c44b7b00f154155b2c7c54cfa9d630db07a8d961f42`). Die vier CP379-Findings bleiben erhalten; Kopierkorrektur und frühe/späte Manifestprüfung in CP382 real bestanden. Kein Feld-PASS für V18.4.x.

### ZEC-BL-DEP-BYTECODE-INTEGRITY-001 – Python-Bytecode- und Importintegrität

**Status: SOURCE_IMPLEMENTED / FOCUSED_QA_PASS / NATIVE_AND_FINAL_QA_FIELD_OPEN.** Cacheinventar read-only vor Dienststopp; vollständige sichere Programmcachereinigung nach Backup, erneute Cachebarriere nach Kopie vor jeder Ausführung, manifestbasierte Checked-Hash-Kompilierung, tatsächlicher Importpfad/Version/Build und Smoke-Identität. Keine pauschale Löschung von Nutzerdaten. V18.4.1-Fehler reproduziert. Restpflicht native 3.9, finale Regression und exakte Paket-/Feldabnahme.

### ZEC-BL-QA-DEP-WARM-UPDATE-001 – Realitätsnahe Deployment-Fixtures

**Status: SOURCE_IMPLEMENTED / ISOLATED_TRANSACTION_PASS / NATIVE_AND_FINAL_QA_FIELD_OPEN.** Warm-Vorgänger mit echten Releasebytes, erzeugtem Bytecode (106 alte Caches), drei Invalidierungsmodi, optimierten/adjazenten Caches, Benutzer-/DB-/Kontinuitätsdaten und identischen Zeitstempeln. Beide historischen Feldfehler als Negativkontrollen. 10/10 isolierte Fälle PASS, 104/104 Checked-Hash-Caches bei Erfolg, keine Mutation im Preflight/bei unsicherem Cacheinhalt, Restore exakt. systemd/HTTP/Root-OS simuliert; keine physische Feldwirkung. Native Python 3.9 und exakt finales ZIP noch zu qualifizieren.

### ZEC-BL-DIAG-DEP-SOURCE-IDENTITY-001 – Cacheunabhängige Versionsverifikation

**Status: SOURCE_IMPLEMENTED / FOCUSED_QA_PASS / FINAL_QA_AND_FIELD_OPEN.** Datenblatt-Verifier liest literal-gebundene Identität aus geprüftem Root, nicht aus importiertem version-Modul; fehlende/doppelte/ungültige Konstanten fail-closed. Importidentität vor Migration und nach Kompilierung zusätzlich geprüft. Keine Testabschwächung. Final-/Feldnachweis offen.


## Verbindliche Incident-Fortschreibung 10.12.2026 – V18.4.1 (CP379)

V18.4.0 technisch vorabgenommen (CP378), reales Update vor erstem Neustart des neuen Controllers fehlgeschlagen; keine Publikation. V18.4.0-Auslieferungsidentität unverändert registriert. Nutzerfreigabe zur eng begrenzten Korrektur V18.4.1, kein neuer Funktionsscope. V18.3.0 bleibt produktiv/öffentlich; ältere Statusformulierungen sind insoweit datierte Provenienz. CP379 extern gesichert; 103 fokussierte Tests PASS, noch keine Gesamt- oder Feldfreigabe. Incident-Archiv `[private Bibliotheksreferenz in kanonischer Quelle erhalten]` (SHA256 `2a65c4e6795546db2902df140563e2ad711c684b9ce94c11ee5b080009e979ac`); Feldbestätigung `[private Bibliotheksreferenz in kanonischer Quelle erhalten]` (SHA256 `60fb78303529270e2a4da79083bc0e3e52943edba64ec50d46fa1e8ec598f829`).

### ZEC-BL-DEP-RSYNC-CONTENT-001 – Installer-Kopierintegrität

**Status: SOURCE_IMPLEMENTED / FOCUSED_QA_PASS / FINAL_QA_AND_FIELD_OPEN.** Normierte ZIP-Mtime und gleiche Dateigröße bei verändertem Inhalt: 19/19 reale Hashabweichungen exakt reproduziert. Inhaltsvergleich mittels rsync --checksum, Staging-Verifier vor Migration. Restpflicht: exakte finale Paket-/QA-Verifikation und Feldabnahme; keine pauschale Schließung bestehender Punkte.

### ZEC-BL-QA-DEP-UPDATE-COLLISION-001 – Deployment-Regressionslücke

**Status: SOURCE_IMPLEMENTED / FOCUSED_QA_PASS / FINAL_QA_AND_FIELD_OPEN.** Realer rsync-Aufruf mit unterschiedlichen Beständen, identischer Mtime/Größe; Negativkontrolle und Benutzerdatenerhalt. Vollständiger isolierter Update-Test mit exakter Alt-/Neubasis und finale Dualregression noch offen. Restpflicht: exakte finale Paket-/QA-Verifikation und Feldabnahme; keine pauschale Schließung bestehender Punkte.

### ZEC-BL-DIAG-DEP-MANIFEST-001 – Persistente Manifestdiagnose

**Status: SOURCE_IMPLEMENTED / FOCUSED_QA_PASS / FINAL_QA_AND_FIELD_OPEN.** Fehlerpfade und Gründe im Installerlog und redigierten Supportpaket, kein Verifier aus ungeprüftem Zielbaum. Restpflicht: exakte finale Paket-/QA-Verifikation und Feldabnahme; keine pauschale Schließung bestehender Punkte.

### ZEC-BL-DEP-ROLLBACK-OBSERVATION-001 – Rollback-Beobachtung

**Status: SOURCE_IMPLEMENTED / FOCUSED_QA_PASS / FINAL_QA_AND_FIELD_OPEN.** Zeitlich begrenzte Beobachtung der restaurierten zuvor aktiven Runtime (90 s Beobachtungsfenster, 120 s äußerer Timeout); unveränderte Readiness-/Safety-Kriterien. Realer Rollback 238/238, Health wiederhergestellt, Readiness weiter degraded. Restpflicht: exakte finale Paket-/QA-Verifikation und Feldabnahme; keine pauschale Schließung bestehender Punkte.


## Verbindliche Roadmapkorrektur 10.12.2026 – REL-001, Produktvorrang
Nutzerentscheid: die einfache kostenfreie GitHub-Veröffentlichung gemäß 06 ist der aktuelle Auftrag; kein kostenpflichtiger Tarif, keine zusätzliche Publikationsplattform. Die nachfolgenden historischen Actions-Pflicht-/CLI-Ausnahme-Formulierungen sind insoweit supersediert; sie bleiben als Provenienz erhalten. Kein neuer Hardware-/Produkt- oder Release-PASS. P0, DEP-003, REL-001, 7D-Exporter und bestehende Feld-/QA-Restpflichten bleiben im freigegebenen Scope; WP4, C1-R/C2, Hersteller-Arbitration und sonstige nicht freigegebene Features bleiben gesperrt. Aktueller Codeanker CP363 und dessen verifizierte Nachfolger. Nächste Arbeit: kurzer Standard-Git/gh-Publikationsweg, dann regulärer Produkt-/Releaseabschluss; keine weiteren Spezialproben der aufgegebenen Infrastruktur. Einzelstatus unter REL-001 unten.


Stand: 06.12.2026 · Feldintegration und Fortschreibung des freigegebenen Entwicklungs-/Qualifizierungsumfangs auf Basis des am 04.12. verifizierten Cutovers. Ersatzfassung zur manuellen Einspielung; keine Produkt-Source-, allgemeine HTTP-Write- oder Releasefreigabe.

Quellenrangfolge und Archivschlüssel `B`/`CP288`: 00. Angaben über ältere Builds, CPs, Tests und damalige Freigabestatus sind datierte Provenienz, nicht aktuelle Sperren, Aufträge oder PASS-Nachweise. Aktueller Implementierungsstand = verifizierter Source; aktueller Ledgerstatus ausschließlich 05; Feld-/Releaseidentität 07.

**Einzige Master-Ledger-Autorität:** 05; Release-Snapshots, Migrationsmatrix und alte Originale sind keine zweite Roadmap. Die aktuellen Einträge unten bewahren Status, Auftrag/Restpflicht, Evidenzgrenze und konkrete Detailreferenz. Alle zugeordneten Originalanforderungen, Abnahmen, Entscheidungen, Abhängigkeiten und Provenienz sind ausdrücklich inkorporiert im Umfang des jeweils gültigen Scopes, nicht als historische QA-Eingabe. Historische Detailabschnitte darunter und B-Originale sind keine eigenständige Statusautorität. Keine Schließung/Neufreigabe durch ein Archiv oder eine reine ID-Zählung.

## Roadmap / Freigabegrenzen

- Kritischer neuer Safety-Architekturauftrag vom 03.12.2026: `ZEC-BL-ARCH-SAFETY-PRIORITY-001`, OPEN / SPEC_REQUIRED. P0 und verpflichtender Korrekturscope des nächsten Releases durch Nutzerentscheidung vom 03.12.2026, 23:40 MEZ bestätigt; konkrete Spezifikation, Sourceentwicklung und Releasefreigabe bleiben separat freigabepflichtig. Vor weiterer Produkt-Scopefreigabe Schutzkonflikt behandeln. Bereits verbindliche DEP-003-/REL-001-Pflichten und EVCC-Sperre bleiben erhalten.

- V18.3.0 veröffentlicht (07), Produkt-WP4 EVCC BLOCKED; V0.8 C1-R/C2, V0.8 B2 Hersteller-Arbitration und B02 eigene Kalibrierladepolicy deferred/nicht freigegeben. Neben dem oben genannten P0-Safety-Auftrag bleiben die bereits genehmigten Pflichtaufträge für das nächste reguläre Release die Speicherreserve-/Interaktionsprävention (DEP-003) und Versions-/Auslieferungsprävention (REL-001); keine Freigabe eines Gesamt-Releases daraus ableiten. Regulärer Publikationsworkflow/Actions und individuelle GH-D01..D12 bleiben offen. Keine generelle CLI-Ausnahme und keine neue Entwicklungsfreigabe.
- Vorherige Next-Release-Pflichtfixes Nacht+MIN_SOC/Grid und OBIS-Parser sind technisch implementiert; natürliche spezifische Feldnachweise separat. S3 und Battery Care implementiert, Strategie-B2 usable SOC und Strategie-C1 weiche Kapazitätsgewichtung (Entscheid 18.10.) eigenständig SPEC_NEEDED; Adaptive A1 DEFERRED/EVIDENCE_GAP, nicht aus Ledger gestrichen. Graph Stufe B separat. Fast Capture FULL_IDLE und bounded Evidence-Tooling offen. Keine neue Priorisierung der übrigen offenen Storage-/Frontend-/Analyse-/Simulations-/Multi-/Release-Punkte. Maßgeblich sind vor konkreter Arbeit die Einzelstatus und Nutzerfreigabe.
- Historischer Roadmapwechsel 20.09. → 18.10. bleibt in B:05:L1343-1406 und L1887-1903, nicht aktuelles Sequencing. Historische S1–S9 einzeln unten.

**Fortschreibung 05./06.12.2026 (laufender Hauptentwicklungschat):** Nutzerfreigabe des Phasenplans (Safety-Audit, Zielarchitektur, gemeinsame Entscheidung, Produktionsspezifikation, frühe GH0-Machbarkeit, Entwicklung, GitHub-Automatisierung, QA/Feldabnahme, reguläre Publikation) einschließlich vollständiger GitHub-Automatisierung und 7D-Exporter-Korrektur als nächster Release-Scope. P0, DEP-003 und REL-001 bleiben Pflicht. C als bevorzugte, bedingte Zielarchitektur; B als eingeschränkte Funktionsfreigabe, A als sichere Rückfalloption, Hybrid (MQTT-Write + qualifizierter HTTP-Readback) als zu prüfende Alternative. Nutzerfreigabe für ergebnisoffene technische Qualifizierung und am 06.12. für eng begrenzte beaufsichtigte aktive Q1/Q2-Probe, **nicht** für Produktumbau oder generelle HTTP-Commands. Q1-Testwerkzeug extern gesichert, noch nicht real ausgeführt; Q2 noch nicht ausführbar spezifiziert. Feldübergabe 06.12. integriert (07 §1.2); kein Rücksetzen dieses Arbeitsstands. WP4 bleibt bis zur fachlichen Klärung gesperrt; C1-R/SetConfig, C2/produktives HTTP-only, Hersteller-Arbitration B2 und B02 nicht freigegeben. Zwei neue mobile Fehler unter UI-STATUS-003 und UI-STATUS-EXPERT-001: Regressionsspezifikation und Scopevorschlag, noch keine separate Sourcefreigabe. Frühere Roadmapformulierung „keine neue Entwicklungsfreigabe“ bezieht sich auf den damaligen Stand 04.12., nicht auf die inzwischen ausdrücklich freigegebene Qualifizierung/Scopeaufnahme.

**Abendfortschreibung 06.12.2026 (supersediert nur die vorstehenden datierten Q1-/Evidenzstatusangaben):** Q1 real ausgeführt, vor Write durch SOC-Testfenster abgebrochen, SmartMode bereits 1; keine erneute künstliche Deaktivierung und keine Wiederholung dieser Probe erforderlich. Natürliche MQTT-Entlade-/Neutralisierungswirkung in 07 §1.3 gestützt, keine Lade-/HTTP-Write-Abnahme. Hybridbetrieb als erster möglicher Freigabekandidat innerhalb Ziel C vorgeschlagen, noch keine Entscheidung über den produktiven Transportumfang. Nutzerbeobachtung fehlgeschlagener fester Ladung bei niedrigem SOC explizit in P0 und CMD-OBS integrieren (07 §1.3). GH0 lokale Transferprobe 8/8 PASS laut Audit, privates Remote-Testrepository erreichbar, konkrete Write-Nutzung noch nicht autorisiert, kein produktiver GitHub-Write. Keine Produktänderung, keine neue Source-/Safety-/Releasefreigabe.

## Aktuelle persistente Einzelpunkte

Statusbezeichnungen sind fachliche Dispositionen, keine zusätzlichen Gates. Quellen-/Evidenzkürzel B gemäß 00. Die Detailstellen sind vor betroffenen Entscheidungen vollständig zu lesen; ursprüngliche Status-/Zeit-/Versionsangaben sind Provenienz und dürfen den aktuellen Einzelstatus nicht überschreiben.

### ZEC-BL-ANALYSIS-HANDOFF-001 – Graph-Auswahl an bestehenden Analyse-Service

**Status:** `OPEN`. Reproduzierbares Graph-Untersuchungsobjekt an bestehenden Analysedienst; Zeitraum, Zeitzone, REAL, Guided/Free, Series/Entities, historische Config/Topologie, Coverage und Fokus; keine Graph-Kausalitätsentscheidung.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L1494-1501; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L1383,1402,1470,1494.

#### Fachlicher Detailvertrag / ursprüngliche Entscheidungskette

Originaltitel: Graph-Auswahl an bestehenden Analyse-Service. Exakter Originalabschnitt B:05:L1494-1502; nachfolgende ältere Status-/Scope-Angaben sind historisch, aktuelle Entscheidung ausschließlich im ersten Statusabsatz dieser ID. Fachliche Anforderungen, Abnahmen und Beweisgrenzen gelten im jeweiligen weiterhin gültigen Scope.

- **Historischer Status (Originalangabe):** OPEN.
- **Produktkette:** Status → Graph-Exploration → Analyse-Handoff → bestehender Analysedienst.
- Historische Graphplanung spezifiziert die Aktion `In Analyse untersuchen`.
- Handoff soll ein reproduzierbares Untersuchungsobjekt übertragen, mindestens Zeitraum/Selection, Zeitzone, REAL-Dataset, Guided/Free-Kontext, relevante Series/Entities, historische Version/Config/Topologie, Coverage/Evidence und optional Fokuszeitpunkt.
- Der Graph entscheidet keine Kausalität; der Analysedienst bewertet nach Analyse-Regelwerk.
- Aktuell fehlt die Aktion; `replay_web.py` ist im Startpfad primär dateibasiert.

### ZEC-BL-ARCH-EVCC-INTERLOCK-001 – Read-only EVCC-Intent und ZEC-Wirtschaftskommando-Veto

**Status:** `BLOCKED_PRODUCT_WP4 / NO_SOURCE_AUTHORIZATION`. Default AUS, eindeutige Device-/API-/Versionsbindung, exklusives Fremdintent-Veto auf alle Wirtschafts-Commands/Resyncs, notwendige 0-W-Safety; Opt-out/Release sicher; Care-Notladung vs EVCC offen, Variante B deferred; alle 78 Fälle/5 Kanten erhalten, kein EVCC-Write.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L143,166-189; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L143,166.

### ZEC-BL-ARCH-SAFETY-PRIORITY-001 – Physische Hardwareschutzpriorität, Schutzkonflikte und sichere Degradation

**Status:** `FIELD_CONFIRMED / ARCHITECTURE_DEFECT / OPEN / SPEC_REQUIRED` (reale Bestätigung aus Feldanalyse 03.12.; Original-Feldarchiv unabhängig rückgelesen und ausgewertet 05.12.; CP288-Mechanismus im Source nachvollzogen; zusätzliche Feldszenarien 06.12. in 07 §1.2). `implementation_state=none` für die Korrektur. **Verbindliche Priorität / Releasebindung:** P0 / verpflichtender Korrekturscope des nächsten Releases, ausdrücklich bestätigt am 03.12.2026 um 23:40 MEZ. Konkrete Spezifikation, Sourceentwicklung und Releasefreigabe bleiben separat freigabepflichtig; keine konkrete Lösungsarchitektur beschlossen. Kein bloßer Battery-Care-Patch und keine pauschale Guardlockerung.

**Aktuelle Spezifikationsfortschreibung 06.12.:** Phase 1/2 fortgeschritten, dynamische Controller-Vertiefung wegen fehlendem gepinntem Paho in Entwicklungsumgebung noch nicht vollständig; keine Product-Sourceänderung. Gemeinsame Zielrichtung: Schutzbedarf, sichere Ausführbarkeit und physische Wirkung als eigenständige Zustände; Transport-/Readback-Arbitration unter genau einem Owner, kein zweiter Regler. Neue Evidenz 07 §1.2: OFF/OFF bei HA-enable aus, danach ON/ON mit partiellen Live-Properties, 0/0-Geräteanzeige und lang andauernde unbestätigte Neutralisierung; 44 % SOC ist kein neuer nachgewiesener E-Schutzunterlassungsfall. Vorherigen P0-Fall vom 03.12. nicht relativieren. Zeit seit erkanntem unerfülltem Schutzbedarf (auch während Telemetriepause/Restart) von qualifizierter Wirkungsbeobachtungsdauer, Mismatch und Guard-Laufzeit unterscheiden; persistente Risiko-/Eskalationshistorie nicht als aktuelle Command-Autorisierung wiederherstellen. Keine Zeitfreigabe, kein bloßer Stale-Schwellen-Workaround. Testinputs im bestehenden Abnahmeplan: F06-S1 kombinierter OFF/OFF- und HTTP-Verlust bei R/N/E, MIN/MAX, Nachtreserve; F06-S2 selektive MQTT-Frische/HTTP vollständig, SmartMode 0/1, Schutzbedarf unabhängig auswerten; F06-S3 lange Neutralisierung, wiederholte identische Snapshots, Restart, epoch-/identitygebundene neue Evidenz und verspätete Commands; F06-S4 gescheiterte Gegenlimit-/Teilsequenz, echte 0-W-Gerätecap versus unbekannt, sichere Eskalation/Recovery; F06-S5 STOP_HOLD/SAFE_STATE/BMS/Temperatur/Cross-Charge/EVCC-Konflikte und alle vorhandenen Schutzgrenzen. Diese Testinputs präzisieren den bestehenden P0-Auftrag, keine neue normative Guard-/Write-Freigabe. Exitbedingungen D unverändert; echte Wirkung bleibt getrennt NOT_EVALUABLE, wenn nicht belegt.

**Ergänzung P0 vom 06.12. abends – manuelle Schutzintervention:** Nutzer berichtet wenige Tage zuvor bei sehr niedrigem SOC Modus „Feste Ladung“ gewählt, keine Ladeleistung beobachtet, danach per Zendure-App bis knapp 50 % geladen. `USER_REPORTED / EPISODE_RAW_EVIDENCE_PENDING / SOURCE_MECHANISM_IDENTIFIED` (07 §1.3). Nicht als eigenständig bestätigte Firmwareursache oder gesicherte Guard-Ursache klassifizieren. Manuelle Ladeintention ist unabhängig von AUTO/Care-Policy, aber kein Safety-Override. CP288 `controller_logic.py` 4730–4749, 4818–4861, 464–475, 2810–2850: aktive Ladung durch gemeinsamen Guard blockierbar. Diagnose `applied_signed` ist nicht physische Wirkung. Zusätzliche geplante Abnahmen F06-M1: bei niedrigem frischem SOC, gültigem Ladeziel/-leistung und gesundem Gerätevertrag feste Ladung unabhängig von Grid/AUTO; F06-M2: aktiver Late-Effect-Guard + frische neutrale HTTP-Evidenz, sichere Recovery auch bei fehlender MQTT-Live-Evidenz; F06-M3: fehlender/stale/conflicting SOC/SmartMode, BMS/Temperatur-/Gerätegrenzen, Ziel erreicht, 0-W-Konfiguration und fehlende Ausführbarkeit jeweils unterscheidbar, keine unzulässigen Writes; F06-M4: erneuter Wechsel STOP_HOLD, AUTO, Richtung und manuelle Zieländerung bei ausstehenden/späten Commands, kein zweiter Owner/kein Replay; F06-M5: explizite verständliche Eskalation bei nicht umsetzbarer Ladeintention im kritischen SOC, Nutzerintervention und Rückgabe der Commandautorität ohne automatisches Starten einer ungeprüften App-/HTTP-Steuerung. Bestehende Care-Notladeausnahme nicht auf manuelle Modi erweitern, STOP_HOLD absolut, keine Lockerung von 03/Hardwareschonung. Regression feste Entladung, NIGHT, AUTO/Care, Neutralisierung; echte Ladewirkung separat nachzuweisen. Historische Episode nicht Voraussetzung für Spezifikationsfortgang.

**Verbindliche Nutzerpräzisierung 06.12. – symmetrische Festmodus-Ausführungspflicht:** Datum der berichteten erfolglosen ZEC-Festladung nun 03.12.2026 etwa 22:15 MEZ; danach App-Ladung. Original-App-Screenshot (07 §1.3) stützt Ladefähigkeit in späterer Situation, keine kausale ZEC-Root-Cause. Normative Zielpräzisierung 03 §1a: gültiger expliziter FIXED_CHARGE-/FIXED_DISCHARGE-Auftrag innerhalb der definierten Schutzgrenzen verbindlich, nicht bloße Wirtschaftlichkeitspräferenz; zulässigen Teil ausführen und Wirkung prüfen. Bei Unsicherheit sichere alternative Evidenz, Recovery und geeignete qualifizierte Ausführungspfade aktiv bewerten, Unterlassungsrisiko berücksichtigen, nicht unbegrenzt still blockieren. Nicht erfüllbarer Auftrag sofort mit konkretem Grund und erforderlicher sicherer Nutzerintervention diagnostizieren, bei fortdauerndem Bedarf persistent eskalieren. Keine automatische Ausnahme für Cross-Charge/EVCC, kein Safety-Bypass, keine produktive HTTP-Write- oder neue Sourcefreigabe. F06-M1–M5 symmetrisch für beide Festmodi erweitern: F06-M6 gesundes FIXED_CHARGE/FIXED_DISCHARGE mit fehlendem Grid/AUTO-Signal, Limits/Ziel erreicht, positive und negative Sollwerte und echte 0-Cap vs unknown; F06-M7 selektive MQTT-Ausfälle, qualifizierte HTTP-Evidenz, tatsächlicher Commandausfall, delayed/mixed/restarted owner, explizite sichere Nichtausführung versus nicht evaluierbare Wirkung; F06-M8 Nutzerwechsel/Abbruch/STOP_HOLD und Herstellerintervention mit exklusiver Autorität, keine implizite Wiederaufnahme alter Intents. Physischer Lade- und Entladewirkungsnachweis getrennt; historisches Zeitfenster 03.12. 18:20–24:00 gezielt read-only soweit vorhanden, kein künstlicher Niedrig-SOC-Test und keine Voraussetzung für die Weiterentwicklung der Spezifikation. P0-Releasebindung/Status und bisherige Abnahmen unverändert.

**Anforderung A:** Verbindliche übergeordnete Norm 03 §1, Schutzhandlung und Schutzunterlassung gemeinsam bewerten. Ausgangsbefund und Beweisgrenzen 07 §1 (03.12.2026), tatsächlicher CP288-Mechanismus 02. Eine weitere Langzeitmessung zur Bestätigung des bereits übermittelt bestätigten Architekturproblems ist keine Vorbedingung der Spezifikationsarbeit; Originaldaten für reproduzierbare Regression und Bewertung sichern. Kein nachgewiesener Batterieschaden, keine belegte Firmware-Root-Cause.

**Anforderung B – vollständiges Safety-Architekturaudit:** sämtliche Schutzmechanismen und ihre Wechselwirkungen, insbesondere Battery Care (alle Stufen), MIN/MAX-SOC, Nachtreserve; BMS/Temperatur/Geräteschutz; Command Safety, Late-Effect-Guard, Neutralisierung/Recovery; MQTT/HTTP/Freshness; Cross-Charge, SAFE_STATE, STOP_HOLD; künftige externe Steuerungs-/Arbitrationpfade. Prioritätskonflikte, gegenseitige Blockaden, dauerhaft aktive Guards, ausbleibende Schutzhandlungen, sichere Recovery, alternative Handlungsmöglichkeiten und zeitlich zunehmendes physisches Risiko untersuchen. Nicht auf den beobachteten Care-Pfad beschränken.

**Anforderung C – sichere Degradation/Eskalation:** Zielpflichten gemäß 03 §1; geeignete sichere Alternativen und konkrete Qualifizierung spezifizieren, ausdrücklich auch möglichen HTTP-Commandpfad evaluieren (C bevorzugt, Produktarchitektur noch nicht beschlossen; nur begrenzte Q1/Q2-Qualifizierungsfreigabe vom 06.12., keine produktive Schreibfreigabe). Ein einziger Commandowner bleibt bestehende Grenze. Kollisionen mit physischem BMS/Temperatur/Geräteschutz und vorhandenen STOP_HOLD-/SAFE_STATE-/Recovery-/Cross-Charge-Regeln explizit auflösen, niemals pauschal umgehen. Bei nicht erreichbarem Schutzziel persistente, verständliche Eskalation und nötige Nutzerintervention. Kein automatischer Zeitablauf als Commandfreigabe.

**Anforderung D / Exit:** Gesamtwirkung der Schutzmechanismen auf physische Ziele gemäß 03 §9, 01 §8 und 06; vollständige Wechselwirkungsanalyse und freigegebene Risiko-/Prioritäts-/Degradations-/Recovery-/Eskalationsspezifikation, kombinierte Fehler und längerfristige Ausfälle (auch kritischer SOC ohne Episode oder Command), Schutzfähigkeit und Unterlassungsrisiken, Regression der bestehenden Schutzgrenzen, nachgewiesene Zustandslogik/Rechnung/physische Wirkung/Recovery bzw. explizite NOT_EVALUABLE-Grenzen. Kein neuer paralleler QA-Prozess. Erst nach separater Source-/Abnahmefreigabe umsetzen; konkrete Lösungsarchitektur hier nicht vorweggenommen.

**Abhängigkeiten:** `ZEC-BL-BATCARE-001`, `ZEC-BL-ARCH-ZENDURE-COMMS-001`, `ZEC-BL-CMD-OBS-001`; `ZEC-BL-ARCH-EVCC-INTERLOCK-001` (bestehende Sperre bleibt), separater Werkzeugbefund `ZEC-BL-DIAG-BATCARE-7D-TOOL-001`. Keine Zusammenlegung oder Schließung dieser IDs.

**Provenienz:** Nutzerentscheidung und übermittelte Feldanalyse 03.12.2026, Originalreferenz und Zahlen ausschließlich in 07; vollständige übermittelte Textfassung im Migrationscheckpoint MCP024 unter `audit/MCP024_USER_FINDING_20261203.md`. Keine neue aktive Projektdatei.

### ZEC-BL-ARCH-ZENDURE-COMMS-001 – Rollen/Parität von MQTT, HTTP und genau einem Command-Owner

**Status:** `PARTIAL / V18.3.0_WP2_IMPLEMENTED / OPEN_FUTURE`. MQTT-first ein Commandowner, source-/identity-/receiptgebundene Telemetrie, getrennte HTTP-Fallback-/Readback-/Wirkungsdiagnose; C1-D/P im genehmigten Scope umgesetzt, C1-R SetConfig nicht freigegeben, C2 und HTTP-only Architektur offen; natürliche Recovery/Herstellerursache nicht bewiesen.

Sicherheitsrelevante Transport-/Guard-Wechselwirkungen und sichere Alternativen sind im übergeordneten `ZEC-BL-ARCH-SAFETY-PRIORITY-001` zu auditieren. C1-R/C2/produktives HTTP-only bleiben ohne neue Freigabe; begrenzte aktive Transportqualifizierung Q1/Q2 ausdrücklich freigegeben, nicht SetConfig.

**Qualifizierungs- und Testfortschreibung 06.12. (07 §1.2):** Aktivierungsabsicht, tatsächlicher HA-enable-Zustand, Cloud-/HA-Verbindung, Brokertransport, gerätegebundene Liveness, per-Property-Freshness, vollständiger Command-State, Readback, physische Wirkung und stabile Recovery getrennt. 279 Live-Nachrichten/180 s unabhängig berichtet, aber alle vier Command-State-Properties fehlen; Delta-/Event-/Heartbeat-Publish-Semantik offen, keine statische Property automatisch frisch; `packInputPower` nicht mit `gridInputPower` gleichsetzen. Hersteller-Buildauszug max. 2 HTTP-Sockets, RX 512 B, Stack 3072, 6 URI-Handler, RPC-Body 2560 B: deklarierte Limits, keine tatsächliche Kapazitäts-/Payloadgarantie. Für B/C gemeinsamer gerätebezogener, serialisierter Read-/Write-Scheduler (Kandidat: bestehender Single-Thread-HTTP-Worker statt zweitem Poller), höchstens ein ZEC-in-flight Request pro Gerät, begrenzte aktuelle Intents statt unbeschränkter FIFO, kein blockierendes I/O im Regelzyklus, keine ungeplante Pollratenerhöhung; Command-/Readback-Priorität, Backoff/Deadlines, Epoch-/Generation-/Devicebindung, Ressourcenfreigabe und sichere Behandlung verspäteter/unklarer Writes spezifizieren. Zweites Socket nicht als frei garantiert betrachten. Firmware-RAM/TLS-Werte als Hypotheseninput, nicht Root-Cause oder Health-Gate. F06-C1 HA OFF unbekannt/absichtlich deaktiviert, HTTP erreichbar, keine Autoaktivierung; F06-C2 ON/ON nach Reboot bei lückenhaftem Live-State, retained/alte Evidenz und Neustartgenerationen; F06-C3 GET-RPC 405, kein POST-Eskalationspfad; F06-C4 Socket-/Timeout-/konkurrierende GETs, begrenzter Worker und Last-/Latenzregression inklusive Pi/Fast Capture; F06-C5 Q1 einzelne SmartMode-Aktivierung (kein Powerwrite), differenzieller HTTP-Readback nach MQTT oder HTTP, keine zweite Schreibautorität, keine künstliche Deaktivierung; Q2 erst nach sicherer Abbruchspezifikation und frischem SmartMode, konkrete Wirkung/Neutralisierung, keine Wiederholung bei unklarem Write. Vormittagsprobe ist vor Reboot, alte SmartMode-/Guard-Werte nicht als aktuelle Testbasis übernehmen. Q1 bestehendes unverändertes Paket weiterhin nur nach erneuter aktueller Vor-Ort-Prüfung, HA ON für MQTT-Test, keine laufende OTA/Recovery/Rekonfiguration, andere HTTP-Poller/Console-Requests beenden, keine automatischen HA-/App-Writes; bei nicht bestätigbaren Voraussetzungen kein Test. Keine Rohpayloads/Secrets in öffentlicher Evidenz. Herstellerfragen zu HA-enable-Persistenz, Reboot/Cloud-Reconnect, TLS-Arena min/fb, Delta/Full-State-Vertrag und SmartMode/Flash-/HTTP-Vertrag offen; Ticket #473148 und Issue #110, #109 für API-Schema, kein Posting freigegeben.

**Abendfortschreibung 06.12.:** Q1 ohne Write abgebrochen, beobachtet SmartMode 1. Keine künstliche erneute Deaktivierung. 68 neue Publish-Ereignisse nach Neustart, reale Entlade- und Neutralisierungsbelege (07 §1.3); bisherige aktive MQTT-Q2-Entladeprobe für diese Fragestellung nicht mehr erforderlich (Empfehlung); keine Verallgemeinerung auf Lade-, Richtungswechsel-, unklare Write-, HTTP-Write- oder Worst-Case-Wirkung. Hybrid als erster Freigabekandidat empfohlen, C Zielarchitektur bedingt; konkrete Spezifikation und Produktfreigabe offen. Q1/Q2-Freigabe unverändert eng begrenzt, kein neues reales Testkommando allein aus dieser Fortschreibung.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L119,209-255,263-303,332-339,2241; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L119,141,209,221-224,232,245,263,297,332,2241.

### ZEC-BL-BATCARE-001 – Battery Care / Winter- und Reserve-SOC-Erhaltung

**Status:** `IMPLEMENTED / LIMITED_RESERVE_FIELD_PASS / OTHER_EFFECT_PENDING`. Saisonale Reserve und drei freigegebene Stufen, einziger Publisher und begrenzte Cross-Charge-Notladeausnahme; R/N/E/Cap, Persistenz/Recovery/Journal; natürliche Reserve 29./30.10. belegt, PV-Kausalmehrertrag, N/E und Fehlerwirkung offen; EVCC keine neue Ausnahme.

03.12.2026: Übermittelter Feldbefund blockierter aktiver PV-/N-/E-Schutzhandlungen trotz unterschrittener E-Schwelle (07); Korrektur über `ZEC-BL-ARCH-SAFETY-PRIORITY-001`, nicht lokaler Care-Patch. Historische Reserve-PASS-Episoden bleiben datiert gültig, keine heutige Gesamtwirkungsfreigabe.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L907-920,1039-1139,1575-1595; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L353,873,875,889,907,937,961,965,969,973,977,981,985,989,993,999,1005,1010,1014,1020,1026,1032,1036,1041,1046,1051,1053,1057,1063,1065,1069,1075,1083,1088,1093,1098,1105,1112,1117,1122,1126,1130,1136,1149,1162,1357,1381,1575.

**Verbindliche Fachoriginal-Zielbindung:** B / `ZEC_STRATEGIEARCHITEKTUR_ENTSCHEIDUNGSSTAND_20261018.md` Zeilen 1–6, 15–27, 60–85. Vor betroffener Änderung den vollständigen einschlägigen Originalvertrag gemäß 00 lesen; ursprüngliche Scope-/Versions-/Test-/Feldstatus sind datiert. Aktueller Einzelstatus oben, fachliche Schutz- und Abnahmebedingungen im weiterhin gültigen Geltungsbereich; keine neue Sourcefreigabe.

#### Fachlicher Detailvertrag / ursprüngliche Entscheidungskette

Originaltitel: Battery Care / Winter- und Reserve-SOC-Erhaltung. Exakter Originalabschnitt B:05:L1575-1595; nachfolgende ältere Status-/Scope-Angaben sind historisch, aktuelle Entscheidung ausschließlich im ersten Statusabsatz dieser ID. Fachliche Anforderungen, Abnahmen und Beweisgrenzen gelten im jeweiligen weiterhin gültigen Scope.

- **Aktuelle Winterpriorität 18.10.2026:** `SPEC_NEEDED`; nach S3 möglichst zeitnah, bei übergroßem B2/C1-Aufwand **vorziehen** statt komplexe Allokationsscopes vor Winter zu erzwingen. Primärer zu prüfender Zweck: Zendure in langen Schwachertragsphasen nicht unnötig auf sehr niedrigem SOC halten; reale Nutzerbeobachtung, dass bei ca. 9 % keine autonome Nachladung beobachtet wurde, ist keine Garantie über sämtliche BMS-Modi. Saison-Policy, PV-Vorrang, explizit genehmigte optionale Netzladung, Episode, Trigger/Ziel-SOC, Hysterese, Cross-Charge-Verbot, Hardware- und Recoveryvertrag vor Sourcearbeit spezifizieren. Keine Netzladefreigabe aus B2 oder C1 ableiten. Die historische „nach Adaptive“-Bindung unten ist durch diese Entscheidung hinsichtlich Reihenfolge supersediert.


- **Historischer Status (Originalangabe):** SPEC_NEEDED.
- **Roadmappriorität ab 20.09.2026:** unmittelbar nach `ZEC-BL-CTRL-ADAPTIVE-001`, ausdrücklich wegen der zeitnahen Winterrelevanz.
- **Wichtig:** Es existiert keine freigegebene Battery-Care-Spezifikation. Der Chat vom 11.08.2026 wird als **Brainstorming-Provenienz** erhalten, nicht als normative Entscheidung.
- Recoverter Brainstorming-Input, ausdrücklich neu zu prüfen:
  - opt-in / default-off als Idee;
  - kalendergebundene Wirksamkeit über Jahreswechsel;
  - Trigger-SOC → Ziel-SOC als echte Episode/Hysterese statt Nachregeln am Ziel;
  - mögliche Policy-/Episode-Architektur statt komplett neuem gleichrangigem Hauptmodus;
  - Safety, MIN/MAX, Command-Guards/Recovery und Cross-Charge bleiben übergeordnet;
  - bei aktiver Episode und temporärer Ladesperre eher HOLD als unbeabsichtigtes Weiterentladen;
  - offene Grundsatzfrage, ob kontrollierte Netzladung für Reserveerhaltung zulässig sein soll; niemals SMA→Zendure-Cross-Charge;
  - eigener Battery-Care-Leistungscap als mögliche Hardwareschonungsoption;
  - Restart benötigt bei echter Hysterese möglicherweise restartfeste Episode-Provenienz, die selbst niemals ein Kommando autorisiert;
  - Leap-Day-/Kalendersemantik, SOC-Freshness, Exit-Neutralisierung, Events/Measurement/Settings und No-Regression sind zu spezifizieren.
- Beispielwerte aus dem Brainstorming (z. B. 12/20 %) sind **keine allgemeinen Softwaredefaults**.

### ZEC-BL-BATCARE-CALIBRATION-AUTO-001 – neue bewusst zurückgestellte B02-Idee

**Status:** `DEFERRED / NO_CODE_AUTHORIZATION`. B02 mögliche vierte eigene 100%-Kalibrierladestufe; erst Herstellerverhalten und Zusatznutzen belegen, separat spezifizieren/freigeben; keine neue Netzlade-/Cross-Charge-Ausnahme.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L784-790,2210; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L141,330,352,606,744,784,2210.

### ZEC-BL-BATCARE-FULLSOC-OBS-001 – neuer B01-Umfang, letzte beobachtete 100-%-Ladung

**Status:** `IMPLEMENTED_B01 / OBSERVABILITY_ONLY`. Letzte valide beobachtete 100% gerätebezogen/persistent, unabhängig von Care-Aktivität; unbekannt —, keine Kalibrierung behaupten, begrenzte I/O; B1 socStatus separat.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L742,776-783,233; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L233,330,351,742,776.

### ZEC-BL-BATCARE-MFR-CALIBRATION-001 – Herstellerseitige Kalibrierung erkennen und konfliktfrei mit ZEC betreiben

**Status:** `B1_OBSERVATION_IMPLEMENTED / B2_DEFERRED`. CP288 MQTT socStatus beobachtend, ungeprüftes Mapping bleibt UNKNOWN; aktive Arbitration/Herstellerladewirkung nicht bewiesen/freigegeben; Firmware-/Device-/Rawmapping, Safetykonflikte und Naturbelege vor weiterem Scope.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L141,225,321-331; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L141,225,321,351.

### ZEC-BL-BATCARE-PV-STABILITY-001 – PV-Care-Stufenflattern / Limit-Publishes untersuchen

**Status:** `OPEN / DIFFERENTIAL_TESTED / FIELD_OBSERVATION_PENDING`. 18 Stage-Eintritte, 33 Inputlimit-Publishes ohne bestätigte physische Richtungswechsel; kein eigenständiger PV-Reglerdefekt belegt, keine Tuning-/Hardwareverschleißbehauptung; tatsächliche Stabilität weiter beobachten.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L816,831,853,864,885-892; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L816,831,853,864,885.

### ZEC-BL-BATCARE-RESERVE-EVENT-001 – Dedupliziertes Reservejournal, Request und reale 0-W-Wirkung getrennt

**Status:** `IMPLEMENTED / GENERAL_FIELD_V18_0_1 / REGRESSION_CORRECTED_V18_2_0`. Dedupliziertes Reservejournal, Request und reale 0-W-Wirkung getrennt; invalid/NULL/fehlende Beobachtung darf keinen bestätigten Effekt liefern; historische Regression und Korrektur behalten.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L702,814,844,917; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L702,829,844,917.

### ZEC-BL-BATCARE-SEASON-UX-001 – TT.MM.-Saisoneingabe, intern MM-DD ohne Jahressemantik

**Status:** `IMPLEMENTED / GENERAL_FIELD_V18_0_1`. TT.MM.-Saisoneingabe, intern MM-DD ohne Jahressemantik; kein Controlchange; spezielle Browser-/Naturfälle nicht pauschal PASS.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L829,841,914,928; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L829,841,914,928,949.

### ZEC-BL-BATCARE-STATUS-UX-001 – Variante A Schild/Schutz aktiv ohne linken Farbstreifen

**Status:** `IMPLEMENTED / GENERAL_FIELD_V18_0_1`. Variante A Schild/Schutz aktiv ohne linken Farbstreifen; sechs Zustände, A11y und bestehendes blaues Info, Warnungen erhalten; keine zusätzliche Kartenänderungsfreigabe.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L829,843,916,933; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L829,843,916,933,949.

### ZEC-BL-BATTERY-SOH-001 – diagnostische reale Kapazitäts-/Alterungserkennung (NEU 18.10.2026)

**Status:** `DEFERRED / SPEC_NEEDED`. Diagnostische reale Kapazitäts-/Alterungsschätzung, getrennt von Control/SOC-Limits/Adaptive/B2/C1/Care; validierte Methodik/Messqualität vor Wirkung.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L1596-1602,2041; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L1138,1596,2041,2044.

**Verbindliche Fachoriginal-Zielbindung:** B / `ZEC_STRATEGIEARCHITEKTUR_ENTSCHEIDUNGSSTAND_20261018.md` Zeilen 1–6, 15–27. Vor betroffener Änderung den vollständigen einschlägigen Originalvertrag gemäß 00 lesen; ursprüngliche Scope-/Versions-/Test-/Feldstatus sind datiert. Aktueller Einzelstatus oben, fachliche Schutz- und Abnahmebedingungen im weiterhin gültigen Geltungsbereich; keine neue Sourcefreigabe.

#### Fachlicher Detailvertrag / ursprüngliche Entscheidungskette

Originaltitel: diagnostische reale Kapazitäts-/Alterungserkennung (NEU 18.10.2026). Exakter Originalabschnitt B:05:L1596-1602; nachfolgende ältere Status-/Scope-Angaben sind historisch, aktuelle Entscheidung ausschließlich im ersten Statusabsatz dieser ID. Fachliche Anforderungen, Abnahmen und Beweisgrenzen gelten im jeweiligen weiterhin gültigen Scope.

- **Historischer Status (Originalangabe):** `DEFERRED / SPEC_NEEDED`; `implementation_state=none`; eigenständige Diagnostik, **nicht** B2/C1/Adaptive oder Battery Care automatisch integriert.
- **Provenienz:** Herbst-/Adaptive-Fachgespräch vom 18.10.2026; bisheriger Hinweis auf Ladeannahme-/Taperlernen unter `ZEC-BL-CTRL-001` ersetzt keine reale Energie-/SOH-Kapazitätsbestimmung.
- **Zweck:** langfristig erkennen, ob die unter definierten und vergleichbaren Bedingungen messbare effektive Batteriekapazität abnimmt. Messpunkt (AC/Batterieseite), Wirkungsgrad, BMS-SOC-Korrekturen, Temperatur, Anfangs-/End-SOC, Mindesthub, Metadatenqualität und Unsicherheit sind vor jeder quantitativen SOH-Aussage zu klären.
- **Nichtziele:** kein unmittelbares Ändern von SOC-, Batterie-, Lade-/Entlade- oder Commandgrenzen; keine Alterungsdiagnose aus bloßer Ladeleistungs-/Taperabweichung; kein Automatik-Ersatz der Nennkapazität in C1. Erst Datentauglichkeit prüfen; bei unzureichender Evidenz `NOT_EVALUABLE`.

### ZEC-BL-CMD-OBS-001 – Command-/Readback-Feldevidenz

**Status:** `OPEN / EVIDENCE`. Publish, Readback, physische Wirkung, Neutralisierung, Resync und Recovery trennen; Flash/acMode-/Wiederholungsaudit firmwaregebunden; keine Flashzählung aus Publishes oder Resyncunterdrückung; natürliche Evidenz begrenzt.

**06.12.2026 – neue Evidenz und Source-Trace:** E06 zeigt 366798 s nicht bestätigte 0-W-Neutralisierung (07 §1.2); nicht mit durchgehend aktiver Guard-Laufzeit, physischen Fehlleistungsstunden oder tatsächlich gesendeten Resyncs gleichsetzen. CP288 `controller_logic.py` 3029–3046 erzeugt den Wortlaut aus `elapsed_s`; 3241–3287 Neutralisierungs-Mismatch und Retry, 3016–3027 verschiebt Beobachtungstimer um Telemetriepause, 403–420 separate monotone Guard-Dauer; 150–158 und `state.py` 395–404 initialisieren Laufzeitfelder, kein aus E06 ableitbarer prozessübergreifender Timerbeweis. 3187–3207 frühe MQTT-Unsicherheitsrückkehr vor Guard-Evaluation; 564–637 SmartMode/0/0 und unabhängige Neutralitätsbeobachtung. F06-O1 Mismatchtext/Timer kann nicht als Sendebestätigung gelten; F06-O2 getrennte Wand-/Monotonzeit, Telemetriepausen, Epochwechsel und persistierte Incidenthistorie ohne alte Freigabe; F06-O3 Nachweis Commandversuch/Transportannahme/Readback/Wirkung/Recovery jeweils separat, mit gezielten Q1/Q2-Belegen und Fehler-/Restartfällen. Nach ZEC-Neustart Warnstufenwechsel nur berichtet/beobachtet, keine bestätigte dauerhafte Recovery.

03.12.2026: Neben nicht wirksamen gesendeten Kommandos auch unterlassene notwendige Schutzhandlungen und ausbleibende Commandfreigabe in kombinierter Fehlerlage untersuchen; übergeordneter Auftrag `ZEC-BL-ARCH-SAFETY-PRIORITY-001`.

**Abendfortschreibung 06.12. – CMD-OBS:** Reale Eventbeispiele 3/66/49/67 nach Neustart (07 §1.3). `desired` (aktuelle Absicht), `issued` (tatsächlich publizierter vollständiger bzw. partieller Zustand), qualifizierter Readback und physische Wirkung getrennt korrelieren. Session/Device/Generation, Request-Start/-Ende und Publish-Identität, distinct observations, Folgepublish zensiert; kein Vergleich mit späterem desired als alleiniger Nichtwirkungsnachweis. F06-O4: −2364 W issued, −2373 W latest desired, 2364 W HTTP-Readback und −2362 W Ist; aktuelles Tracking und historische Wirkung separat; verspätete/mehrdeutige Wirkung nicht falsch zuordnen. F06-O5: feste Ladung: requested >0, Guard-Rückgabe 0 bzw. Batch noch nicht publiziert, nicht als gewöhnliche `POWER_LIMIT`-Begrenzung oder `applied`-Wirkung missverstehen (CP288 2369–2396, 2810–2850, 4835–4859). Status/Measurement/Graph und bestehende Diagnosepfade konsistent, Grund, Dauer, fehlende Schutzfähigkeit und erforderliche Nutzeraktion sichtbar; UI-Verträge 04 unverändert, kein neuer Karten-Designscope. Nutzerbericht der historischen Episode nicht unabhängig belegt.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L212,222,231,255,281-291,1660-1664; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L212,222,231,255,281,889,1660,2144.

**Verbindliche Fachoriginal-Zielbindung:** B / `ZEC_FAST_CAPTURE_A400_R100_PRODUKTIONSSPEZIFIKATION_V16_0_2.md` Zeilen 450–503; B / `ZEC_GRAPH_BATCARE_V18_2_0_FACHSPEZIFIKATION_20261108.md` Zeilen 80–93; B / `ZEC_GRAPH_BATCARE_V18_2_0_ACCEPTANCE_MATRIX_20261108.md` Zeilen 17, 19, 46. Vor betroffener Änderung den vollständigen einschlägigen Originalvertrag gemäß 00 lesen; ursprüngliche Scope-/Versions-/Test-/Feldstatus sind datiert. Aktueller Einzelstatus oben, fachliche Schutz- und Abnahmebedingungen im weiterhin gültigen Geltungsbereich; keine neue Sourcefreigabe.

#### Fachlicher Detailvertrag / ursprüngliche Entscheidungskette

Originaltitel: Command-/Readback-Feldevidenz. Exakter Originalabschnitt B:05:L1660-1664; nachfolgende ältere Status-/Scope-Angaben sind historisch, aktuelle Entscheidung ausschließlich im ersten Statusabsatz dieser ID. Fachliche Anforderungen, Abnahmen und Beweisgrenzen gelten im jeweiligen weiterhin gültigen Scope.

- **Historischer Status (Originalangabe):** OPEN / evidence.
- Command Effect, Readback, Resync und physikalische Wirkung weiter mit realen Episoden belegen. Zeitliche Reihenfolge allein ist kein Kausalitätsnachweis.

### ZEC-BL-CTRL-001 – ertrags-/SOC-bewusste Ladeverteilung weiterentwickeln

**Status:** `DEFERRED / EVIDENCE_GAP`. Ertrags-/SOC-bewusste lernende Allokation nur mit belegtem Zusatznutzen und zulässigem Endzielwert; 23T-A1 Evidenz begrenzt, High-SOC kein Axiom, separate S3/B2/C1.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L1564-1574; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L1358,1416,1564,1599.

**Verbindliche Fachoriginal-Zielbindung:** B / `ZEC_STRATEGIEARCHITEKTUR_ENTSCHEIDUNGSSTAND_20261018.md` Zeilen 1–37. Vor betroffener Änderung den vollständigen einschlägigen Originalvertrag gemäß 00 lesen; ursprüngliche Scope-/Versions-/Test-/Feldstatus sind datiert. Aktueller Einzelstatus oben, fachliche Schutz- und Abnahmebedingungen im weiterhin gültigen Geltungsbereich; keine neue Sourcefreigabe.

#### Fachlicher Detailvertrag / ursprüngliche Entscheidungskette

Originaltitel: ertrags-/SOC-bewusste Ladeverteilung weiterentwickeln. Exakter Originalabschnitt B:05:L1564-1574; nachfolgende ältere Status-/Scope-Angaben sind historisch, aktuelle Entscheidung ausschließlich im ersten Statusabsatz dieser ID. Fachliche Anforderungen, Abnahmen und Beweisgrenzen gelten im jeweiligen weiterhin gültigen Scope.

- **Aktueller Entscheid 18.10.2026:** `DEFERRED / EVIDENCE_GAP` als lernender Teil unter der erhaltenen Adaptive-Historie. 23-Tage-A1-Evidenz belegt begrenzte Wirksamkeit des bestehenden High-SOC-Share-Gates, jedoch keine bewiesene Überlegenheit einer alternativen Regelung; bei Wiedervorlage Architektur jenseits High-SOC und echte Reglerstellbarkeit kritisch prüfen. Kein Coding bis erneute Nutzen-/Scopeentscheidung.


- **Historischer Status (Originalangabe):** OPEN.
- **Roadmapbindung ab 20.09.2026:** Child-Scope von `ZEC-BL-CTRL-ADAPTIVE-001`; nicht mehr als separater späterer Block hinter `SIM-001` geplant.
- Die Grundinvariante „aktuell vermeidbare Einspeisung vor strategischer Ladeverteilung“ ist bereits produktiv implementiert und darf nicht neu erfunden werden.
- Erweiterungsraum: adaptive/lernende Ladeannahme-/Taper-Kennlinie, batteriespezifische Anpassung, erweiterte SOC-/Ertragsstrategie.
- Vor produktiver Reglerwirkung: Lernzustand/Persistenz/Reset, Confidence/Fallback, belastbare Offline-/Replay-/Pretrainer-/Shadow-/Differential-Evidenz, Konvergenz/Oszillation, Zustand/Rechnung/Wirkung/Recovery und Hardwarebelastung.

### ZEC-BL-CTRL-ADAPTIVE-001 – historischer gemeinsamer Adaptive-Umbrella; aktueller Scope nur Adaptive (DEFERRED)

**Status:** `DEFERRED / EVIDENCE_GAP`. Historischer Umbrella supersediert im Sequencing; Lernmodell/Persistenz/Reset/Confidence/Fallback/Hardwarewechsel und Replay/Shadow bleiben vor eigener Freigabe Pflicht.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L1409-1423; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L1138,1358,1371,1380,1409,1432,1560,1570,1581,1916,1963.

**Verbindliche Fachoriginal-Zielbindung:** B / `ZEC_STRATEGIEARCHITEKTUR_ENTSCHEIDUNGSSTAND_20261018.md` Zeilen 1–37, 66–85. Vor betroffener Änderung den vollständigen einschlägigen Originalvertrag gemäß 00 lesen; ursprüngliche Scope-/Versions-/Test-/Feldstatus sind datiert. Aktueller Einzelstatus oben, fachliche Schutz- und Abnahmebedingungen im weiterhin gültigen Geltungsbereich; keine neue Sourcefreigabe.

#### Fachlicher Detailvertrag / ursprüngliche Entscheidungskette

Originaltitel: historischer gemeinsamer Adaptive-Umbrella; aktueller Scope nur Adaptive (DEFERRED). Exakter Originalabschnitt B:05:L1409-1423; nachfolgende ältere Status-/Scope-Angaben sind historisch, aktuelle Entscheidung ausschließlich im ersten Statusabsatz dieser ID. Fachliche Anforderungen, Abnahmen und Beweisgrenzen gelten im jeweiligen weiterhin gültigen Scope.

- **Aktueller Entscheid 18.10.2026:** `DEFERRED / EVIDENCE_GAP`, `implementation_state=none`; S3 und C1 **nicht** mehr verpflichtende Children bzw. technische Vorbedingungen. Der Umbrella-Zuschnitt vom 20.09.2026 und seine Detailanforderungen bleiben im folgenden Abschnitt ausdrücklich als Provenienz erhalten, sind aber als Sequencing-Anweisung supersediert. Adaptive-Wiederaufnahme soll Aktionsraum auch abseits High-SOC und tatsächlichen Zusatznutzen prüfen; 23-Tage-Analyse und A1-Brief dauerhaft referenzieren. Kein produktives Shadow-/Lern-Coding im nächsten Block.

##### Historische Umbrella-Spezifikation / Entscheidung 20.09.2026 (Sequencing supersediert)

- **Historischer Status (Originalangabe):** SPEC_NEEDED / OPEN; Controller-Implementierung noch nicht begonnen. Nach Nutzerentscheidung vom 22.09.2026 ist Adaptive von Fast Capture entkoppelt und folgt als eigener Spezifikationsblock nach Bereitstellung des Fast-Capture-Releases.
- **Rolle:** Roadmap-/Umbrella-Eintrag für `ZEC-BL-CTRL-S3-001`, `ZEC-BL-CTRL-001` und `ZEC-BL-CTRL-CAP-001`. Die Child-IDs bleiben eigenständig erhalten und dürfen durch die Zusammenführung nicht verschwinden.
- **Entscheidung 20.09.2026:** S3 nicht separat vorab implementieren. Saisonale Faktoren und dynamische Tagesprofile sollen mit der adaptiven Lade-/SOC-/Ertragsstrategie sowie der weichen Kapazitätsgewichtung in einem konsistenten Regelmodell zusammengeführt werden, sofern die finale Lernmodell-Übergabe dies bestätigt.
- **Pflicht vor Sourceänderung:** Es existiert nach aktueller Quellenprüfung keine weitere verlorene/finale Adaptive-Spezifikation. Der nächste Adaptive-Arbeitsschritt ist daher bewusst **Spezifikation**, nicht Suche nach einem vorausgesetzten Artefakt. Neu zu erstellen sind mindestens: Mapping-Matrix vorhandene S3-Settings → aktive Nutzervorgabe / Modellinput / deterministischer Fallback / deprecated; Abdeckung von `CTRL-001` und `CTRL-CAP-001`; konkretes Optimierungsziel und Aktionsraum; Lernzustand/Persistenz/Versionierung/Reset; Inputvertrag; Confidence/Fallback; Hardwarewechsel-/Invalidierungsvertrag; Offline-/Replay-/Shadow-/Differential-Evidenz; Safety-/Hardwaregrenzen und reproduzierbare Entscheidungsprovenienz.
- **Simulation/Evidenz:** Der spätere produktive allgemeine Counterfactual-Simulator `ZEC-BL-SIM-001` bleibt ein eigener Roadmappunkt und ist nicht zwingende Vorbedingung für diesen Block. Vor produktiver Reglerwirkung sind dennoch belastbare simulationsnahe bzw. replay-/pretrainer-/shadowbasierte Nachweise auf realen Daten erforderlich.
- **Normative Grenzen:** Die bestehende Grundinvariante „aktuell vermeidbare Einspeisung vor strategischer Ladeverteilung“ bleibt erhalten. Adaptive/gelernte Logik darf harte Safety-, SOC-, Command-, Recovery-, Cross-Charge- und Hardwareschonungsregeln nicht überstimmen.
- **Versionsklasse:** erst mit finalem Runtime-Scope festlegen; ein echter neuer produktiver Lern-/Adaptionslayer ist nach `01_ZEC_PROJECT_RULES.md` als neues Entwicklungsthema zu bewerten, eine rein statische Parameternutzung gegebenenfalls anders.
- **Exit:** Child-IDs einzeln mit Implementierungs-/Evidenzstatus reconciliert; keine exponierte S3-Einstellung bleibt unbeabsichtigt wirkungslos; Lern-/Fallback-/Recovery-Verhalten und Hardware-/Konvergenzeigenschaften sind nachgewiesen.

### ZEC-BL-CTRL-CAP-001 – echte weiche Kapazitätsgewichtung

**Status:** `OPEN / SPEC_NEEDED`. Eigenständige weiche Kapazitätsgewichtung, off|soft default off als Ziel, aktuell diagnostisch; Lade-Headroom und validierte reale Stellbarkeit statt Nennkapazitätsquoten, kein B2-Floor oder Adaptive-Zwang.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L1554-1563; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L1138,1149,1162,1356,1416,1554,2039.

**Verbindliche Fachoriginal-Zielbindung:** B / `ZEC_STRATEGIEARCHITEKTUR_ENTSCHEIDUNGSSTAND_20261018.md` Zeilen 1–27, 54–59, 66–85. Vor betroffener Änderung den vollständigen einschlägigen Originalvertrag gemäß 00 lesen; ursprüngliche Scope-/Versions-/Test-/Feldstatus sind datiert. Aktueller Einzelstatus oben, fachliche Schutz- und Abnahmebedingungen im weiterhin gültigen Geltungsbereich; keine neue Sourcefreigabe.

#### Fachlicher Detailvertrag / ursprüngliche Entscheidungskette

Originaltitel: echte weiche Kapazitätsgewichtung. Exakter Originalabschnitt B:05:L1554-1563; nachfolgende ältere Status-/Scope-Angaben sind historisch, aktuelle Entscheidung ausschließlich im ersten Statusabsatz dieser ID. Fachliche Anforderungen, Abnahmen und Beweisgrenzen gelten im jeweiligen weiterhin gültigen Scope.

- **Aktueller Entscheid 18.10.2026:** `SPEC_NEEDED / OPEN`, eigenständig von Adaptive/High-SOC und B2; explizites `off|soft`, Default `off` als Zielvertrag (Ist derzeit `diagnostic` ohne Sollwertwirkung); keine Nenn-kWh-Quotenautomatik. Nur bei validiertem Lade-Headroom, unabhängiger Aufnahmefähigkeit, tatsächlicher Allokationsfreiheit und nachweisbarer Endzielwertwirkung. Physische Export-/Safety-/Hardwaregrenzen haben Vorrang; Datenausfall -> neutral. Historischer Child-/Pretrainer-Text darunter als Provenienz erhalten, Sequencing supersediert.


- **Historischer Status (Originalangabe):** SPEC_NEEDED.
- **Roadmapbindung ab 20.09.2026:** Child-Scope von `ZEC-BL-CTRL-ADAPTIVE-001`; die laufende Lernmodell-/Pretrainer-Arbeit ist primärer Spezifikationsinput.
- `HARVEST_CAPACITY_WEIGHTING_MODE` ist historisch bewusst diagnostisch geblieben; keine echte Reglerwirkung vortäuschen.
- Eine neue weiche Gewichtung ist eine Reglerstrategie. Vor produktiver Wirkung ist sie mit historischen Produktivdaten über belastbare Offline-/Replay-/Pretrainer-/Shadow- bzw. simulationsnahe Evidenz zu prüfen; der spätere allgemeine Produktiv-Simulator `ZEC-BL-SIM-001` ist dafür keine zwingende Vorbedingung. Danach Differential-/Konvergenz-/Hardwareschonungsbewertung und explizite Freigabe.

### ZEC-BL-CTRL-FASTCAP-001 – Fast Capture A400/R100

**Status:** `IMPLEMENTED / EVIDENCE_PENDING`. A400/R100 getrennt von Baseline, nur FULL_IDLE/NEAR_LIMIT; Shadow und begrenztes Active NEAR_LIMIT belegt, FULL_IDLE Naturbeleg offen; applicability-aware Analyzer und bounded Langzeitanalyse offen; kein Active-Neuauftrag aus Migration.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L1519-1532,1971-2034; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L897,1360,1365,1371,1378,1519,1916,1963,1971,1982,1993,2006.

**Verbindliche Fachoriginal-Zielbindung:** B / `ZEC_FAST_CAPTURE_A400_R100_PRODUKTIONSSPEZIFIKATION_V16_0_2.md` Zeilen 1–506. **Geltungsgrenze:** Die später freigegebene V16.2.5-Revalidierung vom 22.09.2026 ist weiterhin `MISSING_ORIGINAL`; der V16.0.2-Text ist nicht deren Ersatz. Die nachgewiesene spätere Implementierung und Feld-/Safety-Verträge haben bei Abweichungen Vorrang. `SMA_FULL_OR_IDLE` aus dem alten Harvestzweig ist kein eigener Fast-Capture-Idle-Nachweis; festgelegte A400/R100-Parameter nur read-only beschreiben, keine freie Parametrierung ohne eigene Replay-/Feldevidenz und Freigabe. Vor betroffener Änderung den vollständigen einschlägigen Originalvertrag gemäß 00 lesen; ursprüngliche Scope-/Versions-/Test-/Feldstatus sind datiert. Aktueller Einzelstatus oben, fachliche Schutz- und Abnahmebedingungen im weiterhin gültigen Geltungsbereich; keine neue Sourcefreigabe.

#### Fachlicher Detailvertrag / ursprüngliche Entscheidungskette

Originaltitel: Fast Capture A400/R100. Exakter Originalabschnitt B:05:L1519-1532; nachfolgende ältere Status-/Scope-Angaben sind historisch, aktuelle Entscheidung ausschließlich im ersten Statusabsatz dieser ID. Fachliche Anforderungen, Abnahmen und Beweisgrenzen gelten im jeweiligen weiterhin gültigen Scope.

- **Historischer Status (Originalangabe):** IN_PROGRESS / EVIDENCE_PENDING; `implementation_state=implemented`; `technical_state=TECHNICAL_BUILD_PASS`; `field_state=SHADOW_PASS_ACTIVE_NEAR_LIMIT_PASS_FULL_IDLE_PENDING`; Releasebasis `V17.0.2 / v17.0.2-20260923`.
- **Provenienz:** Pretrainer V0.5 -> V0.6.1, Freeze-Spezifikation vom 19.09.2026, V16.2.5-Revalidierung vom 22.09.2026 und reale V17.0.2-Feldevidenz vom 23.–25.09.2026. Aktive Blockautorität: `ZEC_FAST_CAPTURE_A400_R100_PRODUKTIONSSPEZIFIKATION_V16_2_5_REVALIDATED.md`.
- **Scope:** Fast-Capture-Overlay ausschließlich für `FULL_IDLE` und `NEAR_LIMIT`; `RESERVE_UNKNOWN` bleibt im normalen Baseline-Regelpfad. Produktionskandidat A400/R100. Strategische Baseline `B` und kurzfristiger Fast-Capture-Overlay `O` sind strikt getrennte Schichten.
- **Release-/Allgemeinfeldbasis:** V17.0.2 real installiert; allgemeiner V17-Feldlauf PASS / FULL_READY. `controller_logic.py` SHA256 `113cb9cc60475cb59294bf07ab750e63580b59112f178948b7e386fd0539b031`.
- **Shadow-Evidenz:** neuer V17.0.2-V4-Pfad real verwertbar. Ein natürlicher Shadow-Lauf mit zwei Episoden ist `PASS / SHADOW_ONLY`; ein zweiter Lauf ohne Episode korrekt `NOT_EVALUABLE`. Der definierte Shadow-Gate ist damit PASS.
- **Active-Evidenz:** begrenzter Active-Rollout wurde freigegeben. Ein erster unbeaufsichtigter Lauf war wegen fehlender natürlicher Episode für Fast Capture `NOT_EVALUABLE`; ein externer Watchdog beendete ihn aufgrund eines inzwischen als False Positive identifizierten `TRANSITIONAL:LIMIT_READBACK_CONVERGENCE` und stellte `shadow` korrekt wieder her. Spätere reale Active-Daten enthalten 23.794 Active-Mode-Zeilen, 501 Zeilen mit positivem Overlay, 20 erkannte Fast-Capture-Episoden und max. Overlay 1.642 W. Für frische `NEAR_LIMIT`-Episoden liegen reale Exportreduktion, Command-Tracking, Import-Guard/Recovery und Cross-Charge-Evidenz ohne bestätigten Command-Mismatch vor.
- **Noch offen:** eine belastbare Active-`FULL_IDLE`-Episode. Fehlende natürliche Episode bleibt `NOT_EVALUABLE`, niemals synthetischer PASS.
- **Evidence-Tooling-Fund 25.09.2026:** Analyzer-Hotfix2 meldet bei langen gemischten Active-Zeitfenstern `PRIMARY_RESERVE_MISMATCH` auch in Zyklen, in denen die Fast-Capture-Rechnung wegen Night/SOC/Cross-Charge/anderen Blockern nicht anwendbar ist; Calculation-Prüfungen müssen applicability-aware werden. Zusätzlich materialisiert der Analyzer große CSVs aktuell vollständig in RAM und ist deshalb auf dem produktiven Pi für lange Historien ungeeignet. Releaseintegrierte Langzeitanalyse muss streaming/bounded-memory arbeiten oder ausschließlich auf vorher begrenzten Extrakten laufen.
- **Feldevidenzvertrag:** Zustand, Rechnung, physikalische Wirkung und Recovery getrennt. Active muss reale Exportreduktion bzw. transparent nicht bewertbare Episoden, Import-Guard/Recovery, Command-Readback/Effect, Cross-Charge und Hardwareschonung episodespezifisch auswerten.
- **Sequenzgrenze:** Adaptive-Spezifikation darf parallel zur verbleibenden Fast-Capture-Feldevidenz fortgeführt werden. Adaptive-Sourcearbeit bleibt separat freigabepflichtig und darf Fast Capture nicht stillschweigend verändern.
- **Exit:** Active-`FULL_IDLE` ausreichend beobachtet oder transparent `NOT_EVALUABLE` bei klar dokumentiertem Beobachtungsfenster; Analyzer-Anwendbarkeit und ressourcensichere Langzeitanalyse korrigiert/regressionsgeprüft; Safety, Command-Effect und Hardware-Schonung separat belegt.

### ZEC-BL-CTRL-NIGHT-MINSOC-GRID-001 – Nachtfenster + Zendure-MIN_SOC darf Grid/AUTO nicht blindlegen

**Status:** `FIX_IMPLEMENTED / TECHNICAL_PASS / NATURAL_FIELD_PENDING`. Nacht+MIN_SOC darf Grid/AUTO-Exportpfad nicht blindlegen; Safety und Import/Export/Nachtende-Regressionsvertrag erhalten; alte Next-Release-Sperre technisch erledigt, natürliche Low-SOC-Exportepisode ausstehend.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L1280,1630-1639; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L881,1280,1315,1345,1353,1377,1630,2014,2028,2042.

**Verbindliche Fachoriginal-Zielbindung:** B / `ZEC_S3_PRODUKTIONSSPEZIFIKATION_V17_0_2_FINAL_20261019.md` Zeilen 39–43; B / `ZEC_STRATEGIEARCHITEKTUR_ENTSCHEIDUNGSSTAND_20261018.md` Zeilen 77–85. Vor betroffener Änderung den vollständigen einschlägigen Originalvertrag gemäß 00 lesen; ursprüngliche Scope-/Versions-/Test-/Feldstatus sind datiert. Aktueller Einzelstatus oben, fachliche Schutz- und Abnahmebedingungen im weiterhin gültigen Geltungsbereich; keine neue Sourcefreigabe.

#### Fachlicher Detailvertrag / ursprüngliche Entscheidungskette

Originaltitel: Nachtfenster + Zendure-MIN_SOC darf Grid/AUTO nicht blindlegen. Exakter Originalabschnitt B:05:L1630-1639; nachfolgende ältere Status-/Scope-Angaben sind historisch, aktuelle Entscheidung ausschließlich im ersten Statusabsatz dieser ID. Fachliche Anforderungen, Abnahmen und Beweisgrenzen gelten im jeweiligen weiterhin gültigen Scope.

- **Status 20.10.2026:** `FIX_IMPLEMENTED / TECHNICAL_PASS / NATURAL_NIGHT_MIN_SOC_EXPORT_FIELD_PENDING`; `implementation_state=implemented`, V17.1.0-Fix und deterministische Regressionsfälle PASS. Historische V17.0.2-Evidenz 25.09. bleibt, der damals geltende `RELEASE_BLOCKER_NEXT_RELEASE` ist technisch erfüllt.
- **Realer Fund:** Im aktiven Nachtfenster erreicht Zendure den globalen `MIN_SOC`. `pause_fixed_night_discharge_for_reserve_soc()` ruft `soc_limit_hold(... MIN_SOC ...)` auf und liefert `False`; `run_once()` kehrt dadurch vor `refresh_grid_power_for_display()`/`read_grid_power()` und vor der normalen AUTO-Regelung zurück. Der allgemeine Grid-State altert anschließend bis `stale`. Im beobachteten Fall fror der letzte Wert ab ca. 01:24 ein und wurde im ersten Zyklus nach dem konfigurierten Nachtende 05:30 wieder aktualisiert.
- **Control-Impact:** Der Defekt ist nicht nur UI-/Diagnosekosmetik. Entsteht bei `night_active && Zendure_SOC <= MIN_SOC` realer PV-Überschuss/Export, wird dieser im betroffenen Pfad nicht neu eingelesen und kann daher keine Zendure-Ladung auslösen. Das verletzt im betroffenen Zeitfenster die Invariante „aktuell vermeidbare Einspeisung vor strategischer Ladeverteilung“.
- **Abgrenzung:** `MIN_SOC` bleibt harte Entladegrenze und darf keine weitere Zendure-Entladung erlauben; Laden bei realem Export muss dagegen weiterhin möglich sein, sofern MAX_SOC, Command-, Cross-Charge- und sonstige Safety-Grenzen es erlauben. Der Primärspeicher-SOC ist kein Trigger dieses Fehlers. Fast Capture ist nicht ursächlich; im realen Incident war Fast-Capture-Wirkung 0 W.
- **Zielkorrektur:** Nacht-MIN_SOC darf die Entladung neutralisieren, aber nicht Grid-Telemetrie und exportseitige AUTO-Ladereaktion blindlegen. Der genaue Implementierungsweg ist im nächsten Release-Scope source-seitig zu bestimmen; eine reine Display-Refresh-Korrektur reicht **nicht**, wenn der AUTO-Ladepfad weiterhin vorzeitig verlassen wird.
- **Pflichttests:** mindestens (1) Nacht+MIN_SOC+Netzbezug => keine Entladung/korrekte Neutralisierung; (2) Nacht+MIN_SOC+PV-Export => frische Grid-Evidenz und zulässige Ladeentscheidung; (3) Wechsel Import↔Export bei MIN_SOC; (4) Nachtende 05:30/konfiguriertes Ende ohne Latch; (5) MAX_SOC-/Cross-Charge-/Command-Guard-No-Regression; (6) Status/Measurement/Reason bleiben aktuell und konsistent.
- **Exit:** Sourcefix + fokussierte Regression + vollständige Releasegates; reale Feldbeobachtung bei passender Low-SOC-/Nachtkonstellation oder ausdrücklich dokumentiertes `NOT_EVALUABLE`, falls die natürliche physische Exportepisode vor Release nicht entsteht. Technische Regression darf dadurch nicht entfallen.

### ZEC-BL-CTRL-REFACTOR-001 – Historische optionale Controllerzyklus-Refaktorierung

**Status:** `DEFERRED_IDEA / NO_APPROVED_CODE_SCOPE`. Historische optionale größere Controllerzyklus-Refaktorierung, keine neue Umbaupflicht, Safety unverändert.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L1227-1228; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L1227.

### ZEC-BL-CTRL-S3-001 – Saison-/Tagesprofile Completion & Effectiveness

**Status:** `IMPLEMENTED / TECHNICAL_PASS / FIELD_EFFECT_PENDING`. Zehn Settings, sichere Legacy-Opt-in-Migration, Zeit-/Kalender-/Confirm-Semantik; S3 unabhängig von Adaptive, HOLD NOT_APPLICABLE beobachtet, natürliche Harvestwirkung offen.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L1282,1424-1438; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L1138,1212,1282,1354,1397,1416,1424,2039.

**Verbindliche Fachoriginal-Zielbindung:** B / `ZEC_S3_PRODUKTIONSSPEZIFIKATION_V17_0_2_FINAL_20261019.md` Zeilen 1–43; B / `ZEC_STRATEGIEARCHITEKTUR_ENTSCHEIDUNGSSTAND_20261018.md` Zeilen 1–6, 15–27, 38–45, 66–85. Vor betroffener Änderung den vollständigen einschlägigen Originalvertrag gemäß 00 lesen; ursprüngliche Scope-/Versions-/Test-/Feldstatus sind datiert. Aktueller Einzelstatus oben, fachliche Schutz- und Abnahmebedingungen im weiterhin gültigen Geltungsbereich; keine neue Sourcefreigabe.

#### Fachlicher Detailvertrag / ursprüngliche Entscheidungskette

Originaltitel: Saison-/Tagesprofile Completion & Effectiveness. Exakter Originalabschnitt B:05:L1424-1438; nachfolgende ältere Status-/Scope-Angaben sind historisch, aktuelle Entscheidung ausschließlich im ersten Statusabsatz dieser ID. Fachliche Anforderungen, Abnahmen und Beweisgrenzen gelten im jeweiligen weiterhin gültigen Scope.

- **Status 20.10.2026:** `IMPLEMENTED / TECHNICAL_PASS / FIELD_EFFECT_PENDING`; finale Produktionsspezifikation 19.10. freigegeben, Runtime/Settings/Tests und Opt-in/Legacy-Migration in V17.1.0 real ausgeliefert. Reale HOLD-S3-Diagnose `season_requested=sma_priority`, `season_effective=legacy_parallel`, `NOT_APPLICABLE`; natürliche Harvest-Wirksamkeit noch nicht belegt. Die folgenden 18.10.-Aussagen sind **historische Ausgangsbefunde**.

- **Aktuelle Entscheidung 18.10.2026:** `OPEN / SPEC_DRAFT`, eigenständiger nächster Funktionsscope ohne Adaptive-Abhängigkeit; Zweck/Wirksamkeit, vollständige zehn S3-Settings, Legacy-Share-/Confirm-Migration, aktuelle `sma_priority`-New-Install-Default-Falle, `VAL-014` Jahreswechsel, Timergrenzen, Registry-ProductSurface, Testmatrix und transparente Nichtanwendbarkeit in `ZEC_S3_FACHLICHE_PRODUKTIONSSPEZIFIKATION_ENTWURF_20261018.md`. Der historische Child-/Sequencingtext darunter bleibt Provenienz, ist **nicht mehr aktuell**. Vor Reglercode: finale Spezifikation und explizite Scopefreigabe.


- **Historischer Status vor V17.1.0:** OPEN
- **Historische Roadmapbindung ab 20.09.2026:** Child-Scope von `ZEC-BL-CTRL-ADAPTIVE-001`; kein separater vorgelagerter S3-Release vorgesehen.
- **Historische Herkunft:** S3 `Saison- und Tagesprofile`; Settings-/RC19-Planung und spätere Completion-Audits.
- **Aktueller V16-Befund:** Registry und Validation enthalten Kalenderfenster, Tagesprofilzeiten und gestaffelte High-SOC-Entry-Confirm-Zeiten. Für repräsentative S3-Keys existiert außerhalb Registry/Validation/Tests kein Runtime-Consumer.
- **Risiko:** UI/Config kann eine Wirksamkeit suggerieren, die der reale Regler nicht vollständig besitzt.
- **Vor Umsetzung:** reale V16-Zielwert-/State-Machine-Analyse; historische harte Zeiten/Confirm-Werte gegen Zielsettings abgleichen; Zustand/Rechnung/Wirkung/Recovery; Konvergenz und Hardwareschonung.
- **Exit:** explizit nachweisen, welche S3-Settings runtimewirksam sind; Tests für Kalender über Jahreswechsel, Tagesgrenzen, Hold-/Confirm-Übergänge und No-Regression.

### ZEC-BL-CTRL-SOC-STALE-RECOVERY-001 – Night-SOC-Stale / SAFE_STATE-Dauer prüfen

**Status:** `FIX_IMPLEMENTED / NATURAL_RECOVERY_PENDING`. V18.0.1 neutraler SAFE→HOLD-Recoverypfad mit frischem Grid/SOC, neutralem Readback/0W; kein Entladen/unnötiger Publish, Naturwiederholung NOT_EVALUABLE.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L816,831,847,851,862,877-884; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L816,831,847,851,862,877.

### ZEC-BL-CTRL-USABLE-SOC-001 – Block B: strategische usable-SOC-Integration

**Status:** `OPEN / SPEC_NEEDED`. B2 diagnostischer Entlade-SOC bereits vorhanden, keine strategische Wirkung; ganzjährige Usecases, tatsächlicher Mehrnutzen, Hysterese/Arbitration/Fallback, nicht Lade-Headroom und kein globaler RAW-SOC-Ersatz.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L920,1543-1553; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L920,1138,1149,1162,1355,1543,2039.

**Verbindliche Fachoriginal-Zielbindung:** B / `ZEC_STRATEGIEARCHITEKTUR_ENTSCHEIDUNGSSTAND_20261018.md` Zeilen 1–27, 46–53, 66–85. Vor betroffener Änderung den vollständigen einschlägigen Originalvertrag gemäß 00 lesen; ursprüngliche Scope-/Versions-/Test-/Feldstatus sind datiert. Aktueller Einzelstatus oben, fachliche Schutz- und Abnahmebedingungen im weiterhin gültigen Geltungsbereich; keine neue Sourcefreigabe.

#### Fachlicher Detailvertrag / ursprüngliche Entscheidungskette

Originaltitel: Block B: strategische usable-SOC-Integration. Exakter Originalabschnitt B:05:L1543-1553; nachfolgende ältere Status-/Scope-Angaben sind historisch, aktuelle Entscheidung ausschließlich im ersten Statusabsatz dieser ID. Fachliche Anforderungen, Abnahmen und Beweisgrenzen gelten im jeweiligen weiterhin gültigen Scope.

- **Aktueller Entscheid 18.10.2026:** `SPEC_NEEDED / OPEN` als unabhängiger deterministischer B2-Scope; diagnostischer usable SOC bleibt real implementiert, strategische Runtime-Wirkung **nicht**. Ganzjährige Anwendungsfälle untersuchen, Winter ist nur ein möglicher Kontext. Kein globaler RAW-SOC-Ersatz, kein aus Discharge-Floor erfundener Charge-Headroom, keine implizite Zendure-Netzladung. Die ältere Vorgabe „mit Adaptive zusammenführen“ gilt nur als historische Provenienz und ist im Sequencing abgelöst. Zweck, Nutzen, Kontext, Policy/Arbitration, Fallback und reale Wirksamkeit vor Coding klären.


- **Historischer Status (Originalangabe):** DEFERRED / SPEC_NEEDED; `implementation_state=none`.
- **Provenienz:** Folgeblock der SMA-Capability-Entscheidung vom 19.09.2026.
- **Ziel:** den aus realem Roh-SOC und aktueller geräteseitiger Entladeuntergrenze abgeleiteten nutzbaren Primär-SOC gezielt in Winter-/Schwachertragsstrategie verwenden.
- **Abgrenzung:** kein globaler Ersatz des Roh-SOC. FULL/IDLE, High-SOC-/Taper-Erkennung, Lade-Headroom bis 100 %, Fast Capture sowie physische Safety-/Limitentscheidungen bleiben am realen Roh-SOC bzw. Leistungszustand.
- **Voraussetzung:** mit Adaptive-/Replay-Ergebnissen zusammenführen; Zustand, Rechnung, physikalische Wirkung, Konvergenz, Recovery und Hardwareschonung vor Reglerfreigabe separat belegen.

### ZEC-BL-DEP-001 – V16.0.2 fail-closed Cleanup verwaister Python-Caches, realer Updatepfad bestätigt

**Status:** `CLOSED`. V16.0.2 fail-closed Cleanup verwaister Python-Caches, realer Updatepfad bestätigt; Regression behalten.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L1846; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L1846.

### ZEC-BL-DEP-002 – persistente Installationsreports

**Status:** `CLOSED / REAL_FIELD_PASS`. Persistente Installationsreports V16.2.4, ursprüngliche Report-/Recovery-/Backup-Semantik erhalten.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L1679-1688; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L1679,1696,1716,1924,1936.

#### Fachlicher Detailvertrag / ursprüngliche Entscheidungskette

Originaltitel: persistente Installationsreports. Exakter Originalabschnitt B:05:L1679-1688; nachfolgende ältere Status-/Scope-Angaben sind historisch, aktuelle Entscheidung ausschließlich im ersten Statusabsatz dieser ID. Fachliche Anforderungen, Abnahmen und Beweisgrenzen gelten im jeweiligen weiterhin gültigen Scope.

- **Historischer Status (Originalangabe):** CLOSED / REAL_FIELD_PASS; `implementation_state=implemented`; Release `V16.2.4 / v16.2.4-20260921`.
- **Umsetzung V16.2.4:** Der Installer schreibt den maschinenlesbaren Installationsreport atomar und timestamped persistent unter `/home/pi/Downloads`; `/tmp/zec_v16_2_4_install_report.json` bleibt ausschließlich Kompatibilitätskopie.
- **Feldtool-Vertrag:** Ein explizites `--install-report` gewinnt immer. Ohne expliziten Pfad wird der neueste persistente releasespezifische Report bevorzugt; nur wenn keiner vorhanden ist, darf die definierte `/tmp`-Kompatibilitätskopie verwendet werden.
- **Integrität:** Reportformat, Release-/Buildidentität und Installationsmodus werden fail-closed validiert. Beim Update wird die im Report referenzierte reale Rollback-Datei weiterhin über Pfad, Größe und SHA256 verifiziert.
- **Abgrenzung:** keine Änderung an Rollback-, Supportcapture-, Installationszustands-, Regler-, Command-, Safety- oder Recoverysemantik.
- **Technischer Exit V16.2.4:** vollständige Regression `1123 Tests + 698 Subtests PASS` über 150 Testdateien; identischer Lauf mit `ResourceWarning=error`; Bash `13/13`, Browser-JS `3/3`, Compileall, Deployment-Harness `11/11`, Root-Artefakt-Transaktion, Datenblatt-, Build-Evidence-, Manifest-/Hygiene- und Fresh-extract-Gates PASS.
- **Realer Exit 22.09.2026:** Update V16.2.3 → V16.2.4 erfolgreich; persistenter Report `/home/pi/Downloads/zec_v16_2_4_install_report_20260921_232843.json` real gefunden und vom Feldtool ohne explizites `--install-report` bevorzugt; Report-SHA256 `778b0716fba2c79ff6f77f26e11b818fb08cee96b9e0630f7cbf8624280b5260`; reale Rollback-Datei SHA256 `8e541acdc71fffb4e97bb9ec0428eab575eba526eeacf4d1f32c28b0fbf77150`; `rollback_backup_integrity=RELEASE_BACKUP_EXACT`; Gesamtfeldlauf PASS. Damit CLOSED / REAL_FIELD_PASS.

### ZEC-BL-DEP-003 – V16.2.1 Manifest-/Deploymentvertrag und einmalige Fehlerbehandlung

**Status:** `HISTORICAL_FIX_CLOSED / NEXT_RELEASE_APPROVED_SCOPE_PENDING`. Historische Manifest-/Fehler-/Rollbackkorrekturen erhalten; CP288 stabil neutraler degraded update opt-in und read-only Postrollback; nächster Release automatische Speicherreserve pro Mount kumuliert, fail closed, keine unnötige interaktive Frage; kein aktueller Codeauftrag.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L21,31-39,1689-1700,2246,2255; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L21,31,1689,1912,2246,2255.

**ZEC-BL-DEP-003 — FOLGERELEASE / APPROVED_SCOPE / IMPLEMENTATION_PENDING:** Nutzer genehmigt die Korrektur des Installationsablaufs erst mit dem nächsten regulären Release. Der im Chat bereitgestellte Installations-Bash-Block enthielt eine nicht freigegebene interaktive Speicherreservebestätigung (`read -r -p`); sie war nicht Bestandteil des eigentlichen Installers. Bestand der realen Speicherplatzprüfungen im Installer zunächst verifizieren, keine redundante Architektur. Automatisierter mutationsfreier Preflight muss Speicherbedarf für Backup/Staging/Restore und begründete Reserve anhand der tatsächlich betroffenen Dateisysteme und Datenbestände konservativ bestimmen; gleiches Dateisystem nicht als mehrfach unabhängigen freien Speicher behandeln, gleichzeitig dort anfallende Bedarfe kumulieren. PASS ohne manuelle Frage, bei unzureichender oder nicht zuverlässig ermittelbarer Reserve fail-closed vor produktiver Mutation, mit konkreter Diagnose. Automatisierte normale Installations-/Feldaufrufe ohne unnötige Benutzerinteraktion; tatsächliche fachliche Entscheidungen, erforderliche Berechtigungen und sicherheitsrelevante explizite Opt-ins bleiben erhalten. Positive und negative Tests inkl. gleicher/verschiedener Mounts, unzureichender Reserve, Ermittlungsausfall und Nichtmutation. Umfang erst im nächsten Release umsetzen; CP288 bleibt unverändert. Historische DEP-003-Schließungen und Nachweise bleiben erhalten.

**Verbindlicher Folgeauftrag 02.12.2026 (Originalwortlaut B:05:L21):**

**ZEC-BL-DEP-003 — FOLGERELEASE / APPROVED_SCOPE / IMPLEMENTATION_PENDING:** Nutzer genehmigt die Korrektur des Installationsablaufs erst mit dem nächsten regulären Release. Der im Chat bereitgestellte Installations-Bash-Block enthielt eine nicht freigegebene interaktive Speicherreservebestätigung (`read -r -p`); sie war nicht Bestandteil des eigentlichen Installers. Bestand der realen Speicherplatzprüfungen im Installer zunächst verifizieren, keine redundante Architektur. Automatisierter mutationsfreier Preflight muss Speicherbedarf für Backup/Staging/Restore und begründete Reserve anhand der tatsächlich betroffenen Dateisysteme und Datenbestände konservativ bestimmen; gleiches Dateisystem nicht als mehrfach unabhängigen freien Speicher behandeln, gleichzeitig dort anfallende Bedarfe kumulieren. PASS ohne manuelle Frage, bei unzureichender oder nicht zuverlässig ermittelbarer Reserve fail-closed vor produktiver Mutation, mit konkreter Diagnose. Automatisierte normale Installations-/Feldaufrufe ohne unnötige Benutzerinteraktion; tatsächliche fachliche Entscheidungen, erforderliche Berechtigungen und sicherheitsrelevante explizite Opt-ins bleiben erhalten. Positive und negative Tests inkl. gleicher/verschiedener Mounts, unzureichender Reserve, Ermittlungsausfall und Nichtmutation. Umfang erst im nächsten Release umsetzen; CP288 bleibt unverändert. Historische DEP-003-Schließungen und Nachweise bleiben erhalten.

#### Fachlicher Detailvertrag / ursprüngliche Entscheidungskette

Originaltitel: V16.2.1 Manifest-/Deploymentvertrag und einmalige Fehlerbehandlung. Exakter Originalabschnitt B:05:L1689-1700; nachfolgende ältere Status-/Scope-Angaben sind historisch, aktuelle Entscheidung ausschließlich im ersten Statusabsatz dieser ID. Fachliche Anforderungen, Abnahmen und Beweisgrenzen gelten im jeweiligen weiterhin gültigen Scope.

- **Historischer Status (Originalangabe):** CLOSED / REAL_FIELD_PASS; `implementation_state=implemented`; technischer Fix ab V16.2.2, realer Exit mit `V16.2.3 / v16.2.3-20260921`.
- **Realer Fund 21.09.2026:** V16.2.1 bestand Package-/Fresh-Extract-Gates, enthielt aber fünf `.pytest_cache`-Dateien im Source-Manifest. Der Installer schließt `.pytest_cache/` beim Update/Fresh-Install bewusst aus und prüfte anschließend das unveränderte vollständige Manifest im Ziel; dadurch brach der reale Updatepfad V16.2.0 → V16.2.1 nach Backup und Copy mit fehlenden Manifestdateien ab.
- **Rollback-Evidenz:** automatischer Update-Rollback stellte V16.2.0 wieder her; `/health` meldete V16.2.0 alive=true, `/ready` true und keine failed_checks. V16.2.1 erhält daher keinen Real-Field-PASS.
- **Zweiter bestätigter Befund:** `set -E` vererbt den `ERR`-Trap in Subshells. Ein Fehler im Manifest-Subshell konnte Supportcapture/Rollback dort und anschließend nochmals im Hauptprozess auslösen; dies erklärt die zwei Diagnosepakete des realen Fehlversuchs.
- **V16.2.2-Scope:** volatile Cache-/Bytecode-/Runtime-DB-Artefakte fail-closed aus Release-Tree und aktuellem Manifest ausschließen; gemeinsamer Manifestverifier für Paket und Ziel; Paket-Preflight prüft Release-Hygiene vor jeder Mutation; reales rsync-Update und Fresh-Install werden gegen denselben Manifestvertrag regressionsgetestet; nur der Haupt-Shellprozess darf Supportcapture/Rollback finalisieren.
- **Abgrenzung:** keine UI-, Regler-, Command-, Safety- oder Recoverysemantikänderung; `controller_logic.py` muss byteidentisch bleiben. `ZEC-BL-DEP-002` wird in diesem Hotfix nicht stillschweigend mit umgesetzt.
- **Pre-Freeze-Evidenz:** vollständige Regression `1106 Tests + 698 Subtests PASS`, identischer Lauf mit `ResourceWarning=error`, Bash `13/13`, Browser-JS `3/3`, Compileall, Deployment-Harness `11/11`, Root-Rollback, Datenblatt und reale rsync/Manifest-Regression für Update/Fresh PASS. Das neue Hygiene-Gate erkannte ein während QA entstandenes Runtime-SQLite-Artefakt fail-closed; dieses wurde vor Manifest/Paketbau entfernt.
- **Technical Exit:** paketierter Fresh-Extract ohne volatile Artefakte, Manifest/Hygiene, vollständige Regression `1106 + 698`, identischer ResourceWarning-Lauf, statische Gates, Deployment-Harness und Root-Rollback PASS.
- **Realer Exit 21.09.2026:** V16.2.3-Preflight und Update V16.2.0 → V16.2.3 erfolgreich; konsolidierte Feldabnahme insgesamt PASS. Exaktes Rollback-Backup SHA256 `d860ad8d3af8cdd31d6e568357509f6320258c2ef5d79e699e1a33e11ed8d518`. Damit ist der Manifest-/rsync-/Single-Finalization-Vertrag real bestätigt.

### ZEC-BL-DEP-004 – kanonischer maschinenlesbarer Build-Evidence-/Preflight-Vertrag

**Status:** `CLOSED / REAL_FIELD_PASS`. Kanonischer maschinenlesbarer Build-Evidence-/Preflight-Vertrag, exakte Version/Manifest/Packagebindung, Negativtests bleiben Pflicht.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L1710-1718; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L1710,1913.

#### Fachlicher Detailvertrag / ursprüngliche Entscheidungskette

Originaltitel: kanonischer maschinenlesbarer Build-Evidence-/Preflight-Vertrag. Exakter Originalabschnitt B:05:L1710-1718; nachfolgende ältere Status-/Scope-Angaben sind historisch, aktuelle Entscheidung ausschließlich im ersten Statusabsatz dieser ID. Fachliche Anforderungen, Abnahmen und Beweisgrenzen gelten im jeweiligen weiterhin gültigen Scope.

- **Historischer Status (Originalangabe):** CLOSED / REAL_FIELD_PASS; `implementation_state=implemented`; Release `V16.2.3 / v16.2.3-20260921`.
- **Fund 21.09.2026:** realer V16.2.2-`--preflight-only`-Lauf auf V16.2.0 brach vor jeder Produktivmutation ab, weil der Installer nicht vorhandene Freitextmarker in den vorhandenen grünen QA-Dateien verlangte. Diagnosebundle belegte `installed_identity=V16.2.0` und `rollback_result=not_required_preflight`.
- **Root Cause:** Build-Erzeugung und Installer hatten keinen gemeinsamen maschinenlesbaren Evidence-Vertrag; human-readable QA-Texte wurden als implizite Parser-API missbraucht.
- **V16.2.3-Scope:** `ZEC_BUILD_EVIDENCE_V1`; gemeinsamer `deployment_contract.py verify-build-evidence`; Installerdelegation ohne Freitextparsing; fail-closed Release-/Count-/ResourceWarning-Prüfung; finales Paketgate muss den Evidence-Teil des echten Installer-Preflights aus dem Fresh Extract ausführen.
- **Abgrenzung:** keine UI-, Regler-, Command-, Safety- oder Recoveryänderung; `controller_logic.py` bleibt byteidentisch. `ZEC-BL-DEP-002` bleibt separat offen.
- **Realer Exit 21.09.2026:** mutationsfreier V16.2.3-Preflight PASS; anschließendes Update V16.2.0 → V16.2.3 erfolgreich; Installationsreport SHA256 `7f727963537ca81c78184bdd28933ce24f5654f78a3c86126e5f0e66a98097ff`; Feldartefakt SHA256 `cd82a345765186104b9b6fbb485e69d0f43740f83d8bf81f70d104c95db5eab7`; Feldlauf insgesamt PASS. Damit ist der maschinenlesbare Build-Evidence-/Preflight-Vertrag real bestätigt.

### ZEC-BL-DEP-INSTALLER-SUCCESS-MSG-001 – falscher Versionswortlaut bei erfolgreichem V18.0.1-Update

**Status:** `SOURCE_IMPLEMENTED / RELEASED_BASELINE_V18_1_0_PLUS`. Historisch falscher V18.0.0-Erfolgstext bei V18.0.1; dynamische echte Zielversion, keine Safety-/Installationsänderung; gezielte spätere reale Sichtbeobachtung nicht zusätzlich behauptet.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L743,818-824; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L743,818.

### ZEC-BL-DEP-PACKAGING-GATE-001 – Schlankes Installationspaket, getrennte Source-/QA-Artefakte und verpflichtendes automatisches Package-Gate

**Status:** `IMPLEMENTED_RELEASE_GATE / ONGOING`. Drei Archivklassen, schlanker Installer ohne private Tests/QA, kein Duplikat historischer Baum, exakte reproducible Package-/Manifest-/Dependency-/Security-Gates je Release; V18.2.0 40,6MB Fehlerprovenienz nicht Normalmaß.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L49,59,67,307-316; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L49,59,67,228,261,294,307.

### ZEC-BL-DEP-README-001 – Ein ZIP auf Pi reicht mit explizitem bekanntem Hash im Bash

**Status:** `IMPLEMENTED / ONGOING`. Ein ZIP auf Pi reicht mit explizitem bekanntem Hash im Bash; Sidecar optional für Nutzer, öffentliche SHA-Datei als Releaseasset bleibt; Fresh-/Update-/Rollback-/Versionsvertrag pflegen.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L1148,1161,1174,1211,1251; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L1148,1161,1174,1211,1251.

### ZEC-BL-DIAG-001 – aktuelle Fehler vs. historisches `last_error`

**Status:** `OPEN_OBSERVATION / IMPLEMENTED_HOLD_FIX`. Aktive Fehler/Reason vs historisches last_error, HOLD nicht unbelegt Zielbereich; V18.1.1 neutraler UI-Teilbeleg; neue Beobachtungen und aktuelle Limit-/Freshness-Wahrheit.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L604,1652-1659,2208; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L604,610,732,881,1315,1652,2208,2214.

#### Fachlicher Detailvertrag / ursprüngliche Entscheidungskette

Originaltitel: aktuelle Fehler vs. historisches `last_error`. Exakter Originalabschnitt B:05:L1652-1659; nachfolgende ältere Status-/Scope-Angaben sind historisch, aktuelle Entscheidung ausschließlich im ersten Statusabsatz dieser ID. Fachliche Anforderungen, Abnahmen und Beweisgrenzen gelten im jeweiligen weiterhin gültigen Scope.

**V18.1.1-Nachtrag / 07.11.2026:** `SPEC_APPROVED / SOURCE_IMPLEMENTED / FOCUSED_TEST_PASS / FULL_SOURCE_QA_PASS / RELEASE_PACKAGE_PENDING`: Reale V18.1.0-Screenshots mit `HOLD`, 0-W-Soll und +556..585 W aktuellem Netzbezug zeigten „Zielbereich erreicht“/„Netzleistung nahe 0 W“ trotz Gegenevidenz. Künftig priorisiert die Anzeige vorhandene aktive Stale-/SoC-/Care-/Nacht-/Command-/Cross-Charge-Limiter; ein Deadband-/Zielbereichstext verlangt gültige, frische Netzleistungsprobe, neutrale Istnetzleistung und neutralen Zielwert. Unbelegter HOLD-Fallback wird neutral. Modus/Commands unverändert. Ältere Evidenz bleibt unten vollständig stehen.

- **Historischer Status (Originalangabe):** OPEN / observation-hardening.
- Diagnosesemantik weiter schärfen, damit historische Fehler nicht als aktueller aktiver Incident erscheinen.
- **Realfund 25.09.2026:** Während `NIGHT_RESERVE_STOP`/`SOC_LIMIT_HOLD:MIN_SOC` und gleichzeitig stale Grid-Telemetrie zeigte die Statusoberfläche `HOLD – Grund: Netzleistung nahe 0 W`. Reason-Auflösung muss aktuelle operative Limiter-/Target-Final-Gründe gegenüber generischem/sticky HOLD-Kontext korrekt priorisieren und darf einen stale Netzleistungswert nicht als aktuellen fachlichen HOLD-Grund suggerieren.

### ZEC-BL-DIAG-BATCARE-7D-TOOL-001 – read-only Analyseexport: SQLite-Nullwerte und V4-Dateiauswahl

**Status:** `OPEN / REAL_PI_REUSE_REPORTED / SQLITE_CORE_EXPORT_DEFECT / V4_FALLBACK_REPORTED_PASS`. Am 03.12.2026 laut übermittelter Feldanalyse erneuter SQLite-Export ohne verwertbare Kernspalten, korrigierter V4-Fallback funktioniert (07; Roharchiv am 05.12. unabhängig rückgelesen). Bisheriger technischer Korrekturstand bleibt als historische Provenienz erhalten (`TOOL_CORRECTED / REAL_PI_REUSE_PENDING`); keine Schließung allein durch Fallback. Leere SQLite-Spalten nicht Nullenergie, PRAGMA/NonNull, gültiger V4-Fallback, Zeitselektions-/Truncation-/Coverage-/bounded Tests bleiben Pflicht; SQLite-Kernexport gezielt korrigieren und nachweisen, ressourcenschonenden Real-Pi-Nachweis erhalten, kein DB-Defekt behauptet.

**05.12.2026:** Aufnahme der Korrektur in nächsten Release-Scope vom Nutzer genehmigt. CP288-Exporter gegen tatsächliches Graph-Core-V3-Schema isoliert reproduziert: alte Spalten liefern leere Kernfelder; V3-Schema/Skalierung/Gültigkeit korrekt behandeln, NULL nicht 0, Versionsfeld `controller_expected` und leeres Datumsfeld in `daily_summary.csv` mitprüfen. Auditpaket in 07 §1.2 referenziert; keine Sourcekorrektur/Real-Pi-Abnahme erfolgt.

**Ergänzende Export-Evidenz 06.12.:** HTTP `/measurements/export.csv` für Zeitfenster 10:25–18:30 MEZ nach 180 s ohne Byte Timeout (Nutzerkonsole); gezielter direkter V4-Dateiexport erfolgreich (07 §1.3). Kandidat historische lineare Dateisuche vor erstem passenden Datensatz, konkrete Timeout-Ursache offen. Manifestbasierte Vorselektion/aktive Datei/Fallback, Zeitzone, Lücken, I/O-/Zeitschranken und first-byte-Latenz in der laufenden Diagnose-/Exporter-Spezifikation prüfen; separater Mechanismus vom SQLite-V3-Schemafehler, keine zusätzliche Sourcefreigabe.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L816,831,853,866,893-904; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L816,831,853,866,893.

### ZEC-BL-DIAG-FIELD-001 – Feldabnahme-Tool an Release- und Readinessvertrag synchronisieren

**Status:** `CLOSED / REAL_FIELD_PASS`. V16.2.0 Feldtool/Installer-Readinessvertrag synchron, keine Runtimeabschwächung; V18.2 Altprüfer neuer separater Fehler.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L1783-1790; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L378,1541,1783,1847.

#### Fachlicher Detailvertrag / ursprüngliche Entscheidungskette

Originaltitel: Feldabnahme-Tool an Release- und Readinessvertrag synchronisieren. Exakter Originalabschnitt B:05:L1783-1790; nachfolgende ältere Status-/Scope-Angaben sind historisch, aktuelle Entscheidung ausschließlich im ersten Statusabsatz dieser ID. Fachliche Anforderungen, Abnahmen und Beweisgrenzen gelten im jeweiligen weiterhin gültigen Scope.

- **Historischer Status (Originalangabe):** CLOSED / REAL_FIELD_PASS; `implementation_state=implemented`; Release `V16.2.0 / v16.2.0-20260920`; **kein eigener Hotfix-Release**.
- **Fund V16.1.0 Realfeldabnahme 20.09.2026:** `tools/v16_field_acceptance.py` prüfte bei `SUPPORTED_UPDATE` noch hart auf V16.0.1 / `v16.0.1-20260915`, obwohl der V16.1.0-Installer korrekt ausschließlich V16.0.2 / `v16.0.2-20260917` als Updatequelle akzeptierte. Dadurch entstand ein falsches `install_report=FAIL` trotz realem Report `status=ok` für V16.0.2 → V16.1.0 und exakt verifiziertem Rollback-Backup.
- **Zweiter historischer Vertragsunterschied:** das Feldtool verlangte im Normalpfad strikt `ready=true`, während der Installer bereits eine gemeinsame releasespezifische READY/TRANSITIONAL/REJECT-Klassifikation besaß.
- **Umsetzung V16.2.0:** erwartete Updatequelle wird aus dem Installer-/Releasevertrag abgeleitet; Feldtool und Installer verwenden dieselbe sichere Readiness-Akzeptanzklassifikation, ohne Runtime-`/ready` abzuschwächen.
- **Realer Exit 20.09.2026:** reales Update V16.1.0 → V16.2.0 mit `FULL_READY`; Feldtool meldete `controller_ready: FULL_READY`, `controller_readiness_acceptance: READY:FULL_READY`, `install_report: PASS` und `rollback_backup_integrity: RELEASE_BACKUP_EXACT`; Gesamtfeldabnahme PASS.

### ZEC-BL-DIAG-GRID-STALE-001 – persistente Netzleistungs-Stale-Betriebsereignisse (NEU 19.10.2026)

**Status:** `IMPLEMENTED / NATURAL_TRIGGER_NOT_EVALUABLE`. Stale und Processing-Stale getrennt, open/resolve/Hysterese/never received; natürliche Trigger/Resolve ausstehend, Sensor nicht künstlich trennen.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L1284,1312; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L1284,1312.

**Verbindliche Fachoriginal-Zielbindung:** B / `ZEC_S3_PRODUKTIONSSPEZIFIKATION_V17_0_2_FINAL_20261019.md` Zeilen 39–43. Vor betroffener Änderung den vollständigen einschlägigen Originalvertrag gemäß 00 lesen; ursprüngliche Scope-/Versions-/Test-/Feldstatus sind datiert. Aktueller Einzelstatus oben, fachliche Schutz- und Abnahmebedingungen im weiterhin gültigen Geltungsbereich; keine neue Sourcefreigabe.

### ZEC-BL-DIAG-OWNER-001 – Produktive Instance-Owner-Evidenz im Statussnapshot

**Status:** `CLOSED / REAL_FIELD_PASS`. Produktive Instance-Owner-Evidenz, reale Version/Build/Prozessbindung und Single-Owner-Regression.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L1754-1763; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L1754,1933,1949.

#### Fachlicher Detailvertrag / ursprüngliche Entscheidungskette

Originaltitel: Produktive Instance-Owner-Evidenz im Statussnapshot. Exakter Originalabschnitt B:05:L1754-1763; nachfolgende ältere Status-/Scope-Angaben sind historisch, aktuelle Entscheidung ausschließlich im ersten Statusabsatz dieser ID. Fachliche Anforderungen, Abnahmen und Beweisgrenzen gelten im jeweiligen weiterhin gültigen Scope.

- **Historischer Status (Originalangabe):** CLOSED / REAL_FIELD_PASS; `implementation_state=implemented`; `technical_state=TECHNICAL_BUILD_PASS`; Release `V16.2.5 / v16.2.5-20260922`.
- **Implementierungsstand 22.09.2026:** die fünf Instance-Owner-Felder sind im allgemeinen `ControllerState.snapshot()` ergänzt; Lock-/Owner-Semantik unverändert. Fokussierte Regression sowie vollständige Build-/Fresh-extract-Gates PASS.
- **Realer Exit 22.09.2026:** produktiver Snapshot bestätigt `INSTANCE_OWNER_ACTIVE=True`, `INSTANCE_OWNER_PID=39159`, `INSTANCE_OWNER_BUILD_ID=v16.2.5-20260922`. Damit ist der V16.2.4-Falschzustand `Owner nicht bestätigt` im realen V16.2.5-Pfad behoben, ohne Änderung der Instance-Lock-/Single-Owner-Semantik.
- **Realer Fund 22.09.2026:** Die produktive V16.2.4-Instanz läuft gesund und `ready=true`, aber `Controller & Schnittstellen` zeigt `Owner nicht bestätigt`, `Prozess —`, `Build —`. Der Feldsnapshot bestätigt `instance_owner_active=False`, `instance_owner_pid=None`, leere Build-ID.
- **Sourceverifikation:** `ZendureController.py` setzt Owner-Status/PID/Build-ID beim erfolgreichen Instance-Lock; `readiness_snapshot()` exportiert sie. Der allgemeine `ControllerState.snapshot()`-Pfad für `/status-view-data` übernimmt diese Felder jedoch nicht vollständig, wodurch ein falscher Diagnosezustand entsteht.
- **Zielvertrag V16.2.5:** Instance-Owner-Evidenz muss in allen relevanten Status-/Readiness-Snapshots konsistent sein; die UI darf eine real bestätigte produktive Instanz nicht als unbestätigt darstellen. Keine Lock-/Single-Owner-Semantikänderung, nur Snapshot-/Diagnosekonsistenz.
- **Exit:** Regression über `/health`, `/ready`, `/status` und `/status-view-data` bzw. deren reale Datenpfade; produktive Ownerdaten konsistent, fehlende Ownerdaten weiterhin ehrlich als unbestätigt dargestellt.

### ZEC-BL-DIAG-V18_2_FIELD-READINESS-001 – Feldtool verwendet veralteten RC1-Readiness-Vertrag

**Status:** `V18_3_CURRENT_CONTRACT_IMPLEMENTED / HISTORICAL_FAIL_PRESERVED`. V18.2 RC1-alt Feldprüfer FAIL_TOOL_CONTRACT bleibt; aktueller versions-/pakethashgebundener Feldprüfer, CP288 31/3/0; kein rückwirkendes V18.2 Field-PASS, physische Wirkung separat.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L227,374-382; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L227,374.

### ZEC-BL-DOC-ARCH-001 – versionsgebundene Architektur-/Historien-Dokumentation in `docs/` (NEU 19.10.2026)

**Status:** `IMPLEMENTED / ONGOING_RELEASE_MAINTENANCE`. As-built, Spezifikationen, ADR, Historie, Datenblatt, echter editierbarer und gerenderter UML-Atlas; source-/visuelle Review und Fresh-extract, CP288 26; keine künstliche Historienrekonstruktion.

**Gesonderte optionale Pflegeidee, kein Releaseauftrag:** Das Analyse-Regelwerk V1.1 §19 (Original `ZEC_ANALYSE_REGELWERK_V1.1.md`, Zeilen 568–590 in B) erlaubt bei wachsendem Umfang eine spätere Trennung in `ZEC_ANALYSE_REGELWERK.md` und `ZEC_ANALYSE_FINDINGS_REGISTER.md`. Bis zu einer ausdrücklich genehmigten Änderung bleibt die gemeinsame unveränderte Datei maßgeblich. Keine neue Aufteilung oder Produktpflicht durch diese Migration.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L1232-1237,1609-1617; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L473,499,1147,1160,1173,1232,1252,1285,1318,1359,1609,2051.

**Verbindliche Fachoriginal-Zielbindung:** B / `ZEC_S3_PRODUKTIONSSPEZIFIKATION_V17_0_2_FINAL_20261019.md` Zeilen 39–43; B / `ZEC_GRAPH_BATCARE_V18_2_0_FACHSPEZIFIKATION_20261108.md` Zeilen 157–170; B / `ZEC_V18_2_0_SPEC_APPROVAL_20261108.md` Zeilen 31–36; B / `ZEC_GRAPH_BATCARE_V18_2_0_ACCEPTANCE_MATRIX_20261108.md` Zeilen 45. Vor betroffener Änderung den vollständigen einschlägigen Originalvertrag gemäß 00 lesen; ursprüngliche Scope-/Versions-/Test-/Feldstatus sind datiert. Aktueller Einzelstatus oben, fachliche Schutz- und Abnahmebedingungen im weiterhin gültigen Geltungsbereich; keine neue Sourcefreigabe.

#### Fachlicher Detailvertrag / ursprüngliche Entscheidungskette

Originaltitel: versionsgebundene Architektur-/Historien-Dokumentation in `docs/` (NEU 19.10.2026). Exakter Originalabschnitt B:05:L1609-1617; nachfolgende ältere Status-/Scope-Angaben sind historisch, aktuelle Entscheidung ausschließlich im ersten Statusabsatz dieser ID. Fachliche Anforderungen, Abnahmen und Beweisgrenzen gelten im jeweiligen weiterhin gültigen Scope.

- **Status 20.10.2026:** `CLOSED / V17_1_0_DOC_GATE_PASS` für erstmalige technische Umsetzung; dauerhafte Releasepflicht weiterhin aktiv. Ursprünglich `OPEN / DOC_POLICY_DEFINED` zum Beschluss 19.10. (damals noch nicht im V17.0.2-Release).
- **Zweck:** Der Releasestand muss neben ausführbarem Code die fachliche Absicht, die tatsächlich implementierten Daten-/Regler-/Safety-/Commandpfade, Designentscheidungen und deren Historie ohne Abhängigkeit von einem Chat nachvollziehbar dokumentieren.
- **Releasepflicht ab nächstem Entwicklungs-/Produktrelease:** `docs/INDEX.md`, strukturierte `docs/architecture/`, `docs/specifications/`, `docs/decisions/`, `docs/history/` als schlanke, versions-/statusgetrennte Struktur; bei relevanten Sourceänderungen betroffene As-built-/Spec-/ADR-Dokumente gemeinsam aktualisieren. Source-/Manifest-/Hash-/Fresh-extract-Prüfung und `DOC_ARCH_HISTORY_GATE` gemäß `01` § 6b und `06` § 13 einführen. Bereits veröffentlichte V17.0.2-Dateien bleiben byteidentisch.
- **Historie ausdrücklich erwünscht und pragmatisch:** Existierende historische Original-Spezifikationen/Entscheidungen bevorzugt im Original erhalten und indizieren, zuerst `ZEC_FAST_CAPTURE_A400_R100_PRODUKTIONSSPEZIFIKATION_V16_0_2.md`. Die im Ledger belegte V16.2.5-Revalidierungsfassung fehlt als zugängliches Original (`MISSING_ORIGINAL`), darf nicht fingiert werden. Aus realem V17.0.2-Code abgeleitete aktuelle Architektur erhält eigenen `AS_BUILT`-Status. Ältere Entscheidungen mit belegter Provenienz gern ergänzen, ohne ein vollständiges retrospektives Großprojekt zu erzwingen.
- **Gates/No-Drop:** historisch nicht auffindbares Original allein kein Releaseblocker; fehlende/inkorrekte *aktuelle* As-built-Dokumentation einer relevanten Änderung oder falsche Releasebehauptung schon. Keine neue Roadmapautorität in `docs`, `docs/ZEC_Master_Backlog.md` bleibt Snapshot. Historische Quellen nicht vor bestandenem `BACKLOG_NO_DROP_GATE` entfernen.
- **Abgrenzung:** keine aktuell genehmigte Controller-/Installer-Sourceänderung, keine eigenständige Versionsvergabe durch die Quellenpflege; Umsetzung im nächsten ohnehin anstehenden Entwicklungs-/Releaseblock statt Verzögerung von S3/B2/C1/Battery Care.

### ZEC-BL-GRAPH-BATCARE-BALANCE-001 – Eigenständige Tages-/Wochen-/Saisonbilanz und Wirkungsnachweis (Stufe B)

**Status:** `DEFERRED_STAGE_B / NO_SOURCE_AUTHORIZATION`. Wochen-/Saison-/Energie-/Wirkungsbilanz erst eigene Fach-/Sourcefreigabe, Evidenz/Attribution/Coverage, keine synthetische Care-Energie; Stufe A Episoden erhalten.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L590-597,2194-2201; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L586,590,620,2194.

**Verbindliche Fachoriginal-Zielbindung:** B / `ZEC_GRAPH_BATCARE_V18_2_0_FACHSPEZIFIKATION_20261108.md` Zeilen 1–19, 80–93, 129–141, 183–187; B / `ZEC_V18_2_0_SPEC_APPROVAL_20261108.md` Zeilen 1–39; B / `ZEC_GRAPH_BATCARE_V18_2_0_ACCEPTANCE_MATRIX_20261108.md` Zeilen 21. Vor betroffener Änderung den vollständigen einschlägigen Originalvertrag gemäß 00 lesen; ursprüngliche Scope-/Versions-/Test-/Feldstatus sind datiert. Aktueller Einzelstatus oben, fachliche Schutz- und Abnahmebedingungen im weiterhin gültigen Geltungsbereich; keine neue Sourcefreigabe.

### ZEC-BL-GRAPH-BATCARE-CATALOG-001 – Freies Lagebild – Producer-/Consumer-Audit historisierter numerischer Reihen

**Status:** `IMPLEMENTED_STAGE_A / REGRESSION_PROTECTED`. Freies Lagebild: nur echte historisierte numerische Reihen, kategorielles Ereignis/Inspector, 18 Serienlimit, keine Veränderung alter Views.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L661,2158-2163; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L661,2158.

**Verbindliche Fachoriginal-Zielbindung:** B / `ZEC_GRAPH_BATCARE_V18_2_0_FACHSPEZIFIKATION_20261108.md` Zeilen 1–46, 94–100, 183–187; B / `ZEC_V18_2_0_SPEC_APPROVAL_20261108.md` Zeilen 1–39; B / `ZEC_GRAPH_BATCARE_V18_2_0_SOURCE_IMPACT_MAP_20261108.md` Zeilen 1–31; B / `ZEC_GRAPH_BATCARE_V18_2_0_ACCEPTANCE_MATRIX_20261108.md` Zeilen 29. Vor betroffener Änderung den vollständigen einschlägigen Originalvertrag gemäß 00 lesen; ursprüngliche Scope-/Versions-/Test-/Feldstatus sind datiert. Aktueller Einzelstatus oben, fachliche Schutz- und Abnahmebedingungen im weiterhin gültigen Geltungsbereich; keine neue Sourcefreigabe.

### ZEC-BL-GRAPH-BATCARE-CONFIG-001 – Historische Care-Konfiguration im Inspector und unbekannte Historie

**Status:** `IMPLEMENTED_STAGE_A / REGRESSION_PROTECTED`. Historischer Care-Cap/R/N/E/Season/Enable, NULL unknown, keine heutigen Defaults rückdatieren, Backfill/Timeline/Inspector.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L661,681,695,2152-2157; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L661,676,681,695,2152.

**Verbindliche Fachoriginal-Zielbindung:** B / `ZEC_GRAPH_BATCARE_V18_2_0_FACHSPEZIFIKATION_20261108.md` Zeilen 1–36, 47–63, 94–100, 171–187; B / `ZEC_V18_2_0_SPEC_APPROVAL_20261108.md` Zeilen 1–39; B / `ZEC_GRAPH_BATCARE_V18_2_0_SOURCE_IMPACT_MAP_20261108.md` Zeilen 1–31; B / `ZEC_GRAPH_BATCARE_V18_2_0_ACCEPTANCE_MATRIX_20261108.md` Zeilen 9, 11, 26–28. Vor betroffener Änderung den vollständigen einschlägigen Originalvertrag gemäß 00 lesen; ursprüngliche Scope-/Versions-/Test-/Feldstatus sind datiert. Aktueller Einzelstatus oben, fachliche Schutz- und Abnahmebedingungen im weiterhin gültigen Geltungsbereich; keine neue Sourcefreigabe.

### ZEC-BL-GRAPH-BATCARE-EPISODES-001 – Care-Episoden/Teilphasen auf echten Stage-/Command-/Readback-/Istbelegen, Run-/Devicegrenzen, Gaps/Abbruch

**Status:** `IMPLEMENTED_STAGE_A / PHYSICAL_FIELD_PENDING`. Care-Episoden/Teilphasen auf echten Stage-/Command-/Readback-/Istbelegen, Run-/Devicegrenzen, Gaps/Abbruch; keine Kausalwirkung ohne unabhängigen Nachweis, Ressourcenfeld getrennt.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L537-577,624-658,2146-2151; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L473,517,537,557,580,584,624,630,634,640,647,654,676,681,688,2146.

**Verbindliche Fachoriginal-Zielbindung:** B / `ZEC_GRAPH_BATCARE_V18_2_0_FACHSPEZIFIKATION_20261108.md` Zeilen 1–93, 171–187; B / `ZEC_V18_2_0_SPEC_APPROVAL_20261108.md` Zeilen 1–39; B / `ZEC_GRAPH_BATCARE_V18_2_0_SOURCE_IMPACT_MAP_20261108.md` Zeilen 1–31; B / `ZEC_GRAPH_BATCARE_V18_2_0_ACCEPTANCE_MATRIX_20261108.md` Zeilen 1–8, 10, 12–19, 21–25, 30, 41, 43–44, 46–48. Vor betroffener Änderung den vollständigen einschlägigen Originalvertrag gemäß 00 lesen; ursprüngliche Scope-/Versions-/Test-/Feldstatus sind datiert. Aktueller Einzelstatus oben, fachliche Schutz- und Abnahmebedingungen im weiterhin gültigen Geltungsbereich; keine neue Sourcefreigabe.

### ZEC-BL-GRAPH-COMMAND-SEQUENCE-001 – Vorheriges-/Nächstes-PUBLISHED-Navigation mit getrennter Readback-/Wirkungsevidenz

**Status:** `IMPLEMENTED_STAGE_A / REGRESSION_PROTECTED`. PUBLISHED Navigation sortiert ts_ms,event_id, Run/Entity/Zeitraum/Retention/Stale-Response, kein Eingriff in Commandpfad.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L624,640,661,2182-2187; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L624,640,661,2182.

**Verbindliche Fachoriginal-Zielbindung:** B / `ZEC_GRAPH_BATCARE_V18_2_0_FACHSPEZIFIKATION_20261108.md` Zeilen 1–10, 20–36, 80–93, 121–128, 171–187; B / `ZEC_V18_2_0_SPEC_APPROVAL_20261108.md` Zeilen 1–39; B / `ZEC_GRAPH_BATCARE_V18_2_0_SOURCE_IMPACT_MAP_20261108.md` Zeilen 1–31; B / `ZEC_GRAPH_BATCARE_V18_2_0_ACCEPTANCE_MATRIX_20261108.md` Zeilen 18–20, 31–35. Vor betroffener Änderung den vollständigen einschlägigen Originalvertrag gemäß 00 lesen; ursprüngliche Scope-/Versions-/Test-/Feldstatus sind datiert. Aktueller Einzelstatus oben, fachliche Schutz- und Abnahmebedingungen im weiterhin gültigen Geltungsbereich; keine neue Sourcefreigabe.

### ZEC-BL-GRAPH-GAP-001 – echte Datenlücken unterbrechen numerische Graphlinien

**Status:** `IMPLEMENTED / REGRESSION_PROTECTED`. Echte Gaps, kein Nearest-Sample/Marker/Nullzeit innerhalb, keine künstliche Interpolation, Cursor/Inspector/Follow/Comparison; historische UI-Follow-ups in V17 umgesetzt, keine neue Reglerwirkung.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L1146,1764-1773; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L1146,1159,1172,1369,1379,1764,1934,1951,1973,2144.

**Verbindliche Fachoriginal-Zielbindung:** B / `ZEC_GRAPH_BATCARE_V18_2_0_SOURCE_IMPACT_MAP_20261108.md` Zeilen 1–31; B / `ZEC_GRAPH_BATCARE_V18_2_0_ACCEPTANCE_MATRIX_20261108.md` Zeilen 25. Vor betroffener Änderung den vollständigen einschlägigen Originalvertrag gemäß 00 lesen; ursprüngliche Scope-/Versions-/Test-/Feldstatus sind datiert. Aktueller Einzelstatus oben, fachliche Schutz- und Abnahmebedingungen im weiterhin gültigen Geltungsbereich; keine neue Sourcefreigabe.

#### Fachlicher Detailvertrag / ursprüngliche Entscheidungskette

Originaltitel: echte Datenlücken unterbrechen numerische Graphlinien. Exakter Originalabschnitt B:05:L1764-1773; nachfolgende ältere Status-/Scope-Angaben sind historisch, aktuelle Entscheidung ausschließlich im ersten Statusabsatz dieser ID. Fachliche Anforderungen, Abnahmen und Beweisgrenzen gelten im jeweiligen weiterhin gültigen Scope.

- **Historischer Status (Originalangabe):** OPEN / REAL_FIELD_PASS_WITH_UI_FOLLOWUP; `implementation_state=partial`; `technical_state=TECHNICAL_BUILD_PASS`; Releasebasis `V16.2.5 / v16.2.5-20260922`.
- **V16.2.5 real bestätigt:** bestätigte Nicht-AVAILABLE-Evidence erzeugt renderseitige `null`-Breaks; über bekannter Controller-Downtime ist die numerische Linie tatsächlich sichtbar unterbrochen. Es entstehen keine synthetischen Messwerte. Damit ist der primäre Graph-Gap-Fix real PASS.
- **Verbleibender Interaktionsfehler:** Beim Hover/Klick innerhalb einer bestätigten Lücke zeigt das synchronisierte Cursor-/Tooltip-Overlay weiterhin Werte des nächsten realen Messpunkts außerhalb der Lücke; der Inspector liefert zwar keine Messwerte, rendert bei `actual_ms=null` aber `01.01.1970, 01:00:00` statt eines ehrlichen Gap-/Empty-States.
- **Sourceverifikation:** `syncPlugin` und `updateCursorCards()` verwenden `nearestDatasetPoint()`/`nearestIndex()` ohne Evidence-Gap-Gate; die `y:null`-Breaks verhindern die Linie, nicht das Nearest-Sample-Overlay. `renderInspector()` wandelt `null` über `Number(null)` in `0` und erzeugt damit den Epoch-Zeitwert.
- **Follow-up-Zielvertrag:** Innerhalb bestätigter `GAP`/`NOT_INSTRUMENTED`/`PURGED_BY_RETENTION`-Intervalle dürfen Cursor, Tooltip, Marker und Inspector keinen realen Nachbarpunkt an den Cursorzeitpunkt projizieren. Stattdessen Gap-/Empty-State ohne synthetische Werte; außerhalb bestätigter Lücken bleibt die bisherige Nearest-Interaktion unverändert. Normale Sampling-Jittertoleranz darf nicht unnötig in Gap-Semantik umklassifiziert werden.
- **Sequencing-/Releaseentscheidung:** Der Restfehler ist ein isolierter UI-/Interaktionsdefekt und kein Daten-, Regler-, Command-, Safety- oder Recoveryfehler. Wegen der real bereits korrekten Linienunterbrechung wird kein eigener V16.2.6-Hotfix-Zyklus erzwungen. Der Fix ist verbindlicher, eigenständig regressionsgeprüfter Frontend-Subscope des nächsten ohnehin anstehenden Releases und blockiert die Fast-Capture-vs.-Adaptive-Entscheidung nicht.
- **Exit:** Query-/Frontend-Regression mit Vorher-/Nachherpunkten und echtem Gap; Linie, Hover/Cursor, Tooltip, Inspector und Coverage/Evidence semantisch konsistent; im nicht verfügbaren Intervall keine Nearest-Sample-Werte oder Marker am Cursor; kein Epoch-Nullzeit-Fallback; außerhalb des Gaps unveränderte Interaktion.

### ZEC-BL-GRAPH-SELECTION-OVERLAY-001 – Drag-Markierung frei von Hoverkarten, pointercancel/Escape/Recovery, Bestandsviews unverändert

**Status:** `IMPLEMENTED_STAGE_A / REGRESSION_PROTECTED`. Drag-Markierung frei von Hoverkarten, pointercancel/Escape/Recovery, Bestandsviews unverändert.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L669,2170-2175; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L669,2170.

**Verbindliche Fachoriginal-Zielbindung:** B / `ZEC_GRAPH_BATCARE_V18_2_0_FACHSPEZIFIKATION_20261108.md` Zeilen 1–10, 109–114, 183–187; B / `ZEC_V18_2_0_SPEC_APPROVAL_20261108.md` Zeilen 1–39; B / `ZEC_GRAPH_BATCARE_V18_2_0_ACCEPTANCE_MATRIX_20261108.md` Zeilen 37, 40. Vor betroffener Änderung den vollständigen einschlägigen Originalvertrag gemäß 00 lesen; ursprüngliche Scope-/Versions-/Test-/Feldstatus sind datiert. Aktueller Einzelstatus oben, fachliche Schutz- und Abnahmebedingungen im weiterhin gültigen Geltungsbereich; keine neue Sourcefreigabe.

### ZEC-BL-GRAPH-TOOLTIP-CURSOR-GAP-001 – 28px Zielabstand, Rand/Spiegelung und A11y für Graph/Status, keine neue Geometrie außerhalb Freigabe

**Status:** `IMPLEMENTED_STAGE_A / REGRESSION_PROTECTED`. 28px Zielabstand, Rand/Spiegelung und A11y für Graph/Status, keine neue Geometrie außerhalb Freigabe.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L669,2176-2181; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L669,2176.

**Verbindliche Fachoriginal-Zielbindung:** B / `ZEC_GRAPH_BATCARE_V18_2_0_FACHSPEZIFIKATION_20261108.md` Zeilen 1–10, 115–120, 183–187; B / `ZEC_V18_2_0_SPEC_APPROVAL_20261108.md` Zeilen 1–39; B / `ZEC_GRAPH_BATCARE_V18_2_0_ACCEPTANCE_MATRIX_20261108.md` Zeilen 38–40. Vor betroffener Änderung den vollständigen einschlägigen Originalvertrag gemäß 00 lesen; ursprüngliche Scope-/Versions-/Test-/Feldstatus sind datiert. Aktueller Einzelstatus oben, fachliche Schutz- und Abnahmebedingungen im weiterhin gültigen Geltungsbereich; keine neue Sourcefreigabe.

### ZEC-BL-GRAPH-TOOLTIP-LAYOUT-001 – Stabile Layoutgeometrie bei wechselnden Reasons, Text bleibt zugänglich

**Status:** `IMPLEMENTED_STAGE_A / REGRESSION_PROTECTED`. Stabile Layoutgeometrie bei wechselnden Reasons, Text bleibt zugänglich; Drag und andere Views geschützt.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L669,2164-2169; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L669,2164.

**Verbindliche Fachoriginal-Zielbindung:** B / `ZEC_GRAPH_BATCARE_V18_2_0_FACHSPEZIFIKATION_20261108.md` Zeilen 1–10, 101–108, 183–187; B / `ZEC_V18_2_0_SPEC_APPROVAL_20261108.md` Zeilen 1–39; B / `ZEC_GRAPH_BATCARE_V18_2_0_ACCEPTANCE_MATRIX_20261108.md` Zeilen 36, 40. Vor betroffener Änderung den vollständigen einschlägigen Originalvertrag gemäß 00 lesen; ursprüngliche Scope-/Versions-/Test-/Feldstatus sind datiert. Aktueller Einzelstatus oben, fachliche Schutz- und Abnahmebedingungen im weiterhin gültigen Geltungsbereich; keine neue Sourcefreigabe.

### ZEC-BL-GRID-SMA-OBIS-001 – SMA-Speedwire-/OBIS-Parser strukturell härten

**Status:** `FIX_IMPLEMENTED / TECHNICAL_PASS / NATURAL_REOCCURRENCE_MONITORING`. Strukturparser Header/Protokoll/Recordlänge 4/8 Byte, Seriennummer, FalseSignature/Truncation; 30kW Plausibilität separat; Extremwert-Rawframeursache ungeklärt, kein neuer Releaseblocker.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L1281,1640-1651; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L1281,1345,1353,1377,1640,2015,2028,2042.

**Verbindliche Fachoriginal-Zielbindung:** B / `ZEC_S3_PRODUKTIONSSPEZIFIKATION_V17_0_2_FINAL_20261019.md` Zeilen 39–43; B / `ZEC_STRATEGIEARCHITEKTUR_ENTSCHEIDUNGSSTAND_20261018.md` Zeilen 77–85. Vor betroffener Änderung den vollständigen einschlägigen Originalvertrag gemäß 00 lesen; ursprüngliche Scope-/Versions-/Test-/Feldstatus sind datiert. Aktueller Einzelstatus oben, fachliche Schutz- und Abnahmebedingungen im weiterhin gültigen Geltungsbereich; keine neue Sourcefreigabe.

#### Fachlicher Detailvertrag / ursprüngliche Entscheidungskette

Originaltitel: SMA-Speedwire-/OBIS-Parser strukturell härten. Exakter Originalabschnitt B:05:L1640-1651; nachfolgende ältere Status-/Scope-Angaben sind historisch, aktuelle Entscheidung ausschließlich im ersten Statusabsatz dieser ID. Fachliche Anforderungen, Abnahmen und Beweisgrenzen gelten im jeweiligen weiterhin gültigen Scope.

- **Status 20.10.2026:** `FIX_IMPLEMENTED / TECHNICAL_PASS / NATURAL_REOCCURRENCE_MONITORING`; `implementation_state=implemented`, V17.1.0 strukturierter Speedwire-/OBIS-Parser mit Negativtests PASS, real frische SMA-Grid-Werte im HOLD. Historischer V17.0.2-Fund bleibt dokumentiert; seine exakte Extremwertursache nicht rückwirkend als bewiesen behaupten.
- **Realer Fund:** Wiederholt tritt exakt `-1.730.098,8 W` als dekodierter Netzleistungsrohwert auf. `GRID_POWER_PLAUSIBILITY_MAX_ABS_W=30000` verwirft ihn korrekt, sodass der Extremwert nicht in AUTO-Regelung oder Glättung eingeht.
- **Bestätigter Sourcefehler:** V17.0.2 sucht die Gesamtwirkleistungs-OBIS-Kennungen `00 01 04 00` und `00 02 04 00` per globaler Bytefolgensuche im vollständigen UDP-Datagramm und liest die folgenden vier Bytes als Wert. Damit werden Speedwire-/Protokollstruktur, deklarierte Länge, echte OBIS-Recordgrenzen und 4-/8-Byte-Werttypen nicht ausreichend als Parservertrag erzwungen. Eine OBIS-ähnliche Bytefolge innerhalb eines anderen Payloadwertes kann dadurch prinzipiell fehlinterpretiert werden.
- **Topologie:** Im realen Netz existieren zwei SMA-Messgeräte: der für ZEC ausgewählte Sunny Home Manager mit integriertem Hausanschlusspunktzähler sowie ein zweiter Energy Meter für die drei Zaun-Wechselrichter. Die Seriennummernselektion bleibt erforderlich, ersetzt aber keine strukturelle Frame-/OBIS-Validierung.
- **Entscheidung 25.09.2026:** Ein 72-h-Raw-Frame-Auditor ist **keine Vorbedingung** für den Fix. Die Parserdefizienz ist unabhängig vom exakten historischen Raw-Frame reparaturwürdig. Ob genau der wiederkehrende Wert `-1.730.098,8 W` ausschließlich aus dieser Defektklasse stammt, bleibt bis zur Nachbeobachtung eine offene Kausalitätsdetailfrage.
- **Zielkorrektur:** SMA-/Speedwire-Frame und Protokolltyp strukturell validieren; Geräteidentität sauber lesen; OBIS-Datensätze sequentiell an Recordgrenzen dekodieren; 4-/8-Byte-Werttypen und Längen respektieren; unbekannte zusätzliche OBIS-Felder robust überspringen; verkürzte, inkonsistente oder fremde Frames verwerfen; konfigurierte Seriennummernselektion beibehalten; 30-kW-Plausibilitätsfilter als zweite Schutzschicht unverändert erhalten.
- **Pflichttests:** (1) bekannte valide Home-Manager-Telegramme liefern identische korrekte Leistung; (2) wechselnde OBIS-Reihenfolge/zusätzliche Felder; (3) `00 01 04 00` bzw. `00 02 04 00` innerhalb eines 8-Byte-Payloads erzeugt keinen False Match; (4) falsche Protokoll-ID => Reject; (5) Truncation/Längenfehler => Reject; (6) beide realen SMA-Seriennummern => nur ausgewählter Home Manager aktualisiert Grid Power; (7) Sentinel-/ungültige Werte; (8) Plausibilitätsfilter bleibt wirksam.
- **Feldevidenz nach Fix:** normaler SMA-Netzleistungspfad muss stabil bleiben; bestehende Logs auf erneutes Auftreten des Extremwertes beobachten. Verschwindet er über ein repräsentatives Betriebsfenster, stützt dies die konkrete Root-Cause-Zuordnung. Tritt er erneut auf, wird erst dann ein gezielter Raw-Frame-Capture notwendig.
- **Exit:** strukturierter Parser implementiert, fokussierte + vollständige Regression PASS, reale normale Netzleistungsmessung bestätigt; kein nächster Produktrelease mit unverändertem globalem Byte-Search-Parser.

### ZEC-BL-LEARN-001 – Lernwerkzeug V4.2.7 auf V16-Registry/Defaults abgleichen

**Status:** `OPEN`. Lernwerkzeug V4.2.7 gegen tatsächliche Registry/Defaults abgleichen, keine automatische Nutzerwerte-/Produktdefaultautorität.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L1624-1629; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L1624.

#### Fachlicher Detailvertrag / ursprüngliche Entscheidungskette

Originaltitel: Lernwerkzeug V4.2.7 auf V16-Registry/Defaults abgleichen. Exakter Originalabschnitt B:05:L1624-1629; nachfolgende ältere Status-/Scope-Angaben sind historisch, aktuelle Entscheidung ausschließlich im ersten Statusabsatz dieser ID. Fachliche Anforderungen, Abnahmen und Beweisgrenzen gelten im jeweiligen weiterhin gültigen Scope.

- **Historischer Status (Originalangabe):** OPEN.
- Strukturintegrität des XLSX ist belegt; Dashboard enthält noch historischen „Startwert V12.8.10“.
- Werte/Bezeichnungen gegen reale V16-Registry und `config.example.json` prüfen; keine anlagenspezifischen Werte als allgemeine Defaults übernehmen.

### ZEC-BL-MULTI-001 – echter Multi-Zendure-Command-/Regelpfad

**Status:** `DEFERRED / SPEC_NEEDED`. Echter Multi-Zendure-Regel-/Commandpfad mit unabhängigen Identitäten/Safety/Allokation; UI mehrerer Entities kein Dualheadunit-Nachweis.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L1603-1608; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L1386,1603,1725.

#### Fachlicher Detailvertrag / ursprüngliche Entscheidungskette

Originaltitel: echter Multi-Zendure-Command-/Regelpfad. Exakter Originalabschnitt B:05:L1603-1608; nachfolgende ältere Status-/Scope-Angaben sind historisch, aktuelle Entscheidung ausschließlich im ersten Statusabsatz dieser ID. Fachliche Anforderungen, Abnahmen und Beweisgrenzen gelten im jeweiligen weiterhin gültigen Scope.

- **Historischer Status (Originalangabe):** DEFERRED / SPEC_NEEDED.
- Graph/Entitymodell kann mehrere Zendures darstellen. Der produktive Commandpfad ist weiterhin auf eine aktive Controller-/`DEVICE_ID`-Instanz ausgelegt.
- Echte Zielallokation, Priorität, Safety, Readback, Wirkung, Ausfall einer Unit und gemeinsame Netzkonvergenz müssen separat spezifiziert werden.

### ZEC-BL-PRIMARY-METADATA-001 – technische Primärspeicher-Metadaten automatisch aus Gerät/Template

**Status:** `SPEC_NEEDED`. Automatische verifizierte Primärspeicher-Geräte-/Template-Metadaten, Datenherkunft/Confidence/Configfallback, keine unbelegten Nennwerte.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L1671-1678; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L1389,1671.

#### Fachlicher Detailvertrag / ursprüngliche Entscheidungskette

Originaltitel: technische Primärspeicher-Metadaten automatisch aus Gerät/Template. Exakter Originalabschnitt B:05:L1671-1678; nachfolgende ältere Status-/Scope-Angaben sind historisch, aktuelle Entscheidung ausschließlich im ersten Statusabsatz dieser ID. Fachliche Anforderungen, Abnahmen und Beweisgrenzen gelten im jeweiligen weiterhin gültigen Scope.

- **Historischer Status (Originalangabe):** SPEC_NEEDED.
- **Provenienz:** Status-GUI-/V16.2.0-Scope vom 20.09.2026.
- **Ziel:** technische Eigenschaften wie nutzbare/nominale Kapazität, maximale Ladeleistung und maximale Entladeleistung sollen – soweit das konkrete Gerät sie belastbar bereitstellt – perspektivisch über Geräteprofile/Templates automatisch erfasst werden, statt dauerhaft manuell gepflegt werden zu müssen.
- **Vor Umsetzung zu entscheiden:** Source-vs.-manueller Fallback/Override-Vertrag, Freshness/Validity, Gerätewechsel/Invalidierung, Einheiten und Verhalten bei nur teilweise verfügbaren Capabilities.
- **Abgrenzung:** V16.2.0 implementiert ausschließlich optionale manuelle Status-/Diagnose-Fallbackwerte; daraus entsteht keine Reglerwirkung.

### ZEC-BL-PRIMARY-SMA-FLOOR-001 – Sunny-Island Entladeuntergrenze als Capability

**Status:** `CLOSED / REAL_FIELD_PASS`. 31009 read-only Capability und diagnostischer usable SOC, unabhängige Freshness/Invalidierung; keine neue Strategiewirkung.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L1533-1542; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L399,1533.

#### Fachlicher Detailvertrag / ursprüngliche Entscheidungskette

Originaltitel: Sunny-Island Entladeuntergrenze als Capability. Exakter Originalabschnitt B:05:L1533-1542; nachfolgende ältere Status-/Scope-Angaben sind historisch, aktuelle Entscheidung ausschließlich im ersten Statusabsatz dieser ID. Fachliche Anforderungen, Abnahmen und Beweisgrenzen gelten im jeweiligen weiterhin gültigen Scope.

- **Historischer Status (Originalangabe):** CLOSED; `implementation_state=implemented`, `field_state=REAL_FIELD_PASS` in V16.1.0.
- **Reale Vorimplementierungs-Evidenz:** SMA Register `31009` (`Lower discharge limit for self-consumption range in %`, U32/FIX0/RO) lieferte am realen Sunny Island 19 %; FC03/FC04 identisch.
- **V16.1.0 Block A:** SMA-template-spezifische, read-only Capability `current_discharge_floor_soc`; getrennte Freshness/Validity/Invalidierung; diagnostischer normalisierter `primary_usable_soc_percent`; API/Status/Readiness/Connection-Test/Measurement-V4-Evidenz.
- **Safety-Grenze:** keine Reglerwirkung; `controller_logic.py` bleibt byteidentisch zu V16.0.2. Andere Primärspeicherprofile erhalten diese Capability nicht automatisch.
- **Settings-Vertrag:** kein editierbarer Floor, kein Override, kein On/Off-Schalter, keine ZEC-Saisonkurve; generische UI-/Help-Bezeichnungen werden auf „Primärspeicher“ neutralisiert; explizite Anzeigenamen bleiben erhalten.
- **Reale Feldabnahme 20.09.2026:** Update V16.0.2 → V16.1.0 erfolgreich; Capability auf realem `modbus_template`/Sunny Island `supported=true`, `fresh=true`, `valid=true`, Floor `19.0 %`; `primary_usable_soc_percent` real vorhanden/plausibel; Feldtool-Gate `primary_storage_sma_discharge_floor_capability=PASS`.
- **Abgrenzung der Feldabnahme:** globales `/ready` blieb während der Abnahme wegen eines bestehenden `INPUT_LIMIT`-/`ACTIVE_ACCEPTANCE_LIMITED`-Zustands `false`; dies ist kein Block-A-Pfad und wird separat unter `ZEC-BL-DIAG-FIELD-001` dokumentiert.

### ZEC-BL-PRIMARY-SOC-UPPER-DISPLAY-001 – Obere Primärspeicher-SOC-Anzeigegrenze ohne Regler-/BMS-Wirkung

**Status:** `IMPLEMENTED / GENERAL_FIELD_V18_0_1`. Nur anzeigerelevante Primär-SOC-Obergrenze default100, keine BMS-/Reglerannahme, historische Werte in Graph eigener Punkt.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L829,842,915; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L798,829,842,915,929,949.

### ZEC-BL-PROC-CHKPT-LIBRARY-001 – Extern verifizierte Checkpoint-Sicherung (NEU 19.10.2026)

**Status:** `IMPLEMENTED_CONTINUOUS / PROJECT_SOURCE_MIGRATION_COMPLETED / RETENTION_POLICY_APPROVED / RETENTION_EXECUTION_PENDING`. Vollständige Checkpoints/independent raw bleiben Pflicht. WP5 MCP025 am 04.12.2026 unabhängig abgeschlossen (Nachweis 00 §3). Nutzerentscheidung 04.12.2026: historische Zwischenstände abgeschlossener Entwicklung grundsätzlich entbehrlich; Aufbewahrung nur bei konkretem Produkt-/Recovery-/Original-/Evidenzbedarf nach 01 §3.2. Kein Pflichtziel vollständiger historischer ZIP-/Working-Tree-Rekonstruktion. GitHub als langfristiges öffentliches Produkt-/Release-Archiv; gezielte sichere Nacharchivierung alter tatsächlich ausgelieferter Installer gesondert disponieren. Bereinigung neu ausrichten, konkrete Löschliste und Freigabe noch erforderlich; keine Löschung erfolgt.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L11,57,65,77,2261; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L11,57,65,77,89,98,1286,1320,2261.

**Verbindliche Fachoriginal-Zielbindung:** B / `ZEC_GRAPH_BATCARE_V18_2_0_FACHSPEZIFIKATION_20261108.md` Zeilen 157–170; B / `ZEC_V18_2_0_SPEC_APPROVAL_20261108.md` Zeilen 31–36; B / `ZEC_GRAPH_BATCARE_V18_2_0_ACCEPTANCE_MATRIX_20261108.md` Zeilen 45. Vor betroffener Änderung den vollständigen einschlägigen Originalvertrag gemäß 00 lesen; ursprüngliche Scope-/Versions-/Test-/Feldstatus sind datiert. Aktueller Einzelstatus oben, fachliche Schutz- und Abnahmebedingungen im weiterhin gültigen Geltungsbereich; keine neue Sourcefreigabe.

Integrierte Quellenpflege gemäß 00/01/06; vorherige Fassung vollständig extern sichern und referenzieren. Die bisherige offene Historienaufbewahrungsentscheidung ist erledigt; laufende Sicherungs- und konkrete Retentionpflicht bleiben. Alte BP0–BP4-Wiederherstellungszuordnungen sind datierte Provenienz, keine Pflicht zum Erhalt historischer Arbeitsstände. Keine neue Produkt- oder Publikationsfreigabe; P0 und sämtliche übrigen Aufträge bleiben unverändert.

### ZEC-BL-PROC-FEATURE-DATA-DEPENDENCY-001 – Alle Producer/Consumer/Persistenz/Retentionkanten mit Source/Test

**Status:** `IMPLEMENTED_PROCESS / ONGOING`. Alle Producer/Consumer/Persistenz/Retentionkanten mit Source/Test; unreviewed/critical block; V18.2 28/28 technisch und V18.3 64 dispositioniert, physische Felder und GH/WP4 separat, kein blanket PASS.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L473,505,509,513,2188-2193; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L473,505,509,513,517,521,528,580,584,620,624,676,683,690,706,2188.

**Verbindliche Fachoriginal-Zielbindung:** B / `ZEC_GRAPH_BATCARE_V18_2_0_FACHSPEZIFIKATION_20261108.md` Zeilen 1–10, 20–36, 142–187; B / `ZEC_V18_2_0_SPEC_APPROVAL_20261108.md` Zeilen 1–39; B / `ZEC_GRAPH_BATCARE_V18_2_0_SOURCE_IMPACT_MAP_20261108.md` Zeilen 1–31; B / `ZEC_GRAPH_BATCARE_V18_2_0_ACCEPTANCE_MATRIX_20261108.md` Zeilen 1–6, 42, 47–48. Vor betroffener Änderung den vollständigen einschlägigen Originalvertrag gemäß 00 lesen; ursprüngliche Scope-/Versions-/Test-/Feldstatus sind datiert. Aktueller Einzelstatus oben, fachliche Schutz- und Abnahmebedingungen im weiterhin gültigen Geltungsbereich; keine neue Sourcefreigabe.

### ZEC-BL-QA-RELEASE-AUTONOMY-001 – Autonome, aktuelle und risikobasierte Release-QA

**Status:** `V1.1_APPROVED / REMEDIATION_RELEASED / ONGOING`. Aktuelle QA ohne Historien-/Privateingabe, echte current Reg/strict, Fixtures, native Grenzen und reale normale Feldphase; CP288 final technical und öffentliche Freigabe; keine historischen Alt-Runner verpflichtend.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L47,55,69,77,87; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L47,55,69,77,87.

**Verbindliche Fachoriginal-Zielbindung:** B / `ZEC_GRAPH_BATCARE_V18_2_0_FACHSPEZIFIKATION_20261108.md` Zeilen 157–170; B / `ZEC_V18_2_0_SPEC_APPROVAL_20261108.md` Zeilen 31–36; B / `ZEC_GRAPH_BATCARE_V18_2_0_ACCEPTANCE_MATRIX_20261108.md` Zeilen 1–6, 41, 43, 45, 47–48. Vor betroffener Änderung den vollständigen einschlägigen Originalvertrag gemäß 00 lesen; ursprüngliche Scope-/Versions-/Test-/Feldstatus sind datiert. Aktueller Einzelstatus oben, fachliche Schutz- und Abnahmebedingungen im weiterhin gültigen Geltungsbereich; keine neue Sourcefreigabe.

### ZEC-BL-REL-001 – repo-zentrierter/reproduzierbarer Releaseprozess

**Aktueller Status 10.12.2026:** `AUTOMATION_OPEN / SIMPLIFIED_CLI_APPROVED / PREVENTION_PENDING`. Reguläre Standard-Git/gh-Publikation nach 06 freigegeben, kein produktiver Write durch diese Prozessentscheidung. Historischer V18.3.0-PASS und private CP348/352/358-Ergebnisse bleiben scopegebundene Belege; kein neuer öffentlicher PASS. Die Versions-/Auslieferungsprävention CP319 bleibt technisch entwickelt und bei finaler Auslieferung nachzuweisen. CP353/354 Notes/Manifest und CP355 Screenshot-Worker mit WIP-Nachweis weiterverwenden; finale Releasebindung und visuelle Abnahme offen. CP360/361 Owner-Policy-Prüfung tatsächlich erfolgreich (09.12.2026, Bericht `[private Bibliotheksreferenz in kanonischer Quelle erhalten]`); kein Anspruch auf App-/OAuth-/Writer-Exklusivität. GitHub Free und 0 monatliche Grundgebühr verbindlich.

**Disposition der ursprünglich geforderten zwölf Dependency-Kanten (V0.8 SOURCE_IMPACT_MATRIX.csv, CP363 enthält das vollständige Original; CP359_REVIEW als datierter Nachweis, keine pauschale Schließung):**

| ID | Aktuelle Restpflicht / Disposition |
|---|---|
| GH-D01 | Standard-Git-Dateitransfer und tatsächlicher Zielbaum im normalen Publikationslauf; private CP348/352 Teilnachweis, GHF-06 Actions-spezifische Pflicht supersediert (kein neuer Run nötig). |
| GH-D02 | Finaler Settings-/Identifier-/Default-Audit bleibt Pflicht (SEC-PUBLIC-REPO-001). |
| GH-D03 | Exakter Public-Security-Scan inklusive Binär-/Bild-/Archivbestand bleibt Pflicht (SEC-PUBLIC-REPO-001). |
| GH-D04 | Exakte freigegebene Installerbytes, SHA/CRC/Größe; A7 und Paketvertrag unverändert. |
| GH-D05 | Geprüfter Git-Bundle/Commit/PR/Merge-Tree; keine Force-/History-Manipulation, reale Reconciliation. Keine verteilte Lease-Pflicht. |
| GH-D06 | Regulärer CLI-Draft-/Asset-/Publish-Pfad statt verpflichtender Actions-Ausführung; GHP-07 autorisierte normale Nutzerfreigabe und serielle Ausführung statt verteilter Reservation; übrige GHP-07..10-Ziele bleiben. |
| GH-D07 | Authentifizierter Draft- und anonymer öffentlicher Byte-/Link-Readback; echte private Nachweise CP352/358 keine öffentliche Abnahme. |
| GH-D08 | Versionsgebundener Screenshot-Generator CP355; finale exakte Bilder offen. |
| GH-D09 | Visuelle/Geometrie-/Security-Abnahme der finalen Bilder offen, bestehende QA weiterverwenden. |
| GH-D10 | Bestehender Fresh-/Update-Bash-Vertrag und finaler Installerbezug; aktuelle Endabnahme offen. |
| GH-D11 | CP353/354 Renderer/Assetintegration weiterverwenden, finaler deutscher Releasebody/Notes/Links offen. |
| GH-D12 | Bestehende technische QA/Feld/Library und kompakter tatsächlicher Git-/CLI-Publikationsbericht, keine neue Gate-Kaskade. |

**Supersedierte technische Zusatzarchitektur:** CP362/CP363-Vorschlag mit privaten Control-/Journal-Repositories, neuer GitHub App, separater kryptografischer Owner-Freigabe, verteiltem Journal, konkurrierender Writer-Reservation, cross-run-/runnerübergreifender Recovery sowie 25 dazu geplanten Spezialabnahmefällen: `SUPERSEDED_BY_USER_SCOPE_CORRECTION`, keine weiteren Implementierungs-/Qualifizierungsaufträge. Die CP342–363-Originale, Sources, Tests und reale private Evidenz bleiben in CP363 und seinen Nachfolgern vollständig erhalten; keine Löschung oder vorgetäuschter PASS. CP359/360 Spezial-Workflow-/Adminprüfung nur wiederverwenden, soweit für normalen CLI-Weg tatsächlich hilfreich. Bestehende lokale Testware, die ausschließlich die aufgegebene Architektur verifiziert, ist kein neues fachliches Releaseziel; vor finalem QA-Scope ggf. nachvollziehbar disponieren, keine pauschalen Skips. Die normale lokale Konfliktbehandlung und Wiederanlaufprüfung bleiben sinnvoll; keine weitere Spezialinfrastruktur. GHF-01..05/07: tatsächlicher Standardtransfer, Rechte/Schutz und Resultat statt zusätzlicher synthetischer Kapazitäts-/Race-Probes; keine unbelegte atomare Garantie. Alle GHS-, GHI-, GHN-, GHG- und übrigen GHP-Fachziele bleiben im vereinfachten Ausführungspfad erhalten. CP362-Freigabe ist in diesem Umfang aufgehoben.

**Historischer Status und Originale (bis 09.12.2026; nicht aktuelle Actions-Pflicht):**

**Status:** `PUBLICATION_EXECUTION_PASS_CLI_EXCEPTION / AUTOMATION_OPEN / PREVENTION_PENDING`. Einmalige V18.3.0 CLI-Ausnahme, kein Actions-Run; GH-D01..D12 einzeln, Workflow-Transfer/Rights/Idempotenz, Version-/Auslieferungsprävention next release, keine generelle Gleichversion geänderter Bytes.

**05.12.2026:** vollständige GitHub-Automatisierung in Gesamtvorhaben/nächsten Release-Scope aufgenommen, GH0-Machbarkeit frühzeitig prüfen. Repository-Metadaten abrufbar, Push/Admin gemeldet; echter Transfer, Workflow-Berechtigungen/Dispatch, Draft-/Releaseweg und GH-D01..D12 weiterhin offen. Isolierte Testmöglichkeit ohne öffentliche Probe-Tags/-Releases erforderlich; keine GH-Mutation oder generelle CLI-Freigabe daraus ableiten. Alte Aussagen „keine neue Produktarbeit freigegeben“ bleiben datierte Provenienz; aktuelle konkrete Source-/Publikationsfreigabe weiterhin separat.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L3-9,23-25,1618-1623,2268; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L3,7,23,25,31,115,132,160,1387,1618,2246,2255,2259,2268.

**ZEC-BL-REL-001 — AUTOMATION_OPEN / PREVENTION_PENDING:** Actions-Workflow nicht eingerichtet, einmalige CLI-Ausnahme gilt nur V18.3.0. Vertrauenswürdige Workflow- und Transferarchitektur, minimaler Rechteumfang, idempotenter Draft-/Publish-/Readback-Pfad sowie GH-D01..GH-D12 einzeln an Originalanforderungen reconciliieren; keine pauschale Implementierungs-/Dependency-Schließung. Die Skriptfehler (PowerShell-Quoting/interaktives Teilweiterlaufen/falsches PASS; Gh-Namenskollision; UTF-8 und temporäre Draft-URLs) bleiben als konkrete Prozessbefunde für die bestehende Releaseautomation erhalten. Die bereits genehmigte Versions-/Auslieferungsidentitätsprävention und Speicherreserveprüfung im nächsten Release bleiben offen; keine neue Produktarbeit freigegeben.
**ZEC-BL-REL-001 — FOLGERELEASE / PROCESS_DEFECT_RECORDED / PREVENTION_PENDING:** Nach privater Auslieferung des ersten V18.3.0-Builds wurden Deploymentpfade verändert, aber nur Build-ID statt Versionsnummer erhöht. Regelverstoß §5 von 01, kein fachlicher Softwaredefekt; Nutzer verzichtet ausdrücklich einmalig auf nachträglichen Versionswechsel. Ab sofort bestehende Versionierungsregel strikt anwenden, auch bei privater Auslieferung und vor öffentlichem GitHub-Release. Vor nächster Auslieferung Identität gegen zuletzt ausgelieferte Paketbytes/Versionsregister prüfen; bei source-/paketverändernder Korrektur mindestens Patchinkrement, vollständige Version/Label/Build-/Manifest-/Vertragskonsistenz, keine neue Auslieferung verschiedener Paketbytes unter gleicher Versionsnummer. Unveränderter Wieder-Download/Publikationsretry exakt derselben Bytes bleibt zulässig. Keine rückwirkende Umetikettierung historischer Evidenz. Dies ist ein Präventionsauftrag für das nächste Release, keine Aufweichung der aktuellen Regel.

**Verbindlicher Folgeauftrag 02.12.2026 (Originalwortlaut B:05:L23):**

**ZEC-BL-REL-001 — FOLGERELEASE / PROCESS_DEFECT_RECORDED / PREVENTION_PENDING:** Nach privater Auslieferung des ersten V18.3.0-Builds wurden Deploymentpfade verändert, aber nur Build-ID statt Versionsnummer erhöht. Regelverstoß §5 von 01, kein fachlicher Softwaredefekt; Nutzer verzichtet ausdrücklich einmalig auf nachträglichen Versionswechsel. Ab sofort bestehende Versionierungsregel strikt anwenden, auch bei privater Auslieferung und vor öffentlichem GitHub-Release. Vor nächster Auslieferung Identität gegen zuletzt ausgelieferte Paketbytes/Versionsregister prüfen; bei source-/paketverändernder Korrektur mindestens Patchinkrement, vollständige Version/Label/Build-/Manifest-/Vertragskonsistenz, keine neue Auslieferung verschiedener Paketbytes unter gleicher Versionsnummer. Unveränderter Wieder-Download/Publikationsretry exakt derselben Bytes bleibt zulässig. Keine rückwirkende Umetikettierung historischer Evidenz. Dies ist ein Präventionsauftrag für das nächste Release, keine Aufweichung der aktuellen Regel.

#### Fachlicher Detailvertrag / ursprüngliche Entscheidungskette

Originaltitel: repo-zentrierter/reproduzierbarer Releaseprozess. Exakter Originalabschnitt B:05:L1618-1623; nachfolgende ältere Status-/Scope-Angaben sind historisch, aktuelle Entscheidung ausschließlich im ersten Statusabsatz dieser ID. Fachliche Anforderungen, Abnahmen und Beweisgrenzen gelten im jeweiligen weiterhin gültigen Scope.

- **Historischer Status (Originalangabe):** DEFERRED.
- Historisches Ziel: repo-zentrierter Build, reproduzierbares ZIP, weniger manuelles Kopieren, perspektivisch GitHub/GitHub Actions.
- V16.2.0 enthält weiterhin keine `.github`-Automation. Umsetzung darf bestehende Fresh-extract-, Manifest-, Hash-, Test-, Datenblatt- und Feldgates nicht abschwächen.


**Verbindlicher Identitäts-Korrekturauftrag 13.12.2026 (additiv, bestehender REL-001):** `OPEN / SOURCE_CAUSE_CONFIRMED / RAW_HEADER_CONFIRMATION_PENDING / REQUIRED_BEFORE_NEXT_GITHUB_PUBLICATION`. Die erfolgreiche Veröffentlichung V18.4.3/4 bleibt gültig (Nachtrag 12.12.); kein neuer Produktversionsbump, keine rückwirkende Änderung. Private Originalübergabe `ZEC_GITHUB_IDENTITY_HANDOVER_20261213_R2.zip`, Library `[private Bibliotheksreferenz in kanonischer Quelle erhalten]`, SHA256 `6d65d23eb2b120301b8c1e511507ad49383bf7fed1def84683ba7040ca506e49`; unabhängig raw materialisiert, 4043 Bytes, SHA/CRC/Manifest/Inventar/Modi PASS. R3-Originalskripte und tatsächliche GitHub-Zuordnung erneut read-only geprüft, Details 07. Security-Querbezug `ZEC-BL-SEC-PUBLIC-REPO-001`: korrekte Commit-Attribution/Provenienz von authentifizierter Owner-Autorisierung unterscheiden, keine kryptographische Authentizitätsbehauptung.

- Vor nächster regulärer GitHub-Publikation schlanke Korrektur im bestehenden CLI-Verfahren, einschließlich Bundle-Erstellung, aller eigenen Commit-Erzeugungspfade (auch Reparent/Resume). Explizite Author-/Committer-Identität mit vom Nutzer am 13.12. bestätigter Adresse `111155318+TTXaser2@users.noreply.github.com`; Name `TTXaser2` als zweckmäßiger Vorschlag aus Originalübergabe, keine separate Nutzerfestlegung. Keine erneute Adressabfrage; keine generischen GitHub-Noreply-Adressen, keine Abhängigkeit von globaler Git-Konfiguration oder geerbten `GIT_AUTHOR_*`/`GIT_COMMITTER_*`-Variablen. Beide effektiven Identitäten am fertigen eigenen Commit vor Push exakt prüfen, fehlend/abweichend fail-closed. Bestehende Owner-Preflight-/Parent-/Tree-/Branchschutz-/Security-/PR-Prüfungen beibehalten. Keine privaten Mailadressen, Tokens oder private Evidenz in öffentliche Artefakte übernehmen.
- Read-only Owner-Kontext: rohe Author-/Committer-Header der veröffentlichten eigenen Heads `3f2534fb43010db2458e6280b7e924e807a39fbe` und `ba10b505e1736e9b915c55ac9ad3e30f9af016a2` nachweisen (gh api `.commit.author`/`.commit.committer` oder `git cat-file -p` im aktuellen Clone); bisherige GitHub-Zuordnung `Release` unabhängig bestätigt, rohe E-Mails nicht verfügbar. Aktuelle read-Permission ist kein Beweis historischer Rechte. Im bestehenden Remote-Readback beide GitHub-Logins für eigene Release-Commits gegen TTXaser2 prüfen; GitHub-Webflow-Mergeidentität gemäß tatsächlicher Mergeart separat behandeln. Bei falscher Zuordnung nach Push stoppen, keine weitere Publikation, konkrete Disposition mit Nutzer; bestehende Remote-Commits nicht umschreiben.
- Fokussierte lokale Regression: korrekte, fehlende, abweichende und alte generische Adresse, überschreibende Umgebungsvariablen, Bundle-/Reparent-/Resume-Pfad, unveränderter Source-Tree. Keine öffentliche Testpublikation; reale Kontozuordnung beim nächsten regulären Release. Keine Historienumschreibung, kein Force-Push, keine Tag-/Releaseänderung, kein eigenständiger Versionsbump, keine Pi-Installation allein dafür, keine zusätzliche Publikationsarchitektur/Gates/Server/Actions-Pflicht. Historische falsche Attribution bleibt sichtbar. Alle bestehenden GH-D01–D12, Windows-PowerShell/gh-Argumentübergabe, strukturierte PR-ID-Ermittlung, gezielte Remote-Fortsetzung, Binary-Readback und sämtliche QA-/Security-/No-Drop-/Checkpoint-/Releasepflichten bleiben erhalten. Modellprüfung HIGH am 13.12. vom Nutzer bestätigt. Umsetzung noch offen; Q-WP1–5 und SHM-/Shelly-Fix unverändert, Identitätskorrektur spätestens vor nächster Publikation; kein separater Releasezyklus.


### ZEC-BL-S8-001 – S8 Analyse- und Simulationspakete

**Status:** `OPEN_PARTIAL / SPLIT`. Analysedienst vorhanden; Graph-Handoff, kontrafaktische Simulation und Szenarioeditor bleiben drei eigenständige Nachfolger, kein automatisches Schließen.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L1467-1474; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L1467.

#### Fachlicher Detailvertrag / ursprüngliche Entscheidungskette

Originaltitel: S8 Analyse- und Simulationspakete. Exakter Originalabschnitt B:05:L1467-1474; nachfolgende ältere Status-/Scope-Angaben sind historisch, aktuelle Entscheidung ausschließlich im ersten Statusabsatz dieser ID. Fachliche Anforderungen, Abnahmen und Beweisgrenzen gelten im jeweiligen weiterhin gültigen Scope.

- **Historischer Status (Originalangabe):** OPEN; `implementation_state=partial`, historischer Sammelpunkt.
- Der reale Datenanalysedienst/Replay-Service ist produktiv vorhanden. Der historische S8-Rest wird bewusst auf drei konkrete Nachfolger aufgeteilt:
  - `ZEC-BL-ANALYSIS-HANDOFF-001` – Graph-Selection/Evidence-Handoff an Analyse;
  - `ZEC-BL-SIM-001` – kontrafaktische Regler-Simulation realer historischer Situationen;
  - `ZEC-BL-SCENARIO-001` – allgemeiner/synthetischer Szenarioeditor.
- S8 gilt erst als vollständig geschlossen, wenn diese Aufteilung fachlich abgeschlossen oder ausdrücklich anders entschieden wurde.

### ZEC-BL-SCENARIO-001 – allgemeiner Szenarioeditor

**Status:** `DEFERRED / SPEC_NEEDED`. Synthetische frei definierte Szenarien getrennt von realem Counterfactual; erst belastbarer Simulationskern/Parametrisierung.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L1512-1518; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L1385,1402,1472,1512.

#### Fachlicher Detailvertrag / ursprüngliche Entscheidungskette

Originaltitel: allgemeiner Szenarioeditor. Exakter Originalabschnitt B:05:L1512-1518; nachfolgende ältere Status-/Scope-Angaben sind historisch, aktuelle Entscheidung ausschließlich im ersten Statusabsatz dieser ID. Fachliche Anforderungen, Abnahmen und Beweisgrenzen gelten im jeweiligen weiterhin gültigen Scope.

- **Historischer Status (Originalangabe):** DEFERRED / SPEC_NEEDED.
- Synthetische frei definierte Eingangssituationen sind von `SIM-001` zu trennen.
- Erst sinnvoll, wenn Simulationskern und Parametrisierung belastbar definiert sind.

### ZEC-BL-SEC-PUBLIC-REPO-001 – Öffentliche Repository-Sicherheit und Gerätekennungen

**Status:** `V18_3_PUBLICATION_SCOPE_PASS / ONGOING / HISTORICAL_AUDIT_LIMITS`. Owner/PR/Branchschutz, keine Force/alte Parents, aktuelle öffentliche Bytes/Assets/temporäre refs scannen, echte IDs/Secrets entfernen; IPs/unkritische Messdaten/Lizenzen erhalten; keine umfassende Securitygarantie, alter Literal-/OAuth-Nachweis begrenzt.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L3,9,25,111,152-163,2268; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L3,9,25,111,130,152,2259,2268.

**Querbezug 13.12.2026:** Die additive Commit-Attributionskorrektur einschließlich effektiver Author-/Committer-Identität, getrennter Owner-Authentifizierung und Remote-Readback ist ausschließlich unter `ZEC-BL-REL-001` disponiert. Kein Hinweis auf aktuellen fremden Schreibzugriff aus der fehlerhaften Kontozuordnung; bestehende Public-Security-Pflichten bleiben unverändert.


### ZEC-BL-SETTINGS-ZENDURE-COMMS-001 – transportbezogene Settings vereinfachen, kontrollierte Breaking Changes

**Status:** `OPEN_SPEC_NEEDED / C2_DEFERRED`. Großer Transport-/Settings-Migrationsscope nicht freigegeben; bisherige HTTP-Präferenz erhalten; klare Rollen, Secrets/Source/Command, kein SetConfig oder MQTT-Zwang, kontrollierte Breaking Changes erst nach Genehmigung.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L141,211,230,251,277,340-348; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L141,202,211,230,251,277,300,340.

### ZEC-BL-SIM-001 – kontrafaktische Regler-Simulation auf realen Daten

**Status:** `OPEN / SPEC_NEEDED`. Kontrafaktische Simulation auf REAL historischer Config/Topologie/Eingängen, unabhängiger Wirkungsnachweis und Grenzen; keine automatische reale Regleraktion, getrennt von Szenarioeditor.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L1502-1511; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L1384,1402,1419,1471,1503,1562.

#### Fachlicher Detailvertrag / ursprüngliche Entscheidungskette

Originaltitel: kontrafaktische Regler-Simulation auf realen Daten. Exakter Originalabschnitt B:05:L1503-1511; nachfolgende ältere Status-/Scope-Angaben sind historisch, aktuelle Entscheidung ausschließlich im ersten Statusabsatz dieser ID. Fachliche Anforderungen, Abnahmen und Beweisgrenzen gelten im jeweiligen weiterhin gültigen Scope.

- **Historischer Status (Originalangabe):** SPEC_NEEDED / OPEN.
- **Frage:** „Was wäre in genau dieser real stattgefundenen Situation passiert, wenn andere Regelparameter bzw. eine andere freigegebene Reglerlogik gegolten hätten?“
- Muss reale Eingangsdaten, damalige Config/Topologie, Timer/Hysterese/Latches und bekannte/nicht beobachtbare Gerätezustände transparent behandeln.
- Deterministische Ergebnisse und approximierte Annahmen müssen getrennt markiert werden.
- Zielintegration: Reality vs Simulation A/B im Graphen vergleichbar; keine Simulation darf als reale Evidenz ausgegeben werden.
- Historischer Alias: S8 `Analyse- und Simulationspakete`; Analyseanteil existiert heute, echte Counterfactual-Simulation nicht.

### ZEC-BL-STORAGE-001 – Measurement-/SQLite-Storage-Lifecycle

**Status:** `OPEN`. Parent S4/5/6/7/9, Performance/Backfill; keine automatische Destruktion aus Settings, Preview/Protection/Coverage/Restore/Provenienz.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L1439-1444; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L897,1382,1439.

#### Fachlicher Detailvertrag / ursprüngliche Entscheidungskette

Originaltitel: Measurement-/SQLite-Storage-Lifecycle. Exakter Originalabschnitt B:05:L1439-1444; nachfolgende ältere Status-/Scope-Angaben sind historisch, aktuelle Entscheidung ausschließlich im ersten Statusabsatz dieser ID. Fachliche Anforderungen, Abnahmen und Beweisgrenzen gelten im jeweiligen weiterhin gültigen Scope.

- **Historischer Status (Originalangabe):** OPEN
- **Rolle:** Parent für die historischen S4/S5/S6/S7/S9-Stufen sowie Langzeitperformance und retention-aware Backfill.
- **Grundinvariante:** keine automatische Löschung/Kompression allein aufgrund vorhandener Settings. Jede destruktive Stufe benötigt Vorschau, Protection/Coverage, Restore und klare Provenienz.

### ZEC-BL-STORAGE-BACKFILL-001 – retention-aware Backfill/Rebuild

**Status:** `OPEN / PARTIAL`. Retention-aware Rebuild über V4/SQLite/Graph/Restore, absichtlich entfernte Daten nicht reaktivieren; vorhandenes V3-Ledger PURGED_BY_RETENTION erhalten.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L1480-1484; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L1480.

**Verbindliche Fachoriginal-Zielbindung:** B / `ZEC_GRAPH_BATCARE_V18_2_0_ACCEPTANCE_MATRIX_20261108.md` Zeilen 44. Vor betroffener Änderung den vollständigen einschlägigen Originalvertrag gemäß 00 lesen; ursprüngliche Scope-/Versions-/Test-/Feldstatus sind datiert. Aktueller Einzelstatus oben, fachliche Schutz- und Abnahmebedingungen im weiterhin gültigen Geltungsbereich; keine neue Sourcefreigabe.

#### Fachlicher Detailvertrag / ursprüngliche Entscheidungskette

Originaltitel: retention-aware Backfill/Rebuild. Exakter Originalabschnitt B:05:L1480-1484; nachfolgende ältere Status-/Scope-Angaben sind historisch, aktuelle Entscheidung ausschließlich im ersten Statusabsatz dieser ID. Fachliche Anforderungen, Abnahmen und Beweisgrenzen gelten im jeweiligen weiterhin gültigen Scope.

- **Historischer Status (Originalangabe):** OPEN; `implementation_state=partial`.
- **Normative Invariante:** Daten, die absichtlich durch Retention entfernt wurden, dürfen durch späteres Backfill nicht stillschweigend wieder permanent hergestellt werden.
- Graph Core V3 besitzt hierfür bereits Retention-Ledger/`PURGED_BY_RETENTION` und Reapply beim Rebuild. Der Vertrag muss über V4/SQLite/Graph/Restore hinweg konsistent werden.

### ZEC-BL-STORAGE-GRAPH-001 – automatische Graph-Retention entscheiden

**Status:** `DEFERRED / SPEC_NEEDED`. Automatische Graph-Retention/Scheduler/VACUUM erst fachlicher Speicher-/Highres-/Minuten-/Coverage-/Rebuildvertrag.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L1485-1489; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L1485,2144.

#### Fachlicher Detailvertrag / ursprüngliche Entscheidungskette

Originaltitel: automatische Graph-Retention entscheiden. Exakter Originalabschnitt B:05:L1485-1489; nachfolgende ältere Status-/Scope-Angaben sind historisch, aktuelle Entscheidung ausschließlich im ersten Statusabsatz dieser ID. Fachliche Anforderungen, Abnahmen und Beweisgrenzen gelten im jeweiligen weiterhin gültigen Scope.

- **Historischer Status (Originalangabe):** SPEC_NEEDED / DEFERRED.
- V14 implementierte Retention-Ledger-Semantik, aber ausdrücklich keine automatische Retentiondauer, keinen Scheduler und keine automatische VACUUM-Policy.
- Vor jeder Automatisierung müssen Highres-/1-Minuten-Langzeitbedarf, Speicherbudget, Coverage und Rebuildverhalten fachlich festgelegt werden.

### ZEC-BL-STORAGE-PERF-001 – SQLite-/Storage-Langzeitverhalten

**Status:** `OPEN_OBSERVATION`. Langzeit-Wachstum/Locking/Performance/Retention/Backfill und seltene Langläufer, kurze Snapshots kein Beweis.

**Explizit erhaltener Altseitenbefund (B:05:L626, 11.11.2026):** Der damalige unveränderte `/graph`-Statusbuilder konnte beim Lesen des Betriebsjournals SQLite-WAL-Dateiheader verändern; die neuen Care-/V3-GETs blieben in der geprüften Fixture byteidentisch. Unter diesem bestehenden offenen Storage-Beobachtungspunkt bei einschlägiger Arbeit source-/fixturegebunden gegen den aktuellen Stand prüfen, einschließlich Locking, Read-only-Semantik und Seiteneffekten. Kein aktuell erneut nachgewiesener Defekt, keine eigenständige Produktfreigabe, keine Wiedereröffnung damaliger Release-HOLDs. Originalbericht `docs/releases/v18.2.0/CP13_REAL_API_BROWSER_CONTRACT_20261111.md` als historisch zitierte Provenienz.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L626,1490-1493; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L1490.

**Verbindliche Fachoriginal-Zielbindung:** B / `ZEC_GRAPH_BATCARE_V18_2_0_ACCEPTANCE_MATRIX_20261108.md` Zeilen 44. Vor betroffener Änderung den vollständigen einschlägigen Originalvertrag gemäß 00 lesen; ursprüngliche Scope-/Versions-/Test-/Feldstatus sind datiert. Aktueller Einzelstatus oben, fachliche Schutz- und Abnahmebedingungen im weiterhin gültigen Geltungsbereich; keine neue Sourcefreigabe.

#### Fachlicher Detailvertrag / ursprüngliche Entscheidungskette

Originaltitel: SQLite-/Storage-Langzeitverhalten. Exakter Originalabschnitt B:05:L1490-1493; nachfolgende ältere Status-/Scope-Angaben sind historisch, aktuelle Entscheidung ausschließlich im ersten Statusabsatz dieser ID. Fachliche Anforderungen, Abnahmen und Beweisgrenzen gelten im jeweiligen weiterhin gültigen Scope.

- **Historischer Status (Originalangabe):** OPEN / observation.
- Langzeitperformance, Größenwachstum, Retention/Backfill und seltene Langläuferepisoden evidenzbasiert beobachten. Kurze Feldsnapshots sind kein Langzeitnachweis.

### ZEC-BL-STORAGE-S4-001 – S4 SQLite-Pfad & report_only

**Status:** `OPEN / PARTIAL`. SQLite-Pfad/report_only vollständig gegen reale Pfade/Inventory/Longrun und Controllerentkopplung abschließen, vor S5.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L1445-1449; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L1398,1445.

#### Fachlicher Detailvertrag / ursprüngliche Entscheidungskette

Originaltitel: S4 SQLite-Pfad & report_only. Exakter Originalabschnitt B:05:L1445-1449; nachfolgende ältere Status-/Scope-Angaben sind historisch, aktuelle Entscheidung ausschließlich im ersten Statusabsatz dieser ID. Fachliche Anforderungen, Abnahmen und Beweisgrenzen gelten im jeweiligen weiterhin gültigen Scope.

- **Historischer Status (Originalangabe):** OPEN; `implementation_state=partial`.
- SQLite ist produktive Messdatenbasis; Pfad-/Writer-/Graphfunktionen existieren. Maintenance-Settings sind vorhanden, aber der historische S4-Lifecycle ist nicht als vollständig geschlossener Maintenancevertrag nachgewiesen.
- Vor S5 ist S4 gegen reale V16-Datenbankpfade, Status-Snapshot, Inventory/Long-run und Schutz gegen Controller-Blockierung abzuschließen.

### ZEC-BL-STORAGE-S5-001 – S5 SQLite-Enforce

**Status:** `OPEN / NOT_IMPLEMENTED`. SQLite-Enforce mit Retention/Backfill/Online-Locking/Crash/Vacuum/Restore; keine automatische Destruktion aus bloßer Registry.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L1450-1455; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L1399,1450.

#### Fachlicher Detailvertrag / ursprüngliche Entscheidungskette

Originaltitel: S5 SQLite-Enforce. Exakter Originalabschnitt B:05:L1450-1455; nachfolgende ältere Status-/Scope-Angaben sind historisch, aktuelle Entscheidung ausschließlich im ersten Statusabsatz dieser ID. Fachliche Anforderungen, Abnahmen und Beweisgrenzen gelten im jeweiligen weiterhin gültigen Scope.

- **Historischer Status (Originalangabe):** OPEN; `implementation_state=none/placeholder settings`.
- **Recoverybeleg:** OpenAI-Export definiert S5 eindeutig als `SQLite-Enforce`.
- V16 besitzt `MEASUREMENT_DB_MAINTENANCE_MODE` und Retention-Settings/Validation, aber keinen produktiven Retention-Enforcer.
- Muss Retention/Backfill, Online-Betrieb, DB-Locking, Crashsicherheit, Vacuum-/Compaction-Strategie und Restore berücksichtigen.

### ZEC-BL-STORAGE-S6-001 – S6 V4-Schutz, Katalog & Sicherheitsdialog

**Status:** `OPEN / PARTIAL`. V4 Schutz/Katalog/Sicherheitsdialog, aktive Dateien/Incident-/Forensic-/Simulation-Coverage/Schutzzeiträume, manipulations- und crashsicher.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L1456-1460; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L1400,1456.

#### Fachlicher Detailvertrag / ursprüngliche Entscheidungskette

Originaltitel: S6 V4-Schutz, Katalog & Sicherheitsdialog. Exakter Originalabschnitt B:05:L1456-1460; nachfolgende ältere Status-/Scope-Angaben sind historisch, aktuelle Entscheidung ausschließlich im ersten Statusabsatz dieser ID. Fachliche Anforderungen, Abnahmen und Beweisgrenzen gelten im jeweiligen weiterhin gültigen Scope.

- **Historischer Status (Originalangabe):** OPEN; `implementation_state=partial`.
- Teile der Katalog-/Coverage-/Validation-Infrastruktur existieren. Vor einer Lösch-/Kompressionsstufe muss ein vollständiger, manipulations- und crashsicherer Bestandsschutz nachgewiesen werden.
- Protection muss u. a. aktive Datei, Incident-/Forensic-/Simulation-Coverage und explizite Schutzzeiträume respektieren.

### ZEC-BL-STORAGE-S7-001 – S7 V4 `compress_only` & Restore

**Status:** `OPEN`. V4 compress_only, streaming tmp gzip fsync, Dekompression/SHA/CRC/EOF, atomare Manifestumschaltung erst dann Original löschen; alle Consumer .csv/.gz, Betriebsereignis-Lifecycle.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L1461-1466; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L1401,1461.

#### Fachlicher Detailvertrag / ursprüngliche Entscheidungskette

Originaltitel: S7 V4 `compress_only` & Restore. Exakter Originalabschnitt B:05:L1461-1466; nachfolgende ältere Status-/Scope-Angaben sind historisch, aktuelle Entscheidung ausschließlich im ersten Statusabsatz dieser ID. Fachliche Anforderungen, Abnahmen und Beweisgrenzen gelten im jeweiligen weiterhin gültigen Scope.

- **Historischer Status (Originalangabe):** OPEN.
- Historischer Vertrag: geschlossene `.csv` streamingbasiert komprimieren, temporäres `.csv.gz.tmp`, Flush/fsync, vollständige Dekompressions-/SHA256-/gzip-CRC/EOF-Verifikation, atomisches Rename, Manifestumschaltung, Original erst ganz am Ende löschen.
- Toolchain muss `.csv` und `.csv.gz` transparent lesen: Analyse/Replay, Backfill, Import, Diagnosepakete und relevante Branchanalyse.
- Runtime-/Betriebsereignisse benötigen einen konsistenten Rotation-/gzip-Lifecycle; deren relevante Evidenz darf nicht früher verschwinden als zugehörige Measurements.

### ZEC-BL-STORAGE-S9-001 – S9 V4-Retention Enforce

**Status:** `OPEN / NACHGELAGERT`. V4-Retention-Enforce erst S6/S7 und realer Restore/Protection/Coverage plus explizite Freigabe, aktive/geschützte Dateien ausnehmen.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L1475-1479; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L1403,1475.

#### Fachlicher Detailvertrag / ursprüngliche Entscheidungskette

Originaltitel: S9 V4-Retention Enforce. Exakter Originalabschnitt B:05:L1475-1479; nachfolgende ältere Status-/Scope-Angaben sind historisch, aktuelle Entscheidung ausschließlich im ersten Statusabsatz dieser ID. Fachliche Anforderungen, Abnahmen und Beweisgrenzen gelten im jeweiligen weiterhin gültigen Scope.

- **Historischer Status (Originalangabe):** OPEN, absichtlich nachgelagert.
- Erst nach S6/S7, real verifiziertem Restore, Coverage-/Protection-Gates und expliziter Freigabe destruktiv aktivieren.
- Retention nach Alter/Gesamtgröße muss aktive/geschützte Dateien ausnehmen und fail-closed arbeiten.

### ZEC-BL-UI-CHARTJS-VENDOR-001 – dauerhaft lokale Graphbibliothek

**Status:** `IMPLEMENTED / ONGOING_VENDOR_GATE`. 4.6.1 lokal UMD, Hash/Lizenz, keine CDN/Autoaktualisierung, reale Browser-/Responsive-/Fehler-/Securityprüfung je Release und Anlass; Pi-Ressourcenbelege separat.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L2216-2238; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L473,487,2216,2225,2232.

### ZEC-BL-UI-GRAPH-CARE-LANE-001 – Battery-Care-Panel in Graph-Lane-Layout integrieren

**Status:** `IMPLEMENTED_V18_3_WP1 / TECHNICAL_EVIDENCE`. Care Lane in bestehender Lane-Persistenz, fünf Views/alte Präferenzen/No-Care/Mobil, keine neue globale Defaultänderung; natürliche Browsernutzung getrennt.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L229,385-391; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L229,385.

### ZEC-BL-UI-GRAPH-TOOLBAR-STATUS-001 – Graph-Statusleiste schneidet Texte ab

**Status:** `IMPLEMENTED_V18_3_WP1 / TECHNICAL_EVIDENCE`. Lesbare Status-/Fortschritts-/Zeitraumlabels mit Umbruch/Accessibility, keine überdeckten Kernsignale; reale spezifische Browserbeobachtung nicht pauschal behauptet.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L229,361-366; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L229,361.

### ZEC-BL-UI-GRID-COLOR-CONSISTENCY-001 – Netzleistungsfarben / Quellenstatus / 1-s-3-s-Parität

**Status:** `TECHNICAL_RELEASED_V18_1_1 / FIELD_NEUTRAL_UI_SMOKE_PASS`. Einheitliche ±50-W-Netzfarben und 1s/3s Parität, reale +8W neutral; stale/negative/positive Grenzen getrennt, kein Steuerpfadchange.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L603,722-728,2207; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L603,610,722,2207,2214.

### ZEC-BL-UI-GRID-FOOTER-001 – Provider-/Freshness-Footer sichtbar, 5/15/60 min, Kompaktheit separat, keine Cropping-Regression

**Status:** `IMPLEMENTED / FIELD_VISUAL_PARTIAL`. Provider-/Freshness-Footer sichtbar, 5/15/60 min, Kompaktheit separat, keine Cropping-Regression.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L1210,1250; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L1210,1250.

### ZEC-BL-UI-GRID-MINICHART-001 – Netzleistungs-Minigraph: Aktualisierungsfrequenz sichtbar machen (NEU 20.10.2026)

**Status:** `IMPLEMENTED / REGRESSION_PROTECTED / OPTIONAL_1HZ_SERIES_SEPARATE`. 1s Live vs 3s Verlauf, 5/15 Roh/60 Minutenwerte, echter letzter Punkt, keine bloß schnellere Abfrage als 1Hz Sensorprobe ausgeben; optional echte 1Hz Historie nur gesondertes Konzept.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L1210,1249,1288-1297; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L1210,1249,1274,1288,1290,1292.

### ZEC-BL-UI-NIGHT-RESERVE-LABEL-001 – Nachtreserve ausdrücklich vom Care-R getrennt, nur Darstellung

**Status:** `IMPLEMENTED / GENERAL_FIELD_V18_0_1`. Nachtreserve ausdrücklich vom Care-R getrennt, nur Darstellung.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L829,845,918; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L829,845,918.

### ZEC-BL-UI-RPI-THROTTLE-STATUS-001 – historische Raspberry-Pi-Throttleflags nicht als aktuelle Ressourcenwarnung

**Status:** `TECHNICAL_RELEASED_V18_1_1 / TARGETED_REAL_UI_SMOKE_PASS`. Aktuelle Pi Flags 0–3 getrennt von Historie 16–19, alte 0x50000 kein aktueller Alarm; Ressourcengrenzen/Stale und UI-Regression erhalten.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L602,715-721,2206; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L602,610,715,2206,2214.

### ZEC-BL-UI-SETTINGS-001 – Settings-Webmodell unterdrückt aktuelle produktive Releasefelder

**Status:** `CLOSED / REAL_FIELD_PASS`. Registryoperative Felder vollständig exponieren, keine unterdrückten produktiven Sections, echte Validation und Oberfläche.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L1719-1730; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L927,1719,1908,1918,1924,1936.

#### Fachlicher Detailvertrag / ursprüngliche Entscheidungskette

Originaltitel: Settings-Webmodell unterdrückt aktuelle produktive Releasefelder. Exakter Originalabschnitt B:05:L1719-1730; nachfolgende ältere Status-/Scope-Angaben sind historisch, aktuelle Entscheidung ausschließlich im ersten Statusabsatz dieser ID. Fachliche Anforderungen, Abnahmen und Beweisgrenzen gelten im jeweiligen weiterhin gültigen Scope.

- **Historischer Status (Originalangabe):** CLOSED / REAL_FIELD_PASS; `implementation_state=implemented`; Release `V16.2.4 / v16.2.4-20260921`.
- **Realer Fund 21.09.2026:** Nach erfolgreichem V16.2.3-Update fehlten `SECOND_BATTERY_CAPACITY_WH` und `SECOND_BATTERY_MAX_DISCHARGE_POWER_W` auf der realen Settings-Webseite. Bei der Sourceverifikation wurde zusätzlich bestätigt, dass auch der produktive Aktivierungsschalter `SECOND_BATTERY_INTEGRATION_ENABLED` vom selben historischen S1/RC19-Filter betroffen war.
- **Root Cause:** Provenienzmetadaten `release_stage`/`origin` wurden fälschlich als Produkt-Surface-Autorität verwendet.
- **Umsetzung V16.2.4:** `SettingsRegistry` trennt explizit `SurfaceState` (`operational`/`target_only`) und Hardware-/Konfigurations-`Applicability`. `settings_model.py` und First-Install-Persistenz verwenden dieselbe zentrale operative Surface-Autorität. Nichtlegacy-Settings müssen explizit klassifiziert sein; unbekannte aktive/visible Kandidaten schlagen fail-closed fehl.
- **Hardwarevariabilität:** `SECOND_BATTERY_INTEGRATION_ENABLED` bleibt als operativer Einstieg unabhängig vom aktuellen Primärspeicherzustand erreichbar. Untergeordnete Primärspeicherfelder sind produktiv freigegeben, werden aber abhängig vom aktuellen Browser-Draft der Integration sichtbar. Die Topologie kann 1 oder 2 Zendure-Entities ausweisen; daraus entstehen ausdrücklich keine zweite Zendure-Commandkonfiguration und keine Freigabe von `ZEC-BL-MULTI-001`.
- **Negativvertrag:** spätere S3/S4/S6/S7-Zielsettings bleiben `target_only` und dürfen auch bei passender Hardware nicht produktiv exponiert werden.
- **Feldtool-Lücke geschlossen:** Die V16.2.4-Feldabnahme prüft live `/settings/model`, die drei erwarteten Primärspeicher-Controls, deren Surface-/Applicability-Vertrag sowie Negativproben für target-only Settings.
- **Safety:** keine Regler-, Command-, Safety- oder Recoveryänderung; `controller_logic.py` bleibt byteidentisch.
- **Realer Exit 22.09.2026:** konsolidierter V16.2.4-Feldlauf PASS; `primary_storage_settings_surface=PASS`; `SECOND_BATTERY_INTEGRATION_ENABLED`, `SECOND_BATTERY_CAPACITY_WH` und `SECOND_BATTERY_MAX_DISCHARGE_POWER_W` jeweils real `available=True`, `editable=True`, `applicable=True`, `surface_state=operational`. Manuelle UI-Prüfung bestätigte Kapazitätsvalidation und die daraus resultierende kWh-/Maximalleistungsanzeige auf der Sunny-Island-Karte. Damit CLOSED / REAL_FIELD_PASS.

### ZEC-BL-UI-SETTINGS-HELP-001 – erneuter verbindlicher Feldqualitätsbefund

**Status:** `IMPLEMENTED_V17_1_3 / GENERAL_FIELD_PASS / CONTINUOUS_QUALITY`. 190/74 damals, vollständige verständliche aktuelle Hilfe, Zweck/Option/Wirksamkeit/Nichtwirkung/Vorrang/Fachbegriffe, echte Consumer, alle Meta-Labels; keine Behauptung manueller Satz-für-Satz-Abnahme, neue UX-Funde wiedereröffnungsfähig.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L1145,1182-1192,1216-1223; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L202,1145,1158,1170,1186,1216,1248.

### ZEC-BL-UI-SETTINGS-LOAD-ROBUST-001 – Validiertes Schema, begrenzter Retry, verständlicher Ladefehler, kein leeres Speichern, Draft schützen

**Status:** `IMPLEMENTED / GENERAL_FIELD_V18_0_1`. Validiertes Schema, begrenzter Retry, verständlicher Ladefehler, kein leeres Speichern, Draft schützen; keine pauschale Naturwiederholung.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L829,840,913; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L829,840,913,927,949.

### ZEC-BL-UI-SETTINGS-MOBILE-001 – Mobile Settings ohne horizontalen Content-Overflow

**Status:** `HISTORICAL_CLOSED / V18_3_APPROVED_LAYOUT_FIX`. V16.2.5 Realfeld PASS; genehmigte CP238 mobile Header/Savebar/Grid/Overflow-Korrektur, Browserersatzbelege nach V1.1, kein behaupteter nativer Safari-/Assistenztechniktest.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L1731-1740,2257; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L202,1731,1932,1948,2257.

#### Fachlicher Detailvertrag / ursprüngliche Entscheidungskette

Originaltitel: Mobile Settings ohne horizontalen Content-Overflow. Exakter Originalabschnitt B:05:L1731-1740; nachfolgende ältere Status-/Scope-Angaben sind historisch, aktuelle Entscheidung ausschließlich im ersten Statusabsatz dieser ID. Fachliche Anforderungen, Abnahmen und Beweisgrenzen gelten im jeweiligen weiterhin gültigen Scope.

- **Historischer Status (Originalangabe):** CLOSED / REAL_FIELD_PASS; `implementation_state=implemented`; `technical_state=TECHNICAL_BUILD_PASS`; Release `V16.2.5 / v16.2.5-20260922`.
- **Implementierungsstand 22.09.2026:** responsiver Viewport-/Intrinsic-Width-Vertrag umgesetzt; Input/Einheit stapeln auf kleinen Viewports, lange Keys/Fehler/Meta-Pills brechen, Pinch-Zoom bleibt zulässig aber nicht erforderlich. Fokussierte UI-/Diagnose-Regression und vollständige Build-/Fresh-extract-Gates PASS.
- **Reale Feldabnahme 22.09.2026:** auf realem iPhone im Expertenmodus geprüft. Input, Einheit, langer technischer Key, Validierungsfehler, Meta-Pills, Standard/Experte-Umschalter und die feste Änderungsleiste bleiben innerhalb des nutzbaren Settings-Viewports erreichbar; der gezeigte absichtlich ungültige Draftwert wird vollständig und ohne horizontal abgeschnittenen Content dargestellt. Kein Commit des Testwerts.
- **Realer Fund 22.09.2026:** Auf dem iPhone laufen Settings-Controls, Einheit, Validierungsbox und teilweise der Standard/Experte-Umschalter rechts über den Viewport hinaus. Die Seite ist absichtlich nicht horizontal scrollbar; dadurch wird Inhalt abgeschnitten und ist nicht erreichbar.
- **Root-Cause-Richtung:** der mobile Scrollcontainer ist auf vertikale Interaktion begrenzt (`overflow-x:hidden` / vertikaler Touch-Pfad), während einzelne Settings-Layoutzeilen eine Mindest-/Intrinsic-Breite oberhalb des Viewports behalten.
- **Zielvertrag V16.2.5:** Settings-Content muss bei 320/375/390/430 CSS-Pixel vollständig innerhalb des Viewports bleiben; horizontales Scrollen oder Pinch-Zoom sind kein Ersatz für responsives Layout. Lange Keys, Fehlermeldungen, Einheiten, Meta-Pills und Standard/Experte-Umschalter müssen umbrechen bzw. in eine mobile Layoutvariante wechseln. `scrollWidth <= clientWidth` ist als Regression-Gate abzudecken.
- **Abgrenzung:** keine Settings-Semantik-, Validation-, Persistenz- oder Regleränderung.

### ZEC-BL-UI-SETTINGS-SECTION-NAV-001 – Sticky sichtbare Registry-Rubriken, Scrollowner/Offset/Focus/A11y, Draft-/Save-/Search-/Expert-Parität

**Status:** `IMPLEMENTED_V18_3_WP1 / TECHNICAL_EVIDENCE`. Sticky sichtbare Registry-Rubriken, Scrollowner/Offset/Focus/A11y, Draft-/Save-/Search-/Expert-Parität; CP238 Offlineprüfungen, keine blanket native UX-Feldabnahme.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L200-206,2257; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L168,200,202,237,2257.

### ZEC-BL-UI-SOC-CARE-TOOLTIP-001 – genehmigtes G01/G02, G03 ausdrücklich zurückgestellt (Fortschreibung bestehender ID)

**Status:** `IMPLEMENTED_G01_G02 / G03_DEFERRED_UNCHANGED`. Kompakter historischer Tooltip, dynamische Namen, unbekannte Grenzen —, Nachtreserve; D1 desktop/M1 mobil; Marker nicht clustern, optionale G03-Variante nur neue Genehmigung.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L764-770,2210; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L399,606,740,764,804,2210.

**Verbindliche Fachoriginal-Zielbindung:** B / `ZEC_GRAPH_BATCARE_V18_2_0_FACHSPEZIFIKATION_20261108.md` Zeilen 115–120; B / `ZEC_GRAPH_BATCARE_V18_2_0_SOURCE_IMPACT_MAP_20261108.md` Zeilen 1–31; B / `ZEC_GRAPH_BATCARE_V18_2_0_ACCEPTANCE_MATRIX_20261108.md` Zeilen 39. Vor betroffener Änderung den vollständigen einschlägigen Originalvertrag gemäß 00 lesen; ursprüngliche Scope-/Versions-/Test-/Feldstatus sind datiert. Aktueller Einzelstatus oben, fachliche Schutz- und Abnahmebedingungen im weiterhin gültigen Geltungsbereich; keine neue Sourcefreigabe.

### ZEC-BL-UI-SOC-DAY-LOADING-001 – neuer G04-Ladeindikator

**Status:** `IMPLEMENTED_G04 / REGRESSION_PROTECTED`. Spinner Initial/Datumswechsel, Hintergrund ohne Flackern/Verdrängung, Cache/Abort/Timeout, keine Hardwarepolls.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L741,771-775; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L741,771.

### ZEC-BL-UI-SOC-DAY-PRIMARY-LIMITS-001 – Primärspeicher-Grenzen im Tagesgraph historisch korrekt versorgen

**Status:** `IMPLEMENTED_V18_3_WP3 / TECHNICAL_EVIDENCE`. Historische Primärgrenzen sample-/config-/devicegebunden, NULL unknown, keine rückdatierten heutigen 25/100, read-only History, bestehende Floor-/Graph-Contracts erhalten.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L226,392-398; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L226,392.

### ZEC-BL-UI-STATUS-002 – V16.2.0 Status-/SOC-Day-/Mobile-Settings-Härtung

**Status:** `CLOSED / REAL_FIELD_PASS`. V16.2.0 Status/SOC-Day/Mobile-Härtung; bestehende Karten/UI-Verträge weiter regressionsgeschützt.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L1701-1709; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L1701.

#### Fachlicher Detailvertrag / ursprüngliche Entscheidungskette

Originaltitel: V16.2.0 Status-/SOC-Day-/Mobile-Settings-Härtung. Exakter Originalabschnitt B:05:L1701-1709; nachfolgende ältere Status-/Scope-Angaben sind historisch, aktuelle Entscheidung ausschließlich im ersten Statusabsatz dieser ID. Fachliche Anforderungen, Abnahmen und Beweisgrenzen gelten im jeweiligen weiterhin gültigen Scope.

- **Historischer Status (Originalangabe):** CLOSED / REAL_FIELD_PASS; `implementation_state=implemented`; Release `V16.2.0 / v16.2.0-20260920`.
- **Provenienz:** reale V16.1.0-Nutzung / Nutzerbefunde vom 20.09.2026.
- **Scope:** Primärspeicher-SOC-Ring-Layout; Tageswechsel-sicherer SOC-Day-Cache; „Jetzt“-Markierung nur am aktuellen Tag; mobile Settings-Suche mit erreichbarer Commit-Leiste; richtungsabhängige Restenergie und Leistungsbalken für beide Speicher; optionale Primärspeicher-Fallbackwerte für Kapazität und maximale Entladeleistung.
- **Safety:** reine UI-/Diagnose-/Settings-Metadaten-Erweiterung; `controller_logic.py` bleibt byteidentisch; neue Primärspeicherwerte besitzen keine Reglerwirkung.
- **Technischer Exit:** vollständige Regression `1098 Tests + 698 Subtests PASS`, identischer Lauf mit `ResourceWarning=error`, Browser-/Compile-/Deployment-/Datenblatt-/Fresh-extract-Gates PASS.
- **Realer Exit 20.09.2026:** Update V16.1.0 → V16.2.0 erfolgreich; Installer `ready=true`; konsolidierte read-only Feldabnahme insgesamt PASS mit allen 26 ausgewiesenen Checks PASS, einschließlich Releaseidentität, Controller-Readiness, Graph-/SOC-Day-/Settings-Verträgen, Installationsreport, Rollback-Backup und Performance-Budgets.

### ZEC-BL-UI-STATUS-003 – Speicherstatuskarten-Konsolidierung und reale Layout-Completion

**Status:** `HISTORICAL_IMPLEMENTED / V18_3_ROW_HEIGHT_FIX / OPEN_NEW_MOBILE_REGRESSION`. Warnchip/Desktop-Popover/Mobile-Detail und alte Realbelege geschützt; neuer gleichhoher Desktopreihe-Teilaspekt sourceimplementiert, keine Clipping-/Blankraumlösung oder blanket Feld-PASS; Einzelgenehmigungen erhalten.

**06.12.2026 – neue reale mobile Regression E05:** Chip „Sollwertwirkung prüfen“ rechts im Zendure-Kartenkopf abgeschnitten. CP288-Kandidaten für Ursachenprüfung: `status_page_v2.py` 415, `static/status_v2.css` 81–84/220–224 (max-width/nowrap/overflow und flex actions), `static/status_v2.js` dynamischer Warning-Label-/Popoverpfad. Keine Browserreproduktion in diesem Schritt. F06-U2: Warnzustand und verständlicher vollständiger Kurztext bei 320/375/390/430 px, mehrere Warnungen, lange deutsche Texte, Touch/Keyboard/focus, keine verdeckte aktive Warnung, keine pauschale Kartenverkleinerung oder Regression der Desktopgleichhöhe/Minigraph-/Details. Vorschlag: isoliert mit nächstem Release bündeln; Source-Scopeentscheidung steht noch aus. Globales Warnungs-Popup separat unter UI-STATUS-EXPERT-001 F06-U1; historische PASS-Evidenz bleibt datiert gültig.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L194-199,299,1741-1753; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L194,210,275,299,798,1146,1159,1172,1369,1379,1741,1914,1924,1936,1950,1973,1982.

#### Fachlicher Detailvertrag / ursprüngliche Entscheidungskette

Originaltitel: Speicherstatuskarten-Konsolidierung und reale Layout-Completion. Exakter Originalabschnitt B:05:L1741-1753; nachfolgende ältere Status-/Scope-Angaben sind historisch, aktuelle Entscheidung ausschließlich im ersten Statusabsatz dieser ID. Fachliche Anforderungen, Abnahmen und Beweisgrenzen gelten im jeweiligen weiterhin gültigen Scope.

- **Historischer Status (Originalangabe):** OPEN / REAL_FIELD_PASS_WITH_UI_FOLLOWUP; `implementation_state=implemented_v16_2_5_plus_followup`; `technical_state=TECHNICAL_BUILD_PASS`; Releasebasis `V16.2.5 / v16.2.5-20260922`.
- **Standardkartenvertrag:** große signierte Istleistung ohne zusätzliche Richtungsbeschriftung; einteiliger Leistungsbalken Laden grün links→rechts / Entladen orange rechts→links; W/kW relativ zur belastbaren Maximalleistung ohne Prozentlabel; `Ladegrenze`/`Entladegrenze`; `Noch ladbar`/`Noch entladbar` als SOC-Prozentpunkte plus kWh nur bei belastbarer Kapazität.
- **Kapazitätspriorität:** reale/source-seitige usable/effective Kapazität → belastbare Geräte-/Templatekapazität → manueller Fallback → keine kWh. Keine scheinpräzisen Ersatzwerte.
- **V16.2.5 real bestätigt:** Desktop und reales iPhone zeigen keine Footer-/Content-Überdeckung; `Noch ladbar` steht lesbar in der rechten Detailspalte, Leistungsbeschriftung/-balken bleiben lesbar. Eine reale aktive `HIGH_SOC_CHARGE_LIMITED`-/Ladeannahme-Warnung wurde am 22.09.2026 sowohl eingeklappt als auch ausgeklappt beobachtet: Warnung bleibt sichtbar, Details sind lesbar und auf-/zuklappbar, regulärer Inhalt wird nicht überdeckt.
- **Neues reales UX-Finding 22.09.2026:** Bereits die eingeklappte V16.2.5-Warnungsbox vergrößert die Speicherkarte und dadurch die gesamte obere Kartenreihe deutlich. Das widerspricht dem erreichten Ziel hoher vertikaler Informationsdichte, obwohl die funktionale Warnungs-Evidenz selbst PASS ist.
- **Freigegebener Follow-up-Vertrag:** aktiver Warnzustand höhenneutral als Warning-Chip im vorhandenen Kartenkopf, vorzugsweise mit fachlicher Kurzbezeichnung (`Begrenzt`, `Ladeannahme` o. ä.); bei mehreren aktiven Warnungen aggregierter Hinweis/Anzahl. Details werden außerhalb des normalen Kartenflows geöffnet: Desktop als an der Karte verankertes nicht-layoutverschiebendes Popover, mobil als touch-taugliches Bottom-Sheet bzw. kompaktes Modal. Schließen der Details darf die aktive Warnung nicht verbergen. Hover allein reicht nicht; Touch/Tastatur müssen funktionieren. Keine schwebende Box darf regulären Karteninhalt verdecken.
- **Sequencing-/Releaseentscheidung:** Für diesen Follow-up wird kein eigener Hotfix-Zyklus erzwungen. Er ist verbindlicher isolierter Frontend-Subscope des nächsten ohnehin anstehenden Releases und blockiert die Fast-Capture-vs.-Adaptive-Entscheidung nicht.
- **Expert-Slice:** der V16.2.4-Primärspeicher-Slice `Strategie & Diagnose` bleibt erhalten; der vollständige kartenübergreifende Expertenmodus bleibt unter `ZEC-BL-UI-STATUS-EXPERT-001` offen.
- **Safety:** reine UI-/Diagnosedarstellung; keine Regler-, Command-, Safety- oder Recoveryänderung; bis zu einem Controllerrelease-spezifisch anders freigegebenen Scope bleibt die bestehende Reglersemantik unberührt.
- **Follow-up-Exit:** eingeklappte aktive Warnung erzeugt keine zusätzliche Karten-/Gridhöhe; geöffnete Details verschieben das Seitenlayout nicht; Warnexistenz bleibt permanent sichtbar; Desktop/Mobile/Keyboard/Touch und Mehrfachwarnungsfall regressionsgetestet.

### ZEC-BL-UI-STATUS-COMPACT-001 – Kompaktheit der Statusseite ohne Informationsverlust

**Status:** `IMPLEMENTED_V17_1_3 / GENERAL_FIELD_PASS`. Knapper Mini-Footer, Informationsdichte ohne Clipping, 103px damalige visuelle Basis, vollständige Freshness, responsive Geometrie; neue Regression eigenständig.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L1146,1159,1193-1200; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L1146,1159,1171,1193,1210.

### ZEC-BL-UI-STATUS-EXPERT-001 – vollständiger Statusseiten-Experten-/Diagnosemodus

**Status:** `OPEN / PARTIAL / C1_D_SLICE_IMPLEMENTED`. Expert Superset kartenübergreifend, keine extra Hardware-I/O/Secrets; aktueller C1-D unterscheidet Broker, kritische MQTT-Freshness, HTTP, Readback, Commandtransport/Wirkung, recovery; gesamte Completion offen, kein automatisches SetConfig.

**06.12.2026 – reale Warnungs-/Diagnosebefunde:** E06/E07 globales Warnungs-Popup links außerhalb des iPhone-Viewports, Satzanfänge abgeschnitten. CP288 `static/status_v2.css` 74–75 `.zec-system-menu` absolut rechts verankert mit min-width 270 px, Kandidat für responsive Ursachenprüfung; nicht mit bereits mobilem Karten-Detailpanel verwechseln. F06-U1: ein-/mehrfache Warnungen/Fehler, vollständige Satzanfänge, Viewportgrenzen/Umbruch/Scroll, 320/375/390/430 px sowie Desktop, Touch/Keyboard und Focus; keine Warnung verbergen, keine Änderung der Reglersemantik. C1-D bei OFF/OFF, unbekannter HA-Aktivierung, partieller Recovery und fehlenden Command-Properties differenzieren; verständliche separate Schutzfähigkeits-/Wirkungs-/Recoveryaussage. Manuelles Speichern lokaler MQTT-Konfiguration als beobachteter möglicher Geräte-Reboot, nicht harmloser Refresh; keine assistierte SetConfig-/Autoaktivierungsfreigabe, RPC-SetConfig-Reboot nicht nachgewiesen. UI-Regression im nächsten Release empfohlen, konkrete Sourcefreigabe ausstehend; Safety-Diagnosewechselwirkungen im freigegebenen Spezifikationsscope P0 berücksichtigen. Keine neue parallele Expertansicht.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L210,222,224,251,273,298,1774-1782; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L210,222,224,251,273,298,798,1389,1750,1774,1915,1924,1936,2241.

#### Fachlicher Detailvertrag / ursprüngliche Entscheidungskette

Originaltitel: vollständiger Statusseiten-Experten-/Diagnosemodus. Exakter Originalabschnitt B:05:L1774-1782; nachfolgende ältere Status-/Scope-Angaben sind historisch, aktuelle Entscheidung ausschließlich im ersten Statusabsatz dieser ID. Fachliche Anforderungen, Abnahmen und Beweisgrenzen gelten im jeweiligen weiterhin gültigen Scope.

- **Historischer Status (Originalangabe):** OPEN; `implementation_state=partial`; Roadmapposition nach V16.2.4 weiterhin nicht automatisch festgelegt.
- **V16.2.4-Stand:** `UI_MODE=standard|expert` steuert nun auf der Primärspeicherkarte einen echten sichtbaren Superset-Slice. Im Expertenmodus werden `Strategie & Diagnose` mit Harmonisierung, Harvest/Strategie, diagnostischem usable SOC und Quellenstatus kompakt gerendert; die Standardkarte bleibt unverändert schlank.
- **Vertrag:** Expert bleibt Superset von Standard. Kritische Warnungen und Standardinformationen verschwinden nicht; der Modus ändert niemals Regler-/Command-/Safety-Semantik und erzeugt keine neue externe I/O.
- **Weiter offen:** der kartenübergreifende Completion-Scope mit vertieftem Status-Snapshot, Freshness/Validity, Reason-/Limiter-/Sollwertpipeline, Command-Effect/Readback/Resync, Timing/Runtime, Events und kontextbezogenen Diagnosezugängen. Nur vorhandene belastbare Daten dürfen exponiert werden.
- **Interaktion/Privacy:** technische Details benötigen erkennbare responsive Zugänge; Hover allein reicht nicht. Secrets und rohe vertrauliche Konfiguration bleiben ausgeschlossen.
- **Exit des Gesamtpunkts:** `UI_MODE` wirkt nachweisbar kartenübergreifend; Expert ist vollständiges Superset; responsive/Accessibility-/Regressionstests decken beide Modi und Moduswechsel ab.

### ZEC-BL-UI-STATUS-LIVE-001 – quellenunabhängige sekündliche Statusaktualisierung (NEU 19.10.2026)

**Status:** `IMPLEMENTED / HOLD_PARTIAL_FIELD_PASS / OTHER_MODES_PENDING`. Sekündliche echte Quellenfrische unabhängig 3s Regelpfad; Browserpoll != Sensorprobe, stale honest, weitere Modi/Quellen/natürliche schnelle Wechsel nicht pauschal belegt.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L1283,1306-1311; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L1283,1306.

**Verbindliche Fachoriginal-Zielbindung:** B / `ZEC_S3_PRODUKTIONSSPEZIFIKATION_V17_0_2_FINAL_20261019.md` Zeilen 39–43. Vor betroffener Änderung den vollständigen einschlägigen Originalvertrag gemäß 00 lesen; ursprüngliche Scope-/Versions-/Test-/Feldstatus sind datiert. Aktueller Einzelstatus oben, fachliche Schutz- und Abnahmebedingungen im weiterhin gültigen Geltungsbereich; keine neue Sourcefreigabe.

### ZEC-BL-UI-STORAGE-CARD-PARITY-001 – genehmigter K01–K07-Kartenumfang (Fortschreibung bestehender ID)

**Status:** `IMPLEMENTED_K01_K07 / INDIVIDUAL_APPROVAL_ONGOING`. Gültige 0/fehlend —, ±30 gerundete UI-Toleranz, beide Restwerte unabhängig dauerhaft, Balken beide L→R, echte 100%+neutral voll, Primary display cap kein Volltrigger; jede sichtbare Änderung einzeln freigeben, abgelehnte Zusatztexte nicht übernehmen.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L739,753-763,796-803; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L196,739,753,796.

### ZEC-BL-UI-ZEC-UPTIME-001 – eigene ZEC-Laufzeit in Karte Systemressourcen

**Status:** `CLOSED / ALREADY_IMPLEMENTED / NO_FURTHER_DEVELOPMENT`. Controller-Laufzeit in Controller & Schnittstellen getrennt von Systemlaufzeit, source- und Nutzerbeleg 15.11.; A4 keine Neuentwicklung.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L296,367-373; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L233,261,296,367.

### ZEC-EV-DEP-001 – reale Clean-Fresh-/FIRST_INSTALL_SETUP-/Uninstaller-Abnahme

**Status:** `REAL_CLEAN_FRESH_NOT_RUN / ROUTINE_REQUIREMENT_SUPERSEDED_QA_V1_1`. Historischer deferred Real-Clean-Fresh/First-Setup/Uninstall/Restore-Risikobeleg bleibt; keine zusätzliche routine native Installation nach V1.1, automatisierte Pflichten und risikobasierte Eskalation bleiben, kein Produktivreset.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L1150,1163,1791-1796; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L1150,1163,1174,1209,1253,1791.

#### Fachlicher Detailvertrag / ursprüngliche Entscheidungskette

Originaltitel: reale Clean-Fresh-/FIRST_INSTALL_SETUP-/Uninstaller-Abnahme. Exakter Originalabschnitt B:05:L1791-1796; nachfolgende ältere Status-/Scope-Angaben sind historisch, aktuelle Entscheidung ausschließlich im ersten Statusabsatz dieser ID. Fachliche Anforderungen, Abnahmen und Beweisgrenzen gelten im jeweiligen weiterhin gültigen Scope.

- **Historischer Status (Originalangabe):** DEFERRED durch Nutzerentscheidung vom 19.09.2026.
- Risiko bewusst akzeptiert; weiterhin erforderlich, aber bis auf weiteres kein Entwicklungsblocker.
- Offener Realpfad: read-only Uninstaller-Preflight, User-Data-Backup/Fresh-Reset, CLEAN_FRESH_INSTALL, Fresh Install, FIRST_INSTALL_SETUP, erster Settings-Commit, Restart NORMAL, Feldabnahme, abschließender Reset/Restore.

### ZEC-EV-HOST-FREEZE-001 – Historischer externer Host-Freeze, Provenienz

**Status:** `HISTORICAL_EVIDENCE_GAP / NO_NEW_RELEASE_SCOPE`. 14-Minuten externer Host-Freeze alter Nicht-Scope, keine nachgewiesene aktuelle ZEC-Ursache; nur bei neuer Evidenz.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L1224-1225; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L1224.

### ZEC-EV-OFFGRID-001 – kontrollierter realer Offgrid-Feldtest

**Status:** `DEFERRED / EVIDENCE_PENDING`. Kontrollierter realer Offgrid-Verbraucher und getrennte Power-Semantik, keine Offgrid-Configänderung; tatsächlicher Natur-/Testbeleg fehlt.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L1665-1670; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L1665.

#### Fachlicher Detailvertrag / ursprüngliche Entscheidungskette

Originaltitel: kontrollierter realer Offgrid-Feldtest. Exakter Originalabschnitt B:05:L1665-1670; nachfolgende ältere Status-/Scope-Angaben sind historisch, aktuelle Entscheidung ausschließlich im ersten Statusabsatz dieser ID. Fachliche Anforderungen, Abnahmen und Beweisgrenzen gelten im jeweiligen weiterhin gültigen Scope.

- **Historischer Status (Originalangabe):** EVIDENCE_PENDING / DEFERRED.
- Die Power-Semantik trennt `gridOffPower` von Hausnetz-/Packfluss und ZEC verändert die Offgrid-Konfiguration nicht.
- Historisch ausdrücklich offen: ungefährlichen Verbraucher am Offgrid-Ausgang real testen und belegen, dass Offgrid-Last nicht als Hausnetzentladung, Cross-Charge oder fehlgeschlagene Neutralisierung interpretiert wird.

### ZEC-EV-PROC-SCOPE-001 – Unautorisierter UI-Sourcebeginn / Regelanwendungsfehler

**Status:** `PROCESS_INCIDENT_RECORDED / NO_NEW_GATE_APPROVED`. Unautorisierter Start CP01/02 21.10., Freeze/Checkpoint kein nachträglicher Scope-PASS; Ausführungsdisziplin, bestehende Freigabepflicht, keine neuen Mikrogates.

**Detail-/Abnahme-/Provenienzbindung:** B:05:L1201-1207; aktuelle Source/Tests CP288, reale Evidenz 07 soweit dort belegt. Weitere datierte Originalvorkommen: B:05:L1201.

## Historische S1–S9 und dauerhaft geschlossene/supersedierte Einträge

<!-- B:05:L1391-1406 -->
### 3.1 Historische S1–S9-Stufen – vollständige Reconciliation

| Stufe | historische Bedeutung | aktueller Ledgerstatus | Auflösung |
|---|---|---|---|
| S1 | Settings-Basis, UI und Legacy-Audit | CLOSED | in RC20/V12.11.x–V12.12.x produktiv umgesetzt; dauerhaft in der Closed-Historie erhalten |
| S2 | Primärspeicherintegration | CLOSED / SUPERSEDED BY V15 ARCHITECTURE | source-neutrale Primärspeicherintegration und direkte read-only Modbus-Anbindung in V15.0.0 schließen die alte S2-Kopplungslücke |
| S3 | Saison- und Tagesprofile | IMPLEMENTED / TECHNICAL_PASS / FIELD_EFFECT_PENDING; eigenständiger Scope | `ZEC-BL-CTRL-S3-001`; Adaptive-Umbrella-Anbindung vom 20.09.2026 historisch, ab 18.10.2026 in der Reihenfolge supersediert |
| S4 | SQLite-Pfad und `report_only` | OPEN / partial | `ZEC-BL-STORAGE-S4-001` |
| S5 | SQLite-Enforce | OPEN | `ZEC-BL-STORAGE-S5-001`; Bedeutung aus `conversations.json` wiederhergestellt |
| S6 | V4-Schutz, Katalog und Sicherheitsdialog | OPEN / partial | `ZEC-BL-STORAGE-S6-001` |
| S7 | V4 `compress_only` und Restore | OPEN | `ZEC-BL-STORAGE-S7-001` |
| S8 | Analyse- und Simulationspakete | PARTIAL / SPLIT | vorhandener Analysedienst ist produktiv; fehlende Graph-Übergabe `ZEC-BL-ANALYSIS-HANDOFF-001`, echte Simulation `ZEC-BL-SIM-001`, Szenarioeditor `ZEC-BL-SCENARIO-001` |
| S9 | V4-Retention Enforce | OPEN / nachgelagert | `ZEC-BL-STORAGE-S9-001` |

Damit ist keine historische S1–S9-Stufe mehr nur implizit oder unaufgelöst.

**Aktualisierung:** S3 ist implementiert (technische Abnahme; Naturwirkung separat); Status der übrigen Stufen siehe jeweilige stabile ID.

<!-- B:05:L1797-1865 -->
## 5. Dauerhaft geschlossene / supersedierte Entwicklungshistorie

Die folgenden Einträge bleiben bewusst im Master-Ledger. Die Liste ist auf die aus Release-Tree und Chat-Export belastbar recoverbaren größeren Schritte ausgerichtet.

| Ledger-ID | Release/Phase | Status | recoverbarer Abschlussinhalt |
|---|---|---|---|
| `ZEC-HIST-BASE-001` | frühe V12-Entwicklung | SUPERSEDED | lokale MQTT-/Zendure-Steuerung, frühe Shelly-/Graph-/Statusgrundlagen; in spätere Architektur überführt |
| `ZEC-HIST-MEAS-V3` | V12.9.x | SUPERSEDED | Measurement V3 als Diagnose-/Historienbasis; später durch V4 ersetzt |
| `ZEC-HIST-MEAS-V4` | V12.10/V12.13 | CLOSED | Measurement V4 als produktiver Diagnosevertrag; seit V12.13.0 V4-only Runtime, V3 nur offline/read-only |
| `ZEC-HIST-RC6` | V12.11.2-RC6 | CLOSED | UI-/Diagnose-Hotfix, Operational-Event-Semantik und Legacy-Statusreferenz |
| `ZEC-HIST-RC7` | V12.11.2-RC7 | CLOSED | MQTT-Freshness-0s-Fehler, Command-Lifecycle-/Timing-/Journaldiagnose |
| `ZEC-HIST-RC8` | V12.11.2-RC8 | CLOSED | SOC-Darstellung, stale Warnungsauflösung und UI/Diagnose/Installationsstabilisierung |
| `ZEC-HIST-RC9` | V12.11.2-RC9 | CLOSED | Replay-/Timing-/Status-/Logging-Diagnosepolish |
| `ZEC-HIST-RC10` | V12.11.2-RC10 | CLOSED | topologiefähige Statusseite und passiver Live-Preview-Dienst |
| `ZEC-HIST-RC11` | V12.11.2-RC11 | CLOSED | 0-W-Neutralisierung, Full-State-Resync, intentbasierter Effect-Timer, unabhängige Wirkungsklassifikation |
| `ZEC-HIST-RC12` | V12.11.2-RC12 | CLOSED | SmartMode-/Flash-Schutz, Command-State-Rücklesung, getrennte Netz-/Pack-/Offgrid-Powersemantik |
| `ZEC-HIST-RC13` | V12.11.2-RC13 | CLOSED | Neutralisierungs-Deduplizierung, Command-State-Gate, Trackingtoleranz, Publish-Evidenz |
| `ZEC-HIST-RC14` | V12.11.2-RC14 | CLOSED | High-SOC-Ladeannahme/Taper-Reklassifikation ohne Zielwertformeländerung |
| `ZEC-HIST-RC15` | V12.11.2-RC15 | CLOSED | Publish-Historie vs. Geräte-Readback getrennt, Late-Effect-/Recovery-Guard-Härtung |
| `ZEC-HIST-RC16` | V12.11.2-RC16 | CLOSED | `SMA_FULL_OR_IDLE` Delta→Absolutzielkorrektur |
| `ZEC-HIST-RC17` | V12.11.2-RC17 | CLOSED | Harvest 0-W-Netzziel/Export-Capture-Untergrenze, High-SOC-/Near-Limit-Allokation |
| `ZEC-HIST-RC18` | V12.11.2-RC18 | CLOSED | asynchroner lokaler Zendure-API-Worker; keine externe I/O im Regelzyklus |
| `ZEC-HIST-RC19` | V12.11.2-RC19 | CLOSED | Status-/Diagnose-Stabilisierung, Requested-vs-Applied, API-Worker-Sichtbarkeit |
| `ZEC-HIST-RC20` | V12.11.2-RC20/Fix6 | CLOSED | SettingsRegistry/UI, Config-Runtime, Preview/Commit, Restart, Last-Good/Recovery-Unterbau |
| `ZEC-HIST-V12_11_3` | V12.11.3 | CLOSED | Installer-Readiness-Akzeptanz sicherer transienter Commandzustände |
| `ZEC-HIST-V12_11_4` | V12.11.4 | CLOSED | mobile Settings/Modal/Event-Reconciliation/Warnzähler |
| `ZEC-HIST-V12_11_5` | V12.11.5 | CLOSED | Desktop-Settings-Shell, Nacht-HH:MM-Compoundfelder, Preview-422-UX, Adminaktionen |
| `ZEC-HIST-V12_11_6` | V12.11.6 | CLOSED | Settings-/Status-UX, lokale Validation, Default/Reset-Semantik, sichere Sentinelwerte |
| `ZEC-HIST-V12_11_7` | V12.11.7 | CLOSED | explizite Default-Provenienz/Reset-Policy und fail-closed FIRST_INSTALL_SETUP-Vertrag |
| `ZEC-HIST-V12_12_0` | V12.12.0 | CLOSED | strukturierte Settings-Hilfe & Guided Configuration |
| `ZEC-HIST-V12_12_1` | V12.12.1 | CLOSED | Help-/Terminologie-/Such-/Mobile-Quality-Fix |
| `ZEC-HIST-V12_12_2` | V12.12.2 | CLOSED | Single-Owner, monotone/fresh Harvest-Entry, Limiter-/Manifest-/SOC-UI-Härtung |
| `ZEC-HIST-V12_13_0` | V12.13.0 | CLOSED | Measurement V4-only / Legacy-V3-Runtime-Cleanup |
| `ZEC-HIST-V13_0_0` | V13.0.0 | CLOSED | benannte Konfigurationsstände, Import/Export, Portabilität, historische Config-/SOC-Timeline |
| `ZEC-HIST-V13_0_1` | V13.0.1 | CLOSED | Readiness-/Releaseidentitätsfix der V13-Linie |
| `ZEC-HIST-V13_0_2` | V13.0.2 | CLOSED | Config-State-/CSRF-/SQLite-Writer-/Backfill-Härtung |
| `ZEC-HIST-V13_0_3` | V13.0.3 | CLOSED | Config-Preview-UX-Hotfix und Feldabschluss vor Graph-Hauptblock |
| `ZEC-HIST-V14_0_0` | V14.0.0 | CLOSED | Graph Core V3, relationale Persistenz, Query/Catalog, Coverage/Evidence/Retention-Ledger, Inspector/Command-Follow/Episodenvergleich, Rebuild/Cutover |
| `ZEC-HIST-V14_1_0` | V14.1.0 | CLOSED | Greenfield Graph-UI/Analyse-Workspace |
| `ZEC-HIST-V14_1_1` | V14.1.1 | CLOSED | Installer-/Runtime-Root-Fix für Graphassets |
| `ZEC-HIST-V14_1_2` | V14.1.2 | CLOSED | explizite Selection, Zeitraum-/Episodenvergleich, synchronisierte Interaktion/Evidence-Segmente |
| `ZEC-HIST-V14_1_3` | V14.1.3 | CLOSED | Graph-State-History-Repair und Status-SOC-Responsiveness |
| `ZEC-HIST-V14_1_4` | V14.1.4 | CLOSED | Graph-/Status-Performance und UX-Polish |
| `ZEC-HIST-V15_0_0` | V15.0.0 | CLOSED | source-neutrale Primärspeicherarchitektur, EVCC/custom/Modbus-Template, read-only Modbus/TCP |
| `ZEC-HIST-V15_0_1` | V15.0.1 | CLOSED | Graph-/Analyse- und Primary-Settings-UX-Härtung |
| `ZEC-HIST-V15_0_2` | V15.0.2 | CLOSED | Graph-Interaktionsbugfixes / Detailausschnitt / Command-Follow-Layout |
| `ZEC-HIST-V15_0_3` | V15.0.3 | CLOSED | technisches Datenblatt dauerhaft in Releasevertrag integriert |
| `ZEC-HIST-V16_0_0` | V16.0.0 | CLOSED IMPLEMENTATION | brokerneutraler Installer/Fresh-Install/Uninstaller/Support-Grundvertrag; Real-Fresh-Evidenz siehe `EV-DEP-001` |
| `ZEC-HIST-V16_0_1` | V16.0.1 | CLOSED | Installer-Paketidentitäts-Hotfix |
| `ZEC-BL-DEP-001` | V16.0.2 | CLOSED | fail-closed Cleanup verwaister Python-Caches entfernter Quellbäume; realer Updatepfad bestätigt |
| `ZEC-HIST-V16_1_0` | V16.1.0 | CLOSED | SMA Sunny Island 31009 Capability, separate Freshness/Diagnose/usable SOC, source-neutrale Primärspeicher-Namenshygiene; keine Reglerwirkung; reales Update/Block-A am 20.09.2026 feldabgenommen. Rohes Feldtool `23 PASS / 2 FAIL`; beide FAILs als Toolvertrag-Abweichungen unter `ZEC-BL-DIAG-FIELD-001` belegt. |

## 6. No-Drop-/Reconciliation-Vertrag für dieses Ledger

Vor dem Entfernen/Archivieren einer Übergabe, Spezifikation, Work-Chat-Delta-Datei oder historischen Projektquelle müssen alle Planungsmarker und IDs gegen dieses Ledger reconciliiert werden. Mindestens zu prüfen:

```text
Backlog / Roadmap / offen / Restpunkt / später / perspektivisch
Nicht Bestandteil / deferred / TODO / Folgeblock / S1..S9
```

Jeder Fund benötigt genau eine Auflösung:

1. bestehender Master-Eintrag,
2. neuer Master-Eintrag, oder
3. explizit belegtes `CLOSED`, `SUPERSEDED` oder `REJECTED`.

Ein ungeklärter Fund bedeutet **BACKLOG_NO_DROP_GATE = FAIL** und blockiert die Quellenbereinigung.

## Themenübergreifende Detailverträge und datierte Provenienz (keine zweite Statusliste)

Die nachfolgenden übernommenen Originalpassagen enthalten die ausführlichen Anforderungen, Begründungen, Abnahmekriterien, Scope-Grenzen und historischen Entscheidungen. Sie gehören zum Ledger, nicht zu einer zweiten Roadmap. Der aktuelle Einzelstatus oben und aktuelle Prozess-/Safety-/Feldverträge haben Vorrang vor den datierten Statussätzen. Insbesondere ältere NEXT_RELEASE-/HOLD-/PENDING-Anweisungen sind durch die nachfolgenden tatsächlich belegten Implementierungen und Freigaben nur im jeweiligen Umfang abgelöst; Restpflichten bleiben.

<!-- B:05:L139-398 -->
## 24.11.2026 – Fachliche Scope-Richtung V18.3.0 bestätigt (Spezifikationsnachtrag 0.6)

Nutzer stimmt nach Erläuterung B2/C2 der vorgeschlagenen Fortsetzung zu. Als fachliche Scope-Zustimmung zu E1–E4 und F1–F2 aus Spezifikationskandidat 0.5 interpretiert, **keine separate Sourcefreigabe**. A1–A3/A5/A7/C1-D und erforderliche C1-P-Korrekturen bleiben Zielpflichten, Statuskartenhöhe und Settings-Rubriken-Navigation nächster regulärer UI-Block. A4/A6 Bestandsschutz; C1-F Audit ohne spekulative Commandänderung. `ZEC-BL-BATCARE-MFR-CALIBRATION-001`: B1 beobachtend im Zielumfang, B2 aktive Arbitration zurückgestellt; `ZEC-BL-BATCARE-CALIBRATION-AUTO-001` (B02) weiterhin deferred. `ZEC-BL-SETTINGS-ZENDURE-COMMS-001`: großer C2-Migrationsscope zurückgestellt, bisherige HTTP-Präferenz erhalten. `ZEC-BL-ARCH-ZENDURE-COMMS-001`: C1-R mutierende Recovery weiterhin nicht autorisiert.

`ZEC-BL-ARCH-EVCC-INTERLOCK-001`: E1 eindeutige Bindung; E2 passive exklusive Fremdintent-Vetos inkl. aktiver Wirtschaftsresyncs, notwendige 0-W-Safetyneutralisierung bleibt; E3 aktiviertes unknown/stale fail-closed, expliziter Opt-out mit kontrollierter Wiederaufnahme, Default AUS; E4 V18.3.0 bedingt an alle Sicherheits-/Kompatibilitätsgates, sonst Folgerelease. Weitere Modi nur bei belegter Exklusivsemantik. E2 schließt **nicht** die noch offene Prioritätsfrage einer tatsächlichen Battery-Care-Notladeepisode SOC<=E gegen exklusiven EVCC-Intent; 03 §3a wird nicht geändert. Vor WP4 klären, sonst keine Interlock-Auslieferung. Variante B zurückgestellt. Vor jedem neuen Release EVCC-Review gemäß 06. Keine neue ID, alle 90 bisherigen IDs und historische Texte vollständig erhalten.

Entscheidungsbeleg `ZEC_V18_3_0_SCOPE_DECISION_V0_6_20261124.md`, Vorgänger `ZEC_V18_3_0_SPEC_SCOPE_REVIEW_20261124.zip` unverändert. Fachliche Scope-Richtung akzeptiert, finale Produktionsspezifikation/Sourcefreigabe, Modellprüfung und noch offene technische Gates ausstehend. Keine Produktänderung; CP58 unverändert. 05 bleibt alleinige Backlog-/Roadmapautorität.

---


## 24.11.2026 – ZEC_PUBLIC_REPOSITORY_SECURITY_AUDIT

### Datierte Originalfundstelle (kein aktueller Ledgerstatus): `ZEC-BL-SEC-PUBLIC-REPO-001` – Eigenständiger Workstream: öffentliche Repository-Sicherheit und Gerätekennungen

- **Historischer Status (Originalangabe):** `OPEN / USER_APPROVED_AUDIT_SCOPE / IMPLEMENTATION_PENDING / NO_PRODUCT_SOURCE_AUTHORIZATION`. Priorisierungsvorschlag P1 für echte Zugangsdaten und Gerätekennungen vor dem nächsten öffentlichen Upload; übrige Befunde risikobasiert, kein allgemeiner Produkt-Release-Blocker. Keine Änderung der bisherigen Release-/EVCC-/Safety-Scopefreigaben.
- **Nutzerentscheidung 24.11.2026:** vollständige Sicherheitsprüfung als eigenständiger Workstream unter dem Namen `ZEC_PUBLIC_REPOSITORY_SECURITY_AUDIT` aufnehmen. Verhältnismäßige Maßnahmen; echte Geräte-Seriennummern gehören nicht ins öffentliche Repository und sind zu korrigieren. Keine pauschale Anonymisierung unkritischer Daten, keine überzogene Datenschutz-/Security-Infrastruktur.
- **Ausgangsbeleg:** ausschließlich lesender GitHub-Online-Audit vom 24.11.2026, `TTXaser2/zendure-energy-controller`, öffentliches `main` bei `1d53eef9aff906b44b7ee2ea72f08f922669d485` (V18.0.1, 1.240 Dateien, 82 Commit-Metadatensätze). Stichprobe: nichtleere Geräte-ID, MQTT-Benutzername und private IP in `config_manager.py` und repliziert in `settings_registry.py` / `generated/SETTINGS_REGISTRY_SNAPSHOT.json`; private Adressen in Dokumentation und Tests; mögliche Seriennummern in SMA-Test-Fixtures (Echtheit nicht bestätigt); MQTT-Passwort in acht abrufbaren historischen Konfigurationsständen leer. Kein bestätigter Secret-Fund, keine vollständige Entwarnung. Keine sensiblen Werte in diesem Nachtrag wiedergeben. V18.0.1-Befunde nicht ungeprüft auf V18.2.0/V18.3.0 übertragen.
- **Auditumfang:** vollständige aktuelle Publikationsbasis und erreichbare Git-Historie einschließlich Branches/Tags; automatisierter Secret Scan plus gezielte Suche nach echten Seriennummern/Geräte-IDs und produktiven Konfigurationen, einschließlich generierter Registry, Tests/Fixtures, Dokumenten, Binärdateien (insbesondere Lernwerkzeug-XLSX, PDF/DOCX), Releases/Assets. GitHub-Secret-Scanning-Status prüfen, sofern zugänglich. Bericht mit Pfad/Zeile/Commit, Kategorie, Verifikation, Risiko und Disposition; keine Zugangsdaten im Klartext. Nicht abgedeckte Bereiche ausdrücklich benennen. Gitleaks oder gleichwertiges Werkzeug, Vollscan nicht durch Stichproben ersetzen.
- **Korrekturziel:** bestätigte echte Geräte-Seriennummern und gerätebezogene produktive Identifikatoren durch eindeutig synthetische, fachlich valide Testwerte bzw. leere/konfigurierbare Defaults ersetzen; Produktivkonfiguration/Migration/Registry-Konsistenz und Tests erhalten. Zugangsdaten bei bestätigtem Leak zuerst rotieren/sperren. Interne IPs, Benutzernamen, Zeitstempel und Mess-Fixtures nur bei relevantem Risiko oder unnötigem Produktivbezug bereinigen; öffentliche Copyright-Angaben nicht pauschal entfernen. Keine Änderungen an Regler, Command-Safety oder laufendem Pi durch Audit. Historische Offenlegung dokumentieren; History-Rewrite, Force-Push oder Löschungen nur nach gesonderter expliziter Freigabe und externer Sicherung, bei echten Seriennummern eine angemessene Entfernung aus der öffentlich erreichbaren Historie gesondert entscheiden. Keine Garantie über bereits existierende Dritt-Kopien.
- **Exit:** vollständiger nachvollziehbarer Prüfumfang, bestätigte echte Seriennummern/Identifikatoren in der vorgesehenen Publikationsbasis beseitigt, keine ungeklärten bestätigten Secrets, pragmatische dokumentierte Disposition der Historienfunde, fokussierte Regression/Manifestprüfung für spätere Änderungen und ein schlanker automatisierbarer Publikationscheck. Interne vollständige Checkpoint-ZIPs/SHA256 unverändert Pflicht. Keine eigenmächtige Publikation, keine Sourceänderung ohne separate Freigabe. Auditaufnahme ist kein Audit-PASS.
- **Abhängigkeit:** bestehender `ZEC-BL-REL-001` (repo-zentrierter Releaseprozess/CI); automatische GitHub-Veröffentlichung als möglicher Folgeschritt, noch nicht freigegeben. Verifizierter Release-Tree und explizite Publikationsfreigabe vor externem Write, keine temporären Arbeitsstände veröffentlichen.

---

## 23.11.2026 – Optionale EVCC-Zendure-Koordination / Interlock Variante A – fachlicher Zielauftrag, Sourcefreigabe OPEN

### Datierte Originalfundstelle (kein aktueller Ledgerstatus): `ZEC-BL-ARCH-EVCC-INTERLOCK-001` – NEU / eigenständig: read-only EVCC-Intent und ZEC-Wirtschaftskommando-Veto

**ID-/Dublettenabgleich:** In der am 23.11.2026 aktualisierten kanonischen `05` vor dieser Revision **nicht vorhanden**; die bisherigen 89 eindeutigen `ZEC-BL-*`-IDs einschließlich `ZEC-BL-UI-SETTINGS-SECTION-NAV-001` bleiben unverändert, nun genau **90 eindeutige IDs**. `EVCC_ENABLED` und `SECOND_BATTERY_SOURCE_PROFILE=evcc_standard` der bisherigen Primärspeichermessung sind ausdrücklich kein gleicher Auftrag. Frühere EVCC-Konflikte sind nicht als wiederzuentwickelndes vorhandenes ZEC-Interlock implementiert.

**Status/Prio/Release:** `OPEN / USER_DIRECTION_VARIANT_A_ACCEPTED / P1_ARCH_SAFETY / TARGET_V18_3_0_CONDITIONAL / SPEC_RECONCILED_V0_2 / NO_PRODUCT_SOURCE_AUTHORIZATION / NOT_IMPLEMENTED`. Einbau **im nächsten geeigneten regulären Entwicklungsrelease**, vorläufig V18.3.0 **nur nach** fachlich abschließender Spec-, Scope- und gesonderter Sourcefreigabe. **Keine** Hotfix-Notwendigkeit, keine Priorisierung über die bereits verpflichtenden A7-Paketierungs- und C1-D-Kommunikationsdiagnose-Slices. Wenn zuverlässige Devicebindung, Mode-/Safety-Semantik oder Timing nicht bis Freeze bewiesen werden, Releaseverschiebung statt Scopeverkürzung/unsicherer Auslieferung; Eintrag persistent offen halten.

**Realer Ausgangsbeleg 14.11. (Handover-Evidenz, nicht unabhängig hier neuerhobene Rohdaten):** ZEC V18.2.0 beabsichtigte ca. `−2397 W` Entladung bei EVCC-`batteryMode=hold`, `batteryDischargeControl=true`, Auto-Loadpoint `mode=now`, `charging=true`, `chargePower≈10.972 W`. Übergeben: zwölf `COMMAND_MISMATCH_CONFIRMED` und zwölf spätere `COMMAND_RESYNC` im Zeitfenster 12:46–13:14 (ca. 92/120 s), sichtbare reale Entladephasen; manuelles ZEC-`STOP_HOLD` neutralisierte Ziel/Outputlimit und führte zu `command_readback_matches_desired=true`. Historisch kumulative Eventzähler **nicht** als 24 einzelne physische Schaltvorgänge behaupten. Ursache der konfliktierenden Befehle plausibel, aber keine atomare Attribution jedes realen Gerätewrites. Separates früheres Feldpaket wurde hier nicht erneut als Rohdatei vorgelegt; Original-Handover und Evidenzgrenzen im provenance-Archiv.

**Variante A – Pflicht:** EVCC-Zendure-Interlock **standardmäßig AUS**, keine Installation, keine Runtime-Abhängigkeit, kein Polling/Setup-Nag bei bewusster Deaktivierung. Normale Opt-in-Settings: aktivieren, Host, read-only Verbindung/EVCC-API-Version/Battery-/Devicekompatibilität prüfen, nachweisbar identische Zendure binden, speichern/deaktivieren; keine Nutzer-YAML/DB-Edits. EVCC kann YAML plus DB parallel verwalten; dessen vereinigter Runtime-State ist maßgeblich. Getrennt vom EVCC-Primärspeicheradapter. Keine mutierende EVCC-API, kein Zendure-Configwrite, kein zweiter Commandowner; **Variante B** (EVCC Custom Battery über ZEC) `DEFERRED / FUNCTIONAL_PARITY_UNPROVEN`, nicht als geklärt oder implementiert buchen.

**Exklusiver EVCC-Intent:** bei **frisch belegtem**, eindeutig gerätegebundenem `batteryMode=hold` und nach versionierter Bestätigung anderen exklusiven Modi *alle* normalen ZEC-Wirtschaftskommandos, **auch wirtschaftliche Lade- und Entlade-Full-State-/Mismatch-/Late-Effect-Resyncs**, vor jeglichem Publish unterdrücken. `batteryDischargeControl=true` ist nur das aktivierte EVCC-Control-Feature, kein aktueller Holdbeweis; `loadpoints.mode=now` nur Kontext. Externes Veto als eigener effektiver Zustand, **kein** verstecktes Umschalten von AUTO/NIGHT/FIXED oder Missbrauch von `STOP_HOLD`. Readbacks, echte Stale-/BMS-/Commandfehler und Safetyneutralisierung weiterhin unabhängig; bei verbotenen ZEC-Wirtschaftsintents keine fiktive `COMMAND_MISMATCH_CONFIRMED`-Resync-Schleife. Keine absolute Pulsfreiheit oder physische 0-W-Wirkung aus EVCC-JSON ableiten. Bei fehlender/früher gültiger aber jetzt stale EVCC-API und aktivem Opt-in keine ungeprüfte Freigabe; eindeutig neue valide `normal`-States plus Zendure-Readbacks/Safety-/Ramp-Gates vor Rückkehr. Bewusst AUS = normaler ZEC-Betrieb unabhängig von EVCC.

**Safety-/Data-/UX-Vertrag:** STOP_HOLD/SAFE_STATE/BMS/SOC/Temperatur/0-W-Safetyneutralisierung/Readback/Late Effect/Resync/Hardware- und Cross-Charge-Invarianten aus `03` ungekürzt; keine heimliche Care-Netzladung gegen EVCC-Hold, Care-Notlade-Konflikt getrennt entscheiden. Nicht blockierender begrenzter EVCC-Read-Sampler; vollständige `FEATURE_DATA_DEPENDENCY`-Matrix inkl. State/Settings/UI/Experte/Operational Events/History/Graph/Exports/Installer/UML/Support. Kein ungeschützter Host/Secret/API-Dump. Bei Enable ohne verlässliche Devicebinding **nicht** als sicher aktiviert behaupten. Bei Opt-out während aktivem Hold klare Bestätigung und sicher definierter Übergang statt sofortiger alter 2,4-kW-Wiederpublikation. Deduplizierte Incident-/Overrideevents, keine neue Statuschipfunktion erfinden.

**EVCC-Kompatibilität – verbindlicher Release-Prüfpunkt:** Vor **jedem** künftigen ZEC-Release aktuelle EVCC-Stable-Releases seit letzter Prüfung, Breaking Changes, `/api/state` (keine garantierte Feldkompatibilität), BatteryMode/`battery.devices`/Zendure-Adapter/Optimizer/Auth, direkte Root-JSON- und alte `result`-Wrapperform sowie reale Device-/Mode-Semantik überprüfen. Dokumentierter historischer REST-Bruch v0.207. Für ausgelieferte aktivierbare EVCC-Integration `EVCC_COMPATIBILITY_RELEASE_GATE=PASS` anhand versionierter Offline-Fixtures, negativer Semantik-/Identity-/Hold-/Resync-/Fail-Closed-Tests und Change-/Version-Report. `FAIL`/ungeklärte sicherheitskritische Änderung = **kein Release mit ungeprüftem EVCC-Feature**. Kein unbeschränktes Versprechen künftiger EVCC-Versionen; die EVCC-freie ZEC-Produktfunktion darf nicht durch diese optionale Abhängigkeit blockiert werden.

**Source-Impact (read-only Verifikation unverändertes V18.2.0):** `controller_logic.py::_publish_command_batch` L2439, `_publish_signed_target` L2659, `_force_resend_signed_target` L2743, `update_command_effect_monitor` L2961, `_battery_care_grid_dispatch` L1335, `stop_hold` L4577; `mqtt_bridge.py::publish` L351, `_mark_evcc` L311 (Primärspeicher!); `state.py`/`settings_registry.py`/`settings_model.py`/`config_manager.py`/`web_ui.py`/`operational_events.py`/Status/Installer. Genaue Implementierung und Boundary-Coverage **offen**, da keine Produktsource geändert. Geplante 55 Originalabnahmefälle plus 12 ergänzende Verifikationsfälle = 67 **NOT_RUN**. Feldwirksamkeit nur in natürlicher Episode messbar, nicht mit synthetischen Tests künstlich `PASS` setzen.

**Fachliche Restentscheidungen vor finaler Release-/Sourcefreigabe:** (1) belastbarer Device-Identitätsvertrag auch Multi-Battery; (2) zugelassene EVCC-Modi/Battery-Care-Konfliktpriorität, (3) Fail-Closed und bewusstes AUS während Hold, (4) testfundierte Poll-/Freshness-/Releasezeiten und unterstützte EVCC-Versionen. Empfehlung: nur exakt nachgewiesene Bindungen zulassen; im aktivierten unsicheren Zustand wirtschaftlich sperren, ohne Safetyneutralisierung zu blockieren; `hold/charge/holdcharge/discharge` konservativ als Fremdintent bewerten, aber niemals EVCC-Wunsch als ZEC-Ladesoll anwenden; Battery-Care-*Wirtschafts*-Laden nicht über Hold erzwingen. Fragen nur wenn vom Source-/Fixturetest nicht verantwortbar entscheidbar. Details in separatem EVCC-Spezifikationskandidat V0.2.

**No-Drop/Bestandsschutz:** 89/89 bestehende IDs und komplette historische `05`-Texte bytegenau unterhalb erhalten, genau eine neue ID. Bisherige A7-/C1-D-/C1-R-/B02-/C2-/Settings-Section-Nav- und Felddiagnose-Entscheidungen vollständig unverändert. Keine Entfernung historischer Quellen, `BACKLOG_NO_DROP_GATE=NOT_TRIGGERED_FOR_REMOVAL`, `ADDITIVE_LEDGER_CONTINUITY=PASS`. Kein Produkt-/Pi-/EVCC-Write durch diese Planung.

---

## 23.11.2026 – Konsolidierte UI-Feldbefunde, V2.0.5-Kommunikationsbeobachtungen und Phase-2-Sourceaudit (nur Planung)

**Autorität/Reconciliation:** Vollständiger bis 16.11.2026 aktueller, vom Nutzer als Projektquellen eingespielter V18.3.0-Draft-0.4-Stand (00–07 byteidentisch) **plus** jüngerer unabhängig extern gesicherter Phase-2-Kernpfadaudit vom 16.11. und manifestgeprüfte neue Übergabe `ZEC_HAUPTENTWICKLUNG_KONSOLIDIERUNG_20261123.zip` vom 23.11. Ältere datierte Kapitel, ursprüngliche Ledgerstatus, release-/feldbeweiskräftige QA, Safety und S1–S9 bleiben **byteunverändert unter diesem Nachtrag**. Diese Fortschreibung ist eine fachliche Planungs-/Evidenzentscheidung, **keine** V18.3.0-Spezifikationsfreigabe oder Entwicklungserlaubnis. Das allgemeine V18.2.0-Feldgate vom 13.11. bleibt `FAIL_TOOL_CONTRACT` und Care-Wirkung `NOT_EVALUABLE`. Bereits beschlossene A7-Paketierung als Release-MUST, C1-D-Diagnose als nächster-Release-MUST, A4-Controller-Uptime CLOSED und B02/C1-R/C2-Freigabegrenzen bleiben ungekürzt bestehen.

### Datierte Originalfundstelle (kein aktueller Ledgerstatus): `ZEC-BL-UI-STATUS-003` – zusätzliche Desktop-Statuskarten-Zeilenhöhenregression, Warnfunktion erhalten

- **Bestehender Implementierungsstatus bleibt erhalten:** Warnchip/ankergeführtes Desktop-Popover/mobile Detailansicht, frühere technische und reale V16/V17-Abnahmebelege **IMPLEMENTED / REAL_FIELD_PASS** für deren damaligen Scope. Kein erneutes Entwickeln dieser Komponenten und kein Rückdatieren der realen Belege. Die fachlich getrennte, gegebenenfalls einzelgenehmigungspflichtige Speicherkarte-/Inhaltsparität (`ZEC-BL-UI-STORAGE-CARD-PARITY-001`) bleibt unabhängig.
- **Neuer Teilaspekt:** `FIELD_OBSERVED_20261123 / OPEN_DESKTOP_ROW_HEIGHT_REGRESSION / P1_UI / NEXT_REGULAR_UI_DEVELOPMENT_BLOCK / NO_PRODUCT_SOURCE_AUTHORIZATION`. Nutzer beobachtete im Desktop-Status bei MQTT-Warnungen unterschiedliche Unterkanten der oberen Kartenreihe. `static/status_v2.css` verwendet in derselben Grid-Architektur feste generische 298-/300-px-Höhen neben `height:auto; min-height:300px; overflow:visible` für die Speicherstatuskarten; **plausibles Sourceindiz, noch kein echter Browserpixelbeweis**. Pro Desktopreihe inhaltsgerechte gemeinsame Höhe bei komplett sichtbaren Werten/Warnungen/Footer, kein Clipping oder unnötige Aufblähung. Die höhenneutralen bestehenden Warnkomponenten bleiben funktional.
- **Abnahme-/Scopevertrag:** echte visuelle und geometrische Browservergleiche bei 1280/1450/1769/1920 px und 320/375/390/430 px mobil, Standard/Experte, normal/warnend/mehrzeilig, Popover/Modal/Keyboard/Touch/A11y; kein `overflow:hidden`-Kaschieren und keine rein statischen CSS-Scheintests. **Kein** separater Sofort-Hotfix; nur begrenzter UI-Layoutblock nach Modellprüfung und ausdrücklicher Sourcefreigabe. Details `04`.

### Datierte Originalfundstelle (kein aktueller Ledgerstatus): `ZEC-BL-UI-SETTINGS-SECTION-NAV-001` – NEU: sticky Settings-Kategorie und Registry-Rubriken-Schnellnavigation

- **ID-/Dublettenprüfung:** `ZEC-BL-UI-SETTINGS-SECTION-NAV-001` in bisheriger kanonischer `05` **nicht vorhanden**; die eigenständige UX-Funktion ist weder Abschnitts-/Feldhilfe `ZEC-BL-UI-SETTINGS-HELP-001` (`IMPLEMENTED_V17_1_3 / REAL_FIELD_PASS`) noch Mobile-Overflow `ZEC-BL-UI-SETTINGS-MOBILE-001` (`CLOSED / REAL_FIELD_PASS`) oder das bestehende Feldsuche-/Settings-Rendering. **Neue stabile Kennung gerechtfertigt.** Kein Duplikat der Kommunikations-Settings-Migration `ZEC-BL-SETTINGS-ZENDURE-COMMS-001`.
- **Status/Priorität/Release:** `NEW / OPEN / P1_UI / REQUIREMENT_APPROVED_FOR_NEXT_REGULAR_UI_BLOCK / SPEC_NEEDED / IMPLEMENTATION_PENDING / NO_PRODUCT_SOURCE_AUTHORIZATION`, vorläufige V18.3.0-UI-Planung, **kein** alleinstehender Hotfix, keine zeitliche Deadline. Der Nutzer bestätigt das **Ziel**, nicht die technische Implementierung. Der finale vollständige V18.3.0-Scope bleibt gesondert freigabepflichtig.
- **Soll:** Bei langen Settingskategorien (z. B. „Schnittstellen & Datenquellen“) kompakte **sticky Kategorieüberschrift** im tatsächlich scrollenden `.settings-main` unmittelbar unter der bestehenden Topbar/`settings-contextbar` plus Rubriken-Schnellnavigation in **Registry-Reihenfolge**. Nur im aktuellen Standard-/Expertenmodus und gemäß tatsächlicher operational Surface, Applicability/Visibility **sichtbare** `categories[].sections[]` mit sichtbaren Feldern als Ziele; 0/1/viele Abschnitte sinnvoll behandeln. Kein redundantes hardcodiertes Navigationsmodell, keine dauernd große zweite Kopfzeile.
- **UX-Gates:** eindeutige stabile Kategorie-/Section-Anker, berücksichtigte `.category-panel{overflow:hidden}`-Clipping- und Sticky-Offsets, responsive 320–430/768/1280/1769 px, Keyboard/Touch/Screenreader/Focus/ARIA, Suche→Feld, Kategorie-/Moduswechsel, Hidden-/Disabled-/target-only, Scroll-/Drawer-/Modalinteraktion, kein nicht erlaubter Horizontaloverflow, kein verdecktes `<h2>`, optional aktive Rubrik, kein neuer Controller-/MQTT-/Settings-Key. **Entscheidend:** Drafts/ungespeicherte Änderungen, Preview-/Commit-/Validierungs-/Save-Bar und bestehende Such-/Browserhistory-Semantik dürfen durch Navigation niemals verloren gehen oder versehentlich gespeichert werden. UI-Vertrag/Abnahmen `04`.

### Vorhandene Kommunikations-/Diagnose-/Settings-/Command-Ledger-IDs – Feldnachtrag 23.11. und Phase-2-Findings, keine zusätzlichen IDs

- **`ZEC-BL-ARCH-ZENDURE-COMMS-001` (C1-D Pflicht, C1-R weiterhin gesperrt):** Nutzer meldet nach SolarFlow 2400 AC+ Firmware **V2.0.5** vom 15.11. langanhaltend teils fehlende oder sehr seltene MQTT-Headunit-Properties bei bestehender Brokerverbindung, teils weiterem Sensorempfang und frischem `GET /properties/report` via HTTP 200. Isolierte Subscriptionfenster 180/300 s ohne erwartetes SOC/Power, TCP-Port 1883 verbunden ≠ MQTT-Publishing. Kurzzeitiger Wiederempfang nach App-Neuspeichern am 16.11. ~23:08/23:09, neuer Stale-Zustand ~23:10/23:11; **keine stabile Recovery**. Gemessene `electricLevel`-Abstände ~438–500 s bei teils 2–4-s-Sensornachrichten; mögliche *delta-/eventbasierte* Property-Publikation nur `EXTERNAL_HYPOTHESIS / AC_PLUS_FIRMWARE_CONTRACT_UNCONFIRMED`. `GET /rpc?method=HA.Mqtt.GetStatus` HTTP 405 als gesonderte API-Beobachtung. Bestehenden C1-D-Release-MUST um aktuelle Gerätestatus-/Property-Frische-/Wertgültigkeits-/Provenienzsemantik präzisieren; nicht pauschal 90-s-Stale-/Safety-Grenzen anheben, nicht `SetConfig` auslösen, kein zweiter Publisher.
- **`ZEC-BL-UI-STATUS-EXPERT-001` (Diagnoseslice Pflicht, Gesamtpunkt OPEN/PARTIAL):** Reales ZEC-Settings-HTTP-Präferenzbild 23.11.: „Telemetrie: lokale API · aktuell“, MQTT-Broker „Verbunden“, Gerätemqtt „Veraltet“, `Warnung 2`; Sollentladung −2,40 kW versus Ist 0 W, „Entladeziel noch nicht wirksam“. **Korrekte** Trennung von frischer Ersatztelemetrie, stale MQTT und noch nicht nachgewiesener Commandwirkung; Warnungen **nicht** pauschal unterdrücken oder aus HTTP-Valide eine fiktive Steuerungsfreigabe ableiten. Standard/Experte/Events sind handlungsorientiert und evidenzgebunden zu spezifizieren, insbesondere `READBACK`/`COMMAND_EFFECT_NOT_EVALUABLE` und möglicher Firmwarehinweis ohne falsche Kausalität. Der bereits implementierte Warning-Chip `ZEC-BL-UI-STATUS-003` ist kein neues Feature.
- **`ZEC-BL-SETTINGS-ZENDURE-COMMS-001` (C2 und C1-R-Secret-/Migrationsthemen getrennt `SPEC_NEEDED / NO_SOURCE_AUTHORIZATION`):** Bestehende HTTP-Telemetriepriorität des Nutzers ist **Feldkonfiguration**, keine Freigabe einer neuen Defaultpriorität, automatischen Migration oder Statusmaskierung. SSH-/HTTP-/MQTT-Secretbehandlung, echte per-Property-Quellenbindung und die getrennten Diagnose-/Telemetry-Schalter weiter auditieren. Die neue Settings-Section-Nav ist **rein UX** und darf diese Implementierungsentscheidung nicht vorwegnehmen.
- **`ZEC-BL-CMD-OBS-001` (Command-Wirkungs-/Recovery-Evidenz separat):** Momentaner Screenshot −2,40 kW Soll/0 W Ist beweist keine erfolgreiche Wirkungsanwendung; Ursache/Readback/Timeout/SAFE_STATE-Reasons offen. Read-only Tagesaudit 16.11. zeigt **306 aktive Soll-Ist-Minutenpaare, 300 mit gleicher Richtung, 228 innerhalb Audit-Toleranz**, zeitweise −400 W Soll gegenüber −399 W beobachteter Leistung und einzelne bestätigte Neutralisierung; das ist begrenzte natürliche Wirksamkeitsevidenz, weder ACK jedes MQTT-Commands noch allgemeines Fehlerfreiheitszertifikat. Nutzer meldete später SAFE_STATE↔Betriebsmodi auch bei `FIXED_CHARGE`: ohne echte Reason-/Eventdaten **keine** Zuordnung ausschließlich zu MQTT-Stale oder Behauptung eines neuen Controllerdefekts. Bestehende Command-/Readback-/Safety-Regeln und Hardwarechonung bleiben unverändert.
- **Hersteller/Externe Provenienz:** Im öffentlichen Zendure-zenSDK-Repository ist `#110` (AC+ V2.0.5 lokale MQTT-Stale-/Intermittent-Telemetrie) verzeichnet; `#109` behandelt separat lokale API-Schemaänderungen. Nutzer meldet Ticket **#473148**, Zendure-Supportweiterleitung am **23.11.2026**, **kein** bestätigter Fix, Rollback oder genereller Firmwarevertrag. GitHub-Issue und Drittbeiträge sind **keine** Belege für einen Herstellerpatch oder die Ursache der spezifischen ZEC-Störung. Realbeleg in `07`; keine zusätzlichen globalen Reset-/Reconnect-/Timeoutheuristiken.

### Reconciliation des extern gesicherten Phase-2-Kernpfadaudits 16.11.2026 – offene technische Findings vor Implementierung

**Provenienz:** `ZEC_V18_3_0_PHASE2_TECH_AUDIT_20261116.zip` (SHA256 `0f3e8bcc9625fe1c42adcd2fd376eb52e9d17f9fd8ef76d8c2ac2cc3d5bfa719`), 30 Source-/Datenkanten, 16 Findings `P2-F01..P2-F16`, vier **isolierte** reproduzierte Sourceproben. Dieses Dokument war zuvor **nicht** als Ledger-Deltanachtrag eingebunden, bleibt Beleg-/Impactautorität, nicht eigene Roadmap. Reconciliation **unter vorhandenen stabilen IDs**:

| Phase-2-Finding | Bestehende Ledgerzuordnung | Aussage/Stand |
|---|---|---|
| P2-F01/F05 | `ZEC-BL-ARCH-ZENDURE-COMMS-001` | Pack-`/power` kann `headunit_power`-Freshness künstlich frisch erscheinen lassen; API-Gruppenauswertung verwendet feste 90 s trotz konfiguriertem Gate. **P0 für C1-D-Freshness-Vertrag**, synthetische Probe bzw. Quellpfad nachgewiesen; **nicht** als reale Fehlsteuerung bestätigt. |
| P2-F02/F03/F07 | `ZEC-BL-ARCH-ZENDURE-COMMS-001`, `ZEC-BL-UI-STATUS-EXPERT-001`, `ZEC-BL-CMD-OBS-001` | MQTT-/HTTP-Command-State teils aus gemischten Readbacks, nur globaler letzter Quellenhinweis; HTTP-SN-Bindung in betrachteter Übernahmekette nicht vollständig geprüft; SOC/Power-Sammelquellenstatus kann Felder vermischen. Per-Property-Identität/Frische/Readback-Trust/Diagnose **vor Code spezifizieren**; keine ungeprüfte Safety-Umschaltung. |
| P2-F04 | `ZEC-BL-ARCH-ZENDURE-COMMS-001` | Retained MQTT-SOC kann Empfangsstempel erneuern und frischen HTTP-Fallback beeinflussen; **statischer Sourcepfad belegt, dynamischer End-to-End-Negativtest offen**. |
| P2-F06 | `ZEC-BL-ARCH-ZENDURE-COMMS-001`, `ZEC-BL-UI-STATUS-EXPERT-001` | Bestehender 6-s-Incident-Resolve ist kein stabiler MQTT-Recovery-Nachweis; Hysterese/Evidenzstufen dedupliziert definieren. |
| P2-F08 | `ZEC-BL-BATCARE-MFR-CALIBRATION-001` | MQTT-first-`socStatus`-Produktconsumer fehlt; `CALIBRATING`-Textmapping unbekannt; keine HTTP-Pflicht, keine B02-Autokalibrierung. |
| P2-F09 | `ZEC-BL-UI-SOC-DAY-PRIMARY-LIMITS-001` | Historical-Primary-SOC-Grenzproducer fehlt; unbekannte Vergangenheit NULL, keine Rückdatierung aktueller Werte. |
| P2-F10 | `ZEC-BL-DIAG-V18_2_FIELD-READINESS-001` | Alter RC1-Readiness-Prüfer verletzt finale Releasebedingungen; historischer Pi-`FAIL_TOOL_CONTRACT` bleibt. |
| P2-F11 | `ZEC-BL-DEP-PACKAGING-GATE-001` | A7-Drei-Archiv-Paketierung und Composition-/Size-Gate bleiben Release-MUST; kein Entfernen alter Evidenz. |
| P2-F12 | `ZEC-BL-UI-GRAPH-CARE-LANE-001`, `ZEC-BL-UI-GRAPH-TOOLBAR-STATUS-001` | Fehlende fünfte Care-Lane und Badge-Truncation; weiterhin für regulären UI-Block offen. |
| P2-F13 | `ZEC-BL-SETTINGS-ZENDURE-COMMS-001` | Bestehende HTTP-Settings besitzen verschiedene reale Rollen; Migration erst nach effektiver Zustands-/Rückfallmatrix und expliziter Freigabe. |
| P2-F14 | `ZEC-BL-CMD-OBS-001` | Forced full-state-Resync und `acMode`-Publish von tatsächlichen Flash-Schreibvorgängen unterscheiden; Safety nicht für spekulative Optimierung schwächen. |
| P2-F15 | `ZEC-BL-ARCH-ZENDURE-COMMS-001` | Kein direkter Installer-/Unit-Mosquitto-Stop im betrachteten Pfad; indirekte Betriebs-/Dependencyeffekte **nicht** feldbewiesen. |
| P2-F16 | `ZEC-BL-UI-ZEC-UPTIME-001`, `ZEC-BL-BATCARE-FULLSOC-OBS-001` und bestehende Night-Stale-Fix-Provenienz | Bereits implementierte ZEC-Uptime, B01-Observation und Night-Stale-Recovery **nicht erneut entwickeln**. |

**Gates/Scope:** `FEATURE_DATA_DEPENDENCY_GATE=OPEN` bis echte neue Producer-/Consumerimplementation einschließlich dynamischer Negativtests; Spezifikation V18.3.0 Draft 0.4 enthält **142 geplante**, nicht bestandene Abnahmefälle, Phase-2-Bericht weitere **18 Testideen** (nicht als 160 bestandene Tests ausgeben). Implementierungsfreigabe und Modellprüfung weiterhin erforderlich. Keine automatische C1-R-Config-Recovery; keine automatische B02-Kalibrierladestufe; keine stillschweigende C2-Migration. Keine Absenkung von STOP_HOLD, SAFE_STATE, 0-W-Neutralisierung, MQTT-Command-Owner, Readback-/Resync-/Late-Effect-/Cross-Charge-/Hardware-Safety-Gates.

**No-Drop:** Bisheriges Ledger: **88 eindeutige stabile `ZEC-BL-*`-IDs**, dazu getrennt historische `ZEC-HIST-*`-Belege. Neu **genau eine** `ZEC-BL-UI-SETTINGS-SECTION-NAV-001`; **89/89** Gesamtbestand, 88/88 Vorgänger erhalten. Historische 44 Kennungen aus früherer Inventur werden unverändert als Texte erhalten, ohne sie aufgrund abweichender Regex-Inventur auf eine neue Anzahl umzudeuten. Kein historischer Master-Ledgertext wird gelöscht/umbenannt, keine Quellenbereinigung; deshalb `BACKLOG_NO_DROP_GATE=NOT_TRIGGERED_FOR_REMOVAL` und zusätzlich `ADDITIVE_LEDGER_CONTINUITY=PASS`. Im nächsten regulären UI-Entwicklungsblock die beiden neuen UI-Teilaspekte berücksichtigen, getrennt von älteren real abgenommenen Features. Keine Source-/Pi-Mutation durch diesen Ledgernachtrag.

---

## 16.11.2026 – Hersteller-ZenSDK-Gegenprüfung eines extern generierten MQTT-Reconnect-Skripts (keine neue ID, kein neuer Releaseauftrag)

**Basis:** Aktuell noch nicht vom Nutzer eingespielte, extern gesicherte V18.3.0-Projektquellen-Draft-0.3. Der Nutzer legte ergänzend ein Google-KI-Python-Beispiel vor. Die offizielle Herstellerquelle `https://github.com/Zendure/zenSDK/blob/main/docs/de.md` und ZenSDK-v1.0.1-Hinweis `https://github.com/Zendure/zenSDK/discussions/34` wurden geprüft; der ebenfalls genannte Forum-Einzelpost `https://forum.zendure.com/d/29085/33` war nicht unabhängig abrufbar. Das Beispiel ist **kein** aktueller AC+-Firmware-/Kommandotest, kein produktiver Recovery-Wirkungsbeleg und keine Entwicklungsfreigabe. Kein zusätzlicher Backlogpunkt nötig.

### Datierte Originalfundstelle (kein aktueller Ledgerstatus): `ZEC-BL-ARCH-ZENDURE-COMMS-001` – C1-R-Protokoll-/Version-/Eignungskonkretisierung

- **Offiziell dokumentiert:** `POST /rpc` `HA.Mqtt.SetConfig` mit `sn` und `params.config{enable,server,port,protocol,username,password}`; `GET /rpc?method=HA.Mqtt.GetStatus` und `...GetConfig`. Das ist ein **mutierender Config-Write**, kein sofortiger, garantierter Verbindungs- oder Recoverybefehl. `HTTP 2xx` und `raise_for_status()` prüfen lediglich Transport, nicht `RPC_RESULT`, neue gerätegebundene Live-Telemetrie, Readbackvollständigkeit oder Recovery-Stabilität. Insbesondere nicht bei pauschal 60 s/90 s Stale auslösen.
- **Versions-/Fähigkeitsschranken:** Hersteller nennt unter EN-18031-Bedingungen standardmäßig deaktiviertes lokales HTTP und eine HEMS-basierte Aktivierungsprozedur; exaktes Verhalten/Permanenz des aktuellen 2400 AC+ ungeprüft. Hersteller nennt 512 Byte lokale API-Empfangslänge (Firmware-/Versionstiefe offen). Tatsächlichen serialisierten UTF-8-Body vor künftigen Writes begrenzen und bei Übergröße fehlerfest abbrechen; `requests.post(json=...)` ist **kein** automatischer Kompakt-/Größengarant. Passwort und SN nie kürzen. `server`, `port` und `protocol` nicht auf unbewiesene alternative Encoding-/TLS-Formen mappen. Der frei konfigurierbare lokale MQTT-Client unterstützt nach ZenSDK-Dokumentation derzeit kein TLS; das sagt nichts pauschal gegen Zendures separaten TLS-Cloudpfad.
- **Sicherheits-/Identity-/Evidenzgates:** SN aus gesicherter Gerätebindung (keine GetConfig-SN-Garantie); Credential-Provenienz, mögliche Klartext-LAN-HTTP-Übertragung, Netzisolierung/ACL, redigierte Logs/Antwort-/Fehlertexte, Konfig-/Flashpersistenz und Restore-/Rollback. Keine automatische API-Aktivierung, keine stillschweigende `enable=true`- oder Credentialmutation. `GET`-Rohdaten nicht unverändert exportieren. Nur separater sicherer Worker nach expliziter späterer Nutzerfreigabe und Negativtests, weiterhin ein Command-Owner. Bis dahin **nur Diagnose/Manuell**. Bestehende C1-D-Pflicht und C1-R-`SPEC_NEEDED/NO_SOURCE_AUTHORIZATION` unverändert.

### Datierte Originalfundstelle (kein aktueller Ledgerstatus): `ZEC-BL-SETTINGS-ZENDURE-COMMS-001` und `ZEC-BL-UI-STATUS-EXPERT-001` – keine zusätzlichen Settingsfreigaben

- Konfigurationsrollen/Secrets/Command-Readbacks und Fallback-Provenienz bleiben getrennt. Eine read-only-HTTP-Statusprüfung darf niemals automatisiert einen MQTT-Config-Write oder ein Zurückschalten bewusst deaktivierter MQTT-Funktion erzeugen. UI stellt deaktivierte/unverfügbare lokale API, Stale-MQTT, gültigen Fallback und unsichere Commandwirkung verständlich dar, ohne GetConfig-Response/Passwörter zu protokollieren. HEMS als **mögliche** manuelle Herstellerprozedur nur mit klarer Firmware-/App-Einschränkung, keine Garantie der dauerhaften HTTP-Aktivität.

**Testabdeckung:** Neue ausschließlich geplante `SDK-01` bis `SDK-12` ergänzen die V18.3.0-Abnahmematrix (130→142). Weiterhin **keine** Source-/Geräte- oder echte HTTP-Schreibprobe, keine V18.2.0-Feldstatusänderung. `ZEC-BL-CMD-OBS-001`/Flash-Audit aus 0.3 bleibt ausdrücklich eigenständig; keine Annahme, dass `SetConfig` Flash schreibt oder nicht schreibt. Alle bisherigen Ledger-IDs, historischen Kapitel, Entscheidungen und No-Drop-Provenienzen bleiben erhalten.

---

## 16.11.2026 – MQTT-Reconnect-Hypothese, assistierte Recovery und Flash-/acMode-Prüfung (nur Dokumentationsintegration)

**Reconciliation:** Vollständiger V18.3.0-Entwurf 0.2 vom 15.11. bleibt erhalten; insbesondere `ZEC-BL-DEP-PACKAGING-GATE-001` (verpflichtendes A7), `ZEC-BL-UI-ZEC-UPTIME-001` (Bestand CLOSED), der reale MQTT-Stale-Fall vom 15.11., alle anderen offenen/abgeschlossenen/historischen Ledger-Einträge und die davon unabhängige V18.2.0-Feldabnahme. **Keine neue Ledger-ID**, keine Änderung an V18.2.0-/CP58-Produktcode.

### Datierte Originalfundstelle (kein aktueller Ledgerstatus): `ZEC-BL-ARCH-ZENDURE-COMMS-001` – Reconnect-/Recovery-Untersuchung als neuer eigenständiger Teilaspekt

- **Bestätigter nächster Releasescope:** Bereits genehmigte C1-D-Kommunikationsdiagnose, Quellen-/Wirkungsabgrenzung, Stale-Handlungshinweis und Recovery-Evidenz bleibt **MUST / NEXT_REGULAR_RELEASE**. Der neue C1-R-Automatisierungsvorschlag **erweitert diese Implementierungsfreigabe nicht**.
- **Externe Hinweise:** Zendure-Communitythread 25.–26.11.2025 nennt nach von einem Teilnehmer wiedergegebener Supportantwort 30 lokale MQTT-Neuverbindungsversuche im 1-s-Raster und anschließendes Stoppen. `VENDOR_SUPPORT_QUOTE_REPORTED / FIRMWARE_VERSION_DEPENDENT / CURRENT_FW_NOT_VERIFIED`, kein universeller ZEC-Trigger und kein Beweis für den Ausfall vom 15.11.2026. HA-Demoprojekt `HenryMoec/Reconnect-MQTT-after-HA-restart` plus Forum beschreiben lokale HTTP-RPC-Konfiguration über `HA.Mqtt.SetConfig` inklusive Geräte-Seriennummer und MQTT-Credentials. Dies ist ein **mutierender Konfigurationsschreibzugriff**; das Beispiel ist kein Produkt-/Safety-/Secret-/Flash-Review für ZEC.
- **Neuer `C1-R`-Teilumfang:** `OPEN / SPEC_NEEDED / NO_PRODUCT_SOURCE_AUTHORIZATION / CONDITIONAL_RECOVERY_RESEARCH`. Potenzieller unabhängiger, bounded, nicht blockierender Kommunikations-Recovery-Worker mit Zustandskandidaten `HEALTHY → STALE_OBSERVED → ELIGIBILITY → RECOVERY_AVAILABLE → ATTEMPTED → VERIFYING → CONFIRMED|FAILED`. Vorher echte Quellen-, Device-ID-, Broker-/Geräte-/Topic-/HTTP- und Cloud-Fehlerklasse differenzieren; manuelle Zendure-App-Anleitung hat Vorrang. Diese Reihenfolge ist Designkandidat, **noch kein** implementierter Zustandsautomat.
- **Mutationsfreigabe:** Automatisches MQTT-Konfigurations-/Credential-`SetConfig`-Schreiben **nicht freigegeben**. Erst nach eigener Security-/Persistence-/Flash- und Recoverabilityanalyse, nutzerseitigem Opt-in-Entscheid, Credentials-Provenienz, eindeutiger SN-/Devicebindung, begrenzten Versuchen/Backoff/Cooldown, echter Live- und Command-State-Revalidierung. Nicht allein bei 60-/90-s-Stale auslösen, nicht bei bewusst deaktiviertem MQTT, nicht zyklusweise oder ohne Nutzerentscheidung. Kein HTTP-Command-Owner, keine Safety-/SmartMode-/Readback-/Neutralization-/Late-Effect-/Resync-Umgehung.
- **Brokerlebensdauer:** Prüfen, ob Installer, normales ZEC-Neustarten, Paket-/Dependency-/systemd-Skripte den MQTT-Broker indirekt unterbrechen. Gezielter Istcheck der V18.2.0-Installersource und `zendure-controller.service`: kein direkter Mosquitto-Serviceaufruf bzw. keine direkte Broker-Unit-Abhängigkeit; vollständige transitive Betriebs-/Installationsverifikation **offen**. Keine pauschal separate Brokerinstallation gefordert.
- **Separater Fremdfehler:** Zendure-HA Issue #1414 für SF2400 AC+ FW v1.0.3 berichtet Cloud-/WAN-Ausfall mit häufigen Cloud-MQTT-Retries und partiell gestörter lokaler HTTP-GET-Telemetrie. `EXTERNAL_OBSERVATION / DISTINCT_FAILURE_CLASS / CURRENT_ZEC_FIRMWARE_NOT_VERIFIED`; kein allgemeiner 11-minütiger Reset-Watchdog, nicht mit dem 30×1-s-Lokal-MQTT-Fall verschmelzen.
- **Tests/Belege:** Reconnect- und Broker-Entkopplungs-Faultmatrix `RCV-01..14`, `INF-01..02` (Spezifikation Draft 0.3) zusätzlich zu genehmigtem `C1D-01..12`. Synthetische Negativtests vor jeglicher realer mutierender Geräte-API-Aktion. Physische Laufzeitwirkung ohne natürliche Ereignisepisode `NOT_EVALUABLE`.

### Datierte Originalfundstelle (kein aktueller Ledgerstatus): `ZEC-BL-UI-STATUS-EXPERT-001` – assistierte Handlungsführung ohne neue automatisierte Gerätewrites

Unter dem vorhandenen, insgesamt weiterhin `OPEN / PARTIAL`-Status-/Expertenpunkt Stale-Hinweis um Unterscheidung `Wiederempfang beobachtet`/`Recovery-Prüfung läuft`/`stabil bestätigt` ergänzen; mögliche manuelle App-Neuspeicherung als Hinweis, keine pauschale Firmwareursache. UI-Fluss für **späteren** mutierenden Reparaturknopf nur als Entscheidungsvorlage mit Einzelgerätebindungs- und Secret-/Risikohinweis erfassen; keine aktuelle Implementierungsfreigabe dafür. Warnchip `ZEC-BL-UI-STATUS-003` unverändert. Reale Safety-Gates steuern funktionale Betriebsfolgen, nicht ein selbstgebauter UI-Verfügbarkeitsindikator.

### Datierte Originalfundstelle (kein aktueller Ledgerstatus): `ZEC-BL-SETTINGS-ZENDURE-COMMS-001` – zukünftige Geheimnis-/Transport-/Rekonfigurations-Sicherheit

Nur additiver `SPEC_NEEDED`-Teil: Keine Credentials aus UI/Logs/Exports/Git/historischen Snapshots rekonstruieren; Schema und Rechte von eventuell vorhandenen Secrets, SN-Gerätebindung, HTTP-Transport-Sicherheitslage, Nutzer-Preview/Bestätigung, unverändertes Broker-/User-/Passwortmapping, Restore-/Rollback-/Deaktivierungssemantik auditieren. **Kein** automatisches Settings-Migration-/Credential-Reset- oder MQTT-Rewrite-Recht; der bereits notwendige C2-Breaking-Change-Beschluss bleibt eigenständig offen.

### Datierte Originalfundstelle (kein aktueller Ledgerstatus): `ZEC-BL-CMD-OBS-001` + `ZEC-HIST-RC12` – Hardware-/Flash-Audit für acMode und Resync

- V18.2.0 besitzt bereits SmartMode-Guard `smartMode=1`, Readback/Flashschutz und einen zentralen MQTT-Commandowner. `setDeviceAutomationInOutLimit` des ioBroker-Adapters ist eine Adapterabstraktion; **kein** nativer ZEC-Protokollwechsel erforderlich. Externe Aussagen zur Flash-Persistenz bei `acMode` sind modell-/firmware-/SmartMode-abhängig; andere Forenbeiträge zitieren, dass `smartMode=1` gerade Flash-Schreibzugriffe bei AC-Moduswechseln vermeiden soll. Kein konkreter Flash-Write am aktuellen AC+ wurde daraus verifiziert. `EVIDENCE_INCOMPLETE / AUDIT_NEEDED`, keine akute Hardwaredefektklassifikation.
- Im nächsten geeigneten regulären QA-/Command-Safety-Audit echte `acMode`-Wertwechsel, identische Wiederholpublishes, legitime Batch-/full-state-Resyncs, SmartMode-State und Readbacks als **getrennte Zähler** inventarisieren; 0-W-Neutralisierung/Recovery, Cross-Charge, MOSFET-/Relais- und Zellbelastung physisch nicht mit Publishanzahl gleichsetzen. Prüfen, ob redundante identische `acMode`-Publishes ohne Schutzverlust vermeidbar sind, aber **keine** Änderung am sicheren vollständigen Resync allein aufgrund spekulativer Flashreduktion. Bestehende Hardwareschonungsquelle und `03` bleiben normativ.
- `FL-01..06` als source-/fixturegebundener Prüfstand. Keine Änderung von `smartMode`-Gates, dynamischem Leistungs-Publisher oder Kommandos durch diese Quellenpflege.

**Freigabe/Feldtrennung:** C1-D und Status-UX bleiben Pflicht im nächsten regulären Release; C1-R-Konfigurationsschreibautomation, C2-Migration und neue Hardwarecommandoptimierung sind **nicht** vorfreigegeben. V18.2.0-Feldreport des 13.11. unverändert `FAIL_TOOL_CONTRACT`; das beobachtete 15.11.-Reconnectsignal ist kein bewiesener dauerhafter Recovery-PASS. No-Drop: Nur Kopf-Nachtrag; keine älteren Zeilen/IDs entfernt.

---


## 15.11.2026 – Uptime-Bestandsabschluss und realer Zendure-MQTT-Stale-Feldvorfall (nächster regulärer Release)

**Autorität / Reconciliation:** Diese Fortschreibung baut auf dem vollständigen **Phase-1-Spezifikationspaket vom 13.11.2026** auf, einschließlich `ZEC-BL-DEP-PACKAGING-GATE-001`. Keine vorhandene ID entfernt, keine neue ID für den Feldvorfall. Alle ältere OPEN- und Planungstexte sind historische zeitbezogene Zustände und werden hier **durch neue Evidenz überstimmt**, nicht gelöscht. Kein Product Source Write, CP58/Release V18.2.0 unverändert.

- **`ZEC-BL-UI-ZEC-UPTIME-001` → `CLOSED / ALREADY_IMPLEMENTED_V18_2_0 / SOURCE_CONFIRMED / USER_VISUALLY_CONFIRMED / NO_FURTHER_DEVELOPMENT`:** Nutzer beobachtet die richtige bereits vorhandene „Controller-Laufzeit“ in **„Controller & Schnittstellen“**. Im veröffentlichten V18.2.0 sind das HTML-Element `data-zec="diag.uptime_text"` in `status_page_v2.py` und dessen tatsächlicher Frontend-Consumer `fmtDuration(p.diag?.controller_uptime_s)` in `static/status_v2.js` vorhanden. Unabhängige Systemlaufzeit bleibt `resources.system_uptime_s` unter „Systemressourcen“. Der am 13.11. als OPEN eingetragene Umsetzungsauftrag für eine weitere ZEC-Uptime-Zeile ist **durch Bestandsnachweis erledigt** und wird nicht entwickelt. Kein Anspruch auf neuen Release-Build-PASS durch diese Statuskorrektur; Regression schützt existierende Anzeige.
- **`ZEC-BL-ARCH-ZENDURE-COMMS-001` – neuer Feldbeleg, verbindlicher Diagnoseteilscope V18.3.0:** Am 15.11. gegen 09:14 MEZ (Firmwareupdate zeitlich korreliert) beobachtete Nutzer `mqtt_connected=true`, `ZENDURE_MQTT_STALE`, Gruppen `headunit_power,soc`, kritische Alter 15665→15671→15677 s, separates letztes MQTT-SOC-Alter 3183→3188→3193 s, frische lokale HTTP-Telemetrie (3 s), Quelle `Lokale API`, `fallback_active=true`, validen SOC/Power, `mqtt_command_path_valid=true`, jedoch `COMMAND_TELEMETRY_UNCERTAIN` und HOLD. **Brokerstatus ≠ Gerätetelemetrie; `live_confirmed` ≠ aktuelle Freshness; gültiger Commandtransport ≠ physische Wirkung; HTTP-Fallback ≠ volle Steuerungsfähigkeit.** Ursache des Ausfalls auf Herstellerseite unbekannt; kein erzwungener Auto-Rewrite, keine neue Command-Autorität. Quellen-/Age-/Provenienz-/Readback-/Wirkungsdiagnose und handlungsorientierte Stale-Hilfe als **verbindlicher eigenständiger Minimaldiagnoseslice im nächsten regulären Release**, nicht abhängig von Freigabe eines breiten MQTT-/HTTP-Architekturumbaus; B2/C2 und native MQTT/HTTP-only bleiben getrennte Scopeentscheidungen.
- **`ZEC-BL-UI-STATUS-EXPERT-001` – neuer konkreter angeforderter und genehmigter Diagnostics-/UX-Slice, Gesamtpunkt weiterhin `OPEN / PARTIAL`:** Standard-/Expertenstatus soll transparent und verständlich zwischen Brokerverbindung, frischer kritischer MQTT-Telemetrie, retained/alt-live, aktuell selektierter HTTP-Quelle und deren Age/Validity, Commandtransport und vollständigen/aktuellen Readbacks sowie physischer neutraler/aktiver Wirkung (`NOT_EVALUABLE`) unterscheiden. Situationsbezogene Hilfe bei der bestätigten Stale+HTTP-Fallback-Signatur; Firmwareupdate ausdrücklich nur mögliche Ursache; rein manuelle Empfehlung „Zendure-App MQTT-Konfiguration prüfen und ggf. erneut speichern“. Betriebsfolge normal vs. Fallback/Unsicherheit vs. tatsächliche Safety-/Kommunikationsblockade an echte Statusflags binden. Dedupliziertes Incident-Journal mit Wiederempfang und **erst nach ausreichend stabilen Messungen** bestätigter Recovery, keine Eventflut. Konkrete 12 positive/negative Fälle siehe `04`/Spezifikation V0.2. Keine implizite Freigabe des gesamten kartenübergreifenden Expertenmodus.
- **`ZEC-BL-UI-STATUS-003` – `IMPLEMENTED` und weiter regressionsgeschützt:** Warnchip existiert; Diagnoseinhalt verbessern, **nicht** als fehlendes Warnchip-Feature neu planen.
- **`ZEC-BL-SETTINGS-ZENDURE-COMMS-001` – unverändert `SPEC_NEEDED / NO_SOURCE_AUTHORIZATION`:** Fall zeigt eine nützliche *manuelle* App-Handlung, autorisiert keine automatische MQTT-Konfig-/Credential-Mutation, HTTP-only-Kommandosteuerung oder Breaking-Change-Migration.
- **Recovery-Evidenz:** Nach manuellem Wieder-Speichern der unveränderten App-MQTT-Einstellungen vier Snaps `ZENDURE_MQTT_OK`, kein stale-Group, MQTT als Quelle, Fallback aus, `zendure_command_state_complete=true`, `zendure_flash_protection_active=true`, `COMMAND_NEUTRALIZATION_CONFIRMED`; Journalresolution ca. 13:14, Screenshot 13:45 „System OK“. Zwischen den unmittelbaren Recovery-Snaps stieg kritisches MQTT-Alter **53→84 s**; das ist vor der Default-90-s-Stale-Schwelle **kein Nachweis dauerhaft regelmäßigen Empfangs**, kein physischer aktiver Charging/Discharging-PASS und keine Garantie, dass der Zustand stabil blieb. Spätere Wiederstörung nicht belegt. Der Feldbericht vom 13.11. bleibt `V18_2_0_GENERAL_FIELD_ACCEPTANCE=FAIL_TOOL_CONTRACT`, Care-Wirkung `NOT_EVALUABLE`.

**Priorität/Implementierungsgrenze:** Die neue Diagnose-/UX-Erweiterung ist als **Pflicht im nächsten regulären Release** fachlich angenommen, ihre technische Ausgestaltung muss aus den unveränderten V18.2.0-Sources und `FEATURE_DATA_DEPENDENCY_GATE` spezifiziert werden; **kein** Produktcode, Installer, Firmware, ZEC-Konfiguration, Raspberry Pi oder CP58 dadurch verändert. Ältere Ledgerstände bleiben vollständig referenzierbare Provenienz. Freigabe für den allgemeinen Kommunikationsarchitektur-/Settings-Refactor bleibt ausstehend. In V18.3.0-Block A entfällt A4 als Neuentwicklung.

## Neuer verbindlicher V18.3.0-Planungspunkt – Release-Paketierungsbereinigung / Gate (13.11.2026)

### Datierte Originalfundstelle (kein aktueller Ledgerstatus): `ZEC-BL-DEP-PACKAGING-GATE-001` – Schlankes Installationspaket, getrennte Source-/QA-Artefakte und verpflichtendes automatisches Package-Gate

- **Historischer Status (Originalangabe):** `OPEN / NEW_CANONICAL_ID / NEXT_REGULAR_RELEASE_MANDATORY / SPEC_DRAFT / NO_PRODUCT_SOURCE_AUTHORIZATION / NOT_IMPLEMENTED`. **Priorität P0 für Release-Freeze**, nicht als unabhängiger Hotfix; nächstes reguläres Release vorläufig **V18.3.0**. Keine Änderung an den veröffentlichten V18.2.0-Bytes.
- **Realer Ausgangsbefund:** `zendure_controller_v18_2_0.zip` ist 40.608.898 Bytes groß. Byteaudit ergibt 112 SHA-identische Inhaltsgruppen mit 337 beteiligten Dateien (12.110.138 rohe redundante Bytes); zusätzlich zwei alte UML-Kandidatenatlanten mit jeweils 73 Dateien neben dem kanonischen Atlas, historische CP-SHA-Manifeste sowie QA-/Bild- und Lernwerkzeug-Artefakte. Inhaltliche Abhängigkeiten einzelner Dateien sind **vor** dem Auslagern zu prüfen; die Kategorien überlappen und dürfen nicht additiv als garantierte Einsparung behauptet werden.
- **Zielvertrag:** (1) schlankes *vollständig installierbares* Produktpaket mit benötigten Runtime-/Installer-/Supportbestandteilen, aktueller gültiger Dokumentation, kanonischen UML-/Datenblatt-/Manifestbelegen; (2) **vollständiges Sourcecheckpoint-ZIP** mit allen Sources, Tests, Dokumentationen, Manifesten und Entwicklungsartefakten; (3) **separates QA-/History-/Evidence-ZIP** mit sämtlichen ausgelagerten historischen Belegen samt Hash, Herkunfts- und Releaseindex. Kein faktischer Verlust von Source-, Test- oder Historienbelegen, keine Löschung von Master-Ledger-/Provenienzpunkten.
- **Automatisches zwingendes Release-Gate:** Verzeichnis-/Dateiklassen-Whitelist, eindeutige Dokumentations-/UML-Kanons, Byte-SHA-Duplikate und kontrollierte explizite Ausnahmen, unerwartete CP-/Screenshot-/QA-Artefakte, vollständige Produkt-/Installer-/Support-/Testabhängigkeiten, Manifest-/SHA-/ZIP-CRC, Installer-/Fresh-Extract-Funktionsfähigkeit, quantitative ZIP-Größen-/Delta-Berichte gegenüber V18.2.0 und Erklärung jeder auffälligen Erhöhung. Bei ungeklärter erheblicher Mehrgröße oder Artefaktdubletten **RELEASE_HOLD**; kein willkürliches generelles Größenlimit bei begründetem Bedarf. Absicherung mit positiven/negativen Manipulations-, Missing-Dependency- und Ausnahmetests.
- **Gate-/No-Drop-Vertrag:** Vor jedem Auslagern Originalabbild, Datei-/SHA-Inventar, benötigte Referenzen, Quell-/Zielartefakt, unabhängige Archiv-/Bibliotheks-Rücklesung und `BACKLOG_NO_DROP_GATE`. Paketklassen, Release-Gates und Ledger-ID in `06`/V18.3.0-Produktionsspezifikation und Software-QA dauerhaft verankern. `CHECKPOINT_LIBRARY_GATE` bleibt unverkürzt gültig. Alte Checkpoint-/UML-/QA-Historie als geprüfte Provenienz erhalten.
- **Scopegrenze:** User-Freigabe für Planung und verpflichtende Berücksichtigung der A7-Anforderung; **keine** zusätzliche Source-/Releasefreigabe. Die tatsächliche Bereinigung und Gateimplementierung beginnen erst nach Freigabe der gemeinsam finalisierten Produktionsspezifikation.


## 13.11.2026 – Herstellerkalibrierung, MQTT/HTTP, Settings: verifizierte Quellenkanonisierung ohne Produktentwicklung

**Einordnung / Releasegrenze:** Vom Nutzer freigegeben zur **Dokumentations- und Backlogübernahme** des Originalübergabepakets `ZEC_HANDOVER_MQTT_SOCSTATUS_KALIBRIERUNG_KOMMUNIKATION_20261113.md`. Die darin referenzierte Entwicklungsposition CP52 ist **historischer Übergabezeitstand**, nicht aktueller Freeze. Verifizierte veröffentlichte Sourcebasis ist V18.2.0 (`v18.2.0-20261112`, SHA256 `a6c4d54301759cceffc0e0a82d932ef75d231a6a53d5f539d0340b47b394fa9d`, CP58 als letzter Produkt-Sourcefreeze), real per Installer am 12.11. installiert; formale Feldabnahme 13.11. `FAIL_TOOL_CONTRACT` bei 30 positiven Betriebseinzelprüfungen, physische Care-Wirkung `NOT_EVALUABLE`. **Keiner dieser neuen Punkte** erweitert V18.2.0, löst ein Einzelrelease aus oder ist ein V18.2.0-Releaseblocker. Nach Abschluss der formalen V18.2.0-Feldfreigabe und nach erneuter Source-/Projektquellensynchronisation: gemeinsame neue detaillierte Produktionsspezifikation, dann gesonderte Entwicklungsfreigabe.

### Datierte Originalfundstelle (kein aktueller Ledgerstatus): ZEC-BL-BATCARE-MFR-CALIBRATION-001 – Herstellerseitige Kalibrierung erkennen und konfliktfrei mit ZEC betreiben

- **Historischer Status (Originalangabe):** `OPEN / EVIDENCE_CONFIRMED_PARTIAL / SPEC_NEEDED / NEXT_DEVELOPMENT_RELEASE_SPEC_SCOPE / NO_PRODUCT_SOURCE_AUTHORIZATION / NOT_IMPLEMENTED / NOT_V18_2_0_RELEASE_BLOCKER`. Eigenständiger Punkt, **nicht** B02 und keine ZEC-eigene automatische Kalibrierladung.
- **Bestätigte Übergabeevidenz (12.11.2026, realer AC+):** `GET /properties/report`: `socStatus=0`, `batCalTime=60`, `electricLevel=20`, `smartMode=1`, `acMode=2`, `inputLimit=0`, `outputLimit=0`, vier abgefragte Leistungswerte je `0`, `socLimit=0`. `GET /rpc?method=HA.Mqtt.GetStatus` meldet `connected=true`, ohne Broker-/Cloud-/Gateway-/Credentialbeleg. Zwei unabhängig geschilderte V18.1.1-MQTT-Diagnosemitschnitte zeigen `Zendure/sensor/<deviceId>/socStatus` mit Klartext **`idle`**, in einem Fenster ca. 6-s-Wiederholung; Diagnose beim Export `deaktiviert` ist kein Beleg persistenter produktiver Subscription. Die HTTP- und MQTT-Rohdateien wurden in dieser Quellenfortschreibung nicht neu am Gerät erhoben; maßgeblich ist der unveränderte Originalübergabebeleg.
- **Aktueller Sourceabgleich V18.2.0:** `mqtt_bridge.py`, `zendure_local_api.py` und `controller_logic.py` enthalten keinen produktiven `socStatus`-Consumer. Diagnostische `Zendure/#`-Sichtbarkeit ≠ produktiver gerätegebundener State-/Command-/Historienpfad. `socStatus=0`/`idle` ist ein Normalhinweis, aber **keine beobachtete Kalibrierung**. ZenSDK beschreibt numerisch `0=normal`, `1=calibrating`; das tatsächliche **MQTT-Klartextmapping für aktiven Zustand ist unbestätigt** und muss am realen Mapping/Code überprüft und synthetisch getestet werden; unbekannte Strings/Zahlen niemals als `idle` normalisieren. Keine HTTP-Pflicht als Runtimevoraussetzung.
- **Fachliches Ziel A – MQTT-first-Aufnahme:** `socStatus` als reguläre, geräteidentitätsgebundene MQTT-Telemetrie; Roh-/Klartextvalidierung, Payload-/Mappingversion, getrennte Distinct- und Frischebeobachtungen, Quellzeit/Alter, `NORMAL|CALIBRATING|UNKNOWN`, Missing/Stale/Invalid/Restart/Reconnect/Devicewechsel. Sichtbarkeit Status/Experte und dedupliziertes Journal; Historie/Graph/Analyse nur bei eigenem belegtem Persistenz-/Retention-/Backfillvertrag. Gewöhnliche MQTT-Frequenz/Logger nicht künstlich erhöhen; keine zusätzliche HTTP-Laufzeitpflicht. Negativnachweis keine Nebenwirkungen bei `NORMAL/UNKNOWN`.
- **Fachliches Ziel B – Hersteller-Arbitration (noch zu spezifizieren):** Eine fremdinitiierte Kalibrierung mit realer AC-Ladung *kann* in AUTO zur Gegenentladung bzw. zu Mismatch-/Resync-Interaktionen führen; das ist **eine plausible, quellbezogen im nächsten Sourcefreeze zu revalidierende Konfliktkette**, keine natürlich nachgewiesene AC+-Episode. Bei zuverlässig bestätigter Kalibrierung darf eine neue Policy wirtschaftliche automatische Gegenentladung allein zur Kompensation der Herstellerladung verhindern; laufende ZEC-Entladeintentionen, beabsichtigte Neutralisierung und kontrollierte Wiederaufnahme nach Ende explizit entscheiden. Herstellerstatus allein beweist weder AC-Netzbezug, Energiepfad, Commandrichtung noch Triggergrund. STOP_HOLD, MIN-/MAX-SOC, SAFE_STATE, BMS-/Hardware-/Temperatur-/Freshnessgrenzen, SmartMode, Limit-Readbacks, Command-Wirkungsprüfung, 0-W-Neutralisierung, Recovery, normale symmetrische Cross-Charge-Safety und vorhandene eng begrenzte Battery-Care-Notladeausnahme bleiben wirksam; kein pauschales Mismatch-Ignorieren, keine automatische Hersteller-Netzlade-/Cross-Charge-Ausnahme und keine zweite Commandinstanz.
- **Prüf-/Evidenzmatrix:** Synthetische Folgen für `idle`, nachgewiesenes aktives Mapping, fehlende/stale/ungültige Payload, Restart/Reconnect/Devicewechsel, AUTO/NIGHT/MANUAL/STOP, Battery Care/Fast Capture, unterschiedliche Freshness/Quellen, anfordernde vs. tatsächliche AC-/Packleistung/Netzbilanz/SoC-Trend, bestätigte/nicht bestätigte/verspätete Lade-/Entladewirkung, Primärspeicher-Cross-Charge, fremde Limit-/SmartMode-/ACMode-Readbacks, Mismatch-/Resync-/Late-Effect-Latches. Nach Analyse-Regelwerk getrennte **Zustands-, Rechen-, physische Wirkungs- und Recovery-Evidenz**. Natürliche Herstellerkalibrierung später ergänzend als Feldtest; keine Voraussetzung für source-seitige Entwicklung. Ohne echte Naturepisode `NOT_EVALUABLE`, niemals fingierter Hardware-PASS.
- **Timing-/Semantikfragen:** `batCalTime=60` ist laut **externer ioBroker-Interpretation mutmaßlich 01:00 Uhr (Minuten seit Mitternacht)**, nicht belegte Kalibrierdauer, 60-Stunden-/Tage-Periodizität oder 30-Tage-Firmwaretrigger. Hersteller-/Firmware-/Modellvertrag und reale Zeitbedeutung offen; keine Schreibbefehle und keine Änderung von `batCalTime`. Public Research (ZenSDK, Zendure-HA, ioBroker, lokale HA-Integration und Community) nur *Prüfhinweise*, nicht automatisch harte ZEC-Semantik. Quellen: `https://github.com/Zendure/zenSDK/blob/main/docs/en_properties.md`, `https://github.com/Zendure/zenSDK/pull/55/files`, `https://github.com/Zendure/Zendure-HA`, `https://github.com/nograx/ioBroker.zendure-solarflow`, `https://github.com/Utini2000/Zendure-Solarflow-Local-HomeAssistant`, `https://flarum-eu.zendure.tech/d/21720/1`. Keine abgeschlossene Kalibrierungsdauer, Firmenpriorität oder NetzkWh behaupten.
- **No-Drop-Bezug:** `ZEC-BL-BATCARE-FULLSOC-OBS-001` bleibt die eigenständige 100-%-Beobachtungsfunktion; `ZEC-BL-BATCARE-CALIBRATION-AUTO-001` bleibt ausdrücklich `DEFERRED / NO_NEXT_RELEASE_IMPLEMENTATION`, eine andere mögliche **ZEC-eigene vierte Ladestufe**. Keine implizite Zusammenführung oder Implementierungsfreigabe.

### Datierte Originalfundstelle (kein aktueller Ledgerstatus): ZEC-BL-ARCH-ZENDURE-COMMS-001 – Rollen/Parität von MQTT, HTTP und genau einem Command-Owner

- **Historischer Status (Originalangabe):** `OPEN / ARCHITECTURE_SPEC_NEEDED / NEXT_DEVELOPMENT_RELEASE_SPEC_SCOPE / EVIDENCE_GAP_TOPOLOGY / NO_SOURCE_AUTHORIZATION / NOT_V18_2_0_RELEASE_BLOCKER`.
- **Verifizierte Source-/Evidenzgrenze:** V18.2.0 besitzt MQTT für vollständige Command-/Readback-/Safety-/Recovery-Autorität; der optionale lokale HTTP-`/properties/report`-Weg ist Diagnostik plus getrennte Backgroundworker-Telemetrie/Fallback, **kein** voller HTTP-only-Controlpfad. MQTT-only-Regelbetrieb ist ein Istvertrag, nicht automatisch Cloudbetrieb. `HA.Mqtt.GetStatus connected=true` und Topicfamilie `Zendure/sensor/…` beweisen keine vollständige Broker-/Gateway-/native ZenSDK-Verbindungstopologie und keine Gleichwertigkeit aller Quellen. Konkrete Quelle/Netzpfade neu am V18.2.0-Nachfolger abgleichen.
- **Zielarchitektur (zunächst Entwurf):** (a) Transport-/Protokolladapter, (b) Geräte-Property-Modell mit Entity/Raw/Valid/Fresh/Stale/Sourcezeit/Provenienz, (c) deterministische Quellenarbitration mit per-Feld-Vorrang bei Konflikt/ungleichem Quellenalter, (d) **ein einziger** Command-Owner samt Readback/Neutralization/Recovery. Primärer Befehlsweg, primärer Telemetriepfad, optionale HTTP-Diagnose/Fallback und tatsächliche Wirksamkeit getrennt in UI/Expertendiagnose. Kein konkurrierender zweiter Publisher oder automatisch hinzugeschalteter Command-Transport.
- **Offene Querschnittsprüfung:** vollständige MQTT-/HTTP-Producer-/Consumer-/Feldparitätsmatrix für alle zur Regelung nötigen Properties; MQTT darf keine versteckte HTTP-Pflicht bekommen. Pro Property Reihenfolge, Zeit-/Altersvalidität, Fehler-/Reconnect-/Restart-/Devicewechsel, stale/gegenseitige widersprüchliche Readbacks und deren Safety-/Mode-/Commandfolgen prüfen. Prüfspezifisch `ZENDURE_LOCAL_API_TELEMETRY_FALLBACK_ONLY`: vorhandener V18.1.1-Audit notierte, dass einige Geräte-Readbacks im HTTP-Snapshotpfad *vor* der SoC-/Leistungs-Fallbackentscheidung verarbeitet werden; die heutige Sourcewirkung erst neu belegen, nicht einheitlich behaupten. Keine blockierenden Web-/Polloperationen im 3-s-Regelzyklus; Performance- und Pi-Ressourcenvertrag beachten.
- **Offene Optionen ohne Umsetzungsfreigabe:** native lokale MQTT-Anbindung ohne eventuellen Gateway-/Übersetzungsdienst nur nach Machbarkeit, realer Topologie und Nutzen-/Risikovergleich; Existenz eines Gateways ausdrücklich **unbewiesen**. HTTP-only inkl. Schreib-/Command-/Recoveryqualität ist **keine** aktuelle Pflicht; gesonderte Entscheidung nur bei nachgewiesen gleichem Sicherheits-, Zeit- und Funktionsvertrag und echtem Zusatznutzen. Keine pauschale Controller-Neuentwicklung ohne Mehrwertbeleg.

### Datierte Originalfundstelle (kein aktueller Ledgerstatus): ZEC-BL-SETTINGS-ZENDURE-COMMS-001 – transportbezogene Settings vereinfachen, kontrollierte Breaking Changes

- **Historischer Status (Originalangabe):** `OPEN / USER_DIRECTION_APPROVED / SPEC_NEEDED / NEXT_DEVELOPMENT_RELEASE_SPEC_SCOPE / NO_SOURCE_AUTHORIZATION / NOT_V18_2_0_RELEASE_BLOCKER`.
- **Heutige Quellen:** `settings_registry.py` in V18.2.0 enthält `ZENDURE_LOCAL_API_ENABLED`, `ZENDURE_LOCAL_API_USE_FOR_TELEMETRY`, `ZENDURE_LOCAL_API_TELEMETRY_FALLBACK_ONLY`, `ZENDURE_LOCAL_API_SOC_PRIORITY`, Local-IP, Poll-/Timeout-/Backoff-/Kontroll-Timeout-Schalter. Die teils gleichzeitigen/überlappenden Gültigkeiten und Beschreibungen müssen am effektiven Konfigurations-/Snapshot-/UI-Pfad auditiert werden; nicht allein aus Namen heraus einen Defekt behaupten.
- **Fachliches Zielbild, keine bereits finalisierte Optionsliste:** klare Auswahl etwa `MQTT primär`, `MQTT + HTTP-Fallback`, optional `HTTP als Telemetriequelle (ohne HTTP-only-Schreibsteuerung)`, getrennte manuelle Diagnose, nur notwendige Expertenparameter; Quelle und tatsächlichen Command-Owner nachvollziehbar auf Status und Expertensicht zeigen. Eindeutige Priorität/Default-/Applicability-/Disabled-/Restart-/Fehler-/Stale-Kombinationen in neuer Spezifikation entscheiden. Keine automatische Geräte-/HTTP-Abfrage zur Normalfunktion des `socStatus`.
- **Explizite Nutzerentscheidung:** Der derzeitige Einzelanwender erlaubt **bewusste, vorher besprochene Breaking Changes** an Settings, Schaltern und internen Verträgen; unnötige dauerhafte Legacy-Kompatibilität ist kein Selbstzweck. Das ist **keine Blanket-Freigabe**, automatisch aktive Einstellungen, produktive Nutzerwerte oder Defaults rückwirkend umzuschreiben. Übergang als explizite Migration oder bewusst vom Nutzer freigegebener Reset, vorheriger Preview/Config-Backup, wirksame Einstellung vs. gespeicherte, Whole-File/CAS/Secret-Safety und sicheres Rollback/Restore müssen nachvollziehbar geprüft werden.
- **Unantastbarer Datenbestand:** bestehende Messdatenhistorie und alle Zeitreihen, SQLite-/Measurements- und Operational-Journal-DBs, Graphhistorie, Config-Timeline einschließlich historischer unbekannter Gültigkeit, Backfill-/Retention-Entscheide, Export-/Diagnose- und Feld-/Releasebelege sowie Backup-/Restorefähigkeit. Alte Codes/Werte niemals ohne Beweis in neue Semantik rückwirkend umdeuten oder löschen; notwendige Schemaänderungen migrations-/downgrade- und rollbacktestpflichtig. `FEATURE_DATA_DEPENDENCY_GATE`, `BACKLOG_NO_DROP_GATE` bei Quellenhistorie, dokumentierte Delta-/Negativtests unverändert verbindlich.
- **Offene Entscheidung:** tatsächlich zugelassene Breaking-Change-Tiefe, Auswahl-/Migrationsmodell, alte Konfigurationskompatibilität beim Rollback und Hardware-/Profilwechsel werden erst in der gemeinsam freizugebenden Produktionsspezifikation verbindlich festgelegt. Keine selbstständige neue Release- oder Systemdefaultpolitik.

### Existierende Ledger-IDs: additiver Befund, kein Ersatz und kein Duplikat

- **`ZEC-BL-BATCARE-FULLSOC-OBS-001` / B01 – Status unverändert:** Nutzer berichtet, dass trotz `MAX_SOC_PERCENT=99 %` bei Überschuss regelmäßig **100 % SoC** angezeigt werden. Das ist reale Nutzerbeobachtung, **kein** Nachweis einer Herstellerkalibrierung. Geräte-`socSet=100` unterscheidet sich von der ZEC-Softwaregrenze `MAX_SOC_PERCENT=99`. Denkbar sind SOC-Rundung, getrennte Ladeziel-/BMS-Semantik, Verzögerung, Restladung, SOC-Referenzkorrektur – **Hypothesen**, keine bestätigte Kausalität. Der historische Grund für ZEC-99-%-Wahl ist nicht hinreichend belegt; mögliche Schonung/BMS-Endbereich-/Konfliktminderung **nicht** mit einer echten 99-%-Hysterese gleichsetzen. Vor einer neuen Entscheidung Quellpfad und natürliche 98–100-%-Episoden prüfen. **Vorläufig keine Max-SoC-Wertänderung** und keine automatische SoC-/Netzladekalibrierung. Das in B01 bereits beschriebene optionale read-only `socStatus` ist nur die Vorgängeridee; der neue reguläre MQTT-/Arbitrations-Scope gehört ausschließlich in `ZEC-BL-BATCARE-MFR-CALIBRATION-001`.
- **`ZEC-BL-BATCARE-CALIBRATION-AUTO-001` / B02 – ausdrücklich eigenständig und zurückgestellt:** vierte, von ZEC selbst beauftragte automatische Kalibrierladung bleibt `DEFERRED / NO_CODE_AUTHORIZATION / NO_NEXT_RELEASE_IMPLEMENTATION`; **nicht** als Herstellerkalibrierungs-Koexistenz umetikettieren, keine automatische Ladung/Netzfreigabe aus der neuen Herstellertelemetrie ableiten.
- **`ZEC-BL-BATCARE-001`** (bestehende Care-Policy), vorhandene Command-/Safety-/Settings-/Diagnose-IDs und die übrigen historischen/offenen 05-Punkte bleiben in Bestand und Wirkung unverändert. Neue Aufgaben dürfen weder eine Battery-Care-Notlade-/Cross-Charge-Ausnahme ausweiten noch die 28 V18.2.0-Dependency-Kanten rückwirkend verändern.

**Vollständige Themenreconciliation:** (H01) reale `socStatus`-/`batCalTime`-/`HA.Mqtt.GetStatus`-Rohmeldungen → Hersteller-Ledger; (H02) zwei `idle`-Mitschnitte, ~6-s-Wiederholung und Diagnose-Deaktivierung → Hersteller-Ledger; (H03) ZenSDK numerisch/aktive MQTT-Payload unbewiesen → Hersteller-Ledger; (H04) natürliche AC-Kalibrierung/Netzphysik offen → Hersteller-Ledger; (H05) MQTT-first-Ingest, Event-/UI-/Historienvertrag → Hersteller-Ledger; (H06) AUTO-Arbitration, Safety, STOP/Cross-Charge, Recovery → Hersteller-Ledger; (H07) synthetische/physische Negativ-/Feldnachweise → Hersteller-Ledger; (H08) MQTT-/HTTP-/Commandrollen, Quellenparität, Fallback/Readback → Architektur-Ledger; (H09) native lokale MQTT-Option, HTTP-only Schreiboption → Architektur-Ledger; (H10) HTTP-Schalter/UX/Breaking/Migration → Settings-Ledger; (H11) Schutz von Historien/Retention/Backup → Settings-Ledger und 01/06; (H12) 99/100-%-SOC, `socSet` und ungeklärte 99-%-Historie → bestehender B01; (H13) `batCalTime`/30-Tage-Hypothese → Hersteller-Ledger; (H14) ZEC-eigene B02 bleibt deferred → bestehender B02; (H15) externe Hersteller-/Integrations-URLs als nichtnormative Prüfreferenzen → Hersteller-Ledger; (H16) Zukunftsrelease/erst später Spezifikation und Sourcefreigabe → alle drei neuen Ledgerpunkte und Prozessquellen. **`HANDOVER_LEDGER_COVERAGE=16/16`, `LEGACY_LEDGER_ID_SET_PRESERVED`, keine bestehende Ledger-ID gelöscht, keine Quelle entfernt.** Für diese rein additive Fortschreibung ist das formale Entfernungs-`BACKLOG_NO_DROP_GATE` nach `01` §6a **NOT_APPLICABLE**; der inhaltliche Übergabe-`NO_DROP_RECONCILIATION=PASS`. Originalübergabe wird zusätzlich unverändert im Aktualisierungspaket archiviert.



## V18.2.0 – Nachinstallation 13.11.2026: drei neue Feld-/UI-Punkte für nächsten regulären Release

### Datierte Originalfundstelle (kein aktueller Ledgerstatus): ZEC-BL-UI-GRAPH-TOOLBAR-STATUS-001 – Graph-Statusleiste schneidet Texte ab

- **Historischer Status (Originalangabe):** `OPEN / P2_UI / FIELD_CONFIRMED / NEXT_REGULAR_RELEASE_MUST / NOT_IMPLEMENTED / NO_STANDALONE_HOTFIX`.
- **Provenienz:** Nutzerseitiger Desktop-Screenshot von V18.2.0 am 13.11.2026; rechts neben „Aktualisieren“ werden das Ladebadge („Daten werden …“) und das aktive Zeitraum-/Runtime-Badge (`Gestern · …`) sichtbar mitten in ihrer Aussage abgeschnitten. Der veröffentlichte Sourcecode `graph_ui/page.py` erstellt `gfRuntimeBadge`, `gfLoadBadge` und optional `gfBusyBadge`. `static/graph_v14_1.css` setzt `.gf-toolbar-status` auf feste 278 px und weitere Maximalbreiten von 82/180 px mit `overflow:hidden;text-overflow:ellipsis`. Die Ursache ist kein ausschließlich mobiles Problem.
- **Ziel nächstes reguläres Release:** Status-, Fortschritts- und Zeitraumlabels unabhängig vom Widget-/Fensterlayout verständlich darstellen; Flex-/Grid-Größen, Umbruch bzw. zugängliche gekürzte Texte situationsgerecht regeln. Kein überdecktes oder abgeschnittenes Kernsignal, kein pauschales Weglassen eines gleichzeitig wichtigen Ladezustands; vollständiger Inhalt muss bei Platzmangel zugänglich sein. Standard/Experte, Desktop/Mobile und Loading-/Erfolgs-/Fehler-/Nachladezustände gezielt browserprüfen. Keine Regler-/Command-/Safetyänderung und kein Einzelrelease.

### Datierte Originalfundstelle (kein aktueller Ledgerstatus): ZEC-BL-UI-ZEC-UPTIME-001 – eigene ZEC-Laufzeit in Karte Systemressourcen

- **Historischer Status (Originalangabe):** `OPEN / P2_UI / USER_REQUESTED / NEXT_REGULAR_RELEASE_MUST / NOT_IMPLEMENTED / NO_STANDALONE_HOTFIX`.
- **Nutzeranforderung:** Separate **„ZEC-Laufzeit“** ober-/unterhalb der bestehenden **„Systemlaufzeit“** auf der Statuskarte **„Systemressourcen“** anzeigen. Host-Neustartzeit und Neustart des ZEC-Controllers dürfen nicht vermischt werden. Gewünscht ist die tatsächliche Laufzeit des ZEC-Dienstes seit dessen letztem Start, nicht bloß das Prozessalter des Browsers oder die Pi-Uptime.
- **Sourcebasis:** `status_page_v2.py` definiert aktuell nur die Systemlaufzeitzeile; `static/status_v2.js` zeigt `resources.system_uptime_s`. `state.py`/`web_ui.py` enthalten bereits den Controller-Snapshotwert `uptime_seconds` für den Healthpfad. Vor Integration wird der korrekte durchgängige Statusdatenvertrag, dessen Frische und Instanz-/Restartgrenze geprüft. Kein zusätzlicher Geräte- oder Hardwarepoll, keine neue Persistenzpflicht.
- **Exit:** Format/Labels auf Mobile und Desktop (Standard/Experte), fehlende/stale Werte ehrlich `—`/nicht verfügbar, ZEC-only-Restart setzt ZEC-Uptime zurück, Linux-Uptime bleibt erhalten, Pi-Reboot setzt beide zurück; keine Beeinflussung von Safety/Readiness/Steuerung. Umsetzung ausschließlich mit nächstem ohnehin regulären Release.

### Datierte Originalfundstelle (kein aktueller Ledgerstatus): ZEC-BL-DIAG-V18_2_FIELD-READINESS-001 – Feldtool verwendet veralteten RC1-Readiness-Vertrag

- **Historischer Status (Originalangabe):** `OPEN / P1_QA_INTEGRITY / FIELD_TOOL_DEFECT_CONFIRMED / NEXT_REGULAR_RELEASE_MUST / NOT_IMPLEMENTED`.
- **Originalbeleg:** Nutzer-Ausgabe vom 13.11.2026, `tools/v18_2_field_acceptance.py --phase normal --expect-primary-profile modbus_template`, Reportpfad `/home/pi/Downloads/ZEC_V18_2_0_FIELD_ACCEPTANCE_20261113_092031.json`. 30 unabhängige Funktionschecks PASS, `battery_care_physical_effect=WARN/NOT_EVALUABLE`, einzig `v18_2_0_release_readiness=FAIL:RELEASE_HOLD`. Fehlerliste: `RELEASE_DOCUMENT_MISSING` für `RELEASE_INFO_V18_2_0.md`, `TECHNICAL_NOTES_V18_2_0.md`, `BUILD_VALIDATION_V18_2_0.md`; `RELEASE_ENTRYPOINT_MISMATCH` für `README.md` und `docs/INDEX.md`; `INSTALLATION_GUIDE_ENTRYPOINT_MISMATCH`. Altes `tools/verify_release_identity_readiness.py` fordert RC1-Pfade/-Inhalte statt des im unveränderten Originalrelease bereits erfolgreich geprüften aktuellen Gates `tools/v18_2_0_release_final_gate.py`. **Formaler Gesamtstatus bleibt FAIL** und darf nicht ohne neue belegte Abnahme in PASS umgedeutet werden. Der Nutzer hat das vollständige FAIL-Objekt, nicht das Original-JSON als Datei, übertragen.
- **Korrekturpflicht nächstes reguläres Release:** Read-only Feldtool mit current-build Manifest-/Build-Evidence-/Releasevertrag und Installer-Abnahme synchronisieren, keine historischen RC1-Literale mehr als Voraussetzung des veröffentlichten Builds. Schutz gegen gefälschte/tamperte Evidenz, negative RC1-/Release-HOLD-/Manifest-Missing- und falsche Build-ID-Fälle erhalten; positive echte freigegebene Releases und vorherige gültige Feldfälle prüfen. Keine Absenkung der Safety-/Installer- oder Rollbackgates; isolierte Funktionstests und echte Pi-Feldabnahme getrennt. Ursprüngliche fehlerhafte JSON-/Terminalevidenz als Provenienz erhalten; keine stillschweigende Reinterpretation. Verwandte ältere, bereits geschlossene `ZEC-BL-DIAG-FIELD-001` bleibt unverändert und wird nicht wiedereröffnet.

**Relevante Release-Identität:** Produktiv laut Nutzerinstallation V18.2.0 / `v18.2.0-20261112`, Originalrelease SHA256 `a6c4d54301759cceffc0e0a82d932ef75d231a6a53d5f539d0340b47b394fa9d`. ZEC-Runtime `FULL_READY`, Installerbericht/Backup und übrige Runtime-Checks PASS. Reale physische Battery-Care-Grid-/Emergency-/Recoverywirkung weiterhin `NOT_EVALUABLE`. Keine Produkt-Source-/Pi-Änderung in dieser Nachtragsphase; CP58 bleibt letzter vollständiger Produktquellencheckpoint. **No-Drop:** Alle bisherigen Ledgertexte/IDs unterhalb bleiben unverändert; `BACKLOG_NO_DROP_GATE=NOT_APPLICABLE` (keine Bereinigung), `FEATURE_DATA_DEPENDENCY_GATE=REQUIRED` vor Umsetzung.


## V18.2.0 – reale Feldfunde nach Installation 12.11.2026: dauerhafte Backlogfortschreibung

### Datierte Originalfundstelle (kein aktueller Ledgerstatus): ZEC-BL-UI-GRAPH-CARE-LANE-001 – Battery-Care-Panel in Graph-Lane-Layout integrieren

- **Historischer Status (Originalangabe):** `OPEN / USER_APPROVED / NEXT_REGULAR_RELEASE_MUST / NO_STANDALONE_HOTFIX / NOT_IMPLEMENTED`.
- **Provenienz:** Nutzerseitiger iPhone-Graph-Screenshot 12.11.2026 nach regulärem Update auf V18.2.0; fehlende ↑/↓/Einklapp-Pfeile am `Battery Care – Schutz-/Ladeepisoden`-Panel, im Vergleichs-Panel sichtbar. Sourceaudit am **unveränderten** veröffentlichten V18.2.0-Paket: `graph_ui/page.py` Care-Section ohne `data-gf-lane`, `static/graph_v14_1.js` `LANE_IDS` nur `power/soc/state/comparison`, Care statisch vor Vergleich.
- **Freigegebene Änderung (nächstes ohnehin reguläres Release):** Gleichwertiges Verschieben nach oben/unten, Einklappen/Ausklappen und persistente Reihenfolge für Care; bestehende 4 Bereiche, gespeicherte Layouts, Mobile/Desktop, Touch/Keyboard, Wiederherstellung früherer Einstellungen sowie fünf Graph-Untersuchungen regressionssicher beibehalten. Kein Eingriff in Regler/Safety/Commands oder Care-Kausalbeweise. **Kein eigenständiges V18.2.1 ausschließlich hierfür erstellen.** Die nächste tatsächliche Releaseversion wird erst bei bundelnder Releaseplanung festgelegt.
- **Exit:** Reale/mobile und Desktop-Browser-Abnahme, persistierte Layoutmigration inklusive unbekannter/alter Reihenfolgen, Wiederöffnen, Barrierefreiheit, bestehende Untersuchungen und Graph-Funktion regressionsgeprüft. Produktive V18.2.0-Bytes bleiben unverändert.

### Datierte Originalfundstelle (kein aktueller Ledgerstatus): ZEC-BL-UI-SOC-DAY-PRIMARY-LIMITS-001 – Primärspeicher-Grenzen im Tagesgraph historisch korrekt versorgen

- **Historischer Status (Originalangabe):** `OPEN / P2_UI_DATA_TRUTH / CONFIRMED_PRODUCER_CONSUMER_GAP / NEXT_REGULAR_RELEASE_TARGET / IMPLEMENTATION_SCOPE_PENDING_APPROVAL`.
- **Provenienz:** Nutzerseitiger iPhone-Screenshot 12.11.2026, Tooltip zu 12.11. 00:00 mit vorhandenem SMA Sunny Island SoC=27 % und `SoC-Grenzen: —`; laut Nutzer auch Desktop. Unveränderte Release-Source `static/status_v2.js:805` erwartet für gültige Primärgrenzen **beide** `primary_min_soc`/`primary_max_soc` in `config_segments[]`; V18.2.0 `graph_config_timeline.py::overlay_from_parameters`, Persistenzschema und Segment-Builder erzeugen diese Felder nicht. Das bisherige `—` ist bei unbekannter Historie korrekt, als **dauerhafter Consumer ohne Producer** aber eine Featurelücke. Bestehende historisch gespeicherte Zendure-/Care-Konfiguration bleibt unabhängig korrekt.
- **Fachliche Lösung vor Implementierung zu präzisieren:** Prüfen, ob für betroffene historische Zeitpunkte hinreichend zeitgebundene Primärspeicher-Grenzbelege bereits existieren (Modbus-Capability/Validität/Frische, historische Anzeigeobergrenze, Gerätesowie Profil-/Configwechsel, V3-/V4-Snapshots). **Kein** rückwirkendes Übertragen heutiger SMA-Floor-/Anzeigeobergrenzen auf beliebige historische Zeitpunkte, keine erfundenen Standardwerte/BMS-Hardlimits. Wenn Provenienz fehlt, Grenze weiterhin `—`, jedoch sachlich verständlich; getrennte Min-/Max-Verfügbarkeit statt All-or-nothing prüfen. Künftige Speicherung nur ressourcenschonend und versioniert, mit konsequentem `FEATURE_DATA_DEPENDENCY_GATE` (Producer/Consumer, Schema, Retention, Migrations-/Backfillabgrenzung, aktuelle/historische Frische) und negativen Tests für Disabled/kein Primärspeicher/SMA-Profilwechsel/alte Daten.
- **Abnahme:** Historisch bekannter Zeitpunkt zeigt richtige SMA-Grenzen, historisch unbekannter zeigt keine heutigen Werte, partielle Min-/Max-Evidenz korrekt getrennt, responsive Mobile/Desktop gleichwertig. Primärspeicher-SoC-Messung unabhängig davon sichtbar. Regler-/BMS-/Command-Wirkung unverändert. Keine eigenständige Hotfix-Version nur aufgrund dieser UI-Feststellung; Implementierung im nächsten regulären Release nach konkreter technischer Freigabe.

### Care-Graph Stage A / Stage B – Detailbindung

Die fachlichen Anforderungen an Stage-Chain, PV-/HOLD-Wiederanlauf, unabhängige Evidenz und fünf getrennte Nachweisstufen in **B:05:L535-587** sind unverändert verbindlich für Regressionen/Weiterentwicklung der Einzelpunkte GRAPH-BATCARE-EPISODES-001, GRAPH-BATCARE-CONFIG-001, GRAPH-BATCARE-CATALOG-001 und GRAPH-COMMAND-SEQUENCE-001. Beobachtete Stages, Commands, Readback und Wirkung bleiben getrennt; keine Kausalbehauptung aus korrelierten Daten. Alte CP15–18-QA-/HOLD-Status sind ausschließlich Provenienz. **B:05:L588-597** bleibt vollständige fachliche Restpflicht für GRAPH-BATCARE-BALANCE-001: Stufe B separat spezifizieren/freigeben; Wochen-/Saison-/Energie-/Wirkungsbilanzen ohne synthetische Energie und ohne ungeprüfte Attribution. Keine neue Sourcefreigabe.

### Care-Graph – Persistenz, Episoden, Inspector und Kompatibilität

**B:05:L622-708** bindet die originalen technischen Detailanforderungen zu realer ASGI-/Graph-V3-/Journal-Integration, Null-Millisekunden/Invalid-Row-Schranke, Historienkonfiguration, Coverage/Gaps, Stage-/Command-Evidenz, Follow-Navigation, Catalog/Inspector, Tooltip und Reserve-Event-Regression. Diese sind für die zugehörigen Graph-/BATCARE-RESERVE-EVENT-001-Verträge vor Änderungen zu lesen. Historische CP01–13-Entwicklungsfreigaben und damalige Teststatus werden nicht reaktiviert. 04 und die vier Graph-Fachoriginale (00) regeln den aktuellen UI-Vertrag; echte Naturwirkung bleibt in 07 getrennt.

### Genehmigte K/G/B-Einzelentscheidungen

**B:05:L749-811** ist die vollständige datierte Entscheidungskette und unveränderte Detailbindung für UI-STORAGE-CARD-PARITY-001, UI-SOC-CARE-TOOLTIP-001, UI-SOC-DAY-LOADING-001, BATCARE-FULLSOC-OBS-001 und BATCARE-CALIBRATION-AUTO-001. K01–04, K05a/b, K06–07, G01/02/04, B01 im einzeln genehmigten Umfang; G03 Variante A unverändert, optionale Clusterung DEFERRED; B02 DEFERRED / keine neue Ladefreigabe. 04 enthält die operativen Anzeigeverträge. Frühere PENDING-Vorschläge innerhalb des Originals sind durch die dortigen Einzelentscheidungen abgelöst, keine pauschale Genehmigung weiterer sichtbarer Änderungen. Bei Änderungen den exakten betroffenen Detailabschnitt einschließlich Exit-Kriterien lesen.

### Care-/Stale-Findings, Evidenz und Analysewerkzeug

**B:05:L871-904** erhält die vollständigen Finding-/Abnahmekriterien für CTRL-SOC-STALE-RECOVERY-001, BATCARE-PV-STABILITY-001 und DIAG-BATCARE-7D-TOOL-001 einschließlich korrekter V4-/SQLite-/Coverage-/I/O-Grenzen. Kein Controllerdefekt allein aus der PV-Differentialanalyse, kein Hardwareverschleißbeweis; echter Pi-Wiedereinsatz/Naturbelege bleiben offen. **B:05:L905-952** erhält Reservebefund, PV-/Netz-/Notladegrenzen, sechs ursprüngliche UX-Entscheidungen und deren Feldgrenzen; aktuelle K/G/B-Entscheidungen und 04 haben bei abgelösten Anzeigeformulierungen Vorrang. Status der zugehörigen BATCARE-Einzelpunkte oben; reale Evidenz 07.

### Battery Care – vollständiger Controller-/Safety-/Persistenzvertrag

**B:05:L1039-1139** bleibt verbindlicher Detailvertrag unter BATCARE-001 und BATCARE-RESERVE-EVENT-001: saisonale AUTO/NIGHT-Floor-/HOLD-Neutralisierung, PV-Absolutziel ohne Fast-Capture-Doppeladdition/Baseline-Leck, einziger Commandowner, Stufe-2-/Stufe-3-Latch, nur begrenzte wirtschaftliche Cross-Charge-Notladeausnahme, Source-/Readback-/Wirkungstrennung, tatsächliche unabhängig bestätigte Notlade-Nichtwirkung, persistenter Incident auch ohne reguläres Schreibfenster, parallele unabhängige Incidents, Retry/Restart/Schema/Retention und Config-Provenienz. Der gesamte zugehörige fachliche Vertragsumfang ist bei Änderungen zu lesen; historische CP08–27-Status-/Testchronologie nur Nachweis, kein aktueller Auftrag. 03 regelt Schutzvorrang, 04 Darstellung, 07 natürliche Evidenz. EVCC-Notladekollision bleibt offen; keine neue Ausnahme.

### Settings-Hilfe, Layout und Scope-Disziplin

**B:05:L1182-1237** ist die Detailbindung der ursprünglichen Hilfen-/Layout-Findings, der Scope- und Host-Freeze-/Ressourcengrenzen sowie Architektur-/Release-Dokumentationspflichten. UI-Help-/Status-/Settings-Verträge in 04, Prozess und Ressourcen in 01/06, offene CTRL-REFACTOR-001-Idee bleibt separat und nicht freigegeben. Keine unautorisierte Layout-/Designänderung als Refaktorierung tarnen. Datiertes Entwicklungs-/QA-/Feldmaterial bleibt Beleg, nicht aktueller Status.

### Persistenz und Restore

**B:05:L1260-1268** bleibt vollständige Detailbindung zur dokumentierten Persistenz-/Wiederherstellungsreconciliation; 02/06 regeln aktuelle Persistenz- und Deploymentpflichten. Datiertes Prüfresultat nicht als aktueller neuer PASS behandeln.

Die ursprünglichen vollständigen Einzelverträge B:05:L1409-1796 sind unter den jeweiligen aktuellen stabilen IDs oben eingearbeitet. Datiertes Status-/Release-/Sequencingmaterial bleibt Originalprovenienz.


### Graph/Battery Care – vollständiger ursprünglicher fachlicher Scope

**B:05:L2135-2201**, gemeinsam mit den vier in 00 exakt identifizierten Graph-Originalen, bindet sämtliche acht freigegebenen Stufe-A-Teilanforderungen, Abnahmen und Bestandschutzverträge sowie die eigenständige Stufe-B-Restpflicht. Die tatsächliche Matrix enthält 40 Fälle (ursprüngliche Freigabe zählte 36). Aktuelle Einzelstatus oben; alte SPEC_APPROVED-/Sourcefreigabeangaben gelten nur zum Originaldatum. Keine Erweiterung auf Bilanzierung oder neue Kausalitätsentscheidung ohne separate Freigabe.

### Lokale Vendor-Abhängigkeit

**B:05:L2216-2238** erhält die vollständige Chart.js-4.6.1-Auswahl-/Pinning-/Bundle-/Lizenz-/Offline-Regressionsentscheidung sowie die historische CP39–40-Fehler-/Beweiskette. 01/04/06 enthalten den dauerhaft geltenden lokalen Vendor-Vertrag; keine ungeprüfte Update-/ESM-/UMD-Substitution.

### V18.3.0-Entwicklungsreconciliation

**B:05:L2239-2268** erhält die vollständige CP195/196–247-Reconciliation zu Live-Status, Deployment, Security, UI-/Graph-/Comms-/Beobachtungsscopes und GH-Pflichten. CP288 und 07 sind aktuelle Build-/Feld-/Publikationsautorität; die einzelnen Scope-/Abnahmedetails bleiben unter den zugehörigen stabilen IDs und den exakten V0.8-Originalmatrizen (00) gebunden. Keine zusätzliche History-QA-Abhängigkeit, keine pauschale GH-Kantenschließung.

## Historische Nachweis- und Reconciliation-Fundstellen

Die folgenden exakten B-Fundstellen bleiben als Originale erhalten. Neue Implementierungsfreigabe ausschließlich nach aktuellem Status und Scope.

- B:05:L1-42: V18.3.0 reale Feld-/Publikationsfolge und Prävention; Status 07, Prävention oben.
- B:05:L43-107: QA-Prozessincident, V1.0/V1.1, Retention, Ausführungsregeln (aktuell 01/06), CP249/266/273.
- B:05:L108-138: Security/GitHub-Basiswechsel und Publikationsscope; aktuelle Sicherheit 06, REL/SEC oben.
- B:05:L401-534, L598-621, L709-748, L812-870: V18.2.0/1.x technische und Feldprovenienz. Fachliche Carryover-Pflichten in Einzelpunkten und Detailverträgen.
- B:05:L953-1038, L1140-1181, L1238-1259, L1269-1342: V18.0.0/V17.1.x Zwischenstände, ursprüngliche QA-/UI-/Storage-/S3-/Releaseevidenz. Aktueller QA-V1.1-Vertrag ersetzt historischen Testtakt.
- B:05:L1866-2134: vollständige alte Release-, Recovery-, Sequencing- und Finding-Reconciliation, insbesondere Fast Capture, Nacht/MIN_SOC, Parser, alte QA- und Chart.js-Nachweise; einzelne offene Punkte siehe oben.
- B:05:L2202-2215: V18.1.1 technische und Feldbeobachtungen; 07.
- Die 17 Originale und die 140 ausgeschriebenen Ausgangskennungen bleiben exakt reproduzierbar; historisch berichtete 85/87/88/89/90/91-ID-Zahlen bleiben datierte Zählstände, kein neuer Rückwärtsnachweis.

## Exakte ergänzende Originalbindungen und Dispositionen

Diese fundstellenbezogenen Bindungen erhalten die ursprünglichen Einzelanforderungen, Abnahmekriterien, Entscheidungen und Evidenz im jeweils hier bezeichneten fachlichen Geltungsbereich **vollständig**, auch wenn der Originaltext nicht nochmals im aktiven Dokument steht. Vor einer betroffenen fachlichen Änderung ist die genaue Fundstelle nach 00 aufzulösen und vollständig zu lesen. Historische Status-/Versions-/Testzählungen, erledigte Entwicklungsschritte und ausdrücklich supersedierte Vorschläge sind keine neue Freigabe und keine alte QA-Pflicht. Zuständiger aktueller Fachvertrag, 05-Status, 07-Evidenz und nachgewiesene jüngere Entscheidung haben Vorrang. Kein altes Sourceartefakt wird automatisch Implementierungsautorität.

- **R-05-0001-0042 · B:05:L1-42 · CURRENT_AND_HISTORICAL:** Aktuelle Publikation/Feld/CP288; Folgepflichten Release/DEP; ältere pending/HOLD nur historisch. Zuständig: 05; zuständige Verträge 01–07 gemäß Inhalt. Historische Evidenz/Entscheidung mit den ausdrücklich aufgeführten verbleibenden Pflichten.
- **R-05-0043-0107 · B:05:L43-107 · PROCESS_AND_HISTORY:** QA V1.1 Vorrang; QA-Autonomie, Checkpoint/Retention, keine Alt-Testpflicht. Zuständig: 05; zuständige Verträge 01–07 gemäß Inhalt. Historische Evidenz/Entscheidung mit den ausdrücklich aufgeführten verbleibenden Pflichten.
- **R-05-0108-0163 · B:05:L108-163 · SECURITY_AND_V08:** Berechtigung, GH-Review und V0.8-Scope; tatsächliche Publikation 07, Ausnahme 06. Zuständig: 05; zuständige Verträge 01–07 gemäß Inhalt. Vollständige Detailbindung im weiterhin gültigen Scope.
- **R-05-0359-0400 · B:05:L359-400 · UI_SCOPE:** A1–A5 und historische Diagnosen; CP288 Abnahme je Scope. Zuständig: 05; zuständige Verträge 01–07 gemäß Inhalt. Vollständige Detailbindung im weiterhin gültigen Scope.
- **R-05-0401-0496 · B:05:L401-496 · HISTORICAL_TECHNICAL:** CP58–39 Test-/Buildprovenienz; wiederverwendbare Pflichten nicht verwerfen. Zuständig: 05; zuständige Verträge 01–07 gemäß Inhalt. Historische Evidenz/Entscheidung mit den ausdrücklich aufgeführten verbleibenden Pflichten.
- **R-05-0497-0534 · B:05:L497-534 · HISTORICAL_TECHNICAL:** CP34–19 Phase, Source/QA; heutiger QA-Vertrag in 01/06. Zuständig: 05; zuständige Verträge 01–07 gemäß Inhalt. Historische Evidenz/Entscheidung mit den ausdrücklich aufgeführten verbleibenden Pflichten.
- **R-05-0535-0587 · B:05:L535-587 · GRAPH_NORMATIVE_AND_EVIDENCE:** Care Stage/Command/Readback/Continuity; alte QA-Zahlen separat. Zuständig: 05; zuständige Verträge 01–07 gemäß Inhalt. Vollständige Detailbindung im weiterhin gültigen Scope.
- **R-05-0588-0597 · B:05:L588-597 · DEFERRED_STAGE_B:** Wirkungs-/Energiebilanz bleibt eigene offene Spezifikation. Zuständig: 05; zuständige Verträge 01–07 gemäß Inhalt. Vollständige Detailbindung im weiterhin gültigen Scope.
- **R-05-0598-0617 · B:05:L598-617 · HISTORICAL_FIELD:** V18.1.1 Implementierung und Feld; aktuelle Einschränkungen 07. Zuständig: 05; zuständige Verträge 01–07 gemäß Inhalt. Historische Evidenz/Entscheidung mit den ausdrücklich aufgeführten verbleibenden Pflichten.
- **R-05-0618-0708 · B:05:L618-708 · GRAPH_NORMATIVE_AND_EVIDENCE:** CP14–01 Care Stage A, Config/Inspector/Tooltip; unverändert fachliche Semantik. Zuständig: 05; zuständige Verträge 01–07 gemäß Inhalt. Vollständige Detailbindung im weiterhin gültigen Scope.
- **R-05-0709-0748 · B:05:L709-748 · HISTORICAL_UI:** V18.1.1/1.0; UI-Bestandsschutz. Zuständig: 05; zuständige Verträge 01–07 gemäß Inhalt. Historische Evidenz/Entscheidung mit den ausdrücklich aufgeführten verbleibenden Pflichten.
- **R-05-0749-0811 · B:05:L749-811 · UI_DECISIONS:** Einzelentscheidungen K/G/B; spätere K05a/b verbindlich. Zuständig: 05; zuständige Verträge 01–07 gemäß Inhalt. Vollständige Detailbindung im weiterhin gültigen Scope.
- **R-05-0812-0870 · B:05:L812-870 · HISTORICAL_FIELD_AND_UI:** V18.0.1 Feld; Investigations und restliche Einzelgrenzen. Zuständig: 05; zuständige Verträge 01–07 gemäß Inhalt. Historische Evidenz/Entscheidung mit den ausdrücklich aufgeführten verbleibenden Pflichten.
- **R-05-0871-0904 · B:05:L871-904 · FINDINGS_AND_SCOPE:** SV stale, PV-Differential, externer Analyzer. Zuständig: 05; zuständige Verträge 01–07 gemäß Inhalt. Vollständige Detailbindung im weiterhin gültigen Scope.
- **R-05-0905-0952 · B:05:L905-952 · CARE_AND_UI:** Reservebefund und ältere UX-Entscheidungen; spätere K05-Regeln. Zuständig: 05; zuständige Verträge 01–07 gemäß Inhalt. Vollständige Detailbindung im weiterhin gültigen Scope.
- **R-05-0953-1038 · B:05:L953-1038 · HISTORICAL_TECHNICAL:** V18.0.0 CP42–26; QA V1.1 nicht zurückstufen. Zuständig: 05; zuständige Verträge 01–07 gemäß Inhalt. Historische Evidenz/Entscheidung mit den ausdrücklich aufgeführten verbleibenden Pflichten.
- **R-05-1039-1139 · B:05:L1039-1139 · CARE_SAFETY:** Runtime, Episode, Journal, Reserve und Notladegrenzen vollständig erhalten. Zuständig: 05; zuständige Verträge 01–07 gemäß Inhalt. Vollständige Detailbindung im weiterhin gültigen Scope.
- **R-05-1140-1165 · B:05:L1140-1165 · HISTORICAL_FIELD:** V17.1.3 Feld; S3/Fast separate Naturwirkung. Zuständig: 05; zuständige Verträge 01–07 gemäß Inhalt. Historische Evidenz/Entscheidung mit den ausdrücklich aufgeführten verbleibenden Pflichten.
- **R-05-1166-1259 · B:05:L1166-1259 · UI_AND_PROCESS:** V17.1.3/1.2 Hilfe/Layout, unautorisierte Änderung, Refactor, Host-Freeze, Docs. Zuständig: 05; zuständige Verträge 01–07 gemäß Inhalt. Vollständige Detailbindung im weiterhin gültigen Scope.
- **R-05-1260-1289 · B:05:L1260-1289 · PERSISTENCE_AND_HISTORY:** Persistenz, historische Mitgliedschaft und Feld. Zuständig: 05; zuständige Verträge 01–07 gemäß Inhalt. Historische Evidenz/Entscheidung mit den ausdrücklich aufgeführten verbleibenden Pflichten.
- **R-05-1290-1342 · B:05:L1290-1342 · S3_AND_HISTORY:** V17.1.0 S3 Umsetzung; alte Zeitstände. Zuständig: 05; zuständige Verträge 01–07 gemäß Inhalt. Historische Evidenz/Entscheidung mit den ausdrücklich aufgeführten verbleibenden Pflichten.
- **R-05-1343-1408 · B:05:L1343-1408 · ROADMAP:** Historische Reihenfolge nicht aktuell; S1–S9 einzeln erhalten. Zuständig: 05; zuständige Verträge 01–07 gemäß Inhalt. Vollständige Detailbindung im weiterhin gültigen Scope.
- **R-05-1409-1796 · B:05:L1409-1796 · MASTER_DETAIL:** Vollständige Einzelanforderungen, IDs, Tests, Abhängigkeiten und Statusketten. Zuständig: 05; zuständige Verträge 01–07 gemäß Inhalt. Vollständige Detailbindung im weiterhin gültigen Scope.
- **R-05-1866-1903 · B:05:L1866-1903 · HISTORICAL_DECISIONS:** Recovery und 20.09. Umbrella historisch. Zuständig: 05; zuständige Verträge 01–07 gemäß Inhalt. Historische Evidenz/Entscheidung mit den ausdrücklich aufgeführten verbleibenden Pflichten.
- **R-05-1904-2134 · B:05:L1904-2134 · RECONCILIATION_HISTORY:** Datiertes Ledger, Fast-/Night-/Parser-/QA-/Chart.js-Funde; aktuelle Restpflichten erhalten. Zuständig: 05; zuständige Verträge 01–07 gemäß Inhalt. Historische Evidenz/Entscheidung mit den ausdrücklich aufgeführten verbleibenden Pflichten.
- **R-05-2135-2201 · B:05:L2135-2201 · GRAPH_ORIGINAL_SCOPE:** Freigabe, acht Stage-A-Punkte und Stage B; keine rückwirkende Statuspromotion. Zuständig: 05; zuständige Verträge 01–07 gemäß Inhalt. Vollständige Detailbindung im weiterhin gültigen Scope.
- **R-05-2202-2238 · B:05:L2202-2238 · HISTORICAL_FIELD_AND_VENDOR:** V18.1.1 Feld, Chart.js 4.6.1 lokal. Zuständig: 05; zuständige Verträge 01–07 gemäß Inhalt. Historische Evidenz/Entscheidung mit den ausdrücklich aufgeführten verbleibenden Pflichten.
- **R-05-2239-2268 · B:05:L2239-2268 · V18_3_TRACE:** CP195/196 bis CP247; Live-Status, Deployment, Security, GH-Scope; aktuelle CP288/Publikation davor rangiert. Zuständig: 05; zuständige Verträge 01–07 gemäß Inhalt. Vollständige Detailbindung im weiterhin gültigen Scope.

- **R-05-0164-0189 · B:05:L164-189 · BLOCKED_EVCC:** Vollständiger EVCC-Veto-/Opt-in-/Safety-/Bindungs-/Testvertrag; Konflikt Notladung offen. Zuständig: 05; zuständige Verträge 01–07 gemäß Inhalt. Original ist exakt in B erhalten; die Abweichung im aktiven Text beschränkt sich auf gekennzeichnete Datierung bzw. ergänzende Zielbindungen.

- **R-05-0190-0240 · B:05:L190-240 · P2_UI_AND_COMMS:** 16 Findings einzeln mit aktuellen Source-/Abnahmegrenzen; A1/A2/A3/Settings. Zuständig: 05; zuständige Verträge 01–07 gemäß Inhalt. Original ist exakt in B erhalten; die Abweichung im aktiven Text beschränkt sich auf gekennzeichnete Datierung bzw. ergänzende Zielbindungen.

- **R-05-0241-0304 · B:05:L241-304 · RECOVERY_FUTURE:** RPC, Flash, C1-R/C2, kein auto write; A4 bereits erfüllt. Zuständig: 05; zuständige Verträge 01–07 gemäß Inhalt. Original ist exakt in B erhalten; die Abweichung im aktiven Text beschränkt sich auf gekennzeichnete Datierung bzw. ergänzende Zielbindungen.

- **R-05-0305-0316 · B:05:L305-316 · PACKAGING:** A7 Composition/Size, drei Archive. Zuständig: 05; zuständige Verträge 01–07 gemäß Inhalt. Original ist exakt in B erhalten; die Abweichung im aktiven Text beschränkt sich auf gekennzeichnete Datierung bzw. ergänzende Zielbindungen.

- **R-05-0317-0358 · B:05:L317-358 · CALIBRATION_AND_ROLES:** B1 read-only, B2 deferred, C2 separate Freigabe. Zuständig: 05; zuständige Verträge 01–07 gemäß Inhalt. Original ist exakt in B erhalten; die Abweichung im aktiven Text beschränkt sich auf gekennzeichnete Datierung bzw. ergänzende Zielbindungen.


### Historische 85/87-Zählung – Reconciliation der Zählbasis (03.12.2026)

B:05:L2017-2046 und L2051 enthalten historische 85/87-Gesamtzahlen und die spätere explizite Beweisgrenze. Das unabhängig materialisierte Ledger vom 19.10.2026 (`/ZEC - Zendure Energy Controller/Projektregeln/20261019/05_ZEC_BACKLOG_AND_ROADMAP.md`, file_id `[private Bibliotheksreferenz in kanonischer Quelle erhalten]`, SHA256 `c5b64bd5bb2c80537e14383f69ed6eb839646a098d457a8da0aca82b9b77d302`, 104.383 Bytes) enthält 92 konkrete Kennungen (46 BL + 2 EV + 44 HIST; generischer Platzhalter `ZEC-EV-ID` ist keine Kennung). Alle 92 sind einzeln im aktuellen Baseline- und Kandidaten-Ledger erhalten. Rückrechnung aus den fünf im Original explizit als neu am 18./19.10. markierten Kennungen BATTERY-SOH-001 (L308), DOC-ARCH-001 (L321), UI-STATUS-LIVE-001 (L22), DIAG-GRID-STALE-001 (L28) und PROC-CHKPT-LIBRARY-001 (L36) ergibt 41 BL + 2 EV + 44 HIST = 87, vor den zwei am 25.09. dokumentierten Pflichtfix-IDs 85. Damit ist die unterschiedliche Zählbasis nachvollziehbar rekonstruiert; kein Anzeichen eines ID-Verlusts im unabhängig vorliegenden Stand 19.10. Der exakte 25.09.-Originalsnapshot wurde inzwischen unabhängig rückgelesen; die rekonstruierte Menge stimmt mit allen 87 konkreten Originalkennungen überein (siehe nachstehenden Originalnachweis). Dies ist kein semantischer No-Drop-PASS. Kein historischer Eintrag geschlossen oder entfernt. Das semantische Migrationsgate wird anhand der vollständigen Baseline-Reconciliation und des No-Drop-Abschlussberichts separat entschieden; erst nach dessen PASS kann die konkrete Cutover-Liste durch den Nutzer freigegeben werden.

**Originalnachweis 22./23.09. (03.12.2026 ergänzt):** Das in `ZEC_V16_2_5_NEW_CHAT_HANDOVER_20260922.zip` (Library file_id `[private Bibliotheksreferenz in kanonischer Quelle erhalten]`, SHA256 `e861ea39d2f8ecbd45c5efec39840deb7e20532cef6a1f9a2f2d011cc9809024`) enthaltene Ledger `ZEC_V16_2_5_NEW_CHAT_HANDOVER_20260922/ZEC_V16_2_5_CURRENT_CANONICAL_SOURCES.zip` → `CURRENT_CANONICAL_SOURCES/05_ZEC_BACKLOG_AND_ROADMAP.md` und alle drei Ledger-Kopien im `ZEC_V17_0_2_FINAL_TECHNICAL_CHECKPOINT_20260923_113141.zip` (Library file_id `[private Bibliotheksreferenz in kanonischer Quelle erhalten]`, SHA256 `ab47282076a3d8423c62816d1e20d63268e2ef6beaa68f50d7545621b9fa26f4`) enthalten exakt dieselben 85 Kennungen wie die in MCP012 rekonstruierte Ausgangsmenge. Der Member `ZEC_V17_0_2_FINAL_TECHNICAL_CHECKPOINT_20260923_113141_stage/project_sources/05_ZEC_BACKLOG_AND_ROADMAP.md` (SHA256 `b169cab441f78a5e12f9c1bd357167cb3a3fcd292137d06d77793d27715666d5`) ist byteidentisch mit dem einzeln gelieferten Original vom 23.09. Alle 85 Kennungen sind im aktuellen Ledger vorhanden. Die exakte Zwischenfassung vom 25.09. liegt inzwischen vor (siehe Originalnachweis unten); keine Statusänderung, kein semantischer No-Drop-PASS. Historische Detailoriginale sind Provenienz, keine aktuelle Freigabe.

**Zusätzlicher Originalnachweis zur historischen Zählkette (03.12.2026):** `ZEC_PROJEKTQUELLEN_UPDATE_20261018.zip`, Bibliotheks-file_id `[private Bibliotheksreferenz in kanonischer Quelle erhalten]`, SHA256 `4944ccc07efb37b1a144e4f3158eea0f017ce9f32965a3ec28638c18efb2b7ed`, Member `ZEC_PROJEKTQUELLEN_UPDATE_20261018/05_ZEC_BACKLOG_AND_ROADMAP.md`, L681–705: Der datierte Reconciliation-Nachtrag vom 25.09. weist beide Pflichtfix-IDs und den damaligen 85→87-Nachweis ausdrücklich aus. L708–717 dokumentieren die spätere Zähldiskrepanz; der tatsächliche Stand vom 18.10. enthält 88 konkrete Kennungen (42 BL + 2 EV + 44 HIST), exakt 87 plus die neue SOH-Kennung. Der generische Platzhalter ZEC-EV-ID zählt nicht. Der separate Snapshot vom 25.09. wurde inzwischen direkt rückgelesen; die zuvor rekonstruierte Einzel-ID-Menge ist exakt bestätigt.

GitHub, rein lesend: `docs/ZEC_Master_Backlog.md` in den Commits `031366b81fdaf17fd0ce2bb4ca7ae58d606fa9d6` (Dokumentstand 22.09., 85 IDs), `3d41b64f477ddaca957aa05df34bc7450396939f` (23.09., 85), `cec47b4f18b7de2fafe68f08b5572852329f5656` (20.10., 94), `e79dd4bafd5ca03d811ddefa796a70cd32fd88ff` (20.10., 98), `0fab8d3de26d30c4395d10684a222d9d6ea4de87` (22.10., 100) zeigt zwischen den fünf geprüften Stichproben keine entfernte Kennung. Alle 100 sind im aktuellen 05 erhalten. Git-Blob `3c717034e73483b53788f0336a6df0d288c5d1d7` stimmt mit den beiden controller_tree-Ledger-Kopien des privat gesicherten V17.0.2-Technical-Checkpoints überein. Das ist keine Aussage über jeden einzelnen Commit.

Weitere historische Originale: `ZEC_ADAPTIVE_SPEC_HANDOVER_20260924.zip` (file_id `[private Bibliotheksreferenz in kanonischer Quelle erhalten]`, SHA256 `a6d6a705e931814c79129453185a2f55c2ff41886aed946a1d80e61d97478375`) dokumentiert den damaligen A–I-Spezifikationsauftrag und die getrennte Fast-Capture-Evidenzspur, keine heutige Implementierungsfreigabe. `ZEC_PROJECT_SOURCES_REFRESH_20260917.zip` (file_id `[private Bibliotheksreferenz in kanonischer Quelle erhalten]`, SHA256 `8b4a0a507a7e761134642447cdcc982ff5a0d93b9f91d49b822960b2a3b4d968`) enthält den damaligen Vor-Kanonisierungsstand mit acht expliziten Ledger-IDs, sämtlich weiterhin erhalten. Beide Archive bleiben Originalprovenienz. Keine neue Statusentscheidung, keine Gleichsetzung mit vollständiger semantischer Reconciliation.

**Originalnachweis 25.09.2026 (MCP015):** `ZEC_PROJECT_SOURCES_UPDATE_20260925.zip`, Bibliotheks-file_id `[private Bibliotheksreferenz in kanonischer Quelle erhalten]`, Pfad `/ZEC - Zendure Energy Controller/Project Sources/Historical Archive/`, SHA256 `d4bc1c781be97fc3983a996032a8e004a4dbf543067e881ce0d55b5c05cc45cb`, 61.015 Bytes, 7/7 Manifestpositionen und CRC unabhängig verifiziert; Member `ZEC_PROJECT_SOURCES_UPDATE_20260925/project_sources/05_ZEC_BACKLOG_AND_ROADMAP.md`, SHA256 `e11e56610566b9e5a41bdbc87d60a6ecff34cc42dd4879d61c745f23d8ef0c48`, L262–288 und L640–665. Der Originalstand enthält exakt 87 stabile IDs (41 BL + 2 EV + 44 HIST); aus den 85 Original-IDs vom 23.09. sind ausschließlich die zwei Pflichtfixe NIGHT-MINSOC-GRID und GRID-SMA-OBIS hinzugekommen. Keine entfernte Kennung, alle 87 in den heutigen 140 enthalten. Historische technische Pflichten, Feldgrenzen und ursprüngliche Entscheidungskette unter den jeweiligen IDs (NIGHT-MINSOC-GRID-001, GRID-SMA-OBIS-001, DIAG-001, CTRL-FASTCAP-001) sowie in 01/06/07; keine erneute Freigabe und keine heutige alte Release-Sperre. Der Originalnachweis schließt die historische Zählbeweisgrenze, nicht das semantische Migrationsgate.


## Datierter Nachtrag 11.12.2026 – V18.4.2 / CP387 (private technische Freigabe, Feld offen)

Die bisherigen CP385/CP386-HOLD- und Incident-Einträge bleiben historische Evidenz und sämtliche fachlichen Verpflichtungen bleiben erhalten. Aktueller technisch geprüfter Kandidat V18.4.2, Build `v18.4.2-20261210`: CP387 SHA256 `6f70f9276e15846f493d07c12c4bb60fe824a566f91975aea465d54b4c33d6eb`, Library `[private Bibliotheksreferenz in kanonischer Quelle erhalten]`. Originale native Python-3.9-Qualifikation CP386 5/5 PASS; 104/104 Python-Dateien im finalen Paket byte- und modusidentisch. Finale reguläre und strikte QA je 3873 Tests + 1226 Subtests ohne Fehler/Skips; 10/10 isolierte Transaktionen am finalen ZIP (beide historische Negativkontrollen, drei Warm-Cachetypen, Fresh Install, Backup/Restore, Preflight), A7 reproduzierbar, 248/248 Manifestpositionen, 295/64 Originalmatrixzeilen und 61 P0-Zeilen mit bisherigen Dispositionen; 100 Consumerpfade geprüft. Kein produktiver Regler-/Safety-Sourcewechsel gegenüber CP378.

Private technische Installationsfreigabe erteilt, `RELEASE_LIBRARY_GATE=PASS`, registrierte Installer-SHA256 `61e16948852eafa8833bbb87773045eecd7fac3f4d5e23ea5bd29aa24dd2e901` (6.602.316 Bytes), Library `[private Bibliotheksreferenz in kanonischer Quelle erhalten]`; externer Vertrag SHA256 `ba7d79305ba68bab879fbd16980d6715bc015a59db32cfc4a7c8d6144fb3ab7d`, Library `[private Bibliotheksreferenz in kanonischer Quelle erhalten]`; QA-Evidenz SHA256 `56ec2fcff626aed83465a744942ccc6665a44e364798de341d24bd8558557c83`, Library `[private Bibliotheksreferenz in kanonischer Quelle erhalten]`; Release-Gate SHA256 `ab7ee05b72d13fe45ec30cbe21b14fd0b58db1d8a9c8f30d52fb9f084c0d7053`, Library `[private Bibliotheksreferenz in kanonischer Quelle erhalten]`. V18.4.0/1 registrierte Bytes und reale Feldfehler unverändert; keine Neuveröffentlichung. V18.3.0 bleibt bislang real installierte Version, native read-only Manifestprüfung 238/238, Health OK, Readiness SAFE_STATE. V18.4.2 FIELD_PENDING; keine physische Wirkung behauptet. Lokaler privater exakter Security-Deltanachweis abgeschlossen, frischer vollständiger Gitleaks-Scan in aktueller Umgebung nicht verfügbar; vollständiges Public-Security-Gate vor öffentlichem Write erforderlich. Keine Nutzer-Publikationsfreigabe, keine GitHub-Änderung. MQTT einziger Writer, HTTP nur Readbacks; alle bisherigen Scope-/Safety-Grenzen, offenen Feld-/Publikations-/WP4-Pflichten bleiben unverändert.


## Additive Fortschreibung 11.12.2026 – V18.4.3 Feld PASS, UX-/Settings-Folgeauftrag (CP399, Entwicklung HELD)
- `ZEC-BL-UI-STATUS-EXPERT-001`, `ZEC-BL-UI-STATUS-003`, `ZEC-BL-UI-STATUS-LIVE-001`: REOPENED / FIELD_UX_FINDINGS; HTTP-SoC-Ring/Telemetrie unabhängig von MQTT, Regelung gemäß tatsächlicher Readiness, HTTP-API statt API, korrekte gruppierte Warnungsanzahl, Warnchip/Popup Layout. Erster Sourceblock CP399, funktionale/Browser-QA ausstehend; reale Fehler weiterhin sichtbar.
- `ZEC-BL-BATCARE-STATUS-UX-001`, `ZEC-BL-UI-SOC-CARE-TOOLTIP-001`, `ZEC-BL-GRAPH-BATCARE-EPISODES-001`, `ZEC-BL-GRAPH-BATCARE-CONFIG-001`, `ZEC-BL-BATCARE-RESERVE-EVENT-001`: OPEN / FIELD_FOLLOWUP; höhenneutrale Schutzbilanz im bestehenden Info-Popover mit letzten Anforderungs-/Wirkungszeitpunkten pro Schutzstufe; Care-Graphlinien/-Marker-/Legenden-/Producer-Abdeckung klären. Feld 11.12. 09–11 Uhr: 0 belegte Episoden, 19 Reserve-Ancillary-Events, partielle Coverage; SoC-Anstieg und physische Ladung beobachtet, Care-Kausalität offen. Keine Rekonstruktion aus zeitlichem Zusammentreffen.
- `ZEC-BL-SETTINGS-ZENDURE-COMMS-001`: PARTIAL / UI_SCOPE_AUTHORIZED / CP399_HELD; Diagnoseschalter nicht Voraussetzung der Telemetrie, klare Auswahl/Labels und situationsbezogene Hilfe; bisherige Werte/Defaults erhalten. Weiterer Scope: eindeutige Telemetriestrategie plus separat dargestellter aktueller MQTT-Commandpfad; künftige HTTP-Kommandowahl nur nach Qualifikation und Freigabe. `ZEC-BL-ARCH-ZENDURE-COMMS-001` bleibt C bedingte Zielarchitektur, C1-R/C2 produktiv nicht freigegeben.
- `ZEC-BL-CMD-OBS-001`, `ZEC-BL-ARCH-SAFETY-PRIORITY-001`: V18.4.3 vierter Installationsversuch FAIL durch TELEMETRY_UNCERTAIN trotz aktuellem HTTP-Soll/Ist bei abweichender früherer Publish-Bindung; später identische Releasebytes FULL_READY. Historische Commandwirkung/Recovery-Abnahme bleibt offenes Finding, keine Safety-Abschwächung. Physische PV-/Netz-/Notlade-/Recovery-Wirkung bleibt FIELD_PENDING.
- `ZEC-BL-DEP-PY39-RUNTIME-001`, `ZEC-BL-QA-DEP-ENTRYPOINT-001`: V18.4.3 nativer 3.9-Nachweis und reale produktive Startpfadprüfung PASS, technische Korrektur im Feld bestätigt; bestehende Historie und öffentliche Freigabepflicht erhalten.

### CP400 (11.12.2026) – additive Teilumsetzung, HELD
`ZEC-BL-BATCARE-STATUS-UX-001`, `ZEC-BL-BATCARE-RESERVE-EVENT-001`, `ZEC-BL-UI-SOC-CARE-TOOLTIP-001`, `ZEC-BL-GRAPH-BATCARE-EPISODES-001`: On-demand-Popup aus bestehender strukturierter Journal-Evidenz, Anforderung/Wirkung getrennt; bestätigte Neutralisierung und Reserve-Anforderungsmarker ergänzt, Stufenwechsel-Legende präzisiert. Fehlende PV/N/E-Wirkungsbelege bleiben offen, keine rückwirkende Rekonstruktion aus Kurven. Vorhandener Stage-Producer (zwei verschiedene abgeschlossene Zyklen) unverändert; weitere Abdeckungsprüfung offen. `ZEC-BL-SETTINGS-ZENDURE-COMMS-001`: zusätzliche verständliche Beschreibung der drei bestehenden Quellenmodi, keine Migration oder HTTP-Write-Freigabe. CP399 initiale Fokustests 100 PASS, 1 FAIL (Testkonstellation Primärspeicher-UI-Topologie inkonsistent); Fixture präzisiert, assertions unverändert, erneute QA offen. Alle bisherigen IDs/Einzelanforderungen bleiben bestehen. Keine Releasefreigabe.


### CP401 (11.12.2026) – additive Fortschreibung
`ZEC-BL-SETTINGS-ZENDURE-COMMS-001`: CP401 UI-Auswahl implementiert, HELD; keine neue Konfigurationssemantik oder HTTP-Write-Freigabe. CP400 Fokustests 118 + 26 Subtests und Browser 45/45 bestanden; physische Care-Wirkung und historische Producer-Abdeckung weiter offen. Keine Ledger-Einträge entfernt.


## CP402/CP403 – V18.4.4 Releasevorbereitung (11.12.2026)
CP400/402 fokussierte Regression und Browserabnahme bestanden. Die oben beschriebenen UI-/Care-/Settings-Punkte sind SOURCE_IMPLEMENTED / FOCUSED_QA_PASS / FINAL_QA_AND_FIELD_PENDING. Keine Schließung offener historischer Producer-Abdeckung, Command-Lifecycle-Bindung, physischer Pflege-/Notlade-/Recovery-Wirkung, HTTP-Schreibpfade C1-R/C2, WP4 oder Publikationspflichten. V18.4.3 ist private produktive Updatebasis (FULL_READY am 11.12.2026, 15:42 MEZ), V18.3.0 letzter öffentlicher Stand. Keine neue Command-/Safety-Semantik.


## V18.4.4 – CP405 Vorabnahme, 11.12.2026

GUI/Settings/Care-Historie-Korrektur implementiert. Fokussierte QA und Browser CP400/402 PASS; CP405 autonome Dualregression je 3902 Tests + 1226 Subtests PASS. Finaler exakter Paketnachweis und Feldabnahme separat. Keine Änderung an Schutz-, Command-, Recovery- oder Writerlogik. HTTP-Writes bleiben außerhalb dieses Scopes; physische Care-Wirkung weiterhin FIELD_PENDING. Kein Backlog-ID-Verlust.


## Nutzerentscheidung 11.12.2026, 22:11 MEZ – Care-Graph-Mobile-UX ausdrücklich zurückgestellt

**Bestehender Ledger-Punkt:** `ZEC-BL-UI-SOC-CARE-TOOLTIP-001` (G03); Querbezüge `ZEC-BL-GRAPH-BATCARE-EPISODES-001`, `ZEC-BL-GRAPH-BATCARE-CONFIG-001`, `ZEC-BL-BATCARE-STATUS-UX-001`, `ZEC-BL-BATCARE-RESERVE-EVENT-001`. Keine neue konkurrierende ID. **Status des Folgeumfangs: DEFERRED / DESIGN_PROPOSAL_RETAINED / FIELD_UX_FINDING.** G01/G02/G04 und bereits ausgelieferte V18.4.4-Korrekturen bleiben gültig; G03 bleibt ohne explizite spätere Nutzerfreigabe nicht zur Umsetzung freigegeben. Keine feste Releasezuordnung (insbesondere keine Zusage V18.4.5). Keine Änderung am Regler, Commandowner, Safety, Battery-Care-Policy, Datenhaltung, HTTP-/MQTT-Pfad oder installierten V18.4.4-Artefakt.

**Feldevidenz:** iPhone-Screenshot 11.12.2026 21:33 MEZ, historischer SoC-Tagesgraph Donnerstag 10.12.2026, Care-Details aktiv. Zahlreiche orange gestrichelte Vollhöhenlinien für sichtbare Care-Anforderungen dominieren SoC-Kurven; Farbdifferenzierung schlecht erkennbar. Beispiel 17:36: 16 % / 0 W Zendure, 29 % / 0 W Primärspeicher, „1 Ereignisse · Reservebegrenzung angefordert“. Kein Nachweis einer Notladung, PV-Pflegewirkung oder eines Gerätefehlers aus Markeranzahl/Farbe. Historische Events nicht als mehrfach physisch ausgeführte Eingriffe interpretieren. Screenshot im privaten Sicherungspaket `EVIDENCE/CARE_GRAPH_MOBILE_20261210_SCREENSHOT_20261211.jpeg` (Original-Datei-ID `[private Bibliotheksreferenz in kanonischer Quelle erhalten]`, SHA256 `a7570885ac21c05cfa07349610e585900f6ea62992422feeca0d1291fe5ac47c`). Reale GUI-Abnahme der übrigen gezeigten Status-/Settings-Korrekturen positiv, siehe 07. Vollständige physische Care-Wirkung bleibt FIELD_PENDING / NOT_EVALUABLE.

**Erhaltener Konzeptentwurf (nicht genehmigt):**
1. Care-Details mobil standardmäßig kompakt: nur bestätigte, entscheidungsrelevante Schutzereignisse (Entladebegrenzung, belegte PV-/Netz-/Notladung, Reserve wiederhergestellt, tatsächliche Notladeprobleme/fehlgeschlagene Wirkung bei belegter Beobachtungsbasis). Normale wiederholte Anforderungen nicht gleichrangig als Vollhöhenlinien darstellen. Bei Bedarf vollständige Ansicht einschließlich aller Anforderungen. Kein Verlust realer gespeicherter Ereignisse; Desktop-Default bei Wiederaufnahme entscheiden, bestehender Normalgraph bleibt unverändert.
2. Zwei Anzeigeebenen „Kompakt“/„Vollständig“ innerhalb vorhandener Care-Details-Bedienung, ohne neue Seite, ohne dauerhaft zusätzliche Kartenhöhe oder neue Datenhaltung. Keine zusätzlichen Hardwarepolls. G02 D1/M1 und G04 beibehalten; Änderungen am bisherigen G01-/G03-Vertrag erst nach Freigabe in 04 normieren.
3. Marker über Kontrast, Form, Gewicht und Text unterscheiden: Anforderung dezent orange, z.B. dünn gestrichelt; bestätigte Wirkung grün/kräftiger Marker; Wiederherstellung blau/eigene Form; belegtes Problem rot bzw. rot-orange. Kreis/Raute/Dreieck/Fähnchen als mögliche Formkodierung, finale Zuordnung und Legende gemeinsam festlegen; keine reine Farbkodierung. Kleine Marker/Punkte am Graphenrand oder Ereignisspur als mögliche Alternative zur Vollhöhenlinie. SoC-Verläufe bleiben visuell dominant. Farbkontrast und Legende für hell/dunkel, Desktop und Touch prüfen.
4. Optionale zeitliche Verdichtung gleichartiger dicht aufeinanderfolgender Events rein auf Darstellungsebene, z.B. „3 Care-Ereignisse in diesem Zeitfenster“. Anzahl und Originalzeitpunkte einzeln zugänglich, semantisch verschiedene Klassen nicht verschmelzen, keine erfundenen Zeitpunkte, keine Überbrückung von Gaps/Run-/Device-/Retentiongrenzen. G03 bleibt bis zur gesonderten Freigabe unverändert; keine Gruppierung jetzt.
5. Inspector/Tooltip sprachlich trennen: tatsächliche Anforderung (z.B. Reservebegrenzung), zugehöriger belegbarer Wirkungsstatus und ggf. letzter nachweislich zugehöriger Wirkungszeitpunkt. „Nicht belegt“ bei unvollständiger Historie, nicht pauschal „nein“; kein späteres oder fremdes Ereignis einer früheren Anforderung zuordnen. Kein Kausalitätsnachweis aus SoC-/Leistungs-Korrelation. Grammatik „1 Ereignis“ vs. Mehrzahl. Bestehende kompakte Tooltip- und Layoutanforderungen beachten.
6. Fokussierter späterer UX-Fixblock; kein neuer Architektur-/Persistenz-/Regelungsblock. Vor Umsetzung tatsächlichen Source/Producer und historische Beweisabdeckung prüfen, bereits vorhandene Episoden-/Journalfelder verwenden. Keine rückwirkend erfundenen Wirkungsmarker. Status-Popup und gültige HTTP-/MQTT-Farben erhalten.

**Wiederaufnahme/Exit-Kriterien als Entwurf:** ausdrückliche Nutzerentscheidung nach Einordnung der weiteren Parallelchat-Informationen. Prüfung an dicht belegtem 10.12.2026-Feldfall plus synthetischen Fällen (keine Ereignisse, reine Anforderungen, bestätigte Wirkung, belegtes Problem, Wiederherstellung, gleiche Zeitpunkte, unbekannte/fehlende Historie, Datenlücken und Tageswechsel). Kompaktansicht ohne Streifenmuster und ohne verdeckte SoC-Kurven; vollständige Originalinformationen erreichbar, eindeutige Formen/Legende/Tooltip, konsistente Anzahl; Mobile/Touch bis 320 px und Desktop, beide Themes, keine Layoutregression, keine zusätzliche persistente Datenspur oder Gerätewrites. G01/G02/G04, geschützte Graphansichten, Safety- und Readiness-Semantik unverändert; separate tatsächliche physische Lade-/Recovery-Validierung nicht schließen. Vor dem späteren Sourceblock einschlägige Originalverträge nach 00 materialisieren und lesen; Modell-/Checkpoint-/QA-Gates nach 01/06 bleiben bindend. Kein Arbeitsauftrag durch dieses Deferred-Design.

**Aktueller Feldstatus 11.12.2026:** V18.4.4 regulär FULL_READY, Feldreport 32 PASS / 1 WARN / 0 FAIL; keine neue Installations- oder Publikationsfreigabe aus diesem Eintrag. CP406 bleibt Sourceanker, siehe 07. Noch ausstehende Command-Lifecycle-, historische Producer-/Episodenabdeckung, HTTP-Write-Qualifikation und physische Care-Wirkung bleiben offen. Weitere Informationen aus parallelem Chat werden separat gegen 05 reconciliiert, bevor Roadmap neu priorisiert wird.


## 11.12.2026 – Winter-Reglercheck-Reconciliation auf CP406 (additive Disposition)

Aktuell V18.4.4 regulär installiert, FULL_READY, 32 PASS/1 WARN/0 FAIL. Diese datierte Fortschreibung konkretisiert ältere Statusangaben, ohne historische Einträge zu löschen. Kein neuer Scope und keine neue Source-/Safety-/Transportfreigabe. Private Übergabe 09.12.2026 (SHA256 439669f0e23e8857f84d86f3de5a4899ad41d920fa57da277eaecb3d6a0a1503), Originalevidenz und CP406-QA unabhängig verifiziert. Alle 107 ausgewählten Regressionstest-Nodes in finaler regulärer und Strict-QA bestanden. Technische Abdeckung H, physische Wirkung separat offen.

| Übergabepunkt | Bestehende Ledger-IDs und Disposition |
|---|---|
| P0-E1–E2 | ZEC-BL-ARCH-SAFETY-PRIORITY-001, ZEC-BL-ARCH-ZENDURE-COMMS-001, ZEC-BL-BATCARE-001, ZEC-BL-CMD-OBS-001: H-Abdeckung nachgewiesen für unabhängigen Bedarf, HTTP-Lesebeobachtung, qualifizierte Recovery und Eskalation. Kritische Grenze MQTT-Schreibpfadausfall bleibt; B/C nicht freigegeben. Physische Netz-/Notladung und Recovery offen. |
| P0-E3 | ZEC-BL-ARCH-SAFETY-PRIORITY-001, ZEC-BL-CMD-OBS-001: historische Festladeblockade rohdatengestützt, symmetrischer Festmodus und erneute Intent-/Grenzenprüfung technisch abgedeckt, reale Wirkung offen. |
| P0-E4–E5 | ZEC-BL-ARCH-ZENDURE-COMMS-001, ZEC-BL-CMD-OBS-001, ZEC-BL-ARCH-SAFETY-PRIORITY-001: qualifizierte HTTP-Beobachtung, Dedupe/Cooldown/Neutralisierung technisch abgedeckt; tatsächliche Schreibfähigkeit und kombinierte Ausfall-/Wiederholungslast im Feld offen. Kein zweiter Owner, kein pauschales Abschalten notwendiger 0-W-Sicherung. |
| F01 | ZEC-BL-BATCARE-RESERVE-EVENT-001, ZEC-BL-GRAPH-BATCARE-EPISODES-001, ZEC-BL-DIAG-BATCARE-7D-TOOL-001, ZEC-BL-BATCARE-STATUS-UX-001, ZEC-BL-UI-SOC-CARE-TOOLTIP-001: historische Fragmentierung/fehlende Stage-Belege bleiben zu untersuchen. Konkrete aktuelle Restlücke: care_last_interventions setzt last_effect_epoch nur für RESERVE_POLICY; PV/Netz/Notladung können trotz später qualifizierter Episoden noch keine bestätigten Wirkungszeitpunkte im Popup ausgeben. Bestehende Episodenevidenz gezielt anbinden erst nach Scopeentscheidung; kein Erfinden aus SoC. G03 bleibt ausdrücklich DEFERRED. |
| F02 | ZEC-BL-BATCARE-001, ZEC-BL-ARCH-ZENDURE-COMMS-001, ZEC-BL-ARCH-SAFETY-PRIORITY-001: historisch 15→5% ohne gemeldete AC-Entladung; interne Flüsse/Eigenverbrauch, BMS/Sensorik/verspätete Effekte offen. Keine Schadens- oder Kausalitätsbehauptung. |
| F03 | ZEC-BL-DIAG-BATCARE-7D-TOOL-001: technische Korrektur und fünf bestehende relevante PASS-Tests belegt. Controlleridentität über Run-Metadaten soweit vorhanden; kein erfundener V4-Build. Reale Wiederverwendung des korrigierten Exporters beim natürlichen Folgeabgleich ausstehend; 15s vs historische 30s Gap methodisch normalisieren. |
| F04 | ZEC-BL-BATCARE-001, ZEC-BL-BATCARE-PV-STABILITY-001: statisches Winterpotenzial nur nachgelagerte natürliche Feldbeobachtung; keine Parametrierungs-/Strategie-/Stufe-B-Freigabe. Positive Referenzen konserviert, keine neuen starren Abnahmegrenzen. |

Natürliche Feldvalidierung ca. sieben Tage nach 11.12. 19:01 MEZ mit bestehendem begrenztem read-only Exporter; keine künstliche Niedrig-SOC-Situation. Bei akut nicht erfüllbarer Schutzladung vor Ort Schutzlage sofort prüfen, nicht Beobachtungsende abwarten. Details, exakte QA-Nodes, Quellen und historische Gegenhypothesen im privaten Paket ZEC_CP406_WINTER_RECONCILIATION_PROJECT_SOURCES_20261211.zip.


## 12.12.2026 – Betriebsereignisse: identische offene MQTT-Gruppen über Neustarts und fehlender Detailzugang

**Bestehende Ledger-IDs:** `ZEC-BL-UI-STATUS-EXPERT-001` (Events / kontextbezogener Diagnosezugang), `ZEC-BL-UI-STATUS-003` (Warnanzeige), `ZEC-BL-ARCH-ZENDURE-COMMS-001` (C1-D MQTT-/HTTP-Diagnose). **Disposition:** `OPEN / FIELD_UX_FINDING / SOURCE_MECHANISM_CONFIRMED / DESIGN_PROPOSAL_RETAINED`. Kein neuer konkurrierender Backlog-Punkt. Keine neue Source-, Safety- oder HTTP-Write-Freigabe; keine Releasezuordnung. Care-Graph-G03 bleibt separat DEFERRED.

**Feldevidenz V18.4.4:** Nutzer meldet am 12.12.2026 vier gleichzeitig offene, gleich bezeichnete Ereignisgruppen „Zendure-Telemetrie nicht aktuell“, jeweils mit fehlenden/stale kritischen Gruppen headunit_power,soc. Angezeigte Zeiten 14:20, 14:59, 15:35 und 19:01 (historische Datum-/Epoch-Bindung der einzelnen DB-Zeilen nicht aus Screenshot allein ableitbar). Kein anklickbarer Detailzugang, unverständliche Mehrfachdarstellung. Frühere Installations-/Neustartzeiten passen zu den Einträgen; kontinuierlicher Ausfall über sämtliche unbeobachteten Intervalle ist nicht nachgewiesen. Vorherige V18.4.4-Status-/Settings-Feldevidenz zeigt gültige HTTP-Telemetrie, getrennte MQTT-Warnung, MQTT als Kommandopfad. Screenshot selbst belegt keine aktuelle HTTP- oder Command-Readiness. Private Evidenz `EVIDENCE/OPERATIONAL_EVENTS_DUPLICATES_20261212.webp`, SHA256 `3e6f6669af2184ea9d4a7b2b433b2a5d2b6a77f4c9e365d36c862226773c0c4f`, Upload file_id `[private Bibliotheksreferenz in kanonischer Quelle erhalten]`.

**Sourcebefund CP406:** `operational_events.py` SHA256 `381d36e8d6514204fe326da33816c27878e6844ba2a05336be8cb3743617b2f9`: `_FLAP_COMPACT_WINDOW_S` 30 min (Zeile 35), `_add` (271–365) dedupliziert nur innerhalb Zeitfenster, `_stable_incident` (472–545) beginnt nach Neustart mit process-lokalem Beobachtungskontext und kann dieselbe noch offene Störung nach Stabilitätsfenster erneut erfassen. MQTT-spezifischer Producer 1464–1488 verwendet `zendure_telemetry` und MQTT-Freshness, dennoch generischer Titel. `_normalise_row` 1548–1565 verwendet dieselbe generische Bezeichnung; `_compact_for_display` 1578–1601 gruppiert `(event_type,status)` nur im 30-min-Fenster und summiert Vorkommen, keine vollständigen Detailzeitpunkte in aggregierter Ausgabe. `_run` 1620–1627 setzt Beobachtungskontexte bei neuer Verbindung zurück. `_resolve` 380–415 schließt passende offene Zeilen bei qualifiziertem gesunden Zustand; dieses Recovery-Verhalten nicht lockern. `list_recent` 1784–1819 ist read-only und bounded; keine neue DB-/Geräte-I/O im Statuspoll. Damit ist die Wiederentstehung und Nicht-Zusammenfassung nach Zeitabständen >30 min nachvollziehbar. Tatsächliche Identität und unveränderte Störung über Geräte-/Konfigurations-/Recoverygrenzen nur aus belastbarer strukturierter Evidenz bestimmen, nicht aus Textgleichheit oder Zeitkorrelation.

**Erhaltener Lösungsvorschlag (späterer gezielter UX-/Journal-Slice, nicht implementiert):**
- Eine klar verständliche aktuelle Störung pro nachweislich gemeinsamer Incident-Identität (Transport, Fehlerfamilie, Geräte-/Kontextbindung, belegbarer Status), nicht je Neustart oder Journalzeile. Gleiche offene Einträge rein lesend in einer gemeinsamen Darstellung bündeln; keine Verschmelzung unabhängiger Geräte, Fehlerklassen, bestätigter Recovery-/Rezidivgrenzen oder unklarer Bindungen. Persistente Weiterführung bestehender Incident-Identität über Neustart prüfen, ohne alte Zeilen umzuschreiben oder zu löschen. Keine erfundene Dauer oder gelöste Störung.
- Eindeutiger Titel „MQTT-Gerätetelemetrie fehlt“ statt globaler „Zendure-Telemetrie nicht aktuell“. Aktive ausgewählte HTTP-Telemetrie/Freshness, Commandpfad und wirkliche Regel-/Schutzfähigkeit unabhängig beurteilen; MQTT-Warnung bleibt sichtbar, keine rote/gelbe globale Telemetrieanzeige allein wegen fehlendem MQTT bei gültigen HTTP-Werten. Bei Ausfall des MQTT-Kommandopfads oder beider Datenquellen echte Handlungs-/Schutzwarnung separat erhalten. Keine Recovery-/Guard-/Command-Semantik ändern.
- Klick/Touch/Tastatur auf Warnungsgruppe: vorhandenes Detailpanel/Popover verwenden, keine neue Seite oder permanente Kartenhöhe. Verständliche Bedeutung, seit wann belegte offene Beobachtungen, letzte Beobachtung, genaue Anzahl und Originalzeitpunkte/IDs der gespeicherten Meldungen, betroffene Felder in verständlicher Sprache (SoC/Geräteleistung), aktueller Quellenzustand und konkret angemessener Handlungshinweis; bekannte/ungeklärte Ursache explizit trennen. Keine Geheimnisse, Rohkonfiguration oder Gerätewrites. Technische IDs/Felder bei Bedarf Expertenmodus. „Seit erster gespeicherter Beobachtung“ nicht als garantiert durchgehende Dauer ausgeben.
- Header, Kartenfooter und Systemstatus-Popup zählen dieselben unterscheidbaren aktiven Störungen konsistent. Dieselbe aktuell beobachtete Störung nicht noch zusätzlich als Livewarnung zählen, wenn Identität belegbar. Beispiel aus Feldfall: eine offene MQTT-Störung mit vier historischen Beobachtungen, nicht vier plus eine als fünf verschiedene Probleme; falls Identität unklar, transparent getrennt. Bestehende Historie und Einzelinformationen bleiben zugänglich, Fehler nicht verbergen.
- Abnahme später: reale vier Meldungen mit >30-min-Abständen, Neustart bei weiterhin bestehender Störung, tatsächliche Recovery und erneuter Ausfall, Geräte-/Kontextwechsel und unvollständige Evidenz, gemischte Warning/Error und unterschiedliche Ursachen, gültige HTTP-Telemetrie versus Totalausfall, Command-/Schutzwarnung getrennt; Anzahl/Klickdetails/Originalzeiten/Persistenz, Desktop und Mobile 320px, Tastatur/Touch, beide Themes, keine Layout-/Performance-/Readiness-/Safety-Regression und keine zusätzlichen Geräteabfragen. Fokussierter Scope nach expliziter Priorisierung; keine unmittelbare Änderung an V18.4.4.

**Weiterarbeit:** Veröffentlichung CP406 zuerst abschließen; Finding bleibt für die anschließende kanonische Konsolidierung erhalten. Keine neue Releaseversion aufgrund dieses Findings.


## 12.12.2026 – Releaseabschluss (aktuelle Disposition; keine Scopeerweiterung)

`ZEC-BL-REL-001`: PUBLICATION_EXECUTION_PASS_CLI für V18.4.3 und V18.4.4. GH-D01–D12 im tatsächlichen freigegebenen CLI-Publikationslauf für diese beiden Releases abgedeckt: exakte Trees/Assets, Owner-Preflight, geschützte PRs, Draft-/öffentlicher Readback, versionierte Screenshots, Notes/Bash, Security und Abschlussreport. Keine pauschale Schließung zukünftiger Releasepflichten. Versionsregister-Prävention bei unveränderten registrierten Bytes erfüllt. Actions bleiben optional nach Nutzerentscheid 10.12.; keine neue Automatisierungsarchitektur. Prozessrestpunkt unter derselben ID: vor nächster Publikation Windows-PowerShell/gh-Argumentübergabe und strukturierte PR-ID-Ermittlung, gezielte Fortsetzung am tatsächlichen Remote-Zustand und robuster Binary-Readback (HTTP 403, genaue Ursache nicht belegt; Browser-Readback plus anonymer Abschluss erfolgreich) berücksichtigen. Keine neue Implementierungsfreigabe oder neuer Release allein dafür.

`ZEC-BL-SEC-PUBLIC-REPO-001`: Public-Security-Gate für beide exakten öffentlichen Bäume/Assets PASS, Gitleaks 8.30.1 bekannte klassifizierte False Positives, bekannte private Kennungen/Bildidentitäten ohne Treffer. Dauerpflicht für künftige Releases bleibt bestehen.

V18.4.4 ist Latest, CP406 bleibt einziger aktueller Produktcheckpoint. Alle Winter-/Care-/Kommunikations-/Graph-/Event-UX-Findings einschließlich zurückgestelltem G03 bleiben offen bzw. in ihrer bisherigen Disposition. Physische Lade-/Recovery-Nachweise und HTTP-Kommandopfad bleiben separat offen. Kein neuer Entwicklungsauftrag. Details und Nachweisgrenzen siehe 07 und ZEC_V18_4_3_TO_V18_4_4_PUBLICATION_CLOSEOUT_20261212.json.


## 12.12.2026 – SHM-/Netzmesswert-Stale: funktionale SAFE_STATE-Recovery-Lücke (CP406)

### ZEC-BL-CTRL-GRID-STALE-RECOVERY-001 – sicherer Recovery-Exit im Nacht-/Care-Reserve-Zweig

**Status: FIELD_OBSERVED / SOURCE_CONFIRMED / DETERMINISTIC_RECOVERY_FAIL / SCOPE_APPROVAL_PENDING.** Vorschlag: verbindlicher Korrekturpunkt des nächsten regulären Releases, sicherheitsrelevante Verfügbarkeit; Nutzerentscheidung zum konkreten Scope/Releasebinding ausstehend. V18.4.4 ist bereits veröffentlicht, keine rückwirkende Release-HOLD-Anordnung, kein Hotfix- oder Sourceauftrag. CP406 bleibt unverändert. Kein aktueller physischer Schaden belegt.

Private Übergabe `ZEC_SHM_RECOVERY_UEBERGABE_20261212.zip`, file_id `[private Bibliotheksreferenz in kanonischer Quelle erhalten]`, SHA256 `d45d104ae9018bf5a5c8e9deee7d03117b0649830489f18b91d92755581398a2`, unabhängig materialisiert, CRC/4 Manifestpositionen PASS. Feldsnapshots 12.12. 00:37:54/00:38:00 MEZ: neun Nichtcontroller-Checks PASS, frisch/valide Netzwerte, neutral bestätigter Command-Lifecycle, keine aktiven Guards, consecutive_errors=0, aber SAFE_STATE mit historischem SHM-Stale-Reason. Exakte Incident-Runtimeidentität nicht separat erfasst. Kein Nachweis durchgehender 24-min-Blockade, physischer Wirkung oder akuter Notlage. Siehe 07.

CP406 tatsächlicher Source: `controller_logic.py` 1356–1389 Night/Care-Floor-Return bei Netzbezug/Deadband erkennt ausschließlich den historischen SOC-Stale-Reason. SHM-Stale aktiviert SAFE_STATE korrekt; nach Wiederempfang und Neutralisierung fehlt der Exit, auch im alternativen Shelly-Zweig. Der konkrete Recovery-Block ist gegenüber CP288 unverändert, obwohl P0 Command-Recovery verbessert hat. Echter Controller/Readiness/Status-Regressionstest auf CP406 mit kontrollierten Uhren und externen I/O-Fixtures: 14 PASS + 3 Subtests, 1 tatsächlicher FAIL (Solltest, nicht xfail). Ohne Nachtzweig HOLD/FULL_READY; alte/ungültige Messwerte, fehlende Neutralisierung, aktiver Late-Effect-Guard und STOP_HOLD bleiben gesperrt. Grid-Incident-Resolve unabhängig vom Controller-Latch im isolierten Journal nachgewiesen. Keine produktive Ausführung/Mutation.

**Vorgeschlagener Minimal-Scope (noch nicht freigegeben):** gezielte Korrektur des gemeinsamen Nacht-/Care-Reserve-Recovery-Pfads für identifizierte SHM-/Shelly-Stale-Ursache; bisherigen SOC-Stale-Recovery-Pfad schützen. Keine generische SAFE_STATE-Freigabe. Aktuelle unabhängige Mess-/Command-Voraussetzungen nach bestehendem Vertrag einschließlich tatsächlicher frischer gültiger Grid-/SOC-/erforderlicher Primärdaten, aktuelle qualifizierte neutrale Wirkung und vollständiger gebundener 0/0-Readback, kein unresolved write, kein Continuity-/Late-/Not-Effective-/Unsicherheits- oder sonstiger aktiver Schutzgrund. Bestehende Receipt-/Generation-/Owner-/Neutralqualifizierung wiederverwenden, nicht Gesamt-/ready als zirkuläre Freigabebedingung. Fehlende Werte nie zu Null umdeuten. Nur neutraler HOLD bei weiterhin aktiver Reserve, aktueller Regelgrund statt historischem Fehler, last_error und Incidenthistorie erhalten. Kein zusätzlicher Command allein für den Zustandswechsel, keine Wiederholung alten Intents. Nachfolgender normaler Regelzyklus prüft aktuelle Intents und alle bestehenden Schutzgrenzen. Kein neuer Timer/Timeout-Workaround, keine HTTP-Write-/Geräte-/Polling-/UI-Architekturänderung.

**Abnahmevorschlag:** rot→grün des vorhandenen Solltests und symmetrische SHM-/Shelly-Recovery, bestehender SOC-Fall; Charakterisierung als historische Negativkontrolle bewahren, Zieltests nach Korrektur auf Sollverhalten ausrichten; negative Fälle einschließlich stale/invalid, Cachewiederholung, fehlender/alter/mehrdeutiger Neutralitätsnachweis, aktive Sperren, STOP_HOLD, erneutes Stale, echte Nachtentladung/Reserve/PV und weitere zulässige Folgeintents. Keine zusätzliche Gerätewrites oder Replay durch Recovery. Mode/Reason/Readiness/Status und tatsächlicher Incident-Lifecycle konsistent prüfen; reale physische Wirkung separat offen. Bestehende vollständige QA, Modellprüfung und CP-/Release-Gates gelten.

**Verknüpfungen, unveränderte Einzelstatus:** ZEC-BL-ARCH-SAFETY-PRIORITY-001 (Schutzunterlassung/Recovery), ZEC-BL-DIAG-001 (aktuelle vs historische Fehler), ZEC-BL-DIAG-GRID-STALE-001 (Journal-/Messstale), ZEC-BL-CTRL-SOC-STALE-RECOVERY-001 (Vergleich und Bestandsschutz). Nicht zusammenlegen oder schließen. Keine neue Priorisierung anderer Ledgerpunkte. Vollständiges privates Audit `ZEC_CP406_SHM_RECOVERY_AUDIT_PROJECT_SOURCES_20261212.zip` (Audit und Originalübergabe, keine zweite Roadmap).


## 13.12.2026 – verbindlicher Nutzerentscheid zum SHM-/Shelly-Recovery-Pflichtfix

**Aktuelle Disposition für `ZEC-BL-CTRL-GRID-STALE-RECOVERY-001`: `FIELD_OBSERVED / SOURCE_CONFIRMED / DETERMINISTIC_RECOVERY_FAIL / APPROVED_NEXT_REGULAR_RELEASE / IMPLEMENTATION_PENDING`.** Nutzer hat am 13.12.2026 den vorgeschlagenen eng begrenzten Korrekturscope als verbindlichen Pflichtfix für das nächste reguläre Release angenommen. Die obige historische Angabe `SCOPE_APPROVAL_PENDING` ist hinsichtlich Freigabestatus/Releasebindung supersediert; alle dort beschriebenen Abnahme- und Safety-Bedingungen bleiben vollständig erhalten. Keine rückwirkende Sperre oder Änderung der bereits veröffentlichten V18.4.4. Kein separater Hotfixzyklus, keine neue allgemeine Releasefreigabe. Umsetzung hier noch nicht begonnen; neuester externer Produktanker CP406.

**Technische Präzisierung aus Nutzerkritik zur Freitextabhängigkeit:** In CP406 `controller_logic.py:1368–1372` wird der deutsche Anzeigetext `control_reason` per `startswith` für den Recovery-Exit verwendet. `safe_state(reason: str)` in 6512–6538 übernimmt denselben Freitext als Zustandsgrund; `state.py:273–283` enthält keinen separaten SAFE_STATE-Ursachencode. Die bereits vorhandene aktuelle Messwert-Validity (`grid_power_validity_reason`) ist nicht mit der gespeicherten Ursache des SAFE_STATE-Eintritts gleichzusetzen. Bei diesem Pflichtfix stabile technische Ursachencodes (zentral definierte Konstanten oder Python-3.9-kompatible Enum) am Eintritt erfassen und für die gezielte Recovery verwenden; Anzeige-/Diagnosetexte separat und sprachunabhängig von der Entscheidung halten. SHM und Shelly unter dem gemeinsamen Grid-Stale-Ursachencode bzw. einer eindeutig begrenzten gemeinsamen Kategorie behandeln, bisherigen Nacht-SOC-Stale-Fall einschließen. Konkrete Bezeichner und bestehende technische Consumer vor Implementierung abgleichen. Fehlende/unbekannte oder nicht freigegebene Ursache niemals als Recovery-Autorisierung behandeln. Ursache konsistent mit dem jeweiligen SAFE_STATE-Übergang setzen/aktualisieren und beim qualifizierten Verlassen zurücksetzen, nicht historische `last_error`-Texte als Autorität nutzen. Kein Erkennen übersetzter Texte, kein bloßes Verschieben des deutschen Texts in eine Konstante, kein globaler Enum-Umbau oder i18n-Projekt. Bestehende Diagnose-/API-/Journal-/Measurement-Verträge im betroffenen Scope erhalten; insbesondere bestehende Command-/Neutralisierungs-Reason-Consumer vor Änderung prüfen. Kein neuer Persistenz- oder Gerätewritepfad aus diesem Auftrag.

**Zusätzliche Abnahmepräzisierung:** deterministische Regression mit unverändertem, verändertem, leerem und anderssprachigem Anzeigetext bei identischem technischem Recovery-Grund; Resultat der Safety-Entscheidung unabhängig vom Text. Unbekannte bzw. nicht freigegebene Ursache trotz gleichem deutschen Anzeigetext muss gesperrt bleiben. Wechsel zwischen unterschiedlichen SAFE_STATE-Ursachen, erneutes Stale, STOP_HOLD und bestehende Negativfälle des Audits; keine Freigabe durch bloßen Code/Timer ohne alle aktuellen qualifizierten Safety-Nachweise. Bestehende Python-3.9-, Source-/UML-/Dokumentations-, QA-, Checkpoint- und Releasepflichten unverändert. Kein repoweiter Refactoringauftrag; weitere vergleichbare Stellen nur gezielt im betroffenen Recovery-Pfad prüfen, zusätzliche Findings separat erhalten und bewerten.


## 13.12.2026 – Status-UX: erneuter gelber SoC-Ring bei 17 %, HOLD eingeschränkt

Bestehende IDs `ZEC-BL-UI-STATUS-LIVE-001`, `ZEC-BL-UI-STATUS-EXPERT-001`, `ZEC-BL-UI-STATUS-003`, Bezug `ZEC-BL-BATCARE-STATUS-UX-001`. `FIELD_UX_REOPENED / SOURCE_MECHANISM_CONFIRMED / EXACT_FIELD_CAUSALITY_PENDING / DESIGN_REVIEW_PENDING`. Kein konkurrierender neuer UI-Eintrag, keine pauschale Sourcefreigabe. Screenshot 13.12.2026, 18:28:43 angezeigt: SoC 17 %, Lade-/Entladegrenze 99/20 %, 0 W, HOLD, Grund Battery-Care-Schutzreserve aktiv, orange Ring, Regelung eingeschränkt, MQTT-Live-Daten fehlen, Warnung 5 / vier offene Gruppen, SHM aktuell 0,8 s. HTTP-Footer, tatsächliche Messwertvalidität und /ready im Ausschnitt nicht sichtbar, keine aktuelle Readiness-/Wirkungsbehauptung. Original im privaten Handover `EVIDENCE/SOC_RING_20261213_ORIGINAL.png`, SHA256 9cd932a5471135017fa517e508abbc5e4ad3f65a5f368d03dd0dce881ec6ebe5.

CP406 `web_ui.py:4164–4172`: `_soc_color_class` warnt unabhängig von MQTT bei SoC <= konfiguriertem MIN_SOC_PERCENT+2 oder >= MAX_SOC_PERCENT-1 (Fallback 15/99); `_status_unit_tone` 4585–4588 und `_status_units` 4641 nutzen diese Semantik. Beide Renderpfade nutzen Unit-Tone (status_page_v2.py:258, static/status_v2.js:291,1080). Isolierte Auswertung der unveränderten Funktion mit numerischen Eingaben und 15/99 ergibt 17 warn, 18/19/20 ok, 98/99 warn; dies ist keine vollständige Status-/Browserregression. Test `tests/test_v18_4_4_status_transport_roles.py::test_field_ready_http_is_green_while_mqtt_warns` nutzt SoC20, MIN15/MAX99. Früherer MQTT-Farbfix bleibt technisch implementiert; heutige genaue Feldursache plausible separate SoC-Grenzfarblogik, kein Nachweis eines wieder eingeführten MQTT-Farbfehlers. 20 % Care-Grenze im Bild ist nicht zwingend MIN_SOC_PERCENT. `web_ui.py:5641–5667`: mode_restricted abhängig von runtime_ready, cycle_rule_tone, cycle_slow_warning und Commandwarning/HTTP-Ersatzqualifikation. HOLD allein beweist weder Full Ready noch Blockadeursache. Nicht pauschal grün setzen.

Sollklärung im nächsten regulären UI-Scope: Messwertgültigkeit, energetischer Batteriezustand, Schutzbedarf, Kommunikations- und tatsächliche Command-/Readiness-Fähigkeit getrennt verständlich signalisieren. Bestehende echte Warnungen nicht verschlucken, fehlend/stale nicht als gültig darstellen. Vor sichtbarer Änderung einzelgenehmigtes Vorher/Nachher nach 04; keine neue Regler-/Safety-/Pollinglogik. Gezielte Abdeckung MIN+2 und darüber/darunter, MAX-1 und darüber/darunter, wirksame Care-/Nachtreserve vs. statische Grenze, gültig/stale/invalid, MQTT-/HTTP-/Mischquellen, echte Guards, 1s/3s Pfade, Desktop/Mobile und unveränderte Kartenhöhe. Bei Bedarf vorhandene read-only /ready, Status- und Konfigurationsdaten zeitgleich auswerten, keine Gerätewrites. 30-min-Eventduplikate und G03 bleiben getrennte bestehende Dispositionen.

## 13.12.2026 – Freigabe Coding Standard / Code Quality & Architecture Audit

`ZEC-BL-QA-CODE-QUALITY-001` – `APPROVED / IMPLEMENTATION_PENDING / ENGINEERING_FOUNDATION`. Eigenständige dauerhafte Qualitätspflicht, verbunden mit `ZEC-BL-QA-RELEASE-AUTONOMY-001` und `ZEC-BL-PROC-FEATURE-DATA-DEPENDENCY-001`; keine Schließung bestehender Punkte. Nutzer bestätigt am 13.12. sämtliche zuvor vorgeschlagenen Grundlagen, Werkzeuge, risikobasiertes Audit, Quality Ratcheting, Review-Katalog und QA-Integration; bestätigt anschließend die Reihenfolge und Fortsetzung im neuen Chat. Kein pauschaler Refactoring- oder Funktionsfreigabeauftrag. Kein neues Produktrelease allein aus Prozess-/Stilfindings. Keine Normkonformitäts-/Zertifizierungsbehauptung.

**Q-WP1, CP407 (13.12.2026):** Coding Standard V1.0 in 01 ausgearbeitet; 26 Regeln mit eindeutigen IDs und Positiv-/Negativbeispielen; Status `STANDARD_AUTHORED / AUDIT_PENDING / AUTOMATED_ENFORCEMENT_PENDING / ACTIVE_CUTOVER_PENDING`. Aktive Einspielung gesammelt nach Q-WP3; private CP407-Kandidatenfassung ist Arbeitsvertrag des genehmigten Blocks, kein zweites Ledger. Keine Produkt- oder Testsourceänderung, keine QA- oder Feldfreigabe. Bestehende Historie und alle Releasepflichten unverändert. Q-WP2 folgt erst nach CP407-Library-Readback.

Verbindliche Arbeitsreihenfolge (lokale Arbeitspaketnamen, nicht bestehende Produkt-WP): Q-WP1 kompakter Coding Standard V1.0 mit Regel-IDs und Positiv-/Negativbeispielen; Q-WP2 read-only risikobasiertes Audit CP406, P0 Safety/Regler/Command-Lifecycle/Recovery zuerst; Q-WP3 reproduzierbare Quality Baseline, gepinnte Tools, bestehende QA-Gates erweitern, kontrollierte Ausnahmen und Ratchet; Q-WP4 genehmigten SHM-/Shelly-Fix nach neuem Standard umsetzen; Q-WP5 Feldanalyse und Release-Scope. Scope weiterer Defekte konkret abstimmen. Vor größeren Sourceblöcken Modellprüfung, vollständige externe Checkpoints; keine unnötigen Mikrofreigaben. Aktive 00,01,02,03,05,06,07 bei normativer Integration fortschreiben, 05 alleinige Ledgerautorität, keine neue aktive Datei ohne Freigabe. Die detaillierte fachliche Arbeitsvorgabe steht in der privaten UEBERGABE.md; kein konkurrierendes Ledger. WP1–3 noch nicht durchgeführt. Reale V18.4.4 bleibt unverändert. Keine neue Versionsnummer bis Scopefestlegung.


## 13.12.2026 – Q-WP2 Teilbefunde CP408 (Audit läuft)

### ZEC-BL-GRID-NUMERIC-VALIDITY-001 – Endliche und fachlich gültige Netzleistungsmesswerte

`SOURCE_CONFIRMED / ISOLATED_ADMISSION_DEFECT_REPRODUCED / PROPOSED_P0 / FIX_SCOPE_PENDING / FIELD_NOT_EVALUABLE`. CP406 `shelly_client.py:15–24`, `controller_logic.py:1982–2016`, `state.py:3347–3384`: NaN passiert Betragsgrenze, wird als gültig/used_for_control zugelassen und kontaminiert Mittelwert auch für nachfolgende gültige Samples; Boolean true wird als 1 W angenommen. Isolierte reale Source-Methode und State/Shelly-Parser, HTTP-/Safe-State-Grenze gemockt; keine Gerätewirkung. Nachweis CP408 `validation/CP408_Q_WP2_INITIAL_AUDIT/{AUDIT.md,probe_grid_numeric.py,GRID_NUMERIC_TRACE.json}`. Vorschlag: endliche gültige Werte und expliziter Typvertrag an Admission/Producer, keine Invalidwerte im Filter oder Receipt-Refresh; Missing/Invalid/Stale/Null, Altcache und Recovery sowie Consumer/Regression und Python 3.9 prüfen. Keine pauschale Parser-/Guard-/Timeoutänderung. Bestehende SMA-OBIS-Korrektur separat erhalten. Querbezüge ZEC-BL-GRID-SMA-OBIS-001, ZEC-BL-DIAG-GRID-STALE-001, ZEC-BL-CTRL-GRID-STALE-RECOVERY-001, ZEC-BL-QA-CODE-QUALITY-001. Keine neue Implementierungsfreigabe vor Scopeentscheid.

### ZEC-BL-CTRL-MODE-CLOCK-001 – monotone Moduswechselsperre

`SOURCE_CONFIRMED / ISOLATED_CLOCK_GUARD_DEFECT_REPRODUCED / PROPOSED_P1 / FIX_SCOPE_PENDING / FIELD_NOT_EVALUABLE`. CP406 `state.py:728–740`, `controller_logic.py:1174,7016,7039–7042`: Wall-clock Dauer wird vom MODE_CHANGE_LOCK_SECONDS-Guard benutzt; Uhrsprünge können Sperre vorzeitig aufheben oder verlängern. CP408 `probe_mode_clock.py`, `MODE_CLOCK_TRACE.json` reproduzieren reale State-Methoden und Guard-Ausdruck, nicht nachgelagerte Commandwirkung. Vorschlag: monotone Laufzeit getrennt von Wandzeitstempel, Restart/Clockjump/Normalbetrieb/Mode-/Command-Guards prüfen; kein globaler Timerumbau. Querbezüge ZEC-BL-QA-CODE-QUALITY-001, ZEC-BL-ARCH-SAFETY-PRIORITY-001. Keine neue Implementierungsfreigabe.

**Weitere Teilbefunde ohne konkurrierende IDs:** `ZEC-BL-DIAG-GRID-STALE-001`: controller_logic.py:2032–2040 Freitextklassifikation für Reject-/Validity-Diagnose (P2, Sourcebefund, Safety-Bypass nicht belegt); Consumer im konkreten Fixscope prüfen. `ZEC-BL-QA-CODE-QUALITY-001`/`ZEC-BL-CTRL-REFACTOR-001`: synchroner Shelly-HTTP-Read mit 5-s-Timeout im Regler (Review-Kandidat, noch keine Umbaufreigabe; UI-Worker keine Reglerautorität). `ZEC-BL-QA-RELEASE-AUTONOMY-001`: widersprüchlicher historischer Fresh-Install-Satz am Ende docs/QA_CURRENT.md, laufenden QA-Vertrag nach V1.1 in Q-WP3 konsistent pflegen; keine zusätzliche Installation. Freigegebener SHM-/Shelly-Fix Q-WP4 unverändert; verifiziertes historisches Rot-Ergebnis 14 PASS + 3 Subtests / 1 FAIL erhalten. Vollständiges Q-WP2-Audit noch offen, keine automatische Scopeausweitung.


## 13.12.2026 – Q-WP2 Vertiefung CP409 (Command-/Recovery-/Schutzpersistenz)

### ZEC-BL-CTRL-RETRY-CLOCK-001 – monotone Command-Retry-/Recoveryzeit

`SOURCE_CONFIRMED / ISOLATED_NEUTRAL_RETRY_CLOCK_DEFECT_REPRODUCED / PROPOSED_P1 / FIX_SCOPE_PENDING / FIELD_NOT_EVALUABLE`. P0 V0.2 D09 benennt das Legacy-Zeitbasisproblem bereits; CP409 liefert die konkrete aktuelle Reproduktion. `controller_logic.py:2999–3019,3519,3598–3603`: reguläre Neutralisierungs-Retryentscheidung basiert auf Wandzeit. Vorwärtssprung kann 30-s-Sperre nach synthetischer 1 s aufheben, Rückwärtssprung nach 60 s weiter blockieren und 130 s Rest anzeigen. Kein belegter Gerätewrite. Separater unresolved-write-Retry bereits monotonic (3551–3575), nicht verändern. Weitere Wall-Clock-Caller im Resync-/Effektmonitor prüfen; eng begrenzter Fix ohne neue Retrybudgets, Guards oder Freigaben, Clockjump-/Neutralisierung-/STOP-/Intent-/Readback-/Python3.9-Regression. Eigenständiges Verhalten gegenüber MODE-CLOCK-001; gemeinsame Zeitbasisprüfung ohne pauschalen Umbau. Querbezug ZEC-BL-CTRL-MODE-CLOCK-001, ZEC-BL-ARCH-SAFETY-PRIORITY-001, ZEC-BL-QA-CODE-QUALITY-001. Nachweis CP409 `validation/CP409_Q_WP2_COMMAND_AUDIT/{AUDIT.md,probe_command_contracts.py,COMMAND_CONTRACT_TRACE.json}`. Scopeentscheidung ausstehend.

**Bestehender ZEC-BL-ARCH-SAFETY-PRIORITY-001 – konkretisierte Restpflicht Schutzvorfallhistorie:** CP333 AS_BUILT benannte bereits offene Archivierungspolitik bei begrenztem Anchor; CP409 `probe_history_saturation.py` bestätigt an unverändertem Source die Grenze 256 geschlossene Einträge: 257. Closure in SQL erfolgreich, private Anchor-Retirement scheitert, Original bleibt offen erhalten, Wiederanlauf in gleicher DB kann nicht reconciliieren, neue DB rehydriert den ursprünglichen offenen Vorfall konservativ. `KNOWN_LIMITATION_REPRODUCED / POLICY_PENDING / PROPOSED_P1`, keine automatische Eviction/alte Autorität/physische Wirkung. Langfristige Archivierungs-/Closure-Kontinuität und verständliche Vorwarnung disponieren; bei Sättigung keine stille Löschung, kein willkürlich höheres Limit oder falsches Resolved. CP333/334 weitere Historien-/Restoregrenzen unverändert. Querbezug ZEC-BL-STORAGE-001 und ZEC-BL-QA-CODE-QUALITY-001. Kein konkurrierender neuer Ledgerpunkt, keine neue Implementierungsfreigabe. Vollständiges Q-WP2-Audit weiterhin offen. 51 strikte vorhandene Care-Tests + 7 Subtests PASS; ausgewählte Readback-/Preparation-/Marker-/Budget-Proben PASS, nicht integrierter Transport-/Feld-/Release-PASS. Paho 2.1.0 weiterhin nicht verfügbar; tatsächlicher Installationsversuch protokolliert.


## 13.12.2026 – Q-WP2 Vertiefung CP410 (Konfigurations-/Deploymentgrenzen)

### ZEC-BL-CONFIG-NUMERIC-BOUNDARY-001 – kontrollierte numerische Konfigurationsfehler

`COMPONENT_DEFECT_REPRODUCED / PROPOSED_P1 / FIX_SCOPE_PENDING / FIELD_NOT_EVALUABLE`. Q2-F07: `settings_codecs.py:53–69` wirft bei JSON-Ganzzahl ±10**400 OverflowError vor Finite-/Range-Prüfung. Reale Startup-/Reload-/Preview-Probe bestätigt, dass die Fehlerbehandlung und der reguläre Last-Good-/invalid_runtime-Vertrag umgangen werden; Live-Reload liegt vor run_once-try (`controller_logic.py:999–1018`), Prozess-/HTTP-/Gerätewirkung nicht separat ausgeführt. Datei unverändert, In-Memory-Altwert bleibt beim Komponentenprobe erhalten. Eng begrenzte numerische Decode-/Parse-Fehlerbehandlung, kein Clamp/Silent Default, kein pauschaler Catch im Controller; gültige Unknown Keys, CAS und Last-Good-Policy erhalten. Abnahme Startup/Reload/Preview/Import, gültige/ungültige Recovery, Python3.9, keine Mutation bei Ablehnung. Querbezug ZEC-BL-ARCH-SAFETY-PRIORITY-001, ZEC-BL-QA-CODE-QUALITY-001 und ZEC-BL-UI-SETTINGS-LOAD-ROBUST-001. Nachweis CP410 `validation/CP410_Q_WP2_CONFIG_DEPLOY_AUDIT/{AUDIT.md,probe_config_numeric.py,CONFIG_NUMERIC_TRACE.json}`. Scopeentscheidung ausstehend.

**Bestehender ZEC-BL-UI-SETTINGS-LOAD-ROBUST-001 – Q2-F08:** Wiedereröffnungsfähiger spezifischer Modell-Reparaturfehler, `COMPONENT_DEFECT_REPRODUCED / PROPOSED_P2 / FIX_SCOPE_PENDING`. Bekannter CONTROL_GAIN=NaN korrekt invalid_startup/CONFIG_ERROR_DIAGNOSTIC_ONLY, roher invalid-Wert im Settings-Modell führt beim realen Starlette JSONResponse zu ValueError. Keine HTTP-/Browserprobe; gültige JSON-Reparaturdarstellung ohne falsche Werte, Originaldatei/legitime Unknown Keys erhalten. Unbekannter NaN-Key wird als valid preserviert; vollständige strikte JSON-Serialisierung scheitert, Settings-Modell für ihn hingegen serialisierbar (weiterer Boundary-Reviewbedarf). Keine pauschale Wiedereröffnung historischer UX-Abnahme. Querbezug ZEC-BL-CONFIG-NUMERIC-BOUNDARY-001. CP410 tatsächlich 154 PASS +25 PASS-Subtests in ausgewählten vorhandenen Config-/Deployment-/Retention-Tests, inklusive realem synthetischem Warm-Update und Rollback; kein vollständiger QA-PASS. Paho-2.1.0-Download ebenfalls fehlgeschlagen; integrierte Prüfung offen. Q-WP2 bleibt PARTIAL, F01–F06 und alle früheren Pflichten unverändert.


## 13.12.2026 – Q-WP2 Vertiefung CP411 (Graph-/API-/Persistenzgrenzen)

### ZEC-BL-GRAPH-NUMERIC-BOUNDARY-001 – darstellbare, gültigkeitskonsistente Graph-Daten und kontrollierte Eingabefehler

`COMPONENT_DEFECT_REPRODUCED / PROPOSED_P1_STORAGE / FIX_SCOPE_PENDING / FIELD_NOT_EVALUABLE`. Q2-F09 `graph_core_v3.py:147–154,211–219,326–378`: endlicher 1e308-Wert überläuft Skalierung vor Rangeprüfung, OverflowError. Reale MeasurementDbWriter._flush mit gültigen Nachbarzeilen rollt Batch vollständig zurück, identischer Retry scheitert wieder, DB-Baseline bleibt korrekt; nur diagnostischer Kontrollbatch ohne bad row erfolgreich. Source Worker wiederholt vor Queue-Konsum, Risiko deterministisches Head-of-Line-Blocking, kein echter Worker-/Queue-/Pi-Nachweis. Atomare Rollback-/Transient-Retry-Verträge ausdrücklich erhalten. Rebuild nutzt Codec, gesonderter Nachweis offen. Q2-F10 zusätzliche Teilbefunde (P2): NaN mit positiver Grid-Validity -> NULL bei gesetztem GRID_VALID-Bit; Legacy V2-/CSV-Inf führt auf tatsächlichen Adapteroutputs zu JSONResponse-ValueError (kein HTTP-/Browserbeleg), V2-Leseprobe byteidentisch; kurzes 48h-konformes Fenster außerhalb SQLite-Integer führt zu OverflowError im Overview-Query (kein HTTP-Beleg). Eingabebereich und Finite-/Range-/Quality-Verträge kontrolliert prüfen, numerisch invalid vs strukturell invalid fachlich differenzieren, Unknown-/Invalid-/Zero-/Coverage-/Provenienz- und Rebuild-Verträge erhalten. Keine stille Löschung, keine künstliche Null, keine neue Zeit-/Retentionpolicy oder Produktfreigabe. Querbezug ZEC-BL-GRID-NUMERIC-VALIDITY-001, ZEC-BL-STORAGE-001, ZEC-BL-STORAGE-BACKFILL-001, ZEC-BL-STORAGE-PERF-001, ZEC-BL-QA-CODE-QUALITY-001. Nachweis CP411 `validation/CP411_Q_WP2_GRAPH_API_AUDIT/{AUDIT.md,probe_graph_numeric.py,GRAPH_NUMERIC_TRACE.json}`. Scopeentscheidung ausstehend.

CP411 tatsächlich 63 PASS aus ausgewählten Graph-/API-Tests, inklusive realem FastAPI/SQLite read-only Paralleltest und 48h-Grenze; vorheriger Collection-Abbruch (2 Paho-abhängige Module) separat erhalten, kein PASS dafür. Bestehende Incident-/Warnzählungs- und Storage-Langzeitpflichten unverändert; keine Feld-/Pi-Performance- oder Release-QA-Freigabe. Q-WP2 PARTIAL, weitere P0/P1-/P3-Prüfung sowie Q-WP3/Q-WP4 offen.


## 13.12.2026 – Q-WP2 Strukturreview und Q-WP3 Tool-Readiness CP412

Bestehender ZEC-BL-QA-CODE-QUALITY-001: 255 CP406-Installermembers SHA/Size/Mode bestätigt; 105 Python-3.9-Grammatik-, 3 eigene JS- und 12 Bash-Syntaxprüfungen PASS. 2025 Funktionsdefinitionen, 390 breite Exception-Handler, davon 72 pass-only, rein deskriptive Reviewindikatoren; keine pauschale Refactoringpflicht, kein Radon-/Lint-/Security-PASS. C01 (auch ZEC-BL-CTRL-REFACTOR-001): synchroner Shelly-Read in controller_logic.py:1308,1982 und shelly_client.py:15–22 mit timeout=5 gegenüber default INTERVAL_SECONDS=3 (settings_registry.py:845ff), `SOURCE_CONFIRMED_TIMING_RISK / FIELD_NOT_EVALUABLE / REVIEW_PENDING`; keine Gesamtlaufzeitgrenze aus Requests-Timeout ableiten, kein belegter physischer Defekt, keine Umbaufreigabe/zweite Autorität. Kombinierte Latenz-, STOP-, Schutzunterlassungs- und Freshness-Prüfung bei kompletter Umgebung. C02 QA_CURRENT-Widerspruch in Q-WP3 weiterhin offen. CP412 `validation/CP412_Q_WP2_STRUCTURE_TOOL_READINESS/{AUDIT.md,SOURCE_STRUCTURE.json,SYSTEM_BROWSER.json}` inklusive Repro, roher Browser-Teilevidenz. Toolmatrix vorbereitet, acht erforderliche Tools/PowerShell fehlen, Paho 2.1.0 und nativer Python3.9 fehlen. System-Chromium 144 + Playwright 1.57.0 realer Start/DOM PASS, gebündeltes Browserbinary fehlt; zwei bestehende Graph-Browserruns wegen tatsächlicher Toolzeitlimits ohne Abschlussbericht (7/8 Screenshots), kein vollständiges Browser-PASS. CP409–411 268 fokussierte PASS +32 PASS Subtests, kein dualer QA-PASS. Q-WP2 PARTIAL, Q-WP3 Vorbereitung, keine tatsächliche vollständige Baseline/Ratchet-Integration, Q-WP4 freigegeben offen. Keine neue Ledger-ID, keine Scopeausweitung, alle ursprünglichen Einträge und GitHub-/Safety-/Feld-/Releasepflichten unverändert.


## 13.12.2026 – CP413 Nutzerauftrag Apple-Touch-Icon und QA-Abhängigkeitscache

### ZEC-BL-UI-APPLE-TOUCH-ICON-001 – Apple-Homescreen-Icon

`USER_APPROVED / FIX_REQUIRED_NEXT_RELEASE / IMPLEMENTATION_PENDING`. Nutzerauftrag 13.12.2026: ordentliche Darstellung auf Apple Home Screen. Bestehendes ZEC-Batterie-/Blitz-Favicon als Motiv, lokales deckendes 180x180-PNG mit ausreichendem Rand, Root-URL /apple-touch-icon.png, expliziter HTML-Link rel=apple-touch-icon sizes=180x180 in Status-, Settings-, Graph- und sonstigen produktiven Shell-Views. Vorhandenes SVG-Favicon unverändert erhalten. Keine PWA, kein Service Worker, keine neuen Laufzeitabhängigkeiten. HTTP/MIME, PNG-Dekodierung/Dimension, HTML-Verweise und Installer-/Release-Membership gezielt prüfen; tatsächliche Apple-Homescreen-Feldsicht getrennt. Vertrag 04-Kandidat CP413. Umsetzung und Regression verpflichtend vor nächstem Source-Freeze, kein isolierter Versionsbump.

**Bestehender ZEC-BL-QA-CODE-QUALITY-001 / ZEC-BL-QA-RELEASE-AUTONOMY-001:** CP413 Paho-MQTT 2.1.0 wiederhergestellt aus unabhängig rückgelesenem Original-Wheel `[private Bibliotheksreferenz in kanonischer Quelle erhalten]`, 67219 Bytes, SHA256 `6db9ba9b34ed5bc6b6e3812718c7e06e2fd7444540df2455d2c51bd58808feee`, Cache-Dokumentation `[private Bibliotheksreferenz in kanonischer Quelle erhalten]`. Bei neuer Runtime zuerst Library-Ordner Dependencies prüfen, Pin/Hash/Import verifizieren, offline separat bereitstellen. 13 fokussierte Paho-QoS0-/Pending-Command-Tests PASS, kein vollständiger integrierter QA-/Feld-PASS. CP412 Paho-BLOCKED ausschließlich bezüglich heutiger Verfügbarkeit aufgehoben; übrige Tool-/native-/Browser-Blocker unverändert. Alle bisherigen Pflichten bleiben erhalten.


## 13.12.2026 – CP414 integrierte P0-Regression / SHM-Red-Baseline

Bestehende ZEC-BL-QA-CODE-QUALITY-001 und ZEC-BL-CTRL-GRID-STALE-RECOVERY-001: Paho 2.1.0 aus CP413 Cache verifiziert, tatsächliche strikte Ausführung P0 578 PASS; WP2 Transport 858 PASS +7 Subtests; Care/Night 191 PASS +58 Subtests. Original-SHM-Audit separat erneut 14 PASS +3 Subtests, 1 erwarteter FAIL test_08_intended_shm_recovery_contract (SAFE_STATE statt HOLD), kein PASS des Defekts. Rohlogs, JUnit, Originaltest und Traces in validation/CP414_Q_WP2_INTEGRATED_P0. Produkt-/Testsources unverändert. Spezifischer Paho-Blocker für diese Gruppen aufgehoben; Q-WP2 restliche Detailprüfungen, Q-WP3 Toolbaseline/native/Browser und genehmigter Q-WP4 Fix offen. Keine vollständige Dual-QA/Feldfreigabe, keine neuen Implementierungsfreigaben. CP413 Icon-/Identitätspflichten und alle bisherigen Ledger-Einträge unverändert.


## 13.12.2026 – CP415 Q-WP3 QA-Integrationssource

Bestehende ZEC-BL-QA-CODE-QUALITY-001 und ZEC-BL-QA-RELEASE-AUTONOMY-001: Widerspruch in docs/QA_CURRENT.md (zusätzlicher verpflichtender Fresh-Install-Feldtest) gemäß unverändert freigegebener QA V1.1 korrigiert. Quality-Review und Ratchet in bestehender QA dokumentiert, minimaler Vergleichskern in tools/current_release_qa.py mit fokussierten Tests; nur normalisierte, unabhängig auf tatsächliche Ausführung und Rohberichte geprüfte Inputs vergleichbar. Python3.9-Grammatik PASS, fokussierte Regression vor Sicherung noch nicht ausgeführt. CP414 explizites Toolscope-Inventar, tatsächliche externe Toolversionen/-ausführung/-Adapter/-Baselines BLOCKED/PENDING; kein fiktiver PASS. Browser-Retry auf separatem CP414-Extract ohne vollständigen Abschlussreport, weiterhin offen. Kein zusätzlicher Gate-Typ, keine Produktlogikänderung, keine Pi-Abhängigkeit, keine neue Implementierungsfreigabe. Q-WP4 und übrige Pflichten unverändert. Konsolidierter aktiver Quellen-Cutover weiterhin ausstehend.


## 13.12.2026 – CP416 fokussierte Quality-Regression und konsolidierte Quellen
Bestehende ZEC-BL-QA-CODE-QUALITY-001 / ZEC-BL-QA-RELEASE-AUTONOMY-001: CP415 QA-Ratchet-Vergleichskern und QA_CURRENT-Korrektur auf unabhängig rückgelesener Kopie mit 58 strikten fokussierten Tests PASS (QA-Worker/Comparison/Deploymentvertrag, bestätigender Wiederholungslauf 58 PASS, nicht addieren). Vergleichskern qualifiziert keine Rohbefunde oder tatsächliche Toolausführung. Ruff, mypy, Radon, Bandit, ESLint, ShellCheck, PSScriptAnalyzer, Gitleaks weiterhin BLOCKED_NOT_INSTALLED; tatsächliche Tool-Pins/Adapter/approved baseline/ratchet gegen echte Befunde ausstehend; Python3.9 native und vollständiger Browserlauf offen. Explizites Scopeinventar und Evidence in CP415/416. Q-WP2 risikobasierte Befunde CP408–414 gesichert, verbleibende Detailreviews nicht pauschal PASS. Q-WP3 Integrationskern fokussiert verifiziert, vollständige Toolbaseline offen. Q-WP4 genehmigt, CP414 Red-Baseline frisch bestätigt, Produktfix weiterhin offen. Keine neue Scopeentscheidung zu F02–F10, keine Löschung, kein Versionsbump. Alle GitHub-Identitäts-, Icon-, Safety-, Release-/Feld-/QA-Pflichten bleiben unverändert. Konsolidierte 00–07 Kandidaten erstellt; Cutover erst nach manueller Einspielung und Hashvergleich.


## 14.12.2026 – CP420 Q-WP4 fokussierte Abnahme

Bestehender ZEC-BL-CTRL-GRID-STALE-RECOVERY-001: `SOURCE_IMPLEMENTED / FOCUSED_REGRESSION_PASS / FULL_NATIVE_QA_AND_FIELD_PENDING`. CP414 Original-Red-Baseline unverändert erhalten; CP417 Sourcefix state.py/controller_logic.py, CP418/419 ausschließlich gezielte Testfixturepräzisierungen nach belegten roten Erstläufen; keine Produktlockerung. Technischer Eintrittsgrund, Post-Fault-Evidenz, gebundener Null-Readback, bestätigter Effekt und bestehende Fences, neutraler HOLD ohne zusätzlichen Write. Original-SHM-Solltest unverändert GREEN. Auf unabhängiger CP419-Kopie 578 P0 +858 WP2 +191 Care/Night +43 Stale-Recovery PASS (1670 Testausführungen, überlappende Gruppen) und 68 Subtests PASS, 0 FAIL/ERROR/SKIP, separater 8-PASS-Modullauf nicht addiert. `validation/CP420_Q_WP4_FOCUSED_PASS/{REVIEW.md,FINAL_REGRESSION}`. Native Python3.9-/vollständige Release-QA-/V0.8/P0-Trace-/Feldpflicht offen. Keine vollständige Produktfreigabe. Bestehende Q-WP2/Q-WP3-Restpflichten unter ZEC-BL-QA-CODE-QUALITY-001 unverändert offen, keine neue Freigabe F02–F10. GitHub-Identität, Apple-Touch-Icon, SoC-Ring/Readiness und alle bisherigen Ledger-IDs/Releasepflichten unverändert erhalten; kein Versionsbump.


## 14.12.2026 – CP421 Public-Tree-Hygiene und Icon
Bestehender ZEC-BL-REL-001 mit ZEC-BL-SEC-PUBLIC-REPO-001: Nutzer meldet historischen Manifest-/README-Ballast auf GitHub und fordert Bereinigung. Live main `fa94dd6bcbe3de091d5c6d6243be94d30540a9ad`, Tree `1580f5e7581ff88a8d424b285acba953978d5baf` (nicht trunciert), 1587 Dateien/284 Root, 83 Root-SHA256/18 Installations-READMEs, 315 validation/checkpoints-Pfade. R3-Overlay explizit append-only auf altem Tree, 749 aktuelle Overlaypfade plus 838 unveränderte Altpfade. `validation/CP421_ICON_SOURCE_PUBLIC_TREE_REVIEW/PUBLIC_ROOT_CLEANUP_CANDIDATES.csv`: 96 konkrete Root-Kandidaten für künftigen main-Tree (kein Delete), 5 aktuell geschützte Manifest-/README-Pfade inkl. bestehender A7-Installationsverträge; 60 Kandidaten mit exakt gleichem CP420-Blob. Alle Pfade vor regulärer Publikation nach aktueller A7-/Doku-/Test-/Link-/Original-/Ledger-Reconciliation klassifizieren; konkrete Löschliste mit No-Drop und Nutzerfreigabe, unveränderte Tags/Releaseassets/Historie/private CPs; keine Historienumschreibung. Finaler öffentlicher Sollbaum aus expliziter Membership mit `publication_tree_contract.plan_delta` statt blindem historischen Overlay; Sicherheitsprüfung und geschützter PR unverändert. Kein automatischer Delete, keine Public-Mutation. Weitere historische Pfade separat disponieren. Raw-Git-Commit-API bestätigt die falsche Author-/Committer-Mail in beiden veröffentlichten vorbereiteten Commits (3f2534f, ba10b50); main GitHub-Merge hat korrekte Nutzer-Author-Mail und GitHub-eigenen Committer. Kein fremder Schreibzugriff daraus abgeleitet. Identitätskorrektur vor nächster Publikation weiter Pflicht.
Bestehender ZEC-BL-UI-APPLE-TOUCH-ICON-001: `SOURCE_IMPLEMENTED / FOCUSED_TEST_PENDING / FINAL_A7_NATIVE_AND_IOS_FIELD_PENDING`. CP421 statisches PNG, Root-URL, HTML-Heads und Tests. Keine neue Freigabe anderer Findings, kein Versionsbump.


## 14.12.2026 – CP422 Git-Identität und neuer UI-Bestandsdefekt
Bestehender ZEC-BL-REL-001 mit ZEC-BL-SEC-PUBLIC-REPO-001: `SOURCE_IMPLEMENTED / FOCUSED_TEST_PENDING / REAL_REMOTE_READBACK_PENDING`. CP422 bestehender tools/publish_prepared_release.py: explizite bestätigte Author-/Committer-Identität für lokale Git-Aufrufe, Helper create_prepared_commit mit Prüfung tatsächlicher Identität, Tree/Parent, git_import-Prüfung vor Push; Remote-Account-Prüfung vor PR und nach Merge/Resume vor Tag-/Asset-Fortsetzung. Nächste Bundle-/Reparent-Erstellung muss Helper verwenden, nicht R3-Altpfad. Keine historischen Commits/Releases ändern, kein Force, kein neuer Gate-/Serverpfad. CP421 Tree-Hygiene bleibt Pflicht mit konkreter freizugebender Löschliste, kein Delete.

### ZEC-BL-UI-MEASUREMENT-EXPORT-PAGE-001 – fehlender HTML-Renderer Messdaten-CSV
`REPRODUCED / PROPOSED_NEXT_RELEASE_FIX / SCOPE_PENDING`. CP421 Icon-Erstlauf 2 PASS/1 FAIL, GET /measurements NameError build_measurements_page nicht definiert; CP406 und CP420 web_ui.py identisch, CP419 isoliert 500 (Evidenz CP422). Bestehender user-facing Nav-Link betroffen, nicht aus diesem Befund der CSV-Streaming-API-Ausfall ableiten. Vor nächstem Release Wiederherstellung des bestehenden HTML-/Zeitraum-/Verfügbarkeits-/Downloadvertrags und expliziter Icon-Link; Tests echte ASGI-GETs, normal/headless, gültiger/leerer/ungültiger Zeitbereich und Exportregression, ohne neue Datenscanlast/Runtime-Safetyänderung. Keine neue Implementierungsfreigabe angenommen. Querbezug ZEC-BL-DIAG-BATCARE-7D-TOOL-001 und ZEC-BL-QA-CODE-QUALITY-001.
Bestehender ZEC-BL-UI-APPLE-TOUCH-ICON-001: CP421 PNG/Preview-/Replay-Test PASS, Controller-Sammeltest rot aufgrund Bestandsdefekt; CP422 einzelne Routen parametrisiert, keine Streichung, /measurements bleibt offen. Final A7/native/iOS offen.


## 14.12.2026 – CP423 fokussierte QA
ZEC-BL-REL-001 / ZEC-BL-SEC-PUBLIC-REPO-001: Git-Identitätsfix und bestehender Tree-Vertrag zusammen 22 PASS, keine tatsächliche Remote-Mutation; native/real-publication-Abnahme offen. ZEC-BL-UI-APPLE-TOUCH-ICON-001: 7 PASS, 1 FAIL durch ZEC-BL-UI-MEASUREMENT-EXPORT-PAGE-001, kein Skip; Korrekturscope des Altdefekts weiterhin offen. CP421-Löschkandidaten unverändert, keine Freigabe zur Entfernung unterstellt.


## 14.12.2026 – CP424 Messdaten-CSV-Renderer
Nutzerfreigabe zur Umsetzung der Empfehlungen aus CP423. ZEC-BL-UI-MEASUREMENT-EXPORT-PAGE-001: SOURCE_IMPLEMENTED / FOCUSED_QA_PENDING. HTML-Renderer über vorhandene Shell und gecachtes StorageInventory, explizit pending/error/empty/available, optional lokale Start-/Endgrenzen, ungültige bzw. invertierte Grenzen vor Dateizugriff 422. CSV-Streaming, Datenschema und Headless-Pfad unverändert; kein neuer Worker. Original-Red CP423 erhalten. Icon-Restabnahme, native Release-QA und iOS-Feldnachweis offen. ZEC-BL-REL-001 / ZEC-BL-SEC-PUBLIC-REPO-001: vollständige Public-Tree-Klassifizierung und Publisher-Prävention freigegeben, tatsächliche Löschung erst nach konkreter Liste und No-Drop.


## 14.12.2026 – CP425 Messdaten-/Icon-QA und Public-Tree-Vertrag
ZEC-BL-UI-MEASUREMENT-EXPORT-PAGE-001 / ZEC-BL-UI-APPLE-TOUCH-ICON-001: auf separat rückverifiziertem CP424 33 strikte Testausführungen PASS, inklusive unverändertem roten Icon-Solltest, echter ASGI-Seite, Headless, gemischter CSV-Schemata, ungültigen Grenzen und read-only Inventar. Native/finale A7-/Feldabnahme offen.
ZEC-BL-REL-001 / ZEC-BL-SEC-PUBLIC-REPO-001: vollständige 1587-Pfad-Inventur, CP406 A7 255/749, aktuelles main und Tag v18.4.4 beide fa94dd6bcbe3de091d5c6d6243be94d30540a9ad, Tree 1580f5e7581ff88a8d424b285acba953978d5baf, explizite Disposition aller Altpfade; 90 Root-Kandidaten nach aktuellem literal Code-/Testref-Filter, 54 identisch im CP424, alle am unveränderten Tag archiviert. Literalprüfung allein kein vollständiger No-Drop; finale A7-/Link-/Original-/Ledger-Disposition und konkrete Freigabe weiterhin erforderlich. CP425 bestehender CLI-Publisher prüft manifestgebundenen plan_delta gegen tatsächliche vollständige Git-Trees inkl. Add/Change/Delete/Mode, exakte genehmigte Delete-Membership und No-Drop-Status vor Push, keine eigene Autorisierungsbehauptung. Source-Grammatik PASS, Regression ausstehend. Kein Delete, keine Remote-Mutation, kein Versionsbump.


## 14.12.2026 – CP426 fokussierte Public-Tree-Verifikation
Bestehende ZEC-BL-REL-001 / ZEC-BL-SEC-PUBLIC-REPO-001: CP425 exakte CLI-Treeplanbindung auf separatem Library-Extract 32 strikte Tests PASS (einschließlich 10 neuer Negativfälle; reale lokale Git-Bundles und simulierte CLI-Remote-API). Zusätzlich ausdrücklich zusammengestellte Nichtfinal-Public-Projection (749 CP406-A7-Pfade +4 neue Entwicklungsmitglieder, 753 Pfade, keine 90 Root-Kandidaten, keine privaten CP-Artefakte) 136 strikte Tests PASS; alle Bytes/Modi unverändert. Teilnachweis, nicht vollständige Dual-QA oder finale A7. Root-Liste 79 Manifeste +11 READMEs, 54 exakt im privaten CP424, alle am unveränderten Tag archiviert (36 nicht separat heruntergeladen); 1 datierte UML-Referenz, 89 ohne Literalreferenz im Prüfbestand. Sechs geschützte Root-Pfade bleiben bis tatsächlicher A7-/Tool-Disposition zurückgestellt; keine automatische Entfernung. Historische Quell-/Planungsoriginale erfordern weiterhin formalen No-Drop mit Markerzuordnung. Konkrete finale Löschliste, No-Drop, Security, volle QA und Nutzerfreigabe vor Publikation ausstehend; keine Remote-Mutation.
Bestehende ZEC-BL-UI-MEASUREMENT-EXPORT-PAGE-001 / ZEC-BL-UI-APPLE-TOUCH-ICON-001: 33 fokussierte CP424 Tests PASS, auf Public-Projection erneut enthalten (nicht als unabhängige vollständige Abnahme addieren). Native/iOS-/Installer-/Feldabnahme offen. Keine neue Scopeentscheidung F02–F10, kein Versionsbump.


## 14.12.2026 – CP427 Q-WP5 fachliche Priorisierung und integrierte Red-Basis
Bestehende ZEC-BL-GRID-NUMERIC-VALIDITY-001 (F02), ZEC-BL-DIAG-GRID-STALE-001 (F04): P0-Pflichtfix für nächsten Release empfohlen; tatsächliche CP426 Controller-/State-/Shelly-/synthetische SMA-Snapshot-Methoden mit 7 roten Solltests (NaN/Bool an beiden Eingangsgrenzen, Validity-Modell) und 8 grünen Datenkontrollen; alte gültige Receipt/History nicht erneuern, echte 0 und gültige numerische Strings erhalten. Keine behauptete echte SMA-Wire-NaN- oder Feldwirkung. ZEC-BL-CTRL-MODE-CLOCK-001 / ZEC-BL-CTRL-RETRY-CLOCK-001: P1 Safety, beide Korrekturen empfehlen, je 2 rote Uhren-Solltests, 3 grüne Normalzeit-Kontrollen. Keine neue Retry-/Mode-/Guard-/Stale-Schwelle. ZEC-BL-CONFIG-NUMERIC-BOUNDARY-001 + ZEC-BL-UI-SETTINGS-LOAD-ROBUST-001 im Anschluss zusammen empfohlen; ZEC-BL-GRAPH-NUMERIC-BOUNDARY-001 danach eigener Block (invalid field/NULL/Quality statt künstlicher 0; kein stiller Drop/DB-Migration). F06 unter ZEC-BL-ARCH-SAFETY-PRIORITY-001 und C01 unter ZEC-BL-CTRL-REFACTOR-001 gesonderte Policy-/Risikoentscheidung offen, keine automatische Freigabe oder Akzeptanz. CP427 `validation/CP427_Q_WP5_SCOPE_RED/{SCOPE.md,scope_probe.py,EVIDENCE}`: tatsächlich 11 PASS / 11 FAIL, 0 SKIP, Exit 1, keine aktive Testsuite- oder Produktänderung; keine Scopefreigabe F02–F10 aus Nutzerzustimmung zur fachlichen Priorisierung abgeleitet. Bestehende Q-WP4-/Icon-/Messdaten-/GitHub-/Quality-/QA-/Feld-/No-Drop-Pflichten unverändert, inklusive SoC-Ring-Finding und natürlicher 7d-Auswertung ab 18.12. Kein Versionsbump.


### 14.12.2026 – CP428: gebündelte Freigabe und F02/F04 Sourceblock
Nutzerfreigabe „Freigabe erteilt“ für CP427-Korrekturblöcke 1–4. `ZEC-BL-GRID-NUMERIC-VALIDITY-001` und `ZEC-BL-DIAG-GRID-STALE-001`: numerische Admission an beiden Gridpfaden, defensive Filter-/Gültigkeitsgrenze, typisierte Rejection und unabhängige Live-Anzeige implementiert; SOURCE_IMPLEMENTED_QA_PENDING. Keine neue Commandautorität, keine Grenz-/Timeoutänderung, kein Feld-PASS. `ZEC-BL-CTRL-MODE-CLOCK-001`, `ZEC-BL-CTRL-RETRY-CLOCK-001`, `ZEC-BL-CONFIG-NUMERIC-BOUNDARY-001`, `ZEC-BL-UI-SETTINGS-LOAD-ROBUST-001`, `ZEC-BL-GRAPH-NUMERIC-BOUNDARY-001` zur nachfolgenden getrennten Implementierung freigegeben. F06/C01 und sämtliche früheren offenen Verpflichtungen unverändert, kein neuer Versionsbump.


### 14.12.2026 - CP429: F02/F04 fokussierte Regression PASS
`ZEC-BL-GRID-NUMERIC-VALIDITY-001` und numerischer Scope von `ZEC-BL-DIAG-GRID-STALE-001`: CP428 Sourcefix, CP429 1777 bestandene Testausfuehrungen und 68 Subtests (ueberlappende Gruppen); alle 7 CP427 numerischen RED-Faelle GREEN. Native Release-QA/Field/vollstaendige Trace-Abnahme weiterhin ausstehend; keine pauschale Schliessung des Diagnose-Ledgerpunkts. Uhr-, Config-, Graph-Fixes freigegeben und offen. Historische Charakterisierungs- und abgebrochene Laufberichte unveraendert erhalten.


### 14.12.2026 - CP430: F03 Sourcekorrektur
`ZEC-BL-CTRL-MODE-CLOCK-001`: Modusdauer und bestehende MODE_CHANGE_LOCK_SECONDS-Auswertung auf prozesslokale monotone Zeit umgestellt. Wandzeit fuer Historie erhalten; SOURCE_IMPLEMENTED_QA_PENDING. F05 separat freigegeben, ausstehend; keine neuen Freigaben oder Grenzwerte.


### 14.12.2026 - CP431: F03 fokussierte Abnahme
`ZEC-BL-CTRL-MODE-CLOCK-001`: CP430 130 bestandene Testausfuehrungen und 3 Subtests, inklusive beider unveraenderter CP427 RED-Faelle, neuer Entladepfad-Uhrsprungtests, Nacht-/Care-/Recovery- und numerischer Grid-Consumer. Keine Aenderung der Sperrzeit, kein Feld-/native Release-PASS. F05 getrennt freigegeben und offen.


### 14.12.2026 - CP432: F05 Sourcekorrektur
`ZEC-BL-CTRL-RETRY-CLOCK-001`: gemeinsames Command-State-Verifikations-Retry und Restzeit auf monotone Prozesszeit umgestellt, bisherige Phasen-/Intent-Signatur und Resetbedingungen unveraendert. Keine neuen Schwellen, kein Eingriff in Unresolved-Write-Retry oder weitere Timer. SOURCE_IMPLEMENTED_QA_PENDING.


### 14.12.2026 - CP433: F05 fokussierte Abnahme
`ZEC-BL-CTRL-RETRY-CLOCK-001`: CP432 1683 bestandene Testausfuehrungen und 68 Subtests, inklusive beider unveraenderter CP427 RED-Faelle, neuer realer Neutralisierungs-Uhrsprungtests, P0/Transport/Care/Recovery. Unterbrochener Teil3-Transportlauf erhalten, bestaetigter Wiederholungslauf PASS. F03/F05 damit fokussiert abgenommen; keine allgemeine Timer-Migration, kein Feld-/native Release-PASS. Config/Graph weiterhin freigegeben, offen.


### 14.12.2026 – CP434: F07/F08 Sourceblock
`ZEC-BL-CONFIG-NUMERIC-BOUNDARY-001` und numerischer Reparaturscope `ZEC-BL-UI-SETTINGS-LOAD-ROBUST-001`: kontrollierte Codec-/Decoder-Fehler, strikt serialisierbare unbekannte JSON-Werte, diagnostische Rohwertdarstellung in Modell und Preview; CP427-Freigabe, SOURCE_IMPLEMENTED_QA_PENDING. Ungültige Originalbytes bleiben, keine stillen Korrekturen/Defaults oder Guardänderung; manuelle Korrektur ungültiger unbekannter Werte. Red-Berichte und ursprüngliches Testfixture erhalten, volle Release-/Feld-QA offen. Graph F09/F10 weiterhin freigegeben, ausstehend.


### 14.12.2026 – CP435: F07/F08 Reparaturfolgeprüfung
`ZEC-BL-CONFIG-NUMERIC-BOUNDARY-001` / `ZEC-BL-UI-SETTINGS-LOAD-ROBUST-001`: CP434 20 PASS, 4 FAIL durch Legacy-Fixture mit leerem geschütztem DB-Pfad. Keine Lockerung; kanonischer Bootstrap-Pfad für Positivtest, expliziter Negativtest für Legacy-Pfad, HTTP-/CAS-Folgeprüfungen. Vollständige Kandidatenserialisierung vor Persistenz strikt abgesichert. QA_PENDING; alte Fehlerberichte vollständig erhalten.


### 14.12.2026 – CP436: F07/F08 Diagnoseoberfläche und Revisionsgrenze
`ZEC-BL-CONFIG-NUMERIC-BOUNDARY-001` / `ZEC-BL-UI-SETTINGS-LOAD-ROBUST-001`: CP435 221 PASS +423 Subtests (28 Fokustests, 105 Konfig/Import, 88 UI); bestätigte ASGI-/CAS-/Last-Good-Reparatur. Sichtbarer Hinweis für ungültige unbekannte Werte, Umbruch langer Rohwerte, Revisionswert bei Serialisierungsfehler geleert. Erneute fokussierte Abnahme und Browser offen. Keine Datenpfad- oder Guardlockerung.


### 14.12.2026 – CP437: F07/F08 fokussierte Abnahme
`ZEC-BL-CONFIG-NUMERIC-BOUNDARY-001` und numerischer Scope `ZEC-BL-UI-SETTINGS-LOAD-ROBUST-001`: CP436 991 bestandene Testausführungen +481 Subtests (teilweise überlappend), neun Chromium-Checks, drei Legacy-Import-Grenzproben; alle bestätigten Läufe Exit 0. Original-REDs erhalten, geschützter historischer DB-Pfad weiterhin blockiert, CAS/Last-Good/Unknown-Key-Erhalt bestätigt. F09/F10 freigegeben und offen. Native QA, vollständiger Originaltrace, Feld/Release offen. Keine pauschale Schließung aller Settings-Robustheitsanforderungen.


### 14.12.2026 – CP438: F09/F10 erweiterte Red-Basis
`ZEC-BL-GRAPH-NUMERIC-BOUNDARY-001`: Freigabe CP427 unverändert. 23 FAIL/11 PASS, reproduzierter Live-/Rebuild-Skalierungs- und kumulativer Integer-Minutenüberlauf, sechs NULL/Validity-Widersprüche, Legacy-Ausgabe und SQLite-Zeitgrenzen. Strukturell ungültige Live-Timestamp-Zeile bisher ohne explizite Reject-Dispostion. Echter SQLite-Fehler weiterhin atomar rollback und Retry PASS. Zusätzliche Aggregate-/Timestamp-/Evidence-Dispositionsarbeit vor Produktfix, kein neuer Punkt und keine Scopeerweiterung auf DB-Migration. RED_REPRODUCED_IMPLEMENTATION_PENDING; CP437 Config-Fix fokussiert PASS unverändert.

### CP439 – F09/F10 numerischer Feldcodec und Query-Grenzen
`ZEC-BL-GRAPH-NUMERIC-BOUNDARY-001`: Teilblock SOURCE_IMPLEMENTED_QA_PENDING. CP438 Red-Nachweis erhalten; skalierbare finite Werte, Feld-Quality, exakte Integeridentität, representable Minuten-/Cursor-/Eventgrenzen, Legacy-V2/CSV-Projektion. Sparse positive Quality bei widersprüchlichem NULL nicht verlängern; explizite Invalidität erhalten. Keine Änderung der Controller-/Runtime-Autorität, keine DB-Migration, kein Retention-/Backfill-Policywechsel. Aggregatsummenüberlauf und explizite strukturelle Live-Timestamp-Reject-Evidenz bleiben ausstehend; keine vollständige F09/F10-Abnahme. Native Release-QA/Trace/Feld/Toolbaseline offen. Alle bisherigen IDs und Pflichten erhalten; kein Versionsbump.

### CP440 – Graph-Numeric-Teilblock A
`ZEC-BL-GRAPH-NUMERIC-BOUNDARY-001`: Teilblock A fokussierte QA PASS (44 Soll-/Grenztests +109 Graph/Protection/Export +84 Legacy/UI/Status =237 PASS, 3 Subtests; Exitcodes 0). Alle 23 unveränderten roten CP438-Solltests grün. Separate CP438 Charakterisierung zu Summenüberlauf und Live-Timestamp-Reject-Status bleibt offen; kein vollständiger F09/F10-PASS, keine native Release-/Feld-/Trace-Abnahme. Historie, DB-Schema, Controllerautorität unverändert; alle früheren Pflichten erhalten. Aktive Projektquellen noch nicht eingespielt.


## CP441 – Kritischer Nachtvorfall 14.12.2026 (P0-Safety-Audit / Entscheidung offen)

**Bestehender Master-Ledgerpunkt `ZEC-BL-ARCH-SAFETY-PRIORITY-001`** (Schutzunterlassung) mit `ZEC-BL-BATCARE-001`, `ZEC-BL-CMD-OBS-001`, `ZEC-BL-ARCH-ZENDURE-COMMS-001`: FIELD_PROTECTION_FAILURE_CONFIRMED / SOURCE_CONFLICT_REPRODUCED_CP406_CP440 / FIELD_CAUSAL_ATTRIBUTION_PARTIAL / P0_NEXT_RELEASE_FIX_PROPOSED / USER_DECISION_PENDING. Keine neue konkurrierende ID. Vorfall 37748 2h56m43.786s, 198 Rohzyklen EMERGENCY SOC9/AC0, 12 lokale PUBLISHED-Paare +1200→0 nach 3.059–3.811s. Konkreter identischer Sourcekonflikt Nacht-MIN_SOC -> soc_limit_hold (beide Richtungen) vor qualifizierter Care-Entscheidung -> Care-Pause/GRID_EXIT; integrierte Red-Basis auf beiden Checkpoints je 2 FAIL/6 PASS, 12 exakte 3s Paare pro Verzögerungsszenario, 12/15s AC-Wirkung im Kontrollszenario ohne Nacht, alles simulierte externe I/O. Historische Night-Aktivität/Reasonbindung noch FIELD_PENDING (V4). Lange 97.096/258.049s erfolglose Requests als Gegenbelege erhalten, Hersteller-/Transportursache offen; Matching-Readback ohne Wirkung keine unqualifizierte Resync-Freigabe, Zero-Readback bounded 3; erfolgreiche manuelle AC-Ladung ≠ MQTT-Recovery oder autonomer Schutz-PASS. Pflichtscope vorgeschlagen: richtungsbezogene MIN_SOC-Entladesperre ohne vorzeitiges Löschen zulässiger positiver Care-Intention, alle echten Sicherheits-/Freshness-/Reversal-/Continuity-/Write-Guards beibehalten, bestehender Single Writer und aktuelle qualifizierte HTTP-Lese-Evidenz, keine neue Zeitverlängerung oder HTTP-Write. Aktuelle technische Ursache, Bedarf/Wirkung/Intervention/Incident getrennt, N14-01–11 aus Original verbindlich disponieren vor Umsetzung, keine zusätzlichen Gates. Exakte Korrekturentscheidung und Releasebindung Nutzer ausstehend; nach Entscheidung P0 vor nächstem regulären Release, keine provozierten Feldtests. Evidence: CP441 validation/CP441_NIGHT_CARE_CONFLICT_AUDIT/AUDIT.md, EVIDENCE inkl. Originalübergabe Library [private Bibliotheksreferenz in kanonischer Quelle erhalten] SHA256 353b783c8ab12537238ad18cf2fb1b04d1f0ca294d1306526f0dbb727f95ea7e, reproduzierte CSV/Trace-/JUnit-Nachweise. CP440 unveränderte Produktbasis, CP406 ausschließlich Feldanker. SHM-/Shelly-Fix und alle anderen Ledgerpunkte, insbesondere Graph-Aggregat/invalid timestamp, Quality/QA, SoC-Ring, GitHub und natürliche 7d-Auswertung unverändert. Hersteller #473148/#110 separat; nicht warten, nicht posten.


## CP442 – P0-Freigabe und V4-Feldkorrelation 14.12.2026

Bestehender `ZEC-BL-ARCH-SAFETY-PRIORITY-001` mit `ZEC-BL-BATCARE-001`, `ZEC-BL-CMD-OBS-001`, `ZEC-BL-ARCH-ZENDURE-COMMS-001`: Nutzerfreigabe erteilt für CP441 Abschnitte 6.1–6.4, P0_FIX_REQUIRED_NEXT_RELEASE / SOURCE_CONFLICT_REPRODUCED / FIELD_CAUSAL_ATTRIBUTION_STRENGTHENED / IMPLEMENTATION_PENDING. V4 15488 Zeilen / 4 historische Config-Hashes, Original SHA 9bdcb8aff86ee919644996ae36185e453c544199fd639324028ab5f9475f0dd5; 12/12 reale +1200→GRID_EXIT→nachfolgender Night-MIN_SOC (kein Publish im Folgezyklus), via cycle/publish-ID/Zeit korreliert. Nachtflags 0 sind abgeleitete Modus-/Stop-Grund-Indikatoren und kein Beweis gegen Nachtpfad, technische Diagnoseprojektion als Consumer-Vertrag prüfen. Gegenbelege 97.096/258.049s sind Publishintervalle, NICHT gehaltene Intention: 1/1/29 bzw. 12/12/58 Emergency/GRID_EXIT/Night-MIN-Zyklen, AC0; zweiter 23 MQTT-live / 59 non-live. Unabhängige Lang-No-Effect Kontrollen und weitere konkrete HTTP/Command-Evidenz-/Recovery-Analyse erhalten. Kein pauschales Guardlockern, keine Timer-/Budgetänderung, kein HTTP-Write. N14-01–11, alle übrigen Ledgerpunkte einschließlich freigegebenem Graph-Aggregat/invalid timestamp Restumfang unverändert. Audit / Original / reproduzierbare Korrelation: validation/CP442_N14_V4_FIELD_RECONCILIATION/EVIDENCE.


## CP443 – N14 P0 Richtungs-Arbitration Sourcekandidat

Bestehender `ZEC-BL-ARCH-SAFETY-PRIORITY-001`: genehmigter N14-MIN_SOC-Konflikt Sourcekandidat, funktionale Abnahme offen. Entladesperre bleibt wirksam; nur exakt vorhandene positive Intention mit qualifiziertem Null-Gegenlimit/frischer unabhängiger AC-Richtung darf bis zur regulären Care-/AUTO-Entscheidung bestehen. Kein zusätzlicher Write-Owner, kein HTTP-Write, keine Timer-/Guard-Lockerung. Bei wegfallender Berechtigung und fehlerhaftem Zyklus bestehende Neutralisierung; Device-Cap=0 auch bei zuvor gewöhnlicher Ladung. Originale Rotnachweise und N14-01–11 unverändert; offene V4-Nachtflag-Consumer, längere Nichtwirkung, Graph-Restscope und alle Releasepflichten bleiben.


## CP444 – N14 Wiederanlauf und fokussierte Regression (14.12.2026)

`ZEC-BL-ARCH-SAFETY-PRIORITY-001` / `ZEC-BL-BATCARE-001`: CP443 exakt wiederhergestellt nach Unterbrechung, keine späteren Sources auffindbar, verlorene temporäre Testberichte neu erzeugt. N14 12 PASS, Nacht/Care/SHM-Shelly 103 PASS +3 Subtests, Command/Safety 176 PASS; alle bestätigten Exitcodes 0. 291 Testausführungen +3 Subtests. Keine Produktänderung, kein Feld-/native Release-PASS. N14-02/04/05/06/07/08/09/10 und vollständige Trace-Disposition weiter offen, insbesondere kombinierte adverse Evidence-/Primary-/Ende-/Consumer-Fälle und Night-Flag-Provenienz. Graph-Aggregat/invalid timestamp, Quality-Toolbaseline, alle anderen Ledger- und Releasepflichten unverändert. Evidenz CP444 RECOVERY_AND_QA.md und JUnit. Aktive Quellen noch nicht ersetzt.


## CP445 – N14 adverse Evidence / Episodenende

`ZEC-BL-ARCH-SAFETY-PRIORITY-001` / `ZEC-BL-BATCARE-001`: elf neue integrierte Testfälle, mit ursprünglichen zwölf N14-Fällen 23 PASS, Exit 0. Vor-Publish-GET nur begrenztes No-Write-Warten, keine kausale Readback-/Wirkungsbestätigung, kein Resync. Fehlendes Gegenlimit/AC, Gegenfluss, Fremdidentität, Reconnect, SmartMode off und Gerätecap 0: keine neue positive Anweisung, Neutralisierung; bei 0-Cap Schatten-Continuation-Flag nicht endgültige Autorität. Ziel-R=20 nach zwei distinct SOC-Samples bei simulierter Ladewirkung beendet; 0-Publish kein physischer Neutralitätsnachweis. Zwei rote Testentwürfe erhalten (9 PASS/2 FAIL, 10 PASS/2 FAIL); präzisiert anhand bestehender Verträge, keine Produkt-/Guardänderung. N14-02/04/05/08 Teilnachweise, übrige kombinierte Fälle/Trace/Consumer sowie native und Feld-QA offen. CP444 291+3 erhalten; Graph-Aggregat/invalid timestamp, Quality, GitHub und alle übrigen Pflichten erhalten. Aktive Quellen noch nicht ersetzt. Evidenz CP445 REVIEW.md / EVIDENCE.


## CP446 – Installer-Rollback-Lifecycle / SSD-Feldbefund 14.12.2026

### ZEC-BL-DEP-ROLLBACK-LIFECYCLE-001 – Verlustfreie Behandlung verbliebener Rollback-Bäume

**Status: FIELD_STORAGE_ACCUMULATION_CONFIRMED / SOURCE_MECHANISM_REPRODUCED / PROPOSED_P1 / NEXT_RELEASE_SCOPE_DECISION_PENDING / NO_IMPLEMENTATION_OR_DELETE_AUTHORIZATION.** Eigenständige Lifecycle-Restpflicht, keine konkurrierende Sourcebasis. Querbezüge ZEC-BL-DEP-003 (bestehender kumulativer Space-Preflight), ZEC-BL-DEP-ROLLBACK-OBSERVATION-001 (Rollback-Ergebnis vs Readiness), ZEC-BL-DEP-002 (persistente Reports), ZEC-BL-STORAGE-001 (Nutzdaten), ZEC-BL-QA-RELEASE-AUTONOMY-001. Nutzerentscheidung verbindlich: `/opt/zendure-controller/logs` vollständig unverändert erhalten, keine Kürzung, verlustbehaftete Retention, Auslagerung oder Backup-Exklusion; exklusive Rollback-Nutzdaten ebenfalls vollständig erhalten. Feld 56 GiB Root, 153 GiB frei, 50 GiB /opt, 8.6 GiB Produktivlogs, fünf Rollbackwurzeln 41.3 GiB; 14.7 GiB Rest nur Schätzung. V18.4.0–4 identischer tatsächlicher Restore-Helper erhält failed-tree absichtlich, kein nachgelagerter Lifecycle; 5/5 synthetische Restore-Exit0 akkumulieren 5 Bäume samt exklusiven Logdateien. Vier jüngere historische Installationsfehler durch echte Support-/Rollbackberichte und Zeiten stark zugeordnet, 3gQpiREZ exakt belegt; erster V18.3.0-Pfad/Originalbuild sowie aktuelle Pfad-/Daten-/Referenzevidenz offen. Kein bestätigter fehlgeschlagener Backup-Lauf. Alle fünf exakten Pfade HOLD/KEEP; read-only Stage1, dann gezielte Link/Mount/Reference/transaction/data verification, verlustfreie private externe Archivierung und vollständige Restore-/Integritätsprüfung, exklusive Nutzdaten erhalten, individuelle Entscheidung und separate konkrete Nutzerfreigabe vor Löschung, erneute Sicherheitsgates. Keine unbeschränkten Vollhashläufe, keine Serviceänderung, kein Produktlog-Scan als Abhilfe. Vorgeschlagener Installer-Scope: vorhandenen Transaktions-/Preflight-Vertrag um persistente crash-/restart-sichere Disposition, serialisierte sichere Cleanup-Gates, retained-root-Warnung, eindeutige Nutzdateneigentumsgrenzen ergänzen, keine automatische Alters-/Namensbereinigung, keine zusätzliche lokale Vollkopie oder eigenmächtige Reduktion der bestehenden Rückfallebene. RBL-01–14 in CP446 AUDIT.md, bestehende QA/Native/Field/Safety unverändert. Backup-Projekt V3.0.0 Kapazität/Geometrie separat; Rückbericht nach späterer freigegebener Bereinigung verbindlich. Original Library [private Bibliotheksreferenz in kanonischer Quelle erhalten] SHA256 939dc32a4d00619106426cfe3f9f30c14124df4cc801b6c41f8adf11cd97c699; vollständige Originale/Referenzen/Probe/Stage1 unter validation/CP446_ROLLBACK_LIFECYCLE_AUDIT. N14 priorisiert unverändert, alle übrigen Ledger-Punkte einschließlich Graph-Restscope unverändert.


### CP447 – 14.12.2026: N14 Primärintegration und Retention-Abschluss der freigegebenen Tranche
- `ZEC-BL-ARCH-SAFETY-PRIORITY-001` / BATCARE-001: N14-06 kombinierte Regression 12 PASS (echte Modbus- und MQTT-Producer, synthetische Antworten), weitere 289 fokussierte PASS. Keine Produktänderung; keine pauschale N14-/Release-/Feldabnahme. Fortgeltende offene N14-Detail-/Trace-/Feldpflichten in CP447 REVIEW, SHM-Recovery unverändert. Priorität sicherheitskritischer Releaseabschluss.
- `ZEC-BL-DEP-ROLLBACK-LIFECYCLE-001`: Nutzer widerruft vollständige Rollbackbaum-Archivierung. Ausschließlich relevante exklusive Nutzdaten integrieren und benötigte Fehlerevidenz kompakt extrahieren, übrige Altbäume nach konkret freigegebener datenerhaltender Bereinigung entfernen. Pi-Delta 11957 CSV-Metadaten-Matches, zwei potenziell exklusive CSV 205806 Bytes; aktives Inventar verändert, keine Inhalts-/DB-/Journal-Gleichheit oder Löschfreigabe. P1 Lifecycle-Implementierung weiterhin nicht freigegeben. Keine zusätzliche Release-Sperre durch Altbestandbereinigung.
- `ZEC-BL-PROC-CHKPT-LIBRARY-001`: konkrete Nutzerfreigabe und 37/37 CP407–441-ZIPs in Papierkorb, 1.811.568.503 Bytes aus aktivem Checkpoint-Ordner entfernt, CP406 und CP442–446 geschützt. 01 §3.2 rollierende Retention weiterhin verbindlich; kein neues Archiv sämtlicher Zwischenvarianten. Nachweis CP447/EVIDENCE/RETENTION_RESULT.json.


### CP448 – Installer-Lifecycle für nächstes reguläres Release freigegeben
Nutzerfreigabe erteilt: `ZEC-BL-DEP-ROLLBACK-LIFECYCLE-001` ist verbindlicher aktueller Releaseumfang; ersetzt CP447-Status nicht freigegeben. Erster Sourceblock: stabiler gemeinsamer Install/Uninstall-Lock, kompaktes persistentes Transaktionsjournal, atomare Phase/Identitätsnachweise, Hold bei ungeklärtem neuem Bestand, begrenzte Legacy-Metadatenprüfung. QA und vollständige Wiederanlauf-/Cleanup-/Datenintegrationssemantik offen. Keine vollständige Rollbackbaum-Archivierung, keine Löschfreigabe für Pi. Alle bisherigen N14-/Graph-/QA-/Feld-/No-Drop-Pflichten bleiben erhalten.


### CP449 – Installer-Lifecycle Fresh-Rollback-Datenerhalt
`ZEC-BL-DEP-ROLLBACK-LIFECYCLE-001` bleibt aktueller freigegebener Pflichtscope. Fehlgeschlagener Fresh-Baum jetzt ohne zusätzliche Kopie per Rename erhalten statt rm -rf; neue Phasen und Recovery-Metadaten, Uninstaller-Backupidentität gebunden. CP448 erste Tests 12 PASS/1 Fixture-Timeout, isolierter Retry ebenfalls Timeout; Originale erhalten. Testdeadline 10→45s, kein Produktions-Timer. Abnahme und tatsächlicher gezielter Bereinigungspfad noch offen; keine Löschfreigabe.


### CP450 – Gezielte Rollback-Messdatenrettung
`ZEC-BL-DEP-ROLLBACK-LIFECYCLE-001` bleibt aktueller freigegebener Pflichtscope. CP449 fokussierte QA 79 PASS mit bestätigten Exitcodes, unterbrochener Gesamt-Uninstalllauf nicht als PASS gezählt. CP450 ergänzt bestehenden deployment_contract um begrenzte exakte V4-CSV-Prüfung und explizite SHA-gebundene Extraktion in separaten privaten Stagingordner, ohne aktive Daten zu verändern; keine Vollarchivierung, keine Löschfreigabe. Datenintegration, Datenbank-/Journal-Identität, endgültiger Cleanup, Wiederanlauf und Backup-Retention sowie RBL-01–14 Gesamtqualifizierung bleiben offen. Pi-Differenz zwei potenziell exklusive CSV 205806 Bytes; tatsächliche Inhaltsprüfung ausstehend. Sourcecheckpoint, funktionale QA offen.


### CP451 – Bestätigter Rollback-Abschluss und Wiederanlauf
`ZEC-BL-DEP-ROLLBACK-LIFECYCLE-001` bleibt aktueller freigegebener Pflichtscope. CP450 53 PASS mit Exit 0. CP451 neuer hashgebundener Operator-Quittungspfad nach bereits verifiziertem Restore und tatsächlich separat freigegebener/ausgeführter Entfernung genau des registrierten Stagings; Zielidentität muss passen. Kein Cleanup durch den Quittungspfad, keine automatische fachliche Bestätigung externer Datenevidenz, kein Aufheben eines unterbrochenen/ungeprüften Restore-Holds. Wiederholung derselben Quittung idempotent. Verbindliche offene Datenintegration, tatsächlicher Cleanup, Recovery von Unterbrechungen, Backup-Retention und Gesamt-RBL-/Releaseabnahme bleiben bestehen. Keine reale Pi-Mutation, keine neue Löschfreigabe.

### CP452 – Wiederanlauf unterbrochener Update-Rollback-Renames
`ZEC-BL-DEP-ROLLBACK-LIFECYCLE-001` bleibt freigegebener Pflichtscope des aktuellen Releases. CP451 fokussierte QA 48 PASS mit Exit 0; kompakte Originalberichte übernommen. CP452 bindet die vorbereitete und die zu rettende Baumidentität vor der ersten Rename-Operation. Neue explizite `rollback-reconcile-tree`-Operation erkennt ausschließlich eindeutig belegte Unterbrechung nach erster/zweiter Rename-Operation, optional unter stabiler Deployment-/Owner-Sperre und bestätigten inaktiven Units zweite Rename fortsetzen oder Ergebnis journalisieren. Keine Dienstaktivierung, keine Löschung, keine Bestätigung der wiederhergestellten Inhalts-/Root-Artefaktintegrität oder Readiness, keine Aufhebung des Installations-Holds. Vor erster Rename, fehlende/abweichende Identitäten, unklare alte Journale und Safety-Marker bleiben Review/HOLD. Tatsächlicher Cleanup und Datenintegration, Wiederherstellung der Root-Artefakte/Runtimeabnahme, erfolgreiche Backup-Retention, RBL-Gesamt- und Release-QA bleiben offen. Keine Produktivmutation. N14/Graph und alle sonstigen Verpflichtungen unverändert. Source-QA pending.

### CP453 – Gezielte Rohdatenintegration aus Rollback-Bestand
`ZEC-BL-DEP-ROLLBACK-LIFECYCLE-001` bleibt freigegebener Pflichtscope. CP452 126 fokussierte PASS/Exit 0; Owner-Lock-Reihenfolge im Review als konkreter Härtungspunkt erkannt und jetzt korrigiert: negative Command-Historie erst unter gehaltenem Owner-Lock prüfen, inaktive Units erneut bestätigen. `rollback-csv-recovery --integrate` ergänzt nach explizitem Hash ausschließlich eine historische V4-Rohdatei und deren exakt gebundenen Original-Manifesteintrag, nur offline unter Deployment-/Owner-Lock; gültiger Header, Rowcount, Zeitgrenzen, eindeutige ID, bekannte Config-Hashes, kein CSV-Overwrite, atomare Manifestaktualisierung und Wiederaufnahme nach CSV-Publikation. Kein DB-/Journal-/Config-/Command-Write, keine automatische Backfill-/Retentionwiederbelebung. Fehlende/abweichende historische Metadaten -> Review, Rohdatenrettung weiterhin möglich. Bestehende produktive Logdateien und Metadateneinträge bleiben erhalten. Zusätzlich explizite CSV-Importauswahl fail-closed statt Fallback auf gesamte Loghistorie bei fehlender Datei. Keine reale Integration oder Löschung auf Pi. Vollständige historische Nutzdatendisposition (DB/Journal/Config), konkrete Cleanup-Freigaben, Root-Artefakt-/Runtime-Recovery, erfolgreiche Backup-Retention, RBL-Gesamt- und Release-QA bleiben offen. Querbezug ZEC-BL-STORAGE-BACKFILL-001, keine neue Backfill-Policy. N14/Graph/übriger Ledger unverändert. Source-QA pending.


### CP454 – Exakt freigegebene Rollback-Bereinigung (Sourcekandidat)
`ZEC-BL-DEP-ROLLBACK-LIFECYCLE-001`: CP453 95 fokussierte PASS/Exit 0, Evidenz unabhängig gelesen. Expliziter neuer `rollback-cleanup`-Pfad: exakte Root-/Ziel-/Inventarbindung, private SHA-gebundene Freigabe mit Datendisposition und belegter Recoverybasis, offline unter bestehender Sperre, Mount-/Prozessreferenzprüfung im lokalen Namespace, kein pauschales Löschen, keine automatische Wiederholung bei Teilentfernung. Bestehende CP451-Journalbestätigung nach tatsächlicher Entfernung bleibt Pflicht. Metadata-Fingerprint ist kein Datengleichheitsbeleg; externe Daten-/Freigabeevidenz separat erforderlich. Keine reale Löschung oder Pi-Mutation, keine automatische Datendisposition. Source-QA pending; Backup-Retention, Root-Artefakt-/Runtime-Recovery, N14-/Graph-/Release-/Feldpflichten offen.


### CP455 – Begrenzte erfolgreiche Installer-Backup-Retention (Sourcekandidat)
`ZEC-BL-DEP-ROLLBACK-LIFECYCLE-001`: CP454 106 fokussierte PASS/Exit 0, Evidenz unabhängig gelesen. Konservativer Standard zwei jüngste verwaltete erfolgreiche Update-Archiv-/Config-Paare; nur nach exaktem COMMITTED und bestehender Deployment-Sperre markiert. Unveränderte aktuelle Backupidentität, keine Löschung fehlgeschlagener, unmarkierter/unklarer, veränderter oder älterer nicht klassifizierter Sicherungen; alte Reports/SHA erhalten. Keine rekursive Löschung, keine neue Backup-Architektur. Root-Artefakt-Snapshots bewusst separat erhalten bis Root-/Runtime-Recoveryabschluss. Retentionfehler ist Warnung nach erfolgreich abgeschlossenem Update, keine automatische Rückabwicklung. Externe Backup-/Admin-Konkurrenz bleibt betriebliche Ausschlussgrenze. Kein realer Pi-Löschvollzug, keine neue Freigabe. Source-QA pending; tatsächliche Nutzdatendisposition, vollständige Root-/Runtime- und RBL-/Releasequalifizierung, N14/Graph und alle übrigen Pflichten offen.


## P0-Scopeverschärfung 15.12.2026 – Command Integrity (CP455, RED-Nachweis CP456)

F1/F2 und systematische QA sind P0-Pflichtumfang des unmittelbar nächsten Releases. Keine Installation oder Publikation mit offenen kritischen Pfaden. Privatarchiv `ZEC_P0_COMMAND_INTEGRITY_UEBERGABE_20261215.zip`, Library `[private Bibliotheksreferenz in kanonischer Quelle erhalten]`, SHA256 `b60526998554589b53693672681ce096a230b3b60399897c9289a52cb702153a`, insbesondere 01–04 und UEBERGABE.md. Nutzerfreigabe 15.12.2026.

### ZEC-BL-CMD-PREPARATION-OSCILLATION-001
P0 / REQUIRED_NEXT_RELEASE / FIELD_OBSERVED_SOURCE_CONFIRMED / REPRODUCED / FIX_PENDING. 17 Preparation-Neutralisierungsereignisse bei positiver Intention, sechs im Datensatz nachvollziehbare Ladeabbrüche. CP406 und CP455 unverändert dynamisch reproduziert, beide Richtungen. Exakte Reihenfolge je realem Event offen. Pflichtumfang N01–N10, Block A/B/D. Keine Scopeverengung auf einen Fixture-Fix. Abhängigkeiten ARCH-SAFETY-PRIORITY-001, ARCH-ZENDURE-COMMS-001, CMD-OBS-001, BATCARE-001, CTRL-GRID-STALE-RECOVERY-001 und bestehende N14/Nacht-/Care-Aufträge bleiben erhalten.

### ZEC-BL-MEAS-COMMAND-TRUTH-001
P0 / REQUIRED_NEXT_RELEASE / SOURCE_CONFIRMED / REPRODUCED / FIX_PENDING. Eigene Fehlerklasse: V4 meldet positives/negatives Ziel als sent/effective bei realem 0/0-Publish; auch notwendige Preparation betroffen. T01–T03, Block C/D. Immutable event/device/session-bound per-property receipts; desired/attempted/published/transport accepted/readback/physical effect/recovery getrennt. Signed issued nur eindeutig, sonst UNKNOWN/NULL; historische Ambiguität kennzeichnen, keine erfundene Rückdatierung. FEATURE_DATA_DEPENDENCY_GATE über sämtliche Status-, Graph-, Inspector-, Command-Follow-, SQLite-, Measurement-, Replay-, Analyse-, Export-, Docs-/UML- und Testconsumer.

### ZEC-BL-QA-CODE-QUALITY-001 – P0-verbindliche Fortschreibung
REQUIRED_NEXT_RELEASE / TEST_ESCAPE_PARTIALLY_EXPLAINED / SYSTEMATIC_QUALIFICATION_OPEN. Vollständiges reales Pfad-/Transition-/Ordering-/Consumer-Inventar, unabhängige normative Oracles, kritische Bedingungswirkung, Reproduktion Originaldefekte, Mutation und Race-/Recovery-Folgen gemäß Block A/D und Q01–Q02. Bereits 52 ausgewählte Alt-Tests PASS bei nachgewiesen defektem Referenzsource; vier neue unabhängige Fälle RED. Keine Behauptung vollständiger Coverage. QA-RELEASE-AUTONOMY-001 und PROC-FEATURE-DATA-DEPENDENCY-001 fortgeltend. Installer-Restscope und alle anderen bestehenden Pflichten bleiben erhalten; P0 vor weiterer Arbeit daran.


## P0 Zwischenstand CP458 – 15.12.2026

F1/F2: PARTIAL_IMPLEMENTATION / ORIGINAL_RED_CASES_GREEN / REQUIRED_NEXT_RELEASE / RELEASE_BLOCKED. CP457 isolierter unforced dynamic conflict wait; CP458 immutable cycle receipt projection, kein Effekt aus Soll. 254 fokussierte Tests jeweils regulär/strict, CP406 vier RED, unabhängige Wiedereinbau-Mutationen je zwei RED. Kein vollständiger N/T/Q-Abschluss. Alle Restpflichten in CP458-P0-QA-Evidenz, insbesondere persistente Command Truth, Legacy-/Consumer-Disposition, anhaltende Konflikte, Schutzunterlassung, 17-Event-Modell, vollständiges Kontrollflussinventar. Kein neuer Feld-PASS. Installer- und N14-/Graph-Restscope unverändert.


## 15.12.2026 – Entwicklungsfortschreibung CP473 (Ersatzkandidat, keine Schließung)

P0 `ZEC-BL-CMD-PREPARATION-OSCILLATION-001`, `ZEC-BL-MEAS-COMMAND-TRUTH-001` und `ZEC-BL-QA-CODE-QUALITY-001` bleiben zwingend REQUIRED_NEXT_RELEASE / RELEASE_HOLD. CP459–472 zusätzliche Resync-, Stale-, Queue-, Eskalations-, Receipt-, historische Graph-/UI-/Status-/Export- und Graph-Numerik-Korrekturen erhalten; CP472 fokussierte QA 796 + 11 Subtests je Modus, externe QA-Evidenz separat gesichert. Dies ersetzt nicht die vollständige N01–N10/T01–T03/Q01–Q02- und V0.8-Disposition. Graph-Numerik `ZEC-BL-GRAPH-NUMERIC-BOUNDARY-001` technisch implementiert, finaler Releasepass offen. Installer-Lifecycle genehmigter CP448-Scope bleibt verbindlich. CP473: Root-Artefakt-Readback ergänzt (RBL-03/04/05), acht Negativkontrollen auf CP472, gezielte Positivkontrolle im Arbeitsbaum; vollständige Installations-/Rollback-/Runtimeprüfung, N14-Restabnahme, konkrete Legacy-Datendisposition und finale Release-/Feldevidenz nicht geschlossen. Siehe Source-Review CP473. Keine neue Version oder automatische Installation; Controller laut Nutzer ausgeschaltet.


## Fortgeltende P0-Arbeitsdisposition 15.12.2026 – CP481, vor Release
Diese datierte Fortschreibung aktualisiert nur betroffene Status in bereits vorhandenen IDs, keine neue Scopefreigabe. `ZEC-BL-CMD-PREPARATION-OSCILLATION-001`: CP479 Diagnosekorrektur für persistente Nichtnull-Unterausführung; CP480/481 korrigierte aktuelle Live-Recovery-Revalidierung inklusive finaler Write-Vorprüfung (beide Richtungen, eigenständige RED/GREEN). **OPEN / RELEASE_BLOCKER** für sichere Nichtnull-Wiederansteuerung bei dauerhaft nur HTTP-Readback trotz vorhandenem MQTT-Writepfad; keine eigenmächtige Erweiterung der bisherigen Null-Recovery-Freigabe. `ZEC-BL-MEAS-COMMAND-TRUTH-001`: CP463–471/477 Teilnachweise, finaler T01–T03/Consumer-/Browser-/Legacy-Vertrag offen; keine rückwirkende Wirkungsableitung. `ZEC-BL-QA-CODE-QUALITY-001`: CP481 53 reguläre und 53 strikte fokussierte Fälle auf identischer ausgeführter JUnit-Identität, davon 4 explorative Proben; keine Gesamtabnahme, großer P0-Lauf abgebrochen, nicht PASS. Original N01–N10/T01–T03/Q01–Q02 vollständig zu disponieren; N14/RBL/295/64 bleiben erhalten. UML 07/08/24 Arbeitsentwürfe, final alle 26. CP473 neuere Quellenkandidaten als CP458 bestätigt; keine aktive Änderung, kein No-Drop-Cutover. V18.4.4 Entwicklungslabel unverändert, Versionswahl und technische Freigabe weiterhin offen. Alle bisherigen IDs/Restpflichten unverändert erhalten.


## Fortschreibung 15.12.2026 – CP486/487 Nichtnull-Recovery

Fortschreibung derselben IDs nach Nutzerfreigabe 15.12.: `ZEC-BL-CMD-PREPARATION-OSCILLATION-001` und `ZEC-BL-ARCH-SAFETY-PRIORITY-001`: HTTP-Nichtnull-Recovery im eng genehmigten Festmodus-Teilfall SOURCE_IMPLEMENTED / FOCUSED_QA_PASS (CP483–486), bisheriger Teilblocker technisch adressiert; keine Schließung des P0-/Safety-Gesamtauftrags. `ZEC-BL-MEAS-COMMAND-TRUTH-001`: aktuelle Consumer-Impact-Gruppe 150 strikt PASS; T01–T03/finaler Consumervertrag weiter offen. `ZEC-BL-QA-CODE-QUALITY-001`: CP486 747 eindeutige P0-Fälle in 57 Dateien strikt PASS; 76 fokussierte auch regulär mit identischer Collection; F1/F2 Originalmutation je 2 erwartete FAIL/2 PASS auf isolierter Kopie. CP487 Pflichtmatrix, neue 07/08/24 Entwürfe und additive Quellenfortschreibung, kein vollständiger Release-PASS. N14/RBL/295/64, alle übrigen IDs, Restpflichten, frühere Befunde und Freigabegrenzen erhalten. Keine Versionswahl, kein Cutover, keine Installation.


## 15.12.2026 – Versionsentscheidung CP488

V18.4.5 ist die freigegebene Versionswahl für den bereits autorisierten Korrektur-/Härtungsscope, keine neue Fachfreigabe oder Statusschließung. P0, N14, RBL, vollständige QA, Dokumentation und No-Drop bleiben Pflicht.


## 15.12.2026 – V18.4.5 / CP491, aktueller Dokumentations- und Ledgerstand (Ersatzkandidat)

`ZEC-BL-DOC-ARCH-001`: V18.4.5 DATASHEET_CONTENT_VISUAL_PASS (CP489), DOC_UML_RELEASE_GATE=PASS (CP491; 26/26, 429 Referenzen); finale exakte Paketbindung/Release-QA noch offen. `ZEC-BL-QA-CODE-QUALITY-001`: CP491 zusammenhängender strikter Dokumentationstest 90 von 92 Fällen mit positiven Fortschrittsmarkern, dann Tool-Zeitlimit; kein Gesamt-PASS. Letzte zwei UML-Tests separat mit Exit 0 bestanden. Keine P0/N14/RBL/295/64-Schließung aus Dokumentationsgates. `ZEC-BL-CMD-PREPARATION-OSCILLATION-001`: CP476 explorativer Befund 50 W Deadband/150 W Mindestüberschuss und 133–138 W Restexport bei normalen Ramp-down-Zyklen bleibt unter N10/Regler-Interaktion nachvollziehbar; bestehende Low-Surplus-Policy, kein nachgewiesener Feld-/Safetydefekt, keine neue Strategie-/Defaultänderung. CP476 150-W-Fixture ist keine Defaultbehauptung. `ZEC-BL-PROC-CHKPT-LIBRARY-001`: CP491, 15.12.2026 23:03:18 MEZ, SHA256 5909527aef7262497bc20d881ce8820d0f06085aa0d81f24ab7afc8f54a30b63, Library [private Bibliotheksreferenz in kanonischer Quelle erhalten], 4334 Dateien/4333 Manifestpositionen, CHECKPOINT_LIBRARY_GATE=PASS. Alle bestehenden IDs/Anforderungen und alten Statusstände bleiben erhalten, aktuelle Disposition gilt nur in diesem Scope. Vollständige Release-/Paket-/Feldabnahme und Cutover ausstehend.


## 16.12.2026 – V18.4.5 / CP499, Dual-QA und Traceability (additiver Ersatzkandidat)

CP499 SHA256 7cb8e2daf0cca52e17bcf482ed3f58a8a7fa9535cb8187a1bc41d827bcb82511; Library [private Bibliotheksreferenz in kanonischer Quelle erhalten]; vollständig verifiziert. CP498: je 4497 Tests und 1226 Subtests in regulärer und strikter gruppierter Regression (beide Warnungsfilter), identische Collection; monolithischer Runner nicht ausgeführt. CP496 Chromium 105 Prüfungen; CP497 Numerikpflichtfälle und UML-Bindung aktualisiert. CP499 alle 4960 historischen Testreferenzen aufgelöst, keine fachliche Gesamtfreigabe. RELEASE_HOLD bleibt. `ZEC-BL-QA-CODE-QUALITY-001`: Native Python 3.9 und externe Tool-/Securitypflichten nicht bestanden. `ZEC-BL-MEAS-COMMAND-TRUTH-001` und `ZEC-BL-CMD-PREPARATION-OSCILLATION-001`: aktuelle Testbelege und F1/F2-Mutationen bestanden; Q01 und kombinierte Pfadabnahme offen. `ZEC-BL-PROC-CHKPT-LIBRARY-001`: additive Fortschreibung, keine Entfernung oder Cutover.


## 17.12.2026 – V18.4.5 / CP525: begrenzte Nutzerentscheidung ESLint und Deployment-Nachweis (additiver Ersatzkandidat)

`ZEC-BL-QA-CODE-QUALITY-001`: Nutzerentscheid 17.12.2026: „Lass uns ESLint für diesen Release umgehen“; nach explizitem Vorschlag der einmaligen Scope-Ausnahme bestätigt: „Sehr gut, mach weiter und schließ den Release ab“. ESLint 9.39.1 ausschließlich für V18.4.5 `DEFERRED_BY_OWNER`, kein PASS, keine globale Unterdrückung, keine permanente Regeländerung. Verbindlich im unmittelbar folgenden Release Werkzeug beschaffen, gepinnt ausführen, Findings konkret dispositionieren und Ratchet integrieren; keine neue Backlog-ID. Verantwortlichkeit: ZEC-Engineering, Wiedervorlage vor Freigabe des Folgereleases. Andere Safety-/Security-/QA-/Datenintegritäts-/Rollback-/Paketpflichten bleiben verbindlich. Q-WP3-Enforcement nicht als PASS werten.

CP518 vollständige duale Regression je 4529 + 1226 Subtests, unveränderte 796 Sourceprojektion; CP522 nativer Startpfad Python 3.9.2/aarch64 (105 Hashes) PASS für exakt gehaltenen Kandidaten. CP525 zwölf isolierte tatsächliche Installer-Teilpfad-Szenarien mit exakter ausgelieferter V18.4.4 und aktuellem gehaltenem V18.4.5-Paket; Fresh/Update, Recovery, Ablehnung, Backup/Datenkontinuität. RBL-01/02/05/06/12/14 Evidenz ergänzt, keine Feldinstallation, keine Löschfreigabe. Q01/N14 und Quality-Befunddisposition verbleiben offen; HOLD unverändert, finales installierbares Paket nicht freigegeben. Keine Schließung alter IDs; keine aktive Projektquellenänderung, Ersatzkandidat vor manuellem Cutover prüfen.


## 17.12.2026 - CP527 Wiederanlauf und Recovery-Nachweis (additiver Ersatzkandidat)

ZEC-BL-CMD-PREPARATION-OSCILLATION-001 / ZEC-BL-QA-CODE-QUALITY-001: CP526 vollständig verifiziert wiederhergestellt, kein späterer gesicherter Hauptentwicklungsstand. CP527 sechs zusätzliche integrierte Recovery-Fälle je Warnmodus PASS (Richtungswechsel, Konfigurationswechsel mit neuer Neutralitätsqualifikation, frisches 0/0/0 nach echter Preparation, beide Richtungen). Event74 synthetische Äquivalenz, keine exakte historische Rekonstruktion. 34 direkte Controller-Aufrufe und 7 Bridge-Aufrufe an 667 tatsächlich bestandene Testidentitäten gebunden, kein vollständiger Q01-Branch-/Consumer-PASS. CP518 Dual-QA und CP522 native sowie CP525 Deployment-Evidenz unverändert anwendbar im jeweiligen Umfang. Q01 und reviewed Quality-Baseline sowie finale Paketbindung offen; ESLint-Ausnahme ausschließlich wie CP525. ZEC-BL-ARCH-SAFETY-PRIORITY-001: N14-10 bestehender Niedrigüberschuss-Tuningbefund erhalten, keine Scopeerweiterung. ZEC-BL-DEP-ROLLBACK-LIFECYCLE-001: CP520 Prozessabbruchgrenzen im Modell, CP525 isolierte Transaktionen und CP522 native Startpfade; keine produktive Altbestandslöschung. 05 bleibt alleinige Ledgerautorität; aktive Quellen nicht geändert. RELEASE_HOLD bleibt.


## 17.12.2026 – V18.4.5 / CP539 technische Disposition und finale Paketstufe (additiver Ersatzkandidat)

`ZEC-BL-QA-CODE-QUALITY-001`: CP530 autonome Dualregression je 4533 + 1226 Subtests mit beiden strikten Warnungsfiltern, 797 Source-/Testdateien und 26 Pins. CP532 keine offenen Bandit-Befunde im Installations-/QA-Scope; elf historische unsichere Standardpfade nur eingeschränkt nutzbar, drei Publikationsbefunde vor Public Write zu bearbeiten; konkrete Ausnahmeprüfung bis 31.01.2027. Vier weitere Ratchets bestanden; Radon CP534 risikoklassifiziert, kein kosmetischer Refactoringauftrag. ESLint wie CP525 ausschließlich diese Version zurückgestellt, Folgerelease Pflicht; PSScriptAnalyzer im Publikationsscope.
`ZEC-BL-CMD-PREPARATION-OSCILLATION-001` / `ZEC-BL-MEAS-COMMAND-TRUTH-001` / `ZEC-BL-ARCH-SAFETY-PRIORITY-001`: CP534–539 gezielte Command-/Monitor-/Consumer-Disposition und wiederholte Originalmutationen, aktueller unveränderter Source 42/42 PASS, F1 8 und F2 36 erwartete Assertion-Fehler. Keine neue Autorität, keine physische Wirkungszusage; N14 historisch nicht rekonstruierbare Details NOT_EVALUABLE, reale Feldwirkung offen. CP476 Niedrigüberschuss-Tuningbefund bleibt erhalten.
`ZEC-BL-DEP-ROLLBACK-LIFECYCLE-001`: CP525 isolierte Installerpfade, CP538 native Python 3.9.2/aarch64 mit 105 exakt gebundenen Python-Dateien. Keine reale neue Installation, keine historische Cleanup-Freigabe.
`ZEC-BL-DOC-ARCH-001`: CP489 Datenblatt und CP491/517 UML, CP497 reale Browser-/Numerikprüfung, finale Dokument-/Paketprüfung separat. `ZEC-BL-PROC-CHKPT-LIBRARY-001`: CP539 SHA256 b149071bb17f61149e087f819768ff17779e3bb8976f9c854d4f93120b7e679e, extern verifiziert 17.12.2026 23:23:12 MEZ; alle 6901 Manifestpositionen. Finale Paketstufe keine eigenständige Installationsfreigabe. `ZEC-BL-REL-001` / `ZEC-BL-SEC-PUBLIC-REPO-001`: privates technisches Gate, reale Feldabnahme, Nutzerfreigabe und öffentliche Publikation strikt getrennt. Bestehende Originale/IDs und nicht freigegebene Umfänge unverändert.


## V18.4.6 · 18.12.2026 · Zusatz zum bisherigen Stand

ZEC V18.4.6 · `v18.4.6-20261218`

Der Installer aktualisiert V18.4.4 (v18.4.4-20261211) direkt oder V18.4.5 (v18.4.5-20261215). Die Regelung, der MQTT-Schreibpfad und die Leistungsgrenzen entsprechen V18.4.5. Ein offener Geräteauftrag kann die Regelung weiterhin sperren. Der geschützte Start ermöglicht in diesem Fall Webzugriff und Diagnose. Gerätewirkung, MQTT-Leistungsbefehle und Feldbetrieb bleiben separat nachzuweisen.

Offen bleiben die Klärung der Geräteausführung und verzögerten MQTT-Wirkung, die Prüfung der SMA-/Shelly-Anzeige, die Disposition der Altbäume und der reale Pi-Nachweis. Die letzte dokumentierte Rückkehr zu V18.4.4 erfolgte mit Warnungen. Produktivstatus und Freigabe folgen aus separaten Nachweisen.


## V18.4.7 · 19.12.2026 · Kandidat

ZEC-BL-ARCH-ZENDURE-COMMS-001 und AUTO Cross-Charge. Feldnachweis offen. Der Installer unterstützt V18.4.4, V18.4.5 und V18.4.6. Bei Netzbezug zieht AUTO die relevante Ladeleistung des Primärspeichers vor der Berechnung des Stellschritts ab. Der Regler begrenzt die Entladung auf den Restbedarf einschließlich frisch gemessener eigener Entladung.

## Schreibkanal wählen

MQTT ist voreingestellt. Für SolarFlow 2400 AC+ kann der Betreiber lokal und exklusiv auf HTTP umschalten. Ein erreichbarer MQTT-Broker bleibt für die bestehende Betriebsüberwachung erforderlich. Es gibt keinen automatischen Kanalwechsel und keine parallele Wiederholung. Die unverschlüsselte Geräteschnittstelle nur im vertrauenswürdigen privaten LAN einsetzen. Geräte-IP und Seriennummer müssen passen. Lokale API und Nutzung für Telemetrie aktivieren. Der Speicher muss SmartMode 1, fehlerfreie aktuelle Daten und neutrale Leistung melden.

Bei ungeklärtem Altbefehl, anderem aktiven Regler oder unsicherer Befehlslage keinen Kanalwechsel durchführen. Eine lokal entfernte Sperre ist kein Gerätenachweis. Erst bei exklusiver Steuerung und geklärten Voraufträgen als pi ausführen.

```bash
cd /opt/zendure-controller &&
sudo systemctl stop zendure-controller.service &&
python3 -B -m tools.select_command_channel http &&
sudo systemctl start zendure-controller.service
```

Das Werkzeug fordert WECHSEL an und prüft drei frische neutrale Messungen. Bei Fehler bleibt der Dienst gestoppt. Rückwechsel im gleichen Ablauf mit mqtt. Die Auswahl liegt privat in ~/.zec-command-channel.json. Keine Änderung des Autostarts. HTTP sendet pro freigegebenem Feld einen POST an /properties/write. Readback über /properties/report und beobachtete AC-Leistung bleiben getrennte Prüfungen. Bei unklarer Übertragung bleibt der Auftrag gesperrt. Kein Löschen von Sperren. /status zeigt command_transport, http_command_status, http_command_count, command_effect_confirmed und zendure_system_signed_power. /ready prüft Laufzeitvoraussetzungen. Die Feldabnahme ist offen.

Protokollgrundlage ist die [Zendure zenSDK Dokumentation](https://github.com/Zendure/zenSDK).


## V18.4.8 · Arbeitsstand und offene Feldabnahme

## Befehlsweg, SmartMode und Wiederanlauf

Für den SolarFlow 2400 AC+ kann HTTP lokal als alleiniger Schreibkanal dienen. Der Broker bleibt für tatsächlich genutzte MQTT-Quellen und ausdrücklich konfigurierte Sicherheitsbedingungen erforderlich. ZEC wechselt bei einem Fehler keinen Kanal. Eine zurückgesetzte ID braucht drei neue, zeitlich fortschreitende, zusammenhängende neutrale Berichte über mindestens sechs Sekunden. Das gilt als neue Beobachtungsbasis und beweist keinen Reboot.

Bei einem zulässigen Leistungsbedarf und sicherer Neutralität darf ZEC über HTTP nach drei bestätigten Berichten mit SmartMode 0 einmal ausschließlich smartMode=1 schreiben. Der Versuch wird vorher dauerhaft vermerkt. Eine stabile 1 und ein neuer Regelzyklus sind Voraussetzung für Leistung. Bleibt der Ausgang unklar, am Gerät prüfen. Kein automatischer zweiter Versuch durch Zeitablauf oder Neustart. Über MQTT ist eine vor Ort bestätigte 1 erforderlich.

Ein Versuchszähler dient der Diagnose. Ein erneuter automatischer Recovery-Versuch erfordert veränderte Gerätebedingungen und Wartezeit. Unter Settings → Kommandowirkung & Resync stehen Soll, letzter Sendeversuch, Register und physische Wirkung getrennt. Zur Klärung STOP/HOLD speichern, die tatsächliche Neutralität und exklusive Steuerung vor Ort prüfen und „Zurücksetzen prüfen“ wählen. Erst nach Bestätigung und drei neuen neutralen Messungen über mindestens sechs Sekunden archiviert der Controller lokale Sperren. Bei Fehler bleibt er gesperrt. Der Reset selbst sendet nichts und hält STOP/HOLD aufrecht. Niemals einen Reset als Nachweis der physischen Wirkung werten.

## Unterbrochene Installation V18.4.7

Nur beim verifizierten ursprünglichen TREE_MUTATED-Update, mit laufendem Eigentümer in STOP_HOLD auf 8080. Vor dem normalen Update am separat geprüften Paket zuerst die Option `--preflight-only --inspect-interrupted TX` verwenden. TX ist die vollständige bestehende Transaktions-ID. Für den getrennten Abschluss ist `--resume-interrupted TX active` für aktives Replay oder `--resume-interrupted TX inactive` für inaktives Replay vorgesehen. Der Betreiber legt dies bei fehlender Vorgeschichte ausdrücklich fest. Bei abweichendem laufendem Dienst kein automatischer Stopp. Der Autostart bleibt unverändert. Die historische Einstellung ist bei fehlender Evidenz unbekannt.

Ein etwaiger Start betrifft nur Replay. Root-Dateien und Sicherungen, Version, Status, aktuelle Neutralität, Fortschritt, Graph und bei aktivem Replay dessen Health auf Port 8090 müssen stimmen. Die eng begrenzte HTTP-Neutralausnahme erfordert zusätzlich die ausdrückliche Option `--allow-degraded-telemetry`. Fehlende oder widersprüchliche Nachweise lassen die ursprüngliche Transaktion offen. Erst nach Bericht und COMMITTED kommt ein gesondertes Update infrage. Keine Installationsfreigabe bei RELEASE_HOLD. Feldwirkung offen.

## V18.4.9 · ZEC-BL-DEP-ROLLBACK-LIFECYCLE-001 und ZEC-BL-CMD-PREPARATION-OSCILLATION-001

Technische Stabilisierung. Reale Wiederaufnahme, unabhängige Wirkung und Recovery bleiben offen.

## Wiederaufnahme und Update bei ausgeschaltetem SmartMode

Im manuellen STOP/HOLD sendet ZEC bei SmartMode 0 keine Aktivierung und keine dynamischen Limits. Eine Installation kann bei exklusiver HTTP-Steuerung mit der Option `--allow-degraded-telemetry` trotzdem technisch abschließen. Dazu müssen Gerät und laufende Instanz eindeutig sein, beide Soll- und Istlimits sowie die AC-Leistung bei 0 W liegen und die übrigen Prüfungen bestehen. Die einzige Registerabweichung darf SmartMode sein. Offene Schreibvorgänge und zusätzliche Schutzsperren verhindern die Ausnahme.

Für eine unterbrochene V18.4.7 sind drei fortschreitende neutrale Geräteberichte und Regelzyklen nötig. Die Wiederaufnahme prüft die alte Transaktion separat. Bei unbekannter Vorgeschichte legt der Betreiber das Replay-Ziel ausdrücklich fest. `inactive` lässt einen inaktiven Dienst aus. Kein Autostartwechsel. Ein anschließendes Update benötigt die Option erneut. Es prüft mindestens 15 konsistente Beobachtungen über mindestens 30 Sekunden und mindestens drei unterschiedliche Berichte. Ein sonst gültiger Bericht im kurzen Abfrageintervall über fünf bis einschließlich acht Sekunden zählt nie als Bestätigung. Es muss eine neue frische Meldung folgen.

Der Bericht vermerkt `NEUTRAL_STANDBY` und `PASS_WITH_WARNINGS`. Die Runtime meldet weiterhin `ready=false`. Gerätewirkung bleibt `NOT_EVALUABLE`. Bei einem Abbruch das Journal und den Bericht prüfen. Keinen weiteren Installer starten, solange die alte Transaktion offen ist. Ein lokaler Reset ersetzt keine Prüfung des Speichers.

## 22.12.2026 · ZEC-BL-ARCH-EVCC-INTERLOCK-001 · Prüfkandidat V18.5.0

Entwicklungsauftrag vom 22.12.2026. Vorherige Einträge bleiben als Historie erhalten. Laufzeitentwurf und Laborfälle angelegt. Produktivfreigabe offen. Die ursprüngliche WP4-Matrix und fünf Übergangskanten bleiben vollständig im Umfang. Kein Abschluss aus synthetischen Ergebnissen. Offen sind der reale Gerätebezug und konkurrierende Schreiber, Zustandsalter, Betriebsarten und Opt-out, Notladung bei EVCC-Vorrang, Übergabe nach Abbruch und der physische Leistungsnachweis. Rückmeldung nach Installation V18.4.9 per R3 belegt nur den technischen Start. EVCC als alleinige Fehlerursache ist nicht belegt.

## 22.12.2026 · Fortschreibungsvorschlag WP4 · RC3

E1–E4. Feldbefund V18.4.9 nach EVCC-Pause unter 0.321.0, Modus normal, AUTH, SmartMode 0 und gridOffMode 2. CP617 reproduziert und korrigiert im Labor den verlorenen Übergabenachweis über WAIT_CYCLE. X-03, SFT-04 und EVX-10 bleiben offen. Konflikthinweis bei Notladebedarf, keine automatische Ausnahme. Beleg des Geräts, Timing, Matrix und Feldwirkung weiter prüfen. Historie und Freigabegrenzen gelten fort.

## 22.12.2026 · Ergänzung WP4 nach Betreiberentscheidung

SFT-04, EVX-10 und X-03 fachlich entschieden. EVCC hat Vorrang, ZEC warnt sofort und prüft den Notladebedarf nach Rückgabe neu. EVCC 0.321.0 mit 10-s-Zyklus und zwei steuerbaren Geräten, davon eine numerische ID, einmal authentisiert zugeordnet. Prüfstand und Feldabnahme getrennt. Fortschreibungsvorschlag für 05.


## 22.12.2026 · ZEC-BL-ARCH-EVCC-INTERLOCK-001 · Ergänzung

Empfang nach ID-Rücksprung und Steuerfreigabe getrennt. Beobachtete Stufe 2 ist keine Freigabe. Erster lokaler EVCC-Geräteabgleich bei 0.321.0 gelungen. Freigabevertrag auf diese Version und lokalen dokumentierten Adapter begrenzt. Vorrang EVCC mit Warnung auch bei Notladebedarf, nach Rückgabe erneute Auswertung. Feldbeobachtung der ersten Übergabe mit anschließender Gerätewirkung bleibt offen. Bedeutung von faultLevel 2, Grund der ID-Rücksetzung, dauerhafte MQTT-Störung, zukünftige EVCC-Versionen und unabhängige konkurrierende Schreiber weiter nachverfolgen. Alle Vorgängerfälle bleiben erhalten.


# Ergänzungsvorschlag für 05 und 07 · 23.12.2026

Keine Einspielung. 05 bleibt alleinige Ledgerquelle. Alle bisherigen IDs, Restpflichten und fachlichen Entscheidungen bleiben gültig. Quelle des neueren Auftrags ist die geprüfte V19-Übergabe, SHA256 1e4f04fcaa011358a51b1651f7e2bd6d01b41862ee314299ba85c3b94bd2cdd7. Die enthaltene Kopie der aktiven Quellen dient dem Abgleich und ist keine QA-Abhängigkeit.

## 07 · reale Evidenz und Labor trennen

V18.5.0 nach einmaliger R5 technisch COMMITTED. Am 22.12. meldete die Anlage einen unklaren SmartMode-Versuch 1368 und danach passende Werte ohne gesicherte Zuordnung. Nachts −400 W bei −399 W Ist, später SAFE_STATE und PRECHECK_FAILED_ID_REVERSED bei fehlendem SOC. Ein physischer Stopp ist offen. Die Ursache des ID-Sprungs und eine Beteiligung von EVCC oder Care sind ungeklärt. Weitere Einzelheiten im Auftrag. Keine aktive Feldprobe. Keine erneute R5.

CP634, 20e1c7b1da6123377e0c81999bd155665458d43955a58c757c9d40ab70b7a925, v18.5.0-20261222. Verifikation von 1366 Dateien einschließlich Manifest, Dateimodi und 850 Produktdateien. 269 Bestandsfälle bestanden. Das simulierte Gerät schreibt keine Hardware. Die ersten vier Gegenproben in red.log scheitern bei beide Richtungen betreffendem STOP, Nacht-SAFE_STATE und fehlender differenzierter SmartMode-Klärung. 32 zusätzliche Bestandsfälle im Lauf stammen vom direkten Klassenimport. Die aktive Testdatei importiert das Modul und sammelt sie nicht doppelt.

## 05 · Fortschreibung bestehender Aufgaben, alle offen bis zur Einzelabnahme

- ZEC-BL-ARCH-SAFETY-PRIORITY-001 und ZEC-BL-CMD-OBS-001, P0. Nach einem ID-Rücksprung wartete die Messfolge unter Last auf vorherige Neutralität. Tatsächlicher Nullversand blieb aus. Der bisherige Neustarttest deckt das Gerät in Ruhe ab. Neu sind ein eigener aktiver Auftrag, unabhängiger AC-Fluss, Neusynchronisierung unter Last, Prüfung der Hoheit und späterer physischer Stopp. SmartMode nach unklarem Versuch separat beobachten. Erfolg eines anderen Writes ist keine Quittung. Keine zeitgesteuerte Entsperrung.
- ZEC-BL-ARCH-EVCC-INTERLOCK-001 und ZEC-BL-BATCARE-001. CP634 implementiert HTTP mit optionaler lesender EVCC-Kopplung. Der jüngere Nutzerentscheid gibt EVCC Vorrang auch bei Notladebedarf. Warnung und Neubewertung bei Rückgabe erhalten. Keine Änderung der Care-Policy. Die 78 ursprünglichen Fälle in wp4/rc5/final629/WP4.csv samt Feldgrenzen bleiben erhalten.
- ZEC-BL-UI-SETTINGS-SECTION-NAV-001, ZEC-BL-UI-STATUS-002 und ZEC-BL-STORAGE-PERF-001. Kanalwahl, Persistenz, Status, UI, vollständige Einstellungen, SOC-Tagesgraph und Messprogramm gemäß Auftrag. ZEC-BL-REL-001 und ZEC-BL-DEP-003 umfassen getrennte Programme und Daten, sichere Umschaltung und die Unterscheidung zwischen offenen und archivierten Reset-Markern. Keine neue Betriebsfreigabe.
