#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-or-later
# ZEC uninstaller / clean-fresh-reset tool (exact release identities).
set -Eeuo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
source "$SCRIPT_DIR/root_artifact_transaction.sh"
unset ZEC_STOPPED_OWNER_FD ZEC_DEPLOYMENT_FD ZEC_DEPLOYMENT_TXID
TARGET="/opt/zendure-controller"
DOWNLOAD_DIR="/home/pi/Downloads"
MODE=""
PREFLIGHT_ONLY=0
BACKUP_USER_DATA=1
INCLUDE_MEASUREMENT=0
BACKUP_DIR="$DOWNLOAD_DIR"
ASSUME_YES=0
CONFIRM_NO_BACKUP=0
while [ "$#" -gt 0 ]; do
  case "$1" in
    --preflight-only) PREFLIGHT_ONLY=1; shift ;;
    --uninstall) MODE="UNINSTALL"; shift ;;
    --fresh-install-reset) MODE="FRESH_INSTALL_RESET"; shift ;;
    --no-user-data-backup) BACKUP_USER_DATA=0; shift ;;
    --backup-dir) BACKUP_DIR="${2:-}"; shift 2 ;;
    --include-measurement-data) INCLUDE_MEASUREMENT=1; shift ;;
    --yes) ASSUME_YES=1; shift ;;
    --confirm-no-user-data-backup) CONFIRM_NO_BACKUP=1; shift ;;
    -h|--help)
      cat <<EOF
Usage: $0 (--uninstall|--fresh-install-reset) [options]
  --preflight-only              nur anzeigen/pruefen, keine Produktivmutation
  --no-user-data-backup         lokalen Restore-Backup-Export bewusst abschalten
  --backup-dir DIR              Backupziel (Default /home/pi/Downloads)
  --include-measurement-data    zusätzlich große Measurement-/Deep-Trace-Daten sichern
  --yes                         normale Sicherheitsabfrage nicht interaktiv beantworten
  --confirm-no-user-data-backup  Datenverlust bei --no-user-data-backup explizit bestätigen
EOF
      exit 0 ;;
    *) echo "FEHLER: Unbekannte Option: $1" >&2; exit 2 ;;
  esac
done
[ -n "$MODE" ] || { echo "FEHLER: --uninstall oder --fresh-install-reset erforderlich." >&2; exit 2; }

zec_acquire_deployment_lock "$TARGET" || { echo "DEPLOYMENT_LOCK=BUSY_OR_UNAVAILABLE" >&2; exit 1; }
ZEC_DEPLOYMENT_RECORD="$(dirname "$DOWNLOAD_DIR")/.zec-deployment-state.json"
ZEC_DEPLOYMENT_OPERATION=UNINSTALL
ZEC_DEPLOYMENT_TOOL="$SCRIPT_DIR/deployment_contract.py"
STAMP="$(date +%Y%m%d_%H%M%S)"; mkdir -p "$DOWNLOAD_DIR" 2>/dev/null || true
LOG="$DOWNLOAD_DIR/zec_uninstall_${STAMP}.log"; touch "$LOG" 2>/dev/null || LOG="/tmp/zec_uninstall_${STAMP}.log"
exec > >(tee -a "$LOG") 2>&1
START_EPOCH="$(date +%s)"
SUPPORT_WORK=""; USER_BACKUP_ARCHIVE=""; USER_BACKUP_MANIFEST=""; MUTATION_STARTED=0
BACKUP=""; BACKUP_SHA256=""; BACKUP_SIZE=0
ROOT_ARTIFACTS=(
  "/usr/local/sbin/zendure-controller-restart"
  "/etc/sudoers.d/zendure-controller"
  "/etc/systemd/system/zendure-controller.service"
  "/etc/systemd/system/zendure-replay.service"
  "/etc/systemd/system/zendure-status-preview.service"
)

