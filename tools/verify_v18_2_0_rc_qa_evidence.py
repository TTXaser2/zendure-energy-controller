#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Bind two pre-freeze QA worker/log sets to a verified V18.2.0 checkpoint ZIP.

Pure read-only verifier. PASS proves the supplied files agree, NOT that fake
unit-test fixture data came from executed tests, and NEVER approves a release.
The actual full-source CRC and manifest are verified in the immutable ZIP.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import zipfile

ROOT_PREFIX = 'zendure_controller_v18_2_0_dev/'
SCHEMA = 'ZEC_V18_2_0_RC_QA_BINDING_V1'
DUAL_SCHEMA = 'ZEC_V18_2_0_RC_DUAL_QA_V1'
LOG_LIMIT = 4 * 1024 * 1024
JSON_LIMIT = 128 * 1024
ZIP_LIMIT = 100 * 1024 * 1024


def safe_read(path: Path, maximum: int) -> bytes:
    path = Path(path)
    if path.is_symlink() or not path.is_file() or path.stat().st_size > maximum:
        raise ValueError('FILE_MISSING_SYMLINK_OR_OVERSIZE')
    return path.read_bytes()


def read_json(path: Path) -> tuple[dict,bytes]:
    data = safe_read(path, JSON_LIMIT)
    obj = json.loads(data)
    if type(obj) is not dict:
        raise ValueError('JSON_NOT_OBJECT')
    return obj,data


def verify_source_archive(path: Path) -> tuple[str,list[str]]:
    raw = safe_read(path, ZIP_LIMIT)
    digest=hashlib.sha256(raw).hexdigest()
    with zipfile.ZipFile(path) as z:
        if z.testzip() is not None:
            raise ValueError('ZIP_CRC_FAIL')
        members=z.namelist()
        if not members or any(not x.startswith(ROOT_PREFIX) or x.endswith('/') for x in members):
            raise ValueError('CHECKPOINT_CANONICAL_ROOT_INVALID')
        manifests=[x for x in members if re.fullmatch(r''+re.escape(ROOT_PREFIX)+r'docs/releases/v18\.2\.0/CP\d+_FULLTREE_MANIFEST\.sha256',x)]
        if len(manifests)!=1:  # One CURRENT manifest; older manifests are also retained.
            # Historical manifests from prior CPs are expected. Select highest.
            if not manifests:
                raise ValueError('CHECKPOINT_MANIFEST_MISSING')
        current=max(manifests,key=lambda x:int(re.search(r'/CP(\d+)_',x).group(1)))
        entries=z.read(current).decode('utf-8').splitlines()
        if len(entries)+1 != len(members):
            raise ValueError('CHECKPOINT_MANIFEST_COUNT_MISMATCH')
        checked=set()
        for entry in entries:
            digest_expected,rel=entry.split('  ',1)
            name=ROOT_PREFIX+rel
            if name in checked or name not in members:
                raise ValueError('CHECKPOINT_MANIFEST_MISSING_ENTRY')
            checked.add(name)
            if hashlib.sha256(z.read(name)).hexdigest()!=digest_expected:
                raise ValueError('CHECKPOINT_MANIFEST_HASH_MISMATCH:'+rel)
        if len(checked)+1!=len(members):
            raise ValueError('CHECKPOINT_MANIFEST_UNTRACKED_ENTRY')
        identity=z.read(ROOT_PREFIX+'version.py').decode('utf-8')
        installer=z.read(ROOT_PREFIX+'tools/install_zendure_controller.sh').decode('utf-8')
        if not re.search(r'^APP_VERSION\s*=\s*[\'\"]18\.2\.0[\'\"]',identity,re.M):
            raise ValueError('CHECKPOINT_NOT_V18_2_0')
        if 'ZEC_V18_2_0_RC1_RELEASE_HOLD=1' not in installer or 'exit 78' not in installer:
            raise ValueError('CHECKPOINT_RELEASE_HOLD_NOT_ENFORCED')
    return digest,entries


