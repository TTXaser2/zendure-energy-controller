# Zendure Energy Controller – V18.4.3

**Releasekandidat:** `18.4.3 / V18.4.3 / v18.4.3-20261211` · Installation nur aus separat technisch freigegebenem Paket. Letzter tatsächlich veröffentlichter und installierter Stand: V18.3.0 (`v18.3.0-20261201`). Keine Installation aus einem Sourcecheckpoint.

ZEC steuert Zendure-Speicher unter Berücksichtigung von Netzleistung, Speicherzuständen und Schutzgrenzen. Der freigegebene Kandidatenumfang umfasst die Hybrid-Verbesserung von Schutzbedarf, Festmodi, Command-Readback und Recovery, die mobile Warnungsdarstellung, 7D-Exportkorrektur, Speicherreserve und Auslieferungsidentität. MQTT ist der einzige Schreibpfad; HTTP liefert qualifizierte Leseevidenz. Ein tatsächlicher MQTT-Schreibausfall wird als fehlende Steuerungs-/Schutzfähigkeit eskaliert, nicht als physisch erfülltes Ziel. Keine produktiven HTTP-Writes, keine EVCC-Interlock-, SetConfig- oder Hersteller-Arbitrationsfreigabe.

- [Installations- und Feldabnahmevertrag (Kandidat)](README_INSTALLATION_V18_4_3.md)
- [Dokumentationsindex](docs/INDEX.md)
- [UML-Atlas (Kandidat)](docs/architecture/uml/INDEX.md)
- [As-built](docs/architecture/ZEC_V18_4_3_As_Built.md)
- [Releaseumfang](docs/releases/v18.4.3/RELEASE_INFO_V18_4_3.md)

**Finale Paketstufe – externe technische Freigabe erforderlich.** V18.4.0, V18.4.1 und V18.4.2 sind unveränderlich registrierte, im Feld fehlgeschlagene private Pakete; nicht erneut installieren. Die beiden ersten Fehler (rsync-Größe/Mtime-Kollision und veralteter Python-Bytecode) wurden im V18.4.2-Feldablauf real behoben nachgewiesen. Der dritte Fehler betraf eine beim Import ausgewertete Union-Annotation unter Python 3.9.2. V18.4.3 korrigiert die Annotation und prüft tatsächliche Programmeinstiege mit dem systemd-Zielinterpreter vor der produktiven Mutation. CP396: native Python-3.9.2-Qualifikation, autonome Dualregression und acht isolierte Transaktionen bestanden. Exakte finale technische Paketabnahme und Feldabnahme separat erforderlich. Keine neue Regler- oder Safety-Semantik; keine Pi-/OS-Migration.
