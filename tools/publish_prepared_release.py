#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Publish the already approved ZEC Git bundle and release assets using Git/gh.
Default: local inspection only. --execute is the normal owner publication launch
AFTER technical/Library/field/security review and explicit release approval.
Never force, delete, overwrite assets or bypass the existing main protection.
No Actions service, extra repository, token handling or persistent journal.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import tempfile
import urllib.parse
import urllib.request
import zipfile

REPO = 'TTXaser2/zendure-energy-controller'
REPO_ID = 1259816435
OWNER_ID = 111155318
OWNER_LOGIN = 'TTXaser2'
COMMIT_NAME = OWNER_LOGIN
COMMIT_EMAIL = '111155318+TTXaser2@users.noreply.github.com'
URL = 'https://github.com/' + REPO
API = 'repos/' + REPO
SHA = re.compile(r'[0-9a-f]{64}\Z')
OID = re.compile(r'[0-9a-f]{40}\Z')
NAME = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]*\Z')
REPORT = 'Private_Evidence/PUBLICATION_PREPARATION_REPORT.json'


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def file_sha(path):
    with Path(path).open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def inspect_package(archive, expected_sha, dest):
    """Use the proven V18.3.0 preparation layout; only materialize bundle/assets."""
    require(SHA.fullmatch(expected_sha) and file_sha(archive) == expected_sha, 'Publication ZIP SHA256 mismatch')
    with zipfile.ZipFile(archive) as z:
        names = z.namelist()
        require(len(names) == len(set(names)) and z.testzip() is None, 'Publication ZIP inventory/CRC mismatch')
        manifest = {}
        for line in z.read('SHA256SUMS.txt').decode('utf-8').splitlines():
            digest, name = line.split('  ', 1)
            require(SHA.fullmatch(digest) and name not in manifest, 'Invalid SHA256SUMS.txt')
            manifest[name] = digest
        require(set(manifest) == set(names) - {'SHA256SUMS.txt'}, 'Incomplete publication manifest')
        for name, digest in manifest.items():
            require(sha(z.read(name)) == digest, 'Publication member mismatch: ' + name)
        plan = json.loads(z.read(REPORT))
        version = plan['release']
        require(isinstance(version, str) and re.fullmatch(r'\d+\.\d+\.\d+', version), 'Invalid release version')
        for key in ('remote_parent', 'remote_base_tree', 'local_prepared_commit', 'local_prepared_tree'):
            require(isinstance(plan[key], str) and OID.fullmatch(plan[key]), 'Invalid ' + key)
        assets = plan['assets']
        require(isinstance(assets, dict) and assets, 'No approved release assets')
        require(all(NAME.fullmatch(n) and not n.endswith('.') for n in assets), 'Unsafe asset name')
        require(len({n.casefold() for n in assets}) == len(assets), 'Case-colliding asset names')
        require(set('Release_Assets/' + n for n in assets) == {n for n in manifest if n.startswith('Release_Assets/')}, 'Asset inventory mismatch')
        bundles = [n for n in manifest if n.startswith('Source/') and n.endswith('.bundle')]
        require(len(bundles) == 1 and NAME.fullmatch(PurePosixPath(bundles[0]).name), 'Expected one prepared Git bundle')
        installer = 'zendure_controller_v' + version.replace('.', '_') + '.zip'
        notes = [n for n in assets if n.startswith('RELEASE_NOTES') and n.endswith('.md')]
        contract_name = 'V' + version.replace('.', '_') + '_EXTERNAL_RELEASE_CONTRACT.json'
        require(len(notes) == 1 and installer in assets and installer + '.sha256' in assets and contract_name in assets
                and sum(n.endswith('.png') for n in assets) >= 3, 'Required installer/sidecar/contract/notes/screenshots missing')
        dest = Path(dest); dest.mkdir(exist_ok=True)
        bundle = dest / 'source.bundle'; bundle.write_bytes(z.read(bundles[0]))
        asset_dir = dest / 'assets'; asset_dir.mkdir()
        for name, meta in assets.items():
            raw = z.read('Release_Assets/' + name)
            require(meta['sha256'] == sha(raw) and meta['bytes'] == len(raw), 'Asset SHA/size mismatch: ' + name)
            (asset_dir / name).write_bytes(raw)
        require((asset_dir / (installer + '.sha256')).read_text(encoding='ascii').split() == [assets[installer]['sha256'], installer], 'Installer sidecar mismatch')
        contract = json.loads((asset_dir / contract_name).read_bytes())
        require(contract['version'] == version and contract['build_id'] == plan['build_id']
                and contract['contract']['package_sha256'] == assets[installer]['sha256'], 'External release contract mismatch')
        with zipfile.ZipFile(asset_dir / installer) as package:
            require(package.testzip() is None, 'Installer CRC mismatch')
    return plan, bundle, asset_dir, notes[0]


