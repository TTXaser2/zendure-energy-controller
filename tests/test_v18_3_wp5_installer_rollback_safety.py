"""Current deployment failure tests. All paths are temporary; no real sudo/systemd/installer past HOLD."""
import hashlib
from pathlib import Path
import re
import subprocess
import tarfile

import pytest

ROOT = Path(__file__).resolve().parents[1]
HELPER = ROOT / 'tools/root_artifact_transaction.sh'
INSTALLER = ROOT / 'tools/install_zendure_controller.sh'


def run_bash(script, *args):
    return subprocess.run(['bash', '-c', script, '_', *map(str, args)],
                          capture_output=True, text=True, timeout=15)


def function(name):
    return re.search(r'^' + name + r'\(\) \{\n.*?^}\s*$',
                     INSTALLER.read_text(), re.M | re.S).group(0)


def helper(script, *args):
    return run_bash('source "$1"; shift; ZEC_ROOT_DIRECT=1; set +e\n' + script, HELPER, *args)


def test_privileged_restore_missing_state_never_deletes_any_existing_artifact(tmp_path):
    a, b = tmp_path / 'a', tmp_path / 'b'
    a.write_text('old a'); b.write_text('old b')
    p = helper('zec_backup_root_artifacts "$1" "$2" "$3" || exit 9; '
               'rm "$1/state/$(zec_root_key "$3")"; '
               'printf new-a >"$2"; printf new-b >"$3"; '
               'zec_restore_root_artifacts "$1" "$2" "$3"', tmp_path/'backup', a, b)
    assert p.returncode != 0
    assert a.read_text() == 'new-a' and b.read_text() == 'new-b'


def test_privileged_restore_missing_saved_file_never_deletes_existing(tmp_path):
    a = tmp_path/'a'; a.write_text('old')
    p = helper('zec_backup_root_artifacts "$1" "$2" || exit 9; '
               'rm "$1/files$2"; printf new >"$2"; zec_restore_root_artifacts "$1" "$2"', tmp_path/'backup', a)
    assert p.returncode != 0 and a.read_text() == 'new'


def test_privileged_restore_copy_failure_keeps_live_file(tmp_path):
    a = tmp_path/'a'; a.write_text('old')
    p = helper('zec_backup_root_artifacts "$1" "$2" || exit 9; printf new >"$2"; '
               'zec_root_run(){ if [ "$1" = cp ]; then return 9; else "$@"; fi; }; '
               'zec_restore_root_artifacts "$1" "$2"', tmp_path/'backup', a)
    assert p.returncode != 0 and a.read_text() == 'new'


def test_privileged_restore_exact_bytes_modes_absent_and_broken_symlink(tmp_path):
    a,b,c = [tmp_path/x for x in ('a','b','c')]
    a.write_text('old'); a.chmod(0o751); c.symlink_to('missing-original')
    p = helper('zec_backup_root_artifacts "$1" "$2" "$3" "$4" || exit 9; '
               'printf new >"$2"; chmod 755 "$2"; printf new >"$3"; '
               'rm "$4"; printf new >"$4"; zec_restore_root_artifacts "$1" "$2" "$3" "$4"', tmp_path/'backup',a,b,c)
    assert p.returncode == 0, p.stderr
    assert a.read_text() == 'old' and a.stat().st_mode & 0o777 == 0o751
    assert not b.exists() and not b.is_symlink() and c.is_symlink() and c.readlink() == Path('missing-original')


def archive_fixture(tmp_path, fault):
    base=tmp_path/'source'/'zendure-controller'; base.mkdir(parents=True)
    (base/'version.py').write_text('APP_VERSION="18.2.0"\n')
    if fault != 'missing_config': (base/'config.json').write_text('{"old":true}')
    (base/'history.sqlite3').write_bytes(b'historical data fixture')
    (base/'history.sqlite3').chmod(0o640)
    backup=tmp_path/'backup.tar.gz'
    if fault == 'corrupt': backup.write_bytes(b'invalid archive')
    else:
        with tarfile.open(backup,'w:gz') as tf: tf.add(base, arcname=base.name)
    target=tmp_path/'zendure-controller'; target.mkdir(); (target/'new-data').write_text('preserve failure data')
    digest=hashlib.sha256(backup.read_bytes()).hexdigest()
    if fault=='hash': digest='0'*64
    size=backup.stat().st_size+(1 if fault=='size' else 0)
    return target,backup,digest,size


