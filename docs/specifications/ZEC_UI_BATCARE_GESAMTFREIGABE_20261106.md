# ZEC – konsolidierter UI- und Battery-Care-Freigabestand für das nächste reguläre Release

**Stand:** 06.11.2026 (Europe/Berlin)  
**Autorität:** Nutzer-Einzelentscheidungen 03.–06.11.2026; kanonisches Master-Ledger `05_ZEC_BACKLOG_AND_ROADMAP.md`.  
**Basis:** Reale, allgemein feldabgenommene V18.0.1 / Build `v18.0.1-20261102`; Original-ZIP-SHA256 `db6e48230362e5161b9a3b4083a5f3246ce17af50c27b7459cb1e7b30a9188cc`.  
**Status:** `FACHLICHER_SCOPE_KONSOLIDIERT / EINZELENTSCHEIDUNGEN_APPROVED / NO_PRODUCT_IMPLEMENTATION_AUTHORIZATION`. G03 und B02 bewusst zurückgestellt. Kein neuer Release- oder Feld-PASS.  
**Termin:** nächstes ohnehin anstehendes reguläres Release, keine isolierte Neuinstallation.

## 1. Beschlossener Kartenumfang – G01 und K01–K07

| ID | Verbindlicher Sollzustand | Entscheidung |
|---|---|---|
| **G01** | Kompakter SoC-Tagesgraph-Tooltip: Zeit; für beide Speicher dynamisch dieselben Namen wie auf ihren Karten, jeweils `-SoC` und `-Leistung`; **SoC-Grenzen** je Speicher; bei fehlenden historischen Primärgrenzen **`—`**, Zeile bleibt sichtbar; `Nachtreserve` statt irreführendem `Reserve` oder uneinheitlichem `Nacht`; **max. zwei** präzise Battery-Care-Zeilen zu Ereignis und beobachtetem Status. Keine lange Einzelereignisliste, zweite Aufklappebene oder pauschaler technischer Disclaimer. Vollständige Ereignis-/Graph-/Journalhistorie bleibt zugänglich. | `APPROVED` |
| **K01** | Bei tatsächlich gültigem aktuellem SoC von 0 % bleibt `0 %`. Bei fehlendem/null oder veraltetem SoC zeigt die jeweilige Karte **`—`** und einen neutralen Ring, keine vermeintliche 0-%-Füllung. | `APPROVED` |
| **K02** | Bei veralteter Istleistung: `—` und `nicht aktuell`; bei fehlender Istleistung: `—` und `nicht verfügbar`. SoC unabhängig weiter anzeigen, wenn er gültig/aktuell ist. Schutz-/Fehlermeldungen nicht verdrängen. | `APPROVED` |
| **K03** | Bei gültiger, aktuell gemessener und auf ganze Watt gerundet **als 0 W** angezeigter Istleistung normaler Zustand auf **beiden** Karten `neutral`, vorbehaltlich höherpriorisierter Schutz-, Grenz-/Ziel-/Wirkungszustände. | `APPROVED` |
| **K04** | Bei 0 W lautet eine sichtbare Balkenbeschriftung `Leistung` statt `Ladeleistung`; außerhalb neutraler UI-Zone bleiben `Ladeleistung` und `Entladeleistung`. | `APPROVED` |
| **K05a** | **Zwei dauerhaft sichtbare kompakte Zeilen** je Speicherkarte: `Noch ladbar` und `Noch entladbar`, je **% und kWh** soweit jeweils belastbar; keine Umschaltung nach Leistungsrichtung. Variante A. Die ältere Planung „nur eine Restenergiezeile“ ist ausdrücklich **SUPERSEDED**; ihre historische Quelle bleibt erhalten. | `APPROVED` |
| **K05b** | Balkenspur dauerhaft sichtbar bei vorhandener Skala; grüner Lade- und orangefarbener Entladebalken wachsen **beide links → rechts**. Reine **UI**-Neutralzone `−30..+30 W` inkl. anhand gerundeter **angezeigter** Leistung: 0 W `neutral`, Betrag 1–30 W `nahe neutral`; in der Zone neutrale Balkenfüllung (keine aktive Lade-/Entladefarbe), Wattwert bleibt unverändert. Ab +31/−31 W Richtungsanzeige unter Beibehaltung verständlicher Begriffe wie `trägt Hauslast`. Kein Schalt-/Regler-Deadband-Eingriff. | `APPROVED` |
| **K06** | SoC/Ring, Istleistung, Balken, normaler Leistungszustand sowie **beide** Restwerte auf dem bestehenden **1-s-Live-UI-Pfad** konsistent aktualisieren, sofern zugrunde liegende Daten gültig/aktuell sind. Struktur-/Grenz-/Controller-/Battery-Care-Information weiter über den unabhängigen **3-s-Struktur-UI-Pfad**; keine Vermischung zeitlich unvereinbarer Daten, kein Rückschritt durch verspätete alte HTTP-Antworten; keine zusätzlichen Hardwareabfragen/Regleränderungen. Benutzerwortlaut: `Aktualität`, `aktuell`, `veraltet`. | `APPROVED` |
| **K07** | Zendure bei neutraler Istleistung und erreichtem konfigurierten ZEC-Max-SoC **unter 100 %**: `Max-SoC erreicht`. `voll` bei beiden Speichern **nur** bei gültig gemessenen 100 % SoC und neutraler Istleistung; Primärspeicher-**Anzeigeobergrenze** allein begründet nie `voll`. Vorrang der Schutz-/Fehler-/tatsächlichen Leistungs-/Wirkungsmeldungen. | `APPROVED` |