support_begin() {
  [ -n "$SUPPORT_WORK" ] && return 0
  SUPPORT_WORK="$(python3 "$SCRIPT_DIR/zec_support_bundle.py" collect --label "uninstall-failure" \
    --output-dir "$DOWNLOAD_DIR" --target "$TARGET" --config "$TARGET/config.json" \
    --install-log "$LOG" --since-epoch "$START_EPOCH" --stage pre_failure_cleanup \
    --error-code "$1" --defer-finalize 2>/dev/null | tail -n1 || true)"
}
support_finalize() {
  [ -n "$SUPPORT_WORK" ] || return 0
  python3 "$SCRIPT_DIR/zec_support_bundle.py" finalize --work-dir "$SUPPORT_WORK" \
    --output-dir "$DOWNLOAD_DIR" --rollback-result "$1" --rollback-exit-code "$2" 2>/dev/null | tail -n1 || true
}
on_error() {
  local rc="${1:-1}" line="${2:-0}"
  [ "$rc" -eq 0 ] && return
  trap - ERR EXIT; set +e
  echo "FEHLER: Uninstaller abgebrochen (rc=$rc, line=$line)."
  if [ -n "${ZEC_DEPLOYMENT_TXID:-}" ]; then
    zec_deployment_record NEEDS_REVIEW || true
  fi
  support_begin "RC_${rc}_LINE_${line}"
  bundle="$(support_finalize "uninstall_failed_no_automatic_restore" "$rc")"
  [ -n "$bundle" ] && echo "Diagnosepaket: $bundle"
  echo "Persistentes Uninstallerlog: $LOG"
  exit "$rc"
}
trap 'on_error $? $LINENO' ERR
trap 'on_error $? $LINENO' EXIT

[ "$(id -un)" = "pi" ] || { echo "FEHLER: als Benutzer pi ausführen; sudo wird intern verwendet."; false; }
[ -d /home/pi ] || { echo "FEHLER: /home/pi fehlt."; false; }

python3 "$ZEC_DEPLOYMENT_TOOL" rollback-lifecycle --target "$TARGET" --record "$ZEC_DEPLOYMENT_RECORD" --json

# Exact current release and directly supported predecessor; retain the explicitly
# supported legacy identities rather than accepting arbitrary installations.
IDENTITY_JSON="$(python3 -I -B - "$SCRIPT_DIR" "$TARGET" <<'PYCODE'
import json,sys
from pathlib import Path
sys.path.insert(0,sys.argv[1])
import deployment_contract as dc
program = dc.active_program_root(Path(sys.argv[2]))
print(json.dumps(dc.read_identity(program / "version.py")))
PYCODE
)"
INSTALLED_VERSION="$(python3 -c 'import json,sys; print(json.loads(sys.argv[1]).get("version",""))' "$IDENTITY_JSON")"
INSTALLED_BUILD="$(python3 -c 'import json,sys; print(json.loads(sys.argv[1]).get("build_id",""))' "$IDENTITY_JSON")"
if [ ! -e "$TARGET" ]; then
  STATE="$(python3 "$SCRIPT_DIR/deployment_contract.py" classify --json | python3 -c 'import json,sys; print(json.load(sys.stdin)["state"])')"
  if [ "$STATE" = "CLEAN_FRESH_INSTALL" ]; then
    echo "ZEC ist bereits vollständig entfernt; CLEAN_FRESH_INSTALL_STATE=yes"
    trap - ERR EXIT; exit 0
  fi
fi
case "$INSTALLED_VERSION/$INSTALLED_BUILD" in
  "19.0.2/v19.0.2-20261230"|"19.0.1/v19.0.1-20261230"|"19.0.0/v19.0.0-20261229"|"18.5.0/v18.5.0-20261222"|"18.4.9/v18.4.9-20261221"|"18.4.8/v18.4.8-20261220"|"18.4.7/v18.4.7-20261219"|"18.4.6/v18.4.6-20261218"|"18.4.5/v18.4.5-20261215"|"18.4.4/v18.4.4-20261211"|"18.4.3/v18.4.3-20261211"|"18.4.2/v18.4.2-20261210"|"18.4.1/v18.4.1-20261210"|"18.4.0/v18.4.0-20261210"|"18.3.0/v18.3.0-20261201"|"18.3.0/v18.3.0-20261127"|"18.2.0/v18.2.0-20261112"|"15.0.3/v15.0.3-20260911"|"16.0.0/v16.0.0-20260913"|"16.0.1/v16.0.1-20260915"|"16.0.2/v16.0.2-20260917"|"16.1.0/v16.1.0-20260919") ;;
  *) echo "FEHLER: Uninstaller verweigert unbekannte/partielle Installation: $INSTALLED_VERSION / $INSTALLED_BUILD"; false ;;
esac
STATE="$(python3 "$SCRIPT_DIR/deployment_contract.py" classify --expected-version "$INSTALLED_VERSION" --expected-build "$INSTALLED_BUILD" --json | python3 -c 'import json,sys; print(json.load(sys.stdin)["state"])')"
[ "$STATE" = "SUPPORTED_UPDATE" ] || { echo "FEHLER: aktiver ZEC-Zustand ist nicht vollständig/konsistent: $STATE"; false; }

