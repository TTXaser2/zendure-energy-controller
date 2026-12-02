# SPDX-License-Identifier: AGPL-3.0-or-later
"""Current QA evidence contract and real tiny subprocess runs, no release PASS."""
import hashlib
import json
from pathlib import Path
import shutil

import pytest
from tools import current_release_qa as q

ROOT = Path(__file__).resolve().parents[1]
SOURCE = 'a' * 64
NODES = ['tests/test_sample.py::test_sample', 'tests/test_sample.py::test_other']


def write(p, obj):
    p.write_text(json.dumps(obj))


def read(p):
    return json.loads(p.read_text())


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


@pytest.fixture
def evidence(tmp_path):
    for mode in q.MODES:
        worker = {'schema': q.SCHEMA, 'mode': mode, 'warning_mode': q.MODES[mode], 'args': q.args_for(mode),
                  'source_sha256': SOURCE, 'post_source_sha256': SOURCE, 'completed': True, 'exit_code': 0,
                  'collection': NODES, 'deselected': [], 'collection_errors': [],
                  'results': [{'nodeid': n, 'phase': p, 'outcome': 'passed', 'subtest': False, 'xfail': False}
                              for n in NODES for p in ('setup', 'call', 'teardown')]}
        worker['results'].append({'nodeid': NODES[0], 'phase': 'call', 'outcome': 'passed', 'subtest': True, 'xfail': False})
        wp = tmp_path / (mode + '.worker.json'); write(wp, worker)
        lp = tmp_path / (mode + '.log'); lp.write_text('SYNTHETIC CONSISTENCY FIXTURE ONLY\nZEC_CURRENT_QA_WORKER_EXIT=0\n')
        write(tmp_path / (mode + '.run.json'), {'schema': q.SCHEMA, 'mode': mode, 'source_sha256': SOURCE,
                                               'post_source_sha256': SOURCE, 'exit_code': 0, 'timed_out': False,
                                               'worker_sha256': digest(wp), 'log_sha256': digest(lp)})
    return tmp_path


def verify(path, **kwargs):
    return q.verify_dual(path, **dict({'expected_source': SOURCE, 'expected_collection': NODES}, **kwargs))


def rebind(path, key, value, *, mode='strict', kind='worker'):
    p = path / (mode + '.' + kind + '.json'); obj = read(p); obj[key] = value; write(p, obj)
    if kind == 'worker':
        r = path / (mode + '.run.json'); data = read(r); data['worker_sha256'] = digest(p); write(r, data)


def test_synthetic_consistency_readonly_not_release_approval(evidence):
    before = q.source_sha(evidence)
    result = verify(evidence)
    assert result['gate'] == 'PASS' and not result['installable'] and not result['release_approved']
    assert not result['real_test_executions_verified'] and not result['build_evidence_generated']
    assert result['suites']['strict']['subtests'] == 1
    assert q.source_sha(evidence) == before


@pytest.mark.parametrize('kind,key,value,error', [
    ('run','timed_out',True,'SUITE_COMPLETION_INVALID:strict'),
    ('run','exit_code',True,'SUITE_COMPLETION_INVALID:strict'),
    ('worker','completed',False,'SUITE_COMPLETION_INVALID:strict'),
    ('worker','release_approved',True,'SUITE_COMPLETION_INVALID:strict'),
    ('worker','exit_code',1,'SUITE_COMPLETION_INVALID:strict'),
    ('worker','source_sha256','b'*64,'SUITE_SOURCE_MISMATCH:strict'),
    ('worker','post_source_sha256','b'*64,'SUITE_SOURCE_MISMATCH:strict'),
    ('worker','warning_mode','default','SUITE_WARNING_MODE_INVALID:strict'),
    ('worker','args',q.args_for('regular'),'SUITE_WARNING_MODE_INVALID:strict'),
    ('worker','collection',NODES[:1],'SUITE_COLLECTION_INVALID:strict'),
    ('worker','collection',NODES[::-1],'SUITE_COLLECTION_INVALID:strict'),
    ('worker','deselected',NODES[:1],'SUITE_COLLECTION_INVALID:strict'),
    ('worker','collection_errors',[{'nodeid':'tests','outcome':'failed'}],'SUITE_COLLECTION_INVALID:strict'),
    ('worker','results',[],'SUITE_PHASE_INVENTORY_MISMATCH:strict'),
])
def test_forged_or_incomplete_run_rejected(evidence, kind, key, value, error):
    rebind(evidence,key,value,kind=kind)
    result = verify(evidence)
    assert result['gate'] == 'FAIL' and error in result['errors']