**Darstellungsvorrang:** Schutz/Fehler/STOP/Command-Wirkung vor normalen Messzuständen; fehlende/veraltete Daten **für jedes Feld separat** behandeln; SoC-Spezialzustände K07 bei aktuell gültigem SoC und neutraler Istleistung vor K03/K05b; danach normale Ladungsrichtung. Ein gültiger SoC macht veraltete Istleistung nicht aktuell und umgekehrt. Ein wahrer Messwert 100 % ist hier eine SoC-Beobachtung; daraus wird kein neuer BMS-Reglervertrag abgeleitet.

**Datenwahrheit bei Restenergie:** Prozentpunkte und kWh nur aus gültigem SoC, gültigen zutreffenden Grenzen und verlässlich bekannter Kapazität berechnen. Fehlt nur die Kapazität, darf eine verlässliche Prozentangabe bestehen bleiben, aber kWh `—`; keine erfundene 0. Die Formeln/Quellenverträge bleiben ohne gesonderten Auftrag unverändert.

**Bewusst unverändert:** Kartenlabel `Lade-/Entladegrenze` ohne zusätzliche Herkunftsprosa, gerätespezifische Begriffe (etwa `trägt Hauslast`), normale SOC-Ringfarbregeln, getrennte MQTT-/Modbus-Quelleninformationen, Schutz- und Battery-Care-Funktionssemantik. Eine zusätzliche kompakte Restenergiezeile ist ausdrücklich genehmigt; sonst keine unnötige Standardkartenhöhe.

## 2. SoC-Tagesgraph – G02, G03, G04

| ID | Entscheidung | Status |
|---|---|---|
| **G02 – Positionierung** | **Desktop D1:** bewährter schwebender G01-Tooltip bleibt am ausgewählten Messzeitpunkt; bewegt sich abhängig von der **vertikalen Mausposition** auf die gegenüberliegende obere/untere Seite. Bei senkrechter Mausbewegung und konstanter X-Position bleibt derselbe Messzeitpunkt markiert. Kein nervöses Umschalten an der Mitte (ruhige Umschaltschwelle/Hysterese); bei Platzmangel auch horizontal ausweichen, innerhalb sichtbaren Browserfensters bleiben, nicht über andere Statuskarten ausufern. **Mobil M1:** vorhandene Inline-Detailanzeige unter dem Graphen unverändert als Bedienmodell, nur G01-Inhalt kompakter. | `APPROVED` |
| **G03 – Ereignismarker** | **Variante A:** orange gestrichelte Marker bleiben **unverändert** und einzeln sichtbar. Keine Clusterdarstellung, kein Löschen/Verdichten der historischen Events. Ein optisches Gruppieren bleibt als nachvollziehbare **DEFERRED-Option im Master-Ledger**, nicht Implementierungsumfang des nächsten Releases. | `DECIDED_UNCHANGED / DEFERRED_OPTION` |
| **G04 – Laden/Nachladen** | Gleiche Spinner-/Ladeanzeige wie auf der Graph-Seite beim erstmaligen Laden oder Datumswechsel des SoC-Tagesgraphen. Automatisches Nachladen möglichst **unaufdringlich**, vorhandene Kurven bleiben sichtbar, solange gültig; keine periodische großflächige Modal-Überlagerung/kein Flackern. Bestehende Lade-, Abbruch-, Cache-, Fehler-/Timeoutlogik erhalten. Keine zusätzlichen Abfragen. | `APPROVED` |

**G01 Kurzbeispiel** (Werte illustrativ, nicht als Defaults):

```text
Mo., 02.11.2026 · 08:02
Zendure-SoC                  19 %
SMA Sunny Island-SoC         29 %
Zendure-Leistung            +269 W
SMA Sunny Island-Leistung  +1,47 kW

SoC-Grenzen
Zendure                 Min 15 % · Max 99 % · Nachtreserve 35 %
SMA Sunny Island        —

Battery Care
PV-Vorrang angefordert · [dynamische Anzahl] Wechsel
Zendure-Ladung beobachtet · +269 W
```

