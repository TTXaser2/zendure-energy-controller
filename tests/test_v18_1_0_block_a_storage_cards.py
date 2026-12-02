"""V18.1.0 Block A: read-only K01-K07 storage-card differential contracts."""
from __future__ import annotations

from pathlib import Path
import time

import pytest

from live_status import build_live_status
from state import ControllerState
from status_page_v2 import render_status_page_v2
from web_ui import _power_meter_view, _remaining_energy_pair, _status_unit_state, build_status_view_payload

ROOT = Path(__file__).resolve().parents[1]


def _cfg(**overrides):
    data = {
        'MAX_SOC_PERCENT': 99, 'MIN_SOC_PERCENT': 10,
        'ZENDURE_BATTERY_CAPACITY_WH': 5000,
        'MAX_CHARGE_POWER_W': 2400, 'MAX_DISCHARGE_POWER_W': 2400,
        'SECOND_BATTERY_INTEGRATION_ENABLED': True,
        'SECOND_BATTERY_SOURCE_PROFILE': 'modbus_template',
        'SECOND_BATTERY_DISPLAY_NAME': 'SMA Sunny Island',
        'SECOND_BATTERY_CAPACITY_WH': 13000,
        'SECOND_BATTERY_DISPLAY_MAX_SOC_PERCENT': 100,
        'SECOND_BATTERY_MAX_CHARGE_POWER_W': 2300,
        'SECOND_BATTERY_MAX_DISCHARGE_POWER_W': 2600,
    }
    data.update(overrides)
    return data


def _snap(**overrides):
    data = {
        'battery_soc': 50, 'actual_zendure_system_signed_power': 0,
        'current_mode': 'HOLD', 'target_final_w': 0,
        'soc_valid': True, 'soc_fresh': True, 'last_soc_update_age_seconds': 1,
        'sma_battery_soc': 60, 'sma_battery_display_power': 0,
        'second_battery_data_valid': True, 'second_battery_data_fresh': True,
        'second_battery_data_age_seconds': 1,
        'primary_storage_current_discharge_floor_supported': True,
        'primary_storage_current_discharge_floor_soc_percent': 20,
        'primary_storage_current_discharge_floor_valid': True,
        'primary_storage_current_discharge_floor_fresh': True,
    }
    data.update(overrides)
    return data


def test_two_energy_headrooms_are_always_in_standard_and_expert_cards():
    for mode in ('standard', 'expert'):
        cfg = _cfg(UI_MODE=mode)
        status = build_status_view_payload(cfg, _snap())
        z, p = status['zendure'], status['primary']
        assert z['remaining_pair']['charge']['text'] == '49 % · 2,45 kWh'
        assert z['remaining_pair']['discharge']['text'] == '40 % · 2,00 kWh'
        assert p['remaining_pair']['charge']['text'] == '40 % · 5,20 kWh'
        assert p['remaining_pair']['discharge']['text'] == '40 % · 5,20 kWh'
        html = render_status_page_v2(cfg, status, analysis_available=False, analysis_port=8081)
        for key in ('primary', 'zendure'):
            assert f'data-zec-row="{key}.remaining.charge"' in html
            assert f'data-zec-row="{key}.remaining.discharge"' in html
        assert html.count('>Noch ladbar<') == 2
        assert html.count('>Noch entladbar<') == 2
        assert 'SOC-Daten fehlen' not in html


def test_known_percentages_survive_missing_capacity_without_false_kwh():
    pair = _remaining_energy_pair(soc_percent=25, capacity_kwh=None,
        min_soc_percent=20, max_soc_percent=95)
    assert pair['charge'] == {'percent_points': 70, 'kwh': None, 'text': '70 % · —'}
    assert pair['discharge'] == {'percent_points': 5, 'kwh': None, 'text': '5 % · —'}
    pair = _remaining_energy_pair(soc_percent=25, capacity_kwh=0,
        min_soc_percent=None, max_soc_percent=95)
    assert pair['charge']['text'] == '70 % · —' and pair['discharge']['text'] == '—'


@pytest.mark.parametrize('soc,valid', [(None,False), (float('nan'),False),(-1,False),(101,False),(0,True),(100,True)])
def test_null_and_out_of_range_soc_are_not_fake_zero(soc,valid):
    pair = _remaining_energy_pair(soc_percent=soc, capacity_kwh=5,
        min_soc_percent=10, max_soc_percent=99)
    assert (pair['charge']['text'] != '—') is valid
    assert (pair['discharge']['text'] != '—') is valid


@pytest.mark.parametrize('power,direction,percent_visible', [
    (None,'neutral',False),(0,'neutral',True),(29.6,'neutral',True),(30.4,'neutral',True),
    (30.6,'charge',True),(-30.4,'neutral',True),(-30.6,'discharge',True),
    (1500,'charge',True),(-1500,'discharge',True),
])
def test_meter_uses_rounded_ui_neutral_zone_not_controller_deadband(power,direction,percent_visible):
    meter = _power_meter_view(signed_power_w=power,max_charge_w=2400,max_discharge_w=2400)
    assert meter['direction'] == direction
    assert meter['visible'] is True  # track remains visible even with stale power
    assert (meter['power_w'] is not None) is percent_visible
    assert (meter['percent'] == 0) is (direction == 'neutral')


