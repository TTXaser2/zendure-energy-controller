#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-or-later
# ZEC V19.0.2 development staging; external technical acceptance required.
# Safety contract: no product mutation before preflight, build proof, manifest,
# platform dependency checks and verified backup; on failure support+rollback.
set -Eeuo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PACKAGE_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
# shellcheck source=root_artifact_transaction.sh
source "$SCRIPT_DIR/root_artifact_transaction.sh"
unset ZEC_STOPPED_OWNER_FD ZEC_DEPLOYMENT_FD ZEC_DEPLOYMENT_TXID

EXPECTED_VERSION_ARG="v19_0_2"
EXPECTED_SOURCE_VERSION="18.5.0"
EXPECTED_SOURCE_BUILD_ID="v18.5.0-20261222"
EXPECTED_TARGET_VERSION="19.0.2"
EXPECTED_TARGET_BUILD_ID="v19.0.2-20261230"
SOURCE_MANIFEST="V19_0_2_SOURCE_MANIFEST.sha256"
TARGET="/opt/zendure-controller"
BOOTSTRAP="$TARGET/.zec_first_install_bootstrap.json"
DOWNLOAD_DIR="/home/pi/Downloads"
DEFAULT_WEB_PORT=8080

VERSION="${1:-}"
[ "$VERSION" = "$EXPECTED_VERSION_ARG" ] || {
  echo "FEHLER: Aufruf: $0 ${EXPECTED_VERSION_ARG} [--preflight-only] [--fresh-install] [--web-port PORT]" >&2
  exit 2
}
shift || true

# Hard development hold: never infer authorization from a candidate version.
# No bypass flag. Final release change requires actual gate evidence.
ZEC_V19_0_2_RELEASE_HOLD=0
if [ "$ZEC_V19_0_2_RELEASE_HOLD" -eq 1 ]; then
  echo "RELEASE_HOLD: V19.0.2 is not installable without its final package gates." >&2
  exit 78
fi

# The installed services use the local release tree. Ignore inherited shell
# cache/alternate import-root settings during deployment; explicit compilation
# below creates checked-hash caches from the verified source bytes.
unset PYTHONPYCACHEPREFIX PYTHONHOME PYTHONPATH PYTHONOPTIMIZE
export PYTHONDONTWRITEBYTECODE=1

PREFLIGHT_ONLY=0
RESTORE_PROGRAM=0
ALLOW_DEGRADED_TELEMETRY=0
PROTECTED_UPDATE=0
REVIEW_RESTORED=""
INSPECT_UPDATE=""
RESUME_UPDATE=""
REPLAY_TARGET=""
HISTORY_BINDING=""
INSTALL_READINESS="NOT_EVALUATED"
FRESH_ASSERT=0
WEB_PORT="$DEFAULT_WEB_PORT"
WEB_PORT_EXPLICIT=0
while [ "$#" -gt 0 ]; do
  case "$1" in
    --resume-interrupted) RESUME_UPDATE="${2:?Transaktions-ID fehlt}"; REPLAY_TARGET="${3:?Replay active oder inactive fehlt}"; shift 3 ;;
    --inspect-interrupted) INSPECT_UPDATE="${2:?Transaktions-ID fehlt}"; shift 2 ;;
    --protected-update) PROTECTED_UPDATE=1; shift ;;
    --review-restored) REVIEW_RESTORED="${2:?Transaktions-ID fehlt}"; shift 2 ;;
    --restore-previous-program) RESTORE_PROGRAM=1; shift ;;
    --preflight-only) PREFLIGHT_ONLY=1; shift ;;
    --allow-degraded-telemetry) ALLOW_DEGRADED_TELEMETRY=1; shift ;;
    --fresh-install) FRESH_ASSERT=1; shift ;;
    --web-port) WEB_PORT="${2:-}"; WEB_PORT_EXPLICIT=1; shift 2 ;;
    -h|--help)
      cat <<EOF
Usage: $0 ${EXPECTED_VERSION_ARG} [options]
  --restore-previous-program   unterbrochenen Programmwechsel zurücknehmen, Dienste bleiben aus
  --preflight-only       vollständige Vorprüfung, keine Produktivmutation
  --fresh-install        bei CLEAN_FRESH_INSTALL zwingend; bestätigt absichtliche Neuinstallation
  --web-port PORT        nur Fresh Install; 1024..65535, Default 8080
  --resume-interrupted TX active|inactive  Abschluss mit explizitem Replay-Ziel
  --inspect-interrupted TX  mit --preflight-only eine abgebrochene Aktualisierung prüfen
  --review-restored TX  wiederhergestellte Installation prüfen, alle Rückfallbäume behalten
  --protected-update    nur Update bei bestehender dauerhafter Kommandosperre
  --allow-degraded-telemetry  Update oder Wiederaufnahme: stabiler neutraler HTTP-Zustand
EOF
      exit 0 ;;
    *) echo "FEHLER: Unbekannte Option: $1" >&2; exit 2 ;;
  esac
done

zec_acquire_deployment_lock "$TARGET" || { echo "DEPLOYMENT_LOCK=BUSY_OR_UNAVAILABLE" >&2; exit 1; }
ZEC_DEPLOYMENT_RECORD="$(dirname "$DOWNLOAD_DIR")/.zec-deployment-state.json"
ZEC_DEPLOYMENT_OPERATION=INSTALL
STAMP="$(date +%Y%m%d_%H%M%S)"
mkdir -p "$DOWNLOAD_DIR" 2>/dev/null || true
INSTALL_LOG="$DOWNLOAD_DIR/zec_${VERSION}_installer_${STAMP}.log"
if ! touch "$INSTALL_LOG" 2>/dev/null; then
  INSTALL_LOG="/tmp/zec_${VERSION}_installer_${STAMP}.log"
  touch "$INSTALL_LOG"
fi
exec > >(tee -a "$INSTALL_LOG") 2>&1
INSTALL_START_EPOCH="$(date +%s)"
MAIN_BASHPID="$BASHPID"

ZIP="$DOWNLOAD_DIR/zendure_controller_${VERSION}.zip"
STAGE_BASE="/tmp/zec_${VERSION}_stage_$$"
STAGED_ROOT="$STAGE_BASE/zendure_controller_${VERSION}"
MANIFEST_FAILURE_REPORT="$STAGE_BASE/manifest_failure.json"
STAGE_CREATED=0
INSTALL_MODE="UNCLASSIFIED"
EFFECTIVE_WEB_PORT=""
PACKAGE_SHA256=""
INSTALLATION_STARTED=0
BACKUP_CREATED=0
UPDATE_TREE_MUTATED=0
FRESH_TREE_RETAINED=0
ROOT_ARTIFACTS_BACKED_UP=0
ROLLBACK_STARTED=0
SUPPORT_WORK=""
SUPPORT_ZIP=""
BACKUP="$DOWNLOAD_DIR/zendure-controller-backup-${STAMP}.tar.gz"
CONFIG_BACKUP="$DOWNLOAD_DIR/config.pre-v19.0.2.${STAMP}.json"
ROOT_ARTIFACT_BACKUP="/var/backups/zec-v19.0.2-root-artifacts-${STAMP}"
INSTALL_REPORT="$DOWNLOAD_DIR/zec_${VERSION}_install_report_${STAMP}.json"
INSTALL_REPORT_COMPAT="/tmp/zec_${VERSION}_install_report.json"
BACKUP_SHA256=""
BACKUP_SIZE="0"
BACKUP_FILE_SIGNATURES="null"
CONTROLLER_WAS_ACTIVE=0
REPLAY_WAS_ACTIVE=0
PREVIEW_WAS_ACTIVE=0

ROOT_ARTIFACTS=(
  "/usr/local/sbin/zendure-controller-restart"
  "/etc/sudoers.d/zendure-controller"
  "/etc/systemd/system/zendure-controller.service"
  "/etc/systemd/system/zendure-replay.service"
  "/etc/systemd/system/zendure-status-preview.service"
)

cleanup_stage() { if [ "$STAGE_CREATED" -eq 1 ]; then rm -rf "$STAGE_BASE" 2>/dev/null || true; fi; }

start_support_capture() {
  local stage="$1" code="$2"
  [ -n "$SUPPORT_WORK" ] && return 0
  local tool="$SCRIPT_DIR/zec_support_bundle.py"
  [ -f "$tool" ] || return 0
  SUPPORT_WORK="$(python3 "$tool" collect \
    --label "v19.0.2-installer-failure" --output-dir "$DOWNLOAD_DIR" \
    --target "$TARGET" --config "$TARGET/config.json" --install-log "$INSTALL_LOG" \
    --manifest-report "$MANIFEST_FAILURE_REPORT" \
    --since-epoch "$INSTALL_START_EPOCH" --stage "$stage" --error-code "$code" \
    --package-sha256 "$PACKAGE_SHA256" --source-version "$EXPECTED_SOURCE_VERSION" \
    --source-build-id "$EXPECTED_SOURCE_BUILD_ID" --target-version "$EXPECTED_TARGET_VERSION" \
    --target-build-id "$EXPECTED_TARGET_BUILD_ID" --defer-finalize 2>/dev/null | tail -n 1 || true)"
}

