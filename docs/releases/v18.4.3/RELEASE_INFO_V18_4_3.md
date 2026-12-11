# V18.4.3 – Releaseumfang (finale Paketstufe)

`v18.4.3-20261211` · Enger Korrekturscope des unverändert registrierten, im Feld fehlgeschlagenen V18.4.2. Updatebasis V18.3.0.

- Beseitigung der Python-3.9-Inkompatibilität der `_LocalPendingCommand`-Annotation.
- Isolierte tatsächliche Programmeinstiege mit dem systemd-Interpreter im Installer-Preflight vor Dienststopp; erneute Prüfung nach Kopie.
- Vorherige rsync-/Manifest-/Bytecode-/Rollbackkorrekturen bleiben unverändert erhalten.
- Freigegebener P0-H-Scope, mobile Warnungsdarstellung, 7D-Exporter, Speicherreserve und Auslieferungsidentität bleiben Bestandteil des Kandidaten, ohne neue Reglersemantik. MQTT einziger Writer, HTTP qualifizierter Readback. Keine produktiven HTTP-Writes/SetConfig/WP4.

Native Python-3.9.2-Qualifikation und CP396-Vorabnahme bestanden; finale technische Abnahme des exakten Pakets separat erforderlich. Keine Installation oder Publikation aus dem Entwicklungsstand.
