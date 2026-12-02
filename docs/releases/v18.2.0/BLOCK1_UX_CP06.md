# V18.2.0 Block 1 – UX-Korrekturen und CP06-Fokus-QA

**Stand:** 11.11.2026 · `SOURCE_IMPLEMENTED / FOCUSED_QA / RELEASE_HOLD / PRODUCT_NOT_BUILT`.

- `ZEC-BL-GRAPH-TOOLTIP-LAYOUT-001`: gebundene Detailzone in `static/graph_v14_1.css`, Scroll für vollständigen Control-Reason-Text, unveränderte Timeline-Position auf allen acht Browserbreiten.
- `ZEC-BL-GRAPH-SELECTION-OVERLAY-001`: Hoverkarten und Inlinewerte im Auswahlmodus verborgen, Drag-Overlay und Grenzlinien bleiben; Abbruch bei `pointercancel`, `lostpointercapture`, Escape, Ansichtwechsel. Keine neue Touch-/Command-/API-Semantik.
- `ZEC-BL-GRAPH-TOOLTIP-CURSOR-GAP-001`: 28 px auf beiden Seiten in Graph und Status. Graph bei Platzmangel unterhalb des Canvas als Inlinewerte; Status-Minigraph außerhalb der Zeichenfläche ohne Kartenhöhenänderung; Status-SoC-Graph D1-Mobil-M1 samt Breakpoint-Fallback.

## Fokussierte QA

1. Node-Syntax `static/graph_v14_1.js` und `static/status_v2.js`, Python-Syntax `graph_ui/page.py`.
2. `python tools/v18_2_0_block1_graph_browser_smoke.py /tmp/zec_block1_browser`: Chromium-DOM/CSS mit simuliertem Graph-V3-API und gemockter Chart.js-Zeitskala. 320, 375, 390, 430, 760, 1080, 1280 und 1769 px; lange/kurze Gründe, 1.000 Hover-Moves, Cursor-28px-Spiegelung, Inlinefallback, Markierung, Escape, Pointercancel, vier alte Presetnamen, JS-Exceptions.
3. `python tools/v18_2_0_block1_status_browser_smoke.py /tmp/zec_block1_browser`: reale Status-Canvas-Zeichenfunktionen und synthetische Daten; 390, 1280, 1769 px, Minigraph außerhalb Plot und keine Statuskarten-Höhenausdehnung, Status-SoC Desktop/Mobil, JS-Exceptions.
4. `python -m pytest -q -W error::ResourceWarning -W error::pytest.PytestUnraisableExceptionWarning` mit CP05-Fokusauswahl plus UI-Smoke-/Graph-Tests; vollständiger Produkt-Testlauf und echte Chart.js-Screenshots noch offen.

**Schutzgrenzen:** Read-only UI. Sämtliche V18.1.1 Control-/Safety-/Polling-/Command-Quellen bleiben byteidentisch, ZIP-Quellbeleg gesondert. Kein Pi-Update.

**Gate:** 23 Dependency-Kanten, davon sieben `OPEN_FINDING` – `RELEASE_HOLD` bis zu den weiteren Blöcken. 40 Abnahmematrix-Fälle bleiben gesondert vor Sourcefreeze nachzuweisen; Stufe B bleibt `DEFERRED`.