finalize_support_capture() {
  local result="$1" code="$2" verification="${3:-}"
  local -a rollback_code_arg=()
  [ -z "$verification" ] || rollback_code_arg+=(--rollback-verification "$verification")
  [ -z "$code" ] || rollback_code_arg+=(--rollback-exit-code "$code")
  [ -n "$SUPPORT_WORK" ] || return 0
  SUPPORT_ZIP="$(python3 "$SCRIPT_DIR/zec_support_bundle.py" finalize \
    --work-dir "$SUPPORT_WORK" --output-dir "$DOWNLOAD_DIR" \
    --rollback-result "$result" "${rollback_code_arg[@]}" 2>/dev/null | tail -n 1 || true)"
  [ -n "$SUPPORT_ZIP" ] && echo "Automatisches Diagnosepaket: $SUPPORT_ZIP"
}

post_rollback_diagnostics() {
  local rollback_rc="$1" since="$2" result
  # If the pre-rollback collector failed, still try to preserve a private
  # post-only bundle. Never archive its partially collected raw predecessor.
  if [ -z "$SUPPORT_WORK" ]; then
    SUPPORT_WORK="$(mktemp -d "$DOWNLOAD_DIR/zec_${VERSION}_rollback_${STAMP}_XXXXXXXX" 2>/dev/null)" || return 1
    echo "WARNUNG: Vor-Rollback-Diagnose nicht verfügbar; Post-Rollback-Evidenz separat." >&2
  fi
  result="$(timeout 120s python3 "$SCRIPT_DIR/zec_support_bundle.py" post-rollback \
    --work-dir "$SUPPORT_WORK" --target "$TARGET" --install-mode "$INSTALL_MODE" \
    --rollback-exit-code "$rollback_rc" --source-version "$EXPECTED_SOURCE_VERSION" \
    --source-build-id "$EXPECTED_SOURCE_BUILD_ID" --since-epoch "$since" \
    --controller-was-active "$CONTROLLER_WAS_ACTIVE" --replay-was-active "$REPLAY_WAS_ACTIVE" \
    --preview-was-active "$PREVIEW_WAS_ACTIVE" 2>/dev/null)" || return 1
  case "$result" in
    ROLLBACK_VERIFIED|ROLLBACK_COMPLETED_WITH_WARNINGS|ROLLBACK_FAILED_OR_UNVERIFIED)
      ROLLBACK_VERIFICATION="$result" ;;
    *) return 1 ;;
  esac
}

restore_previous_services() {
  if [ "$CONTROLLER_WAS_ACTIVE" -eq 1 ]; then sudo systemctl start zendure-controller.service || return 1; fi
  if [ "$REPLAY_WAS_ACTIVE" -eq 1 ]; then sudo systemctl start zendure-replay.service || return 1; fi
  if [ "$PREVIEW_WAS_ACTIVE" -eq 1 ]; then sudo systemctl start zendure-status-preview.service || return 1; fi
  return 0
}

stop_update_services() {
  sudo systemctl stop zendure-controller.service || return 1
  zec_verify_stopped_unit zendure-controller.service || return 1
  local unit
  for unit in zendure-replay.service zendure-status-preview.service; do
    if [ -e "/etc/systemd/system/$unit" ] || systemctl is-active --quiet "$unit"; then
      sudo systemctl stop "$unit" || return 1
    fi
    zec_verify_stopped_unit "$unit" || return 1
  done
  zec_acquire_stopped_owner_lock "$TARGET" || return 1
  return 0
}

rollback_safety_hold() {
  # The stopped tree and backup remain available. Disable automatic startup;
  # this does not claim physical neutralization or prevent a manual start.
  if ! sudo systemctl disable zendure-controller.service; then
    echo "WARNUNG: Automatischen ZEC-Start nicht nachweislich deaktiviert." >&2
  fi
  echo "ROLLBACK_SAFETY_HOLD: Keine automatische Aktivierung des Vorgängers. Originalbestand und Backup erhalten. Anlage vor Ort prüfen; Herstellerverfahren nur mit exklusiver Steuerungsautorität und bestätigten Schutzgrenzen. Nicht erneut installieren oder Marker löschen." >&2
  return 79
}

rollback_update() {
  stop_update_services || return 1
  if ! zec_command_history_absent "$TARGET"; then
    rollback_safety_hold; return 79
  fi
  if [ "$UPDATE_TREE_MUTATED" -eq 1 ]; then
    [ "$BACKUP_CREATED" -eq 1 ] && [ "$ROOT_ARTIFACTS_BACKED_UP" -eq 1 ] || return 1
    local restore_rc=0
    zec_restore_installation_tree "$TARGET" "$BACKUP" "$BACKUP_SHA256" "$BACKUP_SIZE" || restore_rc=$?
    if [ "$restore_rc" -eq 79 ]; then
      rollback_safety_hold; return 79
    fi
    [ "$restore_rc" -eq 0 ] || return 1
    zec_restore_root_artifacts "$ROOT_ARTIFACT_BACKUP" "${ROOT_ARTIFACTS[@]}" || return 1
    sudo systemctl daemon-reload || return 1
  fi
  zec_release_stopped_owner_lock
  restore_previous_services || return 1
  return 0
}

rollback_fresh() {
  local unit
  # A partial fresh install may not have created all unit files yet.
  [ "$ROOT_ARTIFACTS_BACKED_UP" -eq 1 ] || return 1
  for unit in zendure-controller.service zendure-replay.service zendure-status-preview.service; do
    if [ -e "/etc/systemd/system/$unit" ] || systemctl is-active --quiet "$unit"; then
      sudo systemctl disable --now "$unit" || return 1
    fi
    zec_verify_stopped_unit "$unit" || return 1
  done
  if [ -e "$TARGET" ] || [ -L "$TARGET" ]; then
    zec_acquire_stopped_owner_lock "$TARGET" || return 1
    if ! zec_command_history_absent "$TARGET"; then
      rollback_safety_hold; return 79
    fi
  fi
  zec_restore_root_artifacts "$ROOT_ARTIFACT_BACKUP" "${ROOT_ARTIFACTS[@]}" || return 1
  if [ -e "$TARGET" ] || [ -L "$TARGET" ]; then
    zec_retain_failed_fresh_tree "$TARGET" || return 1
    FRESH_TREE_RETAINED=1
  fi
  zec_release_stopped_owner_lock
  sudo systemctl daemon-reload || return 1
  return 0
}

on_error() {
  local code="${1:-1}" line="${2:-0}"
  [ "$code" -eq 0 ] && return 0
  # ERR is inherited by subshells because this installer uses errtrace (-E).
  # Only the main shell may capture support data or perform rollback; otherwise
  # one failing subshell can finalize the same installer failure twice.
  if [ "$BASHPID" != "$MAIN_BASHPID" ]; then
    trap - ERR EXIT
    exit "$code"
  fi
  [ "$ROLLBACK_STARTED" -eq 1 ] && exit "$code"
  ROLLBACK_STARTED=1
  trap - ERR EXIT
  set +e
  echo
  echo "FEHLER: V19.0.2 Installer abgebrochen (rc=$code, line=$line, mode=$INSTALL_MODE)."
  start_support_capture "pre_rollback" "RC_${code}_LINE_${line}"
  local rollback_result="not_required_preflight" rollback_rc="" rollback_epoch
  ROLLBACK_VERIFICATION="NOT_APPLICABLE"
  rollback_epoch="$(date +%s)"
  if [ "$INSTALLATION_STARTED" -eq 1 ]; then
    if [ -n "${ZEC_DEPLOYMENT_TXID:-}" ]; then
      zec_deployment_record ROLLBACK_IN_PROGRESS || echo "WARNUNG: Deploymentjournal nicht fortschreibbar; Originale erhalten."
    fi
    if [ "$INSTALL_MODE" = "SUPPORTED_UPDATE" ]; then
      if rollback_update; then
        rollback_rc=0
        rollback_result="update_rollback_completed"
      else
        rollback_rc=$?
        rollback_result="update_rollback_failed"
      fi
    elif [ "$INSTALL_MODE" = "CLEAN_FRESH_INSTALL" ]; then
      if rollback_fresh; then
        rollback_rc=0
        rollback_result="fresh_install_rollback_completed"
      else
        rollback_rc=$?
        rollback_result="fresh_install_rollback_failed"
      fi
    fi
  fi
  if [ -n "$rollback_rc" ]; then
    ROLLBACK_VERIFICATION="ROLLBACK_FAILED_OR_UNVERIFIED"
    post_rollback_diagnostics "$rollback_rc" "$rollback_epoch" || echo "WARNUNG: Post-Rollback-Diagnostik unvollständig."
    # A failed restore can never be promoted by an endpoint observation.
    if [ "$rollback_rc" -ne 0 ]; then ROLLBACK_VERIFICATION="ROLLBACK_FAILED_OR_UNVERIFIED"; fi
  fi
  if [ -n "${ZEC_DEPLOYMENT_TXID:-}" ]; then
    if [ "$INSTALLATION_STARTED" -eq 0 ]; then
      zec_deployment_record ABORTED_BEFORE_MUTATION || true
    elif [ "$rollback_rc" = 0 ] && [ "$ROLLBACK_VERIFICATION" = ROLLBACK_VERIFIED ]; then
      if [ "$UPDATE_TREE_MUTATED" -eq 1 ] || [ "${FRESH_TREE_RETAINED:-0}" -eq 1 ]; then
        zec_deployment_record ROLLBACK_RESTORED "" "$ROLLBACK_VERIFICATION" || true
      else
        zec_deployment_record ROLLBACK_VERIFIED_NO_TREE "" "$ROLLBACK_VERIFICATION" || true
      fi
    else
      zec_deployment_record NEEDS_REVIEW "" "$ROLLBACK_VERIFICATION" || true
    fi
  fi
  echo "Rollback-Ergebnis: $rollback_result"
  echo "ROLLBACK_VERIFICATION=$ROLLBACK_VERIFICATION"
  case "$ROLLBACK_VERIFICATION" in
    ROLLBACK_VERIFIED) echo "Vorheriger Zustand bestätigt; keine weitere Wiederherstellungsaktion erforderlich." ;;
    ROLLBACK_COMPLETED_WITH_WARNINGS) echo "Vorheriger Zustand wiederhergestellt; Runtime-Warnungen beachten. Kein erneuter Rollback." ;;
    ROLLBACK_FAILED_OR_UNVERIFIED) echo "Keine erneute Installation. Diagnosepaket und Rollback-Backup erhalten und zur Analyse bereitstellen." ;;
  esac
  finalize_support_capture "$rollback_result" "$rollback_rc" "$ROLLBACK_VERIFICATION"
  echo "Persistentes Installerlog: $INSTALL_LOG"
  cleanup_stage
  exit "$code"
}
trap 'on_error $? $LINENO' ERR
trap 'on_error $? $LINENO' EXIT

