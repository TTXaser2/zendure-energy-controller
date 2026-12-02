#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Validate the pinned locally served Chart.js UMD before any release.

This is a source-level contract gate, not proof of real browser rendering.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import re
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
LOCK='static/vendor/chartjs/chartjs.lock.json'

def audit(root: Path=ROOT) -> dict:
    root=Path(root)
    errors=[]
    lockpath=root/LOCK
    try:
        lock=json.loads(lockpath.read_text(encoding='utf8'))
    except (OSError,ValueError) as exc:
        return {'gate':'FAIL','error':f'LOCK_UNAVAILABLE:{exc}','release':'RELEASE_HOLD'}
    expected={'library':'Chart.js','version':'4.6.1','format':'UMD',
       'path':'static/vendor/chartjs/chart.umd.min.js','license':'MIT',
       'origin_url':'https://cdnjs.cloudflare.com/ajax/libs/Chart.js/4.6.1/chart.umd.min.js'}
    for name,value in expected.items():
        if lock.get(name)!=value:errors.append('LOCK_MISMATCH:'+name)
    path=root/expected['path']
    if not path.is_file() or path.is_symlink():
        errors.append('UMD_BUNDLE_MISSING')
    else:
        data=path.read_bytes()
        if not (100000 <= len(data) <= 2000000):errors.append('UMD_SIZE_INVALID')
        prefix=data[:4096].decode('utf8',errors='replace')
        if not re.search(r'Chart\.js\s+v4\.6\.1\b',prefix):errors.append('UMD_VERSION_HEADER_MISSING')
        if re.search(r'(?m)^\s*(?:import|export)\s+',prefix):errors.append('ES_MODULE_NOT_UMD')
        digest=hashlib.sha256(data).hexdigest()
        if lock.get('sha256')!=digest:errors.append('UMD_HASH_MISMATCH')
    lic=root/'static/vendor/chartjs/LICENSE.chartjs.txt'
    if not lic.is_file() or 'MIT License' not in lic.read_text(encoding='utf8'):
        errors.append('MIT_LICENSE_MISSING')
    page=(root/'graph_ui/page.py').read_text(encoding='utf8')
    if expected['path'].replace('static/','/static/') not in page:
        errors.append('LOCAL_GRAPH_SCRIPT_NOT_REFERENCED')
    if 'https://cdn.jsdelivr.net/npm/chart.js' in page:
        errors.append('RUNTIME_CDN_STILL_PRESENT')
    return {'gate':'PASS' if not errors else 'FAIL',
       'release':'VENDOR_GATE_ONLY_NOT_RELEASE_APPROVAL' if not errors else 'RELEASE_HOLD',
       'library':'Chart.js','expected_version':'4.6.1','bundle_present':path.is_file(),
       'errors':errors,'lock_status':lock.get('status')}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path,default=ROOT)
    p.add_argument('--output',type=Path)
    a=p.parse_args()
    result=audit(a.root)
    data=json.dumps(result,indent=2,ensure_ascii=False)+'\n'
    if a.output:a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(data,encoding='utf8')
    print(data,end='')
    return 0 if result['gate']=='PASS' else 78
if __name__=='__main__':
    raise SystemExit(main())
