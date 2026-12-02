# ZEC V18.1.0 – Release-Scope und Nachweisgrenze

**Source-QA:** 1.184 Tests + 1.219 Subtests regulär und streng bestanden; Paket-/Bibliotheksgates werden separat protokolliert. Reale V18.1.0-Feldabnahme noch nicht erteilt. **Vorgänger:** real allgemein feldabgenommene V18.0.1 / `v18.0.1-20261102`. **Ziel:** `18.1.0` / `v18.1.0-20261107`.

- K01–K07: Datenwahrheit für SoC-/Leistungs-Stale, neutrale Nullleistung, gleichgerichtete Balken, zwei gleichzeitige Restenergiezeilen und konsistente 1-s-/3-s-Snapshots.
- G01/G02/G04: kompakter, grenzgenauer SoC-Tagesgraph-Tooltip, Desktop D1 mit Maus-Hysterese, Mobil M1 Inline und flackerarmer Ladeindikator.
- B01: Gerätegebundene, gültige Zendure-100-%-Volladungsbeobachtung auf der bestehenden SQLite-Ereignisdatenbank, restart- und updatebeständig; Hilfe bei Max-SoC unter 100 %; optionales `socStatus` nur bei echter vorhandener read-only Gerätedatenquelle.
- Installer: freigegebener V18.0.1 → V18.1.0-Upgradepfad mit dynamischer richtiger Ziel-Erfolgsmeldung.
- G03-Markergruppierung und B02-Autokalibrierladung werden **nicht** entwickelt. Regler/Safety/Hardware-Abfragetakte bleiben unverändert.

**Ausstehende Freigabe:** Source-/Package-Manifest, volle QA in beiden Warnungsmodi, UML-/Datenblatt-/As-built-Gates, mutationsfreier Installer-/Rollback-Harness, Fresh-Extract und unabhängiger Bibliotheks-Readback des finalen Release-ZIPs. `TECHNICAL_BUILD_PASS` ist erst nach diesen Gates zulässig. Natürliche Battery-Care-Netzpflege-/Notladewirkung, Fast Capture und Recovery bleiben separat feld-evidenzpflichtig.