# The post-removal classifier and failure-support tools must survive removal.
# Reject a self-deleting invocation, including a symlinked package location.
TARGET_REAL="$(cd "$TARGET" && pwd -P)"
case "$SCRIPT_DIR/" in
  "$TARGET_REAL/"*) echo "FEHLER: Uninstaller aus einem separat entpackten Releasepaket außerhalb der aktiven Installation ausführen."; false ;;
esac
cd "$SCRIPT_DIR"

command -v flock >/dev/null || { echo "FEHLER: flock fehlt (util-linux)."; false; }
echo "UNINSTALL_MODE=$MODE"
echo "INSTALLED_VERSION=$INSTALLED_VERSION"
echo "USER_DATA_BACKUP=$([ "$BACKUP_USER_DATA" -eq 1 ] && echo yes || echo no)"
echo "INCLUDE_MEASUREMENT_DATA=$([ "$INCLUDE_MEASUREMENT" -eq 1 ] && echo yes || echo no)"
echo "Folgende aktive Artefakte werden entfernt:"
printf ' - %s\n' "$TARGET" "${ROOT_ARTIFACTS[@]}"
echo "Systempakete, MQTT-Broker, EVCC, Netzwerk und Benutzer pi bleiben unangetastet."
if [ "$PREFLIGHT_ONLY" -eq 1 ]; then
  echo "PREFLIGHT_RESULT=PASS"
  echo "PRODUCTIVE_CHANGES=NONE"
  echo "Persistentes Uninstallerlog: $LOG"
  trap - ERR EXIT; exit 0
fi

if [ "$ASSUME_YES" -ne 1 ]; then
  if [ -t 0 ]; then
    echo
    read -r -p "Zum Fortfahren exakt 'REMOVE ZEC' eingeben: " answer
    [ "$answer" = "REMOVE ZEC" ] || { echo "Abgebrochen."; trap - ERR EXIT; exit 1; }
  else
    echo "FEHLER: Nicht-interaktiver Lauf benötigt --yes."; false
  fi
fi
if [ "$BACKUP_USER_DATA" -eq 0 ] && [ "$CONFIRM_NO_BACKUP" -ne 1 ]; then
  if [ -t 0 ] && [ "$ASSUME_YES" -ne 1 ]; then
    read -r -p "WARNUNG: Ohne Benutzerdatensicherung fortfahren? Exakt 'DELETE WITHOUT BACKUP' eingeben: " no_backup_answer
    [ "$no_backup_answer" = "DELETE WITHOUT BACKUP" ] || { echo "Abgebrochen."; trap - ERR EXIT; exit 1; }
  else
    echo "FEHLER: --no-user-data-backup benötigt zusätzlich --confirm-no-user-data-backup."; false
  fi
fi

# Validate the private backup destination before stopping the runtime.
if [ "$BACKUP_USER_DATA" -eq 1 ]; then
  mkdir -p "$BACKUP_DIR"
  BACKUP_REAL="$(cd "$BACKUP_DIR" && pwd -P)"
  case "$BACKUP_REAL/" in
    "$TARGET_REAL/"*) echo "FEHLER: Backupziel liegt im zu entfernenden ZEC-Verzeichnis."; false ;;
  esac
fi

# The final restore archive must include incidents created during shutdown.
# Do not hide stop failures; the controller owner may otherwise still write.
ZEC_DEPLOYMENT_TXID="$STAMP-$$"
zec_deployment_record PREPARING
MUTATION_STARTED=1
for unit in zendure-controller.service zendure-replay.service zendure-status-preview.service; do
  load="$(systemctl show "$unit" --property=LoadState --value)"
  case "$load" in
    loaded|masked) sudo systemctl disable --now "$unit" ;;
    not-found) [ "$unit" != zendure-controller.service ] ;;
    *) echo "FEHLER: Nicht verifizierbarer Dienstzustand: $unit"; false ;;
  esac
  zec_verify_stopped_unit "$unit" || { echo "FEHLER: Dienst nicht nachweislich beendet: $unit"; false; }
done
# Keep the existing host-global owner lock held throughout the final backup
# and removal. Do not truncate its diagnostic contents or follow symlinks.
zec_acquire_stopped_owner_lock "$TARGET" || { echo "FEHLER: Controller-Owner ist aktiv oder nicht prüfbar."; false; }
echo "FINAL_BACKUP_QUIESCENCE=OWNER_LOCK_HELD"

