# SPDX-License-Identifier: AGPL-3.0-or-later
"""P0-C readiness and diagnostic consumers, no new authority or device access."""
import json
from dataclasses import asdict
from contextlib import closing
from fastapi.testclient import TestClient
from config_manager import ConfigManager, DEFAULT_CONFIG
from state import ControllerState
from tests.test_p0_protection_execution import demand, assess
from web_ui import build_ready_payload, create_app
from tools.regular_field_acceptance import _record_protection_attention
from tools.evaluate_installation_readiness import classify
from tools.zec_support_bundle import project_resync_status


def test_ready_separates_last_completed_cycle_and_write_path(tmp_path):
    config_path = tmp_path/'config.json'
    config_path.write_text(json.dumps(dict(DEFAULT_CONFIG, SHELLY_IP='', GRID_METER_SOURCE='sma_energy_meter_udp',
        OPERATIONAL_EVENTS_DB_PATH=str(tmp_path/'journal.sqlite3'), MEASUREMENT_LOG_DIR=str(tmp_path/'logs'))))
    cfg = ConfigManager(str(config_path)); cfg.load()
    state = ControllerState()
    state.protection_demand_observation = demand()
    state.protection_execution_observation = assess(state.protection_demand_observation, common_blocker='MQTT_DISCONNECTED', observed_ac_signed_w=250)
    state.loop_counter = 7
    # Do not enter FastAPI lifespan: no live sampler or journal worker.
    with closing(TestClient(create_app(cfg, state))) as client:
        body = client.get('/ready').json()
        assert body['readiness_scope'] == 'RUNTIME_PREREQUISITES_ONLY'
        assert body['ready'] is False
        assert body['protection']['goal_status'] == 'NOT_EVALUABLE'
        assert body['protection']['mqtt_write_path_available'] is False
        assert body['protection']['http_write_authorized'] is False
        obs = body['protection']['observation']
        assert obs['scope'] == 'RECORDED_COMPLETED_CYCLE'
        assert obs['age_cycles'] == 0
        assert obs['critical_care']['reason'] == 'MQTT_DISCONNECTED'
        assert obs['critical_care']['attention_required'] is True
        assert obs['observed_ac_signed_w'] == 250
        assert classify(body)[0] == 'REJECT'
        state.loop_counter = 8
        assert client.get('/ready').json()['protection']['observation']['age_cycles'] == 1
        state.loop_counter = 9
        state.protection_incident_persistence = 'DEGRADED'
        protection = client.get('/ready').json()['protection']
        assert protection['observation'] is None
        assert protection['persistence'] == 'DEGRADED'


def test_unknown_and_observed_flow_never_promote_readiness_or_goal():
    state = ControllerState()
    prior = build_ready_payload({}, state.readiness_snapshot())
    state.protection_execution_observation = assess(demand(), observed_ac_signed_w=250)
    state.loop_counter = 7
    now = build_ready_payload({}, state.readiness_snapshot())
    assert now['ready'] == prior['ready']
    assert now['checks'] == prior['checks']
    assert now['proof_revision'] == prior['proof_revision']
    assert now['protection']['observation']['critical_care']['status'] == 'AC_FLOW_OBSERVED'
    assert now['protection']['goal_status'] == 'NOT_EVALUABLE'
    assert prior['protection']['observation'] is None


def test_field_attention_is_warn_not_physical_pass():
    state = ControllerState(); state.loop_counter = 7
    state.protection_execution_observation = assess(demand('STOP_HOLD'))
    checks = []
    ready = build_ready_payload({}, state.readiness_snapshot())
    _record_protection_attention(checks, ready)
    assert checks[0]['status'] == 'WARN'
    assert checks[0]['evidence']['goal_verification'] == 'NOT_EVALUABLE'
    checks.clear()
    _record_protection_attention(checks, {})
    assert not checks
    state.protection_execution_observation = None
    state.protection_incident_persistence = 'DEGRADED'
    _record_protection_attention(checks, build_ready_payload({}, state.readiness_snapshot()))
    assert checks[0]['status'] == 'WARN'


def test_trace_preserves_demand_and_assessment_but_not_receipt():
    d=demand('FIXED_CHARGE')
    raw=asdict(d); raw['soc_sample_id']='PRIVATE_RECEIPT'
    result=asdict(assess(d, observed_ac_signed_w=0))
    row=project_resync_status({'protection_demand_observation':raw,'protection_execution_observation':result,
                               'protection_incident_persistence':'DEGRADED','loop_counter':7})
    assert row['protection_demand_observation']['manual_requested_signed_w'] == raw['manual_requested_signed_w']
    assert row['protection_execution_observation']['observed_ac_signed_w'] == 0
    assert row['protection_incident_persistence'] == 'DEGRADED'
    assert 'PRIVATE_RECEIPT' not in json.dumps(row)
    legacy=project_resync_status({})
    assert legacy['protection_execution_observation'] is None and legacy['protection_demand_observation'] is None


def test_rendered_settings_help_preserves_read_only_hybrid_contract():
    from settings_registry import SETTINGS_BY_KEY
    text = SETTINGS_BY_KEY['ZENDURE_LOCAL_API_USE_FOR_TELEMETRY'].help.extended_help
    assert 'Der Schreibkanal wird beim Start festgelegt' in text and 'vor dem Senden' in text
    assert 'MQTT bleibt erforderlich, wenn andere genutzte Messquellen' in text
    freshness = SETTINGS_BY_KEY['ZENDURE_COMMAND_STATE_FRESH_SECONDS'].help.extended_help
    assert 'unklaren früheren Schreibversuch nicht frei' in freshness
