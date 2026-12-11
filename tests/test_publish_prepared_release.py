# SPDX-License-Identifier: AGPL-3.0-or-later
import copy
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import zipfile

import pytest
from tools import publish_prepared_release as pub


def git(cwd, *args):
    return subprocess.check_output(['git', *args], cwd=cwd, text=True, stderr=subprocess.DEVNULL).strip()


@pytest.fixture
def preparation(tmp_path):
    source = tmp_path / 'source'; source.mkdir()
    git(source, 'init', '-b', 'main')
    git(source, 'config', 'user.name', 'Synthetic Test'); git(source, 'config', 'user.email', 'synthetic@example.invalid')
    (source / 'README.md').write_text('base\n'); (source / 'remove.txt').write_text('old\n')
    git(source, 'add', '.'); git(source, 'commit', '-m', 'base'); base = git(source, 'rev-parse', 'HEAD'); bt = git(source, 'rev-parse', 'HEAD^{tree}')
    remote = tmp_path / 'remote.git'; git(tmp_path, 'clone', '--bare', str(source), str(remote))
    git(source, 'checkout', '-b', 'zec-v99.0.0-publication')
    (source / 'README.md').write_text('approved\n'); (source / 'remove.txt').unlink(); (source / 'binary.dat').write_bytes(b'\x00\xff')
    git(source, 'add', '-A'); git(source, 'commit', '-m', 'prepared'); commit = git(source, 'rev-parse', 'HEAD'); tree = git(source, 'rev-parse', 'HEAD^{tree}')
    bundle = tmp_path / 'delta.bundle'; git(source, 'bundle', 'create', str(bundle), 'refs/heads/zec-v99.0.0-publication', '^' + base)
    installer = tmp_path / 'installer.zip'
    with zipfile.ZipFile(installer, 'w') as z: z.writestr('synthetic.txt', 'not installable')
    name = 'zendure_controller_v99_0_0.zip'; raw = installer.read_bytes()
    data = {name: raw, name + '.sha256': (pub.sha(raw) + '  ' + name + '\n').encode(), 'RELEASE_NOTES_DE.md': b'# synthetic test\n'}
    data['V99_0_0_EXTERNAL_RELEASE_CONTRACT.json'] = json.dumps({'version':'99.0.0','build_id':'v99.0.0-20261210','contract':{'package_sha256':pub.sha(raw)}}).encode()
    data.update({f'synthetic_{n}.png': b'synthetic image fixture' for n in ('status','graph','settings')})
    plan = dict(release='99.0.0', build_id='v99.0.0-20261210', user_publication_approval=True, security_gate='PASS', remote_parent=base,
                remote_base_tree=bt, local_prepared_commit=commit, local_prepared_tree=tree,
                assets={n: {'sha256': pub.sha(b), 'bytes': len(b)} for n, b in data.items()})
    entries = {'Source/delta.bundle': bundle.read_bytes(), pub.REPORT: json.dumps(plan).encode(), **{'Release_Assets/' + n: b for n, b in data.items()}}
    archive = tmp_path / 'preparation.zip'
    with zipfile.ZipFile(archive, 'w') as z:
        for n,b in entries.items(): z.writestr(n,b)
        z.writestr('SHA256SUMS.txt', ''.join(f'{pub.sha(b)}  {n}\n' for n,b in entries.items()))
    return archive, remote, plan


def test_package_and_real_git_bundle(preparation, tmp_path):
    archive, remote, plan = preparation
    actual, bundle, assets, notes = pub.inspect_package(archive, pub.file_sha(archive), tmp_path / 'input')
    assert actual == plan and set(p.name for p in assets.iterdir()) == set(plan['assets'])
    repo = tmp_path / 'clone'; git(tmp_path, 'clone', '--no-checkout', str(remote), str(repo))
    pub.git_import(repo, bundle, plan)
    assert git(repo, 'ls-tree', '--name-only', 'FETCH_HEAD') == 'README.md\nbinary.dat'
    with pytest.raises(ValueError, match='parent/tree mismatch'):
        pub.git_import(repo, bundle, dict(plan, local_prepared_tree='1'*40))
    with pytest.raises(ValueError, match='SHA256 mismatch'):
        pub.inspect_package(archive, '0'*64, tmp_path / 'wrong')


def test_asset_conflicts_stop():
    h = 'a'*64; expected = {'installer.zip': {'sha256': h, 'bytes': 5}, 'notes.md': {'sha256': h, 'bytes': 3}}
    r = {'assets': [{'name': 'installer.zip', 'digest': 'sha256:'+h, 'size': 5, 'state': 'uploaded'}]}
    assert pub.asset_check(r, expected, complete=False) == ['notes.md']
    with pytest.raises(ValueError, match='Missing'): pub.asset_check(r, expected, complete=True)
    r['assets'][0]['digest'] = 'sha256:'+'b'*64
    with pytest.raises(ValueError, match='Conflicting'): pub.asset_check(r, expected, complete=False)


