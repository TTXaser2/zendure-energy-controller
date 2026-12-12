# V18.4.2 – Releaseumfang (finale Paketstufe)

`v18.4.2-20261210` · Patch für die nicht veröffentlichten, unveränderlich registrierten V18.4.0- und V18.4.1-Pakete. Updatebasis V18.3.0.

- P0 H: unabhängige Schutzbedarfsermittlung und Festmodusintention, begrenzte qualifizierte Hybrid-Readbacks, Command-Fence, laufende und persistente Schutzdiagnostik. MQTT bleibt einziger Writer. Tatsächlicher MQTT-Schreibausfall wird eskaliert; keine Garantie der physischen Schutzwirkung ohne Steuerpfad.
- Mobile Warnungsdarstellung, Battery-Care-7D-Exporter und automatische Speicherreserveprüfung.
- Versions-/Auslieferungsprävention und schlanke Git/gh-Publikation gemäß 06; keine zusätzliche Infrastruktur.

Korrekturen: V18.4.1-Kopier-/Diagnose-/Rollback-Korrekturen bleiben erhalten; V18.4.2 ergänzt Cache-Preflight, vollständige Bytecode-Hygiene, Importidentität und manifestierte Checked-Hash-Kompilierung. Keine neue Regelungslogik, keine neue Infrastruktur. Keine produktiven HTTP-Writes/SetConfig/WP4. Native Qualifikation bestanden; finale technische Abnahme des exakten Pakets separat erforderlich.
