# SPDX-License-Identifier: AGPL-3.0-or-later
"""Offline home-screen asset and actual local HTTP/HTML contracts."""
import json
from pathlib import Path
import struct
import pytest
import zlib
from html.parser import HTMLParser
from unittest.mock import patch

from fastapi.testclient import TestClient
from config_manager import ConfigManager, DEFAULT_CONFIG
from state import ControllerState
from web_ui import create_app, FAVICON_SVG
from tools import replay_web, status_preview

ROOT = Path(__file__).resolve().parents[1]
ASSET = ROOT / "static/apple-touch-icon.png"


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.in_head = False
        self.links = []

    def handle_starttag(self, tag, attrs):
        if tag == "head":
            self.in_head = True
        if self.in_head and tag == "link":
            self.links.append(dict(attrs))

    def handle_endtag(self, tag):
        if tag == "head":
            self.in_head = False


def assert_link(html):
    parser = Links()
    parser.feed(html)
    assert [link for link in parser.links if link.get("rel") == "apple-touch-icon"] == [
        {"rel": "apple-touch-icon", "sizes": "180x180", "href": "/apple-touch-icon.png"}]


def assert_asset(client):
    response = client.get("/apple-touch-icon.png")
    assert response.status_code == 200
    assert response.headers["content-type"] == "image/png"
    assert response.content == ASSET.read_bytes()


def test_opaque_180px_png_crc_and_decodable_scanlines():
    raw = ASSET.read_bytes()
    assert raw[:8] == b"\x89PNG\r\n\x1a\n"
    pos, data, kinds = 8, [], []
    while pos < len(raw):
        size = struct.unpack_from(">I", raw, pos)[0]
        kind = raw[pos + 4:pos + 8]
        body = raw[pos + 8:pos + 8 + size]
        crc = struct.unpack_from(">I", raw, pos + 8 + size)[0]
        assert zlib.crc32(kind + body) & 0xffffffff == crc
        kinds.append(kind)
        if kind == b"IHDR":
            assert struct.unpack(">IIBBBBB", body) == (180, 180, 8, 2, 0, 0, 0)
        if kind == b"IDAT":
            data.append(body)
        pos += size + 12
    assert pos == len(raw) and kinds[0] == b"IHDR" and kinds[-1] == b"IEND" and b"tRNS" not in kinds
    scanlines = zlib.decompress(b"".join(data))
    assert len(scanlines) == 180 * (1 + 3 * 180)
    assert all(0 <= scanlines[i] <= 4 for i in range(0, len(scanlines), 541))


@pytest.mark.parametrize("path", ("/", "/graph", "/settings", "/status_old", "/measurements", "/mqtt-diagnostics"))
def test_controller_pages_and_asset(tmp_path, path):
    cfg = dict(DEFAULT_CONFIG, DEVICE_ID="TESTDEVICE", HEADLESS_MODE=False,
               OPERATIONAL_EVENTS_DB_PATH=str(tmp_path / "events.sqlite3"))
    config_path = tmp_path / "config.json"
    config_path.write_text(json.dumps(cfg))
    manager = ConfigManager(str(config_path))
    manager.load()
    app = create_app(manager, ControllerState())
    client = TestClient(app)  # Deliberately do not start controller/sampler lifespan.
    try:
        assert_asset(client)
        favicon = client.get("/favicon.svg")
        assert favicon.status_code == 200 and favicon.text == FAVICON_SVG
        response = client.get(path)
        assert response.status_code == 200, path
        assert_link(response.text)
    finally:
        client.close()


def test_preview_and_replay_pages():
    for app in (status_preview.create_preview_app(), replay_web.build_app()):
        client = TestClient(app)
        try:
            assert_asset(client)
            response = client.get("/")
            assert response.status_code == 200
            assert_link(response.text)
        finally:
            client.close()
