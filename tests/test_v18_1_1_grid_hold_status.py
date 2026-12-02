"""V18.1.1 grid color stability and truth-preserving HOLD wording."""
from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest
from tests import test_operation_priority  # MQTT test stub before importing the UI.
import web_ui
from state import ControllerState

ROOT = Path(__file__).resolve().parents[1]


def payload(power, age=0.5, valid=True, mode='HOLD', limiters=(), reason='DEADBAND'):
    state = ControllerState().snapshot()
    state.update({
        'current_mode': mode,
        'raw_grid_power': power,
        'grid_power_valid': valid,
        'grid_power_age_seconds': age,
        'zendure_target_signed_power': 0,
        'target_final_reason': reason,
        'control_reason': reason,
        'active_limiters': list(limiters),
    })
    metrics = {'throttling': {'available': True, 'current': [], 'historic': []}, 'temperature_c': 42, 'ram_used_percent': 22}
    with patch('web_ui.get_system_metrics', return_value=metrics), patch('web_ui.replay_service_available', return_value=True):
        return web_ui.build_status_view_payload({'INTERVAL_SECONDS': 3, 'MEASUREMENT_DB_ENABLED': False, 'ZENDURE_LOCAL_API_ENABLED': False}, state, events=[])


@pytest.mark.parametrize('power,tone,status', [
    (-1200, 'ok', 'Einspeisung / Export'),
    (-51, 'ok', 'Einspeisung / Export'),
    (-50, 'neutral', 'ausgeglichen'),
    (0, 'neutral', 'ausgeglichen'),
    (+50, 'neutral', 'ausgeglichen'),
    (+51, 'warn', 'Bezug aus Netz'),
    (+499, 'warn', 'Bezug aus Netz'),
    (+500, 'warn', 'Bezug aus Netz'),
    (+585, 'warn', 'Bezug aus Netz'),
    (+1200, 'warn', 'Bezug aus Netz'),
])
def test_grid_direction_color_has_no_red_high_import_mode(power, tone, status):
    view = payload(power)['grid']
    assert view['tone'] == tone
    assert view['status'] == status
    assert view['source_tone'] == 'ok'  # Healthy source independent of magnitude.


def test_structural_source_status_depends_on_freshness_not_import_magnitude():
    for power in (-1000, 0, 585):
        assert payload(power, age=1)['grid']['source_tone'] == 'ok'
        assert payload(power, age=9)['grid']['source_tone'] == 'warn'
        assert payload(power, valid=False)['grid']['source_tone'] == 'unknown'
        assert payload(power, valid=False)['grid']['tone'] == 'unknown'


@pytest.mark.parametrize('case,expected', [
    ({'active_limiters': ['MIN_SOC']}, 'SoC-Untergrenze erreicht'),
    ({'active_limiters': ['BATTERY_CARE_RESERVE']}, 'Battery-Care-Schutzreserve aktiv'),
    ({'active_limiters': ['NIGHT_RESERVE_SOC']}, 'Nachtreserve erreicht'),
    ({'active_limiters': ['SOC_STALE']}, 'Messwerte nicht aktuell'),
    ({'active_limiters': ['GRID_STALE']}, 'Messwerte nicht aktuell'),
    ({'active_limiters': ['MAX_SOC']}, 'SoC-Obergrenze erreicht'),
    ({'active_limiters': ['CROSS_CHARGE_BLOCKED']}, 'Batterie-zu-Batterie-Umladung wird begrenzt'),
    ({'active_limiters': ['COMMAND_NOT_EFFECTIVE']}, 'Gerätekommando wird überprüft'),
])
def test_hold_prioritizes_current_limiters_over_sticky_deadband(case, expected):
    state={'current_mode': 'HOLD','zendure_target_signed_power':0,'control_reason':'DEADBAND',
           'grid_power_valid':True,'raw_grid_power':585,'grid_power_age_seconds':0.1}
    state.update(case)
    assert web_ui._reason_public_text(state)==expected
    assert web_ui._mode_public_text('HOLD',0,state)!='Zielbereich erreicht'


def test_real_field_contradiction_is_removed_without_changing_hold_mode():
    view = payload(585, mode='HOLD', limiters=['MIN_SOC'], reason='DEADBAND')['mode']
    assert view['mode']=='HOLD'
    assert view['target']=='0 W neutral'
    assert view['reason']=='SoC-Untergrenze erreicht'
    assert view['text']=='Sollwert neutral'


def test_no_unproven_zero_grid_claim_for_sticky_reason_or_stale_grid():
    for power,age,valid in ((585,1,True),(0,25,True),(0,1,False)):
        data={'current_mode':'HOLD','control_reason':'DEADBAND',
              'grid_power_valid':valid, 'grid_power_age_seconds':age,
              'raw_grid_power':power, 'active_limiters':[],
              'zendure_target_signed_power':0}
        assert web_ui._reason_public_text(data)=='Sollwert 0 W · kein eindeutiger Begrenzungsgrund'
        assert web_ui._mode_public_text('HOLD',0,data)=='Sollwert neutral'


def test_verified_neutral_claim_requires_fresh_bounded_measurement_and_deadband():
    base={'current_mode':'HOLD','control_reason':'DEADBAND','grid_power_valid':True,
          'grid_power_age_seconds':1, 'raw_grid_power':20, 'active_limiters':['DEADBAND'],
          'zendure_target_signed_power':0}
    assert web_ui._reason_public_text(base)=='Netzleistung im Zielbereich'
    assert web_ui._mode_public_text('HOLD',0,base)=='Zielbereich erreicht'
    base['active_limiters'] = []
    base['control_reason'] = 'Unbestimmte Entscheidung'
    assert web_ui._reason_public_text(base)=='Sollwert 0 W · kein eindeutiger Begrenzungsgrund'


def test_manual_stop_and_other_modes_unaffected():
    assert web_ui._reason_public_text({'current_mode':'STOP_HOLD'})=='Manueller Stopp – Zendure bleibt neutral'
    assert web_ui._reason_public_text({'current_mode':'DISCHARGE','command_desired_intent':'DISCHARGE'})=='Netzbezug wird reduziert'
    assert web_ui._mode_public_text('SAFE_STATE',0)=='Schutzmodus aktiv'


def test_js_shared_direction_and_live_overrides_structural_without_extra_polling():
    js=(ROOT/'static/status_v2.js').read_text()
    css=(ROOT/'static/status_v2.css').read_text()
    assert "function gridDirection(power)" in js
    assert "function setGridAppearance(power)" in js
    assert "if(!lastLiveStatus)" in js
    assert "setGridAppearance(p.grid?.valid===false?null:p.grid?.value_raw)" in js
    assert "setGridAppearance(power)" in js
    assert "record.fresh?'ok':(record.valid?'warn':'unknown')" in js
    assert "gridDirectionText(power)" in js
    assert ".is-neutral{color:var(--zec-text)}" in css
    assert ".zec-grid-value.is-import-high{color:var(--zec-red)}" in css  # old CSS class inert, must not be used
    assert "gv.classList.toggle('is-import-high'" not in js
    assert "el.classList.remove('is-import-high')" in js
    assert "3000" in js and "1000" in js
