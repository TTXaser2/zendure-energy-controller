# SPDX-License-Identifier: AGPL-3.0-or-later
"""Read-only export page, cached inventory states and actual CSV route."""
import csv
from datetime import datetime
import io
import json
from unittest.mock import patch

from fastapi.testclient import TestClient
import pytest
from config_manager import ConfigManager, DEFAULT_CONFIG
from state import ControllerState
from web_ui import create_app


@pytest.fixture
def client_factory(tmp_path):
    def make(headless=False):
        cfg = dict(DEFAULT_CONFIG, DEVICE_ID="TESTDEVICE", HEADLESS_MODE=headless,
                   MEASUREMENT_LOG_DIR=str(tmp_path),
                   MEASUREMENT_LOG_FALLBACK_DIR=str(tmp_path / "fallback"),
                   OPERATIONAL_EVENTS_DB_PATH=str(tmp_path / "events.sqlite3"))
        p = tmp_path / "config.json"
        p.write_text(json.dumps(cfg))
        mgr = ConfigManager(str(p))
        mgr.load()
        return TestClient(create_app(mgr, ControllerState()))
    return make


@pytest.mark.parametrize("snapshot, expected", [
    ({"status": "pending", "ready": False}, "noch nicht abgeschlossen"),
    ({"status": "error", "ready": False}, "fehlgeschlagen"),
    ({"ready": True, "available": False, "logging_active": False}, "Logging ist deaktiviert"),
    ({"ready": True, "available": False, "logging_active": True}, "keine Messdaten gefunden"),
    ({"ready": True, "available": True, "start": "2026-01-01 01:00:00",
      "end": "2026-01-02 02:00:00"}, "2026-01-01 01:00:00 bis 2026-01-02 02:00:00"),
])
def test_page_uses_only_cached_inventory(client_factory, snapshot, expected):
    with patch("web_ui.StorageInventory.snapshot", return_value=snapshot), \
         patch("web_ui.measurement_availability", side_effect=AssertionError("scan forbidden")), \
         patch("web_ui._measurement_csv_files", side_effect=AssertionError("scan forbidden")):
        client = client_factory()
        try:
            response = client.get("/measurements")
            assert response.status_code == 200 and expected in response.text
            assert 'action="/measurements/export.csv"' in response.text
            assert 'type="datetime-local"' in response.text
            assert 'name="start"' in response.text and 'name="end"' in response.text
            assert 'rel="apple-touch-icon"' in response.text
            assert client.get("/logs/current.csv", follow_redirects=False).headers["location"] == "/measurements"
        finally:
            client.close()


def test_inventory_strings_are_escaped(client_factory):
    with patch("web_ui.StorageInventory.snapshot", return_value={"ready": True, "available": True,
                                                                  "start": "<script>alert(1)</script>"}):
        client = client_factory()
        try:
            text = client.get("/measurements").text
            assert "<script>alert(1)</script>" not in text
            assert "&lt;script&gt;alert(1)&lt;/script&gt;" in text
        finally:
            client.close()


def test_headless_contract_preserved(client_factory):
    client = client_factory(headless=True)
    try:
        with patch("web_ui._measurement_csv_files", side_effect=AssertionError("scan forbidden")):
            for path in ("/measurements", "/measurements/export.csv"):
                response = client.get(path)
                assert response.status_code == 200
                assert "Headless Mode aktiviert" in response.text
                assert 'action="/measurements/export.csv"' not in response.text
    finally:
        client.close()


@pytest.mark.parametrize("params", [
    {"start": "broken"}, {"end": "2026-02-30T00:00"},
    {"start": "2026-01-02T00:00", "end": "2026-01-01T00:00"},
])
def test_invalid_bounds_fail_before_any_scan(client_factory, params):
    client = client_factory()
    try:
        with patch("web_ui._measurement_csv_files", side_effect=AssertionError("scan forbidden")):
            response = client.get("/measurements/export.csv", params=params)
            assert response.status_code == 422
            assert "content-disposition" not in response.headers
    finally:
        client.close()


def test_actual_csv_export_bounds_and_empty(client_factory, tmp_path):
    path = tmp_path / "zendure_measurements.csv"
    base = int(datetime(2026, 1, 1, 12).timestamp() * 1000)
    path.write_text(f"measurement_epoch_ms;soc;soc_valid\n{base};51;1\n{base+1000};52;1\n")
    before = path.read_bytes()
    client = client_factory()
    try:
        with patch("web_ui._measurement_csv_files", return_value=[str(path)]):
            result = client.get("/measurements/export.csv", params={"start": "2026-01-01T12:00:01"})
            assert result.status_code == 200
            assert list(csv.DictReader(io.StringIO(result.text), delimiter=";")) == [
                {"measurement_epoch_ms": str(base+1000), "soc": "52", "soc_valid": "1"}]
            assert client.get("/measurements/export.csv").status_code == 200
            assert client.get("/measurements/export.csv", params={"end": "2025-01-01T00:00"}).status_code == 404
        assert path.read_bytes() == before
    finally:
        client.close()
