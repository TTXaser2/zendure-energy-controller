# ZEC V18.4.4 – UML-Atlas

**AS_BUILT_RELEASE_APPROVED / MANUAL_SOURCE_REVIEW_PASS (nur UML-Atlas) / RELEASE_HOLD.** 26 Blätter im aktuellen Delta gegen CP398 fachlich und visuell durch den Assistenten geprüft (CP404). Kein unabhängiger menschlicher Review, kein Installations-, Produkt-Safety-, Release- oder Feld-PASS. Historische V18.3.0-Reviews bleiben als solche erhalten.

[Offline-Atlas](INDEX.md) · [Änderungsmatrix](CHANGE_IMPACT.md) · [Quellbindung](RELEASE_TRACEABILITY.md)


CP385: V18.4.2-Identitätsdelta; referenzierte Source-Dateihashes unverändert gegenüber CP378, keine neue Reglersemantik. CP378-Review bleibt fachliche Basis. Finale Produkt-/Feldabnahme offen.


CP392: V18.4.3 gegenüber V18.4.2 – alle 26 Diagrammsemantiken REVIEWED_UNCHANGED; ausschließlich Versionslabel geändert. Blätter 07/09/21/26: einzige referenzierte Sourceänderung ist die Python-3.9-kompatible Annotation in mqtt_bridge.py, keine Änderung der Funktionskörper. Alle übrigen Source-Hashes identisch. SVG-Render bytegenau bis auf Label; PNG-Basis reproduziert, neue Render identischer Geometrie, Pixeldelta ausschließlich im Titel. Fachliche und visuelle CP378-Reviewbasis bleibt; kein Produkt-/Feld-/Release-PASS. Neue Installer-Startpfadprüfung im aktuellen As-built dokumentiert. RELEASE_HOLD.


CP403: V18.4.4 UI-/Care-/Settings-Delta; aktuelle Source-/Renderprüfung ausstehend. Historische Reviews sind keine neue Freigabe.


CP404: V18.4.4 gegenüber CP398. 09/18/21/23/26: unabhängige Messwert-/Transportbewertung, Readiness, Journalabfrage on demand und getrennte Reserve-/Stage-/Notlade-Marker; Settingswahl bildet bestehende Booleans ab. 25: Primärgrenzen unverändert. Kein Eingriff in Regelung, Writer, Safety, Evidenzkausalität. 26/26 frühere PNGs reproduziert; 21 ausschließlich Versionslabel, 5 geänderte Blätter visuell geprüft. Zusätzliche Source-Bindungen für Popup, Marker und Settings ergänzt. Assistenzreview, kein unabhängiger menschlicher Audit; RELEASE_HOLD, keine Produkt-/Feldfreigabe.
