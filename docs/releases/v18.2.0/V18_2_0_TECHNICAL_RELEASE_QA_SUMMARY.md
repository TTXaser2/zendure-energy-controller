# ZEC V18.2.0 – technische Release-QA / 12.11.2026

Release-Identität: `18.2.0 / V18.2.0 / v18.2.0-20261112`. Aktueller Sourceabschluss ausschließlich mit genauer Build-Evidenz, Manifest, Release-Paket- und Fresh-Extract-Prüfung.

- Vollständige geerbte Regel-/Betriebsregression: **1.189 Tests + 1.286 Subtests PASS**, regulär und mit `ResourceWarning=error`.
- Neue V18.2.0-spezifische Regression: **340 Tests + 67 Subtests PASS**, ebenfalls beide Modi.
- **63** in drei eigenständigen, methodenhashgebundenen RC1-Provenienzverträgen erhaltene frühere Tests sind `HISTORICAL_RC1_PHASE_NOT_APPLICABLE`; nicht als PASS gezählt. Weitere **sechs** historische inherited-unittest-Methoden einzeln nicht anwendbar.
- Aktuelle Installer-/Backup-/Rollback-Tests: vor Mutation prüfende Sourceprüfung und exakte Restore-Funktion gegen isolierte lokale Test-Fixtures PASS; *kein* realer Pi-Rollback/Installationsnachweis.
- Echte Chart.js 4.6.1 Offline-Browserabnahme, Datenblatt DOCX/PDF und 23 UML-Diagramme bereits gesondert prüfbar. Alle 28 technischen Feature-Dependency-Kanten formal bewertet.
- Reale Raspberry-Pi-3B+-CPU/RAM/I/O-Auswirkung, natürliche Battery-Care-Notladung und Netzpflege sowie produktspezifische Feldabnahme: `FIELD_EVIDENCE_PENDING / NOT_EVALUABLE`.

Belege mit SHA256: `validation/V18_2_0_RELEASE_QA/QA_LOGS_INTEGRITY.json`; maschinenlesbar: `validation/V18_2_0_BUILD_EVIDENCE.json`. Kein Release-PASS ohne exakte finale Paket-/Manifest-/Bibliotheksverifikation. Keine Änderungen an Regler-, Command- oder Safetyfunktionen.

*CP55-Prä-Manifest-QA* erreichte 342 aktuelle Tests PASS; die CP56-Exact-Package-Regression identifizierte fünf mittlerweile historisch nicht mehr anwendbare Manifestfehl-Erwartungen. Diese fünf sind individuell als nicht angewendet dokumentiert, nicht als bestandene Tests gezählt. Finales Current-Fresh-Extract-Ergebnis wird erst nach separatem Abschlusslauf festgestellt.

**Finaler CP57-Paketnachweis:** Fresh Extract regulär/streng geerbt jeweils 1.189 Tests + 1.286 Subtests PASS und aktuell jeweils 340 Tests + 67 Subtests PASS. 63 originale historische RC1-Pytest-Methoden explizit `DESELECTED / NOT_APPLICABLE`, 0 davon als PASS gewertet. Eigene 3 Abschluss-Fingerprint-Tests PASS, alle Ersatztets aktiv. Der final veröffentlichte CP58-Paket-Manifest-/ZIP-/Library-Gate muss gesondert bestanden sein.
