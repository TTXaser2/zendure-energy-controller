# V18.2.0 Block 3 / CP09 – Fünfte Graph-Untersuchung, UI-Teilscope

**Status:** SOURCE_IMPLEMENTED_PARTIAL, BROWSER_FOCUSED_PASS, RELEASE_HOLD. Dieser Zwischenstand darf nicht als installierbares Produktrelease, vollständige Care-Evidenzkette oder physischer Battery-Care-Feldnachweis interpretiert werden.

## Sichtbare Funktion

- Zusätzliche Option `Battery Care verstehen` im vorhandenen linken Untersuchungsmenü. Die vier vorhandenen `INVESTIGATIONS`-Presets behalten Titel, Standardreihen, Reihenfolge und Standardauswahl. Keine neue Graph-Bibliothek; synchronisierte Bestandskurven bleiben Datenautorität.
- Nur bei Care-Auswahl eine visuelle Phasen-/Episodenspur aus `GET /api/graph/v1/battery-care-episodes`. Titel, Status und historische Care-Policy sind stets als nachweisabhängige Beobachtung formuliert. PV/GRID/EMERGENCY werden gesondert markiert. Auswahl einer Episode zentriert den vorhandenen Reglercursor und öffnet den Care-Nachweis im rechten Inspector.
- Inspector trennt Anforderung, persistierte Publish-Kandidaten, Readback- und physische Wirkungsnachweise. Kandidaten erhalten explizit `NOT_PROVEN` als Care-Kausalbindung. Ein Button öffnet die unveränderte Graph-V3 Command-Follow-Anzeige; deren Readback-/Tracking-/Systemwirkung ist eigenständig und darf nicht als automatisch Care-verursacht dargestellt werden.
- Care nie aktiviert, fehlende/alte History, disabled/Season-Off/Unknown, rechts/links zensierte Fragmente und fehlende Abdeckung bleiben informativ sichtbar. Keine künstliche 0-Erfolgsquote, 0-Wh-Kausalbilanz oder positive Wirkung.
- Bei Viewwechsel und schneller HTTP-Reihenfolge verhindert `careRequestSeq` das nachträgliche Rendern alter Antworten in einem Bestandsview. Sichtbar ausschließlich im Care-Preset; die übrigen vier Ansichten ändern ihre Hauptlayoutstruktur nicht.

## Verifikation und Grenzen

Browser `tools/v18_2_0_block3_care_browser_smoke.py`: echter Chromium-DOM/CSS und HTTP-Mocks mit simulierter Chart-Skala, 390/1280px, negative leere Historie, Episode/Publish-Durchstieg und verspätete Responses. Bestehender Block2-Browser-Regressionstest erneut PASS. Die vollständige visuelle Parität unter *realer* Chart.js-Zeichnung, Accessibility/Screenreader, 200%-Schrift, produktive Pi-Performance und vollständige Branch-Effect-Coverage stehen noch aus. Die neue Darstellung markiert `NOT_EVALUABLE` dort, wo physische Evidenz nicht unabhängig belegbar ist. 

**Offen (D07/A01/P03):** Chart/V3-End-to-End-Integration und Fehlerbehandlung, branchenspezifische Readback-/Istleistungs-Zuordnung und Effect-Zensierung, vollständige 40-Fälle-Abnahme, reguläre und strenge Gesamttests, As-built/UML/Datenblatt/Paket-Freeze. Block4 Release-HOLD; Stage B bewusst DEFERRED.