require_basic_contract() {
  [ "$(id -un)" = "pi" ] || { echo "FEHLER: Installer muss als Benutzer pi gestartet werden (sudo wird gezielt intern verwendet)."; return 1; }
  getent group pi >/dev/null || { echo "FEHLER: Gruppe pi fehlt."; return 1; }
  [ -d /home/pi ] || { echo "FEHLER: /home/pi fehlt."; return 1; }
  [ -d "$DOWNLOAD_DIR" ] || { echo "FEHLER: $DOWNLOAD_DIR fehlt."; return 1; }
  [ -w "$DOWNLOAD_DIR" ] || { echo "FEHLER: $DOWNLOAD_DIR ist nicht beschreibbar; persistente Installations-/Rollback-Evidenz kann nicht erzeugt werden."; return 1; }
}

verify_manifest_at() {
  local root="$1"
  [ -f "$root/$SOURCE_MANIFEST" ] || { echo "FEHLER: $SOURCE_MANIFEST fehlt."; return 1; }
  local -a scope
  if [ "$root" = "$STAGED_ROOT" ]; then
    scope=(--require-complete)
  elif [ "$root" = "$TARGET" ]; then
    scope=(--installed-tree)
  else
    echo "FEHLER: Unbekannter Manifest-Prüfpfad."; return 1
  fi
  # Always use the staged verifier, not potentially stale target code.
  if [ "$root" = "$TARGET" ] && ! cmp -s "$STAGED_ROOT/$SOURCE_MANIFEST" "$root/$SOURCE_MANIFEST"; then
    echo "FEHLER: MANIFEST_IDENTITY_MISMATCH: $root/$SOURCE_MANIFEST" >&2
    return 1
  fi
  local report rc
  if report="$(PYTHONDONTWRITEBYTECODE=1 python3 "$STAGED_ROOT/tools/deployment_contract.py" verify-manifest \
    --root "$root" --manifest "$SOURCE_MANIFEST" "${scope[@]}" --json)"; then
    return 0
  else
    rc=$?
    # The persistent installer log is captured and redacted in the support ZIP.
    printf 'MANIFEST_VERIFICATION_FAILED rc=%s\n%s\n' "$rc" "$report" >&2
    if [ -n "${MANIFEST_FAILURE_REPORT:-}" ] && [ -n "$report" ]; then
      (umask 077; printf '%s\n' "$report" >"$MANIFEST_FAILURE_REPORT") || echo "WARNUNG: Separater Manifestbericht nicht speicherbar." >&2
    fi
    return "$rc"
  fi
}

verify_release_tree_hygiene_at() {
  local root="$1"
  PYTHONDONTWRITEBYTECODE=1 python3 "$root/tools/deployment_contract.py" release-hygiene \
    --root "$root" --manifest "$SOURCE_MANIFEST" --json >/dev/null
}

verify_build_evidence_at() {
  local root="$1"
  PYTHONDONTWRITEBYTECODE=1 python3 "$root/tools/deployment_contract.py" verify-build-evidence \
    --root "$root" --evidence "validation/V19_0_2_BUILD_EVIDENCE.json" \
    --expected-version "$EXPECTED_TARGET_VERSION" --expected-label "V19.0.2" \
    --expected-build "$EXPECTED_TARGET_BUILD_ID" --json >/dev/null
  echo "Build-Testevidenz für V19.0.2 verifiziert."
}

verify_js_at() {
  local root="$1"
  if command -v node >/dev/null 2>&1; then
    node --check "$root/static/status_v2.js"
    node --check "$root/static/settings_v2.js"
    node --check "$root/static/graph_v14_1.js"
  else
    echo "INFO: Node.js ist nicht installiert; Manifestnachweis bleibt maßgeblich."
  fi
}

verify_import_identity_at() {
  local root="$1"
  (
    trap - ERR
    cd "$root"
    python3 - "$EXPECTED_TARGET_VERSION" "$EXPECTED_TARGET_BUILD_ID" <<'PYIDENTITY'
import sys
from pathlib import Path
import version
expected_path = Path.cwd() / "version.py"
if (Path(version.__file__).resolve() != expected_path.resolve()
        or version.APP_VERSION != sys.argv[1]
        or version.APP_BUILD_ID != sys.argv[2]
        or version.APP_VERSION_LABEL != "V" + sys.argv[1]):
    raise SystemExit("PYTHON_IMPORT_IDENTITY_MISMATCH: " + str(version.__file__) + " " + version.APP_BUILD_ID)
print("PYTHON_IMPORT_IDENTITY=PASS")
PYIDENTITY
  )
}

compile_release_python_at() {
  local root="$1"
  # Explicitly compile only shipped program sources, never user data. Unlike
  # timestamp bytecode, checked-hash bytecode cannot validate changed bytes
  # merely because size and mtime match. Available on supported Python 3.9+.
  python3 - "$root" "$SOURCE_MANIFEST" <<'PYCOMPILE'
import hashlib
import py_compile
import re
import sys
from pathlib import Path, PurePosixPath

root = Path(sys.argv[1]).resolve()
manifest = root / sys.argv[2]
compiled = 0
seen = set()
for line in manifest.read_text(encoding="utf-8").splitlines():
    if not line:
        continue
    match = re.fullmatch(r"([0-9a-fA-F]{64})  (.+)", line)
    if match is None:
        raise SystemExit("PYTHON_COMPILE_MANIFEST_INVALID")
    rel = PurePosixPath(match.group(2))
    if rel.is_absolute() or ".." in rel.parts or not rel.parts or rel in seen:
        raise SystemExit("PYTHON_COMPILE_PATH_INVALID: " + str(rel))
    seen.add(rel)
    if rel.suffix != ".py":
        continue
    source = root.joinpath(*rel.parts)
    if (not source.is_file() or source.resolve() != source
            or hashlib.sha256(source.read_bytes()).hexdigest() != match.group(1).lower()):
        raise SystemExit("PYTHON_COMPILE_SOURCE_MISMATCH: " + str(rel))
    py_compile.compile(str(source), doraise=True, optimize=0,
                       invalidation_mode=py_compile.PycInvalidationMode.CHECKED_HASH)
    compiled += 1
if not compiled:
    raise SystemExit("PYTHON_COMPILE_EMPTY_MANIFEST")
print("PYTHON_CHECKED_HASH_COMPILE=PASS count=" + str(compiled))
PYCOMPILE
}

verify_runtime_readiness_smoke() {
  local root="$1"
  (
    trap - ERR
    cd "$root"
    ZEC_INSTALLER_PREFLIGHT=1 PYTHONWARNINGS="error::ResourceWarning" PYTHONDONTWRITEBYTECODE=1 python3 - "$EXPECTED_TARGET_VERSION" "$EXPECTED_TARGET_BUILD_ID" <<'PYSMOKE'
import sys
from config_manager import DEFAULT_CONFIG
from state import ControllerState
from web_ui import build_health_payload, build_ready_payload

state = ControllerState()
max_age = int(DEFAULT_CONFIG.get("ZENDURE_COMMAND_STATE_FRESH_SECONDS", 30))
snapshot = state.readiness_snapshot(max_age)
assert snapshot["second_battery_valid"] is False
assert snapshot["second_battery_validity_reason"] == "SECOND_BATTERY_MISSING"
health = build_health_payload(snapshot)
assert health["alive"] is True
assert health["version"] == sys.argv[1] and health["build_id"] == sys.argv[2], health
ready = build_ready_payload(DEFAULT_CONFIG, snapshot)
assert isinstance(ready, dict)
assert ready["ready"] is False
assert ready["version"] == sys.argv[1] and ready["build_id"] == sys.argv[2], ready
assert isinstance(ready.get("failed_checks"), list)
print("Runtime-Readiness-Smoke-Test bestanden.")
PYSMOKE
    # Use the same interpreter as the installed systemd services. The probe
    # runs real entrypoints in a disposable, manifest-bound source projection;
    # it never opens the installed configuration, lock or device transports.
    # The isolated launcher chooses the service-specific dependency context:
    # controller/replay user site; preview system-only (ProtectHome=true).
    /usr/bin/python3 -I -B -W error::ResourceWarning "$root/tools/runtime_startup_probe.py" \
      --root "$root" --manifest "$SOURCE_MANIFEST" \
      --version "$EXPECTED_TARGET_VERSION" --build "$EXPECTED_TARGET_BUILD_ID"
  )
}

