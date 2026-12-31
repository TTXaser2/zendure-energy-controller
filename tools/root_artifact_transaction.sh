#!/bin/bash
# Exact backup/restore transaction for privileged installer artifacts.
set -Eeuo pipefail

zec_root_run() {
    if [ "${ZEC_ROOT_DIRECT:-0}" = "1" ]; then
        "$@"
    else
        sudo "$@"
    fi
}

# Cooperating deployment processes lock the stable parent, not the movable
# application inode. Linux flock on the directory descriptor needs no lockfile.
zec_acquire_deployment_lock() {
    local parent
    parent="$(dirname "$1")" || return 1
    [ -d "$parent" ] && [ ! -L "$parent" ] || return 1
    [ -z "${ZEC_DEPLOYMENT_FD:-}" ] || return 1
    command -v flock >/dev/null || return 1
    exec {ZEC_DEPLOYMENT_FD}<"$parent" || return 1
    if ! flock -n -x "$ZEC_DEPLOYMENT_FD" || [ ! "$parent" -ef "/proc/$$/fd/$ZEC_DEPLOYMENT_FD" ]; then
        exec {ZEC_DEPLOYMENT_FD}<&-
        unset ZEC_DEPLOYMENT_FD
        return 1
    fi
}

zec_deployment_record() {
    # Standalone low-level restore fixtures have no installer transaction.
    [ -n "${ZEC_DEPLOYMENT_TXID:-}" ] || return 0
    python3 "$ZEC_DEPLOYMENT_TOOL" rollback-lifecycle --json --target "$TARGET" \
        --record "$ZEC_DEPLOYMENT_RECORD" --transaction-id "$ZEC_DEPLOYMENT_TXID" \
        --operation "$ZEC_DEPLOYMENT_OPERATION" --phase "$1" --stage "${2:-}" \
        --verification "${3:-}" --restore-identity "${4:-}" --package-sha256 "${PACKAGE_SHA256:-}" \
        --source-build "${EXPECTED_SOURCE_BUILD_ID:-${INSTALLED_BUILD:-}}" \
        --target-build "${EXPECTED_TARGET_BUILD_ID:-}" --backup "${BACKUP:-}" \
        --backup-sha256 "${BACKUP_SHA256:-}" --backup-size "${BACKUP_SIZE:-0}" \
        --root-backup "${ROOT_ARTIFACT_BACKUP:-}" --install-log "${INSTALL_LOG:-${LOG:-}}" \
        --install-report "${INSTALL_REPORT:-}"
}

zec_sync_rollback_directories() {
    zec_root_run python3 - "$@" <<'PY_SYNC'
import os, sys
for path in sys.argv[1:]:
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)
PY_SYNC
}

zec_root_key() {
    printf '%s' "$1" | sed 's#^/##; s#/#__#g'
}

