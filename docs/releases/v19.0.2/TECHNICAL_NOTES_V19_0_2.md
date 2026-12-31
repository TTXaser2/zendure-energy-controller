# ZEC V19.0.2 · Technische Hinweise

**v19.0.2-20261230 · Privates Installationspaket · Feldprüfung offen**

## Steuerung und Rückmeldung

Auf einen Schreibzugriff folgen bei verzögerter Rückmeldung höchstens vier Leseversuche. Die Entscheidung über den Auftrag liegt im Controller. _send_command_field prüft die Gerätegrenze direkt vor dem Versand. _record_command_attempt erfasst das Ergebnis. command_recovery.py trennt die Prüfung eines eigenen Auftrags von der Beobachtung fremder Vorgaben. Bei zweifelhafter Herkunft bleibt die Leistung gesperrt. Ein erfolgreicher Transport belegt keine physische Wirkung. Eine rückläufige HTTP-ID verlangt mindestens drei fortschreitende Berichte über mindestens sechs Sekunden.

## Wenn der Speicher einen Befehl ausführt und die Antwort ausbleibt

ZEC liest den Speicher erneut aus. Zeigt er weiter die eigene Vorgabe, kann ZEC die betroffene Richtung auf 0 W setzen. Bei „Stopp nicht bestätigt“ die tatsächliche Leistung in der Zendure-App prüfen. Läuft der Speicher weiter, ihn dort stoppen und den Stillstand prüfen. Stop/Hold in ZEC beibehalten.

In AUTO kann ZEC einen einzelnen ungeklärten eigenen HTTP-Leistungsbefehl derselben Sitzung selbst klären. Dafür müssen drei frische Berichte über mindestens sechs Sekunden beide Grenzen und den tatsächlichen Leistungsfluss bei null bestätigen. Erst bei freier Steuerung und Freigabe durch EVCC berechnet ZEC den Bedarf neu. Ein manueller Stopp beendet den Wiederanlauf. Das gilt auch bei zwischenzeitlichem Wechsel in eine andere Betriebsart. Ein verspäteter Gerätebefehl bleibt technisch möglich. Offene Vorgänge aus älteren Sitzungen übernimmt die Automatik nicht.

## Programm und Daten

tools/slot_install.py verbindet den Installer mit tools/program_slots.py. Bei V19.0.0 oder V19.0.1 bleibt der bisherige Programmordner als Rückfallversion erhalten. Eine unabhängige Manifestprüfung bindet den Vorbestand. Das Dienstprotokoll hält die Ausgangsbelegung fest. Der Installer kontrolliert den Eigentümer, die eingestellten Dienstpfade und die physische Neutralität. Der Datenspeicher und das Arbeitsverzeichnis bleiben bestehen. Die Betriebsart STOP/HOLD wird beim Wechsel vorausgesetzt. Bei fehlender Bestätigung läuft kein automatischer Wechsel auf einen älteren steuernden Prozess.

## Abnahme

Bei der Feldprüfung muss der gesicherte Vorgänger vollständig zum bekannten Manifest passen. Die Prüfsumme des externen Vertrags kommt aus dem privaten Updatepaket. Ein Bericht mit TECHNICAL_STOP_HOLD lässt die Betriebsfreigabe offen. Hinweise zur Bedienung enthält README_INSTALLATION_V19_0_2.md.