space_preflight_gate() {
  # Low-space failures must not trigger a potentially large support archive.
  # Preserve detailed JSON in the installer log; never enter product mutation.
  if ! PYTHONDONTWRITEBYTECODE=1 python3 "$@" --json; then
    echo "FEHLER: Speicherreserve nicht ausreichend oder nicht zuverlässig ermittelbar."
    echo "STORAGE_PREFLIGHT=FAIL"
    echo "PRODUCTIVE_CHANGES=NONE"
    trap - ERR EXIT
    cleanup_stage
    exit 1
  fi
  echo "STORAGE_PREFLIGHT=PASS"
}

package_preflight() {
  [ -f "$ZIP" ] || { echo "FEHLER: ZIP nicht gefunden: $ZIP"; return 1; }
  PACKAGE_SHA256="$(sha256sum "$ZIP" | awk '{print $1}')"
  unzip -tq "$ZIP" >/dev/null
  space_preflight_gate "$SCRIPT_DIR/deployment_contract.py" space-preflight --phase stage --stage "$STAGE_BASE" --archive "$ZIP"
  mkdir "$STAGE_BASE"
  STAGE_CREATED=1
  unzip -q "$ZIP" -d "$STAGE_BASE"
  [ -d "$STAGED_ROOT" ] || { echo "FEHLER: erwarteter ZIP-Root fehlt: $STAGED_ROOT"; return 1; }
  python3 "$STAGED_ROOT/tools/deployment_contract.py" identity \
    --version-file "$STAGED_ROOT/version.py" \
    --expected-version "$EXPECTED_TARGET_VERSION" \
    --expected-build "$EXPECTED_TARGET_BUILD_ID" --json \
    >"$STAGE_BASE/package_identity.json"
  echo "Package-Identität: PASS"
  verify_release_tree_hygiene_at "$STAGED_ROOT"
  verify_manifest_at "$STAGED_ROOT"
  PYTHONDONTWRITEBYTECODE=1 python3 "$STAGED_ROOT/tools/validate_release_datasheet.py" --root "$STAGED_ROOT"
  PYTHONPYCACHEPREFIX="$STAGE_BASE/compiled" compile_release_python_at "$STAGED_ROOT"
  verify_import_identity_at "$STAGED_ROOT"
  verify_js_at "$STAGED_ROOT"
  bash -n "$STAGED_ROOT/tools/install_zendure_controller.sh"
  verify_runtime_readiness_smoke "$STAGED_ROOT"
  bash -n "$STAGED_ROOT/tools/uninstall_zendure_controller.sh"
  bash -n "$STAGED_ROOT/tools/update_zendure_controller.sh"
  verify_build_evidence_at "$STAGED_ROOT"
}

system_dependency_preflight() {
  require_basic_contract
  local dep_json="$STAGE_BASE/dependencies.json"
  python3 "$STAGED_ROOT/tools/deployment_contract.py" dependencies --json >"$dep_json" || true
  python3 - "$dep_json" <<'PY'
import json,sys
p=json.load(open(sys.argv[1],encoding='utf-8'))
if not p.get('ok'):
    print('FEHLER: Runtime-/Installerabhängigkeiten fehlen.')
    if p.get('missing_tools'): print('Fehlende Systemwerkzeuge:', ', '.join(p['missing_tools']))
    if p.get('missing_python'): print('Fehlende Python-Abhängigkeiten:', ', '.join(p['missing_python']))
    if p.get('install_hint'): print('Copy-Paste-Installationsbefehl:\n' + p['install_hint'])
    raise SystemExit(1)
print('Dependency-Preflight: PASS')
PY
}

classify_mode() {
  local state_json="$STAGE_BASE/state.json"
  python3 "$STAGED_ROOT/tools/deployment_contract.py" classify \
    --expected-version "$EXPECTED_SOURCE_VERSION" --expected-build "$EXPECTED_SOURCE_BUILD_ID" --json >"$state_json"
  if python3 -c 'import json,sys; i=json.load(open(sys.argv[1]))["identity"]; sys.exit(0 if (i["version"],i["build_id"])==("18.4.4","v18.4.4-20261211") else 1)' "$state_json"; then
    EXPECTED_SOURCE_VERSION="18.4.4"
    EXPECTED_SOURCE_BUILD_ID="v18.4.4-20261211"
    python3 "$STAGED_ROOT/tools/deployment_contract.py" classify --expected-version "$EXPECTED_SOURCE_VERSION" --expected-build "$EXPECTED_SOURCE_BUILD_ID" --json >"$state_json"
  fi
  if python3 -c 'import json,sys; i=json.load(open(sys.argv[1]))["identity"]; sys.exit(0 if (i["version"],i["build_id"])==("18.4.5","v18.4.5-20261215") else 1)' "$state_json"; then
    EXPECTED_SOURCE_VERSION="18.4.5"
    EXPECTED_SOURCE_BUILD_ID="v18.4.5-20261215"
    python3 "$STAGED_ROOT/tools/deployment_contract.py" classify --expected-version "$EXPECTED_SOURCE_VERSION" --expected-build "$EXPECTED_SOURCE_BUILD_ID" --json >"$state_json"
  fi
  if python3 -c 'import json,sys; i=json.load(open(sys.argv[1]))["identity"]; sys.exit(0 if (i["version"],i["build_id"])==("18.4.6","v18.4.6-20261218") else 1)' "$state_json"; then
    EXPECTED_SOURCE_VERSION="18.4.6"
    EXPECTED_SOURCE_BUILD_ID="v18.4.6-20261218"
    python3 "$STAGED_ROOT/tools/deployment_contract.py" classify --expected-version "$EXPECTED_SOURCE_VERSION" --expected-build "$EXPECTED_SOURCE_BUILD_ID" --json >"$state_json"
  fi
  if python3 -c 'import json,sys; i=json.load(open(sys.argv[1]))["identity"]; sys.exit(0 if (i["version"],i["build_id"])==("18.4.7","v18.4.7-20261219") else 1)' "$state_json"; then
    EXPECTED_SOURCE_VERSION="18.4.7"
    EXPECTED_SOURCE_BUILD_ID="v18.4.7-20261219"
    python3 "$STAGED_ROOT/tools/deployment_contract.py" classify --expected-version "$EXPECTED_SOURCE_VERSION" --expected-build "$EXPECTED_SOURCE_BUILD_ID" --json >"$state_json"
  fi
  if python3 -c 'import json,sys; i=json.load(open(sys.argv[1]))["identity"]; sys.exit(0 if (i["version"],i["build_id"])==("18.4.8","v18.4.8-20261220") else 1)' "$state_json"; then
    EXPECTED_SOURCE_VERSION="18.4.8"
    EXPECTED_SOURCE_BUILD_ID="v18.4.8-20261220"
    python3 "$STAGED_ROOT/tools/deployment_contract.py" classify --expected-version "$EXPECTED_SOURCE_VERSION" --expected-build "$EXPECTED_SOURCE_BUILD_ID" --json >"$state_json"
  fi
  if python3 -c 'import json,sys; i=json.load(open(sys.argv[1]))["identity"]; sys.exit(0 if (i["version"],i["build_id"])==("18.4.9","v18.4.9-20261221") else 1)' "$state_json"; then
    EXPECTED_SOURCE_VERSION="18.4.9"
    EXPECTED_SOURCE_BUILD_ID="v18.4.9-20261221"
    python3 "$STAGED_ROOT/tools/deployment_contract.py" classify --expected-version "$EXPECTED_SOURCE_VERSION" --expected-build "$EXPECTED_SOURCE_BUILD_ID" --json >"$state_json"
  fi
  INSTALL_MODE="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["state"])' "$state_json")"
  echo "INSTALL_MODE=$INSTALL_MODE"
  if [ "$INSTALL_MODE" = "AMBIGUOUS_OR_PARTIAL_INSTALL" ]; then
    echo "FEHLER: Unvollständige oder nicht unterstützte ZEC-Installation erkannt. Es wurden keine Änderungen vorgenommen."
    python3 - "$state_json" <<'PY'
import json,sys
p=json.load(open(sys.argv[1])); print('Gefundene aktive Artefakte:'); [print(' - '+x) for x in p.get('found',[])]
print('Identität:',p.get('identity'))
PY
    return 1
  fi
  if [ "$INSTALL_MODE" = "CLEAN_FRESH_INSTALL" ] && [ "$FRESH_ASSERT" -ne 1 ]; then
    echo "FEHLER: Neuer Clean Fresh Install verlangt ausdrücklich --fresh-install; keine automatische Umdeutung eines Aufrufs." >&2
    return 1
  fi
  if [ "$FRESH_ASSERT" -eq 1 ] && [ "$INSTALL_MODE" != "CLEAN_FRESH_INSTALL" ]; then
    echo "FEHLER: --fresh-install darf ausschließlich bei CLEAN_FRESH_INSTALL verwendet werden."
    return 1
  fi
  if [ "$ALLOW_DEGRADED_TELEMETRY" -eq 1 ] && [ "$INSTALL_MODE" != "SUPPORTED_UPDATE" ]; then
    echo "FEHLER: --allow-degraded-telemetry ist ausschließlich für SUPPORTED_UPDATE zulässig."
    return 1
  fi
  if [ "$WEB_PORT_EXPLICIT" -eq 1 ] && [ "$INSTALL_MODE" != "CLEAN_FRESH_INSTALL" ]; then
    echo "FEHLER: --web-port ist ausschließlich für CLEAN_FRESH_INSTALL zulässig."
    return 1
  fi
}

