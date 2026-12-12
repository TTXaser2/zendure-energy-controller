# SPDX-License-Identifier: AGPL-3.0-or-later
import hashlib
import json
from pathlib import Path
import pytest
from tools import deployment_contract as dc, release_package

NAME='V18_3_0_SOURCE_MANIFEST.sha256'


def sample(root):
    (root/'tools').mkdir();(root/'version.py').write_text('fixture version');(root/'tools'/'install_zendure_controller.sh').write_text('fixture installer')
    m=root/NAME
    m.write_text(''.join(f'{hashlib.sha256(p.read_bytes()).hexdigest()}  ./{p.relative_to(root).as_posix()}\n' for p in sorted(root.rglob('*')) if p.is_file()))
    return m


def verify(root):
    return dc.verify_source_manifest(root=root,manifest_name=NAME)


def test_current_manifest_exact_and_legacy_compatibility(tmp_path):
    m=sample(tmp_path);assert verify(tmp_path)['ok']
    (tmp_path/'unexpected.txt').write_text('unmanifested');r=verify(tmp_path)
    assert not r['ok'] and any(e['reason']=='UNLISTED_PACKAGE_FILE' for e in r['errors'])
    # Older archived manifests retain their original checking contract.
    old=tmp_path/'V18_2_0_SOURCE_MANIFEST.sha256';old.write_bytes(m.read_bytes())
    assert dc.verify_source_manifest(root=tmp_path,manifest_name=old.name)['ok']
    assert not dc.verify_source_manifest(root=tmp_path,manifest_name=old.name,require_complete=True)['ok']


@pytest.mark.parametrize('name',['../outside','/etc/passwd','tools//x','tools/../x','././version.py','tools\\x','x:ads','.'])
def test_malformed_manifest_paths_are_rejected_before_external_read(tmp_path,name):
    m=sample(tmp_path);m.write_text(m.read_text()+f'{"0"*64}  {name}\n')
    assert not verify(tmp_path)['ok']


def test_tampered_missing_duplicate_manifest_and_no_self_hash(tmp_path):
    m=sample(tmp_path);old=m.read_text();f=tmp_path/'version.py';f.write_text('tamper');assert not verify(tmp_path)['ok'];f.unlink();assert not verify(tmp_path)['ok']
    f.write_text('fixture version');m.write_text(old+old.splitlines()[0]+'\n');assert not verify(tmp_path)['ok']
    m.write_text(old+f'{"0"*64}  ./{NAME}\n');assert not verify(tmp_path)['ok']


def test_symlink_ancestor_file_and_manifest_rejected(tmp_path):
    root=tmp_path/'root';root.mkdir();m=sample(root);outside=tmp_path/'outside';outside.mkdir();(outside/'secret').write_text('fixture')
    (root/'link').symlink_to(outside,target_is_directory=True);assert not verify(root)['ok'];(root/'link').unlink()
    (root/'link').symlink_to(outside/'secret');assert not verify(root)['ok'];(root/'link').unlink()
    m.rename(outside/'manifest');m.symlink_to(outside/'manifest');assert not verify(root)['ok']


def test_case_collisions_fail(tmp_path):
    sample(tmp_path);(tmp_path/'VERSION.PY').write_text('collision');assert not verify(tmp_path)['ok']


def test_legacy_zip_verifier_cannot_claim_new_gate(tmp_path):
    from zipfile import ZipFile
    p=tmp_path/'fixture.zip'
    with ZipFile(p,'w') as z:
        z.writestr('zendure_controller_v18_3_0/version.py','fixture')
        z.writestr('zendure_controller_v18_3_0/tools/install_zendure_controller.sh','fixture')
    assert release_package.verify_zip(p,'18.3.0')['errors']==['A7_EXPLICIT_COMPOSITION_PLAN_REQUIRED']


