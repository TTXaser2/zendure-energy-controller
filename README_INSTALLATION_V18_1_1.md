# ZEC V18.1.1 – Installation und Feldabnahme

**Releaseziel:** `18.1.1` / `v18.1.1-20261107`  ·  **Einzige unterstützte Updatequelle:** V18.1.0 / `v18.1.0-20261107`.

**Freigabegrenze:** Installiert werden darf ausschließlich das separat veröffentlichte Installationspaket nach extern überprüfter ZIP-SHA256, `TECHNICAL_BUILD_PASS` und `RELEASE_LIBRARY_GATE=PASS`. Niemals einen Entwicklungscheckpoint auf dem Produktiv-Pi installieren.

## Unterstütztes reguläres Update

1. Das separat veröffentlichte `zendure_controller_v18_1_1.zip` nach `/home/pi/Downloads` übertragen.
2. Exakte **extern mitgeteilte** SHA256 des ZIPs vergleichen und ZIP-CRC prüfen. Nicht aus dieser README einen erfundenen Hash ableiten.
3. Archiv frisch entpacken und `bash zendure_controller_v18_1_1/tools/install_zendure_controller.sh v18_1_1` als Benutzer `pi` einmal starten.
4. Der Installer führt intern vor jeder Produktivmutation den vollständigen Preflight aus. Nur bei `PREFLIGHT_RESULT=PASS` / `SAFE_TO_INSTALL=yes` erfolgen Backup, Migration, Installation, begrenzte Abnahme und ggf. automatischer Rollback. Ein separater `--preflight-only`-Aufruf ist für gezielte mutationsfreie Diagnose möglich, nicht generell vorgeschaltet.
5. Persistenten Installationsreport, `/health`, `/ready`, Settings, Status/Experte, Tagesgraph, Backup-Nachweis und `python3 tools/v18_field_acceptance.py --expect-primary-profile modbus_template --output /home/pi/Downloads/ZEC_V18_1_1_FIELD_ACCEPTANCE.json` prüfen. Reale Battery-Care-Wirkung bleibt ein eigenes Naturtrigger-Gate.

## Fresh Install, Migration, Rollback

`--fresh-install` ausschließlich auf einem tatsächlich sauberen System; kein stiller Fresh-Install-Fallback für Updates. Optional `--web-port PORT` nur für einen neuen Fresh Install. Danach `FIRST_INSTALL_SETUP` bis zum ersten gültigen Settings-Commit. Der Installer bewahrt Benutzerkonfiguration, persistente ZEC-Daten und vollständige Root-Artefakt-Rollbacksicherung. Die B01-Volladungshistorie liegt in der bestehenden Ereignisdatenbank; die explizit unterstützte externe SQLite-Datenbank wird im vorhandenen Uninstaller-Backup inklusive WAL-konsistentem SQLite-Backup behandelt. **Keine Datenbank neu anlegen oder löschen, um einen Preflight-Fehler zu übergehen.**

## Sicherheits- und Evidenzgrenzen

V18.1.1 behebt ausschließlich die drei aktuellen UI-/Diagnoseabweichungen. K01–K07/G01/G02/G04 ändern Darstellungen und Statusdatenpfade. B01 ist read-only Beobachtung ohne neue Gerätetelemetrie-Abfrage, Netzladung, Kalibrierkommando oder Safety-Override. G03/B02 bleiben unverändert. Controller/Command-Owner, Cross-Charge und Geräte-Pollintervalle bleiben maßgeblich. Ein erfolgreicher Installations- und Runtime-Smoke ist kein allgemeiner physikalischer Wirkungsnachweis.
