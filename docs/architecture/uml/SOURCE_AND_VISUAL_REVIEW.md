# V19.0.2 · Prüfung am 30. Dezember 2026

Eigenprüfung des Entwicklungsstands. Die aktualisierten Blätter 07 und 08 wurden nach der AUTO-Entscheidung erneut gerendert und einzeln geprüft. Die Prüfung umfasst die Rückkehr bei drei bestätigten Berichten innerhalb derselben Sitzung sowie den Abbruch durch Stop/Hold oder fehlende Gerätezuordnung. Alle 26 neu gerenderten Blätter wurden in der Übersicht geprüft. Blatt 07 und 08 wurden einzeln mit dem geänderten Befehlsweg verglichen. Die geänderten Stellen zeigen, dass der aktive Befehl gesperrt bleibt und das passende eigene Limit getrennt auf null gesetzt werden kann. Die Überprüfung vor dem Versand in permits_stop und prepare schützt die EVCC-Übergabe und den aktuellen Gerätewert. Die Rücknahme ist keine Bestätigung der Wirkung. Bei abweichenden Werten darf der Regler keine fremde Vorgabe zurücknehmen. Kein externer Prüfer und kein Wirksamkeitsnachweis am Gerät.

## Vorgänger V19.0.1 · Prüfung am 30. Dezember 2026

Alle 26 Diagramme wurden gerendert und als Übersicht geprüft. Die Ablaufstruktur bleibt gleich. Blatt 07 und 24 unterscheiden den einmaligen Versand und die spätere Beobachtung. Die begrenzten weiteren Leseversuche gehören zur Beobachtung. Die drei Seiten des Datenblatts wurden in der PDF-Ausgabe geprüft. Die Bewertung ist eine Eigenprüfung. Die Feldbestätigung steht aus.

## Übernommene fachliche Prüfung der V19.0.0 vom 23. Dezember 2026


Geprüft durch den Assistenten am gesperrten Entwicklungsstand CP643 mit Textkorrektur in Blatt 08. Der Prüfvermerk gilt für die Abbildungen. Es gab keine gesonderte menschliche Prüfung. Installer, Steuerfreigabe und Hardwarewirkung bleiben separat zu prüfen.

Alle 26 DOT-Dateien wurden als SVG und PNG gerendert. Sichtkontrolle über eine Übersicht aller Blätter und vergrößerte Ansichten der vier fachlichen Änderungen. Bei den übrigen 22 Blättern stimmt der DOT-Text nach Versionsnormalisierung mit dem geprüften Vorgänger überein. Große Blätter wie 02 und 08 erfordern Zoom. Die Texte der 26 Blätter und ihre Quellverweise lassen sich offline prüfen.

- 07 zeigt den aktuellen Auftrag vor EVCC-Veto und Vorbereitung. Die Gerätebindung gilt für die laufende Sitzung. Ein vorgemerkter Wechsel sperrt den bisherigen Versand. Die Wahl wirkt beim Neustart.
- 08 trennt den Eingang einer neuen Messfolge unter Last von der Berechtigung, ein eigenes Register zurückzunehmen. Die erste Formulierung hat beides vermischt. Nach der Korrektur wurde der Eingangsknoten erneut gerendert und geprüft. Ein bestätigter Registerwert beweist keinen physischen Stopp.
- 21 trennt Tagesdaten, erneuerte Livewerte und die Takte für Anzeige und Regelung. Eine ausgewählte historische Ansicht bleibt beim Tageswechsel erhalten.
- 24 beschreibt die Beobachtung nach unsicherer Aktivierung. SmartMode und Leistung werden getrennt geprüft. Die lokale Klärung durch den Bediener erfordert STOP/HOLD. Weder ein Timeout noch eine einzelne passende Meldung genügen.
- 01–06, 09–20, 22–23 und 25–26 behalten ihre Aussagen zu Prioritäten, Betriebsarten, Bilanz, Batteriepflege, historischen Grenzen und Messqualität. In 07 und 08 greifen die zusätzlichen Sperren am Versand. Bedarf und Ausführung der Pflege bleiben getrennt.

Die drei Seiten des technischen Datenblatts wurden in der PDF-Ausgabe kontrolliert. Versionskennung, Installationssperre, Tabellen und Hinweise zur Evidenz sind lesbar. Für das Gerät wurde keine Leistungswirkung abgenommen.

Ergänzung nach CP645. Die erneute Quellprüfung umfasst den Übergang in die EVCC-Sperre, die Prüfung vor dem GET und vor dem POST und die ausdrückliche Stoppanforderung. Der aktualisierte Eingang in Blatt 08 wurde nach dem Rendern erneut gesichtet. Die Gegenprobe mit geändertem Fremdregister bleibt ohne Schreibvorgang. Die Änderung präzisiert die vorhandene Schutzbedingung in Blatt 07. Die übrigen 25 Bilddateien sind gegenüber der Prüfung unverändert.

CP647 · Nachprüfung zur Rückmeldung in Blatt 08. Die zusätzliche Beobachtung nach eigener Rücknahme während EVCC-Sperre erfordert weiter die akzeptierte Einzelrücknahme, aktuelle Geräte- und Sitzungsbindung, abgeschlossene Sequenz und über sechs Sekunden unabhängige Nullbeobachtungen an beiden Registern und AC-Kanälen. Die Schreibsperre bleibt bestehen. Die Aussage der Blätter 07 und 08 zur Trennung von Schreibrecht und Wirkung bleibt gültig. Keine Änderung der Bilddateien.

CP654 · Blatt 08. Der Versand eines Feldes, das Aufzeichnen aller Rückmeldungen eines Auftrags und die Entscheidung zur eigenen Rücknahme liegen in getrennten Methoden. Die tatsächliche Schreibstelle bleibt identisch. Die Geräteprüfung vor Versand und die physische Bestätigung nach Versand sind weiterhin getrennt. Die Darstellung und die Bilddateien bleiben gültig. Quellzuordnung ergänzt.