def test_installed_scope_does_not_enumerate_or_read_user_data(tmp_path, monkeypatch):
    sample(tmp_path)
    (tmp_path/'config.json').write_text('preserved configuration')
    (tmp_path/'logs').mkdir(); (tmp_path/'logs'/'measurements.sqlite3').write_bytes(b'preserved database')
    (tmp_path/'__pycache__').mkdir(); (tmp_path/'__pycache__'/'version.pyc').write_bytes(b'cache')
    assert not verify(tmp_path)['ok']
    original_hash = dc._sha256_file
    def hash_only_immutable(p):
        assert p.relative_to(tmp_path).as_posix() in {'version.py','tools/install_zendure_controller.sh'}
        return original_hash(p)
    def no_walk(*a, **kw):
        raise AssertionError('Installed tree must not enumerate runtime files')
    monkeypatch.setattr(dc, '_sha256_file', hash_only_immutable)
    monkeypatch.setattr(dc.os, 'walk', no_walk)
    r=dc.verify_source_manifest(root=tmp_path, manifest_name=NAME, installed_tree=True)
    assert r['ok'] and r['scope']=='INSTALLED_IMMUTABLE_FILES' and not r['complete_inventory_required']
    (tmp_path/'version.py').write_text('tampered')
    assert not dc.verify_source_manifest(root=tmp_path, manifest_name=NAME, installed_tree=True)['ok']


def test_installed_scope_rejects_symlink_ancestor_and_case_alias(tmp_path):
    root=tmp_path/'root';root.mkdir();m=sample(root)
    (root/'tools').rename(tmp_path/'outside');(root/'tools').symlink_to(tmp_path/'outside',target_is_directory=True)
    assert not dc.verify_source_manifest(root=root,manifest_name=NAME,installed_tree=True)['ok']
    (root/'tools').unlink();(tmp_path/'outside').rename(root/'tools')
    m.write_text(m.read_text()+f'{"0"*64}  Tools/extra.py\n')
    r=dc.verify_source_manifest(root=root,manifest_name=NAME,installed_tree=True)
    assert any(x['reason']=='CASE_COLLISION' for x in r['errors'])
    with pytest.raises(ValueError,match='CONFLICTING_MANIFEST_SCOPES'):
        dc.verify_source_manifest(root=root,manifest_name=NAME,require_complete=True,installed_tree=True)


def test_real_installer_manifest_helper_staged_and_installed(tmp_path):
    import shutil, subprocess, re, os
    project=Path(__file__).resolve().parents[1]
    staged=tmp_path/'staged'; staged.mkdir(); sample(staged)
    shutil.copy2(project/'tools/deployment_contract.py',staged/'tools/deployment_contract.py')
    assert dc.build_source_manifest(root=staged,manifest_name=NAME)['ok']
    target=tmp_path/'target';shutil.copytree(staged,target)
    (target/'config.json').write_text('preserved');(target/'logs').mkdir();(target/'logs'/'x.sqlite3').write_text('preserved')
    source=(project/'tools/install_zendure_controller.sh').read_text()
    helper=re.search(r'^verify_manifest_at\(\) \{\n.*?^\}',source,re.M|re.S).group()
    env=dict(os.environ,STAGED_ROOT=str(staged),TARGET=str(target),SOURCE_MANIFEST=NAME,MANIFEST_FAILURE_REPORT=str(tmp_path/"manifest_failure.json"))
    def invoke(argument):
        return subprocess.run(['bash','-c',helper+'\nverify_manifest_at "$'+argument+'"'],env=env,capture_output=True)
    assert invoke('STAGED_ROOT').returncode==0
    assert invoke('TARGET').returncode==0
    (staged/'unexpected.txt').write_text('extra');assert invoke('STAGED_ROOT').returncode!=0
    (target/'version.py').write_text('tampered')
    # Corrupted target verifier must never execute. Staged verifier reports
    # exact immutable mismatches into the persistent installer log (stderr).
    (target/'tools/deployment_contract.py').write_text('raise RuntimeError("TARGET_VERIFIER_EXECUTED")')
    result=invoke('TARGET')
    assert result.returncode==1
    assert b'MANIFEST_VERIFICATION_FAILED rc=1' in result.stderr
    assert b'TARGET_VERIFIER_EXECUTED' not in result.stderr
    report=json.loads(result.stderr.decode().split('\n',1)[1])
    assert {e['path'] for e in report['errors']}=={'version.py','tools/deployment_contract.py'}
    assert all(e['reason']=='SHA256_MISMATCH' for e in report['errors'])
    assert json.loads((tmp_path/'manifest_failure.json').read_text())==report
    # A target manifest cannot redefine the candidate identity.
    (target/NAME).write_text('tampered')
    result=invoke('TARGET')
    assert result.returncode==1 and b'MANIFEST_IDENTITY_MISMATCH' in result.stderr
    assert (target/'config.json').read_text()=='preserved'