def test_normal_states_require_true_100_percent_and_zero_actual():
    cfg = _cfg()
    assert _status_unit_state(0,0,100,cfg) == 'voll'
    assert _status_unit_state(0,0,99,cfg) == 'Max-SoC erreicht'
    assert _status_unit_state(20,0,100,cfg) == 'nahe neutral'
    assert _status_unit_state(31,0,100,cfg) == 'lädt'
    assert _status_unit_state(-31,0,100,cfg) == 'entlädt'
    assert _status_unit_state(0,0,0,cfg) == 'Min-SOC erreicht'
    assert _status_unit_state(0,200,99,cfg) == 'hält / Ladeziel noch nicht wirksam'
    assert _status_unit_state(None,0,99,cfg) == 'nicht verfügbar'
    p = build_status_view_payload(_cfg(SECOND_BATTERY_DISPLAY_MAX_SOC_PERCENT=80),
                                  _snap(sma_battery_soc=80))['primary']
    assert p['status'] == 'neutral'
    assert p['soc_max_percent'] == 80


def test_stale_soc_is_unknown_without_erasing_independent_power():
    z = build_status_view_payload(_cfg(),_snap(soc_fresh=False))['zendure']
    assert z['soc'] is None and z['remaining_pair']['charge']['text'] == '—'
    assert z['actual_raw'] == 0
    p = build_status_view_payload(_cfg(),_snap(second_battery_data_fresh=False))['primary']
    assert p['soc'] is None and p['soc_valid'] is False
    assert p['status'] == 'nicht aktuell'
    assert p['remaining_pair']['charge']['text'] == '—'


def test_independent_live_soc_can_be_current_without_power():
    s = ControllerState()
    with s.lock:
        s.sma_battery_power = None
        s.sma_battery_soc = 0
        s.last_sma_battery_update_epoch = time.time()
        s.primary_storage_source_profile = 'modbus_template'
    d = build_live_status(_cfg(),s)['primary']
    assert d['power_w'] is None and not d['fresh']
    assert d['soc_percent'] == 0 and d['soc_fresh']
    assert d['valid']


def test_stale_power_preserves_current_soc_zendure():
    s=ControllerState()
    with s.lock:
        s.actual_zendure_system_signed_power = 900
        s.last_zendure_power_update_epoch = time.time()-60
        s.battery_soc = 0
        s.last_soc_update_epoch = time.time()
    d=build_live_status(_cfg(),s)['zendure']
    assert d['power_w'] is None and not d['fresh']
    assert d['soc_percent'] == 0 and d['soc_fresh']


def test_live_channel_is_read_only_and_frontend_keeps_both_cadences():
    js=(ROOT/'static/status_v2.js').read_text()
    live=(ROOT/'live_status.py').read_text()
    assert "apiUrl('/status-view-data'),3000" in js
    assert "apiUrl('/status-live-data'),1000" in js
    assert 'seq<liveSequence' in js and 'seq<statusSequence' in js
    assert 'liveSequence>=seq' in js
    assert 'record.soc_fresh?record.soc_percent:null' in js
    assert 'renderRemainingPair(key' in js
    assert '.publish(' not in live and '.poll(' not in live
    assert 'controller_logic' not in live


def test_both_power_bars_left_to_right_and_neutral_track_preserved():
    css=(ROOT/'static/status_v2.css').read_text()
    assert '.zec-power-meter.is-discharge .zec-power-meter-track{justify-content:flex-start}' in css
    assert '.zec-power-meter.is-neutral .zec-power-meter-track i' in css
    assert 'var(--power-fill,0%)' in css
    assert '.zec-remaining-pair' in css


def test_two_zendure_topology_keeps_aggregate_power_track_and_both_headrooms():
    # Multi-unit representation is read-only; all three system summaries must
    # remain visible without inventing individual devices' energy headroom.
    from tools.status_preview_scenarios import build_preview_status_payload
    payload=build_preview_status_payload('dual_zendure_primary',now_epoch=1_000_000)
    html=render_status_page_v2({},payload,analysis_available=False,analysis_port=8090)
    assert 'data-ring="zendure_unit_1"' in html
    assert 'data-ring="zendure_unit_2"' in html
    assert 'data-zec-row="zendure.power_meter"' in html
    assert 'data-zec-row="zendure.remaining.charge"' in html
    assert 'data-zec-row="zendure.remaining.discharge"' in html
    assert html.count('data-zec-row="zendure.remaining.charge"')==1
    assert 'aria-label="Zendure-Systemleistung und Restkapazitäten"' in html


def test_dual_zendure_weighted_soc_is_not_replaced_by_single_live_soc():
    js=(ROOT/'static/status_v2.js').read_text()
    assert "if(unitCount<=1){\n          text('zendure.system_soc_text'" in js
    assert 'Dual-unit rings remain source-specific' not in js