# Inspect the exact fixed artifact set, not just successful shell exit codes.
# lstat/readlink preserve dangling links; regular contents are compared by a
# streaming hash. Deployment/administrator exclusion is still required: this
# is readback of a trusted local snapshot, not an external authenticity proof.
zec_verify_root_artifacts() {
    zec_root_run python3 - "$@" <<'PY_ROOT_READBACK'
import hashlib
import os
import stat
import sys

backup, phase, *paths = sys.argv[1:]

def signature(path):
    try:
        info = os.lstat(path)
    except FileNotFoundError:
        return None
    identity = (info.st_mode, info.st_uid, info.st_gid)
    if stat.S_ISLNK(info.st_mode):
        return identity + (os.readlink(path),)
    if not stat.S_ISREG(info.st_mode):
        raise ValueError("unsupported artifact type: " + path)
    digest = hashlib.sha256()
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        opened = os.fstat(stream.fileno())
        if (opened.st_dev, opened.st_ino, opened.st_mode, opened.st_uid, opened.st_gid) != (
                info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_gid):
            raise ValueError("artifact replaced: " + path)
        for chunk in iter(lambda: stream.read(65536), b""):
            digest.update(chunk)
    return identity + (digest.hexdigest(),)

try:
    if phase not in ("snapshot", "compare"):
        raise ValueError("invalid verification phase")
    for path in paths:
        key = path.lstrip("/").replace("/", "__")
        marker = os.path.join(backup, "state", key)
        if not stat.S_ISREG(os.lstat(marker).st_mode):
            raise ValueError("invalid state marker: " + path)
        with open(marker, "rb") as stream:
            status = stream.read(9)
        saved = signature(backup + "/files" + path)
        if (status == b"present\n" and saved is None or
                status == b"absent\n" and saved is not None or
                status not in (b"present\n", b"absent\n")):
            raise ValueError("inconsistent backup state: " + path)
        if phase == "compare" and signature(path) != saved:
            raise ValueError("restored artifact mismatch: " + path)
except (OSError, ValueError) as exc:
    print("FEHLER: Root-Artefakt-Prüfung fehlgeschlagen: " + str(exc), file=sys.stderr)
    sys.exit(1)
PY_ROOT_READBACK
}

zec_backup_root_artifacts() {
    local backup_dir="$1"; shift
    zec_root_run rm -rf "$backup_dir" || return 1
    zec_root_run mkdir -p "$backup_dir/files" "$backup_dir/state" || return 1
    local path key
    for path in "$@"; do
        key="$(zec_root_key "$path")" || return 1
        if zec_root_run test -e "$path" || zec_root_run test -L "$path"; then
            if ! zec_root_run test -L "$path" && ! zec_root_run test -f "$path"; then
                echo "FEHLER: Nicht unterstützter Root-Artefakt-Typ: $path" >&2
                return 1
            fi
            printf 'present\n' | zec_root_run tee "$backup_dir/state/$key" >/dev/null || return 1
            zec_root_run cp -a --parents "$path" "$backup_dir/files" || return 1
        else
            printf 'absent\n' | zec_root_run tee "$backup_dir/state/$key" >/dev/null || return 1
        fi
    done
    zec_verify_root_artifacts "$backup_dir" compare "$@" || return 1
}

# Validate every saved artifact before changing any live path. Stage each
# present file beside its destination so a copy error cannot destroy it.
zec_restore_root_artifacts() {
    local backup_dir="$1"; shift
    local path key state saved stage
    zec_verify_root_artifacts "$backup_dir" snapshot "$@" || return 1
    local -a states=()
    for path in "$@"; do
        key="$(zec_root_key "$path")" || return 1
        state="$(zec_root_run cat "$backup_dir/state/$key" 2>/dev/null)" || return 1
        saved="$backup_dir/files$path"
        case "$state" in
            present)
                if ! zec_root_run test -e "$saved" && ! zec_root_run test -L "$saved"; then
                    echo "FEHLER: Root-Artefakt-Backup fehlt für $path" >&2
                    return 1
                fi ;;
            absent) ;;
            *) echo "FEHLER: Ungültiger Root-Artefakt-Backupzustand für $path" >&2; return 1 ;;
        esac
        states+=("$state")
    done
    local index=0
    for path in "$@"; do
        state="${states[index]}"
        index=$((index+1))
        if [ "$state" = "present" ]; then
            saved="$backup_dir/files$path"
            zec_root_run mkdir -p "$(dirname "$path")" || return 1
            stage="$(zec_root_run mktemp -d "$(dirname "$path")/.zec-artifact-restore.XXXXXXXX")" || return 1
            if ! zec_root_run cp -a "$saved" "$stage/artifact" || ! zec_root_run mv -T "$stage/artifact" "$path"; then
                zec_root_run rm -rf "$stage" || true
                return 1
            fi
            zec_root_run rmdir "$stage" || return 1
        else
            zec_root_run rm -f "$path" || return 1
        fi
    done
    # Read back every destination before the caller can reload or start a unit.
    zec_verify_root_artifacts "$backup_dir" compare "$@" || return 1
    return 0
}