def test_regular_cli_sequence_and_retry(preparation, tmp_path, monkeypatch):
    """Real local Git push/merge/tag, mocked gh API/CLI; no network or new repo on GitHub."""
    archive, remote, plan = preparation
    actual_call = pub.call; state = {'pr': None, 'release': None, 'bytes': {}, 'writes': []}
    def api(path, *, paginated=False):
        if path == 'user': return {'id': pub.OWNER_ID}
        if path == pub.API: return dict(id=pub.REPO_ID, full_name=pub.REPO, private=False, permissions={'push':True}, default_branch='main')
        if path.endswith('/protection'): return dict(required_pull_request_reviews={}, enforce_admins={'enabled':True}, allow_force_pushes={'enabled':False}, allow_deletions={'enabled':False})
        if '/pulls?' in path: return [copy.deepcopy(state['pr'])] if state['pr'] else []
        if path.endswith('/pulls/1'): return copy.deepcopy(state['pr'])
        if '/releases?' in path: return [copy.deepcopy(state['release'])] if state['release'] else []
        raise AssertionError(path)
    def call(*args, cwd=None):
        if args[:2] == ('git', 'clone'):
            return actual_call('git', 'clone', '--no-checkout', str(remote), args[-1], cwd=cwd)
        if args[0] == 'git':
            if args[1] == 'push': state['writes'].append(('git','push',args[-1]))
            return actual_call(*args, cwd=cwd)
        assert args[0]=='gh' and args[-2:]==('--repo',pub.REPO)
        command = args[1:3]
        if command == ('pr','create'):
            state['pr'] = dict(number=1, state='open', head={'sha':plan['local_prepared_commit'],'repo':{'id':pub.REPO_ID}},base={'sha':plan['remote_parent'],'repo':{'id':pub.REPO_ID}})
        elif command == ('pr','merge'):
            assert '--match-head-commit' in args and '--admin' not in args
            commit = git(remote,'-c','user.name=Synthetic','-c','user.email=synthetic@example.invalid','commit-tree',plan['local_prepared_tree'],'-p',plan['remote_parent'],'-p',plan['local_prepared_commit'],'-m','merge')
            git(remote,'update-ref','refs/heads/main',commit,plan['remote_parent']); state['pr'].update(state='closed',merged=True,merge_commit_sha=commit)
        elif command == ('release','create'):
            assert '--draft' in args and '--verify-tag' in args
            state['release'] = dict(id=9,tag_name='v99.0.0',draft=True,prerelease=False,body=Path(args[args.index('--notes-file')+1]).read_text(),assets=[],html_url='https://example.invalid/synthetic')
        elif command == ('release','upload'):
            assert state['release']['draft'] and '--clobber' not in args
            for filename in args[4:-2]:
                p=Path(filename); b=p.read_bytes(); state['bytes'][p.name]=b
                state['release']['assets'].append(dict(id=len(state['bytes']),name=p.name,digest='sha256:'+pub.sha(b),size=len(b),state='uploaded'))
        elif command == ('release','download'):
            dest=Path(args[args.index('--dir')+1]); assert state['release']['draft']
            for n,b in state['bytes'].items(): (dest/n).write_bytes(b)
            return ''
        elif command == ('release','edit'):
            assert '--draft=false' in args; state['release']['draft']=False
        else: raise AssertionError(args)
        state['writes'].append(command); return ''
    def readback(tag, release, expected, notes):
        assert not release['draft'] and tag=='v99.0.0'
        assert all(pub.sha(state['bytes'][n])==e['sha256'] for n,e in expected.items())
        return copy.deepcopy(release)
    monkeypatch.setattr(pub,'api',api); monkeypatch.setattr(pub,'call',call); monkeypatch.setattr(pub,'anonymous_readback',readback)
    for i in range(2):
        work=tmp_path/f'run{i}'; work.mkdir(); p,b,a,n=pub.inspect_package(archive,pub.file_sha(archive),work)
        report={}; pub.publish(p,b,a,n,work,report)
        assert report['status']=='PUBLICATION_BYTES_VERIFIED'
        if i==0: first_writes=state['writes'].copy()
        else: assert state['writes']==first_writes
    assert [w[:2] for w in first_writes] == [('git','push'),('pr','create'),('pr','merge'),('git','push'),('release','create'),('release','upload'),('release','edit')]
    assert git(remote,'rev-parse','refs/tags/v99.0.0')==state['pr']['merge_commit_sha']


def test_no_write_without_approval_or_security_pass(preparation, tmp_path, monkeypatch):
    archive, remote, plan = preparation
    work=tmp_path/'blocked'; work.mkdir(); p,b,a,n=pub.inspect_package(archive,pub.file_sha(archive),work)
    monkeypatch.setattr(pub,'check_owner_policy',lambda: pytest.fail('must stop before network'))
    for patch in [{'user_publication_approval':False}, {'security_gate':'OPEN'}]:
        with pytest.raises(ValueError, match='approval and exact public security PASS'): pub.publish(dict(p,**patch),b,a,n,work,{})
