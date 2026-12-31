# Architektur und Betriebsgrenzen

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

## Übernommene Referenzunterlagen zu V18.5.0

Die nachfolgenden historischen Abläufe sind für diesen Prüfstand gesperrt.


**V18.5.0 · Feldabnahme offen.** Installation ausschließlich aus dem geprüften Pi-Paket. Die Versionsangabe allein berechtigt nicht zur Installation. STOP/HOLD bis zum Abschluss der Kopplung beibehalten.

Bei einer zurückgesprungenen Nachrichten-ID akzeptiert ZEC eine neue Empfangsfolge nach mindestens drei getrennten, gleichartigen Nullberichten über mindestens sechs Sekunden. Bei faultLevel 2 mit is_error 0, Netzbetrieb, vollständigen Nulllimits und Nullleistung ist der Empfang möglich. Die Gerätefreigabe bleibt gesperrt. Bei ausgeschaltetem SmartMode ist im gesicherten STOP/HOLD die erstmalige Einrichtung der EVCC-Sperre möglich. Kein Entsperren, keine SmartMode-Aktivierung und kein aktiver Sollwert aus diesem Befund. EVCC-Abfragen sind lesend. Bei parallelen Schreibern besteht zwischen zwei Abfragen ein Zeitfenster. Eine bereits übertragene Anweisung lässt sich nicht zurückholen.

## Übergabe zwischen EVCC und ZEC

Der optionale Interlock ist ab Werk aus. Die normale Messung des Primärspeichers und der EVCC-Vorrang sind unabhängig. Beim Koppeln prüft ZEC im manuellen STOP/HOLD die lokale EVCC-Instanz auf Port 7070, das Template zendure-solarflow-battery, Seriennummer, IP und das zugehörige steuerbare Gerät. Die Kopplung erfordert EVCC 0.321.0 und den HTTP-Schreibkanal. Andere EVCC-Versionen sperren bei aktivierter Bindung. Der Nachweis der realen Leistungswirkung steht aus. Die Konfigurations-API kann eine lokale Zugangsberechtigung verlangen. Der private Schlüssel gehört ausschließlich in ~/.zec-evcc-key mit Modus 0600 beim Dienstbenutzer. Keine Zugangsdaten in Diagnoseausgaben kopieren.

Bei aktivierter Bindung sperren Hold, Lade- oder Entladevorgaben, fehlende oder unklare Signale und eine ungeklärte Übergabe die ZEC-Leistung einschließlich manueller Sollwerte und Care. ZEC sendet keine Kommandos an EVCC. Eine erforderliche Neutralisierung eines eigenen Auftrags wird separat geprüft. Der Status meldet den Grund unter EVCC. Ein angezeigter Betriebsmodus beschreibt den Regelwunsch. Für den Funktionsnachweis zählen das wirksame Ziel, die Rücklesung und die unabhängige Leistung.

Eine unveränderte Netzmessung kann die Übergabe verzögern. Bei 0.321.0 wartet ZEC auf einen Messfortschritt. Ein lückenlos beobachteter Entladehalt bleibt dabei belegt. Bei Verbindungsabbruch oder geänderter Bindung verfällt dieser Nachweis. Die Wartezeit für frühere Versuche bleibt erhalten. EVCC hat auch bei Notladebedarf Vorrang. Die Statusseite zeigt den Konflikt mit der nächsten Aktualisierung. Nach Rückgabe prüft ZEC Bedarf und Reserve mit aktuellen Daten. STOP/HOLD bleibt erhalten. Die Geräteschutzfunktionen gelten unabhängig davon. Für die Übernahme braucht ZEC mindestens drei Normalmeldungen über mindestens sechs Sekunden sowie eine nachfolgende frische neutrale Rücklesung am selben Gerät. Nach mehr als fünf Sekunden ohne gültiges EVCC-Signal verfällt die Freigabe. Bei SmartMode 0 sind ein geeigneter Bedarf, sichere Neutralität, bestätigte Statusdaten und die gesondert abgesicherte Aktivierung mit Rücklesung nötig. Die Anforderung steigt ab 400 W in Stufen von höchstens 400 W pro fünf Sekunden. STOP/HOLD aktiviert SmartMode nicht. Ungeklärte Schreibvorgänge bleiben gesperrt.

