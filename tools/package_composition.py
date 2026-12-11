#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""A7/GH2 local archive composition primitives; no release authorization.

The explicit classification must be reviewed against the final tree.  A source
archive contains all classified bytes, the evidence archive all excluded bytes.
No directory-name wildcard can silently classify newly added files.  The plan
and external archive index are not placed into their own ZIPs (no hash cycle).
These primitives never install, publish or assert release/Library/field PASS.
"""
from __future__ import annotations
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import sys
import tempfile
import unicodedata
import zipfile
import zlib

CLASSES = ('installer', 'source', 'evidence')
DISPOSITIONS = {'INSTALLER', 'EVIDENCE'}
EPOCH = (1980, 1, 1, 0, 0, 0)
SHA = re.compile(r'[0-9a-f]{64}\Z')
VERSION = re.compile(r'[0-9]+\.[0-9]+\.[0-9]+\Z')
BUILD = re.compile(r'[A-Za-z0-9._-]{1,128}\Z')


class CompositionError(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise CompositionError(message)


def safe_path(name):
    require(isinstance(name, str) and bool(name) and '\\' not in name and ':' not in name
            and all(ord(c) >= 32 and ord(c) != 127 for c in name), 'UNSAFE_PATH')
    p = PurePosixPath(name)
    require(bool(p.parts) and not p.is_absolute() and p.as_posix() == name and '..' not in p.parts
            and '.' not in p.parts and unicodedata.normalize('NFC', name) == name
            and all(not part.endswith((' ', '.')) for part in p.parts), f'UNSAFE_PATH:{name}')
    return name


def check_paths(names):
    seen = set(); spellings = {}; directories = set()
    for name in names:
        safe_path(name); folded = name.casefold()
        require(folded not in seen, f'DUPLICATE_OR_CASE_COLLISION:{name}')
        seen.add(folded)
        parts = name.split('/')
        for i in range(1, len(parts) + 1):
            prefix = '/'.join(parts[:i]); key = prefix.casefold()
            require(spellings.get(key, prefix) == prefix, f'CASE_COLLISION:{prefix}')
            spellings[key] = prefix
            if i < len(parts):
                directories.add(key)
    require(not seen & directories, 'FILE_DIRECTORY_COLLISION')


def sha_stream(stream):
    h = hashlib.sha256()
    for block in iter(lambda: stream.read(1024 * 1024), b''):
        h.update(block)
    return h.hexdigest()


def file_sha(path):
    with Path(path).open('rb') as f:
        return sha_stream(f)


def private_command_marker_path(name):
    return any(part.casefold() == '.zec_command_continuity.json'
               or part.casefold().startswith('.zec_command_continuity.json.')
               for part in PurePosixPath(name).parts)


def private_protection_history_path(name):
    return any(part.casefold() == '.zec_protection_history.json'
               or part.casefold().startswith('.zec_protection_history.json.')
               for part in PurePosixPath(name).parts)


def inventory(root):
    root = Path(root)
    require(root.is_dir() and not root.is_symlink(), 'ROOT_NOT_REGULAR_DIRECTORY')
    result = {}
    def walk_error(exc):
        raise CompositionError('INVENTORY_READ_ERROR') from exc
    for directory, dirs, files in os.walk(root, followlinks=False, onerror=walk_error):
        for name in sorted(dirs + files):
            p = Path(directory) / name; rel = safe_path(p.relative_to(root).as_posix())
            require(not private_command_marker_path(rel), f'PRIVATE_COMMAND_CONTINUITY:{rel}')
            require(not private_protection_history_path(rel), f'PRIVATE_PROTECTION_HISTORY:{rel}')
            st = p.lstat()
            require(stat.S_ISREG(st.st_mode) or stat.S_ISDIR(st.st_mode), f'NON_REGULAR:{rel}')
            if stat.S_ISDIR(st.st_mode):
                continue
            mode = stat.S_IMODE(st.st_mode)
            require(not mode & 0o7000, f'UNSAFE_MODE:{rel}')
            result[rel] = {'sha256': file_sha(p), 'size': st.st_size, 'mode': mode}
    check_paths(result)
    return dict(sorted(result.items()))


def canonical_json(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'),
                       allow_nan=False) + '\n').encode('utf-8')


def plan_sha(plan):
    return hashlib.sha256(canonical_json(plan)).hexdigest()


def compression_environment():
    return {'python': '.'.join(map(str, sys.version_info[:3])), 'zlib': zlib.ZLIB_RUNTIME_VERSION,
            'zip_format': 'deflate-level6-fixed1980-unix-v1'}


def create_plan(root, *, version, build, classification, required, duplicate_exceptions=()):
    """Exact reviewed paths, not a glob allowlist. No files are removed."""
    data = inventory(root)
    require(set(classification) == set(data),
            'CLASSIFICATION_MISMATCH:unreviewed=' + repr(sorted(set(data)-set(classification)))
            + '; missing=' + repr(sorted(set(classification)-set(data))))
    for name, disposition in classification.items():
        require(isinstance(disposition, dict) and set(disposition) == {'disposition','reason'},
                f'CLASSIFICATION_ENTRY_SCHEMA:{name}')
    plan = {'schema': 1, 'version': version, 'build': build, 'environment': compression_environment(),
            'required': sorted(required), 'duplicate_exceptions': list(duplicate_exceptions),
            'files': {name: dict(meta, **classification[name]) for name, meta in data.items()}}
    validate_plan(plan)
    return plan


def validate_plan(plan):
    require(isinstance(plan, dict) and set(plan) == {'schema','version','build','environment','required','duplicate_exceptions','files'}, 'PLAN_SCHEMA')
    require(plan['schema'] == 1 and isinstance(plan['version'], str) and VERSION.fullmatch(plan['version'])
            and isinstance(plan['build'], str) and BUILD.fullmatch(plan['build']), 'PLAN_IDENTITY')
    require(plan['environment'] == compression_environment(), 'BUILD_ENVIRONMENT_MISMATCH')
    files = plan['files']; require(isinstance(files, dict) and bool(files), 'EMPTY_PLAN')
    check_paths(files)
    selected = {}; duplicates = {}
    for name, entry in files.items():
        require(not private_command_marker_path(name), f'PRIVATE_COMMAND_CONTINUITY:{name}')
        require(not private_protection_history_path(name), f'PRIVATE_PROTECTION_HISTORY:{name}')
        require(isinstance(entry, dict) and set(entry) == {'sha256','size','mode','disposition','reason'}, f'ENTRY_SCHEMA:{name}')
        require(isinstance(entry['sha256'], str) and SHA.fullmatch(entry['sha256'])
                and type(entry['size']) is int and entry['size'] >= 0
                and type(entry['mode']) is int and 0 <= entry['mode'] <= 0o777
                and entry['disposition'] in DISPOSITIONS and isinstance(entry['reason'], str)
                and bool(entry['reason'].strip()), f'ENTRY_INVALID:{name}')
        if entry['disposition'] == 'INSTALLER':
            # Fail closed for known private/development classes even if mislabelled.
            parts = PurePosixPath(name).parts
            final_build_evidence = 'validation/V' + plan['version'].replace('.', '_') + '_BUILD_EVIDENCE.json'
            require((parts[0] not in {'validation','tests','.git','.github'} or name == final_build_evidence)
                    and not any(x in {'.pytest_cache','__pycache__'} for x in parts)
                    and not name.lower().endswith(('.pyc','.pyo','.zip','.tar.gz','.sqlite3','.sqlite3-wal','.sqlite3-shm'))
                    and not re.search(r'(^|/)(?:CHECKPOINT|BATCARE_CP|CP[0-9]+_).*',name,re.I), f'PRIVATE_OR_VOLATILE_INSTALLER:{name}')
            selected[name] = entry; duplicates.setdefault(entry['sha256'], []).append(name)
    require(isinstance(plan['required'], list) and len(plan['required']) == len(set(plan['required']))
            and {'version.py','tools/install_zendure_controller.sh'} <= set(plan['required']) <= set(selected), 'REQUIRED_DEPENDENCY_MISSING')
    require(bool(selected) and len(selected) < len(files), 'ARCHIVE_CLASSES_NOT_DISTINCT')
    require(isinstance(plan['duplicate_exceptions'], list), 'DUPLICATE_EXCEPTION_SCHEMA')
    allowed = {}
    for e in plan['duplicate_exceptions']:
        require(isinstance(e,dict) and set(e)=={'sha256','paths','reason'} and isinstance(e['sha256'],str)
                and SHA.fullmatch(e['sha256']) and isinstance(e['paths'],list) and isinstance(e['reason'],str)
                and e['reason'].strip() and e['sha256'] not in allowed, 'DUPLICATE_EXCEPTION_INVALID')
        require(len(e['paths']) >= 2 and len(set(e['paths'])) == len(e['paths']), 'DUPLICATE_EXCEPTION_PATHS')
        allowed[e['sha256']] = sorted(e['paths'])
    actual = {h: sorted(paths) for h, paths in duplicates.items() if len(paths)>1}
    require(actual == allowed, f'INSTALLER_DUPLICATES:actual={actual!r};reviewed={allowed!r}')
    return plan


def check_tree(root, plan):
    validate_plan(plan)
    actual = inventory(root)
    expected = {name: {k: entry[k] for k in ('sha256','size','mode')} for name,entry in plan['files'].items()}
    require(actual == expected, 'TREE_BYTES_MODES_INVENTORY_MISMATCH')


def members(plan, archive_class):
    require(archive_class in CLASSES, 'ARCHIVE_CLASS_INVALID')
    return {name: entry for name,entry in sorted(plan['files'].items())
            if archive_class == 'source' or entry['disposition'].lower() == archive_class}


def archive_root(plan, archive_class):
    stem = 'zendure_controller_v' + plan['version'].replace('.', '_')
    return stem if archive_class == 'installer' else stem + '_' + archive_class


def archive_name(plan, archive_class):
    return archive_root(plan, archive_class) + '.zip'


def member_mode(entry, archive_class):
    if archive_class == 'installer':
        return 0o755 if entry['mode'] & 0o111 else 0o644
    return entry['mode']


def verify_archive(path, plan, archive_class):
    validate_plan(plan)
    path = Path(path); prefix = archive_root(plan, archive_class) + '/'
    expected = {prefix + n:e for n,e in members(plan, archive_class).items()}
    try:
        with zipfile.ZipFile(path) as z:
            infos=z.infolist(); names=[i.filename for i in infos]
            check_paths(names)
            require(names == sorted(expected), 'ZIP_INVENTORY_OR_ORDER_MISMATCH')
            for i in infos:
                entry=expected[i.filename]
                require(i.file_size == entry['size'] and i.compress_type==zipfile.ZIP_DEFLATED
                        and i.create_system==3 and i.date_time==EPOCH and not i.flag_bits & 1
                        and i.external_attr>>16 == (stat.S_IFREG | member_mode(entry,archive_class)),
                        f'ZIP_METADATA_MISMATCH:{i.filename}')
                with z.open(i) as f:
                    require(sha_stream(f)==entry['sha256'], f'ZIP_BYTE_MISMATCH:{i.filename}')
            # ZipExtFile validates CRC during complete member reads above.
    except (OSError, zipfile.BadZipFile, RuntimeError, EOFError, zlib.error) as exc:
        raise CompositionError('ZIP_READ_OR_CRC_FAILURE') from exc
    return {'name':path.name,'class':archive_class,'sha256':file_sha(path),
            'size':path.stat().st_size,'members':len(expected)}


def build_archive(root, output_dir, plan, archive_class):
    """Local deterministic ZIP, atomic create, never overwrite a prior artifact."""
    check_tree(root, plan); root=Path(root).resolve(); out=Path(output_dir).resolve()
    require(out.is_dir() and not out.is_relative_to(root), 'OUTPUT_INSIDE_SOURCE_OR_MISSING')
    target=out/archive_name(plan,archive_class)
    require(not target.exists() and not target.is_symlink(), 'ARCHIVE_ALREADY_EXISTS')
    with tempfile.NamedTemporaryFile(dir=out, prefix='.zec-composition-',suffix='.tmp',delete=False) as f:
        tmp=Path(f.name)
    try:
        with zipfile.ZipFile(tmp,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
            for name,entry in members(plan,archive_class).items():
                info=zipfile.ZipInfo(archive_root(plan,archive_class)+'/'+name,EPOCH)
                info.create_system=3; info.external_attr=(stat.S_IFREG|member_mode(entry,archive_class))<<16
                info.compress_type=zipfile.ZIP_DEFLATED
                info._compresslevel=6  # zipfile uses per-entry level for streamed writes
                info.file_size=entry['size']
                with (root/name).open('rb') as src, z.open(info,'w') as dst:
                    shutil.copyfileobj(src,dst,length=1024*1024)
        verify_archive(tmp,plan,archive_class)
        check_tree(root,plan)
        # Atomic no-clobber publication of this LOCAL candidate file only.
        os.link(tmp,target)
    finally:
        tmp.unlink(missing_ok=True)
    return verify_archive(target,plan,archive_class)


def build_index(directory, plan):
    return {'schema':1,'plan_sha256':plan_sha(plan),'version':plan['version'],'build':plan['build'],
            'archives':{c:verify_archive(Path(directory)/archive_name(plan,c),plan,c) for c in CLASSES}}


def verify_index(directory, plan, index, *, expected_index_sha256):
    require(hashlib.sha256(canonical_json(index)).hexdigest()==expected_index_sha256,'EXTERNAL_INDEX_HASH_MISMATCH')
    require(index==build_index(directory,plan),'ARCHIVE_INDEX_MISMATCH')
    return {'composition':'VERIFIED_LOCAL_BYTES_ONLY','release_gate':'NOT_EVALUATED','plan_sha256':plan_sha(plan)}


def size_review(current_bytes, baseline_bytes, *, explanation=None):
    require(type(current_bytes) is int and type(baseline_bytes) is int and current_bytes>0 and baseline_bytes>0,'SIZE_INPUT_INVALID')
    growth=current_bytes-baseline_bytes
    return {'current_bytes':current_bytes,'baseline_bytes':baseline_bytes,'delta_bytes':growth,
            'explanation':explanation,'status':('GROWTH_REVIEW_REQUIRED' if growth>0 else 'NO_GROWTH'),
            'release_gate':'NOT_EVALUATED'}
