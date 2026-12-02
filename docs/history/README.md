# Historische technische Quellen

Hier werden vorhandene Originale **unverändert** und mit Herkunft/Status referenziert. Die Historie ist ausdrücklich erwünscht, aber kein Grund für eine spekulative Vollrekonstruktion.

| Quelle | Datum/Basis | Status | Nachweis |
|---|---|---|---|
| Fast Capture A400/R100 V16.0.2 (`specifications/ZEC_FAST_CAPTURE_A400_R100_PRODUKTIONSSPEZIFIKATION_V16_0_2.md`, privat) | V16.0.2 (17.09.2026) | `HISTORICAL_ORIGINAL`, im Original „noch nicht implementiert“ | unveränderte nutzerseitig wiedergefundene Datei, SHA256 im Paketmanifest |
| `ZEC_FAST_CAPTURE_A400_R100_PRODUKTIONSSPEZIFIKATION_V16_2_5_REVALIDATED.md` | Revalidierung 22.09.2026 im Master-Backlog belegt | `MISSING_ORIGINAL` – **keine Datei vorhanden** | historischer Backlogeintrag; keine selbst erfundene Rekonstruktion |

- A1-Wirksamkeitsbrief vom 17.10.2026 (`strategy/ZEC_A1_WIRKSAMKEIT_23T_DECISION_BRIEF_20261017.md`, privat) – bereits vorhandene **read-only retrospektive Evidenz**, keine Reglerfreigabe.

Weitere ältere originale Architektur-/Specs-/Entscheidungsdokumente können nach Fund aufgenommen werden. Historische Gespräche werden nicht ohne belegte Herkunft zu Original-Artefakten erklärt.

## Versionsbezogene Original-Releasedokumente, V17.1.2

Die **185** historischen Rootdateien aus den Serien `RELEASE_INFO_V*`, `TECHNICAL_NOTES_V*`, `BUILD_VALIDATION_V*` wurden **byteidentisch** unter `release_root/` (privat) archiviert. Der konkrete SHA256-/Größen-/Marker-/Ledger-Abgleich jeder Datei steht in `release_root/ARCHIVE_NO_DROP_AUDIT.json` (privat). `BACKLOG_NO_DROP_GATE=PASS` gilt für diesen konkret inventarisierten Umzug; andere Dateien und Planungsquellen sind davon nicht erfasst. Historische Nicht-Scope-Hinweise bleiben damalige Grenzen und sind keine nachträgliche Freigabe.

**V18.3.0:** Diese historischen Pfade sind Provenienzverweise im vollständigen Source-/Evidenzbestand, keine lokalen Links des kompakten Installationskandidaten. Die Originale und der frühere Index sind byteidentisch gesichert. Endgültige Auslagerung setzt das separate A7-/No-Drop-/Evidenzarchiv-Gate voraus.