if [ "$BACKUP_USER_DATA" -eq 1 ]; then
  args=(--target "$TARGET" --output-dir "$BACKUP_DIR" --label "${MODE,,}")
  [ "$INCLUDE_MEASUREMENT" -eq 1 ] && args+=(--include-measurement-data)
  BACKUP_JSON="$(python3 "$SCRIPT_DIR/backup_zec_user_data.py" "${args[@]}")"
  USER_BACKUP_ARCHIVE="$(python3 -c 'import json,sys; print(json.loads(sys.argv[1])["archive"])' "$BACKUP_JSON")"
  USER_BACKUP_MANIFEST="${USER_BACKUP_ARCHIVE%.tar.gz}.manifest.json"
  BACKUP="$USER_BACKUP_ARCHIVE"
  BACKUP_SHA256="$(python3 -c 'import json,sys; print(json.loads(sys.argv[1])["archive_sha256"])' "$BACKUP_JSON")"
  BACKUP_SIZE="$(python3 -c 'import json,sys; print(json.loads(sys.argv[1])["archive_size"])' "$BACKUP_JSON")"
  echo "Benutzerdatenbackup: $USER_BACKUP_ARCHIVE"
else
  echo "WARNUNG: Benutzerdatenbackup wurde explizit deaktiviert."
fi

# Do not make an unresolved history disappear via a reset or backup opt-out.
# Preserve the stopped original tree and any final backup for explicit recovery.
if ! zec_command_history_absent "$TARGET"; then
  echo "UNINSTALL_SAFETY_HOLD: Ungeklärte oder nicht prüfbare Command-Historie. ZEC bleibt beendet; Originalbaum und Backup erhalten. Anlage vor Ort prüfen, Herstellerverfahren nur mit exklusiver Steuerungsautorität und bestätigten Schutzgrenzen. Nicht erneut installieren oder Marker löschen."
  false
fi
zec_deployment_record PREPARED
zec_deployment_record TREE_MUTATED
# Retain the verified program slots together, separate from the user-data backup.
# The historical program in the data tree must never be treated as the active slot.
python3 -I -B - "$SCRIPT_DIR" "$TARGET" "$INSTALLED_BUILD" "$ZEC_DEPLOYMENT_TXID" <<'PYCODE'
import sys,os,subprocess,re
from pathlib import Path
sys.path.insert(0,sys.argv[1])
import deployment_contract as dc
data=Path(sys.argv[2])
slots=data.parent/"zec-programs"
if os.path.lexists(slots):
    program=dc.active_program_root(data)
    if dc.read_identity(program/"version.py")["build_id"] != sys.argv[3]:
        raise SystemExit("SLOT_IDENTITY_CHANGED")
    retained=slots.with_name(".zec-retained-programs-"+sys.argv[4])
    if retained.parent!=slots.parent or os.path.lexists(retained):
        raise SystemExit("SLOT_RETENTION_CONFLICT")
    if os.path.ismount(slots) or not re.fullmatch(r"[0-9]{8}_[0-9]{6}-[0-9]+",sys.argv[4]):
        raise SystemExit("SLOT_RETENTION_UNSAFE")
    ident=slots.stat()
    subprocess.run(["sudo","mv","-nT","--",str(slots),str(retained)],check=True)
    if os.path.lexists(slots) or not os.path.samestat(ident,retained.lstat()):
        raise SystemExit("SLOT_RETENTION_UNCONFIRMED")
    dc._sync_recovery_directories(data.parent)
    print("SLOT_RETAINED",retained)
PYCODE
sudo rm -rf "$TARGET"
for path in "${ROOT_ARTIFACTS[@]}"; do sudo rm -f "$path"; done
sudo systemctl daemon-reload
sudo systemctl reset-failed zendure-controller.service zendure-replay.service zendure-status-preview.service >/dev/null 2>&1 || true

STATE_JSON="$(python3 "$SCRIPT_DIR/deployment_contract.py" classify --json)"
STATE="$(python3 -c 'import json,sys; print(json.loads(sys.argv[1])["state"])' "$STATE_JSON")"
[ "$STATE" = "CLEAN_FRESH_INSTALL" ] || { echo "FEHLER: Entfernung unvollständig; Zustand=$STATE"; false; }

trap - ERR EXIT
zec_deployment_record UNINSTALL_COMMITTED || exit 1
echo "ACTIVE_ZEC_RUNTIME_REMOVED=yes"
echo "ACTIVE_CONFIG_REMOVED=yes"
echo "SYSTEMD_ARTIFACTS_REMOVED=yes"
echo "ZEC_DEPENDENCIES_REMOVED=no"
echo "CLEAN_FRESH_INSTALL_STATE=yes"
[ -n "$USER_BACKUP_ARCHIVE" ] && echo "USER_DATA_BACKUP=$USER_BACKUP_ARCHIVE"
echo "Persistentes Uninstallerlog: $LOG"
