"""V18.1.1: real Pi 0x50000 latch vs current hardware and conservative unknown."""
from __future__ import annotations

import time
from pathlib import Path
from unittest.mock import Mock, patch

import pytest

from tests import test_operation_priority  # Installs the MQTT import stub.
import system_metrics
import web_ui
from status_page_v2 import render_status_page_v2

ROOT = Path(__file__).resolve().parents[1]


def make_metrics(*, raw='0x0', temp=40, ram=20, available=True, age=1):
    current_map = {0: 'Unterspannung', 1: 'Frequenz begrenzt', 2: 'Drosselung aktiv', 3: 'Temperaturlimit aktiv'}
    historic_map = {16: 'Unterspannung', 17: 'Frequenz begrenzt', 18: 'Drosselung', 19: 'Temperaturlimit'}
    value = int(raw, 16)
    return {
        'temperature_c': temp, 'ram_used_percent': ram,
        'captured_epoch': time.time() - age,
        'throttling': {
            'available': available, 'raw': raw if available else None,
            'current': [name for bit, name in current_map.items() if value & 1 << bit] if available else [],
            'historic': [name for bit, name in historic_map.items() if value & 1 << bit] if available else [],
        },
    }


@pytest.mark.parametrize('raw,expected', [
    ('0x0', 'ok'), ('0x50000', 'ok'), ('0x10000', 'ok'), ('0x20000', 'ok'),
    ('0x40000', 'ok'), ('0x80000', 'ok'), ('0xf0000', 'ok'),
    ('0x1', 'bad'), ('0x2', 'bad'), ('0x4', 'bad'), ('0x8', 'bad'),
    ('0x50005', 'bad'), ('0xf000f', 'bad'),
])
def test_current_flags_vs_historic_latches(raw, expected):
    result = web_ui._resource_health_view(make_metrics(raw=raw))
    assert result['tone'] == expected
    assert result['status'] == ('Raspberry Pi unauffällig' if expected == 'ok' else 'Raspberry Pi kritisch')
    assert result['throttling_fresh'] is True


@pytest.mark.parametrize('temp,ram,tone', [
    (64.9, 74.9, 'ok'), (65, 20, 'warn'), (74.9, 20, 'warn'),
    (75, 20, 'bad'), (40, 75, 'warn'), (40, 91.9, 'warn'),
    (40, 92, 'bad'), (75, 92, 'bad'),
])
def test_existing_temperature_ram_thresholds_are_preserved(temp, ram, tone):
    for raw in ('0x0', '0x50000'):
        assert web_ui._resource_health_view(make_metrics(raw=raw, temp=temp, ram=ram))['tone'] == tone


def test_concurrent_hardware_fault_is_not_hidden_by_unavailable_metrics():
    x = make_metrics(raw='0x5', temp=None, ram=None)
    assert web_ui._resource_health_view(x)['tone'] == 'bad'
    x = make_metrics(raw='0x50000', temp=75, ram=None, available=False)
    assert web_ui._resource_health_view(x)['tone'] == 'bad'


@pytest.mark.parametrize('options,status', [
    ({'available': False}, 'Throttling-Status nicht verfügbar'),
    ({'age': 30}, 'Throttling-Status nicht aktuell'),
    ({'age': -20}, 'Throttling-Status nicht aktuell'),
    ({'temp': None}, 'Ressourcendaten unvollständig'),
    ({'ram': None}, 'Ressourcendaten unvollständig'),
])
def test_unknown_and_stale_observations_cannot_claim_healthy(options, status):
    result = web_ui._resource_health_view(make_metrics(raw='0x50000', **options))
    assert result['tone'] == 'warn'
    assert result['status'] == status
    assert result['throttling_fresh'] is (status == 'Ressourcendaten unvollständig')


def test_missing_throttling_dict_is_not_a_healthy_reading():
    result = web_ui._resource_health_view({'temperature_c': 44, 'ram_used_percent': 12})
    assert result['tone'] == 'warn'
    assert result['status'] == 'Throttling-Status nicht verfügbar'


def test_normal_web_cache_is_current_under_15_second_safety_bound():
    for age in (0, 5, 14.99):
        assert web_ui._resource_health_view(make_metrics(raw='0x50000', age=age))['tone'] == 'ok'
    assert web_ui._resource_health_view(make_metrics(age=15.1))['tone'] == 'warn'


@pytest.mark.parametrize('raw,now_current,now_historic', [
    ('0x0', [], []),
    ('0x50000', [], ['Unterspannung', 'Drosselung']),
    ('0x50005', ['Unterspannung', 'Drosselung aktiv'], ['Unterspannung', 'Drosselung']),
    ('0xa000a', ['Frequenz begrenzt', 'Temperaturlimit aktiv'], ['Frequenz begrenzt', 'Temperaturlimit']),
])
def test_real_decoder_retains_raw_and_both_flag_groups(raw, now_current, now_historic):
    fake = Mock(stdout=f'throttled={raw}\n', returncode=0)
    with patch('system_metrics.shutil.which', return_value='/usr/bin/vcgencmd'), patch('system_metrics.subprocess.run', return_value=fake) as run:
        result = system_metrics._throttled()
    assert result == {'available': True, 'raw': raw, 'current': now_current, 'historic': now_historic}
    run.assert_called_once()
    assert run.call_args.kwargs['timeout'] == 0.8  # No new sampling or polling.


def test_web_payload_and_frontend_contract_are_aligned():
    from state import ControllerState
    snap = ControllerState().snapshot()
    snap.update({'grid_power_valid': True, 'raw_grid_power': 0, 'last_cycle_completed_epoch': time.time()})
    cfg = {'INTERVAL_SECONDS': 3, 'MEASUREMENT_DB_ENABLED': False, 'ZENDURE_LOCAL_API_ENABLED': False}
    with patch('web_ui.get_system_metrics', return_value=make_metrics(raw='0x50000')), patch('web_ui.replay_service_available', return_value=True):
        payload = web_ui.build_status_view_payload(cfg, snap, events=[])
    resources = payload['resources']
    assert resources['status'] == 'Raspberry Pi unauffällig'
    assert resources['tone'] == 'ok'
    assert resources['throttling']['historic'] == ['Unterspannung', 'Drosselung']
    assert resources['throttling_fresh'] is True
    assert resources['throttling_stale'] is False
    page = render_status_page_v2(cfg, payload, analysis_available=True, analysis_port=8081)
    assert 'resources.throttle_text' in page
    assert 'Raspberry Pi unauffällig' in page
    js = (ROOT / 'static/status_v2.js').read_text(encoding='utf-8')
    assert 'Seit Systemstart:' in js
    assert 'throttleNotes.join' in js
    assert 'throttling_stale' in js
    assert 'setDot(rf,p.resources?.tone)' in js
    css = (ROOT / 'static/status_v2.css').read_text(encoding='utf-8')
    assert '[data-lower="resources"] .zec-card-footer .zec-status-dot.ok' in css


def test_stale_current_flag_is_labeled_as_last_known_not_current():
    result = web_ui._resource_health_view(make_metrics(raw='0x50005', age=40))
    assert result['tone'] == 'warn'
    assert result['throttling_stale'] is True
    assert result['throttling_fresh'] is False
