"""Field regression: explicit opt-in, neutral HTTP evidence, stable install and report binding."""
import copy
import json
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

import pytest
from tools import evaluate_installation_readiness as evaluator
from tools import regular_field_acceptance as field

ROOT = Path(__file__).resolve().parents[1]
BUILD = evaluator.EXPECTED_BUILD_ID
VERSION = evaluator.EXPECTED_VERSION


def observations():
    # Synthetic, minimized version of the 01.12 field signature. No device ID,
    # network address, credentials or other real installation identity.
    checks = {
        'mqtt': {'ok': True, 'connected': True},
        'grid_measurement': {'ok': True},
        'cross_charge_second_battery': {'ok': True},
        'zendure_soc': {'ok': True, 'source': 'Lokale API', 'age_seconds': 1, 'timeout_seconds': 180, 'soc_percent': 16},
        'zendure_power_telemetry': {'ok': True, 'source': 'Lokale API', 'age_seconds': 1},
        'command_path': {'ok': True, 'available': True, 'fresh': True, 'valid': True},
        'command_state': {'ok': True, 'source': 'Lokale API', 'complete': True, 'static_invariant_ok': True, 'smart_mode': 1, 'ac_mode': 'Output mode', 'input_limit_w': 0, 'output_limit_w': 0},
        'command_readback': {'ok': True, 'desired_sequence_id': 2, 'matches_desired': True, 'mismatch_fields': 'NONE'},
        'command_guards': {'ok': False, 'uncertain_mqtt_active': False, 'not_effective_active': False, 'late_effect_guard_active': False, 'lifecycle_state': 'TELEMETRY_UNCERTAIN', 'effect_category': 'COMMAND_TELEMETRY_UNCERTAIN'},
        'controller': {'ok': True, 'mode': 'HOLD', 'consecutive_errors': 0},
    }
    ready = {'version': VERSION, 'build_id': BUILD, 'status': 'degraded', 'ready': False,
             'checks': checks, 'failed_checks': ['command_guards'],
             'settings_runtime': {'startup_mode': 'NORMAL', 'config_health': 'valid', 'pending_restart': False},
             'instance_owner': {'active': True, 'build_id': BUILD, 'pid': 4242, 'since_utc': '2026-12-01T10:00:00Z'},
             'proof_revision': 'a'*64, 'proof_counters': {'safe_state_counter': 1, 'command_resync_count': 0, 'late_guard_activation_count': 0}}
    status = {'instance_owner_active': True, 'instance_owner_pid': 4242,
              'instance_owner_build_id': BUILD, 'instance_owner_since_utc': '2026-12-01T10:00:00Z',
              'command_desired_sequence_id': 2, 'command_desired_input_limit_w': 0,
              'command_desired_output_limit_w': 0, 'command_desired_signed_target_w': 0,
              'safe_state_counter': 1, 'command_resync_count': 0, 'command_late_effect_guard_activation_count': 0,
              'command_uncertain_mqtt_active': False, 'command_not_effective_active': False, 'command_late_effect_guard_active': False,
              'consecutive_errors': 0, 'zendure_command_state_complete': True,
              'zendure_command_smart_mode': 1, 'zendure_command_ac_mode': 'Output mode',
              'zendure_command_input_limit_w': 0, 'zendure_command_output_limit_w': 0,
              'actual_zendure_power_age_s': 1, 'last_soc_update_age_seconds': 1,
              'zendure_mqtt_live_confirmed': False, 'mqtt_connected': True,
              'zendure_mqtt_overall_status': 'ZENDURE_MQTT_AFTER_BROKER_RESTART_NO_LIVE_UPDATES',
              'zendure_mqtt_missing_critical_groups': 'headunit_power,soc', 'zendure_mqtt_stale_critical_groups': '',
              'current_mode': 'HOLD', 'command_lifecycle_state': 'TELEMETRY_UNCERTAIN',
              'command_effect_state_category': 'COMMAND_TELEMETRY_UNCERTAIN',
              'command_readback_matches_desired': True, 'command_readback_mismatch_fields': 'NONE',
              'actual_zendure_power_valid': True, 'soc_valid': True,
              'zendure_ac_source': 'Lokale API', 'zendure_soc_source': 'Lokale API', 'zendure_command_state_source': 'Lokale API',
              'zendure_target_signed_power': 0, 'zendure_system_signed_power': 0}
    return ready, status


def accept(ready, status, allow=True):
    return evaluator.classify(ready, allow_degraded_telemetry=allow, status_payload=status)


def test_exact_field_signature_requires_opt_in_and_does_not_mutate():
    r,s=observations(); original=copy.deepcopy((r,s))
    assert accept(r,s,False)==('REJECT','UNSAFE_COMMAND_LIFECYCLE')
    assert accept(r,None)[0]=='REJECT'
    assert accept(r,s)==('DEGRADED_TELEMETRY','HTTP_NEUTRAL_MQTT_UNCONFIRMED')
    assert (r,s)==original and r['ready'] is False


