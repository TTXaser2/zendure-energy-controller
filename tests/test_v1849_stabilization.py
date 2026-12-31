# SPDX-License-Identifier: AGPL-3.0-or-later
"""Neutral standby after interrupted 18.4.7. No physical device or service."""
from unittest.mock import patch
import pytest
from tools import evaluate_installation_readiness as gate
from tools import hotfix_update as resume
from tests.test_v18_3_degraded_telemetry_deployment import observations


def standby(old=False):
    """Field signature. Owner, report sequence and timing are synthetic."""
    r, s = observations()
    version = '18.4.7' if old else gate.EXPECTED_VERSION
    build = resume.SOURCES[version][0] if old else gate.EXPECTED_BUILD_ID
    r.update(version=version, build_id=build, protection={'command_transport': 'HTTP', 'http_write_authorized': False, 'mqtt_write_path_available': False},
             failed_checks=['command_state', 'command_readback', 'command_guards'])
    r['instance_owner']['build_id'] = build
    c = r['checks']
    c['controller']['mode'] = 'STOP_HOLD'
    c['zendure_soc'].update(soc_percent=43, age_seconds=4)
    c['zendure_power_telemetry']['age_seconds'] = 4
    c['command_state'].update(smart_mode=0, ok=False)
    c['command_readback'].update(desired_sequence_id=3, matches_desired=False,
                                 mismatch_fields='SMART_MODE', ok=False)
    c['command_guards'].update(unresolved_write=False, continuity_arm_failed=False)
    s.update(controller_build_id=build, instance_owner_build_id=build, current_mode='STOP_HOLD',
             command_transport='HTTP', loop_counter=33, zendure_command_smart_mode=0,
             command_desired_sequence_id=3, command_desired_smart_mode=1,
             command_desired_ac_mode='Output mode', command_readback_matches_desired=False,
             command_readback_mismatch_fields='SMART_MODE', command_unresolved_write=None,
             command_continuity_arm_failed=False, zendure_local_api_identity_status='MATCHED',
             zendure_local_api_snapshot_valid=True, zendure_local_api_snapshot_stale=False,
             zendure_local_api_last_success_age_s=4.27, zendure_local_api_consecutive_errors=0,
             zendure_local_api_success_sequence=7, actual_zendure_power_age_s=4,
             smart_activation_pending=False, http_report_issue='')
    return r, s


def test_resume_real_previous_observer():
    r, s = standby(True)
    health = dict(status='ok', alive=True, version=r['version'], build_id=r['build_id'],
                  instance_owner=r['instance_owner'])
    with patch.object(resume, 'local_json', side_effect=lambda port, url: {
            '/ready': r, '/status': s, '/health': health}[url]):
        assert resume.observe_previous(4242, True)[0] == 'NEUTRAL_STANDBY'
    assert r['ready'] is False


def test_after_update_same_signature():
    r, s = standby()
    assert gate.classify(r, status_payload=s)[0] == 'REJECT'
    assert gate.classify(r, allow_degraded_telemetry=True, status_payload=s)[0] == 'NEUTRAL_STANDBY'
    assert not r['ready']


@pytest.mark.parametrize('key,value', [
    ('current_mode', 'AUTO'), ('command_transport', 'MQTT'),
    ('command_unresolved_write', {'id': 42}), ('command_continuity_arm_failed', True),
    ('command_desired_signed_target_w', -400), ('command_desired_output_limit_w', 400),
    ('zendure_system_signed_power', -1), ('zendure_command_input_limit_w', 1),
    ('zendure_local_api_identity_status', 'UNKNOWN'), ('zendure_local_api_snapshot_valid', False),
    ('zendure_local_api_last_success_age_s', 99), ('command_readback_mismatch_fields', 'AC_MODE'),
    ('command_late_effect_guard_active', True), ('command_not_effective_active', True),
    ('actual_zendure_power_valid', False), ('zendure_local_api_success_sequence', None),
    ('command_uncertain_mqtt_active', True), ('command_desired_sequence_id', 4),
    ('instance_owner_pid', 100), ('command_desired_smart_mode', 0)])