@pytest.mark.parametrize('fault',['hash','size','corrupt','missing_config'])
def test_bad_backup_never_displaces_existing_tree(tmp_path,fault):
    target,backup,digest,size=archive_fixture(tmp_path,fault)
    p=helper('zec_restore_installation_tree "$@"',target,backup,digest,size)
    assert p.returncode != 0
    assert (target/'new-data').read_text()=='preserve failure data'
    assert not list(tmp_path.glob('.zec-rollback.*/failed-tree'))


def test_valid_backup_restores_bytes_modes_and_retains_failed_tree(tmp_path):
    target,backup,digest,size=archive_fixture(tmp_path,None)
    p=helper('zec_restore_installation_tree "$@"',target,backup,digest,size)
    assert p.returncode==0,p.stderr
    assert (target/'config.json').read_text()=='{"old":true}'
    assert (target/'history.sqlite3').read_bytes()==b'historical data fixture'
    assert (target/'history.sqlite3').stat().st_mode & 0o777==0o640
    rescued=list(tmp_path.glob('.zec-rollback.*/failed-tree/new-data'))
    assert len(rescued)==1 and rescued[0].read_text()=='preserve failure data'
    assert rescued[0].parents[1].stat().st_mode & 0o777==0o700


def test_second_rename_failure_restores_original_target(tmp_path):
    target,backup,digest,size=archive_fixture(tmp_path,None)
    p=helper('zec_root_run(){ if [ "$1" = mv ] && [[ "$3" == */.zec-rollback.*/zendure-controller ]]; then return 9; else "$@"; fi; }; '
             'zec_restore_installation_tree "$@"',target,backup,digest,size)
    assert p.returncode!=0
    assert (target/'new-data').read_text()=='preserve failure data'


@pytest.mark.parametrize('mode,prefix',[('SUPPORTED_UPDATE','update_rollback'),('CLEAN_FRESH_INSTALL','fresh_install_rollback')])
@pytest.mark.parametrize('rc',[0,9])
def test_error_handler_reports_actual_rollback_status_once(mode,prefix,rc):
    script=function('on_error')+f'''
MAIN_BASHPID=$BASHPID; ROLLBACK_STARTED=0; INSTALLATION_STARTED=1; INSTALL_MODE={mode}; INSTALL_LOG=fixture
start_support_capture() {{ echo capture; }}
rollback_update() {{ echo rollback; return {rc}; }}
rollback_fresh() {{ echo rollback; return {rc}; }}
post_rollback_diagnostics() {{ echo "post=$1"; ROLLBACK_VERIFICATION=ROLLBACK_VERIFIED; }}
finalize_support_capture() {{ echo "finalize=$1/$2"; }}
cleanup_stage() {{ :; }}
on_error 42 1
'''
    p=run_bash(script)
    assert p.returncode==42
    expected=prefix+('_completed' if rc==0 else '_failed')
    assert [x for x in p.stdout.splitlines() if x in ('capture','rollback') or x.startswith(('finalize=','post='))]==['capture','rollback',f'post={rc}',f'finalize={expected}/{rc}']
    assert 'ROLLBACK_VERIFICATION='+('ROLLBACK_VERIFIED' if rc==0 else 'ROLLBACK_FAILED_OR_UNVERIFIED') in p.stdout


@pytest.mark.parametrize('fault',['stop','tree','root','reload','start','none','prebackup','history','archive_history'])
def test_update_rollback_never_restarts_after_failed_restore(fault):
    # All commands are stubs; the real function controls sequencing and status.
    script=function('rollback_update')+'''
FAULT="$1"; TARGET=unused; BACKUP=unused; BACKUP_SHA256=unused; BACKUP_SIZE=1
UPDATE_TREE_MUTATED=1; BACKUP_CREATED=1; ROOT_ARTIFACTS_BACKED_UP=1; ROOT_ARTIFACT_BACKUP=unused; ROOT_ARTIFACTS=()
if [ "$FAULT" = prebackup ]; then UPDATE_TREE_MUTATED=0; BACKUP_CREATED=0; fi
step(){ echo "$1"; [ "$FAULT" != "$1" ]; }
stop_update_services(){ step stop; }
zec_command_history_absent(){ [ "$FAULT" != history ]; }
rollback_safety_hold(){ echo hold; return 79; }
zec_release_stopped_owner_lock(){ :; }
zec_restore_installation_tree(){ step tree || return 1; if [ "$FAULT" = archive_history ]; then return 79; fi; }
zec_restore_root_artifacts(){ step root; }
sudo(){ [ "$*" = 'systemctl daemon-reload' ] || return 99; step reload; }
restore_previous_services(){ step start; }
set +e; rollback_update
'''
    p=run_bash(script,fault)
    expected=['stop','tree','root','reload','start']
    if fault=='prebackup': expected=['stop','start']
    elif fault=='history': expected=['stop','hold']
    elif fault=='archive_history': expected=['stop','tree','hold']
    elif fault!='none': expected=expected[:expected.index(fault)+1]
    assert p.stdout.splitlines()==expected
    assert (p.returncode==0)==(fault in ('none','prebackup'))


