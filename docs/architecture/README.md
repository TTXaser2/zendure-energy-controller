# Architektur – V19.0.1 (Entwicklungskandidat)

**V19.0.1 · v19.0.1-20261230 · Privates Installationspaket.** Feldprüfung offen. Installation nur aus freigegebenem Paket. Keine Feldfreigabe. Der Entwicklungsbaum enthält historische Prüfunterlagen und ist kein Updatepaket.

## Geräte und Kommunikation

Im Systemstatus führt „Geräte und Kommunikation“ direkt zu den Befehlen. In den Settings stehen Schreibkanal, EVCC, SmartMode und lokale Klärung zusammen. Die Anzeige zeigt den Stand beim Abruf. „Befehlsstatus aktualisieren“ erhält Entwürfe. Der Kanalwechsel erfordert den gespeicherten STOP/HOLD, frische neutrale Rückmeldung und geklärte Aufträge. Erst Vorschau und Bestätigung, dann Prüfung durch den Regler. Nach bestätigter Speicherung bleiben Befehle bis zum Dienstneustart gesperrt. Anschließend den aktiven Kanal und die Rückmeldung prüfen. Kein automatischer Wechsel. Bei unklarem Speicherstand STOP/HOLD beibehalten und die Kanalbindung prüfen.

MQTT ist voreingestellt. Beim SolarFlow 2400 AC+ kann HTTP die Steuerung und Telemetrie übernehmen. Die automatische Aktivierung des SmartMode und die Kopplung mit EVCC benötigen HTTP. Eine Bindung verhindert den Wechsel auf MQTT. Bei externer Übernahme ruht auch die Notladung. ZEC warnt und entscheidet nach stabiler Rückgabe und neutraler Rückmeldung neu. Die Reserve einer laufenden Pflegeepisode bleibt erhalten. Saison, Reserve, Netzpflege, Notladung und Leistungsgrenze sind unter Leistungsgrenzen und SOC-Schutz auch bei inaktiver Battery Care erreichbar.

## Stopp und Rückmeldung

„Stopp nicht bestätigt“ verlangt Kontrolle des tatsächlichen Leistungsflusses am Gerät. Lokales Ziel, Versand, Register und Leistung sind getrennte Befunde. Bei fallender HTTP-ID werden mindestens drei getrennte, geordnete Geräteberichte über mindestens sechs Sekunden benötigt. Ausschließlich ein eindeutig eigener aktiver Grenzwert kommt für eine gezielte Rücknahme in Betracht. Physische Neutralität wird gesondert geprüft. Eine verspätete SmartMode-Rückmeldung kann den Zustand klären. Ein ungeklärter Auftrag bleibt bis zur gesonderten lokalen Prüfung in STOP/HOLD gesperrt. Keine Marker manuell entfernen.

## Historie und Installation

Die Tageskurve liest die erste und letzte Minute über getrennte Indexsuchen in einem Statement. Gleichzeitige Abrufe teilen den Aufbau der Historie. Care-Daten und Livepunkt werden pro Anfrage ergänzt. Eine historische Datumsauswahl bleibt erhalten. Die Ansicht für heute folgt dem Tageswechsel.

Die Aktualisierung von V18.5.0 (Build 20261222) setzt eine unveränderte Programminstallation, die Standarddienste, einen laufenden Controller mit gespeichertem STOP/HOLD, die lokale Geräteschnittstelle und bestätigte Neutralität voraus. Vor der Umschaltung werden die Programmdateien getrennt gesichert. Konfiguration, Ereignisse und Graph verbleiben unter /opt/zendure-controller. Der Programmzeiger /opt/zec-programs/current bestimmt nach dem Wechsel den aktiven Code. Der Versionsstand im Datenverzeichnis bleibt der des Vorgängers.

Der Installer prüft Eigentümer, zwei fortschreitende Zyklen, vorher aktive Dienste und Gerätewerte. Auch nach einer Unterbrechung benötigt er aktuelle Nachweise. TECHNICAL_STOP_HOLD erteilt keine Steuerfreigabe. Bei Abbruch zuerst Messwerte, Dienstzustand und Installationsprotokoll prüfen. Eine Wiederaufnahme erfordert dasselbe geprüfte Paket. Die Option --restore-previous-program ist auf eine offene Umschaltung begrenzt. Sie lässt die Dienste gestoppt. Bei ungeklärtem Stopp keine Marker löschen und keinen Regler eigenmächtig starten.

Die Befehlsentscheidung, der Versand einzelner Register und die Aufzeichnung der Versuche sind getrennt. command_recovery.py bewertet die Herkunft und Rückmeldung bei einem offenen Stopp.

## Übernommene Referenzunterlagen zu V18.5.0