Bei tatsächlicher Nichtwirkung/Warnung darf keine harmlose Verdichtung den kritischen Sachverhalt verbergen. Gleichzeitig beobachtete Ladung ist nicht ohne Grundlage als **durch** Battery Care verursacht auszugeben. Die Ereignisanzahl wird aus den realen Daten bestimmt.

## 3. Battery Care – letzte beobachtete Volladung / Herstellerkalibrierung

**B01 / neuer Ledgerpunkt `ZEC-BL-BATCARE-FULLSOC-OBS-001`:**

- Bei **aktivem** Battery Care eine **einzige kompakte Statuszeile** innerhalb des bestehenden Battery-Care-Bereichs: `100 % SoC zuletzt vor 2 Tagen` (nur Beispiel). Kein Datum als Standardtext, kein Disclaimer zur internen BMS-Zellkalibrierung.
- Grundlage ist die letzte tatsächlich von ZEC beobachtete **gültige aktuelle 100-%-SoC-Messung** der Zendure. Bei unbekannter Historie: `100 % SoC zuletzt: —` oder ebenso kurze fehlende-Angabe; niemals 0 Tage oder ein erfundenes Datum. Beobachtung/Vormerkung läuft **auch bei inaktivem Battery Care**, Anzeige nur im vereinbarten Care-Kontext. Die reine 99-%-Obergrenze darf nicht als 100-%-Ereignis gelten.
- Ein kleiner persistenter, gerätegebundener Zeitstempel/Ereigniszustand wird nur beim gültigen 100-%-Erreichen bzw. fachlich relevantem Zustandswechsel geschrieben, **nicht in jedem Regelzyklus**. Er überlebt Neustart/Update/Retention, gehört in den gültigen Datenbackup-/Migrationsvertrag, wird bei Gerätetausch nicht stillschweigend übertragen; bei unbekannter Vorgeschichte keine lange historische DB-Vollsuche auf dem Pi. Ablageort/Dateiformat sind eine spätere, separat prüfbare technische Entscheidung, nicht als bereits implementiert behaupten.
- Das geräteseitige `socStatus` (Kalibrierung aktiv, falls bei diesem konkreten Gerät/Firmwarestand über den **bestehenden** Zendure-Telemetriepfad tatsächlich geliefert) als **optionale read-only Diagnose** auswerten; keine zusätzlichen Polls, kein Kommandopublisher, kein Fehler wenn nicht verfügbar, nicht mit dem Zeitstempel einer Volladung gleichsetzen. Verfügbarkeit und Feldvertrag vor Entwicklung gegen echte Telemetrie/SDK prüfen.
- Bei Zendure-Max-SoC **unter 100 %** einen kurzen dynamischen Hinweis im relevanten Settings-Hilfetext und/oder bestehenden Battery-Care-Info-Kontext: reguläre Volladung wird durch diese ZEC-Grenze begrenzt, eine SoC-Abweichung kann langfristig zunehmen; Zendure **kann** selbst eine Kalibrierladung bis 100 % durchführen (abhängig von Gerät/Firmware/Einstellung, möglicherweise auch mit Netzladung). Keine neue dauerhafte lange Kartenzeile und keine pauschale Garantie über tatsächliche Häufigkeit oder verfügbare BMS-Daten.
- **Kein** BMS-Balancing-Nachweis, keine neue Hardware-/Regler-Semantik und keine Nachfrage nach zellinterner Kalibrierevidenz für diese Anzeige. Fokus ist die praktisch erreichbare 100-%-Beobachtung.

**B02 / neuer Ledgerpunkt `ZEC-BL-BATCARE-CALIBRATION-AUTO-001`:** Option einer **ZEC-eigenen** periodischen Volladung (z. B. nach 4 Wochen) bleibt **DEFERRED / NO_CODE_AUTHORIZATION**, nicht gelöscht. Erst nach geräte-/firmwarebezogener Untersuchung, ob/unter welchen Bedingungen Zendure autonom kalibriert und wie dies mit Battery Care, Max-SoC, Lade-/Netzstrompfaden und Sicherheitsprioritäten zusammenspielt, über den Produktnutzen neu entscheiden. **Keine vierte aktive Schutzstufe und kein neuer Sollwertpfad** im nächsten regulären Release.

## 4. Releaseumfang und zwingende Grenzen

**Für nächstes reguläres Release fachlich genehmigt:** G01, G02, G04, K01–K07 inklusive K05a/K05b, B01 (Volladungsalter, persistente Beobachtung, optional verfügbare `socStatus`-Diagnose und der kompakte Max-SoC-Hinweis). Die bestehenden anderen Backlogpunkte (einschließlich Installer-Erfolgsmeldung und weitere offene V18.0.1-Evidenzen) bleiben eigenständig und werden nicht durch diese Scopezusammenstellung geschlossen oder verdrängt.

