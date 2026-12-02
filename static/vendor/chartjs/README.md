# ZEC – lokal ausgelieferte Graph-Bibliothek

- **Freigabekandidat:** Chart.js 4.6.1, eigenständiges `chart.umd.min.js` (UMD, **nicht** `chart.js` ESM oder `chart.min.js`).
- **Quelle:** https://cdnjs.cloudflare.com/ajax/libs/Chart.js/4.6.1/chart.umd.min.js
- **Lizenz:** MIT; Lizenztext in `LICENSE.chartjs.txt` mitführen.
- **CP40 (12.11.2026):** Die separat gelieferte echte UMD-Datei ist im Sourcebaum. Größe 210082 Bytes, SHA256 `87364cc2b2a76a6684929e7d6b80b18a897794db38400caff1fcf1791c6925d2` und Header `Chart.js v4.6.1`, eigenständiger UMD-Wrapper, Node-Syntax PASS. Herkunft über Nutzerupload dokumentiert; kein unabhängiger Bytevergleich mit CDN. Das vorherige ESM-Upload `Chart.js` bleibt ausdrücklich nicht verwendet. Das Bundle ist als Teil des vollständigen ZEC-Sources dauerhaft gesichert. Release bleibt `RELEASE_HOLD`, bis Browser-/Release-Gates separat bestehen.
- **Bei Vorlage:** Rohbytes der offiziellen Datei prüfen; SHA256 bestimmen, Lock-Datei aktualisieren, Offline-Playwright-CANVAS-Integration und vollständige Regression durchlaufen lassen, vollständigen Sourcecheckpoint sichern und bibliotheksseitig rücklesen.
- **Betrieb:** Keine CDN- oder Runtime-Nachladeverbindung. Lizenz und Version werden bei Release/Major-Upgrade überprüft; kein automatisches Upgrade.