Die nachfolgenden historischen Abläufe sind für diesen Prüfstand gesperrt.


**V18.5.0 · Feldabnahme offen.** Installation ausschließlich aus dem geprüften Pi-Paket. Die Versionsangabe allein berechtigt nicht zur Installation. STOP/HOLD bis zum Abschluss der Kopplung beibehalten.

Bei einer zurückgesprungenen Nachrichten-ID akzeptiert ZEC eine neue Empfangsfolge nach mindestens drei getrennten, gleichartigen Nullberichten über mindestens sechs Sekunden. Bei faultLevel 2 mit is_error 0, Netzbetrieb, vollständigen Nulllimits und Nullleistung ist der Empfang möglich. Die Gerätefreigabe bleibt gesperrt. Bei ausgeschaltetem SmartMode ist im gesicherten STOP/HOLD die erstmalige Einrichtung der EVCC-Sperre möglich. Kein Entsperren, keine SmartMode-Aktivierung und kein aktiver Sollwert aus diesem Befund. EVCC-Abfragen sind lesend. Bei parallelen Schreibern besteht zwischen zwei Abfragen ein Zeitfenster. Eine bereits übertragene Anweisung lässt sich nicht zurückholen.

## Übergabe zwischen EVCC und ZEC

Der optionale Interlock ist ab Werk aus. Die normale Messung des Primärspeichers und der EVCC-Vorrang sind unabhängig. Beim Koppeln prüft ZEC im manuellen STOP/HOLD die lokale EVCC-Instanz auf Port 7070, das Template zendure-solarflow-battery, Seriennummer, IP und das zugehörige steuerbare Gerät. Die Kopplung erfordert EVCC 0.321.0 und den HTTP-Schreibkanal. Andere EVCC-Versionen sperren bei aktivierter Bindung. Der Nachweis der realen Leistungswirkung steht aus. Die Konfigurations-API kann eine lokale Zugangsberechtigung verlangen. Der private Schlüssel gehört ausschließlich in ~/.zec-evcc-key mit Modus 0600 beim Dienstbenutzer. Keine Zugangsdaten in Diagnoseausgaben kopieren.

Bei aktivierter Bindung sperren Hold, Lade- oder Entladevorgaben, fehlende oder unklare Signale und eine ungeklärte Übergabe die ZEC-Leistung einschließlich manueller Sollwerte und Care. ZEC sendet keine Kommandos an EVCC. Eine erforderliche Neutralisierung eines eigenen Auftrags wird separat geprüft. Der Status meldet den Grund unter EVCC. Ein angezeigter Betriebsmodus beschreibt den Regelwunsch. Für den Funktionsnachweis zählen das wirksame Ziel, die Rücklesung und die unabhängige Leistung.

Eine unveränderte Netzmessung kann die Übergabe verzögern. Bei 0.321.0 wartet ZEC auf einen Messfortschritt. Ein lückenlos beobachteter Entladehalt bleibt dabei belegt. Bei Verbindungsabbruch oder geänderter Bindung verfällt dieser Nachweis. Die Wartezeit für frühere Versuche bleibt erhalten. EVCC hat auch bei Notladebedarf Vorrang. Die Statusseite zeigt den Konflikt mit der nächsten Aktualisierung. Nach Rückgabe prüft ZEC Bedarf und Reserve mit aktuellen Daten. STOP/HOLD bleibt erhalten. Die Geräteschutzfunktionen gelten unabhängig davon. Für die Übernahme braucht ZEC mindestens drei Normalmeldungen über mindestens sechs Sekunden sowie eine nachfolgende frische neutrale Rücklesung am selben Gerät. Nach mehr als fünf Sekunden ohne gültiges EVCC-Signal verfällt die Freigabe. Bei SmartMode 0 sind ein geeigneter Bedarf, sichere Neutralität, bestätigte Statusdaten und die gesondert abgesicherte Aktivierung mit Rücklesung nötig. Die Anforderung steigt ab 400 W in Stufen von höchstens 400 W pro fünf Sekunden. STOP/HOLD aktiviert SmartMode nicht. Ungeklärte Schreibvorgänge bleiben gesperrt.

Die Abfrage erkennt externe Änderungen zeitversetzt. Sie garantiert keine gegenseitige Verriegelung zweier unabhängiger Schreiber auf dem Gerät. Bei Notladebedarf hat EVCC Vorrang. Die Übergabe und die tatsächliche Wirkung sind auf der konkreten Anlage zu prüfen.

- [V18.5.0 As-built](ZEC_V18_5_0_As_Built.md)
- [UML-Atlas](uml/INDEX.md)
- [Historiennachweis](../history/README.md)

V18.4.4 und alle früheren versionierten Architekturdokumente bleiben im vollständigen Sourcebestand. Keine Installationsfreigabe.