mode_specific_preflight() {
  if [ "$INSTALL_MODE" = "CLEAN_FRESH_INSTALL" ]; then
    EFFECTIVE_WEB_PORT="$WEB_PORT"
    python3 "$STAGED_ROOT/tools/deployment_contract.py" port-check "$EFFECTIVE_WEB_PORT" --json >"$STAGE_BASE/port.json" || {
      echo "FEHLER: WEB_PORT $EFFECTIVE_WEB_PORT ist bereits belegt oder nicht bindbar."; return 1;
    }
  else
    EFFECTIVE_WEB_PORT="$(python3 "$STAGED_ROOT/tools/deployment_contract.py" endpoint --target "$TARGET" --json | python3 -c 'import json,sys; print(json.load(sys.stdin)["port"])')"
    [ -f "$TARGET/config.json" ] || { echo "FEHLER: config.json fehlt im unterstützten Updatezustand."; return 1; }
    # Inspect before stopping services or making a potentially expensive backup.
    # The stopped-tree check still runs again immediately before cleanup.
    if ! python3 "$STAGED_ROOT/tools/deployment_contract.py" cleanup-obsolete-caches \
      --target "$TARGET" --staged-root "$STAGED_ROOT" --include-active --json \
      >"$STAGE_BASE/cache_preflight.json"; then
      cat "$STAGE_BASE/cache_preflight.json" >&2
      echo "PYTHON_CACHE_PREFLIGHT=FAIL"
      return 1
    fi
    echo "PYTHON_CACHE_PREFLIGHT=PASS"
    (cd "$STAGED_ROOT" && python3 tools/migrate_config_to_current.py --config "$TARGET/config.json" --check-only --json >"$STAGE_BASE/migration_preflight.json")
    (cd "$STAGED_ROOT" && python3 tools/v14_cutover.py verify --config "$TARGET/config.json" --runtime-root "$TARGET" --json >"$STAGE_BASE/graph_preflight.json")
  fi
}

package_preflight
system_dependency_preflight
ZEC_DEPLOYMENT_TOOL="$STAGED_ROOT/tools/deployment_contract.py"
hotfix() (cd "$STAGED_ROOT" && python3 -B -m tools.hotfix_update "$@")
# Both verified predecessors use the program-only transaction. Never
# silently route a partial slot installation back to the full-tree updater.
PROGRAMS="$(dirname "$TARGET")/zec-programs"
PREDECESSOR_TAG="V${EXPECTED_SOURCE_VERSION//./_}"
if [ -e "$PROGRAMS" ] || [ -L "$PROGRAMS" ] || [ -e "$TARGET/${PREDECESSOR_TAG}_SOURCE_MANIFEST.sha256" ] ||
   grep -Eq '^APP_BUILD_ID[[:space:]]*=.*v18[.]5[.]0-' "$TARGET/version.py" 2>/dev/null; then
  [ "$FRESH_ASSERT$WEB_PORT_EXPLICIT$PROTECTED_UPDATE" = 000 ] &&
    [ -z "$REVIEW_RESTORED$RESUME_UPDATE$INSPECT_UPDATE" ] || { echo "SLOT_OPTION_CONFLICT"; exit 2; }
  [ "$RESTORE_PROGRAM$PREFLIGHT_ONLY" != 11 ] || exit 2
  INSTALL_MODE=SUPPORTED_UPDATE
  (
    cd "$STAGED_ROOT"
    python3 -B tools/migrate_config_to_current.py --config "$TARGET/config.json" --check-only --json >"$STAGE_BASE/migration_preflight.json"
    python3 -B tools/v14_cutover.py verify --config "$TARGET/config.json" --runtime-root "$TARGET" --json >"$STAGE_BASE/graph_preflight.json"
    python3 -B -m tools.slot_install "$TARGET" "$ZEC_DEPLOYMENT_RECORD" "$ZEC_DEPLOYMENT_FD" "$STAMP-$$" "$PACKAGE_SHA256" "$INSTALL_REPORT" "$INSTALL_LOG" "$PREFLIGHT_ONLY" "$RESTORE_PROGRAM"
  )
  trap - ERR EXIT
  cleanup_stage
  echo "Persistentes Installerlog: $INSTALL_LOG"
  exit 0
fi
[ "$RESTORE_PROGRAM" = 0 ] || { echo "NO_PROGRAM_TRANSACTION"; exit 2; }
if [ -n "$RESUME_UPDATE" ]; then
  [ "$PREFLIGHT_ONLY" -eq 0 ] && [ -z "$INSPECT_UPDATE$REVIEW_RESTORED" ] && [ "$FRESH_ASSERT" -eq 0 ] && [ "$PROTECTED_UPDATE" -eq 0 ] || exit 2
  hotfix inspect-update "$TARGET" "$ZEC_DEPLOYMENT_RECORD" "$RESUME_UPDATE" "$ZEC_DEPLOYMENT_FD"
  zec_verify_root_artifacts "/var/backups/zec-v18.4.7-root-artifacts-${RESUME_UPDATE%-*}" snapshot "${ROOT_ARTIFACTS[@]}"
  hotfix resume-update "$TARGET" "$ZEC_DEPLOYMENT_RECORD" "$RESUME_UPDATE" "$ZEC_DEPLOYMENT_FD" "$REPLAY_TARGET" "$ALLOW_DEGRADED_TELEMETRY"
  trap - ERR EXIT
  cleanup_stage
  exit 0
fi
if [ -n "$INSPECT_UPDATE" ]; then
  [ "$PREFLIGHT_ONLY" -eq 1 ] && [ -z "$REVIEW_RESTORED" ] && [ "$FRESH_ASSERT" -eq 0 ] || exit 2
  hotfix inspect-update "$TARGET" "$ZEC_DEPLOYMENT_RECORD" "$INSPECT_UPDATE" "$ZEC_DEPLOYMENT_FD"
  trap - ERR EXIT
  cleanup_stage
  exit 0
fi
if [ -n "$REVIEW_RESTORED" ]; then
  hotfix review "$TARGET" "$ZEC_DEPLOYMENT_RECORD" "$REVIEW_RESTORED" "$ZEC_DEPLOYMENT_FD"
fi
[ -n "$REVIEW_RESTORED" ] || python3 "$ZEC_DEPLOYMENT_TOOL" rollback-lifecycle --target "$TARGET" --record "$ZEC_DEPLOYMENT_RECORD" --json
classify_mode
if [ "$PROTECTED_UPDATE" = 1 ] || [ -n "$REVIEW_RESTORED" ]; then
  [ "$INSTALL_MODE" = SUPPORTED_UPDATE ] || { echo "Nur unterstützte Updates"; exit 2; }
fi
if [ "$PROTECTED_UPDATE" = 1 ]; then
  HISTORY_BINDING="$(hotfix anchor "$TARGET")"
fi
mode_specific_preflight
SPACE_ARGS=(space-preflight --phase transaction --stage "$STAGE_BASE" --staged-root "$STAGED_ROOT"
  --target "$TARGET" --download "$DOWNLOAD_DIR" --root-backup "$ROOT_ARTIFACT_BACKUP" --mode "$INSTALL_MODE")
for artifact in "${ROOT_ARTIFACTS[@]}"; do SPACE_ARGS+=(--root-artifact "$artifact"); done
if [ "$INSTALL_MODE" = "SUPPORTED_UPDATE" ]; then
  GRAPH_DB_PATH="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["db_path"])' "$STAGE_BASE/graph_preflight.json")"
  SPACE_ARGS+=(--graph-db "$GRAPH_DB_PATH")
fi
space_preflight_gate "$STAGED_ROOT/tools/deployment_contract.py" "${SPACE_ARGS[@]}"

echo "PREFLIGHT_RESULT=PASS"
echo "INSTALL_MODE=$INSTALL_MODE"
echo "WEB_PORT=$EFFECTIVE_WEB_PORT"
echo "ALLOW_DEGRADED_TELEMETRY=$ALLOW_DEGRADED_TELEMETRY"
echo "PRODUCTIVE_CHANGES=NONE"
echo "SAFE_TO_INSTALL=yes"
echo "Persistentes Installerlog: $INSTALL_LOG"
if [ "$PREFLIGHT_ONLY" -eq 1 ]; then
  trap - ERR EXIT
  cleanup_stage
  exit 0
fi

if systemctl is-active --quiet zendure-controller.service; then CONTROLLER_WAS_ACTIVE=1; fi
if systemctl is-active --quiet zendure-replay.service; then REPLAY_WAS_ACTIVE=1; fi
if systemctl is-active --quiet zendure-status-preview.service; then PREVIEW_WAS_ACTIVE=1; fi

