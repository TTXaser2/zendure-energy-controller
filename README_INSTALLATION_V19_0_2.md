# ZEC V19.0.2 – Installation und Feldabnahme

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

## Einstieg und Prüfgrenzen

Das private Paket ZEC_V19_0_2_PI_UPDATE_20261230.zip enthält ZEC_V19_0_2_INSTALL_AND_FIELD.sh. Der Starter prüft das innere Archiv zendure_controller_v19_0_2.zip und den externen Vertrag. Er übergibt die Versionskennung v19_0_2 an den Installer. Ohne Option erfolgt die Vorprüfung. Ein Wechsel setzt --install und die gesonderte Zustimmung des Betreibers voraus.

Vor dem Wechsel müssen alle ausstehenden Aufträge geklärt sein. Bei gekoppeltem EVCC muss die Zuordnung zum Gerät unverändert sein und EVCC den Normalmodus melden. Bei abweichender Zuordnung, veränderter Bindung oder unklarem Status bleibt die Umschaltung gesperrt. Keine Schlüssel oder Kopplungsdateien ändern. Der Dienststart belegt keine tatsächliche Befehlswirkung.

Bei RELEASE_HOLD (Exit 78) gilt ausdrücklich „Keine Installationsfreigabe“. Prüfergebnisse und Installationsprotokolle verbleiben lokal. Die Feldprüfung über --field-only liest den laufenden Zustand. Der Starter verwendet dazu /opt/zec-programs/current/tools/regular_field_acceptance.py und prüft das Programm gegen den externen Vertrag. Eine fehlgeschlagene Feldprüfung ist kein Anlass, das Paket erneut zu installieren.

Die Unterlagen zum Vorgänger verbleiben im vollständigen Entwicklungsstand. Die vorliegende Anleitung gilt ausschließlich für V19.0.2.

## Rückmeldung des Speichers

ZEC fragt den eingestellten Wert nach einem HTTP-Schreibvorgang bis zu viermal ab. Eine verspätete Antwort führt zu keiner Wiederholung des Leistungsbefehls. Eine eindeutige Rückmeldung zum Register und die tatsächliche Leistung sind getrennte Beobachtungen. Ein ausstehender Befehl bleibt bei einem unklaren Ergebnis sichtbar. In Stop/Hold bleibt der Speicher bei ausgeschaltetem SmartMode im Bereitschaftsbetrieb.

Beim Wechsel von V19.0.0 oder V19.0.1 verwendet der Installer den vorhandenen Programmordner als Rückfallversion. Vor dem Anhalten prüft er die Befehlshistorie. Programm und Daten bleiben getrennt. Das Update setzt keine Sperren zurück.


## Wenn eine Antwort fehlt

ZEC fragt den Speicher nach einem vorübergehenden Lesefehler erneut ab. Der Leistungsbefehl wird dabei nur einmal gesendet. Ist sein Ausgang offen, darf ZEC ausschließlich eine passende eigene Leistungsvorgabe zurücknehmen. ZEC gleicht dazu den letzten bestätigten und den gerade gesendeten Wert mit dem Gerätebericht ab und prüft das Register unmittelbar vor der Rücknahme noch einmal. Bei EVCC muss nach einer Unterbrechung der Normalbetrieb stabil gemeldet sein. Die Erlaubnis zur Rücknahme erteilt keine Freigabe für neue Leistung.

Bei „Stopp nicht bestätigt“ in der Zendure-App prüfen, ob der Speicher noch lädt oder entlädt. Falls nötig dort stoppen und ZEC in Stop/Hold lassen. Der Sollwert 0 W belegt keinen Stillstand. Bei AUTO prüft ZEC nach einem einzelnen ungeklärten HTTP-Befehl derselben Sitzung drei frische Berichte über mindestens sechs Sekunden. Gerät, beide Leistungsgrenzen und die gemessenen Leistungen müssen zusammenpassen und der Speicher muss stillstehen. Nach EVCC-Rückgabe berechnet AUTO den Bedarf neu. Stop/Hold beendet den automatischen Wiederanlauf. Nach Neustart, Identitätswechsel oder bei mehreren offenen Vorgängen bleibt die lokale Prüfung erforderlich. Eine spät eintreffende Geräteaktion ist weiterhin möglich.
