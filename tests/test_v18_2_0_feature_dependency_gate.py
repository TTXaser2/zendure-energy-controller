"""V18.2.0 feature/data release-gate machine proof, including fail-closed cases."""
import json
from pathlib import Path

import pytest
from tools.verify_feature_data_dependency_gate import evaluate

ROOT = Path(__file__).resolve().parents[1]


def _pass_matrix():
    return {"release":"18.2.0", "edges":[{"id":"A", "producer":"state snapshot", "consumer":"journal", "semantics":"signed W", "disposition":"ADAPTED", "source_refs":["state.py"],"test_refs":["tests/test_v18_2_0_feature_dependency_gate.py"]}]}


def test_approved_requirement_matrices_preserved_without_field_acceptance():
    import csv, hashlib
    from collections import Counter
    # Approved V0.8 input, not a private checkpoint review or acceptance result.
    for name, digest, key, scope, status, expected_status in (
        ('SOURCE_IMPACT_MATRIX.csv', 'bc82d0ce03778d33ba26d2fb77ff571bab05535ba162e43bc70b4d22eb2b31fa',
         'edge', (57, 5, 2), 'implementation_gate', 'OPEN_NOT_IMPLEMENTED_OR_REGRESSION_NOT_RUN'),
        ('ABNAHMEMATRIX_TRACE.csv', 'a24d728fac5e5a7dd9c23850e862483aa0d31d9a0d123f1cf61468909efc3792',
         'original_id', (197, 78, 20), 'execution_status', 'PLANNED_NOT_RUN'),
    ):
        original = ROOT / 'docs/specifications' / ('ZEC_V18_3_0_V0_8_' + name)
        assert hashlib.sha256(original.read_bytes()).hexdigest() == digest
        with original.open(encoding='utf-8-sig', newline='') as stream:
            rows = list(csv.DictReader(stream))
        counts = Counter(r['wp'] for r in rows)
        assert len(rows) == sum(scope) == len({r[key] for r in rows})
        assert (len(rows)-counts['WP4']-counts['FUTURE'], counts['WP4'], counts['FUTURE']) == scope
        assert all(r[status] == expected_status for r in rows)
    # The immutable approved plan is not execution evidence. Field acceptance remains separate.
    assert json.loads((ROOT/'docs/ZEC_Technisches_Datenblatt.release.json').read_text())['field_acceptance']=='NOT_EVALUABLE_BEFORE_INSTALLATION'


def test_verified_closed_matrix_passes():
    assert evaluate(_pass_matrix(),ROOT)['gate']=='PASS'


@pytest.mark.parametrize("edit",[
    lambda m:m['edges'][0].update(disposition='UNREVIEWED'),
    lambda m:m['edges'][0].update(disposition='ADAPTED',test_refs=[]),
    lambda m:m['edges'][0].update(source_refs=['../state.py']),
    lambda m:m['edges'][0].update(id=''),
    lambda m:m['edges'][0].update(disposition='INTENTIONALLY_UNCHANGED'),
    lambda m:m['edges'][0].update(disposition='OPEN_FINDING'),
])
def test_bad_or_unproved_matrix_fails(edit):
    m=_pass_matrix()
    edit(m)
    assert evaluate(m,ROOT)['gate']=='FAIL'


def test_duplicate_edge_and_release_identity_fail():
    m=_pass_matrix()
    m['edges'].append(m['edges'][0].copy())
    m['release']=''
    result=evaluate(m,ROOT)
    assert result['gate']=='FAIL'
    assert 'RELEASE_IDENTITY_MISSING' in result['problems']


def test_open_finding_requires_master_ledger_id_and_remains_hold():
    m=_pass_matrix()
    m['edges'][0].update(disposition='OPEN_FINDING',ledger_id='ZEC-BL-GRAPH-BATCARE-EPISODES-001')
    result=evaluate(m,ROOT)
    assert not result['problems']
    assert result['open']==1
    assert result['release_hold'] is True


# V18.3.0 must not inherit the historical one-edge fixture as a valid complete
# release matrix. This is a gate-contract fixture, not product acceptance.
def _v08_complete_fixture():
    from tools.verify_feature_data_dependency_gate import approved_v08_edges, OUT_OF_SCOPE
    rows = approved_v08_edges(ROOT)
    edges = []
    for eid, row in rows.items():
        edge = {"id": eid, "producer": row["producer"], "consumer": row["consumer"],
                "semantics": row["contract"], "disposition": OUT_OF_SCOPE.get(row["wp"], "ADAPTED"),
                "source_refs": ["state.py"], "test_refs": ["tests/test_v18_2_0_feature_dependency_gate.py"],
                "ledger_id": row["ledger"], "reason": "Synthetic gate-contract fixture only"}
        edges.append(edge)
    return {"release": "18.3.0", "edges": edges}