# Root artifacts are backed up for update and fresh install; clean fresh state
# therefore records every path as absent and gives rollback an exact contract.
ZEC_DEPLOYMENT_TXID="$STAMP-$$"
if [ -n "$REVIEW_RESTORED" ]; then
  hotfix commit "$TARGET" "$ZEC_DEPLOYMENT_RECORD" "$REVIEW_RESTORED" "$ZEC_DEPLOYMENT_FD"
  python3 "$ZEC_DEPLOYMENT_TOOL" rollback-lifecycle --target "$TARGET" --record "$ZEC_DEPLOYMENT_RECORD" --json
fi
zec_deployment_record PREPARING
if [ "$INSTALL_MODE" = "SUPPORTED_UPDATE" ]; then
  hotfix remember "$TARGET" "$ZEC_DEPLOYMENT_RECORD" "$ZEC_DEPLOYMENT_TXID" "$ZEC_DEPLOYMENT_FD" "$CONTROLLER_WAS_ACTIVE" "$REPLAY_WAS_ACTIVE" "$PREVIEW_WAS_ACTIVE"
fi
zec_backup_root_artifacts "$ROOT_ARTIFACT_BACKUP" "${ROOT_ARTIFACTS[@]}"
ROOT_ARTIFACTS_BACKED_UP=1
INSTALLATION_STARTED=1

if [ "$INSTALL_MODE" = "SUPPORTED_UPDATE" ]; then
  echo "Stoppe bestehende ZEC-Dienste..."
  stop_update_services
  if [ "$PROTECTED_UPDATE" = 1 ]; then
    [ "$(hotfix anchor "$TARGET")" = "$HISTORY_BINDING" ] || { echo "Kommandosperre verändert"; false; }
  fi
  echo "Erstelle vollständiges Rollback-Backup..."
  (cd /opt && sudo tar -czf "$BACKUP" zendure-controller)
  sudo chown pi:pi "$BACKUP"; chmod 600 "$BACKUP"
  tar -tzf "$BACKUP" >/dev/null
  BACKUP_SHA256="$(sha256sum "$BACKUP" | awk '{print $1}')"; BACKUP_SIZE="$(stat -c %s "$BACKUP")"
  BACKUP_CREATED=1
  cp "$TARGET/config.json" "$CONFIG_BACKUP"; chmod 600 "$CONFIG_BACKUP"
  BACKUP_FILE_SIGNATURES="$(python3 - "$STAGED_ROOT" "$BACKUP" "$CONFIG_BACKUP" <<'PY_SIGNATURE'
import json,sys
from pathlib import Path
sys.path.insert(0,sys.argv[1])
from tools.deployment_contract import successful_backup_file_signature
print(json.dumps({'archive':successful_backup_file_signature(Path(sys.argv[2])),
                  'config':successful_backup_file_signature(Path(sys.argv[3]))}))
PY_SIGNATURE
)"
  zec_deployment_record PREPARED
  zec_deployment_record TREE_MUTATED
  UPDATE_TREE_MUTATED=1
  echo "Bereinige alle sicher regenerierbaren Python-Caches im Programmbaum..."
  if ! python3 "$STAGED_ROOT/tools/deployment_contract.py" cleanup-obsolete-caches \
    --target "$TARGET" --staged-root "$STAGED_ROOT" --apply --json --include-active \
    >"$STAGE_BASE/obsolete_cache_cleanup.json"; then
    cat "$STAGE_BASE/obsolete_cache_cleanup.json" >&2
    false
  fi
  echo "Kopiere V19.0.2-Dateien; Benutzerdaten bleiben erhalten..."
  # Reproducible ZIP timestamps plus equal lengths do not prove equal bytes.
  rsync -a --checksum --delete \
    --exclude 'config.json' --exclude 'config.json.last-good*' --exclude 'logs/' \
    --exclude 'config-states/' --exclude '*.sqlite3' --exclude 'zec_config_snapshots.json' \
    --exclude 'zec_runtime_events.jsonl*' --exclude '.zec_first_install_bootstrap.json' \
    --exclude 'zendure_controller.lock' --exclude 'zendure_controller.instance.lock' \
    --exclude '.zec_command_continuity.json' --exclude '.zec_command_continuity.json.*' \
    --exclude '.[zZ][eE][cC]_[cC][oO][mM][mM][aA][nN][dD]_[cC][oO][nN][tT][iI][nN][uU][iI][tT][yY].[jJ][sS][oO][nN]' \
    --exclude '.[zZ][eE][cC]_[cC][oO][mM][mM][aA][nN][dD]_[cC][oO][nN][tT][iI][nN][uU][iI][tT][yY].[jJ][sS][oO][nN].*' \
    --exclude '.[zZ][eE][cC]_[pP][rR][oO][tT][eE][cC][tT][iI][oO][nN]_[hH][iI][sS][tT][oO][rR][yY].[jJ][sS][oO][nN]' --exclude '.[zZ][eE][cC]_[pP][rR][oO][tT][eE][cC][tT][iI][oO][nN]_[hH][iI][sS][tT][oO][rR][yY].[jJ][sS][oO][nN].*' \
    --exclude '__pycache__/' --exclude '.pytest_cache/' \
    "$STAGED_ROOT/" "$TARGET/"
  # Verify immutable bytes before executing any copied code or installing root artifacts.
  verify_manifest_at "$TARGET"
  # rsync excludes staging caches; prove no old local caches survived before
  # executing *any* copied Python program, including migration.
  if ! python3 "$STAGED_ROOT/tools/deployment_contract.py" cleanup-obsolete-caches \
    --target "$TARGET" --staged-root "$STAGED_ROOT" --include-active --require-empty --json \
    >"$STAGE_BASE/post_copy_cache_check.json"; then
    cat "$STAGE_BASE/post_copy_cache_check.json" >&2
    false
  fi
  verify_import_identity_at "$TARGET"
  (cd "$TARGET" && python3 tools/migrate_config_to_current.py --config config.json --json >"$STAGE_BASE/migration_result.json")
  (cd "$TARGET" && python3 tools/v14_cutover.py verify --config "$TARGET/config.json" --runtime-root "$TARGET" --json >"$STAGE_BASE/graph_verify_prestart.json")
else
  zec_deployment_record PREPARED
  zec_deployment_record TREE_MUTATED
  echo "Erzeuge saubere V19.0.2-Fresh-Installation ohne config.json..."
  sudo install -d -o pi -g pi -m 0750 "$TARGET"
  rsync -a --exclude '__pycache__/' --exclude '.pytest_cache/' "$STAGED_ROOT/" "$TARGET/"
  sudo chown -R pi:pi "$TARGET"
  rm -f "$TARGET/config.json" "$TARGET"/config.json.last-good* 2>/dev/null || true
  rm -rf "$TARGET/config-states"; mkdir -p "$TARGET/config-states"; chmod 700 "$TARGET/config-states"
  verify_manifest_at "$TARGET"
  if ! python3 "$STAGED_ROOT/tools/deployment_contract.py" cleanup-obsolete-caches \
    --target "$TARGET" --staged-root "$STAGED_ROOT" --include-active --require-empty --json \
    >"$STAGE_BASE/post_copy_cache_check.json"; then
    cat "$STAGE_BASE/post_copy_cache_check.json" >&2
    false
  fi
  verify_import_identity_at "$TARGET"
  python3 "$TARGET/tools/deployment_contract.py" bootstrap-write --path "$BOOTSTRAP" --web-port "$EFFECTIVE_WEB_PORT" --json >/dev/null
fi

rm -rf "$TARGET/Tools"; rm -f "$TARGET/zendureController.py"
sudo chown -R pi:pi "$TARGET"
zec_normalize_install_permissions "$TARGET"
[ -f "$TARGET/config.json" ] && chmod 600 "$TARGET/config.json" || true
[ -f "$BOOTSTRAP" ] && chmod 600 "$BOOTSTRAP" || true
find "$TARGET/config-states" -maxdepth 1 -type f -name '*.zec-config.json' -exec chmod 600 {} \; 2>/dev/null || true

sudo install -o root -g root -m 0755 "$TARGET/systemd/zendure-controller-restart" /usr/local/sbin/zendure-controller-restart
sudo install -o root -g root -m 0440 "$TARGET/systemd/zendure-controller-sudoers" /etc/sudoers.d/zendure-controller
sudo visudo -cf /etc/sudoers.d/zendure-controller >/dev/null
for unit in zendure-controller.service zendure-replay.service zendure-status-preview.service; do
  sudo install -o root -g root -m 0644 "$TARGET/systemd/$unit" "/etc/systemd/system/$unit"
done
sudo systemctl daemon-reload

# Canonical service ownership: controller is enabled; replay/preview are installed
# but a fresh install must not activate them.
if [ "$INSTALL_MODE" = "CLEAN_FRESH_INSTALL" ]; then
  sudo systemctl disable zendure-replay.service zendure-status-preview.service >/dev/null 2>&1 || true
  sudo systemctl enable zendure-controller.service >/dev/null
fi

