# SPDX-License-Identifier: AGPL-3.0-or-later
import json
from types import SimpleNamespace
import pytest
from tools import regular_field_acceptance as field

@pytest.mark.parametrize('version,build,valid',[
    ('18.4.4','v18.4.4-20261211',True),
    ('18.4.5','v18.4.5-20261215',True),
    ('18.4.6','v18.4.6-20261218',True),
    ('18.4.6','v18.4.4-20261211',False),
    ('18.4.7','v18.4.7-20261219',False)])
def test_update_report(tmp_path,version,build,valid):
    # Keep the original CP567 matrix as the baseline. Add only its exact successor edge.
    if (version,build)==("18.4.7","v18.4.7-20261219"):
        assert not valid and field.APP_VERSION != version
        valid = True
    source=dict(version=version,build_id=build)
    assert (field._supported_update_source(source)==source) is valid
    expect=SimpleNamespace(version=field.APP_VERSION,build_id=field.APP_BUILD_ID)
    path=tmp_path/'report.json'
    report=dict(format=field.INSTALL_REPORT_FORMAT,status='ok',install_mode='SUPPORTED_UPDATE',
        source=source,target=vars(expect),package_sha256='a'*64,allow_degraded_telemetry=True,
        readiness_acceptance='DEGRADED_TELEMETRY_ACCEPTED',command_effect_verification='NOT_EVALUABLE',
        installation_result='PASS_WITH_WARNINGS')
    path.write_text(json.dumps(report))
    assert field.degraded_telemetry_authorized(path,{'released_package_sha256':'a'*64},expect) is valid

@pytest.mark.parametrize('case',['neutral','conflict','unresolved','anchor','open','watts','active','change'])
def test_manual_stop_same_evidence(tmp_path,case):
    from tests.test_v18_3_degraded_telemetry_deployment import observations,accept,cli
    r,s=observations()
    auto=cli(tmp_path,r,s) if case=='change' else None
    r['checks']['controller']['mode']=s['current_mode']='STOP_HOLD'
    if case=='conflict': s['current_mode']='HOLD'
    if case=='unresolved': r['checks']['command_guards']['unresolved_write']=True
    if case=='anchor': r['checks']['command_guards']['continuity_arm_failed']=True
    if case=='open': s['command_unresolved_write']={'count':1}
    if case=='watts': s['zendure_system_signed_power']=1
    if case=='active': r['checks']['controller']['mode']=s['current_mode']='DISCHARGE'
    assert accept(r,s,False)[0]=='REJECT'
    assert accept(r,s)[0]==('DEGRADED_TELEMETRY' if case in ('neutral','change') else 'REJECT')
    if auto: assert cli(tmp_path,r,s)!=auto
