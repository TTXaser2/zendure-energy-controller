# SPDX-License-Identifier: AGPL-3.0-or-later
import struct
import pytest
from tools import release_screenshots as s
from tests.test_delivery_identity_gate import arguments,V,B


@pytest.mark.parametrize('path',['/status-view-data','/status-live-data','/grid-mini-data?window_minutes=15','/storage-soc-day-data?date=2026-01-15','/api/graph/v1/overview?start_ms=1','/settings/model'])
def test_read_only_relative_routes(path):
    assert s.read_path(path,'GET')==path


@pytest.mark.parametrize('path,method',[('/settings/commit','POST'),('/settings/model','POST'),('https://example.invalid/','GET'),('//example.invalid/','GET'),('/api/graph/v1/../secret','GET'),('/settings/model#fragment','GET'),('/config.json','GET'),('/api/graph/v1/overview\\foo','GET')])
def test_denied_routes(path,method):
    with pytest.raises(ValueError):s.read_path(path,method)


def test_preview_and_release_names_distinct():
    assert s.candidate_name('18.3.0','status',True)=='WIP_V18_3_0_STATUS.png'
    assert s.candidate_name('18.3.0','status',False)=='ZEC_V18_3_0_STATUS.png'
    with pytest.raises(ValueError):s.candidate_name('../bad','status',False)


def test_png_dimensions_contract(tmp_path):
    p=tmp_path/'image.png';p.write_bytes(b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR'+struct.pack('>II',1440,1000));assert s.png_dimensions(p)==(1440,1000)
    p.write_bytes(b'bad');
    with pytest.raises(ValueError):s.png_dimensions(p)


def test_preview_never_uses_release_pins(tmp_path):
    with pytest.raises(ValueError):s.capture(preview_root=tmp_path,version=V,output_dir=tmp_path/'out')
    assert not (tmp_path/'out').exists()


def test_release_missing_pins_holds_before_worker(tmp_path):
    with pytest.raises(ValueError):s.capture(archive=tmp_path/'absent.zip',output_dir=tmp_path/'out')
    assert not (tmp_path/'out').exists()


def test_unregistered_package_holds_before_worker(tmp_path):
    kw=arguments(tmp_path);kw.pop('intent');out=tmp_path/'out'
    with pytest.raises(ValueError,match='REGISTERED_PACKAGE_REQUIRED'):s.capture(**kw,output_dir=out)
    assert not out.exists()


def test_output_cannot_change_input_tree(tmp_path):
    with pytest.raises(ValueError,match='OUTPUT_INSIDE_SOURCE'):s.capture(preview_root=tmp_path,output_dir=tmp_path/'out')
    assert not (tmp_path/'out').exists()