@pytest.mark.parametrize('storage', [None,'primary_storage_source','cross_charge_second_battery'])
def test_optional_storage_if_present_must_be_healthy(storage):
    r,s=observations(); del r['checks']['cross_charge_second_battery']
    if storage: r['checks'][storage]={'ok': True}
    assert accept(r,s)[0]=='DEGRADED_TELEMETRY'
    if storage:
        r['checks'][storage]['ok']=False
        assert accept(r,s)[0]=='REJECT'


@pytest.mark.parametrize('path,value', [
    ('version','wrong'), ('build_id','wrong'), ('failed_checks',['command_guards','grid_measurement']),
    ('status','safe_state'), ('checks.grid_measurement.ok',False), ('checks.cross_charge_second_battery.ok',False),
    ('checks.mqtt.connected',False), ('checks.command_path.valid',False), ('checks.zendure_soc.source','MQTT'),
    ('checks.zendure_soc.age_seconds',181), ('checks.zendure_soc.age_seconds',None),
    ('checks.zendure_power_telemetry.ok',False), ('checks.zendure_power_telemetry.age_seconds',float('nan')),
    ('checks.zendure_power_telemetry.source','MQTT'), ('checks.command_state.static_invariant_ok',False),
    ('checks.command_state.input_limit_w',100), ('checks.command_state.output_limit_w',False),
    ('checks.command_state.smart_mode',0), ('checks.command_state.complete',False),
    ('checks.command_readback.matches_desired',False), ('checks.command_readback.mismatch_fields','OUTPUT_LIMIT'),
    ('checks.command_readback.desired_sequence_id',0), ('checks.command_guards.uncertain_mqtt_active',True),
    ('checks.command_guards.not_effective_active',True), ('checks.command_guards.late_effect_guard_active',True),
    ('checks.command_guards.late_effect_guard_active',None), ('checks.command_guards.effect_category','OTHER'),
    ('checks.controller.mode','SAFE_STATE'), ('checks.controller.consecutive_errors',1),
    ('settings_runtime.pending_restart',True), ('settings_runtime.config_health','invalid'),
    ('instance_owner.active',False), ('instance_owner.build_id','wrong'), ('proof_revision',''),
    ('proof_counters.command_resync_count',1),
])
def test_reject_other_ready_failures(path,value):
    r,s=observations(); target=r; parts=path.split('.')
    for key in parts[:-1]: target=target[key]
    target[parts[-1]]=value
    assert accept(r,s)[0]=='REJECT'


@pytest.mark.parametrize('key,value', [
    ('instance_owner_pid',43), ('instance_owner_since_utc','different'), ('instance_owner_build_id','old'),
    ('command_desired_sequence_id',3), ('command_late_effect_guard_activation_count',1),
    ('command_late_effect_guard_active',True), ('command_uncertain_mqtt_active',None),
    ('zendure_mqtt_live_confirmed',True), ('zendure_mqtt_live_confirmed',None),
    ('zendure_mqtt_overall_status','ZENDURE_MQTT_OK'), ('zendure_mqtt_missing_critical_groups',''),
    ('current_mode','CHARGE'), ('command_lifecycle_state','RECOVERY_VERIFYING'),
    ('command_readback_matches_desired',False), ('zendure_command_state_complete',False),
    ('actual_zendure_power_valid',False), ('soc_valid',False), ('zendure_command_output_limit_w',4),
    ('command_desired_signed_target_w',4), ('zendure_system_signed_power',1),
    ('zendure_ac_source','MQTT'), ('last_soc_update_age_seconds',181),
])
def test_reject_inconsistent_status(key,value):
    r,s=observations(); s[key]=value
    assert accept(r,s)[0]=='REJECT'


def cli(tmp_path,r,s):
    a=tmp_path/'ready.json'; b=tmp_path/'status.json'; a.write_text(json.dumps(r)); b.write_text(json.dumps(s))
    p=subprocess.run([sys.executable,str(ROOT/'tools/evaluate_installation_readiness.py'),str(a),'--allow-degraded-telemetry','--status-json',str(b)],capture_output=True,text=True,timeout=5)
    assert p.returncode==0
    return p.stdout.strip()


def test_cli_streak_identity_changes_with_owner_or_sequence(tmp_path):
    r,s=observations(); first=cli(tmp_path,r,s)
    assert first.startswith('DEGRADED_TELEMETRY:HTTP_NEUTRAL_MQTT_UNCONFIRMED:')
    assert cli(tmp_path,r,s)==first
    r['checks']['command_readback']['desired_sequence_id']=3; s['command_desired_sequence_id']=3
    assert cli(tmp_path,r,s)!=first
    r['instance_owner']['pid']=4444; s['instance_owner_pid']=4444
    assert cli(tmp_path,r,s)!=first


