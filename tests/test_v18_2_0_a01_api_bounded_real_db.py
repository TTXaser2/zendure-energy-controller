"""A01: isolated real FastAPI+SQLite read-only concurrency and window limits.

These build-host measurements are NOT Pi 3B+ budgets, Chart.js parity,
source freshness or physical Battery Care effect evidence.
"""
from __future__ import annotations
from concurrent.futures import ThreadPoolExecutor
import hashlib
from pathlib import Path
import time

from tests.test_v18_2_0_care_real_api_integration import build_care_http_fixture


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def care_url(base: int, window: int, limit: int = 25) -> str:
    return f'/api/graph/v1/battery-care-episodes?start_ms={base-60_000}&end_ms={base-60_000+window}&limit={limit}'


def test_care_http_exact_48h_and_out_of_bounds_remain_read_only(tmp_path):
    client,base,graph,journal=build_care_http_fixture(tmp_path)
    before=(digest(graph),digest(journal))
    valid=client.get(care_url(base,48*3600*1000))
    assert valid.status_code==200,valid.text
    assert valid.json()['meta']['read_only'] is True
    for path in (care_url(base,48*3600*1000+1),care_url(base,1000,limit=501),care_url(base,0)):
        response=client.get(path)
        assert response.status_code==409, (path,response.text)
    assert (digest(graph),digest(journal))==before


def test_care_http_parallel_read_only_consistent_with_original_v3_journal(tmp_path):
    client,base,graph,journal=build_care_http_fixture(tmp_path)
    before=(digest(graph),digest(journal))
    # Reuse the real app and files. Each GET uses an isolated read-only SQLite
    # connection. Timings are telemetry only: no cross-platform speed claims.
    url=care_url(base,120_000)
    start=time.perf_counter()
    with ThreadPoolExecutor(max_workers=4) as executor:
        responses=list(executor.map(lambda _:client.get(url),range(24)))
    elapsed_ms=(time.perf_counter()-start)*1000
    assert all(r.status_code==200 for r in responses), [(r.status_code,r.text[:100]) for r in responses if r.status_code!=200]
    payloads=[r.json() for r in responses]
    assert all(len(x['episodes']) == 1 for x in payloads)
    assert {x['episodes'][0]['phases'][0]['stage_to'] for x in payloads} == {'PV_PRIORITY_REQUESTED'}
    assert all(x['meta']['read_only'] is True and
               x['episodes'][0]['physical_success'] == 'NOT_EVALUABLE' and
               x['episodes'][0]['causal_care_energy'] == 'NOT_EVALUABLE'
               for x in payloads)
    assert (digest(graph),digest(journal))==before
    assert elapsed_ms>0