@pytest.mark.parametrize('started,mode,rc,expected', [
    (1,'SUPPORTED_UPDATE',0,'update_rollback_completed'),
    (1,'SUPPORTED_UPDATE',9,'update_rollback_failed'),
    (1,'CLEAN_FRESH_INSTALL',0,'fresh_install_rollback_completed'),
    (1,'CLEAN_FRESH_INSTALL',9,'fresh_install_rollback_failed'),
    (0,'UNKNOWN',None,'not_required_preflight'),
])
def test_support_archive_records_rollback_rc_not_installer_rc(tmp_path,started,mode,rc,expected):
    import json
    import zipfile
    work=tmp_path/'fixture.work'; work.mkdir()
    (work/'fixture.txt').write_text('synthetic capture')
    out=tmp_path/'out'; out.mkdir()
    script=function('on_error')+'\n'+function('finalize_support_capture')+f'''
MAIN_BASHPID=$BASHPID; ROLLBACK_STARTED=0; INSTALLATION_STARTED={started}; INSTALL_MODE={mode}; INSTALL_LOG=fixture
SCRIPT_DIR="$1"; SUPPORT_WORK="$2"; DOWNLOAD_DIR="$3"
start_support_capture() {{ echo "capture=$1/$2"; }}
rollback_update() {{ echo rollback; return {rc or 0}; }}
rollback_fresh() {{ echo rollback; return {rc or 0}; }}
post_rollback_diagnostics() {{ echo "post=$1"; return 1; }}
cleanup_stage() {{ :; }}
on_error 42 17
'''
    p=run_bash(script,ROOT/'tools',work,out)
    assert p.returncode==42
    assert 'capture=pre_rollback/RC_42_LINE_17' in p.stdout
    assert p.stdout.splitlines().count('rollback')==started
    with zipfile.ZipFile(out/'fixture.zip') as z:
        report=json.loads(z.read('fixture/rollback_result.json'))
    assert report['result']==expected
    assert report['exit_code']==rc
    assert report['verification']==('ROLLBACK_FAILED_OR_UNVERIFIED' if started else 'NOT_APPLICABLE')
    assert p.stdout.splitlines().count(f'post={rc}')==started


def test_current_full_backup_and_support_sequence_contract():
    text=INSTALLER.read_text()
    assert all(x in text for x in ('SUPPORTED_UPDATE','CLEAN_FRESH_INSTALL','AMBIGUOUS_OR_PARTIAL_INSTALL','visudo -cf','config-states/','graph_core_v3_preserved','control_readiness_impact'))
    assert text.index('PREFLIGHT_RESULT=PASS') < text.index('SAFE_TO_INSTALL=yes')
    assert text.index('sudo tar -czf "$BACKUP" zendure-controller') < text.index('BACKUP_SHA256="$(sha256sum "$BACKUP"') < text.index('BACKUP_CREATED=1') < text.index('UPDATE_TREE_MUTATED=1')
    err=function('on_error')
    assert err.index('start_support_capture "pre_rollback"') < err.index('if rollback_update') < err.index('finalize_support_capture')
    restore=function('rollback_update')
    assert restore.index('zec_restore_installation_tree "$TARGET" "$BACKUP" "$BACKUP_SHA256" "$BACKUP_SIZE" || restore_rc=$?') < restore.index('zec_restore_root_artifacts "$ROOT_ARTIFACT_BACKUP" "${ROOT_ARTIFACTS[@]}" || return 1') < restore.index('restore_previous_services')


def test_missing_privileged_restore_call_rejected_by_current_contract():
    # A current, narrow contract check, not a substitute for actual rollback tests.
    def assert_restore(block):
        assert 'zec_restore_root_artifacts "$ROOT_ARTIFACT_BACKUP" "${ROOT_ARTIFACTS[@]}" || return 1' in block
    block=function('rollback_update')
    assert_restore(block)
    mutated=block.replace('zec_restore_root_artifacts "$ROOT_ARTIFACT_BACKUP" "${ROOT_ARTIFACTS[@]}" || return 1','echo no-root-restore')
    assert mutated!=block
    with pytest.raises(AssertionError):
        assert_restore(mutated)