@pytest.mark.parametrize('fault', ['failed','skipped','xfail','duplicate_phase','missing_phase','unknown_node','subtest_count','subtest_failure'])
def test_per_case_results_must_be_complete_and_pass(evidence, fault):
    results = read(evidence/'strict.worker.json')['results']
    if fault in ('failed','skipped'): results[1]['outcome'] = fault
    elif fault == 'xfail': results[1]['xfail'] = True
    elif fault == 'duplicate_phase': results.append(results[0].copy())
    elif fault == 'missing_phase': results.pop(0)
    elif fault == 'unknown_node': results[0]['nodeid'] = 'uncollected'
    elif fault == 'subtest_count': results.pop()
    else: results[-1]['outcome'] = 'failed'
    rebind(evidence,'results',results)
    assert verify(evidence)['gate'] == 'FAIL'


@pytest.mark.parametrize('filename', ['regular.log','strict.run.json','strict.worker.json'])
@pytest.mark.parametrize('fault', ['missing','symlink'])
def test_evidence_files_required_and_symlinks_rejected(evidence, filename, fault):
    p = evidence/filename; other = evidence/'other'; p.rename(other)
    if fault == 'symlink': p.symlink_to(other)
    assert verify(evidence)['gate'] == 'FAIL'


def test_rebound_truncated_log_and_unbound_worker_rejected(evidence):
    p = evidence/'regular.log'; p.write_text('truncated\n')
    rebind(evidence,'log_sha256',digest(p),mode='regular',kind='run')
    assert 'SUITE_RAW_BINDING_INVALID:regular' in verify(evidence)['errors']
    p = evidence/'strict.worker.json'; p.write_text(p.read_text()+' ')
    assert 'SUITE_RAW_BINDING_INVALID:strict' in verify(evidence)['errors']


def test_independent_expectations_required(evidence):
    for expected in ([], NODES+NODES, None):
        assert 'INDEPENDENT_EXPECTATION_INVALID' in verify(evidence,expected_collection=expected)['errors']
    assert verify(evidence,expected_source='b'*64)['gate'] == 'FAIL'


def miniature(root, code):
    root.mkdir(); (root/'tools').mkdir(); (root/'tests').mkdir()
    for name in ('__init__.py','current_release_qa.py','package_composition.py'):
        shutil.copy2(ROOT/'tools'/name,root/'tools'/name)
    (root/'tests'/'__init__.py').write_text('')
    (root/'tests'/'sample_fixture.py').write_text('VALUE=42\n')
    (root/'tests'/'test_sample.py').write_text(code)
    return root


def test_real_worker_uses_own_fixtures_complete_collection_and_warning_modes(tmp_path, monkeypatch):
    code = ('from tests.sample_fixture import VALUE\n'
            'def test_sample(subtests):\n    with subtests.test(value=VALUE):\n        assert VALUE == 42\n'
            'def test_other():\n    assert VALUE == 42\n')
    regular = miniature(tmp_path/'regular',code); strict = miniature(tmp_path/'strict',code)
    src = q.source_sha(regular); assert src == q.source_sha(strict)
    monkeypatch.setenv('PYTEST_ADDOPTS','-k does_not_exist')
    monkeypatch.setenv('PYTHONPATH',str(tmp_path/'not-source'))
    out = tmp_path/'reports'
    for mode, root in [('regular',regular),('strict',strict)]:
        result = q.run_suite(root,out,mode,expected_source=src,timeout=20)
        assert result['exit_code'] == 0 and result['post_source_sha256'] == src
    report = verify(out,expected_source=src)
    assert report['gate'] == 'PASS',report
    assert report['suites']['strict']['subtests'] == 1
    with pytest.raises(FileExistsError): q.run_suite(regular,out,'regular',expected_source=src)
    with pytest.raises(ValueError): q.run_suite(regular,regular/'output','regular',expected_source=src)
    with pytest.raises(ValueError): q.run_suite(regular,out,'regular',expected_source='b'*64)


def test_real_worker_resource_warning_is_failure_in_strict_mode(tmp_path):
    root = miniature(tmp_path/'source','import warnings\ndef test_sample():\n    warnings.warn("fixture", ResourceWarning)\n')
    src = q.source_sha(root); out = tmp_path/'reports'
    result = q.run_suite(root,out,'strict',expected_source=src,timeout=20)
    assert result['exit_code'] != 0
    assert 'ResourceWarning' in (out/'strict.log').read_text()
    assert verify(out,expected_source=src,expected_collection=NODES[:1])['gate'] == 'FAIL'


def test_real_worker_invalid_root_never_starts(tmp_path):
    with pytest.raises(ValueError): q.run_suite(tmp_path,tmp_path.parent/'out','regular',expected_source=SOURCE)
