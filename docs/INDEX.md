# ZEC – Dokumentationsindex V19.0.2

**V19.0.2 · v19.0.2-20261230 · Privates Installationspaket.** Feldprüfung offen. Installation nur aus freigegebenem Paket. Keine Feldfreigabe. Der Entwicklungsbaum enthält historische Prüfunterlagen und ist kein Updatepaket.

## Geräte und Kommunikation

Im Systemstatus führt „Geräte und Kommunikation“ direkt zu den Befehlen. In den Settings stehen Schreibkanal, EVCC, SmartMode und lokale Klärung zusammen. Die Anzeige zeigt den Stand beim Abruf. „Befehlsstatus aktualisieren“ erhält Entwürfe. Der Kanalwechsel erfordert den gespeicherten STOP/HOLD, frische neutrale Rückmeldung und geklärte Aufträge. Erst Vorschau und Bestätigung, dann Prüfung durch den Regler. Nach bestätigter Speicherung bleiben Befehle bis zum Dienstneustart gesperrt. Anschließend den aktiven Kanal und die Rückmeldung prüfen. Kein automatischer Wechsel. Bei unklarem Speicherstand STOP/HOLD beibehalten und die Kanalbindung prüfen.

MQTT ist voreingestellt. Beim SolarFlow 2400 AC+ kann HTTP die Steuerung und Telemetrie übernehmen. Die automatische Aktivierung des SmartMode und die Kopplung mit EVCC benötigen HTTP. Eine Bindung verhindert den Wechsel auf MQTT. Bei externer Übernahme ruht auch die Notladung. ZEC warnt und entscheidet nach stabiler Rückgabe und neutraler Rückmeldung neu. Die Reserve einer laufenden Pflegeepisode bleibt erhalten. Saison, Reserve, Netzpflege, Notladung und Leistungsgrenze sind unter Leistungsgrenzen und SOC-Schutz auch bei inaktiver Battery Care erreichbar.

## Stopp und Rückmeldung

„Stopp nicht bestätigt“ verlangt Kontrolle des tatsächlichen Leistungsflusses am Gerät. Lokales Ziel, Versand, Register und Leistung sind getrennte Befunde. Bei fallender HTTP-ID werden mindestens drei getrennte, geordnete Geräteberichte über mindestens sechs Sekunden benötigt. Ausschließlich ein eindeutig eigener aktiver Grenzwert kommt für eine gezielte Rücknahme in Betracht. Physische Neutralität wird gesondert geprüft. Eine verspätete SmartMode-Rückmeldung kann den Zustand klären. Stop/Hold schließt einen automatischen Wiederanlauf aus. Keine Marker manuell entfernen.

## Historie und Installation

Die Tageskurve liest die erste und letzte Minute über getrennte Indexsuchen in einem Statement. Gleichzeitige Abrufe teilen den Aufbau der Historie. Care-Daten und Livepunkt werden pro Anfrage ergänzt. Eine historische Datumsauswahl bleibt erhalten. Die Ansicht für heute folgt dem Tageswechsel.

Die Aktualisierung von V19.0.1 (Build 20261230), V19.0.0 (Build 20261229) oder V18.5.0 (Build 20261222) setzt eine unveränderte Programminstallation, die Standarddienste, einen laufenden Controller mit gespeichertem STOP/HOLD, die lokale Geräteschnittstelle und bestätigte Neutralität voraus. Bei V19.0.0 und V19.0.1 bleibt der bisherige Programmordner als Rückfallversion erhalten. Bei V18.5.0 kopiert ZEC dafür nur die Programmdateien. Konfiguration, Ereignisse und Graph verbleiben unter /opt/zendure-controller. Der Programmzeiger /opt/zec-programs/current bestimmt nach dem Wechsel den aktiven Code. Der Versionsstand im Datenverzeichnis bleibt der des Vorgängers.

Der Installer prüft Eigentümer, zwei fortschreitende Zyklen, vorher aktive Dienste und Gerätewerte. Auch nach einer Unterbrechung benötigt er aktuelle Nachweise. TECHNICAL_STOP_HOLD erteilt keine Steuerfreigabe. Bei Abbruch zuerst Messwerte, Dienstzustand und Installationsprotokoll prüfen. Eine Wiederaufnahme erfordert dasselbe geprüfte Paket. Die Option --restore-previous-program ist auf eine offene Umschaltung begrenzt. Sie lässt die Dienste gestoppt. Bei ungeklärtem Stopp keine Marker löschen und keinen Regler eigenmächtig starten.

Die Befehlsentscheidung, der Versand einzelner Register und die Aufzeichnung der Versuche sind getrennt. command_recovery.py bewertet die Herkunft und Rückmeldung bei einem offenen Stopp.

## Dokumente zu V19.0.2

- Installationsvertrag: `README_INSTALLATION_V19_0_2.md`
- [As-built](architecture/ZEC_V19_0_2_As_Built.md)
- [Releaseumfang](releases/v19.0.2/RELEASE_INFO_V19_0_2.md)
- [Technische Notizen](releases/v19.0.2/TECHNICAL_NOTES_V19_0_2.md)
- [Validierungsstatus](releases/v19.0.2/BUILD_VALIDATION_V19_0_2.md)
- [Architektur](architecture/README.md)
- [UML-Atlas](architecture/uml/INDEX.md)
- [Datenblatt PDF](ZEC_Technisches_Datenblatt.pdf) · [DOCX](ZEC_Technisches_Datenblatt.docx)
- [Master-Ledger-Snapshot](ZEC_Master_Backlog.md), aktive 05 bleibt Autorität.
- [Historiennachweis](history/README.md)
- [Historisches Handbuch](Zendure_Energy_Controller_Handbuch.pdf): aktuelle Settings-Hilfe hat Vorrang.

Der Installationsstatus ist am jeweiligen Ziel zu prüfen. Historische Originale bleiben im vollständigen Sourcebestand erhalten. Exakte externe technische Freigabe erforderlich.


## Wenn eine Antwort fehlt

ZEC fragt den Speicher nach einem vorübergehenden Lesefehler erneut ab. Der Leistungsbefehl wird dabei nur einmal gesendet. Ist sein Ausgang offen, darf ZEC ausschließlich eine passende eigene Leistungsvorgabe zurücknehmen. ZEC gleicht dazu den letzten bestätigten und den gerade gesendeten Wert mit dem Gerätebericht ab und prüft das Register unmittelbar vor der Rücknahme noch einmal. Bei EVCC muss nach einer Unterbrechung der Normalbetrieb stabil gemeldet sein. Die Erlaubnis zur Rücknahme erteilt keine Freigabe für neue Leistung.

Bei „Stopp nicht bestätigt“ in der Zendure-App prüfen, ob der Speicher noch lädt oder entlädt. Falls nötig dort stoppen und ZEC in Stop/Hold lassen. Der Sollwert 0 W belegt keinen Stillstand. Bei AUTO prüft ZEC nach einem einzelnen ungeklärten HTTP-Befehl derselben Sitzung drei frische Berichte über mindestens sechs Sekunden. Gerät, beide Leistungsgrenzen und die gemessenen Leistungen müssen zusammenpassen und der Speicher muss stillstehen. Nach EVCC-Rückgabe berechnet AUTO den Bedarf neu. Stop/Hold beendet den automatischen Wiederanlauf. Nach Neustart, Identitätswechsel oder bei mehreren offenen Vorgängen bleibt die lokale Prüfung erforderlich. Eine spät eintreffende Geräteaktion ist weiterhin möglich.
