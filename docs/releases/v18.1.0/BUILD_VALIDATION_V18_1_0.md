# ZEC V18.1.0 – Source-QA und Buildnachweis

**Source-QA:** PASS – CP03 vor finalem Freeze: **1.184 Tests + 1.219 Subtests** in beiden Modi, jeweils ohne Fehler. Strikter Modus: `PYTHONWARNINGS=error::ResourceWarning`. **89** explizit einzeln inventarisierte historische Identitätsassertions sind ausgeschlossen (85 aus V18.0.1 + vier streng releasegebundene V18.0.1-Assertions). Neue V18.1.0-Release-Vertragstests ersetzen die historischen Identitätsansprüche. Alle übrigen historisch vorhandenen Testdateien bleiben Bestandteil des Pakets.

**Source-Manifest:** `V18_1_0_SOURCE_MANIFEST.sha256`; **Build-Evidence:** `validation/V18_1_0_BUILD_EVIDENCE.json`. Quelle: V18.0.1, Build `v18.0.1-20261102`; Ziel: V18.1.0, Build `v18.1.0-20261107`.

**Freigabegrenze:** Diese Datei dokumentiert den bestandenen Entwicklungs-QA-Stand, nicht automatisch das final paketierte Fresh-Extract, die externe Release-Bibliotheksverifikation, den produktiven Installations-PASS oder physische Battery-Care-Wirkung. Finale Paket-, Syntax-, Datenblatt-, UML-, Deployment- und Bibliotheksgates werden separat dokumentiert. Der Produktiv-Pi bleibt bis zu einer realen Installation V18.0.1.
