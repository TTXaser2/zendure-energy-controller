# SPDX-License-Identifier: AGPL-3.0-or-later
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event
from unittest.mock import patch

import web_ui
from graph_core_v3 import connect_graph_core
from graph_query_service import GraphQueryService, MINUTE_BOUNDS
from tests import test_v18_3_wp2_storage_day_cache_live as _day_cache_fixtures
from tests.test_v18_3_wp2_storage_day_cache_live import snapshot
day_cache = _day_cache_fixtures.day_cache


def test_two_seeks_same_bounds_while_writer_active(tmp_path):
    db = str(tmp_path / "history.sqlite3")
    conn = connect_graph_core(db)
    try:
        queries = [r[3] for r in conn.execute("EXPLAIN QUERY PLAN " + MINUTE_BOUNDS)]
        assert sum("SEARCH measurement_1min" in line for line in queries) == 2
        service = GraphQueryService()
        for start, end in [(0, 0), (1, 2), (2, 100801)]:
            conn.executemany("INSERT INTO measurement_1min(bucket_start_ms, sample_count, first_ts_ms, last_ts_ms) "
                             "VALUES (?,1,?,?)", ((i*60000,)*3 for i in range(start, end) if i % 7))
            old = conn.execute("SELECT MIN(bucket_start_ms),MAX(bucket_start_ms) FROM measurement_1min").fetchone()
            assert tuple(old) == tuple(conn.execute(MINUTE_BOUNDS).fetchone())
            conn.commit()
            conn.execute("BEGIN IMMEDIATE")
            conn.execute("DELETE FROM measurement_1min WHERE bucket_start_ms=60000")
            actual = service.runtime_status(db)
            assert (actual["available_from_ms"], actual["available_to_ms"]) == tuple(old)
            conn.rollback()
    finally:
        conn.close()


def test_single_build_separate_snapshots_and_no_db_under_cache_lock(day_cache):
    cfg, query = day_cache
    barrier = Barrier(4)
    start, release = Event(), Event()
    original = query.side_effect

    def slow(*args, **kwargs):
        assert not web_ui._storage_day_lock.locked()
        start.set()
        assert release.wait(5)
        return original(*args, **kwargs)

    def incidents(*args, **kwargs):
        barrier.wait(5)
        return {}

    query.side_effect = slow
    with patch('battery_care_graph_history.care_day_incidents', side_effect=incidents), ThreadPoolExecutor(4) as pool:
        futures = [pool.submit(web_ui.build_storage_soc_day_payload, cfg, snapshot(i, 1)) for i in range(50, 54)]
        assert start.wait(5)
        release.set()
        payloads = [f.result(timeout=10) for f in futures]
    assert query.call_count == 1
    assert [p['points'][-1]['zendure_soc'] for p in payloads] == list(range(50, 54))
    assert barrier.n_waiting == 0 and not barrier.broken