# Restore the locally created exact backup without first deleting the current
# tree. The failed tree is retained privately for manual recovery/diagnostics.
# Calls use explicit status checks because installer error handling disables -e.
zec_restore_installation_tree() {
    local target="$1" backup="$2" expected_sha="$3" expected_size="$4"
    local digest size stage restored rescued restore_identity
    [ -d "$target" ] && [ ! -L "$target" ] && [ -f "$backup" ] && [ ! -L "$backup" ] || return 1
    [[ "$expected_sha" =~ ^[0-9a-f]{64}$ ]] && [[ "$expected_size" =~ ^[1-9][0-9]*$ ]] || return 1
    digest="$(sha256sum "$backup")" || return 1
    [ "${digest%% *}" = "$expected_sha" ] || return 1
    size="$(stat -c %s "$backup")" || return 1
    [ "$size" = "$expected_size" ] || return 1
    stage="$(zec_root_run mktemp -d "$(dirname "$target")/.zec-rollback.XXXXXXXX")" || return 1
    zec_deployment_record ROLLBACK_EXTRACTING "$stage" || return 1
    restored="$stage/$(basename "$target")"
    rescued="$stage/failed-tree"
    if ! zec_root_run tar -xzf "$backup" -C "$stage" ||        ! zec_root_run test -d "$restored" || zec_root_run test -L "$restored" ||        ! zec_root_run test -f "$restored/version.py" || ! zec_root_run test -f "$restored/config.json"; then
        echo "FEHLER: Rollback-Extraktion fehlgeschlagen; Zielbaum unverändert, Staging: $stage" >&2
        return 1
    fi
    # Do not activate an older tree that may not understand negative command
    # evidence, or remove newer evidence by replacing the current tree.
    if ! zec_command_history_absent "$target" || ! zec_command_history_absent "$restored" privileged; then
        echo "ROLLBACK_SAFETY_HOLD: Command-Historie vorhanden oder nicht prüfbar; beide Bestände bleiben erhalten: $stage" >&2
        return 79
    fi
    restore_identity="$(zec_root_run stat -c '%d:%i' "$restored")" || return 1
    zec_deployment_record ROLLBACK_RENAME_INTENT "$stage" "" "$restore_identity" || return 1
    if ! zec_root_run mv -T "$target" "$rescued"; then
        echo "FEHLER: Zielbaum konnte nicht gesichert werden; Staging: $stage" >&2
        return 1
    fi
    if ! zec_sync_rollback_directories "$(dirname "$target")" "$stage" || ! zec_deployment_record ROLLBACK_TARGET_RESCUED "$stage"; then
        zec_root_run mv -T "$rescued" "$target" || true
        return 1
    fi
    if ! zec_root_run mv -T "$restored" "$target"; then
        if ! zec_root_run mv -T "$rescued" "$target"; then
            echo "FEHLER: Zielbaum nicht wieder einsetzbar; manuelle Recovery aus $rescued erforderlich" >&2
        fi
        return 1
    fi
    zec_sync_rollback_directories "$(dirname "$target")" "$stage" || return 1
    zec_deployment_record ROLLBACK_TREE_RESTORED "$stage" || return 1
    echo "Vorheriger fehlgeschlagener Installationsbaum privat gesichert: $rescued"
    return 0
}

