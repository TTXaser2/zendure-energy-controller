# SPDX-License-Identifier: AGPL-3.0-or-later
import csv
import json
from measurement_v4_contract import STANDARD_HEADER, V18_3_STANDARD_HEADER, header_hash
from tools.replay_core import analyze_files, summary_csv
from tools.replay_report import text_report
from tools.replay_web import render_result_html


def write_fixture(base, name, fields, rows):
    (base / "zec_config_snapshots.json").write_text(json.dumps({"snapshots": []}))
    path = base / name
    with path.open('w', encoding='utf-8', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, delimiter=';')
        writer.writeheader()
        for index, values in rows:
            writer.writerow(dict(schema_version='4', measurement_epoch_ms=1782172800000 + index * 3000,
                                 cycle_index=index, operating_mode='AUTO', **values))
    return path, dict(file_name=name, relative_path=name, schema_version=4, profile='standard',
                      header_hash=header_hash(fields), row_count=len(rows))


def test_recorded_protection_replay_mixed_v4_deduplicated_and_redacted(tmp_path):
    rows = [(1, dict(protection_care_execution_status='BLOCKED', protection_care_attention_required='1',
                     protection_manual_attention_required='0', protection_incident_persistence='DEGRADED')),
            (2, dict(protection_care_execution_status='AC_FLOW_OBSERVED', protection_care_attention_required='0',
                     protection_manual_counterflow_status='OPPOSING_FLOW_OBSERVED', protection_manual_demand='NEUTRAL_REQUIRED')),
            (3, dict(protection_care_execution_status='SECRET_UNRECOGNIZED_CODE', protection_care_attention_required='?'))]
    current, a = write_fixture(tmp_path, 'new.csv', STANDARD_HEADER, rows)
    duplicate, b = write_fixture(tmp_path, 'copy.csv', STANDARD_HEADER, [rows[0]])
    old, c = write_fixture(tmp_path, 'old.csv', V18_3_STANDARD_HEADER, [(4, {})])
    (tmp_path / 'zec_measurement_manifest.json').write_text(json.dumps({'files': [a,b,c]}))
    from tools.replay_core import AnalysisLimits
    result = analyze_files([str(current), str(duplicate), str(old)], limits=AnalysisLimits(max_files=3))
    obs = result['v4_analysis']['protection_observations']
    assert obs['rows'] == 4 and obs['rows_with_recognized_observation'] == 2
    assert obs['rows_without_recognized_observation'] == 2
    assert obs['goal_status'] == 'NOT_EVALUABLE'
    assert obs['counts']['protection_care_attention_required'] == {'TRUE': 1, 'FALSE': 1, 'MISSING_OR_UNRECOGNIZED': 2}
    assert obs['counts']['protection_care_execution_status']['AC_FLOW_OBSERVED'] == 1
    assert obs['counts']['protection_care_execution_status']['BLOCKED'] == 1
    assert obs['counts']['protection_manual_demand']['NEUTRAL_REQUIRED'] == 1
    assert all(sum(counts.values()) == 4 for counts in obs['counts'].values())
    for rendered in (json.dumps(result), text_report(result), render_result_html(result, 'test'), summary_csv(result)):
        assert 'NOT_EVALUABLE' in rendered
        assert 'SECRET_UNRECOGNIZED_CODE' not in rendered
    assert 'protection_care_attention_required_samples_FALSE;1' in summary_csv(result)
    assert 'Historische Schutzbeobachtungen' in render_result_html(result, 'test')
    assert 'Historische Schutzbeobachtungen' in text_report(result)


def test_legacy_v4_has_no_recognized_protection_observation(tmp_path):
    path, entry = write_fixture(tmp_path, 'old.csv', V18_3_STANDARD_HEADER, [(1,{})])
    (tmp_path / 'zec_measurement_manifest.json').write_text(json.dumps({'files': [entry]}))
    obs = analyze_files([str(path)])['v4_analysis']['protection_observations']
    assert obs['rows_with_recognized_observation'] == 0
    assert obs['counts']['protection_care_attention_required']['FALSE'] == 0
    assert obs['counts']['protection_care_attention_required']['MISSING_OR_UNRECOGNIZED'] == 1
    assert obs['goal_status'] == 'NOT_EVALUABLE'