def call(*args, cwd=None):
    env = dict(os.environ, GH_HOST='github.com', GH_PROMPT_DISABLED='1', GIT_TERMINAL_PROMPT='0')
    # Do not let a caller's worktree/index override the isolated clone.
    for key in ('GIT_DIR', 'GIT_WORK_TREE', 'GIT_INDEX_FILE', 'GIT_COMMON_DIR'):
        env.pop(key, None)
    if args[0] == 'git':
        # Author/committer environment beats inherited configuration and mailmap.
        env.update(GIT_AUTHOR_NAME=COMMIT_NAME, GIT_AUTHOR_EMAIL=COMMIT_EMAIL,
                   GIT_COMMITTER_NAME=COMMIT_NAME, GIT_COMMITTER_EMAIL=COMMIT_EMAIL,
                   GIT_NO_REPLACE_OBJECTS='1')
        for key in ('GIT_AUTHOR_DATE', 'GIT_COMMITTER_DATE'):
            env.pop(key, None)
    result = subprocess.run(args, cwd=cwd, env=env, stdin=subprocess.DEVNULL, capture_output=True, encoding='utf-8', errors='replace', timeout=600)
    require(result.returncode == 0, f'{args[0]} {args[1]} failed (exit {result.returncode}); check native tool and current remote state')
    return result.stdout.strip()


def api(path, *, paginated=False):
    args = ['gh', 'api', '--method', 'GET', '--hostname', 'github.com']
    if paginated:
        args += ['--paginate', '--slurp']
    data = json.loads(call(*args, path))
    return [row for page in data for row in page] if paginated else data


def check_owner_policy():
    user, repo, protection = api('user'), api(API), api(API + '/branches/main/protection')
    require(user['id'] == OWNER_ID and repo['id'] == REPO_ID and repo['full_name'] == REPO and repo['private'] is False
            and repo['permissions']['push'] is True and repo['default_branch'] == 'main', 'Wrong owner/repository or insufficient rights')
    require(protection['required_pull_request_reviews'] is not None and protection['enforce_admins']['enabled'] is True
            and protection['allow_force_pushes']['enabled'] is False and protection['allow_deletions']['enabled'] is False,
            'Existing main protection not confirmed')


def verify_commit_identity(repo, commit):
    """Check actual Git headers, without mailmap or global user configuration."""
    require(isinstance(commit, str) and OID.fullmatch(commit), 'Invalid publication commit')
    actual = call('git', 'show', '-s', '--format=%an%x00%ae%x00%cn%x00%ce', commit, cwd=repo)
    require(actual.split('\0') == [COMMIT_NAME, COMMIT_EMAIL, COMMIT_NAME, COMMIT_EMAIL],
            'Unexpected publication commit identity')


def create_prepared_commit(repo, tree, parent, message):
    """Create one local commit object for approved bundle/reparent preparation.

    No ref update, push, history rewrite, or publication authorization.
    Caller must independently review the exact tree and final package.
    """
    require(all(isinstance(x, str) and OID.fullmatch(x) for x in (tree, parent)), 'Invalid commit tree/parent')
    require(isinstance(message, str) and message.strip(), 'Missing commit message')
    commit = call('git', '-c', 'commit.gpgsign=false', 'commit-tree', tree, '-p', parent, '-m', message, cwd=repo)
    verify_commit_identity(repo, commit)
    require(call('git', 'show', '-s', '--format=%T', commit, cwd=repo) == tree
            and call('git', 'show', '-s', '--format=%P', commit, cwd=repo) == parent,
            'Prepared Git parent/tree mismatch')
    return commit


def verify_remote_commit_identity(commit):
    """Remote account mapping is distinct from local raw headers and owner auth."""
    data = api(API + '/commits/' + commit)
    require(data.get('sha') == commit, 'Remote publication commit mismatch')
    for role in ('author', 'committer'):
        raw = data.get('commit', {}).get(role) or {}
        account = data.get(role) or {}
        require(raw.get('name') == COMMIT_NAME and raw.get('email') == COMMIT_EMAIL
                and account.get('login') == OWNER_LOGIN and account.get('id') == OWNER_ID,
                'Unexpected remote publication commit identity: ' + role)


