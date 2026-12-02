#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Independent A7 installer-membership review anchor.

A composition plan proves that a tree was partitioned consistently. It cannot
prove that its own caller selected all required files. The separately reviewed
installer inventory must therefore be anchored by a previously secured digest,
not generated from the plan being checked. This module is build-side only and
never grants release, field, security or Library authorization.
"""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path

try:
    from . import package_composition as c
except ImportError:  # direct CLI invocation from tools/
    import package_composition as c

SCOPES = {'QA_CANDIDATE', 'FINAL_CANDIDATE'}


def validate_review(review, *, expected_review_sha256):
    """Check the independently pinned review and its exact schema, fail closed."""
    c.require(isinstance(expected_review_sha256, str) and c.SHA.fullmatch(expected_review_sha256),
              'REVIEW_ANCHOR_INVALID')
    c.require(isinstance(review, dict) and set(review) == {
        'schema', 'review_id', 'scope', 'version', 'build', 'reference_sha256', 'installer_files'
    }, 'REVIEW_SCHEMA')
    c.require(hashlib.sha256(c.canonical_json(review)).hexdigest() == expected_review_sha256,
              'EXTERNAL_REVIEW_HASH_MISMATCH')
    c.require(type(review['schema']) is int and review['schema'] == 1
              and isinstance(review['review_id'], str) and bool(review['review_id'].strip())
              and isinstance(review['scope'], str) and review['scope'] in SCOPES
              and isinstance(review['version'], str) and c.VERSION.fullmatch(review['version'])
              and isinstance(review['build'], str) and c.BUILD.fullmatch(review['build'])
              and isinstance(review['reference_sha256'], str) and c.SHA.fullmatch(review['reference_sha256']),
              'REVIEW_IDENTITY')
    files = review['installer_files']
    c.require(isinstance(files, dict) and bool(files), 'REVIEW_EMPTY_INSTALLER')
    c.check_paths(files)
    for name, entry in files.items():
        c.require(isinstance(entry, dict) and set(entry) == {'sha256', 'size', 'mode'}
                  and isinstance(entry['sha256'], str) and c.SHA.fullmatch(entry['sha256'])
                  and type(entry['size']) is int and entry['size'] >= 0
                  and type(entry['mode']) is int and 0 <= entry['mode'] <= 0o777,
                  'REVIEW_ENTRY_INVALID:'+name)
    mandatory = {'version.py', 'tools/install_zendure_controller.sh', 'tools/deployment_contract.py'}
    if review['scope'] == 'FINAL_CANDIDATE':
        slug = 'V' + review['version'].replace('.', '_')
        mandatory |= {slug + '_SOURCE_MANIFEST.sha256', 'validation/'+slug+'_BUILD_EVIDENCE.json'}
    c.require(mandatory <= set(files), 'REVIEW_MANDATORY_FILES_MISSING:'+repr(sorted(mandatory-set(files))))
    return files


def verify_reviewed_plan(root, plan, review, *, expected_review_sha256, require_final=False):
    """Compare selection AND required files against a separate reviewed inventory.

    A candidate may change only after a new review is explicitly pinned. Private
    evidence can grow, but must still be completely inventoried by the plan.
    """
    expected = validate_review(review, expected_review_sha256=expected_review_sha256)
    c.require(type(require_final) is bool, 'FINAL_SCOPE_ARGUMENT_INVALID')
    c.require(not require_final or review['scope'] == 'FINAL_CANDIDATE', 'FINAL_REVIEW_REQUIRED')
    c.validate_plan(plan)
    c.require((plan['version'], plan['build']) == (review['version'], review['build']),
              'PLAN_REVIEW_IDENTITY_MISMATCH')
    selected = c.members(plan, 'installer')
    missing = sorted(set(expected)-set(selected)); extra = sorted(set(selected)-set(expected))
    c.require(not missing and not extra, 'REVIEW_MEMBERSHIP_MISMATCH:missing='+repr(missing)+';extra='+repr(extra))
    c.require(set(plan['required']) == set(expected), 'REVIEW_REQUIRED_SET_MISMATCH')
    changed = sorted(name for name, entry in expected.items()
                     if entry != {key: selected[name][key] for key in ('sha256','size','mode')})
    c.require(not changed, 'REVIEW_FILE_IDENTITY_MISMATCH:'+repr(changed))
    c.check_tree(root, plan)
    return {'membership': 'PASS', 'review_scope': review['scope'],
            'review_id': review['review_id'], 'review_sha256': expected_review_sha256,
            'plan_sha256': c.plan_sha(plan), 'installer_files': len(expected),
            'evidence_files': len(c.members(plan, 'evidence')), 'source_files': len(plan['files']),
            'release_gate': 'NOT_EVALUATED'}


def verify_reviewed_archive_set(root, directory, plan, review, index, *,
                                expected_review_sha256, expected_index_sha256, require_final=False):
    result = verify_reviewed_plan(root, plan, review,
                                 expected_review_sha256=expected_review_sha256,
                                 require_final=require_final)
    result['archive_integrity'] = c.verify_index(directory, plan, index,
                                                expected_index_sha256=expected_index_sha256)['composition']
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', required=True, type=Path)
    parser.add_argument('--plan', required=True, type=Path)
    parser.add_argument('--review', required=True, type=Path)
    parser.add_argument('--expected-review-sha256', required=True)
    parser.add_argument('--require-final', action='store_true')
    args = parser.parse_args(argv)
    try:
        result = verify_reviewed_plan(args.root, json.loads(args.plan.read_text(encoding='utf-8')),
                                      json.loads(args.review.read_text(encoding='utf-8')),
                                      expected_review_sha256=args.expected_review_sha256,
                                      require_final=args.require_final)
    except (OSError, UnicodeError, ValueError, TypeError, KeyError) as exc:
        print(json.dumps({'membership': 'FAIL', 'error': str(exc), 'release_gate': 'NOT_EVALUATED'}))
        return 1
    print(json.dumps(result, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
