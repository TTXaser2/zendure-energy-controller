# SPDX-License-Identifier: AGPL-3.0-or-later
"""C32: recovery guidance is conditional, evidence-based and non-authorizing."""
from settings_registry import SETTINGS_BY_KEY
from tests.test_v18_3_wp2_mqtt_recovery_ui import view
from tests.test_v18_3_wp2_mqtt_stable_recovery import ready, full
from status_page_v2 import render_status_page_v2
import pytest

@pytest.mark.parametrize('status',['ZENDURE_MQTT_RETAINED_ONLY','ZENDURE_MQTT_AFTER_BROKER_RESTART_NO_LIVE_UPDATES'])
@pytest.mark.parametrize('connected',[True,False])
def test_manual_app_action_is_optional_not_a_resync_promise(status,connected):
    p=view(ready(),0,zendure_mqtt_overall_status=status,mqtt_connected=connected)
    warning=p['zendure']['command_warning']
    assert 'Zendure-App' in warning
    assert 'falls MQTT vorgesehen ist' in warning
    assert 'Ursache nicht belegt' in warning
    assert 'keine bestätigte Kommandowirkung' in warning
    assert 'synchronisiert den aktiven Sollwert' not in warning
    if not connected: assert 'Brokerverbindung prüfen' in warning
    assert any('Zendure-MQTT-Telemetrie' in w for w in p['system']['warnings'])
    html=render_status_page_v2({'UI_MODE':'standard'},p,analysis_available=True,analysis_port=8081)
    assert 'Ursache nicht belegt' in html


def test_partial_and_total_stale_connected_show_contextual_warning():
    for status in ['ZENDURE_MQTT_PARTIAL_STALE','ZENDURE_MQTT_STALE']:
        p=view(ready(),0,zendure_mqtt_overall_status=status,mqtt_connected=True)
        assert 'Zendure-App' in p['zendure']['command_warning']
        assert 'Ursache nicht belegt' in p['zendure']['command_warning']


def test_actual_setting_help_distinguishes_reception_stability_and_effect():
    grace=SETTINGS_BY_KEY['ZENDURE_MQTT_AFTER_RESTART_GRACE_SECONDS'].help
    stale=SETTINGS_BY_KEY['ZENDURE_MQTT_CRITICAL_GROUP_STALE_SECONDS'].help
    assert 'keine Ursachenfeststellung' in grace.short_help
    assert 'Warnungen verschwinden automatisch' not in stale.short_help
    assert 'mindestens zwei' in stale.extended_help
    assert 'Kommandowirkung' in stale.extended_help