def git_tree_inventory(repo, tree):
    """Read exact Git paths and modes, including binary blobs, without checkout."""
    require(isinstance(tree, str) and OID.fullmatch(tree), 'Invalid publication tree')
    raw = call('git', 'ls-tree', '-r', '-z', tree, cwd=repo)
    result = {}
    require(not raw or raw.endswith('\0'), 'Incomplete Git tree inventory')
    for record in raw.split('\0')[:-1]:
        meta, sep, path = record.partition('\t')
        fields = meta.split(' ')
        require(sep and len(fields) == 3, 'Malformed Git tree entry')
        mode, kind, oid = fields
        parts = PurePosixPath(path).parts
        require(path and path not in result and '\ufffd' not in path and '\\' not in path
                and not PurePosixPath(path).is_absolute() and PurePosixPath(path).as_posix() == path
                and '..' not in parts and kind == 'blob' and mode in ('100644', '100755')
                and OID.fullmatch(oid), 'Unsupported or duplicate Git tree entry')
        result[path] = {'oid': oid, 'mode': mode}
    return result


def verify_public_tree_review(repo, plan):
    """Bind the existing plan_delta result and approved deletion set to actual Git.

    This checks consistency, not authenticity of human approval or the security
    audit. Both remain independently required by the release process.
    """
    review = plan.get('public_tree_review')
    require(isinstance(review, dict), 'Explicit public tree review required')
    delta = review.get('delta')
    require(isinstance(delta, dict) and delta.get('schema') == 1
            and delta.get('status') == 'LOCAL_PLAN_ONLY'
            and delta.get('remote_write_authorized') is False
            and delta.get('expected_parent') == plan['remote_parent']
            and delta.get('expected_base_tree') == plan['remote_base_tree']
            and delta.get('desired_tree') == plan['local_prepared_tree'], 'Public tree plan identity mismatch')
    before = git_tree_inventory(repo, plan['remote_base_tree'])
    after = git_tree_inventory(repo, plan['local_prepared_tree'])
    require({'LICENSE', 'README.md'} <= set(after), 'Required public metadata missing')
    rows = delta.get('changes')
    require(isinstance(rows, list), 'Missing public tree dispositions')
    seen = set()
    for row in rows:
        require(isinstance(row, dict), 'Invalid public tree disposition')
        path = row.get('path')
        require(isinstance(path, str) and path not in seen and path in set(before) | set(after)
                and isinstance(row.get('disposition'), str) and row['disposition'].strip(),
                'Unreviewed or duplicate public path')
        seen.add(path)
        old, new = before.get(path), after.get(path)
        action = 'ADD' if old is None else 'DELETE' if new is None else 'UNCHANGED' if old == new else 'CHANGE'
        reviewed_new = row.get('after')
        require(row.get('action') == action and row.get('before') == old
                and (reviewed_new is None if new is None else isinstance(reviewed_new, dict)
                     and all(reviewed_new.get(k) == v for k, v in new.items())),
                'Public tree disposition mismatch: ' + path)
    require(seen == set(before) | set(after), 'Incomplete public tree dispositions')
    removed = {path: before[path] for path in set(before) - set(after)}
    require(review.get('approved_removals') == removed, 'Exact approved deletion inventory required')
    require(review.get('no_drop_gate') in ('PASS', 'NOT_APPLICABLE')
            and (not removed or review.get('no_drop_gate') == 'PASS'), 'No-Drop gate required for public deletions')
    return {'paths': len(after), 'removed': len(removed), 'tree': plan['local_prepared_tree']}


def git_import(repo, bundle, plan):
    def git(*args): return call('git', *args, cwd=repo)
    git('bundle', 'verify', str(bundle))
    ref = 'refs/heads/zec-v' + plan['release'] + '-publication'
    require(git('bundle', 'list-heads', str(bundle)) == plan['local_prepared_commit'] + ' ' + ref, 'Unexpected Git bundle head')
    git('fetch', str(bundle), ref)
    require(git('rev-parse', 'FETCH_HEAD') == plan['local_prepared_commit']
            and git('show', '-s', '--format=%P', 'FETCH_HEAD') == plan['remote_parent']
            and git('show', '-s', '--format=%T', 'FETCH_HEAD') == plan['local_prepared_tree']
            and git('show', '-s', '--format=%T', plan['remote_parent']) == plan['remote_base_tree'], 'Prepared Git parent/tree mismatch')
    verify_commit_identity(repo, plan['local_prepared_commit'])
    verify_public_tree_review(repo, plan)
    return ref


def release_for(tag):
    matches = [r for r in api(API + '/releases?per_page=100', paginated=True) if r['tag_name'] == tag]
    require(len(matches) <= 1, 'Multiple releases for tag')
    return matches[0] if matches else None


