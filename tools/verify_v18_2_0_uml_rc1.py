#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Technical evidence for the separate V18.2.0 RC1 UML candidate.

Never turns legacy V18.1.1's historical MANUAL_SOURCE_REVIEW_PASS into
V18.2.0 manual approval. Read-only; no installation or controller invocation.
"""
from __future__ import annotations
import argparse
import ast
import hashlib
import json
import re
import struct
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

ATLAS = Path('docs/releases/v18.2.0/uml_rc1')
LEGACY = Path('docs/architecture/uml')
HEX = re.compile(r'^[0-9a-f]{64}$')
LINK = re.compile(r'\[[^]]+\]\(([^)]+)\)')


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def bounded_file(base: Path, rel: str) -> Path | None:
    if not isinstance(rel, str) or not rel or Path(rel).is_absolute():
        return None
    path = (base / rel).resolve()
    return path if path.is_relative_to(base.resolve()) and path.is_file() else None


def check(root: Path, *, candidate: Path | None = None, verify_dot: bool = True) -> dict:
    root = root.resolve()
    base = (candidate or root / ATLAS).resolve()
    errors: list[str] = []
    legacy = root / LEGACY
    try:
        manifest = json.loads((base / 'manifest.json').read_text(encoding='utf-8'))
        original = json.loads((legacy / 'manifest.json').read_text(encoding='utf-8'))
    except (OSError, ValueError, UnicodeError) as exc:
        return {'technical_gate': 'FAIL', 'manual_gate': 'PENDING',
                'release_gate': 'RELEASE_HOLD', 'errors': ['MANIFEST_UNREADABLE:' + str(exc)]}
    version = (root / 'version.py').read_text(encoding='utf-8')
    release = re.search(r'^APP_VERSION_LABEL\s*=\s*["\']([^"\']+)', version, re.M)
    build = re.search(r'^APP_BUILD_ID\s*=\s*["\']([^"\']+)', version, re.M)
    if manifest.get('schema') != 'ZEC_V18_2_0_UML_RC1_V1':
        errors.append('SCHEMA_MISMATCH')
    if not release or manifest.get('release') != release.group(1) or manifest.get('release') != 'V18.2.0':
        errors.append('RELEASE_IDENTITY_MISMATCH')
    if not build or manifest.get('build_id') != build.group(1):
        errors.append('BUILD_IDENTITY_MISMATCH')
    if original.get('release') != 'V18.1.1' or original.get('review_gate') != 'MANUAL_SOURCE_REVIEW_PASS':
        errors.append('LEGACY_ATLAS_AUTHORITY_CHANGED')
    if manifest.get('legacy_manifest_sha256') != digest(legacy / 'manifest.json'):
        errors.append('LEGACY_MANIFEST_CHANGED')
    if manifest.get('status') != 'RC1_TECHNICAL_DRAFT' or manifest.get('manual_review') != 'PENDING':
        errors.append('UNAUTHORIZED_MANUAL_APPROVAL')
    diagrams = manifest.get('diagrams')
    if not isinstance(diagrams, list):
        diagrams = []
    ids = [x.get('id') for x in diagrams if isinstance(x, dict)]
    if ids != [f'{i:02d}' for i in range(1, 24)]:
        errors.append('DIAGRAM_INVENTORY_MISMATCH')
    inherited = {d['id']: d for d in original['diagrams']}
    counts = {'inherited': 0, 'adapted': 0, 'new': 0}
    for entry in diagrams:
        if not isinstance(entry, dict):
            errors.append('INVALID_DIAGRAM_RECORD')
            continue
        ident = entry.get('id', '?')
        expected_status = 'NEW_DRAFT' if ident == '23' else 'ADAPTED_DRAFT' if ident in ('09', '21') else 'INHERITED_SOURCE_CHECKED'
        if entry.get('status') != expected_status or entry.get('manual_review') != 'PENDING':
            errors.append('DIAGRAM_REVIEW_STATUS_INVALID:' + ident)
        counts['new' if ident == '23' else 'adapted' if ident in ('09', '21') else 'inherited'] += 1
        if entry.get('parent_release') != 'V18.1.1' or entry.get('id') != ident:
            errors.append('DIAGRAM_PARENT_MISMATCH:' + ident)
        for kind in ('source', 'rendered_svg', 'rendered_png'):
            p = bounded_file(base, entry.get(kind, ''))
            exp = entry.get(kind + '_sha256')
            if not p:
                errors.append('MISSING_OR_UNSAFE_ASSET:' + ident + ':' + kind)
                continue
            if not isinstance(exp, str) or not HEX.fullmatch(exp) or digest(p) != exp:
                errors.append('ASSET_HASH_MISMATCH:' + ident + ':' + kind)
            if kind == 'source':
                if p.suffix != '.dot':
                    errors.append('NON_DOT_CANONICAL:' + ident)
                if verify_dot:
                    try:
                        run = subprocess.run(['dot', '-Tsvg', str(p)], capture_output=True, timeout=20)
                        if run.returncode:
                            errors.append('DOT_RENDER_FAIL:' + ident)
                    except (OSError, subprocess.TimeoutExpired):
                        errors.append('DOT_RENDER_NOT_VERIFIED:' + ident)
            if kind == 'rendered_svg':
                try:
                    if not ET.parse(p).getroot().tag.endswith('svg'):
                        errors.append('SVG_ROOT_INVALID:' + ident)
                except ET.ParseError:
                    errors.append('SVG_PARSE_FAIL:' + ident)
            if kind == 'rendered_png':
                data = p.read_bytes()
                if len(data) < 24 or data[:8] != b'\x89PNG\r\n\x1a\n' or min(struct.unpack('>II', data[16:24])) < 32:
                    errors.append('PNG_INVALID:' + ident)
        parent = inherited.get(ident)
        if parent:
            for key in ('source', 'rendered_svg', 'rendered_png'):
                exp = parent[key + '_sha256']
                if entry.get('legacy_' + key + '_sha256') != exp:
                    errors.append('LEGACY_PROVENANCE_MISMATCH:' + ident + ':' + key)
                if ident not in ('09', '21') and entry.get(key + '_sha256') != exp:
                    errors.append('INHERITED_IMAGE_CHANGED:' + ident + ':' + key)
            if ident in ('09', '21') and entry.get('source_sha256') == parent['source_sha256']:
                errors.append('CONSUMER_DIAGRAM_NOT_ADAPTED:' + ident)
        evidence = entry.get('source_traces')
        if not isinstance(evidence, list) or not evidence:
            errors.append('NO_SOURCE_TRACES:' + ident)
        else:
            for trace in evidence:
                if not isinstance(trace, dict):
                    errors.append('TRACE_INVALID:' + ident)
                    continue
                symbol = trace.get('symbol')
                if not isinstance(symbol, str) or not symbol:
                    errors.append('TRACE_EMPTY:' + ident)
                    continue
                rel = symbol.split('::', 1)[0]
                p = bounded_file(root, rel)
                if not p:
                    errors.append('TRACED_SOURCE_MISSING:' + ident + ':' + rel)
                    continue
                if digest(p) != trace.get('sha256'):
                    errors.append('TRACED_SOURCE_CHANGED:' + ident + ':' + rel)
                if '::' in symbol and p.suffix == '.py':
                    try:
                        names = {n.name for n in ast.walk(ast.parse(p.read_text(encoding='utf-8')))
                                 if isinstance(n, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))}
                    except (UnicodeError, SyntaxError):
                        names = set()
                    if symbol.split('::', 1)[1] not in names:
                        errors.append('TRACED_SYMBOL_MISSING:' + ident + ':' + symbol)
    if counts != {'inherited': 20, 'adapted': 2, 'new': 1}:
        errors.append('IMPACT_COUNTS_MISMATCH')
    for required in ('INDEX.md', 'INDEX.html', 'SOURCE_AND_VISUAL_REVIEW.md'):
        if not (base / required).is_file():
            errors.append('MISSING_ATLAS_DOCUMENT:' + required)
    index = base / 'INDEX.md'
    if index.is_file():
        data = index.read_text(encoding='utf-8')
        for i in range(1, 24):
            if f'| {i:02d} |' not in data:
                errors.append('INDEX_ROW_MISSING:' + str(i))
        for link in LINK.findall(data):
            if link.startswith(('http:', 'https:')) or not bounded_file(base, link.split('#')[0]):
                errors.append('INDEX_BROKEN_LINK:' + link)
    html = base / 'INDEX.html'
    if html.is_file():
        data = html.read_text(encoding='utf-8')
        for i in range(1, 24):
            if f'{i:02d}_' not in data:
                errors.append('HTML_DIAGRAM_MISSING:' + str(i))
    # Critical: technical verification can never self-certify human source/visual approval.
    return {'technical_gate': 'PASS' if not errors else 'FAIL',
            'manual_gate': 'PENDING', 'release_gate': 'RELEASE_HOLD',
            'release': manifest.get('release'), 'build_id': manifest.get('build_id'),
            'diagrams': len(diagrams), 'impact_counts': counts, 'errors': errors}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--root', default='.')
    parser.add_argument('--no-dot', action='store_true')
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args()
    result = check(Path(args.root), verify_dot=not args.no_dot)
    print(json.dumps(result, ensure_ascii=False, indent=2) if args.json else result)
    return 0 if result['technical_gate'] == 'PASS' else 1


if __name__ == '__main__':
    raise SystemExit(main())
