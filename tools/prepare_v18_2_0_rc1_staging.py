#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Safely extract an immutable V18.2.0 RC1 checkpoint for build-host QA.

Never installs, runs deploy scripts, edits the input ZIP, or grants release PASS.
Refuses an existing destination and transient measurements/logs in the archive.
"""
from __future__ import annotations
import argparse
import json
from pathlib import Path, PurePosixPath
import shutil
import stat
import zipfile

from tools.verify_v18_2_0_rc_qa_evidence import verify_source_archive, ROOT_PREFIX


def _safe_members(z: zipfile.ZipFile) -> list[zipfile.ZipInfo]:
    members=[]
    seen=set()
    for m in z.infolist():
        name=m.filename
        rel=PurePosixPath(name)
        if (name in seen or not name.startswith(ROOT_PREFIX) or
            name.startswith('/') or '\\' in name or '..' in rel.parts or
            m.is_dir() or stat.S_ISLNK(m.external_attr>>16)):
            raise ValueError('UNSAFE_OR_DUPLICATE_ARCHIVE_MEMBER:' + name)
        seen.add(name)
        short=PurePosixPath(name).relative_to('zendure_controller_v18_2_0_dev')
        parts={x.lower() for x in short.parts}
        if (short.suffix in {'.sqlite3','.sqlite','.db','.pyc'} or
            '__pycache__' in parts or '.pytest_cache' in parts or
            'logs' in parts):
            raise ValueError('RUNTIME_ARTIFACT_NOT_PERMITTED:' + name)
        members.append(m)
    return members


def prepare(checkpoint_zip: Path, destination: Path) -> dict:
    archive=Path(checkpoint_zip)
    destination=Path(destination)
    if destination.exists() or destination.is_symlink():
        raise FileExistsError('STAGING_DESTINATION_EXISTS')
    sha,rows=verify_source_archive(archive)
    with zipfile.ZipFile(archive) as z:
        members=_safe_members(z)
        if len(members)!=len(rows)+1:
            raise ValueError('CHECKPOINT_ENTRY_COUNT_MISMATCH')
        # Both the source ZIP and destination are intentionally build-host-only.
        destination.mkdir(parents=True,exist_ok=False)
        try:
            for m in members:
                relative=PurePosixPath(m.filename).relative_to('zendure_controller_v18_2_0_dev')
                target=destination.joinpath(*relative.parts)
                target.parent.mkdir(parents=True,exist_ok=True)
                with z.open(m) as inp, target.open('wb') as out:
                    shutil.copyfileobj(inp,out,length=1024*1024)
                target.chmod((m.external_attr>>16)&0o777 or 0o644)
        except BaseException:
            shutil.rmtree(destination)
            raise
    return {'schema':'ZEC_V18_2_0_RC1_STAGING_V1',
            'gate':'PASS','release_gate':'RELEASE_HOLD','installable':False,
            'root':str(destination),'checkpoint_sha256':sha,
            'member_count':len(members),'manifest_entries_verified':len(rows),
            'real_pi_tested':False,'productive_files_mutated':False}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source-checkpoint',type=Path,required=True)
    p.add_argument('--destination',type=Path,required=True)
    args=p.parse_args()
    try:
        out=prepare(args.source_checkpoint,args.destination)
    except (OSError,ValueError,zipfile.BadZipFile) as exc:
        out={'gate':'FAIL','release_gate':'RELEASE_HOLD','installable':False,'error':str(exc)}
    print(json.dumps(out,indent=2))
    return 0 if out['gate']=='PASS' else 2

if __name__=='__main__':
    raise SystemExit(main())
