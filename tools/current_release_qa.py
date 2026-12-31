# SPDX-License-Identifier: AGPL-3.0-or-later
"""Current-source dual QA worker and evidence consistency check.

Inputs are the isolated current source and declared dependencies, not old CPs.
An independently computed source inventory digest and expected collection are
required by the verifier. A PASS means the supplied worker/log records agree;
it is NOT proof of their origin, autonomous release acceptance or field PASS.
The complete release autonomy/exit integration is a separate obligation.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from collections import Counter
from datetime import date

from tools import package_composition as composition

SCHEMA = 'ZEC_CURRENT_RELEASE_QA_V1'
MODES = {'regular': 'default', 'strict': 'error::ResourceWarning'}
LIMIT = 32 * 1024 * 1024


def source_sha(root):
    return hashlib.sha256(composition.canonical_json(composition.inventory(root))).hexdigest()


def args_for(mode):
    if mode not in MODES:
        raise ValueError('UNKNOWN_WARNING_MODE')
    return ['tests', '-q', '-p', 'no:cacheprovider', '--assert=plain', '--tb=short'] + (
        ['-W', MODES[mode], '-W', 'error::pytest.PytestUnraisableExceptionWarning'] if mode == 'strict' else [])


def _write(path, obj):
    with Path(path).open('xb') as out:
        out.write(composition.canonical_json(obj))


def _read(path):
    path = Path(path)
    if not path.is_file() or path.is_symlink() or path.stat().st_size > LIMIT:
        raise ValueError('EVIDENCE_MISSING_SYMLINK_OR_OVERSIZE')
    return path.read_bytes()


def _json(path):
    raw = _read(path)
    obj = json.loads(raw)
    if type(obj) is not dict:
        raise ValueError('EVIDENCE_NOT_OBJECT')
    return obj, hashlib.sha256(raw).hexdigest()


def worker(mode, output, expected_source):
    import pytest
    from _pytest.subtests import SubtestReport  # pytest 9 built-in subtests

    root = Path.cwd()
    if source_sha(root) != expected_source:
        raise ValueError('WORKER_SOURCE_MISMATCH')
    record = {'schema': SCHEMA, 'mode': mode, 'warning_mode': MODES[mode],
              'args': args_for(mode), 'source_sha256': expected_source,
              'collection': [], 'deselected': [], 'collection_errors': [], 'results': []}

    class Capture:
        def pytest_collection_finish(self, session):
            record['collection'] = [item.nodeid for item in session.items]

        def pytest_deselected(self, items):
            record['deselected'].extend(item.nodeid for item in items)

        def pytest_collectreport(self, report):
            if not report.passed:
                record['collection_errors'].append({'nodeid': report.nodeid, 'outcome': report.outcome})

        def pytest_runtest_logreport(self, report):
            record['results'].append({'nodeid': report.nodeid, 'phase': report.when,
                                      'outcome': report.outcome,
                                      'subtest': isinstance(report, SubtestReport),
                                      'xfail': hasattr(report, 'wasxfail')})

    rc = int(pytest.main(args_for(mode), plugins=[Capture()]))
    record.update(completed=True, exit_code=rc, post_source_sha256=source_sha(root))
    _write(output, record)
    print(f'ZEC_CURRENT_QA_WORKER_EXIT={rc}', flush=True)
    return rc


def run_suite(root, report_dir, mode, *, expected_source, timeout=1800):
    """Execute one entire current collection in a caller-provided clean extract.

    No selection, retries, installation, publishing or build-evidence generation.
    Output must be outside the tested tree; failures/timeouts retain raw logs.
    Caller provides a *different* fresh extract for the other warning mode.
    """
    args_for(mode)
    root, out = Path(root).resolve(), Path(report_dir).resolve()
    if not (root / 'tests').is_dir() or out.is_relative_to(root):
        raise ValueError('INVALID_TEST_ROOT_OR_OUTPUT')
    if source_sha(root) != expected_source:
        raise ValueError('SOURCE_MISMATCH')
    out.mkdir(parents=True, exist_ok=True)
    log, result, run = (out / (mode + suffix) for suffix in ('.log', '.worker.json', '.run.json'))
    if any(p.exists() or p.is_symlink() for p in (log, result, run)):
        raise FileExistsError('QA_REPORT_ALREADY_EXISTS')
    env = os.environ.copy()
    for key in ('PYTHONPATH', 'PYTHONHOME', 'PYTEST_ADDOPTS', 'PYTEST_PLUGINS', 'PYTEST_CURRENT_TEST', 'PYTHONWARNINGS'):
        env.pop(key, None)
    env.update(PYTHONDONTWRITEBYTECODE='1', PYTEST_DISABLE_PLUGIN_AUTOLOAD='1')
    command = [sys.executable, '-B', '-m', 'tools.current_release_qa', 'worker', mode, str(result), expected_source]
    timed_out = False
    code = None
    with log.open('xb') as handle:
        try:
            code = subprocess.run(command, cwd=root, env=env, stdout=handle,
                                  stderr=subprocess.STDOUT, timeout=timeout).returncode
        except subprocess.TimeoutExpired:
            timed_out = True
    record = {'schema': SCHEMA, 'mode': mode, 'source_sha256': expected_source,
              'exit_code': code, 'timed_out': timed_out,
              'log_sha256': composition.file_sha(log),
              'worker_sha256': composition.file_sha(result) if result.is_file() and not result.is_symlink() else None,
              'post_source_sha256': source_sha(root)}
    _write(run, record)
    return record


def _valid_collection(nodes):
    return (type(nodes) is list and bool(nodes) and all(type(n) is str and n for n in nodes)
            and len(set(nodes)) == len(nodes))


def verify_dual(report_dir, *, expected_source, expected_collection):
    """Check exact current collection, all phases/subtests, source and raw log binding."""
    out = {'schema': SCHEMA, 'gate': 'FAIL', 'scope': 'QA_EVIDENCE_CONSISTENCY_ONLY',
           'release_approved': False, 'installable': False, 'build_evidence_generated': False,
           'real_test_executions_verified': False, 'source_sha256': expected_source, 'errors': [], 'suites': {}}
    errors = out['errors']
    if (not isinstance(expected_source, str) or not re.fullmatch(r'[0-9a-f]{64}', expected_source)
            or not _valid_collection(expected_collection)):
        errors.append('INDEPENDENT_EXPECTATION_INVALID')
        return out
    expected_set = set(expected_collection)
    subtest_counts = {}
    for mode in MODES:
        try:
            folder = Path(report_dir)
            run, _ = _json(folder / (mode + '.run.json'))
            worker, worker_hash = _json(folder / (mode + '.worker.json'))
            log = _read(folder / (mode + '.log'))
        except (OSError, ValueError, TypeError, UnicodeError):
            errors.append('SUITE_EVIDENCE_UNREADABLE:' + mode)
            continue
        if (set(run) != {'schema', 'mode', 'source_sha256', 'post_source_sha256', 'exit_code', 'timed_out', 'log_sha256', 'worker_sha256'} or
                set(worker) != {'schema', 'mode', 'warning_mode', 'args', 'source_sha256', 'post_source_sha256', 'collection', 'deselected', 'collection_errors', 'results', 'completed', 'exit_code'} or
                run.get('schema') != SCHEMA or run.get('mode') != mode or
                type(run.get('exit_code')) is not int or run['exit_code'] != 0 or run.get('timed_out') is not False or
                worker.get('schema') != SCHEMA or worker.get('mode') != mode or
                worker.get('completed') is not True or type(worker.get('exit_code')) is not int or worker['exit_code'] != 0):
            errors.append('SUITE_COMPLETION_INVALID:' + mode)
        if any(record.get(key) != expected_source for record in (run, worker)
               for key in ('source_sha256', 'post_source_sha256')):
            errors.append('SUITE_SOURCE_MISMATCH:' + mode)
        if (run.get('worker_sha256') != worker_hash or run.get('log_sha256') != hashlib.sha256(log).hexdigest() or
                re.findall(rb'^ZEC_CURRENT_QA_WORKER_EXIT=(\d+)\r?$', log, re.M) != [b'0']):
            errors.append('SUITE_RAW_BINDING_INVALID:' + mode)
        if worker.get('warning_mode') != MODES[mode] or worker.get('args') != args_for(mode):
            errors.append('SUITE_WARNING_MODE_INVALID:' + mode)
        if (worker.get('collection') != expected_collection or worker.get('deselected') != [] or
                worker.get('collection_errors') != []):
            errors.append('SUITE_COLLECTION_INVALID:' + mode)
        phases, subtests = Counter(), Counter()
        results = worker.get('results')
        if type(results) is not list:
            errors.append('SUITE_RESULT_SCHEMA_INVALID:' + mode)
            continue
        for result in results:
            if (type(result) is not dict or type(result.get('nodeid')) is not str or result['nodeid'] not in expected_set or
                    result.get('phase') not in ('setup', 'call', 'teardown') or
                    type(result.get('subtest')) is not bool or result.get('outcome') != 'passed' or result.get('xfail') is not False):
                errors.append('SUITE_NONPASS_OR_INVALID_RESULT:' + mode)
                continue
            if result['subtest']:
                if result['phase'] != 'call':
                    errors.append('SUITE_SUBTEST_PHASE_INVALID:' + mode)
                subtests[result['nodeid']] += 1
            else:
                phases[result['nodeid'], result['phase']] += 1
        if phases != Counter((n, p) for n in expected_collection for p in ('setup', 'call', 'teardown')):
            errors.append('SUITE_PHASE_INVENTORY_MISMATCH:' + mode)
        subtest_counts[mode] = subtests
        out['suites'][mode] = {'tests': len(expected_collection), 'subtests': sum(subtests.values()),
                               'warning_mode': MODES[mode]}
    if len(subtest_counts) != 2 or subtest_counts.get('regular') != subtest_counts.get('strict'):
        errors.append('DUAL_SUBTEST_INVENTORY_MISMATCH')
    out['errors'] = sorted(set(errors))
    out['gate'] = 'PASS' if not errors else 'FAIL'
    return out


def compare_quality_findings(baseline, current, *, expected_source, review_date):
    """Compare reviewed normalized findings, not raw tool authenticity or QA PASS.

    Callers must verify actual complete tool runs, exact input scope and raw
    reports independently. Profiles include tool/version/config/scope digests.
    Context hashes are semantic identities, not line numbers. Exceptions expire.
    """
    result = {'scope': 'QUALITY_COMPARISON_ONLY', 'status': 'BLOCKED',
              'release_approved': False, 'new_or_unaccepted': [], 'resolved': []}
    try:
        profile_keys = {'tool', 'version', 'config_sha256', 'scope_sha256'}
        def digest(value):
            return isinstance(value, str) and re.fullmatch(r'[0-9a-f]{64}', value) is not None
        def valid_profile(profile):
            return (type(profile) is dict and set(profile) == profile_keys
                    and all(isinstance(profile[k], str) and profile[k].strip() for k in ('tool', 'version'))
                    and all(digest(profile[k]) for k in ('config_sha256', 'scope_sha256')))
        def valid_report(report):
            return (type(report) is dict and report.get('status') == 'COMPLETE'
                    and valid_profile(report.get('profile'))
                    and digest(report.get('source_sha256')) and digest(report.get('raw_sha256'))
                    and type(report.get('findings')) is list)
        def key(finding):
            if type(finding) is not dict or type(finding.get('critical')) is not bool:
                raise ValueError('INVALID_FINDING')
            path = composition.safe_path(finding['path'])
            rule, context = finding['rule'], finding['context_sha256']
            if not isinstance(rule, str) or not rule.strip() or not digest(context):
                raise ValueError('INVALID_FINDING_IDENTITY')
            return (path, rule, context)
        if (not valid_report(baseline) or not valid_report(current)
                or baseline.get('reviewed') is not True
                or baseline['profile'] != current['profile']
                or not digest(expected_source) or current['source_sha256'] != expected_source
                or type(review_date) is not date):
            return result
        accepted, prior, observed, critical = Counter(), Counter(), Counter(), Counter()
        for finding in baseline['findings']:
            identity = key(finding)
            prior[identity] += 1
            exception = finding.get('exception')
            if finding['critical'] or exception is None:
                continue
            if (type(exception) is not dict or set(exception) != {'owner', 'reason', 'review_until'}
                    or not all(isinstance(exception[k], str) and exception[k].strip()
                               for k in ('owner', 'reason', 'review_until'))):
                raise ValueError('INVALID_EXCEPTION')
            if date.fromisoformat(exception['review_until']) >= review_date:
                accepted[identity] += 1
        for finding in current['findings']:
            identity = key(finding)
            observed[identity] += 1
            if finding['critical']:
                critical[identity] += 1
        # Any current critical finding is unaccepted regardless of its prior
        # occurrence or even an incorrectly granted historical exception.
        unaccepted = (observed - accepted) | critical
        def rows(counts):
            return [{'path': k[0], 'rule': k[1], 'context_sha256': k[2], 'count': count}
                    for k, count in sorted(counts.items()) if count > 0]
        result.update(status='FAIL' if unaccepted else 'PASS',
                      new_or_unaccepted=rows(unaccepted), resolved=rows(prior - observed))
    except (KeyError, TypeError, ValueError, composition.CompositionError):
        # Invalid or incompatible evidence is not a successful comparison.
        pass
    return result


if __name__ == '__main__':
    # Internal subprocess entry point. The public release entrypoint and exit
    # integration remain separate from this worker/evidence contract.
    if len(sys.argv) != 5 or sys.argv[1] != 'worker':
        raise SystemExit('Use run_suite with a clean source extract and an independent digest.')
    raise SystemExit(worker(sys.argv[2], Path(sys.argv[3]), sys.argv[4]))
