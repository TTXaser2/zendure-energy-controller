#!/usr/bin/env bash
set -u
umask 077
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# Collect a compact Zendure Energy Controller trace bundle as a single text file.
# Designed for quick support/debug runs on the Raspberry Pi. No config.json is dumped.

INSTALL_DIR="/opt/zendure-controller"
LOG_DIR="/opt/zendure-controller/logs"
OUTPUT_DIR="/home/pi/Downloads"
LINES_JOURNAL_CONTROLLER=300
LINES_JOURNAL_REPLAY=160
LINES_RUNTIME=240
PAUSE=0
INCLUDE_SENSITIVE=0

usage() {
  cat <<'USAGE'
Usage: collect_zec_trace.sh [options]

Options:
  --output-dir DIR         Output directory. Default: /home/pi/Downloads
  --install-dir DIR        ZEC install directory. Default: /opt/zendure-controller
  --log-dir DIR            Runtime log directory. Default: /opt/zendure-controller/logs
  --journal-lines N        Controller journal lines. Default: 300
  --runtime-lines N        Runtime log lines. Default: 240
  --include-sensitive      PRIVATE ONLY: keep sensitive serial/user/token fields; never share this trace
  --pause                  Wait for Enter before exit, useful for desktop launchers
  -h, --help               Show this help
USAGE
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --output-dir) OUTPUT_DIR="${2:-}"; shift 2 ;;
    --install-dir) INSTALL_DIR="${2:-}"; shift 2 ;;
    --log-dir) LOG_DIR="${2:-}"; shift 2 ;;
    --journal-lines) LINES_JOURNAL_CONTROLLER="${2:-300}"; shift 2 ;;
    --runtime-lines) LINES_RUNTIME="${2:-240}"; shift 2 ;;
    --include-sensitive) INCLUDE_SENSITIVE=1; shift ;;
    --pause) PAUSE=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown option: $1" >&2; usage >&2; exit 2 ;;
  esac
done

mkdir -p "$OUTPUT_DIR" 2>/dev/null || OUTPUT_DIR="$HOME"
TS="$(date +%Y%m%d_%H%M%S)"
OUT="$OUTPUT_DIR/zec_trace_$TS.txt"
LATEST="$OUTPUT_DIR/zec_trace_latest.txt"
if [[ $INCLUDE_SENSITIVE -eq 1 ]]; then
  OUT="$OUTPUT_DIR/zec_trace_sensitive_$TS.txt"
fi
WORK="$(mktemp -d "$OUTPUT_DIR/.zec_trace_work.XXXXXX")" || exit 1
trap 'rm -rf -- "$WORK"' EXIT
REPORT="$WORK/trace.txt"
DEFAULT_WEB_PORT=8080
BASE_URL="http://127.0.0.1:${DEFAULT_WEB_PORT}"
if [[ -f "$INSTALL_DIR/tools/deployment_contract.py" ]]; then
  resolved="$(python3 "$INSTALL_DIR/tools/deployment_contract.py" endpoint --target "$INSTALL_DIR" --json 2>/dev/null || true)"
  if [[ -n "$resolved" ]]; then
    BASE_URL="$(python3 -c 'import json,sys; print(json.loads(sys.argv[1]).get("base_url",f"http://127.0.0.1:{sys.argv[2]}"))' "$resolved" "$DEFAULT_WEB_PORT" 2>/dev/null || echo "http://127.0.0.1:${DEFAULT_WEB_PORT}")"
  fi
fi

section() {
  echo
  echo "===== $* ====="
}

run_cmd() {
  local label="$1"; shift
  section "$label"
  "$@" 2>&1 || true
}


http_timing() {
  local url="$1"
  echo "--- $url ---"
  # Timing only: never emit raw HTTP response bytes, including error bodies.
  curl -o /dev/null --max-time 8 -sS \
    -w "http=%{http_code} time_total=%{time_total}s time_connect=%{time_connect}s time_starttransfer=%{time_starttransfer}s size=%{size_download} bytes\n" \
    "$url" 2>&1 || true
  echo "first_bytes: <redacted> (timing only)"
}


