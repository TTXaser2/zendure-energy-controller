"""P0 P15: bounded read-only consumer, recorded observations not causal proof."""
import csv
import json
from pathlib import Path

import pytest
from tools import fast_capture_field_analysis as fa
from tests.test_v17_0_0_fast_capture_field_analysis import base_row


def active_rows():
    return [base_row(1000 * (i + 1), mode='active', overlay=o, combined=500 + o, desired=500)
            for i, o in enumerate((0, 300, 500, 500))]


def test_legacy_recorded_classification_does_not_claim_causality():
    rows = active_rows()
    result = fa.analyze_rows(rows)
    assert result['dimensions']['physical_effect']['status'] == 'PASS'
    assert result['episodes'][0]['physical_effect_detail'] == 'RECORDED_CHARGE_AND_EFFECT_CLASSIFICATION_PRESENT'
    assert result['causal_fast_capture_effect'] == 'NOT_EVALUABLE'
    assert result['protection_observation']['rows_without_recognized_observation'] == len(rows)
    assert result['protection_observation']['goal_status'] == 'NOT_EVALUABLE'


@pytest.mark.parametrize('field,value', [
    ('protection_demand_mode', 'FIXED_CHARGE'),
    ('protection_demand_mode', 'FIXED_DISCHARGE'),
    ('protection_demand_mode', 'STOP_HOLD'),
    ('protection_care_threshold_need', 'EMERGENCY'),
    ('protection_care_episode_need', 'EMERGENCY'),
    ('protection_critical_need_seen', '1'),
    ('protection_demand_current', '0'),
    ('protection_demand_configuration_usable', 'false'),
])
def test_protection_context_not_attributed_to_fast_capture(field, value):
    rows = active_rows()
    rows[-1][field] = value
    result = fa.analyze_rows(rows)
    assert result['episodes'][0]['physical_effect_status'] == 'WARN'
    assert result['episodes'][0]['physical_effect_detail'] == 'PROTECTION_CONTEXT_PRECLUDES_EFFECT_ATTRIBUTION'
    assert result['protection_observation']['rows_with_recognized_observation'] == 1
    assert result['causal_fast_capture_effect'] == 'NOT_EVALUABLE'


def test_protection_flow_not_confirmed_effect_and_unknown_not_false():
    rows = active_rows()
    for r in rows:
        r.update(protection_care_execution_status='AC_FLOW_OBSERVED', command_effect_category='',
                 protection_care_attention_required='future-secret-code')
    rows[0]['protection_care_attention_required'] = '0'
    result = fa.analyze_rows(rows)
    counts = result['protection_observation']['counts']
    assert counts['protection_care_execution_status']['AC_FLOW_OBSERVED'] == 4
    assert counts['protection_care_attention_required'] == {'TRUE': 0, 'FALSE': 1, 'MISSING_OR_UNRECOGNIZED': 3}
    assert 'future-secret-code' not in json.dumps(result)
    assert result['dimensions']['physical_effect']['status'] != 'PASS'
    assert 'goal=NOT_EVALUABLE' in fa._human(result)


@pytest.mark.parametrize('power', ['-600', '0', '', 'NaN'])
def test_noncharging_or_missing_power_cannot_confirm_charge(power):
    rows = active_rows()
    for r in rows:
        r['zendure_actual_power_w'] = power
    assert fa.analyze_rows(rows)['dimensions']['physical_effect']['status'] != 'PASS'


def test_repeated_epoch_not_three_independent_samples():
    rows = active_rows()
    rows[2]['measurement_epoch_ms'] = rows[3]['measurement_epoch_ms'] = rows[1]['measurement_epoch_ms']
    assert fa.analyze_rows(rows)['dimensions']['physical_effect']['status'] == 'NOT_EVALUABLE'


def test_mismatch_remains_fail_under_protection_context():
    rows = active_rows()
    rows[-1].update(protection_critical_need_seen='1', command_effect_category='COMMAND_MISMATCH_CONFIRMED')
    assert fa.analyze_rows(rows)['dimensions']['physical_effect']['status'] == 'FAIL'


def write_csv(path, rows):
    with path.open('w', encoding='utf-8', newline='') as h:
        writer = csv.DictWriter(h, fieldnames=list(rows[0]), delimiter=';')
        writer.writeheader()
        writer.writerows(rows)
    return path


def test_projection_and_legacy_header(tmp_path):
    rows = [{k:v for k,v in row.items() if not k.startswith('protection_')} for row in active_rows()]
    for row in rows:
        row['private_unused_field'] = 'not-in-analysis'
    path = write_csv(tmp_path/'legacy.csv', rows)
    projected, header = fa._read_rows([path])
    assert 'private_unused_field' in header and all('private_unused_field' not in r for r in projected)
    assert fa.analyze_files([path])['protection_observation']['rows_without_recognized_observation'] == 4


@pytest.mark.parametrize('limit,expected', [('MAX_INPUT_ROWS','CSV_ROW_BUDGET_EXCEEDED'),
    ('MAX_INPUT_BYTES','CSV_BYTE_BUDGET_EXCEEDED'), ('MAX_LINE_BYTES','CSV_BYTE_OR_LINE_BUDGET_EXCEEDED'),
    ('MAX_PROJECTED_ROW_CHARS','CSV_PROJECTED_ROW_BUDGET_EXCEEDED')])
def test_reject_entire_input_not_partial_pass(tmp_path, monkeypatch, limit, expected):
    path = write_csv(tmp_path/'rows.csv', active_rows())
    monkeypatch.setattr(fa, limit, 1)
    result = tmp_path/'result.json'
    assert fa.main([str(path), '--output', str(result)]) == 1
    data = json.loads(result.read_text())
    assert data['status'] == 'FAIL' and expected in data['fatal_error']
    assert 'dimensions' not in data and 'episodes' not in data
    assert data['configuration_mutations_by_this_tool'] == data['commands_published_by_this_tool'] == 0


def test_json_and_file_budget(tmp_path, monkeypatch):
    path = write_csv(tmp_path/'rows.csv', active_rows())
    path2 = write_csv(tmp_path/'rows2.csv', active_rows())
    monkeypatch.setattr(fa, 'MAX_INPUT_FILES', 1)
    with pytest.raises(ValueError, match='CSV_FILE_BUDGET_EXCEEDED'):
        fa.analyze_files([path,path2])
    with pytest.raises(ValueError, match='CSV_FILE_BUDGET_EXCEEDED'):
        fa._expand_csv_args([str(tmp_path/'*.csv')])
    metadata = tmp_path/'manifest.json'
    metadata.write_text('{}')
    monkeypatch.setattr(fa, 'MAX_JSON_BYTES', 1)
    with pytest.raises(ValueError, match='JSON_INPUT_BUDGET_EXCEEDED'):
        fa.analyze_files([path], manifest_path=metadata)


def test_optional_package_has_bounded_execution():
    text = (Path(__file__).parents[1]/'tools/create_zec_analysis_package.sh').read_text()
    block = text.split('if [[ $WITH_FAST_CAPTURE_REPORT -eq 1 ]]; then',1)[1]
    assert 'timeout --kill-after=5s 120s "${FAST_ARGS[@]}"' in block
    assert 'nice -n 15' in block and 'ionice -c3' in block
    assert 'skipping Fast Capture report to protect the Pi' in block