def asset_check(release, expected, *, complete):
    rows = release['assets']; by_name = {r['name']: r for r in rows}
    require(len(by_name) == len(rows) and set(by_name) <= set(expected), 'Unexpected or duplicate remote asset')
    for n, r in by_name.items():
        e = expected[n]
        require(r['state'] == 'uploaded' and r['size'] == e['bytes']
                and r.get('digest') == 'sha256:' + e['sha256'], 'Conflicting remote asset: ' + n)
    if complete:
        require(set(by_name) == set(expected), 'Missing release assets')
    return sorted(set(expected) - set(by_name))


def check_body(release, tag, notes):
    norm = lambda s: s.replace('\r\n', '\n').rstrip('\n')
    require(release['tag_name'] == tag and release['prerelease'] is False and norm(release['body']) == norm(notes), 'Conflicting release notes or identity')


def anonymous_readback(tag, release, expected, notes):
    # urllib has no GitHub credentials. Download actual bytes, not just digests.
    prefix = URL + '/releases/download/' + tag + '/'
    def download(url, limit):
        with urllib.request.urlopen(url, timeout=60) as response:
            require(response.status == 200 and response.url.startswith('https://'), 'Anonymous GET failed')
            raw = response.read(limit + 1)
        require(len(raw) <= limit, 'Unexpected download size')
        return raw
    for n, meta in expected.items():
        raw = download(prefix + urllib.parse.quote(n), meta['bytes'])
        require(len(raw) == meta['bytes'] and sha(raw) == meta['sha256'], 'Anonymous asset bytes mismatch: ' + n)
    public = json.loads(download('https://api.github.com/' + API + '/releases/tags/' + tag, 2_000_000))
    require(public['id'] == release['id'] and public['draft'] is False, 'Public release identity mismatch')
    check_body(public, tag, notes); asset_check(public, expected, complete=True)
    # Actual tag-bound document/image links, excluding already verified downloads.
    links = set(re.findall(r'\]\((https://[^\s)]+)\)', notes))
    for link in sorted(links):
        if link.startswith(prefix):
            require(urllib.parse.unquote(link[len(prefix):]) in expected, 'Unlisted download link: ' + link)
        elif link.startswith(URL + '/blob/' + tag + '/') or link.startswith('https://raw.githubusercontent.com/' + REPO + '/' + tag + '/'):
            with urllib.request.urlopen(link, timeout=60) as response:
                require(response.status == 200, 'Document/image link failed')
    return public