def test_bad_neutral_proof(key, value):
    r, s = standby()
    s[key] = value
    assert gate.classify(r, allow_degraded_telemetry=True, status_payload=s)[0] == 'REJECT'


def test_real_stop_activation_night_return():
    from tests import test_v1848_command_path as lab
    from web_ui import build_ready_payload
    from settings_model import command_diagnostics
    case = lab.CommandPath()
    case.setUp()
    try:
        case.device.update(smartMode=0, electricLevel=43)
        case.s.mqtt_connected = False
        for t in range(112, 130, 3):
            case.cycle(t, stop=True)
            with lab.clock(t):
                s = case.s.snapshot()
                r = build_ready_payload(case.cfg, case.s.readiness_snapshot())
            # Simulate the web wrapper and process owner only.
            s.update(controller_build_id=r['build_id'], instance_owner_pid=4242,
                     instance_owner_build_id=r['build_id'], instance_owner_since_utc='2026-12-01T10:00:00Z')
            r['instance_owner'].update(pid=4242, build_id=r['build_id'], since_utc=s['instance_owner_since_utc'])
            r['settings_runtime'] = standby()[0]['settings_runtime']
            assert r['ready'] is False and not r['protection']['http_write_authorized']
            assert gate.classify(r, allow_degraded_telemetry=True, status_payload=s)[0] == 'NEUTRAL_STANDBY'
            s.update(http_command_status='PRECHECK_FAILED_ValueError')
            assert 'STOP/HOLD' in command_diagnostics(s)['issue']
            assert case.posts == []
        for t in (130, 133, 136):
            case.cycle(t)
            assert case.posts == [{'smartMode': 1}]
        case.cycle(139)
        assert case.posts == [{'smartMode': 1}, {'outputLimit': 400}]
        assert not case.s.command_effect_confirmed
        case.device['outputHomePower'] = 400
        case.cycle(142)
        assert case.s.command_lifecycle_state == 'ACTIVE_EFFECTIVE'
        case.cycle(145, stop=True)
        assert case.posts[2:] == [{'inputLimit': 0}, {'outputLimit': 0}]
        case.device['outputHomePower'] = 0
        for t in (148, 151, 154):
            case.cycle(t, stop=True)
        with lab.clock(154):
            assert case.s.snapshot()['zendure_system_signed_power'] == 0
        assert len(case.posts) == 4
    finally:
        case.doCleanups()


@pytest.mark.parametrize("age,expected", [(5, "NEUTRAL_STANDBY"), (5.01, "WAIT_REPORT"),
                                           (8, "WAIT_REPORT"), (8.01, "REJECT")])
def test_report_age_boundaries(age, expected):
    r, s = standby()
    s["zendure_local_api_last_success_age_s"] = age
    assert gate.classify(r, allow_degraded_telemetry=True, status_payload=s)[0] == expected


@pytest.mark.parametrize("fault", ["cached", "reversed", "owner", "power", "guard", "timeout", None])
def test_reread_requires_a_newer_safe_report(fault):
    r, s = standby()
    s["zendure_local_api_last_success_age_s"] = 5.3
    r2, s2 = standby()
    s2["zendure_local_api_success_sequence"] = {"cached": 7, "reversed": 6}.get(fault, 8)
    if fault == "owner":
        r2["instance_owner"]["pid"] = s2["instance_owner_pid"] = 2323
    if fault == "power":
        s2["zendure_system_signed_power"] = -400
    if fault == "guard":
        r2["protection"]["http_write_authorized"] = True
    pairs = iter([(r, s)] * 4 if fault == "timeout" else [(r, s), (r2, s2)])
    with patch.object(gate.time, "sleep") as pause:
        result = gate.observe_neutral(lambda: next(pairs), identity=(r["version"], r["build_id"]), allow=True)
    assert result[0] == ("NEUTRAL_STANDBY" if fault is None else "REJECT")
    assert pause.call_count == (3 if fault == "timeout" else 1)