Die Abfrage erkennt externe Änderungen zeitversetzt. Sie garantiert keine gegenseitige Verriegelung zweier unabhängiger Schreiber auf dem Gerät. Bei Notladebedarf hat EVCC Vorrang. Die Übergabe und die tatsächliche Wirkung sind auf der konkreten Anlage zu prüfen.

ZEC V18.5.0 · `v18.5.0-20261222`

Der Installer unterstützt V18.4.4, V18.4.5, V18.4.6, V18.4.7, V18.4.8 und V18.4.9. Bei Netzbezug zieht AUTO die relevante Ladeleistung des Primärspeichers vor der Berechnung des Stellschritts ab. Der Regler begrenzt die Entladung auf den Restbedarf einschließlich frisch gemessener eigener Entladung.

## Schreibkanal wählen

MQTT ist voreingestellt. Für SolarFlow 2400 AC+ kann der Betreiber lokal und exklusiv auf HTTP umschalten. Die reine HTTP-Steuerung benötigt keine MQTT-Gerätetelemetrie. Es gibt keinen automatischen Kanalwechsel und keine parallele Wiederholung. Die unverschlüsselte Geräteschnittstelle nur im vertrauenswürdigen privaten LAN einsetzen. Geräte-IP und Seriennummer müssen passen. Lokale API und Nutzung für Telemetrie aktivieren. Für den Kanalwechsel muss der Speicher SmartMode 1, fehlerfreie aktuelle Daten und neutrale Leistung melden.

Bei ungeklärtem Altbefehl, anderem aktiven Regler oder unsicherer Befehlslage keinen Kanalwechsel durchführen. Eine lokal entfernte Sperre ist kein Gerätenachweis. Erst bei exklusiver Steuerung und geklärten Voraufträgen als pi ausführen.

```bash
cd /opt/zendure-controller &&
sudo systemctl stop zendure-controller.service &&
python3 -B -m tools.select_command_channel http &&
sudo systemctl start zendure-controller.service
```

Das Werkzeug fordert WECHSEL an und prüft drei frische neutrale Messungen. Bei Fehler bleibt der Dienst gestoppt. Rückwechsel im gleichen Ablauf mit mqtt. Die Auswahl liegt privat in ~/.zec-command-channel.json. Keine Änderung des Autostarts. HTTP sendet pro freigegebenem Feld einen POST an /properties/write. Readback über /properties/report und beobachtete AC-Leistung bleiben getrennte Prüfungen. Bei unklarer Übertragung bleibt der Auftrag gesperrt. Sperren ausschließlich in Settings nach Klärung abschließen. /status zeigt command_transport, http_command_status, http_command_count, command_effect_confirmed und zendure_system_signed_power. /ready prüft Laufzeitvoraussetzungen. Die Feldabnahme ist offen.

