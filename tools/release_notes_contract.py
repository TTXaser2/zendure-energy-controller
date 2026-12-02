#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""GH5: local source-bound release command rendering, not release authorization.

Only the exact verified installer ZIP identity may be supplied by the final
release gate. This module never downloads, installs or publishes anything.
"""
from __future__ import annotations
import re
import shlex
from pathlib import Path


class NotesContractError(ValueError):
    pass


def require(ok, message):
    if not ok:
        raise NotesContractError(message)


def installer_contract(source):
    keys=('EXPECTED_VERSION_ARG','EXPECTED_SOURCE_VERSION','EXPECTED_SOURCE_BUILD_ID',
          'EXPECTED_TARGET_VERSION','EXPECTED_TARGET_BUILD_ID','SOURCE_MANIFEST','DOWNLOAD_DIR')
    result={}
    for key in keys:
        matches=re.findall(r'^'+key+r'="([^"\n]+)"$',source,re.M)
        require(len(matches)==1,'INSTALLER_LITERAL_NOT_UNIQUE:'+key)
        result[key]=matches[0]
    version=result['EXPECTED_TARGET_VERSION']; previous=result['EXPECTED_SOURCE_VERSION']
    for value in (version,previous):
        require(re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+',value),'INVALID_VERSION')
    stem='v'+version.replace('.','_')
    require(result['EXPECTED_VERSION_ARG']==stem,'VERSION_ARG_MISMATCH')
    for v,k in ((version,'EXPECTED_TARGET_BUILD_ID'),(previous,'EXPECTED_SOURCE_BUILD_ID')):
        require(re.fullmatch(re.escape('v'+v)+r'-[0-9]{8}',result[k]),'BUILD_ID_MISMATCH:'+k)
    require(result['SOURCE_MANIFEST']=='V'+version.replace('.','_')+'_SOURCE_MANIFEST.sha256','MANIFEST_ID_MISMATCH')
    require(result['DOWNLOAD_DIR']=='/home/pi/Downloads','DOWNLOAD_DIR_CONTRACT_CHANGED')
    for literal in ('ZIP="$DOWNLOAD_DIR/zendure_controller_${VERSION}.zip"',
                    'STAGED_ROOT="$STAGE_BASE/zendure_controller_${VERSION}"',
                    '--fresh-install) FRESH_ASSERT=1; shift ;;',
                    '--preflight-only) PREFLIGHT_ONLY=1; shift ;;',
                    '[ "$VERSION" = "$EXPECTED_VERSION_ARG" ]'):
        require(source.count(literal)==1,'INSTALLER_STRUCTURE_CHANGED:'+literal)
    result.update(version=version,root='zendure_controller_'+stem,zip='zendure_controller_'+stem+'.zip')
    return result


# An independent self-contained archive structure check in the published script.
# It runs after exact externally pinned SHA verification and before unzip.
ZIP_CHECK = r'''import pathlib, stat, sys, unicodedata, zipfile
archive, root, manifest = sys.argv[1:]
with zipfile.ZipFile(archive) as z:
    names = set(); exact_names = set(); spellings = {}; dirs = set()
    for i in z.infolist():
        n = i.filename; p = pathlib.PurePosixPath(n)
        if (i.orig_filename != n or not p.parts or p.is_absolute() or p.as_posix() != n or len(p.parts) < 2
            or p.parts[0] != root or '..' in p.parts or '.' in p.parts
            or '\\' in n or ':' in n or any(ord(c) < 32 or ord(c) == 127 for c in n)
            or unicodedata.normalize('NFC', n) != n or any(x.endswith((' ', '.')) for x in p.parts)
            or i.flag_bits & 1 or i.create_system != 3 or not stat.S_ISREG(i.external_attr >> 16)
            or (i.external_attr >> 16) & 0o7000):
            raise SystemExit('Unsicherer ZIP-Eintrag')
        if n.casefold() in names:
            raise SystemExit('Doppelter ZIP-Eintrag')
        names.add(n.casefold()); exact_names.add(n)
        for k in range(1, len(p.parts)+1):
            prefix = '/'.join(p.parts[:k]); key = prefix.casefold()
            if spellings.get(key, prefix) != prefix:
                raise SystemExit('ZIP-Pfadkollision')
            spellings[key] = prefix
            if k < len(p.parts): dirs.add(key)
    if names & dirs:
        raise SystemExit('ZIP-Datei-/Verzeichniskollision')
    required = {root+'/'+x for x in ('version.py', 'tools/install_zendure_controller.sh',
                                     'tools/deployment_contract.py', manifest)}
    if not required <= exact_names or z.testzip() is not None:
        raise SystemExit('ZIP-Inventar oder CRC ungueltig')'''


def render_install_block(source, *, repository, package_sha256, fresh, preflight_only=False):
    """Render one complete Bash block. Caller must verify actual release bytes.

    Existing ZIP at installer path is reused only if identical, never replaced.
    A conflict stops before invoking the installer. No remote mutation here.
    """
    c=installer_contract(source)
    require(isinstance(repository,str) and re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+',repository)
            and all(p not in {'.','..'} for p in repository.split('/')),'INVALID_REPOSITORY')
    require(isinstance(package_sha256,str) and re.fullmatch(r'[0-9a-f]{64}',package_sha256),'INVALID_PACKAGE_SHA')
    require(type(fresh) is bool and type(preflight_only) is bool,'INVALID_MODE')
    q=shlex.quote; url='https://github.com/'+repository+'/releases/download/v'+c['version']+'/'+c['zip']
    flags=(' --fresh-install' if fresh else '')+(' --preflight-only' if preflight_only else '')
    return '\n'.join([
        'set -euo pipefail',
        'umask 077',
        'download_dir='+q(c['DOWNLOAD_DIR']),
        'zip='+q(c['zip']),
        'root='+q(c['root']),
        'expected_sha='+q(package_sha256),
        'test "$(id -un)" = pi',
        'test -d "$download_dir" && test ! -L "$download_dir" && test -w "$download_dir"',
        'work="$(mktemp -d "$download_dir/zec-'+c['version']+'-XXXXXXXX")"',
        'cd "$work"',
        'curl --proto \'=https\' --proto-redir \'=https\' -fL --retry 3 '+q(url)+' -o "$zip"',
        'curl --proto \'=https\' --proto-redir \'=https\' -fL --retry 3 '+q(url+'.sha256')+' -o "$zip.sha256"',
        'printf \'%s  %s\\n\' "$expected_sha" "$zip" | cmp -s - "$zip.sha256"',
        'sha256sum -c "$zip.sha256"',
        'python3 - "$zip" "$root" '+q(c['SOURCE_MANIFEST'])+" <<'PY_ZEC_ZIP_CHECK'",
        ZIP_CHECK,
        'PY_ZEC_ZIP_CHECK',
        'unzip -tq "$zip"',
        'mkdir extracted',
        'unzip -q "$zip" -d extracted',
        '# Installer erwartet dieses Archiv direkt im Downloads-Verzeichnis.',
        'if [ -e "$download_dir/$zip" ] || [ -L "$download_dir/$zip" ]; then',
        '  test -f "$download_dir/$zip" && test ! -L "$download_dir/$zip"',
        '  cmp -s "$zip" "$download_dir/$zip"',
        'else',
        '  ln "$zip" "$download_dir/$zip"',
        'fi',
        'printf \'%s  %s\\n\' "$expected_sha" "$download_dir/$zip" | sha256sum -c -',
        'cd "extracted/$root"',
        'bash tools/install_zendure_controller.sh '+q(c['EXPECTED_VERSION_ARG'])+flags,
        '',
    ])
