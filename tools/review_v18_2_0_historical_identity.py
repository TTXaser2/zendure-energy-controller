#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Independently inspect exact historical test methods; never approve a candidate.

Only the explicitly enumerated 17 methods are eligible for automatic source-AST
recognition as old V17.1.3 version-label literals. All safety, installer,
readiness, staged release and mixed-purpose tests remain PENDING. The V18.2.0
candidate identity/installer gate is *not* satisfied by this classification.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REVIEW = ROOT / 'validation/V18_2_0_RELEASE_APPLICABILITY_REVIEW.json'
REPORT = ROOT / 'docs/releases/v18.2.0/CP20_TEST_APPLICABILITY_SOURCE_REVIEW.json'
REPLACEMENT = 'tests/test_v18_2_0_historical_identity_review.py'
# Manually source-audited individual cases; not a category- or name-matching rule.
HISTORICAL_VERSION_ONLY_INDEXES = (
    46, 47, 51, 52, 53, 54, 55, 57, 58,
    61, 62, 63, 64, 65, 66, 74, 75,
)
LEGACY_LITERALS = frozenset(('17.1.3', 'V17.1.3', 'v17.1.3-20261022'))
VERSION_ATTRIBUTES = frozenset(('APP_VERSION', 'APP_VERSION_LABEL', 'APP_BUILD_ID'))


def locate(source: str, root: Path = ROOT) -> tuple[Path, ast.FunctionDef, str]:
    parts = source.split('.')
    if len(parts) != 3 or not all(parts):
        raise ValueError(f'BAD_TEST_ID:{source}')
    path = root / 'tests' / (parts[0] + '.py')
    text = path.read_text(encoding='utf-8')
    tree = ast.parse(text, filename=str(path))
    functions = [node for klass in tree.body if isinstance(klass, ast.ClassDef) and klass.name == parts[1]
                 for node in klass.body if isinstance(node, ast.FunctionDef) and node.name == parts[2]]
    if len(functions) != 1:
        raise ValueError(f'TEST_NOT_UNIQUE:{source}')
    fn = functions[0]
    fragment = ast.get_source_segment(text, fn)
    if fragment is None:
        raise ValueError(f'NO_SOURCE_SEGMENT:{source}')
    return path, fn, fragment


def is_pure_historical_version_assertion(fn: ast.FunctionDef) -> bool:
    """Fail closed if ANY non-staging assertion or side effect is added."""
    found_stage_branch = False
    found_assertion = False
    for statement in fn.body:
        if isinstance(statement, (ast.Import, ast.ImportFrom)):
            continue
        if isinstance(statement, ast.If):
            if found_stage_branch or statement.orelse:
                return False
            cond = statement.test
            if not (isinstance(cond, ast.Call) and isinstance(cond.func, ast.Name)
                    and cond.func.id == 'is_v18_stage' and len(statement.body) == 2):
                return False
            stage_call, return_stmt = statement.body
            if not (isinstance(stage_call, ast.Expr) and isinstance(stage_call.value, ast.Call)
                    and isinstance(stage_call.value.func, ast.Name)
                    and stage_call.value.func.id == 'assert_stage_runtime'
                    and isinstance(return_stmt, ast.Return) and return_stmt.value is None):
                return False
            found_stage_branch = True
            continue
        if not isinstance(statement, ast.Expr) or not isinstance(statement.value, ast.Call):
            return False
        call = statement.value
        if not (isinstance(call.func, ast.Attribute) and isinstance(call.func.value, ast.Name)
                and call.func.value.id == 'self' and call.func.attr in ('assertEqual', 'assertIn')
                and len(call.args) == 2 and not call.keywords):
            return False
        # No arbitrary calls, literals or values other than the old identity.
        literals = [node.value for a in call.args for node in ast.walk(a) if isinstance(node, ast.Constant)]
        if not literals or any(value not in LEGACY_LITERALS for value in literals):
            return False
        names = [node.id for a in call.args for node in ast.walk(a) if isinstance(node, ast.Name)]
        if any(name not in ('version', 'VER') for name in names):
            return False
        attrs = [node for a in call.args for node in ast.walk(a) if isinstance(node, ast.Attribute)]
        if any(not (isinstance(node.value, ast.Name) and node.value.id == 'version'
                    and node.attr in VERSION_ATTRIBUTES) for node in attrs):
            return False
        if any(isinstance(node, (ast.Call, ast.BinOp, ast.BoolOp, ast.Compare, ast.Subscript))
               for a in call.args for node in ast.walk(a)):
            return False
        found_assertion = True
    return found_stage_branch and found_assertion