def test_v08_exact_inventory_and_nonexecuted_scope_separate():
    result = evaluate(_v08_complete_fixture(), ROOT, expected_release="18.3.0")
    assert result["gate"] == "PASS"
    assert (result["approved_edges"], result["applicable_edges"],
            result["blocked_out_of_scope"], result["deferred_out_of_scope"]) == (64, 57, 5, 2)
    assert result["scope"] == "V08_DEPENDENCY_INVENTORY_AND_REFERENCE_CONSISTENCY_ONLY"


def test_v08_historical_single_edge_cannot_pass_as_current_release():
    matrix = _pass_matrix()
    matrix["release"] = "18.3.0"
    result = evaluate(matrix, ROOT, expected_release="18.3.0")
    assert result["gate"] == "FAIL" and result["release_hold"]
    assert "UNAPPROVED_EDGE:A" in result["problems"]
    assert sum(p.startswith("MISSING_APPROVED_EDGE:") for p in result["problems"]) == 64
    assert evaluate(_pass_matrix(), ROOT, expected_release="18.3.0")["gate"] == "FAIL"


@pytest.mark.parametrize("eid", ["D01", "E01", "D15"])
def test_v08_missing_even_out_of_scope_edge_fails(eid):
    m = _v08_complete_fixture()
    m["edges"] = [e for e in m["edges"] if e["id"] != eid]
    result = evaluate(m, ROOT)
    assert result["gate"] == "FAIL" and "MISSING_APPROVED_EDGE:" + eid in result["problems"]


@pytest.mark.parametrize("eid,disp", [("E01", "ADAPTED"), ("D15", "ALREADY_COMPATIBLE"),
                                      ("D01", "BLOCKED_NO_IMPLEMENTATION_AUTHORITY"),
                                      ("D01", "DEFERRED_OR_FUTURE")])
def test_v08_no_scope_promotion_or_avoidance(eid, disp):
    m = _v08_complete_fixture()
    next(e for e in m["edges"] if e["id"] == eid)["disposition"] = disp
    assert evaluate(m, ROOT)["gate"] == "FAIL"


def test_v08_missing_or_tampered_approved_matrix_fails(tmp_path):
    from tools.verify_feature_data_dependency_gate import V08_MATRIX
    m = _v08_complete_fixture()
    assert evaluate(m, tmp_path)["gate"] == "FAIL"
    matrix_path = tmp_path / V08_MATRIX
    matrix_path.parent.mkdir(parents=True)
    matrix_path.write_bytes((ROOT / V08_MATRIX).read_bytes() + b"\n")
    result = evaluate(m, tmp_path)
    assert result["gate"] == "FAIL" and result["approved_edges"] == 0


def test_v08_technical_prefreeze_publication_is_separate():
    m = _v08_complete_fixture()
    for e in m['edges']:
        if e['id'].startswith('GH-D'):
            e['disposition'] = 'PUBLICATION_PENDING'
    result = evaluate(m, ROOT, expected_release='18.3.0', technical_prefreeze=True)
    assert result['gate'] == 'PASS' and result['publication_pending'] == 12
    assert result['publication_gate'] == 'NOT_EVALUATED' and result['installable'] is False
    assert evaluate(m, ROOT, expected_release='18.3.0')['gate'] == 'FAIL'


@pytest.mark.parametrize('eid', ['D01', 'E01', 'D15'])
def test_v08_technical_prefreeze_cannot_defer_product_edge(eid):
    m = _v08_complete_fixture()
    next(e for e in m['edges'] if e['id'] == eid)['disposition'] = 'PUBLICATION_PENDING'
    assert evaluate(m, ROOT, technical_prefreeze=True)['gate'] == 'FAIL'


def test_v08_technical_prefreeze_requires_exact_reason_and_ledger():
    m = _v08_complete_fixture()
    e = next(e for e in m['edges'] if e['id'] == 'GH-D01')
    e.update(disposition='PUBLICATION_PENDING', reason='', ledger_id='ZEC-BL-FAKE')
    out = evaluate(m, ROOT, technical_prefreeze=True)
    assert out['gate'] == 'FAIL'
    assert 'GH-D01:NO_PUBLICATION_REASON' in out['problems']
    assert 'GH-D01:APPROVED_SCOPE_LEDGER_MISMATCH' in out['problems']
    assert evaluate(_pass_matrix(), ROOT, technical_prefreeze=True)['gate'] == 'FAIL'