# Local post-copy verification before service start.
verify_manifest_at "$TARGET"
PYTHONDONTWRITEBYTECODE=1 python3 "$TARGET/tools/validate_release_datasheet.py" --root "$TARGET"
compile_release_python_at "$TARGET"
verify_import_identity_at "$TARGET"
verify_js_at "$TARGET"
bash -n "$TARGET/tools/install_zendure_controller.sh"
bash -n "$TARGET/tools/uninstall_zendure_controller.sh"
verify_runtime_readiness_smoke "$TARGET"
if [ "$INSTALL_MODE" = "SUPPORTED_UPDATE" ]; then
  (cd "$TARGET" && python3 tools/v14_cutover.py verify --config "$TARGET/config.json" --runtime-root "$TARGET" --json >"$STAGE_BASE/graph_verify_local.json")
fi

if [ "$PROTECTED_UPDATE" = 1 ]; then
  [ "$(hotfix anchor "$TARGET")" = "$HISTORY_BINDING" ] || { echo "Kommandosperre verloren"; false; }
fi
zec_release_stopped_owner_lock
sudo systemctl start zendure-controller.service
if [ "$INSTALL_MODE" = "SUPPORTED_UPDATE" ]; then
  if [ "$REPLAY_WAS_ACTIVE" -eq 1 ]; then sudo systemctl start zendure-replay.service; fi
  if [ "$PREVIEW_WAS_ACTIVE" -eq 1 ]; then sudo systemctl start zendure-status-preview.service; fi
fi

BASE_URL="http://127.0.0.1:${EFFECTIVE_WEB_PORT}"
if [ "$INSTALL_MODE" = "CLEAN_FRESH_INSTALL" ]; then
  echo "Fresh-Install-Abnahme (maximal 30 Sekunden)..."
  deadline=$((SECONDS+30)); ok=0
  while [ "$SECONDS" -lt "$deadline" ]; do
    h="$STAGE_BASE/health.json"; r="$STAGE_BASE/ready.json"
    if systemctl is-active --quiet zendure-controller.service \
      && curl -fsS --connect-timeout 1 --max-time 2 "$BASE_URL/health" >"$h" 2>/dev/null \
      && curl -fsS --connect-timeout 1 --max-time 2 "$BASE_URL/ready" >"$r" 2>/dev/null \
      && curl -fsS --connect-timeout 1 --max-time 2 "$BASE_URL/settings" >/dev/null 2>&1 \
      && python3 - "$h" "$r" <<PY
import json,sys
h=json.load(open(sys.argv[1])); r=json.load(open(sys.argv[2]))
assert h.get('alive') is True
assert h.get('version') == '$EXPECTED_TARGET_VERSION'
assert h.get('build_id') == '$EXPECTED_TARGET_BUILD_ID'
s=r.get('settings_runtime') or {}
assert s.get('startup_mode') == 'FIRST_INSTALL_SETUP', s
assert s.get('config_health') == 'missing', s
assert s.get('control_allowed') is False, s
assert r.get('ready') is False, r
PY
    then ok=1; break; fi
    sleep 1
  done
  [ "$ok" -eq 1 ] || { echo "FEHLER: Fresh-Install-Erfolgszustand innerhalb 30 s nicht erreicht."; false; }
  INSTALL_READINESS="FIRST_INSTALL_SETUP"
  echo "Fresh-Install-Erfolgszustand bestätigt: FIRST_INSTALL_SETUP / ready=false / control_allowed=false."
else
  echo "Update-Abnahme am tatsächlich wirksamen Webendpoint $BASE_URL (maximal 90 Sekunden)..."
  echo "Bevorzugt wird ready=true; ein ausschließlich transienter Limit-Readback-Versatz darf die Installation nicht zurückrollen."
  READY_BODY="$STAGE_BASE/ready_body.json"
  READY_JSON="$STAGE_BASE/ready_validated.json"
  READY_DEADLINE=$((SECONDS + 90))
  READY_OK=0
  TRANSITIONAL_STREAK=0
  TRANSITIONAL_ACCEPTED=0
  DEGRADED_STREAK=0
  DEGRADED_KEY=""
  DEGRADED_ACCEPTED=0
  WAIT_SEQ=0
  REPORT_SEQ=0
  DISTINCT_REPORTS=0
  NEUTRAL_STARTED=0
  PROTECTED_ACCEPTED=0
  PRIOR_OWNER=""
  while [ "$SECONDS" -lt "$READY_DEADLINE" ]; do
    if [ "${PROTECTED_UPDATE:-0}" = 1 ]; then
      if curl -fsS --max-time 4 "$BASE_URL/health" >"$STAGE_BASE/health.json" &&
         curl -fsS --max-time 4 "$BASE_URL/ready" >"$STAGE_BASE/ready.json" &&
         curl -fsS --max-time 5 "$BASE_URL/status" >"$STAGE_BASE/status.json" &&
         systemctl is-active --quiet zendure-controller.service &&
         PID="$(systemctl show zendure-controller.service -p MainPID --value)" &&
         OBS="$(hotfix observe "$TARGET" "$STAGE_BASE" "$PID" "$HISTORY_BINDING")"; then
        read -r OBS_PID OBS_ID OBS_LOOP <<<"$OBS"
        if [ "$PRIOR_OWNER" != "$OBS_PID-$OBS_ID" ]; then
          PRIOR_OWNER="$OBS_PID-$OBS_ID"; FIRST_LOOP="$OBS_LOOP"; FIRST_SEEN=$SECONDS
        elif [ $((SECONDS-FIRST_SEEN)) -ge 15 ] && [ "$OBS_LOOP" -gt "$FIRST_LOOP" ]; then
          PROTECTED_ACCEPTED=1; break
        fi
      else
        PRIOR_OWNER=""
      fi
      sleep 2
      continue
    fi
    if curl -fsS --connect-timeout 1 --max-time 2 "$BASE_URL/ready" >"$READY_BODY" 2>/dev/null \
       && python3 -m json.tool <"$READY_BODY" >"$READY_JSON" 2>/dev/null; then
      # Classification belongs to the evaluator, including all rejection reasons.
      OBS_ARGS=()
      if [ "$ALLOW_DEGRADED_TELEMETRY" -eq 1 ] \
        && curl -fsS --connect-timeout 1 --max-time 2 "$BASE_URL/status" >"$STAGE_BASE/status_for_readiness.json" 2>/dev/null; then
        OBS_ARGS=(--allow-degraded-telemetry --status-json "$STAGE_BASE/status_for_readiness.json")
      fi
      RESULT="$(cd "$TARGET" && python3 tools/evaluate_installation_readiness.py "$READY_BODY" "${OBS_ARGS[@]}" 2>/dev/null || true)"
      case "$RESULT" in
        READY:*) READY_OK=1; break ;;
        WAIT_REPORT:POLL_GAP:*)
          # An ageing report can never count. Keep the streak only for
          # the same proof and wait for a strictly newer device report.
          TRANSITIONAL_STREAK=0
          GAP_KEY="${RESULT%:*}"
          GAP_KEY="NEUTRAL_STANDBY:STOP_HOLD_SMART_MODE_OFF:${GAP_KEY##*:}"
          if [[ "$DEGRADED_KEY" != "$GAP_KEY" || "${RESULT##*:}" -lt "$REPORT_SEQ" || "${RESULT##*:}" -lt "$WAIT_SEQ" ]]; then
            DEGRADED_STREAK=0
          fi
          WAIT_SEQ="${RESULT##*:}"
          ;;
        DEGRADED_TELEMETRY:*|NEUTRAL_STANDBY:*)
          TRANSITIONAL_STREAK=0
          KEY="$RESULT"
          SEQ=0
          if [[ "$RESULT" == NEUTRAL_STANDBY:* ]]; then
            KEY="${RESULT%:*}"
            SEQ="${RESULT##*:}"
            if [[ "$KEY" == "$DEGRADED_KEY" && "$WAIT_SEQ" -gt 0 && "$SEQ" -le "$WAIT_SEQ" ]]; then
              DEGRADED_STREAK=0
              sleep 1
              continue
            fi
          fi
          WAIT_SEQ=0
          if [[ "$KEY" != "$DEGRADED_KEY" || "$DEGRADED_STREAK" -eq 0 || "$SEQ" -lt "$REPORT_SEQ" ]]; then
            DEGRADED_STREAK=0
            DEGRADED_KEY="$KEY"
            NEUTRAL_STARTED=$SECONDS
            DISTINCT_REPORTS=0
            REPORT_SEQ=0
          fi
          if [ "$SEQ" -gt "$REPORT_SEQ" ]; then
            DISTINCT_REPORTS=$((DISTINCT_REPORTS + 1))
            REPORT_SEQ=$SEQ
          fi
          DEGRADED_STREAK=$((DEGRADED_STREAK + 1))
          if [ "$DEGRADED_STREAK" -ge 15 ] && [ $((SECONDS - NEUTRAL_STARTED)) -ge 30 ] \
            && { [ "$SEQ" -eq 0 ] || [ "$DISTINCT_REPORTS" -ge 3 ]; }; then
            DEGRADED_ACCEPTED=1; break
          fi
          ;;
        TRANSITIONAL:*)
          DEGRADED_STREAK=0; DEGRADED_KEY=""
          TRANSITIONAL_STREAK=$((TRANSITIONAL_STREAK + 1))
          if [ "$TRANSITIONAL_STREAK" -ge 15 ] && [ "$SECONDS" -ge 30 ]; then
            TRANSITIONAL_ACCEPTED=1
            break
          fi
          ;;
        *) TRANSITIONAL_STREAK=0; DEGRADED_STREAK=0; DEGRADED_KEY="" ;;
      esac
    else
      TRANSITIONAL_STREAK=0; DEGRADED_STREAK=0; DEGRADED_KEY=""
    fi
    sleep 1
  done
  if [ "$PROTECTED_ACCEPTED" = 1 ]; then
    INSTALL_READINESS="PROTECTED_UNRESOLVED_WRITE"
    echo "Technischer Start bestätigt. Regelung gesperrt. Kein Wirkungsnachweis."
  elif [ "$READY_OK" -eq 1 ]; then
    INSTALL_READINESS="FULL_READY"
    echo "Controller vollständig ready=true."
  elif [ "$DEGRADED_ACCEPTED" -eq 1 ]; then
    INSTALL_READINESS="DEGRADED_TELEMETRY_ACCEPTED"
    if [[ "$DEGRADED_KEY" == NEUTRAL_STANDBY:* ]]; then
      INSTALL_READINESS="NEUTRAL_STANDBY"
      echo "STOP/HOLD mit SmartMode 0 bestätigt. Keine Freigabe zur Leistungsabgabe."
    fi
    echo "WARNUNG: Explizit erlaubter, stabiler neutraler HTTP-Zustand; Runtime bleibt degraded."
    echo "COMMAND_EFFECT_VERIFICATION=NOT_EVALUABLE"
    [ -s "$READY_JSON" ] && cat "$READY_JSON"
  elif [ "$TRANSITIONAL_ACCEPTED" -eq 1 ]; then
    INSTALL_READINESS="LIMIT_READBACK_CONVERGENCE"
    echo "WARNUNG: Controller ist noch nicht global ready=true, aber der Produktivstart ist sicher bestätigt."
    [ -s "$READY_JSON" ] && cat "$READY_JSON"
  else
    echo "FEHLER: V19.0.2 erreichte weder ready=true noch einen stabilen sicheren Übergangszustand."
    [ -s "$READY_JSON" ] && cat "$READY_JSON"
    false
  fi
  curl -fsS --connect-timeout 1 --max-time 20 "$BASE_URL/api/graph/v1/runtime" >"$STAGE_BASE/graph_runtime.json"
  curl -fsS --connect-timeout 1 --max-time 20 "$BASE_URL/api/graph/v1/workspace" >"$STAGE_BASE/graph_workspace.json"
  python3 - "$STAGE_BASE/graph_runtime.json" "$STAGE_BASE/graph_workspace.json" <<'PY'
