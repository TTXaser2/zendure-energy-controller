#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Read-only RC1 docs release guard; mismatch is BLOCKED, not a PASS.

Checks actual source-bound DOCX/PDF metadata and UML release identity. Does
not claim visual/semantic review or alter historical V18.1.1 documents.
"""
from __future__ import annotations
import hashlib
import json
from pathlib import Path
import re

ROOT=Path(__file__).resolve().parents[1]

def check(root:Path=ROOT)->dict:
    root=Path(root)
    errors=[]
    ident=(root/'version.py').read_text() if (root/'version.py').is_file() else ''
    if not re.search(r'^APP_VERSION\s*=\s*[\'\"]18\.2\.0[\'\"]',ident,re.M):
        errors.append('WRONG_RELEASE_IDENTITY')
    if not re.search(r'^APP_BUILD_ID\s*=\s*[\'\"]v18\.2\.0-20261111-rc1[\'\"]',ident,re.M):
        errors.append('WRONG_BUILD_IDENTITY')
    m=root/'docs/ZEC_Technisches_Datenblatt.release.json'
    try:meta=json.loads(m.read_text())
    except (OSError,ValueError):meta={};errors.append('DATASHEET_BINDING_MISSING_OR_INVALID')
    if (meta.get('release_version')!='18.2.0' or
        meta.get('release_label')!='V18.2.0' or
        meta.get('build_id')!='v18.2.0-20261111-rc1'):
        errors.append('DATASHEET_RELEASE_IDENTITY_MISMATCH')
    for ext in ('docx','pdf'):
        p=root/('docs/ZEC_Technisches_Datenblatt.'+ext)
        if not p.is_file() or not p.stat().st_size:
            errors.append('DATASHEET_ASSET_MISSING:'+ext)
        elif hashlib.sha256(p.read_bytes()).hexdigest()!=meta.get(ext+'_sha256'):
            errors.append('DATASHEET_ASSET_HASH_MISMATCH:'+ext)
    u=root/'docs/architecture/uml/manifest.json'
    try:uml=json.loads(u.read_text())
    except (OSError,ValueError):uml={};errors.append('UML_MANIFEST_MISSING_OR_INVALID')
    if uml.get('release')!='V18.2.0' or uml.get('build_id')!='v18.2.0-20261111-rc1':
        errors.append('UML_RELEASE_IDENTITY_MISMATCH')
    if uml.get('review_gate')!='MANUAL_SOURCE_REVIEW_PASS' or uml.get('status')!='AS_BUILT_RELEASE_APPROVED':
        errors.append('UML_MANUAL_REVIEW_NOT_PASSED')
    if not (root/'V18_2_0_SOURCE_MANIFEST.sha256').is_file():
        errors.append('FINAL_RELEASE_SOURCE_MANIFEST_MISSING')
    if not (root/'validation/V18_2_0_BUILD_EVIDENCE.json').is_file():
        errors.append('FINAL_BUILD_EVIDENCE_MISSING')
    ledger=root/'05_ZEC_BACKLOG_AND_ROADMAP.md'; snapshot=root/'docs/ZEC_Master_Backlog.md'
    if not ledger.is_file() or not snapshot.is_file() or ledger.read_bytes()!=snapshot.read_bytes():
        errors.append('BACKLOG_SOURCE_SNAPSHOT_MISMATCH')
    return {'gate':'RELEASE_HOLD' if errors else 'REVIEW_REQUIRED',
            'installable':False,'physical_field_pass':False,
            'errors':sorted(set(errors)),'release_version':'18.2.0',
            'manual_review_claimed':False}
