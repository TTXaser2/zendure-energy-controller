# SPDX-License-Identifier: AGPL-3.0-or-later
"""RBL-03/05: a successful copy/rename/remove return code is not readback.

Real helper and temporary files, fault-injected root command boundary only.
No systemd, sudo or production mutation. The expected prior state is fixed
before executing the helper, not inferred from the restored tree.
"""
from pathlib import Path

import pytest
from tests.test_v18_3_wp5_installer_rollback_safety import helper, function


@pytest.mark.parametrize('fault', ['bytes', 'mode', 'symlink', 'absent'])
def test_successful_restore_command_with_wrong_result_is_rejected(tmp_path, fault):
    a = tmp_path / 'helper'
    b = tmp_path / 'unit'
    c = tmp_path / 'sudoers'
    a.write_bytes(b'old executable\n')
    a.chmod(0o751)
    b.symlink_to('original-missing-target')
    p = helper('''
        zec_backup_root_artifacts "$1" "$2" "$3" "$4" || exit 99
        printf 'new helper' >"$2"; chmod 755 "$2"
        rm "$3"; ln -s new-target "$3"
        printf 'new sudoers' >"$4"
        fault="$5"; a="$2"; b="$3"; c="$4"
        zec_root_run(){
            if [ "$fault" = absent ] && [ "$1" = rm ] && [ "${*: -1}" = "$c" ]; then
                return 0
            fi
            "$@" || return $?
            if [ "$1" = mv ] && [ "${*: -1}" = "$a" ]; then
                case "$fault" in
                    bytes) printf 'damaged' >"$a";;
                    mode) chmod 0777 "$a";;
                esac
            elif [ "$fault" = symlink ] && [ "$1" = mv ] && [ "${*: -1}" = "$b" ]; then
                rm "$b"; ln -s 'wrong-target' "$b"
            fi
            return 0
        }
        zec_restore_root_artifacts "$1" "$2" "$3" "$4"
    ''', tmp_path/'backup', a, b, c, fault)
    assert p.returncode != 0, (fault, p.stdout, p.stderr)
    assert 'Root-Artefakt' in p.stderr
    # Recovery source is not deleted or changed by a failed restoration.
    assert (tmp_path/'backup/files'/a.relative_to('/')).read_bytes() == b'old executable\n'


@pytest.mark.parametrize('fault', ['directory', 'contradictory_absence', 'symlink_state'])
def test_malformed_snapshot_rejected_before_first_live_mutation(tmp_path, fault):
    a, b = tmp_path/'helper', tmp_path/'unit'
    a.write_text('old a')
    if fault != 'contradictory_absence':
        b.write_text('old b')
    p = helper('''
        zec_backup_root_artifacts "$1" "$2" "$3" || exit 99
        printf new-a >"$2"; printf new-b >"$3"
        case "$4" in
            directory) rm "$1/files$3"; mkdir "$1/files$3";;
            contradictory_absence) mkdir -p "$(dirname "$1/files$3")"; printf unexpected >"$1/files$3";;
            symlink_state) mv "$1/state/$(zec_root_key "$3")" "$1/state-real";
                ln -s "$1/state-real" "$1/state/$(zec_root_key "$3")";;
        esac
        zec_restore_root_artifacts "$1" "$2" "$3"
    ''', tmp_path/'backup', a, b, fault)
    assert p.returncode != 0, p.stdout
    assert a.read_text() == 'new-a' and b.read_text() == 'new-b'


def test_backup_copy_returning_success_with_wrong_bytes_is_rejected(tmp_path):
    a = tmp_path/'helper'; a.write_text('old')
    p = helper('''
        zec_root_run(){
            "$@" || return $?
            if [ "$1" = cp ]; then printf bad >"$5$4"; fi
            return 0
        }
        zec_backup_root_artifacts "$1" "$2"
    ''', tmp_path/'backup', a)
    assert p.returncode != 0, p.stdout
    assert a.read_text() == 'old'