def fingerprint(fragment: str) -> str:
    return hashlib.sha256(fragment.encode('utf-8')).hexdigest()


def inspect_case(record: dict, root: Path = ROOT) -> dict:
    path, fn, fragment = locate(record['source'], root)
    assertions = [ast.unparse(node.value) for node in fn.body if isinstance(node, ast.Expr)]
    return {
        'source': record['source'],
        'file': path.relative_to(root).as_posix(),
        'line': fn.lineno,
        'end_line': fn.end_lineno,
        'method_sha256': fingerprint(fragment),
        'assertions': assertions,
        'pure_historical_identity_ast': is_pure_historical_version_assertion(fn),
    }


def verify_closed(record: dict, root: Path = ROOT) -> list[str]:
    try:
        proof = inspect_case(record, root)
    except (OSError, ValueError, SyntaxError) as exc:
        return [f'IDENTITY_SOURCE_UNREADABLE:{record.get("source")}:{exc}']
    errors = []
    if not proof['pure_historical_identity_ast']:
        errors.append(f'IDENTITY_ASSERTION_CHANGED:{record["source"]}')
    if record.get('source_line') != proof['line'] or record.get('source_method_sha256') != proof['method_sha256']:
        errors.append(f'IDENTITY_SOURCE_FINGERPRINT_CHANGED:{record["source"]}')
    if REPLACEMENT not in record.get('replacement_tests', []):
        errors.append(f'IDENTITY_REPLACEMENT_MISSING:{record["source"]}')
    return errors


def build_review(review: dict, root: Path = ROOT) -> tuple[dict, dict]:
    items = review['records']
    if len(items) != 99:
        raise ValueError('EXPECTED_EXACTLY_99_HISTORICAL_RECORDS')
    curated = set(HISTORICAL_VERSION_ONLY_INDEXES)
    evidence = []
    for index, rec in enumerate(items, start=1):
        proof = inspect_case(rec, root)
        expected_historical = index in curated
        if expected_historical and not proof['pure_historical_identity_ast']:
            raise ValueError(f'NOT_PURE_LEGACY_VERSION_ASSERTION:{index}:{rec["source"]}')
        if expected_historical:
            rec['review'] = 'HISTORICAL_ASSERTION_NOT_APPLICABLE'
            rec['source_line'] = proof['line']
            rec['source_method_sha256'] = proof['method_sha256']
            rec['replacement_tests'] = [REPLACEMENT]
            rec['evidence'] = [REPORT.relative_to(root).as_posix(), REPLACEMENT]
            rec['rationale'] = (
                f'Individuell geprüfte Methode {rec["source"]} in {proof["file"]}:{proof["line"]}: '
                f'der Nicht-Staging-Pfad prüft ausschließlich die feste historische V17.1.3-' 
                f'Versions-/Label-/Buildidentität, nicht aktuelle Geräte-, Safety- oder Installerwirkung. '
                f'Der alte Identitätsliteral ist für V18.2.0 nicht anwendbar; der neue '
                f'Kandidaten-Identitäts-/Installergate bleibt gesondert RELEASE_HOLD bis zu einem echten Releasekandidaten.'
            )
        # Mixed/safety/install tests are never automatically closed by this tool.
        if not expected_historical and rec['review'] == 'HISTORICAL_ASSERTION_NOT_APPLICABLE':
            raise ValueError(f'UNAPPROVED_HISTORICAL_CLOSURE:{rec["source"]}')
        proof['review'] = rec['review']
        proof['independent_assessment'] = (
            'OLD_VERSION_LITERAL_ONLY_INAPPLICABLE_TO_V18_2_0'
            if expected_historical else
            'PENDING_CASE_SPECIFIC_CANDIDATE_OR_INSTALLER_EVIDENCE'
        )
        evidence.append(proof)
    report = {
        'schema': 'ZEC_V18_2_0_INDEPENDENT_99_SOURCE_REVIEW_CP20',
        'result': 'PARTIAL_INDEPENDENT_REVIEW / RELEASE_HOLD',
        'scope': 'Source-method-level AST provenance; candidate release identity NOT evaluated',
        'total': len(evidence),
        'historical_version_only_closed': len(curated),
        'pending': len(evidence) - len(curated),
        'cases': evidence,
    }
    return review, report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true', help='Write the independently audited individual disposition and source report')
    args = parser.parse_args()
    review = json.loads(REVIEW.read_text(encoding='utf-8'))
    updated, report = build_review(review)
    if args.apply:
        REVIEW.write_text(json.dumps(updated, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
        REPORT.write_text(json.dumps(report, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k!='cases'}, indent=2, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
