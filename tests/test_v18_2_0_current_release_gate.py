"""Current release evidence never substitutes for real field acceptance."""
import json
from tools.verify_release_identity_readiness import check
from tools.verify_v18_2_0_chartjs_vendor import audit
from tools.validate_release_datasheet import validate
from tools.verify_uml_release import check as check_uml
from tests.test_v18_3_wp5_development_identity import ROOT, EXPECTED, identity_expectations
from tools import regular_field_acceptance as field


def test_six_original_release_ids_are_retained_and_current_audit_fail_closed():
    report=check(ROOT, **identity_expectations())
    assert validate(ROOT)['status']=='PASS'
    assert check_uml(ROOT, require_manual=True, verify_dot=False)['gate']=='PASS'
    assert audit(ROOT)['gate']=='PASS'
    assert report['installable'] is False
    if EXPECTED['stage']=='HELD':
        proof_path=ROOT/('validation/'+EXPECTED['label'].replace('.', '_')+'_BUILD_EVIDENCE.json')
        if proof_path.is_file() and json.loads(proof_path.read_text()).get('status')=='PENDING':
            proof=json.loads(proof_path.read_text())
            assert proof['release']=={k:EXPECTED[k] for k in ('version','label','build_id')}
            assert report['gate']=='FAIL'
            assert 'BUILD_EVIDENCE_CONTRACT_FAIL:BUILD_EVIDENCE_STATUS_NOT_PASS' in report['errors']
            assert set(report['errors'])=={'BUILD_EVIDENCE_CONTRACT_FAIL:BUILD_EVIDENCE_'+suffix for suffix in (
                'STATUS_NOT_PASS','TEST_FILE_COUNT_INVALID','FULL_REGRESSION_STATUS_NOT_PASS',
                'FULL_REGRESSION_TESTS_INVALID','FULL_REGRESSION_SUBTESTS_INVALID',
                'RESOURCEWARNING_REGRESSION_STATUS_NOT_PASS','RESOURCEWARNING_REGRESSION_TESTS_INVALID',
                'RESOURCEWARNING_REGRESSION_SUBTESTS_INVALID','RESOURCEWARNING_MODE_MISMATCH')}
        else:
            assert set(report['errors']) == {'SOURCE_MANIFEST_MISSING','BUILD_EVIDENCE_MISSING'}
        assert EXPECTED['hold_key']+'=1' in (ROOT/'tools/install_zendure_controller.sh').read_text()
    else:
        assert report['gate']=='PASS', report


def test_released_document_proofs_present_without_claiming_pi_field_pass(tmp_path):
    meta=json.loads((ROOT/'docs/ZEC_Technisches_Datenblatt.release.json').read_text())
    assert meta['release_version']==EXPECTED['version'] and meta['build_id']==EXPECTED['build_id']
    assert validate(ROOT)['status']=='PASS'
    assert meta['field_acceptance']=='NOT_EVALUABLE_BEFORE_INSTALLATION'
    assert meta['release_hold']==(EXPECTED['stage']=='HELD')
    # Absent independent released-package anchor blocks both field phases.
    expect=field.ReleaseExpectation(EXPECTED['version'], EXPECTED['build_id'], tmp_path/'absent.json', 'b'*64)
    from unittest.mock import patch
    with patch.object(field,'_json',side_effect=AssertionError), patch.object(field,'_http',side_effect=AssertionError), patch.object(field,'_service_active',side_effect=AssertionError):
        for run in (field.run_acceptance,field.run_first_install_acceptance):
            res=run('http://localhost',tmp_path/'report.json',expect=expect)
            assert res['status']=='RELEASE_HOLD'
            assert res['physical_manufacturer_calibration']=='NOT_EVALUABLE'
            assert res['commands_published_by_this_tool']==0
