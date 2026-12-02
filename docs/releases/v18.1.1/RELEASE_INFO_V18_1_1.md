# ZEC V18.1.1 – Eng begrenztes UI-/Diagnosekorrekturrelease

**Basis:** real installierte V18.1.0 / `v18.1.0-20261107`; **Ziel:** V18.1.1 / `v18.1.1-20261107`. **Technischer Release-PASS aktuell ausstehend** (QA, Datenblatt, UML, Manifest, unabhängiges Paket-Library-Gate). Keine Pi-Installation aus Entwicklungscheckpoint.

- `ZEC-BL-UI-RPI-THROTTLE-STATUS-001`: historische Firmware-Flags 16–19 bleiben diagnostisch sichtbar, führen ohne aktuelle Flags 0–3/andere Ressourcenwarnungen nicht mehr zu orange; fehlende oder stale Hardwarebeobachtung darf keinen Gesundstatus erzeugen. CPU-Schwellen 65/75°C und RAM-Schwellen 75/92% unverändert.
- `ZEC-BL-UI-GRID-COLOR-CONSISTENCY-001`: Orange Netzbezug über +50 W, Grün Einspeisung unter −50 W, ±50 W neutral; Quellenpunkt nur Freshness/Qualität, ab erstem 1-s-Livebild keine konkurrierende 3-s-Farbe.
- `ZEC-BL-DIAG-001`: HOLD-Text/Neutralzieltitel nur bei aktuellem bestätigtem Grund; andernfalls ehrlicher neutraler Fallback. Tatsächliche Reglerentscheidung unverändert.

**Feld-Evidenzgrenze:** Das allgemeine V18.1.0-Feld-PASS und `vcgencmd get_throttled=0x50000` (nur historische Flags zur Messzeit) sind Ausgangsevidenz, **nicht** V18.1.1-Feldabnahme oder Beweis dauerhafter Stromversorgungsstabilität. Battery-Care-Physikwirkung weiterhin `NOT_EVALUABLE` ohne natürliche Episoden. Bestehende K/G/B01-Funktionalität bleibt erhalten; G03/B02 weiterhin DEFERRED.