{
  echo "ZEC Trace"
  echo "Created: $(date -Is)"
  echo "Host: $(hostname 2>/dev/null || true)"
  echo "Output: $OUT"
  if [[ $INCLUDE_SENSITIVE -eq 1 ]]; then
    echo "PRIVATE_SENSITIVE_CAPTURE — NICHT TEILEN"
  else
    echo "Sensitive redaction: enabled (configured/discovered values and structured diagnostics)"
  fi

  run_cmd "SYSTEM / UNAME" uname -a
  run_cmd "SYSTEM / UPTIME" uptime
  run_cmd "SYSTEM / DATE" date -Is
  run_cmd "PYTHON" python3 --version

  if command -v vcgencmd >/dev/null 2>&1; then
    run_cmd "PI / THROTTLED" vcgencmd get_throttled
    run_cmd "PI / TEMPERATURE" vcgencmd measure_temp
  else
    section "PI / VCGENCMD"
    echo "vcgencmd not available"
  fi

  run_cmd "VERSION FILE" cat "$INSTALL_DIR/version.py"
  run_cmd "SERVICE / CONTROLLER STATUS" systemctl status zendure-controller.service --no-pager -l
  run_cmd "SERVICE / REPLAY STATUS" systemctl status zendure-replay.service --no-pager -l
  run_cmd "SERVICE / CONTROLLER IS-ACTIVE" systemctl is-active zendure-controller.service
  run_cmd "SERVICE / REPLAY IS-ACTIVE" systemctl is-active zendure-replay.service

  run_cmd "JOURNAL / CONTROLLER LAST $LINES_JOURNAL_CONTROLLER" journalctl -u zendure-controller -n "$LINES_JOURNAL_CONTROLLER" --no-pager -l
  run_cmd "JOURNAL / REPLAY LAST $LINES_JOURNAL_REPLAY" journalctl -u zendure-replay -n "$LINES_JOURNAL_REPLAY" --no-pager -l

  run_cmd "RUNTIME LOG LAST $LINES_RUNTIME" tail -n "$LINES_RUNTIME" "$LOG_DIR/zendure_runtime.log"
  run_cmd "RUNTIME LOG DIRECTORY" ls -lah "$LOG_DIR"

  run_cmd "DISK / DF" df -h
  run_cmd "MOUNTS / ZEC USB" findmnt /mnt/zec-usb
  run_cmd "MOUNTS / ALL RELEVANT" sh -c 'findmnt | grep -E "zec|media/pi|/mnt/zec|/opt|/home" || true'

  run_cmd "NETWORK / IP ADDR BRIEF" sh -c 'ip -brief addr 2>/dev/null || ip addr'

  section "HTTP / ENDPOINT TIMINGS"
  http_timing "${BASE_URL}/"
  http_timing "${BASE_URL}/status"
  http_timing "${BASE_URL}/soc-day-data"
  http_timing "${BASE_URL}/graph"
  http_timing "${BASE_URL}/api/graph/v1/runtime"
  http_timing "${BASE_URL}/api/graph/v1/workspace"
  http_timing "${BASE_URL}/grid-mini-sparkline"
  http_timing "${BASE_URL}/measurement-db-status"

  section "RECENT DOWNLOAD ZIPS"
  ls -lah "$HOME/Downloads"/zendure_controller_*.zip 2>/dev/null | tail -n 20 || true
} > "$REPORT" 2>&1

# Use the shared bounded JSON collector and one redaction context for all
# status sections and captured text. Do not publish a partially scrubbed file.
if ! python3 - "$WORK" "$INSTALL_DIR/config.json" "$BASE_URL" "$INCLUDE_SENSITIVE" "$SCRIPT_DIR" <<'PYCODE'
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(sys.argv[5]).parent))
from tools.zec_support_bundle import (http_snapshot, sanitize_work_tree,
                                      config_for_diagnostic_redaction, _secret_values_from_config)
work = Path(sys.argv[1]); config = Path(sys.argv[2]); base = sys.argv[3].rstrip("/")
private = sys.argv[4] == "1"
sections = [("ready", "/ready", "HTTP / READY"), ("status", "/status", "HTTP / STATUS"),
            ("measurement_db_status", "/measurement-db-status", "HTTP / MEASUREMENT DB STATUS")]
for name, path, _ in sections:
    http_snapshot(work, name, base + path)
if not private:
    sanitize_work_tree(work, _secret_values_from_config(config), config_for_diagnostic_redaction(config))
with (work / "trace.txt").open("a", encoding="utf-8") as report:
    for name, _, title in sections:
        report.write("\n===== " + title + " =====\n")
        path = work / (name + ".json")
        err = work / (name + ".error.txt")
        if path.is_file():
            report.write(path.read_text(encoding="utf-8"))
        elif err.is_file():
            report.write("REQUEST_FAILED: " + err.read_text(encoding="utf-8"))
        else:
            report.write("REQUEST_FAILED: NO_CAPTURE\n")
PYCODE
then
  echo "Trace collection/redaction failed; no trace published." >&2
  exit 1
fi
if [[ -e "$OUT" || -L "$OUT" ]]; then
  echo "Trace output already exists: $OUT" >&2
  exit 1
fi
if ! mv -T -- "$REPORT" "$OUT"; then
  echo "Trace publication failed." >&2
  exit 1
fi
chmod 600 "$OUT" || exit 1
# The explicit private opt-in must not replace the regular shareable alias.
if [[ $INCLUDE_SENSITIVE -eq 0 ]]; then
  cp --remove-destination -- "$OUT" "$LATEST" 2>/dev/null || true
fi

echo
echo "ZEC Trace erstellt:"
echo "$OUT"
if [[ $INCLUDE_SENSITIVE -eq 0 && -f "$LATEST" ]]; then
  echo "Kopie/Alias: $LATEST"
elif [[ $INCLUDE_SENSITIVE -eq 1 ]]; then
  echo "PRIVATE_SENSITIVE_CAPTURE — NICHT TEILEN"
fi
echo

if [[ $PAUSE -eq 1 ]]; then
  read -r -p "Enter drücken zum Schließen..."
fi