@pytest.mark.parametrize('fault',[None,'package','source','target','format','status','install_mode','flag','acceptance','effect','result'])
def test_field_opt_in_bound_to_exact_successful_install_report(tmp_path,fault):
    report={'format':field.INSTALL_REPORT_FORMAT,'status':'ok','install_mode':'SUPPORTED_UPDATE',
            'source':field._expected_update_source(),'target':{'version':VERSION,'build_id':BUILD},'package_sha256':'a'*64,
            'allow_degraded_telemetry':True,'readiness_acceptance':'DEGRADED_TELEMETRY_ACCEPTED',
            'command_effect_verification':'NOT_EVALUABLE','installation_result':'PASS_WITH_WARNINGS'}
    key={'package':'package_sha256','source':'source','target':'target','format':'format','status':'status','install_mode':'install_mode','flag':'allow_degraded_telemetry','acceptance':'readiness_acceptance','effect':'command_effect_verification','result':'installation_result'}.get(fault)
    if key:report[key]='wrong'
    path=tmp_path/'install_report.json';path.write_text(json.dumps(report))
    assert field.degraded_telemetry_authorized(path,{'released_package_sha256':'a'*64},SimpleNamespace(version=VERSION,build_id=BUILD))==(fault is None)


@pytest.mark.parametrize('scenario,allowed,expected', [
    ('standby_gap',1,'NEUTRAL_STANDBY'),
    ('standby_frozen',1,None),
    ('stable',1,'DEGRADED_TELEMETRY_ACCEPTED'),
    ('stable',0,None),
    ('interrupted',1,None),
    ('changing_sequence',1,None),
    ('full_ready',0,'FULL_READY'),
])
def test_actual_installer_observation_loop(tmp_path,scenario,allowed,expected):
    """Execute the actual Bash loop, not a second implementation. Only I/O and time are fixtures."""
    import os
    script=(ROOT/'tools/install_zendure_controller.sh').read_text()
    start=script.index('  echo "Update-Abnahme ')
    end=script.index('  curl -fsS --connect-timeout 1 --max-time 20 "$BASE_URL/api/graph/v1/runtime"',start)
    r,s=observations()
    if scenario.startswith('standby_'):
        from tests.test_v1849_stabilization import standby
        r,s=standby()
    if scenario=='full_ready':
        r['ready']=True; r['status']='ready'; r['failed_checks']=[]
        r['checks']['command_guards'].update(ok=True,lifecycle_state='IDLE',effect_category='NONE')
    (tmp_path/'ready.json').write_text(json.dumps(r))
    (tmp_path/'status.json').write_text(json.dumps(s))
    r['checks']['command_readback']['desired_sequence_id']=3
    s['command_desired_sequence_id']=3
    (tmp_path/'ready2.json').write_text(json.dumps(r))
    (tmp_path/'status2.json').write_text(json.dumps(s))
    prefix=r'''set -euo pipefail
BASE_URL=http://fixture.invalid
SECONDS=0
N=0
# Stdlib-only evaluator; disable host-specific site initialization in this fixture.
python3() { "$FIXTURE_PYTHON" -S "$@"; }
curl() {
  case "${@: -1}" in
    */ready)
      N=$((N+1)); echo ready >> "$STAGE_BASE/calls"
      if [ "$SCENARIO" = changing_sequence ] && [ $((N % 2)) -eq 0 ]; then cat "$STAGE_BASE/ready2.json"; else cat "$STAGE_BASE/ready.json"; fi ;;
    */status)
      echo status >> "$STAGE_BASE/calls"
      if [ "$SCENARIO" = standby_gap ]; then
        age=3
        if [ $((N % 5)) -eq 0 ]; then age=5.5; fi
        sed -e "s/\"zendure_local_api_success_sequence\": 7/\"zendure_local_api_success_sequence\": $((7 + (N + 4) / 5))/" \
            -e "s/\"zendure_local_api_last_success_age_s\": 4.27/\"zendure_local_api_last_success_age_s\": $age/" "$STAGE_BASE/status.json"
        return
      fi
      if [ "$SCENARIO" = interrupted ] && [ $((N % 8)) -eq 0 ]; then return 22; fi
      if [ "$SCENARIO" = changing_sequence ] && [ $((N % 2)) -eq 0 ]; then cat "$STAGE_BASE/status2.json"; else cat "$STAGE_BASE/status.json"; fi ;;
    *) return 99 ;;
  esac
}
sleep() { SECONDS=$((SECONDS+3)); }
'''
    p=subprocess.run(['bash','-c',prefix+script[start:end]+'\nprintf "ACCEPTANCE=%s\\n" "$INSTALL_READINESS"\n'],env={**os.environ,'TARGET':str(ROOT),'STAGE_BASE':str(tmp_path),'SCENARIO':scenario,'ALLOW_DEGRADED_TELEMETRY':str(allowed),'FIXTURE_PYTHON':sys.executable},capture_output=True,text=True,timeout=30)
    calls=(tmp_path/'calls').read_text().splitlines()
    if expected:
        assert p.returncode==0, p.stdout+p.stderr
        assert f'ACCEPTANCE={expected}' in p.stdout
        if expected=='DEGRADED_TELEMETRY_ACCEPTED': assert calls.count('status')>=15
    else:
        assert p.returncode!=0 and 'ACCEPTANCE=' not in p.stdout
    if not allowed: assert 'status' not in calls
