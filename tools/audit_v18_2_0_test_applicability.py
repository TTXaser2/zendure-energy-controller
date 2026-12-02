#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Validate V18.2.0 applicability review; never silently inherit 99 exclusions.

This is a release hold/reporting gate, not a mechanism for hiding tests. The
V18.1.1 runner remains a HISTORICAL baseline, not V18.2.0 release authority.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import unittest
from pathlib import Path
# The script is executable both as a module and as tools/audit_*.py.
if str(Path(__file__).resolve().parents[1]) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.review_v18_2_0_historical_identity import verify_closed, HISTORICAL_VERSION_ONLY_INDEXES
from tools.review_v18_2_0_rc1_replacements import verify_closed as verify_candidate_closed

ROOT = Path(__file__).resolve().parents[1]
REVIEW = ROOT / 'validation/V18_2_0_RELEASE_APPLICABILITY_REVIEW.json'
ALLOWED_REVIEW = {
    'PENDING_INDEPENDENT_V18_2_0_APPLICABILITY',
    'HISTORICAL_ASSERTION_NOT_APPLICABLE',
    'REPLACED_BY_V18_2_0_CANDIDATE_TEST',
    'APPLICABLE_RESTORED_TO_SUITE',
}
CLOSED_REVIEW = ALLOWED_REVIEW - {'PENDING_INDEPENDENT_V18_2_0_APPLICABILITY'}


def _flatten(suite):
    for test in suite:
        if isinstance(test, unittest.TestSuite):
            yield from _flatten(test)
        else:
            yield test


def discover_identifiers(root: Path = ROOT) -> set[str]:
    # Identical discovery convention to the V18.1.1 historical runner.
    for path in (root, root / 'tools', root / 'tests'):
        if str(path) not in sys.path:
            sys.path.insert(0, str(path))
    suite = unittest.defaultTestLoader.discover(str(root / 'tests'), pattern='test_*.py', top_level_dir=str(root))
    return {f"{test.__class__.__module__.removeprefix('tests.')}.{test.__class__.__name__}.{test._testMethodName}"
            for test in _flatten(suite) if getattr(test, '_testMethodName', None)}


def evaluate(review: dict, baseline: dict, *, source_sha256: str, available_ids: set[str]) -> dict:
    errors = []
    if review.get('schema') != 'ZEC_V18_2_0_RELEASE_APPLICABILITY_AUDIT_V1' or review.get('release') != '18.2.0':
        errors.append('RELEASE_OR_SCHEMA_MISMATCH')
    if review.get('baseline_sha256') != source_sha256 or review.get('baseline_file') != 'validation/V18_1_1_RELEASE_APPLICABILITY.json':
        errors.append('BASELINE_PROVENANCE_MISMATCH')
    original = baseline.get('excluded', [])
    original_ids = [x['source'] for x in original]
    records = review.get('records', [])
    if not isinstance(records, list):
        records = []
        errors.append('RECORDS_NOT_LIST')
    ids = [x.get('source') for x in records if isinstance(x, dict)]
    if (len(original_ids) != baseline.get('excluded_count') or
            len(original_ids) != len(set(original_ids)) or
            len(records) != len(original_ids) or
            len(ids) != len(set(ids)) or
            set(ids) != set(original_ids) or
            review.get('expected_inherited_count') != len(original_ids)):
        errors.append('INHERITED_EXCLUSION_LOST_OR_DUPLICATED')
    original_by_id = {x['source']: x for x in original}
    pending = []
    reviewed = []
    historic_allowed_ids = {original[i-1]['source'] for i in HISTORICAL_VERSION_ONLY_INDEXES if i <= len(original)}
    for x in records:
        if not isinstance(x, dict) or not isinstance(x.get('source'), str):
            errors.append('INVALID_RECORD')
            continue
        key = x['source']
        if key not in available_ids:
            errors.append(f'EXCLUSION_TEST_NOT_DISCOVERABLE:{key}')
        if key not in original_by_id or x.get('test') != original_by_id[key]['test']:
            errors.append(f'INHERITED_IDENTITY_MISMATCH:{key}')
        status = x.get('review')
        if status not in ALLOWED_REVIEW:
            errors.append(f'INVALID_REVIEW_STATUS:{key}')
        if status == 'PENDING_INDEPENDENT_V18_2_0_APPLICABILITY':
            pending.append(key)
        elif status in CLOSED_REVIEW:
            # Every closed exception needs a candid, case-specific disposition,
            # evidence file and executable replacement for removed requirements.
            evidence = x.get('evidence')
            reason = x.get('rationale')
            if not reason or len(reason.strip()) < 30 or 'Inherited V18.1.1 exclusion;' in reason:
                errors.append(f'CLOSED_WITHOUT_INDEPENDENT_RATIONALE:{key}')
            if not isinstance(evidence, list) or not evidence:
                errors.append(f'CLOSED_WITHOUT_EVIDENCE:{key}')
            else:
                for item in evidence:
                    if not isinstance(item, str) or not item or Path(item).is_absolute() or '..' in Path(item).parts or not (ROOT / item).is_file():
                        errors.append(f'CLOSED_WITH_UNVERIFIABLE_EVIDENCE:{key}')
            if status == 'HISTORICAL_ASSERTION_NOT_APPLICABLE':
                if key not in historic_allowed_ids:
                    errors.append(f'UNAPPROVED_HISTORICAL_CLOSURE:{key}')
                errors.extend(verify_closed(x))
            if status == 'REPLACED_BY_V18_2_0_CANDIDATE_TEST':
                errors.extend(verify_candidate_closed(x))
                replacements = x.get('replacement_tests')
                if not isinstance(replacements, list) or not replacements or not all(isinstance(p,str) and p.startswith('tests/') for p in replacements):
                    errors.append(f'CLOSED_WITHOUT_REPLACEMENT:{key}')
            reviewed.append(key)
    return {'schema':'ZEC_V18_2_0_RELEASE_APPLICABILITY_AUDIT_RESULT_V1',
            'baseline_exclusions':len(original_ids),'review_records':len(records),
            'pending_review':len(pending),'reviewed':len(reviewed),
            'errors':sorted(set(errors)),
            'inventory_gate':'PASS' if not errors else 'FAIL',
            'release_applicability_gate':'PASS' if not errors and not pending else 'RELEASE_HOLD',
            'release_hold':bool(errors or pending),
            'pending_ids':pending}


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path)
    args=parser.parse_args(argv)
    try:
        baseline_path=ROOT/'validation/V18_1_1_RELEASE_APPLICABILITY.json'
        baseline=json.loads(baseline_path.read_text())
        review=json.loads(REVIEW.read_text())
        result=evaluate(review,baseline,source_sha256=hashlib.sha256(baseline_path.read_bytes()).hexdigest(),available_ids=discover_identifiers())
    except (OSError,ValueError,KeyError) as exc:
        result={'inventory_gate':'FAIL','release_applicability_gate':'RELEASE_HOLD','release_hold':True,'errors':[str(exc)]}
    if args.output:
        args.output.parent.mkdir(parents=True,exist_ok=True)
        args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(result,ensure_ascii=False,indent=2))
    return 0 if result['inventory_gate']=='PASS' else 2


if __name__=='__main__':
    raise SystemExit(main())
