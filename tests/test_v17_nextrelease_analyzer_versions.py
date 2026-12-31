"""Historical V17.0.2 Fast Capture evidence remains readable after V17.1.1."""
from tools.fast_capture_field_analysis import _config_version_evidence, describe_contract


def test_analyzer_reports_new_version_to_v17_1_1_field_acceptance():
    assert describe_contract()['expected_controller_version']=='17.1.3'


def test_analyzer_accepts_new_and_historical_v17_evidence_only():
    for version in ('17.0.2', '17.1.0', '17.1.1', '17.1.3'):
        res=_config_version_evidence([{'config_control_hash':'h'}],
                    {'snapshots':[{'config_control_hash':'h','controller_version':version}]})
        assert res['status']=='PASS'
    res=_config_version_evidence([{'config_control_hash':'h'}],
                {'snapshots':[{'config_control_hash':'h','controller_version':'16.2.5'}]})
    assert res['status']=='FAIL'


def test_analyzer_accepts_current_v4_release_without_accepting_unknown_future_versions():
    from measurement_v4_contract import STANDARD_HEADER
    from tools.fast_capture_field_analysis import FAST_FIELDS, REQUIRED_CONTEXT_FIELDS, analyze_rows
    from tests.test_v17_0_0_fast_capture_field_analysis import base_row
    assert set(FAST_FIELDS + REQUIRED_CONTEXT_FIELDS) <= set(STANDARD_HEADER)
    rows = [base_row(1000, overlay=0, combined=500), base_row(2000, overlay=300, combined=800, desired=300)]
    for version, expected in (("18.3.0", "PASS"), ("18.4.0", "PASS"), ("18.4.1", "PASS"), ("18.4.2", "PASS"), ("18.4.3", "PASS"), ("18.4.4", "PASS"), ("18.4.5", "PASS"), ("99.0.0", "FAIL")):
        snapshots = {"snapshots": [{"config_control_hash": "abc", "controller_version": version}]}
        evidence = _config_version_evidence(rows, snapshots)
        assert evidence["status"] == expected
        result = analyze_rows(rows, snapshots=snapshots)
        if expected == "FAIL":
            assert result["status"] == "FAIL"
        else:
            assert result["status"] != "FAIL"
            assert result["dimensions"]["calculation"]["shadow_mutation"]["status"] == "PASS"
