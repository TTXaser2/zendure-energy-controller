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

zec_root_key() {
    printf '%s' "$1" | sed 's#^/##; s#/#__#g'
}

zec_backup_root_artifacts() {
    local backup_dir="$1"; shift
    zec_root_run rm -rf "$backup_dir"
    zec_root_run mkdir -p "$backup_dir/files" "$backup_dir/state"
    local path key
    for path in "$@"; do
        key="$(zec_root_key "$path")"
        if zec_root_run test -e "$path" || zec_root_run test -L "$path"; then
            printf 'present\n' | zec_root_run tee "$backup_dir/state/$key" >/dev/null
            zec_root_run cp -a --parents "$path" "$backup_dir/files"
        else
            printf 'absent\n' | zec_root_run tee "$backup_dir/state/$key" >/dev/null
        fi
    done
}

# Validate every saved artifact before changing any live path. Stage each
# present file beside its destination so a copy error cannot destroy it.
zec_restore_root_artifacts() {
    local backup_dir="$1"; shift
    local path key state saved stage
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
    return 0
}

# Restore the locally created exact backup without first deleting the current
# tree. The failed tree is retained privately for manual recovery/diagnostics.
# Calls use explicit status checks because installer error handling disables -e.
zec_restore_installation_tree() {
    local target="$1" backup="$2" expected_sha="$3" expected_size="$4"
    local digest size stage restored rescued
    [ -d "$target" ] && [ ! -L "$target" ] && [ -f "$backup" ] && [ ! -L "$backup" ] || return 1
    [[ "$expected_sha" =~ ^[0-9a-f]{64}$ ]] && [[ "$expected_size" =~ ^[1-9][0-9]*$ ]] || return 1
    digest="$(sha256sum "$backup")" || return 1
    [ "${digest%% *}" = "$expected_sha" ] || return 1
    size="$(stat -c %s "$backup")" || return 1
    [ "$size" = "$expected_size" ] || return 1
    stage="$(zec_root_run mktemp -d "$(dirname "$target")/.zec-rollback.XXXXXXXX")" || return 1
    restored="$stage/$(basename "$target")"
    rescued="$stage/failed-tree"
    if ! zec_root_run tar -xzf "$backup" -C "$stage" ||        ! zec_root_run test -d "$restored" || zec_root_run test -L "$restored" ||        ! zec_root_run test -f "$restored/version.py" || ! zec_root_run test -f "$restored/config.json"; then
        echo "FEHLER: Rollback-Extraktion fehlgeschlagen; Zielbaum unverändert, Staging: $stage" >&2
        return 1
    fi
    if ! zec_root_run mv -T "$target" "$rescued"; then
        echo "FEHLER: Zielbaum konnte nicht gesichert werden; Staging: $stage" >&2
        return 1
    fi
    if ! zec_root_run mv -T "$restored" "$target"; then
        if ! zec_root_run mv -T "$rescued" "$target"; then
            echo "FEHLER: Zielbaum nicht wieder einsetzbar; manuelle Recovery aus $rescued erforderlich" >&2
        fi
        return 1
    fi
    echo "Vorheriger fehlgeschlagener Installationsbaum privat gesichert: $rescued"
    return 0
}
