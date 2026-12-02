# SPDX-License-Identifier: AGPL-3.0-or-later
import hashlib
from pathlib import Path
import os
import subprocess
import zipfile
import pytest
from tools.release_notes_contract import installer_contract, render_install_block, NotesContractError

ROOT=Path(__file__).resolve().parents[1]
SOURCE=(ROOT/'tools/install_zendure_controller.sh').read_text()
REPO='fixture-owner/fixture-repo'


def test_actual_installer_contract_matches_current_version_source():
    from tools.deployment_contract import read_identity
    identity=read_identity(ROOT/'version.py'); c=installer_contract(SOURCE)
    assert c['version']==identity['version']
    assert c['EXPECTED_TARGET_BUILD_ID']==identity['build_id']
    assert c['zip']=='zendure_controller_v'+identity['version'].replace('.','_')+'.zip'
    assert c['DOWNLOAD_DIR']=='/home/pi/Downloads'


@pytest.mark.parametrize('fault', ['wrong_version_argument', 'duplicate_target_version', 'missing_fresh_install_option'])
def test_source_drift_fails_closed(fault):
    if fault == 'wrong_version_argument':
        expected = installer_contract(SOURCE)['EXPECTED_VERSION_ARG']
        source = SOURCE.replace(f'EXPECTED_VERSION_ARG="{expected}"', 'EXPECTED_VERSION_ARG="wrong"', 1)
    elif fault == 'duplicate_target_version':
        expected = installer_contract(SOURCE)['EXPECTED_TARGET_VERSION']
        source = SOURCE + f'\nEXPECTED_TARGET_VERSION="{expected}"\n'
    else:
        source = SOURCE.replace('--fresh-install) FRESH_ASSERT=1; shift ;;', '--other) shift ;;', 1)
    assert source != SOURCE, fault
    with pytest.raises(NotesContractError):
        installer_contract(source)


def fixture(tmp_path, *, fault=None):
    c=installer_contract(SOURCE); data=tmp_path/'server';data.mkdir(); download=tmp_path/'Downloads';download.mkdir();bin=tmp_path/'bin';bin.mkdir();called=tmp_path/'called'; zpath=data/c['zip']
    name=c['root']
    with zipfile.ZipFile(zpath,'w') as z:
        for rel,content in {'version.py':'fixture','tools/deployment_contract.py':'fixture','tools/install_zendure_controller.sh':'printf "%s\\n" "$*" > "$CALLED"\n',c['SOURCE_MANIFEST']:'fixture'}.items():
            info=zipfile.ZipInfo(name+'/'+(rel+'/child' if fault=='required_directory' and rel=='version.py' else rel));info.create_system=3;info.external_attr=0o100644<<16;z.writestr(info,content)
        if fault=='traversal':
            info=zipfile.ZipInfo(name+'/../escape');info.create_system=3;info.external_attr=0o100644<<16;z.writestr(info,'bad')
        if fault=='symlink':
            info=zipfile.ZipInfo(name+'/symlink');info.create_system=3;info.external_attr=0o120777<<16;z.writestr(info,'../escape')
        if fault=='wrong_root':
            info=zipfile.ZipInfo('other/x');info.create_system=3;info.external_attr=0o100644<<16;z.writestr(info,'bad')
    sha=hashlib.sha256(zpath.read_bytes()).hexdigest();side=data/(c['zip']+'.sha256');side.write_text(f'{sha}  {c["zip"]}\n')
    if fault=='sidecar':side.write_text(f'{sha}  unexpected.zip\n')
    if fault=='missing_sidecar':side.unlink()
    if fault=='bad_bytes':zpath.write_bytes(zpath.read_bytes()+b'corrupt')
    if fault=='conflict':(download/c['zip']).write_text('old conflicting ZIP')
    for n,body in {'id':'echo pi','curl':'''set -eu
while [ "$#" -gt 0 ]; do
 case "$1" in https://*) url="$1"; shift;; -o) out="$2"; shift 2;; *) shift;; esac
done
cp "$SERVER/${url##*/}" "$out"'''}.items():
        p=bin/n;p.write_text('#!/bin/bash\n'+body+'\n');p.chmod(0o755)
    env=dict(os.environ,PATH=str(bin)+':'+os.environ['PATH'],SERVER=str(data),CALLED=str(called))
    return c,sha,download,called,env


def run_block(tmp_path,fresh,preflight=False,fault=None):
    c,sha,download,called,env=fixture(tmp_path,fault=fault)
    text=render_install_block(SOURCE,repository=REPO,package_sha256=sha,fresh=fresh,preflight_only=preflight)
    assert '/home/pi/Downloads' in text and 'https://github.com/'+REPO+'/releases/download/v'+c['version'] in text
    # Only fixture harness substitutes the real absolute destination; no network or live installer.
    text=text.replace('download_dir=/home/pi/Downloads','download_dir='+str(download))
    assert subprocess.run(['bash','-n'],input=text,text=True,capture_output=True).returncode==0
    proc=subprocess.run(['bash'],input=text,text=True,capture_output=True,env=env,timeout=15)
    return c,proc,called,download


@pytest.mark.parametrize('fresh,preflight',[(True,False),(False,False),(True,True),(False,True)])
def test_executable_synthetic_download_blocks(tmp_path,fresh,preflight):
    c,p,called,download=run_block(tmp_path,fresh,preflight)
    assert p.returncode==0,(p.stdout,p.stderr)
    assert called.read_text().strip()==c['EXPECTED_VERSION_ARG']+(' --fresh-install' if fresh else '')+(' --preflight-only' if preflight else '')
    assert (download/c['zip']).is_file()


@pytest.mark.parametrize('fault',['sidecar','missing_sidecar','bad_bytes','conflict','traversal','symlink','wrong_root','required_directory'])
def test_failure_before_installer(tmp_path,fault):
    c,p,called,download=run_block(tmp_path,False,fault=fault)
    assert p.returncode!=0 and not called.exists(),(p.stdout,p.stderr)
    if fault=='conflict':assert (download/c['zip']).read_text()=='old conflicting ZIP'


def test_injection_invalid_inputs():
    for repo,sha in [('x/y;touch x','0'*64),('x/y','x'*64),('../y','0'*64)]:
        with pytest.raises(NotesContractError):render_install_block(SOURCE,repository=repo,package_sha256=sha,fresh=False)
