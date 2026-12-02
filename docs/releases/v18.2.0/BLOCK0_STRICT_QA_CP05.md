# V18.2.0 Block 0 – CP05: SQLite-Fixture-Lifecycle und strikte fokussierte QA

**Stand 11.11.2026** · `DEVELOPMENT_NOT_INSTALLABLE / RELEASE_HOLD`.

Die neue Block-0-Datenvertrags-/Care-Cap-/Cross-DB-Testbasis wurde gemeinsam mit den bestehenden V14 Graph-Core-/Inspector-/Command-Follow-/Episodenvergleichen unter zwei strikten Warnungsregeln ausgeführt:

```
python -m pytest -q -W error::ResourceWarning -W error::pytest.PytestUnraisableExceptionWarning \
  tests/test_v14_graph_core_v3_wp1.py tests/test_v14_graph_core_v3_wp2.py \
  tests/test_v14_graph_query_service_wp3.py tests/test_v14_graph_entities_wp4.py \
  tests/test_v14_graph_evidence_retention_wp5.py \
  tests/test_v14_graph_inspector_command_follow_wp8.py \
  tests/test_v14_graph_episode_comparison_wp9.py \
  tests/test_v18_2_0_care_crossdb_block0.py \
  tests/test_v18_2_0_care_context_block0.py \
  tests/test_v18_2_0_care_cap_timeline.py \
  tests/test_v18_2_0_feature_dependency_gate.py \
  tests/test_v18_2_0_journal_snapshot_contract.py \
  tests/test_v18_0_1_care_reserve_journal.py
```

**Ergebnis:** `166 passed in 4.81s`, 0 Warnungen. Keine Real-Pi-Tests. Der anfänglich beobachtete Python-3.13-SQLite-GC-ResourceWarning trat in ausschließlich neu hinzugefügten Test-Fixtures auf, deren `with sqlite3.connect(...)` nicht explizit `close()` ausführte. Korrektur ausschließlich im neuen Testcode. Kein Produktivcode/Safety-/Command-Eingriff.

**Keine Exit-Freigabe:** Dies ist eine fokussierte Regression, nicht die vollständig reguläre oder strenge Gesamt-Testsuite. Das releasegebundene Dependency-Gate bleibt bei 23 Kanten mit 10 `OPEN_FINDING` ausdrücklich `RELEASE_HOLD`. Nächste Blöcke müssen UI-Visual-Geometrie, vollständige Episodenevidenz und alle 40 Originalabnahmefälle abschließen.