# Fresh rollback has no previous tree to restore. Move, never copy or delete,
# any failed fresh tree containing newly created data; disposition is explicit.
zec_retain_failed_fresh_tree() {
    local target="$1" stage
    [ -d "$target" ] && [ ! -L "$target" ] || return 1
    zec_command_history_absent "$target" || return 79
    stage="$(zec_root_run mktemp -d "$(dirname "$target")/.zec-rollback.XXXXXXXX")" || return 1
    zec_deployment_record ROLLBACK_FRESH_RETAIN_INTENT "$stage" || return 1
    zec_root_run mv -T "$target" "$stage/failed-tree" || return 1
    zec_sync_rollback_directories "$(dirname "$target")" "$stage" || return 1
    zec_deployment_record ROLLBACK_FRESH_TREE_RETAINED "$stage" || return 1
    echo "Fehlgeschlagener Fresh-Install-Baum privat erhalten: $stage/failed-tree"
}

# Negative evidence must not disappear during a destructive tree transition.
# Absence is only an inventory observation, never device completion evidence.
# Treat malformed, temporary, symlink and case-variant markers as evidence too.
zec_command_history_absent() {
    local target="$1" found
    local -a runner=()
    [ "${2:-}" != privileged ] || runner=(zec_root_run)
    "${runner[@]}" test -d "$target" && "${runner[@]}" test ! -L "$target" || return 1
    found="$("${runner[@]}" find "$target" -maxdepth 1 -mindepth 1 \
        \( -iname '.zec_command_continuity.json' -o -iname '.zec_command_continuity.json.*' \) \
        -print -quit)" || return 1
    [ -z "$found" ]
}

# A successful stop command alone is not the final quiescence proof.
zec_verify_stopped_unit() {
    local unit="$1" active pid
    active="$(systemctl show "$unit" --property=ActiveState --value)" || return 1
    pid="$(systemctl show "$unit" --property=MainPID --value)" || return 1
    [ "$active" = inactive ] && [ "$pid" = 0 ]
}

# Hold the same kernel lock as instance_owner.py while the stopped tree is
# backed up or modified. The trusted owner directory must not be concurrently
# renamed by unrelated administrators. Do not truncate the diagnostic payload.
zec_acquire_stopped_owner_lock() {
    local target="$1" path old_umask
    [ -z "${ZEC_STOPPED_OWNER_FD:-}" ] || return 0
    path="$target/zendure_controller.instance.lock"
    [ -d "$target" ] && [ ! -L "$target" ] || return 1
    [ ! -L "$path" ] && { [ ! -e "$path" ] || [ -f "$path" ]; } || return 1
    old_umask="$(umask)" || return 1
    umask 077
    if ! exec {ZEC_STOPPED_OWNER_FD}>>"$path"; then
        umask "$old_umask"
        return 1
    fi
    umask "$old_umask"
    if ! flock -n -x "$ZEC_STOPPED_OWNER_FD"; then
        zec_release_stopped_owner_lock
        return 1
    fi
    # Guard accidental replacement of the lock pathname after opening it.
    if [ -L "$path" ] || [ ! "$path" -ef "/proc/$$/fd/$ZEC_STOPPED_OWNER_FD" ]; then
        zec_release_stopped_owner_lock
        return 1
    fi
}

zec_release_stopped_owner_lock() {
    if [ -n "${ZEC_STOPPED_OWNER_FD:-}" ]; then
        exec {ZEC_STOPPED_OWNER_FD}>&-
        unset ZEC_STOPPED_OWNER_FD
    fi
}

# Marker bytes and modes, including malformed evidence, are not normalized by
# the installer. Prune marker directories as well as file/symlink variants.
zec_normalize_install_permissions() {
    local target="$1"
    local -a marker=( \( -iname '.zec_command_continuity.json' -o -iname '.zec_command_continuity.json.*' -o -iname '.zec_protection_history.json' -o -iname '.zec_protection_history.json.*' \) -prune -o )
    find "$target" "${marker[@]}" -type d -exec chmod 750 {} + || return 1
    find "$target" "${marker[@]}" -type f -exec chmod 640 {} + || return 1
    find "$target" "${marker[@]}" -type f -name '*.sh' -exec chmod 750 {} + || return 1
    find "$target" "${marker[@]}" -type f -path '*/tools/*.py' -exec chmod 750 {} + || return 1
}