@pytest.mark.parametrize('location', ['live', 'backup'])
@pytest.mark.parametrize('name', ['.zec_command_continuity.json', '.ZEC_COMMAND_CONTINUITY.JSON.session.tmp'])
def test_rollback_tree_never_displaces_either_history(tmp_path, location, name):
    target, backup, digest, size = archive_fixture(tmp_path, None)
    marker = (target if location == 'live' else tmp_path / 'source' / 'zendure-controller') / name
    marker.write_bytes(b'private negative evidence'); marker.chmod(0o600)
    if location == 'backup':
        with tarfile.open(backup, 'w:gz') as tf:
            tf.add(marker.parent, arcname='zendure-controller')
        digest = hashlib.sha256(backup.read_bytes()).hexdigest()
        size = backup.stat().st_size
    before = backup.read_bytes()
    p = helper('zec_restore_installation_tree "$@"', target, backup, digest, size)
    assert p.returncode == 79, p.stdout + p.stderr
    assert 'ROLLBACK_SAFETY_HOLD' in p.stderr
    assert (target / 'new-data').read_text() == 'preserve failure data'
    assert marker.read_bytes() == b'private negative evidence'
    assert backup.read_bytes() == before
    assert not list(tmp_path.glob('.zec-rollback.*/failed-tree'))


def test_actual_permission_normalization_preserves_private_marker_modes(tmp_path):
    a = tmp_path / '.zec_command_continuity.json'; a.write_bytes(b'private'); a.chmod(0o600)
    b = tmp_path / '.ZEC_COMMAND_CONTINUITY.JSON.session.tmp.sh'; b.write_bytes(b'malformed'); b.chmod(0o400)
    c = tmp_path / '.zec_command_continuity.json.tmp'; c.mkdir(mode=0o700)
    child = c / 'child.sh'; child.write_bytes(b'private'); child.chmod(0o400)
    normal = tmp_path / 'normal.py'; normal.write_text('fixture'); normal.chmod(0o777)
    shell = tmp_path / 'normal.sh'; shell.write_text('fixture'); shell.chmod(0o600)
    p = helper('zec_normalize_install_permissions "$1"', tmp_path)
    assert p.returncode == 0, p.stderr
    for path, mode in ((a,0o600),(b,0o400),(c,0o700),(child,0o400),(normal,0o640),(shell,0o750)):
        assert path.stat().st_mode & 0o777 == mode
    assert a.read_bytes() == b'private' and b.read_bytes() == b'malformed'


def test_stopped_owner_lock_preserves_contents_and_releases_kernel_lock(tmp_path):
    import fcntl
    lock = tmp_path / 'zendure_controller.instance.lock'; lock.write_text('old owner diagnostic')
    with lock.open('a+') as handle:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        p = helper('zec_acquire_stopped_owner_lock "$1"', tmp_path)
        assert p.returncode != 0
    p = helper('zec_acquire_stopped_owner_lock "$1" || exit 9; '
               'zec_release_stopped_owner_lock; flock -n "$1/zendure_controller.instance.lock" true', tmp_path)
    assert p.returncode == 0, p.stderr
    assert lock.read_text() == 'old owner diagnostic'


@pytest.mark.parametrize('state,pid,expected',[('inactive','0',0),('active','0',1),('inactive','123',1),('unknown','0',1)])
def test_stopped_unit_requires_exact_inactive_and_pid_zero(state,pid,expected):
    p = helper('fixture_state="$1"; fixture_pid="$2"; systemctl(){ case "$*" in *ActiveState*) echo "$fixture_state";; *MainPID*) echo "$fixture_pid";; *) return 9;; esac; }; '
               'zec_verify_stopped_unit zendure-controller.service', state, pid)
    assert p.returncode == expected


def test_rollback_fresh_hold_does_not_remove_tree_or_restore_root(tmp_path):
    target = tmp_path / 'target'; target.mkdir()
    marker = target / '.zec_command_continuity.json.session'; marker.write_bytes(b'private'); marker.chmod(0o600)
    script = function('rollback_safety_hold')+'\n'+function('rollback_fresh')+'''
TARGET="$1"; ROOT_ARTIFACTS_BACKED_UP=1; ROOT_ARTIFACT_BACKUP=unused; ROOT_ARTIFACTS=()
sudo(){ printf '%s\n' "$*"; }
systemctl(){ return 0; }
zec_verify_stopped_unit(){ return 0; }
zec_restore_root_artifacts(){ echo ROOT_RESTORE; }
rollback_fresh
'''
    p = helper(script, target)
    assert p.returncode == 79, p.stdout + p.stderr
    assert 'ROLLBACK_SAFETY_HOLD' in p.stderr
    assert 'systemctl disable zendure-controller.service' in p.stdout
    assert 'ROOT_RESTORE' not in p.stdout and 'rm -rf' not in p.stdout
    assert marker.read_bytes() == b'private'
