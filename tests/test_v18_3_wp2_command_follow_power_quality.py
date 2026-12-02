# SPDX-License-Identifier: AGPL-3.0-or-later
"""C33: stored raw power is not automatically a qualified observation."""
import pytest
from graph_query_service import GraphQueryService
from tests.test_v14_graph_query_service_wp3 import _row, _v3
from tests.test_v14_graph_inspector_command_follow_wp8 import _event_id


@pytest.mark.parametrize('quality', [False, None])
def test_unqualified_numeric_actual_power_is_not_direction_or_tracking(tmp_path, quality):
    start = 1784003000000
    row = _row(start, target=600)
    row['zendure_actual_power_w'] = 600
    if quality is None:
        row.pop('actual_zendure_power_valid')
    else:
        row['actual_zendure_power_valid'] = quality
    db = _v3(tmp_path, [row]); before = db.read_bytes()
    svc = GraphQueryService(cache_max_entries=0)
    result = svc.command_follow(str(db), event_id=_event_id(svc, db, start), before_ms=0, after_ms=5000)
    assert result['timeline']['series']['zendure_actual_power_w'] == [600.0]
    assert result['stages']['direction_reaction']['status'] == 'NOT_EVALUABLE'
    assert result['stages']['direction_reaction']['reason'] == 'NO_VALID_ACTUAL_POWER_OBSERVATION'
    assert result['stages']['tracking']['sample_count'] == 0
    assert result['stages']['tracking']['best_abs_error_w'] is None
    assert result['stages']['controller_assessment']['independent_wp8_verdict'] is False
    assert db.read_bytes() == before


def test_first_qualified_direction_is_not_backdated_to_invalid_sample(tmp_path):
    start = 1784003100000
    rows = [_row(start, seq=1, pub=1, target=500), _row(start+3000, seq=2, pub=1, target=500),
            _row(start+6000, seq=3, pub=1, target=500)]
    rows[0].update(zendure_actual_power_w=500, actual_zendure_power_valid=False)
    rows[1].update(zendure_actual_power_w=350, actual_zendure_power_valid=True)
    rows[2].update(zendure_actual_power_w=0, actual_zendure_power_valid=True)
    db = _v3(tmp_path, rows); svc = GraphQueryService(cache_max_entries=0)
    result = svc.command_follow(str(db), event_id=_event_id(svc, db, start), before_ms=0, after_ms=7000)
    assert result['timeline']['series']['zendure_actual_power_w'] == [500.0,350.0,0.0]
    assert result['stages']['direction_reaction']['first_observed_ms'] == start+3000
    assert result['stages']['direction_reaction']['latency_ms'] == 3000
    assert result['stages']['tracking']['sample_count'] == 2
    assert result['stages']['tracking']['best_abs_error_w'] == 150.0
    assert result['stages']['tracking']['last_abs_error_w'] == 500.0


def test_invalid_nearest_prepublish_sample_does_not_resurrect_older_direction(tmp_path):
    start = 1784003200000
    rows = [_row(start-6000, seq=1, pub=1, target=500), _row(start-3000, seq=2, pub=1, target=500),
            _row(start, seq=3, pub=2, target=500)]
    rows[1]['actual_zendure_power_valid'] = False
    db = _v3(tmp_path, rows); svc = GraphQueryService(cache_max_entries=0)
    result = svc.command_follow(str(db), event_id=_event_id(svc, db, start), before_ms=7000, after_ms=5000)
    direction = result['stages']['direction_reaction']
    assert direction['status'] == 'OBSERVED_AFTER_PUBLISH'
    assert direction['causal_attribution'] == 'NOT_PROVEN'
