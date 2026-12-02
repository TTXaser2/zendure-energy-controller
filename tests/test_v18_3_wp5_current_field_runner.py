"""Isolated current runner contract; no device or service mutation."""
import json
from pathlib import Path
from unittest.mock import patch
import pytest
from tools import regular_field_acceptance as r
from manufacturer_soc_status import diagnostic_view
from tests.test_v17_0_0_fast_capture_field_analysis import FastFieldAnalysisTests, base_row, fa

HASH = 'a' * 64
READY = {'gate': 'ELIGIBLE_FOR_FIELD_TEST', 'released_package_sha256': HASH}

@pytest.fixture
def expect(tmp_path):
    return r.ReleaseExpectation('18.3.0', 'v18.3.0-test', tmp_path/'external.json', 'b'*64)

def test_invalid_anchor_holds_before_runtime(expect,tmp_path):
    with patch.object(r,'_json',side_effect=AssertionError), patch.object(r,'_http',side_effect=AssertionError), patch.object(r,'_service_active',side_effect=AssertionError):
        for run in (r.run_acceptance,r.run_first_install_acceptance):
            res=run('http://localhost',tmp_path/'report.json',expect=expect)
            assert res['status']=='RELEASE_HOLD'
            assert res['physical_manufacturer_calibration']=='NOT_EVALUABLE'
            assert res['commands_published_by_this_tool']==0

def test_contract_only_never_field_pass(expect,capsys):
    with patch.object(r.ReleaseExpectation,'audit',return_value=READY), patch.multiple(r,APP_VERSION=expect.version,APP_VERSION_LABEL=expect.label,APP_BUILD_ID=expect.build_id), patch.object(r,'_json',side_effect=AssertionError), patch.object(r,'_service_active',side_effect=AssertionError):
        code=r.main(['--version',expect.version,'--build-id',expect.build_id,'--external-contract',str(expect.contract_path),'--external-contract-sha256',expect.contract_sha256,'--contract-only'])
    assert code==0
    assert json.loads(capsys.readouterr().out)['status']=='FIELD_PENDING'

@pytest.mark.parametrize('package,expected',[(HASH,'PASS'),('c'*64,'FAIL'),(None,'FAIL')])
def test_fresh_report_exact_package(expect,tmp_path,package,expected):
    bootstrap=tmp_path/'bootstrap';bootstrap.touch()
    report=tmp_path/'report.json';report.write_text(json.dumps({'format':r.INSTALL_REPORT_FORMAT,'status':'ok','install_mode':'CLEAN_FRESH_INSTALL','package_sha256':package,'target':{'version':expect.version,'build_id':expect.build_id},'web_endpoint':{'port':8080},'first_install_bootstrap':str(bootstrap)}))
    def get(base,path,**kw):
        return ({'alive':True,'version':expect.version,'build_id':expect.build_id} if path=='/health' else {'ready':False,'settings_runtime':{'startup_mode':'FIRST_INSTALL_SETUP','config_health':'missing','control_allowed':False}},1)
    with patch.object(r.ReleaseExpectation,'audit',return_value=READY), patch.multiple(r,APP_VERSION=expect.version,APP_VERSION_LABEL=expect.label,APP_BUILD_ID=expect.build_id), patch.object(r,'_json',side_effect=get), patch.object(r,'_http',return_value=(b'settings',1)), patch.object(r,'_service_active',return_value=(True,'active')),patch.object(r,'validate_release_datasheet',return_value={'status':'PASS'}),patch.object(r,'load_bootstrap',return_value={'WEB_PORT':8080}):
        res=r.run_first_install_acceptance('http://localhost',report,expect=expect)
    assert res['status']==expected
    assert res['physical_care_effect']=='NOT_EVALUABLE'
    assert res['configuration_mutations_by_this_tool']==0

@pytest.mark.parametrize('observation,ok',[(diagnostic_view({}),True),({'status':'CALIBRATING'},False),(None,False)])
def test_b1_contract(observation,ok):
    checks=[]
    with patch.object(r,'_json',return_value=({'diag':{'manufacturer_soc_status':observation}},1)):
        r._manufacturer_observation_check(checks,'http://localhost')
    assert checks[0]['status']==('PASS' if ok else 'FAIL')

def test_evidence_no_overwrite(tmp_path):
    out=tmp_path/'evidence.json';r.write_field_evidence(out,{'status':'FAIL'})
    with pytest.raises(FileExistsError):r.write_field_evidence(out,{'status':'PASS'})
    assert json.loads(out.read_text())['status']=='FAIL'
    with pytest.raises(ValueError):r.write_field_evidence(r.ROOT/'test-evidence.json',{})

def test_package_sha_actual_installer():
    source=(r.ROOT/'tools/install_zendure_controller.sh').read_text()
    assert 'PACKAGE_SHA256="$(sha256sum "$ZIP"' in source
    assert "'package_sha256':'$PACKAGE_SHA256'" in source

def test_v18_3_fast_capture_no_physical_episode():
    row=base_row(1000,mode='off',state='RESERVE_UNKNOWN',desired=0,overlay=0,combined=500)
    td,csvp,manifest,snaps=FastFieldAnalysisTests()._write([row])
    try:
        snaps.write_text(json.dumps({'schema_version':4,'snapshots':[{'controller_version':'18.3.0','config_control_hash':'abc'}]}))
        result=fa.analyze_files([csvp],manifest_path=manifest,config_snapshots_path=snaps)
        assert result['controller_version_evidence']['status']=='PASS'
        assert result['status']=='NOT_EVALUABLE'
    finally:td.cleanup()


def test_current_field_lookup_identity_and_readonly_contract(tmp_path):
    from tests import test_v18_3_wp5_development_identity as current
    expected = current.EXPECTED
    tag = 'v' + expected['version'].replace('.', '_')
    prior = 'v' + expected['update_source_version'].replace('.', '_')
    old = tmp_path / f'zec_{prior}_install_report_previous.json'
    old.write_text('{}')
    fallback = tmp_path / 'fallback.json'
    assert r._resolve_install_report(version=expected['version'], persistent_dir=tmp_path,
                                     compatibility_path=fallback) == (fallback, 'compatibility_fallback')
    report = tmp_path / f'zec_{tag}_install_report_current.json'
    report.write_text('{}')
    assert r._resolve_install_report(version=expected['version'], persistent_dir=tmp_path) == (report, 'persistent_latest')
    assert r._resolve_install_report(str(old), version=expected['version'], persistent_dir=tmp_path) == (old, 'explicit')
    assert r._expected_update_source() == {'version': expected['update_source_version'], 'build_id': expected['update_source_build_id']}
    ex = r.ReleaseExpectation(expected['version'], expected['build_id'], tmp_path/'contract.json', 'a'*64)
    assert ex.format == 'ZEC_' + expected['label'].replace('.', '_') + '_FIELD_ACCEPTANCE_V1'
    held = r.hold_result(ex, {'gate': 'RELEASE_HOLD'})
    assert held['physical_care_effect'] == 'NOT_EVALUABLE'
    assert held['commands_published_by_this_tool'] == 0 and held['configuration_mutations_by_this_tool'] == 0
    assert held['rollback_execution_by_this_tool'] is False


def test_fast_capture_analyzer_current_and_readonly():
    from tests import test_v18_3_wp5_development_identity as current
    from tools.fast_capture_field_analysis import describe_contract
    contract = describe_contract()
    assert current.EXPECTED['version'] in contract['supported_controller_versions']
    assert contract['read_only'] and contract['commands_published'] == 0
    assert contract['configuration_mutations'] == 0
