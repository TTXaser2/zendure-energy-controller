# ZEC V18.4.3 – UML-Atlas

**AS_BUILT_RELEASE_APPROVED / MANUAL_SOURCE_REVIEW_PASS (nur UML-Atlas) / RELEASE_HOLD.** 26 Blätter im aktuellen Delta gegen CP288 und die CP368-Sourcebasis fachlich und visuell durch den Assistenten geprüft. Kein unabhängiger menschlicher Review, kein Installations-, Produkt-Safety-, Release- oder Feld-PASS. Historische V18.3.0-Reviews bleiben als solche erhalten.

[Offline-Atlas](INDEX.md) · [Änderungsmatrix](CHANGE_IMPACT.md) · [Quellbindung](RELEASE_TRACEABILITY.md)


CP385: V18.4.2-Identitätsdelta; referenzierte Source-Dateihashes unverändert gegenüber CP378, keine neue Reglersemantik. CP378-Review bleibt fachliche Basis. Finale Produkt-/Feldabnahme offen.


CP392: V18.4.3 gegenüber V18.4.2 – alle 26 Diagrammsemantiken REVIEWED_UNCHANGED; ausschließlich Versionslabel geändert. Blätter 07/09/21/26: einzige referenzierte Sourceänderung ist die Python-3.9-kompatible Annotation in mqtt_bridge.py, keine Änderung der Funktionskörper. Alle übrigen Source-Hashes identisch. SVG-Render bytegenau bis auf Label; PNG-Basis reproduziert, neue Render identischer Geometrie, Pixeldelta ausschließlich im Titel. Fachliche und visuelle CP378-Reviewbasis bleibt; kein Produkt-/Feld-/Release-PASS. Neue Installer-Startpfadprüfung im aktuellen As-built dokumentiert. RELEASE_HOLD.