Protokollgrundlage ist die [Zendure zenSDK Dokumentation](https://github.com/Zendure/zenSDK).

[Regelung und Datenflüsse](uml/INDEX.md)

## Wiederhergestellte Installation mit offenem Geräteauftrag

Nur bei bereits zurückgespieltem, unverändertem Vorgänger und bekannter Transaktion. Als Nutzer pi aus dem entpackten Release starten. Die ursprüngliche ZIP muss unter /home/pi/Downloads liegen.

```bash
tx="$(python3 -c 'import json,pathlib;print(json.loads((pathlib.Path.home()/".zec-deployment-state.json").read_text())["transaction_id"])')"
printf '%s
' "$tx"
bash tools/install_zendure_controller.sh v18_5_0 --review-restored "$tx" --protected-update --preflight-only
```

Die Nummer mit dem eigenen fehlgeschlagenen Vorgang vergleichen. Erst nach bestandener Vorprüfung und bewusster Übernahme des Restzustands denselben Aufruf ohne `--preflight-only` ausführen. Für einen bereits abgeschlossenen Deployment-Vorgang die Option `--review-restored` samt Nummer weglassen. Bei unbekannter Ursache oder abweichender Identität abbrechen. Die Prüfung kontrolliert Ziel, Rollback-Verzeichnis, Versionsdateien, Manifest und Backup. Original und Entscheidung liegen privat unter Downloads/ZEC_review_*. Warnungen und Altbäume bleiben erhalten. Keine Aussage zur Vollständigkeit historischer Messdaten.

`--protected-update` ist für eine gebundene offene Command-Historie vorgesehen. Der Installer startet den Controller und prüft Instanz, laufende Zyklen, MQTT-Verbindung, Konfiguration und fortbestehende Sperre. Nur bei diesem Sonderfall ist ein technischer Abschluss mit PASS_WITH_WARNINGS und PROTECTED_UNRESOLVED_WRITE bei ready=false vorgesehen. Die normale Abnahme und --allow-degraded-telemetry gelten getrennt. Kein Löschen von Markern und kein paralleles Steuern über App oder HA. Bei Fehlschlag aktuelle Meldung und Installerlog sichern.

## Gesonderte Klärung

Nach dem Update `cd /opt/zendure-controller` und `python3 -B -m tools.recover_command` zur Prüfung verwenden. Für den administrativen Abschluss ist ein sauber gestoppter Controller erforderlich. Die Betreiberentscheidung ist ausschließlich bei eindeutig belegtem Abschluss oder Abbruch des konkreten Auftrags zulässig. Keine Freigabe durch Wartezeit, Neustart, LED-Test, App-Leistung oder 0 W. Der Betreiber prüft Beleginhalt, Herkunft und Ausschluss späterer Ausführung persönlich. Das Werkzeug archiviert den Beleg und prüft technische Bindungen, authentifiziert die Aussage aber nicht.

Nur bei diesem Nachweis zuerst `sudo systemctl stop zendure-controller.service`, dann Prüfung wiederholen. Aufrufschema als pi im Installationsordner mit `python3 -B -m tools.recover_command --incident FINGERPRINT --evidence BELEGDATEI --decision DEVICE_ABORTED` oder bei bestätigter Ausführung DEVICE_COMPLETED. Die Rückfrage verlangt die Journalnummer. Drei frische neutrale Abfragen und ein einzelner passender Journalfall sind erforderlich. Bei Fehler oder Unterbrechung gesperrt lassen und Archiv und Journal prüfen. Nach erfolgreicher Klärung nur bei gesicherter alleiniger Steuerung mit `sudo systemctl start zendure-controller.service` starten. /ready, Sollwert, unabhängigen Readback und reale Leistung zeitlich vergleichen.

## Regelung und Messwege

S3/Harvest bleiben im bestehenden freigegebenen Scope; aktuelle Dispatch-/Recovery-Gates gemäß Atlas 03–08. MIN_SOC bleibt Entladesperre; eine erneute Ladeentscheidung erfordert frische zulässige Bedingungen. Der bestehende 1000-ms-Statuspoll ist keine Reglerbeschleunigung. SMA-Speedwire/OBIS und Shelly-kompatibler HTTP-Gridpfad behalten getrennte gültige/frische Eingangsbeobachtungen; numerische Fehler nicht als Nullwert interpretieren. Optionale Primärspeicherprofile und historische Primärgrenzen (25) bleiben beobachtungsgebunden. WP4/C1-R/C2 und nicht freigegebene Hersteller-Arbitration bleiben außerhalb des Scopes. Die finale Regression dieser Bestandsverträge ist ausstehend.


## Befehlsweg, SmartMode und Wiederanlauf

Für den SolarFlow 2400 AC+ kann HTTP lokal als alleiniger Schreibkanal dienen. Der Broker bleibt für tatsächlich genutzte MQTT-Quellen und ausdrücklich konfigurierte Sicherheitsbedingungen erforderlich. ZEC wechselt bei einem Fehler keinen Kanal. Eine zurückgesetzte ID braucht drei neue, zeitlich fortschreitende, zusammenhängende neutrale Berichte über mindestens sechs Sekunden. Das gilt als neue Beobachtungsbasis und beweist keinen Reboot.

Bei einem zulässigen Leistungsbedarf und sicherer Neutralität darf ZEC über HTTP nach drei bestätigten Berichten mit SmartMode 0 einmal ausschließlich smartMode=1 schreiben. Der Versuch wird vorher dauerhaft vermerkt. Eine stabile 1 und ein neuer Regelzyklus sind Voraussetzung für Leistung. Bleibt der Ausgang unklar, am Gerät prüfen. Kein automatischer zweiter Versuch durch Zeitablauf oder Neustart. Über MQTT ist eine vor Ort bestätigte 1 erforderlich.

Ein Versuchszähler dient der Diagnose. Ein erneuter automatischer Recovery-Versuch erfordert veränderte Gerätebedingungen und Wartezeit. Unter Settings → Kommandowirkung & Resync stehen Soll, letzter Sendeversuch, Register und physische Wirkung getrennt. Für eine verbleibende manuelle Klärung STOP/HOLD speichern, die tatsächliche Neutralität und exklusive Steuerung vor Ort prüfen und „Zurücksetzen prüfen“ wählen. Erst nach Bestätigung und drei neuen neutralen Messungen über mindestens sechs Sekunden archiviert der Controller lokale Sperren. Bei Fehler bleibt er gesperrt. Der Reset selbst sendet nichts und hält STOP/HOLD aufrecht. Niemals einen Reset als Nachweis der physischen Wirkung werten.

## Unterbrochene Installation V18.4.7

Nur beim verifizierten ursprünglichen TREE_MUTATED-Update, mit laufendem Eigentümer in STOP_HOLD auf 8080. Vor dem normalen Update am separat geprüften Paket zuerst die Option `--preflight-only --inspect-interrupted TX` verwenden. TX ist die vollständige bestehende Transaktions-ID. Für den getrennten Abschluss ist `--resume-interrupted TX active` für aktives Replay oder `--resume-interrupted TX inactive` für inaktives Replay vorgesehen. Der Betreiber legt dies bei fehlender Vorgeschichte ausdrücklich fest. Bei abweichendem laufendem Dienst kein automatischer Stopp. Der Autostart bleibt unverändert. Die historische Einstellung ist bei fehlender Evidenz unbekannt.

Ein etwaiger Start betrifft nur Replay. Root-Dateien und Sicherungen, Version, Status, aktuelle Neutralität, Fortschritt, Graph und bei aktivem Replay dessen Health auf Port 8090 müssen stimmen. Die eng begrenzte HTTP-Neutralausnahme erfordert zusätzlich die ausdrückliche Option `--allow-degraded-telemetry`. Fehlende oder widersprüchliche Nachweise lassen die ursprüngliche Transaktion offen. Erst nach Bericht und COMMITTED kommt ein gesondertes Update infrage. Keine Installationsfreigabe bei RELEASE_HOLD. Feldwirkung offen.

## Wiederaufnahme und Update bei ausgeschaltetem SmartMode

Im manuellen STOP/HOLD sendet ZEC bei SmartMode 0 keine Aktivierung und keine dynamischen Limits. Eine Installation kann bei exklusiver HTTP-Steuerung mit der Option `--allow-degraded-telemetry` trotzdem technisch abschließen. Dazu müssen Gerät und laufende Instanz eindeutig sein, beide Soll- und Istlimits sowie die AC-Leistung bei 0 W liegen und die übrigen Prüfungen bestehen. Die einzige Registerabweichung darf SmartMode sein. Offene Schreibvorgänge und zusätzliche Schutzsperren verhindern die Ausnahme.

Für eine unterbrochene V18.4.7 sind drei fortschreitende neutrale Geräteberichte und Regelzyklen nötig. Die Wiederaufnahme prüft die alte Transaktion separat. Bei unbekannter Vorgeschichte legt der Betreiber das Replay-Ziel ausdrücklich fest. `inactive` lässt einen inaktiven Dienst aus. Kein Autostartwechsel. Ein anschließendes Update benötigt die Option erneut. Es prüft mindestens 15 konsistente Beobachtungen über mindestens 30 Sekunden und mindestens drei unterschiedliche Berichte. Ein sonst gültiger Bericht im kurzen Abfrageintervall über fünf bis einschließlich acht Sekunden zählt nie als Bestätigung. Es muss eine neue frische Meldung folgen.

Der Bericht vermerkt `NEUTRAL_STANDBY` und `PASS_WITH_WARNINGS`. Die Runtime meldet weiterhin `ready=false`. Gerätewirkung bleibt `NOT_EVALUABLE`. Bei einem Abbruch das Journal und den Bericht prüfen. Keinen weiteren Installer starten, solange die alte Transaktion offen ist. Ein lokaler Reset ersetzt keine Prüfung des Speichers.

## Rückmeldung des Speichers

ZEC fragt den eingestellten Wert nach einem HTTP-Schreibvorgang bis zu viermal ab. Eine verspätete Antwort führt zu keiner Wiederholung des Leistungsbefehls. Eine eindeutige Rückmeldung zum Register und die tatsächliche Leistung sind getrennte Beobachtungen. Ein ausstehender Befehl bleibt bei einem unklaren Ergebnis sichtbar. In Stop/Hold bleibt der Speicher bei ausgeschaltetem SmartMode im Bereitschaftsbetrieb.

Beim Wechsel von V19.0.0 oder V19.0.1 verwendet der Installer den vorhandenen Programmordner als Rückfallversion. Vor dem Anhalten prüft er die Befehlshistorie. Programm und Daten bleiben getrennt. Das Update setzt keine Sperren zurück.


## Wenn eine Antwort fehlt

ZEC fragt den Speicher nach einem vorübergehenden Lesefehler erneut ab. Der Leistungsbefehl wird dabei nur einmal gesendet. Ist sein Ausgang offen, darf ZEC ausschließlich eine passende eigene Leistungsvorgabe zurücknehmen. ZEC gleicht dazu den letzten bestätigten und den gerade gesendeten Wert mit dem Gerätebericht ab und prüft das Register unmittelbar vor der Rücknahme noch einmal. Bei EVCC muss nach einer Unterbrechung der Normalbetrieb stabil gemeldet sein. Die Erlaubnis zur Rücknahme erteilt keine Freigabe für neue Leistung.

Bei „Stopp nicht bestätigt“ in der Zendure-App prüfen, ob der Speicher noch lädt oder entlädt. Falls nötig dort stoppen und ZEC in Stop/Hold lassen. Der Sollwert 0 W belegt keinen Stillstand. Bei AUTO prüft ZEC nach einem einzelnen ungeklärten HTTP-Befehl derselben Sitzung drei frische Berichte über mindestens sechs Sekunden. Gerät, beide Leistungsgrenzen und die gemessenen Leistungen müssen zusammenpassen und der Speicher muss stillstehen. Nach EVCC-Rückgabe berechnet AUTO den Bedarf neu. Stop/Hold beendet den automatischen Wiederanlauf. Nach Neustart, Identitätswechsel oder bei mehreren offenen Vorgängen bleibt die lokale Prüfung erforderlich. Eine spät eintreffende Geräteaktion ist weiterhin möglich.
