# SPDX-License-Identifier: AGPL-3.0-or-later
"""V18.2.0: real FastAPI + live V3 schema + journal, no lifecycle/hardware.

The test uses an actual Starlette HTTP client, SQL queries and V3 numeric
writer schema (not mocked API payloads). It does not start the product's
lifespan, which would start unrelated device-monitoring services.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
import time
from pathlib import Path

from fastapi.testclient import TestClient

from config_manager import ConfigManager, DEFAULT_CONFIG
from graph_core_v3 import connect_graph_core, insert_system_sample
from state import ControllerState
from web_ui import create_app


WINDOW_MS = 120_000


def _hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build_care_http_fixture(root: Path, *, stage_count: int = 3, active: bool = True):
    """Construct isolated original-schema V3 and journal stores.

    All writes happen before constructing the HTTP client. No production
    config, live database, command publisher or Pi is ever contacted.
    """
    root.mkdir(parents=True, exist_ok=True)
    base = (int(time.time() * 1000) // 1000) * 1000 - 16_000
    graph_path, journal_path = root / "graph.sqlite3", root / "journal.sqlite3"
    db = connect_graph_core(graph_path)
    try:
        db.execute(
            "INSERT INTO graph_runs(run_id,start_ms,source,confidence) VALUES(?,?,?,?)",
            (7, base, "LIVE", "OBSERVED"),
        )
        db.execute(
            "INSERT INTO graph_config_timeline("
            "effective_from_ms,config_control_hash,known,source,care_enabled,care_start,"
            "care_end,care_r,care_n,care_e,care_grid_cap_known,care_grid_cap_w) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
            (base - 60_000, "e2e-real-policy", 1, "EFFECTIVE_SNAPSHOT",
             int(active), "10-15", "03-15", 35, 25, 15, 1, 500),
        )
        for index in range(3):
            ts = base + (index + 1) * 3_000
            insert_system_sample(db, {
                "ts_ms": ts, "run_id": 7, "cycle_index": 2 * (index + 1),
                "quality_flags": 7, "grid_power_dw": -250,
                "zendure_actual_power_dw": 0,
                "zendure_soc_tenths_percent": 200,
                "command_desired_target_dw": 0,
            })
        db.execute(
            "INSERT INTO graph_command_events(event_id,ts_ms,run_id,entity_id,event_type,"
            "source_cycle_index,desired_target_dw,readback_matches_desired,effect_category)"
            " VALUES(?,?,?,?,?,?,?,?,?)",
            (77, base + 3_000, 7, 1, "PUBLISHED", 2, 0, 1, "NOT_EVALUABLE"),
        )
        db.commit()
    finally:
        db.close()

    journal = sqlite3.connect(journal_path)
    try:
        journal.execute(
            "CREATE TABLE operational_events (id INTEGER PRIMARY KEY, event_type TEXT, "
            "started_at REAL, ended_at REAL, status TEXT, detail_json TEXT)"
        )
        journal.execute(
            "CREATE INDEX idx_operational_events_started ON operational_events(started_at DESC)"
        )
        stages = [
            ("NONE", "PV_PRIORITY_REQUESTED"),
            ("PV_PRIORITY_REQUESTED", "GRID_REQUESTED"),
            ("GRID_REQUESTED", "NONE"),
        ]
        for index, (before, after) in enumerate(stages[:stage_count]):
            journal.execute(
                "INSERT INTO operational_events VALUES(?,?,?,?,?,?)",
                (index + 1, "battery_care_stage_transition",
                 (base + (index + 1) * 3_000) / 1000, None, "resolved",
                 json.dumps({"stage_from": before, "stage_to": after,
                             "controller_cycle_id": 2 * (index + 1),
                             "source": "distinct_completed_controller_cycles"})),
            )
        journal.commit()
    finally:
        journal.close()

    config_path = root / "config.json"
    config = dict(DEFAULT_CONFIG, MEASUREMENT_DB_ENABLED=True,
                  MEASUREMENT_DB_PATH=str(graph_path),
                  OPERATIONAL_EVENTS_DB_PATH=str(journal_path))
    config_path.write_text(json.dumps(config), encoding="utf-8")
    manager = ConfigManager(str(config_path))
    manager.load()
    # No context-manager: do not enter lifespan (no journal/sampler background jobs).
    client = TestClient(create_app(manager, ControllerState()))
    return client, base, graph_path, journal_path


def _urls(base):
    start, end = base - 1000, base + WINDOW_MS
    return {
        "care": f"/api/graph/v1/battery-care-episodes?start_ms={start}&end_ms={end}&limit=10",
        "overview": f"/api/graph/v1/overview?start_ms={start}&end_ms={end}&resolution=highres&series=grid_power_w,zendure_soc_percent",
        "inspector": f"/api/graph/v1/inspector?ts_ms={base + 3000}",
        "neighbors": f"/api/graph/v1/command-publish-neighbors?event_id=77&start_ms={start}&end_ms={end}",
        "command": "/api/graph/v1/command-follow?event_id=77&before_ms=10000&after_ms=10000",
    }


def test_real_v3_journal_http_contract_with_readonly_get(tmp_path):
    client, base, graph, journal = build_care_http_fixture(tmp_path)
    before = {str(p): _hash(p) for p in (graph, journal)}
    routes = _urls(base)
    for path in ("/api/graph/v1/workspace", *routes.values()):
        response = client.get(path)
        assert response.status_code == 200, (path, response.text[:500])

    manifest = client.get("/api/graph/v1/workspace").json()
    assert manifest["max_window_ms"] == 48 * 3600 * 1000
    assert manifest["max_selected_series"] == 18
    assert len(manifest["guided_views"]) >= 4
    overview = client.get(routes["overview"]).json()
    assert overview["timestamps_ms"] == [base + 3000, base + 6000, base + 9000]
    assert overview["series"]["grid_power_w"] == [-25.0] * 3
    assert overview["series"]["zendure_soc_percent"] == [20.0] * 3
    care = client.get(routes["care"]).json()
    assert care["historical_config_coverage"] == "HISTORICAL_ROWS_PRESENT"
    assert len(care["episodes"]) == 1
    episode = care["episodes"][0]
    assert [p["stage_to"] for p in episode["phases"]] == ["PV_PRIORITY_REQUESTED", "GRID_REQUESTED"]
    assert episode["outcome"] == "REQUEST_ENDED_EFFECT_UNPROVEN"
    assert episode["physical_success"] == "NOT_EVALUABLE"
    assert episode["causal_care_energy"] == "NOT_EVALUABLE"
    assert care["no_episodes_proven"] is False
    assert care["meta"]["read_only"] is True
    assert client.get(routes["neighbors"]).json()["event_id"] == 77
    assert client.get("/api/graph/v1/catalog").status_code == 200
    # New Care and V3 GETs keep both SQLite source files byte-identical.
    assert (_hash(graph), _hash(journal)) == (before[str(graph)], before[str(journal)])
    # The legacy /graph page currently uses the general Status builder, which
    # opens the existing operational journal RW and may switch its header to
    # WAL. That is a separate pre-existing GET path, not this new Care API.
    assert client.get("/graph").status_code == 200
    connection = sqlite3.connect(f"file:{journal}?mode=ro", uri=True)
    try:
        assert connection.execute("SELECT COUNT(*) FROM operational_events").fetchone()[0] == 3
    finally:
        connection.close()


def test_real_http_empty_and_disabled_care_never_zero_success(tmp_path):
    for label, kwargs in (("no-stages", {"stage_count": 0}),
                          ("disabled", {"active": False})):
        client, base, graph, journal = build_care_http_fixture(tmp_path / label, **kwargs)
        response = client.get(_urls(base)["care"])
        assert response.status_code == 200
        payload = response.json()
        assert payload["episodes"] == []
        assert payload["no_episodes_proven"] is False
        assert payload["meta"]["physical_effect_proven"] is False


def test_real_http_rejects_invalid_bounds_without_db_mutation(tmp_path):
    client, base, graph, journal = build_care_http_fixture(tmp_path)
    before = (_hash(graph), _hash(journal))
    for suffix in (
        f"start_ms={base}&end_ms={base}",
        f"start_ms={base}&end_ms={base + 48*3600*1000 + 1}",
        f"start_ms={base}&end_ms={base+3000}&limit=501",
    ):
        response = client.get("/api/graph/v1/battery-care-episodes?" + suffix)
        assert response.status_code == 409, response.text
    assert (_hash(graph), _hash(journal)) == before