import json,sys
runtime=json.load(open(sys.argv[1])); workspace=json.load(open(sys.argv[2])); wr=workspace.get('runtime') or {}
assert runtime.get('control_readiness_impact') == 'NONE'
assert runtime.get('read_mode') == 'V3_NATIVE' and runtime.get('workspace_ready') is True
assert wr.get('read_mode') == 'V3_NATIVE' and wr.get('workspace_ready') is True
PY
fi

if [ "$INSTALL_MODE" = "SUPPORTED_UPDATE" ]; then
  hotfix verify-services "$TARGET" "$ZEC_DEPLOYMENT_RECORD" "$ZEC_DEPLOYMENT_TXID" "$ZEC_DEPLOYMENT_FD"
fi
python3 - "$INSTALL_REPORT" "$INSTALL_REPORT_COMPAT" <<PY
import json,os,sys,time
from pathlib import Path
payload={
 'format':'ZEC_V16_2_0_INSTALL_REPORT_V1','status':'ok','completed_epoch_s':time.time(),
 'install_mode':'$INSTALL_MODE',
 'allow_degraded_telemetry':bool($ALLOW_DEGRADED_TELEMETRY),
 'readiness_acceptance':'$INSTALL_READINESS',
 'command_effect_verification':'NOT_EVALUABLE',
 'protected_update':bool($PROTECTED_UPDATE),
 'installation_result':'PASS_WITH_WARNINGS' if '$INSTALL_READINESS' in ('PROTECTED_UNRESOLVED_WRITE','DEGRADED_TELEMETRY_ACCEPTED','NEUTRAL_STANDBY','LIMIT_READBACK_CONVERGENCE') else 'PASS',
 'source':{'version':'$EXPECTED_SOURCE_VERSION','build_id':'$EXPECTED_SOURCE_BUILD_ID'} if '$INSTALL_MODE'=='SUPPORTED_UPDATE' else None,
 'target':{'version':'$EXPECTED_TARGET_VERSION','build_id':'$EXPECTED_TARGET_BUILD_ID'},
 'package_sha256':'$PACKAGE_SHA256',
 'web_endpoint':{'host':'127.0.0.1','port':int('$EFFECTIVE_WEB_PORT')},
 'release_backup':{'path':'$BACKUP','sha256':'$BACKUP_SHA256','size':int('$BACKUP_SIZE')} if '$INSTALL_MODE'=='SUPPORTED_UPDATE' else None,
 'config_backup':'$CONFIG_BACKUP' if '$INSTALL_MODE'=='SUPPORTED_UPDATE' else None,
 'backup_file_signatures':json.loads('$BACKUP_FILE_SIGNATURES'),
 'root_artifact_backup':'$ROOT_ARTIFACT_BACKUP',
 'first_install_bootstrap':'$BOOTSTRAP' if '$INSTALL_MODE'=='CLEAN_FRESH_INSTALL' else None,
 'graph_core_v3_rebuilt': False if '$INSTALL_MODE'=='SUPPORTED_UPDATE' else None,
 'graph_core_v3_preserved': True if '$INSTALL_MODE'=='SUPPORTED_UPDATE' else None,
 'graph_control_state_backfill': ({'status':'not_run','reason':'COMPLETED_IN_SOURCE_RELEASE_V14_1_3','inserted_intervals':{}} if '$INSTALL_MODE'=='SUPPORTED_UPDATE' else None),
}
data=(json.dumps(payload,indent=2,sort_keys=True)+'\n').encode('utf-8')
def atomic_write(raw_path):
    path=Path(raw_path)
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_name(f'.{path.name}.{os.getpid()}.tmp')
    try:
        with tmp.open('wb') as fh:
            fh.write(data); fh.flush(); os.fsync(fh.fileno())
        os.chmod(tmp,0o600)
        os.replace(tmp,path)
        dir_fd=os.open(str(path.parent),os.O_RDONLY)
        try: os.fsync(dir_fd)
        finally: os.close(dir_fd)
    finally:
        try: tmp.unlink()
        except FileNotFoundError: pass
atomic_write(sys.argv[1])
try:
    atomic_write(sys.argv[2])
except OSError as exc:
    print(f'WARNUNG: /tmp-Kompatibilitätskopie des Installationsreports konnte nicht geschrieben werden: {exc}',file=sys.stderr)
PY

trap - ERR EXIT
if ! zec_deployment_record COMMITTED "" "$INSTALL_READINESS"; then
  echo "DEPLOYMENT_LIFECYCLE=NEEDS_REVIEW: Installationsabnahme beendet, Journalabschluss fehlgeschlagen; nicht erneut installieren." >&2
  cleanup_stage
  exit 1
fi
# Retention starts only after successful acceptance, persistent report and
# durable COMMITTED. No failure here may trigger rollback of a healthy install.
if [ "$INSTALL_MODE" = "SUPPORTED_UPDATE" ] && [ "$PROTECTED_UPDATE" = 0 ] && [ -z "$REVIEW_RESTORED" ]; then
  if ! python3 "$ZEC_DEPLOYMENT_TOOL" retain-successful-update-backups --target "$TARGET" \
    --record "$ZEC_DEPLOYMENT_RECORD" --report "$INSTALL_REPORT" --download "$DOWNLOAD_DIR" \
    --lock-fd "$ZEC_DEPLOYMENT_FD" --json; then
    echo "WARNUNG: Erfolgreiche Installation; Backup-Retention benötigt Prüfung. Unklare Sicherungen bleiben erhalten." >&2
  fi
fi
cleanup_stage
echo "V${EXPECTED_TARGET_VERSION} erfolgreich installiert."
echo "READINESS_ACCEPTANCE=$INSTALL_READINESS"
if [[ "$INSTALL_READINESS" = "NEUTRAL_STANDBY" || "$INSTALL_READINESS" = "DEGRADED_TELEMETRY_ACCEPTED" || "$INSTALL_READINESS" = "PROTECTED_UNRESOLVED_WRITE" ]]; then echo "INSTALLATION_RESULT=PASS_WITH_WARNINGS"; fi
echo "Installationsmodus: $INSTALL_MODE"
[ "$INSTALL_MODE" = "SUPPORTED_UPDATE" ] && echo "Backup: $BACKUP" || true
[ "$INSTALL_MODE" = "SUPPORTED_UPDATE" ] && echo "Backup-SHA256: $BACKUP_SHA256" || true
echo "Persistenter Installationsreport: $INSTALL_REPORT"
echo "Kompatibilitätskopie Installationsreport: $INSTALL_REPORT_COMPAT"
echo "Persistentes Installerlog: $INSTALL_LOG"
echo "Settings: http://<PI-IP>:${EFFECTIVE_WEB_PORT}/settings"