def check(checkpoint_zip: Path, dual_report: Path, report_dir: Path) -> dict:
    out={'schema':SCHEMA,'gate':'FAIL','scope':'CHECKPOINT_PRE_FREEZE_QA_PROVENANCE_ONLY',
         'release_approved':False,'installable':False,'build_evidence_generated':False,
         'real_test_executions_verified':False,'errors':[],'suites':[]}
    errors=out['errors']
    try:
        digest,entries=verify_source_archive(checkpoint_zip)
    except (OSError,ValueError,KeyError,zipfile.BadZipFile) as exc:
        errors.append('CHECKPOINT_ARCHIVE_INVALID:'+str(exc))
        return out
    out['checkpoint_sha256']=digest
    out['checkpoint_manifest_entries']=len(entries)
    try:
        report,raw=read_json(dual_report)
    except (OSError,ValueError,TypeError):
        errors.append('DUAL_REPORT_UNREADABLE')
        return out
    out['dual_report_sha256']=hashlib.sha256(raw).hexdigest()
    if (report.get('schema')!=DUAL_SCHEMA or report.get('gate')!='PASS'
            or report.get('release_approved') is not False
            or report.get('build_evidence_generated') is not False
            or report.get('errors')!=[]):
        errors.append('DUAL_REPORT_NOT_VALID_PRE_FREEZE_PASS')
    if report.get('checkpoint_sha256')!=digest:
        errors.append('DUAL_REPORT_CHECKPOINT_HASH_MISMATCH')
    suites=report.get('suites')
    if type(suites) is not list or len(suites)!=2:
        errors.append('DUAL_REPORT_SUITE_SET_INVALID')
        return out
    for i,label in enumerate(('regular','strict')):
        mode='default' if i==0 else 'error::ResourceWarning'
        suite=suites[i]
        if type(suite) is not dict:
            errors.append('SUITE_NOT_OBJECT:'+label)
            continue
        complete=(suite.get('status')=='PASS' and suite.get('exit_code')==0
                  and suite.get('complete') is True and suite.get('timed_out') is False
                  and suite.get('errors')==0 and suite.get('failures')==0
                  and suite.get('warnings_mode')==mode
                  and type(suite.get('tests')) is int and suite['tests']>0
                  and type(suite.get('subtests')) is int and suite['subtests']>=0)
        if not complete:
            errors.append('SUITE_COMPLETION_INVALID:'+label)
            continue
        try:
            raw_log=safe_read(Path(report_dir)/(label+'.log'),LOG_LIMIT)
            worker,raw_worker=read_json(Path(report_dir)/(label+'.worker.json'))
            log=raw_log.decode('utf-8',errors='replace')
        except (OSError,ValueError,TypeError):
            errors.append('SUITE_LOG_OR_WORKER_UNREADABLE:'+label)
            continue
        for key,value in (('tests',suite['tests']),('subtests',suite['subtests']),('errors',0),('failures',0)):
            if type(worker.get(key)) is not int or worker[key]!=value:
                errors.append('SUITE_WORKER_COUNTER_MISMATCH:'+label+':'+key)
        if worker.get('completed') is not True or worker.get('warnings_mode')!=mode:
            errors.append('SUITE_WORKER_COMPLETION_INVALID:'+label)
        matches=re.findall(r'^Ran (\d+) tests in [0-9]+(?:\.[0-9]+)?s$',log,re.M)
        if matches != [str(suite['tests'])] or not re.search(r'^OK\s*$',log,re.M):
            errors.append('SUITE_RAW_LOG_COMPLETION_MISMATCH:'+label)
        if re.search(r'^FAILED\s*\(',log,re.M):
            errors.append('SUITE_RAW_LOG_FAILURE:'+label)
        out['suites'].append({'label':label,'tests':suite['tests'],'subtests':suite['subtests'],
                              'warnings_mode':mode,'log_sha256':hashlib.sha256(raw_log).hexdigest(),
                              'worker_sha256':hashlib.sha256(raw_worker).hexdigest()})
    if len(out['suites'])!=2:
        errors.append('SUITE_EVIDENCE_INCOMPLETE')
    elif ((out['suites'][0]['tests'],out['suites'][0]['subtests'])!=
          (out['suites'][1]['tests'],out['suites'][1]['subtests'])):
        errors.append('DUAL_SUITE_COUNTER_MISMATCH')
    out['gate']='PASS' if not errors else 'FAIL'
    return out