def publish(plan, bundle, assets, notes_name, work, report):
    require(plan.get('user_publication_approval') is True and plan.get('security_gate') in ('PASS', 'PUBLIC_REPOSITORY_SECURITY_GATE=PASS'),
            'Final approval and exact public security PASS required (historical packages are inspection only)')
    check_owner_policy()
    tag = 'v' + plan['release']; base = plan['remote_parent']; prepared = plan['local_prepared_commit']; tree = plan['local_prepared_tree']
    branch = 'zec-' + tag + '-publication'; ref = 'refs/heads/' + branch
    notes_path = assets / notes_name; notes = notes_path.read_text(encoding='utf-8')
    report.update(tag=tag, prepared_commit=prepared, tree=tree, stage='source_sync')
    repo = work / 'git'; call('git', 'clone', '--no-checkout', URL + '.git', str(repo))
    git_import(repo, bundle, plan)
    report['public_tree_review'] = 'PASS'
    def git(*args): return call('git', *args, cwd=repo)
    def gh(*args): return call('gh', *args, '--repo', REPO, cwd=repo)
    def remote(ref):
        raw = git('ls-remote', 'origin', ref)
        if not raw: return None
        oid, name = raw.split('\t', 1)
        require(OID.fullmatch(oid) and name == ref, 'Unexpected remote ref')
        return oid
    def main(): return remote('refs/heads/main')
    def merge_match(commit):
        git('fetch', 'origin', 'main')
        return (git('rev-parse', 'FETCH_HEAD') == commit and git('show', '-s', '--format=%P', commit) == base + ' ' + prepared
                and git('show', '-s', '--format=%T', commit) == tree)
    def prs():
        rows = api(API + '/pulls?state=all&base=main&head=' + urllib.parse.quote('TTXaser2:' + branch, safe='') + '&per_page=100', paginated=True)
        require(len(rows) <= 1, 'Ambiguous PR history')
        if rows:
            p = rows[0]
            require(p['head']['sha'] == prepared and p['head']['repo']['id'] == REPO_ID and p['base']['repo']['id'] == REPO_ID, 'PR identity conflict')
        return rows
    current = main(); existing = release_for(tag); tagged = remote('refs/tags/' + tag)
    if current == base:
        require(existing is None and tagged is None, 'Release/tag already exists before source merge')
        require(remote(ref) in (None, prepared), 'Publication branch conflict')
        if remote(ref) is None:
            git('push', 'origin', prepared + ':' + ref)
        verify_remote_commit_identity(prepared)
        rows = prs()
        if not rows:
            gh('pr', 'create', '--base', 'main', '--head', branch, '--title', 'ZEC ' + tag, '--body', 'Regular approved ZEC release')
            rows = prs()
        require(len(rows) == 1 and rows[0]['state'] == 'open' and main() == base, 'PR or main changed before merge')
        gh('pr', 'merge', str(rows[0]['number']), '--merge', '--match-head-commit', prepared)
        current = main()
    require(current is not None and merge_match(current), 'Actual main merge/tree differs from approved source')
    verify_remote_commit_identity(prepared)  # Also on resume; GitHub's merge identity is independent.
    report['publication_commit_identity'] = 'PASS'
    rows = prs(); require(len(rows) == 1, 'Expected one merged PR')
    pr = api(API + '/pulls/' + str(rows[0]['number']))
    require(pr['merged'] is True and pr['merge_commit_sha'] == current and pr['base']['sha'] == base, 'Merged PR identity mismatch')
    report.update(pr=pr['number'], merge_commit=current, stage='release')
    require(main() == current and remote('refs/tags/' + tag) in (None, current), 'Main/tag conflict')
    if remote('refs/tags/' + tag) is None:
        git('push', 'origin', current + ':refs/tags/' + tag)
    require(remote('refs/tags/' + tag) == current, 'Tag mismatch')
    release = release_for(tag)
    if release is None:
        gh('release', 'create', tag, '--verify-tag', '--draft', '--title', 'ZEC ' + tag, '--notes-file', str(notes_path))
        release = release_for(tag)
    require(release is not None, 'Draft missing')
    check_body(release, tag, notes)
    expected = plan['assets']; missing = asset_check(release, expected, complete=not release['draft'])
    if release['draft']:
        if missing:
            gh('release', 'upload', tag, *(str(assets / n) for n in missing))
        release = release_for(tag); check_body(release, tag, notes); asset_check(release, expected, complete=True)
        received = work / 'draft-readback'; received.mkdir()
        gh('release', 'download', tag, '--pattern', '*', '--dir', str(received))
        require({p.name for p in received.iterdir()} == set(expected), 'Draft download inventory mismatch')
        require(all(file_sha(received / n) == e['sha256'] and (received / n).stat().st_size == e['bytes'] for n, e in expected.items()), 'Draft download bytes mismatch')
        last = release_for(tag)
        require(last == release and main() == current and remote('refs/tags/' + tag) == current, 'Remote drift before publish')
        gh('release', 'edit', tag, '--draft=false')
    release = release_for(tag); require(release is not None and release['draft'] is False, 'Release not published')
    report.update(stage='public_readback', release_id=release['id'], url=release['html_url'])
    require(main() == current and remote('refs/tags/' + tag) == current, 'Remote drift after publish')
    public = anonymous_readback(tag, release, expected, notes)
    report.update(status='PUBLICATION_BYTES_VERIFIED', stage='done', assets=public['assets'], visual_review='PENDING_EXISTING_RELEASE_REVIEW')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('package', type=Path); parser.add_argument('--sha256', required=True)
    parser.add_argument('--execute', action='store_true', help='Only after normal release approval')
    parser.add_argument('--report', type=Path, help='New output JSON, required with --execute')
    args = parser.parse_args()
    report = {'repository': REPO, 'package_sha256': args.sha256, 'status': 'NOT_PUBLISHED', 'stage': 'inspect'}
    if args.execute and (args.report is None or args.report.exists()): parser.error('--execute requires a new --report file')
    rc = 0
    try:
        with tempfile.TemporaryDirectory(prefix='zec-publication-') as tmp:
            work = Path(tmp); plan, bundle, assets, notes = inspect_package(args.package, args.sha256, work)
            report.update(version=plan['release'], asset_count=len(plan['assets']), local_package='PASS')
            if args.execute:
                publish(plan, bundle, assets, notes, work, report)
            else:
                report['status'] = 'LOCAL_INSPECTION_PASS'
    except (ValueError, KeyError, OSError, subprocess.SubprocessError, zipfile.BadZipFile) as exc:
        report.update(status='STOP_CHECK_REMOTE_STATE', error=str(exc)); rc = 1
    if args.report:
        with args.report.open('x', encoding='utf-8') as f: json.dump(report, f, ensure_ascii=False, indent=2)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return rc


if __name__ == '__main__':
    raise SystemExit(main())