**Nicht im Änderungsumfang:** G03-Markergruppierung, B02-vierte Stufe, neue Controller-/Command-/Safetyfunktion, automatische netz- oder PV-gesteuerte Kalibrierladung, Änderung der tatsächlichen SoC-Limits, Regler-/MQTT-/Modbus-/Firmwarezyklen. Keine stillschweigende neue Datenretention oder Hardwarepolling.

**Freigabetrennung:** Fachliche Einzelgenehmigungen und Konsolidierung **sind keine Freigabe zur Softwareentwicklung**. V18.0.1 bleibt laufend und unverändert. Vor Beginn eines größeren Codeblocks Modell-/Thinking-Eignung bestätigen, unveränderte reale Releasebasis prüfen, zusammenhängenden Entwicklungsscope ausdrücklich freigeben, anschließend nach `01`/`06` checkpointen und vollständig testen.

## 5. Abnahmekriterien für späteren freigegebenen Entwicklungsblock

1. **K01/K02:** aktuelle `0 %/0 W`, `null`, invalide/veraltete Werte, SoC/Leistung unabhängig, Datenwiederkehr, keine synthetischen 0. 
2. **K03–K07:** −31/−30/−1/0/+1/+30/+31 W; 99/100 % SoC; Zendure-Max 80/99/100 %, Primäranzeige-Max unter 100 %, Grenzwert- und Schutzprioritäten; Richtung beider Balken links→rechts, dauerhafte neutrale Spur.
3. **K05a/K06:** zwei Restzeilen mit % und kWh, fehlende Kapazität, Limits/SOC im asynchronen 1-s-/3-s-Pfad, verspätete Antworten, Gerätequellenalter; keine zusätzlichen Datenabfragen oder Reglerzyklen.
4. **G01/G02:** 0/1/10/100+ Care-Events, lange Gerätenamen, wechselnde vertikale Mausposition bei gleichem Zeitpunkt, Browserränder/Scrollbar, mobile M1-Inline-Anzeige, keine zweite Detailebene, kritische Fehler im Überblick, dynamisch korrekte Zeit/Grenzen.
5. **G03:** Regression beweist **unveränderte** individuelle Eventmarker, Eventdaten und Journalhistorie.
6. **G04:** Erstladen, Datumswechsel, schnelle Datumswechsel mit Abbruch, Cache-/Autorefresh, langer Request, Timeout-/Fehlerstate, Browser-Visibility; keine leere irreführende Graphfläche bei Hintergrundrefresh.
7. **B01:** 100-%-Erstbeobachtung; 99-%-Limit; Care ein/aus; Uhrzeit-/Tageswechsel, Neustart, Konfigwechsel, Gerätetausch, Retention/Backup/Restore; fehlendes/stales SOC, keine I/O-Schreibflut; optionaler `socStatus` fehlt/variiert; keine Kalibrierkommandos.
8. **Layout:** Desktop 1280/1769 px, Mobil 320/375/390/430 px, Standard/Experte, Screenreader, lange Gerätenamen und Gerätetypabweichungen, Kartenhöhe/Graphbreite/Tooltip-Viewport vor/nach Änderung; Datenwarnungen dürfen nicht verschwinden.
9. **Produkt/Release:** Vollständige Release-/Safety-/No-Regression-/QA-/Manifest-/Datenblatt-/UML-/Checkpoint-/Library-Gates nach `01`, `03`, `06`; Field Acceptance erst nach tatsächlicher Pi-Installation. Keine gefälschte Geräte-/BMS-Wirksamkeitsbestätigung.

## 6. Provenienz / nicht automatisch kanonische ältere Reviewstände

- `ZEC_V18_0_1_SPEICHERKARTEN_PARITAETS_AUDIT_20261103.md`: read-only Quell-/Screenshot-Audit, 12 Befunde.
- `ZEC_V18_0_1_UI_PARITY_TOOLTIP_EINZELFREIGABE_20261103.md`: **historische** initiale Vorschläge; „K05 nur eine Zeile“ und `G01–G03 pending` sind durch neuere Nutzerentscheidungen teilweise überholt.
- `ZEC_G01_K01_K07_FACHLICHER_GESAMTFREIGABESTAND_ZUR_PRUEFUNG_20261106.md`: vorheriger Review, G02/G03/G04/B01 noch nicht final berücksichtigt. Verbleibt als Provenienz, wird nicht als aktueller Gesamtstatus ausgegeben.
- Aktuelle Produktimplementierung/Real-Pi-Evidenz weiterhin V18.0.1; kanonische Entwicklungs-/Roadmapplanung ausschließlich im neuen, additiv fortgeschriebenen `05`.
